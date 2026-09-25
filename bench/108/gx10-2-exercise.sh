#!/bin/sh
# Task 108 A.1: exercise the live TTS beside the resident second pass, so the
# hour of 1 Hz record shows the two together rather than the second pass idle.
# One short synthesis every 2 minutes for an hour: normal service use, not a
# load. The TTS key is read by the python helper, never placed on an argv.
for i in $(seq 1 30); do
  /home/ryan/repos/Hexapod/.venv/bin/python - <<'PY'
import sys, time
sys.path.insert(0, "/home/ryan/repos/Hexapod/bench/82/gx10-2")
import b1_build_utterances as b82
t0 = time.monotonic()
try:
    n = len(b82.render("Checking the voice path."))
    print(f"{time.strftime('%H:%M:%SZ', time.gmtime())} tts ok {n} bytes "
          f"{(time.monotonic()-t0)*1000:.0f} ms")
except Exception as e:
    print(f"{time.strftime('%H:%M:%SZ', time.gmtime())} tts FAILED {type(e).__name__}: {e}")
PY
  sleep 120
done
