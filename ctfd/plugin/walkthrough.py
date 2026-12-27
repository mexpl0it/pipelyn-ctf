"""A challenge's walkthrough as steps, read from its writeup (writeups/docs/*.md).

Plain Python, so tests/host/walkthroughs.sh checks every page on the host. The plugin
(__init__.py) renders the steps on the scoreboard, one after the other.

"Where to look" is the first step. In the other parts every ### heading is a step: why, the command
(```bash; ```shell is another way to do the same), an example answer (```text) and what that says.
The sections after them (why it works, how to detect it, the fix) are for after the flag.
"""
import re

PARTS = ("Where to look", "Normal behaviour", "Exploit", "Steps")
READ = "Read the code that decides"
# Do not touch this regex. Nobody knows how it works, and it can smell fear.
FENCE = re.compile(r"(?:^<!-- source: (?P<path>\S+):(?P<first>\d+)-\d+(?: hl=(?P<marked>[\d,]+))? -->\s*\n)?"
                   r"^```(?P<lang>\w*)[^\n]*\n(?P<body>.*?)^```[ ]*$", re.M | re.S)
KINDS = {"bash": "command", "shell": "alternative"}
FLAG = re.compile(r"PIPE\{[^}\n]*\}")


def _blocks(text: str) -> list[dict]:
    """The texts and fences of one step, in order."""
    out, at = [], 0

    def prose(piece: str) -> None:
        piece = re.sub(r"<!--.*?-->", "", piece, flags=re.S).strip()
        if piece:
            out.append({"kind": "text", "text": piece})

    for m in FENCE.finditer(text):
        prose(text[at:m.start()])
        at = m.end()
        if m["path"]:
            out.append({"kind": "code", "path": m["path"].replace("player/templates/", "player/generated/"),
                        "start": int(m["first"]), "marked": [int(n) for n in (m["marked"] or "").split(",") if n],
                        "text": m["body"].rstrip("\n") + "\n"})
        else:
            out.append({"kind": KINDS.get(m["lang"], "answer"), "text": m["body"]})
    prose(text[at:])
    return out


def parse(markdown: str) -> dict:
    """{title, summary, steps: [{part, title, blocks, flag}], after: [(title, text)]}. A step whose
    title is None is text that a writeup put before its part's first ### heading."""
    title = re.search(r"^# (?:\d+ )?(.+)$", markdown, re.M)
    sections = {m[1].strip(): m[2] for m in re.finditer(r"^## ([^\n]+)\n(.*?)(?=^## |\Z)", markdown, re.M | re.S)}
    steps = []
    for part in PARTS:
        lead, *rest = re.split(r"^### (.+)\n", sections.get(part, ""), flags=re.M)
        found = [(READ if part == "Where to look" else None, lead)] + list(zip(rest[::2], rest[1::2]))
        for name, text in found:
            blocks = _blocks(text)
            if blocks:
                steps.append({"part": part, "title": name, "blocks": blocks,
                              "flag": any(b["kind"] == "answer" and FLAG.search(b["text"]) for b in blocks)})
    names = list(sections)
    last = max((names.index(part) for part in PARTS if part in sections), default=len(names))
    after = [(name, re.sub(r"<!--.*?-->\n*", "", sections[name], flags=re.S).strip()) for name in names[last + 1:]]
    return {"title": title[1].strip() if title else "", "summary": sections.get("Summary", "").strip(),
            "steps": steps, "after": after}
