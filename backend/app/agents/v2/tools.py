"""
Deterministic tools for the agent pipeline.

These are pure functions — no LLM calls.  They fetch data, compute
metrics, validate constraints, apply halal screening rules, and
collect news / sentiment signals.
"""

from __future__ import annotations

import logging
import math
import re
from datetime import datetime, timezone
from typing import Any

import httpx

from app.agents.v2 import cache as _cache
from app.agents.v2.brave_client import BraveClient, CACHE_TTL_NEWS
from app.agents.v2.schemas import (
    Allocation,
    CheckResult,
    ClientProfile,
    Constraints,
    CredibilityTier,
    EvidenceItem,
    GatingStatus,
    GoalType,
    HalalEligibility,
    HalalScreenPack,
    HalalScreenResult,
    InstrumentCandidate,
    InstrumentFact,          # backward-compat alias
    NewsCategory,
    NewsDigest,
    NewsItem,
    ResearchCard,
    RiskBand,
    RiskMetrics,
    SentimentItem,
    SentimentPack,
)

logger = logging.getLogger(__name__)

# ═══════════════════════════════════════════════════════════════════════
# 1.  Risk-questionnaire scoring  (deterministic)
# ═══════════════════════════════════════════════════════════════════════

def score_risk(
    *,
    age: int = 28,
    income: float = 0,
    goal: str = "growth",
    horizon: int = 5,
    drawdown_comfort: float = 15,
    quiz_answers: list[int] | None = None,
) -> RiskBand:
    """
    Return a RiskBand from user inputs.  Pure deterministic mapping.
    """
    score = 0.0

    # Age factor (younger → more aggressive)
    if age < 30:
        score += 2
    elif age < 45:
        score += 1
    else:
        score -= 1

    # Horizon
    if horizon >= 10:
        score += 2
    elif horizon >= 5:
        score += 1

    # Goal
    goal_map = {"growth": 2, "income": 0, "preservation": -2}
    score += goal_map.get(goal, 0)

    # Drawdown comfort
    if drawdown_comfort >= 25:
        score += 2
    elif drawdown_comfort >= 15:
        score += 1
    else:
        score -= 1

    # Quiz answers (each 1-5, 5 questions)
    if quiz_answers:
        avg = sum(quiz_answers) / len(quiz_answers)
        score += (avg - 3) * 1.5  # center at 3

    if score >= 3:
        return RiskBand.aggressive
    if score >= 0:
        return RiskBand.moderate
    return RiskBand.conservative


def build_constraints(band: RiskBand, halal_only: bool = False) -> Constraints:
    """Deterministic constraint defaults per risk band."""
    presets = {
        RiskBand.conservative: Constraints(
            risk_band=band, max_equity_pct=30, min_cash_pct=15,
            max_single_etf_pct=30, halal_only=halal_only,
        ),
        RiskBand.moderate: Constraints(
            risk_band=band, max_equity_pct=60, min_cash_pct=5,
            max_single_etf_pct=35, halal_only=halal_only,
        ),
        RiskBand.aggressive: Constraints(
            risk_band=band, max_equity_pct=80, min_cash_pct=0,
            max_single_etf_pct=40, halal_only=halal_only,
        ),
    }
    return presets.get(band, presets[RiskBand.moderate])


# ═══════════════════════════════════════════════════════════════════════
# 2.  Instrument enrichment (yfinance)
# ═══════════════════════════════════════════════════════════════════════

_HTTP_TIMEOUT = 10


def fetch_yfinance_data(ticker: str) -> dict[str, Any]:
    """
    Fetch rich instrument data from Yahoo Finance via yfinance.

    Returns: {close, aum_billion, ytd_return, return_3y, return_5y,
              volatility_1y, dividend_yield, pe_ratio, top_holdings,
              category, fund_family}
    """
    try:
        import yfinance as yf
        t = yf.Ticker(ticker)
        info = t.info or {}

        close = info.get("previousClose") or info.get("regularMarketPrice")

        total_assets = info.get("totalAssets")
        aum_b = round(total_assets / 1e9, 2) if total_assets else None

        ytd = info.get("ytdReturn")
        ret_3y = info.get("threeYearAverageReturn")
        ret_5y = info.get("fiveYearAverageReturn")

        beta = info.get("beta3Year")
        vol_1y = round(beta * 0.16, 4) if beta else None

        div_yield = info.get("trailingAnnualDividendYield")
        pe = info.get("trailingPE")

        category = info.get("category", "")
        fund_family = info.get("fundFamily", "")

        holdings: list[str] = []
        try:
            top_h = t.funds_data.top_holdings
            if top_h is not None and not top_h.empty:
                holdings = [str(name) for name in top_h.index[:5]]
        except Exception:
            pass

        return {
            "close": close,
            "aum_billion": aum_b,
            "ytd_return": round(ytd, 4) if ytd else None,
            "return_3y": round(ret_3y, 4) if ret_3y else None,
            "return_5y": round(ret_5y, 4) if ret_5y else None,
            "volatility_1y": vol_1y,
            "dividend_yield": round(div_yield, 4) if div_yield else None,
            "pe_ratio": round(pe, 1) if pe else None,
            "category": category,
            "fund_family": fund_family,
            "top_holdings": holdings,
        }
    except Exception as exc:
        logger.debug("yfinance fetch failed for %s: %s", ticker, exc)
        return {}


def enrich_instruments(instruments: list[InstrumentCandidate]) -> list[InstrumentCandidate]:
    """
    Enrich instruments with real financial data from Yahoo Finance.
    Instruments that already have is_verified=True are skipped
    (universe_builder already enriched them).
    """
    for inst in instruments:
        if inst.is_verified and inst.close_price:
            continue  # Already enriched by universe_builder
        data = fetch_yfinance_data(inst.ticker)
        if not data:
            continue
        if data.get("aum_billion"):
            inst.aum_billion = data["aum_billion"]
        if data.get("ytd_return") is not None:
            inst.ytd_return = data["ytd_return"]
        if data.get("return_3y") is not None:
            inst.return_3y = data["return_3y"]
        if data.get("return_5y") is not None:
            inst.return_5y = data["return_5y"]
        if data.get("volatility_1y") is not None:
            inst.volatility_1y = data["volatility_1y"]
        if data.get("dividend_yield") is not None:
            inst.dividend_yield = data["dividend_yield"]
        if data.get("pe_ratio") is not None:
            inst.pe_ratio = data["pe_ratio"]
        if data.get("category"):
            inst.category = data["category"]
        if data.get("fund_family"):
            inst.fund_family = data["fund_family"]
        if data.get("top_holdings"):
            inst.top_holdings = data["top_holdings"]
        if data.get("close"):
            inst.close_price = data["close"]
        inst.source = f"yfinance:{data.get('fund_family', '')}:{data.get('category', '')}"
    return instruments


# ═══════════════════════════════════════════════════════════════════════
# 3.  News & sentiment tools
# ═══════════════════════════════════════════════════════════════════════

# ── News categories by keyword matching ──
_CAT_KEYWORDS: dict[NewsCategory, list[str]] = {
    NewsCategory.geopolitics: [
        "war", "conflict", "sanction", "tariff", "geopolit", "military",
        "invasion", "missile", "nato", "nuclear", "treaty", "cease",
    ],
    NewsCategory.macro: [
        "fed", "interest rate", "inflation", "gdp", "employment", "jobs",
        "recession", "monetary", "fiscal", "central bank", "cpi", "pce",
        "fomc", "yield curve",
    ],
    NewsCategory.earnings: [
        "earnings", "revenue", "profit", "eps", "quarterly", "beat",
        "miss", "guidance", "outlook",
    ],
    NewsCategory.mergers_and_acquisitions: [
        "merger", "acquisition", "takeover", "buyout", "deal",
    ],
    NewsCategory.regulation: [
        "regulat", "sec", "fda", "antitrust", "compliance", "ban",
        "legislation", "law", "policy",
    ],
    NewsCategory.supply_chain: [
        "supply chain", "shipping", "shortage", "semiconductor chip",
        "logistics", "port", "container",
    ],
    NewsCategory.deals_partnerships: [
        "partnership", "joint venture", "contract", "agreement", "launch",
    ],
}

_TIER1_DOMAINS = {
    "reuters.com", "bloomberg.com", "wsj.com", "ft.com", "sec.gov",
    "federalreserve.gov",
}
_TIER2_DOMAINS = {
    "cnbc.com", "finance.yahoo.com", "marketwatch.com", "barrons.com",
    "seekingalpha.com", "morningstar.com", "investing.com",
}


def _classify_news_category(text: str) -> NewsCategory:
    """Classify a news item by keyword matching."""
    lower = text.lower()
    for cat, keywords in _CAT_KEYWORDS.items():
        if any(kw in lower for kw in keywords):
            return cat
    return NewsCategory.other


def _credibility_from_url(url: str) -> CredibilityTier:
    """Determine source credibility tier from URL."""
    lower = url.lower()
    if any(d in lower for d in _TIER1_DOMAINS):
        return CredibilityTier.tier1
    if any(d in lower for d in _TIER2_DOMAINS):
        return CredibilityTier.tier2
    return CredibilityTier.tier3


def fetch_news_bundle(
    brave: BraveClient,
    queries: list[str] | None = None,
) -> NewsDigest:
    """
    Fetch categorised news via Brave Search.

    Default queries cover macro, geopolitics, and sector news.
    """
    if queries is None:
        queries = [
            "stock market economy interest rate inflation outlook this week",
            "geopolitics war sanctions tariffs trade impact markets",
            "S&P 500 Nasdaq earnings tech sector performance",
            "emerging markets gold commodities oil ETF analysis",
        ]

    all_results = brave.search_batched(queries, count=6, freshness="pw", cache_ns="news_bundle")

    digest = NewsDigest()
    seen_titles: set[str] = set()

    for r in all_results:
        title = r.get("title", "").strip()
        if not title or title in seen_titles:
            continue
        seen_titles.add(title)

        full_text = f"{title} {r.get('snippet', '')}"
        cat = _classify_news_category(full_text)
        cred = _credibility_from_url(r.get("url", ""))

        item = NewsItem(
            title=title,
            snippet=r.get("snippet", ""),
            url=r.get("url", ""),
            date=r.get("date", ""),
            category=cat,
            credibility=cred,
        )

        # Route to appropriate digest bucket
        if cat == NewsCategory.geopolitics:
            digest.geopolitics.append(item)
        elif cat == NewsCategory.macro:
            digest.macro.append(item)
        elif cat == NewsCategory.earnings:
            digest.earnings.append(item)
        elif cat == NewsCategory.mergers_and_acquisitions:
            digest.mergers_and_acquisitions.append(item)
        elif cat == NewsCategory.regulation:
            digest.regulation.append(item)
        elif cat == NewsCategory.supply_chain:
            digest.supply_chain.append(item)
        elif cat == NewsCategory.deals_partnerships:
            digest.deals_partnerships.append(item)
        else:
            digest.other.append(item)

    return digest


def fetch_apewisdom_trending(
    limit: int = 25,
    cache_ttl: int = 1800,
) -> SentimentPack:
    """
    Fetch trending tickers from ApeWisdom (free, no auth).
    Captures Reddit/WSB-style retail sentiment.

    Endpoint: https://apewisdom.io/api/v1.0/filter/all-stocks/page/1
    """
    cache_key = _cache.cache_key("apewisdom", "trending", str(limit))
    cached = _cache.get("apewisdom", cache_key, ttl_seconds=cache_ttl)
    if cached is not None:
        return SentimentPack(**cached)

    items: list[SentimentItem] = []
    try:
        resp = httpx.get(
            "https://apewisdom.io/api/v1.0/filter/all-stocks/page/1",
            timeout=_HTTP_TIMEOUT,
        )
        resp.raise_for_status()
        data = resp.json()

        for entry in (data.get("results") or [])[:limit]:
            items.append(SentimentItem(
                ticker=entry.get("ticker", ""),
                name=entry.get("name", ""),
                mentions=entry.get("mentions", 0),
                upvotes=entry.get("upvotes", 0),
                rank=entry.get("rank", 0),
                mentions_24h_ago=entry.get("mentions_24h_ago", 0),
                source="apewisdom",
            ))

    except Exception as exc:
        logger.debug("ApeWisdom fetch failed: %s", exc)

    pack = SentimentPack(
        items=items,
        source="apewisdom",
        fetched_at=datetime.now(timezone.utc).isoformat(),
    )
    _cache.put("apewisdom", cache_key, pack.model_dump())
    return pack


def fetch_social_sentiment_brave(
    brave: BraveClient,
    tickers: list[str],
    max_queries: int = 3,
) -> list[SentimentItem]:
    """
    Lightweight social sentiment via Brave Search (Reddit/WSB mentions).
    Groups tickers to minimise query count.
    """
    if not tickers:
        return []

    items: list[SentimentItem] = []
    batch_size = 4
    queries_used = 0
    for i in range(0, len(tickers), batch_size):
        if queries_used >= max_queries:
            break
        batch = tickers[i:i + batch_size]
        ticker_str = " OR ".join(batch)
        query = f"site:reddit.com {ticker_str} stock investment opinion"
        results = brave.search(query, count=5, freshness="pm", cache_ns="social_sentiment")
        queries_used += 1

        mentions: dict[str, int] = {t: 0 for t in batch}
        for r in results:
            text = f"{r.get('title', '')} {r.get('snippet', '')}".upper()
            for t in batch:
                if t in text:
                    mentions[t] += 1

        for t in batch:
            if mentions[t] > 0:
                items.append(SentimentItem(
                    ticker=t,
                    mentions=mentions[t],
                    source="brave_reddit",
                    gating_status=GatingStatus.unconfirmed,
                ))

    return items


def apply_gating_policy(
    sentiment_items: list[SentimentItem],
    news_items: list[NewsItem],
) -> list[SentimentItem]:
    """
    Signal gating: sentiment/news cannot be sole justification.

    Confirms a sentiment signal only if:
      - Multiple sources mention it (tier1/tier2 news + social)
      - OR mentions > threshold AND upvotes > threshold
    """
    news_tickers: set[str] = set()
    for ni in news_items:
        for t in ni.related_tickers:
            if ni.credibility in (CredibilityTier.tier1, CredibilityTier.tier2):
                news_tickers.add(t.upper())

    for si in sentiment_items:
        ticker = si.ticker.upper()
        if ticker in news_tickers:
            si.gating_status = GatingStatus.confirmed
        elif si.mentions >= 10 and si.upvotes >= 50:
            si.gating_status = GatingStatus.confirmed
        elif si.mentions >= 3:
            si.gating_status = GatingStatus.unconfirmed
        else:
            si.gating_status = GatingStatus.ignore

    return sentiment_items


def build_research_card(
    candidate: InstrumentCandidate,
    news_items: list[NewsItem],
    sentiment_items: list[SentimentItem],
) -> ResearchCard:
    """Build a ResearchCard for a single instrument."""
    evidence: list[EvidenceItem] = []
    catalysts: list[str] = []
    risks: list[str] = []
    relevant_sentiment: list[SentimentItem] = []

    ticker_upper = candidate.ticker.upper()

    for ni in news_items:
        text = f"{ni.title} {ni.snippet}".upper()
        if ticker_upper in text or (candidate.sector and candidate.sector.upper() in text):
            evidence.append(EvidenceItem(
                url=ni.url,
                title=ni.title,
                snippet=ni.snippet,
                published_at=ni.date,
                source_type="news",
                credibility_tier=ni.credibility,
                category=ni.category,
            ))
            if ni.category in (NewsCategory.geopolitics, NewsCategory.supply_chain):
                risks.append(f"[{ni.category.value}] {ni.title}")
            elif ni.category == NewsCategory.earnings:
                catalysts.append(f"[Earnings] {ni.title}")
            elif ni.category == NewsCategory.regulation:
                risks.append(f"[Regulation] {ni.title}")
            else:
                catalysts.append(f"[{ni.category.value}] {ni.title}")

    for si in sentiment_items:
        if si.ticker.upper() == ticker_upper:
            relevant_sentiment.append(si)

    sentiment_gating = GatingStatus.ignore
    if relevant_sentiment:
        if any(s.gating_status == GatingStatus.confirmed for s in relevant_sentiment):
            sentiment_gating = GatingStatus.confirmed
        elif any(s.gating_status == GatingStatus.unconfirmed for s in relevant_sentiment):
            sentiment_gating = GatingStatus.unconfirmed

    aum_str = ""
    if candidate.aum_billion:
        aum_str = f"${candidate.aum_billion:.1f}B AUM"
    elif candidate.market_cap_billion:
        aum_str = f"${candidate.market_cap_billion:.1f}B market cap"

    vol = candidate.avg_volume or 0
    if vol > 5_000_000:
        liq = f"High liquidity, {vol/1e6:.1f}M avg daily volume"
    elif vol > 500_000:
        liq = f"Moderate liquidity, {vol/1e6:.1f}M avg daily volume"
    else:
        liq = f"Lower liquidity, {vol:,.0f} avg daily volume"

    return ResearchCard(
        ticker=candidate.ticker,
        name=candidate.name,
        asset_class=candidate.asset_class,
        instrument_type=candidate.instrument_type,
        aum_or_mcap=aum_str,
        expense_ratio=candidate.expense_ratio,
        liquidity_note=liq,
        top_holdings=candidate.top_holdings,
        sector_focus=candidate.sector,
        region=candidate.region,
        ytd_return=candidate.ytd_return,
        return_3y=candidate.return_3y,
        return_5y=candidate.return_5y,
        volatility_1y=candidate.volatility_1y,
        dividend_yield=candidate.dividend_yield,
        catalysts=catalysts[:5],
        risks=risks[:5],
        sentiment_signals=relevant_sentiment,
        sentiment_gating=sentiment_gating,
        evidence_items=evidence[:8],
        data_fetched_at=candidate.fetched_at,
    )


# ═══════════════════════════════════════════════════════════════════════
# 4.  Halal screening  (deterministic rules engine)
# ═══════════════════════════════════════════════════════════════════════

# Known Shariah-certified ETFs / funds (manually maintained)
HALAL_CERTIFIED: set[str] = {"HLAL", "SPUS", "UMMA", "SPSK", "SPRE", "APTS"}

# Business-activity screen: instruments whose name/sector imply haram activity
_HARAM_NAME_KEYWORDS = [
    "alcohol", "beer", "wine", "spirit", "casino", "gambling",
    "tobacco", "cannabis", "marijuana", "weed",
]


def screen_halal(instruments: list[InstrumentCandidate]) -> HalalScreenPack:
    """
    Deterministic halal screening.
    - If ticker is in HALAL_CERTIFIED → eligible
    - If name contains haram keywords → ineligible
    - Gold / cash / treasury → eligible (physical commodities, no interest issue for gold)
    - Everything else → unknown (needs manual review)
    """
    results: list[HalalScreenResult] = []
    for inst in instruments:
        ticker = inst.ticker.upper()

        # Certified list
        if ticker in HALAL_CERTIFIED:
            results.append(HalalScreenResult(
                ticker=ticker, eligibility=HalalEligibility.eligible,
                reason="Listed in Shariah-certified ETF registry",
            ))
            continue

        # Name-based exclusion
        name_lower = inst.name.lower()
        if any(kw in name_lower for kw in _HARAM_NAME_KEYWORDS):
            results.append(HalalScreenResult(
                ticker=ticker, eligibility=HalalEligibility.ineligible,
                reason="Business activity screen: name suggests haram sector",
            ))
            continue

        # Asset-class heuristics
        if inst.asset_class in ("gold", "commodity"):
            results.append(HalalScreenResult(
                ticker=ticker, eligibility=HalalEligibility.eligible,
                reason="Physical commodity — generally Shariah-compliant",
            ))
            continue

        if inst.asset_class == "reit":
            results.append(HalalScreenResult(
                ticker=ticker, eligibility=HalalEligibility.unknown,
                reason="REIT — needs screening for impermissible revenue (interest, alcohol tenants)",
            ))
            continue

        if inst.asset_class in ("cash", "bond_etf", "sukuk"):
            if inst.asset_class == "sukuk":
                results.append(HalalScreenResult(
                    ticker=ticker, eligibility=HalalEligibility.eligible,
                    reason="Sukuk instrument — Shariah-compliant by structure",
                ))
            else:
                results.append(HalalScreenResult(
                    ticker=ticker, eligibility=HalalEligibility.ineligible,
                    reason="Conventional interest-bearing instrument",
                ))
            continue

        # Default: unknown
        results.append(HalalScreenResult(
            ticker=ticker, eligibility=HalalEligibility.unknown,
            reason="Needs detailed financial-ratio screening (debt/interest thresholds)",
        ))

    return HalalScreenPack(results=results)


# ═══════════════════════════════════════════════════════════════════════
# 5.  Portfolio math  (lightweight numpy-free)
# ═══════════════════════════════════════════════════════════════════════

_VOLATILITY_PROXY: dict[str, float] = {
    "equity_etf": 0.18,
    "bond_etf":   0.06,
    "gold":       0.15,
    "commodity":  0.20,
    "reit":       0.20,
    "cash":       0.01,
    "sukuk":      0.04,
    "stock":      0.25,
}

_RETURN_PROXY: dict[str, float] = {
    "equity_etf": 0.08,
    "bond_etf":   0.04,
    "gold":       0.05,
    "commodity":  0.04,
    "reit":       0.07,
    "cash":       0.045,
    "sukuk":      0.035,
    "stock":      0.10,
}


def estimate_portfolio_metrics(allocations: list[Allocation]) -> RiskMetrics:
    """
    Lightweight portfolio risk estimate (no covariance matrix).
    Uses asset-class volatility proxies weighted by allocation.
    """
    if not allocations:
        return RiskMetrics()

    total_weight = sum(a.weight_pct for a in allocations) or 1.0
    weighted_vol_sq = 0.0
    max_weight = 0.0

    for a in allocations:
        w = a.weight_pct / total_weight
        vol = _VOLATILITY_PROXY.get(a.asset_class, 0.15)
        weighted_vol_sq += (w * vol) ** 2
        max_weight = max(max_weight, a.weight_pct)

    n = len(allocations) or 1
    avg_corr = 0.3
    portfolio_vol = math.sqrt(weighted_vol_sq * (1 + avg_corr * (n - 1)) / n)
    max_dd = min(portfolio_vol * 2.0, 0.60)

    return RiskMetrics(
        estimated_annual_volatility=round(portfolio_vol, 4),
        estimated_max_drawdown=round(max_dd, 4),
        concentration_top1_pct=round(max_weight, 1),
    )


def expected_return_for_class(asset_class: str) -> float:
    return _RETURN_PROXY.get(asset_class, 0.06)


# ═══════════════════════════════════════════════════════════════════════
# 6.  Constraint validator  (hard pass/fail)
# ═══════════════════════════════════════════════════════════════════════

def validate_constraints(
    allocations: list[Allocation],
    constraints: Constraints,
) -> CheckResult:
    """Check proposed allocations against hard constraints."""
    violations: list[str] = []

    total = sum(a.weight_pct for a in allocations) or 0
    if abs(total - 100.0) > 1.5:
        violations.append(f"Weights sum to {total:.1f}%, expected ~100%")

    equity_pct = sum(a.weight_pct for a in allocations if a.asset_class in ("equity_etf", "stock", "reit"))
    if equity_pct > constraints.max_equity_pct + 1:
        violations.append(
            f"Equity allocation {equity_pct:.1f}% exceeds max {constraints.max_equity_pct}%"
        )

    cash_pct = sum(a.weight_pct for a in allocations if a.asset_class in ("cash",))
    if cash_pct < constraints.min_cash_pct - 1:
        violations.append(
            f"Cash allocation {cash_pct:.1f}% below min {constraints.min_cash_pct}%"
        )

    for a in allocations:
        if a.weight_pct > constraints.max_single_etf_pct + 1:
            violations.append(
                f"{a.ticker} weight {a.weight_pct:.1f}% exceeds single-ETF max {constraints.max_single_etf_pct}%"
            )

    if constraints.halal_only:
        non_halal = [a.ticker for a in allocations if not a.is_halal]
        if non_halal:
            violations.append(f"Non-halal instruments in halal-only portfolio: {', '.join(non_halal)}")

    return CheckResult(passed=len(violations) == 0, violations=violations)
