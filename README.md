# kevgate

kevgate turns QNX OS 8.0 kernel event traces into timing tests that pass or fail.

You capture a trace with `tracelogger` while your real-time code runs, convert it with `traceprinter`, and give kevgate a small budget file. kevgate measures wake latency, cycle start lateness, cycle elapsed time and mutex blocked time for one thread from the kernel's own THREADY, THRUNNING and THMUTEX events, the SYNC_MUTEX_LOCK and SYNC_MUTEX_UNLOCK calls, and your TraceEvent() user markers. It checks them against the budget and exits 0 (PASS), 1 (FAIL), 2 (INVALID TRACE) or 3 (CONFIG ERROR, a wrong budget file). The verdict comes only from the budget checks. When a thread is blocked on a mutex longer than the budget and another thread ran during the wait, kevgate names that thread, the mutex address and the thread that issued the matched unlock call.

Demo video: https://youtu.be/R21wlAxOmiY

## Status

**Changes since the video was recorded.** The demo was recorded against an earlier revision of kevgate. Since then the repository has grown to 116 passing unit tests, and there are four exit statuses: 0 PASS, 1 FAIL, 2 INVALID TRACE and 3 CONFIG ERROR for a wrong budget file. The demo reports p99 wake latency. The current regression budget checks p95 wake latency against 250 us instead, a change made after later captures failed the p99 check, and both budgets and their results are kept in `traces/RESULTS.md`. Mutex ownership is inferred from the matching unlock call. The repository also holds the later validation captures and the unsuccessful experiments.


| Part | State |
|---|---|
| Trace parser for traceprinter text | Done. Tested on real traceprinter 1.02 output from QNX 8.0 (`traces/`). |
| Metrics, budget checks, inversion findings, diff mode, fail closed checks | Done. 116 unit tests pass on Linux with Python 3.12 and 3.13. The runner tests use /bin/sh stand-ins and are skipped on native Windows Python. |
| Text, JSON, JUnit XML and HTML output | Done. The HTML report has a scheduling timeline, late starts, sample coverage and trace integrity. |
| `target/rtbench.c` workload with four modes | Built with `qcc -Vgcc_ntox86_64` from QNX SDP 8.0 and run on QNX 8.0 in a VirtualBox VM. |
| Real traces from QNX 8.0 | Captured, in `traces/`. How the budget was set is in `traces/CALIBRATION.md`. |
| `fixtures/synthetic-*.txt` | Made-up files in traceprinter format, used only by the unit tests. kevgate prints a note whenever it reads one. |

Results on the real traces, as printed by `python3 tools/summarize.py budgets/rtbench.toml traces/*.txt`. Each trace is 2,000 cycles requested at a 1 ms period on a one CPU QNX 8.0 VirtualBox VM. The four `wide-` traces are listed first. The last three traces were captured with fast events (no priorities). `budgets/rtbench.toml` now checks priority inversion and holder boost, which need priorities, so those three traces are INVALID with this budget. They can still be checked with a budget that has no priority keys. The `wide-` traces were captured with `tracelogger -w`, which records thread priorities.

| Trace | Result | Wake p95 (us) | Wake p99 (us) | Cycle elapsed p99 (us) | Longest mutex blocked (us) | Late starts | Mutex waits | Inversion findings | Start lateness p50 (us) |
|---|---|---|---|---|---|---|---|---|---|
| `wide-clean.txt` | PASS | 45.1 | 103.1 | 162.4 | 0.0 | 870 | 0 | 0 | 944 |
| `wide-hog.txt` | FAIL | 446.5 | 490.6 | 172.0 | 0.0 | 29 | 0 | 0 | 388 |
| `wide-inversion.txt` | FAIL | 43.2 | 66.8 | 230.1 | 11383.2 | 821 | 34 | 22 | 945 |
| `wide-recovery.txt` | PASS | 46.5 | 125.4 | 215.9 | 129.1 | 351 | 46 | 0 | 260 |
| `clean.txt` | INVALID | 50.8 | 122.1 | 217.5 | 101.7 | 61 | 1 | 0 | 624 |
| `hog.txt` | INVALID | 418.4 | 447.9 | 156.7 | 0.0 | 984 | 0 | 0 | 993 |
| `inversion.txt` | INVALID | 44.6 | 90.9 | 512.8 | 1049.7 | 475 | 48 | 20 | 408 |

Priority inheritance evidence, from the wide traces: in `wide-inversion.txt` (mutex PTHREAD_PRIO_NONE) the holder ran at the target priority 40 in 0 of 34 blocks, and a lower priority thread other than the holder ran in 22 of 34 blocks. In `wide-recovery.txt` (same interferer, mutex PTHREAD_PRIO_INHERIT) the holder ran at priority 40 in 46 of 46 blocks, and a lower priority thread other than the holder ran in 0 of 46 blocks. The longest mutex blocked time in `wide-recovery.txt` is 129 us and it passes.

Development captures: repeated runs, checked again with the current code (`traces/MATRIX.md`, JSON of every run in `traces/matrix/`):

| Mode | Runs | PASS | FAIL | INVALID |
|---|---|---|---|---|
| clean | 10 | 10 | 0 | 0 |
| hog | 10 | 0 | 10 | 0 |
| inversion | 10 | 0 | 10 | 0 |
| recovery | 10 | 10 | 0 | 0 |

These are the same 40 captures as before, checked again with the current code; the traces are committed gzipped in `traces/matrix/`. Clean passed 10 of 10, hog failed 10 of 10, inversion failed 10 of 10 and recovery passed 10 of 10. With the previous version inversion failed 9 of 10: in `r3_inversion_3` the longest mutex block was 369 us, under the 400 us limit, and that run passed. `r3_inversion_3` has 16 blocks with a priority inversion, the longest 267 us. The change from 9 of 10 to 10 of 10 is partly a change in the verdict rule: in the previous version any inversion finding failed the run, and now the budget owns the verdict and fails the run only through its own checks, `priority_inversion_max_us = 50` and `unboosted_blocks_max = 0`. These 40 captures are the development set, because the inversion rules were changed after they were taken. In all 10 inversion runs the holder never ran at the target priority 40. In all 10 recovery runs the holder ran at priority 40 in every block (32 to 49 blocks per run), and no block had an inversion. The interferer burn length can be changed with `rtbench -B`.

Every trace, in one place, is in `traces/RESULTS.md`. The short version:

- Fresh validation captures, taken with `kevgate run` after the p99 policy was frozen in commit 7bc6b9f, five per mode, burn 2,000 us (`traces/validation/VALIDATION.md`): clean passed 5 of 5, hog failed 5 of 5, inversion failed 5 of 5 and recovery passed 5 of 5 under that p99 budget.
- Before these, 21 attempts failed at the capture step because of a bug in `capture.sh` on a Windows checkout. They produced no trace and are kept.
- Three minutes later, the timer experiment took nine more sleep-mode captures with the same command, commit and budget. Two of the three clean runs and one of the three recovery runs FAILED the frozen p99 budget, on `wake_latency_p99_us` only (268.1, 269.8 and 305.2 us against 250). So across all sleep-mode captures after the freeze, the p99 budget gave the expected result in 6 of 8 clean and 7 of 8 recovery captures. The strict deadline profile attempt, taken just before the timer experiment with the same binary, commit and burn length, added six more sleep-mode captures each for clean and recovery (`traces/timer-experiment/deadline-profile-attempt/`). Counting all of them, the frozen p99 budget gave the expected result in 11 of 14 clean and 11 of 14 recovery sleep-mode captures after the freeze, not 5 of 5.
- The regression budget now checks `wake_latency_p95_us = 250` instead of p99. This change was made after seeing those three failures, using data that includes them, so it is a fit to the data seen so far. The old p99 results stay visible in `traces/RESULTS.md`, which rechecks every committed trace under both budgets.
- The strict deadline runs, rechecked with the regression budgets, gave the expected result in 15 of 18 under the old p99 budget and 17 of 18 under the current budget. The one miss under the current budget is `recovery-20261214T043021Z-5eed0b`, which fails `mutex_block_max_us` (537.4 us against 400). Counting the four wide reference traces and every sleep-mode capture set, the current budget gives the expected result in 110 of 111 captures; this one recovery capture is the exception.
- New validation set after the p95 change: committed and pushed at `aabb62f`, run from a clean tree on the Windows host with `kevgate run`, five per mode, burn 2,000 us, all 20 attempts kept (`traces/validation-p95/VALIDATION-P95.md`). Clean passed 5 of 5, hog failed 5 of 5, inversion failed 5 of 5 and recovery passed 5 of 5. Checked again with the old p99 budget, one of these clean runs (wake p99 480.4 us) and one recovery run (350.9 us) would have failed.

A periodic timer mode (`rtbench -T timer`) was tried on the VM. It spaced clean cycles more evenly, but the loop drifted behind its grid and the inversion and recovery captures were incomplete, so it is not the default (`traces/timer-experiment/TIMER.md`).

HTML reports are in `docs/`. `report-wide-clean.html`, `report-wide-hog.html`, `report-wide-inversion.html` and `report-wide-recovery.html` use `budgets/rtbench.toml`. `report-clean.html`, `report-hog.html` and `report-inversion.html` are the fast event traces, which are INVALID with `budgets/rtbench.toml`, so they are rendered with `budgets/example-controller.toml` (no priority keys) and show PASS, FAIL and FAIL. Open them in any browser.

## How it works

```
QNX 8.0 target (VirtualBox VM)                          Host (Linux or Windows; CI runs on Linux)
  rtbench  --TraceEvent() user events-->                  kevgate check run.txt --budget rtbench.toml
  tracelogger -w -s 4 -f run.kev  --.kev-->  traceprinter -->   PASS / FAIL / INVALID, HTML, JUnit XML
```

What kevgate measures for the target thread (process name and thread ID from the budget file):

- **Wake latency:** time from the kernel marking the thread READY to the thread RUNNING, for wakeups that are not mutex waits.
- **Cycle start lateness:** rtbench writes how late each cycle started, in microseconds, into d1 of marker 100. kevgate reads it and counts cycles whose start lateness is at least one period (late starts).
- **Period jitter:** gap between consecutive cycle start markers minus the nominal period.
- **Cycle elapsed time:** cycle start (USREVENT 100) to cycle end (USREVENT 101) with the same cycle number in d0. This includes any time the thread spent blocked or preempted inside the cycle.
- **Mutex blocked time:** from THMUTEX until the target becomes READY again. The time from the unlock until the target runs again is reported separately as post unlock dispatch delay.
- **Cycle number gaps:** gaps in the cycle numbers of marker 100.
- **Priority inversion:** with wide events, kevgate provides priority-aware evidence of a possible priority inversion from the thread states. For each mutex block it adds up `inversion_us`: the time a thread ran while the holder was READY (ready or running, but not holding the CPU) and the thread's priority was strictly between the holder's priority and the target's priority. The holder priority is the one in force at that moment, so a holder boosted by priority inheritance is compared at its boosted priority. The idle thread is never counted. A block with `inversion_us` above zero is a priority inversion finding, whatever the length of the block. With fast events priorities are not recorded, so a block over the mutex limit during which another thread ran is a candidate. The logger issued the matched unlock call; ownership is inferred.
- **Response time:** from the intended release of a cycle (the cycle start marker minus the start lateness in d1) to the cycle end marker. Reported as p99 and max, with the number of cycles that finished more than one period after the intended release. A cycle can start on time and still finish late.

Markers are counted only when the target thread is the one running on that CPU, so another thread's markers are ignored.

### Fail closed

kevgate gives no verdict, prints INVALID and exits 2 when it cannot trust the input. It rejects the implemented categories of invalid input: a trace with no events, lines that could not be parsed (including indented lines that are not traceprinter continuation lines), timestamps that go backwards, a target process that is missing or matched by more than one live process, a target thread that does not appear, no cycle start markers from the target, no wake latency samples, fewer complete cycles than `expected_cycles` or `cycles_min`, fewer wake samples than `min_wake_samples`, duplicate, missing, decreasing or malformed cycle sequence numbers, cycle start and end markers that do not pair up inside the trace, a mutex wait that cannot be matched to a mutex address and unlock call, a matched unlock that happened after the target was READY, overlapping or nested cycle markers, a THREAD event with a missing or damaged pid or tid, a header that declares zero CPUs, a gap in the CONTROL BUFFER sequence numbers, more than one CPU (from the header or from the events), a missing d1 lateness value when lateness checks are on, a budget with unknown keys, no limits that produce a verdict, or limits that are zero, negative, infinite, NaN or boolean. A budget value of the wrong type (a fractional count, `tid = 2.5`, `cycle_start = "100"`, `process = 5`) or a missing `[events] lateness_in_d1` is a config error: kevgate prints CONFIG ERROR and exits 3. An invalid trace is an error, not a failure, in the JUnit XML, and `--json` prints an INVALID object.

Ordinary trace edges are tolerated: an end marker before the first start and a start after the last end. A mutex wait still open at the last event is noted, but it gives INVALID when the budget limits mutex blocking, priority inversion or unboosted blocks, unless the open wait has already lasted longer than `mutex_block_max_us`, in which case the mutex check fails. A truncated capture is still caught by `expected_cycles`.

Timestamps are CPU cycles. kevgate rebuilds a 64 bit count from the 32 bit low word that traceprinter prints (CONTROL TIME events and rollover) and converts with TRACE_CYCLES_PER_SEC from the header. A small backwards step in the low word is not treated as a rollover.

## Quick start on the host

Needs Python 3.12 or newer. No packages to install. On Windows use `py` instead of `python3`. The codelab is `docs/TUTORIAL.md`.

```
python3 -m unittest discover -s tests -b
python3 -m kevgate check traces/wide-clean.txt --budget budgets/rtbench.toml
python3 -m kevgate check traces/wide-inversion.txt --budget budgets/rtbench.toml --html report.html --junit kevgate.xml
python3 -m kevgate diff traces/wide-clean.txt traces/wide-hog.txt --budget budgets/rtbench.toml
python3 -m kevgate threads traces/inversion.txt
python3 -m kevgate run --target root@192.168.56.101 --fault inversion --budget budgets/rtbench.toml --out runs
```

`kevgate run` builds rtbench with qcc (source `qnxsdp-env` first, or pass `--binary` with a built rtbench), checks that the target answers and has tracelogger, copies rtbench and `capture.sh` to a directory of its own for each run on the target (`<remote dir>/kevgate-<run id>`), captures into `/dev/shmem` (or `--remote-out`), fetches the `.kev`, converts it with `traceprinter -f ... -o ...`, and writes text, JSON, JUnit XML, HTML and a `manifest.json` with sha256 hashes, the run ID, the git commit and the cleanup result into `runs/<fault>-<run id>/`. Each step has a timeout (`--timeout`, default 120 s). Extra ssh options go in repeated `--ssh-opt` arguments, for example `--ssh-opt IdentityFile=C:/Users/you/.ssh/key`. It returns the exit code of the check. One real run on the VM is committed in `runs/` (the `.kev` and `.txt` are gzipped there).

If `traceprinter` from QNX SDP 8.0 is on your PATH (after sourcing `qnxsdp-env.sh`), you can pass the `.kev` file directly.

Exit codes: 0 all checks pass, 1 a budget is broken, 2 the trace or the budget is invalid, 3 the budget file has a config error.

CI (`.github/workflows/ci.yml`) runs the unit tests and replays the committed traces on every push. It does not run QNX.

## Build and run on QNX 8.0

- QNX version: QNX SDP 8.0, kernel `procnto-smp-instr`
- Target used for the committed traces: x86_64 VirtualBox VM (7.2.22) made with `mkqnximage --type=vbox --arch=x86_64 --cpu=1`, host Windows 11. Other targets have not been tried.
- Toolchain: `qcc -Vgcc_ntox86_64`

Windows host, from a command prompt:

```
call C:\Users\you\qnx800\qnxsdp-env.bat
cd target && qcc -Vgcc_ntox86_64 -O2 -Wall -Wextra -o rtbench rtbench.c
mkqnximage --type=vbox --arch=x86_64 --cpu=1 --hostname=kevgate --ip=192.168.56.101 --ssh-ident=%USERPROFILE%\.ssh\id_ed25519.pub --build --run
scp rtbench capture.sh root@192.168.56.101:/tmp/
ssh root@192.168.56.101 "cd /tmp && ./capture.sh none && ./capture.sh hog && ./capture.sh inversion && ./capture.sh recovery"
scp root@192.168.56.101:/dev/shmem/*.kev .
for %n in (clean hog inversion recovery) do traceprinter -f %n.kev -o %n.txt
```

`capture.sh FAULT [NAME] [BURN_US] [OUTDIR] [TIMER]` runs `tracelogger -w -s 4` on the target while rtbench does 2,000 cycles requested at a 1 ms period and writes the `.kev` to `/dev/shmem`. It does not run traceprinter. This VM image doesn't include traceprinter, so the `.kev` is converted on the host. Then:

```
python3 -m kevgate check clean.txt --budget budgets/rtbench.toml
```

Tip: with the VirtualBox virtio network card, OpenSSH from Windows can fail with "Corrupted MAC on input". Adding `-o Ciphers=aes128-ctr -o MACs=hmac-sha2-256` to ssh and scp worked.

rtbench modes:

- `-f none`: control thread at SCHED_FIFO 40 shares a PTHREAD_PRIO_INHERIT mutex with a logger at priority 10.
- `-f hog`: a thread at priority 41 burns 400 us every 5 ms, so wake latency jumps.
- `-f inversion`: the mutex switches to PTHREAD_PRIO_NONE. The moment the logger takes the lock it wakes a thread at priority 25, which burns 2 ms and preempts the logger, so the control thread can wait behind a lower priority thread.
- `-f recovery`: the same threads as inversion, but the mutex keeps PTHREAD_PRIO_INHERIT.

rtbench stops if a thread does not get the SCHED_FIFO priority it asked for, and rejects bad arguments. rtbench prints its own measured start lateness at the end. kevgate does not read that line.

## A use case

The user is an engineer who maintains the control software of an industrial controller or robot, where a periodic loop shares a mutex with a logging thread. QNX fits this because it is a real-time OS used in industrial and automotive controllers, and its kernel tracing records thread states, priorities and mutex calls with cycle counter timestamps. That lets a host tool rebuild who ran and who waited without adding code to the kernel.

Say a logging change makes the logger hold a mutex shared with a 1 kHz control loop for longer. Nothing crashes and functional tests pass, but the control loop starts late. A timing contract for that loop could look like this, with limits you choose for your own system:

```toml
[target]
process = "rtbench"      # your process name
tid = 2              # your loop thread

[events]
cycle_start = 100
cycle_end = 101
lateness_in_d1 = true   # true only if your loop writes its start lateness in us into d1

[budget]
period_us = 1000
wake_latency_p95_us = 250
elapsed_p99_us = 350
mutex_block_max_us = 400
```

Capture a trace before and after the logging change and run `kevgate diff before.txt after.txt --budget contract.toml`. This is an example of how the tool could be used. No real equipment was tested. The budget is committed as `budgets/example-controller.toml`, and `python3 -m kevgate check traces/wide-clean.txt --budget budgets/example-controller.toml` gives PASS. A thread without cycle markers can be checked for wake latency and mutex blocks with a budget that has no cycle keys, see `budgets/system-thread.toml`.

## Where the QNX-specific parts are

- `kevgate/parser.py`: parser for traceprinter output of QNX `.kev` kernel event logs, and direct `.kev` loading through traceprinter.
- `kevgate/metrics.py`: uses QNX THREAD class states (THREADY, THRUNNING, THMUTEX), SYNC_MUTEX_LOCK and SYNC_MUTEX_UNLOCK calls, thread priorities from wide events, and USREVENT records.
- `target/rtbench.c`: `TraceEvent(_NTO_TRACE_INSERTSUSEREVENT, ...)`, `ThreadCtl(_NTO_TCTL_RUNMASK, ...)`, QNX priority ranges, mutex protocols.
- `target/Makefile`: qcc build. Only the x86_64 build was used.
- `target/capture.sh`: runs tracelogger on the target.

## Budget file

```toml
[target]
process = "rtbench"
tid = 2              # the periodic control thread
lock_holder_tid = 3  # the low priority logger that shares the mutex

[events]
cycle_start = 100    # USREVENT id emitted at the top of each cycle, d0 = cycle number
cycle_end = 101      # USREVENT id emitted when the cycle work is done
lateness_in_d1 = true

[budget]
period_us = 1000
wake_latency_p95_us = 250
elapsed_p99_us = 350
mutex_block_max_us = 400
expected_cycles = 2000
min_wake_samples = 500
priority_inversion_max_us = 50
unboosted_blocks_max = 0
# jitter_max_us is not used as a limit: the VM timer makes it noisy (see traces/CALIBRATION.md)
cycle_gaps_max = 0
```

Other keys: `wake_latency_p99_us`, `expected_cycles`, `cycles_min`, `min_wake_samples`, `priority_inversion_max_us`, `unboosted_blocks_max`, `deadline_us`, `deadline_misses_max`, `completion_misses_max`, `response_p99_us`, `response_max_us`, `wake_latency_max_us`, `elapsed_max_us`, `jitter_max_us`, `start_lateness_p99_us`, `late_cycles_max`. The old names `exec_p99_us`, `exec_max_us` and `missed_cycles_max` still work. Any check you leave out is skipped. `thread = "name"` can select a thread by name instead of `tid`, but only if the trace has PROCTHREAD_NAME events for it, and rtbench does not set thread names. Count limits such as `cycle_gaps_max = 0` may be zero. These limits were calibrated on the clean runs in a VM (see `traces/CALIBRATION.md`), where host stalls make maximum values unusable. On real hardware, tighten them. To use kevgate on your own code, add the two TraceEvent() markers to your loop and point `process` and `tid` at your thread.

## Limits

- Fast mode traces do not carry thread priorities, so inversion results on them are candidates. With a budget that checks priority inversion or holder boost they are INVALID.
- The repeated runs are from one VM on one host. The runner tests are skipped on native Windows Python.
- Mutex matching by process ID and address covers process-private mutexes only. A process-shared mutex can have the same address in different processes, and kevgate does not try to match those.
- If the thread that issued the matching unlock call belongs to another process, the wait stays unmatched and the trace is INVALID when a mutex or inversion check needs it.
- Only one CPU traces are validated. A trace with more than one CPU is reported as INVALID.
- The parser has only seen traceprinter version 1.02 output from one kernel build.
- The committed traces come from a VM, so absolute numbers say little about real hardware. In the repeated runs the same budget passed 10 of 10 clean runs and 10 of 10 recovery runs, and failed 10 of 10 hog runs and 10 of 10 inversion runs.
- The timing limits come from a small set of clean runs on one VM.
- The wake latency check uses p95, which ignores the slowest 5 percent of wakeups. The mutex blocked time limit is a maximum, so one long block fails the run even though host stalls can cause long blocks in a VM.
- An unfinished measurement cannot pass. A mutex wait still open at the end of the trace, a cycle with no end marker, or a target that became READY and had not run again when the trace ended, gives INVALID when a check that depends on it cannot be decided yet, and FAIL when what has been measured already breaks the limit. For a percentile limit, the unfinished samples count as lower bounds: the check fails if the percentile is already over the limit, passes if no amount of growth can push it over, and is INVALID otherwise. A cycle with no end marker that has not reached the completion deadline yet is INVALID when the budget limits completion misses.
- Start lateness depends on the timer that wakes the loop. On this VM many cycles start late even in clean runs (see `traces/CALIBRATION.md`), so late starts are reported but not used as a limit.

## Deadline profile

`budgets/deadline.toml` is a separate deadline-focused profile. It keeps the earlier `wake_latency_p99_us = 250`, has no priority inversion or holder boost checks, and adds `deadline_us = 1000`, `deadline_misses_max = 0` and `completion_misses_max = 0`. It is optional. The regression budget `budgets/rtbench.toml` does not limit late starts. On this VM many cycles start late even in clean runs, so the strict profile fails clean runs too. The strict profile results, including every failure, are in `traces/DEADLINE.md`: all 7 committed traces and all 40 repeated runs fail it.

## Licence

MIT. Copyright 2026 John K, Toronto, Ontario.

