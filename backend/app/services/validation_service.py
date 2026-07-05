import re
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

from app.config import get_settings


IMPORTANT_FIELDS = {
    "supplier_name": "Supplier/company name is missing.",
    "grand_total": "Grand total is missing.",
}


def _has_value(value: Any) -> bool:
    return value is not None and str(value).strip() != ""


def _add_issue(issues: list[str], message: str) -> None:
    cleaned = re.sub(r"\s+", " ", str(message or "").strip())
    if not cleaned:
        return
    if cleaned.lower() not in {issue.lower() for issue in issues}:
        issues.append(cleaned)


def _dedupe_issues(values: list[Any]) -> list[str]:
    issues: list[str] = []
    for value in values:
        _add_issue(issues, str(value))
    return issues


def _to_decimal(value: Any) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError):
        return None


def _to_decimal_raw(value: Any) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


def _format_amount(value: Decimal | None) -> str:
    return "missing" if value is None else f"{value:.2f}"


def _amounts_match(actual: Decimal, expected: Decimal) -> bool:
    settings = get_settings()
    difference = abs(actual - expected)
    if difference <= Decimal(str(settings.validation_amount_abs_tolerance)):
        return True
    relative_base = max(abs(actual), abs(expected), Decimal("1"))
    relative_difference = difference / relative_base
    return relative_difference <= Decimal(str(settings.validation_amount_relative_tolerance))


def _clean_text(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "").strip())


def _is_valid_date(value: Any) -> bool:
    if not _has_value(value):
        return False
    text = _clean_text(value)
    for date_format in (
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
    ):
        try:
            datetime.strptime(text, date_format)
            return True
        except ValueError:
            continue
    return False


def _validate_required_fields(estimate: dict, issues: list[str]) -> None:
    if estimate.get("document_type") == "bank_statement":
        if not _has_value(estimate.get("account_number")):
            _add_issue(issues, "Account number is missing.")
        if not (_has_value(estimate.get("bank_name")) or _has_value(estimate.get("supplier_name"))):
            _add_issue(issues, "Bank name is missing.")
        currency = estimate.get("currency")
        if _has_value(currency) and not re.fullmatch(r"[A-Z]{3}", str(currency).strip().upper()):
            _add_issue(issues, f"Currency code is invalid: {currency}.")
        return

    settings = get_settings()
    if settings.validation_require_estimate_metadata:
        if not _has_value(estimate.get("estimate_no")):
            _add_issue(issues, "Estimate number is missing.")
        if not _has_value(estimate.get("estimate_date")):
            _add_issue(issues, "Estimate date is missing.")

    for field_name, message in IMPORTANT_FIELDS.items():
        if not _has_value(estimate.get(field_name)):
            _add_issue(issues, message)

    if _has_value(estimate.get("estimate_date")) and not _is_valid_date(
        estimate.get("estimate_date")
    ):
        _add_issue(issues, f"Estimate date is not in a recognized format: {estimate.get('estimate_date')}.")

    currency = estimate.get("currency")
    if _has_value(currency) and not re.fullmatch(r"[A-Z]{3}", str(currency).strip().upper()):
        _add_issue(issues, f"Currency code is invalid: {currency}.")


def _validate_document_amounts(estimate: dict, issues: list[str]) -> None:
    settings = get_settings()
    if estimate.get("document_type") == "bank_statement":
        opening_balance = _to_decimal(estimate.get("opening_balance"))
        closing_balance = _to_decimal(estimate.get("closing_balance"))
        total_debits = _to_decimal(estimate.get("total_debits")) or Decimal("0.00")
        total_credits = _to_decimal(estimate.get("total_credits")) or Decimal("0.00")
        if opening_balance is not None and closing_balance is not None:
            expected_closing = (opening_balance + total_credits - total_debits).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            if not _amounts_match(closing_balance, expected_closing):
                _add_issue(
                    issues,
                    "Closing balance mismatch: opening balance + credits - debits = "
                    f"{_format_amount(expected_closing)}, extracted closing balance = "
                    f"{_format_amount(closing_balance)}.",
                )
        return

    subtotal = _to_decimal(estimate.get("subtotal"))
    tax = _to_decimal(estimate.get("tax")) or Decimal("0.00")
    discount = _to_decimal(estimate.get("discount")) or Decimal("0.00")
    additional_charges = _to_decimal(estimate.get("additional_charges")) or Decimal("0.00")
    grand_total = _to_decimal(estimate.get("grand_total"))

    if subtotal is not None and subtotal < 0:
        _add_issue(issues, f"Subtotal is negative: {_format_amount(subtotal)}.")
    if tax < 0:
        _add_issue(issues, f"Tax/VAT is negative: {_format_amount(tax)}.")
    if discount < 0 and not settings.validation_allow_negative_discount:
        _add_issue(issues, f"Discount is negative: {_format_amount(discount)}.")
    if additional_charges < 0:
        _add_issue(issues, f"Additional charges are negative: {_format_amount(additional_charges)}.")
    if grand_total is not None and grand_total < 0:
        _add_issue(issues, f"Grand total is negative: {_format_amount(grand_total)}.")

    if subtotal is not None and grand_total is not None:
        expected_grand_total = (subtotal + tax + additional_charges - discount).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        if not _amounts_match(grand_total, expected_grand_total):
            _add_issue(
                issues,
                "Grand total mismatch: subtotal + tax + additional charges - discount = "
                f"{_format_amount(expected_grand_total)}, extracted grand total = "
                f"{_format_amount(grand_total)}.",
            )


def _validate_item(index: int, item: dict, issues: list[str]) -> Decimal | None:
    if item.get("document_type") == "bank_statement":
        if not _has_value(item.get("description")):
            _add_issue(issues, f"Transaction {index} description is missing.")
        if not (
            _has_value(item.get("debit"))
            or _has_value(item.get("credit"))
            or _has_value(item.get("balance"))
        ):
            _add_issue(issues, f"Transaction {index} amount or balance is missing.")
        return None

    if not _has_value(item.get("description")):
        _add_issue(issues, f"Line item {index} description is missing.")

    quantity = _to_decimal_raw(item.get("quantity"))
    unit_price = _to_decimal(item.get("unit_price"))
    line_total = _to_decimal(item.get("line_total"))

    if quantity is not None and quantity <= 0:
        _add_issue(issues, f"Line item {index} quantity must be greater than zero.")
    if unit_price is not None and unit_price < 0:
        _add_issue(issues, f"Line item {index} unit price is negative: {_format_amount(unit_price)}.")
    if line_total is None:
        _add_issue(issues, f"Line item {index} total is missing.")
    elif line_total < 0:
        _add_issue(issues, f"Line item {index} total is negative: {_format_amount(line_total)}.")

    if quantity is None and unit_price is not None:
        _add_issue(issues, f"Line item {index} quantity is missing.")
    if quantity is not None and unit_price is None:
        _add_issue(issues, f"Line item {index} unit price is missing.")

    if quantity is not None and unit_price is not None and line_total is not None:
        expected_total = (quantity * unit_price).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        if not _amounts_match(line_total, expected_total):
            _add_issue(
                issues,
                f"Line item {index} total mismatch: quantity x unit price = "
                f"{_format_amount(expected_total)}, extracted line total = "
                f"{_format_amount(line_total)}.",
            )

    return line_total


def _validate_items(estimate: dict, issues: list[str]) -> None:
    settings = get_settings()
    items = estimate.get("items") or []
    if settings.validation_require_line_items and not items:
        _add_issue(issues, "No line items were extracted.")
        return

    line_totals: list[Decimal] = []
    seen_items: set[tuple[str, str, str, str]] = set()

    for index, item in enumerate(items, start=1):
        item = item or {}
        if estimate.get("document_type") == "bank_statement":
            item = {**item, "document_type": "bank_statement"}
        line_total = _validate_item(index, item, issues)
        if line_total is not None:
            line_totals.append(line_total)

        if estimate.get("document_type") == "bank_statement":
            item_key = (
                _clean_text(item.get("transaction_date")).lower(),
                _clean_text(item.get("description")).lower(),
                _clean_text(item.get("reference")).lower(),
                str(item.get("debit") or ""),
                str(item.get("credit") or ""),
                str(item.get("balance") or ""),
            )
        else:
            item_key = (
                _clean_text(item.get("description")).lower(),
                str(item.get("quantity") or ""),
                str(item.get("unit_price") or ""),
                str(item.get("line_total") or ""),
            )
        if item_key in seen_items:
            _add_issue(issues, f"Line item {index} appears to be a duplicate.")
        seen_items.add(item_key)

    subtotal = _to_decimal(estimate.get("subtotal"))
    if subtotal is not None and line_totals:
        calculated_subtotal = sum(line_totals, Decimal("0.00")).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        if not _amounts_match(subtotal, calculated_subtotal):
            _add_issue(
                issues,
                "Subtotal mismatch: sum of line totals = "
                f"{_format_amount(calculated_subtotal)}, extracted subtotal = "
                f"{_format_amount(subtotal)}.",
            )


def _build_validation_summary(issues: list[str]) -> dict[str, Any]:
    return {
        "issue_count": len(issues),
        "is_valid": len(issues) == 0,
        "amount_abs_tolerance": get_settings().validation_amount_abs_tolerance,
        "amount_relative_tolerance": get_settings().validation_amount_relative_tolerance,
    }


def validate_estimate(estimate: dict) -> dict:
    issues = _dedupe_issues(list(estimate.get("issues") or []))

    _validate_required_fields(estimate, issues)
    _validate_items(estimate, issues)
    _validate_document_amounts(estimate, issues)

    estimate["issues"] = _dedupe_issues(issues)
    estimate["status"] = "needs_review" if estimate["issues"] else "success"
    estimate["validation_summary"] = _build_validation_summary(estimate["issues"])
    return estimate


def validate_estimates_batch(estimates: list[dict]) -> list[dict]:
    estimate_groups: dict[str, list[dict]] = {}

    for estimate in estimates:
        if estimate.get("document_type") == "bank_statement":
            continue
        estimate_no = _clean_text(estimate.get("estimate_no")).lower()
        if not estimate_no:
            continue
        estimate_groups.setdefault(estimate_no, []).append(estimate)

    for duplicate_group in estimate_groups.values():
        unique_sources = sorted(
            {
                _clean_text(estimate.get("source_file"))
                for estimate in duplicate_group
                if _clean_text(estimate.get("source_file"))
            }
        )
        if len(unique_sources) <= 1:
            continue

        source_list = ", ".join(unique_sources)
        for estimate in duplicate_group:
            issues = list(estimate.get("issues") or [])
            _add_issue(
                issues,
                f"Duplicate estimate number found across files: {source_list}.",
            )
            estimate["issues"] = _dedupe_issues(issues)
            estimate["status"] = "needs_review"
            estimate["validation_summary"] = _build_validation_summary(estimate["issues"])

    return estimates
