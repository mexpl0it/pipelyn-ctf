"""Lookups and JSON shapes shared by the resource routes."""
import json
import sqlite3

from fastapi import HTTPException


def workspace_slugs(conn: sqlite3.Connection, tenant_id: str) -> dict[str, str]:
    return {r["id"]: r["slug"] for r in conn.execute("SELECT id, slug FROM workspaces WHERE tenant_id = ?", (tenant_id,))}


def load_pipeline(conn: sqlite3.Connection, ws: sqlite3.Row, pipeline_id: str) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM pipelines WHERE id = ? AND workspace_id = ?", (pipeline_id, ws["id"])).fetchone()
    if row is None:
        raise HTTPException(404, "pipeline not found")
    return row


def pipeline_json(row: sqlite3.Row, ws_slug: str) -> dict:
    return {
        "id": row["id"],
        "workspace": ws_slug,
        "name": row["name"],
        "description": row["description"],
        "steps": json.loads(row["steps_json"]),
        "created_by": row["created_by"],
        "created_at": row["created_at"],
    }


def schedule_json(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "pipeline_id": row["pipeline_id"],
        "cron": row["cron"],
        "status": row["status"],
        "notes": row["notes"],
        "last_run_at": row["last_run_at"],
        "created_at": row["created_at"],
    }


def run_json(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "pipeline_id": row["pipeline_id"],
        "schedule_id": row["schedule_id"],
        "trigger": row["trigger"],
        "status": row["status"],
        "started_at": row["started_at"],
        "finished_at": row["finished_at"],
        "result": json.loads(row["result_json"]),
    }
