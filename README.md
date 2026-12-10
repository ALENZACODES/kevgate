# kevgate

kevgate turns QNX OS 8.0 kernel event traces into timing tests that pass or fail a build.

You capture a trace with `tracelogger` while your real-time code runs, convert it with `traceprinter`, and give kevgate a small budget file: wake-up latency, period jitter, cycle execution time, mutex wait time and missed cycles. kevgate measures each one from the kernel's own THREADY, THRUNNING and THMUTEX events and your TraceEvent() user markers, checks them against the budget, and exits 0 or 1. When a critical thread waits on a mutex too long while some other thread uses the CPU, kevgate names that thread as a priority inversion candidate.

The point: a timing regression should break CI the same way a failing unit test does, instead of showing up weeks later as a field bug.

![kevgate HTML report for a run with a seeded priority inversion](docs/report-inversion.png)

## Status (be clear about what is proven)

| Part | State |
|---|---|
| Trace parser for traceprinter text | Done. Unit tests use lines taken from the QNX SDP 8.0 SAT guide example output. |
| Metrics, budget checks, inversion detector, diff mode | Done, 9 unit tests pass on Linux with Python 3.12+. |
| Text, JSON, JUnit XML and HTML output | Done. |
| `target/rtbench.c` workload with three seeded modes | Written for QNX 8.0 (TraceEvent user events, ThreadCtl run mask, SCHED_FIFO, PTHREAD_PRIO_INHERIT vs PTHREAD_PRIO_NONE). Compiles and runs on Linux in host mode. Not yet built with qcc. |
| Real traces from QNX 8.0 on QEMU | **Not captured yet.** The fixtures in `fixtures/` are synthetic files in traceprinter format, made by `tools/synth_trace.py`. kevgate prints a note whenever it reads one. |

This table will be updated with real numbers once the traces from a QNX 8.0 QEMU target are committed under `traces/`.

## How it works

```
QNX 8.0 target (QEMU x86_64 or Raspberry Pi 5)          Host (Linux, macOS, Windows)
  rtbench  --TraceEvent() user events-->                  kevgate check run.txt --budget rtbench.toml
  tracelogger -s 4 -f run.kev   --.kev-->  traceprinter -->   PASS / FAIL, HTML, JUnit XML
```

What kevgate measures for the target thread (process name and thread ID from the budget file):

- **Wake latency:** time from the kernel marking the thread READY to the thread RUNNING.
- **Period jitter:** gap between consecutive cycle-start markers (USREVENT 100) minus the nominal period.
- **Execution time:** cycle start (USREVENT 100) to cycle end (USREVENT 101) with the same cycle number in d0.
- **Mutex wait:** THMUTEX to the next THRUNNING of the target thread, plus which other threads ran in that window and for how long.
- **Missed cycles:** gaps in the cycle numbers.
- **Priority inversion candidate:** a mutex wait over budget during which a thread other than the expected lock holder ran.

Timestamps are CPU cycles. kevgate rebuilds a 64 bit count from the 32 bit low word that traceprinter prints (CONTROL TIME events and rollover) and converts with TRACE_CYCLES_PER_SEC from the header.

## Quick start on the host

Needs Python 3.12 or newer. No packages to install.

```
python3 -m unittest discover -s tests -v
python3 -m kevgate check fixtures/synthetic-clean.txt --budget budgets/rtbench.toml
python3 -m kevgate check fixtures/synthetic-inversion.txt --budget budgets/rtbench.toml --html report.html --junit kevgate.xml
python3 -m kevgate diff fixtures/synthetic-clean.txt fixtures/synthetic-hog.txt --budget budgets/rtbench.toml
python3 -m kevgate threads fixtures/synthetic-hog.txt
```

If `traceprinter` from QNX SDP 8.0 is on your PATH (after sourcing `qnxsdp-env.sh`), you can pass the `.kev` file directly.

Exit codes: 0 all checks pass, 1 a budget is broken, 2 the input could not be read.

## Build and run on QNX 8.0

- QNX version: QNX SDP 8.0 (QNX Everywhere, free non-commercial licence)
- Target: QEMU x86_64 image made with `mkqnximage`, with one CPU (`-smp 1`) so the seeded faults are repeatable. A Raspberry Pi 5 with the QNX 8.0 image also works with `make VARIANT=aarch64le`.
- Toolchain: `qcc -Vgcc_ntox86_64`

```
source ~/qnx800/qnxsdp-env.sh
cd target && make                      # builds rtbench with qcc
scp rtbench capture.sh root@<target-ip>:/tmp/
ssh root@<target-ip> 'cd /tmp && ./capture.sh none && ./capture.sh hog && ./capture.sh inversion'
scp root@<target-ip>:/tmp/*.txt ../traces/
cd .. && python3 -m kevgate check traces/clean.txt --budget budgets/rtbench.toml
```

`capture.sh` runs `tracelogger -s 4 -f /tmp/<name>.kev` while rtbench does 2,000 cycles at 1 kHz, then converts the trace with `traceprinter`. Tracing needs the instrumented kernel (procnto-smp-instr) on the target. If tracelogger reports an error, check which kernel your image boots.

rtbench modes:

- `-f none`: control thread at SCHED_FIFO 40 shares a PTHREAD_PRIO_INHERIT mutex with a logger at priority 10.
- `-f hog`: a thread at priority 41 burns 400 us every 5 ms, so wake latency jumps.
- `-f inversion`: the mutex switches to PTHREAD_PRIO_NONE and a thread at priority 25 burns 2 ms every 7 ms, so the control thread waits behind a lower priority thread. On QNX the default mutex protocol uses priority inheritance, which is why the clean run does not show this.

rtbench also prints its own measured lateness at the end, as a cross-check against what kevgate reads from the trace.

## Where the QNX-specific parts are

- `kevgate/parser.py`: parser for traceprinter output of QNX `.kev` kernel event logs, and direct `.kev` loading through traceprinter.
- `kevgate/metrics.py`: uses QNX THREAD class states (THREADY, THRUNNING, THMUTEX, THNANOSLEEP) and USREVENT records.
- `target/rtbench.c`: `TraceEvent(_NTO_TRACE_INSERTSUSEREVENT, ...)`, `ThreadCtl(_NTO_TCTL_RUNMASK, ...)`, QNX priority ranges, mutex protocols.
- `target/Makefile`: qcc build for x86_64 and aarch64le.
- `target/capture.sh`: tracelogger and traceprinter on the target.

## Budget file

```toml
[target]
process = "rtbench"
tid = 2
lock_holder_tid = 3

[events]
cycle_start = 100
cycle_end = 101

[budget]
period_us = 1000
wake_latency_p99_us = 60
wake_latency_max_us = 150
jitter_max_us = 150
exec_max_us = 400
mutex_block_max_us = 200
missed_cycles_max = 0
```

Any check you leave out is skipped. Use it on your own code by adding the two TraceEvent() markers to your loop and pointing `process` and `tid` at your thread.

## Limits

- Inversion detection is a heuristic based on who ran during the wait. Fast mode traces do not carry thread priorities, so kevgate does not claim a definite inversion, only a candidate with the evidence.
- Multi-CPU traces are parsed, but the inversion evidence is clearest with the workload pinned to one CPU.
- The parser has been checked against the documented traceprinter format. It will be checked again against real QNX 8.0 output when traces are captured.

## Licence

MIT. Copyright 2026 John Khan, Toronto, Ontario.
