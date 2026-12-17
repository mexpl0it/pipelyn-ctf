#!/bin/bash
# Workspace boundaries: members only, and other tenants do not exist for you.
. "$(dirname "$0")/../lib.sh"
MILA=$(login mila@hoppa.ctf "$MILA_PASSWORD")
NOOR=$(login noor@kade.ctf "$STAFF_PASSWORD")

req GET /api/v1/workspaces "$MILA"
check_status 200 "mila lists her workspaces"
check_jq '[.[].slug] | join(",")' "marketing" "only marketing"

req GET /api/v1/workspaces/marketing/pipelines "$MILA"
check_status 200 "mila reads marketing pipelines"
check_contains "campaign-weekly" "marketing has campaign-weekly"

req GET /api/v1/workspaces/finance/pipelines "$MILA"
check_status 403 "mila cannot read finance pipelines with her session"
req GET /api/v1/workspaces/hr/pipelines "$MILA"
check_status 403 "mila cannot read hr pipelines"
req GET /api/v1/workspaces/ops/pipelines "$MILA"
check_status 404 "another tenant's workspace does not exist for mila"
req GET /api/v1/workspaces/nope/pipelines "$MILA"
check_status 404 "unknown workspace is 404"
req GET /api/v1/workspaces/marketing/pipelines "$NOOR"
check_status 404 "noor (other tenant) cannot see hoppa's marketing"

req GET /api/v1/workspaces/marketing/members "$MILA"
check_status 200 "mila lists marketing members"
check_contains "mila@hoppa.ctf" "member list includes mila"

summary
