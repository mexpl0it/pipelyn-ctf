#!/bin/sh
# Waits until Pipelyn answers through the proxy, then prints the start info.
set -eu
cd "$(dirname "$0")/.."
bind=$(sed -n 's/^BIND_ADDR=//p' .env)
port=$(sed -n 's/^PORT_WEB=//p' .env)
host=$(sed -n 's/^LAB_HOST=//p' .env)
reg_port=$(sed -n 's/^PORT_REGISTRY=//p' .env)
url="http://${bind:-127.0.0.1}:${port:-8080}"
advisories="http://${bind:-127.0.0.1}:${reg_port:-5000}/v2/ci/advisory-db/manifests/1"
value() { sed -n "s/^$1=//p" .env; }
scoreboard=$(value CLASS_SCOREBOARD)
own_scoreboard="http://${bind:-127.0.0.1}:$(value PORT_CTFD)/login"
start=$(date +%s)
i=0
# Up means: the API answers, the seed has filled the registry, and the scoreboard, the page to open,
# answers too. A lab that plays for a class opens the class's, which is not this lab's to wait for.
until curl -sf --max-time 2 "$url/api/health" >/dev/null 2>&1 &&
	curl -sfI --max-time 2 -H 'Accept: application/vnd.oci.image.manifest.v1+json' "$advisories" >/dev/null 2>&1 &&
	{ [ -n "$scoreboard" ] || curl -sf --max-time 5 "$own_scoreboard" >/dev/null 2>&1; }; do
	i=$((i + 1))
	if [ $i -ge 120 ]; then
		echo "wait: Pipelyn did not come up at $url within 120 s (see: make logs)" >&2
		exit 1
	fi
	sleep 1
done
name=${host:-pipelyn.localhost}
echo
echo "Pipelyn CTF is up ($(($(date +%s) - start)) s after containers started). Open this in your browser:"
echo
echo "    ${scoreboard:-http://$name:$(value PORT_CTFD)}"
echo
echo "Sign up there; it shows you every next step. Pipelyn itself: http://$name:${port:-8080}"
echo "Everything you may read, source code included: http://$name:${port:-8080}/files"
echo "Stop with make down; your progress stays. Start again with make up."
