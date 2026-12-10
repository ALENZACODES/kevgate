# kevgate demo video script

Rules: under 3 minutes (judges need not watch past 3:00), uploaded to YouTube and set to **Public** (not unlisted), must show the project running on the device it was built for (QNX 8.0 on QEMU), no third-party trademarks or copyrighted music. Target length: 2:40.

Recording setup: 1920x1080, terminal font 18 pt or larger, dark text on white. Left half: QEMU window or SSH session to the QNX 8.0 target. Right half: host terminal. No music. Voiceover recorded separately and laid over the screen capture. Title cards: white background, navy #011F5B text, red #990000 for FAIL.

All numbers in the voiceover come from the real run. Replace every __ with what the terminal shows on the take you keep.

| Time | Screen (what to record) | Voiceover |
|---|---|---|
| 0:00 to 0:12 | Title card: "kevgate: timing tests for QNX 8.0". | QNX promises not just that your code runs, but when. kevgate checks that promise on every build. |
| 0:12 to 0:30 | QEMU window booting the QNX 8.0 image, then `uname -a` on the target showing QNX 8.0. | This is QNX 8.0 running in QEMU on one CPU. On it I have rtbench, a 1 kHz control loop at SCHED_FIFO priority 40 that shares a mutex with a low priority logger. |
| 0:30 to 0:50 | Host: `cat target/rtbench.c` scrolled to the two `MARK(EV_START...)` and `MARK(EV_END...)` lines, then the `make` output from qcc. | The loop drops two TraceEvent markers per cycle. That is the only instrumentation. It builds with qcc for x86_64. |
| 0:50 to 1:10 | Target: `./capture.sh none`. Show tracelogger and rtbench output, then the .kev and .txt files. | capture.sh runs tracelogger for four seconds while rtbench does two thousand cycles, then traceprinter turns the kernel trace into text. |
| 1:10 to 1:30 | Host: `python3 -m kevgate check traces/clean.txt --budget budgets/rtbench.toml`. Hold on the PASS lines. Then `cat budgets/rtbench.toml` for two seconds. | kevgate reads the kernel's own ready, running and mutex events for that thread. Wake latency p99 is __ microseconds, max __, against a budget of 150. Every check passes. |
| 1:30 to 1:55 | Target: `./capture.sh inversion`. Host: `kevgate check traces/inversion.txt ...`. Hold on the red FAIL lines and the inversion candidate line. | Now I switch the mutex from priority inheritance to none and add a middle priority thread. Same code, same budget. The longest mutex wait is now __ microseconds, and kevgate names thread 4, the middle priority thread, as the one that ran while the control loop waited. That is a priority inversion, found from the trace alone. |
| 1:55 to 2:10 | Host: `kevgate diff traces/clean.txt traces/inversion.txt --budget budgets/rtbench.toml`. | Diff mode shows exactly which numbers moved compared with the baseline. |
| 2:10 to 2:25 | Browser: the HTML report for the inversion run, scroll once. Then the GitHub Actions page with the green check. | It also writes JUnit XML and this one page report, so a timing regression fails CI like any other test. |
| 2:25 to 2:40 | End card: github.com/ALENZACODES/kevgate, "MIT licence". | kevgate is open source and needs nothing but Python. Point it at your own loop with two markers and a budget file. |

Commands in order, for a clean take:

```
# target (QNX 8.0 on QEMU)
uname -a
cd /tmp && ./capture.sh none
./capture.sh inversion
# host
python3 -m kevgate check traces/clean.txt --budget budgets/rtbench.toml
python3 -m kevgate check traces/inversion.txt --budget budgets/rtbench.toml --html report.html
python3 -m kevgate diff traces/clean.txt traces/inversion.txt --budget budgets/rtbench.toml
```

Upload: YouTube title "kevgate: timing tests for QNX 8.0 kernel traces", visibility Public, description with the repo link. Check the link opens in a private window before pasting it into Devpost.
