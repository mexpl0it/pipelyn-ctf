"""The flags and the team file of a team that made itself, in an open class
(INSTRUCTORS.md, An open scoreboard).

A team's flag is derived from the class's secret and the team's id, so it is the
same every time and never stored; nobody can work out another team's flags
without the secret. Plain Python without CTFd: the plugin serves it and
tests/host/classroom.sh runs it.
"""
import hashlib
import hmac
import re


def flag_specs(env_example: str) -> tuple[dict[str, str], dict[str, str]]:
    """The flags of .env.example (FLAG_04 -> wrong_schedule), and the secrets that repeat one."""
    flags, refs = {}, {}
    for line in env_example.splitlines():
        if m := re.fullmatch(r"([A-Z0-9_]+)=@flag:([a-z0-9_]+)@", line.strip()):
            flags[m[1]] = m[2]
        elif m := re.fullmatch(r"([A-Z0-9_]+)=@ref:([A-Z0-9_]+)@", line.strip()):
            refs[m[1]] = m[2]
    return flags, {key: flag for key, flag in refs.items() if flag in flags}


def team_flag(secret: str, team_id: int, name: str) -> str:
    """PIPE{name_xxxxxxxx}: the lab's flag format, for this team."""
    mac = hmac.new(secret.encode(), f"{team_id}:{name}".encode(), hashlib.sha256).hexdigest()
    return f"PIPE{{{name}_{mac[:8]}}}"


def team_name(name: str, team_id: int) -> str:
    """The team's name as a plain value for .env."""
    plain = re.sub(r"[^A-Za-z0-9_.-]+", "-", name).strip("-.")[:40]
    return plain or f"team-{team_id}"


def team_file(secret: str, team_id: int, name: str, scoreboard: str, env_example: str) -> str:
    """The team file for `make join`: the same keys as an instructor's team file."""
    flags, refs = flag_specs(env_example)
    values = {key: team_flag(secret, team_id, flag) for key, flag in flags.items()}
    team = team_name(name, team_id)
    lines = [
        f"# Pipelyn: the flags of team {team}, from the scoreboard at {scoreboard}.",
        "# In your lab: make join TEAM=<this file>. Then submit flags on the scoreboard, in your team.",
        f"CLASS_TEAM={team}",
        "CLASS_TEAM_PASSWORD=",
        f"CLASS_SCOREBOARD={scoreboard}",
    ]
    lines += [f"{key}={value}" for key, value in values.items()]
    lines += [f"{key}={values[flag]}" for key, flag in refs.items()]
    return "\n".join(lines) + "\n"
