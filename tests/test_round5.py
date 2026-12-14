"""Round 5: the budget owns the verdict, missing measurements are not PASS, own-loop budgets."""
import io
import contextlib
import json
import os
import tempfile
import unittest

from kevgate.cli import main, run_check
from kevgate.budget import ConfigError, load_budget

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TRACES = os.path.join(ROOT, "traces")
REAL = os.path.join(ROOT, "budgets", "rtbench.toml")


def quiet(argv):
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        return main(argv)


class Round5(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def budget(self, text=None, drop=(), replace=()):
        s = text if text is not None else open(REAL).read()
        s = "\n".join(l for l in s.splitlines() if not l.startswith(tuple(drop))) if drop else s
        for a, b in replace:
            self.assertIn(a, s)
            s = s.replace(a, b)
        p = os.path.join(self.tmp.name, f"b{len(os.listdir(self.tmp.name))}.toml")
        open(p, "w").write(s + "\n")
        return p

    def check(self, trace, b):
        rc = quiet(["check", os.path.join(TRACES, trace), "--budget", b])
        return run_check(os.path.join(TRACES, trace), load_budget(b))[2], rc

    def test_budget_owns_inversion_verdict(self):
        b = self.budget(replace=[("priority_inversion_max_us = 50", "priority_inversion_max_us = 20000")])
        d, rc = self.check("wide-inversion.txt", b)
        v = {x["check"]: x for x in d["verdicts"]}
        self.assertTrue(v["priority_inversion_max_us"]["pass"])
        self.assertTrue(d["inversion_candidates"])
        # still FAIL, but only because mutex_block_max_us and unboosted_blocks_max fail
        failed = {k for k, x in v.items() if not x["pass"]}
        self.assertEqual(d["result"], "FAIL")
        self.assertTrue(failed)
        b2 = self.budget(drop=("unboosted_blocks_max", "mutex_block_max_us"),
                         replace=[("priority_inversion_max_us = 50", "priority_inversion_max_us = 20000")])
        d2, rc2 = self.check("wide-inversion.txt", b2)
        self.assertEqual(d2["result"], "PASS")
        self.assertEqual(rc2, 0)

    def test_inversion_limit_zero_allowed(self):
        b = self.budget(replace=[("priority_inversion_max_us = 50", "priority_inversion_max_us = 0")])
        load_budget(b)
        d, rc = self.check("wide-recovery.txt", b)
        self.assertEqual(d["result"], "PASS")

    def test_fast_trace_with_priority_keys_is_invalid(self):
        for trace in ("inversion.txt", "clean.txt"):
            d, rc = self.check(trace, REAL)
            self.assertEqual((d["result"], rc), ("INVALID", 2), trace)

    def test_fast_trace_only_new_keys_is_invalid(self):
        b = self.budget(text='[target]\nprocess = "rtbench"\ntid = 2\n[events]\nlateness_in_d1 = true\n'
                             '[budget]\nperiod_us = 1000\npriority_inversion_max_us = 50\nunboosted_blocks_max = 0\n')
        d, rc = self.check("inversion.txt", b)
        self.assertEqual((d["result"], rc), ("INVALID", 2))

    def test_identical_event_ids_config_error(self):
        b = self.budget(replace=[("cycle_end = 101", "cycle_end = 100")])
        self.assertEqual(quiet(["check", os.path.join(TRACES, "wide-clean.txt"), "--budget", b]), 3)

    def test_malformed_table_config_error(self):
        b = self.budget(text='target = 42\n[events]\nlateness_in_d1 = true\n[budget]\nperiod_us = 1000\n')
        self.assertEqual(quiet(["check", os.path.join(TRACES, "wide-clean.txt"), "--budget", b]), 3)

    def test_lateness_false_with_lateness_key_config_error(self):
        b = self.budget(replace=[("lateness_in_d1 = true", "lateness_in_d1 = false")],
                        drop=())
        open(b, "a").write("late_cycles_max = 5\n")
        self.assertEqual(quiet(["check", os.path.join(TRACES, "wide-clean.txt"), "--budget", b]), 3)

    def test_lateness_false_ignores_d1(self):
        b = self.budget(replace=[("lateness_in_d1 = true", "lateness_in_d1 = false")])
        d, rc = self.check("wide-clean.txt", b)
        self.assertEqual(d["start_lateness"]["count"], 0)
        self.assertFalse(d["lateness_checked"])

    def test_example_budget_works(self):
        d, rc = self.check("wide-clean.txt", os.path.join(ROOT, "budgets", "example-controller.toml"))
        self.assertEqual((d["result"], rc), ("PASS", 0))

    def test_thread_without_markers(self):
        d, rc = self.check("wide-clean.txt", os.path.join(ROOT, "budgets", "system-thread.toml"))
        self.assertEqual(d["cycles_seen"], 0)
        self.assertIn(d["result"], ("PASS", "FAIL"))
        self.assertGreater(d["wake_latency"]["count"], 0)

    def test_config_error_html_says_config_error(self):
        b = self.budget(replace=[("cycle_end = 101", "cycle_end = 100")])
        h = os.path.join(self.tmp.name, "r.html")
        quiet(["check", os.path.join(TRACES, "wide-clean.txt"), "--budget", b, "--html", h])
        self.assertIn("CONFIG ERROR", open(h).read())

    def test_json_exports_deadline_fields(self):
        d, rc = self.check("wide-clean.txt", os.path.join(ROOT, "budgets", "deadline.toml"))
        for k in ("deadline_us", "completion_misses", "max_overrun_us", "deadline_misses",
                  "cycles_started_without_sleeping"):
            self.assertIn(k, d)

    def test_findings_sorted_longest_first(self):
        d, rc = self.check("wide-inversion.txt", REAL)
        inv = [f["inversion_us"] for f in d["inversion_candidates"]]
        self.assertEqual(inv, sorted(inv, reverse=True))


if __name__ == "__main__":
    unittest.main()
