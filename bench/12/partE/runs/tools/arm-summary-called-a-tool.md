# parte-tools: the six turns that actually called a tool: per turn, and the percentiles

**Subset**: positions [1, 2, 5, 6, 8, 10] of `run_ids.txt` (6 of 10 turns). The numbering is the whole arm's.

`clean` = the mic row is anchored on `speech_end` (task 10's rule, kept).

| # | run | clean | eos>final | TTFT | eos>tts req | eos>audio | first clause>first audio | total (eos>audio.end) | underruns | behind % | tok/s | prompt tok | cached tok | uncached tok |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r1731e8f54e9e` | y | 0.393 | 26.022 | 26.708 | 29.853 | 3.145 | 34.04 | - | - | 9.39 | 16347 | 14112 | 2235 |
| 2 | `r12d7b36da7a5` | y | 0.365 | 16.209 | 18.066 | 21.771 | 3.706 | 77.18 | - | - | 1.79 | 16482 | 14112 | 2370 |
| 5 | `r11c9aecfb70d` | y | 0.397 | 1.146 | 3.117 | 4.029 | 0.912 | 43.25 | - | - | 1.96 | 16245 | 14112 | 2133 |
| 6 | `r47c30d30532b` | y | 0.364 | - | - | - | - | - | - | - | - | 15941 | 14112 | 1829 |
| 8 | `rff625ef69402` | y | 0.364 | 5.842 | 16.485 | 20.206 | 3.721 | 33.07 | - | - | 2.57 | 16207 | 14112 | 2095 |
| 10 | `rb589eb4239b6` | y | 0.392 | 1.972 | 2.956 | 3.872 | 0.916 | 38.25 | - | - | 3.46 | 16499 | 14112 | 2387 |

## Slice 2 per turn: the tokens against the budget, recall, and the gates

Budget: the volatile tail is **500 tokens**, recall inside it (`blocks.TAIL_BUDGET_TOKENS`). `uncached` is the whole uncached prompt -- the tail *plus* the chat template's framing -- so it is an upper bound on the tail and the verdict below is conservative.

| # | run | requests | prompt | cached | uncached | uncached/request | <= budget | recall hits | embed ms | query ms | recall total ms | recall chars | recall reason | runs.gate | gate trace (ledger) | modes | admit |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r1731e8f54e9e` | 1 | 16347 | 14112 | 2235 | 2235.0 | **n** | 4 | 21.342 | 3.512 | 24.854 | 398 | (hit) | `presence:present rest:awake floor:shadow:classifier:ambient` | `presence:present rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 2 | `r12d7b36da7a5` | 1 | 16482 | 14112 | 2370 | 2370.0 | **n** | 3 | 22.829 | 2.303 | 25.132 | 596 | (hit) | `presence:daemon-stale rest:awake floor:classifier:respond` | `presence:daemon-stale rest:awake floor:classifier:respond` | floor=shadow,presence=shadow,rest=shadow | True |
| 5 | `r11c9aecfb70d` | 2 | 16245 | 14112 | 2133 | 1066.5 | **n** | 4 | 16.990 | 1.626 | 18.616 | 474 | (hit) | `presence:daemon-stale rest:awake floor:solo` | `presence:daemon-stale rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 6 | `r47c30d30532b` | 1 | 15941 | 14112 | 1829 | 1829.0 | **n** | 2 | 28.262 | 4.315 | 32.577 | 254 | (hit) | `presence:present rest:awake floor:classifier:respond` | `presence:present rest:awake floor:classifier:respond` | floor=shadow,presence=shadow,rest=shadow | True |
| 8 | `rff625ef69402` | 1 | 16207 | 14112 | 2095 | 2095.0 | **n** | 3 | 16.386 | 2.624 | 19.010 | 496 | (hit) | `presence:present rest:awake floor:shadow:classifier:ambient` | `presence:present rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 10 | `rb589eb4239b6` | 2 | 16499 | 14112 | 2387 | 1193.5 | **n** | 4 | 19.545 | 3.820 | 23.365 | 500 | (hit) | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |

## The first-clause hold, per turn

| # | run | mode | requests | first clause chars | first clause>first audio | hold s | hold release | continuation prompt tok |
|---|---|---|---|---|---|---|---|---|
| 1 | `r1731e8f54e9e` | first_clause_hold | 1 | 0 | 3.145 | 0.000 | - | - |
| 2 | `r12d7b36da7a5` | first_clause_hold | 1 | 0 | 3.706 | 0.000 | - | - |
| 5 | `r11c9aecfb70d` | first_clause_hold | 2 | 63 | 0.912 | 1.003 | audio_sent | 16033 |
| 6 | `r47c30d30532b` | first_clause_hold | 1 | 0 | - | 0.000 | - | - |
| 8 | `rff625ef69402` | first_clause_hold | 1 | 0 | 3.721 | 0.000 | - | - |
| 10 | `rb589eb4239b6` | first_clause_hold | 2 | 28 | 0.916 | 1.003 | audio_sent | 16023 |

## p50 / p90 / p95, nearest rank

| span | n (clean) | p50 | p90 | p95 | min | max | n (all) | p50 (all) |
|---|---|---|---|---|---|---|---|---|
| eos -> final | 6 | 0.392 | 0.397 | 0.397 | 0.364 | 0.397 | 6 | 0.392 |
| send -> first delta (TTFT) | 5 | 5.842 | 26.022 | 26.022 | 1.146 | 26.022 | 5 | 5.842 |
| eos -> first TTS request | 5 | 16.485 | 26.708 | 26.708 | 2.956 | 26.708 | 5 | 16.485 |
| eos -> first audio sent | 5 | 20.206 | 29.853 | 29.853 | 3.872 | 29.853 | 5 | 20.206 |
| first clause -> first audio | 5 | 3.145 | 3.721 | 3.721 | 0.912 | 3.721 | 5 | 3.145 |
| total (eos -> audio.end) | 5 | 38.25 | 77.18 | 77.18 | 33.07 | 77.18 | 5 | 38.25 |
| `behind` as % of the Pi's reply wall | 0 | - | - | - | - | - | 0 | - |
| Tier A tok/s while TTS runs | 5 | 2.57 | 9.39 | 9.39 | 1.79 | 9.39 | 5 | 2.57 |
| prompt tokens per turn | 6 | 16347 | 16499 | 16499 | 15941 | 16499 | 6 | 16347 |
| cached tokens per turn | 6 | 14112 | 14112 | 14112 | 14112 | 14112 | 6 | 14112 |
| **uncached tokens per turn** (sum over requests) | 6 | 2235 | 2387 | 2387 | 1829 | 2387 | 6 | 2235 |
| **uncached tokens per request** | 6 | 2095.0 | 2370.0 | 2370.0 | 1066.5 | 2370.0 | 6 | 2095.0 |
| recall hits | 6 | 4 | 4 | 4 | 2 | 4 | 6 | 4 |
| recall embed ms | 6 | 21.342 | 28.262 | 28.262 | 16.386 | 28.262 | 6 | 21.342 |
| recall query ms | 6 | 3.512 | 4.315 | 4.315 | 1.626 | 4.315 | 6 | 3.512 |
| **recall total ms** | 6 | 24.854 | 32.577 | 32.577 | 18.616 | 32.577 | 6 | 24.854 |
| requests per turn | 6 | 1 | 2 | 2 | 1 | 2 | 6 | 1 |
| first clause chars | 6 | 0 | 63 | 63 | 0 | 63 | 6 | 0 |
| hold s | 6 | 0.000 | 1.003 | 1.003 | 0.000 | 1.003 | 6 | 0.000 |
| continuation prompt tokens | 2 | 16033 | 16033 | 16033 | 16023 | 16033 | 2 | 16033 |

- **underruns**: 0 over the 0 clean turns; 0 over all 0 joined turns (per turn: [])
- **turns that finished**: 5 of 6 (states: ['FINAL', 'FINAL', 'FINAL', 'ERROR', 'FINAL', 'FINAL'])
- **uncached tokens per request**: min 1066.5, max 2370.0, budget 500; requests over budget: [1, 2, 5, 6, 8, 10]
- **uncached tokens per turn (all requests)**: min 1829, max 2387
- **cached tokens**: [14112] (the stable prefix is 15,680 = 10 x 1,568)
- **recall**: 6 rows, max total 32.577 ms, deadline 400 ms; over deadline: none
- **gate traces seen (ledger)**: ['presence:daemon-stale rest:awake floor:classifier:respond', 'presence:daemon-stale rest:awake floor:shadow:classifier:ambient', 'presence:daemon-stale rest:awake floor:solo', 'presence:present rest:awake floor:classifier:respond', 'presence:present rest:awake floor:shadow:classifier:ambient']
- **runs.gate values**: ['presence:daemon-stale rest:awake floor:classifier:respond', 'presence:daemon-stale rest:awake floor:shadow:classifier:ambient', 'presence:daemon-stale rest:awake floor:solo', 'presence:present rest:awake floor:classifier:respond', 'presence:present rest:awake floor:shadow:classifier:ambient']
- **gate admit values**: [True] (shadow admits whatever it rules)
