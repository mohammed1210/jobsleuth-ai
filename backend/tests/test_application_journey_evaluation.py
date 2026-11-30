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
