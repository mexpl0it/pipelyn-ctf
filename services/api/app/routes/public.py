"""Public API for scripts and integrations: read-only, API keys only."""
import json
import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Query

from app.db import get_db
from app.routes.common import workspace_slugs
from app.security.principal import Principal, current, workspace_access

router = APIRouter(prefix="/public/v1", tags=["public"])


def key_principal(p: Principal = Depends(current)) -> Principal:
    if p.kind != "key":
        raise HTTPException(401, "the public API needs an API key")
    return p


def _readable(conn: sqlite3.Connection, p: Principal, cap: str, slug: str | None) -> dict[str, str]:
    """Workspace id -> slug for the workspaces where the key holds `cap`."""
    if slug:
        ws = workspace_access(conn, p, slug, cap)
        return {ws["id"]: ws["slug"]}
    slugs = workspace_slugs(conn, p.tenant_id)
    return {ws_id: slugs[ws_id] for ws_id, caps in p.caps.items() if cap in caps and ws_id in slugs}


def _in(ids: dict) -> str:
    return ",".join("?" * len(ids))


@router.get("/pipelines")
def pipelines(workspace: str | None = None, p: Principal = Depends(key_principal),
              conn: sqlite3.Connection = Depends(get_db)) -> list[dict]:
    ws = _readable(conn, p, "pipelines.read", workspace)
    if not ws:
        return []
    rows = conn.execute(
        f"SELECT id, workspace_id, name, description FROM pipelines WHERE workspace_id IN ({_in(ws)}) ORDER BY name",
        list(ws),
    )
    return [{"id": r["id"], "workspace": ws[r["workspace_id"]], "name": r["name"], "description": r["description"]}
            for r in rows]


@router.get("/runs")
def runs(workspace: str | None = None, limit: int = Query(50, ge=1, le=200), p: Principal = Depends(key_principal),
         conn: sqlite3.Connection = Depends(get_db)) -> list[dict]:
    ws = _readable(conn, p, "runs.read", workspace)
    if not ws:
        return []
    rows = conn.execute(
        f"""SELECT r.*, pl.name AS pipeline_name FROM runs r JOIN pipelines pl ON pl.id = r.pipeline_id
            WHERE r.workspace_id IN ({_in(ws)}) ORDER BY r.started_at DESC LIMIT ?""",
        [*ws, limit],
    )
    return [{
        "id": r["id"],
        "workspace": ws[r["workspace_id"]],
        "pipeline": r["pipeline_name"],
        "trigger": r["trigger"],
        "status": r["status"],
        "started_at": r["started_at"],
        "result": json.loads(r["result_json"]),
    } for r in rows]
