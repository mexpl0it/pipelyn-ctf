import { api, errorText } from "../api.js";
import { can, state } from "../app.js";
import { rerender } from "../router.js";
import { apiError, confirmAction, field, h, mono, pageHead, table, toast } from "../ui.js";

const CONFIG_FIELDS = {
  sftp: [["host", "Host"], ["port", "Port"], ["username", "Username"], ["basePath", "Base path"]],
  rest: [["baseUrl", "Base URL"], ["auth", "Authentication (header or bearer)"], ["headerName", "Header name"]],
  delta: [["root", "Table root"]],
};

const TYPE_LABEL = { sftp: "SFTP", rest: "REST API", delta: "Delta table" };

export async function connectionsPage({ ws }) {
  const r = await api("GET", `/api/v1/workspaces/${ws}/connections`);
  if (!r.ok) return apiError(r);
  const writable = can(ws, "connections.write");
  const formSlot = h("div");
  const add = writable
    ? h("button", { type: "button", class: "btn btn-primary", onclick: () => formSlot.replaceChildren(connectionForm(ws, () => formSlot.replaceChildren())) }, "New connection")
    : null;

  const config = (c) => h("dl", { class: "kv" }, Object.entries(c.config).flatMap(([k, v]) => [h("dt", {}, k), h("dd", {}, mono(String(v)))]));
  const secret = (c) => (c.has_secret ? h("span", { class: "secret", title: "A secret is stored. It can be replaced but never read back." }, "Set, write-only") : h("span", { class: "muted" }, "None"));
  const owner = (c) => (c.workspace === ws ? "This workspace" : h("span", {}, `Shared by ${c.workspace}`));
  const remove = (c) => async () => {
    if (!(await confirmAction(`Delete connection ${c.name}? Pipelines that use it will fail.`, "Delete connection"))) return;
    const res = await api("DELETE", `/api/v1/workspaces/${ws}/connections/${c.id}`);
    if (!res.ok) return toast(errorText(res), "bad");
    toast(`Connection ${c.name} deleted.`);
    rerender();
  };

  return h("div", {},
    pageHead("Connections", { sub: "Credentials for the systems your pipelines read from and write to. Secrets can be set but never read back.", docs: ["connections", "How connections work"], actions: add }),
    formSlot,
    table([
      { label: "Connection", render: (c) => h("span", { class: "conn-name" }, h("span", { class: `band-dot band-${c.type}`, "aria-hidden": "true" }), h("strong", {}, c.name)) },
      { label: "Type", render: (c) => TYPE_LABEL[c.type] || c.type },
      { label: "Owner", render: owner },
      { label: "Settings", render: config },
      { label: "Secret", render: secret },
      { label: "", class: "right", render: (c) => (writable && c.workspace === ws ? h("button", { type: "button", class: "btn btn-small", onclick: remove(c) }, "Delete") : null) },
    ], r.data, "No connections yet. Admins add them here; connections that other workspaces share with this one show up here too."));
}

function connectionForm(ws, close) {
  const fields = h("div", { class: "form-grid" });
  const type = h("select", { name: "type" }, Object.keys(CONFIG_FIELDS).map((t) => h("option", { value: t }, t)));
  const syncFields = () => fields.replaceChildren(...CONFIG_FIELDS[type.value].map(([k, label]) => field(label, h("input", { name: `config.${k}` }))));
  type.addEventListener("change", syncFields);
  syncFields();
  const others = state.me.workspaces.filter((w) => w.slug !== ws);
  const error = h("div");
  const form = h("form", { class: "panel form-grid" },
    h("h2", {}, "New connection"),
    field("Name", h("input", { name: "name", required: true, maxlength: 64 })),
    field("Type", type),
    fields,
    field("Secret", h("input", { name: "secret", type: "password", autocomplete: "new-password" }), "Password, API key or token. You won't be able to see it again."),
    others.length ? h("fieldset", { class: "checks" }, h("legend", {}, "Share with"),
      others.map((w) => h("label", {}, h("input", { type: "checkbox", name: "share", value: w.slug }), w.name))) : null,
    error,
    h("div", { class: "row" }, h("button", { type: "submit", class: "btn btn-primary" }, "Create connection"), h("button", { type: "button", class: "btn", onclick: close }, "Cancel")));
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const data = new FormData(form);
    const config = {};
    for (const [k, v] of data.entries()) if (k.startsWith("config.") && v) config[k.slice(7)] = k === "config.port" ? Number(v) : v;
    const r = await api("POST", `/api/v1/workspaces/${ws}/connections`, {
      name: data.get("name"), type: data.get("type"), config, secret: data.get("secret") || null, shared_with: data.getAll("share"),
    });
    if (!r.ok) return error.replaceChildren(apiError(r));
    toast(`Connection ${r.data.name} created.`);
    rerender();
  });
  return form;
}
