"""Five-field cron expressions: minute hour day-of-month month day-of-week.

Supports `*`, numbers, ranges `a-b`, lists `a,b` and steps `*/n`, `a-b/n`,
`a/n`. Day of week 0 and 7 are both Sunday. When both day fields are
restricted, a time matches if either one matches (classic cron behaviour).
"""
from datetime import datetime

__version__ = "0.3.1"
__all__ = ["validate", "matches"]

_FIELDS = (
    ("minute", 0, 59),
    ("hour", 0, 23),
    ("day of month", 1, 31),
    ("month", 1, 12),
    ("day of week", 0, 7),
)


def _number(text: str) -> int:
    if not text.isdigit():
        raise ValueError(text)
    return int(text)


def _parse_field(text: str, lo: int, hi: int) -> list[tuple[int, int, int]]:
    """A field as (start, end, step) ranges."""
    ranges = []
    for part in text.split(","):
        base, slash, step_text = part.partition("/")
        step = _number(step_text) if slash else 1
        if base == "*":
            start, end = lo, hi
        elif "-" in base:
            a, _, b = base.partition("-")
            start, end = _number(a), _number(b)
        else:
            start = _number(base)
            end = hi if slash else start
        if not (lo <= start <= end <= hi):
            raise ValueError(part)
        ranges.append((start, end, step))
    return ranges


def _parse(expr: str) -> list[list[tuple[int, int, int]]]:
    fields = expr.split()
    if len(fields) != 5:
        raise ValueError(f"expected 5 fields, got {len(fields)}")
    parsed = []
    for text, (name, lo, hi) in zip(fields, _FIELDS):
        try:
            parsed.append(_parse_field(text, lo, hi))
        except ValueError:
            raise ValueError(f"invalid {name} field: {text!r}") from None
    return parsed


def validate(expr: str) -> None:
    """Raise ValueError if `expr` is not a valid five-field cron expression."""
    _parse(expr)


def _hit(ranges: list[tuple[int, int, int]], value: int) -> bool:
    return any(start <= value <= end and (value - start) % step == 0 for start, end, step in ranges)


def matches(expr: str, dt: datetime) -> bool:
    """True if `dt` (minute precision) is a time `expr` fires at."""
    minute, hour, dom, month, dow = _parse(expr)
    weekday = dt.isoweekday() % 7  # Sunday is 0
    day_of_week = _hit(dow, weekday) or (weekday == 0 and _hit(dow, 7))
    day_of_month = _hit(dom, dt.day)
    dom_any, dow_any = expr.split()[2] == "*", expr.split()[4] == "*"
    if dom_any or dow_any:
        day = day_of_month and day_of_week
    else:
        day = day_of_month or day_of_week
    return _hit(minute, dt.minute) and _hit(hour, dt.hour) and _hit(month, dt.month) and day
