#!/usr/bin/env bash
set -euo pipefail
base="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
mode="${1:-}"; bytes="${2:-}"; trials="${3:-}"
case "$mode" in file|pipe) ;; *) exit 2;; esac
case "$bytes" in 16384|65536|262144) ;; *) exit 2;; esac
case "$trials" in 5|9) ;; *) exit 2;; esac
tmp="$(mktemp -d /tmp/cybershield-study.XXXXXX)"
trap 'rm -rf -- "$tmp"' EXIT
gcc -std=c11 -O2 -Wall -Wextra -Werror "$base/io_study.c" -o "$tmp/study"
chunks=(1 64 256 1024 4096 16384)
echo '===OUTPUT==='
for ((i=0;i<trials;i++)); do
  for ((j=0;j<6;j++)); do
    chunk="${chunks[$(((i+j)%6))]}"
    timeout --kill-after=2s 8s "$tmp/study" "$mode" "$bytes" "$chunk"
  done
done
echo '===TRACE==='
if command -v strace >/dev/null 2>&1; then
  for chunk in 1 4096; do
    echo "=== $chunk : separate full syscall summary ==="
    if timeout --kill-after=2s 25s strace -f -c -o "$tmp/$chunk.summary" "$tmp/study" "$mode" "$bytes" "$chunk" >/dev/null 2>"$tmp/$chunk.error"; then
      cat "$tmp/$chunk.summary"
    else
      printf 'Trace unavailable: '; cat "$tmp/$chunk.error"
    fi
  done
else
  echo 'Trace unavailable: install strace.'
fi
