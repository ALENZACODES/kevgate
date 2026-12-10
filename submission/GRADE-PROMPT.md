# Grading prompt: kevgate for the QNX Global Hackathon

Paste everything below into the grader.

---

You are a judge for the QNX Global Hackathon on Devpost (sponsor: BlackBerry QNX, prize pool $50,000, deadline Dec 15, 2026 2:00 PM ET). Grade the submission below as a strict panel of QNX engineers would.

Score it 0 to 100. Use the four official criteria, equally weighted (25 points each): Technological Implementation, Design, Potential Impact, Innovation & AI Creativity. Give the score for each, the total, and the category it fits best.

Then list the exact fixes that would raise the score the most, in order of points gained. For each fix say what to change, in which file or field, and how many points you expect it to add. Be concrete: name the file, function, sentence, or video shot. Flag anything that would fail Stage One (the pass or fail check that the project genuinely builds for or runs on QNX 8.0), anything that reads as overclaiming, and any rule problem.

Be honest about one known gap: at the time of this draft the real traces from QNX 8.0 on QEMU have not been captured yet. Lines marked [REAL RUN] will be filled with real numbers, and the fixtures are synthetic. Grade the draft as is, and also say what score it would reach once the real run and video are in place.

## Official requirements (from the hackathon page)

Requirements What to Build Build a project that runs on or targets QNX 8.0 (QNX Everywhere). Either: A software application, driver, library, or component that runs on the QNX 8.0 real-time operating system, on any target hardware QNX supports, including QEMU; or A host-based tool (Windows, macOS, or Linux) that builds, tests, analyzes, or otherwise supports software targeting QNX 8.0. Choose one of the following categories: Robotics & Medical . Real-time applications where timing, safety, or reliability is critical. Automotive & Mobility . Software-defined vehicle and other mobility applications. Low-level Software . Board support components or device drivers built with the QNX Driver Development Kit. Developer Tooling & Host Tools . Tools that make building for QNX easier, on the host or the target. Open-Source Contribution & Ports . Porting an existing open-source project to QNX or contributing upstream to the QNX open-source ecosystem. Submit a new repository, created during the Submission Period , containing your porting or contribution work: the patches or porting layer, the QNX build files, build and run instructions, and your documentation. Reference the upstream project by URL rather than copying its history into your submission. Do not submit a fork of the upstream project. See the official Rules for full details. What to Submit A URL to your public code repository on GitHub, GitLab, or Bitbucket . It must contain all source code, assets, and build and run instructions needed to reproduce the project, and must show that the project genuinely builds for or runs on QNX 8.0, not merely that QNX 8.0 is named in the README. The repository must be public and open source, with an open-source license file detectable at the top of the repository page (About section). A text description explaining the features and functionality of your project. A demonstration video, under three (3) minutes. It should show the project functioning on the device it was built for, must be uploaded to YouTube and made public, and must not include third-party trademarks or copyrighted music unless you have permission to use them. Judges are not required to watch beyond three minutes. Build and run instructions specifying the QNX version, the target (hardware or QEMU), and the toolchain used. One category, selected on the submission form. For Open-Source Contribution & Ports submissions: The URL of the upstream project you ported or contributed to The URL of your pull request, if you opened one If you are entering the Best Codelab / Tutorial bonus prize, the URL of your codelab in the designated field on the submission form. Evidence of QNX use . Your submission must explain how the project uses or supports QNX. Evidence may include QNX-specific source code or APIs; QNX libraries, headers, buildfiles, toolchains, system images, or configuration files in the repository; a demonstration running on QNX 8.0; or, for host-based developer tools, output or functionality specifically intended to build, analyze, test, deploy, debug, or manage software for QNX 8.0. This list is illustrative, not exhaustive. POSIX-compatible code, interpreted languages, ports of existing software, and tools that run on another operating system remain eligible when the submission clearly demonstrates a meaningful connection to QNX. Identify the relevant files, functions, output, or demonstration in your submission description so that reviewers can verify the QNX connection.

## Official judging criteria

Judging Criteria Technological Implementation How well is the project built, and how effectively does it use QNX 8.0? Does the code reflect real engineering effort and a working, non-trivial implementation that genuinely builds for or runs on QNX? Design Does the project deliver a complete, coherent product experience, not just a technical proof of concept? Potential Impact Does the project make a credible, specific case for solving a real problem in a market QNX serves or wants to serve, and does it show why a real-time foundation like QNX is the right choice for it? Innovation & AI Creativity Is this a creative, non-obvious use of QNX and does the team show genuine understanding of the problem space they're working in?

## Devpost text (draft)

# Devpost submission: kevgate (QNX Global Hackathon)

Hackathon: https://qnx.devpost.com/
Deadline: Tuesday, Dec 15, 2026, 2:00 PM ET
Category to select: Developer Tooling & Host Tools
Also eligible for (no extra field): Best Use of QNX-specific Technologies, Community Choice

BEFORE SUBMIT, update every line marked [REAL RUN] with numbers from the real QNX 8.0 traces, and delete this note. Do not submit with synthetic numbers presented as real.

---

## Project name

kevgate

## Elevator pitch (short tagline)

Timing tests for QNX 8.0: turn a kernel trace into a PASS or FAIL that can break the build.

## Built with

C, Python, QNX SDP 8.0, qcc, tracelogger, traceprinter, QEMU, GitHub Actions

## Try it out links

- Code: https://github.com/ALENZACODES/kevgate
- Video: [public YouTube URL]

## Video demo link

[public YouTube URL, under 3 minutes]

## About the project (story)

### Inspiration

QNX is chosen because it guarantees when code runs, not just that it runs. But most teams check that promise by hand: someone opens a trace in the IDE when a field bug report comes in. Functional tests run on every commit; timing tests usually do not. I wanted the timing promise to be checked the same way as everything else, by a command that exits 0 or 1.

### What it does

kevgate reads QNX kernel event traces (the `.kev` files that tracelogger writes, through traceprinter) and checks a real-time thread against a budget file:

- wake-up latency, from the kernel's THREADY to THRUNNING events for that thread
- period jitter and missed cycles, from two TraceEvent() user markers in the control loop
- cycle execution time
- mutex wait time, from THMUTEX, with a list of every other thread that ran while the critical thread waited

If a mutex wait is over budget and a thread other than the lock holder ran during it, kevgate reports a priority inversion candidate and names the thread. Output is a plain text verdict, JSON, JUnit XML for CI, and a one page HTML report. `kevgate diff` compares a new trace against a baseline.

The repo also has rtbench, a small QNX 8.0 workload: a 1 kHz SCHED_FIFO control thread, a low priority logger sharing a mutex, and two faults you can switch on. `hog` adds a higher priority CPU burner. `inversion` switches the mutex from PTHREAD_PRIO_INHERIT to PTHREAD_PRIO_NONE and adds a middle priority thread, the textbook unbounded priority inversion. The same workload goes from PASS to FAIL, and kevgate points at the thread responsible.

### How I built it

- `target/rtbench.c` uses QNX APIs: `TraceEvent(_NTO_TRACE_INSERTSUSEREVENT, ...)` for cycle markers, `ThreadCtl(_NTO_TCTL_RUNMASK, ...)` to pin threads to one CPU, SCHED_FIFO priorities and the QNX mutex protocols. It builds with `qcc -Vgcc_ntox86_64`.
- `target/capture.sh` runs `tracelogger -s 4` while rtbench runs, then `traceprinter` to text.
- `kevgate/parser.py` parses traceprinter output, including multi-line PROCCREATE_NAME records, USREVENT payloads, and rebuilding 64 bit cycle counts from the 32 bit low word. Its tests use lines from the QNX SDP 8.0 System Analysis Toolkit guide.
- `kevgate/metrics.py` replays the THREAD class events per CPU to know who was running when, which is how it attributes CPU time during a mutex wait.
- No dependencies beyond the Python standard library, so it drops into any CI runner. GitHub Actions runs the unit tests, a host build of rtbench, and both a passing and a failing gate.

[REAL RUN] Target: QNX 8.0 on QEMU x86_64, one CPU, image built with mkqnximage. Clean run: wake latency p99 __ us, max __ us. Hog run: max __ us. Inversion run: longest mutex wait __ us, intruder thread named as tid 4.

### Challenges I ran into

- traceprinter prints only the low 32 bits of the cycle counter most of the time, so a two second trace at a few GHz rolls over. The parser rebuilds a monotonic count from CONTROL TIME events and rollover.
- Fast mode trace events do not carry thread priorities. Rather than guess, kevgate reports inversion candidates with evidence: how long the wait was and exactly which threads ran during it.
- On QNX the default mutex protocol already uses priority inheritance, so the inversion fault has to switch to PTHREAD_PRIO_NONE on purpose. That is a nice result in itself: the clean run shows QNX doing its job.

### Accomplishments that I'm proud of

- One command and one small TOML file turn "the loop felt late" into a failing CI check with a named cause.
- The gate is tested both ways in CI: the clean trace must pass and the seeded inversion must fail.

### What I learned

How much the kernel already tells you. Ready, running and mutex states with cycle timestamps are enough to measure latency and see an inversion without adding any instrumentation beyond two markers.

### What's next for kevgate

- Read `.kev` binary files directly so the host does not need traceprinter.
- Budgets per thread for several threads in one run.
- A GitHub Action that boots a QNX QEMU image, runs the workload and gates the pull request.
- Interrupt latency checks from INT_ENTR and INT_EXIT events.

## Evidence of QNX use (point reviewers to files)

- `target/rtbench.c`: TraceEvent() user events, ThreadCtl run mask, QNX priorities, PTHREAD_PRIO_INHERIT vs PTHREAD_PRIO_NONE
- `target/Makefile`: qcc build for x86_64 and aarch64le
- `target/capture.sh`: tracelogger and traceprinter on the target
- `kevgate/parser.py`: parser for traceprinter output of QNX kernel event logs
- `kevgate/metrics.py`: QNX THREAD class state replay
- [REAL RUN] `traces/`: real traceprinter output captured on QNX 8.0

## Build and run instructions (QNX version, target, toolchain)

QNX SDP 8.0 (QNX Everywhere). Target: QEMU x86_64 from mkqnximage, one CPU. Toolchain: qcc with gcc_ntox86_64. Host tool: Python 3.12+. Full steps are in the README.

## Codelab / tutorial URL (optional bonus field)

Leave blank unless a tutorial is written.

## Location

Toronto, Ontario, Canada


## README

# kevgate

kevgate turns QNX OS 8.0 kernel event traces into timing tests that pass or fail a build.

You capture a trace with `tracelogger` while your real-time code runs, convert it with `traceprinter`, and give kevgate a small budget file: wake-up latency, period jitter, cycle execution time, mutex wait time and missed cycles. kevgate measures each one from the kernel's own THREADY, THRUNNING and THMUTEX events and your TraceEvent() user markers, checks them against the budget, and exits 0 or 1. When a critical thread waits on a mutex too long while some other thread uses the CPU, kevgate names that thread as a priority inversion candidate.

The point: a timing regression should break CI the same way a failing unit test does, instead of showing up weeks later as a field bug.

![kevgate HTML report for a run with a seeded priority inversion](docs/report-inversion.png)

## Status (be clear about what is proven)

| Part | State |
|---|---|
| Trace parser for traceprinter text | Done. Unit tests use lines taken from the QNX SDP 8.0 SAT guide example output. |
| Metrics, budget checks, inversion detector, diff mode | Done, 9 unit tests pass on Linux with Python 3.12+. |
| Text, JSON, JUnit XML and HTML output | Done. |
| `target/rtbench.c` workload with three seeded modes | Written for QNX 8.0 (TraceEvent user events, ThreadCtl run mask, SCHED_FIFO, PTHREAD_PRIO_INHERIT vs PTHREAD_PRIO_NONE). Compiles and runs on Linux in host mode. Not yet built with qcc. |
| Real traces from QNX 8.0 on QEMU | **Not captured yet.** The fixtures in `fixtures/` are synthetic files in traceprinter format, made by `tools/synth_trace.py`. kevgate prints a note whenever it reads one. |

This table will be updated with real numbers once the traces from a QNX 8.0 QEMU target are committed under `traces/`.

## How it works

```
QNX 8.0 target (QEMU x86_64 or Raspberry Pi 5)          Host (Linux, macOS, Windows)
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
python3 -m kevgate check fixtures/synthetic-clean.txt --budget budgets/rtbench.toml
python3 -m kevgate check fixtures/synthetic-inversion.txt --budget budgets/rtbench.toml --html report.html --junit kevgate.xml
python3 -m kevgate diff fixtures/synthetic-clean.txt fixtures/synthetic-hog.txt --budget budgets/rtbench.toml
python3 -m kevgate threads fixtures/synthetic-hog.txt
```

If `traceprinter` from QNX SDP 8.0 is on your PATH (after sourcing `qnxsdp-env.sh`), you can pass the `.kev` file directly.

Exit codes: 0 all checks pass, 1 a budget is broken, 2 the input could not be read.

## Build and run on QNX 8.0

- QNX version: QNX SDP 8.0 (QNX Everywhere, free non-commercial licence)
- Target: QEMU x86_64 image made with `mkqnximage`, with one CPU (`-smp 1`) so the seeded faults are repeatable. A Raspberry Pi 5 with the QNX 8.0 image also works with `make VARIANT=aarch64le`.
- Toolchain: `qcc -Vgcc_ntox86_64`

```
source ~/qnx800/qnxsdp-env.sh
cd target && make                      # builds rtbench with qcc
scp rtbench capture.sh root@<target-ip>:/tmp/
ssh root@<target-ip> 'cd /tmp && ./capture.sh none && ./capture.sh hog && ./capture.sh inversion'
scp root@<target-ip>:/tmp/*.txt ../traces/
cd .. && python3 -m kevgate check traces/clean.txt --budget budgets/rtbench.toml
```

`capture.sh` runs `tracelogger -s 4 -f /tmp/<name>.kev` while rtbench does 2,000 cycles at 1 kHz, then converts the trace with `traceprinter`. Tracing needs the instrumented kernel (procnto-smp-instr) on the target. If tracelogger reports an error, check which kernel your image boots.

rtbench modes:

- `-f none`: control thread at SCHED_FIFO 40 shares a PTHREAD_PRIO_INHERIT mutex with a logger at priority 10.
- `-f hog`: a thread at priority 41 burns 400 us every 5 ms, so wake latency jumps.
- `-f inversion`: the mutex switches to PTHREAD_PRIO_NONE and a thread at priority 25 burns 2 ms every 7 ms, so the control thread waits behind a lower priority thread. On QNX the default mutex protocol uses priority inheritance, which is why the clean run does not show this.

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
wake_latency_p99_us = 60
wake_latency_max_us = 150
jitter_max_us = 150
exec_max_us = 400
mutex_block_max_us = 200
missed_cycles_max = 0
```

Any check you leave out is skipped. Use it on your own code by adding the two TraceEvent() markers to your loop and pointing `process` and `tid` at your thread.

## Limits

- Inversion detection is a heuristic based on who ran during the wait. Fast mode traces do not carry thread priorities, so kevgate does not claim a definite inversion, only a candidate with the evidence.
- Multi-CPU traces are parsed, but the inversion evidence is clearest with the workload pinned to one CPU.
- The parser has been checked against the documented traceprinter format. It will be checked again against real QNX 8.0 output when traces are captured.

## Licence

MIT. Copyright 2026 John Khan, Toronto, Ontario.


## Video script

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


## Budget file (budgets/rtbench.toml)

```toml
# Timing budget for the rtbench control loop (1 kHz, SCHED_FIFO priority 40).
[target]
process = "rtbench"
tid = 2              # the periodic control thread
lock_holder_tid = 3  # the low priority logger that shares the mutex

[events]
cycle_start = 100    # USREVENT id emitted at the top of each cycle, d0 = cycle number
cycle_end = 101      # USREVENT id emitted when the cycle work is done

[budget]
period_us = 1000
wake_latency_p99_us = 60
wake_latency_max_us = 150
jitter_max_us = 150
exec_max_us = 400
mutex_block_max_us = 200
missed_cycles_max = 0
```

## Target program (target/rtbench.c)

```c
/*
 * rtbench: a small periodic real-time workload for QNX OS 8.0 that marks
 * every control cycle with TraceEvent() user events, so a kernel event trace
 * taken with tracelogger can be checked by kevgate.
 *
 * Threads (QNX numbers thread IDs from 1 in creation order):
 *   tid 1  main, waits for the run to finish
 *   tid 2  control: SCHED_FIFO, absolute periodic clock_nanosleep(), short
 *          busy work, takes a mutex shared with the logger
 *   tid 3  logger: low priority, holds the same mutex while it "writes"
 *   tid 4  interferer, only when a fault is seeded
 *
 * Faults you can seed with -f:
 *   none       clean run, mutex uses PTHREAD_PRIO_INHERIT
 *   hog        a thread one level above the control thread burns CPU in bursts
 *   inversion  the mutex uses PTHREAD_PRIO_NONE and a middle priority thread
 *              burns CPU, so the control thread waits behind it (classic
 *              unbounded priority inversion)
 *
 * User events: 100 = cycle start, 101 = cycle end, 102 = logger took the
 * lock. d0 is the cycle or iteration number, d1 the lateness in us.
 *
 * Build for QNX:  qcc -Vgcc_ntox86_64 -O2 -o rtbench rtbench.c
 * Build on Linux: cc -O2 -pthread -o rtbench rtbench.c  (no trace events,
 *                 only the self measured summary, for a host smoke test)
 *
 * Copyright (c) 2026 John Khan. MIT licence.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <pthread.h>
#include <sched.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

#ifdef __QNX__
#include <sys/neutrino.h>
#include <sys/trace.h>
#define MARK(id, a, b) TraceEvent(_NTO_TRACE_INSERTSUSEREVENT, (id), (int)(a), (int)(b))
#else
#define MARK(id, a, b) ((void)0)
#endif

enum { EV_START = 100, EV_END = 101, EV_LOCK = 102 };
enum fault { F_NONE, F_HOG, F_INVERSION };

static long period_us = 1000, work_us = 100, hold_us = 300;
static int cycles = 2000, prio = 40;
static enum fault fault = F_NONE;
static pthread_mutex_t lock;
static volatile int running = 1;
static long max_late_us, sum_late_us;

static int64_t now_ns(void)
{
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (int64_t)ts.tv_sec * 1000000000LL + ts.tv_nsec;
}

static void spin_us(long us)
{
    int64_t end = now_ns() + (int64_t)us * 1000;
    while (now_ns() < end) {
    }
}

static void pin_cpu0(void)
{
#ifdef __QNX__
    ThreadCtl(_NTO_TCTL_RUNMASK, (void *)(uintptr_t)1);
#else
    cpu_set_t set;
    CPU_ZERO(&set);
    CPU_SET(0, &set);
    sched_setaffinity(0, sizeof set, &set);
#endif
}

static int start_thread(pthread_t *t, int p, void *(*fn)(void *))
{
    pthread_attr_t a;
    struct sched_param sp = { .sched_priority = p };
    pthread_attr_init(&a);
    pthread_attr_setinheritsched(&a, PTHREAD_EXPLICIT_SCHED);
    pthread_attr_setschedpolicy(&a, SCHED_FIFO);
    pthread_attr_setschedparam(&a, &sp);
    int rc = pthread_create(t, &a, fn, NULL);
    if (rc == EPERM) {
        fprintf(stderr, "rtbench: no permission for SCHED_FIFO, falling back to default policy\n");
        pthread_attr_setinheritsched(&a, PTHREAD_INHERIT_SCHED);
        rc = pthread_create(t, &a, fn, NULL);
    }
    pthread_attr_destroy(&a);
    return rc;
}

static void *control(void *arg)
{
    (void)arg;
    pin_cpu0();
    struct timespec next;
    clock_gettime(CLOCK_MONOTONIC, &next);
    for (int i = 0; i < cycles; i++) {
        next.tv_nsec += period_us * 1000;
        while (next.tv_nsec >= 1000000000L) {
            next.tv_nsec -= 1000000000L;
            next.tv_sec++;
        }
        clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &next, NULL);
        int64_t due = (int64_t)next.tv_sec * 1000000000LL + next.tv_nsec;
        long late = (long)((now_ns() - due) / 1000);
        if (late > max_late_us)
            max_late_us = late;
        sum_late_us += late;
        MARK(EV_START, i, late);
        spin_us(work_us);
        pthread_mutex_lock(&lock);
        spin_us(10);
        pthread_mutex_unlock(&lock);
        MARK(EV_END, i, 0);
    }
    running = 0;
    return NULL;
}

static void *logger(void *arg)
{
    (void)arg;
    pin_cpu0();
    for (int n = 0; running; n++) {
        pthread_mutex_lock(&lock);
        MARK(EV_LOCK, n, 0);
        spin_us(hold_us);
        pthread_mutex_unlock(&lock);
        usleep(3000);
    }
    return NULL;
}

static void *interferer(void *arg)
{
    (void)arg;
    pin_cpu0();
    /* hog: 400 us bursts every 5 ms above the control thread.
     * inversion: 2 ms bursts every 7 ms between logger and control. */
    long burst = fault == F_HOG ? 400 : 2000, gap = fault == F_HOG ? 5000 : 7000;
    while (running) {
        spin_us(burst);
        usleep(gap);
    }
    return NULL;
}

static void usage(const char *me)
{
    fprintf(stderr,
            "usage: %s [-p period_us] [-n cycles] [-w work_us] [-H hold_us] [-P prio] [-f none|hog|inversion]\n",
            me);
    exit(2);
}

int main(int argc, char **argv)
{
    int c;
    while ((c = getopt(argc, argv, "p:n:w:H:P:f:h")) != -1) {
        switch (c) {
        case 'p': period_us = atol(optarg); break;
        case 'n': cycles = atoi(optarg); break;
        case 'w': work_us = atol(optarg); break;
        case 'H': hold_us = atol(optarg); break;
        case 'P': prio = atoi(optarg); break;
        case 'f':
            if (!strcmp(optarg, "none")) fault = F_NONE;
            else if (!strcmp(optarg, "hog")) fault = F_HOG;
            else if (!strcmp(optarg, "inversion")) fault = F_INVERSION;
            else usage(argv[0]);
            break;
        default: usage(argv[0]);
        }
    }
    if (period_us <= 0 || cycles <= 0 || prio < 12)
        usage(argv[0]);

    pthread_mutexattr_t ma;
    pthread_mutexattr_init(&ma);
    pthread_mutexattr_setprotocol(&ma, fault == F_INVERSION ? PTHREAD_PRIO_NONE : PTHREAD_PRIO_INHERIT);
    pthread_mutex_init(&lock, &ma);

    pthread_t tc, tl, ti;
    if (start_thread(&tc, prio, control) || start_thread(&tl, prio - 30, logger)) {
        perror("rtbench: pthread_create");
        return 1;
    }
    if (fault != F_NONE && start_thread(&ti, fault == F_HOG ? prio + 1 : prio - 15, interferer)) {
        perror("rtbench: pthread_create");
        return 1;
    }
    pthread_join(tc, NULL);
    pthread_join(tl, NULL);
    if (fault != F_NONE)
        pthread_join(ti, NULL);
    printf("rtbench: fault=%s cycles=%d period=%ld us self-measured lateness avg=%ld us max=%ld us\n",
           fault == F_NONE ? "none" : fault == F_HOG ? "hog" : "inversion", cycles, period_us,
           sum_late_us / cycles, max_late_us);
    return 0;
}
```

## Metrics code (kevgate/metrics.py)

```python
"""Timing metrics computed from a parsed QNX kernel event trace."""

from __future__ import annotations

from dataclasses import dataclass, field

from .parser import Trace


def percentile(values: list, pct: float) -> float:
    if not values:
        return 0.0
    data = sorted(values)
    k = (len(data) - 1) * pct / 100.0
    lo = int(k)
    hi = min(lo + 1, len(data) - 1)
    return data[lo] + (data[hi] - data[lo]) * (k - lo)


@dataclass
class Series:
    name: str
    values_us: list = field(default_factory=list)

    def stats(self) -> dict:
        v = self.values_us
        return {
            "count": len(v),
            "min_us": min(v) if v else 0.0,
            "p50_us": percentile(v, 50),
            "p99_us": percentile(v, 99),
            "max_us": max(v) if v else 0.0,
        }


@dataclass
class Block:
    start_us: float
    duration_us: float
    others: dict  # "pid/tid name" -> microseconds that thread ran while we waited


@dataclass
class Metrics:
    target: str
    wake_latency: Series
    jitter: Series
    exec_time: Series
    mutex_blocks: list
    cycles_seen: int
    missed_cycles: int
    trace_span_us: float


def _thread_key(trace: Trace, pid: int, tid: int) -> str:
    name = trace.process_names.get(pid, "?")
    return f"{pid}/{tid} {name.rsplit('/', 1)[-1]}"


def compute(trace: Trace, pid: int, tid: int, period_us: float,
            cycle_start: int = 100, cycle_end: int = 101) -> Metrics:
    wake = Series("wake_latency")
    jitter = Series("period_jitter")
    exec_t = Series("exec_time")
    blocks: list = []

    ready_at = None
    running: dict = {}  # cpu -> (pid, tid, since_cycles)
    blocked_since = None
    blocked_others: dict = {}
    current_cpu_target = None
    starts: dict = {}
    last_start = None
    last_seq = None
    missed = 0
    seen = 0

    def credit(cpu: int, now: int) -> None:
        cur = running.get(cpu)
        if cur and blocked_since is not None and (cur[0], cur[1]) != (pid, tid):
            begin = max(cur[2], blocked_since)
            if now > begin:
                key = _thread_key(trace, cur[0], cur[1])
                blocked_others[key] = blocked_others.get(key, 0) + (now - begin)

    for ev in trace.events:
        if ev.cls == "THREAD":
            epid = ev.int_param("pid")
            etid = ev.int_param("tid")
            if epid is None or etid is None:
                continue
            mine = (epid, etid) == (pid, tid)
            if ev.name == "THRUNNING":
                credit(ev.cpu, ev.cycles)
                running[ev.cpu] = (epid, etid, ev.cycles)
                if mine:
                    current_cpu_target = ev.cpu
                    if ready_at is not None:
                        wake.values_us.append(trace.to_us(ev.cycles - ready_at))
                        ready_at = None
                    if blocked_since is not None:
                        for cpu in list(running):
                            if cpu != ev.cpu:
                                credit(cpu, ev.cycles)
                        dur = trace.to_us(ev.cycles - blocked_since)
                        others = {k: trace.to_us(c) for k, c in blocked_others.items()}
                        blocks.append(Block(trace.to_us(blocked_since - trace.events[0].cycles), dur, others))
                        blocked_since = None
                        blocked_others = {}
            elif mine and ev.name == "THREADY":
                if ready_at is None:
                    ready_at = ev.cycles
            elif mine and ev.name == "THMUTEX":
                blocked_since = ev.cycles
                blocked_others = {}
                for cpu, cur in list(running.items()):
                    running[cpu] = (cur[0], cur[1], max(cur[2], ev.cycles))
        elif ev.cls == "USREVENT":
            uid = ev.int_param("id")
            seq = ev.int_param("d0")
            if uid == cycle_start:
                seen += 1
                if last_start is not None:
                    delta = trace.to_us(ev.cycles - last_start)
                    if last_seq is not None and seq is not None and seq > last_seq + 1:
                        missed += seq - last_seq - 1
                        delta = delta / (seq - last_seq)
                    jitter.values_us.append(abs(delta - period_us))
                last_start = ev.cycles
                last_seq = seq
                if seq is not None:
                    starts[seq] = ev.cycles
            elif uid == cycle_end and seq in starts:
                exec_t.values_us.append(trace.to_us(ev.cycles - starts.pop(seq)))
    span = trace.to_us(trace.events[-1].cycles - trace.events[0].cycles) if trace.events else 0.0
    return Metrics(_thread_key(trace, pid, tid), wake, jitter, exec_t, blocks, seen, missed, span)
```

## Unit test run (Linux host, Python 3.13)

```
test_clean_passes (test_kevgate.CheckTests.test_clean_passes) ... ok
test_cli_exit_codes_and_outputs (test_kevgate.CheckTests.test_cli_exit_codes_and_outputs) ... /tmp/kevgate/tests/test_kevgate.py:100: ResourceWarning: unclosed file <_io.TextIOWrapper name='/tmp/kevgate/tests/_out.html' mode='r' encoding='UTF-8'>
test_diff (test_kevgate.CheckTests.test_diff) ... ok
test_hog_fails_on_latency_only (test_kevgate.CheckTests.test_hog_fails_on_latency_only) ... ok
test_inversion_names_the_intruder (test_kevgate.CheckTests.test_inversion_names_the_intruder) ... ok
test_kev_without_traceprinter (test_kevgate.CheckTests.test_kev_without_traceprinter) ... ok
test_doc_sample (test_kevgate.ParserTests.test_doc_sample) ... ok
test_needs_header (test_kevgate.ParserTests.test_needs_header) ... ok
test_rollover_is_monotonic (test_kevgate.ParserTests.test_rollover_is_monotonic) ... ok
Ran 9 tests in 0.200s
OK
```

## Sample output, synthetic inversion fixture (first 20 lines)

```
note: this trace is a synthetic fixture, not a capture from a QNX target
target 241697/2 rtbench  QNX 8.0.0 x86_64  5044 events over 601.4 ms
  wake_latency   n=516   p50=    14.8 us  p99=  1263.8 us  max=  1266.5 us
  period_jitter  n=599   p50=    10.9 us  p99=  1265.4 us  max=  1269.4 us
  exec_time      n=600   p50=   111.5 us  p99=  2245.5 us  max=  2246.7 us
  cycles seen 600, missed 0, mutex waits 86

  [FAIL] wake_latency_p99_us    measured    1263.8  limit      60.0
  [FAIL] wake_latency_max_us    measured    1266.5  limit     150.0
  [FAIL] jitter_max_us          measured    1269.4  limit     150.0
  [FAIL] exec_max_us            measured    2246.7  limit     400.0
  [FAIL] mutex_block_max_us     measured    2141.0  limit     200.0
  [PASS] missed_cycles_max      measured       0.0  limit       0.0
  [FAIL] priority inversion candidate at 4.21 ms: waited 2141 us on a mutex while 241697/4 rtbench ran 2001 us
  [FAIL] priority inversion candidate at 11.22 ms: waited 2141 us on a mutex while 241697/4 rtbench ran 2001 us
  [FAIL] priority inversion candidate at 18.22 ms: waited 2141 us on a mutex while 241697/4 rtbench ran 2001 us
  [FAIL] priority inversion candidate at 25.22 ms: waited 2141 us on a mutex while 241697/4 rtbench ran 2001 us
  [FAIL] priority inversion candidate at 32.21 ms: waited 2141 us on a mutex while 241697/4 rtbench ran 2001 us
  ... and 81 more priority inversion candidates

```
