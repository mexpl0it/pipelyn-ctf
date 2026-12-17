import { api } from "../api.js";
import { state } from "../app.js";
import { apiError, chip, h, idCell, table, time } from "../ui.js";

export async function statusPage() {
  const r = await api("GET", "/api/v1/status");
  const body = !r.ok
    ? apiError(r)
    : h("div", {},
        h("header", { class: "status-head" },
          h("h1", {}, `${r.data.tenant} on Pipelyn`),
          h("p", { class: "sub" }, r.data.components.every((c) => c.status === "operational") ? "All systems operational." : "Some systems have problems.")),
        h("ul", { class: "components" }, r.data.components.map((c) => h("li", {}, h("span", {}, c.name), chip(c.status)))),
        h("h2", {}, "Scheduled pipelines"),
        table([
          { label: "Pipeline", render: (s) => h("strong", {}, s.pipeline) },
          { label: "Workspace", render: (s) => s.workspace },
          { label: "Schedule ID", render: (s) => idCell(s.id) },
          { label: "Cron", render: (s) => h("code", { class: "mono" }, s.cron) },
          { label: "Status", render: (s) => chip(s.status) },
          { label: "Last run", render: (s) => time(s.last_run) },
        ], r.data.schedules));
  return h("main", { class: "status-page" },
    h("a", { href: state.me ? "/" : "/login", class: "brand brand-dark" }, h("img", { src: "/img/favicon.svg", alt: "" }), h("span", {}, "Pipelyn status")),
    body);
}
