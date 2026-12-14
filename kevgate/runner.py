"""kevgate run: capture a trace on a QNX target over ssh and check it.

    kevgate run --target root@192.168.56.101 --fault inversion --budget budgets/rtbench.toml --out runs

Needs ssh and scp, and ssh access to the target. The target must already have
./rtbench and ./capture.sh in the remote directory (default /tmp). traceprinter
runs on this host if it is on PATH, otherwise on the target only if it has it.
"""

from __future__ import annotations

import datetime
import os
import shutil
import subprocess
import sys


def add_parser(sub) -> None:
    r = sub.add_parser("run", help="capture on a QNX target over ssh, then check")
    r.add_argument("--target", required=True, help="ssh destination, for example root@192.168.56.101")
    r.add_argument("--fault", default="none", choices=["none", "hog", "inversion", "recovery"])
    r.add_argument("--budget", required=True)
    r.add_argument("--out", default="runs")
    r.add_argument("--remote-dir", default="/tmp")
    r.add_argument("--timeout", type=int, default=120, help="seconds allowed for each step")
    r.add_argument("--ssh-opt", action="append", default=[], help="extra ssh option, repeatable")
    r.set_defaults(fn=cmd_run)


def _run(cmd, timeout, **kw):
    print("+ " + " ".join(cmd), file=sys.stderr)
    return subprocess.run(cmd, timeout=timeout, check=True, **kw)


def cmd_run(a) -> int:
    from .cli import main as cli_main
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    name = "clean" if a.fault == "none" else a.fault
    out = os.path.join(a.out, f"{name}-{stamp}")
    os.makedirs(out, exist_ok=False)
    opts = []
    for o in a.ssh_opt:
        opts += ["-o", o]
    remote_name = f"kevgate-{name}-{stamp}"
    try:
        _run(["ssh", *opts, a.target,
              f"cd {a.remote_dir} && sh ./capture.sh {a.fault} {remote_name}"], a.timeout)
        _run(["scp", *opts, f"{a.target}:{a.remote_dir}/{remote_name}.kev", out], a.timeout)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        print(f"kevgate run: capture failed: {exc}", file=sys.stderr)
        return 2
    kev = os.path.join(out, f"{remote_name}.kev")
    txt = os.path.join(out, f"{name}.txt")
    tp = shutil.which("traceprinter")
    if not tp:
        print("kevgate run: traceprinter is not on PATH. Source qnxsdp-env first, then run: "
              f"traceprinter -f {kev} > {txt}", file=sys.stderr)
        return 2
    try:
        with open(txt, "w") as fh:
            _run([tp, "-f", kev], a.timeout, stdout=fh)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        print(f"kevgate run: traceprinter failed: {exc}", file=sys.stderr)
        return 2
    rc = cli_main(["check", txt, "--budget", a.budget,
                   "--html", os.path.join(out, f"{name}.html"),
                   "--junit", os.path.join(out, f"{name}.xml")])
    with open(os.path.join(out, f"{name}.json"), "w") as fh:
        subprocess.run([sys.executable, "-m", "kevgate", "check", txt, "--budget", a.budget, "--json"],
                       stdout=fh, timeout=a.timeout)
    print(f"kevgate run: outputs in {out}", file=sys.stderr)
    return rc
