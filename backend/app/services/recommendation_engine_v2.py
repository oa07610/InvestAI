"""
Recommendation engine — orchestrates the v2 agent pipeline.

Replaces the old CrewAI-based engine with direct LLM orchestration.
"""

import asyncio
import json
import logging
from datetime import datetime
from typing import Any, Callable, Optional

from app.agents.v2.orchestrator import run_pipeline
from app.config import settings
from app.database import supabase
from app.services.spending_analyzer import analyze_transactions, normalize_csv_transactions
from app.services.uploaded_csv_service import get_latest_csv_transactions

logger = logging.getLogger(__name__)

ProgressCallback = Callable[[dict[str, Any]], None]
_LATEST_RECOMMENDATIONS: dict[int, dict[str, Any]] = {}

DEFAULT_USER_PROFILE: dict[str, Any] = {
    "id": 1,
    "monthly_income": 150000,
    "age": 28,
    "risk_profile": "moderate",
    "halal_preference": True,
}


# ── Helpers ────────────────────────────────────────────────────────────

def _emit_progress(
    callback: Optional[ProgressCallback],
    *,
    event_type: str,
    stage: str,
    message: str,
    data: Optional[dict[str, Any]] = None,
) -> None:
    if not callback:
        return
    payload: dict[str, Any] = {
        "type": event_type,
        "stage": stage,
        "message": message,
        "timestamp": datetime.utcnow().isoformat(),
    }
    if data is not None:
        payload["data"] = data
    try:
        callback(payload)
    except Exception as exc:
        logger.debug("Progress callback error ignored: %s", exc)


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        if value is None:
            return default
        if isinstance(value, str):
            cleaned = value.strip().replace(",", "")
            if cleaned.endswith("%"):
                return float(cleaned[:-1]) / 100.0
            return float(cleaned)
        return float(value)
    except (TypeError, ValueError):
        return default


def _load_user_profile(user_id: int) -> dict[str, Any]:
    user = {**DEFAULT_USER_PROFILE, "id": user_id}
    try:
        user_result = supabase.table("users").select("*").eq("id", user_id).single().execute()
        if user_result.data:
            user.update(user_result.data)
    except Exception:
        pass
    return user


def _resolve_transactions(
    user_id: int,
    source: str | None,
) -> tuple[list[dict[str, Any]], str, str]:
    """Resolve transactions. Returns (transactions, resolved_source, currency)."""
    transactions: Optional[list[dict[str, Any]]] = None
    resolved_source = "none"
    currency = "AED"  # Default

    if source == "csv":
        csv_txns, csv_origin, _, csv_currency = get_latest_csv_transactions(
            user_id=user_id, min_rows=2, include_generic=False,
        )
        if csv_txns:
            transactions = normalize_csv_transactions(csv_txns)
            resolved_source = f"csv:{csv_origin or 'uploaded'}"
            currency = csv_currency
        else:
            raise ValueError("No uploaded CSV/PDF data found for this user. Upload a statement and retry.")

    elif source != "supabase":
        csv_txns, csv_origin, _, csv_currency = get_latest_csv_transactions(
            user_id=user_id, min_rows=2, include_generic=False,
        )
        if csv_txns:
            transactions = normalize_csv_transactions(csv_txns)
            resolved_source = f"csv:{csv_origin or 'uploaded'}"
            currency = csv_currency

    if transactions is None:
        try:
            txn_result = (
                supabase.table("transactions")
                .select("*")
                .eq("user_id", user_id)
                .order("date")
                .execute()
            )
            transactions = txn_result.data or []
            if transactions:
                resolved_source = "supabase"
                currency = "PKR"
        except Exception:
            transactions = []

    if not transactions:
        raise ValueError("No transaction data available. Upload a CSV/PDF or add transactions first.")

    return transactions, resolved_source, currency


def _persist_recommendation_if_enabled(user_id: int, recommendation: dict[str, Any]) -> None:
    if not settings.persist_recommendations:
        return
    portfolio = recommendation.get("portfolio", [])
    if not isinstance(portfolio, list) or not portfolio:
        return
    for alloc in portfolio:
        try:
            supabase.table("investments").insert({
                "user_id": user_id,
                "investment_date": None,
                "asset_type": str(alloc.get("asset_type", "stock"))[:30],
                "asset_name": str(alloc.get("asset_name", ""))[:100],
                "ticker": str(alloc.get("ticker", ""))[:30],
                "amount": _safe_float(alloc.get("amount_pkr"), 0),
                "quantity": 0,
                "purchase_price": 0,
                "current_price": 0,
                "status": "recommended",
            }).execute()
        except Exception as exc:
            logger.warning("Recommendation persistence failed for user %d: %s", user_id, exc)
            break


def _remember_latest_recommendation(user_id: int, recommendation: dict[str, Any]) -> None:
    """Keep the most recent recommendation in memory for chat context."""
    _LATEST_RECOMMENDATIONS[user_id] = recommendation


def get_latest_recommendation_snapshot(user_id: int) -> dict[str, Any] | None:
    """Return the latest in-memory recommendation snapshot for a user."""
    recommendation = _LATEST_RECOMMENDATIONS.get(user_id)
    if recommendation is None:
        return None
    return {"recommendation_data": recommendation}


# ── Main entry point ──────────────────────────────────────────────────

async def generate_recommendation(
    user_id: int,
    source: str | None = None,
    halal_preference_override: bool | None = None,
    user_prompt: str = "",
    goal: str | None = None,
    horizon_years: int | None = None,
    monthly_contribution: float | None = None,
    progress_callback: Optional[ProgressCallback] = None,
) -> dict[str, Any]:
    """
    Run the full 4-agent recommendation pipeline.

    New parameters (from frontend preferences form):
      - user_prompt: free-text instructions from the user
      - goal: "growth" | "income" | "preservation"
      - horizon_years: investment horizon
      - monthly_contribution: monthly amount user plans to invest
    """
    # ── Load user & transactions ──
    _emit_progress(progress_callback, event_type="stage_start", stage="spending",
                   message="Loading profile and transaction history...")

    user = _load_user_profile(user_id)
    transactions, resolved_source, currency = _resolve_transactions(user_id, source)
    analysis = analyze_transactions(transactions)
    months = len(analysis.get("monthly_breakdown", [])) or 1
    monthly_surplus = round(analysis.get("surplus_amount", 0.0) / months, 2)

    _emit_progress(progress_callback, event_type="stage_update", stage="spending",
                   message=f"Parsed {len(transactions)} transactions from {resolved_source}.")
    _emit_progress(progress_callback, event_type="stage_done", stage="spending",
                   message=f"Income {analysis.get('total_income', 0):,.0f}, "
                           f"spending {analysis.get('total_spending', 0):,.0f}, "
                           f"surplus {monthly_surplus:,.0f}")

    # ── Resolve preferences ──
    if halal_preference_override is None:
        halal_preference = bool(user.get("halal_preference", True))
    else:
        halal_preference = bool(halal_preference_override)

    risk_profile = str(user.get("risk_profile", "moderate")).lower()

    # Build spending summary for the profiler
    spending_data = {
        "fixed_pct": analysis["fixed"]["percentage"],
        "discretionary_pct": analysis["discretionary"]["percentage"],
        "watery_pct": analysis["watery"]["percentage"],
        "surplus": analysis["surplus_amount"],
        "top_watery": analysis["watery"]["items"][:3],
    }

    # ── Run the v2 pipeline (in thread to avoid blocking asyncio) ──
    effective_surplus = monthly_contribution if monthly_contribution and monthly_contribution > 0 else monthly_surplus

    raw_result = await asyncio.to_thread(
        run_pipeline,
        user_id=str(user_id),
        income=user.get("monthly_income", 150000),
        age=user.get("age", 28),
        surplus=effective_surplus,
        spending_data=spending_data,
        currency=currency,
        halal_preference=halal_preference,
        user_prompt=user_prompt,
        goal=goal,
        horizon_years=horizon_years,
        quiz_answers=None,
        risk_profile_override=risk_profile if risk_profile in ("conservative", "moderate", "aggressive") else None,
        progress_callback=progress_callback,
    )

    # ── Post-process ──
    _remember_latest_recommendation(user_id, raw_result)
    _persist_recommendation_if_enabled(user_id, raw_result)

    return {
        "user_id": user_id,
        "data_source": resolved_source,
        "spending_analysis": {
            "total_income": analysis["total_income"],
            "total_spending": analysis["total_spending"],
            "surplus_amount": analysis["surplus_amount"],
            "monthly_surplus": monthly_surplus,
        },
        "risk_profile": risk_profile,
        "halal_preference": halal_preference,
        "recommendation": raw_result,
    }
