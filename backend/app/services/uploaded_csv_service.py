"""Utilities for selecting and loading the latest uploaded CSV file.

Supports both AI-categorised CSVs (with direction/spending_type columns)
and legacy CSVs parsed by the rule-based CSVParser.
"""

import csv as csv_module
import json as json_module
from pathlib import Path
from typing import Optional

from app.services.csv_parser import CSVParser

BASE_DIR = Path(__file__).resolve().parents[2]
UPLOAD_DIR = BASE_DIR / "uploads"

# Default currency for uploaded CSVs when no metadata is available
DEFAULT_CSV_CURRENCY = "AED"


def get_latest_uploaded_csv_path(
    user_id: Optional[int] = None,
    *,
    include_generic: bool = True,
) -> Optional[Path]:
    """
    Return the most recent uploaded CSV path.

    Selection rules:
    - If user_id is provided, prefer that user's uploads (`user_<id>_*.csv`).
    - If no user upload exists and include_generic=True, fallback to generic uploads (`upload_*.csv`).
    - If user_id is None, use newest CSV from uploads directory.
    """
    if not UPLOAD_DIR.exists():
        return None

    if user_id is None:
        all_csv = list(UPLOAD_DIR.glob("*.csv"))
        if not all_csv:
            return None
        return max(all_csv, key=lambda p: p.stat().st_mtime)

    user_files = list(UPLOAD_DIR.glob(f"user_{user_id}_*.csv"))
    if user_files:
        return max(user_files, key=lambda p: p.stat().st_mtime)

    if include_generic:
        generic_files = list(UPLOAD_DIR.glob("upload_*.csv"))
        if generic_files:
            return max(generic_files, key=lambda p: p.stat().st_mtime)

    return None


def load_csv_transactions(path: Path) -> list[dict]:
    """Parse transactions from a CSV file path.

    Auto-detects whether the CSV was produced by the AI parser or is a raw
    bank statement that needs the rule-based CSVParser.
    """
    if _is_ai_categorised(path):
        return _load_ai_csv(path)

    # Legacy: use rule-based parser
    parser = CSVParser(csv_path=str(path))
    return parser.parse()


def read_csv_currency(path: Path) -> str:
    """Read the detected currency from the sidecar metadata file.

    Returns the currency code (e.g. "AED", "USD", "PKR") or the default.
    """
    meta_path = path.with_suffix(".csv.meta.json")
    if meta_path.exists():
        try:
            meta = json_module.loads(meta_path.read_text(encoding="utf-8"))
            return meta.get("currency", DEFAULT_CSV_CURRENCY)
        except Exception:
            pass
    return DEFAULT_CSV_CURRENCY


def _is_ai_categorised(path: Path) -> bool:
    """Check if a CSV was produced by the AI parser (has direction column)."""
    try:
        with open(path, newline="", encoding="utf-8") as fh:
            reader = csv_module.DictReader(fh)
            first = next(reader, None)
            return first is not None and "direction" in first
    except Exception:
        return False


def _load_ai_csv(path: Path) -> list[dict]:
    """Load an AI-categorised CSV into the format expected by the old pipeline.

    AI CSV columns: date, name, amount (signed), category, spending_type, direction
    """
    rows: list[dict] = []
    with open(path, newline="", encoding="utf-8") as fh:
        for row in csv_module.DictReader(fh):
            try:
                amount = float(row.get("amount", "0").replace(",", ""))
            except (ValueError, TypeError):
                continue
            rows.append({
                "date": row.get("date", ""),
                "name": row.get("name", "Unknown"),
                "amount": amount,
                "category": row.get("category", "other"),
                "spending_type": row.get("spending_type", "watery"),
                "direction": row.get("direction", "expense"),
            })
    return rows


def read_csv_currency(csv_path: Path) -> str:
    """Read currency from the sidecar metadata file for a given CSV.

    Looks for `<csv_path>.meta.json` containing `{"currency": "AED"}`.
    Falls back to DEFAULT_CSV_CURRENCY if the sidecar doesn't exist.
    """
    meta_path = csv_path.with_suffix(".csv.meta.json")
    if meta_path.exists():
        try:
            data = json_module.loads(meta_path.read_text(encoding="utf-8"))
            return data.get("currency", DEFAULT_CSV_CURRENCY)
        except Exception:
            pass
    return DEFAULT_CSV_CURRENCY


def get_latest_csv_transactions(
    user_id: Optional[int] = None,
    *,
    min_rows: int = 2,
    include_generic: bool = True,
) -> tuple[Optional[list[dict]], Optional[str], Optional[Path], str]:
    """
    Resolve and load CSV transactions.

    Returns: (transactions, source, path, currency)
    - source: "uploaded" | None
    - currency: detected currency code (e.g. "AED", "USD", "PKR")
    """
    uploaded_path = get_latest_uploaded_csv_path(user_id, include_generic=include_generic)
    if uploaded_path:
        try:
            txns = load_csv_transactions(uploaded_path)
            if len(txns) >= min_rows:
                currency = read_csv_currency(uploaded_path)
                return txns, "uploaded", uploaded_path, currency
        except Exception:
            pass

    return None, None, None, DEFAULT_CSV_CURRENCY
