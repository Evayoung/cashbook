(() => {
  const DB_NAME = "jhonreal-cashbook-outbox-v1";
  const DB_VERSION = 3;
  const OPERATIONS = "operations";
  const TRANSACTIONS = "transactions";
  const SYNC_STATE = "sync_state";
  const MAX_CACHED_TRANSACTIONS = 250;
  const contextKey = "jhonreal-cashbook-context";
  const root = document.querySelector("[data-offline-user-id], [data-offline-shell]");
  let activeSync = null;

  function setButtonBusy(button, busy, original = null) {
    if (!button) return null;
    if (busy) {
      const markup = button.innerHTML;
      button.disabled = true;
      button.setAttribute("aria-busy", "true");
      button.innerHTML = '<span class="spinner-border spinner-border-sm" aria-hidden="true"></span> ' + markup;
      return markup;
    }
    button.innerHTML = original ?? button.innerHTML;
    button.disabled = false;
    button.removeAttribute("aria-busy");
    return null;
  }

  function localDateString() {
    const now = new Date();
    now.setMinutes(now.getMinutes() - now.getTimezoneOffset());
    return now.toISOString().slice(0, 10);
  }

  function database() {
    return new Promise((resolve, reject) => {
      const request = indexedDB.open(DB_NAME, DB_VERSION);
      request.onupgradeneeded = (event) => {
        const db = request.result;
        if (event.oldVersion < 3) {
          if (db.objectStoreNames.contains(TRANSACTIONS)) db.deleteObjectStore(TRANSACTIONS);
          if (db.objectStoreNames.contains(SYNC_STATE)) db.deleteObjectStore(SYNC_STATE);
        }
        if (!db.objectStoreNames.contains(OPERATIONS)) {
          db.createObjectStore(OPERATIONS, { keyPath: "client_operation_id" });
        }
        if (!db.objectStoreNames.contains(TRANSACTIONS)) {
          db.createObjectStore(TRANSACTIONS, { keyPath: ["user_id", "id"] });
        }
        if (!db.objectStoreNames.contains(SYNC_STATE)) {
          db.createObjectStore(SYNC_STATE, { keyPath: ["user_id", "book_id"] });
        }
      };
      request.onsuccess = () => {
        request.result.onversionchange = () => request.result.close();
        resolve(request.result);
      };
      request.onerror = () => reject(request.error);
      request.onblocked = () => reject(new Error("Close older Cashbook tabs to update offline storage."));
    });
  }

  async function storeGetAll(storeName) {
    const db = await database();
    return new Promise((resolve, reject) => {
      const request = db.transaction(storeName).objectStore(storeName).getAll();
      request.onsuccess = () => resolve(request.result);
      request.onerror = () => reject(request.error);
    });
  }

  async function allOperations(userId) {
    const items = await storeGetAll(OPERATIONS);
    return userId ? items.filter((item) => item.user_id === userId) : items;
  }

  async function saveRecord(storeName, record) {
    const db = await database();
    return new Promise((resolve, reject) => {
      const transaction = db.transaction(storeName, "readwrite");
      transaction.objectStore(storeName).put(record);
      transaction.oncomplete = resolve;
      transaction.onerror = () => reject(transaction.error);
      transaction.onabort = () => reject(transaction.error || new Error("Offline storage was interrupted."));
    });
  }

  async function removeOperation(operationId) {
    const db = await database();
    return new Promise((resolve, reject) => {
      const transaction = db.transaction(OPERATIONS, "readwrite");
      transaction.objectStore(OPERATIONS).delete(operationId);
      transaction.oncomplete = resolve;
      transaction.onerror = () => reject(transaction.error);
    });
  }

  async function syncState(userId, bookId) {
    const db = await database();
    return new Promise((resolve, reject) => {
      const request = db.transaction(SYNC_STATE).objectStore(SYNC_STATE).get([userId, bookId]);
      request.onsuccess = () => resolve(request.result || null);
      request.onerror = () => reject(request.error);
    });
  }

  async function clearUserLocalData(userId) {
    const operations = await allOperations(userId);
    const transactions = (await storeGetAll(TRANSACTIONS)).filter((item) => item.user_id === userId);
    const states = (await storeGetAll(SYNC_STATE)).filter((item) => item.user_id === userId);
    const db = await database();
    return new Promise((resolve, reject) => {
      const transaction = db.transaction([OPERATIONS, TRANSACTIONS, SYNC_STATE], "readwrite");
      for (const item of operations) transaction.objectStore(OPERATIONS).delete(item.client_operation_id);
      for (const item of transactions) {
        transaction.objectStore(TRANSACTIONS).delete([userId, item.id]);
      }
      for (const item of states) {
        transaction.objectStore(SYNC_STATE).delete([userId, item.book_id]);
      }
      transaction.oncomplete = resolve;
      transaction.onerror = () => reject(transaction.error);
      transaction.onabort = () => reject(transaction.error || new Error("Offline cleanup was interrupted."));
    });
  }

  function minorUnits(value, required) {
    const normalized = String(value || "").replaceAll(",", "").trim();
    if (!normalized && !required) return null;
    const match = normalized.match(/^(\d+)(?:\.(\d{1,2}))?$/);
    if (!match) throw new Error("Enter a valid amount with up to two decimal places.");
    const amount = Number(match[1]) * 100 + Number((match[2] || "").padEnd(2, "0"));
    if (!Number.isSafeInteger(amount) || (required && amount <= 0)) {
      throw new Error("Enter a supported amount greater than zero.");
    }
    return amount;
  }

  function quantityValue(value) {
    const normalized = String(value || "").trim();
    if (!normalized) return null;
    if (!/^\d+(?:\.\d{1,3})?$/.test(normalized)) {
      throw new Error("Enter a positive quantity with up to three decimal places.");
    }
    const quantity = Number(normalized);
    if (!Number.isFinite(quantity) || quantity <= 0) {
      throw new Error("Quantity must be greater than zero.");
    }
    return normalized;
  }

  function formOperation(form, bookId, userId, accountIdentifier) {
    const fields = new FormData(form);
    const operationId = String(fields.get("client_operation_id") || crypto.randomUUID().replaceAll("-", ""));
    const amount = minorUnits(fields.get("amount"), true);
    const paid = minorUnits(fields.get("paid_now"), false);
    const quantity = quantityValue(fields.get("quantity"));
    const unitPrice = minorUnits(fields.get("unit_price"), false);
    if ((quantity === null) !== (unitPrice === null)) {
      throw new Error("Enter both quantity and unit price, or leave both blank.");
    }
    if (quantity !== null && Math.round(Number(quantity) * unitPrice) !== amount) {
      throw new Error("Total must equal quantity multiplied by unit price.");
    }
    fields.set("client_operation_id", operationId);
    const idField = form.querySelector('[name="client_operation_id"]');
    if (idField) idField.value = operationId;
    const queuedAt = new Date().toISOString();
    return {
      client_operation_id: operationId,
      user_id: userId,
      account_identifier: accountIdentifier,
      book_id: bookId,
      queued_at: queuedAt,
      status: "pending",
      message: "",
      payload: {
        book_id: bookId,
        client_operation_id: operationId,
        transaction_kind: String(fields.get("transaction_kind")),
        description: String(fields.get("description") || "").trim(),
        amount_minor: amount,
        quantity,
        unit_price_minor: unitPrice,
        paid_now_minor: paid,
        due_date: String(fields.get("due_date") || "") || null,
        transaction_date: String(fields.get("transaction_date") || ""),
        queued_at: queuedAt,
        category_id: String(fields.get("category_id") || "") || null,
        remark: String(fields.get("remark") || "").trim() || null,
      },
    };
  }

  async function csrfToken() {
    const response = await fetch("/api/v1/auth/csrf", { credentials: "same-origin" });
    if (!response.ok) throw new Error("Sign in again before syncing saved entries.");
    return (await response.json()).csrf_token;
  }

  async function cacheTransactions(userId, rows) {
    const db = await database();
    return new Promise((resolve, reject) => {
      const transaction = db.transaction(TRANSACTIONS, "readwrite");
      const store = transaction.objectStore(TRANSACTIONS);
      for (const row of rows) store.put({ ...row, user_id: userId });
      const request = store.getAll();
      request.onsuccess = () => {
        const forUser = request.result
          .filter((item) => item.user_id === userId)
          .sort((a, b) => String(b.created_at).localeCompare(String(a.created_at)));
        for (const item of forUser.slice(MAX_CACHED_TRANSACTIONS)) {
          store.delete([userId, item.id]);
        }
      };
      request.onerror = () => reject(request.error);
      transaction.oncomplete = resolve;
      transaction.onerror = () => reject(transaction.error);
      transaction.onabort = () => reject(transaction.error || new Error("Offline cache update was interrupted."));
    });
  }

  async function pushPending(userId) {
    while (true) {
      const queued = (await allOperations(userId)).filter((item) => item.status === "pending");
      if (!queued.length) return;
      const token = await csrfToken();
      const response = await fetch("/api/v1/sync/push", {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json", "X-CSRF-Token": token },
        body: JSON.stringify({
          operations: queued.slice(0, 100).map((item) => ({
            ...item.payload,
            queued_at: item.payload.queued_at || item.queued_at,
          })),
        }),
      });
      if (!response.ok) {
        throw new Error(response.status === 401
          ? "Sign in again to sync saved entries."
          : "Sync could not finish. Saved entries are still on this device.");
      }
      const result = await response.json();
      for (const item of result.results) {
        if (item.status === "accepted" || item.status === "replayed") {
          await removeOperation(item.client_operation_id);
        } else {
          const existing = queued.find((entry) => entry.client_operation_id === item.client_operation_id);
          if (existing) {
            existing.status = "rejected";
            existing.message = item.message || "The server rejected this entry.";
            await saveRecord(OPERATIONS, existing);
          }
        }
      }
    }
  }

  async function pullPage(userId, bookId) {
    if (!bookId) return null;
    const state = await syncState(userId, bookId);
    const params = new URLSearchParams({ book_id: bookId, limit: "100" });
    if (state?.cursor) params.set("cursor", state.cursor);
    const response = await fetch(`/api/v1/sync/pull?${params}`, { credentials: "same-origin" });
    if (!response.ok) {
      throw new Error(response.status === 401
        ? "Sign in again before pulling ledger updates."
        : response.status === 403 || response.status === 404
          ? "This account no longer has access to pull this cashbook. Review saved entries before removing them."
          : "Ledger updates could not be downloaded. Saved entries remain on this device.");
    }
    const page = await response.json();
    await cacheTransactions(userId, page.transactions);
    const nextState = {
      book_id: bookId,
      user_id: userId,
      cursor: page.next_cursor,
      has_more: page.has_more,
      last_sync_at: new Date().toISOString(),
    };
    await saveRecord(SYNC_STATE, nextState);
    return nextState;
  }

  async function sync(userId, bookId) {
    if (activeSync) return activeSync;
    activeSync = (async () => {
      await pushPending(userId);
      let state = null;
      for (let page = 0; page < 5; page += 1) {
        state = await pullPage(userId, bookId);
        if (!state?.has_more) break;
      }
      return state;
    })();
    try {
      return await activeSync;
    } finally {
      activeSync = null;
    }
  }

  function addRemoveButton(row, item, onChange) {
    const clear = document.createElement("button");
    clear.type = "button";
    clear.className = "secondary-button offline-remove-button";
    clear.textContent = "Remove from this device";
    clear.addEventListener("click", async () => {
      const label = item.payload?.description || "this saved entry";
      if (!window.confirm(`Remove ${label} from this device? It will not be sent to the server.`)) return;
      try {
        await removeOperation(item.client_operation_id);
        await onChange();
      } catch {
        row.setAttribute("role", "alert");
        row.append(document.createTextNode(" Offline storage could not be updated; the entry remains saved."));
      }
    });
    row.append(clear);
  }

  async function renderCachedTransactions(userId, bookId) {
    const list = document.querySelector("[data-offline-ledger-list]");
    if (!list) return;
    const records = (await storeGetAll(TRANSACTIONS))
      .filter((item) => item.user_id === userId && item.book_id === bookId)
      .sort((a, b) => String(b.created_at).localeCompare(String(a.created_at)))
      .slice(0, 10);
    list.replaceChildren();
    if (!records.length) {
      const empty = document.createElement("p");
      empty.textContent = "Previously synced ledger activity will appear here when available.";
      list.append(empty);
      return;
    }
    for (const item of records) {
      const row = document.createElement("article");
      row.className = "offline-ledger-row";
      const copy = document.createElement("span");
      const title = document.createElement("strong");
      title.textContent = item.description;
      const meta = document.createElement("small");
      meta.textContent = `${item.transaction_kind} · ${item.transaction_date}`;
      copy.append(title, meta);
      const amount = document.createElement("strong");
      amount.textContent = `${item.reversal_of_transaction_id ? "Reversal · " : ""}₦${(item.amount_minor / 100).toLocaleString("en-NG", { minimumFractionDigits: 2 })}`;
      row.append(copy, amount);
      list.append(row);
    }
  }

  async function renderOutbox(userId, bookId) {
    const statusRegion = document.querySelector("[data-outbox-status]");
    if (!statusRegion || !userId) return;
    const items = await allOperations(userId);
    const pending = items.filter((item) => item.status === "pending").length;
    const rejected = items.filter((item) => item.status === "rejected").length;
    const state = bookId ? await syncState(userId, bookId) : null;
    const summary = document.createElement("p");
    summary.textContent = pending
      ? `${pending} saved entr${pending === 1 ? "y is" : "ies are"} waiting to sync.`
      : items.length
        ? `${items.length} saved entr${items.length === 1 ? "y needs" : "ies need"} review or removal.`
        : "No entries are waiting to sync.";
    if (state?.last_sync_at) {
      summary.textContent += ` Last server sync: ${new Date(state.last_sync_at).toLocaleString()}.`;
      if (state.has_more) summary.textContent += " More ledger history is available; sync again to continue.";
    }
    statusRegion.replaceChildren(summary);
    for (const item of items) {
      const row = document.createElement("div");
      row.className = "offline-queue-row";
      if (item.status === "rejected") row.setAttribute("role", "alert");
      const copy = document.createElement("span");
      copy.textContent = item.status === "rejected"
        ? `Not synced: ${item.payload.description}. ${item.message}`
        : `Saved on this device: ${item.payload.description}.`;
      row.append(copy);
      addRemoveButton(row, item, () => renderOutbox(userId, bookId));
      statusRegion.append(row);
    }
    if (document.querySelector("[data-offline-ledger-list]")) {
      await renderCachedTransactions(userId, bookId);
    }
    return { pending, rejected };
  }

  async function renderLoginOutbox(statusRegion) {
    if (!statusRegion) return;
    const items = await allOperations(null);
    statusRegion.replaceChildren();
    if (!items.length) return;
    const heading = document.createElement("p");
    heading.textContent = "This browser has saved offline entries. Sync them with their account or remove them before switching accounts.";
    statusRegion.append(heading);
    for (const item of items) {
      const row = document.createElement("div");
      row.className = "offline-queue-row";
      const copy = document.createElement("span");
      copy.textContent = `${item.account_identifier || "Signed-in account"} · ${item.payload.description} · ${item.status}`;
      row.append(copy);
      addRemoveButton(row, item, () => renderLoginOutbox(statusRegion));
      statusRegion.append(row);
    }
  }

  async function bootLoginPage() {
    const forms = document.querySelectorAll('form[action="/login"], form[action="/register"]');
    if (!forms.length) return;
    let statusRegion = document.querySelector("[data-login-outbox]");
    if (!statusRegion) {
      statusRegion = document.createElement("div");
      statusRegion.dataset.loginOutbox = "";
      statusRegion.setAttribute("role", "status");
      statusRegion.setAttribute("aria-live", "polite");
      forms[0].prepend(statusRegion);
    }
    try {
      await renderLoginOutbox(statusRegion);
    } catch {
      statusRegion.textContent = "Offline storage could not be checked. Sign-in and account changes are paused to protect saved entries on this device. Restore browser storage and retry.";
    }
    forms.forEach((form) => {
      form.addEventListener("submit", async (event) => {
        event.preventDefault();
        try {
          const items = await allOperations(null);
          const identifier = String(new FormData(form).get("identifier") || "").trim().toLowerCase();
          const context = JSON.parse(localStorage.getItem(contextKey) || "{}");
          const mismatched = items.filter((item) => {
            const account = String(item.account_identifier || context.account_identifier || "").toLowerCase();
            return !account || account !== identifier;
          });
          if (mismatched.length) {
            statusRegion.textContent = "Saved entries belong to another account. Sign in to that account to sync them, or remove each entry from this device first.";
            await renderLoginOutbox(statusRegion);
            return;
          }
          HTMLFormElement.prototype.submit.call(form);
        } catch {
          statusRegion.textContent = "Offline storage could not be checked. Sign-in and account changes are paused to protect saved entries on this device. Restore browser storage and retry.";
        }
      });
    });
  }

  async function queueForm(form, userId, bookId, accountIdentifier) {
    try {
      const existing = await allOperations(userId);
      if (existing.length >= 250) throw new Error("This device has reached the 250-entry offline limit. Sync or remove saved entries first.");
      const operation = formOperation(form, bookId, userId, accountIdentifier);
      await saveRecord(OPERATIONS, operation);
      form.reset();
      const dateField = form.querySelector('[name="transaction_date"]');
      if (dateField) dateField.value = localDateString();
      const operationField = form.querySelector('[name="client_operation_id"]');
      if (operationField) operationField.value = crypto.randomUUID().replaceAll("-", "");
      if (navigator.onLine) {
        try { await sync(userId, bookId); } catch { /* keep the durable local record for a later retry */ }
      }
      await renderOutbox(userId, bookId);
      window.cashbookToast?.(navigator.onLine ? "Entry saved. Sync status is shown below." : "Entry saved on this device and will sync when online.", "success");
    } catch (error) {
      const region = document.querySelector("[data-outbox-status]");
      if (region) region.textContent = error.message || "This entry could not be saved on the device.";
      window.cashbookToast?.(error.message || "This entry could not be saved on the device.", "danger");
    }
  }

  async function bootWorkspace() {
    const userId = root.dataset.offlineUserId;
    const bookId = root.dataset.offlineBookId;
    const accountIdentifier = (root.dataset.offlineAccount || "").trim().toLowerCase();
    let context = {};
    try { context = JSON.parse(localStorage.getItem(contextKey) || "{}"); } catch { /* use empty context */ }
    if (root.hasAttribute("data-offline-shell")) {
      root.dataset.offlineUserId = context.user_id || "";
      root.dataset.offlineBookId = context.book_id || "";
      root.dataset.offlineAccount = context.account_identifier || "";
      const bookLabel = document.querySelector("[data-offline-book-label]");
      if (bookLabel) bookLabel.textContent = context.book_name || "No cashbook was saved on this device";
      const dateField = document.querySelector('form.entry-form [name="transaction_date"]');
      if (dateField && !dateField.value) dateField.value = localDateString();
    } else if (userId) {
      localStorage.setItem(contextKey, JSON.stringify({
        user_id: userId,
        account_identifier: accountIdentifier,
        book_id: bookId,
        book_name: document.querySelector(".cash-overview h2")?.textContent?.trim() || "Cashbook",
      }));
    }
    const currentUserId = root.dataset.offlineUserId;
    const currentBookId = root.dataset.offlineBookId;
    if (!currentUserId) {
      const region = document.querySelector("[data-outbox-status]");
      if (region) region.textContent = "Sign in to review saved entries from this device.";
      await bootLoginPage();
      return;
    }

    document.querySelectorAll("form.entry-form").forEach((form) => {
      form.addEventListener("submit", async (event) => {
        event.preventDefault();
        if (!form.reportValidity()) return;
        const submitButton = event.submitter || form.querySelector('button[type="submit"]');
        const original = setButtonBusy(submitButton, true);
        try {
          if (!navigator.onLine) {
            await queueForm(form, currentUserId, currentBookId, root.dataset.offlineAccount || accountIdentifier);
            return;
          }
          const body = new URLSearchParams(new FormData(form));
          try {
            const response = await fetch(form.action, {
              method: "POST",
              credentials: "same-origin",
              headers: { "Content-Type": "application/x-www-form-urlencoded" },
              body,
            });
            if (!response.ok || /\/(login|register)(?:\?|$)/.test(response.url)) {
              throw new Error(response.status >= 500
                ? "The server could not save this entry."
                : "Your session may have expired. Sign in and review the entry before trying again.");
            }
            window.location.assign(response.url || "/workspace");
          } catch (error) {
            if (!(error instanceof TypeError) && navigator.onLine) {
              const message = error instanceof Error ? error.message : "This entry could not be saved.";
              const region = document.querySelector("[data-outbox-status]");
              if (region) region.textContent = message;
              window.cashbookToast?.(message, "danger");
              return;
            }
            await queueForm(form, currentUserId, currentBookId, root.dataset.offlineAccount || accountIdentifier);
          }
        } finally {
          if (submitButton?.isConnected) setButtonBusy(submitButton, false, original);
        }
      });
    });

    document.querySelectorAll("[data-sync-outbox]").forEach((button) => {
      button.addEventListener("click", async () => {
        const original = setButtonBusy(button, true);
        try {
          const state = await sync(currentUserId, currentBookId);
          const counts = await renderOutbox(currentUserId, currentBookId);
          const region = document.querySelector("[data-outbox-status]");
          if (region) region.dataset.syncResult = state?.has_more ? "more-available" : "complete";
          if (counts.rejected) {
            const unit = counts.rejected === 1 ? "entry needs" : "entries need";
            window.cashbookToast?.(counts.rejected + " saved " + unit + " review in the sync list.", "warning");
          } else {
            window.cashbookToast?.(state?.has_more ? "Sync completed. More history is available; sync again to continue." : "Saved entries and recent activity are up to date.", "success");
          }
        } catch (error) {
          const region = document.querySelector("[data-outbox-status]");
          if (region) region.textContent = error.message;
          window.cashbookToast?.(error.message, "danger");
        } finally {
          setButtonBusy(button, false, original);
        }
      });
    });

    document.querySelectorAll('form[action="/logout"]').forEach((form) => {
      form.addEventListener("submit", async (event) => {
        event.preventDefault();
        const button = form.querySelector('button[type="submit"]');
        const original = setButtonBusy(button, true);
        try {
          const items = await allOperations(currentUserId);
          if (items.length) {
            const region = document.querySelector("[data-outbox-status]");
            if (region) region.textContent = "Review, sync or remove every saved entry before signing out. Unsynced entries stay only on this device.";
            setButtonBusy(button, false, original);
            return;
          }
          await clearUserLocalData(currentUserId);
          const context = JSON.parse(localStorage.getItem(contextKey) || "{}");
          if (context.user_id === currentUserId) localStorage.removeItem(contextKey);
          HTMLFormElement.prototype.submit.call(form);
        } catch {
          const region = document.querySelector("[data-outbox-status]");
          if (region) region.textContent = "Offline storage could not be checked or cleared. Sign-out is paused to protect saved records.";
          setButtonBusy(button, false, original);
        }
      });
    });

    await renderOutbox(currentUserId, currentBookId);
    if (navigator.onLine) {
      try { await sync(currentUserId, currentBookId); await renderOutbox(currentUserId, currentBookId); }
      catch { /* keep local entries visible and allow manual retry */ }
    }
    window.addEventListener("online", async () => {
      try { await sync(currentUserId, currentBookId); await renderOutbox(currentUserId, currentBookId); }
      catch { await renderOutbox(currentUserId, currentBookId); }
    });
  }

  async function boot() {
    if (!root) {
      await bootLoginPage();
      return;
    }
    try {
      await bootWorkspace();
    } catch {
      const region = document.querySelector("[data-outbox-status]");
      if (region) region.textContent = "Offline storage is unavailable in this browser. Online entries still work; offline capture is disabled.";
    }
  }

  if ("serviceWorker" in navigator) {
    window.addEventListener("load", () => {
      navigator.serviceWorker.register("/sw.js?v=20261230-m6-5", {
        scope: "/",
        updateViaCache: "none",
      }).then((registration) => {
        registration.update();
        if (registration.waiting) registration.waiting.postMessage({ type: "SKIP_WAITING" });
        registration.addEventListener("updatefound", () => {
          const worker = registration.installing;
          worker?.addEventListener("statechange", () => {
            if (worker.state === "installed" && navigator.serviceWorker.controller) {
              worker.postMessage({ type: "SKIP_WAITING" });
            }
          });
        });
      }).catch(() => {});
    });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot, { once: true });
  else boot();
})();
