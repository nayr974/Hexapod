#!/usr/bin/env bash
# Task 82 Part A, instrument 2: which of the eight endpointer paths committed
# each turn, and the LIVE value of the VAD hold -- both read out of the brain's
# own log, because NEITHER IS IN THE STORE.
#
# NEVER PRINTS A LINE OF THE LOG. The log holds Ryan's transcripts
# (`session.py:3650` logs the final's text with %r). Every command below emits
# an INTEGER or a DURATION and nothing else: `grep -c`, and one `grep -oE` that
# captures only the two float fields of the VAD's own speech_end line.
#
# Run:  bash bench/82/gx10-1/a2_finalize_paths.sh
set -u
L=/home/ryan/.local/state/hexapod/log/brain.log

echo "log: $L"
echo "first line timestamp: $(head -1 "$L" | cut -c1-23)"
echo "last  line timestamp: $(tail -1 "$L" | cut -c1-23)"
echo "(format is app.py:4707 \"%(asctime)s %(levelname)-7s %(name)s: %(message)s\","
echo " so cut -c1-23 is the timestamp and nothing else)"
echo

echo "== 1. THE EIGHT PATHS (turn_end.py:107-116 REASONS), whole log =="
printf '   %-24s %8s\n' path count
for r in "silence:" "fallback_timer" "engine_eou" "max_silence" "max_speech" \
         "partial_stall" "client_commit" "engine_send_failed"; do
  printf '   %-24s %8s\n' "$r" "$(grep -c -F "turn ended ($r" "$L")"
done
printf '   %-24s %8s\n' "TOTAL" "$(grep -c -F 'turn ended (' "$L")"
echo

echo "== 2. THE SAME, PER DAY, over the window the admission rows cover =="
printf '   %-12s %9s %14s %15s %12s %11s %8s\n' day silence partial_stall fallback_timer max_silence max_speech total
for d in 2026-09-19 2026-09-20 2026-09-21 2026-09-22 2026-09-23 2026-09-24; do
  printf '   %-12s %9s %14s %15s %12s %11s %8s\n' "$d" \
    "$(grep -cE "^$d .*turn ended \(silence:" "$L")" \
    "$(grep -cE "^$d .*turn ended \(partial_stall" "$L")" \
    "$(grep -cE "^$d .*turn ended \(fallback_timer" "$L")" \
    "$(grep -cE "^$d .*turn ended \(max_silence" "$L")" \
    "$(grep -cE "^$d .*turn ended \(max_speech" "$L")" \
    "$(grep -cE "^$d .*turn ended \(" "$L")"
done
echo

echo "== 3. THE LIVE min_silence_s, read off the string the ENDPOINTER ITSELF formats =="
echo "   turn_end.py:417   reason = f\"silence:{self.min_silence_s:.2f}\""
for v in 0.25 0.30 0.35 0.40 0.45 0.50 0.60 0.70 0.80; do
  printf '   silence:%-6s %8s\n' "$v" "$(grep -c -F "turn ended (silence:$v)" "$L")"
done
echo

echo "== 4. THE LIVE VAD HOLD AS THE VAD MEASURES IT =="
echo "   turn_end.py:391-397 logs 'VAD speech_end at audio A s (end of speech B s, ...)'"
echo "   and A - B is \`VadEvent.silence_s\` = _silence_run/16000, the quantity"
echo "   session.py:1564 subtracts to make the \`speech_end\` mark."
echo "   seconds  count"
grep -oE "VAD speech_end at audio [0-9]+\.[0-9]+ s \(end of speech [0-9]+\.[0-9]+ s" "$L" \
  | grep -oE "[0-9]+\.[0-9]+" | paste - - \
  | awk '{printf "%.3f\n", $1-$2}' | sort | uniq -c | sort -rn | head -6 \
  | awk '{printf "   %7s  %s\n", $2, $1}'
echo "   total speech_end events: $(grep -c -F 'VAD speech_end at audio' "$L")"
