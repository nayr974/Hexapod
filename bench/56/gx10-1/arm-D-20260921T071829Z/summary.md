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
| brain path: send->first clause ms (TEXT session; not eos-anchored) | n 0/10 |
| KV pool tokens / concurrency (boot line) | 459888 / 3.51x at 131072 |
| block | 800 (boot line: 800) |
| MemAvailable at serve (MiB) | 9343.4 |
| P seal: cached by pass | item 1: [0, 8800, 16000, 16000]; item 2: [16000, 16000]; item 3: [16000, 16000]; item 4: [16000, 16000] |
| flood | CLIPS: 118 unspent 8-frame clips from /var/tmp/t56-clips/clips.json (0 skipped as spent); 28/28 describes ok, latency p50 3582.05 worst 4740.9 ms, prompt tokens [2296] |
| rows excluded by the keep rule | prefill_500 1, turn_req2 1, decode 6, decode_flood 6, brain_text_turn 10 |
| could not measure | the results 46 chain's eos, attach and first-audio legs (a text session has no speech, no voice socket and takes the continuous path, one engine request). |

## Load-annotated rows (added by the operator; the strict table above is unchanged)

The keep rule excludes every decode and brain row on this box, because production perception
runs throughout (the brief: nothing is paused) and a 17-22 s decode window always absorbs at
least one describe. The rows are real; they are measured WITH that ambient load, and say so:

| row | arm D | ambient requests completed in each row's window |
|---|---|---|
| decode tok/s, "quiet" (production describes only) | 14.88 (min 14.18; n 6) | 1, 1, 2, 2, 2, 1 |
| decode tok/s, under the bench's own flood | 11.55 (min 10.46; n 6) | 6, 7, 5, 7, 5, 6 |
| brain TEXT turn: send -> first delta ms | 1394.1 (worst 14200.4; n 10) | turn 1 is cold: a fresh bench session's prefix |
| brain TEXT turn: send -> first clause ms | 2212.1 (worst 15224.2; n 10) | same |

On the brain rows: a turn's own engine request prefills ~500 new tokens in ~370 ms (the turn-shape
row), yet send -> first delta is ~1.39 s p50 on turns 2-10, so about a second of it is NOT the
engine's prefill. Not attributed here.
