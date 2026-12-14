#!/usr/bin/env python3
"""Re-check every repeated-run trace and write its JSON result. Every attempt is kept.

    python3 tools/matrix_run.py traces/matrix budgets/rtbench.toml

Reads traces/matrix/r3_<mode>_<n>.txt.gz (or .txt) and writes r3_<mode>_<n>.json next to it.
"""

import glob
import hashlib
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from kevgate.budget import load_budget  # noqa: E402
from kevgate.cli import run_check  # noqa: E402
from kevgate.report import to_json  # noqa: E402


def main(folder, budget_path):
    budget = load_budget(budget_path)
    traces = sorted(glob.glob(os.path.join(folder, "r3_*.txt.gz")) + glob.glob(os.path.join(folder, "r3_*.txt")))
    for t in traces:
        d = run_check(t, budget)[2]
        d["trace_sha256"] = hashlib.sha256(open(t, "rb").read()).hexdigest()
        d["budget_sha256"] = hashlib.sha256(open(budget_path, "rb").read()).hexdigest()
        out = t[:-3] if t.endswith(".gz") else t
        with open(out[:-4] + ".json", "w", encoding="utf-8") as fh:
            fh.write(to_json(d) + "\n")
        print(os.path.basename(out), d["result"], file=sys.stderr)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
