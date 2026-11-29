"""Deterministic evidence-backed application draft helpers."""

from __future__ import annotations

import re
from types import SimpleNamespace
from typing import Any

from lib.application_grounding import field_values
from lib.evidence_matching import (
    _tokens,
    deterministic_match,
    has_personal_management_scope,
    has_school_setting_experience,
    requires_personal_management_scope,
    requires_school_setting_experience,
)
from lib.transferable_capabilities import transferable_action_support, transferable_requirement_gaps

_ACTION_FIELDS = {"actions", "authority_context"}
_NEGATION = re.compile(r"\b(?:not|never|without|didn[’']t|couldn[’']t)\b", re.I)
_NARRATIVE_FIELDS = ("situation", "task", "actions", "authority_context", "outcome", "reflection")


def supported_requirement(requirement: Any) -> bool:
    return (
        str(getattr(requirement, "match_strength", "")).lower() in {"strong", "partial"}
        and bool(getattr(requirement, "evidence_ids", []) or [])
    )


def _fit_facts(card: Any, evidence_id: str, word_budget: int) -> list[dict[str, str]]:
    """Fit whole source facts. Select actions and outcomes first, then write in narrative order."""
    facts = [
        {"evidence_id": evidence_id, "field": field, "text": value}
        for field in _NARRATIVE_FIELDS
        for value in field_values(card, field)
    ]
    priority = {"actions": 0, "outcome": 1, "authority_context": 2, "task": 3, "situation": 4, "reflection": 5}
    selected: list[int] = []
    seen: set[str] = set()
    for index in sorted(range(len(facts)), key=lambda i: priority[facts[i]["field"]]):
        text = facts[index]["text"]
        words = len(text.split())
        if text.casefold() in seen or words > word_budget:
            continue
        selected.append(index)
        seen.add(text.casefold())
        word_budget -= words
        if len(selected) == 8:
            break
    return [facts[index] for index in sorted(selected)]


def _clean_sentence(value: str) -> str:
    text = " ".join(value.split()).strip()
    if text and text[-1] not in ".!?":
        text += "."
    return text


def deterministic_draft(
    requirements: list[Any],
    cards_by_id: dict[str, Any],
    role_title: str,
    word_limit: int = 500,
) -> list[dict[str, Any]]:
    """Compose one grounded paragraph per Evidence Card, not per criterion."""
    grouped: dict[str, list[int]] = {}
    for index, requirement in enumerate(requirements):
        if not supported_requirement(requirement):
            continue
        evidence_ids = [str(value) for value in (getattr(requirement, "evidence_ids", []) or [])]
        evidence_id = next((value for value in evidence_ids if value in cards_by_id), None)
        if evidence_id:
            grouped.setdefault(evidence_id, []).append(index)

    if not grouped:
        return []

    def priority(item: tuple[str, list[int]]) -> tuple[int, int]:
        _, indices = item
        essential = sum(
            1 for index in indices
            if str(getattr(requirements[index], "category", "essential")) == "essential"
        )
        return (essential, len(indices))

    ordered = sorted(grouped.items(), key=priority, reverse=True)
    paragraphs: list[dict[str, Any]] = []
    remaining = max(1, int(word_limit))

    for position, (evidence_id, indices) in enumerate(ordered):
        card = cards_by_id[evidence_id]
        groups_left = max(1, len(ordered) - position)
        paragraph_budget = min(remaining, max(35, remaining // groups_left))
        facts = _fit_facts(card, evidence_id, paragraph_budget)
        if not facts:
            continue
        text = " ".join(_clean_sentence(fact["text"]) for fact in facts)
        paragraphs.append({
            "text": text,
            "requirement_indices": indices,
            "evidence_ids": [evidence_id],
            "supporting_facts": facts,
            "grounding_status": "grounded",
        })
        remaining -= len(text.split())
        if remaining <= 0:
            break

    return paragraphs


def _fact_appears_in_prose(fact: str, prose: str, *, exact: bool) -> bool:
    if exact:
        return " ".join(fact.casefold().split()) in " ".join(prose.casefold().split())
    terms = _tokens(fact)
    # Keep corroboration inside a sentence and reject polarity changes.
    for sentence in re.split(r"(?<=[.!?])\s+|\n+", prose):
        if bool(_NEGATION.search(fact)) != bool(_NEGATION.search(sentence)):
            continue
        if " ".join(fact.casefold().split()) in " ".join(sentence.casefold().split()):
            return True
        overlap = len(terms & _tokens(sentence))
        if overlap >= 3 and overlap * 5 >= len(terms) * 2:
            return True
    return False

def _written_card_supports(requirement: str, facts: list[dict[str, str]]) -> bool:
    fields = {
        field: " ".join(fact["text"] for fact in facts if fact["field"] == field)
        for field in _NARRATIVE_FIELDS if field != "actions"
    }
    actions = [fact["text"] for fact in facts if fact["field"] == "actions"]
    card = SimpleNamespace(**fields, actions=actions)
    if requires_personal_management_scope(requirement) and not has_personal_management_scope(card):
        return False
    if requires_school_setting_experience(requirement) and not has_school_setting_experience(card):
        return False
    if transferable_requirement_gaps(requirement, card):
        return False
    match = deterministic_match(requirement, card)
    transfer = transferable_action_support(requirement, card)
    if match["strength"] == "strong" and transfer and transfer[0] >= 72:
        return True
    terms = _tokens(requirement) - {"experience", "excellent", "demonstrat", "strong", "ability", "good", "skills"}
    action_terms = _tokens(" ".join([*actions, fields["authority_context"]]))
    if not terms & action_terms:
        return False
    relevant = action_terms | _tokens(fields["outcome"])
    return match["strength"] == "strong" or len(terms & relevant) * 2 >= len(terms)


def coverage(
    requirements: list[Any], paragraphs: list[dict[str, Any]], *, exact_prose: bool = True,
) -> list[dict[str, Any]]:
    """Audit visible evidence for each claimed criterion after final prose cleanup."""
    written_facts: dict[int, dict[str, list[dict[str, str]]]] = {}
    for paragraph in paragraphs:
        visible = [
            fact for fact in paragraph["supporting_facts"]
            if fact["text"] and _fact_appears_in_prose(fact["text"], paragraph["text"], exact=exact_prose)
        ]
        for index in paragraph["requirement_indices"]:
            allowed_ids = set(requirements[index].evidence_ids)
            by_card = written_facts.setdefault(index, {})
            for fact in visible:
                if fact["evidence_id"] in allowed_ids:
                    by_card.setdefault(fact["evidence_id"], []).append(fact)

    result: list[dict[str, Any]] = []
    for index, requirement in enumerate(requirements):
        strength = str(getattr(requirement, "match_strength", "missing") or "missing").lower()
        verified = [
            evidence_id for evidence_id, facts in written_facts.get(index, {}).items()
            if any(fact["field"] in _ACTION_FIELDS for fact in facts)
            and _written_card_supports(requirement.text, facts)
        ]
        if verified and strength in {"strong", "partial"}:
            status = "covered" if strength == "strong" else "partially-covered"
        elif strength in {"weak", "missing"}:
            status = "evidence-gap"
        else:
            status = "not-used"
        result.append({
            "requirement": requirement.text,
            "category": requirement.category,
            "match_strength": strength,
            "status": status,
            "evidence_ids": verified,
        })
    return result


def word_count(paragraphs: list[dict[str, Any]]) -> int:
    return sum(len(str(paragraph.get("text", "")).split()) for paragraph in paragraphs)
