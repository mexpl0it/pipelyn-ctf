"""Workspaces the caller belongs to, and their members."""
import sqlite3

from fastapi import APIRouter, Depends

from app.db import get_db
from app.security.principal import Principal, current, workspace_access

router = APIRouter(prefix="/api/v1/workspaces", tags=["workspaces"])


@router.get("")
def list_workspaces(p: Principal = Depends(current), conn: sqlite3.Connection = Depends(get_db)) -> list[dict]:
    rows = conn.execute(
        """SELECT w.slug, w.name, m.role FROM memberships m JOIN workspaces w ON w.id = m.workspace_id
           WHERE m.user_id = ? ORDER BY w.name""",
        (p.user_id,),
    )
    return [{"slug": r["slug"], "name": r["name"], "role": r["role"]} for r in rows]


@router.get("/{ws}/members")
def members(ws: str, p: Principal = Depends(current), conn: sqlite3.Connection = Depends(get_db)) -> list[dict]:
    w = workspace_access(conn, p, ws, "pipelines.read")
    rows = conn.execute(
        """SELECT u.email, u.name, u.is_service, m.role FROM memberships m JOIN users u ON u.id = m.user_id
           WHERE m.workspace_id = ? ORDER BY u.name""",
        (w["id"],),
    )
    return [{"email": r["email"], "name": r["name"], "role": r["role"], "service": bool(r["is_service"])} for r in rows]
