"""Append-only audit trail."""
import json
import sqlite3

from app.clock import now_iso
from app.ids import new_id


def record(
    conn: sqlite3.Connection,
    *,
    tenant_id: str,
    workspace_id: str | None,
    actor: str,
    action: str,
    target: str | None = None,
    detail: dict | None = None,
    at: str | None = None,
) -> None:
    conn.execute(
        "INSERT INTO audit (id, tenant_id, workspace_id, actor, action, target, detail_json, at) VALUES (?,?,?,?,?,?,?,?)",
        (new_id("aud"), tenant_id, workspace_id, actor, action, target, json.dumps(detail or {}), at or now_iso()),
    )
