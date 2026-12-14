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
class Wait:
    """One time the target thread blocked on a mutex."""
    start_us: float            # from the first event in the trace
    block_cycles: int
    total_us: float            # THMUTEX until the target runs again
    blocked_us: float | None   # THMUTEX until the holder unlocks (None if unlock not seen)
    dispatch_us: float | None  # unlock until the target runs again
    others: dict               # "pid/tid name" -> microseconds that thread ran while blocked
    others_prio: dict          # same keys -> lowest priority seen for that thread (wide traces)
    mutex_addr: str | None
    holder: str | None         # thread that unlocked the mutex
    holder_tid: int | None
    released: bool             # False if the trace ends while the target is still blocked
    line_no: int


@dataclass
class Metrics:
    target: str
    wake_latency: Series       # timer fired (THREADY) to running, when not blocked on a mutex
    timer_to_run: Series       # same as wake_latency, kept as its own name
    start_lateness: Series     # d1 of cycle start marker 100, written by rtbench
    jitter: Series
    elapsed: Series            # cycle elapsed time: marker 100 to marker 101
    mutex_blocked: Series
    post_unlock: Series
    mutex_waits: list
    cycles_seen: int
    cycle_gaps: int            # gaps in cycle numbers of marker 100
    late_cycles: int           # cycles whose start lateness is at least one period
    unmatched_starts: int
    unmatched_ends: int
    foreign_markers: int       # markers 100/101 emitted while another thread was running
    unfinished_waits: int
    trace_span_us: float
    priorities_known: bool
    target_priority: int | None
    cycles: list = field(default_factory=list)   # per cycle records for the report timeline
    segments: list = field(default_factory=list) # (start_us, end_us, pid, tid) running segments


def _thread_key(trace: Trace, pid: int, tid: int) -> str:
    name = trace.process_names.get(pid, "?")
    label = f"{pid}/{tid} {name.rsplit('/', 1)[-1]}"
    tname = trace.thread_names.get((pid, tid))
    return f"{label} ({tname})" if tname else label


def compute(trace: Trace, pid: int, tid: int, period_us: float,
            cycle_start: int = 100, cycle_end: int = 101) -> Metrics:
    wake = Series("wake_latency")
    late = Series("start_lateness")
    jitter = Series("period_jitter")
    elapsed = Series("cycle_elapsed")
    mblocked = Series("mutex_blocked")
    post = Series("post_unlock_dispatch")
    waits: list = []

    ready_at = None
    running: dict = {}
    prio_of: dict = {}
    cur: tuple | None = None
    w: dict | None = None
    pending_lock_addr = None
    starts: dict = {}
    last_start = None
    last_seq = None
    gaps = 0
    seen = 0
    unmatched_ends = 0
    foreign = 0
    late_cycles = 0
    t0 = trace.events[0].cycles if trace.events else 0
    cycles_rec: list = []
    segments: list = []
    seg_start = None
    seg_who = None

    def close_seg(now):
        if seg_who is not None and seg_start is not None and now > seg_start:
            segments.append((trace.to_us(seg_start - t0), trace.to_us(now - t0), seg_who[0], seg_who[1]))

    def credit(now: int) -> None:
        if w is None or w["unlock"] is not None or cur is None or cur == (pid, tid):
            return
        begin = max(w["run_since"], w["block"])
        if now > begin:
            key = _thread_key(trace, cur[0], cur[1])
            w["others"][key] = w["others"].get(key, 0) + (now - begin)
            p = prio_of.get(cur)
            if p is not None:
                w["others_prio"][key] = min(w["others_prio"].get(key, p), p)

    def finish_wait(run_cycles: int) -> None:
        nonlocal w
        total = trace.to_us(run_cycles - w["block"])
        blocked = trace.to_us(w["unlock"] - w["block"]) if w["unlock"] is not None else None
        disp = trace.to_us(run_cycles - w["unlock"]) if w["unlock"] is not None else None
        if blocked is not None:
            mblocked.values_us.append(blocked)
        if disp is not None:
            post.values_us.append(disp)
        holder = w["holder"]
        waits.append(Wait(
            trace.to_us(w["block"] - t0), w["block"], total, blocked, disp,
            {k: trace.to_us(c) for k, c in w["others"].items()}, dict(w["others_prio"]),
            w["addr"], _thread_key(trace, *holder) if holder else None,
            holder[1] if holder else None, w["unlock"] is not None, w["line"]))
        w = None

    for ev in trace.events:
        if ev.cls == "THREAD":
            epid = ev.int_param("pid")
            etid = ev.int_param("tid")
            if epid is None or etid is None:
                continue
            mine = (epid, etid) == (pid, tid)
            p = ev.int_param("priority")
            if p is not None:
                prio_of[(epid, etid)] = p
            if ev.name == "THRUNNING":
                if w is not None:
                    credit(ev.cycles)
                close_seg(ev.cycles)
                seg_start, seg_who = ev.cycles, (epid, etid)
                cur = (epid, etid)
                running[ev.cpu] = cur
                if w is not None and w["unlock"] is None:
                    w["run_since"] = ev.cycles
                if mine:
                    if w is not None:
                        finish_wait(ev.cycles)
                        ready_at = None
                    elif ready_at is not None:
                        wake.values_us.append(trace.to_us(ev.cycles - ready_at))
                        ready_at = None
            elif mine and ev.name == "THREADY":
                if ready_at is None and w is None:
                    ready_at = ev.cycles
            elif mine and ev.name == "THMUTEX":
                w = {"block": ev.cycles, "addr": pending_lock_addr, "unlock": None, "holder": None,
                     "others": {}, "others_prio": {}, "run_since": ev.cycles, "line": ev.line_no}
                pending_lock_addr = None
                ready_at = None
        elif ev.cls == "KER_CALL":
            if ev.name.startswith("SYNC_MUTEX_LOCK") and cur == (pid, tid):
                pending_lock_addr = ev.params.get("sync_p")
            elif ev.name.startswith("SYNC_MUTEX_UNLOCK") and w is not None and w["unlock"] is None:
                addr = ev.params.get("sync_p")
                if w["addr"] is None or addr == w["addr"]:
                    credit(ev.cycles)
                    w["unlock"] = ev.cycles
                    w["holder"] = cur
        elif ev.cls == "USREVENT":
            uid = ev.int_param("id")
            seq = ev.int_param("d0")
            if uid not in (cycle_start, cycle_end):
                continue
            if cur != (pid, tid):
                foreign += 1
                continue
            if uid == cycle_start:
                seen += 1
                d1 = ev.int_param("d1")
                if d1 is not None:
                    late.values_us.append(float(d1))
                    if d1 >= period_us:
                        late_cycles += 1
                if last_start is not None:
                    delta = trace.to_us(ev.cycles - last_start)
                    if last_seq is not None and seq is not None and seq > last_seq + 1:
                        gaps += seq - last_seq - 1
                        delta = delta / (seq - last_seq)
                    jitter.values_us.append(abs(delta - period_us))
                last_start = ev.cycles
                last_seq = seq
                if seq is not None:
                    starts[seq] = ev.cycles
                cycles_rec.append({"seq": seq, "start_us": trace.to_us(ev.cycles - t0),
                                   "late_us": d1, "line": ev.line_no})
            elif uid == cycle_end:
                if seq in starts:
                    elapsed.values_us.append(trace.to_us(ev.cycles - starts.pop(seq)))
                else:
                    unmatched_ends += 1
    close_seg(trace.events[-1].cycles if trace.events else 0)
    unfinished = 1 if w is not None else 0
    span = trace.to_us(trace.events[-1].cycles - t0) if trace.events else 0.0
    return Metrics(
        _thread_key(trace, pid, tid), wake, wake, late, jitter, elapsed, mblocked, post, waits,
        seen, gaps, late_cycles, len(starts), unmatched_ends, foreign, unfinished, span,
        trace.wide, prio_of.get((pid, tid)), cycles_rec, segments)
