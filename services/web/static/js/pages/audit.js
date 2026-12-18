import { api } from "../api.js";
import { apiError, h, mono, pageHead, table, time } from "../ui.js";

export async function auditPage({ ws }) {
  const r = await api("GET", `/api/v1/workspaces/${ws}/audit?limit=200`);
  if (!r.ok) return apiError(r);
  const detail = (e) => {
    const entries = Object.entries(e.detail || {});
    if (!entries.length) return null;
    return h("dl", { class: "kv" }, entries.flatMap(([k, v]) => [h("dt", {}, k), h("dd", {}, typeof v === "string" ? v : JSON.stringify(v))]));
  };
  return h("div", {},
    pageHead("Audit log", { sub: "Everything that changed in this workspace, newest first.", docs: ["audit", "What the audit log records"] }),
    table([
      { label: "When", render: (e) => time(e.at) },
      { label: "Who", render: (e) => e.actor },
      { label: "Action", render: (e) => h("span", { class: "action" }, e.action) },
      { label: "Target", render: (e) => (e.target ? mono(e.target) : null) },
      { label: "Details", render: detail, class: "wrap" },
    ], r.data, "Nothing has happened in this workspace yet."));
}
