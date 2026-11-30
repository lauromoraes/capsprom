#!/bin/bash
# Forced command for worker keys on the coordinator (specs/distributed_execution.md).
# authorized_keys: restrict,command="<path>/coordinator_ssh_gate.sh <worker>" ssh-ed25519 ...
# A worker key can run only the commands listed below; it gets no shell, no
# port forwarding, and no file transfer beyond what a listed command does.
set -u

worker="${1:-unknown}"
request="${SSH_ORIGINAL_COMMAND:-}"
log="${CAPSPROM_GATE_LOG:-/mnt/nupeb/dprom/coordinator/gate.log}"

record() {
    mkdir -p "$(dirname "$log")"
    printf '%s\t%s\t%s\t%q\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$worker" "$1" "$request" >> "$log"
}

case "$request" in
    ping)
        record allowed
        echo "capsprom-coordinator ok worker=$worker"
        ;;
    *)
        record refused
        echo "refused: not a coordinator command for worker keys" >&2
        exit 126
        ;;
esac
