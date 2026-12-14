#!/usr/bin/env python3
"""Print one markdown row per trace, from kevgate's own JSON output.

    python3 tools/summarize.py budgets/rtbench.toml traces/*.txt
"""

import json
import os
import subprocess
import sys


def main(budget, paths):
    print("| Trace | Result | Wake p99 (us) | Cycle elapsed p99 (us) | Longest mutex blocked (us) | "
          "Late cycles | Mutex waits | Inversion findings | Start lateness p50 (us) |")
    print("|---|---|---|---|---|---|---|---|---|")
    for p in paths:
        r = subprocess.run([sys.executable, "-m", "kevgate", "check", p, "--budget", budget, "--json"],
                           capture_output=True, text=True)
        d = json.loads(r.stdout)
        blocked = d["mutex_blocked"]["max_us"]
        print(f"| `{os.path.basename(p)}` | {d['result']} | {d['wake_latency']['p99_us']:.1f} | "
              f"{d['cycle_elapsed']['p99_us']:.1f} | {blocked:.1f} | {d['late_cycles']} | {d['mutex_waits']} | "
              f"{len(d['inversion_candidates'])} | {d['start_lateness']['p50_us']:.0f} |")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
