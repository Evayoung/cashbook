**JHONREAL CASHBOOK**

Domain Model & Database Design

*Document 04 of 10 \| Relational model baseline*

Prepared from the client's original brief, prior project discussion and submitted final requirements confirmation (28 December 2026).

# 1. Design principles

Use PostgreSQL and SQLAlchemy 2.x with explicit foreign keys, constraints, indexes and migrations. Store money as integer minor units (kobo for NGN) or NUMERIC/Decimal consistently; do not use float/double for financial values.

Separate identity, business membership, book ledger, credit obligations, payment events, approvals and audit events. Do not overload a single transaction row to represent every accounting state.

All business-owned rows must be scoped through business_id and/or book_id, with server-side ownership and membership checks.

# 2. Core entities

User: id, full_name, email_normalized (nullable unique), phone_e164 (nullable unique), password_hash, status, created_at, updated_at, last_login_at.

Business: id, name, currency_code (initial default NGN), created_by_user_id, status, created_at, updated_at.

BusinessMembership: id, business_id, user_id, membership_type (OWNER/PARTNER/REPRESENTATIVE), status, invited_by, joined_at, revoked_at. Enforce one active membership per user/business.

PermissionGrant: id, business_membership_id, permission_code, scope_type, scope_id (nullable for business-wide), granted_by, created_at, revoked_at. Use explicit allow-list permissions.

Book: id, business_id, name, opening_balance_minor, opening_balance_effective_date, status, created_by, created_at, updated_at. Opening balance may be zero; distinguish “not entered” from explicit zero if UX/reporting needs that distinction.

Category: id, business_id, name, normalized_name, status, created_by, created_at. Unique active normalized name per business (subject to case-insensitive database strategy).

LedgerTransaction: id, business_id, book_id, category_id (nullable for uncategorized expenses if allowed), transaction_kind (SALE/PURCHASE/EXPENSE), payment_mode/status, description, quantity (nullable Decimal), unit_label (nullable), unit_price_minor (nullable), gross_amount_minor, cash_paid_minor, transaction_date, remark, counterparty_id (nullable), created_by, created_at, updated_at, version, status.

Counterparty: id, business_id, name, type (CUSTOMER/SUPPLIER/BOTH), contact fields optional, status, created_at.

CreditObligation: id, business_id, book_id, originating_transaction_id, party_id, direction (CUSTOMER_OWES_BUSINESS / BUSINESS_OWES_SUPPLIER), original_amount_minor, outstanding_amount_minor (derived or reconciled), due_date nullable, status, created_at.

Settlement: id, obligation_id, book_id, amount_minor, settlement_direction, settlement_date, payment_method nullable, remark, created_by, created_at. Each settlement is immutable; corrections use reversal/adjustment workflow.

ApprovalRequest: id, business_id, target_type, target_id, requested_action, proposed_payload JSONB, reason, requested_by, status, decided_by, decided_at, decision_note, created_at.

AuditEvent: id, business_id, actor_user_id, action, target_type, target_id, before_snapshot JSONB, after_snapshot JSONB, request_id, occurred_at, source (WEB/OFFLINE_SYNC/SYSTEM).

PasswordRecoveryChallenge: id, user_id, channel (SMS/EMAIL), token_hash, expires_at, consumed_at, attempt_count, created_at.

SyncOperation: id, user_id, device_id, client_operation_id, entity_type, entity_id, operation_type, payload_hash, status, received_at, applied_at, error_code. Enforce unique idempotency key per user/device.

# 3. Relationship overview

User ↔ Business is many-to-many through BusinessMembership. One business has many books, categories, memberships and counterparties.

Business has many Books; each Book has many LedgerTransactions and may have many settlements. Categories belong to a Business and can be reused across that business's books.

CreditObligation references the originating sale/purchase and has many Settlement records. The outstanding amount must reconcile to original obligation minus valid settlements.

ApprovalRequest references a target entity/action and AuditEvent records both requested and completed sensitive operations.

# 4. Constraints and indexes

Foreign keys must prevent cross-business references: a transaction's book and category must belong to the same business. Consider composite unique keys and composite foreign keys for strong tenant isolation.

Indexes: business_id/status; book_id/transaction_date; book_id/created_at; category_id/transaction_date; obligation_id/status; membership business/user/status; approval business/status/created_at; audit business/occurred_at; sync user/device/client_operation_id.

Use CHECK constraints: amount \> 0 for absolute amounts; quantity \> 0 when supplied; settlement amount \> 0; outstanding amount cannot be negative except where explicit overpayment handling is implemented.

Use optimistic concurrency with a version column for mutable records. Immutable ledger/settlement events should not be silently overwritten.

# 5. Data retention and deletion

Prefer archive/deactivate for businesses, books, categories and counterparties that have historical references.

Financial records should be reversed or corrected with traceable events rather than hard-deleted after posting. Legal retention policy and account deletion behavior must be documented before production.

Do not cascade-delete ledger history when a user or membership is removed. Revoke access while preserving business records.

# 6. Important modelling note

The schema above is a logical baseline, not a final migration script. Credit handling requires explicit product rules for unpaid amounts, payment allocation, overpayment, refunds, write-offs and cancellation. These rules are defined in Document 05 and must be reflected in migrations and tests.

Milestone 3 implementation note: the implemented `LedgerTransaction` stores total `amount_minor` and actual `cash_amount_minor`. `CreditObligation` stores the unpaid amount and its direction; outstanding is derived from the origin and signed settlement events. `Settlement` is append-only and carries a unique per-user operation id, payload hash, actor, effective date, optional method/remark and optional link to the settlement it reverses. Composite foreign keys scope obligations and settlements to the same book. Milestone 4 adds permission grants, member invitations and approval decisions. User-facing member and approval workflows remain open; recovery challenges and sync operations remain future scope.
