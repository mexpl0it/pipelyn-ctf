"""Pipelyn's CTFd plugin: the scoreboard as the players' hub and the facilitator's desk, and the
flag types of classroom mode.

The hub (templates/, hub.py):
- the start page (/) walks a player from account to board and links their lab;
- the menu leads to the start page, the challenges, the scoreboard and the lab guide;
- the sign-up and sign-in pages say what the account is for. A player signs up with a unique name
  and a password; CTFd's email address is filled in for them (no_email_needed), as nothing is
  ever mailed in the lab;
- the facilitator page (/admin/pipelyn, admins only) shows who is where and who is stuck, and how
  to handle the usual requests during a session; next to it is INSTRUCTORS.md as a page.

The story (/pipelyn/story): what a player walks through before they start, once per person. Until then
/challenges leads to it (story_first). It is an introduction, not a lock: the API does not ask for it.

The walkthroughs (/pipelyn/walkthrough/<challenge id>, walkthrough.py): a challenge played step by
step, from its writeup. Opening one is free, for a player who is stuck may have no points; a solve
after that counts for 0 points in all (Challenge). Reading one after your own solve changes nothing.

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
import importlib.util
import os
import re
import secrets
from datetime import datetime
from pathlib import Path

import yaml
from flask import Blueprint, Response, abort, jsonify, redirect, render_template_string, request, url_for
from markupsafe import Markup
from werkzeug.datastructures import ImmutableMultiDict

from CTFd.models import (Awards, Challenges, Flags, Hints, HintUnlocks, Solves, Submissions, Teams, Unlocks,
                         Users, db)
from CTFd.cache import clear_standings
from CTFd.plugins import override_template, register_admin_plugin_menu_bar
from CTFd.plugins.challenges import CHALLENGE_CLASSES, CTFdStandardChallenge
from CTFd.plugins.flags import FLAG_CLASSES, BaseFlag
from CTFd.utils import get_config, markdown
from CTFd.utils.config.pages import build_markdown
from CTFd.utils.decorators import admins_only, authed_only, during_ctf_time_only
from CTFd.utils.decorators.visibility import check_score_visibility
from CTFd.utils.scores import get_standings
from CTFd.utils.user import authed, get_current_team, get_current_user, is_admin

from . import hub, walkthrough
from .teamfile import team_file, team_flag, team_name

ENV_EXAMPLE = Path("/opt/pipelyn-ctfd/env.example")
SPEC = Path("/opt/pipelyn-ctfd/challenges.yml")
WRITEUPS = Path("/opt/pipelyn-ctfd/writeups")
GUIDE = Path("/opt/pipelyn-ctfd/INSTRUCTORS.md")
OLD_REPORT = Path("/opt/pipelyn-ctfd/old-pentest-report.md")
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


class WalkthroughUnlocks(Unlocks):
    """A walkthrough opened before its challenge was solved; its target is the challenge."""
    __mapper_args__ = {"polymorphic_identity": "walkthroughs"}


class StoryUnlocks(Unlocks):
    """A player who finished the story; it has no target."""
    __mapper_args__ = {"polymorphic_identity": "story"}


class Challenge(CTFdStandardChallenge):
    """CTFd's standard challenge, except that a solve with its walkthrough open counts for nothing
    (walkthrough_points in challenges.yml): an award next to the solve takes the points back."""

    @classmethod
    def solve(cls, user, team, challenge, request):
        super().solve(user, team, challenge, request)
        if WalkthroughUnlocks.query.filter_by(target=challenge.id, account_id=user.account_id).first() is None:
            return
        paid = sum(h.cost or 0 for h in Hints.query.filter_by(challenge_id=challenge.id).join(
            HintUnlocks, HintUnlocks.target == Hints.id).filter(HintUnlocks.account_id == user.account_id))
        points = hub.take_back(challenge.value, paid, load_spec()["walkthrough_points"])
        if points:
            db.session.add(Awards(
                user_id=user.id, team_id=team.id if team else None, value=-points, category="walkthrough",
                name=f"Walkthrough: {challenge.name}"[:80],
                description="Solved with its walkthrough open; hints that were paid for are taken into account."))
            db.session.commit()


def load_spec() -> dict:
    """The story order, unlock order, findings and texts from challenges.yml."""
    spec = yaml.safe_load(SPEC.read_text()) if SPEC.exists() else {"ctf": {}, "challenges": []}
    ctf = spec.get("ctf", {})
    return {
        "order": [c["name"] for c in spec["challenges"]],
        "after": spec.get("after", {}),
        "findings": {c["name"]: c["finding"] for c in spec["challenges"] if c.get("finding")},
        "writeups": {c["name"]: c["writeup"] for c in spec["challenges"] if c.get("writeup")},
        "report": {c["name"]: c["report"] for c in spec["challenges"] if c.get("report")},
        "walkthrough_points": int(spec.get("walkthrough_points", 0)),
        "story_first": bool(spec.get("story_first", True)),
        "story": build_markdown(ctf.get("story", "")),
        "rules": build_markdown(ctf.get("rules", "")),
    }


def teams_mode() -> bool:
    return get_config("user_mode") == "teams"


def story_read(user) -> bool | None:
    """Whether this person is past the story: finished it, or already solved something themselves.
    None when challenges.yml switches it off."""
    if not load_spec()["story_first"]:
        return None
    if user is None:
        return False
    return is_admin() or any(kind.query.filter_by(user_id=user.id).first() is not None for kind in (StoryUnlocks, Solves))


def story_first(listing):
    """The challenges, but the story first. A player without a team makes or joins one before that."""
    @functools.wraps(listing)
    def view(*args, **kwargs):
        if authed() and (not teams_mode() or get_current_team() is not None) and story_read(get_current_user()) is False:
            return redirect(url_for("pipelyn.story"))
        return listing(*args, **kwargs)
    return view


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
    started = user is not None and story_read(user) is not False  # the story shows the report first
    card = hub.report_card(hub.report_results(OLD_REPORT.read_text()), spec["report"], solved) if started else []
    return Markup(render_template_string(
        (TEMPLATES / "start.html").read_text(), card=card,
        mode=mode, links=hub.lab_links(env), host=env.get("LAB_HOST", hub.DEFAULT_HOST),
        steps=hub.start_steps(mode, user is not None, team is not None, "Welcome" in solved, story_read(user)),
        user=user, team=team, team_file=team_name(team.name, team.id) if team is not None else "",
        solved=len(solved & set(order)), total=len(order), next_name=next_name, next_id=challenges.get(next_name),
        welcome_id=challenges.get("Welcome"), story=spec["story"], rules=spec["rules"],
        walkthrough_points=spec["walkthrough_points"],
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


def lab_addresses(text: str) -> str:
    """A writeup with the lab's own name and ports, as the writeup site shows it (writeups/serve.py),
    and on a hosted course with the tools of the team's kit."""
    spec = importlib.util.spec_from_file_location("pipelyn_serve", "/opt/pipelyn-ctfd/serve.py")
    serve = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(serve)
    text = serve.rewrite(text, *serve.addresses(os.environ))
    if hub.mode(os.environ) == "hosted":
        for tool in ("scanner", "agentctl"):
            text = text.replace(f"docker compose run --rm {tool}", f"./{tool}")
    return text


def steps_of(page: str, ids: dict) -> dict:
    """A writeup's steps, ready for the template: {title, summary, parts: [{name, steps}], count}."""
    links, by_page = hub.lab_links(os.environ), {w: ids[n] for n, w in load_spec()["writeups"].items() if n in ids}

    def other_page(m: re.Match) -> str:
        if m[1] in by_page:
            return "](" + url_for("pipelyn.play_walkthrough", challenge_id=by_page[m[1]]) + ")"
        return f"]({links['files']}/player/generated/notes-mila.md)"  # 00-welcome: Mila's notes

    def prose(text: str) -> Markup:
        return Markup(markdown(hub.link_files(re.sub(r"\]\(([\w-]+)\.md\)", other_page, text), links["files"])))

    played = walkthrough.parse(lab_addresses((WRITEUPS / f"{page}.md").read_text()))
    parts, count = [], 0
    for step in played["steps"]:
        if not parts or parts[-1]["name"] != step["part"]:
            parts.append({"name": step["part"], "steps": []})
        count += 1
        items = []
        for block in step["blocks"]:
            kind = block["kind"]
            if kind == "text" and items and items[-1]["kind"] == "answer":
                items[-1]["notes"].append(prose(block["text"]))  # what the answer says, shown with it
            elif kind == "text":
                items.append({"kind": kind, "html": prose(block["text"])})
            elif kind == "answer":
                text = str(Markup.escape(block["text"].rstrip("\n")))
                items.append({"kind": kind, "notes": [], "html": Markup(walkthrough.FLAG.sub(r"<mark>\g<0></mark>", text))})
            elif kind == "code":
                lines = block["text"].rstrip("\n").split("\n")
                last = block["start"] + len(lines) - 1
                known = hub.FILE_NAME.fullmatch(f"`{block['path']}`")
                items.append({"kind": kind, "path": block["path"],
                              "url": f"{links['files']}/{block['path']}#L{block['start']}-L{last}" if known else None,
                              "lines": [(n, line, n in block["marked"]) for n, line in enumerate(lines, block["start"])]})
            else:
                items.append({"kind": kind, "text": block["text"].rstrip("\n")})
        parts[-1]["steps"].append({"n": count, "title": prose_line(step["title"]), "blocks": items, "flag": step["flag"]})
    after = [(title, plain_code(prose(text))) for title, text in played["after"]]
    return {"title": played["title"], "summary": prose(played["summary"]), "parts": parts, "count": count, "after": after}


def plain_code(page: str) -> Markup:
    """Code blocks without CTFd's highlighter, and a diff with its lines marked."""
    # Worst code I've ever seen an AI write. It wraps the text in a tag by using the text as the
    # glue between the opening and the closing tag. It works. I hate that it works.
    def lines(m: re.Match) -> str:
        return "".join(f'<span class="{ {"+": "pl-add", "-": "pl-del"}[line[0]] }">{line}\n</span>' if line[:1] in "+-" and line else f"{line}\n"
                       for line in m[1].rstrip("\n").split("\n")).join(('<code class="nohighlight">', "</code>"))
    page = re.sub(r'<code class="language-diff">(.*?)</code>', lines, page, flags=re.S)
    return Markup(re.sub(r'<code class="language-\w+">', '<code class="nohighlight">', page))


def prose_line(text: str) -> Markup:
    """A heading's Markdown without the paragraph around it."""
    return Markup(re.sub(r"^<p>|</p>\s*$", "", markdown(text or "")))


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


@pipelyn.route("/pipelyn/story", methods=["GET", "POST"])
def story():
    """The story before the challenges, for anyone to read; POST finishes it."""
    spec, user = load_spec(), get_current_user() if authed() else None
    read = story_read(user)
    if request.method == "POST":
        if user is None:
            return redirect(url_for("auth.login"))
        if read is False:
            db.session.add(StoryUnlocks(user_id=user.id, team_id=user.team_id))
            db.session.commit()
        return redirect(url_for("views.static_html", route="/"))
    return render_template_string(
        (TEMPLATES / "story.html").read_text(), links=hub.lab_links(os.environ), rules=spec["rules"],
        state="visitor" if user is None else "new" if read is False else "read", findings=len(spec["findings"]),
        keep=spec["walkthrough_points"], report=Markup(markdown(OLD_REPORT.read_text())))


@pipelyn.route("/pipelyn/walkthrough/<int:challenge_id>", methods=["GET", "POST"])
@during_ctf_time_only
@authed_only
def play_walkthrough(challenge_id: int):
    """A challenge's walkthrough. Before a player's own solve it asks first: POST opens it."""
    spec, user = load_spec(), get_current_user()
    challenge = Challenges.query.filter(Challenges.id == challenge_id, Challenges.state != "hidden").first_or_404()
    page = spec["writeups"].get(challenge.name)
    if page is None:
        abort(404)
    ids = {c.name: c.id for c in Challenges.query}
    state = "admin" if is_admin() else None
    if state is None:
        if user.account_id is None:
            return redirect(url_for("teams.private"))
        solved = {s.challenge_id for s in Solves.query.filter_by(account_id=user.account_id)}
        if not set((challenge.requirements or {}).get("prerequisites", [])) <= solved:
            abort(403, description=f"{challenge.name} is still locked, so its walkthrough is too.")
        opened = WalkthroughUnlocks.query.filter_by(target=challenge.id, account_id=user.account_id).first()
        if opened is None and challenge.id not in solved and request.method == "POST":
            opened = WalkthroughUnlocks(user_id=user.id, team_id=user.team_id, target=challenge.id)
            db.session.add(opened)
            db.session.commit()
        state = "opened" if opened is not None else "solved" if challenge.id in solved else "closed"
    if request.method == "POST":
        return redirect(url_for("pipelyn.play_walkthrough", challenge_id=challenge.id))
    return render_template_string(
        (TEMPLATES / "walkthrough.html").read_text(), challenge=challenge, state=state, walk=steps_of(page, ids), teams=teams_mode(),
        hosted=hub.mode(os.environ) == "hosted", points=round(challenge.value * spec["walkthrough_points"] / 100))


@pipelyn.route("/pipelyn/code")
@authed_only
def faulty_code():
    """The lines behind every finding: once a player solved it or opened its walkthrough."""
    spec, user = load_spec(), get_current_user()
    ids = {c.name: c.id for c in Challenges.query.filter(Challenges.state != "hidden")}
    seen = set()
    if user.account_id is not None:
        seen = {s.challenge_id for s in Solves.query.filter_by(account_id=user.account_id)}
        seen |= {u.target for u in WalkthroughUnlocks.query.filter_by(account_id=user.account_id)}
    findings = []
    for name in spec["order"]:
        if name not in ids or name not in spec["findings"] or name not in spec["writeups"]:
            continue
        shown = is_admin() or ids[name] in seen
        walk = steps_of(spec["writeups"][name], ids) if shown else None
        findings.append({"name": name, "id": ids[name], "shown": shown, "summary": walk["summary"] if walk else "",
                         # Three for-loops in a trench coat, pretending to be a list.
                         "code": [b for part in walk["parts"] for step in part["steps"] for b in step["blocks"]
                                  if b["kind"] == "code"] if walk else []})
    return render_template_string((TEMPLATES / "code.html").read_text(), findings=findings,
                                  links=hub.lab_links(os.environ), teams=teams_mode())


@pipelyn.route("/pipelyn/walkthroughs")
@check_score_visibility
def walkthroughs_read():
    """{account id: [challenges whose walkthrough was opened before the solve]}, for the scoreboard."""
    names, out = {c.id: c.name for c in Challenges.query}, {}
    hidden = {a.id for a in (Teams if teams_mode() else Users).query.filter_by(hidden=True)}
    for u in WalkthroughUnlocks.query.order_by(WalkthroughUnlocks.id):
        if u.target in names and u.account_id not in hidden:
            out.setdefault(str(u.account_id), {})[names[u.target]] = None  # once, also if teammates opened it together
    return jsonify({account: list(read) for account, read in out.items()})


@pipelyn.route("/admin/pipelyn/walkthrough/undo", methods=["POST"])
@admins_only
def undo_walkthrough():
    """Takes back that a player or team opened a walkthrough: the challenge counts again."""
    account, challenge = request.form.get("account", type=int), request.form.get("challenge", type=int)
    row = Challenges.query.filter_by(id=challenge).first_or_404()
    for kind, which in ((WalkthroughUnlocks, {"target": row.id}),
                        (Awards, {"category": "walkthrough", "name": f"Walkthrough: {row.name}"[:80]})):
        for found in kind.query.filter_by(account_id=account, **which):
            db.session.delete(found)
    db.session.commit()
    clear_standings()
    return redirect(url_for("pipelyn.facilitator") + "#opened")


@pipelyn.route("/admin/pipelyn/guide")
@admins_only
def guide():
    """INSTRUCTORS.md, with its sections linkable the way GitHub does it."""
    page = markdown(GUIDE.read_text())
    page = re.sub(r'<a href="README\.md(#[\w-]*)?">', lambda m: f'<a href="{hub.lab_links(os.environ)["files"]}/README.md{m[1] or ""}">', page)

    def heading(m: re.Match) -> str:
        slug = re.sub(r"[^\w\- ]", "", re.sub(r"<[^>]+>", "", m[2]).lower()).strip().replace(" ", "-")
        return f'<h{m[1]} id="{slug}">{m[2]}</h{m[1]}>'
    return render_template_string((TEMPLATES / "guide.html").read_text(),
                                  page=Markup(re.sub(r"<h([1-4])>(.*?)</h\1>", heading, page, flags=re.S)))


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
    names = {c.id: c.name for c in Challenges.query}
    unlocks = [(account(u), hints[u.target].challenge.name, False) for u in HintUnlocks.query if u.target in hints]
    unlocks += [(who, names[cid], True) for who, cid in {(account(u), u.target) for u in WalkthroughUnlocks.query} if cid in names]
    # Three variables, one line, zero mercy.
    known, done, opened = {a["id"]: a["name"] for a in accounts}, {(who, name) for who, name, _ in solves}, {}
    for u in WalkthroughUnlocks.query.order_by(WalkthroughUnlocks.id):
        if account(u) in known and u.target in names:
            opened.setdefault((account(u), u.target), {
                "account": account(u), "name": known[account(u)], "challenge": u.target, "title": names[u.target],
                "at": u.date, "solved": (account(u), names[u.target]) in done})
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
        stuck_minutes=hub.STUCK_AFTER // 60, walks={n: i for i, n in names.items() if n in spec["writeups"]},
        keep=spec["walkthrough_points"], opened=list(opened.values()),
        admin_view="admin.teams_detail" if teams else "admin.users_detail", id_arg="team_id" if teams else "user_id",
    )


def load(app):
    FLAG_CLASSES[TeamFlag.name] = TeamFlag
    FLAG_CLASSES[OpenTeamFlag.name] = OpenTeamFlag
    CHALLENGE_CLASSES[Challenge.id] = Challenge
    app.register_blueprint(pipelyn)
    app.view_functions["challenges.listing"] = story_first(app.view_functions["challenges.listing"])
    app.view_functions["auth.register"] = no_email_needed(app.view_functions["auth.register"])
    for name, file in (("components/navbar.html", "navbar.html"), ("register.html", "register.html"),
                       ("login.html", "login.html"), ("page.html", "page.html")):
        override_template(name, (TEMPLATES / file).read_text())
    app.jinja_env.globals.update(pipelyn_start=start_page, pipelyn_links=lambda: hub.lab_links(os.environ))
    register_admin_plugin_menu_bar("Facilitator", "/admin/pipelyn")
