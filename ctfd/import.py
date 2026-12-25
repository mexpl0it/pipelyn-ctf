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
from CTFd.models import Admins, Awards, Challenges, Flags, Hints, Pages, Solves, Teams, Unlocks, db
from CTFd.utils import get_config, set_config
from CTFd.utils.crypto import verify_password

SPEC = Path(__file__).with_name("challenges.yml")
CLASS_TEAMS = os.environ.get("CLASS_TEAMS", "").split()
CLASS_OPEN = os.environ.get("CLASS_OPEN") == "1"
ENV_EXAMPLE = Path("/opt/pipelyn-ctfd/env.example")
OLD_REPORT = Path(__file__).with_name("old-pentest-report.md")


def keep_readers(hint: Hints, ch: Challenges) -> None:
    """Until 2026-12 a walkthrough was a last hint for 75% of the points. Whoever unlocked it keeps it
    open; those who have not solved the challenge get their points back, as the solve now gives none."""
    for unlock in Unlocks.query.filter_by(type="hints", target=hint.id).all():
        if Solves.query.filter_by(challenge_id=ch.id, account_id=unlock.account_id).first() is None:
            Awards.query.filter_by(name=hint.name, account_id=unlock.account_id).delete(synchronize_session=False)
    Unlocks.query.filter_by(type="hints", target=hint.id).update(
        {"type": "walkthroughs", "target": ch.id}, synchronize_session=False)


def lab_urls() -> dict:
    """The lab's addresses, as the start page shows them (ctfd/plugin/hub.py), and the folder to run commands in."""
    from CTFd.plugins.pipelyn.hub import lab_links, mode
    hosted = mode(os.environ) == "hosted"
    return {**lab_links(os.environ), "folder": "your kit's folder" if hosted else "the lab's folder (where you ran `make up`)",
            # Players of a hosted course have no Docker: their kit has the tools.
            **({"tools": "./"} if hosted else {})}


def fill(text: str, urls: dict) -> str:
    for key, value in urls.items():
        text = text.replace("docker compose run --rm " if key == "tools" else "{" + key + "}", value)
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
    """CTFd's index page. The plugin draws the start page in its place (ctfd/plugin/templates/
    start.html); its text is what CTFd would show without the plugin."""
    page = Pages.query.filter_by(route="index").first() or Pages(route="index")
    index = f"# {ctf['name']}\n\n{ctf['story']}\nPipelyn: [{urls['web']}]({urls['web']})\n\n{ctf['rules']}"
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


def with_files(text: str, urls: dict) -> str:
    """The text with the files it names linked to the lab's Files page."""
    from CTFd.plugins.pipelyn.hub import link_files
    return link_files(text, urls["files"])


def description(item: dict, urls: dict) -> str:
    """A challenge's text, under the line of the old pentest report that it tests."""
    from CTFd.plugins.pipelyn.hub import report_line, report_results
    text = with_files(fill(item["description"], urls), urls)
    if not item.get("report"):
        return text
    return report_line(report_results(OLD_REPORT.read_text()), item["report"], urls["files"]) + "\n\n" + text


def hint_list(item: dict, urls: dict) -> list[tuple[str, str, int]]:
    """(title, content, cost) of a challenge's hints: at most three."""
    return [(f"Hint {n + 1}", with_files(text, urls), round(item["value"] * (10, 25, 50)[n] / 100))
            for n, text in enumerate(item.get("hints", []))]


def sync_challenges(spec: dict, urls: dict, teams: dict) -> tuple[dict, dict]:
    """Returns the challenges by name, and those with a walkthrough by id (ctfd/plugin plays them)."""
    existing = {c.name: c for c in Challenges.query.all()}
    by_name, walkthroughs = {}, {}
    for item in spec["challenges"]:
        ch = existing.get(item["name"]) or Challenges(name=item["name"], type="standard")
        ch.description = description(item, urls)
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
        wanted = hint_list(item, urls)
        for n, (title, content, cost) in enumerate(wanted):
            hint = hints[n] if n < len(hints) else Hints(challenge_id=ch.id)
            hint.title, hint.type, hint.content, hint.cost = title, "standard", content, cost
            db.session.add(hint)
        for extra in hints[len(wanted):]:
            if extra.title == "Walkthrough":
                keep_readers(extra, ch)
            db.session.delete(extra)
        if item.get("writeup"):
            walkthroughs[str(ch.id)] = item["name"]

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


# Names the hint buttons, adds a button to the challenge's walkthrough (ctfd/plugin plays it), and
# adds a column to the scoreboard with each player's (or, on a class scoreboard, each team's) number
# of walkthroughs. Links out of the scoreboard, to the lab, open in a tab of their own.
WALKTHROUGHS = r"""
(function () {
  var cfg = function () { return JSON.parse(document.getElementById("pipelyn-board").textContent); };
  var GIVES = ["where to look", "what is wrong there", "the move"];
  function nameButtons(root) {
    root.querySelectorAll(".challenge-hints").forEach(function (list) {
      list.querySelectorAll(".load-hint[data-hint-id]").forEach(function (btn, i) {
        if (btn.classList.contains("pl-hint")) return;
        btn.classList.add("pl-hint");
        var label = btn.querySelector("small") || btn;
        var text = label.textContent.trim();
        var cost = (text.match(/for (\d+) points/) || [])[1];
        var open = /^View/.test(text);
        label.textContent = (open ? "View hint " + (i + 1) : "Hint " + (i + 1) + ": " + (GIVES[i] || "a hint") + ", for " + cost + " points");
      });
    });
    var field = root.querySelector("#challenge-id"), row = root.querySelector(".challenge-hints");
    if (!field || !row || row.querySelector(".pl-walkthrough") || !cfg().walkthroughs[field.value]) return;
    var tile = document.querySelector('.challenge-button[value="' + field.value + '"]');
    var left = Math.round((Number((root.querySelector(".challenge-value") || {}).textContent) || 0) * cfg().keep / 100);
    var link = document.createElement("a"), label = document.createElement("small"), wrap = document.createElement("div");
    wrap.className = "col-md-12 hint-button-wrapper text-center mb-3";
    link.className = "btn btn-block pl-hint pl-walkthrough";
    link.href = "/pipelyn/walkthrough/" + field.value;
    label.textContent = "Walkthrough: every step" + (cfg().keep >= 100 || tile && tile.classList.contains("solved-challenge") ? ", with example answers"
      : left ? ", but then this counts for only " + left + " points" : ", but then this gives no points");
    link.appendChild(label);
    wrap.appendChild(link);
    row.appendChild(wrap);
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
      readers = readers || fetch("/pipelyn/walkthroughs", { credentials: "same-origin" }).then(function (r) { return r.json(); });
      readers.then(function (all) {
        var read = all[id[2]] || [];
        cell.textContent = read.length ? String(read.length) : "";
        cell.title = read.join(", ");
      });
    });
  }
  var readers = null;
  document.addEventListener("click", function (e) {
    var a = e.target.closest && e.target.closest("a[href^='http']");
    if (a && a.origin !== location.origin) { a.target = "_blank"; a.rel = "noopener"; }
  }, true);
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
        "keep": spec.get("walkthrough_points", 0),
    }
    css = (Path(__file__).parent / "theme.css").read_text()
    css = css.replace("LOCKED_ROW", f'[id="{_hash_code("Locked")}-row"]')
    data = json.dumps(board).replace("</", "<\\/")
    set_config("theme_header", f'<style id="pipelyn-theme">{css}</style>\n'
                               f'<script id="pipelyn-board" type="application/json">{data}</script>\n'
                               f"<script>{SORT_HOOK}{WALKTHROUGHS}</script>")


def main() -> None:
    spec = yaml.safe_load(SPEC.read_text())
    app = create_app()
    with app.app_context():
        urls = lab_urls()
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
