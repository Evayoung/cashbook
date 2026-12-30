# JHONREAL CASHBOOK: Verified Implementation Plan

**Prepared:** 30 December 2026
**Repository revision reviewed:** `9a76aa2` on `main`
**Purpose:** Turn the independent audit into an implementation sequence after checking its material claims against current source and the product/API specifications.
**Boundary:** The source-check ledger records the baseline audit. The implementation progress below records follow-up code changes and their local verification; hosted services and the Supabase project were not accessed.

## 1. How to read the findings

- **Confirmed** means the claimed behavior is present or absent in the checked source.
- **Partly supported** means the underlying issue exists but the audit describes its scope or consequence too broadly.
- **Not established** means source alone cannot prove the claim; it needs runtime, hosted, device, database-plan, or product-owner evidence.
- **Stale/incorrect** means the source contradicts the claim as written.

The independent audit is retained unchanged. This document is its source-checked implementation companion. Test totals quoted in the independent audit are recorded there; they were not rerun for this planning task.

## 2. Source verification ledger

| Finding | Status | Source check and correction to the audit wording |
|---|---|---|
| FIN-01 report cash and balance reconciliation | **Confirmed** | `app/application/reporting.py` sums cash from ledger rows only. It does not aggregate `Settlement` events and returns neither opening balance nor closing cash balance. `docs/09_reporting_pdf_and_exports.md` requires customer/supplier settlements in cash received/paid and opening/closing balance semantics. `book_cash_balance_minor()` already includes signed settlement events, so reports can disagree with the cashbook balance. Current credit outstanding is included but is explicitly not a historical as-of balance. The report must keep that limitation visible unless historical as-of credit is implemented. |
| FIN-04 PDF float money formatting | **Confirmed** | `app/api/v1.py` formats minor units with `value / 100`. Replace binary float formatting with exact integer/`Decimal` formatting. |
| FIN-02 business date/timezone | **Confirmed behavior; hosted timezone unverified** | Runtime defaults use `date.today()` in `services.py` and `ui.py`; the migration also uses it for a one-time backfill. The docs require consistent business-calendar boundaries. A UTC-hosted container is plausible but not proved by repository source. Use a single `Africa/Lagos` business-date helper for runtime defaults and explicitly decide how the migration backfill should be handled. |
| FIN-03 approval target race | **Partly supported** | `decide_approval_request()` locks the `ApprovalRequest`, then loads its target ledger transaction with `db.get()` and no row lock. The report correctly identifies an unlocked target, but its suggested race with direct reversal is not fully proven: the approval-request row lock, transaction constraints, and exact interleaving need a PostgreSQL concurrency test. `_transaction_version()` also excludes `quantity` and `unit_price_minor`; include every mutable field or define those fields as immutable. |
| AUTH-01 owner-only UI checks / Partner lockout | **Partly supported; audit overgeneralizes** | `ui.py` gates some workspace panels and transaction entry on membership type despite the API/service layer using `effective_permissions()`. That can hide an explicitly granted capability. Other owner-only controls (business/member management and currently owner-only cash/credit policy in the product docs) are intentionally restricted. Do not replace every owner check: map each control to its documented permission and keep owner-only functions owner-only. Representatives must retain their documented restrictions. |
| AUTH-02 phone-only member crash | **Partly supported; affected path confirmed** | `/access` calls `escape(member.email_normalized)` directly. User records permit a phone-only account (`email_normalized` is nullable), so this page can raise `TypeError` for such a member. Invitations are currently email-only, which makes the audit's “likely” scenario uncommon but does not make the rendering safe. Render the available identifier with a null-safe fallback. |
| SEC-01 authentication/invitation rate limiting | **Confirmed missing in source** | No shared request throttling was found in the auth or invitation handlers. Production-safe limits need a shared backing or host edge control if the app can run more than one replica; per-process memory limits would be bypassable across replicas. |
| SEC-02 password recovery/contact verification | **Confirmed absent; launch scope is a product decision** | The API catalog specifies recovery and verification, but source has no challenge model/routes/provider. The current access page says invitations are manually copied and email delivery is not configured. Add the feature with a selected delivery provider, or record an explicit launch scope decision and update product docs. Do not claim account recovery works until delivery and replay/expiry behavior are verified. |
| SEC-03 security headers and request logging | **Confirmed absence in app source; edge behavior unknown** | `app/main.py` has session middleware but no application middleware for request IDs or the listed headers. FastAPI Cloud or another proxy may add some headers; inspect deployed responses before stating they are absent at the public edge. Add safe headers in the app and define a CSP only after auditing FastHTML/Faststrap script/style origins. No structured request-correlated logging path was found in the app handlers. |
| PWA-01 plaintext local browser data | **Confirmed; risk already disclosed** | `pwa.js` stores transaction/outbox data in IndexedDB. `offline.html` already tells users that anyone with access to the browser profile may view local records. Keep that boundary explicit; add a bounded stale-cache policy and validate logout/account-switch cleanup. Browser storage encryption with a key available to the same client is not a meaningful substitute for the shared-device warning. |
| PWA-02 one-page pull and online fetch errors | **Confirmed** | `sync()` calls `pullPage()` once although responses expose `has_more`; a successful sync can therefore stop after 100 rows. The online entry form redirects to `response.url` without checking `response.ok` or handling an HTTP error body. Implement bounded pagination and visible error states while preserving unsynced records. |
| PWA manifest PNG icons | **Raster assets added; install impact still needs device verification** | The manifest now declares 192px and 512px PNG icons plus the existing SVG, and the service worker precaches both PNGs. Verify installability on supported Android/iOS/browser versions. |
| FIN-05 quantity/unit price inputs and reconciliation | **Partly supported** | API schemas and `create_cash_transaction()` accept quantity and unit price, but the online and offline HTML forms do not expose them. The service validates each value independently and does not reconcile their product with `amount_minor`. Decide whether quantity/price are descriptive or authoritative; if authoritative, define rounding and amount rules before adding auto-calculation. The server remains authoritative. |
| N+1 query/performance concerns | **Source-confirmed patterns; impact unmeasured** | `list_credit_obligations()` calls `outstanding_minor()` per obligation; API obligation serialization does a per-row reversal query; the workspace loads each obligation's origin and settlements; `list_business_members()` computes permissions per member. These are query-count scaling risks, but no current production latency or query-plan measurements were supplied. Optimize after baseline/query-count capture and retain authorization predicates. |
| Missing composite indexes | **Plausible, not proven without plans/data** | Model/migration source does not declare the specific composite indexes named by the audit. Whether they help depends on live row counts, selectivity, existing database indexes, and query plans. Inspect Supabase indexes and `EXPLAIN (ANALYZE, BUFFERS)` on representative non-production data before adding migration indexes. |
| Sequential batch sync database round trips | **Confirmed behavior; proposed fix needs care** | `sync_push` calls the transaction creation service per operation; that service commits each accepted/replayed operation. This preserves partial results but costs repeated transactions. Any batching optimization must preserve per-item acceptance/rejection, idempotency, and rollback isolation (for example, a refactored service with savepoints). Measure before changing transaction boundaries. |
| Missing API lifecycle endpoints/pagination | **Partly supported; compare with agreed release scope** | The route catalog lists PATCH routes for profile/business/book/category/transaction lifecycle, while the checked API router has only one PATCH route for member permissions. Transaction listing is capped at 100 without a page cursor. These are real catalog gaps. The catalog also says some features are outside the current milestone scope, so prioritize only the routes the product still requires; do not expand the public API solely to satisfy an outdated catalog. |
| API error envelopes | **Confirmed contract mismatch** | The API uses FastAPI `HTTPException(detail=...)` and route-specific status mapping. The catalog asks for stable error codes and a consistent envelope. Standardize this without breaking existing clients: version the contract or preserve compatibility during transition. |
| Modular service/UI files | **Confirmed maintainability concern; not a correctness blocker** | `services.py` and `ui.py` combine multiple domains and route/view concerns. Refactor incrementally behind existing service/API behavior after correctness and performance fixes; do not combine a broad rewrite with financial or security remediation. |
| UI feedback: pending, success, failure and toasts | **Confirmed gap against requested UX** | The UI is mostly native POST forms with redirect/notice text. Some outcomes have inline `role=status` notices, and PWA sync has a text status region/button disable, but no Faststrap toast component/container or consistent submit-pending state was found. `add_bootstrap()` is called once per `create_app()` instance, which is appropriate for this app factory; do not move it to module scope merely to satisfy a static signature heuristic. |
| No selected date range on PDF download | **Source behavior confirmed; “empty response” not explained by this path** | The UI submits both date inputs as optional. The PDF route accepts both as `None`, builds an all-dates report, and returns `buffer.getvalue()` as `application/pdf`; an empty ledger produces a PDF containing a “No activity” row. The checked route therefore does not intentionally return an empty body for no filters. Add a UI guard that requires a selected period and shows a warning toast before sending the request. If a downloaded file is actually zero bytes, inspect the browser network status/body and deployed logs because that symptom is not explained by the checked source path. Keep the API’s all-dates behavior unless the product explicitly changes that contract. |
| Dual session configuration | **Needs runtime verification** | `app/main.py` adds `SessionMiddleware`, while `build_ui()` passes session options to FastHTML. Determine whether the mounted UI actually installs a second session middleware and whether both layers share one session correctly before consolidating. |
| Hosted deploy and Supabase backup/restore | **Not established from source** | Repository code cannot prove current FastAPI Cloud deployment status, database migrations on the live Supabase project, configured backup retention, or a successful restore drill. Verify via the hosted console/runtime and a non-production restore exercise. |
| Test evidence in the independent report | **Recorded, not re-run here** | The report says 26 passed and 2 PostgreSQL tests skipped. Treat that as the independent agent's run only. Before implementation handoff, rerun the project's configured suite and the PostgreSQL concurrency gate against the intended test database. |

## 3. Recommended implementation sequence

### Phase 0 — Establish baselines and decisions

1. Capture the current source revision, existing test results, route response sizes/timings, representative query counts, and database plans for workspace, transaction list, obligations, reports, and sync.
2. Record the real Supabase indexes and current FastAPI Cloud replica/connection-pool behavior. Use staging/synthetic data for `EXPLAIN ANALYZE`; do not run load or migration experiments against production.
3. Set initial performance budgets from measurements. Track at least p50/p95 route time, SQL statements/request, response bytes, and sync throughput. Report local TestClient timings separately from hosted/user-device measurements.
4. Decide whether password recovery/contact verification are required for the first public launch and choose an email/SMS provider if yes. Choose shared rate-limit storage or a host-edge rate-limiting control. Define whether quantity × unit price determines amount or remains descriptive.
5. Confirm role policy for partner access to summary, transaction creation, credit/settlement, approval review, and reversals; document each permission code and owner-only exception.

**Exit:** a checked baseline and short decision record; no speculative index/cache work.

### Phase 1 — Financial correctness and authorization

1. Rework `build_book_report()` to calculate period cash received/paid from ledger cash and signed settlement events. Return opening balance separately and closing cash as-of the selected end date, using the existing cash movement rules. Define behavior when filters are open-ended. Keep current credit outstanding clearly labeled until a true historical balance is supported.
2. Make JSON and PDF figures derive from the same report result; replace float money formatting with exact minor-unit formatting. Include generated timestamp and preserve the existing report bounds/permission checks.
3. Add a Lagos business-date helper and replace runtime `date.today()` defaults. Cover the UTC-to-Lagos midnight boundary. Review the historical migration separately; do not rewrite already-applied migration behavior casually.
4. Load the approval target with a row lock, make the approval snapshot cover every mutable transaction field, and run a PostgreSQL race test for approval versus direct reverse/update.
5. Make workspace sections/forms follow the permission matrix while retaining server-side checks. Add null-safe member identifiers. Do not grant a Partner a capability that the business owner did not grant.

**Exit:** report/API/PDF reconciliation passes across opening balance, cash sale/purchase/expense, credit sale/purchase, partial settlement, reversal, empty period, and date boundaries; permission tests cover owner, partner, and representative; PostgreSQL concurrency test passes.

### Phase 2 — Complete user feedback and PWA sync behavior

1. Add one branded Faststrap `ToastContainer` to the shared page shell and route outcomes through Faststrap success/error/info toast primitives. Redirect-based forms should use a safe server-side flash state that is consumed after redirect. Keep inline validation errors and persistent financial/security warnings visible as alerts; do not hide important errors in a short-lived toast.
2. Add a shared pending-state behavior for every network-submitting UI form/button: idle → pending → success/error. On submit, show a small spinner, set `aria-busy`, disable repeat submission, and restore the control when a request fails without navigation. Include auth, business/book/category/member forms, transaction/reversal/settlement/approval actions, report download/filter, logout, and book selection. For normal navigation forms, keep the pending affordance until the browser navigates; for fetch-based PWA actions, always clear it in `finally`.
3. Toast each completed mutation with a specific outcome (record saved, payment recorded/reversed, permissions updated, invitation created, approval decided). Show actionable error details inline and in the toast where useful, without exposing secrets or internal tracebacks. Add reduced-motion-safe spinner transitions.
4. Preserve current native form/redirect flow unless an endpoint is intentionally converted to HTMX. Faststrap `LoadingButton`/`toast_response` are HTMX-oriented; the app currently sets `htmx=False`, so do not wire those presets into ordinary forms without first adding and verifying HTMX on the target view. Use Faststrap's documented button/spinner/toast/container APIs or a small shared form-state script consistent with current architecture.
5. Loop sync pulls through `has_more` to a documented page/row cap, persist cursor after each page, and show “more remains” if the cap is reached. Handle 401/403/422/5xx explicitly in online entry submission and sync. Never clear queued entries on a network/HTTP error. Add state announcements for offline save, sync in progress, accepted/rejected counts, and retryable failure.
6. Decide and implement the offline form's category source and the quantity/unit-price policy. Add raster manifest icons and verify installability on target devices. Retain the existing warning about records visible to users of the same browser profile; add stale cache expiry only after a clear policy is agreed.
7. For PDF export, require at least one date bound in the dashboard form before requesting the file. Show a Faststrap warning toast with a clear prompt and keep focus on the missing date control. If the product wants only complete ranges, require both start and end dates. Keep API-level all-dates export available until that public contract is deliberately changed.

**Exit:** interaction inventory has an explicit feedback outcome for every network control; browser tests cover repeated click prevention, success, validation error, authorization failure, network loss, PWA multi-page sync, and preservation of queued records.

### Phase 3 — Security and operational readiness

1. Add shared rate limits to login, registration, invitation acceptance, and any recovery endpoints. Specify keys, thresholds, retry behavior, and trusted proxy/IP handling; avoid in-memory-only controls in multi-replica production. Return the documented 429 error contract.
2. If account recovery/contact verification is in launch scope, add hashed, expiring, single-use challenge records, anti-enumerating responses, provider adapters, delivery observability, replay protection, and abuse limits. Otherwise update the accepted release scope and customer-facing recovery procedure.
3. Add request IDs and redacted structured logs, then application security headers. Start CSP in report-only if third-party/bootstrap/runtime origins need tuning. Verify headers at both app and public FastAPI Cloud edges.
4. Verify cookie security flags, CSRF behavior, invitation-token handling, logout, PWA cached data cleanup, and absence of credentials/tokens in logs. Keep the browser-profile offline data warning.
5. Run the full migration/test suite on a disposable PostgreSQL database, then verify FastAPI Cloud health/readiness/auth and controlled ledger writes. Complete a Supabase backup-retention review and a documented restore drill in a non-production project.

**Exit:** security tests and deployed smoke checks pass; backup and restore evidence is recorded; no plaintext secret is committed or emitted in logs.

### Phase 4 — Performance improvements from evidence

1. Fix measured N+1 paths with set-based queries: aggregate settlement totals per obligation; batch origin/reversal lookups; eager/load settlement histories only when the UI needs them; fetch member permissions in grouped queries. Preserve tenant/book scoping in every query.
2. Add composite indexes only where measured query plans justify them. Likely candidates from source predicates include ledger `(book_id, transaction_date)`, sync `(book_id, created_at, id)`, approval `(business_id, status, created_at)`, and audit `(business_id, occurred_at)`. Check existing primary/unique/index coverage first; build a migration with safe deployment/rollback notes and validate on Supabase-compatible PostgreSQL.
3. Add API/UI transaction pagination and choose response limits based on mobile HTML size and latency. Keep report generation bounded; move large report generation to a background job only if real workload justifies it.
4. Reduce sync batch transaction overhead while retaining partial outcomes and idempotency. Compare before/after query counts and throughput under representative batches.
5. Review static asset cache headers and versioning, repeated bootstrap/runtime downloads, DB pool sizing, and expensive report/PDF work. Avoid application caching of mutable financial totals until invalidation and tenant boundaries are proven.
6. Re-run local performance heuristics, query-count checks, browser waterfall/Core Web Vitals on representative devices, and hosted load tests. Publish before/after values and test conditions; do not call TestClient time “production speed.”

**Exit:** each optimization has before/after evidence and no financial, tenant-isolation, or offline consistency regression.

### Phase 5 — API lifecycle and maintainability completion

1. Reconcile the endpoint catalog with the actual launch scope; implement the accepted profile/business/book/category/transaction lifecycle and audit viewer endpoints, or explicitly mark deferred routes and remove stale “required” wording. Add pagination to transaction reads.
2. Introduce a stable error envelope with machine-readable codes through a compatibility plan, then align OpenAPI docs and client behavior.
3. Split service domains and UI route/view sections incrementally after behavior is covered. Keep route → application service → persistence boundaries and permission checks visible. Do not make `add_bootstrap()` module-global: it belongs to each app instance created by `create_app()`.
4. Resolve session middleware ownership only after an integration check confirms the mounted UI and API share the intended session cookie and do not emit conflicting session middleware/cookies.
5. Split the long workspace into permission-aware, addressable sections, then progressively enhance section navigation and suitable form updates with HTMX. Use browser history and normal-link fallbacks. Consolidate account identity/sign-out into a profile dropdown only after checking the local component's experimental status and browser behavior. Add cash-in/cash-out metrics only after their period definitions use the corrected financial aggregation from Phase 1.

**Exit:** the endpoint catalog reflects implementation, compatibility behavior is documented, and refactoring changes are independently reviewable.

## 4. Cross-phase verification gates

- **Financial:** exact integer minor units, signed reversals, and report totals reconcile to ledger cash movements.
- **Authorization:** tests call APIs directly and render the UI for owner/partner/representative combinations; hiding controls is never the only enforcement.
- **Database:** PostgreSQL tests cover row locks, constraints, migrations, and query/index behavior; SQLite-only passes are not presented as equivalent.
- **PWA:** test online/offline, queued/rejected/replayed records, page caps, cursor resume, account switch, logout, and browser storage disclosure.
- **Feedback:** every network control has pending, success, error, retry/restore semantics and accessible live announcements; toast is supplementary to inline errors for consequential actions.
- **Performance:** baseline and after values include environment, data size, concurrency, p50/p95 latency, query counts, bytes, and device/browser where applicable.
- **Deployment:** app health, DB readiness, migration state, representative auth/write/read flows, logging redaction, and backup restore are checked in the intended host setup.

## 5. What is not proven yet

This plan does not assert that FastAPI Cloud currently serves the checked commit, that the Supabase schema has the expected migrations/indexes, that production headers are missing at the edge, that hosted performance is slow by a measured amount, or that iOS/Android installability fails. Those require the corresponding live/host/device checks in Phases 0 and 3. The independent audit's prior pytest run also needs a fresh rerun before implementation handoff.

## 6. Added dashboard and navigation direction

### Header and profile menu

The current workspace header shows the product brand, user name/avatar, and a separate sign-out form; business/book switching and the main section links live elsewhere in the long page. The closest Faststrap match in the checked local source is `ProfileDropdown`, not a `ProfileCard`. It supports name/subtitle, compact mobile trigger content, menu items, and a footer, but the current Faststrap source marks it **experimental**. Before relying on it in a critical auth control, verify the installed version and rendered behavior. The design direction is to put account identity and sign out together in the profile menu, and put primary workspace destinations (Overview, Activity, Credit, Reports, Manage) in the app navigation. Do not put several unrelated content panels inside the profile menu.

### Cash movement summary

Adding in/out figures beside available cash is useful if the labels and period are explicit. Keep “Available cash” as the dominant current-balance figure; add smaller “Cash in” and “Cash out” figures for a stated period (recommended default: month to date, with a simple period selector). Include customer/supplier settlement movements and reversals. Use “cash received/paid” wording and do not imply that net cash movement is profit. Respect the user's permission before returning these aggregates.

### Shorter workspace and HTMX

The current workspace is a single `/workspace` response with anchor links that scroll to overview, activity, manage, and reports. Source shows `FastHTML(..., htmx=False)`, and the route builds several sections and their data together. HTMX can help, but the first improvement should be **separate, addressable server-rendered sections** (for example overview, activity, credit, reports, and team/manage), with deep links and permission checks per route. That removes irrelevant content and data work from the initial view and improves mobile navigation. Then enhance section links/forms with HTMX swaps into a stable content region and URL history; keep ordinary href/submit behavior as the fallback. Avoid converting the whole product to client-side state or swapping the entire document for every small action. Preserve modal-based quick entry and the offline/PWA flow.

The profile menu, split sections, and HTMX enhancement should be one coherent navigation workstream after financial calculations and endpoint/permission behavior are stable. Before rollout, verify browser back/forward, direct links, focus restoration, keyboard navigation, screen-reader announcements, reduced-motion behavior, and the same auth/CSRF/error semantics for normal and HTMX requests.

## 7. Implementation progress (30 December 2026)

### Completed in the current local implementation pass

- Added the shared Africa/Lagos business-date helper and used it for runtime date defaults.
- Added report opening/closing cash fields and settlement-aware signed cash movement totals. Replaced float-based PDF money formatting with exact minor-unit formatting.
- Locked the ledger target while an approval decision is applied and included quantity/unit price in transaction version checks.
- Permission-gated workspace summaries, activity, credit, categories, reports, payment actions, and correction controls against effective book grants; fixed phone-only member rendering.
- Added the Faststrap `ProfileDropdown` with account identity, workspace destination, and CSRF-protected sign-out.
- Added month-to-date cash received/paid metrics to the available-cash card.
- Added online quantity and unit-price fields, matching offline fields, and server validation that both values are present together and round to the transaction total using half-up minor-unit rounding.
- Added submit pending feedback, PWA button spinners, success/error toast use, bounded five-page pull batches per sync attempt, offline outbox rejection feedback, and the PDF no-date warning.
- Reduced credit-panel query amplification by bulk loading settlement totals, origin reversals, origin transactions, and settlement history.
- Bumped PWA asset/service-worker versions so browsers fetch the updated UI and offline scripts.
- Added 192px and 512px PNG app icons to the manifest and service-worker cache.

### Still open from the audit and UX plan

- Shared rate limiting for auth/invitations; password recovery and contact verification (provider and launch scope are still undecided); application security headers/request-correlated logging and hosted-edge verification.
- Targeted migration indexes based on representative non-production query plans; query-count and route-time baselines; sync batching with partial-result/idempotency guarantees; transaction-history cursor pagination and agreed lifecycle API endpoints/error-envelope compatibility.
- Real-device PWA installability checks; explicit browser-storage retention policy; multi-page PDF stress/print acceptance; PostgreSQL race tests and hosted authenticated checks.
- Split the long workspace into addressable server-rendered sections, then add progressive HTMX swaps. The current workspace remains a single response with anchor navigation; this pass did not claim that long-page work complete.
- Browser back/forward, assistive-technology, reduced-motion, multiple-screen-size, and external FastAPI Cloud/Supabase deployment acceptance remain unverified.

### Verification recorded for this pass

- Local isolated SQLite suite: 32 passed, 2 PostgreSQL checks skipped because `CASHBOOK_TEST_DATABASE_URL` was not set.
- Python compilation and `node --check assets/js/pwa.js` passed.
- Real-browser local SQLite pass confirmed ProfileDropdown menu/sign-out rendering, quantity and unit-price fields, an accepted matching transaction, updated balance, and the PDF no-date toast. No Supabase URL or live database was used.
