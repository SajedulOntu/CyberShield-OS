"""Configurable native I/O experiments and descriptive statistics."""
import csv
import json
import math
import os
import platform
import re
import statistics
import subprocess
from pathlib import Path
from app.core import ROOT

CHUNKS=(1,64,256,1024,4096,16384)
BYTE_SIZES=(16384,65536,262144)
COUNTERS=("calls","short_writes","voluntary_cs","involuntary_cs","minor_faults","major_faults")
TIMES=("elapsed_ms","cpu_ms","user_ms","system_ms")
SUMMARY_KEYS=("median","mean","min","max","q1","q3","iqr","stdev")

def config(mode,size,trials):
    if mode not in ("file","pipe") or size not in BYTE_SIZES or trials not in (5,9):
        raise ValueError("Invalid I/O study configuration")

def run_study(mode,size,trials):
    config(mode,size,trials);script=ROOT/"native"/"run_io_study.sh"
    if platform.system()=="Windows":
        wsl=["wsl.exe","-d",os.environ.get("CYBERSHIELD_WSL_DISTRO","Ubuntu-22.04"),"--exec"]
        p=subprocess.run(wsl+["wslpath","-a","-u",str(script)],capture_output=True,text=True,encoding="utf-8",errors="replace",timeout=15,check=True,creationflags=subprocess.CREATE_NO_WINDOW)
        command=wsl+["bash",p.stdout.strip(),mode,str(size),str(trials)]
    else:command=["bash",str(script),mode,str(size),str(trials)]
    kwargs={"creationflags":subprocess.CREATE_NO_WINDOW} if os.name=="nt" else {}
    p=subprocess.run(command,capture_output=True,text=True,encoding="utf-8",errors="replace",timeout=140,**kwargs)
    if p.returncode:raise RuntimeError(p.stderr.strip() or p.stdout.strip()[-500:] or f"Exit status {p.returncode}")
    a,sep,b=p.stdout.partition("===TRACE===")
    return a.replace("===OUTPUT===","",1).strip(),b.strip() if sep else "No trace returned."

def numeric(x):
    if isinstance(x,bool) or not isinstance(x,(int,float)) or not math.isfinite(x) or x<0:
        raise ValueError("Invalid measurement")
    return x

def stats(values):
    values=[numeric(x) for x in values]
    if len(values)<2:raise ValueError("At least two trials required")
    q1,_,q3=statistics.quantiles(values,n=4,method="inclusive")
    return dict(median=statistics.median(values),mean=statistics.mean(values),min=min(values),max=max(values),
                q1=q1,q3=q3,iqr=q3-q1,stdev=statistics.stdev(values))

def parse_study(raw,mode,size,trials):
    config(mode,size,trials)
    groups={str(c):[] for c in CHUNKS}
    for line in raw.splitlines():
        if not line.strip():continue
        r=json.loads(line)
        if r["mode"]!=mode or r["bytes"]!=size or r["chunk"] not in CHUNKS or r["verified"] is not True:
            raise ValueError("Incorrect or unverified workload")
        for k in COUNTERS+TIMES:numeric(r[k])
        if r["elapsed_ms"]<=0 or r["calls"]<math.ceil(size/r["chunk"]) or r["short_writes"]>r["calls"]:
            raise ValueError("Invalid elapsed time or operation count")
        if abs(r["cpu_ms"]-r["user_ms"]-r["system_ms"])>0.001:
            raise ValueError("Inconsistent CPU accounting")
        groups[str(r["chunk"])].append(r)
    result={}
    for chunk,runs in groups.items():
        if len(runs)!=trials:raise ValueError("Incomplete trial set")
        result[chunk]={**{k:stats([x[k] for x in runs]) for k in TIMES},
                       **{k:statistics.median(x[k] for x in runs) for k in COUNTERS},
                       "mib_s":statistics.median(size/2**20*1000/x["elapsed_ms"] for x in runs),
                       "runs":runs}
    return result

def select_buffer(result):
    """Exploratory rule: smallest tested buffer within 10% of fastest observed median."""
    fastest=min(CHUNKS,key=lambda c:result[str(c)]["elapsed_ms"]["median"])
    bound=result[str(fastest)]["elapsed_ms"]["median"]*1.10
    return fastest,min(c for c in CHUNKS if result[str(c)]["elapsed_ms"]["median"]<=bound)

def read_trace(text):
    by={str(c):{} for c in (1,4096)};totals={};current=None
    pattern=re.compile(r"^\s*[\d.]+\s+[\d.]+\s+\d+\s+(\d+)\s+(?:(\d+)\s+)?(\w+)\s*$")
    for line in text.splitlines():
        if line.startswith("==="):
            current=next((k for k in by if line.startswith("=== "+k+" ")),None)
        elif current:
            match=pattern.fullmatch(line)
            if match:
                values=[int(match[1]),int(match[2] or 0)]
                if match[3]=="total":totals[current]=values
                else:by[current][match[3]]=values
    if set(totals)!=set(by):return {}
    for k in by:
        if [sum(v[i] for v in by[k].values()) for i in (0,1)]!=totals[k]:return {}
    return {k:{"calls":totals[k][0],"errors":totals[k][1],"syscalls":by[k]} for k in by}

def export_csv(path,record):
    payload=record["payload"]
    with Path(path).open("w",newline="",encoding="utf-8-sig") as f:
        writer=csv.writer(f)
        writer.writerow(["mode","bytes","trials","chunk_bytes","median_ms","q1_ms","q3_ms","stdev_ms","mean_ms","min_ms","max_ms","cpu_ms","user_ms","system_ms","write_attempts","short_writes","mib_per_s","voluntary_context_switches","involuntary_context_switches","minor_faults","major_faults"])
        for c in CHUNKS:
            r=payload["results"][str(c)];t=r["elapsed_ms"]
            writer.writerow([payload["mode"],payload["bytes"],payload["trials"],c,t["median"],t["q1"],t["q3"],t["stdev"],t["mean"],t["min"],t["max"],
                r["cpu_ms"]["median"],r["user_ms"]["median"],r["system_ms"]["median"],r["calls"],r["short_writes"],r["mib_s"],r["voluntary_cs"],r["involuntary_cs"],r["minor_faults"],r["major_faults"]])

def export_markdown(path,record):
    p=record["payload"];results=p["results"];candidate=p["candidate"];fast=p["fastest"]
    baseline=results["1"];chosen=results[str(candidate)]
    reduction=100*(1-chosen["calls"]/baseline["calls"])
    lines=["# CyberShield OS — I/O performance study","",
           f"- Mode: {p['mode']}",f"- Payload: {p['bytes']:,} bytes",f"- Trials per buffer: {p['trials']}",
           f"- Timestamp: {record.get('created_at','Not saved')}","",
           "## Measured comparison","",
           "| Buffer (bytes) | Median elapsed ms | IQR ms | Sample SD ms | Median CPU ms | Write attempts | Median MiB/s |",
           "|---:|---:|---:|---:|---:|---:|---:|"]
    for c in CHUNKS:
        r=results[str(c)];t=r["elapsed_ms"]
        lines.append(f'| {c} | {t["median"]:.4f} | {t["iqr"]:.4f} | {t["stdev"]:.4f} | {r["cpu_ms"]["median"]:.4f} | {r["calls"]:.0f} | {r["mib_s"]:.2f} |')
    lines += ["","## Interpretation","",
              f"Fastest observed median buffer: {fast} bytes.",
              f"Smallest tested buffer within 10% of the fastest median: {candidate} bytes.",
              f"Candidate reduces instrumented write attempts by {reduction:.2f}% compared with 1-byte operations.",
              "This is an exploratory comparison of the tested buffers on this machine, not a universal optimum or a statistical significance claim.","",
              "## Kernel trace comparison",""]
    trace=p.get("trace",{})
    if trace:
        lines.append(f"Separate full traces: 1-byte total {trace['1']['calls']} calls ({trace['1']['errors']} errno returns); 4096-byte total {trace['4096']['calls']} calls ({trace['4096']['errors']} errno returns).")
    else:lines.append("Valid full kernel summaries unavailable. Write attempts above are native instrumented metrics.")
    lines += ["","## Methodology and limitations","",
              "Same deterministic nonuniform payload was verified byte-for-byte for each trial. Buffer order rotated across five or nine untraced trials. Inclusive quartiles, sample standard deviation and median per buffer summarize the measured variation. Compilation and tracer overhead are excluded from timed trials.",
              "File mode measures cached writes with readback verification outside the timed region; it is not durable storage throughput. Pipe mode includes reader verification and child reaping. Full strace runs include setup, runtime and verification calls and are separate from all timing measurements.",
              "Keep JSON for raw data and repeat with additional configurations before making broader performance claims.",""]
    Path(path).write_text("\n".join(lines),encoding="utf-8")
