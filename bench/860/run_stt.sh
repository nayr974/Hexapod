#!/bin/bash
# 860 arm "stt": the live nemo-speech build (libnemo_speech_*, libllama, ggml,
# cublas, gomp) as both STT units run it (same binary, same model files, same
# engine flags), on --network none, binary and models mounted read-only, host
# strace inside (-f over both servers). Bind 127.0.0.1, bench ports
# 18891/18894, a bench key (not the live yaml). The load runs in a second
# container on this one's netns (`--network container:`), not straced.
# Usage: run_stt.sh <tag> [seconds]   env: BENCH_OUT
set -u
TAG=$1; SECS=${2:-900}
OUT=${BENCH_OUT:?}/$TAG
mkdir -p "$OUT/home"
NS=/home/ryan/build/nemo-speech/nemo-speech-0.1.0-linux-aarch64-cuda13
M=/home/ryan/build/nemo-speech/models
HERE=$(cd "$(dirname "$0")" && pwd)
ASR=$M/nvidia/nemotron-speech-streaming-en-0.6b/ebe59e5a817142986528bbbee5dba8db7b38ed50/nemotron-speech-streaming-en-0.6b.q8_0.gguf
DIAR=$M/nvidia/diar_streaming_sortformer_4spk-v2/5240a64075176943f677d30fa2171c780229f341/diar_streaming_sortformer_4spk-v2.q8_0.gguf
P2=$M/nvidia/parakeet-tdt-0.6b-v2/c00e38779b028d48624b08ab3d9909952db43901/parakeet-tdt-0.6b-v2.q8_0.gguf
B=$NS/bin/nemo-speech
docker run -d --rm --name "hexapod-860-$TAG" --network none --hostname hexapod-860-bench \
  --gpus all --user 1000:1000 -e HOME=/out/home -e NEMO_SPEECH_MODEL_DIR=$M -w /out/home \
  -v "$NS:$NS:ro" -v "$M:$M:ro" -v /usr/bin/strace:/usr/bin/strace:ro -v "$OUT:/out" \
  nvcr.io/nvidia/cuda:13.0.1-base-ubuntu24.04 \
  /usr/bin/strace -f -tt -yy -s 200 -o /out/strace.log \
    -e trace=connect,sendto,sendmsg,sendmmsg,socket,bind,execve,openat,open,readlink,statx,newfstatat \
    /bin/sh -c "$B serve --host 127.0.0.1 --api-key bench860 --port 18891 --no-ui --asr-model $ASR --device cuda:0 --diar-model $DIAR --asr.batching.enabled=false --asr.streaming.rnnt_right_context=6 > /out/stt-a.log 2>&1 & $B serve --host 127.0.0.1 --api-key bench860 --port 18894 --no-ui --asr-model $P2 --device cuda:0 --access-log > /out/stt-b.log 2>&1 & wait"
PY=/home/ryan/.local/share/uv/python
VENV=/home/ryan/repos/Hexapod/.venv
WAV=/home/ryan/repos/Hexapod/bench/05/engines/cosyvoice/out/fa3-neutral.wav
docker run --rm --name "hexapod-860-$TAG-load" --network "container:hexapod-860-$TAG" --user 1000:1000 \
  -e BENCH_SECONDS="$SECS" -e PYTHONNOUSERSITE=1 \
  -v "$PY:$PY:ro" -v "$VENV:$VENV:ro" -v "$HERE:/bench:ro" -v "$WAV:/u.wav:ro" \
  nvcr.io/nvidia/cuda:13.0.1-base-ubuntu24.04 \
  $VENV/bin/python /bench/stt_load.py /u.wav > "$OUT/load.log" 2>&1
docker stop -t 15 "hexapod-860-$TAG" >/dev/null
