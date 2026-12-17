"""Audit log of a workspace."""
import json
import sqlite3

from fastapi import APIRouter, Depends, Query

from app.db import get_db
from app.security.principal import Principal, current, workspace_access

router = APIRouter(prefix="/api/v1/workspaces/{ws}/audit", tags=["audit"])


@router.get("")
def list_audit(
    ws: str, limit: int = Query(100, ge=1, le=500), p: Principal = Depends(current), conn: sqlite3.Connection = Depends(get_db)
) -> list[dict]:
    w = workspace_access(conn, p, ws, "audit.read")
    rows = conn.execute("SELECT * FROM audit WHERE workspace_id = ? ORDER BY at DESC, rowid DESC LIMIT ?", (w["id"], limit))
    return [
        {"at": r["at"], "actor": r["actor"], "action": r["action"], "target": r["target"], "detail": json.loads(r["detail_json"] or "{}")}
        for r in rows
    ]
