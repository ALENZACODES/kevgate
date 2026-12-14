"""Timing metrics computed from a parsed QNX kernel event trace."""

from __future__ import annotations

from dataclasses import dataclass, field

from .parser import Trace

IDLE = (1, 1)  # procnto idle thread on a one CPU system


def percentile(values: list, pct: float) -> float:
    if not values:
        return 0.0
    data = sorted(values)
    k = (len(data) - 1) * pct / 100.0
    lo = int(k)
    hi = min(lo + 1, len(data) - 1)
    return data[lo] + (data[hi] - data[lo]) * (k - lo)


def signed32(v: int) -> int:
    return v - (1 << 32) if v >= (1 << 31) else v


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
            "p95_us": percentile(v, 95),
            "p99_us": percentile(v, 99),
            "max_us": max(v) if v else 0.0,
        }


@dataclass
class Wait:
    """One time the target thread blocked on a mutex."""
    start_us: float            # from the first event in the trace
    block_cycles: int
    total_us: float            # THMUTEX until the target runs again
    blocked_us: float | None   # THMUTEX until the target becomes READY again (None if not seen)
    to_unlock_us: float | None # THMUTEX until the holder calls unlock
    dispatch_us: float | None  # READY until the target runs again
    others: dict               # "pid/tid name" -> microseconds that thread ran while blocked
    others_prio: dict          # same keys -> lowest priority seen for that thread (wide traces)
    mutex_addr: str | None
    holder: str | None         # thread that issued the matched unlock call
    holder_tid: int | None
    holder_prios: set          # priorities the holder ran at while the target was blocked
    resolved: bool             # mutex address known and matching unlock found
    released: bool
    line_no: int
    idle_us: float = 0.0       # time the idle thread ran while blocked
    uncertain: bool = False    # holder state unknown during the block
    inversion_us: float = 0.0  # time threads with holder priority < priority < target priority ran while the holder was READY
    inversion_threads: dict = field(default_factory=dict)  # those threads -> microseconds
    holder_ready_us: float = 0.0   # time the holder was READY (ready or running) while the target was blocked
    holder_known_state: bool = False
    unlock_in_block: bool = True   # matched unlock happened before the target became READY
    slices: list = field(default_factory=list)  # (start, end, runner, runner_prio, holder_ready, holder_prio)
    unknown_us: float = 0.0    # time in the block where the holder state or a needed priority is missing
    boost: str = "unknown"     # boosted / unboosted / unknown: holder seen at or above the target priority in force


@dataclass
class Metrics:
    target: str
    wake_latency: Series       # THREADY to THRUNNING, when not blocked on a mutex
    start_lateness: Series     # d1 of cycle start marker 100, written by rtbench, read as signed
    jitter: Series
    elapsed: Series            # cycle elapsed time: marker 100 to marker 101
    mutex_blocked: Series
    post_unlock: Series
    mutex_waits: list
    cycles_seen: int
    cycle_gaps: int
    late_cycles: int
    unmatched_starts: int      # interior starts without an end
    unmatched_ends: int        # interior ends without a start
    foreign_markers: int
    unfinished_waits: int      # waits still open at the last event (trace edge, tolerated)
    trace_span_us: float
    priorities_known: bool
    target_priority: int | None
    cycles: list = field(default_factory=list)
    segments: list = field(default_factory=list)   # (start_us, end_us, pid, tid, prio)
    problems: list = field(default_factory=list)   # integrity problems found while measuring
    missing_lateness: int = 0
    completed_cycles: int = 0
    late_by_thread: dict = field(default_factory=dict)  # thread on the CPU at the deadline -> count
    intr_by_thread: dict = field(default_factory=dict)  # thread -> interrupt deliveries while running
    run_cycles_by_thread: dict = field(default_factory=dict)
    thread_labels: dict = field(default_factory=dict)
    edge_notes: list = field(default_factory=list)
    response: Series = field(default_factory=lambda: Series("response_time"))
    response_missing: int = 0
    open_wait_us: float | None = None   # blocked time so far of a mutex wait still open at the last event


def _thread_key(trace: Trace, pid: int, tid: int) -> str:
    name = trace.process_names.get(pid, "?")
    label = f"{pid}/{tid} {name.rsplit('/', 1)[-1]}"
    tname = trace.thread_names.get((pid, tid))
    return f"{label} ({tname})" if tname else label


def compute(trace: Trace, pid: int, tid: int, period_us: float,
            cycle_start: int = 100, cycle_end: int = 101, lateness_in_d1: bool = True) -> Metrics:
    wake = Series("wake_latency")
    wake_times: list = []   # (ready_us, running_us) for each wake latency sample
    target_block_events: list = []   # cycles at which the target entered a blocked state
    late = Series("start_lateness")
    jitter = Series("period_jitter")
    elapsed = Series("cycle_elapsed")
    mblocked = Series("mutex_blocked")
    post = Series("post_unlock_dispatch")
    waits: list = []
    problems: list = []
    edges: list = []

    ready_at = None
    prio_of: dict = {}
    cur: tuple | None = None
    cur_prio = None
    w: dict | None = None
    pending_lock_addr = None
    open_starts: dict = {}     # seq -> cycles
    starts_order: list = []    # seqs in order of arrival, for edge handling
    last_start = None
    last_seq = None
    gaps = 0
    seen = 0
    foreign = 0
    late_cycles = 0
    missing_lateness = 0
    completed = 0
    t0 = trace.events[0].cycles if trace.events else 0
    cycles_rec: list = []
    segments: list = []
    seg_start = None
    seg_who = None
    seg_prio = None
    ends_before_first_start = 0
    first_start_seen = False
    intr_by: dict = {}
    run_by: dict = {}
    labels: dict = {}
    state_of: dict = {}    # thread -> last THREAD state name
    prio_last: dict = {}   # thread -> last priority seen
    READY_STATES = ("THREADY", "THRUNNING")

    def close_seg(now):
        if seg_who is not None and seg_start is not None and now > seg_start:
            segments.append((trace.to_us(seg_start - t0), trace.to_us(now - t0), seg_who[0], seg_who[1], seg_prio))
            run_by[seg_who] = run_by.get(seg_who, 0) + (now - seg_start)

    def credit(now: int) -> None:
        # account the time the current thread has run inside the blocked interval
        if w is None or w["ready"] is not None or cur is None or cur == (pid, tid):
            return
        begin = max(w["run_since"], w["block"])
        if now > begin:
            key = _thread_key(trace, cur[0], cur[1])
            w["others"][key] = w["others"].get(key, 0) + (now - begin)
            p = cur_prio
            if p is not None:
                w["others_prio"].setdefault(key, set()).add(p)
            if cur == IDLE:
                w["idle"] += now - begin
            if cur == w["holder_th"]:
                pass

    def slice_upto(now: int) -> None:
        # record who ran, from w["slice_from"] to now, while the target is still blocked
        if w is None or w["ready"] is not None:
            return
        begin = max(w["slice_from"], w["block"])
        if now > begin:
            w["slices"].append((begin, now, cur, cur_prio))
        w["slice_from"] = now

    def note_holder_prio() -> None:
        if w is not None and w["holder_th"] is not None and cur == w["holder_th"] and cur_prio is not None:
            w["holder_prios"].add(cur_prio)

    def finish_wait(run_cycles: int) -> None:
        nonlocal w
        total = trace.to_us(run_cycles - w["block"])
        blocked = trace.to_us(w["ready"] - w["block"]) if w["ready"] is not None else None
        disp = trace.to_us(run_cycles - w["ready"]) if w["ready"] is not None else None
        tounlock = trace.to_us(w["unlock"] - w["block"]) if w["unlock"] is not None else None
        resolved = w["unlock"] is not None and w["addr"] is not None and w["ready"] is not None
        if blocked is not None:
            mblocked.values_us.append(blocked)
        if disp is not None:
            post.values_us.append(disp)
        holder = w["holder"]
        inv_us = 0
        inv_threads: dict = {}
        hready_us = 0
        known = False
        unlock_in = True
        if w["unlock"] is not None and w["ready"] is not None and w["unlock"] > w["ready"]:
            unlock_in = False
        uncertain = False
        unknown_cyc = 0
        drawn: list = []
        boost = "unknown"
        if holder is not None and w["ready"] is not None:
            h = holder
            tgt = (pid, tid)
            evs = sorted(w["sev"], key=lambda e: e[0])
            state = dict(w["state0"])
            prio = dict(w["prio0"])
            ei = 0

            def apply_until(t, inclusive=True):
                nonlocal ei
                while ei < len(evs) and (evs[ei][0] <= t if inclusive else evs[ei][0] < t):
                    e = evs[ei]
                    state[e[1]] = e[2]
                    if e[3] is not None:
                        prio[e[1]] = e[3]
                    elif trace.wide and e[2] not in ("THCREATE", "THDESTROY"):
                        prio.pop(e[1], None)
                    ei += 1

            for (a, b, runner, rp) in w["slices"]:
                apply_until(a)
                pts = [a] + sorted({e[0] for e in evs if a < e[0] < b})
                for k, t in enumerate(pts):
                    nxt = pts[k + 1] if k + 1 < len(pts) else b
                    apply_until(t)
                    st = state.get(h)
                    hp = prio.get(h)
                    tp = prio.get(tgt)
                    if st is None:
                        uncertain = True
                        unknown_cyc += nxt - t
                        drawn.append((trace.to_us(t - t0), trace.to_us(nxt - t0), runner, None, None, None))
                        continue
                    hready = st in READY_STATES
                    inv_here = False
                    if hready:
                        known = True
                        hready_us += nxt - t
                        r_p = prio.get(runner, rp) if runner is not None else rp
                        other = runner is not None and runner != h and runner != tgt and runner != IDLE
                        if other and (r_p is None or hp is None or tp is None):
                            # a needed priority is missing: this interval cannot be classified
                            unknown_cyc += nxt - t
                        elif (other and hp < r_p < tp):
                            inv_us += nxt - t
                            inv_here = True
                            key = _thread_key(trace, runner[0], runner[1])
                            inv_threads[key] = inv_threads.get(key, 0) + (nxt - t)
                        elif hp is None or tp is None:
                            unknown_cyc += nxt - t
                    drawn.append((trace.to_us(t - t0), trace.to_us(nxt - t0), runner, None, hready, inv_here))
            ei = 0
            state = dict(w["state0"])
            prio = dict(w["prio0"])
            # holder boost, judged against the target priority in force while the holder ran
            seen_run = False
            boost_unknown = False
            boosted = False
            for (a, b, runner, rp) in w["slices"]:
                if runner != h:
                    continue
                apply_until(a)
                pts = [a] + sorted({e[0] for e in evs if a < e[0] < b})
                for k, t in enumerate(pts):
                    apply_until(t)
                    seen_run = True
                    hp = prio.get(h, rp)
                    tp = prio.get(tgt)
                    if hp is None or tp is None:
                        boost_unknown = True
                    elif hp >= tp:
                        boosted = True
            if boosted:
                boost = "boosted"
            elif seen_run and not boost_unknown:
                boost = "unboosted"
        wt = Wait(
            trace.to_us(w["block"] - t0), w["block"], total, blocked, tounlock, disp,
            {k: trace.to_us(c) for k, c in w["others"].items()},
            {k: sorted(v) for k, v in w["others_prio"].items()},
            w["addr"], _thread_key(trace, *holder) if holder else None,
            holder[1] if holder else None, set(w["holder_prios"]), resolved and unlock_in, w["unlock"] is not None,
            w["line"], trace.to_us(w["idle"]))
        wt.inversion_us = trace.to_us(inv_us)
        wt.inversion_threads = {k: trace.to_us(c) for k, c in inv_threads.items()}
        wt.holder_ready_us = trace.to_us(hready_us)
        wt.holder_known_state = known
        wt.uncertain = uncertain
        wt.foreign_unlock = w.get("foreign_unlock", 0)
        wt.unknown_us = trace.to_us(unknown_cyc)
        wt.slices = drawn
        wt.boost = boost
        wt.unlock_in_block = unlock_in
        waits.append(wt)
        w = None

    for ev in trace.events:
        if ev.cls == "INTERRUPT":
            if cur is not None:
                intr_by[cur] = intr_by.get(cur, 0) + 1
            continue
        if ev.cls == "THREAD":
            epid = ev.int_param("pid")
            etid = ev.int_param("tid")
            if epid is None or etid is None:
                problems.append(f"THREAD event {ev.name} at trace line {ev.line_no} has a missing or damaged pid or tid")
                continue
            state_of[(epid, etid)] = ev.name
            # THMUTEX is a mutex wait, not sleeping, so it does not count as a blocked state here
            if (epid, etid) == (pid, tid) and ev.name not in ("THREADY", "THRUNNING", "THCREATE", "THMUTEX"):
                target_block_events.append(ev.cycles)
            if ev.int_param("priority") is not None:
                prio_last[(epid, etid)] = ev.int_param("priority")
            elif trace.wide and ev.name not in ("THCREATE", "THDESTROY"):
                # wide traces print a priority on every other THREAD event; a missing one
                # means this thread's priority is unknown from here, not the earlier value
                prio_last.pop((epid, etid), None)
            mine = (epid, etid) == (pid, tid)
            p = ev.int_param("priority")
            if p is not None:
                prio_of[(epid, etid)] = p
            if ev.name == "THRUNNING":
                if w is not None:
                    slice_upto(ev.cycles)
                    credit(ev.cycles)
                close_seg(ev.cycles)
                seg_start, seg_who, seg_prio = ev.cycles, (epid, etid), p
                cur = (epid, etid)
                cur_prio = p
                labels[cur] = _thread_key(trace, epid, etid)
                if w is not None:
                    w["run_since"] = ev.cycles
                    note_holder_prio()
                if mine:
                    if w is not None:
                        finish_wait(ev.cycles)
                        ready_at = None
                    elif ready_at is not None:
                        wake.values_us.append(trace.to_us(ev.cycles - ready_at))
                        wake_times.append((trace.to_us(ready_at - t0), trace.to_us(ev.cycles - t0)))
                        ready_at = None
            if w is not None and w["ready"] is None:
                w["sev"].append((ev.cycles, (epid, etid), ev.name, ev.int_param("priority")))
            if mine and ev.name == "THREADY":
                if w is not None:
                    if w["ready"] is None:
                        slice_upto(ev.cycles)
                        credit(ev.cycles)
                        w["ready"] = ev.cycles
                elif ready_at is None:
                    ready_at = ev.cycles
            elif mine and ev.name == "THMUTEX":
                if w is not None:
                    problems.append("target blocked on a mutex again before the previous wait ended")
                w = {"block": ev.cycles, "addr": pending_lock_addr, "unlock": None, "holder": None,
                     "holder_th": None, "holder_prios": set(), "ready": None,
                     "others": {}, "others_prio": {}, "run_since": ev.cycles, "line": ev.line_no, "idle": 0,
                     "slices": [], "sev": [], "slice_from": ev.cycles,
                     "state0": dict(state_of), "prio0": dict(prio_last)}
                pending_lock_addr = None
                ready_at = None
        elif ev.cls == "KER_CALL":
            if ev.name.startswith("SYNC_MUTEX_LOCK") and cur == (pid, tid):
                pending_lock_addr = ev.params.get("sync_p")
            elif ev.name.startswith("SYNC_MUTEX_UNLOCK") and w is not None and w["unlock"] is None:
                addr = ev.params.get("sync_p")
                # a mutex is identified by the process and the address: the same virtual
                # address in another process is a different mutex
                if w["addr"] is not None and addr == w["addr"] and cur is not None and cur[0] != pid:
                    w["foreign_unlock"] = w.get("foreign_unlock", 0) + 1
                elif w["addr"] is not None and addr == w["addr"] and cur is not None:
                    w["unlock"] = ev.cycles
                    w["holder"] = cur
                    w["holder_th"] = cur
                    if cur_prio is not None:
                        w["holder_prios"].add(cur_prio)
        elif ev.cls == "USREVENT":
            uid = ev.int_param("id")
            if uid not in (cycle_start, cycle_end):
                continue
            if cur != (pid, tid):
                foreign += 1
                continue
            raw_seq = ev.params.get("d0")
            seq = ev.int_param("d0")
            if raw_seq is None or seq is None:
                problems.append(f"cycle marker {uid} at trace line {ev.line_no} has no valid sequence number (d0)")
                continue
            if seq < 0 or seq > 0xFFFFFFFF:
                # rtbench writes the cycle number as a 32-bit value
                problems.append(f"cycle marker {uid} at trace line {ev.line_no} has a sequence number (d0) "
                                f"outside the 32-bit range: {raw_seq}")
                continue
            if uid == cycle_start:
                seen += 1
                first_start_seen = True
                if seq in open_starts:
                    problems.append(f"duplicate cycle start marker for cycle {seq} at trace line {ev.line_no}")
                elif open_starts:
                    problems.append(f"cycle start marker for cycle {seq} at trace line {ev.line_no} while cycle "
                                    f"{sorted(open_starts)[-1]} is still open (overlapping or nested markers)")
                if last_seq is not None:
                    if seq <= last_seq:
                        problems.append(f"cycle sequence number went from {last_seq} to {seq} at trace line {ev.line_no}")
                    elif seq > last_seq + 1:
                        gaps += seq - last_seq - 1
                d1 = None
                if not lateness_in_d1:
                    d1 = None  # the budget says d1 does not hold the start lateness
                elif "d1" in ev.params:
                    raw = ev.int_param("d1")
                    if raw is None:
                        problems.append(f"cycle start marker at trace line {ev.line_no} has a malformed d1")
                    elif raw < -(1 << 31) or raw > 0xFFFFFFFF:
                        problems.append(f"cycle start marker at trace line {ev.line_no} has a d1 value "
                                        f"outside the 32-bit range: {ev.params.get('d1')}")
                    else:
                        d1 = signed32(raw)
                        late.values_us.append(float(d1))
                else:
                    missing_lateness += 1
                if last_start is not None:
                    delta = trace.to_us(ev.cycles - last_start)
                    if last_seq is not None and seq > last_seq + 1:
                        delta = delta / (seq - last_seq)
                    jitter.values_us.append(abs(delta - period_us))
                last_start = ev.cycles
                last_seq = seq
                open_starts[seq] = ev.cycles
                starts_order.append(seq)
                cycles_rec.append({"seq": seq, "start_cycles": ev.cycles, "start_us": trace.to_us(ev.cycles - t0),
                                   "late_us": d1, "line": ev.line_no})
                if d1 is not None and d1 >= period_us:
                    late_cycles += 1
            else:
                if seq in open_starts:
                    st = open_starts.pop(seq)
                    if ev.cycles < st:
                        problems.append(f"cycle {seq} ends before it starts")
                    elapsed.values_us.append(trace.to_us(ev.cycles - st))
                    completed += 1
                    for c in reversed(cycles_rec):
                        if c["seq"] == seq:
                            c["end_cycles"] = ev.cycles
                            break
                elif not first_start_seen:
                    ends_before_first_start += 1
                else:
                    problems.append(f"cycle end marker for cycle {seq} at trace line {ev.line_no} has no matching start")
    close_seg(trace.events[-1].cycles if trace.events else 0)
    if ends_before_first_start:
        edges.append(f"{ends_before_first_start} cycle end marker(s) before the first start ignored")
    # starts left open: only a trailing start (after the last end) is a trace edge
    unmatched_starts = 0
    if open_starts:
        trailing = starts_order[-1] if starts_order else None
        if len(open_starts) == 1 and trailing in open_starts and completed + len(open_starts) == len(starts_order):
            edges.append("the last cycle start has no end yet (trace edge), ignored")
        else:
            unmatched_starts = len(open_starts)
    unfinished = 1 if w is not None else 0
    open_wait_us = None
    if unfinished:
        end = trace.events[-1].cycles
        stop = w["ready"] if w["ready"] is not None else end
        open_wait_us = trace.to_us(stop - w["block"])
        edges.append("a mutex wait is still open at the last event (trace edge)")

    # which thread was on the CPU when each late cycle's deadline passed
    late_by: dict = {}
    if segments:
        import bisect
        starts_seg = [s[0] for s in segments]
        for c in cycles_rec:
            d1 = c["late_us"]
            if d1 is None or d1 < period_us:
                continue
            deadline_us = trace.to_us(c["start_cycles"] - t0) - d1
            i = bisect.bisect_right(starts_seg, deadline_us) - 1
            if i < 0:
                key = "unknown"
            else:
                s = segments[i]
                key = labels.get((s[2], s[3]), f"{s[2]}/{s[3]}")
                if s[4] is not None:
                    key += f" at priority {s[4]}"
            late_by[key] = late_by.get(key, 0) + 1

    # response time: from the intended release (start marker minus the start lateness in d1)
    # to the cycle end marker
    resp = Series("response_time")
    resp_missing = 0
    for c in cycles_rec:
        c["response_us"] = None
        if "end_cycles" not in c:
            continue
        if c["late_us"] is None:
            resp_missing += 1
            continue
        r = trace.to_us(c["end_cycles"] - c["start_cycles"]) + c["late_us"]
        c["response_us"] = r
        resp.values_us.append(r)
    # cycles that started without sleeping: the target entered no blocked state (for example
    # THNANOSLEEP) between the previous cycle start marker and this one. Counted from the
    # thread states, not from the start lateness.
    nosleep = 0
    nosleep_known = 0
    prev_start = None
    bi = 0
    blocks = sorted(target_block_events)
    for c in cycles_rec:
        st = c["start_cycles"]
        if prev_start is not None:
            nosleep_known += 1
            if not any(prev_start < b <= st for b in blocks):
                nosleep += 1
        prev_start = st
    span = trace.to_us(trace.events[-1].cycles - t0) if trace.events else 0.0
    # the target became READY and had not run again when the trace ended: its wake
    # latency so far is a lower bound
    open_wake = None
    if ready_at is not None and w is None and trace.events:
        open_wake = trace.to_us(trace.events[-1].cycles - ready_at)
    span = trace.to_us(trace.events[-1].cycles - t0) if trace.events else 0.0
    m = Metrics(
        _thread_key(trace, pid, tid), wake, late, jitter, elapsed, mblocked, post, waits,
        seen, gaps, late_cycles, unmatched_starts, 0, foreign, unfinished, span,
        trace.wide, prio_of.get((pid, tid)), cycles_rec, segments)
    m.problems = problems
    m.open_wake_us = open_wake
    m.no_sleep_cycles = nosleep
    m.no_sleep_known = nosleep_known
    wake.times = wake_times
    m.missing_lateness = missing_lateness
    m.completed_cycles = completed
    m.late_by_thread = late_by
    m.intr_by_thread = {labels.get(k, f"{k[0]}/{k[1]}"): v for k, v in intr_by.items()}
    m.run_cycles_by_thread = {labels.get(k, f"{k[0]}/{k[1]}"): trace.to_us(v) / 1000.0 for k, v in run_by.items()}
    m.thread_labels = labels
    m.edge_notes = edges
    m.open_wait_us = open_wait_us
    m.response = resp
    m.period_us = period_us
    m.response_missing = resp_missing
    m.target_ids = (pid, tid)
    return m
