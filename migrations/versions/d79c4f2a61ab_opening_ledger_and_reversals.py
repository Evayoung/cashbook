"""Represent opening balances in the ledger and support linked reversals.

Revision ID: d79c4f2a61ab
Revises: 06878de925d3
"""

from datetime import date
import hashlib
import json
from typing import Sequence, Union
from uuid import uuid4

from alembic import op
import sqlalchemy as sa


revision: str = "d79c4f2a61ab"
down_revision: Union[str, None] = "06878de925d3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    op.add_column(
        "ledger_transactions",
        sa.Column("reversal_of_transaction_id", sa.String(length=36), nullable=True),
    )
    with op.batch_alter_table("ledger_transactions") as batch:
        batch.drop_constraint("ck_ledger_transaction_kind", type_="check")
        batch.drop_constraint("ck_ledger_amount_positive", type_="check")
        batch.alter_column(
            "transaction_kind",
            existing_type=sa.String(12),
            type_=sa.String(20),
            existing_nullable=False,
        )
        batch.create_check_constraint(
            "ck_ledger_transaction_kind",
            "transaction_kind IN ('SALE', 'PURCHASE', 'EXPENSE', 'OPENING_BALANCE')",
        )
        batch.create_check_constraint(
            "ck_ledger_amount_positive",
            "amount_minor > 0 OR (amount_minor = 0 AND transaction_kind = 'OPENING_BALANCE')",
        )
        batch.create_unique_constraint(
            "uq_ledger_business_book_id", ["business_id", "book_id", "id"]
        )
        batch.create_unique_constraint(
            "uq_ledger_reversal_of_transaction", ["reversal_of_transaction_id"]
        )
        batch.create_foreign_key(
            "fk_ledger_reversal_same_book",
            "ledger_transactions",
            ["business_id", "book_id", "reversal_of_transaction_id"],
            ["business_id", "book_id", "id"],
        )

    books = sa.table(
        "books",
        sa.column("id", sa.String(36)),
        sa.column("business_id", sa.String(36)),
        sa.column("opening_balance_minor", sa.BigInteger()),
        sa.column("created_by_user_id", sa.String(36)),
        sa.column("created_at", sa.DateTime(timezone=True)),
    )
    for book in bind.execute(
        sa.select(
            books.c.id,
            books.c.business_id,
            books.c.opening_balance_minor,
            books.c.created_by_user_id,
            books.c.created_at,
        ).where(books.c.opening_balance_minor.is_not(None))
    ).mappings():
        effective_date = book["created_at"].date() if book["created_at"] else date.today()
        payload = {
            "book_id": book["id"],
            "category_id": None,
            "transaction_kind": "OPENING_BALANCE",
            "description": "Opening balance",
            "amount_minor": book["opening_balance_minor"],
            "transaction_date": effective_date.isoformat(),
            "quantity": None,
            "unit_price_minor": None,
            "remark": None,
        }
        bind.execute(
            sa.text(
                "INSERT INTO ledger_transactions "
                "(id, business_id, book_id, category_id, created_by_user_id, client_operation_id, payload_hash, "
                "transaction_kind, description, amount_minor, quantity, unit_price_minor, transaction_date, remark, created_at) "
                "VALUES (:id, :business_id, :book_id, NULL, :user_id, :operation_id, :payload_hash, "
                "'OPENING_BALANCE', 'Opening balance', :amount, NULL, NULL, :transaction_date, NULL, :created_at)"
            ),
            {
                "id": str(uuid4()),
                "business_id": book["business_id"],
                "book_id": book["id"],
                "user_id": book["created_by_user_id"],
                "operation_id": f"opening:{book['id']}",
                "payload_hash": hashlib.sha256(
                    json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
                ).hexdigest(),
                "amount": book["opening_balance_minor"],
                "transaction_date": effective_date,
                "created_at": book["created_at"],
            },
        )

    with op.batch_alter_table("books") as batch:
        batch.drop_constraint("ck_book_opening_balance_nonnegative", type_="check")
        batch.drop_column("opening_balance_minor")


def downgrade() -> None:
    bind = op.get_bind()
    reversed_opening = bind.execute(
        sa.text(
            "SELECT 1 FROM ledger_transactions t JOIN ledger_transactions r "
            "ON r.reversal_of_transaction_id = t.id "
            "WHERE t.transaction_kind = 'OPENING_BALANCE' LIMIT 1"
        )
    ).first()
    if reversed_opening:
        raise RuntimeError("Cannot downgrade: an opening balance has been reversed.")

    with op.batch_alter_table("books") as batch:
        batch.add_column(sa.Column("opening_balance_minor", sa.BigInteger(), nullable=True))
        batch.create_check_constraint(
            "ck_book_opening_balance_nonnegative",
            "opening_balance_minor IS NULL OR opening_balance_minor >= 0",
        )
    bind.execute(
        sa.text(
            "UPDATE books SET opening_balance_minor = (SELECT t.amount_minor FROM ledger_transactions t "
            "WHERE t.book_id = books.id AND t.transaction_kind = 'OPENING_BALANCE' "
            "ORDER BY t.created_at DESC LIMIT 1)"
        )
    )
    bind.execute(
        sa.text("DELETE FROM ledger_transactions WHERE transaction_kind = 'OPENING_BALANCE'")
    )
    with op.batch_alter_table("ledger_transactions") as batch:
        batch.drop_constraint("fk_ledger_reversal_same_book", type_="foreignkey")
        batch.drop_constraint("uq_ledger_reversal_of_transaction", type_="unique")
        batch.drop_constraint("uq_ledger_business_book_id", type_="unique")
        batch.drop_constraint("ck_ledger_transaction_kind", type_="check")
        batch.drop_constraint("ck_ledger_amount_positive", type_="check")
        batch.drop_column("reversal_of_transaction_id")
        batch.alter_column(
            "transaction_kind",
            existing_type=sa.String(20),
            type_=sa.String(12),
            existing_nullable=False,
        )
        batch.create_check_constraint(
            "ck_ledger_transaction_kind", "transaction_kind IN ('SALE', 'PURCHASE', 'EXPENSE')"
        )
        batch.create_check_constraint("ck_ledger_amount_positive", "amount_minor > 0")
