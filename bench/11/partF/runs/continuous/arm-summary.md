# Part F arm 1: continuous (BRAIN_DECODE_PACING=off), gates shadow, recall live, blocks populated: per turn, and the percentiles

`clean` = the mic row is anchored on `speech_end` (task 10's rule, kept).

| # | run | clean | eos>final | TTFT | eos>tts req | eos>audio | first clause>first audio | total (eos>audio.end) | underruns | behind % | tok/s | prompt tok | cached tok | uncached tok |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `rdf632f09fe8b` | y | 0.393 | 1.185 | 2.668 | 4.690 | 2.022 | 8.02 | 0 | 42.2 | 9.84 | 16128 | 15680 | 448 |
| 2 | `r1500bec76172` | **n** | - | - | 3.212 | 20.126 | 16.914 | 75.89 | 0 | 24.6 | 5.44 | 16151 | 15680 | 471 |
| 3 | `r99d4a825dd3d` | y | 0.393 | 1.151 | 3.231 | 6.942 | 3.711 | 23.29 | 0 | 27.7 | 7.30 | 16045 | 15680 | 365 |
| 4 | `re94a637bd4ae` | **n** | - | - | 1.515 | 3.064 | 1.549 | 4.54 | 0 | 0.0 | 5.23 | 15971 | 15680 | 291 |
| 5 | `r269baad40575` | y | 0.364 | 0.370 | 3.248 | 6.948 | 3.700 | 17.53 | 0 | 51.1 | 8.11 | 16141 | 15680 | 461 |
| 6 | `racdfe66260be` | y | 0.365 | 0.351 | 2.631 | 6.352 | 3.721 | 32.21 | 3 | 67.6 | 6.70 | 16143 | 15680 | 463 |
| 7 | `rf442188483fb` | y | 0.397 | 1.202 | 1.655 | 4.618 | 2.963 | 52.89 | 1 | 75.6 | 6.41 | 16135 | 15680 | 455 |
| 8 | `r402e42d5064e` | **n** | - | - | 4.727 | 6.699 | 1.972 | 10.38 | 1 | 8.4 | 4.85 | 16125 | 15680 | 445 |
| 9 | `r5b31cfe46704` | y | 0.361 | 1.148 | 4.193 | 7.901 | 3.707 | 69.22 | 4 | 73.3 | 6.34 | 16060 | 15680 | 380 |
| 10 | `r218673da842d` | y | 0.393 | 0.351 | 2.946 | 4.306 | 1.360 | 9.27 | 0 | 46.8 | 10.09 | 16153 | 15680 | 473 |

## Slice 2 per turn: the tokens against the budget, recall, and the gates

Budget: the volatile tail is **500 tokens**, recall inside it (`blocks.TAIL_BUDGET_TOKENS`). `uncached` is the whole uncached prompt -- the tail *plus* the chat template's framing -- so it is an upper bound on the tail and the verdict below is conservative.

| # | run | requests | prompt | cached | uncached | uncached/request | <= budget | recall hits | embed ms | query ms | recall total ms | recall chars | recall reason | runs.gate | gate trace (ledger) | modes | admit |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `rdf632f09fe8b` | 1 | 16128 | 15680 | 448 | 448.0 | **y** | 4 | 21.027 | 2.160 | 23.187 | 395 | (hit) | `presence:present rest:awake floor:shadow:classifier:ambient` | `presence:present rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 2 | `r1500bec76172` | 1 | 16151 | 15680 | 471 | 471.0 | **y** | 4 | 32.486 | 1.950 | 34.436 | 588 | (hit) | `queued` | `presence:present rest:awake floor:shadow:margin:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 3 | `r99d4a825dd3d` | 1 | 16045 | 15680 | 365 | 365.0 | **y** | 4 | 20.555 | 3.028 | 23.583 | 225 | (hit) | `presence:present rest:awake floor:shadow:classifier:ambient` | `presence:present rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 4 | `re94a637bd4ae` | 1 | 15971 | 15680 | 291 | 291.0 | **y** | 0 | 0.000 | 0.000 | 0.000 | 0 | short | `queued` | `presence:daemon-stale rest:awake floor:shadow:margin:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 5 | `r269baad40575` | 1 | 16141 | 15680 | 461 | 461.0 | **y** | 4 | 16.539 | 1.638 | 18.177 | 596 | (hit) | `presence:daemon-stale rest:awake floor:solo` | `presence:daemon-stale rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 6 | `racdfe66260be` | 1 | 16143 | 15680 | 463 | 463.0 | **y** | 4 | 16.538 | 1.303 | 17.841 | 552 | (hit) | `presence:daemon-stale rest:awake floor:solo` | `presence:daemon-stale rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 7 | `rf442188483fb` | 1 | 16135 | 15680 | 455 | 455.0 | **y** | 4 | 18.864 | 2.956 | 21.820 | 596 | (hit) | `presence:present rest:awake floor:shadow:classifier:ambient` | `presence:present rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 8 | `r402e42d5064e` | 1 | 16125 | 15680 | 445 | 445.0 | **y** | 4 | 27.148 | 3.712 | 30.860 | 378 | (hit) | `queued` | `presence:daemon-stale rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 9 | `r5b31cfe46704` | 1 | 16060 | 15680 | 380 | 380.0 | **y** | 4 | 28.375 | 3.086 | 31.461 | 250 | (hit) | `presence:present rest:awake floor:shadow:classifier:ambient` | `presence:present rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 10 | `r218673da842d` | 1 | 16153 | 15680 | 473 | 473.0 | **y** | 4 | 19.302 | 2.655 | 21.957 | 639 | (hit) | `presence:daemon-stale rest:awake floor:solo` | `presence:daemon-stale rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |

## p50 / p90 / p95, nearest rank

| span | n (clean) | p50 | p90 | p95 | min | max | n (all) | p50 (all) |
|---|---|---|---|---|---|---|---|---|
| eos -> final | 7 | 0.393 | 0.397 | 0.397 | 0.361 | 0.397 | 7 | 0.393 |
| send -> first delta (TTFT) | 7 | 1.148 | 1.202 | 1.202 | 0.351 | 1.202 | 7 | 1.148 |
| eos -> first TTS request | 7 | 2.946 | 4.193 | 4.193 | 1.655 | 4.193 | 10 | 3.212 |
| eos -> first audio sent | 7 | 6.352 | 7.901 | 7.901 | 4.306 | 7.901 | 10 | 6.699 |
| first clause -> first audio | 7 | 3.700 | 3.721 | 3.721 | 1.360 | 3.721 | 10 | 3.700 |
| total (eos -> audio.end) | 7 | 23.29 | 69.22 | 69.22 | 8.02 | 69.22 | 10 | 23.29 |
| `behind` as % of the Pi's reply wall | 7 | 51.1 | 75.6 | 75.6 | 27.7 | 75.6 | 10 | 46.8 |
| Tier A tok/s while TTS runs | 7 | 7.30 | 10.09 | 10.09 | 6.34 | 10.09 | 10 | 6.70 |
| prompt tokens per turn | 7 | 16135 | 16153 | 16153 | 16045 | 16153 | 10 | 16135 |
| cached tokens per turn | 7 | 15680 | 15680 | 15680 | 15680 | 15680 | 10 | 15680 |
| **uncached tokens per turn** (sum over requests) | 7 | 455 | 473 | 473 | 365 | 473 | 10 | 455 |
| **uncached tokens per request** | 7 | 455.0 | 473.0 | 473.0 | 365.0 | 473.0 | 10 | 455.0 |
| recall hits | 7 | 4 | 4 | 4 | 4 | 4 | 10 | 4 |
| recall embed ms | 7 | 19.302 | 28.375 | 28.375 | 16.538 | 28.375 | 10 | 20.555 |
| recall query ms | 7 | 2.655 | 3.086 | 3.086 | 1.303 | 3.086 | 10 | 2.655 |
| **recall total ms** | 7 | 21.957 | 31.461 | 31.461 | 17.841 | 31.461 | 10 | 23.187 |

- **underruns**: 8 over the 7 clean turns; 9 over all 10 joined turns (per turn: [0, 0, 0, 0, 0, 3, 1, 1, 4, 0])
- **turns that finished**: 10 of 10 (states: ['FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL'])
- **uncached tokens per request**: min 291.0, max 473.0, budget 500; requests over budget: none
- **uncached tokens per turn (all requests)**: min 291, max 473
- **cached tokens**: [15680] (the stable prefix is 15,680 = 10 x 1,568)
- **recall**: 10 rows, max total 34.436 ms, deadline 400 ms; over deadline: none
- **gate traces seen (ledger)**: ['presence:daemon-stale rest:awake floor:shadow:margin:ambient', 'presence:daemon-stale rest:awake floor:solo', 'presence:present rest:awake floor:shadow:classifier:ambient', 'presence:present rest:awake floor:shadow:margin:ambient']
- **runs.gate values**: ['presence:daemon-stale rest:awake floor:solo', 'presence:present rest:awake floor:shadow:classifier:ambient', 'queued']
- **gate admit values**: [True] (shadow admits whatever it rules)
