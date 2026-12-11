"""Synthetic candidates and adverts. Each sector has a supported and a gap profile."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Sector:
    role: str
    criterion: str
    action: str
    outcome: str


DEADLINE = "Attention to detail and ability to work to deadlines"
ALTERNATIVE = "Level 3 qualification in Business Administration or equivalent administrative experience"
RIGHT_TO_WORK = "You must have the right to work in the UK."

SECTORS = (
    Sector("Hospital Records Assistant", DEADLINE,
           "I reviewed records and corrected errors. I submitted the verified report.",
           "The accurate report was submitted before the agreed deadline."),
    Sector("Distribution Coordinator", DEADLINE,
           "I cross-checked records against the inventory report. I updated the report.",
           "The checked report was submitted by Friday's deadline."),
    Sector("Housing Office Assistant", ALTERNATIVE,
           "I used spreadsheets to compile staffing figures and prepare reports.",
           "The team had updated staffing records for planning."),
    Sector("Museum Events Assistant", "Excellent organisational skills",
           "I planned the team roster and prioritised tasks for an evening exhibition.",
           "The event team received their assignments before opening."),
    Sector("Hotel Receptionist", "Confident telephone manner",
           "I answered incoming telephone calls and handled customers' questions.",
           "Callers received the information they needed."),
    Sector("Library Services Assistant", "Good interpersonal and communication skills",
           "I explained the booking process to customers and briefed colleagues.",
           "Customers completed their reservations."),
    Sector("Warehouse Shift Assistant", "Flexibility and adaptability to changing priorities",
           "I adapted to urgent interruptions and resumed the stock check after the delivery.",
           "The delivery was accepted and the stock check was completed."),
    Sector("Charity Office Assistant", "Administration experience",
           "I updated volunteer records and arranged training meetings using Outlook.",
           "The volunteers received accurate training schedules."),
    Sector("Insurance File Reviewer", "Attention to detail",
           "I reviewed records and reconciled discrepancies in the claim documents.",
           "The records were corrected and made available to the case team."),
    Sector("University Programme Assistant", "Ability to work independently and as part of a team",
           "I proposed a revised timetable and coordinated the change with colleagues.",
           "The group agreed an updated timetable."),
)


def candidates(index, sector):
    shared = {
        "situation": f"A team needed help with work related to the {sector.role.lower()} role.",
        "task": "Complete an assigned task and communicate the result.",
    }
    supported = {
        **shared, "id": f"candidate-{index}-supported-card", "title": f"{sector.role} example",
        "actions": [sector.action], "outcome": sector.outcome,
    }
    # Use a near miss when the distinction is the heart of the scenario.
    if sector.criterion == DEADLINE:
        action = sector.action
        outcome = sector.outcome.replace("before", "after").replace("by Friday", "after Friday")
    else:
        action = "I observed a colleague demonstrate the work during an induction."
        outcome = "The colleague completed their own work."
    gap = {
        **shared, "id": f"candidate-{index}-gap-card", "title": "Induction notes",
        "actions": [action], "outcome": outcome,
    }
    return supported, gap


def vacancies(sector):
    for site in ("Alder", "Birch", "Cedar", "Elm", "Willow"):
        title = f"{sector.role} at {site} Example Services"
        advert = f"{title}\n\nEssential requirements\n- {sector.criterion}\n\nEligibility\n- {RIGHT_TO_WORK}"
        yield title, advert
