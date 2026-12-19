"use strict";
const TOKEN_KEY = "mpbBridge.dashboardToken";
const PAGE_SIZE = 100;
const REFRESH_MS = 15000;
const ui = {
  status: document.querySelector("#connection-status"), pairView: document.querySelector("#pair-view"), pairForm: document.querySelector("#pair-form"), pairCode: document.querySelector("#pair-code"), pairButton: document.querySelector("#pair-button"), pairMessage: document.querySelector("#pair-message"), inbox: document.querySelector("#inbox-view"), detail: document.querySelector("#detail-view"), detailContent: document.querySelector("#detail-content"), list: document.querySelector("#record-list"), summary: document.querySelector("#result-summary"), lastUpdated: document.querySelector("#last-updated"), empty: document.querySelector("#empty-state"), error: document.querySelector("#error-state"), errorCopy: document.querySelector("#error-copy"), loadMore: document.querySelector("#load-more"), back: document.querySelector("#back-button"), search: document.querySelector("#search-input"), type: document.querySelector("#type-filter"), method: document.querySelector("#method-filter"), lock: document.querySelector("#lock-button"), refresh: document.querySelector("#refresh-button"), retry: document.querySelector("#retry-button"),
};
let listScroll = 0, lastSig = "", offset = 0, shown = 0, requestSerial = 0, searchTimer;
class ApiError extends Error { constructor(status) { super(`Bridge returned ${status}`); this.status = status; } }
function setStatus(message, state = "") { ui.status.textContent = message; ui.status.className = `connection-status${state ? ` ${state}` : ""}`; }
function authHeaders(extra = {}) { const headers = new Headers(extra); const token = localStorage.getItem(TOKEN_KEY); if (token) headers.set("Authorization", `Bearer ${token}`); return headers; }
async function api(path, options = {}) { const response = await fetch(path, { ...options, headers: authHeaders(options.headers) }); if (!response.ok) throw new ApiError(response.status); return response.status === 204 ? null : response.json(); }
function showPairing(message = "") { ui.inbox.hidden = true; ui.detail.hidden = true; ui.pairView.hidden = false; ui.lock.hidden = true; ui.pairMessage.textContent = message; ui.pairMessage.classList.remove("error"); setStatus("PC service is ready", "online"); }
function showPairingError(message) { ui.pairMessage.textContent = message; ui.pairMessage.classList.add("error"); }
async function connectDashboard() {
  setStatus("Checking this PC…");
  try { const health = await fetch("/api/health", { cache: "no-store" }); if (!health.ok) throw new Error("x"); }
  catch { showPairing("Start the MPB Bridge service on this PC, then reload this page."); setStatus("PC service is unavailable", "offline"); return; }
  if (!localStorage.getItem(TOKEN_KEY)) { showPairing(); return; }
  ui.pairView.hidden = true; ui.detail.hidden = true; ui.inbox.hidden = false; ui.lock.hidden = false;
  setStatus("Connected to this PC", "online");
  await loadCaptures(false, true);
}
ui.pairForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const code = ui.pairCode.value.trim();
  if (!code) return;
  ui.pairButton.disabled = true; ui.pairButton.textContent = "Connecting…";
  ui.pairMessage.textContent = "Using this one-time code to pair the dashboard.";
  try {
    const paired = await api("/api/pair", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ pairing_code: code, device_name: "MPB Bridge dashboard", device_role: "dashboard" }) });
    localStorage.setItem(TOKEN_KEY, paired.access_token); ui.pairCode.value = ""; await connectDashboard();
  } catch (error) {
    showPairingError(error instanceof ApiError && error.status === 401 ? "That code is invalid, expired, used, or was created for a companion phone. Create a fresh dashboard code on this PC." : "Pairing failed. Check that the PC service is running and try a fresh code.");
  } finally { ui.pairButton.disabled = false; ui.pairButton.textContent = "Connect dashboard"; }
});
function currentFilters() { return { q: ui.search.value.trim(), record_type: ui.type.value, capture_method: ui.method.value }; }
function captureSource(r) { if (r.capture_method === "notification") return "School app notification"; if (r.capture_method === "share") return "Shared by you"; if (r.capture_method === "document") return "Imported document"; return "Manual record"; }
function recordTypeLabel(r) { return r.record_type === "other" ? "Other / unclassified" : r.record_type; }
function localTime(v) { if (!v) return "Time unavailable"; const d = new Date(v); return Number.isNaN(d.valueOf()) ? "Time unavailable" : d.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" }); }
function makeText(tag, className, value) { const n = document.createElement(tag); if (className) n.className = className; n.textContent = value; return n; }
function makeRecordRow(record) {
  const button = document.createElement("button"); button.type = "button"; button.className = "record-row";
  button.setAttribute("aria-label", `Open ${record.title || "captured school update"}`);
  const main = document.createElement("span"); main.className = "record-main";
  main.append(makeText("span", "record-title", record.title || "Untitled school update"));
  const snippet = (record.raw_text || "").replace(/\s+/g, " ").trim();
  main.append(makeText("span", "record-snippet", snippet || "No readable notification text was available"));
  const origin = document.createElement("span"); origin.className = "record-origin";
  origin.append(makeText("strong", "", captureSource(record)));
  const classification = record.confidence > 0 ? "Heuristic keyword match" : "Unclassified";
  origin.append(makeText("span", "", `${recordTypeLabel(record)} · ${classification}`));
  if (record.attachments.length) origin.lastChild.append(document.createTextNode(` · ${record.attachments.length} attachment${record.attachments.length === 1 ? "" : "s"}`));
  const time = document.createElement("span"); time.className = "record-time";
  time.append(makeText("span", "received-mark", "RECEIVED")); time.append(document.createElement("br")); time.append(document.createTextNode(localTime(record.captured_at)));
  const sync = document.createElement("span"); sync.className = "record-sync";
  sync.append(makeText("strong", "saved-state", "Saved on this PC")); sync.append(makeText("span", "", `Received ${localTime(record.received_at)}`));
  button.append(main, origin, time, sync);
  button.addEventListener("click", () => openDetails(record));
  return button;
}
function skeletonRows() {
  const f = document.createDocumentFragment();
  for (let i = 0; i < 4; i += 1) { const row = document.createElement("div"); row.className = "skeleton-row"; row.setAttribute("aria-hidden", "true"); row.append(makeText("span", "skeleton-line", ""), makeText("span", "skeleton-cell", ""), makeText("span", "skeleton-cell", ""), makeText("span", "skeleton-cell", "")); f.append(row); }
  return f;
}
async function loadCaptures(append = false, quiet = false) {
  const serial = ++requestSerial;
  ui.error.hidden = true; ui.empty.hidden = true; ui.list.setAttribute("aria-busy", "true");
  ui.list.classList.toggle("enter", !quiet);
  if (!append && !quiet) ui.list.replaceChildren(skeletonRows());
  if (!quiet) ui.summary.textContent = append ? "Loading older updates…" : "Loading captured updates…";
  const filters = currentFilters();
  const params = new URLSearchParams({ limit: String(PAGE_SIZE), offset: String(append ? offset : 0) });
  Object.entries(filters).forEach(([k, v]) => { if (v) params.set(k, v); });
  try {
    const records = await api(`/api/captures?${params.toString()}`, { cache: "no-store" });
    if (serial !== requestSerial) return;
    const sig = records.map((r) => `${r.id}:${r.received_at}`).join();
    if (quiet && !append && sig === lastSig) { // nothing new: keep rows, focus and scroll as they are
      ui.lastUpdated.textContent = `Checked ${new Date().toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" })} · refreshes automatically`;
      setStatus("Connected to this PC", "online"); return;
    }
    if (!append) lastSig = sig;
    if (!append) { ui.list.replaceChildren(); offset = 0; shown = 0; }
    const fragment = document.createDocumentFragment();
    records.forEach((r, i) => { const row = makeRecordRow(r); row.style.setProperty("--i", i); fragment.append(row); });
    ui.list.append(fragment); offset += records.length; shown += records.length;
    ui.empty.hidden = shown !== 0;
    ui.summary.textContent = shown === 0 ? "No matching updates" : `Showing ${shown} captured update${shown === 1 ? "" : "s"}`;
    ui.lastUpdated.textContent = `Checked ${new Date().toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" })} · refreshes automatically`;
    ui.loadMore.hidden = records.length < PAGE_SIZE;
    setStatus("Connected to this PC", "online");
  } catch (error) {
    if (serial !== requestSerial) return;
    if (error instanceof ApiError && error.status === 401) { localStorage.removeItem(TOKEN_KEY); showPairing("Dashboard access expired or was revoked. Pair it again with a fresh code."); return; }
    ui.list.replaceChildren(); ui.error.hidden = false;
    ui.errorCopy.textContent = "Could not load updates from this PC. Check that MPB Bridge is running, then retry.";
    ui.summary.textContent = "Updates are unavailable"; setStatus("PC service is unavailable", "offline");
  } finally { if (serial === requestSerial) ui.list.setAttribute("aria-busy", "false"); }
}
function appendFact(list, label, value) { const w = document.createElement("div"); w.className = "detail-fact"; w.append(makeText("dt", "", label), makeText("dd", "", value)); list.append(w); }
function openDetails(record) {
  listScroll = window.scrollY;
  ui.inbox.hidden = true; ui.detail.hidden = false; ui.detailContent.replaceChildren();
  const title = makeText("h2", "detail-title", record.title || "Untitled school update"); title.id = "detail-title"; ui.detailContent.append(title);
  ui.detailContent.append(makeText("p", "detail-subtitle", `${captureSource(record)} · captured ${localTime(record.captured_at)}`));
  const facts = document.createElement("dl"); facts.className = "detail-facts";
  appendFact(facts, "Record type", recordTypeLabel(record));
  appendFact(facts, "Classification", record.confidence > 0 ? "Heuristic keyword match · not verified" : "Unclassified · no fields inferred");
  appendFact(facts, "Capture method", record.capture_method); appendFact(facts, "Captured at", localTime(record.captured_at));
  appendFact(facts, "Received by PC", localTime(record.received_at)); appendFact(facts, "Sync status", "Saved on this PC");
  if (record.source_package) appendFact(facts, "Source package", record.source_package);
  const rf = document.createElement("div"); rf.className = "detail-fact"; rf.append(makeText("dt", "", "PC sync state")); rf.append(makeText("dd", "receipt-stamp", "Received on PC")); facts.append(rf);
  ui.detailContent.append(facts);
  if (record.capture_method === "notification") {
    const fields = document.createElement("section"); fields.className = "detail-section"; fields.append(makeText("h3", "", "Original notification fields"));
    [["Title", record.title], ["Text", record.text], ["Expanded text", record.big_text]].forEach(([label, value]) => { const b = document.createElement("div"); b.className = "original-field"; b.append(makeText("strong", "", label)); b.append(makeText("pre", "original-copy", value ?? "Not provided by the notification")); fields.append(b); });
    ui.detailContent.append(fields);
  } else {
    const o = document.createElement("section"); o.className = "detail-section"; o.append(makeText("h3", "", "Captured text")); o.append(makeText("pre", "original-copy", record.raw_text || "No readable text was available in this capture.")); ui.detailContent.append(o);
  }
  const raw = document.createElement("details"); raw.className = "detail-section metadata-details"; raw.append(makeText("summary", "", "Preserved raw capture text")); raw.append(makeText("pre", "", record.raw_text)); ui.detailContent.append(raw);
  if (record.attachments.length) {
    const s = document.createElement("section"); s.className = "detail-section"; s.append(makeText("h3", "", `Attachments (${record.attachments.length})`));
    const list = document.createElement("ul"); list.className = "attachment-list";
    record.attachments.forEach((a) => { const item = document.createElement("li"); item.className = "attachment-item"; const info = document.createElement("span"); info.append(makeText("span", "attachment-name", a.display_name)); info.append(makeText("span", "attachment-meta", `${a.mime_type} · ${formatBytes(a.size_bytes)} · SHA-256 ${a.sha256}`)); const b = document.createElement("button"); b.type = "button"; b.className = "secondary-button"; b.textContent = "Download"; b.addEventListener("click", () => downloadAttachment(a)); item.append(info, b); list.append(item); });
    s.append(list); ui.detailContent.append(s);
  }
  const md = document.createElement("details"); md.className = "detail-section metadata-details"; md.append(makeText("summary", "", "Original notification metadata")); md.append(makeText("pre", "", record.raw_metadata_json)); ui.detailContent.append(md);
  window.scrollTo(0, 0);
  ui.back.focus({ preventScroll: true });
}
function formatBytes(s) { if (s < 1024) return `${s} B`; if (s < 1048576) return `${(s / 1024).toFixed(1)} KB`; return `${(s / 1048576).toFixed(1)} MB`; }
async function downloadAttachment(a) {
  try {
    const r = await fetch(`/api/attachments/${encodeURIComponent(a.id)}`, { headers: authHeaders(), cache: "no-store" });
    if (!r.ok) throw new ApiError(r.status);
    const url = URL.createObjectURL(await r.blob()); const an = document.createElement("a"); an.href = url; an.download = a.display_name; document.body.append(an); an.click(); an.remove(); setTimeout(() => URL.revokeObjectURL(url), 1000);
  } catch { setStatus("Attachment download failed", "offline"); }
}
ui.search.addEventListener("input", () => { clearTimeout(searchTimer); searchTimer = setTimeout(() => { void loadCaptures(); }, 300); });
ui.type.addEventListener("change", () => { syncChips(); void loadCaptures(); }); ui.method.addEventListener("change", () => void loadCaptures());
ui.refresh.addEventListener("click", () => { ui.refresh.classList.add("busy"); loadCaptures().finally(() => setTimeout(() => ui.refresh.classList.remove("busy"), 400)); }); ui.retry.addEventListener("click", () => void loadCaptures()); ui.loadMore.addEventListener("click", () => void loadCaptures(true));
ui.back.addEventListener("click", () => { ui.detail.hidden = true; ui.inbox.hidden = false; window.scrollTo(0, listScroll); ui.search.focus({ preventScroll: true }); });
ui.lock.addEventListener("click", async () => {
  ui.lock.disabled = true;
  try { await api("/api/devices/me", { method: "DELETE" }); localStorage.removeItem(TOKEN_KEY); showPairing("Dashboard access was revoked on this PC."); }
  catch { setStatus("Could not revoke dashboard access", "offline"); } finally { ui.lock.disabled = false; }
});
window.addEventListener("focus", () => { if (localStorage.getItem(TOKEN_KEY) && !ui.inbox.hidden) void loadCaptures(false, true); });
void connectDashboard();
setInterval(() => { if (!document.hidden && localStorage.getItem(TOKEN_KEY) && !ui.inbox.hidden) void loadCaptures(false, true); }, REFRESH_MS);

// Quick-filter chips mirror the record-type select.
const chips = document.querySelectorAll(".chip");
function syncChips() { ui.type._sync?.(); chips.forEach((c) => c.setAttribute("aria-pressed", String(c.dataset.type === ui.type.value))); }
chips.forEach((c) => c.addEventListener("click", () => { ui.type.value = c.dataset.type; syncChips(); void loadCaptures(); }));

// Light/dark theme: starts from the saved choice or the OS setting (see inline script in <head>).
const themeButton = document.querySelector("#theme-button");
const root = document.documentElement;
function paintTheme() { document.querySelector('meta[name="theme-color"]').content = root.dataset.theme === "dark" ? "#0a1520" : "#17324d"; const dark = root.dataset.theme === "dark"; themeButton.setAttribute("aria-pressed", String(dark)); themeButton.setAttribute("aria-label", dark ? "Switch to light mode" : "Switch to dark mode"); }
paintTheme();
themeButton.addEventListener("click", () => {
  const next = root.dataset.theme === "dark" ? "light" : "dark";
  const apply = () => { root.dataset.theme = next; paintTheme(); };
  try { localStorage.setItem("mpbBridge.theme", next); } catch { /* theme just won't persist */ }
  if (document.startViewTransition && !matchMedia("(prefers-reduced-motion: reduce)").matches) document.startViewTransition(apply);
  else { root.classList.add("theme-switching"); apply(); setTimeout(() => root.classList.remove("theme-switching"), 450); }
});

// Themed dropdowns: the native <select> stays as the source of truth (hidden), this draws the list.
function enhanceSelect(select) {
  const wrap = document.createElement("div"); wrap.className = "select";
  const btn = document.createElement("button"); btn.type = "button"; btn.className = "select-btn";
  btn.setAttribute("aria-haspopup", "listbox"); btn.setAttribute("aria-expanded", "false"); btn.setAttribute("aria-labelledby", select.getAttribute("aria-labelledby"));
  const text = document.createElement("span");
  btn.append(text); btn.insertAdjacentHTML("beforeend", '<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="m6 9 6 6 6-6"/></svg>');
  const list = document.createElement("ul"); list.className = "select-list"; list.setAttribute("role", "listbox"); list.setAttribute("aria-labelledby", select.getAttribute("aria-labelledby"));
  let active = 0;
  const opts = [...select.options].map((o, k) => { const li = document.createElement("li"); li.className = "select-opt"; li.id = `${select.id}-opt-${k}`; li.setAttribute("role", "option"); li.textContent = o.text; li.addEventListener("click", () => choose(k)); li.addEventListener("pointermove", () => setActive(k)); list.append(li); return li; });
  const isOpen = () => wrap.classList.contains("open");
  const sync = () => { text.textContent = select.options[select.selectedIndex].text; opts.forEach((li, k) => li.setAttribute("aria-selected", String(k === select.selectedIndex))); };
  const setActive = (k) => { active = k; opts.forEach((li, i) => li.classList.toggle("active", i === k)); btn.setAttribute("aria-activedescendant", opts[k].id); opts[k].scrollIntoView({ block: "nearest" }); };
  const open = () => { wrap.classList.add("open"); btn.setAttribute("aria-expanded", "true"); setActive(select.selectedIndex); };
  const close = () => { wrap.classList.remove("open"); btn.setAttribute("aria-expanded", "false"); btn.removeAttribute("aria-activedescendant"); };
  function choose(k) { const changed = select.selectedIndex !== k; select.selectedIndex = k; sync(); close(); btn.focus(); if (changed) select.dispatchEvent(new Event("change")); }
  btn.addEventListener("click", () => (isOpen() ? close() : open()));
  btn.addEventListener("keydown", (e) => {
    const last = opts.length - 1;
    if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); if (!isOpen()) open(); else setActive(Math.min(last, Math.max(0, active + (e.key === "ArrowDown" ? 1 : -1)))); }
    else if (e.key === "Home" || e.key === "End") { if (isOpen()) { e.preventDefault(); setActive(e.key === "Home" ? 0 : last); } }
    else if ((e.key === "Enter" || e.key === " ") && isOpen()) { e.preventDefault(); choose(active); }
    else if (e.key === "Escape" && isOpen()) { e.preventDefault(); close(); }
    else if (e.key === "Tab") close();
  });
  document.addEventListener("pointerdown", (e) => { if (!wrap.contains(e.target)) close(); });
  select.classList.add("native-select"); select.tabIndex = -1; select.setAttribute("aria-hidden", "true");
  wrap.append(btn, list); select.after(wrap); select._sync = sync; sync();
}
enhanceSelect(ui.type); enhanceSelect(ui.method);
