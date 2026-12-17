#!/bin/bash
# Webhooks, audit, status page, CI and the lab reset.
. "$(dirname "$0")/../lib.sh"
MILA=$(login mila@hoppa.ctf "$MILA_PASSWORD")

req POST /api/v1/workspaces/marketing/webhooks "$MILA" '{"name":"test-hook","url":"http://catcher:9000/hook","events":["run.finished"]}'
check_status 201 "mila creates a webhook in marketing"
HOOK=$(jq -r .id <<<"$BODY")
req GET /api/v1/workspaces/marketing/webhooks "$MILA"
check_contains "test-hook" "webhook is listed"
req POST /api/v1/workspaces/hr/webhooks "$MILA" '{"name":"x","url":"http://catcher:9000/","events":[]}'
check_status 403 "mila cannot create webhooks in hr"
req DELETE "/api/v1/workspaces/marketing/webhooks/$HOOK" "$MILA"
check_status 204 "mila deletes her webhook"

req POST /api/v1/workspaces/marketing/pipelines "$MILA" '{"name":"audit-probe","steps":[]}'
req GET /api/v1/workspaces/marketing/audit "$MILA"
check_status 200 "mila reads the marketing audit log"
check_contains "pipeline.created" "her pipeline shows up in the audit log"
check_contains "webhook.created" "her webhook shows up in the audit log"
check_absent "$HR_SFTP_PASSWORD" "audit never carries the hr-sftp secret"
check_absent "$CRM_PROD_KEY" "audit never carries the crm-prod secret"
req GET /api/v1/workspaces/hr/audit "$MILA"
check_status 403 "mila cannot read the hr audit log"

req GET /api/v1/status
check_status 200 "status page needs no login"
check_jq '.tenant' "Brouwerij Hoppa" "status page names the tenant"
check_jq '[.schedules[].id | startswith("sch_")] | all' "true" "status lists schedule ids"
check_jq '[.schedules[] | select(.pipeline == "payroll")] | length' "1" "payroll is on the status page"
check_absent "$FLAG_04" "status page does not show schedule notes"

req GET "/api/v1/ci/runs?event=schedule" "$MILA"
check_status 200 "mila lists scheduled CI runs"
check_jq '[.[].status] | unique | join(",")' "failed,succeeded" "scheduled scans: recent failures, older successes"
check_jq '[.[] | has("log")] | any' "false" "the list has no logs"
FAILED=$(jq -r '[.[] | select(.status == "failed")][0].id' <<<"$BODY")
req GET "/api/v1/ci/runs?event=push" "$MILA"
check_jq '[.[].status] | unique | join(",")' "succeeded" "push scans are green"
req GET "/api/v1/ci/runs/$FAILED" "$MILA"
check_contains "/usr/share/pipescan" "failed scheduled run log shows the cache dir error"
req GET /api/v1/ci/runs
check_status 401 "CI needs a login"

req GET /api/v1/lab "$MILA"
check_status 200 "lab info"
check_jq '.user.email' "mila@hoppa.ctf" "lab shows the current user"
req POST /api/v1/lab/reset "$MILA"
check_status 200 "lab reset"
req GET /api/v1/workspaces/marketing/pipelines "$MILA"
check_status 200 "the pre-reset session still works"
check_absent "audit-probe" "the reset removed mila's pipeline"

summary
