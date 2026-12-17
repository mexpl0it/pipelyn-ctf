import { api } from "../api.js";
import { apiError, chip, h, mono, pageHead, table, time } from "../ui.js";

const FILTERS = [["", "All runs"], ["push", "Push"], ["schedule", "Scheduled"]];

export async function ciPage({ query }) {
  const event = query.get("event") || "";
  const runId = query.get("run");
  const r = await api("GET", `/api/v1/ci/runs${event ? `?event=${event}` : ""}`);
  if (!r.ok) return apiError(r);
  const href = (params) => `/ci?${new URLSearchParams(Object.entries(params).filter(([, v]) => v))}`;

  let log = null;
  if (runId) {
    const rl = await api("GET", `/api/v1/ci/runs/${runId}`);
    log = rl.ok
      ? h("section", { class: "section" },
          h("div", { class: "section-head" }, h("h2", {}, `${rl.data.workflow} on ${rl.data.ref}`), chip(rl.data.status)),
          h("pre", { class: "log" }, rl.data.log))
      : apiError(rl);
  }

  return h("div", {},
    pageHead("CI", { sub: "Builds and security scans of the cell images." }),
    h("div", { class: "segmented", role: "group", "aria-label": "Filter runs" },
      FILTERS.map(([value, label]) => h("a", { href: href({ event: value }), class: value === event ? "seg active" : "seg", "aria-current": value === event ? "true" : null }, label))),
    log,
    table([
      { label: "Workflow", render: (c) => h("a", { href: href({ event, run: c.id }), class: "strong" }, c.workflow) },
      { label: "Trigger", render: (c) => (c.event === "schedule" ? "Schedule" : "Push") },
      { label: "Ref", render: (c) => mono(c.ref) },
      { label: "Status", render: (c) => chip(c.status) },
      { label: "Started", render: (c) => time(c.started_at) },
      { label: "Duration", render: (c) => `${Math.floor(c.duration_s / 60)}m ${c.duration_s % 60}s` },
    ], r.data, "No runs match this filter."));
}
