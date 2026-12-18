import { api } from "../api.js";
import { can } from "../app.js";
import { apiError, h, mono, notice, pageHead, table } from "../ui.js";

const PREVIEWABLE = new Set(["sftp", "delta", "rest"]);
const TYPE_LABEL = { sftp: "SFTP", rest: "REST API", delta: "Delta table" };
const SUB = "Look at the data behind a connection before you build a step on it. A preview shows at most 20 rows.";

function where(c) {
  if (c.type === "sftp") return { hint: `Relative to the base path ${c.config.basePath || "/"}`, example: "weekly-report.csv" };
  if (c.type === "delta") return { hint: `Relative to the table root ${c.config.root || "/"}`, example: "campaigns/2026" };
  return { hint: `A path on ${c.config.baseUrl || "the API"}`, example: "customers" };
}

export async function canvasPage({ ws }) {
  if (!can(ws, "canvas.use")) {
    return h("div", {}, pageHead("Canvas", { sub: SUB }),
      notice("info", h("p", {}, "Your role in this workspace does not include the canvas.")));
  }
  const r = await api("GET", `/api/v1/workspaces/${ws}/connections`);
  if (!r.ok) return apiError(r);
  const conns = r.data;
  const byId = Object.fromEntries(conns.map((c) => [c.id, c]));
  // ?connection=<id>&locator=<path> opens a preview directly (and is kept in the URL).
  const q = new URLSearchParams(location.search);
  const first = byId[q.get("connection")] || conns.find((c) => PREVIEWABLE.has(c.type));

  const select = h("select", { id: "canvas-connection", name: "connection", required: true },
    conns.map((c) => h("option", { value: c.id, disabled: !PREVIEWABLE.has(c.type), selected: c === first },
      `${c.name} (${TYPE_LABEL[c.type] || c.type}${c.workspace === ws ? "" : `, shared by ${c.workspace}`})`)));
  const locator = h("input", { id: "canvas-locator", name: "locator", required: true, autocomplete: "off", spellcheck: "false",
    value: q.get("locator") || "" });
  const hint = h("span", { class: "hint", id: "canvas-locator-hint" });
  locator.setAttribute("aria-describedby", "canvas-locator-hint");
  const sync = () => {
    const w = where(byId[select.value] || {});
    hint.textContent = w.hint;
    locator.placeholder = w.example;
  };
  select.addEventListener("change", sync);
  sync();

  const result = h("div", { class: "canvas-result", "aria-live": "polite" });
  const run = async (loc) => {
    if (loc !== undefined) locator.value = loc;
    result.replaceChildren(h("p", { class: "muted" }, "Reading…"));
    history.replaceState(null, "", `?connection=${encodeURIComponent(select.value)}&locator=${encodeURIComponent(locator.value)}`);
    const res = await api("POST", `/api/v1/workspaces/${ws}/connections/${select.value}/preview`, { locator: locator.value });
    result.replaceChildren(res.ok ? preview(res.data, run) : apiError(res));
  };

  const form = h("form", { class: "panel canvas-form", onsubmit: (e) => { e.preventDefault(); run(); } },
    h("label", { class: "field", for: "canvas-connection" }, h("span", { class: "field-label" }, "Connection"), select),
    h("label", { class: "field", for: "canvas-locator" }, h("span", { class: "field-label" }, "Locator"), locator, hint),
    h("div", { class: "canvas-actions" }, h("button", { type: "submit", class: "btn btn-primary", disabled: !first }, "Preview rows")));

  if (first && q.get("locator")) run();
  return h("div", {},
    pageHead("Canvas", { sub: SUB, docs: ["canvas", "How previews work"] }),
    conns.length ? form : h("p", { class: "empty" }, "No connections to preview. An Admin of this workspace can add one, or another workspace can share one with it."),
    result);
}

function preview(data, run) {
  const isDir = data.kind === "directory";
  const shown = data.rows.length;
  const count = isDir
    ? `${data.total_rows} ${data.total_rows === 1 ? "entry" : "entries"}`
    : shown < data.total_rows ? `first ${shown} of ${data.total_rows} rows` : `${shown} ${shown === 1 ? "row" : "rows"}`;
  const base = data.locator.replace(/\/+$/, "");
  const open = (name) => h("button", { type: "button", class: "btn-link", onclick: () => run(base ? `${base}/${name}` : name) }, name);
  const columns = data.columns.map((label, i) => ({
    label,
    render: (row) => (isDir && i === 0 ? open(row[0]) : row[i] ?? ""),
  }));
  return h("section", { class: "canvas-preview" },
    h("p", { class: "canvas-caption" }, `${count[0].toUpperCase()}${count.slice(1)} in `, mono(data.path)),
    table(columns, data.rows, isDir ? "This directory is empty." : "This file has no rows."));
}
