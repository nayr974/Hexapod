#!/bin/bash
# 778b driver: the rebuilt streaming q8_0 + tokenizer on 127.0.0.1:18878, one
# stand-in per arm, every arm fed at real time under the bench guard.
# Arms: R = 1, 6 and -1 (the model max; its log line names the value)
# at boost 0, then boosts 1, 2, 3 at R = 1.
S=/tmp/claude-1000/-home-ryan/e4d14523-303e-4486-b396-5ac43f029c2b/scratchpad/778b
BIN=/home/ryan/build/nemo-speech/nemo-speech-0.1.0-linux-aarch64-cuda13/bin/nemo-speech
F=/home/ryan/build/nemo-speech/models/nvidia/nemotron-speech-streaming-en-0.6b/ebe59e5a817142986528bbbee5dba8db7b38ed50/nemotron-speech-streaming-en-0.6b.q8_0.spm.gguf
PY=/home/ryan/repos/Hexapod/.venv/bin/python
PORT=18878
cd "$S"; mkdir -p raw
mem() { awk '/MemAvailable/{printf "%.1f", $2/1048576}' /proc/meminfo; }

arm() {  # label R boost
  local m; m=$(mem)
  if awk "BEGIN{exit !($m < 27)}"; then echo "STOP: MemAvailable $m GiB before $1"; exit 3; fi
  systemd-run --user --unit=stt778b-standin --collect -p WorkingDirectory="$S" \
    "$BIN" serve --host 127.0.0.1 --port $PORT --no-ui --asr-model "$F" --device cuda:0 \
    --asr.batching.enabled=false --asr.streaming.rnnt_right_context=$2 >/dev/null
  timeout 120 bash -c "until curl -sf http://127.0.0.1:$PORT/ready >/dev/null; do sleep 1; done"
  local pid inv; pid=$(systemctl --user show -p MainPID --value stt778b-standin.service)
  inv=$(systemctl --user show -p InvocationID --value stt778b-standin.service)
  echo "$(date -u +%FT%TZ) $1 up: R=$2 boost=$3 MemAvailable $(mem) GiB gpu $(nvidia-smi --query-compute-apps=pid,used_memory --format=csv,noheader | awk -F', ' -v p=$pid '$1==p{print $2}')"
  for i in $(seq 1 120); do
    if BOOST=$3 "$PY" -I bench778b.py "$S" stream $PORT "$1" "$S/raw/arm_$1.jsonl" > "$S/raw/arm_$1.log" 2>&1; then
      echo "$(date -u +%FT%TZ) $1 done: $(tail -1 "$S/raw/arm_$1.log")"; break; fi
    echo "$(date -u +%FT%TZ) $1 try $i: $(tail -1 "$S/raw/arm_$1.log")"; sleep 60
  done
  journalctl --user _SYSTEMD_INVOCATION_ID=$inv --no-pager -o cat | grep -E "^\[asr\]" > raw/serverlog_$1.txt
  systemctl --user stop stt778b-standin; sleep 2
}

arm R1 1 0
arm R6 6 0
arm Rmax -1 0
arm R1-b1 1 1
arm R1-b2 1 2
arm R1-b3 1 3
echo "ALL DONE $(date -u +%FT%TZ)"
