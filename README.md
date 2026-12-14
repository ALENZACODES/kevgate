# kevgate

kevgate turns QNX OS 8.0 kernel event traces into timing tests that pass or fail a build.

You capture a trace with `tracelogger` while your real-time code runs, convert it with `traceprinter`, and give kevgate a small budget file: wake-up latency, period jitter, cycle execution time, mutex wait time and missed cycles. kevgate measures each one from the kernel's own THREADY, THRUNNING and THMUTEX events and your TraceEvent() user markers, checks them against the budget, and exits 0 or 1. When a critical thread waits on a mutex too long while some other thread uses the CPU, kevgate names that thread as a priority inversion candidate.

Demo video (2:32, recorded on QNX 8.0): https://youtu.be/d8J1faTXNvc

The point: a timing regression should break CI the same way a failing unit test does, instead of showing up weeks later as a field bug.

## Status

| Part | State |
|---|---|
| Trace parser for traceprinter text | Done. Tested on lines from the QNX SDP 8.0 guide and on real traces from QNX 8.0 (`traces/`). |
| Metrics, budget checks, inversion detector, diff mode | Done. 12 unit tests pass on Linux and Windows with Python 3.12+. |
| Text, JSON, JUnit XML and HTML output | Done. |
| `target/rtbench.c` workload with three modes | Built with `qcc -Vgcc_ntox86_64` from QNX SDP 8.0 and run on QNX 8.0 in a VirtualBox VM. |
| Real traces from QNX 8.0 | Captured, in `traces/`. Details and the calibration runs are in `traces/CALIBRATION.md`. |
| `fixtures/synthetic-*.txt` | Made-up files in traceprinter format, used only by the unit tests. kevgate prints a note whenever it reads one. |

Results on the real traces (one CPU QNX 8.0 VM, 2,000 cycles at 1 kHz):

| Trace | Verdict | Why |
|---|---|---|
| `traces/clean.txt` | PASS | wake latency p99 122 us (limit 250), cycle time p99 218 us (limit 350), longest mutex wait 103 us (limit 400) |
| `traces/hog.txt` | FAIL | wake latency p99 448 us, limit 250 |
| `traces/inversion.txt` | FAIL | longest mutex wait 1050 us (limit 400), cycle time p99 513 us (limit 350), 24 priority inversion candidates, all naming thread 4 |

HTML reports for the three real traces are in `docs/` (`report-clean.html`, `report-hog.html`, `report-inversion.html`). Open them in any browser.

## How it works

```
QNX 8.0 target (VM or Raspberry Pi 5)                   Host (Linux, macOS, Windows)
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
python3 -m kevgate check traces/clean.txt --budget budgets/rtbench.toml
python3 -m kevgate check traces/inversion.txt --budget budgets/rtbench.toml --html report.html --junit kevgate.xml
python3 -m kevgate diff traces/clean.txt traces/hog.txt --budget budgets/rtbench.toml
python3 -m kevgate threads traces/inversion.txt
```

If `traceprinter` from QNX SDP 8.0 is on your PATH (after sourcing `qnxsdp-env.sh`), you can pass the `.kev` file directly.

Exit codes: 0 all checks pass, 1 a budget is broken, 2 the input could not be read.

## Build and run on QNX 8.0

- QNX version: QNX SDP 8.0 (QNX Everywhere, free non-commercial licence), kernel `procnto-smp-instr`
- Target used for the committed traces: x86_64 VirtualBox VM (7.2.22) made with `mkqnximage --type=vbox --arch=x86_64 --cpu=1`, host Windows 11. QEMU on an Ubuntu host and a Raspberry Pi 5 (`make VARIANT=aarch64le`) are the other documented targets and use the same steps.
- Toolchain: `qcc -Vgcc_ntox86_64` (gcc 12.2.0)

Windows host, from a command prompt:

```
call C:\Users\you\qnx800\qnxsdp-env.bat
cd target && qcc -Vgcc_ntox86_64 -O2 -Wall -Wextra -o rtbench rtbench.c
mkqnximage --type=vbox --arch=x86_64 --cpu=1 --hostname=kevgate --ip=192.168.56.101 --ssh-ident=%USERPROFILE%\.ssh\id_ed25519.pub --build --run
scp rtbench capture.sh root@192.168.56.101:/tmp/
ssh root@192.168.56.101 "cd /tmp && ./capture.sh none && ./capture.sh hog && ./capture.sh inversion"
scp root@192.168.56.101:/tmp/*.kev .
for %n in (clean hog inversion) do traceprinter -f %n.kev > %n.txt
```

On Linux, `source ~/qnx800/qnxsdp-env.sh` and the same commands (use `--type=qemu` on Ubuntu). `capture.sh` runs `tracelogger -s 4 -f /tmp/<name>.kev` while rtbench does 2,000 cycles at 1 kHz. `traceprinter` is a host tool in the SDP, so the `.kev` is converted on the host. Then:

```
python3 -m kevgate check clean.txt --budget budgets/rtbench.toml
```

Tip: with the VirtualBox virtio network card, OpenSSH from Windows can fail with "Corrupted MAC on input". Adding `-o Ciphers=aes128-ctr -o MACs=hmac-sha2-256` to ssh and scp worked.

rtbench modes:

- `-f none`: control thread at SCHED_FIFO 40 shares a PTHREAD_PRIO_INHERIT mutex with a logger at priority 10.
- `-f hog`: a thread at priority 41 burns 400 us every 5 ms, so wake latency jumps.
- `-f inversion`: the mutex switches to PTHREAD_PRIO_NONE. The moment the logger takes the lock it wakes a thread at priority 25, which burns 2 ms and preempts the logger, so the control thread waits behind a lower priority thread. On QNX the default mutex protocol uses priority inheritance, which is why the clean run does not show this.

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
wake_latency_p99_us = 250
exec_p99_us = 350
mutex_block_max_us = 400
jitter_max_us = 15000
missed_cycles_max = 0
```

Other keys: `wake_latency_max_us`, `exec_max_us`, `jitter_max_us`. Any check you leave out is skipped. These limits were calibrated on five clean runs in a VM (see `traces/CALIBRATION.md`), where host stalls make maximum values unusable. On real hardware, tighten them. To use kevgate on your own code, add the two TraceEvent() markers to your loop and point `process` and `tid` at your thread.

## Limits

- Inversion detection is a heuristic based on who ran during the wait. Fast mode traces do not carry thread priorities, so kevgate does not claim a definite inversion, only a candidate with the evidence.
- Multi-CPU traces are parsed, but the inversion evidence is clearest with the workload pinned to one CPU.
- The parser is tested on the documented traceprinter format and on real QNX 8.0.0 output. It has only seen traceprinter version 1.02 output from one kernel build.
- The committed traces come from a VM, so absolute numbers say little about real hardware. What the repo shows is that the same budget separates clean runs from seeded faults.
- The timing limits come from five clean runs, a small sample.

## Licence

MIT. Copyright 2026 John Khan, Toronto, Ontario.
