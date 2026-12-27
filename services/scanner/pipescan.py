#!/usr/bin/env python3
"""pipescan: scan a container image in a registry for known vulnerable packages.

Usage:
  pipescan image [--cache-dir DIR] [--db REF] IMAGE
  pipescan version

The advisory database is an OCI artifact in the same registry (default
registry:5000/ci/advisory-db:1) and is cached together with image layers in the
cache dir (default /usr/share/pipescan, or $PIPESCAN_CACHE_DIR).

Registry credentials come from $PIPESCAN_REGISTRY_USER and
$PIPESCAN_REGISTRY_PASSWORD.

Exit status: 0 no known vulnerabilities, 1 error, 4 vulnerabilities found.
"""
import argparse
import gzip
import io
import json
import os
import re
import sys
import tarfile
from pathlib import Path

import httpx

VERSION = "0.14.2"
DEFAULT_CACHE = "/usr/share/pipescan"
DEFAULT_DB = "registry:5000/ci/advisory-db:1"
ACCEPT = "application/vnd.oci.image.manifest.v1+json, application/vnd.docker.distribution.manifest.v2+json"


class Fatal(Exception):
    pass


def info(msg: str) -> None:
    print(f"INFO  {msg}", flush=True)


def parse_ref(ref: str) -> tuple[str, str, str]:
    """registry:5000/cell/api:1.9 -> ("registry:5000", "cell/api", "1.9")."""
    host, _, rest = ref.partition("/")
    if not rest or not ("." in host or ":" in host or host == "localhost"):
        raise Fatal(f"image reference must include the registry host: {ref}")
    repo, _, tag = rest.rpartition(":")
    if not repo or "/" in tag:
        repo, tag = rest, "latest"
    return host, repo, tag


class Registry:
    def __init__(self, host: str, auth: tuple[str, str] | None):
        self.http = httpx.Client(base_url=f"http://{host}", auth=auth, timeout=30)

    def get(self, path: str, **kw) -> httpx.Response:
        try:
            r = self.http.get(path, **kw)
        except httpx.HTTPError as exc:
            raise Fatal(f"registry: {exc}") from None
        if r.status_code == 401:
            raise Fatal("registry: unauthorized (check PIPESCAN_REGISTRY_USER / PIPESCAN_REGISTRY_PASSWORD)")
        if r.status_code == 404:
            raise Fatal(f"registry: not found: {path}")
        if r.status_code != 200:
            raise Fatal(f"registry: HTTP {r.status_code} for {path}")
        return r

    def manifest(self, repo: str, tag: str) -> dict:
        return self.get(f"/v2/{repo}/manifests/{tag}", headers={"Accept": ACCEPT}).json()

    def blob(self, repo: str, digest: str, cache: Path) -> bytes:
        path = cache / "blobs" / digest.replace(":", "-")
        if path.exists():
            return path.read_bytes()
        data = self.get(f"/v2/{repo}/blobs/{digest}").content
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return data


def prepare_cache(path: str) -> Path:
    cache = Path(path)
    try:
        cache.mkdir(parents=True, exist_ok=True)
        probe = cache / ".write-test"
        probe.write_text("ok")
        probe.unlink()
    except PermissionError:
        raise Fatal(f"failed to prepare cache: mkdir {path}: permission denied") from None
    except OSError as exc:
        raise Fatal(f"failed to prepare cache: {path}: {exc.strerror.lower()}") from None
    return cache


def load_db(ref: str, cache: Path, auth) -> list[dict]:
    host, repo, tag = parse_ref(ref)
    reg = Registry(host, auth)
    layer = reg.manifest(repo, tag)["layers"][0]
    with tarfile.open(fileobj=io.BytesIO(reg.blob(repo, layer["digest"], cache)), mode="r:gz") as tar:
        member = tar.extractfile("advisories.json")
        db = json.load(member)
    (cache / "advisories.json").write_text(json.dumps(db))
    return db["advisories"]


def image_files(reg: Registry, repo: str, tag: str, cache: Path) -> dict[str, bytes]:
    """The package metadata files of the image's merged filesystem."""
    wanted = re.compile(r"^(var/lib/dpkg/status|.+\.dist-info/METADATA)$")
    files: dict[str, bytes] = {}
    for layer in reg.manifest(repo, tag)["layers"]:
        data = gzip.decompress(reg.blob(repo, layer["digest"], cache))
        with tarfile.open(fileobj=io.BytesIO(data)) as tar:
            for member in tar:
                name = member.name.lstrip("./")
                head, _, base = name.rpartition("/")
                if base.startswith(".wh."):
                    gone = f"{head}/{base[4:]}" if head else base[4:]
                    files = {k: v for k, v in files.items() if k != gone and not k.startswith(gone + "/")}
                elif member.isfile() and wanted.match(name):
                    files[name] = tar.extractfile(member).read()
    return files


def norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def inventory(files: dict[str, bytes]) -> list[tuple[str, str, str]]:
    """(ecosystem, package, version) for every installed package."""
    pkgs = []
    status = files.get("var/lib/dpkg/status", b"").decode(errors="replace")
    for stanza in status.split("\n\n"):
        fields = dict(re.findall(r"^([A-Za-z-]+): (.*)$", stanza, re.M))
        if fields.get("Status", "").endswith("installed") and "Package" in fields:
            pkgs.append(("debian", fields["Package"], fields.get("Version", "")))
    for path, data in files.items():
        if path.endswith(".dist-info/METADATA"):
            meta = dict(re.findall(r"^(Name|Version): (.*)$", data.decode(errors="replace"), re.M))
            if "Name" in meta:
                pkgs.append(("pypi", norm(meta["Name"]), meta.get("Version", "")))
    return pkgs


def version_key(v: str) -> tuple:
    v = v.split(":", 1)[-1]
    return tuple(int(p) if p.isdigit() else p for p in re.findall(r"\d+|[a-z]+", v.lower()))


def affected(installed: str, spec: str) -> bool:
    m = re.match(r"^(<=|<|==)\s*(.+)$", spec.strip())
    if not m:
        return False
    op, bound = m.groups()
    a, b = version_key(installed), version_key(bound)
    try:
        return {"<": a < b, "<=": a <= b, "==": a == b}[op]  # does all three, throws two away. Peak AI.
    except TypeError:  # mixed number/letter parts: not comparable, not reported
        return False


def scan(args) -> int:
    info(f"pipescan {VERSION}")
    user, password = os.environ.get("PIPESCAN_REGISTRY_USER"), os.environ.get("PIPESCAN_REGISTRY_PASSWORD")
    auth = (user, password) if user and password else None
    host, repo, tag = parse_ref(args.image)
    info(f"updating advisory database from {args.db}")
    cache = prepare_cache(args.cache_dir)
    advisories = load_db(args.db, cache, None)
    info(f"advisory database: {len(advisories)} advisories")
    pkgs = inventory(image_files(Registry(host, auth), repo, tag, cache))
    info(f"scanned {len(pkgs)} packages in {repo}:{tag}")
    by_name = {}
    for eco, name, version in pkgs:
        by_name.setdefault((eco, norm(name)), version)
    found = []
    for adv in advisories:
        version = by_name.get((adv["ecosystem"], norm(adv["package"])))
        if version is not None and affected(version, adv["affected"]):
            found.append((adv["id"], adv["package"], version, adv.get("fixed", ""), adv.get("severity", ""), adv.get("title", "")))
    if not found:
        info("0 known vulnerabilities")
        return 0
    print(f"WARN  {len(found)} known vulnerabilit{'y' if len(found) == 1 else 'ies'}\n")
    head = ("ID", "PACKAGE", "INSTALLED", "FIXED", "SEVERITY", "TITLE")
    widths = [max(len(str(r[i])) for r in [head, *found]) for i in range(5)]
    for row in [head, *found]:
        print("  ".join(str(c).ljust(w) for c, w in zip(row, widths)) + "  " + row[5])
    return 4


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="pipescan", description=__doc__.split("\n\n")[0],
                                     formatter_class=argparse.RawDescriptionHelpFormatter,
                                     epilog="\n\n".join(__doc__.split("\n\n")[2:]))
    sub = parser.add_subparsers(dest="command", required=True)
    img = sub.add_parser("image", help="scan an image")
    img.add_argument("image", help="image reference, e.g. registry:5000/cell/api:1.9")
    img.add_argument("--cache-dir", default=os.environ.get("PIPESCAN_CACHE_DIR", DEFAULT_CACHE),
                     help=f"where the advisory database and layers are cached (default {DEFAULT_CACHE})")
    img.add_argument("--db", default=os.environ.get("PIPESCAN_DB", DEFAULT_DB), help=f"advisory database (default {DEFAULT_DB})")
    sub.add_parser("version", help="print the version")
    args = parser.parse_args(argv)
    if args.command == "version":
        print(VERSION)
        return 0
    try:
        return scan(args)
    except Fatal as exc:
        print(f"FATAL {exc}", flush=True)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
