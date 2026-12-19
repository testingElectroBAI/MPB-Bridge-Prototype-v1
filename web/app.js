"use strict";

const TOKEN_KEY = "mpbBridge.dashboardToken";
const PAGE_SIZE = 100;
const REFRESH_MS = 15000;

const ui = {
  status: document.querySelector("#connection-status"),
  pairView: document.querySelector("#pair-view"),
  pairForm: document.querySelector("#pair-form"),
  pairCode: document.querySelector("#pair-code"),
  pairButton: document.querySelector("#pair-button"),
  pairMessage: document.querySelector("#pair-message"),
  inbox: document.querySelector("#inbox-view"),
  detail: document.querySelector("#detail-view"),
  detailContent: document.querySelector("#detail-content"),
  list: document.querySelector("#record-list"),
  summary: document.querySelector("#result-summary"),
  lastUpdated: document.querySelector("#last-updated"),
  empty: document.querySelector("#empty-state"),
  error: document.querySelector("#error-state"),
  errorCopy: document.querySelector("#error-copy"),
  loadMore: document.querySelector("#load-more"),
  back: document.querySelector("#back-button"),
  search: document.querySelector("#search-input"),
  type: document.querySelector("#type-filter"),
  method: document.querySelector("#method-filter"),
  lock: document.querySelector("#lock-button"),
  refresh: document.querySelector("#refresh-button"),
  retry: document.querySelector("#retry-button"),
};

let offset = 0;
let shown = 0;
let requestSerial = 0;
let searchTimer;

class ApiError extends Error {
  constructor(status) {
    super(`Bridge returned ${status}`);
    this.status = status;
  }
}

function setStatus(message, state = "") {
  ui.status.textContent = message;
  ui.status.className = `connection-status${state ? ` ${state}` : ""}`;
}

function authHeaders(extra = {}) {
  const headers = new Headers(extra);
  const token = localStorage.getItem(TOKEN_KEY);
  if (token) headers.set("Authorization", `Bearer ${token}`);
  return headers;
}

async function api(path, options = {}) {
  const response = await fetch(path, { ...options, headers: authHeaders(options.headers) });
  if (!response.ok) throw new ApiError(response.status);
  return response.status === 204 ? null : response.json();
}

function showPairing(message = "") {
  ui.inbox.hidden = true;
  ui.detail.hidden = true;
  ui.pairView.hidden = false;
  ui.lock.hidden = true;
  ui.pairMessage.textContent = message;
  ui.pairMessage.classList.remove("error");
  setStatus("PC service is ready", "online");
}

function showPairingError(message) {
  ui.pairMessage.textContent = message;
  ui.pairMessage.classList.add("error");
}

async function connectDashboard() {
  setStatus("Checking this PC…");
  try {
    const health = await fetch("/api/health", { cache: "no-store" });
    if (!health.ok) throw new Error("The PC service returned an error.");
  } catch {
    showPairing("Start the MPB Bridge service on this PC, then reload this page.");
    setStatus("PC service is unavailable", "offline");
    return;
  }

  if (!localStorage.getItem(TOKEN_KEY)) {
    showPairing();
    return;
  }
  ui.pairView.hidden = true;
  ui.detail.hidden = true;
  ui.inbox.hidden = false;
  ui.lock.hidden = false;
  setStatus("Connected to this PC", "online");
  await loadCaptures(false, true);
}

ui.pairForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const code = ui.pairCode.value.trim();
  if (!code) return;
  ui.pairButton.disabled = true;
  ui.pairButton.textContent = "Connecting…";
  ui.pairMessage.textContent = "Using this one-time code to pair the dashboard.";
  try {
    const paired = await api("/api/pair", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ pairing_code: code, device_name: "MPB Bridge dashboard", device_role: "dashboard" }),
    });
    localStorage.setItem(TOKEN_KEY, paired.access_token);
    ui.pairCode.value = "";
    await connectDashboard();
  } catch (error) {
    showPairingError(error instanceof ApiError && error.status === 401
      ? "That code is invalid, expired, used, or was created for a companion phone. Create a fresh dashboard code on this PC."
      : "Pairing failed. Check that the PC service is running and try a fresh code.");
  } finally {
    ui.pairButton.disabled = false;
    ui.pairButton.textContent = "Connect dashboard";
  }
});

function currentFilters() {
  return {
    q: ui.search.value.trim(),
    record_type: ui.type.value,
    capture_method: ui.method.value,
  };
}

function captureSource(record) {
  if (record.capture_method === "notification") return "School app notification";
  if (record.capture_method === "share") return "Shared by you";
  if (record.capture_method === "document") return "Imported document";
  return "Manual record";
}

function recordTypeLabel(record) {
  return record.record_type === "other" ? "Other / unclassified" : record.record_type;
}

function localTime(value) {
  if (!value) return "Time unavailable";
  const date = new Date(value);
  return Number.isNaN(date.valueOf()) ? "Time unavailable" : date.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}

function makeText(tag, className, value) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  node.textContent = value;
  return node;
}

function makeRecordRow(record) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = "record-row";
  button.setAttribute("aria-label", `Open ${record.title || "captured school update"}`);

  const main = document.createElement("span");
  main.className = "record-main";
  main.append(makeText("span", "record-title", record.title || "Untitled school update"));
  const snippet = (record.raw_text || "").replace(/\s+/g, " ").trim();
  main.append(makeText("span", "record-snippet", snippet || "No readable notification text was available"));

  const origin = document.createElement("span");
  origin.className = "record-origin";
  origin.append(makeText("strong", "", captureSource(record)));
  const classification = record.confidence > 0
    ? "Heuristic keyword match"
    : "Unclassified";
  origin.append(makeText("span", "", `${recordTypeLabel(record)} · ${classification}`));
  if (record.attachments.length) {
    origin.lastChild.append(document.createTextNode(` · ${record.attachments.length} attachment${record.attachments.length === 1 ? "" : "s"}`));
  }

  const time = document.createElement("span");
  time.className = "record-time";
  time.append(makeText("span", "received-mark", "RECEIVED"));
  time.append(document.createElement("br"));
  time.append(document.createTextNode(localTime(record.captured_at)));

  const sync = document.createElement("span");
  sync.className = "record-sync";
  sync.append(makeText("strong", "saved-state", "Saved on this PC"));
  sync.append(makeText("span", "", `Received ${localTime(record.received_at)}`));

  button.append(main, origin, time, sync);
  button.addEventListener("click", () => openDetails(record));
  return button;
}

function skeletonRows() {
  const fragment = document.createDocumentFragment();
  for (let i = 0; i < 4; i += 1) {
    const row = document.createElement("div");
    row.className = "skeleton-row";
    row.setAttribute("aria-hidden", "true");
    row.append(makeText("span", "skeleton-line", ""));
    row.append(makeText("span", "skeleton-cell", ""));
    row.append(makeText("span", "skeleton-cell", ""));
    row.append(makeText("span", "skeleton-cell", ""));
    fragment.append(row);
  }
  return fragment;
}

async function loadCaptures(append = false, quiet = false) {
  const serial = ++requestSerial;
  ui.error.hidden = true;
  ui.empty.hidden = true;
  ui.list.setAttribute("aria-busy", "true");
  if (!append && !quiet) ui.list.replaceChildren(skeletonRows());
  if (!quiet) ui.summary.textContent = append ? "Loading older updates…" : "Loading captured updates…";
  const filters = currentFilters();
  const params = new URLSearchParams({ limit: String(PAGE_SIZE), offset: String(append ? offset : 0) });
  Object.entries(filters).forEach(([key, value]) => { if (value) params.set(key, value); });

  try {
    const records = await api(`/api/captures?${params.toString()}`, { cache: "no-store" });
    if (serial !== requestSerial) return;
    if (!append) {
      ui.list.replaceChildren();
      offset = 0;
      shown = 0;
    }
    const fragment = document.createDocumentFragment();
    records.forEach((record) => fragment.append(makeRecordRow(record)));
    ui.list.append(fragment);
    offset += records.length;
    shown += records.length;
    ui.empty.hidden = shown !== 0;
    ui.summary.textContent = shown === 0 ? "No matching updates" : `Showing ${shown} captured update${shown === 1 ? "" : "s"}`;
    ui.lastUpdated.textContent = `Checked ${new Date().toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" })} · refreshes automatically`;
    ui.loadMore.hidden = records.length < PAGE_SIZE;
    setStatus("Connected to this PC", "online");
  } catch (error) {
    if (serial !== requestSerial) return;
    if (error instanceof ApiError && error.status === 401) {
      localStorage.removeItem(TOKEN_KEY);
      showPairing("Dashboard access expired or was revoked. Pair it again with a fresh code.");
      return;
    }
    ui.list.replaceChildren();
    ui.error.hidden = false;
    ui.errorCopy.textContent = "Could not load updates from this PC. Check that MPB Bridge is running, then retry.";
    ui.summary.textContent = "Updates are unavailable";
    setStatus("PC service is unavailable", "offline");
  } finally {
    if (serial === requestSerial) ui.list.setAttribute("aria-busy", "false");
  }
}

function appendFact(list, label, value) {
  const wrapper = document.createElement("div");
  wrapper.className = "detail-fact";
  wrapper.append(makeText("dt", "", label), makeText("dd", "", value));
  list.append(wrapper);
}

function openDetails(record) {
  ui.inbox.hidden = true;
  ui.detail.hidden = false;
  ui.detailContent.replaceChildren();

  const title = makeText("h2", "detail-title", record.title || "Untitled school update");
  title.id = "detail-title";
  ui.detailContent.append(title);
  ui.detailContent.append(makeText("p", "detail-subtitle", `${captureSource(record)} · captured ${localTime(record.captured_at)}`));

  const facts = document.createElement("dl");
  facts.className = "detail-facts";
  appendFact(facts, "Record type", recordTypeLabel(record));
  appendFact(facts, "Classification", record.confidence > 0
    ? "Heuristic keyword match · not verified"
    : "Unclassified · no fields inferred");
  appendFact(facts, "Capture method", record.capture_method);
  appendFact(facts, "Captured at", localTime(record.captured_at));
  appendFact(facts, "Received by PC", localTime(record.received_at));
  appendFact(facts, "Sync status", "Saved on this PC");
  if (record.source_package) appendFact(facts, "Source package", record.source_package);
  const receiptFact = document.createElement("div");
  receiptFact.className = "detail-fact";
  receiptFact.append(makeText("dt", "", "PC sync state"));
  receiptFact.append(makeText("dd", "receipt-stamp", "Received on PC"));
  facts.append(receiptFact);
  ui.detailContent.append(facts);

  if (record.capture_method === "notification") {
    const fields = document.createElement("section");
    fields.className = "detail-section";
    fields.append(makeText("h3", "", "Original notification fields"));
    [["Title", record.title], ["Text", record.text], ["Expanded text", record.big_text]].forEach(([label, value]) => {
      const block = document.createElement("div");
      block.className = "original-field";
      block.append(makeText("strong", "", label));
      block.append(makeText("pre", "original-copy", value ?? "Not provided by the notification"));
      fields.append(block);
    });
    ui.detailContent.append(fields);
  } else {
    const original = document.createElement("section");
    original.className = "detail-section";
    original.append(makeText("h3", "", "Captured text"));
    original.append(makeText("pre", "original-copy", record.raw_text || "No readable text was available in this capture."));
    ui.detailContent.append(original);
  }

  const raw = document.createElement("details");
  raw.className = "detail-section metadata-details";
  raw.append(makeText("summary", "", "Preserved raw capture text"));
  raw.append(makeText("pre", "", record.raw_text));
  ui.detailContent.append(raw);

  if (record.attachments.length) {
    const section = document.createElement("section");
    section.className = "detail-section";
    section.append(makeText("h3", "", `Attachments (${record.attachments.length})`));
    const list = document.createElement("ul");
    list.className = "attachment-list";
    record.attachments.forEach((attachment) => {
      const item = document.createElement("li");
      item.className = "attachment-item";
      const info = document.createElement("span");
      info.append(makeText("span", "attachment-name", attachment.display_name));
      info.append(makeText("span", "attachment-meta", `${attachment.mime_type} · ${formatBytes(attachment.size_bytes)} · SHA-256 ${attachment.sha256}`));
      const button = document.createElement("button");
      button.type = "button";
      button.className = "secondary-button";
      button.textContent = "Download";
      button.addEventListener("click", () => downloadAttachment(attachment));
      item.append(info, button);
      list.append(item);
    });
    section.append(list);
    ui.detailContent.append(section);
  }

  const metadata = document.createElement("details");
  metadata.className = "detail-section metadata-details";
  metadata.append(makeText("summary", "", "Original notification metadata"));
  metadata.append(makeText("pre", "", record.raw_metadata_json));
  ui.detailContent.append(metadata);
  ui.back.focus();
}

function formatBytes(size) {
  if (size < 1024) return `${size} B`;
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`;
  return `${(size / (1024 * 1024)).toFixed(1)} MB`;
}

async function downloadAttachment(attachment) {
  try {
    const response = await fetch(`/api/attachments/${encodeURIComponent(attachment.id)}`, {
      headers: authHeaders(),
      cache: "no-store",
    });
    if (!response.ok) throw new ApiError(response.status);
    const objectUrl = URL.createObjectURL(await response.blob());
    const anchor = document.createElement("a");
    anchor.href = objectUrl;
    anchor.download = attachment.display_name;
    document.body.append(anchor);
    anchor.click();
    anchor.remove();
    window.setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
  } catch {
    setStatus("Attachment download failed", "offline");
  }
}

ui.search.addEventListener("input", () => {
  window.clearTimeout(searchTimer);
  searchTimer = window.setTimeout(() => { void loadCaptures(); }, 300);
});
ui.type.addEventListener("change", () => void loadCaptures());
ui.method.addEventListener("change", () => void loadCaptures());
ui.refresh.addEventListener("click", () => void loadCaptures());
ui.retry.addEventListener("click", () => void loadCaptures());
ui.loadMore.addEventListener("click", () => void loadCaptures(true));
ui.back.addEventListener("click", () => {
  ui.detail.hidden = true;
  ui.inbox.hidden = false;
  ui.search.focus();
});

ui.lock.addEventListener("click", async () => {
  ui.lock.disabled = true;
  try {
    await api("/api/devices/me", { method: "DELETE" });
    localStorage.removeItem(TOKEN_KEY);
    showPairing("Dashboard access was revoked on this PC.");
  } catch {
    setStatus("Could not revoke dashboard access", "offline");
  } finally {
    ui.lock.disabled = false;
  }
});

window.addEventListener("focus", () => {
  if (localStorage.getItem(TOKEN_KEY) && !ui.inbox.hidden) void loadCaptures(false, true);
});

void connectDashboard();
window.setInterval(() => {
  if (localStorage.getItem(TOKEN_KEY) && !ui.inbox.hidden) void loadCaptures(false, true);
}, REFRESH_MS);
