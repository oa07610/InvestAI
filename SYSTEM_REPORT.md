# InvestAI — System Architecture Report

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [System Architecture Overview](#2-system-architecture-overview)
3. [The 4-Agent Pipeline](#3-the-4-agent-pipeline)
   - [Agent 1: Client Profiler](#agent-1-client-profiler)
   - [Agent 2: Market & Product Researcher](#agent-2-market--product-researcher)
   - [Agent 3: Halal Screener](#agent-3-halal-screener)
   - [Agent 4: Portfolio Builder + Checker](#agent-4-portfolio-builder--checker)
4. [Dynamic Universe Discovery](#4-dynamic-universe-discovery)
5. [Multi-Signal Research System](#5-multi-signal-research-system)
6. [LLM Orchestration Strategy](#6-llm-orchestration-strategy)
7. [Financial Reasoning & Tools](#7-financial-reasoning--tools)
8. [Signal Gating & Evidence Standards](#8-signal-gating--evidence-standards)
9. [Halal / Shariah Compliance System](#9-halal--shariah-compliance-system)
10. [Caching & Rate Limiting](#10-caching--rate-limiting)
11. [Data Flow & Schema Design](#11-data-flow--schema-design)
12. [Why This Approach Works](#12-why-this-approach-works)
13. [Technical Stack](#13-technical-stack)

---

## 1. Executive Summary

InvestAI is an AI-powered investment advisory system that generates personalised portfolio recommendations by orchestrating a pipeline of four specialised AI agents. Unlike monolithic chatbot approaches, each agent has a single, well-defined responsibility — profiling the investor, researching the market, screening for compliance, and constructing the portfolio — with clear data contracts between them.

The system combines **frontier LLM reasoning** (GPT-5.2, Claude Sonnet 4.5, Gemini 3 Flash) with **deterministic financial logic** (risk scoring, constraint validation, halal screening) to produce portfolios that are both intelligent and verifiable. LLMs are never trusted blindly: every portfolio passes through hard constraint checks, and if the LLM output violates rules, the system falls back to a deterministic heuristic portfolio.

Key differentiators:
- **Dynamic instrument universe** — discovers tradeable instruments in real-time via Brave Search + Yahoo Finance rather than relying on a static list.
- **Multi-signal research** — combines macro/geopolitical news, corporate earnings, and Reddit/WSB-style retail sentiment with a formal gating policy.
- **Research cards** — each instrument gets a structured dossier (AUM, returns, volatility, catalysts, risks, sentiment, evidence URLs) that the Portfolio Builder uses for evidence-based reasoning.
- **Halal-first design** — Shariah compliance screening is a first-class pipeline stage, not an afterthought.
- **AED currency** — designed for UAE/Gulf investors with AED as the primary denomination.

---

## 2. System Architecture Overview

```
┌──────────────────────────────────────────────────────────────────────┐
│                         FRONTEND (React 19)                         │
│  Vite + TypeScript + Tailwind + Framer Motion · Dark Galaxy Theme   │
│  ─── SSE connection for real-time pipeline progress ───             │
└───────────────────────────────┬──────────────────────────────────────┘
                                │ REST + SSE
┌───────────────────────────────▼──────────────────────────────────────┐
│                        FASTAPI BACKEND                              │
│                                                                      │
│  ┌──────────────┐                                                    │
│  │ Orchestrator  │─── emits SSE events ──────────────────────────►   │
│  └──────┬───────┘                                                    │
│         │                                                            │
│  ┌──────▼───────┐  ┌──────────────┐  ┌────────────┐  ┌───────────┐ │
│  │  Agent 1:    │  │  Agent 2:    │  │  Agent 3:  │  │  Agent 4: │ │
│  │  Profiler    │─►│  Researcher  │─►│  Halal     │─►│  Builder  │ │
│  │  (LLM+Det)  │  │  (Tools+LLM) │  │  (Det)     │  │  (LLM+Det)│ │
│  └──────────────┘  └──────────────┘  └────────────┘  └───────────┘ │
│         │                 │                                │         │
│         │          ┌──────┴──────┐                         │         │
│         │          │ Data Sources│                         │         │
│         │          ├─────────────┤                         │         │
│         │          │ Brave Search│                         │         │
│         │          │ Yahoo Fin.  │                         │         │
│         │          │ ApeWisdom   │                         │         │
│         │          └─────────────┘                         │         │
│         │                                                  │         │
│  ┌──────▼──────────────────────────────────────────────────▼───────┐ │
│  │                    Deterministic Tools                          │ │
│  │  score_risk · build_constraints · enrich_instruments            │ │
│  │  fetch_news_bundle · fetch_apewisdom · apply_gating_policy      │ │
│  │  screen_halal · estimate_portfolio_metrics · validate_constraints│ │
│  │  build_research_card · universe_builder                         │ │
│  └────────────────────────────────────────────────────────────────┘ │
│                                                                      │
│  ┌────────────────┐  ┌──────────────┐  ┌───────────────┐           │
│  │  LLM Client    │  │  File Cache  │  │  Brave Client │           │
│  │  GPT-5.2 →     │  │  TTL-based   │  │  Budget-aware │           │
│  │  Claude 4.5 →  │  │  JSON files  │  │  429 backoff  │           │
│  │  Gemini 3 Flash│  │              │  │  Batched      │           │
│  └────────────────┘  └──────────────┘  └───────────────┘           │
│                                                                      │
│  ┌───────────┐  ┌──────────────────┐                                │
│  │ Supabase  │  │ Gemini Chat      │ (conversational AI, separate)  │
│  │ (auth/db) │  │ Engine           │                                │
│  └───────────┘  └──────────────────┘                                │
└──────────────────────────────────────────────────────────────────────┘
```

**Design principle**: The LLM is a reasoning engine, not a database. All factual data (prices, volumes, AUM, returns) comes from deterministic tools (Yahoo Finance, Brave Search, ApeWisdom). The LLM's job is to interpret user intent, summarise market conditions, and reason about portfolio construction — tasks where judgement adds value.

---

## 3. The 4-Agent Pipeline

### Agent 1: Client Profiler

**File**: `agents/v2/agent_profiler.py`
**Type**: Hybrid (deterministic + LLM)
**Input**: Raw user data (age, income, surplus, spending, quiz answers, free-text prompt)
**Output**: `ClientProfile` + `Constraints`

#### What It Does

1. **Deterministic risk scoring** — a pure function (`score_risk()`) maps age, income, investment goal, time horizon, drawdown comfort, and risk quiz answers to a `RiskBand` (conservative / moderate / aggressive). No LLM involved.

2. **LLM preference refinement** — if the user provides a free-text prompt (e.g. "I want to retire in 10 years and don't mind some risk"), the LLM interprets it to refine goal, horizon, monthly contribution, and halal preference. The LLM **cannot override** the risk band — it can only adjust preferences within the deterministic framework.

3. **Constraint assembly** — `build_constraints()` maps the risk band to hard limits:
   - **Conservative**: max 30% equity, min 15% cash, max 30% per ETF
   - **Moderate**: max 60% equity, min 5% cash, max 35% per ETF
   - **Aggressive**: max 80% equity, 0% cash minimum, max 40% per ETF

#### Why This Design

Using the LLM only for preference interpretation (not risk assessment) ensures that:
- Risk scoring is reproducible and auditable
- A prompt injection can't trick the system into recommending an aggressive portfolio to a conservative investor
- The system has a regulatory-friendly audit trail (deterministic inputs → deterministic risk band)

---

### Agent 2: Market & Product Researcher

**File**: `agents/v2/agent_researcher.py`
**Type**: Tools-heavy with LLM summary
**Input**: `ClientProfile`
**Output**: `EvidencePack` (instruments, regime, news, sentiment, research cards)

This is the most complex agent — it runs a 3-step pipeline:

#### Step 2.1: Universe Discovery

Uses the `universe_builder` module to:
1. Load a **curated core list** of 53 best-of-breed instruments across 10 asset classes
2. Run **dynamic discovery** via Brave Search using 10 thematic query templates
3. **Validate** every candidate via Yahoo Finance (must have a live price + volume > 50K)
4. **Rank** by a composite score (verification status, confidence, AUM, volume, performance, expense ratio)
5. **Shortlist** the top 25 with asset-class diversity guarantees

#### Step 2.2: Multi-Signal Research

Collects three independent signal streams:
- **News bundle** — 4 Brave Search queries covering macro, geopolitics, sectors, and commodities. Each result is auto-classified into 8 categories (geopolitics, macro, earnings, M&A, regulation, supply chain, deals, other) and assigned a credibility tier (tier1: Reuters/Bloomberg/WSJ, tier2: CNBC/Yahoo Finance, tier3: blogs/Reddit).
- **ApeWisdom trending** — free API that aggregates Reddit/WallStreetBets mention counts, upvotes, and rank for every stock ticker. Captures retail sentiment.
- **Brave Reddit social** — targeted `site:reddit.com` searches for shortlisted tickers, counting mention frequency.

All sentiment signals pass through the **gating policy** (see §8).

An LLM call then synthesises all signals into a `MarketRegime` summary (rate direction, inflation trend, equity sentiment, recession probability).

#### Step 2.3: Research Cards

For each shortlisted instrument, `build_research_card()` assembles a structured dossier:
- **Implementation quality**: AUM, expense ratio, liquidity grade
- **Exposure**: top holdings, sector focus, region
- **Performance**: YTD return, 3yr/5yr annualised, 1yr volatility, dividend yield
- **Catalysts & risks**: extracted from news items mentioning the ticker or its sector
- **Sentiment overlay**: ApeWisdom + Brave Reddit mentions with gating status
- **Evidence trail**: URLs to source articles with credibility tier

#### Brave Query Budget

The entire researcher operates under a **20-query budget** for Brave Search:
- 10 queries for universe discovery
- 4 queries for news bundle
- 3 queries for social sentiment
- 3 queries reserved

This prevents runaway API costs while ensuring comprehensive coverage.

---

### Agent 3: Halal Screener

**File**: `agents/v2/agent_halal.py`
**Type**: 100% deterministic (no LLM)
**Input**: `EvidencePack`
**Output**: `HalalScreenPack`

A rules engine that classifies every instrument as **eligible**, **ineligible**, or **unknown**:

| Rule | Result |
|------|--------|
| Ticker in certified list (HLAL, SPUS, UMMA, SPSK, SPRE, APTS) | ✅ Eligible |
| Name contains haram keywords (alcohol, gambling, tobacco, cannabis) | ❌ Ineligible |
| Asset class = gold or commodity | ✅ Eligible (physical commodities) |
| Asset class = sukuk | ✅ Eligible (Shariah-structured) |
| Asset class = bond_etf or cash (conventional) | ❌ Ineligible (interest-bearing) |
| Asset class = REIT | ❓ Unknown (needs revenue screening) |
| Everything else | ❓ Unknown (needs debt/interest ratio screening) |

The screen always runs — even when `halal_only=false` — so the frontend can label each instrument. When `halal_only=true`, Agent 4 filters out non-eligible instruments.

---

### Agent 4: Portfolio Builder + Checker

**File**: `agents/v2/agent_builder.py`
**Type**: Hybrid (LLM + deterministic validator + heuristic fallback)
**Input**: `ClientProfile`, `EvidencePack`, `HalalScreenPack`, currency
**Output**: `PortfolioProposal` + `CheckResult`

#### Architecture: LLM Suggests → Validator Enforces → Heuristic Backstops

**Phase 1: LLM Construction**
The LLM receives a rich prompt containing:
- Client profile and constraints
- Full research cards for every shortlisted instrument
- Market regime summary
- Recent news headlines
- Retail sentiment data

It outputs a JSON portfolio with 3-6 instruments, weights, rationales, investment thesis, risk assessment, market sentiment bullets, and further research suggestions.

**Phase 2: Deterministic Validation**
`validate_constraints()` checks hard rules:
- Weights must sum to ~100%
- Equity allocation ≤ `max_equity_pct`
- Cash allocation ≥ `min_cash_pct`
- No single ETF > `max_single_etf_pct`
- If halal_only: no non-halal instruments

If violations are found, `_auto_fix()` attempts to repair (renormalise weights, cap single positions).

**Phase 3: Heuristic Fallback**
If the LLM fails entirely or auto-fix can't resolve violations, a deterministic heuristic builds a model portfolio:
- Template weights per risk band (e.g. moderate = 40% equity, 20% bonds, 10% gold, 10% cash, 10% REIT, 5% commodity, 5% sukuk)
- Picks the lowest-expense-ratio instrument per asset class
- Generates meaningful rationales citing actual AUM, expense ratios, and YTD returns

This three-tier approach means the system **never returns an empty or invalid portfolio**.

---

## 4. Dynamic Universe Discovery

The `universe_builder.py` module replaces what was previously a hardcoded list of 38 tickers.

### How It Works

```
Curated Core (53 instruments)     Brave Search Discovery
         │                                │
         │  best-of-breed per category    │  10 thematic queries
         │  guaranteed minimum coverage    │  trending ETFs, sector rotation,
         │                                │  AI/clean energy, income, EM,
         ▼                                │  commodities, halal
    ┌─────────┐                           │
    │  Merge  │◄──────────────────────────┘
    │  Dedup  │
    └────┬────┘
         │
    ┌────▼────┐
    │ yfinance │  validate each: live price? volume > 50K?
    │ validate │  enrich: AUM, returns, holdings, expense ratio
    └────┬────┘
         │
    ┌────▼────┐
    │  Rank   │  composite score: verification + AUM + volume +
    │  Sort   │  performance + expense ratio + core bonus
    └────┬────┘
         │
    ┌────▼────────┐
    │  Shortlist   │  top 25 with asset-class diversity
    │  (diverse)   │  ensures bonds, gold, etc. aren't crowded out
    └──────────────┘
```

### The 53-Instrument Core Universe

| Category | Count | Examples |
|----------|-------|---------|
| Core US equity | 4 | VTI, VOO, QQQ, SCHD |
| US size/style | 3 | VB, VUG, VTV |
| US sectors | 6 | XLK, XLV, XLE, XLF, XLI, XLU |
| Thematic / megatrend | 7 | ARKK, ICLN, ITA, HACK, LIT, COPX, URA |
| International equity | 6 | VXUS, VEA, VWO, INDA, EWZ, FXI |
| US fixed income | 6 | BND, AGG, TIP, TLT, HYG, LQD |
| International fixed income | 2 | BNDX, EMB |
| Cash equivalents | 2 | SGOV, BIL |
| Gold & precious metals | 3 | GLD, IAU, SLV |
| Broad commodities | 4 | DBC, GSG, DBA, USO |
| Real estate | 3 | VNQ, SCHH, VNQI |
| Crypto exposure (ETFs) | 2 | IBIT, ETHA |
| Halal / Shariah-compliant | 6 | HLAL, SPUS, UMMA, SPSK, SPRE, APTS |

### Ticker Extraction from Search Results

A strict regex parses tickers only from explicit financial notation:
- Parenthesized: `(QQQ)`, `(AAPL)`
- Dollar-prefixed: `$AAPL`, `$VOO`
- Exchange-prefixed: `NASDAQ:QQQ`, `NYSE:VOO`
- Labelled: `ticker:VOO`, `ticker=AAPL`

Bare uppercase words are **not** matched — this prevents false positives like "TRUST", "STOCK", "GREEN", "INDIA" that appear in article text.

### Why Dynamic Discovery Matters

A static universe becomes stale:
- New ETFs launch (e.g. spot Bitcoin ETFs in 2024, AI-focused sector ETFs)
- Existing instruments may delist or change structure
- Sector rotation means last year's best performers may be irrelevant
- Thematic trends (clean energy, uranium, cybersecurity) shift rapidly

Dynamic discovery ensures the system surfaces currently-relevant instruments while the curated core guarantees baseline coverage even if search APIs are unavailable.

---

## 5. Multi-Signal Research System

### Signal Sources

| Source | Type | Auth | Freshness | Rate Limit Strategy |
|--------|------|------|-----------|-------------------|
| Brave Search | News + discovery | API key | Real-time | 20-query budget + TTL cache |
| Yahoo Finance (yfinance) | Price, fundamentals | None | ~15 min delay | Per-ticker, cached 30min |
| ApeWisdom | Reddit/WSB sentiment | None (free) | ~hourly | Single endpoint, cached 30min |

### News Classification Pipeline

Every news item from Brave Search is:
1. **Auto-classified** into one of 8 categories via keyword matching (e.g. "tariff" → geopolitics, "earnings" → earnings, "merger" → M&A)
2. **Credibility-scored** by source domain:
   - **Tier 1** (institutional): Reuters, Bloomberg, WSJ, FT, SEC.gov, FederalReserve.gov
   - **Tier 2** (financial media): CNBC, Yahoo Finance, MarketWatch, Barron's, Seeking Alpha, Morningstar
   - **Tier 3** (social/unknown): Reddit, blogs, unrecognised domains
3. **Routed** to the appropriate `NewsDigest` bucket (geopolitics, macro, earnings, M&A, regulation, supply chain, deals, other)

### Sentiment Data Flow

```
ApeWisdom API ──► Top 25 trending tickers with
                  mention counts + upvotes + rank
                                │
Brave Search ───► site:reddit.com queries          ──► Merge ──► Gating Policy ──► Research Cards
                  for shortlisted tickers                              │
                  (batched 4 tickers/query)                            ▼
                                                               confirmed / unconfirmed / ignore
```

---

## 6. LLM Orchestration Strategy

### Model Cascade

```
Primary:    GPT-5.2       (gpt-5.2-2025-12-11)    — best quality
Fallback:   Claude 4.5    (claude-sonnet-4-5-20250929)  — cross-provider resilience
Tertiary:   Gemini 3 Flash (gemini-3-flash-preview) — fast + cheap backstop
```

If the primary model fails (timeout, rate limit, server error), the system automatically retries with the next provider. This cross-provider fallback ensures high availability — a single provider outage doesn't break the pipeline.

### LLM Usage Discipline

| Agent | LLM Calls | Purpose |
|-------|-----------|---------|
| Profiler | 0-1 | Interpret free-text user prompt (skipped if no prompt) |
| Researcher | 1 | Synthesise market regime from news + sentiment signals |
| Halal Screener | 0 | 100% deterministic |
| Builder | 1 | Reason about portfolio construction from research cards |
| **Total** | **2-3 per pipeline run** | |

The system minimises LLM calls by doing all data gathering with deterministic tools first, then using the LLM only for tasks that genuinely require reasoning.

### JSON Mode

All LLM calls use structured JSON output:
- OpenAI: `response_format: {"type": "json_object"}`
- Anthropic: Relies on system prompt + robust JSON extraction
- Gemini: `response_mime_type: "application/json"`

A robust `extract_json()` parser handles all edge cases: raw JSON, fenced code blocks, JSON embedded in prose, and nested braces.

### Token Efficiency

The system prompt for the Builder agent is carefully structured:
- Research cards are formatted as compact text blocks, not raw JSON
- Only the top 3 holdings, top 3 catalysts/risks, and top 3 evidence items are included per card
- Sentiment signals are summarised, not dumped verbatim
- The output schema is specified exactly once with clear examples

---

## 7. Financial Reasoning & Tools

### Risk Scoring (`score_risk`)

A deterministic point-based system:

| Factor | Aggressive | Moderate | Conservative |
|--------|-----------|----------|-------------|
| Age < 30 | +2 | | |
| Age 30-45 | | +1 | |
| Age > 45 | | | -1 |
| Horizon ≥ 10yr | +2 | | |
| Horizon 5-10yr | | +1 | |
| Goal = growth | +2 | | |
| Goal = preservation | | | -2 |
| Drawdown comfort ≥ 25% | +2 | | |
| Drawdown comfort 15-25% | | +1 | |
| Quiz answers (centered) | ±1.5 per point from midpoint | | |

Score ≥ 3 → aggressive, 0-3 → moderate, < 0 → conservative.

### Portfolio Math (numpy-free)

`estimate_portfolio_metrics()` uses lightweight asset-class proxies:

| Asset Class | Volatility Proxy | Return Proxy |
|-------------|-----------------|-------------|
| equity_etf | 18% | 8% |
| stock | 25% | 10% |
| bond_etf | 6% | 4% |
| gold | 15% | 5% |
| commodity | 20% | 4% |
| reit | 20% | 7% |
| cash | 1% | 4.5% |
| sukuk | 4% | 3.5% |

Portfolio volatility is computed as:

$$\sigma_p = \sqrt{\frac{\sum_i (w_i \cdot \sigma_i)^2 \cdot (1 + \bar{\rho}(n-1))}{n}}$$

Where $\bar{\rho} = 0.3$ (average cross-asset correlation) and $n$ = number of positions. Maximum drawdown is estimated as $\min(2\sigma_p, 60\%)$.

This is intentionally simple — the goal is a reasonable ballpark, not precision. Real portfolio optimisation would require a covariance matrix and historical returns data that go beyond the scope of a recommendation engine.

### Constraint Validation

Hard rules that cannot be violated:

| Constraint | Rule | Tolerance |
|-----------|------|-----------|
| Weight sum | Must equal 100% | ±1.5% |
| Max equity | Per risk band (30/60/80%) | +1% |
| Min cash | Per risk band (15/5/0%) | -1% |
| Max single ETF | Per risk band (30/35/40%) | +1% |
| Halal only | No non-halal instruments | Zero tolerance |

---

## 8. Signal Gating & Evidence Standards

### The Problem

Retail sentiment (Reddit, WSB) is noisy. A ticker trending on WallStreetBets doesn't mean it's a good investment. Without guardrails, an LLM might over-weight a meme stock because "social sentiment is very bullish."

### The Gating Policy

`apply_gating_policy()` classifies every sentiment signal:

| Condition | Status | Meaning |
|-----------|--------|---------|
| Ticker appears in tier1/tier2 news AND social mentions | **confirmed** | Multiple credible sources agree |
| Mentions ≥ 10 AND upvotes ≥ 50 | **confirmed** | High engagement threshold |
| Mentions ≥ 3 | **unconfirmed** | Notable but unverified |
| Mentions < 3 | **ignore** | Noise |

The Builder agent's system prompt explicitly states: **"Prefer instruments with confirmed sentiment signals over unconfirmed."** An instrument with only `ignore`-level sentiment can still be selected based on its fundamentals, but social hype alone cannot drive allocation.

### Evidence Trail

Every allocation in the final portfolio can optionally include `evidence_urls` — links to the source articles that informed the decision. This creates an audit trail from recommendation back to primary sources.

Research cards carry up to 8 `EvidenceItem` objects, each with:
- URL, title, snippet
- Publication date
- Source type (news, filing, social, research)
- Credibility tier (tier1/tier2/tier3)
- News category

---

## 9. Halal / Shariah Compliance System

### Design Philosophy

Halal screening is a **pipeline stage**, not a filter applied at the end. This means:

1. The universe builder includes 6 dedicated Shariah-certified ETFs in the core list (HLAL, SPUS, UMMA, SPSK, SPRE, APTS)
2. Discovery queries explicitly search for "shariah compliant ETF halal investment"
3. The Halal Screener (Agent 3) runs on every pipeline execution, tagging every instrument
4. When `halal_only=true`, the Builder only sees eligible instruments
5. Constraint validation rejects any portfolio containing non-halal instruments in halal mode

### Screening Rules

The current implementation uses a rules-based approach:
- **Certified list**: Manually maintained set of known Shariah-certified ETFs
- **Name screening**: Business-activity exclusion (alcohol, gambling, tobacco, cannabis)
- **Asset class heuristics**: Gold/commodities are eligible, conventional bonds are not, sukuk are eligible, REITs need manual review
- **Default to unknown**: Rather than guessing, unknown instruments are flagged for human review

This is conservative by design. A future enhancement would integrate a financial-ratio screen (debt/total assets < 33%, impermissible income < 5%, etc.) using actual balance sheet data.

### Sukuk Support

The schema includes `sukuk` as a first-class asset class alongside `bond_etf`. Sukuk instruments (like SPSK — SP Funds Dow Jones Sukuk ETF) are:
- Auto-classified as `HalalEligibility.eligible`
- Used as bond substitutes when `halal_only=true`
- Given their own return/volatility proxies (3.5% return, 4% volatility)

---

## 10. Caching & Rate Limiting

### File-Based Cache

`cache.py` implements a lightweight JSON-file cache:
- One file per namespace (e.g. `universe_discovery.json`, `news_bundle.json`, `apewisdom.json`)
- Each entry stores data + Unix timestamp
- TTL-based expiration per read
- Stored in `data/pipeline_cache/`

| Namespace | TTL | Rationale |
|-----------|-----|-----------|
| universe_discovery | 12 hours | Instrument universe changes slowly |
| news_bundle | 1 hour | News is time-sensitive |
| social_sentiment | 30 min | Reddit sentiment shifts fast |
| apewisdom | 30 min | Same as above |
| yfinance | 30 min | Price data has 15-min delay anyway |

### Brave Search Budget

The `BraveClient` enforces a per-pipeline-run budget:
- Default: 20 queries per run
- Tracked via `queries_used` counter
- Cache hits don't count against budget
- When budget exhausted, remaining queries return empty results (graceful degradation)

### 429 Rate Limit Handling

If Brave returns HTTP 429 (Too Many Requests):
- Exponential backoff: $1.5^{attempt}$ seconds + random jitter
- Up to 3 retries per query
- Logged at warning level

---

## 11. Data Flow & Schema Design

### Pydantic v2 Schema Hierarchy

```
PipelineState (master container)
├── ClientProfile
│   └── Constraints (risk_band, max_equity_pct, min_cash_pct, halal_only)
├── EvidencePack
│   ├── instruments: list[InstrumentCandidate]  (the tradeable universe)
│   ├── regime: MarketRegime                     (macro summary)
│   ├── news_headlines: list[str]                (backward compat)
│   ├── universe_summary: UniverseSummary        (discovery stats)
│   ├── news_digest: NewsDigest                  (categorised news)
│   │   ├── geopolitics: list[NewsItem]
│   │   ├── macro: list[NewsItem]
│   │   ├── earnings: list[NewsItem]
│   │   └── ... (8 categories total)
│   ├── social_digest: SentimentPack             (ApeWisdom data)
│   │   └── items: list[SentimentItem]
│   └── research_cards: list[ResearchCard]       (per-instrument dossiers)
│       ├── catalysts, risks
│       ├── sentiment_signals + gating_status
│       └── evidence_items: list[EvidenceItem]
├── HalalScreenPack
│   └── results: list[HalalScreenResult]
├── PortfolioProposal
│   ├── allocations: list[Allocation]
│   │   └── evidence_urls, rationale, role
│   ├── risk_metrics: RiskMetrics
│   ├── investment_thesis, key_risks, market_sentiment
│   └── rebalance_rule: RebalanceRule
└── CheckResult (passed, violations)
```

### Key Design Decisions

**InstrumentCandidate as the universal type**: The old `InstrumentFact` is now an alias for `InstrumentCandidate`, which carries 30+ fields covering identity, classification, tradeability, performance, fund metadata, halal status, and provenance. This single type flows through the entire pipeline — universe builder creates it, researcher enriches it, halal screener tags it, builder reads it.

**Optional new fields with backward compatibility**: New fields like `universe_summary`, `news_digest`, `social_digest`, and `research_cards` are all `Optional` with defaults. This means the pipeline works even if a stage fails — the builder can fall back to raw instruments if research cards aren't available.

**Enums for controlled vocabularies**: `RiskBand`, `GatingStatus`, `NewsCategory`, `CredibilityTier`, `InstrumentType`, `HalalEligibility` — all Pydantic `str, Enum` types that serialise cleanly to JSON and prevent typos.

---

## 12. Why This Approach Works

### 1. Separation of Concerns

Each agent has a single responsibility. The profiler doesn't know about instruments. The researcher doesn't know about constraints. The builder doesn't fetch data. This makes each component independently testable, debuggable, and replaceable.

### 2. LLM as Reasoning Layer, Not Data Layer

The #1 failure mode of LLM-based finance tools is hallucinated data — invented tickers, wrong prices, fabricated returns. InvestAI solves this by having LLMs touch **zero** financial data directly. All numbers come from Yahoo Finance. All news comes from Brave Search. All sentiment comes from ApeWisdom. The LLM's only jobs are:
- Interpret the user's natural language preferences
- Synthesise a market regime from pre-gathered signals
- Reason about portfolio construction using pre-built research cards

### 3. Deterministic Guardrails

Every LLM output passes through deterministic validation:
- Risk scoring is a pure function (no LLM)
- Halal screening is a rules engine (no LLM)
- Constraint validation is arithmetic (no LLM)
- If the LLM portfolio violates rules → auto-fix → heuristic fallback

This means the system can **never** produce an invalid portfolio, even if the LLM hallucinates.

### 4. Graceful Degradation

| Failure | Degradation |
|---------|------------|
| Brave Search API down | Core universe (53 instruments) still works |
| ApeWisdom API down | Sentiment pack is empty, pipeline continues |
| Primary LLM down | Fallback to Claude, then Gemini |
| All LLMs down | Heuristic portfolio (deterministic) |
| yfinance down | Instruments keep curated metadata, no enrichment |
| Cache corrupted | Fresh fetches on next run |

### 5. Cost Control

- 20-query Brave budget prevents runaway API costs
- Aggressive caching (12h for universe, 1h for news)
- Only 2-3 LLM calls per pipeline run
- ApeWisdom is free (no auth)
- yfinance is free (no auth)

### 6. Evidence-Based Reasoning

The research card approach means every recommendation can be traced back to:
- Which data points informed the selection (AUM, expense ratio, returns)
- Which news articles were relevant (with URLs)
- What sentiment signals were present (with gating status)
- Why a specific instrument was chosen over alternatives (rationale)

This is closer to how a human financial advisor builds a case than a black-box "the AI said so" approach.

### 7. Real-Time Awareness

Unlike static robo-advisors that rebalance on a schedule, InvestAI's recommendations incorporate:
- Current market regime (rates, inflation, recession risk)
- Recent geopolitical events (wars, sanctions, tariffs)
- Trending retail sentiment (Reddit/WSB)
- Sector-specific news (earnings, M&A, regulation)

This means a recommendation generated today reflects today's market conditions, not a model trained on last year's data.

---

## 13. Technical Stack

| Layer | Technology | Role |
|-------|-----------|------|
| **Backend** | Python 3.10, FastAPI | REST API + SSE streaming |
| **Validation** | Pydantic v2 | Schema validation, serialisation |
| **Database** | Supabase (PostgreSQL) | Auth, user data, transactions |
| **LLMs** | GPT-5.2, Claude Sonnet 4.5, Gemini 3 Flash | Reasoning (2-3 calls/run) |
| **Chat** | Gemini 3.1 Pro Preview | Conversational AI (separate engine) |
| **AI Parser** | Gemini 3 Flash Preview | Bank statement parsing |
| **Search** | Brave Search API | News, universe discovery |
| **Market Data** | Yahoo Finance (yfinance) | Prices, fundamentals, holdings |
| **Sentiment** | ApeWisdom (free) | Reddit/WSB trending |
| **Cache** | File-based JSON | TTL-per-namespace, zero dependencies |
| **Frontend** | React 19, Vite, TypeScript | SPA with SSE |
| **Styling** | Tailwind CSS, Framer Motion | Dark Galaxy theme |
| **Currency** | AED (UAE Dirham) | Primary denomination |

### SSE (Server-Sent Events) Flow

The orchestrator emits real-time progress events through a callback:
```
stage_start  → "Discovering tradeable instrument universe..."
stage_update → "Enriching 25 shortlisted instruments via Yahoo Finance..."
stage_update → "Collecting news & sentiment signals..."
stage_update → "Building research cards for 25 instruments..."
stage_update → "Market regime: equity sentiment bullish, rates stable..."
stage_done   → "Evidence pack ready — 25 instruments, 25 research cards"
```

The frontend receives these via SSE and displays them as a live pipeline progress tracker, giving users visibility into what the system is doing rather than showing a blank loading spinner.

---

*Report generated from codebase analysis — March 2026*
