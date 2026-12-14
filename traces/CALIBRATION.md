# Real traces and how the budget was set

All traces here were captured on QNX SDP 8.0 (kernel `procnto-smp-instr`, version string 2026/10/30) running as a one CPU VirtualBox 7.2.22 VM on a Windows 11 host (Intel i9-12900K). The image came from `mkqnximage --type=vbox --arch=x86_64 --cpu=1`. `rtbench` was built with `qcc -Vgcc_ntox86_64` and converted on the host with `traceprinter` from the SDP.

Two capture sets:

- `clean.txt`, `hog.txt`, `inversion.txt`: captured with `tracelogger -s 4` (fast events, no thread priorities).
- `wide-clean.txt`, `wide-hog.txt`, `wide-inversion.txt`, `wide-recovery.txt`: captured later with `tracelogger -w -s 4` (wide events, thread priorities recorded), with the updated rtbench. `wide-recovery.txt` uses the new recovery mode.

Each trace is 2,000 cycles requested at a 1 ms period, about 4 s of kernel events.

Priority inheritance evidence, from the wide traces (printed by `kevgate check`):

- `wide-inversion.txt`, mutex PTHREAD_PRIO_NONE: the holder ran at the target priority 40 in 0 of 34 blocks, and a lower priority thread other than the holder ran in 22 of 34 blocks.
- `wide-recovery.txt`, same interferer, mutex PTHREAD_PRIO_INHERIT: the holder ran at the target priority 40 in 46 of 46 blocks, and a lower priority thread other than the holder ran in 0 of 46 blocks.

Repeated runs, development set, see `MATRIX.md` (the budget has changed since: see `RESULTS.md`):

| Mode | Runs | PASS | FAIL | INVALID |
|---|---|---|---|---|
| clean | 10 | 10 | 0 | 0 |
| hog | 10 | 0 | 10 | 0 |
| inversion | 10 | 0 | 10 | 0 |
| recovery | 10 | 10 | 0 | 0 |

These are the same 40 captures, checked again with the current code. Clean passed 10 of 10, hog failed 10 of 10, inversion failed 10 of 10 and recovery passed 10 of 10. With the previous version inversion failed 9 of 10: in `r3_inversion_3` the longest mutex block was 369 us, under the 400 us limit. That run has 16 blocks with a priority inversion in the thread states, the longest 267 us, so it now fails on `priority_inversion_max_us = 50` and `unboosted_blocks_max = 0`. The change from 9 of 10 to 10 of 10 is partly a change in the verdict rule: the budget now owns the verdict. These 40 captures are the development set. The fresh validation set is in `validation/VALIDATION.md`.

Holder boost across the repeated runs: in all 10 inversion runs the holder ran at the target priority 40 in 0 of the blocks (31 to 54 blocks per run). In all 10 recovery runs the holder ran at priority 40 in every block (32 to 49 blocks per run). Priority inversion blocks (inversion_us above zero): 15 to 47 per inversion run, 0 in every recovery run, and 0 in every clean and hog run.

The table below is printed by `python3 tools/summarize.py budgets/rtbench.toml traces/clean.txt traces/hog.txt traces/inversion.txt traces/wide-clean.txt traces/wide-hog.txt traces/wide-inversion.txt traces/wide-recovery.txt`, so every number comes from kevgate's own output. The three fast event traces are INVALID because the current budget checks priority inversion, and fast events do not record priorities. When they were first captured, before those checks existed, they gave PASS, FAIL and FAIL.

| Trace | Result | Wake p95 (us) | Wake p99 (us) | Cycle elapsed p99 (us) | Longest mutex blocked (us) | Late starts | Mutex waits | Inversion findings | Start lateness p50 (us) |
|---|---|---|---|---|---|---|---|---|---|
| `clean.txt` | INVALID | 50.8 | 122.1 | 217.5 | 101.7 | 61 | 1 | 0 | 624 |
| `hog.txt` | INVALID | 418.4 | 447.9 | 156.7 | 0.0 | 984 | 0 | 0 | 993 |
| `inversion.txt` | INVALID | 44.6 | 90.9 | 512.8 | 1049.7 | 475 | 48 | 20 | 408 |
| `wide-clean.txt` | PASS | 45.1 | 103.1 | 162.4 | 0.0 | 870 | 0 | 0 | 944 |
| `wide-hog.txt` | FAIL | 446.5 | 490.6 | 172.0 | 0.0 | 29 | 0 | 0 | 388 |
| `wide-inversion.txt` | FAIL | 43.2 | 66.8 | 230.1 | 11383.2 | 821 | 34 | 22 | 945 |
| `wide-recovery.txt` | PASS | 46.5 | 125.4 | 215.9 | 129.1 | 351 | 46 | 0 | 260 |

## Earlier calibration runs (fast events)

These five clean runs and the two faulty runs were measured with the first version of kevgate, before mutex blocked time was split from the delay after the unlock. The longest mutex wait column there is measured from THMUTEX to the next THRUNNING, so it is a little larger than the mutex blocked time above (102.5 us against 101.7 us for clean 1, which now ends the blocked interval at the READY transition).

| Run | wake p99 (us) | wake max (us) | cycle elapsed p99 (us) | longest mutex wait (us) | jitter max (us) |
|---|---|---|---|---|---|
| clean 1 (committed as clean.txt) | 122.1 | 346.8 | 217.5 | 102.5 | 4102 |
| clean 2 | 109.0 | 1069.2 | 192.2 | 2.3 | 3581 |
| clean 3 | 116.5 | 1908.4 | 213.1 | 2.8 | 2627 |
| clean 4 | 48.3 | 113.2 | 140.0 | 0 | 6622 |
| clean 5 | 132.7 | 198.1 | 187.0 | 0 | 1116 |
| hog | 447.9 | 739.5 | 156.7 | 0 | 2635 |
| inversion | 88.6 | 333.0 | 512.8 | 1050.0 | 2147 |

What this says about the limits in `budgets/rtbench.toml`:

- Maximum wake latency, maximum jitter and maximum cycle time are not usable as limits in this VM. Clean runs reach 1.9 ms wake latency and 6.6 ms jitter because the host stalls the VM at random, so a clean run can exceed a faulty one on those numbers. The budget does not use them.
- Wake latency p99 separated the `hog` fault (448 us) from all five clean runs (48 to 133 us), and the limit was 250 us. Later fresh captures showed that p99 can cross 250 us in clean and recovery runs (see `RESULTS.md`), so the current budget checks wake latency p95 against 250 us instead.
- Cycle elapsed time p99 and the longest mutex wait separate the `inversion` fault (513 us and 1050 us) from the clean runs (at most 218 us and 103 us). The limits are 350 us and 400 us.
- When these limits were set, all five clean runs passed the budget of that time. The two faulty runs fail. Five clean runs is a small sample, so on other hardware treat these limits as a starting point and recalibrate with your own clean runs.

## Start lateness

rtbench writes how late each cycle started into d1 of marker 100, and kevgate reads d1 as a signed number. In `clean.txt`, 61 of the 2,000 cycles started at least one full period (1 ms) late, and the median start lateness is 624 us. The cycle numbers have no gaps, so no cycle was skipped, but "no gaps" does not mean the loop kept its deadlines.

Two observations may help explain the late starts.

1. The loop, which requests a 1 ms period, wakes on the system tick, which defaults to 1 ms. rtbench tried to change the tick to 100 us with `ClockPeriod()`, and QNX 8.0 returned "Not supported". This is QNX 8.0 behaviour, not something caused by the VM: in QNX 8.0 `ClockPeriod()` can only read the tick size, and changing it at run time is no longer supported (QNX SDP 8.0 migration guide, "Changing the clock period"). The tick size is set at boot with the `procnto -C` option. In `clean.txt` the scheduled thread at the intended release time was the idle thread in 53 of the 61 late starts.
2. In the runs with the priority 25 interferer, that thread was often the scheduled thread at the intended release time: 348 of 351 late starts in `wide-recovery.txt` and 465 of 475 in `inversion.txt`. In `wide-recovery.txt`, the trace has 0.06 interrupt event records per ms of CPU time while the priority 25 thread ran, against 0.83 per ms while the idle thread ran. This is a count of records in the trace, not a measurement of interrupt delivery delay, and the reason for the difference was not established. kevgate prints the scheduled thread at the intended release time of each late start as a platform note.

Late starts are reported but not limited by `budgets/rtbench.toml`. `budgets/deadline.toml` adds an optional strict check (`deadline_us = 1000`).

## Priority inversion evidence

In `inversion.txt` the control thread blocked on a mutex 48 times. 24 of those blocks lasted over 200 us, and 20 lasted over the 400 us budget. All 48 resolve to one mutex address, 0x0000004c2ef3a050, and in all 48 the thread that issued the matched unlock call was thread 3 of rtbench, the logger. In all 20 blocks over budget the thread that ran most during the block was thread 4 of rtbench, the middle priority thread. This trace was captured with fast events, which do not record priorities, so these 20 are candidates.

In `wide-inversion.txt` priorities are recorded. The control thread is priority 40, the logger 10 and the interferer 25. kevgate reports 22 priority inversion blocks there, from 1.3 us to 10,462 us of inversion time. Most involve thread 4, the seeded interferer.

The longest block, 11,383 us, is an inversion that we did not seed. What the trace shows: the target blocked on the mutex, and the holder (thread 3, priority 10) was READY at that point, because its last state change before the block was THREADY. For about 10.4 ms a `devb-eide` driver thread at priority 21 ran, while the holder did not run. The holder then ran at priority 10 and unlocked. So a thread with holder priority < 21 < target priority ran while the holder was ready, which is the definition kevgate uses, and inversion_us is 10,462 us. What the trace does not show is why the driver thread was busy for that long. `/tmp` on this VM is on the disk partition (`df /tmp` shows `/dev/hd0t179` mounted on `/data`), but that does not establish what the driver was doing during the block.

In `wide-recovery.txt` the same interferer runs but the mutex keeps PTHREAD_PRIO_INHERIT. The longest mutex blocked time is 129.1 us, there are no inversion findings, and the trace passes.
