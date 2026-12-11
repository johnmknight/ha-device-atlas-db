/**
 * Device Atlas panel.
 *
 * One table of every device, with tabs by type and by connection, search,
 * sorting, offline badges, a batteries view, parent and child rows, and an
 * editor for a device's type, note, photos and documents. The current view
 * can be exported as CSV or printed, columns can be hidden and reordered, and
 * addresses can be blurred for screenshots.
 *
 * Data comes from the device_atlas/list WebSocket command. Nothing is read
 * from sensor attributes. No dependencies and no build step.
 */

const STORE_KEY = "device-atlas-panel";
const REFRESH_MS = 60000;
const LOW_BATTERY = 20;
const PHOTO_MAX_EDGE = 1600;
const PHOTO_QUALITY = 0.85;

const PROTOCOL_LABELS = {
  zigbee: "Zigbee", zwave: "Z-Wave", matter: "Matter", thread: "Thread",
  wifi: "Wi-Fi", bluetooth: "Bluetooth", mqtt: "MQTT", network: "Network",
};

const STEP_LABELS = {
  override: "you set it by hand",
  local_pattern: "your pattern",
  entity: "what it does",
  maker_pattern: "manufacturer pattern",
  integration: "its integration",
  entity_weak: "its entities",
  name_pattern: "its name",
  software: "not hardware",
};

const esc = (value) =>
  String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const title = (text) => String(text || "").replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());

function bytes(n) {
  if (n >= 1048576) return `${(n / 1048576).toFixed(1)} MB`;
  if (n >= 1024) return `${Math.round(n / 1024)} KB`;
  return `${n} B`;
}

/** Shrink a photo in the browser before upload. Anything that is not a plain image is sent as it is. */
async function shrinkPhoto(file) {
  if (!/^image\/(jpeg|png|webp)$/.test(file.type)) return file;
  try {
    const bitmap = await createImageBitmap(file);
    const scale = Math.min(1, PHOTO_MAX_EDGE / Math.max(bitmap.width, bitmap.height));
    if (scale === 1 && file.size < 1500000) return file;
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(bitmap.width * scale);
    canvas.height = Math.round(bitmap.height * scale);
    canvas.getContext("2d").drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", PHOTO_QUALITY));
    if (!blob || blob.size >= file.size) return file;
    return new File([blob], file.name.replace(/\.[^.]*$/, "") + ".jpg", { type: "image/jpeg" });
  } catch (_e) {
    return file;
  }
}

function ago(iso) {
  if (!iso) return "";
  const seconds = (Date.now() - new Date(iso).getTime()) / 1000;
  if (!isFinite(seconds)) return "";
  if (seconds < 90) return "now";
  if (seconds < 5400) return `${Math.round(seconds / 60)} min`;
  if (seconds < 129600) return `${Math.round(seconds / 3600)} h`;
  return `${Math.round(seconds / 86400)} d`;
}

/** The columns, in display order. `value` feeds sorting, search and the empty-column test. */
const COLUMNS = [
  { key: "name", label: "Device", value: (d) => d.name },
  { key: "category", label: "Type", value: (d) => (d.kind === "software" ? "software" : d.category) },
  { key: "area", label: "Area", value: (d) => d.area },
  { key: "manufacturer", label: "Maker", value: (d) => d.manufacturer },
  { key: "model", label: "Model", value: (d) => d.model },
  { key: "integration", label: "Integration", value: (d) => d.integration },
  { key: "protocol", label: "Connection", value: (d) => PROTOCOL_LABELS[d.protocol] || d.protocol },
  { key: "ip", label: "IP", value: (d) => d.ip },
  { key: "mac", label: "MAC", value: (d) => d.mac },
  { key: "battery", label: "Battery", numeric: true, value: (d) => (d.battery != null ? d.battery : d.battery_low != null ? (d.battery_low ? 0 : 100) : null) },
  { key: "signal", label: "Signal", numeric: true, value: (d) => d.signal },
  { key: "sw_version", label: "Firmware", value: (d) => d.sw_version },
  { key: "last_seen", label: "Seen", numeric: true, value: (d) => (d.last_seen ? new Date(d.last_seen).getTime() : null) },
  { key: "files", label: "Files", numeric: true, value: (d) => (d.photos || 0) + (d.docs || 0) + (d.links || 0) || null },
  { key: "note", label: "Note", value: (d) => d.note },
  { key: "matched_by", label: "Decided by", value: (d) => STEP_LABELS[d.matched_by] || "" },
];

const BATTERY = COLUMNS.find((c) => c.key === "battery");

// Columns left out of a printout unless the user prints them on purpose: they
// describe the moment, not the installation.
const NOT_PRINTED = ["last_seen", "matched_by", "files"];
const PRINT_PHOTOS = 4;

/** One CSV field. Text that a spreadsheet would run as a formula is defused. */
function csvField(value) {
  let text = value == null ? "" : String(value);
  if (/^[=+\-@\t\r]/.test(text)) text = "'" + text;
  return /[",\r\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
}

/** The plain text of a cell, for CSV and print. */
function plain(column, d) {
  switch (column.key) {
    case "category": return d.kind === "software" ? "Software" : title(d.category);
    case "battery": return d.battery != null ? `${Math.round(d.battery)}%` : d.battery_low == null ? "" : d.battery_low ? "Low" : "OK";
    case "signal": return d.signal == null ? "" : `${Math.round(d.signal)} dBm`;
    case "last_seen": return d.last_seen || "";
    case "files": return (d.photos || d.docs || d.links) ? `${d.photos || 0} photos, ${d.docs || 0} documents, ${d.links || 0} links` : "";
    default: { const v = column.value(d); return v == null ? "" : String(v); }
  }
}

const maskAddress = (text) => String(text).replace(/[0-9a-f]/gi, "•");

const SEARCH_KEYS = ["name", "category", "area", "manufacturer", "model", "integration", "protocol", "ip", "mac", "sw_version", "note"];

class DeviceAtlasPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._hass = null;
    this._data = null;
    this._error = null;
    this._loading = false;
    this._dialog = null;
    this._timer = null;
    const saved = this._readStore();
    this._tab = saved.tab || "all";
    this._sort = saved.sort || { key: "name", dir: 1 };
    this._hideOffline = !!saved.hideOffline;
    this._open = saved.open || {};
    this._cols = { order: (saved.cols && saved.cols.order) || [], hidden: (saved.cols && saved.cols.hidden) || [] };
    this._blur = !!saved.blur;
    this._query = "";
    this._onVisible = () => { if (!document.hidden) this._load(); };
  }

  // --- Home Assistant hands these in --------------------------------------

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    const menu = this.shadowRoot.querySelector("ha-menu-button");
    if (menu) menu.hass = hass;
    if (first) this._load();
  }

  get hass() { return this._hass; }

  set narrow(value) {
    this._narrow = value;
    const menu = this.shadowRoot.querySelector("ha-menu-button");
    if (menu) menu.narrow = value;
  }

  connectedCallback() {
    this._renderShell();
    this._timer = setInterval(() => { if (!document.hidden && !this._dialog) this._load(); }, REFRESH_MS);
    document.addEventListener("visibilitychange", this._onVisible);
    if (this._hass) this._load();
  }

  disconnectedCallback() {
    clearInterval(this._timer);
    document.removeEventListener("visibilitychange", this._onVisible);
  }

  // --- data ---------------------------------------------------------------

  get _isAdmin() { return !!(this._hass && this._hass.user && this._hass.user.is_admin); }

  async _load() {
    if (!this._hass || this._loading) return;
    this._loading = true;
    try {
      this._data = await this._hass.callWS({ type: "device_atlas/list" });
      this._error = null;
    } catch (err) {
      this._error = (err && err.message) || String(err);
    }
    this._loading = false;
    this._render();
  }

  async _change(message) {
    try {
      this._data = await this._hass.callWS(message);
      this._dialogError = null;
      return true;
    } catch (err) {
      this._dialogError = (err && err.message) || String(err);
      return false;
    }
  }

  _readStore() {
    try { return JSON.parse(localStorage.getItem(STORE_KEY) || "{}") || {}; } catch (_e) { return {}; }
  }

  _saveStore() {
    try {
      localStorage.setItem(STORE_KEY, JSON.stringify({ tab: this._tab, sort: this._sort, hideOffline: this._hideOffline, open: this._open, cols: this._cols, blur: this._blur }));
    } catch (_e) { /* private mode: nothing to do */ }
  }

  get _devices() { return (this._data && this._data.devices) || []; }

  /** Real, visible devices: not software and not a hidden mirror. */
  get _hardware() { return this._devices.filter((d) => d.kind === "device" && !d.hidden); }

  _icon(category) {
    const icons = (this._data && this._data.icons) || {};
    return icons[category] || "mdi:devices";
  }

  // --- tabs ---------------------------------------------------------------

  _tabs() {
    const hardware = this._hardware;
    const offline = (list) => list.filter((d) => d.online === false).length;
    const tab = (id, label, list, group, icon, badge) => ({ id, label, list, group, icon, count: list.length, badge: badge != null ? badge : offline(list) });

    const tabs = [tab("all", "All", hardware, "type", "mdi:home-assistant")];

    const byCategory = {};
    hardware.forEach((d) => { (byCategory[d.category] = byCategory[d.category] || []).push(d); });
    Object.keys(byCategory).filter((c) => c !== "unmatched").sort().forEach((c) => tabs.push(tab(`cat:${c}`, title(c), byCategory[c], "type", this._icon(c))));
    if (byCategory.unmatched) tabs.push(tab("cat:unmatched", "Unmatched", byCategory.unmatched, "type", this._icon("unmatched"), byCategory.unmatched.length));

    const powered = hardware.filter((d) => d.battery != null || d.battery_low != null);
    if (powered.length) {
      const low = powered.filter((d) => d.battery_low === true || (d.battery != null && d.battery <= LOW_BATTERY)).length;
      tabs.push(tab("batteries", "Batteries", powered, "type", "mdi:battery", low));
    }

    const byProtocol = {};
    hardware.forEach((d) => { if (d.protocol) (byProtocol[d.protocol] = byProtocol[d.protocol] || []).push(d); });
    Object.keys(byProtocol).sort().forEach((p) => tabs.push(tab(`proto:${p}`, PROTOCOL_LABELS[p] || title(p), byProtocol[p], "connection")));

    const byIntegration = {};
    hardware.forEach((d) => { if (d.integration) (byIntegration[d.integration] = byIntegration[d.integration] || []).push(d); });
    // An integration gets its own tab from three devices up, unless another
    // tab already lists exactly the same devices (ZHA is the Zigbee tab).
    const signature = (list) => list.map((d) => d.id).sort().join(",");
    const taken = new Set(tabs.map((t) => signature(t.list)));
    Object.keys(byIntegration).sort().forEach((i) => {
      if (byIntegration[i].length >= 3 && !taken.has(signature(byIntegration[i]))) tabs.push(tab(`int:${i}`, title(i), byIntegration[i], "connection"));
    });

    const other = this._devices.filter((d) => d.kind === "software" || d.hidden);
    if (other.length) tabs.push(tab("software", "Not hardware", other, "other", "mdi:application-cog-outline", 0));
    return tabs;
  }

  // --- rows ---------------------------------------------------------------

  _matches(device, words) {
    if (!words.length) return true;
    const hay = SEARCH_KEYS.map((k) => device[k] || "").join(" ").toLowerCase() + (device.online === false ? " offline" : device.online ? " online" : "");
    return words.every((w) => hay.includes(w));
  }

  /** Rows for the current tab: filtered, sorted, and folded into a tree. */
  _rows(tab, expandAll = false) {
    const words = this._query.toLowerCase().split(/\s+/).filter(Boolean);
    let list = tab.list;
    if (this._hideOffline) list = list.filter((d) => d.online !== false);
    const total = list.length;

    const ids = new Set(list.map((d) => d.id));
    const childrenOf = {};
    list.forEach((d) => {
      if (d.via_device_id && ids.has(d.via_device_id) && d.via_device_id !== d.id) (childrenOf[d.via_device_id] = childrenOf[d.via_device_id] || []).push(d);
    });
    const isChild = (d) => d.via_device_id && ids.has(d.via_device_id) && d.via_device_id !== d.id;

    const column = COLUMNS.find((c) => c.key === this._sort.key) || COLUMNS[0];
    const compare = (a, b) => {
      let x = column.value(a), y = column.value(b);
      const ex = x == null || x === "", ey = y == null || y === "";
      if (ex || ey) return ex === ey ? a.name.localeCompare(b.name) : ex ? 1 : -1; // empty always last
      const result = column.numeric ? x - y : String(x).localeCompare(String(y), undefined, { numeric: true, sensitivity: "base" });
      return (result || a.name.localeCompare(b.name)) * this._sort.dir;
    };

    const rows = [];
    let hits = 0;
    list.filter((d) => !isChild(d)).sort(tab.id === "batteries" && this._sort.key === "name" ? (a, b) => (BATTERY.value(a) ?? 999) - (BATTERY.value(b) ?? 999) : compare).forEach((parent) => {
      const kids = (childrenOf[parent.id] || []).slice().sort(compare);
      const parentHit = this._matches(parent, words);
      const kidHits = kids.filter((k) => this._matches(k, words));
      if (!parentHit && !kidHits.length) return;
      hits += (parentHit ? 1 : 0) + (words.length ? kidHits.length : kids.length);
      const open = words.length ? kidHits.length > 0 : expandAll || !!this._open[parent.id];
      rows.push({ device: parent, kids: kids.length, open, dim: !parentHit });
      if (open) (words.length ? kidHits : kids).forEach((k) => rows.push({ device: k, child: true, parent }));
    });
    return { rows, hits, total };
  }

  // --- rendering ----------------------------------------------------------

  _renderShell() {
    this.shadowRoot.innerHTML = `
      <style>${STYLE}</style>
      <div class="bar">
        <ha-menu-button></ha-menu-button>
        <h1>Device Atlas</h1>
        <span class="summary" id="summary"></span>
        <span class="grow"></span>
        <input id="search" type="search" placeholder="Search name, model, area, IP…" autocomplete="off" aria-label="Search devices">
        <span class="hits" id="hits"></span>
        <button class="tool" data-action="toggle-offline" id="offline-toggle" title="Hide devices that are offline"></button>
        <button class="tool" data-action="toggle-blur" id="blur-toggle" title="Blur IP and MAC addresses on screen and mask them in a printout, for sharing a screenshot. CSV export is not affected."></button>
        <button class="tool" data-action="columns" title="Choose and order the columns">Columns</button>
        <button class="tool" data-action="csv" title="Save this view as a CSV file">CSV</button>
        <button class="tool" data-action="print" title="Print this view or save it as PDF">Print</button>
        <button class="tool" data-action="manuals" title="Ask your AI provider for the manuals of the devices in this tab">Find manuals</button>
        <button class="tool" data-action="rules" id="rules-button" title="Your own overrides and patterns"></button>
        <button class="tool" data-action="refresh" title="Reload now" aria-label="Reload">⟳</button>
      </div>
      <nav id="tabs"></nav>
      <main id="main"><p class="note">Loading…</p></main>
      <div id="dialog-host"></div>`;

    const menu = this.shadowRoot.querySelector("ha-menu-button");
    menu.hass = this._hass;
    menu.narrow = this._narrow;

    const search = this.shadowRoot.getElementById("search");
    search.addEventListener("input", () => { this._query = search.value; this._render(); });
    search.addEventListener("keydown", (e) => { if (e.key === "Escape") { search.value = ""; this._query = ""; this._render(); } });

    this.shadowRoot.addEventListener("click", (e) => this._onClick(e));
    this.shadowRoot.addEventListener("change", (e) => { if (e.target.id === "edit-upload") this._upload(e.target); });
    this.shadowRoot.addEventListener("submit", (e) => e.preventDefault());
  }

  _render() {
    const root = this.shadowRoot;
    const main = root.getElementById("main");
    if (!main) return;

    if (this._error && !this._data) {
      main.innerHTML = `<p class="note error">Could not load the inventory: ${esc(this._error)}</p>`;
      return;
    }
    if (!this._data) return;

    const stats = this._data.stats || {};
    root.getElementById("summary").textContent = `${stats.devices} devices · ${stats.matched} matched${stats.unmatched ? ` · ${stats.unmatched} unmatched` : ""} · ${stats.offline} offline`;

    const toggle = root.getElementById("offline-toggle");
    toggle.textContent = this._hideOffline ? "Offline hidden" : "Hide offline";
    toggle.classList.toggle("on", this._hideOffline);
    const blur = root.getElementById("blur-toggle");
    blur.textContent = this._blur ? "Addresses hidden" : "Hide addresses";
    blur.classList.toggle("on", this._blur);
    this.classList.toggle("blur", this._blur);

    const local = this._data.local || { overrides: {}, patterns: [] };
    const ruleCount = Object.keys(local.overrides || {}).length + (local.patterns || []).reduce((n, g) => n + g.patterns.length, 0);
    root.getElementById("rules-button").textContent = `My rules${ruleCount ? ` (${ruleCount})` : ""}`;

    const tabs = this._tabs();
    let current = tabs.find((t) => t.id === this._tab);
    if (!current) { current = tabs[0]; this._tab = current.id; }

    const group = (name) => tabs.filter((t) => t.group === name).map((t) => `
      <button class="tab${t.id === current.id ? " active" : ""}" data-action="tab" data-tab="${esc(t.id)}" title="${esc(t.label)}: ${t.count}">
        ${t.icon ? `<ha-icon icon="${esc(t.icon)}"></ha-icon>` : ""}<span>${esc(t.label)}</span><span class="count">${t.count}</span>${t.badge ? `<span class="badge">${t.badge}</span>` : ""}
      </button>`).join("");
    root.getElementById("tabs").innerHTML = `
      <div class="tabs">${group("type")}</div>
      <div class="tabs second">${group("connection")}${group("other")}</div>`;

    const { rows, hits, total } = this._rows(current);
    root.getElementById("hits").textContent = this._query.trim() ? `${hits} / ${total}` : `Σ ${total}`;

    if (!rows.length) {
      main.innerHTML = `<p class="note">${this._query.trim() ? "Nothing matches the search." : "No devices here."}</p>`;
      this._renderDialog();
      return;
    }

    const shown = rows.map((r) => r.device);
    const columns = this._columnsFor(shown);
    const hasTree = rows.some((r) => r.kids);

    const head = columns.map((c) => {
      const sorted = this._sort.key === c.key;
      return `<th data-action="sort" data-key="${c.key}" class="${c.numeric ? "num" : ""}${sorted ? " sorted" : ""}" aria-sort="${sorted ? (this._sort.dir > 0 ? "ascending" : "descending") : "none"}">${esc(c.label)}${sorted ? (this._sort.dir > 0 ? " ▲" : " ▼") : ""}</th>`;
    }).join("");

    const body = rows.map((r) => {
      const d = r.device;
      const state = d.online === false ? "off" : d.online ? "on" : "none";
      const tree = hasTree ? `<td class="tree">${r.kids ? `<button class="twist" data-action="twist" data-id="${esc(d.id)}" aria-expanded="${r.open}" title="${r.kids} connected through this device">${r.open ? "▾" : "▸"}${r.kids}</button>` : ""}</td>` : "";
      return `<tr class="${r.child ? "child" : ""}${r.dim ? " dim" : ""}${d.online === false ? " offline" : ""}">
        <td class="state"><span class="dot ${state}" title="${state === "on" ? "Online" : state === "off" ? "Offline" : "No entities"}"></span></td>${tree}
        ${columns.map((c) => `<td class="${c.numeric ? "num " : ""}c-${c.key}">${this._cell(c, d, r)}</td>`).join("")}
      </tr>`;
    }).join("");

    main.innerHTML = `<div class="scroll"><table>
      <thead><tr><th class="state"></th>${hasTree ? '<th class="tree"></th>' : ""}${head}</tr></thead>
      <tbody>${body}</tbody></table></div>`;
    this._renderDialog();
  }

  _cell(column, d, row) {
    switch (column.key) {
      case "name":
        return `${row.child ? '<span class="elbow">└</span>' : ""}<span class="name">${esc(d.name || "(no name)")}</span>${d.hidden ? ' <span class="chip muted">duplicate</span>' : ""}`;
      case "category": {
        const label = d.kind === "software" ? "software" : d.category;
        const cls = d.category === "unmatched" ? "warn" : d.matched_by === "override" || d.matched_by === "local_pattern" ? "mine" : "";
        if (d.kind === "software" && !this._isAdmin) return `<span class="chip muted">${esc(label)}</span>`;
        return `<button class="chip ${cls}${d.kind === "software" ? " muted" : ""}" data-action="edit" data-id="${esc(d.id)}" title="Change the type">${d.kind === "software" ? "" : `<ha-icon icon="${esc(this._icon(d.category))}"></ha-icon>`}${esc(title(label))}</button>`;
      }
      case "ip":
        return d.ip ? `<a href="http://${esc(d.ip)}" target="_blank" rel="noopener noreferrer">${esc(d.ip)}</a>` : "";
      case "mac":
        return d.mac ? `<button class="copy" data-action="copy" data-text="${esc(d.mac)}" title="Copy">${esc(d.mac)}</button>` : "";
      case "battery":
        if (d.battery != null) return `<span class="${d.battery <= LOW_BATTERY ? "bad" : d.battery <= 40 ? "mid" : ""}">${Math.round(d.battery)}%</span>`;
        return d.battery_low == null ? "" : d.battery_low ? '<span class="bad">Low</span>' : "OK";
      case "signal":
        return d.signal == null ? "" : `<span class="${d.signal >= -60 ? "good" : d.signal >= -75 ? "mid" : "bad"}">${Math.round(d.signal)} dBm</span>`;
      case "last_seen":
        return d.last_seen ? `<span title="${esc(new Date(d.last_seen).toLocaleString())}">${esc(ago(d.last_seen))}</span>` : "";
      case "files": {
        const parts = [];
        if (d.photos) parts.push(`<ha-icon icon="mdi:image"></ha-icon>${d.photos}`);
        if (d.docs) parts.push(`<ha-icon icon="mdi:file-document-outline"></ha-icon>${d.docs}`);
        if (d.links) parts.push(`<ha-icon icon="mdi:link-variant"></ha-icon>${d.links}`);
        return parts.length ? `<button class="files" data-action="edit" data-id="${esc(d.id)}" title="${d.photos || 0} photos, ${d.docs || 0} documents, ${d.links || 0} links">${parts.join(" ")}</button>` : "";
      }
      case "note":
        return d.note ? `<button class="note-cell" data-action="edit" data-id="${esc(d.id)}" title="${esc(d.note)}">${esc(d.note.split("\n")[0])}</button>` : "";
      case "matched_by":
        return d.matched_by ? `<span title="${esc(d.matched_detail || "")}">${esc(STEP_LABELS[d.matched_by] || d.matched_by)}</span>` : "";
      case "integration":
        return esc(d.integration || "");
      default:
        return esc(column.value(d) ?? "");
    }
  }

  // --- columns, CSV, print -------------------------------------------------

  /** Every column in the user's order. */
  _orderedColumns() {
    const byKey = Object.fromEntries(COLUMNS.map((c) => [c.key, c]));
    const first = this._cols.order.filter((k) => byKey[k]).map((k) => byKey[k]);
    return first.concat(COLUMNS.filter((c) => !first.includes(c)));
  }

  /** The columns to show for these devices: the user's choice, minus any with no value. */
  _columnsFor(devices) {
    return this._orderedColumns().filter((c) => c.key === "name" || (!this._cols.hidden.includes(c.key) && devices.some((d) => { const v = c.value(d); return v != null && v !== ""; })));
  }

  _currentTab() {
    const tabs = this._tabs();
    return tabs.find((t) => t.id === this._tab) || tabs[0];
  }

  /** The current view as CSV text: what the search lists, in the current order, children included. */
  _csv() {
    const tab = this._currentTab();
    const { rows } = this._rows(tab, true);
    const columns = this._columnsFor(rows.map((r) => r.device));
    const tree = rows.some((r) => r.child);
    const head = ["Status"].concat(columns.map((c) => c.label), tree ? ["Connected through"] : []);
    const lines = rows.map((r) => {
      const d = r.device;
      const status = d.online === false ? "Offline" : d.online ? "Online" : "";
      return [status].concat(columns.map((c) => plain(c, d)), tree ? [r.parent ? r.parent.name : ""] : []).map(csvField).join(",");
    });
    return { text: "\ufeff" + [head.map(csvField).join(",")].concat(lines).join("\r\n") + "\r\n", name: `device-atlas-${tab.label.toLowerCase().replace(/[^a-z0-9]+/g, "-")}-${new Date().toISOString().slice(0, 10)}.csv`, rows: rows.length };
  }

  _downloadCsv() {
    const { text, name } = this._csv();
    const url = URL.createObjectURL(new Blob([text], { type: "text/csv;charset=utf-8" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = name;
    this.shadowRoot.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 5000);
  }

  /** A complete HTML page of the current view, for printing. */
  async _printDocument() {
    const tab = this._currentTab();
    const { rows } = this._rows(tab, true);
    const columns = this._columnsFor(rows.map((r) => r.device)).filter((c) => !NOT_PRINTED.includes(c.key));

    // Photos need signed addresses, one request per device that has any.
    const photos = {};
    await Promise.all(rows.filter((r) => r.device.photos).map(async (r) => {
      try {
        const result = await this._hass.callWS({ type: "device_atlas/files", device_id: r.device.id });
        photos[r.device.id] = (result.files || []).filter((f) => f.kind === "photo").slice(0, PRINT_PHOTOS);
      } catch (_e) { /* print without them */ }
    }));
    const anyPhotos = Object.values(photos).some((list) => list.length);

    const cell = (c, d) => {
      let text = plain(c, d);
      if (c.key === "last_seen" && text) text = new Date(text).toLocaleString();
      if (this._blur && (c.key === "ip" || c.key === "mac") && text) text = maskAddress(text);
      return `<td class="${c.numeric ? "num" : ""} c-${c.key}">${esc(text).replace(/\n/g, "<br>")}</td>`;
    };
    const body = rows.map((r, i) => `<tr class="${r.child ? "child" : ""}">
      <td class="num">${i + 1}</td>${columns.map((c) => (c.key === "name" ? `<td class="c-name">${r.child ? "└ " : ""}${esc(r.device.name)}</td>` : cell(c, r.device))).join("")}
      ${anyPhotos ? `<td class="photos">${(photos[r.device.id] || []).map((f) => `<img src="${esc(f.url)}" alt="">`).join("")}</td>` : ""}</tr>`).join("");

    const when = new Date().toLocaleString();
    const filter = this._query.trim() ? ` · search “${esc(this._query.trim())}”` : "";
    return `<!doctype html><html><head><meta charset="utf-8"><title>Device Atlas: ${esc(tab.label)}</title><style>
      @page { margin: 12mm; }
      body { font: 9pt/1.3 "Segoe UI", Roboto, Arial, sans-serif; color: #000; margin: 0; }
      h1 { font-size: 14pt; margin: 0 0 2pt; } p { margin: 0 0 8pt; color: #444; }
      table { border-collapse: collapse; width: 100%; }
      thead { display: table-header-group; } tr { break-inside: avoid; }
      th, td { border-bottom: 0.5pt solid #999; padding: 3pt 5pt; text-align: left; vertical-align: top; }
      th { border-bottom: 1pt solid #000; font-weight: 600; } .num { text-align: right; white-space: nowrap; }
      tbody tr:nth-child(even) { background: #f3f3f3; } tr.child td.c-name { padding-left: 12pt; }
      td.c-note { min-width: 40mm; white-space: pre-wrap; } td.c-ip, td.c-mac { white-space: nowrap; font-family: Consolas, monospace; font-size: 8pt; }
      td.photos img { height: 22mm; max-width: 30mm; object-fit: cover; margin: 0 2pt 2pt 0; border: 0.5pt solid #999; }
      * { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
    </style></head><body>
      <h1>Device Atlas: ${esc(tab.label)}</h1>
      <p>${rows.length} devices · ${esc(when)}${filter}${this._hideOffline ? " · offline hidden" : ""}</p>
      <table><thead><tr><th class="num">#</th>${columns.map((c) => `<th class="${c.numeric ? "num" : ""}">${esc(c.label)}</th>`).join("")}${anyPhotos ? "<th>Photos</th>" : ""}</tr></thead>
      <tbody>${body}</tbody></table></body></html>`;
  }

  async _print() {
    const html = await this._printDocument();
    const old = this.shadowRoot.getElementById("print-frame");
    if (old) old.remove();
    const frame = document.createElement("iframe");
    frame.id = "print-frame";
    frame.style.cssText = "position:fixed;right:0;bottom:0;width:0;height:0;border:0;visibility:hidden";
    frame.srcdoc = html;
    frame.addEventListener("load", async () => {
      // Give the photos a moment to arrive, then print.
      const images = Array.from(frame.contentDocument.images);
      await Promise.race([
        Promise.all(images.map((img) => (img.complete ? null : new Promise((done) => { img.onload = img.onerror = done; })))),
        new Promise((done) => setTimeout(done, 4000)),
      ]);
      frame.contentWindow.focus();
      frame.contentWindow.print();
    });
    this.shadowRoot.appendChild(frame);
  }

  _columnsDialog() {
    const ordered = this._orderedColumns();
    return `
      <h2>Columns</h2>
      <p class="hint">Untick to hide. A column with nothing in it for the current tab is hidden anyway. Saved in this browser.</p>
      <ul class="rules cols">${ordered.map((c, i) => `
        <li><label class="check"><input type="checkbox" data-action="col-toggle" data-key="${c.key}" ${c.key === "name" ? "checked disabled" : this._cols.hidden.includes(c.key) ? "" : "checked"}>${esc(c.label)}</label>
          <span><button class="small" data-action="col-move" data-key="${c.key}" data-by="-1" ${i === 0 ? "disabled" : ""} aria-label="Move ${esc(c.label)} up">▲</button>
          <button class="small" data-action="col-move" data-key="${c.key}" data-by="1" ${i === ordered.length - 1 ? "disabled" : ""} aria-label="Move ${esc(c.label)} down">▼</button></span></li>`).join("")}</ul>
      <div class="actions end"><button data-action="col-reset">Reset</button><button data-action="close">Close</button></div>`;
  }

  // --- dialogs ------------------------------------------------------------

  /** Remember what is typed in the open dialog, so a re-render does not lose it. */
  _captureDraft() {
    if (!this._dialog || this._dialog.kind !== "edit") return;
    const root = this.shadowRoot;
    const read = (id, key) => { const el = root.getElementById(id); if (el) this._dialog[key] = el.value; };
    read("edit-category", "category");
    read("edit-pattern", "pattern");
    read("edit-note", "note");
    read("edit-link", "link");
  }

  async _loadFiles() {
    const dialog = this._dialog;
    if (!dialog || dialog.kind !== "edit") return;
    try {
      const result = await this._hass.callWS({ type: "device_atlas/files", device_id: dialog.id });
      if (this._dialog !== dialog) return;
      dialog.files = result.files || [];
      dialog.links = result.links || [];
    } catch (err) {
      if (this._dialog !== dialog) return;
      dialog.files = [];
      this._dialogError = (err && err.message) || String(err);
    }
    this._renderDialog();
  }

  async _upload(input) {
    const dialog = this._dialog;
    const picked = Array.from(input.files || []);
    if (!dialog || !picked.length) return;
    dialog.busy = `Uploading ${picked.length} file${picked.length > 1 ? "s" : ""}…`;
    this._dialogError = null;
    this._renderDialog();
    try {
      const form = new FormData();
      for (const file of picked) { const ready = await shrinkPhoto(file); form.append("file", ready, ready.name); }
      const response = await this._hass.fetchWithAuth(`/api/device_atlas/upload/${encodeURIComponent(dialog.id)}`, { method: "POST", body: form });
      if (!response.ok) {
        let message = `Upload failed (${response.status})`;
        try { message = (await response.json()).message || message; } catch (_e) { /* not JSON */ }
        throw new Error(message);
      }
    } catch (err) {
      this._dialogError = (err && err.message) || String(err);
    }
    dialog.busy = null;
    if (this._dialog !== dialog) return;
    await this._load();
    await this._loadFiles();
  }

  _renderDialog() {
    const host = this.shadowRoot.getElementById("dialog-host");
    if (!this._dialog) { host.innerHTML = ""; return; }
    this._captureDraft();
    host.innerHTML = `<div class="backdrop" data-action="close"></div><div class="dialog" role="dialog" aria-modal="true">${this._dialog.kind === "rules" ? this._rulesDialog() : this._dialog.kind === "columns" ? this._columnsDialog() : this._dialog.kind === "manuals" ? this._manualsDialog() : this._editDialog()}</div>`;
  }

  _editDialog() {
    const d = this._devices.find((x) => x.id === this._dialog.id);
    if (!d) { this._dialog = null; return ""; }
    const categories = (this._data.categories || []);
    const picked = this._dialog.category || (d.category && d.category !== "unmatched" ? d.category : "");
    const why = d.matched_by
      ? `Decided by ${esc(STEP_LABELS[d.matched_by] || d.matched_by)}${d.matched_detail ? `: <code>${esc(d.matched_detail)}</code>` : ""}.`
      : "Nothing matched this device.";
    const suggestion = this._dialog.pattern != null ? this._dialog.pattern : String(d.model || d.name || "").toLowerCase();
    const options = ['<option value="">Choose a type…</option>'].concat(categories.map((c) => `<option value="${esc(c)}"${c === picked ? " selected" : ""}>${esc(title(c))}</option>`)).join("");
    const overridden = d.matched_by === "override";

    return `
      <h2>${esc(d.name || "(no name)")}</h2>
      <p class="sub">${esc([d.manufacturer, d.model].filter(Boolean).join(" · ") || "No maker or model")}${d.integration ? ` · ${esc(d.integration)}` : ""}</p>
      <p>Type: <strong>${esc(title(d.kind === "software" ? "software" : d.category))}</strong>. ${why}</p>
      ${this._isAdmin ? `
        <form>
          <label>Type<select id="edit-category">${options}</select></label>
          <div class="actions">
            <button class="primary" data-action="set-category" data-id="${esc(d.id)}">Set for this device</button>
            ${overridden ? `<button data-action="clear-category" data-id="${esc(d.id)}">Clear my choice</button>` : ""}
          </div>
          <hr>
          <label>Or add a pattern for every device like it<input id="edit-pattern" type="text" value="${esc(suggestion)}" maxlength="80"></label>
          <p class="hint">Matches where a word starts in the name, maker or model.</p>
          <div class="actions"><button data-action="add-pattern">Add pattern</button></div>
        </form>` : '<p class="hint">Only an administrator can change types.</p>'}
      ${this._notesAndFiles(d)}
      ${this._dialogError ? `<p class="error">${esc(this._dialogError)}</p>` : ""}
      <div class="actions end"><button data-action="close">Close</button></div>`;
  }

  _notesAndFiles(d) {
    const dialog = this._dialog;
    const admin = this._isAdmin;
    const limits = (this._data && this._data.limits) || {};
    const note = dialog.note != null ? dialog.note : d.note || "";
    const files = dialog.files;
    const photos = (files || []).filter((f) => f.kind === "photo");
    const docs = (files || []).filter((f) => f.kind !== "photo");
    const remove = (f) => admin
      ? `<button class="small" data-action="delete-file" data-file="${esc(f.id)}">${dialog.armed === f.id ? "Really delete?" : "Delete"}</button>`
      : "";

    return `
      <hr>
      <label>Note${admin
        ? `<textarea id="edit-note" rows="3" maxlength="${limits.note || 4000}" placeholder="Where it is, which fuse, battery type…">${esc(note)}</textarea>`
        : ""}</label>
      ${admin
        ? `<div class="actions"><button data-action="save-note" data-id="${esc(d.id)}">Save note</button>${dialog.saved ? '<span class="hint ok">Saved</span>' : ""}</div>`
        : `<p class="note-text">${note ? esc(note) : '<span class="hint">No note.</span>'}</p>`}
      <hr>
      <label>Photos and documents</label>
      ${files == null ? '<p class="hint">Loading…</p>' : !files.length ? '<p class="hint">None yet.</p>' : `
        ${photos.length ? `<div class="photos">${photos.map((f) => `
          <figure><a href="${esc(f.url)}" target="_blank" rel="noopener noreferrer"><img src="${esc(f.url)}" alt="${esc(f.name)}" loading="lazy"></a>
          <figcaption><span title="${esc(f.name)}">${esc(f.name)}</span>${remove(f)}</figcaption></figure>`).join("")}</div>` : ""}
        ${docs.length ? `<ul class="rules">${docs.map((f) => `
          <li><a href="${esc(f.url)}" target="_blank" rel="noopener noreferrer">${esc(f.name)}</a><span class="hint">${bytes(f.size)}</span>${remove(f)}</li>`).join("")}</ul>` : ""}`}
      ${this._linksSection(d)}
      ${admin ? `
        <div class="actions">
          <label class="upload"><input id="edit-upload" type="file" multiple ${dialog.busy ? "disabled" : ""}>${dialog.busy ? esc(dialog.busy) : "Add photos or files"}</label>
        </div>
        <p class="hint warn-text">Do not store passwords or keys here. Every signed-in user can open these files, and they are kept unencrypted and included in backups.</p>` : ""}`;
  }

  _rulesDialog() {
    const local = this._data.local || { overrides: {}, patterns: [] };
    const names = Object.fromEntries(this._devices.map((d) => [d.id, d.name]));
    const overrides = Object.entries(local.overrides || {});
    const patterns = (local.patterns || []).flatMap((g) => g.patterns.map((p) => [g.category, p]));
    const admin = this._isAdmin;

    return `
      <h2>My rules</h2>
      <h3>Devices set by hand (${overrides.length})</h3>
      ${overrides.length ? `<ul class="rules">${overrides.map(([id, c]) => `<li><span>${esc(names[id] || "(device removed)")} → <strong>${esc(title(c))}</strong></span>${admin ? `<button data-action="clear-category" data-id="${esc(id)}">Remove</button>` : ""}</li>`).join("")}</ul>` : '<p class="hint">None. Click a type in the table to set one.</p>'}
      <h3>My patterns (${patterns.length})</h3>
      ${patterns.length ? `<ul class="rules">${patterns.map(([c, p]) => `<li><span><code>${esc(p)}</code> → <strong>${esc(title(c))}</strong></span>${admin ? `<button data-action="remove-pattern" data-category="${esc(c)}" data-pattern="${esc(p)}">Remove</button>` : ""}</li>`).join("")}</ul>` : '<p class="hint">None.</p>'}
      ${this._dialogError ? `<p class="error">${esc(this._dialogError)}</p>` : ""}
      <div class="actions end"><button data-action="close">Close</button></div>`;
  }

  _linksSection(d) {
    const dialog = this._dialog;
    const admin = this._isAdmin;
    const links = dialog.links || [];
    const ai = !!(this._data && this._data.ai_available);
    return `
      <hr>
      <label>Manual and links</label>
      ${links.length ? `<ul class="rules">${links.map((l) => `
        <li><span class="link-line"><a href="${esc(l.url)}" target="_blank" rel="noopener noreferrer" title="${esc(l.url)}">${esc(l.title)}</a>${l.source === "ai" ? ' <span class="chip warn">found by AI, check it</span>' : ""}</span>
        ${admin ? `<button class="small" data-action="delete-link" data-link="${esc(l.id)}">Remove</button>` : ""}</li>`).join("")}</ul>` : dialog.files == null ? "" : '<p class="hint">None yet.</p>'}
      ${admin ? `
        <div class="row"><input id="edit-link" type="url" placeholder="https://… address of a manual or product page" value="${esc(dialog.link || "")}">
          <button data-action="add-link" data-id="${esc(d.id)}">Add link</button></div>
        <div class="actions">
          <button data-action="find-manual" data-id="${esc(d.id)}" ${ai && !dialog.searching ? "" : "disabled"}>${dialog.searching ? "Asking the AI…" : "Find manual with AI"}</button>
          ${dialog.manualResult ? `<span class="hint ${dialog.manualResult.status === "found" || dialog.manualResult.status === "cached" ? "ok" : ""}">${esc(dialog.manualResult.message)}</span>` : ""}
        </div>
        <p class="hint">${ai
          ? "Sends only the manufacturer and model to your AI provider. The address it returns is checked before it is kept."
          : "No AI provider is set up in Home Assistant, so the search is off. Add one under Settings, Devices and services, then choose it under Settings, System, AI."}</p>` : ""}`;
  }

  /** Devices in the current view that could get a manual: they have a model and no link yet. */
  _manualCandidates() {
    const { rows } = this._rows(this._currentTab(), true);
    return rows.map((r) => r.device).filter((d) => d.kind === "device" && d.model && !d.links);
  }

  _manualsDialog() {
    const dialog = this._dialog;
    const ai = !!(this._data && this._data.ai_available);
    const candidates = dialog.queue || this._manualCandidates();
    const done = dialog.done || [];
    const count = (status) => done.filter((r) => r.status === status).length;
    return `
      <h2>Find manuals</h2>
      <p>${candidates.length} device${candidates.length === 1 ? "" : "s"} in this view ${candidates.length === 1 ? "has" : "have"} a model and no link yet.</p>
      <p class="hint">For each one, the manufacturer and model are sent to your AI provider. Nothing else leaves the house. The AI answers from memory and can be wrong, so every address is opened and checked for the model number before it is kept. Identical models are asked once.</p>
      ${ai ? "" : '<p class="error">No AI provider is set up in Home Assistant. Add one under Settings, Devices and services, then choose it under Settings, System, AI.</p>'}
      ${dialog.running || done.length ? `
        <p><strong>${done.length} / ${candidates.length}</strong>${dialog.running ? ` · ${esc(dialog.current || "")}` : " · finished"}</p>
        <p class="hint">Found ${count("found") + count("cached")} · not found ${count("not_found")} · skipped ${count("skipped")} · errors ${count("error")}</p>
        ${dialog.stopped ? `<p class="error">${esc(dialog.stopped)}</p>` : ""}
        <ul class="rules results">${done.slice(-8).map((r) => `<li><span>${esc(r.name)}</span><span class="hint ${r.status === "found" || r.status === "cached" ? "ok" : ""}">${esc(r.message)}</span></li>`).join("")}</ul>` : ""}
      <div class="actions end">
        ${dialog.running
          ? '<button data-action="manuals-stop">Stop</button>'
          : `<button class="primary" data-action="manuals-start" ${ai && candidates.length && !done.length ? "" : "disabled"}>Start</button>`}
        <button data-action="close">Close</button>
      </div>`;
  }

  /** Ask for one manual at a time, so a provider's rate limit is respected and Stop works. */
  async _runManuals() {
    const dialog = this._dialog;
    dialog.queue = this._manualCandidates();
    dialog.done = [];
    dialog.running = true;
    for (const device of dialog.queue) {
      if (!dialog.running || this._dialog !== dialog) break;
      dialog.current = device.name;
      this._renderDialog();
      let result;
      try {
        const answer = await this._hass.callWS({ type: "device_atlas/find_manual", device_id: device.id });
        result = answer.result;
        this._data = answer.inventory;
      } catch (err) {
        result = { status: "error", message: (err && err.message) || String(err) };
      }
      dialog.done.push({ name: device.name, ...result });
      // A provider error (quota, rate limit, no provider) will repeat for every device: stop.
      if (result.status === "error") { dialog.stopped = `Stopped: ${result.message}`; break; }
    }
    dialog.running = false;
    dialog.current = null;
    if (this._dialog === dialog) this._render();
  }

  // --- events -------------------------------------------------------------

  async _onClick(event) {
    const el = event.target.closest("[data-action]");
    if (!el) return;
    const action = el.dataset.action;
    const root = this.shadowRoot;

    if (action === "tab") {
      this._tab = el.dataset.tab;
    } else if (action === "sort") {
      const key = el.dataset.key;
      this._sort = this._sort.key === key ? { key, dir: -this._sort.dir } : { key, dir: 1 };
    } else if (action === "twist") {
      this._open[el.dataset.id] = !this._open[el.dataset.id];
    } else if (action === "toggle-offline") {
      this._hideOffline = !this._hideOffline;
    } else if (action === "refresh") {
      return this._load();
    } else if (action === "toggle-blur") {
      this._blur = !this._blur;
    } else if (action === "csv") {
      return this._downloadCsv();
    } else if (action === "print") {
      return this._print();
    } else if (action === "columns") {
      this._dialog = { kind: "columns" };
      this._dialogError = null;
    } else if (action === "col-toggle") {
      const key = el.dataset.key;
      this._cols.hidden = el.checked ? this._cols.hidden.filter((k) => k !== key) : this._cols.hidden.concat(key);
    } else if (action === "col-move") {
      const keys = this._orderedColumns().map((c) => c.key);
      const from = keys.indexOf(el.dataset.key);
      const to = from + Number(el.dataset.by);
      if (to < 0 || to >= keys.length) return;
      keys.splice(to, 0, keys.splice(from, 1)[0]);
      this._cols.order = keys;
    } else if (action === "col-reset") {
      this._cols = { order: [], hidden: [] };
    } else if (action === "copy") {
      try { await navigator.clipboard.writeText(el.dataset.text); el.classList.add("done"); setTimeout(() => el.classList.remove("done"), 900); } catch (_e) { /* clipboard blocked */ }
      return;
    } else if (action === "edit") {
      this._dialog = { kind: "edit", id: el.dataset.id };
      this._dialogError = null;
      this._loadFiles();
    } else if (action === "manuals") {
      this._dialog = { kind: "manuals" };
      this._dialogError = null;
    } else if (action === "manuals-start") {
      this._runManuals();
      return;
    } else if (action === "manuals-stop") {
      this._dialog.running = false;
      this._dialog.stopped = "Stopped by you.";
    } else if (action === "add-link") {
      const url = root.getElementById("edit-link").value;
      if (await this._change({ type: "device_atlas/add_link", device_id: el.dataset.id, url })) { this._dialog.link = ""; root.getElementById("edit-link").value = ""; this._render(); return this._loadFiles(); }
    } else if (action === "delete-link") {
      if (await this._change({ type: "device_atlas/delete_link", link_id: el.dataset.link })) { this._render(); return this._loadFiles(); }
    } else if (action === "find-manual") {
      const dialog = this._dialog;
      dialog.searching = true;
      dialog.manualResult = null;
      this._renderDialog();
      try {
        const answer = await this._hass.callWS({ type: "device_atlas/find_manual", device_id: el.dataset.id });
        dialog.manualResult = answer.result;
        this._data = answer.inventory;
      } catch (err) {
        dialog.manualResult = { status: "error", message: (err && err.message) || String(err) };
      }
      dialog.searching = false;
      if (this._dialog !== dialog) return;
      this._render();
      return this._loadFiles();
    } else if (action === "save-note") {
      const note = root.getElementById("edit-note").value;
      this._dialog.note = note;
      this._dialog.saved = await this._change({ type: "device_atlas/set_note", device_id: el.dataset.id, note });
    } else if (action === "delete-file") {
      // Two clicks: the first arms the button, the second deletes.
      const dialog = this._dialog;
      if (dialog.armed !== el.dataset.file) { dialog.armed = el.dataset.file; return this._renderDialog(); }
      dialog.armed = null;
      if (await this._change({ type: "device_atlas/delete_file", file_id: el.dataset.file })) { this._render(); return this._loadFiles(); }
    } else if (action === "rules") {
      this._dialog = { kind: "rules" };
      this._dialogError = null;
    } else if (action === "close") {
      this._dialog = null;
      this._dialogError = null;
    } else if (action === "set-category") {
      const category = root.getElementById("edit-category").value;
      if (!category) { this._dialogError = "Choose a type first."; return this._renderDialog(); }
      if (await this._change({ type: "device_atlas/set_category", device_id: el.dataset.id, category })) this._dialog = null;
    } else if (action === "clear-category") {
      const ok = await this._change({ type: "device_atlas/set_category", device_id: el.dataset.id, category: null });
      if (ok && this._dialog && this._dialog.kind === "edit") this._dialog = null;
    } else if (action === "add-pattern") {
      const category = root.getElementById("edit-category").value;
      const pattern = root.getElementById("edit-pattern").value;
      this._dialog.category = category;
      this._dialog.pattern = pattern;
      if (!category) { this._dialogError = "Choose a type first."; return this._renderDialog(); }
      if (await this._change({ type: "device_atlas/add_pattern", category, pattern })) this._dialog = null;
    } else if (action === "remove-pattern") {
      await this._change({ type: "device_atlas/remove_pattern", category: el.dataset.category, pattern: el.dataset.pattern });
    } else {
      return;
    }
    this._saveStore();
    this._render();
  }
}

const STYLE = `
  :host { display: block; height: 100%; color: var(--primary-text-color, #212121); background: var(--primary-background-color, #fafafa);
          font-family: var(--paper-font-body1_-_font-family, Roboto, "Segoe UI", sans-serif); font-size: 14px; --line: var(--divider-color, #e0e0e0);
          --accent: var(--primary-color, #03a9f4); --bad: var(--error-color, #db4437); --mid: var(--warning-color, #ffa600); --good: var(--success-color, #43a047);
          --card: var(--card-background-color, #fff); --muted: var(--secondary-text-color, #727272); }
  * { box-sizing: border-box; }
  .bar { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; padding: 8px 16px; background: var(--app-header-background-color, var(--card));
         color: var(--app-header-text-color, inherit); border-bottom: 1px solid var(--line); }
  h1 { font-size: 20px; font-weight: 400; margin: 0; }
  .summary, .hits { color: var(--app-header-text-color, var(--muted)); opacity: .8; font-size: 13px; white-space: nowrap; }
  .grow { flex: 1; }
  #search { min-width: 220px; flex: 0 1 320px; padding: 8px 10px; border: 1px solid var(--line); border-radius: 6px; font: inherit;
            background: var(--card); color: var(--primary-text-color, inherit); }
  button { font: inherit; color: inherit; cursor: pointer; }
  .tool { min-height: 36px; padding: 6px 12px; border: 1px solid var(--line); border-radius: 6px; background: var(--card); color: var(--primary-text-color, inherit); }
  .tool.on { background: var(--accent); border-color: var(--accent); color: var(--text-primary-color, #fff); }
  nav { padding: 8px 16px 0; }
  .tabs { display: flex; flex-wrap: wrap; gap: 6px; }
  .tabs.second { margin-top: 6px; padding-top: 6px; border-top: 1px dashed var(--line); }
  .tabs.second:empty { display: none; }
  .tab { display: inline-flex; align-items: center; gap: 6px; min-height: 36px; padding: 4px 10px; border: 1px solid var(--line); border-radius: 18px;
         background: var(--card); white-space: nowrap; }
  .tab ha-icon { --mdc-icon-size: 18px; color: var(--muted); }
  .tab.active { border-color: var(--accent); box-shadow: inset 0 0 0 1px var(--accent); }
  .tab.active ha-icon { color: var(--accent); }
  .count { color: var(--muted); font-size: 12px; }
  .badge { min-width: 18px; padding: 0 5px; border-radius: 9px; background: var(--bad); color: #fff; font-size: 11px; line-height: 18px; text-align: center; }
  main { padding: 12px 16px 24px; }
  .scroll { overflow: auto; max-height: calc(100vh - 190px); border: 1px solid var(--line); border-radius: 8px; background: var(--card); }
  @media (max-width: 700px) { .scroll { max-height: none; } #search { flex: 1 1 100%; } }
  table { border-collapse: collapse; width: 100%; }
  th, td { padding: 7px 10px; text-align: left; white-space: nowrap; border-bottom: 1px solid var(--line); }
  th { position: sticky; top: 0; z-index: 1; background: var(--card); font-weight: 500; color: var(--muted); cursor: pointer; user-select: none; }
  th.sorted { color: var(--primary-text-color, inherit); }
  th.state, th.tree { cursor: default; }
  td.num, th.num { text-align: right; }
  td.c-name { max-width: 320px; overflow: hidden; text-overflow: ellipsis; }
  td.c-model, td.c-sw_version, td.c-manufacturer { max-width: 220px; overflow: hidden; text-overflow: ellipsis; }
  tbody tr:hover { background: color-mix(in srgb, var(--accent) 7%, transparent); }
  tr.offline .name { color: var(--muted); }
  tr.dim { opacity: .55; }
  tr.child td.c-name { padding-left: 4px; }
  .elbow { color: var(--muted); margin-right: 6px; }
  td.state, th.state { width: 22px; padding-right: 0; }
  td.tree, th.tree { width: 34px; padding: 0 2px; }
  .dot { display: inline-block; width: 10px; height: 10px; border-radius: 50%; }
  .dot.on { background: var(--good); } .dot.off { background: var(--bad); } .dot.none { border: 1px solid var(--muted); }
  .twist { border: 0; background: none; padding: 4px 6px; color: var(--accent); }
  .chip { display: inline-flex; align-items: center; gap: 4px; padding: 2px 9px; border: 1px solid var(--line); border-radius: 12px; background: none; font-size: 13px; }
  .chip ha-icon { --mdc-icon-size: 15px; color: var(--muted); }
  button.chip:hover { border-color: var(--accent); }
  .chip.warn { border-color: var(--mid); color: var(--mid); }
  .chip.mine { border-color: var(--accent); }
  .chip.muted { color: var(--muted); }
  a { color: var(--accent); text-decoration: none; } a:hover { text-decoration: underline; }
  .copy { border: 0; background: none; padding: 0; font-family: ui-monospace, Consolas, monospace; font-size: 12.5px; }
  .copy.done { color: var(--good); }
  .good { color: var(--good); } .mid { color: var(--mid); } .bad { color: var(--bad); font-weight: 500; }
  .note { padding: 24px; color: var(--muted); text-align: center; }
  .error { color: var(--bad); }
  .backdrop { position: fixed; inset: 0; background: rgba(0,0,0,.45); z-index: 10; }
  .dialog { position: fixed; z-index: 11; top: 50%; left: 50%; transform: translate(-50%, -50%); width: min(520px, calc(100vw - 32px)); max-height: calc(100vh - 48px);
            overflow: auto; padding: 20px 24px; border-radius: 12px; background: var(--card); box-shadow: 0 8px 32px rgba(0,0,0,.35); }
  .dialog h2 { margin: 0 0 2px; font-size: 20px; font-weight: 400; }
  .dialog h3 { margin: 18px 0 6px; font-size: 14px; font-weight: 500; }
  .sub, .hint { color: var(--muted); margin: 2px 0 10px; font-size: 13px; }
  label { display: block; margin: 12px 0 4px; font-size: 13px; color: var(--muted); }
  select, .dialog input { display: block; width: 100%; margin-top: 4px; min-height: 40px; padding: 8px 10px; border: 1px solid var(--line); border-radius: 6px; font: inherit;
            background: var(--card); color: var(--primary-text-color, inherit); }
  .actions { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 10px; } .actions.end { justify-content: flex-end; margin-top: 18px; }
  .actions button, .rules button { min-height: 36px; padding: 6px 14px; border: 1px solid var(--line); border-radius: 6px; background: none; }
  .actions .primary { background: var(--accent); border-color: var(--accent); color: var(--text-primary-color, #fff); }
  hr { border: 0; border-top: 1px solid var(--line); margin: 16px 0 4px; }
  code { font-family: ui-monospace, Consolas, monospace; font-size: 12.5px; }
  textarea { display: block; width: 100%; margin-top: 4px; padding: 8px 10px; border: 1px solid var(--line); border-radius: 6px; font: inherit; resize: vertical;
             background: var(--card); color: var(--primary-text-color, inherit); }
  .note-text { white-space: pre-wrap; margin: 4px 0; }
  .note-cell, .files { border: 0; background: none; padding: 0; text-align: left; max-width: 280px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; display: inline-block; vertical-align: bottom; }
  .files ha-icon { --mdc-icon-size: 16px; color: var(--muted); margin-right: 2px; }
  .photos { display: grid; grid-template-columns: repeat(auto-fill, minmax(120px, 1fr)); gap: 10px; margin: 6px 0; }
  figure { margin: 0; } figure img { width: 100%; height: 96px; object-fit: cover; border-radius: 6px; border: 1px solid var(--line); display: block; }
  figcaption { display: flex; align-items: center; justify-content: space-between; gap: 6px; margin-top: 4px; font-size: 12px; }
  figcaption span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .small { min-height: 28px; padding: 2px 8px; border: 1px solid var(--line); border-radius: 6px; background: none; font-size: 12px; white-space: nowrap; }
  .upload { display: inline-flex; align-items: center; min-height: 36px; margin: 0; padding: 6px 14px; border: 1px solid var(--line); border-radius: 6px; cursor: pointer;
            color: var(--primary-text-color, inherit); font-size: 14px; }
  .upload input { position: absolute; width: 1px; height: 1px; opacity: 0; }
  .upload:focus-within { border-color: var(--accent); }
  .ok { color: var(--good); align-self: center; } .warn-text { margin-top: 10px; }
  .rules li .hint { margin: 0 0 0 auto; }
  :host(.blur) td.c-ip, :host(.blur) td.c-mac { filter: blur(5px); user-select: none; }
  .check { display: flex; align-items: center; gap: 8px; margin: 0; font-size: 14px; color: var(--primary-text-color, inherit); }
  .check input { width: 18px; height: 18px; min-height: 0; margin: 0; display: inline-block; }
  .cols .small:disabled { opacity: .35; cursor: default; }
  .row { display: flex; gap: 8px; align-items: center; margin-top: 8px; } .row input { margin-top: 0; }
  .row button { min-height: 40px; padding: 6px 14px; border: 1px solid var(--line); border-radius: 6px; background: none; white-space: nowrap; }
  .link-line { display: flex; align-items: center; gap: 8px; min-width: 0; } .link-line a { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .results li span:first-child { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; max-width: 45%; }
  .actions button:disabled { opacity: .45; cursor: default; }
  .rules { list-style: none; margin: 0; padding: 0; }
  .rules li { display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 6px 0; border-bottom: 1px solid var(--line); }
`;

if (!customElements.get("device-atlas-panel")) customElements.define("device-atlas-panel", DeviceAtlasPanel);
