import os
import subprocess
import sys
import unittest

from kevgate.budget import evaluate, inversion_candidates, load_budget
from kevgate.cli import main, run_check
from kevgate.parser import parse_text

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUDGET = os.path.join(ROOT, "budgets", "synthetic.toml")
REAL_BUDGET = os.path.join(ROOT, "budgets", "rtbench.toml")
TRACES = os.path.join(ROOT, "traces")
FIX = os.path.join(ROOT, "fixtures")

# Lines copied from the QNX SDP 8.0 SAT guide example output
# ("Inserting a simple user event"), used to pin the parser to the real format.
DOC_SAMPLE = """TRACEPRINTER version 1.02
TRACEPARSER LIBRARY version 1.02
 -- HEADER FILE INFORMATION -- 
       TRACE_FILE_NAME:: usr_event_simple.kev
  TRACE_CYCLES_PER_SEC:: 736629000
         TRACE_CPU_NUM:: 1
         TRACE_SYSNAME:: QNX
 -- KERNEL EVENTS -- 
t:0x254620e4 CPU:00 CONTROL: BUFFER sequence = 54, num_events = 714
t:0x25496c81 CPU:00 PROCESS :PROCCREATE_NAME
                      ppid:426022
                       pid:1810480
                      name:./usr_event_simple
t:0x2549701a CPU:00 THREAD  :THCREATE      pid:1810480 tid:1
t:0x25497112 CPU:00 THREAD  :THRUNNING     pid:1810480 tid:1 
t:0x2549793a CPU:00 KER_EXIT:TRACE_EVENT/01 ret_val:0x00000000 empty:0x00000000
t:0x25497f48 CPU:00 USREVENT:EVENT:111, d0:0x00000001 d1:0x0000000b
t:0x25499451 CPU:00 USREVENT:EVENT:555 STR:"Hello world"
t:0x2549bde5 CPU:00 KER_CALL:THREAD_DESTROY/47 tid:-1 status_p:0
"""


class ParserTests(unittest.TestCase):
    def test_doc_sample(self):
        tr = parse_text(DOC_SAMPLE)
        self.assertEqual(tr.cycles_per_sec, 736629000)
        self.assertEqual(tr.process_names[1810480], "./usr_event_simple")
        self.assertEqual(tr.pids_named("usr_event_simple"), [1810480])
        run = [e for e in tr.events if e.name == "THRUNNING"][0]
        self.assertEqual((run.int_param("pid"), run.int_param("tid")), (1810480, 1))
        usr = [e for e in tr.events if e.cls == "USREVENT"]
        self.assertEqual(usr[0].int_param("id"), 111)
        self.assertEqual(usr[0].int_param("d1"), 11)
        self.assertEqual(usr[1].params["STR"], "Hello world")
        self.assertEqual(tr.events[-1].name, "THREAD_DESTROY/47")
        self.assertFalse(tr.synthetic)

    def test_rollover_is_monotonic(self):
        text = DOC_SAMPLE.split(" -- KERNEL EVENTS -- ")[0] + " -- KERNEL EVENTS -- \n" + \
            "t:0xfffffff0 CPU:00 THREAD  :THREADY pid:1 tid:2\n" \
            "t:0x00000010 CPU:00 THREAD  :THRUNNING pid:1 tid:2\n"
        tr = parse_text(text)
        self.assertEqual(tr.events[1].cycles - tr.events[0].cycles, 0x20)

    def test_needs_header(self):
        with self.assertRaises(ValueError):
            parse_text("t:0x1 CPU:00 THREAD :THRUNNING pid:1 tid:1\n")


class RealTraceTests(unittest.TestCase):
    """Traces captured from QNX SDP 8.0 (VirtualBox VM, one CPU) with tracelogger and traceprinter."""

    def setUp(self):
        self.budget = load_budget(REAL_BUDGET)

    def check(self, name):
        return run_check(os.path.join(TRACES, f"{name}.txt"), self.budget)[2]

    def test_clean_passes(self):
        d = self.check("clean")
        self.assertTrue(d["pass"], d["verdicts"])
        self.assertFalse(d["synthetic_trace"])
        self.assertEqual(d["qnx_release"], "8.0.0")
        self.assertEqual(d["cycles_seen"], 2000)

    def test_hog_fails_on_wake_latency(self):
        d = self.check("hog")
        failed = {v["check"] for v in d["verdicts"] if not v["pass"]}
        self.assertEqual(failed, {"wake_latency_p99_us"})

    def test_inversion_names_thread_4(self):
        d = self.check("inversion")
        self.assertFalse(d["pass"])
        self.assertGreater(len(d["inversion_candidates"]), 10)
        for inv in d["inversion_candidates"]:
            self.assertTrue(inv["ran_meanwhile"][0]["thread"].endswith("/4 rtbench"))


class CheckTests(unittest.TestCase):
    def setUp(self):
        self.budget = load_budget(BUDGET)

    def check(self, name):
        return run_check(os.path.join(FIX, f"synthetic-{name}.txt"), self.budget)[2]

    def test_clean_passes(self):
        d = self.check("clean")
        self.assertTrue(d["pass"], d["verdicts"])
        self.assertTrue(d["synthetic_trace"])
        self.assertEqual(d["cycles_seen"], 600)
        self.assertLess(d["wake_latency"]["max_us"], 30)

    def test_hog_fails_on_latency_only(self):
        d = self.check("hog")
        failed = {v["check"] for v in d["verdicts"] if not v["pass"]}
        self.assertIn("wake_latency_max_us", failed)
        self.assertNotIn("mutex_block_max_us", failed)
        self.assertEqual(d["inversion_candidates"], [])

    def test_inversion_names_the_intruder(self):
        d = self.check("inversion")
        self.assertFalse(d["pass"])
        self.assertTrue(d["inversion_candidates"])
        first = d["inversion_candidates"][0]["ran_meanwhile"][0]
        self.assertTrue(first["thread"].endswith("/4 rtbench"), first)
        self.assertGreater(first["us"], 1900)

    def test_cli_exit_codes_and_outputs(self):
        out_html = os.path.join(ROOT, "tests", "_out.html")
        out_xml = os.path.join(ROOT, "tests", "_out.xml")
        try:
            self.assertEqual(main(["check", os.path.join(FIX, "synthetic-clean.txt"), "--budget", BUDGET,
                                   "--html", out_html, "--junit", out_xml]), 0)
            self.assertIn("#011F5B", open(out_html).read())
            self.assertIn('failures="0"', open(out_xml).read())
            self.assertEqual(main(["check", os.path.join(FIX, "synthetic-hog.txt"), "--budget", BUDGET]), 1)
            self.assertEqual(main(["check", "missing.txt", "--budget", BUDGET]), 2)
        finally:
            for f in (out_html, out_xml):
                if os.path.exists(f):
                    os.remove(f)

    def test_diff(self):
        rc = main(["diff", os.path.join(FIX, "synthetic-clean.txt"),
                   os.path.join(FIX, "synthetic-inversion.txt"), "--budget", BUDGET])
        self.assertEqual(rc, 1)

    def test_kev_without_traceprinter(self):
        env = dict(os.environ, PATH="/nonexistent")
        r = subprocess.run([sys.executable, "-m", "kevgate", "check", "x.kev", "--budget", BUDGET],
                           cwd=ROOT, env=env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)
        self.assertIn("traceprinter", r.stderr)


if __name__ == "__main__":
    unittest.main()
