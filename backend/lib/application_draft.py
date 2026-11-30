"""Deterministic evidence-backed application draft helpers."""

from __future__ import annotations

import re
from typing import Any

from lib.application_plan import ACTION_FIELDS, EvidencePlan, SourceFact, plan_application, written_facts_support
from lib.evidence_matching import _tokens

_NEGATION = re.compile(r"\b(?:not|never|without|didn[’']t|couldn[’']t)\b", re.I)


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
    *,
    plan: EvidencePlan | None = None,
) -> list[dict[str, Any]]:
    """Compose one grounded paragraph per selected Evidence Card."""
    if plan is None:
        plan = plan_application(requirements, cards_by_id, word_limit)
    return [{
        "text": " ".join(dict.fromkeys(_clean_sentence(fact.text) for fact in facts)),
        "requirement_indices": sorted(index for index, bundle in plan.criteria.items() if bundle.evidence_id == card_id),
        "evidence_ids": [card_id],
        "supporting_facts": [fact.reference() for fact in facts],
        "grounding_status": "grounded",
    } for card_id, facts in plan.groups.items()]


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
            if any(fact["field"] in ACTION_FIELDS for fact in facts)
            and written_facts_support(requirement.text, tuple(SourceFact(**fact) for fact in facts))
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
