import { api, errorText } from "./api.js";
import { ROLE_CAPS } from "./caps.js";
import { loginPath, match, navigate, onRender, route } from "./router.js";
import { absTime, confirmAction, h, notice, toast } from "./ui.js";
import { loginPage } from "./pages/login.js";
import { pipelinesPage } from "./pages/pipelines.js";
import { pipelinePage } from "./pages/pipeline.js";
import { connectionsPage } from "./pages/connections.js";
import { canvasPage } from "./pages/canvas.js";
import { computePage } from "./pages/compute.js";
import { webhooksPage } from "./pages/webhooks.js";
import { auditPage } from "./pages/audit.js";
import { keysPage } from "./pages/keys.js";
import { ciPage } from "./pages/ci.js";
import { statusPage } from "./pages/status.js";
import { docsPage } from "./pages/docs.js";
import { filesPage } from "./pages/files.js";

export const state = { me: null, ws: localStorage.getItem("pipelyn.ws") };

export async function loadMe() {
  const r = await api("GET", "/api/v1/me");
  state.me = r.ok ? r.data : null;
  return state.me;
}

export function roleIn(ws) {
  return state.me?.workspaces.find((w) => w.slug === ws)?.role;
}

export function can(ws, cap) {
  const role = roleIn(ws);
  return role ? ROLE_CAPS[role].has(cap) : false;
}

function currentWorkspace(params) {
  const slugs = state.me.workspaces.map((w) => w.slug);
  const ws = params.ws || (slugs.includes(state.ws) ? state.ws : slugs[0]);
  if (ws) {
    state.ws = ws;
    localStorage.setItem("pipelyn.ws", ws);
  }
  return ws;
}

// --- shell -------------------------------------------------------------------

function nav(ws, active) {
  const link = (href, label, key) =>
    h("a", { href, class: active === key ? "nav-link active" : "nav-link", "aria-current": active === key ? "page" : null }, label);
  const role = roleIn(ws);
  const switcher = h("select", {
    class: "ws-switch",
    "aria-label": "Workspace",
    onchange: (e) => navigate(`/w/${e.target.value}/pipelines`),
  },
  role ? null : h("option", { value: ws, selected: true, disabled: true }, ws),
  state.me.workspaces.map((w) => h("option", { value: w.slug, selected: w.slug === ws }, w.name)));
  return h("nav", { class: "sidebar", "aria-label": "Main" },
    h("a", { href: "/", class: "brand" }, h("img", { src: "/img/favicon.svg", alt: "" }), h("span", {}, "Pipelyn")),
    h("div", { class: "tenant" }, state.me.tenant.name),
    ws ? h("div", { class: "ws-block" }, switcher, h("span", { class: "role" }, role ? `You are ${role} here` : "You are not a member here")) : null,
    ws ? h("div", { class: "nav-group" },
      link(`/w/${ws}/pipelines`, "Pipelines", "pipelines"),
      link(`/w/${ws}/connections`, "Connections", "connections"),
      link(`/w/${ws}/canvas`, "Canvas", "canvas"),
      link(`/w/${ws}/compute`, "Compute", "compute"),
      link(`/w/${ws}/webhooks`, "Webhooks", "webhooks"),
      link(`/w/${ws}/audit`, "Audit log", "audit")) : null,
    h("div", { class: "nav-group" },
      link("/keys", "API keys", "keys"),
      link("/ci", "CI", "ci"),
      link("/status", "Status page", "status"),
      link("/docs", "Docs", "docs")));
}

let clockTimer = null;

function labStrip() {
  const clock = h("span", { class: "lab-clock" });
  let offset = 0;
  const tick = () => (clock.textContent = absTime(new Date(Date.now() + offset).toISOString()));
  api("GET", "/api/v1/lab").then((r) => {
    if (r.ok) offset = new Date(r.data.now).getTime() - Date.now();
    tick();
  });
  clearInterval(clockTimer);
  clockTimer = setInterval(tick, 1000);
  tick();

  const reset = async () => {
    const yes = await confirmAction(
      "Reset the lab to its starting state? Everything you created or changed in Pipelyn is undone. Your session stays signed in.",
      "Reset lab");
    if (!yes) return;
    const r = await api("POST", "/api/v1/lab/reset");
    if (!r.ok) return toast(errorText(r), "bad");
    toast("Lab reset to its starting state.");
    navigate("/");
  };
  const signOut = async () => {
    await api("POST", "/api/v1/auth/logout");
    state.me = null;
    navigate("/login");
  };
  // Quick links out of the game: the scoreboard (the class's after `make join`) and the
  // catcher open in a tab of their own. The writeups are left out on purpose: the
  // scoreboard's walkthroughs, made from them, cost the challenge's points and show on it.
  const links = h("nav", { class: "lab-links", "aria-label": "Lab links" });
  fetch("/lab.json", { cache: "no-cache" }).then((r) => r.json()).then((lab) => {
    const out = (href, label) => h("a", { href, target: "_blank", rel: "noopener" }, label);
    links.replaceChildren(
      out(lab.scoreboard, "Scoreboard"),
      out(`http://${lab.host}:${lab.ports.catcher}`, "Request catcher"),
      h("a", { href: "/files" }, "Files"),
      h("a", { href: "/docs/lab" }, "Lab guide"));
  }).catch(() => links.replaceChildren(h("a", { href: "/docs/lab" }, "Lab guide")));
  return h("footer", { class: "lab", "aria-label": "Lab controls" },
    h("span", { class: "lab-tag" }, "Lab"),
    clock,
    h("span", { class: "lab-user" }, `Signed in as ${state.me.user.name} (${state.me.user.email})`),
    h("span", { class: "lab-spacer" }),
    links,
    h("button", { type: "button", class: "btn btn-lab", onclick: reset }, "Reset lab"),
    h("button", { type: "button", class: "btn btn-lab", onclick: signOut }, "Sign out"));
}

// --- routing -----------------------------------------------------------------

route("/", async () => {
  const ws = currentWorkspace({});
  navigate(ws ? `/w/${ws}/pipelines` : "/keys", true);
  return null;
}, { bare: true });
route("/login", loginPage, { title: "Sign in", public: true, bare: true });
route("/status", statusPage, { title: "Status", public: true, bare: true });
route("/w/:ws/pipelines", pipelinesPage, { title: "Pipelines", nav: "pipelines" });
route("/w/:ws/pipelines/:id", pipelinePage, { title: "Pipeline", nav: "pipelines" });
route("/w/:ws/connections", connectionsPage, { title: "Connections", nav: "connections" });
route("/w/:ws/canvas", canvasPage, { title: "Canvas", nav: "canvas" });
route("/w/:ws/compute", computePage, { title: "Compute", nav: "compute" });
route("/w/:ws/webhooks", webhooksPage, { title: "Webhooks", nav: "webhooks" });
route("/w/:ws/audit", auditPage, { title: "Audit log", nav: "audit" });
route("/keys", keysPage, { title: "API keys", nav: "keys" });
route("/ci", ciPage, { title: "CI", nav: "ci" });
route("/docs", docsPage, { nav: "docs", public: true });
route("/docs/:topic", docsPage, { nav: "docs", public: true });
route("/files", filesPage, { nav: "files", public: true });
route("/files/:path+", filesPage, { nav: "files", public: true });

let renderSeq = 0;

async function render() {
  const seq = ++renderSeq;
  const root = document.getElementById("app");
  const found = match(location.pathname);
  document.title = found?.opts.title ? `${found.opts.title} - Pipelyn` : "Pipelyn";
  if (!found) {
    root.replaceChildren(h("main", { class: "bare" }, notice("error", "This page doesn't exist. ", h("a", { href: "/" }, "Go to your pipelines"))));
    return;
  }
  const { handler, params, opts } = found;
  if (!opts.public && !state.me && !(await loadMe())) {
    navigate(loginPath(), true);
    return;
  }
  // Public pages with the app shell (the docs) look signed in when you are.
  if (opts.public && !opts.bare && !state.me) await loadMe();
  if (opts.bare || !state.me) {
    const page = await handler(params);
    if (seq === renderSeq && page) root.replaceChildren(page);
    return;
  }
  const ws = currentWorkspace(params);
  const main = h("main", { class: "main", id: "main" }, h("p", { class: "loading" }, "Loading"));
  root.replaceChildren(h("div", { class: "shell" }, nav(ws, opts.nav), main), labStrip());
  const page = await handler({ ...params, ws: params.ws || ws, query: new URLSearchParams(location.search) });
  if (seq === renderSeq && page) main.replaceChildren(page);
}

onRender(render);
render();
