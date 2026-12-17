"""Time helpers. Timestamps are ISO 8601 UTC strings with second precision."""
from datetime import datetime, timedelta, timezone


def now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def now_iso() -> str:
    return iso(now())


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def days_ago(days: float, at_hour: int | None = None) -> str:
    dt = now() - timedelta(days=days)
    if at_hour is not None:
        dt = dt.replace(hour=at_hour, minute=0, second=0)
    return iso(dt)
