# JHONREAL CASHBOOK - Project Status

**Updated:** 30 December 2026
**Current milestone:** Milestones 1-6 complete for documented scope; first FastAPI Cloud release is in progress and awaits hosted smoke checks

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
- Implemented and browser-verified the Milestone 6 push/pull lifecycle: bounded IndexedDB outbox and per-user recent-ledger cache; stable idempotency IDs; server-enforced queue age and permission checks; cursor-based pull; visible rejected-record handling; account-switch protection; sign-out blocking while local records remain; and per-user cleanup after clean sign-out. IndexedDB v3 uses user-scoped transaction and cursor keys and preserves queued operations through the schema upgrade.
- Added container packaging, database-backed readiness and process liveness checks, environment-controlled queue age, and local deployment/rollback guidance. Supabase's shared transaction pooler is configured; Alembic is at `f4a6c8b91d20` with no schema drift and a live TLS connection. The project owner reports FastAPI Cloud GitHub integration and environment variables are configured.
- Refined the Cashbook Summary card into a branded report surface with date controls and a clear download action at desktop and phone widths. The current shell cache is `jhonreal-shell-v10`; static asset URLs use `20261230-m6-3`; authenticated HTML responses send no-store headers.
- Made `python main.py` start the local ASGI server directly. `python -m uvicorn main:app --reload` remains available for development reload.
- Verified 16 isolated SQLite/API/UI acceptance tests and two PostgreSQL concurrency acceptance tests against the configured local PostgreSQL database (18 passed); Alembic upgraded from `e9d0d9bcbb84` to `da9dbff5c619`, and `alembic check` found no schema drift. Playwright verified registration, a credit sale and later settlement in the live PostgreSQL-backed UI. At 375px, the credit obligation showed NGN 250.00 outstanding after the test payment with no horizontal overflow; browser console had no errors or warnings. The disposable browser account and its business/book/ledger data were removed and the account lookup confirmed empty.
- Established the initial JHONREAL visual system and redesigned the workspace around cashbook context, balance, focused entry, responsive ledger, and secondary business setup. See `docs/UI_VISUAL_SYSTEM.md`.
- Post-redesign browser review at 375/768/1280px found no horizontal overflow or browser page errors. Reduced-motion behavior was checked. Login and registration passed at all three widths. Contrast, screen-reader behavior, and real-device accessibility remain unverified.

## Milestones 1 to 6 closure

- Milestone 1 is complete for the agreed foundation: navigation, business/book model, initial role concepts, responsive design system, responsive authenticated flows, and installable PWA shell.
- Milestone 2 is complete for the documented cashbook milestone: immutable opening-balance event; owner cash sales, purchases, and expenses; reconciled balance math; representative aggregate restrictions; date filters; correction/reversal behavior; same-transaction audit records; approval-request persistence foundation; PostgreSQL migration/schema checks; and a PostgreSQL concurrency check.
- Milestone 4 is complete for member access and correction approvals: owners invite existing accounts, acceptance is email-bound and one-use, partner permissions can be scoped by book, representatives get narrow defaults and can request non-financial corrections or reversals, and approval decisions are version checked and audited.
- Milestone 5 is complete for the current reporting scope: report and PDF routes enforce `report.export`, date filters are inclusive, category totals and transaction detail reconcile with the ledger, and the PDF is generated on demand with pagination.
- Milestones 1 to 6 are complete for their documented scope. Milestone 6 automated and desktop-browser acceptance passed on 30 December 2026. Physical Android/iOS testing, lost-device remote wipe, and device enrollment are not part of this browser-local design. Account recovery/contact verification, rate limiting, managed email/SMS delivery, observability, backup/restore drills, hosted application smoke checks and client sign-off remain.

## Known boundaries

- The project is on Git branch `main` with remote `origin` at `Evayoung/cashbook`; commit `767e680` was pushed on 30 December 2026. At 06:31 UTC, GitHub listed its FastAPI Cloud deployment as in progress; no hosted runtime result has yet been verified.
- The latest general API/UI suite used isolated SQLite. PostgreSQL concurrency acceptance tests were skipped in this latest run because `CASHBOOK_TEST_DATABASE_URL` was intentionally unset to avoid directing write tests at the Supabase deployment database. Broad load testing is unverified.
- Faststrap's signature checker reports `add_bootstrap()` inside the app factory. Each factory call builds a distinct UI instance, including isolated test apps; the checker assumes a module-level singleton. Bootstrap setup runs once at app construction, not per request.
- Contact verification, password recovery, rate limiting, observability, backups, restore drills, hosted deployment verification, and final client acceptance remain unimplemented or unverified. Offline data lives in browser IndexedDB and is not encrypted by this app; shared browser profiles can expose saved entries. Invitations require an existing account and manual token delivery because no email provider is configured. Large multi-page PDF stress and physical print behavior are unverified.

## Architectural decisions

- Modular monolith using FastAPI, FastHTML/Faststrap, and SQLAlchemy. SQLite is used for isolated development tests; local PostgreSQL migration and service behavior are verified.
- Financial amounts are stored in integer minor units. Cash movement records are append-oriented; corrections use a linked owner reversal with a reason and effective date.
- Authorization is server-side and membership-scoped. Permission grants now provide the Milestone 4 matrix; platform-admin permissions and multi-person governance remain outside current scope.
- Browser sessions use a random token stored only as a SHA-256 hash in the database, carried in a signed cookie; sign-out revokes the database session.
- Opening balance is optional setup data recorded as its own ledger event. Reversals negate the linked event in owner cash summaries.
- Ledger date fields are business calendar dates, not instants. The first release uses Africa/Lagos as its operating context; submitted date-only values are not shifted through UTC.
- Audit records are append-only through application behavior. Database-level role separation and tamper-resistant audit retention are production operations work.

## Next actions

1. Check the latest FastAPI Cloud deployment and inspect its build/runtime logs, then verify hosted `/health/live`, `/health/ready`, sign-in, an authorized read, and a controlled write. Confirm the deployment uses the intended managed secrets.
2. Decide whether account recovery/contact verification, rate limits, email/SMS delivery, privacy/terms, support ownership, observability, and backup/restore operations are release blockers for the first hosted launch.

## Milestone 6 and deployment evidence — 30 December 2026

- Current full local suite: **26 passed, 2 skipped** (`pytest -q -p no:cacheprovider`). The two skipped PostgreSQL concurrency tests require `CASHBOOK_TEST_DATABASE_URL`; this was intentionally unset so write tests did not target the Supabase deployment database. The 27-pass run documented under release `0.1.0` is historical.
- Supabase Alembic current/check: `f4a6c8b91d20 (head)`, no schema drift. A fresh application-engine connection reported TLS active.
- Focused Ruff `E4,E7,E9,F,I`, Python compileall, `node --check assets/js/pwa.js`, `node --check assets/sw.js`, and `git diff --check` passed.
- Playwright on an isolated SQLite-backed local app verified offline capture and reload persistence, reconnect push and pull, IndexedDB upgrade preservation, account-switch protection, fail-closed behavior when IndexedDB is unavailable, pruning the synced ledger cache to 250 rows, and clean-sign-out storage cleanup. Earlier 390px layout and sign-out checks remain documented in the historical acceptance evidence.
- GitHub's public deployment API listed deployment `587ff099-033b-46d8-ba11-4a7463461c14` for commit `8bd9352` and deployment `d1e3a891-32f1-48c1-8753-2efe86e7c4cc` for commit `767e680` as `in_progress` at the last checks. The preceding deployment for `6009593` ended with `failure`. The hosted app's health and authenticated workflows are not yet verified.
- Docker was unavailable, so the container image was not built. Production backup/restore, monitoring, rollback procedure, device testing and final client acceptance remain open.

The database migration is complete and the application source has been pushed. Public production readiness remains unproven until the current deployment succeeds and hosted checks, operational controls and client acceptance are completed.
