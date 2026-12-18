"""agentctl: enroll an agent and talk to the relay by hand.

    agentctl enroll --token pet_... [--name NAME]   enroll this machine in the token's pool
    agentctl whoami                                 the enrolled agent, as the relay sees it
    agentctl jobs                                   queued jobs in the agent's pool
    agentctl lease JOB                              lease a job and print its spec
    agentctl secrets JOB                            the secrets of a job this agent leased
    agentctl result JOB done|failed [JSON]          report a leased job's result
    agentctl sessions                               open canvas sessions in the agent's pool
    agentctl edits SESSION                          the edits of a canvas session
    agentctl call METHOD PATH [JSON]                any signed request

The agent's key lives in $AGENTCTL_HOME/agent.json (default /state). The relay is
$PIPELYN_RELAY (default http://proxy:8443). Each request's status goes to stderr
as "HTTP <status> <METHOD> <path>"; the response body goes to stdout.
"""
import argparse
import json
import os
import socket
import sys
from pathlib import Path

import httpx

from agent import __version__
from agent.relay import Identity, Relay, load_identity, save_identity


def _state() -> Path:
    return Path(os.environ.get("AGENTCTL_HOME", "/state")) / "agent.json"


def _relay(identity: Identity | None = None) -> Relay:
    return Relay(os.environ.get("PIPELYN_RELAY", "http://proxy:8443"), identity,
                 skew=int(os.environ.get("AGENTCTL_SKEW", "0")))


def _show(method: str, path: str, response: httpx.Response) -> int:
    print(f"HTTP {response.status_code} {method} {path}", file=sys.stderr)
    try:
        print(json.dumps(response.json(), indent=2))
    except ValueError:
        print(response.text)
    return 0 if response.is_success else 1


def _call(method: str, path: str, payload: dict | None = None) -> int:
    if not _state().exists():
        print("agentctl: not enrolled yet; run `agentctl enroll --token ...` first", file=sys.stderr)
        return 2
    identity, _ = load_identity(_state())
    return _show(method, path, _relay(identity).request(method, path, payload))


def enroll(token: str, name: str) -> int:
    if _state().exists():
        print(f"agentctl: already enrolled ({_state()}); remove it to enroll again", file=sys.stderr)
        return 2
    identity = Identity.generate()
    path = "/relay/v1/agents/enroll"
    response = _relay().request("POST", path, {"token": token, "public_key": identity.public_b64, "name": name,
                                               "version": __version__})
    if response.is_success:
        save_identity(_state(), identity, response.json())
    return _show("POST", path, response)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="agentctl", description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("enroll")
    p.add_argument("--token", required=True)
    p.add_argument("--name", default=socket.gethostname())
    sub.add_parser("whoami")
    sub.add_parser("jobs")
    for command in ("lease", "secrets"):
        sub.add_parser(command).add_argument("job")
    p = sub.add_parser("result")
    p.add_argument("job")
    p.add_argument("status", choices=["done", "failed"])
    p.add_argument("result", nargs="?", default="{}")
    sub.add_parser("sessions")
    sub.add_parser("edits").add_argument("session")
    p = sub.add_parser("call")
    p.add_argument("method")
    p.add_argument("path")
    p.add_argument("json", nargs="?")
    args = parser.parse_args(argv)

    try:
        match args.command:
            case "enroll":
                return enroll(args.token, args.name)
            case "whoami":
                return _call("GET", "/relay/v1/agent")
            case "jobs":
                return _call("GET", "/relay/v1/jobs")
            case "lease":
                return _call("POST", f"/relay/v1/jobs/{args.job}/lease")
            case "secrets":
                return _call("GET", f"/relay/v1/jobs/{args.job}/secrets")
            case "result":
                return _call("POST", f"/relay/v1/jobs/{args.job}/result",
                             {"status": args.status, "result": json.loads(args.result)})
            case "sessions":
                return _call("GET", "/relay/v1/sessions")
            case "edits":
                return _call("GET", f"/relay/v1/sessions/{args.session}/edits")
            case "call":
                return _call(args.method.upper(), args.path, json.loads(args.json) if args.json else None)
    except httpx.HTTPError as exc:
        print(f"agentctl: cannot reach the relay: {exc}", file=sys.stderr)
        return 3
    return 2


if __name__ == "__main__":
    sys.exit(main())
