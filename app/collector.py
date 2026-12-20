"""Host telemetry, native Windows backend, and controlled query comparisons."""
import contextlib
import os
import statistics
import threading
import time
import psutil
from app.windows_native import native_records

FIELDS=("name","ppid","create_time","cpu_times","memory_info","num_threads")
# Avoid concurrent full process scans contaminating the profiler.
COLLECTION_LOCK=threading.Lock()

def process_records(batched=True):
    rows=[]
    for pid in psutil.pids():
        try:
            proc=psutil.Process(pid)
            if batched:
                d=proc.as_dict(attrs=FIELDS,ad_value=None)
            else:
                d={}
                for key in FIELDS:
                    try:d[key]=getattr(proc,key)()
                    except (psutil.AccessDenied,psutil.ZombieProcess):d[key]=None
            d["pid"]=pid;d["t"]=time.perf_counter()
            rows.append(d)
        except (psutil.NoSuchProcess,psutil.AccessDenied,psutil.ZombieProcess):
            continue
    return rows

def coverage(rows):
    return dict(visible=len(rows),complete=sum(all(r.get(key) is not None for key in FIELDS) for r in rows),
                cpu=sum(r.get("cpu_times") is not None for r in rows),rss=sum(r.get("memory_info") is not None for r in rows))

def collector_benchmark(progress=lambda value:None):
    kinds=["direct","batched"] + (["native"] if os.name=="nt" else [])
    data={k:[] for k in kinds}
    native_error=None
    with COLLECTION_LOCK:
        for i in range(5):
            # Rotate order to reduce systematic first/last-position bias.
            order=kinds[i%len(kinds):]+kinds[:i%len(kinds)]
            for kind in order:
                if kind=="native" and native_error:continue
                progress(f"Trial {i+1}/5 · {kind} process query")
                t=time.perf_counter()
                try:rows=native_records() if kind=="native" else process_records(kind=="batched")
                except Exception as e:
                    if kind=="native":
                        native_error=str(e);continue
                    raise
                data[kind].append(dict(ms=(time.perf_counter()-t)*1000,**coverage(rows)))
    if native_error:data["native_error"]=native_error
    return data

class ProcessState:
    def __init__(self):
        self.previous={};self.streaks={};self.alerted=set()
        self.backend="Win32 snapshot" if os.name=="nt" and os.environ.get("CYBERSHIELD_COLLECTOR","native").lower()!="psutil" else "psutil batched"
        self.fallback_reason=None
    def collect(self):
        # Time spent waiting for the profiler is not counted as scan latency.
        with COLLECTION_LOCK:
            now=time.perf_counter()
            if self.backend=="Win32 snapshot":
                try:raw=native_records()
                except Exception as e:
                    self.fallback_reason=str(e)
                    self.backend="psutil batched (fallback)"
                    self.previous.clear();self.streaks.clear();self.alerted.clear()
                    raw=process_records()
            else:raw=process_records()
            cores=psutil.cpu_count() or 1
            rows=[];latest={};alerts=[]
            for d in raw:
                key=(d["pid"],d["create_time"])
                ct=d["cpu_times"]
                total=(ct.user+ct.system) if ct is not None else None
                cpu=None
                if d["create_time"] is not None and total is not None:
                    latest[key]=(total,d["t"])
                    if key in self.previous:
                        last,t=self.previous[key];dt=d["t"]-t
                        if dt>0 and total>=last:cpu=min(100,max(0,100*(total-last)/dt/cores))
                mem=d["memory_info"]
                rows.append(dict(pid=d["pid"],ppid=d["ppid"],name=d["name"] or "Unknown",cpu=cpu,
                                 rss=mem.rss/1048576 if mem is not None else None,threads=d["num_threads"],status="Sampled"))
                if cpu is not None and cpu>=75:
                    self.streaks[key]=self.streaks.get(key,0)+1
                    if self.streaks[key]>=3 and key not in self.alerted:
                        alerts.append(f'{d["name"]} (PID {d["pid"]}) used ≥75% total CPU capacity for three process samples.')
                        self.alerted.add(key)
                else:self.streaks.pop(key,None);self.alerted.discard(key)
            self.previous=latest
            self.alerted.intersection_update(latest)
            self.streaks={k:v for k,v in self.streaks.items() if k in latest}
            return rows,alerts,(time.perf_counter()-now)*1000
