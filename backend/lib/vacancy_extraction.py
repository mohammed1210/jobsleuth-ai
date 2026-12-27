"""Grounded vacancy text extraction with deterministic fallback heuristics."""

from __future__ import annotations

import re
from typing import Any, Literal

from lib.transferable_capabilities import requires_professional_registration

Category = Literal["eligibility", "essential", "desirable", "trainable", "practical"]


def _clean_line(value: str) -> str:
    return re.sub(r"^\s*(?:[-*•]|\d+[.)](?!\d))\s*", "", value).strip()


def _confidence(value: float) -> float:
    return round(max(0.0, min(1.0, value)), 2)


def _item(text: str, category: Category, confidence: float, *, explicit_blocker: bool = False) -> dict[str, Any]:
    return {
        "text": text,
        "category": category,
        "source_text": text,
        "confidence": _confidence(confidence),
        "explicit_blocker": explicit_blocker,
    }


# Informal candidate-list introductions: scope to candidate attributes.
_CANDIDATE_LIST_HEADINGS = {
    "we'd love to hear from someone who",
    "we would love to hear from someone who",
    "we'd love to hear from candidates who",
    "we would love to hear from candidates who",
    "we are looking for someone who",
    "we're looking for someone who",
}

_CANDIDATE_ATTRIBUTE_PREFIX = re.compile(
    r"^(?:has|have|demonstrates?|possesses?|shares?|is|are|can)\s+",
    re.IGNORECASE,
)

# A stated preference about an applicant is not a hard blocker.
_INLINE_CANDIDATE_PREFERENCE = re.compile(
    r"^(?:the\s+)?(?:successful|ideal)\s+(?:candidate|applicant)\s+"
    r"(?:will|would|should)\s+ideally\s+(?:have|hold|possess|demonstrate)\s+"
    r"(?:experience|knowledge|skills?|qualifications?|a\s+qualification|"
    r"a\s+degree|a\s+licen[cs]e|a\s+certificate)\b",
    re.IGNORECASE,
)

_SECTION_HEADINGS: dict[str, Category] = {
    "eligibility": "eligibility",
    "who can apply": "eligibility",
    "nationality requirements": "eligibility",
    "security clearance": "eligibility",
    "additional security checks": "eligibility",
    "eligibility checks and further information": "eligibility",
    "essential": "essential",
    "essential criteria": "essential",
    "essential requirements": "essential",
    "what you will need": "essential",
    "what you'll need": "essential",
    "what you need to do the job": "essential",
    "what you need to do the job!": "essential",
    "requirements of the role": "essential",
    "requirements": "essential",
    "role requirements": "essential",
    "job requirements": "essential",
    "candidate requirements": "essential",
    "required qualifications": "essential",
    "minimum qualifications": "essential",
    "what you'll bring": "essential",
    "what you will bring": "essential",
    "what we're looking for": "essential",
    "what we are looking for": "essential",
    "about you": "essential",
    "who you are": "essential",
    "your skills and experience": "essential",
    "skills and experience": "essential",
    "person specification": "essential",
    "desirable criteria": "desirable",
    "desirable": "desirable",
    "nice to have": "desirable",
    "nice if you have": "desirable",
    "preferred": "desirable",
    "preferred qualifications": "desirable",
    "preferred experience": "desirable",
    "ideal candidate": "desirable",
    "ideal candidates": "desirable",
    "ideal candidate experience": "desirable",
    "ideal candidates & experience": "desirable",
    "ideal candidates and experience": "desirable",
    "bonus points": "desirable",
    "training": "trainable",
    "learning and development": "trainable",
    "working pattern": "practical",
    "working patterns": "practical",
    "working arrangements": "practical",
    "hybrid working": "practical",
    "location preferences": "practical",
}

# These headings deliberately terminate any criteria section. Civil Service adverts
# contain a lot of candidate guidance and process text after the person specification;
# leaving the previous section active turns dates, guidance and contact details into
# fake requirements.
_IGNORED_SECTION_HEADINGS = {
    "contents",
    "location",
    "about the job",
    "job summary",
    "job description",
    "responsibilities",
    "behaviours",
    "technical skills",
    "benefits",
    "benefits of working for parkguard ltd",
    "benefits of working for parkguard ltd.",
    "employee benefits",
    "benefits of working with us",
    "benefits of working here",
    "things you need to know",
    "artificial intelligence",
    "selection process details",
    "problems during the application process",
    "further information",
    "reserve list",
    "breaking tied scores",
    "standards",
    "criminal record check",
    # Common private-sector sections that end candidate criteria and begin
    # employer-marketing, reward or culture copy.
    "what we offer",
    "what we can offer",
    "what you'll get",
    "what you will get",
    "perks",
    "perks and benefits",
    "benefits and perks",
    "our benefits",
    "our values",
    "our culture",
    "company culture",
    "why join us",
    "why work with us",
    "about us",
    "about the company",
    "the company you'll join",
    "the company you will join",
    "the problems you'll solve",
    "the problems you will solve",
    "the team you'll work with",
    "the team you will work with",
    "disclosures",
    "apply for this job",
    "create a job alert",
    "voluntary self-identification",
    "voluntary self-identification of disability",
}

_LEAD_INS = {
    "you must be able to demonstrate experience of",
    "you must demonstrate experience of",
    "we are looking for a candidate who is",
    "we're looking for a candidate who is",
    "specifically, we're looking for",
    "specifically, we are looking for",
    "we'll assess you against these behaviours during the selection process",
    "we will assess you against these behaviours during the selection process",
    "we'll assess you against these technical skills during the selection process",
    "we will assess you against these technical skills during the selection process",
    "to be successful in this role, you will need",
    "you will have",
    "you should have",
    "the successful candidate will have",
    "the successful applicant will have",
}

_PERSON_SPEC_CRITERION_PREFIXES = (
    "able to ",
    "ability to ",
    "a team player",
    "detail-oriented",
    "detail oriented",
    "experience ",
    "experienced ",
    "knowledge ",
    "motivated ",
    "well organised",
    "well-organised",
    "you must ",
    "you should ",
    "you will be able to ",
    "strong ",
)

_NON_REQUIREMENT_PREFIXES = (
    "apply before ",
    "application – by ",
    "application - by ",
    "sift – from ",
    "sift - from ",
    "interview – from ",
    "interview - from ",
    "your cv should ",
    "the personal statement should ",
    "for guidance ",
    "if you experience problems accessing ",
    "do not create or attempt to submit ",
    "please note travel expenses incurred by attending an interview ",
    "reserve lists will be held ",
    "candidates will be appointed in merit order ",
    "the behaviour, technical and experience skills have been ranked ",
    "we believe a positive, open and supportive culture ",
    "we value diversity ",
    "sign-up on our website ",
)


# Candidate requirements and employer-provided benefits/process information often
# appear in one unstructured "About you" block. These highly specific patterns
# avoid marking perks, dates and recruitment contacts as essential criteria.
# Do not use generic words such as "support", "training" or "transport" here:
# those can also occur in genuine applicant requirements.
_NON_CANDIDATE_COPY = (
    re.compile(r"^(?:applications?\s+(?:close|closing|deadline)|closing\s+date(?:\s+for\s+applications)?|application\s+deadline|interviews?\s*[:–—-]\s*(?:tbc|to\s+be\s+confirmed|on|from|at)?|interview\s+dates?|interviews?\s+(?:will|are|take))(?=\W|$)", re.I),
    re.compile(r"^(?:if\s+you\s+(?:would\s+like|wish|want)\s+to\s+discuss\s+the\s+role|for\s+(?:further|more)\s+(?:details|information)(?:\s+about\s+the\s+role)?[,:\s]|please\s+contact\b|contact\s+(?:us|hr|recruitment)\b)", re.I),
    re.compile(r"^(?:we\s+reserve\s+the\s+right\b|early\s+applications?\s+are\s+(?:advised|encouraged)|we\s+may\s+appoint\s+before\s+the\s+closing\s+date\b)", re.I),
    re.compile(r"^(?:heavily\s+)?(?:subsidised|subsidized|free|discounted|complimentary)\s+(?:(?:staff|employee|on-site|onsite)\s+)?(?:gym\s+membership|childcare|nursery\s+(?:places|fees)|parking|meals?|healthcare|medical\s+insurance|eye\s+care)\b", re.I),
    re.compile(r"^(?:bike\s*(?:2|to)\s*work\s*scheme|cycle\s+to\s+work\s*scheme|eye\s+care\s+voucher\s+scheme|employee\s+assistance\s+programme\b|staff\s+benefits?\b)", re.I),
    re.compile(r"^(?:transport\s+links?\s+(?:are|is)\s+(?:excellent|good|convenient)|(?:located|situated)\s+(?:close|near|within)\s+.*\b(?:m1|m25|a1|a41|station)\b)", re.I),
    re.compile(r"^(?:we|our\s+(?:school|trust|organisation|organization|company))\s+(?:offer|provide)\s+(?:(?:staff|employees?)\s+)?(?:support\s+and\s+training|a\s+range\s+of\s+benefits|subsidised\s+childcare|a\s+supportive\s+environment)\b", re.I),
    re.compile(r"^(?:to\s+succeed\s+in\s+this\s+role[,:\s]+\s*you\s+should\s*:?|to\s+be\s+successful\s+in\s+this\s+role[,:\s]+\s*you\s+will\s+need\s*:?)$", re.I),
)


def is_non_requirement_text(value: str) -> bool:
    """Return True for advert/process copy that must never become candidate criteria."""

    text = " ".join(value.strip().split())
    if not text:
        return True
    lowered = text.lower().rstrip(":?!").strip()
    if lowered.replace("’", "'").replace("‘", "'") in _CANDIDATE_LIST_HEADINGS:
        return True
    if lowered in _IGNORED_SECTION_HEADINGS or lowered in _SECTION_HEADINGS or lowered in _LEAD_INS:
        return True
    if re.fullmatch(r"benefits(?:\s+of\s+working(?:\s+(?:for|with)\s+.+|\s+here)?)?", lowered):
        return True
    if any(lowered.startswith(prefix) for prefix in _NON_REQUIREMENT_PREFIXES):
        return True
    # "Staff benefits administration experience is essential" is a real
    # candidate requirement, not an employer benefit. Only exempt explicit
    # qualification/skill assertions, not generic employer marketing.
    if re.search(
        r"\b(?:experience|skills?|knowledge|ability|competenc(?:y|ies)|qualifications?|certification)\s+(?:is|are)\s+(?:essential|required|mandatory|desirable)\b",
        lowered,
    ):
        return False
    if any(pattern.search(text) for pattern in _NON_CANDIDATE_COPY):
        return True
    if "@" in lowered and ("contact" in lowered or "email" in lowered or "problems" in lowered):
        return True
    return False


def is_pure_non_requirement_source(source: str) -> bool:
    """Exclude benefit-only excerpts without dropping real criteria in mixed spans."""
    if not is_non_requirement_text(source):
        return False
    clauses = re.split(r"(?<=[.!?])\s+", source.strip())
    return not any(
        re.search(r"\b(?:experience|ability|skills?|knowledge|qualification|certification|must|essential|required)\b", part, re.I)
        and not is_non_requirement_text(part)
        for part in clauses
    )


def _heading_section(line: str, raw: str, is_bullet: bool) -> Category | Literal["ignore"] | None:
    if is_bullet or len(line) > 120:
        return None
    # Job sites commonly preserve typographic apostrophes in headings
    # (for example “What you’ll bring”). Normalise them before exact lookup.
    lowered = line.lower().replace("’", "'").replace("‘", "'").rstrip(":?!").strip()
    looks_like_heading = raw.strip().endswith(":") or len(line.split()) <= 8
    if not looks_like_heading:
        return None
    if lowered in _CANDIDATE_LIST_HEADINGS:
        return "essential"
    if lowered in _SECTION_HEADINGS:
        return _SECTION_HEADINGS[lowered]
    if lowered in _IGNORED_SECTION_HEADINGS or re.fullmatch(
        r"benefits(?:\s+of\s+working(?:\s+(?:for|with)\s+.+|\s+here)?)?",
        lowered,
    ):
        return "ignore"
    return None


def _looks_like_person_spec_criterion(line: str, is_bullet: bool) -> bool:
    """Require a criterion signal inside broad Person Specification sections.

    Copied job adverts often lose visible bullet glyphs, so this cannot rely on
    ``is_bullet`` alone. The accepted prefixes cover common candidate-attribute
    wording while rejecting introductory prose and duty descriptions that happen to
    sit under the same heading.
    """

    if is_bullet:
        return True
    lowered = line.lower().strip()
    return any(lowered.startswith(prefix) for prefix in _PERSON_SPEC_CRITERION_PREFIXES)


def _is_full_time_practical_metadata(lowered: str) -> bool:
    """Match work-pattern metadata without stealing experience criteria.

    Accept common job-board forms such as "Full-time", "Full-time, Permanent"
    and "Job type: Full-time", but not "three years of full-time experience".
    """
    value = lowered.strip()
    return bool(
        re.fullmatch(
            r"(?:job\s+types?\s*:\s*)?full[- ]time(?:\s*,\s*(?:permanent|temporary|contract|fixed[- ]term))?",
            value,
            flags=re.IGNORECASE,
        )
    )


def _is_private_sector_practical_metadata(lowered: str) -> bool:
    """Capture work-pattern metadata without stealing experience criteria.

    Hybrid wording is only practical when the whole line is metadata-shaped or
    directly describes how the role/team works. Experience requirements such as
    "Experience coordinating a hybrid schedule" must stay in evidence matching.
    """
    value = lowered.strip()
    if _is_full_time_practical_metadata(value):
        return True
    if re.fullmatch(
        r"(?:job\s+type\s*:\s*)?hybrid(?:\s+(?:working|schedule))?",
        value,
        flags=re.IGNORECASE,
    ):
        return True
    if (
        re.match(
            r"^(?:job\s+type|work(?:ing)?\s+model|work(?:ing)?\s+arrangements?|tenure)\s*[:|]",
            value,
            flags=re.IGNORECASE,
        )
        and re.search(r"\bhybrid\b", value, flags=re.IGNORECASE)
    ):
        return True
    if re.match(
        r"^hybrid\s+(?:working|schedule)\s*[:|–—-]",
        value,
        flags=re.IGNORECASE,
    ):
        return True
    if (
        re.search(r"\bhybrid\b", value, flags=re.IGNORECASE)
        and (
            re.match(
                r"^(?:we|employees?|staff)\s+(?:will\s+)?(?:work|operate)\b",
                value,
                flags=re.IGNORECASE,
            )
            or re.match(
                r"^you(?:'ll|\s+will)?\s+(?:work|be\s+working)\b",
                value,
                flags=re.IGNORECASE,
            )
            or re.match(
                r"^(?:this|the)\s+role\s+(?:is|will\s+be|works?|operates?)\b",
                value,
                flags=re.IGNORECASE,
            )
        )
    ):
        return True
    return False


def _is_schedule_practical_metadata(lowered: str) -> bool:
    """Recognise labelled schedule metadata without stealing experience criteria."""
    value = lowered.strip()
    return bool(
        re.match(
            r"^(?:working\s+days|shifts?|total\s+hours\s+per\s+week|contracted\s+hours|priority\s+days)\s*[:|–—-]",
            value,
            flags=re.IGNORECASE,
        )
    )


def _eligibility_identity(text: str) -> str | None:
    lowered = text.casefold()
    if "driving licence" in lowered or "driving license" in lowered or "driver's licence" in lowered or "driver’s licence" in lowered or "driver licence" in lowered or "driver's license" in lowered or "driver’s license" in lowered or "driver license" in lowered:
        return "driving-licence"
    if "sia " in lowered or "door supervisor" in lowered or "close protection licence" in lowered or "close protection license" in lowered:
        return "sia-security-licence"
    if "police vetting" in lowered:
        return "police-vetting"
    if "security clearance" in lowered or "sc clearance" in lowered:
        return "security-clearance"
    return None


# Conditions of an offer are not proof of a credential held today.
_SCREENING_CUE = re.compile(r"\b(?:dbs|disclosure and barring service|occupational health|(?:employment|written|satisfactory) references|(?:pre|pe)[- ]employment checks?|security vetting|security checks?|security clearance|police vetting)\b", re.I)
_FUTURE_SCREENING_CUE = re.compile(r"\b(?:subject to|conditional on|before (?:appointment|employment|starting)|upon (?:appointment|employment)|will (?:be required to (?:undergo|pass|complete|obtain)|need to (?:undergo|pass|complete|obtain)|undergo|be subject to)|must (?:undergo|pass|complete|obtain))\b", re.I)
_CURRENT_CREDENTIAL_CUE = re.compile(r"\b(?:(?:must|need to|required to)\s+(?:already\s+|currently\s+)?(?:hold|have|possess)|(?:current|existing|valid)\s+(?:enhanced\s+)?(?:dbs|security clearance|police vetting|sc clearance)|(?:dbs|security clearance|police vetting)\s+(?:must be|is)\s+(?:current|valid)|(?:licen[cs]e|qualification|certificate|right to work|citizenship|registration|clearance)\b[^.;\n]{0,45}?\b(?:is|are)\s+(?:essential|required|mandatory)|\b(?:essential|required|mandatory|valid|current)\s+(?:[\w’-]+\s+){0,5}(?:licen[cs]e|qualification|certificate|registration)\b)\b", re.I)


def is_future_employment_check(text: str) -> bool:
    """Recognise explicit future screening; leave mixed/current prerequisites alone."""
    return bool(not re.search(r"\b(?:police vetting|security vetting)\b", text, re.I)
                and _SCREENING_CUE.search(text) and _FUTURE_SCREENING_CUE.search(text)
                and not _CURRENT_CREDENTIAL_CUE.search(text))


def is_qualification_alternative(text: str) -> bool:
    """A complete qualification-or-future-commitment condition, not evidence."""
    return bool(
        re.search(r"\bqualifications?\s*,?\s+or\s+(?:a\s+)?(?:commitment|willingness)\s+to\s+(?:achiev(?:e|ing)|obtain(?:ing)|complet(?:e|ing)|gain(?:ing))\s+(?:one|it|the qualification)\s+within\s+\d+\s+months?\s+of\s+(?:appointment|starting|employment)\b", text, re.I)
        and not re.search(r"\b(?:desirable|preferred|optional|advantageous|ideally|not required|not essential)\b", text, re.I)
    )


def scoped_role_conditions(vacancy_text: str) -> list[tuple[int, str, str]]:
    """Recognise explicitly role-only conditions, not implied role boundaries."""
    result: list[tuple[int, str, str]] = []
    role = None
    for index, raw in enumerate(vacancy_text.splitlines()):
        line = _clean_line(raw)
        heading = re.fullmatch(r"(?:learning requirements|additional travel requirements|candidate integrity declaration)\s+for\s+(.{3,100}?)\s+only\s*:?", line, re.I)
        if heading:
            role = heading.group(1)
            continue
        if not line:
            continue
        if role and re.fullmatch(r"(?:civil service careers|offered benefits|benefits|selection process details|person specification|job description|additional information|visa sponsorship)\s*:?", line, re.I):
            role = None
        if role and not re.match(r"all colleagues are required\b", line, re.I):
            result.append((index, role, line))
    return result


def scoped_condition_item(role: str, line: str) -> dict[str, Any]:
    return {**_item(f"Only for {role}: {line}", "practical", 0.96), "source_text": line}


def classify_future_employment_item(item: dict[str, Any]) -> dict[str, Any]:
    text = str(item.get("text", ""))
    source = str(item.get("source_text", ""))
    if _CURRENT_CREDENTIAL_CUE.search(source) or re.search(r"\b(?:police vetting|security vetting)\b", source, re.I):
        return item
    if is_future_employment_check(text) or (
        is_future_employment_check(source) and _SCREENING_CUE.search(text)
        and not _CURRENT_CREDENTIAL_CUE.search(source)
    ):
        # Preserve the advert's actual condition, rather than a model's claim
        # that the applicant must already possess the screening outcome.
        return {**item, "text": source or text, "category": "practical", "explicit_blocker": False}
    return item


def deterministic_extract(vacancy_text: str) -> list[dict[str, Any]]:
    """Extract grounded criteria from vacancy text without external services.

    The fallback deliberately prefers omission over invention. Every returned item
    is tied to a source line from the supplied advert. Explicit Essential/Desirable
    sections and signalled person-specification criteria are treated as authoritative;
    process/admin sections terminate that scope so they cannot leak into matching.
    """

    items: list[dict[str, Any]] = []
    section: Category | None = None
    in_person_specification = False
    in_candidate_list = False

    eligibility_cues = (
        "right to work",
        "eligible to apply",
        "nationality requirement",
    )
    credential_cues = (
        "security clearance",
        "security check",
        "security vetting",
        "uk security vetting",
        "mandatory qualification",
        "driving licence",
        "driving license",
        "driver's licence",
        "driver’s licence",
        "driver licence",
        "driver's license",
        "driver’s license",
        "driver license",
        "sia licence",
        "sia license",
        "sia door supervisor",
        "door supervisor licence",
        "door supervisor license",
        "close protection licence",
        "close protection license",
        "sc clearance",
        "police vetting",
        "full police vetting",
        "checkable employment history",
        "enhanced dbs",
        "dbs clearance",
        "valid cpc",
    )
    practical_cues = (
        "hours per week",
        "days per week",
        "working pattern",
        "office attendance",
        "working time in an office",
        "work in person at the location",
        "only available on a full-time basis",
        "only available on a full time basis",
        "minimum hours",
        "required to travel",
        "travel is required",
        "travel will be required",
        "occasional travel",
        "overnight stays",
        "shift pattern",
        "weekend working",
        "weekend availability",
        "nights as needed",
        "night work",
        "unsocial hours",
        "work location: in person",
        "work location",
        "full-time training",
        "full time training",
        "early and late shifts",
        "work beyond your contracted hours",
        "rota provided",
        "full working days",
        "reduced daily hours",
    )
    trainable_cues = (
        "training will be provided",
        "training is provided",
        "full training provided",
        "training provided",
        "will receive training",
        "will be trained",
        "will be taught",
        "receive full training",
        "taught during training",
        "taught as part of training",
    )
    hard_blocker_cues = (
        "cannot apply",
        "only open to",
        "must have the right to work",
        "mandatory qualification",
        "security clearance",
        "security check",
        "security vetting",
        "uk security vetting",
        "sia licence",
        "sia license",
        "sia door supervisor",
        "door supervisor licence",
        "door supervisor license",
        "close protection licence",
        "close protection license",
        "driving licence",
        "driving license",
        "driver's licence",
        "driver’s licence",
        "driver licence",
        "driver's license",
        "driver’s license",
        "driver license",
        "sc clearance",
        "police vetting",
        "full police vetting",
        "enhanced dbs",
        "dbs clearance",
    )

    # Advert exporters often join a benefit sentence and a genuine criterion
    # on one line. Split at a new, clearly candidate-oriented sentence so a
    # preceding "We offer..." cannot swallow its actual requirement.
    vacancy_text = re.sub(
        r"(?i)(?<=\.)\s+(?=(?:experience|ability|knowledge|skills?|strong\s+|previous\s+experience|qualified\s+)\b)",
        "\n",
        vacancy_text,
    )
    vacancy_text = re.sub(
        r"(?i)(?<=[.!?])\s+(requirements?\s+of\s+the\s+role\s*:)",
        r"\n\1",
        vacancy_text,
    )

    scoped = {index: role for index, role, _ in scoped_role_conditions(vacancy_text)}
    for index, raw in enumerate(vacancy_text.splitlines()):
        line = _clean_line(raw)
        if not line:
            continue
        lowered = line.lower().replace("’", "'").replace("‘", "'").rstrip(":?!").strip()
        is_bullet = bool(re.match(r"^\s*(?:[-*•]|\d+[.)])", raw))

        if index in scoped:
            items.append(scoped_condition_item(scoped[index], line))
            continue
        if re.fullmatch(r"(?:learning requirements|additional travel requirements|candidate integrity declaration)\s+for\s+.{3,100}?\s+only\s*:?", line, re.I):
            section = None
            in_candidate_list = in_person_specification = False
            continue
        if section != "desirable" and is_qualification_alternative(line):
            items.append(_item(line, "eligibility", 0.96, explicit_blocker=True))
            continue

        heading = _heading_section(line, raw, is_bullet)
        if heading is not None:
            in_person_specification = lowered == "person specification"
            in_candidate_list = lowered in _CANDIDATE_LIST_HEADINGS
            if heading == "ignore":
                section = None
            elif in_candidate_list and section in {"desirable", "eligibility"}:
                # An informal introduction inherits the explicit prior scope.
                pass
            else:
                section = heading
            continue

        # Recognised candidate lead-ins are structure, not unrelated prose.
        # Preserve the inherited category for the criteria that follow.
        if in_candidate_list and lowered.rstrip(":?!").strip() in _LEAD_INS:
            continue

        # Blank lines commonly separate publisher bullets; prose ends scope.
        if in_candidate_list and not (
            is_bullet
            or _CANDIDATE_ATTRIBUTE_PREFIX.match(line)
            or _looks_like_person_spec_criterion(line, False)
            or re.fullmatch(r"(?:excellent|good|effective|outstanding|well-developed|proven|sound|strong)\s+(?:[\w/-]+\s+){0,9}(?:skills?|abilities|ability|knowledge|experience)\.?", lowered)
            or re.fullmatch(r"(?:qualified teacher status(?:\s*\(qts\))?|qts)\.?", lowered)
        ):
            in_candidate_list = False
            section = None

        if is_future_employment_check(line):
            items.append(_item(line, "practical", 0.96, explicit_blocker=False))
            continue

        if is_non_requirement_text(line):
            continue

        explicit_blocker = any(token in lowered for token in hard_blocker_cues)

        applicant_check_cues = (
            "disclosure and barring service",
            "dbs clearance",
            "employment references",
            "occupational health checks",
            "occupational health check",
        )
        if section == "eligibility" and any(cue in lowered for cue in applicant_check_cues):
            items.append(_item(line, "eligibility", 0.96, explicit_blocker=True))
            continue

        if any(cue in lowered for cue in trainable_cues):
            items.append(_item(line, "trainable", 0.96))
            continue

        has_credential = any(cue in lowered for cue in credential_cues) or (
            section in {"essential", "eligibility"} and requires_professional_registration(line)
        )
        credential_negated = has_credential and bool(
            re.search(
                r"\b(?:not\s+(?:required|essential|mandatory|needed)|(?:do|does)\s+not\s+require)\b",
                lowered,
            )
        )
        credential_optional = has_credential and bool(
            re.search(
                r"\b(?:advantageous|desirable|preferred|optional|ideally|nice\s+to\s+have)\b",
                lowered,
            )
        )
        credential_mandatory = has_credential and (
            section in {"essential", "eligibility"}
            or bool(
                re.search(
                    r"\b(?:must\s+(?:have|hold|obtain)|required|mandatory|essential|subject\s+to|need(?:ed)?\s+to\s+(?:have|hold|obtain))\b",
                    lowered,
                )
            )
        )

        if credential_negated:
            continue
        if (
            re.search(r"\bjob offers? are subject to\b", lowered)
            and any(
                cue in lowered
                for cue in (
                                "dbs",
                                "occupational health",
                    "vetting",
                )
            )
        ):
            items.append(_item(line, "eligibility", 0.96, explicit_blocker=True))
            continue

        if credential_optional:
            items.append(_item(line, "desirable", 0.88, explicit_blocker=False))
            continue

        # Explicitly negated or optional qualifications should not turn
        # into mandatory checks or automatic essential evidence criteria.
        qts_mentioned = bool(re.search(r"\b(?:qualified teacher status|qts)\b", lowered))
        if qts_mentioned and re.search(r"\bnot\s+(?:required|essential|mandatory|needed)\b", lowered):
            # Reject only the *negated qualification*, not a separate essential
            # criterion in the same publisher sentence (for example:
            # "QTS is not required, but experience supporting pupils is essential").
            for clause in re.split(r"\b(?:but|however|whereas)\b|;", line, flags=re.IGNORECASE):
                candidate = clause.strip(" ,;:")
                if not candidate or re.search(
                    r"\b(?:qualified teacher status|qts)\b", candidate, re.IGNORECASE
                ):
                    continue
                if not re.search(
                    r"\b(?:experience|knowledge|ability|skills?|qualification|essential|required|must|should|desirable)\b",
                    candidate, re.IGNORECASE,
                ):
                    continue
                if section in {"essential", "desirable"} or re.search(
                    r"\b(?:is essential|is required|must|is desirable)\b", candidate, re.IGNORECASE
                ):
                    category = "desirable" if "desirable" in candidate.lower() else (
                        section if section == "desirable" else "essential"
                    )
                    items.append(_item(candidate, category, 0.86))
            continue
        if qts_mentioned and re.search(r"\b(?:desirable|preferred|optional|advantageous)\b", lowered):
            items.append(_item(line, "desirable", 0.88, explicit_blocker=False))
            continue

        # A standalone professional qualification under About You / an
        # explicit essential list is a candidate-confirmed prerequisite.
        # Treat it as an eligibility check rather than pretending an Evidence
        # Bank anecdote can prove possession of that qualification.
        qts_prerequisite = (
            section in {"essential", "eligibility"}
            and bool(re.fullmatch(
                r"(?:(?:(?:you|candidates|applicants)\s+)?must\s+(?:hold|have|possess)\s+(?:current\s+)?)?"
                r"(?:qualified teacher status(?:\s*\(qts\))?|qts)\.?",
                lowered,
            ))
        )
        if qts_prerequisite:
            items.append(_item(line, "eligibility", 0.96, explicit_blocker=True))
            continue

        if section != "desirable" and (any(cue in lowered for cue in eligibility_cues) or credential_mandatory):
            items.append(_item(line, "eligibility", 0.9, explicit_blocker=explicit_blocker))
            continue
        if _is_private_sector_practical_metadata(lowered) or _is_schedule_practical_metadata(lowered) or any(cue in lowered for cue in practical_cues):
            items.append(_item(line, "practical", 0.9, explicit_blocker=explicit_blocker))
            continue

        if re.match(r"^(?:salary|pay|benefits?)\s*:", lowered):
            section = None
            continue

        if (
            len(line) <= 420
            and _INLINE_CANDIDATE_PREFERENCE.match(lowered)
            and not re.search(r"\b(?:not|never|no)\b", lowered)
        ):
            clauses = re.split(r"\s*[,;]?\s+\b(?:but|however|whereas)\b\s*,?\s+", line, flags=re.IGNORECASE)
            if len(clauses) > 1:
                mandatory = [clause.strip(" ,;:") for clause in clauses[1:]
                             if re.search(r"\b(?:is essential|is required|are essential|are required|must demonstrate|must have|must hold)\b", clause, re.IGNORECASE)]
                if mandatory:
                    # Do not classify an explicitly mandatory clause as a preference.
                    items.append(_item(clauses[0].strip(" ,;:"), "desirable", 0.88))
                    for clause in mandatory:
                        items.append(_item(clause, "essential", 0.9))
                    continue
            items.append(_item(line, "desirable", 0.88, explicit_blocker=False))
            continue

        if section == "essential" and re.search(
            r"\b(?:is\s+(?:highly\s+)?desirable|would\s+be\s+(?:an\s+)?advantage(?:ous)?|is\s+(?:a|an)\s+(?:significant\s+)?advantage|(?:a|an)\s+bonus|nice\s+to\s+have)\b",
            lowered,
        ):
            items.append(_item(line.rstrip(";"), "desirable", 0.88, explicit_blocker=False))
            continue

        # Explicit Essential/Desirable sections remain authoritative. Person
        # Specification is broader, so it additionally requires a bullet or a
        # candidate-criterion signal to avoid turning introductory prose into an
        # essential requirement.
        if section in {"essential", "desirable"}:
            if in_person_specification and not _looks_like_person_spec_criterion(line, is_bullet):
                continue
            if len(line) <= 420 and lowered not in _LEAD_INS:
                items.append(_item(line.rstrip(";"), section, 0.9 if is_bullet else 0.86, explicit_blocker=False))
            continue

        # Outside a labelled criteria section, accept only self-identifying criteria.
        if len(line) <= 420 and (
            " is essential" in lowered
            or " is desirable" in lowered
            or lowered.startswith("must demonstrate ")
            or lowered.startswith("you must demonstrate ")
            or lowered.startswith("you must be able to ")
        ):
            category: Category = "desirable" if "desirable" in lowered else "essential"
            items.append(_item(line, category, 0.78, explicit_blocker=False))

    unique: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    seen_eligibility: set[str] = set()
    for item in items:
        if item["category"] == "eligibility":
            identity = _eligibility_identity(item["text"])
            if identity and identity in seen_eligibility:
                continue
            if identity:
                seen_eligibility.add(identity)
        key = (item["category"], item["text"].lower())
        if key in seen:
            continue
        seen.add(key)
        unique.append(item)

    return unique[:40]
