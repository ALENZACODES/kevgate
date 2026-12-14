"""Write synthetic traceprinter style fixtures for kevgate's tests.

These files are NOT captures from a QNX target. They follow the line format
documented for QNX SDP 8.0 traceprinter so the parser and the checks can be
tested on any host. The node name in the header is "kevgate-synthetic" and
kevgate prints a note whenever it reads one of these files.

    python3 tools/synth_trace.py clean fixtures/synthetic-clean.txt
    python3 tools/synth_trace.py hog fixtures/synthetic-hog.txt
    python3 tools/synth_trace.py inversion fixtures/synthetic-inversion.txt
"""

import random
import sys

CPS = 2_400_000_000  # cycles per second, so the 32 bit low word rolls over
PID = 241697
CYCLES = 600
PERIOD = 1000.0

HEADER = """TRACEPRINTER version 1.02
TRACEPARSER LIBRARY version 1.02
 -- HEADER FILE INFORMATION -- 
       TRACE_FILE_NAME:: {name}.kev
            TRACE_DATE:: synthetic fixture
       TRACE_VER_MAJOR:: 1
       TRACE_VER_MINOR:: 01
   TRACE_LITTLE_ENDIAN:: TRUE
        TRACE_ENCODING:: 16 byte events
  TRACE_CYCLES_PER_SEC:: {cps}
         TRACE_CPU_NUM:: 1
         TRACE_SYSNAME:: QNX
        TRACE_NODENAME:: kevgate-synthetic
     TRACE_SYS_RELEASE:: 8.0.0
         TRACE_MACHINE:: x86_64
TRACE_TRACELOGGER_ARGS:: tracelogger -s 4 -f /tmp/{name}.kev
 -- KERNEL EVENTS -- """


def main(kind: str, out: str) -> None:
    rnd = random.Random({"clean": 1, "hog": 2, "inversion": 3}[kind])
    ev = []  # (time_us, text)

    def th(t, state, tid, pid=PID):
        ev.append((t, f"THREAD  :{state:<13} pid:{pid} tid:{tid}"))

    def usr(t, uid, d0, d1=0):
        ev.append((t, f"USREVENT:EVENT:{uid}, d0:0x{d0 & 0xFFFFFFFF:08x} d1:0x{d1 & 0xFFFFFFFF:08x}"))

    def ker(t, text):
        ev.append((t, text))

    ADDR = "sync_p:0x00000041af14f460"

    ev.append((0.0, "PROCESS :PROCCREATE_NAME\n                      ppid:8199\n"
                    f"                       pid:{PID}\n                      name:./rtbench"))
    for tid in (1, 2, 3, 4) if kind != "clean" else (1, 2, 3):
        th(0.1 * tid, "THCREATE", tid)
    t_free = 50.0  # time the CPU is next free for the control thread
    for i in range(CYCLES):
        due = 100.0 + i * PERIOD
        th(max(due, t_free), "THREADY", 2)  # a blocked thread becomes ready only after the mutex is released
        start = max(due, t_free)
        if kind == "hog" and i % 5 == 3:
            # higher priority thread burns 400 us that started just before the deadline
            th(due - 30, "THRUNNING", 4)
            start = due + 370
            th(start - 1, "THNANOSLEEP", 4)
        lat = rnd.uniform(4, 22)
        run = start + lat
        th(run, "THRUNNING", 2)
        usr(run + 0.5, 100, i, int(run - due))
        work_end = run + 100 + rnd.uniform(-4, 6)
        t = work_end
        ker(t - 0.2, f"KER_CALL        :SYNC_MUTEX_LOCK/80 {ADDR}")
        if kind == "inversion" and i % 7 == 4:
            # logger holds the lock, control blocks, a middle priority thread runs
            th(t, "THMUTEX", 2)
            th(t + 0.4, "THRUNNING", 3)
            th(t + 60, "THREADY", 4)
            th(t + 61, "THRUNNING", 4)
            th(t + 2061, "THNANOSLEEP", 4)
            th(t + 2062, "THRUNNING", 3)
            ker(t + 2130, f"KER_CALL        :SYNC_MUTEX_UNLOCK/81 {ADDR}")
            th(t + 2140, "THREADY", 2)
            t = t + 2141
            th(t, "THRUNNING", 2)
        else:
            t += 10
            ker(t - 0.1, f"KER_CALL        :SYNC_MUTEX_UNLOCK/81 {ADDR}")
        usr(t + 0.3, 101, i)
        th(t + 0.6, "THNANOSLEEP", 2)
        th(t + 0.8, "THRUNNING", 1, pid=1)
        t_free = t + 1
    ev = [e for _, e in sorted(enumerate(ev), key=lambda x: (x[1][0], x[0]))]
    lines = [HEADER.format(name=kind if kind != "clean" else "clean", cps=CPS)]
    msb_prev = None
    seq = 0
    pending_buffer = True
    for n, (t_us, text) in enumerate(ev):
        if n % 700 == 0:
            seq += 1
            pending_buffer = seq
        cyc = int(t_us * CPS / 1_000_000) + 0x10000000
        msb, lsb = cyc >> 32, cyc & 0xFFFFFFFF
        if msb != msb_prev:
            lines.append(f"t:0x{lsb:08x} CPU:00 CONTROL :TIME msb:0x{msb:08x}, lsb(offset):0x{lsb:08x}")
            msb_prev = msb
        if pending_buffer:
            lines.append(f"t:0x{lsb:08x} CPU:00 CONTROL :BUFFER sequence = {pending_buffer}, num_events = 700")
            pending_buffer = False
        lines.append(f"t:0x{lsb:08x} CPU:00 {text}")
    with open(out, "w") as fh:
        fh.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
