/*
 * rtbench: a small periodic real-time workload for QNX OS 8.0 that marks
 * every control cycle with TraceEvent() user events, so a kernel event trace
 * taken with tracelogger can be checked by kevgate.
 *
 * Threads (QNX numbers thread IDs from 1 in creation order):
 *   tid 1  main, waits for the run to finish
 *   tid 2  control: SCHED_FIFO, absolute periodic clock_nanosleep() (or, with
 *          -T timer, a periodic kernel timer that sends pulses), short
 *          busy work, takes a mutex shared with the logger
 *   tid 3  logger: low priority, holds the same mutex while it "writes"
 *   tid 4  interferer, only when a fault is seeded
 *
 * Faults you can seed with -f:
 *   none       clean run, mutex uses PTHREAD_PRIO_INHERIT
 *   hog        a thread one level above the control thread burns CPU in bursts
 *   inversion  the mutex uses PTHREAD_PRIO_NONE and a middle priority thread
 *              burns CPU as soon as the logger takes the lock, so the control
 *              thread waits behind it (priority inversion)
 *   recovery   same threads as inversion, but the mutex keeps the default
 *              PTHREAD_PRIO_INHERIT, so the logger is boosted while it holds
 *              the lock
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
#include <semaphore.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

#ifdef __QNX__
#include <sys/neutrino.h>
#include <sys/trace.h>
#define MARK(id, a, b) mark_event((id), (int)(a), (int)(b))
static void mark_event(int id, int a, int b)
{
    if (TraceEvent(_NTO_TRACE_INSERTSUSEREVENT, id, a, b) == -1) {
        fprintf(stderr, "rtbench: TraceEvent failed: %s\n", strerror(errno));
        exit(1);
    }
}
#else
#define MARK(id, a, b) ((void)0)
#endif

enum { EV_START = 100, EV_END = 101, EV_LOCK = 102 };
enum fault { F_NONE, F_HOG, F_INVERSION, F_RECOVERY };

static void check_rc(int rc, const char *what)
{
    if (rc != 0) {
        fprintf(stderr, "rtbench: %s failed: %s\n", what, strerror(rc));
        exit(1);
    }
}

static long period_us = 1000, work_us = 100, hold_us = 100, burn_us = 2000;
static int cycles = 2000, prio = 40, use_timer = 0;
static enum fault fault = F_NONE;
static pthread_mutex_t lock;
static atomic_int running = 1;
static sem_t go;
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
    if (ThreadCtl(_NTO_TCTL_RUNMASK, (void *)(uintptr_t)1) == -1)
        fprintf(stderr, "rtbench: warning: could not pin to CPU 0: %s\n", strerror(errno));
#else
    cpu_set_t set;
    CPU_ZERO(&set);
    CPU_SET(0, &set);
    if (sched_setaffinity(0, sizeof set, &set) != 0)
        fprintf(stderr, "rtbench: warning: could not pin to CPU 0: %s\n", strerror(errno));
#endif
}

static int start_thread(pthread_t *t, int p, void *(*fn)(void *))
{
    pthread_attr_t a;
    struct sched_param sp = { .sched_priority = p };
    check_rc(pthread_attr_init(&a), "pthread_attr_init");
    check_rc(pthread_attr_setinheritsched(&a, PTHREAD_EXPLICIT_SCHED), "pthread_attr_setinheritsched");
    check_rc(pthread_attr_setschedpolicy(&a, SCHED_FIFO), "pthread_attr_setschedpolicy");
    check_rc(pthread_attr_setschedparam(&a, &sp), "pthread_attr_setschedparam");
    int rc = pthread_create(t, &a, fn, NULL);
    pthread_attr_destroy(&a);
    if (rc != 0) {
#ifndef __QNX__
        if (rc == EPERM) {
            /* Host smoke test only: an unprivileged Linux user cannot use
             * SCHED_FIFO. On QNX this is an error. */
            pthread_attr_t b;
            pthread_attr_init(&b);
            rc = pthread_create(t, &b, fn, NULL);
            pthread_attr_destroy(&b);
            fprintf(stderr, "rtbench: host build, SCHED_FIFO not permitted, using the default policy\n");
            return rc;
        }
#endif
        fprintf(stderr, "rtbench: cannot start a SCHED_FIFO thread at priority %d: %s\n", p, strerror(rc));
        return rc;
    }
    int policy = 0;
    struct sched_param got;
#ifndef __QNX__
    return 0;
#endif
    rc = pthread_getschedparam(*t, &policy, &got);
    if (rc != 0 || policy != SCHED_FIFO || got.sched_priority != p) {
        fprintf(stderr, "rtbench: thread did not get SCHED_FIFO priority %d, stopping\n", p);
        return rc ? rc : EPERM;
    }
    return 0;
}

#ifdef __QNX__
/* -T timer: a periodic kernel timer sends a pulse every period. The grid
 * starts at the first pulse that arrives, not at an arbitrary clock reading. */
static int timer_chid = -1, timer_coid = -1;
static timer_t timer_id;

static void timer_setup(void)
{
    timer_chid = ChannelCreate(0);
    if (timer_chid == -1) {
        perror("rtbench: ChannelCreate");
        exit(1);
    }
    timer_coid = ConnectAttach(0, 0, timer_chid, _NTO_SIDE_CHANNEL, 0);
    if (timer_coid == -1) {
        perror("rtbench: ConnectAttach");
        exit(1);
    }
    struct sigevent ev;
    SIGEV_PULSE_INIT(&ev, timer_coid, prio, _PULSE_CODE_MINAVAIL, 0);
    if (timer_create(CLOCK_MONOTONIC, &ev, &timer_id) == -1) {
        perror("rtbench: timer_create");
        exit(1);
    }
    struct itimerspec its;
    memset(&its, 0, sizeof its);
    its.it_value.tv_nsec = period_us * 1000;
    its.it_interval.tv_nsec = period_us * 1000;
    if (timer_settime(timer_id, 0, &its, NULL) == -1) {
        perror("rtbench: timer_settime");
        exit(1);
    }
}
#endif

static void *control(void *arg)
{
    (void)arg;
    pin_cpu0();
    struct timespec next;
#ifdef __QNX__
    int64_t t0 = 0;
#endif
    clock_gettime(CLOCK_MONOTONIC, &next);
#ifdef __QNX__
    if (use_timer)
        timer_setup();
#endif
    for (int i = 0; i < cycles; i++) {
        int64_t due;
#ifdef __QNX__
        if (use_timer) {
            struct _pulse p;
            if (MsgReceivePulse(timer_chid, &p, sizeof p, NULL) == -1) {
                perror("rtbench: MsgReceivePulse");
                exit(1);
            }
            int64_t now = now_ns();
            if (i == 0)
                t0 = now;
            due = t0 + (int64_t)i * period_us * 1000;
        } else
#endif
        {
            next.tv_nsec += period_us * 1000;
            while (next.tv_nsec >= 1000000000L) {
                next.tv_nsec -= 1000000000L;
                next.tv_sec++;
            }
            int sr;
            do {
                sr = clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &next, NULL);
            } while (sr == EINTR);
            if (sr != 0) {
                fprintf(stderr, "rtbench: clock_nanosleep failed: %s\n", strerror(sr));
                exit(1);
            }
            due = (int64_t)next.tv_sec * 1000000000LL + next.tv_nsec;
        }
        long late = (long)((now_ns() - due) / 1000);
        if (late > max_late_us)
            max_late_us = late;
        sum_late_us += late;
        MARK(EV_START, i, late);
        spin_us(work_us);
        check_rc(pthread_mutex_lock(&lock), "pthread_mutex_lock");
        spin_us(10);
        check_rc(pthread_mutex_unlock(&lock), "pthread_mutex_unlock");
        MARK(EV_END, i, 0);
    }
    atomic_store(&running, 0);
    return NULL;
}

static void *logger(void *arg)
{
    (void)arg;
    pin_cpu0();
    for (int n = 0; atomic_load(&running); n++) {
        check_rc(pthread_mutex_lock(&lock), "pthread_mutex_lock");
        MARK(EV_LOCK, n, 0);
        if (fault == F_INVERSION || fault == F_RECOVERY)
            sem_post(&go); /* wakes the middle priority thread, which preempts us while we hold the lock */
        spin_us(hold_us);
        check_rc(pthread_mutex_unlock(&lock), "pthread_mutex_unlock");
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
        while (atomic_load(&running)) {
            spin_us(400);
            usleep(5000);
        }
        return NULL;
    }
    /* inversion: woken by the logger the moment it takes the lock. Runs at a
     * priority between logger and control and burns 2 ms, so the logger cannot
     * finish and the control thread, which needs the same lock, waits behind
     * a thread of lower priority than itself. */
    while (atomic_load(&running)) {
        struct timespec dl;
        clock_gettime(CLOCK_REALTIME, &dl);
        dl.tv_nsec += 50 * 1000000L;
        if (dl.tv_nsec >= 1000000000L) {
            dl.tv_nsec -= 1000000000L;
            dl.tv_sec++;
        }
        if (sem_timedwait(&go, &dl) == 0)
            spin_us(burn_us);
    }
    return NULL;
}

static void usage(const char *me)
{
    fprintf(stderr,
            "usage: %s [-p period_us] [-n cycles] [-w work_us] [-H hold_us] [-P prio] [-B burn_us] [-f none|hog|inversion|recovery] [-T sleep|timer]\n",
            me);
    exit(2);
}

static long parse_num(const char *s, const char *what)
{
    char *end = NULL;
    errno = 0;
    long v = strtol(s, &end, 10);
    if (errno != 0 || end == s || *end != '\0') {
        fprintf(stderr, "rtbench: %s must be a whole number, got '%s'\n", what, s);
        exit(2);
    }
    return v;
}

int main(int argc, char **argv)
{
    int c;
    while ((c = getopt(argc, argv, "p:n:w:H:P:B:f:T:h")) != -1) {
        switch (c) {
        case 'p': period_us = parse_num(optarg, "period"); break;
        case 'n': cycles = (int)parse_num(optarg, "cycles"); break;
        case 'w': work_us = parse_num(optarg, "work"); break;
        case 'H': hold_us = parse_num(optarg, "hold"); break;
        case 'P': prio = (int)parse_num(optarg, "priority"); break;
        case 'B': burn_us = parse_num(optarg, "burn"); break;
        case 'T':
            if (!strcmp(optarg, "sleep")) use_timer = 0;
            else if (!strcmp(optarg, "timer")) use_timer = 1;
            else usage(argv[0]);
            break;
        case 'f':
            if (!strcmp(optarg, "none")) fault = F_NONE;
            else if (!strcmp(optarg, "hog")) fault = F_HOG;
            else if (!strcmp(optarg, "inversion")) fault = F_INVERSION;
            else if (!strcmp(optarg, "recovery")) fault = F_RECOVERY;
            else usage(argv[0]);
            break;
        default: usage(argv[0]);
        }
    }
    if (optind != argc) {
        fprintf(stderr, "rtbench: unexpected argument '%s'\n", argv[optind]);
        return 2;
    }
    if (period_us <= 0 || cycles <= 0 || work_us < 0 || hold_us < 0 || burn_us < 0 || prio < 31 || prio > 200) {
        fprintf(stderr, "rtbench: period and cycles must be positive, work and hold not negative, priority 31 to 200 (the logger runs 30 below it)\n");
        return 2;
    }

    int rc;
    if ((rc = sem_init(&go, 0, 0)) != 0) {
        perror("rtbench: sem_init");
        return 1;
    }
    pthread_mutexattr_t ma;
    if (pthread_mutexattr_init(&ma) != 0 ||
        pthread_mutexattr_setprotocol(&ma, fault == F_INVERSION ? PTHREAD_PRIO_NONE : PTHREAD_PRIO_INHERIT) != 0 ||
        pthread_mutex_init(&lock, &ma) != 0) {
        fprintf(stderr, "rtbench: cannot set up the mutex\n");
        return 1;
    }

    pthread_t tc, tl, ti;
    if (start_thread(&tc, prio, control) || start_thread(&tl, prio - 30, logger))
        return 1;
    if (fault != F_NONE && start_thread(&ti, fault == F_HOG ? prio + 1 : prio - 15, interferer))
        return 1;
    pthread_join(tc, NULL);
    pthread_join(tl, NULL);
    if (fault != F_NONE)
        pthread_join(ti, NULL);
    const char *fname = fault == F_NONE ? "none" : fault == F_HOG ? "hog" :
                        fault == F_INVERSION ? "inversion" : "recovery";
    printf("rtbench: fault=%s cycles=%d period=%ld us self-measured lateness avg=%ld us max=%ld us\n",
           fname, cycles, period_us, sum_late_us / cycles, max_late_us);
    return 0;
}
