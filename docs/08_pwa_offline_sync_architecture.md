**JHONREAL CASHBOOK**

PWA Offline & Synchronization Architecture

*Document 08 of 10 \| Offline-first behavior and data safety*

Prepared from the client's original brief, prior project discussion and submitted final requirements confirmation (28 December 2026).

# 1. Product requirement

The application is a responsive, installable PWA and must support offline use. Users should be able to create permitted records while disconnected and synchronize when connectivity returns.

Offline support is not permission to operate indefinitely without server confirmation. The system must communicate local/pending status and apply server authorization when operations synchronize.

# 2. Recommended client architecture

Use a service worker for application-shell caching and static assets. Use IndexedDB for structured offline records, outbox operations, sync cursors and limited reference data.

Cache only the minimum data required for the signed-in user's permitted workflow. Never cache owner financial summaries on a representative device.

Keep server-rendered pages/HTMX interactions as the primary online experience if using FastHTML/Faststrap, while adding focused client-side JavaScript for IndexedDB, service worker and synchronization. Offline operation cannot depend on an HTMX request succeeding.

# 3. Offline transaction lifecycle

User creates an entry offline → validate locally → assign stable client-generated operation ID → persist entry and outbox item atomically in IndexedDB → display Pending sync.

When online, push queued operations with idempotency keys → server authenticates user, rechecks membership/permissions, validates business rules and applies operation in a database transaction → server returns canonical ID and status → client marks operation synced.

On timeout/retry, reuse the same operation ID. Never generate a new ID for a retry of the same action.

Pull permitted server changes using cursor-based synchronization. Apply only changes the user is authorized to access.

# 4. Conflict strategy

Financial creates should be append-oriented and idempotent; two independently created entries are two events, not a last-write-wins conflict.

Mutable metadata such as category names or business descriptions can use optimistic concurrency/version checks.

Posted transaction edits, settlement changes and sensitive operations should go through approval and version checks. Never silently overwrite financial history.

If a category is archived or permission is revoked while a device is offline, synchronization must reject or route the operation to a clear resolution state; do not silently assign a different category or bypass revocation.

# 5. Offline access and representative privacy

Do not download balances, report datasets, receivables/payables or financial summary aggregates to a representative device by default.

Offline representative views may show the operational records necessary to record work, but must not reveal aggregate book financial position. Carefully review whether individual transaction amounts are necessary for the representative's assigned task; the client only explicitly prohibited overall balances and summaries.

On logout, account switch, membership revocation or device removal, clear protected local data and invalidate local session state. A device that remains offline cannot learn of revocation until reconnecting; communicate this residual risk and define local data expiry.

# 6. Offline window and data safety policy

Do not choose an arbitrary number of offline days without testing. Establish a product policy based on the maximum expected outage, device storage, business risk and backup cadence.

The implementation currently permits queued record capture during temporary outages and defaults `OFFLINE_OPERATION_MAX_AGE_DAYS` to 30 (configurable from 1 to 365). This is an engineering default, not a formally confirmed client retention policy. Product ownership should confirm the accepted maximum outage and stale-session behavior before public launch. Require periodic successful synchronization for backup and permission refresh; warn users as the last successful sync ages; block or restrict high-risk operations after a configurable stale-session threshold.

Opening balance changes, membership/permission changes, approvals and settlement corrections should require server confirmation. Do not allow an offline device to locally approve sensitive actions.

Provide a visible last-synced timestamp, pending-operation count, retry action and export/support diagnostics that do not expose secrets.

# 7. Service worker and PWA requirements

Provide a web app manifest with app name, icons, theme colors, display mode and start URL. Ensure HTTPS in production.

Version the service-worker cache and provide safe update activation so users do not lose unsynchronized work during an app update.

Do not cache authenticated API responses indiscriminately. Use explicit cache rules and clear private caches on logout.

Test installability and offline shell behavior on supported Android browsers and desktop browsers. iOS PWA behavior should be tested separately and documented.

# 8. Synchronization test scenarios

Offline create followed by successful sync; repeated push after timeout; duplicate operation ID; device restart with pending queue; two devices creating independent transactions; stale category; revoked membership; expired session; server validation rejection; partial network loss; service-worker update with pending data; logout with pending queue; low storage.

Verify that each accepted operation appears exactly once, each rejected operation remains understandable to the user, and no unauthorized data is downloaded.

# 9. Current implementation status (30 December 2026)

The app now caches a versioned static shell and a dedicated offline capture page. The active workspace stores the signed-in user's ID, normalized login identifier and selected book identifiers in browser local storage so the cached page can offer the same book when the network is unavailable. Supported offline writes are sale, purchase and expense transactions without a category; transaction fields are validated locally and stored in an IndexedDB outbox with a stable operation ID and UTC queue timestamp. The IndexedDB schema also keeps recently pulled authorized ledger rows and the per-book cursor.

`POST /api/v1/sync/push` accepts up to 100 operations per request. It calls the same transaction service used online, rechecks membership and permission, rejects capture times more than five minutes in the future or older than `OFFLINE_OPERATION_MAX_AGE_DAYS` (default 30), and returns `accepted`, `replayed` or `rejected` for each operation. Accepted/replayed items are removed from the local outbox. Rejected items remain visible until the user explicitly removes them. The browser retries when connectivity returns and also offers a manual sync action.

`GET /api/v1/sync/pull` takes a `book_id`, optional opaque book-bound cursor, and a 1-100 page limit. Server-side active membership and `transaction.view` authorization are checked on every page. Rows sort by server creation timestamp and ID; the cursor advances safely through equal timestamps. Non-owner visibility omits opening balances and any linked opening-balance reversal. The service worker does not cache authenticated responses; authorized pull rows are stored in IndexedDB for the offline shell.

Authenticated HTML, reports and APIs are never cached. Versioned CSS/JavaScript revalidate while online and fall back to the matching service-worker cache when offline. The service worker uses a versioned cache and activates updates without deleting the IndexedDB outbox.

Browser verification on the local development server covered capture from an already-open workspace while offline, navigation to the cached fallback after offline reload, capture from that fallback, reconnect and manual sync, and confirmation that each entry appeared exactly once. Automated API checks cover duplicate replay, mixed rejected/accepted batches, role reauthorization, and CSRF-protected push.

Logout is blocked while pending or rejected entries remain, and a different-account login/registration is blocked until those entries are synced or deliberately removed. Sign-in/account changes fail closed when IndexedDB cannot be inspected. A clean logout removes that user's local outbox, cached ledger rows and cursor state. Each book pull keeps a last-sync timestamp and whether another page is available. Offline storage is bounded at 250 queued operations; the synced ledger cache is separately capped at 250 rows per user. Quota failures are surfaced without discarding earlier records. IndexedDB contents are not encrypted by this app; anyone using the same browser profile may see local transaction details. A disconnected device cannot learn that permissions were revoked until it reconnects, at which point the server rejects the write or pull.

IndexedDB schema version 3 keys cached transactions by user and transaction ID, and sync state by user and book. The schema upgrade deliberately preserves queued operations while replacing user-unscoped cached rows and cursors. Browser checks exercised upgrade preservation, account isolation, the 250-row pruning bound, and clean-sign-out cleanup. The service worker uses a versioned offline-shell URL as well as versioned assets so an older worker cache cannot supply a stale offline page during an update.

Local automation and browser coverage do not replace Android/iOS real-device acceptance. Device enrollment/removal and remote wipe are outside this browser-local design. Users should sync before signing out; on a lost device, membership revocation prevents the next server sync but cannot erase data already stored offline. See the [Quality and Deployment Handover](10_quality_acceptance_deployment_handover.md) for exact current test results and the hosted deployment boundary.
