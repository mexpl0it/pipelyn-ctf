#!/bin/sh
# Plays this lab as a team of a class (see INSTRUCTORS.md, Classrooms): copies the
# team's flags and class settings from the file the instructor handed out into
# .env. `make join TEAM=<file>` runs this, then resets the lab so every service
# starts again with the team's flags.
#
# A team file holds the flags of .env.example, the secrets that are flags, and
# CLASS_TEAM, CLASS_TEAM_PASSWORD and CLASS_SCOREBOARD: all of them, with plain
# values (the team password may be empty), and nothing else. Anything else refuses the whole file, so a team file
# can never move the lab, open it to a network or change its other secrets.
set -eu
file=${1:-}
[ -n "$file" ] || { echo "join: which team? make join TEAM=path/to/team-NN.env" >&2; exit 2; }
[ -f "$file" ] || { echo "join: no such file: $file" >&2; exit 1; }
case $file in /*) ;; *) file=$(pwd)/$file ;; esac
cd "$(dirname "$0")/.."

flags=$(sed -n 's/^\([A-Z0-9_]*\)=@flag:[^@]*@$/\1/p' .env.example)
refs=$(for key in $flags; do sed -n "s/^\([A-Z0-9_]*\)=@ref:$key@\$/\1/p" .env.example; done)
keys="CLASS_TEAM CLASS_TEAM_PASSWORD CLASS_SCOREBOARD $(echo $flags $refs)"

problems=$(awk -v keys="$keys" '
	BEGIN { n = split(keys, k, " "); for (i = 1; i <= n; i++) want[k[i]] = 1 }
	/^[ \t]*(#|$)/ { next }
	{
		eq = index($0, "=")
		key = eq ? substr($0, 1, eq - 1) : $0
		if (!eq || !(key in want)) { print "not a team setting: " key; next }
		# Only the team password may be empty: a team of an open class chose its own.
		# a ternary that picks a REGEX. who hurt you
		if (substr($0, eq + 1) !~ (key == "CLASS_TEAM_PASSWORD" ? "^[A-Za-z0-9_{}:/.@-]*$" : "^[A-Za-z0-9_{}:/.@-]+$")) { print "not a plain value: " key; next }
		if (key in seen) { print "set twice: " key; next }
		seen[key] = 1
	}
	END { for (key in want) if (!(key in seen)) print "missing: " key }
' "$file")
if [ -n "$problems" ]; then
	echo "join: $file is not a team file, nothing changed:" >&2
	echo "$problems" | sort | sed 's/^/  /' >&2
	exit 1
fi

sh scripts/init-env.sh >/dev/null
(umask 077; : > .env.join)
awk '
	FNR == NR { if (/^[A-Z0-9_]+=/) { key = substr($0, 1, index($0, "=") - 1); line[key] = $0; order[++n] = key }; next }
	/^[A-Z0-9_]+=/ {
		key = substr($0, 1, index($0, "=") - 1)
		if (key in line) { print line[key]; done[key] = 1; next }
	}
	{ print }
	END {
		for (i = 1; i <= n; i++) if (!(order[i] in done)) {
			if (!header++) print "# Classroom: this lab plays as a team of a class (make join)"
			print line[order[i]]
		}
	}
' "$file" .env > .env.join
cat .env.join > .env
rm -f .env.join
sh scripts/init-env.sh >/dev/null  # puts the derived host ports back at the end

value() { sed -n "s/^$1=//p" .env; }
echo "join: this lab now plays as $(value CLASS_TEAM)."
echo "  Scoreboard: $(value CLASS_SCOREBOARD)"
echo "  Team:       $(value CLASS_TEAM), password $(value CLASS_TEAM_PASSWORD)"
echo "Register on the scoreboard, then join your team with that name and password."
