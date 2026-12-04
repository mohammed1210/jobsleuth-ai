"""Negative controls and planning regressions beyond the scored vacancy fixtures."""

import json
from types import SimpleNamespace

import openai
import pytest
from fastapi.testclient import TestClient

from backend.main import app
from lib import application_ai
from lib.application_grounding import validate_ai_paragraph, validate_ai_paragraph_detailed
from lib.application_plan import plan_application
from lib.evidence_matching import deterministic_match
from lib.vacancy_extraction import deterministic_extract
from routes.application_builder import ApplicationEvidence, ApplicationRequirement

HEADERS = {"Authorization": "Bearer valid_token"}
client = TestClient(app)


@pytest.mark.parametrize(("criterion", "actions", "outcome"), [
    (
        "Attention to detail and ability to work to deadlines",
        ["I checked the figures, the duty officer corrected the return and submitted it."],
        "The return was submitted before the deadline.",
    ),
    (
        "Attention to detail and ability to work to deadlines",
        ["I completed and submitted the records."],
        "The records were submitted before the deadline.",
    ),
    (
        "Experience supervising staff",
        ["I supervised the repair project alongside staff and reported to the workshop manager."],
        "The workshop manager allocated the staff.",
    ),
    (
        "Leadership experience in a primary school setting",
        ["I led colleagues at a secondary school."],
        "The secondary school adopted the plan.",
    ),
    (
        "Experience checking accessibility inspection records",
        ["I checked training notes about accessibility inspection records."],
        "The inspector checked and signed the official records.",
    ),
    (
        "Experience of office administration and ability to answer telephone enquiries",
        ["I updated records in a spreadsheet and answered written enquiries."],
        "The office used the updated records.",
    ),
    (
        "Ability to communicate with patients and administer medication",
        ["I explained the appointment process to patients and contacted colleagues."],
        "Patients found their waiting area.",
    ),
])
def test_adjacent_or_observed_evidence_does_not_establish_the_full_criterion(criterion, actions, outcome):
    card = ApplicationEvidence(id="adjacent", situation="The candidate was asked to help a team.",
                               actions=actions, outcome=outcome)
    assert deterministic_match(criterion, card)["strength"] != "strong"


def test_professional_registration_requires_confirmation_and_cannot_be_drafted_from_adjacent_experience(monkeypatch):
    criterion = "Current HCPC registration"
    extracted = deterministic_extract(f"Clinical service post\n\nEssential requirements\n- {criterion}")
    assert any(item["text"] == criterion and item["category"] == "eligibility" for item in extracted)
    card = ApplicationEvidence(
        id="support", title="Healthcare support", situation="A regulated practitioner was on duty.",
        actions=["I reviewed the department's HCPC registration records."],
        outcome="The registered supervisor checked the register.",
    )
    assert deterministic_match(criterion, card)["strength"] == "missing"
    monkeypatch.setattr("routes.vacancy_analysis.semantic_assess_batch", lambda entries: None)
    for answer, status in [("yes", "met"), ("no", "not-met"), ("unsure", "unconfirmed")]:
        result = client.post("/vacancy-analysis", headers=HEADERS, json={
            "job": {"title": "Clinical services"},
            "requirements": [{"text": criterion, "category": "eligibility", "eligibility_answer": answer}],
            "evidence_cards": [card.model_dump()],
        }).json()
        assert result["requirements"][0]["status"] == status
        assert (result["decision"] == "SKIP") == (answer == "no")

    monkeypatch.setattr("routes.application_builder.semantic_application_draft", lambda *a, **k: (None, "offline"))
    result = client.post("/application-builder", headers=HEADERS, json={
        "requirements": [{"text": criterion, "match_strength": "strong", "evidence_ids": [card.id]}],
        "evidence_cards": [card.model_dump()],
    }).json()
    assert result["can_generate"] is False
    assert result["draft"] == ""


def test_manager_approval_cannot_be_attributed_to_the_candidate():
    card = ApplicationEvidence(
        id="ownership",
        actions=["I compared supplier quotes, then the unit manager approved the purchase."],
        outcome="The approved purchase order was issued.",
    )
    paragraph = {
        "text": "I compared supplier quotes and I approved the purchase.",
        "requirement_indices": [0],
        "evidence_ids": [card.id],
        "supporting_facts": [{"evidence_id": card.id, "field": "actions", "text": card.actions[0]}],
    }
    assert validate_ai_paragraph(paragraph, {card.id: card}, 1) is None


def test_plan_revalidates_facts_and_uses_affordable_essential_evidence_before_optional_text():
    long = ApplicationEvidence(
        id="long", situation="The team was preparing for a compliance review.",
        actions=["I reviewed inventory logs and " + "compared the details with the prior shipment " * 3],
        outcome="The corrected inventory logs were sent for review.",
    )
    short = ApplicationEvidence(
        id="short", situation="The warehouse was preparing for a review.",
        actions=["I reviewed inventory logs and highlighted gaps.", "I stored obsolete paperwork in the archive."],
        outcome="The officer verified the missing references.",
    )
    visits = ApplicationEvidence(
        id="visits", situation="The reception desk was busy.",
        actions=["I checked visitor booking records and notified the desk team."],
        outcome="Visitors were directed to the correct rooms.",
    )
    optional = ApplicationEvidence(
        id="optional", situation="A visitor asked about an appointment.",
        actions=["I answered telephone enquiries about booking changes."],
        outcome="Callers received revised times.",
    )
    requirements = [
        ApplicationRequirement(text="Experience reviewing inventory logs", match_strength="strong",
                               evidence_ids=["long", "short"], evidence_facts=[{
                                   "evidence_id": "short", "facts": [
                                       {"field": "actions", "text": "I invented a qualification."},
                                   ],
                               }]),
        ApplicationRequirement(text="Experience checking visitor booking records", match_strength="strong",
                               evidence_ids=["visits"]),
        ApplicationRequirement(text="Confident telephone manner", match_strength="strong", category="desirable",
                               evidence_ids=["optional"]),
    ]
    cards = {card.id: card for card in (long, short, visits, optional)}
    plan = plan_application(requirements, cards, 46)
    assert set(plan.criteria) == {0, 1}
    assert plan.criteria[0].evidence_ids == ("short",)
    assert plan.criteria[1].evidence_ids == ("visits",)
    assert all(bundle.verified for bundle in plan.criteria.values())
    assert {fact.text for fact in plan.criteria[0].facts if fact.field == "actions"} == {short.actions[0]}
    assert sum(fact.words for group in plan.groups.values() for fact in group) <= 46


def test_semantic_writer_cannot_turn_unplanned_source_facts_into_criterion_support(monkeypatch):
    card = ApplicationEvidence(
        id="case", situation="The audit lead requested a review.",
        actions=["I checked visitor booking records.", "I labelled stationery boxes in the cupboard."],
        outcome="The reception team corrected the entries.",
    )
    requirement = ApplicationRequirement(text="Experience checking visitor booking records", match_strength="strong",
                                         evidence_ids=[card.id])
    cards = {card.id: card}
    plan = plan_application([requirement], cards, 100)

    def respond(**request):
        supplied = json.loads(request["input"])
        assert supplied["requirements"][0]["planned_fact_ids"]
        assert all(fact["text"] != card.actions[1] for fact in supplied["evidence_cards"][0]["facts"])
        return SimpleNamespace(status="completed", output_text=json.dumps({"paragraphs": [{
            "text": card.actions[1], "requirement_indices": [0],
            "evidence_ids": [card.id], "supporting_fact_ids": [f"{card.id}:actions:1"],
        }]}))

    monkeypatch.setattr(application_ai.settings, "OPENAI_API_KEY", "synthetic-plan-key")
    monkeypatch.setattr(openai, "OpenAI", lambda **kw: SimpleNamespace(responses=SimpleNamespace(create=respond)))
    paragraphs, reason = application_ai.semantic_application_draft(
        [requirement], cards, "Visitor Services Officer", "Example Venue", "criteria_response", 100, plan=plan,
    )
    assert paragraphs is None
    assert reason == "no_validated_paragraphs_invalid_fact_ids"


@pytest.mark.parametrize("clause", [
    "I reviewed neither inventory logs nor shipment records.",
    "I reviewed no inventory logs.",
    "I never reviewed inventory logs.",
])
def test_negated_inventory_review_is_neither_strong_nor_covered(monkeypatch, clause):
    criterion = "Experience reviewing inventory logs"
    card = ApplicationEvidence(
        id="negated", situation="The team discussed reviewing inventory logs.",
        actions=[clause], outcome="Inventory logs were passed to another officer.",
    )
    assert deterministic_match(criterion, card)["strength"] != "strong"
    monkeypatch.setattr("routes.application_builder.semantic_application_draft", lambda *a, **k: (None, "offline"))
    result = client.post("/application-builder", headers=HEADERS, json={
        "requirements": [{"text": criterion, "match_strength": "strong", "evidence_ids": [card.id]}],
        "evidence_cards": [card.model_dump()],
    }).json()
    assert result["coverage"][0]["status"] != "covered"


@pytest.mark.parametrize(("record", "prose", "allowed"), [
    (
        "I compared supplier quotes and approved the purchase.",
        "I approved the purchase after comparing supplier quotes.",
        True,
    ),
    (
        "I compared supplier quotes, then the unit manager approved the purchase.",
        "I compared supplier quotes and approved the purchase.",
        False,
    ),
    (
        "I asked the unit manager to compare supplier quotes and approve the purchase.",
        "I approved the purchase after comparing supplier quotes.",
        False,
    ),
    (
        "I compared supplier quotes and approved neither purchase.",
        "I approved the purchase after comparing supplier quotes.",
        False,
    ),
])
def test_authority_coordination_requires_the_same_affirmative_actor(record, prose, allowed):
    card = ApplicationEvidence(id="ownership", actions=[record])
    paragraph = {
        "text": prose,
        "requirement_indices": [0],
        "evidence_ids": [card.id],
        "supporting_facts": [{"evidence_id": card.id, "field": "actions", "text": record}],
    }
    assert (validate_ai_paragraph(paragraph, {card.id: card}, 1) is not None) is allowed


def test_semantic_upgrade_cannot_use_negated_facts_beside_unrelated_positive_action(monkeypatch):
    criterion = "Experience reviewing inventory logs"
    denied = "I reviewed neither inventory logs nor shipment records."
    card = ApplicationEvidence(
        id="mixed", situation="The team discussed reviewing inventory logs.",
        actions=[denied, "I arranged a routine team meeting."],
        outcome="Inventory logs were passed to another officer.",
    )

    def semantic(entries):
        assert entries
        return {0: {card.id: {
            "strength": "strong", "score": 95, "confidence": .95, "why": "Cited a negated action.", "gaps": [],
            "supporting_facts": [{"field": "actions", "text": denied}], "signals": {},
        }}}

    monkeypatch.setattr("routes.vacancy_analysis.semantic_assess_batch", semantic)
    data = client.post("/vacancy-analysis", headers=HEADERS, json={
        "job": {"title": "Records Officer"},
        "requirements": [{"text": criterion, "category": "essential"}],
        "evidence_cards": [card.model_dump()],
    }).json()
    assert data["requirements"][0]["match_strength"] == "partial"
    assert any("disclaim" in gap for gap in data["requirements"][0]["evidence"][0]["gaps"])


@pytest.mark.parametrize(("record", "prose", "allowed"), [
    ("I compared supplier quotes.", "For this task I approved the purchase.", False),
    ("I compared supplier quotes.", "For this task I subsequently compared the prices and approved the purchase.", False),
    ("I compared supplier quotes.", "After comparing quotes I compared the terms and approved the purchase.", False),
    ("I compared supplier quotes.", "For this task I approved the purchase, but I did not set the delivery date.", False),
    ("I compared supplier quotes.", "I approved the purchase, which did not exceed the budget.", False),
    ("I compared supplier quotes.", "I approved the purchase without exceeding the budget.", False),
    ("I compared supplier quotes.", "I compared supplier quotes and approved the purchase without exceeding the budget.", False),
    ("I compared supplier quotes.", "I compared supplier quotes without exceeding the budget and approved the purchase.", False),
    ("I compared supplier quotes.", "I compared supplier quotes without exceeding the budget, but I approved the purchase.", False),
    ("I compared supplier quotes.", "I did not approve the purchase without exceeding the budget.", True),
    ("I compared supplier quotes.", "I recommended it, but the manager approved it without exceeding the budget.", True),
    ("I compared supplier quotes.", "I worked without approving the purchase.", True),
    ("I compared supplier quotes.", "I approved the purchase, which didn’t exceed the budget.", False),
    ("I compared supplier quotes.", "I approved the purchase, which never exceeded the budget.", False),
    ("I compared supplier quotes.", "I approved the purchase, which breached no compliance rules.", False),
    ("I compared supplier quotes.", "I approved the purchase, which cleared compliance without incident.", False),
    ("I compared supplier quotes.", "I did not approve the purchase, which did not exceed the budget.", True),
    ("I compared supplier quotes.", "I had the manager approve the purchase, which did not exceed the budget.", True),
    (
        "I compared supplier quotes and approved the purchase.",
        "I approved the purchase, which did not exceed the budget.",
        True,
    ),
    (
        "I compared supplier quotes and approved the purchase.",
        "I approved the purchase, which did not exceed the budget, and I authorised the transfer.",
        False,
    ),
    (
        "I compared supplier quotes.",
        "I compared supplier quotes, which did not exceed the budget, and approved the purchase.",
        False,
    ),
    ("I compared supplier quotes.", "For this task I did not approve the purchase.", True),
    ("I compared supplier quotes.", "For this task the manager approved the purchase.", True),
    ("I compared supplier quotes and approved the purchase.", "For this task I approved the purchase.", True),
])
def test_introductory_prose_cannot_hide_an_unsupported_authority_claim(record, prose, allowed):
    card = ApplicationEvidence(id="authority", actions=[record])
    paragraph = {
        "text": prose, "requirement_indices": [0], "evidence_ids": [card.id],
        "supporting_facts": [{"evidence_id": card.id, "field": "actions", "text": record}],
    }
    assert (validate_ai_paragraph(paragraph, {card.id: card}, 1) is not None) is allowed


@pytest.mark.parametrize(("prose", "claimed"), [
    ("I approved the purchase.", True),
    ("I approved the purchase because it did not exceed the budget.", True),
    ("I approved the purchase, which did not exceed the budget.", True),
    ("Having reviewed the quotations, I personally approved the purchase.", True),
    ("I, after comparing the quotations, approved the purchase.", True),
    ("I—after comparing the quotations—approved the purchase.", True),
    ("I did not approve the first request: I approved the purchase afterwards.", True),
    ("I did not approve the first request—I approved the purchase afterwards.", True),
    ("I compared the quotes and, despite the lack of a cost estimate, approved the purchase.", True),
    ("Although neither quote was under budget, I approved the purchase.", True),
    ("When no exceptions remained, I had already approved the purchase.", True),
    ("I approved the purchase even though I did not negotiate the price.", True),
    ("I reviewed neither quote, but subsequently approved the purchase.", True),
    ("I didn't compare quotations and then personally approved the purchase.", True),
    ("I not only compared offers but also approved the purchase.", True),
    ("The purchase was personally approved by me.", True),
    ("The purchase had already been approved by me.", True),
    ("The purchase was reviewed by me and I personally approved it.", True),
    ("I compared the prices for the purchase, which was approved by me.", True),
    ("I approved the purchase without seeking a second opinion.", True),
    ("I compared supplier quotes. I approved the purchase in case prices increased.", True),
    ("In case prices increased, I approved the purchase.", True),
    ("I approved the purchase as a precaution in case prices increased.", True),
    ("Keep the quotes in case I approve the purchase.", False),
    ("I did not approve the purchase.", False),
    ("I, without approving the purchase, compared quotations.", False),
    ("I did not approve the purchase: I only compared the quotations.", False),
    ("Despite the recommendation, I hadn’t personally approved the purchase.", False),
    ("I have never approved a purchase on this account.", False),
    ("I never compared, reviewed or approved the purchase.", False),
    ("The purchase was never approved by me.", False),
    ("The purchase never was approved by me.", False),
    ("The purchase wasn't approved by me.", False),
    ("The purchase had not been approved by me.", False),
    ("No purchases were approved by me.", False),
    ("Neither purchase was approved by me.", False),
    ("None of the purchases were approved by me.", False),
    ("No purchases that were approved by me were recorded in the register.", False),
    ("The purchase was reviewed by me and approved afterwards.", False),
    ("The purchase would have been approved by me.", False),
    ("The purchase could be examined and be approved by me.", False),
    ("I didn't review or approve the purchase.", False),
    ("I reviewed the quotations but approved no purchases.", False),
    ("I reviewed the quotes while the team approved the purchase.", False),
    ("I compared offers because the manager reviewed the terms and approved the purchase.", False),
    ("I compared offers because the manager did review the terms and approved the purchase.", False),
    ("I compared the quotes, and the project team approved the purchase.", False),
    ("I asked the manager to review the quotes and approve the purchase.", False),
    ("If funding were confirmed, I would personally approve the purchase.", False),
    ("I might have approved the purchase under a different policy.", False),
    ("I would never approve the purchase unless the budget increased.", False),
    ("If there were still a vacancy, I would review it, but I approved the purchase this morning.", True),
    ("I could recommend a supplier. I approved the purchase once funds were released.", True),
])
def test_purchase_approval_polarity_and_actor_apply_to_both_draft_and_evidence(prose, claimed):
    comparison = "I compared supplier quotes."
    approval = "I approved the purchase."

    def validate(record, draft):
        card = ApplicationEvidence(id="authority", actions=[record])
        return validate_ai_paragraph_detailed({
            "text": draft,
            "requirement_indices": [0],
            "evidence_ids": [card.id],
            "supporting_facts": [{"evidence_id": card.id, "field": "actions", "text": record}],
        }, {card.id: card}, 1)[1]

    # A claim needs candidate-owned source support. An affirmative source
    # remains usable even if a different predicate in the same sentence is negated.
    assert validate(comparison, prose) == ("authority_upgrade" if claimed else "ok")
    assert validate(prose, approval) == ("ok" if claimed else "authority_upgrade")
    assert validate(approval, prose) == "ok"


@pytest.mark.parametrize(("record", "prose", "reason"), [
    ("The pack was checked by me and delivered before noon.",
     "I checked the pack and delivered it before noon.", "delivery_actor_upgrade"),
    ("No packs were delivered by me.", "I delivered the pack before noon.", "delivery_actor_upgrade"),
    ("The pack could be checked and be delivered by me.",
     "I delivered the pack before noon.", "delivery_actor_upgrade"),
    ("I checked the pack.", "The pack had been delivered by me before noon.", "delivery_actor_upgrade"),
    ("I checked the pack.", "The pack was not delivered by me before noon.", "ok"),
    ("I checked the pack.", "I confirmed the pack was delivered by me before noon.", "delivery_actor_upgrade"),
    ("I checked the pack.", "I confirmed the pack had not been delivered by me before noon.", "ok"),
    ("I checked the pack.", "I checked the pack, which was delivered by me before noon.", "delivery_actor_upgrade"),
    ("I checked the pack and found no errors.",
     "I found no errors in the pack that was delivered by me before noon.", "delivery_actor_upgrade"),
    ("I checked the pack.", "I checked the pack, which was never delivered by me.", "ok"),
    ("I checked the pack.", "I confirmed that no packs were delivered by me before noon.", "ok"),
    ("I checked the pack.", "I did not confirm that the pack was delivered by me.", "ok"),
    ("The pack was checked by me and I delivered it before noon.", "I delivered the pack before noon.", "ok"),
    ("The pack had been delivered by me before noon.", "I delivered the pack before noon.", "ok"),
])
def test_passive_attribution_in_delivery_checks(record, prose, reason):
    card = ApplicationEvidence(id="delivery", actions=[record], outcome="The pack was delivered before noon.")
    assert validate_ai_paragraph_detailed({
        "text": prose,
        "requirement_indices": [0],
        "evidence_ids": [card.id],
        "supporting_facts": [{"evidence_id": card.id, "field": "actions", "text": record}],
    }, {card.id: card}, 1)[1] == reason


@pytest.mark.parametrize(("action", "supported"), [
    ("I updated booking records without errors and arranged staff meetings.", True),
    ("I updated booking records and found no errors.", True),
    ("I did not update booking records and found no errors.", False),
    ("I updated no booking records without errors.", False),
    ("I worked without updating booking records.", False),
])
def test_negation_of_an_error_preserves_only_the_actual_admin_action(monkeypatch, action, supported):
    criterion = "Experience of office administration"
    card = ApplicationEvidence(
        id="accuracy", situation="The office was reviewing the booking register.",
        actions=[action], outcome="The office manager received the booking register.",
    )
    assert (deterministic_match(criterion, card)["strength"] == "strong") is supported
    monkeypatch.setattr("routes.application_builder.semantic_application_draft", lambda *a, **k: (None, "offline"))
    result = client.post("/application-builder", headers=HEADERS, json={
        "requirements": [{"text": criterion, "match_strength": "strong", "evidence_ids": [card.id]}],
        "evidence_cards": [card.model_dump()],
    }).json()
    assert (result["coverage"][0]["status"] == "covered") is supported


@pytest.mark.parametrize(("prose", "action", "allowed"), [
    ("I completed the checklist. It was delivered before midday.", "I completed the checklist.", True),
    ("I completed the checklist, delivering it before midday.", "I completed the checklist.", False),
    ("After checking the list I delivered it.", "I completed the checklist.", False),
    ("I completed the checklist and delivered it before midday.", "I completed the checklist and delivered it.", True),
    ("I completed the checklist and delivered it before midday.", "I completed the checklist and did not deliver it.", False),
])
def test_passive_delivery_needs_cited_candidate_ownership(prose, action, allowed):
    card = ApplicationEvidence(id="dispatch", actions=[action], outcome="The checklist was delivered before midday.")
    paragraph = {
        "text": prose, "requirement_indices": [0], "evidence_ids": [card.id],
        # The control omits the outcome citation. Omitting it cannot authorise an actor change.
        "supporting_facts": [{"evidence_id": card.id, "field": "actions", "text": action}],
    }
    assert (validate_ai_paragraph(paragraph, {card.id: card}, 1) is not None) is allowed


@pytest.mark.parametrize(("source", "outcome", "prose", "allowed"), [
    ("I completed the list.", "The list was delivered.", "I completed the list, personally delivering it.", False),
    ("I completed the list.", "The list was delivered.", "I completed the list before directly handing it over.", False),
    ("I completed the list.", "The list was delivered.", "I completed the list. It was delivered by me.", False),
    ("I completed the list.", "The list was delivered.", "I completed the list. It reached the receiving desk.", True),
    ("I completed the pack.", "The compliance team submitted the pack.", "I completed the pack and later submitted it.", False),
    ("I completed the pack.", "The compliance team submitted the pack.",
     "I completed the pack. I took responsibility for submitting it.", False),
    ("I completed the pack.", "The compliance team submitted the pack.",
     "I completed the pack, and the compliance team submitted it.", True),
    ("I completed the pack and personally submitted it.", "The pack was submitted before noon.",
     "I completed the pack, subsequently submitting it before noon.", True),
    ("I completed the pack and submitted it.", "The pack was submitted before noon.",
     "The pack was submitted by me before noon.", True),
    ("I completed the pack and did not submit it.", "The pack was submitted before noon.",
     "I completed the pack, personally submitting it before noon.", False),
    ("I watched the coordinator submit the pack.", "The pack was submitted by the coordinator.",
     "I observed the coordinator. I subsequently submitted the pack.", False),
    ("I reviewed the records.", "The team dispatched the updated briefing.",
     "I reviewed the records. The team sent the updated briefing.", True),
    ("I reviewed the records.", "The team dispatched the updated briefing.",
     "I reviewed the records and personally forwarded the briefing.", False),
])
def test_handoff_attribution_preserves_actor_through_paraphrases(source, outcome, prose, allowed):
    card = ApplicationEvidence(id="handoff", actions=[source], outcome=outcome)
    paragraph = {
        "text": prose, "requirement_indices": [0], "evidence_ids": [card.id],
        "supporting_facts": [
            {"evidence_id": card.id, "field": "actions", "text": source},
            {"evidence_id": card.id, "field": "outcome", "text": outcome},
        ],
    }
    assert (validate_ai_paragraph(paragraph, {card.id: card}, 1) is not None) is allowed


@pytest.mark.parametrize(("other_action", "text", "cite_other_action", "expected"), [
    pytest.param("I delivered the report to the director.",
                 "I checked the pack. In a separate assignment, I delivered the report to the director.", True, "ok",
                 id="reviewed-separate-incident"),
    pytest.param("I delivered the report to the director.",
                 "I checked the pack and delivered it to the director.", True, "delivery_actor_upgrade",
                 id="same-verb-different-object"),
    pytest.param("I delivered the report to the director.",
                 "I delivered the report to the director.", False, "delivery_actor_upgrade", id="uncited-action"),
    pytest.param("I delivered the report to the director.",
                 "I delivered the report to the auditor.", True, "delivery_actor_upgrade", id="wrong-recipient"),
    pytest.param("I delivered the report to the director.",
                 "In a separate assignment, I delivered the report to the director and the auditor.", True,
                 "delivery_actor_upgrade", id="reviewed-additional-recipient"),
    pytest.param("I delivered the report to the director and the auditor.",
                 "I delivered the report to both the auditor and the director.", True, "ok", id="same-recipient-set"),
    pytest.param("I delivered the report to the director and the auditor.",
                 "I delivered the report to the director, the auditor, and the registrar.", True,
                 "delivery_actor_upgrade", id="unsupported-oxford-list-recipient"),
    pytest.param("I delivered the report to the director.",
                 "I delivered the report to the director as well as the auditor.", True,
                 "delivery_actor_upgrade", id="unsupported-additive-recipient"),
    pytest.param("I delivered the report to the director along with the registrar.",
                 "I delivered the report to the director along with the auditor.", True,
                 "delivery_actor_upgrade", id="changed-additive-recipient"),
    pytest.param("I delivered the report to the director and the registrar.",
                 "I delivered the report to the director but also to the auditor.", True,
                 "delivery_actor_upgrade", id="unsupported-contrastive-addition"),
    pytest.param("I delivered the report to the director.",
                 "I delivered the report to the director, and the director filed it.", True,
                 "ok", id="following-clause-is-not-an-additional-recipient"),
    pytest.param("I delivered the report to the director.",
                 "I delivered the report to the director, who filed it.", True,
                 "ok", id="relative-clause-is-not-an-additional-recipient"),
    pytest.param("I checked the report. I delivered the report to the director.",
                 "I delivered the report to the director, having checked it.", True,
                 "ok", id="reviewed-participial-adjunct-is-not-a-recipient"),
    pytest.param("I checked the report. I delivered the report to the director.",
                 "I delivered the report to the director, checking it as I went.", True,
                 "ok", id="ordinary-participle-is-not-a-recipient"),
    pytest.param("I delivered the report to the director.",
                 "I delivered the report to the director, training lead, and auditor.", True,
                 "delivery_actor_upgrade", id="recipient-title-with-ing-is-still-a-recipient"),
    pytest.param("I delivered the report to the director, the auditor or the registrar.",
                 "I delivered the report to the auditor.", True,
                 "delivery_actor_upgrade", id="alternative-list-does-not-prove-a-specific-recipient"),
    pytest.param("I delivered the report to the director.",
                 "The report was delivered to the director and the auditor by me.", True,
                 "delivery_actor_upgrade", id="passive-agent-after-recipient-list"),
    pytest.param("I delivered the report to the director and the auditor.",
                 "The report was delivered to the director and the auditor by me.", True,
                 "ok", id="verified-passive-agent-after-recipient-list"),
    pytest.param("I delivered the report to the director and the auditor.",
                 "I delivered the report to the director and the auditor and submitted it to the registrar.", True,
                 "delivery_actor_upgrade", id="separate-handoff-after-recipient-list"),
    pytest.param("I completed the report and delivered it to the director.",
                 "I completed the report and handed it over to the director.", True, "ok", id="local-coreference"),
    pytest.param("I helped the supervisor. The report was delivered by the team.",
                 "I delivered the report.", True, "delivery_actor_upgrade", id="different-actor"),
    pytest.param("I delivered the pack.", "I delivered the pack.", True, "delivery_actor_upgrade",
                 id="same-object-on-two-incidents"),
    pytest.param("The report was checked or delivered by me.", "I delivered the report.", True,
                 "delivery_actor_upgrade", id="disjunctive-actor-or-action"),
    pytest.param("The report was delivered by me.", "I delivered the report in case the system failed.", True, "ok",
                 id="passive-to-active-precaution"),
    pytest.param("I prepared the report.", "The report was delivered to the director by me.", True,
                 "delivery_actor_upgrade", id="passive-agent-after-recipient"),
    pytest.param("The report was delivered to the director by me.", "I delivered the report to the director.", True,
                 "ok", id="verified-passive-agent-after-recipient"),
    pytest.param("The report was delivered to the director, but not by me.", "I delivered the report.", True,
                 "delivery_actor_upgrade", id="disclaimed-passive-agent"),
    pytest.param("I checked the report.", "I delivered the report in case the system failed.", True,
                 "delivery_actor_upgrade", id="precaution-does-not-hide-handoff"),
    pytest.param("I downloaded the report.", "I delivered the report if the system failed.", True, "ok",
                 id="true-condition-does-not-assert-delivery"),
])
def test_sensitive_handoff_is_bound_to_one_cited_incident(other_action, text, cite_other_action, expected):
    cards = {
        "first": ApplicationEvidence(id="first", actions=["I checked the pack."],
                                     outcome="The pack was delivered before noon."),
        "second": ApplicationEvidence(id="second", actions=[other_action]),
    }
    facts = [{"evidence_id": "first", "field": "actions", "text": "I checked the pack."}]
    if cite_other_action:
        facts.append({"evidence_id": "second", "field": "actions", "text": other_action})
    assert validate_ai_paragraph_detailed({
        "text": text, "requirement_indices": [0], "evidence_ids": list(cards), "supporting_facts": facts,
    }, cards, 1)[1] == expected


@pytest.mark.parametrize(("recorded", "quoted", "text", "expected"), [
    ("I approved the training request.", "I approved the training request.",
     "I approved the capital purchase.", "authority_upgrade"),
    ("The manager approved the purchase.", "approved the purchase.",
     "I approved the purchase.", "authority_upgrade"),
    ("I never approved the invoice.", "approved the invoice.",
     "I approved the invoice.", "authority_upgrade"),
    ("I could have approved the invoice.", "approved the invoice.",
     "I approved the invoice.", "authority_upgrade"),
    ("I reviewed the invoice and approved the travel request.", "I reviewed the invoice",
     "I approved the travel request.", "authority_upgrade"),
    ("I reviewed the invoice and approved the travel request.", "approved the travel request",
     "I approved the travel request.", "ok"),
])
def test_authority_uses_the_cited_action_and_its_original_context(recorded, quoted, text, expected):
    card = ApplicationEvidence(id="authority", actions=[recorded])
    assert validate_ai_paragraph_detailed({
        "text": text, "requirement_indices": [0], "evidence_ids": [card.id],
        "supporting_facts": [{"evidence_id": card.id, "field": "actions", "text": quoted}],
    }, {card.id: card}, 1)[1] == expected


@pytest.mark.parametrize(("recorded", "quoted", "text", "expected"), [
    pytest.param("I completed the pack and submitted it to the director.", "submitted it to the director.",
                 "I submitted the pack to the director.", "ok", id="reviewed-pronoun-in-exact-quote"),
    pytest.param("I completed the pack and did not submit it to the director.", "submit it to the director.",
                 "I submitted the pack to the director.", "delivery_actor_upgrade", id="quote-cannot-hide-negation"),
    pytest.param("I completed the pack and the manager submitted it to the director.", "submitted it to the director.",
                 "I submitted the pack to the director.", "delivery_actor_upgrade", id="quote-cannot-switch-actor"),
    pytest.param("I completed the pack and could have submitted it to the director.", "submitted it to the director.",
                 "I submitted the pack to the director.", "delivery_actor_upgrade", id="quote-cannot-hide-modality"),
    pytest.param("I completed the pack and submitted it to the director. I submitted the memo to the auditor.",
                 "submitted it to the director.", "I submitted the memo to the auditor.",
                 "delivery_actor_upgrade", id="quote-cannot-borrow-neighbouring-predicate"),
    pytest.param("I completed the pack and submitted it to the director. I completed the memo and submitted it to the director.",
                 "submitted it to the director.", "I submitted the pack to the director.",
                 "delivery_actor_upgrade", id="repeated-quote-has-ambiguous-antecedent"),
    pytest.param("I completed the pack and submitted it to the director and the auditor.", "submitted it to the director",
                 "I submitted the pack to the director and the auditor.",
                 "delivery_actor_upgrade", id="quote-cannot-borrow-uncited-recipient"),
    pytest.param("I completed the pack and submitted it to the director and the auditor.",
                 "submitted it to the director and the auditor.", "I submitted the pack to the auditor.",
                 "ok", id="complete-quote-supports-each-recipient"),
])
def test_handoff_quote_keeps_original_scope_and_exact_predicate(recorded, quoted, text, expected):
    card = ApplicationEvidence(id="handoff", actions=[recorded])
    assert validate_ai_paragraph_detailed({
        "text": text, "requirement_indices": [0], "evidence_ids": [card.id],
        "supporting_facts": [{"evidence_id": card.id, "field": "actions", "text": quoted}],
    }, {card.id: card}, 1)[1] == expected
