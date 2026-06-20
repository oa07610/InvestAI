"""CSV and PDF file upload endpoints for user bank statements.

Both CSV and PDF uploads are processed by the unified AI statement parser
(Gemini Flash) which handles any format and smart-categorises transactions.
"""

import csv as csv_module
import io as io_module
import json as json_module
import logging
import os
import uuid
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import JSONResponse

from app.services.ai_statement_parser import (
    parse_csv_with_ai,
    parse_pdf_with_ai,
    ai_transactions_to_csv_format,
)
from app.services.csv_parser import CSVParser
from app.services.gemini_chat_engine import clear_chat_history
from app.services.uploaded_csv_service import get_latest_uploaded_csv_path

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/upload", tags=["Upload"])

# Upload directory configuration
UPLOAD_DIR = Path(__file__).parent.parent.parent / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)

# File constraints
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10MB
ALLOWED_CSV_EXTENSIONS = {".csv"}
ALLOWED_PDF_EXTENSIONS = {".pdf"}
DEFAULT_CSV_USER_ID = 1

# Columns written into the AI-categorised CSV
AI_CSV_FIELDNAMES = ["date", "name", "amount", "category", "spending_type", "direction"]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _save_ai_transactions_as_csv(
    transactions: list[dict],
    user_id: int,
    currency: str = "AED",
) -> tuple[Path, str, str]:
    """Persist AI-parsed transactions as a CSV and return (path, filename, upload_id).

    Also writes a sidecar `<filename>.meta.json` with detected currency.
    """
    unique_id = str(uuid.uuid4())
    filename = f"user_{user_id}_{unique_id}.csv"
    file_path = UPLOAD_DIR / filename

    output = io_module.StringIO()
    writer = csv_module.DictWriter(output, fieldnames=AI_CSV_FIELDNAMES)
    writer.writeheader()
    writer.writerows(transactions)

    file_path.write_text(output.getvalue(), encoding="utf-8")

    # Sidecar metadata (currency, etc.)
    meta_path = file_path.with_suffix(".csv.meta.json")
    meta_path.write_text(json_module.dumps({"currency": currency}), encoding="utf-8")

    return file_path, filename, unique_id


def _build_upload_response(
    *,
    message: str,
    filename: str,
    user_id: int,
    file_path: Path,
    upload_id: str,
    ai_result: dict,
    source_type: str,
) -> dict:
    """Build the standard rich response sent to the frontend."""
    transactions = ai_result.get("transactions", [])
    dates = sorted(t["date"] for t in transactions) if transactions else []

    # Sample transactions for the UI (first 10)
    sample = [
        {
            "date": t["date"],
            "name": t["name"],
            "amount": t["amount"],
            "category": t["category"],
            "spending_type": t["spending_type"],
            "direction": t["direction"],
        }
        for t in transactions[:10]
    ]

    return {
        "message": message,
        "filename": filename,
        "user_id": user_id,
        "file_path": str(file_path),
        "upload_id": upload_id,
        "source_type": source_type,
        "transaction_count": ai_result.get("total_parsed", len(transactions)),
        "date_range": f"{dates[0]} to {dates[-1]}" if dates else "Unknown",
        "currency": ai_result.get("currency", "AED"),
        "total_income": ai_result.get("total_income", 0),
        "total_expenses": ai_result.get("total_expenses", 0),
        "total_transfers": ai_result.get("total_transfers", 0),
        "category_summary": ai_result.get("category_summary", {}),
        "sample_transactions": sample,
    }


# ---------------------------------------------------------------------------
# CSV endpoints
# ---------------------------------------------------------------------------

@router.post("/csv")
async def upload_csv(
    file: UploadFile = File(...),
    user_id: Optional[int] = Form(None),
):
    """
    Upload a CSV bank statement.

    The file is sent to Gemini Flash which standardises the format and
    smart-categorises every transaction based on merchant names.
    """
    file_ext = os.path.splitext(file.filename)[1].lower()
    if file_ext not in ALLOWED_CSV_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid file type. Only CSV files are allowed. Got: {file_ext}",
        )

    content = await file.read()

    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=400,
            detail=f"File too large. Maximum size is {MAX_FILE_SIZE / 1024 / 1024}MB",
        )

    # Decode
    try:
        csv_text = content.decode("utf-8")
    except UnicodeDecodeError:
        try:
            csv_text = content.decode("latin-1")
        except Exception:
            raise HTTPException(
                status_code=400,
                detail="Unable to decode file. Please ensure it's a valid CSV file.",
            )

    # AI parsing
    try:
        ai_result = await parse_csv_with_ai(csv_text)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"AI parsing failed: {str(e)}")

    if ai_result["total_parsed"] < 2:
        raise HTTPException(
            status_code=400,
            detail=f"Statement must contain at least 2 transactions. Found: {ai_result['total_parsed']}",
        )

    # Save categorised transactions
    resolved_user_id = user_id if user_id is not None else DEFAULT_CSV_USER_ID
    csv_rows = ai_transactions_to_csv_format(ai_result)
    detected_currency = ai_result.get("currency", "AED")
    file_path, filename, upload_id = _save_ai_transactions_as_csv(csv_rows, resolved_user_id, currency=detected_currency)

    # Clear stale chat history so the AI rebuilds context from fresh data
    clear_chat_history(resolved_user_id)

    return JSONResponse(
        _build_upload_response(
            message="CSV parsed & categorised by AI",
            filename=filename,
            user_id=resolved_user_id,
            file_path=file_path,
            upload_id=upload_id,
            ai_result=ai_result,
            source_type="csv",
        )
    )


@router.post("/csv/preview")
async def preview_csv(file: UploadFile = File(...)):
    """
    Quick rule-based preview of CSV structure (no AI).

    Returns headers + first rows so the user can confirm this is the right file.
    """
    file_ext = os.path.splitext(file.filename)[1].lower()
    if file_ext not in ALLOWED_CSV_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid file type. Only CSV files are allowed. Got: {file_ext}",
        )

    content = await file.read()

    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=400,
            detail=f"File too large. Maximum size is {MAX_FILE_SIZE / 1024 / 1024}MB",
        )

    try:
        csv_text = content.decode("utf-8")
    except UnicodeDecodeError:
        try:
            csv_text = content.decode("latin-1")
        except Exception:
            raise HTTPException(status_code=400, detail="Unable to decode file.")

    try:
        parser = CSVParser(csv_content=csv_text)
        preview = parser.get_preview(num_rows=10)

        return JSONResponse(
            {
                "headers": preview["headers"],
                "preview_rows": preview["preview_rows"],
                "total_rows": preview["total_rows"],
                "detected_columns": preview["detected_columns"],
                "filename": file.filename,
            }
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Error reading CSV: {str(e)}")


@router.get("/csv/{user_id}/info")
async def get_uploaded_csv_info(user_id: int):
    """Get information about user's uploaded CSV file."""
    file_path = get_latest_uploaded_csv_path(user_id=user_id, include_generic=False)
    if not file_path:
        raise HTTPException(status_code=404, detail="No uploaded CSV found for this user")

    try:
        # Try loading as AI-categorised CSV first (has direction column)
        import csv as _csv

        with open(file_path, newline="", encoding="utf-8") as fh:
            reader = _csv.DictReader(fh)
            rows = list(reader)

        if rows and "direction" in rows[0]:
            dates = sorted(r["date"] for r in rows if r.get("date"))
            return JSONResponse(
                {
                    "filename": file_path.name,
                    "transaction_count": len(rows),
                    "date_range": f"{dates[0]} to {dates[-1]}" if dates else "Unknown",
                    "format": "ai_categorised",
                    "upload_date": file_path.stat().st_mtime,
                }
            )

        # Fallback: legacy CSV via CSVParser
        parser = CSVParser(csv_path=str(file_path))
        preview = parser.get_preview(num_rows=5)
        transactions = parser.parse()
        dates = sorted(t["date"] for t in transactions)

        return JSONResponse(
            {
                "filename": file_path.name,
                "transaction_count": len(transactions),
                "date_range": f"{dates[0]} to {dates[-1]}" if dates else "Unknown",
                "detected_columns": preview["detected_columns"],
                "format": "legacy",
                "upload_date": file_path.stat().st_mtime,
            }
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error reading uploaded file: {str(e)}")


# ---------------------------------------------------------------------------
# PDF endpoints
# ---------------------------------------------------------------------------

@router.post("/pdf")
async def upload_pdf(
    file: UploadFile = File(...),
    user_id: Optional[int] = Form(None),
):
    """
    Upload a PDF bank statement.

    Text is extracted with pdfplumber, then sent to Gemini Flash for
    standardisation and smart categorisation.
    """
    file_ext = os.path.splitext(file.filename)[1].lower()
    if file_ext not in ALLOWED_PDF_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid file type. Only PDF files are allowed. Got: {file_ext}",
        )

    content = await file.read()

    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=400,
            detail=f"File too large. Maximum size is {MAX_FILE_SIZE / 1024 / 1024}MB",
        )

    try:
        ai_result = await parse_pdf_with_ai(content)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"AI parsing failed: {str(e)}")

    if ai_result["total_parsed"] < 2:
        raise HTTPException(
            status_code=400,
            detail=f"PDF must contain at least 2 transactions. Found: {ai_result['total_parsed']}",
        )

    # Save categorised transactions
    resolved_user_id = user_id if user_id is not None else DEFAULT_CSV_USER_ID
    csv_rows = ai_transactions_to_csv_format(ai_result)
    detected_currency = ai_result.get("currency", "AED")
    file_path, filename, upload_id = _save_ai_transactions_as_csv(csv_rows, resolved_user_id, currency=detected_currency)

    # Clear stale chat history so the AI rebuilds context from fresh data
    clear_chat_history(resolved_user_id)

    return JSONResponse(
        _build_upload_response(
            message="PDF parsed & categorised by AI",
            filename=filename,
            user_id=resolved_user_id,
            file_path=file_path,
            upload_id=upload_id,
            ai_result=ai_result,
            source_type="pdf",
        )
    )


@router.post("/pdf/preview")
async def preview_pdf(file: UploadFile = File(...)):
    """Preview PDF text content before full AI parsing."""
    file_ext = os.path.splitext(file.filename)[1].lower()
    if file_ext not in ALLOWED_PDF_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid file type. Only PDF files are allowed. Got: {file_ext}",
        )

    content = await file.read()

    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=400,
            detail=f"File too large. Maximum size is {MAX_FILE_SIZE / 1024 / 1024}MB",
        )

    try:
        import pdfplumber
        from io import BytesIO

        with pdfplumber.open(BytesIO(content)) as pdf:
            pages_text: list[str] = []
            for page in pdf.pages:
                text = page.extract_text()
                if text:
                    pages_text.append(text)

        if not pages_text:
            raise HTTPException(
                status_code=400,
                detail="No text could be extracted from the PDF.",
            )

        full_text = "\n\n".join(pages_text)
        preview_text = full_text[:2000]
        total_lines = full_text.count("\n") + 1

        return JSONResponse(
            {
                "preview_text": preview_text,
                "total_lines": total_lines,
                "full_text_length": len(full_text),
                "filename": file.filename,
            }
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Error reading PDF: {str(e)}")
