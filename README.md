# kevgate

kevgate turns QNX OS 8.0 kernel event traces into timing tests that pass or fail.

You capture a trace with `tracelogger` while your real-time code runs, convert it with `traceprinter`, and give kevgate a small budget file. kevgate measures wake latency, cycle start lateness, cycle elapsed time and mutex blocked time for one thread from the kernel's own THREADY, THRUNNING and THMUTEX events, the SYNC_MUTEX_LOCK and SYNC_MUTEX_UNLOCK calls, and your TraceEvent() user markers. It checks them against the budget and exits 0 (PASS), 1 (FAIL) or 2 (INVALID TRACE or budget). When a thread is blocked on a mutex longer than the budget and another thread ran during the wait, kevgate names that thread, the mutex address and the thread that released the mutex.

Demo video (2:32, recorded on QNX 8.0): https://youtu.be/d8J1faTXNvc

## Status

| Part | State |
|---|---|
| Trace parser for traceprinter text | Done. Tested on real traceprinter 1.02 output from QNX 8.0 (`traces/`). |
| Metrics, budget checks, inversion findings, diff mode, fail closed checks | Done. 24 unit tests pass on Linux with Python 3.12. |
| Text, JSON, JUnit XML and HTML output | Done. The HTML report has a scheduling timeline, deadline misses, sample coverage and trace integrity. |
| `target/rtbench.c` workload with four modes | Built with `qcc -Vgcc_ntox86_64` from QNX SDP 8.0 and run on QNX 8.0 in a VirtualBox VM. |
| Real traces from QNX 8.0 | Captured, in `traces/`. How the budget was set is in `traces/CALIBRATION.md`. |
| `fixtures/synthetic-*.txt` | Made-up files in traceprinter format, used only by the unit tests. kevgate prints a note whenever it reads one. |

Results on the real traces, as printed by `python3 tools/summarize.py budgets/rtbench.toml traces/*.txt`. Each trace is 2,000 cycles at 1 kHz on a one CPU QNX 8.0 VM. The first three traces were captured with fast events (no priorities). The `wide-` traces were captured with `tracelogger -w`, which records thread priorities.

| Trace | Result | Wake p99 (us) | Cycle elapsed p99 (us) | Longest mutex blocked (us) | Late cycles | Mutex waits | Inversion findings | Start lateness p50 (us) |
|---|---|---|---|---|---|---|---|---|
| `clean.txt` | PASS | 122.1 | 217.5 | 101.0 | 61 | 1 | 0 | 624 |
| `hog.txt` | FAIL | 447.9 | 156.7 | 0.0 | 984 | 0 | 0 | 993 |
| `inversion.txt` | FAIL | 90.9 | 512.8 | 1049.2 | 475 | 48 | 20 | 408 |
| `wide-clean.txt` | PASS | 103.1 | 162.4 | 0.0 | 870 | 0 | 0 | 944 |
| `wide-hog.txt` | FAIL | 490.6 | 172.0 | 0.0 | 29 | 0 | 0 | 388 |
| `wide-inversion.txt` | FAIL | 66.8 | 230.1 | 11381.9 | 821 | 34 | 3 | 945 |
| `wide-recovery.txt` | PASS | 125.4 | 215.9 | 127.2 | 351 | 46 | 0 | 260 |

The budget in `budgets/rtbench.toml` was fixed before the wide traces were captured, and the wide results are listed as they came out. `wide-recovery.txt` is the same setup as the inversion fault, with the interferer still running, but the mutex keeps PTHREAD_PRIO_INHERIT. Its longest mutex blocked time is 127 us and it passes. In `wide-recovery.txt` the logger thread (tid 3) shows priority 40 in 92 of its thread events, which is the control thread's priority, so the trace shows the inheritance boost.

HTML reports are in `docs/`: `report-clean.html`, `report-hog.html`, `report-inversion.html`, `report-wide-inversion.html` and `report-wide-recovery.html`. Open them in any browser.

## How it works

```
QNX 8.0 target (VirtualBox VM)                          Host (Linux, macOS, Windows)
  rtbench  --TraceEvent() user events-->                  kevgate check run.txt --budget rtbench.toml
  tracelogger -w -s 4 -f run.kev  --.kev-->  traceprinter -->   PASS / FAIL / INVALID, HTML, JUnit XML
```

What kevgate measures for the target thread (process name and thread ID from the budget file):

- **Wake latency:** time from the kernel marking the thread READY to the thread RUNNING, for wakeups that are not mutex waits.
- **Cycle start lateness:** rtbench writes how late each cycle started, in microseconds, into d1 of marker 100. kevgate reads it and counts cycles whose start lateness is at least one period (late cycles).
- **Period jitter:** gap between consecutive cycle start markers minus the nominal period.
- **Cycle elapsed time:** cycle start (USREVENT 100) to cycle end (USREVENT 101) with the same cycle number in d0. This includes any time the thread spent blocked or preempted inside the cycle.
- **Mutex blocked time:** from THMUTEX until the holder calls SYNC_MUTEX_UNLOCK on the same mutex. The time from the unlock until the target runs again is reported separately as post unlock dispatch delay.
- **Cycle number gaps:** gaps in the cycle numbers of marker 100.
- **Priority inversion:** a mutex block over budget during which a thread other than the holder ran. With wide events, that thread must also have a lower priority than the target, and kevgate calls it a priority inversion. With fast events priorities are not recorded, so the result is a candidate.

Markers are counted only when the target thread is the one running on that CPU, so another thread's markers are ignored.

### Fail closed

kevgate gives no verdict, prints INVALID and exits 2 when it cannot trust the input: a trace with no events, a target process that is missing or matched by more than one live process, a target thread that does not appear, no cycle start markers from the target, no wake latency samples, cycle start and end markers that do not pair up, a trace that ends while the target is blocked on a mutex, a gap in the CONTROL BUFFER sequence numbers, more than one CPU, and a budget with unknown keys or no limits. An invalid trace is an error, not a failure, in the JUnit XML.

Timestamps are CPU cycles. kevgate rebuilds a 64 bit count from the 32 bit low word that traceprinter prints (CONTROL TIME events and rollover) and converts with TRACE_CYCLES_PER_SEC from the header. A small backwards step in the low word is not treated as a rollover.

## Quick start on the host

Needs Python 3.12 or newer. No packages to install.

```
python3 -m unittest discover -s tests -v
python3 -m kevgate check traces/clean.txt --budget budgets/rtbench.toml
python3 -m kevgate check traces/inversion.txt --budget budgets/rtbench.toml --html report.html --junit kevgate.xml
python3 -m kevgate diff traces/clean.txt traces/hog.txt --budget budgets/rtbench.toml
python3 -m kevgate threads traces/inversion.txt
```

If `traceprinter` from QNX SDP 8.0 is on your PATH (after sourcing `qnxsdp-env.sh`), you can pass the `.kev` file directly.

Exit codes: 0 all checks pass, 1 a budget is broken, 2 the trace or the budget is invalid.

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
scp root@192.168.56.101:/tmp/*.kev .
for %n in (clean hog inversion recovery) do traceprinter -f %n.kev > %n.txt
```

`capture.sh` runs `tracelogger -w -s 4 -f /tmp/<name>.kev` on the target while rtbench does 2,000 cycles at 1 kHz. It does not run traceprinter. traceprinter is a host tool in the SDP, so the `.kev` is converted on the host. Then:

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

Say a logging change makes the logger hold a mutex shared with a 1 kHz control loop for longer. Nothing crashes and functional tests pass, but the control loop starts late. A timing contract for that loop could look like this, with limits you choose for your own system:

```toml
[target]
process = "controller"
tid = 2

[budget]
period_us = 1000
wake_latency_p99_us = 250
elapsed_p99_us = 350
mutex_block_max_us = 400
```

Capture a trace before and after the logging change and run `kevgate diff before.txt after.txt --budget contract.toml`. This is an example of how the tool could be used. No real equipment was tested.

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

[budget]
period_us = 1000
wake_latency_p99_us = 250
elapsed_p99_us = 350
mutex_block_max_us = 400
# jitter_max_us is not used as a limit: the VM timer makes it noisy (see traces/CALIBRATION.md)
cycle_gaps_max = 0
```

Other keys: `wake_latency_max_us`, `elapsed_max_us`, `jitter_max_us`, `start_lateness_p99_us`, `late_cycles_max`. The old names `exec_p99_us`, `exec_max_us` and `missed_cycles_max` still work. Any check you leave out is skipped. `thread = "name"` can select a thread by name instead of `tid`, but only if the trace has PROCTHREAD_NAME events for it, and rtbench does not set thread names. These limits were calibrated on five clean runs in a VM (see `traces/CALIBRATION.md`), where host stalls make maximum values unusable. On real hardware, tighten them. To use kevgate on your own code, add the two TraceEvent() markers to your loop and point `process` and `tid` at your thread.

## Limits

- Fast mode traces do not carry thread priorities, so inversion results on them are candidates.
- Only one CPU traces are validated. A trace with more than one CPU is reported as INVALID.
- The parser has only seen traceprinter version 1.02 output from one kernel build.
- The committed traces come from a VM, so absolute numbers say little about real hardware. What the repo shows is that the same budget separates the clean runs from the seeded faults in these captures.
- The timing limits come from five clean runs, a small sample.
- Start lateness depends on the timer that wakes the loop. On this VM many cycles start late even in clean runs (see `traces/CALIBRATION.md`), so late cycles are reported but not used as a limit.

## Licence

MIT. Copyright 2026 John Khan, Toronto, Ontario.
