#!/bin/sh
# 744: the live server as the live unit runs it (worktree run_server.py, live image by id,
# KV 1024, TTS_REF_CONTEXT_FRAMES $2) on 127.0.0.1:8015 only, no key: the reference for
# "today's live output", rendered without sending anything to the live unit.
# $1 = scratch dir (a copy of the live voice store in $1/config), $2 = frames or "unset".
set -e
S=$1; R=$2
WT=/home/ryan/build/wt-744
IMG=sha256:85d459f30d60f2e2ab553289500dafd3ec380a08a10ed6eafc754841dda44d16
kb=$(awk '/^MemAvailable:/{print $2}' /proc/meminfo)
[ "$kb" -gt 37748736 ] || { echo "MemAvailable ${kb} kB <= 36 GiB; not starting" >&2; exit 1; }
ENVARG=""
[ "$R" = unset ] || ENVARG="-e TTS_REF_CONTEXT_FRAMES=$R"
systemd-run --user --unit=bench744-srv --collect -p WorkingDirectory=/home/ryan \
  /usr/bin/sg docker -c "/usr/bin/docker run --rm --name bench744-srv \
    --device nvidia.com/gpu=all -p 127.0.0.1:8015:8000 \
    -e HOME=/tmp -e HF_HUB_OFFLINE=1 -e TRANSFORMERS_OFFLINE=1 \
    --user 1000:1000 -e TTS_VOICE_ROOT=/config $ENVARG \
    -v /home/ryan/.cache/huggingface:/hf:ro \
    -v $S/srvconfig:/voices:ro -v $S/srvconfig:/config:rw \
    -v $WT/deploy/tts-qwen3-vc/run_server.py:/srv/run_server.py:ro \
    -v $WT/deploy/tts-qwen3-vc/voice_store.py:/srv/voice_store.py:ro \
    $IMG \
    python3 /srv/run_server.py \
      --model /hf/hub/models--Qwen--Qwen3-TTS-12Hz-1.7B-Base/snapshots/fd4b254389122332181a7c3db7f27e918eec64e3 \
      --voices /config/voices.json --port 8000 --max-seq-len 1024"
