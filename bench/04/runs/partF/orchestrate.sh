#!/usr/bin/env bash
# Task 04 Part F: the seven engines over the two far-field corpora, unpaced.
#
#   bash bench/04/runs/partF/orchestrate.sh [FIRST_PASS_INDEX]
#
# One pass per (engine, corpus), sequential, 30 s idle between. Every pass is
# `bench/04/runs/drive.sh` — i.e. `run_pass.sh` with a /health check on both
# vLLM tiers either side — with MANIFEST pointed at a Part F manifest and
# `--no-pace --gap 0` handed through to stream_feed.py, because Part F reports
# **WER only** and carries its latency columns over from Part C's paced
# passes. Output goes to bench/04/runs/partF/<corpus>/<engine>/.
#
# After each pass: wer-full.csv is copied to per_utt.csv (the name the brief
# uses) and, for VOiCES, wer_by_group.py writes wer-by-group.md with the
# per-room / per-distractor / per-mic tables.
set -u
REPO=/home/ryan/Repos/Hexapod
B4="$REPO/bench/04"
R="$B4/runs"
F="$R/partF"
PK_LIB=/home/ryan/build/parakeet.cpp/build/libparakeet.so
PK_M=/home/ryan/build/parakeet-models
VOICES="$B4/corpus-far/voices/manifest.tsv"
SLURP="$B4/corpus-far/slurp/manifest.tsv"

# <engine>|<env assignments>|<extra stream_feed args>
read -r -d '' ENGINES <<'TBL' || true
parakeet_stream|PARAKEET_LIB=@LIB@ PARAKEET_MODEL=@PKM@/nemotron-3.5-asr-streaming-0.6b-f16.gguf PARAKEET_DEVICE=CUDA0 PARAKEET_LANG=en-US|
nemo_speech_stream||
nemo|PY=/home/ryan/venvs/nemo/bin/python|--adapter-opt att_context=70,13
nemo_speech_tdt||
parakeet_tdt|PARAKEET_LIB=@LIB@ PARAKEET_TDT_MODEL=@PKM@/tdt-0.6b-v2-f16.gguf PARAKEET_DEVICE=CUDA0|
nemo_canary|PY=/home/ryan/venvs/nemo/bin/python|--adapter-opt source_lang=en --adapter-opt target_lang=en --adapter-opt task=asr --adapter-opt pnc=yes
ct2|PY=/home/ryan/venvs/ct2/bin/python|
TBL

START="${1:-1}"
i=0
echo "===== PART F START $(date -Is) ====="
while IFS='|' read -r eng envs extra; do
  [ -n "${eng:-}" ] || continue
  envs="${envs//@LIB@/$PK_LIB}"; envs="${envs//@PKM@/$PK_M}"
  for corpus in voices slurp; do
    i=$((i+1))
    [ "$i" -lt "$START" ] && continue
    case "$corpus" in
      voices) MAN="$VOICES" ;;
      slurp)  MAN="$SLURP" ;;
    esac
    out="partF/$corpus/$eng"
    echo "===== [$(date -Is)] pass $i: $out ====="
    echo "      env: $envs   extra: $extra --no-pace --gap 0"
    T0=$(date +%s)
    ( eval "export $envs" 2>/dev/null || true
      export MANIFEST="$MAN"
      bash "$R/drive.sh" "$eng" "$out" $extra --no-pace --gap 0 ) \
      > "$F/$corpus-$eng.drive.log" 2>&1
    rc=$?
    T1=$(date +%s)
    echo "      rc=$rc wall_s=$((T1-T0))"
    D="$R/$out"
    [ -f "$D/wer-full.csv" ] && cp "$D/wer-full.csv" "$D/per_utt.csv"
    if [ "$corpus" = voices ] && [ -f "$D/per_utt.csv" ]; then
      python3 "$B4/corpus-far/wer_by_group.py" --per-utt "$D/per_utt.csv" \
        --manifest "$MAN" --group room --group distractor --group mic \
        --title "$eng, VOiCES, unpaced" --out "$D/wer-by-group.md" \
        > /dev/null 2>&1 || echo "      wer_by_group FAILED"
    fi
    grep -E 'wall_s=|utterances=' "$D/post-pass.txt" 2>/dev/null | sed 's/^/      /'
    grep -h SUMMARY "$D/wer-full.txt" 2>/dev/null | sed 's/^/      full  /'
    grep -h SUMMARY "$D/wer-under8s.txt" 2>/dev/null | sed 's/^/      u8s   /'
    echo "===== [$(date -Is)] pass $i done: $out ====="
    sleep 30
  done
done <<< "$ENGINES"
echo "===== PART F UNPACED PASSES COMPLETE $(date -Is) ====="
