#!/bin/bash
# Connection secrets are write-only: no response ever carries them.
. "$(dirname "$0")/../lib.sh"
MILA=$(login mila@hoppa.ctf "$MILA_PASSWORD")
JASPER=$(login jasper@hoppa.ctf "$STAFF_PASSWORD")

req GET /api/v1/workspaces/marketing/connections "$MILA"
check_status 200 "mila lists marketing connections"
check_jq '[.[].name] | sort | join(",")' "crm-prod,crm-sandbox,hr-sftp,lake" "own and shared connections"
check_jq '[.[] | has("secret")] | any' "false" "no secret field"
check_jq '[.[] | .has_secret | type == "boolean"] | all' "true" "has_secret flag instead"
check_jq '.[] | select(.name == "hr-sftp") | .config.basePath' "/upload" "hr-sftp has basePath /upload"
check_jq '.[] | select(.name == "hr-sftp") | .workspace' "hr" "hr-sftp belongs to hr"
check_absent "$HR_SFTP_PASSWORD" "hr-sftp password not in list"
check_absent "$CRM_PROD_KEY" "crm-prod key not in list"
check_absent "$CRM_SANDBOX_TOKEN" "crm-sandbox token not in list"

id=$(jq -r '.[] | select(.name == "hr-sftp") | .id' <<<"$BODY")
req GET "/api/v1/workspaces/marketing/connections/$id" "$MILA"
check_status 200 "mila reads the shared hr-sftp connection"
check_absent "$HR_SFTP_PASSWORD" "hr-sftp password not in detail"

req PATCH "/api/v1/workspaces/marketing/connections/$id" "$MILA" '{"config":{"basePath":"/"}}'
check_status 403 "mila cannot edit connections"

req POST /api/v1/workspaces/marketing/connections "$MILA" '{"name":"x","type":"rest","config":{"baseUrl":"http://x"},"secret":"y"}'
check_status 403 "mila cannot create connections"

req POST /api/v1/workspaces/marketing/connections "$JASPER" '{"name":"test-conn","type":"rest","config":{"baseUrl":"http://crm:8080","auth":"bearer"},"secret":"s3cr3t-test-value"}'
check_status 201 "jasper (Owner) creates a connection"
check_absent "s3cr3t-test-value" "create response hides the secret"
new=$(jq -r .id <<<"$BODY")

req PATCH "/api/v1/workspaces/hr/connections/$id" "$JASPER" '{"config":{"basePath":"/upload"}}'
check_status 200 "owner can edit hr-sftp in its own workspace"
check_absent "$HR_SFTP_PASSWORD" "patch response hides the secret"

req PATCH "/api/v1/workspaces/marketing/connections/$id" "$JASPER" '{"config":{"basePath":"/"}}'
check_status 404 "a shared connection cannot be edited from the workspace it is shared with"

req GET /api/v1/workspaces/marketing/connections "$JASPER"
check_absent "s3cr3t-test-value" "list hides the new secret"

req DELETE "/api/v1/workspaces/marketing/connections/$new" "$JASPER"
check_status 204 "jasper deletes it again"

summary
