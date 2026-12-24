#!/bin/sh
# A hosted course end to end (INSTRUCTORS.md, Hosting a course): make a student kit of
# the running lab and play every writeup from a "laptop", a container on the
# host's network instead of the lab's, with only the kit. make test runs this.
set -u
cd "$(dirname "$0")/../.."
DOCKER=${DOCKER:-docker}
tmp=$(mktemp -d)
# The laptop's files (its agent key) belong to its user: remove them from a container.
trap '$DOCKER run --rm --user 0 -v "$tmp:/w" pipelyn/tester:dev rm -rf /w/pipelyn-kit 2>/dev/null; rm -rf "$tmp"' EXIT
host=$(sed -n 's/^LAB_HOST=//p' .env)

echo "== hosted/run.sh"
KIT_DIR=$tmp sh scripts/student-kit.sh >/dev/null || { echo "  FAIL  make student-kit"; exit 1; }
[ -z "${KIT_MUTATE:-}" ] || sh -c "$KIT_MUTATE" -- "$tmp/pipelyn-kit"
# The laptop's user is not root and not the kit's owner: let it write the kit (its agent key).
chmod -R a+rwX "$tmp/pipelyn-kit"
$DOCKER run --rm --network host --user 1001 --env-file .env \
	-v "$tmp/pipelyn-kit:/kit" -v "$PWD/tests:/tests:ro" -v "$PWD/writeups/docs:/writeups:ro" \
	pipelyn/tester:dev bash /tests/hosted/laptop.sh /kit "$host"
