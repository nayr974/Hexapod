# addendum arm 1: continuous (BRAIN_DECODE_PACING=off): per turn, and the percentiles

`clean` = the mic row is anchored on `speech_end` (task 10's rule, kept).

| # | run | clean | eos>final | TTFT | eos>tts req | eos>audio | first clause>first audio | total (eos>audio.end) | underruns | behind % | tok/s | prompt tok | cached tok | uncached tok |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r4799a297c584` | y | 0.393 | 1.199 | 2.287 | 5.996 | 3.709 | 18.90 | 1 | 59.5 | 6.79 | 16130 | 15680 | 450 |
| 2 | `ra203b7bf050a` | **n** | - | - | 0.635 | 12.215 | 11.580 | 35.85 | 0 | 18.4 | 4.99 | 16142 | 15680 | 462 |
| 3 | `r17bc583aa37c` | y | 0.392 | 0.334 | 2.145 | 5.833 | 3.688 | 33.13 | 1 | 60.9 | 6.33 | 16147 | 15680 | 467 |
| 4 | `r3970e3a1d2e1` | y | 0.393 | 1.200 | 2.477 | 3.277 | 0.800 | 5.12 | 1 | 35.7 | 10.98 | 16123 | 15680 | 443 |
| 5 | `ra5fe1850c3a6` | y | 0.364 | 1.175 | 3.116 | 6.820 | 3.705 | 20.67 | 3 | 57.5 | 7.52 | 16158 | 15680 | 478 |
| 6 | `rbb841a4fc8f2` | y | 0.365 | 1.174 | 2.121 | 5.823 | 3.702 | 23.33 | 2 | 63.1 | 7.73 | 16143 | 15680 | 463 |
| 7 | `rff8c519e6f17` | y | 0.393 | 0.314 | 1.929 | 5.627 | 3.698 | 16.82 | 0 | 63.0 | 6.57 | 16111 | 15680 | 431 |
| 8 | `rcca5cd07f342` | y | 0.393 | 1.761 | 2.563 | 3.608 | 1.045 | 5.32 | 1 | 43.9 | 10.94 | 16120 | 15680 | 440 |
| 9 | `r0b2e108342aa` | y | 0.370 | 1.207 | 3.358 | 7.067 | 3.710 | 17.77 | 1 | 51.7 | 8.37 | 16186 | 15680 | 506 |
| 10 | `r74c91b1bef3f` | y | 0.393 | 1.200 | 2.472 | 5.163 | 2.692 | 12.03 | 1 | 51.3 | 9.67 | 16173 | 15680 | 493 |

## Slice 2 per turn: the tokens against the budget, recall, and the gates

Budget: the volatile tail is **500 tokens**, recall inside it (`blocks.TAIL_BUDGET_TOKENS`). `uncached` is the whole uncached prompt -- the tail *plus* the chat template's framing -- so it is an upper bound on the tail and the verdict below is conservative.

| # | run | requests | prompt | cached | uncached | uncached/request | <= budget | recall hits | embed ms | query ms | recall total ms | recall chars | recall reason | runs.gate | gate trace (ledger) | modes | admit |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r4799a297c584` | 1 | 16130 | 15680 | 450 | 450.0 | **y** | 4 | 22.717 | 4.023 | 26.740 | 398 | (hit) | `presence:present rest:awake floor:shadow:classifier:ambient` | `presence:present rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 2 | `ra203b7bf050a` | 1 | 16142 | 15680 | 462 | 462.0 | **y** | 4 | 20.509 | 3.561 | 24.070 | 442 | (hit) | `presence:daemon-stale rest:awake floor:shadow:margin:ambient admission:queued` | `presence:daemon-stale rest:awake floor:shadow:margin:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 3 | `r17bc583aa37c` | 1 | 16147 | 15680 | 467 | 467.0 | **y** | 4 | 9.504 | 3.605 | 13.109 | 474 | (hit) | `presence:daemon-stale rest:awake floor:solo` | `presence:daemon-stale rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 4 | `r3970e3a1d2e1` | 1 | 16123 | 15680 | 443 | 443.0 | **y** | 4 | 19.002 | 3.719 | 22.721 | 362 | (hit) | `presence:present rest:awake floor:shadow:classifier:ambient` | `presence:present rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 5 | `ra5fe1850c3a6` | 1 | 16158 | 15680 | 478 | 478.0 | **y** | 4 | 19.773 | 3.723 | 23.496 | 513 | (hit) | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 6 | `rbb841a4fc8f2` | 1 | 16143 | 15680 | 463 | 463.0 | **y** | 4 | 18.275 | 2.394 | 20.669 | 446 | (hit) | `presence:daemon-stale rest:awake floor:solo` | `presence:daemon-stale rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 7 | `rff8c519e6f17` | 1 | 16111 | 15680 | 431 | 431.0 | **y** | 4 | 7.171 | 1.440 | 8.611 | 366 | (hit) | `presence:daemon-stale rest:awake floor:solo` | `presence:daemon-stale rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 8 | `rcca5cd07f342` | 1 | 16120 | 15680 | 440 | 440.0 | **y** | 4 | 18.441 | 2.419 | 20.860 | 358 | (hit) | `presence:present rest:awake floor:shadow:classifier:ambient` | `presence:present rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 9 | `r0b2e108342aa` | 1 | 16186 | 15680 | 506 | 506.0 | **n** | 4 | 26.184 | 3.540 | 29.724 | 595 | (hit) | `presence:present rest:awake floor:shadow:classifier:ambient` | `presence:present rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 10 | `r74c91b1bef3f` | 1 | 16173 | 15680 | 493 | 493.0 | **y** | 4 | 23.277 | 3.374 | 26.651 | 525 | (hit) | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |

## p50 / p90 / p95, nearest rank

| span | n (clean) | p50 | p90 | p95 | min | max | n (all) | p50 (all) |
|---|---|---|---|---|---|---|---|---|
| eos -> final | 9 | 0.393 | 0.393 | 0.393 | 0.364 | 0.393 | 9 | 0.393 |
| send -> first delta (TTFT) | 9 | 1.199 | 1.761 | 1.761 | 0.314 | 1.761 | 9 | 1.199 |
| eos -> first TTS request | 9 | 2.472 | 3.358 | 3.358 | 1.929 | 3.358 | 10 | 2.472 |
| eos -> first audio sent | 9 | 5.823 | 7.067 | 7.067 | 3.277 | 7.067 | 10 | 5.833 |
| first clause -> first audio | 9 | 3.698 | 3.710 | 3.710 | 0.800 | 3.710 | 10 | 3.702 |
| total (eos -> audio.end) | 9 | 17.77 | 33.13 | 33.13 | 5.12 | 33.13 | 10 | 18.90 |
| `behind` as % of the Pi's reply wall | 9 | 57.5 | 63.1 | 63.1 | 35.7 | 63.1 | 10 | 57.5 |
| Tier A tok/s while TTS runs | 9 | 7.73 | 10.98 | 10.98 | 6.33 | 10.98 | 10 | 7.73 |
| prompt tokens per turn | 9 | 16143 | 16186 | 16186 | 16111 | 16186 | 10 | 16143 |
| cached tokens per turn | 9 | 15680 | 15680 | 15680 | 15680 | 15680 | 10 | 15680 |
| **uncached tokens per turn** (sum over requests) | 9 | 463 | 506 | 506 | 431 | 506 | 10 | 463 |
| **uncached tokens per request** | 9 | 463.0 | 506.0 | 506.0 | 431.0 | 506.0 | 10 | 463.0 |
| recall hits | 9 | 4 | 4 | 4 | 4 | 4 | 10 | 4 |
| recall embed ms | 9 | 19.002 | 26.184 | 26.184 | 7.171 | 26.184 | 10 | 19.773 |
| recall query ms | 9 | 3.540 | 4.023 | 4.023 | 1.440 | 4.023 | 10 | 3.561 |
| **recall total ms** | 9 | 22.721 | 29.724 | 29.724 | 8.611 | 29.724 | 10 | 23.496 |

- **underruns**: 11 over the 9 clean turns; 11 over all 10 joined turns (per turn: [1, 0, 1, 1, 3, 2, 0, 1, 1, 1])
- **turns that finished**: 10 of 10 (states: ['FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL'])
- **uncached tokens per request**: min 431.0, max 506.0, budget 500; requests over budget: [9]
- **uncached tokens per turn (all requests)**: min 431, max 506
- **cached tokens**: [15680] (the stable prefix is 15,680 = 10 x 1,568)
- **recall**: 10 rows, max total 29.724 ms, deadline 400 ms; over deadline: none
- **gate traces seen (ledger)**: ['presence:daemon-stale rest:awake floor:shadow:classifier:ambient', 'presence:daemon-stale rest:awake floor:shadow:margin:ambient', 'presence:daemon-stale rest:awake floor:solo', 'presence:present rest:awake floor:shadow:classifier:ambient']
- **runs.gate values**: ['presence:daemon-stale rest:awake floor:shadow:classifier:ambient', 'presence:daemon-stale rest:awake floor:shadow:margin:ambient admission:queued', 'presence:daemon-stale rest:awake floor:solo', 'presence:present rest:awake floor:shadow:classifier:ambient']
- **gate admit values**: [True] (shadow admits whatever it rules)
