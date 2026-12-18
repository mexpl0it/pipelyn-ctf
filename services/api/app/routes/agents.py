"""The agent API on the relay: enrollment, jobs, secrets and canvas sessions.

Agents run in customer networks and only ever connect out to the relay. Every
route except enrollment needs a signed request (app.agent_auth).
"""
import hashlib
import json
import sqlite3
from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app import audit
from app.agent_auth import Agent, agent_id_for, current_agent, decode_public_key
from app.clock import iso, now, now_iso
from app.db import get_db

router = APIRouter(prefix="/relay/v1", tags=["agents"])

SESSION_WINDOW = timedelta(hours=1)


class EnrollIn(BaseModel):
    token: str
    public_key: str
    name: str = Field(min_length=1, max_length=64)
    version: str = Field(default="", max_length=32)


class ResultIn(BaseModel):
    status: Literal["done", "failed"]
    result: dict = {}


def _agent_job(conn: sqlite3.Connection, agent: Agent, job_id: str) -> sqlite3.Row:
    """The job if this agent holds its lease; 409 otherwise."""
    job = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
    if job is None or job["agent_id"] != agent.id or job["pool_id"] != agent.pool_id or job["status"] != "leased":
        raise HTTPException(409, "job is not leased by this agent")
    return job


@router.post("/agents/enroll", status_code=201)
def enroll(body: EnrollIn, conn: sqlite3.Connection = Depends(get_db)) -> dict:
    token = conn.execute(
        """SELECT t.*, p.tenant_id, p.workspace_id, p.name AS pool_name FROM enrollment_tokens t
           JOIN pools p ON p.id = t.pool_id WHERE t.token_hash = ?""",
        (hashlib.sha256(body.token.encode()).hexdigest(),),
    ).fetchone()
    if token is None or token["used_at"] or token["expires_at"] < now_iso():
        raise HTTPException(401, "enrollment token is invalid, expired or already used")
    try:
        public_key = decode_public_key(body.public_key)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    agent_id = agent_id_for(public_key)
    if conn.execute("SELECT 1 FROM agents WHERE id = ?", (agent_id,)).fetchone():
        raise HTTPException(409, "this key is already enrolled")
    conn.execute("UPDATE enrollment_tokens SET used_at = ? WHERE id = ?", (now_iso(), token["id"]))
    conn.execute(
        "INSERT INTO agents (id, tenant_id, pool_id, name, public_key, version, enrolled_at) VALUES (?,?,?,?,?,?,?)",
        (agent_id, token["tenant_id"], token["pool_id"], body.name, body.public_key, body.version, now_iso()),
    )
    audit.record(conn, tenant_id=token["tenant_id"], workspace_id=token["workspace_id"], actor=f"agent:{body.name}",
                 action="agent.enrolled", target=agent_id, detail={"pool": token["pool_name"]})
    return {"agent_id": agent_id, "name": body.name, "pool": token["pool_name"]}


@router.get("/agent")
def whoami(agent: Agent = Depends(current_agent)) -> dict:
    return {"agent_id": agent.id, "name": agent.name, "pool": agent.pool_name}


@router.get("/jobs")
def queued_jobs(agent: Agent = Depends(current_agent), conn: sqlite3.Connection = Depends(get_db)) -> list[dict]:
    rows = conn.execute(
        "SELECT id, submitted_at FROM jobs WHERE pool_id = ? AND status = 'queued' ORDER BY submitted_at, rowid",
        (agent.pool_id,),
    ).fetchall()
    return [{"id": r["id"], "submitted_at": r["submitted_at"]} for r in rows]


@router.post("/jobs/{job_id}/lease")
def lease_job(job_id: str, agent: Agent = Depends(current_agent), conn: sqlite3.Connection = Depends(get_db)) -> dict:
    job = conn.execute("SELECT * FROM jobs WHERE id = ? AND pool_id = ?", (job_id, agent.pool_id)).fetchone()
    if job is None:
        raise HTTPException(404, "no such job in this agent's pool")
    leased = conn.execute(
        "UPDATE jobs SET status = 'leased', agent_id = ?, leased_at = ? WHERE id = ? AND status = 'queued'",
        (agent.id, now_iso(), job_id),
    ).rowcount
    if not leased:
        raise HTTPException(409, "job is already leased")
    return {"id": job["id"], "pool": agent.pool_name, "spec": json.loads(job["spec_json"]), "submitted_at": job["submitted_at"]}


@router.get("/jobs/{job_id}/secrets")
def job_secrets(job_id: str, agent: Agent = Depends(current_agent), conn: sqlite3.Connection = Depends(get_db)) -> dict:
    job = _agent_job(conn, agent, job_id)
    spec = json.loads(job["spec_json"])
    refs = [r for r in spec.get("secretRefs", []) if isinstance(r, str)]
    sink = spec.get("sink")
    if isinstance(sink, dict) and isinstance(sink.get("secretRef"), str):
        refs.append(sink["secretRef"])
    # Only Admins can submit jobs, and an Admin may use every connection its
    # workspace can see; the job gets the ones it names.
    rows = conn.execute(
        """SELECT name, secret FROM connections
           WHERE tenant_id = :tenant AND secret IS NOT NULL
             AND (workspace_id = :ws OR EXISTS (SELECT 1 FROM json_each(shared_with_json) WHERE value = :ws))""",
        {"tenant": job["tenant_id"], "ws": job["workspace_id"]},
    ).fetchall()
    visible = {r["name"]: r["secret"] for r in rows}
    return {
        "job": job_id,
        "secrets": {name: visible[name] for name in refs if name in visible},
        "missing": [name for name in refs if name not in visible],
    }


@router.post("/jobs/{job_id}/result")
def job_result(job_id: str, body: ResultIn, agent: Agent = Depends(current_agent),
               conn: sqlite3.Connection = Depends(get_db)) -> dict:
    job = _agent_job(conn, agent, job_id)
    conn.execute(
        "UPDATE jobs SET status = ?, finished_at = ?, result_json = ? WHERE id = ?",
        (body.status, now_iso(), json.dumps(body.result), job_id),
    )
    audit.record(conn, tenant_id=job["tenant_id"], workspace_id=job["workspace_id"], actor=f"agent:{agent.name}",
                 action=f"job.{body.status}", target=job_id)
    return {"id": job_id, "status": body.status}


@router.get("/sessions")
def open_sessions(agent: Agent = Depends(current_agent), conn: sqlite3.Connection = Depends(get_db)) -> list[dict]:
    rows = conn.execute(
        "SELECT id, opened_at FROM canvas_sessions WHERE pool_id = ? AND opened_at >= ? ORDER BY opened_at DESC",
        (agent.pool_id, iso(now() - SESSION_WINDOW)),
    ).fetchall()
    return [{"id": r["id"], "opened_at": r["opened_at"]} for r in rows]


@router.get("/sessions/{session_id}/edits")
def session_edits(session_id: str, after: int = 0, agent: Agent = Depends(current_agent),
                  conn: sqlite3.Connection = Depends(get_db)) -> dict:
    session = conn.execute("SELECT * FROM canvas_sessions WHERE id = ?", (session_id,)).fetchone()
    if session is None:
        raise HTTPException(404, "no such canvas session")
    # Session ids are random, and an agent only learns the ids of its own pool
    # from GET /sessions, so the tenant check keeps other customers out.
    if session["tenant_id"] != agent.tenant_id:
        raise HTTPException(403, "session belongs to another tenant")
    rows = conn.execute(
        "SELECT id, sql, at FROM canvas_edits WHERE session_id = ? AND id > ? ORDER BY id", (session_id, after)
    ).fetchall()
    return {"session": session_id, "edits": [{"id": r["id"], "sql": r["sql"], "at": r["at"]} for r in rows]}
