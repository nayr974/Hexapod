679 (2), gx10-1 read-only, 2026-11-28, his voice replies since 18:29Z (session reachy).
  ssh ryan@192.168.88.1 'timeout 120 python3 -' < q_rows.py  > rows.jsonl   (tts_trace, decode_pacing, turn_cut, speech_outcome_set)
  ssh ryan@192.168.88.1 'timeout 120 python3 -' < q_turns.py > rows2.jsonl  (stream_turn model_gateway rows, assistant turns)
  both open the store as sqlite3.connect("file:...hexapod.db?mode=ro", uri=True), indexed (source, ts) / turns_ts only.
handover.out = .venv/bin/python -I handover.py <Qwen3.8-Flash-Next-NVFP4 tokenizer.json> (raw exports not committed).
tag_cost = tokens of request 2's text ahead of clause 1's first spoken character (that tokenizer) x request 2's own
per-token time ((total_ms - ttft_ms)/(completion_tokens - 1)); the store has no per-delta times (679 adds them:
clause 1's t_first_delta_ms / t_first_word_ms on the tts_trace row). dry_model = clause 1's first chunk minus the Pi's run-out
modelled from clause 0's chunk send times (679's handovers "boundary" rows now record it at the send).
