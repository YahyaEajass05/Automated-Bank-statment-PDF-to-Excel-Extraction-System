from typing import Any, Literal, Optional

from pydantic import BaseModel, Field


class EstimateItem(BaseModel):
    transaction_date: Optional[str] = None
    description: Optional[str] = None
    reference: Optional[str] = None
    debit: Optional[float] = None
    credit: Optional[float] = None
    balance: Optional[float] = None
    quantity: Optional[float] = None
    unit_price: Optional[float] = None
    line_total: Optional[float] = None


class EstimateRecord(BaseModel):
    document_type: Optional[str] = "estimate"
    estimate_no: Optional[str] = None
    estimate_date: Optional[str] = None
    statement_period_start: Optional[str] = None
    statement_period_end: Optional[str] = None
    supplier_name: Optional[str] = None
    customer_name: Optional[str] = None
    bank_name: Optional[str] = None
    branch_name: Optional[str] = None
    account_name: Optional[str] = None
    account_number: Optional[str] = None
    swift_code: Optional[str] = None
    iban: Optional[str] = None
    routing_number: Optional[str] = None
    payment_terms: Optional[str] = None
    currency: Optional[str] = None
    items: list[EstimateItem] = Field(default_factory=list)
    subtotal: Optional[float] = None
    opening_balance: Optional[float] = None
    closing_balance: Optional[float] = None
    total_debits: Optional[float] = None
    total_credits: Optional[float] = None
    tax: Optional[float] = None
    discount: Optional[float] = None
    additional_charges: Optional[float] = None
    grand_total: Optional[float] = None
    source_file: str = ""
    extraction_method: str = ""
    status: Literal["success", "needs_review", "error"] = "success"
    issues: list[str] = Field(default_factory=list)
    validation_summary: dict[str, Any] = Field(default_factory=dict)
