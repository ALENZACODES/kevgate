"""Regression tests for round 7: unfinished measurements and missing evidence must not PASS."""

import os
import tempfile
import unittest

from kevgate.budget import load_budget
from kevgate.cli import main, run_check

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIX = os.path.join(ROOT, "fixtures", "synthetic-wide-inversion.txt")
RECOVERY = os.path.join(ROOT, "traces", "wide-recovery.txt")
RTBENCH = os.path.join(ROOT, "budgets", "rtbench.toml")


def base_lines():
    with open(FIX, encoding="utf-8") as fh:
        return fh.read().splitlines(keepends=True)


def ts(line):
    return int(line.split()[0][2:], 16)


class Round7Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, name, text):
        path = os.path.join(self.tmp.name, name)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        return path

    def budget(self, body):
        return self.write("b.toml", "[target]\nprocess = \"rtbench\"\ntid = 2\n[events]\n"
                          "lateness_in_d1 = true\n[budget]\nperiod_us = 1000\n" + body)

    def run_case(self, lines, body, budget_path=None):
        trace = self.write("t.txt", "".join(lines))
        bp = budget_path or self.budget(body)
        _t, _m, d = run_check(trace, load_budget(bp))
        return d, main(["check", trace, "--budget", bp])

    def open_wait(self, later_us):
        """Cut the fixture inside the mutex wait of cycle 3 (line 50 is THMUTEX)."""
        lines = base_lines()
        i = next(k for k, ln in enumerate(lines) if "THMUTEX       pid:241697 tid:2" in ln)
        out = lines[:i + 3]
        if later_us:
            t = ts(out[-1]) + int(later_us * 2400)  # the fixture clock runs at 2400 cycles per us
            out.append(f"t:0x{t:08x} CPU:00 THREAD  :THNANOSLEEP   pid:241697 tid:4 priority:25 policy:2\n")
        return out

    def unfinished_cycle(self, keep_tail):
        """Remove the end marker of the last cycle (cycle 5)."""
        lines = base_lines()
        j = next(k for k, ln in enumerate(lines) if "EVENT:101, d0:0x00000005" in ln)
        if keep_tail:
            return lines[:j] + lines[j + 1:]
        return lines[:j]

    def test_stale_interferer_priority_is_invalid(self):
        lines = base_lines()
        k = next(i for i, ln in enumerate(lines) if "THRUNNING     pid:241697 tid:4 priority:25" in ln)
        lines[k] = lines[k].replace(" priority:25", "")
        d, rc = self.run_case(lines, "priority_inversion_max_us = 50\n")
        self.assertEqual((d["result"], rc), ("INVALID", 2))

    def test_open_wait_priority_only_budget_is_invalid(self):
        for later in (0, 102):
            with self.subTest(later=later):
                d, rc = self.run_case(self.open_wait(later), "priority_inversion_max_us = 50\n")
                self.assertEqual((d["result"], rc), ("INVALID", 2))

    def test_open_wait_mutex_only_budget_is_invalid(self):
        d, rc = self.run_case(self.open_wait(0), "mutex_block_max_us = 400\n")
        self.assertEqual((d["result"], rc), ("INVALID", 2))

    def test_open_wait_already_over_mutex_limit_fails(self):
        d, rc = self.run_case(self.open_wait(102), "mutex_block_max_us = 50\n")
        self.assertEqual((d["result"], rc), ("FAIL", 1))

    def test_unfinished_cycle_over_elapsed_limit_fails(self):
        for lim in (125, 200):
            with self.subTest(lim=lim):
                d, rc = self.run_case(self.unfinished_cycle(True), f"elapsed_max_us = {lim}\n")
                self.assertEqual((d["result"], rc), ("FAIL", 1))

    def test_unfinished_cycle_over_response_limit_fails(self):
        d, rc = self.run_case(self.unfinished_cycle(True), "response_max_us = 200\n")
        self.assertEqual((d["result"], rc), ("FAIL", 1))

    def test_unfinished_cycle_not_yet_over_elapsed_limit_is_invalid(self):
        d, rc = self.run_case(self.unfinished_cycle(False), "elapsed_max_us = 200\n")
        self.assertEqual((d["result"], rc), ("INVALID", 2))

    def test_unfinished_overdue_cycle_counts_against_allowance(self):
        d, rc = self.run_case(self.unfinished_cycle(True), "deadline_us = 50\ncompletion_misses_max = 1\n")
        self.assertEqual((d["result"], rc), ("FAIL", 1))
        self.assertEqual(d["completion_misses"], 2)
        d, rc = self.run_case(self.unfinished_cycle(True), "deadline_us = 50\ncompletion_misses_max = 2\n")
        self.assertEqual((d["result"], rc), ("PASS", 0))

    def test_unfinished_cycle_before_deadline_is_invalid(self):
        for body in ("deadline_us = 5000\ncompletion_misses_max = 1\n",
                     "deadline_us = 100000\ncompletion_misses_max = 0\n"):
            with self.subTest(body=body):
                d, rc = self.run_case(self.unfinished_cycle(True), body)
                self.assertEqual((d["result"], rc), ("INVALID", 2))

    def test_holder_thread_events_removed_is_invalid(self):
        with open(RECOVERY, encoding="utf-8") as fh:
            lines = fh.readlines()
        out = [ln for ln in lines if not ("THREAD " in ln and "pid:3837976 tid:3" in ln
                                          and "THCREATE" not in ln and "THDESTROY" not in ln)]
        self.assertLess(len(out), len(lines))
        d, rc = self.run_case(out, "", budget_path=RTBENCH)
        self.assertEqual((d["result"], rc), ("INVALID", 2))
        d, rc = self.run_case(lines, "", budget_path=RTBENCH)
        self.assertEqual((d["result"], rc), ("PASS", 0))


if __name__ == "__main__":
    unittest.main()


class Round7ReportTests(unittest.TestCase):
    def test_marker_free_budget_writes_html(self):
        import contextlib
        import io
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "sys.html")
            with contextlib.redirect_stdout(io.StringIO()):
                rc = main(["check", os.path.join(ROOT, "traces", "wide-clean.txt"), "--budget",
                           os.path.join(ROOT, "budgets", "system-thread.toml"), "--html", out])
            self.assertIn(rc, (0, 1))
            self.assertGreater(os.path.getsize(out), 0)
            with open(out, encoding="utf-8") as fh:
                self.assertIn("Scheduling timeline", fh.read())

    def test_marker_payload_out_of_range_is_invalid(self):
        base = base_lines()
        k = next(i for i, ln in enumerate(base) if "EVENT:100, d0:0x00000003" in ln)
        for old, new in (("d0:0x00000003", "d0:-3"), ("d0:0x00000003", "d0:0x1ffffffff"),
                         ("d1:0x00000008", "d1:0x1ffffffff"), ("d0:0x00000003", "d0:0xfffffffff")):
            with self.subTest(new=new), tempfile.TemporaryDirectory() as tmp:
                lines = list(base)
                lines[k] = lines[k].replace(old, new)
                path = os.path.join(tmp, "t.txt")
                with open(path, "w", encoding="utf-8") as fh:
                    fh.writelines(lines)
                with __import__("contextlib").redirect_stdout(__import__("io").StringIO()):
                    rc = main(["check", path, "--budget", os.path.join(ROOT, "budgets", "synthetic.toml")])
                self.assertEqual(rc, 2)
