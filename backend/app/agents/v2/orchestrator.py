"""
Orchestrator — runs the 4-agent pipeline sequentially.

Pipeline:
  1. Client Profiler   → ClientProfile + Constraints
  2. Market Researcher → EvidencePack
  3. Halal Screener    → HalalScreenPack
  4. Portfolio Builder  → PortfolioProposal + CheckResult

The orchestrator owns the PipelineState and emits progress events.
"""

from __future__ import annotations

import logging
import time
from typing import Any, Callable, Optional

from app.agents.v2 import (
    agent_builder,
    agent_halal,
    agent_profiler,
    agent_researcher,
)
from app.agents.v2.schemas import PipelineState

logger = logging.getLogger(__name__)

ProgressCallback = Optional[Callable[[dict[str, Any]], None]]


def _emit(cb: ProgressCallback, *, stage: str, event_type: str, message: str, data: dict | None = None):
    if cb is None:
        return
    payload: dict[str, Any] = {"type": event_type, "stage": stage, "message": message}
    if data:
        payload["data"] = data
    try:
        cb(payload)
    except Exception:
        pass


def run_pipeline(
    *,
    user_id: str,
    income: float,
    age: int,
    surplus: float,
    spending_data: dict[str, Any],
    currency: str = "AED",
    halal_preference: bool = False,
    user_prompt: str = "",
    goal: str | None = None,
    horizon_years: int | None = None,
    quiz_answers: list[int] | None = None,
    risk_profile_override: str | None = None,
    progress_callback: ProgressCallback = None,
) -> dict[str, Any]:
    """
    Execute the full 4-agent pipeline and return a recommendation dict
    compatible with the existing frontend contract.
    """
    state = PipelineState(spending_data=spending_data, currency=currency)
    t0 = time.perf_counter()

    # ── Agent 1: Client Profiler ──────────────────────────────────────
    _emit(progress_callback, stage="profiler", event_type="stage_start",
          message="Building your investment profile and constraints...")

    t_stage = time.perf_counter()
    try:
        profile = agent_profiler.run(
            user_id=user_id,
            income=income,
            age=age,
            surplus=surplus,
            spending_data=spending_data,
            halal_preference=halal_preference,
            user_prompt=user_prompt,
            goal=goal,
            horizon_years=horizon_years,
            quiz_answers=quiz_answers,
            risk_profile_override=risk_profile_override,
        )
    except Exception as exc:
        elapsed = time.perf_counter() - t_stage
        logger.error("Agent 1 (Profiler) FAILED after %.1fs: %s", elapsed, exc, exc_info=True)
        _emit(progress_callback, stage="profiler", event_type="stage_error",
              message=f"Profiler failed after {elapsed:.0f}s: {type(exc).__name__}")
        raise

    elapsed_stage = time.perf_counter() - t_stage
    logger.info("Agent 1 (Profiler) completed in %.1fs", elapsed_stage)
    state.profile = profile
    state.log("profiler", "completed", f"goal={profile.goal.value}, risk={profile.constraints.risk_band.value}")

    _emit(progress_callback, stage="profiler", event_type="stage_done",
          message=f"Profile ready — {profile.goal.value} goal, {profile.constraints.risk_band.value} risk, "
                  f"surplus {profile.investable_surplus:,.0f}")

    # ── Agent 2: Market & Product Researcher ──────────────────────────
    _emit(progress_callback, stage="researcher", event_type="stage_start",
          message="Discovering tradeable instrument universe...")

    t_stage = time.perf_counter()
    try:
        evidence = agent_researcher.run(
            profile,
            progress_callback=lambda msg: _emit(
                progress_callback, stage="researcher", event_type="stage_update", message=msg
            ),
        )
    except Exception as exc:
        elapsed = time.perf_counter() - t_stage
        logger.error("Agent 2 (Researcher) FAILED after %.1fs: %s", elapsed, exc, exc_info=True)
        _emit(progress_callback, stage="researcher", event_type="stage_error",
              message=f"Researcher failed after {elapsed:.0f}s: {type(exc).__name__}")
        raise

    elapsed_stage = time.perf_counter() - t_stage
    logger.info("Agent 2 (Researcher) completed in %.1fs", elapsed_stage)
    state.evidence = evidence

    # Summary stats for logging
    n_instruments = len(evidence.instruments)
    n_cards = len(evidence.research_cards) if evidence.research_cards else 0
    universe_tag = ""
    if evidence.universe_summary:
        universe_tag = f", universe: {evidence.universe_summary.core_count}core+{evidence.universe_summary.discovered_count}discovered"
    state.log("researcher", "completed",
              f"{n_instruments} instruments, {n_cards} research cards{universe_tag}, "
              f"regime: {evidence.regime.equity_sentiment}")

    regime_hint = f" | Regime: {evidence.regime.equity_sentiment}" if evidence.regime else ""
    _emit(progress_callback, stage="researcher", event_type="stage_done",
          message=f"Evidence pack ready — {n_instruments} instruments, {n_cards} research cards{regime_hint}")

    # ── Agent 3: Halal Screener ───────────────────────────────────────
    _emit(progress_callback, stage="screener", event_type="stage_start",
          message="Running Shariah compliance screening...")

    t_stage = time.perf_counter()
    try:
        halal_screen = agent_halal.run(evidence, halal_only=profile.constraints.halal_only)
    except Exception as exc:
        elapsed = time.perf_counter() - t_stage
        logger.error("Agent 3 (Screener) FAILED after %.1fs: %s", elapsed, exc, exc_info=True)
        _emit(progress_callback, stage="screener", event_type="stage_error",
              message=f"Screener failed after {elapsed:.0f}s: {type(exc).__name__}")
        raise

    elapsed_stage = time.perf_counter() - t_stage
    logger.info("Agent 3 (Screener) completed in %.1fs", elapsed_stage)
    state.halal_screen = halal_screen
    eligible_count = len(halal_screen.eligible_tickers())
    state.log("screener", "completed", f"{eligible_count} halal-eligible instruments")

    _emit(progress_callback, stage="screener", event_type="stage_done",
          message=f"Screening complete — {eligible_count} Shariah-eligible instruments"
                  f"{', filtering applied' if profile.constraints.halal_only else ''}")

    # ── Agent 4: Portfolio Builder + Checker ───────────────────────────
    _emit(progress_callback, stage="builder", event_type="stage_start",
          message="Constructing optimal portfolio and running constraint checks...")

    t_stage = time.perf_counter()
    try:
        proposal, checks = agent_builder.run(
            profile, evidence, halal_screen, currency=currency,
            progress_callback=lambda msg: _emit(
                progress_callback, stage="builder", event_type="stage_update", message=msg
            ),
        )
    except Exception as exc:
        elapsed = time.perf_counter() - t_stage
        logger.error("Agent 4 (Builder) FAILED after %.1fs: %s", elapsed, exc, exc_info=True)
        _emit(progress_callback, stage="builder", event_type="stage_error",
              message=f"Builder failed after {elapsed:.0f}s: {type(exc).__name__}")
        raise

    elapsed_stage = time.perf_counter() - t_stage
    logger.info("Agent 4 (Builder) completed in %.1fs", elapsed_stage)
    state.proposal = proposal
    state.checks = checks
    state.log("builder", "completed",
              f"{len(proposal.allocations)} allocations, checks passed={checks.passed}")

    if not checks.passed:
        _emit(progress_callback, stage="builder", event_type="stage_update",
              message=f"⚠️ Constraint warnings: {'; '.join(checks.violations[:3])}")

    _emit(progress_callback, stage="builder", event_type="stage_done",
          message=f"Portfolio ready — {len(proposal.allocations)} positions, "
                  f"expected return {proposal.expected_annual_return*100:.1f}%")

    elapsed = time.perf_counter() - t0
    logger.info("Pipeline completed in %.1fs", elapsed)

    # ── Format output (compatible with existing frontend) ─────────────
    return _format_output(state, currency=currency)


def _format_output(state: PipelineState, currency: str = "AED") -> dict[str, Any]:
    """Convert PipelineState into the frontend-compatible recommendation dict."""
    profile = state.profile
    proposal = state.proposal
    evidence = state.evidence
    checks = state.checks

    # Portfolio allocations → frontend format
    portfolio: list[dict[str, Any]] = []
    for a in (proposal.allocations if proposal else []):
        entry: dict[str, Any] = {
            "asset_name": a.asset_name,
            "ticker": a.ticker,
            "asset_type": a.asset_class,
            "amount_pkr": a.amount,     # field name kept for backward compat
            "percentage": a.weight_pct,
            "expected_return": a.expected_return,
            "is_halal": a.is_halal,
            "rationale": a.rationale,
            "role": a.role,
        }
        if a.evidence_urls:
            entry["evidence_urls"] = a.evidence_urls
        portfolio.append(entry)

    # Strategy block
    regime = evidence.regime if evidence else None
    strategy: dict[str, Any] = {
        "executive_summary": proposal.explanation if proposal else "",
        "investment_thesis": proposal.investment_thesis if proposal else "",
        "diversification_rationale": proposal.diversification_rationale if proposal else "",
        "market_context": regime.summary if regime else "",
        "key_risks": proposal.key_risks if proposal else [],
        "what_would_change": proposal.what_would_change if proposal else "",
        "market_sentiment": proposal.market_sentiment if proposal else [],
        "further_research": proposal.further_research if proposal else [],
        "rebalance_rule": {
            "trigger": proposal.rebalance_rule.trigger if proposal else "",
            "frequency": proposal.rebalance_rule.frequency if proposal else "",
        },
        "risk_metrics": {
            "annual_volatility": f"{proposal.risk_metrics.estimated_annual_volatility*100:.1f}%" if proposal else "N/A",
            "max_drawdown": f"{proposal.risk_metrics.estimated_max_drawdown*100:.1f}%" if proposal else "N/A",
            "concentration": f"{proposal.risk_metrics.concentration_top1_pct:.0f}%" if proposal else "N/A",
        },
        "halal_screening": {
            "applied": profile.constraints.halal_only if profile else False,
            "eligible_count": len(state.halal_screen.eligible_tickers()) if state.halal_screen else 0,
        },
        "constraint_checks": {
            "passed": checks.passed if checks else False,
            "violations": checks.violations if checks else [],
        },
    }

    # Report block
    report: dict[str, Any] = {
        "regime_assessment": regime.summary if regime else "",
        "rate_direction": regime.rate_direction if regime else "N/A",
        "inflation_trend": regime.inflation_trend if regime else "N/A",
        "equity_sentiment": regime.equity_sentiment if regime else "N/A",
        "recession_probability": regime.recession_probability if regime else "N/A",
        "sources": regime.sources if regime else [],
        "assumptions": evidence.assumptions if evidence else [],
    }
    # Attach universe and news metadata when available
    if evidence and evidence.universe_summary:
        us = evidence.universe_summary
        report["universe"] = {
            "core_count": us.core_count,
            "discovered_count": us.discovered_count,
            "verified_count": us.verified_count,
            "shortlisted_count": us.shortlisted_count,
            "asset_class_breakdown": us.by_asset_class,
            "region_breakdown": us.by_region,
        }
    if evidence and evidence.news_digest:
        nd = evidence.news_digest
        report["news_digest"] = {
            "headline_count": nd.headline_count,
            "category_counts": nd.category_counts or {},
            "geopolitical_flags": nd.geopolitical_flags,
        }

    summary_parts = []
    if proposal:
        summary_parts.append(proposal.explanation)
    if profile:
        summary_parts.append(
            f"Designed for a {profile.goal.value}-oriented investor with "
            f"{profile.constraints.risk_band.value} risk tolerance and "
            f"{profile.horizon_years}-year horizon."
        )
    summary = " ".join(summary_parts)

    return {
        "portfolio": portfolio,
        "total_invested": proposal.total_invested if proposal else 0,
        "expected_annual_return": proposal.expected_annual_return if proposal else 0,
        "summary": summary,
        "strategy": strategy,
        "report": report,
    }
