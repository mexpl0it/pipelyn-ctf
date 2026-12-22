"""Pipelyn's flag types for classroom mode: every team has its own flags.

On the class scoreboard (ctfd/import.py with CLASS_TEAMS set) every challenge has
one flag per team: the team's flag as content, the team's id as data. A flag
counts only for the team it belongs to, so a flag handed on from another team is
refused; `make classroom-copies` lists such attempts (ctfd/copies.py).

On an open scoreboard (CLASS_OPEN=1) players make their own teams. Every
challenge has one `pipelyn_open` flag holding the flag's name; a team's flag is
derived from CLASS_FLAG_SECRET and the team's id (teamfile.py), and the team
downloads its file for `make join` at /pipelyn/team-file.
The lab's own CTFd keeps CTFd's static flags and uses neither type.
"""
import hmac
import os
from pathlib import Path

from flask import Blueprint, Response, abort, redirect, url_for

from CTFd.plugins.flags import FLAG_CLASSES, BaseFlag
from CTFd.utils.decorators import authed_only
from CTFd.utils.user import get_current_team

from .teamfile import team_file, team_flag, team_name

ENV_EXAMPLE = Path("/opt/pipelyn-ctfd/env.example")
TEMPLATES = {  # CTFd's admin shows the flag like a static one
    "create": "/plugins/flags/assets/static/create.html",
    "update": "/plugins/flags/assets/static/edit.html",
}


class TeamFlag(BaseFlag):
    name = "pipelyn_team"
    templates = TEMPLATES

    @staticmethod
    def compare(flag, provided):
        team = get_current_team()
        if team is None or flag.data != str(team.id):
            return False
        return hmac.compare_digest(flag.content.encode(), provided.encode())


class OpenTeamFlag(BaseFlag):
    name = "pipelyn_open"
    templates = TEMPLATES

    @staticmethod
    def compare(flag, provided):
        team, secret = get_current_team(), os.environ.get("CLASS_FLAG_SECRET", "")
        if team is None or not secret:
            return False
        return hmac.compare_digest(team_flag(secret, team.id, flag.content).encode(), provided.encode())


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


def load(app):
    FLAG_CLASSES[TeamFlag.name] = TeamFlag
    FLAG_CLASSES[OpenTeamFlag.name] = OpenTeamFlag
    app.register_blueprint(pipelyn)
