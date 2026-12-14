"""Regression tests for round 4: kevgate run with stand-in ssh/scp, inversions, deadlines, validation."""

import contextlib
import gzip
import io
import json
import os
import shutil
import tempfile
import unittest

from kevgate.budget import ConfigError, InvalidInput, load_budget
from kevgate.cli import main, run_check

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REAL_BUDGET = os.path.join(ROOT, "budgets", "rtbench.toml")


def fast_budget_text():
    """The regression budget without the priority keys, for fast event traces."""
    return "\n".join(l for l in open(REAL_BUDGET).read().splitlines()
                     if not l.startswith(("priority_inversion_max_us", "unboosted_blocks_max"))) + "\n"
TRACES = os.path.join(ROOT, "traces")
FAKEBIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fakebin")


def quiet(argv):
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        return main(argv)


@unittest.skipIf(os.name == "nt", "the ssh, scp and qcc stand-ins are /bin/sh scripts, so the runner tests "
                                 "need a POSIX shell; they run on Linux in CI")
class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_path = os.environ["PATH"]
        os.environ["PATH"] = FAKEBIN + os.pathsep + self.old_path
        os.environ["FAKE_LOG"] = os.path.join(self.tmp.name, "log.txt")
        os.environ["FAKE_REMOTE"] = os.path.join(self.tmp.name, "remote")
        os.makedirs(os.environ["FAKE_REMOTE"])
        os.environ.pop("FAKE_MODE", None)

    def tearDown(self):
        os.environ["PATH"] = self.old_path
        os.environ.pop("FAKE_MODE", None)
        self.tmp.cleanup()

    def run_fake(self, trace, fault="none", mode=None, extra=()):
        os.environ["FAKE_TRACE"] = os.path.join(TRACES, trace)
        if mode:
            os.environ["FAKE_MODE"] = mode
        out = os.path.join(self.tmp.name, "runs")
        rc = quiet(["run", "--target", "root@fake", "--fault", fault, "--budget", REAL_BUDGET,
                    "--out", out, "--timeout", "5", *extra])
        dirs = [os.path.join(out, d) for d in os.listdir(out)] if os.path.isdir(out) else []
        man = json.load(open(os.path.join(dirs[0], "manifest.json"))) if dirs else {}
        return rc, dirs[0] if dirs else None, man

    def log(self):
        p = os.environ["FAKE_LOG"]
        return open(p).read() if os.path.exists(p) else ""

    def test_success_pass_fetches_from_shmem(self):
        rc, d, man = self.run_fake("wide-clean.txt")
        self.assertEqual(rc, 0)
        self.assertEqual(man["result"], "PASS")
        self.assertIn(":/dev/shmem/kevgate-clean-", self.log())
        for ext in ("txt", "json", "xml", "html"):
            self.assertTrue(os.path.exists(os.path.join(d, f"clean.{ext}")), ext)
        self.assertIn("clean.txt", man["files"])
        self.assertIn("rm -f /dev/shmem/kevgate-clean-", self.log())

    def test_success_fail_exit_1(self):
        rc, d, man = self.run_fake("wide-inversion.txt", "inversion")
        self.assertEqual(rc, 1)
        self.assertEqual(man["result"], "FAIL")
        self.assertIn("mutex_block_max_us", open(os.path.join(d, "inversion.txt.out")).read())

    def test_invalid_trace_exit_2(self):
        src = open(os.path.join(TRACES, "wide-clean.txt"), errors="replace").read()
        cut = os.path.join(self.tmp.name, "cut.txt")
        open(cut, "w").write(src[:len(src) // 2])
        os.environ["FAKE_TRACE"] = cut
        out = os.path.join(self.tmp.name, "runs")
        rc = quiet(["run", "--target", "root@fake", "--budget", REAL_BUDGET, "--out", out])
        self.assertEqual(rc, 2)
        d = os.path.join(out, os.listdir(out)[0])
        self.assertIn('errors="1"', open(os.path.join(d, "clean.xml")).read())

    def test_build_failure(self):
        rc, d, man = self.run_fake("wide-clean.txt", mode="build_fail")
        self.assertEqual(rc, 2)
        self.assertTrue(man["result"].startswith("ERROR"))

    def test_ssh_failure(self):
        self.assertEqual(self.run_fake("wide-clean.txt", mode="ssh_fail")[0], 2)

    def test_preflight_failure(self):
        rc, d, man = self.run_fake("wide-clean.txt", mode="preflight_fail")
        self.assertEqual(rc, 2)
        self.assertNotIn("capture.sh none", self.log())

    def test_capture_failure(self):
        self.assertEqual(self.run_fake("wide-clean.txt", mode="capture_fail")[0], 2)

    def test_fetch_failure(self):
        self.assertEqual(self.run_fake("wide-clean.txt", mode="scp_fail")[0], 2)

    def test_traceprinter_failure(self):
        self.assertEqual(self.run_fake("wide-clean.txt", mode="tp_fail")[0], 2)

    def test_timeout(self):
        rc, d, man = self.run_fake("wide-clean.txt", mode="timeout", extra=("--timeout", "1"))
        self.assertEqual(rc, 2)
        self.assertIn("timed out", man["result"])

    def test_cleanup_removes_run_dir_and_trace_and_is_recorded(self):
        rc, d, man = self.run_fake("wide-clean.txt")
        self.assertEqual(man["cleanup"], "removed")
        self.assertIn("rm -rf " + man["remote_dir"], self.log())
        self.assertIn("rm -f " + man["remote_kev"], self.log())
        self.assertEqual(man["git_commit"] is None or len(man["git_commit"]) == 40, True)

    def test_cleanup_not_confirmed_is_recorded(self):
        rc, d, man = self.run_fake("wide-clean.txt", mode="cleanup_fail")
        self.assertTrue(man["cleanup"].startswith("not confirmed"), man["cleanup"])

    def test_remote_out_is_passed_to_capture(self):
        rc, d, man = self.run_fake("wide-clean.txt", extra=("--remote-out", "/tmp"))
        self.assertIn("outdir /tmp", self.log())
        self.assertIn("root@fake:/tmp/kevgate-clean-", self.log())

    def test_binary_is_deployed_as_rtbench(self):
        b = os.path.join(self.tmp.name, "myrtbench-x86")
        open(b, "w").write("x")
        rc, d, man = self.run_fake("wide-clean.txt", extra=("--binary", b))
        self.assertIn("myrtbench-x86 root@fake:" + man["remote_dir"] + "/rtbench", self.log())

    def test_missing_thread_writes_junit_and_manifest(self):
        b = os.path.join(self.tmp.name, "b9.toml")
        open(b, "w").write(open(REAL_BUDGET).read().replace("tid = 2 ", "tid = 9 "))
        os.environ["FAKE_TRACE"] = os.path.join(TRACES, "wide-clean.txt")
        out = os.path.join(self.tmp.name, "runs")
        rc = quiet(["run", "--target", "root@fake", "--budget", b, "--out", out])
        self.assertEqual(rc, 2)
        d = os.path.join(out, os.listdir(out)[0])
        self.assertIn('errors="1"', open(os.path.join(d, "clean.xml")).read())
        self.assertEqual(json.load(open(os.path.join(d, "manifest.json")))["result"], "INVALID")
        self.assertTrue(os.path.exists(os.path.join(d, "clean.html")))

    def test_config_error_exit_3(self):
        bad = os.path.join(self.tmp.name, "bad.toml")
        open(bad, "w").write(open(REAL_BUDGET).read().replace("expected_cycles = 2000", "expected_cycles = 2000.5"))
        rc = quiet(["run", "--target", "root@fake", "--budget", bad, "--out", os.path.join(self.tmp.name, "r")])
        self.assertEqual(rc, 3)


class Helper(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, name, text):
        p = os.path.join(self.tmp.name, name)
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(text)
        return p

    def result(self, trace, budget=REAL_BUDGET):
        rc = quiet(["check", trace, "--budget", budget])
        try:
            return run_check(trace, load_budget(budget))[2]["result"], rc
        except InvalidInput:
            return "INVALID", rc

    def budget_with(self, old, new):
        return self.write("b.toml", open(REAL_BUDGET).read().replace(old, new))


class ValidationTests(Helper):
    def test_config_errors_exit_3(self):
        for old, new in (("expected_cycles = 2000", "expected_cycles = 1.9"),
                         ("expected_cycles = 2000", "expected_cycles = 2000.5"),
                         ("tid = 2 ", "tid = 2.5 "),
                         ("cycle_start = 100", 'cycle_start = "100"'),
                         ('process = "rtbench"', "process = 5")):
            b = self.budget_with(old, new)
            self.assertNotEqual(open(b).read(), open(REAL_BUDGET).read(), old)
            self.assertEqual(quiet(["check", os.path.join(TRACES, "clean.txt"), "--budget", b]), 3, new)

    def test_missing_lateness_in_d1_is_config_error(self):
        b = self.write("b.toml", "\n".join(l for l in open(REAL_BUDGET).read().splitlines()
                                           if "lateness_in_d1" not in l))
        self.assertEqual(quiet(["check", os.path.join(TRACES, "clean.txt"), "--budget", b]), 3)

    def test_budget_without_verdict_checks(self):
        s = open(REAL_BUDGET).read()
        for k in ("wake_latency_p99_us", "wake_latency_p95_us", "elapsed_p99_us", "mutex_block_max_us",
                  "cycle_gaps_max", "priority_inversion_max_us", "unboosted_blocks_max"):
            s = "\n".join(l for l in s.splitlines() if not l.startswith(k))
        self.assertEqual(self.result(os.path.join(TRACES, "hog.txt"), self.write("b.toml", s)), ("INVALID", 2))

    def test_missing_lateness_value(self):
        lines = open(os.path.join(TRACES, "clean.txt"), errors="replace").read().splitlines()
        for i, l in enumerate(lines):
            if "EVENT:100" in l and "d1:" in l:
                lines[i] = l[:l.index("d1:")].rstrip()
                break
        self.assertEqual(self.result(self.write("t.txt", "\n".join(lines) + "\n")), ("INVALID", 2))

    def test_header_zero_cpus(self):
        s = open(os.path.join(TRACES, "clean.txt"), errors="replace").read().replace(
            "TRACE_CPU_NUM:: 1", "TRACE_CPU_NUM:: 0", 1)
        self.assertIn("TRACE_CPU_NUM:: 0", s)
        self.assertEqual(self.result(self.write("t.txt", s)), ("INVALID", 2))

    def test_indented_garbage_line(self):
        lines = open(os.path.join(TRACES, "clean.txt"), errors="replace").read().splitlines()
        lines.insert(3000, "    garbage indented line")
        self.assertEqual(self.result(self.write("t.txt", "\n".join(lines) + "\n")), ("INVALID", 2))

    def test_damaged_pid_does_not_flip_hog_to_pass(self):
        s = open(os.path.join(TRACES, "hog.txt"), errors="replace").read()
        out = []
        for l in s.splitlines():
            if "THREAD" in l and "pid:1888280 tid:4" in l:
                l = l.replace("pid:1888280", "pid:18882x0")
            out.append(l)
        self.assertEqual(self.result(self.write("t.txt", "\n".join(out) + "\n")), ("INVALID", 2))

    def test_nested_cycle_markers(self):
        lines = open(os.path.join(TRACES, "clean.txt"), errors="replace").read().splitlines()
        idx = [i for i, l in enumerate(lines) if "EVENT:100" in l]
        i = idx[10]
        j = next(k for k in range(i + 1, len(lines)) if "EVENT:101" in lines[k])
        lines.insert(j, lines[idx[11]])  # a second start before the end of cycle 10
        self.assertEqual(self.result(self.write("t.txt", "\n".join(lines) + "\n")), ("INVALID", 2))

    def test_truncated_trace_is_invalid(self):
        s = open(os.path.join(TRACES, "clean.txt"), errors="replace").read()
        self.assertEqual(self.result(self.write("t.txt", s[:2000000])), ("INVALID", 2))

    def test_unfinished_mutex_wait_over_limit_fails(self):
        lines = open(os.path.join(TRACES, "wide-inversion.txt"), errors="replace").read().splitlines()
        b = self.write("b.toml", "\n".join(l for l in open(REAL_BUDGET).read().splitlines()
                                           if not l.startswith(("expected_cycles", "min_wake_samples"))))
        p = self.write("t.txt", "\n".join(lines[:36800]) + "\n")
        d = run_check(p, load_budget(b))[2]
        mb = [v for v in d["verdicts"] if v["check"] == "mutex_block_max_us"][0]
        self.assertGreater(mb["measured"], 400)
        self.assertEqual((d["result"], quiet(["check", p, "--budget", b])), ("FAIL", 1))

    def test_unlock_matched_after_target_ready(self):
        lines = open(os.path.join(ROOT, "fixtures", "synthetic-inversion.txt"), errors="replace").read().splitlines()
        i = next(k for k, l in enumerate(lines) if "THMUTEX" in l and "tid:2" in l)
        j = next(k for k in range(i + 1, len(lines)) if "SYNC_MUTEX_UNLOCK" in lines[k])
        ready = next(l for l in lines[j + 1:j + 4] if "THREADY" in l and "tid:2" in l)
        stamp = lines[j - 1].split()[0]
        lines.insert(j, stamp + ready[len(ready.split()[0]):])  # target READY before the unlock
        b = os.path.join(ROOT, "budgets", "synthetic.toml")
        self.assertEqual(self.result(self.write("t.txt", "\n".join(lines) + "\n"), b), ("INVALID", 2))

    def test_gzip_trace_loads(self):
        p = os.path.join(self.tmp.name, "wide-clean.txt.gz")
        with open(os.path.join(TRACES, "wide-clean.txt"), "rb") as fi, gzip.open(p, "wb") as fo:
            shutil.copyfileobj(fi, fo)
        self.assertEqual(self.result(p), ("PASS", 0))


class InversionDeadlineTests(Helper):
    def metrics(self, name):
        return run_check(os.path.join(TRACES, name), load_budget(REAL_BUDGET))

    def test_inversion_from_thread_states(self):
        tr, m, d = self.metrics("wide-inversion.txt")
        inv = [w for w in m.mutex_waits if w.inversion_us > 0]
        self.assertEqual(len(inv), 22)
        big = max(m.mutex_waits, key=lambda w: w.blocked_us or 0)
        self.assertGreater(big.blocked_us, 11000)       # the devb-eide block we did not seed
        self.assertGreater(big.inversion_us, 10000)
        self.assertTrue(any("devb-eide" in k for k in big.inversion_threads))
        tr, m, d = self.metrics("wide-recovery.txt")
        self.assertEqual(sum(1 for w in m.mutex_waits if w.inversion_us > 0), 0)

    def test_priority_inversion_budget_key(self):
        b = self.budget_with("cycle_gaps_max = 0", "cycle_gaps_max = 0\npriority_inversion_max_us = 100")
        b = self.write("b2.toml", open(b).read().replace("priority_inversion_max_us = 50", ""))
        self.assertEqual(self.result(os.path.join(TRACES, "wide-inversion.txt"), b), ("FAIL", 1))
        self.assertEqual(self.result(os.path.join(TRACES, "wide-recovery.txt"), b), ("PASS", 0))

    def test_unboosted_blocks_key(self):
        b = self.budget_with("cycle_gaps_max = 0", "cycle_gaps_max = 0\nunboosted_blocks_max = 0")
        b = self.write("b3.toml", open(b).read().replace("unboosted_blocks_max = 0 ", "", 1) if False else open(b).read().replace("unboosted_blocks_max = 0        # wide traces: blocks where the holder never ran at or above the target priority", ""))
        self.assertEqual(self.result(os.path.join(TRACES, "wide-inversion.txt"), b), ("FAIL", 1))
        self.assertEqual(self.result(os.path.join(TRACES, "wide-recovery.txt"), b), ("PASS", 0))

    def test_response_time_counts_late_finish_after_on_time_start(self):
        tr, m, d = self.metrics("clean.txt")
        self.assertEqual(m.response.stats()["count"], 2000)
        late_finish = [c for c in m.cycles if c.get("response_us") is not None and c["response_us"] > 1000]
        on_time_start = [c for c in late_finish if c["late_us"] < 1000]
        self.assertEqual(len(late_finish), 93)
        self.assertEqual(len(on_time_start), 32)
        for c in m.cycles[:50]:
            if c.get("response_us") is not None:
                self.assertAlmostEqual(c["response_us"] - c["late_us"],
                                       tr.to_us(c["end_cycles"] - c["start_cycles"]), places=6)

    def test_strict_profile_completion_misses(self):
        b = os.path.join(ROOT, "budgets", "deadline.toml")
        d = run_check(os.path.join(TRACES, "clean.txt"), load_budget(b))[2]
        keys = {v["check"]: v for v in d["verdicts"]}
        self.assertIn("completion_misses_max", keys)
        self.assertEqual(keys["completion_misses_max"]["measured"], 93)
        self.assertEqual((d["result"], quiet(["check", os.path.join(TRACES, "clean.txt"), "--budget", b])),
                         ("FAIL", 1))
