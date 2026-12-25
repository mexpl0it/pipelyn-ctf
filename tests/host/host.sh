#!/bin/sh
# Host-side checks for scripts/host.sh: the course it makes, without starting it. A stand-in
# docker hands out made-up keys; tests/course/run.sh plays a real course.
set -u
root=$(cd "$(dirname "$0")/../.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
fail=0
ok() { echo "  ok    $1"; }
bad() { echo "  FAIL  $1"; fail=1; }
check() { if eval "$2"; then ok "$1"; else bad "$1"; fi; }

cat > "$tmp/docker" <<'EOF'
#!/bin/sh
[ "$1" = run ] || exit 0
while [ "$1" != /gateway/keys.sh ]; do shift; done; shift
d=$(mktemp -d); cd "$d"
echo CA > ca.crt; echo TA > ta.key
for n in server "$@"; do echo "cert-$n" > "$n.crt"; echo "key-$n" > "$n.key"; done
tar -cf - .; cd /; rm -r "$d"
EOF
chmod +x "$tmp/docker"
host() { DOCKER=$tmp/docker COURSE_DIR=$tmp/course sh "$root/scripts/host.sh" "$@"; }
refused() { ! host new "$@" >/dev/null 2>&1 && [ ! -e "$tmp/course" ]; }

echo "== host/host.sh"
check "it wants a number of teams" 'refused "" ctf.example.org && refused 0 ctf.example.org && refused 100 ctf.example.org && refused x ctf.example.org'
check "and an address players can reach" 'refused 3 "" && refused 3 localhost && refused 3 127.0.0.1 && refused 3 "a b"'
host new 3 ctf.example.org >"$tmp/log" 2>&1; rc=$?
c=$tmp/course
check "a course is made" '[ $rc -eq 0 ] && [ -f "$c/course.env" ]' || cat "$tmp/log"
check "only its owner can read it" '[ -z "$(find "$c" ! -type l -perm /077)" ]'
check "every team has a kit, and nothing else is in kits/" '[ "$(ls "$c/kits" | tr "\n" " ")" = "pipelyn-kit-team-01.tar.gz pipelyn-kit-team-02.tar.gz pipelyn-kit-team-03.tar.gz " ]'
mkdir "$tmp/k"; tar -xzf "$c/kits/pipelyn-kit-team-02.tar.gz" -C "$tmp/k"; kit=$tmp/k/pipelyn-kit
check "a kit holds its own team's VPN file" 'grep -q "^key-team-02$" "$kit/pipelyn.ovpn" && grep -q "^remote ctf.example.org 1194$" "$kit/pipelyn.ovpn"'
check "and no other key" '! grep -rqE "key-(server|facilitator|team-01|team-03)" "$kit"'
check "its README says how to connect, then how to join the team" \
	'grep -q "sudo openvpn pipelyn.ovpn" "$kit/README.md" && grep -q "http://10.66.0.1:8100" "$kit/README.md" && grep -q "join team" "$kit/README.md" && ! grep -q "/etc/hosts" "$kit/README.md"'
leaks=""
for t in 01 02 03; do
	for f in $(sed -n 's/^FLAG_[0-9A-Z]*=//p' "$c/labs/team-$t/.env"); do
		[ "$t $f" = "02 $(sed -n 's/^FLAG_00=//p' "$c/labs/team-02/.env")" ] && continue
		grep -rqF -- "$f" "$kit" && leaks="$leaks $t"
	done
done
check "and it holds no flag but its own Welcome" '[ -z "$leaks" ]'
check "each lab plays with its team's flags" \
	'[ "$(grep ^FLAG_01= "$c/labs/team-02/.env")" = "$(grep ^FLAG_01= "$c/class/team-02.env")" ] && ! grep -qF "$(grep ^FLAG_01= "$c/class/team-02.env")" "$c/labs/team-03/.env"'
check "the labs do not share secrets" '[ "$(cat "$c"/labs/*/.env | grep ^JWT_SECRET= | sort -u | wc -l)" = 3 ]'
check "the server keeps no player's key" '! grep -rq "key-team" "$c/gateway"'
check "only the VPN's port is open to the world" '[ "$(grep -c "0\.0\.0\.0" "$c/gateway/compose.yml")" = 1 ] && grep -q "0.0.0.0:1194:1194/udp" "$c/gateway/compose.yml"'
check "what is not named is dropped" '[ "$(grep -c "policy drop" "$c/gateway/gateway.nft")" = 2 ]'
check "a course is never overwritten" '! host up 5 ctf.example.org >/dev/null 2>&1 && ! host up 3 other.example.org >/dev/null 2>&1 && grep -q "^TEAMS=3$" "$c/course.env"'
check "make reset names a team that exists" '! host reset 4 >/dev/null 2>&1 && ! host reset x >/dev/null 2>&1'
[ $fail -eq 0 ] && echo "  -- host course checks passed"
exit $fail
