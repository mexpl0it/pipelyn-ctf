#!/bin/sh
# A whole course on one server (INSTRUCTORS.md, Hosting a course): a lab per team, the
# class scoreboard, and an OpenVPN server that leads every team to its own lab and the
# scoreboard, and to nothing else. Needs Docker or Podman; no root, no VPN software.
#
#   host.sh up TEAMS ADDRESS   make the course in course/ the first time, then start it
#   host.sh status                       which labs are up, and who is connected
#   host.sh reset [TEAM]                 a fresh lab for one team, or for all; points stay
#   host.sh writeups                     open the writeups in every lab, after the course
#   host.sh down                         stop everything; keep the points
#
# ADDRESS is the server's name or address as the players reach it. The VPN's port
# (VPN_PORT, 1194/udp) is the only one open to them; labs publish no ports at all.
# Every team has one VPN file, for all its players, and sees its lab at 10.66.0.1: the gateway
# picks the lab by the certificate in that file (services/gateway/route.sh). Players get an
# address in 10.66.0.0/16; team 3's lab is at 10.67.3.x.
# Other settings: COURSE_DIR (course), CLASS_PORT (8100, the scoreboard on this server's localhost).
set -eu
cd "$(dirname "$0")/.."
root=$(pwd)
dir=${COURSE_DIR:-course}
COMPOSE=${COMPOSE:-docker compose}
DOCKER=${DOCKER:-docker}
export COMPOSE_BAKE=${COMPOSE_BAKE:-false} COMPOSE_PARALLEL_LIMIT=${COMPOSE_PARALLEL_LIMIT:-1}
name=${COURSE_NAME:-pipelyn-course}
image=pipelyn/gateway:dev
vpn=10.66.0.1
die() { echo "host: $*" >&2; exit 1; }
number() { case $1 in '' | 0* | *[!0-9]* | ????*) return 1 ;; esac; }
setting() { sed -n "s/^$1=//p" "$dir/course.env"; }
teams() { i=1; while [ $i -le "$(setting TEAMS)" ]; do printf 'team-%02d\n' $i; i=$((i + 1)); done; }
net() { n=${1#team-}; echo "${n#0}"; }

new() {
	teams=$1 address=$2 port=${VPN_PORT:-1194}
	number "$teams" && [ "$teams" -le 99 ] || die "how many teams (1 to 99)? make host TEAMS=12 ADDRESS=ctf.example.org"
	number_port=$(echo "$port" | grep -E '^[0-9]{1,5}$') || die "VPN_PORT must be a port number"
	echo "$address" | grep -Eq '^[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?$' ||
		die "which name or IPv4 address do players reach this server at? make host TEAMS=$teams ADDRESS=ctf.example.org"
	case $address in localhost | 127.* | 0.0.0.0) die "players cannot reach this server at $address: use its own name or address" ;; esac
	umask 077
	mkdir -p "$(dirname "$dir")"
	# Made aside and moved when complete, so a failed run leaves no half course.
	tmp=$dir.new
	[ ! -e "$tmp" ] || die "$tmp is left from a run that stopped halfway: delete it and try again"
	mkdir "$tmp"
	CLASS_DIR=$tmp/class CLASS_BIND=127.0.0.1 CLASS_URL=http://$vpn:8100 CLASS_LAB_HOST=$vpn \
		sh scripts/classroom.sh new "$teams" >/dev/null
	printf '%s\n' "TEAMS=$teams" "ADDRESS=$address" "VPN_PORT=$number_port" > "$tmp/course.env"

	mkdir "$tmp/vpn" "$tmp/gateway" "$tmp/labs" "$tmp/kits"
	names=facilitator
	t=1; while [ $t -le "$teams" ]; do names="$names $(printf 'team-%02d' $t)"; t=$((t + 1)); done
	# shellcheck disable=SC2086 # one word per name
	$DOCKER run --rm --network none --entrypoint sh "$image" /gateway/keys.sh $names > "$tmp/keys.tar" 2>"$tmp/keys.log" ||
		{ tail -3 "$tmp/keys.log" >&2; die "could not make the VPN keys"; }
	mkdir "$tmp/keys"
	tar -xf "$tmp/keys.tar" --no-same-owner -C "$tmp/keys"
	for n in $names; do
		[ -s "$tmp/keys/$n.crt" ] || die "could not make the VPN keys"
		{
			echo "# Pipelyn CTF, $n. Connect with: sudo openvpn $n.ovpn"
			printf '%s\n' client "dev tun" "proto udp4" "remote $address $port" nobind persist-key persist-tun \
				"resolv-retry infinite" "remote-cert-tls server" "verify-x509-name server name" "verb 3"
			echo "<ca>"; cat "$tmp/keys/ca.crt"; echo "</ca>"
			echo "<cert>"; cat "$tmp/keys/$n.crt"; echo "</cert>"
			echo "<key>"; cat "$tmp/keys/$n.key"; echo "</key>"
			echo "<tls-crypt>"; cat "$tmp/keys/ta.key"; echo "</tls-crypt>"
		} > "$tmp/vpn/$n.ovpn"
	done
	for f in ca.crt server.crt server.key ta.key; do mv "$tmp/keys/$f" "$tmp/gateway/$f"; done
	rm -r "$tmp/keys" "$tmp/keys.tar" "$tmp/keys.log"

	# duplicate-cn: a team's players share one certificate. No client-to-client, no pushed
	# routes: a player's other traffic stays off the VPN.
	cat > "$tmp/gateway/server.conf" <<EOF
port 1194
proto udp4
dev tun0
topology subnet
server 10.66.0.0 255.255.0.0
duplicate-cn
max-clients 1000
ca ca.crt
cert server.crt
key server.key
dh none
tls-crypt ta.key
remote-cert-tls client
tls-version-min 1.2
keepalive 10 60
persist-key
persist-tun
script-security 2
learn-address /gateway/route.sh
status /tmp/status 10
status-version 2
verb 2
EOF

	cat > "$tmp/gateway/gateway.nft" <<EOF
# Who reaches what. Everything that is not named here is dropped.
table ip pipelyn {
	# player's VPN address : their team's lab. Filled by services/gateway/route.sh.
	map labs {
		type ipv4_addr : ipv4_addr
	}
	chain to_lab {
		type nat hook prerouting priority dstnat;
		iifname tun0 ip daddr $vpn tcp dport 8100 redirect to :8000
		iifname tun0 ip daddr $vpn tcp dport { 8080, 8443, 5000, 2222, 9000, 8001 } dnat to ip saddr map @labs
	}
	chain from_vpn {
		type nat hook postrouting priority srcnat;
		ip saddr 10.66.0.0/16 oifname != tun0 masquerade
	}
	chain through {
		type filter hook forward priority filter; policy drop;
		ct state established,related accept
		iifname tun0 ct status dnat accept
	}
	chain in {
		type filter hook input priority filter; policy drop;
		iifname lo accept
		ct state established,related accept
		ip saddr 10.67.0.0/16 drop
		iifname tun0 icmp type echo-request accept
		udp dport 1194 accept
		tcp dport 8000 accept
	}
}
EOF

	# On top of ctfd/classroom.yml: the scoreboard's proxy lives in the gateway's network,
	# so it sees every player's own VPN address (CTFd limits logins per address). The gateway
	# owns the labs' edge networks: a lab can be reset without touching it.
	{
		echo "services:"
		echo "  proxy:"
		echo "    ports: !reset []"
		echo "    networks: !reset null"
		echo "    network_mode: service:gateway"
		echo "  gateway:"
		echo "    image: $image"
		echo "    user: \"0\""
		echo "    restart: unless-stopped"
		echo "    cap_add: [NET_ADMIN]"
		echo "    devices: [/dev/net/tun]"
		echo "    depends_on: [ctfd]  # one at a time, as in ctfd/classroom.yml"
		echo "    sysctls:"
		echo "      net.ipv4.ip_forward: \"1\""
		echo "    ports:"
		echo "      - \"0.0.0.0:$port:1194/udp\""
		echo "      - \"\${CLASS_BIND}:\${CLASS_PORT}:8000\""
		echo "    volumes:"
		echo "      - $(cd "$(dirname "$dir")" && pwd)/$(basename "$dir")/gateway:/etc/pipelyn:ro"
		echo "    networks:"
		echo "      edge: {}"
		echo "      board: {}"
		t=1
		while [ $t -le "$teams" ]; do
			printf '      lab-%02d:\n        ipv4_address: 10.67.%d.2\n' $t $t
			t=$((t + 1))
		done
		echo "networks:"
		t=1
		while [ $t -le "$teams" ]; do
			printf '  lab-%02d:\n    name: %s-team-%02d-edge\n    internal: true\n' $t "$name" $t
			printf '    ipam:\n      config:\n        - subnet: 10.67.%d.0/28\n' $t
			t=$((t + 1))
		done
	} > "$tmp/gateway/compose.yml"

	# Every lab's settings and start kit, made by the same scripts as any lab's, in a
	# folder that borrows the rest of this repo.
	t=1
	while [ $t -le "$teams" ]; do
		team=$(printf 'team-%02d' $t)
		lab=$tmp/labs/$team
		mkdir -p "$lab/player"
		for f in scripts services .env.example LICENSE; do ln -s "$root/$f" "$lab/$f"; done
		ln -s "$root/player/templates" "$lab/player/templates"
		file=$(cd "$tmp/class" && pwd)/$team.env
		sh "$lab/scripts/init-env.sh" >/dev/null
		sed "s/^LAB_HOST=.*/LAB_HOST=$vpn/" "$lab/.env" > "$lab/.env.new" && mv "$lab/.env.new" "$lab/.env"
		sh "$lab/scripts/join.sh" "$file" >/dev/null
		KIT_VPN=$(cd "$tmp/vpn" && pwd)/$team.ovpn KIT_DIR=$(cd "$tmp/kits" && pwd) sh "$lab/scripts/student-kit.sh" >/dev/null
		t=$((t + 1))
	done
	rm -r "$tmp/kits/pipelyn-kit"
	mv "$tmp" "$dir"
}

have() { [ -f "$dir/course.env" ] || die "no course in $dir/ yet: make host TEAMS=12 ADDRESS=ctf.example.org"; }

board() {
	CLASS_DIR=$dir/class CLASS_EXTRA=$(cd "$dir/gateway" && pwd)/compose.yml COMPOSE_PROJECT_NAME=$name \
		sh scripts/classroom.sh "$@"
}

lab() {  # lab TEAM COMMAND... : COMMAND gets this team's compose command line before "$@"
	team=$1; shift
	COMPOSE_PROJECT_NAME=$name-$team LAB_NET=$(net "$team") "$@"
}
files() { echo "--project-directory $root --env-file $(cd "$dir/labs/$1" && pwd)/.env -f $root/docker-compose.yml -f $root/services/gateway/lab.yml"; }

# shellcheck disable=SC2046,SC2086 # COMPOSE and files are words
lab_compose() { t=$1; shift; lab "$t" $COMPOSE $(files "$t") "$@"; }

answers() {  # the lab answers, its registry is filled, and the VPN gateway reaches it
	board compose exec -T gateway nc -z -w 2 "10.67.$(net "$1").3" 8080 >/dev/null 2>&1 || return 1
	# Python in a string in a shell function in a container. Somewhere a senior developer just woke up screaming.
	lab_compose "$1" exec -T web python -c 'import urllib.request as u
u.urlopen("http://proxy:8080/api/health", timeout=3)
u.urlopen(u.Request("http://proxy:5000/v2/ci/advisory-db/manifests/1", headers={"Accept": "application/vnd.oci.image.manifest.v1+json"}), timeout=3)' >/dev/null 2>&1
}

start() {
	# shellcheck disable=SC2046,SC2086
	lab "$1" sh scripts/compose-up.sh $COMPOSE $(files "$1") >"$dir/labs/$1/up.log" 2>&1 ||
		{ tail -5 "$dir/labs/$1/up.log" >&2; die "$1's lab did not start (see $dir/labs/$1/up.log)"; }
	i=0
	until answers "$1"; do
		i=$((i + 1))
		[ $i -lt 60 ] || die "$1's lab started but does not answer; try: make host-reset TEAM=$(net "$1")"
		sleep 1
	done
	echo "  $1's lab is up"
}

up() {
	# The labs' settings (services/gateway/lab.yml) replace parts of docker-compose.yml: Compose 2.24.4 and up.
	version=$($COMPOSE version --short 2>/dev/null | sed 's/^v//')
	[ -z "$version" ] || [ "$(printf '%s\n' 2.24.4 "$version" | sort -V | head -1)" = 2.24.4 ] || die "Docker Compose $version is too old: a course needs 2.24.4 or newer"
	$DOCKER build -q -t "$image" services/gateway >/dev/null
	if [ -f "$dir/course.env" ]; then
		[ -z "$1" ] || [ "$1" = "$(setting TEAMS)" ] ||
			die "$dir/ already holds a course of $(setting TEAMS) teams, and they may have their kits. make host starts it; for a new one, see INSTRUCTORS.md"
		[ -z "$2" ] || [ "$2" = "$(setting ADDRESS)" ] || die "$dir/ already holds a course at $(setting ADDRESS), and its kits name that address"
	else
		new "$1" "$2"
	fi
	echo "Starting the scoreboard and $(setting TEAMS) lab(s)"
	board up >"$dir/up.log" 2>&1 || { tail -8 "$dir/up.log" >&2; die "the scoreboard did not start (see $dir/up.log)"; }
	for team in $(teams); do start "$team"; done
	port=$(setting VPN_PORT)
	cat <<EOF

The course is up.
  1. Let players in: open UDP port $port on this server's firewall. Open nothing else.
  2. Give every team its kit, from $dir/kits/. Its README tells them how to join.
  3. Follow along: connect with $dir/vpn/facilitator.ovpn and open http://$vpn:8100,
     as admin with the password CTFD_ADMIN_PASSWORD from $dir/class/scoreboard.env.
EOF
}

status() {
	have
	bad=0
	for team in $(teams); do
		if answers "$team"; then echo "$team  up"; else echo "$team  DOWN: make host-reset TEAM=$(net "$team")"; bad=1; fi
	done
	board compose exec -T gateway cat /tmp/status 2>/dev/null | awk -F, '
		$1 == "TITLE" { ok = 1 }
		$1 == "CLIENT_LIST" { n[$2]++ }
		END {
			if (!ok) { print "the VPN gateway is DOWN: make host"; exit 1 }
			# Team 100, if you ever read this: sorry.
			for (t = 1; t < 100; t++) { name = sprintf("team-%02d", t); if (n[name]) printf "%s  %d player(s) connected\n", name, n[name] }
		}' || bad=1
	return $bad
}

reset() {
	have
	if [ -n "$1" ]; then
		n=${1#team-}; n=${n#0}
		number "$n" && [ "$n" -le "$(setting TEAMS)" ] || die "which team (1 to $(setting TEAMS))? make host-reset TEAM=3"
		list=$(printf 'team-%02d' "$n")
	else
		list=$(teams)
	fi
	for team in $list; do
		lab_compose "$team" --profile tools down -v >/dev/null 2>&1 || die "could not stop $team's lab"
		start "$team"
	done
}

writeups() {
	have
	for team in $(teams); do
		env=$dir/labs/$team/.env
		(umask 077; grep -v '^WRITEUPS_SITE=' "$env" > "$env.new"; echo WRITEUPS_SITE=open >> "$env.new"; mv "$env.new" "$env")
		lab_compose "$team" up -d --no-deps writeups >/dev/null 2>&1 || die "could not open $team's writeups"
	done
	echo "The writeups are open: every team finds them at http://$vpn:8001"
}

down() {
	have
	for team in $(teams); do lab_compose "$team" --profile tools down ${1:-} >/dev/null 2>&1 || echo "host: $team's lab did not stop cleanly" >&2; done
	board compose down ${1:-} >/dev/null 2>&1 || die "the scoreboard did not stop cleanly"
	echo "The course is stopped.$([ "${1:-}" = -v ] || echo " make host starts it again, with everyone's points.")"
}

case ${1:-} in
new) $DOCKER build -q -t "$image" services/gateway >/dev/null; [ ! -e "$dir" ] || die "$dir/ exists"; new "${2:-}" "${3:-}" ;;
up) up "${2:-}" "${3:-}" ;;
status) status ;;
reset) reset "${2:-}" ;;
writeups) writeups ;;
down) down ;;
wipe) down -v ;;  # the points too
*)
	awk 'NR > 1 && /^#/ { sub(/^# ?/, ""); print; next } NR > 1 { exit }' "$0"
	exit 2
	;;
esac
