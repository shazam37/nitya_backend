"""
Razorpay payment integration.
Flow: create_order → user pays on frontend → verify → activate subscription.
"""
import hmac
import hashlib
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from datetime import datetime, timezone, timedelta
from app.auth import AuthenticatedUser, get_current_user
from app.database import get_supabase
from app.config import settings

router = APIRouter()

PLANS = {
    "pro_monthly": {"amount": settings.PRICE_PRO_MONTHLY, "duration_days": 30},
    "pro_annual": {"amount": settings.PRICE_PRO_ANNUAL, "duration_days": 365},
    "lifetime": {"amount": settings.PRICE_LIFETIME, "duration_days": 36500},  # ~100 years
}


class CreateOrderRequest(BaseModel):
    plan: str  # pro_monthly | pro_annual | lifetime


class VerifyPaymentRequest(BaseModel):
    razorpay_order_id: str
    razorpay_payment_id: str
    razorpay_signature: str
    plan: str


def _get_razorpay_client():
    import razorpay
    return razorpay.Client(auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET))


@router.post("/create-order")
async def create_order(
    body: CreateOrderRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_supabase),
):
    plan = PLANS.get(body.plan)
    if not plan:
        raise HTTPException(status_code=400, detail=f"Invalid plan. Choose from: {list(PLANS.keys())}")

    client = _get_razorpay_client()
    order = client.order.create({
        "amount": plan["amount"],
        "currency": "INR",
        "notes": {"user_id": user.user_id, "plan": body.plan},
    })

    # Record pending payment
    db.table("payments").insert({
        "user_id": user.user_id,
        "razorpay_order_id": order["id"],
        "amount": plan["amount"],
        "plan": body.plan,
        "status": "created",
    }).execute()

    return {
        "order_id": order["id"],
        "amount": plan["amount"],
        "currency": "INR",
        "key_id": settings.RAZORPAY_KEY_ID,
        "plan": body.plan,
    }


@router.post("/verify")
async def verify_payment(
    body: VerifyPaymentRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_supabase),
):
    """Verify Razorpay signature and activate subscription."""
    # Verify signature
    message = f"{body.razorpay_order_id}|{body.razorpay_payment_id}"
    expected_sig = hmac.new(
        settings.RAZORPAY_KEY_SECRET.encode(),
        message.encode(),
        hashlib.sha256,
    ).hexdigest()

    if expected_sig != body.razorpay_signature:
        raise HTTPException(status_code=400, detail="Payment verification failed — invalid signature")

    plan = PLANS.get(body.plan)
    if not plan:
        raise HTTPException(status_code=400, detail="Invalid plan")

    # Activate subscription
    expires_at = datetime.now(timezone.utc) + timedelta(days=plan["duration_days"])

    db.table("users").update({
        "subscription_tier": "pro" if "pro" in body.plan else "lifetime",
        "subscription_expires_at": expires_at.isoformat(),
    }).eq("id", user.user_id).execute()

    db.table("payments").update({
        "razorpay_payment_id": body.razorpay_payment_id,
        "status": "paid",
    }).eq("razorpay_order_id", body.razorpay_order_id).execute()

    return {
        "success": True,
        "plan": body.plan,
        "subscription_expires_at": expires_at.isoformat(),
        "message": "Subscription activated! Welcome to Nitya Pro.",
    }


@router.get("/subscription")
async def get_subscription(
    user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_supabase),
):
    result = db.table("users").select("subscription_tier, subscription_expires_at").eq("id", user.user_id).single().execute()
    if not result.data:
        return {"tier": "free", "expires_at": None}

    tier = result.data.get("subscription_tier", "free")
    expires_at = result.data.get("subscription_expires_at")

    # Check expiry
    if tier == "pro" and expires_at:
        if datetime.fromisoformat(expires_at) < datetime.now(timezone.utc):
            tier = "free"

    return {"tier": tier, "expires_at": expires_at}
