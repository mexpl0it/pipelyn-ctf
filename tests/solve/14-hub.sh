#!/bin/bash
# The scoreboard as the players' hub and the facilitator's desk (ctfd/plugin): the start page
# walks a player from account to board and links the lab; the menu leads to the challenges, the
# scoreboard and the lab guide; the sign-up page says what the account is for; and the admin's
# facilitator page shows each player's progress. (tests/host/ctfd-hub.sh checks the logic.)
. "$(dirname "$0")/../lib.sh"
CTFD=${CTFD:-http://proxy:8000}

results=$(python3 - "$CTFD" <<'PY'
import os, re, secrets, sys
import httpx

base, env = sys.argv[1], os.environ
host = env.get("LAB_HOST", "pipelyn.localhost")
web = f"http://{host}:{env.get('PORT_WEB', '8080')}"


def check(desc, got, want):
    print(f"{desc}\t{got}\t{want}")


def steps(html):
    return re.findall(r'data-step="(\w+)" data-state="(\w+)"', html)


def nonce(html):
    m = re.search(r'name="nonce"[^>]*value="([^"]+)"', html) or re.search(r'value="([^"]+)"[^>]*name="nonce"', html)
    return m.group(1) if m else ""


def me(c):
    """The signed-in player's name, or None (signed out, the API redirects to the sign-in page)."""
    try:
        return c.get("/api/v1/users/me").json()["data"]["name"]
    except ValueError:
        return None


def nav(html):
    m = re.search(r"<nav\b.*?</nav>", html, re.S)
    return m.group(0) if m else ""


anon = httpx.Client(base_url=base, timeout=30)
home = anon.get("/").text
check("a visitor's start page begins with the account", steps(home),
      [("account", "current"), ("story", "next"), ("welcome", "next"), ("board", "next")])
check("the start page links the lab, its guide and the request catcher",
      [f'href="{web}"' in home, f'href="{web}/docs/lab"' in home,
       f'href="http://{host}:{env.get("PORT_CATCHER", "9000")}"' in home], [True, True, True])
check("it names the tools' addresses", f"{host}:{env.get('PORT_REGISTRY', '5000')}" in home, True)
menu = nav(home)
check("the menu has the start page, challenges, scoreboard and lab guide",
      [label for label in ("Start", "Challenges", "Scoreboard", "Lab guide") if f">{label}<" in menu],
      ["Start", "Challenges", "Scoreboard", "Lab guide"])
check("the menu leaves out the list of users", 'href="/users"' in menu, False)
register = anon.get("/register").text
check("the sign-up page says the account is for the scoreboard, and Mila is in the lab",
      ["for the scoreboard" in register, "Sign in as Mila" in register], [True, True])
check("a forgotten password goes to the facilitator, not to mail",
      "ask the facilitator" in anon.get("/login").text.lower(), True)
check("a visitor cannot open the facilitator page", anon.get("/admin/pipelyn").status_code in (302, 403), True)

check("the sign-up page asks a name and a password, no email address",
      [bool(re.search(rf'<input[^>]*name="{field}"', register)) for field in ("name", "password", "email")],
      [True, True, False])

# A unique name and a password are all a player needs.
player = httpx.Client(base_url=base, follow_redirects=True, timeout=30)
name = "hub-" + secrets.token_hex(4)
player.post("/register", data={"name": name, "password": secrets.token_hex(8),
                               "nonce": nonce(player.get("/register").text)})
check("a player signs up with a name and a password alone", me(player), name)
twin = httpx.Client(base_url=base, follow_redirects=True, timeout=30)
taken = twin.post("/register", data={"name": name, "password": secrets.token_hex(8),
                                     "nonce": nonce(twin.get("/register").text)})
check("a name that is taken is refused, and the page says so",
      [me(twin), "already taken" in taken.text], [None, True])
check("signed in, the story is the next step", steps(player.get("/").text)[:2], [("account", "done"), ("story", "current")])
csrf = re.search(r"'csrfNonce': \"([^\"]+)\"", player.get("/challenges").text).group(1)
chals = {c["name"]: c["id"] for c in player.get("/api/v1/challenges").json()["data"]}
player.post("/pipelyn/story", data={"nonce": nonce(player.get("/pipelyn/story").text)})
before = player.get("/").text
player.post("/api/v1/challenges/attempt", json={"challenge_id": chals["Welcome"], "submission": env["FLAG_00"]},
            headers={"CSRF-Token": csrf})
home = player.get("/").text
check("after the story, one step opens Pipelyn and Welcome",
      [steps(before)[2], f'href="/challenges#Welcome-{chals["Welcome"]}"' in before], [("welcome", "current"), True])
check("after Welcome the board is the current step", (steps(home) or [None])[-1], ("board", "current"))
check("the board step counts the solves", "1 of 13 solved" in home, True)
check("and opens the next challenge", f'href="/challenges#Silent Scanner-{chals["Silent Scanner"]}"' in home, True)
check("a player cannot open the facilitator page", player.get("/admin/pipelyn").url.path, "/login")

admin = httpx.Client(base_url=base, follow_redirects=True, timeout=30)
admin.post("/login", data={"name": "admin", "password": env["CTFD_ADMIN_PASSWORD"],
                           "nonce": nonce(admin.get("/login").text)})
desk = admin.get("/admin/pipelyn")
check("the admin opens the facilitator page", desk.status_code, 200)
row = re.search(rf"<tr[^>]*>(?:(?!</tr>).)*?{re.escape(name)}.*?</tr>", desk.text, re.S)
check("it shows the player working on Silent Scanner", bool(row and "Silent Scanner" in row.group(0)), True)
check("and the challenges with their solves", "Payday" in desk.text, True)
check("the admin's menu links the facilitator page", 'href="/admin/pipelyn"' in nav(admin.get("/").text), True)


def lines(page):
    """The old report on the start page: {topic: its result, or the challenges that proved it wrong}."""
    return dict(re.findall(r'data-line="([^"]+)" data-result="([^"]+)"', page))


check("a visitor does not see the old report's lines yet", lines(anon.get("/").text), {})
check("the start page keeps the old report, nine lines that all pass", [len(lines(home)), set(lines(home).values())], [9, {"Pass"}])
scanner = player.get(f'/api/v1/challenges/{chals["Silent Scanner"]}').json()["data"]["description"]
check("a challenge quotes the line of the report that it tests",
      ["every image is scanned every night" in scanner, "old-pentest-report.md" in scanner], [True, True])
player.post("/api/v1/challenges/attempt", json={"challenge_id": chals["Silent Scanner"], "submission": env["FLAG_01"]},
            headers={"CSRF-Token": csrf})
check("solving it proves that line wrong, and only that one",
      {k: v for k, v in lines(player.get("/").text).items() if v != "Pass"}, {"Image scanning": "Silent Scanner"})
check("so does the admin panel's", 'href="/admin/pipelyn"' in admin.get("/admin/statistics").text, True)
PY
)
while IFS=$'\t' read -r desc got want; do
	[ -n "$desc" ] && check_eq "$got" "$want" "$desc"
done <<<"$results"
[ -n "$results" ] || _bad "the hub run printed results" "no output"

summary
