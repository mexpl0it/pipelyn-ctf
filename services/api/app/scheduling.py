"""Which schedules are due. Used by the internal scheduler tick."""
import logging
import sqlite3
from datetime import datetime

import pipelyn_cron

from app.clock import iso

log = logging.getLogger("pipelyn.scheduling")


def due_schedules(conn: sqlite3.Connection, minute: datetime) -> list[sqlite3.Row]:
    """Active schedules whose cron fires at `minute` and that have not run in it yet."""
    start = iso(minute.replace(second=0, microsecond=0))
    rows = conn.execute(
        "SELECT * FROM schedules WHERE status = 'active' AND (last_run_at IS NULL OR last_run_at < ?) ORDER BY created_at",
        (start,),
    ).fetchall()
    due = []
    for row in rows:
        try:
            if pipelyn_cron.matches(row["cron"], minute):
                due.append(row)
        except Exception as exc:  # one broken expression must not stop the others
            log.warning("schedule %s: cannot evaluate cron %r: %r", row["id"], row["cron"], exc)
    return due
