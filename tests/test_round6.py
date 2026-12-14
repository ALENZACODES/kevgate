"""Regression tests for round 6: missing evidence must give INVALID, never PASS."""

import os
import re
import tempfile
import unittest

from kevgate.budget import load_budget
from kevgate.cli import main, run_check

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIX = os.path.join(ROOT, "fixtures", "synthetic-wide-inversion.txt")


def base_lines():
    with open(FIX, encoding="utf-8") as fh:
        return fh.read().splitlines(keepends=True)


class Round6Tests(unittest.TestCase):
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

    def run_case(self, lines, body):
        trace = self.write("t.txt", "".join(lines))
        b = load_budget(self.budget(body))
        _t, _m, d = run_check(trace, b)
        return d["result"], main(["check", trace, "--budget", self.budget(body)])

    def test_fixture_fails_inversion(self):
        self.assertEqual(self.run_case(base_lines(), "priority_inversion_max_us = 50\n"), ("FAIL", 1))

    def test_interferer_priority_missing(self):
        lines = [re.sub(r" priority:\d+", "", ln) if ("tid:4 " in ln and "THREAD" in ln) else ln
                 for ln in base_lines()]
        self.assertEqual(self.run_case(lines, "priority_inversion_max_us = 50\n")[1], 2)

    def test_interferer_priority_malformed(self):
        lines = [re.sub(r" priority:\d+", " priority:xx", ln) if ("tid:4 " in ln and "THREAD" in ln) else ln
                 for ln in base_lines()]
        self.assertEqual(self.run_case(lines, "priority_inversion_max_us = 50\n")[1], 2)

    def test_holder_priority_missing(self):
        lines = [re.sub(r" priority:\d+", "", ln) if ("tid:3 " in ln and "THREAD" in ln) else ln
                 for ln in base_lines()]
        self.assertEqual(self.run_case(lines, "priority_inversion_max_us = 50\n")[1], 2)

    def test_holder_initial_state_unavailable(self):
        out, seen = [], False
        for ln in base_lines():
            if "THMUTEX       pid:241697 tid:2" in ln:
                seen = True
            if "tid:3 " in ln and "THREAD" in ln and not seen:
                continue
            out.append(ln)
        # the known inversion (102 us) is a lower bound that could grow past 500 us
        self.assertEqual(self.run_case(out, "priority_inversion_max_us = 500\n"), ("INVALID", 2))

    def test_one_start_marker_with_jitter_limit(self):
        lines, kept = [], 0
        for ln in base_lines():
            if "USREVENT:EVENT:100," in ln:
                kept += 1
                if kept > 1:
                    continue
            lines.append(ln)
        self.assertGreater(kept, 1, "fixture has one or no start markers")
        self.assertEqual(self.run_case(lines, "jitter_max_us = 100\n")[1], 2)

    def test_unfinished_cycle_past_deadline(self):
        lines = base_lines()
        starts = [i for i, ln in enumerate(lines) if "USREVENT:EVENT:100," in ln]
        cut = starts[2] + 1
        out = lines[:cut]
        # keep a later event so the trace runs well past the deadline
        later = [ln for ln in lines[cut:] if "USREVENT" not in ln]
        out.append(later[-1])
        self.assertEqual(self.run_case(out, "deadline_us = 50\ncompletion_misses_max = 0\n"), ("FAIL", 1))

    def test_unfinished_mutex_wait_priority_only_budget(self):
        lines = base_lines()
        i = next(k for k, ln in enumerate(lines) if "THMUTEX       pid:241697 tid:2" in ln)
        out = lines[:i + 3]  # cut while the interferer runs; the wait never ends
        self.assertEqual(self.run_case(out, "priority_inversion_max_us = 50\n")[1], 2)

    def test_cpu_not_in_header(self):
        lines = base_lines()
        idx = next(k for k, ln in enumerate(lines) if "THREAD" in ln and ln.startswith("t:"))
        lines[idx] = lines[idx].replace("CPU:00", "CPU:09")
        self.assertEqual(self.run_case(lines, "priority_inversion_max_us = 50\n")[1], 2)

    def test_malformed_time_record(self):
        lines = [re.sub(r"msb:0x[0-9a-fA-F]+", "msb:zz", ln, count=1) if "CONTROL" in ln and "msb:" in ln else ln
                 for ln in base_lines()]
        self.assertEqual(self.run_case(lines, "priority_inversion_max_us = 50\n")[1], 2)

    def test_target_priority_drops_after_wait(self):
        lines = base_lines() + ["t:0x10d0e000 CPU:00 THREAD  :THRUNNING     pid:241697 tid:2 priority:10 policy:2\n"]
        self.assertEqual(self.run_case(lines, "unboosted_blocks_max = 0\n"), ("FAIL", 1))

    def test_target_priority_drops_during_wait(self):
        lines, seen = [], False
        for ln in base_lines():
            if seen and "tid:2 " in ln:
                ln = ln.replace("priority:40", "priority:10")
            lines.append(ln)
            if "THMUTEX       pid:241697 tid:2" in ln:
                seen = True
        self.assertEqual(self.run_case(lines, "unboosted_blocks_max = 0\n"), ("FAIL", 1))

    def test_started_without_sleeping_from_thread_states(self):
        for name, want in (("wide-clean.txt", 1038),):
            _t, _m, d = run_check(os.path.join(ROOT, "traces", name),
                                  load_budget(os.path.join(ROOT, "budgets", "rtbench.toml")))
            self.assertEqual(d["cycles_started_without_sleeping"], want)


if __name__ == "__main__":
    unittest.main()
