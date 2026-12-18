import { api } from "../api.js";
import { can } from "../app.js";
import { navigate } from "../router.js";
import { apiError, chip, field, h, miniPipe, pageHead, table, time, toast } from "../ui.js";
import { stepEditor } from "./steps.js";

export async function pipelinesPage({ ws }) {
  const [r, rc] = await Promise.all([
    api("GET", `/api/v1/workspaces/${ws}/pipelines`),
    api("GET", `/api/v1/workspaces/${ws}/connections`),
  ]);
  if (!r.ok) return apiError(r);
  const connections = rc.ok ? rc.data : [];
  const byName = Object.fromEntries(connections.map((c) => [c.name, c]));

  const formSlot = h("div");
  const newButton = can(ws, "pipelines.write")
    ? h("button", { type: "button", class: "btn btn-primary", onclick: () => formSlot.replaceChildren(newPipelineForm(ws, connections, () => formSlot.replaceChildren())) }, "New pipeline")
    : null;

  const schedule = (p) => {
    if (!p.schedules.length) return h("span", { class: "muted" }, "Not scheduled");
    return p.schedules.map((s) => h("div", { class: "sched" }, h("code", { class: "mono cron" }, s.cron), chip(s.status)));
  };
  const lastRun = (p) => (p.last_run ? h("span", { class: "run-cell" }, chip(p.last_run.status), time(p.last_run.started_at)) : h("span", { class: "muted" }, "No runs yet"));

  return h("div", {},
    pageHead("Pipelines", { sub: "Move data from your sources through SQL steps into a destination.", docs: ["pipelines", "How pipelines, runs and schedules work"], actions: newButton }),
    formSlot,
    table([
      { label: "Pipeline", render: (p) => h("div", {}, h("a", { href: `/w/${ws}/pipelines/${p.id}`, class: "strong" }, p.name), h("div", { class: "muted small" }, p.description)) },
      { label: "Steps", render: (p) => miniPipe(p.steps, byName) },
      { label: "Schedule", render: schedule },
      { label: "Last run", render: lastRun },
    ], r.data, can(ws, "pipelines.write") ? "No pipelines in this workspace yet. Start one with New pipeline." : "No pipelines in this workspace yet."));
}

function newPipelineForm(ws, connections, close) {
  const editor = stepEditor(connections);
  const error = h("div");
  const form = h("form", { class: "panel form-grid" },
    h("h2", {}, "New pipeline"),
    field("Name", h("input", { name: "name", required: true, maxlength: 64, placeholder: "orders-daily" })),
    field("Description", h("input", { name: "description", placeholder: "What this pipeline is for" })),
    h("div", { class: "field" }, h("span", { class: "field-label" }, "Steps"), editor.el),
    error,
    h("div", { class: "row" },
      h("button", { type: "submit", class: "btn btn-primary" }, "Create pipeline"),
      h("button", { type: "button", class: "btn", onclick: close }, "Cancel")));
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const data = new FormData(form);
    const r = await api("POST", `/api/v1/workspaces/${ws}/pipelines`, {
      name: data.get("name"), description: data.get("description"), steps: editor.value(),
    });
    if (!r.ok) return error.replaceChildren(apiError(r));
    toast(`Pipeline ${r.data.name} created.`);
    navigate(`/w/${ws}/pipelines/${r.data.id}`);
  });
  return form;
}
