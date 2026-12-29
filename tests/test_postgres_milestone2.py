"""PostgreSQL-only acceptance checks; opt in with CASHBOOK_TEST_DATABASE_URL."""

from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import delete, select
from sqlalchemy.engine import make_url

from app.application.services import (
    DomainError,
    create_book,
    create_business,
    create_cash_transaction,
    create_settlement,
    register_user,
    reverse_cash_transaction,
)
from app.config import Settings
from app.domain.models import (
    AuditEvent,
    AuthSession,
    Book,
    Business,
    BusinessMembership,
    Category,
    CreditObligation,
    LedgerTransaction,
    Settlement,
    User,
)
from app.infrastructure.database import Base
from app.main import create_app


@pytest.fixture
def postgres_app():
    database_url = os.environ.get("CASHBOOK_TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("Set CASHBOOK_TEST_DATABASE_URL to run PostgreSQL acceptance checks.")
    parsed_url = make_url(database_url)
    if parsed_url.drivername in {"postgres", "postgresql", "postgresql+asyncpg"}:
        database_url = parsed_url.set(drivername="postgresql+psycopg").render_as_string(
            hide_password=False
        )
    app = create_app(
        Settings(
            app_env="test",
            secret_key="postgres-milestone-two-test-secret-key",
            database_url=database_url,
            session_max_age_seconds=3600,
        )
    )
    Base.metadata.create_all(app.state.engine)
    try:
        yield app
    finally:
        app.state.engine.dispose()


def test_postgres_concurrent_reversal_is_applied_once(postgres_app) -> None:
    marker = uuid4().hex
    factory = postgres_app.state.session_factory
    original_id: str | None = None
    book_id: str | None = None
    business_id: str | None = None
    user_id: str | None = None
    try:
        with factory() as db:
            user = register_user(
                db,
                "Postgres Acceptance Owner",
                f"pg-{marker}@example.test",
                "correct-horse-battery-staple",
            )
            user_id = user.id
            business = create_business(db, user, "Postgres Acceptance Business")
            business_id = business.id
            book = create_book(db, user, business.id, "Acceptance Till", 25_000)
            book_id = book.id
            original, _ = create_cash_transaction(
                db,
                user,
                book.id,
                f"pg-cash-{marker}",
                "SALE",
                "Concurrent reversal check",
                4_000,
                date(2026, 12, 1),
            )
            original_id = original.id

        barrier = Barrier(2)

        def attempt_reversal(index: int) -> str:
            barrier.wait(timeout=10)
            with factory() as db:
                owner = db.get(User, user_id)
                assert owner is not None
                try:
                    row, _ = reverse_cash_transaction(
                        db,
                        owner,
                        original_id,
                        f"pg-reversal-{marker}-{index}",
                        date(2026, 12, 2),
                        f"Concurrent correction {index}",
                    )
                    return row.id
                except DomainError:
                    return "rejected"

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(attempt_reversal, (1, 2)))

        assert sum(result != "rejected" for result in results) == 1
        with factory() as db:
            reversals = list(
                db.scalars(
                    select(LedgerTransaction).where(
                        LedgerTransaction.reversal_of_transaction_id == original_id
                    )
                )
            )
            assert len(reversals) == 1
            assert reversals[0].remark in {
                "Concurrent correction 1",
                "Concurrent correction 2",
            }
    finally:
        if user_id:
            with factory() as db:
                if original_id:
                    db.execute(
                        delete(LedgerTransaction).where(
                            LedgerTransaction.reversal_of_transaction_id == original_id
                        )
                    )
                    db.execute(delete(LedgerTransaction).where(LedgerTransaction.id == original_id))
                if book_id:
                    db.execute(
                        delete(LedgerTransaction).where(LedgerTransaction.book_id == book_id)
                    )
                if business_id:
                    db.execute(delete(AuditEvent).where(AuditEvent.business_id == business_id))
                db.execute(delete(AuthSession).where(AuthSession.user_id == user_id))
                db.execute(delete(BusinessMembership).where(BusinessMembership.user_id == user_id))
                if business_id:
                    db.execute(delete(Category).where(Category.business_id == business_id))
                    db.execute(delete(Book).where(Book.business_id == business_id))
                    db.execute(delete(Business).where(Business.id == business_id))
                db.execute(delete(User).where(User.id == user_id))
                db.commit()


def test_postgres_concurrent_settlements_cannot_overpay_obligation(postgres_app) -> None:
    marker = uuid4().hex
    factory = postgres_app.state.session_factory
    obligation_id: str | None = None
    origin_id: str | None = None
    book_id: str | None = None
    business_id: str | None = None
    user_id: str | None = None
    try:
        with factory() as db:
            user = register_user(
                db,
                "Postgres Credit Owner",
                f"pg-credit-{marker}@example.test",
                "correct-horse-battery-staple",
            )
            user_id = user.id
            business = create_business(db, user, "Postgres Credit Business")
            business_id = business.id
            book = create_book(db, user, business.id, "Credit Till", 0)
            book_id = book.id
            origin, _ = create_cash_transaction(
                db,
                user,
                book.id,
                f"pg-credit-origin-{marker}",
                "SALE",
                "Concurrent settlement check",
                10_000,
                date(2026, 12, 1),
                paid_now_minor=0,
            )
            origin_id = origin.id
            obligation = db.scalar(
                select(CreditObligation).where(
                    CreditObligation.originating_transaction_id == origin.id
                )
            )
            assert obligation is not None
            obligation_id = obligation.id
            user_id = user.id

        barrier = Barrier(2)

        def attempt_settlement(index: int) -> str:
            barrier.wait(timeout=10)
            with factory() as db:
                owner = db.get(User, user_id)
                assert owner is not None
                try:
                    settlement, _ = create_settlement(
                        db,
                        owner,
                        obligation_id,
                        f"pg-credit-settlement-{marker}-{index}",
                        6_000,
                        date(2026, 12, 2),
                    )
                    return settlement.id
                except DomainError:
                    return "rejected"

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(attempt_settlement, (1, 2)))

        assert sum(result != "rejected" for result in results) == 1
        with factory() as db:
            rows = list(
                db.scalars(select(Settlement).where(Settlement.obligation_id == obligation_id))
            )
            assert len(rows) == 1
            assert rows[0].amount_minor == 6_000
    finally:
        if user_id:
            with factory() as db:
                if obligation_id:
                    db.execute(delete(Settlement).where(Settlement.obligation_id == obligation_id))
                    db.execute(delete(CreditObligation).where(CreditObligation.id == obligation_id))
                if origin_id:
                    db.execute(delete(LedgerTransaction).where(LedgerTransaction.id == origin_id))
                if book_id:
                    db.execute(
                        delete(LedgerTransaction).where(LedgerTransaction.book_id == book_id)
                    )
                if business_id:
                    db.execute(delete(AuditEvent).where(AuditEvent.business_id == business_id))
                db.execute(delete(AuthSession).where(AuthSession.user_id == user_id))
                db.execute(delete(BusinessMembership).where(BusinessMembership.user_id == user_id))
                if business_id:
                    db.execute(delete(Category).where(Category.business_id == business_id))
                    db.execute(delete(Book).where(Book.business_id == business_id))
                    db.execute(delete(Business).where(Business.id == business_id))
                db.execute(delete(User).where(User.id == user_id))
                db.commit()
