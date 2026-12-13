# Real traces and how the budget was set

All traces here were captured on QNX SDP 8.0 (kernel `procnto-smp-instr`, version string 2026/10/30) running as a one CPU VirtualBox 7.2.22 VM on a Windows 11 host (Intel i9-12900K). The image came from `mkqnximage --type=vbox --arch=x86_64 --cpu=1`. `rtbench` was built with `qcc -Vgcc_ntox86_64`, traced with `tracelogger -s 4`, and converted on the host with `traceprinter` from the SDP.

Committed traces: `clean.txt` (clean run 1 below), `hog.txt`, `inversion.txt`. Each is 2,000 cycles at a 1 ms period, 4 s of kernel events.

| Run | wake p99 (us) | wake max (us) | exec p99 (us) | longest mutex wait (us) | jitter max (us) |
|---|---|---|---|---|---|
| clean 1 (committed) | 122.1 | 346.8 | 217.5 | 102.5 | 4102 |
| clean 2 | 109.0 | 1069.2 | 192.2 | 2.3 | 3581 |
| clean 3 | 116.5 | 1908.4 | 213.1 | 2.8 | 2627 |
| clean 4 | 48.3 | 113.2 | 140.0 | 0 | 6622 |
| clean 5 | 132.7 | 198.1 | 187.0 | 0 | 1116 |
| hog | 447.9 | 739.5 | 156.7 | 0 | 2635 |
| inversion | 88.6 | 333.0 | 512.8 | 1050.0 | 2147 |

What this says about the limits in `budgets/rtbench.toml`:

- Maximum wake latency, maximum jitter and maximum cycle time are not usable as limits in this VM. Clean runs reach 1.9 ms wake latency and 6.6 ms jitter because the host stalls the VM at random, so a clean run can exceed a faulty one on those numbers. The budget leaves them out, or uses a loose guard.
- Wake latency p99 separates the `hog` fault (448 us) from all five clean runs (48 to 133 us). The limit is 250 us.
- Cycle time p99 and the longest mutex wait separate the `inversion` fault (513 us and 1050 us) from the clean runs (at most 218 us and 103 us). The limits are 350 us and 400 us.
- All five clean runs pass the committed budget. The two faulty runs fail. Five clean runs is a small sample, so on other hardware treat these limits as a starting point and recalibrate with your own clean runs.

The 1 kHz loop in this VM is not clean: the median period error is about 30 us but the 99th percentile is near 1 ms, because the VM timer does not wake threads on exact 1 ms boundaries. rtbench tried to switch the system clock tick to 100 us with `ClockPeriod()`, and QNX 8.0 on this VM returned "Not supported", so that code was removed.

Priority inversion evidence in `inversion.txt`: 48 mutex waits, 24 of them over budget with another thread running during the wait. In every one of those the thread that ran was thread 4 of rtbench (the middle priority thread), and the longest wait was 1050 us.
