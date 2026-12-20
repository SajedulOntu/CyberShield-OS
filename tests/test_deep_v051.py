from __future__ import annotations
import json
import platform
import shutil
import subprocess
import tempfile
import unittest
import uuid
from pathlib import Path
from app.trace_analysis import parse_trace,summarize,lifecycle_observations
from app import research,cloud

# Synthetic representative format only; actual traces must come from the target kernel.
TRACE='''487 23:59:59.995000 execve("/tmp/lab", ["lab"], 0x123) = 0 <0.000330>
487 23:59:59.996000 clone(child_stack=NULL, flags=SIGCHLD) = 488 <0.000224>
487 23:59:59.997000 wait4(488, <unfinished ...>
488 00:00:00.001000 execve("/bin/echo", ["echo"], 0x123) = 0 <0.000458>
488 00:00:00.002000 access("/etc/ld.so.preload", R_OK) = -1 ENOENT (No such file) <0.000009>
488 00:00:00.003000 +++ exited with 0 +++
487 00:00:00.004000 <... wait4 resumed>[{WIFEXITED(s) && WEXITSTATUS(s) == 0}], 0, NULL) = 488 <0.007000>
487 00:00:00.005000 <... read resumed>"x", 1) = 1 <0.000010>
487 00:00:00.006000 close(3 <unfinished ...>'''

class TraceDeepTests(unittest.TestCase):
    def test_correlation_lifecycle_midnight(self):
        p=parse_trace(TRACE)
        self.assertEqual(p["pending"],1);self.assertEqual(p["orphaned"],1)
        self.assertEqual(len(p["calls"]),6)
        wait=next(x for x in p["calls"] if x["name"]=="wait4")
        self.assertTrue(wait["paired"]);self.assertAlmostEqual(wait["t_ms"],2,places=3)
        self.assertEqual(wait["duration_ms"],7)
        self.assertTrue(next(x for x in p["calls"] if x["name"]=="read")["missing_start"])
        self.assertIn("Child task created",[x["event"] for x in p["lifecycle"]])
        self.assertIn("Exit observed",[x["event"] for x in p["lifecycle"]])
        summary=summarize(p["calls"],"category")
        self.assertEqual(sum(x["errors"] for x in summary),1)
        self.assertTrue(all(x["t_ms"]>=0 for x in p["calls"]))
    def test_unavailable_and_states(self):
        self.assertEqual(parse_trace("Trace unavailable")["calls"],[])
        self.assertEqual(lifecycle_observations("STATE 99 Z waitid observed"),[("99","Z","waitid observed")])
    def test_stats_and_trace_summary(self):
        s=research.stats([1,2,3,4,5]);self.assertEqual(s["q1"],2);self.assertEqual(s["q3"],4);self.assertEqual(s["median"],3)
        text="\n".join(f"=== {c} : separate full syscall summary ===\n50.00 0.000010 5 2 write\n50.00 0.000010 5 2 1 read\n100.00 0.000020 5 4 1 total" for c in (1,4096))
        self.assertEqual(research.read_trace(text)["1"]["calls"],4)
        self.assertEqual(research.read_trace(text.replace("4 1 total","5 1 total")),{})
        self.assertEqual(research.read_trace("Trace unavailable"),{})

@unittest.skipUnless(platform.system()=="Linux" and shutil.which("gcc"),"Requires Linux GCC")
class NativeDeepTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory();base=Path(cls.tmp.name);cls.lab=base/"lab";cls.study=base/"study"
        for exe,source,extra in ((cls.lab,"lab.c",["-pthread"]),(cls.study,"io_study.c",[])):
            subprocess.run(["gcc","-std=c11","-O2","-Wall","-Wextra","-Werror",*extra,str(research.ROOT/"native"/source),"-o",str(exe)],check=True,timeout=20)
        cls.data={}
        for mode in ("file","pipe"):
            raw=[]
            for c in research.CHUNKS:
                raw.append(subprocess.check_output([str(cls.study),mode,"16384",str(c)],text=True,timeout=8).strip())
            # Replicate fixture only to exercise the parser's required shape; not benchmark results.
            cls.data[mode]="\n".join(raw*5)
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()
    def test_lifecycle_and_kernel_limit(self):
        out=subprocess.check_output([str(self.lab),"lifecycle"],text=True,timeout=8)
        rows=lifecycle_observations(out);self.assertEqual(len(rows),5)
        self.assertEqual(rows[1][1],"T");self.assertEqual(rows[3][1],"Z");self.assertEqual(rows[4][1],"-")
        self.assertIn("wait4 reaped child",out)
        limit=subprocess.check_output([str(self.lab),"limit"],text=True,timeout=8)
        self.assertIn("Third write blocked by kernel: EFBIG",limit)
        self.assertIn("Actual file size: 8192 bytes",limit)
    def test_configured_buffer_sizes_and_verification(self):
        for mode in ("file","pipe"):
            result=research.parse_study(self.data[mode],mode,16384,5)
            self.assertEqual(set(result),{str(c) for c in research.CHUNKS})
            for c in research.CHUNKS:
                self.assertGreaterEqual(result[str(c)]["calls"],16384//c)
            fast,knee=research.select_buffer(result)
            self.assertIn(fast,research.CHUNKS);self.assertIn(knee,research.CHUNKS)
            self.assertLessEqual(result[str(knee)]["elapsed_ms"]["median"],1.1*result[str(fast)]["elapsed_ms"]["median"])
        with self.assertRaises(ValueError):research.parse_study(self.data["file"],"pipe",16384,5)
    def test_invalid_size_and_trial_count(self):
        with self.assertRaises(ValueError):research.parse_study(self.data["file"],"file",16384,9)
        with self.assertRaises(ValueError):research.config("file",10,5)
        p=subprocess.run([str(self.study),"file","16384","123"],timeout=2)
        self.assertNotEqual(p.returncode,0)
    def test_sanitized_cloud_and_exports(self):
        results=research.parse_study(self.data["file"],"file",16384,5);fast,candidate=research.select_buffer(results)
        r={"record_id":str(uuid.uuid4()),"created_at":"2026-12-20T00:00:00+00:00","version":"0.5.1","kind":"io_study",
           "payload":{"mode":"file","bytes":16384,"trials":5,"results":results,"fastest":fast,"candidate":candidate,"raw_trace":"private path"}}
        safe=json.dumps(cloud.sanitize(r))
        self.assertNotIn("private path",safe);self.assertNotIn('"runs"',safe)
        self.assertIn("buffers",safe)
        csv=Path(self.tmp.name)/"export.csv";md=Path(self.tmp.name)/"report.md"
        research.export_csv(csv,r);research.export_markdown(md,r)
        self.assertEqual(len(csv.read_text(encoding="utf-8-sig").splitlines()),7)
        self.assertIn("Measured comparison",md.read_text())
