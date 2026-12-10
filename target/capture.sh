#!/bin/sh
# Run on the QNX 8.0 target (QEMU or board) as root.
# Captures a 4 second kernel trace while rtbench runs, then converts it to
# text with traceprinter so kevgate can read it on the host.
#   ./capture.sh none       -> clean.kev / clean.txt
#   ./capture.sh hog        -> hog.kev / hog.txt
#   ./capture.sh inversion  -> inversion.kev / inversion.txt
set -e
FAULT=${1:-none}
NAME=${FAULT}
[ "$FAULT" = none ] && NAME=clean
tracelogger -s 4 -f /tmp/$NAME.kev &
TL=$!
sleep 1
./rtbench -p 1000 -n 2000 -f "$FAULT"
wait $TL
traceprinter -f /tmp/$NAME.kev > /tmp/$NAME.txt
echo "wrote /tmp/$NAME.kev and /tmp/$NAME.txt"
