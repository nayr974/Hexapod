Brief 694 bench: MODELLED, not measured. gx10-1 store read-only, session reachy,
ledger rows from 2026-11-28T22:08Z to the read (2026-11-29, last row ~18:51Z):
99 tts_trace, 100 body.speaker, 89 late_context, 515 turn_marks; tree w694 over 7be09e283.

  ssh ryan@192.168.88.1 'timeout 120 python3 -' < q3.py > dump.json   (tts_trace, body.speaker, late_context, turn_marks)
  ssh ryan@192.168.88.1 'timeout 120 python3 -' < q4.py > mg.json     (model_gateway late_context calls)
  ssh ryan@192.168.88.1 'timeout 120 python3 -' < q6.py > runs.json   (runs states of the 12 yielded runs)
  git show 7be09e283:brain/src/brain/gateway_voice/cushion.py > OLD.py
  OLD_CUSHION=OLD.py PYTHONPATH=... python3 bench/694/model.py dump.json {old|new|notrim}
  python3 bench/694/paired.py ;  python3 bench/694/fold.py dump.json mg.json runs.json

The model: each clause's engine arrivals are rebuilt from the trace's sent times
(pieces within 5 ms are one release; a release ending a cushion hold started at
the hold's start, its pieces spread between); the arm's DryCushion is run on them
with a Pi that plays at 1x from its first byte, the gateway's pauses included.
A dry is a gap > 10 ms ended by a piece that is not its clause's first. Sent
times as stored give 92 dries in 63 of 99 (planning's 91/63); the rebuilt
arrivals under the OLD rules give 79 in 60, so the model is ~14% short.
First voice: the stored first_delta_to_first_audible_ms (median 1173, n=98)
shifted by the arm's change to clip 0's first audible sample.
