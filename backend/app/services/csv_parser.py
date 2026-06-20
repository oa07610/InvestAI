"""Advanced CSV parser with flexible column detection for bank statements.

Handles various CSV formats from different banks with intelligent column mapping.
"""

import csv
import io
import re
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple


class CSVParseError(Exception):
    """Raised when CSV parsing fails."""
    pass


class CSVParser:
    """Intelligent CSV parser for bank statement files."""
    
    # Common column name patterns
    DATE_PATTERNS = [
        'date', 'transaction date', 'posted date', 'post date', 'trans date',
        'datetime', 'value date'
    ]
    DESCRIPTION_PATTERNS = [
        'description', 'merchant', 'name', 'details', 'memo', 'payee',
        'narration', 'remarks', 'reference', 'transaction'
    ]
    # "Amount" means a single net amount column (signed or unsigned).
    AMOUNT_PATTERNS = [
        'amount', 'transaction amount', 'net amount', 'value', 'sum', 'amt'
    ]
    # Separate debit/credit columns are common in exports.
    DEBIT_PATTERNS = ['debit', 'withdrawal', 'money out', 'outflow', 'dr']
    CREDIT_PATTERNS = ['credit', 'deposit', 'money in', 'inflow', 'cr']
    TYPE_PATTERNS = ['type', 'transaction type', 'entry type', 'dr/cr', 'debit/credit']
    CATEGORY_PATTERNS = ['category', 'transaction category', 'class', 'bucket']
    
    # Date format patterns to try
    DATE_FORMATS = [
        '%Y-%m-%d',  # 2024-01-15
        '%m/%d/%Y',  # 01/15/2024
        '%d/%m/%Y',  # 15/01/2024
        '%m/%d/%y',  # 01/15/24
        '%d/%m/%y',  # 15/01/24
        '%Y/%m/%d',  # 2024/01/15
        '%d-%m-%Y',  # 15-01-2024
        '%m-%d-%Y',  # 01-15-2024
        '%d-%b-%Y',  # 15-Jan-2024
        '%d %B %Y',  # 15 January 2024
        '%B %d, %Y', # January 15, 2024
        '%b %d, %Y', # Jan 15, 2024
        '%d %b %Y',  # 15 Jan 2024
        '%Y-%m-%d %H:%M:%S',  # 2024-01-15 12:34:56
        '%d/%m/%Y %H:%M:%S',  # 15/01/2024 12:34:56
        '%m/%d/%Y %H:%M:%S',  # 01/15/2024 12:34:56
    ]
    
    def __init__(self, csv_content: str = None, csv_path: str = None):
        """Initialize parser with either content string or file path."""
        if csv_content:
            self.content = csv_content
        elif csv_path:
            path = Path(csv_path)
            self.content = path.read_text(encoding='utf-8', errors='replace')
        else:
            raise ValueError("Either csv_content or csv_path must be provided")
    
    def parse(self, date_col: Optional[str] = None,
              amount_col: Optional[str] = None,
              description_col: Optional[str] = None) -> List[Dict]:
        """
        Parse CSV and return normalized transaction list.
        
        Args:
            date_col: Specific column name for date (auto-detected if None)
            amount_col: Specific column name for amount (auto-detected if None)
            description_col: Specific column name for description (auto-detected if None)
            
        Returns:
            List of transaction dicts with keys: date, name, amount
        """
        reader = csv.reader(io.StringIO(self.content))
        
        # Read all rows
        rows = [row for row in reader if row and any(cell.strip() for cell in row)]
        
        if len(rows) < 2:
            raise CSVParseError("CSV file must have at least a header row and one data row")
        
        # Detect header row
        header_idx, header = self._detect_header(rows)
        data_rows = rows[header_idx + 1:]
        
        if not data_rows:
            raise CSVParseError("No data rows found in CSV")
        
        # Detect required columns
        date_idx = self._find_column_index(
            header, self.DATE_PATTERNS, date_col, "date", required=True
        )
        desc_idx = self._find_column_index(
            header, self.DESCRIPTION_PATTERNS, description_col, "description", required=True
        )

        # Detect amount columns (single amount or split debit/credit)
        amount_idx = self._find_column_index(
            header, self.AMOUNT_PATTERNS, amount_col, "amount", required=False
        )
        debit_idx = self._find_column_index(
            header, self.DEBIT_PATTERNS, None, "debit", required=False
        )
        credit_idx = self._find_column_index(
            header, self.CREDIT_PATTERNS, None, "credit", required=False
        )
        type_idx = self._find_column_index(
            header, self.TYPE_PATTERNS, None, "type", required=False
        )
        category_idx = self._find_column_index(
            header, self.CATEGORY_PATTERNS, None, "category", required=False
        )

        if amount_idx is None and debit_idx is None and credit_idx is None:
            raise CSVParseError(
                "Could not detect amount columns. Expected either one amount column "
                "or separate debit/credit columns."
            )

        # Avoid reusing the same column index for multiple semantic fields
        if amount_idx is not None:
            if debit_idx == amount_idx:
                debit_idx = None
            if credit_idx == amount_idx:
                credit_idx = None
        
        # Parse transactions
        transactions = []
        errors = []
        
        for i, row in enumerate(data_rows, start=header_idx + 2):
            try:
                txn = self._parse_row(
                    row,
                    date_idx=date_idx,
                    amount_idx=amount_idx,
                    debit_idx=debit_idx,
                    credit_idx=credit_idx,
                    desc_idx=desc_idx,
                    type_idx=type_idx,
                    category_idx=category_idx,
                )
                if txn:
                    transactions.append(txn)
            except Exception as e:
                errors.append(f"Row {i}: {str(e)}")
                # Continue parsing other rows
        
        if not transactions:
            error_msg = "No valid transactions found. "
            if errors:
                error_msg += f"Errors: {'; '.join(errors[:3])}"
            raise CSVParseError(error_msg)
        
        return transactions
    
    def detect_columns(self) -> Dict[str, Optional[str]]:
        """Detect column mappings without parsing the full file."""
        reader = csv.reader(io.StringIO(self.content))
        rows = [row for row in reader if row and any(cell.strip() for cell in row)]
        
        if not rows:
            return {
                "date": None,
                "amount": None,
                "debit": None,
                "credit": None,
                "description": None,
                "type": None,
                "category": None,
            }
        
        _, header = self._detect_header(rows)
        
        return {
            "date": self._find_best_match(header, self.DATE_PATTERNS),
            "amount": self._find_best_match(header, self.AMOUNT_PATTERNS),
            "debit": self._find_best_match(header, self.DEBIT_PATTERNS),
            "credit": self._find_best_match(header, self.CREDIT_PATTERNS),
            "description": self._find_best_match(header, self.DESCRIPTION_PATTERNS),
            "type": self._find_best_match(header, self.TYPE_PATTERNS),
            "category": self._find_best_match(header, self.CATEGORY_PATTERNS),
        }
    
    def get_preview(self, num_rows: int = 10) -> Dict:
        """Get preview of CSV structure for UI display."""
        reader = csv.reader(io.StringIO(self.content))
        rows = [row for row in reader if row and any(cell.strip() for cell in row)]
        
        if not rows:
            return {"headers": [], "preview_rows": [], "total_rows": 0}
        
        header_idx, header = self._detect_header(rows)
        data_rows = rows[header_idx + 1:header_idx + 1 + num_rows]
        total_data_rows = len(rows) - header_idx - 1
        
        return {
            "headers": header,
            "preview_rows": data_rows,
            "total_rows": total_data_rows,
            "detected_columns": self.detect_columns(),
        }
    
    def _detect_header(self, rows: List[List[str]]) -> Tuple[int, List[str]]:
        """Find the header row index and return it."""
        for i, row in enumerate(rows[:5]):  # Check first 5 rows
            # Header likely has text-heavy columns and matches our patterns
            lower_row = [cell.strip().lower() for cell in row]
            
            # Check if this row contains known header patterns
            has_date = any(any(pattern in cell for pattern in self.DATE_PATTERNS) for cell in lower_row)
            has_amount = any(any(pattern in cell for pattern in self.AMOUNT_PATTERNS) for cell in lower_row)
            has_debit_or_credit = (
                any(any(pattern in cell for pattern in self.DEBIT_PATTERNS) for cell in lower_row)
                or any(any(pattern in cell for pattern in self.CREDIT_PATTERNS) for cell in lower_row)
            )
            has_desc = any(any(pattern in cell for pattern in self.DESCRIPTION_PATTERNS) for cell in lower_row)
            
            if (has_date or has_amount or has_debit_or_credit) and len(row) >= 2 and has_desc:
                return i, [cell.strip() for cell in row]
        
        # Fallback: assume first row is header
        return 0, [cell.strip() for cell in rows[0]]
    
    def _find_column_index(
        self,
        header: List[str],
        patterns: List[str],
        specified_col: Optional[str],
        col_type: str,
        *,
        required: bool,
    ) -> Optional[int]:
        """Find column index by pattern matching or specified name."""
        if specified_col:
            # User specified exact column name
            try:
                return header.index(specified_col)
            except ValueError:
                raise CSVParseError(f"Specified {col_type} column '{specified_col}' not found in header")
        
        # Auto-detect
        best_match = self._find_best_match(header, patterns)
        if best_match is None:
            if required:
                raise CSVParseError(f"Could not detect {col_type} column. Please specify manually.")
            return None
        
        return header.index(best_match)
    
    def _find_best_match(self, header: List[str], patterns: List[str]) -> Optional[str]:
        """Find best matching column name for given patterns."""
        lower_header = [self._normalize_header_text(col) for col in header]

        # First pass: exact normalized match
        for pattern in patterns:
            p = self._normalize_header_text(pattern)
            for i, col in enumerate(lower_header):
                if col == p:
                    return header[i]

        # Second pass: substring match
        for pattern in patterns:
            p = self._normalize_header_text(pattern)
            # Very short patterns (e.g. "cr", "dr") should only match exactly.
            if len(p) <= 2:
                continue
            for i, col in enumerate(lower_header):
                if p in col:
                    return header[i]
        
        return None
    
    @staticmethod
    def _normalize_header_text(value: str) -> str:
        """Normalize header text to improve matching across naming styles."""
        value = value.strip().lower()
        value = re.sub(r'[_\-]+', ' ', value)
        value = re.sub(r'\s+', ' ', value)
        return value

    def _parse_row(
        self,
        row: List[str],
        *,
        date_idx: int,
        amount_idx: Optional[int],
        debit_idx: Optional[int],
        credit_idx: Optional[int],
        desc_idx: int,
        type_idx: Optional[int],
        category_idx: Optional[int],
    ) -> Optional[Dict]:
        """Parse a single data row into a transaction dict."""
        if len(row) <= max(date_idx, desc_idx):
            return None  # Row too short
        
        # Parse date
        date_str = row[date_idx].strip()
        parsed_date = self._parse_date(date_str)
        if not parsed_date:
            raise ValueError(f"Invalid date format: {date_str}")
        
        # Parse amount: prefer single amount column, else debit/credit columns
        amount: Optional[float] = None
        if amount_idx is not None and amount_idx < len(row):
            amount_str = row[amount_idx].strip()
            amount = self._parse_amount(amount_str)
            if amount is None and amount_str:
                raise ValueError(f"Invalid amount: {amount_str}")

        if amount is None:
            debit = None
            credit = None
            if debit_idx is not None and debit_idx < len(row):
                debit = self._parse_amount(row[debit_idx].strip())
            if credit_idx is not None and credit_idx < len(row):
                credit = self._parse_amount(row[credit_idx].strip())

            # Empty row in amount columns -> skip
            if debit in (None, 0) and credit in (None, 0):
                return None

            if debit not in (None, 0):
                amount = abs(float(debit))
            elif credit not in (None, 0):
                amount = -abs(float(credit))

        if amount is None:
            return None
        
        # Parse description
        description = row[desc_idx].strip() if desc_idx < len(row) else "Unknown"
        if not description:
            description = "Unknown"

        transaction_type = row[type_idx].strip() if type_idx is not None and type_idx < len(row) else ""
        source_category = row[category_idx].strip() if category_idx is not None and category_idx < len(row) else ""

        # Normalize sign using explicit type/category hints where available.
        direction = self._infer_direction(transaction_type)
        if direction is None:
            direction = self._infer_direction(source_category)

        if direction == "income":
            amount = -abs(amount)
        elif direction == "expense":
            amount = abs(amount)
        
        txn = {
            "date": parsed_date,
            "name": description,
            "amount": amount,
        }
        if transaction_type:
            txn["transaction_type"] = transaction_type
        if source_category:
            txn["source_category"] = source_category
        return txn
    
    def _parse_date(self, date_str: str) -> Optional[str]:
        """Parse date string to YYYY-MM-DD format."""
        if not date_str:
            return None

        cleaned = date_str.strip()
        cleaned = cleaned.replace('.', '/')
        cleaned = re.sub(r'\s+', ' ', cleaned)

        if re.fullmatch(r'\d{8}', cleaned):
            # YYYYMMDD
            try:
                dt = datetime.strptime(cleaned, '%Y%m%d')
                return dt.strftime('%Y-%m-%d')
            except ValueError:
                pass

        candidates = [cleaned]
        for sep in ('T', ' '):
            if sep in cleaned:
                token = cleaned.split(sep)[0].strip()
                if token and token not in candidates:
                    candidates.append(token)

        for candidate in candidates:
            for fmt in self.DATE_FORMATS:
                try:
                    dt = datetime.strptime(candidate, fmt)
                    return dt.strftime('%Y-%m-%d')
                except ValueError:
                    continue

        for fmt in self.DATE_FORMATS:
            try:
                dt = datetime.strptime(cleaned, fmt)
                return dt.strftime('%Y-%m-%d')
            except ValueError:
                continue

        return None
    
    def _parse_amount(self, amount_str: str) -> Optional[float]:
        """Parse amount string to float, handling various formats."""
        if not amount_str:
            return None

        lower = amount_str.lower()
        has_credit_marker = bool(re.search(r'\b(cr|credit)\b', lower))
        has_debit_marker = bool(re.search(r'\b(dr|debit)\b', lower))

        # Remove common text markers and currency symbols/spaces
        cleaned = re.sub(r'(?i)\b(cr|dr|credit|debit)\b', '', amount_str)
        cleaned = re.sub(r'[£$€¥₹,\s]', '', cleaned)

        # Handle parentheses for negative amounts (accounting format)
        if '(' in cleaned and ')' in cleaned:
            cleaned = '-' + cleaned.replace('(', '').replace(')', '')

        if cleaned in ("", "-", ".", "-."):
            return None

        try:
            value = float(cleaned)
        except ValueError:
            return None

        # If explicit CR/DR marker exists, it overrides sign.
        if has_credit_marker:
            return -abs(value)
        if has_debit_marker:
            return abs(value)

        return value

    @staticmethod
    def _infer_direction(text: str) -> Optional[str]:
        """Infer income vs expense from type/category label text."""
        if not text:
            return None

        lower = text.strip().lower()

        income_keywords = [
            "credit", "cr", "deposit", "income", "salary", "refund",
            "interest", "cashback", "inflow", "payment received",
        ]
        expense_keywords = [
            "debit", "dr", "withdrawal", "purchase", "expense", "outflow",
            "bill", "fee", "rent", "cost",
        ]

        if any(k in lower for k in income_keywords):
            return "income"
        if any(k in lower for k in expense_keywords):
            return "expense"
        return None


def parse_uploaded_csv(csv_path: str, date_col: Optional[str] = None,
                      amount_col: Optional[str] = None,
                      description_col: Optional[str] = None) -> List[Dict]:
    """
    Convenience function to parse an uploaded CSV file.
    
    Args:
        csv_path: Path to CSV file
        date_col: Optional specific column name for date
        amount_col: Optional specific column name for amount
        description_col: Optional specific column name for description
        
    Returns:
        List of transaction dicts with keys: date, name, amount
    """
    parser = CSVParser(csv_path=csv_path)
    return parser.parse(date_col, amount_col, description_col)
