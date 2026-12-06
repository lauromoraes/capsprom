#!/bin/sh
# Commit only the named paths, without touching the git index that the
# concurrent sessions of this checkout share.
#
#   scripts/commit_isolated.sh -m "subject line" path [path ...]
#   scripts/commit_isolated.sh -F msgfile      path [path ...]
#
# A plain `git commit` here takes whatever the shared index holds, which is
# another session's staged work (swept in once, c35e0a2, 2026-12-03). This
# builds the commit in a private index instead, pins one parent commit for
# every read, and guards the branch update with that commit, so a session
# committing in between makes this fail instead of reverting its work.
# It then refreshes the shared index for the committed paths only: without
# that step the shared index still holds their pre-commit blobs and stages
# them as a revert of this commit.
set -eu

msg_arg=""
msg_file=""
case "${1:-}" in
  -m) [ $# -ge 3 ] || { echo "usage: $0 -m <message> <path> [path ...]" >&2; exit 2; }
      msg_arg=$2; shift 2 ;;
  -F) [ $# -ge 3 ] || { echo "usage: $0 -F <msgfile> <path> [path ...]" >&2; exit 2; }
      msg_file=$2; shift 2
      [ -r "$msg_file" ] || { echo "cannot read message file: $msg_file" >&2; exit 2; } ;;
  *)  echo "usage: $0 -m <message> <path> [path ...]" >&2; exit 2 ;;
esac

cd "$(git rev-parse --show-toplevel)"
parent=$(git rev-parse HEAD)
branch=$(git symbolic-ref --quiet HEAD) || { echo "detached HEAD; refusing" >&2; exit 1; }

for p in "$@"; do
  [ -f "$p" ] || { echo "not a file in the worktree: $p" >&2; exit 1; }
done

idx=$(mktemp -u "${TMPDIR:-/tmp}/capsprom-idx.XXXXXX")
trap 'rm -f "$idx"' EXIT
GIT_INDEX_FILE=$idx; export GIT_INDEX_FILE
git read-tree "$parent"
for p in "$@"; do
  mode=$(git ls-files -s -- "$p" | awk '{print $1; exit}')
  [ -n "$mode" ] || mode=100644
  blob=$(git hash-object -w -- "$p")
  git update-index --add --cacheinfo "$mode,$blob,$p"
done
tree=$(git write-tree)
unset GIT_INDEX_FILE

if [ -n "$msg_file" ]; then
  new=$(git commit-tree "$tree" -p "$parent" -F "$msg_file")
else
  new=$(printf '%s\n' "$msg_arg" | git commit-tree "$tree" -p "$parent")
fi
if [ "$(git rev-parse "$new^{tree}")" = "$(git rev-parse "$parent^{tree}")" ]; then
  echo "those paths are identical to HEAD; nothing to commit" >&2
  exit 1
fi
git update-ref -m "commit_isolated" "$branch" "$new" "$parent"

# Refresh the shared index for these paths only, and only where it still
# agrees with the parent commit - including a path absent from both, which
# is a file this commit adds. Anything else is another session's staged work.
for p in "$@"; do
  staged=$(git ls-files -s -- "$p" | awk '{print $2; exit}')
  # --verify --quiet because plain `git rev-parse` prints the unresolvable
  # argument itself to stdout before exiting 128, so the capture would hold
  # "<sha>:<path>" instead of an empty string and never compare equal.
  parent_blob=$(git rev-parse --verify --quiet "$parent:$p" || true)
  new_blob=$(git rev-parse --verify --quiet "$new:$p" || true)
  if [ "$staged" = "$parent_blob" ]; then
    git reset -q "$new" -- "$p"
  elif [ "$staged" != "$new_blob" ]; then
    echo "shared index holds another blob for $p; left alone, check it" >&2
  fi
done

echo "committed $(git rev-parse --short "$new") on ${branch#refs/heads/}: $*"
