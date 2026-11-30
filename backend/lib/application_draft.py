"""Deterministic evidence-backed application draft helpers."""

from __future__ import annotations

import re
from typing import Any

from lib.application_plan import (
    ACTION_FIELDS, EvidencePlan, SourceFact, distributed_witness, plan_application, written_facts_support,
)
from lib.evidence_matching import _tokens

from lib.evidence_language import has_negation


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
        "requirement_indices": sorted(index for index, bundle in plan.criteria.items() if card_id in bundle.evidence_ids),
        "evidence_ids": [card_id],
        "supporting_facts": [fact.reference() for fact in facts],
        "grounding_status": "grounded",
    } for card_id, facts in plan.groups.items()]


def _matching_prose(fact: str, prose: str, *, exact: bool) -> str:
    needle = " ".join(fact.casefold().split())
    if exact:
        return fact if needle in " ".join(prose.casefold().split()) else ""
    terms = _tokens(fact)
    closest = ""
    best_overlap = 0
    # Keep corroboration inside a sentence and reject polarity changes.
    for sentence in re.split(r"(?<=[.!?])\s+|\n+", prose):
        if has_negation(fact) != has_negation(sentence):
            continue
        if needle in " ".join(sentence.casefold().split()):
            return sentence
        overlap = len(terms & _tokens(sentence))
        if overlap > best_overlap and overlap >= 3 and overlap * 5 >= len(terms) * 2:
            closest, best_overlap = sentence, overlap
    return closest


def coverage(
    requirements: list[Any], paragraphs: list[dict[str, Any]], *, exact_prose: bool = True,
) -> list[dict[str, Any]]:
    """Audit visible evidence for each claimed criterion after final prose cleanup."""
    written_facts: dict[int, dict[str, list[SourceFact]]] = {}
    separate_episodes: dict[int, dict[str, list[SourceFact]]] = {}
    for paragraph in paragraphs:
        visible = [
            (SourceFact(**fact), _matching_prose(fact["text"], paragraph["text"], exact=exact_prose))
            for fact in paragraph["supporting_facts"] if fact["text"]
        ]
        for index in paragraph["requirement_indices"]:
            allowed_ids = set(requirements[index].evidence_ids)
            by_card = written_facts.setdefault(index, {})
            is_separate = len(paragraph["evidence_ids"]) == 1
            for source, written in visible:
                card_id = source.evidence_id
                if written and card_id in allowed_ids:
                    by_card.setdefault(card_id, []).append(source)
                    if is_separate and card_id in paragraph["evidence_ids"]:
                        visible_fact = SourceFact(card_id, source.field, written) if source.field in ACTION_FIELDS else source
                        separate_episodes.setdefault(index, {}).setdefault(card_id, []).append(visible_fact)

    result: list[dict[str, Any]] = []
    for index, requirement in enumerate(requirements):
        strength = str(getattr(requirement, "match_strength", "missing") or "missing").lower()
        verified = [
            evidence_id for evidence_id, facts in written_facts.get(index, {}).items()
            if any(fact.field in ACTION_FIELDS for fact in facts)
            and written_facts_support(requirement.text, tuple(facts))
        ]
        if not verified:
            witness = distributed_witness(requirement.text, {
                card_id: tuple(facts) for card_id, facts in separate_episodes.get(index, {}).items()
            })
            verified = list(dict.fromkeys(fact.evidence_id for fact in witness))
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
