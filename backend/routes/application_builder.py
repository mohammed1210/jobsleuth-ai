"""Evidence-backed application drafting API."""

from __future__ import annotations

import logging
import re
from typing import Any, Literal

from fastapi import APIRouter, Header
from pydantic import BaseModel, Field

from lib.application_ai import semantic_application_draft
from lib.application_draft import coverage, deterministic_draft
from lib.application_plan import plan_application
from lib.application_readiness import missing_direct_school_experience
from lib.vacancy_extraction import is_non_requirement_text
from routes.saved_jobs import verify_supabase_user

router = APIRouter(prefix="/application-builder", tags=["application_builder"])
logger = logging.getLogger(__name__)

_META_VERBS = r"demonstrates|shows|illustrates|supports|underpins|evidences|addresses|highlights"
_META_COMMENTARY_RE = re.compile(
    rf"(?i)\(?\s*(?:this paragraph|this evidence|this example|the above)\s+(?:{_META_VERBS})\b[^.!?)]*(?:[.!?]\s*\)?|\))?"
)


# Explicit editor/audit language sometimes lives inside imported card fields.
# Remove only complete, recognisable meta sentences. Do not strip substantive
# limitations such as "I made a recommendation; final approval remained
# with the manager", or convert them into affirmative claims.
_INTERNAL_NOTE_RE = re.compile(
    r"^(?:(?:this (?:card|example)|the source account) (?:does not (?:claim|assert|establish)|describes responsibilities)|"
    r"(?:a specific measurable outcome|no specific quantified [^.!?]+) has (?:not yet been recorded|been supplied)|"
    r"I have not claimed (?:specialist [^.!?]{0,60}qualifications|system administrator permissions|a measured productivity improvement)|"
    r"[^.!?]{1,80} proficiency has been mentioned separately but is not treated as demonstrated)\b",
    re.I,
)


class ApplicationFactReference(BaseModel):
    field: str
    text: str


class ApplicationEvidenceLink(BaseModel):
    evidence_id: str
    facts: list[ApplicationFactReference] = Field(default_factory=list)


class ApplicationRequirement(BaseModel):
    text: str
    category: Literal["essential", "desirable", "trainable"] = "essential"
    match_strength: Literal["strong", "partial", "weak", "missing", "trainable"] = "missing"
    evidence_ids: list[str] = Field(default_factory=list)
    evidence_facts: list[ApplicationEvidenceLink] = Field(default_factory=list)


class ApplicationEvidence(BaseModel):
    id: str
    title: str = ""
    situation: str = ""
    task: str = ""
    actions: list[str] = Field(default_factory=list)
    outcome: str = ""
    reflection: str = ""
    tags: list[str] = Field(default_factory=list)
    behaviours: list[str] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    authority_context: str | None = None
    confidence: int = Field(default=70, ge=0, le=100)


class ApplicationBuilderRequest(BaseModel):
    job: dict[str, Any] = Field(default_factory=dict)
    application_type: Literal["statement_of_suitability", "criteria_response", "cover_letter"] = "statement_of_suitability"
    word_limit: int = Field(default=500, ge=100, le=5000)
    lead_question: str | None = Field(default=None, max_length=1200)
    requirements: list[ApplicationRequirement] = Field(default_factory=list)
    evidence_cards: list[ApplicationEvidence] = Field(default_factory=list)


def _clean_meta_commentary(text: str) -> str:
    """Remove assessor-facing narration while preserving the candidate's evidence prose."""
    cleaned = " ".join(
        sentence for sentence in re.split(r"(?<=[.!?])\s+", text)
        if not _INTERNAL_NOTE_RE.match(sentence.strip())
    )
    # A known editorial suffix may follow a substantive first-person clause.
    # Keep the original clause and its sentence boundary.
    cleaned = re.sub(
        r";\s*this card describes responsibilities[^.!?]*(?=[.!?]|$)", "", cleaned, flags=re.I,
    )
    cleaned = _META_COMMENTARY_RE.sub("", cleaned)
    cleaned = re.sub(r"\s+([,.;:!?])", r"\1", cleaned)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    return cleaned.strip(" \t\n;,-")


def _strip_internal_titles(text: str, titles: list[str]) -> str:
    """Strip exact parenthetical card labels, not legitimate parenthetical prose."""
    labels = {" ".join(title.casefold().split()) for title in titles if len(title.strip()) >= 12}
    return re.sub(r"\s*\(([^()\n]+)\)", lambda m: "" if " ".join(m.group(1).casefold().split()) in labels else m.group(0), text)


def _normalise_paragraphs(paragraphs: list[dict[str, Any]], cards_by_id: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    cards_by_id = cards_by_id or {}
    normalised: list[dict[str, Any]] = []
    for paragraph in paragraphs:
        item = dict(paragraph)
        titles = [str(cards_by_id[eid].title or "") for eid in item.get("evidence_ids", []) if eid in cards_by_id]
        text = _clean_meta_commentary(_strip_internal_titles(str(item.get("text", "")), titles))
        if not text:
            continue
        item["text"] = text
        normalised.append(item)
    return normalised


def _compose_draft(paragraphs: list[dict[str, Any]]) -> str:
    """Compose only evidence-bearing prose; avoid generic opening/closing filler."""
    return "\n\n".join(paragraph["text"].strip() for paragraph in paragraphs if paragraph.get("text", "").strip())


def _frame_cover_letter(draft: str, intro: str, closing: str, word_limit: int) -> str:
    """Add neutral framing only when missing and when it fits the word allowance."""
    if not draft:
        return draft
    # The role-focused opening and professional close may already be integrated
    # into the grounded prose. Do not duplicate those sentences.
    opening = draft.split("\n\n", 1)[0]
    ending = draft.rsplit("\n\n", 1)[-1]
    parts = []
    if not re.search(r"\b(?:applying|application|interest in|wish to apply|would like to apply)\b", opening, re.I):
        parts.append(intro)
    parts.append(draft)
    if not re.search(r"\b(?:thank you|look forward|welcome the opportunity|would welcome|would be pleased)\b", ending, re.I):
        parts.append(closing)
    framed = "\n\n".join(parts)
    return framed if len(framed.split()) <= word_limit else draft


_FRAMING_SENTENCE = re.compile(
    r"^(?:I (?:am applying|wish to apply|would like to apply|would welcome|welcome the opportunity|look forward|would be pleased)|"
    r"Thank you|I believe (?:my|these) .*? (?:would|could|will))\b", re.I
)


def _framing_only(text: str) -> bool:
    sentences = [sentence.strip() for sentence in re.split(r"(?<=[.!?])\s+", text) if sentence.strip()]
    return bool(sentences) and all(_FRAMING_SENTENCE.match(sentence) for sentence in sentences)


def _semantic_quality_gate(paragraphs: list[dict[str, Any]], requirements: list[Any],
                           cards_by_id: dict[str, Any]) -> str | None:
    """Prevent a surviving generic close or severely incomplete body passing as a draft."""
    if not any(not _framing_only(paragraph["text"]) for paragraph in paragraphs):
        return "semantic_no_substantive_body"
    strong = {index for index, requirement in enumerate(requirements)
              if requirement.category == "essential" and requirement.match_strength == "strong"
              and any(eid in cards_by_id for eid in requirement.evidence_ids)}
    covered = {
        index for index, item in enumerate(coverage(requirements, paragraphs, exact_prose=False))
        if item["status"] == "covered"
    }
    if strong and len(strong & covered) * 2 < len(strong):
        return "semantic_insufficient_strong_coverage"
    return None


@router.post("")
async def build_application(
    request: ApplicationBuilderRequest,
    authorization: str | None = Header(None),
) -> dict[str, Any]:
    await verify_supabase_user(authorization)

    role_title = str(request.job.get("title", "the role") or "the role").strip()[:300]
    organisation = str(request.job.get("organisation", request.job.get("company", "")) or "").strip()[:300]
    cards_by_id = {card.id: card for card in request.evidence_cards if card.id}
    # Defence in depth: saved assessments or older clients may still send
    # employer perks, deadlines and contact information as fake essentials.
    requirements = [item for item in request.requirements if not is_non_requirement_text(item.text)]

    # A school-workplace experience requirement is not met by generic
    # transferable operations skills. Return useful gaps rather than an
    # unrelated submission-style narrative, even if a client supplies an
    # optimistic match_strength. Other role types remain unaffected.
    role_experience_gaps = missing_direct_school_experience(requirements, cards_by_id)
    if role_experience_gaps:
        return {
            "ok": True,
            "can_generate": False,
            "provider": "role-readiness-guard-v1",
            "fallback_reason": "missing_direct_school_experience",
            "application_type": request.application_type,
            "word_limit": request.word_limit,
            "word_count": 0,
            "draft": "",
            "paragraphs": [],
            "coverage": coverage(requirements, []),
            "warnings": [
                "A full role-specific application draft is paused because direct school-setting experience "
                "required by the vacancy is not verified in the linked Evidence Bank examples. "
                "Transferable experience may still be useful, but it does not establish this requirement.",
                *[f"Add a genuine, verifiable example for: {item}" for item in role_experience_gaps[:5]],
                "You can still review the employer's instructions and strengthen your evidence; this is not "
                "a determination of whether the employer will consider your application.",
            ],
        }

    cover_letter_intro = ""
    cover_letter_closing = ""
    body_budget = request.word_limit
    if request.application_type == "cover_letter":
        organisation_phrase = f" at {organisation}" if organisation else ""
        cover_letter_intro = f"I am applying for the {role_title} role{organisation_phrase}."
        cover_letter_closing = "Thank you for considering my application."
        framing_words = len(cover_letter_intro.split()) + len(cover_letter_closing.split())
        if body_budget - framing_words >= 35:
            body_budget -= framing_words
    plan = plan_application(requirements, cards_by_id, body_budget)

    paragraphs, semantic_status = semantic_application_draft(
        requirements,
        cards_by_id,
        role_title,
        organisation,
        request.application_type,
        body_budget,
        plan=plan,
        lead_question=request.lead_question if request.application_type == "statement_of_suitability" else None,
    )
    if paragraphs:
        paragraphs = _normalise_paragraphs(paragraphs, cards_by_id)
    provider = "openai-grounded-v1" if paragraphs else "deterministic-grounded-v2"
    fallback_reason: str | None = None if paragraphs else semantic_status

    semantic_draft = _compose_draft(paragraphs or [])
    if paragraphs and len(semantic_draft.split()) > request.word_limit:
        fallback_reason = "semantic_over_word_limit"
        paragraphs = None

    if paragraphs:
        # Generic framing never establishes a criterion. The server adds neutral
        # cover-letter framing after the body passes the quality gate.
        paragraphs = [paragraph for paragraph in paragraphs if not _framing_only(paragraph["text"])]
        quality_failure = _semantic_quality_gate(paragraphs, requirements, cards_by_id)
        if quality_failure:
            fallback_reason = quality_failure
            paragraphs = None

    fallback_used = not paragraphs
    # Deterministic fallback is a collection of copied evidence, not a
    # role-tailored letter. With only Partial/Weak/Missing matches, publishing
    # a full-length freight narrative for an unrelated receptionist vacancy
    # is misleading even when the applicant clicked "use current evidence".
    # A grounded semantic draft can still proceed when it passes validation.
    has_essential_requirements = any(item.category == "essential" for item in requirements)
    strong_role_evidence = any(
        item.match_strength == "strong"
        and (item.category == "essential" or not has_essential_requirements)
        and any(evidence_id in cards_by_id for evidence_id in item.evidence_ids)
        for item in requirements
    )
    if fallback_used and not strong_role_evidence:
        return {
            "ok": True,
            "can_generate": False,
            "provider": "evidence-readiness-guard-v2",
            "fallback_reason": "no_strong_essential_evidence",
            "application_type": request.application_type,
            "word_limit": request.word_limit,
            "word_count": 0,
            "draft": "",
            "paragraphs": [],
            "coverage": coverage(requirements, []),
            "warnings": [
                "A relevant application draft could not be prepared from the current evidence. "
                "The recorded examples do not strongly demonstrate an essential requirement, "
                "and the assisted drafting service did not return a verified role-specific draft.",
                "Add or strengthen a genuine example that demonstrates the advertised role's "
                "essential skills, then try again. You can still review the employer's advert.",
            ],
        }
    if not paragraphs:
        paragraphs = deterministic_draft(
            requirements,
            cards_by_id,
            role_title,
            word_limit=body_budget,
            plan=plan,
        )
        paragraphs = [
            paragraph for paragraph in _normalise_paragraphs(paragraphs, cards_by_id)
            if not _framing_only(paragraph["text"])
        ]
        provider = "deterministic-grounded-v2"

    requirement_coverage = coverage(requirements, paragraphs, exact_prose=fallback_used)
    draft = _compose_draft(paragraphs)
    if draft and fallback_used and request.application_type == "cover_letter":
        draft = _frame_cover_letter(draft, cover_letter_intro, cover_letter_closing, request.word_limit)
        provider = "deterministic-grounded-cover-letter-v1"
    elif draft and request.application_type == "cover_letter":
        draft = _frame_cover_letter(draft, cover_letter_intro, cover_letter_closing, request.word_limit)
    total_words = len(draft.split()) if draft else 0

    warnings: list[str] = []
    if fallback_used and paragraphs:
        if fallback_reason in {
            "semantic_no_substantive_body", "semantic_insufficient_strong_coverage", "semantic_delivery_actor_upgrade",
        }:
            warnings.append("AI drafting did not produce a sufficiently complete evidence-backed body. The excerpt below uses available recorded evidence instead; this is a drafting limitation, not necessarily an evidence shortage.")
        warnings.append(
            "This fallback assembles recorded Evidence Bank facts rather than writing a role-tailored statement. "
            "It is a working excerpt, not a submission-ready application: review relevance to the advertised role, "
            "mandatory qualifications and employer instructions before using it."
        )
    evidence_gaps = [
        item for item in requirement_coverage
        if item["category"] == "essential" and item["status"] in {"evidence-gap", "partially-covered", "not-used"}
    ]
    for item in evidence_gaps[:4]:
        if item["status"] == "evidence-gap":
            warnings.append(f"Essential requirement not drafted because supporting evidence is insufficient: {item['requirement']}")
        elif item["status"] == "not-used":
            warnings.append(f"Supported essential requirement not included in this draft; review linked evidence: {item['requirement']}")
        else:
            warnings.append(f"Partial evidence is being used for this essential requirement and should be reviewed carefully: {item['requirement']}")
    if len(evidence_gaps) > 4:
        warnings.append(f"{len(evidence_gaps) - 4} additional essential requirements need review; see the full criteria coverage for details.")
    if total_words > request.word_limit:
        warnings.append(f"Draft is {total_words} words, above the requested {request.word_limit}-word limit. Edit before submitting.")
    elif paragraphs and not fallback_used and request.word_limit >= 300 and total_words < int(request.word_limit * 0.65):
        warnings.append(
            f"Draft uses only {total_words} of {request.word_limit} available words. "
            "Review omitted criteria and linked evidence before submitting. A shorter draft may reflect drafting or validation limits, not missing experience."
        )
    if not paragraphs:
        warnings.append("No Strong or Partial matched evidence is available to build a supported draft.")

    # Operational metadata only; never log draft text or applicant evidence.
    logger.warning("application_builder completed generated=%s provider=%s words=%d paragraphs=%d",
                   bool(paragraphs), provider, total_words, len(paragraphs))

    return {
        "ok": True,
        "can_generate": bool(paragraphs),
        "provider": provider,
        "fallback_reason": fallback_reason,
        "application_type": request.application_type,
        "word_limit": request.word_limit,
        "word_count": total_words,
        "draft": draft,
        "paragraphs": paragraphs,
        "coverage": requirement_coverage,
        "warnings": warnings,
    }
