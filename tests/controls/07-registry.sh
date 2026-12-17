#!/bin/bash
# The registry sits behind the proxy: a public advisory database, a scanner
# account for current tags, a pull account, and push only for CI.
. "$(dirname "$0")/../lib.sh"
REG=${REGISTRY:-http://registry:5000}
OCI='Accept: application/vnd.oci.image.manifest.v1+json, application/vnd.docker.distribution.manifest.v2+json'
PULL="agent-pull:$REGISTRY_PULL_PASSWORD"
SCAN="scanner:$REGISTRY_SCAN_PASSWORD"

rreq() { # METHOD PATH [user:pass]
	local auth=()
	[ -n "${3:-}" ] && auth=(-u "$3")
	STATUS=$(curl -s -o "$_BODYFILE" -w '%{http_code}' -X "$1" -H "$OCI" "${auth[@]}" --max-time 15 "$REG$2")
	BODY=$(cat "$_BODYFILE")
}

rreq GET /v2/ci/advisory-db/manifests/1
check_status 200 "the advisory database is public"
rreq GET /v2/_catalog
check_status 401 "anonymous catalog is refused"
rreq GET /v2/cell/api/manifests/1.9
check_status 401 "anonymous image pull is refused"

rreq GET /v2/cell/api/manifests/1.9 "$SCAN"
check_status 200 "the scanner account reads the current cell/api tag"
rreq GET /v2/_catalog "$SCAN"
check_status 401 "the scanner account cannot list repositories"
rreq GET /v2/cell/api/tags/list "$SCAN"
check_status 401 "the scanner account cannot list tags"
rreq GET /v2/cell/api/manifests/1.9 "scanner:wrong"
check_status 401 "a wrong scanner password is refused"

rreq GET /v2/_catalog "$PULL"
check_status 200 "the pull account lists repositories"
check_contains "cell/api" "catalog lists cell/api"
check_contains "ci/advisory-db" "catalog lists ci/advisory-db"
rreq POST /v2/cell/api/blobs/uploads/ "$PULL"
check_status 401 "the pull account cannot push"

for host in api web registry-store engine sftp; do
	if getent hosts "$host" >/dev/null; then _bad "$host is not reachable from the player network" "it resolves"; else _ok "$host is not reachable from the player network"; fi
done
proxy_ip=$(getent hosts proxy | awk '{print $1}')
reg_ip=$(getent hosts registry | awk '{print $1}')
if [ -n "$proxy_ip" ] && [ "$reg_ip" = "$proxy_ip" ]; then _ok "registry is the proxy on the player network"; else _bad "registry is the proxy on the player network" "registry=$reg_ip proxy=$proxy_ip"; fi

summary
