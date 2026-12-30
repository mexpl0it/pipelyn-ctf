#!/bin/sh
# Play from Kali (README.md, Playing from Kali).
#
#   make kali                           a Kali box in the lab: a shell with the tools, the start kit
#                                       and the source
#   make kali SSH=kali@192.168.56.101   your own Kali: brings it the lab over SSH, and a kit with the
#                                       player tools
#
# Both ways the lab keeps listening on this machine only. Your own Kali gets it on its own localhost,
# so every address stays the same.
set -eu
cd "$(dirname "$0")/.."
COMPOSE=${COMPOSE:-docker compose} SSH=${SSH:-}
stop() { echo "kali: $1" >&2; shift; for line in "$@"; do echo "  $line" >&2; done; exit 1; }
value() { sed -n "s/^$1=//p" .env; }

case $SSH in
-* | *@*@* | *[!A-Za-z0-9@._-]*) stop "SSH=$SSH is not an address to connect to." "For example: make kali SSH=kali@192.168.56.101" ;;
esac
sh scripts/init-env.sh >/dev/null
[ -n "$($COMPOSE ps -q proxy 2>/dev/null)" ] || stop "the lab is not running." "Start it first: make up"

if [ -z "$SSH" ]; then
	echo "Preparing the Kali box; the first time this downloads about 120 MB."
	built=$($COMPOSE build -q kali 2>&1) || stop "the box could not be built:" "$built"
	exec $COMPOSE run --rm kali
fi

command -v ssh >/dev/null || stop "ssh is not installed on this machine."
tmp=$(mktemp -d)
over_ssh() { ssh -o ControlPath="$tmp/ssh" "$@"; }
trap 'over_ssh -O exit "$SSH" 2>/dev/null || true; rm -rf "$tmp"' EXIT
trap 'exit 0' HUP INT TERM
KIT_DIR=$tmp sh scripts/student-kit.sh >/dev/null

bind=$(value BIND_ADDR) host=$(value LAB_HOST)
set --
for name in WEB RELAY REGISTRY SFTP CATCHER CTFD WRITEUPS; do
	port=$(value "PORT_$name")
	set -- "$@" -R "localhost:$port:$bind:$port"
done
over_ssh -f -N -M -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 "$@" "$SSH" || stop "that did not work." \
	"No answer? On your Kali: sudo systemctl start ssh" \
	"Port forwarding failed? Something on your Kali uses that port. Burp and ZAP take 8080: give their" \
	"proxy another port, or move the lab with PORT_OFFSET in .env and make up."
libraries=$(over_ssh "$SSH" 'cd && tar -xzf - && { python3 -c "import cryptography, httpx" 2>/dev/null || echo missing; }' \
	< "$(ls "$tmp"/pipelyn-kit-*.tar.gz)") || stop "the kit did not arrive on your Kali."

echo
echo "Your Kali has the lab, at the same addresses as here. On your Kali:"
echo
[ -z "$libraries" ] || echo "  sudo apt install python3-httpx python3-cryptography   once, for the player tools"
case $host in *.localhost) ;; *) echo "  echo '127.0.0.1 $host' | sudo tee -a /etc/hosts   once, for the lab's name" ;; esac
echo "  cd ~/pipelyn-kit   Mila's start kit, the source, ./scanner and ./agentctl"
echo "  http://$host:$(value PORT_CTFD)   the scoreboard, in its browser"
echo
echo "Where a walkthrough says docker compose run --rm scanner, type ./scanner. The same goes for agentctl."
echo "Keep this open while you play; Ctrl-C ends it."
while over_ssh -O check "$SSH" 2>/dev/null; do sleep 5; done
echo "kali: the connection to $SSH ended."
