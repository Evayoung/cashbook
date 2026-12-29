**JHONREAL CASHBOOK**

Information Architecture & User Flows

*Document 03 of 10 \| Navigation and interaction model*

Prepared from the client's original brief, prior project discussion and submitted final requirements confirmation (28 December 2026).

# 1. Navigation hierarchy

Unauthenticated area: welcome/landing, sign up, sign in, forgot password, reset password and contact verification.

Authenticated workspace: business selector, business overview, book selector, book dashboard, transaction list, add transaction, categories, credit accounts/obligations, reports, members/permissions, approval inbox and account settings.

Business context must remain visible so users understand which business and book they are operating in. Avoid mixing records from separate books.

# 2. Owner journey

Register or sign in → create business → create first book → optionally enter opening balance → add categories → record sale/purchase/expense → review book balance and recent activity → filter/report → download PDF.

Owner can add a partner or representative, choose the business, assign permissions and revoke access.

Owner receives approval requests, reviews the proposed change and its impact, then approves or rejects. Approval must be explicit and attributable.

# 3. Representative journey

Accept invitation and authenticate → open assigned business/book → see only permitted operational screens → create a sale, purchase, expense or credit entry where granted → see a clear save/sync status.

Representative does not see overall book balance, financial summary widgets, category financial totals or report exports unless a separately granted permission explicitly permits it. The confirmed default is no summary visibility.

When attempting a protected edit/delete, representative submits a change request with reason and proposed values. The record remains unchanged until approval.

# 4. Partner journey

Owner invites partner → partner accepts → owner selects permissions → partner sees only the business/book resources allowed by those permissions.

Partner permissions are granular and owner-controlled. A partner may receive broad operational access, but ownership transfer, removal of the original owner, security-critical settings and platform administration remain protected.

Permission changes and partner actions are audited. The interface should show the partner their effective permissions.

# 5. Transaction entry interaction

Choose transaction type: Sale, Purchase or Expense. For credit-capable sale/purchase, choose cash, credit or partial payment.

Select a category or create a permitted category; enter a plain-language description; quantity and unit price are available as simple fields; calculate total automatically. Provide a direct total-amount path if product design confirms it is simpler for the target user.

Choose transaction date (default to today), optional remark and optional counterparty for credit transactions. Review amount and payment status before saving.

Show a concise confirmation and updated transaction history. For offline writes, clearly label the entry as pending synchronization rather than falsely indicating server acceptance.

# 6. Approval workflow

Protected action initiated → validate request locally → create approval request (or queue it offline) → notify authorized owner/approver → approver views original record, proposed change, requester and reason → approve/reject → server applies approved mutation atomically → audit event recorded → requester sees outcome.

Offline approval requests remain pending until synchronized. A local representative device must not assume approval occurred while offline.

Define which actions require approval in policy configuration: edit/delete transaction, modify opening balance, alter membership/permissions, archive book/business and adjust credit settlement. Owner can approve or reject; partner approval authority depends on explicit permission.

# 7. Empty, error and status states

Empty business/book: explain the next action and offer create flow.

Empty ledger: show opening balance if present and a clear add-entry action.

Offline: persistent connection indicator and pending count; never hide unsynchronized work.

Sync conflict: show a human-readable resolution state; do not silently overwrite financial data.

Permission denied: explain that the user lacks access and, where appropriate, provide a request-access or request-approval action.

Failed PDF or recovery delivery: provide retry and support guidance without exposing secrets.

# 8. UX principles

Mobile-first, accessible contrast, readable currency formatting, clear positive/negative direction and minimal steps for a routine entry.

Use plain language: “Money received”, “Money paid”, “Customer owes”, “We owe supplier” where helpful; keep technical accounting terminology out of everyday screens.

Keep the primary action obvious. Do not overload the home dashboard with analytics that a representative is not authorized to see.

All navigation and UI visibility are convenience layers; the backend remains the authority for access.
