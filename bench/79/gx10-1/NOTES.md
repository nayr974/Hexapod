# Task 79 -- how often was a reply recorded `silent` while it was being spoken

All numbers on gx10-1, read from the live store **read-only**
(`file:~/.local/share/hexapod/hexapod.db?mode=ro`, nothing copied off it).
Box clock, `date -u`, at the read: **2026-09-23T23:37:32Z**.

Scripts here are the queries: `count.py` (both provenances, one pass),
`by_day.py` (the same reader split by the day of the run's terminal),
`lied.csv` (one row per reply the lie was told about).

## What is being counted

`driven.py`'s terminal branch wrote the outcome when `self.audio_open` was
False. `audio_open` is the **session's** flag -- set at the speaking socket's
`audio.start`, cleared at its `audio.end` -- so at a run's terminal it was
False exactly when no audio was flowing on that session at that instant, and
the write it produced for a `final` terminal was `'silent'`. A reply whose own
first PCM had not gone out yet was therefore recorded as having made no sound,
for as long as it then took to speak it.

## EXACT -- the `speech_outcome_set` stamp rows (task 75 B.2)

| | |
|---|---|
| stamp rows | **6** |
| window | 2026-09-23T22:52:41.475Z .. 22:56:44.538Z |
| replies stamped | 6 |
| writes from the terminal arm (`terminal` non-null) | **0** |
| `silent`-then-corrected pairs | **0** |

**The zero is shown a window it must find rows in.** The six replies are put
back through the reconstruction (`exact.cross_check` in `count.json`): every
one of them had its first PCM **3.40 to 28.41 s BEFORE** its terminal, so
`audio_open` was True when the terminal landed and no terminal write was owed
on any of them. The zero is the stamps agreeing with the traces, not a reader
that cannot see. The provenance simply does not reach back far enough -- the
stamps begin at the restart that carried task 75 B, 45 minutes before this
read.

## RECONSTRUCTED -- `runs` terminal against the reply's `tts_trace`

Terminal = `min(runs.ts)` for the run's terminal state. First PCM and last sent
frame = `tts_trace.t0_ts` plus `totals.t_first_chunk_ms` / `t_last_sent_ms`
(`tts_trace` rows are NOT double-encoded, and `ts` is the column, not a key).
A terminal that fell inside **another** reply's audio on the same session is
excluded: there `audio_open` was True and the old code wrote nothing at all
(2 such replies on the live session).

Population split by `session_id` before anything is counted.

| | live (`reachy`) | bench sessions |
|---|---|---|
| driven replies with a trace and a terminal | 1,760 | 46 |
| terminal before the reply's first PCM | **254 (14.4 %)** | 15 (32.6 %) |
| first PCM after the terminal: min / p50 / max | 0.171 / 0.567 / 6.508 s | 0.594 / 4.067 / 45.923 s |
| `silent` held: min / p50 / p95 / max | 0.213 / 2.359 / 6.726 / **20.349 s** | 1.048 / 18.152 / 80.610 / 123.139 s |
| total time the column lied | **763.2 s** | 504.5 s |
| what those replies turned out to be | 204 spoken, 35 cancelled, 12 cut, 3 NULL | 10 spoken, 3 cut, 2 cancelled |
| window | 2026-09-07T10:19Z .. 2026-09-23T22:55Z | 2026-09-07 .. 2026-09-12 |

The column was corrected in every case that produced audio, because
`audio.start` clears the recorder's `marked` flag; 45 of the live 254 were
corrected by a cancel rather than by `audio.end`, so they ended `cut` or
`cancelled`. What the correction cannot undo is the interval: for a median
2.36 s, and once for 20.3 s, `turns.speech_outcome` read `'silent'` about a
reply the robot was speaking out loud -- and any reader that looked in that
interval (the digest, the corpus, task 75's `SpeechProbe`) read it.

## The rate is not one rate (`by_day.txt`)

| day | driven | lied | share | held p50 | held max |
|---|---|---|---|---|---|
| 2026-09-07 | 200 | 11 | 0.055 | 2.002 | 2.974 |
| 2026-09-11 | 239 | 23 | 0.096 | 2.194 | 5.688 |
| 2026-09-12 | 159 | 12 | 0.075 | 2.816 | 4.626 |
| 2026-09-13 | 106 | 30 | 0.283 | 2.335 | 20.349 |
| 2026-09-14 | 124 | 32 | 0.258 | 2.274 | 10.000 |
| 2026-09-15 | 132 | 19 | 0.144 | 2.277 | 7.068 |
| 2026-09-16 | 140 | 48 | 0.343 | 2.378 | 8.020 |
| 2026-09-17 | 50 | 19 | 0.380 | 2.186 | 13.192 |
| 2026-09-18 | 58 | 14 | 0.241 | 2.092 | 13.561 |
| 2026-09-19 | 128 | 20 | 0.156 | 3.346 | 18.421 |
| 2026-09-20 | 31 | 8 | 0.258 | 3.443 | 5.905 |
| 2026-09-21 | 68 | 13 | 0.191 | 3.188 | 5.649 |
| 2026-09-22 | 37 | 4 | 0.108 | 1.963 | 5.026 |
| 2026-09-23 | 69 | 3 | 0.043 | 3.217 | 4.456 |

(2026-09-08 and 09-10 hold 9 and 18 driven replies and none of them lied.)

**Today's three**, and they are the brief's own measurement arriving twice from
different instruments: `r75b56f65f181` (+0.519 s), `rcd616dccf825` (+0.521 s),
`re782f8d5dfe3` (+0.520 s) -- terminal to first PCM, against task 75 Part A's
0.41 to 0.59 s over its eight calls. Every one of the three was `spoken`, and
each read `'silent'` for 3.2 to 4.5 s while it was being said.

`lied.csv` is the unfiltered per-row table: 271 rows = 254 live + 15 bench + 2
live replies whose terminal fell inside another reply's audio.

---

## CORRECTION, 2026-09-24T00:0xZ — THE BENCH COLUMN OF THE TABLE ABOVE IS WRONG

**The bench column was computed over all 15 bench rows of `lied.csv`, which is
the UNFILTERED table.** `count.json`'s own bench block, which applies the
predicate this file states, reads:

| | this file said | `count.json` says |
| --- | --- | --- |
| bench replies where the terminal preceded the first PCM | 15 (32.6 %) | **10 (21.7 %)** |
| `silent` held, p50 | 18.152 s | **4.466 s** |
| `silent` held, max | 123.139 s | **72.716 s** |
| `silent` held, total | — | **213.9 s** |

Reproduce both:

```
python3 -c "import json; print(json.load(open('count.json'))['reconstructed']['bench'])"
python3 -c "
import csv, statistics as st
b=[r for r in csv.DictReader(open('lied.csv')) if r['session']!='reachy']
h=[float(r['silent_held_s']) for r in b]
print(len(b), st.median(h), max(h))"     # -> 15 18.152 123.139, the wrong column
```

Five bench rows in `lied.csv` are replies whose terminal fell inside another
reply's audio — the same class this file excludes for the live session one
paragraph above, and states it excludes. The exclusion was applied to the live
column and not to the bench one.

**The live column is unaffected**: 1,760 / 254 / 14.4 % / p50 2.359 / max
20.349 / 763.2 s reproduce `count.json` exactly, and an independent
re-derivation from the schema read 252 lies with the same gap distribution.

**This error travelled.** It is in this file's table, and from here into commit
`74eabaf0`'s message, which is pushed and stays as it is — the log is not
rewritten. It was found by the agent writing `docs/results/79-*.md` while
checking every figure it had been handed, and the refutation had already been
sitting in the orchestrator's own independent re-derivation, which counted
**9** bench lies against this file's 15 and was not compared with it. A number
re-derived and then not compared is a check not taken.

