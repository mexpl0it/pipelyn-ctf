#!/bin/bash
# The class scoreboard, from two players: CTFd in teams mode with the class's
# teams, the lab's challenges and walkthroughs, and a flag counts only for the
# team it belongs to. tests/classroom/run.sh starts the class and runs this in
# the tester on the scoreboard's network, with the scoreboard's settings.
[ "${CLASS_OPEN:-}" != 1 ] || exec bash "$(dirname "$0")/open.sh"  # an open scoreboard
. "$(dirname "$0")/../lib.sh"
CTFD=${CTFD:-http://proxy:8000}

results=$(python3 - "$CTFD" <<'PY'
import html, os, re, secrets, socket, sys, time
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
    # Parsing HTML with a regex. And then again, backwards, in case the first crime was not enough.
    m = re.search(r'name="nonce"[^>]*value="([^"]+)"', html) or re.search(r'value="([^"]+)"[^>]*name="nonce"', html)
    return m.group(1) if m else ""


def player(prefix, headers=None):
    c = httpx.Client(base_url=base, follow_redirects=True, timeout=30, headers=headers)
    name = f"{prefix}-{secrets.token_hex(3)}"
    c.post("/register", data={"name": name, "email": f"{name}@players.lab", "password": secrets.token_hex(8),
                              "nonce": nonce(c.get("/register").text)})
    return c


def team_of(c):
    team_id = c.get("/api/v1/users/me").json()["data"].get("team_id")
    return teams_by_id.get(team_id)


def join(c, team, password):
    c.post("/teams/join", data={"name": team, "password": password, "nonce": nonce(c.get("/teams/join").text)})
    return team_of(c)


def csrf(c):
    return re.search(r"'csrfNonce': \"([^\"]+)\"", c.get("/challenges").text).group(1)


def attempt(c, cid, flag):
    r = c.post("/api/v1/challenges/attempt", json={"challenge_id": cid, "submission": flag},
               headers={"CSRF-Token": csrf(c)})
    return r.json()["data"]["status"]


home = httpx.get(base + "/", timeout=30)
check("the class scoreboard answers", home.status_code, 200)
check("its front page tells players to join their team", "join your team" in home.text, True)
teams = httpx.get(base + "/api/v1/teams", timeout=30).json().get("data", [])
teams_by_id = {t["id"]: t["name"] for t in teams}
check("the class's teams are there", sorted(teams_by_id.values()), ["team-01", "team-02"])

a = player("a")
check("a player registers", a.get("/api/v1/users/me").status_code, 200)
check("a player without a team cannot see the challenges", a.get("/challenges").url.path != "/challenges", True)
check("players cannot make teams of their own", a.get("/teams/new").status_code, 403)
check("a wrong team password is refused", join(a, "team-01", "amber-oak-0000"), None)
check("a player joins their team with its password", join(a, "team-01", env["TEAM_01_PASSWORD"]), "team-01")
b = player("b")
check("a player of another team joins theirs", join(b, "team-02", env["TEAM_02_PASSWORD"]), "team-02")

chals = {ch["name"]: ch for ch in a.get("/api/v1/challenges").json()["data"]}
welcome, scanner = chals["Welcome"]["id"], chals["Silent Scanner"]["id"]
hints = b.get(f"/api/v1/challenges/{scanner}").json()["data"]["hints"]
check("the challenges have the lab's hints", [h["cost"] for h in hints], [10, 25, 50])
described = a.get(f"/api/v1/challenges/{welcome}").json()["data"]["description"]
check("the challenges point at the labs' name", "http://pipelyn.lab:8080" in described, True)
check("another team's flag is refused", attempt(a, welcome, env["TEAM_02_FLAG_00"]), "incorrect")
check("the team's own flag is accepted", attempt(a, welcome, env["TEAM_01_FLAG_00"]), "correct")
scan = a.get(f"/api/v1/challenges/{scanner}").json().get("data", {}).get("description", "")
check("a challenge's command is the kit's, with the folder to run it in",
      ["./scanner image --help" in scan, "your kit's folder" in scan, "docker compose" in scan], [True, True, False])
check("a flag handed on from another team is refused", attempt(b, scanner, env["TEAM_01_FLAG_01"]), "incorrect")
team_b = next(i for i, n in teams_by_id.items() if n == "team-02")
walk = f"/pipelyn/walkthrough/{scanner}"
check("the faulty code stays hidden until a challenge is solved", 'class="pl-line' in a.get("/pipelyn/code").text, False)
page = b.post(walk, data={"nonce": nonce(b.get(walk).text)}).text
check("a team opens a walkthrough with no points at all", "docker" in page or "./scanner" in page, True)
check("on a hosted course it uses the labs' name and the kit's tools",
      ["PIPELYN=http://pipelyn.lab:8080" in page, "./scanner image --cache-dir" in page, "docker compose run" in page], [True, True, False])
c2 = player("b2")
join(c2, "team-02", env["TEAM_02_PASSWORD"])
check("every member reads the story, also in a team that is under way", c2.get("/challenges").url.path, "/pipelyn/story")
check("it is open for the whole team", "./scanner image --cache-dir" in c2.get(walk).text, True)
check("and not for another team", "./scanner image --cache-dir" in a.get(walk).text, False)
check("the faulty code of an opened walkthrough shows for that team only, with a link to the file",
      ['class="pl-line' in x.get("/pipelyn/code").text for x in (b, a)] + ["/files/services/scanner/pipescan.py#L84" in b.get("/pipelyn/code").text],
      [True, False, True])
check("the other team's own flag is accepted", attempt(b, scanner, env["TEAM_02_FLAG_01"]), "correct")

awards = httpx.get(f"{base}/api/v1/teams/{team_b}/awards", timeout=30).json().get("data", [])
check("the team's record says why its solve counts for nothing", [(x["name"], x["value"]) for x in awards],
      [("Walkthrough: Silent Scanner", -100)])
check("anyone can see which walkthroughs a team read", httpx.get(base + "/pipelyn/walkthroughs", timeout=30).json(),
      {str(team_b): ["Silent Scanner"]})
board = httpx.get(base + "/scoreboard", timeout=30).text
ranked = re.findall(r'href="/teams/\d+"[^>]*>\s*([^<]+?)\s*<', board)
check("the scoreboard ranks the teams: 50 points against 0", ranked[:2], ["team-01", "team-02"])
check("the scoreboard counts walkthroughs per team", "pipelynWalkthroughColumn" in board, True)

# CTFd limits logins, sign-ups and team joins per address: behind the class proxy it must
# see each player's own address, or a class that signs up at once is turned away.
c = player("ip", headers={"X-Forwarded-For": "203.0.113.9"})
uid = c.get("/api/v1/users/me").json()["data"]["id"]
c.get("/challenges")
admin = httpx.Client(base_url=base, follow_redirects=True, timeout=30)
admin.post("/login", data={"name": "admin", "password": env["CTFD_ADMIN_PASSWORD"],
                           "nonce": nonce(admin.get("/login").text)})
seen = admin.get(f"/admin/users/{uid}").text
mine = socket.gethostbyname(socket.gethostname())
check("the admin sees the player's own address", mine in seen, True)
check("a player cannot pass off another address", "203.0.113.9" in seen, False)

# The facilitator page (ctfd/plugin): the course, each team's progress, and the flag copies.
desk = html.unescape(admin.get("/admin/pipelyn").text)
check("the facilitator page names a hosted course of two teams on the labs' name",
      "A hosted course of 2 teams" in desk and "pipelyn.lab" in desk, True)
row = re.search(r"<tr[^>]*>\s*<td><a [^>]*>team-02</a>.*?</tr>", desk, re.S)
cells = [re.sub(r"<[^>]+>", "", c).strip() for c in re.findall(r"<td[^>]*>(.*?)</td>", row.group(0), re.S)] if row else []
check("it shows team-02's members, score, solves and walkthrough",
      cells[1:4] + cells[7:8], ["2", "0", "1 of 13", "1"])
check("it lists the flag team-01 took from team-02", "submitted team-02's flag for Welcome" in desk, True)
check("the start page tells the facilitator where the page is", 'href="/admin/pipelyn"' in admin.get("/").text, True)
PY
)
while IFS=$'\t' read -r desc got want; do
	[ -n "$desc" ] && check_eq "$got" "$want" "$desc"
done <<<"$results"
[ -n "$results" ] || _bad "the class scoreboard run printed results" "no output"

summary
