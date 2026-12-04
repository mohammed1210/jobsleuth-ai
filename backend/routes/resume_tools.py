"""Resume improvement and cover-letter routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from lib.billing_entitlements import PaidFeature, require_paid_feature, reserve_paid_usage
from lib.settings import settings

router = APIRouter(tags=["resume_tools"])


def _resume_fallback() -> dict[str, Any]:
    return {
        "ok": True,
        "provider": "fallback",
        "suggestions": [
            "Lead with role-relevant achievements and measurable outcomes.",
            "Mirror the strongest job keywords where they match real experience.",
            "Move recent technical skills and tools into the first third of the resume.",
        ],
    }


def _cover_letter_fallback(request: "CoverLetterRequest") -> dict[str, Any]:
    job_title = request.job.get("title", "the role")
    company = request.job.get("company", "your team")
    return {
        "ok": True,
        "provider": "fallback",
        "letter": (
            f"Dear Hiring Manager,\n\nI am excited to apply for {job_title} at {company}. "
            f"My background aligns with the role through {request.resume_summary}.\n\n"
            "I would welcome the chance to discuss how I can contribute to your team.\n\nSincerely,"
        ),
    }


class ResumeImproveRequest(BaseModel):
    resume_text: str
    job: dict[str, Any] | None = None


class CoverLetterRequest(BaseModel):
    resume_summary: str
    job: dict[str, Any]


async def _provider_action(
    prompt: str, authorization: str | None, feature: PaidFeature, limit: int,
    *, max_tokens: int, temperature: float,
) -> str | None:
    if not settings.BILLING_PAID_ACTIONS_ENABLED or not settings.OPENAI_API_KEY or limit == 0:
        return None
    owner = await require_paid_feature(authorization, feature)
    if len(prompt) > 20_000:
        raise HTTPException(status_code=422, detail="Provider request is too long")
    try:
        from openai import OpenAI

        client = OpenAI(api_key=settings.OPENAI_API_KEY, max_retries=0, timeout=20.0)
    except Exception:
        return None

    await reserve_paid_usage(owner, feature, limit)
    # A dispatched call may incur cost even if the response fails or is lost.
    # Keep its debit so ambiguous failures cannot bypass the daily ceiling.
    try:
        response = await run_in_threadpool(
            client.chat.completions.create,
            model="gpt-4o-mini", messages=[{"role": "user", "content": prompt}],
            max_tokens=max_tokens, temperature=temperature,
        )
        return response.choices[0].message.content or None
    except Exception:
        return None


@router.post("/resume/improve")
async def improve_resume(
    request: ResumeImproveRequest, authorization: str | None = Header(None),
) -> dict[str, Any]:
    result = await _provider_action(
        f"Improve this resume for the job. Resume: {request.resume_text}\nJob: {request.job}",
        authorization, "paid_application_support", settings.BILLING_RESUME_DAILY_LIMIT,
        max_tokens=400, temperature=0.4,
    )
    return {"ok": True, "provider": "openai", "suggestions": result} if result else _resume_fallback()


@router.post("/cover-letter")
async def cover_letter(
    request: CoverLetterRequest, authorization: str | None = Header(None),
) -> dict[str, Any]:
    result = await _provider_action(
        f"Write a concise cover letter. Candidate: {request.resume_summary}\nJob: {request.job}",
        authorization, "advanced_application_support", settings.BILLING_COVER_LETTER_DAILY_LIMIT,
        max_tokens=450, temperature=0.5,
    )
    return {"ok": True, "provider": "openai", "letter": result} if result else _cover_letter_fallback(request)
