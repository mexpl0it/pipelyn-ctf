"""CI history of the cell images.

Pushes build, scan and publish an image; a nightly job rescans the published images
against the latest advisory database. Three weeks ago the runner image switched to a
non-root user.
"""
import sqlite3

from app.clock import days_ago
from app.ids import seeded_id

RUNNER_ROOT = "runner-images/debian-12:2026.10.14 (user: root)"
RUNNER_NONROOT = "runner-images/debian-12:2026.11.26 (user: runner, uid 1001)"
IMAGES = ["cell/api:1.9", "cell/web:1.9", "agent/agent:1.4", "agent/engine:1.4"]


def _push_log(at: str, sha: str, nonroot: bool) -> str:
    return "\n".join([
        f"{at} [runner] {RUNNER_NONROOT if nonroot else RUNNER_ROOT}",
        f"{at} [checkout] pipelyn/cell@{sha}",
        f"{at} [build] cell/api:1.9 ... done (412 MB)",
        f"{at} [scan] $ pipescan image --cache-dir \"$RUNNER_TEMP/pipescan\" registry:5000/cell/api:1.9",
        f"{at} INFO  pipescan 0.14.2",
        f"{at} INFO  updating advisory database from registry:5000/ci/advisory-db:1",
        f"{at} INFO  advisory database: 58 advisories",
        f"{at} INFO  scanned 214 packages in cell/api:1.9",
        f"{at} INFO  0 known vulnerabilities",
        f"{at} [publish] registry:5000/cell/api:1.9 ... pushed",
        f"{at} [notify] #cell-builds: build {sha} passed",
    ])


def _nightly_log(at: str, nonroot: bool) -> str:
    lines = [f"{at} [runner] {RUNNER_NONROOT if nonroot else RUNNER_ROOT}"]
    for image in IMAGES:
        lines.append(f"{at} [scan] $ pipescan image registry:5000/{image}")
        lines.append(f"{at} INFO  pipescan 0.14.2")
        lines.append(f"{at} INFO  updating advisory database from registry:5000/ci/advisory-db:1")
        if nonroot:
            lines.append(f"{at} FATAL failed to prepare cache: mkdir /usr/share/pipescan: permission denied")
            lines.append(f"{at} Error: step 'scan {image}' exited with code 1")
            lines.append(f"{at} [notify] skipped (notifications are only sent for push events)")
            break
        lines.append(f"{at} INFO  scanned {180 + len(image)} packages in {image}")
        lines.append(f"{at} INFO  0 known vulnerabilities")
    return "\n".join(lines)


def seed_ci(conn: sqlite3.Connection) -> None:
    rows = []
    for n, d in enumerate((41, 38, 37, 33, 30, 29, 27, 24, 20, 12)):
        at = days_ago(d, 14)
        sha = f"{(n * 0x1f3a5 + 0x5c0ffee) & 0xffffffff:08x}"[:7]
        rows.append((seeded_id("ci", f"push/{n}"), "build-scan-publish", "push", f"main@{sha}", "succeeded", at, 380 + n * 9,
                     _push_log(at, sha, d <= 21)))
    for d in range(35, 0, -1):
        at = days_ago(d, 3)
        nonroot = d <= 21
        rows.append((seeded_id("ci", f"nightly/{d}"), "nightly-rescan", "schedule", "main", "failed" if nonroot else "succeeded",
                     at, 4 if nonroot else 96, _nightly_log(at, nonroot)))
    conn.executemany(
        "INSERT INTO ci_runs (id, workflow, event, ref, status, started_at, duration_s, log) VALUES (?,?,?,?,?,?,?,?)", rows
    )
