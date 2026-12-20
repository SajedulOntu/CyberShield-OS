import os
import json
import time
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from app.windows_native import filetime_ticks,unix_time,native_records,FILETIME_EPOCH
from app.collector import coverage,ProcessState,process_records
from app.core import save_benchmark,export_json,database

class CollectorV3Tests(unittest.TestCase):
    def test_filetime(self):
        v=FILETIME_EPOCH+10000000
        ft=SimpleNamespace(dwLowDateTime=v & 0xffffffff,dwHighDateTime=v>>32)
        self.assertEqual(filetime_ticks(ft),v)
        self.assertEqual(unix_time(v),1.0)
    def test_quality(self):
        rows=[dict(name="test",ppid=1,create_time=0,cpu_times=object(),memory_info=object(),num_threads=1),
              dict(name="restricted",ppid=1,create_time=None,cpu_times=None,memory_info=None,num_threads=0)]
        self.assertEqual(coverage(rows),dict(visible=2,complete=1,cpu=1,rss=1))
    def test_native_fallback(self):
        state=ProcessState();state.backend="Win32 snapshot"
        with patch("app.collector.native_records",side_effect=OSError("test unavailable")):
            rows,_,_=state.collect()
        self.assertTrue(rows);self.assertIn("fallback",state.backend)
    def test_cpu_delta(self):
        ct=lambda n:SimpleNamespace(user=n,system=0)
        def row(t,cpu):return dict(pid=999,ppid=1,name="test",create_time=1,cpu_times=ct(cpu),memory_info=SimpleNamespace(rss=1048576),num_threads=2,t=t)
        state=ProcessState();state.backend="psutil batched"
        with patch("app.collector.psutil.cpu_count",return_value=4),patch("app.collector.process_records",side_effect=[[row(1,2)],[row(3,6)]]):
            first,_,_=state.collect();second,_,_=state.collect()
        self.assertIsNone(first[0]["cpu"]);self.assertAlmostEqual(second[0]["cpu"],50)
    def test_persist_export(self):
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{"LOCALAPPDATA":tmp}):
            record=save_benchmark("test",{"ms":1.5})
            path=Path(tmp)/"result.json";export_json(path,record)
            self.assertEqual(json.loads(path.read_text()),record)
            db=database()
            try:self.assertEqual(db.execute("SELECT synced FROM benchmarks WHERE record_id=?",(record["record_id"],)).fetchone(),(0,))
            finally:db.close()
    @unittest.skipUnless(os.name=="nt","Requires actual Windows")
    def test_native_on_windows(self):
        rows=native_records();own=next(r for r in rows if r["pid"]==os.getpid())
        self.assertGreater(own["memory_info"].rss,0);self.assertIsNotNone(own["cpu_times"])
        self.assertGreater(len(rows),0)
