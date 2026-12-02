from decimal import Decimal

import pytest

from backend.scripts.evaluate_application_engine import Budget, Model
from backend.scripts.evaluate_application_journey import SOURCE, SPLIT_CRITERION, evaluate_journey
from lib.application_draft import coverage, deterministic_draft
from lib.application_plan import distributed_witness, plan_application, source_facts
from routes.application_builder import ApplicationEvidence, ApplicationRequirement


def test_end_to_end_rehearsal_keeps_both_compound_examples_visible():
    model = Model("synthetic", Decimal(1), Decimal(1))
    report = evaluate_journey(model, model, Budget(Decimal(".25"), max_calls=3))
    assert report["calls"] == 3
    assert report["mode"] == "offline-mock"
    assert report["generation_status"] == "mock_ai_success"
    assert report["word_limit_compliant"]
    assert report["extraction_missing_essentials"] == []
    assert report["extraction_extra_essentials"] == []
    assert all(item["status"] == "met" for item in report["eligibility"])
    assert {key: len(value) for key, value in report["requests"].items()} == {
        "extraction": 1, "matching": 1, "writing": 1,
    }
    assert sum(report["prose_markers"].values()) == 3
    assert next(item for item in report["matches"] if item["requirement"] == SPLIT_CRITERION)["strength"] == "strong"
    compound = next(item for item in report["audit"] if item["requirement"] == SPLIT_CRITERION)
    assert compound["status"] == "covered"
    assert set(compound["evidence_ids"]) == {"administration", "telephone"}
    assert "I ran the service" not in report["draft"]


def test_distributed_coverage_requires_both_actions_in_separate_prose():
    cards = {row["id"]: ApplicationEvidence(**row) for row in SOURCE[:2]}
    requirements = [ApplicationRequirement(text=SPLIT_CRITERION, match_strength="strong", evidence_ids=list(cards))]
    plan = plan_application(requirements, cards, 200)
    assert plan.criteria[0].verified
    assert plan.criteria[0].evidence_ids == ("administration", "telephone")
    paragraphs = deterministic_draft(requirements, cards, "Visitor Services Coordinator", plan=plan)
    for exact_prose in (True, False):
        assert coverage(requirements, paragraphs, exact_prose=exact_prose)[0]["status"] == "covered"
        context_only = {**paragraphs[1], "text": cards["telephone"].situation}
        assert coverage(requirements, [paragraphs[0], context_only], exact_prose=exact_prose)[0]["status"] == "not-used"
        blended = {
            **paragraphs[0],
            "text": " ".join(p["text"] for p in paragraphs),
            "evidence_ids": list(cards),
            "supporting_facts": [fact for p in paragraphs for fact in p["supporting_facts"]],
        }
        assert coverage(requirements, [blended], exact_prose=exact_prose)[0]["status"] == "not-used"
    different_action = {
        **paragraphs[1],
        "text": " ".join([
            cards["telephone"].situation,
            "I photographed the telephone enquiries collection instructions.",
            cards["telephone"].outcome,
        ]),
    }
    assert coverage(requirements, [paragraphs[0], different_action], exact_prose=False)[0]["status"] == "not-used"
    tight_plan = plan_application(requirements, cards, plan.criteria[0].words - 1)
    assert not tight_plan.criteria.get(0) or not tight_plan.criteria[0].verified


def test_distribution_supports_unseen_concrete_actions_without_a_role_rule():
    requirement = "Experience inspecting water quality records and ability to brief volunteer coordinators"
    cards = (
        ApplicationEvidence(id="inspections", situation="The water laboratory was preparing for its audit.",
                            actions=["I inspected water quality records and identified a missing reading."],
                            outcome="The laboratory technician added the reading to the audit record."),
        ApplicationEvidence(id="volunteers", situation="A wildlife trust revised its volunteering schedule.",
                            actions=["I briefed volunteer coordinators on the revised schedule."],
                            outcome="The coordinators changed the start times in the rota."),
    )
    witness = distributed_witness(requirement, {card.id: source_facts(card) for card in cards})
    assert {fact.evidence_id for fact in witness} == {"inspections", "volunteers"}


@pytest.mark.parametrize(("criterion", "ids"), [
    (SPLIT_CRITERION, ["administration", "observed"]),
    ("Experience of office administration and ability to answer telephone enquiries in the same shift",
     ["administration", "telephone"]),
    ("Experience keeping accurate records and ability to deliver work on time", ["verify", "deliver"]),
    ("Experience of office administration and ability to hold a current NMC registration",
     ["administration", "telephone"]),
    ("Experience of office administration and ability to supervise staff", ["administration", "telephone"]),
    ("Experience of Linux server administration and ability to answer telephone enquiries",
     ["administration", "telephone"]),
])
def test_unproven_or_linked_components_cannot_be_composed(criterion, ids):
    facts = {row["id"]: source_facts(ApplicationEvidence(**row)) for row in SOURCE}
    for card in (
        ApplicationEvidence(id="verify", situation="The old register contained discrepancies.",
                            actions=["I cross-checked the records and corrected the errors."],
                            outcome="The next audit found the records were accurate."),
        ApplicationEvidence(id="deliver", situation="A timetable had to be published before midday.",
                            actions=["I sequenced work orders and completed the timetable."],
                            outcome="The timetable was delivered on time."),
    ):
        facts[card.id] = source_facts(card)
    assert distributed_witness(criterion, {card_id: facts[card_id] for card_id in ids}) == ()


def test_four_sector_matrix_respects_the_budget_and_records_retrieval_grounding_and_stops():
    from backend.scripts.evaluate_application_journey import SCENARIOS, maximum_estimate, maximum_requests

    cases = list(SCENARIOS.values())
    terra = Model("gpt-6.1-terra", Decimal(1), Decimal(5))
    assert maximum_requests(cases) == 11
    assert maximum_estimate(terra, terra, cases) == Decimal("0.352")
    budget = Budget(Decimal(".50"), max_calls=maximum_requests(cases))
    reports = [evaluate_journey(terra, terra, budget, scenario=case) for case in cases]
    assert budget.calls == 10
    assert sum(row["supported_audited"] or 0 for row in reports) == sum(row["supported_eligible"] for row in reports) == 8
    for row, case in zip(reports, cases, strict=True):
        assert row["eligibility_correct"]
        assert row["extraction_provider"] in {"openai-grounded-v3", "hybrid-grounded-v4"}
        assert not row["extraction_missing_essentials"] and not row["extraction_extra_essentials"]
        assert all(request["status"] == "stop" for stage in ("extraction", "matching") for request in row["requests"][stage])
        assert all(item["source_text"] in case.advert for item in row["extraction_items"])
        assert row["retrieved_evidence_ids"] == sorted(card["id"] for card in case.cards)
        assert not row["unsupported_covered"]
        assert row["grounded_source_facts"] == row["total_source_facts"]
        if case.expects_draft:
            assert row["generation_status"] == "mock_ai_success"
            assert row["word_limit_compliant"]
            assert row["draft_fallback_reason"] is None
        else:
            assert row["decision"] == "SKIP"
            assert row["generation_status"] == "eligibility_stop"
            assert not row["requests"]["writing"]
        covered = {item["requirement"]: item["evidence_ids"] for item in row["audit"] if item["status"] == "covered"}
        for criterion, evidence_ids in case.split_evidence.items():
            assert set(covered[criterion]) == set(evidence_ids)


def test_unconfirmed_education_credential_cannot_dispatch_the_writer():
    from dataclasses import replace

    from backend.tests.synthetic_application_journeys import EDUCATION, QTS

    model = Model("synthetic", Decimal(1), Decimal(1))
    case = replace(EDUCATION, eligibility={**EDUCATION.eligibility, QTS: "unsure"})
    row = evaluate_journey(model, model, Budget(Decimal(".50"), max_calls=2), scenario=case)
    assert row["eligibility_correct"]
    assert row["decision"] == "CONSIDER"
    assert row["generation_status"] == "eligibility_stop"
    assert not row["requests"]["writing"]


def test_replay_live_extraction_items_through_corrected_journey(monkeypatch):
    import json
    from pathlib import Path

    from backend.scripts import evaluate_application_journey as journey

    replay_path = Path(__file__).parent / "fixtures" / "phase6_extraction_replay.json"
    captured = json.loads(replay_path.read_text())
    monkeypatch.setattr(journey, "mock_extraction", lambda scenario, **_: journey.chat_reply({
        "items": captured[scenario.name],
    }))
    model = Model("synthetic", Decimal(1), Decimal(1))
    cases = list(journey.SCENARIOS.values())
    budget = Budget(Decimal(".50"), max_calls=journey.maximum_requests(cases))
    results = [journey.evaluate_journey(model, model, budget, scenario=case) for case in cases]
    assert all(row["eligibility_correct"] for row in results)
    assert all(not row["extraction_missing_essentials"] and not row["extraction_extra_essentials"] for row in results)
    assert sum(row["supported_audited"] or 0 for row in results) == 8
    assert all(not row["unsupported_covered"] for row in results)
    assert all(row["grounded_source_facts"] == row["total_source_facts"] for row in results)
    for case, row in zip(cases, results, strict=True):
        if case.expects_draft:
            assert row["generation_status"] == "mock_ai_success" and row["word_limit_compliant"]
        else:
            assert row["decision"] == "SKIP"
            assert row["generation_status"] == "eligibility_stop"
            assert not row["requests"]["writing"]
        audit = {item["requirement"]: item["evidence_ids"] for item in row["audit"] if item["status"] == "covered"}
        for criterion, cards in case.split_evidence.items():
            assert set(audit[criterion]) == set(cards)


@pytest.mark.parametrize("items", [
    [{"text": "Right to work in the UK", "source_text": "You must confirm your right to work in the UK."}],
    [{"text": "Current Qualified Teacher Status", "source_text": "You must have the right to work in the UK."}],
    [{"text": "Right to work in the UK", "source_text": "You must have the right to work in the UK."},
     {"text": "have the right to work", "source_text": "You must have the right to work in the UK."}],
])
def test_eligibility_binding_rejects_different_sources_mismatched_labels_and_duplicate_answers(items):
    from backend.scripts.evaluate_application_journey import _eligibility_bindings
    from backend.tests.synthetic_application_journeys import RIGHT_TO_WORK

    assert _eligibility_bindings(items, {RIGHT_TO_WORK: "yes"}) == {}


def test_phase7_provider_capture_replays_empty_match_and_blocks_delivery_actor_upgrade(monkeypatch):
    import json
    from copy import deepcopy
    from pathlib import Path
    from types import SimpleNamespace

    from backend.scripts import evaluate_application_journey as journey

    captured = json.loads((Path(__file__).parent / "fixtures" / "phase7_provider_replay.json").read_text())
    model = Model("synthetic-replay", Decimal(1), Decimal(1))
    cases = list(journey.SCENARIOS.values())

    def replay(scenario, writer):
        record = captured[scenario.name]
        monkeypatch.setattr(journey, "mock_extraction", lambda *_args, **_kwargs: journey.chat_reply(record["extraction"]))
        monkeypatch.setattr(journey, "mock_matching", lambda *_args, **_kwargs: journey.chat_reply(record["matching"]))
        monkeypatch.setattr(journey, "mock_response", lambda **_kwargs: SimpleNamespace(
            status="completed", output_text=json.dumps(writer),
        ))
        return journey.evaluate_journey(model, model, budget, scenario=scenario)

    budget = Budget(Decimal(".50"), max_calls=journey.maximum_requests(cases))
    rows = {case.name: replay(case, captured[case.name].get("writing")) for case in cases}
    assert budget.calls == 10
    assert all(row["eligibility_correct"] and not row["extraction_missing_essentials"]
               and not row["extraction_extra_essentials"] and not row["unsupported_covered"] for row in rows.values())
    assert rows["administration"]["generation_status"] == "mock_ai_success"
    assert rows["administration"]["supported_audited"] == 3
    civil = rows["civil-service"]
    assert captured["civil-service"]["matching"]["assessments"][0]["matches"] == []
    assert civil["analysis_provider"] == "structured-evidence-v2"
    assert civil["generation_status"] == "mock_ai_success" and civil["supported_audited"] == 3
    assert next(match for match in civil["matches"] if "formal appeals" in match["requirement"])["strength"] == "missing"
    assert rows["education"]["generation_status"] == "eligibility_stop"
    assert not rows["education"]["requests"]["writing"]
    private = rows["private-sector"]
    assert private["generation_status"] == "fallback"
    assert private["draft_fallback_reason"] == "semantic_delivery_actor_upgrade"
    assert "delivering it" not in private["draft"]
    assert private["supported_audited"] == 2

    modified = deepcopy(captured["private-sector"]["writing"])
    modified["paragraphs"][-1]["text"] = modified["paragraphs"][-1]["text"].replace("delivering", "personally delivering")
    budget = Budget(Decimal(".50"), max_calls=3)
    variant = replay(journey.SCENARIOS["private-sector"], modified)
    assert variant["generation_status"] == "fallback" and variant["supported_audited"] == 2
    assert variant["draft_fallback_reason"] == "semantic_delivery_actor_upgrade"
    assert "personally delivering" not in variant["draft"]

    corrected = deepcopy(captured["private-sector"]["writing"])
    corrected["paragraphs"][-1]["text"] = (
        "I sequenced work orders and completed a shift dispatch checklist. "
        "The dispatch checklist was delivered before midday."
    )
    budget = Budget(Decimal(".50"), max_calls=3)
    verified = replay(journey.SCENARIOS["private-sector"], corrected)
    assert verified["generation_status"] == "mock_ai_success" and verified["supported_audited"] == 2
    assert verified["word_limit_compliant"] and not verified["unsupported_covered"]
    assert verified["grounded_source_facts"] == verified["total_source_facts"] == 9
