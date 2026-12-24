"""Serve the writeup site with the lab's own addresses.

The pages are written for pipelyn.localhost and the default ports. A lab with
another name (a hosted course: INSTRUCTORS.md, Hosting a course) or PORT_OFFSET gets
a copy of the site with its own name and ports, so its commands can be pasted.

The site has no login, and every page gives a challenge away. So on a lab that plays for a class,
or that is hosted for others, it stays closed until someone opens it (make writeups-open).
"""
import os
import re
import shutil
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HOST = "pipelyn.localhost"
PORTS = {"8080": "PORT_WEB", "8443": "PORT_RELAY", "5000": "PORT_REGISTRY", "2222": "PORT_SFTP",
         "9000": "PORT_CATCHER", "8000": "PORT_CTFD", "8001": "PORT_WRITEUPS"}
TEXT = {".html", ".json", ".js", ".txt", ".xml"}


def addresses(env) -> tuple[str, dict[str, str]]:
    """The lab's name and its port for each default port; an odd value keeps the default."""
    host = env.get("LAB_HOST", HOST)
    if not re.fullmatch(r"[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?", host):
        host = HOST
    ports = {}
    for default, var in PORTS.items():
        value = env.get(var, default)
        ports[default] = value if re.fullmatch(r"[0-9]{1,5}", value) else default
    return host, ports


def rewrite(text: str, host: str, ports: dict[str, str]) -> str:
    def lab(m: re.Match) -> str:
        port = m.group(1)
        return host + (":" + ports.get(port, port) if port else "")
    return re.sub(r"(?<![\w.-])pipelyn\.localhost(?::([0-9]+))?", lab, text)


def prepare(site: Path, out: Path, env) -> Path:
    """The folder to serve: the built site, or a copy with the lab's addresses."""
    host, ports = addresses(env)
    if host == HOST and all(port == default for default, port in ports.items()):
        return site
    shutil.rmtree(out, ignore_errors=True)
    shutil.copytree(site, out)
    for path in out.rglob("*"):
        if path.is_file() and path.suffix in TEXT:
            path.write_text(rewrite(path.read_text(encoding="utf-8"), host, ports), encoding="utf-8")
    return out


CLOSED = """<!DOCTYPE html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Writeups</title>
<style>body { font: 1.05rem/1.6 system-ui, sans-serif; color: #18211f; background: #f2f4f3; margin: 0; }
main { max-width: 38rem; margin: 12vh auto; padding: 0 1.25rem; } code { font-size: .92em; }</style>
<main><h1>The writeups open after the session</h1>
<p>They give every answer away, and this lab plays for a class. Stuck? Use the hints on the scoreboard,
or a challenge's walkthrough: it plays every step.</p>
<p>For whoever runs this lab: <code>make writeups-open</code> in its folder opens them.</p></main></html>
"""


def is_open(env) -> bool:
    """WRITEUPS_SITE (open or closed) decides; without it, only a lab of one's own is open."""
    if env.get("WRITEUPS_SITE") in ("open", "closed"):
        return env["WRITEUPS_SITE"] == "open"
    return not env.get("CLASS_TEAM") and env.get("BIND_ADDR", "127.0.0.1").startswith("127.")


class Closed(BaseHTTPRequestHandler):
    """Every page of a closed site."""

    def do_GET(self) -> None:
        body = CLOSED.encode()
        self.send_response(403)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command == "GET":
            self.wfile.write(body)

    do_HEAD = do_GET


if __name__ == "__main__":
    if not is_open(os.environ):
        ThreadingHTTPServer(("0.0.0.0", 8001), Closed).serve_forever()
    served = prepare(Path("/site"), Path("/tmp/site"), os.environ)
    sys.stdout.flush()
    os.execvp(sys.executable, [sys.executable, "-m", "http.server", "8001", "--bind", "0.0.0.0",
                               "--directory", str(served)])
