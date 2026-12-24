#!/bin/sh
# The writeups: every challenge has a page shaped like a finding, no page holds
# a flag value or a client name, and every source excerpt still matches the
# file and lines it cites. (The tester runs the pages' commands: tests/writeups.)
cd "$(dirname "$0")/../.." || exit 1
python3 - <<'PY'
import hashlib, re, sys
from pathlib import Path

docs = Path("writeups/docs")
# The client's name is never written in the repo, not even here: only its SHA-256.
CLIENT = "91b1f629626b2cc125d40d7ef1f77156dcaf36e2a982b5469d44df2a04931669"
nav = re.findall(r"^\s*- [^:]+: (\S+\.md)\s*$", Path("writeups/mkdocs.yml").read_text(), re.M)
pages = {
    "00-welcome.md": "FLAG_00", "01-silent-scanner.md": "FLAG_01", "02-key-with-a-memory.md": "FLAG_02",
    "03-behind-the-basepath.md": "FLAG_03", "04-wrong-schedule.md": "FLAG_04", "05-redirected.md": "FLAG_05",
    "06-relay-backdoor.md": "FLAG_06", "07-six-addresses.md": "FLAG_07", "08-one-registry.md": "FLAG_08",
    "09-tailored-spec.md": "FLAG_09", "10-customers-folder.md": "FLAG_10", "11-ghost-in-the-pool.md": "FLAG_11",
    "payday.md": "FLAG_FINAL",
}
# CTFd's hints per flag, read without YAML (instructors' machines need no PyYAML): each challenge
# block has "flag: FLAG_NN", "value: N" and a "hints:" list of one-line items.
hints, walkthroughs = {}, {}
for block in Path("ctfd/challenges.yml").read_text().split("\n  - name: ")[1:]:
    flag = re.search(r"^    flag: (\w+)$", block, re.M).group(1)
    value = int(re.search(r"^    value: (\d+)$", block, re.M).group(1))
    items = re.search(r"^    hints:\n((?:      - .+\n?)+)", block, re.M)
    texts = re.findall(r"^      - (.+)$", items.group(1), re.M) if items else []
    hints[flag] = [(n + 1, round(value * (10, 25, 50)[n] / 100), t) for n, t in enumerate(texts)]
    # The page CTFd plays as the challenge's walkthrough (checked below).
    page = re.search(r"^    writeup: (\S+)$", block, re.M)
    walkthroughs[flag] = (block.splitlines()[0], page.group(1) if page else None)
FINDING = ["Summary", "Where to look", "Normal behaviour", "Exploit", "Why it works", "Detect it", "Fix", "In real life"]
fails = []

def bad(msg):
    fails.append(msg)

# Hints are concrete: each names something to open, read or use (a page in **bold**, or a file,
# route, field or value in `code`). Hint 1 says where to look, hint 2 what is wrong there, hint 3
# the move. They are one-line plain YAML scalars: no ": " or " #", no leading indicator.
for flag, items in hints.items():
    for n, _, text in items:
        if not re.search(r"`[^`]+`|\*\*[^*]+\*\*", text):
            bad(f"challenges.yml: hint {n} of {flag} names nothing concrete: {text}")
        if ": " in text or " #" in text or text[0] in "`'\"*&!|>%@[{":
            bad(f"challenges.yml: hint {n} of {flag} is not a safe plain YAML scalar: {text}")

# Every challenge but Welcome has a walkthrough in CTFd, made from the page with its flag.
for flag, (name, page) in walkthroughs.items():
    if flag == "FLAG_00":
        continue
    if page is None:
        bad(f"challenges.yml: {name} names no writeup page")
    elif pages.get(f"{page}.md") != flag:
        bad(f"challenges.yml: {name} links to {page}, which is not the page of {flag}")

for name in ["index.md", *pages]:
    if name not in nav:
        bad(f"mkdocs.yml nav lacks {name}")
    if not (docs / name).exists():
        bad(f"{name} is missing")
for path in sorted(docs.glob("*.md")):
    if path.name not in nav:
        bad(f"{path.name} is not in the nav")

for path in sorted(docs.glob("*.md")):
    text = path.read_text()
    if re.search(r"PIPE\{[a-z_]+_[0-9a-f]{8}\}", text):
        bad(f"{path.name}: holds a flag-shaped value")
    if any(hashlib.sha256(w.encode()).hexdigest() == CLIENT for w in re.findall(r"[a-z]+", text.lower())):
        bad(f"{path.name}: names the client")
    want = pages.get(path.name)
    if want and f"<!-- flag: {want} -->" not in text:
        bad(f"{path.name}: lacks <!-- flag: {want} -->")
    if want and want not in ("FLAG_00", "FLAG_FINAL"):
        headings = re.findall(r"^## (.+)$", text, re.M)
        missing = [h for h in FINDING if h not in headings]
        if missing:
            bad(f"{path.name}: lacks sections {missing}")
        for kind in ("bash", "diff"):
            if f"```{kind}\n" not in text:
                bad(f"{path.name}: has no ```{kind} block")
        if "<!-- source:" not in text:
            bad(f"{path.name}: has no source excerpt")
    detect = re.search(r"^## Detect it\n(.*?)(?=^## )", text, re.S | re.M)
    if detect and "```bash" in detect.group(1) and "<!-- detect: " not in detect.group(1):
        bad(f"{path.name}: its Detect it commands have no <!-- detect: --> marker")
    if want and hints.get(want):
        shown = [(int(n), int(c), t) for n, c, t in re.findall(
            r'^\?\?\? tip "Hint (\d) \((\d+) points in CTFd\)"\n    (.+)$', text, re.M)]
        if shown != hints[want]:
            bad(f"{path.name}: its hints differ from ctfd/challenges.yml")
    for src, start, end, block in re.findall(
            r"<!-- source: (\S+):(\d+)-(\d+)(?: hl=[\d,]+)? -->\s*\n```\w*[^\n]*\n(.*?)^```", text, re.S | re.M):
        lines = Path(src).read_text().splitlines()[int(start) - 1:int(end)] if Path(src).exists() else None
        if lines is None:
            bad(f"{path.name}: cites {src}, which does not exist")
        elif [l.rstrip() for l in block.rstrip("\n").split("\n")] != [l.rstrip() for l in lines]:
            bad(f"{path.name}: excerpt of {src}:{start}-{end} no longer matches the file")

# The tester compares every page's example answers with what its commands print (tests/writeups).
# Here: that comparison lets through what differs per lab, and nothing else.
sys.dont_write_bytecode = True
sys.path.insert(0, "tests/writeups")
from extract import wrong_examples
page = "```bash\ncat notes\n```\n\n```text\n%s\n```\n"
log = "```shell\ndocker compose logs relay\n```\n\n```text\nINFO: a line of the lab's own machine\n```\n"
printed = "- Password: 3f9c01ab44de\n- Email: mila@hoppa.ctf\nfailed: 21 runs, last on 2026-12-17\nPIPE{welcome_0a1b2c3d}\n"
for name, example, wrong in [
    ("a password cut short", "- Password: 77b0…", 0), ("another day and count", "failed: 9 runs, last on 2026-11-02", 0),
    ("a flag without its ending", "PIPE{welcome_…}", 0), ("another word", "passed: 21 runs, last on 2026-12-17", 1),
    ("another field before the cut", "- Passphrase: 77b0…", 1), ("another address", "- Email: ravi@hoppa.ctf", 1),
]:
    if len(wrong_examples(page % example, printed)) != wrong:
        bad(f"example answers: {name} should {'be reported' if wrong else 'pass'}")
if wrong_examples(log + page % "- Email: mila@hoppa.ctf", printed):
    bad("example answers: a ```shell block's answer is compared, but the tester does not run those blocks")
if len(wrong_examples(log + page % "- Email: ravi@hoppa.ctf", printed)) != 1:
    bad("example answers: a wrong answer after a ```shell block goes unseen")

for f in fails:
    print(f"  FAIL  {f}")
print(f"  -- writeups: {len(fails)} problem(s)")
sys.exit(1 if fails else 0)
PY
