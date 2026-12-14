"""Regression tests: inputs that used to pass must now be INVALID (exit code 2)."""

import os
import tempfile
import unittest

from kevgate.budget import InvalidInput, load_budget
from kevgate.cli import main, run_check
from kevgate.parser import parse_text

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REAL_BUDGET = os.path.join(ROOT, "budgets", "rtbench.toml")
TRACES = os.path.join(ROOT, "traces")


def read(name):
    with open(os.path.join(TRACES, name), encoding="utf-8", errors="replace") as fh:
        return fh.read()


class FailClosedTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, name, text):
        path = os.path.join(self.tmp.name, name)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        return path

    def rc(self, trace, budget=REAL_BUDGET):
        return main(["check", trace, "--budget", budget])

    def test_real_traces_still_valid(self):
        # fast event traces have no priorities, and the budget checks priority inversion: INVALID
        self.assertEqual(self.rc(os.path.join(TRACES, "clean.txt")), 2)
        self.assertEqual(self.rc(os.path.join(TRACES, "hog.txt")), 2)
        self.assertEqual(self.rc(os.path.join(TRACES, "inversion.txt")), 2)
        self.assertEqual(self.rc(os.path.join(TRACES, "wide-clean.txt")), 0)
        self.assertEqual(self.rc(os.path.join(TRACES, "wide-hog.txt")), 1)

    def test_header_only_trace(self):
        text = read("clean.txt").split("-- KERNEL EVENTS --")[0] + "-- KERNEL EVENTS -- \n"
        self.assertEqual(self.rc(self.write("header.txt", text)), 2)

    def test_tid_that_never_ran(self):
        budget = open(REAL_BUDGET).read().replace("tid = 2 ", "tid = 9 ")
        self.assertEqual(self.rc(os.path.join(TRACES, "hog.txt"), self.write("b9.toml", budget)), 2)

    def test_markers_that_never_fire(self):
        budget = open(REAL_BUDGET).read().replace("cycle_start = 100", "cycle_start = 900") \
            .replace("cycle_end = 101", "cycle_end = 901")
        self.assertEqual(self.rc(os.path.join(TRACES, "hog.txt"), self.write("bm.toml", budget)), 2)

    def test_markers_from_unrelated_thread_are_ignored(self):
        # Renumber the control thread's markers so they belong to nobody the budget asks for,
        # and give the logger's marker 102 the cycle ids. The logger is not the target.
        text = read("hog.txt").replace("EVENT:100", "EVENT:300").replace("EVENT:101", "EVENT:301")
        text = text.replace("EVENT:102", "EVENT:100")
        d = run_check(self.write("foreign.txt", text), load_budget(REAL_BUDGET))[2]
        self.assertEqual(d["result"], "INVALID")
        self.assertEqual(d["cycles_seen"], 0)

    def test_mutex_wait_open_at_trace_end_is_an_edge(self):
        lines = read("inversion.txt").splitlines()
        cut = None
        for i, line in enumerate(lines):
            if "THMUTEX" in line and "pid:1912856 tid:2" in line:
                cut = i
        path = self.write("cut.txt", "\n".join(lines[:cut + 1]) + "\n")
        loose = open(REAL_BUDGET).read().replace("expected_cycles = 2000", "").replace("min_wake_samples = 500", "")
        loose = "\n".join(l for l in loose.splitlines() if not l.startswith(("priority_inversion_max_us", "unboosted_blocks_max")))
        d = run_check(path, load_budget(self.write("loose.toml", loose)))[2]
        # Round 7: an open mutex wait is no longer a harmless edge. Its blocked
        # time is only a lower bound, so a budget that limits mutex blocking
        # cannot pass it.
        self.assertIn("mutex_block_max_us", load_budget(REAL_BUDGET)["budget"])
        self.assertEqual(d["result"], "INVALID")
        self.assertTrue(any("still open at the end of the trace" in p for p in d["invalid"]))

    def test_interior_mutex_wait_without_unlock_is_invalid(self):
        lines = read("inversion.txt").splitlines()
        idx = [i for i, l in enumerate(lines) if "THMUTEX" in l and "pid:1912856 tid:2" in l]
        i = idx[5]
        j = next(k for k in range(i, i + 20) if "SYNC_MUTEX_UNLOCK" in lines[k] and "KER_CALL" in lines[k])
        del lines[j]
        path = self.write("nounlock.txt", "\n".join(lines))
        self.assertEqual(self.rc(path), 2)
        d = run_check(path, load_budget(REAL_BUDGET))[2]
        self.assertEqual(d["result"], "INVALID")

    def test_buffer_sequence_gap(self):
        text = read("clean.txt").replace("sequence = 20,", "sequence = 21,", 1)
        d = run_check(self.write("gap.txt", text), load_budget(REAL_BUDGET))[2]
        self.assertEqual(d["result"], "INVALID")

    def test_multi_cpu_is_invalid(self):
        text = read("clean.txt").replace("THREAD          :THRUNNING          pid:1 tid:1",
                                         "THREAD          :THRUNNING          pid:1 tid:1", 1)
        text = text.replace("CPU:00", "CPU:01", 3)
        d = run_check(self.write("mcpu.txt", text), load_budget(REAL_BUDGET))[2]
        self.assertEqual(d["result"], "INVALID")

    def test_unknown_and_empty_budgets(self):
        bad = open(REAL_BUDGET).read().replace("wake_latency_p95_us", "wake_latency_p95_usec")
        with self.assertRaises(InvalidInput):
            load_budget(self.write("u.toml", bad))
        with self.assertRaises(InvalidInput):
            load_budget(self.write("e.toml", '[target]\nprocess = "rtbench"\ntid = 2\n[budget]\nperiod_us = 1000\n'))

    def test_small_backwards_timestamp_is_not_a_wrap(self):
        text = read("clean.txt").split("-- KERNEL EVENTS --")[0] + " -- KERNEL EVENTS -- \n" \
            "t:0x00001000 CPU:00 THREAD :THRUNNING pid:1 tid:1\n" \
            "t:0x00000ff0 CPU:00 THREAD :THREADY pid:1 tid:2\n" \
            "t:0x00001100 CPU:00 THREAD :THRUNNING pid:1 tid:2\n"
        tr = parse_text(text)
        self.assertEqual([e.cycles for e in tr.events], [0x1000, 0x0ff0, 0x1100])
        text2 = read("clean.txt").split("-- KERNEL EVENTS --")[0] + " -- KERNEL EVENTS -- \n" \
            "t:0xfffffff0 CPU:00 THREAD :THRUNNING pid:1 tid:1\n" \
            "t:0x00000010 CPU:00 THREAD :THREADY pid:1 tid:2\n"
        tr = parse_text(text2)
        self.assertEqual(tr.events[1].cycles - tr.events[0].cycles, 0x20)

    def test_process_name_is_not_overwritten_by_thread_name(self):
        tr = parse_text(read("inversion.txt"))
        self.assertEqual(len(tr.pids_named("rtbench")), 1)

    def test_junit_reports_invalid_as_error(self):
        out = os.path.join(self.tmp.name, "o.xml")
        text = read("clean.txt").split("-- KERNEL EVENTS --")[0] + "-- KERNEL EVENTS -- \n"
        self.assertEqual(main(["check", self.write("h.txt", text), "--budget", REAL_BUDGET, "--junit", out]), 2)
        self.assertIn('errors="1"', open(out).read())  # every invalid input path writes a JUnit error
        out2 = os.path.join(self.tmp.name, "o2.xml")
        text2 = read("hog.txt").replace("EVENT:100", "EVENT:300")
        self.assertEqual(main(["check", self.write("n.txt", text2), "--budget", REAL_BUDGET, "--junit", out2]), 2)
        self.assertIn('errors="1"', open(out2).read())


if __name__ == "__main__":
    unittest.main()
