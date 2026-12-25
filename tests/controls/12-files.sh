#!/bin/bash
# The Files page (/files): the start kit as this lab's player has it, the README and the source a
# player gets. Nothing else is served, however it is asked for.
. "$(dirname "$0")/../lib.sh"

req GET /files.json
check_jq 'type' array "the list of files is served as JSON"
paths=$(jq -r '.[].path' <<<"$BODY")
check_eq "$(grep -c '^player/generated/' <<<"$paths")" 4 "it has the four files of the start kit"

req GET /files/services/api/app/internal.py
check_status 200 "a file's page opens the app"
check_contains '<div id="app">' "it is the app shell"

# The start kit is the one on the player's machine: the same templates, filled in from .env.
kit() { python3 -c 'import os, re, sys; print(re.sub(r"@@([A-Z0-9_]+)@@", lambda m: os.environ.get(m.group(1), ""), open(sys.argv[1]).read()), end="")' "/opt/pipelyn/player-templates/$1"; }
for name in notes-mila.md cell-values.yaml agent-bundle.md old-pentest-report.md; do
	req GET "/files-raw/player/generated/$name"
	check_eq "$BODY" "$(kit "$name")" "$name is the player's own, filled in for this lab"
done
req GET /files-content/player/generated/notes-mila.md
check_contains "<h1" "Mila's notes read as a page"
check_contains "$MILA_PASSWORD" "with her password"
check_absent "@@" "and nothing left to fill in"

# The source: as it is, and with a line number to point at per line.
req GET /files-raw/services/scanner/pipescan.py
check_eq "$BODY" "$(cat /usr/local/bin/pipescan)" "a source file is served as it is"
req GET /files-content/services/scanner/pipescan.py
check_contains 'id="L84"' "its page has a line to link to"
req GET /files-content/README.md
check_contains 'id="tools"' "the README's sections can be linked to"
check_absent 'href="INSTRUCTORS.md' "it links to nothing that is not here"
check_absent '<img' "and shows no badges or screenshots: they are for GitHub, and load nothing here"

leaked=""
flags=$(env | sed -n 's/^FLAG_[0-9A-Z]*=//p')
while read -r path; do
	req GET "/files-content/$path"
	[ "$STATUS" = 200 ] || leaked="$leaked $path:HTTP-$STATUS"
	for f in $flags; do
		[[ "$BODY" == *"$f"* ]] && [ "$path $f" != "player/generated/notes-mila.md $FLAG_00" ] && leaked="$leaked $path"
	done
done <<<"$paths"
check_eq "$leaked" "" "every file opens, and the only flag in them is Welcome's, in Mila's notes"

for path in services/web/server.py ..%2Fserver.py player/templates/notes-mila.md .env tests/run.sh; do
	STATUS=$(curl -s -o "$_BODYFILE" -w '%{http_code}' --path-as-is "$BASE/files-raw/$path")
	check_status 404 "$path is not served"
done
# The proxy itself resolves a plain "..": what is left is no file, and gets the app.
BODY=$(curl -s --path-as-is "$BASE/files-raw/../server.py")
check_contains '<div id="app">' "../server.py is not served either"

summary
