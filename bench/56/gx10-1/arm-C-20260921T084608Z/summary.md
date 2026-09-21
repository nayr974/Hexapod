# Task 56 engine bench -- summary

Cells: p50 (worst; n kept/total). Worst = max for latencies, min for rates. Unclean rows are in raw.jsonl and excluded here. No recommendation.

| row | arm C |
|---|---|
| prefill tok/s @500 (quiet) | 1266 (worst 770; n 6/6) |
| prefill tok/s @2000 (quiet) | 1717 (worst 810; n 6/6) |
| prefill tok/s @8000 (quiet) | 940 (worst 634; n 6/6) |
| request 1 TTFT ms (turn shape, 500 uncached) | 424 (worst 553; n 6/6) |
| request 2 TTFT ms (continuation) | 495 (worst 511; n 6/6) |
| decode tok/s (quiet) | 15.79 (worst 15.21; n 6/6) |
| decode tok/s (under the flood) | 12.33 (worst 11.93; n 5/6) |
| prefill tok/s @2000 (under the flood) | 1573 (worst 838; n 5/6) |
| in-window describe latency ms, prefill @2000 (under the flood) | 3897 (worst 6548; n 5 describes over 5 kept rows) |
| brain path: send->first clause ms (TEXT session; not eos-anchored) | 1928 (worst 11874; n 10/10) |
| KV pool tokens / concurrency (boot line) | 531864 / 4.06x at 131072 |
| block | 800 (boot line: 800) |
| MemAvailable at serve (MiB) | 14135.5 |
| P seal: cached by pass | item 1: [0, 8800, 16000, 16000]; item 2: [16000, 16000]; item 3: [16000, 16000]; item 4: [16000, 16000] |
| flood | CLIPS: 42 unspent 8-frame clips from /var/tmp/t56-clips/clips.json (76 skipped as spent); 27/27 describes ok, latency p50 3066.8 worst 6547.9 ms, prompt tokens [2296] |
| rows excluded by the keep rule | decode_flood 1, prefill_flood_2000 1 |
| could not measure | the results 46 chain's eos, attach and first-audio legs (a text session has no speech, no voice socket and takes the continuous path, one engine request). |

## Load-annotated table (decode and the brain path, all arms)

Two tables because production perception runs throughout (the brief pauses nothing) and every 17-22 s decode window absorbs at least one describe, so the strict keep rule, which holds for the short prefill and turn-shape windows, excludes every decode and brain row; those are reported in the load-annotated table instead, measured WITH the load their windows carried and saying how much.

Cells: p50 (worst; n), every row with a 200 / final, the keep rule NOT applied. Others = requests completed in the row's /metrics window besides its own (success delta - 1), per row in order. Describe p50 = latency of the describes whose send..complete overlaps the row's send..complete.

| row | arm | p50 (worst; n) | other requests completed in window, per row | in-window describe p50 ms |
|---|---|---|---|---|
| decode tok/s, production describes only (item 3) | C | 15.79 (worst 15.21; n 6) | [0, 0, 0, 0, 0, 0] | production, not measured by the bench |
| decode tok/s, under the bench's own flood (item 4) | C | 12.23 (worst 10.61; n 6) | [4, 4, 3, 3, 3, 5] | 2998 pooled (n 21); per row 3021, 2987, 2961, 2993, 3128, 3958 |
| brain TEXT turn send -> first delta ms (item 5, turns 2..N) | C | 1,127.9 (worst 1,403.8; n 9); cold (fresh bench session) turn 1: 10,719.4 | no /metrics deltas on item 5; other brain runs during each turn: [0, 0, 0, 0, 0, 0, 0, 0, 0] | production, not measured by the bench |
| brain TEXT turn send -> first clause ms (item 5, turns 2..N) | C | 1,887.2 (worst 2,512.1; n 9); cold (fresh bench session) turn 1: 11,874.3 | no /metrics deltas on item 5; other brain runs during each turn: [0, 0, 0, 0, 0, 0, 0, 0, 0] | production, not measured by the bench |
| brain-side gap ms: (send -> first delta) - engine TTFT (turns 2..N) | C | 81.4 (worst 413.0; n 9); cold (fresh bench session) turn 1: 144.2 [engine TTFT: the turn's model_gateway ledger row, via raw] | no /metrics deltas on item 5; other brain runs during each turn: [0, 0, 0, 0, 0, 0, 0, 0, 0] | production, not measured by the bench |
