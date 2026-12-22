"""Print the player's commands of one writeup page as a shell script.

The commands are the page's ```bash blocks, in order. They are written for a
player's machine (in the lab's folder, default ports); this maps them onto the
tester's network, which reaches the lab the way a player's tools do.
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


def commands(markdown: str) -> str:
    blocks = re.findall(r"^```bash\n(.*?)^```", markdown, re.S | re.M)
    script = "\n".join(blocks)
    for host, tester in MAP:
        script = script.replace(host, tester)
    return script


def flag_var(markdown: str) -> str:
    match = re.search(r"<!-- flag: (FLAG_\w+) -->", markdown)
    return match.group(1) if match else ""


def detections(markdown: str) -> str:
    """What the page's "Detect it" commands must show: one <!-- detect: text --> per line."""
    return "\n".join(re.findall(r"<!-- detect: (.+?) -->", markdown))


if __name__ == "__main__":
    page = Path(sys.argv[2]).read_text()
    mode = sys.argv[1]
    print(flag_var(page) if mode == "flag" else detections(page) if mode == "detect" else commands(page))
