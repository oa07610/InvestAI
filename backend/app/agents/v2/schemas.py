"""
Shared state objects passed between agents in the pipeline.

Every agent reads from and writes to these Pydantic models.
The orchestrator owns the top-level `PipelineState` and hands
relevant slices to each agent.
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


# ── Enums ──────────────────────────────────────────────────────────────

class RiskBand(str, Enum):
    conservative = "conservative"
    moderate = "moderate"
    aggressive = "aggressive"


class HalalEligibility(str, Enum):
    eligible = "eligible"
    ineligible = "ineligible"
    unknown = "unknown"


class GoalType(str, Enum):
    growth = "growth"
    income = "income"
    preservation = "preservation"


class InstrumentType(str, Enum):
    etf = "etf"
    stock = "stock"
    commodity_proxy = "commodity_proxy"
    sukuk = "sukuk"
    money_market = "money_market"


class GatingStatus(str, Enum):
    """Signal gating: sentiment/news cannot be sole justification."""
    confirmed = "confirmed"        # multiple credible sources OR aligned market reaction
    unconfirmed = "unconfirmed"    # single source or social-only mention
    ignore = "ignore"              # low credibility or contradicted by data


class NewsCategory(str, Enum):
    geopolitics = "geopolitics"
    macro = "macro"
    earnings = "earnings"
    mergers_and_acquisitions = "M&A"
    deals_partnerships = "deals_partnerships"
    regulation = "regulation"
    supply_chain = "supply_chain"
    sentiment = "sentiment"
    other = "other"


class CredibilityTier(str, Enum):
    tier1 = "tier1"   # Reuters, Bloomberg, WSJ, FT, SEC filings
    tier2 = "tier2"   # CNBC, Yahoo Finance, MarketWatch, Barron's
    tier3 = "tier3"   # Reddit, blogs, social media, unknown


# ── Client Profile (Agent 1 output) ───────────────────────────────────

class Constraints(BaseModel):
    risk_band: RiskBand = RiskBand.moderate
    max_equity_pct: float = Field(default=60.0, ge=0, le=100)
    min_cash_pct: float = Field(default=5.0, ge=0, le=100)
    max_single_etf_pct: float = Field(default=35.0, ge=0, le=100)
    rebalance_threshold_pct: float = Field(default=5.0, ge=0, le=50)
    halal_only: bool = False


class ClientProfile(BaseModel):
    user_id: str
    goal: GoalType = GoalType.growth
    horizon_years: int = Field(default=5, ge=1, le=40)
    monthly_contribution: float = Field(default=0.0, ge=0)
    drawdown_comfort_pct: float = Field(default=15.0, ge=0, le=100)
    liquidity_needs: str = "low"
    investable_surplus: float = 0.0
    income: float = 0.0
    age: int = 28
    constraints: Constraints = Field(default_factory=Constraints)
    user_prompt: str = ""


# ── Universe Request (input to universe builder) ──────────────────────

class UniverseConfig(BaseModel):
    """Controls what the universe builder discovers."""
    enable_equities: bool = True
    enable_bonds: bool = True
    enable_gold: bool = True
    enable_commodities: bool = True
    enable_reits: bool = True
    enable_cash: bool = True
    enable_crypto_exposure: bool = False
    enable_thematic: bool = True
    regions: list[str] = Field(default_factory=lambda: ["US", "Intl", "EM"])
    halal_only: bool = False
    halal_strict_mode: bool = False
    max_candidates: int = 200
    shortlist_size: int = 25
    brave_query_budget: int = 20
    cache_ttl_universe: int = 43200    # 12 hours
    cache_ttl_news: int = 3600         # 1 hour
    cache_ttl_yfinance: int = 1800     # 30 min
    cache_ttl_sentiment: int = 1800    # 30 min


# ── Instrument Candidate (superset of old InstrumentFact) ─────────────

class InstrumentCandidate(BaseModel):
    """
    A potential investment instrument discovered by the universe builder.
    Superset of the old InstrumentFact — carries identity, tradeability,
    discovery provenance, and all yfinance metrics.
    """
    # Identity
    ticker: str
    name: str
    instrument_type: InstrumentType = InstrumentType.etf
    exchange: str = ""
    currency: str = "USD"
    # Classification
    asset_class: str = ""          # equity_etf, bond_etf, gold, commodity, reit, cash, sukuk, stock
    region: str = "US"
    sector: str = ""               # Technology, Healthcare, Energy, etc.
    style_tags: list[str] = Field(default_factory=list)   # ["large_cap", "growth", "dividend"]
    # Tradeability
    aum_billion: Optional[float] = None       # ETFs
    market_cap_billion: Optional[float] = None  # stocks
    avg_volume: Optional[float] = None
    expense_ratio: Optional[float] = None
    is_tradeable: bool = True
    is_verified: bool = False      # True after yfinance validation
    confidence: float = 0.5        # 0-1 how confident we are in this candidate
    # Performance
    close_price: Optional[float] = None
    ytd_return: Optional[float] = None
    return_3y: Optional[float] = None
    return_5y: Optional[float] = None
    volatility_1y: Optional[float] = None
    dividend_yield: Optional[float] = None
    pe_ratio: Optional[float] = None
    # Fund metadata
    category: str = ""
    fund_family: str = ""
    top_holdings: list[str] = Field(default_factory=list)
    # Halal
    halal_eligible: HalalEligibility = HalalEligibility.unknown
    # Provenance
    discovery_reason: str = ""      # why this candidate was discovered
    discovery_sources: list[str] = Field(default_factory=list)
    source: str = ""
    fetched_at: str = ""


# ── Backward-compat alias ────────────────────────────────────────────
# Old code references InstrumentFact; keep it working.
InstrumentFact = InstrumentCandidate


# ── News & Sentiment ──────────────────────────────────────────────────

class EvidenceItem(BaseModel):
    """A single piece of evidence with provenance."""
    url: str = ""
    title: str = ""
    snippet: str = ""
    published_at: str = ""         # ISO or relative like "3 days ago"
    source_type: str = ""          # "news", "filing", "social", "research"
    credibility_tier: CredibilityTier = CredibilityTier.tier2
    category: NewsCategory = NewsCategory.other


class NewsItem(BaseModel):
    """A categorised news item."""
    title: str
    snippet: str = ""
    url: str = ""
    date: str = ""
    category: NewsCategory = NewsCategory.other
    credibility: CredibilityTier = CredibilityTier.tier2
    related_tickers: list[str] = Field(default_factory=list)


class SentimentItem(BaseModel):
    """A social/retail sentiment signal."""
    ticker: str
    name: str = ""
    mentions: int = 0
    upvotes: int = 0
    rank: int = 0
    mentions_24h_ago: int = 0
    source: str = ""               # "apewisdom", "brave_reddit", etc.
    gating_status: GatingStatus = GatingStatus.unconfirmed


class SentimentPack(BaseModel):
    """Aggregated sentiment signals."""
    items: list[SentimentItem] = Field(default_factory=list)
    source: str = ""
    fetched_at: str = ""


# ── Research Card (per shortlisted instrument) ────────────────────────

class ResearchCard(BaseModel):
    """
    Structured research dossier for a shortlisted instrument.
    The Portfolio Builder uses these to make informed picks.
    """
    ticker: str
    name: str
    asset_class: str = ""
    instrument_type: InstrumentType = InstrumentType.etf

    # Implementation quality
    aum_or_mcap: str = ""           # "$45.2B AUM" or "$3.1T market cap"
    expense_ratio: Optional[float] = None
    liquidity_note: str = ""        # "High liquidity, $2.1B avg daily volume"

    # Exposure
    top_holdings: list[str] = Field(default_factory=list)
    sector_focus: str = ""
    region: str = ""

    # Performance
    ytd_return: Optional[float] = None
    return_3y: Optional[float] = None
    return_5y: Optional[float] = None
    volatility_1y: Optional[float] = None
    dividend_yield: Optional[float] = None

    # Catalysts & risks (categorised)
    catalysts: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)

    # Sentiment overlay
    sentiment_signals: list[SentimentItem] = Field(default_factory=list)
    sentiment_gating: GatingStatus = GatingStatus.ignore

    # Evidence trail
    evidence_items: list[EvidenceItem] = Field(default_factory=list)

    # Freshness
    data_fetched_at: str = ""


# ── Market Regime ─────────────────────────────────────────────────────

class MarketRegime(BaseModel):
    summary: str = ""
    rate_direction: str = ""       # rising / falling / stable
    inflation_trend: str = ""      # rising / falling / stable
    equity_sentiment: str = ""     # bullish / bearish / neutral
    recession_probability: str = ""  # low / medium / high
    sources: list[str] = Field(default_factory=list)


# ── Universe Summary ──────────────────────────────────────────────────

class UniverseSummary(BaseModel):
    """Stats about the discovered universe."""
    total_candidates: int = 0
    core_count: int = 0
    discovered_count: int = 0
    verified_count: int = 0
    shortlisted_count: int = 0
    by_asset_class: dict[str, int] = Field(default_factory=dict)
    by_region: dict[str, int] = Field(default_factory=dict)
    discovery_sources: list[str] = Field(default_factory=list)
    filters_applied: list[str] = Field(default_factory=list)


# ── News Digest ───────────────────────────────────────────────────────

class NewsDigest(BaseModel):
    """Categorised news summary."""
    geopolitics: list[NewsItem] = Field(default_factory=list)
    macro: list[NewsItem] = Field(default_factory=list)
    earnings: list[NewsItem] = Field(default_factory=list)
    mergers_and_acquisitions: list[NewsItem] = Field(default_factory=list)
    regulation: list[NewsItem] = Field(default_factory=list)
    supply_chain: list[NewsItem] = Field(default_factory=list)
    deals_partnerships: list[NewsItem] = Field(default_factory=list)
    other: list[NewsItem] = Field(default_factory=list)

    # Aggregate stats (computed after population)
    headline_count: int = 0
    category_counts: dict[str, int] = Field(default_factory=dict)
    geopolitical_flags: list[str] = Field(default_factory=list)


# ── Evidence Pack (Agent 2 output) ────────────────────────────────────

class EvidencePack(BaseModel):
    # Core (backward compatible)
    instruments: list[InstrumentCandidate] = Field(default_factory=list)
    regime: MarketRegime = Field(default_factory=MarketRegime)
    assumptions: list[str] = Field(default_factory=list)
    news_headlines: list[str] = Field(default_factory=list)

    # New: structured research
    universe_summary: Optional[UniverseSummary] = None
    news_digest: Optional[NewsDigest] = None
    social_digest: Optional[SentimentPack] = None
    research_cards: list[ResearchCard] = Field(default_factory=list)


# ── Halal Screening (Agent 3 output) ──────────────────────────────────

class HalalScreenResult(BaseModel):
    ticker: str
    eligibility: HalalEligibility
    reason: str = ""


class HalalScreenPack(BaseModel):
    results: list[HalalScreenResult] = Field(default_factory=list)

    def eligible_tickers(self) -> set[str]:
        return {r.ticker for r in self.results if r.eligibility == HalalEligibility.eligible}

    def filter_instruments(self, instruments: list[InstrumentCandidate]) -> list[InstrumentCandidate]:
        ok = self.eligible_tickers()
        return [i for i in instruments if i.ticker in ok]


# ── Portfolio Proposal (Agent 4 output) ────────────────────────────────

class Allocation(BaseModel):
    ticker: str
    asset_name: str
    asset_class: str
    weight_pct: float = Field(ge=0, le=100)
    amount: float = 0.0
    expected_return: float = 0.0
    is_halal: bool = False
    rationale: str = ""
    role: str = ""  # growth | stability | hedge | income | liquidity | diversifier
    evidence_urls: list[str] = Field(default_factory=list)


class RiskMetrics(BaseModel):
    estimated_annual_volatility: float = 0.0
    estimated_max_drawdown: float = 0.0
    concentration_top1_pct: float = 0.0


class RebalanceRule(BaseModel):
    trigger: str = "Any sleeve drifts ±5% absolute from target"
    frequency: str = "Quarterly review"


class PortfolioProposal(BaseModel):
    allocations: list[Allocation] = Field(default_factory=list)
    total_invested: float = 0.0
    expected_annual_return: float = 0.0
    risk_metrics: RiskMetrics = Field(default_factory=RiskMetrics)
    rebalance_rule: RebalanceRule = Field(default_factory=RebalanceRule)
    explanation: str = ""
    investment_thesis: str = ""
    diversification_rationale: str = ""
    key_risks: list[str] = Field(default_factory=list)
    what_would_change: str = ""
    market_sentiment: list[str] = Field(default_factory=list)
    further_research: list[str] = Field(default_factory=list)


class CheckResult(BaseModel):
    passed: bool = True
    violations: list[str] = Field(default_factory=list)


# ── Top-level pipeline state ──────────────────────────────────────────

class PipelineState(BaseModel):
    """Master state object carried through the full pipeline."""
    spending_data: dict[str, Any] = Field(default_factory=dict)
    currency: str = "AED"

    profile: Optional[ClientProfile] = None
    evidence: Optional[EvidencePack] = None
    halal_screen: Optional[HalalScreenPack] = None
    proposal: Optional[PortfolioProposal] = None
    checks: Optional[CheckResult] = None

    agent_logs: list[dict[str, Any]] = Field(default_factory=list)

    def log(self, agent: str, action: str, detail: str = ""):
        self.agent_logs.append({"agent": agent, "action": action, "detail": detail})
