"""Platform-neutral workload orchestration and OS algorithms."""
from __future__ import annotations
import json
import os
import platform
import re
import sqlite3
import statistics
import subprocess
import time
from collections import deque
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEMOS = ("process", "file", "memory", "pipe", "sync", "lifecycle", "limit")
BENCH_CONFIG = {
    "file": dict(title="File I/O batching",labels=("Byte-at-a-time writes","4 KiB buffered writes"),keys=("byte","block"),work=65536,unit="bytes",counter="data write attempts",primary="WRITE CALL REDUCTION",note="64 KiB cached writes; verification is outside timed region. No durable disk throughput claim."),
    "pipe": dict(title="Pipe IPC batching",labels=("Byte-at-a-time pipe writes","4 KiB pipe writes"),keys=("byte","block"),work=65536,unit="bytes",counter="data write attempts",primary="WRITE CALL REDUCTION",note="64 KiB through a pipe; timed transfers include receiver verification and child completion."),
    "mmap": dict(title="Memory-mapped file access",labels=("4 KiB read() scan","mmap() + munmap() scan"),keys=("baseline","optimized"),work=1048576,unit="bytes",counter="read/map operations",primary="READ / MAP CALL REDUCTION",note="Scan and verify 1 MiB of cached file data in both variants. Mapping setup/teardown included; minor page faults are not counted by strace."),
    "sync": dict(title="Blocking synchronization",labels=("Atomic busy waiting","Blocking semaphore"),keys=("baseline","optimized"),work=40,unit="ms requested wait",counter="worker wait API calls",primary="CPU TIME REDUCTION",note="Same 40 ms release delay and join. Busy polling is bounded and race-free; semaphore may invoke futex. Compare CPU time, not a wall-time speedup."),
    "workers": dict(title="Persistent worker reuse",labels=("32 child processes","One reused child process"),keys=("baseline","optimized"),work=32,unit="tasks",counter="fork attempts",primary="PROCESS CREATION REDUCTION",note="Both compute and verify the same 32 task results. Process setup, pipes, result verification and reaping are timed; one sequential worker, not parallel throughput."),
    "shared": dict(title="Shared memory vs pipe IPC",labels=("Two-pipe acknowledged transfer","Shared mmap + semaphores"),keys=("baseline","optimized"),work=1048576,unit="bytes",counter="parent data write attempts",primary="DATA WRITE CALL REDUCTION",note="16 acknowledged 64 KiB messages; both verify content. Includes setup, handoff and cleanup. Shared memory still incurs mmap, semaphore/futex and process syscalls."),
}
BENCHES=tuple(BENCH_CONFIG)


def lab_command(kind, mode):
    if mode not in (DEMOS if kind == "demo" else BENCHES if kind == "bench" else ()):
        raise ValueError("Unknown workload")
    script = ROOT / "native" / "run_lab.sh"
    if platform.system() == "Windows":
        distro = os.environ.get("CYBERSHIELD_WSL_DISTRO", "Ubuntu-22.04")
        base = ["wsl.exe", "-d", distro, "--exec"]
        # wslpath translates paths including spaces; no shell interpolation.
        path = subprocess.run(base + ["wslpath", "-a", "-u", str(script)], capture_output=True,
                              text=True, encoding="utf-8", errors="replace", timeout=15,
                              check=True, creationflags=subprocess.CREATE_NO_WINDOW).stdout.strip()
        return base + ["bash", path, kind, mode]
    return ["bash", str(script), kind, mode]


def run_lab(kind, mode):
    cmd = lab_command(kind, mode)
    kwargs = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=90, **kwargs)
    if p.returncode:
        raise RuntimeError(p.stderr.strip() or p.stdout.strip() or f"Exit status {p.returncode}")
    output, sep, trace = p.stdout.partition("===TRACE===")
    output = output.replace("===OUTPUT===", "", 1).strip()
    return output, trace.strip() if sep else "No trace returned."


def benchmark_results(output, mode="file"):
    config=BENCH_CONFIG[mode]
    groups={key:[] for key in config["keys"]}
    for line in output.splitlines():
        kind,_,payload=line.partition(" ")
        if kind in groups:groups[kind].append(json.loads(payload))
    result={}
    for kind,runs in groups.items():
        if len(runs)!=5 or any(r.get("work",r.get("bytes"))!=config["work"] or not r.get("verified",False) for r in runs):
            raise ValueError("Incomplete, wrong-size or unverified benchmark data")
        result[kind]={"ms":statistics.median(r["elapsed_ms"] for r in runs),
            "calls":statistics.median(r["calls"] for r in runs),
            "cpu_ms":statistics.median(r["cpu_ms"] for r in runs),"runs":runs}
    return result


def trace_comparison(trace,mode):
    keys=BENCH_CONFIG[mode]["keys"]
    groups={k:{} for k in keys}; finished=set(); current=None
    pattern=re.compile(r"^\s*[\d.]+\s+[\d.]+\s+\d+\s+(\d+)\s+(?:(\d+)\s+)?(\w+)\s*$")
    total_pattern=re.compile(r"^\s*[\d.]+\s+[\d.]+\s+\d+\s+(\d+)\s+(?:(\d+)\s+)?total\s*$")
    for line in trace.splitlines():
        if line.startswith("==="):
            current=next((k for k in keys if line.startswith("=== "+k+" ")),None)
        if current is None:continue
        total=total_pattern.match(line)
        if total:finished.add(current);continue
        m=pattern.match(line)
        if m:groups[current][m[3]]=(int(m[1]),int(m[2] or 0))
    if len(finished)!=2:return []
    a,b=(groups[k] for k in keys)
    rows=[(k,*a.get(k,(0,0)),*b.get(k,(0,0))) for k in sorted(set(a)|set(b),key=lambda k:-(a.get(k,(0,0))[0]+b.get(k,(0,0))[0]))]
    return rows


def schedule(jobs, algorithm, quantum=2):
    """Jobs: (PID, arrival, burst, priority); smaller priority is higher."""
    if algorithm not in ("FCFS", "SJF", "Priority", "Round Robin"):
        raise ValueError("Unknown algorithm")
    if quantum < 1 or not jobs or len(jobs) > 100:
        raise ValueError("Choose 1–100 jobs and positive quantum")
    if any(a < 0 or b < 1 or a > 10000 or b > 10000 for _,a,b,_ in jobs):
        raise ValueError("Arrival 0–10000; burst 1–10000")
    if sum(j[2] for j in jobs) > 20000:
        raise ValueError("Total burst time must be 20000 or less")
    if len({j[0] for j in jobs}) != len(jobs):
        raise ValueError("Process IDs must be unique")
    pending = deque(sorted(jobs, key=lambda j: j[1]))
    ready = []
    remaining = {p:b for p,a,b,pr in jobs}
    began, end = {}, {}
    t = 0
    timeline = []
    while pending or ready:
        if not ready and pending and pending[0][1] > t:
            timeline.append(("Idle", t, pending[0][1]))
            t = pending[0][1]
        while pending and pending[0][1] <= t:
            ready.append(pending.popleft())
        if algorithm == "SJF":
            idx = min(range(len(ready)), key=lambda i: ready[i][2])
        elif algorithm == "Priority":
            idx = min(range(len(ready)), key=lambda i: ready[i][3])
        else:
            idx = 0
        job = ready.pop(idx)
        pid, a, b, pr = job
        began.setdefault(pid,t)
        duration = min(quantum,remaining[pid]) if algorithm == "Round Robin" else remaining[pid]
        timeline.append((pid,t,t+duration))
        t += duration
        remaining[pid] -= duration
        while pending and pending[0][1] <= t:
            ready.append(pending.popleft())
        if remaining[pid]:
            ready.append(job)
        else:
            end[pid] = t
    rows = [(p, end[p], end[p]-a, end[p]-a-b, began[p]-a) for p,a,b,pr in jobs]
    return timeline, rows


def database():
    folder = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / ".local" / "share"))) / "CyberShieldOS"
    folder.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(folder / "events.db", timeout=2)
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY, ts TEXT NOT NULL, category TEXT NOT NULL, message TEXT NOT NULL)")
    return db


def log_event(category, message):
    with database() as db:
        db.execute("INSERT INTO events(ts,category,message) VALUES(?,?,?)",
                   (time.strftime("%Y-%m-%d %H:%M:%S"),category,message))


def recent_events():
    with database() as db:
        return db.execute("SELECT ts,category,message FROM events ORDER BY id DESC LIMIT 150").fetchall()

def save_benchmark(kind,payload):
    """Durable local structured measurements (no raw process inventory)."""
    import uuid
    from datetime import datetime, timezone
    record={"record_id":str(uuid.uuid4()),"created_at":datetime.now(timezone.utc).isoformat(),
            "kind":kind,"version":"0.5.2","payload":payload}
    db=database()
    try:
        with db:
            db.execute("CREATE TABLE IF NOT EXISTS benchmarks (record_id TEXT PRIMARY KEY, created_at TEXT NOT NULL, kind TEXT NOT NULL, payload TEXT NOT NULL, synced INTEGER NOT NULL DEFAULT 0)")
            db.execute("INSERT INTO benchmarks(record_id,created_at,kind,payload) VALUES(?,?,?,?)",
                       (record["record_id"],record["created_at"],kind,json.dumps(record)))
    finally:db.close()
    return record

def export_json(path,record):
    Path(path).write_text(json.dumps(record,indent=2,ensure_ascii=False),encoding="utf-8")
