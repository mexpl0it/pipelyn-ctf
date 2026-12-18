"""Pipelyn engine: performs connector reads for the control plane and agents.

Runs inside the cell; the API calls it with the connection's config and secret.
"""
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from engine.connectors import delta, rest, sftp
from engine.errors import ConnectorError

app = FastAPI(title="Pipelyn engine", docs_url=None, redoc_url=None, openapi_url=None)

# Each reader takes (config, secret, locator, limit). Files are read whole and
# the preview takes the first rows; REST stops paging once it has `limit` rows.
READERS = {"sftp": sftp.read, "delta": delta.read, "rest": rest.read}


class Connection(BaseModel):
    type: str
    config: dict = {}
    secret: str | None = None


class PreviewIn(BaseModel):
    connection: Connection
    locator: str = Field(min_length=1, max_length=512)
    limit: int = Field(20, ge=1, le=1000)


@app.get("/health")
def health() -> dict:
    return {"ok": True}


@app.post("/v1/preview")
def preview(body: PreviewIn) -> dict:
    reader = READERS.get(body.connection.type)
    if reader is None:
        raise HTTPException(400, f"preview is not supported for {body.connection.type} connections")
    try:
        table = reader(body.connection.config, body.connection.secret, body.locator, body.limit)
    except ConnectorError as exc:
        raise HTTPException(400, str(exc)) from None
    return table.preview(body.limit)
