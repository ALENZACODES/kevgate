#!/bin/sh
# Run on the QNX 8.0 target (VM or board) as root.
# Captures a 4 second kernel trace while rtbench runs. traceprinter is a host
# tool in QNX SDP 8.0, so convert the .kev on the host:
#   traceprinter -f clean.kev > clean.txt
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
echo "wrote /tmp/$NAME.kev, copy it to the host and run traceprinter -f $NAME.kev > $NAME.txt"
