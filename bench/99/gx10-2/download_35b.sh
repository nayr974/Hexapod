#!/bin/sh
# Task 99 F.2: fetch the second candidate, Qwen3.6-35B-A3B, to the HF cache.
# DOWNLOAD ONLY. This never loads the model: F.2's first LOAD waits for the
# announced outage of Part G, and nothing here touches the GPU.
#
# WHICH CHECKPOINT, and why this one of the three F.1 read:
#   unsloth/Qwen3.6-35B-A3B-NVFP4 @ 739af1e7aac3, 26.5 GB over 19 files,
#   6 safetensors shards, largest 5.0 GB, quant_method compressed-tensors.
#
#   - compressed-tensors is the loader G.3 read and verified: neither its
#     linear nor its MoE NVFP4 path dequantises to BF16, weights stay packed.
#     nvidia's copy is quant_method modelopt -- a different loader whose
#     transient nobody here has measured. After 16:41Z the verified path wins.
#   - largest shard 5.0 GB against nvidia's single 10.0 GB shard. The working
#     set is workers x largest file, so nvidia's shape costs twice as much
#     per worker, and CLAUDE.md records that a stopped hf download does not
#     resume: every stop costs the in-flight bytes twice.
#   - Qwen's FP8 copy is 37.5 GB and is not NVFP4; it is the fallback if the
#     compressed-tensors path turns out not to serve this architecture.
#
# WORKER COUNT CHOSEN FOR THE DISK, not the link: 4 workers x 5.0 GB = 20 GB
# working set, + 26.5 GB final = 46.5 GB. Against 255.7 GB free that clears
# F.2's 100 GB margin with ~109 GB to spare. 8 workers would also clear it,
# but the margin is the point and the link is not the bottleneck here.
#
# STOPPED RATHER THAN RESUMED if room runs short (F.2), because a restart
# opens a new temp file per shard and abandons the old one.
set -eu
REPO=unsloth/Qwen3.6-35B-A3B-NVFP4
REV=739af1e7aac3
LOG=$HOME/.local/state/hexapod/log/99-download-35b.log
mkdir -p "$(dirname "$LOG")"
{
  echo "=== $(date -u +%Y-%m-%dT%H:%M:%SZ) F.2 download START"
  echo "    repo $REPO  revision $REV  workers 4"
  df -B1 /home/ryan | tail -1 | awk '{printf "    df BEFORE: free %.1f GB (%.1f GiB) used %d%%\n",$4/1e9,$4/2^30,100*$3/($3+$4)}'
} >> "$LOG"
PATH=/home/ryan/venvs/vllm/bin:/usr/local/bin:/usr/bin:/bin
export PATH
set +e
hf download "$REPO" --revision "$REV" --max-workers 4 >> "$LOG" 2>&1
rc=$?
set -e
{
  echo "=== $(date -u +%Y-%m-%dT%H:%M:%SZ) F.2 download EXIT rc=$rc"
  df -B1 /home/ryan | tail -1 | awk '{printf "    df AFTER:  free %.1f GB (%.1f GiB) used %d%%\n",$4/1e9,$4/2^30,100*$3/($3+$4)}'
} >> "$LOG"
exit $rc
