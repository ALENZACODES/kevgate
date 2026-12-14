#!/usr/bin/env python3
"""Write traces/RESULTS.md: every committed capture in one place, under both budgets.

    python3 tools/results.py > traces/RESULTS.md

For each capture it reports the result recorded when the capture was committed
and the result when the same trace is checked again now with
budgets/rtbench.toml and the current kevgate. Attempts that failed before any
capture are listed too.
"""

import glob
import gzip
import hashlib
import json
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from kevgate.budget import load_budget  # noqa: E402
from kevgate.cli import run_check  # noqa: E402

BUDGET = os.path.join(ROOT, "budgets", "rtbench.toml")
OLD = os.path.join(ROOT, "budgets", "rtbench-p99.toml")
EXPECT = {"clean": "PASS", "hog": "FAIL", "inversion": "FAIL", "recovery": "PASS"}


def recheck(path, budget):
    tmp = None
    if path.endswith(".gz"):
        fd, tmp = tempfile.mkstemp(suffix=".txt")
        with gzip.open(path, "rb") as src, os.fdopen(fd, "wb") as dst:
            dst.write(src.read())
        path = tmp
    try:
        d = run_check(path, budget)[2]
    finally:
        if tmp:
            os.remove(tmp)
    failed = ", ".join(v["check"] for v in d.get("verdicts", []) if not v["pass"])
    return d["result"], failed or "-", d


def val(d, key, stat):
    s = d.get(key) or {}
    v = s.get(stat) if isinstance(s, dict) else None
    return f"{v:.1f}" if isinstance(v, (int, float)) else "-"


def runs(folder):
    out = []
    for d in sorted(glob.glob(os.path.join(ROOT, folder, "*/"))):
        mp = os.path.join(d, "manifest.json")
        if not os.path.isfile(mp):
            continue
        m = json.load(open(mp))
        mode = os.path.basename(d.rstrip("/")).split("-")[0]
        txt = sorted(glob.glob(os.path.join(d, "*.txt.gz")) + glob.glob(os.path.join(d, "*.txt")))
        txt = [t for t in txt if not t.endswith(".out")]
        js = sorted(glob.glob(os.path.join(d, "*.json")))
        js = [j for j in js if not j.endswith("manifest.json")]
        recorded = m.get("result", "?")
        if folder.endswith("validation-p95"):
            recorded = recorded + " (p95 budget)"
        if recorded.startswith("ERROR"):
            recorded = "ERROR (no trace)"
        out.append({"run": os.path.basename(d.rstrip("/")), "mode": mode, "recorded": recorded,
                    "trace": txt[0] if txt else None, "timer": m.get("timer", "sleep"),
                    "cleanup": m.get("cleanup", "-")})
    return out


def row(r, now, old):
    if r["trace"] is None:
        return f"| {r['run']} | {r['mode']} | {r['timer']} | {r['recorded']} | no trace | no trace | - | - | - |"
    res_now, failed, d = recheck(r["trace"], now)
    res_old = recheck(r["trace"], old)[0] if old else "-"
    nos = d.get("cycles_started_without_sleeping", "-")
    return (f"| {r['run']} | {r['mode']} | {r['timer']} | {r['recorded']} | {res_old} | {res_now} | "
            f"{val(d, 'wake_latency', 'p95_us')} | {val(d, 'wake_latency', 'p99_us')} | {failed if res_now != 'PASS' else '-'} |")


HEAD = ("| Run | Mode | Timer | Recorded at capture | Rechecked, p99 budget | Rechecked, current budget | "
        "Wake p95 (us) | Wake p99 (us) | Failed checks, current budget |\n"
        "|---|---|---|---|---|---|---|---|---|")


def tally(rs, now, mode_filter=None):
    c = {}
    for r in rs:
        if r["trace"] is None:
            continue
        if mode_filter and r["timer"] != mode_filter:
            continue
        res = recheck(r["trace"], now)[0]
        exp = EXPECT.get(r["mode"])
        k = r["mode"]
        a, b = c.get(k, (0, 0))
        c[k] = (a + (res == exp), b + 1)
    return c


def main():
    now = load_budget(BUDGET)
    old = load_budget(OLD) if os.path.isfile(OLD) else None
    print("# Every capture, in one place\n")
    print("This file is written by `python3 tools/results.py`. It lists every trace committed in this "
          "repository: the reference traces, the earlier run in `runs/` and the hand-run timer captures, the 40 development captures, the 20 fresh validation captures, "
          "the 21 attempts that failed before any capture, the timer experiment and the strict deadline runs. "
          "Each row gives the result recorded when the capture was committed (under the budget in force then) "
          "and the result when the same trace is checked again now, both with the old p99 budget "
          "(`budgets/rtbench-p99.toml`, the `budgets/rtbench.toml` frozen at 7bc6b9f) and with the current "
          "`budgets/rtbench.toml`.\n")
    print(f"Current budget sha256: `{hashlib.sha256(open(BUDGET, 'rb').read()).hexdigest()}`. "
          "Expected results: clean PASS, hog FAIL, inversion FAIL, recovery PASS.\n")

    sections = []
    # reference traces
    print("## Reference traces\n")
    print("| Trace | Rechecked, p99 budget | Rechecked, current budget | Wake p95 (us) | Wake p99 (us) |")
    print("|---|---|---|---|---|")
    for t in ["clean", "hog", "inversion", "wide-clean", "wide-hog", "wide-inversion", "wide-recovery"]:
        p = os.path.join(ROOT, "traces", t + ".txt")
        rn, _, d = recheck(p, now)
        ro = recheck(p, old)[0] if old else "-"
        print(f"| traces/{t}.txt | {ro} | {rn} | {val(d, 'wake_latency', 'p95_us')} | {val(d, 'wake_latency', 'p99_us')} |")
    print()

    print("## Development captures (40)\n")
    print(HEAD)
    dev = []
    for t in sorted(glob.glob(os.path.join(ROOT, "traces", "matrix", "r3_*.txt.gz"))):
        name = os.path.basename(t)[:-7]
        dev.append({"run": name, "mode": name.split("_")[1], "recorded": "-", "trace": t, "timer": "sleep"})
    for r in dev:
        print(row(r, now, old))
    print()
    sections.append(("Development captures", dev, None))

    val_runs = runs("traces/validation")
    fresh = [r for r in val_runs if r["trace"] is not None]
    errs = [r for r in val_runs if r["trace"] is None]
    print(f"## Fresh validation captures ({len(fresh)}), frozen p99 policy at 7bc6b9f\n")
    print(HEAD)
    for r in fresh:
        print(row(r, now, old))
    print()
    print(f"## Attempts that failed before any capture ({len(errs)})\n")
    print("These are not trace verdicts. Each failed at the capture step and produced no trace; see "
          "`traces/validation/VALIDATION.md` for the cause.\n")
    print("| Attempt | Mode | Result | Cleanup |\n|---|---|---|---|")
    for r in errs:
        print(f"| {r['run']} | {r['mode']} | {r['recorded']} | {r['cleanup']} |")
    print()
    sections += [("Fresh validation captures", fresh, None)]

    te = runs("traces/timer-experiment")
    print(f"## Timer experiment ({len(te)} captures, taken after the fresh validation)\n")
    print(HEAD)
    for r in te:
        print(row(r, now, old))
    print()
    sections += [("Timer experiment, sleep mode", te, "sleep"), ("Timer experiment, periodic timer", te, "timer")]

    dl = runs("traces/timer-experiment/deadline-profile-attempt")
    print(f"## Strict deadline profile runs ({len(dl)} captures)\n")
    print("These runs were captured with `budgets/deadline.toml` and every one failed that strict profile. "
          "The columns below check the same traces with the regression budgets.\n")
    print(HEAD)
    for r in dl:
        print(row(r, now, old))
    print()
    sections.append(("Strict deadline profile runs", dl, None))
    extra = sorted(glob.glob(os.path.join(ROOT, "traces", "validation-p95", "*/")))
    if extra:
        nv = [r for r in runs("traces/validation-p95")]
        print(f"## New validation captures after the p95 change ({len(nv)} attempts)\n")
        print(HEAD)
        for r in nv:
            print(row(r, now, old))
        print()
        sections.append(("New validation captures (p95 budget)", nv, None))

    others = []
    for d in sorted(glob.glob(os.path.join(ROOT, "runs", "*/"))):
        txt = sorted(glob.glob(os.path.join(d, "*.txt.gz")))
        if txt:
            others.append((os.path.relpath(d.rstrip("/"), ROOT), os.path.basename(d.rstrip("/")).split("-")[0],
                           txt[0], "earlier `kevgate run` capture, kept in `runs/`"))
    for t in sorted(glob.glob(os.path.join(ROOT, "traces", "timer-experiment", "deadline-profile-attempt",
                                           "*", "timer.txt.gz"))):
        others.append((os.path.relpath(os.path.dirname(t), ROOT), "recovery", t,
                       "timer capture run by hand over ssh"))
    if others:
        print(f"## Other committed traces ({len(others)})\n")
        print("These traces are committed but are not part of the sets above, so they are not counted in the "
              "totals. The timer captures are rtbench runs made with the periodic timer clock, not with nanosleep.\n")
        print("| Trace | Mode | Rechecked, p99 budget | Rechecked, current budget | What it is |")
        print("|---|---|---|---|---|")
        for name, mode, path, what in others:
            try:
                ro = recheck(path, old)[0]
                rn = recheck(path, now)[0]
            except Exception as exc:  # traceprinter error output, not a trace
                ro = rn = "INVALID INPUT"
            print(f"| {name} | {mode} | {ro} | {rn} | {what} |")
        print()

    print("## Totals: captures giving the expected result\n")
    print("| Set | Budget | " + " | ".join(f"{m}" for m in EXPECT) + " | Total |")
    print("|---|---|" + "---|" * (len(EXPECT) + 1))
    for label, rs, tf in sections:
        for bname, b in (("p99 (old)", old), ("current", now)):
            if b is None:
                continue
            c = tally(rs, b, tf)
            cells = [f"{c[m][0]} of {c[m][1]}" if m in c else "-" for m in EXPECT]
            tot = (sum(v[0] for v in c.values()), sum(v[1] for v in c.values()))
            print(f"| {label} | {bname} | " + " | ".join(cells) + f" | {tot[0]} of {tot[1]} |")
    print(f"\nCapture-step errors with no trace: {len(errs)}.")
    print()
    print('## Captured run files and the name change\n\nCommit feb6e4c changed 154 captured run files: 77 HTML reports and 77 manifest.json files. In the HTML reports only the author name text changed. In the manifests the only other change is the sha256 recorded for those HTML reports, which was updated so each manifest still matches its report. No trace or event data changed: every .kev.gz and .txt.gz file is byte-identical to 83c9187, and `python3 tools/check_trace_data.py aabb62f` checks this in CI. The `git_commit`, budget and source hashes in the manifests still name the commit that made each capture (aabb62f for the new validation set, earlier commits for older runs), not feb6e4c or later commits.\n')


if __name__ == "__main__":
    main()
