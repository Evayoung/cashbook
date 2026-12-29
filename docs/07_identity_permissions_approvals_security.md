**JHONREAL CASHBOOK**

Identity, Permissions & Approval Security

*Document 07 of 10 \| Authentication and authorization model*

Prepared from the client's original brief, prior project discussion and submitted final requirements confirmation (28 December 2026).

# 1. Identity and recovery

Support account registration using phone number or email. Normalize email and phone values before uniqueness checks; use E.164 format for phone numbers.

Password storage must use a modern adaptive password hash such as Argon2id or bcrypt with appropriate parameters. Never store recoverable plaintext passwords.

Support both SMS and email password recovery as selected by the client. Recovery challenges must be random, short-lived, single-use, rate-limited and stored as hashes. Avoid account enumeration.

Require provider configuration, delivery monitoring and abuse controls. SMS and email are external dependencies with recurring cost and deliverability risks.

# 2. Membership roles

OWNER: full business-level authority, financial visibility, membership management, approval authority and business configuration. The original owner cannot be removed or demoted through ordinary partner permissions.

PARTNER: no implicit unlimited authority. The owner grants explicit permissions. A partner may be given broad permissions comparable to the owner, but sensitive ownership/security operations remain reserved to the original owner unless a later explicit governance decision says otherwise.

REPRESENTATIVE: default permission to create permitted day-to-day records. No overall balance, financial summary, report or receivables/payables visibility. No direct edit/delete of posted entries; correction requires owner approval.

PLATFORM_ADMIN: operational support role separated from business roles. Use least privilege and audit any support access.

# 3. Permission model

Use permission codes, not scattered role-name conditionals. Example codes: business.view, business.update, book.create, book.update, category.manage, transaction.create, transaction.view_own_or_book, transaction.edit, transaction.delete_or_reverse, summary.view, report.export, credit.view, settlement.create, member.invite, member.manage, approval.decide, opening_balance.update.

Permissions can be business-wide or scoped to selected books. Effective access is the intersection of active membership, granted permission and resource scope.

Sensitive permissions should be granted only by the owner. The UI may provide role presets, but server-side grants are the source of truth.

# 4. Approval workflow

Representatives may submit a change request containing target record, requested operation, proposed values and reason. No financial record changes until an authorized approver decides.

Approval must bind to the version of the record reviewed. If the record changes before approval, reject as stale and require a refreshed request.

On approval, apply the change and write audit events atomically. On rejection, preserve the original record and record the decision.

Define approval policy for transaction edit/delete, opening balance changes, book archive, member permission changes, credit adjustments and settlement corrections.

Offline requests are queued as requests, not executed changes. Offline clients must display Pending approval / Pending sync distinctly.

# 5. Audit requirements

Audit sensitive actions: login security events, membership/invitation changes, permission grants/revocations, transaction creation/edit/reversal, credit obligation and settlement changes, approval decisions, opening-balance changes, exports and administrative access.

Record actor, business, action, target, timestamp, request/correlation ID, source device/sync context and before/after snapshots where appropriate.

Audit data must be append-only to normal application roles. Restrict access to audit history by permission.

# 6. Data protection

Enforce tenant isolation in every query. Use service-layer authorization and, where appropriate, PostgreSQL row-level security as defense in depth.

Representatives must not receive summaries in API payloads, HTML fragments, preloaded JSON, service-worker caches or local databases. Hiding dashboard cards is insufficient.

Protect sessions with secure, HttpOnly, SameSite cookies where cookie-based sessions are used; apply CSRF protection to state-changing requests. Use TLS in production.

Rate-limit login, registration, verification, recovery and invitation endpoints. Detect repeated failed attempts and suspicious recovery behavior.

Use secrets management for database, SMS, email and signing keys. Rotate credentials and avoid committing secrets.

# 7. Security acceptance checks

Attempt cross-business and cross-book IDOR access; all unauthorized requests must fail.

Attempt representative access to summary, PDF, balance, receivable and payable endpoints; no restricted data may be returned.

Attempt direct edit/delete by representative; request must be routed to approval or rejected.

Attempt partner privilege escalation, original-owner removal and self-granting permissions; all must fail.

Replay expired/used recovery challenges and duplicate financial requests; no unauthorized change or duplicate record may occur.

# 8. Implemented Milestone 4 boundary

The current server implementation stores explicit business-wide or book-scoped permission grants. Owners issue one-use invitations to an existing account email; only a SHA-256 token hash is stored, the invited account email must match, and invitations expire after seven days. No email delivery provider is configured, so delivery is currently manual.

Representative defaults are category.view, transaction.create, transaction.view and transaction.request_change. Representatives cannot read cash summaries, credit obligations, settlements or member administration. Partner access starts with the grants supplied on invitation and can be replaced by the owner; scoped grants are checked against the requested book on every service/API request.

Approval requests can update description, remark, transaction date or category, or request reversal. Amount and other financial totals cannot be changed through approval. Decisions require approval.decide, cannot be made by the requester, are checked against the target version, and write audit events. Stale requests are marked STALE. A credit-origin transaction cannot be reversed while its settlements remain active.

The service/API and FastHTML form workflows are covered by the full test suite. The access and approval page was visually checked at desktop and 390px widths. The user account used for the direct ledger sanity check was not used to post a transaction. Email delivery, provider configuration, and production security operations remain deployment work.
