"""Lab actor: Ravi, an HR analyst, checks payroll on the HR server's canvas.

Every ANALYST_SECONDS it signs in to Pipelyn as Ravi, opens a canvas session on
pool hr-onprem and sends one edit, exactly as the web app does.
"""
import logging
import os
import time

import httpx

API = os.environ.get("API_URL", "http://api-control:8000")
EVERY = float(os.environ.get("ANALYST_SECONDS", "60"))
EMAIL = "ravi@hoppa.ctf"

logging.basicConfig(level=logging.INFO, format="%(asctime)s analyst %(levelname)s %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
log = logging.getLogger("analyst")


def edit_sql() -> str:
    return (
        f"-- month-close payroll check, approved under {os.environ['FLAG_11']}\n"
        "SELECT department, COUNT(*) AS people, SUM(gross_eur) AS payroll\n"
        "FROM salaries_2026\n"
        "WHERE month = '2026-12'\n"
        "GROUP BY department\n"
        "ORDER BY payroll DESC"
    )


class Ravi:
    """Signed in once; signs in again when the session is gone (e.g. after a lab reset)."""

    def __init__(self, client: httpx.Client):
        self.client = client
        self.auth: dict = {}

    def post(self, path: str, body: dict) -> httpx.Response:
        response = self.client.post(f"{API}{path}", json=body, headers=self.auth)
        if response.status_code == 401:
            login = self.client.post(f"{API}/api/v1/auth/login",
                                     json={"email": EMAIL, "password": os.environ["STAFF_PASSWORD"]})
            login.raise_for_status()
            self.auth = {"Authorization": f"Bearer {login.json()['token']}"}
            response = self.client.post(f"{API}{path}", json=body, headers=self.auth)
        response.raise_for_status()
        return response

    def work(self) -> str:
        sid = self.post("/api/v1/workspaces/hr/canvas/sessions", {"pool": "hr-onprem"}).json()["id"]
        self.post(f"/api/v1/workspaces/hr/canvas/sessions/{sid}/edits", {"sql": edit_sql()})
        return sid


def main() -> None:
    log.info("working on the HR canvas every %.0f s via %s", EVERY, API)
    with httpx.Client(timeout=10) as client:
        ravi = Ravi(client)
        while True:
            try:
                log.info("canvas session %s", ravi.work())
                time.sleep(EVERY)
            except httpx.HTTPError as exc:
                log.warning("canvas session failed, retrying in 5 s: %s", exc)
                time.sleep(5)


if __name__ == "__main__":
    main()
