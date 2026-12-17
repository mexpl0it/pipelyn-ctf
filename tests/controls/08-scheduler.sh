#!/bin/bash
# The scheduler runs active schedules when their cron matches, once per minute,
# and leaves paused schedules alone. Takes up to ~90 s.
. "$(dirname "$0")/../lib.sh"
MILA=$(login mila@hoppa.ctf "$MILA_PASSWORD")

req POST /api/v1/workspaces/marketing/pipelines "$MILA" '{"name":"scheduler-test","description":"from tests","steps":[]}'
check_status 201 "mila creates a pipeline for the scheduler test"
PID=$(jq -r .id <<<"$BODY")
S=/api/v1/workspaces/marketing/pipelines/$PID/schedules

req POST "$S" "$MILA" '{"cron":"61 * * * *"}'
check_status 422 "an out-of-range cron expression is refused"
# pipelyn-cron 0.3.1 accepts a zero step it cannot evaluate (the advisory of
# challenge 1). Such a schedule must not stop the others.
req POST "$S" "$MILA" '{"cron":"*/0 * * * *","notes":"broken"}'
check_status 201 "a zero-step cron is accepted (pipelyn-cron 0.3.1)"
BROKEN=$(jq -r .id <<<"$BODY")
req POST "$S" "$MILA" '{"cron":"* * * * *","notes":"every minute"}'
check_status 201 "mila adds an every-minute schedule"
EVERY=$(jq -r .id <<<"$BODY")
req POST "$S" "$MILA" '{"cron":"* * * * *","notes":"paused"}'
PAUSED=$(jq -r .id <<<"$BODY")
req POST "$S/$PAUSED/pause" "$MILA"
check_status 200 "mila pauses the second schedule"

runs_of() { # SCHEDULE_ID -> number of scheduled runs
	req GET "/api/v1/workspaces/marketing/pipelines/$PID/runs" "$MILA"
	jq --arg s "$1" '[.[] | select(.schedule_id == $s and .trigger == "schedule")] | length' <<<"$BODY"
}

n=0
for _ in $(seq 45); do
	n=$(runs_of "$EVERY")
	[ "$n" -ge 1 ] && break
	sleep 2
done
[ "$n" -ge 1 ] && _ok "the active schedule ran next to a broken one" || _bad "the active schedule ran next to a broken one" "no scheduled run within 90 s"
sleep 22
req GET "/api/v1/workspaces/marketing/pipelines/$PID/runs" "$MILA"
dupes=$(jq --arg s "$EVERY" '[.[] | select(.schedule_id == $s) | .started_at[0:16]] | (length - (unique | length))' <<<"$BODY")
check_eq "$dupes" 0 "no schedule runs twice in the same minute"
[ "$(runs_of "$PAUSED")" = 0 ] && _ok "the paused schedule did not run" || _bad "the paused schedule did not run" "it has runs"

req DELETE "$S/$BROKEN" "$MILA"
req DELETE "$S/$EVERY" "$MILA"
req DELETE "$S/$PAUSED" "$MILA"
req DELETE "/api/v1/workspaces/marketing/pipelines/$PID" "$MILA"
summary
