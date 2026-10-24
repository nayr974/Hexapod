#!/usr/bin/env bash
#: Brief 279 step 1: the Granite Speech stand-in, on gx10-2's stand-in port.
#:
#: THE LIVE UNITS ARE NOT TOUCHED. `stt-nemo-speech` (:18801) and
#: `stt-second-pass` (:18804) keep running; this binds 127.0.0.1:18806 only,
#: the box's own precedent for a stand-in (`tts-qwen3-vc` publishes
#: `127.0.0.1:8013:8000`). Never 0.0.0.0 on the host side.
#:
#: THE KEY NEVER REACHES AN ARGV. `-e VLLM_API_KEY` is bare, so docker
#: forwards the value from this shell's environment; the value itself comes
#: from `bench/82/gx10-2/secrets_read.py`, a parser that does not execute the
#: file. `set -x` is deliberately NOT used anywhere in here.
#:
#: DRY_RUN=1 prints the argv (with the key's PRESENCE, never its value) and
#: starts nothing: a script handed to another box is run by its author that
#: way first.
set -euo pipefail

NAME=hexapod-279-granite
PORT=18806
#: THE DERIVED IMAGE, not the stock one: v0.28.0 registers
#: /v1/audio/transcriptions and then refuses every file with
#: "Please install vllm[audio] for audio support". Dockerfile.audio adds
#: soundfile and librosa and nothing else, so the engine under test is still
#: stock v0.28.0.
IMAGE=hexapod-vllm-audio:v0.28.0
MODEL=ibm-granite/granite-speech-4.1-2b
REV=de575db64086f84fdc79da4932d1076e965bc546
#: A FRACTION OF THE 121.63 GiB UNIFIED POOL, not of a discrete card: the
#: live Tier B container and the TTS share it. 0.12 is ~14.6 GiB against a
#: 4.87 GB checkpoint -- room for the loader and the KV cache, and far from
#: anything the live units are using.
GMU=0.12

VLLM_API_KEY="$(/home/ryan/repos/Hexapod/.venv/bin/python -c \
  'import sys; sys.path.insert(0, "/home/ryan/repos/Hexapod/bench/82/gx10-2"); \
from secrets_read import yaml_api_key; sys.stdout.write(yaml_api_key())')"
export VLLM_API_KEY
if [ -z "${VLLM_API_KEY}" ]; then
  echo "no api key in ~/.config/hexapod/stt-api-key.yaml; refusing to serve an ASR engine with no key" >&2
  exit 1
fi
echo "key: present, ${#VLLM_API_KEY} chars (value never printed)"

#: `--gpus all` ONLY, no `--runtime nvidia`: that runtime is not
#: registered on this box and the daemon refuses the name. Read off the
#: LIVE container rather than assumed -- `docker inspect
#: tier-b-qwen36-a3b` reports Runtime `runc` with a gpu DeviceRequest.
ARGV=(docker run -d --name "$NAME" --gpus all --ipc=host
  -v /home/ryan/.cache/huggingface:/root/.cache/huggingface
  -p "127.0.0.1:${PORT}:8000"
  -e VLLM_API_KEY
  "$IMAGE"
  --model "$MODEL" --revision "$REV"
  --served-model-name granite-speech-4.1-2b
  --gpu-memory-utilization "$GMU"
  --max-model-len 4096)

if [ "${DRY_RUN:-0}" = "1" ]; then
  printf 'DRY_RUN argv:'; printf ' %q' "${ARGV[@]}"; printf '\n'
  exit 0
fi
"${ARGV[@]}"
