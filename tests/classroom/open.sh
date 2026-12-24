#!/bin/bash
# An open scoreboard (INSTRUCTORS.md, An open scoreboard), from three players: they
# make their own teams, download their team's file, and a flag counts only for
# the team it belongs to. tests/classroom/scoreboard.sh runs this when the
# scoreboard's settings say CLASS_OPEN=1.
. "$(dirname "$0")/../lib.sh"
CTFD=${CTFD:-http://proxy:8000}

results=$(python3 - "$CTFD" <<'PY'
import os, re, secrets, sys, time
import httpx

base = sys.argv[1]
env = os.environ


def check(desc, got, want):
    print(f"{desc}\t{got}\t{want}")


for _ in range(120):
    try:
        if httpx.get(base + "/", timeout=5).status_code == 200:
            break
    except httpx.HTTPError:
        pass
    time.sleep(1)


def nonce(html):
    m = re.search(r'name="nonce"[^>]*value="([^"]+)"', html) or re.search(r'value="([^"]+)"[^>]*name="nonce"', html)
    return m.group(1) if m else ""


def player(prefix):
    c = httpx.Client(base_url=base, follow_redirects=True, timeout=30)
    name = f"{prefix}-{secrets.token_hex(3)}"
    c.post("/register", data={"name": name, "email": f"{name}@players.lab", "password": secrets.token_hex(8),
                              "nonce": nonce(c.get("/register").text)})
    return c


def team_of(c):
    team_id = c.get("/api/v1/users/me").json()["data"].get("team_id")
    return c.get(f"/api/v1/teams/{team_id}").json()["data"]["name"] if team_id else None


def make_team(c, name, password):
    c.post("/teams/new", data={"name": name, "password": password, "nonce": nonce(c.get("/teams/new").text)})
    return team_of(c)


def join(c, team, password):
    c.post("/teams/join", data={"name": team, "password": password, "nonce": nonce(c.get("/teams/join").text)})
    return team_of(c)


def settings(text):
    return dict(line.split("=", 1) for line in text.splitlines() if line and not line.startswith("#"))


def csrf(c):
    return re.search(r"'csrfNonce': \"([^\"]+)\"", c.get("/challenges").text).group(1)


def attempt(c, cid, flag):
    r = c.post("/api/v1/challenges/attempt", json={"challenge_id": cid, "submission": flag},
               headers={"CSRF-Token": csrf(c)})
    return r.json()["data"]["status"]


home = httpx.get(base + "/", timeout=30)
check("the open scoreboard tells players to make a team and download its file",
      "open scoreboard" in home.text and "/pipelyn/team-file" in home.text, True)
check("it has no teams of its own", httpx.get(base + "/api/v1/teams", timeout=30).json().get("data"), [])
anon = httpx.get(base + "/pipelyn/team-file", timeout=30, follow_redirects=True)
check("a team file needs a signed-in player", anon.url.path, "/login")

a = player("a")
r = a.get("/pipelyn/team-file")
check("a player without a team is sent to make or join one", (r.url.path, "FLAG_" in r.text), ("/team", False))
check("a player makes a team", make_team(a, "Rode Duivels!", "kettle-oak-1234"), "Rode Duivels!")
story = a.get("/challenges")
check("with a team, the challenges begin with the story", story.url.path, "/pipelyn/story")
a.post("/pipelyn/story", data={"nonce": nonce(story.text)})
start = a.get("/").text
check("then the start page's current step is the team's file, with its make join line",
      ['data-step="flags" data-state="current"' in start, "make join TEAM=pipelyn-Rode-Duivels.env" in start],
      [True, True])
r = a.get("/pipelyn/team-file")
check("and downloads its file", (r.status_code, r.headers.get("content-disposition")),
      (200, 'attachment; filename="pipelyn-Rode-Duivels.env"'))
fa = settings(r.text)
check("the file names the team and this scoreboard", (fa.get("CLASS_TEAM"), fa.get("CLASS_SCOREBOARD")),
      ("Rode-Duivels", env["CLASS_URL"]))
check("it holds a flag for every challenge", len([k for k in fa if k.startswith("FLAG_")]), 13)

b = player("b")
check("another player makes another team", make_team(b, "Zx", "maple-tide-4321"), "Zx")
fb = settings(b.get("/pipelyn/team-file").text)
check("whose flags are its own", fa["FLAG_01"] != fb.get("FLAG_01") and fb.get("FLAG_01", "").startswith("PIPE{"), True)
c = player("c")
check("a player joins a team with the password its maker gave", join(c, "Rode Duivels!", "kettle-oak-1234"), "Rode Duivels!")
check("and gets the same file", settings(c.get("/pipelyn/team-file").text), fa)

chals = {ch["name"]: ch["id"] for ch in a.get("/api/v1/challenges").json()["data"]}
check("a team's own flag is accepted", attempt(a, chals["Welcome"], fa["FLAG_00"]), "correct")
check("another team's flag is refused", attempt(b, chals["Silent Scanner"], fa["FLAG_01"]), "incorrect")
check("that team's own flag is accepted", attempt(b, chals["Silent Scanner"], fb["FLAG_01"]), "correct")
check("a made-up flag of the right shape is refused", attempt(c, chals["Silent Scanner"], "PIPE{silent_scanner_00000000}"),
      "incorrect")
PY
)
while IFS=$'\t' read -r desc got want; do
	[ -n "$desc" ] && check_eq "$got" "$want" "$desc"
done <<<"$results"
[ -n "$results" ] || _bad "the open scoreboard run printed results" "no output"

summary
