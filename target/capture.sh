#!/bin/sh
# Run on the QNX 8.0 target (VM or board) as root.
#   ./capture.sh FAULT [NAME] [BURN_US] [OUTDIR] [TIMER]
# FAULT is none, hog, inversion or recovery. NAME is the output name
# (default: clean for none, otherwise FAULT). BURN_US is the interferer burn
# length passed to rtbench -B (default 2000). OUTDIR is where the .kev is
# written (default /dev/shmem). TIMER is sleep (default) or timer, passed to
# rtbench -T.
# Captures a 4 second kernel trace with wide events (thread priorities are
# recorded) while rtbench runs. This VM image does not include
# traceprinter, so convert the .kev on the host:
#   traceprinter -f clean.kev -o clean.txt
set -e
FAULT=${1:-none}
NAME=${2:-$FAULT}
BURN=${3:-2000}
OUTDIR=${4:-/dev/shmem}
TIMER=${5:-sleep}
[ "$FAULT" = none ] && [ -z "$2" ] && NAME=clean
OUTDIR=${OUTDIR%/}
OUT=$OUTDIR/$NAME.kev
TL=
# The kernel has one global trace session, so two captures on the same target
# must not overlap. A lock directory is created atomically; a second capture
# waits for up to 120 seconds and then gives up.
# The lock is a directory under /tmp. On this VM /tmp is a real directory: the run
# manifests show "mkdir -p /tmp/kevgate-<run>" succeeding there. It is not put under
# /dev/shmem, because the QNX 8.0 documentation says /dev/shmem does not support
# directory creation.
LOCK=/tmp/kevgate-capture.lock
# If a capture was killed without running its trap, the lock stays behind. Remove it
# only when no capture.sh or tracelogger process is running:
#   pidin | grep -E "capture.sh|tracelogger"   (nothing listed)   then   rmdir LOCK
i=0
until mkdir "$LOCK" 2>/dev/null; do
    i=$((i + 1))
    if [ "$i" -ge 120 ]; then
        echo "capture.sh: another capture holds $LOCK, giving up" >&2
        exit 2
    fi
    sleep 1
done
cleanup() {
    # stop and reap tracelogger before the lock is released, so the next capture
    # cannot start while this tracelogger still owns the kernel trace session
    if [ -n "$TL" ]; then
        if kill -0 "$TL" 2>/dev/null; then
            kill "$TL" 2>/dev/null || true
        fi
        wait "$TL" 2>/dev/null || true
        TL=
    fi
    rmdir "$LOCK" 2>/dev/null || true
    return 0
}
trap cleanup EXIT INT TERM
tracelogger -w -s 4 -f "$OUT" &
TL=$!
sleep 1
TARG=""
if [ "$TIMER" = timer ]; then
    TARG="-T timer"
fi
./rtbench -p 1000 -n 2000 -f "$FAULT" -B "$BURN" $TARG
wait $TL
TL=
echo "wrote $OUT, copy it to the host and run: traceprinter -f $NAME.kev -o $NAME.txt"
