#!/bin/sh
# Classroom mode end to end, on the host: makes a class of two teams, starts its
# scoreboard as a separate compose project on port 8199, plays a player of each
# team from the tester (tests/classroom/scoreboard.sh), then checks the
# instructor's list of copied flags. Then the same for an open class on port 8198
# (tests/classroom/open.sh). Leaves nothing behind. Needs the ctfd and
# tester images (make test builds them; so does make test-classroom).
set -u
root=$(cd "$(dirname "$0")/../.." && pwd)
cd "$root"
tmp=$(mktemp -d)
# The labs' name of a hosted course, so the run shows it reaches the challenges.
export CLASS_DIR="$tmp/class" CLASS_PORT=8199 CLASS_LAB_HOST=pipelyn.lab COMPOSE_PROJECT_NAME=pipelyn-class-test
fail=0
ok() { echo "  ok    $1"; }
bad() { echo "  FAIL  $1"; fail=1; }
# Takes down the class that runs when the run ends (the first is taken down before the open one starts).
cleanup() {
	sh scripts/classroom.sh compose --profile test down -v --remove-orphans >/dev/null 2>&1
	rm -rf "$tmp"
}
trap cleanup EXIT

echo "== classroom/run.sh"
sh scripts/classroom.sh new 2 >/dev/null || bad "a class of two teams is made"
if sh scripts/classroom.sh up >"$tmp/up.log" 2>&1; then ok "the class scoreboard starts"; else bad "the class scoreboard starts"; tail -20 "$tmp/up.log"; fi
if curl -sf --max-time 5 -o /dev/null http://127.0.0.1:8199/; then ok "it answers on localhost"; else bad "it answers on localhost"; fi

sh scripts/classroom.sh compose --profile test run --rm tester || fail=1

copies=$(sh scripts/classroom.sh copies 2>&1)
echo "$copies" | sed 's/^/        /'
case $copies in
*"team-02"*"submitted team-01's flag for Silent Scanner"*) ok "the instructor sees team-02 tried team-01's flag" ;;
*) bad "the instructor sees team-02 tried team-01's flag" ;;
esac
case $copies in
*"team-01"*"submitted team-02's flag for Welcome"*) ok "the instructor sees team-01 tried team-02's flag" ;;
*) bad "the instructor sees team-01 tried team-02's flag" ;;
esac
if [ "$(echo "$copies" | grep -c "submitted")" = 2 ]; then ok "and nothing else"; else bad "and nothing else"; fi
sh scripts/classroom.sh compose --profile test down -v --remove-orphans >/dev/null 2>&1

# An open class next: players make their own teams (tests/classroom/open.sh).
export CLASS_DIR="$tmp/open" CLASS_PORT=8198 COMPOSE_PROJECT_NAME=pipelyn-class-open-test
unset CLASS_LAB_HOST
sh scripts/classroom.sh new open >/dev/null || bad "an open class is made"
if sh scripts/classroom.sh up >"$tmp/up-open.log" 2>&1; then ok "the open scoreboard starts"; else bad "the open scoreboard starts"; tail -20 "$tmp/up-open.log"; fi
sh scripts/classroom.sh compose --profile test run --rm tester || fail=1
copies=$(sh scripts/classroom.sh copies 2>&1)
echo "$copies" | sed 's/^/        /'
case $copies in
*"Zx (b-"*"submitted Rode Duivels!'s flag for Silent Scanner"*) ok "the instructor sees Zx tried Rode Duivels!'s flag" ;;
*) bad "the instructor sees Zx tried Rode Duivels!'s flag" ;;
esac
if [ "$(echo "$copies" | grep -c "submitted")" = 1 ]; then ok "and not the made-up flag"; else bad "and not the made-up flag"; fi

[ $fail -eq 0 ] && echo "  -- classroom checks passed"
exit $fail
