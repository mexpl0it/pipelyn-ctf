"""Set up CTFd for the Pipelyn CTF and sync its challenges from challenges.yml.

Runs in the ctfd container before CTFd starts (ctfd/start.sh), inside CTFd's app
context. Safe to re-run: the first run does CTFd's setup; every run brings the
challenges, flags, hints and unlock order in line with challenges.yml, matched
by name, without touching players, solves or unlocked hints.

With CLASS_TEAMS set this is a class scoreboard (scripts/classroom.sh): CTFd in
teams mode with the class's teams, and every challenge has one flag per team
(ctfd/plugin), taken from TEAM_<NN>_<FLAG KEY> instead of the lab's own flags.
With CLASS_OPEN=1 it is an open scoreboard: players make their own teams, and
every challenge has one flag that is worked out per team (ctfd/plugin/teamfile.py).
"""
import json
import os
from pathlib import Path

import yaml

from CTFd import create_app
from CTFd.cache import cache
from CTFd.models import Admins, Challenges, Flags, Hints, Pages, Teams, db
from CTFd.utils import get_config, set_config
from CTFd.utils.crypto import verify_password

SPEC = Path(__file__).with_name("challenges.yml")
CLASS_TEAMS = os.environ.get("CLASS_TEAMS", "").split()
CLASS_OPEN = os.environ.get("CLASS_OPEN") == "1"
CLASS_NOTE = """
**This is your class's scoreboard.** Register, then join your team with the name and password
from your team's file. Your lab runs on your own machine with your team's flags
(`make join TEAM=<your team file>`), and the links below open it. A flag counts only for
the team it belongs to.
"""
OPEN_NOTE = """
**This is an open scoreboard.** Register, then make a team (or join one with the password its
maker gave you). Your lab runs on your own machine: download [your team's file](/pipelyn/team-file)
and run `make join TEAM=<that file>` in the lab, so it hands out your team's flags. A flag counts
only for the team it belongs to. Nobody checks how you got a flag: play fair.
"""
ENV_EXAMPLE = Path("/opt/pipelyn-ctfd/env.example")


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
        "user_mode": "teams" if CLASS_TEAMS or CLASS_OPEN else "users",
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
    index = fill(ctf["index"], urls)
    if CLASS_TEAMS or CLASS_OPEN:  # after the title
        title, _, rest = index.partition("\n")
        index = f"{title}\n{OPEN_NOTE if CLASS_OPEN else CLASS_NOTE}\n{rest}"
    page.title, page.content, page.format, page.draft = ctf["name"], index, "markdown", False
    db.session.add(page)


def sync_admin() -> None:
    """The admin's password follows CTFD_ADMIN_PASSWORD in .env, also after it changes."""
    admin = Admins.query.filter_by(name="admin").first()
    password = os.environ["CTFD_ADMIN_PASSWORD"]
    if admin is not None and not verify_password(password, admin.password):
        admin.password = password  # the model hashes it


def team_prefix(name: str) -> str:
    """team-01 -> TEAM_01_, the prefix of the team's settings in scoreboard.env."""
    return name.upper().replace("-", "_") + "_"


def sync_teams() -> dict:
    """The class's teams with their passwords. Players join them; they cannot make their own."""
    teams = {}
    for name in CLASS_TEAMS:
        password = os.environ[team_prefix(name) + "PASSWORD"]
        team = Teams.query.filter_by(name=name).first()
        if team is None:
            team = Teams(name=name, password=password)  # the model hashes it
        elif not verify_password(password, team.password):
            team.password = password
        db.session.add(team)
        teams[name] = team
    db.session.flush()
    set_config("team_creation", False)
    return teams


def flag_list(item: dict, teams: dict) -> list[tuple[str, str, str]]:
    """(type, content, data) of a challenge's flags: the lab's own, one per team of the class,
    or on an open scoreboard the flag's name, from which each team's flag is worked out."""
    if CLASS_OPEN:
        from CTFd.plugins.pipelyn.teamfile import flag_specs
        return [("pipelyn_open", flag_specs(ENV_EXAMPLE.read_text())[0][item["flag"]], "")]
    if not teams:
        return [("static", os.environ[item["flag"]], "")]
    return [("pipelyn_team", os.environ[team_prefix(name) + item["flag"]], str(team.id)) for name, team in teams.items()]


def hint_list(item: dict, spec: dict, urls: dict) -> list[tuple[str, str, int]]:
    """(title, content, cost) of a challenge's hints: three hints, then its walkthrough."""
    value = item["value"]
    out = [(f"Hint {n + 1}", text, round(value * (10, 25, 50)[n] / 100)) for n, text in enumerate(item.get("hints", []))]
    if item.get("writeup"):
        url = f"{urls['writeups']}/{item['writeup']}.html"
        out.append(("Walkthrough", f"Every step from start to flag, as commands with their responses: [the walkthrough]({url})",
                    round(value * spec["walkthrough_cost"] / 100)))
    return out


def sync_challenges(spec: dict, urls: dict, teams: dict) -> tuple[dict, dict]:
    """Returns the challenges by name, and the walkthrough hints' ids with their challenge."""
    existing = {c.name: c for c in Challenges.query.all()}
    by_name, walkthroughs = {}, {}
    for item in spec["challenges"]:
        ch = existing.get(item["name"]) or Challenges(name=item["name"], type="standard")
        ch.description = fill(item["description"], urls)
        ch.category, ch.value, ch.state, ch.max_attempts = item["category"], item["value"], "visible", 0
        db.session.add(ch)
        db.session.flush()
        by_name[item["name"]] = ch

        flags = Flags.query.filter_by(challenge_id=ch.id).order_by(Flags.id).all()
        wanted_flags = flag_list(item, teams)
        for n, (kind, content, data) in enumerate(wanted_flags):
            flag = flags[n] if n < len(flags) else Flags(challenge_id=ch.id)
            flag.type, flag.content, flag.data = kind, content, data
            db.session.add(flag)
        for extra in flags[len(wanted_flags):]:
            db.session.delete(extra)

        hints = Hints.query.filter_by(challenge_id=ch.id).order_by(Hints.id).all()
        wanted = hint_list(item, spec, urls)
        for n, (title, content, cost) in enumerate(wanted):
            hint = hints[n] if n < len(hints) else Hints(challenge_id=ch.id)
            hint.title, hint.type, hint.content, hint.cost = title, "standard", content, cost
            db.session.add(hint)
            if title == "Walkthrough":
                db.session.flush()
                walkthroughs[str(hint.id)] = item["name"]
        for extra in hints[len(wanted):]:
            db.session.delete(extra)

    for name, ch in by_name.items():
        after = spec.get("after", {}).get(name)
        ch.requirements = {"prerequisites": [by_name[after].id], "anonymize": True} if after else None
    return by_name, walkthroughs


def _hash_code(text: str) -> int:
    """String.prototype.hashCode of CTFd's theme, which names each category's row."""
    h = 0
    for ch in text:
        h = (h * 31 + ord(ch)) & 0xFFFFFFFF
    return h - (1 << 32) if h & 0x80000000 else h


# CTFd's core theme makes the category rows from the END of the challenge list and fills them
# from the start, so locked ("???") tiles would come first and Welcome last. This hook, which the
# theme calls before drawing, orders the board by the story and turns locked tiles into
# "Locked / after <challenge>" at the bottom. The locked challenge's own name stays hidden.
SORT_HOOK = """
window.BETA_sortChallenges = function (chals) {
  var cfg = JSON.parse(document.getElementById("pipelyn-board").textContent);
  var pos = {};
  cfg.order.forEach(function (name, i) { pos[name] = i; });
  var at = function (name) { return name in pos ? pos[name] : cfg.order.length; };
  var open = [], locked = [];
  chals.forEach(function (c) {
    if (c.type === "hidden") {
      var after = cfg.locked[String(c.id)];
      c.category = "Locked";
      c.name = "Locked";
      c.value = after ? "after " + after : "";
      c.after = at(after);
      locked.push(c);
    } else {
      open.push(c);
    }
  });
  open.sort(function (a, b) { return at(a.name) - at(b.name); });
  locked.sort(function (a, b) { return a.after - b.after || a.id - b.id; });
  var cats = [];
  open.forEach(function (c) { if (cats.indexOf(c.category) < 0) cats.push(c.category); });
  var out = locked.slice();
  cats.reverse().forEach(function (cat) {
    open.forEach(function (c) { if (c.category === cat) out.push(c); });
  });
  return out;
};
"""


# Walkthroughs are hints to CTFd. This names their buttons, and adds a column to the scoreboard
# with each player's (or, on a class scoreboard, each team's) number of walkthroughs: CTFd
# records every unlock as a public award "Hint <id>" with the cost as a negative value.
WALKTHROUGHS = r"""
(function () {
  var cfg = function () { return JSON.parse(document.getElementById("pipelyn-board").textContent); };
  var walk = function (id) { return Object.prototype.hasOwnProperty.call(cfg().walkthroughs, String(id)); };
  function nameButtons(root) {
    root.querySelectorAll(".load-hint[data-hint-id]").forEach(function (btn) {
      if (btn.classList.contains("pl-walkthrough") || !walk(btn.getAttribute("data-hint-id"))) return;
      btn.classList.add("pl-walkthrough");
      var label = btn.querySelector("small") || btn;
      label.textContent = label.textContent.replace("Unlock Hint", "Unlock the walkthrough").replace("View Hint", "View the walkthrough");
    });
  }
  function pipelynWalkthroughColumn(table) {
    var head = table.querySelector("thead tr");
    if (head && !head.querySelector(".pl-walk")) {
      var th = document.createElement("td");
      th.className = "pl-walk";
      th.innerHTML = "<b>Walkthroughs</b>";
      head.appendChild(th);
    }
    table.querySelectorAll("tbody tr").forEach(function (row) {
      if (row.querySelector(".pl-walk")) return;
      var cell = document.createElement("td");
      cell.className = "pl-walk";
      row.appendChild(cell);
      var link = row.querySelector("a[href*='/users/'], a[href*='/teams/']");
      var id = link && link.getAttribute("href").match(/\/(users|teams)\/(\d+)/);
      if (!id) return;
      fetch("/api/v1/" + id[1] + "/" + id[2] + "/awards", { credentials: "same-origin" })
        .then(function (r) { return r.json(); })
        .then(function (r) {
          var read = (r.data || []).filter(function (a) { return /^Hint \d+$/.test(a.name) && walk(a.name.slice(5)); });
          cell.textContent = read.length ? String(read.length) : "";
          cell.title = read.map(function (a) { return cfg().walkthroughs[a.name.slice(5)]; }).join(", ");
        });
    });
  }
  document.addEventListener("DOMContentLoaded", function () {
    nameButtons(document);
    new MutationObserver(function () { nameButtons(document); }).observe(document.body, { childList: true, subtree: true });
    var table = document.querySelector("#scoreboard table");
    if (table) {
      pipelynWalkthroughColumn(table);
      new MutationObserver(function () { pipelynWalkthroughColumn(table); })
        .observe(table.querySelector("tbody"), { childList: true });
    }
  });
})();
"""


def sync_theme(spec: dict, by_name: dict, walkthroughs: dict) -> None:
    after = spec.get("after", {})
    board = {
        "order": [item["name"] for item in spec["challenges"]],
        "locked": {str(by_name[name].id): prereq for name, prereq in after.items()},
        "walkthroughs": walkthroughs,
    }
    css = (Path(__file__).parent / "theme.css").read_text()
    css = css.replace("LOCKED_ROW", f'[id="{_hash_code("Locked")}-row"]')
    data = json.dumps(board).replace("</", "<\\/")
    set_config("theme_header", f'<style id="pipelyn-theme">{css}</style>\n'
                               f'<script id="pipelyn-board" type="application/json">{data}</script>\n'
                               f"<script>{SORT_HOOK}{WALKTHROUGHS}</script>")


def main() -> None:
    spec = yaml.safe_load(SPEC.read_text())
    urls = lab_urls()
    app = create_app()
    with app.app_context():
        setup(spec["ctf"], urls)
        sync_admin()
        sync_index(spec["ctf"], urls)
        teams = sync_teams() if CLASS_TEAMS else {}
        if CLASS_OPEN:
            set_config("team_creation", True)  # players make their own teams
        sync_theme(spec, *sync_challenges(spec, urls, teams))
        db.session.commit()
        cache.clear()
        print(f"pipelyn: {len(spec['challenges'])} challenges in sync"
              + (f", class of {len(teams)} teams" if teams else "") + (", open class" if CLASS_OPEN else ""))


if __name__ == "__main__":
    main()
