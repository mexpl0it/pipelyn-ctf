import { api, errorText } from "../api.js";
import { can } from "../app.js";
import { rerender } from "../router.js";
import { apiError, confirmAction, field, h, mono, pageHead, table, time, toast } from "../ui.js";

const EVENTS = ["run.finished", "run.failed", "schedule.paused"];

export async function webhooksPage({ ws }) {
  const r = await api("GET", `/api/v1/workspaces/${ws}/webhooks`);
  if (!r.ok) return apiError(r);
  const writable = can(ws, "webhooks.write");
  const remove = (w) => async () => {
    if (!(await confirmAction(`Delete webhook ${w.name}?`, "Delete webhook"))) return;
    const res = await api("DELETE", `/api/v1/workspaces/${ws}/webhooks/${w.id}`);
    if (!res.ok) return toast(errorText(res), "bad");
    toast(`Webhook ${w.name} deleted.`);
    rerender();
  };
  const result = h("div", { "aria-live": "polite" });
  const sendTest = (w) => async (e) => {
    const button = e.currentTarget;
    button.disabled = true;
    const res = await api("POST", `/api/v1/workspaces/${ws}/webhooks/${w.id}/test`);
    button.disabled = false;
    const head = h("h2", {}, `Test of ${w.name}`);
    if (!res.ok) return result.replaceChildren(h("section", { class: "panel test-result" }, head, apiError(res)));
    result.replaceChildren(h("section", { class: "panel test-result" }, head,
      h("p", {}, mono(w.url), ` answered HTTP ${res.data.status} in ${res.data.elapsed_ms} ms.`),
      h("p", { class: "muted small" }, "First 64 bytes of the answer:"),
      h("pre", { class: "json usage" }, res.data.body || "(empty)")));
  };
  return h("div", {},
    pageHead("Webhooks", { sub: "Pipelyn calls these URLs when something happens in this workspace. Event deliveries are off in this lab: send a test event to check that a URL answers.", docs: ["webhooks", "Payloads and outbound rules"] }),
    table([
      { label: "Name", render: (w) => h("strong", {}, w.name) },
      { label: "URL", render: (w) => mono(w.url) },
      { label: "Events", render: (w) => (w.events.length ? w.events.join(", ") : h("span", { class: "muted" }, "None")) },
      { label: "Created", render: (w) => h("span", {}, time(w.created_at), h("div", { class: "muted small" }, w.created_by)) },
      { label: "", class: "right", render: (w) => (writable ? h("div", { class: "actions" },
        h("button", { type: "button", class: "btn btn-small", onclick: sendTest(w) }, "Send test"),
        h("button", { type: "button", class: "btn btn-small", onclick: remove(w) }, "Delete")) : null) },
    ], r.data, writable ? "No webhooks yet. Add one below; a test event to http://catcher:9000 shows up in the request catcher." : "No webhooks yet."),
    result,
    writable ? webhookForm(ws) : null);
}

function webhookForm(ws) {
  const error = h("div");
  const form = h("form", { class: "panel form-grid" },
    h("h2", {}, "Add a webhook"),
    field("Name", h("input", { name: "name", required: true, maxlength: 64 })),
    field("URL", h("input", { name: "url", required: true, type: "url", placeholder: "https://hooks.example/pipelyn", class: "mono" })),
    h("fieldset", { class: "checks" }, h("legend", {}, "Events"), EVENTS.map((ev) => h("label", {}, h("input", { type: "checkbox", name: "events", value: ev }), ev))),
    error,
    h("div", { class: "row" }, h("button", { type: "submit", class: "btn btn-primary" }, "Add webhook")));
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const data = new FormData(form);
    const r = await api("POST", `/api/v1/workspaces/${ws}/webhooks`, { name: data.get("name"), url: data.get("url"), events: data.getAll("events") });
    if (!r.ok) return error.replaceChildren(apiError(r));
    toast(`Webhook ${r.data.name} added.`);
    rerender();
  });
  return form;
}
