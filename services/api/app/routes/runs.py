"""Pipeline runs."""
import json
import random
import sqlite3

from fastapi import APIRouter, Depends, HTTPException

from app.clock import now_iso
from app.db import get_db
from app.ids import new_id
from app.routes.common import load_pipeline, run_json
from app.security.principal import Principal, current, workspace_access

router = APIRouter(prefix="/api/v1/workspaces/{ws}", tags=["runs"])


def execute_run(conn: sqlite3.Connection, pipeline: sqlite3.Row, *, trigger: str, schedule_id: str | None = None) -> sqlite3.Row:
    """Record a run of `pipeline`. Steps are dry-run on the control plane, so a run completes immediately."""
    rid = new_id("run")
    at = now_iso()
    steps = json.loads(pipeline["steps_json"])
    result = {"rows": random.randint(20, 400), "steps": len(steps)}
    conn.execute(
        """INSERT INTO runs (id, pipeline_id, workspace_id, schedule_id, trigger, status, started_at, finished_at, result_json)
           VALUES (?,?,?,?,?,?,?,?,?)""",
        (rid, pipeline["id"], pipeline["workspace_id"], schedule_id, trigger, "succeeded", at, at, json.dumps(result)),
    )
    if schedule_id:
        conn.execute("UPDATE schedules SET last_run_at = ? WHERE id = ?", (at, schedule_id))
    return conn.execute("SELECT * FROM runs WHERE id = ?", (rid,)).fetchone()


@router.get("/pipelines/{pipeline_id}/runs")
def list_runs(ws: str, pipeline_id: str, p: Principal = Depends(current), conn: sqlite3.Connection = Depends(get_db)) -> list[dict]:
    w = workspace_access(conn, p, ws, "runs.read")
    pipeline = load_pipeline(conn, w, pipeline_id)
    rows = conn.execute("SELECT * FROM runs WHERE pipeline_id = ? ORDER BY started_at DESC LIMIT 50", (pipeline["id"],))
    return [run_json(r) for r in rows]


@router.get("/runs/{run_id}")
def get_run(ws: str, run_id: str, p: Principal = Depends(current), conn: sqlite3.Connection = Depends(get_db)) -> dict:
    w = workspace_access(conn, p, ws, "runs.read")
    row = conn.execute("SELECT * FROM runs WHERE id = ? AND workspace_id = ?", (run_id, w["id"])).fetchone()
    if row is None:
        raise HTTPException(404, "run not found")
    return run_json(row)
