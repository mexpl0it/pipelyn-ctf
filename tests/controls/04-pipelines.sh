#!/bin/bash
# Pipelines, schedules and runs stay inside their workspace.
. "$(dirname "$0")/../lib.sh"
MILA=$(login mila@hoppa.ctf "$MILA_PASSWORD")
JASPER=$(login jasper@hoppa.ctf "$STAFF_PASSWORD")

req POST /api/v1/workspaces/marketing/pipelines "$MILA" '{"name":"test-pipeline","description":"from tests","steps":[{"type":"source","connection":"lake","locator":"campaigns/2026"}]}'
check_status 201 "mila creates a pipeline in marketing"
OWN=$(jq -r .id <<<"$BODY")
check_jq '.steps[0].connection' "lake" "steps are stored"

req POST /api/v1/workspaces/hr/pipelines "$MILA" '{"name":"nope","steps":[]}'
check_status 403 "mila cannot create pipelines in hr"

req GET /api/v1/workspaces/hr/pipelines "$JASPER"
PAYROLL=$(jq -r '.[] | select(.name == "payroll") | .id' <<<"$BODY")
[ -n "$PAYROLL" ] && _ok "payroll pipeline exists in hr" || _bad "payroll pipeline exists in hr" "$BODY"

req GET "/api/v1/workspaces/hr/pipelines/$PAYROLL/schedules" "$JASPER"
SCHED=$(jq -r '.[0].id' <<<"$BODY")
check_jq '.[0].status' "active" "payroll schedule is active"

req PATCH "/api/v1/workspaces/hr/pipelines/$PAYROLL" "$MILA" '{"description":"x"}'
check_status 403 "mila cannot edit payroll via hr"
req PATCH "/api/v1/workspaces/marketing/pipelines/$PAYROLL" "$MILA" '{"description":"x"}'
check_status 404 "payroll is not found via marketing"
req GET "/api/v1/workspaces/marketing/pipelines/$PAYROLL/runs" "$MILA"
check_status 404 "payroll runs are not found via marketing"

req POST "/api/v1/workspaces/marketing/pipelines/$OWN/schedules" "$MILA" '{"cron":"0 6 * * 1","notes":"weekly"}'
check_status 201 "mila schedules her own pipeline"
MINE=$(jq -r .id <<<"$BODY")
req POST "/api/v1/workspaces/marketing/pipelines/$OWN/schedules/$MINE/pause" "$MILA"
check_status 200 "mila pauses her own schedule"
check_jq .status paused "it is paused"
req POST "/api/v1/workspaces/marketing/pipelines/$OWN/schedules/$MINE/resume" "$MILA"
check_jq .status active "resume makes it active again"
req POST "/api/v1/workspaces/marketing/pipelines/$OWN/schedules/$MINE/run" "$MILA"
check_status 200 "mila runs her own schedule now"
check_jq .trigger manual "run is manual"

req POST "/api/v1/workspaces/hr/pipelines/$PAYROLL/schedules/$SCHED/pause" "$MILA"
check_status 403 "pausing payroll via the hr pipeline is forbidden for mila"
req POST "/api/v1/workspaces/marketing/pipelines/$OWN/schedules/$SCHED/run" "$MILA"
check_status 404 "run-now with her own pipeline and payroll's schedule is 404"

req GET "/api/v1/workspaces/hr/pipelines/$PAYROLL/runs" "$JASPER"
before=$(jq length <<<"$BODY")
req POST "/api/v1/workspaces/hr/pipelines/$PAYROLL/schedules/$SCHED/run" "$JASPER"
check_status 200 "jasper runs payroll now"
RUN=$(jq -r .id <<<"$BODY")
req GET "/api/v1/workspaces/hr/pipelines/$PAYROLL/runs" "$JASPER"
check_jq 'length' "$((before + 1))" "a new payroll run appears"
req GET "/api/v1/workspaces/hr/runs/$RUN" "$JASPER"
check_status 200 "jasper reads the run"
req GET "/api/v1/workspaces/marketing/runs/$RUN" "$MILA"
check_status 404 "mila cannot read the hr run via marketing"

req DELETE "/api/v1/workspaces/marketing/pipelines/$OWN" "$MILA"
check_status 204 "mila deletes her pipeline"

summary
