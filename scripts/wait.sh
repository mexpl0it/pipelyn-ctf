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
start=$(date +%s)
i=0
# Up means: the API answers and the seed has filled the registry.
until curl -sf --max-time 2 "$url/api/health" >/dev/null 2>&1 &&
	curl -sfI --max-time 2 -H 'Accept: application/vnd.oci.image.manifest.v1+json' "$advisories" >/dev/null 2>&1; do
	i=$((i + 1))
	if [ $i -ge 120 ]; then
		echo "wait: Pipelyn did not come up at $url within 120 s (see: make logs)" >&2
		exit 1
	fi
	sleep 1
done
echo "Pipelyn is up at http://${host:-pipelyn.localhost}:${port:-8080} ($(($(date +%s) - start)) s after containers started)."
echo "Mila's start notes: player/generated/notes-mila.md"
