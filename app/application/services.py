"""Identity and first business/book use cases."""

import hashlib
import json
import re
import secrets
from datetime import date, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError, VerifyMismatchError
from sqlalchemy import case, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.application.calendar import business_today
from app.domain.models import (
    ApprovalRequest,
    AuditEvent,
    AuthSession,
    Book,
    Business,
    BusinessMembership,
    Category,
    CreditObligation,
    LedgerTransaction,
    MemberInvitation,
    PermissionGrant,
    Settlement,
    User,
    utc_now,
)

password_hasher = PasswordHasher()
EMAIL_PATTERN = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
PHONE_PATTERN = re.compile(r"^\+[1-9]\d{7,14}$")


class DomainError(ValueError):
    """Expected invalid input or denied domain action."""


class ValidationError(DomainError):
    """An authenticated command violates an input or financial rule."""


class AlreadyExists(DomainError):
    """A unique identity value is already registered."""


class OperationConflict(DomainError):
    """A reused idempotency key does not match its original command."""


class PermissionDenied(DomainError):
    """The active membership does not grant the requested capability."""


PERMISSION_CODES = frozenset(
    {
        "business.view",
        "business.update",
        "book.view",
        "book.create",
        "opening_balance.create",
        "category.view",
        "category.manage",
        "transaction.create",
        "transaction.view",
        "transaction.edit",
        "transaction.reverse",
        "transaction.request_change",
        "summary.view",
        "credit.view",
        "settlement.create",
        "settlement.reverse",
        "member.invite",
        "member.manage",
        "approval.decide",
        "report.export",
    }
)
REPRESENTATIVE_DEFAULT_PERMISSIONS = frozenset(
    {
        "category.view",
        "transaction.create",
        "transaction.view",
        "transaction.request_change",
    }
)


def parse_naira_amount(value: str) -> int:
    """Convert a decimal naira string to exact integer kobo."""
    normalized = value.strip().replace(",", "")
    try:
        amount = Decimal(normalized)
    except InvalidOperation as exc:
        raise DomainError("Enter a valid amount in naira.") from exc
    if not amount.is_finite() or amount < 0 or amount.as_tuple().exponent < -2:
        raise DomainError("Amount must be non-negative and have no more than two decimal places.")
    return int(amount * 100)


def format_naira_amount(amount_minor: int) -> str:
    """Format integer kobo for people using naira; no floating-point arithmetic."""
    naira, kobo = divmod(amount_minor, 100)
    return f"\N{NAIRA SIGN}{naira:,}.{kobo:02d}"


def normalize_identifier(value: str) -> tuple[str | None, str | None]:
    normalized = value.strip()
    if EMAIL_PATTERN.fullmatch(normalized):
        return normalized.casefold(), None
    if PHONE_PATTERN.fullmatch(normalized):
        return None, normalized
    raise DomainError("Enter a valid email address or phone in E.164 format (+...).")


def register_user(db: Session, full_name: str, identifier: str, password: str) -> User:
    full_name = full_name.strip()
    if not 2 <= len(full_name) <= 120:
        raise DomainError("Name must be between 2 and 120 characters.")
    if len(password) < 12:
        raise DomainError("Password must be at least 12 characters.")
    email, phone = normalize_identifier(identifier)
    user = User(
        full_name=full_name,
        email_normalized=email,
        phone_e164=phone,
        password_hash=password_hasher.hash(password),
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise AlreadyExists("An account with that contact is already registered.") from exc
    db.refresh(user)
    return user


def authenticate_user(db: Session, identifier: str, password: str) -> User | None:
    try:
        email, phone = normalize_identifier(identifier)
    except DomainError:
        return None
    column = User.email_normalized if email is not None else User.phone_e164
    value = email if email is not None else phone
    user = db.scalar(select(User).where(column == value, User.is_active.is_(True)))
    if user is None:
        password_hasher.hash("timing-padding-password-value")
        return None
    try:
        password_hasher.verify(user.password_hash, password)
    except (VerificationError, VerifyMismatchError):
        return None
    return user


def create_session(db: Session, user: User, max_age_seconds: int) -> str:
    raw_token = secrets.token_urlsafe(32)
    row = AuthSession(
        token_hash=hashlib.sha256(raw_token.encode()).hexdigest(),
        user_id=user.id,
        expires_at=utc_now() + timedelta(seconds=max_age_seconds),
    )
    db.add(row)
    db.commit()
    return raw_token


def user_for_session(db: Session, raw_token: str | None) -> User | None:
    if not raw_token:
        return None
    token_hash = hashlib.sha256(raw_token.encode()).hexdigest()
    session = db.scalar(
        select(AuthSession).where(
            AuthSession.token_hash == token_hash,
            AuthSession.revoked_at.is_(None),
            AuthSession.expires_at > utc_now(),
        )
    )
    return session.user if session and session.user.is_active else None


def revoke_session(db: Session, raw_token: str | None) -> None:
    if not raw_token:
        return
    token_hash = hashlib.sha256(raw_token.encode()).hexdigest()
    row = db.get(AuthSession, token_hash)
    if row and row.revoked_at is None:
        row.revoked_at = utc_now()
        db.commit()


def create_business(db: Session, owner: User, name: str) -> Business:
    name = name.strip()
    if not 2 <= len(name) <= 160:
        raise DomainError("Business name must be between 2 and 160 characters.")
    business = Business(name=name, created_by_user_id=owner.id)
    db.add(business)
    db.flush()
    db.add(BusinessMembership(business_id=business.id, user_id=owner.id, membership_type="OWNER"))
    db.commit()
    db.refresh(business)
    return business


def list_businesses(db: Session, user: User) -> list[Business]:
    statement = (
        select(Business)
        .join(BusinessMembership)
        .where(
            BusinessMembership.user_id == user.id,
            BusinessMembership.is_active.is_(True),
        )
        .order_by(Business.created_at, Business.id)
    )
    return list(db.scalars(statement))


def create_book(
    db: Session,
    user: User,
    business_id: str,
    name: str,
    opening_balance_minor: int | None,
    opening_balance_date: date | None = None,
) -> Book:
    require_permission(db, user, business_id, "book.create")
    if opening_balance_minor is not None:
        require_permission(db, user, business_id, "opening_balance.create")
    name = name.strip()
    if not 1 <= len(name) <= 160:
        raise DomainError("Book name must be between 1 and 160 characters.")
    if opening_balance_minor is not None and opening_balance_minor < 0:
        raise DomainError("Opening balance cannot be negative.")
    book = Book(
        business_id=business_id,
        name=name,
        created_by_user_id=user.id,
    )
    db.add(book)
    db.flush()
    db.add(
        AuditEvent(
            business_id=business_id,
            book_id=book.id,
            actor_user_id=user.id,
            action="BOOK_CREATED",
            target_type="BOOK",
            target_id=book.id,
            details={"name": name},
        )
    )
    if opening_balance_minor is not None:
        effective_date = opening_balance_date or business_today()
        operation_id = f"opening:{book.id}"
        payload = {
            "book_id": book.id,
            "category_id": None,
            "transaction_kind": "OPENING_BALANCE",
            "description": "Opening balance",
            "amount_minor": opening_balance_minor,
            "transaction_date": effective_date.isoformat(),
            "quantity": None,
            "unit_price_minor": None,
            "remark": None,
        }
        opening = LedgerTransaction(
            business_id=business_id,
            book_id=book.id,
            created_by_user_id=user.id,
            client_operation_id=operation_id,
            payload_hash=hashlib.sha256(
                json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
            ).hexdigest(),
            transaction_kind="OPENING_BALANCE",
            description="Opening balance",
            amount_minor=opening_balance_minor,
            transaction_date=effective_date,
        )
        db.add(opening)
        db.flush()
        db.add(
            AuditEvent(
                business_id=business_id,
                book_id=book.id,
                actor_user_id=user.id,
                action="OPENING_BALANCE_RECORDED",
                target_type="LEDGER_TRANSACTION",
                target_id=opening.id,
                details={"amount_minor": opening_balance_minor},
            )
        )
    db.commit()
    db.refresh(book)
    return book


def list_books(db: Session, user: User, business_id: str) -> list[Book]:
    membership = require_active_membership(db, user, business_id)
    books = list(
        db.scalars(
            select(Book)
            .where(Book.business_id == business_id, Book.is_archived.is_(False))
            .order_by(Book.created_at, Book.id)
        )
    )
    if membership.membership_type == "OWNER":
        return books
    return [
        book
        for book in books
        if effective_permissions(db, user, business_id, book.id)
        & {"book.view", "transaction.view", "transaction.create"}
    ]


def get_book_membership(db: Session, user: User, book_id: str) -> BusinessMembership:
    membership = db.scalar(
        select(BusinessMembership)
        .join(Book, Book.business_id == BusinessMembership.business_id)
        .where(
            Book.id == book_id,
            Book.is_archived.is_(False),
            BusinessMembership.user_id == user.id,
            BusinessMembership.is_active.is_(True),
        )
    )
    if membership is None:
        raise DomainError("Book not found or access denied.")
    return membership


def create_category(db: Session, user: User, business_id: str, name: str) -> Category:
    require_permission(db, user, business_id, "category.manage")
    name = name.strip()
    if not 1 <= len(name) <= 80:
        raise DomainError("Category name must be between 1 and 80 characters.")
    category = Category(
        business_id=business_id,
        name=name,
        normalized_name=name.casefold(),
        created_by_user_id=user.id,
    )
    db.add(category)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise AlreadyExists("A category with that name already exists in this business.") from exc
    db.refresh(category)
    return category


def list_categories(
    db: Session, user: User, business_id: str, book_id: str | None = None
) -> list[Category]:
    require_permission(db, user, business_id, "category.view", book_id)
    return list(
        db.scalars(
            select(Category)
            .where(Category.business_id == business_id, Category.is_archived.is_(False))
            .order_by(Category.normalized_name, Category.id)
        )
    )


def require_active_membership(db: Session, user: User, business_id: str) -> BusinessMembership:
    membership = db.scalar(
        select(BusinessMembership).where(
            BusinessMembership.business_id == business_id,
            BusinessMembership.user_id == user.id,
            BusinessMembership.is_active.is_(True),
        )
    )
    if membership is None:
        raise DomainError("Business not found or access denied.")
    return membership


def require_owner_membership(db: Session, user: User, business_id: str) -> BusinessMembership:
    membership = require_active_membership(db, user, business_id)
    if membership.membership_type != "OWNER":
        raise PermissionDenied("Owner permission required.")
    return membership


def effective_permissions(
    db: Session, user: User, business_id: str, book_id: str | None = None
) -> set[str]:
    membership = require_active_membership(db, user, business_id)
    if book_id:
        book = db.scalar(select(Book).where(Book.id == book_id, Book.business_id == business_id))
        if book is None:
            raise DomainError("Book not found or access denied.")
    if membership.membership_type == "OWNER":
        return set(PERMISSION_CODES)
    statement = select(PermissionGrant.permission_code).where(
        PermissionGrant.business_membership_id == membership.id,
        PermissionGrant.revoked_at.is_(None),
    )
    if book_id is None:
        statement = statement.where(PermissionGrant.book_id.is_(None))
    else:
        statement = statement.where(
            (PermissionGrant.book_id.is_(None)) | (PermissionGrant.book_id == book_id)
        )
    return set(db.scalars(statement))


def has_permission(
    db: Session, user: User, business_id: str, permission_code: str, book_id: str | None = None
) -> bool:
    return permission_code in effective_permissions(db, user, business_id, book_id)


def require_permission(
    db: Session, user: User, business_id: str, permission_code: str, book_id: str | None = None
) -> BusinessMembership:
    membership = require_active_membership(db, user, business_id)
    if permission_code not in effective_permissions(db, user, business_id, book_id):
        raise PermissionDenied(f"Permission required: {permission_code}.")
    return membership


def set_member_permissions(
    db: Session,
    owner: User,
    business_id: str,
    membership_id: str,
    permission_codes: set[str],
    book_id: str | None = None,
) -> set[str]:
    require_owner_membership(db, owner, business_id)
    membership = db.scalar(
        select(BusinessMembership).where(
            BusinessMembership.id == membership_id,
            BusinessMembership.business_id == business_id,
            BusinessMembership.is_active.is_(True),
        )
    )
    if membership is None or membership.membership_type == "OWNER":
        raise DomainError("Only an active partner or representative can be configured.")
    if book_id:
        if (
            db.scalar(select(Book.id).where(Book.id == book_id, Book.business_id == business_id))
            is None
        ):
            raise DomainError("Book not found in this business.")
    unknown = permission_codes - PERMISSION_CODES
    if unknown:
        raise DomainError("One or more permission codes are not supported.")
    if membership.membership_type == "REPRESENTATIVE":
        permission_codes = permission_codes | set(REPRESENTATIVE_DEFAULT_PERMISSIONS)
    now = utc_now()
    active_grants = list(
        db.scalars(
            select(PermissionGrant).where(
                PermissionGrant.business_membership_id == membership.id,
                PermissionGrant.book_id == book_id,
                PermissionGrant.revoked_at.is_(None),
            )
        )
    )
    for grant in active_grants:
        grant.revoked_at = now
    for permission_code in sorted(permission_codes):
        db.add(
            PermissionGrant(
                business_membership_id=membership.id,
                permission_code=permission_code,
                book_id=book_id,
                granted_by_user_id=owner.id,
            )
        )
    db.add(
        AuditEvent(
            business_id=business_id,
            book_id=book_id,
            actor_user_id=owner.id,
            action="MEMBER_PERMISSIONS_REPLACED",
            target_type="BUSINESS_MEMBERSHIP",
            target_id=membership.id,
            details={"permission_codes": sorted(permission_codes), "book_id": book_id},
        )
    )
    db.commit()
    return permission_codes


def list_business_members(
    db: Session, user: User, business_id: str
) -> list[tuple[BusinessMembership, User, set[str]]]:
    require_permission(db, user, business_id, "member.manage")
    rows = db.execute(
        select(BusinessMembership, User)
        .join(User, User.id == BusinessMembership.user_id)
        .where(
            BusinessMembership.business_id == business_id,
            BusinessMembership.is_active.is_(True),
        )
        .order_by(BusinessMembership.created_at, BusinessMembership.id)
    ).all()
    return [
        (membership, member, effective_permissions(db, member, business_id))
        for membership, member in rows
    ]


def create_member_invitation(
    db: Session,
    owner: User,
    business_id: str,
    email: str,
    membership_type: str,
    permission_codes: set[str],
) -> tuple[MemberInvitation, str]:
    require_owner_membership(db, owner, business_id)
    normalized_email, phone = normalize_identifier(email)
    if phone or normalized_email is None:
        raise DomainError("Invitations currently require a valid email address.")
    role = membership_type.strip().upper()
    if role not in {"PARTNER", "REPRESENTATIVE"}:
        raise DomainError("Choose partner or representative access.")
    if permission_codes - PERMISSION_CODES:
        raise DomainError("One or more permission codes are not supported.")
    if db.scalar(select(User.id).where(User.email_normalized == normalized_email)) is None:
        raise DomainError("The invited person must create an account before accepting this link.")
    existing_member = db.scalar(
        select(BusinessMembership)
        .join(User, User.id == BusinessMembership.user_id)
        .where(
            BusinessMembership.business_id == business_id,
            User.email_normalized == normalized_email,
            BusinessMembership.is_active.is_(True),
        )
    )
    if existing_member:
        raise AlreadyExists("This person already has active access to the business.")
    if role == "REPRESENTATIVE":
        permission_codes |= set(REPRESENTATIVE_DEFAULT_PERMISSIONS)
    raw_token = secrets.token_urlsafe(32)
    invitation = MemberInvitation(
        business_id=business_id,
        invited_by_user_id=owner.id,
        email_normalized=normalized_email,
        membership_type=role,
        permission_codes=sorted(permission_codes),
        token_hash=hashlib.sha256(raw_token.encode("utf-8")).hexdigest(),
        expires_at=utc_now() + timedelta(days=7),
    )
    db.add(invitation)
    db.flush()
    db.add(
        AuditEvent(
            business_id=business_id,
            book_id=None,
            actor_user_id=owner.id,
            action="MEMBER_INVITATION_CREATED",
            target_type="MEMBER_INVITATION",
            target_id=invitation.id,
            details={"email": normalized_email, "membership_type": role},
        )
    )
    db.commit()
    db.refresh(invitation)
    return invitation, raw_token


def accept_member_invitation(db: Session, user: User, raw_token: str) -> BusinessMembership:
    if not raw_token or len(raw_token) > 256:
        raise DomainError("Invitation link is invalid or expired.")
    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    invitation = db.scalar(
        select(MemberInvitation).where(MemberInvitation.token_hash == token_hash).with_for_update()
    )
    now = utc_now()
    expires_at = invitation.expires_at if invitation else None
    # SQLite drops timezone metadata when reading DateTime columns; treat those
    # stored UTC values as UTC so invitation checks behave like PostgreSQL.
    if expires_at is not None and expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if (
        invitation is None
        or invitation.revoked_at is not None
        or invitation.accepted_at is not None
        or expires_at <= now
    ):
        raise DomainError("Invitation link is invalid, expired or already used.")
    if user.email_normalized != invitation.email_normalized:
        raise PermissionDenied("Sign in with the email address this invitation was sent to.")
    existing = db.scalar(
        select(BusinessMembership).where(
            BusinessMembership.business_id == invitation.business_id,
            BusinessMembership.user_id == user.id,
        )
    )
    if existing and existing.is_active:
        raise AlreadyExists("You already have active access to this business.")
    if existing:
        existing.is_active = True
        existing.membership_type = invitation.membership_type
        membership = existing
    else:
        membership = BusinessMembership(
            business_id=invitation.business_id,
            user_id=user.id,
            membership_type=invitation.membership_type,
            is_active=True,
        )
        db.add(membership)
        db.flush()
    invitation.accepted_at = now
    invitation.accepted_by_user_id = user.id
    for code in set(invitation.permission_codes) | (
        set(REPRESENTATIVE_DEFAULT_PERMISSIONS)
        if invitation.membership_type == "REPRESENTATIVE"
        else set()
    ):
        db.add(
            PermissionGrant(
                business_membership_id=membership.id,
                permission_code=code,
                granted_by_user_id=invitation.invited_by_user_id,
            )
        )
    db.add(
        AuditEvent(
            business_id=invitation.business_id,
            book_id=None,
            actor_user_id=user.id,
            action="MEMBER_INVITATION_ACCEPTED",
            target_type="BUSINESS_MEMBERSHIP",
            target_id=membership.id,
            details={"membership_type": invitation.membership_type},
        )
    )
    db.commit()
    db.refresh(membership)
    return membership


def revoke_business_member(db: Session, owner: User, business_id: str, membership_id: str) -> None:
    require_owner_membership(db, owner, business_id)
    membership = db.scalar(
        select(BusinessMembership).where(
            BusinessMembership.id == membership_id,
            BusinessMembership.business_id == business_id,
            BusinessMembership.is_active.is_(True),
        )
    )
    business = db.get(Business, business_id)
    if (
        membership is None
        or membership.membership_type == "OWNER"
        or business is None
        or membership.user_id == business.created_by_user_id
    ):
        raise DomainError("This membership cannot be revoked.")
    membership.is_active = False
    for grant in db.scalars(
        select(PermissionGrant).where(
            PermissionGrant.business_membership_id == membership.id,
            PermissionGrant.revoked_at.is_(None),
        )
    ):
        grant.revoked_at = utc_now()
    db.add(
        AuditEvent(
            business_id=business_id,
            book_id=None,
            actor_user_id=owner.id,
            action="BUSINESS_MEMBER_REVOKED",
            target_type="BUSINESS_MEMBERSHIP",
            target_id=membership.id,
            details={"membership_type": membership.membership_type},
        )
    )
    db.commit()


def _transaction_version(row: LedgerTransaction) -> str:
    snapshot = {
        "transaction_kind": row.transaction_kind,
        "description": row.description,
        "amount_minor": row.amount_minor,
        "cash_amount_minor": row.cash_amount_minor,
        "quantity": str(row.quantity) if row.quantity is not None else None,
        "unit_price_minor": row.unit_price_minor,
        "transaction_date": row.transaction_date.isoformat(),
        "category_id": row.category_id,
        "remark": row.remark,
    }
    return hashlib.sha256(
        json.dumps(snapshot, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def request_transaction_change(
    db: Session,
    requester: User,
    transaction_id: str,
    action: str,
    proposed_changes: dict[str, object],
    reason: str,
) -> ApprovalRequest:
    reason = reason.strip()
    if not 1 <= len(reason) <= 500:
        raise DomainError("Enter a reason of up to 500 characters.")
    original = db.scalar(
        select(LedgerTransaction)
        .join(Book, Book.id == LedgerTransaction.book_id)
        .where(
            LedgerTransaction.id == transaction_id,
            Book.is_archived.is_(False),
        )
    )
    if original is None or original.transaction_kind == "OPENING_BALANCE":
        raise DomainError("Transaction not found or cannot be changed through this workflow.")
    require_permission(
        db,
        requester,
        original.business_id,
        "transaction.request_change",
        original.book_id,
    )
    normalized_action = action.strip().upper()
    if normalized_action not in {"TRANSACTION_UPDATE", "TRANSACTION_REVERSE"}:
        raise DomainError("Choose an update or reversal request.")
    changes: dict[str, object] = {}
    if normalized_action == "TRANSACTION_UPDATE":
        allowed_fields = {"description", "remark", "transaction_date", "category_id"}
        if not proposed_changes or set(proposed_changes) - allowed_fields:
            raise DomainError(
                "Only the description, note, date and category can be requested for change."
            )
        if "description" in proposed_changes:
            description = str(proposed_changes["description"]).strip()
            if not 1 <= len(description) <= 200:
                raise DomainError("Description must be between 1 and 200 characters.")
            changes["description"] = description
        if "remark" in proposed_changes:
            note = str(proposed_changes["remark"]).strip()
            if len(note) > 500:
                raise DomainError("Note must be 500 characters or fewer.")
            changes["remark"] = note or None
        if "transaction_date" in proposed_changes:
            value = proposed_changes["transaction_date"]
            try:
                changes["transaction_date"] = (
                    value.isoformat()
                    if isinstance(value, date)
                    else date.fromisoformat(str(value)).isoformat()
                )
            except ValueError as exc:
                raise DomainError("Enter a valid transaction date.") from exc
        if "category_id" in proposed_changes:
            category_id = str(proposed_changes["category_id"]).strip() or None
            if (
                category_id
                and db.scalar(
                    select(Category.id).where(
                        Category.id == category_id,
                        Category.business_id == original.business_id,
                        Category.is_archived.is_(False),
                    )
                )
                is None
            ):
                raise DomainError("Choose a category from this business.")
            changes["category_id"] = category_id
    elif proposed_changes:
        raise DomainError("A reversal request does not accept changed field values.")
    pending = db.scalar(
        select(ApprovalRequest.id).where(
            ApprovalRequest.target_type == "LEDGER_TRANSACTION",
            ApprovalRequest.target_id == original.id,
            ApprovalRequest.status == "PENDING",
        )
    )
    if pending:
        raise AlreadyExists("This transaction already has a pending change request.")
    request = ApprovalRequest(
        business_id=original.business_id,
        book_id=original.book_id,
        requester_user_id=requester.id,
        target_type="LEDGER_TRANSACTION",
        target_id=original.id,
        action=normalized_action,
        reason=reason,
        proposed_changes=changes,
        target_version=_transaction_version(original),
        status="PENDING",
    )
    db.add(request)
    db.flush()
    db.add(
        AuditEvent(
            business_id=original.business_id,
            book_id=original.book_id,
            actor_user_id=requester.id,
            action="TRANSACTION_CHANGE_REQUESTED",
            target_type="APPROVAL_REQUEST",
            target_id=request.id,
            details={"transaction_id": original.id, "action": normalized_action},
        )
    )
    db.commit()
    db.refresh(request)
    return request


def list_approval_requests(
    db: Session, user: User, business_id: str, include_resolved: bool = False
) -> list[ApprovalRequest]:
    require_permission(db, user, business_id, "approval.decide")
    statement = select(ApprovalRequest).where(ApprovalRequest.business_id == business_id)
    if not include_resolved:
        statement = statement.where(ApprovalRequest.status == "PENDING")
    return list(
        db.scalars(statement.order_by(ApprovalRequest.created_at.desc(), ApprovalRequest.id))
    )


def decide_approval_request(
    db: Session,
    approver: User,
    approval_id: str,
    decision: str,
    decision_note: str | None = None,
) -> ApprovalRequest:
    normalized_decision = decision.strip().upper()
    if normalized_decision not in {"APPROVE", "REJECT"}:
        raise DomainError("Choose approve or reject.")
    note = decision_note.strip() if decision_note else None
    if note and len(note) > 500:
        raise DomainError("Decision note must be 500 characters or fewer.")
    request = db.scalar(
        select(ApprovalRequest).where(ApprovalRequest.id == approval_id).with_for_update()
    )
    if request is None:
        raise DomainError("Approval request not found.")
    require_permission(db, approver, request.business_id, "approval.decide", request.book_id)
    if request.status != "PENDING":
        raise DomainError("This approval request has already been resolved.")
    if request.requester_user_id == approver.id:
        raise PermissionDenied("A requester cannot decide their own approval request.")
    original = db.scalar(
        select(LedgerTransaction)
        .where(
            LedgerTransaction.id == request.target_id,
            LedgerTransaction.book_id == request.book_id,
        )
        .with_for_update()
    )
    if original is None or original.book_id != request.book_id:
        request.status = "STALE"
        normalized_decision = "REJECT"
        note = note or "The target record no longer exists."
    elif normalized_decision == "APPROVE" and request.target_version != _transaction_version(
        original
    ):
        request.status = "STALE"
        normalized_decision = "REJECT"
        note = note or "The record changed after this request was submitted."
    elif normalized_decision == "APPROVE":
        if request.action == "TRANSACTION_UPDATE":
            before = {
                "description": original.description,
                "remark": original.remark,
                "transaction_date": original.transaction_date.isoformat(),
                "category_id": original.category_id,
            }
            for field, value in request.proposed_changes.items():
                if field == "transaction_date":
                    original.transaction_date = date.fromisoformat(str(value))
                elif field == "description":
                    original.description = str(value)
                elif field == "remark":
                    original.remark = str(value) if value is not None else None
                elif field == "category_id":
                    original.category_id = str(value) if value is not None else None
            after = {
                "description": original.description,
                "remark": original.remark,
                "transaction_date": original.transaction_date.isoformat(),
                "category_id": original.category_id,
            }
            db.add(
                AuditEvent(
                    business_id=request.business_id,
                    book_id=request.book_id,
                    actor_user_id=approver.id,
                    action="TRANSACTION_CHANGE_APPROVED",
                    target_type="LEDGER_TRANSACTION",
                    target_id=original.id,
                    details={"approval_id": request.id, "before": before, "after": after},
                )
            )
        elif request.action == "TRANSACTION_REVERSE":
            obligation = db.scalar(
                select(CreditObligation)
                .where(CreditObligation.originating_transaction_id == original.id)
                .with_for_update()
            )
            if obligation and obligation.original_amount_minor != outstanding_minor(db, obligation):
                raise DomainError(
                    "Reverse this transaction's settlements before approving its reversal."
                )
            if db.scalar(
                select(LedgerTransaction.id).where(
                    LedgerTransaction.reversal_of_transaction_id == original.id
                )
            ):
                raise DomainError("This transaction has already been reversed.")
            operation_id = f"approval-reversal-{request.id}"
            reversal_payload = {
                "transaction_id": original.id,
                "approval_id": request.id,
                "reason": request.reason,
            }
            reversal = LedgerTransaction(
                business_id=original.business_id,
                book_id=original.book_id,
                reversal_of_transaction_id=original.id,
                category_id=original.category_id,
                created_by_user_id=approver.id,
                client_operation_id=operation_id,
                payload_hash=hashlib.sha256(
                    json.dumps(reversal_payload, sort_keys=True, separators=(",", ":")).encode()
                ).hexdigest(),
                transaction_kind=original.transaction_kind,
                description=f"Reversal: {original.description}"[:200],
                amount_minor=original.amount_minor,
                cash_amount_minor=original.cash_amount_minor,
                transaction_date=business_today(),
                remark=request.reason,
            )
            db.add(reversal)
            db.flush()
            db.add(
                AuditEvent(
                    business_id=original.business_id,
                    book_id=original.book_id,
                    actor_user_id=approver.id,
                    action="CASH_TRANSACTION_REVERSED_BY_APPROVAL",
                    target_type="LEDGER_TRANSACTION",
                    target_id=reversal.id,
                    details={"approval_id": request.id, "reversal_of": original.id},
                )
            )
        else:
            raise DomainError("This approval action is not supported.")
        request.status = "APPROVED"
    else:
        request.status = "REJECTED"
    request.decision_by_user_id = approver.id
    request.decision_at = utc_now()
    request.decision_note = note
    db.add(
        AuditEvent(
            business_id=request.business_id,
            book_id=request.book_id,
            actor_user_id=approver.id,
            action=f"APPROVAL_{request.status}",
            target_type="APPROVAL_REQUEST",
            target_id=request.id,
            details={"requested_action": request.action, "decision_note": note},
        )
    )
    db.commit()
    db.refresh(request)
    return request


def create_cash_transaction(
    db: Session,
    user: User,
    book_id: str,
    client_operation_id: str,
    transaction_kind: str,
    description: str,
    amount_minor: int,
    transaction_date: date,
    category_id: str | None = None,
    quantity: Decimal | None = None,
    unit_price_minor: int | None = None,
    remark: str | None = None,
    paid_now_minor: int | None = None,
    due_date: date | None = None,
) -> tuple[LedgerTransaction, bool]:
    kind = transaction_kind.upper()
    description = description.strip()
    operation_id = client_operation_id.strip()
    if kind not in {"SALE", "PURCHASE", "EXPENSE"}:
        raise DomainError("Choose sale, purchase or expense.")
    if not description or len(description) > 200:
        raise DomainError("Description must be between 1 and 200 characters.")
    if amount_minor <= 0:
        raise DomainError("Amount must be greater than zero.")
    paid_now = amount_minor if paid_now_minor is None else paid_now_minor
    if paid_now < 0 or paid_now > amount_minor:
        raise ValidationError("Amount paid now must be between zero and the transaction total.")
    if kind == "EXPENSE" and paid_now != amount_minor:
        raise ValidationError(
            "Expenses must be recorded as paid in full; credit expenses are not supported."
        )
    if not 16 <= len(operation_id) <= 64:
        raise DomainError("The operation identifier is invalid. Reload the form and try again.")
    if quantity is not None and (
        not quantity.is_finite() or quantity <= 0 or quantity.as_tuple().exponent < -3
    ):
        raise DomainError("Quantity must be positive and have no more than three decimal places.")
    if unit_price_minor is not None and unit_price_minor < 0:
        raise DomainError("Unit price cannot be negative.")
    if (quantity is None) != (unit_price_minor is None):
        raise ValidationError("Enter both quantity and unit price, or leave both blank.")
    if quantity is not None and unit_price_minor is not None:
        calculated_minor = int(
            (quantity * unit_price_minor).to_integral_value(rounding=ROUND_HALF_UP)
        )
        if calculated_minor != amount_minor:
            raise ValidationError("Total must equal quantity multiplied by unit price.")

    book = db.scalar(
        select(Book)
        .join(BusinessMembership, BusinessMembership.business_id == Book.business_id)
        .where(
            Book.id == book_id,
            Book.is_archived.is_(False),
            BusinessMembership.user_id == user.id,
            BusinessMembership.is_active.is_(True),
        )
    )
    if book is None:
        raise DomainError("Book not found or access denied.")
    require_permission(db, user, book.business_id, "transaction.create", book_id)
    if category_id is not None:
        category = db.scalar(
            select(Category).where(
                Category.id == category_id,
                Category.business_id == book.business_id,
                Category.is_archived.is_(False),
            )
        )
        if category is None:
            raise DomainError("Category not found in this business.")

    normalized_payload = {
        "book_id": book.id,
        "category_id": category_id,
        "transaction_kind": kind,
        "description": description,
        "amount_minor": amount_minor,
        "paid_now_minor": paid_now,
        "due_date": due_date.isoformat() if due_date else None,
        "transaction_date": transaction_date.isoformat(),
        "quantity": str(quantity) if quantity is not None else None,
        "unit_price_minor": unit_price_minor,
        "remark": remark.strip() if remark else None,
    }
    payload_hash = hashlib.sha256(
        json.dumps(normalized_payload, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    existing = db.scalar(
        select(LedgerTransaction).where(
            LedgerTransaction.created_by_user_id == user.id,
            LedgerTransaction.client_operation_id == operation_id,
        )
    )
    if existing is not None:
        if existing.payload_hash != payload_hash:
            raise OperationConflict(
                "This operation identifier was already used for different details."
            )
        return existing, True

    row = LedgerTransaction(
        business_id=book.business_id,
        book_id=book.id,
        category_id=category_id,
        created_by_user_id=user.id,
        client_operation_id=operation_id,
        payload_hash=payload_hash,
        transaction_kind=kind,
        description=description,
        amount_minor=amount_minor,
        cash_amount_minor=paid_now,
        transaction_date=transaction_date,
        quantity=quantity,
        unit_price_minor=unit_price_minor,
        remark=remark.strip() if remark else None,
    )
    db.add(row)
    db.flush()
    unpaid = amount_minor - paid_now
    if due_date and not unpaid:
        raise ValidationError(
            "A due date only applies when part of the transaction remains unpaid."
        )
    if unpaid:
        obligation = CreditObligation(
            business_id=book.business_id,
            book_id=book.id,
            originating_transaction_id=row.id,
            direction=("CUSTOMER_OWES_BUSINESS" if kind == "SALE" else "BUSINESS_OWES_SUPPLIER"),
            original_amount_minor=unpaid,
            due_date=due_date,
        )
        db.add(obligation)
    db.add(
        AuditEvent(
            business_id=book.business_id,
            book_id=book.id,
            actor_user_id=user.id,
            action="CASH_TRANSACTION_RECORDED",
            target_type="LEDGER_TRANSACTION",
            target_id=row.id,
            details={
                "kind": kind,
                "amount_minor": amount_minor,
                "cash_amount_minor": paid_now,
                "unpaid_minor": unpaid,
            },
        )
    )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        existing = db.scalar(
            select(LedgerTransaction).where(
                LedgerTransaction.created_by_user_id == user.id,
                LedgerTransaction.client_operation_id == operation_id,
            )
        )
        if existing is None:
            raise
        if existing.payload_hash != payload_hash:
            raise OperationConflict(
                "This operation identifier was already used for different details."
            ) from exc
        return existing, True
    db.refresh(row)
    return row, False


def list_transactions(
    db: Session,
    user: User,
    book_id: str,
    date_from: date | None = None,
    date_to: date | None = None,
) -> list[LedgerTransaction]:
    if date_from and date_to and date_from > date_to:
        raise DomainError("Start date must be on or before end date.")
    membership = get_book_membership(db, user, book_id)
    require_permission(db, user, membership.business_id, "transaction.view", book_id)
    membership_type = membership.membership_type
    statement = select(LedgerTransaction).where(LedgerTransaction.book_id == book_id)
    if date_from is not None:
        statement = statement.where(LedgerTransaction.transaction_date >= date_from)
    if date_to is not None:
        statement = statement.where(LedgerTransaction.transaction_date <= date_to)
    rows = list(
        db.scalars(
            statement.order_by(
                LedgerTransaction.transaction_date.desc(),
                LedgerTransaction.created_at.desc(),
            ).limit(100)
        )
    )
    if membership_type == "OWNER":
        return rows
    opening_ids = {row.id for row in rows if row.transaction_kind == "OPENING_BALANCE"}
    referenced_ids = {
        row.reversal_of_transaction_id for row in rows if row.reversal_of_transaction_id
    }
    if referenced_ids:
        opening_ids.update(
            db.scalars(
                select(LedgerTransaction.id).where(
                    LedgerTransaction.id.in_(referenced_ids),
                    LedgerTransaction.transaction_kind == "OPENING_BALANCE",
                )
            )
        )
    return [
        row
        for row in rows
        if row.transaction_kind != "OPENING_BALANCE"
        and row.reversal_of_transaction_id not in opening_ids
    ]


def reversed_transaction_ids(db: Session, book_id: str, transaction_ids: set[str]) -> set[str]:
    if not transaction_ids:
        return set()
    return set(
        db.scalars(
            select(LedgerTransaction.reversal_of_transaction_id).where(
                LedgerTransaction.book_id == book_id,
                LedgerTransaction.reversal_of_transaction_id.in_(transaction_ids),
            )
        )
    )


def book_cash_balance_minor(db: Session, user: User, book_id: str) -> int:
    book = db.scalar(
        select(Book)
        .join(BusinessMembership, BusinessMembership.business_id == Book.business_id)
        .where(
            Book.id == book_id,
            Book.is_archived.is_(False),
            BusinessMembership.user_id == user.id,
            BusinessMembership.is_active.is_(True),
        )
    )
    if book is None:
        raise DomainError("Book not found or access denied.")
    require_permission(db, user, book.business_id, "summary.view", book_id)
    actual_cash = case(
        (LedgerTransaction.transaction_kind == "OPENING_BALANCE", LedgerTransaction.amount_minor),
        else_=LedgerTransaction.cash_amount_minor,
    )
    base_movement = case(
        (LedgerTransaction.transaction_kind.in_(("SALE", "OPENING_BALANCE")), actual_cash),
        else_=-actual_cash,
    )
    transaction_movement = db.scalar(
        select(
            func.coalesce(
                func.sum(
                    case(
                        (
                            LedgerTransaction.reversal_of_transaction_id.is_not(None),
                            -base_movement,
                        ),
                        else_=base_movement,
                    )
                ),
                0,
            )
        ).where(LedgerTransaction.book_id == book.id)
    )
    settlement_base = case(
        (CreditObligation.direction == "CUSTOMER_OWES_BUSINESS", Settlement.amount_minor),
        else_=-Settlement.amount_minor,
    )
    settlement_movement = db.scalar(
        select(
            func.coalesce(
                func.sum(
                    case(
                        (Settlement.reversal_of_settlement_id.is_not(None), -settlement_base),
                        else_=settlement_base,
                    )
                ),
                0,
            )
        )
        .select_from(Settlement)
        .join(CreditObligation, CreditObligation.id == Settlement.obligation_id)
        .where(Settlement.book_id == book.id)
    )
    return int(transaction_movement or 0) + int(settlement_movement or 0)


def outstanding_minor(db: Session, obligation: CreditObligation) -> int:
    origin_reversed = db.scalar(
        select(LedgerTransaction.id).where(
            LedgerTransaction.reversal_of_transaction_id == obligation.originating_transaction_id
        )
    )
    if origin_reversed:
        return 0
    settled = db.scalar(
        select(
            func.coalesce(
                func.sum(
                    case(
                        (
                            Settlement.reversal_of_settlement_id.is_not(None),
                            -Settlement.amount_minor,
                        ),
                        else_=Settlement.amount_minor,
                    )
                ),
                0,
            )
        ).where(Settlement.obligation_id == obligation.id)
    )
    return obligation.original_amount_minor - int(settled or 0)


def list_credit_obligations(
    db: Session, user: User, book_id: str
) -> list[tuple[CreditObligation, int]]:
    membership = get_book_membership(db, user, book_id)
    require_permission(db, user, membership.business_id, "credit.view", book_id)
    obligations = list(
        db.scalars(
            select(CreditObligation)
            .where(CreditObligation.book_id == book_id)
            .order_by(CreditObligation.created_at.desc(), CreditObligation.id)
        )
    )
    if not obligations:
        return []
    obligation_ids = [obligation.id for obligation in obligations]
    origin_ids = {obligation.originating_transaction_id for obligation in obligations}
    reversed_origins = set(
        db.scalars(
            select(LedgerTransaction.reversal_of_transaction_id).where(
                LedgerTransaction.reversal_of_transaction_id.in_(origin_ids)
            )
        )
    )
    settled_rows = db.execute(
        select(
            Settlement.obligation_id,
            func.sum(
                case(
                    (Settlement.reversal_of_settlement_id.is_not(None), -Settlement.amount_minor),
                    else_=Settlement.amount_minor,
                )
            ),
        )
        .where(Settlement.obligation_id.in_(obligation_ids))
        .group_by(Settlement.obligation_id)
    )
    settled_by_obligation = {row[0]: int(row[1] or 0) for row in settled_rows}
    return [
        (
            obligation,
            0
            if obligation.originating_transaction_id in reversed_origins
            else obligation.original_amount_minor - settled_by_obligation.get(obligation.id, 0),
        )
        for obligation in obligations
    ]


def list_book_obligation_settlements(
    db: Session, user: User, book_id: str
) -> dict[str, list[Settlement]]:
    membership = get_book_membership(db, user, book_id)
    require_permission(db, user, membership.business_id, "credit.view", book_id)
    rows = db.scalars(
        select(Settlement)
        .where(Settlement.book_id == book_id)
        .order_by(Settlement.settlement_date, Settlement.created_at)
    )
    grouped: dict[str, list[Settlement]] = {}
    for row in rows:
        grouped.setdefault(row.obligation_id, []).append(row)
    return grouped


def list_obligation_settlements(db: Session, user: User, obligation_id: str) -> list[Settlement]:
    obligation = db.scalar(
        select(CreditObligation)
        .join(Book, Book.id == CreditObligation.book_id)
        .join(BusinessMembership, BusinessMembership.business_id == Book.business_id)
        .where(
            CreditObligation.id == obligation_id,
            BusinessMembership.user_id == user.id,
            BusinessMembership.is_active.is_(True),
        )
    )
    if obligation is None:
        raise DomainError("Obligation not found or owner access required.")
    require_permission(db, user, obligation.business_id, "credit.view", obligation.book_id)
    return list(
        db.scalars(
            select(Settlement)
            .where(Settlement.obligation_id == obligation_id)
            .order_by(Settlement.settlement_date, Settlement.created_at)
        )
    )


def create_settlement(
    db: Session,
    user: User,
    obligation_id: str,
    client_operation_id: str,
    amount_minor: int,
    settlement_date: date,
    payment_method: str | None = None,
    remark: str | None = None,
) -> tuple[Settlement, bool]:
    operation_id = client_operation_id.strip()
    if not 16 <= len(operation_id) <= 64:
        raise DomainError("The operation identifier is invalid.")
    if amount_minor <= 0:
        raise DomainError("Settlement amount must be greater than zero.")
    method = payment_method.strip() if payment_method else None
    note = remark.strip() if remark else None
    if method and len(method) > 40:
        raise DomainError("Payment method must be 40 characters or fewer.")
    if note and len(note) > 500:
        raise DomainError("Settlement remark must be 500 characters or fewer.")
    payload = {
        "obligation_id": obligation_id,
        "amount_minor": amount_minor,
        "settlement_date": settlement_date.isoformat(),
        "payment_method": method,
        "remark": note,
    }
    payload_hash = hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    existing = db.scalar(
        select(Settlement).where(
            Settlement.created_by_user_id == user.id,
            Settlement.client_operation_id == operation_id,
        )
    )
    if existing:
        if existing.payload_hash != payload_hash:
            raise OperationConflict(
                "This operation identifier was already used for different details."
            )
        return existing, True

    obligation = db.scalar(
        select(CreditObligation)
        .join(Book, Book.id == CreditObligation.book_id)
        .join(BusinessMembership, BusinessMembership.business_id == Book.business_id)
        .where(
            CreditObligation.id == obligation_id,
            Book.is_archived.is_(False),
            BusinessMembership.user_id == user.id,
            BusinessMembership.is_active.is_(True),
        )
        .with_for_update()
    )
    if obligation is None:
        raise DomainError("Obligation not found or owner access required.")
    require_permission(db, user, obligation.business_id, "settlement.create", obligation.book_id)
    # Recheck after acquiring the obligation lock so a concurrent retry returns
    # the already committed settlement instead of reporting a false overpayment.
    existing = db.scalar(
        select(Settlement).where(
            Settlement.created_by_user_id == user.id,
            Settlement.client_operation_id == operation_id,
        )
    )
    if existing:
        if existing.payload_hash != payload_hash:
            raise OperationConflict(
                "This operation identifier was already used for different details."
            )
        return existing, True
    remaining = outstanding_minor(db, obligation)
    if amount_minor > remaining:
        raise DomainError("Settlement exceeds the current outstanding amount.")
    settlement = Settlement(
        business_id=obligation.business_id,
        book_id=obligation.book_id,
        obligation_id=obligation.id,
        created_by_user_id=user.id,
        client_operation_id=operation_id,
        payload_hash=payload_hash,
        amount_minor=amount_minor,
        settlement_date=settlement_date,
        payment_method=method,
        remark=note,
    )
    db.add(settlement)
    db.flush()
    db.add(
        AuditEvent(
            business_id=obligation.business_id,
            book_id=obligation.book_id,
            actor_user_id=user.id,
            action="CREDIT_SETTLEMENT_RECORDED",
            target_type="SETTLEMENT",
            target_id=settlement.id,
            details={"obligation_id": obligation.id, "amount_minor": amount_minor},
        )
    )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        existing = db.scalar(
            select(Settlement).where(
                Settlement.created_by_user_id == user.id,
                Settlement.client_operation_id == operation_id,
            )
        )
        if existing and existing.payload_hash == payload_hash:
            return existing, True
        if existing:
            raise OperationConflict(
                "This operation identifier was already used for different details."
            ) from exc
        raise DomainError("Could not record the settlement; retry the operation.") from exc
    db.refresh(settlement)
    return settlement, False


def reverse_settlement(
    db: Session,
    user: User,
    settlement_id: str,
    client_operation_id: str,
    settlement_date: date,
    reason: str,
) -> tuple[Settlement, bool]:
    operation_id = client_operation_id.strip()
    reason = reason.strip()
    if not 16 <= len(operation_id) <= 64:
        raise DomainError("The operation identifier is invalid.")
    if not 1 <= len(reason) <= 500:
        raise DomainError("Enter a reason of up to 500 characters.")
    source = db.scalar(select(Settlement).where(Settlement.id == settlement_id))
    if source is None:
        raise DomainError("Settlement not found or owner access required.")
    obligation = db.scalar(
        select(CreditObligation)
        .join(Book, Book.id == CreditObligation.book_id)
        .join(BusinessMembership, BusinessMembership.business_id == Book.business_id)
        .where(
            CreditObligation.id == source.obligation_id,
            BusinessMembership.user_id == user.id,
            BusinessMembership.is_active.is_(True),
        )
        .with_for_update()
    )
    if obligation is None:
        raise DomainError("Settlement not found or owner access required.")
    require_permission(db, user, obligation.business_id, "settlement.reverse", obligation.book_id)
    if source.reversal_of_settlement_id is not None:
        raise DomainError("A settlement reversal cannot itself be reversed.")
    payload = {
        "settlement_id": source.id,
        "settlement_date": settlement_date.isoformat(),
        "reason": reason,
    }
    payload_hash = hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    existing = db.scalar(
        select(Settlement).where(
            Settlement.created_by_user_id == user.id,
            Settlement.client_operation_id == operation_id,
        )
    )
    if existing:
        if existing.payload_hash != payload_hash:
            raise OperationConflict(
                "This operation identifier was already used for different details."
            )
        return existing, True
    if db.scalar(select(Settlement.id).where(Settlement.reversal_of_settlement_id == source.id)):
        raise DomainError("This settlement has already been reversed.")
    reversal = Settlement(
        business_id=source.business_id,
        book_id=source.book_id,
        obligation_id=source.obligation_id,
        reversal_of_settlement_id=source.id,
        created_by_user_id=user.id,
        client_operation_id=operation_id,
        payload_hash=payload_hash,
        amount_minor=source.amount_minor,
        settlement_date=settlement_date,
        payment_method=source.payment_method,
        remark=reason,
    )
    db.add(reversal)
    db.flush()
    db.add(
        AuditEvent(
            business_id=source.business_id,
            book_id=source.book_id,
            actor_user_id=user.id,
            action="CREDIT_SETTLEMENT_REVERSED",
            target_type="SETTLEMENT",
            target_id=reversal.id,
            details={"reversal_of": source.id, "reason": reason},
        )
    )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        existing = db.scalar(
            select(Settlement).where(
                Settlement.created_by_user_id == user.id,
                Settlement.client_operation_id == operation_id,
            )
        )
        if existing and existing.payload_hash == payload_hash:
            return existing, True
        if existing:
            raise OperationConflict(
                "This operation identifier was already used for different details."
            ) from exc
        if db.scalar(
            select(Settlement.id).where(Settlement.reversal_of_settlement_id == source.id)
        ):
            raise DomainError("This settlement has already been reversed.") from exc
        raise DomainError("Could not reverse the settlement; retry the operation.") from exc
    db.refresh(reversal)
    return reversal, False


def reverse_cash_transaction(
    db: Session,
    user: User,
    transaction_id: str,
    client_operation_id: str,
    transaction_date: date,
    reason: str,
) -> tuple[LedgerTransaction, bool]:
    operation_id = client_operation_id.strip()
    reason = reason.strip()
    if not 16 <= len(operation_id) <= 64:
        raise DomainError("The operation identifier is invalid. Reload the form and try again.")
    if not 1 <= len(reason) <= 500:
        raise DomainError("Enter a reason of up to 500 characters.")
    original = db.scalar(
        select(LedgerTransaction)
        .join(Book, Book.id == LedgerTransaction.book_id)
        .join(BusinessMembership, BusinessMembership.business_id == Book.business_id)
        .where(
            LedgerTransaction.id == transaction_id,
            Book.is_archived.is_(False),
            BusinessMembership.user_id == user.id,
            BusinessMembership.is_active.is_(True),
        )
        .with_for_update()
    )
    if original is None:
        raise DomainError("Transaction not found or owner access required.")
    require_permission(db, user, original.business_id, "transaction.reverse", original.book_id)
    if original.reversal_of_transaction_id is not None:
        raise DomainError("A reversal cannot itself be reversed.")
    obligation = db.scalar(
        select(CreditObligation)
        .where(CreditObligation.originating_transaction_id == original.id)
        .with_for_update()
    )
    if obligation and obligation.original_amount_minor != outstanding_minor(db, obligation):
        raise DomainError(
            "Reverse this transaction's settlements first, then reverse the original credit entry."
        )
    payload = {
        "transaction_id": original.id,
        "transaction_date": transaction_date.isoformat(),
        "reason": reason,
    }
    payload_hash = hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    existing = db.scalar(
        select(LedgerTransaction).where(
            LedgerTransaction.created_by_user_id == user.id,
            LedgerTransaction.client_operation_id == operation_id,
        )
    )
    if existing is not None:
        if existing.payload_hash != payload_hash:
            raise OperationConflict(
                "This operation identifier was already used for different details."
            )
        return existing, True
    already_reversed = db.scalar(
        select(LedgerTransaction.id).where(
            LedgerTransaction.reversal_of_transaction_id == original.id
        )
    )
    if already_reversed:
        raise DomainError("This transaction has already been reversed.")
    reversal = LedgerTransaction(
        business_id=original.business_id,
        book_id=original.book_id,
        reversal_of_transaction_id=original.id,
        category_id=original.category_id,
        created_by_user_id=user.id,
        client_operation_id=operation_id,
        payload_hash=payload_hash,
        transaction_kind=original.transaction_kind,
        description=f"Reversal: {original.description}"[:200],
        amount_minor=original.amount_minor,
        cash_amount_minor=original.cash_amount_minor,
        transaction_date=transaction_date,
        remark=reason,
    )
    db.add(reversal)
    db.flush()
    db.add(
        AuditEvent(
            business_id=original.business_id,
            book_id=original.book_id,
            actor_user_id=user.id,
            action="CASH_TRANSACTION_REVERSED",
            target_type="LEDGER_TRANSACTION",
            target_id=reversal.id,
            details={"reversal_of": original.id, "reason": reason},
        )
    )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        existing = db.scalar(
            select(LedgerTransaction).where(
                LedgerTransaction.created_by_user_id == user.id,
                LedgerTransaction.client_operation_id == operation_id,
            )
        )
        if existing is not None and existing.payload_hash == payload_hash:
            return existing, True
        if db.scalar(
            select(LedgerTransaction.id).where(
                LedgerTransaction.reversal_of_transaction_id == transaction_id
            )
        ):
            raise DomainError("This transaction has already been reversed.") from exc
        raise
    db.refresh(reversal)
    return reversal, False
