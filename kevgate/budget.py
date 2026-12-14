"""Budget file loading, validity checks and pass or fail verdicts."""

from __future__ import annotations

import math
import tomllib
from dataclasses import dataclass

from .metrics import IDLE, Metrics

CHECKS = [
    # budget key, metric label, getter
    ("wake_latency_p95_us", "wake latency p95", lambda m: m.wake_latency.stats()["p95_us"]),
    ("wake_latency_p99_us", "wake latency p99", lambda m: m.wake_latency.stats()["p99_us"]),
    ("wake_latency_max_us", "wake latency max", lambda m: m.wake_latency.stats()["max_us"]),
    ("start_lateness_p99_us", "cycle start lateness p99", lambda m: m.start_lateness.stats()["p99_us"]),
    ("late_cycles_max", "late starts (start lateness >= period)", lambda m: float(m.late_cycles)),
    ("deadline_misses_max", "late starts (start lateness >= deadline_us)", lambda m: float(m.deadline_misses)),
    ("jitter_max_us", "period jitter max", lambda m: m.jitter.stats()["max_us"]),
    ("elapsed_p99_us", "cycle elapsed time p99", lambda m: m.elapsed.stats()["p99_us"]),
    ("elapsed_max_us", "cycle elapsed time max", lambda m: m.elapsed.stats()["max_us"]),
    ("mutex_block_max_us", "longest mutex blocked time",
     lambda m: max([b.blocked_us for b in m.mutex_waits if b.blocked_us is not None]
                   + ([m.open_wait_us] if m.open_wait_us is not None else []), default=0.0)),
    ("response_p99_us", "response time p99 (intended release to cycle end)", lambda m: m.response.stats()["p99_us"]),
    ("response_max_us", "response time max (intended release to cycle end)", lambda m: m.response.stats()["max_us"]),
    ("completion_misses_max", "cycles finished after deadline_us from the intended release",
     lambda m: float(getattr(m, "completion_misses", 0))),
    ("cycle_gaps_max", "gaps in cycle numbers", lambda m: float(m.cycle_gaps)),
    ("priority_inversion_max_us", "longest priority inversion (threads between holder and target priority ran while the holder was ready)",
     lambda m: max((b.inversion_us for b in m.mutex_waits), default=0.0)),
    ("unboosted_blocks_max", "blocks where the holder never ran at or above the target priority",
     lambda m: float(unboosted_blocks(m))),
]
ALIASES = {"exec_p99_us": "elapsed_p99_us", "exec_max_us": "elapsed_max_us",
           "missed_cycles_max": "cycle_gaps_max"}
COUNT_KEYS = {"expected_cycles", "cycles_min", "min_wake_samples", "unboosted_blocks_max",
              "cycle_gaps_max", "missed_cycles_max", "late_cycles_max", "deadline_misses_max",
              "completion_misses_max"}
LATENESS_KEYS = {"start_lateness_p99_us", "late_cycles_max", "deadline_misses_max"}
RESPONSE_KEYS = {"response_p99_us", "response_max_us", "completion_misses_max"}
PRIORITY_KEYS = {"priority_inversion_max_us", "unboosted_blocks_max"}
CYCLE_KEYS = {"elapsed_p99_us", "elapsed_max_us", "jitter_max_us", "start_lateness_p99_us", "late_cycles_max",
              "deadline_misses_max", "cycle_gaps_max", "response_p99_us", "response_max_us", "completion_misses_max"}
KNOWN_BUDGET = {k for k, _, _ in CHECKS} | set(ALIASES) | {"period_us", "deadline_us"} | COUNT_KEYS
KNOWN_TARGET = {"process", "pid", "tid", "thread", "lock_holder_tid"}
KNOWN_EVENTS = {"cycle_start", "cycle_end", "lateness_in_d1"}


class InvalidInput(Exception):
    """The trace or the budget cannot be checked. Exit code 2."""


class ConfigError(InvalidInput):
    """The budget file has a value of the wrong type or shape. Exit code 3."""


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
    for section in ("budget", "target", "events"):
        if section in data and not isinstance(data[section], dict):
            raise ConfigError(f"[{section}] must be a table, got {data[section]!r}")
    unknown = []
    for section, known in (("budget", KNOWN_BUDGET), ("target", KNOWN_TARGET), ("events", KNOWN_EVENTS)):
        for key in data.get(section, {}):
            if key not in known:
                unknown.append(f"[{section}] {key}")
    extra = [s for s in data if s not in ("target", "budget", "events")]
    if unknown or extra:
        raise InvalidInput("unknown keys in budget: " + ", ".join(unknown + extra))
    b = data["budget"]
    tgt0 = data["target"]
    ev0 = data.get("events", {})
    if not isinstance(b, dict) or not isinstance(tgt0, dict) or not isinstance(ev0, dict):
        raise ConfigError("[budget], [target] and [events] must be tables")
    if "process" in tgt0 and not isinstance(tgt0["process"], str):
        raise ConfigError(f"[target] process must be a string, got {tgt0['process']!r}")
    if "thread" in tgt0 and not isinstance(tgt0["thread"], str):
        raise ConfigError("[target] thread must be a string")
    for k in ("pid", "tid", "lock_holder_tid"):
        if k in tgt0 and (isinstance(tgt0[k], bool) or not isinstance(tgt0[k], int) or tgt0[k] < 0):
            raise ConfigError(f"[target] {k} must be a non-negative integer, got {tgt0[k]!r}")
    for k in ("cycle_start", "cycle_end"):
        if k in ev0 and (isinstance(ev0[k], bool) or not isinstance(ev0[k], int)):
            raise ConfigError(f"[events] {k} must be an integer, got {ev0[k]!r}")
    if "period_us" not in b:
        raise InvalidInput("budget needs period_us")
    verdict_keys = {k for k, _, _ in CHECKS} | set(ALIASES)
    if not [k for k in b if k in verdict_keys]:
        raise InvalidInput("budget has no limits that produce a verdict (only period_us or sample count keys)")
    for k, v in b.items():
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
            raise InvalidInput(f"budget {k} must be a finite number")
        if k in COUNT_KEYS:
            if not isinstance(v, int):
                raise ConfigError(f"budget {k} must be an integer, got {v!r}")
            if v < 0:
                raise InvalidInput(f"budget {k} must not be negative")
        elif k == "priority_inversion_max_us":
            if v < 0:
                raise InvalidInput("budget priority_inversion_max_us must not be negative")
        elif v <= 0:
            raise InvalidInput(f"budget {k} must be a positive number")
    ev_ids = data.get("events", {})
    if ev_ids.get("cycle_start", 100) == ev_ids.get("cycle_end", 101):
        raise ConfigError("[events] cycle_start and cycle_end must be different event ids")
    lat0 = data.get("events", {}).get("lateness_in_d1")
    if lat0 is False:
        bad = [k for k in b if k in LATENESS_KEYS or k in RESPONSE_KEYS]
        if bad:
            raise ConfigError("budget uses " + ", ".join(bad) + " but [events] lateness_in_d1 is false, "
                              "so start lateness and response time cannot be measured")
    for k in ("deadline_misses_max", "completion_misses_max"):
        if k in b and "deadline_us" not in b:
            raise InvalidInput(f"{k} needs deadline_us")
    for old, new in ALIASES.items():
        if old in b:
            if new in b:
                raise InvalidInput(f"budget has both {old} and {new}")
            b[new] = b.pop(old)
    tgt = data["target"]
    if "process" not in tgt and "pid" not in tgt:
        raise InvalidInput("budget [target] needs process or pid")
    if "lateness_in_d1" not in data.get("events", {}):
        raise ConfigError("[events] must set lateness_in_d1 to true or false, so it is clear whether d1 of the "
                          "cycle start marker holds the start lateness")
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


def unboosted_blocks(m: Metrics) -> int:
    tp = m.target_priority
    if tp is None or not m.priorities_known:
        return 0
    # judged against the target priority in force while the holder ran (metrics sets Wait.boost)
    return sum(1 for w in m.mutex_waits if w.holder is not None and getattr(w, "boost", None) == "unboosted")


def _split(key: str) -> tuple[int, int]:
    a, b = key.split()[0].split("/")
    return int(a), int(b)


def inversion_findings(metrics: Metrics, budget: dict) -> tuple[list, str]:
    """Mutex blocks during which a priority inversion shows in the thread states.

    Returns (findings, mode). Each finding is (wait, threads, kind) where kind is
    "inversion" or "candidate".

    Priority mode (wide traces, priorities recorded): a block is a priority
    inversion when inversion_us > 0, that is, a thread with
    holder priority < its priority < target priority ran while the holder was
    READY. The idle thread is never counted.
    Heuristic mode (fast traces, no priorities): a block over the mutex limit
    during which another thread ran is reported as a candidate.
    """
    limit = float(budget["budget"].get("mutex_block_max_us", float("inf")))
    mode = "priority" if metrics.priorities_known and metrics.target_priority is not None else "heuristic"
    found = []
    for w in metrics.mutex_waits:
        if mode == "priority":
            if w.inversion_us > 0:
                hits = sorted(w.inversion_threads.items(), key=lambda kv: -kv[1])
                # the holder's state was not recorded for part of the block, so the
                # attribution is not certain: report it as a candidate
                kind = "candidate" if getattr(w, "uncertain", False) else "inversion"
                found.append((w, hits, kind))
            continue
        if w.blocked_us is None or w.blocked_us <= limit:
            continue
        holder_id = _split(w.holder) if w.holder else None
        hits = []
        for key, us in w.others.items():
            th = _split(key)
            if th == IDLE or th == holder_id:
                continue
            hits.append((key, us))
        if hits:
            found.append((w, sorted(hits, key=lambda kv: -kv[1]), "candidate"))
    return found, mode


# old name kept for callers
inversion_candidates = inversion_findings
