"""kevgate run: build, deploy, capture on a QNX target over ssh, then check.

    kevgate run --target root@192.168.56.101 --fault inversion --budget budgets/rtbench.toml --out runs

Steps: preflight (ssh works, capture tools on the target), build rtbench with qcc
(or use --binary), copy rtbench and capture.sh to the remote directory (default
/tmp), capture into /dev/shmem, fetch the .kev, convert it with traceprinter -o,
check it once, and write text, JSON, JUnit, HTML and a sha256 manifest into
runs/<fault>-<run id>/. Every step has a timeout. Remote files of this run are
removed at the end unless --keep-remote is given.

Exit codes: 0 PASS, 1 FAIL, 2 INVALID trace or failed run step, 3 budget config error.
"""

from __future__ import annotations

import datetime
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
TARGET_SRC = os.path.join(os.path.dirname(HERE), "target")
SAFE = re.compile(r"^[A-Za-z0-9_./:@-]+$")


class RunError(Exception):
    pass


class _Done(Exception):
    """Analysis failed and artifacts were written."""


def _git_info() -> dict:
    root = os.path.dirname(HERE)
    info = {"git_commit": None, "git_dirty": None}
    try:
        c = subprocess.run(["git", "-C", root, "rev-parse", "HEAD"], capture_output=True, text=True, timeout=10)
        if c.returncode == 0:
            info["git_commit"] = c.stdout.strip()
            # untracked files (such as earlier run folders) do not count; modified tracked files do
            st = subprocess.run(["git", "-C", root, "status", "--porcelain", "--untracked-files=no"],
                                capture_output=True, text=True, timeout=10)
            info["git_dirty"] = bool(st.stdout.strip()) if st.returncode == 0 else None
            if st.returncode == 0:
                info["git_modified_tracked"] = [ln[3:] for ln in st.stdout.splitlines() if ln.strip()]
    except (OSError, subprocess.TimeoutExpired):
        pass
    return info


def add_parser(sub) -> None:
    r = sub.add_parser("run", help="build, capture on a QNX target over ssh, then check")
    r.add_argument("--target", required=True, help="ssh destination, for example root@192.168.56.101")
    r.add_argument("--fault", default="none", choices=["none", "hog", "inversion", "recovery"])
    r.add_argument("--budget", required=True)
    r.add_argument("--out", default="runs")
    r.add_argument("--remote-dir", default="/tmp", help="directory on the target for rtbench and capture.sh")
    r.add_argument("--remote-out", default="/dev/shmem", help="directory on the target where the .kev is written")
    r.add_argument("--binary", help="already built rtbench to deploy (default: build target/rtbench.c with qcc)")
    r.add_argument("--qcc", default="qcc")
    r.add_argument("--variant", default="x86_64")
    r.add_argument("--burn-us", type=int, default=2000, help="interferer burn length passed to capture.sh")
    r.add_argument("--traceprinter", help="traceprinter executable (default: traceprinter on PATH)")
    r.add_argument("--timeout", type=int, default=120, help="seconds allowed for each step")
    r.add_argument("--ssh-opt", action="append", default=[], help="extra ssh option, repeatable")
    r.add_argument("--timer", default="sleep", choices=["sleep", "timer"],
                   help="how rtbench waits for each period: clock_nanosleep (sleep, default) or a periodic kernel timer")
    r.add_argument("--keep-remote", action="store_true", help="leave this run's files on the target")
    r.set_defaults(fn=cmd_run)


def _run(cmd, timeout, log, **kw):
    line = "+ " + " ".join(shlex.quote(c) for c in cmd)
    print(line, file=sys.stderr)
    log.append(line)
    return subprocess.run(cmd, timeout=timeout, check=True, **kw)


def _sha(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _write_error(out, name, msg, log) -> None:
    """Write the same JSON, JUnit and HTML reports for a build, deploy or capture failure."""
    from . import report
    d = {"result": "INVALID", "pass": False, "invalid": [f"run did not complete: {msg}"],
         "failed_step": log[-1] if log else None}
    try:
        with open(os.path.join(out, f"{name}.json"), "w", encoding="utf-8") as fh:
            fh.write(json.dumps(d, indent=2) + "\n")
        with open(os.path.join(out, f"{name}.xml"), "w", encoding="utf-8") as fh:
            fh.write(report.junit(d))
        with open(os.path.join(out, f"{name}.html"), "w", encoding="utf-8") as fh:
            fh.write(report.html_invalid(d, f"kevgate: {name}"))
    except OSError:
        pass


def cmd_run(a) -> int:
    from .budget import ConfigError, load_budget
    from .cli import run_check, _exit
    from . import report

    try:
        budget = load_budget(a.budget)
    except ConfigError as exc:
        print(f"kevgate run: CONFIG ERROR: {exc}", file=sys.stderr)
        return 3
    except Exception as exc:
        print(f"kevgate run: INVALID BUDGET: {exc}", file=sys.stderr)
        return 2
    for v in (a.target, a.remote_dir, a.remote_out):
        if not SAFE.match(v):
            print(f"kevgate run: unsupported characters in {v!r}", file=sys.stderr)
            return 2

    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run_id = f"{stamp}-{uuid.uuid4().hex[:6]}"
    name = "clean" if a.fault == "none" else a.fault
    out = os.path.join(a.out, f"{name}-{run_id}")
    git_before = _git_info()   # read before this run creates any output
    os.makedirs(out, exist_ok=False)
    log: list = []
    opts = []
    for o in a.ssh_opt:
        opts += ["-o", o]
    remote_name = f"kevgate-{name}-{run_id}"
    base, rout = a.remote_dir.rstrip("/"), a.remote_out.rstrip("/")
    rdir = f"{base}/kevgate-{run_id}"   # per-run directory, so concurrent runs do not share files
    remote_kev = f"{rout}/{remote_name}.kev"
    manifest = {"run_id": run_id, "target": a.target, "fault": a.fault, "burn_us": a.burn_us,
                "timer": a.timer, "budget": os.path.abspath(a.budget), "budget_sha256": _sha(a.budget),
                "remote_dir": rdir, "remote_out": rout, "remote_kev": remote_kev, "steps": log,
                "ssh_options": list(a.ssh_opt)}
    manifest.update(git_before)
    manifest["analysis_sha256"] = {f: _sha(os.path.join(HERE, f)) for f in sorted(os.listdir(HERE)) if f.endswith(".py")}
    cap = os.path.join(TARGET_SRC, "capture.sh")
    if os.path.isfile(cap):
        manifest["capture_script_sha256"] = _sha(cap)
    rc = 2
    deployed = False
    try:
        # build
        binary = a.binary
        if binary is None:
            qcc = shutil.which(a.qcc)
            if not qcc:
                raise RunError(f"{a.qcc} not found on PATH. Source qnxsdp-env first, or pass --binary with a "
                               "rtbench built by qcc")
            binary = os.path.join(out, "rtbench")
            _run([qcc, f"-Vgcc_nto{a.variant}", "-O2", "-Wall", "-Wextra", "-o", binary,
                  os.path.join(TARGET_SRC, "rtbench.c")], a.timeout, log)
        if not os.path.isfile(binary):
            raise RunError(f"binary {binary} not found")
        manifest["rtbench_sha256"] = _sha(binary)
        manifest["rtbench_source_sha256"] = _sha(os.path.join(TARGET_SRC, "rtbench.c"))
        # preflight
        _run(["ssh", *opts, a.target,
              f"test -d {base} && test -d {rout} && test -w {rout} && command -v tracelogger >/dev/null && echo preflight-ok"],
             a.timeout, log, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        # deploy
        _run(["ssh", *opts, a.target, f"mkdir -p {rdir}"], a.timeout, log)
        deployed = True
        _run(["scp", *opts, binary, f"{a.target}:{rdir}/rtbench"], a.timeout, log)
        _run(["scp", *opts, os.path.join(TARGET_SRC, "capture.sh"), f"{a.target}:{rdir}/capture.sh"],
             a.timeout, log)
        _run(["ssh", *opts, a.target, f"cd {rdir} && chmod +x rtbench capture.sh"], a.timeout, log)
        # capture
        _run(["ssh", *opts, a.target,
              f"cd {rdir} && sh ./capture.sh {a.fault} {remote_name} {int(a.burn_us)} {rout} {a.timer}"], a.timeout, log)
        # fetch from the output directory, not the executable directory
        kev = os.path.join(out, f"{name}.kev")
        _run(["scp", *opts, f"{a.target}:{remote_kev}", kev], a.timeout, log)
        # convert
        tp = a.traceprinter or shutil.which("traceprinter")
        if not tp:
            raise RunError("traceprinter is not on PATH. Source qnxsdp-env first, or pass --traceprinter")
        txt = os.path.join(out, f"{name}.txt")
        _run([tp, "-f", kev, "-o", txt], a.timeout, log)
        # one analysis feeds every report
        try:
            trace, metrics, d = run_check(txt, budget)
        except Exception as exc:
            from .budget import InvalidInput
            if not isinstance(exc, (InvalidInput, ValueError, OSError)) and type(exc).__name__ != "CalledProcessError":
                raise
            d = {"result": "INVALID", "pass": False, "invalid": [str(exc)]}
            with open(os.path.join(out, f"{name}.json"), "w", encoding="utf-8") as fh:
                fh.write(json.dumps(d, indent=2) + "\n")
            with open(os.path.join(out, f"{name}.xml"), "w", encoding="utf-8") as fh:
                fh.write(report.junit(d))
            with open(os.path.join(out, f"{name}.html"), "w", encoding="utf-8") as fh:
                fh.write(report.html_invalid(d, f"kevgate: {name}.txt"))
            print(f"kevgate: INVALID INPUT: {exc}", file=sys.stderr)
            manifest["result"] = "INVALID"
            rc = 3 if type(exc).__name__ == "ConfigError" else 2
            raise _Done()
        d["run_id"] = run_id
        with open(os.path.join(out, f"{name}.txt.out"), "w", encoding="utf-8") as fh:
            fh.write(report.text(d) + "\n")
        print(report.text(d))
        with open(os.path.join(out, f"{name}.json"), "w", encoding="utf-8") as fh:
            fh.write(report.to_json(d) + "\n")
        with open(os.path.join(out, f"{name}.xml"), "w", encoding="utf-8") as fh:
            fh.write(report.junit(d))
        with open(os.path.join(out, f"{name}.html"), "w", encoding="utf-8") as fh:
            if d["invalid"]:
                fh.write(report.html_invalid(d, f"kevgate: {name}.txt"))
            else:
                from .cli import _ids
                fh.write(report.html_report(d, metrics, budget, f"kevgate: {name}.txt", trace, *_ids(trace, budget)))
        rc = _exit(d)
        manifest["result"] = d["result"]
    except _Done:
        pass
    except RunError as exc:
        print(f"kevgate run: {exc}", file=sys.stderr)
        manifest["result"] = f"ERROR: {exc}"
        _write_error(out, name, str(exc), log)
        rc = 2
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError) as exc:
        print(f"kevgate run: step failed: {exc}", file=sys.stderr)
        manifest["result"] = f"ERROR: {exc}"
        _write_error(out, name, str(exc), log)
        rc = 2
    finally:
        if deployed and not a.keep_remote:
            try:
                c = subprocess.run(["ssh", *opts, a.target,
                                    f"rm -rf {rdir} && rm -f {remote_kev} && test ! -e {rdir} && test ! -e {remote_kev} && echo cleanup-ok"],
                                   timeout=a.timeout, check=False, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
                manifest["cleanup"] = "removed" if "cleanup-ok" in (c.stdout or "") else f"not confirmed: {(c.stdout or '').strip()}"
            except (subprocess.TimeoutExpired, OSError) as exc:
                manifest["cleanup"] = f"failed: {exc}"
        elif deployed:
            manifest["cleanup"] = "kept (--keep-remote)"
        manifest["exit_code"] = rc
        manifest["files"] = {f: _sha(os.path.join(out, f)) for f in sorted(os.listdir(out))
                             if os.path.isfile(os.path.join(out, f)) and f != "manifest.json"}
        manifest["hash_note"] = ("hashes are of the files as written. If a .kev or .txt is later stored gzipped, "
                                 "decompress it first (gzip -dk) and then compare.")
        with open(os.path.join(out, "manifest.json"), "w", encoding="utf-8") as fh:
            json.dump(manifest, fh, indent=2)
        print(f"kevgate run: outputs in {out}", file=sys.stderr)
    return rc
