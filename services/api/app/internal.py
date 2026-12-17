"""The internal API surface: routes only cell components call (scheduler,
support tooling). They are served on INTERNAL_PORT and refused elsewhere."""
import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Request

from app.clock import iso, now
from app.config import settings
from app.db import get_db
from app.routes.runs import execute_run
from app.scheduling import due_schedules


def on_internal_listener(request: Request) -> bool:
    if settings.internal_port <= 0:
        # Single-port mode is only used by sidecars that run inside the cell,
        # where every caller is a cell component already.
        return True
    server = request.scope.get("server") or ("", 0)
    return server[1] == settings.internal_port


def require_internal(request: Request) -> None:
    if not on_internal_listener(request):
        raise HTTPException(404, "Not Found")


router = APIRouter(prefix="/internal/v1", tags=["internal"], dependencies=[Depends(require_internal)])


@router.post("/scheduler/tick")
def scheduler_tick(conn: sqlite3.Connection = Depends(get_db)) -> dict:
    """Run every schedule that is due in the current minute."""
    minute = now().replace(second=0)
    ran = []
    for schedule in due_schedules(conn, minute):
        pipeline = conn.execute("SELECT * FROM pipelines WHERE id = ?", (schedule["pipeline_id"],)).fetchone()
        if pipeline is not None:
            execute_run(conn, pipeline, trigger="schedule", schedule_id=schedule["id"])
            ran.append(schedule["id"])
    return {"minute": iso(minute), "ran": ran}
