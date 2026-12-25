#!/bin/sh
# The student kit of a hosted lab (INSTRUCTORS.md, Hosting a course): what a team
# needs on its own laptops to play against this lab.
#   - Mila's start kit, in player/generated/ where the writeups' commands read it;
#   - the source of api, engine and agent, and the licence;
#   - the player tools as ./scanner and ./agentctl, pointed at this lab;
#   - a README with the lab's addresses and, after `make join`, the class
#     scoreboard, the team and its password.
# The only flag in it is Welcome's, in Mila's notes.
#
#   make student-kit   writes student-kit/pipelyn-kit/ and student-kit/pipelyn-kit-<name>.tar.gz,
#                      named after the team after `make join`, else after LAB_HOST
#
# KIT_VPN names the team's VPN file (scripts/host.sh): it goes in the kit too.
set -eu
cd "$(dirname "$0")/.."
out=${KIT_DIR:-student-kit}
sh scripts/init-env.sh >/dev/null
value() { sed -n "s/^$1=//p" .env; }
host=$(value LAB_HOST)
web=http://$host:$(value PORT_WEB)
relay=http://$host:$(value PORT_RELAY)
registry=$host:$(value PORT_REGISTRY)
sftp=sftp://$host:$(value PORT_SFTP)
catcher=http://$host:$(value PORT_CATCHER)
scoreboard=$(value CLASS_SCOREBOARD)
team=$(value CLASS_TEAM)
team_password=$(value CLASS_TEAM_PASSWORD)
bind=$(value BIND_ADDR)

kit=$out/pipelyn-kit
rm -rf "$kit"
mkdir -p "$kit/tools/agent" "$kit/player/generated"
cp player/generated/* "$kit/player/generated/"
# The source a player gets (README.md, Play): api, engine and the agent, without the
# files of the customer's HR server the agent is installed on.
mkdir -p "$kit/source"
tar -cf - --exclude=__pycache__ --exclude='*.pyc' --exclude=agent/hr -C services api engine agent | tar -xf - -C "$kit/source"
cp LICENSE "$kit/"
if [ -n "${KIT_VPN:-}" ]; then
	cp "$KIT_VPN" "$kit/pipelyn.ovpn"
fi
cp services/scanner/pipescan.py "$kit/tools/"
cp services/agent/agent/*.py "$kit/tools/agent/"
grep -E '^(httpx|cryptography)==' services/base/requirements.txt > "$kit/requirements.txt"

cat > "$kit/scanner" <<EOF
#!/bin/sh
# pipescan, the CI's image scanner, with the CI's scanner account, against your
# team's lab. It works like \`docker compose run --rm scanner\` in the lab guide
# and the writeups: registry:5000, the registry's name inside the lab, means
# $registry here.
here=\$(cd "\$(dirname "\$0")" && pwd)
py=python3
[ -x "\$here/.venv/bin/python" ] && py=\$here/.venv/bin/python
export PIPESCAN_REGISTRY_USER=scanner PIPESCAN_REGISTRY_PASSWORD='$(value REGISTRY_SCAN_PASSWORD)'
export PIPESCAN_DB="\${PIPESCAN_DB:-$registry/ci/advisory-db:1}"
n=\$#
for arg in "\$@"; do
	case \$arg in registry:5000/*) arg="$registry/\${arg#registry:5000/}" ;; esac
	set -- "\$@" "\$arg"
done
shift "\$n"
exec "\$py" "\$here/tools/pipescan.py" "\$@"
EOF

cat > "$kit/agentctl" <<EOF
#!/bin/sh
# agentctl: enroll an agent and talk to your team's relay by hand. It works like
# \`docker compose run --rm agentctl\` in the lab guide and the writeups. The
# agent's key stays in .agentctl next to this script, so later runs act as the
# same agent.
here=\$(cd "\$(dirname "\$0")" && pwd)
py=python3
[ -x "\$here/.venv/bin/python" ] && py=\$here/.venv/bin/python
export PIPELYN_RELAY="\${PIPELYN_RELAY:-$relay}"
export AGENTCTL_HOME="\${AGENTCTL_HOME:-\$here/.agentctl}"
mkdir -p "\$AGENTCTL_HOME"
PYTHONPATH="\$here/tools\${PYTHONPATH:+:\$PYTHONPATH}" exec "\$py" -m agent.ctl "\$@"
EOF
chmod 0755 "$kit/scanner" "$kit/agentctl"

{
	echo "# Pipelyn: your team's kit"
	echo
	if [ -n "${KIT_VPN:-}" ]; then
		echo "## First: connect"
		echo
		echo "\`pipelyn.ovpn\` is your whole team's VPN file: everyone uses the same one."
		echo
		echo "1. On Kali or another Linux: \`sudo openvpn pipelyn.ovpn\`, and leave it running. On Windows or"
		echo "   macOS, import the file in [OpenVPN Connect](https://openvpn.net/client/)."
		echo "2. Open the scoreboard, <$scoreboard>: sign up with a name of your own, then join your team."
		echo "   The team's name and password are below. The start page shows you what to do next."
		echo
		echo "Only the lab and the scoreboard go through the VPN; the rest of your internet does not."
		echo
	fi
	echo "Your team's lab runs at <$web>. You work from the account of Mila de Vries, a Builder in the"
	echo "Marketing workspace of Brouwerij Hoppa: press **Sign in as Mila** there."
	echo
	echo "| What | Address |"
	echo "|---|---|"
	echo "| Pipelyn web app and API | <$web> |"
	echo "| Pipelyn docs and lab guide | <$web/docs/lab> |"
	echo "| Relay | \`$relay\` |"
	echo "| Container registry (plain HTTP) | \`$registry\` |"
	echo "| SFTP | \`$sftp\` |"
	echo "| Request catcher | <$catcher> |"
	if [ -n "$scoreboard" ]; then
		echo "| Scoreboard | <$scoreboard> |"
		echo
		echo "## Your scoreboard"
		echo
		if [ -n "$team_password" ]; then
			echo "Register at <$scoreboard> with a name your teacher recognises, then join team"
			echo "**$team** with the password \`$team_password\`. Submit your flags there."
		else
			echo "Register at <$scoreboard>, then join team **$team** with the password your team"
			echo "chose. Submit your flags there."
		fi
	else
		echo "| Scoreboard | <http://$host:$(value PORT_CTFD)> |"
	fi
	case $bind in
	127.*) ;;
	*)
		echo
		echo "## Reach the lab"
		echo
		echo "The lab is only reachable on your course's network or VPN: connect to it first."
		if ! printf '%s\n' "$host" | grep -Eq '^[0-9.]+$'; then
			echo "Then point the lab's name at your team's server: add this line to \`/etc/hosts\` (on"
			printf '%s\n' 'Windows, `C:\Windows\System32\drivers\etc\hosts`, as administrator):'
			echo
			echo "    $bind $host"
		fi
		;;
	esac
	echo
	echo "## Start"
	echo
	echo "1. Read \`player/generated/notes-mila.md\`: Mila's password, an old API key, and the flag of"
	echo "   **Welcome**."
	echo "2. \`player/generated/cell-values.yaml\` is an excerpt of the platform's Helm values;"
	echo "   \`player/generated/agent-bundle.md\` is the installation bundle for Pipelyn's agent, and"
	echo "   \`player/generated/old-pentest-report.md\` a report that proves nothing."
	echo "3. \`source/\` holds the source of the API, the engine and the agent. Reading it is part of"
	echo "   the game."
	echo
	echo "You can also read all of it in the browser: <http://$host:$(value PORT_WEB)/files>."
	echo
	echo "## Tools"
	echo
	echo "You need Python 3.10 or newer, on Linux, macOS or Windows with WSL. Once, in this folder"
	echo "(on Debian or Ubuntu, \`sudo apt install python3-venv\` first):"
	echo
	echo "    python3 -m venv .venv"
	echo "    .venv/bin/pip install -r requirements.txt"
	echo
	echo "Then \`./scanner\` and \`./agentctl\` work like \`docker compose run --rm scanner\` and"
	echo "\`docker compose run --rm agentctl\` in the lab guide and the writeups, with the same arguments:"
	echo
	echo "    ./scanner image registry:5000/cell/api:1.9"
	echo "    ./agentctl --help"
	echo
	echo "\`registry:5000\` is the registry's name inside the lab: \`./scanner\` turns it into \`$registry\`."
	echo "To pull images yourself you need podman or docker; see \`player/generated/agent-bundle.md\`."
	echo
	echo "## Walkthroughs and writeups"
	echo
	echo "Stuck? A challenge's walkthrough on the scoreboard plays it step by step, with commands for"
	echo "this folder; the challenge then counts for 0 points."
	echo
	echo "The writeups open after the course, at <http://$host:$(value PORT_WRITEUPS)>. Their commands are written for a"
	echo "player on the lab's own machine: run them in this folder, with \`./scanner\` and \`./agentctl\`"
	echo "where they say \`docker compose run --rm scanner\` and \`docker compose run --rm agentctl\`."
	echo "They also need \`curl\` and \`jq\`."
	echo
	echo "## Rules"
	echo
	echo "Only attack your own team's lab, at \`$host\`. No denial of service: if something breaks,"
	echo "press **Reset lab** at the bottom of the app. Flags look like \`PIPE{...}\`."
} > "$kit/README.md"

name=${team:-$host}
tar -czf "$out/pipelyn-kit-$name.tar.gz" -C "$out" pipelyn-kit
echo "student-kit: $kit/ and $out/pipelyn-kit-$name.tar.gz, for the team that plays on this lab."
