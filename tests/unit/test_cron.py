"""Unit checks for the vendored pipelyn-cron package (run inside the tester)."""
import sys
from datetime import datetime, timezone

import pipelyn_cron

passed = failed = 0


def check(desc: str, cond: bool) -> None:
    global passed, failed
    if cond:
        passed += 1
        print(f"  ok    {desc}")
    else:
        failed += 1
        print(f"  FAIL  {desc}")


def raises(exc: type, fn, *args) -> bool:
    try:
        fn(*args)
    except exc:
        return True
    except Exception:
        return False
    return False


def at(y, mo, d, h, mi) -> datetime:
    return datetime(y, mo, d, h, mi, tzinfo=timezone.utc)


check("version is 0.3.1", pipelyn_cron.__version__ == "0.3.1")
check("0 2 * * * matches 02:00", pipelyn_cron.matches("0 2 * * *", at(2026, 12, 17, 2, 0)))
check("0 2 * * * does not match 02:01", not pipelyn_cron.matches("0 2 * * *", at(2026, 12, 17, 2, 1)))
check("*/15 matches :30", pipelyn_cron.matches("*/15 * * * *", at(2026, 12, 17, 9, 30)))
check("*/15 does not match :31", not pipelyn_cron.matches("*/15 * * * *", at(2026, 12, 17, 9, 31)))
check("0 6 * * 1 matches a Monday 06:00", pipelyn_cron.matches("0 6 * * 1", at(2026, 12, 14, 6, 0)))
check("0 6 * * 1 does not match a Tuesday", not pipelyn_cron.matches("0 6 * * 1", at(2026, 12, 15, 6, 0)))
check("lists and ranges: 0 9-17 * * 1-5 matches Wed 12:00", pipelyn_cron.matches("0 9-17 * * 1-5", at(2026, 12, 16, 12, 0)))
check("lists: 5,10 matches :10", pipelyn_cron.matches("5,10 * * * *", at(2026, 12, 16, 12, 10)))
check("day 0 and 7 are both Sunday", pipelyn_cron.matches("0 0 * * 0", at(2026, 12, 20, 0, 0)) and pipelyn_cron.matches("0 0 * * 7", at(2026, 12, 20, 0, 0)))
check("validate rejects minute 61", raises(ValueError, pipelyn_cron.validate, "61 * * * *"))
check("validate rejects four fields", raises(ValueError, pipelyn_cron.validate, "* * * *"))
check("validate rejects words", raises(ValueError, pipelyn_cron.validate, "nope * * * *"))
check("validate accepts 0 2 * * *", not raises(Exception, pipelyn_cron.validate, "0 2 * * *"))
# The known bug of 0.3.1 (fixed in 0.3.3): a zero step passes validation and
# blows up when matched.
check("0.3.1: validate accepts */0", not raises(Exception, pipelyn_cron.validate, "*/0 * * * *"))
check("0.3.1: matching */0 raises ZeroDivisionError", raises(ZeroDivisionError, pipelyn_cron.matches, "*/0 * * * *", at(2026, 12, 16, 12, 0)))

print(f"  -- {passed} passed, {failed} failed")
sys.exit(1 if failed else 0)
