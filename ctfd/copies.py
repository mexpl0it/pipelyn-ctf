"""Lists submissions of another team's flag on the class scoreboard.

`make classroom-copies` runs this in the scoreboard's container. A wrong
submission that is some other team's flag means a flag was handed on: CTFd
refused it (ctfd/plugin), and this names who tried, whose flag it was and for
which challenge. On an open scoreboard the teams' flags are worked out again
from CLASS_FLAG_SECRET.
"""
import os
import re

from CTFd import create_app
from CTFd.models import Challenges, Flags, Submissions, Teams, Users
from CTFd.plugins.pipelyn.teamfile import team_flag


def main() -> None:
    app = create_app()
    with app.app_context():
        owner = {f.content: f for f in Flags.query.filter_by(type="pipelyn_team")}
        teams = {t.id: t.name for t in Teams.query}
        users = {u.id: u.name for u in Users.query}
        challenges = {c.id: c.name for c in Challenges.query}
        secret = os.environ.get("CLASS_FLAG_SECRET", "")
        open_flags = {f.content: f.challenge_id for f in Flags.query.filter_by(type="pipelyn_open")}
        found = 0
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
            found += 1
            print(f"{s.date:%Y-%m-%d %H:%M}  {teams.get(s.team_id, '?')} ({users.get(s.user_id, '?')}) submitted "
                  f"{teams.get(whose, '?')}'s flag for {challenges.get(challenge, '?')}")
        if not found:
            print("No team has tried another team's flag.")


if __name__ == "__main__":
    main()
