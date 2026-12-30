"""Incremental offline sync and stale-operation acceptance checks."""

from collections.abc import Iterator
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.pool import NullPool

from app.config import Settings
from app.domain.models import BusinessMembership, LedgerTransaction, PermissionGrant, User
from app.infrastructure.database import (
    Base,
    make_engine,
    postgres_connect_args,
    uses_transaction_pooler,
)
from app.main import create_app


@pytest.fixture
def client(tmp_path) -> Iterator[TestClient]:
    settings = Settings(
        app_env="test",
        secret_key="test-only-secret-key-with-more-than-32-bytes",
        database_url=f"sqlite:///{tmp_path / 'cashbook_m6_test.db'}",
        session_max_age_seconds=3600,
    )
    app = create_app(settings)
    Base.metadata.create_all(app.state.engine)
    with TestClient(app) as test_client:
        yield test_client
    app.state.engine.dispose()


def owner_book(client: TestClient, opening_balance_minor: int = 0) -> tuple[str, str, str]:
    csrf = client.get("/api/v1/auth/csrf").json()["csrf_token"]
    owner = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Milestone Six Owner",
            "identifier": "m6-owner@example.com",
            "password": "correct-horse-battery-staple",
        },
        headers={"x-csrf-token": csrf},
    ).json()
    csrf = client.get("/api/v1/auth/csrf").json()["csrf_token"]
    business = client.post(
        "/api/v1/businesses",
        json={"name": "M6 Test Business"},
        headers={"x-csrf-token": csrf},
    ).json()
    book = client.post(
        f"/api/v1/businesses/{business['id']}/books",
        json={"name": "Main Till", "opening_balance_minor": opening_balance_minor},
        headers={"x-csrf-token": csrf},
    ).json()
    return csrf, owner["id"], book["id"]


def test_health_endpoints_report_process_and_database_readiness(client: TestClient) -> None:
    assert client.get("/health/live").json() == {"status": "ok"}
    assert client.get("/health/ready").json() == {"status": "ok"}


def test_supabase_transaction_pooler_uses_safe_psycopg_connection_options(monkeypatch) -> None:
    captured: dict[str, object] = {}

    def capture_engine(url: str, **kwargs: object) -> object:
        captured.update(kwargs)
        return object()

    monkeypatch.setattr("app.infrastructure.database.create_engine", capture_engine)
    database_url = "postgresql+psycopg://cashbook:secret@aws-1-eu-west-1.pooler.supabase.com:6543/postgres"
    settings = Settings(
        app_env="production",
        secret_key="test-only-secret-key-with-more-than-32-bytes",
        database_url=database_url,
        session_max_age_seconds=3600,
    )

    make_engine(settings)

    assert uses_transaction_pooler(database_url) is True
    assert captured["poolclass"] is NullPool
    assert captured["connect_args"] == {"prepare_threshold": None, "sslmode": "require"}
    assert postgres_connect_args(
        database_url + "?sslmode=verify-full&sslrootcert=%2Ftmp%2Fsupabase-ca.crt"
    ) == {"prepare_threshold": None}


def queued_operation(operation_id: str, description: str, queued_at: str) -> dict[str, object]:
    return {
        "book_id": "BOOK_ID_PLACEHOLDER",
        "client_operation_id": operation_id,
        "transaction_kind": "SALE",
        "description": description,
        "amount_minor": 12_500,
        "transaction_date": "2026-12-29",
        "queued_at": queued_at,
    }


def test_pull_cursor_pages_without_duplicates_and_is_bound_to_book(client: TestClient) -> None:
    csrf, _, book_id = owner_book(client, 50_000)
    queued_at = datetime.now(timezone.utc).isoformat()
    operations = [
        {**queued_operation("m6-pull-operation-0001", "First offline sale", queued_at), "book_id": book_id},
        {**queued_operation("m6-pull-operation-0002", "Second offline sale", queued_at), "book_id": book_id},
    ]
    pushed = client.post(
        "/api/v1/sync/push",
        json={"operations": operations},
        headers={"x-csrf-token": csrf},
    )
    assert pushed.status_code == 200
    assert [item["status"] for item in pushed.json()["results"]] == ["accepted", "accepted"]

    first = client.get("/api/v1/sync/pull", params={"book_id": book_id, "limit": 2})
    assert first.status_code == 200
    assert first.json()["has_more"] is True
    first_ids = [row["id"] for row in first.json()["transactions"]]
    assert len(first_ids) == 2

    second = client.get(
        "/api/v1/sync/pull",
        params={"book_id": book_id, "cursor": first.json()["next_cursor"], "limit": 2},
    )
    assert second.status_code == 200
    assert second.json()["has_more"] is False
    second_ids = [row["id"] for row in second.json()["transactions"]]
    assert len(second_ids) == 1
    assert not set(first_ids) & set(second_ids)

    replay = client.get(
        "/api/v1/sync/pull",
        params={"book_id": book_id, "cursor": first.json()["next_cursor"], "limit": 2},
    )
    assert [row["id"] for row in replay.json()["transactions"]] == second_ids

    other_book = client.post(
        f"/api/v1/businesses/{client.get('/api/v1/businesses').json()[0]['id']}/books",
        json={"name": "Other Till"},
        headers={"x-csrf-token": csrf},
    ).json()
    cross_book_cursor = client.get(
        "/api/v1/sync/pull",
        params={
            "book_id": other_book["id"],
            "cursor": first.json()["next_cursor"],
        },
    )
    assert cross_book_cursor.status_code == 422


def test_pull_requires_transaction_view_and_hides_opening_balance_from_representative(
    client: TestClient,
) -> None:
    csrf, owner_id, book_id = owner_book(client, 50_000)
    business_id = client.get("/api/v1/businesses").json()[0]["id"]
    queued_at = datetime.now(timezone.utc).isoformat()
    pushed = client.post(
        "/api/v1/sync/push",
        json={
            "operations": [
                {
                    **queued_operation("m6-visible-operation-0001", "Visible sale", queued_at),
                    "book_id": book_id,
                }
            ]
        },
        headers={"x-csrf-token": csrf},
    )
    assert pushed.status_code == 200

    client.post("/api/v1/auth/logout", headers={"x-csrf-token": csrf})
    token = client.get("/api/v1/auth/csrf").json()["csrf_token"]
    partner = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "M6 Partner",
            "identifier": "m6-partner@example.com",
            "password": "correct-horse-battery-staple",
        },
        headers={"x-csrf-token": token},
    ).json()
    with client.app.state.session_factory.begin() as db:
        db.add(
            BusinessMembership(
                business_id=business_id,
                user_id=partner["id"],
                membership_type="PARTNER",
                is_active=True,
            )
        )

    denied = client.get("/api/v1/sync/pull", params={"book_id": book_id})
    assert denied.status_code == 403

    csrf = client.get("/api/v1/auth/csrf").json()["csrf_token"]
    client.post("/api/v1/auth/logout", headers={"x-csrf-token": csrf})
    csrf = client.get("/api/v1/auth/csrf").json()["csrf_token"]
    client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "M6 Representative Login",
            "identifier": "m6-rep-login@example.com",
            "password": "correct-horse-battery-staple",
        },
        headers={"x-csrf-token": csrf},
    )
    with client.app.state.session_factory.begin() as db:
        rep = db.scalar(select(User).where(User.email_normalized == "m6-rep-login@example.com"))
        assert rep is not None
        membership = BusinessMembership(
            business_id=business_id,
            user_id=rep.id,
            membership_type="REPRESENTATIVE",
            is_active=True,
        )
        db.add(membership)
        db.flush()
        db.add(
            PermissionGrant(
                business_membership_id=membership.id,
                permission_code="transaction.view",
                book_id=book_id,
                granted_by_user_id=owner_id,
            )
        )
        representative_id = rep.id
    visible = client.get("/api/v1/sync/pull", params={"book_id": book_id})
    assert visible.status_code == 200
    assert all(row["transaction_kind"] != "OPENING_BALANCE" for row in visible.json()["transactions"])
    assert [row["description"] for row in visible.json()["transactions"]] == ["Visible sale"]

    with client.app.state.session_factory.begin() as db:
        membership = db.scalar(
            select(BusinessMembership).where(
                BusinessMembership.user_id == representative_id,
                BusinessMembership.business_id == business_id,
            )
        )
        assert membership is not None
        membership.is_active = False
    revoked = client.get("/api/v1/sync/pull", params={"book_id": book_id})
    assert revoked.status_code == 404


def test_push_rejects_expired_and_future_queued_operations(client: TestClient) -> None:
    csrf, _, book_id = owner_book(client)
    stale = queued_operation(
        "m6-stale-operation-0001", "Old saved sale", "2020-01-01T00:00:00Z"
    )
    future = queued_operation(
        "m6-future-operation-0001", "Future saved sale", "2030-01-01T00:00:00Z"
    )
    stale["book_id"] = book_id
    future["book_id"] = book_id
    response = client.post(
        "/api/v1/sync/push",
        json={"operations": [stale, future]},
        headers={"x-csrf-token": csrf},
    )
    assert response.status_code == 200
    assert [item["status"] for item in response.json()["results"]] == ["rejected", "rejected"]
    assert "too old" in response.json()["results"][0]["message"]
    assert "future capture time" in response.json()["results"][1]["message"]
    with client.app.state.session_factory() as db:
        rows = list(db.scalars(select(LedgerTransaction)))
    assert [row.transaction_kind for row in rows] == ["OPENING_BALANCE"]
