# v0.2 validation and limits

Validated locally in Linux:
- 11 unittest cases passed, including native C workloads, schedule algorithms, memory allocation, page replacement, Banker safety, parsing trace statistics, collector benchmark.
- PyQt6 offscreen smoke test: all nine pages opened; collector comparison ran five alternating trials per strategy. Host and process collection displayed separate measured latencies.
- Native C and WSL execution path are unchanged from v0.1, verified by the user on Windows/Ubuntu-22.04. ptrace is restricted in the development container, so actual trace on the user's laptop should be verified again.
- v0.2 Windows collector performance is not yet measured. Lower frequent host poll latency is expected due to independent process sampling, but the old and new collector scan duration cannot be directly compared as the old scanner also requested process state. The profiler compares direct vs batched calls for matching field sets.
- App CPU is normalized across logical cores. Process CPU uses sampled CPU-time deltas. Snapshot age is displayed. No arbitrary process control or raw Windows kernel calls.
- Memory and Banker modules are simulations; Banker identifies safe/unsafe resource states, not actual live deadlock.
- Supabase remains pending: local SQLite only, no telemetry leaves the machine.

## User-observed v0.1 results (Windows + WSL2, 64 KiB, medians of five untraced trials)
File I/O: 22.546826 ms vs 0.046989 ms; separate read/write traced calls 65554 vs 34.
Pipe IPC: 38.984659 ms vs 0.192177 ms; separate read/write traced calls 119801 vs 34.
Data-write attempts in both cases: 65536 vs 16. Extra traced print and read calls are not included in instrumented data-write counts. File tests measure cached writes, not durable storage; pipe tests include reader verification/completion. Zero reported strace time does not imply zero actual latency. Performance claims apply only to these small workloads.
