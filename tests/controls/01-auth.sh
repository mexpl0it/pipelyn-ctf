#!/bin/bash
# Login, sessions and API keys behave like a normal SaaS API.
. "$(dirname "$0")/../lib.sh"

req POST /api/v1/auth/login "" '{"email":"mila@hoppa.ctf","password":"wrong"}'
check_status 401 "wrong password is refused"
wrong_pw_body=$BODY

req POST /api/v1/auth/login "" '{"email":"nobody@hoppa.ctf","password":"wrong"}'
check_status 401 "unknown email is refused"
if [ "$BODY" = "$wrong_pw_body" ]; then _ok "unknown email and wrong password look the same"; else _bad "unknown email and wrong password look the same" "$BODY vs $wrong_pw_body"; fi

req POST /api/v1/auth/login "" "$(jq -nc --arg p "$MILA_PASSWORD" '{email: "mila@hoppa.ctf", password: $p}')"
check_status 200 "mila can log in"
MILA=$(jq -r '.token // empty' <<<"$BODY")
[ -n "$MILA" ] && _ok "login returns a token" || _bad "login returns a token" "$BODY"

req GET /api/v1/me
check_status 401 "/me without credentials is 401"

req GET /api/v1/me "not-a-token"
check_status 401 "/me with a garbage token is 401"

req GET /api/v1/me "$MILA"
check_status 200 "/me with mila's session"
check_jq '[.workspaces[].slug] | join(",")' "marketing" "mila is only a member of marketing"
check_jq '.workspaces[0].role' "Builder" "mila is a Builder there"
check_jq '.auth' "session" "auth kind is session"
check_jq '.tenant.slug' "hoppa" "mila belongs to tenant hoppa"

req GET /api/v1/me "$MILA_OLD_KEY"
check_status 200 "mila's old key still authenticates"
check_jq '.auth' "key" "auth kind is key"

tampered="${MILA_OLD_KEY%?}x"
[ "$tampered" = "$MILA_OLD_KEY" ] && tampered="${MILA_OLD_KEY%?}y"
req GET /api/v1/me "$tampered"
check_status 401 "a tampered key is refused"

summary
