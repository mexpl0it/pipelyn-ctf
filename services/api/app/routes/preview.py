"""Canvas preview: the first rows behind a connection, read by the engine."""
import json
import sqlite3

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app import audit, engine_client
from app.db import get_db
from app.routes.connections import _VISIBLE
from app.security.principal import Principal, current, workspace_access

router = APIRouter(prefix="/api/v1/workspaces/{ws}/connections", tags=["canvas"])


class PreviewIn(BaseModel):
    locator: str = Field(min_length=1, max_length=512)
    limit: int = Field(20, ge=1, le=20)


@router.post("/{connection_id}/preview")
def preview(ws: str, connection_id: str, body: PreviewIn, p: Principal = Depends(current),
            conn: sqlite3.Connection = Depends(get_db)) -> dict:
    w = workspace_access(conn, p, ws, "canvas.use")
    row = conn.execute(f"SELECT * FROM ({_VISIBLE}) WHERE id = :id", {"ws": w["id"], "id": connection_id}).fetchone()
    if row is None:
        raise HTTPException(404, "connection not found")
    audit.record(conn, tenant_id=p.tenant_id, workspace_id=w["id"], actor=p.email, action="connection.previewed",
                 target=row["id"], detail={"connection": row["name"], "locator": body.locator})
    try:
        result = engine_client.preview(
            {"type": row["type"], "config": json.loads(row["config_json"]), "secret": row["secret"]},
            body.locator, body.limit,
        )
    except engine_client.EngineError as exc:
        conn.commit()  # keep the audit entry of a failed preview
        raise HTTPException(exc.status, exc.detail) from None
    return {"connection": row["name"], "locator": body.locator, **result}
