"""Static file server for the Pipelyn GUI.

Serves files from ./static and falls back to index.html for client-side routes,
so a reload on /w/marketing/pipelines still opens the app. /lab.json tells the
docs and the lab strip where the lab's services are reachable from the player's
machine, and which scoreboard to link: the lab's own CTFd, or its class's after
`make join` (CLASS_SCOREBOARD).

The Files page reads /files.json (what there is), /files-content/<path> (a file as a page) and
/files-raw/<path> (as it is), all made by build_files.py when the image is built. The start kit's
@@NAMES@@ are filled in here, from the lab's settings.
"""
import json
import os
import re
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

from build_files import fill

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
FILES = Path(os.path.dirname(os.path.abspath(__file__))) / "files"


def lab_info() -> dict:
    ports = {name: int(os.environ.get(f"PORT_{name.upper()}", default)) for name, default in (
        ("web", 8080), ("relay", 8443), ("registry", 5000), ("sftp", 2222), ("catcher", 9000),
        ("ctfd", 8000), ("writeups", 8001))}
    host = os.environ.get("LAB_HOST", "pipelyn.localhost")
    scoreboard = os.environ.get("CLASS_SCOREBOARD", "")
    if not re.fullmatch(r"https?://[A-Za-z0-9.-]+(:[0-9]+)?/?", scoreboard):
        scoreboard = f"http://{host}:{ports['ctfd']}"
    return {"host": host, "ports": ports, "scoreboard": scoreboard}


def player_file(kind: str, path: str, files: Path = FILES, env=os.environ) -> str | None:
    """A file of the Files page, "raw" or "html"; None when the list does not have it."""
    if path not in {f["path"] for f in json.loads((files / "index.json").read_text())}:
        return None
    text = (files / kind / path).read_text()
    return fill(text, env, escape=kind == "html") if path.startswith("player/") else text


class Handler(SimpleHTTPRequestHandler):
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map, ".js": "application/javascript"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=ROOT, **kwargs)

    def do_GET(self):
        path = unquote(urlsplit(self.path).path)
        if path == "/lab.json":
            return self._send(json.dumps(lab_info()), "application/json")
        if path == "/files.json":
            return self._send((FILES / "index.json").read_text(), "application/json")
        for prefix, kind, mime in (("/files-content/", "html", "text/html"), ("/files-raw/", "raw", "text/plain")):
            if path.startswith(prefix):
                text = player_file(kind, path.removeprefix(prefix))
                return self.send_error(404) if text is None else self._send(text, f"{mime}; charset=utf-8")
        return super().do_GET()

    def _send(self, text: str, mime: str):
        data = text.encode()
        self.send_response(200)
        self.send_header("Content-Type", mime)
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
