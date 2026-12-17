#!/bin/sh
# Writes the dynamic configuration (the static routers plus the registry
# routers with this instance's basic-auth users) to a directory any user can
# write, since the container may run without root (e.g. Podman keep-id), then
# hands over to Traefik's own entry point.
set -eu
for v in REGISTRY_PULL_PASSWORD REGISTRY_CI_PASSWORD REGISTRY_SCAN_PASSWORD; do
	eval "val=\${$v:-}"
	[ -n "$val" ] || { echo "proxy: $v is not set (run make up)" >&2; exit 1; }
done
user() { printf '%s:%s' "$1" "$(mkpasswd -m md5 "$2")"; }
pull=$(user agent-pull "$REGISTRY_PULL_PASSWORD")
ci=$(user ci-publisher "$REGISTRY_CI_PASSWORD")
scan=$(user scanner "$REGISTRY_SCAN_PASSWORD")
out=/tmp/traefik-dynamic
mkdir -p "$out"
cp /etc/traefik/dynamic/*.yml "$out/"
sed -e "s|@PULL@|$pull|" -e "s|@CI@|$ci|" -e "s|@SCAN@|$scan|" \
	/etc/traefik/registry.yml.tmpl > "$out/registry.yml"
exec /entrypoint.sh "$@"
