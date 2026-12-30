#!/bin/sh
# Host-side checks for scripts/wait.sh, the end of `make up`: it names an address to open only once
# that address answers. Curl is a stand-in; the scoreboard takes a few tries, like CTFd's first start.
set -u
root=$(cd "$(dirname "$0")/../.." && pwd)
tmp=$(mktemp -d) || exit 1
trap 'rm -rf "$tmp"' EXIT
fail=0
check() { if eval "$2"; then echo "  ok    $1"; else echo "  FAIL  $1"; fail=1; fi; }

mkdir -p "$tmp/scripts" "$tmp/player" "$tmp/bin"
cp "$root/scripts/wait.sh" "$root/scripts/init-env.sh" "$tmp/scripts/"
cp "$root/.env.example" "$tmp/"
cp -R "$root/player/templates" "$tmp/player/"
sh "$tmp/scripts/init-env.sh" >/dev/null
cat > "$tmp/bin/curl" <<'STUB_END'
#!/bin/sh
case "$*" in *:8000/*) echo x >> "$TRIES"; [ "$(wc -l < "$TRIES")" -ge 4 ] ;; esac
STUB_END
printf '#!/bin/sh\n' > "$tmp/bin/sleep"
chmod +x "$tmp"/bin/*
wait_sh() { : > "$tmp/tries"; TRIES=$tmp/tries PATH="$tmp/bin:$PATH" sh "$tmp/scripts/wait.sh" > "$tmp/out" 2>&1; }

echo "== host/wait.sh"
wait_sh; rc=$?
check "make up waits until the scoreboard answers" '[ $rc -eq 0 ] && [ "$(wc -l < "$tmp/tries")" -ge 4 ]'
check "then names it as the page to open" 'grep -q "^    http://pipelyn.localhost:8000$" "$tmp/out"'
echo "CLASS_SCOREBOARD=http://scoreboard.localhost:8100" >> "$tmp/.env"
wait_sh; rc=$?
check "a lab in a class names the class's scoreboard, and does not wait for its own" \
	'[ $rc -eq 0 ] && [ ! -s "$tmp/tries" ] && grep -q "^    http://scoreboard.localhost:8100$" "$tmp/out"'
[ $fail -eq 0 ] && echo "  -- host wait checks passed"
exit $fail
