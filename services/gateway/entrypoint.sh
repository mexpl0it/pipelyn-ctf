#!/bin/sh
# OpenVPN, and the rules that send every team to its own lab. The keys, the settings and
# the rules are made by scripts/host.sh. The rules come first: without them nothing is reachable.
set -eu
nft -f /etc/pipelyn/gateway.nft
[ -c /dev/net/tun ] || { mkdir -p /dev/net; mknod /dev/net/tun c 10 200; }
exec openvpn --cd /etc/pipelyn --config server.conf
