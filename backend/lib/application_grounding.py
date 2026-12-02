"""Grounding helpers for evidence-backed application drafting."""

from __future__ import annotations

import re
from typing import Any

from lib.evidence_language import claimed_authority_verbs, owned_authority_verbs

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
_HANDOFF_WORD = re.compile(r"\b(?:delivered|submitted|sent|forwarded|dispatched)\b", re.I)
_HANDING_OVER = re.compile(r"\bhand(ed|ing)\s+(?:(?:it|them)\s+)?over\b", re.I)
_MODIFIERS = r"(?:(?:then|later|also|[a-z]+ly)\s+){0,4}"
_PARTICIPIAL_HANDOFF = re.compile(
    rf"(?:,\s*|\s+(?:before|by)\s+){_MODIFIERS}({'|'.join(_HANDOFF_PARTICIPLES)})\b", re.I,
)
_HANDOFF_MODIFIERS = re.compile(
    rf"\b{_MODIFIERS}(?=(?:{'|'.join(sorted(_HANDOFF_VERBS))})\b)", re.I,
)
_PASSIVE_FIRST_PERSON_HANDOFF = re.compile(
    rf"\b(?:was|were|been)\s+{_MODIFIERS}({'|'.join(sorted(_HANDOFF_VERBS))})\b\s+{_MODIFIERS}by me\b",
    re.I,
)

_PERSONAL_HANDOFF_RESPONSIBILITY = re.compile(
    rf"\bI\s+{_MODIFIERS}(?:was responsible for|took responsibility for|took ownership of)\s+"
    rf"({'|'.join(_HANDOFF_PARTICIPLES)})\b",
    re.I,
)


def _normalise_handoff(text: str) -> str:
    text = _HANDING_OVER.sub(lambda match: "delivered" if match[1].casefold() == "ed" else "delivering", text)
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


def _authority_claims_supported(paragraph: str, facts: list[dict[str, str]]) -> bool:
    vocabulary = {verb for family in _AUTHORITY_VERBS for verb in family}
    claimed = claimed_authority_verbs(paragraph, vocabulary)
    if not claimed:
        return True
    recorded: set[str] = set()
    for fact in facts:
        if fact["field"] in {"actions", "authority_context"}:
            recorded.update(owned_authority_verbs(
                fact["text"], vocabulary, allow_fragments=fact["field"] == "actions",
            ))
    return all(
        claimed.isdisjoint(family) or not recorded.isdisjoint(family)
        for family in _AUTHORITY_VERBS
    )


def _handoff_actor_preserved(
    paragraph: str, facts: list[dict[str, str]], evidence_ids: list[str], cards_by_id: dict[str, Any],
) -> bool:
    prose = _PERSONAL_HANDOFF_RESPONSIBILITY.sub(
        lambda match: "I " + _HANDOFF_PARTICIPLES[match[1].casefold()], _normalise_handoff(paragraph),
    )
    claimed = claimed_authority_verbs(prose, _HANDOFF_VERBS)
    claimed.update(match[1].casefold() for match in _PASSIVE_FIRST_PERSON_HANDOFF.finditer(prose))
    if not claimed:
        return True

    for evidence_id in evidence_ids:
        # Check the card's outcome even when the model omitted its reference.
        outcomes = [_normalise_handoff(text) for text in field_values(cards_by_id[evidence_id], "outcome")]
        if not any(_HANDOFF_WORD.search(text) for text in outcomes):
            continue
        owned = set()
        for fact in facts:
            if fact["evidence_id"] == evidence_id and fact["field"] in {"actions", "authority_context", "outcome"}:
                source = _normalise_handoff(fact["text"])
                owned.update(owned_authority_verbs(source, _HANDOFF_VERBS, allow_fragments=fact["field"] == "actions"))
                owned.update(match[1].casefold() for match in _PASSIVE_FIRST_PERSON_HANDOFF.finditer(source))
        if claimed - owned:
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

    facts, numeric_ok = _repair_numeric_grounding(text, facts, evidence_ids, cards_by_id)
    if not numeric_ok:
        return None, "unsupported_number"
    if not _authority_claims_supported(text, facts):
        return None, "authority_upgrade"
    if not _handoff_actor_preserved(text, facts, evidence_ids, cards_by_id):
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
