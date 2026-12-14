#!/usr/bin/env python3
"""Build traces/MATRIX.md from the committed JSON results of repeated runs.

    python3 tools/matrix.py traces/matrix budgets/rtbench.toml
"""

import glob
import json
import os
import sys


def main(folder, budget):
    modes = ["clean", "hog", "inversion", "recovery"]
    rows = []
    counts = {}
    for m in modes:
        files = sorted(glob.glob(os.path.join(folder, f"r3_{m}_*.json")),
                       key=lambda p: int(p.rsplit("_", 1)[1].split(".")[0]))
        c = {"PASS": 0, "FAIL": 0, "INVALID": 0}
        for p in files:
            d = json.load(open(p))
            c[d["result"]] += 1
            failed = ", ".join(v["check"] for v in d["verdicts"] if not v["pass"]) or "-"
            inh = d.get("priority_inheritance") or {}
            inh_s = (f"{inh['holder_ran_at_target_priority']} of {inh['blocks']}" if inh.get("blocks") else "-")
            rows.append(f"| {os.path.basename(p).replace('.json', '')} | {d['result']} | "
                        f"{d['wake_latency']['p99_us']:.1f} | {d['cycle_elapsed']['p99_us']:.1f} | "
                        f"{d['mutex_blocked']['max_us']:.1f} | {len(d['inversion_candidates'])} | {inh_s} | {failed} |")
        counts[m] = (len(files), c)
    print("# Repeated runs on the QNX 8.0 VM\n")
    print(f"Budget: `{budget}`, unchanged between runs. Each run is a fresh capture with `capture.sh` "
          "(wide events, 2,000 cycles at 1 kHz, interferer burn 2,000 us). The JSON output of every run is in "
          "`traces/matrix/`, including the runs that did not give the expected result.\n")
    print("| Mode | Runs | PASS | FAIL | INVALID |")
    print("|---|---|---|---|---|")
    for m in modes:
        n, c = counts[m]
        print(f"| {m} | {n} | {c['PASS']} | {c['FAIL']} | {c['INVALID']} |")
    print("\n| Run | Result | Wake p99 (us) | Cycle elapsed p99 (us) | Longest mutex blocked (us) | "
          "Inversion findings | Holder at priority 40 | Failed checks |")
    print("|---|---|---|---|---|---|---|---|")
    print("\n".join(rows))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
