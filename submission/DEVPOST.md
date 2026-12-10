# Devpost submission: kevgate (QNX Global Hackathon)

Hackathon: https://qnx.devpost.com/
Deadline: Tuesday, Dec 15, 2026, 2:00 PM ET
Category to select: Developer Tooling & Host Tools
Also eligible for (no extra field): Best Use of QNX-specific Technologies, Community Choice

BEFORE SUBMIT, update every line marked [REAL RUN] with numbers from the real QNX 8.0 traces, and delete this note. Do not submit with synthetic numbers presented as real.

---

## Project name

kevgate

## Elevator pitch (short tagline)

Timing tests for QNX 8.0: turn a kernel trace into a PASS or FAIL that can break the build.

## Built with

C, Python, QNX SDP 8.0, qcc, tracelogger, traceprinter, QEMU, GitHub Actions

## Try it out links

- Code: https://github.com/ALENZACODES/kevgate
- Video: [public YouTube URL]

## Video demo link

[public YouTube URL, under 3 minutes]

## About the project (story)

### Inspiration

QNX is chosen because it guarantees when code runs, not just that it runs. But most teams check that promise by hand: someone opens a trace in the IDE when a field bug report comes in. Functional tests run on every commit; timing tests usually do not. I wanted the timing promise to be checked the same way as everything else, by a command that exits 0 or 1.

### What it does

kevgate reads QNX kernel event traces (the `.kev` files that tracelogger writes, through traceprinter) and checks a real-time thread against a budget file:

- wake-up latency, from the kernel's THREADY to THRUNNING events for that thread
- period jitter and missed cycles, from two TraceEvent() user markers in the control loop
- cycle execution time
- mutex wait time, from THMUTEX, with a list of every other thread that ran while the critical thread waited

If a mutex wait is over budget and a thread other than the lock holder ran during it, kevgate reports a priority inversion candidate and names the thread. Output is a plain text verdict, JSON, JUnit XML for CI, and a one page HTML report. `kevgate diff` compares a new trace against a baseline.

The repo also has rtbench, a small QNX 8.0 workload: a 1 kHz SCHED_FIFO control thread, a low priority logger sharing a mutex, and two faults you can switch on. `hog` adds a higher priority CPU burner. `inversion` switches the mutex from PTHREAD_PRIO_INHERIT to PTHREAD_PRIO_NONE and adds a middle priority thread, the textbook unbounded priority inversion. The same workload goes from PASS to FAIL, and kevgate points at the thread responsible.

### How I built it

- `target/rtbench.c` uses QNX APIs: `TraceEvent(_NTO_TRACE_INSERTSUSEREVENT, ...)` for cycle markers, `ThreadCtl(_NTO_TCTL_RUNMASK, ...)` to pin threads to one CPU, SCHED_FIFO priorities and the QNX mutex protocols. It builds with `qcc -Vgcc_ntox86_64`.
- `target/capture.sh` runs `tracelogger -s 4` while rtbench runs, then `traceprinter` to text.
- `kevgate/parser.py` parses traceprinter output, including multi-line PROCCREATE_NAME records, USREVENT payloads, and rebuilding 64 bit cycle counts from the 32 bit low word. Its tests use lines from the QNX SDP 8.0 System Analysis Toolkit guide.
- `kevgate/metrics.py` replays the THREAD class events per CPU to know who was running when, which is how it attributes CPU time during a mutex wait.
- No dependencies beyond the Python standard library, so it drops into any CI runner. GitHub Actions runs the unit tests, a host build of rtbench, and both a passing and a failing gate.

[REAL RUN] Target: QNX 8.0 on QEMU x86_64, one CPU, image built with mkqnximage. Clean run: wake latency p99 __ us, max __ us. Hog run: max __ us. Inversion run: longest mutex wait __ us, intruder thread named as tid 4.

### Challenges I ran into

- traceprinter prints only the low 32 bits of the cycle counter most of the time, so a two second trace at a few GHz rolls over. The parser rebuilds a monotonic count from CONTROL TIME events and rollover.
- Fast mode trace events do not carry thread priorities. Rather than guess, kevgate reports inversion candidates with evidence: how long the wait was and exactly which threads ran during it.
- On QNX the default mutex protocol already uses priority inheritance, so the inversion fault has to switch to PTHREAD_PRIO_NONE on purpose. That is a nice result in itself: the clean run shows QNX doing its job.

### Accomplishments that I'm proud of

- One command and one small TOML file turn "the loop felt late" into a failing CI check with a named cause.
- The gate is tested both ways in CI: the clean trace must pass and the seeded inversion must fail.

### What I learned

How much the kernel already tells you. Ready, running and mutex states with cycle timestamps are enough to measure latency and see an inversion without adding any instrumentation beyond two markers.

### What's next for kevgate

- Read `.kev` binary files directly so the host does not need traceprinter.
- Budgets per thread for several threads in one run.
- A GitHub Action that boots a QNX QEMU image, runs the workload and gates the pull request.
- Interrupt latency checks from INT_ENTR and INT_EXIT events.

## Evidence of QNX use (point reviewers to files)

- `target/rtbench.c`: TraceEvent() user events, ThreadCtl run mask, QNX priorities, PTHREAD_PRIO_INHERIT vs PTHREAD_PRIO_NONE
- `target/Makefile`: qcc build for x86_64 and aarch64le
- `target/capture.sh`: tracelogger and traceprinter on the target
- `kevgate/parser.py`: parser for traceprinter output of QNX kernel event logs
- `kevgate/metrics.py`: QNX THREAD class state replay
- [REAL RUN] `traces/`: real traceprinter output captured on QNX 8.0

## Build and run instructions (QNX version, target, toolchain)

QNX SDP 8.0 (QNX Everywhere). Target: QEMU x86_64 from mkqnximage, one CPU. Toolchain: qcc with gcc_ntox86_64. Host tool: Python 3.12+. Full steps are in the README.

## Codelab / tutorial URL (optional bonus field)

Leave blank unless a tutorial is written.

## Location

Toronto, Ontario, Canada
