"""Pipelyn's flag type for classroom mode: every team has its own flags.

On the class scoreboard (ctfd/import.py with CLASS_TEAMS set) every challenge has
one flag per team: the team's flag as content, the team's id as data. A flag
counts only for the team it belongs to, so a flag handed on from another team is
refused; `make classroom-copies` lists such attempts (ctfd/copies.py).
The lab's own CTFd keeps CTFd's static flags and does not use this type.
"""
import hmac

from CTFd.plugins.flags import FLAG_CLASSES, BaseFlag
from CTFd.utils.user import get_current_team


class TeamFlag(BaseFlag):
    name = "pipelyn_team"
    templates = {  # CTFd's admin shows the flag like a static one
        "create": "/plugins/flags/assets/static/create.html",
        "update": "/plugins/flags/assets/static/edit.html",
    }

    @staticmethod
    def compare(flag, provided):
        team = get_current_team()
        if team is None or flag.data != str(team.id):
            return False
        return hmac.compare_digest(flag.content.encode(), provided.encode())


def load(app):
    FLAG_CLASSES[TeamFlag.name] = TeamFlag
