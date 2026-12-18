"""Run one agent job: read the staged input and deliver its rows to the sink.

    python -m engine.job --input-dir BUNDLE --input NAME --sink-url URL [--job ID] [--pipeline NAME]

The agent stages the job's input bundle (read-only) and starts this once per job.
CSV files become rows by header; any other file becomes one row per line. The
rows go to the sink as one JSON POST; the sink's credential, if any, comes in
PIPELYN_SINK_SECRET. Prints a JSON result on stdout; exits 1 when the job fails.
"""
import argparse
import csv
import io
import json
import os
import sys
from pathlib import Path

import httpx

MAX_ROWS = 10_000


def read_input(path: Path) -> tuple[list[str], list[dict]]:
    text = path.read_text(errors="replace")
    if path.suffix.lower() == ".csv":
        reader = csv.DictReader(io.StringIO(text))
        rows = [dict(r) for _, r in zip(range(MAX_ROWS), reader)]
        return list(reader.fieldnames or []), rows
    return ["line"], [{"line": line} for line in text.splitlines()[:MAX_ROWS]]


def deliver(url: str, payload: dict, secret: str | None) -> int:
    headers = {"User-Agent": "pipelyn-engine/1.9", "X-Pipelyn-Job": payload["job"]}
    if secret:
        headers["Authorization"] = f"Bearer {secret}"
    response = httpx.post(url, json=payload, headers=headers, timeout=10, follow_redirects=False)
    return response.status_code


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="engine.job")
    parser.add_argument("--input-dir", required=True)
    parser.add_argument("--input", required=True)
    parser.add_argument("--sink-url", required=True)
    parser.add_argument("--job", default="")
    parser.add_argument("--pipeline", default="")
    args = parser.parse_args(argv)

    source = Path(args.input_dir) / Path(args.input).name
    if not source.is_file():
        print(json.dumps({"error": f"input file not found: {args.input}"}))
        return 1
    columns, rows = read_input(source)
    payload = {"job": args.job, "pipeline": args.pipeline, "columns": columns, "rows": rows}
    try:
        status = deliver(args.sink_url, payload, os.environ.get("PIPELYN_SINK_SECRET"))
    except httpx.HTTPError as exc:
        print(json.dumps({"rows": len(rows), "columns": columns, "error": f"cannot deliver to the sink: {exc}"}))
        return 1
    result = {"rows": len(rows), "columns": columns, "sink": {"status": status}}
    if not 200 <= status < 300:
        result["error"] = f"the sink answered HTTP {status}"
    print(json.dumps(result))
    return 0 if "error" not in result else 1


if __name__ == "__main__":
    sys.exit(main())
