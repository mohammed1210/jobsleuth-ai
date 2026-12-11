"""Private Evidence Bank routes for reusable candidate examples."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import logging
import re
import unicodedata
from pathlib import Path
from typing import Any

from fastapi import APIRouter, File, Header, HTTPException, UploadFile
from pydantic import BaseModel, Field

from lib.settings import settings
from lib.supabase import get_supabase_client
from routes.candidate_profile import ALLOWED_SUFFIXES, MAX_CV_BYTES, _extract_text
from routes.saved_jobs import verify_supabase_user

router = APIRouter(prefix="/evidence", tags=["evidence_bank"])
logger = logging.getLogger(__name__)


class EvidenceBase(BaseModel):
    title: str = Field(min_length=1, max_length=140)
    situation: str = ""
    task: str = ""
    actions: list[str] = Field(default_factory=list)
    outcome: str = ""
    reflection: str = ""
    tags: list[str] = Field(default_factory=list)
    behaviours: list[str] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    authority_context: str | None = None
    source: str = "manual"
    confidence: int = Field(default=70, ge=0, le=100)


class EvidenceCreate(EvidenceBase):
    pass


class EvidenceUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=140)
    situation: str | None = None
    task: str | None = None
    actions: list[str] | None = None
    outcome: str | None = None
    reflection: str | None = None
    tags: list[str] | None = None
    behaviours: list[str] | None = None
    skills: list[str] | None = None
    authority_context: str | None = None
    source: str | None = None
    confidence: int | None = Field(default=None, ge=0, le=100)


class EvidenceResponse(EvidenceBase):
    id: str
    user_id: str
    created_at: datetime | str | None = None
    updated_at: datetime | str | None = None


class EvidenceImportDraft(BaseModel):
    title: str = Field(min_length=1, max_length=140)
    situation: str = ""
    task: str = ""
    actions: list[str] = Field(default_factory=list)
    outcome: str = ""
    reflection: str = ""
    tags: list[str] = Field(default_factory=list)
    behaviours: list[str] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    authority_context: str | None = None
    confidence: int = Field(default=55, ge=0, le=100)
    source_excerpt: str = ""


class EvidenceImportResponse(BaseModel):
    source_filename: str
    extraction_provider: str
    drafts: list[EvidenceImportDraft] = Field(default_factory=list)


_VACANCY_MARKERS = (
    "role summary",
    "job summary",
    "essential criteria",
    "essential requirements",
    "desirable criteria",
    "trainable requirements",
    "practical requirements",
    "eligibility",
    "successful candidate",
    "successful applicant",
    "applicants must",
    "we are looking for",
    "application closing date",
    "salary minimum",
    "salary maximum",
)


def _combined_evidence_text(payload: dict[str, Any]) -> str:
    values: list[str] = []
    for key in ("title", "situation", "task", "outcome", "reflection", "authority_context"):
        value = payload.get(key)
        if value:
            values.append(str(value))
    values.extend(str(item) for item in (payload.get("actions") or []) if item)
    return "\n".join(values).lower()


def _looks_like_vacancy_text(payload: dict[str, Any]) -> bool:
    """Detect obvious job adverts accidentally pasted into the Evidence Bank.

    This is intentionally conservative: one phrase such as "successful candidate"
    is not enough. Multiple advert-section/candidate markers must be present before
    the save is rejected.
    """

    text = _combined_evidence_text(payload)
    matches = {marker for marker in _VACANCY_MARKERS if marker in text}
    section_markers = {
        "role summary",
        "job summary",
        "essential criteria",
        "essential requirements",
        "desirable criteria",
        "trainable requirements",
        "practical requirements",
        "eligibility",
    }
    candidate_markers = {
        "successful candidate",
        "successful applicant",
        "applicants must",
        "we are looking for",
    }
    return len(matches) >= 3 or (
        len(matches & section_markers) >= 2 and bool(matches & candidate_markers)
    )


def _reject_vacancy_contamination(payload: dict[str, Any]) -> None:
    if _looks_like_vacancy_text(payload):
        raise HTTPException(
            status_code=422,
            detail=(
                "This looks like a vacancy advert, not personal evidence. Paste job adverts into "
                "JobSleuth Apply and keep the Evidence Bank for examples from your own experience."
            ),
        )


_GROUNDING_TRANSLATION = str.maketrans({
    "\u2018": "'",
    "\u2019": "'",
    "\u201b": "'",
    "\u2032": "'",
    "\u201c": '"',
    "\u201d": '"',
    "\u201f": '"',
    "\u2033": '"',
    "\u2010": "-",
    "\u2011": "-",
    "\u2012": "-",
    "\u2013": "-",
    "\u2014": "-",
    "\u2212": "-",
    "\u2026": "...",
})


def _canonical_grounding_text(value: str) -> str:
    """Normalise presentation-only DOCX/model differences for source grounding."""

    text = unicodedata.normalize("NFKC", value).translate(_GROUNDING_TRANSLATION)
    text = text.replace("\u00a0", " ").replace("\u200b", "")
    return re.sub(r"\s+", " ", text).strip().casefold()


def _dedupe_text(values: list[str], *, limit: int = 12) -> list[str]:
    output: list[str] = []
    seen: set[str] = set()
    for value in values:
        cleaned = re.sub(r"\s+", " ", str(value)).strip(" \t\n•·,-")
        key = cleaned.casefold()
        if cleaned and key not in seen:
            seen.add(key)
            output.append(cleaned[:500])
        if len(output) >= limit:
            break
    return output


# Recover only explicit personal actions in the verified incident. Other wording
# still uses the provider's grounded field citations and remains visible for review.
_PERSONAL_ACTION = re.compile(
    r"^I (?:held|worked|assessed|contributed|reviewed|compared|checked|arranged|"
    r"escalated|explained|documented|recorded|revised|gave|agreed|changed|"
    r"coordinated|contacted|prepared|completed|reconciled|identified|reported)\b", re.I,
)
_UNKNOWN_RESULT = re.compile(
    r"^(?:I (?:have|had) no (?:evidence|information) (?:about|on|of|whether)\b|"
    r"(?:the )?(?:outcome|result) (?:was|is|remains) (?:unknown|unconfirmed|unrecorded)\b)",
    re.I,
)


def _known_outcome(text: str) -> str:
    return " ".join(sentence for sentence in re.split(r"(?<=[.!?])\s+", text)
                    if not _UNKNOWN_RESULT.match(sentence))


def _normalise_import_draft(raw: dict[str, Any], index: int, source_text: str) -> EvidenceImportDraft | None:
    quote = _canonical_grounding_text(str(raw.get("source_excerpt") or ""))
    if not quote:
        return None

    # Keep the actual source wording. Map a unique verbatim quote to whole
    # source sentences so an extracted fragment cannot shed agency or negation.
    sentences = re.split(r"(?<=[.!?])\s+|\n[ \t]*\n", source_text.strip())
    indexed_sentences: list[tuple[int, int, str]] = []
    canonical_sentences: list[str] = []
    cursor = 0
    for sentence in sentences:
        sentence = re.sub(r"\s+", " ", sentence).strip()
        canonical = _canonical_grounding_text(sentence)
        if not canonical:
            continue
        canonical_sentences.append(canonical)
        end = cursor + len(canonical)
        indexed_sentences.append((cursor, end, sentence))
        cursor = end + 1
    source = " ".join(canonical_sentences)
    quote_pattern = rf"(?<!\w){re.escape(quote)}(?!\w)"
    quotes = list(re.finditer(quote_pattern, source))
    if len(quotes) != 1:
        return None
    quote_match = quotes[0]
    scope = [
        (start, end, sentence) for start, end, sentence in indexed_sentences
        if start < quote_match.end() and end > quote_match.start()
    ]
    excerpt = " ".join(sentence for _, _, sentence in scope)
    if len(excerpt) > 6000:
        # An unpunctuated document can otherwise be mistaken for one incident.
        return None
    scope_start = scope[0][0]
    canonical_scope = source[scope_start:scope[-1][1]]

    def passage(value: Any) -> str:
        if not isinstance(value, str):
            return ""
        fragment = _canonical_grounding_text(value)
        if not fragment:
            return ""
        matches = list(re.finditer(rf"(?<!\w){re.escape(fragment)}(?!\w)", canonical_scope))
        if len(matches) != 1:
            return ""
        match = matches[0]
        return " ".join(
            sentence for start, end, sentence in scope
            if start < scope_start + match.end() and end > scope_start + match.start()
        )

    raw_actions = raw.get("actions")
    # Older/unstructured completions sometimes supply one action as a scalar.
    if isinstance(raw_actions, str):
        raw_actions = [raw_actions]
    actions = list(dict.fromkeys(filter(None, map(passage, raw_actions)))) if isinstance(raw_actions, list) else []
    situation = passage(raw.get("situation"))
    task = passage(raw.get("task"))
    outcome = passage(raw.get("outcome"))
    reflection = passage(raw.get("reflection"))
    authority_context = passage(raw.get("authority_context")) or None
    outcome = _known_outcome(outcome)

    # Infer no actor inside dialogue. A quote can start before the selected
    # excerpt, so inspect the source paragraph containing each sentence.
    paragraphs = [_canonical_grounding_text(block) for block in re.split(r"\n+", source_text)]
    plain_paragraphs = [
        block for block in paragraphs
        if not re.search(r'"|(?<!\w)\'|\'(?!\w)|:', block)
    ]
    for start, _, sentence in scope:
        # Double-quoted testimony can span paragraphs in an imported document.
        if source[:start].count('"') % 2:
            continue
        if not _PERSONAL_ACTION.match(sentence) or sentence in (situation, task, outcome, reflection, authority_context):
            continue
        canonical = _canonical_grounding_text(sentence)
        if (sum(block.count(canonical) for block in paragraphs) == 1
                and any(canonical in block for block in plain_paragraphs)
                and not any(sentence in action for action in actions)):
            actions.append(sentence)

    actions.sort(key=lambda action: canonical_scope.index(_canonical_grounding_text(action)))
    if not any((situation, task, actions, outcome, reflection, authority_context)):
        return None

    title = re.sub(r"\s+", " ", str(raw.get("title") or "")).strip()[:140]
    if not title:
        title = f"Imported application example {index + 1}"

    def explicit_labels(key: str) -> list[str]:
        values = raw.get(key)
        if not isinstance(values, list):
            return []
        return _dedupe_text([value for value in values if isinstance(value, str) and passage(value)])

    return EvidenceImportDraft(
        title=title,
        situation=situation,
        task=task,
        actions=actions,
        outcome=outcome,
        reflection=reflection,
        tags=explicit_labels("tags"),
        behaviours=explicit_labels("behaviours"),
        skills=explicit_labels("skills"),
        authority_context=authority_context,
        confidence=55,
        source_excerpt=excerpt,
    )


def _openai_evidence_import(text: str, filename: str) -> list[EvidenceImportDraft] | None:
    if settings.ISOLATED_STAGING or not settings.OPENAI_API_KEY:
        return None
    source = text[:45000]
    try:
        from openai import OpenAI

        client = OpenAI(api_key=settings.OPENAI_API_KEY)
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            response_format={"type": "json_object"},
            temperature=0,
            max_tokens=5000,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Extract reusable candidate evidence examples from a previously written job application or personal statement. "
                        "Use only facts explicitly stated in the supplied source. Do not invent outcomes, numbers, authority, seniority, "
                        "stakeholders, skills or reflections. Preserve first-person ownership accurately and do not upgrade language such "
                        "as 'supported', 'contributed', or 'recommended' into 'led', 'managed', 'approved', or 'decided'. "
                        "Identify distinct real examples rather than generic claims. Preserve the full situation, responsibilities, "
                        "each distinct action including how it was done, outcomes and learning as verbatim source sentences. Do not "
                        "reduce a series of actions to its first step or shortest summary. Copy each sentence once per field. "
                        "For each example return: title, situation, task, "
                        "actions (array), outcome, reflection, tags (array), behaviours (array), skills (array), authority_context, "
                        "and source_excerpt. Use only explicitly named skill, behaviour and tag labels. Leave unknown or unobserved outcomes empty. For actions return an array of verbatim quotations. If a sentence is long, copy a short unique contiguous phrase from it; the importer restores the entire cited sentence. Include every sentence describing an applicant action. Leave any missing field empty. "
                        "source_excerpt must be one contiguous verbatim passage spanning the whole incident, including its full context, "
                        "all cited actions and outcomes. Keep separate incidents in separate drafts. Return JSON with key drafts containing "
                        "at most 12 examples."
                    ),
                },
                {
                    "role": "user",
                    "content": f"Source filename: {filename}\n\n{source}",
                },
            ],
        )
        parsed = json.loads(response.choices[0].message.content or "{}")
        drafts_raw = parsed.get("drafts") if isinstance(parsed, dict) else None
        if not isinstance(drafts_raw, list):
            return []
        drafts: list[EvidenceImportDraft] = []
        seen: set[str] = set()
        rejected = 0
        for index, raw in enumerate(drafts_raw[:12]):
            if not isinstance(raw, dict):
                continue
            draft = _normalise_import_draft(raw, index, source)
            if draft is None:
                rejected += 1
                continue
            key = "|".join(
                [
                    draft.title.casefold(),
                    draft.situation.casefold()[:160],
                    " ".join(draft.actions).casefold()[:240],
                ]
            )
            if key in seen:
                continue
            seen.add(key)
            drafts.append(draft)
        logger.info(
            "evidence_import_validation raw_drafts=%d accepted=%d rejected=%d",
            len(drafts_raw[:12]),
            len(drafts),
            rejected,
        )
        return drafts
    except Exception:
        logger.exception("evidence_import_openai_failed")
        return None


def _fallback_star_import(text: str) -> list[EvidenceImportDraft]:
    """Conservative fallback for documents that already use explicit STAR headings."""

    situation_starts = list(re.finditer(r"(?im)^\s*situation\s*:", text))
    if situation_starts:
        chunks = [
            text[match.start() : (situation_starts[index + 1].start() if index + 1 < len(situation_starts) else len(text))]
            for index, match in enumerate(situation_starts)
        ]
    else:
        chunks = [text]

    drafts: list[EvidenceImportDraft] = []
    headings = re.compile(
        r"(?im)^[ \t]*(situation|task|responsibility|actions?|result|outcome|reflection|learning|"
        r"authority(?: context)?|skills|behaviours|tags)[ \t]*:"
    )
    for chunk in chunks:
        matches = list(headings.finditer(chunk))
        fields: dict[str, list[str]] = {}
        for index, match in enumerate(matches):
            end = matches[index + 1].start() if index + 1 < len(matches) else len(chunk)
            value = re.sub(r"\s+", " ", chunk[match.end():end]).strip()
            if value:
                fields.setdefault(match[1].casefold(), []).append(value)

        def field(*labels: str) -> str:
            return " ".join(value for label in labels for value in fields.get(label, []))

        situation = field("situation")
        task = field("task", "responsibility")
        actions = fields.get("action", []) + fields.get("actions", [])
        outcome = _known_outcome(field("result", "outcome"))
        reflection = field("reflection", "learning")
        if not situation or not actions:
            continue
        drafts.append(
            EvidenceImportDraft(
                title=f"Imported application example {len(drafts) + 1}",
                situation=situation,
                task=task,
                actions=actions,
                outcome=outcome,
                reflection=reflection,
                authority_context=field("authority context", "authority") or None,
                skills=_dedupe_text(field("skills").split(",")),
                behaviours=_dedupe_text(field("behaviours").split(",")),
                tags=_dedupe_text(field("tags").split(",")),
                confidence=50,
                source_excerpt=re.sub(r"\s+", " ", chunk).strip()[:2200],
            )
        )
        if len(drafts) >= 12:
            break
    return drafts


def _db() -> Any:
    return get_supabase_client()


def _require_persistence(result: Any, *, action: str) -> list[dict[str, Any]]:
    rows = getattr(result, "data", None) or []
    if not rows:
        raise HTTPException(
            status_code=503,
            detail=f"Evidence Bank persistence unavailable during {action}. Try again later.",
        )
    return rows


@router.get("", response_model=list[EvidenceResponse])
async def list_evidence(authorization: str | None = Header(None)) -> list[EvidenceResponse]:
    user = await verify_supabase_user(authorization)
    result = _db().table("evidence_cards").select("*").eq("user_id", user["id"]).execute()
    rows = getattr(result, "data", None) or []
    rows = [row for row in rows if row.get("source") != "cv_profile"]
    rows = sorted(rows, key=lambda row: str(row.get("updated_at") or ""), reverse=True)
    return [EvidenceResponse(**row) for row in rows]


@router.post("", response_model=EvidenceResponse, status_code=201)
async def create_evidence(
    request: EvidenceCreate,
    authorization: str | None = Header(None),
) -> EvidenceResponse:
    user = await verify_supabase_user(authorization)
    payload = request.model_dump()
    _reject_vacancy_contamination(payload)
    payload["user_id"] = user["id"]
    result = _db().table("evidence_cards").insert(payload).execute()
    row = _require_persistence(result, action="create")[0]
    return EvidenceResponse(**row)


@router.post("/import", response_model=EvidenceImportResponse)
async def import_evidence_document(
    file: UploadFile = File(...),
    authorization: str | None = Header(None),
) -> EvidenceImportResponse:
    await verify_supabase_user(authorization)
    filename = Path(file.filename or "application").name
    suffix = Path(filename).suffix.lower()
    if suffix not in ALLOWED_SUFFIXES:
        raise HTTPException(status_code=415, detail="Upload a PDF, DOCX or TXT application or personal statement.")

    data = await file.read(MAX_CV_BYTES + 1)
    if len(data) > MAX_CV_BYTES:
        raise HTTPException(status_code=413, detail="Application files must be 5 MB or smaller.")

    try:
        text = _extract_text(filename, data)
    except HTTPException as exc:
        if exc.status_code in {415, 413}:
            raise
        raise HTTPException(
            status_code=422,
            detail="Could not read enough text from this application. Try a standard PDF, DOCX or TXT file.",
        ) from exc

    drafts = _openai_evidence_import(text, filename)
    provider = "openai"
    if not drafts:
        drafts = _fallback_star_import(text)
        provider = "star-fallback"

    if not drafts:
        raise HTTPException(
            status_code=422,
            detail=(
                "JobSleuth could read this file but could not reliably identify a reusable evidence example. "
                "Try another personal statement or an application containing a specific example."
            ),
        )

    return EvidenceImportResponse(
        source_filename=filename,
        extraction_provider=provider,
        drafts=drafts,
    )


@router.patch("/{evidence_id}", response_model=EvidenceResponse)
async def update_evidence(
    evidence_id: str,
    request: EvidenceUpdate,
    authorization: str | None = Header(None),
) -> EvidenceResponse:
    user = await verify_supabase_user(authorization)
    payload = request.model_dump(exclude_unset=True)
    if not payload:
        raise HTTPException(status_code=400, detail="No evidence fields supplied")

    current_result = (
        _db()
        .table("evidence_cards")
        .select("*")
        .eq("id", evidence_id)
        .eq("user_id", user["id"])
        .execute()
    )
    current_rows = getattr(current_result, "data", None) or []
    if not current_rows:
        raise HTTPException(status_code=404, detail="Evidence card not found")
    combined = {**current_rows[0], **payload}
    _reject_vacancy_contamination(combined)

    payload["updated_at"] = datetime.now(timezone.utc).isoformat()
    result = (
        _db()
        .table("evidence_cards")
        .update(payload)
        .eq("id", evidence_id)
        .eq("user_id", user["id"])
        .execute()
    )
    rows = getattr(result, "data", None) or []
    if not rows:
        raise HTTPException(status_code=404, detail="Evidence card not found")
    return EvidenceResponse(**rows[0])


@router.delete("/{evidence_id}")
async def delete_evidence(
    evidence_id: str,
    authorization: str | None = Header(None),
) -> dict[str, bool]:
    user = await verify_supabase_user(authorization)
    result = (
        _db()
        .table("evidence_cards")
        .delete()
        .eq("id", evidence_id)
        .eq("user_id", user["id"])
        .execute()
    )
    rows = getattr(result, "data", None) or []
    if not rows:
        raise HTTPException(status_code=404, detail="Evidence card not found")
    return {"ok": True}
