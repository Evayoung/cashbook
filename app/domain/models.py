"""Identity and business hierarchy persistence models."""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.infrastructure.database import Base


def utc_now() -> datetime:
    """Return an aware UTC timestamp."""
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(
            "(email_normalized IS NOT NULL AND phone_e164 IS NULL) OR "
            "(email_normalized IS NULL AND phone_e164 IS NOT NULL)",
            name="ck_user_one_login_contact",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    email_normalized: Mapped[str | None] = mapped_column(String(254), unique=True)
    phone_e164: Mapped[str | None] = mapped_column(String(16), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    sessions: Mapped[list[AuthSession]] = relationship(back_populates="user")


class AuthSession(Base):
    __tablename__ = "auth_sessions"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    user: Mapped[User] = relationship(back_populates="sessions")


class Business(Base):
    __tablename__ = "businesses"
    __table_args__ = (
        CheckConstraint("length(currency_code) = 3", name="ck_business_currency_code"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False, default="NGN")
    created_by_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    memberships: Mapped[list[BusinessMembership]] = relationship(back_populates="business")
    books: Mapped[list[Book]] = relationship(back_populates="business")


class BusinessMembership(Base):
    __tablename__ = "business_memberships"
    __table_args__ = (
        UniqueConstraint("business_id", "user_id", name="uq_membership_business_user"),
        CheckConstraint(
            "membership_type IN ('OWNER', 'PARTNER', 'REPRESENTATIVE')",
            name="ck_membership_type",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    business_id: Mapped[str] = mapped_column(ForeignKey("businesses.id", ondelete="RESTRICT"))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    membership_type: Mapped[str] = mapped_column(String(20), nullable=False, default="OWNER")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    business: Mapped[Business] = relationship(back_populates="memberships")
    user: Mapped[User] = relationship()


class PermissionGrant(Base):
    """Owner-controlled business-wide or book-scoped permission grant."""

    __tablename__ = "permission_grants"
    __table_args__ = (
        UniqueConstraint(
            "business_membership_id",
            "permission_code",
            "book_id",
            name="uq_permission_membership_code_book",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    business_membership_id: Mapped[str] = mapped_column(
        ForeignKey("business_memberships.id", ondelete="RESTRICT"), index=True
    )
    permission_code: Mapped[str] = mapped_column(String(80), nullable=False)
    book_id: Mapped[str | None] = mapped_column(
        ForeignKey("books.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    granted_by_user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class MemberInvitation(Base):
    """Single-use invitation link. The bearer token is stored only as a hash."""

    __tablename__ = "member_invitations"
    __table_args__ = (
        CheckConstraint(
            "membership_type IN ('PARTNER', 'REPRESENTATIVE')",
            name="ck_invitation_membership_type",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    business_id: Mapped[str] = mapped_column(
        ForeignKey("businesses.id", ondelete="RESTRICT"), index=True
    )
    invited_by_user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    email_normalized: Mapped[str] = mapped_column(String(254), nullable=False, index=True)
    membership_type: Mapped[str] = mapped_column(String(20), nullable=False)
    permission_codes: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    accepted_by_user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=True
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class Book(Base):
    __tablename__ = "books"
    __table_args__ = (UniqueConstraint("business_id", "id", name="uq_book_business_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    business_id: Mapped[str] = mapped_column(
        ForeignKey("businesses.id", ondelete="RESTRICT"), index=True
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    is_archived: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_by_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    business: Mapped[Business] = relationship(back_populates="books")


class Category(Base):
    __tablename__ = "categories"
    __table_args__ = (
        UniqueConstraint(
            "business_id",
            "normalized_name",
            name="uq_category_business_normalized_name",
        ),
        UniqueConstraint("business_id", "id", name="uq_category_business_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    business_id: Mapped[str] = mapped_column(
        ForeignKey("businesses.id", ondelete="RESTRICT"), index=True
    )
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(80), nullable=False)
    is_archived: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_by_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class LedgerTransaction(Base):
    __tablename__ = "ledger_transactions"
    __table_args__ = (
        UniqueConstraint("business_id", "book_id", "id", name="uq_ledger_business_book_id"),
        UniqueConstraint("reversal_of_transaction_id", name="uq_ledger_reversal_of_transaction"),
        ForeignKeyConstraint(
            ["business_id", "book_id"],
            ["books.business_id", "books.id"],
            name="fk_ledger_business_book",
        ),
        ForeignKeyConstraint(
            ["business_id", "category_id"],
            ["categories.business_id", "categories.id"],
            name="fk_ledger_business_category",
        ),
        ForeignKeyConstraint(
            ["business_id", "book_id", "reversal_of_transaction_id"],
            [
                "ledger_transactions.business_id",
                "ledger_transactions.book_id",
                "ledger_transactions.id",
            ],
            name="fk_ledger_reversal_same_book",
        ),
        UniqueConstraint(
            "created_by_user_id", "client_operation_id", name="uq_ledger_user_operation"
        ),
        CheckConstraint(
            "transaction_kind IN ('SALE', 'PURCHASE', 'EXPENSE', 'OPENING_BALANCE')",
            name="ck_ledger_transaction_kind",
        ),
        CheckConstraint(
            "amount_minor > 0 OR (amount_minor = 0 AND transaction_kind = 'OPENING_BALANCE')",
            name="ck_ledger_amount_positive",
        ),
        CheckConstraint(
            "cash_amount_minor >= 0 AND cash_amount_minor <= amount_minor",
            name="ck_ledger_cash_amount_bounds",
        ),
        CheckConstraint("quantity IS NULL OR quantity > 0", name="ck_ledger_quantity_positive"),
        CheckConstraint(
            "unit_price_minor IS NULL OR unit_price_minor >= 0",
            name="ck_ledger_unit_price_nonnegative",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    business_id: Mapped[str] = mapped_column(String(36), nullable=False)
    book_id: Mapped[str] = mapped_column(String(36), nullable=False)
    reversal_of_transaction_id: Mapped[str | None] = mapped_column(String(36))
    category_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_by_user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    client_operation_id: Mapped[str] = mapped_column(String(64), nullable=False)
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    transaction_kind: Mapped[str] = mapped_column(String(20), nullable=False)
    description: Mapped[str] = mapped_column(String(200), nullable=False)
    amount_minor: Mapped[int] = mapped_column(BigInteger, nullable=False)
    cash_amount_minor: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(12, 3), nullable=True)
    unit_price_minor: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    transaction_date: Mapped[date] = mapped_column(Date, nullable=False)
    remark: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class CreditObligation(Base):
    """Unpaid portion of a credit sale or purchase."""

    __tablename__ = "credit_obligations"
    __table_args__ = (
        UniqueConstraint("originating_transaction_id", name="uq_credit_origin_transaction"),
        UniqueConstraint("business_id", "book_id", "id", name="uq_credit_business_book_id"),
        ForeignKeyConstraint(
            ["business_id", "book_id"],
            ["books.business_id", "books.id"],
            name="fk_credit_business_book",
        ),
        ForeignKeyConstraint(
            ["business_id", "book_id", "originating_transaction_id"],
            [
                "ledger_transactions.business_id",
                "ledger_transactions.book_id",
                "ledger_transactions.id",
            ],
            name="fk_credit_origin_same_book",
        ),
        CheckConstraint(
            "direction IN ('CUSTOMER_OWES_BUSINESS', 'BUSINESS_OWES_SUPPLIER')",
            name="ck_credit_obligation_direction",
        ),
        CheckConstraint("original_amount_minor > 0", name="ck_credit_obligation_positive"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    business_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    book_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    originating_transaction_id: Mapped[str] = mapped_column(String(36), nullable=False)
    direction: Mapped[str] = mapped_column(String(32), nullable=False)
    original_amount_minor: Mapped[int] = mapped_column(BigInteger, nullable=False)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class Settlement(Base):
    """Immutable payment against one credit obligation; reversals are linked events."""

    __tablename__ = "settlements"
    __table_args__ = (
        UniqueConstraint("business_id", "book_id", "id", name="uq_settlement_business_book_id"),
        UniqueConstraint("reversal_of_settlement_id", name="uq_settlement_reversal_once"),
        UniqueConstraint(
            "created_by_user_id", "client_operation_id", name="uq_settlement_user_operation"
        ),
        ForeignKeyConstraint(
            ["business_id", "book_id", "obligation_id"],
            [
                "credit_obligations.business_id",
                "credit_obligations.book_id",
                "credit_obligations.id",
            ],
            name="fk_settlement_obligation_same_book",
        ),
        ForeignKeyConstraint(
            ["business_id", "book_id", "reversal_of_settlement_id"],
            ["settlements.business_id", "settlements.book_id", "settlements.id"],
            name="fk_settlement_reversal_same_book",
        ),
        CheckConstraint("amount_minor > 0", name="ck_settlement_amount_positive"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    business_id: Mapped[str] = mapped_column(String(36), nullable=False)
    book_id: Mapped[str] = mapped_column(String(36), nullable=False)
    obligation_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    reversal_of_settlement_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_by_user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    client_operation_id: Mapped[str] = mapped_column(String(64), nullable=False)
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    amount_minor: Mapped[int] = mapped_column(BigInteger, nullable=False)
    settlement_date: Mapped[date] = mapped_column(Date, nullable=False)
    payment_method: Mapped[str | None] = mapped_column(String(40), nullable=True)
    remark: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class AuditEvent(Base):
    """Append-only record of a business or ledger action."""

    __tablename__ = "audit_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    business_id: Mapped[str] = mapped_column(
        ForeignKey("businesses.id", ondelete="RESTRICT"), index=True
    )
    book_id: Mapped[str | None] = mapped_column(
        ForeignKey("books.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    actor_user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    target_type: Mapped[str] = mapped_column(String(40), nullable=False)
    target_id: Mapped[str] = mapped_column(String(36), nullable=False)
    outcome: Mapped[str] = mapped_column(String(20), nullable=False, default="SUCCEEDED")
    details: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False, default=dict)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class ApprovalRequest(Base):
    """Version-bound request for an audited, owner-reviewed transaction correction."""

    __tablename__ = "approval_requests"
    __table_args__ = (
        CheckConstraint(
            "status IN ('PENDING', 'APPROVED', 'REJECTED', 'STALE')",
            name="ck_approval_request_status",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    business_id: Mapped[str] = mapped_column(
        ForeignKey("businesses.id", ondelete="RESTRICT"), index=True
    )
    book_id: Mapped[str | None] = mapped_column(
        ForeignKey("books.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    requester_user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    target_type: Mapped[str] = mapped_column(String(40), nullable=False)
    target_id: Mapped[str] = mapped_column(String(36), nullable=False)
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    proposed_changes: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    target_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="PENDING")
    decision_by_user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=True
    )
    decision_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decision_note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
