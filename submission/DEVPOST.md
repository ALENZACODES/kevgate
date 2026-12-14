# kevgate

## Project name

kevgate

## Elevator pitch (short tagline)

Timing tests for QNX 8.0: turn a kernel trace into a PASS, FAIL or INVALID result.

## Built with

C, Python, QNX SDP 8.0, qcc, tracelogger, traceprinter, VirtualBox, GitHub Actions

## Try it out links

- Code: https://github.com/ALENZACODES/kevgate
- Video: https://youtu.be/d8J1faTXNvc

## Video demo link

https://youtu.be/d8J1faTXNvc

## About the project (story)

### Inspiration

A control loop can pass every functional test and still start late. The kernel already records why: which thread was ready, which one ran, and who held a mutex. That record sits in a trace file that someone usually opens by hand after a problem shows up. I wanted a command that reads the trace, compares one thread against a written timing budget, and exits 0 or 1, the way a unit test does.

### What it does

kevgate reads QNX kernel event traces (the `.kev` files that tracelogger writes, through traceprinter) and checks one real-time thread against a budget file:

- wake latency, from the kernel's THREADY to THRUNNING events for that thread
- cycle start lateness, which rtbench writes into each cycle start marker, and a count of cycles that started at least one period late
- cycle elapsed time, from the cycle start marker to the cycle end marker
- mutex blocked time, from THMUTEX until the holder unlocks the same mutex, with the delay after the unlock reported separately

The mutex address and the thread that released it come from the SYNC_MUTEX_LOCK and SYNC_MUTEX_UNLOCK calls. If a mutex block is over budget and another thread ran during it, kevgate names that thread. When the trace was captured with wide events, which record thread priorities, it only flags a thread with a lower priority than the target. With fast events it reports candidates instead.

If kevgate cannot trust the input it says INVALID and exits 2 instead of passing: for example a trace with no events, a target thread that is not in the trace, markers that never fire, markers from another thread, a mutex wait that never ends, or a budget with unknown keys.

Output is a plain text verdict, JSON, JUnit XML for CI, and an HTML report with a scheduling timeline, deadline misses, sample coverage and trace integrity. `kevgate diff` compares a new trace against a baseline.

The repo also has rtbench, a small QNX 8.0 workload: a 1 kHz SCHED_FIFO control thread, a low priority logger sharing a mutex, and faults you can switch on. `hog` adds a higher priority CPU burner. `inversion` switches the mutex from PTHREAD_PRIO_INHERIT to PTHREAD_PRIO_NONE and adds a middle priority thread. `recovery` keeps the same middle priority thread but leaves the mutex on PTHREAD_PRIO_INHERIT.

Example use: a logging change makes the logger hold a mutex shared with a 1 kHz control loop for longer. Functional tests still pass, but the loop starts late. With a timing contract in a small TOML file, `kevgate diff` on a trace from before and after the change shows whether the budget still holds. This is an example only; no real equipment was tested.

### How I built it

- `target/rtbench.c` uses QNX APIs: `TraceEvent(_NTO_TRACE_INSERTSUSEREVENT, ...)` for cycle markers, `ThreadCtl(_NTO_TCTL_RUNMASK, ...)` to pin threads to one CPU, SCHED_FIFO priorities and the QNX mutex protocols. It builds with `qcc -Vgcc_ntox86_64`.
- `target/capture.sh` runs `tracelogger -w -s 4` on the target while rtbench runs. traceprinter is a host tool, so the `.kev` file is converted on the host.
- `kevgate/parser.py` parses traceprinter output, including multi-line PROCCREATE_NAME records, USREVENT payloads, and rebuilding 64 bit cycle counts from the 32 bit low word. Its tests use lines taken from our own real traces.
- `kevgate/metrics.py` replays the THREAD class events to know who was running when, and binds each user marker to the thread that was running on that CPU.
- The Python side uses only the standard library. GitHub Actions runs the unit tests, a host build of rtbench, and replays the committed traces: the clean traces must pass, the faulty ones must fail, and an invalid input must exit 2.

Real results, printed by `python3 tools/summarize.py budgets/rtbench.toml traces/*.txt` (QNX SDP 8.0, x86_64 VirtualBox VM with one CPU, 2,000 cycles at 1 kHz per trace). The first three traces use fast events. The `wide-` traces use `tracelogger -w`, which records priorities.

| Trace | Result | Wake p99 (us) | Cycle elapsed p99 (us) | Longest mutex blocked (us) | Late cycles | Mutex waits | Inversion findings | Start lateness p50 (us) |
|---|---|---|---|---|---|---|---|---|
| `clean.txt` | PASS | 122.1 | 217.5 | 101.0 | 61 | 1 | 0 | 624 |
| `hog.txt` | FAIL | 447.9 | 156.7 | 0.0 | 984 | 0 | 0 | 993 |
| `inversion.txt` | FAIL | 90.9 | 512.8 | 1049.2 | 475 | 48 | 20 | 408 |
| `wide-clean.txt` | PASS | 103.1 | 162.4 | 0.0 | 870 | 0 | 0 | 944 |
| `wide-hog.txt` | FAIL | 490.6 | 172.0 | 0.0 | 29 | 0 | 0 | 388 |
| `wide-inversion.txt` | FAIL | 66.8 | 230.1 | 11381.9 | 821 | 34 | 3 | 945 |
| `wide-recovery.txt` | PASS | 125.4 | 215.9 | 127.2 | 351 | 46 | 0 | 260 |

The budget was fixed before the wide traces were captured, and the results are listed as they came out. In `wide-recovery.txt` the longest mutex blocked time is 127 us and the trace passes. In `inversion.txt` the control thread blocked on the mutex 48 times, 24 of them for over 200 us and 20 for over the 400 us budget. All 48 blocks resolve to one mutex address held by thread 3, the logger, and in all 20 blocks over budget the thread that ran most was thread 4, the middle priority thread. In `wide-inversion.txt` one of the 3 inversions is an 11,382 us block during which a disk driver thread ran.

### Challenges I ran into

- traceprinter prints only the low 32 bits of the cycle counter most of the time, so the parser rebuilds the full count. A small backwards step in the low word is not a rollover, and treating it as one had produced a wrong timestamp.
- Fast mode trace events do not carry thread priorities. I added wide event captures so the inversion check can compare priorities.
- On QNX the default mutex protocol uses priority inheritance, so the inversion fault has to switch to PTHREAD_PRIO_NONE on purpose. The recovery run shows the difference with numbers.
- In a VM the host can stall the guest for milliseconds at random, so maximum latency and jitter cannot tell a fault from noise. I captured five clean runs, found which metrics still separated the faults (p99 wake latency, p99 cycle elapsed time, longest mutex block), and set the budget on those.
- QNX 8.0 returned "Not supported" when rtbench asked for a 100 us clock tick. That is QNX 8.0 behaviour: ClockPeriod() can only read the tick size in this release. Many cycles start late even in clean runs, so late cycles are reported but not used as a limit.
- Early versions could pass a trace that had nothing to measure, such as a wrong thread ID. kevgate now fails closed with INVALID.

### Accomplishments that I'm proud of

- One command and one small TOML file turn a timing problem into a failing check that names the mutex, the holder and the thread that ran.
- The committed traces are checked in CI in both directions, and bad input is rejected instead of passed.

### What I learned

How much the kernel already tells you. Ready, running and mutex states with cycle timestamps are enough to measure latency and see an inversion with only two markers added to the loop. I also learned how easy it is for a check to pass when it measured nothing, which is why the invalid result exists.

### What's next for kevgate

- Read `.kev` binary files directly so the host does not need traceprinter.
- Budgets per thread for several threads in one run.
- Support for traces from more than one CPU.
- A wrapper that captures on the target over ssh and checks the result in one command.
- Interrupt latency checks from interrupt events.

## Evidence of QNX use (point reviewers to files)

- `target/rtbench.c`: TraceEvent() user events, ThreadCtl run mask, QNX priorities, PTHREAD_PRIO_INHERIT vs PTHREAD_PRIO_NONE
- `target/Makefile`: qcc build
- `target/capture.sh`: tracelogger on the target
- `kevgate/parser.py`: parser for traceprinter output of QNX kernel event logs
- `kevgate/metrics.py`: QNX THREAD class state replay and mutex events
- `traces/`: real traceprinter output captured on QNX 8.0.0 (header shows TRACE_SYS_RELEASE 8.0.0 and the procnto-smp-instr kernel)

## Build and run instructions (QNX version, target, toolchain)

QNX SDP 8.0. Target: x86_64 VirtualBox VM from `mkqnximage --type=vbox --arch=x86_64 --cpu=1`. Toolchain: qcc with gcc_ntox86_64. Host tool: Python 3.12+, standard library only. Full steps are in the README.

## Location

Toronto, Ontario, Canada
