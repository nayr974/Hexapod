# 949: the raised-taste match, calibrated and closed

Planning closed the match on these numbers without running the bar. The bar
was 17 of 20 raising utterances matched and at most 2 of 20 near misses.
Decision 417 rules out cleaning the labels by hand. What lands from 949 is
the miner at the exchange's close alone. The match, its line and the
appraisal's `raised`/`on_raised` stay on review/949 at 828b3880c.

Rows, streamed read-only from gx10-1 to gx10-2 on 12-12 (~07:05Z), with no
speaker columns:
`ssh ryan@192.168.88.1 "nice -n 19 ionice -c3 sqlite3 -json 'file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro' \"<q>\""`,
where `<q>` was each of:
- `select key, json, updated_at from state where key='mind.taste'`
- `select id, ts, writer, source, json from ledger where source='taste'`
- `select id, ts, writer, session_id, turn_seq, role, text, source, run_id, speech_outcome, spoken_ms, chunks, superseded_by from turns where session_id='reachy'`

These went into a local migrated store. The depths are 947b's dry run
(`catch_up_947b_depth.rebuild` + `depth_state`), giving 172 standing tastes
(|felt| >= 0.05). The embedder is bge-small (`BgeSmallEmbedder.encode`), the
taste side without the query prefix. Cosine is the best over a taste's
vectors. The calibration scripts were scratch and were not kept. The tool is
review/949's `tools/replay_949_bar.py`; its `sources` mode gave 213 vectors
for 172 tastes, all from exchanges.

- Negatives: 500 of his turns from the last 30 days (`source IN ('voice','web')`),
  random seed 1, none of them a vector's source text.
- Positives: 150 of his turns naming exactly one taste label's distinctive
  word, random seed 2. "Right" means that label's taste was the best match.

| vectors made of | negatives over 0.80 | positives right at 0.80 |
|---|---|---|
| label + his words that drew it (as built) | 11/500 | 6/150 |
| label + its own reacting line | 0/500 (2/500 at 0.78) | 0/150 (2 at 0.78) |
| label alone | 16/500 | 19/150 |
| label + reacting line + his words | 1/500 | 0/150 |
| label and label + his words | 21/500 | 21/150 |
| label and label + reacting line | 16/500 | 19/150 |

With the query prefix on his side, as built, it was 10/500 against 2/150 at
0.78. No floor between 0.56 and 0.85 separates them in any variant. The
label-only false positives are junk labels: "a good morning" scored 0.94 on
"Good morning.", "you" 0.85 on "What your", and "that sentence" 0.83.

Latency (gx10-2, 2 threads, `encode` alone): 7 to 20 characters take 2.6 to
3.7 ms at the median, 40 to 70 characters take 4.0 to 5.1 ms, and the query
prefix adds 1.5 to 1.8 ms.
