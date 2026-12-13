"""Budget file loading and pass or fail verdicts."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass

from .metrics import Metrics

CHECKS = [
    # budget key, metric label, getter
    ("wake_latency_p99_us", "wake latency p99", lambda m: m.wake_latency.stats()["p99_us"]),
    ("wake_latency_max_us", "wake latency max", lambda m: m.wake_latency.stats()["max_us"]),
    ("jitter_max_us", "period jitter max", lambda m: m.jitter.stats()["max_us"]),
    ("exec_p99_us", "cycle exec time p99", lambda m: m.exec_time.stats()["p99_us"]),
    ("exec_max_us", "cycle exec time max", lambda m: m.exec_time.stats()["max_us"]),
    ("mutex_block_max_us", "longest mutex wait",
     lambda m: max((b.duration_us for b in m.mutex_blocks), default=0.0)),
    ("missed_cycles_max", "missed cycles", lambda m: float(m.missed_cycles)),
]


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
        data = tomllib.load(fh)
    for section in ("target", "budget"):
        if section not in data:
            raise ValueError(f"budget file {path} is missing [{section}]")
    if "period_us" not in data["budget"]:
        raise ValueError("budget needs period_us")
    return data


def evaluate(metrics: Metrics, budget: dict) -> list:
    limits = budget["budget"]
    out = []
    for key, label, get in CHECKS:
        if key in limits:
            out.append(Verdict(key, label, float(limits[key]), float(get(metrics))))
    return out


def inversion_candidates(metrics: Metrics, budget: dict, holder_key: str | None = None) -> list:
    """Mutex waits over budget during which a thread other than the lock holder ran.

    holder_key is "pid/tid" of the thread expected to hold the lock. Time that
    the holder runs while the critical thread waits is expected; time that any
    other thread runs in that window is what a priority inversion looks like.
    """
    limit = float(budget["budget"].get("mutex_block_max_us", float("inf")))
    found = []
    for b in metrics.mutex_blocks:
        if b.duration_us <= limit:
            continue
        intruders = [(k, v) for k, v in b.others.items() if k.split()[0] != holder_key]
        if intruders:
            found.append((b, sorted(intruders, key=lambda kv: -kv[1])))
    return found
