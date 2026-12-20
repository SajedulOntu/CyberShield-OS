# v0.4 validation and benchmark methodology

## Workloads
| Experiment | Equivalent workload | Instrumented metric |
|---|---|---|
| File batching | 65,536 bytes, cached writes | Write attempts: 65,536 vs 16 |
| Pipe batching | 65,536 bytes, verified reader | Parent data write attempts: 65,536 vs 16 |
| Memory-mapped file scan | 1 MiB cached file with verified checksum; setup excluded | 256 read calls vs 2 map/unmap operations |
| Blocking synchronization | 40 ms release delay, verified synchronization | Worker wait API calls: 0 vs 1. Compare CPU time instead of call reduction. |
| Worker reuse | 32 deterministic verified tasks | Fork attempts: 32 vs 1 |
| Shared-memory IPC | 16 acknowledged 64 KiB messages, verified bytes | Parent data write attempts: 256 vs 0. Other system calls remain. |

All measured strategies run five alternating untraced trials. CPU time combines process and reaped child usage. Compilation, shell launch and strace are not part of the measured times. Measurement scope is identical for each pair. Traced summaries are separate because tracing perturbs performance; counts include runtime/loader/instrumentation calls within each trace scope. The original two experiments trace read/write only; added experiments use full syscall summaries. POSIX wrapper operations may map to different Linux syscall names (e.g. fork to clone). Memory access/page faults are not directly counted by strace. File timings are cached I/O, not durable disk throughput.

## Development validation
GCC strict warning build succeeded. The unittest suite reported 19 passes and 1 skip (Windows-only native process collector test). Offscreen PyQt integration smoke-tested six benchmark selections, results rendering and persistence. The development sandbox restricts ptrace: actual new strace output needs verification on the user's Ubuntu WSL2 machine. The GUI reports unavailable traces rather than manufacturing results.

Example development-machine medians (not results from the user's laptop):
| Experiment | Baseline elapsed ms | Optimized elapsed ms | Baseline CPU ms | Optimized CPU ms |
|---|---:|---:|---:|---:|
| File | 8.001 | 0.017 | 8.005 | 0.021 |
| Pipe | 16.066 | 0.105 | 28.528 | 0.140 |
| mmap | 0.395 | 0.152 | 0.402 | 0.157 |
| Blocking | 40.361 | 40.318 | 37.785 | 0.230 |
| Worker reuse | 5.691 | 0.278 | 5.930 | 0.345 |
| Shared memory | 0.908 | 0.772 | 0.940 | 0.719 |

These are experimental observations, not promised speeds. The v0.3 Win32 collector remains unchanged; incomplete records are possible because of access permissions and field availability, so compare coverage as well as timing. Native Windows APIs are not presented as Linux syscall traces. Security events are heuristic resource alerts. Supabase integration remains pending; local SQLite only.
