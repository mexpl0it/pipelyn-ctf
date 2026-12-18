"""Pipelyn control plane API."""
from fastapi import FastAPI

from app import db, internal, seed
from app.routes import (agents, audit_log, auth, canvas_sessions, ci, compute, connections, keys, lab, pipelines,
                        preview, public, runs, schedules, status, webhooks, workspaces)


def create_app() -> FastAPI:
    app = FastAPI(title="Pipelyn API", docs_url=None, redoc_url=None, openapi_url=None)

    @app.get("/api/health")
    def health() -> dict:
        return {"ok": True}

    for module in (auth, workspaces, connections, preview, pipelines, schedules, runs, keys, webhooks, audit_log, status,
                   ci, lab, public, compute, agents, canvas_sessions, internal):
        app.include_router(module.router)
    return app


def bootstrap() -> None:
    """Create the schema and seed an empty database. Safe to run from several processes."""
    conn = db.connect()
    try:
        db.init(conn)
        seed.seed_if_empty(conn)
    finally:
        conn.close()


app = create_app()
