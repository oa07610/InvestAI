"""
Agent 1 — Client Profiler (Intake & Constraints)

Responsibilities:
  • Convert raw user inputs + optional free-text prompt into a structured
    ClientProfile + Constraints object.
  • Use deterministic risk scoring; LLM only interprets the user's
    free-text prompt to refine goal / horizon / preferences.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from app.agents.v2 import llm_client
from app.agents.v2.schemas import (
    ClientProfile,
    Constraints,
    GoalType,
    RiskBand,
)
from app.agents.v2.tools import build_constraints, score_risk

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """\
You are the Client Profiler agent of an AI investment advisor.

Your ONLY job is to interpret the user's preferences and produce a JSON object.
You must NOT give investment advice or pick instruments — that is another agent's job.

Given:
- Spending data, income, age, risk quiz answers, and an optional free-text user prompt.

Output a JSON object with EXACTLY these fields (no extra keys):
{
  "goal": "growth" | "income" | "preservation",
  "horizon_years": <int 1-40>,
  "monthly_contribution": <float>,
  "drawdown_comfort_pct": <float 0-100>,
  "liquidity_needs": "low" | "medium" | "high",
  "halal_only": <bool>,
  "reasoning": "<one sentence explaining your interpretation>"
}

Rules:
- If the user prompt doesn't mention a preference, use sensible defaults from their age/income.
- Be conservative: if uncertain about halal preference, default to false.
- horizon_years should reflect the user's goal (growth→longer, preservation→shorter).
- monthly_contribution = investable surplus unless user says otherwise.
"""


def run(
    *,
    user_id: str,
    income: float,
    age: int,
    surplus: float,
    spending_data: dict[str, Any],
    halal_preference: bool = False,
    user_prompt: str = "",
    goal: str | None = None,
    horizon_years: int | None = None,
    quiz_answers: list[int] | None = None,
    risk_profile_override: str | None = None,
) -> ClientProfile:
    """Run the Client Profiler agent and return a validated ClientProfile."""

    # ── Step 1: deterministic risk scoring ──
    effective_goal = goal if goal in ("growth", "income", "preservation") else "growth"
    effective_horizon = horizon_years if horizon_years and 1 <= horizon_years <= 40 else 5

    if risk_profile_override and risk_profile_override in ("conservative", "moderate", "aggressive"):
        risk_band = RiskBand(risk_profile_override)
    else:
        risk_band = score_risk(
            age=age,
            income=income,
            goal=effective_goal,
            horizon=effective_horizon,
            drawdown_comfort=15,
            quiz_answers=quiz_answers,
        )

    # ── Step 2: LLM interprets user prompt (if any) to refine preferences ──
    defaults = {
        "goal": effective_goal,
        "horizon_years": effective_horizon,
        "monthly_contribution": surplus,
        "drawdown_comfort_pct": 15.0,
        "liquidity_needs": "low",
        "halal_only": halal_preference,
    }

    if user_prompt.strip():
        user_msg = (
            f"User profile: age={age}, income={income}, monthly surplus={surplus}, "
            f"risk band={risk_band.value}, halal preference={halal_preference}.\n"
            f"Spending breakdown: {json.dumps(spending_data)}\n\n"
            f"User's own words: \"{user_prompt}\"\n\n"
            f"Produce the JSON output."
        )
        try:
            parsed = llm_client.complete_json(system=SYSTEM_PROMPT, user=user_msg)
            # Merge LLM-refined values
            for key in defaults:
                if key in parsed and parsed[key] is not None:
                    defaults[key] = parsed[key]
            # If LLM changed the goal, re-score risk
            if "goal" in parsed and parsed["goal"] in ("growth", "income", "preservation"):
                risk_band = score_risk(
                    age=age, income=income,
                    goal=parsed["goal"],
                    horizon=defaults.get("horizon_years", 5),
                    drawdown_comfort=defaults.get("drawdown_comfort_pct", 15),
                    quiz_answers=quiz_answers,
                )
            logger.info("Profiler LLM refined: %s", parsed.get("reasoning", ""))
        except Exception as exc:
            logger.warning("Profiler LLM call failed, using defaults: %s", exc)

    # ── Step 3: assemble and validate ──
    goal = GoalType(defaults.get("goal", "growth"))
    constraints = build_constraints(risk_band, halal_only=bool(defaults.get("halal_only", False)))

    profile = ClientProfile(
        user_id=user_id,
        goal=goal,
        horizon_years=max(1, min(40, int(defaults.get("horizon_years", 5)))),
        monthly_contribution=max(0, float(defaults.get("monthly_contribution", surplus))),
        drawdown_comfort_pct=max(0, min(100, float(defaults.get("drawdown_comfort_pct", 15)))),
        liquidity_needs=defaults.get("liquidity_needs", "low"),
        investable_surplus=surplus,
        income=income,
        age=age,
        constraints=constraints,
        user_prompt=user_prompt,
    )

    return profile
