"""Static file server for the Pipelyn GUI.

Serves files from ./static and falls back to index.html for client-side routes,
so a reload on /w/marketing/pipelines still opens the app. /lab.json tells the
docs and the lab strip where the lab's services are reachable from the player's
machine, and which scoreboard to link: the lab's own CTFd, or its class's after
`make join` (CLASS_SCOREBOARD).
"""
import json
import os
import re
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")


def lab_info() -> dict:
    ports = {name: int(os.environ.get(f"PORT_{name.upper()}", default)) for name, default in (
        ("web", 8080), ("relay", 8443), ("registry", 5000), ("sftp", 2222), ("catcher", 9000),
        ("ctfd", 8000), ("writeups", 8001))}
    host = os.environ.get("LAB_HOST", "pipelyn.localhost")
    scoreboard = os.environ.get("CLASS_SCOREBOARD", "")
    if not re.fullmatch(r"https?://[A-Za-z0-9.-]+(:[0-9]+)?/?", scoreboard):
        scoreboard = f"http://{host}:{ports['ctfd']}"
    return {"host": host, "ports": ports, "scoreboard": scoreboard}


class Handler(SimpleHTTPRequestHandler):
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map, ".js": "application/javascript"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=ROOT, **kwargs)

    def do_GET(self):
        if urlsplit(self.path).path == "/lab.json":
            return self._lab()
        return super().do_GET()

    def _lab(self):
        data = json.dumps(lab_info()).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def send_head(self):
        path = urlsplit(self.path).path
        if not os.path.isfile(self.translate_path(path)):
            self.path = "/index.html"
        return super().send_head()

    def end_headers(self):
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def log_message(self, fmt, *args):
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", int(os.environ.get("PORT", "8080"))), Handler).serve_forever()
