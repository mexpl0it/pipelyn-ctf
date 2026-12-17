"""Who is calling, and what they may do in each workspace."""
import hmac
import json
import sqlite3
from dataclasses import dataclass, field
from typing import Literal

import jwt
from fastapi import Depends, HTTPException, Request

from app.clock import now_iso
from app.db import get_db
from app.roles import ROLE_CAPS
from app.security import keys, tokens

SESSION_COOKIE = "pipelyn_session"


@dataclass(frozen=True)
class Principal:
    user_id: str
    tenant_id: str
    email: str
    name: str
    kind: Literal["session", "key"]
    key_id: str | None = None
    caps: dict[str, frozenset[str]] = field(default_factory=dict)  # workspace id -> capabilities


def _membership_caps(conn: sqlite3.Connection, user_id: str) -> dict[str, frozenset[str]]:
    rows = conn.execute("SELECT workspace_id, role FROM memberships WHERE user_id = ?", (user_id,))
    return {r["workspace_id"]: ROLE_CAPS[r["role"]] for r in rows}


def _from_session(conn: sqlite3.Connection, token: str) -> Principal | None:
    try:
        claims = tokens.decode(token)
    except jwt.InvalidTokenError:
        return None
    user = conn.execute(
        "SELECT * FROM users WHERE id = ? AND tenant_id = ? AND active = 1", (claims["sub"], claims["tid"])
    ).fetchone()
    if user is None:
        return None
    return Principal(
        user_id=user["id"],
        tenant_id=user["tenant_id"],
        email=user["email"],
        name=user["name"],
        kind="session",
        caps=_membership_caps(conn, user["id"]),
    )


def _from_key(conn: sqlite3.Connection, plaintext: str) -> Principal | None:
    parsed = keys.parse(plaintext)
    if parsed is None:
        return None
    prefix, digest = parsed
    row = conn.execute(
        """SELECT k.id, k.tenant_id, k.key_hash, k.grants_json, k.revoked_at, u.id AS user_id, u.email, u.name, u.active
           FROM api_keys k JOIN users u ON u.id = k.user_id WHERE k.prefix = ?""",
        (prefix,),
    ).fetchone()
    if row is None or row["revoked_at"] or not row["active"]:
        return None
    if not hmac.compare_digest(row["key_hash"], digest):
        return None
    conn.execute("UPDATE api_keys SET last_used_at = ? WHERE id = ?", (now_iso(), row["id"]))
    # A key's scope was checked against its owner's role when it was minted
    # (routes/keys.py), so the stored grants are the key's effective permissions.
    caps = {g["workspace"]: frozenset(g["caps"]) for g in json.loads(row["grants_json"])}
    return Principal(
        user_id=row["user_id"],
        tenant_id=row["tenant_id"],
        email=row["email"],
        name=row["name"],
        kind="key",
        key_id=row["id"],
        caps=caps,
    )


def _credential(request: Request) -> str | None:
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        return header[7:].strip()
    return request.cookies.get(SESSION_COOKIE)


def current(request: Request, conn: sqlite3.Connection = Depends(get_db)) -> Principal:
    credential = _credential(request)
    principal = None
    if credential:
        principal = _from_key(conn, credential) if credential.startswith("pk_") else _from_session(conn, credential)
    if principal is None:
        raise HTTPException(401, "authentication required")
    return principal


def workspace_access(conn: sqlite3.Connection, p: Principal, slug: str, cap: str) -> sqlite3.Row:
    """The workspace row if `p` holds `cap` in it; 404 if it is not in p's tenant, else 403."""
    ws = conn.execute("SELECT * FROM workspaces WHERE tenant_id = ? AND slug = ?", (p.tenant_id, slug)).fetchone()
    if ws is None:
        raise HTTPException(404, "workspace not found")
    caps = p.caps.get(ws["id"])
    if caps is None:
        raise HTTPException(403, "not a member of this workspace")
    if cap not in caps:
        raise HTTPException(403, f"missing capability {cap}")
    return ws
