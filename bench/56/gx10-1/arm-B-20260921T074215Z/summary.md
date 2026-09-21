# Task 56 engine bench -- summary

Cells: p50 (worst; n kept/total). Worst = max for latencies, min for rates. Unclean rows are in raw.jsonl and excluded here. No recommendation.

| row | arm B |
|---|---|
| prefill tok/s @500 (quiet) | 1445 (worst 568; n 6/6) |
| prefill tok/s @2000 (quiet) | 1904 (worst 1510; n 5/6) |
| prefill tok/s @8000 (quiet) | 2388 (worst 2335; n 6/6) |
| request 1 TTFT ms (turn shape, 500 uncached) | 388 (worst 398; n 6/6) |
| request 2 TTFT ms (continuation) | 406 (worst 419; n 6/6) |
| decode tok/s (quiet) | 15.95 (worst 15.69; n 5/6) |
| decode tok/s (under the flood) | 12.37 (worst 12.34; n 4/6) |
| prefill tok/s @2000 (under the flood) | 1895 (worst 839; n 6/6) |
| in-window describe latency ms, prefill @2000 (under the flood) | 4963 (worst 5668; n 2 describes over 6 kept rows) |
| brain path: send->first clause ms (TEXT session; not eos-anchored) | 1381 (worst 7346; n 10/10) |
| KV pool tokens / concurrency (boot line) | 259871 / 1.98x at 131072 |
| block | 800 (boot line: 800) |
| MemAvailable at serve (MiB) | 25400.9 |
| P seal: cached by pass | item 1: [0, 16000, 16000]; item 2: [16000, 16000]; item 3: [16000, 16000]; item 4: [16000, 16000] |
| flood | CLIPS: 90 unspent 8-frame clips from /var/tmp/t56-clips/clips.json (28 skipped as spent); 26/26 describes ok, latency p50 3566.65 worst 5668.2 ms, prompt tokens [2296] |
| rows excluded by the keep rule | prefill_2000 1, decode 1, decode_flood 2 |
| could not measure | the results 46 chain's eos, attach and first-audio legs (a text session has no speech, no voice socket and takes the continuous path, one engine request). |

## Load-annotated table (decode and the brain path, all arms)

Two tables because production perception runs throughout (the brief pauses nothing) and every 17-22 s decode window absorbs at least one describe, so the strict keep rule, which holds for the short prefill and turn-shape windows, excludes every decode and brain row; those are reported in the load-annotated table instead, measured WITH the load their windows carried and saying how much.

Cells: p50 (worst; n), every row with a 200 / final, the keep rule NOT applied. Others = requests completed in the row's /metrics window besides its own (success delta - 1), per row in order. Describe p50 = latency of the describes whose send..complete overlaps the row's send..complete.

| row | arm | p50 (worst; n) | other requests completed in window, per row | in-window describe p50 ms |
|---|---|---|---|---|
| decode tok/s, production describes only (item 3) | B | 15.95 (worst 15.03; n 6) | [0, 0, 0, 0, 0, 1] | production, not measured by the bench |
| decode tok/s, under the bench's own flood (item 4) | B | 12.34 (worst 12.26; n 6) | [3, 3, 4, 5, 5, 3] | 3517 pooled (n 23); per row 3423, 3575, 3438, 3353, 3095, 3676 |
| brain TEXT turn send -> first delta ms (item 5, turns 2..N) | B | 508.8 (worst 884.1; n 9); cold (fresh bench session) turn 1: 6,599.0 | no /metrics deltas on item 5; other brain runs during each turn: [0, 0, 0, 0, 0, 0, 0, 0, 0] | production, not measured by the bench |
| brain TEXT turn send -> first clause ms (item 5, turns 2..N) | B | 1,358.3 (worst 2,367.1; n 9); cold (fresh bench session) turn 1: 7,346.3 | no /metrics deltas on item 5; other brain runs during each turn: [0, 0, 0, 0, 0, 0, 0, 0, 0] | production, not measured by the bench |
| brain-side gap ms: (send -> first delta) - engine TTFT (turns 2..N) | B | 80.2 (worst 460.7; n 9); cold (fresh bench session) turn 1: 127.1 [engine TTFT: the turn's model_gateway ledger row, via raw] | no /metrics deltas on item 5; other brain runs during each turn: [0, 0, 0, 0, 0, 0, 0, 0, 0] | production, not measured by the bench |
