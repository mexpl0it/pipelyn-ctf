#!/bin/sh
# The walkthroughs on the scoreboard (ctfd/plugin/walkthrough.py) are built from the writeups: every
# page splits into titled steps that say why, give the command and show an example answer, and the
# last steps hold the flag. File names link to the lab's Files page (services/web/build_files.py),
# which has every file they name. (tests/solve/15-walkthroughs.sh plays them on the running CTFd.)
cd "$(dirname "$0")/../.." || exit 1
python3 - <<'PY'
import importlib.util, re, sys
from pathlib import Path


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


walkthrough = load("walkthrough", "ctfd/plugin/walkthrough.py")
hub = load("hub", "ctfd/plugin/hub.py")
files = load("build_files", "services/web/build_files.py")
fails = 0


def check(desc, got, want):
    global fails
    if got == want:
        print(f"  ok    {desc}")
    else:
        fails += 1
        print(f"  FAIL  {desc}\n          got  {got!r}\n          want {want!r}")


# A small page: sections become parts, ### headings steps, fences commands, answers and excerpts.
page = walkthrough.parse("""# 6 Relay Backdoor

<!-- flag: FLAG_06 -->

## Summary

What goes wrong.

## Where to look

The check:

<!-- source: services/api/app/internal.py:14-16 hl=15 -->
```python title="services/api/app/internal.py" linenums="14" hl_lines="2"
def f():
    return True

```

## Normal behaviour

### Ask the proxy

It is not there:

```bash
curl -s x
```

```text
404
```

That is the proxy.

## Exploit

### Ask the relay

Without a token:

```bash
curl -s y
```

```text
PIPE{relay_backdoor_…}
```

## Fix

```bash
not a step
```
""")
check("the title loses its number", page["title"], "Relay Backdoor")
check("the summary opens the page", page["summary"], "What goes wrong.")
check("sections are parts, headings are steps", [(s["part"], s["title"]) for s in page["steps"]],
      [("Where to look", "Read the code that decides"), ("Normal behaviour", "Ask the proxy"), ("Exploit", "Ask the relay")])
check("a source excerpt keeps its file, first line and marked lines", page["steps"][0]["blocks"][1],
      {"kind": "code", "path": "services/api/app/internal.py", "start": 14, "marked": [15], "text": "def f():\n    return True\n"})
check("a step is why, command, answer and what it says", [b["kind"] for b in page["steps"][1]["blocks"]],
      ["text", "command", "answer", "text"])
check("the step that shows the flag knows it", [s["flag"] for s in page["steps"]], [False, False, True])

# File names link to the lab's Files page; the start kit under the name it has in the lab's folder.
check("a source file in a text links to its page", hub.link_files("read `services/api/app/egress.py` now", "http://l/files"),
      "read [`services/api/app/egress.py`](http://l/files/services/api/app/egress.py) now")
check("so does a file of the start kit", hub.link_files("`player/generated/notes-mila.md`", "http://l/files"),
      "[`player/generated/notes-mila.md`](http://l/files/player/generated/notes-mila.md)")
check("a command or an existing link stays as it is",
      hub.link_files("`cat player/generated/notes-mila.md` [`services/api/app/db.py`](x)", "http://l/files"),
      "`cat player/generated/notes-mila.md` [`services/api/app/db.py`](x)")

# The Files page: the start kit, the README and the source a player gets, nothing that solves the game.
listed = {f["path"]: f for f in files.listing(Path("."))}
check("Files has the start kit", sorted(p for p in listed if p.startswith("player/")),
      [f"player/generated/{name}" for name in ("agent-bundle.md", "cell-values.yaml", "notes-mila.md", "old-pentest-report.md")])
check("the README", "README.md" in listed, True)
readme = files.without_github_parts(Path("README.md").read_text())
check("without its badges and screenshots, which are for GitHub",
      ["<img" in readme, ".png" in readme, "img.shields.io" in readme, "## Screenshots" in readme, "github -->" in readme],
      [False] * 5)
check("but with the rest of it", ["## Start" in readme, "## Ports" in readme, "## License" in readme], [True] * 3)
check("every screenshot the README shows is in the repo",
      [p for p in re.findall(r"\.github/screenshots/[\w-]+\.png", Path("README.md").read_text()) if not Path(p).is_file()], [])
check("and the source of the API, the engine, the agent and the scanner",
      [p in listed for p in ("services/api/app/main.py", "services/engine/engine/job.py", "services/agent/agent/run.py",
                             "services/scanner/pipescan.py", "services/base/vendor/pipelyn-cron/pipelyn_cron/__init__.py")],
      [True] * 5)
check("but no solutions, no scoreboard, no secrets and not the HR server's files",
      [p for p in listed if re.search(r"^(tests|writeups|ctfd|docs|scripts)/|INSTRUCTORS|\.env|agent/hr/|services/(seed|crm|sftp|opsmeta|proxy)/", p)], [])
check("no empty files", [p for p, f in listed.items() if not (Path(".") / f["source"]).read_text().strip()], [])

# Every page of a challenge with a walkthrough.
named = set(re.findall(r"`((?:services|player/generated)/[\w./-]+)`", Path("ctfd/challenges.yml").read_text()))
for path in sorted(Path("writeups/docs").glob("*.md")):
    text = path.read_text()
    if path.name in ("index.md", "00-welcome.md"):
        continue
    got = walkthrough.parse(text)
    problems = []
    titles = [s["title"] for s in got["steps"]]
    if len(titles) < 3:
        problems.append(f"only {len(titles)} steps")
    if len(set(titles)) != len(titles):
        problems.append("two steps with one title")
    if path.name != "payday.md" and not got["summary"]:
        problems.append("no summary")
    for s in got["steps"]:
        kinds = [b["kind"] for b in s["blocks"]]
        if s["title"] is None:
            problems.append(f"{s['part']} has text or commands before its first ### step")
            continue
        if kinds[:1] != ["text"]:
            problems.append(f"'{s['title']}' does not say why first")
        if s["part"] != "Where to look" and "command" not in kinds:
            problems.append(f"'{s['title']}' has no command")
        prose = " ".join(b["text"] for b in s["blocks"] if b["kind"] == "text")
        if kinds.count("command") > kinds.count("answer") and "print nothing" not in prose:
            problems.append(f"'{s['title']}' has a command without an example answer")
        named |= {p for b in s["blocks"] if b["kind"] == "text" for p in re.findall(r"`((?:services|player/generated)/[\w./-]+)`", b["text"])}
    # What a player reads after the flag; the writeup site may be closed (writeups/serve.py).
    after = [title for title, text in got["after"] if text.strip()]
    if path.name != "payday.md" and after != ["Why it works", "Detect it", "Fix", "In real life"] or not after:
        problems.append(f"after the flag it only has {after}")
    if not any(s["flag"] for s in got["steps"]):
        problems.append("no step shows the flag")
    check(f"{path.name} plays as steps", problems, [])
linked = {p for p in named if hub.link_files(f"`{p}`", "x") != f"`{p}`"}
check("every file the texts link to is on the Files page", sorted(linked - set(listed)), [])
print(f"  -- walkthroughs: {fails} problem(s)")
sys.exit(1 if fails else 0)
PY
