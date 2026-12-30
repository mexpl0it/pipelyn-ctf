#!/bin/sh
# The Kali box end to end (make test-kali): builds it and plays every writeup in it, with the commands
# exactly as the walkthroughs show them, against the running lab. It plays on that lab: reset it after.
set -eu
cd "$(dirname "$0")/../.."
COMPOSE=${COMPOSE:-docker compose}
echo "== kali/run.sh"
$COMPOSE build -q kali
set -a; . ./.env; set +a
flags=$(sed -n 's/^\(FLAG_[0-9A-Z]*\)=.*/-e \1/p' .env)
# shellcheck disable=SC2086
$COMPOSE run --rm -T $flags -v "$PWD/tests:/tests:ro" -v "$PWD/writeups/docs:/writeups:ro" kali bash /tests/kali/box.sh
