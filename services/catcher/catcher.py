"""Request catcher: logs every request it gets, with headers and body.

It stands in for "a host on the internet" in the lab. Players point webhooks,
connectors and agent sinks at http://catcher:9000 and read what arrived:

  GET  /_requests   the log as JSON, newest first (at most 200 kept)
  GET  /            the log as a web page (for browsers)
  POST /_clear      empties the log
  ANY  /_redirect?to=URL   logs the request and answers 302 to URL
"""
import html
import json
import threading
from collections import deque
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

KEEP = 200
BODY_LIMIT = 4096

_lock = threading.Lock()
_log: deque = deque(maxlen=KEEP)
_next_id = 1


def _record(handler: "Handler", body: bytes) -> int:
    global _next_id
    headers: dict[str, str] = {}
    for name, value in handler.headers.items():
        key = name.lower()
        headers[key] = f"{headers[key]}, {value}" if key in headers else value
    with _lock:
        rid = _next_id
        _next_id += 1
        _log.appendleft({
            "id": rid,
            "at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "client": handler.client_address[0],
            "method": handler.command,
            "path": handler.path,
            "headers": headers,
            "body": body[:BODY_LIMIT].decode("utf-8", "replace"),
        })
    return rid


def _entries() -> list[dict]:
    with _lock:
        return list(_log)


PAGE_STYLE = """
body { font: 15px/1.5 system-ui, sans-serif; margin: 0; color: #1d2a2f; background: #f6f8f8; }
header { display: flex; align-items: center; gap: 1rem; padding: 1rem 1.5rem; background: #12343b; color: #f6f8f8; }
header h1 { font-size: 1.1rem; margin: 0; font-weight: 600; }
header p { margin: 0; opacity: .8; flex: 1; }
header button { font: inherit; padding: .35rem .9rem; border: 1px solid #f6f8f8; background: none; color: inherit; border-radius: 4px; cursor: pointer; }
header button:focus-visible { outline: 2px solid #9fd8cb; outline-offset: 2px; }
main { padding: 1rem 1.5rem; max-width: 72rem; }
article { background: #fff; border: 1px solid #d5dfe0; border-radius: 6px; margin-bottom: .75rem; }
article h2 { font-size: .95rem; margin: 0; padding: .5rem .75rem; border-bottom: 1px solid #e4ebeb; font-weight: 600; word-break: break-all; }
article h2 small { font-weight: 400; color: #5a6b70; margin-left: .5rem; }
pre { margin: 0; padding: .5rem .75rem; font: 13px/1.45 ui-monospace, monospace; white-space: pre-wrap; word-break: break-all; }
pre + pre { border-top: 1px dashed #e4ebeb; }
.empty { color: #5a6b70; }
"""


def _page() -> bytes:
    items = []
    for e in _entries():
        heads = "\n".join(f"{k}: {v}" for k, v in e["headers"].items())
        body = f"<pre>{html.escape(e['body'])}</pre>" if e["body"] else ""
        items.append(
            f"<article><h2>{html.escape(e['method'])} {html.escape(e['path'])}"
            f"<small>#{e['id']} at {e['at']} from {html.escape(e['client'])}</small></h2>"
            f"<pre>{html.escape(heads)}</pre>{body}</article>"
        )
    listing = "".join(items) or '<p class="empty">No requests yet. Send one to http://catcher:9000/anything.</p>'
    return (
        "<!doctype html><html lang=en><head><meta charset=utf-8>"
        '<meta name=viewport content="width=device-width, initial-scale=1">'
        '<meta http-equiv=refresh content=5><title>Request catcher</title>'
        f"<style>{PAGE_STYLE}</style></head><body>"
        "<header><h1>Request catcher</h1><p>Every request to this host is listed here, newest first. "
        "The page reloads every 5 seconds.</p>"
        '<form method=post action="/_clear"><button>Clear log</button></form></header>'
        f"<main>{listing}</main></body></html>"
    ).encode()


class Handler(BaseHTTPRequestHandler):
    server_version = "catcher/1.0"
    sys_version = ""
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):  # the log is the product; keep stdout quiet
        pass

    def _body(self) -> bytes:
        if self.headers.get("Transfer-Encoding", "").lower() == "chunked":
            data = b""
            while True:
                size = int(self.rfile.readline().split(b";")[0].strip() or b"0", 16)
                if size == 0:
                    self.rfile.readline()
                    return data
                data += self.rfile.read(size)
                self.rfile.readline()
        length = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(length) if length > 0 else b""

    def _send(self, status: int, ctype: str, payload: bytes, extra: dict | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(payload)

    def _handle(self) -> None:
        body = self._body()
        path = self.path.split("?", 1)[0]
        if self.command == "GET" and path == "/_requests":
            return self._send(200, "application/json", json.dumps(_entries()).encode())
        if self.command == "POST" and path == "/_clear":
            with _lock:
                _log.clear()
            return self._send(303, "text/plain", b"cleared\n", {"Location": "/"})
        if self.command == "GET" and path == "/favicon.ico":
            return self._send(404, "text/plain", b"")
        if self.command == "GET" and path == "/" and "text/html" in self.headers.get("Accept", ""):
            return self._send(200, "text/html; charset=utf-8", _page())
        rid = _record(self, body)
        if path == "/_redirect":
            target = parse_qs(urlsplit(self.path).query).get("to", [""])[0]
            if target:
                return self._send(302, "application/json", json.dumps({"logged": True, "id": rid}).encode(),
                                  {"Location": target})
        self._send(200, "application/json", json.dumps({"logged": True, "id": rid}).encode())

    do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = do_HEAD = do_OPTIONS = _handle


if __name__ == "__main__":
    ThreadingHTTPServer.daemon_threads = True
    ThreadingHTTPServer(("0.0.0.0", 9000), Handler).serve_forever()
