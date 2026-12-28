#!/bin/sh
# Host-side checks for scripts/init-env.sh: idempotent, port offset, valid tokens.
set -u
root=$(cd "$(dirname "$0")/../.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
fail=0
ok() { echo "  ok    $1"; }
bad() { echo "  FAIL  $1"; fail=1; }

mkdir -p "$tmp/scripts" "$tmp/player"
cp "$root/scripts/init-env.sh" "$tmp/scripts/"
cp "$root/.env.example" "$tmp/"
cp -R "$root/player/templates" "$tmp/player/"

echo "== host/env.sh"
sh "$tmp/scripts/init-env.sh" >/dev/null || bad "init-env runs"
cp "$tmp/.env" "$tmp/first.env"
sh "$tmp/scripts/init-env.sh" >/dev/null
if cmp -s "$tmp/.env" "$tmp/first.env"; then ok "second run keeps .env unchanged"; else bad "second run keeps .env unchanged"; fi

if grep -Eq '^[A-Z0-9_]+=.*@' "$tmp/.env"; then bad "no generator tokens left"; else ok "no generator tokens left"; fi
if grep -Eq '^FLAG_04=PIPE\{wrong_schedule_[0-9a-f]{8}\}$' "$tmp/.env"; then ok "flag format"; else bad "flag format"; fi
if grep -Eq '^MILA_OLD_KEY=pk_[0-9a-f]{8}_[0-9a-f]{32}$' "$tmp/.env"; then ok "api key format"; else bad "api key format"; fi
f09=$(sed -n 's/^FLAG_09=//p' "$tmp/.env")
if grep -q "^HR_SFTP_PASSWORD=$f09\$" "$tmp/.env"; then ok "HR_SFTP_PASSWORD is FLAG_09"; else bad "HR_SFTP_PASSWORD is FLAG_09"; fi
if grep -q '^PORT_WEB=8080$' "$tmp/.env"; then ok "default web port"; else bad "default web port"; fi

sed -i.bak 's/^PORT_OFFSET=.*/PORT_OFFSET=100/' "$tmp/.env"
sh "$tmp/scripts/init-env.sh" >/dev/null
if grep -q '^PORT_WEB=8180$' "$tmp/.env" && grep -q '^PORT_SFTP=2322$' "$tmp/.env"; then ok "PORT_OFFSET shifts ports"; else bad "PORT_OFFSET shifts ports"; fi
if grep -q "^FLAG_09=$f09\$" "$tmp/.env"; then ok "offset change keeps flags"; else bad "offset change keeps flags"; fi

printf 'NEW_SECRET=@hex16@\nNEW_REF=@ref:FLAG_04@\n' >> "$tmp/.env.example"
before=$(grep -v '^NEW_' "$tmp/.env")
sh "$tmp/scripts/init-env.sh" >/dev/null
if grep -Eq '^NEW_SECRET=[0-9a-f]{16}$' "$tmp/.env"; then ok "new variables are appended to an existing .env"; else bad "new variables are appended to an existing .env"; fi
if grep -q "^NEW_REF=$(sed -n 's/^FLAG_04=//p' "$tmp/.env")\$" "$tmp/.env"; then ok "appended refs use existing values"; else bad "appended refs use existing values"; fi
if [ "$(grep -v '^NEW_' "$tmp/.env")" = "$before" ]; then ok "appending keeps existing values"; else bad "appending keeps existing values"; fi

# The lab listens on loopback, or for a hosted course on a private or VPN address; never
# on every interface or a public address (INSTRUCTORS.md, Hosting a course).
bind() {
	sed -i.bak -e "s/^BIND_ADDR=.*/BIND_ADDR=$1/" -e "s/^BIND_ADDR6=.*/BIND_ADDR6=$2/" "$tmp/.env"
	sh "$tmp/scripts/init-env.sh" >"$tmp/bind.out" 2>&1
}
for addr in 0.0.0.0 203.0.113.5 8.8.8.8 10.0.0 172.32.0.1 100.128.0.1; do
	if bind "$addr" ::1; then bad "refuses BIND_ADDR=$addr"; else ok "refuses BIND_ADDR=$addr"; fi
done
if grep -q "Hosting a course" "$tmp/bind.out"; then ok "the refusal says where to read why"; else bad "the refusal says where to read why"; fi
for addr in :: 2001:db8::1; do
	if bind 127.0.0.1 "$addr"; then bad "refuses BIND_ADDR6=$addr"; else ok "refuses BIND_ADDR6=$addr"; fi
done
for addr in 127.0.0.1 10.8.3.1 172.16.5.1 192.168.1.20 100.100.1.1; do
	if bind "$addr" ::1; then ok "accepts BIND_ADDR=$addr"; else bad "accepts BIND_ADDR=$addr"; fi
done
if bind 10.8.3.1 fd42::1; then ok "accepts a private IPv6 address"; else bad "accepts a private IPv6 address"; fi
bind 127.0.0.1 ::1

# Compose takes the last line, also one with export, and the shell's value before the file's.
cp "$tmp/.env" "$tmp/one.env"
for line in BIND_ADDR=0.0.0.0 "export BIND_ADDR=0.0.0.0" " BIND_ADDR = 0.0.0.0" BIND_ADDR6=::; do
	echo "$line" >> "$tmp/.env"
	if sh "$tmp/scripts/init-env.sh" >"$tmp/bind.out" 2>&1; then bad "refuses a second line: $line"; else ok "refuses a second line: $line"; fi
	cp "$tmp/one.env" "$tmp/.env"
done
for var in BIND_ADDR=0.0.0.0 BIND_ADDR6=::; do
	if env "$var" sh "$tmp/scripts/init-env.sh" >"$tmp/bind.out" 2>&1; then bad "refuses $var from the shell"; else ok "refuses $var from the shell"; fi
done
if grep -q "unset BIND_ADDR" "$tmp/bind.out"; then ok "the refusal says how to fix it"; else bad "the refusal says how to fix it"; fi
if env BIND_ADDR=127.0.0.1 sh "$tmp/scripts/init-env.sh" >/dev/null 2>&1; then ok "accepts the same value from the shell"; else bad "accepts the same value from the shell"; fi

# .env holds every flag and password; the start kit is for the containers and the player.
chmod 664 "$tmp/.env"
(umask 002; sh "$tmp/scripts/init-env.sh" >/dev/null)
if [ -z "$(find "$tmp/.env" -perm /077)" ]; then ok "only you can read .env"; else bad "only you can read .env"; fi
if [ -n "$(find "$tmp/player/generated/notes-mila.md" -perm -044)" ]; then ok "the start kit stays readable"; else bad "the start kit stays readable"; fi

pw=$(sed -n 's/^MILA_PASSWORD=//p' "$tmp/.env")
if grep -q -- "$pw" "$tmp/player/generated/notes-mila.md" && ! grep -q '@@' "$tmp/player/generated/notes-mila.md"; then
	ok "player notes filled in"
else
	bad "player notes filled in"
fi

[ $fail -eq 0 ] && echo "  -- host env checks passed"
exit $fail
