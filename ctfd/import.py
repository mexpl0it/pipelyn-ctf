"""Set up CTFd for the Pipelyn CTF and sync its challenges from challenges.yml.

Runs in the ctfd container before CTFd starts (ctfd/start.sh), inside CTFd's app
context. Safe to re-run: the first run does CTFd's setup; every run brings the
challenges, flags, hints and unlock order in line with challenges.yml, matched
by name, without touching players, solves or unlocked hints.
"""
import json
import os
from pathlib import Path

import yaml

from CTFd import create_app
from CTFd.cache import cache
from CTFd.models import Admins, Challenges, Flags, Hints, Pages, db
from CTFd.utils import get_config, set_config
from CTFd.utils.crypto import verify_password

SPEC = Path(__file__).with_name("challenges.yml")


def lab_urls() -> dict:
    env, host = os.environ, os.environ.get("LAB_HOST", "pipelyn.localhost")
    return {
        "web": f"http://{host}:{env.get('PORT_WEB', '8080')}",
        "docs": f"http://{host}:{env.get('PORT_WEB', '8080')}/docs",
        "relay": f"http://{host}:{env.get('PORT_RELAY', '8443')}",
        "catcher": f"http://{host}:{env.get('PORT_CATCHER', '9000')}",
        "registry": f"{host}:{env.get('PORT_REGISTRY', '5000')}",
        "sftp": f"sftp://hr@{host}:{env.get('PORT_SFTP', '2222')}",
        "writeups": f"http://{host}:{env.get('PORT_WRITEUPS', '8001')}",
    }


def fill(text: str, urls: dict) -> str:
    for key, value in urls.items():
        text = text.replace("{" + key + "}", value)
    return text.strip()


def setup(ctf: dict, urls: dict) -> None:
    """CTFd's setup wizard, once."""
    if get_config("setup"):
        return
    for key, value in {
        "ctf_name": ctf["name"],
        "ctf_description": ctf["description"],
        "user_mode": "users",
        "challenge_visibility": "private",
        "registration_visibility": "public",
        "score_visibility": "public",
        "account_visibility": "public",
        "verify_emails": False,
        "ctf_theme": "core",
        "paused": False,
        "setup": True,
    }.items():
        set_config(key, value)
    db.session.add(Admins(name="admin", email="admin@pipelyn.lab", password=os.environ["CTFD_ADMIN_PASSWORD"],
                          type="admin", hidden=True))
    db.session.commit()


def sync_index(ctf: dict, urls: dict) -> None:
    page = Pages.query.filter_by(route="index").first() or Pages(route="index")
    page.title, page.content, page.format, page.draft = ctf["name"], fill(ctf["index"], urls), "markdown", False
    db.session.add(page)


def sync_admin() -> None:
    """The admin's password follows CTFD_ADMIN_PASSWORD in .env, also after it changes."""
    admin = Admins.query.filter_by(name="admin").first()
    password = os.environ["CTFD_ADMIN_PASSWORD"]
    if admin is not None and not verify_password(password, admin.password):
        admin.password = password  # the model hashes it


def sync_challenges(spec: dict, urls: dict) -> dict:
    existing = {c.name: c for c in Challenges.query.all()}
    by_name = {}
    for item in spec["challenges"]:
        ch = existing.get(item["name"]) or Challenges(name=item["name"], type="standard")
        ch.description = fill(item["description"], urls)
        ch.category, ch.value, ch.state, ch.max_attempts = item["category"], item["value"], "visible", 0
        db.session.add(ch)
        db.session.flush()
        by_name[item["name"]] = ch

        flags = Flags.query.filter_by(challenge_id=ch.id).order_by(Flags.id).all()
        flag = flags[0] if flags else Flags(challenge_id=ch.id)
        flag.type, flag.content, flag.data = "static", os.environ[item["flag"]], ""
        db.session.add(flag)
        for extra in flags[1:]:
            db.session.delete(extra)

        hints = Hints.query.filter_by(challenge_id=ch.id).order_by(Hints.id).all()
        for n, text in enumerate(item.get("hints", [])):
            hint = hints[n] if n < len(hints) else Hints(challenge_id=ch.id)
            hint.title, hint.type, hint.content = f"Hint {n + 1}", "standard", text
            hint.cost = round(item["value"] * (10, 25, 50)[n] / 100)
            db.session.add(hint)

    for name, ch in by_name.items():
        after = spec.get("after", {}).get(name)
        ch.requirements = {"prerequisites": [by_name[after].id], "anonymize": True} if after else None
    return by_name


def _hash_code(text: str) -> int:
    """String.prototype.hashCode of CTFd's theme, which names each category's row."""
    h = 0
    for ch in text:
        h = (h * 31 + ord(ch)) & 0xFFFFFFFF
    return h - (1 << 32) if h & 0x80000000 else h


# CTFd's core theme makes the category rows from the END of the challenge list and fills them
# from the start, so locked ("???") tiles would come first and Welcome last. This hook, which the
# theme calls before drawing, orders the board by the story and turns locked tiles into
# "Locked / after <challenge>" at the bottom. The locked challenge's own name stays hidden.
SORT_HOOK = """
window.BETA_sortChallenges = function (chals) {
  var cfg = JSON.parse(document.getElementById("pipelyn-board").textContent);
  var pos = {};
  cfg.order.forEach(function (name, i) { pos[name] = i; });
  var at = function (name) { return name in pos ? pos[name] : cfg.order.length; };
  var open = [], locked = [];
  chals.forEach(function (c) {
    if (c.type === "hidden") {
      var after = cfg.locked[String(c.id)];
      c.category = "Locked";
      c.name = "Locked";
      c.value = after ? "after " + after : "";
      c.after = at(after);
      locked.push(c);
    } else {
      open.push(c);
    }
  });
  open.sort(function (a, b) { return at(a.name) - at(b.name); });
  locked.sort(function (a, b) { return a.after - b.after || a.id - b.id; });
  var cats = [];
  open.forEach(function (c) { if (cats.indexOf(c.category) < 0) cats.push(c.category); });
  var out = locked.slice();
  cats.reverse().forEach(function (cat) {
    open.forEach(function (c) { if (c.category === cat) out.push(c); });
  });
  return out;
};
"""


def sync_theme(spec: dict, by_name: dict) -> None:
    after = spec.get("after", {})
    board = {
        "order": [item["name"] for item in spec["challenges"]],
        "locked": {str(by_name[name].id): prereq for name, prereq in after.items()},
    }
    css = (Path(__file__).parent / "theme.css").read_text()
    css = css.replace("LOCKED_ROW", f'[id="{_hash_code("Locked")}-row"]')
    data = json.dumps(board).replace("</", "<\\/")
    set_config("theme_header", f'<style id="pipelyn-theme">{css}</style>\n'
                               f'<script id="pipelyn-board" type="application/json">{data}</script>\n'
                               f"<script>{SORT_HOOK}</script>")


def main() -> None:
    spec = yaml.safe_load(SPEC.read_text())
    urls = lab_urls()
    app = create_app()
    with app.app_context():
        setup(spec["ctf"], urls)
        sync_admin()
        sync_index(spec["ctf"], urls)
        sync_theme(spec, sync_challenges(spec, urls))
        db.session.commit()
        cache.clear()
        print(f"pipelyn: {len(spec['challenges'])} challenges in sync")


if __name__ == "__main__":
    main()
