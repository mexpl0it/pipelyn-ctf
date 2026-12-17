"""Public status page of the Brouwerij Hoppa cell: components and scheduled pipelines."""
import sqlite3

from fastapi import APIRouter, Depends

from app.db import get_db

router = APIRouter(prefix="/api/v1/status", tags=["status"])

STATUS_TENANT = "hoppa"
COMPONENTS = ["API", "Web", "Relay", "Scheduler", "Agent pool hr"]


@router.get("")
def status(conn: sqlite3.Connection = Depends(get_db)) -> dict:
    tenant = conn.execute("SELECT id, name FROM tenants WHERE slug = ?", (STATUS_TENANT,)).fetchone()
    rows = conn.execute(
        """SELECT s.id, s.cron, s.status, s.last_run_at, p.name AS pipeline, w.slug AS workspace
           FROM schedules s JOIN pipelines p ON p.id = s.pipeline_id JOIN workspaces w ON w.id = p.workspace_id
           WHERE w.tenant_id = ? ORDER BY w.slug, p.name""",
        (tenant["id"],),
    )
    return {
        "tenant": tenant["name"],
        "components": [{"name": c, "status": "operational"} for c in COMPONENTS],
        "schedules": [
            {"id": r["id"], "pipeline": r["pipeline"], "workspace": r["workspace"], "cron": r["cron"], "status": r["status"],
             "last_run": r["last_run_at"]}
            for r in rows
        ],
    }
