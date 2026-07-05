import re
from datetime import datetime
from typing import Any

from app.config import get_settings


EstimateDict = dict[str, Any]

ESTIMATE_NUMBER_LABELS = [
    "invoice no",
    "invoice number",
    "invoice #",
    "invoice ref",
    "invoice reference",
    "tax invoice no",
    "tax invoice number",
    "bill no",
    "bill number",
    "bill #",
    "receipt no",
    "receipt number",
    "receipt #",
    "document no",
    "document number",
    "estimate no",
    "estimate number",
    "estimate #",
    "estimate ref",
    "estimate reference",
    "quotation no",
    "quotation number",
    "quote no",
    "quote number",
    "quote #",
    "proposal no",
    "proposal number",
    "proposal reference",
    "application no",
    "application number",
    "application reference",
    "facility no",
    "facility number",
    "facility reference",
    "loan estimate no",
    "loan estimate number",
    "sanction no",
    "sanction number",
    "offer letter no",
    "offer letter number",
    "bank reference",
    "transaction reference",
    "reference no",
    "ref no",
]
DATE_LABELS = [
    "invoice date",
    "tax invoice date",
    "bill date",
    "billing date",
    "receipt date",
    "document date",
    "due date",
    "estimate date",
    "quotation date",
    "quote date",
    "proposal date",
    "application date",
    "facility date",
    "loan estimate date",
    "sanction date",
    "offer date",
    "offer letter date",
    "issue date",
    "issued date",
    "value date",
    "disbursement date",
    "date",
]
SUPPLIER_LABELS = [
    "supplier",
    "supplier name",
    "merchant",
    "merchant name",
    "company",
    "company name",
    "vendor",
    "seller",
    "issuer",
    "issuer name",
    "lender",
    "lender name",
    "from",
]
CUSTOMER_LABELS = [
    "customer",
    "customer name",
    "client",
    "client name",
    "prepared for",
    "borrower",
    "borrower name",
    "applicant",
    "applicant name",
    "account holder",
    "account holder name",
    "beneficiary",
    "beneficiary name",
    "invoice to",
    "bill to",
    "billed to",
    "sold to",
    "buyer",
    "buyer name",
    "ship to",
    "to",
]
SUBTOTAL_LABELS = [
    "subtotal",
    "sub total",
    "net total",
    "net amount",
    "amount before tax",
    "principal amount",
    "loan amount",
    "facility amount",
    "approved amount",
    "sanctioned amount",
    "financed amount",
]
TAX_LABELS = [
    "tax",
    "vat",
    "gst",
    "sales tax",
    "tax amount",
    "vat amount",
    "withholding tax",
    "stamp duty",
]
DISCOUNT_LABELS = [
    "discount",
    "less discount",
    "deduction",
    "rebate",
    "waiver",
    "fee waiver",
]
ADDITIONAL_CHARGE_LABELS = [
    "additional charges",
    "other charges",
    "delivery and handling",
    "delivery",
    "shipping",
    "handling",
    "freight",
    "service charge",
    "bank charges",
    "bank charge",
    "processing fee",
    "processing charges",
    "arrangement fee",
    "facility fee",
    "documentation fee",
    "valuation fee",
    "commitment fee",
    "legal fee",
    "transfer fee",
]
GRAND_TOTAL_LABELS = [
    "grand total",
    "total amount",
    "invoice total",
    "total invoice amount",
    "bill total",
    "receipt total",
    "amount due",
    "balance due",
    "total due",
    "quotation total",
    "estimate total",
    "total payable",
    "payable amount",
    "amount payable",
    "amount paid",
    "paid amount",
    "net payable",
    "estimated total",
    "estimated grand total",
    "total facility cost",
    "total loan cost",
    "total charges",
    "total",
]
PAYMENT_TERMS_LABELS = [
    "payment terms",
    "repayment terms",
    "repayment schedule",
    "loan term",
    "facility tenor",
    "tenor",
]
BANK_NAME_LABELS = ["bank name", "beneficiary bank", "receiving bank", "issuing bank"]
BRANCH_NAME_LABELS = ["branch code/name", "branch code name", "branch name", "bank branch", "branch"]
ACCOUNT_NAME_LABELS = ["account name", "beneficiary name", "account holder name"]
ACCOUNT_NUMBER_LABELS = [
    "account no",
    "account number",
    "acct no",
    "acct number",
    "beneficiary account",
    "beneficiary account no",
    "beneficiary account number",
]
SWIFT_CODE_LABELS = ["swift", "swift code", "bic", "bic code"]
IBAN_LABELS = ["iban", "iban no", "iban number"]
ROUTING_NUMBER_LABELS = [
    "routing no",
    "routing number",
    "aba no",
    "aba number",
    "sort code",
    "bsb",
    "ifsc",
]
STATEMENT_PERIOD_LABELS = ["statement period", "period", "account period"]
OPENING_BALANCE_LABELS = [
    "opening balance",
    "beginning balance",
    "balance brought forward",
    "balance b/f",
    "balance bf",
]
CLOSING_BALANCE_LABELS = [
    "closing balance",
    "ending balance",
    "available balance",
    "balance carried forward",
    "balance c/f",
    "balance cf",
]
TOTAL_DEBITS_LABELS = ["total debits", "total withdrawals", "withdrawals", "paid out", "total debit amount"]
TOTAL_CREDITS_LABELS = ["total credits", "total deposits", "deposits", "paid in", "total credit amount"]
TOTAL_WORDS = re.compile(
    r"\b(subtotal|sub total|tax|vat|gst|discount|rebate|waiver|delivery|shipping|handling|freight|fee|charge|charges|total|balance)\b",
    re.I,
)


def _empty_estimate(filename: str, method: str) -> EstimateDict:
    return {
        "document_type": "estimate",
        "estimate_no": None,
        "estimate_date": None,
        "statement_period_start": None,
        "statement_period_end": None,
        "supplier_name": None,
        "customer_name": None,
        "bank_name": None,
        "branch_name": None,
        "account_name": None,
        "account_number": None,
        "swift_code": None,
        "iban": None,
        "routing_number": None,
        "payment_terms": None,
        "currency": None,
        "items": [],
        "subtotal": None,
        "opening_balance": None,
        "closing_balance": None,
        "total_debits": None,
        "total_credits": None,
        "tax": None,
        "discount": None,
        "additional_charges": None,
        "grand_total": None,
        "source_file": filename,
        "extraction_method": method,
        "status": "success",
        "issues": [],
    }


def _clean_text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).replace("\u00a0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\s*\n\s*", "\n", text)
    cleaned = text.strip(" :-\t\r\n")
    return cleaned or None


def _normalize_ocr_text(text: str) -> str:
    replacements = {
        "\u2013": "-",
        "\u2014": "-",
        "\u2212": "-",
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
    }
    for source, target in replacements.items():
        text = text.replace(source, target)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _normalize_label(value: str) -> str:
    normalized = re.sub(r"[^a-z0-9]+", " ", value.lower())
    return re.sub(r"\s+", " ", normalized).strip()


def _looks_like_placeholder(value: str | None) -> bool:
    if not value:
        return True
    return value.lower() in {"n/a", "na", "none", "null", "-", "--"}


def _clean_estimate_number(value: Any) -> str | None:
    cleaned = _clean_text(value)
    if not cleaned:
        return None
    cleaned = re.sub(r"^(?:no\.?|number|#)\s*", "", cleaned, flags=re.I).strip(" .:-")
    cleaned = re.split(
        r"\s+(?:prepared\s+for|estimate\s+date|quotation\s+date|quote\s+date|date|client|customer)\b",
        cleaned,
        maxsplit=1,
        flags=re.I,
    )[0].strip(" .:-")
    identifier_match = re.search(r"\b[A-Z]{1,8}[-_/]?[A-Z]*[-_/]?\d{2,}(?:[-_/]\d+)*\b", cleaned, re.I)
    if identifier_match:
        return identifier_match.group(0).strip(" .:-")
    return cleaned or None


def _parse_number(value: Any) -> float | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None

    text = text.replace("\u00a0", " ")
    if re.search(r"\d", text):
        text = text.replace("O", "0").replace("o", "0")
    is_negative = bool(re.search(r"\([^\)]*[0-9][^\)]*\)", text)) or text.startswith("-")
    cleaned = re.sub(r"[^0-9,.\-]", "", text).strip("-")
    if not cleaned:
        return None

    if "," in cleaned and "." in cleaned:
        if cleaned.rfind(",") > cleaned.rfind("."):
            cleaned = cleaned.replace(".", "").replace(",", ".")
        else:
            cleaned = cleaned.replace(",", "")
    elif "," in cleaned:
        comma_parts = cleaned.split(",")
        if len(comma_parts[-1]) in {1, 2}:
            cleaned = cleaned.replace(".", "").replace(",", ".")
        else:
            cleaned = cleaned.replace(",", "")

    if cleaned.count(".") > 1:
        parts = cleaned.split(".")
        cleaned = "".join(parts[:-1]) + "." + parts[-1]

    try:
        parsed = float(cleaned)
        return -parsed if is_negative else parsed
    except ValueError:
        return None


def _parse_table_number(value: Any) -> float | None:
    cleaned = _clean_text(value)
    if not cleaned or not re.search(r"\d", cleaned):
        return None

    contains_letters = bool(re.search(r"[A-Za-z]", cleaned))
    allowed_text = bool(
        re.search(
            r"\b(?:LKR|USD|EUR|GBP|AUD|CAD|INR|AED|Rs|pcs|pos|qty|units?|hours?|hrs?|sets?|boxes|packs?|lots?)\b",
            cleaned,
            re.I,
        )
    )
    if contains_letters and not allowed_text:
        return None
    return _parse_number(cleaned)


def _parse_date(value: Any) -> str | None:
    cleaned = _clean_text(value)
    if not cleaned:
        return None

    cleaned = re.sub(r"(\d)(st|nd|rd|th)\b", r"\1", cleaned, flags=re.I)
    cleaned = cleaned.replace(",", " ")
    cleaned = re.sub(r"\s+", " ", cleaned).strip()

    date_match_patterns = [
        r"\b\d{4}[-/]\d{1,2}[-/]\d{1,2}\b",
        r"\b\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}\b",
        r"\b\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4}\b",
        r"\b[A-Za-z]{3,9}\s+\d{1,2}\s+\d{4}\b",
    ]
    for pattern in date_match_patterns:
        match = re.search(pattern, cleaned)
        if match:
            parsed_match = _parse_date(match.group(0)) if match.group(0) != cleaned else None
            if parsed_match:
                return parsed_match

    date_formats = [
        "%Y-%m-%d",
        "%d-%m-%Y",
        "%m-%d-%Y",
        "%d/%m/%Y",
        "%m/%d/%Y",
        "%Y/%m/%d",
        "%d.%m.%Y",
        "%m.%d.%Y",
        "%d %b %Y",
        "%d %B %Y",
        "%b %d %Y",
        "%B %d %Y",
    ]
    for date_format in date_formats:
        try:
            return datetime.strptime(cleaned, date_format).date().isoformat()
        except ValueError:
            continue
    return cleaned


def _line_candidates(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if line.strip()]


def _label_regex(labels: list[str]) -> str:
    return "|".join(re.escape(label) for label in sorted(labels, key=len, reverse=True))


def _extract_labeled_text(text: str, labels: list[str]) -> str | None:
    label_pattern = _label_regex(labels)
    patterns = [
        rf"(?im)^\s*(?:{label_pattern})\s*(?:#|no\.?|number)?\s*[:.+\-]?\s*(.+?)\s*$",
        rf"(?i)\b(?:{label_pattern})\s*(?:#|no\.?|number)?\s*[:.+\-]\s*([^\n\r]+)",
    ]
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            value = _clean_text(match.group(1))
            if value and not _looks_like_placeholder(value):
                return value
    return None


def _extract_labeled_segment_text(text: str, labels: list[str]) -> str | None:
    label_pattern = _label_regex(labels)
    for line in _line_candidates(text):
        for segment in re.split(r"\s+\|\s+|\s{3,}", line):
            match = re.match(
                rf"(?i)^\s*(?:{label_pattern})\s*[:.+\-]\s*(.+?)\s*$",
                segment.strip(),
            )
            if not match:
                continue
            value = _clean_text(match.group(1))
            if value and not _looks_like_placeholder(value):
                return value
    return None


def _extract_bank_text(text: str, labels: list[str]) -> str | None:
    return _extract_labeled_segment_text(text, labels) or _extract_labeled_text(text, labels)


def _clean_bank_identifier(value: Any) -> str | None:
    cleaned = _clean_text(value)
    if not cleaned:
        return None
    cleaned = re.split(
        r"(?i)\s+\|\s+|\s{3,}|\b(?:swift|bic|iban|routing|aba|sort code|bsb|ifsc|branch|account name|account no|account number)\b\s*[:\-]",
        cleaned,
        maxsplit=1,
    )[0].strip(" :-")
    return cleaned or None


def _clean_branch_name(value: Any) -> str | None:
    cleaned = _clean_text(value)
    if not cleaned:
        return None
    cleaned = re.sub(r"(?i)^(?:code\s*/?\s*name|name|code)\s*[:\-]?\s*", "", cleaned)
    return cleaned.strip(" :-") or None


def _clean_party_name(value: Any) -> str | None:
    cleaned = _clean_text(value)
    if not cleaned:
        return None
    cleaned = re.sub(r"(?i)(estimate|quotation|quote)$", "", cleaned).strip(" :-")
    return cleaned or None


def _extract_block_value(text: str, labels: list[str]) -> str | None:
    lines = _line_candidates(text)
    normalized_labels = {_normalize_label(label) for label in labels}
    for index, line in enumerate(lines):
        normalized_line = _normalize_label(line.rstrip(":"))
        if normalized_line in normalized_labels and index + 1 < len(lines):
            value = _clean_text(lines[index + 1])
            if value and not TOTAL_WORDS.search(value):
                return value
    return None


def _extract_labeled_amount(text: str, labels: list[str]) -> float | None:
    line_amount = _extract_labeled_amount_from_lines(text, labels)
    if line_amount is not None:
        return line_amount

    label_pattern = _label_regex(labels)
    patterns = [
        rf"(?im)^\s*(?:{label_pattern})\s*[:.+\-]?\s*([A-Z]{{3}}|\$|Rs\.?|LKR|USD|EUR|GBP)?\s*([-()]?[0-9O][0-9O,. \t]*\)?)\s*$",
        rf"(?i)\b(?:{label_pattern})\s*[:.+\-]?\s*([A-Z]{{3}}|\$|Rs\.?|LKR|USD|EUR|GBP)?\s*([-()]?[0-9O][0-9O,. \t]*\)?)",
    ]
    matches: list[tuple[str, str]] = []
    for pattern in patterns:
        matches.extend(re.findall(pattern, text))
    if not matches:
        return None
    return _parse_number(matches[-1][1])


def _extract_labeled_amount_from_lines(text: str, labels: list[str]) -> float | None:
    normalized_labels = sorted(
        {_normalize_label(label) for label in labels},
        key=len,
        reverse=True,
    )
    for line in reversed(_line_candidates(text)):
        normalized_line = _normalize_label(line)
        if (
            "item code" in normalized_line
            and "description" in normalized_line
            and "total" in normalized_line
        ):
            continue
        matched_label = None
        for label in normalized_labels:
            if normalized_line == label or normalized_line.startswith(label + " "):
                matched_label = label
                break
        if not matched_label:
            continue

        if matched_label == "total" and normalized_line.startswith(("subtotal", "sub total")):
            continue

        amount_candidates = re.findall(
            r"(?:[A-Z]{3}|[$€£₹]|Rs\.?)?\s*[-(]?[0-9O][0-9O,.\s]*\)?",
            line,
            flags=re.I,
        )
        for candidate in reversed(amount_candidates):
            amount = _parse_number(candidate)
            if amount is not None:
                return amount
    return None


def _extract_currency(text: str) -> str | None:
    currency_match = re.search(
        r"\b(USD|EUR|GBP|AUD|CAD|LKR|INR|AED|SGD|JPY|CNY|NZD|CHF|ZAR)\b",
        text,
        re.I,
    )
    if currency_match:
        return currency_match.group(1).upper()

    symbol_map = {"$": "USD", "€": "EUR", "£": "GBP", "₹": "INR"}
    for symbol, code in symbol_map.items():
        if symbol in text:
            return code
    if re.search(r"\bRs\.?\b|රු", text, re.I):
        return "LKR"
    return None


def _header_index(headers: list[str], keywords: list[str]) -> int | None:
    normalized_keywords = [_normalize_label(keyword) for keyword in keywords]
    for index, header in enumerate(headers):
        normalized = _normalize_label(header)
        if any(keyword in normalized for keyword in normalized_keywords):
            return index
    return None


def _strict_header_index(headers: list[str], keywords: list[str]) -> int | None:
    normalized_keywords = [_normalize_label(keyword) for keyword in keywords]
    for index, header in enumerate(headers):
        normalized = _normalize_label(header)
        words = set(normalized.split())
        for keyword in normalized_keywords:
            if len(keyword) <= 3:
                if normalized == keyword or keyword in words:
                    return index
                continue
            if normalized == keyword or keyword in normalized:
                return index
    return None


def _safe_cell(row: list[str], index: int | None) -> str | None:
    if index is None or index >= len(row):
        return None
    return row[index]


def _compact_row(row: list[Any]) -> list[str]:
    return [_clean_text(cell) or "" for cell in row]


def _row_has_summary_label(row: list[str]) -> bool:
    non_empty_cells = [cell for cell in row if cell]
    if not non_empty_cells:
        return False
    if _parse_number(non_empty_cells[0]) is not None:
        return False
    first_cell = _normalize_label(non_empty_cells[0])
    return first_cell in {
        "subtotal",
        "sub total",
        "tax",
        "vat",
        "gst",
        "discount",
        "grand total",
        "total",
        "balance due",
        "amount due",
    }


def _find_header_mapping(rows: list[list[str]]) -> tuple[int | None, dict[str, int | None]]:
    for row_index, row in enumerate(rows[:8]):
        headers = [cell.lower() for cell in row]
        desc_idx = _header_index(headers, ["description", "item", "details", "service", "product"])
        qty_idx = _header_index(headers, ["qty", "quantity", "hours", "units", "pcs"])
        unit_idx = _header_index(headers, ["unit price", "unit cost", "rate", "price"])
        total_idx = _header_index(headers, ["line total", "amount", "total", "extended"])

        if desc_idx is not None and (
            qty_idx is not None or unit_idx is not None or total_idx is not None
        ):
            return row_index, {
                "description": desc_idx,
                "quantity": qty_idx,
                "unit_price": unit_idx,
                "line_total": total_idx,
            }
    return None, {}


def _find_statement_header_mapping(rows: list[list[str]]) -> tuple[int | None, dict[str, int | None]]:
    for row_index, row in enumerate(rows[:10]):
        headers = [cell.lower() for cell in row]
        date_idx = _strict_header_index(headers, ["date", "txn date", "transaction date", "posting date", "value date"])
        desc_idx = _strict_header_index(headers, ["description", "details", "particulars", "narration", "transaction"])
        debit_idx = _strict_header_index(
            headers,
            ["debit", "withdrawal", "withdrawals", "paid out", "payment", "payments", "dr"],
        )
        credit_idx = _strict_header_index(
            headers,
            ["credit", "deposit", "deposits", "paid in", "receipt", "receipts", "cr"],
        )
        balance_idx = _strict_header_index(headers, ["balance", "running balance", "available balance"])
        ref_idx = _strict_header_index(headers, ["reference", "ref", "cheque", "check", "transaction id"])

        if date_idx is not None and desc_idx is not None and (
            debit_idx is not None or credit_idx is not None or balance_idx is not None
        ):
            return row_index, {
                "transaction_date": date_idx,
                "description": desc_idx,
                "reference": ref_idx,
                "debit": debit_idx,
                "credit": credit_idx,
                "balance": balance_idx,
            }
    return None, {}


def _map_table_to_statement_transactions(tables: list) -> list[dict]:
    transactions: list[dict] = []

    for table in tables or []:
        rows = [_compact_row(row) for row in table or [] if row and any(_clean_text(cell) for cell in row)]
        if not rows:
            continue

        header_row_index, indexes = _find_statement_header_mapping(rows)
        if header_row_index is None:
            continue

        for row in rows[header_row_index + 1 :]:
            if len([cell for cell in row if cell]) < 2 or _row_has_summary_label(row):
                continue
            description = _clean_text(_safe_cell(row, indexes.get("description")))
            transaction_date = _parse_date(_safe_cell(row, indexes.get("transaction_date")))
            debit = _parse_number(_safe_cell(row, indexes.get("debit")))
            credit = _parse_number(_safe_cell(row, indexes.get("credit")))
            balance = _parse_number(_safe_cell(row, indexes.get("balance")))
            normalized_description = _normalize_label(description or "")
            if normalized_description in {"balance b f", "balance bf", "balance c f", "balance cf"}:
                continue
            if not description and debit is None and credit is None and balance is None:
                continue
            transactions.append(
                {
                    "transaction_date": transaction_date,
                    "description": description,
                    "reference": _clean_text(_safe_cell(row, indexes.get("reference"))),
                    "debit": debit,
                    "credit": credit,
                    "balance": balance,
                    "quantity": None,
                    "unit_price": None,
                    "line_total": credit if credit is not None else debit,
                }
            )

    return _dedupe_items(transactions)


def _parse_statement_transaction_date(value: Any) -> str | None:
    cleaned = _clean_text(value)
    if not cleaned:
        return None
    if re.fullmatch(r"\d{1,2}[/-]\d{1,2}", cleaned):
        return cleaned
    return _parse_date(cleaned)


def _fallback_statement_transactions_from_text(text: str) -> list[dict]:
    transactions: list[dict] = []
    previous_balance: float | None = None
    in_statement_rows = False
    amount_pattern = re.compile(r"(?<![A-Za-z0-9])(?:[-(]?\d[\d,]*(?:\.\d{1,2})?|\.\d{1,2})\)?")

    for line in _line_candidates(text):
        normalized = _normalize_label(line)
        if all(word in normalized for word in ("date", "particulars")) and (
            "balance" in normalized or "payments" in normalized or "receipts" in normalized
        ):
            in_statement_rows = True
            continue
        if not in_statement_rows:
            continue
        if normalized.startswith("total ") or "end of statement" in normalized:
            break

        match = re.match(
            r"^\s*(?P<date>\d{1,2}[/-]\d{1,2}(?:[/-]\d{2,4})?)\s+(?P<body>.+?)\s*$",
            line,
        )
        if not match:
            continue

        body = match.group("body")
        amount_matches = list(amount_pattern.finditer(body))
        amounts = [_parse_number(amount_match.group(0)) for amount_match in amount_matches]
        amounts = [amount for amount in amounts if amount is not None]
        if not amounts:
            continue

        balance = amounts[-1]
        description_end = amount_matches[0].start() if amount_matches else len(body)
        description = _clean_text(body[:description_end])
        normalized_description = _normalize_label(description or "")

        if normalized_description in {"balance b f", "balance bf"}:
            previous_balance = balance
            continue
        if normalized_description in {"balance c f", "balance cf"}:
            previous_balance = balance
            continue

        transaction_amount = amounts[-2] if len(amounts) >= 2 else None
        debit = None
        credit = None
        if transaction_amount is not None:
            if previous_balance is not None and balance is not None:
                movement = round(float(balance) - float(previous_balance), 2)
                if movement > 0:
                    credit = abs(transaction_amount)
                elif movement < 0:
                    debit = abs(transaction_amount)
                elif abs(transaction_amount) == 0:
                    credit = 0.0

        if not description and debit is None and credit is None and balance is None:
            continue

        transactions.append(
            {
                "transaction_date": _parse_statement_transaction_date(match.group("date")),
                "description": description,
                "reference": None,
                "debit": debit,
                "credit": credit,
                "balance": balance,
                "quantity": None,
                "unit_price": None,
                "line_total": credit if credit is not None else debit,
            }
        )
        previous_balance = balance

    return _dedupe_items(transactions)


def _map_headerless_row(row: list[str]) -> dict | None:
    numeric_cells = [(index, _parse_table_number(cell)) for index, cell in enumerate(row)]
    numeric_cells = [(index, value) for index, value in numeric_cells if value is not None]
    if len(numeric_cells) < 2:
        return None

    numeric_indexes = {index for index, _ in numeric_cells}
    description_parts = [cell for index, cell in enumerate(row) if cell and index not in numeric_indexes]
    description = _clean_text(" ".join(description_parts)) or _clean_text(row[0])
    if not description or TOTAL_WORDS.search(description):
        return None

    line_total = numeric_cells[-1][1]
    unit_price = numeric_cells[-2][1] if len(numeric_cells) >= 2 else None
    quantity = numeric_cells[-3][1] if len(numeric_cells) >= 3 else None

    return {
        "description": description,
        "quantity": quantity,
        "unit_price": unit_price,
        "line_total": line_total,
    }


def _dedupe_items(items: list[dict]) -> list[dict]:
    seen: set[tuple] = set()
    deduped: list[dict] = []
    for item in items:
        if any(
            item.get(field) is not None
            for field in ("transaction_date", "reference", "debit", "credit", "balance")
        ):
            key = (
                item.get("transaction_date"),
                _normalize_label(str(item.get("description") or "")),
                _normalize_label(str(item.get("reference") or "")),
                item.get("debit"),
                item.get("credit"),
                item.get("balance"),
            )
        else:
            key = (
                _normalize_label(str(item.get("description") or "")),
                item.get("quantity"),
                item.get("unit_price"),
                item.get("line_total"),
            )
        if key in seen:
            continue
        seen.add(key)
        deduped.append(item)
    return deduped


def _map_table_to_items(tables: list) -> list[dict]:
    items: list[dict] = []

    for table in tables or []:
        if not table:
            continue

        rows = [_compact_row(row) for row in table if row and any(_clean_text(cell) for cell in row)]
        if not rows:
            continue

        header_row_index, header_indexes = _find_header_mapping(rows)
        data_rows = rows[header_row_index + 1 :] if header_row_index is not None else rows

        for row in data_rows:
            if len([cell for cell in row if cell]) < 2 or _row_has_summary_label(row):
                continue

            if header_row_index is None:
                item = _map_headerless_row(row)
            else:
                item = {
                    "description": _safe_cell(row, header_indexes.get("description")),
                    "quantity": _parse_table_number(_safe_cell(row, header_indexes.get("quantity"))),
                    "unit_price": _parse_table_number(_safe_cell(row, header_indexes.get("unit_price"))),
                    "line_total": _parse_table_number(_safe_cell(row, header_indexes.get("line_total"))),
                }

            if item and (item.get("description") or item.get("line_total") is not None):
                items.append(item)

    return _dedupe_items(items)


def _complete_item_amounts(item: dict) -> dict:
    if any(item.get(field) is not None for field in ("transaction_date", "debit", "credit", "balance")):
        return item

    quantity = item.get("quantity")
    unit_price = item.get("unit_price")
    line_total = item.get("line_total")

    if line_total is None and quantity is not None and unit_price is not None:
        line_total = round(float(quantity) * float(unit_price), 2)
    if unit_price is None and quantity not in (None, 0, 0.0) and line_total is not None:
        unit_price = round(float(line_total) / float(quantity), 2)
    if quantity is None and unit_price not in (None, 0, 0.0) and line_total is not None:
        inferred_quantity = round(float(line_total) / float(unit_price), 3)
        if inferred_quantity > 0:
            quantity = inferred_quantity
    if quantity is None and unit_price is None and line_total is not None:
        quantity = 1.0
        unit_price = line_total

    return {
        **item,
        "quantity": quantity,
        "unit_price": unit_price,
        "line_total": line_total,
    }


def _sum_line_totals(items: list[dict]) -> float | None:
    values = [item.get("line_total") for item in items if item.get("line_total") is not None]
    if not values:
        return None
    return round(sum(float(value) for value in values), 2)


def _fallback_line_items_from_text(text: str) -> list[dict]:
    items: list[dict] = []
    amount_pattern = r"(?:[A-Z]{3}|[$]|Rs\.?)?\s*[-(]?[0-9O][0-9O,]*(?:[.][0-9O]{1,2})?\)?"
    money_pattern = re.compile(
        r"(?:LKR|USD|EUR|GBP|AUD|CAD|INR|AED|[$])\s*[-(]?[0-9O][0-9O,]*(?:[.][0-9O]{1,2})?\)?",
        re.I,
    )
    line_patterns = [
        re.compile(
            r"^(?:\d{1,4}|[A-Z]{1,4}[-/]?\d{1,4})\s+"
            r"(?P<description>[A-Za-z][A-Za-z0-9 /.,()&+\-]{2,}?)\s+"
            r"(?P<quantity>\d+(?:[.,]\d+)?)\s+"
            rf"(?P<unit_price>{amount_pattern})\s+"
            rf"(?P<line_total>{amount_pattern})$",
            re.I,
        ),
        re.compile(
            r"^(?:\d{1,4}|[A-Z]{1,4}[-/]?\d{1,4})\s+"
            r"(?P<description>[A-Za-z][A-Za-z0-9 /.,()&+\-]{2,}?)\s+"
            rf"(?P<line_total>{amount_pattern})$",
            re.I,
        ),
        re.compile(
            r"^(?P<description>[A-Za-z][A-Za-z0-9 /.,()&+\-]{2,}?)\s+"
            r"(?P<quantity>\d+(?:[.,]\d+)?)\s+"
            rf"(?P<unit_price>{amount_pattern})\s+"
            rf"(?P<line_total>{amount_pattern})$",
            re.I,
        ),
        re.compile(
            r"^(?P<description>[A-Za-z][A-Za-z0-9 /.,()&+\-]{2,}?)\s+"
            r"(?P<quantity>\d+(?:[.,]\d+)?)\s+"
            r"(?P<unit_price>[$€£₹A-ZRs.,\s]*\d[\d,]*(?:[.,]\d{2})?)\s+"
            r"(?P<line_total>[$€£₹A-ZRs.,\s]*\d[\d,]*(?:[.,]\d{2})?)$",
            re.I,
        ),
        re.compile(
            r"^(?P<description>[A-Za-z][A-Za-z0-9 /.,()&+\-]{2,}?)\s+"
            r"(?P<line_total>[$€£₹A-ZRs.,\s]*\d[\d,]*(?:[.,]\d{2})?)$",
            re.I,
        ),
    ]

    for line in _line_candidates(text):
        if re.search(r"\b(description|item|qty|quantity|unit price|rate|amount)\b", line, re.I):
            continue
        if TOTAL_WORDS.search(line):
            continue

        catalog_match = re.search(
            r"\b(?P<code>[A-Z]{1,6}['’]?[A-Z]{0,4}[-/]?\d{2,5})\b",
            line,
            re.I,
        )
        money_matches = list(money_pattern.finditer(line))
        if catalog_match and len(money_matches) >= 2:
            prefix = line[catalog_match.end() : money_matches[0].start()]
            quantity = None
            quantity_match = re.search(
                r"\b(?P<quantity>\d+(?:[.,]\d+)?)\s+(?:pcs|pos|sets|boxes|packs|kits?|lots?)\b",
                prefix,
                re.I,
            )
            if quantity_match:
                quantity = _parse_number(quantity_match.group("quantity"))
                description = prefix[: quantity_match.start()]
            else:
                description = prefix

            money_values = [_parse_number(match.group(0)) for match in money_matches]
            money_values = [value for value in money_values if value is not None]
            if len(money_values) >= 2:
                unit_price = money_values[0] if quantity is not None else None
                line_total = money_values[-3] if len(money_values) >= 4 else money_values[-1]
                if quantity is not None and unit_price is not None:
                    expected_line_total = round(float(quantity) * float(unit_price), 2)
                    actual_line_total = float(line_total)
                    difference = abs(expected_line_total - actual_line_total)
                    relative_base = max(abs(expected_line_total), abs(actual_line_total), 1)
                    if difference / relative_base > get_settings().validation_amount_relative_tolerance:
                        quantity = None
                        unit_price = None
                items.append(
                    {
                        "description": _clean_text(
                            f"{catalog_match.group('code').upper()} {description}"
                        ),
                        "quantity": quantity,
                        "unit_price": unit_price,
                        "line_total": line_total,
                    }
                )
                continue

        for pattern in line_patterns:
            match = pattern.search(line)
            if not match:
                continue
            data = match.groupdict()
            item = {
                "description": _clean_text(data.get("description")),
                "quantity": _parse_number(data.get("quantity")),
                "unit_price": _parse_number(data.get("unit_price")),
                "line_total": _parse_number(data.get("line_total")),
            }
            if item["description"] or item["line_total"] is not None:
                items.append(item)
            break

    return _dedupe_items(items)


def _extract_amount_from_tables(tables: list, labels: list[str]) -> float | None:
    normalized_labels = [_normalize_label(label) for label in labels]
    for table in tables or []:
        for raw_row in table or []:
            row = _compact_row(raw_row)
            normalized_row = " ".join(_normalize_label(cell) for cell in row if cell)
            if not any(label in normalized_row for label in normalized_labels):
                continue
            for cell in reversed(row):
                amount = _parse_number(cell)
                if amount is not None:
                    return amount
    return None


def _extract_summary_amount_from_tables(tables: list, labels: list[str]) -> float | None:
    normalized_labels = [_normalize_label(label) for label in labels]
    for table in tables or []:
        for raw_row in table or []:
            row = _compact_row(raw_row)
            non_empty_cells = [cell for cell in row if cell]
            if not non_empty_cells:
                continue

            first_cell = _normalize_label(non_empty_cells[0])
            if not any(
                first_cell == label or first_cell.startswith(label + " ")
                for label in normalized_labels
            ):
                continue

            for cell in reversed(row):
                amount = _parse_number(cell)
                if amount is not None:
                    return amount
    return None


def _looks_like_bank_statement(text: str, tables: list) -> bool:
    normalized = _normalize_label(text[:5000])
    statement_markers = [
        "bank statement",
        "account statement",
        "statement period",
        "opening balance",
        "closing balance",
        "transaction date",
        "available balance",
    ]
    if any(marker in normalized for marker in statement_markers):
        return True
    if (
        "date" in normalized
        and "particulars" in normalized
        and "balance" in normalized
        and ("payment" in normalized or "receipt" in normalized or "debit" in normalized or "credit" in normalized)
    ):
        return True

    table_items = _map_table_to_statement_transactions(tables)
    return len(table_items) >= 2


def _extract_statement_period(text: str) -> tuple[str | None, str | None]:
    value = _extract_bank_text(text, STATEMENT_PERIOD_LABELS)
    if not value:
        return None, None
    search_text = value or text
    date_patterns = [
        r"\b\d{4}[-/]\d{1,2}[-/]\d{1,2}\b",
        r"\b\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}\b",
        r"\b\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4}\b",
        r"\b[A-Za-z]{3,9}\s+\d{1,2}\s+\d{4}\b",
    ]
    matches: list[str] = []
    for pattern in date_patterns:
        matches.extend(re.findall(pattern, search_text))
        if len(matches) >= 2:
            break
    if len(matches) >= 2:
        return _parse_date(matches[0]), _parse_date(matches[1])
    if len(matches) == 1:
        parsed = _parse_date(matches[0])
        return parsed, parsed
    return None, None


def _sum_transactions(items: list[dict], key: str) -> float | None:
    values = [item.get(key) for item in items if item.get(key) is not None]
    if not values:
        return None
    return round(sum(float(value) for value in values), 2)


def _item_quality_score(item: dict) -> int:
    score = 0
    score += 2 if _clean_text(item.get("description")) else 0
    score += 2 if item.get("quantity") is not None else 0
    score += 2 if item.get("unit_price") is not None else 0
    score += 3 if item.get("line_total") is not None else 0
    return score


def _item_set_quality_score(items: list[dict]) -> int:
    return sum(_item_quality_score(item) for item in items)


def _choose_best_items(table_items: list[dict], text_items: list[dict]) -> list[dict]:
    if not table_items:
        return text_items
    if not text_items:
        return table_items

    table_has_incomplete_rows = any(_item_quality_score(item) < 7 for item in table_items)
    text_has_complete_rows = any(_item_quality_score(item) >= 7 for item in text_items)
    if table_has_incomplete_rows and text_has_complete_rows:
        return text_items

    if _item_set_quality_score(text_items) > _item_set_quality_score(table_items):
        return text_items
    return table_items


def _extract_supplier_name(text: str) -> str | None:
    labeled = _extract_labeled_text(text, SUPPLIER_LABELS)
    if labeled:
        return labeled
    block = _extract_block_value(text, ["from", "supplier", "vendor", "merchant", "issuer"])
    if block:
        return block

    for line in _line_candidates(text)[:8]:
        if _normalize_label(line).startswith(
            ("estimate to", "quotation to", "quote to", "invoice to", "bill to", "sold to")
        ):
            continue
        if re.search(
            r"\b(estimate|quotation|quote|invoice|bill|receipt)\s+(?:no|number|#)\b|\b(issue|issued|valid|invoice|bill|receipt|due)\s+date\b",
            line,
            re.I,
        ):
            continue
        if not re.search(r"\bestimate\b|\bquotation\b|\bquote\b|\binvoice\b|\bbill\b|\breceipt\b", line, re.I):
            continue
        candidate = re.sub(
            r"\b(project\s+)?(estimate|quotation|quote|tax\s+invoice|invoice|bill|receipt)\b",
            " ",
            line,
            flags=re.I,
        )
        candidate = re.sub(r"(estimate|quotation|quote|invoice|bill|receipt)$", " ", candidate, flags=re.I)
        candidate = _clean_text(candidate)
        if candidate and len(candidate.split()) <= 6 and re.search(r"[A-Za-z]", candidate):
            return candidate

    for line in _line_candidates(text)[:8]:
        if not re.search(r"\b(estimate|quotation|quote|invoice|receipt|date|no\.?|number|total|amount)\b", line, re.I):
            return _clean_text(line)
    return None


def _extract_customer_from_tables(tables: list) -> str | None:
    for table in tables or []:
        for raw_row in table or []:
            row = _compact_row(raw_row)
            for cell in row:
                if not cell or "prepared for" not in cell.lower():
                    continue
                lines = [line.strip() for line in cell.splitlines() if line.strip()]
                for index, line in enumerate(lines):
                    if _normalize_label(line) == "prepared for" and index + 1 < len(lines):
                        return _clean_text(lines[index + 1])
                    if _normalize_label(line).startswith("prepared for "):
                        return _clean_text(re.sub(r"(?i)^prepared for\s*", "", line))
    return None


def _extract_customer_from_estimate_to_section(text: str) -> str | None:
    lines = _line_candidates(text)
    heading_patterns = ("estimate to", "quotation to", "quote to", "invoice to", "bill to", "sold to")

    for index, line in enumerate(lines):
        normalized = _normalize_label(line)
        if not normalized.startswith(heading_patterns):
            continue

        same_line = re.sub(
            r"(?i)^(?:estimate|quotation|quote|invoice|bill|sold)\s+to\b[:\s-]*",
            "",
            line,
        ).strip()
        same_line = re.split(
            r"(?i)\b(?:project|requirement|details|currency|payment terms)\b",
            same_line,
            maxsplit=1,
        )[0].strip(" :-")
        if same_line:
            return _clean_text(same_line)

        for following_line in lines[index + 1 : index + 5]:
            candidate = re.split(
                r"(?i)\b(?:supply of|attn:|attention:|no\.|address:|email:|phone:|currency|payment terms)\b",
                following_line,
                maxsplit=1,
            )[0].strip(" :-")
            if candidate:
                return _clean_text(candidate)
    return None


def _normalize_items(items: list[dict]) -> list[dict]:
    normalized_items: list[dict] = []
    for item in items:
        description = _clean_text(item.get("description"))
        if description and TOTAL_WORDS.fullmatch(description):
            continue
        normalized_items.append(
            _complete_item_amounts(
                {
                    "transaction_date": _parse_date(item.get("transaction_date")),
                    "description": description,
                    "reference": _clean_text(item.get("reference")),
                    "debit": _parse_number(item.get("debit")),
                    "credit": _parse_number(item.get("credit")),
                    "balance": _parse_number(item.get("balance")),
                    "quantity": _parse_number(item.get("quantity")),
                    "unit_price": _parse_number(item.get("unit_price")),
                    "line_total": _parse_number(item.get("line_total")),
                }
            )
        )
    return _dedupe_items(normalized_items)


def _dedupe_issues(issues: list[Any]) -> list[str]:
    deduped: list[str] = []
    seen: set[str] = set()
    for issue in issues:
        cleaned = _clean_text(issue)
        if not cleaned:
            continue
        key = cleaned.lower()
        if key in seen:
            continue
        seen.add(key)
        deduped.append(cleaned)
    return deduped


def map_text_and_tables_to_estimate(text: str, tables: list, filename: str) -> EstimateDict:
    normalized_text = _normalize_ocr_text(text or "")
    estimate = _empty_estimate(filename, "pymupdf_pdfplumber")
    is_bank_statement = _looks_like_bank_statement(normalized_text, tables)
    estimate["document_type"] = "bank_statement" if is_bank_statement else "estimate"

    estimate["estimate_no"] = _extract_labeled_text(normalized_text, ESTIMATE_NUMBER_LABELS)
    estimate["estimate_date"] = _parse_date(_extract_labeled_text(normalized_text, DATE_LABELS))
    estimate["supplier_name"] = _extract_supplier_name(normalized_text)
    estimate["customer_name"] = _extract_labeled_text(
        normalized_text, CUSTOMER_LABELS
    ) or _extract_customer_from_estimate_to_section(
        normalized_text
    ) or _extract_customer_from_tables(
        tables
    ) or _extract_block_value(
        normalized_text, ["bill to", "billed to", "customer", "client", "to"]
    )
    estimate["bank_name"] = _extract_labeled_segment_text(
        normalized_text, ["bank", *BANK_NAME_LABELS]
    ) or _extract_labeled_text(
        normalized_text, BANK_NAME_LABELS
    )
    estimate["branch_name"] = _extract_bank_text(normalized_text, BRANCH_NAME_LABELS)
    estimate["account_name"] = _extract_bank_text(normalized_text, ACCOUNT_NAME_LABELS)
    estimate["account_number"] = _extract_bank_text(normalized_text, ACCOUNT_NUMBER_LABELS)
    estimate["swift_code"] = _extract_bank_text(normalized_text, SWIFT_CODE_LABELS)
    estimate["iban"] = _extract_bank_text(normalized_text, IBAN_LABELS)
    estimate["routing_number"] = _extract_bank_text(normalized_text, ROUTING_NUMBER_LABELS)
    estimate["payment_terms"] = _extract_bank_text(normalized_text, PAYMENT_TERMS_LABELS)
    estimate["currency"] = _extract_currency(normalized_text)
    if is_bank_statement:
        period_start, period_end = _extract_statement_period(normalized_text)
        estimate["statement_period_start"] = period_start
        estimate["statement_period_end"] = period_end
        estimate["opening_balance"] = _extract_labeled_amount(
            normalized_text, OPENING_BALANCE_LABELS
        ) or _extract_amount_from_tables(tables, OPENING_BALANCE_LABELS)
        estimate["closing_balance"] = _extract_labeled_amount(
            normalized_text, CLOSING_BALANCE_LABELS
        ) or _extract_amount_from_tables(tables, CLOSING_BALANCE_LABELS)
        estimate["total_debits"] = _extract_labeled_amount(
            normalized_text, TOTAL_DEBITS_LABELS
        ) or _extract_amount_from_tables(tables, TOTAL_DEBITS_LABELS)
        estimate["total_credits"] = _extract_labeled_amount(
            normalized_text, TOTAL_CREDITS_LABELS
        ) or _extract_amount_from_tables(tables, TOTAL_CREDITS_LABELS)

    estimate["subtotal"] = _extract_labeled_amount(
        normalized_text, SUBTOTAL_LABELS
    ) or _extract_amount_from_tables(tables, SUBTOTAL_LABELS)
    estimate["tax"] = _extract_labeled_amount(
        normalized_text, TAX_LABELS
    ) or _extract_amount_from_tables(tables, TAX_LABELS)
    estimate["discount"] = _extract_labeled_amount(
        normalized_text, DISCOUNT_LABELS
    ) or _extract_amount_from_tables(tables, DISCOUNT_LABELS)
    estimate["additional_charges"] = _extract_labeled_amount_from_lines(
        normalized_text, ADDITIONAL_CHARGE_LABELS
    ) or _extract_summary_amount_from_tables(tables, ADDITIONAL_CHARGE_LABELS)
    estimate["grand_total"] = _extract_labeled_amount(
        normalized_text, GRAND_TOTAL_LABELS
    ) or _extract_amount_from_tables(tables, GRAND_TOTAL_LABELS)

    if is_bank_statement:
        table_transactions = _map_table_to_statement_transactions(tables)
        text_transactions = _fallback_statement_transactions_from_text(normalized_text)
        estimate["items"] = table_transactions or text_transactions
        if estimate["total_debits"] is None:
            estimate["total_debits"] = _sum_transactions(estimate["items"], "debit")
        if estimate["total_credits"] is None:
            estimate["total_credits"] = _sum_transactions(estimate["items"], "credit")
        if estimate["estimate_no"] is None:
            estimate["estimate_no"] = estimate.get("account_number")
        if estimate["estimate_date"] is None:
            estimate["estimate_date"] = estimate.get("statement_period_end")
        if estimate["closing_balance"] is not None:
            estimate["grand_total"] = estimate.get("closing_balance")
        elif estimate["grand_total"] is None:
            estimate["grand_total"] = estimate.get("closing_balance")
    else:
        table_items = _map_table_to_items(tables)
        text_items = _fallback_line_items_from_text(normalized_text)
        estimate["items"] = _choose_best_items(table_items, text_items)

    return normalize_estimate_data(estimate)


def map_ocr_to_estimate(ocr_result: dict, filename: str) -> EstimateDict:
    text = ocr_result.get("text") or ""
    estimate = map_text_and_tables_to_estimate(text, ocr_result.get("tables") or [], filename)
    estimate["extraction_method"] = ocr_result.get("extraction_method") or "ocr"
    estimate["issues"].extend(ocr_result.get("issues") or [])
    confidence = ocr_result.get("confidence")
    if confidence is not None and confidence < get_settings().ocr_min_confidence:
        estimate.setdefault("issues", []).append(
            f"OCR average confidence is low: {confidence}%."
        )
    return normalize_estimate_data(estimate)


def normalize_estimate_data(raw_data: dict) -> EstimateDict:
    estimate = _empty_estimate(raw_data.get("source_file", ""), raw_data.get("extraction_method", "unknown"))

    for key in estimate:
        if key in {"items", "issues"}:
            continue
        estimate[key] = raw_data.get(key, estimate[key])

    estimate["estimate_no"] = _clean_estimate_number(estimate.get("estimate_no"))
    estimate["estimate_date"] = _parse_date(estimate.get("estimate_date"))
    estimate["document_type"] = _clean_text(estimate.get("document_type")) or "estimate"
    estimate["statement_period_start"] = _parse_date(estimate.get("statement_period_start"))
    estimate["statement_period_end"] = _parse_date(estimate.get("statement_period_end"))
    estimate["supplier_name"] = _clean_party_name(estimate.get("supplier_name"))
    estimate["customer_name"] = _clean_party_name(estimate.get("customer_name"))
    estimate["bank_name"] = _clean_text(estimate.get("bank_name"))
    estimate["branch_name"] = _clean_branch_name(estimate.get("branch_name"))
    estimate["account_name"] = _clean_text(estimate.get("account_name"))
    estimate["account_number"] = _clean_bank_identifier(estimate.get("account_number"))
    estimate["swift_code"] = _clean_bank_identifier(estimate.get("swift_code"))
    estimate["iban"] = _clean_bank_identifier(estimate.get("iban"))
    estimate["routing_number"] = _clean_bank_identifier(estimate.get("routing_number"))
    estimate["payment_terms"] = _clean_text(estimate.get("payment_terms"))
    estimate["currency"] = _clean_text(estimate.get("currency"))
    estimate["subtotal"] = _parse_number(raw_data.get("subtotal"))
    estimate["opening_balance"] = _parse_number(raw_data.get("opening_balance"))
    estimate["closing_balance"] = _parse_number(raw_data.get("closing_balance"))
    estimate["total_debits"] = _parse_number(raw_data.get("total_debits")) or 0.0
    estimate["total_credits"] = _parse_number(raw_data.get("total_credits")) or 0.0
    estimate["tax"] = _parse_number(raw_data.get("tax")) or 0.0
    estimate["discount"] = _parse_number(raw_data.get("discount")) or 0.0
    estimate["additional_charges"] = _parse_number(raw_data.get("additional_charges")) or 0.0
    estimate["grand_total"] = _parse_number(raw_data.get("grand_total"))
    estimate["issues"] = _dedupe_issues(raw_data.get("issues") or [])
    estimate["items"] = _normalize_items(raw_data.get("items") or [])

    if estimate["document_type"] != "bank_statement":
        line_total_sum = _sum_line_totals(estimate["items"])
        if estimate["subtotal"] is None and line_total_sum is not None:
            estimate["subtotal"] = line_total_sum
        if estimate["grand_total"] is None and estimate["subtotal"] is not None:
            estimate["grand_total"] = round(
                float(estimate["subtotal"])
                + float(estimate["tax"] or 0)
                + float(estimate["additional_charges"] or 0)
                - float(estimate["discount"] or 0),
                2,
            )
    return estimate
