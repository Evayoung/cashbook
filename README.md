# JHONREAL CASHBOOK

JHONREAL CASHBOOK is a mobile-first cashbook for small businesses. It records sales, purchases, expenses, credit balances, settlements, corrections, and reports. Its FastAPI API and FastHTML/Faststrap interface share the same application services and server-side authorization.

## Product scope

- Multiple businesses, cashbooks, categories, and member roles.
- Opening balances and cash movements stored as append-oriented ledger events.
- Sales and purchases with paid-now amounts, receivables/payables, and later settlements.
- Owner-managed permissions, email-bound invitations, representative restrictions, and reviewed correction requests.
- Reversals with an audit trail; posted records are not silently overwritten.
- Permission-checked JSON and PDF reports with date and category summaries.
- Installable PWA with an offline outbox, idempotent push, authorized cursor-based pull, a bounded local ledger cache, queue-age handling, and account-aware local cleanup.

The application owns its user accounts and permission model. Supabase PostgreSQL is the selected database provider; this does not switch application sign-in to Supabase Auth.

## Stack and project layout

- Python 3.13, FastAPI, FastHTML, and Faststrap.
- SQLAlchemy 2 and Alembic; PostgreSQL for hosted use and isolated SQLite databases in most tests.
- `main.py` exports the production ASGI application as `main:app`.
- `app/` contains API, application services, domain models, database wiring, and UI.
- `assets/` contains the PWA, CSS, and static browser files.
- `migrations/` contains the Alembic revision history.
- `tests/` contains API, service, and PostgreSQL concurrency acceptance checks.
- `docs/` contains the product, architecture, quality, and deployment handover material.

## Current verification

Milestones 1–6 are complete for their documented scope. The latest full local run reported **26 passed, 2 skipped**; the skipped tests require a separate disposable PostgreSQL acceptance database. Alembic currently reports revision `f4a6c8b91d20` at head and no schema drift on the configured Supabase database. Focused Ruff, Python compilation, JavaScript syntax, and desktop browser offline lifecycle checks passed. See [Project Status](docs/PROJECT_STATUS.md) and the [Quality and Deployment Handover](docs/10_quality_acceptance_deployment_handover.md) for scope and evidence.

The configured database URL connects to Supabase's shared transaction pooler; TLS, migration state, and schema drift have been checked without exposing credentials. The project owner reports that GitHub integration and environment variables are configured in FastAPI Cloud. At 06:31 UTC on 30 December 2026, GitHub's public deployment API listed the deployment for commit `767e680` as in progress; the hosted application has not yet passed HTTP, sign-in, or ledger smoke checks.

## Local development

Use Python 3.13. Keep `.env` private; it must not be committed.

```powershell
python -m pip install -e ".[dev]"
python -m alembic upgrade head
python main.py
```

Set `DATABASE_URL` to the intended local or test database before running migrations. The configured project `.env` may point to the Supabase deployment database; inspect the target before running migrations or write-capable tests.

For auto-reload:

```powershell
python -m uvicorn main:app --reload
```

Open `http://127.0.0.1:8000/login`. API documentation is at `/api/docs`. The app requires `SECRET_KEY` (at least 32 bytes) and `DATABASE_URL`. `APP_ENV=production` enables secure session cookies and must be used behind HTTPS. `OFFLINE_OPERATION_MAX_AGE_DAYS` defaults to 30 and accepts 1–365 days.

To prepare a local environment file, copy `.env.example` to `.env`, then enter a local PostgreSQL or SQLite URL and a private secret. Never paste production credentials into tracked files or commit `.env`.

## Automated checks

```powershell
python -m pytest -q -p no:cacheprovider
python -m alembic check
ruff check app tests --select E4,E7,E9,F,I
python -m compileall -q app tests
node --check assets/js/pwa.js
node --check assets/sw.js
```

PostgreSQL concurrency tests are opt-in and must use a disposable database. Set `CASHBOOK_TEST_DATABASE_URL` in the process environment before running the suite; do not put test or production credentials in the command history or source control.

## FastAPI Cloud and Supabase deployment

FastAPI Cloud is the application host and Supabase is the PostgreSQL provider. FastAPI Cloud's Supabase integration can connect a selected Supabase project and create an encrypted `DATABASE_URL` for the app. Confirm the generated connection mode and connectivity during setup. Supabase documents direct connections for persistent backends on IPv6 and shared session pooling for IPv4-only backends; FastAPI Cloud scales app instances, so review the resulting SQLAlchemy connection usage and Supabase limits before launch.

### First deployment

1. Create or select the Supabase project and confirm its region, database capacity, backup/restore plan, and database password.
2. In FastAPI Cloud, confirm that the existing `DATABASE_URL` secret points to the intended Supabase project and transaction-pooler connection. Keep the connection URL in managed secrets only.
3. Configure `APP_ENV=production`, a unique random `SECRET_KEY` of at least 32 bytes, and any deliberate session/offline age settings as FastAPI Cloud environment variables. Do not import the local `.env` file wholesale; use managed production values and rotate any credential that has been exposed.
4. Install the project and authenticate to the intended FastAPI Cloud account/team. `fastapi[standard]` is a required runtime dependency because FastAPI Cloud starts the app with the FastAPI CLI:

   ```powershell
   python -m pip install -e .
   fastapi login
   ```

5. Check the database revision before deployment. The currently configured Supabase database is already at `f4a6c8b91d20` (`head`) with no schema drift. If a later release adds a migration, apply it once from a trusted migration environment, then deploy from the Cashbook directory:

   ```powershell
   python -m alembic current
   # Run only when the target database is behind the application revision:
   python -m alembic upgrade head
   fastapi deploy
   ```

   Set the production `DATABASE_URL` securely in that migration process. Do not run migrations automatically at app startup or concurrently from every app instance. Keep migrations compatible with overlapping old/new versions during gradual deployments.

6. Confirm `/health/live`, `/health/ready`, sign-in, an authorized cashbook read, and a controlled write in the hosted app. Review FastAPI Cloud logs and Supabase connection usage. Configure backup retention and prove a restore before public launch.

FastAPI Cloud packages files using `.gitignore` by default. Local environments, Playwright artifacts, temporary databases, and the FastAPI Cloud link directory are ignored by this repository. A `Dockerfile` is retained for local or other container hosting; FastAPI Cloud does not require it.

### Database connection notes

Use the exact connection details surfaced by FastAPI Cloud/Supabase rather than constructing a Supabase hostname manually. Direct connections may require IPv6. The shared session pooler is reachable over IPv4 and maintains session behavior. For a PostgreSQL URL on the transaction-pooler port (6543), the app uses SQLAlchemy `NullPool` and disables psycopg prepared statements; Alembic also disables prepared statements for that mode. Keep the Supabase password and connection URL in managed secrets only.

### Health checks

- `GET /health/live` checks that the application process responds.
- `GET /health/ready` checks database connectivity and returns 503 if the database cannot answer.

## Release boundaries

Offline records are held in browser IndexedDB until they synchronize and are not encrypted by this application. The app cannot remotely wipe a disconnected or lost device. Invitations require an existing account and are delivered manually because no email provider is configured. Password recovery, contact verification, rate limiting, production monitoring, physical-device acceptance, broad load testing, large-PDF stress/print checks, backup/restore drills, and client sign-off remain open release work. Representatives can only use actions and views allowed by server-side grants.

## Change history

See [CHANGELOG.md](CHANGELOG.md) for release notes and the format used for future updates.
