"""kevgate command line.

    kevgate check TRACE --budget BUDGET [--html F] [--junit F] [--json]
    kevgate diff BASELINE CANDIDATE --budget BUDGET
    kevgate threads TRACE
    kevgate run --fault none|hog|inversion|recovery --budget BUDGET --out DIR [...]

TRACE is traceprinter text output, or a .kev file when traceprinter from
QNX SDP 8.0 is on PATH. Exit code 0 means every check passed, 1 means a
budget was broken, 2 means INVALID TRACE or INVALID BUDGET: the input could
not be checked, so no verdict is given.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter

from . import __version__, report
from .budget import ConfigError, InvalidInput, evaluate, inversion_findings, lateness_enabled, load_budget
from .metrics import compute
from .parser import load


def _pick_target(trace, budget) -> tuple[int, int]:
    tgt = budget["target"]
    if tgt.get("pid") is not None:
        pid = int(tgt["pid"])
    else:
        name = tgt.get("process")
        pids = trace.pids_named(name) if name else []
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
            raise InvalidInput(f"no thread named {want!r} in process {pid}")
        if len(tids) > 1:
            raise InvalidInput(f"thread name {want!r} is used by tids {tids}")
        return pid, tids[0]
    tid = int(tgt.get("tid", 1))
    ran = any(ev.cls == "THREAD" and ev.int_param("pid") == pid and ev.int_param("tid") == tid
              for ev in trace.events)
    if not ran:
        raise InvalidInput(f"thread {pid}/{tid} does not appear in the trace")
    return pid, tid


def _ids(trace, budget):
    try:
        return _pick_target(trace, budget)
    except InvalidInput:
        return (0, 0)


def _open_percentile(done: list, lows: list, pct: float, limit: float) -> str:
    """Percentile check with unfinished samples known only as lower bounds.

    Returns "fail" if the percentile is already over the limit with the lower
    bounds, "pass" if even unbounded growth of the unfinished samples cannot push
    it over the limit, otherwise "unknown"."""
    from .metrics import percentile
    if percentile(list(done) + list(lows), pct) > limit:
        return "fail"
    big = max(list(done) + list(lows) + [limit]) * 10 + 1e9
    if percentile(list(done) + [big] * len(lows), pct) > limit:
        return "unknown"
    return "pass"


def validate(trace, metrics, budget, problems_fail: list | None = None) -> list:
    if problems_fail is None:
        problems_fail = []
    problems = list(dict.fromkeys(metrics.problems))
    dmg = [p for p in metrics.problems if "damaged pid or tid" in p]
    if dmg:
        problems = [p for p in problems if "damaged pid or tid" not in p]
        problems.append(f"{len(dmg)} THREAD events have a missing or damaged pid or tid (first: {dmg[0]})")
    b = budget["budget"]
    if not trace.events:
        problems.append("trace has no events")
    if trace.unparsed_lines:
        problems.append(f"{trace.unparsed_lines} lines of the trace could not be parsed")
    if trace.backsteps:
        problems.append(f"{trace.backsteps} timestamps go backwards")
    try:
        declared = int(trace.header.get("TRACE_CPU_NUM", "1"))
    except ValueError:
        declared = 1
    if declared < 1:
        problems.append(f"trace header declares {declared} CPUs")
    odd_cpus = sorted(c for c in trace.cpus if c >= max(declared, 1))
    if odd_cpus and not (len(trace.cpus) > 1 or declared > 1):
        problems.append(f"events use CPU {odd_cpus[0]}, which the header ({declared} CPU) does not have")
    for msg in getattr(trace, "malformed", [])[:3]:
        problems.append(msg)
    if len(trace.cpus) > 1 or declared > 1:
        problems.append(f"trace has {max(len(trace.cpus), declared)} CPUs (header says {declared}, "
                        f"{len(trace.cpus)} seen); kevgate is validated for one CPU only")
    gaps = trace.buffer_gaps()
    if gaps:
        problems.append(f"CONTROL BUFFER sequence gaps: {gaps[:3]}")
    from .budget import CYCLE_KEYS, PRIORITY_KEYS, RESPONSE_KEYS
    uses_cycles = any(k in b for k in CYCLE_KEYS) or "expected_cycles" in b or "cycles_min" in b
    if metrics.cycles_seen == 0 and uses_cycles:
        problems.append("no cycle start markers (USREVENT for the target thread) found")
    if any(k in b for k in PRIORITY_KEYS) and not (metrics.priorities_known and metrics.target_priority is not None):
        problems.append("the budget checks priority inversion or holder boost, but the trace has no thread "
                        "priorities (capture with tracelogger -w)")
    elapsed_keys = {"elapsed_p99_us", "elapsed_max_us"} | RESPONSE_KEYS
    if any(k in b for k in elapsed_keys) and metrics.completed_cycles == 0:
        problems.append("no complete cycles, so cycle elapsed time and response time cannot be measured")
    if any(k in b for k in RESPONSE_KEYS) and not lateness_enabled(budget):
        problems.append("response time needs the start lateness in d1")
    neg = [c for c in metrics.cycles if c.get("response_us") is not None and c["response_us"] < 0]
    if neg:
        problems.append(f"{len(neg)} cycles have a negative response time (first cycle {neg[0]['seq']})")
    if metrics.wake_latency.stats()["count"] == 0:
        problems.append("no wake latency samples for the target thread")
    need = b.get("expected_cycles")
    if need is not None and metrics.completed_cycles != int(need):
        problems.append(f"{metrics.completed_cycles} complete cycles found, budget expects {int(need)}")
    need = b.get("cycles_min")
    if need is not None and metrics.completed_cycles < int(need):
        problems.append(f"{metrics.completed_cycles} complete cycles found, budget needs at least {int(need)}")
    need = b.get("min_wake_samples")
    if need is not None and metrics.wake_latency.stats()["count"] < int(need):
        problems.append(f"{metrics.wake_latency.stats()['count']} wake latency samples, budget needs at least {int(need)}")
    if lateness_enabled(budget) and metrics.missing_lateness:
        problems.append(f"{metrics.missing_lateness} cycle start markers have no d1 lateness value")
    if metrics.unmatched_starts:
        problems.append(f"{metrics.unmatched_starts} cycle start markers inside the trace have no end marker")
    outside = [w for w in metrics.mutex_waits if not w.unlock_in_block]
    if outside:
        problems.append(f"{len(outside)} matched mutex unlocks happened after the target was READY "
                        f"(first at trace line {outside[0].line_no})")
    lim = budget["budget"]
    # The thread that issues the unlock cannot be the thread that is blocked on the
    # same mutex. If the unlock is credited to the target, the holder's own events
    # are missing (for example removed) and the unlock was matched to whichever
    # thread happened to look like it was running.
    own = [w for w in metrics.mutex_waits if w.holder is not None and w.holder == metrics.target]
    if own and any(k in budget["budget"] for k in ("mutex_block_max_us", "priority_inversion_max_us", "unboosted_blocks_max")):
        problems.append(f"{len(own)} mutex unlocks are credited to the blocked target thread itself, so the "
                        f"holder's events are missing and the holder is not known (first at trace line {own[0].line_no})")
    wide = metrics.priorities_known and metrics.target_priority is not None
    if wide and any(k in lim for k in ("priority_inversion_max_us", "unboosted_blocks_max")):
        longest = max((w.inversion_us for w in metrics.mutex_waits), default=0.0)
        pim = lim.get("priority_inversion_max_us")
        if "priority_inversion_max_us" in lim:
            bad = [w for w in metrics.mutex_waits if w.unknown_us > 0 or getattr(w, "uncertain", False)]
            if bad and not longest > float(pim):
                problems.append(f"{len(bad)} mutex blocks have missing holder state or priority evidence, so the "
                                f"longest priority inversion ({longest:.1f} us) is only a lower bound and could be "
                                f"over the {float(pim):g} us limit (first at trace line {bad[0].line_no})")
        if "unboosted_blocks_max" in lim:
            unk = [w for w in metrics.mutex_waits if w.holder is not None and getattr(w, "boost", "unknown") == "unknown"]
            confirmed = sum(1 for w in metrics.mutex_waits if w.holder is not None and w.boost == "unboosted")
            if unk and not confirmed > float(lim["unboosted_blocks_max"]):
                problems.append(f"{len(unk)} mutex blocks have no priority evidence for the holder boost check "
                                f"(first at trace line {unk[0].line_no})")
    if metrics.unfinished_waits and any(k in lim for k in ("mutex_block_max_us", "priority_inversion_max_us",
                                                             "unboosted_blocks_max")):
            # the wait has no end, so its blocked time and inversion time are only lower bounds
            ow = metrics.open_wait_us or 0.0
            mbm = lim.get("mutex_block_max_us")
            proven = mbm is not None and ow > float(mbm)
            if proven:
                problems_fail.append(f"a mutex wait is still open at the end of the trace and has already lasted "
                                     f"{ow:.1f} us, over the {float(mbm):g} us mutex block limit")
            else:
                problems.append(f"a mutex wait is still open at the end of the trace ({ow:.1f} us so far), so its "
                                "blocked time and inversion time are not known yet")
    if (lim.get("deadline_us") is not None and "completion_misses_max" in lim and lateness_enabled(budget)
            and trace.events):
        last_ev = trace.events[-1].cycles
        pending = [c for c in metrics.cycles if "end_cycles" not in c and c.get("late_us") is not None
                   and trace.to_us(last_ev - c["start_cycles"]) + c["late_us"] <= float(lim["deadline_us"])]
        if pending:
            problems.append(f"cycle {pending[0]['seq']} has no end marker and has not reached the completion "
                            "deadline yet, so it is not known whether it finishes in time")
    ow = getattr(metrics, "open_wake_us", None)
    if ow is not None and trace.events:
        vals = metrics.wake_latency.values_us
        for k in ("wake_latency_max_us",):
            if k in lim:
                if ow > float(lim[k]):
                    problems_fail.append(f"the target was READY at the end of the trace and had already waited "
                                         f"{ow:.1f} us to run, over the {float(lim[k]):g} us wake latency limit")
                else:
                    problems.append(f"the target was READY at the end of the trace and had not run again "
                                    f"({ow:.1f} us so far), so its last wake latency is not known yet")
        for k, pct in (("wake_latency_p95_us", 95), ("wake_latency_p99_us", 99)):
            if k in lim:
                verdict = _open_percentile(vals, [ow], pct, float(lim[k]))
                if verdict == "fail":
                    problems_fail.append(f"the target was READY at the end of the trace and had already waited "
                                         f"{ow:.1f} us to run, which puts wake latency p{pct} over the "
                                         f"{float(lim[k]):g} us limit")
                elif verdict == "unknown":
                    problems.append(f"the target was READY at the end of the trace and had not run again "
                                    f"({ow:.1f} us so far), so wake latency p{pct} is not known yet")
    if "jitter_max_us" in lim and metrics.jitter.stats()["count"] == 0:
        problems.append("fewer than two cycle starts, so period jitter cannot be measured")
    # cycles that started but have no end marker: their elapsed and response times are lower bounds
    open_cycles = [c for c in metrics.cycles if "end_cycles" not in c and c.get("start_cycles") is not None]
    if open_cycles and trace.events:
        last_ev = trace.events[-1].cycles
        el_lim = lim.get("elapsed_max_us")
        for c in open_cycles:
            so_far = trace.to_us(last_ev - c["start_cycles"])
            if el_lim is not None and so_far > float(el_lim):
                problems_fail.append(f"cycle {c['seq']} has no end marker and has already run {so_far:.1f} us, "
                                     f"over the {float(el_lim):g} us elapsed limit")
                break
        else:
            if el_lim is not None:
                problems.append("a cycle has no end marker, so its elapsed time is not known yet")
        if "elapsed_p99_us" in lim:
            lows = [trace.to_us(last_ev - c["start_cycles"]) for c in open_cycles]
            verdict = _open_percentile(metrics.elapsed.values_us, lows, 99, float(lim["elapsed_p99_us"]))
            if verdict == "fail":
                problems_fail.append(f"a cycle has no end marker and has already run {max(lows):.1f} us, which "
                                     f"puts the elapsed p99 over the {float(lim['elapsed_p99_us']):g} us limit")
            elif verdict == "unknown":
                problems.append("a cycle has no end marker, so the elapsed p99 is not known yet")
        lows = [trace.to_us(last_ev - c["start_cycles"]) + c["late_us"]
                for c in open_cycles if c.get("late_us") is not None]
        if "response_max_us" in lim and lows:
            rl = float(lim["response_max_us"])
            if max(lows) > rl:
                problems_fail.append(f"a cycle has no end marker and its response time is already "
                                     f"{max(lows):.1f} us, over the {rl:g} us response limit")
            else:
                problems.append("a cycle has no end marker, so its response time is not known yet")
        if "response_p99_us" in lim and lateness_enabled(budget) and lows:
            verdict = _open_percentile(metrics.response.values_us, lows, 99, float(lim["response_p99_us"]))
            if verdict == "fail":
                problems_fail.append(f"a cycle has no end marker and its response time is already {max(lows):.1f} us, "
                                     f"which puts the response p99 over the {float(lim['response_p99_us']):g} us limit")
            elif verdict == "unknown":
                problems.append("a cycle has no end marker, so the response p99 is not known yet")
    unresolved = [w for w in metrics.mutex_waits if not w.resolved and w.unlock_in_block]
    if unresolved:
        problems.append(f"{len(unresolved)} mutex waits could not be matched to a mutex address and unlock "
                        f"(first at trace line {unresolved[0].line_no})")
    return problems


def run_check(trace_path, budget):
    trace = load(trace_path)
    pid, tid = _pick_target(trace, budget)
    ev = budget.get("events", {})
    metrics = compute(trace, pid, tid, float(budget["budget"]["period_us"]),
                      int(ev.get("cycle_start", 100)), int(ev.get("cycle_end", 101)),
                      bool(ev.get("lateness_in_d1", True)))
    dl = budget["budget"].get("deadline_us")
    metrics.deadline_misses = sum(1 for c in metrics.cycles if c["late_us"] is not None and dl is not None
                                  and c["late_us"] >= dl)
    metrics.completion_misses = sum(1 for c in metrics.cycles if c.get("response_us") is not None and dl is not None
                                    and c["response_us"] > dl)
    over = [c["response_us"] - dl for c in metrics.cycles if c.get("response_us") is not None and dl is not None
            and c["response_us"] > dl]
    metrics.max_overrun_us = max(over) if over else 0.0
    if dl is not None and lateness_enabled(budget) and trace.events:
        last_ev = trace.events[-1].cycles
        proven_open = [c for c in metrics.cycles if "end_cycles" not in c and c.get("late_us") is not None
                       and trace.to_us(last_ev - c["start_cycles"]) + c["late_us"] > dl]
        metrics.completion_misses += len(proven_open)
        for c in proven_open:
            over.append(trace.to_us(last_ev - c["start_cycles"]) + c["late_us"] - dl)
        metrics.max_overrun_us = max(over) if over else 0.0
    proven_fail: list = []
    problems = validate(trace, metrics, budget, proven_fail)
    verdicts = evaluate(metrics, budget)
    inv, mode = inversion_findings(metrics, budget)
    d = report.as_dict(metrics, verdicts, inv, trace)
    d["inversion_mode"] = mode
    d["invalid"] = problems
    # unfinished measurements: what is still open at the last event, as lower bounds
    unf = {"mutex_wait_open": bool(metrics.unfinished_waits),
           "mutex_wait_open_us": round(metrics.open_wait_us, 1) if metrics.open_wait_us is not None else None,
           "wake_open": getattr(metrics, "open_wake_us", None) is not None,
           "wake_open_us": round(metrics.open_wake_us, 1) if getattr(metrics, "open_wake_us", None) is not None else None,
           "cycles_without_end_marker": sum(1 for c in metrics.cycles if "end_cycles" not in c),
           "mutex_blocks_with_missing_evidence": sum(
               1 for w in metrics.mutex_waits if w.unknown_us > 0 or getattr(w, "uncertain", False)),
           "mutex_blocks_with_unknown_holder_boost": sum(
               1 for w in metrics.mutex_waits if w.holder is not None and getattr(w, "boost", "unknown") == "unknown")}
    d["unfinished"] = unf
    d["lateness_checked"] = lateness_enabled(budget)
    lim = budget["budget"]
    if "priority_inversion_max_us" in lim:
        pv = next(v for v in verdicts if v.key == "priority_inversion_max_us")
        d["inversion_policy"] = (f"priority inversion findings fail the run when the longest is over "
                                 f"{pv.limit:g} us (priority_inversion_max_us)")
        d["inversion_limited"] = True
    else:
        d["inversion_policy"] = ("priority inversion findings are reported only; the budget sets no "
                                 "priority_inversion_max_us")
        d["inversion_limited"] = False
    d["deadline_us"] = lim.get("deadline_us")
    d["completion_misses"] = getattr(metrics, "completion_misses", 0)
    d["max_overrun_us"] = round(getattr(metrics, "max_overrun_us", 0.0), 1)
    d["deadline_misses"] = metrics.deadline_misses
    d["cycles_started_without_sleeping"] = getattr(metrics, "no_sleep_cycles", 0)
    d["cycles_with_known_lateness"] = getattr(metrics, "no_sleep_known", 0)
    if proven_fail and not problems:
        d["pass"] = False
        d["result"] = "FAIL"
        d["proven_failures"] = proven_fail
    elif problems:
        d["pass"] = False
        d["result"] = "INVALID"
    else:
        d["result"] = "PASS" if d["pass"] else "FAIL"
    return trace, metrics, d


def _exit(d) -> int:
    return 2 if d["invalid"] else (0 if d["pass"] else 1)


def invalid_dict(msg: str) -> dict:
    return {"result": "INVALID", "pass": False, "invalid": [str(msg)]}


def cmd_check(a) -> int:
    try:
        budget = load_budget(a.budget)
        trace, metrics, d = run_check(a.trace, budget)
    except ConfigError as exc:
        return _invalid_outputs(a, f"{exc}", 3)
    except (OSError, ValueError, InvalidInput) as exc:
        return _invalid_outputs(a, f"{exc}")
    except Exception as exc:  # traceprinter failure
        if type(exc).__name__ != "CalledProcessError":
            raise
        return _invalid_outputs(a, f"traceprinter failed: {exc}")
    print(report.to_json(d) if a.json else report.text(d))
    if a.html:
        with open(a.html, "w", encoding="utf-8") as fh:
            fh.write(report.html_report(d, metrics, budget, f"kevgate: {a.trace}", trace, *_ids(trace, budget)))
    if a.junit:
        with open(a.junit, "w", encoding="utf-8") as fh:
            fh.write(report.junit(d))
    return _exit(d)


def _invalid_outputs(a, msg: str, code: int = 2) -> int:
    d = invalid_dict(msg)
    if code == 3:
        d["result"] = "CONFIG ERROR"
    if getattr(a, "json", False):
        print(json.dumps(d, indent=2))
    print(f"kevgate: {'CONFIG ERROR' if code == 3 else 'INVALID INPUT'}: {msg}", file=sys.stderr)
    if getattr(a, "junit", None):
        with open(a.junit, "w", encoding="utf-8") as fh:
            fh.write(report.junit(d))
    if getattr(a, "html", None):
        with open(a.html, "w", encoding="utf-8") as fh:
            fh.write(report.html_invalid(d, f"kevgate: {a.trace}"))
    return code


def cmd_diff(a) -> int:
    budget = load_budget(a.budget)
    _, _, base = run_check(a.baseline, budget)
    _, _, cand = run_check(a.candidate, budget)
    print(f"{'check':<24} {'baseline':>10} {'candidate':>10} {'change':>9}  limit")
    for b, c in zip(base["verdicts"], cand["verdicts"]):
        delta = c["measured"] - b["measured"]
        flag = "" if c["pass"] else "  FAIL"
        print(f"{c['check']:<24} {b['measured']:>10.1f} {c['measured']:>10.1f} {delta:>+9.1f}  {c['limit']:.1f}{flag}")
    print(f"{'inversion findings':<24} {len(base['inversion_candidates']):>10} {len(cand['inversion_candidates']):>10}")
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
    from .runner import add_parser
    add_parser(sub)
    a = p.parse_args(argv)
    try:
        return a.fn(a)
    except ConfigError as exc:
        print(f"kevgate: CONFIG ERROR: {exc}", file=sys.stderr)
        return 3
    except (OSError, ValueError, InvalidInput) as exc:
        print(f"kevgate: INVALID INPUT: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
