import unittest
from app.algorithms import allocate,page_replace,safety,trace_stats
from app.collector import process_records,collector_benchmark

class ResourceTests(unittest.TestCase):
    def test_fit(self):
        holes=[100,500,200,300,600]; jobs=[212,417,112,426]
        r,free=allocate(holes,jobs,"First Fit")
        self.assertEqual([x[2] for x in r],[2,5,2,None])
        self.assertEqual(sum(free),sum(holes)-sum(x[1] for x in r if x[2] is not None))
        r,_=allocate(holes,jobs,"Best Fit")
        self.assertTrue(all(x[2] for x in r))
    def test_pages(self):
        refs=[7,0,1,2,0,3,0,4,2,3,0,3,2]
        self.assertEqual(page_replace(refs,3,"FIFO")[1],10)
        self.assertEqual(page_replace(refs,3,"LRU")[1],9)
        self.assertEqual(page_replace(refs,3,"Optimal")[1],7)
    def test_banker(self):
        a=[[0,1,0],[2,0,0],[3,0,2],[2,1,1],[0,0,2]]
        m=[[7,5,3],[3,2,2],[9,0,2],[2,2,2],[4,3,3]]
        s,steps,rem,need=safety(a,m,[3,3,2])
        self.assertTrue(s);self.assertEqual(len(steps),5);self.assertFalse(rem)
        self.assertFalse(safety([[1],[1]],[[2],[2]],[0])[0])
    def test_trace(self):
        data="""487 22:36:37.123456 openat(AT_FDCWD, "x", O_RDONLY) = -1 ENOENT (No such file or directory) <0.000123>
487 22:36:37.234567 wait4(488, <unfinished ...>
488 22:36:37.345678 write(1, "x", 1) = 1 <0.000023>
487 22:36:37.456789 <... wait4 resumed>NULL, 0, NULL) = 488 <0.001000>"""
        rows={name:(n,err,t,ms) for name,n,err,t,ms in trace_stats(data)}
        self.assertEqual(rows["openat"][:3],(1,1,1));self.assertEqual(rows["wait4"][:3],(1,0,1))
    def test_collector(self):
        for flag in (True,False): self.assertGreater(len(process_records(flag)),0)
        d=collector_benchmark();self.assertEqual(len(d["direct"]),5);self.assertEqual(len(d["batched"]),5)
