#!/bin/sh
# Classroom mode: one scoreboard for a class where every team plays on its own
# lab, on its own machine (see INSTRUCTORS.md, Classrooms).
#
#   classroom.sh new TEAMS   make classroom/: a file per team, and scoreboard.env
#   classroom.sh new open    an open class: players make their own teams and download
#                            their team file from the scoreboard (INSTRUCTORS.md, An open scoreboard)
#   classroom.sh up          start the class scoreboard
#   classroom.sh down        stop it, keep its state
#   classroom.sh copies      list submissions of another team's flag
#   classroom.sh compose ... any docker compose command on the scoreboard
#
# A team file holds that team's flags. `make join TEAM=<file>` puts them into the
# team's lab, and the class scoreboard accepts a flag only from the team it
# belongs to. The scoreboard listens on localhost unless CLASS_BIND names the
# instructor's address on the classroom network; the labs always stay local.
# Settings for `new`: CLASS_DIR (classroom), CLASS_BIND (127.0.0.1),
# CLASS_PORT (8100), CLASS_HOST (the name teams use; scoreboard.localhost on
# 127.0.0.1), CLASS_URL (the whole address teams get, http://CLASS_HOST:CLASS_PORT),
# CLASS_LAB_HOST (the name of every team's lab in the challenges and walkthrough
# links: pipelyn.localhost, or for a hosted course the name all labs share).
# CLASS_EXTRA adds a compose file: scripts/host.sh puts the scoreboard behind its VPN.
set -eu
cd "$(dirname "$0")/.."
dir=${CLASS_DIR:-classroom}
COMPOSE=${COMPOSE:-docker compose}
export COMPOSE_BAKE=${COMPOSE_BAKE:-false} COMPOSE_PARALLEL_LIMIT=${COMPOSE_PARALLEL_LIMIT:-1}
die() { echo "classroom: $*" >&2; exit 1; }
setting() { sed -n "s/^$1=//p" "$dir/scoreboard.env"; }

new() {
	teams=${1:-} open=
	[ "$teams" != open ] || { open=1 teams=0; }
	case $teams in '' | *[!0-9]*) die "how many teams? make classroom TEAMS=12, or TEAMS=open" ;; esac
	if [ -z "$open" ] && { [ "$teams" -lt 1 ] || [ "$teams" -gt 99 ]; }; then die "a class has 1 to 99 teams"; fi
	bind=${CLASS_BIND:-127.0.0.1}
	echo "$bind" | grep -Eq '^[0-9]{1,3}(\.[0-9]{1,3}){3}$' || die "CLASS_BIND must be an IPv4 address, not $bind"
	[ "$bind" != 0.0.0.0 ] || die "the scoreboard never listens on every address: set CLASS_BIND to your address on the classroom network"
	port=${CLASS_PORT:-8100}
	case $port in '' | *[!0-9]*) die "CLASS_PORT must be a port number" ;; esac
	host=${CLASS_HOST:-}
	[ -n "$host" ] || { [ "$bind" = 127.0.0.1 ] && host=scoreboard.localhost || host=$bind; }
	url=${CLASS_URL:-http://$host:$port}
	echo "$url" | grep -Eq '^https?://[A-Za-z0-9.-]+(:[0-9]+)?/?$' || die "CLASS_URL must look like http://name:port or https://name, not $url"
	lab_host=${CLASS_LAB_HOST:-pipelyn.localhost}
	echo "$lab_host" | grep -Eq '^[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?$' || die "CLASS_LAB_HOST must be a host name, not $lab_host"
	[ ! -e "$dir/scoreboard.env" ] || die "$dir/ already holds a class, and its teams may have their files. Delete $dir/ to start a new class."

	umask 077
	mkdir -p "$dir"
	new=$(mktemp -d "$dir/.new.XXXXXX")
	trap 'rm -rf "$new"' EXIT
	pool=$(od -An -v -tx1 -N$((teams * 80 + 64)) /dev/urandom | tr -d ' \n')
	awk -v pool="$pool" -v teams="$teams" -v out="$new" -v bind="$bind" -v port="$port" -v url="${url%/}" -v lab_host="$lab_host" -v open="$open" '
		BEGIN {
			pos = 1
			nw = split("amber barley cask copper delta ember fennel harbor hazel juniper kettle lantern maple meadow oak pepper quarry river saffron tide willow", words, " ")
		}
		function hex(n,   s) { s = substr(pool, pos, n); pos += n; return s }
		# Yes, the same function as in init-env.sh. Copy, paste, pray.
		function num(   h, i, v) {
			h = hex(4); v = 0
			for (i = 1; i <= 4; i++) v = v * 16 + index("0123456789abcdef", substr(h, i, 1)) - 1
			return v
		}
		# The settings of .env.example that are flags, or secrets that are flags.
		/^[A-Z0-9_]+=@(flag|ref):[^@]+@$/ {
			key = substr($0, 1, index($0, "=") - 1)
			keys[++nk] = key
			tok[key] = substr($0, index($0, "=") + 2)
			sub(/@$/, "", tok[key])
		}
		END {
			sb = out "/scoreboard.env"
			print "# Pipelyn classroom: the class scoreboard'"'"'s settings and every team'"'"'s flags." > sb
			print "# Keep this file to yourself. Start the scoreboard with: make classroom-up" > sb
			print "SECRET_KEY=" hex(32) > sb
			print "CTFD_ADMIN_PASSWORD=" hex(16) > sb
			print "CLASS_BIND=" bind > sb
			print "CLASS_PORT=" port > sb
			print "CLASS_URL=" url > sb
			print "# The name of every team'"'"'s lab, in the challenges and the walkthrough links." > sb
			print "LAB_HOST=" lab_host > sb
			if (open) {
				print "# An open class: players make their own teams; their flags derive from this secret." > sb
				print "CLASS_OPEN=1" > sb
				print "CLASS_FLAG_SECRET=" hex(32) > sb
			} else {
				list = ""
				for (t = 1; t <= teams; t++) list = list (t > 1 ? " " : "") sprintf("team-%02d", t)
				print "CLASS_TEAMS=" list > sb
			}
			for (t = 1; t <= teams; t++) {
				team = sprintf("team-%02d", t)
				prefix = sprintf("TEAM_%02d_", t)
				f = out "/" team ".env"
				password = words[num() % nw + 1] "-" words[num() % nw + 1] "-" sprintf("%04d", num() % 10000)
				split("", val)
				for (i = 1; i <= nk; i++) if (tok[keys[i]] ~ /^flag:/) val[keys[i]] = "PIPE{" substr(tok[keys[i]], 6) "_" hex(8) "}"
				for (i = 1; i <= nk; i++) if (tok[keys[i]] ~ /^ref:/) {
					if (!(substr(tok[keys[i]], 5) in val)) continue  # a secret that is not a flag stays the lab'"'"'s own
					val[keys[i]] = val[substr(tok[keys[i]], 5)]
				}
				print "# Pipelyn classroom: the flags of " team ". Give this file to " team " only." > f
				print "# In the team'"'"'s lab: make join TEAM=" team ".env" > f
				print "# Then submit flags at CLASS_SCOREBOARD, in team " team " with CLASS_TEAM_PASSWORD." > f
				print "CLASS_TEAM=" team > f
				print "CLASS_TEAM_PASSWORD=" password > f
				print "CLASS_SCOREBOARD=" url > f
				print prefix "PASSWORD=" password > sb
				for (i = 1; i <= nk; i++) {
					if (!(keys[i] in val)) continue
					print keys[i] "=" val[keys[i]] > f
					if (tok[keys[i]] ~ /^flag:/) print prefix keys[i] "=" val[keys[i]] > sb
				}
				close(f)
			}
			close(sb)
		}
	' .env.example
	mv "$new"/* "$dir"/
	if [ -n "$open" ]; then
		echo "classroom: an open class in $dir/: scoreboard.env for you. Players make their own teams"
		echo "and download their team file from the scoreboard. Start it with: make classroom-up"
	else
		echo "classroom: $teams team(s) in $dir/: team-01.env to $(printf 'team-%02d' "$teams").env, and scoreboard.env for you."
		echo "Give each team its own file. Start the scoreboard with: make classroom-up"
	fi
}

# docker compose on the class scoreboard, with the class's settings.
class_env() {
	[ -f "$dir/scoreboard.env" ] || die "no class in $dir/ yet: make classroom TEAMS=<number of teams>"
	CLASS_ENV=$(cd "$dir" && pwd)/scoreboard.env
	export CLASS_ENV
}

compose() {
	class_env
	$COMPOSE -f ctfd/classroom.yml ${CLASS_EXTRA:+-f "$CLASS_EXTRA"} --env-file "$CLASS_ENV" "$@"
}

up() {
	class_env
	# compose up -d --build, past rootless Podman's "doesn't map UID" (scripts/compose-up.sh)
	UP_ARGS=--build sh scripts/compose-up.sh $COMPOSE -f ctfd/classroom.yml ${CLASS_EXTRA:+-f "$CLASS_EXTRA"} --env-file "$CLASS_ENV"
	probe="http://$(setting CLASS_BIND):$(setting CLASS_PORT)/"
	i=0
	until curl -sf --max-time 2 -o /dev/null "$probe"; do
		i=$((i + 1))
		[ $i -lt 120 ] || die "the scoreboard did not answer at $probe within 120 s (see: sh scripts/classroom.sh compose logs ctfd)"
		sleep 1
	done
	echo "The class scoreboard is up at $(setting CLASS_URL)"
	echo "Admin: admin, password CTFD_ADMIN_PASSWORD in $dir/scoreboard.env. Teams: $(setting CLASS_TEAMS)"
}

copies() {
	compose exec -T -w /opt/CTFd -e PYTHONPATH=/opt/CTFd ctfd python /opt/pipelyn-ctfd/copies.py 2>/dev/null |
		grep -E "submitted|No team" || die "could not read the scoreboard: is it up? (make classroom-up)"
}

case ${1:-} in
new) new "${2:-}" ;;
up) up ;;
down) compose down ;;
copies) copies ;;
compose) shift; compose "$@" ;;
*)
	awk 'NR > 1 && /^#/ { sub(/^# ?/, ""); print; next } NR > 1 { exit }' "$0"
	exit 2
	;;
esac
