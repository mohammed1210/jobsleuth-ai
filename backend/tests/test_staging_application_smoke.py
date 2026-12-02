import importlib
import json

import pytest
from fastapi.testclient import TestClient

from backend.scripts.smoke_staging_application import targets
from lib.settings import settings


def test_staging_targets_require_dedicated_hostnames(monkeypatch):
    monkeypatch.setenv("STAGING_BACKEND_URL", "https://jobsleuth-staging-test.up.railway.app")
    monkeypatch.setenv("STAGING_VERCEL_URL", "https://jobsleuth-staging-abc-example.vercel.app")
    monkeypatch.setenv("STAGING_SUPABASE_REF", "abcdefghijklmnopqrst")
    assert targets()[-1] == "https://abcdefghijklmnopqrst.supabase.co"
    monkeypatch.setenv("STAGING_VERCEL_URL", "https://jobsleuth-ai.vercel.app")
    with pytest.raises(RuntimeError, match="dedicated"):
        targets()


def test_staging_cors_allows_only_the_configured_preview(monkeypatch):
    from backend import main

    origin = "https://jobsleuth-staging-test.vercel.app"
    try:
        with monkeypatch.context() as environment:
            environment.setattr(settings, "ISOLATED_STAGING", True)
            environment.setattr(settings, "FRONTEND_URL", origin)
            environment.setattr(settings, "ALLOWED_ORIGINS", origin)
            app = importlib.reload(main).app
            client = TestClient(app)
            assert client.get("/config").json()["isolated_staging"] is True
            for address, status in ((origin, 200), ("https://unrelated.vercel.app", 400)):
                result = client.options("/vacancy-intelligence", headers={
                    "Origin": address, "Access-Control-Request-Method": "POST",
                    "Access-Control-Request-Headers": "authorization,content-type",
                })
                assert result.status_code == status
                assert result.headers.get("access-control-allow-origin") == (origin if status == 200 else None)
    finally:
        importlib.reload(main)


def test_hosted_smoke_contract_uses_expected_accounts_and_runs_provider_free(monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import Mock

    import httpx

    from backend import main
    from backend.scripts.smoke_staging_application import OWNER_TITLES, smoke
    from routes import application_builder, evidence_bank, vacancy_analysis, vacancy_intelligence

    backend = "https://jobsleuth-staging-test.up.railway.app"
    frontend = "https://jobsleuth-staging-preview.vercel.app"
    supabase = "https://abcdefghijklmnopqrst.supabase.co"
    cards = [
        {"id": "card-a", "user_id": "owner-a", "title": OWNER_TITLES["A"],
         "situation": "The depot was checking the handover log.",
         "actions": ["I reviewed dispatch records and identified a missing transfer."],
         "outcome": "The dispatch team reconciled the transfer before handover."},
        {"id": "card-b", "user_id": "owner-b", "title": OWNER_TITLES["B"]},
    ]
    for owner in ("A", "B"):
        monkeypatch.setenv(f"STAGING_SMOKE_{owner}_EMAIL", f"{owner.lower()}@example.test")
        monkeypatch.setenv(f"STAGING_SMOKE_{owner}_PASSWORD", "synthetic-smoke-password")
    monkeypatch.setenv("STAGING_SUPABASE_PUBLISHABLE_KEY", "synthetic-publishable")
    monkeypatch.setenv("STAGING_VERCEL_BYPASS", "synthetic-preview-bypass")

    def table(_name):
        filters = {}
        query = Mock()

        def filter_row(field, value):
            filters[field] = value
            return query

        query.select.return_value = query
        query.eq.side_effect = filter_row
        query.execute.side_effect = lambda: SimpleNamespace(data=[
            row for row in cards if all(row.get(field) == value for field, value in filters.items())
        ])
        return query

    monkeypatch.setattr(evidence_bank, "_db", lambda: SimpleNamespace(table=table))

    async def verify(authorization):
        from fastapi import HTTPException

        if authorization not in ("Bearer owner-a", "Bearer owner-b"):
            raise HTTPException(status_code=401)
        return {"id": authorization.removeprefix("Bearer ")}

    for module in (application_builder, evidence_bank, vacancy_analysis, vacancy_intelligence):
        monkeypatch.setattr(module, "verify_supabase_user", verify)

    try:
        with monkeypatch.context() as environment:
            environment.setattr(settings, "ISOLATED_STAGING", True)
            environment.setattr(settings, "FRONTEND_URL", frontend)
            environment.setattr(settings, "ALLOWED_ORIGINS", frontend)
            environment.setattr(settings, "OPENAI_API_KEY", None)
            environment.setattr(settings, "STRIPE_SECRET_KEY", "")
            with TestClient(importlib.reload(main).app) as app:
                def transport(request):
                    if request.url.host == httpx.URL(supabase).host:
                        assert "x-vercel-protection-bypass" not in request.headers
                        email = json.loads(request.content)["email"]
                        owner = f"owner-{email[0]}"
                        return httpx.Response(200, json={"access_token": owner, "user": {"id": owner}})
                    if request.url.host == httpx.URL(frontend).host:
                        assert "authorization" not in request.headers
                        bypass = request.headers.get("x-vercel-protection-bypass")
                        return httpx.Response(200 if bypass == "synthetic-preview-bypass" else 401)
                    assert request.url.host == httpx.URL(backend).host
                    assert "x-vercel-protection-bypass" not in request.headers
                    response = app.request(
                        request.method, request.url.raw_path.decode(), headers=dict(request.headers), content=request.content,
                    )
                    return httpx.Response(response.status_code, headers=response.headers.items(), content=response.content)

                with httpx.Client(transport=httpx.MockTransport(transport)) as client:
                    smoke(client, backend, frontend, supabase)
    finally:
        importlib.reload(main)


@pytest.mark.asyncio
async def test_isolated_staging_never_sends_optional_routes_to_openai(monkeypatch):
    from unittest.mock import Mock

    from routes import ai_scoring, candidate_profile, evidence_bank, resume_tools

    openai_client = Mock(side_effect=AssertionError("Optional staging route must not create a provider client"))
    monkeypatch.setattr("openai.OpenAI", openai_client)
    monkeypatch.setattr(settings, "ISOLATED_STAGING", True)
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "synthetic-test-key")
    assert candidate_profile._openai_profile("Synthetic CV") is None
    assert evidence_bank._openai_evidence_import("Synthetic evidence", "fixture.txt") is None
    assert (await ai_scoring.ai_score(ai_scoring.AIScoreRequest(job={})))["provider"] == "fallback"
    assert (await resume_tools.improve_resume(resume_tools.ResumeImproveRequest(resume_text="Fixture")))["provider"] == "fallback"
    assert (await resume_tools.cover_letter(resume_tools.CoverLetterRequest(resume_summary="Fixture", job={})))["provider"] == "fallback"
    openai_client.assert_not_called()
