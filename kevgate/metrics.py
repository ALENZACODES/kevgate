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
