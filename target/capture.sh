#!/bin/sh
# Run on the QNX 8.0 target (VM or board) as root.
#   ./capture.sh FAULT [NAME] [BURN_US]
# FAULT is none, hog, inversion or recovery. NAME is the output name
# (default: clean for none, otherwise FAULT). BURN_US is the interferer burn
# length passed to rtbench -B (default 2000).
# Captures a 4 second kernel trace with wide events (thread priorities are
# recorded) into /dev/shmem while rtbench runs. This VM image does not include
# traceprinter, so convert the .kev on the host:
#   traceprinter -f clean.kev -o clean.txt
set -e
FAULT=${1:-none}
NAME=${2:-$FAULT}
BURN=${3:-2000}
[ "$FAULT" = none ] && [ -z "$2" ] && NAME=clean
OUT=/dev/shmem/$NAME.kev
tracelogger -w -s 4 -f "$OUT" &
TL=$!
sleep 1
./rtbench -p 1000 -n 2000 -f "$FAULT" -B "$BURN"
wait $TL
echo "wrote $OUT, copy it to the host and run: traceprinter -f $NAME.kev -o $NAME.txt"
