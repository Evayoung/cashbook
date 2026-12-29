**JHONREAL CASHBOOK**

Product Requirements & Software Requirements Specification

*Document 01 of 10 \| Baseline requirements*

Prepared from the client's original brief, prior project discussion and submitted final requirements confirmation (28 December 2026).

# 1. Purpose and product definition

JHONREAL CASHBOOK is a mobile-first, installable Progressive Web Application (PWA) for recording and understanding money moving through small businesses and personal cashbooks. It is intended to make everyday record keeping understandable to users who may not have accounting experience.

The core hierarchy is User Account → Business → Book → Financial Records. A user may own or participate in multiple businesses; each business may contain multiple independent books. A book is the primary boundary for its own opening balance, ledger activity and book-level summaries.

# 2. Confirmed product requirements

Accounts: registration and sign-in using phone number or email; password recovery through both SMS and email options.

Business and books: users can create multiple businesses and multiple books within each business. Each book can optionally start with an opening balance.

Records: purchases, sales and general expenses are supported. Users can create reusable custom goods/categories. Entries capture the relevant description/category, quantity, price/amount, remark and transaction date.

Credit: credit sales, credit purchases, outstanding balances and subsequent/partial payments are required. Credit must not be treated as cash received or paid until settlement occurs.

Reports: users can view book summaries, category summaries and reports filtered by date, date range or month, and download PDF reports. The original brief also asks for overall book summaries.

Team access: sales/record representatives can record entries but cannot view overall balances or financial summaries. Representatives cannot edit existing entries without business-owner approval.

Partners: a business owner can add partners and approve the level of access granted. Partner access may be configured to be comparable to owner access, but ownership-critical actions remain protected.

Platform: responsive, installable PWA with offline capability. The synchronization safety window and operational limits are engineering decisions to be defined and tested.

# 3. Core user groups

Account holder / business owner: creates businesses and books, controls membership and permissions, sees financial information, approves sensitive actions and manages the business.

Partner: receives explicitly granted permissions from the owner. Permissions must be individually enforceable and reviewable.

Sales/record representative: records permitted daily activity. Cannot see overall financial summaries and cannot perform sensitive edits or deletions without approval.

Platform administrator: operational support role, not a routine business participant. Administrative access must be restricted, authenticated and audited.

# 4. Functional requirements

- FR-01 Account lifecycle: register, verify contact channel as required by the selected recovery design, sign in, sign out, reset password and manage profile/contact details.

- FR-02 Business lifecycle: create, rename, archive and manage businesses, subject to ownership and permission rules.

- FR-03 Book lifecycle: create, rename and archive books; optionally set opening balance; keep each book's ledger and reporting boundary independent.

- FR-04 Categories: create, rename, archive and select custom categories. Categories are business-scoped and reusable across that business's books, unless later changed by an explicit product decision.

- FR-05 Cash transactions: record sales, purchases and expenses with date, amount and optional descriptive fields. Server-side rules determine financial direction.

- FR-06 Credit transactions: record credit sale/purchase obligations, amount paid at creation, outstanding amount, due date if collected, and subsequent settlement payments.

- FR-07 Corrections: representatives submit correction requests; authorized owner/partner approves or rejects. Every sensitive change has an audit record.

- FR-08 Membership: owner invites/adds partners and representatives, assigns permissions and can revoke access.

- FR-09 Reporting: calculate summaries from ledger events; filter by book/category/date period; export PDF.

- FR-10 Offline: allow permitted users to create supported records while offline, queue mutations safely and synchronize when connectivity returns.

- FR-11 Notifications: deliver security and workflow notifications where configured, especially password recovery and approval requests.

# 5. Non-functional requirements

Financial correctness: use exact decimal/integer minor-unit arithmetic; never use binary floating point for money. Use database transactions and idempotency for financial writes.

Security: enforce authorization on the server for every resource and action; do not rely on hiding frontend controls. Protect credentials, sessions, recovery tokens and private business data.

Privacy: representatives must not receive summary/balance data through APIs, HTML, cached responses or offline storage when they lack permission.

Reliability: preserve accepted records across refreshes, intermittent connectivity and device restarts. Show pending/synced/failed states clearly.

Usability: mobile-first, low-friction entry flow, plain language, large touch targets, understandable financial labels and clear validation.

Auditability: retain actor, action, target, timestamp, outcome and relevant before/after values for sensitive operations.

Maintainability: modular domain services, explicit schemas, database migrations, automated tests and documented API contracts.

# 6. Product language and financial labels

Use “Balance” or “Cashbook balance” for the net cash position represented by the selected book. Do not label simple sales-minus-purchases as accounting profit.

Show sales as positive cash movement, purchases and expenses as negative cash movement. Credit events create receivables/payables, not immediate cash movement for the unpaid portion.

Where credit exists, distinguish cash balance, customer receivables and supplier payables. Do not collapse these into one misleading figure.

# 7. Explicit non-goals for the initial product

Full inventory/stock-on-hand management, stock valuation and reorder management are not part of the confirmed cashbook requirement.

Payroll, tax filing, bank integrations, POS hardware integrations, multi-currency accounting, invoicing automation and advanced accounting statements are not confirmed requirements.

These may be considered later without compromising the ledger and permission foundations.

# 8. Open implementation decisions

SMS provider, sender identity, delivery cost and rate limits must be selected before production password recovery is enabled.

Confirm exact phone-number verification policy, country-code normalization and whether email/phone must be verified before recovery is available.

Confirm whether partner invitations are by email, phone, invitation link or a combination.

Confirm whether category records are business-scoped as recommended; this is the proposed default based on reuse across a business's books.

Set a measurable offline synchronization policy (maximum expected offline period, retention, conflict policy and backup interval) during technical design and testing.
