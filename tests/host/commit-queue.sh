#!/bin/sh
# Host-side checks for scripts/dev/commit.sh: entries are snapshots taken at
# `add` time, replay signs through the normal git config, the work tree is untouched.
set -u
root=$(cd "$(dirname "$0")/../.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
fail=0
ok() { echo "  ok    $1"; }
bad() { echo "  FAIL  $1"; fail=1; }

export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
cat > "$tmp/fake-gpg" <<'GPG'
#!/bin/sh
cat >/dev/null
printf '\n[GNUPG:] SIG_CREATED D 1 8 00 0 0\n' >&2
printf -- '-----BEGIN PGP SIGNATURE-----\nfake\n-----END PGP SIGNATURE-----\n'
GPG
chmod +x "$tmp/fake-gpg"

echo "== host/commit-queue.sh"
repo=$tmp/repo
git init -q "$repo"
cd "$repo" || exit 1
git config user.name Test && git config user.email test@example.invalid
git config commit.gpgsign true && git config gpg.program "$tmp/fake-gpg" && git config user.signingkey test
mkdir -p scripts/dev && cp "$root/scripts/dev/commit.sh" scripts/dev/
q=scripts/dev/commit.sh

echo v1 > a.txt; echo v1 > b.txt
$q add "First" a.txt scripts >/dev/null
echo v2 > a.txt; echo v2 > b.txt
$q add "Second" a.txt b.txt >/dev/null
$q add "Nothing new" a.txt >/dev/null
echo v3 > a.txt
$q run > "$tmp/run.log" 2>&1 || { bad "run succeeds"; cat "$tmp/run.log"; }

[ "$(git rev-list --count HEAD 2>/dev/null)" = 2 ] && ok "two commits, the empty entry is skipped" || bad "two commits, the empty entry is skipped"
[ "$(git show HEAD~1:a.txt 2>/dev/null)" = v1 ] && ok "first commit has a.txt as it was when queued" || bad "first commit has a.txt as it was when queued"
git show HEAD~1:b.txt >/dev/null 2>&1 && bad "first commit leaves b.txt out" || ok "first commit leaves b.txt out"
[ "$(git show HEAD:a.txt 2>/dev/null)$(git show HEAD:b.txt 2>/dev/null)" = v2v2 ] && ok "second commit has the second snapshot" || bad "second commit has the second snapshot"
[ "$(cat a.txt)" = v3 ] && ok "work tree is untouched" || bad "work tree is untouched"
[ "$(git status --porcelain)" = " M a.txt" ] && ok "only unqueued work shows as changed" || bad "only unqueued work shows as changed ($(git status --porcelain | tr '\n' ' '))"
git cat-file commit HEAD | grep -q '^gpgsig' && ok "commits are signed through git config" || bad "commits are signed through git config"
git log -1 --format=%B | grep -q '^Co-Authored-By: ' && ok "trailer is added" || bad "trailer is added"
[ -z "$($q list)" ] && ok "queue is empty after run" || bad "queue is empty after run"

[ $fail = 0 ] && echo "  -- commit queue checks passed"
exit $fail
