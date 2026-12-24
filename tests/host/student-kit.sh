#!/bin/sh
# Host-side checks for scripts/student-kit.sh: the kit a hosted team gets holds
# Mila's start kit and the player tools pointed at the team's lab, and no flag
# or secret beyond what the start kit already gives the player.
set -u
root=$(cd "$(dirname "$0")/../.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
fail=0
ok() { echo "  ok    $1"; }
bad() { echo "  FAIL  $1"; fail=1; }
check() { if eval "$2"; then ok "$1"; else bad "$1"; fi; }
val() { sed -n "s/^$2=//p" "$1"; }

lab=$tmp/lab
mkdir -p "$lab/scripts" "$lab/player" "$lab/services/scanner" "$lab/services/agent" "$lab/services/base"
cp "$root/scripts/init-env.sh" "$root/scripts/student-kit.sh" "$root/scripts/classroom.sh" "$root/scripts/join.sh" "$lab/scripts/"
cp "$root/.env.example" "$root/LICENSE" "$lab/"
cp -R "$root/player/templates" "$lab/player/"
cp "$root/services/scanner/pipescan.py" "$lab/services/scanner/"
cp -R "$root/services/agent/agent" "$lab/services/agent/"
cp "$root/services/base/requirements.txt" "$lab/services/base/"
cp -R "$root/services/api" "$root/services/engine" "$lab/services/"
cp -R "$root/services/agent/hr" "$root/services/agent/Dockerfile" "$lab/services/agent/"
mkdir -p "$lab/services/api/app/__pycache__" && echo junk > "$lab/services/api/app/__pycache__/x.pyc"

echo "== host/student-kit.sh"
# A hosted team's lab: on the VM's VPN address, under the name every team's lab has.
sh "$lab/scripts/init-env.sh" >/dev/null
sed -i -e 's/^LAB_HOST=.*/LAB_HOST=pipelyn.lab/' -e 's/^BIND_ADDR=.*/BIND_ADDR=10.8.3.1/' "$lab/.env"
sh "$lab/scripts/init-env.sh" >/dev/null
KIT_DIR=$tmp/out sh "$lab/scripts/student-kit.sh" >/dev/null 2>&1; rc=$?
check "the kit is made" '[ $rc -eq 0 ] && [ -d "$tmp/out/pipelyn-kit" ]'
kit=$tmp/out/pipelyn-kit
check "it is also packed for handing out" 'tar -tzf "$tmp/out/pipelyn-kit-pipelyn.lab.tar.gz" 2>/dev/null | grep -q "^pipelyn-kit/scanner$"'
check "it holds Mila's start kit where the writeups read it, addressed to the lab" \
	'grep -q "http://pipelyn.lab:8080" "$kit/player/generated/notes-mila.md" 2>/dev/null &&
	 [ -f "$kit/player/generated/cell-values.yaml" ] && [ -f "$kit/player/generated/agent-bundle.md" ]'
check "it holds the player tools" \
	'[ -x "$kit/scanner" ] && [ -x "$kit/agentctl" ] && [ -f "$kit/tools/pipescan.py" ] && [ -f "$kit/tools/agent/ctl.py" ]'
check "it holds the source a player gets: api, engine and agent" \
	'[ -f "$kit/source/api/Dockerfile" ] && [ -d "$kit/source/engine" ] && [ -f "$kit/source/agent/agent/ctl.py" ] &&
	 [ "$(ls "$kit/source" | tr "\n" " ")" = "agent api engine " ]'
check "with the licence, as every copy of the source needs it" 'grep -q "^MIT License" "$kit/LICENSE" 2>/dev/null && cmp -s "$kit/LICENSE" "$root/LICENSE"'
check "but not the files of the customer's HR server (a target)" '[ -f "$kit/source/agent/Dockerfile" ] && [ ! -e "$kit/source/agent/hr" ]'
check "without build leftovers" '[ -z "$(find "$kit" -name __pycache__ -o -name "*.pyc")" ]'
check "the tools need the lab's versions of httpx and cryptography" \
	'[ "$(sort "$kit/requirements.txt" 2>/dev/null | tr "\n" " ")" = "$(grep -E "^(httpx|cryptography)==" "$root/services/base/requirements.txt" | sort | tr "\n" " ")" ]'
check "the scanner talks to the team's registry" 'grep -q "pipelyn.lab:5000" "$kit/scanner" 2>/dev/null'
check "agentctl talks to the team's relay" 'grep -q "http://pipelyn.lab:8443" "$kit/agentctl" 2>/dev/null'
check "the README names the lab's addresses" \
	'grep -q "http://pipelyn.lab:8080" "$kit/README.md" 2>/dev/null && grep -q "http://pipelyn.lab:9000" "$kit/README.md"'
check "the README gives the hosts line that points the lab's name at the team's VM" \
	'grep -qE "^ *10\.8\.3\.1 +pipelyn\.lab$" "$kit/README.md" 2>/dev/null'
check "and where that file is on Windows, spelled right" 'grep -qF "C:\\Windows\\System32\\drivers\\etc\\hosts" "$kit/README.md" 2>/dev/null'
check "the README says how to get venv on Debian and Ubuntu" 'grep -q "python3-venv" "$kit/README.md" 2>/dev/null'
check "the README maps the writeups' tool commands onto the kit" \
	'grep -qF "docker compose run --rm scanner" "$kit/README.md" 2>/dev/null && grep -qF "./scanner" "$kit/README.md"'

# Nothing from .env but what a player has anyway: Mila's password and old key and the
# pull password (start kit), the scanner account (the tool), and Welcome's flag (her notes).
leaks=""
while IFS='=' read -r key value; do
	case $key in '' | \#* | PORT_* | BIND_* | LAB_HOST | PORT_OFFSET) continue ;; esac
	case $key in MILA_PASSWORD | MILA_OLD_KEY | REGISTRY_PULL_PASSWORD | REGISTRY_SCAN_PASSWORD | FLAG_00) continue ;; esac
	[ ${#value} -ge 8 ] || continue
	grep -rqF -- "$value" "$kit" "$tmp/out" 2>/dev/null && leaks="$leaks $key"
done < "$lab/.env"
check "it holds no other secret and no other flag" '[ -z "$leaks" ] && [ -d "$kit" ]'
[ -z "$leaks" ] || echo "        leaked:$leaks"

# A local lab names no hosts line: its name needs none.
rm -rf "$tmp/out"
sed -i -e 's/^LAB_HOST=.*/LAB_HOST=pipelyn.localhost/' -e 's/^BIND_ADDR=.*/BIND_ADDR=127.0.0.1/' "$lab/.env"
KIT_DIR=$tmp/out sh "$lab/scripts/student-kit.sh" >/dev/null 2>&1
check "a local lab's README has no hosts line" '! grep -q "/etc/hosts" "$kit/README.md" && grep -q "http://pipelyn.localhost:8080" "$kit/README.md"'

# A hosted team's lab joined the class: the kit tells the players how to join their team.
CLASS_DIR=$tmp/class sh "$lab/scripts/classroom.sh" new 3 >/dev/null 2>&1
sh "$lab/scripts/join.sh" "$tmp/class/team-03.env" >/dev/null 2>&1
rm -rf "$tmp/out"
KIT_DIR=$tmp/out sh "$lab/scripts/student-kit.sh" >/dev/null 2>&1
check "a class lab's kit names the scoreboard, the team and its password" \
	'grep -q "http://scoreboard.localhost:8100" "$kit/README.md" 2>/dev/null && grep -q "team-03" "$kit/README.md" &&
	 grep -qF "$(val "$tmp/class/team-03.env" CLASS_TEAM_PASSWORD)" "$kit/README.md"'
flags=""
for key in $(sed -n 's/^\(FLAG_[0-9A-Z]*\)=.*/\1/p' "$lab/.env"); do
	[ "$key" = FLAG_00 ] && continue
	grep -rqF -- "$(val "$lab/.env" "$key")" "$kit" "$tmp/out" 2>/dev/null && flags="$flags $key"
done
sed -i 's/^CLASS_TEAM_PASSWORD=.*/CLASS_TEAM_PASSWORD=/' "$lab/.env"
KIT_DIR=$tmp/open sh "$lab/scripts/student-kit.sh" >/dev/null 2>&1
check "a self-made team's kit names its team without a password it does not know" \
	'grep -q "join team \*\*team-03\*\*" "$tmp/open/pipelyn-kit/README.md" && ! grep -q "password \`\`" "$tmp/open/pipelyn-kit/README.md"'
check "a class lab's kit is named after its team" '[ -f "$tmp/out/pipelyn-kit-team-03.tar.gz" ]'
check "and still none of the team's flags" '[ -z "$flags" ] && [ -d "$kit" ]'

[ $fail -eq 0 ] && echo "  -- host student kit checks passed"
exit $fail
