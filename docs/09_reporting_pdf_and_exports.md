**JHONREAL CASHBOOK**

Reporting, Summaries & PDF Specification

*Document 09 of 10 \| Reporting behavior*

Prepared from the client's original brief, prior project discussion and submitted final requirements confirmation (28 December 2026).

# 1. Reporting principles

Reports are derived views of ledger and settlement events, not manually maintained totals. Every report must be scoped to a business and book and enforce the caller's permissions.

Do not label cashbook balance as profit. Credit amounts must be shown separately from cash received/paid.

# 2. Required report views

Book overview: opening balance, cash received, cash paid, current cashbook balance, customer receivables and supplier payables where authorized.

Transaction history: chronological list of sales, purchases, expenses and settlement events with date, description, category, amount and payment status.

Category report: totals grouped by business category, with sales/purchases/expenses and cash-versus-credit breakdown where meaningful.

Date filters: single date, custom date range and month selection. Define inclusive start/end date semantics and apply the business timezone consistently.

Credit report: customer receivables, supplier payables, original obligation, amount settled, remaining balance and settlement history. Access restricted to authorized owner/partner roles.

# 3. Calculation definitions

Opening balance is shown separately and included in the as-of cashbook balance.

Cash received includes cash sale receipts and customer settlements in the selected period.

Cash paid includes cash purchases, expenses and supplier settlements in the selected period.

Closing cashbook balance = opening balance + cumulative cash received − cumulative cash paid through the report end date.

Period net cash movement = cash received during the selected period − cash paid during the selected period. This is not profit.

Receivables/payables are outstanding balances as of the report end date, not simply the total credit transactions created during the period.

# 4. PDF output

Generate a clean, printable PDF with business name, book name, optional logo/contact details if available, report title, selected period, generated timestamp and currency.

Include summary figures, transaction rows and category/credit breakdowns only when the user is authorized to view them.

Include page numbers and clear totals; avoid splitting a transaction row across pages. Use consistent date and currency formatting.

Provide a download action and, where supported by the device, allow the user to share the generated PDF through the operating system share sheet. Direct WhatsApp integration is not required unless separately commissioned.

# 5. Permissions and privacy

Representatives cannot access overall balances, financial summaries, PDF reports or credit aggregate reports under the confirmed default.

Do not rely on frontend hiding. Report endpoints and PDF generation must enforce permissions server-side.

PDF files should be generated on demand or stored in private object storage with short-lived signed download URLs. Never expose predictable public file paths.

# 6. Performance and large reports

Paginate interactive transaction history. For PDFs, enforce reasonable date-range and row limits for synchronous generation; large reports may use a background job.

Use indexed queries and aggregate in the database. Do not load an unbounded ledger into application memory.

Record report generation events for security/audit where appropriate, without logging sensitive report contents.

# 7. Report acceptance checks

Reconcile PDF totals with the book ledger for cash-only, mixed cash/credit, partial settlements, expenses and opening balance.

Verify date boundaries, month boundaries, empty periods, category filtering and timezone behavior.

Verify representative requests are denied even when they call report/PDF endpoints directly.

Verify generated PDFs are readable on mobile, printable and contain no data from another business or book.

# 8. Current implementation status (30 December 2026)

Implemented routes:

- `GET /api/v1/books/{book_id}/reports?date_from=YYYY-MM-DD&date_to=YYYY-MM-DD` returns bounded report data with inclusive date filters, ledger rows, category totals, cash received/paid, sale/purchase/expense totals, opening cash before the selected period, closing cash at the report end, and current customer/supplier credit outstanding.
- `GET /api/v1/books/{book_id}/reports.pdf?date_from=...&date_to=...` streams an on-demand PDF. It contains the business/book, period, opening and closing cash, cash received/paid (including signed settlements), summary totals, category totals, transaction detail, a cashbook-not-profit note, and page numbers. Minor-unit amounts use exact integer formatting.

Both routes require authentication and the book-scoped `report.export` permission. Representatives using the default permission set receive 403 on both endpoints. Queries are capped at 5,000 ledger entries and return a validation error when the range exceeds that cap. The browser UI exposes the PDF date filters in the Cashbook Summary card.

The PDF and report do not claim a historical credit balance: customer and supplier outstanding figures are the **current** outstanding amount for obligations originating in the selected transaction period. For a bounded period, opening cash is the book's balance immediately before the start date; closing cash is that opening cash plus signed cash received and paid through the end date. For an unbounded all-time report, the initial opening-balance seed is used. The online report includes ledger transactions and opening-balance events; opening balance is excluded from sales/purchases/expenses and cash-in/out period totals. Report generation is on demand and no artifact is retained.

The workspace PDF form requires at least one date boundary and shows a warning toast when both are blank. The API/PDF route still supports an unfiltered all-dates report for callers that intentionally request it.

Automated acceptance checks reconcile a partial-credit sale and category amount, verify current outstanding credit, assert valid PDF bytes/content type, and deny a representative's direct JSON/PDF calls. Browser checks reviewed the report card at desktop and 390px without horizontal overflow. Large multi-page PDF stress and print-device testing remain unverified.
