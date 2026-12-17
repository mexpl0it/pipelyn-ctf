#!/bin/bash
# Challenge 1, Silent Scanner (F1). The nightly rescan has failed for three
# weeks because the non-root runner cannot create the scanner's default cache
# dir, and failures of scheduled runs notify nobody. Run the scanner with a
# cache dir it can write and it finds the advisory that appeared after the
# last push.
. "$(dirname "$0")/../lib.sh"
MILA=$(login mila@hoppa.ctf "$MILA_PASSWORD")
export PIPESCAN_REGISTRY_USER=scanner PIPESCAN_REGISTRY_PASSWORD=$REGISTRY_SCAN_PASSWORD
IMAGE=registry:5000/cell/api:1.9

# Control: every push scan is green, so nobody looked.
req GET "/api/v1/ci/runs?event=push" "$MILA"
check_jq '[.[] | select(.status != "succeeded")] | length' 0 "push scans all succeeded"
req GET "/api/v1/ci/runs?event=schedule" "$MILA"
LAST=$(jq -r 'sort_by(.started_at) | last | .id' <<<"$BODY")
req GET "/api/v1/ci/runs/$LAST" "$MILA"
check_jq .status failed "the last nightly rescan failed"
check_contains "mkdir /usr/share/pipescan: permission denied" "its log shows why"

# Run the scanner like the nightly job: as the non-root runner (uid 1001).
as_runner() {
	if [ "$(id -u)" = 0 ]; then setpriv --reuid=1001 --regid=1001 --clear-groups "$@"; else "$@"; fi
}

out=$(as_runner pipescan image "$IMAGE" 2>&1); code=$?
check_eq "$code" 1 "default cache dir: the scanner exits with an error"
BODY=$out check_contains "INFO  updating advisory database from registry:5000/ci/advisory-db:1
FATAL failed to prepare cache: mkdir /usr/share/pipescan: permission denied" "default cache dir: same output as the nightly job"

out=$(as_runner pipescan image --cache-dir /tmp/pipescan-test "$IMAGE" 2>&1); code=$?
check_eq "$code" 4 "writable cache dir: the scanner reports vulnerabilities (exit 4)"
BODY=$out check_contains "pipelyn-cron" "the vulnerable package is pipelyn-cron"
BODY=$out check_contains "$FLAG_01" "the advisory id is the flag"
check_eq "$(grep -o 'PIPE{silent_scanner_[0-9a-f]*}' <<<"$out" | sort -u | wc -l)" 1 "exactly one advisory matches"

out=$(as_runner pipescan image --cache-dir /tmp/pipescan-test registry:5000/cell/api:1.8 2>&1); code=$?
check_eq "$code" 1 "the scanner account cannot pull other tags"
summary
