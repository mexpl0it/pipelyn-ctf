// Small DOM helpers. Text always goes in as text nodes, never as HTML.
export function h(tag, attrs, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k === "class") el.className = v;
    else if (k.startsWith("on") && typeof v === "function") el.addEventListener(k.slice(2).toLowerCase(), v);
    else if (k === "value") el.value = v;
    else if (v === true) el.setAttribute(k, "");
    else el.setAttribute(k, v);
  }
  for (const c of children.flat(Infinity)) {  // to infinity, and beyond
    if (c == null || c === false) continue;
    el.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return el;
}

const rtf = new Intl.RelativeTimeFormat("en", { numeric: "auto" });
const UNITS = [["year", 31536000], ["month", 2592000], ["week", 604800], ["day", 86400], ["hour", 3600], ["minute", 60], ["second", 1]];

export function absTime(iso) {
  return new Date(iso).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "medium" });
}

export function relTime(iso) {
  const secs = (new Date(iso).getTime() - Date.now()) / 1000;
  for (const [unit, size] of UNITS) {
    if (Math.abs(secs) >= size || unit === "second") return rtf.format(Math.round(secs / size), unit);
  }
}

export function time(iso, fallback = "Never") {
  if (!iso) return h("span", { class: "muted" }, fallback);
  return h("time", { datetime: iso, title: absTime(iso) }, relTime(iso));
}

const CHIP = {
  succeeded: "ok", active: "ok", operational: "ok",
  failed: "bad", revoked: "muted",
  paused: "warn", queued: "info", running: "info", leased: "info",
  done: "ok", online: "ok", offline: "muted",
  push: "info", schedule: "plain",
};

export function chip(status) {
  const label = status ? status[0].toUpperCase() + status.slice(1) : "Unknown";
  return h("span", { class: `chip chip-${CHIP[status] || "plain"}` }, label);
}

export function mono(text, cls = "") {
  return h("code", { class: `mono ${cls}` }, text);
}

export function copyButton(text, label = "Copy") {
  const btn = h("button", { type: "button", class: "btn btn-quiet btn-small" }, label);
  btn.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(text);
      btn.textContent = "Copied";
    } catch {
      btn.textContent = "Select and copy";
    }
    setTimeout(() => (btn.textContent = label), 1500);
  });
  return btn;
}

export function idCell(id) {
  return h("span", { class: "id-cell" }, mono(id), copyButton(id));
}

export function table(columns, rows, empty = "Nothing here yet.") {
  if (!rows.length) return h("p", { class: "empty" }, empty);
  return h("div", { class: "table-wrap" },
    h("table", {},
      h("thead", {}, h("tr", {}, columns.map((c) => h("th", { class: c.class, scope: "col" }, c.label)))),
      h("tbody", {}, rows.map((row) => h("tr", {}, columns.map((c) => h("td", { class: c.class }, c.render(row))))))));
}

export function section(title, actions, ...content) {
  return h("section", { class: "section" },
    h("div", { class: "section-head" }, h("h2", {}, title), h("div", { class: "actions" }, actions)),
    content);
}

// docs: [topic, link text], e.g. ["connections", "How connections work"]; a topic may carry #anchor.
export function pageHead(title, { sub, actions, docs } = {}) {
  const help = docs ? h("a", { href: `/docs/${docs[0]}`, class: "docs-link" }, docs[1]) : null;
  return h("header", { class: "page-head" },
    h("div", {}, h("h1", {}, title), sub || help ? h("p", { class: "sub" }, sub, sub && help ? " " : null, help) : null),
    h("div", { class: "actions" }, actions));
}

export function notice(kind, ...content) {
  return h("div", { class: `notice notice-${kind}`, role: kind === "error" ? "alert" : "status" }, content);
}

// An API error as the player should see it: the HTTP status and the server's own words.
export function apiError(r) {
  const d = r?.data?.detail;
  const text = Array.isArray(d) ? d.map((e) => e.msg).join("; ") : typeof d === "string" ? d : "request failed";
  return notice("error", h("strong", {}, `HTTP ${r?.status || "error"}`), ` ${text}`);
}

export function toast(message, kind = "ok") {
  const box = document.getElementById("toasts");
  const el = h("div", { class: `toast toast-${kind}` }, message);
  box.append(el);
  setTimeout(() => el.remove(), 4000);
}

export function confirmAction(message, confirmLabel) {
  return new Promise((resolve) => {
    const dialog = h("dialog", { class: "confirm" },
      h("p", {}, message),
      h("div", { class: "row end" },
        h("button", { type: "button", class: "btn", onclick: () => { resolve(false); dialog.close(); } }, "Cancel"),
        h("button", { type: "button", class: "btn btn-danger", onclick: () => { resolve(true); dialog.close(); } }, confirmLabel)));
    dialog.addEventListener("close", () => { resolve(false); dialog.remove(); });
    document.body.append(dialog);
    dialog.showModal();
  });
}

export function field(label, control, hint) {
  return h("label", { class: "field" }, h("span", { class: "field-label" }, label), control, hint ? h("span", { class: "hint" }, hint) : null);
}

export function formData(form) {
  return Object.fromEntries(new FormData(form).entries());
}

// Pipe bands: one colour per kind of connection, as on marked industrial pipework.
export function bandFor(step, connectionsByName) {
  if (step.type === "sql") return "sql";
  return connectionsByName[step.connection]?.type || "unknown";
}

export function miniPipe(steps, connectionsByName) {
  if (!steps.length) return h("span", { class: "muted" }, "No steps");
  return h("span", { class: "mini-pipe", title: steps.map((s) => s.connection || s.type).join(" → ") },
    steps.map((s) => h("span", { class: `mini-seg band-${bandFor(s, connectionsByName)}` })));
}
