"""Budget file loading, validity checks and pass or fail verdicts."""

from __future__ import annotations

import math
import tomllib
from dataclasses import dataclass

from .metrics import IDLE, Metrics

CHECKS = [
    # budget key, metric label, getter
    ("wake_latency_p99_us", "wake latency p99", lambda m: m.wake_latency.stats()["p99_us"]),
    ("wake_latency_max_us", "wake latency max", lambda m: m.wake_latency.stats()["max_us"]),
    ("start_lateness_p99_us", "cycle start lateness p99", lambda m: m.start_lateness.stats()["p99_us"]),
    ("late_cycles_max", "late starts (start lateness >= period)", lambda m: float(m.late_cycles)),
    ("deadline_misses_max", "late starts (start lateness >= deadline_us)", lambda m: float(m.deadline_misses)),
    ("jitter_max_us", "period jitter max", lambda m: m.jitter.stats()["max_us"]),
    ("elapsed_p99_us", "cycle elapsed time p99", lambda m: m.elapsed.stats()["p99_us"]),
    ("elapsed_max_us", "cycle elapsed time max", lambda m: m.elapsed.stats()["max_us"]),
    ("mutex_block_max_us", "longest mutex blocked time",
     lambda m: max((b.blocked_us for b in m.mutex_waits if b.blocked_us is not None), default=0.0)),
    ("cycle_gaps_max", "gaps in cycle numbers", lambda m: float(m.cycle_gaps)),
]
ALIASES = {"exec_p99_us": "elapsed_p99_us", "exec_max_us": "elapsed_max_us",
           "missed_cycles_max": "cycle_gaps_max"}
COUNT_KEYS = {"expected_cycles", "cycles_min", "min_wake_samples"}
LATENESS_KEYS = {"start_lateness_p99_us", "late_cycles_max", "deadline_misses_max"}
KNOWN_BUDGET = {k for k, _, _ in CHECKS} | set(ALIASES) | {"period_us", "deadline_us"} | COUNT_KEYS
KNOWN_TARGET = {"process", "pid", "tid", "thread", "lock_holder_tid"}
KNOWN_EVENTS = {"cycle_start", "cycle_end", "lateness_in_d1"}


class InvalidInput(Exception):
    """The trace or the budget cannot be checked. Exit code 2."""


@dataclass
class Verdict:
    key: str
    label: str
    limit: float
    measured: float

    @property
    def passed(self) -> bool:
        return self.measured <= self.limit


def load_budget(path: str) -> dict:
    with open(path, "rb") as fh:
        try:
            data = tomllib.load(fh)
        except tomllib.TOMLDecodeError as exc:
            raise InvalidInput(f"budget file {path} is not valid TOML: {exc}") from exc
    for section in ("target", "budget"):
        if section not in data:
            raise InvalidInput(f"budget file {path} is missing [{section}]")
    unknown = []
    for section, known in (("budget", KNOWN_BUDGET), ("target", KNOWN_TARGET), ("events", KNOWN_EVENTS)):
        for key in data.get(section, {}):
            if key not in known:
                unknown.append(f"[{section}] {key}")
    extra = [s for s in data if s not in ("target", "budget", "events")]
    if unknown or extra:
        raise InvalidInput("unknown keys in budget: " + ", ".join(unknown + extra))
    b = data["budget"]
    if "period_us" not in b:
        raise InvalidInput("budget needs period_us")
    if not [k for k in b if k != "period_us"]:
        raise InvalidInput("budget has no limits, nothing to check")
    for k, v in b.items():
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
            raise InvalidInput(f"budget {k} must be a finite number")
        if k in COUNT_KEYS or k in ("cycle_gaps_max", "missed_cycles_max", "late_cycles_max", "deadline_misses_max"):
            if v < 0:
                raise InvalidInput(f"budget {k} must not be negative")
        elif v <= 0:
            raise InvalidInput(f"budget {k} must be a positive number")
    if "deadline_misses_max" in b and "deadline_us" not in b:
        raise InvalidInput("deadline_misses_max needs deadline_us")
    for old, new in ALIASES.items():
        if old in b:
            if new in b:
                raise InvalidInput(f"budget has both {old} and {new}")
            b[new] = b.pop(old)
    tgt = data["target"]
    if "process" not in tgt and "pid" not in tgt:
        raise InvalidInput("budget [target] needs process or pid")
    lat = data.get("events", {}).get("lateness_in_d1", False)
    if not isinstance(lat, bool):
        raise InvalidInput("[events] lateness_in_d1 must be true or false")
    return data


def lateness_enabled(budget: dict) -> bool:
    return bool(budget.get("events", {}).get("lateness_in_d1", False))


def evaluate(metrics: Metrics, budget: dict) -> list:
    limits = budget["budget"]
    out = []
    for key, label, get in CHECKS:
        if key in limits:
            out.append(Verdict(key, label, float(limits[key]), float(get(metrics))))
    return out


UNEXPLAINED_FACTOR = 10


def _split(key: str) -> tuple[int, int]:
    a, b = key.split()[0].split("/")
    return int(a), int(b)


def inversion_findings(metrics: Metrics, budget: dict) -> tuple[list, str]:
    """Mutex blocks over budget during which another thread ran.

    Returns (findings, mode). Each finding is (wait, threads, kind) where kind is
    "inversion" or "candidate".

    Priority mode (wide traces, priorities recorded): a thread counts as an
    interferer only if holder priority < its priority < target priority, using
    the priorities seen while the target was blocked. The idle thread is never
    an interferer. A block where some other lower priority thread ran but the
    holder priority is not known is reported as a candidate.
    Heuristic mode (fast traces, no priorities): any thread other than the
    holder and idle that ran counts, and the result is a candidate.
    """
    limit = float(budget["budget"].get("mutex_block_max_us", float("inf")))
    mode = "priority" if metrics.priorities_known and metrics.target_priority is not None else "heuristic"
    found = []
    for w in metrics.mutex_waits:
        if w.blocked_us is None or w.blocked_us <= limit:
            continue
        holder_id = _split(w.holder) if w.holder else None
        hp = min(w.holder_prios) if w.holder_prios else None
        hits = []
        unsure = []
        for key, us in w.others.items():
            th = _split(key)
            if th == IDLE or th == holder_id:
                continue
            if mode == "heuristic":
                hits.append((key, us))
                continue
            prios = w.others_prio.get(key) or []
            lower_than_target = [p for p in prios if p < metrics.target_priority]
            if not lower_than_target:
                continue  # ran at or above the target priority: ordinary preemption
            if hp is None:
                unsure.append((key, us))
            elif any(p > hp for p in lower_than_target):
                hits.append((key, us))
            # otherwise the thread ran at or below the holder priority: not an inversion
        if hits:
            kind = "inversion" if mode == "priority" else "candidate"
            if kind == "inversion" and w.blocked_us > UNEXPLAINED_FACTOR * limit:
                # far longer than the budget and than the interferer bursts in this workload:
                # the cause is not established, so it stays a candidate
                kind = "candidate"
            found.append((w, sorted(hits, key=lambda kv: -kv[1]), kind))
        elif unsure:
            found.append((w, sorted(unsure, key=lambda kv: -kv[1]), "candidate"))
    return found, mode


# old name kept for callers
inversion_candidates = inversion_findings
