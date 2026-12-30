"""Print the player's commands of one writeup page as a shell script.

The commands are the page's ```bash blocks, in order. They are written for a
player's machine (in the lab's folder, default ports); `commands` maps them onto
the tester's network, which reaches the lab the way a player's tools do, and
`kit HOST` onto a hosted team's laptop: the student kit's ./scanner and
./agentctl, and the lab under its name HOST (INSTRUCTORS.md, Hosting a course).
`player` leaves them as a player copies them, for the Kali box.
`examples` reads what the commands printed and names the example answers that are not in it.
"""
import re
import sys
from pathlib import Path

HOST = "pipelyn.localhost"
MAP = [
    (f"http://{HOST}:5000", "http://registry:5000"),
    (f"{HOST}:5000", "registry:5000"),
    (f"http://{HOST}:", "http://proxy:"),
    (f"sftp://hr@{HOST}:", "sftp://hr@proxy:"),
    (f"sftp://{HOST}:", "sftp://proxy:"),
    ("docker compose run --rm agentctl", "agentctl"),
    ("docker compose run --rm scanner", "pipescan"),
]


def kit_map(host: str) -> list[tuple[str, str]]:
    return [(f"{HOST}:", f"{host}:"),
            ("docker compose run --rm agentctl", "./agentctl"),
            ("docker compose run --rm scanner", "./scanner")]


def commands(markdown: str, mapping: list[tuple[str, str]] = MAP) -> str:
    blocks = re.findall(r"^```bash\n(.*?)^```", markdown, re.S | re.M)
    script = "\n".join(blocks)
    for host, tester in mapping:
        script = script.replace(host, tester)
    return script


def flag_var(markdown: str) -> str:
    match = re.search(r"<!-- flag: (FLAG_\w+) -->", markdown)
    return match.group(1) if match else ""


def detections(markdown: str) -> str:
    """What the page's "Detect it" commands must show: one <!-- detect: text --> per line."""
    return "\n".join(re.findall(r"<!-- detect: (.+?) -->", markdown))


def same(line: str) -> str:
    """A line without what differs per lab or per run: flags' endings, tokens, keys, ids and numbers."""
    line = re.sub(r"\b(?=[a-f]*\d)[0-9a-f]+(?=(?:…|\.\.\.)$)", "", line)  # a secret cut short: 3f9c…
    line = re.sub(r"PIPE\{([a-z_]*?)_(?:…|[0-9a-f]+)\}", r"PIPE{\1}", line)
    line = re.sub(r"\beyJ[\w.-]+", "JWT", line)
    line = re.sub(r"\d+", "#", re.sub(r"[0-9a-f]{6,}", "H", line))
    return re.sub(r"\s+", " ", re.sub(r"pk_[0-9a-fH#_]+", "pk_H", line)).strip()


def wrong_examples(markdown: str, output: str) -> list[str]:
    """The lines of the page's example answers (```text) that its commands did not print. A line may
    be cut short with an ellipsis. ```shell blocks are for the lab's own machine: the tester does not
    run them, so their answer is left out."""
    markdown = re.sub(r"^```shell\n.*?^```\n(?:\n```text\n.*?^```\n)?", "", markdown, flags=re.S | re.M)
    printed = {same(line) for line in output.splitlines()}
    out = []
    for block in re.findall(r"^```text\n(.*?)^```", markdown, re.S | re.M):
        for line in block.splitlines():
            want = same(line)
            cut = want.rstrip("….") if want.endswith(("…", "...")) else None
            if want and want not in printed and not (cut is not None and any(p.startswith(cut) for p in printed)):
                out.append(line)
    return out


if __name__ == "__main__":
    page = Path(sys.argv[2]).read_text()
    mode = sys.argv[1]
    if mode == "examples":
        print("\n".join(wrong_examples(page, sys.stdin.read())))
    elif mode == "kit":
        print(commands(page, kit_map(sys.argv[3])))
    elif mode == "player":
        print(commands(page, []))
    else:
        print(flag_var(page) if mode == "flag" else detections(page) if mode == "detect" else commands(page))
