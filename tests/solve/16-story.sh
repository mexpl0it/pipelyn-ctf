#!/bin/bash
# The story a player walks through before they start (/pipelyn/story): the request, the old report, how
# Pipelyn works, Mila's account, how to play and the goal. The challenges wait until it is finished,
# once per person. It gives no answers away.
. "$(dirname "$0")/../lib.sh"
CTFD=${CTFD:-http://proxy:8000}

results=$(python3 - "$CTFD" <<'PY'
import html, os, re, secrets, sys
import httpx

base, env = sys.argv[1], os.environ
host = env.get("LAB_HOST", "pipelyn.localhost")
web = f"http://{host}:{env.get('PORT_WEB', '8080')}"
STORY = "/pipelyn/story"


def check(desc, got, want):
    print(f"{desc}\t{got}\t{want}")


def nonce(page):
    m = re.search(r'name="nonce"[^>]*value="([^"]+)"', page) or re.search(r'value="([^"]+)"[^>]*name="nonce"', page)
    return m.group(1) if m else ""


def player(prefix):
    c = httpx.Client(base_url=base, follow_redirects=True, timeout=30)
    r = c.post("/register", data={"name": prefix + secrets.token_hex(4), "password": secrets.token_hex(8), "nonce": nonce(c.get("/register").text)})
    return c, r


p, landed = player("story-")
check("a new player lands in the story", landed.url.path, STORY)
check("and the challenges lead back to it", p.get("/challenges").url.path, STORY)
page = html.unescape(p.get(STORY).text)
scenes = re.findall(r'<section class="pl-scene" id="(\w+)"', page)
check("it has six screens", scenes, ["request", "report", "platform", "mila", "playing", "goal"])
check("with a way through them", [f'href="#{s}"' in page for s in scenes], [True] * 6)
check("the old report is in it, with its empty evidence", ["Overall risk: LOW" in page, "[PASTE SCREENSHOTS HERE]" in page], [True, True])
check("it explains where to go: Pipelyn, the files, the lab guide and the catcher",
      [f'href="{u}"' in page for u in (web, f"{web}/files", f"{web}/docs/lab", f"http://{host}:{env.get('PORT_CATCHER', '9000')}")], [True] * 4)
check("the test is allowed, and the source code comes from the supplier", "agree to a new test" in page and "source code" in page, True)
check("what a flag looks like, and what hints and walkthroughs cost", ["PIPE{" in page, "10%" in page, "0 points" in page], [True, True, True])
check("it holds none of this lab's secrets",
      [k for k, v in env.items() if v and (k.startswith("FLAG_") or k in ("MILA_PASSWORD", "MILA_OLD_KEY", "ADMIN_API_KEY")) and v in page], [])

done = p.post(STORY, data={"nonce": nonce(p.get(STORY).text)})
check("finishing it leads to the start page", done.url.path, "/")
check("where the lab is now the current step", 'data-step="welcome" data-state="current"' in done.text, True)
check("the challenges are open", p.get("/challenges").url.path, "/challenges")
check("and it can be read again", [p.get(STORY).status_code, f'href="{STORY}"' in p.get("/").text], [200, True])

# Someone who is already playing, for example since before there was a story, is past it.
q, _ = player("earlier-")
csrf = re.search(r"'csrfNonce': \"([^\"]+)\"", q.get(STORY).text).group(1)
welcome = next(c["id"] for c in q.get("/api/v1/challenges").json()["data"] if c["name"] == "Welcome")
q.post("/api/v1/challenges/attempt", json={"challenge_id": welcome, "submission": env["FLAG_00"]}, headers={"CSRF-Token": csrf})
check("a player who already solved something is not sent back to it", q.get("/challenges").url.path, "/challenges")

check("a visitor can read it before signing up", httpx.get(base + STORY, timeout=30).status_code, 200)
admin = httpx.Client(base_url=base, follow_redirects=True, timeout=30)
admin.post("/login", data={"name": "admin", "password": env["CTFD_ADMIN_PASSWORD"], "nonce": nonce(admin.get("/login").text)})
check("the facilitator goes straight to the challenges", admin.get("/challenges").url.path, "/challenges")
PY
)
while IFS=$'\t' read -r desc got want; do
	[ -n "$desc" ] && check_eq "$got" "$want" "$desc"
done <<<"$results"
[ -n "$results" ] || _bad "the story run printed results" "no output"

summary
