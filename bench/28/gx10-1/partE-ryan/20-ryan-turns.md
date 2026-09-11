# task 28 Part E: Ryan's spoken turns on Qwen3.8-Flash-Next, MTP off, prefix aligned
# generated 2026-09-11T04:42:55+00:00
# window 2026-09-11T04:34:30Z .. 2026-09-11T04:43:00Z, session reachy, store /home/ryan/.local/share/hexapod/hexapod.db (mode=ro)
# Pi journal: bench/28/gx10-1/partE-ryan/21-pi-journal-masked.txt (masked at capture)
# Part E pull windows read from bench/26/gx10-1/partE/pulls/*.summary.json (task 26 has no camera pulls; column is empty by design):

| # | turn (UTC) | run | state | anchor | STT text | eos>final s | TTFT s | eos>1st clause s | **eos>1st audio s** | 1st clause>audio s | total s | underruns | behind % | chunks | prompt / cached | Part E pull |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 04:35:20.862 | `rfbc31fdf6429` | FINAL | speech_end | "Me?" | 0.394 | 0.305 | 0.754 | **1.339** | 0.585 | 30.33 | 1 | 68.4 | 1989 | 16,183 / 0 | none |
| 2 | 04:36:08.407 | `r8a8a7a3760f4` | FINAL | speech_end | "I don't think this is in your long." | 0.396 | 0.420 | 0.885 | **1.447** | 0.562 | 26.96 | 2 | 68.2 | 1736 | 17,157 / 0 | none |
| 3 | 04:36:53.929 | `r945177d9a740` | FINAL | speech_end | "This time it's really me Richie what was running ..." | 0.397 | 0.455 | 0.934 | **1.499** | 0.565 | 37.44 | 1 | 67.8 | 2483 | 18,009 / 0 | none |
| 4 | 04:37:47.737 | `rb65d0fbbd14c` | FINAL | speech_end | "Do you know the movie Akira?" | 0.398 | 0.416 | 1.768 | **2.338** | 0.571 | 19.77 | 1 | 66.9 | 1207 | 14,021 / 0 | none |
| 5 | 04:38:17.387 | `r66276b82b74f` | FINAL | speech_end | "What about the ghost in a shall?" | 0.397 | 0.397 | 1.637 | **2.210** | 0.573 | 13.28 | 0 | 78.8 | 955 | 14,761 / 0 | none |
| 6 | 04:38:35.695 | `r312dfc455695` | FINAL | speech_end | "No, I meant the anime" | 0.407 | 0.653 | 1.500 | **2.175** | 0.675 | 36.24 | 1 | 68.5 | 2346 | 15,396 / 0 | none |
| 7 | 04:39:29.751 | `r6909a1c7613d` | FINAL | speech_end | "You mean the philosophical bit." | 0.398 | 0.413 | 1.262 | **1.852** | 0.590 | 41.47 | 0 | 67.4 | 2747 | 16,383 / 0 | none |
| 8 | 04:40:31.957 | `rdd9fbffe2682` | FINAL | speech_end | "You're very coherent compared to some of the mode..." | 0.394 | 0.381 | 1.592 | **2.187** | 0.594 | 26.60 | 1 | 68.5 | 1666 | 17,106 / 0 | none |
| 9 | 04:41:13.576 | `r2d1c52c595a6` | FINAL | speech_end | "What are you talking about ten o'clock at night i..." | 0.394 | 0.406 | 1.694 | **2.263** | 0.569 | 23.77 | 1 | 66.5 | 1482 | 17,906 / 0 | none |

mic-row pairing: max |turn ts - mic turn_marks ts| = 33 ms over 9 turns; 0 turn(s) outside 200 ms

| span | n | p50 | p90 | min | max |
|---|---|---|---|---|---|
| eos -> final s | 9 | 0.397 | 0.407 | 0.394 | 0.407 |
| send -> first delta (TTFT) s | 9 | 0.413 | 0.653 | 0.305 | 0.653 |
| eos -> first clause s | 9 | 1.500 | 1.768 | 0.754 | 1.768 |
| **eos -> first audio s** | 9 | 2.175 | 2.338 | 1.339 | 2.338 |
| first clause -> first audio s | 9 | 0.573 | 0.675 | 0.562 | 0.675 |
| total (eos -> audio.end) s | 9 | 26.964 | 41.465 | 13.279 | 41.465 |
| prompt tokens | 9 | 16,383 | 18,009 | 14,021 | 18,009 |
| cached tokens | 0 | - | - | - | - |
| underruns per turn | 9 | 1 | 2 | 0 | 2 |
| behind, % of the reply's own wall | 9 | 68.2 | 78.8 | 66.5 | 78.8 |

- turns: **9**; reached FINAL: **9**; ABORTED: 0
- underruns / chunks over the joined turns: **8 / 16611** = **0.05 per 100 chunks**
- turns whose audio overlapped a Part E pull window: **0 of 9**
- gate `presence:no-perception rest:awake floor:solo`: 8
- gate `presence:no-perception rest:awake floor:name`: 1

### `speech_end`-anchored turns only -- the population task 13 check 1 and task 14 Part F report  (n=9 turns)

| span | n | p50 | p90 | min | max |
|---|---|---|---|---|---|
| eos -> final s | 9 | 0.397 | 0.407 | 0.394 | 0.407 |
| send -> first delta (TTFT) s | 9 | 0.413 | 0.653 | 0.305 | 0.653 |
| eos -> first clause s | 9 | 1.500 | 1.768 | 0.754 | 1.768 |
| **eos -> first audio s** | 9 | 2.175 | 2.338 | 1.339 | 2.338 |
| first clause -> first audio s | 9 | 0.573 | 0.675 | 0.562 | 0.675 |
| total (eos -> audio.end) s | 9 | 26.964 | 41.465 | 13.279 | 41.465 |

### before the unplug (eos < 03:00:59Z)  (n=0 turns)

| span | n | p50 | p90 | min | max |
|---|---|---|---|---|---|
| eos -> final s | 0 | - | - | - | - |
| send -> first delta (TTFT) s | 0 | - | - | - | - |
| eos -> first clause s | 0 | - | - | - | - |
| **eos -> first audio s** | 0 | - | - | - | - |
| first clause -> first audio s | 0 | - | - | - | - |
| total (eos -> audio.end) s | 0 | - | - | - | - |

### after the replug (eos > 03:01:03Z)  (n=9 turns)

| span | n | p50 | p90 | min | max |
|---|---|---|---|---|---|
| eos -> final s | 9 | 0.397 | 0.407 | 0.394 | 0.407 |
| send -> first delta (TTFT) s | 9 | 0.413 | 0.653 | 0.305 | 0.653 |
| eos -> first clause s | 9 | 1.500 | 1.768 | 0.754 | 1.768 |
| **eos -> first audio s** | 9 | 2.175 | 2.338 | 1.339 | 2.338 |
| first clause -> first audio s | 9 | 0.573 | 0.675 | 0.562 | 0.675 |
| total (eos -> audio.end) s | 9 | 26.964 | 41.465 | 13.279 | 41.465 |

### audio overlapping a pull ON THE LINK  (n=0 turns)

| span | n | p50 | p90 | min | max |
|---|---|---|---|---|---|
| eos -> final s | 0 | - | - | - | - |
| send -> first delta (TTFT) s | 0 | - | - | - | - |
| eos -> first clause s | 0 | - | - | - | - |
| **eos -> first audio s** | 0 | - | - | - | - |
| first clause -> first audio s | 0 | - | - | - | - |
| total (eos -> audio.end) s | 0 | - | - | - | - |

### no pull on the link at the time  (n=9 turns)

| span | n | p50 | p90 | min | max |
|---|---|---|---|---|---|
| eos -> final s | 9 | 0.397 | 0.407 | 0.394 | 0.407 |
| send -> first delta (TTFT) s | 9 | 0.413 | 0.653 | 0.305 | 0.653 |
| eos -> first clause s | 9 | 1.500 | 1.768 | 0.754 | 1.768 |
| **eos -> first audio s** | 9 | 2.175 | 2.338 | 1.339 | 2.338 |
| first clause -> first audio s | 9 | 0.573 | 0.675 | 0.562 | 0.675 |
| total (eos -> audio.end) s | 9 | 26.964 | 41.465 | 13.279 | 41.465 |

- no turn has an eos inside the carrier gap 03:00:59.966 .. 03:01:03.258: True
