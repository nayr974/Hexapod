# event: per turn, and the percentiles

`clean` = the mic row is anchored on `speech_end` (task 10's rule, kept).

| # | run | clean | eos>final | TTFT | eos>tts req | eos>audio | first clause>first audio | total (eos>audio.end) | underruns | behind % | tok/s | prompt tok | cached tok | uncached tok |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r11d4d1abf93b` | y | 0.366 | 1.790 | 2.452 | 3.358 | 0.906 | 10.62 | 1 | 68.4 | 3.71 | 16141 | 15680 | 461 |
| 2 | `rf5c022e31725` | **n** | - | - | 2.564 | 7.854 | 5.291 | 25.87 | 1 | 13.5 | 1.97 | 16194 | 15680 | 514 |
| 3 | `ra957d71d63fe` | y | 0.393 | 5.381 | 5.846 | 6.441 | 0.596 | 77.82 | 6 | 82.8 | 2.90 | 17917 | 15680 | 2237 |
| 4 | `rb268b1cac4e1` | y | 0.394 | 1.195 | 2.878 | 5.348 | 2.470 | 32.44 | 1 | 71.8 | 4.08 | 16172 | 15680 | 492 |
| 5 | `r8a00d12ee95a` | y | 0.392 | 1.074 | 1.770 | 2.675 | 0.905 | 11.82 | 1 | 71.4 | 3.41 | 16185 | 15680 | 505 |
| 6 | `r4d7ea955bb0a` | y | 0.394 | 1.999 | 2.794 | 3.704 | 0.910 | 14.64 | 1 | 72.2 | 3.99 | 16174 | 15680 | 494 |
| 7 | `rb28fcd4aeac3` | y | 0.393 | 1.881 | 2.471 | 3.378 | 0.908 | 15.97 | 1 | 72.6 | 4.64 | 16143 | 15680 | 463 |
| 8 | `r0160dfef5504` | **n** | - | - | - | - | 1.178 | - | 1 | 93.4 | 4.46 | 16324 | 15680 | 644 |
| 9 | `r3d81e5c6f863` | y | 0.372 | 0.395 | 0.887 | 1.798 | 0.911 | 44.91 | 6 | 78.6 | 3.87 | 16331 | 15680 | 651 |
| 10 | `r969a5458a067` | y | 0.394 | 1.204 | 2.692 | 3.599 | 0.907 | 104.49 | 8 | 85.3 | 1.65 | 16531 | 15680 | 851 |

## Slice 2 per turn: the tokens against the budget, recall, and the gates

Budget: the volatile tail is **500 tokens**, recall inside it (`blocks.TAIL_BUDGET_TOKENS`). `uncached` is the whole uncached prompt -- the tail *plus* the chat template's framing -- so it is an upper bound on the tail and the verdict below is conservative.

| # | run | requests | prompt | cached | uncached | uncached/request | <= budget | recall hits | embed ms | query ms | recall total ms | recall chars | recall reason | runs.gate | gate trace (ledger) | modes | admit |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r11d4d1abf93b` | 2 | 16141 | 15680 | 461 | 230.5 | **y** | 4 | 24.227 | 3.869 | 28.096 | 398 | (hit) | `presence:present rest:awake floor:shadow:classifier:ambient` | `presence:present rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 2 | `rf5c022e31725` | 2 | 16194 | 15680 | 514 | 257.0 | **y** | 5 | 23.300 | 3.495 | 26.795 | 472 | (hit) | `presence:present rest:awake floor:shadow:margin:ambient admission:queued` | `presence:present rest:awake floor:shadow:margin:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 3 | `ra957d71d63fe` | 1 | 17917 | 15680 | 2237 | 2237.0 | **n** | 7 | 8.488 | 2.104 | 10.592 | 622 | (hit) | `presence:daemon-stale rest:awake floor:solo` | `presence:daemon-stale rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 4 | `rb268b1cac4e1` | 2 | 16172 | 15680 | 492 | 246.0 | **y** | 5 | 21.539 | 2.664 | 24.203 | 448 | (hit) | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 5 | `r8a00d12ee95a` | 2 | 16185 | 15680 | 505 | 252.5 | **y** | 6 | 17.245 | 2.428 | 19.673 | 579 | (hit) | `presence:daemon-stale rest:awake floor:solo` | `presence:daemon-stale rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 6 | `r4d7ea955bb0a` | 2 | 16174 | 15680 | 494 | 247.0 | **y** | 6 | 27.601 | 2.754 | 30.355 | 511 | (hit) | `presence:present rest:awake floor:shadow:classifier:ambient` | `presence:present rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 7 | `rb28fcd4aeac3` | 2 | 16143 | 15680 | 463 | 231.5 | **y** | 6 | 21.031 | 2.333 | 23.364 | 432 | (hit) | `presence:present rest:awake floor:shadow:classifier:ambient` | `presence:present rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 8 | `r0160dfef5504` | 1 | 16324 | 15680 | 644 | 644.0 | **n** | 4 | 20.642 | 1.928 | 22.570 | 358 | (hit) | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 9 | `r3d81e5c6f863` | 2 | 16331 | 15680 | 651 | 325.5 | **y** | 7 | 9.552 | 2.958 | 12.510 | 629 | (hit) | `presence:daemon-stale rest:awake floor:solo` | `presence:daemon-stale rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 10 | `r969a5458a067` | 2 | 16531 | 15680 | 851 | 425.5 | **y** | 6 | 27.160 | 4.133 | 31.293 | 590 | (hit) | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |

## The first-clause hold, per turn

| # | run | mode | requests | first clause chars | first clause>first audio | hold s | hold release | continuation prompt tok |
|---|---|---|---|---|---|---|---|---|
| 1 | `r11d4d1abf93b` | first_clause_hold | 2 | 26 | 0.906 | 0.794 | audio_sent | 16141 |
| 2 | `rf5c022e31725` | first_clause_hold | 2 | 73 | 5.291 | 4.000 | cap | 16194 |
| 3 | `ra957d71d63fe` | first_clause_hold | 1 | 0 | 0.596 | 0.000 | - | - |
| 4 | `rb268b1cac4e1` | first_clause_hold | 2 | 134 | 2.470 | 0.795 | audio_sent | 16172 |
| 5 | `r8a00d12ee95a` | first_clause_hold | 2 | 37 | 0.905 | 0.795 | audio_sent | 16185 |
| 6 | `r4d7ea955bb0a` | first_clause_hold | 2 | 31 | 0.910 | 0.796 | audio_sent | 16174 |
| 7 | `rb28fcd4aeac3` | first_clause_hold | 2 | 32 | 0.908 | 0.788 | audio_sent | 16143 |
| 8 | `r0160dfef5504` | first_clause_hold | 1 | 0 | 1.178 | 0.000 | - | - |
| 9 | `r3d81e5c6f863` | first_clause_hold | 2 | 6 | 0.911 | 0.802 | audio_sent | 16196 |
| 10 | `r969a5458a067` | first_clause_hold | 2 | 63 | 0.907 | 0.798 | audio_sent | 16202 |

## p50 / p90 / p95, nearest rank

| span | n (clean) | p50 | p90 | p95 | min | max | n (all) | p50 (all) |
|---|---|---|---|---|---|---|---|---|
| eos -> final | 8 | 0.393 | 0.394 | 0.394 | 0.366 | 0.394 | 8 | 0.393 |
| send -> first delta (TTFT) | 8 | 1.204 | 5.381 | 5.381 | 0.395 | 5.381 | 8 | 1.204 |
| eos -> first TTS request | 8 | 2.471 | 5.846 | 5.846 | 0.887 | 5.846 | 9 | 2.564 |
| eos -> first audio sent | 8 | 3.378 | 6.441 | 6.441 | 1.798 | 6.441 | 9 | 3.599 |
| first clause -> first audio | 8 | 0.907 | 2.470 | 2.470 | 0.596 | 2.470 | 10 | 0.910 |
| total (eos -> audio.end) | 8 | 15.97 | 104.49 | 104.49 | 10.62 | 104.49 | 9 | 25.87 |
| `behind` as % of the Pi's reply wall | 8 | 72.2 | 85.3 | 85.3 | 68.4 | 85.3 | 10 | 72.6 |
| Tier A tok/s while TTS runs | 8 | 3.71 | 4.64 | 4.64 | 1.65 | 4.64 | 10 | 3.87 |
| prompt tokens per turn | 8 | 16174 | 17917 | 17917 | 16141 | 17917 | 10 | 16194 |
| cached tokens per turn | 8 | 15680 | 15680 | 15680 | 15680 | 15680 | 10 | 15680 |
| **uncached tokens per turn** (sum over requests) | 8 | 494 | 2237 | 2237 | 461 | 2237 | 10 | 514 |
| **uncached tokens per request** | 8 | 247.0 | 2237.0 | 2237.0 | 230.5 | 2237.0 | 10 | 257.0 |
| recall hits | 8 | 6 | 7 | 7 | 4 | 7 | 10 | 6 |
| recall embed ms | 8 | 21.031 | 27.601 | 27.601 | 8.488 | 27.601 | 10 | 21.539 |
| recall query ms | 8 | 2.664 | 4.133 | 4.133 | 2.104 | 4.133 | 10 | 2.754 |
| **recall total ms** | 8 | 23.364 | 31.293 | 31.293 | 10.592 | 31.293 | 10 | 24.203 |
| requests per turn | 8 | 2 | 2 | 2 | 1 | 2 | 10 | 2 |
| first clause chars | 8 | 31 | 134 | 134 | 0 | 134 | 10 | 32 |
| hold s | 8 | 0.795 | 0.802 | 0.802 | 0.000 | 0.802 | 10 | 0.795 |
| continuation prompt tokens | 7 | 16174 | 16202 | 16202 | 16141 | 16202 | 8 | 16174 |

- **underruns**: 25 over the 8 clean turns; 27 over all 10 joined turns (per turn: [1, 1, 6, 1, 1, 1, 1, 1, 6, 8])
- **turns that finished**: 10 of 10 (states: ['FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL'])
- **uncached tokens per request**: min 230.5, max 2237.0, budget 500; requests over budget: [3, 8]
- **uncached tokens per turn (all requests)**: min 461, max 2237
- **cached tokens**: [15680] (the stable prefix is 15,680 = 10 x 1,568)
- **recall**: 10 rows, max total 31.293 ms, deadline 400 ms; over deadline: none
- **gate traces seen (ledger)**: ['presence:daemon-stale rest:awake floor:shadow:classifier:ambient', 'presence:daemon-stale rest:awake floor:solo', 'presence:present rest:awake floor:shadow:classifier:ambient', 'presence:present rest:awake floor:shadow:margin:ambient']
- **runs.gate values**: ['presence:daemon-stale rest:awake floor:shadow:classifier:ambient', 'presence:daemon-stale rest:awake floor:solo', 'presence:present rest:awake floor:shadow:classifier:ambient', 'presence:present rest:awake floor:shadow:margin:ambient admission:queued']
- **gate admit values**: [True] (shadow admits whatever it rules)
