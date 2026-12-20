# CyberShield OS 
System call–driven process monitoring and resource optimization platform. An Operating Systems course project, not an operating system kernel or antivirus.


## UI edition

A visual upgrade of v0.5.1, not the separate v0.6 governor branch. It retains the same native C experiments, benchmark methodology, security policies, local SQLite database and authenticated Supabase integration.

- New original shield identity, icon-based navigation, readable page hierarchy, and clear host status.
- Dashboard with 60-sample CPU history, resource meters, top consumers and collector status; all values come from live telemetry.
- Consistent teal actions, baseline/optimized comparison colors, table formatting, improved disabled states and readable trace output.
- Scrollable navigation and independently scrollable pages at smaller window sizes.
- No new dependencies and no database migration for this visual upgrade. If you have already used v0.5.1, retain any installed v0.5.1 cloud migration. If upgrading directly from v0.5, the optional v0.5.1 migration is still only required to upload the new I/O study record kind.

Install in a **new folder**, not over your working copy. Local records are shared through the existing app data location; sign in again on Cloud sync when needed.

## Windows + Ubuntu WSL2 setup
You already have Ubuntu-22.04 registered in WSL2. No VirtualBox needed.
1. Extract this archive. Open the CyberShield-OS folder (the one containing requirements.txt) in VS Code.
2. Open a PowerShell terminal in that folder.
3. Create an isolated Python environment and install dependencies:
   ```powershell
   py -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```
   If the Python launcher is missing, replace `py` with `python`.
4. Launch the Windows GUI:
   ```powershell
   .\.venv\Scripts\python.exe -m app.main
   ```
   No activation or execution-policy changes are required for these commands.
5. In a separate PowerShell terminal verify the Linux tools:
   ```powershell
   wsl -d Ubuntu-22.04 --exec bash -lc 'gcc --version; strace --version'
   ```
   If either is missing:
   ```powershell
   wsl -d Ubuntu-22.04
   ```
   Then inside Ubuntu:
   ```bash
   sudo apt update
   sudo apt install -y build-essential strace
   exit
   ```
   If you forgot the password for your own Ubuntu user, use your Windows PowerShell:
   ```powershell
   wsl -d Ubuntu-22.04 -u root
   ```
   Inside Ubuntu run `passwd clash`, set a new password, then `exit`. Do not share the password.
6. Return to CyberShield's System Call Analyzer, select the process experiment and press Run.
   Open Kernel trace / durations to view real trace output. Run the six optimization benchmarks.

A different WSL distribution can be selected by setting `$env:CYBERSHIELD_WSL_DISTRO = "Ubuntu"` before launching.

## Architecture
- app/main.py: PyQt6 entry point
- app/window.py: eleven functional pages, custom charts and asynchronous native lab runner
- app/theme.py: visual design system
- app/monitor.py: independent fast host polling and rate-capped process collection
- app/core.py: WSL invocation, benchmark parser, scheduling algorithm, SQLite event storage
- native/lab.c: bounded C demonstrations and benchmarks
- native/run_lab.sh: build, execute and trace inside a temporary Linux directory
- tests/test_core.py: unit and native integration tests

## Demo sequence
1. Overview: CPU, RAM, current drive, process count and collector sampling duration.
2. Process explorer: sort/filter PID and parent PID relationships, normalized CPU, RSS, threads and state. Read-only by design.
3. System call analyzer: fork/execve/waitpid, file descriptors, mmap, pipe, semaphore and thread demonstrations. strace records actual Linux kernel calls, which may have different names than library wrappers. Some uncontended synchronization is handled in user space.
4. Optimization: run file batching and pipe batching. The same 65,536 bytes are transferred using explicit writes of 1 byte vs 4,096 bytes; data is verified. Five alternating untraced trials per variant, median elapsed time, instrumented write attempts and a separate traced read/write summary. File benchmark measures cached writes (not disk durability); pipe benchmark includes waiting for the reader to verify data. Compilation/startup excluded from measured timing.
5. CPU scheduling: FCFS, nonpreemptive SJF/priority and Round Robin visualized with user-defined workloads. This is simulation, not a replacement for Windows scheduling.
6. Memory management: First Fit, Best Fit, Worst Fit; FIFO, LRU, Optimal page replacement.
7. Deadlock safety: Banker's safety algorithm, explicit need matrix and safe sequence. Unsafe does not prove actual deadlock.
8. Collector profiling: independent host poll and process scan timing, process snapshot age, application CPU/RSS, 5 alternating direct vs batched trials for identical requested fields.
9. Security events: three consecutive high total-capacity CPU samples from one process trigger a resource warning; these are not malware verdicts. Event logs stored locally in SQLite (Windows: %LOCALAPPDATA%\CyberShieldOS\events.db).

## Tests
From project root:
```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```
Native tests require WSL GCC. Trace tab will report unavailability if strace is missing or ptrace restricted; no traces are fabricated. Review docs/VALIDATION.md.

## Next milestones
- Validate Windows + WSL2 path translation and actual traces on your laptop.
- Add richer process tree and broaden platform-specific validation.
- Validate the optional Supabase cloud archive on the target account; no telemetry uploads by default.

## Upgrading from v0.1
Extract v0.3 into a new folder such as C:\Projects\CyberShield-OS-v0.3. Do not overwrite v0.1. Run the same Python venv and install commands in the new project folder. Local event database is shared; no cloud upload. The native C source and WSL invocation remain unchanged from the verified v0.1. The new collector intentionally omits expensive process state queries, keeps query durations separate, and only refreshes the process list when a new scan arrives. CPU utilization derives from process CPU-time deltas and is unavailable until at least two samples of a process.

## v0.3 native process collector and structured benchmark records
Windows uses the read-only Win32 snapshot collector by default, switching to psutil if the backend raises an error. If necessary, force the prior collector with PowerShell: `$env:CYBERSHIELD_COLLECTOR = "psutil"` before launching. Collector profiling compares direct, batched, and native queries using the same requested fields where available; review complete/visible counts alongside latency. The native API path is not a direct Linux syscall and requires laptop validation. The native C labs still trace Linux kernel calls in WSL2. Export benchmark JSON using the button on either profiling/optimization page; structured results persist in the same local SQLite database. See docs/VALIDATION_V03.md.

## v0.4 native Linux system-call optimization lab
The Optimization Lab now includes six experiments. The four new ones use real native C workloads under Ubuntu WSL2:
- Memory-mapped file scan: identical 1 MiB cached file, buffered 4 KiB reads versus mmap/munmap; checksums verified.
- Blocking synchronization: atomic spin versus a POSIX semaphore, same 40 ms release delay; compare CPU time rather than assuming a wall-time gain.
- Worker reuse: one fork per task versus one persistent worker process for 32 verified tasks.
- Shared-memory IPC: 16 acknowledged 64 KiB messages, pipe data writes versus anonymous MAP_SHARED memory and process-shared semaphores, verifying received data.

Five alternating untraced trials per strategy report medians for elapsed time and CPU time (process plus reaped children). Each experiment also has an independent strace summary. The Syscall comparison tab lists observed kernel-call counts when the trace is available; raw instrumented operation counts are not necessarily total system calls. New experiments trace all system calls, while original file and pipe experiments trace read/write only. JSON export and local SQLite history retain the results. See docs/VALIDATION_V04.md for limitations and validation.

Upgrade by extracting v0.4 into a separate directory, e.g. C:\Projects\CyberShield-OS-v0.4, and follow the same setup commands.

## v0.5 — Optional authenticated cloud archive

The native WSL2 labs are unchanged. Cloud Sync is a new desktop page and does not affect offline monitoring, experiments or local SQLite storage. See docs/CLOUD_SETUP.md for the exact setup and smoke test.

- Explicitly choose records to place in a durable SQLite outbox, scoped to project and authenticated user. Only sanitized numeric benchmark summaries (including traced aggregate counts if available), or optional category-count snapshots, are queued.
- Select Sync queued records for a nonblocking transfer of up to 20 records; optionally enable the 30-second retry timer. A successful request acknowledges local outbox state. Stable IDs plus append-only conflict-ignore inserts make retries idempotent.
- Supabase Auth uses a confirmed email/password user and the project's publishable key. Session tokens are in memory only. Disconnect clears the local session; it does not revoke the token server-side.
- Supabase Postgres row-level security permits authenticated users to insert and read only their own records. The user must run supabase/schema.sql and create a confirmed auth user first. No service-role key, direct database password or privileged connection is required.
- Cloud archive is one-way upload plus a read-only list, not two-way replication or a recovery backup. Local benchmark history remains unchanged and visible to any user with access to the laptop's local database. Credentials are not included in the ZIP.

## v0.5.1 — Deep OS engineering edition
Built from verified v0.5, independently of the optional v0.6 adaptive governor. See docs/DEEP_OS_V051.md for scope and methodology.

- System call analyzer includes a controlled child lifecycle (fork, SIGSTOP/SIGCONT, waitid WNOWAIT, zombie observation via procfs, wait4), plus verified child-only file-size resource limit enforcement (RLIMIT_FSIZE/EFBIG).
- Full native demo traces with category analysis, per-task timeline, evidence-based lifecycle view and duration summaries.
- I/O research lab evaluates six buffer sizes, two modes, three payload sizes and five or nine rotated trials; chart includes median and IQR, kernel profiling, raw measurements, separate full trace comparison and JSON/CSV/Markdown report export. Results are stored locally.
- Original optimization lab adds descriptive trial statistics; memory page replacement adds a reference stepper.
- Optional cloud migration: run supabase/migrate_v051.sql only to upload new I/O research records. It preserves existing rows and RLS and allows the planned governor record kind as well. No need to recreate your project.



## 🎬 Project Demonstration

[![Watch Demo](https://img.shields.io/badge/Watch-Project_Demonstration-E53935?style=for-the-badge&logo=youtube&logoColor=white)](https://drive.google.com/file/d/1zuu6lnZjY8Lu5f8xEk1ug6k6-pBbtzry/view?usp=sharing)

Demonstration Highlights

- Real-time Windows resource monitoring
- Native Linux system call analysis using C and strace
- System call and performance optimization
- Process management and inter-process communication
- CPU scheduling, memory management and deadlock avoidance
- SQLite and Supabase cloud synchronization
