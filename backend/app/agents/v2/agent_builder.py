"""
Agent 4 — Portfolio Builder + Checker (Allocator + Veto)

Responsibilities:
  • Construct a target allocation that satisfies constraints.
  • Use the LLM to reason about instrument selection and weights,
    incorporating research cards (catalysts, risks, sentiment, evidence).
  • Validate with deterministic constraint checks.
  • If checks fail → fall back to a model portfolio heuristic.
  • Produce the final user-facing explanation.

Architecture:
  LLM suggests → deterministic validator enforces.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from app.agents.v2 import llm_client
from app.agents.v2.schemas import (
    Allocation,
    CheckResult,
    ClientProfile,
    EvidencePack,
    GatingStatus,
    HalalScreenPack,
    InstrumentCandidate,
    PortfolioProposal,
    RebalanceRule,
    ResearchCard,
    RiskBand,
)
from typing import Callable

from app.agents.v2.tools import (
    estimate_portfolio_metrics,
    expected_return_for_class,
    validate_constraints,
)

logger = logging.getLogger(__name__)

BUILDER_SYSTEM_PROMPT = """\
You are a Portfolio Builder AI that gives clear, practical investment advice.
Write like you're explaining to a smart friend — no jargon, no fluff.

Given:
- Client profile with risk constraints
- Research cards for each instrument (AUM, returns, volatility, dividends,
  expense ratios, holdings, catalysts, risks, sentiment, evidence URLs)
- Halal screening results
- Current market regime (rates, inflation, sentiment, recession risk)
- Categorised news and sentiment signals

Your job:

1. PICK 3-6 INSTRUMENTS
   Choose from the research cards provided. For each, write a tight 1-2 sentence
   rationale that covers:
   - Why this fund (cite AUM, expense ratio, track record from the card)
   - What role it plays (growth, stability, hedge, income, liquidity)
   - One specific risk to watch (cite a real catalyst/risk from the card)
   - Include up to 1-2 evidence URLs from the card if available

2. INVESTMENT THESIS (investment_thesis)
   2-3 plain-English sentences:
   - What this portfolio does in one line
   - How the pieces work together
   - What return/risk to expect over the chosen horizon
   Keep it concrete and compact — cite only the most important numbers from the research cards.

3. DIVERSIFICATION RATIONALE (diversification_rationale)
   1-2 sentences on how the mix spreads risk across asset classes,
   regions, and market conditions.

4. KEY RISKS — 2-3 specific, concrete risks (not "markets might fall")
   Reference actual conditions from the news/regime data:
   rate moves, inflation, geopolitics, tariffs, sector-specific.
   Keep each risk to one short sentence.

5. WHAT WOULD CHANGE — 1 short sentence on when to revisit this plan.

6. MARKET SENTIMENT (market_sentiment)
   2-3 bullet points summarizing the current mood and key developments.
   Use the provided news and sentiment data.
   Keep each bullet under 20 words.

7. FURTHER RESEARCH (further_research)
   2-3 suggestions for what the user should read up on or track.
   Be specific: name topics, metrics, or sources.
   Keep each suggestion brief.

Output EXACTLY this JSON:
{
  "allocations": [
    {
      "ticker": "<TICKER>",
      "asset_name": "<Full Name>",
      "asset_class": "<equity_etf|bond_etf|gold|cash|sukuk|commodity|reit|stock>",
      "weight_pct": <float>,
      "rationale": "<1-2 concise sentences citing data from research card>",
      "role": "<growth|stability|hedge|income|liquidity|diversifier>",
      "evidence_urls": ["<url1>", "<url2>"]
    }
  ],
  "investment_thesis": "<2-3 sentence thesis in plain English>",
  "diversification_rationale": "<1-2 sentences>",
  "explanation": "<1-2 sentence executive summary>",
  "key_risks": ["<specific risk 1>", "<specific risk 2>", ...],
  "what_would_change": "<1 short sentence on triggers>",
  "market_sentiment": ["<bullet 1>", "<bullet 2>", ...],
  "further_research": ["<suggestion 1>", "<suggestion 2>", ...]
}

HARD RULES:
- Weights MUST sum to exactly 100%.
- Respect max_equity_pct, min_cash_pct, max_single_etf_pct constraints.
- If halal_only: use ONLY instruments marked halal-eligible.
- 3-6 instruments maximum.
- Use PLAIN language a regular person can follow. No CFA jargon.
- Every rationale must cite real data from the research cards provided.
- Do NOT include instruments not in the provided research cards.
- Prefer instruments with confirmed sentiment signals over unconfirmed.
- Include evidence_urls where available (from the research card evidence).
- Keep it concise — quality over quantity.
- Avoid repetition across explanation, thesis, and rationales.
- Prefer short, information-dense sentences over long paragraphs.
"""


ProgressFn = Callable[[str], None] | None


def _notify(cb: ProgressFn, msg: str):
    if cb:
        try:
            cb(msg)
        except Exception:
            pass


def run(
    profile: ClientProfile,
    evidence: EvidencePack,
    halal_screen: HalalScreenPack,
    currency: str = "AED",
    progress_callback: ProgressFn = None,
) -> tuple[PortfolioProposal, CheckResult]:
    """
    Build portfolio via LLM + validate with deterministic checker.
    Falls back to heuristic if LLM output violates constraints.
    """
    halal_only = profile.constraints.halal_only

    # ── Prepare available instruments ──
    available = evidence.instruments
    if halal_only:
        available = halal_screen.filter_instruments(available)
        if not available:
            logger.warning("No halal-eligible instruments available; using full universe with halal flag")
            available = evidence.instruments

    # ── Build LLM prompt ──
    # Use research cards if available (new pipeline), else fall back to raw instruments
    if evidence.research_cards:
        instrument_context = _format_research_cards(evidence.research_cards, halal_screen)
    else:
        instrument_context = _format_instruments(available, halal_screen)

    regime_text = _format_regime(evidence)
    profile_text = _format_profile(profile)

    # News headlines for sentiment context
    headlines_text = ""
    if evidence.news_headlines:
        headlines_text = "RECENT NEWS HEADLINES:\n" + "\n".join(
            f"  • {h}" for h in evidence.news_headlines[:10]
        ) + "\n\n"

    # Sentiment summary
    sentiment_text = ""
    if evidence.social_digest and evidence.social_digest.items:
        sentiment_text = "RETAIL SENTIMENT (Reddit/WSB via ApeWisdom):\n" + "\n".join(
            f"  • {s.ticker}: {s.mentions} mentions, {s.upvotes} upvotes (rank #{s.rank})"
            for s in evidence.social_digest.items[:10]
        ) + "\n\n"

    user_msg = (
        f"CLIENT PROFILE:\n{profile_text}\n\n"
        f"CONSTRAINTS:\n"
        f"  risk_band: {profile.constraints.risk_band.value}\n"
        f"  max_equity_pct: {profile.constraints.max_equity_pct}%\n"
        f"  min_cash_pct: {profile.constraints.min_cash_pct}%\n"
        f"  max_single_etf_pct: {profile.constraints.max_single_etf_pct}%\n"
        f"  halal_only: {halal_only}\n\n"
        f"MARKET REGIME:\n{regime_text}\n\n"
        f"{headlines_text}"
        f"{sentiment_text}"
        f"AVAILABLE INSTRUMENTS (RESEARCH CARDS):\n{instrument_context}\n\n"
        f"Investable amount: {profile.investable_surplus:.2f} {currency} {profile.user_prompt or ''}\n\n"
        f"IMPORTANT: All monetary amounts in the profile are in {currency}. Express amounts in {currency}.\n\n"
        f"Build the portfolio. Output JSON only."
    )

    # ── LLM call ──
    _notify(progress_callback, "Generating portfolio allocation with AI...")
    proposal: PortfolioProposal | None = None
    checks: CheckResult = CheckResult(passed=False, violations=["LLM call not attempted"])

    try:
        parsed = llm_client.complete_json(
            system=BUILDER_SYSTEM_PROMPT,
            user=user_msg,
            temperature=0.3,
            max_tokens=4096,
        )
        proposal = _parse_proposal(parsed, profile, available, halal_screen)
        checks = validate_constraints(proposal.allocations, profile.constraints)

        if not checks.passed:
            logger.warning(
                "LLM proposal violated constraints: %s. Attempting auto-fix.",
                checks.violations,
            )
            _notify(progress_callback, "Adjusting allocations to satisfy constraints...")
            proposal = _auto_fix(proposal, profile.constraints, available, halal_screen)
            checks = validate_constraints(proposal.allocations, profile.constraints)

    except Exception as exc:
        logger.warning("Portfolio Builder LLM failed: %s. Using heuristic.", exc)

    # ── Fallback to heuristic if still failing ──
    if proposal is None or not checks.passed:
        logger.info("Falling back to heuristic model portfolio.")
        _notify(progress_callback, "Using model portfolio heuristic...")
        proposal = _heuristic_portfolio(profile, available, halal_screen)
        checks = validate_constraints(proposal.allocations, profile.constraints)

    # ── Compute risk metrics ──
    proposal.risk_metrics = estimate_portfolio_metrics(proposal.allocations)
    proposal.total_invested = profile.investable_surplus

    # Fill amounts from weights
    for alloc in proposal.allocations:
        alloc.amount = round(profile.investable_surplus * alloc.weight_pct / 100, 2)
        if not alloc.expected_return:
            alloc.expected_return = expected_return_for_class(alloc.asset_class)

    # Expected annual return
    total_w = sum(a.weight_pct for a in proposal.allocations) or 1
    proposal.expected_annual_return = round(
        sum(a.expected_return * a.weight_pct / total_w for a in proposal.allocations), 4
    )

    return proposal, checks


# ── Helpers ────────────────────────────────────────────────────────────

def _format_research_cards(cards: list[ResearchCard], screen: HalalScreenPack) -> str:
    """Format research cards for LLM context."""
    eligible_tickers = screen.eligible_tickers()
    lines: list[str] = []

    for card in cards:
        halal_tag = "✅ halal" if card.ticker in eligible_tickers else "❓ unknown"

        parts = [f"\n  === {card.ticker} | {card.name} | {card.asset_class} ==="]
        parts.append(f"  Type: {card.instrument_type.value} | Region: {card.region} | {halal_tag}")

        if card.aum_or_mcap:
            parts.append(f"  Size: {card.aum_or_mcap}")
        if card.expense_ratio is not None:
            parts.append(f"  Expense ratio: {card.expense_ratio}")
        parts.append(f"  Liquidity: {card.liquidity_note}")

        # Performance
        perf_parts = []
        if card.ytd_return is not None:
            perf_parts.append(f"YTD={card.ytd_return*100:+.1f}%")
        if card.return_3y is not None:
            perf_parts.append(f"3yr={card.return_3y*100:+.1f}%/yr")
        if card.return_5y is not None:
            perf_parts.append(f"5yr={card.return_5y*100:+.1f}%/yr")
        if card.volatility_1y is not None:
            perf_parts.append(f"Vol1Y={card.volatility_1y*100:.1f}%")
        if card.dividend_yield is not None:
            perf_parts.append(f"Yield={card.dividend_yield*100:.2f}%")
        if perf_parts:
            parts.append(f"  Performance: {' | '.join(perf_parts)}")

        if card.top_holdings:
            parts.append(f"  Top holdings: {', '.join(card.top_holdings[:5])}")
        if card.sector_focus:
            parts.append(f"  Sector: {card.sector_focus}")

        # Catalysts & risks
        if card.catalysts:
            parts.append(f"  Catalysts: {'; '.join(card.catalysts[:3])}")
        if card.risks:
            parts.append(f"  Risks: {'; '.join(card.risks[:3])}")

        # Sentiment
        if card.sentiment_signals:
            sig_text = ", ".join(
                f"{s.ticker}:{s.mentions}mentions[{s.gating_status.value}]"
                for s in card.sentiment_signals[:3]
            )
            parts.append(f"  Sentiment: {sig_text} (gating: {card.sentiment_gating.value})")

        # Evidence
        if card.evidence_items:
            ev_text = "; ".join(
                f"{e.title[:60]} ({e.url})" for e in card.evidence_items[:3]
            )
            parts.append(f"  Evidence: {ev_text}")

        lines.append("\n".join(parts))

    return "\n".join(lines)


def _format_instruments(instruments: list[InstrumentCandidate], screen: HalalScreenPack) -> str:
    """Format instruments for LLM context (fallback when no research cards)."""
    eligible_tickers = screen.eligible_tickers()
    lines: list[str] = []
    for inst in instruments:
        halal_tag = "✅ halal" if inst.ticker in eligible_tickers else "❓ unknown"
        parts = [
            f"  {inst.ticker:6s} | {inst.name:45s} | {inst.asset_class:12s}",
            f"region={inst.region:5s}",
            f"ER={inst.expense_ratio or 'N/A'}",
        ]
        if inst.aum_billion:
            parts.append(f"AUM=${inst.aum_billion}B")
        if inst.ytd_return is not None:
            parts.append(f"YTD={inst.ytd_return*100:+.1f}%")
        if inst.return_3y is not None:
            parts.append(f"3yr={inst.return_3y*100:+.1f}%/yr")
        if inst.return_5y is not None:
            parts.append(f"5yr={inst.return_5y*100:+.1f}%/yr")
        if inst.volatility_1y is not None:
            parts.append(f"Vol1Y={inst.volatility_1y*100:.1f}%")
        if inst.dividend_yield is not None:
            parts.append(f"Yield={inst.dividend_yield*100:.2f}%")
        if inst.pe_ratio is not None:
            parts.append(f"PE={inst.pe_ratio:.1f}")
        if inst.fund_family:
            parts.append(f"Family={inst.fund_family}")
        if inst.top_holdings:
            parts.append(f"Top: {', '.join(inst.top_holdings[:3])}")
        parts.append(halal_tag)
        lines.append(" | ".join(parts))
    return "\n".join(lines)


def _format_regime(evidence: EvidencePack) -> str:
    r = evidence.regime
    return (
        f"  Summary: {r.summary}\n"
        f"  Rates: {r.rate_direction}, Inflation: {r.inflation_trend}, "
        f"Equity: {r.equity_sentiment}, Recession risk: {r.recession_probability}"
    )


def _format_profile(profile: ClientProfile) -> str:
    return (
        f"  Goal: {profile.goal.value}, Horizon: {profile.horizon_years}y, "
        f"Age: {profile.age}, Income: {profile.income}\n"
        f"  Surplus: {profile.investable_surplus}, "
        f"Monthly contribution: {profile.monthly_contribution}\n"
        f"  Drawdown comfort: {profile.drawdown_comfort_pct}%, "
        f"Liquidity: {profile.liquidity_needs}"
    )


def _parse_proposal(
    raw: dict[str, Any],
    profile: ClientProfile,
    available: list[InstrumentCandidate],
    screen: HalalScreenPack,
) -> PortfolioProposal:
    """Parse LLM JSON into a PortfolioProposal."""
    available_tickers = {i.ticker for i in available}
    eligible_tickers = screen.eligible_tickers()
    halal_only = profile.constraints.halal_only

    allocations: list[Allocation] = []
    for row in raw.get("allocations", []):
        ticker = str(row.get("ticker", "")).strip().upper()
        if not ticker or ticker not in available_tickers:
            continue
        is_halal = ticker in eligible_tickers
        if halal_only and not is_halal:
            continue
        allocations.append(Allocation(
            ticker=ticker,
            asset_name=row.get("asset_name", ticker),
            asset_class=row.get("asset_class", "equity_etf"),
            weight_pct=float(row.get("weight_pct", 0)),
            is_halal=is_halal,
            rationale=row.get("rationale", ""),
            role=row.get("role", ""),
            evidence_urls=row.get("evidence_urls", []),
        ))

    return PortfolioProposal(
        allocations=allocations,
        explanation=raw.get("explanation", ""),
        investment_thesis=raw.get("investment_thesis", ""),
        diversification_rationale=raw.get("diversification_rationale", ""),
        key_risks=raw.get("key_risks", []),
        what_would_change=raw.get("what_would_change", ""),
        market_sentiment=raw.get("market_sentiment", []),
        further_research=raw.get("further_research", []),
        rebalance_rule=RebalanceRule(),
    )


def _auto_fix(
    proposal: PortfolioProposal,
    constraints,
    available: list[InstrumentCandidate],
    screen: HalalScreenPack,
) -> PortfolioProposal:
    """Try to fix weight violations by renormalizing."""
    allocs = proposal.allocations
    if not allocs:
        return proposal

    # Renormalize to 100%
    total = sum(a.weight_pct for a in allocs)
    if total > 0:
        for a in allocs:
            a.weight_pct = round(a.weight_pct / total * 100, 1)

    # Cap single ETF
    for a in allocs:
        if a.weight_pct > constraints.max_single_etf_pct:
            excess = a.weight_pct - constraints.max_single_etf_pct
            a.weight_pct = constraints.max_single_etf_pct
            others = [x for x in allocs if x.ticker != a.ticker]
            if others:
                per = excess / len(others)
                for o in others:
                    o.weight_pct = round(o.weight_pct + per, 1)

    return proposal


def _heuristic_portfolio(
    profile: ClientProfile,
    available: list[InstrumentCandidate],
    screen: HalalScreenPack,
) -> PortfolioProposal:
    """
    Deterministic model portfolio by risk band.
    No LLM — pure heuristic, but with meaningful reasoning.
    """
    band = profile.constraints.risk_band
    halal_only = profile.constraints.halal_only
    eligible = screen.eligible_tickers()

    # Define target allocations per class
    templates = {
        RiskBand.conservative: {"equity_etf": 20, "bond_etf": 35, "gold": 10, "cash": 20, "reit": 5, "commodity": 5, "sukuk": 5},
        RiskBand.moderate:     {"equity_etf": 40, "bond_etf": 20, "gold": 10, "cash": 10, "reit": 10, "commodity": 5, "sukuk": 5},
        RiskBand.aggressive:   {"equity_etf": 55, "bond_etf": 10, "gold": 10, "cash": 5, "reit": 10, "commodity": 10},
    }
    template = templates.get(band, templates[RiskBand.moderate])

    # Role mapping for asset classes
    role_map = {
        "equity_etf": "growth",
        "bond_etf": "stability",
        "gold": "hedge",
        "cash": "liquidity",
        "reit": "income",
        "commodity": "hedge",
        "sukuk": "income",
        "stock": "growth",
    }

    # Pick best instrument per class
    by_class: dict[str, list[InstrumentCandidate]] = {}
    for inst in available:
        if halal_only and inst.ticker not in eligible:
            continue
        by_class.setdefault(inst.asset_class, []).append(inst)

    allocations: list[Allocation] = []
    for cls, target_pct in template.items():
        candidates = by_class.get(cls, [])
        if not candidates:
            if cls == "bond_etf" and halal_only:
                candidates = by_class.get("sukuk", [])
            if not candidates:
                continue
        # Pick lowest expense ratio
        pick = min(candidates, key=lambda x: x.expense_ratio or 999)

        # Build a meaningful rationale
        er_str = f"{pick.expense_ratio:.4f}" if pick.expense_ratio else "N/A"
        aum_str = f"${pick.aum_billion:.1f}B" if pick.aum_billion else "undisclosed"
        ytd_str = f"{pick.ytd_return*100:+.1f}%" if pick.ytd_return is not None else "N/A"
        vol_str = f"{pick.volatility_1y*100:.1f}%" if pick.volatility_1y is not None else "N/A"
        holdings_str = ", ".join(pick.top_holdings[:3]) if pick.top_holdings else "N/A"
        role = role_map.get(cls, "diversifier")

        rationale_parts = [
            f"{pick.name} ({pick.ticker}) was selected as the {role} component of this portfolio.",
            f"With an expense ratio of {er_str} and AUM of {aum_str}, it offers cost-efficient access to the {cls.replace('_', ' ')} space.",
        ]
        if pick.ytd_return is not None:
            rationale_parts.append(f"Its YTD return of {ytd_str} with {vol_str} annualized volatility aligns with a {band.value} risk tolerance.")
        if pick.top_holdings:
            rationale_parts.append(f"Top holdings ({holdings_str}) provide broad sector exposure without excessive concentration.")
        rationale_parts.append(f"At {target_pct}% weight, this allocation serves as the portfolio's {role} anchor within the {band.value} framework.")

        allocations.append(Allocation(
            ticker=pick.ticker,
            asset_name=pick.name,
            asset_class=pick.asset_class,
            weight_pct=float(target_pct),
            is_halal=pick.ticker in eligible,
            rationale=" ".join(rationale_parts),
            role=role,
        ))

    # Normalize to 100%
    total = sum(a.weight_pct for a in allocations) or 1
    for a in allocations:
        a.weight_pct = round(a.weight_pct / total * 100, 1)

    # Build heuristic thesis
    class_names = [f"{a.weight_pct:.0f}% {a.asset_class.replace('_', ' ')}" for a in allocations]
    thesis = (
        f"This is a {band.value} model portfolio designed for a {profile.horizon_years}-year "
        f"investment horizon with a {profile.goal.value} objective. "
        f"The allocation splits across {', '.join(class_names)}. "
        f"Instruments were selected for lowest expense ratios within each asset class "
        f"to minimize cost drag over the investment period. "
        f"The equity component targets long-term capital appreciation, "
        f"bonds and cash provide stability and liquidity, "
        f"while gold and commodities serve as inflation hedges. "
        f"This is a heuristic allocation based on modern portfolio theory principles — "
        f"a full AI-driven analysis would further optimize for current market conditions."
    )

    diversification = (
        f"The portfolio spans {len(allocations)} asset classes to reduce "
        f"single-factor risk. Equities and bonds have historically low correlation, "
        f"meaning bond positions cushion equity drawdowns. Gold typically rallies "
        f"during equity stress and inflation spikes. Cash provides immediate "
        f"liquidity for rebalancing or unexpected needs."
    )

    return PortfolioProposal(
        allocations=allocations,
        explanation=f"Heuristic {band.value} model portfolio for a {profile.goal.value} "
                    f"investor with {profile.horizon_years}-year horizon. Instruments chosen "
                    f"for lowest cost and broad diversification across {len(allocations)} asset classes.",
        investment_thesis=thesis,
        diversification_rationale=diversification,
        key_risks=[
            "Heuristic allocation is not optimized for current market regime — rate changes or recession signals may warrant different weights",
            "Equal-weight-per-class approach ignores relative valuations and momentum",
            f"{'Halal screening limits the investable universe, potentially reducing diversification' if halal_only else 'No halal screening applied — some holdings may not comply with Shariah principles'}",
        ],
        what_would_change=(
            "If market regime data becomes available, equity weights should be "
            "adjusted based on recession probability and rate direction. "
            "A rising-rate environment would favor shorter-duration bonds, "
            "while a risk-off signal would increase gold and cash allocations."
        ),
        rebalance_rule=RebalanceRule(),
    )
