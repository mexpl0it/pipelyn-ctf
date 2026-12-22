"""Lists submissions of another team's flag on the class scoreboard.

`make classroom-copies` runs this in the scoreboard's container. A wrong
submission that is some other team's flag means a flag was handed on: CTFd
refused it (ctfd/plugin), and this names who tried, whose flag it was and for
which challenge.
"""
from CTFd import create_app
from CTFd.models import Challenges, Flags, Submissions, Teams, Users


def main() -> None:
    app = create_app()
    with app.app_context():
        owner = {f.content: f for f in Flags.query.filter_by(type="pipelyn_team")}
        teams = {t.id: t.name for t in Teams.query}
        users = {u.id: u.name for u in Users.query}
        challenges = {c.id: c.name for c in Challenges.query}
        found = 0
        for s in Submissions.query.filter_by(type="incorrect").order_by(Submissions.date):
            flag = owner.get((s.provided or "").strip())
            if flag is None or flag.data == str(s.team_id):
                continue
            found += 1
            print(f"{s.date:%Y-%m-%d %H:%M}  {teams.get(s.team_id, '?')} ({users.get(s.user_id, '?')}) submitted "
                  f"{teams.get(int(flag.data), '?')}'s flag for {challenges.get(flag.challenge_id, '?')}")
        if not found:
            print("No team has tried another team's flag.")


if __name__ == "__main__":
    main()
