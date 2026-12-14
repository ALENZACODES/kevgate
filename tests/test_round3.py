"""Regression tests for the round 3 checks: verdict and exit code."""

import os
import re
import tempfile
import unittest

from kevgate.budget import InvalidInput, load_budget
from kevgate.cli import main, run_check

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REAL_BUDGET = os.path.join(ROOT, "budgets", "rtbench.toml")
TRACES = os.path.join(ROOT, "traces")


def read(name):
    with open(os.path.join(TRACES, name), encoding="utf-8", errors="replace") as fh:
        return fh.read()


class Round3Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, name, text):
        path = os.path.join(self.tmp.name, name)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        return path

    def result(self, trace, budget=REAL_BUDGET):
        rc = main(["check", trace, "--budget", budget])
        try:
            d = run_check(trace, load_budget(budget))[2]
            return d["result"], rc
        except InvalidInput:
            return "INVALID", rc

    def committed(self, name):
        return os.path.join(TRACES, name)

    def test_committed_results_unchanged(self):
        self.assertEqual(self.result(self.committed("clean.txt")), ("INVALID", 2))
        self.assertEqual(self.result(self.committed("hog.txt")), ("INVALID", 2))
        self.assertEqual(self.result(self.committed("inversion.txt")), ("INVALID", 2))
        self.assertEqual(self.result(self.committed("wide-clean.txt")), ("PASS", 0))
        self.assertEqual(self.result(self.committed("wide-recovery.txt")), ("PASS", 0))
        self.assertEqual(self.result(self.committed("wide-inversion.txt")), ("FAIL", 1))

    def test_one_complete_cycle_is_invalid(self):
        lines = read("clean.txt").split("\n")
        idx = [i for i, l in enumerate(lines) if "EVENT:101" in l]
        path = self.write("one.txt", "\n".join(lines[:idx[0] + 3]) + "\n")
        self.assertEqual(self.result(path), ("INVALID", 2))

    def test_missing_d1_when_lateness_checks_on(self):
        text = re.sub(r"(EVENT:100\s+STR:\"\", d0:0x[0-9a-f]+) d1:0x[0-9a-f]+", r"\1", read("clean.txt"))
        text = re.sub(r"(EVENT:100\s+, d0:0x[0-9a-f]+) d1:0x[0-9a-f]+", r"\1", text)
        self.assertNotIn("EVENT:100         , d0:0x00000000 d1", text)
        self.assertEqual(self.result(self.write("nod1.txt", text)), ("INVALID", 2))

    def test_negative_d1_is_read_as_signed(self):
        text = re.sub(r"(EVENT:100 .*d1:)0x[0-9a-f]+", r"\g<1>0xffffff38", read("clean.txt"))
        d = run_check(self.write("neg.txt", text), load_budget(REAL_BUDGET))[2]
        self.assertEqual(d["start_lateness"]["max_us"], -200.0)

    def test_duplicate_start_marker_is_invalid(self):
        lines = read("clean.txt").split("\n")
        s = [i for i, l in enumerate(lines) if "EVENT:100" in l]
        lines.insert(s[10] + 1, lines[s[10]])
        self.assertEqual(self.result(self.write("dup.txt", "\n".join(lines))), ("INVALID", 2))

    def test_decreasing_sequence_is_invalid(self):
        lines = read("clean.txt").split("\n")
        s = [i for i, l in enumerate(lines) if "EVENT:100" in l]
        a, b = s[20], s[21]
        lines[a], lines[b] = lines[b], lines[a]
        self.assertEqual(self.result(self.write("dec.txt", "\n".join(lines))), ("INVALID", 2))

    def test_missing_sequence_is_invalid(self):
        text = re.sub(r"(EVENT:10[01]\s+(?:STR:\"\", )?)d0:0x[0-9a-f]+ ", r"\1", read("clean.txt"))
        self.assertEqual(self.result(self.write("nod0.txt", text)), ("INVALID", 2))

    def test_header_claiming_two_cpus_is_invalid(self):
        text = read("clean.txt").replace("TRACE_CPU_NUM:: 1", "TRACE_CPU_NUM:: 2")
        self.assertEqual(self.result(self.write("cpu2.txt", text)), ("INVALID", 2))

    def test_unparsed_lines_are_invalid(self):
        self.assertEqual(self.result(self.write("unp.txt", read("clean.txt") + "garbage line!!\n")), ("INVALID", 2))

    def test_bad_budget_values_are_invalid(self):
        base = open(REAL_BUDGET).read()
        for v in ("0", "inf", "nan", "true", "-5"):
            path = self.write(f"b_{v}.toml", base.replace("mutex_block_max_us = 400", f"mutex_block_max_us = {v}"))
            with self.assertRaises(InvalidInput, msg=v):
                load_budget(path)
            self.assertEqual(main(["check", self.committed("clean.txt"), "--budget", path]), 2, v)
        path = self.write("p0.toml", base.replace("period_us = 1000", "period_us = 0"))
        self.assertEqual(main(["check", self.committed("clean.txt"), "--budget", path]), 2)

    def test_invalid_input_writes_json_and_junit(self):
        bad = open(REAL_BUDGET).read().replace('process = "rtbench"', 'process = "rtbenc"')
        b = self.write("bm.toml", bad)
        out = os.path.join(self.tmp.name, "o.xml")
        self.assertEqual(main(["check", self.committed("clean.txt"), "--budget", b, "--junit", out, "--json"]), 2)
        self.assertIn('errors="1"', open(out).read())

    def test_priority_mode_wide_traces(self):
        inv = run_check(self.committed("wide-inversion.txt"), load_budget(REAL_BUDGET))[2]
        rec = run_check(self.committed("wide-recovery.txt"), load_budget(REAL_BUDGET))[2]
        self.assertEqual(inv["inversion_mode"], "priority")
        kinds = [c["kind"] for c in inv["inversion_candidates"]]
        self.assertEqual(kinds.count("inversion"), 22)  # blocks where inversion_us > 0
        self.assertEqual(kinds.count("candidate"), 0)  # the 11.38 ms devb-eide block is an inversion by thread states
        self.assertEqual(rec["inversion_candidates"], [])
        self.assertEqual(rec["priority_inheritance"]["holder_ran_at_target_priority"], 46)
        self.assertEqual(rec["priority_inheritance"]["blocks"], 46)
        self.assertEqual(inv["priority_inheritance"]["lower_priority_non_holder_ran"], 22)
        self.assertEqual(inv["priority_inheritance"]["blocks"], 34)

    def test_late_start_attribution(self):
        rec = run_check(self.committed("wide-recovery.txt"), load_budget(REAL_BUDGET))[2]
        by = rec["late_starts_by_scheduled_thread_at_intended_release"]
        self.assertEqual(rec["late_cycles"], 351)
        self.assertEqual(max(by.values()), 348)


if __name__ == "__main__":
    unittest.main()


class PriorityFixtureTests(unittest.TestCase):
    """Wide event fixtures: a thread above the target, or below the holder, is not an inversion."""

    def fixture(self, interferer_prio):
        # control thread 2 (priority 40) blocks on a mutex held by thread 3 (priority 10);
        # thread 4 runs during the block at the given priority
        addr = "0x00000041af14f460"
        L = []
        t = [0x10000000]

        def ev(dt_us, text):
            t[0] += int(dt_us * 3185.732514)
            L.append(f"t:0x{t[0]:08x} CPU:00 {text}")

        def th(dt, state, tid, prio, pid=241697):
            ev(dt, f"THREAD  :{state:<13} pid:{pid} tid:{tid} priority:{prio} policy:1")

        header = ("TRACEPRINTER version 1.02\n -- HEADER FILE INFORMATION -- \n"
                  "  TRACE_CYCLES_PER_SEC:: 3185732514\n         TRACE_CPU_NUM:: 1\n"
                  "        TRACE_NODENAME:: kevgate-synthetic\n -- KERNEL EVENTS -- \n")
        ev(0, "CONTROL :BUFFER sequence = 1, num_events = 100")
        ev(0, "PROCESS :PROCCREATE_NAME\n                      ppid:1\n                       pid:241697\n                      name:./rtbench")
        # the holder (thread 3) is READY from the start and stays READY until it runs
        th(1, "THREADY", 3, 10)
        for i in range(20):
            th(900, "THREADY", 2, 40)
            th(10, "THRUNNING", 2, 40)
            ev(1, f"USREVENT:EVENT:100, d0:0x{i:08x} d1:0x0000000a")
            ev(100, f"KER_CALL:SYNC_MUTEX_LOCK/80 sync_p:{addr}")
            if i in (5, 12):
                th(1, "THMUTEX", 2, 40)
                th(1, "THRUNNING", 4, interferer_prio)
                th(700, "THREADY", 3, 10)
                th(1, "THRUNNING", 3, 10)
                ev(5, f"KER_CALL:SYNC_MUTEX_UNLOCK/81 sync_p:{addr}")
                th(1, "THREADY", 2, 40)
                th(2, "THRUNNING", 2, 40)
            else:
                ev(10, f"KER_CALL:SYNC_MUTEX_UNLOCK/81 sync_p:{addr}")
            ev(1, f"USREVENT:EVENT:101, d0:0x{i:08x} d1:0x00000000")
            th(1, "THNANOSLEEP", 2, 40)
            th(1, "THRUNNING", 1, 0, pid=1)
        return header + "\n".join(L) + "\n"

    def check(self, prio):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "f.txt")
            with open(path, "w") as fh:
                fh.write(self.fixture(prio))
            return run_check(path, load_budget(self.loose()))[2]

    def loose(self):
        path = os.path.join(tempfile.gettempdir(), "kg_loose.toml")
        with open(path, "w") as fh:
            fh.write(open(REAL_BUDGET).read().replace("expected_cycles = 2000", "").replace("min_wake_samples = 500", ""))
        return path

    def test_thread_above_target_is_not_flagged(self):
        d = self.check(41)
        self.assertEqual(d["inversion_candidates"], [])

    def test_thread_below_holder_is_not_flagged(self):
        d = self.check(5)
        self.assertEqual(d["inversion_candidates"], [])

    def test_middle_thread_is_flagged(self):
        d = self.check(25)
        self.assertEqual(len(d["inversion_candidates"]), 2)
        self.assertTrue(all(c["kind"] == "inversion" for c in d["inversion_candidates"]))
