#!/bin/bash
# 857: the bench, network-less. Usage: run_bench.sh <tag> <switch 0|1> [seconds]
# docker run --network none (no interface but lo), the live venv and its uv
# python mounted read-only at their own paths, strace from the host (libc only).
set -u
TAG=$1; SWITCH=$2; SECS=${3:-900}
OUT=${BENCH_OUT:?where the raw output goes}/$TAG
mkdir -p "$OUT/home"
PY=/home/ryan/.local/share/uv/python
VENV=/home/ryan/repos/Hexapod/.venv
MODELS=/home/ryan/.cache/huggingface/hub/models--BAAI--bge-small-en-v1.5
MODEL=$MODELS/snapshots/5c38ec7c405ec4b44b94cc5a9bb96e735b38267a/onnx/model.onnx
HERE=$(cd "$(dirname "$0")" && pwd)
ENVS=(-e HOME=/out/home -e BENCH_SECONDS="$SECS" -e BENCH_SWITCH="$SWITCH")

case $SWITCH in 1|env) ENVS+=(-e ORT_DISABLE_TELEMETRY=1);; esac
case $SWITCH in 1|api|early|late) ENVS+=(-e BENCH_API=1);; esac
case $SWITCH in early|late) ENVS+=(-e BENCH_INPROC="$SWITCH");; esac
# the probe (858's fields): a KNOWN machine-id and hostname, so the event store
# can be searched for them and for their hashes
MOUNTS=()
[ -n "${BENCH_MACHINE_ID_FILE:-}" ] && MOUNTS+=(-v "$BENCH_MACHINE_ID_FILE:/etc/machine-id:ro")
exec docker run --rm --name "hexapod-857-$TAG" --network none --hostname "${BENCH_HOSTNAME:-hexapod-857-bench}" --add-host mobile.events.data.microsoft.com:127.0.0.1 --user 1000:1000 \
  -v "$PY:$PY:ro" -v "$VENV:$VENV:ro" -v "$MODELS:$MODELS:ro" -v "$HERE:/bench:ro" \
  -v /usr/bin/strace:/usr/bin/strace:ro -v "$OUT:/out" "${MOUNTS[@]}" "${ENVS[@]}" \
  nvcr.io/nvidia/cuda:13.0.1-base-ubuntu24.04 \
  /usr/bin/strace -f -tt -yy -s 200 -o /out/strace.log \
    -e trace=connect,sendto,sendmsg,sendmmsg,socket,bind,execve,openat,open,readlink,statx,newfstatat \
    $VENV/bin/python /bench/ort_bench.py "$MODEL"
