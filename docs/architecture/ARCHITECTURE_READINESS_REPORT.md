# JHONREAL CASHBOOK — Architecture Readiness Report

**Assessment date:** 28 December 2026
**Evidence boundary:** documentation-only repository inspection. No application, database, deployment, provider credentials, runtime, or client acceptance evidence was present in `Cashbook/`.

## Implementation update - 28 December 2026

The initial assessment below describes the repository before code existed. Since then, the app has reached a partial Milestone 2 cashbook slice. Implemented evidence now includes account/session and business/book flows, categories, cash sales/purchases/expenses, integer-kobo amounts, idempotency, membership checks, owner-only cash summaries, and representative individual-record access. The current verification snapshot is 10 passing pytest cases, SQLite and PostgreSQL migration upgrades plus `alembic check`, browser checks at 375/768/1280px with a registration-to-sale flow, authenticated PostgreSQL UI/API session sharing, and 0 FastHTML route smoke problems.

The snapshot does not establish PostgreSQL concurrency under load, correction/audit workflows, broad role policy, device accessibility, offline/PWA behavior, external providers, restore/deployment, or client acceptance. Sections describing the former documentation-only repository remain the baseline audit record and are superseded for current implementation status by [`../PROJECT_STATUS.md`](../PROJECT_STATUS.md).

## 1. Executive assessment

The product requirements are coherent enough to begin a carefully staged implementation, but the repository is **not implementation-ready as a codebase**: it contains the ten-document requirements pack and no application or test harness. The documentation is a useful product baseline, not proof that any feature exists or is production-ready.

The strongest architectural direction is a modular FastAPI application with a FastHTML/Faststrap server-rendered interface, PostgreSQL, SQLAlchemy 2.x, explicit service-layer authorization, and an append-oriented financial event model. Keep credit obligations and settlements separate from cash movements. Use immutable posted events, reversals/adjustments, idempotent commands and database constraints. A formal double-entry general ledger is not justified by the confirmed product scope; reconsider only if accounting statements, multi-currency, tax, or external accounting integration become requirements.

The largest delivery risks are the breadth of the one-month P0 scope, offline financial writes, tenant and role privacy, and recovery-provider dependencies. Do not claim production readiness until the implementation passes the financial, tenant isolation, representative privacy, offline durability, backup-restore and client acceptance gates in Document 10.

**Recommendation:** architecture is **conditionally ready to start Milestone 1**. It is not ready for production, and some product/operational decisions must be settled before the affected features are released. No source code was changed in this audit.

## 2. Current repository condition

`Cashbook/` contains `docs/README.md`, `docs/00_README_and_document_index.md`, and documents 01–10. It has no Python package, frontend, assets, dependency manifest, migrations, database configuration, tests, environment template, CI, deployment files, PWA artifacts, or runtime evidence. The workspace parent is not a Git repository, so no Git history or tracked/untracked baseline was available. No secrets were read.

The documents consistently identify the product hierarchy (user → business → book → records), core roles, financial requirements, PWA expectation and explicit non-goals. Their entity and endpoint catalogs are logical proposals, not deployed contracts. The “one-month delivery baseline” is a target dependent on access, providers, decisions and acceptance availability, not a verified estimate.

## 3. Product requirements coverage matrix

“Not run” means there is no implementation against which to run the specified test. Proposed entities/services are target architecture, not existing code.

| Requirement | Supporting document | Proposed implementation | Main entities / service | Required evidence / status |
|---|---|---|---|---|
| Register, sign in/out, verify contact, recover by email and SMS | 01, 07, 10 | Account and session service; hashed short-lived single-use recovery challenges; generic recovery response; provider adapters | User, AuthSession/refresh token, PasswordRecoveryChallenge; `identity` | No code/provider evidence; tests specified in 10. **NOT IMPLEMENTED** |
| Multiple businesses and books, optional opening balance | 01–04, 10 | Business membership and isolated book ledger; distinguish unset opening balance from explicit zero | Business, BusinessMembership, Book, OpeningBalanceEvent; `businesses`, `books` | No code or migrations. **NOT IMPLEMENTED** |
| Business-scoped reusable categories | 01, 03, 04 | Category ownership enforced by tenant/book relationship constraints and service checks | Category; `catalog` | No code. **NOT IMPLEMENTED** |
| Cash sale, purchase and expense with date/details | 01–05, 10 | Validated command creates transaction and corresponding cash event atomically; absolute positive amounts and server-determined direction | FinancialTransaction, CashMovement; `ledger` | No code; unit/integration scenarios in 05/10. **NOT IMPLEMENTED** |
| Credit sale/purchase and initial partial payment | 01, 04–06, 09, 10 | Create obligation for unpaid amount and cash movement only for amount received/paid | CreditObligation, Settlement, CashMovement; `credit` | No code. **NOT IMPLEMENTED** |
| Later partial/final settlement, no duplicate sale/purchase | 04–06, 08, 10 | Idempotent settlement command; lock/version obligation; apply settlement and cash event atomically | Settlement, CashMovement, IdempotencyRecord; `credit` | No code; concurrency tests required. **NOT IMPLEMENTED** |
| Representative record creation, no summary/report leakage | 01, 03, 06–10 | Central capability and resource-scope authorization on every query/command; response schemas omit restricted aggregates | BusinessMembership, PermissionGrant; `authorization`, query services | No code; API, HTML, cache and offline tests required. **NOT IMPLEMENTED** |
| Owner-controlled partner permissions; protected original owner | 01, 03, 07, 10 | Allow-list grants scoped to business/books; immutable owner invariant | BusinessMembership, PermissionGrant; `authorization` | No code. **NOT IMPLEMENTED** |
| Representative correction request; approval before mutation | 01, 03, 04, 07, 10 | Version-bound approval request, reauthorize at decision, atomically mutate and audit | ApprovalRequest, AuditEvent; `approvals` | No code. **NOT IMPLEMENTED** |
| Book/category/date/month reports and PDFs | 01–03, 06, 09, 10 | Derive from events, enforce report permission, bounded query; private generated file or streamed output | Financial events, ReportJob/Artifact; `reporting` | No code or reconciliation evidence. **NOT IMPLEMENTED** |
| Installable responsive PWA with offline capture and sync | 01–03, 08, 10 | Service worker for shell; IndexedDB outbox; stable operation IDs; server permission recheck and pull filtering | SyncOperation, DeviceSession; `sync` plus browser client | No manifest, worker, client code or browser test. **NOT IMPLEMENTED** |
| Tenant/business/book isolation | 01, 04, 06–08, 10 | Tenant predicates in repositories and composite foreign keys; consider PostgreSQL RLS as second layer | All business-owned rows; shared authorization/repository layer | No schema or security tests. **NOT IMPLEMENTED** |
| Audit, exact-money, deterministic reconciliation | 01, 04–05, 07, 09–10 | Integer minor units per currency; append-only financial events, reversal links, immutable audit trail | FinancialTransaction, CashMovement, Settlement, AuditEvent | No code or tests. **NOT IMPLEMENTED** |
| Backups, logs, monitoring, deployment and handover | 02, 07, 10 | Managed external services, structured redacted logs, health checks, documented restore drill and rollback | Operations/infrastructure | No config, account or operational evidence. **NOT IMPLEMENTED** |
| No inventory/stock subsystem in MVP | 01–02 | Treat quantity as descriptive only; exclude stock valuation and inventory entities | Transaction fields only | Scope is clear. **PASS — documentation baseline** |
| Refunds, returns, write-offs, invitations, exact permissions, offline expiry/providers | 01, 03, 05, 07–08, 10 | Keep as explicit decisions; choose bounded MVP policy before implementing those paths | Depends on decision | Open by design. **PARTIAL — decision required before affected release** |

## 4. Existing implementation assessment

There is no implementation to retain, refactor or replace. Specifically, no claims can be made about authentication, endpoint behavior, persistence, Faststrap usage, authorization, PWA sync, PDF output, deployment compatibility, or test coverage. The documents show the intended direction only.

The Faststrap skill was read and applied as a design/implementation standard. For the eventual signed-in experience, treat this as an **operations / internal workbench** with a restrained **Quiet Utility** tone: fast transaction capture, explicit current business/book scope, pending approvals and sync exceptions first, and only authorized financial summaries. Use shared semantic tokens and components, meaningful empty/error/loading states, responsive record presentation, and a narrow-screen-first entry flow. Avoid a generic KPI card dashboard. Confirm the installed Faststrap version and component signatures in the new project before implementation; no installed project version exists to inspect today.

## 5. Proposed target architecture

Use one deployable modular monolith initially, with clear modules and transaction ownership. This minimizes infrastructure while preserving boundaries for future extraction. Keep the API and server-rendered UI on the same domain services. FastAPI JSON routes use `/api/v1`; FastHTML routes render the PWA shell and HTMX fragments. Verify the mount/lifespan, middleware, cookie, CSRF and exception behavior with a small integration spike before committing to the exact mounting arrangement.

```mermaid
flowchart LR
  Browser[Browser / installed PWA] -->|HTML + HTMX| UI[FastHTML + Faststrap]
  Browser -->|JSON + sync| API[FastAPI /api/v1]
  Browser --> SW[Service worker + IndexedDB outbox]
  UI --> S[Application services]
  API --> S
  S --> A[Central authorization]
  S --> DB[(PostgreSQL / SQLAlchemy)]
  S --> Q[Durable jobs / scheduled work, only when needed]
  S --> E[Email and SMS adapters]
  S --> F[Private report storage or bounded on-demand PDF]
```

Suggested modules: `identity`, `businesses`, `books`, `authorization`, `catalog`, `ledger`, `credit`, `approvals`, `audit`, `sync`, `reporting`, `notifications`, and `infrastructure`. Routes parse/validate and map responses; application services enforce use cases and own transactions; repositories own SQL; domain functions implement deterministic calculations. Avoid separate microservices at MVP.

## 6. Database entity and relationship assessment

Retain the logical entities in Document 04, but refine before migrations:

```mermaid
erDiagram
  USER ||--o{ BUSINESS_MEMBERSHIP : joins
  BUSINESS ||--o{ BUSINESS_MEMBERSHIP : has
  BUSINESS ||--o{ BOOK : contains
  BUSINESS ||--o{ CATEGORY : defines
  BOOK ||--o{ FINANCIAL_TRANSACTION : records
  CATEGORY o|--o{ FINANCIAL_TRANSACTION : classifies
  FINANCIAL_TRANSACTION ||--o{ CASH_MOVEMENT : causes
  FINANCIAL_TRANSACTION o|--o| CREDIT_OBLIGATION : opens
  CREDIT_OBLIGATION ||--o{ SETTLEMENT : receives
  SETTLEMENT ||--o{ CASH_MOVEMENT : causes
  BUSINESS_MEMBERSHIP ||--o{ PERMISSION_GRANT : receives
  USER ||--o{ APPROVAL_REQUEST : requests
  APPROVAL_REQUEST ||--o{ AUDIT_EVENT : records
```

Use `BIGINT` (or another declared bounded integer) for NGN kobo and store currency code with each business/book policy; do not mix monetary units or use binary floats. If other currencies are ever allowed, define exponent/minor-unit policy before release. Keep descriptive quantity/unit price semantics clear: if price multiplication can disagree with total due to rounding, persist the authoritative total and define rounding rules.

Use `business_id` on business-owned records and composite uniqueness/FKs such as `(business_id, id)` so a transaction cannot reference another tenant's category or book. Settlement must constrain obligation and book/business compatibility. Make the owner membership invariant database-enforceable where feasible. Use partial unique indexes for active memberships and active normalized category names. Use `ON DELETE RESTRICT` or archival for financial references; never cascade user deletion into ledger history.

Prefer immutable `FinancialTransaction`, `CashMovement`, `CreditObligation`, and `Settlement` events after posting. `outstanding_amount_minor` should be a cached/reconciled projection, not an independently trusted fact. Approval rows must include the target version/hash reviewed. Audit must be append-only to ordinary app roles. Idempotency needs a durable unique key with canonical request hash, response/result ID and status; a sync operation table alone is not enough unless key scope, retries and retention are precise.

## 7. Financial ledger and reconciliation design

Use an event-oriented cashbook ledger, not an accounting general ledger. Each accepted command creates a business transaction plus one or more immutable cash movements and/or an obligation/settlement in one database transaction. Direction is derived from the transaction/payment type. Store all entered amounts as positive absolute values; cash movement direction is a typed enum. Opening balance should be its own event or an immutable initial balance event with a controlled correction/reversal path.

Book cash as of date = opening cash effective by date + cash-in movements through date − cash-out movements through date. Period movement uses only effective-dated movements in the selected inclusive date interval. Sales/purchases and expenses remain distinct from actual cash movement. Do not call net cash movement “profit.” Store event UTC timestamps and a separately defined business timezone for date boundaries.

For each credit sale/purchase, create a transaction, obligation for `gross − initial settlement`, optional initial settlement and actual cash movement(s) atomically. Settlement must lock the obligation row or use serializable/version-checked updates, recompute current outstanding from accepted events/projection, reject over-settlement, and be idempotent. Reversals are linked compensating events; posted events are not silently edited or deleted. Reconciliation jobs/reports should compare projections to the immutable source events and surface mismatches.

```mermaid
sequenceDiagram
  participant U as User/client
  participant S as Ledger service
  participant D as Database
  U->>S: Create sale/purchase with idempotency key
  S->>D: Begin transaction; claim key; authorize; validate
  S->>D: Insert transaction + cash movement + obligation/initial settlement + audit
  S->>D: Commit and save canonical result for key
  S-->>U: Canonical IDs and accepted status
  U->>S: Retry same operation/key after timeout
  S-->>U: Return original result, no duplicate event
```

## 8. Credit and settlement design

Customer receivables and supplier payables are separate obligation directions. A full cash sale/purchase creates no outstanding obligation; a partly paid transaction creates the exact remainder. Every later settlement references exactly one obligation in the MVP, is positive, same-book and no greater than outstanding. Multi-obligation allocation, advances, overpayments, refunds, returns and write-offs are out of the initial behavioral contract until explicitly decided. Expose original amount, initial payment, later settlements, remaining amount and effective dates. A settlement correction uses an approved reversal/replacement, never direct mutation.

## 9. Authentication and recovery design

The docs leave session/token strategy open. Prefer an opaque, revocable server-side session referenced by a Secure, HttpOnly, SameSite cookie for the browser UI, with CSRF protection on mutations; choose a separate constrained token strategy only if a genuine non-browser client requires it. Store password hashes using a maintained adaptive password hasher. Recovery challenges are random, short-lived, single-use, hashed at rest, rate-limited and returned with an account-enumeration-resistant response. Verify channel ownership before relying on it for recovery. Provider adapters, delivery monitoring, cost controls and key rotation are production prerequisites.

Define account lock/recovery abuse policy, session expiry/rotation/revocation, contact-change verification, and device logout behavior before implementation. Never place credentials or recovery tokens in logs, URLs beyond provider callback constraints, or IndexedDB.

## 10. Role and permission matrix

This is a proposed baseline derived from confirmed requirements; owner-controlled granular grants can extend it without weakening protected invariants.

| Capability | Original owner | Partner | Representative |
|---|---|---|---|
| Business/book configuration and membership | Allowed | Explicit grant; ownership/security controls reserved | No by default |
| Create permitted daily records | Allowed | Explicit grant | Explicit grant; expected baseline |
| View individual operational records | Allowed | Explicit grant and scope | Minimum records required for assigned work; exact visibility remains to confirm |
| Overall cash balance, reports, receivables/payables | Allowed | Explicit grant | Denied by default; do not preload/cache |
| Edit/reverse posted financial record | Allowed under audited policy | Explicit grant under audited policy | Approval request only; original remains unchanged |
| Invite/change permissions/revoke members | Allowed | Explicit grant, cannot grant beyond own authority | Denied |
| Approve sensitive request | Allowed | Explicit `approval.decide` grant and scope | Denied |
| Remove/demote original owner or platform administration | Protected | Denied | Denied |

Implement `can(actor, capability, resource, context)` centrally. Resolve active membership, explicit grant, book/business scope, resource ownership, actor status, target state/version and any approval policy on every protected read/write. Role labels may seed presets but must not be the authorization mechanism. Deny by default and prefer non-enumerating not-found responses across tenants.

## 11. Approval and audit architecture

An approval request records action, reason, requester, target, target version, proposed schema-validated changes, status and decision metadata. Create request while leaving the target unchanged. At decision, recheck approver membership/permission and target version; apply change and append audit event in one transaction. Stale requests become rejected/stale and require a new proposal. Use a state machine with allowed transitions; idempotently process duplicate decisions. Audit every permission change, sensitive financial event, decision, reversal, recovery security event and report export. Ordinary application paths must not update/delete audit rows.

```mermaid
stateDiagram-v2
  [*] --> Pending
  Pending --> Approved: authorized decision + target version matches
  Pending --> Rejected: authorized rejection
  Pending --> Stale: target changed / policy no longer allows action
  Approved --> [*]
  Rejected --> [*]
  Stale --> [*]
```

## 12. PWA/offline synchronization architecture

Use the service worker for versioned application shell/static assets, not broad authenticated API caching. IndexedDB stores the minimal required operational reference data, locally captured draft/record and durable outbox. Commit local record and outbox entry in one IndexedDB transaction. Generate one stable operation ID per user action and reuse on retries. Server authenticates, rechecks membership and permission, validates all current business rules and applies each operation atomically with a unique idempotency constraint. Return canonical IDs and per-operation applied/rejected/conflict status. Pull only currently authorized records using a cursor. Never use last-write-wins for posted financial events.

```mermaid
sequenceDiagram
  participant P as PWA
  participant I as IndexedDB
  participant A as Sync API
  participant D as PostgreSQL
  P->>I: Save local entry + stable outbox operation atomically
  P-->>P: Show Pending sync
  P->>A: Push operation ID + payload
  A->>A: Authenticate and recheck current permission
  A->>D: Unique idempotency claim + validate + apply transaction
  D-->>A: Canonical result or conflict/rejection
  A-->>P: Per-operation status and canonical IDs
  P->>I: Mark synced or retain actionable failure
  P->>A: Pull authorized changes from cursor
```

On revocation, stale session or invalid category, reject with a clear recoverable status; never silently reassign or apply under old permission. On account switch/logout, clear sensitive local data and deal explicitly with unsynced entries so the user understands whether they remain only on device. Offline revocation cannot be known until reconnection: this is a documented residual exposure, especially if an already-authorized representative device is lost. Decide and test local retention, encryption feasibility, stale-session cutoff, supported device/browser behavior and backup warning thresholds. Sensitive approvals, permission changes, opening-balance changes and settlement corrections require server confirmation.

## 13. API architecture and endpoint assessment

The `/api/v1` catalog is a sound starting grouping, not a final contract. Keep route handlers thin and make both JSON routes and HTML/HTMX routes call the same services. Establish request/response schemas, stable error envelope, pagination, request ID, UTC serialization, money representation and maximum report size. Mutations require explicit idempotency policy. Check authorization inside the service for every resource read/write; do not depend on UI visibility or route prefix alone. Avoid APIs that return summary fields as incidental book/transaction metadata to representatives.

Split sync push results per operation and define ordering/dependency semantics. A client should not be able to submit settlement before its offline-created obligation has canonical mapping. Version the payload format and define compatibility during service-worker updates. Generate OpenAPI from schemas, then test the permission matrix against the actual routes.

## 14. Frontend design-system strategy

The initial UI should be a mobile-first financial productivity interface, not a generic admin dashboard. Product direction: **Quiet Utility** with calm surfaces, clear currency typography, accessible semantic color, and a persistent business/book context. Home for owners can show only a small set of useful book figures beside recent transactions and exceptions; representative home omits all protected totals. Make add-entry the obvious task. Keep sale/purchase/expense distinctions legible, express “money received/paid,” “customer owes,” and “we owe supplier” in everyday language, and distinguish locally saved, pending sync, accepted, failed and pending approval states.

Establish shared tokens/components before broad route work. Use FastHTML/Faststrap for semantic server-rendered pages and forms, Bootstrap layout utilities, HTMX for online interactions, and narrowly scoped JavaScript for IndexedDB, service worker, install/sync events. Review at 375/768/1280 px, keyboard order, labels, focus, contrast, zoom and reduced motion. Choose a real mobile transaction-history presentation rather than relying on a squeezed desktop table. Installed Faststrap version and actual component APIs must be confirmed after project bootstrap.

## 15. Security threat assessment

| Threat | Required control and proof |
|---|---|
| Cross-business/book IDOR and mismatched category/book IDs | Tenant-scoped repository queries, composite FKs, service authorization, adversarial API tests; optional PostgreSQL RLS defense in depth |
| Representative learns balances through alternate route/HTML/cache/PDF/offline DB | Response minimization, explicit report permissions, private cache rules, representative route/browser/device tests |
| Partner self-escalation or original-owner removal | Owner-controlled grants, immutable owner invariants, service and DB checks, negative authorization tests |
| Duplicate or over-settlement on retry/concurrency | Durable idempotency key, unique constraint, locked/versioned obligation, concurrent integration tests |
| Stale offline actions after membership revocation | Reauthorize at sync, reject and surface outcome, clear device data on logout, expiry policy and lost-device risk statement |
| Approval TOCTOU or replay | Bind to target version, reauthorize at decision, atomic update/audit, duplicate-decision idempotency |
| Recovery abuse/account enumeration | Uniform response, rate limits, hashed short-lived challenge, attempt caps, monitoring and provider abuse controls |
| CSRF/session compromise/XSS | Secure cookie attributes, CSRF tokens, CSP/security headers, output escaping, no state-changing GETs, session rotation/revocation |
| PDF/data leakage or resource exhaustion | Auth before generation/download, bounded ranges, private storage/short-lived authorization, retention, audit, load limits |
| Audit tampering or secret leakage in telemetry | Append-only DB permissions, restricted audit access, redacted structured logs and access review |
| Backup exists but cannot restore | Automated backups plus scheduled isolated restore drill and evidence before handover |

Threat model work still needed: identify personal/contact data, legal jurisdiction and retention, platform-admin support access, device-loss response, rate limits, and provider/data processor terms. Do not infer compliance from use of HTTPS or managed hosting.

## 16. Testing strategy

Build tests alongside each milestone. Required layers from Document 10 are appropriate: pure unit tests for money/date/permission rules; PostgreSQL integration tests for constraints, transaction atomicity, concurrency, idempotency and tenant isolation; API tests for every role/resource route; browser tests for responsive/keyboard/HTMX states; real browser PWA tests for offline persistence, update and cache privacy; PDF reconciliation/layout/authorization checks; and manual client acceptance.

Use a production-like PostgreSQL service for critical integration gates; migration success and one browser flow do not prove PostgreSQL locks, concurrency or broader constraint behavior. Include property/table-driven reconciliation cases and race tests. Keep fake SMS/email adapters distinct from provider-connected verification. Label each result as unit, integration, mocked-provider, browser, real-device, staging or live. At the time of the initial audit, no tests could run because no implementation or test suite existed; the implementation evidence update above supersedes that statement for the current partial cashbook slice.

## 17. FastAPI Cloud deployment compatibility

The documentation-only repository cannot establish compatibility or produce a deployment assessment. Current official FastAPI Cloud docs describe `fastapi deploy`, package upload/build/deployment verification, environment-variable management, HTTPS, metrics/logs, integrations, and autoscaling. Autoscaling means process-local session state, queues, caches, locks and file persistence must not be treated as durable/shared. Use PostgreSQL and external/private storage or a documented bounded strategy; keep idempotency, sync and jobs in durable services. Design migrations for zero-downtime overlap between old/new app versions.

FastAPI Cloud’s published docs do not in the inspected pages prove the project-specific availability/semantics of PostgreSQL, object storage, durable background workers, scheduled jobs, backup ownership, restore guarantees, region/data residency, custom-domain suitability, or contractual service levels. Verify each in the actual account and current platform docs before release. A PDF path on local disk and an in-process background task are not production persistence strategies. No account was accessed and no deployment was attempted.

References checked 28 December 2026: [FastAPI Cloud quick start](https://fastapicloud.com/docs/), [deploy command](https://fastapicloud.com/docs/fastapi-cloud-cli/deploy/), [build and deployment behavior](https://fastapicloud.com/docs/builds-and-deployments/how-it-works/), [instance sizes/autoscaling limits](https://fastapicloud.com/docs/advanced-features/instance-sizes/), and [FastAPI Cloud features](https://fastapicloud.com/). Recheck before deployment because platform capabilities and terms can change.

## 18. Technical risks and mitigation

1. **One-month scope is unusually broad:** sequence by working end-to-end slices; expose acceptance gates weekly; protect P0 financial/privacy scope and treat slippage transparently.
2. **Financial event model ambiguity:** finalize event types, date/timezone, reversal semantics and report reconciliation before migrations.
3. **Offline promise exceeds evidence:** define a supported device/browser matrix and offline duration based on testing; show local-only status and a stale sync warning; do not advertise backup before server acknowledgement.
4. **Representative privacy is easy to violate indirectly:** define permitted individual-record visibility; test HTML, JSON, PDF, logs, service worker and IndexedDB.
5. **Recovery depends on external providers:** choose email/SMS providers, cost, verification and monitoring before enabling production recovery.
6. **No implementation baseline exists:** bootstrap and review architecture before feature work; keep ADRs and progress status current.
7. **Cashbook is not accounting software:** product copy and reports must not imply profit, inventory valuation or formal statements.

## 19. Unresolved decisions and assumptions

Engineering defaults: one settlement per obligation for MVP; exact amounts in minor units; archived rather than deleted records; event-based reversals; explicit allow-list grants; no financial aggregate cache for representatives; server-confirmed sensitive actions; business timezone stored/configured and UTC persisted.

Decisions still needed before corresponding release: refund/return/write-off/advance behavior; category uniqueness and archive effects; exact partner and representative record-level visibility; invitation channel and expiration; precise permission codes and approval policy; contact verification rules; email/SMS providers and costs; offline time limit, stale-session threshold, local data protection and supported browsers; report generation size limits and artifact retention; business timezone selection; account deletion/data retention/privacy terms; backup RPO/RTO and restore owner; FastAPI Cloud service/region/service-level fit.

These are not new client requirements. Record confirmed answers or a consciously accepted engineering default in ADRs and the relevant source specification before coding the dependent behavior.

## 20. Prioritized implementation roadmap

### Milestone 1 — Foundation and vertical slice

- **Scope/dependencies:** choose app package, settings, PostgreSQL, migrations, session/auth approach, tenant authorization primitive, FastHTML/Faststrap integration spike and design tokens. Requires hosting/provider access only where exercised.
- **Deliverables/database:** runnable app, health check, configuration separation, user/business/membership/book schema, initial ADRs, authenticated shell with business/book context.
- **Tests:** configuration/security defaults, migrations on PostgreSQL, auth lifecycle, tenant-scoped membership and permission unit/API tests; signature/smoke/browser baseline.
- **Acceptance:** user can authenticate, create/select isolated business and book; unauthenticated and cross-tenant access fail; secret is environment supplied.
- **Risks:** session middleware/mount interactions, identity design and timeline.

### Milestone 2 — Cashbook core

- **Scope/dependencies:** category, opening balance, cash sales/purchases/expenses, transaction history and audit.
- **Deliverables/database:** immutable transaction/cash event model, direction rules, indexes/constraints, service-level transaction boundaries.
- **Tests:** exact arithmetic, opening balance, CRUD authorization, category/book isolation, event audit, date and archive behavior.
- **Acceptance:** Document 10 Scenario A and expense scenario reconcile; posted financial events cannot silently disappear or mutate.
- **Risks:** unclear date/timezone and correction policy.

### Milestone 3 — Credit and settlement

- **Scope/dependencies:** credit sale/purchase, counterparties, obligations, initial and later partial settlements.
- **Deliverables/database:** obligation/settlement events, idempotency storage, reconciliation projection and concurrent update protection.
- **Tests:** all Document 05 cases, concurrent settlements, duplicate retries, over-settlement, reversal behavior.
- **Acceptance:** Scenarios B/C reconcile exactly and one retry produces one cash/obligation effect.
- **Risks:** allocation/refund/write-off questions; settle MVP single-obligation limit.

### Milestone 4 — Collaboration, permissions and approvals

- **Scope/dependencies:** owner/partner/representative memberships, scoped grants, invitation, revocation, correction requests, audit.
- **Deliverables/database:** permission grants, approval state machine, version-bound proposed changes, owner invariant.
- **Tests:** full permission matrix, cross-tenant IDOR, direct representative mutation, stale approval, partner escalation and revoked membership.
- **Acceptance:** representative sees only permitted records, cannot access aggregates, and owner approval applies/audits correction exactly once.
- **Risks:** exact granular permissions and invite/recovery provider choices.

### Milestone 5 — Reports and PDFs

- **Scope/dependencies:** book/category/date/month/credit reports, PDF download and report permissions.
- **Deliverables/database:** bounded aggregate queries; private or on-demand artifact flow with retention if needed.
- **Tests:** reconciliation against event fixtures, date boundaries/timezone, empty periods, PDF pagination, cross-tenant and representative denial.
- **Acceptance:** report totals match ledger and no unauthorized summary/PDF is returned.
- **Risks:** large report processing, private storage support and legal retention.

### Milestone 6 — Offline PWA

- **Scope/dependencies:** install shell, offline permitted create, durable outbox, sync push/pull and conflict UI; requires settled operation schema and role policy.
- **Deliverables/database:** manifest/service worker/IndexedDB, versioned sync protocol, server idempotency/cursor handling, status UI and diagnostics.
- **Tests:** Document 08 cases across supported real browsers/devices, including restart, timeout, revoked membership, logout, low storage and service-worker update.
- **Acceptance:** accepted operations appear once; rejected ones remain understandable; no restricted aggregates are cached; locally pending work is never represented as server-backed-up.
- **Risks:** device loss, stale authorization and browser storage reliability.

### Milestone 7 — Production hardening and handover

- **Scope/dependencies:** external provider integration, hosting account/service validation, monitoring, backups, restore, security and client acceptance.
- **Deliverables/database:** deployment configuration, rollback/migration procedure, support runbook, privacy/terms/retention, user guide and handover package.
- **Tests:** automated gates, security checks, load/performance bounds, provider integration, staging deployment, backup restore drill and all acceptance scenarios.
- **Acceptance:** all P0 criteria pass; no critical/high financial, authorization, isolation, loss or duplicate defect; restore is demonstrated; client signs off.
- **Risks:** provider, service-level, cost and legal dependencies; must not compress release gates to preserve a calendar date.

## 21. Final readiness decision

**Architecture: initial foundation implemented; partial Milestone 2 verified locally.** The documents remain a useful requirements baseline and support a maintainable modular monolith. The current implementation includes identity, business/book setup, categories, and a cash transaction slice. Continue with correction/audit and policy decisions before expanding financial workflows. Do not begin offline financial sync or declare deployment/production readiness until the dependencies and acceptance evidence above are resolved.

**Repository/product evidence:** implementation exists in the Cashbook folder; the local PostgreSQL schema and browser workflow were verified.
**Verification:** the automated suite uses SQLite; PostgreSQL migrations/schema check and authenticated browser CRUD were separately verified. Provider integrations, broad PostgreSQL service/concurrency tests, PWA, deployment, restore, and client acceptance were not verified.
