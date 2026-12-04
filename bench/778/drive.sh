#!/bin/bash
# 778 driver: one stand-in at a time on 127.0.0.1:18878, each phase under the
# bench guard, rerun from the start if refused or stopped.
S=/tmp/claude-1000/-home-ryan/e4d14523-303e-4486-b396-5ac43f029c2b/scratchpad/778
BIN=/home/ryan/build/nemo-speech/nemo-speech-0.1.0-linux-aarch64-cuda13/bin/nemo-speech
M=/home/ryan/build/nemo-speech/models/nvidia
PY=/home/ryan/repos/Hexapod/.venv/bin/python
PORT=18878
cd "$S"
mem() { awk '/MemAvailable/{printf "%.1f", $2/1048576}' /proc/meminfo; }

phase() {  # mode label out
  for i in $(seq 1 120); do
    if "$PY" -I bench778.py "$S" "$1" "$PORT" "$2" "$S/raw/$3" > "$S/raw/$3.log" 2>&1; then
      echo "$(date -u +%FT%TZ) $2 $1 done: $(tail -1 "$S/raw/$3.log")"; return 0; fi
    echo "$(date -u +%FT%TZ) $2 $1 try $i: $(tail -1 "$S/raw/$3.log")"; sleep 60
  done
  return 1
}

serve() {  # label gguf extra-args...
  local label=$1 gguf=$2; shift 2
  local m; m=$(mem)
  if awk "BEGIN{exit !($m < 27)}"; then echo "STOP: MemAvailable $m GiB before $label"; exit 3; fi
  systemd-run --user --unit=stt778-standin --collect -p WorkingDirectory="$S" \
    "$BIN" serve --host 127.0.0.1 --port $PORT --no-ui --asr-model "$gguf" --device cuda:0 "$@" >/dev/null
  timeout 120 bash -c "until curl -sf http://127.0.0.1:$PORT/ready >/dev/null; do sleep 1; done"
  local pid; pid=$(systemctl --user show -p MainPID --value stt778-standin.service)
  echo "$(date -u +%FT%TZ) $label up: pid $pid MemAvailable $(mem) GiB gpu $(nvidia-smi --query-compute-apps=pid,used_memory --format=csv,noheader | awk -F', ' -v p=$pid '$1==p{print $2}')"
}

loaded() {  # label
  local pid; pid=$(systemctl --user show -p MainPID --value stt778-standin.service)
  echo "$(date -u +%FT%TZ) $1 after run: MemAvailable $(mem) GiB gpu $(nvidia-smi --query-compute-apps=pid,used_memory --format=csv,noheader | awk -F', ' -v p=$pid '$1==p{print $2}')"
}

down() { systemctl --user stop stt778-standin; sleep 2; }

mkdir -p raw
P=$M/parakeet-tdt-0.6b-v2/c00e38779b028d48624b08ab3d9909952db43901
N=$M/nemotron-speech-streaming-en-0.6b/ebe59e5a817142986528bbbee5dba8db7b38ed50

serve para-q8 $P/parakeet-tdt-0.6b-v2.q8_0.gguf; phase second para-q8 second_para-q8.jsonl; loaded para-q8; down
serve para-f16 $P/parakeet-tdt-0.6b-v2.f16.gguf; phase second para-f16 second_para-f16.jsonl; loaded para-f16; down
for b in q8:nemotron-speech-streaming-en-0.6b.q8_0.gguf q8spm:nemotron-speech-streaming-en-0.6b.q8_0.spm.gguf f16:nemotron-speech-streaming-en-0.6b.f16.gguf; do
  lab=stream-${b%%:*}; f=${b#*:}
  serve $lab $N/$f --asr.batching.enabled=false
  phase stream $lab stream_$lab.jsonl
  if [ "$lab" != stream-q8 ]; then phase boost $lab boost_$lab.jsonl; fi
  loaded $lab
  inv=$(systemctl --user show -p InvocationID --value stt778-standin.service)
  journalctl --user _SYSTEMD_INVOCATION_ID=$inv --no-pager -o cat | grep -E "^\[asr\]" > raw/serverlog_$lab.txt
  down
done
echo "ALL DONE $(date -u +%FT%TZ)"
