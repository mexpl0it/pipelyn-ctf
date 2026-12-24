#!/bin/sh
# Host-side checks for ctfd/plugin/hub.py, the logic behind the scoreboard's start page and the
# facilitator page: which mode a scoreboard is in, the lab's links, the start page's steps and
# which one is current, and the facilitator's progress table. (tests/solve/14-hub.sh checks the
# pages themselves on the running CTFd.)
cd "$(dirname "$0")/../.." || exit 1
python3 - <<'PY'
import importlib.util, re, sys
from datetime import datetime, timedelta
from pathlib import Path

spec = importlib.util.spec_from_file_location("hub", "ctfd/plugin/hub.py")
hub = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hub)
fails = 0


def check(desc, got, want):
    global fails
    if got == want:
        print(f"  ok    {desc}")
    else:
        fails += 1
        print(f"  FAIL  {desc}\n          got  {got!r}\n          want {want!r}")


# The mode, from the scoreboard's environment.
check("the lab's own scoreboard", hub.mode({}), "lab")
check("a class scoreboard", hub.mode({"CLASS_TEAMS": "team-01 team-02"}), "class")
check("a class whose labs have another name is a hosted course",
      hub.mode({"CLASS_TEAMS": "team-01", "LAB_HOST": "pipelyn.lab"}), "hosted")
check("an open scoreboard", hub.mode({"CLASS_OPEN": "1"}), "open")

# The lab's links follow LAB_HOST and the ports.
links = hub.lab_links({"LAB_HOST": "pipelyn.lab", "PORT_WEB": "8180", "PORT_CATCHER": "9100"})
check("the lab's web address", links["web"], "http://pipelyn.lab:8180")
check("the lab guide", links["guide"], "http://pipelyn.lab:8180/docs/lab")
check("the request catcher", links["catcher"], "http://pipelyn.lab:9100")
check("the default lab", hub.lab_links({})["sftp"], "sftp://hr@pipelyn.localhost:2222")


def steps(*args):
    return [(s["key"], s["state"]) for s in hub.start_steps(*args)]


# The start page: steps in order; done ones, then the current one, then the rest.
check("a visitor of the lab's scoreboard starts with an account", steps("lab", False, False, False),
      [("account", "current"), ("welcome", "next"), ("board", "next")])
check("signed in, the lab and Welcome are one next step", steps("lab", True, False, False),
      [("account", "done"), ("welcome", "current"), ("board", "next")])
check("after Welcome the board is current", steps("lab", True, False, True),
      [("account", "done"), ("welcome", "done"), ("board", "current")])
check("in a class, joining the team comes after the account", steps("class", True, False, False),
      [("account", "done"), ("team", "current"), ("flags", "next"), ("welcome", "next"),
       ("board", "next")])
check("in a team, the team's flags are next", steps("class", True, True, False)[1:3],
      [("team", "done"), ("flags", "current")])
check("a hosted course has a kit instead of flags to load", [k for k, _ in steps("hosted", True, True, False)],
      ["account", "team", "kit", "welcome", "board"])
check("an open scoreboard has the class's steps", [k for k, _ in steps("open", False, False, False)],
      ["account", "team", "flags", "welcome", "board"])
check("Welcome solved in a class: the team's flags are in, the board is current",
      [s for _, s in steps("class", True, True, True)], ["done"] * 4 + ["current"])

# The story comes before the lab, once per person; None means it is switched off.
check("a new player reads the story before opening the lab", steps("lab", True, False, False, False),
      [("account", "done"), ("story", "current"), ("welcome", "next"), ("board", "next")])
check("then the lab is next", steps("lab", True, False, False, True)[1:3], [("story", "done"), ("welcome", "current")])
check("in a class it comes after the team", [k for k, _ in steps("class", True, True, False, False)],
      ["account", "team", "story", "flags", "welcome", "board"])
check("a player who joins a team that is under way reads it too", steps("class", True, True, True, False)[1:3],
      [("team", "done"), ("story", "current")])

# The old report is a prop: no hints, nothing to fill in, and no company's name on it.
report = Path("player/templates/old-pentest-report.md").read_text()
check("the old report holds no flag and nothing to fill in", ["PIPE{" in report, "@@" in report], [False, False])
check("nobody signed it", "| Prepared by | [COMPANY NAME] |" in report, True)

# The report is the thread through the CTF: every finding tests one of its results, and none is left out.
results = hub.report_results(report)
check("the report's results are read from its table", results[0],
      ("Image scanning", "The supplier says every image is scanned every night", "Pass"))
topics = [topic for topic, _, _ in results]
tests = {}  # challenges.yml read without YAML, as in writeups.sh
for block in Path("ctfd/challenges.yml").read_text().split("\n  - name: ")[1:]:
    line = re.search(r"^    report: (.+)$", block, re.M)
    if re.search(r"^    finding: ", block, re.M) or line:
        tests[block.splitlines()[0]] = line.group(1) if line else None
check("all eleven findings test a result that is in the report", [n for n, t in tests.items() if t not in topics] + [len(tests)], [11])
check("and every result is tested by a finding", [t for t in topics if t not in tests.values()], [])
check("a challenge quotes the line it tests", hub.report_line(results, "Agents", "http://lab/files"),
      "> [The old report](http://lab/files/player/generated/old-pentest-report.md) on **Agents**: \"Not tested\". Result: **Pass**.")
card = hub.report_card(results, tests, {"Welcome", "Silent Scanner", "Redirected", "Tailored Spec"})
check("a solved challenge proves its line wrong", {c["topic"]: c["wrong"] for c in card if c["wrong"]},
      {"Image scanning": ["Silent Scanner"], "Stored passwords and keys": ["Redirected", "Tailored Spec"]})
check("the other lines keep their result, and don't tell which challenge tests them", card[1],
      {"topic": "People who change teams", "how": "The supplier says they lose their access", "result": "Pass", "wrong": []})

# The facilitator's progress table.
now = datetime(2026, 12, 22, 14, 0)
ago = lambda minutes: now - timedelta(minutes=minutes)
order = ["Welcome", "A", "B", "C"]
after = {"B": "A", "C": "A"}
accounts = [
    {"id": 1, "name": "team-01", "members": 2, "since": ago(90)},
    {"id": 2, "name": "team-02", "members": 0, "since": ago(90)},
    {"id": 3, "name": "team-03", "members": 1, "since": ago(40)},
    {"id": 4, "name": "team-04", "members": 3, "since": ago(90)},
    {"id": 5, "name": "team-05", "members": 1, "since": ago(5)},
]
solves = [(1, "Welcome", ago(30)), (1, "A", ago(10)),
          (4, "Welcome", ago(80)), (4, "A", ago(70)), (4, "B", ago(60)), (4, "C", ago(50))]
unlocks = [(1, "A", False), (1, "A", False), (1, "A", True), (4, "B", False)]
scores = {1: 75, 4: 700}
table = hub.progress(order, after, accounts, solves, unlocks, scores, now)
rows = {r["name"]: r for r in table["accounts"]}
check("the table ranks by score, then name", [r["name"] for r in table["accounts"]],
      ["team-04", "team-01", "team-02", "team-03", "team-05"])
check("a team works on the first open challenge it has not solved", rows["team-01"]["working_on"], "B")
check("a team that solved everything works on nothing", rows["team-04"]["working_on"], None)
check("each team's state", {n: r["state"] for n, r in rows.items()},
      {"team-01": "playing", "team-02": "not joined", "team-03": "stuck", "team-04": "done",
       "team-05": "not started"})
check("solved out of all challenges", (rows["team-01"]["solved"], rows["team-01"]["total"]), (2, 4))
check("hints and walkthroughs per team", (rows["team-01"]["hints"], rows["team-01"]["walkthroughs"]), (2, 1))
check("how long since the last solve", rows["team-01"]["idle"], "10 min")
check("a stuck team without solves counts from when it joined", rows["team-03"]["idle"], "40 min")
check("an empty team has no idle time", rows["team-02"]["idle"], "")
check("the score", rows["team-04"]["score"], 700)
users = hub.progress(order, after, [{"id": 9, "name": "noor", "members": None, "since": ago(1)}], [], [], {}, now)
check("in users mode there are no members to wait for", users["accounts"][0]["state"], "not started")
check("per challenge: solves, hints and walkthroughs", table["challenges"][1],
      {"name": "A", "solves": 2, "hints": 2, "walkthroughs": 1})

check("durations: under a minute", hub.ago(30), "just now")
check("durations: minutes", hub.ago(240), "4 min")
check("durations: hours", hub.ago(4320), "1 h 12 min")

# A solve after opening the walkthrough: the challenge is worth `keep` % in all, never less than 0.
check("a walkthrough leaves nothing of the points", hub.take_back(100, 0, 0), 100)
check("minus what the player already paid for its hints", hub.take_back(100, 35, 0), 65)
check("and never takes more than the challenge gave", hub.take_back(100, 160, 0), 0)
check("walkthrough_points sets another share", hub.take_back(300, 30, 25), 195)

print(f"  -- ctfd hub: {fails} problem(s)")
sys.exit(1 if fails else 0)
PY
