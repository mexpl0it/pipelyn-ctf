"""Pipelyn's CTFd plugin: the scoreboard as the players' hub and the facilitator's desk, and the
flag types of classroom mode.

The hub (templates/, hub.py):
- the start page (/) walks a player from account to board and links their lab;
- the menu leads to the start page, the challenges, the scoreboard and the lab guide;
- the sign-up and sign-in pages say what the account is for. A player signs up with a unique name
  and a password; CTFd's email address is filled in for them (no_email_needed), as nothing is
  ever mailed in the lab;
- the facilitator page (/admin/pipelyn, admins only) shows who is where and who is stuck, and how
  to handle the usual requests during a session.

Classroom mode: on the class scoreboard (ctfd/import.py with CLASS_TEAMS set) every challenge has
one flag per team: the team's flag as content, the team's id as data. A flag counts only for the
team it belongs to, so a flag handed on from another team is refused; `make classroom-copies` and
the facilitator page list such attempts (flag_copies).

On an open scoreboard (CLASS_OPEN=1) players make their own teams. Every challenge has one
`pipelyn_open` flag holding the flag's name; a team's flag is derived from CLASS_FLAG_SECRET and
the team's id (teamfile.py), and the team downloads its file for `make join` at /pipelyn/team-file.
The lab's own CTFd keeps CTFd's static flags and uses neither type.
"""
import functools
import hmac
import os
import re
import secrets
from datetime import datetime
from pathlib import Path

import yaml
from flask import Blueprint, Response, abort, redirect, render_template_string, request, url_for
from markupsafe import Markup
from werkzeug.datastructures import ImmutableMultiDict

from CTFd.models import Challenges, Flags, Hints, Solves, Submissions, Teams, Unlocks, Users
from CTFd.plugins import override_template, register_admin_plugin_menu_bar
from CTFd.plugins.flags import FLAG_CLASSES, BaseFlag
from CTFd.utils import get_config
from CTFd.utils.config.pages import build_markdown
from CTFd.utils.decorators import admins_only, authed_only
from CTFd.utils.scores import get_standings
from CTFd.utils.user import authed, get_current_team, get_current_user

from . import hub
from .teamfile import team_file, team_flag, team_name

ENV_EXAMPLE = Path("/opt/pipelyn-ctfd/env.example")
SPEC = Path("/opt/pipelyn-ctfd/challenges.yml")
TEMPLATES = Path(__file__).with_name("templates")
FLAG_TEMPLATES = {  # CTFd's admin shows the flag like a static one
    "create": "/plugins/flags/assets/static/create.html",
    "update": "/plugins/flags/assets/static/edit.html",
}


class TeamFlag(BaseFlag):
    name = "pipelyn_team"
    templates = FLAG_TEMPLATES

    @staticmethod
    def compare(flag, provided):
        team = get_current_team()
        if team is None or flag.data != str(team.id):
            return False
        return hmac.compare_digest(flag.content.encode(), provided.encode())


class OpenTeamFlag(BaseFlag):
    name = "pipelyn_open"
    templates = FLAG_TEMPLATES

    @staticmethod
    def compare(flag, provided):
        team, secret = get_current_team(), os.environ.get("CLASS_FLAG_SECRET", "")
        if team is None or not secret:
            return False
        return hmac.compare_digest(team_flag(secret, team.id, flag.content).encode(), provided.encode())


def load_spec() -> dict:
    """The story order, unlock order, findings and texts from challenges.yml."""
    spec = yaml.safe_load(SPEC.read_text()) if SPEC.exists() else {"ctf": {}, "challenges": []}
    ctf = spec.get("ctf", {})
    return {
        "order": [c["name"] for c in spec["challenges"]],
        "after": spec.get("after", {}),
        "findings": {c["name"]: c["finding"] for c in spec["challenges"] if c.get("finding")},
        "story": build_markdown(ctf.get("story", "")),
        "rules": build_markdown(ctf.get("rules", "")),
    }


def teams_mode() -> bool:
    return get_config("user_mode") == "teams"


def start_page() -> Markup:
    """The start page for whoever opens it: their steps, done or not, and their next challenge."""
    spec, env = load_spec(), os.environ
    mode, user = hub.mode(env), get_current_user() if authed() else None
    team = get_current_team() if user is not None and teams_mode() else None
    challenges = {c.name: c.id for c in Challenges.query.filter(Challenges.state != "hidden")}
    order = [name for name in spec["order"] if name in challenges]
    solved = set()
    if team is not None or (user is not None and not teams_mode()):
        mine = Solves.query.filter_by(team_id=team.id) if team is not None else Solves.query.filter_by(user_id=user.id)
        solved = {s.challenge.name for s in mine}
    after = spec["after"]
    next_name = next((n for n in order if n not in solved and (after.get(n) is None or after[n] in solved)), None)
    return Markup(render_template_string(
        (TEMPLATES / "start.html").read_text(),
        mode=mode, links=hub.lab_links(env), host=env.get("LAB_HOST", hub.DEFAULT_HOST),
        steps=hub.start_steps(mode, user is not None, team is not None, "Welcome" in solved),
        user=user, team=team, team_file=team_name(team.name, team.id) if team is not None else "",
        solved=len(solved & set(order)), total=len(order), next_name=next_name, next_id=challenges.get(next_name),
        welcome_id=challenges.get("Welcome"), story=spec["story"], rules=spec["rules"],
    ))


def flag_copies() -> list[str]:
    """Refused submissions of another team's flag, oldest first, one line each."""
    owner = {f.content: f for f in Flags.query.filter_by(type="pipelyn_team")}
    teams = {t.id: t.name for t in Teams.query}
    users = {u.id: u.name for u in Users.query}
    challenges = {c.id: c.name for c in Challenges.query}
    secret = os.environ.get("CLASS_FLAG_SECRET", "")
    open_flags = {f.content: f.challenge_id for f in Flags.query.filter_by(type="pipelyn_open")}
    out = []
    for s in Submissions.query.filter_by(type="incorrect").order_by(Submissions.date):
        provided = (s.provided or "").strip()
        flag = owner.get(provided)
        if flag is not None and flag.data != str(s.team_id):
            whose, challenge = int(flag.data), flag.challenge_id
        elif (m := re.fullmatch(r"PIPE\{([a-z0-9_]+)_[0-9a-f]{8}\}", provided)) and m[1] in open_flags and secret:
            whose = next((t for t in teams if t != s.team_id and team_flag(secret, t, m[1]) == provided), None)
            challenge = open_flags[m[1]]
            if whose is None:
                continue
        else:
            continue
        out.append(f"{s.date:%Y-%m-%d %H:%M}  {teams.get(s.team_id, '?')} ({users.get(s.user_id, '?')}) submitted "
                   f"{teams.get(whose, '?')}'s flag for {challenges.get(challenge, '?')}")
    return out


def no_email_needed(register):
    """CTFd's sign-up insists on an email address, but nothing is mailed in the lab: a sign-up
    without one gets a random address that nobody reads. The name stays unique (CTFd checks it)."""
    @functools.wraps(register)
    def view(*args, **kwargs):
        if request.method == "POST" and not request.form.get("email", "").strip():
            form = request.form.copy()
            form["email"] = f"player-{secrets.token_hex(8)}@players.pipelyn.lab"
            request.form = ImmutableMultiDict(form)
        return register(*args, **kwargs)
    return view


pipelyn = Blueprint("pipelyn", __name__)


@pipelyn.route("/pipelyn/team-file")
@authed_only
def download_team_file():
    """The signed-in player's team file, on an open scoreboard."""
    secret = os.environ.get("CLASS_FLAG_SECRET", "")
    if os.environ.get("CLASS_OPEN") != "1" or not secret:
        abort(404)
    team = get_current_team()
    if team is None:
        return redirect(url_for("teams.private"))
    text = team_file(secret, team.id, team.name, os.environ.get("CLASS_URL", ""), ENV_EXAMPLE.read_text())
    filename = f"pipelyn-{team_name(team.name, team.id)}.env"
    return Response(text, mimetype="text/plain",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"', "Cache-Control": "no-store"})


@pipelyn.route("/admin/pipelyn")
@admins_only
def facilitator():
    spec, env, teams = load_spec(), os.environ, teams_mode()
    mode = hub.mode(env)
    if teams:
        accounts = [{"id": t.id, "name": t.name, "members": len(t.members), "since": t.created}
                    for t in Teams.query.filter_by(banned=False, hidden=False)]
    else:
        accounts = [{"id": u.id, "name": u.name, "members": None, "since": u.created}
                    for u in Users.query.filter_by(type="user", banned=False, hidden=False)]
    account = (lambda row: row.team_id) if teams else (lambda row: row.user_id)
    solves = [(account(s), s.challenge.name, s.date) for s in Solves.query]
    hints = {h.id: h for h in Hints.query}
    unlocks = [(account(u), hints[u.target].challenge.name, hints[u.target].title == "Walkthrough")
               for u in Unlocks.query.filter_by(type="hints") if u.target in hints]
    scores = {row.account_id: int(row.score) for row in get_standings(admin=True)}
    table = hub.progress(spec["order"], spec["after"], accounts, solves, unlocks, scores, datetime.utcnow())
    states = [r["state"] for r in table["accounts"]]
    word = "team" if teams else "player"
    counts = (f"{len(states)} {word}s: " + ", ".join(f"{states.count(s)} {s}" for s in
              ("playing", "stuck", "done", "not started", "not joined") if states.count(s)) + "."
              if states else "")
    return render_template_string(
        (TEMPLATES / "facilitator.html").read_text(),
        mode=mode, url=env.get("CLASS_URL") or request.url_root.rstrip("/"), host=env.get("LAB_HOST", hub.DEFAULT_HOST),
        rows=table["accounts"], challenges=table["challenges"], findings=spec["findings"], after=spec["after"],
        copies=flag_copies() if mode != "lab" else [], teams=teams, word=word, counts=counts,
        stuck_minutes=hub.STUCK_AFTER // 60,
        admin_view="admin.teams_detail" if teams else "admin.users_detail", id_arg="team_id" if teams else "user_id",
    )


def load(app):
    FLAG_CLASSES[TeamFlag.name] = TeamFlag
    FLAG_CLASSES[OpenTeamFlag.name] = OpenTeamFlag
    app.register_blueprint(pipelyn)
    app.view_functions["auth.register"] = no_email_needed(app.view_functions["auth.register"])
    for name, file in (("components/navbar.html", "navbar.html"), ("register.html", "register.html"),
                       ("login.html", "login.html"), ("page.html", "page.html")):
        override_template(name, (TEMPLATES / file).read_text())
    app.jinja_env.globals.update(pipelyn_start=start_page, pipelyn_links=lambda: hub.lab_links(os.environ))
    register_admin_plugin_menu_bar("Facilitator", "/admin/pipelyn")
