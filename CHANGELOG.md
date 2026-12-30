# Changelog

All notable user-facing and operational changes are recorded here. New work should be added under **Unreleased**, then grouped into **Added**, **Changed**, **Fixed**, **Security**, and **Verification** as applicable. When a release is prepared, move those notes into a dated version heading and start a fresh **Unreleased** section.

## Unreleased

### Added

- Deployment notes for FastAPI Cloud with Supabase PostgreSQL, including secret configuration, migrations, health checks, and connection-mode considerations.
- FastAPI CLI included in required runtime dependencies so FastAPI Cloud can invoke `fastapi run` during startup.
- Safe psycopg and SQLAlchemy settings for the Supabase shared transaction pooler, including migrations.
- User-scoped IndexedDB transaction and cursor keys, a 250-row per-user synced ledger cache cap, fail-closed account switching when browser storage cannot be checked, and a versioned offline shell update path.
- Account identity and CSRF-protected sign-out in the Faststrap `ProfileDropdown`.
- Month-to-date cash received and cash paid figures alongside current available cash.
- Online and offline quantity/unit-price fields with server-side total reconciliation.
- Standard 192px and 512px PNG PWA icons alongside the SVG brand icon.

### Changed

- Expanded the project README with product scope, local setup, verification commands, architecture, deployment steps, and current release boundaries.
- Added Git ignore rules for environment files, FastAPI Cloud local linkage, browser artifacts, temporary databases, and generated output.
- Updated milestone and deployment status to reflect the live Supabase migration state and distinguish the in-progress hosted deployment from verified app behavior.
- Report JSON/PDF now include opening and closing cash and count signed customer/supplier settlements in period cash movements; PDF amounts use exact minor-unit formatting.
- Offline sync pulls up to five cursor pages per attempt and reports rejected records; credit summaries and history use bulk queries.

### Verification

- 30 December 2026 full local suite: 32 passed, 2 PostgreSQL acceptance tests skipped because `CASHBOOK_TEST_DATABASE_URL` was intentionally unset; Python compilation and Node syntax checks passed.
- Supabase Alembic current/check: `f4a6c8b91d20 (head)`, no schema drift; a direct application-engine connection reported TLS active.
- Desktop browser verified offline capture and reload persistence, reconnect sync, schema-upgrade outbox preservation, account-switch protection, storage-unavailable fail-closed behavior, 250-row cache pruning, and clean-sign-out cleanup.
- Local browser check verified the profile dropdown, cash summary card, add-record modal, quantity/unit-price transaction submission, and PDF date warning toast against isolated SQLite.
- GitHub deployment `d1e3a891-32f1-48c1-8753-2efe86e7c4cc` for `767e680` was in progress at 06:31 UTC; hosted HTTP and authenticated workflow smoke checks remain pending.

## 0.1.0 - 2026-12-29

Initial documented milestone baseline before hosted deployment.

### Added

- FastAPI API and FastHTML/Faststrap workspace for businesses, books, categories, memberships, and role permissions.
- Cash ledger events for opening balances, sales, purchases, and expenses, with idempotent commands, owner reversals, and audit records.
- Credit receivables/payables and capped, idempotent settlements with reversal handling.
- Owner-managed, book-scoped permissions; one-use email-bound invitations; representative correction requests; and owner approval workflows.
- Date-filtered JSON reports and generated PDF summaries.
- Installable PWA shell with offline transaction capture, bounded IndexedDB outbox, retryable idempotent push, authorized cursor-based pull, local synced-ledger cache, queue-age limits, account-switch protection, and clean-sign-out data cleanup.
- Database-backed readiness and process liveness endpoints, PostgreSQL migrations, container packaging, and deployment handover documentation.
- Responsive visual system and branded summary/report surfaces.

### Security

- Server-side membership and permission checks, CSRF protection for browser mutations, hashed server-session tokens, no-store authenticated responses, and no caching of authenticated HTML/API responses by the service worker.
- Local offline records are not encrypted by the app and cannot be remotely wiped while a device is disconnected.

### Verification

- Full local SQLite and configured PostgreSQL acceptance suite: 27 passed (29 December 2026; historical evidence for that source state).
- Alembic schema check, focused Ruff checks, Python compileall, and PWA/service-worker JavaScript syntax checks passed.
- Browser checks covered offline persistence, sign-out blocking with pending records, reconnect synchronization, cached activity display, clean sign-out cleanup, and no horizontal overflow at 390px.
- At that time, hosted deployment, production credentials, hosted Supabase connection, backup/restore, monitoring, real-device acceptance, and public launch had not been verified.
