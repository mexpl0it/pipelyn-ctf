#!/bin/sh
# Waits until Pipelyn answers through the proxy, then prints the start info.
set -eu
cd "$(dirname "$0")/.."
bind=$(sed -n 's/^BIND_ADDR=//p' .env)
port=$(sed -n 's/^PORT_WEB=//p' .env)
url="http://${bind:-127.0.0.1}:${port:-8080}"
start=$(date +%s)
i=0
until curl -sf --max-time 2 "$url/api/health" >/dev/null 2>&1; do
	i=$((i + 1))
	if [ $i -ge 120 ]; then
		echo "wait: Pipelyn did not come up at $url within 120 s" >&2
		exit 1
	fi
	sleep 1
done
echo "Pipelyn is up at $url ($(($(date +%s) - start)) s after containers started)."
echo "Mila's start notes: player/generated/notes-mila.md"
