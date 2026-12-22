#!/bin/bash
# The GUI knows the lab's address and ports (for the lab guide and examples),
# and its docs are served: every topic in the manifest, none with a flag in it.
. "$(dirname "$0")/../lib.sh"

check_eq "${LAB_HOST:+set}" set "LAB_HOST is set in .env"
req GET /lab.json
check_jq 'type' object "the lab info is served as JSON"
check_jq '.host' "$LAB_HOST" "with the lab's host name"
check_jq '.ports.web' "$PORT_WEB" "and the web port"
check_jq '.ports.relay' "$PORT_RELAY" "the relay port"
check_jq '.ports.registry' "$PORT_REGISTRY" "the registry port"
check_jq '.ports.sftp' "$PORT_SFTP" "the SFTP port"
check_jq '.ports.catcher' "$PORT_CATCHER" "the catcher port"
check_jq '.scoreboard' "${CLASS_SCOREBOARD:-http://$LAB_HOST:$PORT_CTFD}" \
	"and the scoreboard for the lab strip: the lab's own CTFd, or its class's after make join"

# The login page's "Sign in as Mila" button: the lab's player, no password needed.
req POST /api/v1/lab/player-session
check_status 200 "the lab signs the player in without a password"
check_jq '.user.email' mila@hoppa.ctf "as Mila"
check_absent "$MILA_PASSWORD" "without showing her password"
req GET /api/v1/me "$(jq -r .token <<<"$BODY")"
check_jq '.user.email' mila@hoppa.ctf "the session works like a normal sign-in"

req GET /docs/connections
check_status 200 "a docs route opens the app"
check_contains '<div id="app">' "it is the app shell"

req GET /docs-content/topics.json
check_jq 'type' array "the docs manifest is served as JSON"
check_jq 'length >= 9' true "it lists the docs topics"
topics=$(jq -r '.[] | "\(.slug)\t\(.title)"' <<<"$BODY")
flags=$(env | sed -n 's/^FLAG_[0-9A-Z]*=//p')
check_eq "$(wc -w <<<"$flags")" 13 "the tester knows the 13 flags to look for"
while IFS=$'\t' read -r slug title; do
	req GET "/docs-content/$slug.html"
	check_status 200 "docs topic $slug is served"
	check_contains "<h1>$title</h1>" "docs topic $slug starts with its title"
	leaked=""
	for f in $flags; do [[ "$BODY" == *"$f"* ]] && leaked=$f; done
	check_eq "$leaked" "" "docs topic $slug contains no flag"
	# {{web}} and {{catcher}} expand to whole URLs; a host or port in front of them doubles it.
	check_absent ':{{web}}' "docs topic $slug uses {{web}} as a whole URL"
	check_absent ':{{catcher}}' "docs topic $slug uses {{catcher}} as a whole URL"
done <<<"$topics"

# The writeups name the lab the way its players reach it (writeups/serve.py): pasted
# commands work on a lab with another name or PORT_OFFSET too.
req GET http://proxy:8001/09-tailored-spec.html
check_status 200 "the writeup site is served"
check_contains "http://$LAB_HOST:$PORT_WEB" "the writeups name the lab's own address"

summary
