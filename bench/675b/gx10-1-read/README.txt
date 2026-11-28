675b (4), gx10-1 read-only, 2026-11-28. Each query ran as
  ssh ryan@192.168.88.1 'timeout 120 sqlite3 "file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"' < q_X.sql > X
q_tts.sql -> tts.jsonl (23 tts_trace rows, 08:05:17Z-08:14:28Z), q_tierb.sql -> tierb.tsv (non-warm
model_gateway rows since 07:58Z), q_sept.sql -> sept.out (September head trims over 990 ms).
inflight.out = python3 -I inflight.py tts.jsonl tierb.tsv (raw exports not committed).
