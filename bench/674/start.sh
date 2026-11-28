#!/bin/sh
# Brief 674: start the stand-in (live image, LIVE wrapper read-only, bench layer
# launcher.py) as unit bench662d-tts on 127.0.0.1:8015. $1 = scratch dir.
set -e
S=$1
WT=/home/ryan/build/wt-674
LIVE=/home/ryan/repos/Hexapod/deploy/tts-qwen3-vc
kb=$(awk '/^MemAvailable:/{print $2}' /proc/meminfo)
[ "$kb" -gt 41943040 ] || { echo "MemAvailable ${kb} kB <= 40 GiB; not starting" >&2; exit 1; }
systemd-run --user --unit=bench662d-tts --collect -p WorkingDirectory=/home/ryan \
  /usr/bin/sg docker -c "/usr/bin/docker run --rm --name bench674-standin \
    --device nvidia.com/gpu=all -p 127.0.0.1:8015:8000 \
    -e HOME=/tmp -e HF_HUB_OFFLINE=1 -e TRANSFORMERS_OFFLINE=1 \
    --user 1000:1000 -e TTS_VOICE_ROOT=/config \
    -v /home/ryan/.cache/huggingface:/hf:ro \
    -v $S/config:/voices:ro -v $S/config:/config:rw \
    -v $LIVE/run_server.py:/srv/run_server.py:ro \
    -v $LIVE/voice_store.py:/srv/voice_store.py:ro \
    -v $WT/bench/674/launcher.py:/bench/launcher.py:ro \
    faster-qwen3-tts-dgx-spark:local-u026 \
    python3 /bench/launcher.py \
      --model /hf/hub/models--Qwen--Qwen3-TTS-12Hz-1.7B-Base/snapshots/fd4b254389122332181a7c3db7f27e918eec64e3 \
      --voices /config/voices.json --port 8000 --max-seq-len 4096"
# The watcher (memwatch.sh) is started by the caller as a background job:
# bench662d-tts is the only systemd-run unit name the permission rule allows.
