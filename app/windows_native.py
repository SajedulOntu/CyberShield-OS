"""Read-only Windows process collector using documented Win32 APIs.

Tool Help lists process metadata in one snapshot; a single limited-query handle
per visible PID is reused for process times and working set. Never requests
debug privilege, VM_READ, or process-control rights.
"""
import ctypes
from ctypes import wintypes
import os
import time
from types import SimpleNamespace

FILETIME_EPOCH = 116444736000000000
TH32CS_SNAPPROCESS = 0x00000002
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
ERROR_NO_MORE_FILES = 18
MAX_PATH = 260


def filetime_ticks(ft):
    return (int(ft.dwHighDateTime) << 32) | int(ft.dwLowDateTime)


def unix_time(ticks):
    return (ticks - FILETIME_EPOCH) / 10_000_000


if os.name == "nt":
    class PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD),
            ("cntUsage", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD),
            ("th32DefaultHeapID", ctypes.c_size_t),
            ("th32ModuleID", wintypes.DWORD),
            ("cntThreads", wintypes.DWORD),
            ("th32ParentProcessID", wintypes.DWORD),
            ("pcPriClassBase", wintypes.LONG),
            ("dwFlags", wintypes.DWORD),
            ("szExeFile", wintypes.WCHAR * MAX_PATH),
        ]

    class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
        _fields_ = [
            ("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
            ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
            ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t),
        ]

    def bind(dll, name, args, result):
        fn = getattr(dll, name)
        fn.argtypes = args
        fn.restype = result
        return fn

    def api():
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        return SimpleNamespace(
            snapshot=bind(k, "CreateToolhelp32Snapshot", [wintypes.DWORD, wintypes.DWORD], wintypes.HANDLE),
            first=bind(k, "Process32FirstW", [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)], wintypes.BOOL),
            next=bind(k, "Process32NextW", [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)], wintypes.BOOL),
            open=bind(k, "OpenProcess", [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD], wintypes.HANDLE),
            times=bind(k, "GetProcessTimes", [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4, wintypes.BOOL),
            memory=bind(k, "K32GetProcessMemoryInfo", [wintypes.HANDLE, ctypes.POINTER(PROCESS_MEMORY_COUNTERS), wintypes.DWORD], wintypes.BOOL),
            close=bind(k, "CloseHandle", [wintypes.HANDLE], wintypes.BOOL),
        )


def native_records():
    if os.name != "nt":
        raise OSError("Native Windows snapshot requires Windows")
    a=api()
    invalid = ctypes.c_void_p(-1).value
    handle=a.snapshot(TH32CS_SNAPPROCESS,0)
    if handle is None or handle == invalid:
        raise ctypes.WinError(ctypes.get_last_error())
    snapshot_wall=time.time()
    rows=[]
    try:
        entry=PROCESSENTRY32W()
        entry.dwSize=ctypes.sizeof(entry)
        ok=a.first(handle,ctypes.byref(entry))
        if not ok:
            raise ctypes.WinError(ctypes.get_last_error())
        while ok:
            rows.append(dict(pid=int(entry.th32ProcessID),ppid=int(entry.th32ParentProcessID),
                name=str(entry.szExeFile) or None,num_threads=int(entry.cntThreads),
                create_time=None,cpu_times=None,memory_info=None))
            ok=a.next(handle,ctypes.byref(entry))
        code=ctypes.get_last_error()
        if code != ERROR_NO_MORE_FILES:
            raise ctypes.WinError(code)
    finally:
        a.close(handle)

    for row in rows:
        pid=row["pid"]
        proc=a.open(PROCESS_QUERY_LIMITED_INFORMATION,False,pid) if pid else None
        if proc:
            try:
                start,end,kernel,user=(wintypes.FILETIME() for _ in range(4))
                if a.times(proc,ctypes.byref(start),ctypes.byref(end),ctypes.byref(kernel),ctypes.byref(user)):
                    ticks=filetime_ticks(start)
                    created=unix_time(ticks)
                    # Avoid associating a newly recycled PID's CPU counters with an earlier snapshot.
                    if ticks>FILETIME_EPOCH and created<=snapshot_wall:
                        row["create_time"]=created
                        row["cpu_times"]=SimpleNamespace(user=filetime_ticks(user)/10_000_000,
                                                       system=filetime_ticks(kernel)/10_000_000)
                        mem=PROCESS_MEMORY_COUNTERS()
                        mem.cb=ctypes.sizeof(mem)
                        if a.memory(proc,ctypes.byref(mem),mem.cb):
                            row["memory_info"]=SimpleNamespace(rss=int(mem.WorkingSetSize))
            finally:
                a.close(proc)
        row["t"]=time.perf_counter()
    own=next((r for r in rows if r["pid"]==os.getpid()),None)
    if not own or own["cpu_times"] is None or own["memory_info"] is None:
        raise OSError("Native snapshot could not read its own process metrics; using psutil fallback")
    return rows
