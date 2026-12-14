# kevgate codelab: timing tests from QNX 8.0 kernel traces

This codelab takes you from a clean checkout to a timing budget of your own. Every output below comes from a real run of the commands shown, on the committed traces from a QNX 8.0 VirtualBox VM. Where a step runs on the QNX target, the command is the one used for this repo.

You need:
- QNX SDP 8.0 with `qcc` and `traceprinter` on the host (source `qnxsdp-env.sh` or `qnxsdp-env.bat`).
- A QNX 8.0 x86_64 target you can reach over ssh. This repo used a VirtualBox VM made with `mkqnximage --type=vbox --arch=x86_64 --cpu=1`.
- Python 3.12 or newer on the host. kevgate uses only the standard library.

## 1. Get the code and run the tests

```
git clone https://github.com/ALENZACODES/kevgate
cd kevgate
python3 -m unittest discover -s tests -b
```

The tests replay the committed traces and check exit codes.

## 2. Check a committed trace

Start with a clean run:

```
python3 -m kevgate check traces/clean.txt --budget budgets/rtbench.toml
echo $?
```

Then the seeded inversion captured with wide events, which records thread priorities:

```
python3 -m kevgate check traces/wide-inversion.txt --budget budgets/rtbench.toml
echo $?
```

Output (shortened to the result lines):

```
  priority inheritance: the holder ran at the target priority 40 in 0 of 34 blocks; a lower
  [PASS] wake_latency_p99_us      measured      66.8  limit     250.0
  [PASS] elapsed_p99_us           measured     230.1  limit     350.0
  [FAIL] mutex_block_max_us       measured   11383.2  limit     400.0
  [PASS] cycle_gaps_max           measured       0.0  limit       0.0
  [FAIL] priority inversion at 1048.48 ms (trace line 13098): blocked 284 us on mutex
  [FAIL] priority inversion at 1079.35 ms (trace line 14150): blocked 104 us on mutex
  [FAIL] priority inversion at 1110.44 ms (trace line 15051): blocked 105 us on mutex
  [FAIL] priority inversion at 1233.75 ms (trace line 18875): blocked 103 us on mutex
  [FAIL] priority inversion at 1274.96 ms (trace line 20239): blocked 411 us on mutex
RESULT: FAIL
```

Exit code 1 means a budget was broken. The inheritance line says the holder never ran at the target priority, and the findings name the threads that ran while the holder was ready.

Now the recovery run, same interferer but with priority inheritance on the mutex:

```
python3 -m kevgate check traces/wide-recovery.txt --budget budgets/rtbench.toml
echo $?
```

```
target 3837976/2 rtbench  QNX 8.0.0 x86pc  47575 events over 4001.9 ms  wide events, priorities
    known
  wake_latency          n=1624  p50=    18.2 us  p99=   125.4 us  max=   373.2 us
  start_lateness        n=2000  p50=   260.0 us  p99=  1942.1 us  max=  2357.0 us
  period_jitter         n=1999  p50=   363.6 us  p99=  1633.0 us  max=  1867.0 us
  cycle_elapsed         n=2000  p50=   110.5 us  p99=   215.9 us  max=   295.4 us
  response_time         n=2000  p50=   373.9 us  p99=  2073.8 us  max=  2467.6 us
  mutex_blocked         n=46    p50=   101.3 us  p99=   117.6 us  max=   129.1 us
  post_unlock_dispatch  n=46    p50=     0.7 us  p99=     1.3 us  max=     1.5 us
  cycles seen 2000, complete cycles 2000, cycle number gaps 0, late starts (start lateness >=
      period) 351, mutex waits 46
  mutex 0x0000005ffe791050, unlock call issued by 3837976/3 rtbench (ownership inferred)
  priority inheritance: the holder ran at the target priority 40 in 46 of 46 blocks; a lower
      priority thread other than the holder ran in 0 of 46 blocks
  platform note: 351 cycles started at least one period late; in 348 of them the scheduled
      thread at the intended release time was 3837976/4 rtbench at priority 25. Late starts are
      reported, and only limited when the budget sets late_cycles_max or deadline_misses_max

  [PASS] wake_latency_p99_us      measured     125.4  limit     250.0
  [PASS] elapsed_p99_us           measured     215.9  limit     350.0
  [PASS] mutex_block_max_us       measured     129.1  limit     400.0
  [PASS] cycle_gaps_max           measured       0.0  limit       0.0

RESULT: PASS
```

Exit code 0.

## 3. Build and capture on the target

On the host, with the SDP environment sourced:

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
./capture.sh inversion demo_inv
./capture.sh recovery demo_rec
ls -l /dev/shmem/
```

`capture.sh FAULT NAME` runs `tracelogger -w -s 4` while rtbench runs 2,000 cycles requested at a 1 ms period, and writes `/dev/shmem/NAME.kev`.

Back on the host:

```
scp root@192.168.56.101:/dev/shmem/demo_inv.kev .
scp root@192.168.56.101:/dev/shmem/demo_rec.kev .
traceprinter -f demo_inv.kev -o demo_inv.txt
traceprinter -f demo_rec.kev -o demo_rec.txt
```

Or do the build, capture, conversion and check with one command, on a host that has qcc, ssh, scp and traceprinter:

```
python3 -m kevgate run --target root@192.168.56.101 --fault inversion --budget budgets/rtbench.toml --out runs
```

The output goes to `runs/inversion-<run id>/`, with a `manifest.json` that lists the commands and sha256 hashes.

## 4. Read the report

```
python3 -m kevgate check traces/wide-inversion.txt --budget budgets/rtbench.toml --html inversion.html --junit inversion.xml
```

Open `inversion.html` in a browser. It shows:
- the budget checks with measured values and limits
- a scheduling timeline around the failing check, with every thread that ran and its priority
- late starts, and the scheduled thread at the intended release time of each one
- sample coverage and trace integrity
- priority inversion findings with thread priorities

`inversion.xml` is JUnit XML for CI.

To see which threads are in a trace:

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

## 5. Invalid input

kevgate does not pass a trace it cannot trust. Cut a trace short:

```
head -c 2000000 traces/clean.txt > cut.txt
python3 -m kevgate check cut.txt --budget budgets/rtbench.toml --junit cut.xml
echo $?
```

```
  [INVALID] 1114 complete cycles found, budget expects 2000

RESULT: INVALID TRACE
<?xml version="1.0" encoding="UTF-8"?>
<testsuite name="kevgate" tests="1" failures="0" errors="1">
  <testcase classname="kevgate" name="trace_valid"><error message="1114 complete cycles found, budget expects 2000"/></testcase>
</testsuite>
```

Exit code 2, and the JUnit file has `errors="1"`. A budget value of the wrong type, such as `tid = 2.5`, gives CONFIG ERROR and exit code 3.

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
wake_latency_p99_us = 250
elapsed_p99_us = 350
mutex_block_max_us = 400
cycle_gaps_max = 0
expected_cycles = 2000  # rtbench runs 2,000 cycles; fewer complete cycles means an incomplete capture
min_wake_samples = 500  # a trace with too few wakeups cannot support a p99
```

- `[target]` picks the thread: process name and tid.
- `[events]` gives the user event ids of your cycle start and end markers, and says whether d1 of the start marker holds the start lateness in microseconds.
- `[budget]` has the period and the limits. A check you leave out is not run. Count limits such as `cycle_gaps_max = 0` can be zero. Time limits must be positive.
- `expected_cycles` and `min_wake_samples` make a short or incomplete capture INVALID instead of PASS.

To choose limits, capture several clean runs of your own system, look at the p99 values, and leave margin. `traces/CALIBRATION.md` shows how the limits in this repo were chosen. Optional keys include `priority_inversion_max_us`, `unboosted_blocks_max`, and the strict deadline keys in `budgets/deadline.toml`.

To compare two traces against the same budget:

```
python3 -m kevgate diff traces/wide-inversion.txt traces/wide-recovery.txt --budget budgets/rtbench.toml
```

```
check                      baseline  candidate    change  limit
wake_latency_p99_us            66.8      125.4     +58.6  250.0
elapsed_p99_us                230.1      215.9     -14.2  350.0
mutex_block_max_us          11383.2      129.1  -11254.2  400.0
cycle_gaps_max                  0.0        0.0      +0.0  0.0
inversion findings               22          0
RESULT: PASS
```

## 7. Use it on your own loop

Add two `TraceEvent(_NTO_TRACE_INSERTSUSEREVENT, ...)` markers to your periodic loop, one at the start with the cycle number in d0 and one at the end. Capture with `tracelogger -w`, convert with traceprinter, and run `kevgate check` with a budget that names your process and thread. `target/rtbench.c` shows the markers.
