"""Milestone 1 identity and tenant isolation checks."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.application.services import (
    DomainError,
    format_naira_amount,
    parse_naira_amount,
)
from app.config import Settings
from app.domain import models  # noqa: F401
from app.domain.models import (
    ApprovalRequest,
    AuditEvent,
    BusinessMembership,
    LedgerTransaction,
    PermissionGrant,
)
from app.infrastructure.database import Base
from app.main import create_app


@pytest.fixture
def client(tmp_path) -> Iterator[TestClient]:
    settings = Settings(
        app_env="test",
        secret_key="test-only-secret-key-with-more-than-32-bytes",
        database_url=f"sqlite:///{tmp_path / 'cashbook_test.db'}",
        session_max_age_seconds=3600,
    )
    app = create_app(settings)
    Base.metadata.create_all(app.state.engine)
    with TestClient(app) as test_client:
        yield test_client
    app.state.engine.dispose()


def register(client: TestClient, email: str, name: str) -> None:
    token = client.get("/api/v1/auth/csrf").json()["csrf_token"]
    response = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": name,
            "identifier": email,
            "password": "correct-horse-battery-staple",
        },
        headers={"x-csrf-token": token},
    )
    assert response.status_code == 201


def login(client: TestClient, email: str) -> None:
    token = client.get("/api/v1/auth/csrf").json()["csrf_token"]
    response = client.post(
        "/api/v1/auth/login",
        json={"identifier": email, "password": "correct-horse-battery-staple"},
        headers={"x-csrf-token": token},
    )
    assert response.status_code == 200


def test_register_create_business_and_book(client: TestClient) -> None:
    register(client, "owner@example.com", "Cashbook Owner")
    token = client.get("/api/v1/auth/csrf").json()["csrf_token"]
    business = client.post(
        "/api/v1/businesses",
        json={"name": "Jhonreal Trading"},
        headers={"x-csrf-token": token},
    )
    assert business.status_code == 201
    book = client.post(
        f"/api/v1/businesses/{business.json()['id']}/books",
        json={"name": "Main Till", "opening_balance_minor": 500_000},
        headers={"x-csrf-token": token},
    )
    assert book.status_code == 201
    assert book.json()["opening_balance_minor"] == 500_000


def test_mutating_api_requires_csrf_token(client: TestClient) -> None:
    missing = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Cashbook Owner",
            "identifier": "csrf@example.com",
            "password": "correct-horse-battery-staple",
        },
    )
    assert missing.status_code == 403
    token = client.get("/api/v1/auth/csrf").json()["csrf_token"]
    accepted = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Cashbook Owner",
            "identifier": "csrf@example.com",
            "password": "correct-horse-battery-staple",
        },
        headers={"x-csrf-token": token},
    )
    assert accepted.status_code == 201


def test_business_and_book_reads_are_scoped_to_active_membership(
    client: TestClient,
) -> None:
    register(client, "owner@example.com", "First Owner")
    token = client.get("/api/v1/auth/csrf").json()["csrf_token"]
    business = client.post(
        "/api/v1/businesses",
        json={"name": "Private Business"},
        headers={"x-csrf-token": token},
    ).json()
    book = client.post(
        f"/api/v1/businesses/{business['id']}/books",
        json={"name": "Private Book"},
        headers={"x-csrf-token": token},
    ).json()

    logout_token = client.get("/api/v1/auth/csrf").json()["csrf_token"]
    client.post("/api/v1/auth/logout", headers={"x-csrf-token": logout_token})
    register(client, "other@example.com", "Other Owner")
    token = client.get("/api/v1/auth/csrf").json()["csrf_token"]
    assert client.get("/api/v1/businesses").json() == []
    denied = client.get(f"/api/v1/businesses/{business['id']}/books")
    assert denied.status_code == 404
    denied_create = client.post(
        f"/api/v1/businesses/{business['id']}/books",
        json={"name": "Intrusion"},
        headers={"x-csrf-token": token},
    )
    assert denied_create.status_code == 404
    assert client.get(f"/api/v1/books/{book['id']}").status_code == 404
    assert book["business_id"] == business["id"]


def test_representative_book_responses_do_not_expose_opening_balance_or_summary(
    client: TestClient,
) -> None:
    register(client, "owner@example.com", "First Owner")
    token = client.get("/api/v1/auth/csrf").json()["csrf_token"]
    business = client.post(
        "/api/v1/businesses",
        json={"name": "Private Business"},
        headers={"x-csrf-token": token},
    ).json()
    book = client.post(
        f"/api/v1/businesses/{business['id']}/books",
        json={"name": "Private Book", "opening_balance_minor": 500_000},
        headers={"x-csrf-token": token},
    ).json()
    logout_token = client.get("/api/v1/auth/csrf").json()["csrf_token"]
    client.post("/api/v1/auth/logout", headers={"x-csrf-token": logout_token})
    register(client, "rep@example.com", "Record Representative")
    rep_id = client.get("/api/v1/me").json()["id"]
    with client.app.state.session_factory() as db:
        owner_id = db.scalar(
            select(BusinessMembership.user_id).where(
                BusinessMembership.business_id == business["id"],
                BusinessMembership.membership_type == "OWNER",
            )
        )
        membership = BusinessMembership(
            business_id=business["id"],
            user_id=rep_id,
            membership_type="REPRESENTATIVE",
            is_active=True,
        )
        db.add(membership)
        db.flush()
        db.add_all(
            PermissionGrant(
                business_membership_id=membership.id,
                permission_code=permission,
                granted_by_user_id=owner_id,
            )
            for permission in (
                "category.view",
                "transaction.create",
                "transaction.view",
                "transaction.request_change",
            )
        )
        db.commit()

    listed = client.get(f"/api/v1/businesses/{business['id']}/books")
    detail = client.get(f"/api/v1/books/{book['id']}")
    summary = client.get(f"/api/v1/books/{book['id']}/summary/cash")
    assert listed.status_code == 200
    assert "opening_balance_minor" not in listed.json()[0]
    assert "opening_balance_minor" not in detail.json()
    assert summary.status_code == 403
    csrf = client.get("/api/v1/auth/csrf").json()["csrf_token"]
    recorded = client.post(
        f"/api/v1/books/{book['id']}/transactions",
        json={
            "client_operation_id": "rep-record-operation-0001",
            "transaction_kind": "SALE",
            "description": "Representative counter sale",
            "amount_minor": 1250,
            "transaction_date": "2026-12-28",
        },
        headers={"x-csrf-token": csrf},
    )
    assert recorded.status_code == 201
    assert (
        client.get(f"/api/v1/books/{book['id']}/transactions").json()[0]["id"]
        == recorded.json()["id"]
    )
    import re

    initial_workspace = client.get("/workspace")
    ui_csrf = re.search(r'name="csrf_token" value="([^"]+)"', initial_workspace.text).group(1)
    selection = client.post(
        f"/books/{book['id']}/select",
        data={"csrf_token": ui_csrf},
        follow_redirects=False,
    )
    assert selection.status_code == 303
    representative_workspace = client.get("/workspace")
    assert representative_workspace.status_code == 200
    assert "Record cash activity" in representative_workspace.text
    assert "Representative counter sale" in representative_workspace.text
    assert "Cash balance" not in representative_workspace.text


def test_session_is_revoked_on_logout(client: TestClient) -> None:
    register(client, "owner@example.com", "Cashbook Owner")
    assert client.get("/api/v1/me").status_code == 200
    token = client.get("/api/v1/auth/csrf").json()["csrf_token"]
    assert client.post("/api/v1/auth/logout", headers={"x-csrf-token": token}).status_code == 204
    assert client.get("/api/v1/me").status_code == 401


def test_phone_registration_requires_e164_format(client: TestClient) -> None:
    token = client.get("/api/v1/auth/csrf").json()["csrf_token"]
    response = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Cashbook Owner",
            "identifier": "08012345678",
            "password": "correct-horse-battery-staple",
        },
        headers={"x-csrf-token": token},
    )
    assert response.status_code == 422


def test_naira_conversion_is_exact_and_rejects_excess_precision() -> None:
    assert parse_naira_amount("500,000.01") == 50_000_001
    assert parse_naira_amount("0") == 0
    assert format_naira_amount(50_000_001) == "\N{NAIRA SIGN}500,000.01"
    with pytest.raises(DomainError):
        parse_naira_amount("1.001")


def test_cash_ledger_calculates_balance_and_retries_idempotently(
    client: TestClient,
) -> None:
    register(client, "ledger@example.com", "Ledger Owner")
    token = client.get("/api/v1/auth/csrf").json()["csrf_token"]
    business = client.post(
        "/api/v1/businesses",
        json={"name": "Ledger Business"},
        headers={"x-csrf-token": token},
    ).json()
    book = client.post(
        f"/api/v1/businesses/{business['id']}/books",
        json={"name": "Till", "opening_balance_minor": 200_000},
        headers={"x-csrf-token": token},
    ).json()
    category = client.post(
        f"/api/v1/businesses/{business['id']}/categories",
        json={"name": "Daily sales"},
        headers={"x-csrf-token": token},
    ).json()
    common = {
        "client_operation_id": "cash-op-000000000001",
        "transaction_kind": "SALE",
        "description": "Counter sale",
        "amount_minor": 10_000,
        "transaction_date": "2026-12-28",
        "category_id": category["id"],
    }
    first = client.post(
        f"/api/v1/books/{book['id']}/transactions",
        json=common,
        headers={"x-csrf-token": token},
    )
    replay = client.post(
        f"/api/v1/books/{book['id']}/transactions",
        json=common,
        headers={"x-csrf-token": token},
    )
    conflict = client.post(
        f"/api/v1/books/{book['id']}/transactions",
        json={**common, "amount_minor": 10_001},
        headers={"x-csrf-token": token},
    )
    purchase = client.post(
        f"/api/v1/books/{book['id']}/transactions",
        json={
            **common,
            "client_operation_id": "cash-op-000000000002",
            "transaction_kind": "PURCHASE",
            "description": "Supplies",
            "amount_minor": 3_000,
            "category_id": None,
        },
        headers={"x-csrf-token": token},
    )
    expense = client.post(
        f"/api/v1/books/{book['id']}/transactions",
        json={
            **common,
            "client_operation_id": "cash-op-000000000003",
            "transaction_kind": "EXPENSE",
            "description": "Transport",
            "amount_minor": 1_000,
            "category_id": None,
        },
        headers={"x-csrf-token": token},
    )
    balance = client.get(f"/api/v1/books/{book['id']}/summary/cash")

    assert first.status_code == 201
    assert replay.status_code == 200
    assert replay.json()["id"] == first.json()["id"]
    assert conflict.status_code == 409
    assert purchase.status_code == 201
    assert expense.status_code == 201
    assert balance.json()["cash_balance_minor"] == 206_000


def test_credit_sale_partial_settlement_reversal_and_overpayment_are_exactly_once(
    client: TestClient,
) -> None:
    register(client, "credit@example.com", "Credit Owner")
    token = client.get("/api/v1/auth/csrf").json()["csrf_token"]
    headers = {"x-csrf-token": token}
    business = client.post(
        "/api/v1/businesses", json={"name": "Credit Business"}, headers=headers
    ).json()
    book = client.post(
        f"/api/v1/businesses/{business['id']}/books",
        json={"name": "Credit Till", "opening_balance_minor": 0},
        headers=headers,
    ).json()
    transaction = client.post(
        f"/api/v1/books/{book['id']}/transactions",
        json={
            "client_operation_id": "credit-sale-operation-0001",
            "transaction_kind": "SALE",
            "description": "Part paid sale",
            "amount_minor": 50_000,
            "paid_now_minor": 10_000,
            "due_date": "2027-01-15",
            "transaction_date": "2026-12-28",
        },
        headers=headers,
    )
    assert transaction.status_code == 201
    assert transaction.json()["cash_amount_minor"] == 10_000
    obligations = client.get(f"/api/v1/books/{book['id']}/obligations")
    assert obligations.status_code == 200
    obligation = obligations.json()[0]
    assert obligation["original_amount_minor"] == 40_000
    assert obligation["outstanding_amount_minor"] == 40_000

    payload = {
        "client_operation_id": "credit-settlement-operation-01",
        "amount_minor": 15_000,
        "settlement_date": "2026-12-29",
        "payment_method": "Cash",
        "remark": "First payment",
    }
    path = f"/api/v1/obligations/{obligation['id']}/settlements"
    settled = client.post(path, json=payload, headers=headers)
    replay = client.post(path, json=payload, headers=headers)
    too_much = client.post(
        path,
        json={
            **payload,
            "client_operation_id": "credit-settlement-operation-02",
            "amount_minor": 25_001,
        },
        headers=headers,
    )
    assert settled.status_code == 201
    assert replay.status_code == 200
    assert replay.json()["id"] == settled.json()["id"]
    assert too_much.status_code == 422
    assert (
        client.get(f"/api/v1/books/{book['id']}/obligations").json()[0]["outstanding_amount_minor"]
        == 25_000
    )
    assert (
        client.get(f"/api/v1/books/{book['id']}/summary/cash").json()["cash_balance_minor"]
        == 25_000
    )

    origin_reversal = client.post(
        f"/api/v1/transactions/{transaction.json()['id']}/reverse",
        json={
            "client_operation_id": "credit-origin-reversal-01",
            "transaction_date": "2026-12-29",
            "reason": "Must reverse settlements first",
        },
        headers=headers,
    )
    assert origin_reversal.status_code == 422
    final_payment = client.post(
        path,
        json={
            "client_operation_id": "credit-settlement-final-01",
            "amount_minor": 25_000,
            "settlement_date": "2026-12-29",
        },
        headers=headers,
    )
    assert final_payment.status_code == 201
    completed_obligation = client.get(f"/api/v1/books/{book['id']}/obligations").json()[0]
    assert completed_obligation["outstanding_amount_minor"] == 0
    assert completed_obligation["status"] == "SETTLED"
    assert (
        client.get(f"/api/v1/books/{book['id']}/summary/cash").json()["cash_balance_minor"]
        == 50_000
    )

    reverse = client.post(
        f"/api/v1/settlements/{settled.json()['id']}/reverse",
        json={
            "client_operation_id": "credit-settlement-reversal-01",
            "settlement_date": "2026-12-29",
            "reason": "Payment recorded in error",
        },
        headers=headers,
    )
    assert reverse.status_code == 201
    assert (
        client.get(f"/api/v1/books/{book['id']}/obligations").json()[0]["outstanding_amount_minor"]
        == 15_000
    )
    assert (
        client.get(f"/api/v1/books/{book['id']}/summary/cash").json()["cash_balance_minor"]
        == 35_000
    )

    csrf = client.get("/api/v1/auth/csrf").json()["csrf_token"]
    client.post("/api/v1/auth/logout", headers={"x-csrf-token": csrf})
    register(client, "credit-rep@example.com", "Credit Representative")
    representative_id = client.get("/api/v1/me").json()["id"]
    with client.app.state.session_factory() as db:
        db.add(
            BusinessMembership(
                business_id=business["id"],
                user_id=representative_id,
                membership_type="REPRESENTATIVE",
                is_active=True,
            )
        )
        db.commit()
    assert client.get(f"/api/v1/books/{book['id']}/obligations").status_code == 403
    assert client.get(f"/api/v1/obligations/{obligation['id']}/settlements").status_code == 403


def test_credit_purchase_payable_and_expense_partial_payment_rules(client: TestClient) -> None:
    register(client, "payable@example.com", "Payable Owner")
    token = client.get("/api/v1/auth/csrf").json()["csrf_token"]
    headers = {"x-csrf-token": token}
    business = client.post(
        "/api/v1/businesses", json={"name": "Payable Business"}, headers=headers
    ).json()
    book = client.post(
        f"/api/v1/businesses/{business['id']}/books",
        json={"name": "Payable Till", "opening_balance_minor": 100_000},
        headers=headers,
    ).json()
    purchase = client.post(
        f"/api/v1/books/{book['id']}/transactions",
        json={
            "client_operation_id": "credit-purchase-operation-01",
            "transaction_kind": "PURCHASE",
            "description": "Stock purchase",
            "amount_minor": 100_000,
            "paid_now_minor": 60_000,
            "transaction_date": "2026-12-29",
        },
        headers=headers,
    )
    assert purchase.status_code == 201
    obligation = client.get(f"/api/v1/books/{book['id']}/obligations").json()[0]
    assert obligation["direction"] == "BUSINESS_OWES_SUPPLIER"
    assert obligation["outstanding_amount_minor"] == 40_000
    settled = client.post(
        f"/api/v1/obligations/{obligation['id']}/settlements",
        json={
            "client_operation_id": "credit-payable-settlement-01",
            "amount_minor": 20_000,
            "settlement_date": "2026-12-29",
        },
        headers=headers,
    )
    assert settled.status_code == 201
    assert (
        client.get(f"/api/v1/books/{book['id']}/obligations").json()[0]["outstanding_amount_minor"]
        == 20_000
    )
    assert (
        client.get(f"/api/v1/books/{book['id']}/summary/cash").json()["cash_balance_minor"]
        == 20_000
    )
    fully_paid = client.post(
        f"/api/v1/books/{book['id']}/transactions",
        json={
            "client_operation_id": "fully-paid-purchase-0001",
            "transaction_kind": "PURCHASE",
            "description": "Paid in full purchase",
            "amount_minor": 5_000,
            "paid_now_minor": 5_000,
            "transaction_date": "2026-12-29",
        },
        headers=headers,
    )
    assert fully_paid.status_code == 201
    assert len(client.get(f"/api/v1/books/{book['id']}/obligations").json()) == 1
    assert (
        client.get(f"/api/v1/books/{book['id']}/summary/cash").json()["cash_balance_minor"]
        == 15_000
    )
    expense = client.post(
        f"/api/v1/books/{book['id']}/transactions",
        json={
            "client_operation_id": "partial-expense-operation-01",
            "transaction_kind": "EXPENSE",
            "description": "Expense must be paid now",
            "amount_minor": 2_000,
            "paid_now_minor": 1_000,
            "transaction_date": "2026-12-29",
        },
        headers=headers,
    )
    assert expense.status_code == 422


def test_cash_ledger_date_bounds_and_reversal_reconcile(client: TestClient) -> None:
    register(client, "reconcile@example.com", "Reconcile Owner")
    token = client.get("/api/v1/auth/csrf").json()["csrf_token"]
    business = client.post(
        "/api/v1/businesses",
        json={"name": "Reconciliation Business"},
        headers={"x-csrf-token": token},
    ).json()
    book = client.post(
        f"/api/v1/businesses/{business['id']}/books",
        json={
            "name": "Reconciliation Till",
            "opening_balance_minor": 50_000,
            "opening_balance_date": "2026-12-01",
        },
        headers={"x-csrf-token": token},
    ).json()

    def add_sale(operation_id: str, amount: int, when: str) -> dict:
        return client.post(
            f"/api/v1/books/{book['id']}/transactions",
            json={
                "client_operation_id": operation_id,
                "transaction_kind": "SALE",
                "description": "Date-bound sale",
                "amount_minor": amount,
                "transaction_date": when,
            },
            headers={"x-csrf-token": token},
        ).json()

    first = add_sale("date-filter-sale-0001", 10_000, "2026-12-10")
    add_sale("date-filter-sale-0002", 20_000, "2026-12-11")
    add_sale("date-filter-sale-0003", 30_000, "2026-12-12")

    inclusive = client.get(
        f"/api/v1/books/{book['id']}/transactions",
        params={"date_from": "2026-12-10", "date_to": "2026-12-11"},
    )
    assert inclusive.status_code == 200
    assert {row["transaction_date"] for row in inclusive.json()} == {
        "2026-12-10",
        "2026-12-11",
    }
    import re

    workspace = client.get("/workspace")
    csrf = re.search(r'name="csrf_token" value="([^"]+)"', workspace.text).group(1)
    selected = client.post(
        f"/books/{book['id']}/select",
        data={"csrf_token": csrf},
        follow_redirects=False,
    )
    assert selected.status_code == 303
    filtered_workspace = client.get(
        "/workspace",
        params={"date_from": "2026-12-10", "date_to": "2026-12-11"},
    )
    assert "Date-bound sale" in filtered_workspace.text
    assert "No activity in this date range" not in filtered_workspace.text
    assert 'value="2026-12-10"' in filtered_workspace.text
    assert 'value="2026-12-11"' in filtered_workspace.text
    reversed_range = client.get(
        f"/api/v1/books/{book['id']}/transactions",
        params={"date_from": "2026-12-12", "date_to": "2026-12-10"},
    )
    assert reversed_range.status_code == 422
    assert (
        client.get(f"/api/v1/books/{book['id']}/summary/cash").json()["cash_balance_minor"]
        == 110_000
    )

    reversal = client.post(
        f"/api/v1/transactions/{first['id']}/reverse",
        json={
            "client_operation_id": "date-filter-reversal-0001",
            "transaction_date": "2026-12-13",
            "reason": "Duplicate entry correction",
        },
        headers={"x-csrf-token": token},
    )
    assert reversal.status_code == 201
    assert reversal.json()["reversal_of_transaction_id"] == first["id"]
    assert (
        client.get(f"/api/v1/books/{book['id']}/summary/cash").json()["cash_balance_minor"]
        == 100_000
    )
    second_reversal = client.post(
        f"/api/v1/transactions/{first['id']}/reverse",
        json={
            "client_operation_id": "date-filter-reversal-0002",
            "transaction_date": "2026-12-14",
            "reason": "Attempt second correction",
        },
        headers={"x-csrf-token": token},
    )
    assert second_reversal.status_code == 422
    with client.app.state.session_factory() as db:
        events = list(db.scalars(select(AuditEvent).where(AuditEvent.book_id == book["id"])))
    assert sum(event.action == "OPENING_BALANCE_RECORDED" for event in events) == 1
    assert sum(event.action == "CASH_TRANSACTION_RECORDED" for event in events) == 3
    reversal_events = [event for event in events if event.action == "CASH_TRANSACTION_REVERSED"]
    assert len(reversal_events) == 1
    assert reversal_events[0].actor_user_id
    assert reversal_events[0].target_id == reversal.json()["id"]


def test_book_and_category_cannot_be_crossed_between_businesses(client: TestClient) -> None:
    register(client, "scope-owner@example.com", "Scope Owner")
    token = client.get("/api/v1/auth/csrf").json()["csrf_token"]
    businesses = []
    books = []
    categories = []
    for name in ("First Business", "Second Business"):
        business = client.post(
            "/api/v1/businesses",
            json={"name": name},
            headers={"x-csrf-token": token},
        ).json()
        book = client.post(
            f"/api/v1/businesses/{business['id']}/books",
            json={"name": "Till"},
            headers={"x-csrf-token": token},
        ).json()
        category = client.post(
            f"/api/v1/businesses/{business['id']}/categories",
            json={"name": "Sales"},
            headers={"x-csrf-token": token},
        ).json()
        businesses.append(business)
        books.append(book)
        categories.append(category)

    csrf = client.get("/api/v1/auth/csrf").json()["csrf_token"]
    crossed = client.post(
        f"/api/v1/books/{books[0]['id']}/transactions",
        json={
            "client_operation_id": "cross-scope-operation-0001",
            "transaction_kind": "SALE",
            "description": "Cross-business category attempt",
            "amount_minor": 100,
            "transaction_date": "2026-12-28",
            "category_id": categories[1]["id"],
        },
        headers={"x-csrf-token": csrf},
    )
    assert crossed.status_code == 404
    assert client.get(f"/api/v1/books/{books[1]['id']}/transactions").json() == []


def test_quantity_and_amount_boundaries_are_validated(client: TestClient) -> None:
    register(client, "amounts@example.com", "Amount Owner")
    token = client.get("/api/v1/auth/csrf").json()["csrf_token"]
    business = client.post(
        "/api/v1/businesses",
        json={"name": "Amount Business"},
        headers={"x-csrf-token": token},
    ).json()
    book = client.post(
        f"/api/v1/businesses/{business['id']}/books",
        json={"name": "Till", "opening_balance_minor": 0},
        headers={"x-csrf-token": token},
    ).json()
    base = {
        "transaction_kind": "SALE",
        "description": "Boundary test",
        "transaction_date": "2026-12-28",
    }
    zero = client.post(
        f"/api/v1/books/{book['id']}/transactions",
        json={**base, "client_operation_id": "amount-boundary-zero-0001", "amount_minor": 0},
        headers={"x-csrf-token": token},
    )
    bad_quantity = client.post(
        f"/api/v1/books/{book['id']}/transactions",
        json={
            **base,
            "client_operation_id": "amount-boundary-qty-00001",
            "amount_minor": 100,
            "quantity": "0",
        },
        headers={"x-csrf-token": token},
    )
    good_quantity = client.post(
        f"/api/v1/books/{book['id']}/transactions",
        json={
            **base,
            "client_operation_id": "amount-boundary-qty-00002",
            "amount_minor": 100,
            "quantity": "1.125",
                "unit_price_minor": 89,
        },
        headers={"x-csrf-token": token},
    )
    assert zero.status_code == 422
    assert bad_quantity.status_code == 422
    assert good_quantity.status_code == 201


def test_public_ui_pages_and_local_css_render(client: TestClient) -> None:
    login = client.get("/login")
    register_page = client.get("/register")
    stylesheet = client.get("/assets/css/custom.css")
    manifest = client.get("/assets/manifest.webmanifest")
    service_worker = client.get("/sw.js")
    icon_192 = client.get("/assets/icons/cashbook-192.png")
    icon_512 = client.get("/assets/icons/cashbook-512.png")
    assert login.status_code == 200
    assert "Email or phone" in login.text
    assert 'id="cashbook-toast"' in login.text
    assert register_page.status_code == 200
    assert "Create your account" in register_page.text
    assert 'type="submit"' in register_page.text
    assert stylesheet.status_code == 200
    assert manifest.status_code == 200
    assert manifest.json()["display"] == "standalone"
    icons = manifest.json()["icons"]
    assert {icon["sizes"] for icon in icons} >= {"192x192", "512x512"}
    assert icon_192.status_code == icon_512.status_code == 200
    assert icon_192.headers["content-type"] == icon_512.headers["content-type"] == "image/png"
    assert service_worker.status_code == 200
    assert service_worker.headers["service-worker-allowed"] == "/"
    assert "/assets/" in service_worker.text
    assert "cashbook-192.png" in service_worker.text


def test_approval_request_foundation_persists_a_pending_proposal(client: TestClient) -> None:
    register(client, "approval-foundation@example.com", "Approval Foundation Owner")
    user_id = client.get("/api/v1/me").json()["id"]
    token = client.get("/api/v1/auth/csrf").json()["csrf_token"]
    business = client.post(
        "/api/v1/businesses",
        json={"name": "Approval Foundation Business"},
        headers={"x-csrf-token": token},
    ).json()
    book = client.post(
        f"/api/v1/businesses/{business['id']}/books",
        json={"name": "Approval Foundation Till"},
        headers={"x-csrf-token": token},
    ).json()
    with client.app.state.session_factory() as db:
        request = ApprovalRequest(
            business_id=business["id"],
            book_id=book["id"],
            requester_user_id=user_id,
            target_type="LEDGER_TRANSACTION",
            target_id="future-transaction-target",
            action="TRANSACTION_CORRECTION",
            reason="The original amount was entered incorrectly.",
            proposed_changes={"amount_minor": 12500},
        )
        db.add(request)
        db.commit()
        request_id = request.id

    with client.app.state.session_factory() as db:
        stored = db.get(ApprovalRequest, request_id)
    assert stored is not None
    assert stored.status == "PENDING"
    assert stored.proposed_changes == {"amount_minor": 12500}


def test_ui_register_business_book_and_select_flow(client: TestClient) -> None:
    import re

    registration_form = client.get("/register").text
    registration_csrf = re.search(r'name="csrf_token" value="([^"]+)"', registration_form).group(1)
    registered = client.post(
        "/register",
        data={
            "full_name": "Web Owner",
            "identifier": "web-owner@example.com",
            "password": "correct-horse-battery-staple",
            "csrf_token": registration_csrf,
        },
        follow_redirects=False,
    )
    assert registered.status_code == 303
    assert client.get("/api/v1/me").status_code == 200
    html_csrf = client.get("/workspace").text
    csrf = re.search(r'name="csrf_token" value="([^"]+)"', html_csrf).group(1)
    business_response = client.post(
        "/businesses",
        data={"name": "Web Business", "csrf_token": csrf},
        follow_redirects=False,
    )
    assert business_response.status_code == 303
    business = client.get("/api/v1/businesses").json()[0]
    book_response = client.post(
        f"/api/v1/businesses/{business['id']}/books",
        json={"name": "Web Book", "opening_balance_minor": 0},
        headers={"x-csrf-token": client.get("/api/v1/auth/csrf").json()["csrf_token"]},
    )
    book = book_response.json()
    html_csrf = client.get("/workspace").text
    csrf = re.search(r'name="csrf_token" value="([^"]+)"', html_csrf).group(1)
    selected = client.post(
        f"/books/{book['id']}/select",
        data={"business_id": business["id"], "csrf_token": csrf},
        follow_redirects=False,
    )
    assert selected.status_code == 303
    workspace = client.get("/workspace")
    assert "Selected" in workspace.text
    assert 'id="record-activity-modal"' in workspace.text
    assert 'id="add-business-modal"' in workspace.text
    assert f'id="add-book-{business["id"]}"' in workspace.text
    assert f'id="add-category-{business["id"]}"' in workspace.text
    csrf = re.search(r'name="csrf_token" value="([^"]+)"', workspace.text).group(1)

    recorded = client.post(
        f"/books/{book['id']}/transactions",
        data={
            "csrf_token": csrf,
            "client_operation_id": "web-record-operation-0001",
            "transaction_kind": "SALE",
            "description": "Web modal counter sale",
            "amount": "125.50",
            "paid_now": "",
            "due_date": "",
            "transaction_date": "2026-12-29",
            "category_id": "",
            "remark": "Saved through the web form",
        },
        follow_redirects=False,
    )
    assert recorded.status_code == 303
    web_transactions = client.get(f"/api/v1/books/{book['id']}/transactions").json()
    web_sale = next(row for row in web_transactions if row["description"] == "Web modal counter sale")
    assert web_sale["amount_minor"] == 12_550

    invalid = client.post(
        f"/books/{book['id']}/transactions",
        data={
            "csrf_token": csrf,
            "client_operation_id": "web-record-operation-0002",
            "transaction_kind": "SALE",
            "description": "Invalid precision sale",
            "amount": "1.001",
            "transaction_date": "2026-12-29",
        },
        follow_redirects=False,
    )
    assert invalid.status_code == 303
    assert invalid.headers["location"] == "/workspace?modal=record-activity-modal#record"
    error_workspace = client.get(invalid.headers["location"])
    assert error_workspace.status_code == 200
    assert "no more than two decimal places" in error_workspace.text
    assert 'data-bs-target="#record-activity-modal"' in error_workspace.text
    assert "DOMContentLoaded" in error_workspace.text


def test_member_invitation_permission_scope_acceptance_and_revocation(client: TestClient) -> None:
    register(client, "m4-owner@example.com", "Milestone Four Owner")
    owner_csrf = client.get("/api/v1/auth/csrf").json()["csrf_token"]
    business = client.post(
        "/api/v1/businesses",
        json={"name": "M4 Access Business"},
        headers={"x-csrf-token": owner_csrf},
    ).json()
    first_book = client.post(
        f"/api/v1/businesses/{business['id']}/books",
        json={"name": "Allowed Till", "opening_balance_minor": 50_000},
        headers={"x-csrf-token": owner_csrf},
    ).json()
    second_book = client.post(
        f"/api/v1/businesses/{business['id']}/books",
        json={"name": "Restricted Till"},
        headers={"x-csrf-token": owner_csrf},
    ).json()

    token = client.get("/api/v1/auth/csrf").json()["csrf_token"]
    client.post("/api/v1/auth/logout", headers={"x-csrf-token": token})
    register(client, "m4-partner@example.com", "Milestone Four Partner")
    client.post(
        "/api/v1/auth/logout",
        headers={"x-csrf-token": client.get("/api/v1/auth/csrf").json()["csrf_token"]},
    )
    register(client, "m4-rep@example.com", "Milestone Four Representative")
    client.post(
        "/api/v1/auth/logout",
        headers={"x-csrf-token": client.get("/api/v1/auth/csrf").json()["csrf_token"]},
    )
    register(client, "m4-ui@example.com", "Milestone Four UI Invitee")
    client.post(
        "/api/v1/auth/logout",
        headers={"x-csrf-token": client.get("/api/v1/auth/csrf").json()["csrf_token"]},
    )
    login(client, "m4-owner@example.com")
    owner_csrf = client.get("/api/v1/auth/csrf").json()["csrf_token"]
    rep_invitation = client.post(
        f"/api/v1/businesses/{business['id']}/members/invitations",
        json={"email": "m4-rep@example.com", "membership_type": "REPRESENTATIVE"},
        headers={"x-csrf-token": owner_csrf},
    )
    partner_invitation = client.post(
        f"/api/v1/businesses/{business['id']}/members/invitations",
        json={"email": "m4-partner@example.com", "membership_type": "PARTNER"},
        headers={"x-csrf-token": owner_csrf},
    )
    assert rep_invitation.status_code == 201
    assert partner_invitation.status_code == 201
    access = client.get(f"/businesses/{business['id']}/access")
    assert access.status_code == 200
    assert "Invite a teammate" in access.text and "Active members" in access.text
    ui_invitation = client.post(
        f"/businesses/{business['id']}/access/invite",
        data={
            "csrf_token": client.get("/api/v1/auth/csrf").json()["csrf_token"],
            "email": "m4-ui@example.com",
            "membership_type": "REPRESENTATIVE",
            "permission_codes": ["transaction.create", "transaction.view"],
        },
        follow_redirects=False,
    )
    assert ui_invitation.status_code == 303
    token_page = client.get(f"/businesses/{business['id']}/access")
    assert "/invitations/accept#" in token_page.text
    invitation_token = token_page.text.split("/invitations/accept#", 1)[1].split("</code>", 1)[0]
    assert rep_invitation.json()["permission_codes"] == [
        "category.view",
        "transaction.create",
        "transaction.request_change",
        "transaction.view",
    ]
    assert "invitation_token" in rep_invitation.json()

    client.post(
        "/api/v1/auth/logout",
        headers={"x-csrf-token": client.get("/api/v1/auth/csrf").json()["csrf_token"]},
    )
    login(client, "m4-rep@example.com")
    rep_accept = client.post(
        "/api/v1/invitations/accept",
        json={"invitation_token": rep_invitation.json()["invitation_token"]},
        headers={"x-csrf-token": client.get("/api/v1/auth/csrf").json()["csrf_token"]},
    )
    assert rep_accept.status_code == 200
    assert rep_accept.json()["membership_type"] == "REPRESENTATIVE"
    assert (
        client.post(
            "/api/v1/invitations/accept",
            json={"invitation_token": rep_invitation.json()["invitation_token"]},
            headers={"x-csrf-token": client.get("/api/v1/auth/csrf").json()["csrf_token"]},
        ).status_code
        == 422
    )
    assert client.get(f"/api/v1/books/{first_book['id']}/summary/cash").status_code == 403
    assert client.get(f"/api/v1/books/{first_book['id']}/transactions").status_code == 200
    assert client.get(f"/api/v1/businesses/{business['id']}/members").status_code == 403

    client.post(
        "/api/v1/auth/logout",
        headers={"x-csrf-token": client.get("/api/v1/auth/csrf").json()["csrf_token"]},
    )
    login(client, "m4-partner@example.com")
    partner_accept = client.post(
        "/api/v1/invitations/accept",
        json={"invitation_token": partner_invitation.json()["invitation_token"]},
        headers={"x-csrf-token": client.get("/api/v1/auth/csrf").json()["csrf_token"]},
    )
    assert partner_accept.status_code == 200
    client.post(
        "/api/v1/auth/logout",
        headers={"x-csrf-token": client.get("/api/v1/auth/csrf").json()["csrf_token"]},
    )
    login(client, "m4-ui@example.com")
    ui_accept = client.post(
        "/invitations/accept",
        data={
            "csrf_token": client.get("/api/v1/auth/csrf").json()["csrf_token"],
            "invitation_token": invitation_token,
        },
        follow_redirects=False,
    )
    assert ui_accept.status_code == 303
    client.post(
        "/api/v1/auth/logout",
        headers={"x-csrf-token": client.get("/api/v1/auth/csrf").json()["csrf_token"]},
    )
    login(client, "m4-partner@example.com")
    partner_id = partner_accept.json()["membership_id"]
    partner_permissions = client.patch(
        f"/api/v1/businesses/{business['id']}/members/{partner_id}/permissions",
        json={"book_id": first_book["id"], "permission_codes": ["book.view", "summary.view"]},
        headers={"x-csrf-token": client.get("/api/v1/auth/csrf").json()["csrf_token"]},
    )
    assert partner_permissions.status_code == 403

    client.post(
        "/api/v1/auth/logout",
        headers={"x-csrf-token": client.get("/api/v1/auth/csrf").json()["csrf_token"]},
    )
    login(client, "m4-owner@example.com")
    members = client.get(f"/api/v1/businesses/{business['id']}/members")
    partner_member = next(row for row in members.json() if row["membership_type"] == "PARTNER")
    updated = client.post(
        f"/businesses/{business['id']}/access/{partner_member['membership_id']}/permissions",
        data={
            "csrf_token": client.get("/api/v1/auth/csrf").json()["csrf_token"],
            "book_id": first_book["id"],
            "permission_codes": ["book.view", "summary.view"],
        },
        follow_redirects=False,
    )
    assert updated.status_code == 303

    client.post(
        "/api/v1/auth/logout",
        headers={"x-csrf-token": client.get("/api/v1/auth/csrf").json()["csrf_token"]},
    )
    login(client, "m4-partner@example.com")
    partner_books = client.get(f"/api/v1/businesses/{business['id']}/books")
    assert [row["id"] for row in partner_books.json()] == [first_book["id"]]
    assert client.get(f"/api/v1/books/{first_book['id']}/summary/cash").status_code == 200
    assert client.get(f"/api/v1/books/{second_book['id']}/summary/cash").status_code == 403


def test_representative_change_request_approval_and_stale_version(client: TestClient) -> None:
    register(client, "approval-owner@example.com", "Approval Owner")
    owner_token = client.get("/api/v1/auth/csrf").json()["csrf_token"]
    business = client.post(
        "/api/v1/businesses",
        json={"name": "Approval Business"},
        headers={"x-csrf-token": owner_token},
    ).json()
    book = client.post(
        f"/api/v1/businesses/{business['id']}/books",
        json={"name": "Approval Till", "opening_balance_minor": 10_000},
        headers={"x-csrf-token": owner_token},
    ).json()
    client.post("/api/v1/auth/logout", headers={"x-csrf-token": owner_token})
    register(client, "approval-rep@example.com", "Approval Representative")
    client.post(
        "/api/v1/auth/logout",
        headers={"x-csrf-token": client.get("/api/v1/auth/csrf").json()["csrf_token"]},
    )
    client.post(
        "/api/v1/auth/login",
        json={
            "identifier": "approval-owner@example.com",
            "password": "correct-horse-battery-staple",
        },
        headers={"x-csrf-token": client.get("/api/v1/auth/csrf").json()["csrf_token"]},
    )
    invitation = client.post(
        f"/api/v1/businesses/{business['id']}/members/invitations",
        json={"email": "approval-rep@example.com", "membership_type": "REPRESENTATIVE"},
        headers={"x-csrf-token": client.get("/api/v1/auth/csrf").json()["csrf_token"]},
    ).json()
    client.post(
        "/api/v1/auth/logout",
        headers={"x-csrf-token": client.get("/api/v1/auth/csrf").json()["csrf_token"]},
    )
    login(client, "approval-rep@example.com")
    accepted = client.post(
        "/api/v1/invitations/accept",
        json={"invitation_token": invitation["invitation_token"]},
        headers={"x-csrf-token": client.get("/api/v1/auth/csrf").json()["csrf_token"]},
    )
    assert accepted.status_code == 200
    rep_headers = {"x-csrf-token": client.get("/api/v1/auth/csrf").json()["csrf_token"]}
    transaction = client.post(
        f"/api/v1/books/{book['id']}/transactions",
        json={
            "client_operation_id": "m4-rep-transaction-0001",
            "transaction_kind": "SALE",
            "description": "Original sale label",
            "amount_minor": 5_000,
            "transaction_date": "2026-12-29",
        },
        headers=rep_headers,
    )
    assert transaction.status_code == 201
    target_id = transaction.json()["id"]
    select_token = client.get("/api/v1/auth/csrf").json()["csrf_token"]
    selected = client.post(
        f"/books/{book['id']}/select",
        data={"csrf_token": select_token},
        follow_redirects=False,
    )
    assert selected.status_code == 303
    workspace = client.get("/workspace")
    assert "Request correction" in workspace.text
    requested = client.post(
        f"/transactions/{target_id}/change-requests",
        data={
            "csrf_token": client.get("/api/v1/auth/csrf").json()["csrf_token"],
            "action": "TRANSACTION_UPDATE",
            "reason": "The item description was unclear.",
            "description": "Corrected sale label",
        },
        follow_redirects=False,
    )
    assert requested.status_code == 303
    owner_view_before_approval = client.get(
        f"/api/v1/books/{book['id']}/transactions"
    ).json()
    pending_target = next(row for row in owner_view_before_approval if row["id"] == target_id)
    assert pending_target["description"] == "Original sale label"

    client.post(
        "/api/v1/auth/logout",
        headers={"x-csrf-token": client.get("/api/v1/auth/csrf").json()["csrf_token"]},
    )
    login(client, "approval-owner@example.com")
    pending = client.get(f"/api/v1/businesses/{business['id']}/approvals")
    assert pending.status_code == 200 and len(pending.json()) == 1
    access_page = client.get(f"/businesses/{business['id']}/access")
    assert access_page.status_code == 200
    assert "Pending corrections" in access_page.text
    assert "Corrected sale label" in access_page.text
    decision = client.post(
        f"/approvals/{pending.json()[0]['id']}/decision",
        data={
            "csrf_token": client.get("/api/v1/auth/csrf").json()["csrf_token"],
            "decision": "APPROVE",
            "decision_note": "Description confirmed.",
        },
        follow_redirects=False,
    )
    assert decision.status_code == 303
    owner_view_after_approval = client.get(
        f"/api/v1/books/{book['id']}/transactions"
    ).json()
    approved_target = next(row for row in owner_view_after_approval if row["id"] == target_id)
    assert approved_target["description"] == "Corrected sale label"

    client.post(
        "/api/v1/auth/logout",
        headers={"x-csrf-token": client.get("/api/v1/auth/csrf").json()["csrf_token"]},
    )
    login(client, "approval-rep@example.com")
    stale_target = client.post(
        f"/api/v1/books/{book['id']}/transactions",
        json={
            "client_operation_id": "m4-rep-transaction-0002",
            "transaction_kind": "SALE",
            "description": "Stale source label",
            "amount_minor": 1_000,
            "transaction_date": "2026-12-29",
        },
        headers={"x-csrf-token": client.get("/api/v1/auth/csrf").json()["csrf_token"]},
    ).json()
    stale_request = client.post(
        f"/api/v1/transactions/{stale_target['id']}/change-requests",
        json={
            "action": "TRANSACTION_UPDATE",
            "reason": "Clarify this entry.",
            "proposed_changes": {"description": "Requested label"},
        },
        headers={"x-csrf-token": client.get("/api/v1/auth/csrf").json()["csrf_token"]},
    ).json()
    with client.app.state.session_factory() as db:
        stored = db.get(LedgerTransaction, stale_target["id"])
        stored.description = "Changed before approval"
        db.commit()
    client.post(
        "/api/v1/auth/logout",
        headers={"x-csrf-token": client.get("/api/v1/auth/csrf").json()["csrf_token"]},
    )
    login(client, "approval-owner@example.com")
    stale_decision = client.post(
        f"/api/v1/approvals/{stale_request['id']}/decision",
        json={"decision": "APPROVE"},
        headers={"x-csrf-token": client.get("/api/v1/auth/csrf").json()["csrf_token"]},
    )
    assert stale_decision.status_code == 200
    assert stale_decision.json()["status"] == "STALE"
    owner_view_after_stale_decision = client.get(
        f"/api/v1/books/{book['id']}/transactions"
    ).json()
    stale_source_after_decision = next(
        row for row in owner_view_after_stale_decision if row["id"] == stale_target["id"]
    )
    assert stale_source_after_decision["description"] == "Changed before approval"
