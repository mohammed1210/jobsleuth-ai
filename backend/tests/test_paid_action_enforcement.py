"""Exercise the mounted paid provider routes with synthetic auth, storage and AI."""
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from lib import billing_entitlements
from lib.settings import Settings, settings
from main import app

OWNER = "00000000-0000-4000-8000-000000000001"
OTHER = "00000000-0000-4000-8000-000000000002"
RESUME = "/resume/improve"
LETTER = "/cover-letter"
BODIES = {
    RESUME: {"resume_text": "Synthetic resume"},
    LETTER: {"resume_summary": "Synthetic summary", "job": {"title": "Test role"}},
}


@pytest.fixture
def paid_routes(monkeypatch):
    rows = {
        OWNER: [{"plan": "career_plus", "status": "active"}],
        OTHER: [{"plan": "pro", "status": "active"}],
    }
    queries = []
    calls = []
    usage = {}

    async def verify(authorization):
        identities = {"Bearer owner": OWNER, "Bearer other": OTHER}
        if authorization not in identities:
            raise HTTPException(status_code=401, detail="Invalid token")
        return {"id": identities[authorization]}

    class Query:
        def select(self, *_): return self

        def eq(self, column, user_id):
            assert column == "user_id"
            queries.append(user_id)
            self.user_id = user_id
            return self

        def order(self, *_, **__): return self

        def execute(self):
            return SimpleNamespace(data=rows[self.user_id])

    def reserve(name, params):
        assert name == "billing_reserve_paid_usage"
        key = params["p_user_id"], params["p_feature"]
        granted = usage.get(key, 0) < params["p_limit"]
        if granted:
            usage[key] = usage.get(key, 0) + 1
        return SimpleNamespace(execute=lambda: SimpleNamespace(data=granted))

    def openai_client(**options):
        assert options["max_retries"] == 0
        def create(**kwargs):
            calls.append(kwargs)
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="Synthetic output"))])
        return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))

    monkeypatch.setattr(billing_entitlements, "verify_supabase_user", verify)
    monkeypatch.setattr(billing_entitlements, "get_supabase_client", lambda: SimpleNamespace(table=lambda _: Query(), rpc=reserve))
    monkeypatch.setattr("openai.OpenAI", openai_client)
    monkeypatch.setattr(settings, "BILLING_PAID_ACTIONS_ENABLED", True)
    monkeypatch.setattr(settings, "BILLING_RESUME_DAILY_LIMIT", 10)
    monkeypatch.setattr(settings, "BILLING_COVER_LETTER_DAILY_LIMIT", 5)
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "synthetic")
    monkeypatch.setattr(settings, "SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setattr(settings, "SUPABASE_SERVICE_ROLE_KEY", "synthetic")
    return SimpleNamespace(rows=rows, queries=queries, calls=calls, usage=usage, client=TestClient(app))


def request(routes, path, bearer=None, **body):
    headers = {"Authorization": f"Bearer {bearer}"} if bearer is not None else {}
    return routes.client.post(path, headers=headers, json={**BODIES[path], **body})


@pytest.mark.parametrize("path", [RESUME, LETTER])
def test_provider_is_disabled_by_default(monkeypatch, paid_routes, path):
    assert Settings.model_fields["BILLING_PAID_ACTIONS_ENABLED"].default is False
    monkeypatch.setattr(settings, "BILLING_PAID_ACTIONS_ENABLED", False)
    assert request(paid_routes, path).json()["provider"] == "fallback"
    assert paid_routes.calls == paid_routes.queries == []


@pytest.mark.parametrize("path", [RESUME, LETTER])
def test_anonymous_or_invalid_token_cannot_call_provider(paid_routes, path):
    for bearer in (None, "forged"):
        assert request(paid_routes, path, bearer).status_code == 401
    assert not paid_routes.calls


def test_server_selects_feature_and_owner(paid_routes):
    assert request(paid_routes, RESUME, "owner").json()["provider"] == "openai"
    assert request(paid_routes, LETTER, "owner", user_id=OTHER, plan="pro").status_code == 403
    assert request(paid_routes, LETTER, "other").json()["provider"] == "openai"
    assert paid_routes.queries == [OWNER, OWNER, OTHER]
    assert len(paid_routes.calls) == 2


def test_free_account_cannot_influence_entitlement_with_body(paid_routes):
    paid_routes.rows[OWNER] = []
    assert request(paid_routes, RESUME, "owner", feature="paid_application_support", plan="pro").status_code == 403
    assert paid_routes.queries == [OWNER]
    assert not paid_routes.calls


def test_plan_downgrade_takes_effect_on_next_request(paid_routes):
    assert request(paid_routes, LETTER, "other").status_code == 200
    paid_routes.rows[OTHER][0]["status"] = "past_due"
    assert request(paid_routes, RESUME, "other").status_code == 403
    assert len(paid_routes.calls) == 1


@pytest.mark.parametrize("failure", ["storage", "duplicate"])
def test_no_provider_call_when_subscription_cannot_be_verified(monkeypatch, paid_routes, failure):
    if failure == "duplicate":
        paid_routes.rows[OTHER].append({"plan": "free", "status": "canceled"})
    else:
        def unavailable():
            raise RuntimeError("isolated database unavailable")
        monkeypatch.setattr(billing_entitlements, "get_supabase_client", unavailable)
    assert request(paid_routes, LETTER, "other").status_code == 503
    assert not paid_routes.calls


def test_zero_limit_returns_existing_fallback_without_account_or_provider(monkeypatch, paid_routes):
    monkeypatch.setattr(settings, "BILLING_RESUME_DAILY_LIMIT", 0)
    assert request(paid_routes, RESUME).json()["provider"] == "fallback"
    assert paid_routes.queries == paid_routes.calls == []
    assert not paid_routes.usage


def test_exhaustion_blocks_provider_and_is_scoped_to_account_and_action(monkeypatch, paid_routes):
    monkeypatch.setattr(settings, "BILLING_RESUME_DAILY_LIMIT", 1)
    assert request(paid_routes, RESUME, "other").json()["provider"] == "openai"
    assert request(paid_routes, RESUME, "other").status_code == 429
    assert request(paid_routes, RESUME, "owner").json()["provider"] == "openai"
    assert request(paid_routes, LETTER, "other").json()["provider"] == "openai"
    assert len(paid_routes.calls) == 3


def test_provider_failure_keeps_debit_and_returns_deterministic_fallback(monkeypatch, paid_routes):
    monkeypatch.setattr(settings, "BILLING_RESUME_DAILY_LIMIT", 1)

    def timeout(**_):
        raise TimeoutError("provider outcome unknown")

    monkeypatch.setattr("openai.OpenAI", lambda **_: SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=timeout))
    ))
    fallback = request(paid_routes, RESUME, "owner").json()
    assert fallback["provider"] == "fallback"
    assert request(paid_routes, RESUME, "owner").status_code == 429
    assert paid_routes.usage[(OWNER, "paid_application_support")] == 1
    monkeypatch.setattr(settings, "BILLING_PAID_ACTIONS_ENABLED", False)
    assert request(paid_routes, RESUME).json() == fallback


def test_failure_before_dispatch_does_not_consume_quota(monkeypatch, paid_routes):
    def bad_client(**_):
        raise RuntimeError("invalid provider configuration")

    monkeypatch.setattr("openai.OpenAI", bad_client)
    assert request(paid_routes, RESUME, "owner").json()["provider"] == "fallback"
    assert request(paid_routes, RESUME, "owner", resume_text="x" * 20_001).status_code == 422
    assert not paid_routes.usage


def test_usage_store_failure_stops_provider_dispatch(monkeypatch, paid_routes):
    storage = billing_entitlements.get_supabase_client()

    def unavailable(*_):
        raise RuntimeError("usage store offline")

    storage.rpc = unavailable
    monkeypatch.setattr(billing_entitlements, "get_supabase_client", lambda: storage)
    assert request(paid_routes, RESUME, "owner").status_code == 503
    assert not paid_routes.calls
