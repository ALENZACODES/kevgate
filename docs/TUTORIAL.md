# kevgate codelab: timing tests from QNX 8.0 kernel traces

kevgate turns a QNX OS 8.0 kernel event trace into timing checks that pass or fail. This codelab has two parts:

- **Part A, host only (about five minutes).** You need only Python 3.12 or newer and a clone of the repo. You check committed traces from a QNX 8.0 VirtualBox VM, read a report, and try invalid input. No QNX software is needed.
- **Part B, QNX setup.** You build rtbench with `qcc`, capture traces on a QNX 8.0 target and check them, by hand or with one `kevgate run` command.

Every output block below comes from a real run of the command shown, on Linux with Python 3.13 unless the step says otherwise. Commands are written for a POSIX shell (Linux, macOS, or Git Bash on Windows). Where Windows `cmd` differs, the difference is given.

## Exit codes

| Exit code | Result | Meaning |
|---|---|---|
| 0 | PASS | every budget check passed |
| 1 | FAIL | at least one budget check failed |
| 2 | INVALID | the trace cannot be trusted or does not contain what the budget needs |
| 3 | CONFIG ERROR | the budget file is wrong |

# Part A: host-only walkthrough

## 1. Get the code and run the tests

```
git clone https://github.com/ALENZACODES/kevgate
cd kevgate
python3 -m unittest discover -s tests -b
```

On Windows use `py` instead of `python3`. The last lines are:

```
Ran 116 tests

OK
```

The runner tests use `/bin/sh` stand-ins for ssh, scp and qcc, so they are skipped on native Windows Python. They run on Linux in CI.

## 2. Check a clean trace

```
python3 -m kevgate check traces/wide-clean.txt --budget budgets/rtbench.toml
echo $?
```

In Windows `cmd`, print the exit code with `echo %errorlevel%` on its own line.

```
target 3764248/2 rtbench  QNX 8.0.0 x86pc  36548 events over 4002.0 ms  wide events, priorities
    known
  wake_latency          n=965   p50=    15.3 us  p99=   103.1 us  max=   571.6 us
  start_lateness        n=2000  p50=   944.0 us  p99=  2600.5 us  max=  8547.0 us
...
  [PASS] wake_latency_p95_us      measured      45.1  limit     250.0
  [PASS] elapsed_p99_us           measured     162.4  limit     350.0
  [PASS] mutex_block_max_us       measured       0.0  limit     400.0
  [PASS] cycle_gaps_max           measured       0.0  limit       0.0
  [PASS] priority_inversion_max_us measured       0.0  limit      50.0
  [PASS] unboosted_blocks_max     measured       0.0  limit       0.0
  priority inversion findings fail the run when the longest is over 50 us
      (priority_inversion_max_us)

RESULT: PASS
```

Exit code 0. The `wide-` traces were captured with `tracelogger -w`, which records thread priorities. The budget checks priority inversion, so a fast event trace without priorities, such as `traces/clean.txt`, is INVALID with exit code 2 and says that the trace has no thread priorities.

## 3. Check the seeded inversion and the recovery run

```
python3 -m kevgate check traces/wide-inversion.txt --budget budgets/rtbench.toml
echo $?
```

Shortened to the result lines:

```
  priority inheritance: the holder was seen running at or above the target priority in 0 of 34 blocks; a lower
      priority thread other than the holder ran in 22 of 34 blocks
...
  [PASS] wake_latency_p95_us      measured      43.2  limit     250.0
  [PASS] elapsed_p99_us           measured     230.1  limit     350.0
  [FAIL] mutex_block_max_us       measured   11383.2  limit     400.0
  [PASS] cycle_gaps_max           measured       0.0  limit       0.0
  [FAIL] priority_inversion_max_us measured   10462.3  limit      50.0
  [FAIL] unboosted_blocks_max     measured      34.0  limit       0.0
  priority inversion findings fail the run when the longest is over 50 us
      (priority_inversion_max_us)
  [FAIL] priority inversion at 1645.39 ms (trace line 36581): blocked 11383 us on mutex
      0x000000309d977050 whose unlock call came from 3813400/3 rtbench while 90123/2 devb-eide
      (eide_driver_thread) ran 10404 us at priority 21, 1/8 procnto-smp-instr (proc_pool_thread)
      ran 58 us at priority 21, inversion time 10462 us
...
RESULT: FAIL
```

Exit code 1. The findings are sorted by inversion time, longest first. The longest one, 10,462 us, is an inversion that was not seeded: a `devb-eide` driver thread ran while the holder was ready. The budget decides the verdict: findings are marked `[FAIL]` only when the `priority_inversion_max_us` check fails, and `[note]` otherwise.

```
python3 -m kevgate check traces/wide-recovery.txt --budget budgets/rtbench.toml
echo $?
```

```
  priority inheritance: the holder was seen running at or above the target priority in 46 of 46 blocks; a lower
      priority thread other than the holder ran in 0 of 46 blocks
...
  [PASS] wake_latency_p95_us      measured      46.5  limit     250.0
  [PASS] elapsed_p99_us           measured     215.9  limit     350.0
  [PASS] mutex_block_max_us       measured     129.1  limit     400.0
  [PASS] cycle_gaps_max           measured       0.0  limit       0.0
...
RESULT: PASS
```

Exit code 0. Same interferer as the inversion run, but the mutex uses priority inheritance.

## 4. Read the report

```
python3 -m kevgate check traces/wide-inversion.txt --budget budgets/rtbench.toml --html inversion.html --junit inversion.xml
```

![Report of the seeded inversion trace, earlier capture](img/report-wide-inversion.png)

The report of `traces/wide-inversion.txt` (an earlier capture, not a live run). It shows the budget checks, a scheduling timeline around the longest mutex block with every thread that ran and its priority, late starts, and the priority inversion findings.

![Report of the recovery trace, earlier capture](img/report-wide-recovery.png)

The report of `traces/wide-recovery.txt`, which passes the regression budget.

`inversion.xml` is JUnit XML for CI. To see which threads are in a trace:

```
python3 -m kevgate threads traces/wide-inversion.txt
```

```
       pid  tid   runs  process
         1    3   1485  /proc/boot/procnto-smp-instr
         1    1   1443  /proc/boot/procnto-smp-instr
   3813400    2    948  ./rtbench
   3813400    3    698  ./rtbench
   3813400    4    349  ./rtbench
```

## 5. Invalid input and config errors

Cut a trace short:

```
head -c 2000000 traces/wide-clean.txt > cut.txt
python3 -m kevgate check cut.txt --budget budgets/rtbench.toml --junit cut.xml
echo $?
```

On Windows `cmd` use `py -c "open('cut.txt','wb').write(open('traces/wide-clean.txt','rb').read(2000000))"` instead of `head`.

```
  [INVALID] 1 THREAD events have a missing or damaged pid or tid (first: THREAD event T at trace line 36070 has a missing or damaged pid or tid); 699 complete cycles found, budget expects 2000; 340 wake latency samples, budget needs at least 500

RESULT: INVALID TRACE
```

```
<?xml version="1.0" encoding="UTF-8"?>
<testsuite name="kevgate" tests="1" failures="0" errors="1">
  <testcase classname="kevgate" name="trace_valid"><error message="1 THREAD events have a missing or damaged pid or tid (first: THREAD event T at trace line 36070 has a missing or damaged pid or tid); 699 complete cycles found, budget expects 2000; 340 wake latency samples, budget needs at least 500"/></testcase>
</testsuite>
```

Exit code 2, and the JUnit file has `errors="1"`.

Now a budget with a bad value:

```
sed 's/^tid = 2 /tid = 2.5 /' budgets/rtbench.toml > bad.toml
python3 -m kevgate check traces/wide-clean.txt --budget bad.toml
echo $?
```

```
kevgate: CONFIG ERROR: [target] tid must be a non-negative integer, got 2.5
```

Exit code 3.

## 6. Write a budget

A budget is a TOML file:

```toml
[target]
process = "rtbench"
tid = 2              # the periodic control thread
lock_holder_tid = 3  # the low priority logger that shares the mutex

[events]
cycle_start = 100    # USREVENT id emitted at the top of each cycle, d0 = cycle number
cycle_end = 101      # USREVENT id emitted when the cycle work is done
lateness_in_d1 = true # rtbench writes the start lateness in us into d1 of the cycle start marker

[budget]
period_us = 1000
wake_latency_p95_us = 250
elapsed_p99_us = 350
mutex_block_max_us = 400
cycle_gaps_max = 0
expected_cycles = 2000  # rtbench runs 2,000 cycles; fewer complete cycles means an incomplete capture
min_wake_samples = 500  # a trace with too few wakeups cannot support a p99
priority_inversion_max_us = 50
unboosted_blocks_max = 0
```

- `[target]` picks the thread: process name and tid.
- `[events]` gives the user event ids of the cycle start and end markers, and says whether d1 of the start marker holds the start lateness in microseconds. It must be set. With `lateness_in_d1 = false`, d1 is not read, and a budget that also uses lateness or response time keys is a CONFIG ERROR.
- `[budget]` has the period and the limits. A check you leave out is not run. The verdict comes only from these checks. `priority_inversion_max_us` can be 0.
- `expected_cycles` and `min_wake_samples` make a short or incomplete capture INVALID instead of PASS.

To choose limits, capture several clean runs of your own system, look at the p99 values, and leave margin. `traces/CALIBRATION.md` shows how the limits in this repo were chosen.

To compare two traces against the same budget:

```
python3 -m kevgate diff traces/wide-inversion.txt traces/wide-recovery.txt --budget budgets/rtbench.toml
```

```
check                      baseline  candidate    change  limit
wake_latency_p95_us            43.2       46.5      +3.2  250.0
elapsed_p99_us                230.1      215.9     -14.2  350.0
mutex_block_max_us          11383.2      129.1  -11254.2  400.0
cycle_gaps_max                  0.0        0.0      +0.0  0.0
priority_inversion_max_us    10462.3        0.0  -10462.3  50.0
unboosted_blocks_max           34.0        0.0     -34.0  0.0
inversion findings               22          0
RESULT: PASS
```

## 7. Exercise: change a budget

Copy the budget and tighten the wake latency p95 limit from 250 to 40 us:

```
sed 's/^wake_latency_p95_us = 250/wake_latency_p95_us = 40/' budgets/rtbench.toml > tight.toml
python3 -m kevgate check traces/wide-clean.txt --budget tight.toml
echo $?
```

```
  [FAIL] wake_latency_p95_us      measured      45.1  limit      40.0
RESULT: FAIL
```

Exit code 1. The same trace passed in step 2 with the 250 us limit. The trace did not change, only the contract did.

## 8. Exercise: the strict deadline profile

```
python3 -m kevgate check traces/wide-recovery.txt --budget budgets/deadline.toml
echo $?
```

```
  [PASS] wake_latency_p99_us      measured     125.4  limit     250.0
  [FAIL] deadline_misses_max      measured     351.0  limit       0.0
  [PASS] elapsed_p99_us           measured     215.9  limit     350.0
  [PASS] mutex_block_max_us       measured     129.1  limit     400.0
  [FAIL] completion_misses_max    measured     419.0  limit       0.0
  [PASS] cycle_gaps_max           measured       0.0  limit       0.0
  priority inversion findings are reported only; the budget sets no priority_inversion_max_us
  deadline 1000 us: 351 late starts at or over it, 419 completions over it, largest overrun
      1467.6 us

RESULT: FAIL
```

Exit code 1. The recovery run passes the regression budget in step 3, because priority inheritance removed the inversion. The strict profile also asks that every cycle starts and finishes within 1,000 us of its intended release, and 351 starts and 419 completions miss that. Passing the regression budget does not mean the loop meets every deadline. All committed traces fail the strict profile (`traces/DEADLINE.md`).

## 9. Use it on your own loop

Add two `TraceEvent(_NTO_TRACE_INSERTSUSEREVENT, ...)` markers to your periodic loop, one at the start with the cycle number in d0 and the start lateness in d1, and one at the end. Capture with `tracelogger -w`, convert with traceprinter, and run `kevgate check` with a budget that names your process and thread. `target/rtbench.c` shows the markers.

`budgets/example-controller.toml` is a working example of such a budget:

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

```
python3 -m kevgate check traces/wide-clean.txt --budget budgets/example-controller.toml
```

```
RESULT: PASS
```

A thread with no markers can still be checked for wake latency and mutex blocks. `budgets/system-thread.toml` checks thread 3 of tracelogger in `traces/wide-clean.txt`, with `lateness_in_d1 = false` and no cycle keys:

```
python3 -m kevgate check traces/wide-clean.txt --budget budgets/system-thread.toml
```

```
  [FAIL] wake_latency_p99_us      measured     582.5  limit     250.0
  [PASS] mutex_block_max_us       measured       0.0  limit     400.0
  priority inversion findings are reported only; the budget sets no priority_inversion_max_us
  start lateness is not read: [events] lateness_in_d1 is false

RESULT: FAIL
```

# Part B: QNX setup

## 10. Requirements

- QNX SDP 8.0 with `qcc` and `traceprinter` on the host. Source `qnxsdp-env.sh` on Linux or `qnxsdp-env.bat` on Windows.
- A QNX 8.0 x86_64 target reachable over ssh, with `tracelogger`. This repo used a VirtualBox VM made with `mkqnximage --type=vbox --arch=x86_64 --cpu=1`.

## 11. Build and capture by hand

On the host, in the repo:

```
cd target
qcc -Vgcc_ntox86_64 -O2 -Wall -Wextra -o rtbench rtbench.c
scp rtbench capture.sh root@192.168.56.101:/tmp/
```

On the target:

```
ssh root@192.168.56.101
uname -a
cd /tmp
./capture.sh inversion demo_inv 2000
./capture.sh recovery demo_rec 2000
ls -l /dev/shmem/
```

`capture.sh FAULT NAME BURN_US` runs `tracelogger -w -s 4` while rtbench runs 2,000 cycles requested at a 1 ms period, and writes `/dev/shmem/NAME.kev`. `FAULT` is `none`, `hog`, `inversion` or `recovery`.

Back on the host:

```
scp root@192.168.56.101:/dev/shmem/demo_inv.kev .
scp root@192.168.56.101:/dev/shmem/demo_rec.kev .
traceprinter -f demo_inv.kev -o demo_inv.txt
traceprinter -f demo_rec.kev -o demo_rec.txt
python3 -m kevgate check demo_inv.txt --budget budgets/rtbench.toml
```

## 12. One command

On a host with qcc, ssh, scp and traceprinter:

```
python3 -m kevgate run --target root@192.168.56.101 --fault inversion --budget budgets/rtbench.toml --out runs --burn-us 2000
```

On Windows use `py -m kevgate run ...`. It builds rtbench with qcc (or deploys `--binary`), uses a directory of its own on the target for each run, captures into `/dev/shmem` (or `--remote-out`), fetches and converts the trace, checks it once, and writes text, JSON, JUnit, HTML and `manifest.json` into `runs/<fault>-<run id>/`. The manifest records the commands, sha256 hashes, the git commit and whether cleanup of the remote files was confirmed. The exit code is the exit code of the check.

## 13. Troubleshooting

| Problem | What to check |
|---|---|
| `qcc not found on PATH` | Source the SDP environment first, or pass `--binary` with an rtbench built by qcc. |
| `traceprinter is not on PATH` | Source the SDP environment, or pass `--traceprinter`. |
| ssh asks for a password or stops at a host key prompt | Check the key and `~/.ssh/config`. Use `BatchMode yes` and `ConnectTimeout 10` so a prompt cannot hang a run. |
| `./capture.sh[13]: set: -: unknown option` on the target | The script has Windows CRLF line endings. `.gitattributes` keeps `*.sh` LF; check out again. |
| ssh or scp fails with the VM | This VM needed `-o Ciphers=aes128-ctr -o MACs=hmac-sha2-256`; pass them with `--ssh-opt`. |
| Result INVALID, "expects 2000" | The capture is incomplete: the trace window ended before rtbench finished, or the run was slower than the window. |
| Result INVALID, "no thread priorities" | The budget checks priority inversion, but the trace was captured without `-w`. Capture with `tracelogger -w`. |
| `capture.sh` prints "another capture holds /tmp/kevgate-capture.lock, giving up" | A capture that was killed left its lock directory behind. Check that no capture is running with `pidin | grep -E "capture.sh|tracelogger"`. If nothing is listed, remove it with `rmdir /tmp/kevgate-capture.lock`. |
| Result CONFIG ERROR, exit 3 | Read the message: a missing `lateness_in_d1`, a wrong type, or identical start and end event ids. |
