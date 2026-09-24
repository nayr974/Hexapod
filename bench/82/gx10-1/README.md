# Task 82 Part A (gx10-1): how long Ryan waits between finishing speaking and his turn being admitted

Read, measured, written 2026-09-24 on gx10-1. **Nothing was changed, restarted,
deployed or committed.** The live store was opened
`file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro`, `uri=True`; the brain
(pid 3485469) was read only through `/proc/3485469/environ` by one grepped name
at a time and through the log file it already writes. Nothing was sent to the
STT service, the TTS service, the robot or gx10-2. **No transcript, partial or
turn text of any length appears in this directory.**

## Artefacts

| file | what |
|---|---|
| `a1_distributions.py` | the store read: every table with the SQL that produced it. **Run**; output in `a1_distributions.txt`. |
| `a1_distributions.txt` | its output, 2026-09-24T02:5xZ. |
| `a2_finalize_paths.sh` | the two things that are **not in the store**: which of the eight endpointer paths committed each turn, and the live VAD hold. Counts and durations only, never a line of the log. **Run**; output in `a2_finalize_paths.txt`. |
| `a2_finalize_paths.txt` | its output. |

## THE HEADLINE

Over Ryan's turns on session `reachy`, the p50 wall time from the end of his
speech to his run being admitted is **408.6 ms**, and **86 % of it is a
constant the brain chose: the 352 ms VAD hold.** The STT service is 11.6 %
(47 ms) and everything between the final and admission -- the gateway's own
post-final work, the LAN hop to the Pi, the Pi's resubmit, the gates and the
admission lock -- is 1.4 % (5.5 ms) at p50.

## 1. The three distributions

### Population, and how the bench sessions were excluded

Excluded **by `session_id` before anything was counted**. The six sessions that
have `turn_marks` rows at all (`a1` table 0.2):

| session_id | n | first | last |
|---|---|---|---|
| `reachy` | 9,890 | 2026-09-06T09:00:12.333Z | 2026-09-24T02:50:05.789Z |
| `bench19-speak` | 177 | 2026-09-07T10:18:27.575Z | 2026-09-13T23:37:40.517Z |
| `t22-probe` | 11 | 2026-09-07T20:05:43.622Z | 2026-09-07T20:10:55.776Z |
| `t21b8` | 8 | 2026-09-07T20:17:25.718Z | 2026-09-07T20:33:41.636Z |
| `parte-stt-check` | 5 | 2026-09-06T16:01:23.450Z | 2026-09-06T16:01:48.168Z |
| `t21b2` | 4 | 2026-09-07T15:02:47.001Z | 2026-09-07T15:05:50.569Z |

Only `reachy` is kept. Three further filters, each with a reason:

* **`anchor='speech_end'`.** `eos` **is** the anchor
  (`brain/src/brain/gateway_voice/marks.py:132-157`, `_CHAIN` =
  `("eos_to_commit_ms","eos","commit")`), and `_ANCHOR_ORDER`
  (`marks.py:121-129`) falls back to `commit` when there was no VAD
  `speech_end`. On such a row `eos_to_commit_ms` is **0.0 by construction and
  is not a measurement.** 5,467 of 9,890 `reachy` rows are anchored on
  `speech_end`; 1,490 are anchored on `commit` and are excluded for exactly
  this reason.
* **`reason='final'`** -- the turn ended in a final rather than in a barge, a
  cancel or a socket close.
* **`drive=0`** -- the deployed topology (`config.py:74-79`: the gateway does
  not submit; the Pi resubmits the transcript over `/robot`). The 358
  `drive=1` rows on `reachy` all fall between 2026-09-06 and 2026-09-11 and
  are reported apart in `a1` table 7.

That leaves **n = 5,093** (4,570 `driven=0` + 523 `driven=1`).

### 1.1 `eos_to_commit_ms` -- end of speech to the brain's COMMIT

```sql
select json_extract(json,'$.chain.eos_to_commit_ms')
  from ledger
 where source='gateway'
   and json_extract(json,'$.event')='turn_marks'
   and json_extract(json,'$.session_id')='reachy'
   and json_extract(json,'$.anchor')='speech_end'
   and json_extract(json,'$.reason')='final'
   and json_extract(json,'$.drive')=0
   and json_extract(json,'$.chain.eos_to_commit_ms') is not null
```

| n | min | **p50** | **p90** | p99 | **max** | mean |
|---|---|---|---|---|---|---|
| **5093** | 347.8 | **352.0** | **1166.8** | 2354.0 | **2650.6** | 550.1 |

### 1.2 `eos_to_final_ms` -- end of speech to the STT final the brain acts on

Same predicate, `$.chain.eos_to_final_ms`.

| n | min | **p50** | **p90** | p99 | **max** | mean |
|---|---|---|---|---|---|---|
| **5093** | 353.2 | **399.7** | **1245.9** | 2445.5 | **2718.7** | 607.1 |

Derived, same rows, `eos_to_final_ms - eos_to_commit_ms` = **the STT service's
whole share**:

| n | min | **p50** | **p90** | p99 | **max** | mean |
|---|---|---|---|---|---|---|
| **5093** | 1.2 | **46.5** | **93.6** | 128.8 | **1913.0** | 57.0 |

### 1.3 final -> admission

**Which field, and why.** Admission is stamped on
`ledger source='gateway' event='turn_admitted'`, built by
`brain/turn/rows.py:219-272` and written by
`brain/turn/engine.py:4387-4433 _record_turn_admitted`. `admitted_ts` is
`time.time()` taken immediately after the user `turns` row is appended
(`engine.py:4372-4386`, `:4420`). That row also carries `commit_ts` -- the
**gateway's own** commit mark in wall clock, carried across the Pi's resubmit
by the `turn/committed.py:COMMITS` registry -- and the precomputed
`commit_to_admit_ms`.

**The `runs` PENDING transition was checked and is the runner-up, not the
choice.** `engine.py:2259` appends the PENDING row and `engine.py:2278` then
persists the user turn, so PENDING is the *earlier* of the two. Joined on
`run_id` (`runs.state='PENDING'` -- **UPPER CASE**), 237 of 237
`commit_source='gateway'` admissions have one:

| span | n | p50 | p90 | max |
|---|---|---|---|---|
| commit -> `runs` PENDING `ts` | 237 | 58.0 | 130.4 | 3875.0 |
| commit -> `turn_admitted.admitted_ts` | 237 | 60.5 | 132.2 | 3880.7 |

They differ by ~2.5 ms of the brain's own bookkeeping. **`admitted_ts` is used
below** because it sits on the *same row* as `commit_ts`, so no timestamp is
guessed -- results 48 Part A's warning ("a user turn row's `ts` is its
admission time", 31 of 147 user rows >150 ms from any final) is the reason that
matters.

**The join.** `turn_admitted` exists only from 2026-09-19 (task 48 Part B), and
`commit_ts` is real only when `commit_source='gateway'` (237 rows on `reachy`;
the other 58 are `presence`/`iv_proposal_deliver` wakes and two voice turns
whose commit slot had gone stale). `turn_marks` rows on the deployed socket
carry `run_id = null`, so the join is on the commit instant:
`anchor_ts + eos_to_commit_ms` vs `commit_ts`. Both derive from the **same**
`marks['commit']` monotonic stamp through two `(time.time(), time.monotonic())`
pairs taken milliseconds apart (`session.py:3694-3697` and `marks.py`'s
`now_wall`/`now_monotonic`), so the join error is a check, not a window:

    join error ms: n=212  min=0.0  p50=0.5  p90=1.0  p99=1.1  max=1.1

**212 of 237** joined; 25 did not (their `turn_marks` row predates the window
or the socket closed without one).

`final_to_admit = commit_to_admit_ms - (eos_to_final_ms - eos_to_commit_ms)`:

| n | min | **p50** | **p90** | p99 | **max** | mean |
|---|---|---|---|---|---|---|
| **212** | 3.0 | **5.5** | **29.6** | 843.8 | **2968.9** | 47.0 |

And the whole span, `eos_to_commit_ms + commit_to_admit_ms`:

| n | min | **p50** | **p90** | p99 | **max** | mean |
|---|---|---|---|---|---|---|
| **212** | 382.0 | **408.6** | **518.5** | 2465.3 | **3440.6** | 553.2 |

## 2. Eras: the constants did NOT change

Asked of three independent witnesses, all agreeing.

1. **Source.** `brain/src/brain/gateway_voice/turn_end.py` has three commits in
   its whole history -- `dc008a85` (2026-09-06), `e0530d61` (2026-09-11),
   `08738929` (2026-09-17) -- and **all ten constants are byte-identical in all
   three**: `VAD_MIN_SILENCE_S = 0.35`, `VAD_MIN_TURN_S = 0.45`,
   `VAD_THRESHOLD = 0.5`, `VAD_MIN_SPEECH_S = 0.10`,
   `VAD_STRONG_THRESHOLD = 0.70`, `TURN_MAX_SILENCE_S = 2.0`,
   `TURN_MAX_SPEECH_S = 12.0`, `TURN_MAX_PARTIAL_STALL_S = 2.0`,
   `EOU_GRACE_S = 0.35`, `COMMIT_TIMEOUT_S = 3.0`. The first commit predates the
   store's first `turn_marks` row.
2. **The running process's own output.** The endpointer formats its reason as
   `f"silence:{self.min_silence_s:.2f}"` (`turn_end.py:417`). Across the whole
   log, 2026-09-06 04:53 to 2026-09-24 02:55: `silence:0.35` **5,094**, every
   other value **0** (`a2` table 3). And every one of the **5,918** VAD
   `speech_end` events in that log reports a silence run of **0.352 s exactly**
   and no other value (`a2` table 4).
3. **The data.** The modal `eos_to_commit_ms` is 351.97-351.99 ms in every
   month of the store (`a1` table 6), and the per-day means (`a1` table 5)
   show no step -- they drift with the *mix of paths*, not with a constant.

**So the distributions above are correctly unsplit.** An era split would be the
wrong answer here.

## 3. The `TurnEndpointer`'s rule, and its LIVE wait

The class is `brain/src/brain/gateway_voice/turn_end.py:204-570`. It is
constructed once per socket at
`brain/src/brain/gateway_voice/session.py:565-578`, taking every constant from
`VoiceConfig`.

### What it waits for after `speech_end`

**Nothing.** The wait is *inside* `speech_end`, not after it. The path:

* `vad.py:357-365` -- while triggered, every sub-threshold 512-sample window
  adds to `_silence_run`; when `_silence_run >= min_silence_samples` the VAD
  emits `VadEvent("speech_end", now, _silence_run/sample_rate)` and **that is
  the moment the commit is decided**.
* `turn_end.py:386-398 _on_vad` -- on `speech_end`, `_on_pause` is called
  synchronously.
* `turn_end.py:409-427 _on_pause` -> `turn_end.py:179-193 complete()` -> if
  complete, `turn_end.py:472-491 _finalize(f"silence:{min_silence_s:.2f}")`,
  which calls `send_commit` **in the same call stack**.
* `session.py:3613` stamps `marks["commit"]`; `session.py:1556-1566` then
  stamps `marks["speech_end"] = time.monotonic() - event.silence_s` from the
  *same* frame, microseconds later. That ordering is why the modal
  `eos_to_commit_ms` is 351.97 and not 352.00.

### THE LIVE WAIT, after every knob that touches it

| layer | value |
|---|---|
| `turn_end.py:80` `VAD_MIN_SILENCE_S` (source default) | 0.35 s |
| `config.py:127` `VoiceConfig.min_silence_s` default | `turn_end.VAD_MIN_SILENCE_S` |
| `config.py:195` env override `BRAIN_VOICE_MIN_SILENCE_S` | **unset** on pid 3485469 (`/proc/3485469/environ`, grepped by name) **and absent from `/home/ryan/.config/hexapod/brain.env`** (checked by `grep -c` per key name -- 0 for all nine endpointer keys; only `BRAIN_VOICE_DRIVE_TURNS` and `BRAIN_VOICE_VAD_MODEL` are set there, and neither touches the wait) |
| `session.py:571` passed to `TurnEndpointer(min_silence_s=…)` | 0.35 s |
| `vad.py:227` `min_silence_samples = int(0.35 * 16000)` | 5600 samples |
| `vad.py:70,305-309,359` the run advances one **512-sample (32 ms) window** at a time, so the first run `>= 5600` is **5632** | **0.352 s** |

> **THE LIVE WAIT IS 352 ms, NOT 350 ms.** The 2 ms is the model's fixed
> 512-sample window, which the constant cannot express. Confirmed twice against
> the running process: all 5,918 logged `speech_end` events report exactly
> 0.352 s, and the modal `eos_to_commit_ms` in the store is 351.97-351.99 ms.
> This is the same family as `FIRST_CUT_MIN_CHARS = 0` reading live as 37 and
> `CLAUSE_TRIM_HEAD_MAX_MS = 1200` bounding the scan and not the cut.

### Minimum utterance length

`turn_end.py:84` `VAD_MIN_TURN_S = 0.45`, live (env unset), applied at
`turn_end.py:189-193 complete()`: a pause on **less than 0.45 s of voiced
audio** with no learned EOU vote is **not complete**. It does not commit; it
arms the `max_silence_s` fallback instead (`turn_end.py:431-439`), so such a
turn's wait is **0.352 s + 2.0 s**. The voiced span is measured on the *audio*
clock and reset on `speech_start` (`turn_end.py:382-385`, `:404-407`).

### Dependence on partials

Two, both at `turn_end.py:313-330 note_partial`:

* **Word growth** (`words > self._high_water`) cancels a pending EOU grace and
  **re-arms** the partial-stall timer. Only growth counts, which is why
  `stt.py:24-35` accumulates sub-word deltas into a cumulative partial.
* **Partial stall** (`turn_end.py:441-455`): `TURN_MAX_PARTIAL_STALL_S = 2.0`
  after the last *growth* partial commits the turn -- but `turn_end.py:452-454`
  refuses to commit an empty one. This path is not a backstop in practice: it
  took **1,579 of 7,118** turn ends in the whole log (22 %), and 21 of 67 on
  2026-09-23 (`a2` tables 1-2).

### Everything else that gates the commit

| # | path | constant (all live: every env override unset) | file:line |
|---|---|---|---|
| 1 | VAD silence | `min_silence_s` **0.352 live** | `turn_end.py:409-419` |
| 1b/3a | fallback after an incomplete pause | `TURN_MAX_SILENCE_S = 2.0` | `turn_end.py:431-439` |
| 2 | learned EOU + grace | `EOU_GRACE_S = 0.35` -- **dead**: `NoLearnedEou.poll()` returns `None` (no NVIDIA GGUF of `parakeet_realtime_eou_120m-v1`), and the STT unit's `asr.endpointing.enable` is false, so no `eou_hint` is ever emitted | `turn_end.py:97`, `:133-139`, `:332-344`; `stt.py:37-41` |
| 3b | weak-run backstop | `TURN_MAX_SILENCE_S = 2.0` of sub-`VAD_STRONG_THRESHOLD` (0.70) audio | `vad.py:367-381` |
| 4 | absolute cap | `TURN_MAX_SPEECH_S = 12.0` | `vad.py` `max_speech_samples` |
| 5 | partial stall | `TURN_MAX_PARTIAL_STALL_S = 2.0` | `turn_end.py:441-455` |
| 6 | client commit | -- **never used: the Pi does not send it** (0 in the log) | `turn_end.py:346-348` |
| -- | commit watchdog | `COMMIT_TIMEOUT_S = 3.0`; on expiry the turn closes **from the latest partial** and no field marks such a final | `turn_end.py:493-503` |
| -- | latch | `committing` makes `_finalize` a no-op while one is in flight | `turn_end.py:474-475` |
| -- | hallucination filter | `NoHallucinationFilter`, **off**, declares no constants | `turn_end.py:167-171` |

### Which path actually ran (from the log; counts only)

| path | whole log (2026-09-06 -> 2026-09-24) | share |
|---|---|---|
| `silence:0.35` | 5,094 | 71.6 % |
| `partial_stall` | 1,579 | 22.2 % |
| `fallback_timer` | 440 | 6.2 % |
| `max_silence` | 3 | <0.1 % |
| `max_speech` | 1 | <0.1 % |
| `engine_send_failed` | 1 | <0.1 % |
| `engine_eou`, `client_commit` | **0** | 0 % |
| **total** | **7,118** | |

Since 2026-09-19 (the window the admission rows cover) it is 305 `silence`, 32
`partial_stall`, 11 `fallback_timer` of 348 -- 88 % clean, which is why the
joined population's `eos_to_commit_ms` is 352.0 at **both** p50 and p90 while
the full-window p90 is 1166.8.

## 4. The decomposition

Joined population, n = 212, 2026-09-19 to 2026-09-24, milliseconds:

| # | component | what it contains | p50 | p90 | max | share of p50 |
|---|---|---|---|---|---|---|
| A | end of speech -> commit | **the endpointer's wait** | **352.0** | 352.0 | 2368.3 | **86.1 %** |
| B | commit -> final | the STT service's answer to the commit | **47.2** | 124.2 | 1913.0 | **11.6 %** |
| C | final -> admission | everything else | **5.5** | 29.6 | 2968.9 | **1.4 %** |
| | A+B (`eos_to_final_ms`) | | 399.2 | 480.0 | 2463.1 | |
| | **A+B+C** | end of speech -> admission | **408.6** | 518.5 | 3440.6 | |

**A is a constant, not a latency.** At p50 it is 352.0 ms to three significant
figures -- the VAD hold, and nothing else. It is the only lever of the three
that anyone can move without changing a machine.

**B is the number gx10-2's Part B must explain.** Live, over the whole store
(n=5,093) it is **46.5 ms p50 / 93.6 ms p90**, and over the recent window
(n=212) **47.2 / 124.2**.

## 5. What this data CANNOT settle

Four things, each named with the field that would settle it.

1. **Component C cannot be split, at all.** `final -> admission` bundles at
   least seven spans behind one 5.5 ms p50 number: the gateway's own work
   between `marks["final"]` (`session.py:3646`) and the `final` frame leaving
   (`session.py:3699`) -- diarization reduction, logging, frame build; the LAN
   hop to the Pi; the Pi's own handling; the Pi's `chat.send` back over
   `/robot`; the brain's receipt; `engine.submit`'s gate decision
   (`engine.py:706`); and the admission lock, queue, merge or preempt
   (`engine.py:720-760`). **The field that would separate it:** a receipt
   stamp for the `chat.send` frame carried onto `turn_admitted` -- and, for the
   network half, a send stamp from the Pi on the wire. `turn/committed.py`
   states the constraint in its own header: *"`chat.send` has no `committed_at`
   field on the wire today"*. Until it does, one number covers both hosts.
2. **The commit PATH is not on the row.** `TurnEndpointer._finalize(reason)`
   knows which of the eight paths ended the turn and `session.py:3649` receives
   it, but `_finish_turn` is called with the literal `"final"`/`"rejected"`
   (`session.py:3735`), so `turn_marks.reason` is the **socket's** close reason
   and the path is `log.info`-only (`session.py:3650`). Every path split above
   therefore comes from the log, is process-wide rather than per-session, and
   **cannot be joined to a single turn's durations**. **The field that would
   separate it:** `TurnEndpointer.finalize_reason` (`turn_end.py:479`) passed
   to `build_turn_marks_row` as its own key. The value is already on the object
   at the moment the row is built.
3. **The "transcript was already complete" ceiling cannot be computed here.**
   The brief's premise -- that the last full-text partial arrives ~136 ms
   behind the audio, so any commit wait beyond that is dead time -- would be
   worth a number, and the store has none. `eos_to_first_partial_ms` is the
   **first** partial of the turn (p50 **-752.9 ms**, i.e. long before end of
   speech; n=3,857), not the last, and `turn_cut` stores the partial the commit
   cut but **not when it arrived**. **The field that would separate it:** a
   `last_partial` mark in `MARK_NAMES`, stamped in `note_partial`, giving
   `last_partial -> commit` per turn. `CutTap.mark_commit`
   (`session.py:3617-3623`) is already on that exact line.
4. **`eos` is the VAD's end of speech, not Ryan's.** `speech_end` is back-dated
   by `event.silence_s` (`session.py:1564`), but the subtraction is applied to
   `time.monotonic()` **at the moment the frame was processed on the brain's
   event loop**, while `silence_s` was measured on the audio clock. `vad.py`'s
   own note (lines ~330-342) names the residual: PCM reaches the gateway at
   `session.py:1244` and the VAD is not fed until `session.py:1291`, *"a span
   nothing on this box has ever measured"*. Ahead of that sit the Pi's capture
   and network, which are on another host's clock entirely. Every number above
   is therefore a **lower bound** on the wait as Ryan feels it.

Two smaller ones, for honesty:

* **The population is selected by session, not by speaker.** Of the 5,093
  turns, 1,952 are bound to `speaker_1`, 90 to `speaker_2`, 1 to `speaker_3`
  and **3,050 are unbound** (`a1` table 9). `reachy` is Ryan's conversation and
  nothing else writes to it, but "these are Ryan's turns" rests on that, not on
  a per-turn binding.
* **Component C's n is 212, not 5,093**, because `turn_admitted` did not exist
  before 2026-09-19. For the 09-06 to 09-19 era, final-to-admission can only be
  had by matching a `turn_marks` row to a `runs` PENDING row on time, which is
  the guess results 48 Part A ruled out.

## Handling note for the next reader

`ledger source='gateway' event='turn_cut'` (task 47's instrument, 318 rows on
`reachy`) carries a **`partial` key whose value is Ryan's words**. `turn_marks`
does not: `marks.build_turn_marks_row` reduces the transcript to
`transcript_chars` / `transcript_words` before the row exists. A reader of
`turn_cut` must select its columns **by name** and never `select json`.
