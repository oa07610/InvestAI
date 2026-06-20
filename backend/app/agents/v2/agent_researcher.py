"""
Agent 2 — Market & Product Researcher (Evidence Builder)

Responsibilities:
  Step 2.1  Universe Discovery
    • Build a dynamic instrument universe via universe_builder.
    • Shortlist the top N candidates by rank score.

  Step 2.2  Multi-signal Research
    • Macro + geopolitical + corporate news (Brave Search, batched).
    • ApeWisdom for Reddit/WSB-style retail sentiment.
    • Social sentiment via Brave (Reddit site-scoped).
    • Classify news items, apply gating policy.
    • LLM regime summary from combined signals.

  Step 2.3  Research Cards
    • Build a ResearchCard for each shortlisted instrument.

Facts come ONLY from tools.  The LLM only summarizes.
"""

from __future__ import annotations

import logging
from typing import Any, Callable, Optional

from app.agents.v2 import llm_client
from app.agents.v2.brave_client import BraveClient
from app.agents.v2.schemas import (
    ClientProfile,
    EvidencePack,
    InstrumentCandidate,
    MarketRegime,
    NewsItem,
    SentimentItem,
    UniverseConfig,
)
from app.agents.v2.tools import (
    apply_gating_policy,
    build_research_card,
    enrich_instruments,
    fetch_apewisdom_trending,
    fetch_news_bundle,
    fetch_social_sentiment_brave,
)
from app.agents.v2.universe_builder import build_universe, shortlist

logger = logging.getLogger(__name__)

# ── Brave query budget allocation ─────────────────────────────────────
# Total budget = 20 queries per pipeline run
# Universe discovery: ~10 queries (curated queries in universe_builder)
# News bundle:        ~4  queries
# Social sentiment:   ~3  queries
# Reserve:            ~3  queries
_BUDGET_UNIVERSE = 10
_BUDGET_NEWS = 4
_BUDGET_SOCIAL = 3
_BUDGET_RESERVE = 3
_TOTAL_BUDGET = _BUDGET_UNIVERSE + _BUDGET_NEWS + _BUDGET_SOCIAL + _BUDGET_RESERVE

REGIME_SYSTEM_PROMPT = """\
You are a market research analyst.  Given recent web search results,
news headlines, and retail sentiment data, produce a concise JSON
summary of the current market regime.

Output EXACTLY this JSON:
{
  "summary": "<1-2 sentence market overview referencing specific data points>",
  "rate_direction": "rising" | "falling" | "stable",
  "inflation_trend": "rising" | "falling" | "stable",
  "equity_sentiment": "bullish" | "bearish" | "neutral",
  "recession_probability": "low" | "medium" | "high",
  "sources": ["<source 1>", "<source 2>", ...]
}

Rules:
- Base your assessment ONLY on the provided data.
- Reference specific data points (returns, yields, indicators) when available.
- Incorporate geopolitical risks (wars, sanctions, tariffs) if present.
- Note any strong retail/social sentiment signals but weigh them lower than institutional data.
- If uncertain, lean neutral/stable.
- Include the 3 most relevant sources.
- Keep the summary crisp and avoid repeating similar signals twice.
"""


ProgressFn = Optional[Callable[[str], None]]


def _notify(cb: ProgressFn, msg: str):
    if cb:
        try:
            cb(msg)
        except Exception:
            pass


def run(profile: ClientProfile, *, progress_callback: ProgressFn = None) -> EvidencePack:
    """
    Run the Market & Product Researcher agent.

    Step 2.1: Build dynamic universe → shortlist.
    Step 2.2: Multi-signal research (news, sentiment, regime).
    Step 2.3: Build research cards for shortlisted instruments.
    """
    halal_only = profile.constraints.halal_only

    # ── Shared Brave client (budget-aware) ──
    brave = BraveClient(budget=_TOTAL_BUDGET)

    # ════════════════════════════════════════════════════════════════════
    # Step 2.1: Universe Discovery
    # ════════════════════════════════════════════════════════════════════
    universe_config = UniverseConfig(
        halal_only=halal_only,
        brave_query_budget=_BUDGET_UNIVERSE,
    )

    candidates, universe_summary = build_universe(
        config=universe_config,
        brave_client=brave,
    )
    logger.info(
        "Universe built: %d candidates, %d verified",
        universe_summary.total_candidates,
        universe_summary.verified_count,
    )

    # Shortlist top candidates
    shortlisted = shortlist(candidates, size=universe_config.shortlist_size)
    logger.info("Shortlisted %d instruments", len(shortlisted))

    # Enrich any that didn't get yfinance data during universe build
    _notify(progress_callback, f"Enriching {len(shortlisted)} shortlisted instruments via Yahoo Finance...")
    shortlisted = enrich_instruments(shortlisted)

    # ════════════════════════════════════════════════════════════════════
    # Step 2.2: Multi-signal Research
    # ════════════════════════════════════════════════════════════════════
    _notify(progress_callback, "Collecting news & sentiment signals...")

    # ── News bundle (macro, geopolitical, sector) ──
    news_digest = fetch_news_bundle(brave)
    all_news: list[NewsItem] = []
    for field in [
        news_digest.geopolitics, news_digest.macro, news_digest.earnings,
        news_digest.mergers_and_acquisitions, news_digest.regulation,
        news_digest.supply_chain, news_digest.deals_partnerships,
        news_digest.other,
    ]:
        all_news.extend(field)

    # Populate aggregate stats on the digest
    news_digest.headline_count = len(all_news)
    news_digest.category_counts = {
        "geopolitics": len(news_digest.geopolitics),
        "macro": len(news_digest.macro),
        "earnings": len(news_digest.earnings),
        "m_and_a": len(news_digest.mergers_and_acquisitions),
        "regulation": len(news_digest.regulation),
        "supply_chain": len(news_digest.supply_chain),
        "deals": len(news_digest.deals_partnerships),
        "other": len(news_digest.other),
    }
    news_digest.geopolitical_flags = [
        ni.title for ni in news_digest.geopolitics[:5] if ni.title
    ]
    logger.info("News bundle: %d items across categories", len(all_news))

    # ── ApeWisdom trending (Reddit/WSB sentiment) ──
    ape_pack = fetch_apewisdom_trending(limit=25)
    logger.info("ApeWisdom: %d trending tickers", len(ape_pack.items))

    # ── Social sentiment via Brave (Reddit) ──
    shortlist_tickers = [c.ticker for c in shortlisted[:20]]
    brave_sentiment = fetch_social_sentiment_brave(
        brave, shortlist_tickers, max_queries=_BUDGET_SOCIAL,
    )
    logger.info("Brave social: %d sentiment items", len(brave_sentiment))

    # ── Merge sentiment + apply gating ──
    all_sentiment: list[SentimentItem] = list(ape_pack.items) + brave_sentiment
    all_sentiment = apply_gating_policy(all_sentiment, all_news)

    # ── LLM regime summary ──
    regime = _build_regime(all_news, all_sentiment)
    logger.info("Regime: %s", regime.equity_sentiment)

    # ── Extract top news headlines (backward compat) ──
    news_headlines: list[str] = []
    seen: set[str] = set()
    for ni in all_news[:20]:
        if ni.title and ni.title not in seen:
            seen.add(ni.title)
            headline = ni.title
            if ni.snippet:
                first_sent = ni.snippet.split(". ")[0].rstrip(".")
                if len(first_sent) < 200:
                    headline = f"{ni.title} — {first_sent}"
            news_headlines.append(headline)
        if len(news_headlines) >= 10:
            break

    # ════════════════════════════════════════════════════════════════════
    # Step 2.3: Build Research Cards
    # ════════════════════════════════════════════════════════════════════
    _notify(progress_callback, f"Building research cards for {len(shortlisted)} instruments...")
    research_cards = []
    for cand in shortlisted:
        card = build_research_card(cand, all_news, all_sentiment)
        research_cards.append(card)
    logger.info("Built %d research cards", len(research_cards))

    # ── Assemble evidence ──
    assumptions = [
        f"Dynamic universe: {universe_summary.total_candidates} candidates "
        f"({universe_summary.verified_count} verified, {len(shortlisted)} shortlisted)",
        f"Asset classes: {', '.join(f'{k}={v}' for k, v in universe_summary.by_asset_class.items())}",
        f"News: {len(all_news)} items (geo={len(news_digest.geopolitics)}, "
        f"macro={len(news_digest.macro)}, earnings={len(news_digest.earnings)})",
        f"Sentiment: ApeWisdom {len(ape_pack.items)} tickers, "
        f"Brave social {len(brave_sentiment)} mentions",
        f"Brave Search budget: {brave.queries_used}/{brave.budget} queries used",
        f"Data enriched via Yahoo Finance (AUM, returns, volatility, dividends, holdings)",
    ]

    return EvidencePack(
        instruments=shortlisted,
        regime=regime,
        assumptions=assumptions,
        news_headlines=news_headlines,
        universe_summary=universe_summary,
        news_digest=news_digest,
        social_digest=ape_pack,
        research_cards=research_cards,
    )


def _build_regime(
    news_items: list[NewsItem],
    sentiment_items: list[SentimentItem],
) -> MarketRegime:
    """Use LLM to synthesize a market regime summary from all signals."""
    # Build context text from news
    news_text_parts: list[str] = []
    for ni in news_items[:25]:
        cat_tag = f"[{ni.category.value}]" if ni.category else ""
        cred_tag = f"({ni.credibility.value})" if ni.credibility else ""
        news_text_parts.append(
            f"- {cat_tag} {ni.title}: {ni.snippet[:150]} {cred_tag} ({ni.date})"
        )
    news_text = "\n".join(news_text_parts) if news_text_parts else "No news data available."

    # Sentiment summary
    sentiment_lines: list[str] = []
    # Top ApeWisdom entries
    ape_items = [s for s in sentiment_items if s.source == "apewisdom"][:10]
    if ape_items:
        sentiment_lines.append("Reddit/WSB trending (ApeWisdom):")
        for s in ape_items:
            sentiment_lines.append(
                f"  {s.ticker}: {s.mentions} mentions, {s.upvotes} upvotes (rank #{s.rank})"
            )
    # Brave Reddit
    brave_items = [s for s in sentiment_items if s.source == "brave_reddit"][:10]
    if brave_items:
        sentiment_lines.append("Reddit mentions (Brave Search):")
        for s in brave_items:
            sentiment_lines.append(f"  {s.ticker}: {s.mentions} mentions [{s.gating_status.value}]")

    sentiment_text = "\n".join(sentiment_lines) if sentiment_lines else "No sentiment data available."

    user_msg = (
        f"Recent market intelligence:\n{news_text}\n\n"
        f"Retail/social sentiment:\n{sentiment_text}\n\n"
        f"Produce the JSON regime summary."
    )

    try:
        parsed = llm_client.complete_json(
            system=REGIME_SYSTEM_PROMPT,
            user=user_msg,
            temperature=0.2,
        )
        return MarketRegime(
            summary=parsed.get("summary", ""),
            rate_direction=parsed.get("rate_direction", "stable"),
            inflation_trend=parsed.get("inflation_trend", "stable"),
            equity_sentiment=parsed.get("equity_sentiment", "neutral"),
            recession_probability=parsed.get("recession_probability", "low"),
            sources=parsed.get("sources", []),
        )
    except Exception as exc:
        logger.warning("Regime LLM failed, using empty regime: %s", exc)
        return MarketRegime()
