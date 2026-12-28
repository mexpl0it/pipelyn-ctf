#!/bin/sh
# Creates .env from .env.example on first run (fresh random secrets and flags),
# recomputes the host ports from PORT_OFFSET on every run, and renders the
# player's start notes. Safe to run repeatedly: existing values are kept.
set -eu
cd "$(dirname "$0")/.."

# .env holds every flag and password: only you may read it. The start kit below stays readable.
kit_umask=$(umask)
umask 077

# Copy every setting of .env.example whose key is not in .env yet, generating
# @token@ values: all of them on the first run, only new ones after an upgrade.
[ -f .env ] && existing=.env || existing=/dev/null
pool=$(od -An -v -tx1 -N2048 /dev/urandom | tr -d ' \n')
awk -v pool="$pool" -v fresh="$([ "$existing" = /dev/null ] && echo 1)" '
	BEGIN {
		pos = 1
		nw = split("amber barley cask copper delta ember fennel harbor hazel juniper kettle lantern maple meadow oak pepper quarry river saffron tide willow", words, " ")
	}
	function hex(n,   s) { s = substr(pool, pos, n); pos += n; return s }
	# hex to number BY HAND. in awk. why
	function num(   h, i, v) {
		h = hex(4); v = 0
		for (i = 1; i <= 4; i++) v = v * 16 + index("0123456789abcdef", substr(h, i, 1)) - 1
		return v
	}
	function gen(tok) {
		if (tok == "hex16") return hex(16)
		if (tok == "hex32") return hex(32)
		if (tok == "key") return "pk_" hex(8) "_" hex(32)
		if (tok == "words") return words[num() % nw + 1] "-" words[num() % nw + 1] "-" sprintf("%04d", num() % 10000)
		if (tok ~ /^flag:/) return "PIPE{" substr(tok, 6) "_" hex(8) "}"
		if (tok ~ /^ref:/) return vals[substr(tok, 5)]
		print "init-env: unknown token @" tok "@" > "/dev/stderr"; exit 1
	}
	FILENAME == ARGV[1] { if (match($0, /^[A-Z0-9_]+=/)) vals[substr($0, 1, RLENGTH - 1)] = substr($0, RLENGTH + 1); next }
	/^[A-Z0-9_]+=/ {
		key = substr($0, 1, index($0, "=") - 1)
		if (key in vals) next
		val = substr($0, index($0, "=") + 1)
		if (val ~ /^@[^@]+@$/) val = gen(substr(val, 2, length(val) - 2))
		vals[key] = val
		print key "=" val
		next
	}
	fresh { print }
' "$existing" .env.example > .env.new
if [ "$existing" = /dev/null ]; then
	mv .env.new .env
	echo "init-env: created .env with fresh secrets and flags"
elif [ -s .env.new ]; then
	cat .env.new >> .env
	echo "init-env: added $(wc -l < .env.new | tr -d ' ') new setting(s) to .env"
	rm -f .env.new
else
	rm -f .env.new
fi

# The lab is deliberately vulnerable: it listens on loopback, or for a hosted course on the
# address of a private network or VPN that only its players reach. Never on every
# interface or a public address.
bind4=$(sed -n 's/^BIND_ADDR=//p' .env)
bind6=$(sed -n 's/^BIND_ADDR6=//p' .env)
# Compose takes the last line, also one with export, and the shell's value before the file's.
if [ "$(grep -v '^[[:space:]]*#' .env | grep -c BIND_ADDR)" != 2 ] ||
	[ "${BIND_ADDR-$bind4}" != "$bind4" ] || [ "${BIND_ADDR6-$bind6}" != "$bind6" ]; then
	echo "init-env: BIND_ADDR or BIND_ADDR6 is set more than once, so it is not clear where the lab listens." >&2
	echo "  Keep one line for each in .env, and none in your shell: unset BIND_ADDR BIND_ADDR6" >&2
	exit 1
fi
# wtf does this even mean (private adresses only. had to ask)
if ! printf '%s\n' "$bind4" | grep -Eq '^([0-9]{1,3}\.){3}[0-9]{1,3}$' ||
	! printf '%s\n' "$bind4" | grep -Eq '^(127\.|10\.|192\.168\.|172\.(1[6-9]|2[0-9]|3[01])\.|100\.(6[4-9]|[7-9][0-9]|1[01][0-9]|12[0-7])\.)' ||
	! printf '%s\n' "$bind6" | grep -Eiq '^(::1|f[cd][0-9a-f]{2}:[0-9a-f:]*)$'; then
	echo "init-env: BIND_ADDR=$bind4 BIND_ADDR6=$bind6 would put this deliberately vulnerable lab where" >&2
	echo "  the internet may reach it. Use 127.0.0.1 and ::1, or for a hosted course the address of" >&2
	echo "  a private network or VPN only your players reach (INSTRUCTORS.md, Hosting a course)." >&2
	exit 1
fi

offset=$(sed -n 's/^PORT_OFFSET=//p' .env)
offset=${offset:-0}
grep -v '^PORT_[A-Z]*=' .env | grep -v '^# Host ports' > .env.tmp || true
{
	echo "PORT_OFFSET=$offset"
	echo "# Host ports (derived from PORT_OFFSET by scripts/init-env.sh)"
	echo "PORT_WEB=$((8080 + offset))"
	echo "PORT_RELAY=$((8443 + offset))"
	echo "PORT_REGISTRY=$((5000 + offset))"
	echo "PORT_SFTP=$((2222 + offset))"
	echo "PORT_CATCHER=$((9000 + offset))"
	echo "PORT_CTFD=$((8000 + offset))"
	echo "PORT_WRITEUPS=$((8001 + offset))"
} >> .env.tmp
mv .env.tmp .env

# Player start kit: replace @@NAME@@ with values from .env.
umask "$kit_umask"
mkdir -p player/generated
for t in player/templates/*; do
	[ -f "$t" ] || continue
	awk '
		FNR == NR { if (match($0, /^[A-Z0-9_]+=/)) env[substr($0, 1, RLENGTH - 1)] = substr($0, RLENGTH + 1); next }
		{
			out = ""
			while (match($0, /@@[A-Z0-9_]+@@/)) {
				name = substr($0, RSTART + 2, RLENGTH - 4)
				out = out substr($0, 1, RSTART - 1) env[name]
				$0 = substr($0, RSTART + RLENGTH)
			}
			print out $0
		}
	' .env "$t" > "player/generated/$(basename "$t")"
done
