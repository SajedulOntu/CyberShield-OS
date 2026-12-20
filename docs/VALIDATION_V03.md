# Version 0.3 — Native collector candidate

Motivation: user's v0.2 test showed median direct 6175.956 ms vs batched 5634.384 ms (~1.10x); direct visible counts 305–307, batched 306–308. Strong variability; benchmark overlapped background sampling. This is not definitive evidence of a general speedup.

## Changes
- Win32 Tool Help snapshot enumeration with process name, PID, parent PID and thread count; one restricted query handle for process CPU times and resident working set. Does not use raw, undocumented kernel syscall numbers, debug privileges, VM_READ or termination rights.
- CPU deltas computed from identity and cumulative CPU times. Protected processes can have missing metrics; those stay unavailable. Fallback to batched psutil if native collection fails its self-check.
- Host elapsed times and process elapsed times use perf_counter; snapshot age uses monotonic.
- Benchmark serializes all process scans with a lock and rotates order; 5 trials for direct, batched and native on Windows. Reports complete-field coverage as well as visible process count. Linux only runs direct and batched.
- Each native C or collector benchmark is stored locally as structured JSON in SQLite and exportable with a Save dialog. No cloud upload. Never exports raw process names in benchmarks.

## API sources
Microsoft Learn:
- https://learn.microsoft.com/windows/win32/api/tlhelp32/nf-tlhelp32-createtoolhelp32snapshot
- https://learn.microsoft.com/windows/win32/api/tlhelp32/ns-tlhelp32-processentry32w
- https://learn.microsoft.com/windows/win32/api/processthreadsapi/nf-processthreadsapi-getprocesstimes
- https://learn.microsoft.com/windows/win32/api/psapi/nf-psapi-getprocessmemoryinfo

Windows Win32 API implementation has not been executed in the Linux development environment. The Windows-specific test is intentionally skipped there. Test on the laptop before claiming any native speedup. The Linux C workloads and WSL command path are unchanged. Supabase remains unconfigured.
