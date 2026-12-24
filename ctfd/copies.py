"""Lists submissions of another team's flag on the class scoreboard.

`make classroom-copies` runs this in the scoreboard's container. A wrong
submission that is some other team's flag means a flag was handed on: CTFd
refused it (ctfd/plugin), and this names who tried, whose flag it was and for
which challenge. On an open scoreboard the teams' flags are worked out again
from CLASS_FLAG_SECRET. The facilitator page shows the same list
(ctfd/plugin/__init__.py, flag_copies).
"""
from CTFd import create_app


def main() -> None:
    app = create_app()
    with app.app_context():
        from CTFd.plugins.pipelyn import flag_copies  # parts of CTFd only load inside its app
        print("\n".join(flag_copies()) or "No team has tried another team's flag.")


if __name__ == "__main__":
    main()
