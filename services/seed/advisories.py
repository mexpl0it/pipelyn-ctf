"""The scanner's advisory database (filled in with challenge 1)."""
from datetime import datetime


def build(now: datetime) -> dict:
    return {"updated": now.isoformat().replace("+00:00", "Z"), "advisories": []}
