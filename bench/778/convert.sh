#!/bin/bash
# 778: the conversions. Run from the source checkout; logs to convert.log.
set -euo pipefail
S=/tmp/claude-1000/-home-ryan/e4d14523-303e-4486-b396-5ac43f029c2b/scratchpad/778
cd "$S/src"
export HF_HUB_DISABLE_TELEMETRY=1
run() {  # repo rev outtype outfile
  echo "MemAvailable $(awk '/MemAvailable/{printf "%.1f", $2/1048576}' /proc/meminfo) GiB; $1@$2 --outtype $3"
  /usr/bin/time -v "$S/cvenv/bin/python" convert_model.py "$1" --revision "$2" --outtype "$3" \
      --cache-dir "$S/hf" --outfile "$S/out/$4" 2>&1 | grep -E "^\[convert\]|Elapsed|Maximum resident"
  echo "MemAvailable after $(awk '/MemAvailable/{printf "%.1f", $2/1048576}' /proc/meminfo) GiB"
}
mkdir -p "$S/out"
STREAM=nvidia/nemotron-speech-streaming-en-0.6b; SREV=ebe59e5a817142986528bbbee5dba8db7b38ed50
PARA=nvidia/parakeet-tdt-0.6b-v2; PREV=c00e38779b028d48624b08ab3d9909952db43901
run $STREAM $SREV q8_0 nemotron-speech-streaming-en-0.6b.q8_0.spm.gguf
run $STREAM $SREV f16  nemotron-speech-streaming-en-0.6b.f16.gguf
run $PARA   $PREV f16  parakeet-tdt-0.6b-v2.f16.gguf
"$S/cvenv/bin/python" --version
