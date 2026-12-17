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

pw=$(sed -n 's/^MILA_PASSWORD=//p' "$tmp/.env")
if grep -q -- "$pw" "$tmp/player/generated/notes-mila.md" && ! grep -q '@@' "$tmp/player/generated/notes-mila.md"; then
	ok "player notes filled in"
else
	bad "player notes filled in"
fi

[ $fail -eq 0 ] && echo "  -- host env checks passed"
exit $fail
