#!/usr/bin/env bash
# merge_segments.sh <window-dir>
#
# Window 2 was extended twice while it was running, and a live logger's end time
# cannot be changed -- so each extension is a fresh pair of samplers writing to a
# subdirectory. This folds the segments into one window.
#
#   11:55Z-13:20Z  the original pair
#   13:20Z-13:40Z  extension-1320Z
#   13:40Z-13:55Z  extension-1340Z
#
# The 1 Hz TSVs concatenate and sort by timestamp. `sockets.tsv` is DEDUPED:
# each extension's socket sampler took no start time and began sampling the
# moment it was armed, so it overlaps the segment before it. A duplicate row is
# exactly (utc, port, engine, peer, state), so `sort -u` is safe and a gap would
# not have been.
set -eu
W="$1"
segs=("$W" "$W"/extension-*/)

merge_tsv() {
  local name="$1" out="$W/merged-$1"
  head -1 "$W/$name" > "$out"
  for d in "${segs[@]}"; do
    [ -f "$d/$name" ] && tail -n +2 "$d/$name"
    # `sort -u -k1,1` would be WRONG here and was, in the first run: it compares
    # only the key field, so it collapsed procs.tsv's several rows per timestamp
    # (one per process) into one. Dedupe on the WHOLE line -- an overlapping
    # sample is byte-identical, and rows that differ are different facts.
  done | sort -u >> "$out"
  echo "  $out  $(( $(wc -l < "$out") - 1 )) rows"
}
merge_tsv gpu.tsv
merge_tsv mem.tsv
merge_tsv procs.tsv

# sockets: dedupe whole rows, the overlap is exact
out="$W/merged-sockets.tsv"
head -1 "$W/sockets.tsv" > "$out"
for d in "${segs[@]}"; do
  [ -f "$d/sockets.tsv" ] && tail -n +2 "$d/sockets.tsv"
done | sort -u >> "$out"
echo "  $out  $(( $(wc -l < "$out") - 1 )) rows (deduped)"

# the engine logs concatenate in segment order; each segment's extract is
# already exactly its own span, so there is nothing to dedupe.
for u in tier-b-vllm tts-qwen3-vc stt-nemo-speech; do
  out="$W/merged-$u.window.log"; : > "$out"
  for d in "${segs[@]}"; do
    [ -f "$d/$u.window.log" ] && cat "$d/$u.window.log" >> "$out"
  done
  echo "  $out  $(grep -c . "$out" || true) lines"
done
