"""Customer CRM: the REST API behind the crm-prod and crm-sandbox connections.

Production answers on /, the sandbox on /sandbox, each with its own auth:
production wants the account's API key in X-Api-Key, the sandbox a bearer
token. All data is made up and the same on every start.
"""
import hmac
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit

ORIGIN = "http://crm:8080"
PAGE_SIZE = 10

FIRST = ["Anouk", "Bram", "Carla", "Daan", "Eva", "Floor", "Gijs", "Hanna", "Ivo", "Jet", "Koen", "Lotte",
         "Milan", "Nina", "Olaf", "Puck", "Quinten", "Roos", "Sem", "Tess"]
LAST = ["de Wit", "Bakker", "Visser", "Smit", "Meijer", "Bos", "Mulder", "de Groot", "Kok", "Peters", "Hendriks",
        "van Dam", "Brouwer", "Dekker", "Willems"]
CITIES = ["Zwolle", "Deventer", "Kampen", "Apeldoorn", "Enschede", "Hengelo", "Almelo", "Meppel"]


def _customers(prefix: str, count: int, start: int) -> list[dict]:
    rows = []
    for i in range(count):
        segment = "newsletter" if i % 2 == 0 else ("b2b" if i % 4 == 1 else "retail")
        first, last = FIRST[(i * 3 + i // 2) % len(FIRST)], LAST[(i * 4) % len(LAST)]
        name = f"Test customer {i + 1:02d}" if prefix else f"{first} {last}"
        handle = f"test{i + 1:02d}" if prefix else f"{first}.{last}".lower().replace(" ", "")
        rows.append({
            "id": f"C-{start + i}",
            "name": name,
            "email": f"{handle}@mail.example",
            "city": CITIES[(i * 3) % len(CITIES)],
            "segment": segment,
            "opted_in": segment == "newsletter" and i % 10 != 4,
            "since": f"20{18 + i % 8}-{1 + i % 12:02d}-{1 + (i * 11) % 28:02d}",
        })
    return rows


def _invoices(customers: list[dict]) -> list[dict]:
    b2b = [c for c in customers if c["segment"] == "b2b"]
    return [{
        "invoice": f"INV-2026-{1040 + n}",
        "customer": c["id"],
        "amount": f"{180 + (n * 137) % 2400}.{(n * 29) % 100:02d}",
        "currency": "EUR",
        "status": "open" if n % 5 == 0 else "paid",
        "issued": f"2026-{1 + n % 11:02d}-{3 + (n * 7) % 25:02d}",
    } for n, c in enumerate(b2b)]


def _endpoints(prefix: str) -> list[dict]:
    return [
        {"method": "GET", "path": f"{prefix}/customers?segment=&page=",
         "description": f"Customers, {PAGE_SIZE} per page; a Link header points to the next page"},
        {"method": "GET", "path": f"{prefix}/customers/{{id}}", "description": "One customer"},
        {"method": "GET", "path": f"{prefix}/invoices", "description": "Invoices of B2B customers this year"},
        {"method": "GET", "path": f"{prefix}/export?to=downloads/customers.json",
         "description": "Starts a customer export and redirects to the file"},
        {"method": "GET", "path": f"{prefix}/downloads/customers.json", "description": "The latest customer export"},
    ]


class Tenant:
    def __init__(self, prefix: str, customers: list[dict], check):
        self.prefix, self.customers, self.check = prefix, customers, check
        self.invoices = _invoices(customers)


def _header_key(expected: str):
    return lambda h: bool(expected) and hmac.compare_digest(h.get("X-Api-Key", ""), expected)


def _bearer(expected: str):
    def check(h) -> bool:
        auth = h.get("Authorization", "")
        return bool(expected) and auth.startswith("Bearer ") and hmac.compare_digest(auth[7:], expected)
    return check


PROD = Tenant("", _customers("", 64, 1001), _header_key(os.environ.get("CRM_PROD_KEY", "")))
SANDBOX = Tenant("/sandbox", _customers("/sandbox", 12, 9001), _bearer(os.environ.get("CRM_SANDBOX_TOKEN", "")))


class Handler(BaseHTTPRequestHandler):
    server_version = "crm/2.3.1"
    sys_version = ""

    def log_message(self, fmt, *args):
        pass

    def _json(self, status: int, payload, headers: dict | None = None) -> None:
        data = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        parts = urlsplit(self.path)
        path, query = parts.path, parse_qs(parts.query)
        tenant = SANDBOX if path == "/sandbox" or path.startswith("/sandbox/") else PROD
        if not tenant.check(self.headers):
            kind = "bearer token" if tenant is SANDBOX else "API key"
            return self._json(401, {"error": f"missing or invalid {kind}"})
        route = path[len(tenant.prefix):].rstrip("/") or "/"
        arg = lambda name, default="": query.get(name, [default])[0]  # noqa: E731

        if route == "/":
            return self._json(200, _endpoints(tenant.prefix))
        if route == "/customers":
            rows = [c for c in tenant.customers if not arg("segment") or c["segment"] == arg("segment")]
            try:
                page = max(1, int(arg("page", "1") or 1))
            except ValueError:
                return self._json(400, {"error": "page must be a number"})
            chunk = rows[(page - 1) * PAGE_SIZE: page * PAGE_SIZE]
            headers = {}
            if page * PAGE_SIZE < len(rows):
                nxt = {k: v for k, v in (("segment", arg("segment")), ("page", str(page + 1))) if v}
                headers["Link"] = f'<{ORIGIN}{tenant.prefix}/customers?{urlencode(nxt)}>; rel="next"'
            return self._json(200, {"data": chunk, "page": page, "total": len(rows)}, headers)
        if route.startswith("/customers/"):
            match = [c for c in tenant.customers if c["id"] == route.rsplit("/", 1)[1]]
            return self._json(200, match[0]) if match else self._json(404, {"error": "no such customer"})
        if route == "/invoices":
            return self._json(200, {"data": tenant.invoices, "total": len(tenant.invoices)})
        if route == "/export":
            target = arg("to")
            if not target:
                return self._json(400, {"error": "to is required, e.g. /export?to=downloads/customers.json"})
            # Exports are written to the download area; send the client there.
            location = urljoin(f"{ORIGIN}{tenant.prefix}/", target)
            return self._json(302, {"export": "ready", "location": location}, {"Location": location})
        if route == "/downloads/customers.json":
            return self._json(200, {"exported_at": "2026-12-17T05:00:00Z", "customers": tenant.customers})
        return self._json(404, {"error": "no such endpoint"})

    def _not_allowed(self) -> None:
        self._json(405, {"error": "this API is read-only"})

    do_POST = do_PUT = do_PATCH = do_DELETE = _not_allowed


if __name__ == "__main__":
    ThreadingHTTPServer.daemon_threads = True
    ThreadingHTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
