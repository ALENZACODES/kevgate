# kevgate

## Project name

kevgate

## Elevator pitch (short tagline)

Timing tests for QNX 8.0: turn a kernel trace into a PASS, FAIL, INVALID or CONFIG ERROR result.

## Built with

C, Python, QNX SDP 8.0, qcc, tracelogger, traceprinter, VirtualBox, GitHub Actions

## Try it out links

- Code: https://github.com/ALENZACODES/kevgate
- Video: https://youtu.be/R21wlAxOmiY

## Video demo link

https://youtu.be/R21wlAxOmiY

## About the project (story)

### Changes since the video was recorded

The demo was recorded against an earlier revision of kevgate. Since then the repository has grown to 116 passing unit tests, and there are four exit statuses: 0 PASS, 1 FAIL, 2 INVALID TRACE and 3 CONFIG ERROR for a wrong budget file. The demo reports p99 wake latency. The current regression budget checks p95 wake latency against 250 us instead, a change made after later captures failed the p99 check, and both budgets and their results are kept in `traces/RESULTS.md`. Mutex ownership is inferred from the matching unlock call. The repository also holds the later validation captures and the unsuccessful experiments.

### Results at a glance

- 116 passing unit tests.
- Real QNX 8.0 captures on an x86_64, single-CPU VM.
- 20 of 20 fresh validation captures gave the expected verdict under the current p95 regression budget.
- Counting the four wide reference traces and every sleep-mode capture set, the current budget gives the expected result in 110 of 111 captures. One recovery capture is the exception.
- In the reference captures, priority-inheritance recovery cut the longest mutex block from 11,383 us to 129 us.
- All historical failures and budget changes stay published.
- The regression budget does not guarantee hard real-time deadline compliance. All validation ran on one VM.

### Inspiration

A control loop can pass every functional test and still start late. The kernel records scheduling and synchronization evidence that helps explain delays: which thread was ready, which one ran, and who issued the matching unlock call, from which ownership is inferred. QNX documentation describes reading a `.kev` file in the Momentics IDE System Profiler, with a Summary pane and a Timeline pane ([System Profiler editor](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.ide.userguide/topic/sysprof_editor.html), [Running a kernel event trace](https://qnx.com/developers/docs/8.0/com.qnx.doc.ide.userguide/topic/generating_kernel_trace_log.html)). Those pages describe looking at a trace by hand. I wanted a command that reads the trace, compares one thread against a written timing budget, and exits 0, 1, 2 or 3, so a timing regression can fail a build.

### What it does

kevgate reads QNX kernel event traces (the `.kev` files that tracelogger writes, through traceprinter) and checks one real-time thread against a budget file:

- wake latency, from the kernel's THREADY to THRUNNING events for that thread
- cycle start lateness, which rtbench writes into each cycle start marker, and a count of cycles that started at least one period late
- cycle elapsed time, from the cycle start marker to the cycle end marker
- mutex blocked time, from THMUTEX until the target becomes READY again, with the delay after that reported separately

The mutex address and the thread that issued the matched unlock call come from the SYNC_MUTEX_LOCK and SYNC_MUTEX_UNLOCK calls; ownership is inferred. If a mutex block is over budget and another thread ran during it, kevgate names that thread. When the trace was captured with wide events, which record thread priorities, kevgate provides priority-aware evidence of a possible priority inversion from the thread states. For each mutex block it measures inversion_us: the time a thread ran while the holder was READY and the thread's priority was strictly between the holder's priority and the target's priority, using the holder priority in force at that moment. A block with inversion_us above zero is reported. With fast events, which have no priorities, a block over the mutex limit during which another thread ran is reported as a candidate. kevgate also reports the response time of each cycle, from its intended release to its end marker.

If kevgate cannot trust the input it says INVALID and exits 2 instead of passing. It rejects the implemented categories of invalid input, for example a trace with no events, a target thread that is not in the trace, too few complete cycles, duplicate or missing cycle sequence numbers, a mutex wait that cannot be matched to an unlock, or a budget with unknown keys or limits that are zero, infinite or NaN.

Output is a plain text verdict, JSON, JUnit XML for CI, and an HTML report with a scheduling timeline, late starts, sample coverage and trace integrity. `kevgate diff` compares a new trace against a baseline. `kevgate run` builds rtbench with qcc, deploys it, captures on a target over ssh, converts the trace and checks it in one command. One real run on the VM is committed in `runs/`.

The repo also has rtbench, a small QNX 8.0 workload: a SCHED_FIFO control thread with a 1 ms period, a low priority logger sharing a mutex, and faults you can switch on. `hog` adds a higher priority CPU burner. `inversion` switches the mutex from PTHREAD_PRIO_INHERIT to PTHREAD_PRIO_NONE and adds a middle priority thread. `recovery` keeps the same middle priority thread but leaves the mutex on PTHREAD_PRIO_INHERIT.

Why QNX: QNX is a real-time OS used in industrial and automotive controllers, and its kernel tracing records thread states, priorities and mutex calls with cycle counter timestamps. That is what lets a host tool rebuild who ran, who was ready and who issued the matching unlock call.

Who it is for: an engineer who maintains the control software of an industrial controller or robot, where a periodic loop shares a mutex with a logging thread, and who wants a timing budget checked on every change instead of reading traces by hand. Example: a logging change makes the logger hold the mutex longer. Functional tests still pass, but the loop starts late. With a timing contract in a small TOML file, `kevgate diff` on a trace from before and after the change shows whether the budget still holds. This is an example only; no real equipment was tested.

### How I built it

- `target/rtbench.c` uses QNX APIs: `TraceEvent(_NTO_TRACE_INSERTSUSEREVENT, ...)` for cycle markers, `ThreadCtl(_NTO_TCTL_RUNMASK, ...)` to pin threads to one CPU, SCHED_FIFO priorities and the QNX mutex protocols. It builds with `qcc -Vgcc_ntox86_64`.
- `target/capture.sh` runs `tracelogger -w -s 4` on the target while rtbench runs and writes the `.kev` to `/dev/shmem`. This VM image doesn't include traceprinter, so the `.kev` file is converted on the host.
- `kevgate/parser.py` parses traceprinter output, including multi-line records, USREVENT payloads, and rebuilding 64 bit cycle counts from the 32 bit low word.
- `kevgate/metrics.py` replays the THREAD class events to know who was running when, and binds each user marker to the thread that was running on that CPU.
- The Python side uses only the standard library. GitHub Actions runs the unit tests, a host build of rtbench, and replays the committed traces: the clean traces must pass, the faulty ones must fail with the expected check, and an invalid input must exit 2.

Priority inheritance evidence, from the wide traces:

- `wide-inversion.txt`, mutex PTHREAD_PRIO_NONE: the holder ran at the target priority 40 in 0 of 34 blocks, and a lower priority thread other than the holder ran in 22 of 34 blocks.
- `wide-recovery.txt`, same interferer, mutex PTHREAD_PRIO_INHERIT: the holder ran at the target priority 40 in 46 of 46 blocks, and a lower priority thread other than the holder ran in 0 of 46 blocks.

Real results, printed by `python3 tools/summarize.py budgets/rtbench.toml traces/*.txt` (QNX SDP 8.0, x86_64 VirtualBox VM with one CPU, 2,000 cycles requested at a 1 ms period per trace). The last three traces use fast events and have no priorities, so they are INVALID with the current regression budget, which checks priority inversion. The `wide-` traces use `tracelogger -w`, which records priorities.

| Trace | Result | Wake p95 (us) | Wake p99 (us) | Cycle elapsed p99 (us) | Longest mutex blocked (us) | Late starts | Mutex waits | Inversion findings | Start lateness p50 (us) |
|---|---|---|---|---|---|---|---|---|---|
| `wide-clean.txt` | PASS | 45.1 | 103.1 | 162.4 | 0.0 | 870 | 0 | 0 | 944 |
| `wide-hog.txt` | FAIL | 446.5 | 490.6 | 172.0 | 0.0 | 29 | 0 | 0 | 388 |
| `wide-inversion.txt` | FAIL | 43.2 | 66.8 | 230.1 | 11383.2 | 821 | 34 | 22 | 945 |
| `wide-recovery.txt` | PASS | 46.5 | 125.4 | 215.9 | 129.1 | 351 | 46 | 0 | 260 |
| `clean.txt` | INVALID | 50.8 | 122.1 | 217.5 | 101.7 | 61 | 1 | 0 | 624 |
| `hog.txt` | INVALID | 418.4 | 447.9 | 156.7 | 0.0 | 984 | 0 | 0 | 993 |
| `inversion.txt` | INVALID | 44.6 | 90.9 | 512.8 | 1049.7 | 475 | 48 | 20 | 408 |

Development captures, repeated runs, 10 per mode (`traces/MATRIX.md`):

| Mode | Runs | PASS | FAIL | INVALID |
|---|---|---|---|---|
| clean | 10 | 10 | 0 | 0 |
| hog | 10 | 0 | 10 | 0 |
| inversion | 10 | 0 | 10 | 0 |
| recovery | 10 | 10 | 0 | 0 |

These are the same 40 captures as before, checked again with the current code. Clean passed 10 of 10, hog failed 10 of 10, inversion failed 10 of 10 and recovery passed 10 of 10. With the previous version inversion failed 9 of 10, because in one run the longest mutex block was 369 us, under the 400 us limit. That run has 16 blocks with a priority inversion in the thread states, so it now fails. The change from 9 of 10 to 10 of 10 is partly a change in the verdict rule: the budget now owns the verdict, with `priority_inversion_max_us = 50` and `unboosted_blocks_max = 0`. These 40 captures are the development set. After the p99 policy was frozen, 20 fresh captures were taken with `kevgate run`, five per mode: clean passed 5 of 5, hog failed 5 of 5, inversion failed 5 of 5 and recovery passed 5 of 5 under that budget. Before them, 21 attempts failed at the capture step and produced no trace. Three minutes after the fresh set, the timer experiment took nine more sleep-mode captures, and two of three clean runs and one of three recovery runs failed the frozen budget on `wake_latency_p99_us` only (268.1, 269.8 and 305.2 us against 250). The regression budget now checks `wake_latency_p95_us = 250` instead. That change was made after seeing those failures, so it fits the data seen so far. Every committed trace, including these failures and the results under both budgets, is in `traces/RESULTS.md`. The strict deadline profile attempt, 18 sleep-mode captures taken just before the timer experiment, gave the expected result in 15 of 18 under the old p99 budget and 17 of 18 under the current budget when rechecked with the regression budgets. The one miss under the current budget is `recovery-20261214T043021Z-5eed0b`, which fails `mutex_block_max_us` (537.4 us against 400). Counting the strict deadline runs, the frozen p99 budget gave the expected result in 11 of 14 clean and 11 of 14 recovery sleep-mode captures after the freeze. Across the four wide reference traces and every sleep-mode capture set, the current budget gives the expected result in 110 of 111 captures.

- New validation set after the p95 change: committed and pushed at `aabb62f`, run from a clean tree on the Windows host with `kevgate run`, five per mode, burn 2,000 us, all 20 attempts kept (`traces/validation-p95/VALIDATION-P95.md`). Clean passed 5 of 5, hog failed 5 of 5, inversion failed 5 of 5 and recovery passed 5 of 5. Checked again with the old p99 budget, one of these clean runs (wake p99 480.4 us) and one recovery run (350.9 us) would have failed. In the development set, the holder never ran at the target priority 40 in all 10 inversion runs, and ran at priority 40 in every block in all 10 recovery runs.

In `inversion.txt` the control thread blocked on the mutex 48 times, 24 of them for over 200 us and 20 for over the 400 us budget. All 48 blocks resolve to one mutex address, and in all 20 blocks over budget the thread that ran most was thread 4, the middle priority thread. In `wide-inversion.txt` kevgate reports 22 priority inversion blocks. The longest block, 11,383 us, is an inversion we did not seed: the holder (priority 10) was READY when the target blocked, and a `devb-eide` driver thread at priority 21 ran for about 10.4 ms while the holder did not run, before the holder ran and unlocked. The trace shows this order of events. It does not show why the driver thread was busy for that long.

Late starts: in `clean.txt` 61 of 2,000 cycles started at least one period late. In `wide-recovery.txt` in 348 of 351 late starts the scheduled thread at the intended release time was the priority 25 thread, and in `inversion.txt` 465 of 475. Late starts are reported but not limited by the regression budget. Response time, from the intended release to the cycle end: in `clean.txt` 93 of 2,000 cycles finished more than one period after the intended release, and 32 of those 93 started on time. The optional strict profile (`budgets/deadline.toml`) fails every committed trace and every repeated run, clean ones included (`traces/DEADLINE.md`).

### Challenges I ran into

- traceprinter prints only the low 32 bits of the cycle counter most of the time, so the parser rebuilds the full count. A small backwards step in the low word is not a rollover.
- Fast mode trace events do not carry thread priorities. I added wide event captures so the inversion check can compare priorities.
- On QNX the default mutex protocol uses priority inheritance, so the inversion fault has to switch to PTHREAD_PRIO_NONE on purpose. The recovery run shows the difference with numbers.
- In a VM the host can stall the guest for milliseconds at random, so maximum latency and jitter cannot tell a fault from noise. I set the budget on percentile wake latency (p99 at first, now p95), p99 cycle elapsed time and longest mutex block.
- QNX 8.0 returned "Not supported" when rtbench asked for a 100 us clock tick. That is QNX 8.0 behaviour: ClockPeriod() can only read the tick size in this release.
- Early versions could pass a trace that had nothing to measure. kevgate now fails closed with INVALID, and the rules had to tolerate ordinary trace edges such as a capture that stops mid cycle.

### Accomplishments that I'm proud of

- One command and one small TOML file turn a timing problem into a failing check that names the mutex, the thread that issued the unlock call and the thread that ran.
- The repeated runs show how often the same budget gives the expected result. One inversion run passed with an earlier version, because its longest mutex block was under the limit. It fails now, partly because the verdict rule changed: the budget owns the verdict.

### What I learned

How much the kernel already tells you. Ready, running and mutex states with cycle timestamps are enough to measure latency and see an inversion with only two markers added to the loop. I also learned how easy it is for a check to pass when it measured nothing, which is why the invalid result exists.

### What's next for kevgate

- Read `.kev` binary files directly so the host does not need traceprinter.
- Budgets per thread for several threads in one run.
- Support for traces from more than one CPU.
- Interrupt latency checks from interrupt events.

## Evidence of QNX use (point reviewers to files)

- `target/rtbench.c`: TraceEvent() user events, ThreadCtl run mask, QNX priorities, PTHREAD_PRIO_INHERIT vs PTHREAD_PRIO_NONE
- `target/Makefile`: qcc build
- `target/capture.sh`: tracelogger on the target
- `kevgate/parser.py`: parser for traceprinter output of QNX kernel event logs
- `kevgate/metrics.py`: QNX THREAD class state replay and mutex events
- `traces/`: real traceprinter output captured on QNX 8.0.0 (header shows TRACE_SYS_RELEASE 8.0.0 and the procnto-smp-instr kernel), plus `traces/MATRIX.md`

## Build and run instructions (QNX version, target, toolchain)

QNX SDP 8.0. Target: x86_64 VirtualBox VM from `mkqnximage --type=vbox --arch=x86_64 --cpu=1`. Toolchain: qcc with gcc_ntox86_64. Host tool: Python 3.12+, standard library only. Full steps are in the README.

## Codelab

https://github.com/ALENZACODES/kevgate/blob/main/docs/TUTORIAL.md

## Location

Toronto, Ontario, Canada
