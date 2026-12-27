"""Structured, source-grounded vacancy intelligence API."""

from __future__ import annotations

import re
from typing import Any, Literal

from fastapi import APIRouter, Header
from pydantic import BaseModel, Field

from lib.evidence_matching import independent_criterion_parts
from lib.vacancy_ai import semantic_extract
from lib.vacancy_extraction import (
    classify_future_employment_item, deterministic_extract, is_non_requirement_text,
    is_pure_non_requirement_source, is_qualification_alternative, scoped_role_conditions, scoped_condition_item,
)
from routes.saved_jobs import verify_supabase_user

router = APIRouter(prefix="/vacancy-intelligence", tags=["vacancy_intelligence"])


class VacancyIntelligenceRequest(BaseModel):
    vacancy_text: str = Field(min_length=40, max_length=30000)


class ExtractedItem(BaseModel):
    text: str
    category: Literal["eligibility", "essential", "desirable", "trainable", "practical"]
    source_text: str
    confidence: float = Field(ge=0, le=1)
    explicit_blocker: bool = False


def _group(items: list[dict[str, Any]], category: str) -> list[dict[str, Any]]:
    return [item for item in items if item.get("category") == category]


def _normalise(value: str) -> str:
    return re.sub(r"\W+", " ", value.lower()).strip()


def _same_text(left: dict[str, Any], right: dict[str, Any]) -> bool:
    left_text = _normalise(str(left.get("text", "")))
    right_text = _normalise(str(right.get("text", "")))
    if not left_text or not right_text:
        return False
    return left_text == right_text or left_text in right_text or right_text in left_text


def _exact_text(left: dict[str, Any], right: dict[str, Any]) -> bool:
    left_text = _normalise(str(left.get("text", "")))
    right_text = _normalise(str(right.get("text", "")))
    return bool(left_text and right_text and left_text == right_text)


def _same_requirement(left: dict[str, Any], right: dict[str, Any]) -> bool:
    if left.get("category") != right.get("category"):
        return False
    return _same_text(left, right)


def _is_non_requirement_heading(item: dict[str, Any]) -> bool:
    """Drop obvious advert navigation/section questions, not candidate criteria."""
    text = str(item.get("text", "")).strip()
    if not text:
        return True
    # Even an otherwise grounded model output can mislabel perks or process
    # copy as Essential. Reject those lines before hybrid reconciliation.
    source = str(item.get("source_text", "")).strip()
    if is_non_requirement_text(text) or (source and is_pure_non_requirement_source(source)):
        return True
    return bool(
        text.endswith("?")
        and re.match(r"^(who|what|when|where|why|how)\b", text, flags=re.IGNORECASE)
    )


def _dedupe_items(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    deduped: list[dict[str, Any]] = []
    for candidate in items:
        candidate = classify_future_employment_item(candidate)
        if _is_non_requirement_heading(candidate):
            continue
        if any(_same_requirement(candidate, existing) for existing in deduped):
            continue
        deduped.append(candidate)
    return deduped


def _compound_fragment_indices(compound: dict[str, Any], rows: list[dict[str, Any]]) -> list[int]:
    """Identify exact components cited from the same authored essential line."""
    if compound["category"] != "essential":
        return []
    parts = independent_criterion_parts(compound["text"])
    if len(parts) < 2:
        return []
    part_texts = {_normalise(part) for part in parts}
    compound_source = f" {_normalise(compound['source_text'])} "
    indices = []
    for index, row in enumerate(rows):
        label = _normalise(row["text"])
        source = f" {_normalise(row['source_text'])} "
        if row["category"] == "essential" and label in part_texts and f" {label} " in source and source in compound_source:
            indices.append(index)
    return indices


def _reconcile_items(
    semantic_items: list[dict[str, Any]] | None,
    deterministic_items: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], str]:
    """Prefer semantic extraction, then supplement clearly grounded omissions.

    Semantic extraction is useful for interpreting prose-heavy adverts, while the
    deterministic extractor is intentionally conservative and strong at explicit
    sectioned criteria. Using both prevents a model from silently dropping most of
    an Essential/Desirable/Person Specification section while retaining source
    grounding.

    Reconciliation deliberately resolves exact text/category conflicts before
    considering substring similarity. A broader essential requirement and a more
    specific desirable requirement may legitimately overlap in wording and must not
    collapse into one another simply because one string contains the other.
    """

    deterministic_items = _dedupe_items(deterministic_items)
    if not semantic_items:
        return deterministic_items, "deterministic-v2"

    merged = _dedupe_items(semantic_items)
    supplemented = False
    for candidate in deterministic_items:
        if _is_non_requirement_heading(candidate):
            continue

        fragments = _compound_fragment_indices(candidate, merged)
        if fragments:
            first, *others = fragments
            merged[first] = candidate
            for index in reversed(others):
                del merged[index]
            supplemented = True
            continue

        exact_index = next(
            (index for index, existing in enumerate(merged) if _exact_text(candidate, existing)),
            None,
        )
        if exact_index is not None:
            existing = merged[exact_index]
            if existing.get("category") != candidate.get("category"):
                merged[exact_index] = candidate
                supplemented = True
            continue

        # Fuzzy/substring matching is only safe within the same category. Across
        # categories, overlapping wording can represent two genuine requirements
        # (for example a broad essential criterion plus a narrower desirable one).
        same_category_index = next(
            (index for index, existing in enumerate(merged) if _same_requirement(candidate, existing)),
            None,
        )
        if same_category_index is not None:
            continue

        merged.append(candidate)
        supplemented = True

    return _dedupe_items(merged)[:40], "hybrid-grounded-v4" if supplemented else "openai-grounded-v3"


@router.post("")
async def vacancy_intelligence(
    request: VacancyIntelligenceRequest,
    authorization: str | None = Header(None),
) -> dict[str, Any]:
    await verify_supabase_user(authorization)

    semantic_items = semantic_extract(request.vacancy_text)
    deterministic_items = deterministic_extract(request.vacancy_text)
    # Reconcile exact source fragments against complete advert conditions before
    # model categories can create a false global gate or a mandatory credential.
    scoped = scoped_role_conditions(request.vacancy_text)
    alternatives = [item for item in deterministic_items if item["category"] == "eligibility"
                    and is_qualification_alternative(item["source_text"])]
    if semantic_items:
        corrected = []
        for item in semantic_items:
            source = _normalise(str(item.get("source_text", "")))
            if not source:
                corrected.append(item)
                continue
            scoped_match = next(((role, line) for _, role, line in scoped
                                 if len(source) >= 20 and source in _normalise(line)
                                 and _normalise(request.vacancy_text).count(source) == 1), None)
            alternative = next((alt for alt in alternatives
                                if len(source) >= 20 and source in _normalise(alt["source_text"])), None)
            if scoped_match:
                corrected.append(scoped_condition_item(*scoped_match))
            elif alternative:
                corrected.append(alternative)
            else:
                corrected.append(item)
        semantic_items = corrected
    items, provider = _reconcile_items(semantic_items, deterministic_items)

    typed_items = [ExtractedItem(**item).model_dump() for item in items]
    requirements = [item for item in typed_items if item["category"] in {"essential", "desirable", "trainable"}]
    low_confidence = sum(1 for item in typed_items if item["confidence"] < 0.65)

    return {
        "ok": True,
        "provider": provider,
        "eligibility": _group(typed_items, "eligibility"),
        "requirements": requirements,
        "practical": _group(typed_items, "practical"),
        "summary": {
            "items": len(typed_items),
            "eligibility": len(_group(typed_items, "eligibility")),
            "requirements": len(requirements),
            "practical": len(_group(typed_items, "practical")),
            "low_confidence": low_confidence,
        },
    }
