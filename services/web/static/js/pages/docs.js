import { state } from "../app.js";
import { loginPath } from "../router.js";
import { h, notice } from "../ui.js";

// Pipelyn's product docs: HTML fragments in /docs-content, listed in topics.json.
// {{host}}, {{web}}, {{catcher}}, {{ports}} and {{port.<name>}} are filled in from
// /lab.json, so examples show the addresses of this lab.

let cache = null;

async function fetchOk(url, kind) {
  const r = await fetch(url, { cache: "no-cache" });
  if (!r.ok) throw new Error(`${url}: HTTP ${r.status}`);
  return kind === "json" ? r.json() : r.text();
}

async function basics() {
  if (!cache) cache = Promise.all([fetchOk("/docs-content/topics.json", "json"), fetchOk("/lab.json", "json")]);
  return cache;
}

function fill(html, lab) {
  const at = (port) => `http://${lab.host}:${port}`;
  const vars = {
    host: lab.host,
    web: at(lab.ports.web),
    catcher: at(lab.ports.catcher),
    scoreboard: lab.scoreboard || at(lab.ports.ctfd),
    ports: ["web", "relay", "registry", "sftp", "catcher"].map((k) => lab.ports[k]).join(","),
  };
  for (const [name, port] of Object.entries(lab.ports)) vars[`port.${name}`] = port;
  return html.replace(/\{\{([a-z.]+)\}\}/g, (m, key) => (key in vars ? String(vars[key]) : m));
}

function toc(topics, current) {
  const link = (href, label, active) =>
    h("a", { href, class: active ? "active" : null, "aria-current": active ? "page" : null }, label);
  return h("nav", { class: "docs-toc", "aria-label": "Docs topics" },
    link("/docs", "All topics", !current),
    topics.map((t) => link(`/docs/${t.slug}`, t.title, t === current)));
}

function index(topics) {
  return h("article", { class: "docs-article" },
    h("h1", {}, "Pipelyn docs"),
    h("p", { class: "lead" }, "How Pipelyn works, what each part of it does, and how to call it from your own tools."),
    h("dl", { class: "docs-index" }, topics.map((t) => [
      h("dt", {}, h("a", { href: `/docs/${t.slug}` }, t.title)),
      h("dd", {}, t.summary),
    ])));
}

export async function docsPage({ topic }) {
  let topics, lab;
  try {
    [topics, lab] = await basics();
  } catch (err) {
    cache = null;
    return wrap(notice("error", `The docs could not be loaded (${err.message}).`));
  }
  const current = topic ? topics.find((t) => t.slug === topic) : null;
  let body;
  if (topic && !current) {
    body = h("article", { class: "docs-article" },
      notice("error", `There is no docs page called ${topic}. `, h("a", { href: "/docs" }, "See all topics")));
  } else if (current) {
    body = h("article", { class: "docs-article" });
    body.innerHTML = fill(await fetchOk(`/docs-content/${current.slug}.html`, "text"), lab);
    document.title = `${current.title} - Pipelyn docs`;
  } else {
    body = index(topics);
    document.title = "Pipelyn docs";
  }
  if (location.hash) setTimeout(() => document.getElementById(location.hash.slice(1))?.scrollIntoView(), 0);
  return wrap(h("div", { class: "docs" }, toc(topics, current), body));
}

// Signed out, the docs (and the Files page) get a bare page with their own header.
export function wrap(content, title = "Pipelyn docs", home = "/docs") {
  if (state.me) return content;
  return h("div", { class: "docs-bare" },
    h("header", { class: "docs-bar" },
      h("a", { href: home, class: "brand" }, h("img", { src: "/img/favicon.svg", alt: "" }), h("span", {}, title)),
      h("span", { class: "docs-open" }, "You can read this without signing in."),
      h("a", { href: loginPath(), class: "btn btn-small" }, "Go to Pipelyn")),
    h("main", { class: "docs-main", id: "main" }, content));
}
