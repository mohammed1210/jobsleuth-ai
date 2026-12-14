"""Application journey cases, including evidence gaps and an eligibility stop."""

from dataclasses import dataclass, field

from backend.tests.synthetic_multi_essential import CASES


RIGHT_TO_WORK = "You must have the right to work in the UK."


@dataclass(frozen=True)
class JourneyCase:
    name: str
    job: dict
    advert: str
    cards: list[dict]
    expected_prose: dict[str, tuple[str, ...]]
    eligibility: dict[str, str]
    word_limit: int = 200
    application_type: str = "statement_of_suitability"
    gap: str | None = None
    split_evidence: dict[str, tuple[str, ...]] = field(default_factory=dict)

    @property
    def essentials(self):
        return {*self.expected_prose, self.gap} if self.gap else set(self.expected_prose)

    @property
    def expects_draft(self):
        return all(answer == "yes" for answer in self.eligibility.values())


def authored_advert(job, summary, essentials, eligibility, instruction):
    criteria = "\n".join(f"- {item}" for item in essentials)
    requirements = "\n".join(f"- {item}" for item in eligibility)
    return (
        f"{job['title']}\n{job['organisation']}\n\n{summary}\n\n"
        f"Essential requirements\n{criteria}\n\nEligibility\n{requirements}\n\n"
        f"How to apply\n{instruction}\n"
    )


civil = next(case for case in CASES if case.id == "civil")
CIVIL = JourneyCase(
    "civil-service", {"title": civil.role, "organisation": civil.employer}, civil.advert, civil.cards(),
    {example.criterion: example.prose_markers for example in civil.examples}, {RIGHT_TO_WORK: "yes"},
    word_limit=civil.limit, application_type=civil.format, gap=civil.gap,
)

SCHOOL = {"title": "Year Five Class Teacher", "organisation": "Example Rowan Primary School"}
QTS = "You must hold current Qualified Teacher Status."
SCHOOL_CRITERION = "Experience reviewing pupil attendance records"
EDUCATION = JourneyCase(
    "education", SCHOOL,
    authored_advert(
        SCHOOL, "The post covers a mixed-ability Year Five class and includes liaison with the attendance lead.",
        [SCHOOL_CRITERION], [RIGHT_TO_WORK, QTS], "Submit a supporting statement of up to 200 words.",
    ),
    [{
        "id": "attendance", "title": "Reviewing the school attendance register",
        "situation": "The primary school attendance lead was preparing for a termly review.",
        "actions": ["I reviewed pupil attendance records and flagged unexplained entries."],
        "outcome": "The attendance lead followed up the unexplained entries with families.",
    }],
    {SCHOOL_CRITERION: ("reviewed pupil attendance records",)},
    {RIGHT_TO_WORK: "yes", QTS: "no"},
)

WAREHOUSE = {"title": "Dispatch Quality Coordinator", "organisation": "Example Beacon Distribution"}
SPLIT = "Experience inspecting pallet condition records as well as ability to brief dispatch supervisors"
DEADLINE = "Ability to deliver work on time"
GAP = "Experience operating powered lifting equipment"
PRIVATE = JourneyCase(
    "private-sector", WAREHOUSE,
    authored_advert(
        WAREHOUSE, "The dispatch team checks outbound records and coordinates handovers across local depots.",
        [SPLIT, DEADLINE, GAP], [RIGHT_TO_WORK], "Submit a supporting statement of up to 160 words.",
    ),
    [
        {"id": "pallets", "title": "Checking outbound conditions",
         "situation": "A depot investigated recurring damage during transfers.",
         "actions": ["I inspected pallet condition records and flagged missing damage entries."],
         "outcome": "The stock controller updated the transfer log."},
        {"id": "briefing", "title": "Briefing supervisors for a revised handover",
         "situation": "A separate depot revised its dispatch handover.",
         "actions": ["I briefed dispatch supervisors on the revised handover process."],
         "outcome": "Supervisors used the revised handover procedure."},
        {"id": "dispatch-report", "title": "Completing the dispatch checklist",
         "situation": "A shift checklist was due before midday.",
         "actions": ["I sequenced work orders and completed the dispatch checklist."],
         "outcome": "The dispatch checklist was delivered before midday."},
        {"id": "equipment-observer", "title": "Observing equipment use",
         "situation": "A supervisor showed me the equipment during induction.",
         "actions": ["I observed the operator and did not operate powered lifting equipment."],
         "outcome": "The licensed operator moved the pallets."},
    ],
    {SPLIT: ("inspected pallet condition records", "briefed dispatch supervisors"),
     DEADLINE: ("completed the dispatch checklist", "delivered before midday")},
    {RIGHT_TO_WORK: "yes"}, word_limit=160, gap=GAP, split_evidence={SPLIT: ("pallets", "briefing")},
)
