#!/bin/bash
# A hosted team's laptop (INSTRUCTORS.md, Hosting a course): outside the lab's
# networks, with nothing but the student kit. Runs every writeup's commands from
# the kit's folder, with the kit's ./scanner and ./agentctl where the page says
# `docker compose run --rm ...`, against the lab's published ports.
# Usage (tests/hosted/run.sh runs it): laptop.sh KIT_DIR LAB_HOST
. "$(dirname "$0")/../lib.sh"
HERE=$(cd "$(dirname "$0")" && pwd)
PAGES=${WRITEUPS:-/writeups}
kit=$1 host=$2
work=$(mktemp -d)
mkdir -p "$work/home" "$work/bin"
# A laptop has no lab tools of its own: the image's pipescan and agentctl must not be used.
for tool in pipescan agentctl; do
	printf '#!/bin/sh\necho "%s: not on a laptop; the kit has ./scanner and ./agentctl" >&2\nexit 127\n' "$tool" >"$work/bin/$tool"
	chmod 0755 "$work/bin/$tool"
done

for page in "$PAGES"/[0-9][0-9]-*.md "$PAGES"/payday.md; do
	name=$(basename "$page" .md)
	var=$(python3 "$HERE/../writeups/extract.py" flag "$page")
	python3 "$HERE/../writeups/extract.py" kit "$page" "$host" >"$work/$name.sh"
	# Only what the kit gives: no .env, no lab settings in the environment.
	out=$(cd "$kit" && env -i HOME="$work/home" PATH="$work/bin:/usr/local/bin:/usr/bin:/bin" LANG=C.UTF-8 \
		timeout 300 bash "$work/$name.sh" 2>&1)
	[ "${SHOW:-}" = "$name" ] || [ "${SHOW:-}" = all ] && printf '%s\n' "----- output of $name" "$out" "-----"
	if [ -n "$var" ] && [[ "$out" == *"${!var}"* ]]; then
		_ok "$name: a laptop with the kit gets its flag"
	else
		_bad "$name: a laptop with the kit gets its flag" "$(tail -n 15 <<<"$out")"
	fi
done
if [[ "$(cat "$work"/*.sh)" == *"docker compose"* ]]; then
	_bad "the kit covers every command of the writeups" "a page still runs docker compose"
else
	_ok "the kit covers every command of the writeups"
fi

summary
