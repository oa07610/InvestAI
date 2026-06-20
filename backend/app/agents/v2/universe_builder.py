"""
Dynamic Universe Builder — replaces the static 38-ticker seed list.

Strategy:
  1. Curated *category query templates* → batched Brave Search.
  2. Parse tickers from results + curated core list (best-of-breed).
  3. Validate each candidate via yfinance (tradeability: price, volume).
  4. Score & rank → emit InstrumentCandidate list.

The curated core list guarantees coverage even if Brave Search is
unavailable or exhausts its budget.  Dynamic discovery ADDS to it.
"""

from __future__ import annotations

import logging
import os
import re
from datetime import datetime, timezone
from typing import Any

from app.agents.v2.brave_client import BraveClient, CACHE_TTL_UNIVERSE
from app.agents.v2.schemas import (
    HalalEligibility,
    InstrumentCandidate,
    InstrumentType,
    UniverseConfig,
    UniverseSummary,
)

logger = logging.getLogger(__name__)

# Suppress noisy yfinance HTTP error logs (404s are expected during discovery)
logging.getLogger("yfinance").setLevel(logging.CRITICAL)
logging.getLogger("urllib3").setLevel(logging.WARNING)

# ═══════════════════════════════════════════════════════════════════════
# 1.  Curated core universe  (best-of-breed per category)
#
#     This guarantees minimum coverage even if Brave is unavailable.
#     Dynamic discovery adds on top of this.
# ═══════════════════════════════════════════════════════════════════════

_CORE: list[dict[str, Any]] = [
    # ── Core US equity ──
    {"t": "VTI",  "n": "Vanguard Total Stock Market ETF",        "ac": "equity_etf", "r": "US",     "er": 0.0003},
    {"t": "VOO",  "n": "Vanguard S&P 500 ETF",                  "ac": "equity_etf", "r": "US",     "er": 0.0003},
    {"t": "QQQ",  "n": "Invesco QQQ Trust (Nasdaq 100)",        "ac": "equity_etf", "r": "US",     "er": 0.0020},
    {"t": "SCHD", "n": "Schwab US Dividend Equity ETF",          "ac": "equity_etf", "r": "US",     "er": 0.0006},
    # ── US size / style ──
    {"t": "VB",   "n": "Vanguard Small-Cap ETF",                "ac": "equity_etf", "r": "US",     "er": 0.0005},
    {"t": "VUG",  "n": "Vanguard Growth ETF",                   "ac": "equity_etf", "r": "US",     "er": 0.0004},
    {"t": "VTV",  "n": "Vanguard Value ETF",                    "ac": "equity_etf", "r": "US",     "er": 0.0004},
    # ── US sectors ──
    {"t": "XLK",  "n": "Technology Select Sector SPDR",         "ac": "equity_etf", "r": "US",     "er": 0.0009, "sector": "Technology"},
    {"t": "XLV",  "n": "Health Care Select Sector SPDR",        "ac": "equity_etf", "r": "US",     "er": 0.0009, "sector": "Healthcare"},
    {"t": "XLE",  "n": "Energy Select Sector SPDR",             "ac": "equity_etf", "r": "US",     "er": 0.0009, "sector": "Energy"},
    {"t": "XLF",  "n": "Financial Select Sector SPDR",          "ac": "equity_etf", "r": "US",     "er": 0.0009, "sector": "Financials"},
    {"t": "XLI",  "n": "Industrial Select Sector SPDR",         "ac": "equity_etf", "r": "US",     "er": 0.0009, "sector": "Industrials"},
    {"t": "XLU",  "n": "Utilities Select Sector SPDR",          "ac": "equity_etf", "r": "US",     "er": 0.0009, "sector": "Utilities"},
    # ── Thematic / megatrend ──
    {"t": "ARKK", "n": "ARK Innovation ETF",                    "ac": "equity_etf", "r": "US",     "er": 0.0075, "sector": "Innovation"},
    {"t": "ICLN", "n": "iShares Global Clean Energy ETF",       "ac": "equity_etf", "r": "Global", "er": 0.0040, "sector": "Clean Energy"},
    {"t": "ITA",  "n": "iShares US Aerospace & Defense ETF",    "ac": "equity_etf", "r": "US",     "er": 0.0039, "sector": "Defense"},
    {"t": "HACK", "n": "ETFMG Prime Cyber Security ETF",        "ac": "equity_etf", "r": "US",     "er": 0.0060, "sector": "Cybersecurity"},
    {"t": "LIT",  "n": "Global X Lithium & Battery Tech ETF",   "ac": "equity_etf", "r": "Global", "er": 0.0075, "sector": "Lithium/Battery"},
    {"t": "COPX", "n": "Global X Copper Miners ETF",            "ac": "equity_etf", "r": "Global", "er": 0.0065, "sector": "Copper"},
    {"t": "URA",  "n": "Global X Uranium ETF",                  "ac": "equity_etf", "r": "Global", "er": 0.0069, "sector": "Uranium/Nuclear"},
    # ── International equity ──
    {"t": "VXUS", "n": "Vanguard Total International Stock ETF", "ac": "equity_etf", "r": "Intl",  "er": 0.0007},
    {"t": "VEA",  "n": "Vanguard FTSE Developed Markets ETF",   "ac": "equity_etf", "r": "Intl",  "er": 0.0005},
    {"t": "VWO",  "n": "Vanguard FTSE Emerging Markets ETF",    "ac": "equity_etf", "r": "EM",    "er": 0.0008},
    {"t": "INDA", "n": "iShares MSCI India ETF",                "ac": "equity_etf", "r": "EM",    "er": 0.0065},
    {"t": "EWZ",  "n": "iShares MSCI Brazil ETF",               "ac": "equity_etf", "r": "EM",    "er": 0.0059},
    {"t": "FXI",  "n": "iShares China Large-Cap ETF",           "ac": "equity_etf", "r": "EM",    "er": 0.0074},
    # ── US fixed income ──
    {"t": "BND",  "n": "Vanguard Total Bond Market ETF",        "ac": "bond_etf",   "r": "US",    "er": 0.0003},
    {"t": "AGG",  "n": "iShares Core US Aggregate Bond ETF",    "ac": "bond_etf",   "r": "US",    "er": 0.0003},
    {"t": "TIP",  "n": "iShares TIPS Bond ETF",                 "ac": "bond_etf",   "r": "US",    "er": 0.0019},
    {"t": "TLT",  "n": "iShares 20+ Year Treasury Bond ETF",    "ac": "bond_etf",   "r": "US",    "er": 0.0015},
    {"t": "HYG",  "n": "iShares iBoxx $ High Yield Corp Bond",  "ac": "bond_etf",   "r": "US",    "er": 0.0049},
    {"t": "LQD",  "n": "iShares iBoxx $ Invest Grade Corp Bond","ac": "bond_etf",   "r": "US",    "er": 0.0014},
    # ── Intl fixed income ──
    {"t": "BNDX", "n": "Vanguard Total Intl Bond ETF",          "ac": "bond_etf",   "r": "Intl",  "er": 0.0007},
    {"t": "EMB",  "n": "iShares J.P. Morgan USD EM Bond ETF",   "ac": "bond_etf",   "r": "EM",    "er": 0.0039},
    # ── Cash equivalents ──
    {"t": "SGOV", "n": "iShares 0-3 Month Treasury Bond ETF",   "ac": "cash",       "r": "US",    "er": 0.0007},
    {"t": "BIL",  "n": "SPDR Bloomberg 1-3 Month T-Bill ETF",   "ac": "cash",       "r": "US",    "er": 0.0014},
    # ── Gold & precious metals ──
    {"t": "GLD",  "n": "SPDR Gold Shares",                      "ac": "gold",       "r": "Global","er": 0.0040},
    {"t": "IAU",  "n": "iShares Gold Trust",                    "ac": "gold",       "r": "Global","er": 0.0025},
    {"t": "SLV",  "n": "iShares Silver Trust",                  "ac": "commodity",  "r": "Global","er": 0.0050},
    # ── Broad commodities ──
    {"t": "DBC",  "n": "Invesco DB Commodity Index Tracking",   "ac": "commodity",  "r": "Global","er": 0.0087},
    {"t": "GSG",  "n": "iShares S&P GSCI Commodity ETF",        "ac": "commodity",  "r": "Global","er": 0.0075},
    {"t": "DBA",  "n": "Invesco DB Agriculture Fund",           "ac": "commodity",  "r": "Global","er": 0.0085},
    {"t": "USO",  "n": "United States Oil Fund",                "ac": "commodity",  "r": "Global","er": 0.0060},
    # ── Real estate ──
    {"t": "VNQ",  "n": "Vanguard Real Estate ETF",              "ac": "reit",       "r": "US",    "er": 0.0012},
    {"t": "SCHH", "n": "Schwab US REIT ETF",                    "ac": "reit",       "r": "US",    "er": 0.0007},
    {"t": "VNQI", "n": "Vanguard Global ex-US Real Estate ETF", "ac": "reit",       "r": "Intl",  "er": 0.0012},
    # ── Crypto exposure (ETFs only) ──
    {"t": "IBIT", "n": "iShares Bitcoin Trust ETF",             "ac": "equity_etf", "r": "Global","er": 0.0025, "sector": "Crypto", "crypto": True},
    {"t": "ETHA", "n": "iShares Ethereum Trust ETF",            "ac": "equity_etf", "r": "Global","er": 0.0025, "sector": "Crypto", "crypto": True},
    # ── Halal / Shariah-compliant ──
    {"t": "HLAL", "n": "Wahed FTSE USA Shariah ETF",            "ac": "equity_etf", "r": "US",    "er": 0.0050, "halal": True},
    {"t": "SPUS", "n": "SP Funds S&P 500 Sharia ETF",           "ac": "equity_etf", "r": "US",    "er": 0.0049, "halal": True},
    {"t": "UMMA", "n": "Wahed Dow Jones Islamic World ETF",     "ac": "equity_etf", "r": "Intl",  "er": 0.0065, "halal": True},
    {"t": "SPSK", "n": "SP Funds Dow Jones Sukuk ETF",          "ac": "sukuk",      "r": "Global","er": 0.0065, "halal": True},
    {"t": "SPRE", "n": "SP Funds S&P Global REIT Sharia ETF",   "ac": "reit",       "r": "Global","er": 0.0059, "halal": True},
    {"t": "APTS", "n": "Angel Oak Income ETF (Sharia screen)",  "ac": "sukuk",      "r": "US",    "er": 0.0055, "halal": True},
]

# ═══════════════════════════════════════════════════════════════════════
# 2.  Brave Search discovery queries
#     Designed to surface high-quality ETFs + stocks beyond the core.
# ═══════════════════════════════════════════════════════════════════════

_DISCOVERY_QUERIES: list[dict[str, str]] = [
    # Popular / trending
    {"q": "best performing ETFs 2025 top returns", "reason": "trending ETFs"},
    {"q": "most popular ETFs investors buying right now", "reason": "demand-driven discovery"},
    # Sector rotation
    {"q": "best sector ETFs to buy energy technology healthcare defense 2025", "reason": "sector rotation"},
    # Thematic
    {"q": "AI artificial intelligence ETF robotics semiconductor 2025", "reason": "AI/tech theme"},
    {"q": "clean energy nuclear uranium ETF 2025 performance", "reason": "energy transition"},
    {"q": "cybersecurity cloud computing SaaS ETF 2025", "reason": "digital security"},
    # Income / yield
    {"q": "best high dividend yield ETF REIT preferred stock 2025", "reason": "income instruments"},
    # International / EM
    {"q": "best emerging market ETF India Brazil Southeast Asia 2025", "reason": "EM discovery"},
    # Commodities
    {"q": "best commodity ETF gold silver copper oil agriculture 2025", "reason": "commodity discovery"},
    # Halal
    {"q": "shariah compliant ETF halal investment fund 2025", "reason": "halal instruments"},
]

# ═══════════════════════════════════════════════════════════════════════
# 3.  Ticker extraction — STRICT patterns only
#
#     Financial articles reference tickers in very specific ways:
#       (VOO), $AAPL, "VOO", ticker:VOO, NASDAQ:QQQ
#     We do NOT try to guess tickers from bare uppercase words — that
#     produces endless false positives (HEAVY, GREEN, INDIA, TRUST...).
# ═══════════════════════════════════════════════════════════════════════

_TICKER_PAT = re.compile(
    r"""
    (?:\(([A-Z]{2,5})\))                  |  # (QQQ) — parenthesized
    (?:\$([A-Z]{2,5})\b)                  |  # $AAPL — dollar-prefixed
    (?:(?:NASDAQ|NYSE|NYSEARCA|AMEX|BATS)  # exchange-prefixed
       \s*:\s*([A-Z]{2,5})\b)             |  # NASDAQ:QQQ
    (?:ticker\s*[:=]\s*([A-Z]{2,5})\b)       # ticker:VOO or ticker=VOO
    """,
    re.VERBOSE | re.IGNORECASE,
)

# Minimal blocklist — just exchange/meta terms that appear in the
# explicit patterns above (e.g. someone writes "(ETF)" or "$USD")
_FALSE_TICKERS = {
    "ETF", "REIT", "USD", "SEC", "FED", "IPO", "CEO", "GDP",
    "NYSE", "AMEX", "OTC", "SPDR", "BATS", "USA", "NFP",
}


def _extract_tickers(text: str) -> list[str]:
    """Extract plausible tickers from search result text using strict patterns only."""
    found: list[str] = []
    seen: set[str] = set()
    for m in _TICKER_PAT.finditer(text):
        ticker = (m.group(1) or m.group(2) or m.group(3) or m.group(4) or "").upper()
        if ticker and ticker not in _FALSE_TICKERS and ticker not in seen:
            seen.add(ticker)
            found.append(ticker)
    return found


# ═══════════════════════════════════════════════════════════════════════
# 4.  yfinance validation
# ═══════════════════════════════════════════════════════════════════════

def _validate_yfinance(ticker: str) -> dict[str, Any] | None:
    """
    Quick yfinance check — returns enrichment dict or None if invalid.
    Stderr is suppressed to silence yfinance/urllib 404 noise.
    """
    import io
    import sys

    try:
        import yfinance as yf

        # Suppress yfinance's HTTP error prints to stderr
        old_stderr = sys.stderr
        sys.stderr = io.StringIO()
        try:
            t = yf.Ticker(ticker)
            info = t.info or {}
        finally:
            sys.stderr = old_stderr

        price = info.get("previousClose") or info.get("regularMarketPrice")
        if not price:
            return None

        # Determine instrument type
        quote_type = info.get("quoteType", "").upper()
        inst_type = InstrumentType.etf if quote_type == "ETF" else InstrumentType.stock

        total_assets = info.get("totalAssets")
        aum_b = round(total_assets / 1e9, 2) if total_assets else None
        mcap = info.get("marketCap")
        mcap_b = round(mcap / 1e9, 2) if mcap else None

        avg_vol = info.get("averageDailyVolume10Day") or info.get("averageVolume")

        # Returns
        ytd = info.get("ytdReturn")
        ret_3y = info.get("threeYearAverageReturn")
        ret_5y = info.get("fiveYearAverageReturn")
        beta = info.get("beta3Year")
        vol_1y = round(beta * 0.16, 4) if beta else None
        div_yield = info.get("trailingAnnualDividendYield")
        pe = info.get("trailingPE")
        er = info.get("annualReportExpenseRatio")

        category = info.get("category", "")
        fund_family = info.get("fundFamily", "")
        sector = info.get("sector", "")

        # Top holdings
        holdings: list[str] = []
        try:
            top_h = t.funds_data.top_holdings
            if top_h is not None and not top_h.empty:
                holdings = [str(name) for name in top_h.index[:5]]
        except Exception:
            pass

        return {
            "close_price": price,
            "instrument_type": inst_type,
            "aum_billion": aum_b,
            "market_cap_billion": mcap_b,
            "avg_volume": avg_vol,
            "expense_ratio": er,
            "ytd_return": round(ytd, 4) if ytd else None,
            "return_3y": round(ret_3y, 4) if ret_3y else None,
            "return_5y": round(ret_5y, 4) if ret_5y else None,
            "volatility_1y": vol_1y,
            "dividend_yield": round(div_yield, 4) if div_yield else None,
            "pe_ratio": round(pe, 1) if pe else None,
            "category": category,
            "fund_family": fund_family,
            "sector": sector,
            "top_holdings": holdings,
            "name": info.get("shortName") or info.get("longName") or "",
            "exchange": info.get("exchange", ""),
            "currency": info.get("currency", "USD"),
        }
    except Exception as exc:
        # HTTP 404s are expected for invalid tickers from discovery — keep quiet
        exc_str = str(exc)
        if "404" in exc_str or "Not Found" in exc_str:
            logger.debug("yfinance 404 for %s (expected for discovery candidates)", ticker)
        else:
            logger.debug("yfinance validation failed for %s: %s", ticker, exc)
        return None


# ═══════════════════════════════════════════════════════════════════════
# 5.  Main entry point: build_universe()
# ═══════════════════════════════════════════════════════════════════════

def build_universe(
    config: UniverseConfig | None = None,
    brave_client: BraveClient | None = None,
) -> tuple[list[InstrumentCandidate], UniverseSummary]:
    """
    Build a dynamic instrument universe.

    1. Load curated core list.
    2. Discover additional tickers via Brave Search.
    3. Merge + deduplicate.
    4. Validate via yfinance (tradeability, volume).
    5. Return ranked candidates + summary.
    """
    cfg = config or UniverseConfig()
    now = datetime.now(timezone.utc).isoformat()

    # ── Step 1: Core list → candidates ──
    candidates: dict[str, InstrumentCandidate] = {}
    for row in _CORE:
        ticker = row["t"]

        # Apply config filters
        ac = row["ac"]
        if not cfg.enable_equities and ac == "equity_etf" and not row.get("halal"):
            continue
        if not cfg.enable_bonds and ac == "bond_etf":
            continue
        if not cfg.enable_gold and ac == "gold":
            continue
        if not cfg.enable_commodities and ac == "commodity":
            continue
        if not cfg.enable_reits and ac == "reit":
            continue
        if not cfg.enable_cash and ac == "cash":
            continue
        if not cfg.enable_crypto_exposure and row.get("crypto"):
            continue
        if cfg.halal_only and not row.get("halal"):
            continue

        candidates[ticker] = InstrumentCandidate(
            ticker=ticker,
            name=row["n"],
            asset_class=ac,
            region=row.get("r", "US"),
            expense_ratio=row.get("er"),
            sector=row.get("sector", ""),
            halal_eligible=HalalEligibility.eligible if row.get("halal") else HalalEligibility.unknown,
            discovery_reason="core_universe",
            discovery_sources=["curated"],
            source="curated_core",
            fetched_at=now,
            confidence=0.9,
        )

    core_count = len(candidates)
    logger.info("Core universe: %d candidates", core_count)

    # ── Step 2: Dynamic discovery via Brave Search ──
    discovered_tickers: dict[str, str] = {}  # ticker → reason
    if brave_client:
        queries_to_run = _DISCOVERY_QUERIES.copy()
        if not cfg.enable_crypto_exposure:
            queries_to_run = [q for q in queries_to_run if "crypto" not in q["q"].lower()]

        for qobj in queries_to_run:
            if brave_client.budget_remaining <= 0:
                break
            results = brave_client.search(
                qobj["q"],
                count=8,
                freshness="pm",  # past month
                cache_ns="universe_discovery",
            )
            for r in results:
                text = f"{r.get('title', '')} {r.get('snippet', '')}"
                for ticker in _extract_tickers(text):
                    if ticker not in candidates and ticker not in discovered_tickers:
                        discovered_tickers[ticker] = qobj["reason"]

        logger.info("Brave discovery found %d new ticker candidates", len(discovered_tickers))

    # ── Step 3: Validate all via yfinance ──
    # Validate core list first (they're pre-vetted, likely to succeed)
    validated_count = 0
    for ticker, cand in list(candidates.items()):
        data = _validate_yfinance(ticker)
        if data:
            _apply_yfinance(cand, data, now)
            cand.is_verified = True
            validated_count += 1
        else:
            cand.is_verified = False
            cand.confidence = 0.3

    logger.info("Core validated: %d/%d", validated_count, core_count)

    # Validate discovered tickers
    discovered_validated = 0
    for ticker, reason in list(discovered_tickers.items()):
        if len(candidates) >= cfg.max_candidates:
            break
        data = _validate_yfinance(ticker)
        if not data:
            continue
        # Check basic tradeability
        vol = data.get("avg_volume") or 0
        if vol < 50_000:  # Skip illiquid instruments
            continue

        name = data.get("name") or ticker
        inst_type = data.get("instrument_type", InstrumentType.etf)
        ac = _infer_asset_class(data, inst_type)

        cand = InstrumentCandidate(
            ticker=ticker,
            name=name,
            instrument_type=inst_type,
            asset_class=ac,
            region=_infer_region(data),
            sector=data.get("sector", ""),
            discovery_reason=reason,
            discovery_sources=["brave_search", "yfinance"],
            source="dynamic_discovery",
            fetched_at=now,
            is_verified=True,
            confidence=0.7,
        )
        _apply_yfinance(cand, data, now)
        candidates[ticker] = cand
        discovered_validated += 1

    logger.info("Discovered validated: %d/%d", discovered_validated, len(discovered_tickers))

    # ── Step 4: Rank by composite score ──
    result = list(candidates.values())
    result.sort(key=_rank_score, reverse=True)

    # ── Step 5: Build summary ──
    by_class: dict[str, int] = {}
    by_region: dict[str, int] = {}
    for c in result:
        by_class[c.asset_class] = by_class.get(c.asset_class, 0) + 1
        by_region[c.region] = by_region.get(c.region, 0) + 1

    summary = UniverseSummary(
        total_candidates=len(result),
        core_count=core_count,
        discovered_count=discovered_validated,
        verified_count=sum(1 for c in result if c.is_verified),
        shortlisted_count=min(cfg.shortlist_size, len(result)),
        by_asset_class=by_class,
        by_region=by_region,
        discovery_sources=["curated_core", "brave_search", "yfinance"],
        filters_applied=[
            f"halal_only={cfg.halal_only}",
            f"equities={cfg.enable_equities}",
            f"crypto={cfg.enable_crypto_exposure}",
            f"min_volume=50000",
        ],
    )

    return result, summary


def shortlist(
    candidates: list[InstrumentCandidate],
    size: int = 25,
) -> list[InstrumentCandidate]:
    """Return top N candidates by rank score, ensuring asset class diversity."""
    if len(candidates) <= size:
        return candidates

    # Ensure at least 1 candidate per asset class present
    by_class: dict[str, list[InstrumentCandidate]] = {}
    for c in candidates:
        by_class.setdefault(c.asset_class, []).append(c)

    picked: dict[str, InstrumentCandidate] = {}
    # One per class first
    for cls, items in by_class.items():
        best = max(items, key=_rank_score)
        picked[best.ticker] = best

    # Fill remaining by rank
    for c in candidates:
        if len(picked) >= size:
            break
        if c.ticker not in picked:
            picked[c.ticker] = c

    result = list(picked.values())
    result.sort(key=_rank_score, reverse=True)
    return result[:size]


# ═══════════════════════════════════════════════════════════════════════
# Helpers
# ═══════════════════════════════════════════════════════════════════════

def _apply_yfinance(cand: InstrumentCandidate, data: dict[str, Any], now: str):
    """Apply yfinance data to a candidate."""
    cand.close_price = data.get("close_price")
    cand.aum_billion = data.get("aum_billion")
    cand.market_cap_billion = data.get("market_cap_billion")
    cand.avg_volume = data.get("avg_volume")
    if data.get("expense_ratio") is not None:
        cand.expense_ratio = data["expense_ratio"]
    cand.ytd_return = data.get("ytd_return")
    cand.return_3y = data.get("return_3y")
    cand.return_5y = data.get("return_5y")
    cand.volatility_1y = data.get("volatility_1y")
    cand.dividend_yield = data.get("dividend_yield")
    cand.pe_ratio = data.get("pe_ratio")
    cand.category = data.get("category", "")
    cand.fund_family = data.get("fund_family", "")
    cand.top_holdings = data.get("top_holdings", [])
    if data.get("name"):
        cand.name = data["name"]
    if data.get("exchange"):
        cand.exchange = data["exchange"]
    if data.get("currency"):
        cand.currency = data["currency"]
    cand.fetched_at = now


def _rank_score(c: InstrumentCandidate) -> float:
    """Composite ranking score for sorting candidates."""
    score = 0.0

    # Verification bonus
    if c.is_verified:
        score += 3.0

    # Confidence
    score += c.confidence * 2

    # AUM / market cap (liquidity proxy)
    aum = c.aum_billion or c.market_cap_billion or 0
    if aum > 50:
        score += 3.0
    elif aum > 10:
        score += 2.0
    elif aum > 1:
        score += 1.0

    # Volume bonus
    vol = c.avg_volume or 0
    if vol > 5_000_000:
        score += 2.0
    elif vol > 1_000_000:
        score += 1.0

    # Performance bonus (YTD)
    if c.ytd_return is not None and c.ytd_return > 0:
        score += min(c.ytd_return * 10, 2.0)  # cap at 2 points

    # Low expense ratio bonus (cost matters)
    if c.expense_ratio is not None and c.expense_ratio < 0.001:
        score += 1.0
    elif c.expense_ratio is not None and c.expense_ratio < 0.005:
        score += 0.5

    # Core universe bonus (pre-vetted)
    if c.discovery_reason == "core_universe":
        score += 1.0

    return score


def _infer_asset_class(data: dict[str, Any], inst_type: InstrumentType) -> str:
    """Infer asset_class from yfinance data."""
    cat = (data.get("category") or "").lower()
    sector = (data.get("sector") or "").lower()

    if "gold" in cat or "gold" in sector:
        return "gold"
    if "commodity" in cat or "commodit" in sector:
        return "commodity"
    if "real estate" in cat or "real estate" in sector:
        return "reit"
    if "bond" in cat or "fixed income" in cat or "treasury" in cat:
        return "bond_etf"
    if "money market" in cat or "ultra short" in cat:
        return "cash"
    if inst_type == InstrumentType.stock:
        return "stock"
    return "equity_etf"


def _infer_region(data: dict[str, Any]) -> str:
    """Infer region from yfinance data."""
    exchange = (data.get("exchange") or "").upper()
    if exchange in ("NMS", "NYQ", "NGM", "PCX", "BTS", "ASE"):
        return "US"
    cat = (data.get("category") or "").lower()
    if "emerging" in cat:
        return "EM"
    if "international" in cat or "global" in cat:
        return "Intl"
    return "US"
