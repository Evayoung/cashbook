"""Milestone 5 offline sync and reporting acceptance checks."""

from collections.abc import Iterator
from contextlib import contextmanager

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.config import Settings
from app.domain.models import BusinessMembership, LedgerTransaction, PermissionGrant, User
from app.infrastructure.database import Base
from app.main import create_app


@contextmanager
def make_client(tmp_path) -> Iterator[TestClient]:
    settings = Settings(
        app_env="test",
        secret_key="test-only-secret-key-with-more-than-32-bytes",
        database_url=f"sqlite:///{tmp_path / 'cashbook_m5_test.db'}",
        session_max_age_seconds=3600,
    )
    app = create_app(settings)
    Base.metadata.create_all(app.state.engine)
    with TestClient(app) as client:
        yield client
    app.state.engine.dispose()


def authenticate(client: TestClient) -> tuple[str, str]:
    csrf = client.get("/api/v1/auth/csrf").json()["csrf_token"]
    registered = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Milestone Five Owner",
            "identifier": "m5-owner@example.com",
            "password": "correct-horse-battery-staple",
        },
        headers={"x-csrf-token": csrf},
    )
    assert registered.status_code == 201
    csrf = client.get("/api/v1/auth/csrf").json()["csrf_token"]
    business = client.post(
        "/api/v1/businesses",
        json={"name": "M5 Test Business"},
        headers={"x-csrf-token": csrf},
    ).json()
    book = client.post(
        f"/api/v1/businesses/{business['id']}/books",
        json={"name": "Main Till"},
        headers={"x-csrf-token": csrf},
    ).json()
    return csrf, book["id"]


def test_offline_push_is_idempotent_and_rejects_bad_item_without_blocking_next(
    tmp_path,
) -> None:
    with make_client(tmp_path) as client:
        csrf, book_id = authenticate(client)
        repeated = {
            "book_id": book_id,
            "client_operation_id": "offline-operation-0001",
            "transaction_kind": "SALE",
            "description": "Saved offline sale",
            "amount_minor": 12_500,
            "transaction_date": "2026-12-29",
            "queued_at": "2026-12-29T12:00:00Z",
        }
        invalid = {
            "book_id": book_id,
            "client_operation_id": "offline-operation-0002",
            "transaction_kind": "SALE",
            "description": "Invalid due date",
            "amount_minor": 1_000,
            "paid_now_minor": 1_000,
            "due_date": "2027-01-10",
            "transaction_date": "2026-12-29",
            "queued_at": "2026-12-29T12:00:00Z",
        }
        accepted_after_error = {
            **repeated,
            "client_operation_id": "offline-operation-0003",
            "description": "Next saved sale",
        }
        response = client.post(
            "/api/v1/sync/push",
            json={"operations": [invalid, repeated, repeated, accepted_after_error]},
            headers={"x-csrf-token": csrf},
        )
        assert response.status_code == 200
        results = response.json()["results"]
        assert [item["status"] for item in results] == [
            "rejected",
            "accepted",
            "replayed",
            "accepted",
        ]
        with client.app.state.session_factory() as db:
            rows = list(db.scalars(select(LedgerTransaction)))
        assert len(rows) == 2
        assert {row.description for row in rows} == {"Saved offline sale", "Next saved sale"}


def test_transaction_quantity_and_unit_price_must_match_total(tmp_path) -> None:
    with make_client(tmp_path) as client:
        csrf, book_id = authenticate(client)
        base = {
            "client_operation_id": "quantity-check-operation-01",
            "transaction_kind": "SALE",
            "description": "Produce sale",
            "amount_minor": 1_250,
            "transaction_date": "2026-12-29",
            "quantity": "2.5",
            "unit_price_minor": 500,
        }
        accepted = client.post(
            f"/api/v1/books/{book_id}/transactions",
            json=base,
            headers={"x-csrf-token": csrf},
        )
        assert accepted.status_code == 201
        assert accepted.json()["quantity"] == "2.500"
        assert accepted.json()["unit_price_minor"] == 500

        mismatched = client.post(
            f"/api/v1/books/{book_id}/transactions",
            json={
                **base,
                "client_operation_id": "quantity-check-operation-02",
                "amount_minor": 1_200,
            },
            headers={"x-csrf-token": csrf},
        )
        assert mismatched.status_code == 422
        assert "quantity multiplied by unit price" in mismatched.json()["detail"]


def test_book_report_reconciles_activity_and_pdf_download_is_private(tmp_path) -> None:
    with make_client(tmp_path) as client:
        csrf, book_id = authenticate(client)
        category = client.post(
            f"/api/v1/businesses/{client.get('/api/v1/businesses').json()[0]['id']}/categories",
            json={"name": "Counter"},
            headers={"x-csrf-token": csrf},
        ).json()
        sale = client.post(
            f"/api/v1/books/{book_id}/transactions",
            json={
                "client_operation_id": "report-sale-operation-0001",
                "transaction_kind": "SALE",
                "description": "Part paid sale",
                "amount_minor": 10_000,
                "paid_now_minor": 6_000,
                "due_date": "2027-01-20",
                "transaction_date": "2026-12-29",
                "category_id": category["id"],
            },
            headers={"x-csrf-token": csrf},
        )
        assert sale.status_code == 201
        report = client.get(
            f"/api/v1/books/{book_id}/reports?date_from=2026-12-29&date_to=2026-12-29"
        )
        assert report.status_code == 200
        assert report.json()["sales_total_minor"] == 10_000
        assert report.json()["cash_received_minor"] == 6_000
        assert report.json()["customer_credit_outstanding_minor"] == 4_000
        assert report.json()["categories"] == [{"category_name": "Counter", "amount_minor": 10_000}]
        assert report.json()["transactions"][0]["description"] == "Part paid sale"
        empty_period = client.get(
            f"/api/v1/books/{book_id}/reports?date_from=2025-01-01&date_to=2025-01-31"
        )
        assert empty_period.status_code == 200
        assert empty_period.json()["entry_count"] == 0
        invalid_range = client.get(
            f"/api/v1/books/{book_id}/reports?date_from=2027-01-01&date_to=2026-01-01"
        )
        assert invalid_range.status_code == 422
        pdf = client.get(f"/api/v1/books/{book_id}/reports.pdf")
        assert pdf.status_code == 200
        assert pdf.headers["content-type"] == "application/pdf"
        assert pdf.content.startswith(b"%PDF-")


def test_book_report_includes_opening_balance_and_signed_settlements(tmp_path) -> None:
    with make_client(tmp_path) as client:
        csrf, book_id = authenticate(client)
        business_id = client.get("/api/v1/businesses").json()[0]["id"]
        book = client.post(
            f"/api/v1/businesses/{business_id}/books",
            json={
                "name": "Report opening balance book",
                "opening_balance_minor": 100_000,
                "opening_balance_date": "2026-12-01",
            },
            headers={"x-csrf-token": csrf},
        )
        assert book.status_code == 201
        book_id = book.json()["id"]

        sale = client.post(
            f"/api/v1/books/{book_id}/transactions",
            json={
                "client_operation_id": "report-reconcile-sale-0001",
                "transaction_kind": "SALE",
                "description": "Part-paid sale",
                "amount_minor": 20_000,
                "paid_now_minor": 10_000,
                "transaction_date": "2026-12-05",
            },
            headers={"x-csrf-token": csrf},
        )
        purchase = client.post(
            f"/api/v1/books/{book_id}/transactions",
            json={
                "client_operation_id": "report-reconcile-purchase-01",
                "transaction_kind": "PURCHASE",
                "description": "Paid supplies",
                "amount_minor": 8_000,
                "paid_now_minor": 8_000,
                "transaction_date": "2026-12-06",
            },
            headers={"x-csrf-token": csrf},
        )
        assert sale.status_code == purchase.status_code == 201

        obligation = client.get(f"/api/v1/books/{book_id}/obligations").json()[0]
        settlement = client.post(
            f"/api/v1/obligations/{obligation['id']}/settlements",
            json={
                "client_operation_id": "report-reconcile-settle-1",
                "amount_minor": 5_000,
                "settlement_date": "2026-12-10",
            },
            headers={"x-csrf-token": csrf},
        )
        assert settlement.status_code == 201

        report = client.get(f"/api/v1/books/{book_id}/reports").json()
        assert report["opening_balance_minor"] == 100_000
        assert report["cash_received_minor"] == 15_000
        assert report["cash_paid_minor"] == 8_000
        assert report["closing_cash_balance_minor"] == 107_000
        assert (
            client.get(f"/api/v1/books/{book_id}/summary/cash").json()["cash_balance_minor"]
            == report["closing_cash_balance_minor"]
        )

        single_day = client.get(
            f"/api/v1/books/{book_id}/reports?date_from=2026-12-10&date_to=2026-12-10"
        ).json()
        assert single_day["opening_balance_minor"] == 102_000
        assert single_day["cash_received_minor"] == 5_000
        assert single_day["cash_paid_minor"] == 0
        assert single_day["closing_cash_balance_minor"] == 107_000

        reversed_settlement = client.post(
            f"/api/v1/settlements/{settlement.json()['id']}/reverse",
            json={
                "client_operation_id": "report-reconcile-reversal-1",
                "settlement_date": "2026-12-11",
                "reason": "Entered in error",
            },
            headers={"x-csrf-token": csrf},
        )
        assert reversed_settlement.status_code == 201
        after_reversal = client.get(f"/api/v1/books/{book_id}/reports").json()
        assert after_reversal["cash_received_minor"] == 10_000
        assert after_reversal["closing_cash_balance_minor"] == 102_000


def test_access_page_renders_phone_only_member(tmp_path) -> None:
    with make_client(tmp_path) as client:
        _, _book_id = authenticate(client)
        business_id = client.get("/api/v1/businesses").json()[0]["id"]
        phone = User(
            full_name="Phone Teammate",
            phone_e164="+2348012345678",
            email_normalized=None,
            password_hash="unused-test-hash",
        )
        with client.app.state.session_factory() as db:
            db.add(phone)
            db.flush()
            db.add(
                BusinessMembership(
                    business_id=business_id,
                    user_id=phone.id,
                    membership_type="PARTNER",
                    is_active=True,
                )
            )
            db.commit()

        response = client.get(f"/businesses/{business_id}/access")
        assert response.status_code == 200
        assert "+2348012345678" in response.text


def test_partner_workspace_uses_granted_summary_transaction_and_credit_permissions(
    tmp_path,
) -> None:
    with make_client(tmp_path) as client:
        owner_csrf, book_id = authenticate(client)
        business_id = client.get("/api/v1/businesses").json()[0]["id"]
        credit_sale = client.post(
            f"/api/v1/books/{book_id}/transactions",
            json={
                "client_operation_id": "partner-workspace-credit-01",
                "transaction_kind": "SALE",
                "description": "Partner-visible credit sale",
                "amount_minor": 10_000,
                "paid_now_minor": 5_000,
                "transaction_date": "2026-12-29",
            },
            headers={"x-csrf-token": owner_csrf},
        )
        assert credit_sale.status_code == 201
        owner_id = client.get("/api/v1/me").json()["id"]
        client.post("/api/v1/auth/logout", headers={"x-csrf-token": owner_csrf})
        partner_csrf = client.get("/api/v1/auth/csrf").json()["csrf_token"]
        partner_response = client.post(
            "/api/v1/auth/register",
            json={
                "full_name": "Granted Partner",
                "identifier": "granted-partner@example.com",
                "password": "correct-horse-battery-staple",
            },
            headers={"x-csrf-token": partner_csrf},
        )
        assert partner_response.status_code == 201
        partner_id = partner_response.json()["id"]
        with client.app.state.session_factory() as db:
            membership = BusinessMembership(
                business_id=business_id,
                user_id=partner_id,
                membership_type="PARTNER",
                is_active=True,
            )
            db.add(membership)
            db.flush()
            for permission in (
                "book.view",
                "summary.view",
                "transaction.create",
                "transaction.view",
                "category.view",
                "credit.view",
                "settlement.create",
            ):
                db.add(
                    PermissionGrant(
                        business_membership_id=membership.id,
                        permission_code=permission,
                            book_id=book_id,
                        granted_by_user_id=owner_id,
                    )
                )
            db.commit()

        select_response = client.post(
            f"/books/{book_id}/select",
            data={"csrf_token": client.get("/api/v1/auth/csrf").json()["csrf_token"]},
            follow_redirects=False,
        )
        assert select_response.status_code == 303
        workspace = client.get("/workspace")
        assert workspace.status_code == 200
        assert "Available cash" in workspace.text
        assert "Record activity" in workspace.text
        assert "Amounts to collect or pay" in workspace.text
        assert "Record payment" in workspace.text
        assert "Cash received" in workspace.text
        assert "Cash paid" in workspace.text
        assert "ProfileDropdown" not in workspace.text
        assert 'action="/logout"' in workspace.text
        assert "Choose a start date or end date" in workspace.text
        assert "spinner-border" in workspace.text
        assert "name=\"quantity\"" in workspace.text


def test_representative_cannot_fetch_report_or_pdf(tmp_path) -> None:
    with make_client(tmp_path) as client:
        csrf, book_id = authenticate(client)
        business_id = client.get("/api/v1/businesses").json()[0]["id"]
        client.post("/api/v1/auth/logout", headers={"x-csrf-token": csrf})
        csrf = client.get("/api/v1/auth/csrf").json()["csrf_token"]
        registered = client.post(
            "/api/v1/auth/register",
            json={
                "full_name": "M5 Representative",
                "identifier": "m5-rep@example.com",
                "password": "correct-horse-battery-staple",
            },
            headers={"x-csrf-token": csrf},
        )
        assert registered.status_code == 201
        from app.domain.models import BusinessMembership

        with client.app.state.session_factory() as db:
            db.add(
                BusinessMembership(
                    business_id=business_id,
                    user_id=registered.json()["id"],
                    membership_type="REPRESENTATIVE",
                    is_active=True,
                )
            )
            db.commit()
        assert client.get(f"/api/v1/books/{book_id}/reports").status_code == 403
        assert client.get(f"/api/v1/books/{book_id}/reports.pdf").status_code == 403
