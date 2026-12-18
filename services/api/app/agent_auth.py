"""Signed agent requests.

An agent holds an Ed25519 key pair; its id is derived from the public key. Every
request to the relay's agent API carries three headers:

    X-Agent-Id         agt_<first 12 hex of sha256(raw public key)>
    X-Agent-Timestamp  unix seconds, at most 5 minutes off the relay's clock
    X-Agent-Signature  base64 Ed25519 signature over
                       METHOD \\n PATH[?QUERY] \\n TIMESTAMP \\n sha256-hex(body)
"""
import base64
import binascii
import hashlib
import sqlite3
import time
from dataclasses import dataclass

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from fastapi import Depends, HTTPException, Request

from app.clock import now_iso
from app.db import get_db

MAX_SKEW_SECONDS = 300


def agent_id_for(public_key: bytes) -> str:
    return "agt_" + hashlib.sha256(public_key).hexdigest()[:12]


def signed_message(method: str, path: str, timestamp: str, body: bytes) -> bytes:
    return f"{method.upper()}\n{path}\n{timestamp}\n{hashlib.sha256(body).hexdigest()}".encode()


def decode_public_key(b64: str) -> bytes:
    """Raw 32-byte Ed25519 public key from base64; ValueError if it is not one."""
    try:
        raw = base64.b64decode(b64, validate=True)
        Ed25519PublicKey.from_public_bytes(raw)
    except (binascii.Error, ValueError) as exc:
        raise ValueError("public_key must be a base64 raw Ed25519 public key") from exc
    return raw


def public_key_from_seed(seed: bytes) -> bytes:
    """Raw public key of the key pair whose private key is `seed` (32 bytes)."""
    return Ed25519PrivateKey.from_private_bytes(seed).public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)


@dataclass(frozen=True)
class Agent:
    id: str
    name: str
    tenant_id: str
    pool_id: str
    pool_name: str
    workspace_id: str


def _refuse(reason: str) -> HTTPException:
    return HTTPException(401, reason)


async def current_agent(request: Request, conn: sqlite3.Connection = Depends(get_db)) -> Agent:
    agent_id = request.headers.get("x-agent-id", "")
    timestamp = request.headers.get("x-agent-timestamp", "")
    signature = request.headers.get("x-agent-signature", "")
    if not (agent_id and timestamp and signature):
        raise _refuse("signed agent request required (X-Agent-Id, X-Agent-Timestamp, X-Agent-Signature)")
    row = conn.execute(
        """SELECT a.*, p.name AS pool_name, p.workspace_id FROM agents a JOIN pools p ON p.id = a.pool_id
           WHERE a.id = ?""",
        (agent_id,),
    ).fetchone()
    if row is None:
        raise _refuse("unknown agent")
    if not timestamp.isdigit() or abs(time.time() - int(timestamp)) > MAX_SKEW_SECONDS:
        raise _refuse("request timestamp is more than 5 minutes off; check the agent's clock")
    path = request.url.path + (f"?{request.url.query}" if request.url.query else "")
    message = signed_message(request.method, path, timestamp, await request.body())
    try:
        key = Ed25519PublicKey.from_public_bytes(base64.b64decode(row["public_key"]))
        key.verify(base64.b64decode(signature, validate=True), message)
    except (InvalidSignature, binascii.Error, ValueError):
        raise _refuse("bad signature") from None
    conn.execute("UPDATE agents SET last_seen_at = ? WHERE id = ?", (now_iso(), agent_id))
    return Agent(
        id=row["id"], name=row["name"], tenant_id=row["tenant_id"], pool_id=row["pool_id"], pool_name=row["pool_name"],
        workspace_id=row["workspace_id"],
    )
