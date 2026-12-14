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

# Lines taken from our own real trace traces/clean.txt (QNX 8.0 traceprinter 1.02 output).
DOC_SAMPLE = """TRACEPRINTER version 1.02
TRACEPARSER LIBRARY version 1.02
 -- HEADER FILE INFORMATION -- 
            TRACE_DATE:: Sun Dec 13 19:57:50 2026
       TRACE_VER_MAJOR:: 2
       TRACE_VER_MINOR:: 01
   TRACE_LITTLE_ENDIAN:: TRUE
        TRACE_ENCODING:: 16 byte events
       TRACE_BOOT_DATE:: Sun Dec 13 19:49:30 2026
  TRACE_CYCLES_PER_SEC:: 3185732514
         TRACE_CPU_NUM:: 1
         TRACE_SYSNAME:: QNX
        TRACE_NODENAME:: kevgate
     TRACE_SYS_RELEASE:: 8.0.0
     TRACE_SYS_VERSION:: 2026/10/30-09:10:05EDT
         TRACE_MACHINE:: x86pc
  TRACE_KERNEL_VERSION:: 2.8.0
     TRACE_SYSPAGE_LEN:: 2192
       TRACE_FILE_NAME:: /tmp/clean1.kev
TRACE_TRACELOGGER_ARGS:: tracelogger -s 4 -f /tmp/clean1.kev
 -- KERNEL EVENTS -- 
t:0x456eb98b CPU:00 THREAD          :THREADY            pid:1765400 tid:2 
t:0x456f75d8 CPU:00 THREAD          :THINTR             pid:1 tid:3 
t:0x456f7862 CPU:00 THREAD          :THRUNNING          pid:1765400 tid:2 
t:0x456f7f18 CPU:00 KER_EXIT        :TIMER_TIMEOUT/75   prev_timeout_flags:0x00000000 otime(sec):0
t:0x456faf00 CPU:00 USREVENT        :EVENT:100          STR:"", d0:0x00000000 d1:0x000001fe
t:0x45750e2e CPU:00 USREVENT        :EVENT:101          STR:"", d0:0x00000000 d1:0x00000000
t:0x457512b8 CPU:00 KER_CALL        :TIMER_TIMEOUT/75   timeout_flags:0x80001000 ntime(sec):500
t:0x4575d487 CPU:00 THREAD          :THNANOSLEEP        pid:1765400 tid:2 
"""


class ParserTests(unittest.TestCase):
    def test_real_sample(self):
        tr = parse_text(DOC_SAMPLE)
        self.assertEqual(tr.cycles_per_sec, 3185732514)
        run = [e for e in tr.events if e.name == "THRUNNING"][0]
        self.assertEqual((run.int_param("pid"), run.int_param("tid")), (1765400, 2))
        usr = [e for e in tr.events if e.cls == "USREVENT"]
        self.assertEqual(usr[0].int_param("id"), 100)
        self.assertEqual(usr[0].int_param("d1"), 0x1fe)
        self.assertEqual(usr[1].int_param("id"), 101)
        self.assertEqual(tr.events[-1].name, "THNANOSLEEP")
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
        d = self.check("wide-clean")
        self.assertTrue(d["pass"], d["verdicts"])
        self.assertFalse(d["synthetic_trace"])
        self.assertEqual(d["qnx_release"], "8.0.0")
        self.assertEqual(d["cycles_seen"], 2000)

    def test_hog_fails_on_wake_latency(self):
        d = self.check("hog")
        failed = {v["check"] for v in d["verdicts"] if not v["pass"]}
        self.assertEqual(failed, {"wake_latency_p95_us"})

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
        self.assertGreater(first["us"], 800)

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
