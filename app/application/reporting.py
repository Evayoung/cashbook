"""Bounded, permission checked cashbook report calculations."""

from datetime import date, timedelta

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.application.services import (
    DomainError,
    get_book_membership,
    outstanding_minor,
    require_permission,
)
from app.domain.models import (
    Book,
    Business,
    Category,
    CreditObligation,
    LedgerTransaction,
    Settlement,
)


def _cash_movement_totals(
    db: Session,
    book_id: str,
    date_from: date | None = None,
    date_to: date | None = None,
) -> tuple[int, int]:
    """Return signed cash received and paid, excluding opening-balance events."""
    tx_sign = case(
        (LedgerTransaction.reversal_of_transaction_id.is_not(None), -1), else_=1
    )
    tx_received = case(
        (LedgerTransaction.transaction_kind == "SALE", LedgerTransaction.cash_amount_minor),
        else_=0,
    ) * tx_sign
    tx_paid = case(
        (
            LedgerTransaction.transaction_kind.in_(("PURCHASE", "EXPENSE")),
            LedgerTransaction.cash_amount_minor,
        ),
        else_=0,
    ) * tx_sign
    tx_query = select(
        func.coalesce(func.sum(tx_received), 0),
        func.coalesce(func.sum(tx_paid), 0),
    ).where(
        LedgerTransaction.book_id == book_id,
        LedgerTransaction.transaction_kind != "OPENING_BALANCE",
    )
    if date_from is not None:
        tx_query = tx_query.where(LedgerTransaction.transaction_date >= date_from)
    if date_to is not None:
        tx_query = tx_query.where(LedgerTransaction.transaction_date <= date_to)
    tx_received_minor, tx_paid_minor = db.execute(tx_query).one()

    settlement_sign = case(
        (Settlement.reversal_of_settlement_id.is_not(None), -1), else_=1
    )
    settlement_received = case(
        (CreditObligation.direction == "CUSTOMER_OWES_BUSINESS", Settlement.amount_minor),
        else_=0,
    ) * settlement_sign
    settlement_paid = case(
        (CreditObligation.direction == "BUSINESS_OWES_SUPPLIER", Settlement.amount_minor),
        else_=0,
    ) * settlement_sign
    settlement_query = (
        select(
            func.coalesce(func.sum(settlement_received), 0),
            func.coalesce(func.sum(settlement_paid), 0),
        )
        .select_from(Settlement)
        .join(CreditObligation, CreditObligation.id == Settlement.obligation_id)
        .where(Settlement.book_id == book_id)
    )
    if date_from is not None:
        settlement_query = settlement_query.where(Settlement.settlement_date >= date_from)
    if date_to is not None:
        settlement_query = settlement_query.where(Settlement.settlement_date <= date_to)
    settlement_received_minor, settlement_paid_minor = db.execute(settlement_query).one()
    return (
        int(tx_received_minor or 0) + int(settlement_received_minor or 0),
        int(tx_paid_minor or 0) + int(settlement_paid_minor or 0),
    )


def cash_movement_summary(
    db: Session,
    user,
    book_id: str,
    date_from: date,
    date_to: date,
) -> tuple[int, int]:
    """Return authorized cash-in and cash-out totals for a bounded period."""
    if date_from > date_to:
        raise DomainError("Start date must be on or before end date.")
    membership = get_book_membership(db, user, book_id)
    require_permission(db, user, membership.business_id, "summary.view", book_id)
    return _cash_movement_totals(db, book_id, date_from, date_to)


def format_minor_amount(currency_code: str, value: int) -> str:
    """Format integer minor units without converting money to binary float."""
    whole, fraction = divmod(abs(value), 100)
    sign = "-" if value < 0 else ""
    return f"{currency_code} {sign}{whole:,}.{fraction:02d}"


def _opening_balance_at(
    db: Session,
    book_id: str,
    date_from: date | None,
    date_to: date | None,
) -> int:
    if date_from is not None:
        # The period's opening balance is the book's cash immediately before
        # its first included date, including earlier ledger and settlements.
        through = date_from - timedelta(days=1)
        movement_in, movement_out = _cash_movement_totals(db, book_id, date_to=through)
        opening_query = select(
            func.coalesce(
                func.sum(
                    case(
                        (LedgerTransaction.reversal_of_transaction_id.is_not(None), -1),
                        else_=1,
                    )
                    * LedgerTransaction.amount_minor
                ),
                0,
            )
        ).where(
            LedgerTransaction.book_id == book_id,
            LedgerTransaction.transaction_kind == "OPENING_BALANCE",
            LedgerTransaction.transaction_date <= through,
        )
        seed = db.scalar(opening_query) or 0
        return int(seed) + movement_in - movement_out

    # For an all-history report, show the original opening event separately
    # and count all later cash activity in the period totals.
    opening_query = select(
        func.coalesce(
            func.sum(
                case(
                    (LedgerTransaction.reversal_of_transaction_id.is_not(None), -1),
                    else_=1,
                )
                * LedgerTransaction.amount_minor
            ),
            0,
        )
    ).where(
        LedgerTransaction.book_id == book_id,
        LedgerTransaction.transaction_kind == "OPENING_BALANCE",
    )
    if date_to is not None:
        opening_query = opening_query.where(LedgerTransaction.transaction_date <= date_to)
    return int(db.scalar(opening_query) or 0)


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
        by_category[category_name] = by_category.get(category_name, 0) + sign * row.amount_minor

    received, paid = _cash_movement_totals(db, book_id, date_from, date_to)
    opening_balance = _opening_balance_at(db, book_id, date_from, date_to)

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
        "opening_balance_minor": opening_balance,
        "closing_cash_balance_minor": opening_balance + received - paid,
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
