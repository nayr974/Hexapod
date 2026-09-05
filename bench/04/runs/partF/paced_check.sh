#!/usr/bin/env bash
# Task 04 Part F, step 3: does feeding faster than real time change what the
# streaming engines transcribe?
#
#   bash bench/04/runs/partF/paced_check.sh
#
# The three streaming engines are re-run over the 20-file VOiCES subset
# (bench/04/runs/partF/voices-subset20.ids, seed 20260905, balanced 5/5/5/5
# rooms, 5/5/5/5 distractors, 10/10 mics) **at real-time pace, --gap 1.0** —
# the Part C feeding regime — and each transcript is compared with the same
# id's transcript from the unpaced full-VOiCES pass, after wer.py's
# normalisation. Output: bench/04/runs/partF/voices-paced20/<engine>/ and
# bench/04/runs/partF/paced-check.md.
set -u
REPO=/home/ryan/Repos/Hexapod
B4="$REPO/bench/04"
R="$B4/runs"
F="$R/partF"
PK_LIB=/home/ryan/build/parakeet.cpp/build/libparakeet.so
PK_M=/home/ryan/build/parakeet-models
VOICES="$B4/corpus-far/voices/manifest.tsv"
IDS="$F/voices-subset20.ids"

read -r -d '' ENGINES <<'TBL' || true
parakeet_stream|PARAKEET_LIB=@LIB@ PARAKEET_MODEL=@PKM@/nemotron-3.5-asr-streaming-0.6b-f16.gguf PARAKEET_DEVICE=CUDA0 PARAKEET_LANG=en-US|python3|
nemo_speech_stream||python3|
nemo|PY=/home/ryan/venvs/nemo/bin/python|/home/ryan/venvs/nemo/bin/python|--adapter-opt att_context=70,13
TBL

echo "===== PACED CHECK START $(date -Is) ====="
while IFS='|' read -r eng envs py extra; do
  [ -n "${eng:-}" ] || continue
  envs="${envs//@LIB@/$PK_LIB}"; envs="${envs//@PKM@/$PK_M}"
  out="$F/voices-paced20/$eng"
  mkdir -p "$out"
  echo "===== [$(date -Is)] paced20: $eng ====="
  T0=$(date +%s)
  ( eval "export $envs" 2>/dev/null || true
    "$py" "$B4/stream_feed.py" --engine "$eng" --manifest "$VOICES" \
      --limit-ids "$IDS" --gap 1.0 --out "$out" --hyp-out "$out/hyps.tsv" \
      $extra ) > "$out/stream_feed.log" 2>&1
  rc=$?
  T1=$(date +%s)
  echo "      rc=$rc wall_s=$((T1-T0))"
  tail -6 "$out/stream_feed.log" | sed 's/^/      /'
done <<< "$ENGINES"
echo "===== PACED CHECK RUNS COMPLETE $(date -Is) ====="

python3 "$F/compare_paced.py" \
    --ids "$IDS" \
    --paced-root "$F/voices-paced20" \
    --unpaced-root "$F/voices" \
    --engines parakeet_stream nemo_speech_stream nemo \
    --out "$F/paced-check.md"
