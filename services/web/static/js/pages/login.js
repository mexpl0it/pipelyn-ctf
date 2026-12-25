import { api, errorText } from "../api.js";
import { loadMe } from "../app.js";
import { navigate } from "../router.js";
import { field, formData, h, notice } from "../ui.js";

export async function loginPage() {
  // Back to the page that asked for it: a page of this app, never another site.
  const next = new URLSearchParams(location.search).get("next") || "/";
  const after = /^\/(?![/\\])/.test(next) ? next : "/";
  const error = h("div", { class: "form-error" });
  const submit = h("button", { type: "submit", class: "btn btn-primary btn-wide" }, "Sign in");
  const form = h("form", { class: "login-form", novalidate: true },
    h("h1", {}, "Sign in to Pipelyn"),
    field("Email", h("input", { name: "email", type: "email", autocomplete: "username", required: true, autofocus: true })),
    field("Password", h("input", { name: "password", type: "password", autocomplete: "current-password", required: true })),
    error,
    submit);
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    submit.disabled = true;
    const r = await api("POST", "/api/v1/auth/login", formData(form));
    submit.disabled = false;
    if (!r.ok) {
      const msg = r.status === 401 ? "That email and password don't match an account." : errorText(r);
      error.replaceChildren(notice("error", msg));
      return;
    }
    await loadMe();
    navigate(after);
  });
  const asPlayer = h("button", { type: "button", class: "btn btn-wide" }, "Sign in as Mila");
  asPlayer.addEventListener("click", async () => {
    asPlayer.disabled = true;
    const r = await api("POST", "/api/v1/lab/player-session");
    asPlayer.disabled = false;
    if (!r.ok) return error.replaceChildren(notice("error", errorText(r)));
    await loadMe();
    navigate(after);
  });
  const shortcut = h("div", { class: "login-shortcut" },
    h("p", {}, "In this lab you work from the account of Mila de Vries, a Builder in Marketing."), asPlayer);
  return h("main", { class: "login" },
    h("div", { class: "login-art", "aria-hidden": "true" }, pipeArt()),
    h("div", { class: "login-panel" },
      h("a", { href: "/", class: "brand brand-dark" }, h("img", { src: "/img/favicon.svg", alt: "" }), h("span", {}, "Pipelyn")),
      form,
      shortcut,
      h("p", { class: "login-foot" }, h("a", { href: "/docs" }, "Pipelyn docs"), " and ", h("a", { href: "/status" }, "service status"))));
}

function pipeArt() {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", "0 0 400 600");
  svg.setAttribute("preserveAspectRatio", "xMidYMid slice");
  const runs = [
    ["M-20 120 H180 a40 40 0 0 1 40 40 V640", "rest"],
    ["M-20 300 H90 a30 30 0 0 0 30 -30 V-20", "sftp"],
    ["M420 430 H260 a40 40 0 0 0 -40 40 V640", "delta"],
    ["M420 220 H220", "sql"],
  ];
  for (const [d, band] of runs) {
    const path = document.createElementNS(ns, "path");
    path.setAttribute("d", d);
    path.setAttribute("class", `art-pipe art-${band}`);
    svg.append(path);
  }
  return svg;
}
