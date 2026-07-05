from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

import xlsxwriter


ESTIMATE_COLUMNS = [
    ("record_id", "Record ID", "text", 18),
    ("estimate_no", "Estimate Number", "text", 18),
    ("estimate_date", "Estimate Date", "text", 16),
    ("supplier_name", "Supplier/Company Name", "text", 28),
    ("customer_name", "Customer/Client Name", "text", 28),
    ("bank_name", "Bank Name", "text", 28),
    ("branch_name", "Branch Name", "text", 22),
    ("account_name", "Account Name", "text", 28),
    ("account_number", "Account Number", "text", 22),
    ("swift_code", "SWIFT/BIC", "text", 16),
    ("iban", "IBAN", "text", 24),
    ("routing_number", "Routing/IFSC/Sort Code", "text", 22),
    ("payment_terms", "Payment/Repayment Terms", "long_text", 36),
    ("currency", "Currency", "text", 10),
    ("item_no", "Item #", "integer", 9),
    ("description", "Item Description", "text", 42),
    ("quantity", "Quantity", "quantity", 12),
    ("unit_price", "Unit Price", "money", 14),
    ("line_total", "Line Total", "money", 14),
    ("calculated_line_total", "Calculated Line Total", "money", 18),
    ("line_total_difference", "Line Difference", "money", 16),
    ("subtotal", "Subtotal", "money", 14),
    ("tax", "Tax/VAT", "money", 14),
    ("discount", "Discount", "money", 14),
    ("additional_charges", "Additional Charges", "money", 18),
    ("grand_total", "Grand Total", "money", 16),
    ("calculated_grand_total", "Calculated Grand Total", "money", 20),
    ("grand_total_difference", "Grand Total Difference", "money", 22),
    ("source_file", "Source Filename", "text", 30),
    ("extraction_method", "Extraction Method Used", "text", 24),
    ("status", "Status", "status", 16),
    ("issue_count", "Issue Count", "integer", 12),
    ("issues", "Issues", "long_text", 70),
]

ESTIMATE_ALWAYS_COLUMNS = {
    "record_id",
    "estimate_no",
    "estimate_date",
    "supplier_name",
    "customer_name",
    "currency",
    "item_no",
    "description",
    "quantity",
    "unit_price",
    "line_total",
    "calculated_line_total",
    "line_total_difference",
    "subtotal",
    "tax",
    "discount",
    "additional_charges",
    "grand_total",
    "calculated_grand_total",
    "grand_total_difference",
    "source_file",
    "extraction_method",
    "status",
    "issue_count",
    "issues",
}

STATEMENT_COLUMNS = [
    ("record_id", "Record ID", "text", 18),
    ("source_file", "Source Filename", "text", 30),
    ("account_number", "Account Number", "text", 22),
    ("statement_holder", "Statement Holder", "text", 28),
    ("bank_name", "Bank Name", "text", 28),
    ("branch_name", "Branch Name", "text", 22),
    ("currency", "Currency", "text", 10),
    ("statement_period_start", "Statement Period Start", "text", 20),
    ("statement_period_end", "Statement Period End", "text", 20),
    ("opening_balance", "Opening Balance", "money", 16),
    ("transaction_no", "Transaction #", "integer", 13),
    ("transaction_date", "Transaction Date", "text", 18),
    ("description", "Particulars", "text", 46),
    ("reference", "Reference", "text", 24),
    ("debit", "Payments/Debit", "money", 16),
    ("credit", "Receipts/Credit", "money", 16),
    ("balance", "Balance", "money", 16),
    ("closing_balance", "Closing Balance", "money", 16),
    ("total_debits", "Total Debits", "money", 16),
    ("total_credits", "Total Credits", "money", 16),
    ("extraction_method", "Extraction Method Used", "text", 24),
    ("status", "Status", "status", 16),
    ("issue_count", "Issue Count", "integer", 12),
    ("issues", "Issues", "long_text", 70),
]

STATEMENT_ALWAYS_COLUMNS = {
    "record_id",
    "source_file",
    "account_number",
    "statement_holder",
    "currency",
    "opening_balance",
    "transaction_no",
    "transaction_date",
    "description",
    "debit",
    "credit",
    "balance",
    "closing_balance",
    "total_debits",
    "total_credits",
    "extraction_method",
    "status",
    "issue_count",
}

ERROR_COLUMNS = [
    ("source_file", "Source Filename", "text", 34),
    ("error_message", "Error Message", "long_text", 90),
    ("status", "Status", "status", 16),
]


def _coalesce(value: Any, default: Any = "") -> Any:
    return default if value is None else value


def _round_or_none(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return round(float(value), 2)
    except (TypeError, ValueError):
        return None


def _record_id(estimate: dict, item_number: int) -> str:
    source = Path(str(estimate.get("source_file") or "unknown")).stem
    estimate_no = estimate.get("estimate_no") or "missing-estimate-no"
    return f"{source}-{estimate_no}-{item_number:03d}"


def _estimate_rows(estimate: dict) -> Iterable[dict[str, Any]]:
    items = estimate.get("items") or [
        {"description": None, "quantity": None, "unit_price": None, "line_total": None}
    ]
    issues = estimate.get("issues") or []
    issue_text = "; ".join(str(issue) for issue in issues if issue)

    subtotal = _round_or_none(estimate.get("subtotal"))
    opening_balance = _round_or_none(estimate.get("opening_balance"))
    closing_balance = _round_or_none(estimate.get("closing_balance"))
    total_debits = _round_or_none(estimate.get("total_debits")) or 0.0
    total_credits = _round_or_none(estimate.get("total_credits")) or 0.0
    tax = _round_or_none(estimate.get("tax")) or 0.0
    discount = _round_or_none(estimate.get("discount")) or 0.0
    additional_charges = _round_or_none(estimate.get("additional_charges")) or 0.0
    grand_total = _round_or_none(estimate.get("grand_total"))
    calculated_grand_total = None
    grand_total_difference = None
    if subtotal is not None and grand_total is not None:
        calculated_grand_total = round(subtotal + tax + additional_charges - discount, 2)
        grand_total_difference = round(grand_total - calculated_grand_total, 2)

    for item_number, item in enumerate(items, start=1):
        quantity = _round_or_none(item.get("quantity"))
        unit_price = _round_or_none(item.get("unit_price"))
        line_total = _round_or_none(item.get("line_total"))
        calculated_line_total = None
        line_total_difference = None

        if quantity is not None and unit_price is not None:
            calculated_line_total = round(quantity * unit_price, 2)
        if calculated_line_total is not None and line_total is not None:
            line_total_difference = round(line_total - calculated_line_total, 2)

        yield {
            "record_id": _record_id(estimate, item_number),
            "document_type": estimate.get("document_type"),
            "estimate_no": estimate.get("estimate_no"),
            "estimate_date": estimate.get("estimate_date"),
            "statement_period_start": estimate.get("statement_period_start"),
            "statement_period_end": estimate.get("statement_period_end"),
            "supplier_name": estimate.get("supplier_name"),
            "customer_name": estimate.get("customer_name"),
            "bank_name": estimate.get("bank_name"),
            "branch_name": estimate.get("branch_name"),
            "account_name": estimate.get("account_name"),
            "account_number": estimate.get("account_number"),
            "swift_code": estimate.get("swift_code"),
            "iban": estimate.get("iban"),
            "routing_number": estimate.get("routing_number"),
            "payment_terms": estimate.get("payment_terms"),
            "currency": estimate.get("currency"),
            "item_no": item_number,
            "transaction_no": item_number,
            "transaction_date": item.get("transaction_date"),
            "description": item.get("description"),
            "reference": item.get("reference"),
            "debit": _round_or_none(item.get("debit")),
            "credit": _round_or_none(item.get("credit")),
            "balance": _round_or_none(item.get("balance")),
            "quantity": quantity,
            "unit_price": unit_price,
            "line_total": line_total,
            "calculated_line_total": calculated_line_total,
            "line_total_difference": line_total_difference,
            "subtotal": subtotal,
            "opening_balance": opening_balance,
            "closing_balance": closing_balance,
            "total_debits": total_debits,
            "total_credits": total_credits,
            "tax": tax,
            "discount": discount,
            "additional_charges": additional_charges,
            "grand_total": grand_total,
            "calculated_grand_total": calculated_grand_total,
            "grand_total_difference": grand_total_difference,
            "statement_holder": estimate.get("account_name")
            or estimate.get("supplier_name")
            or estimate.get("customer_name"),
            "source_file": estimate.get("source_file"),
            "extraction_method": estimate.get("extraction_method"),
            "status": estimate.get("status"),
            "issue_count": len(issues),
            "issues": issue_text,
        }


def _is_bank_statement(estimate: dict) -> bool:
    return estimate.get("document_type") == "bank_statement"


def _all_document_rows(
    estimates: list[dict],
    status: str,
    *,
    bank_statement: bool | None = None,
) -> list[dict[str, Any]]:
    return [
        row
        for estimate in estimates
        if estimate.get("status") == status
        and (
            bank_statement is None
            or _is_bank_statement(estimate) == bank_statement
        )
        for row in _estimate_rows(estimate)
    ]


def _create_formats(workbook: xlsxwriter.Workbook) -> dict[str, Any]:
    return {
        "title": workbook.add_format(
            {"bold": True, "font_size": 16, "font_color": "#172033"}
        ),
        "subtitle": workbook.add_format({"font_color": "#526070"}),
        "header": workbook.add_format(
            {
                "bold": True,
                "bg_color": "#164E63",
                "font_color": "white",
                "border": 1,
                "valign": "vcenter",
            }
        ),
        "summary_label": workbook.add_format(
            {"bold": True, "bg_color": "#E8EEF3", "border": 1}
        ),
        "summary_value": workbook.add_format({"border": 1}),
        "text": workbook.add_format({"valign": "top"}),
        "long_text": workbook.add_format({"text_wrap": True, "valign": "top"}),
        "integer": workbook.add_format({"num_format": "0", "valign": "top"}),
        "quantity": workbook.add_format({"num_format": "#,##0.###", "valign": "top"}),
        "money": workbook.add_format({"num_format": "#,##0.00", "valign": "top"}),
        "status_success": workbook.add_format(
            {"bg_color": "#E7F5EC", "font_color": "#166534", "valign": "top"}
        ),
        "status_review": workbook.add_format(
            {"bg_color": "#FFF4D6", "font_color": "#92400E", "valign": "top"}
        ),
        "status_error": workbook.add_format(
            {"bg_color": "#FDECEC", "font_color": "#991B1B", "valign": "top"}
        ),
        "empty": workbook.add_format({"italic": True, "font_color": "#64748B"}),
        "warning": workbook.add_format({"bg_color": "#FFF4D6"}),
        "error": workbook.add_format({"bg_color": "#FDECEC"}),
    }


def _format_for_column(column_type: str, formats: dict[str, Any]):
    return formats.get(column_type, formats["text"])


def _write_cell(worksheet, row: int, column: int, value: Any, column_type: str, formats):
    if value is None or value == "":
        worksheet.write_blank(row, column, None, _format_for_column(column_type, formats))
        return

    if column_type in {"money", "quantity", "integer"} and isinstance(value, (int, float)):
        worksheet.write_number(row, column, value, _format_for_column(column_type, formats))
        return

    if column_type == "status":
        status = str(value)
        status_format = {
            "success": formats["status_success"],
            "needs_review": formats["status_review"],
            "error": formats["status_error"],
        }.get(status, formats["text"])
        worksheet.write(row, column, status, status_format)
        return

    worksheet.write(row, column, str(value), _format_for_column(column_type, formats))


def _setup_data_sheet(worksheet, columns: list[tuple], formats: dict[str, Any]) -> None:
    headers = [label for _, label, _, _ in columns]
    worksheet.write_row(0, 0, headers, formats["header"])
    worksheet.freeze_panes(1, 0)
    worksheet.set_row(0, 24)

    for index, (_, _, column_type, width) in enumerate(columns):
        worksheet.set_column(index, index, width, _format_for_column(column_type, formats))


def _add_table_if_rows(worksheet, row_count: int, columns: list[tuple], table_name: str) -> None:
    if row_count <= 0:
        return
    worksheet.add_table(
        0,
        0,
        row_count,
        len(columns) - 1,
        {
            "name": table_name,
            "style": "Table Style Medium 2",
            "columns": [{"header": label} for _, label, _, _ in columns],
        },
    )


def _column_index(key: str, columns: list[tuple]) -> int:
    for index, (column_key, *_rest) in enumerate(columns):
        if column_key == key:
            return index
    raise ValueError(f"Unknown column key: {key}")


def _column_index_or_none(key: str, columns: list[tuple]) -> int | None:
    for index, (column_key, *_rest) in enumerate(columns):
        if column_key == key:
            return index
    return None


def _is_blank(value: Any) -> bool:
    return value is None or value == ""


def _columns_with_data(
    columns: list[tuple],
    rows: list[dict[str, Any]],
    always_include: set[str],
) -> list[tuple]:
    if not rows:
        return columns
    selected = []
    for column in columns:
        key = column[0]
        if key in always_include or any(not _is_blank(row.get(key)) for row in rows):
            selected.append(column)
    return selected


def _apply_estimate_conditional_formats(
    worksheet, row_count: int, formats: dict[str, Any], columns: list[tuple]
) -> None:
    first_row = 1
    last_row = row_count
    line_diff_col = _column_index_or_none("line_total_difference", columns)
    grand_diff_col = _column_index_or_none("grand_total_difference", columns)
    issue_count_col = _column_index_or_none("issue_count", columns)

    for column in [line_diff_col, grand_diff_col]:
        if column is None:
            continue
        worksheet.conditional_format(
            first_row,
            column,
            last_row,
            column,
            {
                "type": "cell",
                "criteria": "not between",
                "minimum": -0.02,
                "maximum": 0.02,
                "format": formats["error"],
            },
        )

    if issue_count_col is not None:
        worksheet.conditional_format(
            first_row,
            issue_count_col,
            last_row,
            issue_count_col,
            {"type": "cell", "criteria": ">", "value": 0, "format": formats["warning"]},
        )


def _apply_issue_conditional_format(
    worksheet,
    row_count: int,
    columns: list[tuple],
    formats: dict[str, Any],
) -> None:
    issue_count_col = _column_index("issue_count", columns)
    worksheet.conditional_format(
        1,
        issue_count_col,
        row_count,
        issue_count_col,
        {"type": "cell", "criteria": ">", "value": 0, "format": formats["warning"]},
    )


def _write_estimate_sheet(
    worksheet,
    rows: list[dict[str, Any]],
    table_name: str,
    empty_message: str,
    formats: dict[str, Any],
) -> None:
    columns = _columns_with_data(
        ESTIMATE_COLUMNS,
        rows,
        ESTIMATE_ALWAYS_COLUMNS,
    )
    _setup_data_sheet(worksheet, columns, formats)
    worksheet.set_landscape()
    worksheet.set_paper(9)
    worksheet.fit_to_pages(1, 0)

    for row_index, row_data in enumerate(rows, start=1):
        for column_index, (key, _, column_type, _) in enumerate(columns):
            _write_cell(
                worksheet,
                row_index,
                column_index,
                row_data.get(key),
                column_type,
                formats,
            )

    if rows:
        _add_table_if_rows(worksheet, len(rows), columns, table_name)
        _apply_estimate_conditional_formats(worksheet, len(rows), formats, columns)
    else:
        worksheet.autofilter(0, 0, 0, len(columns) - 1)
        worksheet.write(1, 0, empty_message, formats["empty"])


def _write_statement_sheet(
    worksheet,
    rows: list[dict[str, Any]],
    table_name: str,
    empty_message: str,
    formats: dict[str, Any],
) -> None:
    columns = _columns_with_data(
        STATEMENT_COLUMNS,
        rows,
        STATEMENT_ALWAYS_COLUMNS,
    )
    _setup_data_sheet(worksheet, columns, formats)
    worksheet.set_landscape()
    worksheet.set_paper(9)
    worksheet.fit_to_pages(1, 0)

    for row_index, row_data in enumerate(rows, start=1):
        for column_index, (key, _, column_type, _) in enumerate(columns):
            _write_cell(
                worksheet,
                row_index,
                column_index,
                row_data.get(key),
                column_type,
                formats,
            )

    if rows:
        _add_table_if_rows(worksheet, len(rows), columns, table_name)
        _apply_issue_conditional_format(
            worksheet,
            len(rows),
            columns,
            formats,
        )
    else:
        worksheet.autofilter(0, 0, 0, len(columns) - 1)
        worksheet.write(1, 0, empty_message, formats["empty"])


def _write_error_sheet(worksheet, errors: list[dict], formats: dict[str, Any]) -> None:
    _setup_data_sheet(worksheet, ERROR_COLUMNS, formats)

    for row_index, error in enumerate(errors, start=1):
        for column_index, (key, _, column_type, _) in enumerate(ERROR_COLUMNS):
            _write_cell(
                worksheet,
                row_index,
                column_index,
                error.get(key),
                column_type,
                formats,
            )

    if errors:
        _add_table_if_rows(worksheet, len(errors), ERROR_COLUMNS, "ProcessingErrors")
    else:
        worksheet.autofilter(0, 0, 0, len(ERROR_COLUMNS) - 1)
        worksheet.write(1, 0, "No processing errors.", formats["empty"])


def _write_summary_sheet(
    worksheet,
    estimates: list[dict],
    errors: list[dict],
    success_rows: list[dict],
    review_rows: list[dict],
    formats: dict[str, Any],
    batch_metadata: dict[str, Any] | None = None,
) -> None:
    worksheet.set_tab_color("#2563EB")
    worksheet.set_column(0, 0, 28)
    worksheet.set_column(1, 1, 22)
    worksheet.set_column(3, 4, 28)

    worksheet.write(0, 0, "Financial Document Extraction Summary", formats["title"])
    worksheet.write(
        1,
        0,
        "Generated workbook for extracted estimate records, bank statement rows, review items, and processing errors.",
        formats["subtitle"],
    )

    unique_processed_files = {
        estimate.get("source_file") for estimate in estimates if estimate.get("source_file")
    }
    unique_error_files = {error.get("source_file") for error in errors if error.get("source_file")}
    successful_estimates = sum(1 for estimate in estimates if estimate.get("status") == "success")
    review_estimates = sum(
        1 for estimate in estimates if estimate.get("status") == "needs_review"
    )
    bank_statement_records = sum(1 for estimate in estimates if _is_bank_statement(estimate))
    estimate_records = len(estimates) - bank_statement_records

    batch_metadata = batch_metadata or {}
    summary_rows = [
        ("Batch ID", batch_metadata.get("batch_id") or ""),
        (
            "Generated At",
            batch_metadata.get("generated_at")
            or datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        ),
        ("Total Source Files", len(unique_processed_files | unique_error_files)),
        ("Estimate Records", estimate_records),
        ("Bank Statement Records", bank_statement_records),
        ("Successful Records", successful_estimates),
        ("Needs Review Records", review_estimates),
        ("Processing Errors", len(errors)),
        ("Extracted Data Rows", len(success_rows)),
        ("Review Data Rows", len(review_rows)),
    ]

    if batch_metadata.get("duration_ms") is not None:
        summary_rows.append(("Processing Duration (ms)", batch_metadata["duration_ms"]))

    for row_index, (label, value) in enumerate(summary_rows, start=3):
        worksheet.write(row_index, 0, label, formats["summary_label"])
        worksheet.write(row_index, 1, value, formats["summary_value"])

    worksheet.write(3, 3, "Extraction Method", formats["header"])
    worksheet.write(3, 4, "Document Count", formats["header"])

    method_counts = Counter(
        _coalesce(estimate.get("extraction_method"), "unknown") for estimate in estimates
    )
    if method_counts:
        for row_offset, (method, count) in enumerate(method_counts.most_common(), start=4):
            worksheet.write(row_offset, 3, method, formats["text"])
            worksheet.write_number(row_offset, 4, count, formats["integer"])
    else:
        worksheet.write(4, 3, "No estimate records processed.", formats["empty"])


def generate_estimates_excel(
    estimates: list,
    errors: list,
    output_path: str,
    batch_metadata: dict[str, Any] | None = None,
) -> str:
    workbook = xlsxwriter.Workbook(output_path)
    formats = _create_formats(workbook)

    estimate_success_rows = _all_document_rows(
        estimates,
        "success",
        bank_statement=False,
    )
    statement_success_rows = _all_document_rows(
        estimates,
        "success",
        bank_statement=True,
    )
    estimate_review_rows = _all_document_rows(
        estimates,
        "needs_review",
        bank_statement=False,
    )
    statement_review_rows = _all_document_rows(
        estimates,
        "needs_review",
        bank_statement=True,
    )
    success_rows = estimate_success_rows + statement_success_rows
    review_rows = estimate_review_rows + statement_review_rows

    summary_sheet = workbook.add_worksheet("Summary")
    _write_summary_sheet(
        summary_sheet,
        estimates,
        errors,
        success_rows,
        review_rows,
        formats,
        batch_metadata=batch_metadata,
    )

    if statement_success_rows:
        statement_sheet = workbook.add_worksheet("Bank Statements")
        statement_sheet.set_tab_color("#0D9488")
        _write_statement_sheet(
            statement_sheet,
            statement_success_rows,
            "BankStatements",
            "No successful bank statement rows were produced.",
            formats,
        )

    if estimate_success_rows:
        success_sheet = workbook.add_worksheet("Extracted Estimates")
        success_sheet.set_tab_color("#16A34A")
        _write_estimate_sheet(
            success_sheet,
            estimate_success_rows,
            "ExtractedEstimates",
            "No successful estimate records were produced.",
            formats,
        )

    if statement_review_rows:
        statement_review_sheet = workbook.add_worksheet("Statement Review")
        statement_review_sheet.set_tab_color("#F59E0B")
        _write_statement_sheet(
            statement_review_sheet,
            statement_review_rows,
            "StatementReview",
            "No bank statement rows need review.",
            formats,
        )

    if estimate_review_rows:
        review_sheet = workbook.add_worksheet("Needs Review")
        review_sheet.set_tab_color("#F59E0B")
        _write_estimate_sheet(
            review_sheet,
            estimate_review_rows,
            "NeedsReview",
            "No estimate records need review.",
            formats,
        )

    if not any(
        [
            statement_success_rows,
            estimate_success_rows,
            statement_review_rows,
            estimate_review_rows,
        ]
    ):
        empty_sheet = workbook.add_worksheet("Extracted Data")
        empty_sheet.set_tab_color("#64748B")
        _write_statement_sheet(
            empty_sheet,
            [],
            "ExtractedData",
            "No extracted records were produced.",
            formats,
        )

    if errors:
        error_sheet = workbook.add_worksheet("Processing Errors")
        error_sheet.set_tab_color("#DC2626")
        _write_error_sheet(error_sheet, errors, formats)

    workbook.set_properties(
        {
            "title": "Extracted Financial Document Data",
            "subject": "Automated estimate, bank statement, and financial image extraction",
            "author": "Automated Financial Document Extraction System",
            "created": datetime.now(timezone.utc).replace(tzinfo=None),
        }
    )
    workbook.close()
    return output_path
