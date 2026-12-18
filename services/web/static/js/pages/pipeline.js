import { api, errorText } from "../api.js";
import { can } from "../app.js";
import { navigate, rerender } from "../router.js";
import { apiError, bandFor, chip, confirmAction, field, h, idCell, mono, notice, pageHead, section, table, time, toast } from "../ui.js";

const STEP_LABEL = { source: "Source", sql: "SQL", sink: "Destination" };

export async function pipelinePage({ ws, id }) {
  const base = `/api/v1/workspaces/${ws}/pipelines/${id}`;
  const [rp, rs, rr, rc] = await Promise.all([
    api("GET", base), api("GET", `${base}/schedules`), api("GET", `${base}/runs`), api("GET", `/api/v1/workspaces/${ws}/connections`),
  ]);
  if (!rp.ok) return notice("error", errorText(rp), " ", h("a", { href: `/w/${ws}/pipelines` }, "Back to pipelines"));
  const pipeline = rp.data;
  const byName = Object.fromEntries((rc.ok ? rc.data : []).map((c) => [c.name, c]));

  const remove = async () => {
    if (!(await confirmAction(`Delete pipeline ${pipeline.name}? Its schedules and run history are deleted too.`, "Delete pipeline"))) return;
    const r = await api("DELETE", base);
    if (!r.ok) return toast(errorText(r), "bad");
    toast(`Pipeline ${pipeline.name} deleted.`);
    navigate(`/w/${ws}/pipelines`);
  };

  return h("div", {},
    h("a", { href: `/w/${ws}/pipelines`, class: "back" }, "All pipelines"),
    pageHead(pipeline.name, {
      sub: pipeline.description || "No description.",
      docs: ["pipelines", "How pipelines, runs and schedules work"],
      actions: can(ws, "pipelines.write") ? h("button", { type: "button", class: "btn btn-danger-quiet", onclick: remove }, "Delete pipeline") : null,
    }),
    h("dl", { class: "facts" },
      h("dt", {}, "Pipeline ID"), h("dd", {}, idCell(pipeline.id)),
      h("dt", {}, "Created by"), h("dd", {}, pipeline.created_by),
      h("dt", {}, "Created"), h("dd", {}, time(pipeline.created_at))),
    pipe(pipeline.steps, byName),
    schedulesSection(ws, base, rs.ok ? rs.data : []),
    runsSection(rr.ok ? rr.data : []));
}

// The pipeline drawn as pipework: each step a pipe segment with the band of its
// connection type, joined by flanges.
function pipe(steps, byName) {
  if (!steps.length) return notice("info", "This pipeline has no steps yet.");
  const parts = [];
  steps.forEach((step, i) => {
    if (i) parts.push(h("span", { class: "flange", "aria-hidden": "true" }));
    const conn = byName[step.connection];
    parts.push(h("li", { class: `segment band-${bandFor(step, byName)}` },
      h("span", { class: "segment-pipe", "aria-hidden": "true" }),
      h("span", { class: "segment-kind" }, `${i + 1}. ${STEP_LABEL[step.type] || step.type}`),
      step.type === "sql"
        ? h("code", { class: "mono segment-sql" }, step.sql)
        : [h("span", { class: "segment-conn" }, step.connection || "No connection", conn ? h("span", { class: "muted" }, ` ${conn.type}`) : null),
           step.locator ? mono(step.locator, "segment-loc") : null]));
  });
  return h("ol", { class: "pipe", "aria-label": "Pipeline steps" }, parts);
}

function schedulesSection(ws, base, schedules) {
  const writable = can(ws, "schedules.write");
  const act = (s, verb, label, done) => h("button", {
    type: "button", class: "btn btn-small",
    onclick: async () => {
      if (verb === "delete" && !(await confirmAction("Delete this schedule? The pipeline stops running on it.", "Delete schedule"))) return;
      const r = await api(verb === "delete" ? "DELETE" : "POST", `${base}/schedules/${s.id}${verb === "delete" ? "" : `/${verb}`}`);
      if (!r.ok) return toast(errorText(r), "bad");
      toast(done);
      rerender();
    },
  }, label);
  const actions = (s) => h("div", { class: "row" },
    writable ? (s.status === "active" ? act(s, "pause", "Pause", "Schedule paused.") : act(s, "resume", "Resume", "Schedule resumed.")) : null,
    can(ws, "runs.write") ? act(s, "run", "Run now", "Run started.") : null,
    writable ? act(s, "delete", "Delete", "Schedule deleted.") : null);

  const form = writable ? scheduleForm(base) : null;
  return section("Schedules", null,
    table([
      { label: "Schedule ID", render: (s) => idCell(s.id) },
      { label: "Cron", render: (s) => mono(s.cron) },
      { label: "Status", render: (s) => chip(s.status) },
      { label: "Last run", render: (s) => time(s.last_run_at) },
      { label: "Notes", render: (s) => s.notes || h("span", { class: "muted" }, "None"), class: "wrap" },
      { label: "", render: actions, class: "right" },
    ], schedules, "Not scheduled. Add a schedule to run this pipeline automatically."),
    form);
}

function scheduleForm(base) {
  const error = h("div");
  const form = h("form", { class: "inline-form" },
    field("Cron", h("input", { name: "cron", required: true, placeholder: "0 6 * * 1", class: "mono" }),
      ["Minute, hour, day of month, month, day of week, in UTC. ", h("a", { href: "/docs/pipelines#schedules" }, "Cron syntax")]),
    field("Notes", h("input", { name: "notes", placeholder: "Optional" })),
    h("button", { type: "submit", class: "btn" }, "Add schedule"),
    error);
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const data = Object.fromEntries(new FormData(form).entries());
    const r = await api("POST", `${base}/schedules`, data);
    if (!r.ok) return error.replaceChildren(apiError(r));
    toast("Schedule added.");
    rerender();
  });
  return form;
}

function runsSection(runs) {
  return section("Runs", null,
    table([
      { label: "Run", render: (r) => mono(r.id) },
      { label: "Trigger", render: (r) => r.trigger },
      { label: "Status", render: (r) => chip(r.status) },
      { label: "Started", render: (r) => time(r.started_at) },
      { label: "Result", render: (r) => h("details", { class: "result" }, h("summary", {}, `${r.result.rows ?? "?"} rows`), h("pre", { class: "json" }, JSON.stringify(r.result, null, 2))) },
    ], runs, "This pipeline hasn't run yet."));
}
