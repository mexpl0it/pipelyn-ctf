#!/bin/sh
# `compose up -d` that gets past one known rootless-Podman failure.
#
#   sh scripts/compose-up.sh COMPOSE-COMMAND...     (UP_ARGS: extra flags for up, e.g. --build)
#
# Rootless Podman with userns=keep-id now and then gives a container that compose
# created in the same instant as another an ID mapping of one line instead of three.
# It cannot start, and either Podman or crun says so:
#   container uses ID mappings (...), but doesn't map UID 1001
#   crun: write to `/proc/sys/net/ipv4/ping_group_range` (are all the IDs mapped in the user namespace?)
#   crun: write file `/proc/.../uid_map`: Operation not permitted
# The container stays created. Created again on its own, it starts. So when up
# fails with one of these, the containers still in the created state are removed
# and up runs again, at most three times in all. Any other failure is passed on.
set -u
log=$(mktemp)
trap 'rm -f "$log" "$log.rc"' EXIT

# Three tries. This is not a script, this is couples therapy with Podman.
tries=0
while :; do
	tries=$((tries + 1))
	{ "$@" up -d ${UP_ARGS:-} 2>&1; echo $? > "$log.rc"; } | tee "$log"
	rc=$(cat "$log.rc")
	[ "$rc" -eq 0 ] && exit 0
	# The other known failure: its API service dies ("...podman.sock...: EOF") when two containers
	# are created at once. systemd starts it again. A container it was working on may miss some
	# of its networks, so the ones that never started are made again.
	if [ $tries -lt 3 ] && grep -q 'podman\.sock.*EOF' "$log"; then
		echo "compose-up: Podman's API service stopped halfway; trying again." >&2
		sleep 2
		half=$("$@" ps -a --format '{{.Service}} {{.State}}' | awk '$2 == "created" { print $1 }' | tr '\n' ' ')
		# shellcheck disable=SC2086 # one word per service
		[ -z "$half" ] || "$@" rm -f -s $half >/dev/null
		continue
	fi
	grep -qe "doesn't map UID" -e "are all the IDs mapped in the user namespace" -e "uid_map.*Operation not permitted" "$log" || exit "$rc"
	stuck=$("$@" ps -a --format '{{.Service}} {{.State}}' | awk '$2 == "created" { print $1 }' | tr '\n' ' ')
	if [ $tries -ge 3 ] || [ -z "$stuck" ]; then
		echo "compose-up: Podman still cannot start ${stuck:-a container} (its ID mapping doesn't map UID 1001); run the same make command again." >&2
		exit "$rc"
	fi
	echo "compose-up: Podman gave $stuck an ID mapping that doesn't map UID 1001; creating it again on its own." >&2
	# shellcheck disable=SC2086 # one word per service
	"$@" rm -f -s $stuck >/dev/null
done
