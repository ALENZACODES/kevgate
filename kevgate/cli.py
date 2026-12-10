"""kevgate command line.

    kevgate check TRACE --budget BUDGET [--html F] [--junit F] [--json]
    kevgate diff BASELINE CANDIDATE --budget BUDGET
    kevgate threads TRACE

TRACE is traceprinter text output, or a .kev file when traceprinter from
QNX SDP 8.0 is on PATH. Exit code 0 means every check passed, 1 means a
budget was broken, 2 means the input could not be used.
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter

from . import __version__, report
from .budget import evaluate, inversion_candidates, load_budget
from .metrics import compute
from .parser import load


def _pick_target(trace, budget):
    tgt = budget["target"]
    pid = tgt.get("pid")
    if pid is None:
        name = tgt.get("process")
        pids = trace.pids_named(name) if name else []
        if not pids:
            raise SystemExit(f"kevgate: no process named {name!r} in the trace "
                             f"(seen: {', '.join(sorted(set(trace.process_names.values()))) or 'none'})")
        counts = Counter(ev.int_param("pid") for ev in trace.events if ev.cls == "THREAD")
        pid = max(pids, key=lambda p: counts.get(p, 0))
    return int(pid), int(tgt.get("tid", 1)), tgt.get("lock_holder_tid")


def run_check(trace_path, budget):
    trace = load(trace_path)
    pid, tid, holder_tid = _pick_target(trace, budget)
    ev = budget.get("events", {})
    metrics = compute(trace, pid, tid, float(budget["budget"]["period_us"]),
                      int(ev.get("cycle_start", 100)), int(ev.get("cycle_end", 101)))
    verdicts = evaluate(metrics, budget)
    holder_key = f"{pid}/{holder_tid}" if holder_tid is not None else None
    inv = inversion_candidates(metrics, budget, holder_key)
    return trace, metrics, report.as_dict(metrics, verdicts, inv, trace)


def cmd_check(a) -> int:
    budget = load_budget(a.budget)
    trace, metrics, d = run_check(a.trace, budget)
    print(report.to_json(d) if a.json else report.text(d))
    if a.html:
        with open(a.html, "w", encoding="utf-8") as fh:
            fh.write(report.html_report(d, metrics, budget, f"kevgate: {a.trace}"))
    if a.junit:
        with open(a.junit, "w", encoding="utf-8") as fh:
            fh.write(report.junit(d))
    return 0 if d["pass"] else 1


def cmd_diff(a) -> int:
    budget = load_budget(a.budget)
    _, _, base = run_check(a.baseline, budget)
    _, _, cand = run_check(a.candidate, budget)
    print(f"{'check':<22} {'baseline':>10} {'candidate':>10} {'change':>9}  limit")
    for b, c in zip(base["verdicts"], cand["verdicts"]):
        delta = c["measured"] - b["measured"]
        flag = "" if c["pass"] else "  FAIL"
        print(f"{c['check']:<22} {b['measured']:>10.1f} {c['measured']:>10.1f} {delta:>+9.1f}  {c['limit']:.1f}{flag}")
    print(f"{'inversion candidates':<22} {len(base['inversion_candidates']):>10} {len(cand['inversion_candidates']):>10}")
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
    except (OSError, ValueError) as exc:
        print(f"kevgate: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
