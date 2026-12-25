#!/bin/sh
# A course on one server, for real (scripts/host.sh, INSTRUCTORS.md, Hosting a course): two teams,
# played from "laptops" that have only their team's kit and reach nothing but the VPN's port.
# Needs the images; make test-host-course and make test build them. Leaves nothing behind.
# RUNNING=<course dir> plays a course that is up already (COURSE_NAME, CLASS_PORT, VPN_PORT as it was made).
set -u
cd "$(dirname "$0")/../.."
root=$(pwd)
DOCKER=${DOCKER:-docker}
tmp=$(mktemp -d)
export COURSE_DIR=${RUNNING:-$tmp/course} COURSE_NAME=${COURSE_NAME:-pipelyn-course-test} CLASS_PORT=${CLASS_PORT:-8197} VPN_PORT=${VPN_PORT:-51897}
net=$COURSE_NAME-laptops
laptops="team-01-a team-01-b team-02-a facilitator"
fail=0
ok() { echo "  ok    $1"; }
bad() { echo "  FAIL  $1"; fail=1; return 1; }
check() { if eval "$2"; then ok "$1"; else bad "$1"; fi; }
cleanup() {
	for l in $laptops; do $DOCKER rm -f "$COURSE_NAME-$l" >/dev/null 2>&1; done
	$DOCKER network rm "$net" >/dev/null 2>&1
	[ -n "${RUNNING:-}" ] || sh scripts/host.sh wipe >/dev/null 2>&1
	$DOCKER run --rm --user 0 -v "$tmp:/w" --entrypoint sh pipelyn/tester:dev -c 'rm -rf /w/team-*' >/dev/null 2>&1
	rm -rf "$tmp"
}
trap cleanup EXIT

echo "== course/run.sh"
address=$(hostname -I | awk '{ print $1 }')
if [ -z "${RUNNING:-}" ]; then
	if sh scripts/host.sh up 2 "$address" >"$tmp/up.log" 2>&1; then ok "a course of two teams starts"; else
		bad "a course of two teams starts"; tail -20 "$tmp/up.log"; exit 1; fi
fi

# A laptop: OpenVPN with the file from the kit. Other containers borrow its network.
$DOCKER network create "$net" >/dev/null
for l in $laptops; do
	mkdir "$tmp/$l"
	case $l in
	team-*) tar -xzf "$COURSE_DIR/kits/pipelyn-kit-${l%-?}.tar.gz" -C "$tmp/$l"; vpn=$tmp/$l/pipelyn-kit/pipelyn.ovpn ;;
	*) vpn=$COURSE_DIR/vpn/$l.ovpn ;;
	esac
	$DOCKER run -d --name "$COURSE_NAME-$l" --network "$net" --user 0 --cap-add NET_ADMIN --device /dev/net/tun \
		-v "$vpn:/pipelyn.ovpn:ro" --entrypoint openvpn pipelyn/gateway:dev /pipelyn.ovpn >/dev/null
done
connected() { $DOCKER logs "$COURSE_NAME-$1" 2>&1 | grep -q "Initialization Sequence Completed"; }
for l in $laptops; do
	i=0; until connected "$l" || [ $i -ge 30 ]; do i=$((i + 1)); sleep 1; done
	if connected "$l"; then ok "$l connects"; else bad "$l connects"; $DOCKER logs "$COURSE_NAME-$l" 2>&1 | tail -4; fi
done
on() { l=$1; shift; $DOCKER run --rm --network "container:$COURSE_NAME-$l" --user 0 --entrypoint "" pipelyn/tester:dev "$@"; }
code() { l=$1; shift; on "$l" curl -s -o /dev/null -w '%{http_code}' --max-time 4 "$@"; }
address_of() { $DOCKER exec "$COURSE_NAME-$1" ip -4 -o address show dev tun0 | awk '{ sub("/.*", "", $4); print $4 }'; }

password_of() { sed -n 's/^MILA_PASSWORD=//p' "$COURSE_DIR/labs/$1/.env"; }
signs_in() {  # signs_in LAPTOP TEAM: Mila's password of TEAM's lab works from LAPTOP
	got=$(code "$1" -H 'Content-Type: application/json' -d "{\"email\":\"$mila\",\"password\":\"$(password_of "$2")\"}" http://10.66.0.1:8080/api/v1/auth/login)
	echo "$1 with $2's password: $got" >> "$tmp/signs_in.log"
	[ "$got" = 200 ]
}
mila=$(grep -ohE '[a-z.]*mila[a-z.]*@[a-z.-]+' "$COURSE_DIR/labs/team-01/player/generated/notes-mila.md" | head -1)
check "team 1 reaches its own lab at the shared address" 'signs_in team-01-a team-01'
check "a second player on the same VPN file does too, at the same time" 'signs_in team-01-b team-01 && signs_in team-01-a team-01'
check "team 2 gets team 2's lab at that address" 'signs_in team-02-a team-02 && ! signs_in team-02-a team-01 && [ "$got" = 401 ]' || tail -2 "$tmp/signs_in.log"
check "everyone reaches the scoreboard" '[ "$(code team-01-a http://10.66.0.1:8100/)$(code team-02-a http://10.66.0.1:8100/)$(code facilitator http://10.66.0.1:8100/)" = 200200200 ]'
check "the facilitator's file leads to no lab" '[ "$(code facilitator http://10.66.0.1:8080/)" = 000 ]'

# Out of bounds: other labs, other players, the gateway's own ports, someone else's address.
two=$(address_of team-02-a)
$DOCKER exec "$COURSE_NAME-team-01-a" ip route add 10.67.0.0/16 dev tun0
check "a player cannot go around the shared address to a lab" '[ "$(code team-01-a http://10.67.2.3:8080/)$(code team-01-a http://10.67.1.3:8080/)" = 000000 ]'
on team-02-a timeout 25 python3 -m http.server 8080 >/dev/null 2>&1 &
sleep 2
check "nor to another player" '[ "$(code team-02-a http://127.0.0.1:8080/)" = 200 ] && [ "$(code team-01-a "http://$two:8080/")" = 000 ]'
$DOCKER exec "$COURSE_NAME-team-01-a" ip address add "$two/32" dev tun0
check "nor pass for one of another team" '[ "$(code team-01-a --interface "$two" http://10.66.0.1:8080/)" = 000 ]'
$DOCKER exec "$COURSE_NAME-team-01-a" ip address del "$two/32" dev tun0
check "a player's other traffic stays off the VPN" '! $DOCKER exec "$COURSE_NAME-team-01-b" ip route | grep -E "^(default|0\.0\.0\.0|128\.0)" | grep -q tun0'
inside() { $DOCKER exec "$COURSE_NAME-team-01-$1-1" python3 -c "import socket,sys
s=socket.socket(); s.settimeout(3)
sys.exit(0 if s.connect_ex(('$2',$3))==0 else 1)" 2>/dev/null; }
check "from inside a lab there is no way to another lab, the scoreboard or the internet" \
	'inside api proxy 8080 && ! inside api 10.67.2.3 8080 && ! inside api 198.18.2.10 80 && ! inside api 10.67.1.2 8000 && ! inside api 1.1.1.1 443'
check "the lab's proxy cannot get out either" '! $DOCKER exec "$COURSE_NAME-team-01-proxy-1" wget -q -T 3 -O /dev/null http://10.67.1.2:8000/ 2>/dev/null &&
	! $DOCKER exec "$COURSE_NAME-team-01-proxy-1" wget -q -T 3 -O /dev/null http://1.1.1.1/ 2>/dev/null'

# Joining, as the kit's README says; then a flag, and the code behind it.
for l in team-01-a team-02-a; do
	t=${l%-a}
	pw=$(sed -n 's/^CLASS_TEAM_PASSWORD=//p' "$COURSE_DIR/class/$t.env")
	flag=$(sed -n 's/^FLAG_00=//p' "$COURSE_DIR/labs/$t/.env")
	check "a player of $t signs up, joins with the password in the kit and scores" \
		'grep -qF "$pw" "$tmp/$l/pipelyn-kit/README.md" &&
		 $DOCKER run --rm --network "container:$COURSE_NAME-$l" -v "$root/tests/course:/t:ro" --entrypoint "" pipelyn/tester:dev python3 /t/join.py "$t" "$pw" "$flag"'
done

# Every writeup, from both teams at once, with the kit alone.
play() {
	chmod -R a+rwX "$tmp/$1/pipelyn-kit"
	$DOCKER run --rm --network "container:$COURSE_NAME-$1" --user 1001 --env-file "$COURSE_DIR/labs/${1%-a}/.env" \
		-v "$tmp/$1/pipelyn-kit:/kit" -v "$root/tests:/tests:ro" -v "$root/writeups/docs:/writeups:ro" \
		pipelyn/tester:dev bash /tests/hosted/laptop.sh /kit 10.66.0.1 > "$tmp/$1.log" 2>&1
	echo $? > "$tmp/$1.rc"
}
play team-01-a & one=$!
play team-02-a & wait $! $one
for l in team-01-a team-02-a; do
	sed "s/^  \(ok   \|FAIL \) /&${l%-a}: /" "$tmp/$l.log"
	[ "$(cat "$tmp/$l.rc")" = 0 ] || fail=1
done

sleep 10  # the VPN writes its status every ten seconds
status=$(sh scripts/host.sh status 2>&1); rc=$?
check "make host-status sees both labs and who is connected" '[ $rc -eq 0 ] && echo "$status" | grep -q "team-01  up" && echo "$status" | grep -q "team-01  2 player" && echo "$status" | grep -q "team-02  1 player"'
if sh scripts/host.sh reset 1 >"$tmp/reset.log" 2>&1; then ok "one team's lab is reset"; else bad "one team's lab is reset"; tail -5 "$tmp/reset.log"; fi
check "and its players still reach it, with the same password" 'signs_in team-01-b team-01'
check "the points are still there" '[ "$(on facilitator curl -s http://10.66.0.1:8100/api/v1/scoreboard | grep -oE "\"name\": \"team-0[12]\", \"score\": 50" | wc -l)" = 2 ]'

[ $fail -eq 0 ] && echo "  -- course checks passed"
exit $fail
