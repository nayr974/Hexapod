# Task 56 engine bench -- summary

Cells: p50 (worst; n kept/total). Worst = max for latencies, min for rates. Unclean rows are in raw.jsonl and excluded here. No recommendation.

| row | arm A | arm B | arm C | arm D |
|---|---|---|---|---|
| prefill tok/s @500 (quiet) | 1509 (worst 612; n 6/6) | 1445 (worst 568; n 6/6) | 1266 (worst 770; n 6/6) | 1472 (worst 1411; n 5/6) |
| prefill tok/s @2000 (quiet) | 1983 (worst 1583; n 6/6) | 1904 (worst 1510; n 5/6) | 1717 (worst 810; n 6/6) | 2094 (worst 1588; n 6/6) |
| prefill tok/s @8000 (quiet) | 2346 (worst 2334; n 6/6) | 2388 (worst 2335; n 6/6) | 940 (worst 634; n 6/6) | 2066 (worst 1850; n 6/6) |
| request 1 TTFT ms (turn shape, 500 uncached) | 375 (worst 381; n 6/6) | 388 (worst 398; n 6/6) | 424 (worst 553; n 6/6) | 370 (worst 373; n 6/6) |
| request 2 TTFT ms (continuation) | 404 (worst 418; n 5/6) | 406 (worst 419; n 6/6) | 495 (worst 511; n 6/6) | 451 (worst 476; n 5/6) |
| decode tok/s (quiet) | 23.43 (worst 22.67; n 6/6) | 15.95 (worst 15.69; n 5/6) | 15.79 (worst 15.21; n 6/6) | n 0/6 |
| decode tok/s (under the flood) | 17.52 (worst 15.82; n 4/6) | 12.37 (worst 12.34; n 4/6) | 12.33 (worst 11.93; n 5/6) | n 0/6 |
| prefill tok/s @2000 (under the flood) | 1453 (worst 733; n 6/6) | 1895 (worst 839; n 6/6) | 1573 (worst 838; n 5/6) | 2023 (worst 1654; n 6/6) |
| in-window describe latency ms, prefill @2000 (under the flood) | 3489 (worst 4016; n 4 describes over 6 kept rows) | 4963 (worst 5668; n 2 describes over 6 kept rows) | 3897 (worst 6548; n 5 describes over 5 kept rows) | 3785 (worst 4070; n 4 describes over 6 kept rows) |
| brain path: send->first clause ms (TEXT session; not eos-anchored) | 1293 (worst 3640; n 9/10) | 1381 (worst 7346; n 10/10) | 1928 (worst 11874; n 10/10) | n 0/10 |
| KV pool tokens / concurrency (boot line) | 340938 / 2.6x at 131072 | 259871 / 1.98x at 131072 | 531864 / 4.06x at 131072 | 459888 / 3.51x at 131072 |
| block | 800 (boot line: 800) | 800 (boot line: 800) | 800 (boot line: 800) | 800 (boot line: 800) |
| MemAvailable at serve (MiB) | 25590.5 | 25400.9 | 14135.5 | 9343.4 |
| P seal: cached by pass | item 1: [0, 16000, 16000]; item 2: [16000, 16000]; item 3: [16000, 16000]; item 4: [16000, 16000] | item 1: [0, 16000, 16000]; item 2: [16000, 16000]; item 3: [16000, 16000]; item 4: [16000, 16000] | item 1: [0, 8800, 16000, 16000]; item 2: [16000, 16000]; item 3: [16000, 16000]; item 4: [16000, 16000] | item 1: [0, 8800, 16000, 16000]; item 2: [16000, 16000]; item 3: [16000, 16000]; item 4: [16000, 16000] |
| flood | CLIPS: 64 unspent 8-frame clips from /var/tmp/t56-clips/clips.json (54 skipped as spent); 22/22 describes ok, latency p50 3270.1 worst 4015.6 ms, prompt tokens [2296] | CLIPS: 90 unspent 8-frame clips from /var/tmp/t56-clips/clips.json (28 skipped as spent); 26/26 describes ok, latency p50 3566.65 worst 5668.2 ms, prompt tokens [2296] | CLIPS: 42 unspent 8-frame clips from /var/tmp/t56-clips/clips.json (76 skipped as spent); 27/27 describes ok, latency p50 3066.8 worst 6547.9 ms, prompt tokens [2296] | CLIPS: 118 unspent 8-frame clips from /var/tmp/t56-clips/clips.json (0 skipped as spent); 28/28 describes ok, latency p50 3582.05 worst 4740.9 ms, prompt tokens [2296] |
| rows excluded by the keep rule | turn_req2 1, decode_flood 2 | prefill_2000 1, decode 1, decode_flood 2 | decode_flood 1, prefill_flood_2000 1 | prefill_500 1, turn_req2 1, decode 6, decode_flood 6, brain_text_turn 10 |
| could not measure | the results 46 chain's eos, attach and first-audio legs (a text session has no speech, no voice socket and takes the continuous path, one engine request). | the results 46 chain's eos, attach and first-audio legs (a text session has no speech, no voice socket and takes the continuous path, one engine request). | the results 46 chain's eos, attach and first-audio legs (a text session has no speech, no voice socket and takes the continuous path, one engine request). | the results 46 chain's eos, attach and first-audio legs (a text session has no speech, no voice socket and takes the continuous path, one engine request). |

## Load-annotated table (decode and the brain path, all arms)

Two tables because production perception runs throughout (the brief pauses nothing) and every 17-22 s decode window absorbs at least one describe, so the strict keep rule, which holds for the short prefill and turn-shape windows, excludes every decode and brain row; those are reported in the load-annotated table instead, measured WITH the load their windows carried and saying how much.

Cells: p50 (worst; n), every row with a 200 / final, the keep rule NOT applied. Others = requests completed in the row's /metrics window besides its own (success delta - 1), per row in order. Describe p50 = latency of the describes whose send..complete overlaps the row's send..complete.

| row | arm | p50 (worst; n) | other requests completed in window, per row | in-window describe p50 ms |
|---|---|---|---|---|
| decode tok/s, production describes only (item 3) | A | 23.43 (worst 22.67; n 6) | [0, 0, 0, 0, 0, 0] | production, not measured by the bench |
| decode tok/s, production describes only (item 3) | B | 15.95 (worst 15.03; n 6) | [0, 0, 0, 0, 0, 1] | production, not measured by the bench |
| decode tok/s, production describes only (item 3) | C | 15.79 (worst 15.21; n 6) | [0, 0, 0, 0, 0, 0] | production, not measured by the bench |
| decode tok/s, production describes only (item 3) | D | 14.88 (worst 14.18; n 6) | [1, 1, 2, 2, 2, 1] | production, not measured by the bench |
| decode tok/s, under the bench's own flood (item 4) | A | 17.46 (worst 15.82; n 6) | [4, 2, 2, 3, 2, 3] | 3266 pooled (n 15); per row 3093, 3154, 3126, 3432, 3299, 3216 |
| decode tok/s, under the bench's own flood (item 4) | B | 12.34 (worst 12.26; n 6) | [3, 3, 4, 5, 5, 3] | 3517 pooled (n 23); per row 3423, 3575, 3438, 3353, 3095, 3676 |
| decode tok/s, under the bench's own flood (item 4) | C | 12.23 (worst 10.61; n 6) | [4, 4, 3, 3, 3, 5] | 2998 pooled (n 21); per row 3021, 2987, 2961, 2993, 3128, 3958 |
| decode tok/s, under the bench's own flood (item 4) | D | 11.55 (worst 10.46; n 6) | [6, 7, 5, 7, 5, 6] | 3928 pooled (n 22); per row 3275, 4230, 4093, 4187, 3042, 4249 |
| brain TEXT turn send -> first delta ms (item 5, turns 2..N) | A | 676.4 (worst 760.1; n 9); cold (fresh bench session) turn 1: 3,381.7 | no /metrics deltas on item 5; other brain runs during each turn: [0, 0, 0, 0, 0, 0, 0, 0, 0] | production, not measured by the bench |
| brain TEXT turn send -> first delta ms (item 5, turns 2..N) | B | 508.8 (worst 884.1; n 9); cold (fresh bench session) turn 1: 6,599.0 | no /metrics deltas on item 5; other brain runs during each turn: [0, 0, 0, 0, 0, 0, 0, 0, 0] | production, not measured by the bench |
| brain TEXT turn send -> first delta ms (item 5, turns 2..N) | C | 1,127.9 (worst 1,403.8; n 9); cold (fresh bench session) turn 1: 10,719.4 | no /metrics deltas on item 5; other brain runs during each turn: [0, 0, 0, 0, 0, 0, 0, 0, 0] | production, not measured by the bench |
| brain TEXT turn send -> first delta ms (item 5, turns 2..N) | D | 1,387.1 (worst 1,510.6; n 9); cold (fresh bench session) turn 1: 14,200.4 | no /metrics deltas on item 5; other brain runs during each turn: [0, 0, 0, 0, 0, 0, 0, 0, 0] | production, not measured by the bench |
| brain TEXT turn send -> first clause ms (item 5, turns 2..N) | A | 1,287.3 (worst 1,459.4; n 8); cold (fresh bench session) turn 1: 3,640.5 | no /metrics deltas on item 5; other brain runs during each turn: [0, 0, 0, 0, 0, 0, 0, 0, 0] | production, not measured by the bench |
| brain TEXT turn send -> first clause ms (item 5, turns 2..N) | B | 1,358.3 (worst 2,367.1; n 9); cold (fresh bench session) turn 1: 7,346.3 | no /metrics deltas on item 5; other brain runs during each turn: [0, 0, 0, 0, 0, 0, 0, 0, 0] | production, not measured by the bench |
| brain TEXT turn send -> first clause ms (item 5, turns 2..N) | C | 1,887.2 (worst 2,512.1; n 9); cold (fresh bench session) turn 1: 11,874.3 | no /metrics deltas on item 5; other brain runs during each turn: [0, 0, 0, 0, 0, 0, 0, 0, 0] | production, not measured by the bench |
| brain TEXT turn send -> first clause ms (item 5, turns 2..N) | D | 2,205.2 (worst 2,569.3; n 9); cold (fresh bench session) turn 1: 15,224.2 | no /metrics deltas on item 5; other brain runs during each turn: [0, 0, 0, 0, 0, 0, 0, 0, 0] | production, not measured by the bench |
| brain-side gap ms: (send -> first delta) - engine TTFT (turns 2..N) | A | 300.5 (worst 390.3; n 9); cold (fresh bench session) turn 1: 370.4 [engine TTFT: the turn's model_gateway ledger row, via raw] | no /metrics deltas on item 5; other brain runs during each turn: [0, 0, 0, 0, 0, 0, 0, 0, 0] | production, not measured by the bench |
| brain-side gap ms: (send -> first delta) - engine TTFT (turns 2..N) | B | 80.2 (worst 460.7; n 9); cold (fresh bench session) turn 1: 127.1 [engine TTFT: the turn's model_gateway ledger row, via raw] | no /metrics deltas on item 5; other brain runs during each turn: [0, 0, 0, 0, 0, 0, 0, 0, 0] | production, not measured by the bench |
| brain-side gap ms: (send -> first delta) - engine TTFT (turns 2..N) | C | 81.4 (worst 413.0; n 9); cold (fresh bench session) turn 1: 144.2 [engine TTFT: the turn's model_gateway ledger row, via raw] | no /metrics deltas on item 5; other brain runs during each turn: [0, 0, 0, 0, 0, 0, 0, 0, 0] | production, not measured by the bench |
| brain-side gap ms: (send -> first delta) - engine TTFT (turns 2..N) | D | 407.0 (worst 558.4; n 9); cold (fresh bench session) turn 1: 529.9 [engine TTFT: the turn's model_gateway ledger row, via raw] | no /metrics deltas on item 5; other brain runs during each turn: [0, 0, 0, 0, 0, 0, 0, 0, 0] | production, not measured by the bench |
