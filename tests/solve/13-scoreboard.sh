#!/bin/bash
# The scoreboard: CTFd on port 8000 accepts this instance's flags with the
# spec's points, hint costs and unlock order. A fresh player registers and
# solves everything in order; the total is 2,750.
. "$(dirname "$0")/../lib.sh"
CTFD=${CTFD:-http://proxy:8000}

# The player's run prints one line per check: description <TAB> got <TAB> want.
results=$(python3 - "$CTFD" <<'PY'
import json, os, re, secrets, sys
import httpx

base = sys.argv[1]
env = os.environ
FLAGS = {
    "Welcome": env["FLAG_00"], "Silent Scanner": env["FLAG_01"], "Key with a Memory": env["FLAG_02"],
    "Behind the basePath": env["FLAG_03"], "Wrong Schedule": env["FLAG_04"], "Redirected": env["FLAG_05"],
    "Relay Backdoor": env["FLAG_06"], "Six Addresses": env["FLAG_07"], "One Registry": env["FLAG_08"],
    "Tailored Spec": env["FLAG_09"], "The Customer's Folder": env["FLAG_10"], "Ghost in the Pool": env["FLAG_11"],
    "Payday": env["FLAG_FINAL"],
}
ORDER = ["Welcome", "Silent Scanner", "Key with a Memory", "Behind the basePath", "Wrong Schedule", "Redirected",
         "Relay Backdoor", "Six Addresses", "One Registry", "Tailored Spec", "The Customer's Folder",
         "Ghost in the Pool", "Payday"]


def check(desc, got, want):
    print(f"{desc}\t{got}\t{want}")


c = httpx.Client(base_url=base, follow_redirects=True, timeout=30)
check("CTFd answers on port 8000", c.get("/").status_code, 200)
page = c.get("/register").text
nonce = re.search(r'name="nonce"[^>]*value="([^"]+)"', page) or re.search(r'value="([^"]+)"[^>]*name="nonce"', page)
name = "player-" + secrets.token_hex(4)
c.post("/register", data={"name": name, "email": f"{name}@players.lab", "password": secrets.token_hex(8),
                          "nonce": nonce.group(1) if nonce else ""})
me = c.get("/api/v1/users/me")
check("a player registers and is signed in", me.status_code, 200)
csrf = re.search(r"'csrfNonce': \"([^\"]+)\"", c.get("/challenges").text).group(1)


def open_challenges():
    data = c.get("/api/v1/challenges").json()["data"]
    return {ch["name"]: ch for ch in data if ch.get("type") != "hidden" and ch["name"] != "???"}


def attempt(cid, flag):
    r = c.post("/api/v1/challenges/attempt", json={"challenge_id": cid, "submission": flag},
               headers={"CSRF-Token": csrf})
    return r.json()["data"]["status"]


def hints(cid):
    return c.get(f"/api/v1/challenges/{cid}").json()["data"]["hints"]


def hint_costs(cid):
    return [h["cost"] for h in hints(cid)]


# The board: the theme header carries the story order and, for each locked tile, the challenge
# that opens it (CTFd's core theme would put the locked tiles first and Welcome last).
board = c.get("/challenges").text
check("the board has Pipelyn's theme", 'id="pipelyn-theme"' in board, True)
check("the board sorts challenges with the theme's hook", "window.BETA_sortChallenges" in board, True)
cfg = re.search(r'<script id="pipelyn-board" type="application/json">(.*?)</script>', board, re.S)
cfg = json.loads(cfg.group(1)) if cfg else {"order": [], "locked": {}}
check("the board's order is the story order", cfg["order"], ORDER)
hidden = [ch["id"] for ch in c.get("/api/v1/challenges").json()["data"] if ch.get("type") == "hidden"]
check("every locked tile names the challenge that opens it", sorted(cfg["locked"].get(str(i), "?") for i in hidden),
      sorted(["Behind the basePath", "Wrong Schedule", "Redirected", "Key with a Memory", "One Registry",
              "Tailored Spec", "Tailored Spec", "Tailored Spec"]))

opened = open_challenges()
check("at the start Welcome and challenges 1-4 are open", ",".join(sorted(opened)),
      "Behind the basePath,Key with a Memory,Silent Scanner,Welcome,Wrong Schedule")
check("Welcome is worth 50", opened["Welcome"]["value"], 50)
check("an Easy challenge is worth 100", opened["Silent Scanner"]["value"], 100)
check("Silent Scanner has hints at 10, 25 and 50",
      hint_costs(opened["Silent Scanner"]["id"]), [10, 25, 50])
check("Welcome has no hints", hint_costs(opened["Welcome"]["id"]), [])
check("a wrong flag is refused", attempt(opened["Silent Scanner"]["id"], "PIPE{nope_00000000}"), "incorrect")
check("another challenge's flag is refused", attempt(opened["Silent Scanner"]["id"], FLAGS["Key with a Memory"]),
      "incorrect")

for title in ORDER:
    opened = open_challenges()
    if title not in opened:
        check(f"{title} is open when its turn comes", "locked", "open")
        continue
    if title == "Tailored Spec":
        check("a Hard challenge is worth 300 with hints at 30, 75 and 150",
              [opened[title]["value"], hint_costs(opened[title]["id"])], [300, [30, 75, 150]])
    if title == "Payday":
        check("Payday is worth 500, without hints",
              [opened[title]["value"], hint_costs(opened[title]["id"])], [500, []])
    check(f"the flag of {title} is accepted", attempt(opened[title]["id"], FLAGS[title]), "correct")
    if title == "Behind the basePath":
        check("solving challenge 3 opens Redirected", "Redirected" in open_challenges(), True)

me = c.get("/api/v1/users/me").json()["data"]
check("all 13 challenges solved: 2,750 points", me["score"], 2750)

# Walkthroughs: every challenge but Welcome has a button to one (tests/solve/15-walkthroughs.sh plays them).
walk = cfg.get("walkthroughs", {})
check("every challenge but Welcome has a walkthrough", sorted(walk.values()), sorted(set(ORDER) - {"Welcome"}))
check("the board knows them by challenge", all(open_challenges()[name]["id"] == int(cid) for cid, name in walk.items()), True)
scoreboard = httpx.get(f"{base}/scoreboard", timeout=30).text
check("the scoreboard counts walkthroughs per player", "pipelynWalkthroughColumn" in scoreboard, True)
writeups = httpx.get(f"http://proxy:8001/01-silent-scanner.html", timeout=30)
check("the writeup site is up with the lab", [writeups.status_code, "Silent Scanner" in writeups.text], [200, True])
PY
)
while IFS=$'\t' read -r desc got want; do
	[ -n "$desc" ] && check_eq "$got" "$want" "$desc"
done <<<"$results"
[ -n "$results" ] || _bad "the scoreboard run printed results" "no output"

summary
