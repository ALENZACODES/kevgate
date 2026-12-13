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
 *              burns CPU as soon as the logger holds the lock, so the control thread waits behind it (classic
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

static long period_us = 1000, work_us = 100, hold_us = 100;
static int cycles = 2000, prio = 40;
static enum fault fault = F_NONE;
static pthread_mutex_t lock;
static volatile int running = 1;
static volatile int lock_held;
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
        lock_held = 1;
        MARK(EV_LOCK, n, 0);
        spin_us(hold_us);
        lock_held = 0;
        pthread_mutex_unlock(&lock);
        usleep(3000);
    }
    return NULL;
}

static void *interferer(void *arg)
{
    (void)arg;
    pin_cpu0();
    if (fault == F_HOG) {
        /* 400 us bursts every 5 ms, above the control thread. */
        while (running) {
            spin_us(400);
            usleep(5000);
        }
        return NULL;
    }
    /* inversion: wait until the logger holds the lock, then burn 2 ms at a
     * priority between logger and control. The logger cannot finish and the
     * control thread, which needs the same lock, waits behind this thread. */
    while (running) {
        if (lock_held) {
            spin_us(2000);
            usleep(1000);
        } else {
            usleep(100);
        }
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

#ifdef __QNX__
    /* Default QNX clock tick is 1 ms, which quantises a 1 kHz loop. Ask for
     * 100 us (needs root or the PROCMGR_AID_CLOCKPERIOD ability). */
    struct _clockperiod cp = { 100000, 0 }, old_cp;
    int tick_set = ClockPeriod(CLOCK_REALTIME, &cp, &old_cp, 0) == 0;
    if (!tick_set)
        fprintf(stderr, "rtbench: could not set a 100 us clock tick (%s), results will be coarse\n", strerror(errno));
#endif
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
#ifdef __QNX__
    if (tick_set)
        ClockPeriod(CLOCK_REALTIME, &old_cp, NULL, 0);
#endif
    printf("rtbench: fault=%s cycles=%d period=%ld us self-measured lateness avg=%ld us max=%ld us\n",
           fault == F_NONE ? "none" : fault == F_HOG ? "hog" : "inversion", cycles, period_us,
           sum_late_us / cycles, max_late_us);
    return 0;
}
