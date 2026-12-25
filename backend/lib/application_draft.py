"""Deterministic evidence-backed application draft helpers."""

from __future__ import annotations

import re
from typing import Any

from lib.application_plan import (
    ACTION_FIELDS, EvidencePlan, SourceFact, distributed_witness, plan_application, written_facts_support,
)
from lib.evidence_matching import _tokens

from lib.evidence_language import affirmative_action_clauses, has_negation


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


# These proofs apply only to standalone criteria. Compounds still require
# corroborated evidence for every component under the existing scope rules.
_TELEPHONE_CRITERION = re.compile(
    r"(?:confident telephone manner|experience (?:of |in )?handling (?:telephone|phone) (?:calls|enquiries)|"
    r"ability to answer (?:telephone|phone) (?:calls|enquiries))[.!]?", re.I,
)
_TELEPHONE_ACTION = re.compile(
    r"^I (?:answered|handled|fielded|took|responded to) (?:incoming )?(?:telephone|phone) (?:calls|enquiries|inquiries)\b",
    re.I,
)
_PACE_CRITERION = re.compile(r"(?:ability to )?deliver(?:ing)? at pace(?: under pressure)?[.!]?", re.I)
_PRIORITY_ACTION = re.compile(
    r"^I (?:(?:adjusted|reordered|sequenced) [^,]+, (?:then )?)?(?:prioriti[sz]ed (urgent (?:tasks|cases|requests|work))|"
    r"gave (urgent (?:tasks|cases|requests|work)) priority)\b", re.I,
)

# A location can lead a sentence without changing the subject of the action.
# Keep the opening bounded to ordinary place phrases in distributed prose.
_LOCATIVE_ACTION_PREFIX = re.compile(
    r"^(?:at|in)\s+(?:a|an|the|another|our|my)\s+(?:[a-z-]+\s+){0,2}"
    r"(?:depot|site|office|station|venue|branch|warehouse|facility|workshop|store|school|laboratory|clinic)\s*,\s*(?=I\s+)",
    re.I,
)


def _owned_priorities(clauses: list[str]) -> set[str]:
    return {(match[1] or match[2]).casefold() for clause in clauses if (match := _PRIORITY_ACTION.match(clause))}


def _timing_text(text: str) -> str:
    return " ".join(text.casefold().replace("ahead of", "before").split()).rstrip(".!?")


def _paraphrases_cited_capability(
    requirement: str, prose: str, facts: tuple[SourceFact, ...],
) -> bool:
    telephone = _TELEPHONE_CRITERION.fullmatch(requirement.strip())
    pace = _PACE_CRITERION.fullmatch(requirement.strip())
    if not (telephone or pace) or not written_facts_support(requirement, facts):
        return False
    written = list(affirmative_action_clauses(prose))
    recorded = [clause for fact in facts if fact.field == "actions" for clause in affirmative_action_clauses(fact.text)]
    outcomes = [fact.text for fact in facts if fact.field == "outcome"]
    if telephone:
        # A personally answered call and its visible, recorded result can
        # express the scenario within one sentence.
        return (any(_TELEPHONE_ACTION.match(clause) for clause in recorded)
                and any(_TELEPHONE_ACTION.match(clause) for clause in written)
                and any(
                    _timing_text(outcome) == _timing_text(re.split(r",\s+so\s+", clause, maxsplit=1, flags=re.I)[-1])
                    for outcome in outcomes for clause in written
                ))
    # Corroborate the same priority action and the same cutoff result. An
    # intended or late delivery, or one newly attributed to another actor,
    # does not match the recorded result.
    return (bool(_owned_priorities(written) & _owned_priorities(recorded))
            and any(_timing_text(outcome) == _timing_text(clause) for outcome in outcomes for clause in written))


def coverage(
    requirements: list[Any], paragraphs: list[dict[str, Any]], *, exact_prose: bool = True,
) -> list[dict[str, Any]]:
    """Audit visible evidence for each claimed criterion after final prose cleanup."""
    written_facts: dict[int, dict[str, list[SourceFact]]] = {}
    separate_episodes: dict[int, dict[str, list[SourceFact]]] = {}
    paraphrased: dict[int, list[str]] = {}
    for paragraph in paragraphs:
        visible = [
            (SourceFact(**fact), _matching_prose(fact["text"], paragraph["text"], exact=exact_prose))
            for fact in paragraph["supporting_facts"] if fact["text"]
        ]
        for index in paragraph["requirement_indices"]:
            allowed_ids = set(requirements[index].evidence_ids)
            by_card = written_facts.setdefault(index, {})
            is_separate = len(paragraph["evidence_ids"]) == 1
            if not exact_prose and is_separate:
                card_id = paragraph["evidence_ids"][0]
                if card_id in allowed_ids:
                    cited = tuple(source for source, _ in visible if source.evidence_id == card_id)
                    if _paraphrases_cited_capability(requirements[index].text, paragraph["text"], cited):
                        paraphrased.setdefault(index, []).append(card_id)
            for source, written in visible:
                card_id = source.evidence_id
                if written and card_id in allowed_ids:
                    by_card.setdefault(card_id, []).append(source)
                    if is_separate and card_id in paragraph["evidence_ids"]:
                        visible_fact = source
                        if source.field in ACTION_FIELDS:
                            action = _LOCATIVE_ACTION_PREFIX.sub("", written, count=1)
                            visible_fact = SourceFact(card_id, source.field, action)
                        separate_episodes.setdefault(index, {}).setdefault(card_id, []).append(visible_fact)

    result: list[dict[str, Any]] = []
    for index, requirement in enumerate(requirements):
        strength = str(getattr(requirement, "match_strength", "missing") or "missing").lower()
        verified = [
            evidence_id for evidence_id, facts in written_facts.get(index, {}).items()
            if any(fact.field in ACTION_FIELDS for fact in facts)
            and written_facts_support(requirement.text, tuple(facts))
        ]
        verified = list(dict.fromkeys([*verified, *paraphrased.get(index, [])]))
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
