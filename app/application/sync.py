"""Permission-checked incremental ledger reads for offline clients."""

import base64
import json
from datetime import datetime, timezone

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.application.services import DomainError, get_book_membership, require_permission
from app.domain.models import LedgerTransaction, User


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def encode_sync_cursor(book_id: str, row: LedgerTransaction) -> str:
    payload = json.dumps(
        {
            "book_id": book_id,
            "created_at": _utc(row.created_at).isoformat(),
            "transaction_id": row.id,
        },
        separators=(",", ":"),
    ).encode("utf-8")
    return base64.urlsafe_b64encode(payload).decode("ascii").rstrip("=")


def decode_sync_cursor(cursor: str, book_id: str) -> tuple[datetime, str]:
    if not cursor or len(cursor) > 1024:
        raise DomainError("Sync cursor is invalid.")
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        payload = json.loads(base64.b64decode(padded, altchars=b"-_", validate=True))
        created_at = datetime.fromisoformat(payload["created_at"])
        transaction_id = payload["transaction_id"]
        if (
            payload["book_id"] != book_id
            or created_at.tzinfo is None
            or not isinstance(transaction_id, str)
            or not 1 <= len(transaction_id) <= 36
        ):
            raise ValueError
    except (ValueError, TypeError, KeyError, json.JSONDecodeError) as exc:
        raise DomainError("Sync cursor is invalid for this cashbook.") from exc
    return created_at.astimezone(timezone.utc), transaction_id


def pull_book_transactions(
    db: Session,
    user: User,
    book_id: str,
    cursor: str | None,
    limit: int = 100,
) -> tuple[list[LedgerTransaction], str | None, bool]:
    """Return a stable created-at/id page, redacted by the normal view permission."""
    if not 1 <= limit <= 100:
        raise DomainError("Sync page size must be between 1 and 100.")
    membership = get_book_membership(db, user, book_id)
    require_permission(db, user, membership.business_id, "transaction.view", book_id)

    statement = select(LedgerTransaction).where(LedgerTransaction.book_id == book_id)
    if cursor:
        after_time, after_id = decode_sync_cursor(cursor, book_id)
        statement = statement.where(
            or_(
                LedgerTransaction.created_at > after_time,
                and_(
                    LedgerTransaction.created_at == after_time,
                    LedgerTransaction.id > after_id,
                ),
            )
        )
    if membership.membership_type != "OWNER":
        opening_ids = select(LedgerTransaction.id).where(
            LedgerTransaction.book_id == book_id,
            LedgerTransaction.transaction_kind == "OPENING_BALANCE",
        )
        statement = statement.where(
            LedgerTransaction.transaction_kind != "OPENING_BALANCE",
            or_(
                LedgerTransaction.reversal_of_transaction_id.is_(None),
                LedgerTransaction.reversal_of_transaction_id.not_in(opening_ids),
            ),
        )

    rows = list(
        db.scalars(
            statement.order_by(LedgerTransaction.created_at, LedgerTransaction.id).limit(
                limit + 1
            )
        )
    )
    has_more = len(rows) > limit
    page = rows[:limit]
    next_cursor = encode_sync_cursor(book_id, page[-1]) if page else cursor
    return page, next_cursor, has_more
