# Shared helpers for control tests and solve scripts. Source it from bash.
#
#   req METHOD PATH [TOKEN] [JSON]   sets STATUS and BODY (PATH may be a full URL)
#   login EMAIL PASSWORD             prints a session token
#   check_status WANT DESC
#   check_jq FILTER WANT DESC        compares `jq -r FILTER` on BODY with WANT
#   check_contains TEXT DESC         BODY contains TEXT
#   check_absent TEXT DESC           BODY does not contain TEXT
#   summary                          prints totals, exits 1 when anything failed

BASE=${BASE:-http://proxy:8080}
_PASS=0
_FAIL=0
_BODYFILE=$(mktemp)
trap 'rm -f "$_BODYFILE"' EXIT

req() {
	local method=$1 path=$2 token=${3:-} data=${4:-}
	local url=$path
	case $path in http://* | https://*) ;; *) url="$BASE$path" ;; esac
	local args=(-s -o "$_BODYFILE" -w '%{http_code}' -X "$method" --max-time 15)
	[ -n "$token" ] && args+=(-H "Authorization: Bearer $token")
	[ -n "$data" ] && args+=(-H 'Content-Type: application/json' --data "$data")
	STATUS=$(curl "${args[@]}" "$url")
	BODY=$(cat "$_BODYFILE")
}

login() {
	req POST /api/v1/auth/login "" "$(jq -nc --arg e "$1" --arg p "$2" '{email: $e, password: $p}')"
	jq -r '.token // empty' <<<"$BODY"
}

_ok() { _PASS=$((_PASS + 1)); echo "  ok    $1"; }
_bad() {
	_FAIL=$((_FAIL + 1))
	echo "  FAIL  $1"
	echo "        $2"
}

check_status() {
	if [ "$STATUS" = "$1" ]; then _ok "$2"; else _bad "$2" "want HTTP $1, got $STATUS: ${BODY:0:300}"; fi
}

check_jq() {
	local got
	got=$(jq -r "$1" <<<"$BODY" 2>/dev/null)
	if [ "$got" = "$2" ]; then _ok "$3"; else _bad "$3" "jq '$1': want '$2', got '${got:0:300}'"; fi
}

check_eq() { # GOT WANT DESC
	if [ "$1" = "$2" ]; then _ok "$3"; else _bad "$3" "want '$2', got '${1:0:300}'"; fi
}

check_contains() {
	if [[ "$BODY" == *"$1"* ]]; then _ok "$2"; else _bad "$2" "body does not contain '$1': ${BODY:0:300}"; fi
}

check_absent() {
	if [[ "$BODY" != *"$1"* ]]; then _ok "$2"; else _bad "$2" "body unexpectedly contains '$1'"; fi
}

summary() {
	echo "  -- $_PASS passed, $_FAIL failed"
	[ "$_FAIL" -eq 0 ]
}
