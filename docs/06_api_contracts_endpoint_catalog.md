**JHONREAL CASHBOOK**

API Contracts & Endpoint Catalog

*Document 06 of 10 \| Backend interface baseline*

Prepared from the client's original brief, prior project discussion and submitted final requirements confirmation (28 December 2026).

# 1. API conventions

Use versioned JSON endpoints under /api/v1 for PWA data operations. FastHTML server-rendered routes may call the same domain services; do not duplicate business rules in route handlers.

Use Pydantic request/response schemas, explicit status codes, pagination, consistent error envelopes and UTC timestamps. Money values should be serialized as integer minor units plus a currency code, or a documented decimal string; never serialize binary floats.

Every mutation that can be retried by an offline client accepts an Idempotency-Key or client_operation_id. Authorization is checked on every request.

# 2. Authentication endpoints

POST /auth/register — create account using email or phone and initiate required verification.

POST /auth/login — authenticate and establish secure session/token.

POST /auth/logout — revoke current session/refresh token.

POST /auth/recovery/request — request SMS or email recovery challenge; response must not reveal whether an account exists.

POST /auth/recovery/confirm — validate challenge and set new password.

POST /auth/verify-contact — verify phone/email challenge.

GET /me — current profile and effective account state; PATCH /me — update allowed profile fields.

# 3. Business, membership and book endpoints

GET/POST /businesses — list accessible businesses / create business.

GET/PATCH /businesses/{business_id} — read/update business subject to permissions.

GET/POST /businesses/{business_id}/books — list/create books, including an optional dated opening-balance ledger event.

GET/PATCH /books/{book_id} — read/update book subject to permission.

POST /businesses/{business_id}/members/invitations — invite partner/representative.

GET /businesses/{business_id}/members — list members visible to caller.

PATCH /businesses/{business_id}/members/{membership_id}/permissions — owner-authorized permission changes.

POST /businesses/{business_id}/members/{membership_id}/revoke — revoke membership.

# 4. Category and transaction endpoints

GET/POST /businesses/{business_id}/categories — list/create business categories.

PATCH /categories/{category_id} — rename/archive subject to permissions.

GET/POST /books/{book_id}/transactions — list/create transactions with type, category, description, quantity, unit, amount, date, remark and payment details. GET accepts inclusive `date_from` and `date_to` filters.

GET /transactions/{transaction_id} — return only fields authorized for the caller; representative response must not leak book totals or restricted financial summaries.

POST /transactions/{transaction_id}/change-requests — submit a proposed edit/delete and reason.

PATCH /transactions/{transaction_id} — direct edit only for a role with explicit permission; otherwise reject and require approval.

POST /transactions/{transaction_id}/reverse — owner-only, idempotently create a linked inverse entry with an effective date and reason. This corrects a mistaken posting; it is not the customer refund/return workflow.

# 5. Credit and settlement endpoints

GET /books/{book_id}/obligations - owner-only list of receivables/payables and derived outstanding/status. Obligations are created atomically by POST /books/{book_id}/transactions when a sale or purchase is not fully paid; the transaction request carries `paid_now_minor` and optional `due_date`.

GET /obligations/{obligation_id}/settlements - owner-only settlement history.

POST /obligations/{obligation_id}/settlements - owner-only, idempotently record a partial or final payment. Reject amounts above the current outstanding amount.

POST /settlements/{settlement_id}/reverse - owner-only, idempotently append one linked compensating settlement and audit event. Reversal increases outstanding and offsets the original cash movement.

The current application exposes obligations through the book obligations route; separate `/receivables` and `/payables` endpoints and partner access are not implemented.

Do not expose aggregate receivables/payables or book balance through representative endpoints.

# 6. Approval, reporting and sync endpoints

GET /businesses/{business_id}/approvals — authorized approvers' inbox.

POST /approvals/{approval_id}/decision — approve/reject with decision note; server revalidates permission and target version.

GET /books/{book_id}/summary — authorized financial summary.

GET /books/{book_id}/reports — inclusive date-filtered report data including ledger detail and category totals; requires book-scoped `report.export`.

GET /books/{book_id}/reports.pdf — on-demand PDF download for authorized users.

POST /sync/push — accept 1 to 100 idempotent offline sale/purchase/expense operations with `queued_at`; response includes per-operation accepted/replayed/rejected status and canonical transaction ID where accepted. Entries over the configured age or with a future capture time are rejected for review.

GET /sync/pull?book_id=...&cursor=...&limit=100 — pull a book-scoped authorized page of ledger transactions. Cursor is opaque, book-bound and advances by server creation time plus row ID; maximum page size is 100.

# 7. Error contract and security

Use stable error codes such as VALIDATION_ERROR, AUTH_REQUIRED, PERMISSION_DENIED, NOT_FOUND, CONFLICT, IDEMPOTENCY_REPLAY, APPROVAL_REQUIRED and RATE_LIMITED.

Do not reveal whether an email or phone belongs to an account in recovery responses.

Use pagination and maximum date-range/row limits for reports. Log request IDs, but never log passwords, recovery tokens or full sensitive payloads.

OpenAPI documentation should be generated from schemas and reviewed against authorization tests.

# 8. Implementation note

Milestone 4 implements member invitation/list/permission/revoke and approval inbox/decision endpoints, plus invitation acceptance and transaction change requests. Milestone 5 implements the report and PDF routes above. Milestone 6 implements offline push/pull, a 30-day default operation-age policy, bounded IndexedDB queue/cache, per-user sign-out cleanup, account-switch protection and local rejection handling. Physical-device acceptance and remote device management are outside the browser-local implementation. Invitations are single-use, valid for seven days, email-bound to an existing account, and delivered manually because no email provider is configured.
