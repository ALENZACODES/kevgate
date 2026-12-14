"""Budget file loading, validity checks and pass or fail verdicts."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass

from .metrics import Metrics

CHECKS = [
    # budget key, metric label, getter
    ("wake_latency_p99_us", "wake latency p99", lambda m: m.wake_latency.stats()["p99_us"]),
    ("wake_latency_max_us", "wake latency max", lambda m: m.wake_latency.stats()["max_us"]),
    ("start_lateness_p99_us", "cycle start lateness p99", lambda m: m.start_lateness.stats()["p99_us"]),
    ("late_cycles_max", "late cycles (start lateness >= period)", lambda m: float(m.late_cycles)),
    ("jitter_max_us", "period jitter max", lambda m: m.jitter.stats()["max_us"]),
    ("elapsed_p99_us", "cycle elapsed time p99", lambda m: m.elapsed.stats()["p99_us"]),
    ("elapsed_max_us", "cycle elapsed time max", lambda m: m.elapsed.stats()["max_us"]),
    ("mutex_block_max_us", "longest mutex blocked time",
     lambda m: max((b.blocked_us or 0.0 for b in m.mutex_waits), default=0.0)),
    ("cycle_gaps_max", "gaps in cycle numbers", lambda m: float(m.cycle_gaps)),
]
# Older key names, still accepted.
ALIASES = {"exec_p99_us": "elapsed_p99_us", "exec_max_us": "elapsed_max_us",
           "missed_cycles_max": "cycle_gaps_max"}
KNOWN_BUDGET = {k for k, _, _ in CHECKS} | set(ALIASES) | {"period_us"}
KNOWN_TARGET = {"process", "pid", "tid", "thread", "lock_holder_tid"}
KNOWN_EVENTS = {"cycle_start", "cycle_end"}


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
    limits = [k for k in b if k != "period_us"]
    if not limits:
        raise InvalidInput("budget has no limits, nothing to check")
    for k, v in b.items():
        if not isinstance(v, (int, float)) or v < 0:
            raise InvalidInput(f"budget {k} must be a non-negative number")
    for old, new in ALIASES.items():
        if old in b:
            if new in b:
                raise InvalidInput(f"budget has both {old} and {new}")
            b[new] = b.pop(old)
    tgt = data["target"]
    if "process" not in tgt and "pid" not in tgt:
        raise InvalidInput("budget [target] needs process or pid")
    return data


def evaluate(metrics: Metrics, budget: dict) -> list:
    limits = budget["budget"]
    out = []
    for key, label, get in CHECKS:
        if key in limits:
            out.append(Verdict(key, label, float(limits[key]), float(get(metrics))))
    return out


def inversion_candidates(metrics: Metrics, budget: dict, holder_tid: int | None = None) -> tuple[list, str]:
    """Mutex waits over budget during which a thread other than the holder ran.

    Returns (candidates, mode). mode is "priority" when the trace was captured
    with wide events and carries thread priorities: then a candidate needs a
    thread that ran with a LOWER priority than the target. Otherwise mode is
    "heuristic": any thread other than the holder that ran counts, and the
    result is only a candidate.
    """
    limit = float(budget["budget"].get("mutex_block_max_us", float("inf")))
    mode = "priority" if metrics.priorities_known and metrics.target_priority is not None else "heuristic"
    found = []
    for w in metrics.mutex_waits:
        blocked = w.blocked_us if w.blocked_us is not None else w.total_us
        if blocked <= limit:
            continue
        others = []
        for key, us in w.others.items():
            if w.holder is not None and key.split()[0] == w.holder.split()[0]:
                continue  # the thread that held and released the mutex is expected to run
            if mode == "priority":
                p = w.others_prio.get(key)
                if p is None or p >= metrics.target_priority:
                    continue
            others.append((key, us))
        if others:
            found.append((w, sorted(others, key=lambda kv: -kv[1])))
    return found, mode
