# Real traces and how the budget was set

All traces here were captured on QNX SDP 8.0 (kernel `procnto-smp-instr`, version string 2026/10/30) running as a one CPU VirtualBox 7.2.22 VM on a Windows 11 host (Intel i9-12900K). The image came from `mkqnximage --type=vbox --arch=x86_64 --cpu=1`. `rtbench` was built with `qcc -Vgcc_ntox86_64` and converted on the host with `traceprinter` from the SDP.

Two capture sets:

- `clean.txt`, `hog.txt`, `inversion.txt`: captured with `tracelogger -s 4` (fast events, no thread priorities).
- `wide-clean.txt`, `wide-hog.txt`, `wide-inversion.txt`, `wide-recovery.txt`: captured later with `tracelogger -w -s 4` (wide events, thread priorities recorded), with the updated rtbench. `wide-recovery.txt` uses the new recovery mode.

Each trace is 2,000 cycles at a 1 ms period, about 4 s of kernel events.

The table below is printed by `python3 tools/summarize.py budgets/rtbench.toml traces/*.txt`, so every number comes from kevgate's own output.

| Trace | Result | Wake p99 (us) | Cycle elapsed p99 (us) | Longest mutex blocked (us) | Late cycles | Mutex waits | Inversion findings | Start lateness p50 (us) |
|---|---|---|---|---|---|---|---|---|
| `clean.txt` | PASS | 122.1 | 217.5 | 101.0 | 61 | 1 | 0 | 624 |
| `hog.txt` | FAIL | 447.9 | 156.7 | 0.0 | 984 | 0 | 0 | 993 |
| `inversion.txt` | FAIL | 90.9 | 512.8 | 1049.2 | 475 | 48 | 20 | 408 |
| `wide-clean.txt` | PASS | 103.1 | 162.4 | 0.0 | 870 | 0 | 0 | 944 |
| `wide-hog.txt` | FAIL | 490.6 | 172.0 | 0.0 | 29 | 0 | 0 | 388 |
| `wide-inversion.txt` | FAIL | 66.8 | 230.1 | 11381.9 | 821 | 34 | 3 | 945 |
| `wide-recovery.txt` | PASS | 125.4 | 215.9 | 127.2 | 351 | 46 | 0 | 260 |

## Earlier calibration runs (fast events)

These five clean runs and the two faulty runs were measured with the first version of kevgate, before mutex blocked time was split from the delay after the unlock. The longest mutex wait column there is measured from THMUTEX to the next THRUNNING, so it is a little larger than the mutex blocked time above (102.5 us against 101.0 us for clean 1).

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
- Wake latency p99 separates the `hog` fault (448 us) from all five clean runs (48 to 133 us). The limit is 250 us.
- Cycle elapsed time p99 and the longest mutex wait separate the `inversion` fault (513 us and 1050 us) from the clean runs (at most 218 us and 103 us). The limits are 350 us and 400 us.
- All five clean runs pass the committed budget. The two faulty runs fail. Five clean runs is a small sample, so on other hardware treat these limits as a starting point and recalibrate with your own clean runs.

## Start lateness

rtbench writes how late each cycle started into d1 of marker 100. In `clean.txt`, 61 of the 2,000 cycles started at least one full period (1 ms) late, and the median start lateness is 624 us. The cycle numbers have no gaps, so no cycle was skipped, but "no missed cycles" does not mean the loop kept its deadlines. The 1 kHz loop wakes on the system tick, which defaults to 1 ms. rtbench tried to change the tick to 100 us with `ClockPeriod()`, and QNX 8.0 returned "Not supported". This is QNX 8.0 behaviour, not something caused by the VM: in QNX 8.0 `ClockPeriod()` can only read the tick size, and changing it at run time is no longer supported (QNX SDP 8.0 migration guide, "Changing the clock period"). The tick size is set at boot with the `procnto -C` option. Late cycles are reported but not used as a limit.

## Priority inversion evidence

In `inversion.txt` the control thread blocked on a mutex 48 times. 24 of those blocks lasted over 200 us, and 20 lasted over the 400 us budget. All 48 resolve to one mutex address, 0x0000004c2ef3a050, and in all 48 the thread that released the mutex was thread 3 of rtbench, the logger. In all 20 blocks over budget the thread that ran most during the block was thread 4 of rtbench, the middle priority thread. This trace was captured with fast events, which do not record priorities, so these 20 are candidates.

In `wide-inversion.txt` priorities are recorded. The control thread is priority 40, the logger 10 and the interferer 25. kevgate found 3 priority inversions there. In two of them thread 4 ran during the block. In the third, which lasted 11,382 us, the threads that ran were `devb-eide` and a kernel thread, both at priority 21. That block is much longer than the 2 ms the interferer burns, and it is reported as measured.

In `wide-recovery.txt` the same interferer runs but the mutex keeps PTHREAD_PRIO_INHERIT. The longest mutex blocked time is 127 us, there are no inversion findings, and the trace passes.
