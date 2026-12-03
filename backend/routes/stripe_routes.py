"""Authenticated subscription checkout for known JobSleuth plans."""
from uuid import UUID

import stripe
from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from lib.billing_checkout import allowed_prices, checkout_url
from lib.settings import settings
from lib.supabase import get_supabase_client
from routes.saved_jobs import verify_supabase_user

router = APIRouter(prefix="/stripe", tags=["billing"])


class CheckoutRequest(BaseModel):
    plan: str


@router.post("/checkout")
async def create_checkout_session(
    request: CheckoutRequest, authorization: str | None = Header(None),
) -> dict[str, str]:
    if not settings.BILLING_CHECKOUT_ENABLED:
        raise HTTPException(status_code=503, detail="Billing checkout is not yet available")
    if not settings.STRIPE_SECRET_KEY:
        raise HTTPException(status_code=503, detail="Stripe is not configured")
    if request.plan not in ("career_plus", "pro"):
        raise HTTPException(status_code=422, detail="Unknown billing plan")
    price = allowed_prices().get(request.plan)
    if not price:
        raise HTTPException(status_code=503, detail="This billing plan is not configured")
    if not settings.SUPABASE_URL or not settings.SUPABASE_SERVICE_ROLE_KEY:
        raise HTTPException(status_code=503, detail="Billing database is not configured")
    user = await verify_supabase_user(authorization)
    try:
        user_id = str(UUID(user["id"]))
    except (ValueError, KeyError, TypeError) as exc:
        raise HTTPException(status_code=401, detail="A verified account is required") from exc
    try:
        url = await run_in_threadpool(
            checkout_url, stripe.StripeClient(settings.STRIPE_SECRET_KEY), get_supabase_client(),
            user_id=user_id, plan=request.plan, price=price, frontend=settings.FRONTEND_URL.rstrip("/"),
        )
    except HTTPException:
        raise
    except stripe.StripeError as exc:
        raise HTTPException(status_code=502, detail="Checkout is temporarily unavailable") from exc
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Checkout reservation unavailable") from exc
    return {"url": url}
