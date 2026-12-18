#!/bin/bash
# The request catcher answers on port 9000 through the proxy: it logs every
# request with its headers, shows the log as JSON and as a web page, and can
# be cleared.
. "$(dirname "$0")/../lib.sh"
CATCHER=${CATCHER:-http://proxy:9000}
probe="probe-$RANDOM$RANDOM"

STATUS=$(curl -s -o "$_BODYFILE" -w '%{http_code}' --max-time 10 -H 'X-Test: 1' "$CATCHER/$probe?q=1")
BODY=$(cat "$_BODYFILE")
check_status 200 "a request to the catcher is answered"
check_jq '.logged' true "the answer says the request was logged"

req GET "$CATCHER/_requests"
check_status 200 "the log is readable as JSON"
check_jq "[.[] | select(.path == \"/$probe?q=1\")][0].method" GET "the log has the request with its method and path"
check_jq "[.[] | select(.path == \"/$probe?q=1\")][0].headers[\"x-test\"]" 1 "the log has the request's headers"
check_jq '[.[] | select(.path == "/_requests")] | length' 0 "reading the log is not logged"

STATUS=$(curl -s -o "$_BODYFILE" -w '%{http_code}' --max-time 10 -H 'Accept: text/html' "$CATCHER/")
BODY=$(cat "$_BODYFILE")
check_status 200 "a browser gets the log as a page"
check_contains "/$probe?q=1" "the page lists the request"

req GET "$CATCHER/_redirect?to=http://example.invalid/next"
check_status 302 "the catcher redirects on request"
check_eq "$(curl -s -o /dev/null -w '%{redirect_url}' "$CATCHER/_redirect?to=http://example.invalid/next")" \
	http://example.invalid/next "to the URL in ?to="

req POST "$CATCHER/_clear"
check_status 303 "clearing the log redirects to the page"
req GET "$CATCHER/_requests"
check_jq 'length' 0 "the log is empty after clearing"

summary
