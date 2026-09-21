# Task 56 engine bench -- summary

Cells: p50 (worst; n kept/total). Worst = max for latencies, min for rates. Unclean rows are in raw.jsonl and excluded here. No recommendation.

| row | arm D |
|---|---|
| prefill tok/s @500 (quiet) | 1472 (worst 1411; n 5/6) |
| prefill tok/s @2000 (quiet) | 2094 (worst 1588; n 6/6) |
| prefill tok/s @8000 (quiet) | 2066 (worst 1850; n 6/6) |
| request 1 TTFT ms (turn shape, 500 uncached) | 370 (worst 373; n 6/6) |
| request 2 TTFT ms (continuation) | 451 (worst 476; n 5/6) |
| decode tok/s (quiet) | n 0/6 |
| decode tok/s (under the flood) | n 0/6 |
| prefill tok/s @2000 (under the flood) | 2023 (worst 1654; n 6/6) |
| in-window describe latency ms, prefill @2000 (under the flood) | 3785 (worst 4070; n 4 describes over 6 kept rows) |
| brain path: send->first clause ms (TEXT session; not eos-anchored) | n 0/10 |
| KV pool tokens / concurrency (boot line) | 459888 / 3.51x at 131072 |
| block | 800 (boot line: 800) |
| MemAvailable at serve (MiB) | 9343.4 |
| P seal: cached by pass | item 1: [0, 8800, 16000, 16000]; item 2: [16000, 16000]; item 3: [16000, 16000]; item 4: [16000, 16000] |
| flood | CLIPS: 118 unspent 8-frame clips from /var/tmp/t56-clips/clips.json (0 skipped as spent); 28/28 describes ok, latency p50 3582.05 worst 4740.9 ms, prompt tokens [2296] |
| rows excluded by the keep rule | prefill_500 1, turn_req2 1, decode 6, decode_flood 6, brain_text_turn 10 |
| could not measure | the results 46 chain's eos, attach and first-audio legs (a text session has no speech, no voice socket and takes the continuous path, one engine request). |

## Load-annotated table (decode and the brain path, all arms)

Two tables because production perception runs throughout (the brief pauses nothing) and every 17-22 s decode window absorbs at least one describe, so the strict keep rule, which holds for the short prefill and turn-shape windows, excludes every decode and brain row; those are reported in the load-annotated table instead, measured WITH the load their windows carried and saying how much.

Cells: p50 (worst; n), every row with a 200 / final, the keep rule NOT applied. Others = requests completed in the row's /metrics window besides its own (success delta - 1), per row in order. Describe p50 = latency of the describes whose send..complete overlaps the row's send..complete.

| row | arm | p50 (worst; n) | other requests completed in window, per row | in-window describe p50 ms |
|---|---|---|---|---|
| decode tok/s, production describes only (item 3) | D | 14.88 (worst 14.18; n 6) | [1, 1, 2, 2, 2, 1] | production, not measured by the bench |
| decode tok/s, under the bench's own flood (item 4) | D | 11.55 (worst 10.46; n 6) | [6, 7, 5, 7, 5, 6] | 3928 pooled (n 22); per row 3275, 4230, 4093, 4187, 3042, 4249 |
| brain TEXT turn send -> first delta ms (item 5, turns 2..N) | D | 1,387.1 (worst 1,510.6; n 9); cold (fresh bench session) turn 1: 14,200.4 | no /metrics deltas on item 5; other brain runs during each turn: [0, 0, 0, 0, 0, 0, 0, 0, 0] | production, not measured by the bench |
| brain TEXT turn send -> first clause ms (item 5, turns 2..N) | D | 2,205.2 (worst 2,569.3; n 9); cold (fresh bench session) turn 1: 15,224.2 | no /metrics deltas on item 5; other brain runs during each turn: [0, 0, 0, 0, 0, 0, 0, 0, 0] | production, not measured by the bench |
| brain-side gap ms: (send -> first delta) - engine TTFT (turns 2..N) | D | 407.0 (worst 558.4; n 9); cold (fresh bench session) turn 1: 529.9 [engine TTFT: the turn's model_gateway ledger row, via raw] | no /metrics deltas on item 5; other brain runs during each turn: [0, 0, 0, 0, 0, 0, 0, 0, 0] | production, not measured by the bench |
