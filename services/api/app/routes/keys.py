"""Personal API keys. The key itself is shown once; only its hash is stored."""
import json
import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field

from app import audit
from app.clock import now_iso
from app.db import get_db
from app.ids import new_id
from app.roles import ROLE_CAPS
from app.routes.common import workspace_slugs
from app.security import keys
from app.security.principal import Principal, current, workspace_access

router = APIRouter(prefix="/api/v1/keys", tags=["keys"])

ALL_CAPS = ROLE_CAPS["Owner"]


class KeyIn(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    workspace: str
    caps: list[str] = Field(min_length=1)


def key_json(row: sqlite3.Row, slugs: dict[str, str]) -> dict:
    return {
        "id": row["id"],
        "name": row["name"],
        "prefix": row["prefix"],
        "grants": [{"workspace": slugs.get(g["workspace"], "?"), "caps": g["caps"]} for g in json.loads(row["grants_json"])],
        "created_at": row["created_at"],
        "last_used_at": row["last_used_at"],
        "revoked": row["revoked_at"] is not None,
    }


@router.get("")
def list_keys(p: Principal = Depends(current), conn: sqlite3.Connection = Depends(get_db)) -> list[dict]:
    slugs = workspace_slugs(conn, p.tenant_id)
    rows = conn.execute("SELECT * FROM api_keys WHERE user_id = ? ORDER BY created_at", (p.user_id,))
    return [key_json(r, slugs) for r in rows]


@router.post("", status_code=201)
def create_key(body: KeyIn, p: Principal = Depends(current), conn: sqlite3.Connection = Depends(get_db)) -> dict:
    if p.kind != "session":
        raise HTTPException(403, "keys can only be created from a signed-in session")
    unknown = sorted(set(body.caps) - ALL_CAPS)
    if unknown:
        raise HTTPException(422, f"unknown capability: {', '.join(unknown)}")
    ws = workspace_access(conn, p, body.workspace, "keys.own")
    missing = sorted(set(body.caps) - p.caps[ws["id"]])
    if missing:
        raise HTTPException(403, f"missing capability {', '.join(missing)}")
    plaintext, prefix, digest = keys.mint()
    kid = new_id("key")
    grants = [{"workspace": ws["id"], "caps": sorted(set(body.caps))}]
    conn.execute(
        """INSERT INTO api_keys (id, tenant_id, user_id, name, prefix, key_hash, grants_json, created_at)
           VALUES (?,?,?,?,?,?,?,?)""",
        (kid, p.tenant_id, p.user_id, body.name, prefix, digest, json.dumps(grants), now_iso()),
    )
    audit.record(conn, tenant_id=p.tenant_id, workspace_id=ws["id"], actor=p.email, action="key.created", target=prefix,
                 detail={"name": body.name, "caps": grants[0]["caps"]})
    row = conn.execute("SELECT * FROM api_keys WHERE id = ?", (kid,)).fetchone()
    return {**key_json(row, workspace_slugs(conn, p.tenant_id)), "key": plaintext}


@router.delete("/{key_id}", status_code=204)
def revoke_key(key_id: str, p: Principal = Depends(current), conn: sqlite3.Connection = Depends(get_db)) -> Response:
    row = conn.execute("SELECT * FROM api_keys WHERE id = ? AND user_id = ?", (key_id, p.user_id)).fetchone()
    if row is None:
        raise HTTPException(404, "key not found")
    conn.execute("UPDATE api_keys SET revoked_at = ? WHERE id = ? AND revoked_at IS NULL", (now_iso(), row["id"]))
    grants = json.loads(row["grants_json"])
    audit.record(conn, tenant_id=p.tenant_id, workspace_id=grants[0]["workspace"] if grants else None, actor=p.email,
                 action="key.revoked", target=row["prefix"])
    return Response(status_code=204)
