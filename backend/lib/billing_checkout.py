"""Reserve and resume exactly one Checkout attempt per verified account."""
from __future__ import annotations

import re
from time import time

import stripe
from fastapi import HTTPException

from lib.settings import settings

TERMINAL_SUBSCRIPTIONS = {"canceled", "incomplete_expired"}
# Stripe guarantees retention of idempotency keys for at least 24 hours.
# Leave headroom and require reconciliation if an outcome is still unknown.
RETRY_WINDOW_SECONDS = 20 * 60 * 60


def stripe_payload(value: stripe.StripeObject | dict) -> dict:
    return value if isinstance(value, dict) else value.to_dict()


def allowed_prices() -> dict[str, str]:
    configured = (("career_plus", settings.NEXT_PUBLIC_STRIPE_PRICE_CAREER_PLUS),
                  ("pro", settings.NEXT_PUBLIC_STRIPE_PRICE_PRO))
    return {
        plan: price
        for plan, price in configured
        if re.fullmatch(r"price_[A-Za-z0-9_]+", price)
        and not price.endswith("_xxx")
        and sum(other == price for _, other in configured) == 1
    }


def _stripe_id(value: object, prefix: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(prefix + r"[A-Za-z0-9_]+", value):
        raise RuntimeError("Stripe returned an invalid identifier")
    return value


def _reserve(storage, user_id, plan, price, frontend, finished_session):
    result = storage.rpc("billing_checkout_reserve", {
        "p_user_id": user_id,
        "p_plan": plan,
        "p_price": price,
        "p_frontend": frontend,
        "p_finished_session": finished_session,
    }).execute().data
    if isinstance(result, dict) and result.get("outcome") == "existing_subscription":
        raise HTTPException(409, "Manage the existing subscription in the billing portal")
    if not isinstance(result, dict) or result.get("outcome") != "reserved":
        raise RuntimeError("Checkout reservation unavailable")
    return result


def _store(storage, user_id, attempt, *, customer=None, session=None):
    result = storage.rpc("billing_checkout_store_stripe_ids", {
        "p_user_id": user_id,
        "p_attempt": attempt,
        "p_customer": customer,
        "p_session": session,
    }).execute().data
    if result is not True:
        raise RuntimeError("Checkout reservation changed")


def _session_url(session) -> str:
    url = session.get("url")
    if not isinstance(url, str) or not url.startswith("https://"):
        raise RuntimeError("Stripe did not return a checkout URL")
    return url


def _verify_session(session, user_id, customer_id, session_id):
    if (session.get("id") != session_id or session.get("customer") != customer_id
            or session.get("client_reference_id") != user_id or session.get("mode") != "subscription"):
        raise RuntimeError("Checkout session ownership mismatch")


def checkout_url(stripe_client, storage, *, user_id: str, plan: str, price: str, frontend: str) -> str:
    finished_session = None
    for _ in range(2):
        reservation = _reserve(storage, user_id, plan, price, frontend, finished_session)
        if not reservation["stripe_session_id"]:
            break
        session_id = _stripe_id(reservation["stripe_session_id"], "cs_")
        customer_id = _stripe_id(reservation["stripe_customer_id"], "cus_")
        session = stripe_payload(stripe_client.v1.checkout.sessions.retrieve(session_id))
        _verify_session(session, user_id, customer_id, session_id)
        if session.get("status") == "open":
            if reservation["price_id"] != price:
                raise HTTPException(409, "Finish the checkout already open for your account")
            return _session_url(session)
        terminal_subscription = reservation["terminal_subscription_id"]
        if session.get("status") == "expired" or (
            session.get("status") == "complete"
            and terminal_subscription
            and terminal_subscription == session.get("subscription")
        ):
            finished_session = session_id
            continue
        raise HTTPException(409, "Checkout has completed or needs reconciliation")
    else:
        raise HTTPException(409, "Checkout changed. Try again")

    if reservation["price_id"] != price:
        raise HTTPException(409, "Finish the checkout already reserved for your account")
    if time() - reservation["started_epoch"] >= RETRY_WINDOW_SECONDS:
        raise HTTPException(409, "Checkout needs reconciliation before it can be retried")

    attempt = reservation["attempt_id"]
    customer_id = reservation["stripe_customer_id"]
    if customer_id is None:
        customer = stripe_payload(stripe_client.v1.customers.create(
            {"metadata": {"user_id": user_id}},
            options={"idempotency_key": f"jobsleuth:customer:{attempt}"},
        ))
        customer_id = _stripe_id(customer.get("id"), "cus_")
        _store(storage, user_id, attempt, customer=customer_id)
    else:
        customer_id = _stripe_id(customer_id, "cus_")

    existing = stripe_payload(stripe_client.v1.subscriptions.list(
        {"customer": customer_id, "status": "all", "limit": 10}
    ))
    if existing.get("has_more") or any(
        row.get("status") not in TERMINAL_SUBSCRIPTIONS for row in existing["data"]
    ):
        raise HTTPException(409, "Manage the existing subscription in the billing portal")

    frontend = reservation["frontend_url"]
    metadata = {"user_id": user_id, "plan": reservation["plan"]}
    session = stripe_payload(stripe_client.v1.checkout.sessions.create({
        "mode": "subscription",
        "integration_identifier": "jobsleuth_checkout_ywvczkfa",
        "customer": customer_id,
        "line_items": [{"price": reservation["price_id"], "quantity": 1}],
        "client_reference_id": user_id,
        "metadata": metadata,
        "subscription_data": {"metadata": metadata},
        "success_url": frontend + "/account?success=true&session_id={CHECKOUT_SESSION_ID}",
        "cancel_url": frontend + "/pricing?canceled=true",
    }, options={"idempotency_key": f"jobsleuth:checkout:{attempt}"}))
    session_id = _stripe_id(session.get("id"), "cs_")
    _verify_session(session, user_id, customer_id, session_id)
    _store(storage, user_id, attempt, session=session_id)
    if session.get("status") != "open":
        raise HTTPException(409, "Checkout has completed or needs reconciliation")
    return _session_url(session)
