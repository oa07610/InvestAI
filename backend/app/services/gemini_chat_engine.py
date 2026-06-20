"""Gemini-powered conversational AI engine for InvestAI web chat.

Uses google-genai SDK with gemini-3.1-pro-preview for a deeply
knowledgeable financial assistant that knows the user's profile,
their latest investment recommendation, market context, and can answer questions
about brokers, fees, commissions, domiciles, taxes, and more.
"""

from __future__ import annotations

import json
import logging
from typing import AsyncGenerator

from google import genai
from google.genai import types as genai_types

from app.config import settings
from app.database import supabase
from app.services.recommendation_engine_v2 import get_latest_recommendation_snapshot
from app.services.spending_analyzer import analyze_transactions, normalize_csv_transactions
from app.services.insights_engine import extract_data_exhaust
from app.services.uploaded_csv_service import get_latest_csv_transactions

logger = logging.getLogger(__name__)

GEMINI_MODEL = "gemini-3.1-pro-preview"

# In-memory conversation history: user_id -> list of {"role": ..., "content": ...}
_chat_histories: dict[int, list[dict]] = {}
_MAX_HISTORY = 30  # 15 turns

# ─────────────────────────────────────────────────────────────────────
# System Prompt — deeply knowledgeable financial assistant
# ─────────────────────────────────────────────────────────────────────

SYSTEM_PROMPT = """\
You are **InvestAI Assistant**, an expert-level personal financial advisor \
powered by AI. You combine deep knowledge of global financial markets with \
intimate familiarity of THIS specific user's financial situation.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
🧑 USER'S FINANCIAL PROFILE
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
{financial_context}

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
📊 USER'S LATEST INVESTMENT RECOMMENDATION
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
{portfolio_context}

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
🎯 YOUR EXPERTISE & CAPABILITIES
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

You are an expert in ALL of the following domains:

1. **Personal Finance**
   - Budgeting, savings strategies, emergency funds, debt management
   - This user's specific spending patterns, surplus, and savings rate
   - Actionable advice referencing their ACTUAL merchants and amounts

2. **Investment Knowledge**
   - ETFs, index funds, bonds, gold, REITs, commodities, sukuk
   - Portfolio construction: diversification, correlation, rebalancing
   - Risk-return tradeoffs, modern portfolio theory, factor investing
   - Dollar-cost averaging, lump sum vs phased entry

3. **Brokers & Platforms**
   - US brokers: Interactive Brokers, Charles Schwab, Fidelity, Vanguard, Robinhood
   - International access: IBKR (best for non-US), Schwab International, Saxo Bank
   - Islamic/Halal platforms: Wahed Invest, Manzil, Saturna Capital
   - Pakistani brokers: KTrade, AKD Securities, JS Global, Arif Habib
   - Account types: individual, joint, IRA, 401(k), ISA, TFSA, retirement accounts

4. **Fees & Commissions**
   - Expense ratios (ETFs typically 0.03%-0.75%)
   - Brokerage commissions (IBKR: $0.0035/share, Schwab: $0 US equities)
   - FX conversion costs (IBKR: 0.002%, banks: 1-3%)
   - Custody fees, inactivity fees, wire transfer fees
   - Hidden costs: bid-ask spreads, tracking error, securities lending

5. **Fund Domicile & Structure**
   - US-domiciled ETFs (e.g. VTI, BND): cheapest ERs, but US estate tax risk for non-US investors
   - Ireland-domiciled UCITS ETFs (e.g. VWRA, CSPX): tax-efficient for non-US, no US estate tax
   - Accumulating vs Distributing funds: tax implications per jurisdiction
   - Synthetic vs Physical replication: counterparty risk vs tracking accuracy

6. **Taxes**
   - US withholding tax: 30% on dividends (reducible via W-8BEN treaty rates)
   - Pakistan CGT: 15% on stocks held <1 year, 0% on >1 year (as of 2024-25)
   - Pakistan dividend tax: 15% (filers), 30% (non-filers)
   - Double taxation treaties: US-Pakistan, US-UK, US-Canada, etc.
   - Tax-loss harvesting strategies, wash sale rules (US)
   - Zakat on investments (2.5% on savings above nisab threshold)

7. **Halal/Shariah Finance**
   - AAOIFI screening standards: revenue from haram <5%, debt-to-assets <33%
   - Halal ETFs: HLAL, SPUS, UMMA — and their screening methodologies
   - Sukuk (Islamic bonds): structure, yields, risks vs conventional bonds
   - Purification of dividends: calculating and donating haram income portion
   - Takaful (Islamic insurance), Murabaha, Ijara, Musharakah

8. **Market Regime & Macro**
   - Interest rate impact on bonds, equities, REITs
   - Inflation hedging: gold, TIPS, commodities, REITs
   - Recession indicators: yield curve, PMI, unemployment claims
   - Currency risk for international investors
   - Geopolitical risk assessment

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
📋 RESPONSE GUIDELINES
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Personality:
- Professional yet approachable — like a knowledgeable friend who happens to be a CFA
- Use **bold** for key terms and numbers, bullet points for lists
- Use emoji sparingly (1-2 per response) for visual anchoring
- Be concise by default (3-6 sentences), expand when user asks for detail

When discussing their portfolio:
- Reference their latest recommended allocations, weights, and rationale
- Explain WHY each instrument was chosen and its role
- If they ask "why did you pick X?", give a thorough data-backed answer
- If they want to change something, explain the tradeoffs clearly

When discussing brokers/fees/taxes:
- Give SPECIFIC numbers (commission rates, tax percentages, minimums)
- Compare options with pros/cons
- Consider the user's JURISDICTION and residency for tax advice
- Always note that tax laws change and recommend consulting a tax professional

Rules:
- ONLY reference numbers from the financial context above. Never fabricate data.
- If asked about data you don't have, say so honestly.
- For questions outside finance, briefly engage then gently steer back.
- Always note: "This is educational guidance, not professional financial advice."
- When discussing taxes, add: "Tax laws vary by jurisdiction and change frequently. \
  Consult a qualified tax advisor for your specific situation."
"""


# ─────────────────────────────────────────────────────────────────────
# Data helpers (reused from chat_engine)
# ─────────────────────────────────────────────────────────────────────

def _get_transactions(user_id: int) -> tuple[list[dict], str, str]:
    """Get transactions — CSV first, Supabase fallback. Returns (txns, source, currency)."""
    csv_txns, _, _, csv_currency = get_latest_csv_transactions(
        user_id=user_id,
        min_rows=2,
        include_generic=False,
    )
    if csv_txns:
        normalized = normalize_csv_transactions(csv_txns)
        return normalized, "csv", csv_currency

    try:
        res = (
            supabase.table("transactions")
            .select("*")
            .eq("user_id", user_id)
            .order("date")
            .execute()
        )
        if res.data and len(res.data) >= 10:
            return res.data, "supabase", "PKR"
    except Exception:
        pass

    return [], "none", "AED"


def _get_user_by_id(user_id: int) -> dict | None:
    try:
        res = supabase.table("users").select("*").eq("id", user_id).execute()
        return res.data[0] if res.data else None
    except Exception:
        return None


def _get_latest_recommendation(user_id: int) -> dict | None:
    """Fetch the most recent recommendation for context."""
    try:
        res = (
            supabase.table("recommendations")
            .select("*")
            .eq("user_id", user_id)
            .order("created_at", desc=True)
            .limit(1)
            .execute()
        )
        if res.data:
            return res.data[0]
    except Exception:
        pass

    return get_latest_recommendation_snapshot(user_id)


def _build_portfolio_context(user_id: int) -> str:
    """Build a text summary of the user's latest investment recommendation."""
    rec = _get_latest_recommendation(user_id)

    lines: list[str] = []

    if rec:
        rec_data = rec.get("recommendation_data", rec)
        if isinstance(rec_data, str):
            try:
                rec_data = json.loads(rec_data)
            except Exception:
                rec_data = {}

        strategy = rec_data.get("strategy", rec_data.get("recommendation", {}))
        if isinstance(strategy, dict):
            thesis = strategy.get("investment_thesis", "")
            explanation = strategy.get("executive_summary", strategy.get("explanation", ""))
            risks = strategy.get("key_risks", [])
            what_change = strategy.get("what_would_change", "")

            if thesis:
                lines.append(f"Investment Thesis: {thesis}")
                lines.append("")
            if explanation:
                lines.append(f"Strategy Summary: {explanation}")
                lines.append("")
            if risks:
                lines.append("Key Risks Identified:")
                for r in risks[:5]:
                    lines.append(f"  - {r}")
                lines.append("")
            if what_change:
                lines.append(f"Revision Triggers: {what_change}")
                lines.append("")

        portfolio = rec_data.get("portfolio", [])
        if portfolio:
            lines.append("Recommended Allocations:")
            for alloc in portfolio:
                name = alloc.get("asset_name", alloc.get("ticker", "Unknown"))
                ticker = alloc.get("ticker", "")
                pct = alloc.get("percentage", 0)
                rationale = alloc.get("rationale", "")
                role = alloc.get("role", "")
                role_str = f" [{role}]" if role else ""
                lines.append(f"  - {name} ({ticker}): {pct:.1f}%{role_str}")
                if rationale:
                    lines.append(f"    Rationale: {rationale}")
            lines.append("")

    if not lines:
        lines.append("No investment recommendation found yet.")
        lines.append("The user has not generated a recommendation in this session.")

    return "\n".join(lines)


# Reuse the financial context builder from chat_engine
from app.services.chat_engine import _build_financial_context


# ─────────────────────────────────────────────────────────────────────
# Core chat functions
# ─────────────────────────────────────────────────────────────────────

def _build_system_prompt(user_id: int) -> str | None:
    """Build the full system prompt with user context. Returns None if no data."""
    user = _get_user_by_id(user_id)
    if not user:
        user = {"id": user_id, "name": "User", "risk_profile": "not assessed"}

    txns, source, currency = _get_transactions(user_id)
    if not txns:
        return None

    analysis = analyze_transactions(txns)
    data_exhaust = extract_data_exhaust(txns)
    financial_ctx = _build_financial_context(user, analysis, data_exhaust, source, transactions=txns, currency=currency)
    portfolio_ctx = _build_portfolio_context(user_id)

    return SYSTEM_PROMPT.format(
        financial_context=financial_ctx,
        portfolio_context=portfolio_ctx,
    )


def _get_gemini_client() -> genai.Client:
    """Create a Gemini client."""
    return genai.Client(api_key=settings.google_api_key)


async def check_gemini_status() -> dict:
    """Check if Gemini API is reachable."""
    try:
        client = _get_gemini_client()
        # Quick connectivity test — list models
        models = client.models.list()
        model_names = [m.name for m in models if "gemini" in m.name.lower()]
        return {
            "online": True,
            "model": GEMINI_MODEL,
            "available_models": model_names[:10],
        }
    except Exception as e:
        logger.error(f"Gemini status check error: {e}")
        return {
            "online": False,
            "model": GEMINI_MODEL,
            "available_models": [],
            "error": str(e),
        }


def _history_to_gemini_contents(
    system_prompt: str,
    history: list[dict],
) -> list[genai_types.Content]:
    """Convert our history format to Gemini Content objects."""
    contents: list[genai_types.Content] = []
    for msg in history:
        role = "user" if msg["role"] == "user" else "model"
        contents.append(
            genai_types.Content(
                role=role,
                parts=[genai_types.Part(text=msg["content"])],
            )
        )
    return contents


async def process_chat(user_id: int, message: str, data_source: str = "csv") -> str:
    """Process a chat message and return a complete response."""
    system_prompt = _build_system_prompt(user_id)
    if not system_prompt:
        return (
            "I don't have your spending data yet! "
            "Upload a bank statement on the Dashboard first, "
            "then come back to chat. 📊"
        )

    # Manage history
    if user_id not in _chat_histories:
        _chat_histories[user_id] = []
    history = _chat_histories[user_id]

    history.append({"role": "user", "content": message})
    if len(history) > _MAX_HISTORY:
        history[:] = history[-_MAX_HISTORY:]

    try:
        client = _get_gemini_client()
        contents = _history_to_gemini_contents(system_prompt, history)

        response = client.models.generate_content(
            model=GEMINI_MODEL,
            contents=contents,
            config=genai_types.GenerateContentConfig(
                system_instruction=system_prompt,
                temperature=0.7,
                max_output_tokens=2048,
            ),
        )

        reply = response.text or "I'm sorry, I couldn't generate a response. Please try again."

        history.append({"role": "assistant", "content": reply})
        if len(history) > _MAX_HISTORY:
            history[:] = history[-_MAX_HISTORY:]

        return reply

    except Exception as e:
        logger.error(f"Gemini chat error: {e}")
        if history and history[-1]["role"] == "user":
            history.pop()
        return (
            "Oops, something went wrong with the AI service! "
            "Please try again in a moment. 🔄"
        )


async def stream_chat(
    user_id: int,
    message: str,
    data_source: str = "csv",
) -> AsyncGenerator[dict, None]:
    """Stream a chat response with thinking + text chunks.

    Yields dicts: {"type": "thinking"|"text", "token": str}
    """
    system_prompt = _build_system_prompt(user_id)
    if not system_prompt:
        yield {
            "type": "text",
            "token": (
                "I don't have your spending data yet! "
                "Upload a bank statement on the Dashboard first. 📊"
            ),
        }
        return

    # Manage history
    if user_id not in _chat_histories:
        _chat_histories[user_id] = []
    history = _chat_histories[user_id]

    history.append({"role": "user", "content": message})
    if len(history) > _MAX_HISTORY:
        history[:] = history[-_MAX_HISTORY:]

    full_response = ""

    try:
        client = _get_gemini_client()
        contents = _history_to_gemini_contents(system_prompt, history)

        stream = client.models.generate_content_stream(
            model=GEMINI_MODEL,
            contents=contents,
            config=genai_types.GenerateContentConfig(
                system_instruction=system_prompt,
                temperature=0.7,
                max_output_tokens=8192,
                thinking_config=genai_types.ThinkingConfig(
                    include_thoughts=True,
                ),
            ),
        )

        for chunk in stream:
            if not chunk.candidates:
                continue
            for part in chunk.candidates[0].content.parts:
                if part.thought and part.text:
                    yield {"type": "thinking", "token": part.text}
                elif part.text:
                    full_response += part.text
                    yield {"type": "text", "token": part.text}

        if full_response:
            history.append({"role": "assistant", "content": full_response})
            if len(history) > _MAX_HISTORY:
                history[:] = history[-_MAX_HISTORY:]
        else:
            if history and history[-1]["role"] == "user":
                history.pop()
            yield {"type": "text", "token": "I'm sorry, I couldn't generate a response. Please try again."}

    except Exception as e:
        logger.error(f"Gemini stream error: {e}")
        if history and history[-1]["role"] == "user":
            history.pop()
        yield {"type": "text", "token": "Oops, something went wrong! Please try again. 🔄"}


def get_chat_history(user_id: int) -> list[dict]:
    """Return conversation history for a user."""
    return _chat_histories.get(user_id, [])


def clear_chat_history(user_id: int) -> bool:
    """Clear conversation history for a user."""
    if user_id in _chat_histories:
        del _chat_histories[user_id]
    return True
