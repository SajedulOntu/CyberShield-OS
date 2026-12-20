"""Structured strace analysis. Evidence only: no fabricated timestamps or kernel activity."""
import re
import statistics

CATEGORIES={
    "Process / lifecycle":set("fork vfork clone clone3 execve execveat wait4 waitid exit exit_group getpid getppid kill tgkill tkill set_tid_address".split()),
    "Memory":set("mmap mmap2 munmap mprotect mremap madvise brk msync mincore mlock munlock".split()),
    "File I/O":set("read write pread64 pwrite64 readv writev open openat openat2 close lseek fstat stat statx newfstatat ftruncate truncate unlink unlinkat access faccessat faccessat2 readlink readlinkat fsync fdatasync getdents64 statfs fcntl ioctl".split()),
    "IPC":set("pipe pipe2 socket socketpair sendto recvfrom sendmsg recvmsg connect bind listen accept accept4 shmget shmat shmdt shmctl msgget msgsnd msgrcv msgctl".split()),
    "Synchronization":set("futex futex_waitv set_robust_list get_robust_list semop semtimedop semget semctl epoll_create1 epoll_ctl epoll_wait epoll_pwait poll ppoll select pselect6 eventfd2".split()),
    "Timing / signals":set("nanosleep clock_nanosleep clock_gettime timerfd_create timerfd_settime rt_sigaction rt_sigprocmask rt_sigreturn sigaltstack alarm".split()),
    "Resources / identity":set("getrusage getrlimit setrlimit prlimit64 sched_getaffinity sched_setaffinity getuid geteuid getgid getegid getrandom uname arch_prctl rseq".split())
}
CATEGORY_ORDER=tuple(CATEGORIES)+("Other",)
def category(name):
    return next((c for c,items in CATEGORIES.items() if name in items),"Other")

LINE=re.compile(r"^\s*(?:(?:\[pid\s+(\d+)\]|(\d+))\s+)?(\d\d):(\d\d):(\d\d)\.(\d+)\s+(.*)$")
CALL=re.compile(r"^(\w+)\(")
RESUME=re.compile(r"^<\.\.\.\s+(\w+)\s+resumed>(.*)$")
DURATION=re.compile(r"\s<(\d+(?:\.\d+)?)>\s*$")
EXIT=re.compile(r"^\+\+\+ (exited with \d+|killed by \w+).*\+\+\+")
ERROR=re.compile(r"^-1\s+([A-Z][A-Z0-9_]+)\b")

def parse_trace(text):
    """Correlate unfinished/resumed calls by trace task ID and syscall name."""
    pending={};calls=[];lifecycle=[];first=None;prev=None;offset=0;orphans=0
    for line in text.splitlines():
        m=LINE.match(line)
        if not m:continue
        pid=m[1] or m[2] or "?"
        clock=float(m[5]+"."+m[6])+int(m[4])*60+int(m[3])*3600
        # The controlled traces are short. Only a >12h reversal is midnight wrap.
        if prev is not None and clock<prev-43200:offset+=86400
        prev=clock;t=clock+offset
        if first is None:first=t
        body=m[7];exit_match=EXIT.match(body)
        if exit_match:
            lifecycle.append({"t_ms":(t-first)*1000,"pid":pid,"event":"Exit observed","detail":exit_match[1]})
            continue
        resume=RESUME.match(body);start=t;original=body;paired=False;missing=False
        if resume:
            name=resume[1]
            if (pid,name) in pending:
                start,original=pending.pop((pid,name));paired=True
                original=original.replace("<unfinished ...>","")+resume[2]
            else:
                orphans+=1;missing=True
        else:
            ordinary=CALL.match(body)
            if not ordinary:continue
            name=ordinary[1]
            if body.endswith("<unfinished ...>"):
                if (pid,name) in pending:orphans+=1
                pending[(pid,name)]=(t,body);continue
        dm=DURATION.search(body);duration=float(dm[1])*1000 if dm else None
        source=body[:dm.start()] if dm else body
        result=source.rsplit(" = ",1)[-1] if " = " in source else None
        # Do not treat unknown/unfinished results as successful.
        if result is None:continue
        result=result.strip()
        em=ERROR.match(result);err=em[1] if em else None
        row={"pid":pid,"name":name,"category":category(name),"t_ms":(start-first)*1000,
             "duration_ms":duration,"result":result,"errno":err,"paired":paired,"missing_start":missing}
        calls.append(row)
        if err:continue
        if name in ("fork","vfork","clone","clone3") and re.match(r"^[1-9]\d*\b",result):
            child=result.split()[0]
            lifecycle.append({"t_ms":row["t_ms"],"pid":pid,"event":"Thread created" if "CLONE_THREAD" in original else "Child task created","detail":"Returned TID/PID "+child})
        elif name in ("execve","execveat") and result=="0":
            lifecycle.append({"t_ms":row["t_ms"],"pid":pid,"event":"Image replaced","detail":"Successful exec"})
        elif name=="wait4" and re.match(r"^[1-9]\d*\b",result):
            lifecycle.append({"t_ms":(t-first)*1000,"pid":pid,"event":"Wait event returned","detail":"Child PID "+result.split()[0]})
        elif name=="waitid" and result=="0":
            lifecycle.append({"t_ms":(t-first)*1000,"pid":pid,"event":"Wait status observed","detail":"WNOWAIT (not reaped)" if "WNOWAIT" in original else "Successful waitid"})
        elif name in ("kill","tgkill","tkill") and result=="0":
            lifecycle.append({"t_ms":row["t_ms"],"pid":pid,"event":"Signal request successful","detail":"Delivery/state change not inferred"})
    calls.sort(key=lambda r:r["t_ms"]);lifecycle.sort(key=lambda r:r["t_ms"])
    return {"calls":calls,"lifecycle":lifecycle,"pending":len(pending),"orphaned":orphans}

def summarize(rows,key="name"):
    groups={}
    for r in rows:groups.setdefault(r[key],[]).append(r)
    result=[]
    for name,group in groups.items():
        ds=[r["duration_ms"] for r in group if r["duration_ms"] is not None]
        result.append({"name":name,"calls":len(group),"errors":sum(bool(r["errno"]) for r in group),
            "timed":len(ds),"total_ms":sum(ds),"median_ms":statistics.median(ds) if ds else None,
            "max_ms":max(ds) if ds else None})
    return sorted(result,key=lambda r:(-r["calls"],r["name"]))

def lifecycle_observations(output):
    rows=[]
    for line in output.splitlines():
        m=re.fullmatch(r"STATE (\d+) ([A-Za-z?\-]) (.+)",line)
        if m:rows.append((m[1],m[2],m[3]))
    return rows
