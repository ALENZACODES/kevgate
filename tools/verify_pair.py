"""Compare two kevgate run folders (for example an inversion run and a recovery run).

    py tools/verify_pair.py INVERSION_RUN RECOVERY_RUN

Reads both manifest.json files, recomputes the sha256 of every recorded output
(decompressing .gz copies first) and prints whether the budget, the rtbench
executable, the interferer burn length and the timer mode match, whether each
run's files match their manifest, and whether remote cleanup was confirmed.
Exit 0 when every line is YES, 1 otherwise.
"""

import gzip
import hashlib
import json
import os
import sys


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_manifest(d):
    with open(os.path.join(d, "manifest.json"), encoding="utf-8") as fh:
        return json.load(fh)


def files_ok(d, m):
    files = m.get("files") or {}
    if not files:
        return False
    for name, want in files.items():
        path = os.path.join(d, name)
        if os.path.isfile(path):
            with open(path, "rb") as fh:
                data = fh.read()
        elif os.path.isfile(path + ".gz"):
            with gzip.open(path + ".gz", "rb") as fh:
                data = fh.read()
        elif name == "rtbench":
            continue  # the built executable is not kept in the repository; its hash is compared above
        else:
            return False
        if sha(data) != want:
            return False
    return True


def main(argv):
    if len(argv) != 3:
        print(__doc__.strip().splitlines()[2].strip(), file=sys.stderr)
        return 2
    a, b = argv[1], argv[2]
    try:
        ma, mb = read_manifest(a), read_manifest(b)
    except (OSError, ValueError) as exc:
        print(f"verify_pair: cannot read a manifest: {exc}", file=sys.stderr)
        return 2
    def same(key, default=None):
        va, vb = ma.get(key, default), mb.get(key, default)
        return va is not None and va == vb
    names = [os.path.basename(os.path.normpath(x)).split("-")[0].capitalize() for x in (a, b)]
    rows = [
        ("Budget hash matches", same("budget_sha256")),
        ("Executable hashes recorded in both manifests match (the executable itself is not kept)", same("rtbench_sha256")),
        ("Interferer burn matches", same("burn_us")),
        ("Timer mode matches", same("timer", "sleep")),  # manifests before the --timer option used sleep
        (f"{names[0]} output files verified", files_ok(a, ma)),
        (f"{names[1]} output files verified", files_ok(b, mb)),
        ("Remote cleanup confirmed", ma.get("cleanup") == "removed" and mb.get("cleanup") == "removed"),
    ]
    for label, ok in rows:
        print(f"{label + ':':<27}{'YES' if ok else 'NO'}")
    for d, m in ((a, ma), (b, mb)):
        print(f"{os.path.basename(os.path.normpath(d))}: result {m.get('result')}, exit code {m.get('exit_code')}, "
              f"commit {str(m.get('git_commit'))[:7]}, git_dirty {m.get('git_dirty')}")
    return 0 if all(ok for _, ok in rows) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
