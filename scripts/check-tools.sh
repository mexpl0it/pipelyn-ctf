#!/bin/sh
# Runs before every build: is what the lab needs there? Says what to do when it is not.
set -u
DOCKER=${DOCKER:-docker} COMPOSE=${COMPOSE:-docker compose}
stop() { echo >&2; echo "Pipelyn cannot start yet: $1" >&2; shift; for line in "$@"; do echo "  $line" >&2; done; exit 1; }
command -v curl >/dev/null || stop "curl is not installed." "Install it with your package manager, then run the same command again."
command -v "${DOCKER%% *}" >/dev/null || stop "Docker is not installed." \
	"Kali, Debian or Ubuntu:  sudo apt install docker.io docker-compose-v2   (on Kali: docker.io docker-compose)" \
	"Windows or macOS:        https://docs.docker.com/get-started/get-docker/ (on Windows, run make inside WSL)"
$COMPOSE version >/dev/null 2>&1 || stop "Docker Compose v2 is not installed." \
	"Try: sudo apt install docker-compose-v2   (on Kali: docker-compose)" "or see https://docs.docker.com/compose/install/"
problem=$($DOCKER info 2>&1 >/dev/null) || case $problem in
*"ermission denied"*) stop "you may not use Docker yet." "Run: sudo usermod -aG docker \$USER, then log out and in again." ;;
*) stop "Docker is installed but does not run." "Start it: sudo systemctl start docker   (Docker Desktop: open the app)" \
	"With Podman: systemctl --user start podman.socket" ;;
esac
