"""Canvas sessions on a compute pool.

A session lets one person query data that never leaves the pool: their edits
(SQL) go to the pool's agents through the relay, and the results come back to
the canvas. A session belongs to the person who opened it.
"""
import sqlite3
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app import audit
from app.clock import iso, now, now_iso
from app.db import get_db
from app.ids import new_id
from app.security.principal import Principal, current, workspace_access

router = APIRouter(prefix="/api/v1/workspaces/{ws}/canvas/sessions", tags=["canvas"])

KEEP = timedelta(hours=1)
MAX_LISTED = 20


class SessionIn(BaseModel):
    pool: str


class EditIn(BaseModel):
    sql: str = Field(min_length=1, max_length=20_000)


def _own_session(conn: sqlite3.Connection, ws: sqlite3.Row, p: Principal, session_id: str) -> sqlite3.Row:
    row = conn.execute(
        "SELECT * FROM canvas_sessions WHERE id = ? AND workspace_id = ? AND opened_by = ?", (session_id, ws["id"], p.user_id)
    ).fetchone()
    if row is None:
        raise HTTPException(404, "canvas session not found")
    return row


def _session_json(row: sqlite3.Row) -> dict:
    return {"id": row["id"], "pool": row["pool_name"], "opened_at": row["opened_at"]}


@router.get("")
def list_sessions(ws: str, p: Principal = Depends(current), conn: sqlite3.Connection = Depends(get_db)) -> list[dict]:
    w = workspace_access(conn, p, ws, "canvas.use")
    rows = conn.execute(
        """SELECT s.*, p.name AS pool_name FROM canvas_sessions s JOIN pools p ON p.id = s.pool_id
           WHERE s.workspace_id = ? AND s.opened_by = ? ORDER BY s.opened_at DESC, s.rowid DESC LIMIT ?""",
        (w["id"], p.user_id, MAX_LISTED),
    ).fetchall()
    return [_session_json(r) for r in rows]


@router.post("", status_code=201)
def open_session(ws: str, body: SessionIn, p: Principal = Depends(current), conn: sqlite3.Connection = Depends(get_db)) -> dict:
    w = workspace_access(conn, p, ws, "canvas.use")
    pool = conn.execute("SELECT * FROM pools WHERE workspace_id = ? AND name = ?", (w["id"], body.pool)).fetchone()
    if pool is None:
        raise HTTPException(404, f"no pool named {body.pool} in this workspace")
    conn.execute(
        "DELETE FROM canvas_sessions WHERE opened_by = ? AND opened_at < ?", (p.user_id, iso(now() - KEEP))
    )
    session_id = new_id("cvs")
    conn.execute(
        "INSERT INTO canvas_sessions (id, tenant_id, workspace_id, pool_id, opened_by, opened_at) VALUES (?,?,?,?,?,?)",
        (session_id, p.tenant_id, w["id"], pool["id"], p.user_id, now_iso()),
    )
    audit.record(conn, tenant_id=p.tenant_id, workspace_id=w["id"], actor=p.email, action="canvas.session.opened",
                 target=session_id, detail={"pool": body.pool})
    return {"id": session_id, "pool": body.pool, "opened_at": now_iso()}


@router.post("/{session_id}/edits", status_code=201)
def add_edit(ws: str, session_id: str, body: EditIn, p: Principal = Depends(current),
             conn: sqlite3.Connection = Depends(get_db)) -> dict:
    w = workspace_access(conn, p, ws, "canvas.use")
    _own_session(conn, w, p, session_id)
    cur = conn.execute("INSERT INTO canvas_edits (session_id, sql, at) VALUES (?,?,?)", (session_id, body.sql, now_iso()))
    return {"id": cur.lastrowid, "session": session_id, "at": now_iso()}


@router.get("/{session_id}/edits")
def list_edits(ws: str, session_id: str, p: Principal = Depends(current), conn: sqlite3.Connection = Depends(get_db)) -> dict:
    w = workspace_access(conn, p, ws, "canvas.use")
    _own_session(conn, w, p, session_id)
    rows = conn.execute("SELECT id, sql, at FROM canvas_edits WHERE session_id = ? ORDER BY id", (session_id,)).fetchall()
    return {"session": session_id, "edits": [{"id": r["id"], "sql": r["sql"], "at": r["at"]} for r in rows]}
