import { api, errorText } from "../api.js";
import { ROLE_CAPS } from "../caps.js";
import { state } from "../app.js";
import { rerender } from "../router.js";
import { apiError, chip, confirmAction, copyButton, field, h, mono, notice, pageHead, table, time, toast } from "../ui.js";

// The new key survives one re-render so it can be shown above the refreshed list.
let justCreated = null;

export async function keysPage() {
  const r = await api("GET", "/api/v1/keys");
  if (!r.ok) return apiError(r);
  const created = justCreated;
  justCreated = null;
  const reveal = created
    ? notice("ok", h("p", {}, `Key ${created.name} created. Copy it now: you won't see it again.`),
        h("div", { class: "row" }, mono(created.key, "key-reveal"), copyButton(created.key)))
    : null;
  const revoke = (k) => async () => {
    if (!(await confirmAction(`Revoke key ${k.name}? Anything using it stops working immediately.`, "Revoke key"))) return;
    const res = await api("DELETE", `/api/v1/keys/${k.id}`);
    if (!res.ok) return toast(errorText(res), "bad");
    toast(`Key ${k.name} revoked.`);
    rerender();
  };
  return h("div", {},
    pageHead("API keys", { sub: "Keys let scripts call the Pipelyn API as you, limited to the workspace and permissions you pick.", docs: ["api", "Using keys with the public API"] }),
    reveal,
    table([
      { label: "Name", render: (k) => h("strong", {}, k.name) },
      { label: "Key", render: (k) => mono(`${k.prefix}_…`) },
      { label: "Scope", render: (k) => k.grants.map((g) => h("div", {}, h("span", { class: "strong" }, g.workspace), ": ", g.caps.join(", "))), class: "wrap" },
      { label: "Created", render: (k) => time(k.created_at) },
      { label: "Last used", render: (k) => time(k.last_used_at) },
      { label: "Status", render: (k) => chip(k.revoked ? "revoked" : "active") },
      { label: "", class: "right", render: (k) => (k.revoked ? null : h("button", { type: "button", class: "btn btn-small", onclick: revoke(k) }, "Revoke")) },
    ], r.data, "You have no API keys."),
    keyForm(),
    usage());
}

// How scripts use a key: the public API takes it as a bearer token.
function usage() {
  return h("section", { class: "panel" },
    h("h2", {}, "Use a key"),
    h("p", {}, "Send the key as a bearer token. The public API is read-only and accepts keys only:"),
    h("pre", { class: "json usage" },
      `curl -H "Authorization: Bearer pk_…" ${location.origin}/public/v1/pipelines\n` +
      `curl -H "Authorization: Bearer pk_…" "${location.origin}/public/v1/runs?workspace=marketing&limit=20"`));
}

function keyForm() {
  const workspaces = state.me.workspaces;
  if (!workspaces.length) return null;
  const ws = h("select", { name: "workspace" }, workspaces.map((w) => h("option", { value: w.slug }, `${w.name} (${w.role})`)));
  const caps = h("fieldset", { class: "checks" });
  const syncCaps = () => {
    const role = workspaces.find((w) => w.slug === ws.value).role;
    caps.replaceChildren(h("legend", {}, "Permissions"),
      ...[...ROLE_CAPS[role]].sort().map((c) => h("label", {}, h("input", { type: "checkbox", name: "caps", value: c, checked: c.endsWith(".read") }), c)));
  };
  ws.addEventListener("change", syncCaps);
  syncCaps();
  const error = h("div");
  const form = h("form", { class: "panel form-grid" },
    h("h2", {}, "Create a key"),
    field("Name", h("input", { name: "name", required: true, maxlength: 64, placeholder: "reporting-script" })),
    field("Workspace", ws),
    caps,
    error,
    h("div", { class: "row" }, h("button", { type: "submit", class: "btn btn-primary" }, "Create key")));
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const data = new FormData(form);
    const r = await api("POST", "/api/v1/keys", { name: data.get("name"), workspace: data.get("workspace"), caps: data.getAll("caps") });
    if (!r.ok) return error.replaceChildren(apiError(r));
    justCreated = r.data;
    rerender();
  });
  return form;
}
