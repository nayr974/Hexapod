#!/bin/bash
# task194 stage2 pull driver. Starts the 1 Hz sampler BEFORE the pull and stops
# it only after the pull reaches a terminal state, so coverage brackets the pull.
set -u
S="/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/194s2"
DIG="sha256:03a956544e9f9b4b7ba91690469fbe7848bdbef29a7d2e0f5788368467bb3595"
python3 "$S/pullwatch.py" "$S/watch.tsv" "$S/pull.done" 2400 "$S/pull.log" \
  "/home/ryan/.cache/huggingface/hub/models--local-inference-lab--Qwen3.8-Flash-Next-NVFP4/snapshots/7c4f1bc1a2d6847e0cbc01ac6b823f00251de8dd/model-00030-of-00036.safetensors" \
  "/home/ryan/.cache/huggingface/hub/models--local-inference-lab--Qwen3.8-Flash-Next-NVFP4/snapshots/7c4f1bc1a2d6847e0cbc01ac6b823f00251de8dd/model-00035-of-00036.safetensors" \
  "/home/ryan/.cache/huggingface/hub/models--local-inference-lab--Qwen3.8-Flash-Next-NVFP4/snapshots/7c4f1bc1a2d6847e0cbc01ac6b823f00251de8dd/model-00024-of-00036.safetensors" \
  "/home/ryan/.cache/vllm/ple_cache/local-inference-lab--Qwen3.8-Flash-Next-NVFP4/language_model.model.layers.1.ple.ple_embedding.ngram_embedding.packed_u8" &
WPID=$!
echo "watcher_pid=$WPID"
sleep 3   # let the sampler land >=3 pre-pull samples as a baseline shoulder
T0=$(date -u +%s.%3N); echo "pull_start_epoch=$T0"; echo "pull_start_utc=$(date -u -d @${T0%.*} +%Y-%m-%dT%H:%M:%SZ)"
docker pull "eugr/spark-vllm-b12x@$DIG" > "$S/pull.log" 2>&1
RC=$?
T1=$(date -u +%s.%3N); echo "pull_end_epoch=$T1"; echo "pull_rc=$RC"
echo "pull_duration_s=$(python3 -c "print(round($T1-$T0,3))")"
sleep 3   # trailing shoulder so the post-pull cache state is sampled too
touch "$S/pull.done"
wait $WPID
echo "watcher_exit=$?"
echo "DRIVER_DONE"
