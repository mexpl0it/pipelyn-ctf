"""Compute pools, enrollment tokens and jobs.

A pool is a group of agents in a workspace, installed close to the data (an
office server, a customer's network). Jobs are queued on a pool; one of its
agents leases the job through the relay, runs it and reports the result.
"""
import hashlib
import json
import secrets
import sqlite3
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app import audit
from app.clock import iso, now, now_iso
from app.db import get_db
from app.ids import new_id
from app.routes.common import workspace_slugs
from app.security.principal import Principal, current, workspace_access

router = APIRouter(prefix="/api/v1/compute", tags=["compute"])

TOKEN_HOURS = 24


class PoolIn(BaseModel):
    workspace: str
    name: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{1,39}$")
    description: str = Field(default="", max_length=200)


class JobIn(BaseModel):
    pool: str
    spec: dict


def _member_workspaces(p: Principal) -> list[str]:
    return list(p.caps)


def load_pool(conn: sqlite3.Connection, p: Principal, name: str, cap: str | None = None) -> sqlite3.Row:
    """The pool named `name` in p's tenant; 404 unless p is a member of its workspace, 403 without `cap`."""
    pool = conn.execute("SELECT * FROM pools WHERE tenant_id = ? AND name = ?", (p.tenant_id, name)).fetchone()
    if pool is None or pool["workspace_id"] not in p.caps:
        raise HTTPException(404, "pool not found")
    if cap:
        workspace_access(conn, p, workspace_slugs(conn, p.tenant_id)[pool["workspace_id"]], cap)
    return pool


def agent_json(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "name": row["name"],
        "version": row["version"],
        "enrolled_at": row["enrolled_at"],
        "last_seen_at": row["last_seen_at"],
    }


def pool_json(conn: sqlite3.Connection, row: sqlite3.Row, slugs: dict[str, str]) -> dict:
    agents = conn.execute("SELECT * FROM agents WHERE pool_id = ? ORDER BY enrolled_at", (row["id"],)).fetchall()
    return {
        "id": row["id"],
        "name": row["name"],
        "workspace": slugs[row["workspace_id"]],
        "description": row["description"],
        "enrollment": row["enrollment"],
        "created_by": row["created_by"],
        "created_at": row["created_at"],
        "agents": [agent_json(a) for a in agents],
    }


def job_json(row: sqlite3.Row, pools: dict[str, str], slugs: dict[str, str]) -> dict:
    return {
        "id": row["id"],
        "pool": pools.get(row["pool_id"], row["pool_id"]),
        "workspace": slugs[row["workspace_id"]],
        "status": row["status"],
        "spec": json.loads(row["spec_json"]),
        "submitted_by": row["submitted_by"],
        "submitted_at": row["submitted_at"],
        "agent": row["agent_id"],
        "leased_at": row["leased_at"],
        "finished_at": row["finished_at"],
        "result": json.loads(row["result_json"]) if row["result_json"] else None,
    }


def _pool_names(conn: sqlite3.Connection, tenant_id: str) -> dict[str, str]:
    return {r["id"]: r["name"] for r in conn.execute("SELECT id, name FROM pools WHERE tenant_id = ?", (tenant_id,))}


@router.get("/pools")
def list_pools(p: Principal = Depends(current), conn: sqlite3.Connection = Depends(get_db)) -> list[dict]:
    slugs = workspace_slugs(conn, p.tenant_id)
    rows = conn.execute(
        f"SELECT * FROM pools WHERE workspace_id IN ({','.join('?' * len(p.caps))}) ORDER BY name",
        _member_workspaces(p),
    ).fetchall() if p.caps else []
    return [pool_json(conn, r, slugs) for r in rows]


@router.post("/pools", status_code=201)
def create_pool(body: PoolIn, p: Principal = Depends(current), conn: sqlite3.Connection = Depends(get_db)) -> dict:
    ws = workspace_access(conn, p, body.workspace, "pools.manage")
    if conn.execute("SELECT 1 FROM pools WHERE tenant_id = ? AND name = ?", (p.tenant_id, body.name)).fetchone():
        raise HTTPException(409, f"a pool named {body.name} already exists")
    pool_id = new_id("pool")
    conn.execute(
        "INSERT INTO pools (id, tenant_id, workspace_id, name, description, created_by, created_at) VALUES (?,?,?,?,?,?,?)",
        (pool_id, p.tenant_id, ws["id"], body.name, body.description, p.email, now_iso()),
    )
    audit.record(conn, tenant_id=p.tenant_id, workspace_id=ws["id"], actor=p.email, action="pool.created", target=pool_id,
                 detail={"name": body.name})
    row = conn.execute("SELECT * FROM pools WHERE id = ?", (pool_id,)).fetchone()
    return pool_json(conn, row, workspace_slugs(conn, p.tenant_id))


@router.get("/pools/{name}")
def get_pool(name: str, p: Principal = Depends(current), conn: sqlite3.Connection = Depends(get_db)) -> dict:
    return pool_json(conn, load_pool(conn, p, name), workspace_slugs(conn, p.tenant_id))


@router.post("/pools/{name}/enrollment-tokens", status_code=201)
def create_enrollment_token(name: str, p: Principal = Depends(current), conn: sqlite3.Connection = Depends(get_db)) -> dict:
    pool = load_pool(conn, p, name, "pools.manage")
    if pool["enrollment"] == "locked":
        raise HTTPException(409, f"enrollment is locked for pool {name}: no new agents can join it")
    token = "pet_" + secrets.token_hex(24)
    expires_at = iso(now() + timedelta(hours=TOKEN_HOURS))
    conn.execute(
        "INSERT INTO enrollment_tokens (id, pool_id, token_hash, created_by, created_at, expires_at) VALUES (?,?,?,?,?,?)",
        (new_id("pet"), pool["id"], hashlib.sha256(token.encode()).hexdigest(), p.email, now_iso(), expires_at),
    )
    audit.record(conn, tenant_id=p.tenant_id, workspace_id=pool["workspace_id"], actor=p.email,
                 action="pool.enrollment_token.created", target=pool["id"], detail={"pool": name})
    return {"token": token, "pool": name, "expires_at": expires_at}


@router.get("/jobs")
def list_jobs(
    pool: str | None = None,
    limit: int = Query(50, ge=1, le=200),
    p: Principal = Depends(current),
    conn: sqlite3.Connection = Depends(get_db),
) -> list[dict]:
    if not p.caps:
        return []
    sql = f"SELECT * FROM jobs WHERE workspace_id IN ({','.join('?' * len(p.caps))})"
    args: list = _member_workspaces(p)
    if pool:
        sql += " AND pool_id = ?"
        args.append(load_pool(conn, p, pool)["id"])
    rows = conn.execute(sql + " ORDER BY submitted_at DESC, rowid DESC LIMIT ?", (*args, limit)).fetchall()
    return [job_json(r, _pool_names(conn, p.tenant_id), workspace_slugs(conn, p.tenant_id)) for r in rows]


@router.post("/jobs", status_code=201)
def submit_job(body: JobIn, p: Principal = Depends(current), conn: sqlite3.Connection = Depends(get_db)) -> dict:
    pool = load_pool(conn, p, body.pool, "jobs.write")
    job_id = new_id("job")
    # The spec is what the agent executes, so it is stored as submitted: the
    # agent validates the fields it reads.
    conn.execute(
        """INSERT INTO jobs (id, tenant_id, workspace_id, pool_id, spec_json, status, submitted_by, submitted_at)
           VALUES (?,?,?,?,?,'queued',?,?)""",
        (job_id, p.tenant_id, pool["workspace_id"], pool["id"], json.dumps(body.spec), p.email, now_iso()),
    )
    audit.record(conn, tenant_id=p.tenant_id, workspace_id=pool["workspace_id"], actor=p.email, action="job.submitted",
                 target=job_id, detail={"pool": body.pool})
    row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
    return job_json(row, _pool_names(conn, p.tenant_id), workspace_slugs(conn, p.tenant_id))


@router.get("/jobs/{job_id}")
def get_job(job_id: str, p: Principal = Depends(current), conn: sqlite3.Connection = Depends(get_db)) -> dict:
    row = conn.execute("SELECT * FROM jobs WHERE id = ? AND tenant_id = ?", (job_id, p.tenant_id)).fetchone()
    if row is None or row["workspace_id"] not in p.caps:
        raise HTTPException(404, "job not found")
    return job_json(row, _pool_names(conn, p.tenant_id), workspace_slugs(conn, p.tenant_id))
