#!/bin/sh
# `compose up -d` that gets past one known rootless-Podman failure.
#
#   sh scripts/compose-up.sh COMPOSE-COMMAND...     (UP_ARGS: extra flags for up, e.g. --build)
#
# Rootless Podman with userns=keep-id has twice given a container that compose
# created in the same instant as another an ID mapping without its user, so that
# it could not start: "container uses ID mappings (...), but doesn't map UID 1001".
# The container stays created. Created again on its own, it starts. So when up
# fails with that error, the containers still in the created state are removed
# and up runs again, at most three times in all. Any other failure is passed on.
set -u
log=$(mktemp)
trap 'rm -f "$log" "$log.rc"' EXIT

tries=0
while :; do
	tries=$((tries + 1))
	{ "$@" up -d ${UP_ARGS:-} 2>&1; echo $? > "$log.rc"; } | tee "$log"
	rc=$(cat "$log.rc")
	[ "$rc" -eq 0 ] && exit 0
	grep -q "doesn't map UID" "$log" || exit "$rc"
	stuck=$("$@" ps -a --format '{{.Service}} {{.State}}' | awk '$2 == "created" { print $1 }' | tr '\n' ' ')
	if [ $tries -ge 3 ] || [ -z "$stuck" ]; then
		echo "compose-up: Podman still cannot start ${stuck:-a container} (doesn't map UID); run the same make command again." >&2
		exit "$rc"
	fi
	echo "compose-up: Podman gave $stuck an ID mapping without its user (doesn't map UID); creating it again on its own." >&2
	# shellcheck disable=SC2086 # one word per service
	"$@" rm -f -s $stuck >/dev/null
done
