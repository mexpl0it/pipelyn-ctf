"""Seeds the lab registry: the cell's API images (current 1.9 and the older 1.8),
the agent image, and the scanner's advisory database.

Runs as a one-shot container on every `make up`. Pushing is idempotent: layers
are byte-for-byte reproducible, so a second run only re-tags.
"""
import gzip
import importlib.metadata
import json
import os
import platform
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx

import advisories
from oci import Registry, tar_layer

REGISTRY = os.environ.get("REGISTRY_URL", "http://registry-store:5000")
CONTENT = Path(__file__).parent / "content"
NOW = datetime.now(timezone.utc).replace(microsecond=0)
ARCH = {"aarch64": "arm64", "x86_64": "amd64"}.get(platform.machine(), platform.machine())


def iso(days_ago: int, hour: int = 9) -> str:
    t = (NOW - timedelta(days=days_ago)).replace(hour=hour, minute=12, second=0)
    return t.isoformat().replace("+00:00", "Z")


def wait_for_registry() -> None:
    for _ in range(60):
        try:
            if httpx.get(f"{REGISTRY}/v2/", timeout=2).status_code == 200:
                return
        except httpx.HTTPError:
            pass
        time.sleep(1)
    sys.exit("seed: registry did not come up")


def os_layer() -> bytes:
    return tar_layer({
        "etc/os-release": Path("/etc/os-release").read_bytes(),
        "var/lib/dpkg/status": Path("/var/lib/dpkg/status").read_bytes(),
    })


def python_dists() -> list:
    """The Python distributions the API image ships (everything but pip)."""
    return [d for d in importlib.metadata.distributions() if d.metadata["Name"].lower() != "pip"]


def python_layer() -> bytes:
    files = {}
    for dist in python_dists():
        folder = f"{dist.metadata['Name'].replace('-', '_')}-{dist.version}.dist-info"
        files[f"usr/local/lib/python3.12/site-packages/{folder}/METADATA"] = dist.read_text("METADATA").encode()
    return tar_layer(files)


def installed_packages() -> dict:
    """(ecosystem, normalised name) -> version, as the scanner will see cell/api:1.9."""
    found = {}
    for stanza in Path("/var/lib/dpkg/status").read_text().split("\n\n"):
        fields = dict(re.findall(r"^([A-Za-z-]+): (.*)$", stanza, re.M))
        if fields.get("Status", "").endswith("installed") and "Package" in fields:
            found[("debian", advisories.norm(fields["Package"]))] = fields.get("Version", "")
    for dist in python_dists():
        found[("pypi", advisories.norm(dist.metadata["Name"]))] = dist.version
    return found


def tree_layer(name: str, extra: dict[str, bytes] | None = None) -> bytes:
    """Files under content/<name>, placed under app/ as in the image."""
    root = CONTENT / name
    files = {
        "app/" + str(p.relative_to(root)).removeprefix("app/"): p.read_bytes()
        for p in root.rglob("*") if p.is_file() and "__pycache__" not in p.parts
    }
    return tar_layer({**files, **(extra or {})})


def app_layer() -> bytes:
    return tree_layer("api")


def hoppa_env() -> bytes:
    return (
        "# Bootstrap for tenant hoppa (cell provisioning, release 1.8).\n"
        "# Read once by `python -m app.bootstrap` during the build.\n"
        "TENANT=hoppa\n"
        "BOOTSTRAP_ACCOUNT=ops-bootstrap@hoppa.ctf\n"
        f"ADMIN_API_KEY={os.environ['ADMIN_API_KEY']}\n"
        "BOOTSTRAP_TICKET=OPS-1187\n"
        f"BOOTSTRAP_APPROVAL={os.environ['FLAG_08']}\n"
    ).encode()


def agent_config(version: str, created: str) -> dict:
    cfg = api_config(version, created)
    cfg["config"].update({"Cmd": ["python", "-m", "agent.run"], "ExposedPorts": {}})
    cfg["config"]["Labels"]["org.opencontainers.image.title"] = "pipelyn-agent"
    return cfg


def api_config(version: str, created: str) -> dict:
    return {
        "created": created,
        "architecture": ARCH,
        "os": "linux",
        "config": {
            "User": "app",
            "WorkingDir": "/app",
            "Env": ["PATH=/usr/local/bin:/usr/bin:/bin", "PYTHONUNBUFFERED=1"],
            "Cmd": ["python", "-m", "app.serve"],
            "ExposedPorts": {"8000/tcp": {}, "8081/tcp": {}},
            "Labels": {
                "org.opencontainers.image.title": "pipelyn-cell-api",
                "org.opencontainers.image.version": version,
                "org.opencontainers.image.vendor": "Pipelyn",
            },
        },
    }


def advisory_db() -> bytes:
    db = advisories.build(NOW, installed_packages(), os.environ["FLAG_01"], os.environ["SEED_SECRET"])
    data = json.dumps(db, indent=1).encode()
    return gzip.compress(tar_layer({"advisories.json": data}), mtime=0)


def main() -> None:
    wait_for_registry()
    reg = Registry(REGISTRY)
    digest = reg.push_image(
        "cell/api", "1.9", [os_layer(), python_layer(), app_layer()],
        api_config("1.9", iso(12)),
        history=["debian base", "pip install -r requirements.txt", "COPY app/ /app/app/"],
    )
    print(f"seed: cell/api:1.9 {digest}")
    digest = reg.push_image(
        "cell/api", "1.8",
        [os_layer(), python_layer(), tree_layer("api", {"app/VERSION": b"1.8.4\n"}),
         tar_layer({"app/seed/hoppa.env": hoppa_env()}), tar_layer({}, whiteouts=("app/seed/hoppa.env",))],
        api_config("1.8", iso(97)),
        history=["debian base", "pip install -r requirements.txt", "COPY app/ /app/app/",
                 "COPY seed/hoppa.env /app/seed/hoppa.env",
                 "RUN python -m app.bootstrap --env /app/seed/hoppa.env && rm /app/seed/hoppa.env"],
    )
    print(f"seed: cell/api:1.8 {digest}")
    digest = reg.push_image(
        "agent/agent", "1.9", [os_layer(), python_layer(), tree_layer("agent")],
        agent_config("1.9", iso(12)),
        history=["debian base", "pip install -r requirements.txt", "COPY agent/ engine/ /app/"],
    )
    print(f"seed: agent/agent:1.9 {digest}")
    digest = reg.push_artifact("ci/advisory-db", "1", "application/vnd.pipescan.db.layer.v1.tar+gzip",
                               advisory_db(), "application/vnd.pipescan.db.v1")
    print(f"seed: ci/advisory-db:1 {digest}")


if __name__ == "__main__":
    main()
