#!/usr/bin/env bash
#: Brief 285 step 5: one Granite arm, on the live unit's own port, so the
#: arms and the unit measure the same address and the same wire.
#:
#: THIS IS A BENCH SCRIPT AND NOT THE UNIT. `deploy/gx10-2/stt-granite.service`
#: is what ships; this exists because each lever in step 5 needs a DIFFERENT
#: serving argv and the box has room for exactly one Granite at a time
#: (~19 GiB of the unified pool beside Tier B's 39.9 GiB). So the caller
#: stops the unit, runs an arm here, stops it, and starts the unit again.
#: The stock arm's argv below is byte-comparable with the unit's: the only
#: differences are the container NAME and whatever `$@` adds.
#:
#: THE LIVE UNITS ARE NOT TOUCHED. `stt-nemo-speech` (:18801),
#: `stt-second-pass` (:18804), `tts-qwen3-vc` (:8013) and the
#: `tier-b-qwen36-a3b` container keep running throughout.
#:
#: ONE ADDRESS. `--network host` with vLLM's `--host 192.168.88.3`, the same
#: mechanism the unit and `tier-b-qwen36-a3b.service` use. Never 0.0.0.0.
#:
#: THE KEY NEVER REACHES AN ARGV. The value comes from
#: `bench/82/gx10-2/secrets_read.py`, a parser that does not execute the
#: file; `-e VLLM_API_KEY` is BARE, so docker forwards the value from this
#: shell's environment. `set -x` is deliberately not used anywhere in here.
#:
#: DRY_RUN=1 prints the argv (with the key's PRESENCE, never its value) and
#: starts nothing: a script is run by its author that way before it runs for
#: real.
#:
#: Usage:  [DRY_RUN=1] serve_arm.sh <arm-name> [extra vllm flags...]
set -euo pipefail

ARM="${1:?usage: serve_arm.sh <arm-name> [extra vllm flags...]}"
shift || true
NAME="hexapod-285-granite-${ARM}"
BIND=192.168.88.3
PORT=18806
IMAGE=hexapod-vllm-audio:v0.28.0
MODEL=ibm-granite/granite-speech-4.1-2b
REV=de575db64086f84fdc79da4932d1076e965bc546
#: 279's value, and the unit's. The brief says "GMU as 279 ran it".
GMU=0.12

VLLM_API_KEY="$(/home/ryan/repos/Hexapod/.venv/bin/python -I -c \
  'import sys; sys.path.insert(0, "/home/ryan/build/wt-269/bench/82/gx10-2"); \
from secrets_read import yaml_api_key; sys.stdout.write(yaml_api_key())')"
export VLLM_API_KEY
if [ -z "${VLLM_API_KEY}" ]; then
  echo "no api key in ~/.config/hexapod/stt-api-key.yaml; refusing to serve an ASR engine with no key" >&2
  exit 1
fi
echo "key: present, ${#VLLM_API_KEY} chars (value never printed)"

ARGV=(docker run -d --name "$NAME"
  --gpus all --network host --ipc host
  --memory 40g --memory-swap 40g
  -e HF_HUB_OFFLINE=1 -e TRANSFORMERS_OFFLINE=1
  -e VLLM_API_KEY
  -e HF_HOME=/root/.cache/huggingface
  -v /home/ryan/.cache/huggingface:/root/.cache/huggingface
  -v /home/ryan/.cache/vllm:/root/.cache/vllm
  "$IMAGE"
  --model "$MODEL" --revision "$REV"
  --served-model-name granite-speech-4.1-2b
  --host "$BIND" --port "$PORT"
  --gpu-memory-utilization "$GMU"
  --max-model-len 4096
  "$@")

if [ "${DRY_RUN:-0}" = "1" ]; then
  printf 'DRY_RUN argv:'; printf ' %q' "${ARGV[@]}"; printf '\n'
  exit 0
fi
"${ARGV[@]}"
