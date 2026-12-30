**JHONREAL CASHBOOK**

Quality Plan, Acceptance Criteria & Release Handover

*Document 10 of 10 \| Verification and delivery*

Prepared from the client's original brief, prior project discussion and submitted final requirements confirmation (28 December 2026).

# 1. Quality strategy

Use layered testing: unit tests for domain calculations, integration tests for database and service behavior, API authorization tests, browser/PWA end-to-end tests and manual client acceptance.

Financial correctness and access control are release blockers. Visual polish cannot compensate for incorrect balances, duplicated settlements or data leakage.

# 2. Required automated test suites

Unit: cash balance calculation, credit receivable/payable calculation, partial settlement, over-settlement validation, date filtering, amount parsing and permission evaluation.

Integration: transaction plus obligation creation atomicity, settlement concurrency, audit event creation, approval decision atomicity, business/book/category foreign-key isolation and idempotency.

API security: cross-tenant access, representative report denial, partner permission boundaries, recovery anti-enumeration, rate limits and revoked membership.

PWA: offline queue persistence, retry behavior, duplicate prevention, stale session, sync conflict, cache isolation and service-worker update.

PDF: totals, page breaks, date ranges, report metadata and authorization.

# 3. MVP acceptance criteria

- AC-01 A user can register/sign in using supported phone/email flows and recover access through SMS or email.

- AC-02 A user can create multiple businesses and multiple books within each business.

- AC-03 A book can start with an optional opening balance and the balance calculation remains correct.

- AC-04 Users can create categories and record sales, purchases and expenses with date, amount, quantity/price details and remarks.

- AC-05 A credit sale creates a receivable for the unpaid amount; a credit purchase creates a payable for the unpaid amount.

- AC-06 Partial and final settlements update outstanding amounts and cash movement exactly once.

- AC-07 Authorized users can view book/category/date/month summaries and download a matching PDF.

- AC-08 Representatives can create permitted records but cannot view overall balances, summaries, receivables/payables or reports by default.

- AC-09 Representatives cannot edit/delete posted records directly; approval is required and the original record remains unchanged until approval.

- AC-10 Owner can add partners and configure their permissions; partners cannot exceed granted permissions or remove the original owner.

- AC-11 Sensitive actions produce immutable audit events with actor, time, target and outcome.

- AC-12 Users can install the PWA, capture permitted entries offline, see pending status and synchronize without duplicates when connectivity returns.

- AC-13 Business/book data is isolated across users and businesses; unauthorized requests fail server-side.

- AC-14 Production backups run on schedule and a restore test is documented and completed before handover.

# 4. Manual acceptance scenarios

- Scenario A: create a business and book with ₦500,000 opening balance; record ₦90,000 purchase and ₦100,000 sale; confirm balance ₦510,000.

- Scenario B: record ₦50,000 credit sale with ₦10,000 received; confirm cash increases by ₦10,000 and receivable is ₦40,000; receive ₦15,000 later and confirm receivable ₦25,000.

- Scenario C: record ₦100,000 credit purchase with ₦60,000 paid; confirm cash decreases by ₦60,000 and payable is ₦40,000; pay ₦20,000 later and confirm payable ₦20,000.

Milestone 3 verification on 29 December 2026: the SQLite/API suite and configured local PostgreSQL suite passed; PostgreSQL Alembic upgraded to `da9dbff5c619`; a PostgreSQL race test submitted two ₦6,000 settlements against a ₦10,000 obligation and confirmed exactly one committed; the live browser recorded a ₦500 sale with ₦100 paid and a later ₦150 settlement, showing ₦400 then ₦250 outstanding and cash increasing by the recorded portions. The responsive 375px workspace had no horizontal overflow, and the browser console had no errors or warnings.

- Scenario D: record an expense and confirm it reduces cash balance without being classified as goods purchase.

- Scenario E: representative records an entry, attempts to view summary and is denied; submits edit request; owner approves; change is applied and audited.

- Scenario F: partner is granted limited permissions and attempts an ungranted action; request is denied.

- Scenario G: create entries offline, close/reopen the PWA, reconnect and synchronize; verify each event appears once.

- Scenario H: generate a date-range PDF and reconcile all displayed totals to the ledger.

# 5. Operational readiness

Production environment uses HTTPS, secure secrets, managed PostgreSQL or a properly maintained database, automated migrations, structured logs and error monitoring.

Configure database backups and retention; perform a restore drill. Backups must include database and any private report/file storage required for recovery.

Configure email and SMS providers, sender identity, rate limits, delivery monitoring and spending controls.

Set up health checks, deployment rollback procedure, dependency updates and incident contact/ownership.

Document privacy policy, terms of use, data retention, account deletion and support process before public launch.

# 6. Handover checklist

Source repository and deployment instructions transferred to the client/project owner.

Environment variables and secrets documented securely, not embedded in source code.

Database migration and backup/restore procedures documented.

Role/permission matrix and approval workflow documented.

API/OpenAPI documentation and test results supplied.

Known limitations and deferred features listed, especially inventory, advanced accounting, refunds/returns policy and any offline expiry policy not finalized.

Client signs off the acceptance criteria and receives a brief user guide.

# 7. Release gate

Do not launch with unresolved critical/high-severity financial correctness, authorization, tenant-isolation, data-loss or duplicate-settlement defects.

Do not claim offline data is backed up until it has synchronized successfully to the server. The UI must distinguish locally saved from server-synced records.

Do not enable SMS recovery in production until provider credentials, costs, delivery and abuse protections are verified.

# 8. Milestone 4 verification snapshot

The service/API checks passed for invitation email matching, expiry/single use, representative default permissions, partner book scoping, denial of ungranted summary/credit/member actions, owner permission changes, approved non-financial correction, and stale target-version rejection. Evidence: `pytest -q -p no:cacheprovider` reported 18 passed; the PostgreSQL-only acceptance file reported 2 passed against the configured local database; `alembic check` reported no new upgrade operations; focused Ruff F checks passed for changed implementation and test files.

Milestone 4 UI was reviewed at desktop and 390px widths; the access page had no horizontal overflow, and permission checkboxes render at about 18px. End-to-end form routes for invitation creation/acceptance, permission updates, correction requests and decisions are covered by TestClient acceptance checks. The real user account was not used to post a ledger transaction. Full default Ruff linting is not green: the repo-wide run reports 161 style/import findings across the project; focused changed-file F checks are green.

# 9. Container and operational deployment preparation

The project now includes a Python 3.13 container image, a non-root runtime, platform `PORT` binding, `/health/live` and database-backed `/health/ready` probes, and a documented one-off Alembic migration step. Production configuration requires `APP_ENV=production`, a unique secret of at least 32 bytes, a managed PostgreSQL URL, and HTTPS at the hosting platform. Configure the platform to run migrations once per release before shifting traffic; do not run an uncoordinated migration process in each replica.

The selected hosting target is FastAPI Cloud with Supabase PostgreSQL. The project owner reports that the GitHub integration and environment variables are configured in FastAPI Cloud. The public GitHub deployment API listed deployment `587ff099-033b-46d8-ba11-4a7463461c14` for commit `8bd93527d2e0aec99fff1524811da044996c3c96` and deployment `d1e3a891-32f1-48c1-8753-2efe86e7c4cc` for commit `767e680` as in progress at the last checks; the earlier deployment for `600959386fd179353150dbd26c92eb17cec41e45` ended in failure. The dashboard build/runtime details are not available from the public status endpoint, and hosted health or authenticated app behavior has not been verified. Domain/TLS, backup retention, restore drill, monitoring/error reporting, rollback ownership, email/SMS providers, privacy/terms/support and client acceptance remain open. The container has not been built; FastAPI Cloud does not require it.

The configured root `.env` URL was checked without displaying credentials and resolves to Supabase's shared transaction pooler on port 6543. The application engine enforces TLS, disables psycopg prepared statements and uses SQLAlchemy `NullPool` for that mode; Alembic uses `NullPool` and disables prepares as well. On 2026-12-30, the previously empty public schema was migrated through `f4a6c8b91d20`; Alembic reports no schema drift and the expected 13 application tables plus `alembic_version` are present. The TLS-enforced app connection reports TLS active. Hosted application deployment and post-deployment HTTP smoke checks remain pending.

## Milestone 6 acceptance boundary

The implementation includes cursor pull, idempotent push, a default 30-day maximum queued-operation age, server permission rechecks, explicit local rejection handling, account-switch protection, sign-out blocking while entries remain and per-user local cleanup after a clean sign-out. Browser IndexedDB is not encrypted; remote device wipe is unavailable. Desktop browser acceptance is not a substitute for supported Android/iOS device testing.

## Current local acceptance and hosted deployment state — 30 December 2026

- Current full local suite against isolated SQLite: **26 passed, 2 skipped** (`pytest -q -p no:cacheprovider`). Both skipped tests are PostgreSQL concurrency acceptance checks; `CASHBOOK_TEST_DATABASE_URL` was left unset to avoid sending write tests to the Supabase deployment database. The 27-pass result under release 0.1.0 is a historical 29 December run.
- Supabase `alembic current` reports `f4a6c8b91d20 (head)` and `alembic check` reports no new upgrade operations. A fresh application-engine connection confirmed TLS active. No migration was needed during this verification.
- Focused Ruff `E4,E7,E9,F,I`, Python compileall, and Node syntax checks for `assets/js/pwa.js` and `assets/sw.js`: passed.
- Playwright on an isolated SQLite-backed app verified offline capture/reload persistence, reconnect sync, IndexedDB schema-upgrade queue preservation, account-switch protection, storage-unavailable fail-closed behavior, 250-row synced-ledger cache pruning, and clean-sign-out local cleanup. Browser checks are not hosted runtime evidence.
- GitHub deployments for commits `8bd9352` and `767e680` were `in_progress` at the last status checks; the previous deployment ended in `failure`. Hosted `/health/live`, `/health/ready`, sign-in, authorized reads and writes remain unverified.
- Docker is unavailable, so the container build was not run. No write-capable application acceptance test was run against Supabase.

This closes Milestone 6's locally verifiable acceptance and confirms the Supabase migration state. FastAPI Cloud deployment completion and hosted smoke checks remain open, along with backup/restore, monitoring, rollback, real-device checks and client sign-off. Do not treat a GitHub deployment record or a ready database as proof that the hosted app is healthy.
