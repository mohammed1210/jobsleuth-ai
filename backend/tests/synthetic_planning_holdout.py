"""Distinct adverts and candidates for the Phase 3 regression holdout."""

from backend.tests.synthetic_multi_essential import ApplicationCase, Example


CASES = (
    ApplicationCase("rail", "Station Support Supervisor", "Example March Rail", "Transport", "Supervisor",
        "statement_of_suitability", 100, (
            Example("Experience supervising staff", "A station shift needed cover.",
                "I supervised staff during the changeover and assigned platform duties.",
                "Colleagues covered every platform.", ("supervised staff", "assigned platform duties")),
            Example("Experience checking accessibility inspection records", "The station was preparing for a review.",
                "I checked accessibility inspection records and flagged a missing entry for the ramp.",
                "The officer wrote the missing entry before the review.", ("checked accessibility inspection records",)),
            Example("Ability to communicate with passengers", "A closure changed boarding arrangements.",
                "I communicated with passengers and explained which entrance they could use.",
                "Passengers reached the correct platform.", ("communicated with passengers",)),
        ), "Experience maintaining railway signalling equipment", "I maintained railway signalling equipment"),
    ApplicationCase("festival", "Festival Site Coordinator", "Example Wren Arts", "Events", "Mid-level",
        "cover_letter", 210, (
            Example("Experience of office administration and ability to answer telephone enquiries",
                "The box office needed to prepare for a weekend event.",
                "I updated booking records in a spreadsheet. I answered telephone enquiries about ticket collection.",
                "Visitors received the collection instructions and the team had a current register.",
                ("updated booking records", "answered telephone enquiries")),
            Example("Ability to deliver work on time", "A venue checklist had to go to the duty officer before reopening.",
                "I sequenced work orders and completed the venue checklist.",
                "The venue checklist was completed on time.", ("completed the venue checklist", "completed on time")),
            Example("Flexibility and adaptability to changing priorities", "A venue fault interrupted the setup work.",
                "I adapted to urgent interruptions and reorganised training tasks around the setup team's workload.",
                "The crew completed its setup safely.", ("reorganised training tasks",)),
        ), "Experience operating powered lifting equipment", "I operated powered lifting equipment"),
    ApplicationCase("mutual", "Claims Quality Analyst", "Example Coast Mutual", "Insurance", "Analyst",
        "statement_of_suitability", 280, (
            Example("Experience reviewing transaction histories", "A customer queried an unfamiliar return.",
                "I reviewed transaction histories for the disputed payment and flagged the unmatched refund.",
                "The case officer was able to reconcile the refund.", ("reviewed transaction histories",)),
            Example("Attention to detail and ability to work to deadlines", "An audit return needed immediate correction.",
                "I cross-checked documents, reconciled two fields and submitted the audit return.",
                "The audit return was submitted on time.", ("cross-checked documents", "submitted on time")),
            Example("Ability to communicate with brokers", "The proposed settlement required clarification.",
                "I communicated with brokers and explained how to provide the missing details.",
                "The broker sent the relevant details.", ("communicated with brokers",)),
        ), "Experience pricing complex actuarial risks", "I priced complex actuarial risks"),
    ApplicationCase("archive", "Records Access Officer", "Example Fen Archives", "Public records", "Officer",
        "criteria_response", 230, (
            Example("Ability to make effective decisions", "Two location files disagreed about which folder was current.",
                "I decided which file to retrieve after comparing access dates and reviewing the request.",
                "The archivist supplied the agreed file.", ("decided which file to retrieve", "comparing access dates")),
            Example("Experience inspecting storage condition reports", "A collection was due for a storage review.",
                "I inspected storage condition reports and flagged the change in the recorded humidity.",
                "The conservator arranged an equipment check.", ("inspected storage condition reports",)),
            Example("Excellent organisational skills", "There was a backlog of retrievals for visiting readers.",
                "I planned the team roster and scheduled the retrieval tasks around opening hours.",
                "Readers were able to review their reserved files.", ("planned the team roster",)),
        ), "Experience restoring historical manuscripts", "I restored historical manuscripts"),
)
