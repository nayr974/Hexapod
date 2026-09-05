#!/usr/bin/env bash
# Task 04 Part C: run the remaining full passes sequentially, 60 s idle between.
# One argument: the first pass index to run (1-based into PASSES below).
set -u
REPO=/home/ryan/Repos/Hexapod
R="$REPO/bench/04/runs"
PK_LIB=/home/ryan/build/parakeet.cpp/build/libparakeet.so
PK_M=/home/ryan/build/parakeet-models

# each line: <outdir>|<engine>|<env assignments, space separated>|<extra stream_feed args>
read -r -d '' PASSES <<'TBL' || true
parakeet_stream|parakeet_stream|PARAKEET_LIB=@LIB@ PARAKEET_MODEL=@PKM@/nemotron-3.5-asr-streaming-0.6b-f16.gguf PARAKEET_DEVICE=CUDA0 PARAKEET_LANG=en-US|
parakeet_stream-eou120m|parakeet_stream|PARAKEET_LIB=@LIB@ PARAKEET_MODEL=@PKM@/realtime_eou_120m-v1-f16.gguf PARAKEET_DEVICE=CUDA0 PARAKEET_LANG=|
parakeet_tdt|parakeet_tdt|PARAKEET_LIB=@LIB@ PARAKEET_TDT_MODEL=@PKM@/tdt-0.6b-v2-f16.gguf PARAKEET_DEVICE=CUDA0|
nemo|nemo|PY=/home/ryan/venvs/nemo/bin/python|--adapter-opt att_context=70,13
nemo-att70x1|nemo|PY=/home/ryan/venvs/nemo/bin/python|--adapter-opt att_context=70,1
nemo_canary|nemo_canary|PY=/home/ryan/venvs/nemo/bin/python|--adapter-opt source_lang=en --adapter-opt target_lang=en --adapter-opt task=asr --adapter-opt pnc=yes
onnx|onnx|PY=/home/ryan/venvs/onnx/bin/python|
onnx_parakeet_tdt|onnx_parakeet_tdt|PY=/home/ryan/venvs/onnx/bin/python|
ct2|ct2|PY=/home/ryan/venvs/ct2/bin/python|
nemo_speech_stream|nemo_speech_stream||
nemo_speech_stream-eou|nemo_speech_stream||--adapter-opt endpointing=1
nemo_speech_tdt|nemo_speech_tdt||
TBL

START="${1:-1}"
i=0
while IFS='|' read -r out eng envs extra; do
  [ -n "${out:-}" ] || continue
  i=$((i+1))
  [ "$i" -lt "$START" ] && continue
  envs="${envs//@LIB@/$PK_LIB}"; envs="${envs//@PKM@/$PK_M}"
  echo "===== [$(date -Is)] pass $i: $out (engine=$eng) ====="
  echo "      env: $envs   extra: $extra"
  ( eval "export $envs" 2>/dev/null || true
    bash "$R/drive.sh" "$eng" "$out" $extra ) > "$R/$out.drive.log" 2>&1
  rc=$?
  echo "      rc=$rc"
  # error rate check -> one rerun
  pct=$(grep -o 'err_pct=[0-9.]*' "$R/$out/post-pass.txt" 2>/dev/null | head -1 | cut -d= -f2)
  pct="${pct:-100}"
  bad=$(python3 -c "print(1 if float('$pct')>5.0 else 0)" 2>/dev/null || echo 1)
  if [ "$bad" = 1 ]; then
    echo "      ERROR RATE ${pct}% > 5% (or no summary) -> rerunning once"
    mv "$R/$out" "$R/$out.attempt1" 2>/dev/null
    mv "$R/$out.drive.log" "$R/$out.attempt1.drive.log" 2>/dev/null
    sleep 60
    ( eval "export $envs" 2>/dev/null || true
      bash "$R/drive.sh" "$eng" "$out" $extra ) > "$R/$out.drive.log" 2>&1
    echo "      rerun rc=$?"
  fi
  grep -E 'wall_s=|utterances=' "$R/$out/post-pass.txt" 2>/dev/null | sed 's/^/      /'
  echo "===== [$(date -Is)] pass $i done: $out ====="
  sleep 60
done <<< "$PASSES"
echo "ALL PASSES COMPLETE $(date -Is)"
