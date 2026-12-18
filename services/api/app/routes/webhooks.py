"""Outgoing webhooks of a workspace."""
import json
import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field

from app import audit, egress
from app.clock import now_iso
from app.db import get_db
from app.ids import new_id
from app.security.principal import Principal, current, workspace_access

router = APIRouter(prefix="/api/v1/workspaces/{ws}/webhooks", tags=["webhooks"])


class WebhookIn(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    url: str = Field(pattern=r"^https?://\S+$", max_length=2048)
    events: list[str] = []


def webhook_json(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "name": row["name"],
        "url": row["url"],
        "events": json.loads(row["events_json"]),
        "created_by": row["created_by"],
        "created_at": row["created_at"],
    }


def load_webhook(conn: sqlite3.Connection, ws: sqlite3.Row, webhook_id: str) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM webhooks WHERE id = ? AND workspace_id = ?", (webhook_id, ws["id"])).fetchone()
    if row is None:
        raise HTTPException(404, "webhook not found")
    return row


@router.get("")
def list_webhooks(ws: str, p: Principal = Depends(current), conn: sqlite3.Connection = Depends(get_db)) -> list[dict]:
    w = workspace_access(conn, p, ws, "pipelines.read")
    return [webhook_json(r) for r in conn.execute("SELECT * FROM webhooks WHERE workspace_id = ? ORDER BY name", (w["id"],))]


@router.post("", status_code=201)
def create_webhook(ws: str, body: WebhookIn, p: Principal = Depends(current), conn: sqlite3.Connection = Depends(get_db)) -> dict:
    w = workspace_access(conn, p, ws, "webhooks.write")
    hid = new_id("whk")
    conn.execute(
        "INSERT INTO webhooks (id, workspace_id, name, url, events_json, created_by, created_at) VALUES (?,?,?,?,?,?,?)",
        (hid, w["id"], body.name, body.url, json.dumps(body.events), p.email, now_iso()),
    )
    audit.record(conn, tenant_id=p.tenant_id, workspace_id=w["id"], actor=p.email, action="webhook.created", target=hid,
                 detail={"name": body.name, "url": body.url})
    return webhook_json(load_webhook(conn, w, hid))


@router.delete("/{webhook_id}", status_code=204)
def delete_webhook(ws: str, webhook_id: str, p: Principal = Depends(current), conn: sqlite3.Connection = Depends(get_db)) -> Response:
    w = workspace_access(conn, p, ws, "webhooks.write")
    row = load_webhook(conn, w, webhook_id)
    conn.execute("DELETE FROM webhooks WHERE id = ?", (row["id"],))
    audit.record(conn, tenant_id=p.tenant_id, workspace_id=w["id"], actor=p.email, action="webhook.deleted", target=row["id"])
    return Response(status_code=204)


@router.post("/{webhook_id}/test")
def test_webhook(ws: str, webhook_id: str, p: Principal = Depends(current), conn: sqlite3.Connection = Depends(get_db)) -> dict:
    """Send a test event and show the status and the first 64 bytes of the answer."""
    w = workspace_access(conn, p, ws, "webhooks.write")
    row = load_webhook(conn, w, webhook_id)
    payload = json.dumps({"event": "webhook.test", "workspace": w["slug"], "webhook": row["name"], "sent_at": now_iso()})
    headers = {"Content-Type": "application/json", "User-Agent": "Pipelyn-Webhooks/1.0", "X-Pipelyn-Event": "webhook.test"}
    try:
        result = egress.deliver(row["url"], payload.encode(), headers)
    except (egress.Refused, egress.DeliveryError) as exc:
        refused = isinstance(exc, egress.Refused)
        audit.record(conn, tenant_id=p.tenant_id, workspace_id=w["id"], actor=p.email, action="webhook.tested",
                     target=row["id"], detail={"url": row["url"], "result": "refused" if refused else "failed"})
        conn.commit()  # keep the audit entry of a failed test
        raise HTTPException(422 if refused else 502, str(exc)) from None
    audit.record(conn, tenant_id=p.tenant_id, workspace_id=w["id"], actor=p.email, action="webhook.tested",
                 target=row["id"], detail={"url": row["url"], "result": result.status})
    return {"status": result.status, "body": result.body_head.decode("utf-8", "replace"), "elapsed_ms": result.elapsed_ms}
