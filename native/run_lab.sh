#!/usr/bin/env bash
set -euo pipefail
base="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
tmp="$(mktemp -d /tmp/cybershield-lab.XXXXXX)"
trap 'rm -rf -- "$tmp"' EXIT
gcc -std=c11 -O2 -Wall -Wextra -Werror -pthread "$base/lab.c" -o "$tmp/lab"
case "${1:-}" in
 demo)
   case "${2:-}" in process|file|memory|pipe|sync|lifecycle|limit) ;; *) exit 2 ;; esac
   printf '%s\n' '===OUTPUT==='
   timeout --kill-after=2s 20s "$tmp/lab" "$2"
   printf '%s\n' '===TRACE==='
   if command -v strace >/dev/null 2>&1; then
     if timeout --kill-after=2s 20s strace -f -tt -T -s 80 -o "$tmp/trace" "$tmp/lab" "$2" >/dev/null 2>"$tmp/error"; then
       cat "$tmp/trace"
     else
       printf 'Trace unavailable: '; cat "$tmp/error"
     fi
   else
     echo 'Trace unavailable: install strace.'
   fi
   ;;
 bench)
   case "${2:-}" in
     file|pipe) variants=(byte block); filter=(-e trace=read,write); scope="read/write only" ;;
     mmap|sync|workers|shared) variants=(baseline optimized); filter=(); scope="all syscalls" ;;
     *) exit 2 ;;
   esac
   printf '%s\n' '===OUTPUT==='
   # Alternate the order to reduce first-run effects. Measure without a tracer.
   for i in 1 2 3 4 5; do
     if (( i % 2 )); then order=("${variants[0]}" "${variants[1]}"); else order=("${variants[1]}" "${variants[0]}"); fi
     for kind in "${order[@]}"; do
       printf '%s ' "$kind"; timeout --kill-after=2s 20s "$tmp/lab" "$2-$kind"
     done
   done
   printf '%s\n' '===TRACE==='
   if command -v strace >/dev/null 2>&1; then
     for kind in "${variants[@]}"; do
       echo "=== $kind : separate traced run ($scope) ==="
       if timeout --kill-after=2s 20s strace -f -c "${filter[@]}" -o "$tmp/summary" "$tmp/lab" "$2-$kind" >/dev/null 2>"$tmp/error"; then
         cat "$tmp/summary"
       else
         printf 'Trace unavailable: '; cat "$tmp/error"
       fi
     done
   else
     echo 'Trace unavailable: install strace.'
   fi
   ;;
 *) echo 'Use demo or bench' >&2; exit 2 ;;
esac
