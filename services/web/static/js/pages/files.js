import { copyButton, h, notice } from "../ui.js";
import { wrap as bare } from "./docs.js";

// The Files page: Mila's start kit, the README and the source a player gets. The server renders
// every file when its image is built (build_files.py), so a page here is a list and that HTML.
// #L14 or #L14-L28 marks lines of a source file; hints and walkthroughs link that way.

const wrap = (content) => bare(content, "Pipelyn files", "/files");
let cache = null;

async function fetchOk(url, kind) {
  const r = await fetch(url, { cache: "no-cache" });
  if (!r.ok) throw new Error(`${url}: HTTP ${r.status}`);
  return kind === "json" ? r.json() : r.text();
}

// A file's name in its group: the start kit by title, the source without the group's own folders.
function groups(files) {
  const out = [];
  for (const f of files) {
    if (out.at(-1)?.name !== f.group) out.push({ name: f.group, about: f.about, files: [] });
    out.at(-1).files.push(f);
  }
  for (const g of out) {
    const dirs = g.files.map((f) => f.path.split("/").slice(0, -1));
    let shared = 0;
    while (dirs[0].length > shared && dirs.every((d) => d[shared] === dirs[0][shared])) shared++;
    for (const f of g.files) f.label = f.title || f.path.split("/").slice(shared).join("/");
  }
  return out;
}

function tree(all, current) {
  return h("nav", { class: "docs-toc files-toc", "aria-label": "Files" },
    h("a", { href: "/files" }, "All files"),
    all.map((g) => h("details", { open: g.files.includes(current) || g.name === "Start kit" },
      h("summary", {}, g.name),
      g.files.map((f) => h("a", {
        href: `/files/${f.path}`, class: f === current ? "active" : null, "aria-current": f === current ? "page" : null,
      }, f.label)))));
}

function index(all) {
  return h("article", { class: "docs-article files-all" },
    h("h1", {}, "Files"),
    h("p", { class: "lead" }, "Everything you get to play with: Mila's notes and the rest of her start kit, and the source of the parts you may read. Reading it is part of the game."),
    all.map((g) => [
      h("h2", {}, g.name),
      h("p", {}, g.about),
      h("ul", { class: "files-index" }, g.files.map((f) => h("li", {},
        h("a", { href: `/files/${f.path}` }, f.label),
        h("span", { class: "muted" }, ` ${f.lines} lines`)))),
    ]));
}

function markLines(body, scroll) {
  body.querySelectorAll(".ln.marked").forEach((l) => l.classList.remove("marked"));
  const [, first, last] = /^#L(\d+)(?:-L(\d+))?$/.exec(location.hash) || [];
  if (!first) {
    if (scroll && location.hash) body.querySelector(`[id="${CSS.escape(location.hash.slice(1))}"]`)?.scrollIntoView();
    return;
  }
  for (let n = Number(first); n <= Number(last || first); n++) body.querySelector(`#L${n}`)?.classList.add("marked");
  if (scroll) body.querySelector(`#L${first}`)?.scrollIntoView({ block: "center" });
}

async function file(f) {
  const [html, raw] = await Promise.all([fetchOk(`/files-content/${f.path}`, "text"), fetchOk(`/files-raw/${f.path}`, "text")]);
  const isPage = f.path.endsWith(".md");
  const body = h("div", { class: isPage ? "docs-article file-page" : "file-source" });
  body.innerHTML = html;
  document.title = `${f.path.split("/").at(-1)} - Pipelyn files`;
  const onHash = () => (body.isConnected ? markLines(body, false) : window.removeEventListener("hashchange", onHash));
  setTimeout(() => {
    markLines(body, true);
    window.addEventListener("hashchange", onHash);
  }, 0);
  return h("article", { class: "file" },
    h("header", { class: "file-head" },
      h("code", { class: "mono" }, f.path),
      h("span", { class: "file-actions" },
        copyButton(raw, isPage ? "Copy the text" : "Copy the code"),
        h("a", { class: "btn btn-quiet btn-small", href: `/files-raw/${f.path}`, target: "_blank", rel: "noopener" }, "Plain text"))),
    body);
}

export async function filesPage({ path }) {
  let all;
  try {
    if (!cache) cache = fetchOk("/files.json", "json").then(groups);
    all = await cache;
  } catch (err) {
    cache = null;
    return wrap(notice("error", `The files could not be loaded (${err.message}).`));
  }
  const current = path ? all.flatMap((g) => g.files).find((f) => f.path === decodeURIComponent(path)) : null;
  let body;
  if (path && !current) {
    body = h("article", { class: "docs-article" },
      notice("error", `There is no file ${decodeURIComponent(path)} here. `, h("a", { href: "/files" }, "See all files")));
  } else if (current) {
    body = await file(current);
  } else {
    document.title = "Pipelyn files";
    return wrap(index(all));
  }
  return wrap(h("div", { class: "docs files" }, tree(all, current), body));
}
