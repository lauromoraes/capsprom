#!/usr/bin/env bash
# Boot-time resume of owner-authorized bioserver03 jobs (R-448).
# Installed as /mnt/nupeb/dprom/ops/resume_on_boot.sh and run by an @reboot line in lauro's
# crontab. For each row of /mnt/nupeb/dprom/ops/resume_jobs.tsv whose exit-code file is absent
# and whose launcher is not running, it copies the row's logs to <workdir>/logs/resume_<UTC>/
# and starts the same launcher again with setsid nohup. Launchers must be resumable and must
# write their exit code atomically; a job that wrote any exit code is never restarted.
# Rows are tab-separated: name, workdir, launcher, exit-code file, logs to keep (space-separated),
# launcher output file; paths after workdir are relative to it. Lines starting with # are ignored.
# Usage: resume_on_boot.sh [--dry-run]
set -u
OPS=${RESUME_OPS:-/mnt/nupeb/dprom/ops}  # override only for tests
DRY=${1:-}
exec 9>/tmp/capsprom_resume_on_boot.lock
flock -n 9 || exit 0
log() { echo "$(date -u +%FT%TZ) $*" | tee -a "$OPS/resume.log"; }

log "start ${DRY:-live} boot=$(uptime -s)"
# The GPU driver may come up after cron; wait up to 10 minutes.
for _ in $(seq 60); do nvidia-smi > /dev/null 2>&1 && break; sleep 10; done
nvidia-smi > /dev/null 2>&1 || { log "nvidia-smi unavailable; nothing started"; exit 1; }

while IFS=$'\t' read -r name workdir launcher exit_file keep output; do
  [ -z "${name// }" ] || [ "${name:0:1}" = "#" ] && continue
  if [ ! -d "$workdir" ] || [ ! -x "$workdir/$launcher" ]; then log "$name: launcher missing; skipped"; continue; fi
  if [ -e "$workdir/$exit_file" ]; then log "$name: exit code $(cat "$workdir/$exit_file") present; done"; continue; fi
  if pgrep -f -- "$(basename "$launcher")" > /dev/null; then log "$name: launcher running; skipped"; continue; fi
  if [ "$DRY" = "--dry-run" ]; then log "$name: would relaunch $launcher"; continue; fi
  backup="$workdir/logs/resume_$(date -u +%Y%m%dT%H%M%SZ)"
  mkdir -p "$backup"
  for f in $keep; do [ -e "$workdir/$f" ] && cp -p "$workdir/$f" "$backup/"; done
  (cd "$workdir" && setsid nohup "$launcher" > "$output" 2>&1 < /dev/null &)
  sleep 2
  log "$name: relaunched $launcher (pid $(pgrep -f -- "$(basename "$launcher")" | head -n 1)); logs kept in $backup"
done < "$OPS/resume_jobs.tsv"
log "end"
