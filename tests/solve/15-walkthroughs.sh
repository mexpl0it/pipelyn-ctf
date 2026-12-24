#!/bin/bash
# The walkthroughs on the scoreboard: a page that plays a challenge step by step, with every command
# and an example answer. Opening one is free, but the challenge then counts for 0 points; after a
# player's own solve it costs nothing. The scoreboard and the facilitator page show who read what,
# and file names lead to the lab's Files page.
. "$(dirname "$0")/../lib.sh"
CTFD=${CTFD:-http://proxy:8000}

results=$(python3 - "$CTFD" <<'PY'
import html, os, re, secrets, sys
import httpx

base, env = sys.argv[1], os.environ


def check(desc, got, want):
    print(f"{desc}\t{got}\t{want}")


def nonce(page):
    m = re.search(r'name="nonce"[^>]*value="([^"]+)"', page) or re.search(r'value="([^"]+)"[^>]*name="nonce"', page)
    return m.group(1) if m else ""


def client():
    return httpx.Client(base_url=base, follow_redirects=True, timeout=30)


player, name = client(), "walk-" + secrets.token_hex(4)
player.post("/register", data={"name": name, "password": secrets.token_hex(8), "nonce": nonce(player.get("/register").text)})
csrf = re.search(r"'csrfNonce': \"([^\"]+)\"", player.get("/challenges").text).group(1)
api = lambda path, data: player.post(path, json=data, headers={"CSRF-Token": csrf}).json()
score = lambda: player.get("/api/v1/users/me").json()["data"]["score"]
me = player.get("/api/v1/users/me").json()["data"]["id"]
board = player.get("/api/v1/challenges").json()["data"]
ids = {ch["name"]: ch["id"] for ch in board if ch.get("type") != "hidden"}
locked = [ch["id"] for ch in board if ch.get("type") == "hidden"]
scanner, key = ids["Silent Scanner"], ids["Key with a Memory"]
solve = lambda cid, flag: api("/api/v1/challenges/attempt", {"challenge_id": cid, "submission": env[flag]})["data"]["status"]
walk = lambda cid: f"/pipelyn/walkthrough/{cid}"

check("a visitor has to sign in first", client().get(walk(scanner)).url.path, "/login")
check("the walkthrough of a locked challenge stays closed", player.get(walk(locked[0])).status_code, 403)
check("Welcome has none", player.get(walk(ids["Welcome"])).status_code, 404)

# Welcome pays for one hint, which is counted when the walkthrough takes the points back.
solve(ids["Welcome"], "FLAG_00")
hints = player.get(f"/api/v1/challenges/{scanner}").json()["data"]["hints"]
check("a challenge has its three hints", [h["cost"] for h in hints], [10, 25, 50])
api("/api/v1/unlocks", {"target": hints[0]["id"], "type": "hints"})
check("a hint costs points", score(), 40)

ask = player.get(walk(scanner)).text
check("before it opens, the page says the challenge then counts for 0 points",
      ["0 points" in ask, "--cache-dir" in ask], [True, False])
page = html.unescape(player.post(walk(scanner), data={"nonce": nonce(ask)}).text)
check("opening it is free", score(), 40)
steps = re.findall(r'<li class="pl-step[^"]*" id="step-(\d+)"', page)
check("it plays in numbered steps", [len(steps) >= 6, steps], [True, [str(n + 1) for n in range(len(steps))]])
check("with the commands", "docker compose run --rm scanner image --cache-dir /tmp/pipescan registry:5000/cell/api:1.9" in page, True)
check("on the lab's own address", f"PIPELYN=http://{env['LAB_HOST']}:{env['PORT_WEB']}" in page, True)
check("and example answers, up to the flag's", [page.count("Example answer") >= 6, "PIPE{silent_scanner_…}" in page], [True, True])
check("but not this lab's flag", env["FLAG_01"] in page, False)
check("after the flag: why it works, how to detect it and the fix", [f">{t}</h3>" in page for t in ("Why it works", "Detect it", "Fix")],
      [True, True, True])
files = f"http://{env['LAB_HOST']}:{env['PORT_WEB']}/files/services/scanner/pipescan.py#L84-L95"
check("the code in it leads to the lab's Files page", files in page, True)
check("it opens again without asking", "docker compose run" in player.get(walk(scanner)).text, True)

check("the challenge can still be solved", solve(scanner, "FLAG_01"), "correct")
check("for 0 points in all, the hint included: Welcome's 50 are left", score(), 50)
awards = httpx.get(f"{base}/api/v1/users/{me}/awards", timeout=30).json()["data"]
check("the player's record says why", [(a["name"], a["value"]) for a in awards if "Walkthrough" in a["name"]],
      [("Walkthrough: Silent Scanner", -90)])

check("a challenge solved without it counts in full", [solve(key, "FLAG_02"), score()], ["correct", 150])
check("and its walkthrough opens at once afterwards", "month-end-close" in player.get(walk(key)).text, True)
check("at no cost", score(), 150)

read = httpx.get(f"{base}/pipelyn/walkthroughs", timeout=30).json()
check("the scoreboard can show who read what before solving it", read.get(str(me)), ["Silent Scanner"])
text = player.get(f"/api/v1/challenges/{ids['Welcome']}").json()["data"]["description"]
check("a challenge's file names lead to the Files page",
      f"http://{env['LAB_HOST']}:{env['PORT_WEB']}/files/player/generated/notes-mila.md" in text, True)
check("the menu and the start page lead there too", [f'href="http://{env["LAB_HOST"]}:{env["PORT_WEB"]}/files"' in part
      for part in (re.search(r"<nav.*?</nav>", player.get("/").text, re.S).group(0), player.get("/").text.split("</nav>", 1)[1])], [True, True])

admin = client()
admin.post("/login", data={"name": "admin", "password": env["CTFD_ADMIN_PASSWORD"], "nonce": nonce(admin.get("/login").text)})
desk = html.unescape(admin.get("/admin/pipelyn").text)
row = re.search(rf"<tr[^>]*>\s*<td><a [^>]*>{name}</a>.*?</tr>", desk, re.S)
cells = [re.sub(r"<[^>]+>", "", c).strip() for c in re.findall(r"<td[^>]*>(.*?)</td>", row.group(0), re.S)] if row else []
check("the facilitator sees the hint and the walkthrough", cells[5:7], ["1", "1"])
links = dict((n, i) for i, n in re.findall(r'<a href="/pipelyn/walkthrough/(\d+)">([^<]+)</a>', desk))
check("and can read every walkthrough", len(links), 12)
check("Payday's too, without solving anything", "salaries_2026.csv" in admin.get(walk(links.get("Payday", 0))).text, True)
# A walkthrough opened by accident, or for the whole class: the facilitator takes it back.
opened = re.findall(r"<tr data-opened[^>]*>.*?</tr>", desk, re.S)
mine = next((r for r in opened if name in r and "Silent Scanner" in r), "")
check("the facilitator sees which walkthrough a player opened", bool(mine), True)
fields = dict(re.findall(r'<input type="hidden" name="(\w+)" value="([^"]*)"', mine))
undo = "/admin/pipelyn/walkthrough/undo"
check("a player cannot take it back", player.post(undo, data={**fields, "nonce": csrf}).url.path, "/login")
check("and nothing changed", score(), 150)
admin.post(undo, data=fields)
check("Undo gives the player their points back, minus the hint", score(), 240)
check("the scoreboard no longer counts it", str(me) in httpx.get(f"{base}/pipelyn/walkthroughs", timeout=30).json(), False)
check("the award is gone from the record", [a["name"] for a in httpx.get(f"{base}/api/v1/users/{me}/awards", timeout=30).json()["data"]
      if "Walkthrough" in a["name"]], [])
guide = admin.get("/admin/pipelyn/guide")
check("the instructors' guide is on the scoreboard", [guide.status_code, 'id="pick-your-setup"' in guide.text], [200, True])
check("for the facilitator only", player.get("/admin/pipelyn/guide").url.path, "/login")
PY
)
while IFS=$'\t' read -r desc got want; do
	[ -n "$desc" ] && check_eq "$got" "$want" "$desc"
done <<<"$results"
[ -n "$results" ] || _bad "the walkthrough run printed results" "no output"

summary
