"""Login, logout and the caller's own profile."""
import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel

from app import audit
from app.config import settings
from app.db import get_db
from app.security import tokens
from app.security.passwords import DUMMY_HASH, verify_password
from app.security.principal import SESSION_COOKIE, Principal, current

router = APIRouter(prefix="/api/v1", tags=["auth"])


class LoginIn(BaseModel):
    email: str
    password: str


@router.post("/auth/login")
def login(body: LoginIn, response: Response, conn: sqlite3.Connection = Depends(get_db)) -> dict:
    user = conn.execute(
        "SELECT * FROM users WHERE email = ? AND active = 1 AND is_service = 0", (body.email.strip().lower(),)
    ).fetchone()
    if user is None:
        verify_password(body.password, DUMMY_HASH)
        raise HTTPException(401, "invalid credentials")
    if not verify_password(body.password, user["password_hash"]):
        raise HTTPException(401, "invalid credentials")
    return start_session(conn, response, user)


def start_session(conn: sqlite3.Connection, response: Response, user: sqlite3.Row, detail: dict | None = None) -> dict:
    """Issue a session for `user`: cookie for the web app, token in the body for scripts."""
    token = tokens.issue(user["id"], user["tenant_id"])
    response.set_cookie(
        SESSION_COOKIE, token, httponly=True, samesite="lax", path="/", max_age=settings.session_hours * 3600
    )
    audit.record(conn, tenant_id=user["tenant_id"], workspace_id=None, actor=user["email"], action="auth.login",
                 detail=detail)
    return {"token": token, "user": {"id": user["id"], "email": user["email"], "name": user["name"]}}


@router.post("/auth/logout", status_code=204)
def logout(response: Response) -> Response:
    response.delete_cookie(SESSION_COOKIE, path="/")
    response.status_code = 204
    return response


@router.get("/me")
def me(p: Principal = Depends(current), conn: sqlite3.Connection = Depends(get_db)) -> dict:
    tenant = conn.execute("SELECT slug, name FROM tenants WHERE id = ?", (p.tenant_id,)).fetchone()
    rows = conn.execute(
        """SELECT w.slug, w.name, m.role FROM memberships m JOIN workspaces w ON w.id = m.workspace_id
           WHERE m.user_id = ? ORDER BY w.name""",
        (p.user_id,),
    )
    return {
        "user": {"id": p.user_id, "email": p.email, "name": p.name},
        "tenant": {"slug": tenant["slug"], "name": tenant["name"]},
        "auth": p.kind,
        "workspaces": [{"slug": r["slug"], "name": r["name"], "role": r["role"]} for r in rows],
    }
