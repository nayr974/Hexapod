#!/usr/bin/env bash
# Task 04 candidate 5: NVIDIA NeMo-Speech.cpp on gx10-1.
#
# One script, four verbs. Everything it needs is the prebuilt aarch64+CUDA-13
# release tarball and NVIDIA's own q8_0 GGUFs; there is no build step, no venv
# and no sudo. See BUILD.md in this directory for what each step measured.
#
#   bash bench/04/engines/nemo_speech/run.sh install   # fetch + verify + extract
#   bash bench/04/engines/nemo_speech/run.sh models    # pull + verify the GGUFs
#   bash bench/04/engines/nemo_speech/run.sh cli       # the tool's own CLI, 3 WAVs
#   bash bench/04/engines/nemo_speech/run.sh smoke     # both adapters, --limit 3
#   bash bench/04/engines/nemo_speech/run.sh eou       # streaming + the endpointer
#   bash bench/04/engines/nemo_speech/run.sh pass      # the full manifest, both roles
#
# Environment (all optional, defaults shown):
#   NEMO_SPEECH_ROOT      /home/ryan/build/nemo-speech
#   NEMO_SPEECH_MODEL_DIR $NEMO_SPEECH_ROOT/models
#   REPO                  the Hexapod checkout this script lives in
set -euo pipefail

VERSION=0.1.0
ARCHIVE=nemo-speech-${VERSION}-linux-aarch64-cuda13.tar.gz
ARCHIVE_URL=https://github.com/NVIDIA/NeMo-Speech.cpp/releases/download/v${VERSION}/${ARCHIVE}
ARCHIVE_SHA256=53215f745c3bb3381012c5240fd2c5c063f9a38ab5edd09ad55d05bf967f9bc3

NEMO_SPEECH_ROOT=${NEMO_SPEECH_ROOT:-/home/ryan/build/nemo-speech}
PREFIX=${PREFIX:-$NEMO_SPEECH_ROOT/nemo-speech-${VERSION}-linux-aarch64-cuda13}
export NEMO_SPEECH_MODEL_DIR=${NEMO_SPEECH_MODEL_DIR:-$NEMO_SPEECH_ROOT/models}
BIN=$PREFIX/bin/nemo-speech

REPO=${REPO:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)}
BENCH=$REPO/bench/04
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
LOGS=$HERE/logs
RUNS=${RUNS:-$HERE/runs}   # kept under this engine dir, not bench/04/runs/
PY=${PY:-python3}

# The two model roles, at the revisions share/nemo-speech/model-index.json pins.
EN_GGUF=$NEMO_SPEECH_MODEL_DIR/nvidia/nemotron-speech-streaming-en-0.6b/ebe59e5a817142986528bbbee5dba8db7b38ed50/nemotron-speech-streaming-en-0.6b.q8_0.gguf
TDT_GGUF=$NEMO_SPEECH_MODEL_DIR/nvidia/parakeet-tdt-0.6b-v3/541d1f99c6b0c3cd0b11a95167540bb8edefd82b/parakeet-tdt-0.6b-v3.q8_0.gguf
ML_GGUF=$NEMO_SPEECH_MODEL_DIR/nvidia/nemotron-3.5-asr-streaming-0.6b/1c8deaecc64b91f034d73e08dd8b64625eb3395d/nemotron-3.5-asr-streaming-0.6b.q8_0.gguf

W1=/home/ryan/corpora/librispeech/wav/1089-134686-0006.wav   # 10.555 s
W2=/home/ryan/corpora/librispeech/wav/1089-134686-0012.wav   # 11.640 s
W3=/home/ryan/corpora/librispeech/wav/1089-134686-0015.wav   #  5.815 s

mkdir -p "$LOGS" "$RUNS"

install_release() {
  mkdir -p "$NEMO_SPEECH_ROOT"
  cd "$NEMO_SPEECH_ROOT"
  [ -f "$ARCHIVE" ] || curl -fL --retry 3 -o "$ARCHIVE" "$ARCHIVE_URL"
  echo "${ARCHIVE_SHA256}  ${ARCHIVE}" | sha256sum -c -
  tar xzf "$ARCHIVE"
  "$BIN" --version
  "$BIN" doctor
  ldd "$BIN"
}

pull_models() {
  # `pull` verifies size and SHA-256 against share/nemo-speech/model-index.json
  # and writes a .verified marker; it is idempotent.
  "$BIN" pull nemotron-en
  "$BIN" pull parakeet-tdt
  "$BIN" pull nemotron-3.5
  sha256sum "$EN_GGUF" "$TDT_GGUF" "$ML_GGUF"
}

cli() {
  # The tool's own CLI: the streaming pass (160 ms input chunks) and the
  # offline pass, on three corpus WAVs. No ffmpeg: it reads the WAV itself.
  "$BIN" --version
  "$BIN" help transcribe
  for w in "$W1" "$W2" "$W3"; do
    echo "===== stream-en $(basename "$w") ====="
    ( time "$BIN" transcribe "$w" --model "$EN_GGUF" --device cuda --stream ) 2>&1
    echo "===== batch-en $(basename "$w") ====="
    ( time "$BIN" transcribe "$w" --model "$EN_GGUF" --device cuda ) 2>&1
    echo "===== batch-tdt $(basename "$w") ====="
    ( time "$BIN" transcribe "$w" --model "$TDT_GGUF" --device cuda ) 2>&1
  done
  echo "===== stream-tdt (expected to be refused) ====="
  "$BIN" transcribe "$W1" --model "$TDT_GGUF" --device cuda --stream 2>&1 || true
}

smoke() {
  local n=${1:-3}
  cd "$REPO"
  NEMO_SPEECH_PREFIX=$PREFIX NEMO_SPEECH_MODEL=$EN_GGUF \
    "$PY" "$BENCH/stream_feed.py" --engine nemo_speech_stream \
      --manifest "$BENCH/corpus/manifest.tsv" --limit "$n" \
      --out "$RUNS/nemo_speech_stream-smoke"
  NEMO_SPEECH_PREFIX=$PREFIX NEMO_SPEECH_TDT_MODEL=$TDT_GGUF \
    "$PY" "$BENCH/stream_feed.py" --engine nemo_speech_tdt \
      --manifest "$BENCH/corpus/manifest.tsv" --limit "$n" \
      --out "$RUNS/nemo_speech_tdt-smoke"
  for d in nemo_speech_stream-smoke nemo_speech_tdt-smoke; do
    "$PY" "$BENCH/wer.py" --ref "$BENCH/corpus/manifest.tsv" \
      --hyp "$RUNS/$d/hyps.tsv" --out "$RUNS/$d/per_utt.csv"
  done
}

eou() {
  # The engine's only end-of-utterance signal is the rule-based endpointer.
  # 800 ms is the library default; 200 ms is included because it shows what
  # an eager threshold costs in words.
  local n=${1:-3}
  cd "$REPO"
  for ms in 800 200; do
    NEMO_SPEECH_PREFIX=$PREFIX NEMO_SPEECH_MODEL=$EN_GGUF \
      "$PY" "$BENCH/stream_feed.py" --engine nemo_speech_stream \
        --manifest "$BENCH/corpus/manifest.tsv" --limit "$n" \
        --adapter-opt endpointing=1 --adapter-opt "eou_ms=$ms" \
        --out "$RUNS/nemo_speech_stream-eou$ms"
  done
}

pass() {
  # A full manifest pass per role, with task 02's 1 Hz sampler, the way
  # README-adapters.md prescribes. Not run by this session (the brief's
  # two-hour box; see BUILD.md section 6).
  cd "$REPO"
  NEMO_SPEECH_PREFIX=$PREFIX NEMO_SPEECH_MODEL=$EN_GGUF \
    PY=$PY bash "$BENCH/run_pass.sh" nemo_speech_stream \
      "$RUNS/nemo_speech_stream-full"
  NEMO_SPEECH_PREFIX=$PREFIX NEMO_SPEECH_TDT_MODEL=$TDT_GGUF \
    PY=$PY bash "$BENCH/run_pass.sh" nemo_speech_tdt \
      "$RUNS/nemo_speech_tdt-full"
}

case "${1:-smoke}" in
  install) install_release ;;
  models)  pull_models ;;
  cli)     cli ;;
  smoke)   shift || true; smoke "${1:-3}" ;;
  eou)     shift || true; eou "${1:-3}" ;;
  pass)    pass ;;
  *) echo "usage: $0 {install|models|cli|smoke [N]|eou [N]|pass}" >&2; exit 2 ;;
esac
