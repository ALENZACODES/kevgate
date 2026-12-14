#!/usr/bin/env python3
"""Check that captured trace data has not changed since it was committed.

Compares every .kev.gz and .txt.gz file under traces/ and runs/ with the same
file at a reference commit. Files added after the reference commit are only
listed. Needs full history (actions/checkout with fetch-depth: 0).

    python3 tools/check_trace_data.py [REF]
"""

import subprocess
import sys

REF = sys.argv[1] if len(sys.argv) > 1 else "83c9187"


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout


def blobs(ref):
    out = {}
    for line in git("ls-tree", "-r", ref, "--", "traces", "runs").splitlines():
        meta, path = line.split("\t", 1)
        if path.endswith((".kev.gz", ".txt.gz")):
            out[path] = meta.split()[2]
    return out


def main():
    try:
        base = blobs(REF)
    except subprocess.CalledProcessError:
        print(f"reference commit {REF} is not available; use fetch-depth: 0")
        return 2
    head = blobs("HEAD")
    changed = sorted(p for p in base if p in head and base[p] != head[p])
    missing = sorted(p for p in base if p not in head)
    added = sorted(p for p in head if p not in base)
    print(f"trace data files at {REF}: {len(base)}, at HEAD: {len(head)}, added since: {len(added)}")
    for p in changed:
        print(f"CHANGED {p}")
    for p in missing:
        print(f"MISSING {p}")
    if changed or missing:
        return 1
    print("trace and event data unchanged")
    return 0


if __name__ == "__main__":
    sys.exit(main())
