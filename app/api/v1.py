"""Authentication and business/book API routes."""

from collections.abc import Generator
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy.orm import Session, sessionmaker

from app.api.schemas import (
    ApprovalDecisionRequest,
    ApprovalResponse,
    BookCreateRequest,
    BookReportResponse,
    BookResponse,
    BusinessCreateRequest,
    BusinessResponse,
    CashBalanceResponse,
    CategoryCreateRequest,
    CategoryResponse,
    CreditObligationResponse,
    LoginRequest,
    MemberInvitationAcceptRequest,
    MemberInvitationCreatedResponse,
    MemberInvitationRequest,
    MemberPermissionSetRequest,
    MemberResponse,
    OfflineSyncItemResponse,
    OfflineSyncRequest,
    OfflineSyncResponse,
    OwnerBookResponse,
    RegisterRequest,
    SettlementCreateRequest,
    SettlementResponse,
    SettlementReverseRequest,
    SyncPullResponse,
    TransactionChangeRequest,
    TransactionCreateRequest,
    TransactionResponse,
    TransactionReverseRequest,
    UserResponse,
)
from app.application.reporting import build_book_report, format_minor_amount
from app.application.services import (
    AlreadyExists,
    DomainError,
    OperationConflict,
    PermissionDenied,
    ValidationError,
    accept_member_invitation,
    authenticate_user,
    book_cash_balance_minor,
    create_book,
    create_business,
    create_cash_transaction,
    create_category,
    create_member_invitation,
    create_session,
    create_settlement,
    decide_approval_request,
    effective_permissions,
    list_approval_requests,
    list_books,
    list_business_members,
    list_businesses,
    list_categories,
    list_credit_obligations,
    list_obligation_settlements,
    list_transactions,
    register_user,
    request_transaction_change,
    reverse_cash_transaction,
    reverse_settlement,
    revoke_business_member,
    revoke_session,
    set_member_permissions,
    user_for_session,
)
from app.application.sync import pull_book_transactions
from app.config import Settings
from app.domain.models import User
from app.infrastructure.csrf import get_csrf_token, validate_csrf_token


def build_api_router(session_factory: sessionmaker[Session], settings: Settings) -> APIRouter:
    router = APIRouter(prefix="/api/v1")

    def db_dependency() -> Generator[Session, None, None]:
        with session_factory() as db:
            yield db

    def current_user(request: Request, db: Session = Depends(db_dependency)) -> User:
        user = user_for_session(db, request.session.get("cashbook_session"))
        if user is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Authentication required.")
        return user

    def csrf_guard(request: Request) -> None:
        validate_csrf_token(request, request.headers.get("x-csrf-token"))

    @router.get("/auth/csrf")
    def csrf(request: Request) -> dict[str, str]:
        return {"csrf_token": get_csrf_token(request)}

    @router.post(
        "/auth/register",
        response_model=UserResponse,
        status_code=status.HTTP_201_CREATED,
        dependencies=[Depends(csrf_guard)],
    )
    def register(
        payload: RegisterRequest, request: Request, db: Session = Depends(db_dependency)
    ) -> User:
        try:
            user = register_user(db, payload.full_name, payload.identifier, payload.password)
        except AlreadyExists as exc:
            raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
        except DomainError as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
        request.session.clear()
        request.session["cashbook_session"] = create_session(
            db, user, settings.session_max_age_seconds
        )
        return user

    @router.post("/auth/login", response_model=UserResponse, dependencies=[Depends(csrf_guard)])
    def login(
        payload: LoginRequest, request: Request, db: Session = Depends(db_dependency)
    ) -> User:
        user = authenticate_user(db, payload.identifier, payload.password)
        if user is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid contact or password.")
        request.session.clear()
        request.session["cashbook_session"] = create_session(
            db, user, settings.session_max_age_seconds
        )
        return user

    @router.post(
        "/auth/logout",
        status_code=status.HTTP_204_NO_CONTENT,
        dependencies=[Depends(csrf_guard)],
    )
    def logout(request: Request, db: Session = Depends(db_dependency)) -> Response:
        revoke_session(db, request.session.get("cashbook_session"))
        request.session.clear()
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @router.get("/me", response_model=UserResponse)
    def me(user: User = Depends(current_user)) -> User:
        return user

    @router.get("/businesses", response_model=list[BusinessResponse])
    def businesses(user: User = Depends(current_user), db: Session = Depends(db_dependency)):
        return list_businesses(db, user)

    @router.post(
        "/businesses",
        response_model=BusinessResponse,
        status_code=status.HTTP_201_CREATED,
    )
    def business_create(
        payload: BusinessCreateRequest,
        user: User = Depends(current_user),
        db: Session = Depends(db_dependency),
        _: None = Depends(csrf_guard),
    ):
        try:
            return create_business(db, user, payload.name)
        except DomainError as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc

    @router.get(
        "/businesses/{business_id}/members",
        response_model=list[MemberResponse],
    )
    def members(
        business_id: str,
        user: User = Depends(current_user),
        db: Session = Depends(db_dependency),
    ):
        try:
            rows = list_business_members(db, user, business_id)
        except PermissionDenied as exc:
            raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc)) from exc
        except DomainError as exc:
            raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
        return [
            MemberResponse(
                membership_id=membership.id,
                business_id=business_id,
                user_id=member.id,
                full_name=member.full_name,
                email=member.email_normalized,
                membership_type=membership.membership_type,
                permission_codes=sorted(permissions),
            )
            for membership, member, permissions in rows
        ]

    @router.post(
        "/businesses/{business_id}/members/invitations",
        response_model=MemberInvitationCreatedResponse,
        status_code=status.HTTP_201_CREATED,
        dependencies=[Depends(csrf_guard)],
    )
    def member_invitation_create(
        business_id: str,
        payload: MemberInvitationRequest,
        user: User = Depends(current_user),
        db: Session = Depends(db_dependency),
    ):
        try:
            invitation, raw_token = create_member_invitation(
                db,
                user,
                business_id,
                payload.email,
                payload.membership_type,
                set(payload.permission_codes),
            )
        except AlreadyExists as exc:
            raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
        except PermissionDenied as exc:
            raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc)) from exc
        except DomainError as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
        return MemberInvitationCreatedResponse(
            id=invitation.id,
            business_id=invitation.business_id,
            email=invitation.email_normalized,
            membership_type=invitation.membership_type,
            permission_codes=invitation.permission_codes,
            expires_at=invitation.expires_at,
            invitation_token=raw_token,
        )

    @router.post(
        "/invitations/accept",
        response_model=MemberResponse,
        status_code=status.HTTP_200_OK,
        dependencies=[Depends(csrf_guard)],
    )
    def member_invitation_accept(
        payload: MemberInvitationAcceptRequest,
        user: User = Depends(current_user),
        db: Session = Depends(db_dependency),
    ):
        try:
            membership = accept_member_invitation(db, user, payload.invitation_token)
            permissions = sorted(effective_permissions(db, user, membership.business_id))
        except AlreadyExists as exc:
            raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
        except PermissionDenied as exc:
            raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc)) from exc
        except DomainError as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
        return MemberResponse(
            membership_id=membership.id,
            business_id=membership.business_id,
            user_id=user.id,
            full_name=user.full_name,
            email=user.email_normalized,
            membership_type=membership.membership_type,
            permission_codes=permissions,
        )

    @router.patch(
        "/businesses/{business_id}/members/{membership_id}/permissions",
        response_model=MemberResponse,
        dependencies=[Depends(csrf_guard)],
    )
    def member_permissions_update(
        business_id: str,
        membership_id: str,
        payload: MemberPermissionSetRequest,
        user: User = Depends(current_user),
        db: Session = Depends(db_dependency),
    ):
        from app.domain.models import BusinessMembership

        try:
            permissions = set_member_permissions(
                db,
                user,
                business_id,
                membership_id,
                set(payload.permission_codes),
                payload.book_id,
            )
        except PermissionDenied as exc:
            raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc)) from exc
        except DomainError as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
        membership = db.get(BusinessMembership, membership_id)
        member = db.get(User, membership.user_id) if membership else None
        if membership is None or member is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Member not found.")
        return MemberResponse(
            membership_id=membership.id,
            business_id=business_id,
            user_id=member.id,
            full_name=member.full_name,
            email=member.email_normalized,
            membership_type=membership.membership_type,
            permission_codes=sorted(permissions),
        )

    @router.post(
        "/businesses/{business_id}/members/{membership_id}/revoke",
        status_code=status.HTTP_204_NO_CONTENT,
        dependencies=[Depends(csrf_guard)],
    )
    def member_revoke(
        business_id: str,
        membership_id: str,
        user: User = Depends(current_user),
        db: Session = Depends(db_dependency),
    ):
        try:
            revoke_business_member(db, user, business_id, membership_id)
        except PermissionDenied as exc:
            raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc)) from exc
        except DomainError as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @router.get(
        "/businesses/{business_id}/approvals",
        response_model=list[ApprovalResponse],
    )
    def approvals(
        business_id: str,
        include_resolved: bool = Query(default=False),
        user: User = Depends(current_user),
        db: Session = Depends(db_dependency),
    ):
        try:
            return list_approval_requests(db, user, business_id, include_resolved)
        except PermissionDenied as exc:
            raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc)) from exc
        except DomainError as exc:
            raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc

    @router.post(
        "/transactions/{transaction_id}/change-requests",
        response_model=ApprovalResponse,
        status_code=status.HTTP_201_CREATED,
        dependencies=[Depends(csrf_guard)],
    )
    def transaction_change_request(
        transaction_id: str,
        payload: TransactionChangeRequest,
        user: User = Depends(current_user),
        db: Session = Depends(db_dependency),
    ):
        try:
            return request_transaction_change(
                db,
                user,
                transaction_id,
                payload.action,
                payload.proposed_changes,
                payload.reason,
            )
        except AlreadyExists as exc:
            raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
        except PermissionDenied as exc:
            raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc)) from exc
        except DomainError as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc

    @router.post(
        "/approvals/{approval_id}/decision",
        response_model=ApprovalResponse,
        dependencies=[Depends(csrf_guard)],
    )
    def approval_decision(
        approval_id: str,
        payload: ApprovalDecisionRequest,
        user: User = Depends(current_user),
        db: Session = Depends(db_dependency),
    ):
        try:
            return decide_approval_request(
                db,
                user,
                approval_id,
                payload.decision,
                payload.decision_note,
            )
        except PermissionDenied as exc:
            raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc)) from exc
        except DomainError as exc:
            raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc

    @router.get("/businesses/{business_id}/books", response_model=list[BookResponse])
    def books(
        business_id: str,
        user: User = Depends(current_user),
        db: Session = Depends(db_dependency),
    ):
        try:
            return list_books(db, user, business_id)
        except DomainError as exc:
            raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc

    @router.get("/books/{book_id}", response_model=BookResponse)
    def book_detail(
        book_id: str,
        user: User = Depends(current_user),
        db: Session = Depends(db_dependency),
    ):
        from sqlalchemy import select

        from app.domain.models import Book, BusinessMembership

        book = db.scalar(
            select(Book)
            .join(
                BusinessMembership,
                BusinessMembership.business_id == Book.business_id,
            )
            .where(
                Book.id == book_id,
                Book.is_archived.is_(False),
                BusinessMembership.user_id == user.id,
                BusinessMembership.is_active.is_(True),
            )
        )
        if book is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Book not found.")
        try:
            permissions = effective_permissions(db, user, book.business_id, book_id)
        except DomainError as exc:
            raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
        if not permissions.intersection({"book.view", "transaction.view", "transaction.create"}):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Book view permission required.")
        return book

    @router.post(
        "/businesses/{business_id}/books",
        response_model=OwnerBookResponse,
        status_code=status.HTTP_201_CREATED,
    )
    def book_create(
        business_id: str,
        payload: BookCreateRequest,
        user: User = Depends(current_user),
        db: Session = Depends(db_dependency),
        _: None = Depends(csrf_guard),
    ):
        try:
            book = create_book(
                db,
                user,
                business_id,
                payload.name,
                payload.opening_balance_minor,
                payload.opening_balance_date,
            )
            return OwnerBookResponse(
                id=book.id,
                business_id=book.business_id,
                name=book.name,
                opening_balance_minor=payload.opening_balance_minor,
            )
        except PermissionDenied as exc:
            raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc)) from exc
        except DomainError as exc:
            raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc

    @router.get("/businesses/{business_id}/categories", response_model=list[CategoryResponse])
    def categories(
        business_id: str,
        user: User = Depends(current_user),
        db: Session = Depends(db_dependency),
    ):
        try:
            return list_categories(db, user, business_id)
        except PermissionDenied as exc:
            raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc)) from exc
        except DomainError as exc:
            raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc

    @router.post(
        "/businesses/{business_id}/categories",
        response_model=CategoryResponse,
        status_code=status.HTTP_201_CREATED,
        dependencies=[Depends(csrf_guard)],
    )
    def category_create(
        business_id: str,
        payload: CategoryCreateRequest,
        user: User = Depends(current_user),
        db: Session = Depends(db_dependency),
    ):
        try:
            return create_category(db, user, business_id, payload.name)
        except AlreadyExists as exc:
            raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
        except PermissionDenied as exc:
            raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc)) from exc
        except DomainError as exc:
            raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc

    @router.get("/books/{book_id}/transactions", response_model=list[TransactionResponse])
    def transactions(
        book_id: str,
        date_from: date | None = Query(default=None),
        date_to: date | None = Query(default=None),
        user: User = Depends(current_user),
        db: Session = Depends(db_dependency),
    ):
        try:
            return list_transactions(db, user, book_id, date_from, date_to)
        except PermissionDenied as exc:
            raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc)) from exc
        except DomainError as exc:
            code = (
                status.HTTP_422_UNPROCESSABLE_CONTENT
                if date_from and date_to and date_from > date_to
                else status.HTTP_404_NOT_FOUND
            )
            raise HTTPException(code, str(exc)) from exc

    @router.post(
        "/sync/push",
        response_model=OfflineSyncResponse,
        dependencies=[Depends(csrf_guard)],
    )
    def sync_push(
        payload: OfflineSyncRequest,
        user: User = Depends(current_user),
        db: Session = Depends(db_dependency),
    ) -> OfflineSyncResponse:
        results = []
        now = datetime.now(timezone.utc)
        for operation in payload.operations:
            queued_at = operation.queued_at.astimezone(timezone.utc)
            if queued_at > now + timedelta(minutes=5):
                results.append(
                    OfflineSyncItemResponse(
                        client_operation_id=operation.client_operation_id,
                        status="rejected",
                        message="This saved entry has a future capture time. Review it online before recording.",
                    )
                )
                continue
            if queued_at < now - timedelta(days=settings.offline_operation_max_age_days):
                results.append(
                    OfflineSyncItemResponse(
                        client_operation_id=operation.client_operation_id,
                        status="rejected",
                        message="This saved entry is too old to sync. Review it online and record it again if needed.",
                    )
                )
                continue
            try:
                row, replayed = create_cash_transaction(
                    db,
                    user,
                    operation.book_id,
                    operation.client_operation_id,
                    operation.transaction_kind,
                    operation.description,
                    operation.amount_minor,
                    operation.transaction_date,
                    operation.category_id,
                    operation.quantity,
                    operation.unit_price_minor,
                    operation.remark,
                    operation.paid_now_minor,
                    operation.due_date,
                )
            except OperationConflict as exc:
                db.rollback()
                results.append(
                    OfflineSyncItemResponse(
                        client_operation_id=operation.client_operation_id,
                        status="rejected",
                        message=str(exc),
                    )
                )
            except PermissionDenied as exc:
                db.rollback()
                results.append(
                    OfflineSyncItemResponse(
                        client_operation_id=operation.client_operation_id,
                        status="rejected",
                        message=str(exc),
                    )
                )
            except DomainError as exc:
                db.rollback()
                results.append(
                    OfflineSyncItemResponse(
                        client_operation_id=operation.client_operation_id,
                        status="rejected",
                        message=str(exc),
                    )
                )
            else:
                results.append(
                    OfflineSyncItemResponse(
                        client_operation_id=operation.client_operation_id,
                        status="replayed" if replayed else "accepted",
                        transaction_id=row.id,
                    )
                )
        return OfflineSyncResponse(results=results)

    @router.get("/sync/pull", response_model=SyncPullResponse)
    def sync_pull(
        book_id: str,
        cursor: str | None = Query(default=None, max_length=1024),
        limit: int = Query(default=100, ge=1, le=100),
        user: User = Depends(current_user),
        db: Session = Depends(db_dependency),
    ) -> SyncPullResponse:
        try:
            transactions, next_cursor, has_more = pull_book_transactions(
                db, user, book_id, cursor, limit
            )
        except PermissionDenied as exc:
            raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc)) from exc
        except DomainError as exc:
            code = (
                status.HTTP_422_UNPROCESSABLE_CONTENT
                if "cursor" in str(exc).lower() or "page size" in str(exc).lower()
                else status.HTTP_404_NOT_FOUND
            )
            raise HTTPException(code, str(exc)) from exc
        return SyncPullResponse(
            book_id=book_id,
            transactions=transactions,
            next_cursor=next_cursor,
            has_more=has_more,
        )

    @router.get("/books/{book_id}/reports", response_model=BookReportResponse)
    def book_report(
        book_id: str,
        date_from: date | None = Query(default=None),
        date_to: date | None = Query(default=None),
        user: User = Depends(current_user),
        db: Session = Depends(db_dependency),
    ) -> dict:
        try:
            return build_book_report(db, user, book_id, date_from, date_to)
        except PermissionDenied as exc:
            raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc)) from exc
        except DomainError as exc:
            code = (
                status.HTTP_422_UNPROCESSABLE_CONTENT
                if date_from and date_to and date_from > date_to
                else status.HTTP_404_NOT_FOUND
            )
            raise HTTPException(code, str(exc)) from exc

    @router.get("/books/{book_id}/reports.pdf")
    def book_report_pdf(
        book_id: str,
        date_from: date | None = Query(default=None),
        date_to: date | None = Query(default=None),
        user: User = Depends(current_user),
        db: Session = Depends(db_dependency),
    ) -> Response:
        from io import BytesIO
        from xml.sax.saxutils import escape

        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.lib.units import mm
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

        try:
            report = build_book_report(db, user, book_id, date_from, date_to)
        except PermissionDenied as exc:
            raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc)) from exc
        except DomainError as exc:
            code = (
                status.HTTP_422_UNPROCESSABLE_CONTENT
                if date_from and date_to and date_from > date_to
                else status.HTTP_404_NOT_FOUND
            )
            raise HTTPException(code, str(exc)) from exc

        def money(value: int) -> str:
            return format_minor_amount(report["currency_code"], value)

        def page_footer(canvas, current_document) -> None:
            canvas.saveState()
            canvas.setFont("Helvetica", 8)
            canvas.setFillColor(colors.HexColor("#617267"))
            canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Page {current_document.page}")
            canvas.restoreState()

        buffer = BytesIO()
        document = SimpleDocTemplate(
            buffer,
            pagesize=A4,
            rightMargin=18 * mm,
            leftMargin=18 * mm,
            topMargin=17 * mm,
            bottomMargin=17 * mm,
            title=f"{report['book_name']} cashbook report",
            author="JHONREAL CASHBOOK",
        )
        styles = getSampleStyleSheet()
        story = [
            Paragraph("JHONREAL CASHBOOK", styles["Title"]),
            Paragraph(
                f"{escape(report['business_name'])} · {escape(report['book_name'])}",
                styles["Heading2"],
            ),
            Paragraph(
                "Period: "
                + escape(str(date_from or "All dates"))
                + " to "
                + escape(str(date_to or "Today")),
                styles["Normal"],
            ),
            Paragraph(
                "Generated: " + datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
                styles["Normal"],
            ),
            Spacer(1, 8 * mm),
        ]
        rows = [
            ["Measure", "Amount"],
            ["Opening cash balance", money(report["opening_balance_minor"])],
            ["Sales", money(report["sales_total_minor"])],
            ["Purchases", money(report["purchases_total_minor"])],
            ["Expenses", money(report["expenses_total_minor"])],
            ["Cash received", money(report["cash_received_minor"])],
            ["Cash paid", money(report["cash_paid_minor"])],
            ["Closing cash balance", money(report["closing_cash_balance_minor"])],
            ["Customer credit outstanding", money(report["customer_credit_outstanding_minor"])],
            ["Supplier credit outstanding", money(report["supplier_credit_outstanding_minor"])],
            ["Entries", str(report["entry_count"])],
        ]
        summary = Table(rows, colWidths=[105 * mm, 65 * mm], repeatRows=1)
        summary.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#15372f")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f2f6f4")]),
                    ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#d8e1dc")),
                    ("PADDING", (0, 0), (-1, -1), 8),
                    ("ALIGN", (1, 1), (1, -1), "RIGHT"),
                ]
            )
        )
        story.extend([summary, Spacer(1, 7 * mm), Paragraph("Category totals", styles["Heading2"])])
        category_rows = [["Category", "Amount"]] + [
            [escape(item["category_name"]), money(item["amount_minor"])]
            for item in report["categories"]
        ]
        if len(category_rows) == 1:
            category_rows.append(["No categorized activity", "—"])
        category_table = Table(category_rows, colWidths=[105 * mm, 65 * mm], repeatRows=1)
        category_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#15372f")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#d8e1dc")),
                    ("PADDING", (0, 0), (-1, -1), 8),
                    ("ALIGN", (1, 1), (1, -1), "RIGHT"),
                ]
            )
        )
        story.extend(
            [
                category_table,
                Spacer(1, 5 * mm),
                Paragraph("Transaction detail", styles["Heading2"]),
            ]
        )
        detail_rows = [["Date", "Type", "Description", "Category", "Total", "Cash"]]
        for item in report["transactions"]:
            kind = item["transaction_kind"].replace("_", " ").title()
            if item["is_reversal"]:
                kind = f"Reversal: {kind}"
            detail_rows.append(
                [
                    item["transaction_date"].strftime("%d %b %Y"),
                    Paragraph(escape(kind), styles["Normal"]),
                    Paragraph(escape(item["description"]), styles["Normal"]),
                    Paragraph(escape(item["category_name"]), styles["Normal"]),
                    money(item["amount_minor"]),
                    money(item["cash_amount_minor"]),
                ]
            )
        if len(detail_rows) == 1:
            detail_rows.append(["—", "—", "No activity in this period", "—", "—", "—"])
        details = Table(
            detail_rows,
            colWidths=[20 * mm, 28 * mm, 49 * mm, 30 * mm, 24 * mm, 23 * mm],
            repeatRows=1,
            splitByRow=1,
        )
        details.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#15372f")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 7.5),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f2f6f4")]),
                    ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#d8e1dc")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("PADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        story.extend(
            [
                details,
                Spacer(1, 5 * mm),
                Paragraph(
                    "Amounts are recorded cashbook activity and current outstanding credit. "
                    "This report is not a profit statement or formal accounting statement.",
                    styles["Italic"],
                ),
            ]
        )
        document.build(story, onFirstPage=page_footer, onLaterPages=page_footer)
        filename = f"cashbook-report-{book_id[:8]}.pdf"
        return Response(
            content=buffer.getvalue(),
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    @router.post(
        "/books/{book_id}/transactions",
        response_model=TransactionResponse,
        status_code=status.HTTP_201_CREATED,
        dependencies=[Depends(csrf_guard)],
    )
    def transaction_create(
        book_id: str,
        payload: TransactionCreateRequest,
        response: Response,
        user: User = Depends(current_user),
        db: Session = Depends(db_dependency),
    ):
        from app.application.services import OperationConflict

        try:
            row, replayed = create_cash_transaction(
                db,
                user,
                book_id,
                payload.client_operation_id,
                payload.transaction_kind,
                payload.description,
                payload.amount_minor,
                payload.transaction_date,
                payload.category_id,
                payload.quantity,
                payload.unit_price_minor,
                payload.remark,
                payload.paid_now_minor,
                payload.due_date,
            )
        except OperationConflict as exc:
            raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
        except PermissionDenied as exc:
            raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc)) from exc
        except ValidationError as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
        except DomainError as exc:
            raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
        if replayed:
            response.status_code = status.HTTP_200_OK
        return row

    @router.get("/books/{book_id}/obligations", response_model=list[CreditObligationResponse])
    def credit_obligations(
        book_id: str,
        user: User = Depends(current_user),
        db: Session = Depends(db_dependency),
    ):
        from sqlalchemy import select

        from app.domain.models import LedgerTransaction

        try:
            obligations = list_credit_obligations(db, user, book_id)
        except PermissionDenied as exc:
            raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc)) from exc
        except DomainError as exc:
            raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
        origin_ids = {obligation.originating_transaction_id for obligation, _ in obligations}
        reversed_origins = set(
            db.scalars(
                select(LedgerTransaction.reversal_of_transaction_id).where(
                    LedgerTransaction.reversal_of_transaction_id.in_(origin_ids)
                )
            )
        ) if origin_ids else set()
        response = []
        for obligation, outstanding in obligations:
            reversed_origin = obligation.originating_transaction_id in reversed_origins
            response.append(
                CreditObligationResponse(
                    id=obligation.id,
                    book_id=obligation.book_id,
                    originating_transaction_id=obligation.originating_transaction_id,
                    direction=obligation.direction,
                    original_amount_minor=obligation.original_amount_minor,
                    outstanding_amount_minor=outstanding,
                    due_date=obligation.due_date,
                    status=(
                        "CANCELLED" if reversed_origin else "OPEN" if outstanding else "SETTLED"
                    ),
                )
            )
        return response

    @router.get("/obligations/{obligation_id}/settlements", response_model=list[SettlementResponse])
    def obligation_settlements(
        obligation_id: str,
        user: User = Depends(current_user),
        db: Session = Depends(db_dependency),
    ):
        try:
            return list_obligation_settlements(db, user, obligation_id)
        except PermissionDenied as exc:
            raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc)) from exc
        except DomainError as exc:
            raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc

    @router.post(
        "/obligations/{obligation_id}/settlements",
        response_model=SettlementResponse,
        status_code=status.HTTP_201_CREATED,
        dependencies=[Depends(csrf_guard)],
    )
    def settlement_create(
        obligation_id: str,
        payload: SettlementCreateRequest,
        response: Response,
        user: User = Depends(current_user),
        db: Session = Depends(db_dependency),
    ):
        from app.application.services import OperationConflict

        try:
            settlement, replayed = create_settlement(
                db,
                user,
                obligation_id,
                payload.client_operation_id,
                payload.amount_minor,
                payload.settlement_date,
                payload.payment_method,
                payload.remark,
            )
        except OperationConflict as exc:
            raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
        except PermissionDenied as exc:
            raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc)) from exc
        except DomainError as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
        if replayed:
            response.status_code = status.HTTP_200_OK
        return settlement

    @router.post(
        "/settlements/{settlement_id}/reverse",
        response_model=SettlementResponse,
        status_code=status.HTTP_201_CREATED,
        dependencies=[Depends(csrf_guard)],
    )
    def settlement_reverse(
        settlement_id: str,
        payload: SettlementReverseRequest,
        response: Response,
        user: User = Depends(current_user),
        db: Session = Depends(db_dependency),
    ):
        from app.application.services import OperationConflict

        try:
            settlement, replayed = reverse_settlement(
                db,
                user,
                settlement_id,
                payload.client_operation_id,
                payload.settlement_date,
                payload.reason,
            )
        except OperationConflict as exc:
            raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
        except PermissionDenied as exc:
            raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc)) from exc
        except DomainError as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
        if replayed:
            response.status_code = status.HTTP_200_OK
        return settlement

    @router.post(
        "/transactions/{transaction_id}/reverse",
        response_model=TransactionResponse,
        status_code=status.HTTP_201_CREATED,
        dependencies=[Depends(csrf_guard)],
    )
    def transaction_reverse(
        transaction_id: str,
        payload: TransactionReverseRequest,
        response: Response,
        user: User = Depends(current_user),
        db: Session = Depends(db_dependency),
    ):
        from app.application.services import OperationConflict

        try:
            row, replayed = reverse_cash_transaction(
                db,
                user,
                transaction_id,
                payload.client_operation_id,
                payload.transaction_date,
                payload.reason,
            )
        except OperationConflict as exc:
            raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
        except PermissionDenied as exc:
            raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc)) from exc
        except DomainError as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
        if replayed:
            response.status_code = status.HTTP_200_OK
        return row

    @router.get("/books/{book_id}/summary/cash", response_model=CashBalanceResponse)
    def cash_summary(
        book_id: str,
        user: User = Depends(current_user),
        db: Session = Depends(db_dependency),
    ):
        from app.domain.models import Book

        try:
            balance = book_cash_balance_minor(db, user, book_id)
        except PermissionDenied as exc:
            raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc)) from exc
        except DomainError as exc:
            raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
        book = db.get(Book, book_id)
        return CashBalanceResponse(
            book_id=book_id,
            currency_code=book.business.currency_code,
            cash_balance_minor=balance,
        )

    return router
