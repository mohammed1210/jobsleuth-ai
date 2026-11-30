"""Rehearse a separately authorised synthetic extraction-to-draft journey."""

import argparse
import json
import os
import sys
from decimal import Decimal
from pathlib import Path
from time import perf_counter
from types import SimpleNamespace
from unittest.mock import patch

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
EXPECTED = {*OTHER_CRITERIA, SPLIT_CRITERION}


def chat_reply(payload):
    choice = SimpleNamespace(finish_reason="stop", message=SimpleNamespace(content=json.dumps(payload)))
    return SimpleNamespace(choices=[choice])


def mock_extraction(**request):
    assert request["messages"][-1]["content"] == ADVERT
    return chat_reply({"items": [
        {"text": text, "source_text": text, "category": category, "confidence": .95,
         "explicit_blocker": category == "eligibility"}
        for text, category in [(SPLIT_CRITERION, "essential"), *[(item, "essential") for item in OTHER_CRITERIA],
                               (ELIGIBILITY, "eligibility")]
    ]})


def mock_matching(**request):
    payload = json.loads(request["messages"][-1]["content"])
    cards = {card["id"]: card["facts"] for card in payload["evidence_cards"]}
    entry = next(row for row in payload["requirements"] if row["requirement"] == SPLIT_CRITERION)
    return chat_reply({"assessments": [{
        "requirement_id": entry["requirement_id"],
        "matches": [{
            "evidence_id": card_id, "strength": "partial", "score": 66, "confidence": .9,
            "why": "The card establishes one component of the compound criterion.",
            "gaps": ["The other component occurs in a separate example."],
            "supporting_fact_ids": [fact["fact_id"] for fact in cards[card_id] if fact["field"] in {"actions", "outcome"}],
        } for card_id in ("administration", "telephone")],
    }]})


def evaluate_journey(chat_model, writer_model, budget, key=None):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from lib.settings import settings
    from routes import application_builder, vacancy_analysis, vacancy_intelligence

    app = FastAPI()
    for route in (vacancy_intelligence, vacancy_analysis, application_builder):
        app.include_router(route.router)
    client = None
    if key:
        from openai import OpenAI
        client = OpenAI(api_key=key, base_url="https://api.openai.com/v1", max_retries=0, timeout=45.0)
    adapters = {
        name: InstrumentedResponses(
            chat_model, budget, client.chat.completions.create if client else mock, api="chat", output_limit=CHAT_CAPS[name],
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
            TestClient(app) as api,
        ):
            extracted = post(api, "/vacancy-intelligence", {"vacancy_text": ADVERT}, "extraction")
            requirements = [
                {"text": row["text"], "category": row["category"], "blocker": row["explicit_blocker"]}
                for row in (*extracted["eligibility"], *extracted["requirements"])
            ]
            for row in requirements:
                if row["category"] == "eligibility":
                    row["eligibility_answer"] = "yes" if row["text"] == ELIGIBILITY else "unsure"
            analysis = post(api, "/vacancy-analysis", {"job": JOB, "requirements": requirements, "evidence_cards": SOURCE}, "matching")
            remaining = [row for row in analysis["requirements"] if row["category"] != "eligibility"]
            eligibility = [row for row in analysis["requirements"] if row["category"] == "eligibility"]
            safe_to_draft = all(row["status"] == "met" for row in eligibility) and any(
                row["requirement"] == ELIGIBILITY for row in eligibility
            )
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
                    "job": JOB, "word_limit": 200, "application_type": "statement_of_suitability",
                    "requirements": writer_requirements, "evidence_cards": SOURCE,
                }, "writing")
    finally:
        if client:
            client.close()
    clause_markers = (
        ("updated booking records", "answered telephone enquiries"),
        ("reviewed visitor access reports",),
        ("communicated with families",),
    )
    prose = draft["draft"].casefold() if draft else ""
    actual_essentials = {row["text"] for row in requirements if row["category"] == "essential"}
    return {
        "mode": "live-journey" if key else "offline-mock", "calls": budget.calls, "reserved_usd": str(budget.reserved),
        "extraction_provider": extracted["provider"],
        "extraction_missing_essentials": sorted(EXPECTED - actual_essentials),
        "extraction_extra_essentials": sorted(actual_essentials - EXPECTED),
        "analysis_provider": analysis["analysis_provider"], "decision": analysis["decision"],
        "eligibility": [{"requirement": row["requirement"], "status": row["status"]} for row in eligibility],
        "matches": [{"requirement": row["requirement"], "strength": row["match_strength"],
                     "top_evidence": row["evidence"][0]["id"] if row["evidence"] else None} for row in remaining],
        "generation_status": generation_status(draft, live=bool(key)) if draft else "eligibility_stop",
        "draft_provider": draft["provider"] if draft else None,
        "draft_fallback_reason": draft["fallback_reason"] if draft else None,
        "word_count": draft["word_count"] if draft else 0,
        "word_limit_compliant": draft["word_count"] <= 200 if draft else None,
        "audit": draft["coverage"] if draft else [],
        "prose_markers": {criterion: all(marker in prose for marker in markers)
                          for criterion, markers in zip((SPLIT_CRITERION, *OTHER_CRITERIA), clause_markers)},
        "stage_latency_ms": latency,
        "requests": {stage: adapter.requests for stage, adapter in adapters.items()},
        "draft": draft["draft"] if draft else "",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allow-live-journey", action="store_true", help="Confirm separate approval for the three-stage journey")
    parser.add_argument("--chat-model", type=parse_model)
    parser.add_argument("--writer-model", type=parse_model)
    parser.add_argument("--max-estimated-usd", type=Decimal)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    key = None
    limit = args.max_estimated_usd if args.max_estimated_usd is not None else Decimal("1")
    if not limit.is_finite() or limit <= 0:
        parser.error("Use a finite, positive estimated USD ceiling")
    if args.allow_live_journey:
        key = os.environ.get("JOBSLEUTH_EVAL_OPENAI_API_KEY")
        if not key or not args.chat_model or not args.writer_model or args.max_estimated_usd is None:
            parser.error("Live journey requires separate approval, a dedicated key, model rates and an explicit budget")
        estimate = sum(args.chat_model.cost(INPUT_TOKEN_LIMIT, cap) for cap in CHAT_CAPS.values())
        estimate += args.writer_model.cost(INPUT_TOKEN_LIMIT, OUTPUT_TOKEN_LIMIT)
        if estimate > limit:
            parser.error(f"The journey could reserve up to USD {estimate}")
    synthetic = Model("synthetic", Decimal(1), Decimal(1))
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    with isolated_directory():
        try:
            report = evaluate_journey(args.chat_model or synthetic, args.writer_model or synthetic, Budget(limit, max_calls=3), key)
        except EvaluationAuthenticationError as error:
            parser.exit(1, f"{error}\n")
    if args.output:
        args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in report.items() if key != "draft"}, indent=2))


if __name__ == "__main__":
    main()
