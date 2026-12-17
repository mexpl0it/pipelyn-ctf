"""Lab helpers for the CTF player: clock, who am I, and a reset to the seed."""
import sqlite3

from fastapi import APIRouter, Depends

from app import db, seed
from app.clock import now_iso
from app.db import get_db
from app.security.principal import Principal, current

router = APIRouter(prefix="/api/v1/lab", tags=["lab"])


@router.get("")
def lab_info(p: Principal = Depends(current)) -> dict:
    return {"now": now_iso(), "user": {"email": p.email, "name": p.name}, "auth": p.kind}


@router.post("/reset")
def lab_reset(p: Principal = Depends(current), conn: sqlite3.Connection = Depends(get_db)) -> dict:
    conn.commit()
    db.reset(conn)
    seed.seed(conn)
    return {"reset": True, "at": now_iso()}
