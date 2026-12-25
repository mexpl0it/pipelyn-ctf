"""The Files page's contents: the player's start kit, the README and the source a player gets.

Runs when the image is built (Dockerfile): `python build_files.py REPO OUT` writes

    OUT/index.json      what there is, in the order the page shows it
    OUT/raw/<path>      each file as it is
    OUT/html/<path>     the same, rendered: Markdown as a page, code with a line number per line

The start kit comes from player/templates, with its @@NAMES@@ still in it: server.py fills them in
from its environment, the way scripts/init-env.sh writes player/generated/ on the lab's machine.
"""
import html
import json
import re
import sys
from pathlib import Path

GROUPS = [
    # (group, what it is, the paths in the repo: a file, or a folder with everything in it)
    ("Start kit", "Mila's notes, two files about the platform and the old pentest report, filled in for this lab.",
     ["player/templates/notes-mila.md", "player/templates/cell-values.yaml", "player/templates/agent-bundle.md",
      "player/templates/old-pentest-report.md"]),
    ("About the lab", "How to run it, the ports, the tools and the rules.", ["README.md"]),
    ("API", "The API and the relay: one program, started twice.", ["services/api"]),
    ("Engine", "Reads and writes the connections.", ["services/engine"]),
    ("Agent", "Runs jobs on a customer's server, and agentctl.", ["services/agent"]),
    ("Scanner", "pipescan, and the cron package it reports on.", ["services/scanner", "services/base/vendor/pipelyn-cron"]),
]
# The files of the customer's HR server are for the player to find, not to read here.
LEFT_OUT = re.compile(r"(^|/)(__pycache__|hr)(/|$)|\.pyc$")
TITLES = {"notes-mila.md": "Mila's notes", "cell-values.yaml": "The cell's Helm values",
          "agent-bundle.md": "The agent's installation bundle", "old-pentest-report.md": "The old pentest report", "README.md": "README"}


def listing(repo: Path) -> list[dict]:
    """[{path, source, title, group, about}]: path as the player knows it, source in the repo."""
    out = []
    for group, about, places in GROUPS:
        for place in places:
            root = repo / place
            for file in sorted(root.rglob("*")) if root.is_dir() else [root]:
                source = file.relative_to(repo).as_posix()
                if not file.is_file() or LEFT_OUT.search(source) or not file.read_text().strip():
                    continue
                out.append({"path": source.replace("player/templates/", "player/generated/"), "source": source,
                            "title": TITLES.get(file.name, ""), "group": group, "about": about})
    return out


def without_github_parts(text: str) -> str:
    """The README's badges and screenshots are for GitHub: in the lab they load nothing (the images are not
    on this page, and the lab has no internet), and the lab itself is right there."""
    return re.sub(r"<!-- github -->.*?<!-- /github -->\n?", "", text, flags=re.S)


def render_markdown(text: str, paths: set[str]) -> str:
    import markdown
    page = markdown.markdown(without_github_parts(text), extensions=["tables", "fenced_code", "toc", "sane_lists"])

    def link(m: re.Match) -> str:
        target, _, anchor = m[1].partition("#")
        if "://" in target or not target:
            return m[0]
        if target in paths:
            return f'<a href="/files/{target}{"#" + anchor if anchor else ""}">{m[2]}</a>'
        return m[2]  # a file of the repo that is not on this page
    return re.sub(r'<a href="([^"]*)">(.*?)</a>', link, page, flags=re.S)


def render_code(text: str, name: str) -> str:
    from pygments import highlight
    from pygments.formatters import HtmlFormatter
    from pygments.lexers import TextLexer, get_lexer_for_filename
    from pygments.util import ClassNotFound
    try:
        lexer = get_lexer_for_filename(name, stripnl=False)
    except ClassNotFound:
        lexer = TextLexer(stripnl=False)
    lines = highlight(text, lexer, HtmlFormatter(nowrap=True)).rstrip("\n").split("\n")
    rows = "".join(f'<span class="ln" id="L{n}"><a href="#L{n}" aria-label="Line {n}">{n}</a><span>{line}\n</span></span>'
                   for n, line in enumerate(lines, 1))
    return f'<pre class="source"><code>{rows}</code></pre>'


def build(repo: Path, out: Path) -> None:
    files = listing(repo)
    paths = {f["path"] for f in files}
    for f in files:
        text = (repo / f["source"]).read_text()
        page = render_markdown(text, paths) if f["path"].endswith(".md") else render_code(text, Path(f["path"]).name)
        for kind, body in (("raw", text), ("html", page)):
            target = out / kind / f["path"]
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(body)
        f["lines"] = len(text.splitlines())
    (out / "index.json").write_text(json.dumps([{k: v for k, v in f.items() if k != "source"} for f in files]))


def fill(text: str, env, escape: bool = False) -> str:
    """The start kit's @@NAMES@@, from the lab's settings."""
    return re.sub(r"@@([A-Z0-9_]+)@@", lambda m: html.escape(env.get(m[1], "")) if escape else env.get(m[1], ""), text)


if __name__ == "__main__":
    build(Path(sys.argv[1]), Path(sys.argv[2]))
