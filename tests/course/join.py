"""A player's first steps on a course's scoreboard: join.py TEAM PASSWORD WELCOME-FLAG."""
import re
import secrets
import sys

import httpx

team, password, flag = sys.argv[1:]
c = httpx.Client(base_url="http://10.66.0.1:8100", follow_redirects=True, timeout=30)


def nonce(path):
    page = c.get(path).text
    return (re.search(r'name="nonce"[^>]*value="([^"]+)"', page) or re.search(r'value="([^"]+)"[^>]*name="nonce"', page))[1]


c.post("/register", data={"name": f"p-{secrets.token_hex(3)}", "password": secrets.token_hex(8), "nonce": nonce("/register")})
c.post("/teams/join", data={"name": team, "password": password, "nonce": nonce("/teams/join")})
c.post("/pipelyn/story", data={"nonce": nonce("/pipelyn/story")})
page = c.get("/challenges")
token = re.search(r"'csrfNonce': \"([^\"]+)\"", page.text)[1]
rows = c.get("/api/v1/challenges").json()["data"]
welcome = next(r["id"] for r in rows if r["name"] == "Welcome")
status = c.post("/api/v1/challenges/attempt", json={"challenge_id": welcome, "submission": flag},
                headers={"CSRF-Token": token}).json()["data"]["status"]
code = c.get("/pipelyn/code")
ok = status == "correct" and code.status_code == 200 and 'class="pl-line' not in code.text
if not ok:
    print("        welcome:", status, "code page:", code.status_code)
sys.exit(not ok)
