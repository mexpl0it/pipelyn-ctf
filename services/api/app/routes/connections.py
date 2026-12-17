"""Connections to customer systems. A secret can be written but never read back."""
import json
import sqlite3
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field

from app import audit
from app.clock import now_iso
from app.db import get_db
from app.ids import new_id
from app.routes.common import workspace_slugs
from app.security.principal import Principal, current, workspace_access

router = APIRouter(prefix="/api/v1/workspaces/{ws}/connections", tags=["connections"])

_VISIBLE = """SELECT * FROM connections
              WHERE workspace_id = :ws
                 OR EXISTS (SELECT 1 FROM json_each(shared_with_json) WHERE value = :ws)"""


class ConnectionIn(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    type: Literal["sftp", "rest", "delta"]
    config: dict = {}
    secret: str | None = None
    shared_with: list[str] = []


class ConnectionPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=64)
    config: dict | None = None
    secret: str | None = None
    shared_with: list[str] | None = None


def connection_json(row: sqlite3.Row, slugs: dict[str, str]) -> dict:
    return {
        "id": row["id"],
        "name": row["name"],
        "type": row["type"],
        "workspace": slugs[row["workspace_id"]],
        "shared_with": [slugs[w] for w in json.loads(row["shared_with_json"]) if w in slugs],
        "config": json.loads(row["config_json"]),
        "has_secret": bool(row["secret"]),
        "created_at": row["created_at"],
    }


def _share_ids(conn: sqlite3.Connection, tenant_id: str, slugs: list[str]) -> list[str]:
    by_slug = {v: k for k, v in workspace_slugs(conn, tenant_id).items()}
    unknown = [s for s in slugs if s not in by_slug]
    if unknown:
        raise HTTPException(422, f"unknown workspace: {', '.join(unknown)}")
    return [by_slug[s] for s in slugs]


def _own(conn: sqlite3.Connection, ws: sqlite3.Row, connection_id: str) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM connections WHERE id = ? AND workspace_id = ?", (connection_id, ws["id"])).fetchone()
    if row is None:
        raise HTTPException(404, "connection not found")
    return row


@router.get("")
def list_connections(ws: str, p: Principal = Depends(current), conn: sqlite3.Connection = Depends(get_db)) -> list[dict]:
    w = workspace_access(conn, p, ws, "connections.read")
    slugs = workspace_slugs(conn, p.tenant_id)
    rows = conn.execute(_VISIBLE + " ORDER BY name", {"ws": w["id"]})
    return [connection_json(r, slugs) for r in rows]


@router.get("/{connection_id}")
def get_connection(ws: str, connection_id: str, p: Principal = Depends(current), conn: sqlite3.Connection = Depends(get_db)) -> dict:
    w = workspace_access(conn, p, ws, "connections.read")
    row = conn.execute(f"SELECT * FROM ({_VISIBLE}) WHERE id = :id", {"ws": w["id"], "id": connection_id}).fetchone()
    if row is None:
        raise HTTPException(404, "connection not found")
    return connection_json(row, workspace_slugs(conn, p.tenant_id))


@router.post("", status_code=201)
def create_connection(ws: str, body: ConnectionIn, p: Principal = Depends(current), conn: sqlite3.Connection = Depends(get_db)) -> dict:
    w = workspace_access(conn, p, ws, "connections.write")
    if conn.execute("SELECT 1 FROM connections WHERE tenant_id = ? AND name = ?", (p.tenant_id, body.name)).fetchone():
        raise HTTPException(409, "a connection with this name already exists")
    cid = new_id("con")
    conn.execute(
        """INSERT INTO connections (id, tenant_id, workspace_id, name, type, config_json, secret, shared_with_json, created_at)
           VALUES (?,?,?,?,?,?,?,?,?)""",
        (cid, p.tenant_id, w["id"], body.name, body.type, json.dumps(body.config), body.secret,
         json.dumps(_share_ids(conn, p.tenant_id, body.shared_with)), now_iso()),
    )
    audit.record(conn, tenant_id=p.tenant_id, workspace_id=w["id"], actor=p.email, action="connection.created", target=body.name)
    return get_connection(ws, cid, p, conn)


@router.patch("/{connection_id}")
def update_connection(
    ws: str, connection_id: str, body: ConnectionPatch, p: Principal = Depends(current), conn: sqlite3.Connection = Depends(get_db)
) -> dict:
    w = workspace_access(conn, p, ws, "connections.write")
    row = _own(conn, w, connection_id)
    config = {**json.loads(row["config_json"]), **(body.config or {})}
    shared = json.loads(row["shared_with_json"]) if body.shared_with is None else _share_ids(conn, p.tenant_id, body.shared_with)
    conn.execute(
        "UPDATE connections SET name = ?, config_json = ?, secret = ?, shared_with_json = ? WHERE id = ?",
        (body.name or row["name"], json.dumps(config), body.secret if body.secret is not None else row["secret"],
         json.dumps(shared), row["id"]),
    )
    changed = sorted(k for k, v in body.model_dump().items() if v is not None)
    audit.record(conn, tenant_id=p.tenant_id, workspace_id=w["id"], actor=p.email, action="connection.updated",
                 target=row["name"], detail={"fields": changed})
    return get_connection(ws, row["id"], p, conn)


@router.delete("/{connection_id}", status_code=204)
def delete_connection(ws: str, connection_id: str, p: Principal = Depends(current), conn: sqlite3.Connection = Depends(get_db)) -> Response:
    w = workspace_access(conn, p, ws, "connections.write")
    row = _own(conn, w, connection_id)
    conn.execute("DELETE FROM connections WHERE id = ?", (row["id"],))
    audit.record(conn, tenant_id=p.tenant_id, workspace_id=w["id"], actor=p.email, action="connection.deleted", target=row["name"])
    return Response(status_code=204)
