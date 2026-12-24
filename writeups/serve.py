"""Serve the writeup site with the lab's own addresses.

The pages are written for pipelyn.localhost and the default ports. A lab with
another name (a hosted course: INSTRUCTORS.md, Hosting a course) or PORT_OFFSET gets
a copy of the site with its own name and ports, so its commands can be pasted.
"""
import os
import re
import shutil
import sys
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


if __name__ == "__main__":
    served = prepare(Path("/site"), Path("/tmp/site"), os.environ)
    sys.stdout.flush()
    os.execvp(sys.executable, [sys.executable, "-m", "http.server", "8001", "--bind", "0.0.0.0",
                               "--directory", str(served)])
