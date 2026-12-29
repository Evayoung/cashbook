"""Milestone 5 offline sync and reporting acceptance checks."""

from collections.abc import Iterator
from contextlib import contextmanager

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.config import Settings
from app.domain.models import LedgerTransaction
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
