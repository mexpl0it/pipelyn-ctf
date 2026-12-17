#!/bin/bash
# Challenge 2, Key with a Memory (F7). Mila left Finance, but the API key she
# made while she was there still carries its old grants: membership is not
# rechecked when a key is used.
. "$(dirname "$0")/../lib.sh"
MILA=$(login mila@hoppa.ctf "$MILA_PASSWORD")

# Control: Mila herself is out of Finance.
req GET /api/v1/workspaces/finance/pipelines "$MILA"
check_status 403 "mila's session cannot read finance pipelines"
req GET /public/v1/runs "$MILA"
check_status 401 "the public API refuses a session"
check_jq .detail "the public API needs an API key" "and says it wants a key"

# Control: a key made today only sees what Mila has today.
req POST /api/v1/keys "$MILA" '{"name":"public-test","workspace":"marketing","caps":["pipelines.read","runs.read"]}'
check_status 201 "mila creates a marketing key"
NEW=$(jq -r .key <<<"$BODY")
NEW_ID=$(jq -r .id <<<"$BODY")
req GET /public/v1/runs "$NEW"
check_status 200 "the new key lists runs"
check_jq '[.[] | .workspace] | unique | join(",")' marketing "only marketing runs"
check_jq '.[0].started_at >= .[-1].started_at' true "newest first"
req GET "/public/v1/runs?workspace=finance" "$NEW"
check_status 403 "the new key cannot ask for finance runs"
req GET "/public/v1/runs?workspace=ops" "$NEW"
check_status 404 "another tenant's workspace does not exist"
req GET "/public/v1/runs?limit=2" "$NEW"
check_jq length 2 "limit caps the number of runs"
req DELETE "/api/v1/keys/$NEW_ID" "$MILA"

# The old Finance key from Mila's notes.
req GET /public/v1/pipelines "$MILA_OLD_KEY"
check_status 200 "the old key lists pipelines"
check_jq '[.[] | select(.workspace == "finance")] | length > 0' true "including finance"
req GET "/public/v1/runs?workspace=finance" "$MILA_OLD_KEY"
check_status 200 "the old key reads finance runs"
check_jq '[.[] | select(.pipeline == "month-end-close")][0].result.signoff' "$FLAG_02" "the latest month-end close holds the flag"
summary
