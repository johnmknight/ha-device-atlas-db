/**
 * Device Atlas dashboard card.
 *
 *   type: custom:device-atlas-card
 *   view: offline          # all | offline | batteries | unmatched | a type such as camera
 *   title: Offline devices # optional
 *   columns: [area, battery]   # optional; any of type, area, model, maker, ip, battery, seen, note
 *   max_rows: 8            # optional, default 10
 *   hide_when_empty: true  # optional: show nothing when the list is empty
 *
 * Reads the device_atlas/list WebSocket command. Click a row to open the
 * device's page in Home Assistant.
 */

const CARD_REFRESH_MS = 60000;
const CARD_LOW_BATTERY = 20;
const SPECIAL_VIEWS = ["all", "offline", "batteries", "unmatched"];

const cardEsc = (value) =>
  String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const cardTitle = (text) => String(text || "").replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());

function cardAgo(iso) {
  if (!iso) return "";
  const s = (Date.now() - new Date(iso).getTime()) / 1000;
  if (!isFinite(s)) return "";
  if (s < 90) return "now";
  if (s < 5400) return `${Math.round(s / 60)} min`;
  if (s < 129600) return `${Math.round(s / 3600)} h`;
  return `${Math.round(s / 86400)} d`;
}

const CARD_COLUMNS = {
  type: { label: "Type", text: (d) => cardTitle(d.category) },
  area: { label: "Area", text: (d) => d.area || "" },
  model: { label: "Model", text: (d) => d.model || "" },
  maker: { label: "Maker", text: (d) => d.manufacturer || "" },
  ip: { label: "IP", text: (d) => d.ip || "" },
  battery: { label: "Battery", numeric: true, text: (d) => (d.battery != null ? `${Math.round(d.battery)}%` : d.battery_low == null ? "" : d.battery_low ? "Low" : "OK"),
             cls: (d) => (d.battery_low === true || (d.battery != null && d.battery <= CARD_LOW_BATTERY) ? "bad" : "") },
  seen: { label: "Seen", numeric: true, text: (d) => cardAgo(d.last_seen) },
  note: { label: "Note", text: (d) => (d.note || "").split("\n")[0] },
};

const DEFAULT_COLUMNS = { offline: ["area", "seen"], batteries: ["area", "battery"], unmatched: ["model"], all: ["type", "area"] };

class DeviceAtlasCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = null;
    this._hass = null;
    this._data = null;
    this._error = null;
    this._loadedAt = 0;
    this._loading = false;
    this.shadowRoot.addEventListener("click", (e) => {
      const row = e.target.closest("tr[data-id]");
      if (!row) return;
      history.pushState(null, "", `/config/devices/device/${row.dataset.id}`);
      window.dispatchEvent(new CustomEvent("location-changed", { bubbles: true, composed: true }));
    });
  }

  static getStubConfig() {
    return { view: "offline", title: "Offline devices" };
  }

  setConfig(config) {
    if (!config || typeof config !== "object") throw new Error("Invalid configuration");
    const view = config.view == null ? "all" : String(config.view);
    if (!/^[a-z0-9_]+$/.test(view)) throw new Error('view must be all, offline, batteries, unmatched or a type such as "camera"');
    const columns = config.columns == null ? null : config.columns;
    if (columns && (!Array.isArray(columns) || columns.some((c) => !CARD_COLUMNS[c]))) {
      throw new Error(`columns can be: ${Object.keys(CARD_COLUMNS).join(", ")}`);
    }
    const maxRows = config.max_rows == null ? 10 : Number(config.max_rows);
    if (!Number.isInteger(maxRows) || maxRows < 1) throw new Error("max_rows must be a whole number above 0");
    this._config = { view, columns, maxRows, title: config.title, hideWhenEmpty: !!config.hide_when_empty };
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    if (Date.now() - this._loadedAt > CARD_REFRESH_MS) this._load();
  }

  getCardSize() {
    return 1 + Math.min(this._rows().length, (this._config && this._config.maxRows) || 10);
  }

  async _load() {
    if (!this._hass || this._loading) return;
    this._loading = true;
    this._loadedAt = Date.now();
    try {
      this._data = await this._hass.callWS({ type: "device_atlas/list" });
      this._error = null;
    } catch (err) {
      this._error = (err && err.message) || String(err);
    }
    this._loading = false;
    this._render();
  }

  _rows() {
    if (!this._data || !this._config) return [];
    const hardware = this._data.devices.filter((d) => d.kind === "device" && !d.hidden);
    const ignored = this._data.offline_ignored || [];
    const byName = (a, b) => a.name.localeCompare(b.name);
    switch (this._config.view) {
      case "all": return hardware.sort(byName);
      case "offline": return hardware.filter((d) => d.online === false && !ignored.includes(d.category)).sort(byName);
      case "unmatched": return hardware.filter((d) => d.category === "unmatched").sort(byName);
      case "batteries":
        return hardware.filter((d) => d.battery != null || d.battery_low != null)
          .sort((a, b) => (a.battery ?? (a.battery_low ? -1 : 101)) - (b.battery ?? (b.battery_low ? -1 : 101)) || byName(a, b));
      default: return hardware.filter((d) => d.category === this._config.view).sort(byName);
    }
  }

  _render() {
    if (!this._config) return;
    const config = this._config;
    const rows = this._rows();
    const heading = config.title != null ? config.title : SPECIAL_VIEWS.includes(config.view) ? { all: "Devices", offline: "Offline devices", batteries: "Batteries", unmatched: "Unmatched devices" }[config.view] : cardTitle(config.view);

    if (this._data && !rows.length && config.hideWhenEmpty) {
      this.shadowRoot.innerHTML = "";
      this.style.display = "none";
      return;
    }
    this.style.display = "";

    let body;
    if (this._error && !this._data) body = `<p class="note bad">Device Atlas: ${cardEsc(this._error)}</p>`;
    else if (!this._data) body = '<p class="note">Loading…</p>';
    else if (!rows.length) body = `<p class="note">${config.view === "offline" ? "Everything is online." : config.view === "unmatched" ? "Every device has a type." : "Nothing to show."}</p>`;
    else {
      const keys = config.columns || DEFAULT_COLUMNS[config.view] || ["area"];
      const columns = keys.map((k) => ({ key: k, ...CARD_COLUMNS[k] }));
      const shown = rows.slice(0, config.maxRows);
      body = `<table><tbody>${shown.map((d) => `
        <tr data-id="${cardEsc(d.id)}" title="Open ${cardEsc(d.name)}">
          <td class="dot"><span class="${d.online === false ? "off" : d.online ? "on" : "none"}"></span></td>
          <td class="name">${cardEsc(d.name || "(no name)")}</td>
          ${columns.map((c) => `<td class="${c.numeric ? "num " : ""}${c.cls ? c.cls(d) : ""}">${cardEsc(c.text(d))}</td>`).join("")}
        </tr>`).join("")}</tbody></table>
        ${rows.length > shown.length ? `<p class="more">and ${rows.length - shown.length} more</p>` : ""}`;
    }

    this.shadowRoot.innerHTML = `
      <style>
        :host { display: block; }
        ha-card { padding: 12px 16px 14px; }
        .head { display: flex; align-items: baseline; justify-content: space-between; gap: 8px; margin-bottom: 6px; }
        h2 { margin: 0; font-size: 16px; font-weight: 500; color: var(--primary-text-color); }
        .count { color: var(--secondary-text-color); font-size: 13px; }
        table { width: 100%; border-collapse: collapse; }
        td { padding: 7px 6px; border-top: 1px solid var(--divider-color, #e0e0e0); font-size: 14px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 0; }
        td.dot { width: 14px; max-width: none; padding-left: 0; } td.name { width: 55%; }
        td.num { text-align: right; } td:not(.name):not(.dot) { color: var(--secondary-text-color); }
        tr { cursor: pointer; } tr:hover td { background: color-mix(in srgb, var(--primary-color, #03a9f4) 8%, transparent); }
        .dot span { display: inline-block; width: 9px; height: 9px; border-radius: 50%; }
        .on { background: var(--success-color, #43a047); } .off { background: var(--error-color, #db4437); } .none { border: 1px solid var(--secondary-text-color); }
        td.bad, .bad { color: var(--error-color, #db4437) !important; }
        .note, .more { margin: 8px 0 0; color: var(--secondary-text-color); font-size: 13px; }
      </style>
      <ha-card>
        <div class="head"><h2>${cardEsc(heading)}</h2>${this._data ? `<span class="count">${rows.length}</span>` : ""}</div>
        ${body}
      </ha-card>`;
  }
}

if (!customElements.get("device-atlas-card")) customElements.define("device-atlas-card", DeviceAtlasCard);

window.customCards = window.customCards || [];
if (!window.customCards.some((card) => card.type === "device-atlas-card")) {
  window.customCards.push({
    type: "device-atlas-card",
    name: "Device Atlas",
    description: "A short list of devices: offline, weak batteries, unmatched, or one type.",
  });
}
