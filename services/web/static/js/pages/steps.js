import { h } from "../ui.js";

// Editable list of pipeline steps: source and sink use a connection, sql holds a query.
export function stepEditor(connections, initial = [{ type: "source", connection: "", locator: "" }]) {
  const list = h("ol", { class: "step-list" });

  const row = (step) => {
    const type = h("select", { "aria-label": "Step type" }, ["source", "sql", "sink"].map((t) => h("option", { value: t, selected: t === step.type }, t)));
    const connection = h("select", { "aria-label": "Connection" },
      h("option", { value: "" }, "Choose a connection"),
      connections.map((c) => h("option", { value: c.name, selected: c.name === step.connection }, `${c.name} (${c.type})`)));
    const locator = h("input", { "aria-label": "Path or resource", placeholder: "Path or resource", value: step.locator || "" });
    const sql = h("textarea", { "aria-label": "SQL", rows: 2, placeholder: "SELECT * FROM input" }, step.sql || "");
    const body = h("div", { class: "step-body" });
    const sync = () => body.replaceChildren(...(type.value === "sql" ? [sql] : [connection, locator]));
    type.addEventListener("change", sync);
    sync();
    const li = h("li", { class: "step-row" }, type, body,
      h("button", { type: "button", class: "btn btn-quiet btn-small", "aria-label": "Remove step", onclick: () => li.remove() }, "Remove"));
    li.read = () => (type.value === "sql" ? { type: "sql", sql: sql.value } : { type: type.value, connection: connection.value, locator: locator.value });
    return li;
  };

  initial.forEach((s) => list.append(row(s)));
  const el = h("div", {}, list,
    h("button", { type: "button", class: "btn btn-small", onclick: () => list.append(row({ type: "sql" })) }, "Add step"));
  return { el, value: () => [...list.children].map((li) => li.read()) };
}
