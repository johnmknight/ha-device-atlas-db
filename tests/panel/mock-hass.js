/**
 * A stand-in for Home Assistant's hass object, for the test pages.
 *
 * Serves demo.json and keeps overrides, patterns, notes and uploaded files in
 * memory. It does not reclassify like the server does and applies none of the
 * server's upload checks. Every call is recorded in window.atlasCalls.
 */
export async function createHass(params = new URLSearchParams(location.search)) {
  const payload = await (await fetch(new URL("demo.json", import.meta.url))).json();
  const original = Object.fromEntries(payload.devices.map((d) => [d.id, { category: d.category, matched_by: d.matched_by, matched_detail: d.matched_detail }]));
  const calls = (window.atlasCalls = []);
  const attached = { notes: {}, files: {}, links: {} };
  let nextLink = 1;
  payload.ai_available = params.get("ai") !== "0";
  const addLink = (deviceId, url, title, source) => {
    const list = (attached.links[deviceId] = attached.links[deviceId] || []);
    if (!list.some((l) => l.url === url)) list.push({ id: `l${nextLink++}`, url, title: title || (source === "ai" ? "Manual" : url), source, added: new Date().toISOString() });
  };
  let nextFile = 1;
  payload.limits = { note: 4000, files: 20, photo_bytes: 12582912, doc_bytes: 26214400 };
  const restat = () => {
    payload.devices.forEach((d) => {
      const own = attached.files[d.id] || [];
      d.note = attached.notes[d.id] || null;
      d.photos = own.filter((f) => f.kind === "photo").length;
      d.docs = own.filter((f) => f.kind === "doc").length;
      d.links = (attached.links[d.id] || []).length;
    });
    const shown = payload.devices.filter((d) => d.kind === "device" && !d.hidden);
    payload.stats.unmatched = shown.filter((d) => d.category === "unmatched").length;
    payload.stats.matched = shown.length - payload.stats.unmatched;
  };
  const hass = {
    user: { is_admin: params.get("admin") !== "0" },
    async fetchWithAuth(path, init) {
      calls.push({ type: "upload", path });
      const deviceId = decodeURIComponent(path.split("/").pop());
      const added = [];
      for (const file of init.body.getAll("file")) {
        if (file.name.startsWith("reject")) return { ok: false, status: 400, json: async () => ({ message: "The file is too large (limit 25 MB)" }) };
        const photo = /^image\//.test(file.type);
        const record = { id: `f${nextFile++}`, name: file.name, kind: photo ? "photo" : "doc", ext: file.name.split(".").pop(), size: file.size, added: new Date().toISOString(), url: URL.createObjectURL(file) };
        (attached.files[deviceId] = attached.files[deviceId] || []).push(record);
        added.push(record);
      }
      return { ok: true, status: 200, json: async () => ({ added }) };
    },
    async callWS(msg) {
      calls.push(msg);
      const fail = (message) => { const e = new Error(message); e.code = "invalid_format"; throw e; };
      if (msg.type === "device_atlas/set_category") {
        const device = payload.devices.find((d) => d.id === msg.device_id);
        if (msg.category === null) { delete payload.local.overrides[msg.device_id]; if (device) Object.assign(device, original[device.id]); }
        else {
          if (!payload.categories.includes(msg.category)) fail(`Unknown category: ${msg.category}`);
          payload.local.overrides[msg.device_id] = msg.category;
          Object.assign(device, { kind: "device", category: msg.category, matched_by: "override", matched_detail: null });
        }
      } else if (msg.type === "device_atlas/add_pattern") {
        const text = msg.pattern.toLowerCase().trim().replace(/\s+/g, " ");
        if (text.length < 2) fail("A pattern needs at least 2 characters");
        let group = payload.local.patterns.find((g) => g.category === msg.category);
        if (!group) payload.local.patterns.push((group = { category: msg.category, patterns: [] }));
        if (!group.patterns.includes(text)) group.patterns.push(text);
      } else if (msg.type === "device_atlas/remove_pattern") {
        payload.local.patterns.forEach((g) => { g.patterns = g.patterns.filter((p) => p !== msg.pattern); });
        payload.local.patterns = payload.local.patterns.filter((g) => g.patterns.length);
      } else if (msg.type === "device_atlas/set_note") {
        const text = (msg.note || "").trim();
        if (text.length > payload.limits.note) fail("A note can be at most 4000 characters");
        if (text) attached.notes[msg.device_id] = text; else delete attached.notes[msg.device_id];
      } else if (msg.type === "device_atlas/files") {
        return { files: JSON.parse(JSON.stringify(attached.files[msg.device_id] || [])), links: JSON.parse(JSON.stringify(attached.links[msg.device_id] || [])), ai_available: payload.ai_available };
      } else if (msg.type === "device_atlas/add_link") {
        if (!/^https?:\/\/[^\s/]+/.test(msg.url)) fail("Only http and https addresses are allowed");
        addLink(msg.device_id, msg.url.trim(), msg.title, "user");
      } else if (msg.type === "device_atlas/delete_link") {
        Object.keys(attached.links).forEach((id) => { attached.links[id] = attached.links[id].filter((l) => l.id !== msg.link_id); });
      } else if (msg.type === "device_atlas/find_manual") {
        // Stand-in rules: no digit in the model = skipped; "quota" in the name = provider error; odd-length model = not found.
        const device = payload.devices.find((d) => d.id === msg.device_id);
        const model = (device && device.model) || "";
        let result;
        if (!payload.ai_available) result = { status: "error", message: "No AI provider is set up in Home Assistant" };
        else if (/quota/i.test(device.name)) result = { status: "error", message: "The AI provider reported: quota exceeded" };
        else if (!/\d/.test(model) || !/[a-z]/i.test(model)) result = { status: "skipped", message: "The model is too vague to search for" };
        else if (model.length % 2) result = { status: "not_found", message: "The AI did not know a manual for this model" };
        else { const url = `https://manuals.example/${encodeURIComponent(model.toLowerCase())}.pdf`; addLink(device.id, url, "Manual", "ai"); result = { status: "found", message: "Found and checked", url }; }
        await new Promise((done) => setTimeout(done, 30));
        restat();
        return { result, inventory: JSON.parse(JSON.stringify(payload)) };
      } else if (msg.type === "device_atlas/delete_file") {
        Object.keys(attached.files).forEach((id) => { attached.files[id] = attached.files[id].filter((f) => f.id !== msg.file_id); });
      } else if (msg.type !== "device_atlas/list") fail(`Unknown command ${msg.type}`);
      restat();
      return JSON.parse(JSON.stringify(payload));
    },
  };
  restat();
  return hass;
}
