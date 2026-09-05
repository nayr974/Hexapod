#!/usr/bin/env bash
# Task 04 candidate 1: parakeet.cpp (ggml + CUDA) on the GX10.
#
# One place for the build, the pinned models and the smoke runs, so that
# BUILD.md's numbers can be reproduced with one command each. No sudo,
# nothing into system Python, nothing installed outside $BUILD_ROOT.
#
#   run.sh build     clone at the pinned commit and build with the CUDA backend
#   run.sh models    download the pinned GGUFs and verify every sha256
#   run.sh info      parakeet-cli info on each model that loads
#   run.sh smoke     3-utterance smoke runs: streaming, EOU, and batch TDT
#   run.sh stream    a full stream_feed.py pass with the streaming model  [args]
#   run.sh tdt       a full stream_feed.py pass with the batch TDT model  [args]
#   run.sh cli       pass the rest straight to parakeet-cli
#   run.sh env       print the exports a full pass needs, for eval/copy
#   run.sh all       build + models + info + smoke
#
# Everything is overridable from the environment; the defaults are what
# BUILD.md measured.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
BENCH04="$REPO_ROOT/bench/04"

# --- what to build ----------------------------------------------------------
PK_REPO="${PK_REPO:-https://github.com/mudler/parakeet.cpp}"
# Pinned: one commit after tag v0.5.0, the mel-filterbank fix (PR #64).
PK_COMMIT="${PK_COMMIT:-e75de9b6b9b688fd293aa22f7e27aa724ea286f8}"
PK_DIR="${PK_DIR:-/home/ryan/build/parakeet.cpp}"
PK_BUILD="${PK_BUILD:-$PK_DIR/build}"
# GB10 is sm_121; ggml rewrites 121 -> the 121a family form itself.
PK_CUDA_ARCH="${PK_CUDA_ARCH:-121}"
PK_JOBS="${PK_JOBS:-16}"          # not 20: other agents share these cores
CUDA_HOME="${CUDA_HOME:-/usr/local/cuda}"

# --- models -----------------------------------------------------------------
MODELS_DIR="${MODELS_DIR:-/home/ryan/build/parakeet-models}"
MUDLER_REV="bf0af9f425fa01809cadec671b3cb672709d13e9"   # mudler/parakeet-cpp-gguf
NV_EN_REV="ebe59e5a817142986528bbbee5dba8db7b38ed50"    # nvidia/nemotron-speech-streaming-en-0.6b
NV_TDT3_REV="541d1f99c6b0c3cd0b11a95167540bb8edefd82b"  # nvidia/parakeet-tdt-0.6b-v3

# name  url  sha256   (the two nvidia files are downloaded for the record only:
# they are a different GGUF dialect and mudler's runtime cannot load them —
# BUILD.md 5.2)
read -r -d '' MODEL_TABLE <<'TBL' || true
realtime_eou_120m-v1-f16.gguf|https://huggingface.co/mudler/parakeet-cpp-gguf/resolve/MUDLER_REV/realtime_eou_120m-v1-f16.gguf|d1a2b12f12b8a096a57499c9111ed13b442a2b786e17a292c168be45088f0edc|loads
nemotron-3.5-asr-streaming-0.6b-f16.gguf|https://huggingface.co/mudler/parakeet-cpp-gguf/resolve/MUDLER_REV/nemotron-3.5-asr-streaming-0.6b-f16.gguf|b64413c3886edf2b45eb3e757f911f1bc8020b7cf157622cd0bd0452c6d84aac|loads
tdt-0.6b-v2-f16.gguf|https://huggingface.co/mudler/parakeet-cpp-gguf/resolve/MUDLER_REV/tdt-0.6b-v2-f16.gguf|f8df7f5dc7b9ceb5cd0637a81194aab5d93022ace555ce81c8969c7a694b8f3d|loads
nemotron-speech-streaming-en-0.6b.q8_0.gguf|https://huggingface.co/nvidia/nemotron-speech-streaming-en-0.6b/resolve/NV_EN_REV/nemotron-speech-streaming-en-0.6b.q8_0.gguf|d9a01898d2a611c8764e23a1c2f45e70bbd5a425dc4de93692ac951dd603812d|incompatible
parakeet-tdt-0.6b-v3.q8_0.gguf|https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3/resolve/NV_TDT3_REV/parakeet-tdt-0.6b-v3.q8_0.gguf|e3880d0aaaaf2c308ea2c35016b2b895c423eb3fda924c1b463d1c19b7f4d32e|incompatible
TBL

# --- runtime ----------------------------------------------------------------
export PARAKEET_LIB="${PARAKEET_LIB:-$PK_BUILD/libparakeet.so}"
# The cache-aware streaming model. The English nemotron-speech-streaming-en
# cannot be used here from NVIDIA's GGUF (BUILD.md 5.2); this multilingual
# 0.6B is the supported one. realtime_eou_120m-v1-f16.gguf is the only
# checkpoint with an <EOU> token — set PARAKEET_MODEL to it to measure EOU.
export PARAKEET_MODEL="${PARAKEET_MODEL:-$MODELS_DIR/nemotron-3.5-asr-streaming-0.6b-f16.gguf}"
export PARAKEET_TDT_MODEL="${PARAKEET_TDT_MODEL:-$MODELS_DIR/tdt-0.6b-v2-f16.gguf}"
export PARAKEET_DEVICE="${PARAKEET_DEVICE:-CUDA0}"
# Language prompt for the multilingual streaming model. Empty = the model's
# own 'auto'; it then tags the text <en-US>, which the adapter strips anyway.
export PARAKEET_LANG="${PARAKEET_LANG:-en-US}"
CLI="$PK_BUILD/examples/cli/parakeet-cli"

say() { printf '\n== %s\n' "$*" >&2; }

need_build() {
  [ -x "$CLI" ] && [ -f "$PARAKEET_LIB" ] || {
    echo "not built: run '$0 build' first" >&2; exit 1; }
}

cmd_build() {
  say "clone $PK_REPO @ $PK_COMMIT -> $PK_DIR"
  mkdir -p "$(dirname "$PK_DIR")"
  if [ ! -d "$PK_DIR/.git" ]; then
    git clone --recursive "$PK_REPO" "$PK_DIR"
  fi
  git -C "$PK_DIR" fetch --all --tags --quiet || true
  git -C "$PK_DIR" -c advice.detachedHead=false checkout "$PK_COMMIT"
  git -C "$PK_DIR" submodule update --init --recursive
  printf '%s\n' "$PK_COMMIT" > "$PK_DIR/COMMIT"   # the adapter reports this
  say "versions"
  { gcc --version | head -1; cmake --version | head -1
    "$CUDA_HOME/bin/nvcc" --version | tail -2
    nvidia-smi --query-gpu=name,driver_version,compute_cap --format=csv; } >&2

  say "cmake configure (CUDA arch $PK_CUDA_ARCH; ggml rewrites it to ${PK_CUDA_ARCH}a)"
  export PATH="$CUDA_HOME/bin:$PATH"
  export CUDACXX="$CUDA_HOME/bin/nvcc"
  cmake -B "$PK_BUILD" -S "$PK_DIR" \
    -DCMAKE_BUILD_TYPE=Release \
    -DPARAKEET_GGML_CUDA=ON \
    -DCMAKE_CUDA_ARCHITECTURES="$PK_CUDA_ARCH" \
    -DPARAKEET_BUILD_CLI=ON \
    -DPARAKEET_SHARED=ON

  say "cmake build -j$PK_JOBS (BUILD.md measured 2m04s wall, 0 warnings)"
  time cmake --build "$PK_BUILD" -j "$PK_JOBS"
  ls -la "$PARAKEET_LIB" "$CLI"
}

cmd_models() {
  say "models -> $MODELS_DIR"
  mkdir -p "$MODELS_DIR"
  local line name url sha status out
  while IFS='|' read -r name url sha status; do
    [ -n "${name:-}" ] || continue
    url="${url/MUDLER_REV/$MUDLER_REV}"
    url="${url/NV_EN_REV/$NV_EN_REV}"
    url="${url/NV_TDT3_REV/$NV_TDT3_REV}"
    out="$MODELS_DIR/$name"
    if [ -f "$out" ] && [ "$(sha256sum "$out" | cut -d' ' -f1)" = "$sha" ]; then
      echo "  ok (cached)   $name" >&2; continue
    fi
    echo "  downloading   $name" >&2
    curl -fL --retry 3 -C - -o "$out" "$url"
    local got; got="$(sha256sum "$out" | cut -d' ' -f1)"
    if [ "$got" != "$sha" ]; then
      echo "  SHA256 MISMATCH $name: got $got want $sha" >&2; exit 1
    fi
    echo "  ok $status    $name" >&2
  done <<< "$MODEL_TABLE"
  sha256sum "$MODELS_DIR"/*.gguf > "$MODELS_DIR/SHA256SUMS"
  ls -la "$MODELS_DIR"
}

cmd_info() {
  need_build
  local name rest
  while IFS='|' read -r name rest; do
    [ -n "${name:-}" ] || continue
    say "info $name"
    "$CLI" info "$MODELS_DIR/$name" 2>&1 || true
  done <<< "$MODEL_TABLE"
}

# GB10's memory is unified, so creating a *third* CUDA context alongside the
# two vLLM tiers can fail outright with
#   CUDA error: out of memory ... in function ggml_cuda_init ... cudaSetDevice(id)
# before a single weight is allocated, while `free -h` still reports tens of
# GiB available (BUILD.md 5.4). It clears on its own when the other engine
# finishes, so retry rather than treat it as a build failure.
PK_RETRIES="${PK_RETRIES:-6}"
PK_RETRY_SLEEP="${PK_RETRY_SLEEP:-45}"

run_with_retry() {   # run_with_retry <label> <cmd...>
  local label="$1"; shift
  local i out
  for ((i = 1; i <= PK_RETRIES; i++)); do
    out="$("$@" 2>&1 | grep -v graph_compute)" || true
    if grep -q "in function ggml_cuda_init" <<< "$out"; then
      echo "  [$label] CUDA context OOM (attempt $i/$PK_RETRIES) — another" \
           "engine holds the device; retrying in ${PK_RETRY_SLEEP}s" >&2
      nvidia-smi --query-compute-apps=pid,used_memory --format=csv,noheader >&2
      sleep "$PK_RETRY_SLEEP"
      continue
    fi
    printf '%s\n' "$out"
    return 0
  done
  echo "  [$label] gave up after $PK_RETRIES attempts: the GPU never had room" \
       "for a third CUDA context" >&2
  return 1
}

cmd_smoke() {
  need_build
  local n="${1:-3}"
  cd "$BENCH04"
  say "smoke: streaming, $(basename "$PARAKEET_MODEL"), --limit $n"
  run_with_retry stream python3 stream_feed.py --engine parakeet_stream \
      --manifest corpus/manifest.tsv --limit "$n" || true
  say "smoke: streaming + EOU, realtime_eou_120m-v1-f16, --limit $n"
  PARAKEET_MODEL="$MODELS_DIR/realtime_eou_120m-v1-f16.gguf" \
  run_with_retry eou python3 stream_feed.py --engine parakeet_stream \
      --manifest corpus/manifest.tsv --limit "$n" || true
  say "smoke: batch TDT, $(basename "$PARAKEET_TDT_MODEL"), --limit $n"
  run_with_retry tdt python3 stream_feed.py --engine parakeet_tdt \
      --manifest corpus/manifest.tsv --limit "$n" || true
}

cmd_stream() { need_build; cd "$BENCH04"
  exec python3 stream_feed.py --engine parakeet_stream \
       --manifest corpus/manifest.tsv "$@"; }

cmd_tdt()    { need_build; cd "$BENCH04"
  exec python3 stream_feed.py --engine parakeet_tdt \
       --manifest corpus/manifest.tsv "$@"; }

cmd_cli()    { need_build; exec "$CLI" "$@"; }

cmd_env() {
  cat <<ENV
export PARAKEET_LIB=$PARAKEET_LIB
export PARAKEET_MODEL=$PARAKEET_MODEL
export PARAKEET_TDT_MODEL=$PARAKEET_TDT_MODEL
export PARAKEET_DEVICE=$PARAKEET_DEVICE
export PARAKEET_LANG=$PARAKEET_LANG
# then, from $BENCH04:
#   python3 stream_feed.py --engine parakeet_stream --manifest corpus/manifest.tsv
#   python3 stream_feed.py --engine parakeet_tdt    --manifest corpus/manifest.tsv
# The engine aborts (exit 134) at process teardown unless the adapter's
# atexit hack is on; it is on by default. --adapter-opt exit_hack=0 to see it.
ENV
}

case "${1:-}" in
  build)  shift; cmd_build "$@" ;;
  models) shift; cmd_models "$@" ;;
  info)   shift; cmd_info "$@" ;;
  smoke)  shift; cmd_smoke "$@" ;;
  stream) shift; cmd_stream "$@" ;;
  tdt)    shift; cmd_tdt "$@" ;;
  cli)    shift; cmd_cli "$@" ;;
  env)    shift; cmd_env "$@" ;;
  all)    cmd_build; cmd_models; cmd_info; cmd_smoke ;;
  *) sed -n '2,22p' "$0" >&2; exit 2 ;;
esac
