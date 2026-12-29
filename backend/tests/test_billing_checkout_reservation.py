"""Checkout regressions using synthetic Stripe and storage responses only."""
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import stripe
from fastapi import HTTPException
from fastapi.testclient import TestClient

from lib.billing_checkout import RETRY_WINDOW_SECONDS, checkout_url
from lib.settings import settings
from main import app
from routes import stripe_routes

USER = "10000000-0000-4000-8000-000000000001"
ATTEMPT = "20000000-0000-4000-8000-000000000001"
REPLACEMENT = "20000000-0000-4000-8000-000000000002"
FRONT = "https://jobsleuth.example.invalid"
URL = "https://checkout.stripe.com/synthetic"


def booking(**overrides):
    return {
        "outcome": "reserved", "attempt_id": ATTEMPT, "started_epoch": 10_000,
        "plan": "pro", "price_id": "price_synthetic_pro", "frontend_url": FRONT,
        "stripe_customer_id": None, "stripe_session_id": None,
        "terminal_subscription_id": None,
        **overrides,
    }


def session(**overrides):
    return {
        "id": "cs_synthetic", "mode": "subscription", "status": "open", "url": URL,
        "customer": "cus_synthetic", "client_reference_id": USER,
        **overrides,
    }


class Storage:
    def __init__(self, reserved):
        self.reserved = reserved
        self.calls = []
        self.fail_write = False

    def rpc(self, name, params):
        self.calls.append((name, deepcopy(params)))
        if name == "billing_checkout_reserve":
            if params["p_finished_session"] and self.reserved.get("stripe_session_id") == params["p_finished_session"]:
                self.reserved.update(
                    attempt_id=REPLACEMENT, stripe_session_id=None, plan=params["p_plan"],
                    price_id=params["p_price"], frontend_url=params["p_frontend"],
                )
            data = deepcopy(self.reserved)
        elif name == "billing_checkout_store_stripe_ids":
            data = not self.fail_write
            if data and params["p_customer"]:
                self.reserved["stripe_customer_id"] = params["p_customer"]
            if data and params["p_session"]:
                self.reserved["stripe_session_id"] = params["p_session"]
        else:
            raise AssertionError(name)
        return SimpleNamespace(execute=lambda: SimpleNamespace(data=data))


@pytest.fixture
def stripe_client(monkeypatch):
    monkeypatch.setattr("lib.billing_checkout.time", lambda: 10_001)
    result = Mock()
    result.v1.customers.create.return_value = {"id": "cus_synthetic"}
    result.v1.subscriptions.list.return_value = {"data": [], "has_more": False}
    result.v1.checkout.sessions.create.return_value = session()
    result.v1.checkout.sessions.retrieve.return_value = session()
    return result


def start(stripe_client, storage, *, plan="pro", price="price_synthetic_pro"):
    return checkout_url(stripe_client, storage, user_id=USER, plan=plan, price=price, frontend=FRONT)


def test_first_checkout_and_repeated_click_share_customer_and_session(stripe_client):
    storage = Storage(booking())
    assert start(stripe_client, storage) == URL
    assert start(stripe_client, storage) == URL
    stripe_client.v1.customers.create.assert_called_once_with(
        {"metadata": {"user_id": USER}}, options={"idempotency_key": f"jobsleuth:customer:{ATTEMPT}"},
    )
    stripe_client.v1.checkout.sessions.create.assert_called_once()
    call = stripe_client.v1.checkout.sessions.create.call_args
    assert call.args[0]["customer"] == "cus_synthetic"
    assert call.args[0]["subscription_data"]["metadata"] == {"user_id": USER, "plan": "pro"}
    assert call.kwargs["options"]["idempotency_key"] == f"jobsleuth:checkout:{ATTEMPT}"
    stripe_client.v1.checkout.sessions.retrieve.assert_called_once_with("cs_synthetic")


def test_customer_persistence_failure_reuses_same_stripe_key(stripe_client):
    storage = Storage(booking())
    storage.fail_write = True
    with pytest.raises(RuntimeError, match="reservation changed"):
        start(stripe_client, storage)
    stripe_client.v1.checkout.sessions.create.assert_not_called()
    storage.fail_write = False
    assert start(stripe_client, storage) == URL
    assert stripe_client.v1.customers.create.call_count == 2
    first, retry = stripe_client.v1.customers.create.call_args_list
    assert first == retry


def test_session_persistence_failure_reuses_same_stripe_key(stripe_client):
    storage = Storage(booking(stripe_customer_id="cus_synthetic"))
    storage.fail_write = True
    with pytest.raises(RuntimeError):
        start(stripe_client, storage)
    storage.fail_write = False
    assert start(stripe_client, storage) == URL
    assert stripe_client.v1.checkout.sessions.create.call_count == 2
    first, retry = stripe_client.v1.checkout.sessions.create.call_args_list
    assert first == retry
    stripe_client.v1.customers.create.assert_not_called()


def test_expired_session_rotates_without_creating_another_customer(stripe_client):
    storage = Storage(booking(stripe_customer_id="cus_synthetic", stripe_session_id="cs_synthetic"))
    stripe_client.v1.checkout.sessions.retrieve.return_value = session(status="expired", url=None)
    stripe_client.v1.checkout.sessions.create.return_value = session(id="cs_replacement")
    assert start(stripe_client, storage, plan="career_plus", price="price_synthetic_plus") == URL
    stripe_client.v1.customers.create.assert_not_called()
    assert storage.reserved["attempt_id"] == REPLACEMENT
    assert storage.reserved["stripe_session_id"] == "cs_replacement"
    call = stripe_client.v1.checkout.sessions.create.call_args
    assert call.args[0]["line_items"] == [{"price": "price_synthetic_plus", "quantity": 1}]
    assert call.kwargs["options"]["idempotency_key"] == f"jobsleuth:checkout:{REPLACEMENT}"


def test_stale_unknown_attempt_fails_closed_without_stripe_call(stripe_client):
    storage = Storage(booking(started_epoch=10_001 - RETRY_WINDOW_SECONDS))
    with pytest.raises(HTTPException, match="reconciliation"):
        start(stripe_client, storage)
    assert stripe_client.v1.method_calls == []
    stripe_client.v1.customers.create.assert_not_called()


@pytest.mark.parametrize("provider_status", ["active", "trialing", "incomplete", "past_due"])
def test_stripe_existing_subscription_blocks_checkout_even_if_webhook_has_not_caught_up(
    stripe_client, provider_status,
):
    stripe_client.v1.subscriptions.list.return_value = {
        "data": [{"status": provider_status}], "has_more": False,
    }
    with pytest.raises(HTTPException, match="existing subscription"):
        start(stripe_client, Storage(booking(stripe_customer_id="cus_synthetic")))
    stripe_client.v1.checkout.sessions.create.assert_not_called()


def test_complete_and_mismatched_sessions_do_not_open_checkout(stripe_client):
    storage = Storage(booking(stripe_customer_id="cus_synthetic", stripe_session_id="cs_synthetic"))
    stripe_client.v1.checkout.sessions.retrieve.return_value = session(status="complete")
    with pytest.raises(HTTPException, match="completed"):
        start(stripe_client, storage)
    stripe_client.v1.checkout.sessions.retrieve.return_value = session(customer="cus_other")
    with pytest.raises(RuntimeError, match="ownership"):
        start(stripe_client, storage)
    stripe_client.v1.checkout.sessions.create.assert_not_called()


def test_route_uses_authenticated_account_and_server_price(monkeypatch, stripe_client):
    storage = Storage(booking())
    async def verify(header):
        assert header == "Bearer synthetic-token"
        return {"id": USER, "email": "test@example.invalid"}

    for key, value in {
        "BILLING_CHECKOUT_ENABLED": True,
        "STRIPE_SECRET_KEY": "synthetic-stripe-key",
        "SUPABASE_URL": "https://example.supabase.co",
        "SUPABASE_SERVICE_ROLE_KEY": "synthetic-db-key",
        "NEXT_PUBLIC_STRIPE_PRICE_PRO": "price_synthetic_pro",
    }.items():
        monkeypatch.setattr(settings, key, value)
    monkeypatch.setattr(stripe_routes, "verify_supabase_user", verify)
    monkeypatch.setattr(stripe_routes, "get_supabase_client", lambda: storage)
    monkeypatch.setattr(stripe_routes.stripe, "StripeClient", lambda key: stripe_client)
    response = TestClient(app).post(
        "/stripe/checkout",
        json={"plan": "pro", "price_id": "price_other", "user_id": "other-owner"},
        headers={"Authorization": "Bearer synthetic-token"},
    )
    assert response.status_code == 200
    assert response.json() == {"url": URL}
    reservation = storage.calls[0][1]
    assert reservation["p_user_id"] == USER
    assert reservation["p_price"] == "price_synthetic_pro"


def test_checkout_handles_real_sdk_response_types(stripe_client):
    storage = Storage(booking())
    stripe_client.v1.customers.create.return_value = stripe.Customer.construct_from(
        {"id": "cus_synthetic", "object": "customer"}, "rk_test_synthetic"
    )
    stripe_client.v1.subscriptions.list.return_value = stripe.ListObject.construct_from(
        {"object": "list", "data": [], "has_more": False}, "rk_test_synthetic"
    )
    observed = stripe.checkout.Session.construct_from(
        {"object": "checkout.session", **session()}, "rk_test_synthetic"
    )
    stripe_client.v1.checkout.sessions.create.return_value = observed
    stripe_client.v1.checkout.sessions.retrieve.return_value = observed
    assert start(stripe_client, storage) == URL
    assert start(stripe_client, storage) == URL
