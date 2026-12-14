"""kevgate command line.

    kevgate check TRACE --budget BUDGET [--html F] [--junit F] [--json]
    kevgate diff BASELINE CANDIDATE --budget BUDGET
    kevgate threads TRACE

TRACE is traceprinter text output, or a .kev file when traceprinter from
QNX SDP 8.0 is on PATH. Exit code 0 means every check passed, 1 means a
budget was broken, 2 means INVALID TRACE or INVALID BUDGET: the input could
not be checked, so no verdict is given.
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter

from . import __version__, report
from .budget import InvalidInput, evaluate, inversion_candidates, load_budget
from .metrics import compute
from .parser import load


def _pick_target(trace, budget) -> tuple[int, int]:
    tgt = budget["target"]
    if tgt.get("pid") is not None:
        pid = int(tgt["pid"])
    else:
        name = tgt.get("process")
        pids = trace.pids_named(name) if name else []
        # A pid that never ran a thread in this trace is not a live match.
        live = {ev.int_param("pid") for ev in trace.events if ev.cls == "THREAD"}
        pids = [p for p in pids if p in live] or pids
        if not pids:
            raise InvalidInput(f"no process named {name!r} in the trace "
                               f"(seen: {', '.join(sorted(set(trace.process_names.values()))) or 'none'})")
        if len(pids) > 1:
            raise InvalidInput(f"{len(pids)} live processes are named {name!r} ({', '.join(map(str, pids))}); "
                               "set pid in [target] to pick one")
        pid = pids[0]
    if "thread" in tgt:
        want = tgt["thread"]
        tids = [t for (p, t), n in trace.thread_names.items() if p == pid and n == want]
        if not tids:
            raise InvalidInput(f"no thread named {want!r} in process {pid} (thread names need "
                               "PROCTHREAD_NAME events, which the committed fast mode traces do not have)")
        if len(tids) > 1:
            raise InvalidInput(f"thread name {want!r} is used by tids {tids}")
        return pid, tids[0]
    tid = int(tgt.get("tid", 1))
    ran = any(ev.cls == "THREAD" and ev.int_param("pid") == pid and ev.int_param("tid") == tid
              for ev in trace.events)
    if not ran:
        raise InvalidInput(f"thread {pid}/{tid} does not appear in the trace")
    return pid, tid


def validate(trace, metrics, pid, tid) -> list:
    problems = []
    if not trace.events:
        problems.append("trace has no events")
    if len(trace.cpus) > 1:
        problems.append(f"trace has {len(trace.cpus)} CPUs; kevgate is validated for one CPU only")
    gaps = trace.buffer_gaps()
    if gaps:
        problems.append(f"CONTROL BUFFER sequence gaps: {gaps[:3]}")
    if metrics.cycles_seen == 0:
        problems.append("no cycle start markers (USREVENT for the target thread) found")
    if metrics.wake_latency.stats()["count"] == 0:
        problems.append("no wake latency samples for the target thread")
    if metrics.unmatched_starts or metrics.unmatched_ends:
        problems.append(f"unmatched cycle markers: {metrics.unmatched_starts} starts without an end, "
                        f"{metrics.unmatched_ends} ends without a start")
    if metrics.unfinished_waits:
        problems.append("the trace ends while the target thread is still blocked on a mutex")
    return problems


def run_check(trace_path, budget):
    trace = load(trace_path)
    pid, tid = _pick_target(trace, budget)
    ev = budget.get("events", {})
    metrics = compute(trace, pid, tid, float(budget["budget"]["period_us"]),
                      int(ev.get("cycle_start", 100)), int(ev.get("cycle_end", 101)))
    problems = validate(trace, metrics, pid, tid)
    verdicts = evaluate(metrics, budget)
    inv, mode = inversion_candidates(metrics, budget, budget["target"].get("lock_holder_tid"))
    d = report.as_dict(metrics, verdicts, inv, trace)
    d["inversion_mode"] = mode
    d["invalid"] = problems
    if problems:
        d["pass"] = False
        d["result"] = "INVALID"
    else:
        d["result"] = "PASS" if d["pass"] else "FAIL"
    return trace, metrics, d


def _exit(d) -> int:
    return 2 if d["invalid"] else (0 if d["pass"] else 1)


def cmd_check(a) -> int:
    budget = load_budget(a.budget)
    trace, metrics, d = run_check(a.trace, budget)
    print(report.to_json(d) if a.json else report.text(d))
    if a.html:
        with open(a.html, "w", encoding="utf-8") as fh:
            fh.write(report.html_report(d, metrics, budget, f"kevgate: {a.trace}", trace, *_ids(trace, budget)))
    if a.junit:
        with open(a.junit, "w", encoding="utf-8") as fh:
            fh.write(report.junit(d))
    return _exit(d)


def cmd_diff(a) -> int:
    budget = load_budget(a.budget)
    _, _, base = run_check(a.baseline, budget)
    _, _, cand = run_check(a.candidate, budget)
    print(f"{'check':<24} {'baseline':>10} {'candidate':>10} {'change':>9}  limit")
    for b, c in zip(base["verdicts"], cand["verdicts"]):
        delta = c["measured"] - b["measured"]
        flag = "" if c["pass"] else "  FAIL"
        print(f"{c['check']:<24} {b['measured']:>10.1f} {c['measured']:>10.1f} {delta:>+9.1f}  {c['limit']:.1f}{flag}")
    print(f"{'inversion candidates':<24} {len(base['inversion_candidates']):>10} {len(cand['inversion_candidates']):>10}")
    if base["invalid"] or cand["invalid"]:
        print("RESULT: INVALID (" + "; ".join(base["invalid"] + cand["invalid"]) + ")")
        return 2
    print("RESULT: PASS" if cand["pass"] else "RESULT: FAIL (candidate breaks the budget)")
    return 0 if cand["pass"] else 1


def cmd_threads(a) -> int:
    trace = load(a.trace)
    counts = Counter((ev.int_param("pid"), ev.int_param("tid"))
                     for ev in trace.events if ev.cls == "THREAD" and ev.name == "THRUNNING")
    print(f"{'pid':>10} {'tid':>4} {'runs':>6}  process")
    for (pid, tid), n in counts.most_common(a.top):
        print(f"{pid:>10} {tid:>4} {n:>6}  {trace.process_names.get(pid, '?')}")
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="kevgate", description="QNX kernel trace timing gate")
    p.add_argument("--version", action="version", version=f"kevgate {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", help="check one trace against a budget")
    c.add_argument("trace")
    c.add_argument("--budget", required=True)
    c.add_argument("--html")
    c.add_argument("--junit")
    c.add_argument("--json", action="store_true")
    c.set_defaults(fn=cmd_check)
    d = sub.add_parser("diff", help="compare a candidate trace with a baseline")
    d.add_argument("baseline")
    d.add_argument("candidate")
    d.add_argument("--budget", required=True)
    d.set_defaults(fn=cmd_diff)
    t = sub.add_parser("threads", help="list the busiest threads in a trace")
    t.add_argument("trace")
    t.add_argument("--top", type=int, default=15)
    t.set_defaults(fn=cmd_threads)
    a = p.parse_args(argv)
    try:
        return a.fn(a)
    except (OSError, ValueError, InvalidInput, subprocess_error()) as exc:
        print(f"kevgate: INVALID INPUT: {exc}", file=sys.stderr)
        return 2


def subprocess_error():
    import subprocess
    return subprocess.CalledProcessError


if __name__ == "__main__":
    raise SystemExit(main())


def _ids(trace, budget):
    try:
        return _pick_target(trace, budget)
    except InvalidInput:
        return (0, 0)
