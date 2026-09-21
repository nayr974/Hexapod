# Task 56 engine bench -- summary

Cells: p50 (worst; n kept/total). Worst = max for latencies, min for rates. Unclean rows are in raw.jsonl and excluded here. No recommendation.

| row | arm A |
|---|---|
| prefill tok/s @500 (quiet) | 1509 (worst 612; n 6/6) |
| prefill tok/s @2000 (quiet) | 1983 (worst 1583; n 6/6) |
| prefill tok/s @8000 (quiet) | 2346 (worst 2334; n 6/6) |
| request 1 TTFT ms (turn shape, 500 uncached) | 375 (worst 381; n 6/6) |
| request 2 TTFT ms (continuation) | 404 (worst 418; n 5/6) |
| decode tok/s (quiet) | 23.43 (worst 22.67; n 6/6) |
| decode tok/s (under the flood) | 17.52 (worst 15.82; n 4/6) |
| prefill tok/s @2000 (under the flood) | 1453 (worst 733; n 6/6) |
| in-window describe latency ms, prefill @2000 (under the flood) | 3489 (worst 4016; n 4 describes over 6 kept rows) |
| brain path: send->first clause ms (TEXT session; not eos-anchored) | 1293 (worst 3640; n 9/10) |
| KV pool tokens / concurrency (boot line) | 340938 / 2.6x at 131072 |
| block | 800 (boot line: 800) |
| MemAvailable at serve (MiB) | 25590.5 |
| P seal: cached by pass | item 1: [0, 16000, 16000]; item 2: [16000, 16000]; item 3: [16000, 16000]; item 4: [16000, 16000] |
| flood | CLIPS: 64 unspent 8-frame clips from /var/tmp/t56-clips/clips.json (54 skipped as spent); 22/22 describes ok, latency p50 3270.1 worst 4015.6 ms, prompt tokens [2296] |
| rows excluded by the keep rule | turn_req2 1, decode_flood 2 |
| could not measure | the results 46 chain's eos, attach and first-audio legs (a text session has no speech, no voice socket and takes the continuous path, one engine request). |

## Load-annotated table (decode and the brain path, all arms)

Two tables because production perception runs throughout (the brief pauses nothing) and every 17-22 s decode window absorbs at least one describe, so the strict keep rule, which holds for the short prefill and turn-shape windows, excludes every decode and brain row; those are reported in the load-annotated table instead, measured WITH the load their windows carried and saying how much.

Cells: p50 (worst; n), every row with a 200 / final, the keep rule NOT applied. Others = requests completed in the row's /metrics window besides its own (success delta - 1), per row in order. Describe p50 = latency of the describes whose send..complete overlaps the row's send..complete.

| row | arm | p50 (worst; n) | other requests completed in window, per row | in-window describe p50 ms |
|---|---|---|---|---|
| decode tok/s, production describes only (item 3) | A | 23.43 (worst 22.67; n 6) | [0, 0, 0, 0, 0, 0] | production, not measured by the bench |
| decode tok/s, under the bench's own flood (item 4) | A | 17.46 (worst 15.82; n 6) | [4, 2, 2, 3, 2, 3] | 3266 pooled (n 15); per row 3093, 3154, 3126, 3432, 3299, 3216 |
| brain TEXT turn send -> first delta ms (item 5, turns 2..N) | A | 676.4 (worst 760.1; n 9); cold (fresh bench session) turn 1: 3,381.7 | no /metrics deltas on item 5; other brain runs during each turn: [0, 0, 0, 0, 0, 0, 0, 0, 0] | production, not measured by the bench |
| brain TEXT turn send -> first clause ms (item 5, turns 2..N) | A | 1,287.3 (worst 1,459.4; n 8); cold (fresh bench session) turn 1: 3,640.5 | no /metrics deltas on item 5; other brain runs during each turn: [0, 0, 0, 0, 0, 0, 0, 0, 0] | production, not measured by the bench |
| brain-side gap ms: (send -> first delta) - engine TTFT (turns 2..N) | A | 300.5 (worst 390.3; n 9); cold (fresh bench session) turn 1: 370.4 [engine TTFT: the turn's model_gateway ledger row, via raw] | no /metrics deltas on item 5; other brain runs during each turn: [0, 0, 0, 0, 0, 0, 0, 0, 0] | production, not measured by the bench |
