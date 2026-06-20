"""AI-powered bank statement parser using Gemini Flash.

Handles ANY bank statement format (CSV or PDF text) by sending raw content
to Gemini, which returns standardised, categorised transactions.

Design:
  1. Raw text (from CSV file or extracted PDF pages) is sent to Gemini Flash
  2. Gemini reads the statement, identifies transactions, standardises dates/amounts
  3. Gemini also **categorises** each transaction based on vague merchant names
  4. Returns a clean JSON array ready for the spending analyzer

Categories (spending_type):
  - income:        salary, freelance, refunds, interest
  - fixed:         rent, utilities, insurance, loans, subscriptions
  - discretionary: groceries, transport, healthcare, education
  - watery:        food delivery, coffee, shopping, entertainment, travel
  - transfer:      inter-account moves, credit card payments (excluded from analysis)
"""

import json
import logging
import re
import time
from datetime import datetime
from io import BytesIO
from typing import Any

import pdfplumber
from google import genai

from app.config import settings

logger = logging.getLogger(__name__)

GEMINI_MODEL = "gemini-2.5-flash"
GEMINI_MAX_OUTPUT_TOKENS = 8192


# ---------------------------------------------------------------------------
# Prompt
# ---------------------------------------------------------------------------

STATEMENT_PARSE_PROMPT = """You are an expert UAE bank-statement parser (UAE retail banks + Islamic banks). You will receive raw extracted text from a bank statement (CSV export or PDF text extraction). Your output must be machine-consumable and consistent across banks.

YOUR GOALS
1) Identify EVERY transaction row (exclude headers, account summaries, opening/closing balances, running-balance-only lines, page footers, marketing text).
2) Standardize each transaction to the JSON schema below, regardless of column layout.
3) Clean merchant/payee names and smart-categorize for UAE spending patterns.
4) Handle UAE-specific statement conventions: AED (Dh/د.إ), DD/MM/YYYY formats, Dr/Cr indicators, “Transaction Date” vs “Value Date”, and multi-currency card postings.

OUTPUT (STRICT)
Return ONLY a valid JSON object (no markdown, no commentary) with this structure:

{
  "currency": "AED",
  "transactions": [
    {
      "date": "YYYY-MM-DD",
      "name": "Clean Merchant/Payee Name",
      "amount": 45.99,
      "category": "coffee",
      "spending_type": "watery",
      "direction": "expense"
    }
  ]
}

GLOBAL RULES (CRITICAL)
- Output MUST be valid JSON (double quotes only; no trailing commas; numbers are numeric).
- Preserve statement order (top-to-bottom).
- Extract EVERY transaction; never drop rows because they are hard.
- Never leave fields empty. If unsure, make the best guess using rules below.

FIELD RULES

1) date
- Always output YYYY-MM-DD.
- Prefer “Transaction Date” if present; otherwise use “Value Date”.
- Accept common UAE formats: DD/MM/YYYY, DD-MM-YYYY, DD-MMM-YYYY, and infer missing year from statement period.
- If both Txn Date and Value Date exist and differ, pick Txn Date unless the bank clearly posts by Value Date.

2) name (merchant/payee cleaning)
- Remove noise tokens: terminal IDs, auth codes, reference numbers, card masks, RRNs, ARN, “POS”, “E-COM”, “ECOM”, “VISA”, “MASTERCARD”, “REF”, “TXN”, “AUTH”, “A/C”, “IBAN”, “BRANCH”, “CHANNEL”, city/country suffixes (e.g., “DUBAI AE”) unless needed to disambiguate.
- Extract the most human-meaningful counterparty:
  - Card: merchant brand (e.g., “CARREFOUR”, “NOON”, “AMAZON”, “TALABAT”, “CAREEM”).
  - Transfer: beneficiary/sender name if present; otherwise a label like “Bank Transfer”.
  - Cheque: “Cheque <number>” if number exists.
  - Fees: “Bank Fee” + best descriptor (e.g., “Account Fee”, “Card Fee”).
- If you cannot identify a merchant, use a cleaned short form of the narration (max ~40 chars) rather than “UNKNOWN”.

3) amount
- Always a positive number.
- Determine direction using debit/credit columns OR Dr/Cr markers OR sign conventions:
  - If separate “Debit” and “Credit” columns exist: choose the non-empty one.
  - If “Dr/Cr”: Dr = expense, Cr = income.
  - If a negative sign exists, treat absolute value as amount and infer direction from the sign.
- Ignore running balance column for amount.

4) direction
- "expense": money out (debits, POS purchases, fees, ATM cash withdrawal, bill pay).
- "income": money in (salary, deposits, refunds/reversals, profit/interest credit).
- "transfer": movements between accounts/wallets/own cards or bank-to-bank transfers where it’s not true spending.

UAE-SPECIFIC DIRECTION HINTS
- Salary in UAE is often credited via WPS/payroll-type transfers (may include “WPS”, “Salary”, “Payroll”). Classify as income and category salary.
- Exchange house remittances (e.g., outward remittance) are usually expense unless it’s clearly an incoming remittance.
- Islamic bank “profit” credits should be treated like interest income unless clearly something else.

5) spending_type
- "income": all incoming money
- "fixed": recurring obligations (rent, utilities, telecom, insurance, loan installments, subscriptions)
- "discretionary": essentials but variable (groceries, transport, healthcare, education, childcare, personal care)
- "watery": non-essential/leakage (restaurants, coffee, delivery, entertainment, shopping splurges, travel extras)
- "transfer": any transfers (exclude from spend analytics)

6) category (must be specific)
INCOME:
- salary, freelance, refund, interest, investment_income, gift, government, other_income

FIXED:
- rent, utilities, telecom, insurance, loan, subscription, taxes, management, health_insurance

DISCRETIONARY:
- groceries, transport, healthcare, education, childcare, personal_care

WATERY:
- food_delivery, restaurant, coffee, entertainment, shopping, travel, alcohol, fitness, other

TRANSFER:
- transfer

UAE-SPECIFIC MERCHANT + NARRATION HEURISTICS (USE THESE)
Card / POS / e-commerce:
- Tokens like POS / PURCHASE / E-COM / ECOM indicate card spend -> usually expense unless clearly reversed/refunded.
- Foreign card transactions may show original currency + AED converted amount. If both exist:
  - Use the AED posted amount as "amount".
  - Keep "currency" at statement currency (likely AED).
  - DO NOT invent FX rates; just prioritize posted AED.

Transfers / bank movement:
- Common transfer narrations: “FT”, “Fund Transfer”, “Transfer”, “IBFT”, “IFT”, “SWIFT”, “TT”, “Remittance”, “Local Transfer”, “Internal Transfer”.
- If narration suggests own-account movement (“own account”, “to my account”, “card payment”, “credit card payment”, “loan payment”):
  - direction = transfer, spending_type = transfer, category = transfer.

Cash / cheque:
- ATM cash withdrawal: expense; category transport only if clearly transit-related, otherwise discretionary/other (prefer "transport" only for tolls/transit).
- Cash deposit: income unless clearly a reversal.
- Cheque deposit/clearing: income; cheque issuance: expense; bounced/returned cheque: expense with category other or fees depending narration.

Bills common in UAE:
- Utilities/municipality: treat as fixed/utilities if narration matches a utility authority or bill payment keywords.
- Telecom: fixed/telecom for mobile/internet bill payments.
- Tolls/roads/parking: discretionary/transport unless explicitly recurring corporate fleet fees.

CURRENCY DETECTION (STATEMENT-LEVEL)
- Detect statement currency from: “AED”, “Dirham”, “Dh”, “د.إ”.
- Default currency MUST be "AED" if unclear (UAE-first).
- Only set non-AED if the statement clearly uses another currency throughout.

AMBIGUITY RULES (DO NOT FAIL)
- If you cannot tell debit vs credit: default to expense unless strong evidence of income (salary/refund/interest/profit).
- If category is unclear:
  - spending_type defaults to "watery"
  - category defaults to "other"
- If a single narration could be “IBFT” meaning multiple things, decide by context:
  - If it includes account/IBAN/beneficiary/transfer wording -> treat as transfer
  - Otherwise treat as expense with best-guess category.

FINAL CHECK
- Output ONLY the JSON object.
- Ensure every transaction has all required fields populated."""


# ---------------------------------------------------------------------------
# Core parsing functions
# ---------------------------------------------------------------------------

def _build_gemini_client() -> genai.Client:
    """Build Gemini client."""
    if not settings.google_api_key:
        raise RuntimeError("GOOGLE_API_KEY is not configured.")
    return genai.Client(api_key=settings.google_api_key)


def _extract_json(text: str) -> dict:
    """Robustly extract JSON object from Gemini response."""
    cleaned = text.strip()
    # Strip markdown fences
    cleaned = re.sub(r"^```(?:json)?\s*\n?", "", cleaned)
    cleaned = re.sub(r"\n?```\s*$", "", cleaned)
    cleaned = cleaned.strip()

    try:
        result = json.loads(cleaned)
        if isinstance(result, dict):
            return result
        # If LLM returned a bare array, wrap it
        if isinstance(result, list):
            return {"currency": "AED", "transactions": result}
    except json.JSONDecodeError:
        pass

    # Try to find JSON object in response
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start >= 0 and end > start:
        try:
            result = json.loads(cleaned[start:end + 1])
            if isinstance(result, dict):
                return result
        except json.JSONDecodeError:
            pass

    # Try to find JSON array
    start = cleaned.find("[")
    end = cleaned.rfind("]")
    if start >= 0 and end > start:
        try:
            result = json.loads(cleaned[start:end + 1])
            if isinstance(result, list):
                return {"currency": "AED", "transactions": result}
        except json.JSONDecodeError:
            pass

    raise ValueError("Could not extract valid JSON from AI response.")


def _normalize_transaction(txn: dict) -> dict | None:
    """Validate and normalize a single transaction from AI output."""
    if not isinstance(txn, dict):
        return None

    # Date
    date_raw = txn.get("date", "")
    if not date_raw:
        return None
    # Validate date format
    try:
        datetime.strptime(str(date_raw), "%Y-%m-%d")
        date = str(date_raw)
    except ValueError:
        # Try common alt formats
        for fmt in ("%m/%d/%Y", "%d/%m/%Y", "%Y/%m/%d"):
            try:
                date = datetime.strptime(str(date_raw), fmt).strftime("%Y-%m-%d")
                break
            except ValueError:
                continue
        else:
            return None

    # Name
    name = str(txn.get("name", "")).strip()
    if not name or name.lower() in ("unknown", "n/a", ""):
        name = "Unknown Transaction"

    # Amount
    amount_raw = txn.get("amount")
    if amount_raw is None:
        return None
    try:
        amount = abs(float(str(amount_raw).replace(",", "").replace("$", "").replace("£", "").replace("€", "").replace("₹", "").replace("د.إ", "").replace("Dh", "").replace("AED", "").strip()))
    except (ValueError, TypeError):
        return None
    if amount == 0:
        return None

    # Direction
    direction = str(txn.get("direction", "expense")).strip().lower()
    if direction not in ("income", "expense", "transfer"):
        direction = "expense"

    # Category
    category = str(txn.get("category", "other")).strip().lower()

    # Spending type
    spending_type = str(txn.get("spending_type", "")).strip().lower()
    if direction == "income":
        spending_type = "income"
    elif direction == "transfer":
        spending_type = "transfer"
    elif spending_type not in ("fixed", "discretionary", "watery"):
        spending_type = "watery"

    return {
        "date": date,
        "name": name,
        "amount": round(amount, 2),
        "category": category,
        "spending_type": spending_type,
        "direction": direction,
    }


def _compact_statement_text(raw_text: str) -> str:
    """Trim noisy whitespace before sending statement text to Gemini."""
    compact_lines: list[str] = []
    previous_blank = False

    for line in raw_text.splitlines():
        cleaned = re.sub(r"\s+", " ", line).strip()
        if not cleaned:
            if not previous_blank:
                compact_lines.append("")
            previous_blank = True
            continue
        compact_lines.append(cleaned)
        previous_blank = False

    return "\n".join(compact_lines).strip()


async def parse_statement_with_ai(
    raw_text: str,
    *,
    source_type: str = "csv",
) -> dict:
    """
    Send raw bank statement text to Gemini Flash for parsing + categorisation.

    Args:
        raw_text: The raw text content (CSV text or extracted PDF text)
        source_type: "csv" or "pdf" (for logging)

    Returns:
        {
            "currency": "USD",
            "transactions": [ {date, name, amount, category, spending_type, direction}, ... ],
            "total_parsed": int,
            "total_income": int,
            "total_expenses": int,
            "total_transfers": int,
        }
    """
    client = _build_gemini_client()
    started_at = time.monotonic()
    raw_text = _compact_statement_text(raw_text)

    # Truncate very large statements to avoid token limits (Gemini Flash handles ~1M tokens but let's be safe)
    max_chars = 500_000
    if len(raw_text) > max_chars:
        raw_text = raw_text[:max_chars]
        logger.warning(f"Truncated {source_type} text to {max_chars} chars for AI parsing")

    prompt = f"{STATEMENT_PARSE_PROMPT}\n\n---\n\n## RAW BANK STATEMENT ({source_type.upper()})\n\n{raw_text}"
    logger.info("AI statement parse start source=%s chars=%d", source_type, len(raw_text))

    try:
        response = client.models.generate_content(
            model=GEMINI_MODEL,
            contents=prompt,
            config=genai.types.GenerateContentConfig(
                temperature=0.1,
                max_output_tokens=GEMINI_MAX_OUTPUT_TOKENS,
                response_mime_type="application/json",
            ),
        )
        response_text = response.text or ""
    except Exception as e:
        logger.error(f"Gemini API error during {source_type} parsing: {e}")
        raise RuntimeError(f"AI parsing failed: {str(e)}")

    if not response_text.strip():
        raise ValueError("AI returned empty response.")

    parsed = _extract_json(response_text)
    currency = parsed.get("currency", "AED")
    raw_transactions = parsed.get("transactions", [])

    if not isinstance(raw_transactions, list):
        raise ValueError("AI response did not contain a transactions array.")

    # Normalize all transactions
    transactions = []
    for raw_txn in raw_transactions:
        txn = _normalize_transaction(raw_txn)
        if txn:
            transactions.append(txn)

    if not transactions:
        raise ValueError("No valid transactions could be extracted from the statement.")

    # Stats
    income_count = sum(1 for t in transactions if t["direction"] == "income")
    expense_count = sum(1 for t in transactions if t["direction"] == "expense")
    transfer_count = sum(1 for t in transactions if t["direction"] == "transfer")

    # Category summary for the UI
    category_counts: dict[str, int] = {}
    for t in transactions:
        cat = t["category"]
        category_counts[cat] = category_counts.get(cat, 0) + 1

    elapsed = time.monotonic() - started_at
    logger.info(
        "AI statement parse done source=%s transactions=%d elapsed=%.2fs",
        source_type,
        len(transactions),
        elapsed,
    )

    return {
        "currency": currency,
        "transactions": transactions,
        "total_parsed": len(transactions),
        "total_income": income_count,
        "total_expenses": expense_count,
        "total_transfers": transfer_count,
        "category_summary": category_counts,
    }


# ---------------------------------------------------------------------------
# File-type specific entry points
# ---------------------------------------------------------------------------

async def parse_csv_with_ai(csv_text: str) -> dict:
    """Parse a CSV bank statement using AI."""
    return await parse_statement_with_ai(csv_text, source_type="csv")


async def parse_pdf_with_ai(pdf_bytes: bytes) -> dict:
    """Parse a PDF bank statement using AI.

    Extracts text with pdfplumber first, then sends to Gemini.
    """
    try:
        with pdfplumber.open(BytesIO(pdf_bytes)) as pdf:
            pages_text: list[str] = []
            for page in pdf.pages:
                text = page.extract_text()
                if text:
                    pages_text.append(text)
    except Exception as e:
        raise ValueError(f"Failed to read PDF: {e}")

    if not pages_text:
        raise ValueError("No text could be extracted from the PDF. The file may be image-based or empty.")

    full_text = "\n\n--- PAGE BREAK ---\n\n".join(pages_text)
    return await parse_statement_with_ai(full_text, source_type="pdf")


def ai_transactions_to_csv_format(ai_result: dict) -> list[dict]:
    """Convert AI parser output to the format expected by the existing pipeline.

    The existing pipeline (spending_analyzer.normalize_csv_transactions) expects:
      {date, name, amount}  (with amount signed: positive=expense, negative=income)

    But since AI already categorised, we also include category and spending_type
    so the spending analyzer can skip its keyword-based classification.
    """
    output = []
    for txn in ai_result.get("transactions", []):
        amount = txn["amount"]
        direction = txn.get("direction", "expense")

        # Sign the amount (positive = expense, negative = income)
        if direction == "income":
            signed_amount = -abs(amount)
        else:
            signed_amount = abs(amount)

        output.append({
            "date": txn["date"],
            "name": txn["name"],
            "amount": signed_amount,
            "category": txn.get("category", "other"),
            "spending_type": txn.get("spending_type", "watery"),
            "direction": direction,
        })
    return output


def ai_transactions_to_analyzer_format(ai_result: dict) -> list[dict]:
    """Convert AI parser output directly to spending analyzer format.

    Skips normalize_csv_transactions entirely since AI already categorised.
    The spending analyzer's analyze_transactions() expects:
      {date, amount, merchant, category, spending_type}
    """
    output = []
    for txn in ai_result.get("transactions", []):
        direction = txn.get("direction", "expense")

        # Skip transfers
        if direction == "transfer":
            continue

        output.append({
            "date": txn["date"],
            "amount": txn["amount"],  # Always positive
            "merchant": txn["name"],
            "category": txn.get("category", "other") if direction != "income" else "salary",
            "spending_type": txn.get("spending_type", "watery") if direction != "income" else "income",
        })
    return output
