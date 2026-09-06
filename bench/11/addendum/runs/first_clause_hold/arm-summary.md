# addendum arm 2: first_clause_hold: per turn, and the percentiles

`clean` = the mic row is anchored on `speech_end` (task 10's rule, kept).

| # | run | clean | eos>final | TTFT | eos>tts req | eos>audio | first clause>first audio | total (eos>audio.end) | underruns | behind % | tok/s | prompt tok | cached tok | uncached tok |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r11167eb508ff` | y | 0.393 | 1.199 | 2.081 | 2.877 | 0.796 | 3.79 | 1 | 26.3 | 11.63 | 16130 | 15680 | 450 |
| 2 | `r573af2d1bc62` | y | 0.393 | 2.588 | 3.047 | 4.771 | 1.724 | 30.03 | 3 | 77.1 | 4.19 | 16202 | 15680 | 522 |
| 3 | `r7aae4cf1ea41` | y | 0.393 | 1.190 | 3.168 | 4.413 | 1.245 | 18.82 | 1 | 67.9 | 3.05 | 16132 | 15680 | 452 |
| 4 | `rb927f6ff9d28` | y | 0.393 | 1.053 | 2.751 | 3.650 | 0.899 | 31.23 | 1 | 76.8 | 4.46 | 16153 | 15680 | 473 |
| 5 | `rd5bb1586fdd7` | y | 0.393 | 1.895 | 2.883 | 3.795 | 0.912 | 14.13 | 3 | 70.8 | 2.94 | 16175 | 15680 | 495 |
| 6 | `rd0b06008083d` | y | 0.393 | 1.195 | 3.085 | 3.991 | 0.906 | 21.54 | 2 | 72.1 | 4.25 | 16161 | 15680 | 481 |
| 7 | `r54ab01bfd6ab` | y | 0.393 | 0.335 | 2.043 | 2.945 | 0.902 | 14.06 | 2 | 67.4 | 2.60 | 16127 | 15680 | 447 |
| 8 | `rdf5af68df2ec` | y | 0.365 | 0.321 | 1.113 | 1.913 | 0.801 | 2.67 | 1 | 23.9 | 11.21 | 16117 | 15680 | 437 |
| 9 | `r369830a8ac97` | y | 0.413 | 2.099 | 4.528 | 6.794 | 2.266 | 22.80 | 2 | 64.7 | 3.00 | 16203 | 15680 | 523 |
| 10 | `rc6aec1dbf6a9` | y | 0.396 | 1.905 | 2.408 | 3.312 | 0.904 | 24.95 | 2 | 77.1 | 5.43 | 16184 | 15680 | 504 |

## Slice 2 per turn: the tokens against the budget, recall, and the gates

Budget: the volatile tail is **500 tokens**, recall inside it (`blocks.TAIL_BUDGET_TOKENS`). `uncached` is the whole uncached prompt -- the tail *plus* the chat template's framing -- so it is an upper bound on the tail and the verdict below is conservative.

| # | run | requests | prompt | cached | uncached | uncached/request | <= budget | recall hits | embed ms | query ms | recall total ms | recall chars | recall reason | runs.gate | gate trace (ledger) | modes | admit |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r11167eb508ff` | 1 | 16130 | 15680 | 450 | 450.0 | **y** | 4 | 25.642 | 2.438 | 28.080 | 398 | (hit) | `presence:present rest:awake floor:shadow:classifier:ambient` | `presence:present rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 2 | `r573af2d1bc62` | 2 | 16202 | 15680 | 522 | 261.0 | **y** | 4 | 28.690 | 2.924 | 31.614 | 550 | (hit) | `presence:present rest:awake floor:shadow:classifier:ambient` | `presence:present rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 3 | `r7aae4cf1ea41` | 2 | 16132 | 15680 | 452 | 226.0 | **y** | 3 | 27.596 | 3.589 | 31.185 | 389 | (hit) | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 4 | `rb927f6ff9d28` | 2 | 16153 | 15680 | 473 | 236.5 | **y** | 4 | 14.359 | 1.528 | 15.887 | 415 | (hit) | `presence:daemon-stale rest:awake floor:solo` | `presence:daemon-stale rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 5 | `rd5bb1586fdd7` | 2 | 16175 | 15680 | 495 | 247.5 | **y** | 4 | 26.051 | 4.741 | 30.792 | 514 | (hit) | `presence:present rest:awake floor:shadow:classifier:ambient` | `presence:present rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 6 | `rd0b06008083d` | 2 | 16161 | 15680 | 481 | 240.5 | **y** | 4 | 27.365 | 2.570 | 29.935 | 446 | (hit) | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 7 | `r54ab01bfd6ab` | 2 | 16127 | 15680 | 447 | 223.5 | **y** | 4 | 12.974 | 1.640 | 14.614 | 366 | (hit) | `presence:daemon-stale rest:awake floor:solo` | `presence:daemon-stale rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 8 | `rdf5af68df2ec` | 1 | 16117 | 15680 | 437 | 437.0 | **y** | 4 | 12.738 | 1.875 | 14.613 | 358 | (hit) | `presence:daemon-stale rest:awake floor:solo` | `presence:daemon-stale rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 9 | `r369830a8ac97` | 2 | 16203 | 15680 | 523 | 261.5 | **y** | 4 | 28.160 | 3.025 | 31.185 | 595 | (hit) | `presence:present rest:awake floor:shadow:margin:ambient` | `presence:present rest:awake floor:shadow:margin:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 10 | `rc6aec1dbf6a9` | 2 | 16184 | 15680 | 504 | 252.0 | **y** | 4 | 28.697 | 4.588 | 33.285 | 525 | (hit) | `presence:present rest:awake floor:shadow:classifier:ambient` | `presence:present rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |

## The first-clause hold, per turn

| # | run | mode | requests | first clause chars | first clause>first audio | hold s | hold release | continuation prompt tok |
|---|---|---|---|---|---|---|---|---|
| 1 | `r11167eb508ff` | first_clause_hold | 1 | 17 | 0.796 | 0.000 | - | - |
| 2 | `r573af2d1bc62` | first_clause_hold | 2 | 88 | 1.724 | 0.502 | audio_sent | 16202 |
| 3 | `r7aae4cf1ea41` | first_clause_hold | 2 | 85 | 1.245 | 1.006 | audio_sent | 16132 |
| 4 | `rb927f6ff9d28` | first_clause_hold | 2 | 82 | 0.899 | 1.006 | audio_sent | 16153 |
| 5 | `rd5bb1586fdd7` | first_clause_hold | 2 | 51 | 0.912 | 1.004 | audio_sent | 16175 |
| 6 | `rd0b06008083d` | first_clause_hold | 2 | 50 | 0.906 | 1.005 | audio_sent | 16161 |
| 7 | `r54ab01bfd6ab` | first_clause_hold | 2 | 60 | 0.902 | 1.003 | audio_sent | 16127 |
| 8 | `rdf5af68df2ec` | first_clause_hold | 1 | 18 | 0.801 | 0.000 | - | - |
| 9 | `r369830a8ac97` | first_clause_hold | 2 | 63 | 2.266 | 2.763 | audio_sent | 16203 |
| 10 | `rc6aec1dbf6a9` | first_clause_hold | 2 | 23 | 0.904 | 1.004 | audio_sent | 16184 |

## p50 / p90 / p95, nearest rank

| span | n (clean) | p50 | p90 | p95 | min | max | n (all) | p50 (all) |
|---|---|---|---|---|---|---|---|---|
| eos -> final | 10 | 0.393 | 0.413 | 0.413 | 0.365 | 0.413 | 10 | 0.393 |
| send -> first delta (TTFT) | 10 | 1.199 | 2.588 | 2.588 | 0.321 | 2.588 | 10 | 1.199 |
| eos -> first TTS request | 10 | 2.883 | 4.528 | 4.528 | 1.113 | 4.528 | 10 | 2.883 |
| eos -> first audio sent | 10 | 3.795 | 6.794 | 6.794 | 1.913 | 6.794 | 10 | 3.795 |
| first clause -> first audio | 10 | 0.906 | 2.266 | 2.266 | 0.796 | 2.266 | 10 | 0.906 |
| total (eos -> audio.end) | 10 | 21.54 | 31.23 | 31.23 | 2.67 | 31.23 | 10 | 21.54 |
| `behind` as % of the Pi's reply wall | 10 | 70.8 | 77.1 | 77.1 | 23.9 | 77.1 | 10 | 70.8 |
| Tier A tok/s while TTS runs | 10 | 4.25 | 11.63 | 11.63 | 2.60 | 11.63 | 10 | 4.25 |
| prompt tokens per turn | 10 | 16161 | 16203 | 16203 | 16117 | 16203 | 10 | 16161 |
| cached tokens per turn | 10 | 15680 | 15680 | 15680 | 15680 | 15680 | 10 | 15680 |
| **uncached tokens per turn** (sum over requests) | 10 | 481 | 523 | 523 | 437 | 523 | 10 | 481 |
| **uncached tokens per request** | 10 | 252.0 | 450.0 | 450.0 | 223.5 | 450.0 | 10 | 252.0 |
| recall hits | 10 | 4 | 4 | 4 | 3 | 4 | 10 | 4 |
| recall embed ms | 10 | 27.365 | 28.697 | 28.697 | 12.738 | 28.697 | 10 | 27.365 |
| recall query ms | 10 | 2.924 | 4.741 | 4.741 | 1.528 | 4.741 | 10 | 2.924 |
| **recall total ms** | 10 | 30.792 | 33.285 | 33.285 | 14.613 | 33.285 | 10 | 30.792 |
| requests per turn | 10 | 2 | 2 | 2 | 1 | 2 | 10 | 2 |
| first clause chars | 10 | 60 | 88 | 88 | 17 | 88 | 10 | 60 |
| hold s | 10 | 1.004 | 2.763 | 2.763 | 0.000 | 2.763 | 10 | 1.004 |
| continuation prompt tokens | 8 | 16161 | 16203 | 16203 | 16127 | 16203 | 8 | 16161 |

- **underruns**: 18 over the 10 clean turns; 18 over all 10 joined turns (per turn: [1, 3, 1, 1, 3, 2, 2, 1, 2, 2])
- **turns that finished**: 10 of 10 (states: ['FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL'])
- **uncached tokens per request**: min 223.5, max 450.0, budget 500; requests over budget: none
- **uncached tokens per turn (all requests)**: min 437, max 523
- **cached tokens**: [15680] (the stable prefix is 15,680 = 10 x 1,568)
- **recall**: 10 rows, max total 33.285 ms, deadline 400 ms; over deadline: none
- **gate traces seen (ledger)**: ['presence:daemon-stale rest:awake floor:shadow:classifier:ambient', 'presence:daemon-stale rest:awake floor:solo', 'presence:present rest:awake floor:shadow:classifier:ambient', 'presence:present rest:awake floor:shadow:margin:ambient']
- **runs.gate values**: ['presence:daemon-stale rest:awake floor:shadow:classifier:ambient', 'presence:daemon-stale rest:awake floor:solo', 'presence:present rest:awake floor:shadow:classifier:ambient', 'presence:present rest:awake floor:shadow:margin:ambient']
- **gate admit values**: [True] (shadow admits whatever it rules)
