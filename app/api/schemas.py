"""Pydantic request and response schemas."""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    identifier: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=12, max_length=256)


class LoginRequest(BaseModel):
    identifier: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=256)


class BusinessCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=160)


class BookCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    opening_balance_minor: int | None = Field(default=None, ge=0)
    opening_balance_date: date | None = None


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    full_name: str
    email_normalized: str | None
    phone_e164: str | None


class BusinessResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    currency_code: str


class BookResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    business_id: str
    name: str


class OwnerBookResponse(BookResponse):
    opening_balance_minor: int | None


class CategoryCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=80)


class CategoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    business_id: str
    name: str


class TransactionCreateRequest(BaseModel):
    client_operation_id: str = Field(min_length=16, max_length=64)
    transaction_kind: Literal["SALE", "PURCHASE", "EXPENSE"]
    description: str = Field(min_length=1, max_length=200)
    amount_minor: int = Field(gt=0, le=9_000_000_000_000_000)
    paid_now_minor: int | None = Field(default=None, ge=0, le=9_000_000_000_000_000)
    due_date: date | None = None
    transaction_date: date
    category_id: str | None = None
    quantity: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=3)
    unit_price_minor: int | None = Field(default=None, ge=0, le=9_000_000_000_000_000)
    remark: str | None = Field(default=None, max_length=500)


class TransactionReverseRequest(BaseModel):
    client_operation_id: str = Field(min_length=16, max_length=64)
    transaction_date: date
    reason: str = Field(min_length=1, max_length=500)


class TransactionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    book_id: str
    reversal_of_transaction_id: str | None
    category_id: str | None
    transaction_kind: str
    description: str
    amount_minor: int
    cash_amount_minor: int
    quantity: Decimal | None
    unit_price_minor: int | None
    transaction_date: date
    remark: str | None


class OfflineTransactionRequest(BaseModel):
    book_id: str = Field(min_length=1, max_length=36)
    client_operation_id: str = Field(min_length=16, max_length=64)
    transaction_kind: Literal["SALE", "PURCHASE", "EXPENSE"]
    description: str = Field(min_length=1, max_length=200)
    amount_minor: int = Field(gt=0, le=9_000_000_000_000_000)
    paid_now_minor: int | None = Field(default=None, ge=0, le=9_000_000_000_000_000)
    due_date: date | None = None
    transaction_date: date
    queued_at: AwareDatetime
    category_id: str | None = None
    quantity: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=3)
    unit_price_minor: int | None = Field(default=None, ge=0, le=9_000_000_000_000_000)
    remark: str | None = Field(default=None, max_length=500)


class OfflineSyncRequest(BaseModel):
    operations: list[OfflineTransactionRequest] = Field(min_length=1, max_length=100)


class OfflineSyncItemResponse(BaseModel):
    client_operation_id: str
    status: Literal["accepted", "replayed", "rejected"]
    transaction_id: str | None = None
    message: str | None = None


class OfflineSyncResponse(BaseModel):
    results: list[OfflineSyncItemResponse]


class SyncPullTransactionResponse(TransactionResponse):
    created_at: datetime


class SyncPullResponse(BaseModel):
    book_id: str
    transactions: list[SyncPullTransactionResponse]
    next_cursor: str | None
    has_more: bool


class CategoryReportRow(BaseModel):
    category_name: str
    amount_minor: int


class ReportTransactionRow(BaseModel):
    transaction_date: date
    transaction_kind: str
    description: str
    category_name: str
    amount_minor: int
    cash_amount_minor: int
    is_reversal: bool


class BookReportResponse(BaseModel):
    book_id: str
    book_name: str
    business_name: str
    currency_code: str
    date_from: date | None
    date_to: date | None
    opening_balance_minor: int
    closing_cash_balance_minor: int
    entry_count: int
    sales_total_minor: int
    purchases_total_minor: int
    expenses_total_minor: int
    cash_received_minor: int
    cash_paid_minor: int
    customer_credit_outstanding_minor: int
    supplier_credit_outstanding_minor: int
    categories: list[CategoryReportRow]
    transactions: list[ReportTransactionRow]


class CashBalanceResponse(BaseModel):
    book_id: str
    currency_code: str
    cash_balance_minor: int


class SettlementCreateRequest(BaseModel):
    client_operation_id: str = Field(min_length=16, max_length=64)
    amount_minor: int = Field(gt=0, le=9_000_000_000_000_000)
    settlement_date: date
    payment_method: str | None = Field(default=None, max_length=40)
    remark: str | None = Field(default=None, max_length=500)


class SettlementReverseRequest(BaseModel):
    client_operation_id: str = Field(min_length=16, max_length=64)
    settlement_date: date
    reason: str = Field(min_length=1, max_length=500)


class SettlementResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    obligation_id: str
    reversal_of_settlement_id: str | None
    amount_minor: int
    settlement_date: date
    payment_method: str | None
    remark: str | None


class CreditObligationResponse(BaseModel):
    id: str
    book_id: str
    originating_transaction_id: str
    direction: str
    original_amount_minor: int
    outstanding_amount_minor: int
    due_date: date | None
    status: str


class MemberInvitationRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    membership_type: Literal["PARTNER", "REPRESENTATIVE"]
    permission_codes: list[str] = Field(default_factory=list, max_length=30)


class MemberInvitationCreatedResponse(BaseModel):
    id: str
    business_id: str
    email: str
    membership_type: str
    permission_codes: list[str]
    expires_at: datetime
    invitation_token: str


class MemberInvitationAcceptRequest(BaseModel):
    invitation_token: str = Field(min_length=20, max_length=256)


class MemberResponse(BaseModel):
    membership_id: str
    business_id: str
    user_id: str
    full_name: str
    email: str | None
    membership_type: str
    permission_codes: list[str]


class MemberPermissionSetRequest(BaseModel):
    permission_codes: list[str] = Field(default_factory=list, max_length=30)
    book_id: str | None = None


class TransactionChangeRequest(BaseModel):
    action: Literal["TRANSACTION_UPDATE", "TRANSACTION_REVERSE"]
    reason: str = Field(min_length=1, max_length=500)
    proposed_changes: dict[str, object] = Field(default_factory=dict)


class ApprovalDecisionRequest(BaseModel):
    decision: Literal["APPROVE", "REJECT"]
    decision_note: str | None = Field(default=None, max_length=500)


class ApprovalResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    business_id: str
    book_id: str | None
    requester_user_id: str
    target_type: str
    target_id: str
    action: str
    reason: str
    proposed_changes: dict[str, object]
    target_version: str | None
    status: str
    decision_by_user_id: str | None
    decision_at: datetime | None
    decision_note: str | None
    created_at: datetime
