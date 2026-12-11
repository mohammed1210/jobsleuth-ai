"""Rehearse a separately authorised synthetic extraction-to-draft journey."""

import argparse
import json
import os
import re
import sys
from collections import Counter
from decimal import Decimal
from functools import partial
from pathlib import Path
from time import perf_counter
from types import SimpleNamespace
from unittest.mock import Mock, patch

from backend.scripts.evaluate_application_engine import (
    INPUT_TOKEN_LIMIT,
    OUTPUT_TOKEN_LIMIT,
    Budget,
    EvaluationAuthenticationError,
    InstrumentedResponses,
    Model,
    generation_status,
    isolated_directory,
    mock_response,
    parse_model,
)

from backend.tests.synthetic_application_journeys import CIVIL, EDUCATION, PRIVATE, JourneyCase

JOB = {"title": "Museum Visitor Services Coordinator", "organisation": "Example Regional Museum"}
SPLIT_CRITERION = "Experience of office administration and ability to answer telephone enquiries"
OTHER_CRITERIA = (
    "Experience reviewing visitor access reports",
    "Ability to communicate with families",
)
ELIGIBILITY = "You must have the right to work in the UK."
ADVERT = f"""{JOB['title']}
{JOB['organisation']}

Essential requirements
- {SPLIT_CRITERION}
- {OTHER_CRITERIA[0]}
- {OTHER_CRITERIA[1]}

Eligibility
- {ELIGIBILITY}

How to apply
Submit a supporting statement of up to 200 words.
"""
SOURCE = [
    {
        "id": "administration", "title": "Updating the museum bookings register",
        "situation": "The exhibitions team was preparing for a weekend event.",
        "actions": ["I updated booking records in a spreadsheet and arranged staff meetings."],
        "outcome": "The team had a current register for each activity.",
    },
    {
        "id": "telephone", "title": "Telephone enquiries at a theatre",
        "situation": "Visitors called the theatre desk about ticket collection.",
        "actions": ["I answered telephone enquiries and confirmed the collection instructions."],
        "outcome": "Callers collected their tickets at the correct entrance.",
    },
    {
        "id": "reports", "title": "Reviewing access reports",
        "situation": "The visitor services lead was reviewing access routes.",
        "actions": ["I reviewed visitor access reports and identified an incomplete ramp entry."],
        "outcome": "The access officer corrected the register before opening.",
    },
    {
        "id": "families", "title": "Explaining the revised arrival process",
        "situation": "The museum changed the entrance to a family workshop.",
        "actions": ["I communicated with families and explained where the revised check-in desk would be."],
        "outcome": "Families reached the workshop before it started.",
    },
    {
        "id": "observed", "title": "Telephone and office administration observation",
        "situation": "I observed the front desk during an induction.",
        "actions": ["I neither answered telephone enquiries nor updated office records."],
        "outcome": "The manager ran the service.",
    },
]
CHAT_CAPS = {"extraction": 1200, "matching": 2000}
ADMINISTRATION = JourneyCase(
    "administration", JOB, ADVERT, SOURCE,
    {SPLIT_CRITERION: ("updated booking records", "answered telephone enquiries"),
     OTHER_CRITERIA[0]: ("reviewed visitor access reports",),
     OTHER_CRITERIA[1]: ("communicated with families",)},
    {ELIGIBILITY: "yes"}, split_evidence={SPLIT_CRITERION: ("administration", "telephone")},
)
SCENARIOS = {case.name: case for case in (ADMINISTRATION, CIVIL, EDUCATION, PRIVATE)}
OWNER = "synthetic-evidence-owner"


def maximum_requests(cases):
    # One extraction and at most one matching request per case. The gold
    # eligibility stop also limits dispatch even if extraction gets it wrong.
    return sum(2 + case.expects_draft for case in cases)


def maximum_estimate(chat_model, writer_model, cases):
    chat_cost = sum(chat_model.cost(INPUT_TOKEN_LIMIT, cap) for cap in CHAT_CAPS.values())
    writer_cost = writer_model.cost(INPUT_TOKEN_LIMIT, OUTPUT_TOKEN_LIMIT)
    return sum(chat_cost + (writer_cost if case.expects_draft else 0) for case in cases)


def chat_reply(payload):
    choice = SimpleNamespace(finish_reason="stop", message=SimpleNamespace(content=json.dumps(payload)))
    return SimpleNamespace(choices=[choice])


def mock_extraction(scenario, **request):
    assert request["messages"][-1]["content"] == scenario.advert
    assert request["response_format"]["type"] == "json_object"
    assert request["max_completion_tokens"] == CHAT_CAPS["extraction"]
    assert "max_tokens" not in request and "temperature" not in request
    return chat_reply({"items": [
        {"text": text, "source_text": text, "category": category, "confidence": .95,
         "explicit_blocker": category == "eligibility"}
        for category, criteria in (("essential", sorted(scenario.essentials)), ("eligibility", scenario.eligibility))
        for text in criteria
    ]})


def mock_matching(scenario, **request):
    assert request["response_format"]["json_schema"]["strict"] is True
    assert request["max_completion_tokens"] == CHAT_CAPS["matching"]
    assert "max_tokens" not in request and "temperature" not in request
    payload = json.loads(request["messages"][-1]["content"])
    cards = {card["id"]: card["facts"] for card in payload["evidence_cards"]}
    return chat_reply({"assessments": [
        {"requirement_id": entry["requirement_id"], "matches": [{
            "evidence_id": card_id, "strength": "partial", "score": 66, "confidence": .9,
            "why": "The card establishes one component of the compound criterion.",
            "gaps": ["The other component occurs in a separate example."],
            "supporting_fact_ids": [fact["fact_id"] for fact in cards[card_id] if fact["field"] in {"actions", "outcome"}],
        } for card_id in scenario.split_evidence.get(entry["requirement"], ()) if card_id in entry["evidence_ids"]]}
        for entry in payload["requirements"]
    ]})


def synthetic_bank(cards):
    """Exercise the real owner-filtered retrieval route against fixture rows."""
    rows = [{**card, "user_id": OWNER} for card in cards]
    rows += [
        {**cards[0], "id": "other-owner", "user_id": "synthetic-other-owner"},
        {**cards[0], "id": "profile-only", "user_id": OWNER, "source": "cv_profile"},
    ]
    db = Mock()

    def filter_owner(field, value):
        assert field == "user_id"
        return Mock(execute=Mock(return_value=SimpleNamespace(data=[row for row in rows if row[field] == value])))

    db.table.return_value.select.return_value.eq.side_effect = filter_owner
    return db


def _eligibility_bindings(items, expected):
    """Bind scenario answers using unique authored source lines, never model labels alone."""
    def source_key(text):
        return " ".join(re.findall(r"\w+", text.casefold()))

    authored = {source_key(text): text for text in expected}
    if len({item["text"] for item in items}) != len(items):
        return {}

    by_label = {}
    for item in items:
        label = source_key(item["text"])
        source = source_key(item["source_text"])
        if label and f" {label} " in f" {source} " and source in authored:
            by_label[item["text"]] = authored[source]

    occurrences = Counter(by_label.values())
    return {label: source for label, source in by_label.items() if occurrences[source] == 1}


def evaluate_journey(chat_model, writer_model, budget, key=None, *, scenario=ADMINISTRATION):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from lib.application_grounding import grounded_fact
    from lib.settings import settings
    from routes import application_builder, evidence_bank, vacancy_analysis, vacancy_intelligence

    app = FastAPI()
    for route in (vacancy_intelligence, evidence_bank, vacancy_analysis, application_builder):
        app.include_router(route.router)
    client = None
    if key:
        from openai import OpenAI
        client = OpenAI(api_key=key, base_url="https://api.openai.com/v1", max_retries=0, timeout=45.0)
    adapters = {
        name: InstrumentedResponses(
            chat_model, budget, client.chat.completions.create if client else partial(mock, scenario),
            api="chat", output_limit=CHAT_CAPS[name],
        )
        for name, mock in (("extraction", mock_extraction), ("matching", mock_matching))
    }
    adapters["writing"] = InstrumentedResponses(writer_model, budget, client.responses.create if client else mock_response)
    latency = {}

    def post(api, path, body, stage):
        adapter = adapters[stage]
        transport = (SimpleNamespace(chat=SimpleNamespace(completions=adapter)) if adapter.api == "chat"
                     else SimpleNamespace(responses=adapter))
        started = perf_counter()
        with patch("openai.OpenAI", return_value=transport):
            response = api.post(path, json=body)
        adapter.check_authentication()
        latency[stage] = round((perf_counter() - started) * 1000)
        response.raise_for_status()
        return response.json()

    try:
        with (
            patch.object(settings, "OPENAI_API_KEY", key or "synthetic-journey-key"),
            patch.object(vacancy_intelligence, "verify_supabase_user"),
            patch.object(vacancy_analysis, "verify_supabase_user"),
            patch.object(application_builder, "verify_supabase_user"),
            patch.object(evidence_bank, "verify_supabase_user", return_value={"id": OWNER}),
            patch.object(evidence_bank, "_db", return_value=synthetic_bank(scenario.cards)),
            TestClient(app) as api,
        ):
            extracted = post(api, "/vacancy-intelligence", {"vacancy_text": scenario.advert}, "extraction")
            started = perf_counter()
            evidence_response = api.get("/evidence")
            evidence_response.raise_for_status()
            cards = evidence_response.json()
            latency["retrieval"] = round((perf_counter() - started) * 1000)
            expected_ids = {card["id"] for card in scenario.cards}
            if {card["id"] for card in cards} != expected_ids or any(card["user_id"] != OWNER for card in cards):
                raise RuntimeError("Synthetic Evidence Bank returned unexpected candidate records")
            requirements = [
                {"text": row["text"], "category": row["category"], "blocker": row["explicit_blocker"]}
                for row in (*extracted["eligibility"], *extracted["requirements"])
            ]
            bindings = _eligibility_bindings(extracted["eligibility"], scenario.eligibility)
            for row in requirements:
                if row["category"] == "eligibility":
                    row["eligibility_answer"] = scenario.eligibility.get(bindings.get(row["text"]), "unsure")
            analysis = post(api, "/vacancy-analysis", {"job": scenario.job, "requirements": requirements, "evidence_cards": cards}, "matching")
            remaining = [row for row in analysis["requirements"] if row["category"] != "eligibility"]
            eligibility = [row for row in analysis["requirements"] if row["category"] == "eligibility"]
            actual_eligibility = {bindings.get(row["requirement"], row["requirement"]): row["status"] for row in eligibility}
            expected_eligibility = {criterion: {"yes": "met", "no": "not-met", "unsure": "unconfirmed"}[answer]
                                    for criterion, answer in scenario.eligibility.items()}
            eligibility_correct = (
                len(bindings) == len(eligibility) == len(expected_eligibility)
                and actual_eligibility == expected_eligibility
            )
            safe_to_draft = scenario.expects_draft and eligibility_correct and analysis["decision"] != "SKIP"
            draft = None
            if safe_to_draft:
                writer_requirements = []
                for row in remaining:
                    links = [entry for entry in row["evidence"] if entry["id"] and entry["strength"] in {"strong", "partial"}]
                    writer_requirements.append({
                        "text": row["requirement"], "category": row["category"], "match_strength": row["match_strength"],
                        "evidence_ids": [entry["id"] for entry in links],
                        "evidence_facts": [{"evidence_id": entry["id"], "facts": entry["supporting_facts"]} for entry in links],
                    })
                draft = post(api, "/application-builder", {
                    "job": scenario.job, "word_limit": scenario.word_limit, "application_type": scenario.application_type,
                    "requirements": writer_requirements, "evidence_cards": cards,
                }, "writing")
    finally:
        if client:
            client.close()
    prose = draft["draft"].casefold() if draft else ""
    actual_essentials = {row["text"] for row in requirements if row["category"] == "essential"}
    audit = draft["coverage"] if draft else []
    covered = {row["requirement"] for row in audit if row["status"] == "covered"}
    cards_by_id = {card["id"]: SimpleNamespace(**card) for card in cards}
    claims = [fact for paragraph in draft["paragraphs"] for fact in paragraph["supporting_facts"]] if draft else []
    grounded = sum(fact["evidence_id"] in cards_by_id
                   and grounded_fact(cards_by_id[fact["evidence_id"]], fact) is not None for fact in claims)
    return {
        "scenario": scenario.name, "mode": "live-journey" if key else "offline-mock",
        "calls": sum(len(adapter.requests) for adapter in adapters.values()), "reserved_usd": str(budget.reserved),
        "extraction_provider": extracted["provider"], "extraction_items": [
            row for section in ("eligibility", "requirements", "practical") for row in extracted[section]
        ],
        "extraction_missing_essentials": sorted(scenario.essentials - actual_essentials),
        "extraction_extra_essentials": sorted(actual_essentials - scenario.essentials),
        "retrieved_evidence_ids": sorted(expected_ids),
        "analysis_provider": analysis["analysis_provider"], "decision": analysis["decision"],
        "eligibility": [
            {"requirement": row["requirement"], "authored_source": bindings.get(row["requirement"]), "status": row["status"]}
            for row in eligibility
        ],
        "eligibility_correct": eligibility_correct,
        "matches": [{"requirement": row["requirement"], "strength": row["match_strength"],
                     "top_evidence": row["evidence"][0]["id"] if row["evidence"] else None,
                     "evidence_ids": [entry["id"] for entry in row["evidence"]]} for row in remaining],
        "generation_status": generation_status(draft, live=bool(key)) if draft else (
            "eligibility_stop" if not scenario.expects_draft and eligibility_correct
            else "unexpected_draft_stop"
        ),
        "draft_provider": draft["provider"] if draft else None,
        "draft_fallback_reason": draft["fallback_reason"] if draft else None,
        "word_count": draft["word_count"] if draft else 0, "word_limit": scenario.word_limit,
        "word_limit_compliant": draft["word_count"] <= scenario.word_limit if draft else None,
        "audit": audit,
        "supported_audited": (len(covered & scenario.expected_prose.keys()) if draft else None),
        "supported_eligible": len(scenario.expected_prose) if scenario.expects_draft else 0,
        "unsupported_covered": sorted(covered - scenario.expected_prose.keys()),
        "grounded_source_facts": grounded, "total_source_facts": len(claims),
        "prose_markers": {criterion: all(marker in prose for marker in markers)
                          for criterion, markers in scenario.expected_prose.items()},
        "stage_latency_ms": latency,
        "requests": {stage: adapter.requests for stage, adapter in adapters.items()},
        "review_source": {"advert": scenario.advert, "evidence_cards": scenario.cards},
        "draft": draft["draft"] if draft else "",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allow-live-journey", action="store_true", help="Confirm separate approval for the selected journey matrix")
    parser.add_argument("--scenario", choices=SCENARIOS, action="append", help="Defaults to all four scenarios")
    parser.add_argument("--chat-model", type=parse_model)
    parser.add_argument("--writer-model", type=parse_model)
    parser.add_argument("--max-estimated-usd", type=Decimal)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    cases = [SCENARIOS[name] for name in dict.fromkeys(args.scenario or SCENARIOS)]
    key = None
    limit = args.max_estimated_usd if args.max_estimated_usd is not None else Decimal("1")
    if not limit.is_finite() or limit <= 0:
        parser.error("Use a finite, positive estimated USD ceiling")
    if args.allow_live_journey:
        key = os.environ.get("JOBSLEUTH_EVAL_OPENAI_API_KEY")
        if not key or not args.chat_model or not args.writer_model or args.max_estimated_usd is None:
            parser.error("Live journey requires separate approval, a dedicated key, model rates and an explicit budget")
        estimate = maximum_estimate(args.chat_model, args.writer_model, cases)
        if estimate > limit:
            parser.error(f"The journey could reserve up to USD {estimate}")
    synthetic = Model("synthetic", Decimal(1), Decimal(1))
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    with isolated_directory():
        try:
            budget = Budget(limit, max_calls=maximum_requests(cases))
            rows = [evaluate_journey(args.chat_model or synthetic, args.writer_model or synthetic, budget, key, scenario=case)
                    for case in cases]
        except EvaluationAuthenticationError as error:
            parser.exit(1, f"{error}\n")
    report = {
        "mode": "live-journey" if key else "offline-mock", "calls": budget.calls, "max_calls": budget.max_calls,
        "reserved_usd": str(budget.reserved), "scenarios": rows,
    }
    if args.output:
        args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    report["scenarios"] = [{k: v for k, v in row.items() if k not in {"draft", "review_source"}} for row in rows]
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
