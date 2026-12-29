**JHONREAL CASHBOOK**

Scope, Priorities & Release Plan

*Document 02 of 10 \| One-month delivery baseline*

Prepared from the client's original brief, prior project discussion and submitted final requirements confirmation (28 December 2026).

# 1. Delivery objective

Deliver a usable first release within the client's stated one-month target, subject to timely access to hosting, SMS provider credentials, domain decisions, client feedback and acceptance testing.

The first release includes credit workflows because the client explicitly selected credit sales, credit purchases, outstanding balances and subsequent payments. These are not silently deferred to a later phase.

# 2. MVP scope

Account registration and authentication by phone/email, password reset by SMS and email, and account profile management.

Business and book creation, optional opening balance, business membership and configurable partner/representative permissions.

Business-scoped reusable categories; sales, purchases and expenses; transaction descriptions, quantity, unit price/amount, remarks and date.

Credit sales and purchases, initial partial payment, outstanding amount and subsequent/partial settlement.

Owner approval workflow for representative edits and other configured sensitive actions; audit history.

Book and category summaries, date/month filters and PDF export.

Installable responsive PWA with offline record capture and reliable synchronization.

Basic operational administration, error logging, backups and production deployment.

# 3. Release sequencing

- Week 1 — Foundations: confirm interaction flows, repository/environment setup, database schema and migrations, account model, business/book membership, authorization primitives, design system and PWA shell. **Complete:** the first installable shell caches only static app assets.

- Week 2 — Core ledger: categories, cash sales/purchases/expenses, opening balances, transaction list/detail, balance calculations, audit events and approval request foundation. **Complete:** financial actions write audit events atomically; the approval-request schema persists pending proposals for the later decision workflow.

- Week 3 — Credit and collaboration: receivables/payables, partial settlements, partner/representative invitations and permissions, approval flows, reporting queries and offline queue integration.

- Week 4 — Completion: PDF exports, offline synchronization hardening, security/permission testing, usability fixes, deployment, backup/restore verification, client acceptance and handover.

# 4. Priority rules

- P0 — Required for launch: account access/recovery, business/book isolation, accurate cash ledger, expenses, opening balances, credit obligations and settlements, member permissions, representative restrictions, approvals, audit history, core reports/PDF, offline capture/sync and backups.

- P1 — Include if capacity remains without jeopardizing P0: richer dashboard visualizations, optional logo on reports, export enhancements, configurable notification preferences and convenience filters.

- P2 — Later expansion: inventory tracking, stock valuation, payroll, advanced accounting, bank/POS integrations, multi-currency, recurring transactions and sophisticated analytics.

# 5. Scope protection

Do not introduce a full inventory subsystem just because transactions include quantities. Quantity is descriptive in the cashbook unless inventory is explicitly commissioned.

Do not treat credit sales as cash sales. The unpaid portion remains a receivable until a payment is recorded.

Do not let partner access imply unrestricted platform-level ownership or the ability to remove the original business owner.

Offline support must not bypass permissions. A device may queue only actions its current user is allowed to perform; server authorization is rechecked at synchronization.

Any new request that materially changes the one-month plan must be recorded as a scope change with impact on schedule, cost and acceptance criteria.

# 6. Dependencies and client inputs

Domain and hosting account/access; production database and storage decisions.

SMS gateway account, credentials, sender-ID approval and agreed running-cost responsibility.

Email delivery provider/domain configuration for password recovery and notifications.

Client availability for weekly demonstrations and prompt decisions on unresolved UX details.

Named test users and representative/partner scenarios for acceptance testing.

# 7. Delivery and acceptance milestones

- Milestone 1: client approves the main navigation, business/book model and role concepts. **Complete:** the current responsive workspace, initial owner/representative model and installable PWA shell were reviewed and accepted as the foundation.

- Milestone 2: owner can record and reconcile cash transactions and opening balance. **Complete:** cash entries, opening balance events, balance math, date filters, reversal behavior, role restrictions, tenant isolation, audit events, approval-request persistence, and a PostgreSQL concurrent reversal check passed.

- Milestone 3: credit obligations and partial settlements reconcile correctly. **Complete:** sale receivables and purchase payables use total-versus-paid amounts; later settlements update cash and outstanding balances exactly once; over-settlement is rejected; settlement reversal is compensating and audited; representative access is denied; SQLite/API/UI and PostgreSQL concurrency checks passed.

- Milestone 4: representative restrictions, partner permissions and approval workflow pass tests. **Complete:** one-use email-bound invitations, explicit business/book permissions, representative defaults, owner access/approval screens, invitation acceptance UI, ledger correction requests, audited non-financial correction approvals and stale-version rejection. Full SQLite/API/UI and local PostgreSQL acceptance suite passed (20 passed); desktop and mobile access-screen visual checks passed with no horizontal overflow.

- Milestone 5: offline records synchronize without duplication or unauthorized disclosure; reports export correctly.

Final acceptance: all P0 acceptance criteria in Document 10 pass, critical defects are resolved, backups are verified and client receives the deployment/handover notes.

The business date policy for the first release is Africa/Lagos local calendar dates. Ledger dates are stored and filtered as date-only values; they are not converted through UTC. The application can add a per-business timezone field when timestamp-based reporting or multi-region use requires it.
