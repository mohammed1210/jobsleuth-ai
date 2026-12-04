"""Conservative action-grounded fallback for common transferable job criteria.

When semantic reassessment is unavailable, lexical overlap alone can miss
relevant documented administrative experience. These rules require personal
actions and a recorded outcome; they never infer licences, qualifications,
sector-specific experience or a claimed result from a skill label alone.
"""
from __future__ import annotations

import re
from typing import Any

from lib.evidence_language import affirmative_action_clauses


def _match(pattern: str, value: str) -> bool:
    return bool(re.search(pattern, value, flags=re.IGNORECASE))


def _candidate_verb(actions: str, verb_pattern: str) -> bool:
    """Qualifying verb must belong to the candidate, not a person observed."""
    return _match(
        rf"\bI\s+(?:(?:personally|regularly|then|also|directly|quickly|promptly|carefully)\s+){{0,2}}(?:{verb_pattern})\b",
        actions,
    )


def requires_professional_registration(requirement: str) -> bool:
    return _match(
        r"\b(?:registered (?:with|as)|(?:professional|current|valid|active|GMC|NMC|HCPC|GPhC|SWE)\s+registration|"
        r"(?:GMC|NMC|HCPC|GPhC|SWE)[ -]registered)\b",
        requirement,
    )


def requires_personal_credential(requirement: str) -> bool:
    """Possession or registration needs confirmation rather than a related action."""
    if _match(
        r"^\s*(?:an?\s+)?(?:level\s+[1-9]\s+)?"
        r"(?:qualification|certificate|diploma)\s+in\s+(?:business\s+|office\s+)?"
        r"administration\s*,?\s+or\s+equivalent\s+"
        r"(?:administrative|clerical|office(?:\s+support)?)\s+experience\s*[.!]?$",
        requirement,
    ):
        return False
    return requires_professional_registration(requirement) or _match(
        r"\b(?:qualified teacher status|QTS|right to work|security clearance|"
        r"(?:(?:full|valid|current|clean|UK)\s+)*(?:driving|SIA)\s+licen[cs]e|"
        r"(?:hold|possess|have)\b[^.;]{0,50}\b(?:qualifications?|certificates?|certification|licen[cs]e|registration|degree)|"
        r"(?:diploma|degree|NVQ|BTEC|HNC|HND|certification)|"
        r"level\s+[1-9]\s+(?:qualification|certificate|diploma|NVQ)|"
        r"(?:qualification|certificate|certification|diploma|degree)\s+in)\b",
        requirement,
    )


def _specialist_administration(requirement: str) -> bool:
    """Office record-keeping cannot prove technical admin or qualifications."""
    technical = _match(
        r"\b(?:database|linux|windows\s+server|network|server|cloud|"
        r"systems?|infrastructure|IT|sql|salesforce|kubernetes)\b"
        r".{0,48}\badministrat\w*\b"
        r"|\badministrat\w*\b.{0,30}\b(?:databases?|network|servers?|cloud|SQL|Kubernetes)\b",
        requirement,
    )
    return technical or requires_personal_credential(requirement)


def _deadline_delivered(outcome: str) -> bool:
    """An explicit on-time result is required, not a nearby deadline word."""
    modifier = r"(?:(?:the|an?|agreed|stated|set|final|submission|reporting|original|scheduled|\w+['’]s)\s+){0,4}"
    cutoff = rf"(?:{modifier}deadline|(?:the\s+)?(?:midday|noon|cut.?off))s?\b"
    negative = (
        _match(rf"\b(?:after|past|beyond)\s+{cutoff}", outcome)
        or _match(r"\b(?:missed|late|overdue|failed|not\s+met)\b.{0,45}\b(?:deadline|midday)\b", outcome)
        or _match(r"\bdeadlines?\b.{0,45}\b(?:missed|late|overdue|failed|not\s+met)\b", outcome)
    )
    if negative or _match(
        r"\b(?:not|never|could not|couldn't|didn't|wasn't|weren't)\b[^.;]{0,60}"
        r"\b(?:met|beat|complete\w*|deliver\w*|submit\w*|updat\w*|finish\w*|on\s+time)\b",
        outcome,
    ):
        return False
    if _match(r"\b(?:met|beat)\b(?:\s+\w+){0,6}\s+deadlines?\b", outcome):
        return True
    if _match(r"\bdeadlines?\s+(?:was|were)\s+met\b", outcome):
        return True
    delivery = (
        r"\b(?:completed|delivered|submitted|updated|prepared|finished|"
        r"provided|shared|available|sent)\b"
    )
    timing = rf"(?:\b(?:by|before)\s+{cutoff}|\bon\s+time\b)"
    return any(
        _match(delivery, clause) and _match(timing, clause)
        and not _match(r"\b(?:planned|expected|due|scheduled|needed|intended|required|would|could)\s+to\b", clause)
        for clause in re.split(r"[.;\n]", outcome)
    )


_DELIVERY_VERBS = r"(?:prioriti[sz]ed|updated|delivered|reported|planned|completed|submitted|met|finished|sent)"
_CHECK_VERBS = r"(?:audited|cross[- ]checked|verified|reviewed|corrected|identified|reconciled|checked)"


def _owned_delivery(actions: str) -> bool:
    if _candidate_verb(actions, _DELIVERY_VERBS):
        return True
    # Continue ownership only across a chain of explicit past-tense actions.
    # A new subject or unrecognised clause terminates the chain.
    for sentence in re.split(r"[.!?;\n]+", actions):
        first, *rest = re.split(r",\s*(?:and\s+)?|\s+and\s+(?:then\s+)?", sentence)
        starting_verb = rf"(?:{_CHECK_VERBS}|adjusted|reordered|sequenced|organi[sz]ed|scheduled)"
        if not re.match(rf"^\s*I\s+{starting_verb}\b", first, re.I):
            continue
        for clause in rest:
            if re.match(rf"^\s*{_DELIVERY_VERBS}\b", clause, re.I):
                return True
            if not re.match(rf"^\s*{_CHECK_VERBS}\b", clause, re.I):
                break
    return False


def _evidences_deadline_delivery(actions: str, outcome: str) -> bool:
    return _owned_delivery(actions) and _deadline_delivered(outcome)


def _evidences_accuracy(actions: str) -> bool:
    return (
        _candidate_verb(actions, _CHECK_VERBS)
        and _match(r"\b(?:records?|documents?|discrepanc\w*|errors?|audit|details?|data|information)\b", actions)
    )


def _accuracy_requested(requirement: str) -> bool:
    return _match(r"\b(?:attention\s+to\s+detail|accurac\w*|accurat\w*)\b", requirement)


def _deadline_requested(requirement: str) -> bool:
    return _match(r"\b(?:deadlines?|time\s+pressure|timel\w*|deliver\w*\s+at\s+pace|on\s+time)\b", requirement)


def _handles_telephone_enquiries(actions: str) -> bool:
    return (
        _candidate_verb(actions, r"answer\w*|handl\w*|respond\w*|manag\w*")
        and _match(r"\b(?:telephone|phone|calls?)\b", actions)
    )


def has_telephone_requirement_gap(requirement: str, card: Any) -> bool:
    return (_match(r"\b(?:telephone|phone)\b", requirement)
            and not _handles_telephone_enquiries(_action_text(card)))


def _action_text(card: Any) -> str:
    # Preserve sentence boundaries for ownership and deadline checks.
    return ". ".join(
        clause for item in (getattr(card, "actions", []) or [])
        for clause in affirmative_action_clauses(str(item))
    )


def requires_combined_accuracy_deadline(requirement: str) -> bool:
    return _accuracy_requested(requirement) and _deadline_requested(requirement)


def has_compound_accuracy_deadline_gap(requirement: str, card: Any) -> bool:
    """An accurate audit does not prove deadline delivery on its own."""
    if not requires_combined_accuracy_deadline(requirement):
        return False
    actions = _action_text(card)
    outcome = str(getattr(card, "outcome", "") or "")
    return not (_evidences_accuracy(actions) and _evidences_deadline_delivery(actions, outcome))


def transferable_requirement_gaps(requirement: str, card: Any) -> list[str]:
    gaps: list[str] = []
    if has_compound_accuracy_deadline_gap(requirement, card):
        gaps.append("What did you personally do to check accuracy, and what shows that you met the deadline?")
    if has_telephone_requirement_gap(requirement, card):
        gaps.append("Which telephone enquiries did you personally handle, and how did you respond?")
    return gaps


def transferable_action_support(requirement: str, card: Any) -> tuple[float, str] | None:
    """Return a cautious score floor and explanation for concrete actions.

    This complements (rather than replaces) the ordinary lexical/concept
    matching. A complete STAR-like card must demonstrate what *I did*, in a
    situation or task, and record an outcome. Broad labels and CV summaries
    are insufficient.
    """
    actions = _action_text(card)
    outcome = str(getattr(card, "outcome", "") or "").strip()
    context = " ".join([
        str(getattr(card, "situation", "") or ""),
        str(getattr(card, "task", "") or ""),
    ])
    if requires_personal_credential(requirement):
        return None
    if not actions or not outcome or not context.strip() or not _match(r"\bI\s+", actions):
        return None

    combined = f"{actions} {outcome}"

    if _match(r"\b(?:organi[sz]\w*|planning\s+skills|time\s+management)\b", requirement):
        if (_candidate_verb(actions, r"prioriti[sz]\w*|allocat\w*|plan\w*|schedul\w*|organi[sz]\w*|roster\w*|coordinat\w*")
                and _match(r"\b(?:task|staff|roster|team|workload|priority|priorities|report|deadline|meeting|training)\b", actions)):
            return 75.0, "organising and prioritising real work"

    if (_match(r"\b(?:administrat\w*|office\s+support|clerical)\b", requirement)
            and not _specialist_administration(requirement)):
        office = _match(r"\b(?:office\s+(?:administrat\w*|support)|clerical)\b", requirement)
        processes = (
            r"spreadsheet|roster|staffing\s+figure|record|sickness|HR|meeting|Outlook|email|document"
            if office else
            r"spreadsheet|roster|staffing\s+figure|record|report|audit|sickness|HR|meeting|Outlook|email|document|training"
        )
        if (_candidate_verb(actions, r"used|maintain\w*|prepar\w*|produc\w*|compil\w*|updat\w*|record\w*|audit\w*|check\w*|review\w*|arrang\w*|manag\w*")
                and _match(rf"\b(?:{processes})\w*\b", actions)):
            return 75.0, "carrying out administrative record-keeping and reporting tasks"

    if _match(r"\b(?:flexib\w*|can.do\s+approach|changing\s+(?:needs|priorities)|adaptab\w*)\b", requirement):
        if (_candidate_verb(actions, r"adapt\w*|alternat\w*|resum\w*|switch\w*|reorgan\w*|adjust\w*|re-prioriti[sz]\w*|return\w*")
                and _match(r"\b(?:interrupt\w*|operational|workload|changing|urgent|priorit\w*|location|task|duties|demand)\b", actions)):
            return 75.0, "adapting work as priorities and demands changed"

    accuracy_requested = _accuracy_requested(requirement)
    deadline_requested = _deadline_requested(requirement)
    simple_deadline = deadline_requested and not _match(r"\b(?:and|or)\b", requirement)
    if accuracy_requested or simple_deadline:
        accurate = _evidences_accuracy(actions)
        deadline = _evidences_deadline_delivery(actions, outcome)
        if (not accuracy_requested or accurate) and (not deadline_requested or deadline):
            if accuracy_requested and deadline_requested:
                return 75.0, "checking records carefully and delivering work on time"
            if accuracy_requested:
                return 75.0, "checking and correcting records carefully"
            return 75.0, "delivering work by a documented deadline"
        if accuracy_requested and deadline_requested:
            if accurate or deadline:
                return 60.0, "one documented aspect of accuracy and deadline management"
            return None

    if _match(r"\b(?:mak\w*\s+effective\s+decisions?|effective\s+decision[- ]making)\b", requirement):
        if any(
            _candidate_verb(action, r"decided|chose|made\s+(?:(?:an?|the)\s+)?(?:effective\s+)?decision")
            and _match(r"\b(?:compar\w*|weigh\w*|review\w*|assess\w*|check\w*)\b", action)
            for action in re.split(r"[.!?;]", actions)
        ):
            return 75.0, "making a decision after checking or comparing evidence"

    audience = re.search(
        r"\bcommunicat\w*\s+(?:effectively\s+)?with\s+(?:the\s+)?"
        r"([a-z][a-z-]*(?:\s+and\s+[a-z][a-z-]*)?)\s*[.!]?$", requirement, re.I,
    )
    if audience:
        audiences = re.split(r"\s+and\s+", audience[1], flags=re.I)
        if any(
            _candidate_verb(action, r"communicat\w*|liais\w*|spoke|collaborat\w*")
            and all(_match(rf"\b{re.escape(name)}\b", action) for name in audiences)
            for action in re.split(r"[.!?;]", actions)
        ):
            return 75.0, "communicating directly with the audience named in the requirement"
        # General communication may be relevant, but cannot establish this audience.
        return None

    if _match(r"\b(?:telephone|phone)\b", requirement):
        if _handles_telephone_enquiries(actions):
            return 75.0, "handling telephone enquiries directly"
        if (_match(r"\b(?:phone|telephone|calls?)\b", actions)
                and _candidate_verb(actions, r"contact\w*|maintain\w*|call\w*|spoke|answer\w*|handl\w*")):
            return 56.0, "making telephone contact without confirmed reception call handling"
        return None

    if _match(r"\b(?:communicat\w*|liais\w*|interpersonal)\b", requirement):
        if (_candidate_verb(actions, r"explain\w*|communicat\w*|liais\w*|inform\w*|brief\w*|email\w*|contact\w*|spoke|speak")
                and _match(r"\b(?:staff|colleague|partner|stakeholder|passenger|visitor|student|team|manager|HMRC|client|customer)\w*\b", combined)):
            # School reception requires communicating with students/visitors;
            # cross-sector communication alone should not assert that setting.
            specialised_audience = _match(r"\b(?:students?\s+and\s+visitors?|staff,\s*students?\s+and\s+visitors?)\b", requirement)
            has_audience = _match(r"\b(?:students?|visitors?)\b", actions)
            return (65.0 if specialised_audience and not has_audience else 75.0), "adapting communication and liaising with other people"

    if (_match(r"\bindependen\w*\b", requirement)
            and _match(r"\bteam\b", requirement)):
        initiative = _match(r"\bI\s+(?:identif\w*|propos\w*|plan\w*|develop\w*|review\w*|assess\w*|coordinat\w*|implement\w*|arrang\w*)\b", actions)
        collaboration = _match(r"\b(?:with\s+(?:colleague|staff|team|partner)|colleagues|stakeholders|team\s+members|worked\s+together|liais\w*)\b", actions)
        if initiative and collaboration:
            return 75.0, "taking initiative and working collaboratively"
        if initiative or collaboration:
            return 58.0, "one documented aspect of independent and team working"

    return None
