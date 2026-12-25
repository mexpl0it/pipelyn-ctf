// History-API router: patterns like /w/:ws/pipelines/:id; :path+ takes the rest of the address.
const routes = [];
let renderFn = () => {};

export function route(pattern, handler, opts = {}) {
  const re = new RegExp("^" + pattern.replace(/:(\w+)(\+?)/g, (_, name, rest) => `(?<${name}>${rest ? ".+" : "[^/]+"})`) + "/?$");
  routes.push({ re, handler, opts });
}

export function match(pathname) {
  for (const r of routes) {
    const m = r.re.exec(pathname);
    if (m) return { ...r, params: { ...(m.groups || {}) } };
  }
  return null;
}

export function navigate(path, replace = false) {
  history[replace ? "replaceState" : "pushState"]({}, "", path);
  renderFn();
}

// The sign-in page, which goes back to the page you are on.
export function loginPath() {
  const here = location.pathname + location.search + location.hash;
  return here === "/" ? "/login" : `/login?next=${encodeURIComponent(here)}`;
}

export function onRender(fn) {
  renderFn = fn;
}

export function rerender() {
  renderFn();
}

document.addEventListener("click", (e) => {
  const a = e.target.closest("a[href]");
  if (!a || a.target || a.hasAttribute("download") || e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return;
  if (a.origin !== location.origin) return;
  if (a.hash && a.pathname === location.pathname && a.search === location.search) return; // same-page anchor
  e.preventDefault();
  navigate(a.pathname + a.search + a.hash);
});
window.addEventListener("popstate", () => renderFn());
