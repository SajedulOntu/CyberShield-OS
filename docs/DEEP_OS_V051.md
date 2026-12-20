# CyberShield OS v0.5.1 — Deep OS engineering

This release builds directly on the verified v0.5 application. It does not include the separate v0.6 adaptive governor. Keep both project versions and local SQLite records. Windows host monitoring, Linux WSL2 experiments, local storage, authentication and cloud archive remain available.

## 1. Controlled process lifecycle experiment
In System call analyzer, select Controlled process lifecycle. The C parent owns the child and uses a ready-pipe handshake, sends SIGSTOP, waits for WUNTRACED, sends SIGCONT, waits for WCONTINUED, then releases the child via a pipe. waitid(P_PID, WEXITED|WNOWAIT) observes termination without reaping. Reading /proc/<pid>/stat captures actual state including T (stopped) and Z (zombie); the exact ready/continued observation may be R or S because of scheduling. wait4 then reaps the child and reports child CPU, peak RSS, context switches and minor page faults. The waitid and wait4 observations are distinct. All experiment PIDs are owned by the app; no external process is stopped or killed. If an error occurs, the controlled unreaped child is cleaned up.

Program output and strace are separate executions, and PIDs will normally differ. In Trace analytics > Process lifecycle, the native observations are in a separate table from kernel trace-derived events. Do not match PIDs across the two runs. Tracing can perturb process states and event timing.

## 2. Kernel resource enforcement
Select Kernel resource limit / RLIMIT_FSIZE. A forked child sets its own file-size limit to 8192 bytes, writes two 4096-byte blocks to an unlinked temporary file and attempts a third write. SIGXFSZ is ignored by that child solely so it can check the expected EFBIG error. fstat verifies file size remains 8192 bytes; the parent reaps the child. This is actual kernel enforcement, not malware detection and not a change to any host setting. A successful test adds a local Resource policy test event.

## 3. Full native syscall analytics
The demo runner captures full strace output with task IDs, timestamps and reported durations. The parser correlates unfinished/resumed calls by task ID and name and counts emitted call records once. An unmatched start or resume is labeled, not invented. Category summaries group process/lifecycle, memory, file I/O, IPC, synchronization, timing/signals, resources/identity and Other. The time-ordered timeline is filterable by category, syscall/PID or result. Lifecycle labels use only observable return/exit evidence; wait status alone does not establish reaping (WNOWAIT or stopped/continued events are possible). Kernel errors such as ENOENT during loader probing and EFBIG in the limit experiment may be expected, not security verdicts. Durations are elapsed syscall times reported by strace; sums overlap across tasks and are not CPU time. If tracing fails or ptrace is unavailable, display missing trace data rather than making up counts.

## 4. I/O research lab
Controlled C experiments sweep six write-buffer sizes: 1, 64, 256, 1024, 4096, 16384 bytes. Choose cached file writes or parent-to-child pipe transfer, payload 16/64/256 KiB, five or nine trials per chunk. Each trial uses identical deterministic nonuniform data, verified byte-for-byte including final length. Cycle strategy order to reduce run-order bias. File verification occurs outside the timed interval; cached writes are not persistent storage throughput. Pipe timing measures writing through reader EOF verification/child reaping. Child resource usage may include its small pre-timing startup interval; CPU can exceed wall time because parent and child run concurrently. Instrumented write attempts include retries/short writes; these are not all syscalls.

Display per-buffer median elapsed, inclusive quartile range, sample standard deviation, mean/min/max (JSON/CSV/report), CPU user and kernel time, MiB/s, voluntary/involuntary context switches, minor/major faults, short writes and attempted write calls. Throughput median is the median of per-trial throughput. Log-scale chart visualizes median and IQR; no inference of statistical significance. Fastest observed median is an exploratory selection, and candidate is the smallest tested buffer within 10% of it. This threshold is a design choice, not a universal optimum. Repeat under different payloads, hardware and background activity.

Separate full strace summaries are preselected at 1-byte and 4096-byte buffers; they include runtime/setup/verification calls and use fresh runs, not timing trials. Traced call counts may differ from instrumented counts and errors can be expected. Trace timeout or missing ptrace is clearly indicated. JSON export includes raw trials and raw trace, CSV export includes numeric distribution and kernel measurements, Markdown export generates a measured performance study report with qualifications.

Full untraced examples from the development environment, 64 KiB, 5 trials:
| Buffer | File median ms | Pipe median ms | Write attempts (both) |
|---:|---:|---:|---:|
| 1 | 19.794 | 51.745 | 65536 |
| 64 | 0.287 | 0.528 | 1024 |
| 256 | 0.072 | 0.578 | 256 |
| 1024 | 0.036 | 0.476 | 64 |
| 4096 | 0.024 | 0.398 | 16 |
| 16384 | 0.019 | 0.473 | 4 |

These are development runs, not your laptop measurements or guaranteed values. The candidate differs by mode, and some IQR values are large relative to the median. The device and scheduling environment affect the result.

## 5. Existing labs and simulations
All six original native optimization benchmarks retain their prior fixed workload semantics. Their new Trial statistics tab gives per-strategy descriptive elapsed and CPU distributions and API attempts (median, mean, min, max, IQR, sample SD). The memory page replacement simulator adds a single-reference stepper to examine each frame state and eviction. CPU scheduling, allocation and Banker's safety remain educational simulations, not replacements for real host policies.

## 6. Storage and migration
Local research records live in the shared SQLite database. Export can be done offline. To synchronize I/O research summaries to an existing v0.5 Supabase project, run supabase/migrate_v051.sql in SQL Editor once. This replaces only the allowed-kind CHECK constraint, retains existing rows and RLS, and also allows the known governor kind for future integration. If later using the original standalone v0.6 archive after this migration, do not run its older migrate_v06.sql (which lacks io_study); v0.5.1 already permits governor. The v0.6 GUI does not yet display new v0.5.1 research records in its local cloud list; branches need future integration. Numeric summaries only are queued; no raw traces, raw event messages, process inventories or paths are uploaded.

## 7. Validation and limitations
Development: 35 tests ran, 34 passed, one Windows-specific collector test skipped. New native C demonstrations and both research modes compiled with strict warnings; the trace parser and summaries were tested using labeled synthetic strace-format fixtures, not claimed as actual trace output. Tests verify lifecycle, kernel-enforced file limit, data-integrity checks, configuration parsing, statistics, privacy sanitization and CSV/Markdown export. Real untraced timing runs were performed with the native study runner, including all 54 trials of the maximum pipe configuration (256 KiB, nine trials per buffer). UBSan runs of the new lifecycle/resource-limit demos and maximum-sized file/pipe transfers also completed without sanitizer errors. This environment lacks PyQt6 and restricts ptrace; the actual GUI and full kernel traces must be verified on the target laptop. Optional SQL migration has not been executed against your live cloud project. No credentials or user-specific data are bundled.
