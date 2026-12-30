"""Cashbook web UI."""

from datetime import date
from decimal import Decimal, InvalidOperation
from html import escape
from uuid import uuid4

from fastapi import Request
from fasthtml.common import Button, FastHTML, Form, NotStr
from fasthtml.core import to_xml
from faststrap import Modal, ProfileDropdown, Toast, ToastContainer
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker
from starlette.responses import HTMLResponse, RedirectResponse

from app.application.calendar import business_today
from app.application.reporting import cash_movement_summary, format_minor_amount
from app.application.services import (
    PERMISSION_CODES,
    AlreadyExists,
    DomainError,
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
    format_naira_amount,
    get_book_membership,
    list_approval_requests,
    list_book_obligation_settlements,
    list_books,
    list_business_members,
    list_businesses,
    list_categories,
    list_credit_obligations,
    list_transactions,
    parse_naira_amount,
    register_user,
    request_transaction_change,
    require_active_membership,
    reverse_cash_transaction,
    reverse_settlement,
    reversed_transaction_ids,
    revoke_business_member,
    revoke_session,
    set_member_permissions,
    user_for_session,
)
from app.config import Settings
from app.domain.models import Book, Business, LedgerTransaction, User
from app.infrastructure.csrf import get_csrf_token, validate_csrf_token


def build_ui(session_factory: sessionmaker[Session], settings: Settings) -> FastHTML:
    ui = FastHTML(
        title="JHONREAL CASHBOOK",
        default_hdrs=True,
        htmx=False,
        surreal=False,
        secret_key=settings.secret_key,
        session_cookie="jhonreal_session",
        max_age=settings.session_max_age_seconds,
        same_site="lax",
        sess_https_only=settings.production,
    )

    def current_user(request: Request, db: Session) -> User | None:
        return user_for_session(db, request.session.get("cashbook_session"))

    def page(title: str, content: str, status_code: int = 200) -> HTMLResponse:
        faststrap_headers = "".join(to_xml(item) for item in ui.hdrs)
        response = HTMLResponse(
            '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'
            + escape(title)
            + " - JHONREAL CASHBOOK</title>"
            + faststrap_headers
            + '<meta name="theme-color" content="#15372f"><link rel="manifest" href="/assets/manifest.webmanifest?v=20261230-m6-5"><link rel="stylesheet" href="/assets/css/custom.css?v=20261230-m6-5"><script src="/assets/js/pwa.js?v=20261230-m6-5" defer></script></head><body><header class="site-header"><a href="/workspace"><span class="brand-mark" aria-hidden="true">J</span><span>JHONREAL <b>CASHBOOK</b></span></a></header><main class="container cashbook-workspace">'
            + content
            + "</main>"
            + to_xml(
                ToastContainer(
                    Toast("", title="Cashbook", variant="info", id="cashbook-toast", dismissible=False),
                    position="top-end",
                )
            )
            + '<script>(function(){const allowed=new Set(["primary","secondary","success","danger","warning","info","light","dark"]);window.cashbookToast=function(message,variant){if(!window.bootstrap||!window.bootstrap.Toast)return;let node=document.getElementById("cashbook-toast");if(!node){let container=document.getElementById("toast-container");if(!container){container=document.createElement("div");container.id="toast-container";container.className="toast-container position-fixed p-3 top-0 end-0";document.body.append(container);}node=document.createElement("div");node.id="cashbook-toast";node.className="toast";node.setAttribute("role","status");node.setAttribute("aria-live","polite");node.setAttribute("aria-atomic","true");const body=document.createElement("div");body.className="toast-body";node.append(body);container.append(node);}let body=node.querySelector(".toast-body");if(!body){body=document.createElement("div");body.className="toast-body";node.append(body);}body.textContent=String(message);node.className="toast";const tone=allowed.has(variant)?variant:"info";node.classList.add("text-bg-"+tone);window.bootstrap.Toast.getOrCreateInstance(node,{autohide:true,delay:5000}).show();};const noticeMessages={"reversal-recorded":["Reversal recorded. The original entry remains in the ledger.","success"],"settlement-recorded":["Payment recorded and the outstanding amount was recalculated.","success"],"settlement-reversed":["Payment reversal recorded. The outstanding amount was recalculated.","warning"],"invitation-accepted":["Invitation accepted. Your workspace access is ready.","success"],"change-requested":["Change request sent for approval.","success"],"transaction-recorded":["Activity recorded and added to the ledger.","success"]};const notice=new URLSearchParams(location.search).get("notice");if(noticeMessages[notice])window.cashbookToast(...noticeMessages[notice]);document.addEventListener("submit",function(event){const form=event.target;if(!(form instanceof HTMLFormElement)||!form.matches(".report-filter-form"))return;const from=form.querySelector("[name=date_from]");const to=form.querySelector("[name=date_to]");if(from?.value||to?.value)return;event.preventDefault();window.cashbookToast("Choose a start date or end date before downloading this report.","warning");from?.focus();},{capture:true});document.addEventListener("submit",function(event){const form=event.target;if(!(form instanceof HTMLFormElement)||event.defaultPrevented)return;const button=event.submitter;if(!(button instanceof HTMLButtonElement)||button.disabled)return;form.dataset.pending="true";button.disabled=true;button.setAttribute("aria-busy","true");const spinner=document.createElement("span");spinner.className="spinner-border spinner-border-sm";spinner.setAttribute("aria-hidden","true");button.prepend(spinner);},{capture:false});document.addEventListener("submit",function(event){const form=event.target;if(form instanceof HTMLFormElement&&form.dataset.pending){event.preventDefault();}},{capture:true});})();</script></body></html>',
            status_code=status_code,
        )
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
        return response

    def csrf(request: Request) -> str:
        return (
            '<input type="hidden" name="csrf_token" value="'
            + escape(get_csrf_token(request))
            + '">'
        )

    def auth_page(request: Request, registering: bool = False) -> HTMLResponse:
        heading = "Create your account" if registering else "Welcome back"
        action = "/register" if registering else "/login"
        name = (
            '<label>Full name<input name="full_name" required minlength="2" maxlength="120"></label>'
            if registering
            else ""
        )
        submit = "Create account" if registering else "Sign in"
        password_min = ' minlength="12"' if registering else ""
        password_autocomplete = "new-password" if registering else "current-password"
        other = (
            '<p>Already have an account? <a href="/login">Sign in</a></p>'
            if registering
            else '<p>New here? <a href="/register">Create your account</a></p>'
        )
        html = (
            '<section class="cashbook-auth-card"><h1>'
            + heading
            + '</h1><form method="post" action="'
            + action
            + '">'
            + csrf(request)
            + name
            + '<label>Email or phone<input name="identifier" autocomplete="username" required></label><label>Password<input name="password" type="password" required'
            + ' autocomplete="'
            + password_autocomplete
            + '"'
            + password_min
            + '></label><button type="submit">'
            + submit
            + "</button></form>"
            + other
            + "</section>"
        )
        return page(heading, html)

    @ui.get("/")
    def home(request: Request):
        with session_factory() as db:
            dest = "/workspace" if current_user(request, db) else "/login"
        return RedirectResponse(dest, status_code=303)

    @ui.get("/login")
    def login_page(request: Request):
        return auth_page(request)

    @ui.get("/register")
    def register_page(request: Request):
        return auth_page(request, True)

    @ui.post("/register")
    async def register_submit(request: Request):
        form = await request.form()
        validate_csrf_token(request, str(form.get("csrf_token", "")))
        with session_factory() as db:
            try:
                user = register_user(
                    db,
                    str(form.get("full_name", "")),
                    str(form.get("identifier", "")),
                    str(form.get("password", "")),
                )
            except (AlreadyExists, DomainError) as exc:
                return page(
                    "Create account",
                    '<p role="alert">' + escape(str(exc)) + '</p><a href="/register">Try again</a>',
                    422,
                )
            request.session.clear()
            request.session["cashbook_session"] = create_session(
                db, user, settings.session_max_age_seconds
            )
        return RedirectResponse("/workspace", status_code=303)

    @ui.post("/login")
    async def login_submit(request: Request):
        form = await request.form()
        validate_csrf_token(request, str(form.get("csrf_token", "")))
        with session_factory() as db:
            user = authenticate_user(
                db, str(form.get("identifier", "")), str(form.get("password", ""))
            )
            if user is None:
                return page(
                    "Sign in",
                    '<h1>Welcome back</h1><p role="alert">Invalid contact or password.</p><a href="/login">Try again</a>',
                    401,
                )
            request.session.clear()
            request.session["cashbook_session"] = create_session(
                db, user, settings.session_max_age_seconds
            )
        return RedirectResponse("/workspace", status_code=303)

    @ui.post("/logout")
    async def logout(request: Request):
        form = await request.form()
        validate_csrf_token(request, str(form.get("csrf_token", "")))
        with session_factory() as db:
            revoke_session(db, request.session.get("cashbook_session"))
        request.session.clear()
        return RedirectResponse("/login", status_code=303)

    @ui.get("/workspace")
    def workspace(request: Request):
        with session_factory() as db:
            user = current_user(request, db)
            if user is None:
                return RedirectResponse("/login", status_code=303)
            csrf_html = csrf(request)
            businesses = list_businesses(db, user)
            selected_id = request.session.get("selected_book_id")
            book = db.get(Book, selected_id) if selected_id else None
            membership = None
            business = None
            if book:
                try:
                    membership = get_book_membership(db, user, book.id)
                except DomainError:
                    request.session.pop("selected_book_id", None)
                    book = None
                if book:
                    business = next(
                        (item for item in businesses if item.id == book.business_id), None
                    )

            profile_menu = to_xml(
                ProfileDropdown(
                    user.full_name,
                    subtitle=user.email_normalized or user.phone_e164 or "Cashbook account",
                    trigger_content="avatar-name",
                    mobile_content="avatar",
                    items=[("Cashbook workspace", "/workspace")],
                    footer=Form(
                        NotStr(csrf_html),
                        Button("Sign out", type="submit", cls="quiet-button w-100"),
                        method="post",
                        action="/logout",
                        cls="m-0",
                    ),
                    trigger_cls="jr-profile-trigger",
                    menu_cls="jr-profile-menu",
                    item_cls="jr-profile-item",
                )
            )
            parts = [
                '<div class="workspace-shell"><aside class="workspace-sidebar"><a class="sidebar-brand" href="/workspace"><span class="brand-mark" aria-hidden="true">J</span><span>JHONREAL<small>CASHBOOK</small></span></a><p class="nav-caption">YOUR WORKSPACE</p><nav class="side-nav" aria-label="Workspace"><a class="is-current" href="#overview"><span aria-hidden="true">◫</span>Overview</a><a href="#activity"><span aria-hidden="true">↗</span>Activity</a><a href="#manage"><span aria-hidden="true">▦</span>Manage books</a><a href="#reports"><span aria-hidden="true">?</span>Reports</a></nav><div class="sidebar-note"><span class="status-dot"></span>Cash records, kept clear.</div></aside><div class="workspace-main"><header class="workspace-topbar"><div class="topbar-brand"><span class="brand-mark" aria-hidden="true">J</span><span>JHONREAL <b>CASHBOOK</b></span></div>'
                + profile_menu
                + '</header><main class="workspace-content" data-offline-user-id="'
                + escape(user.id)
                + '" data-offline-account="'
                + escape(user.email_normalized or user.phone_e164 or "")
                + '" data-offline-book-id="'
                + escape(book.id if book else "")
                + '"><section id="overview" class="page-intro"><div><p class="eyebrow">YOUR CASH DESK</p><h1>Welcome back, '
                + escape(user.full_name.split()[0])
                + '</h1><p class="intro-copy">Keep today’s money movements in view.</p></div><span class="today-chip">'
                + business_today().strftime("%a, %d %b %Y")
                + "</span></section>"
            ]
            parts.append(
                '<section class="offline-outbox-strip" aria-label="Offline record sync"><span class="offline-ready-dot" aria-hidden="true"></span><div class="offline-outbox-copy"><strong>Offline capture and sync</strong><div data-outbox-status role="status" aria-live="polite">Saved entries stay on this device until sync.</div></div><button class="secondary-button" type="button" data-sync-outbox>Sync records</button></section>'
            )
            modal_markup: list[str] = []
            modal_ids = {"add-business-modal"}
            notice = request.query_params.get("notice")
            if notice == "reversal-recorded":
                parts.append(
                    '<p class="action-notice" role="status">Reversal recorded. The original entry remains in the ledger.</p>'
                )
            elif notice == "settlement-recorded":
                parts.append(
                    '<p class="action-notice" role="status">Payment recorded and the outstanding amount was recalculated.</p>'
                )
            elif notice == "settlement-reversed":
                parts.append(
                    '<p class="action-notice" role="status">Payment reversal recorded. The outstanding amount was recalculated.</p>'
                )
            workspace_error = request.session.pop("workspace_error", None)
            if workspace_error:
                parts.append(
                    '<p class="action-error" role="alert">' + escape(str(workspace_error)) + "</p>"
                )
            if not businesses:
                parts.append(
                    '<section class="empty-state"><span class="empty-icon" aria-hidden="true">＋</span><p class="eyebrow">A GOOD PLACE TO START</p><h2>Create your first business</h2><p>Your business keeps its cashbooks, categories and activity together.</p><a class="primary-link" href="#manage">Set up a business</a></section>'
                )
            if book and membership and business:
                book_permissions = effective_permissions(db, user, business.id, book.id)
                parts.append(
                    '<section class="cash-overview"><div class="overview-copy"><p class="eyebrow">CURRENT CASHBOOK</p><h2>'
                    + escape(book.name)
                    + "</h2><p>"
                    + escape(business.name)
                    + ' <span aria-hidden="true">·</span> <span class="currency-code">'
                    + escape(business.currency_code)
                    + "</span></p></div>"
                )
                if "summary.view" in book_permissions:
                    today = business_today()
                    month_start = today.replace(day=1)
                    cash_in, cash_out = cash_movement_summary(
                        db, user, book.id, month_start, today
                    )
                    parts.append(
                        '<section class="balance-card" aria-label="Cash position and monthly movement"><div class="balance-current"><span>Available cash</span><strong>'
                        + escape(format_naira_amount(book_cash_balance_minor(db, user, book.id)))
                        + '</strong><small>Current book balance</small></div><div class="cash-flow-metrics"><div><span>Cash received</span><strong>'
                        + escape(format_minor_amount(business.currency_code, cash_in))
                        + '</strong></div><div><span>Cash paid</span><strong>'
                        + escape(format_minor_amount(business.currency_code, cash_out))
                        + '</strong></div></div><small class="cash-flow-period">Month to date · '
                        + month_start.strftime("%b %d")
                        + "–"
                        + today.strftime("%b %d")
                        + "</small></section>"
                    )
                parts.append('</section><section class="work-grid">')
                if "report.export" in book_permissions:
                    parts.append(
                        '<section id="reports" class="activity-panel report-panel"><div class="report-card-heading"><span class="report-card-icon" aria-hidden="true"><svg viewBox="0 0 24 24" focusable="false"><path d="M7 3.75h7l4.25 4.3v12.2H7z"/><path d="M14 3.75v4.5h4.25M9.5 12h6M9.5 15.25h6"/></svg></span><div class="report-heading-copy"><div class="report-heading-meta"><p class="eyebrow">REPORTS</p><span class="report-format-chip"><span aria-hidden="true">PDF</span> EXPORT</span></div><h2>Cashbook summary</h2><p class="report-card-copy">A clear view of recorded activity and credit for this cashbook.</p></div></div><form class="report-filter-form" method="get" action="/api/v1/books/'
                        + escape(book.id)
                        + '/reports.pdf"><div class="report-filter-title"><span class="report-filter-symbol" aria-hidden="true">↔</span><span>Choose report period</span></div><label><span>From date</span><input type="date" name="date_from"></label><label><span>To date</span><input type="date" name="date_to"></label><button class="primary-button" type="submit"><span class="report-download-icon" aria-hidden="true">↓</span><span>Download PDF</span></button></form><div class="report-card-foot"><span class="report-foot-mark" aria-hidden="true">i</span><span>Ledger activity and current credit outstanding. Not a profit statement.</span></div></section>'
                    )
                categories = (
                    list_categories(db, user, business.id, book.id)
                    if "category.view" in book_permissions
                    else []
                )
                if "transaction.create" in book_permissions:
                    opts = "".join(
                        '<option value="'
                        + escape(category.id)
                        + '">'
                        + escape(category.name)
                        + "</option>"
                        for category in categories
                    )
                    record_form = (
                        '<form method="post" action="/books/'
                        + escape(book.id)
                        + '/transactions" class="modal-form entry-form">'
                        + csrf_html
                        + '<input type="hidden" name="client_operation_id" value="'
                        + uuid4().hex
                        + '"><div class="modal-form-grid"><label>Activity type<select name="transaction_kind"><option value="SALE">Sale</option><option value="PURCHASE">Purchase</option><option value="EXPENSE">Expense</option></select></label><label>Description<input name="description" autocomplete="off" placeholder="What was this for?" required maxlength="200"></label><label>Total <span class="field-currency">(&#8358;)</span><input name="amount" inputmode="decimal" placeholder="0.00" required></label><label>Quantity <span class="optional-label">Optional</span><input name="quantity" inputmode="decimal" placeholder="e.g. 2.5"></label><label>Unit price <span class="field-currency">(&#8358;)</span><input name="unit_price" inputmode="decimal" placeholder="Optional"></label><label>Paid now <span class="optional-label">Optional &#183; leave blank for full payment</span><input name="paid_now" inputmode="decimal" placeholder="Same as total"></label><label>Due date <span class="optional-label">Optional &#183; for unpaid sale or purchase</span><input type="date" name="due_date"></label><label>Date<input type="date" name="transaction_date" value="'
                        + business_today().isoformat()
                        + '" required></label><label>Category<select name="category_id"><option value="">No category</option>'
                        + opts
                        + '</select></label><label class="modal-form-wide">Note <span class="optional-label">Optional</span><textarea name="remark" rows="2" placeholder="Add a detail to remember"></textarea></label></div><div class="modal-form-actions"><button class="secondary-button" type="button" data-bs-dismiss="modal">Cancel</button><button class="primary-button" type="submit">Save activity <span aria-hidden="true">&#8594;</span></button></div></form>'
                    )
                    parts.append(
                        '<section class="entry-panel" id="record"><div class="entry-panel-copy"><span class="summary-icon" aria-hidden="true">&#43;</span><span><b>Record cash activity</b><small>Add money received or paid</small></span></div><button class="primary-button" type="button" data-bs-toggle="modal" data-bs-target="#record-activity-modal">Record activity</button></section>'
                    )
                    modal_markup.append(
                        to_xml(
                            Modal(
                                NotStr(record_form),
                                modal_id="record-activity-modal",
                                title="Record cash activity",
                                centered=True,
                                scrollable=True,
                                fullscreen="sm-down",
                                focus_trap=True,
                                autofocus_selector='input[name="description"]',
                                cls="jr-branded-modal",
                                dialog_cls="jr-modal-dialog",
                                content_cls="jr-modal-content",
                                header_cls="jr-modal-header",
                                body_cls="jr-modal-body",
                            )
                        )
                    )
                    modal_ids.add("record-activity-modal")
                date_from_text = request.query_params.get("date_from", "").strip()
                date_to_text = request.query_params.get("date_to", "").strip()
                date_from = None
                date_to = None
                filter_error = False
                try:
                    date_from = date.fromisoformat(date_from_text) if date_from_text else None
                    date_to = date.fromisoformat(date_to_text) if date_to_text else None
                except ValueError:
                    filter_error = True
                if date_from and date_to and date_from > date_to:
                    filter_error = True
                rows = (
                    list_transactions(db, user, book.id, date_from, date_to)
                    if not filter_error and "transaction.view" in book_permissions
                    else []
                )
                parts.append(
                    '<section id="activity" class="activity-panel"><div class="section-heading"><div><p class="eyebrow">LEDGER</p><h2>Recent activity</h2></div><span class="count-chip">'
                    + str(len(rows))
                    + (" entries" if len(rows) != 1 else " entry")
                    + "</span></div>"
                )
                parts.append(
                    '<form class="ledger-filters" method="get" action="/workspace#activity"><label>From date<input type="date" name="date_from" value="'
                    + escape(date_from.isoformat() if date_from else "")
                    + '"></label><label>To date<input type="date" name="date_to" value="'
                    + escape(date_to.isoformat() if date_to else "")
                    + '"></label><button class="secondary-button" type="submit">Filter</button>'
                    + (
                        '<a class="filter-clear" href="/workspace#activity">Clear</a>'
                        if date_from_text or date_to_text
                        else ""
                    )
                    + "</form>"
                )
                if filter_error:
                    parts.append(
                        '<p class="filter-error" role="alert">Enter valid dates and make sure the start date is not after the end date.</p>'
                    )
                if rows:
                    reversed_ids = reversed_transaction_ids(
                        db,
                        book.id,
                        {row.id for row in rows if row.reversal_of_transaction_id is None},
                    )

                    def reversal_control(row: LedgerTransaction) -> str:
                        if row.transaction_kind == "OPENING_BALANCE" or row.reversal_of_transaction_id:
                            return ""
                        if "transaction.reverse" not in book_permissions:
                            if "transaction.request_change" not in book_permissions:
                                return ""
                            return (
                                '<details class="reverse-control"><summary>Request correction</summary><form method="post" action="/transactions/'
                                + escape(row.id)
                                + '/change-requests">'
                                + csrf_html
                                + '<label>Request<select name="action"><option value="TRANSACTION_UPDATE">Update description</option><option value="TRANSACTION_REVERSE">Reverse entry</option></select></label><label>New description<input name="description" maxlength="200" placeholder="Only used for description updates"></label><label>Reason<textarea name="reason" rows="2" maxlength="500" required></textarea></label><button class="secondary-button" type="submit">Send for approval</button></form></details>'
                            )
                        if row.id in reversed_ids:
                            return '<span class="reversed-chip">Reversed</span>'
                        return (
                            '<details class="reverse-control"><summary>Reverse</summary><form method="post" action="/transactions/'
                            + escape(row.id)
                            + '/reverse">'
                            + csrf_html
                            + '<input type="hidden" name="client_operation_id" value="'
                            + uuid4().hex
                            + '"><label>Effective date<input type="date" name="transaction_date" value="'
                            + business_today().isoformat()
                            + '" required></label><label>Reason<textarea name="reason" rows="2" maxlength="500" required placeholder="Why does this entry need correction?"></textarea></label><button class="secondary-button" type="submit">Confirm reversal</button></form></details>'
                        )

                    parts.append('<div class="mobile-ledger" aria-label="Recent cash activity">')
                    for row in rows:
                        is_inflow = (row.transaction_kind in {"SALE", "OPENING_BALANCE"}) != bool(
                            row.reversal_of_transaction_id
                        )
                        sign = "+" if is_inflow else "−"
                        parts.append(
                            '<article class="ledger-card"><span class="ledger-icon '
                            + ("is-inflow" if is_inflow else "is-outflow")
                            + '" aria-hidden="true">'
                            + ("↙" if is_inflow else "↗")
                            + '</span><div class="ledger-description"><strong>'
                            + escape(row.description)
                            + "</strong><span>"
                            + escape(
                                {
                                    "OPENING_BALANCE": "Opening balance",
                                    "SALE": "Sale",
                                    "PURCHASE": "Purchase",
                                    "EXPENSE": "Expense",
                                }.get(row.transaction_kind, row.transaction_kind.title())
                            )
                            + (" · Reversal" if row.reversal_of_transaction_id else "")
                            + " · "
                            + row.transaction_date.strftime("%d %b %Y")
                            + '</span></div><div class="ledger-amount '
                            + ("amount-in" if is_inflow else "amount-out")
                            + '"><strong>'
                            + sign
                            + escape(format_naira_amount(row.amount_minor))
                            + "</strong><small>"
                            + ("Money in" if is_inflow else "Money out")
                            + "</small></div></article>"
                            + reversal_control(row)
                        )
                    parts.append(
                        '</div><div class="desktop-ledger"><table><thead><tr><th scope="col">Date</th><th scope="col">Activity</th><th scope="col">Description</th><th scope="col">Amount</th><th scope="col">Correction</th></tr></thead><tbody>'
                    )
                    for row in rows:
                        is_inflow = (row.transaction_kind in {"SALE", "OPENING_BALANCE"}) != bool(
                            row.reversal_of_transaction_id
                        )
                        parts.append(
                            "<tr><td>"
                            + row.transaction_date.strftime("%d %b %Y")
                            + '</td><td><span class="type-pill '
                            + ("is-inflow" if is_inflow else "is-outflow")
                            + '">'
                            + escape(
                                {
                                    "OPENING_BALANCE": "Opening balance",
                                    "SALE": "Sale",
                                    "PURCHASE": "Purchase",
                                    "EXPENSE": "Expense",
                                }.get(row.transaction_kind, row.transaction_kind.title())
                            )
                            + (" · Reversal" if row.reversal_of_transaction_id else "")
                            + '</span></td><td class="description-cell">'
                            + escape(row.description)
                            + '</td><td class="table-amount '
                            + ("amount-in" if is_inflow else "amount-out")
                            + '">'
                            + ("+" if is_inflow else "−")
                            + escape(format_naira_amount(row.amount_minor))
                            + "</td><td>"
                            + reversal_control(row)
                            + "</td></tr>"
                        )
                    parts.append("</tbody></table></div>")
                elif "transaction.view" not in book_permissions:
                    parts.append(
                        '<div class="ledger-empty"><h3>Activity is hidden</h3><p>Your access does not include transaction history.</p></div>'
                    )
                elif date_from_text or date_to_text:
                    parts.append(
                        '<div class="ledger-empty"><h3>No activity in this date range</h3><p>Try a wider date range or clear the filters.</p><a href="/workspace#activity">Clear date filters</a></div>'
                    )
                else:
                    parts.append(
                        '<div class="ledger-empty"><span class="empty-icon" aria-hidden="true">↗</span><h3>No activity yet</h3><p>Your entries will appear here after the first sale, purchase or expense.</p><a href="#record">Record the first activity</a></div>'
                    )
                parts.append("</section></section>")
                if "credit.view" in book_permissions:
                    obligations = list_credit_obligations(db, user, book.id)
                    obligation_origins = {
                        row.id: row
                        for row in db.scalars(
                            select(LedgerTransaction).where(
                                LedgerTransaction.id.in_(
                                    {item.originating_transaction_id for item, _ in obligations}
                                )
                            )
                        )
                    } if obligations else {}
                    settlements_by_obligation = list_book_obligation_settlements(
                        db, user, book.id
                    )
                    parts.append(
                        '<section id="credit" class="credit-panel"><div class="section-heading"><div><p class="eyebrow">CREDIT</p><h2>Amounts to collect or pay</h2></div><span class="count-chip">'
                        + str(sum(outstanding > 0 for _, outstanding in obligations))
                        + " open</span></div>"
                    )
                    if not obligations:
                        parts.append(
                            '<div class="ledger-empty"><h3>No credit balances</h3><p>Unpaid sale or purchase amounts will appear here.</p></div>'
                        )
                    for obligation, outstanding in obligations:
                        origin = obligation_origins.get(obligation.originating_transaction_id)
                        title = (
                            "Customer owes"
                            if obligation.direction == "CUSTOMER_OWES_BUSINESS"
                            else "Due to supplier"
                        )
                        parts.append(
                            '<article class="obligation-card"><div class="obligation-heading"><div><p class="eyebrow">'
                            + title
                            + "</p><h3>"
                            + escape(origin.description if origin else "Credit transaction")
                            + "</h3><p>Original "
                            + escape(format_naira_amount(obligation.original_amount_minor))
                            + (
                                " · Due " + obligation.due_date.strftime("%d %b %Y")
                                if obligation.due_date
                                else ""
                            )
                            + '</p></div><div class="obligation-balance"><span>Outstanding</span><strong>'
                            + escape(format_naira_amount(outstanding))
                            + "</strong></div></div>"
                        )
                        if outstanding > 0 and "settlement.create" in book_permissions:
                            settlement_modal_id = f"settlement-{obligation.id}"
                            settlement_form = (
                                '<form class="modal-form" method="post" action="/obligations/'
                                + escape(obligation.id)
                                + '/settlements">'
                                + csrf_html
                                + '<input type="hidden" name="client_operation_id" value="'
                                + uuid4().hex
                                + '"><div class="modal-form-grid"><label>Payment received/paid <span class="field-currency">(&#8358;)</span><input name="amount" inputmode="decimal" placeholder="0.00" required></label><label>Date<input type="date" name="settlement_date" value="'
                                + business_today().isoformat()
                                + '"></label><label>Method <span class="optional-label">Optional</span><input name="payment_method" placeholder="Cash, transfer..."></label><label>Note <span class="optional-label">Optional</span><input name="remark" maxlength="500"></label></div><div class="modal-form-actions"><button class="secondary-button" type="button" data-bs-dismiss="modal">Cancel</button><button class="primary-button" type="submit">Record payment</button></div></form>'
                            )
                            parts.append(
                                '<button class="setup-action settlement-trigger" type="button" data-bs-toggle="modal" data-bs-target="#'
                                + settlement_modal_id
                                + '">Record payment</button>'
                            )
                            modal_markup.append(
                                to_xml(
                                    Modal(
                                        NotStr(settlement_form),
                                        modal_id=settlement_modal_id,
                                        title="Record a payment",
                                        centered=True,
                                        fullscreen="sm-down",
                                        focus_trap=True,
                                        autofocus_selector='input[name="amount"]',
                                        cls="jr-branded-modal",
                                        dialog_cls="jr-modal-dialog",
                                        content_cls="jr-modal-content",
                                        header_cls="jr-modal-header",
                                        body_cls="jr-modal-body",
                                    )
                                )
                            )
                            modal_ids.add(settlement_modal_id)
                        settlements = settlements_by_obligation.get(obligation.id, [])
                        reversed_ids = {
                            item.reversal_of_settlement_id
                            for item in settlements
                            if item.reversal_of_settlement_id
                        }
                        if settlements:
                            parts.append('<div class="settlement-history"><h4>Payments</h4>')
                            for settlement in settlements:
                                if settlement.reversal_of_settlement_id:
                                    action = '<span class="reversed-chip">Reversal</span>'
                                elif settlement.id in reversed_ids:
                                    action = '<span class="reversed-chip">Reversed</span>'
                                elif "settlement.reverse" in book_permissions:
                                    action = (
                                        '<details class="reverse-control"><summary>Reverse</summary><form method="post" action="/settlements/'
                                        + escape(settlement.id)
                                        + '/reverse">'
                                        + csrf_html
                                        + '<input type="hidden" name="client_operation_id" value="'
                                        + uuid4().hex
                                        + '"><label>Effective date<input type="date" name="settlement_date" value="'
                                        + business_today().isoformat()
                                        + '" required></label><label>Reason<textarea name="reason" rows="2" maxlength="500" required></textarea></label><button class="secondary-button" type="submit">Confirm reversal</button></form></details>'
                                    )
                                else:
                                    action = ""
                                parts.append(
                                    '<div class="settlement-row"><span>'
                                    + settlement.settlement_date.strftime("%d %b %Y")
                                    + " · "
                                    + escape(settlement.payment_method or "Payment")
                                    + "</span><strong>"
                                    + escape(format_naira_amount(settlement.amount_minor))
                                    + "</strong>"
                                    + action
                                    + "</div>"
                                )
                            parts.append("</div>")
                        parts.append("</article>")
                    parts.append("</section>")
            elif businesses:
                parts.append(
                    '<section class="empty-state book-empty"><span class="empty-icon" aria-hidden="true">▤</span><p class="eyebrow">CHOOSE A CASHBOOK</p><h2>Your cash desk is ready</h2><p>Select an existing book or set up a new one to start recording activity.</p><a class="primary-link" href="#manage">Choose a cashbook</a></section>'
                )

            business_form = (
                '<form method="post" action="/businesses" class="modal-form">'
                + csrf_html
                + '<label>Business name<input name="name" placeholder="e.g. Jhonreal Stores" required minlength="2" maxlength="160"></label><div class="modal-form-actions"><button class="secondary-button" type="button" data-bs-dismiss="modal">Cancel</button><button class="primary-button" type="submit">Create business</button></div></form>'
            )
            parts.append(
                '<section id="manage" class="manage-section"><div class="section-heading"><div><p class="eyebrow">SETUP & ACCESS</p><h2>Manage your books</h2></div><button class="setup-action" type="button" data-bs-toggle="modal" data-bs-target="#add-business-modal"><span aria-hidden="true">&#43;</span> Add business</button></div>'
            )
            modal_markup.append(
                to_xml(
                    Modal(
                        NotStr(business_form),
                        modal_id="add-business-modal",
                        title="Add a business",
                        centered=True,
                        fullscreen="sm-down",
                        focus_trap=True,
                        autofocus_selector='input[name="name"]',
                        cls="jr-branded-modal",
                        dialog_cls="jr-modal-dialog",
                        content_cls="jr-modal-content",
                        header_cls="jr-modal-header",
                        body_cls="jr-modal-body",
                    )
                )
            )
            for business in businesses:
                business_membership = require_active_membership(db, user, business.id)
                books = list_books(db, user, business.id)
                parts.append(
                    '<article class="business-row"><div class="business-avatar" aria-hidden="true">'
                    + escape(business.name[:1].upper())
                    + '</div><div class="business-info"><h3>'
                    + escape(business.name)
                    + "</h3><p>"
                    + escape(business_membership.membership_type.title())
                    + ' <span aria-hidden="true">·</span> '
                    + escape(business.currency_code)
                    + '</p><div class="book-options">'
                )
                for item in books:
                    selected = request.session.get("selected_book_id") == item.id
                    parts.append(
                        '<form class="book-option-form" method="post" action="/books/'
                        + escape(item.id)
                        + '/select">'
                        + csrf_html
                        + '<button class="book-option'
                        + (" is-selected" if selected else "")
                        + '" type="submit"><span>'
                        + escape(item.name)
                        + "</span>"
                        + (
                            '<span class="selected-check" aria-label="Selected">✓</span>'
                            if selected
                            else ""
                        )
                        + "</button></form>"
                    )
                if not books:
                    parts.append('<p class="no-books">No cashbooks yet.</p>')
                if business_membership.membership_type == "OWNER":
                    book_form_id = f"add-book-{business.id}"
                    category_form_id = f"add-category-{business.id}"
                    book_form = (
                        '<form method="post" action="/businesses/'
                        + escape(business.id)
                        + '/books" class="modal-form">'
                        + csrf_html
                        + '<div class="modal-form-grid"><label>Cashbook name<input name="name" placeholder="e.g. Main Till" required maxlength="120"></label><label>Opening cash <span class="optional-label">Optional &#183; &#8358;</span><input name="opening_balance" inputmode="decimal" placeholder="0.00"></label><label class="modal-form-wide">Opening balance date<input type="date" name="opening_balance_date" value="'
                        + business_today().isoformat()
                        + '"></label></div><div class="modal-form-actions"><button class="secondary-button" type="button" data-bs-dismiss="modal">Cancel</button><button class="primary-button" type="submit">Add cashbook</button></div></form>'
                    )
                    category_form = (
                        '<form method="post" action="/businesses/'
                        + escape(business.id)
                        + '/categories" class="modal-form">'
                        + csrf_html
                        + '<label>Category name<input name="name" placeholder="e.g. Transport" required minlength="2" maxlength="80"></label><div class="modal-form-actions"><button class="secondary-button" type="button" data-bs-dismiss="modal">Cancel</button><button class="primary-button" type="submit">Add category</button></div></form>'
                    )
                    parts.append(
                        '<div class="business-tools"><button class="setup-action setup-action-small" type="button" data-bs-toggle="modal" data-bs-target="#'
                        + book_form_id
                        + '">Add cashbook</button><button class="setup-action setup-action-small" type="button" data-bs-toggle="modal" data-bs-target="#'
                        + category_form_id
                        + '">Add category</button><a class="setup-action setup-action-small" href="/businesses/'
                        + escape(business.id)
                        + '/access">Manage access</a></div>'
                    )
                    for modal_id, modal_title, form_markup, selector in (
                        (book_form_id, "Add a cashbook", book_form, 'input[name="name"]'),
                        (category_form_id, "Add a category", category_form, 'input[name="name"]'),
                    ):
                        modal_markup.append(
                            to_xml(
                                Modal(
                                    NotStr(form_markup),
                                    modal_id=modal_id,
                                    title=modal_title,
                                    centered=True,
                                    fullscreen="sm-down",
                                    focus_trap=True,
                                    autofocus_selector=selector,
                                    cls="jr-branded-modal",
                                    dialog_cls="jr-modal-dialog",
                                    content_cls="jr-modal-content",
                                    header_cls="jr-modal-header",
                                    body_cls="jr-modal-body",
                                )
                            )
                        )
                        modal_ids.add(modal_id)
                parts.append("</div></div></article>")
            parts.append(
                '</section></main><nav class="mobile-nav" aria-label="Main navigation"><a class="is-current" href="#overview"><span aria-hidden="true">◫</span>Overview</a><a href="#activity"><span aria-hidden="true">↗</span>Activity</a><a href="#manage"><span aria-hidden="true">▦</span>Books</a></nav></div></div>'
            )
            parts.extend(modal_markup)
            open_modal_id = request.query_params.get("modal", "")
            if open_modal_id in modal_ids:
                parts.append(
                    '<script>document.addEventListener("DOMContentLoaded",function(){document.querySelector(\'[data-bs-target="#'
                    + escape(open_modal_id)
                    + "\"]')?.click()});</script>"
                )
            return page("Workspace", "".join(parts))

    @ui.post("/businesses")
    async def business_submit(request: Request):
        form = await request.form()
        validate_csrf_token(request, str(form.get("csrf_token", "")))
        with session_factory() as db:
            user = current_user(request, db)
            if user:
                try:
                    create_business(db, user, str(form.get("name", "")))
                except DomainError as exc:
                    request.session["workspace_error"] = str(exc)
                    return RedirectResponse(
                        "/workspace?modal=add-business-modal#manage", status_code=303
                    )
        return RedirectResponse("/workspace", status_code=303)

    @ui.post("/businesses/{business_id}/books")
    async def book_submit(request: Request, business_id: str):
        form = await request.form()
        validate_csrf_token(request, str(form.get("csrf_token", "")))
        with session_factory() as db:
            user = current_user(request, db)
            if user:
                try:
                    opening_text = str(form.get("opening_balance", "")).strip()
                    opening_balance = parse_naira_amount(opening_text) if opening_text else None
                    opening_date_text = str(form.get("opening_balance_date", "")).strip()
                    book = create_book(
                        db,
                        user,
                        business_id,
                        str(form.get("name", "")),
                        opening_balance,
                        date.fromisoformat(opening_date_text)
                        if opening_balance is not None and opening_date_text
                        else None,
                    )
                    request.session["selected_book_id"] = book.id
                except (DomainError, ValueError, InvalidOperation) as exc:
                    request.session["workspace_error"] = str(exc)
                    return RedirectResponse(
                        f"/workspace?modal=add-book-{business_id}#manage", status_code=303
                    )
        return RedirectResponse("/workspace", status_code=303)

    @ui.post("/businesses/{business_id}/categories")
    async def category_submit(request: Request, business_id: str):
        form = await request.form()
        validate_csrf_token(request, str(form.get("csrf_token", "")))
        with session_factory() as db:
            user = current_user(request, db)
            if user:
                try:
                    create_category(db, user, business_id, str(form.get("name", "")))
                except (AlreadyExists, DomainError) as exc:
                    request.session["workspace_error"] = str(exc)
                    return RedirectResponse(
                        f"/workspace?modal=add-category-{business_id}#manage", status_code=303
                    )
        return RedirectResponse("/workspace", status_code=303)

    @ui.post("/books/{book_id}/select")
    async def select_book(request: Request, book_id: str):
        form = await request.form()
        validate_csrf_token(request, str(form.get("csrf_token", "")))
        with session_factory() as db:
            user = current_user(request, db)
            if user:
                try:
                    get_book_membership(db, user, book_id)
                    request.session["selected_book_id"] = book_id
                except DomainError:
                    request.session.pop("selected_book_id", None)
        return RedirectResponse("/workspace", status_code=303)

    @ui.post("/books/{book_id}/transactions")
    async def transaction_submit(request: Request, book_id: str):
        form = await request.form()
        validate_csrf_token(request, str(form.get("csrf_token", "")))
        with session_factory() as db:
            user = current_user(request, db)
            if user:
                try:
                    cat = str(form.get("category_id", "")).strip()
                    paid_now_text = str(form.get("paid_now", "")).strip()
                    quantity_text = str(form.get("quantity", "")).strip()
                    unit_price_text = str(form.get("unit_price", "")).strip()
                    due_date_text = str(form.get("due_date", "")).strip()
                    create_cash_transaction(
                        db,
                        user,
                        book_id,
                        str(form.get("client_operation_id", "")),
                        str(form.get("transaction_kind", "")),
                        str(form.get("description", "")),
                        parse_naira_amount(str(form.get("amount", ""))),
                        date.fromisoformat(str(form.get("transaction_date", ""))),
                        cat or None,
                        quantity=Decimal(quantity_text) if quantity_text else None,
                        unit_price_minor=(
                            parse_naira_amount(unit_price_text) if unit_price_text else None
                        ),
                        remark=str(form.get("remark", "")) or None,
                        paid_now_minor=(
                            parse_naira_amount(paid_now_text) if paid_now_text else None
                        ),
                        due_date=(date.fromisoformat(due_date_text) if due_date_text else None),
                    )
                    request.session["selected_book_id"] = book_id
                except (DomainError, ValueError, InvalidOperation) as exc:
                    request.session["workspace_error"] = str(exc)
                    return RedirectResponse(
                        "/workspace?modal=record-activity-modal#record", status_code=303
                    )
        return RedirectResponse("/workspace?notice=transaction-recorded#activity", status_code=303)

    @ui.post("/obligations/{obligation_id}/settlements")
    async def settlement_submit(request: Request, obligation_id: str):
        form = await request.form()
        validate_csrf_token(request, str(form.get("csrf_token", "")))
        with session_factory() as db:
            user = current_user(request, db)
            if user:
                try:
                    settlement_date_text = str(form.get("settlement_date", "")).strip()
                    settlement, _ = create_settlement(
                        db,
                        user,
                        obligation_id,
                        str(form.get("client_operation_id", "")),
                        parse_naira_amount(str(form.get("amount", ""))),
                        date.fromisoformat(settlement_date_text)
                        if settlement_date_text
                        else business_today(),
                        str(form.get("payment_method", "")) or None,
                        str(form.get("remark", "")) or None,
                    )
                    request.session["selected_book_id"] = settlement.book_id
                    return RedirectResponse(
                        "/workspace?notice=settlement-recorded#credit", status_code=303
                    )
                except (DomainError, ValueError) as exc:
                    return page(
                        "Payment not recorded",
                        '<h1>Payment not recorded</h1><p role="alert">'
                        + escape(str(exc))
                        + '</p><a href="/workspace#credit">Return to cashbook</a>',
                        422,
                    )
        return RedirectResponse("/login", status_code=303)

    @ui.post("/settlements/{settlement_id}/reverse")
    async def settlement_reverse_submit(request: Request, settlement_id: str):
        form = await request.form()
        validate_csrf_token(request, str(form.get("csrf_token", "")))
        with session_factory() as db:
            user = current_user(request, db)
            if user:
                try:
                    reversal, _ = reverse_settlement(
                        db,
                        user,
                        settlement_id,
                        str(form.get("client_operation_id", "")),
                        date.fromisoformat(str(form.get("settlement_date", ""))),
                        str(form.get("reason", "")),
                    )
                    request.session["selected_book_id"] = reversal.book_id
                    return RedirectResponse(
                        "/workspace?notice=settlement-reversed#credit", status_code=303
                    )
                except (DomainError, ValueError) as exc:
                    return page(
                        "Payment reversal not recorded",
                        '<h1>Payment reversal not recorded</h1><p role="alert">'
                        + escape(str(exc))
                        + '</p><a href="/workspace#credit">Return to cashbook</a>',
                        422,
                    )
        return RedirectResponse("/login", status_code=303)

    @ui.post("/transactions/{transaction_id}/reverse")
    async def transaction_reverse_submit(request: Request, transaction_id: str):
        form = await request.form()
        validate_csrf_token(request, str(form.get("csrf_token", "")))
        with session_factory() as db:
            user = current_user(request, db)
            if user:
                try:
                    row, _ = reverse_cash_transaction(
                        db,
                        user,
                        transaction_id,
                        str(form.get("client_operation_id", "")),
                        date.fromisoformat(str(form.get("transaction_date", ""))),
                        str(form.get("reason", "")),
                    )
                    request.session["selected_book_id"] = row.book_id
                    return RedirectResponse("/workspace?notice=reversal-recorded", status_code=303)
                except (DomainError, ValueError) as exc:
                    return page(
                        "Reversal not recorded",
                        '<h1>Reversal not recorded</h1><p role="alert">'
                        + escape(str(exc))
                        + '</p><a href="/workspace">Return to cashbook</a>',
                        422,
                    )
        return RedirectResponse("/login", status_code=303)

    @ui.get("/businesses/{business_id}/access")
    def business_access_page(request: Request, business_id: str):
        with session_factory() as db:
            user = current_user(request, db)
            if user is None:
                return RedirectResponse("/login", status_code=303)
            try:
                members = list_business_members(db, user, business_id)
                approvals = list_approval_requests(db, user, business_id)
            except DomainError as exc:
                return page("Access unavailable", '<h1>Access unavailable</h1><p role="alert">' + escape(str(exc)) + '</p><a href="/workspace">Back to workspace</a>', 403)
            business = db.get(Business, business_id)
            books = list_books(db, user, business_id)
            if business is None:
                return RedirectResponse("/workspace", status_code=303)

            html = [
                '<section class="cashbook-auth-card access-page"><a href="/workspace">← Workspace</a><p class="eyebrow">TEAM & CONTROL</p><h1>Access and approvals</h1><p>Manage who can work in ' + escape(business.name) + ' and review requested corrections.</p>'
            ]
            invitation_token = request.session.pop("created_invitation_token", None)
            if invitation_token:
                invite_path = "/invitations/accept#" + str(invitation_token)
                html.append('<div class="action-notice" role="status"><strong>Invitation created.</strong> Copy this one-use link and share it with the invited person: <code>' + escape(invite_path) + '</code></div>')
            access_error = request.session.pop("access_error", None)
            if access_error:
                html.append('<p class="action-error" role="alert">' + escape(str(access_error)) + '</p>')
            if request.query_params.get("notice") == "approval-updated":
                html.append('<p class="action-notice" role="status">Approval decision saved. The ledger and audit history were updated.</p>')

            html.append('<section><h2>Invite a teammate</h2><p>The person must already have an account. There is no email delivery configured, so copy the link after creating it.</p><form method="post" action="/businesses/' + escape(business_id) + '/access/invite" class="modal-form">' + csrf(request) + '<label>Account email<input type="email" name="email" required maxlength="254"></label><label>Role<select name="membership_type"><option value="REPRESENTATIVE">Representative</option><option value="PARTNER">Partner</option></select></label><fieldset><legend>Partner permissions</legend>')
            for code in sorted(PERMISSION_CODES):
                if code in {"business.view", "business.update", "member.invite", "member.manage"}:
                    continue
                checked = ' checked' if code in {"book.view", "category.view", "transaction.create", "transaction.view", "transaction.request_change"} else ""
                html.append('<label class="permission-choice" style="display:flex;align-items:center;gap:.55rem"><input type="checkbox" name="permission_codes" value="' + escape(code) + '" style="appearance:auto;width:1.1rem;height:1.1rem;min-height:1.1rem;padding:0;margin:0;flex:0 0 1.1rem;accent-color:#176b53"' + checked + '> ' + escape(code) + '</label>')
            html.append('</fieldset><button class="primary-button" type="submit">Create invitation</button></form></section><section><h2>Active members</h2>')
            for membership, member, permissions in members:
                html.append('<article class="business-row"><div class="business-info"><h3>' + escape(member.full_name) + '</h3><p>' + escape(member.email_normalized or member.phone_e164 or "") + ' · ' + escape(membership.membership_type.title()) + '</p>')
                if membership.membership_type != "OWNER":
                    html.append('<details><summary>Configure permissions</summary><form method="post" action="/businesses/' + escape(business_id) + '/access/' + escape(membership.id) + '/permissions">' + csrf(request) + '<label>Cashbook scope<select name="book_id"><option value="">All books</option>')
                    for book in books:
                        html.append('<option value="' + escape(book.id) + '">' + escape(book.name) + '</option>')
                    html.append('</select></label><fieldset><legend>Allowed actions</legend>')
                    for code in sorted(PERMISSION_CODES):
                        if code in {"business.view", "business.update", "member.invite", "member.manage"}:
                            continue
                        checked = ' checked' if code in permissions else ""
                        html.append('<label class="permission-choice" style="display:flex;align-items:center;gap:.55rem"><input type="checkbox" name="permission_codes" value="' + escape(code) + '" style="appearance:auto;width:1.1rem;height:1.1rem;min-height:1.1rem;padding:0;margin:0;flex:0 0 1.1rem;accent-color:#176b53"' + checked + '> ' + escape(code) + '</label>')
                    html.append('</fieldset><button class="secondary-button" type="submit">Save permissions</button></form><form method="post" action="/businesses/' + escape(business_id) + '/access/' + escape(membership.id) + '/revoke">' + csrf(request) + '<button class="secondary-button" type="submit">Revoke access</button></form></details>')
                else:
                    html.append('<p>Original owner · protected from removal</p>')
                html.append('</div></article>')

            html.append('</section><section><h2>Pending corrections</h2>')
            if not approvals:
                html.append('<p>No pending correction requests.</p>')
            for approval in approvals:
                requester = db.get(User, approval.requester_user_id)
                html.append('<article class="business-row"><div class="business-info"><h3>' + escape(approval.action.replace("_", " ").title()) + '</h3><p>' + escape(requester.full_name if requester else "Former user") + ' · ' + escape(approval.reason) + '</p><p>Proposed: ' + escape(str(approval.proposed_changes)) + '</p><form method="post" action="/approvals/' + escape(approval.id) + '/decision">' + csrf(request) + '<label>Decision note<input name="decision_note" maxlength="500"></label><button class="primary-button" name="decision" value="APPROVE">Approve</button> <button class="secondary-button" name="decision" value="REJECT">Reject</button></form></div></article>')
            html.append('</section></section>')
            return page("Access and approvals", "".join(html))

    @ui.post("/businesses/{business_id}/access/invite")
    async def business_invite_submit(request: Request, business_id: str):
        form = await request.form()
        validate_csrf_token(request, str(form.get("csrf_token", "")))
        with session_factory() as db:
            user = current_user(request, db)
            if user is None:
                return RedirectResponse("/login", status_code=303)
            try:
                _, token = create_member_invitation(db, user, business_id, str(form.get("email", "")), str(form.get("membership_type", "")), set(str(code) for code in form.getlist("permission_codes")))
                request.session["created_invitation_token"] = token
            except DomainError as exc:
                request.session["access_error"] = str(exc)
        return RedirectResponse(f"/businesses/{business_id}/access#invite", status_code=303)

    @ui.post("/businesses/{business_id}/access/{membership_id}/permissions")
    async def member_permissions_submit(request: Request, business_id: str, membership_id: str):
        form = await request.form()
        validate_csrf_token(request, str(form.get("csrf_token", "")))
        with session_factory() as db:
            user = current_user(request, db)
            if user is None:
                return RedirectResponse("/login", status_code=303)
            try:
                set_member_permissions(db, user, business_id, membership_id, set(str(code) for code in form.getlist("permission_codes")), str(form.get("book_id", "")) or None)
            except DomainError as exc:
                request.session["access_error"] = str(exc)
        return RedirectResponse(f"/businesses/{business_id}/access", status_code=303)

    @ui.post("/businesses/{business_id}/access/{membership_id}/revoke")
    async def member_revoke_submit(request: Request, business_id: str, membership_id: str):
        form = await request.form()
        validate_csrf_token(request, str(form.get("csrf_token", "")))
        with session_factory() as db:
            user = current_user(request, db)
            if user is None:
                return RedirectResponse("/login", status_code=303)
            try:
                revoke_business_member(db, user, business_id, membership_id)
            except DomainError as exc:
                request.session["access_error"] = str(exc)
        return RedirectResponse(f"/businesses/{business_id}/access", status_code=303)

    @ui.get("/invitations/accept")
    def invitation_accept_page(request: Request):
        html = '<section class="cashbook-auth-card"><a href="/workspace">← Workspace</a><h1>Accept a business invitation</h1><p>Sign in with the email address the owner invited, then paste the one-use invitation token.</p><form method="post" action="/invitations/accept">' + csrf(request) + '<label>Invitation token<input id="invitation-token" name="invitation_token" required autocomplete="off"></label><button class="primary-button" type="submit">Accept invitation</button></form><script>const token=location.hash.slice(1);if(token){document.getElementById("invitation-token").value=token;history.replaceState(null,"",location.pathname)}</script></section>'
        return page("Accept invitation", html)

    @ui.post("/invitations/accept")
    async def invitation_accept_submit(request: Request):
        form = await request.form()
        validate_csrf_token(request, str(form.get("csrf_token", "")))
        with session_factory() as db:
            user = current_user(request, db)
            if user is None:
                return RedirectResponse("/login", status_code=303)
            try:
                membership = accept_member_invitation(db, user, str(form.get("invitation_token", "")))
                request.session["selected_business_id"] = membership.business_id
                return RedirectResponse("/workspace?notice=invitation-accepted", status_code=303)
            except DomainError as exc:
                return page("Invitation not accepted", '<section class="cashbook-auth-card"><h1>Invitation not accepted</h1><p role="alert">' + escape(str(exc)) + '</p><a href="/invitations/accept">Try again</a></section>', 422)

    @ui.post("/transactions/{transaction_id}/change-requests")
    async def transaction_change_request_submit(request: Request, transaction_id: str):
        form = await request.form()
        validate_csrf_token(request, str(form.get("csrf_token", "")))
        action = str(form.get("action", ""))
        description = str(form.get("description", "")).strip()
        proposed_changes = {"description": description} if action == "TRANSACTION_UPDATE" else {}
        with session_factory() as db:
            user = current_user(request, db)
            if user is None:
                return RedirectResponse("/login", status_code=303)
            try:
                approval = request_transaction_change(db, user, transaction_id, action, proposed_changes, str(form.get("reason", "")))
                request.session["selected_book_id"] = approval.book_id
                return RedirectResponse("/workspace?notice=change-requested#activity", status_code=303)
            except DomainError as exc:
                return page("Correction request not sent", '<section class="cashbook-auth-card"><h1>Correction request not sent</h1><p role="alert">' + escape(str(exc)) + '</p><a href="/workspace#activity">Return to activity</a></section>', 422)

    @ui.post("/approvals/{approval_id}/decision")
    async def approval_decision_submit(request: Request, approval_id: str):
        form = await request.form()
        validate_csrf_token(request, str(form.get("csrf_token", "")))
        with session_factory() as db:
            user = current_user(request, db)
            if user is None:
                return RedirectResponse("/login", status_code=303)
            try:
                approval = decide_approval_request(db, user, approval_id, str(form.get("decision", "")), str(form.get("decision_note", "")) or None)
                return RedirectResponse(f"/businesses/{approval.business_id}/access?notice=approval-updated", status_code=303)
            except DomainError as exc:
                return page("Approval not updated", '<section class="cashbook-auth-card"><h1>Approval not updated</h1><p role="alert">' + escape(str(exc)) + '</p><a href="/workspace">Return to workspace</a></section>', 422)

    return ui
