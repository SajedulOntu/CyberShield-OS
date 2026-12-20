import unittest
from app.core import run_lab, benchmark_results, schedule

class CoreTests(unittest.TestCase):
    def test_fcfs(self):
        timeline,rows=schedule([("P1",2,5,1),("P2",3,2,0)],"FCFS")
        self.assertEqual(timeline,[("Idle",0,2),("P1",2,7),("P2",7,9)])
        self.assertEqual(rows[1],("P2",9,6,4,4))

    def test_rr(self):
        timeline,rows=schedule([("A",0,5,1),("B",1,3,1)],"Round Robin",2)
        self.assertEqual(timeline,[("A",0,2),("B",2,4),("A",4,6),("B",6,7),("A",7,8)])
        self.assertEqual(rows[0],("A",8,8,3,0))

    def test_sjf_and_priority(self):
        jobs=[("A",0,5,2),("B",0,2,3),("C",0,3,1)]
        self.assertEqual(schedule(jobs,"SJF")[0][0][0],"B")
        self.assertEqual(schedule(jobs,"Priority")[0][0][0],"C")

    def test_invalid(self):
        with self.assertRaises(ValueError): schedule([("A",0,0,1)],"FCFS")

    def test_native_programs(self):
        for mode in ["process","file","memory","pipe","sync"]:
            output,trace=run_lab("demo",mode)
            self.assertTrue(output)
            self.assertTrue(trace)

    def test_native_benchmarks(self):
        for mode in ["file","pipe"]:
            output,trace=run_lab("bench",mode)
            r=benchmark_results(output)
            self.assertEqual(r["byte"]["calls"],65536)
            self.assertEqual(r["block"]["calls"],16)

if __name__=="__main__": unittest.main()
