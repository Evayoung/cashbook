# JHONREAL CASHBOOK - Project Status

**Updated:** 29 December 2026
**Current milestone:** Milestones 1-6 complete for documented scope; FastAPI Cloud + Supabase setup is next

## Completed

- Read the master prompt and implementation documents; retained the initial architecture assessment and ADR 0001.
- Established a FastAPI + FastHTML/Faststrap application with environment configuration, SQLAlchemy models, and Alembic migrations.
- Implemented registration, sign-in, sign-out, revocable server-side sessions, business and book creation, book selection, and membership-scoped reads.
- Added business categories and cash sale, purchase, and expense records using integer kobo, transaction history, and idempotent create commands.
- Added owner cash balance calculation. Representatives can record cash activity and read individual rows; API and UI do not return their opening balance or cash aggregate.
- Opening balances are immutable `OPENING_BALANCE` ledger entries. The migration converts existing balances, including explicit zero values, into dated events.
- Added owner-only linked reversal with reason, effective date and actor. Source rows remain unchanged and each row can be reversed once.
- Added append-only audit records for book creation, opening-balance creation, cash entries and reversals. Audit rows are written in the same database transaction as their business action.
- Added permission grants, one-use member invitations, owner-facing member and approval screens, invitation acceptance, representative correction requests, and version-checked approval decisions.
- Added the installable PWA shell: manifest, app icon, service worker and versioned static-asset cache. Authenticated HTML and API responses are not cached; the Milestone 6 offline transaction lifecycle is now implemented and browser-accepted.
- Added inclusive effective-date filtering to the ledger API and workspace. Invalid or reversed date ranges return clear validation feedback.
- Added CSRF checks for browser forms and cookie-authenticated API mutations, with a shared UI/API session cookie.
- Configured root `.env` loading, with process variables taking precedence. PostgreSQL default and asyncpg URL forms are adapted to the synchronous psycopg driver used by this data layer.
- Repaired `list_books()` membership handling and restored the UI module after finding it contained only NUL bytes.
- Closed Milestone 1: the responsive navigation, business/book structure, initial owner/representative concepts, visual system, authenticated flows, and installable PWA shell were reviewed and accepted as the foundation for the next build stage.
- Closed Milestone 2: tested opening cash, sale/purchase/expense arithmetic, inclusive date boundaries, invalid ranges, owner-only balance visibility, category/book/business isolation, idempotency, reversal and one-reversal enforcement. Audit events and approval-request persistence foundations are present. A PostgreSQL concurrency acceptance test verified that concurrent reversal attempts create exactly one compensating ledger row.
- Closed Milestone 3: added total-versus-cash amounts for sales and purchases; unpaid portions create receivables/payables; later settlements are idempotent, auditable, owner-only, positive and capped at current outstanding; linked settlement reversals restore outstanding and offset cash; originating credit entries cannot be reversed until settlements are reversed. The additive PostgreSQL migration backfilled existing ledger cash amounts before enforcing the new constraint.
- Milestone 4 service/API verification: 18 SQLite/API/UI tests pass; focused invitation, scoped-permission and approval tests pass; two PostgreSQL concurrency acceptance tests pass against the configured local database; `alembic check` reports no schema drift. Tests cover one-use/email-bound invitations, representative defaults, book-scoped partner access, owner-only permission administration, approved non-financial corrections and stale-version rejection. The browser account check did not write to the real ledger.
- Closed Milestone 4: member invitations and acceptance, explicit owner-managed business/book-scoped permissions, representative restrictions, ledger correction requests and owner approval decisions are implemented and covered by SQLite/API/UI tests. Browser review covered the access/approvals page at desktop and 390px; permission checkboxes render at 18px and the page has no horizontal overflow. Full suite including local PostgreSQL acceptance: 20 passed; `alembic check` found no drift; focused Ruff F checks passed.
- Closed Milestone 5 reporting slice: added permission-checked JSON book reports, date-range and category totals, current customer/supplier credit outstanding, and on-demand PDFs with summary, category breakdown, transaction detail, and page numbers. Reports stop at 5,000 entries and direct representative report/PDF requests are denied.
- Implemented Milestone 6 push/pull lifecycle: bounded IndexedDB outbox and recent-ledger cache; stable idempotency IDs; a server-enforced queue-age policy; permission-checked book-bound pull cursors; visible rejected-record removal; account-switch protection; sign-out blocking while local records remain; and per-user cleanup after a clean sign-out. The service worker still caches static shell assets only.
- Added container packaging, database-backed readiness and process liveness checks, environment-controlled queue age, and local deployment/rollback guidance. FastAPI Cloud + Supabase is the selected production target; no hosted resources have been connected and production deployment has not occurred.
- Refined the Cashbook Summary card into a branded report surface with date controls and a clear download action at desktop and phone widths. The current shell cache is `jhonreal-shell-v8`; CSS/PWA URLs use `20261229-m6-1`; authenticated HTML responses send no-store headers.
- Made `python main.py` start the local ASGI server directly. `python -m uvicorn main:app --reload` remains available for development reload.
- Verified 16 isolated SQLite/API/UI acceptance tests and two PostgreSQL concurrency acceptance tests against the configured local PostgreSQL database (18 passed); Alembic upgraded from `e9d0d9bcbb84` to `da9dbff5c619`, and `alembic check` found no schema drift. Playwright verified registration, a credit sale and later settlement in the live PostgreSQL-backed UI. At 375px, the credit obligation showed NGN 250.00 outstanding after the test payment with no horizontal overflow; browser console had no errors or warnings. The disposable browser account and its business/book/ledger data were removed and the account lookup confirmed empty.
- Established the initial JHONREAL visual system and redesigned the workspace around cashbook context, balance, focused entry, responsive ledger, and secondary business setup. See `docs/UI_VISUAL_SYSTEM.md`.
- Post-redesign browser review at 375/768/1280px found no horizontal overflow or browser page errors. Reduced-motion behavior was checked. Login and registration passed at all three widths. Contrast, screen-reader behavior, and real-device accessibility remain unverified.

## Milestones 1 to 6 closure

- Milestone 1 is complete for the agreed foundation: navigation, business/book model, initial role concepts, responsive design system, responsive authenticated flows, and installable PWA shell.
- Milestone 2 is complete for the documented cashbook milestone: immutable opening-balance event; owner cash sales, purchases, and expenses; reconciled balance math; representative aggregate restrictions; date filters; correction/reversal behavior; same-transaction audit records; approval-request persistence foundation; PostgreSQL migration/schema checks; and a PostgreSQL concurrency check.
- Milestone 4 is complete for member access and correction approvals: owners invite existing accounts, acceptance is email-bound and one-use, partner permissions can be scoped by book, representatives get narrow defaults and can request non-financial corrections or reversals, and approval decisions are version checked and audited.
- Milestone 5 is complete for the current reporting scope: report and PDF routes enforce `report.export`, date filters are inclusive, category totals and transaction detail reconcile with the ledger, and the PDF is generated on demand with pagination.
- Milestones 1 to 6 are complete for their documented scope. Milestone 6 automated and desktop-browser acceptance passed on 29 December 2026. Physical Android/iOS testing, lost-device remote wipe, and device enrollment are not part of this browser-local design. Account recovery/contact verification, rate limiting, managed email/SMS delivery, observability, backup/restore drills, provider-specific deployment and client sign-off remain.

## Known boundaries

- There is no project Git repository/history in this inspected folder.
- General API/UI tests use isolated SQLite databases. PostgreSQL concurrency acceptance tests passed against the configured local database. Broad load testing is unverified.
- Faststrap's signature checker reports `add_bootstrap()` inside the app factory. Each factory call builds a distinct UI instance, including isolated test apps; the checker assumes a module-level singleton. Bootstrap setup runs once at app construction, not per request.
- Contact verification, password recovery, rate limiting, observability, backups, restore drills, provider-specific deployment, and final client acceptance remain unimplemented or unverified. Offline data lives in browser IndexedDB and is not encrypted by this app; shared browser profiles can expose saved entries. Invitations require an existing account and manual token delivery because no email provider is configured. Large multi-page PDF stress and physical print behavior are unverified.

## Architectural decisions

- Modular monolith using FastAPI, FastHTML/Faststrap, and SQLAlchemy. SQLite is used for isolated development tests; local PostgreSQL migration and service behavior are verified.
- Financial amounts are stored in integer minor units. Cash movement records are append-oriented; corrections use a linked owner reversal with a reason and effective date.
- Authorization is server-side and membership-scoped. Permission grants now provide the Milestone 4 matrix; platform-admin permissions and multi-person governance remain outside current scope.
- Browser sessions use a random token stored only as a SHA-256 hash in the database, carried in a signed cookie; sign-out revokes the database session.
- Opening balance is optional setup data recorded as its own ledger event. Reversals negate the linked event in owner cash summaries.
- Ledger date fields are business calendar dates, not instants. The first release uses Africa/Lagos as its operating context; submitted date-only values are not shifted through UTC.
- Audit records are append-only through application behavior. Database-level role separation and tamper-resistant audit retention are production operations work.

## Next actions

1. Connect the Supabase project through FastAPI Cloud, configure production secrets/domain, run migrations once, verify hosted health probes and rollback, then complete client acceptance.
2. Decide whether account recovery/contact verification, rate limits, email/SMS delivery, privacy/terms, support ownership, observability, and backup/restore operations are release blockers for the first hosted launch.

## Milestone 6 final local acceptance — 29 December 2026

- Full suite against isolated SQLite and the configured local PostgreSQL database: **27 passed** (`pytest -q -p no:cacheprovider`, with `CASHBOOK_TEST_DATABASE_URL` supplied from the private local `.env`).
- `alembic check`: no new upgrade operations detected.
- Focused Ruff `E4,E7,E9,F,I`, Python compileall, and Node syntax checks for the service worker and PWA script passed.
- Playwright verified offline queue persistence, sign-out blocking, reconnect push and cursor pull, cached offline ledger display, clean-sign-out browser storage cleanup, and zero horizontal overflow at 390px. The only browser console entry was the expected disconnected favicon request while network emulation was offline.
- The disposable QA user, business, book, ledger and audit rows were removed from the configured local PostgreSQL database.
- `/health/live` and `/health/ready` both returned 200 against the running local server. Container build and hosted deployment are unverified because Docker is unavailable and no provider or production credentials have been selected.

The project is ready for provider-specific deployment setup; it is not yet deployed or certified for public production launch. Real-device checks, backup restoration, monitoring, production security configuration, rollback and client sign-off remain release checks.
