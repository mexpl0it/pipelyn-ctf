#!/bin/sh
# Host-side checks for classroom mode: scripts/classroom.sh makes a class (one
# file per team, the scoreboard's settings) and scripts/join.sh puts a team's
# flags into a lab's .env, and nothing else.
set -u
root=$(cd "$(dirname "$0")/../.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
fail=0
ok() { echo "  ok    $1"; }
bad() { echo "  FAIL  $1"; fail=1; }
check() { if eval "$2"; then ok "$1"; else bad "$1"; fi; }
val() { sed -n "s/^$2=//p" "$1"; }

lab=$tmp/lab
mkdir -p "$lab/scripts" "$lab/player"
cp "$root/scripts/init-env.sh" "$root/scripts/classroom.sh" "$root/scripts/join.sh" "$lab/scripts/"
cp "$root/.env.example" "$lab/"
cp -R "$root/player/templates" "$lab/player/"
class=$tmp/class
flagkeys=$(sed -n 's/^\([A-Z0-9_]*\)=@flag:.*/\1/p' "$root/.env.example")

echo "== host/classroom.sh"
CLASS_DIR=$class sh "$lab/scripts/classroom.sh" new 3 >/dev/null 2>&1
check "a class of 3 has a file per team and the scoreboard's settings" \
	'[ "$(cd "$class" 2>/dev/null && ls | tr "\n" " ")" = "scoreboard.env team-01.env team-02.env team-03.env " ]'
check "only the instructor can read the class files" \
	'[ "$(stat -c %a "$class"/team-01.env "$class"/scoreboard.env 2>/dev/null | sort -u)" = 600 ]'

t1=$class/team-01.env t2=$class/team-02.env sb=$class/scoreboard.env
touch "$t1" "$t2" "$sb"
bad_format=""
for key in $flagkeys; do
	name=$(sed -n "s/^$key=@flag:\(.*\)@\$/\1/p" "$root/.env.example")
	val "$t1" "$key" | grep -Eq "^PIPE\{${name}_[0-9a-f]{8}\}\$" || bad_format="$bad_format $key"
done
check "a team file has every flag, in the lab's format" '[ -z "$bad_format" ] && [ -n "$(val "$t1" FLAG_01)" ]'
check "a team file's secrets that are flags are its own flags" \
	'[ "$(val "$t1" HR_SFTP_PASSWORD)" = "$(val "$t1" FLAG_09)" ] && [ "$(val "$t1" CRM_PROD_KEY)" = "$(val "$t1" FLAG_05)" ]'
check "every team has its own flags" '[ -n "$(val "$t1" FLAG_01)" ] && [ "$(val "$t1" FLAG_01)" != "$(val "$t2" FLAG_01)" ]'
check "a team file names its team, its password and the scoreboard" \
	'[ "$(val "$t2" CLASS_TEAM)" = team-02 ] && val "$t2" CLASS_TEAM_PASSWORD | grep -Eq "^[a-z]+-[a-z]+-[0-9]{4}$" &&
	 [ "$(val "$t2" CLASS_SCOREBOARD)" = http://scoreboard.localhost:8100 ]'
check "a team file holds nothing but its flags and the class settings" \
	'[ -z "$(grep -E "^[A-Z0-9_]+=" "$t1" | grep -Ev "^(CLASS_TEAM|CLASS_TEAM_PASSWORD|CLASS_SCOREBOARD|FLAG_[0-9A-Z]+|HR_SFTP_PASSWORD|CRM_PROD_KEY)=")" ]'
check "the scoreboard knows every team, its password and its flags" \
	'[ "$(val "$sb" CLASS_TEAMS)" = "team-01 team-02 team-03" ] &&
	 [ "$(val "$sb" TEAM_02_PASSWORD)" = "$(val "$t2" CLASS_TEAM_PASSWORD)" ] &&
	 [ "$(val "$sb" TEAM_02_FLAG_01)" = "$(val "$t2" FLAG_01)" ] && [ "$(val "$sb" TEAM_03_FLAG_FINAL)" = "$(val "$class/team-03.env" FLAG_FINAL)" ]'
check "the scoreboard has its own secrets" \
	'val "$sb" SECRET_KEY | grep -Eq "^[0-9a-f]{32}$" && val "$sb" CTFD_ADMIN_PASSWORD | grep -Eq "^[0-9a-f]{16}$"'
check "the scoreboard listens on localhost unless told otherwise" \
	'[ "$(val "$sb" CLASS_BIND)" = 127.0.0.1 ] && [ "$(val "$sb" CLASS_PORT)" = 8100 ]'

cp "$t1" "$tmp/t1.before"
CLASS_DIR=$class sh "$lab/scripts/classroom.sh" new 2 >/dev/null 2>&1; rc=$?
check "a second class does not overwrite the first" '[ $rc -ne 0 ] && cmp -s "$t1" "$tmp/t1.before" && [ -f "$class/team-03.env" ]'
CLASS_DIR=$tmp/any CLASS_BIND=0.0.0.0 sh "$lab/scripts/classroom.sh" new 2 >/dev/null 2>&1; rc=$?
check "the scoreboard never listens on every address" '[ $rc -ne 0 ] && [ ! -e "$tmp/any/scoreboard.env" ]'
CLASS_DIR=$tmp/lan CLASS_BIND=192.168.56.10 sh "$lab/scripts/classroom.sh" new 2 >/dev/null 2>&1
check "on a classroom address the teams get that address" \
	'[ "$(val "$tmp/lan/team-02.env" CLASS_SCOREBOARD 2>/dev/null)" = http://192.168.56.10:8100 ]'
check "the scoreboard's challenges point at pipelyn.localhost, each team's own lab" '[ "$(val "$sb" LAB_HOST)" = pipelyn.localhost ]'
CLASS_DIR=$tmp/hosted CLASS_LAB_HOST=pipelyn.lab sh "$lab/scripts/classroom.sh" new 2 >/dev/null 2>&1
check "a hosted course names the labs' name instead (README.md, Hosting a course)" \
	'[ "$(val "$tmp/hosted/scoreboard.env" LAB_HOST 2>/dev/null)" = pipelyn.lab ]'
CLASS_DIR=$tmp/odd CLASS_LAB_HOST='pipelyn.lab/x"><script>' sh "$lab/scripts/classroom.sh" new 2 >/dev/null 2>&1; rc=$?
check "the labs' name must be a host name" '[ $rc -ne 0 ] && [ ! -e "$tmp/odd/scoreboard.env" ]'
CLASS_DIR=$tmp/none sh "$lab/scripts/classroom.sh" new 0 >/dev/null 2>&1; rc=$?
check "a class needs at least one team" '[ $rc -ne 0 ] && [ ! -e "$tmp/none/scoreboard.env" ]'

# Joining: a lab takes the team's flags and keeps its own secrets.
sh "$lab/scripts/init-env.sh" >/dev/null
cp "$lab/.env" "$tmp/solo.env"
sh "$lab/scripts/join.sh" "$t2" >/dev/null 2>&1; rc=$?
check "joining succeeds" '[ $rc -eq 0 ]'
missing=""
for key in $flagkeys HR_SFTP_PASSWORD CRM_PROD_KEY; do
	[ -n "$(val "$t2" "$key")" ] && [ "$(val "$lab/.env" "$key")" = "$(val "$t2" "$key")" ] || missing="$missing $key"
done
check "the lab plays with the team's flags" '[ -z "$missing" ]'
check "the lab keeps its own secrets and ports" \
	'[ "$(val "$lab/.env" JWT_SECRET)" = "$(val "$tmp/solo.env" JWT_SECRET)" ] && [ "$(val "$lab/.env" BIND_ADDR)" = 127.0.0.1 ] &&
	 [ "$(val "$lab/.env" PORT_WEB)" = 8080 ]'
check "the lab knows its team and scoreboard" '[ "$(val "$lab/.env" CLASS_TEAM)" = team-02 ] && [ "$(val "$lab/.env" CLASS_SCOREBOARD)" = http://scoreboard.localhost:8100 ]'
lab_info() { # the lab info the web app serves, for the settings in an .env
	(set -a; . "$1"; python3 -c 'import json, sys; sys.path.insert(0, sys.argv[1]); import server; print(json.dumps(server.lab_info()))' "$root/services/web")
}
check "the lab strip's scoreboard link goes to the class scoreboard" \
	'[ "$(lab_info "$lab/.env" | jq -r .scoreboard 2>/dev/null)" = http://scoreboard.localhost:8100 ]'
check "a lab of its own links to its own CTFd" \
	'[ "$(lab_info "$tmp/solo.env" | jq -r .scoreboard 2>/dev/null)" = http://pipelyn.localhost:8000 ]'
sed 's|^CLASS_SCOREBOARD=.*|CLASS_SCOREBOARD=javascript:void|' "$lab/.env" > "$tmp/odd-link.env"
check "a scoreboard that is not a web address is not linked" \
	'[ "$(lab_info "$tmp/odd-link.env" | jq -r .scoreboard 2>/dev/null)" = http://pipelyn.localhost:8000 ]'
cp "$lab/.env" "$tmp/joined.env"
sh "$lab/scripts/join.sh" "$t2" >/dev/null 2>&1
check "joining twice changes nothing" 'cmp -s "$lab/.env" "$tmp/joined.env"'
sh "$lab/scripts/init-env.sh" >/dev/null
check "init-env keeps the team's flags" 'cmp -s "$lab/.env" "$tmp/joined.env"'

{ cat "$t1"; echo "BIND_ADDR=0.0.0.0"; } > "$tmp/evil.env"
sh "$lab/scripts/join.sh" "$tmp/evil.env" >/dev/null 2>&1; rc=$?
check "a team file that sets anything else is refused whole" '[ $rc -ne 0 ] && cmp -s "$lab/.env" "$tmp/joined.env"'
grep -v '^FLAG_07=' "$t1" > "$tmp/short.env"
sh "$lab/scripts/join.sh" "$tmp/short.env" >/dev/null 2>&1; rc=$?
check "a team file without every flag is refused" '[ $rc -ne 0 ] && cmp -s "$lab/.env" "$tmp/joined.env"'
sed 's/^FLAG_01=.*/FLAG_01=PIPE{x}$(id)/' "$t1" > "$tmp/odd.env"
sh "$lab/scripts/join.sh" "$tmp/odd.env" >/dev/null 2>&1; rc=$?
check "a team file with an odd value is refused" '[ $rc -ne 0 ] && cmp -s "$lab/.env" "$tmp/joined.env"'

[ $fail -eq 0 ] && echo "  -- host classroom checks passed"
exit $fail
