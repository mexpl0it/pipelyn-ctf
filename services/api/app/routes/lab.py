"""Lab helpers for the CTF player: clock, who am I, a one-click sign-in as the
player, and a reset to the seed."""
import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Response

from app import db, seed
from app.routes.auth import start_session
from app.clock import now_iso
from app.db import get_db
from app.security.principal import Principal, current

router = APIRouter(prefix="/api/v1/lab", tags=["lab"])


@router.get("")
def lab_info(p: Principal = Depends(current)) -> dict:
    return {"now": now_iso(), "user": {"email": p.email, "name": p.name}, "auth": p.kind}


PLAYER = "mila@hoppa.ctf"


@router.post("/player-session")
def player_session(response: Response, conn: sqlite3.Connection = Depends(get_db)) -> dict:
    """Sign in as the lab's player (the login page's "Sign in as Mila" button)."""
    user = conn.execute("SELECT * FROM users WHERE email = ? AND active = 1", (PLAYER,)).fetchone()
    if user is None:
        raise HTTPException(404, "the player account does not exist; reset the lab")
    return start_session(conn, response, user, detail={"via": "lab sign-in button"})


@router.post("/reset")
def lab_reset(p: Principal = Depends(current), conn: sqlite3.Connection = Depends(get_db)) -> dict:
    conn.commit()
    db.reset(conn)
    seed.seed(conn)
    return {"reset": True, "at": now_iso()}
