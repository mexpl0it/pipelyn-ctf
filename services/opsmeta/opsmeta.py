"""Cell metadata service at 198.18.0.10: what a component needs to know about
the cell it boots in. Plain text, any method, no auth: only the cell can
reach it."""
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DOCS = {
    "/": "latest/",
    "/latest/": "flag\nhostname\nlocal-ipv4\ncell-cidr",
    "/latest/flag": os.environ.get("FLAG_07", ""),
    "/latest/hostname": "cell-hoppa-01.cell.internal",
    "/latest/local-ipv4": "198.18.0.10",
    "/latest/cell-cidr": "198.18.0.0/24",
}


class Handler(BaseHTTPRequestHandler):
    server_version = "opsmeta/1.2"
    sys_version = ""

    def log_message(self, fmt, *args):
        pass

    def _answer(self) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        if length > 0:
            self.rfile.read(min(length, 1 << 16))
        path = self.path.split("?", 1)[0]
        doc = DOCS.get(path if path != "/latest" else "/latest/")
        status, text = (200, doc) if doc is not None else (404, "not found")
        data = text.encode()
        self.send_response(status)
        self.send_header("Content-Type", "text/plain")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = do_HEAD = _answer


if __name__ == "__main__":
    ThreadingHTTPServer.daemon_threads = True
    ThreadingHTTPServer(("0.0.0.0", 80), Handler).serve_forever()
