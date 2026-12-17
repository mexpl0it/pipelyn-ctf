#!/bin/bash
# The stack is up and the proxy only exposes what it should.
. "$(dirname "$0")/../lib.sh"

req GET /api/health
check_status 200 "api health answers through the proxy"
check_jq .ok true "health says ok"

req GET /
check_status 200 "web root answers"
check_contains "<title>Pipelyn" "web root is the Pipelyn GUI"

req GET /w/marketing/pipelines
check_status 200 "client-side routes fall back to the app"
check_contains "<title>Pipelyn" "fallback serves the app shell"

req GET /js/app.js
check_status 200 "app script is served"
ctype=$(curl -s -o /dev/null -w '%{content_type}' "$BASE/js/app.js")
[[ "$ctype" == application/javascript* || "$ctype" == text/javascript* ]] && _ok "app script has a JavaScript content type" || _bad "app script has a JavaScript content type" "$ctype"

req GET /css/app.css
check_status 200 "stylesheet is served"

req GET /internal/v1/ping
check_status 404 "proxy does not route /internal"

summary
