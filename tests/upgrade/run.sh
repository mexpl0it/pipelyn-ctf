#!/bin/sh
# An existing scoreboard after an update (make up keeps progress). Until 2026-12 a walkthrough was a last
# hint for 75% of the points: whoever bought one keeps it open, and gets the points back if the challenge
# is not solved yet, as a solve now gives none (ctfd/import.py, keep_readers). Runs in a container of its own.
set -u
cd "$(dirname "$0")/../.."
DOCKER=${DOCKER:-docker}
echo "== upgrade/run.sh"
$DOCKER run --rm --entrypoint sh --env-file .env -e SECRET_KEY=upgrade -e DATABASE_URL=sqlite:////tmp/ctfd.db \
	-e UPLOAD_FOLDER=/tmp/uploads -e LOG_FOLDER=/tmp -e PYTHONPATH=/opt/CTFd \
	-v "$PWD/tests/upgrade:/upgrade:ro" pipelyn/ctfd:dev \
	-c 'cd /opt/CTFd && flask db upgrade >/tmp/err 2>&1 && python /upgrade/walkthrough_hints.py 2>/tmp/err || { tail -20 /tmp/err; exit 1; }'
