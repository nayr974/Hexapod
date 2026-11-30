#!/bin/sh
# 704b bench proof: the WORKTREE's run_server.py, the real server, on the bench
# copy (unit bench704-tts, live image by id, 127.0.0.1:8015 only, no key), at
# --max-seq-len 1024 as live. $1 = scratch dir (a copy of the live voice store),
# $2 = TTS_REF_CONTEXT_FRAMES or "unset".
set -e
S=$1; R=$2
WT=/home/ryan/build/wt-704b
IMG=sha256:85d459f30d60f2e2ab553289500dafd3ec380a08a10ed6eafc754841dda44d16
kb=$(awk '/^MemAvailable:/{print $2}' /proc/meminfo)
[ "$kb" -gt 37748736 ] || { echo "MemAvailable ${kb} kB <= 36 GiB; not starting" >&2; exit 1; }
ENVARG=""
[ "$R" = unset ] || ENVARG="-e TTS_REF_CONTEXT_FRAMES=$R"
systemd-run --user --unit=bench704-tts --collect -p WorkingDirectory=/home/ryan \
  /usr/bin/sg docker -c "/usr/bin/docker run --rm --name bench704-tts \
    --device nvidia.com/gpu=all -p 127.0.0.1:8015:8000 \
    -e HOME=/tmp -e HF_HUB_OFFLINE=1 -e TRANSFORMERS_OFFLINE=1 \
    --user 1000:1000 -e TTS_VOICE_ROOT=/config $ENVARG \
    -v /home/ryan/.cache/huggingface:/hf:ro \
    -v $S/config:/voices:ro -v $S/config:/config:rw \
    -v $WT/deploy/tts-qwen3-vc/run_server.py:/srv/run_server.py:ro \
    -v $WT/deploy/tts-qwen3-vc/voice_store.py:/srv/voice_store.py:ro \
    $IMG \
    python3 /srv/run_server.py \
      --model /hf/hub/models--Qwen--Qwen3-TTS-12Hz-1.7B-Base/snapshots/fd4b254389122332181a7c3db7f27e918eec64e3 \
      --voices /config/voices.json --port 8000 --max-seq-len 1024"
