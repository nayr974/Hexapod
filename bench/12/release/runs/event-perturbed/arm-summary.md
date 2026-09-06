# event: per turn, and the percentiles

`clean` = the mic row is anchored on `speech_end` (task 10's rule, kept).

| # | run | clean | eos>final | TTFT | eos>tts req | eos>audio | first clause>first audio | total (eos>audio.end) | underruns | behind % | tok/s | prompt tok | cached tok | uncached tok |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r79bf44177c11` | y | 0.393 | 2.292 | 2.986 | 3.881 | 0.895 | 7.31 | 1 | 58.3 | 1.62 | 16178 | 15680 | 498 |
| 2 | `ref763fc3f99f` | y | 0.393 | 1.203 | 2.984 | 3.886 | 0.903 | 26.90 | 2 | 76.5 | 3.97 | 16200 | 15680 | 520 |
| 3 | `r7904d66766ff` | y | 0.392 | 1.195 | 2.776 | 3.677 | 0.901 | 49.16 | 2 | 77.5 | 5.35 | 16179 | 15680 | 499 |
| 4 | `rdce8244c911e` | **n** | - | - | 0.222 | 2.829 | 2.607 | 3.58 | 2 | 4.9 | 12.01 | 15973 | 15680 | 293 |
| 5 | `r0e8f1413950f` | y | 0.393 | 1.208 | 2.788 | 3.697 | 0.908 | 37.05 | 4 | 76.3 | 5.16 | 16190 | 15680 | 510 |
| 6 | `r40b16da5ecbf` | y | 0.393 | 1.913 | 2.709 | 3.612 | 0.902 | 10.82 | 2 | 69.3 | 2.97 | 16173 | 15680 | 493 |
| 7 | `r21febb2e1c9c` | y | 0.397 | 0.338 | 0.961 | 1.875 | 0.913 | 23.31 | 3 | 77.9 | 5.81 | 16132 | 15680 | 452 |
| 8 | `rd102e3f43612` | **n** | - | - | - | - | 0.921 | - | 2 | 73.6 | 3.68 | 16132 | 15680 | 452 |
| 9 | `rc8ba839645cc` | y | 0.397 | 1.248 | 3.428 | 4.455 | 1.026 | 24.68 | 4 | 81.4 | 3.27 | 16216 | 15680 | 536 |
| 10 | `rf2ad937b4c99` | y | 0.396 | 1.218 | 2.701 | 3.611 | 0.909 | 44.42 | 1 | 77.5 | 5.06 | 16202 | 15680 | 522 |

## Slice 2 per turn: the tokens against the budget, recall, and the gates

Budget: the volatile tail is **500 tokens**, recall inside it (`blocks.TAIL_BUDGET_TOKENS`). `uncached` is the whole uncached prompt -- the tail *plus* the chat template's framing -- so it is an upper bound on the tail and the verdict below is conservative.

| # | run | requests | prompt | cached | uncached | uncached/request | <= budget | recall hits | embed ms | query ms | recall total ms | recall chars | recall reason | runs.gate | gate trace (ledger) | modes | admit |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r79bf44177c11` | 2 | 16178 | 15680 | 498 | 249.0 | **y** | 5 | 20.055 | 2.450 | 22.505 | 462 | (hit) | `presence:present rest:awake floor:shadow:classifier:ambient` | `presence:present rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 2 | `ref763fc3f99f` | 2 | 16200 | 15680 | 520 | 260.0 | **y** | 5 | 27.031 | 3.439 | 30.470 | 583 | (hit) | `presence:present rest:awake floor:shadow:classifier:ambient` | `presence:present rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 3 | `r7904d66766ff` | 2 | 16179 | 15680 | 499 | 249.5 | **y** | 6 | 25.562 | 1.832 | 27.394 | 539 | (hit) | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 4 | `rdce8244c911e` | 1 | 15973 | 15680 | 293 | 293.0 | **y** | 0 | 0.000 | 0.000 | 0.000 | 0 | short | `presence:present rest:awake floor:shadow:margin:ambient admission:queued` | `presence:present rest:awake floor:shadow:margin:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 5 | `r0e8f1413950f` | 2 | 16190 | 15680 | 510 | 255.0 | **y** | 6 | 25.439 | 4.373 | 29.812 | 579 | (hit) | `presence:present rest:awake floor:shadow:classifier:ambient` | `presence:present rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 6 | `r40b16da5ecbf` | 2 | 16173 | 15680 | 493 | 246.5 | **y** | 6 | 27.182 | 4.715 | 31.897 | 511 | (hit) | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 7 | `r21febb2e1c9c` | 2 | 16132 | 15680 | 452 | 226.0 | **y** | 6 | 12.228 | 1.492 | 13.720 | 432 | (hit) | `presence:daemon-stale rest:awake floor:solo` | `presence:daemon-stale rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 8 | `rd102e3f43612` | 2 | 16132 | 15680 | 452 | 226.0 | **y** | 4 | 20.842 | 1.986 | 22.828 | 358 | (hit) | `presence:present rest:awake floor:shadow:classifier:ambient` | `presence:present rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 9 | `rc8ba839645cc` | 2 | 16216 | 15680 | 536 | 268.0 | **y** | 6 | 21.434 | 4.477 | 25.911 | 628 | (hit) | `presence:present rest:awake floor:shadow:classifier:ambient` | `presence:present rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 10 | `rf2ad937b4c99` | 2 | 16202 | 15680 | 522 | 261.0 | **y** | 6 | 29.559 | 4.586 | 34.145 | 590 | (hit) | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |

## The first-clause hold, per turn

| # | run | mode | requests | first clause chars | first clause>first audio | hold s | hold release | continuation prompt tok |
|---|---|---|---|---|---|---|---|---|
| 1 | `r79bf44177c11` | first_clause_hold | 2 | 38 | 0.895 | 0.790 | audio_sent | 16178 |
| 2 | `ref763fc3f99f` | first_clause_hold | 2 | 49 | 0.903 | 0.798 | audio_sent | 16200 |
| 3 | `r7904d66766ff` | first_clause_hold | 2 | 63 | 0.901 | 0.788 | audio_sent | 16179 |
| 4 | `rdce8244c911e` | first_clause_hold | 1 | 9 | 2.607 | 0.000 | - | - |
| 5 | `r0e8f1413950f` | first_clause_hold | 2 | 52 | 0.908 | 0.794 | audio_sent | 16190 |
| 6 | `r40b16da5ecbf` | first_clause_hold | 2 | 35 | 0.902 | 0.790 | audio_sent | 16173 |
| 7 | `r21febb2e1c9c` | first_clause_hold | 2 | 10 | 0.913 | 0.809 | audio_sent | 16132 |
| 8 | `rd102e3f43612` | first_clause_hold | 2 | 30 | 0.921 | 0.809 | audio_sent | 16132 |
| 9 | `rc8ba839645cc` | first_clause_hold | 2 | 76 | 1.026 | 0.801 | audio_sent | 16216 |
| 10 | `rf2ad937b4c99` | first_clause_hold | 2 | 57 | 0.909 | 0.797 | audio_sent | 16202 |

## p50 / p90 / p95, nearest rank

| span | n (clean) | p50 | p90 | p95 | min | max | n (all) | p50 (all) |
|---|---|---|---|---|---|---|---|---|
| eos -> final | 8 | 0.393 | 0.397 | 0.397 | 0.392 | 0.397 | 8 | 0.393 |
| send -> first delta (TTFT) | 8 | 1.208 | 2.292 | 2.292 | 0.338 | 2.292 | 8 | 1.208 |
| eos -> first TTS request | 8 | 2.776 | 3.428 | 3.428 | 0.961 | 3.428 | 9 | 2.776 |
| eos -> first audio sent | 8 | 3.677 | 4.455 | 4.455 | 1.875 | 4.455 | 9 | 3.677 |
| first clause -> first audio | 8 | 0.903 | 1.026 | 1.026 | 0.895 | 1.026 | 10 | 0.909 |
| total (eos -> audio.end) | 8 | 24.68 | 49.16 | 49.16 | 7.31 | 49.16 | 9 | 24.68 |
| `behind` as % of the Pi's reply wall | 8 | 76.5 | 81.4 | 81.4 | 58.3 | 81.4 | 10 | 76.5 |
| Tier A tok/s while TTS runs | 8 | 3.97 | 5.81 | 5.81 | 1.62 | 5.81 | 10 | 5.06 |
| prompt tokens per turn | 8 | 16179 | 16216 | 16216 | 16132 | 16216 | 10 | 16179 |
| cached tokens per turn | 8 | 15680 | 15680 | 15680 | 15680 | 15680 | 10 | 15680 |
| **uncached tokens per turn** (sum over requests) | 8 | 499 | 536 | 536 | 452 | 536 | 10 | 499 |
| **uncached tokens per request** | 8 | 249.5 | 268.0 | 268.0 | 226.0 | 268.0 | 10 | 255.0 |
| recall hits | 8 | 6 | 6 | 6 | 5 | 6 | 10 | 6 |
| recall embed ms | 8 | 25.439 | 29.559 | 29.559 | 12.228 | 29.559 | 10 | 25.439 |
| recall query ms | 8 | 3.439 | 4.715 | 4.715 | 1.492 | 4.715 | 10 | 3.439 |
| **recall total ms** | 8 | 27.394 | 34.145 | 34.145 | 13.720 | 34.145 | 10 | 27.394 |
| requests per turn | 8 | 2 | 2 | 2 | 2 | 2 | 10 | 2 |
| first clause chars | 8 | 49 | 76 | 76 | 10 | 76 | 10 | 49 |
| hold s | 8 | 0.794 | 0.809 | 0.809 | 0.788 | 0.809 | 10 | 0.797 |
| continuation prompt tokens | 8 | 16179 | 16216 | 16216 | 16132 | 16216 | 9 | 16179 |

- **underruns**: 19 over the 8 clean turns; 23 over all 10 joined turns (per turn: [1, 2, 2, 2, 4, 2, 3, 2, 4, 1])
- **turns that finished**: 10 of 10 (states: ['FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL'])
- **uncached tokens per request**: min 226.0, max 293.0, budget 500; requests over budget: none
- **uncached tokens per turn (all requests)**: min 293, max 536
- **cached tokens**: [15680] (the stable prefix is 15,680 = 10 x 1,568)
- **recall**: 10 rows, max total 34.145 ms, deadline 400 ms; over deadline: none
- **gate traces seen (ledger)**: ['presence:daemon-stale rest:awake floor:shadow:classifier:ambient', 'presence:daemon-stale rest:awake floor:solo', 'presence:present rest:awake floor:shadow:classifier:ambient', 'presence:present rest:awake floor:shadow:margin:ambient']
- **runs.gate values**: ['presence:daemon-stale rest:awake floor:shadow:classifier:ambient', 'presence:daemon-stale rest:awake floor:solo', 'presence:present rest:awake floor:shadow:classifier:ambient', 'presence:present rest:awake floor:shadow:margin:ambient admission:queued']
- **gate admit values**: [True] (shadow admits whatever it rules)
