#!/bin/bash
# Forced command for worker keys on the coordinator (specs/distributed_execution.md).
# authorized_keys: restrict,command="<path>/coordinator_ssh_gate.sh <worker>" ssh-ed25519 ...
# A worker key can run only the worker commands of capsprom.distributed.coordinator; it
# gets no shell, no port forwarding, and no file transfer beyond what those commands do.
set -u

worker="${1:-unknown}"
request="${SSH_ORIGINAL_COMMAND:-}"
log="${CAPSPROM_GATE_LOG:-/mnt/nupeb/dprom/coordinator/gate.log}"
python="${CAPSPROM_COORDINATOR_PYTHON:-/mnt/nupeb/dprom/envs/capsprom-py313-torch2130-cu126/bin/python}"
code="${CAPSPROM_COORDINATOR_CODE:-/mnt/nupeb/dprom/coordinator/code/src}"
root="${CAPSPROM_COORDINATOR_ROOT:-/mnt/nupeb/dprom/coordinator}"

record() {
    mkdir -p "$(dirname "$log")"
    printf '%s\t%s\t%s\t%q\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$worker" "$1" "$request" >> "$log"
}

refuse() {
    record refused
    echo "refused: not a coordinator command for worker keys" >&2
    exit 126
}

[[ "$worker" =~ ^[A-Za-z0-9_-]+$ ]] || refuse
read -r -a words <<< "$request"
[ "${#words[@]}" -ge 1 ] || refuse
for word in "${words[@]}"; do
    [[ "$word" =~ ^[A-Za-z0-9][A-Za-z0-9._-]*$ ]] || refuse
done
case "${words[0]}:${#words[@]}" in
    ping:1 | snapshot:2 | claim:3 | heartbeat:3 | release:3 | close:3 | return:4) ;;
    *) refuse ;;
esac
# The request must be exactly the validated words, so nothing else can ride along.
[ "$request" = "${words[*]}" ] || refuse

record allowed
export PYTHONPATH="$code"
exec "$python" -s -m capsprom.distributed.coordinator --root "$root" --worker "$worker" "${words[@]}"
