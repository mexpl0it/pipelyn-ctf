#!/bin/sh
# Host-side checks for scripts/compose-up.sh: `compose up -d` that recreates a
# container rootless Podman could not start ("... doesn't map UID 1001"), and
# passes every other failure on. The Podman bug cannot be caused on demand, so a
# stand-in compose plays the two runs where it happened (see the script).
set -u
root=$(cd "$(dirname "$0")/../.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
fail=0
ok() { echo "  ok    $1"; }
bad() { echo "  FAIL  $1"; fail=1; }

# The stand-in: every call is logged; `up` answers with the next line of $tmp/ups
# (ok, uid, gid or other), `ps` lists ctfd as created while the last up failed on it.
cat > "$tmp/compose" <<'EOF'
#!/bin/sh
echo "$*" >> "$STATE/calls"
case $* in
*" up -d"*)
	n=$(($(cat "$STATE/n" 2>/dev/null || echo 0) + 1)); echo $n > "$STATE/n"
	echo " Container x-ctfd-1  Starting"
	case $(sed -n "${n}p" "$STATE/ups") in
	ok) echo " Container x-ctfd-1  Started"; echo running > "$STATE/ctfd"; exit 0 ;;
	uid) echo "Error response from daemon: container uses ID mappings ([]specs.LinuxIDMapping{specs.LinuxIDMapping{ContainerID:0x3e8, HostID:0x0, Size:0x1}}), but doesn't map UID 1001" >&2
		echo created > "$STATE/ctfd"; exit 1 ;;
	gid) echo "Error response from daemon: crun: write to \`/proc/sys/net/ipv4/ping_group_range\` (are all the IDs mapped in the user namespace?): Invalid argument: OCI runtime error" >&2
		echo created > "$STATE/ctfd"; exit 1 ;;
	map) echo "Error response from daemon: crun: write file \`/proc/41/uid_map\`: Operation not permitted: OCI permission denied" >&2
		echo created > "$STATE/ctfd"; exit 1 ;;
	eof) echo 'error during connect: Post "http://%2Frun%2Fpodman%2Fpodman.sock/v1.41/containers/create": EOF' >&2; echo created > "$STATE/ctfd"; exit 1 ;;
	*) echo "Error response from daemon: no space left on device" >&2; exit 1 ;;
	esac ;;
*" ps -a"*) printf 'ctfd %s\nseed exited\nweb running\n' "$(cat "$STATE/ctfd" 2>/dev/null || echo running)" ;;
*" rm "*) echo running > "$STATE/ctfd" ;;
esac
EOF
play() {  # play UPS... : run compose-up.sh against the stand-in, up answering UPS in turn
	export STATE="$tmp/$1"; shift
	mkdir -p "$STATE"
	printf '%s\n' "$@" > "$STATE/ups"
	UP_ARGS=--build sh "$root/scripts/compose-up.sh" sh "$tmp/compose" -p x >"$STATE/out" 2>&1
}

echo "== host/compose-up.sh"
play fine ok; rc=$?
if [ $rc -eq 0 ] && [ "$(cat "$tmp/fine/calls")" = "-p x up -d --build" ]; then ok "a good up runs once"; else bad "a good up runs once"; fi
if grep -q "x-ctfd-1  Started" "$tmp/fine/out"; then ok "and shows compose's output"; else bad "and shows compose's output"; fi

play once uid ok; rc=$?
if [ $rc -eq 0 ]; then ok "a container Podman could not start is created again"; else bad "a container Podman could not start is created again"; fi
if [ "$(cat "$tmp/once/calls" 2>/dev/null | tr '\n' '|')" = "-p x up -d --build|-p x ps -a --format {{.Service}} {{.State}}|-p x rm -f -s ctfd|-p x up -d --build|" ]; then
	ok "only that container is removed, then up runs again"
else
	bad "only that container is removed, then up runs again: $(tr '\n' '|' < "$tmp/once/calls" 2>/dev/null)"
fi
if grep -q "doesn't map UID" "$tmp/once/out" && grep -qi "podman" "$tmp/once/out"; then ok "it says what it does and why"; else bad "it says what it does and why"; fi

play later gid ok; rc=$?
if [ $rc -eq 0 ] && grep -q "rm -f -s ctfd" "$tmp/later/calls"; then ok "also when crun is the one that trips over the ID mapping"; else bad "also when crun is the one that trips over the ID mapping"; fi

play mapped map ok; rc=$?
if [ $rc -eq 0 ] && grep -q "rm -f -s ctfd" "$tmp/mapped/calls"; then ok "or cannot write the mapping at all"; else bad "or cannot write the mapping at all"; fi

play service eof ok; rc=$?
if [ $rc -eq 0 ] && grep -q "rm -f -s ctfd" "$tmp/service/calls"; then ok "when Podman's service stops halfway, the half-made container is made again"; else bad "when Podman's service stops halfway, the half-made container is made again"; fi

play other other; rc=$?
if [ $rc -ne 0 ] && [ "$(wc -l < "$tmp/other/calls")" -eq 1 ]; then ok "any other failure is passed on, untouched"; else bad "any other failure is passed on, untouched"; fi
if grep -q "no space left" "$tmp/other/out"; then ok "with compose's own error"; else bad "with compose's own error"; fi

play stuck uid uid uid uid uid; rc=$?
ups=$(grep -c " up -d" "$tmp/stuck/calls")
if [ $rc -ne 0 ] && [ "$ups" -eq 3 ]; then ok "it gives up after three tries"; else bad "it gives up after three tries (exit $rc, $ups ups)"; fi

[ $fail -eq 0 ] && echo "  -- host compose-up checks passed"
exit $fail
