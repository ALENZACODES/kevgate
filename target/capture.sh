#!/bin/sh
# Run on the QNX 8.0 target (VM or board) as root.
# Captures a 4 second kernel trace with wide events (thread priorities are
# recorded) while rtbench runs. traceprinter is a host tool in QNX SDP 8.0,
# so convert the .kev on the host:
#   traceprinter -f clean.kev > clean.txt
set -e
FAULT=${1:-none}
NAME=${FAULT}
[ "$FAULT" = none ] && NAME=clean
tracelogger -w -s 4 -f /tmp/$NAME.kev &
TL=$!
sleep 1
./rtbench -p 1000 -n 2000 -f "$FAULT"
wait $TL
echo "wrote /tmp/$NAME.kev, copy it to the host and run: traceprinter -f $NAME.kev > $NAME.txt"
