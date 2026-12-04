#!/bin/sh
# Brief 748, before the landing: 748's server in the real image on a BENCH copy
# (unit bench748-srv, the live image by id, 127.0.0.1:8015 only, no key, KV 1024,
# TTS_REF_CONTEXT_FRAMES=50 as live, TTS_PRECISION=$3), from worktree $2, with a
# copy of the live voice store in $1/config; the server's own output to $1/srv_$3.log.
# The live unit's argv otherwise (no inductor cache mount: a cold compile each start).
set -e
S=$1; WT=$2; P=$3
IMG=sha256:85d459f30d60f2e2ab553289500dafd3ec380a08a10ed6eafc754841dda44d16
kb=$(awk '/^MemAvailable:/{print $2}' /proc/meminfo)
[ "$kb" -gt 37748736 ] || { echo "MemAvailable ${kb} kB <= 36 GiB; not starting" >&2; exit 1; }
systemd-run --user --unit=bench748-srv --collect -p WorkingDirectory=/home/ryan \
  -p StandardOutput=append:$S/srv_$P.log -p StandardError=append:$S/srv_$P.log \
  /usr/bin/sg docker -c "/usr/bin/docker run --rm --name bench748-srv \
    --device nvidia.com/gpu=all -p 127.0.0.1:8015:8000 \
    -e HOME=/tmp -e HF_HUB_OFFLINE=1 -e TRANSFORMERS_OFFLINE=1 \
    --user 1000:1000 -e TTS_VOICE_ROOT=/config -e TTS_REF_CONTEXT_FRAMES=50 -e TTS_PRECISION=$P \
    -v /home/ryan/.cache/huggingface:/hf:ro \
    -v $S/config:/voices:ro -v $S/config:/config:rw \
    -v $WT/deploy/tts-qwen3-vc/run_server.py:/srv/run_server.py:ro \
    -v $WT/deploy/tts-qwen3-vc/voice_store.py:/srv/voice_store.py:ro \
    $IMG \
    python3 /srv/run_server.py \
      --model /hf/hub/models--Qwen--Qwen3-TTS-12Hz-1.7B-Base/snapshots/fd4b254389122332181a7c3db7f27e918eec64e3 \
      --voices /config/voices.json --port 8000 --max-seq-len 1024"
