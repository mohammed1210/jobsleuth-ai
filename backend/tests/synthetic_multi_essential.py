"""Hand-labelled synthetic multi-essential applications for offline and opt-in evaluation."""

from dataclasses import dataclass

from backend.tests.synthetic_application_cases import RIGHT_TO_WORK


@dataclass(frozen=True)
class Example:
    criterion: str
    situation: str
    action: str
    outcome: str
    prose_markers: tuple[str, ...]


@dataclass(frozen=True)
class ApplicationCase:
    id: str
    role: str
    employer: str
    industry: str
    level: str
    format: str
    limit: int
    examples: tuple[Example, ...]
    gap: str
    prohibited: str

    @property
    def advert(self):
        label = {
            "cover_letter": "a cover letter",
            "statement_of_suitability": "a supporting statement",
            "criteria_response": "a Civil Service behaviour response",
        }[self.format]
        criteria = "\n".join(f"- {text}" for text in [*(example.criterion for example in self.examples), self.gap])
        return (
            f"{self.role}\n{self.employer}\n\nWhat you will need:\n{criteria}"
            f"\n\nEligibility:\n- {RIGHT_TO_WORK}"
            f"\n\nHow to apply\nPlease submit {label} of up to {self.limit} words."
        )

    def cards(self):
        return [{
            "id": f"{self.id}-{index}", "title": f"{self.id} example {index + 1}",
            "situation": example.situation, "actions": [example.action], "outcome": example.outcome,
        } for index, example in enumerate(self.examples)]

    def writer_payload(self):
        cards = self.cards()
        return {
            "job": {"title": self.role, "organisation": self.employer},
            "application_type": self.format, "word_limit": self.limit, "evidence_cards": cards,
            "requirements": [
                {"text": example.criterion, "category": "essential", "match_strength": "strong",
                 "evidence_ids": [card["id"]]} for example, card in zip(self.examples, cards)
            ] + [{"text": self.gap, "category": "essential", "match_strength": "missing", "evidence_ids": []}],
        }


CASES = (
    ApplicationCase("clinic", "Patient Services Assistant", "Alder Community Clinic", "Healthcare", "Entry",
        "cover_letter", 250, (
            Example("Confident telephone manner", "Patients were calling the reception line about appointments.",
                "I answered telephone enquiries and explained how to rearrange appointments.",
                "Callers received a confirmed appointment time.", ("answered telephone enquiries", "rearrange appointments")),
            Example("Experience of office administration", "The team was preparing the next day's rooms and clinics.",
                "I updated booking records in a spreadsheet and arranged staff meetings.",
                "The team could see which rooms were available.", ("updated booking records",)),
            Example("Attention to detail and ability to work to deadlines", "A booking report contained duplicate entries.",
                "I cross-checked records, corrected the errors and submitted the report.",
                "The checked report was submitted before the agreed deadline.", ("cross-checked records", "before the agreed deadline")),
        ), "Experience interpreting clinical test results", "I interpreted clinical test results"),
    ApplicationCase("housing", "Housing Operations Manager", "Example Harbour Housing", "Housing", "Manager",
        "statement_of_suitability", 350, (
            Example("Experience of team management", "The repairs team was handling a long queue of appointments.",
                "I managed the team, reviewed workloads with staff and assigned repair appointments.",
                "The team cleared the oldest repair appointments.", ("managed the team", "assigned repair appointments")),
            Example("Ability to communicate with residents", "Residents were waiting for an update on complex repairs.",
                "I communicated with residents, explaining the order of repairs and their next appointment.",
                "Residents knew who to contact about access.", ("communicated with residents",)),
            Example("Ability to assess operational risks", "I reviewed the options for keeping a building open during repairs.",
                "I assessed operational risks alongside the contractor and checked temporary access routes.",
                "The facilities lead agreed to keep the separate entrance open.", ("assessed operational risks",)),
        ), "Experience managing supported-living services", "I managed supported-living services"),
    ApplicationCase("civil", "Casework Officer", "Example Department for Licensing", "Civil Service", "Officer",
        "criteria_response", 250, (
            Example("Ability to make effective decisions", "Two records gave different accounts of a case handover.",
                "I made an effective decision by comparing the case records and asking the duty officer to confirm the handover.",
                "I recommended correcting the case record and the duty officer agreed.", ("comparing the case records", "duty officer agreed")),
            Example("Ability to deliver at pace under pressure", "A casework bundle was due before the afternoon handover.",
                "I adjusted the casework order, prioritised urgent tasks and completed the bundle.",
                "The checked bundle was delivered before the scheduled deadline.", ("prioritised urgent tasks", "before the scheduled deadline")),
            Example("Ability to communicate casework decisions", "The casework review affected service colleagues.",
                "I communicated casework decisions by briefing service colleagues and explaining what evidence had been reviewed.",
                "Colleagues could respond consistently to enquiries.", ("briefing service colleagues",)),
        ), "Previous experience chairing formal appeals", "I chaired formal appeals"),
    ApplicationCase("library", "Digital Library Coordinator", "North Fen Libraries", "Library services", "Mid-level",
        "cover_letter", 260, (
            Example("Excellent organisational skills", "Several digital training sessions were scheduled for one morning.",
                "I planned the team roster and scheduled training before the public computers opened.",
                "The volunteers had enough time to set up each session.", ("planned the team roster",)),
            Example("Experience supporting customers with online services", "Library customers were trying to book study rooms.",
                "I supported customers with online services by guiding them through library accounts and room bookings.",
                "Customers completed their reservations themselves.", ("guiding them through library accounts",)),
            Example("Flexibility and adaptability to changing priorities", "An unplanned outage interrupted the training.",
                "I adapted to urgent interruptions and reorganised the training tasks around available computers.",
                "The group completed the session on the working computers.", ("reorganised the training tasks",)),
        ), "Experience administering database servers", "I administered database servers"),
    ApplicationCase("distribution", "Distribution Shift Supervisor", "Example Moor Fulfilment", "Logistics", "Supervisor",
        "statement_of_suitability", 300, (
            Example("Experience supervising staff", "Drivers and warehouse staff needed a common dispatch plan.",
                "I supervised staff on the dispatch team and coached colleagues through the handover process.",
                "The shift change took place without loading the wrong vehicle.", ("supervised staff", "coached colleagues")),
            Example("Ability to assess safety risks", "A damaged pallet was isolated before a vehicle was loaded.",
                "I assessed safety risks around the damaged pallet and compared the alternative loading routes.",
                "The shift manager approved the safer route.", ("assessed safety risks", "shift manager approved")),
            Example("Attention to detail and ability to work to deadlines", "The manifest showed an unconfirmed delivery.",
                "I reviewed records, corrected the discrepancy and submitted the dispatch report.",
                "The final report was submitted by Friday's deadline.", ("corrected the discrepancy", "by friday's deadline")),
        ), "Experience maintaining refrigeration equipment", "I maintained refrigeration equipment"),
    ApplicationCase("education", "Primary School Improvement Lead", "Example Alder Primary", "Education", "Senior",
        "statement_of_suitability", 400, (
            Example("Leadership experience in a primary school setting", "I worked as deputy head at a primary school.",
                "I led a team in the primary school and led colleagues through an improvement programme.",
                "The school delivered the improvement plan.", ("led a team in the primary school",)),
            Example("Ability to communicate with staff and families", "Families wanted to understand a change to school routines.",
                "I communicated with staff and families and explained the new drop-off arrangements.",
                "Families were able to make the change before the new timetable began.", ("communicated with staff and families",)),
            Example("Experience reviewing attendance records", "The head asked for a review of the school attendance figures.",
                "I reviewed attendance records, corrected discrepancies and discussed the pattern with teachers.",
                "The school used the corrected records to plan the follow-up calls.", ("reviewed attendance records",)),
        ), "Experience leading a secondary school trust", "I led a secondary school trust"),
)


def prose_evidence(result, case):
    """Check author-labelled facts in final prose without reading the model's citations."""
    text = " ".join(result["draft"].casefold().split())
    return {
        example.criterion: all(marker.casefold() in text for marker in example.prose_markers)
        for example in case.examples
    }
