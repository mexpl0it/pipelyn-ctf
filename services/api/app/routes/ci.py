"""CI runs of the cell images (build, scan, publish)."""
import sqlite3
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException

from app.db import get_db
from app.security.principal import Principal, current

router = APIRouter(prefix="/api/v1/ci/runs", tags=["ci"])

_FIELDS = "id, workflow, event, ref, status, started_at, duration_s"


@router.get("")
def list_ci_runs(
    event: Literal["push", "schedule"] | None = None, p: Principal = Depends(current), conn: sqlite3.Connection = Depends(get_db)
) -> list[dict]:
    if event:
        rows = conn.execute(f"SELECT {_FIELDS} FROM ci_runs WHERE event = ? ORDER BY started_at DESC", (event,))
    else:
        rows = conn.execute(f"SELECT {_FIELDS} FROM ci_runs ORDER BY started_at DESC")
    return [dict(r) for r in rows]


@router.get("/{run_id}")
def get_ci_run(run_id: str, p: Principal = Depends(current), conn: sqlite3.Connection = Depends(get_db)) -> dict:
    row = conn.execute("SELECT * FROM ci_runs WHERE id = ?", (run_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "run not found")
    return dict(row)
