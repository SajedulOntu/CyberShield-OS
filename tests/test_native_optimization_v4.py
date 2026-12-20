import unittest
from app.core import BENCH_CONFIG,benchmark_results,run_lab,trace_comparison

class V4Experiments(unittest.TestCase):
    def test_new_native_workloads(self):
        for mode,expected in {"mmap":(256,2),"sync":(0,1),"workers":(32,1),"shared":(256,0)}.items():
            with self.subTest(mode=mode):
                out,trace=run_lab("bench",mode)
                results=benchmark_results(out,mode)
                a,b=(results[k] for k in BENCH_CONFIG[mode]["keys"])
                self.assertEqual(a["calls"],expected[0]);self.assertEqual(b["calls"],expected[1])
                self.assertEqual(len(a["runs"]),5);self.assertEqual(len(b["runs"]),5)
                self.assertGreater(a["ms"],0);self.assertGreater(b["ms"],0)
                self.assertGreaterEqual(a["cpu_ms"],0);self.assertGreaterEqual(b["cpu_ms"],0)
                print(mode, "elapsed", a["ms"], b["ms"], "CPU", a["cpu_ms"], b["cpu_ms"],flush=True)
    def test_trace_comparison(self):
        trace="""=== baseline : separate traced run (all syscalls) ===
% time seconds usecs/call calls errors syscall
99.00 0.010000 10 10 1 read
1.00 0.001000 10 2 mmap
100.00 0.011000 9 12 1 total
=== optimized : separate traced run (all syscalls) ===
100.00 0.000000 0 3 mmap
100.00 0.000000 0 3 total"""
        data={row[0]:row[1:] for row in trace_comparison(trace,"mmap")}
        self.assertEqual(data["read"],(10,1,0,0))
        self.assertEqual(data["mmap"],(2,0,3,0))
        self.assertEqual(trace_comparison("Trace unavailable","mmap"),[])
    def test_incomplete_workload(self):
        with self.assertRaises(ValueError):benchmark_results('baseline {"work":1}',"mmap")
