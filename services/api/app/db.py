"""SQLite access. One connection per request; the schema lives in schema.sql."""
import sqlite3
from collections.abc import Iterator
from pathlib import Path

from app.config import settings

SCHEMA = (Path(__file__).parent / "schema.sql").read_text()


def connect(path: str | None = None) -> sqlite3.Connection:
    conn = sqlite3.connect(path or settings.db_path, timeout=5, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=5000")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)


def reset(conn: sqlite3.Connection) -> None:
    conn.execute("PRAGMA foreign_keys=OFF")
    tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
    for table in tables:
        conn.execute(f'DROP TABLE IF EXISTS "{table}"')
    conn.commit()
    conn.execute("PRAGMA foreign_keys=ON")
    init(conn)


def get_db() -> Iterator[sqlite3.Connection]:
    """FastAPI dependency: commit when the request succeeds, roll back otherwise."""
    conn = connect()
    try:
        yield conn
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()
