#!/bin/sh
# Host-side checks for `make kali` (scripts/kali.sh, services/kali/): where the box sits, the `docker`
# command inside it, and what reaches a player's own Kali over SSH. Docker and SSH are stand-ins;
# tests/kali/run.sh plays every challenge in the real box.
set -u
root=$(cd "$(dirname "$0")/../.." && pwd)
tmp=$(mktemp -d) || exit 1
trap 'rm -rf "$tmp"' EXIT
fail=0
ok() { echo "  ok    $1"; }
bad() { echo "  FAIL  $1"; fail=1; }
check() { if eval "$2"; then ok "$1"; else bad "$1"; fi; }

echo "== host/kali.sh"
python3 - "$root/docker-compose.yml" <<'PY' || fail=1
import sys
fails = 0
def check(what, ok):
    global fails
    print(f"  {'ok  ' if ok else 'FAIL'}  {what}")
    fails += not ok
text = open(sys.argv[1]).read()
box = text.split("\n  kali:\n")[1].split("\n\n")[0] if "\n  kali:\n" in text else ""
check("the box is on the players' network only, which has no way out", "networks: [player]" in box and "network_mode" not in box)
check("it opens no ports and gets no extra rights", bool(box) and not any(w in box for w in ("ports:", "privileged", "cap_add", "docker.sock")))
check("make up leaves it out", "profiles: [tools]" in box)
sys.exit(1 if fails else 0)
PY

# In the box there is no Docker: the walkthroughs' `docker compose run --rm <tool>` runs the tool itself.
mkdir "$tmp/bin"
for tool in scanner agentctl; do printf '#!/bin/sh\necho "%s:$*"\n' $tool > "$tmp/bin/$tool"; done
chmod +x "$tmp"/bin/*
shim() { PATH="$tmp/bin:$PATH" sh "$root/services/kali/docker" "$@"; }
check "the walkthroughs' scanner command works as written" '[ "$(shim compose run --rm scanner image registry:5000/cell/api:1.9)" = "scanner:image registry:5000/cell/api:1.9" ]'
check "and agentctl's, with -T too" '[ "$(shim compose run --rm -T agentctl enroll --token x)" = "agentctl:enroll --token x" ]'
mkdir "$tmp/state"; echo key > "$tmp/state/agent.json"
AGENTCTL_HOME=$tmp/state shim volume rm pipelyn_agentctl >/dev/null
check "and the one that lets agentctl enroll again" '[ ! -e "$tmp/state/agent.json" ]'
shim ps >"$tmp/out" 2>&1; rc=$?
check "any other docker command says why it does not work" '[ $rc -eq 127 ] && grep -q "no Docker in this box" "$tmp/out"'

# A lab of its own to run scripts/kali.sh in.
lab=$tmp/lab
mkdir -p "$lab/player" "$lab/services"
cp "$root/.env.example" "$root/LICENSE" "$lab/"
cp -R "$root/scripts" "$lab/"
cp -R "$root/player/templates" "$lab/player/"
for d in api engine agent scanner base; do cp -R "$root/services/$d" "$lab/services/"; done
sed -i 's/^PORT_OFFSET=.*/PORT_OFFSET=100/' "$lab/.env.example"
cat > "$tmp/compose" <<EOF
#!/bin/sh
echo "\$*" >> "$tmp/compose.log"
case "\$*" in "ps -q proxy") cat "$tmp/running" ;; esac
EOF
# The other end of the SSH connection: it unpacks what it is sent in a home folder of its own.
mkdir "$tmp/home"
cat > "$tmp/bin/ssh" <<EOF
#!/bin/sh
echo "\$*" >> "$tmp/ssh.log"
case "\$*" in
*"-O check"*) [ -e "$tmp/stays" ] ;;
*"-O exit"*) exit 0 ;;
*" -N "*) [ ! -e "$tmp/taken" ] ;;
*) for last; do :; done; cd "$tmp/home" && HOME="$tmp/home" sh -c "\$last" ;;
esac
EOF
chmod +x "$tmp/compose" "$tmp/bin/ssh"
kali() { : > "$tmp/compose.log"; : > "$tmp/ssh.log"; PATH="$tmp/bin:$PATH" COMPOSE=$tmp/compose SSH="${1:-}" sh "$lab/scripts/kali.sh" > "$tmp/out" 2>&1; }

: > "$tmp/running"
kali; rc=$?
check "without a running lab it says to start one" '[ $rc -ne 0 ] && grep -q "make up" "$tmp/out" && ! grep -q "run" "$tmp/compose.log"'
echo abc > "$tmp/running"
kali; rc=$?
check "it builds the box, then opens it" '[ $rc -eq 0 ] && [ "$(grep -oE "build|run --rm kali" "$tmp/compose.log" | tr "\n" " ")" = "build run --rm kali " ]'

for who in "-oProxyCommand=id" "kali@1.2.3.4 id" 'kali@$(id)' "a@b@c"; do
	kali "$who"; rc=$?
	check "it refuses SSH=$who" '[ $rc -ne 0 ] && grep -q "SSH=" "$tmp/out" && [ ! -s "$tmp/ssh.log" ]'
done
kali kali@192.168.56.101; rc=$?
missing=""
for p in 8180 8543 5100 2322 9100 8100 8101; do grep -q -- "-R localhost:$p:127.0.0.1:$p " "$tmp/ssh.log" || missing="$missing $p"; done
check "your own Kali gets the lab's seven ports" '[ $rc -eq 0 ] && [ -z "$missing" ]'
[ $rc -eq 0 ] || cat "$tmp/out"
check "on its own localhost only" 'grep -q -- "-R " "$tmp/ssh.log" && ! grep -oE -- "-R [^ ]+" "$tmp/ssh.log" | grep -qv "^-R localhost:"'
check "and the kit, in ~/pipelyn-kit" '[ -x "$tmp/home/pipelyn-kit/scanner" ] && [ -x "$tmp/home/pipelyn-kit/agentctl" ] && [ -f "$tmp/home/pipelyn-kit/player/generated/notes-mila.md" ]'
check "with the addresses the walkthroughs use" 'grep -q "http://pipelyn.localhost:8180" "$tmp/home/pipelyn-kit/README.md"'
leaks=""
for v in $(sed -n -E 's/^(FLAG_(0[1-9]|1[01]|FINAL)|JWT_SECRET|STAFF_PASSWORD|ADMIN_API_KEY|CTFD_ADMIN_PASSWORD)=//p' "$lab/.env"); do
	grep -rqF -- "$v" "$tmp/home" && leaks=yes
done
check "but no flag to find and no password of the lab" '[ -z "$leaks" ] && [ -d "$tmp/home/pipelyn-kit" ]'
[ -d "$tmp/home/pipelyn-kit" ] && echo mine > "$tmp/home/pipelyn-kit/my-notes.txt"
kali kali@192.168.56.101
check "doing it again keeps your own files there" '[ "$(cat "$tmp/home/pipelyn-kit/my-notes.txt" 2>/dev/null)" = mine ]'
# Closing the terminal (HUP) while it is open: the connection and the kit here must not stay behind.
: > "$tmp/stays"; : > "$tmp/ssh.log"; mkdir "$tmp/tmpdir"
TMPDIR=$tmp/tmpdir PATH="$tmp/bin:$PATH" COMPOSE=$tmp/compose SSH=kali@192.168.56.101 sh "$lab/scripts/kali.sh" > "$tmp/out" 2>&1 &
pid=$!
for _ in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20; do grep -q -- "-O check" "$tmp/ssh.log" && break; sleep 0.25; done
kill -HUP $pid; rm "$tmp/stays"; wait $pid 2>/dev/null
check "closing the terminal closes the connection too" 'grep -q -- "-O exit" "$tmp/ssh.log" && [ -z "$(ls "$tmp/tmpdir")" ]'
: > "$tmp/taken"
kali kali@192.168.56.101; rc=$?
check "a port that is taken there is explained" '[ $rc -ne 0 ] && grep -q "Burp" "$tmp/out"'

[ $fail -eq 0 ] && echo "  -- host kali checks passed"
exit $fail
