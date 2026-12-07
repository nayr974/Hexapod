#!/bin/sh
# Brief 704b step 2: a BENCH voice server, never the live unit's container.
# usage: serve.sh <name> <run_server.py> <scratch dir> [TTS_CHUNK_SCHEDULE]
# The live image by id, the live model read-only, the unit's switches
# (int8, 50 reference frames, telemetry off), a COPY of the voice store,
# --network none (loopback only; the client joins its namespace). Refuses
# unless MemAvailable is at least 16 GiB + 12 GiB (the bench's ceiling).
set -eu
NAME=$1; RS=$2; S=$3; SCHED=${4:-}
IMG=sha256:85d459f30d60f2e2ab553289500dafd3ec380a08a10ed6eafc754841dda44d16
D=$(cd "$(dirname "$0")/../.." && pwd)/deploy/tts-qwen3-vc
kb=$(awk '/^MemAvailable:/{print $2}' /proc/meminfo)
[ "$kb" -ge $((28 * 1048576)) ] || { echo "MemAvailable ${kb} kB < 28 GiB; not starting" >&2; exit 1; }
mkdir -p "$S/config/speakers"
cp -a /home/ryan/.local/state/hexapod/tts-voices/voices.json /home/ryan/.local/state/hexapod/tts-voices/voice.wav "$S/config/"
cp -a /home/ryan/.local/state/hexapod/tts-voices/speakers/ref_voice.pt "$S/config/speakers/"
docker run -d --name "$NAME" --network none --hostname "$NAME" \
  --device nvidia.com/gpu=all --user 1000:1000 \
  -e HOME=/tmp -e HF_HUB_OFFLINE=1 -e TRANSFORMERS_OFFLINE=1 -e HF_HUB_DISABLE_TELEMETRY=1 \
  -e DO_NOT_TRACK=1 -e ORT_DISABLE_TELEMETRY=1 \
  -e TTS_VOICE_ROOT=/config -e TTS_REF_CONTEXT_FRAMES=50 -e TTS_PRECISION=int8 \
  -e TTS_CHUNK_SCHEDULE="$SCHED" \
  -v /home/ryan/.cache/huggingface:/hf:ro \
  -v "$S/config:/voices:ro" -v "$S/config:/config:rw" \
  -v "$RS:/srv/run_server.py:ro" -v "$D/voice_store.py:/srv/voice_store.py:ro" \
  "$IMG" \
  python3 /srv/run_server.py \
    --model /hf/hub/models--Qwen--Qwen3-TTS-12Hz-1.7B-Base/snapshots/fd4b254389122332181a7c3db7f27e918eec64e3 \
    --voices /config/voices.json --port 8000 --max-seq-len 1024
