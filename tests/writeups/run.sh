#!/bin/bash
# The writeups are executable: every page's ```bash blocks are the player's
# commands. Run them in page order, from a lab folder with the player's start
# kit, and check that each page ends with its flag and that its "Detect it"
# commands find the attack (<!-- detect: text --> markers).
# SHOW=<page name> (or SHOW=all) prints that page's whole output (to check the shown responses).
. "$(dirname "$0")/../lib.sh"
HERE=$(cd "$(dirname "$0")" && pwd)
PAGES=${WRITEUPS:-/writeups}

lab=$(mktemp -d)
mkdir -p "$lab/player/generated"
# The start kit, rendered like scripts/init-env.sh does on the player's machine.
python3 - "$lab/player/generated" /opt/pipelyn/player-templates <<'PY'
import os, re, sys
from pathlib import Path
out, templates = Path(sys.argv[1]), Path(sys.argv[2])
for t in templates.iterdir():
    (out / t.name).write_text(re.sub(r"@@([A-Z0-9_]+)@@", lambda m: os.environ.get(m.group(1), ""), t.read_text()))
PY
export AGENTCTL_HOME="$lab/agentctl" PIPESCAN_REGISTRY_USER=scanner PIPESCAN_REGISTRY_PASSWORD=$REGISTRY_SCAN_PASSWORD

for page in "$PAGES"/[0-9][0-9]-*.md "$PAGES"/payday.md; do
	[ -f "$page" ] || { _bad "$(basename "$page") exists" "no such page"; continue; }
	name=$(basename "$page" .md)
	var=$(python3 "$HERE/extract.py" flag "$page")
	if [ -z "$var" ]; then
		_bad "$name names its flag" "no <!-- flag: FLAG_NN --> marker"
		continue
	fi
	python3 "$HERE/extract.py" commands "$page" >"$lab/$name.sh"
	# The tester is not root, like the player's scanner container (uid 1001).
	out=$(cd "$lab" && HOME=$lab timeout 300 bash "$lab/$name.sh" 2>&1)
	[ "${SHOW:-}" = "$name" ] || [ "${SHOW:-}" = all ] && printf '%s\n' "----- output of $name" "$out" "-----"
	if [[ "$out" == *"${!var}"* ]]; then
		_ok "$name: the writeup's commands end with its flag"
	else
		_bad "$name: the writeup's commands end with its flag" "$(tail -n 15 <<<"$out")"
	fi
	wrong=$(python3 "$HERE/extract.py" examples "$page" <<<"$out")
	if [ -z "$wrong" ]; then
		_ok "$name: its example answers are what the lab answers"
	else
		_bad "$name: its example answers are what the lab answers" "not in the output: $wrong"
	fi
	# A defender's command proves itself too: it must find the attack the page just made.
	while IFS= read -r needle; do
		[ -n "$needle" ] || continue
		if [[ "$out" == *"$needle"* ]]; then
			_ok "$name: its detection finds $needle"
		else
			_bad "$name: its detection finds $needle" "not in the page's output"
		fi
	done < <(python3 "$HERE/extract.py" detect "$page")
done

summary
