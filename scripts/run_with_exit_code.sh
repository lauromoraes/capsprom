#!/usr/bin/env bash
# Run a command on the host and persist its exit code atomically (docs/remote_job_operations.md).
# The status is taken here, on the remote shell, so a local shell cannot expand it first:
# the G0 v2 final launcher wrote 0 whatever the exit because "$?" was expanded locally (R-385).
# Usage: setsid nohup scripts/run_with_exit_code.sh <exit-code file> -- <command> [args...] > log 2>&1 < /dev/null &
set -u
if [ "$#" -lt 3 ] || [ "$2" != "--" ]; then
  echo "usage: $0 <exit-code file> -- <command> [args...]" >&2
  exit 2
fi
exit_file=$1
shift 2
"$@"
status=$?
printf '%s\n' "$status" > "$exit_file.tmp" && mv -f "$exit_file.tmp" "$exit_file"
exit "$status"
