#!/bin/sh
# OpenVPN's learn-address hook: route.sh add|update|delete ADDRESS [NAME]. NAME is the name in
# the certificate the player connected with, team-03: their address then leads to team 3's lab.
# The facilitator's certificate leads to no lab, only to the scoreboard.
set -u
nft delete element ip pipelyn labs "{ $2 }" 2>/dev/null
[ "$1" != delete ] || exit 0
case ${3:-} in
team-[0-9][0-9]) n=${3#team-}; nft add element ip pipelyn labs "{ $2 : 10.67.${n#0}.3 }" ;;
facilitator) ;;
*) exit 1 ;;
esac
