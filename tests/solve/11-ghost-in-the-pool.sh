#!/bin/bash
# Challenge 11, Ghost in the Pool (F8). Ravi, an HR analyst, opens a canvas
# session on pool hr-onprem every minute and sends an edit. When an agent pulls
# a session's edits, the relay checks the session's tenant but not its pool, so
# any agent of tenant hoppa can read HR's edits. The session ids are in HR's
# audit log.
. "$(dirname "$0")/../lib.sh"
ADMIN=$ADMIN_API_KEY
export AGENTCTL_HOME
AGENTCTL_HOME=$(mktemp -d)
_ERRFILE=$(mktemp)
POOL="ghost-$RANDOM$RANDOM"

actl() {
	BODY=$(agentctl "$@" 2>"$_ERRFILE")
	STATUS=$(awk '$1 == "HTTP" { s = $2 } END { print s }' "$_ERRFILE")
}

# An own agent, as in challenge 9.
req POST /api/v1/compute/pools "$ADMIN" "{\"workspace\": \"hr\", \"name\": \"$POOL\"}"
req POST "/api/v1/compute/pools/$POOL/enrollment-tokens" "$ADMIN"
actl enroll --token "$(jq -r .token <<<"$BODY")" --name ghost
check_status 201 "an own agent enrolls in an own pool"

# Ravi's canvas sessions show up in HR's audit log (the analyst opens one a minute).
SID=
for _ in $(seq 1 45); do
	req GET "/api/v1/workspaces/hr/audit?limit=200" "$ADMIN"
	SID=$(jq -r '[.[] | select(.action == "canvas.session.opened")][0].target // empty' <<<"$BODY")
	[ -n "$SID" ] && break
	sleep 2
done
check_eq "${SID:0:4}" cvs_ "HR's audit log names Ravi's canvas session"
check_jq '[.[] | select(.action == "canvas.session.opened")][0].actor' ravi@hoppa.ctf "opened by Ravi"

# Controls.
req POST /api/v1/compute/pools/hr-onprem/enrollment-tokens "$ADMIN"
check_status 409 "HR's pool is locked: the Admin key cannot enroll an agent into it"
check_contains "locked" "and the error says why"
req GET /api/v1/compute/pools/hr-onprem "$ADMIN"
check_jq .enrollment locked "the pool shows its enrollment as locked"
req GET "/api/v1/workspaces/hr/canvas/sessions/$SID/edits" "$ADMIN"
check_status 404 "a canvas session is personal: the Admin key cannot read Ravi's edits"
MILA=$(login mila@hoppa.ctf "$MILA_PASSWORD")
req POST /api/v1/workspaces/marketing/canvas/sessions "$MILA" '{"pool": "hr-onprem"}'
check_status 404 "Mila cannot open a session on HR's pool"
req POST /api/v1/workspaces/marketing/canvas/sessions "$MILA" '{"pool": "taproom-pos"}'
check_status 201 "but can on Marketing's own pool"
actl sessions
check_jq "map(.id) | index(\"$SID\")" null "the own agent's session list does not include HR's sessions"
req POST /api/v1/compute/jobs "$ADMIN" '{"pool": "hr-onprem", "spec": {"inputPath": "/srv/hr/inbox/headcount.csv", "secretRefs": ["hr-sftp"]}}'
HRJOB=$(jq -r .id <<<"$BODY")
actl lease "$HRJOB"
check_status 404 "the own agent cannot lease a job of pool hr-onprem"
actl secrets "$HRJOB"
check_status 409 "nor fetch its secrets"
NOOR=$(login noor@kade.ctf "$STAFF_PASSWORD")
req GET /api/v1/workspaces/ops/canvas/sessions "$NOOR"
KADE=$(jq -r '.[0].id' <<<"$BODY")
actl edits "$KADE"
check_status 403 "another tenant's session is refused"
check_contains "another tenant" "and the error names the check the relay makes"

# Exploit: the edits route checks the tenant only.
actl edits "$SID"
check_status 200 "the own agent pulls the edits of Ravi's session"
check_contains "$FLAG_11" "and the flag is in the SQL comment"

summary
