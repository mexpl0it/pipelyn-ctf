"""Set up CTFd for the Pipelyn CTF and sync its challenges from challenges.yml.

Runs in the ctfd container before CTFd starts (ctfd/start.sh), inside CTFd's app
context. Safe to re-run: the first run does CTFd's setup; every run brings the
challenges, flags, hints and unlock order in line with challenges.yml, matched
by name, without touching players, solves or unlocked hints.
"""
import os
from pathlib import Path

import yaml

from CTFd import create_app
from CTFd.cache import cache
from CTFd.models import Admins, Challenges, Flags, Hints, Pages, db
from CTFd.utils import get_config, set_config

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


def sync_challenges(spec: dict, urls: dict) -> None:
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


def main() -> None:
    spec = yaml.safe_load(SPEC.read_text())
    urls = lab_urls()
    app = create_app()
    with app.app_context():
        setup(spec["ctf"], urls)
        sync_index(spec["ctf"], urls)
        sync_challenges(spec, urls)
        db.session.commit()
        cache.clear()
        print(f"pipelyn: {len(spec['challenges'])} challenges in sync")


if __name__ == "__main__":
    main()
