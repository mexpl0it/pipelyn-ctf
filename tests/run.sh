#!/bin/bash
# Runs every control test and solve script against a running stack.
# Usage: run.sh [pattern]   (pattern filters file names, e.g. "controls/01")
cd "$(dirname "$0")" || exit 1
BASE=${BASE:-http://proxy:8080}

for _ in $(seq 90); do
	curl -sf --max-time 2 "$BASE/api/health" >/dev/null && break
	sleep 1
done

failed=()
for f in controls/*.sh solve/*.sh; do
	[ -f "$f" ] || continue
	case $f in *"${1:-}"*) ;; *) continue ;; esac
	echo "== $f"
	bash "$f" || failed+=("$f")
done

echo
if [ ${#failed[@]} -eq 0 ]; then
	echo "ALL PASSED"
else
	echo "FAILED: ${failed[*]}"
	exit 1
fi
