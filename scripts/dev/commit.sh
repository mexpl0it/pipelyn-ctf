#!/bin/sh
# Commit queue for signed commits.
#
# Work is queued while nobody is around to answer the signing prompt; a human
# replays the queue later and every commit is signed with their normal git
# configuration. Each entry is a snapshot: the named paths as they are at `add`
# time, on top of the previous entry, so later edits never leak into it.
#
#   scripts/dev/commit.sh add "Subject line" path...   queue a commit
#   scripts/dev/commit.sh list                         show queued commits
#   scripts/dev/commit.sh run                          commit them in order
#   scripts/dev/commit.sh drop                         remove the last entry
#
# `run` moves the current branch and resets the index to it; files on disk are
# not touched. The queue lives in .git/commit-queue, so it is never committed.
set -eu

root=$(git rev-parse --show-toplevel)
queue="$(git rev-parse --absolute-git-dir)/commit-queue"
trailer="Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>"

die() { echo "commit.sh: $*" >&2; exit 1; }

entries() {
	[ -d "$queue" ] || return 0
	ls "$queue" | sed -n 's/\.tree$//p' | sort -n
}

case "${1:-}" in
add)
	[ $# -ge 3 ] || die "usage: add \"message\" path..."
	msg=$2
	shift 2
	mkdir -p "$queue"
	prev=$(entries | tail -n 1)
	num=$(printf '%s' "$prev" | sed 's/^0*//')  # 0008 is not an octal number
	n=$(printf '%04d' $(( ${num:-0} + 1 )))
	idx="$queue/index.tmp"
	rm -f "$idx"
	if [ -n "$prev" ]; then
		GIT_INDEX_FILE="$idx" git read-tree "$(cat "$queue/$prev.tree")"
	elif git rev-parse -q --verify HEAD >/dev/null; then
		GIT_INDEX_FILE="$idx" git read-tree HEAD
	else
		GIT_INDEX_FILE="$idx" git read-tree --empty
	fi
	GIT_INDEX_FILE="$idx" git add -A -- "$@"
	GIT_INDEX_FILE="$idx" git write-tree > "$queue/$n.tree"
	rm -f "$idx"
	: > "$queue/$n.paths"
	for p in "$@"; do printf '%s\n' "$p" >> "$queue/$n.paths"; done
	printf '%s\n\n%s\n' "$msg" "$trailer" > "$queue/$n.msg"
	echo "queued $n: $msg"
	;;
list)
	for n in $(entries); do
		echo "$n  $(head -n 1 "$queue/$n.msg")"
		sed 's/^/        /' "$queue/$n.paths"
	done
	;;
drop)
	n=$(entries | tail -n 1)
	[ -n "$n" ] || die "queue is empty"
	echo "dropped $n: $(head -n 1 "$queue/$n.msg")"
	rm -f "$queue/$n.tree" "$queue/$n.msg" "$queue/$n.paths"
	;;
run)
	cd "$root"
	todo=$(entries)
	[ -n "$todo" ] || { echo "queue is empty"; exit 0; }
	# commit-tree does not read commit.gpgSign itself; honour it like `git commit`.
	sign=
	[ "$(git config --type=bool commit.gpgsign || true)" = true ] && sign=-S
	for n in $todo; do
		tree=$(cat "$queue/$n.tree")
		echo "== $n: $(head -n 1 "$queue/$n.msg")"
		parent=$(git rev-parse -q --verify HEAD || true)
		if [ -n "$parent" ] && [ "$(git rev-parse "HEAD^{tree}")" = "$tree" ]; then
			echo "   nothing new in this entry, skipped"
		else
			commit=$(git commit-tree $sign "$tree" ${parent:+-p "$parent"} -F "$queue/$n.msg") ||
				die "commit $n was not made, so there is nothing to push yet. It stays queued, with the ones after it.
  Was the passphrase window closed, or on another screen? Run this again and type it there."
			git update-ref -m "commit: $(head -n 1 "$queue/$n.msg")" HEAD "$commit"
			git log -1 --format='   %h %G? %s'
		fi
		rm -f "$queue/$n.tree" "$queue/$n.msg" "$queue/$n.paths"
	done
	git reset -q
	;;
*)
	sed -n '2,15p' "$0" | sed 's/^# \{0,1\}//'
	exit 2
	;;
esac
