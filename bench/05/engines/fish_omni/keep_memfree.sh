#!/usr/bin/env bash
# Hold MemFree up while a vLLM-Omni pipeline starts.
#
# Why this exists, measured on gx10-1 (bench/05/logs/fish-memfree-gmu0.16-tierA045.tsv):
# vLLM-Omni starts its stages SEQUENTIALLY. Stage 0 reads 8.5 GiB of safetensors,
# which the kernel keeps in the page cache; MemFree fell from 39.2 GiB at launch
# to 8.46 GiB by the time stage 1 forked (MemAvailable was still 19.85 GiB), and
# stage 1's CUDA context creation died with
#   torch.AcceleratorError: CUDA error: out of memory
# in torch.accelerator.get_memory_info(). Task 04's finding, one context later:
# CUDA's free figure on GB10 follows MemFree, not MemAvailable, so reclaimable
# page cache is not available to a new context.
#
# `echo 3 > /proc/sys/vm/drop_caches` needs root and this session has no sudo.
# posix_fadvise(POSIX_FADV_DONTNEED) on the checkpoint files does not, drops only
# those files' clean pages, and deletes nothing -- see drop_pagecache.py.
#
#   ./keep_memfree.sh 300 &     # reap every 5 s for 300 s, then exit
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DUR="${1:-300}"; EVERY="${EVERY:-5}"
end=$(( $(date +%s) + DUR ))
while [ "$(date +%s)" -lt "$end" ]; do
  python3 "$HERE/drop_pagecache.py" >/dev/null 2>&1 || true
  sleep "$EVERY"
done
