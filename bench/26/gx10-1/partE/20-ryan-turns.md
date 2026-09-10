# task 26 Part E: Ryan's spoken turns, the brain on the DeepSeek pair
# generated 2026-09-10T20:53:31+00:00
# window 2026-09-10T20:28:00Z .. 2026-09-10T20:47:00Z, session reachy, store /home/ryan/.local/share/hexapod/hexapod.db (mode=ro)
# Pi journal: bench/26/gx10-1/partE/21-pi-journal-masked.txt (masked at capture)
# Part E pull windows read from bench/26/gx10-1/partE/pulls/*.summary.json (task 26 has no camera pulls; column is empty by design):

| # | turn (UTC) | run | state | anchor | STT text | eos>final s | TTFT s | eos>1st clause s | **eos>1st audio s** | 1st clause>audio s | total s | underruns | behind % | chunks | prompt / cached | Part E pull |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 20:29:39.343 | `rbbf22f56257e` | FINAL | commit | "Ever s." | 0.056 | 0.432 | 1.277 | **1.866** | 0.589 | 26.21 | 1 | 73.1 | 1410 | 13,026 / 0 | none |
| 2 | 20:31:26.537 | `r1c9eabaa3b54` | FINAL | speech_end | "Here we cheer." | 0.400 | 0.428 | 1.139 | **2.256** | 1.117 | 26.23 | 2 | 71.5 | 1361 | 13,283 / 0 | none |
| 3 | 20:42:57.209 | `ra7bcbd92e030` | FINAL | speech_end | "Iichi, are you there?" | 0.396 | 0.431 | 1.410 | **2.528** | 1.118 | 15.49 | 2 | 70.4 | 755 | 13,537 / 0 | none |
| 4 | 20:43:26.322 | `rcb318b168af7` | FINAL | speech_end | "We're testing a different voice or not voice but ..." | 0.397 | 0.606 | 1.595 | **2.401** | 0.806 | 31.32 | 3 | 72.6 | 1678 | 13,963 / 0 | none |
| 5 | 20:44:08.771 | `rcaaf4e4407a4` | FINAL | speech_end | "Tell me about the movie Akira." | 0.410 | 3.737 | 4.817 | **5.536** | 0.719 | 64.36 | 4 | 72.2 | 3485 | 13,131 / 0 | none |
| 6 | 20:45:32.393 | `r3827225ca46a` | FINAL | speech_end | "Yeah, I'm just testing small talk." | 0.394 | 0.550 | 1.808 | **2.530** | 0.721 | 24.72 | 1 | 72.9 | 1242 | 13,736 / 0 | none |

mic-row pairing: max |turn ts - mic turn_marks ts| = 22 ms over 6 turns; 0 turn(s) outside 200 ms

| span | n | p50 | p90 | min | max |
|---|---|---|---|---|---|
| eos -> final s | 6 | 0.397 | 0.410 | 0.056 | 0.410 |
| send -> first delta (TTFT) s | 6 | 0.550 | 3.737 | 0.428 | 3.737 |
| eos -> first clause s | 6 | 1.595 | 4.817 | 1.139 | 4.817 |
| **eos -> first audio s** | 6 | 2.528 | 5.536 | 1.866 | 5.536 |
| first clause -> first audio s | 6 | 0.806 | 1.118 | 0.589 | 1.118 |
| total (eos -> audio.end) s | 6 | 26.235 | 64.362 | 15.492 | 64.362 |
| prompt tokens | 6 | 13,537 | 13,963 | 13,026 | 13,963 |
| cached tokens | 0 | - | - | - | - |
| underruns per turn | 6 | 2 | 4 | 1 | 4 |
| behind, % of the reply's own wall | 6 | 72.6 | 73.1 | 70.4 | 73.1 |

- turns: **6**; reached FINAL: **6**; ABORTED: 0
- underruns / chunks over the joined turns: **13 / 9931** = **0.13 per 100 chunks**
- turns whose audio overlapped a Part E pull window: **0 of 6**
- gate `presence:no-perception rest:awake floor:solo`: 6

### `speech_end`-anchored turns only -- the population task 13 check 1 and task 14 Part F report  (n=5 turns)

| span | n | p50 | p90 | min | max |
|---|---|---|---|---|---|
| eos -> final s | 5 | 0.397 | 0.410 | 0.394 | 0.410 |
| send -> first delta (TTFT) s | 5 | 0.550 | 3.737 | 0.428 | 3.737 |
| eos -> first clause s | 5 | 1.595 | 4.817 | 1.139 | 4.817 |
| **eos -> first audio s** | 5 | 2.528 | 5.536 | 2.256 | 5.536 |
| first clause -> first audio s | 5 | 0.806 | 1.118 | 0.719 | 1.118 |
| total (eos -> audio.end) s | 5 | 26.235 | 64.362 | 15.492 | 64.362 |

### before the unplug (eos < 03:00:59Z)  (n=0 turns)

| span | n | p50 | p90 | min | max |
|---|---|---|---|---|---|
| eos -> final s | 0 | - | - | - | - |
| send -> first delta (TTFT) s | 0 | - | - | - | - |
| eos -> first clause s | 0 | - | - | - | - |
| **eos -> first audio s** | 0 | - | - | - | - |
| first clause -> first audio s | 0 | - | - | - | - |
| total (eos -> audio.end) s | 0 | - | - | - | - |

### after the replug (eos > 03:01:03Z)  (n=6 turns)

| span | n | p50 | p90 | min | max |
|---|---|---|---|---|---|
| eos -> final s | 6 | 0.397 | 0.410 | 0.056 | 0.410 |
| send -> first delta (TTFT) s | 6 | 0.550 | 3.737 | 0.428 | 3.737 |
| eos -> first clause s | 6 | 1.595 | 4.817 | 1.139 | 4.817 |
| **eos -> first audio s** | 6 | 2.528 | 5.536 | 1.866 | 5.536 |
| first clause -> first audio s | 6 | 0.806 | 1.118 | 0.589 | 1.118 |
| total (eos -> audio.end) s | 6 | 26.235 | 64.362 | 15.492 | 64.362 |

### audio overlapping a pull ON THE LINK  (n=0 turns)

| span | n | p50 | p90 | min | max |
|---|---|---|---|---|---|
| eos -> final s | 0 | - | - | - | - |
| send -> first delta (TTFT) s | 0 | - | - | - | - |
| eos -> first clause s | 0 | - | - | - | - |
| **eos -> first audio s** | 0 | - | - | - | - |
| first clause -> first audio s | 0 | - | - | - | - |
| total (eos -> audio.end) s | 0 | - | - | - | - |

### no pull on the link at the time  (n=6 turns)

| span | n | p50 | p90 | min | max |
|---|---|---|---|---|---|
| eos -> final s | 6 | 0.397 | 0.410 | 0.056 | 0.410 |
| send -> first delta (TTFT) s | 6 | 0.550 | 3.737 | 0.428 | 3.737 |
| eos -> first clause s | 6 | 1.595 | 4.817 | 1.139 | 4.817 |
| **eos -> first audio s** | 6 | 2.528 | 5.536 | 1.866 | 5.536 |
| first clause -> first audio s | 6 | 0.806 | 1.118 | 0.589 | 1.118 |
| total (eos -> audio.end) s | 6 | 26.235 | 64.362 | 15.492 | 64.362 |

- no turn has an eos inside the carrier gap 03:00:59.966 .. 03:01:03.258: True
