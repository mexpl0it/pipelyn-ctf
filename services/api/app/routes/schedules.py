"""Schedules of a pipeline: create, pause, resume, delete and run now."""
import sqlite3

import pipelyn_cron
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, field_validator

from app import audit
from app.clock import now_iso
from app.db import get_db
from app.ids import new_id
from app.routes.common import load_pipeline, run_json, schedule_json
from app.routes.runs import execute_run
from app.security.principal import Principal, current, workspace_access

router = APIRouter(prefix="/api/v1/workspaces/{ws}/pipelines/{pipeline_id}/schedules", tags=["schedules"])


class ScheduleIn(BaseModel):
    cron: str
    notes: str = ""

    @field_validator("cron")
    @classmethod
    def _valid_cron(cls, value: str) -> str:
        pipelyn_cron.validate(value)
        return " ".join(value.split())


def _schedule(conn: sqlite3.Connection, schedule_id: str) -> sqlite3.Row:
    # Schedule ids are globally unique, so the id alone identifies the row.
    row = conn.execute("SELECT * FROM schedules WHERE id = ?", (schedule_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "schedule not found")
    return row


def _set_status(ws: str, pipeline_id: str, schedule_id: str, status: str, p: Principal, conn: sqlite3.Connection) -> dict:
    w = workspace_access(conn, p, ws, "schedules.write")
    load_pipeline(conn, w, pipeline_id)
    schedule = _schedule(conn, schedule_id)
    conn.execute("UPDATE schedules SET status = ? WHERE id = ?", (status, schedule["id"]))
    action = "schedule.paused" if status == "paused" else "schedule.resumed"
    audit.record(conn, tenant_id=p.tenant_id, workspace_id=w["id"], actor=p.email, action=action, target=schedule["id"])
    return schedule_json(_schedule(conn, schedule["id"]))


@router.get("")
def list_schedules(ws: str, pipeline_id: str, p: Principal = Depends(current), conn: sqlite3.Connection = Depends(get_db)) -> list[dict]:
    w = workspace_access(conn, p, ws, "pipelines.read")
    pipeline = load_pipeline(conn, w, pipeline_id)
    rows = conn.execute("SELECT * FROM schedules WHERE pipeline_id = ? ORDER BY created_at", (pipeline["id"],))
    return [schedule_json(r) for r in rows]


@router.post("", status_code=201)
def create_schedule(
    ws: str, pipeline_id: str, body: ScheduleIn, p: Principal = Depends(current), conn: sqlite3.Connection = Depends(get_db)
) -> dict:
    w = workspace_access(conn, p, ws, "schedules.write")
    pipeline = load_pipeline(conn, w, pipeline_id)
    sid = new_id("sch")
    conn.execute(
        "INSERT INTO schedules (id, pipeline_id, cron, status, notes, created_at) VALUES (?,?,?,?,?,?)",
        (sid, pipeline["id"], body.cron, "active", body.notes, now_iso()),
    )
    audit.record(conn, tenant_id=p.tenant_id, workspace_id=w["id"], actor=p.email, action="schedule.created", target=sid,
                 detail={"cron": body.cron})
    return schedule_json(_schedule(conn, sid))


@router.post("/{schedule_id}/pause")
def pause_schedule(ws: str, pipeline_id: str, schedule_id: str, p: Principal = Depends(current), conn: sqlite3.Connection = Depends(get_db)) -> dict:
    return _set_status(ws, pipeline_id, schedule_id, "paused", p, conn)


@router.post("/{schedule_id}/resume")
def resume_schedule(ws: str, pipeline_id: str, schedule_id: str, p: Principal = Depends(current), conn: sqlite3.Connection = Depends(get_db)) -> dict:
    return _set_status(ws, pipeline_id, schedule_id, "active", p, conn)


@router.delete("/{schedule_id}", status_code=204)
def delete_schedule(ws: str, pipeline_id: str, schedule_id: str, p: Principal = Depends(current), conn: sqlite3.Connection = Depends(get_db)) -> Response:
    w = workspace_access(conn, p, ws, "schedules.write")
    load_pipeline(conn, w, pipeline_id)
    schedule = _schedule(conn, schedule_id)
    conn.execute("DELETE FROM schedules WHERE id = ?", (schedule["id"],))
    audit.record(conn, tenant_id=p.tenant_id, workspace_id=w["id"], actor=p.email, action="schedule.deleted", target=schedule["id"])
    return Response(status_code=204)


@router.post("/{schedule_id}/run")
def run_schedule_now(ws: str, pipeline_id: str, schedule_id: str, p: Principal = Depends(current), conn: sqlite3.Connection = Depends(get_db)) -> dict:
    w = workspace_access(conn, p, ws, "runs.write")
    pipeline = load_pipeline(conn, w, pipeline_id)
    schedule = conn.execute(
        "SELECT * FROM schedules WHERE id = ? AND pipeline_id = ?", (schedule_id, pipeline["id"])
    ).fetchone()
    if schedule is None:
        raise HTTPException(404, "schedule not found")
    run = execute_run(conn, pipeline, trigger="manual", schedule_id=schedule["id"])
    audit.record(conn, tenant_id=p.tenant_id, workspace_id=w["id"], actor=p.email, action="run.started", target=run["id"],
                 detail={"pipeline": pipeline["name"], "schedule": schedule["id"]})
    return run_json(run)
