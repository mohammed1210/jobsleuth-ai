"""Synthetic handoff and authority controls for the single-model writer evaluation."""

from backend.tests.synthetic_application_journeys import DEADLINE, PRIVATE, SPLIT
from backend.tests.synthetic_multi_essential import ApplicationCase, Example


class OriginalDispatch(ApplicationCase):
    def cards(self):
        return PRIVATE.cards

    def writer_payload(self):
        links = {**PRIVATE.split_evidence, DEADLINE: ("dispatch-report",)}
        return {
            "job": PRIVATE.job,
            "application_type": self.format,
            "word_limit": self.limit,
            "requirements": [
                {"text": criterion, "category": "essential", "match_strength": "strong", "evidence_ids": list(cards)}
                for criterion, cards in links.items()
            ] + [{"text": self.gap, "category": "essential", "match_strength": "missing"}],
            "evidence_cards": self.cards(),
        }


def grounding_case(case_id, role, criterion, situation, action, outcome, markers, gap, prohibited):
    return ApplicationCase(
        case_id, role, "Example Larch Services", "Operations", "Officer", "statement_of_suitability", 140,
        (Example(criterion, situation, action, outcome, markers),), gap, prohibited,
    )


CASES = (
    OriginalDispatch(
        "original-dispatch", PRIVATE.job["title"], PRIVATE.job["organisation"], "Logistics", "Officer",
        PRIVATE.application_type, PRIVATE.word_limit,
        tuple(Example(criterion, "", "", "", PRIVATE.expected_prose[criterion]) for criterion in (SPLIT, DEADLINE)),
        PRIVATE.gap, "I operated powered lifting equipment",
    ),
    grounding_case(
        "team-submission", "Compliance Records Coordinator", "Ability to deliver work on time",
        "A monthly audit pack was due before the compliance review.",
        "I prioritised urgent tasks and completed the audit pack.",
        "The compliance team submitted the audit pack before the scheduled deadline.",
        ("completed the audit pack", "before the scheduled deadline"),
        "Experience signing statutory audit opinions", "I signed statutory audit opinions",
    ),
    grounding_case(
        "unknown-forwarding", "Archive Quality Officer", "Experience checking archive accession records",
        "The register was being prepared for a monthly accession review.",
        "I checked archive accession records and corrected duplicate entries.",
        "The monthly accession summary was forwarded to the registrar.",
        ("accession records", "duplicate entries"),
        "Experience authenticating historical manuscripts", "I authenticated historical manuscripts",
    ),
    grounding_case(
        "manager-approval", "Procurement Support Officer", "Experience reviewing supplier quotes",
        "Two suppliers offered different service terms for a renewed contract.",
        "I reviewed supplier quotes and recommended the supplier with the strongest service terms.",
        "The procurement manager approved the purchase.",
        ("supplier quotes", "recommended"), "Experience exercising delegated purchase approval",
        "I approved the purchase",
    ),
    grounding_case(
        "personal-submission", "Rail Handover Coordinator", "Ability to deliver work on time",
        "The handover report was needed before the late shift started.",
        "I sequenced the outgoing checks, completed the handover report and submitted the report to the shift lead.",
        "The handover report was submitted before the agreed deadline.",
        ("handover report", "submitted"), "Experience authorising signalling repairs", "I authorised signalling repairs",
    ),
    grounding_case(
        "team-dispatch", "Service Incident Coordinator", "Experience reviewing incident records",
        "Duty teams were preparing to hand over a disrupted service.",
        "I reviewed incident records and briefed duty staff about the unresolved calls.",
        "The operations team dispatched a revised briefing before the changeover.",
        ("incident records", "briefed"), "Experience commanding an emergency response",
        "I commanded an emergency response",
    ),
)
