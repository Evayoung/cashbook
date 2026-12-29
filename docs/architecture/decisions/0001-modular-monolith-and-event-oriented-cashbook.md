# ADR 0001: Modular monolith and event-oriented cashbook

- **Status:** Proposed
- **Date:** 28 December 2026
- **Context:** The confirmed MVP combines business/book tenancy, exact financial records, credit obligations and settlements, approvals, reports, and offline synchronization. The Cashbook repository currently has specifications only. A formal accounting ledger is not a confirmed requirement.

## Decision

Start as a modular monolith using FastAPI, FastHTML/Faststrap, PostgreSQL and SQLAlchemy 2.x. Keep identity, businesses, authorization, ledger, credit, approvals, audit, sync and reporting as explicit modules. JSON API and server-rendered routes call shared application services; routes do not own financial or permission rules.

Represent posted cashbook activity as exact-money, append-oriented transaction, cash movement, obligation and settlement events. Store NGN in integer kobo, use database transactions and constraints, idempotent mutation keys, and compensating reversal/adjustment events. Do not silently mutate/delete posted financial events. Do not introduce a formal double-entry accounting subsystem for MVP.

## Rationale

- A modular monolith keeps deployment and operations proportionate while supporting consistent transaction boundaries and authorization.
- Explicit event types model cash and credit separately and make historical balances and audit trails explainable.
- A durable database idempotency record and obligation concurrency control are necessary for offline retries and concurrent settlement.
- Shared services prevent FastHTML and JSON endpoints from drifting into different business rules.

## Consequences

- Module boundaries and service-level contracts must be maintained as features grow.
- PostgreSQL constraints, transactions and integration tests are release-critical; SQLite-only checks are insufficient for concurrency/isolation claims.
- Reversal, refund, write-off and overpayment policy remains open and must be decided before implementation of those paths.
- A later requirement for formal accounting statements, multi-currency or accounting integrations may justify a separate double-entry model and migration plan.

## Evidence and follow-up

Derived from `docs/01_product_requirements_specification.md`, `docs/04_domain_model_database_design.md`, `docs/05_financial_ledger_credit_rules.md`, `docs/08_pwa_offline_sync_architecture.md` and `docs/10_quality_acceptance_deployment_handover.md`. Revisit after the Milestone 1 integration spike and before the first financial migrations.
