"""Two players bought Silent Scanner's walkthrough as a hint; one of them solved it. Then the update runs."""
import contextlib
import importlib.util
import sys

spec = importlib.util.spec_from_file_location("sync", "/opt/pipelyn-ctfd/import.py")  # ctfd/import.py
sync = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sync)


def update() -> None:
    with contextlib.redirect_stdout(sys.stderr):
        sync.main()


update()

from CTFd import create_app  # noqa: E402
from CTFd.models import Awards, Challenges, Hints, HintUnlocks, Solves, Users, db  # noqa: E402

fails = 0


def check(desc, got, want):
    global fails
    print(f"  {'ok  ' if got == want else 'FAIL'}  {desc}" + ("" if got == want else f": want {want!r}, got {got!r}"))
    fails += got != want


with contextlib.redirect_stdout(sys.stderr):
    app = create_app()
with app.app_context():
    ch = Challenges.query.filter_by(name="Silent Scanner").one()
    old = Hints(challenge_id=ch.id, title="Walkthrough", type="standard", content="the writeup", cost=75)
    players = [Users(name=n, email=f"{n}@players.lab", password="x") for n in ("reader", "solver")]
    db.session.add_all([old, *players])
    db.session.flush()
    for p in players:
        db.session.add_all([HintUnlocks(user_id=p.id, target=old.id),
                            Awards(user_id=p.id, name=old.name, value=-75, category="hints")])
    db.session.add(Solves(user_id=players[1].id, challenge_id=ch.id, ip="127.0.0.1", provided="x"))
    db.session.commit()

for again in ("", ", also when it starts again"):
    update()
    with app.app_context():
        from CTFd.plugins.pipelyn import WalkthroughUnlocks
        ch = Challenges.query.filter_by(name="Silent Scanner").one()
        ids = {u.name: u.id for u in Users.query}
        check(f"the walkthrough hint is gone{again}", [h.title for h in Hints.query.filter_by(challenge_id=ch.id)],
              ["Hint 1", "Hint 2", "Hint 3"])
        check(f"its readers keep the walkthrough{again}",
              sorted(u.user_id for u in WalkthroughUnlocks.query.filter_by(target=ch.id)), sorted((ids["reader"], ids["solver"])))
        check(f"who had not solved it gets the points back{again}", Awards.query.filter_by(user_id=ids["reader"]).count(), 0)
        check(f"who had solved it keeps the old deal{again}", [a.value for a in Awards.query.filter_by(user_id=ids["solver"])], [-75])
if not fails:
    print("  -- upgrade checks passed")
sys.exit(1 if fails else 0)
