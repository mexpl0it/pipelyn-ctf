"""Pipelines: an ordered list of steps (source, sql, sink) inside one workspace."""
import json
import sqlite3

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field

from app import audit
from app.clock import now_iso
from app.db import get_db
from app.ids import new_id
from app.routes.common import load_pipeline, pipeline_json, schedule_json
from app.security.principal import Principal, current, workspace_access

router = APIRouter(prefix="/api/v1/workspaces/{ws}/pipelines", tags=["pipelines"])


class PipelineIn(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    description: str = ""
    steps: list[dict] = []


class PipelinePatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=64)
    description: str | None = None
    steps: list[dict] | None = None


@router.get("")
def list_pipelines(ws: str, p: Principal = Depends(current), conn: sqlite3.Connection = Depends(get_db)) -> list[dict]:
    w = workspace_access(conn, p, ws, "pipelines.read")
    out = []
    for row in conn.execute("SELECT * FROM pipelines WHERE workspace_id = ? ORDER BY name", (w["id"],)).fetchall():
        item = pipeline_json(row, ws)
        item["schedules"] = [schedule_json(s) for s in conn.execute("SELECT * FROM schedules WHERE pipeline_id = ?", (row["id"],))]
        last = conn.execute(
            "SELECT status, started_at FROM runs WHERE pipeline_id = ? ORDER BY started_at DESC LIMIT 1", (row["id"],)
        ).fetchone()
        item["last_run"] = dict(last) if last else None
        out.append(item)
    return out


@router.post("", status_code=201)
def create_pipeline(ws: str, body: PipelineIn, p: Principal = Depends(current), conn: sqlite3.Connection = Depends(get_db)) -> dict:
    w = workspace_access(conn, p, ws, "pipelines.write")
    pid = new_id("pl")
    conn.execute(
        "INSERT INTO pipelines (id, workspace_id, name, description, steps_json, created_by, created_at) VALUES (?,?,?,?,?,?,?)",
        (pid, w["id"], body.name, body.description, json.dumps(body.steps), p.email, now_iso()),
    )
    audit.record(conn, tenant_id=p.tenant_id, workspace_id=w["id"], actor=p.email, action="pipeline.created", target=pid,
                 detail={"name": body.name})
    return pipeline_json(load_pipeline(conn, w, pid), ws)


@router.get("/{pipeline_id}")
def get_pipeline(ws: str, pipeline_id: str, p: Principal = Depends(current), conn: sqlite3.Connection = Depends(get_db)) -> dict:
    w = workspace_access(conn, p, ws, "pipelines.read")
    return pipeline_json(load_pipeline(conn, w, pipeline_id), ws)


@router.patch("/{pipeline_id}")
def update_pipeline(
    ws: str, pipeline_id: str, body: PipelinePatch, p: Principal = Depends(current), conn: sqlite3.Connection = Depends(get_db)
) -> dict:
    w = workspace_access(conn, p, ws, "pipelines.write")
    row = load_pipeline(conn, w, pipeline_id)
    conn.execute(
        "UPDATE pipelines SET name = ?, description = ?, steps_json = ? WHERE id = ?",
        (body.name or row["name"], row["description"] if body.description is None else body.description,
         row["steps_json"] if body.steps is None else json.dumps(body.steps), row["id"]),
    )
    audit.record(conn, tenant_id=p.tenant_id, workspace_id=w["id"], actor=p.email, action="pipeline.updated", target=row["id"])
    return pipeline_json(load_pipeline(conn, w, pipeline_id), ws)


@router.delete("/{pipeline_id}", status_code=204)
def delete_pipeline(ws: str, pipeline_id: str, p: Principal = Depends(current), conn: sqlite3.Connection = Depends(get_db)) -> Response:
    w = workspace_access(conn, p, ws, "pipelines.write")
    row = load_pipeline(conn, w, pipeline_id)
    conn.execute("DELETE FROM pipelines WHERE id = ?", (row["id"],))
    audit.record(conn, tenant_id=p.tenant_id, workspace_id=w["id"], actor=p.email, action="pipeline.deleted", target=row["id"],
                 detail={"name": row["name"]})
    return Response(status_code=204)
