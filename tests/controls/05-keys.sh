#!/bin/bash
# API keys: shown once, scoped to what the creator may do, revocable.
. "$(dirname "$0")/../lib.sh"
MILA=$(login mila@hoppa.ctf "$MILA_PASSWORD")

req GET /api/v1/keys "$MILA"
check_status 200 "mila lists her keys"
check_jq '[.[].name] | join(",")' "finance-reporting" "her old finance key is listed"
check_jq '.[0].grants[0].workspace' "finance" "it is scoped to finance"
check_absent "$MILA_OLD_KEY" "the list never shows a key itself"

req POST /api/v1/keys "$MILA" '{"name":"test-key","workspace":"marketing","caps":["pipelines.read"]}'
check_status 201 "mila creates a marketing key"
NEW=$(jq -r .key <<<"$BODY")
KEYID=$(jq -r .id <<<"$BODY")
[[ "$NEW" == pk_* ]] && _ok "the key is shown once at creation" || _bad "the key is shown once at creation" "$BODY"

req GET /api/v1/keys "$MILA"
check_absent "$NEW" "the list does not show the new key"

req GET /api/v1/workspaces/marketing/pipelines "$NEW"
check_status 200 "the new key reads marketing pipelines"
req POST /api/v1/workspaces/marketing/pipelines "$NEW" '{"name":"x","steps":[]}'
check_status 403 "the read-only key cannot create pipelines"

req POST /api/v1/keys "$MILA" '{"name":"bad","workspace":"finance","caps":["pipelines.read"]}'
check_status 403 "mila cannot mint a key for finance any more"
req POST /api/v1/keys "$MILA" '{"name":"bad","workspace":"marketing","caps":["connections.write"]}'
check_status 403 "mila cannot mint a key with a capability she lacks"
req POST /api/v1/keys "$MILA" '{"name":"bad","workspace":"marketing","caps":["nonsense"]}'
check_status 422 "unknown capability is rejected"

req POST /api/v1/keys "$NEW" '{"name":"chain","workspace":"marketing","caps":["pipelines.read"]}'
check_status 403 "a key cannot mint more keys"

req DELETE "/api/v1/keys/$KEYID" "$MILA"
check_status 204 "mila revokes the key"
req GET /api/v1/workspaces/marketing/pipelines "$NEW"
check_status 401 "a revoked key is refused"

summary
