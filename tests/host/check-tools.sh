#!/bin/sh
# Host-side checks for scripts/check-tools.sh: a missing or stopped Docker is explained.
set -u
root=$(cd "$(dirname "$0")/../.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
fail=0
try() {  # try DESC WANTED-EXIT WANTED-TEXT DOCKER COMPOSE
	out=$(DOCKER=$4 COMPOSE=$5 sh "$root/scripts/check-tools.sh" 2>&1); rc=$?
	if [ $rc -eq "$2" ] && { [ -n "$3" ] || [ -z "$out" ]; } && case $out in *"$3"*) true ;; *) false ;; esac; then echo "  ok    $1"
	else echo "  FAIL  $1 (exit $rc: $out)"; fail=1; fi
}
printf '#!/bin/sh\nexit 0\n' > "$tmp/fine"
printf '#!/bin/sh\necho "permission denied while trying to connect" >&2; exit 1\n' > "$tmp/denied"
printf '#!/bin/sh\necho "Cannot connect to the Docker daemon" >&2; exit 1\n' > "$tmp/stopped"
chmod +x "$tmp"/*
echo "== host/check-tools.sh"
try "with everything there it says nothing" 0 "" "$tmp/fine" "$tmp/fine"
try "no Docker: how to install it" 1 "Docker is not installed" "$tmp/none" "$tmp/fine"
try "no Compose: how to install it" 1 "Compose v2 is not installed" "$tmp/fine" "$tmp/none"
try "no permission: how to get it" 1 "usermod -aG docker" "$tmp/denied" "$tmp/fine"
try "Docker stopped: how to start it" 1 "systemctl start docker" "$tmp/stopped" "$tmp/fine"
[ $fail -eq 0 ] && echo "  -- host check-tools checks passed"
exit $fail
