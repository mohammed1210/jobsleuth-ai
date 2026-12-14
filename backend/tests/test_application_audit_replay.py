import json
from pathlib import Path

import pytest

from lib.application_draft import coverage
from lib.application_plan import source_facts
from routes.application_builder import ApplicationEvidence, ApplicationRequirement


REPLAY = json.loads((Path(__file__).parent / "fixtures" / "phase4_writer_replay.json").read_text())


def replay(sample):
    fixture = REPLAY["case_inputs"][sample["case"]]
    cards = [ApplicationEvidence(**card) for card in fixture["evidence_cards"]]
    paragraphs = sample["draft"].split("\n\n")
    if fixture["format"] == "cover_letter":
        paragraphs = paragraphs[1:-1]  # The route adds uncited letter framing.
    requirements = [
        ApplicationRequirement(text=criterion, match_strength="strong", evidence_ids=[card.id])
        for criterion, card in zip(fixture["criteria"][:-1], cards, strict=True)
    ]
    requirements.append(ApplicationRequirement(text=fixture["criteria"][-1]))
    return requirements, [
        {
            "text": prose,
            "supporting_facts": [fact.reference() for fact in source_facts(card)],
            "requirement_indices": [index],
            "evidence_ids": [card.id],
        }
        for index, (card, prose) in enumerate(zip(cards, paragraphs, strict=True))
    ]


@pytest.mark.parametrize("sample", REPLAY["samples"], ids=lambda sample: sample["sample"])
def test_replay_audits_all_three_supported_criteria(sample):
    requirements, paragraphs = replay(sample)
    assert [row["status"] for row in coverage(requirements, paragraphs, exact_prose=False)] == [
        "covered", "covered", "covered", "evidence-gap",
    ]


@pytest.mark.parametrize(("case", "index", "prose"), [
    ("clinic", 0, "I did not answer telephone enquiries. Callers received a confirmed appointment time."),
    ("clinic", 0, "I observed the manager answering telephone enquiries. Callers received a confirmed appointment time."),
    ("clinic", 0, "I answered emails while the manager handled telephone enquiries. Callers received a confirmed appointment time."),
    ("clinic", 0, "I would answer telephone enquiries. Callers received a confirmed appointment time."),
    ("clinic", 0, "I answered telephone enquiries, but callers did not receive a confirmed appointment time."),
    ("civil", 1, "My manager gave urgent tasks priority. The checked bundle was delivered ahead of the scheduled deadline."),
    ("civil", 1, "I did not give urgent tasks priority. The checked bundle was delivered ahead of the scheduled deadline."),
    ("civil", 1, "I gave urgent tasks priority. The checked bundle was delivered after the scheduled deadline."),
    ("civil", 1, "I gave urgent tasks priority. My manager delivered the checked bundle ahead of the scheduled deadline."),
    ("civil", 1, "I gave urgent cases priority. The checked bundle was delivered ahead of the scheduled deadline."),
])
def test_audit_paraphrase_needs_owned_action_and_recorded_result(case, index, prose):
    sample = next(item for item in REPLAY["samples"] if item["case"] == case)
    requirements, paragraphs = replay(sample)
    paragraphs[index]["text"] = prose
    assert coverage(requirements, paragraphs, exact_prose=False)[index]["status"] == "not-used"


def test_paraphrase_cannot_credit_a_different_card():
    sample = next(item for item in REPLAY["samples"] if item["case"] == "clinic")
    requirements, paragraphs = replay(sample)
    paragraphs[0]["evidence_ids"] = paragraphs[1]["evidence_ids"]
    paragraphs[0]["supporting_facts"] = paragraphs[1]["supporting_facts"]
    assert coverage(requirements, paragraphs, exact_prose=False)[0]["status"] == "not-used"
