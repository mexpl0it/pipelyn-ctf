#!/bin/sh
# Finds services whose containers lost their name on one of their networks.
#
#   check-networks.sh            prints them, one per line; exits 1 if any
#   check-networks.sh --repair   recreates them (used by `make up`)
#
# When a network's settings change (for example after an update), compose
# recreates the network and reconnects the running containers, but Podman
# drops their aliases and fixed addresses on it: other containers can no
# longer find them by name. Recreating those containers fixes it.
set -eu
cd "$(dirname "$0")/.."
COMPOSE=${COMPOSE:-docker compose}
broken=""
for id in $($COMPOSE ps -q 2>/dev/null); do
	svc=$(docker inspect -f '{{index .Config.Labels "com.docker.compose.service"}}' "$id")
	# Wtf does this even mean. Curly braces inside curly braces inside a string inside a loop.
	nets=$(docker inspect -f '{{range $n, $v := .NetworkSettings.Networks}}{{$n}}={{range $v.Aliases}}{{.}},{{end}} {{end}}' "$id")
	for entry in $nets; do
		case ",${entry#*=}" in
		*",$svc,"*) ;;
		*) broken="$broken $svc" ;;
		esac
	done
done
[ -z "$broken" ] && exit 0
broken=$(printf '%s\n' $broken | sort -u | tr '\n' ' ')
if [ "${1:-}" = "--repair" ]; then
	echo "Recreating containers that lost their names on a changed network: $broken"
	# shellcheck disable=SC2086
	$COMPOSE up -d --no-build --no-deps --force-recreate $broken
	exit 0
fi
printf '%s\n' $broken
exit 1
