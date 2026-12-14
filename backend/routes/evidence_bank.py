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


# Check the source wording itself, regardless of which field the provider chose.
# These cues exclude uncertain narration without enumerating action verbs.
_SOURCE_SENTENCE_BREAK = re.compile(r"(?<=[.!?])\s+|(?<=[.!?][\"'])\s+|\n[ \t]*\n")
_QUOTE = re.compile(r"""["]|(?<!\w)'(?=\w)|(?<=\w|[.!?])'(?!\w)""")
_ILLUSTRATIVE_CONTEXT = re.compile(
    r"(?:^|[.!?]\s+|\n)\s*(?:(?:this|the following) (?:is|was) (?:an? )?)?"
    r"(?:(?:model|sample|example|fictional|illustrative|hypothetical) "
    r"(?:answer|scenario|example|statement|response|case)|(?:for illustration|imagine|suppose)\b)"
    r"|\b(?:hypothetical|fictional|imaginary|illustrative) (?:exercise|scenario|example|case|answer)\b"
    r"|\b(?:what|how) (?:i|we) would (?:do|act|respond|handle)\b",
    re.I,
)
_UNQUOTED_REPORT = re.compile(r"\b(?:said|wrote|recalled|reported|stated|noted)[ \t]*:\s+(?![\s\"'])", re.I)
_THIRD_PARTY_HEADING = re.compile(
    r"^\s*(?:(?:the following is|here is) )?(?:"
    r"(?:example|account|statement|response|scenario) (?:supplied|provided|written|"
    r"prepared|authored|submitted|given) by (?!me\b)[^.!?]+"
    r"|(?:(?:our|the|a|my) [\w -]+['’]s|his|her|their) (?:own )?"
    r"(?:personal |application |supporting )?(?:statement|account|response|example)"
    r"(?: of (?:what|how) [^.!?]+)?)\s*[:.]?\s*$",
    re.I,
)
_CONDITIONAL_EXAMPLE = re.compile(
    r"(?:^|[.!?]\s+|\n)\s*(?:if|assuming|supposing)\b[^.!?]*"
    r"\b(?:i|we) (?:would|might|could)\b[^.!?]*"
    r"\b(?:as follows|like this|as an example|approach (?:it|this)|"
    r"were appointed|were hired)\b"
    r"|\bif (?:i|we) (?:were|was) (?:appointed|hired|selected|successful)\b",
    re.I,
)
_NONFACTUAL = re.compile(
    r"^(?:(?:if|unless|assuming|supposing|provided that|in a hypothetical)\b|"
    r"i'd\b|"
    r"(?:i|we|they|he|she|the (?:team|manager)) (?:would|might|will|should)\b)"
    r"|\b(?:if (?:i|we|they|he|she) (?:had|were)\b|"
    r"(?:would|might|could) have\b|if (?:needed|required|asked|approved|authorised)\b)",
    re.I,
)
_IF_QUESTION = re.compile(r"\b(?:checked|asked|verified|confirmed|tested) if\b", re.I)
_NONACTION = re.compile(
    r"^(?:am|is|was|were|be|being|can|could|may|must|will|would|might|should|shall|"
    r"never|did not|do not|don't|didn't|had not|haven't|hadn't|"
    r"have (?:no|not|to)|had (?:no|to)|hope|intend|plan to|aim to|want|"
    r"thought|believed|felt|knew|learned|learnt|found out|understood|noticed|"
    r"wasn't|weren't|am not)\b",
    re.I,
)
_UNKNOWN_RESULT = re.compile(
    r"^(?:n/?a|none|unknown|unconfirmed|not (?:known|recorded|observed|confirmed|available)"
    r"|(?:the )?(?:outcome|results?|impact|follow[- ]?up) (?:"
    r"(?:is|was|were|remains?) (?:still |currently )?(?:unknown|pending|unconfirmed|unrecorded|"
    r"unobserved|unavailable|not (?:known|confirmed|recorded|observed|reported|measured|available))"
    r"|(?:has|had) not been (?:confirmed|recorded|observed|reported|measured))"
    r"|(?:i|we) (?:(?:have|had|received|saw) no (?:evidence|information|feedback|confirmation|results?|update)"
    r"|(?:never|did not|didn't|could not|couldn't|cannot|can't) "
    r"(?:find out|found out|know|hear|learn|see|observe|confirm|verify|record|measure|establish|receive))"
    r"|no (?:known |observed |recorded )?(?:outcome|results?|evidence|follow[- ]?up|feedback))\b",
    re.I,
)


def _known_outcome(text: str) -> str:
    return " ".join(sentence for sentence in _SOURCE_SENTENCE_BREAK.split(text)
                    if not _UNKNOWN_RESULT.match(_canonical_grounding_text(sentence)))


def _is_conditional(text: str) -> bool:
    return bool(_NONFACTUAL.search(text) or re.search(r"\bunless\b", text)
                or (" if " in text and not _IF_QUESTION.search(text)))


def _unverified_narrator(text: str) -> bool:
    return any(pattern.search(text) for pattern in
               (_ILLUSTRATIVE_CONTEXT, _CONDITIONAL_EXAMPLE, _UNQUOTED_REPORT))


def _applicant_action(sentence: str) -> bool:
    applicant = re.match(r"^i (.+)", sentence, re.I)
    if not applicant:
        return False
    predicate = applicant[1]
    return not (_NONACTION.match(predicate) or _UNKNOWN_RESULT.match(sentence)
                or re.search(r"\b(?:planned|intended|hoped|wanted|offered) to\b", predicate, re.I))


def _quote_state(text: str, active: str = "") -> str:
    for mark in _QUOTE.finditer(text):
        if not active:
            # An apostrophe after a word can be possessive punctuation.
            if mark[0] == "'" and mark.start() and text[mark.start() - 1].isalnum():
                continue
            active = mark[0]
        elif mark[0] == active:
            active = ""
    return active


def _normalise_import_draft(
    raw: dict[str, Any], index: int, source_text: str, *, labelled_actions: bool = False,
) -> EvidenceImportDraft | None:
    quote = _canonical_grounding_text(str(raw.get("source_excerpt") or ""))
    if not quote:
        return None

    # Keep the actual source wording. Map a unique verbatim quote to whole
    # source sentences so an extracted fragment cannot shed agency or negation.
    sentences = _SOURCE_SENTENCE_BREAK.split(source_text.strip())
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

    context = source[:scope[-1][1]]
    if _unverified_narrator(context):
        return None
    # The canonical scope uses spaces. Retain headings that start on their own
    # lines before the cited incident even when the preceding line lacks a stop.
    for prefix in re.split(r"\n", source_text):
        canonical_prefix = _canonical_grounding_text(prefix)
        if canonical_prefix and canonical_prefix in context and (
            _ILLUSTRATIVE_CONTEXT.match(prefix) or _THIRD_PARTY_HEADING.match(prefix)
        ):
            return None

    # Track dialogue from the start of the source, including quotes that
    # opened outside the provider-verified incident.
    quoted = ""
    factual_starts: set[int] = set()
    for start, _, sentence in indexed_sentences:
        canonical = _canonical_grounding_text(sentence)
        after = _quote_state(canonical, quoted)
        quoted_personal_claim = re.search(r"""["']\s*(?:i|we)\s""", canonical, re.I)
        if not quoted and not after and not quoted_personal_claim and not _is_conditional(canonical):
            factual_starts.add(start)
        quoted = after

    def passage_starts(value: Any) -> set[int]:
        if not isinstance(value, str):
            return set()
        fragment = _canonical_grounding_text(value)
        if not fragment:
            return set()
        matches = list(re.finditer(rf"(?<!\w){re.escape(fragment)}(?!\w)", canonical_scope))
        if len(matches) != 1:
            return set()
        match = matches[0]
        return {
            start for start, end, _ in scope
            if start in factual_starts and start < scope_start + match.end() and end > scope_start + match.start()
        }

    def passage(value: Any) -> str:
        starts = passage_starts(value)
        return " ".join(sentence for start, _, sentence in scope if start in starts)

    raw_actions = raw.get("actions")
    # Older/unstructured completions sometimes supply one action as a scalar.
    if isinstance(raw_actions, str):
        raw_actions = [raw_actions]
    cited_action_starts: set[int] = set()
    if isinstance(raw_actions, list):
        for value in raw_actions:
            cited_action_starts.update(passage_starts(value))

    situation = passage(raw.get("situation"))
    task = passage(raw.get("task"))
    outcome = _known_outcome(passage(raw.get("outcome")))
    reflection = passage(raw.get("reflection"))
    authority_context = passage(raw.get("authority_context")) or None
    other_fields = set().union(*(passage_starts(raw.get(field)) for field in
                                ("situation", "task", "outcome", "reflection", "authority_context")))
    actions = list(dict.fromkeys(
        sentence for start, _, sentence in scope
        if start in factual_starts and (start in cited_action_starts or start not in other_fields)
        and (_applicant_action(sentence) or
             (labelled_actions and start in cited_action_starts and
              re.match(r"^\w+ed\b|^(?:led|ran|wrote|built|set|held|gave|made)\b", sentence, re.I)))
    ))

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

    situation_starts = list(re.finditer(r"(?im)^[ \t]*situation[ \t]*:", text))
    if situation_starts:
        chunks = [
            (match.start(), text[match.start() : (
                situation_starts[index + 1].start() if index + 1 < len(situation_starts) else len(text)
            )])
            for index, match in enumerate(situation_starts)
        ]
    else:
        chunks = [(0, text)]

    drafts: list[EvidenceImportDraft] = []
    headings = re.compile(
        r"(?im)^[ \t]*(situation|task|responsibility|actions?|result|outcome|reflection|learning|"
        r"authority(?: context)?|skills|behaviours|tags)[ \t]*:"
    )
    for start, chunk in chunks:
        # A later sample heading belongs to the next section even if it is
        # between two Situation headings.
        next_context = next((match for match in re.finditer(r"(?m)^.+$", chunk)
                             if not headings.match(match[0]) and (
                                 _unverified_narrator(match[0]) or _THIRD_PARTY_HEADING.match(match[0])
                             )), None)
        if next_context:
            chunk = chunk[:next_context.start()]
        prefix = text[:start]
        if (_quote_state(_canonical_grounding_text(prefix)) or _unverified_narrator(prefix)
                or any(_THIRD_PARTY_HEADING.match(line) for line in prefix.splitlines())
                or _UNQUOTED_REPORT.search(_canonical_grounding_text(prefix + chunk))):
            continue
        matches = list(headings.finditer(chunk))
        fields: dict[str, list[str]] = {}
        source_fields: list[str] = []
        for index, match in enumerate(matches):
            end = matches[index + 1].start() if index + 1 < len(matches) else len(chunk)
            value = re.sub(r"\s+", " ", chunk[match.end():end]).strip()
            if value:
                fields.setdefault(match[1].casefold(), []).append(value)
                source_fields.append(value)

        def field(*labels: str) -> str:
            return " ".join(value for label in labels for value in fields.get(label, []))

        raw = {
            "situation": field("situation"),
            "task": field("task", "responsibility"),
            "actions": fields.get("action", []) + fields.get("actions", []),
            "outcome": field("result", "outcome"),
            "reflection": field("reflection", "learning"),
            "authority_context": field("authority context", "authority"),
        }
        if not raw["situation"] or not raw["actions"]:
            continue
        incident = "\n\n".join(source_fields)
        draft = _normalise_import_draft(
            {**raw, "source_excerpt": incident}, len(drafts), incident, labelled_actions=True,
        )
        if draft is None:
            continue
        draft.skills = _dedupe_text(field("skills").split(","))
        draft.behaviours = _dedupe_text(field("behaviours").split(","))
        draft.tags = _dedupe_text(field("tags").split(","))
        draft.confidence = 50
        draft.source_excerpt = re.sub(r"\s+", " ", chunk).strip()[:2200]
        drafts.append(draft)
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
