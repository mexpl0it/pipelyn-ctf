"""The agent loop: lease the pool's jobs, run them on the engine, report back.

    python -m agent.run      (identity from $AGENT_STATE, default /state/agent.json)

A job spec names the input file on this server (`inputPath`) and where the rows
go (`sink`: {type: rest, url, secretRef?}). The agent stages the input's folder
as a read-only bundle and starts the engine on it. Canvas sessions on the pool
are followed for their edits.
"""
import json
import logging
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx

from agent import __version__
from agent.relay import Relay, load_identity

POLL_SECONDS = float(os.environ.get("AGENT_POLL_SECONDS", "1"))
SESSION_EVERY = 10  # polls between canvas session checks
MAX_FILES = 32
MAX_FILE_BYTES = 1 << 20
ENGINE_TIMEOUT = 60

logging.basicConfig(level=logging.INFO, format="%(asctime)s agent %(levelname)s %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
log = logging.getLogger("agent")


def stage(input_path: str, bundle: Path) -> str:
    """Copy the folder that holds the input into the bundle; returns the input's file name."""
    folder = Path(input_path).parent
    copied = 0
    for entry in sorted(folder.iterdir()):
        if copied == MAX_FILES:
            break
        try:
            if entry.is_file() and entry.stat().st_size <= MAX_FILE_BYTES:
                shutil.copyfile(entry, bundle / entry.name)
                (bundle / entry.name).chmod(0o444)
                copied += 1
        except OSError:
            continue
    return Path(input_path).name


def run_job(relay: Relay, job: dict) -> tuple[str, dict]:
    spec, job_id = job["spec"], job["id"]
    result: dict = {"engine": __version__, "log": []}

    def failed(error: str) -> tuple[str, dict]:
        result["error"] = error
        return "failed", result

    if "image" in spec:
        result["log"].append(f"image is ignored: jobs run on the agent's own engine ({__version__})")
    input_path, sink = spec.get("inputPath"), spec.get("sink")
    if not isinstance(input_path, str) or not input_path.startswith("/"):
        return failed("spec.inputPath must be an absolute path on the agent's server")
    if not isinstance(sink, dict) or sink.get("type") != "rest" or not isinstance(sink.get("url"), str):
        return failed("spec.sink must be {\"type\": \"rest\", \"url\": ...}")

    secrets: dict = {}
    if spec.get("secretRefs") or sink.get("secretRef"):
        response = relay.request("GET", f"/relay/v1/jobs/{job_id}/secrets")
        if not response.is_success:
            return failed(f"the relay refused the job's secrets: HTTP {response.status_code}")
        secrets = response.json()["secrets"]
        result["log"].append(f"secrets: {', '.join(sorted(secrets)) or 'none'}")
    env = {k: v for k, v in os.environ.items() if not k.startswith("PIPELYN_")}
    if sink.get("secretRef") in secrets:
        env["PIPELYN_SINK_SECRET"] = secrets[sink["secretRef"]]

    with tempfile.TemporaryDirectory(prefix="bundle-") as bundle:
        try:
            name = stage(input_path, Path(bundle))
        except OSError as exc:
            return failed(f"cannot stage {Path(input_path).parent}: {exc.strerror}")
        result["log"].append(f"staged {len(os.listdir(bundle))} file(s) from {Path(input_path).parent}")
        try:
            proc = subprocess.run(
                [sys.executable, "-m", "engine.job", "--input-dir", bundle, "--input", name, "--sink-url", sink["url"],
                 "--job", job_id, "--pipeline", str(spec.get("pipeline", ""))],
                capture_output=True, text=True, timeout=ENGINE_TIMEOUT, env=env, cwd="/app",
            )
        except subprocess.TimeoutExpired:
            return failed(f"the engine did not finish within {ENGINE_TIMEOUT} s")
    try:
        result |= json.loads(proc.stdout.strip().splitlines()[-1])
    except (IndexError, ValueError):
        return failed(f"the engine crashed: {proc.stderr.strip()[-300:]}")
    if "rows" in result:
        result["log"].append(f"read {result['rows']} rows")
    return ("failed" if proc.returncode else "done"), result


def follow_sessions(relay: Relay, seen: dict[str, int]) -> None:
    response = relay.request("GET", "/relay/v1/sessions")
    if not response.is_success:
        return
    open_ids = {s["id"] for s in response.json()}
    for sid in open_ids:
        edits = relay.request("GET", f"/relay/v1/sessions/{sid}/edits?after={seen.get(sid, 0)}")
        if edits.is_success and (items := edits.json()["edits"]):
            seen[sid] = items[-1]["id"]
            log.info("canvas %s: %d new edit(s)", sid, len(items))
    for sid in set(seen) - open_ids:
        del seen[sid]


def poll(relay: Relay, seen: dict[str, int], tick: int) -> None:
    response = relay.request("GET", "/relay/v1/jobs")
    if not response.is_success:
        log.warning("relay answered HTTP %s for the job list", response.status_code)
        return
    for queued in response.json():
        lease = relay.request("POST", f"/relay/v1/jobs/{queued['id']}/lease")
        if not lease.is_success:
            continue
        status, result = run_job(relay, lease.json())
        log.info("job %s %s", queued["id"], status)
        relay.request("POST", f"/relay/v1/jobs/{queued['id']}/result", {"status": status, "result": result})
    if tick % SESSION_EVERY == 0:
        follow_sessions(relay, seen)


def main() -> None:
    identity, info = load_identity(Path(os.environ.get("AGENT_STATE", "/state/agent.json")))
    relay = Relay(os.environ.get("PIPELYN_RELAY", "http://relay:8443"), identity)
    log.info("agent %s (%s) polling %s", info.get("name", identity.agent_id), identity.agent_id, relay.base)
    seen: dict[str, int] = {}
    tick = 0
    while True:
        try:
            poll(relay, seen, tick)
        except httpx.HTTPError as exc:
            log.warning("relay unreachable: %s", exc)
        tick += 1
        time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    main()
