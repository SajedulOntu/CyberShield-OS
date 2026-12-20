"""Pure resource management simulations, independently testable."""
from collections import deque
import re


def allocate(holes, jobs, method):
    """Variable-partition allocation: split holes, no simulated deallocation."""
    if method not in ("First Fit","Best Fit","Worst Fit"):
        raise ValueError("Unknown placement policy")
    if not holes or not jobs or len(holes)>50 or len(jobs)>100:
        raise ValueError("Use 1–50 holes and 1–100 requests")
    if any(not 0 < v <= 1000000 for v in holes+jobs):
        raise ValueError("Sizes must be positive and at most 1000000")
    free=holes.copy(); out=[]
    for i,need in enumerate(jobs,1):
        options=[k for k,x in enumerate(free) if x>=need]
        if not options:
            out.append((f"P{i}",need,None,None)); continue
        k=options[0] if method=="First Fit" else min(options,key=lambda x:free[x]) if method=="Best Fit" else max(options,key=lambda x:free[x])
        free[k]-=need
        out.append((f"P{i}",need,k+1,free[k]))
    return out,free


def page_replace(refs, frames, policy):
    if policy not in ("FIFO","LRU","Optimal"):
        raise ValueError("Unknown replacement policy")
    if not 1<=frames<=12 or not 1<=len(refs)<=200:
        raise ValueError("Use 1–12 frames and up to 200 page references")
    if any(p<0 or p>99999 for p in refs):
        raise ValueError("Page IDs must be 0–99999")
    mem=[]; last={}; events=[]; faults=0
    for i,p in enumerate(refs):
        hit=p in mem; evicted=None
        if not hit:
            faults+=1
            if len(mem)<frames: mem.append(p)
            else:
                if policy=="FIFO":
                    evicted=mem.pop(0); mem.append(p)
                else:
                    if policy=="LRU": k=min(range(len(mem)),key=lambda j:last[mem[j]])
                    else:
                        def future(v):
                            try:return refs.index(v,i+1)
                            except ValueError:return float("inf")
                        k=max(range(len(mem)),key=lambda j:future(mem[j]))
                    evicted=mem[k]; mem[k]=p
        last[p]=i
        events.append((i+1,p,tuple(mem),"Hit" if hit else "Fault",evicted))
    return events,faults


def safety(allocation, maximum, available):
    n=len(allocation); m=len(available)
    if not 1<=n<=40 or not 1<=m<=12 or len(maximum)!=n:
        raise ValueError("Use 1–40 processes and 1–12 resource types; row counts must match")
    if any(len(r)!=m for r in allocation+maximum):
        raise ValueError("Every matrix row must match Available width")
    if any(type(v) is not int or not 0<=v<=1000000 for r in allocation+maximum+[available] for v in r):
        raise ValueError("Resources must be nonnegative integers (max 1000000)")
    if any(a>b for ar,mr in zip(allocation,maximum) for a,b in zip(ar,mr)):
        raise ValueError("Allocation must not exceed Maximum")
    need=[[b-a for a,b in zip(ar,mr)] for ar,mr in zip(allocation,maximum)]
    work=available.copy(); finished=set(); steps=[]
    while True:
        selected=next((i for i in range(n) if i not in finished and all(x<=y for x,y in zip(need[i],work))),None)
        if selected is None:break
        before=work.copy(); work=[x+y for x,y in zip(work,allocation[selected])]
        finished.add(selected); steps.append((selected,before,need[selected],work.copy()))
    return len(finished)==n,steps,[i for i in range(n) if i not in finished],need


def trace_stats(trace):
    # strace -f -tt -T, with resumed calls counted once.
    rows={}
    pattern=re.compile(r"^\s*(?:\d+\s+)?\d{2}:\d{2}:\d{2}\.\d+\s+(?:<\.\.\.\s+(\w+)\s+resumed>|(\w+)\()")
    for line in trace.splitlines():
        if "<unfinished ...>" in line:continue
        m=pattern.match(line)
        if not m:continue
        name=m.group(1) or m.group(2)
        row=rows.setdefault(name,[0,0,0,0.0])
        row[0]+=1
        if re.search(r"\s=\s-1\s+[A-Z][A-Z0-9]+",line): row[1]+=1
        dur=re.search(r"<(\d+\.\d+)>\s*$",line)
        if dur:
            row[2]+=1; row[3]+=float(dur.group(1))*1000
    return sorted(((name,*v) for name,v in rows.items()),key=lambda x:(-x[4],-x[1],x[0]))
