"""Bounded, permission checked cashbook report calculations."""

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.application.services import (
    DomainError,
    get_book_membership,
    outstanding_minor,
    require_permission,
)
from app.domain.models import Book, Business, Category, CreditObligation, LedgerTransaction


def build_book_report(
    db: Session,
    user,
    book_id: str,
    date_from: date | None = None,
    date_to: date | None = None,
) -> dict:
    if date_from and date_to and date_from > date_to:
        raise DomainError("Start date must be on or before end date.")

    membership = get_book_membership(db, user, book_id)
    require_permission(db, user, membership.business_id, "report.export", book_id)
    book = db.get(Book, book_id)
    business = db.get(Business, membership.business_id)
    if book is None or business is None:
        raise DomainError("Book not found.")

    statement = select(LedgerTransaction).where(LedgerTransaction.book_id == book_id)
    if date_from is not None:
        statement = statement.where(LedgerTransaction.transaction_date >= date_from)
    if date_to is not None:
        statement = statement.where(LedgerTransaction.transaction_date <= date_to)
    rows = list(
        db.scalars(
            statement.order_by(LedgerTransaction.transaction_date, LedgerTransaction.created_at)
            .limit(5001)
        )
    )
    if len(rows) > 5000:
        raise DomainError("This report contains more than 5,000 entries. Narrow the date range.")

    signs = {row.id: (-1 if row.reversal_of_transaction_id else 1) for row in rows}
    totals = {"SALE": 0, "PURCHASE": 0, "EXPENSE": 0}
    received = 0
    paid = 0
    by_category: dict[str, int] = {}
    category_ids = {row.category_id for row in rows if row.category_id}
    category_names = {
        category.id: category.name
        for category in db.scalars(select(Category).where(Category.id.in_(category_ids)))
    } if category_ids else {}
    transactions = []

    for row in rows:
        category_name = category_names.get(row.category_id, "Uncategorized")
        transactions.append(
            {
                "transaction_date": row.transaction_date,
                "transaction_kind": row.transaction_kind,
                "description": row.description,
                "category_name": category_name,
                "amount_minor": signs[row.id] * row.amount_minor,
                "cash_amount_minor": (
                    signs[row.id] * row.amount_minor
                    if row.transaction_kind == "OPENING_BALANCE"
                    else signs[row.id] * row.cash_amount_minor
                ),
                "is_reversal": row.reversal_of_transaction_id is not None,
            }
        )
        if row.transaction_kind == "OPENING_BALANCE":
            continue
        sign = signs[row.id]
        totals[row.transaction_kind] += sign * row.amount_minor
        if row.transaction_kind == "SALE":
            received += sign * row.cash_amount_minor
        elif row.transaction_kind in {"PURCHASE", "EXPENSE"}:
            paid += sign * row.cash_amount_minor
        by_category[category_name] = by_category.get(category_name, 0) + sign * row.amount_minor

    obligations_statement = select(CreditObligation).where(
        CreditObligation.book_id == book_id,
        CreditObligation.originating_transaction_id.in_([row.id for row in rows])
        if rows
        else CreditObligation.id == "",
    )
    customer_credit = 0
    supplier_credit = 0
    for obligation in db.scalars(obligations_statement):
        outstanding = outstanding_minor(db, obligation)
        if obligation.direction == "CUSTOMER_OWES_BUSINESS":
            customer_credit += outstanding
        else:
            supplier_credit += outstanding

    return {
        "book_id": book.id,
        "book_name": book.name,
        "business_name": business.name,
        "currency_code": business.currency_code,
        "date_from": date_from,
        "date_to": date_to,
        "entry_count": sum(row.transaction_kind != "OPENING_BALANCE" for row in rows),
        "sales_total_minor": totals["SALE"],
        "purchases_total_minor": totals["PURCHASE"],
        "expenses_total_minor": totals["EXPENSE"],
        "cash_received_minor": received,
        "cash_paid_minor": paid,
        "customer_credit_outstanding_minor": customer_credit,
        "supplier_credit_outstanding_minor": supplier_credit,
        "categories": [
            {"category_name": name, "amount_minor": amount}
            for name, amount in sorted(by_category.items())
            if amount
        ],
        "transactions": transactions,
    }
