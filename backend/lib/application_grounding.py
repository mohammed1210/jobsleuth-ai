"""Grounding helpers for evidence-backed application drafting."""

from __future__ import annotations

import re
from typing import Any

from lib.evidence_language import PersonalAction, personal_actions

_ALLOWED_FIELDS = {
    "title",
    "situation",
    "task",
    "actions",
    "outcome",
    "reflection",
    "authority_context",
    "skills",
    "behaviours",
    "tags",
}
_ACTION_FIELDS = {"actions", "task", "authority_context"}
_AUTHORITY_VERBS = (
    ("lead", "led"),
    ("manage", "managed"),
    ("approve", "approved"),
    ("authorise", "authorised", "authorize", "authorized"),
    ("decide", "decided"),
    ("supervise", "supervised"),
    ("direct", "directed"),
    ("own", "owned"),
)

# Normalise handoff wording for attribution checks only. The prose and
# citations remain untouched.
_HANDOFF_PARTICIPLES = {
    "delivering": "delivered", "submitting": "submitted", "sending": "sent",
    "forwarding": "forwarded", "dispatching": "dispatched",
}
_HANDOFF_VERBS = set(_HANDOFF_PARTICIPLES.values())
_HANDING_OVER = re.compile(r"\bhand(ed|ing)\s+(?:(it|them)\s+)?over\b", re.I)
_MODIFIERS = r"(?:(?:then|later|also|[a-z]+ly)\s+){0,4}"
_PARTICIPIAL_HANDOFF = re.compile(
    rf"(?:,\s*|\s+(?:before|by)\s+){_MODIFIERS}({'|'.join(_HANDOFF_PARTICIPLES)})\b", re.I,
)
_HANDOFF_MODIFIERS = re.compile(
    rf"\b{_MODIFIERS}(?=(?:{'|'.join(sorted(_HANDOFF_VERBS))})\b)", re.I,
)
_PERSONAL_HANDOFF_RESPONSIBILITY = re.compile(
    rf"\bI\s+{_MODIFIERS}(?:was responsible for|took responsibility for|took ownership of)\s+"
    rf"({'|'.join(_HANDOFF_PARTICIPLES)})\b",
    re.I,
)


def _normalise_handoff(text: str) -> str:
    text = _HANDING_OVER.sub(lambda match: ("delivered" if match[1].casefold() == "ed" else "delivering")
                            + (f" {match[2]}" if match[2] else ""), text)
    text = _PARTICIPIAL_HANDOFF.sub(lambda match: ", " + _HANDOFF_PARTICIPLES[match[1].casefold()], text)
    return _HANDOFF_MODIFIERS.sub("", text)


def field_values(card: Any, field: str) -> list[str]:
    value = getattr(card, field, None)
    if value is None:
        return []
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    text = str(value).strip()
    return [text] if text else []


def card_facts(card: Any) -> dict[str, list[str]]:
    return {field: field_values(card, field) for field in _ALLOWED_FIELDS if field_values(card, field)}


def grounded_fact(card: Any, raw: Any) -> dict[str, str] | None:
    if not isinstance(raw, dict):
        return None
    field = str(raw.get("field", "")).strip()
    text = str(raw.get("text", "")).strip()
    if field not in _ALLOWED_FIELDS or not text:
        return None

    wanted = " ".join(text.lower().split())
    for source in field_values(card, field):
        source_normalised = " ".join(source.lower().split())
        if wanted and wanted in source_normalised:
            return {"field": field, "text": text[:700]}
    return None


def _numbers(value: str) -> set[str]:
    return set(re.findall(r"(?<![A-Za-z])\d+(?:[.,]\d+)?%?", value))


def _numeric_mentions(value: str) -> list[tuple[str, str]]:
    """Return number plus nearby unit, normalised enough to match 18-hour to 18 hours."""
    mentions: list[tuple[str, str]] = []
    for match in re.finditer(r"(?<![A-Za-z])(\d+(?:[.,]\d+)?%?)(?:\s*[-–]?\s*([A-Za-z]+))?", value):
        number = match.group(1)
        unit = (match.group(2) or "").lower().rstrip("s")
        mentions.append((number, unit))
    return mentions


def _fact_supports_numeric_mention(text: str, number: str, unit: str) -> bool:
    if number not in _numbers(text):
        return False
    if not unit or number.endswith("%"):
        return True
    lowered = text.lower()
    pattern = re.compile(rf"(?<![A-Za-z]){re.escape(number)}\s*[-–]?\s*([A-Za-z]+)")
    for match in pattern.finditer(lowered):
        source_unit = match.group(1).lower().rstrip("s")
        if source_unit == unit:
            return True
    return False


def _repair_numeric_grounding(
    paragraph: str,
    facts: list[dict[str, str]],
    evidence_ids: list[str],
    cards_by_id: dict[str, Any],
) -> tuple[list[dict[str, str]], bool]:
    """Attach an omitted exact numeric fact from the same evidence card when unambiguous."""
    repaired = list(facts)
    seen = {(fact.get("evidence_id", ""), fact.get("field", ""), fact.get("text", "")) for fact in repaired}

    for number, unit in _numeric_mentions(paragraph):
        if any(_fact_supports_numeric_mention(fact["text"], number, unit) for fact in repaired):
            continue

        candidates: list[dict[str, str]] = []
        for evidence_id in evidence_ids:
            card = cards_by_id[evidence_id]
            for field, values in card_facts(card).items():
                for text in values:
                    if _fact_supports_numeric_mention(text, number, unit):
                        candidate = {"evidence_id": evidence_id, "field": field, "text": text[:700]}
                        key = (evidence_id, field, text[:700])
                        if key not in seen:
                            candidates.append(candidate)

        # Automatic repair is deliberately conservative: ambiguous matches still fail.
        unique = {(item["evidence_id"], item["field"], item["text"]): item for item in candidates}
        if len(unique) != 1:
            return repaired, False
        chosen = next(iter(unique.values()))
        repaired.append(chosen)
        seen.add((chosen["evidence_id"], chosen["field"], chosen["text"]))

    return repaired, True


def _sensitive_claims_supported(
    prose: str, facts: list[dict[str, str]], evidence_ids: list[str], cards_by_id: dict[str, Any],
    *, handoff: bool = False,
) -> bool:
    families = {verb: family[0] for family in _AUTHORITY_VERBS for verb in family}
    if handoff:
        families = {verb: verb for verb in _HANDOFF_VERBS}
        prose = _PERSONAL_HANDOFF_RESPONSIBILITY.sub(
            lambda match: "I " + _HANDOFF_PARTICIPLES[match[1].casefold()], _normalise_handoff(prose),
        )
    vocabulary = set(families)
    claimed = personal_actions(prose, vocabulary, allow_fragments=False, generated=True, collect_recipients=handoff)
    if not claimed:
        return True

    fields = {"actions", "authority_context"}
    if handoff:
        fields.add("outcome")

    recorded: dict[str, set[PersonalAction]] = {evidence_id: set() for evidence_id in evidence_ids}
    for fact in facts:
        evidence_id, field = fact["evidence_id"], fact["field"]
        if field not in fields or evidence_id not in recorded:
            continue
        excerpt = _normalise_handoff(fact["text"]) if handoff else fact["text"]
        words = excerpt.lower().replace("’", "'").split()
        if not words:
            continue
        selected = re.compile(r"(?<!\w)" + r"\s+".join(map(re.escape, words)) + r"(?!\w)")
        occurrences: list[set[PersonalAction]] = []
        for source in field_values(cards_by_id[evidence_id], field):
            if handoff:
                source = _normalise_handoff(source)
            source = source.lower().replace("’", "'")
            for match in selected.finditer(source):
                # Context resolves the actor and antecedent. Only predicates
                # within this exact occurrence can supply evidence.
                occurrences.append({PersonalAction(
                    families[action.verb], action.target, action.recipients if handoff else frozenset(),
                ) for action in personal_actions(
                    source, vocabulary, allow_fragments=field == "actions", generated=False,
                    quote_span=match.span(), collect_recipients=handoff,
                ) if action.target})
        if occurrences:
            recorded[evidence_id].update(set.intersection(*occurrences))

    for claim in claimed:
        family = families[claim.verb]
        recipients = claim.recipients if handoff else frozenset()
        supporting = [evidence_id for evidence_id, items in recorded.items() if any(
            item.verb == family and item.target == claim.target and recipients <= item.recipients
            for item in items
        )]
        if len(supporting) != 1:
            return False
        # A same-object action on another incident is ambiguous even when that
        # incident's outcome was omitted from the paragraph's fact references.
        verbs = {verb for verb, canonical in families.items() if canonical == family}
        event = re.compile(r"\b(?:" + "|".join(sorted(verbs)) + r")\b", re.I)
        target = re.compile(r"\b" + re.escape(claim.target) + r"\b", re.I)
        for evidence_id in recorded.keys() - set(supporting):
            card = cards_by_id[evidence_id]
            for field in fields | {"outcome"}:
                for value in field_values(card, field):
                    value = _normalise_handoff(value) if handoff else value
                    if any(event.search(clause) and target.search(" ".join(re.findall(r"[\w'-]+", clause)))
                           for clause in re.split(r"[.!?;\n]+", value)):
                        return False
    return True


def validate_ai_paragraph_detailed(
    raw: Any,
    cards_by_id: dict[str, Any],
    requirement_count: int,
) -> tuple[dict[str, Any] | None, str]:
    """Validate one generated paragraph and return a non-sensitive rejection reason."""

    if not isinstance(raw, dict):
        return None, "invalid_shape"
    text = str(raw.get("text", "")).strip()
    if not text:
        return None, "empty_text"

    requirement_indices: list[int] = []
    for value in raw.get("requirement_indices", []):
        try:
            index = int(value)
        except (TypeError, ValueError):
            continue
        if 0 <= index < requirement_count and index not in requirement_indices:
            requirement_indices.append(index)
    if not requirement_indices:
        return None, "invalid_requirement_indices"

    evidence_ids = [str(value).strip() for value in raw.get("evidence_ids", []) if str(value).strip()]
    evidence_ids = list(dict.fromkeys(evidence_ids))
    if not evidence_ids or any(evidence_id not in cards_by_id for evidence_id in evidence_ids):
        return None, "invalid_evidence_ids"

    facts: list[dict[str, str]] = []
    action_fact_found = False
    for raw_fact in raw.get("supporting_facts", []):
        if not isinstance(raw_fact, dict):
            continue
        evidence_id = str(raw_fact.get("evidence_id", "")).strip()
        card = cards_by_id.get(evidence_id)
        if card is None or evidence_id not in evidence_ids:
            continue
        fact = grounded_fact(card, raw_fact)
        if fact is None:
            continue
        fact["evidence_id"] = evidence_id
        facts.append(fact)
        if fact["field"] in _ACTION_FIELDS:
            action_fact_found = True

    if not facts:
        return None, "no_grounded_facts"
    if not action_fact_found:
        return None, "missing_action_fact"

    cited_facts = facts[:8]
    facts, numeric_ok = _repair_numeric_grounding(text, facts, evidence_ids, cards_by_id)
    if not numeric_ok:
        return None, "unsupported_number"
    if not _sensitive_claims_supported(text, cited_facts, evidence_ids[:5], cards_by_id):
        return None, "authority_upgrade"
    if not _sensitive_claims_supported(text, cited_facts, evidence_ids[:5], cards_by_id, handoff=True):
        return None, "delivery_actor_upgrade"

    return {
        "text": text[:5000],
        "requirement_indices": requirement_indices,
        "evidence_ids": evidence_ids[:5],
        "supporting_facts": facts[:8],
        "grounding_status": "grounded",
    }, "ok"


def validate_ai_paragraph(raw: Any, cards_by_id: dict[str, Any], requirement_count: int) -> dict[str, Any] | None:
    """Validate one generated paragraph against exact Evidence Card facts."""
    paragraph, _ = validate_ai_paragraph_detailed(raw, cards_by_id, requirement_count)
    return paragraph
