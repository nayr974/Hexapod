# Task 11 Part A: the driven first chunk, four arms

gx10-1, 2026-09-06, 11:54–12:27 UTC (33 minutes of measurement including the
one control). Sampler `bench/02/gpu_sample.sh` at 1 Hz throughout → `gpu.csv`.
Raw: `01-harness-direct.txt`, `02-gateway-adapter.txt`, `03-driven-path.txt`,
`04-driven-under-decode.txt`; per-request JSON in `arm1.json`, `arm2.json`,
`arm3.json`, `arm4.json`, `arm1-load.json`; the clause list in `clauses.json`
with the script that derived it (`clauses.py`).

## The four p50s

| # | arm | what is timed | Tier A | n | **p50** | band |
|---|---|---|---|---|---|---|
| 1 | harness direct (`http.client`, new conn/request) | request → first chunk | idle | 18 | **0.567 s** | 0.552–0.583 |
| 2 | the gateway's `Qwen3TtsEngine` alone | `stream()` → first chunk | idle | 18 | **0.572 s** | 0.555–0.593 |
| 3 | the full driven path, stub run engine | clause cut → first PCM to the Pi | idle | 9 | **0.563 s** | 0.552–0.585 |
| 4 | the same, Tier A decoding 300 tokens | clause cut → first PCM to the Pi | busy | 9 | **3.575 s** | 3.559–3.768 |
| — | *control:* harness direct under the same load | request → first chunk | busy | 18 | **3.579 s** | 3.556–3.701 |

Same nine clauses, same container, `chunk_size: 8`, `seed: 1234`,
voice `ref_voice`.

## The hop

**The container's own first chunk, and only when the GPU is shared.** Arms 1,
2 and 3 are the same number: putting the whole gateway between the harness and
the container costs **−4 ms** (noise). Arm 4 is 3.01 s slower than arm 3, and
the no-gateway control under the identical load lands within 4 ms of arm 4, so
none of that 3 s is ours either.

The gateway's internal budget, from arm 3's per-hop timestamps (p50):

```
the cut → queued                      0.0 ms
queued → the worker picked it up      0.0 ms
worker → Qwen3TtsEngine.stream()      0.0 ms
stream() → first PCM chunk          563.0 ms   <-- the container
first chunk → first_audio/audio.start 0.0 ms
                                    -------
the cut → the client's first PCM     564.0 ms
```

Ours is 1.0 ms of 564. There is nothing to fix in `tts.py` or `driven.py`.

## The five candidates, ruled in or out

| candidate | verdict | evidence |
|---|---|---|
| `instruct` slows the container's first chunk | **OUT** | arm 1 p50 0.560 s with vs 0.573 s without; arm 2 0.572 vs 0.573; arm 4 3.581 vs 3.567. Every pair inside the noise, in both directions |
| the speaker-embedding path (recomputed per request) | **OUT as a differential** | `ref_voice` carries `speaker_embeddings: /config/speakers/ref_voice.pt`, a precomputed file; first-chunk time is flat at 0.55–0.59 s across clauses of 2 to 66 characters and identical direct and through the gateway. If it costs anything it is inside the 0.57 s floor and it is the same in all four arms |
| HTTP connection setup per request | **OUT** | the adapter's pool opened **0** new connections across 18 requests (pool size stayed 1); and arm 1, which *does* open a fresh connection every time, measures that at p50 0.15 ms / max 0.58 ms on loopback |
| the adapter's read buffering | **OUT** | `aiter_bytes()` with no `chunk_size` passes reads straight through; the first yielded chunk is one whole server chunk, 30720 B = 640.0 ms = 8 codec frames, and it lands at the same wall time as arm 1's first 8186-byte TCP segment (572 vs 567 ms p50) |
| the gateway's scheduling on the brain's event loop | **OUT** | cut → enqueue → worker → adapter call is 0.0 ms at every step and ≤0.1 ms at the max, across both the idle and the loaded arm |
| **the container under GPU contention** | **IN** | 0.563 s → 3.575 s when Tier A decodes, and the no-gateway control under the same load is 3.579 s |

## The knob, since the hop is the container

`chunk_size` in `deploy/tts-qwen3-vc/voices.json`, currently **8**.

The first chunk is 8 codec frames = **640 ms of audio**, and the container will
not write a byte until all eight exist. Idle it produces them at ~1.1× real
time (0.567 s for 640 ms); with Tier A decoding it produces them at ~0.18×
(3.575 s for the same 640 ms), a **6.3× slowdown** that matches task 09 Part
D's 1.4–2.4× vs 0.6–0.9× from the other side and task 10 C.2's constant
3.55 s. Because the wall cost is (frames × per-frame cost), halving
`chunk_size` to 4 — the upstream default, and what task 06 Part B measured —
should halve first-chunk latency to ~0.29 s idle and ~1.8 s under decode, at
the cost of more, smaller HTTP chunks and more websocket frames per second.
**Not changed here**: C.1 chose 8 deliberately and changing it means
restarting the container, which Part A is not allowed to do and Part F would
have to re-baseline. Recorded as the lever, with the arithmetic that says how
far it moves.

The second lever is not the TTS server at all: **do not let Tier A decode
while the first clause is synthesised.** Task 10's `paced_first_clause` already
buys 2.119 s instead of 3.688 s by pausing decode *after* the clause is cut;
these numbers say the floor under that mode is 0.563 s, so the remaining
~1.5 s in task 10's 2.119 s is the part of burst 1 that is still decoding when
the clause goes out — burst 1's own tail, not the gateway.
