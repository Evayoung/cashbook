**JHONREAL CASHBOOK**

Financial Ledger & Credit Rules

*Document 05 of 10 \| Financial correctness specification*

Prepared from the client's original brief, prior project discussion and submitted final requirements confirmation (28 December 2026).

# 1. Financial terminology

Cashbook balance means opening cash balance plus actual cash inflows minus actual cash outflows for the selected book and period. It is not automatically accounting profit.

Receivable means money a customer still owes the business. Payable means money the business still owes a supplier. These are separate from cash balance.

Sales, purchases and expenses are business events; their cash impact depends on how much was actually paid or received at the time.

# 2. Cash transaction rules

Cash sale: increase cash balance by amount received.

Cash purchase: decrease cash balance by amount paid.

Expense: decrease cash balance by amount paid.

Purchase/sale amount is stored as a positive absolute amount; transaction kind and payment event determine direction. Do not accept arbitrary signed user input.

Opening balance is an initial book-level cash position represented by a dated `OPENING_BALANCE` ledger event. It is not a sale and must be displayed separately in reports. Correct it through the owner reversal workflow; do not edit the event in place.

# 3. Credit sale rules

Credit sale total = value of goods/services sold. Amount received immediately may be zero, partial or full.

Cash balance increases only by the amount actually received at creation. Unpaid amount creates a customer receivable.

Example: sale ₦50,000, received ₦10,000 now → cash inflow ₦10,000; receivable ₦40,000.

Later payment of ₦15,000 → cash inflow ₦15,000; receivable falls to ₦25,000. Do not create a second sale when recording settlement.

# 4. Credit purchase rules

Credit purchase total = value of goods/services acquired. Amount paid immediately may be zero, partial or full.

Cash balance decreases only by the amount actually paid at creation. Unpaid amount creates a supplier payable.

Example: purchase ₦100,000, paid ₦60,000 now → cash outflow ₦60,000; payable ₦40,000.

Later payment of ₦20,000 → cash outflow ₦20,000; payable falls to ₦20,000.

# 5. Settlement and allocation rules

Every settlement must reference one obligation and one book. The settlement amount must be positive and must not exceed outstanding amount unless an explicit overpayment/advance workflow is designed.

Partial payments are first-class records with date, amount, method (optional), remark and actor. They must be idempotent and auditable.

Settlement cannot be edited invisibly. Corrections use a linked, audited compensating reversal. A reversed settlement restores the obligation and offsets its cash movement. Reverse every settlement before reversing its originating credit transaction.

Milestone 3 implementation: the owner can view receivables/payables, record settlements and reverse a mistaken settlement. Representatives cannot view obligations or settlement history and cannot record or reverse settlements. Each settlement has one obligation, a positive amount, effective date, optional method/remark, actor and client operation identifier. The server recalculates outstanding from the immutable events, rejects over-settlement, and serializes concurrent settlement attempts on PostgreSQL.

Define how users handle one payment covering multiple invoices/obligations before implementing bulk allocation. MVP may require one settlement per obligation to keep the workflow simple.

# 6. Refunds, returns and write-offs

These are not explicitly detailed in the client's answers. Do not invent silent behavior. The current owner reversal action corrects a mistaken posted entry and does not define a customer refund or product return workflow. Confirm those exact workflows before release.

Never delete a posted transaction to represent a refund. A refund is a new financial event with a link to the original transaction where possible.

# 7. Balance calculations

Book cash balance = sum(ledger cash events through the selected date), with opening balance events as inflows and linked reversals applying the opposite direction.

Customer receivables = sum(valid credit-sale unpaid amounts) − customer settlements − approved write-offs/reversals.

Supplier payables = sum(valid credit-purchase unpaid amounts) − supplier settlements − approved write-offs/reversals.

Category reports should show sales, purchases and expenses by category, and cash/credit split where meaningful. Avoid calling sales minus purchases “profit” unless inventory cost recognition and accounting rules are implemented.

All date filters must use the transaction/settlement effective date consistently, with a documented business timezone.

# 8. Concurrency and integrity

Create transaction, obligation, initial payment and audit event in a single database transaction.

Lock or version-check an obligation during settlement so two simultaneous payments cannot over-settle it.

Use idempotency keys for every offline-capable create/settlement command. A retried request must return the original result rather than duplicate a financial event.

Recompute or reconcile outstanding amounts from immutable obligation and settlement events; do not trust client-supplied outstanding balances.

# 9. Required financial test cases

Opening balance zero and nonzero; cash sale; cash purchase; expense; credit sale with zero/partial/full immediate payment; credit purchase with zero/partial/full immediate payment; multiple partial settlements; settlement on another date; duplicate retry; concurrent settlements; attempted over-settlement; settlement reversal; representative denial; category/date reports; archived book history. Milestone 3 automated evidence covers partial sale and purchase, duplicate retry, over-settlement, reversed settlement, representative denial, and concurrent PostgreSQL settlements. Full-paid transactions create no obligation; remaining scenario coverage continues with later report and acceptance work.

Representative must not see balances/receivables/payables unless explicitly granted. Financial calculations must remain correct regardless of the actor's UI role.
