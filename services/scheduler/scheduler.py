"""Pipelyn scheduler: asks the API to run the schedules that are due.

Calls the API's internal listener every TICK_SECONDS; the API decides what is
due, so a missed tick only delays runs within the same minute.
"""
import logging
import os
import time

import httpx

API = os.environ.get("API_INTERNAL_URL", "http://api:8081")
TICK_SECONDS = float(os.environ.get("TICK_SECONDS", "10"))

logging.basicConfig(level=logging.INFO, format="%(asctime)s scheduler %(levelname)s %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
log = logging.getLogger("scheduler")


def tick(client: httpx.Client) -> None:
    r = client.post(f"{API}/internal/v1/scheduler/tick")
    r.raise_for_status()
    ran = r.json().get("ran", [])
    if ran:
        log.info("ran %d schedule(s): %s", len(ran), ", ".join(ran))


def main() -> None:
    log.info("ticking %s every %.0f s", API, TICK_SECONDS)
    with httpx.Client(timeout=10) as client:
        while True:
            try:
                tick(client)
            except httpx.HTTPError as exc:
                log.warning("tick failed: %s", exc)
            time.sleep(TICK_SECONDS)


if __name__ == "__main__":
    main()
