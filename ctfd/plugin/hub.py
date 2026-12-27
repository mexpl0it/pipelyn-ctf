"""The logic behind the scoreboard's start page and the facilitator page, without CTFd.

Plain Python, so tests/host/ctfd-hub.sh checks it on the host. The plugin (__init__.py)
reads CTFd's database and hands the rows to these functions.
"""
import re
from datetime import datetime

DEFAULT_HOST = "pipelyn.localhost"
STUCK_AFTER = 30 * 60  # seconds without a solve before the facilitator page says "stuck"


def mode(env) -> str:
    """lab: the lab's own scoreboard. class: a class whose teams run their labs themselves.
    hosted: a class whose labs the facilitator hosts (they have a shared name of their own).
    open: an open scoreboard, where players make their own teams."""
    if env.get("CLASS_OPEN") == "1":
        return "open"
    if env.get("CLASS_TEAMS", "").split():
        return "hosted" if env.get("LAB_HOST", DEFAULT_HOST) != DEFAULT_HOST else "class"
    return "lab"


def lab_links(env) -> dict:
    host, port = env.get("LAB_HOST", DEFAULT_HOST), lambda name, default: env.get(f"PORT_{name}", default)
    web = f"http://{host}:{port('WEB', '8080')}"
    return {
        "web": web,
        "docs": f"{web}/docs",
        "guide": f"{web}/docs/lab",
        "files": f"{web}/files",
        "relay": f"http://{host}:{port('RELAY', '8443')}",
        "catcher": f"http://{host}:{port('CATCHER', '9000')}",
        "registry": f"{host}:{port('REGISTRY', '5000')}",
        "sftp": f"sftp://hr@{host}:{port('SFTP', '2222')}",
        "writeups": f"http://{host}:{port('WRITEUPS', '8001')}",
    }


# Files a player can read on the lab's Files page (services/web/build_files.py), named in `code`.
# Wtf does this even mean. Looks like a cat walked over the keyboard, and then it passed the tests.
FILE_NAME = re.compile(r"(?<!\[)`((?:services/(?:api|engine|agent|scanner)|player/generated)/[\w./-]+)`(?!\])")


def link_files(text: str, files: str) -> str:
    """Markdown with the file names in it linked to their page."""
    return FILE_NAME.sub(rf"[`\1`]({files}/\1)", text)


# The old pentest report (player/templates/old-pentest-report.md) is the thread through the CTF: each
# finding tests one of its results, the `report` of a challenge in ctfd/challenges.yml.
REPORT = "player/generated/old-pentest-report.md"


def report_results(markdown: str) -> list[tuple[str, str, str]]:
    """(topic, how they checked it, result) for each row of the report's table of results."""
    table = markdown.split("## 3. Results", 1)[-1].split("\n## ", 1)[0]
    rows = [tuple(cell.strip() for cell in line.strip("|").split("|")) for line in table.splitlines() if line.startswith("|")]
    return rows[2:]  # below the heading and its rule


def report_line(results, topic: str, files: str) -> str:
    """The line a challenge tests, as Markdown above its description."""
    how, result = next((how, result) for name, how, result in results if name == topic)
    return f'> [The old report]({files}/{REPORT}) on **{topic}**: "{how}". Result: **{result}**.'


def report_card(results, tests: dict, solved: set) -> list[dict]:
    """The report on the start page. A line is wrong once a challenge that tests it is solved; tests is
    {challenge: topic}. Which challenge tests the other lines stays unsaid."""
    return [{"topic": topic, "how": how, "result": result, "wrong": [name for name, t in tests.items() if t == topic and name in solved]}
            for topic, how, result in results]


def start_steps(mode: str, signed_in: bool, in_team: bool, welcome_solved: bool,
                story_read: bool | None = None) -> list[dict]:
    """The start page's path. Opening the lab as Mila and solving Welcome are one step. That solve proves
    the lab runs with the right flags, so it also ticks off the steps between the team and Welcome. The story is each person's own step;
    story_read is None when it is switched off."""
    keys = ["account"]
    if mode != "lab":
        keys.append("team")
    if story_read is not None:
        keys.append("story")
    if mode != "lab":
        keys.append("kit" if mode == "hosted" else "flags")
    keys += ["welcome", "board"]
    done = {"account": signed_in, "team": in_team or welcome_solved, "story": bool(story_read)}
    for key in ("flags", "kit", "welcome"):
        done[key] = welcome_solved
    out, current = [], False
    for key in keys:
        if done.get(key) and not current:
            state = "done"
        elif not current:
            state, current = "current", True
        else:
            state = "next"
        out.append({"key": key, "state": state})
    return out


def take_back(value: int, paid: int, keep: int) -> int:
    """What a solve gives back when its walkthrough was open: with keep = 0 the challenge is worth
    nothing in all, so the hints the player already paid for come off. keep is a percentage."""
    return max(0, value - round(value * keep / 100) - paid)


def ago(seconds: float) -> str:
    minutes = int(seconds // 60)
    if minutes < 1:
        return "just now"
    if minutes < 60:
        return f"{minutes} min"
    return f"{minutes // 60} h {minutes % 60} min"


def progress(order, after, accounts, solves, unlocks, scores, now: datetime, stuck_after: int = STUCK_AFTER) -> dict:
    """Rows for the facilitator page.

    order: challenge names in story order; after: {challenge: the challenge that opens it}.
    accounts: [{id, name, members (None in users mode), since}]; solves: [(account id, challenge,
    when)]; unlocks: [(account id, challenge, is the walkthrough)]; scores: {account id: score}.
    """
    solved, last = {}, {}
    for account, challenge, when in solves:
        solved.setdefault(account, set()).add(challenge)
        last[account] = max(last.get(account, when), when)
    rows = []
    for a in accounts:
        mine = solved.get(a["id"], set())
        working_on = next((c for c in order if c not in mine and (after.get(c) is None or after[c] in mine)), None)
        taken = [walk for account, _, walk in unlocks if account == a["id"]]
        idle = (now - last.get(a["id"], a["since"])).total_seconds()
        if a["members"] == 0:
            state = "not joined"
        elif working_on is None:
            state = "done"
        elif idle >= stuck_after:
            state = "stuck"
        elif not mine:
            state = "not started"
        else:
            state = "playing"
        rows.append({
            "id": a["id"], "name": a["name"], "members": a["members"], "score": scores.get(a["id"], 0),
            "solved": len(mine), "total": len(order), "working_on": working_on, "state": state,
            "idle": "" if state in ("not joined", "done") else ago(idle),
            "hints": taken.count(False), "walkthroughs": taken.count(True),
        })
    rows.sort(key=lambda r: (-r["score"], r["name"]))
    challenges = [{
        "name": c,
        "solves": sum(1 for _, name, _ in solves if name == c),
        "hints": sum(1 for _, name, walk in unlocks if name == c and not walk),
        "walkthroughs": sum(1 for _, name, walk in unlocks if name == c and walk),
    } for c in order]
    return {"accounts": rows, "challenges": challenges}
