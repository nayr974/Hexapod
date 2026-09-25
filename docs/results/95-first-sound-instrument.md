# Results 95: the end-to-end first-sound instrument

## gx10-2, Part B — 2026-09-24

Brief `docs/tasks/95-first-sound-instrument.md`. Part A (gx10-1, 07:04Z) found
`eos_to_first_heard_ms` populated on **303 of 5,468** `speech_end`-anchored
`turn_marks` rows and **negative on 300 of them** — p50 −26,723 ms, worst
−8.3e6 ms — unchanged in the six days since the field appeared. So Part B is a
fix, not a script.

### The bug, confirmed at the line before it was changed

`playback.py:440`, before:

```python
if found.run_id and str(run_id) != found.run_id:
    return None
```

`found.run_id` being falsy **short-circuits the whole guard**. A first-sound
stamp recorded from a frame that carried no `run_id` was therefore handed to
*every* caller. The microphone socket's row is written first, carries the true
`speech_end`, and asks with the reply's run — so it collected whichever reply
the tracker happened to be holding, and the span came out negative by however
long ago that reply was.

The docstring immediately above it already describes this failure and ends
**"Absent, never wrong."** The code did not honour that when the run was
*missing*; task 44's fix covered a run that was *wrong*.

### What landed

**(1) The guard, tightened.**

```python
if str(run_id) != (found.run_id or ""):
    return None
```

A stamp that cannot name its run now matches no named run at all.

**(2) A frame that omits the run no longer lies in either direction.** Before,
an omitted `run_id` was treated as a *change* of run, which did two wrong
things at once: it discarded the running reply's first-sound stamp, and it
recorded the next stamp against no run — the very thing the guard was then
asked to sort out. An omitted run is now carried on the last one actually
seen, and **only a different run resets the stamp**.

**(4) Seven tests** in `tests/rules/test_first_sound_instrument.py`, covering
the brief's four sequences plus gx10-1's mic-socket-first ordering.

### Which tests actually discriminate, stated plainly

Run against the code *before* the change, **2 of the 7 fail**:

```
test_a_run_less_stamp_is_never_handed_to_a_named_run          FAILS before
test_a_frame_that_omits_the_run_does_not_discard_the_reply    FAILS before
```

The other five pass both before and after. That is not padding and it is not a
claim that they caught anything: the bug has exactly **one** shape — a stamp
with no run — and the other five pin the surrounding behaviour so a future
change cannot break it silently. The brief asks for each sequence to be seen to
fail first; the honest report is that **two were, and the other five could not
be, because the code was already right on those paths.**

### B.2 — the seven-leg table

`bench/95/gx10-2/legs.py`, to be run on the box that has the store. Six legs
are read from the row's `chain`; **`commit → final` is derived** from
`marks_ms` because no chain entry exists for it. The reconciliation column is
`sum(legs) − total`, which is where a displaced leg shows and nowhere else.

**Bench sessions are excluded before anything is counted, and the exclusion is
printed** — session id, the reason, and the row count — rather than silently
dropped.

**`turn_cut`'s post-window:** the brief asks for it extended past 0.5 s so cut
rows join. `CUT_POST_S_DEFAULT = 0.5` lives in `cut.py`, which is **not** in
task 95's scope, so the widening is applied to **this script's own join
window** (2.0 s) and the constant is left alone. If the brief meant the
constant, that needs `cut.py` and a word from the planning session.

### (3) IS BLOCKED ON session.py, WHICH TASK 91 HOLDS

Part A's third item — write the missing legs (`final_to_send_ms`,
`send_to_first_delta_ms`, the audio legs) on the rows that carry a
`first_heard` — **cannot be done within this scope.** Every mark those legs
need is set in `session.py`:

| mark | set at |
|---|---|
| `final` | `session.py:2929` |
| `submit` | `session.py:3062` |
| `first_delta` | `session.py:1933`, `:3123` |
| `first_audio` | `session.py:2434` |
| `first_clause` | `session.py:3239` |

`marks.py` only *differences* marks it is handed; it cannot create one that
was never recorded. B.4 says to stop and say so rather than reach into 91's
file, so that is what this does. The legs stay at 0 of 303 until 91 hands back.

### Not regressions

`tests/rules/test_playback_gates.py` has **four failures in this bench venv,
identical before and after the change** — checked by running both. They are
not task 95's.


## gx10-2, Parts B and C, second round — 2026-09-25

gx10-1's Part A read found the first round's guard fix was necessary and not
sufficient: the mark was still taken on the **previous** run's id, `first_heard`
**anchored on itself** (15 exact zeros), and once the `speech_end` anchor was
required there were **no usable readings at all**. The true span is
**p50 3,134.6 ms**.

The brief asks for the sequence tests to be seen to fail first. **All five do**,
and the first two fail on the assertion rather than on a missing import, which
is the difference between demonstrating a defect and merely asserting one:

```
test_the_heard_block_is_asked_for_the_current_run_not_the_one_that_just_ended
    AssertionError: assert 'run-bbbb' != 'run-bbbb'
test_first_heard_never_anchors_on_itself
    AssertionError: assert 'first_heard' != 'first_heard'
test_a_first_heard_reading_is_refused_unless_its_anchor_is_speech_end   ImportError
test_a_first_heard_reading_below_the_floor_is_refused                   ImportError
test_the_gap_between_the_stt_final_and_the_request_is_split_three_ways  (Part C)
```

Stated plainly: the last three fail because the code they call does not exist
yet. That is weaker evidence than the first two and is not presented as equal.

### (1) The mark was taken on the run that had already ended

`session.py:4020`, before:

```python
heard = self._heard_block(self._turn_run_id or self._audio_run_id)
```

`_audio_run_id` **survives a terminal on purpose**, so a late cancel can name
the reply that just ended. This file already says what happens if you date
against it — `_can_date_tag`'s docstring at `:3529`, about a different method:

> **`_audio_run_id` is deliberately not consulted.** It survives a terminal on
> purpose so a late cancel can name the reply that just ended, and reading it
> here is exactly what declined replies 2 and 3.

The fallback did exactly that one layer up. It is now `self._turn_run_id`
alone: when the socket has no current reply there is no run to date against,
and `_heard_block` returns `None` for a run it cannot name. **Absent, never
wrong**, which is what the module's own docstring already promised.

### (2) `first_heard` anchored on itself — the 15 zeros

`first_heard` is not in `_ANCHOR_ORDER`, so a row carrying it and no ordered
mark fell through to `min(present)` — and `first_heard`, being the only
candidate, became its own anchor. `eos_to_first_heard_ms` was then **exactly
0**, which is the one value this span can never legitimately take: it says the
robot's first sound reached the room at the instant Ryan stopped talking.

**A deliberate departure from the brief's wording.** It asks for `first_heard`
"behind `speech_end` in `_ANCHOR_ORDER`". Ordering it last does not fix this —
when it is the only mark present it still wins. The fix excludes it from anchor
candidacy entirely, in the ordered lookup *and* the `min()` fallback:

```python
candidates = {n: v for n, v in present.items() if n != FIRST_HEARD}
```

That is what "behind `speech_end`" has to mean to have the intended effect.

### (3) The reader, and the floor second

`eos` in the chain is an alias for whichever anchor won, so a row anchored on
`commit` or `final` still fills `eos_to_first_heard_ms` — with a shorter,
different quantity wearing the same field name. The row keeps recording what it
saw; `marks.first_heard_ms(row)` decides what may be **read** as the number Ryan
feels, with two refusals in order:

1. the anchor must be `speech_end`;
2. the span must clear `FIRST_HEARD_FLOOR_MS = 300.0`.

Nothing in the chain — the STT final, the model's first token, the TTS, the link
and ALSA — delivers sound in under 300 ms, so a smaller reading is an instrument
fault, not a fast turn. gx10-1's p50 of 3,134.6 ms is an order of magnitude
clear of the floor, so this rejects faults without touching real readings. The
floor also excludes the self-anchored zeros on **rows written before this
change**, which matters because those rows are already in the store. Negative
values fail the floor and need no separate rule.

### Part C — the unclaimed ~690 ms, split three ways

Three marks, no text on any of them, and four spans so the thirds reconcile
with the whole:

| mark | set at | what it is |
|---|---|---|
| `stt_final` | `_note_engine_final` | the **engine's** final, where the words and speaker tags land — earlier than `final` |
| `turn_built` | after `fixups.fix_turn(turn)` | the turn object assembled, nothing sent |
| `request_sent` | after `await self.engine.submit(turn)` | the submit call returned |

    stt_final_to_final_ms
    final_to_turn_built_ms
    turn_built_to_request_sent_ms
    stt_final_to_request_sent_ms      <- the three above must sum to this

The reconciliation span is the point: a displaced leg is visible rather than
merely recorded.

**`stt_final` uses `setdefault`**, because an engine may emit more than one
final in a turn and the leg starts at the first.

**One honest limit, written into the mark's own comment:** `request_sent` is
the `submit` call *returning*, not the byte leaving the socket, so it includes
whatever the engine does before it acks. It is the closest point available
without reaching into the engine, and it bounds the leg from the right side.
If that ambiguity matters once the numbers land, the mark has to move inside
the engine and that is a different file.

### Item (4) NOT done, and not guessed at

The brief's fourth item — "the STT row's `run_id` written so the join needs no
`socket_id`" — is not implemented. The only per-STT row I can find is
`build_diarization_row` (`marks.py:275`), and it is explicitly **per STT
session, not per turn**: its own docstring says "one row covers the
up-to-30-minute session and every turn inside it, and a rotation writes
another". A `run_id` on that row would name one of many runs it spans, which
cannot be what the join wants.

gx10-1's Part A read (`e7355b59`) is **not on origin**, so I could not check
which row it means. Guessing at the row would have produced a field that looks
right and joins wrong — the same shape as every other fault in this file. It
waits for that commit or a pointer.

### One contract test updated, and one measurement of my own thrown away

`tests/test_turn_marks.py::test_the_row_carries_the_marks_the_run_and_the_pcm`
pins the **exhaustive** set of marks a completed turn records, so Part C's three
made it fail. That set is a contract — a new mark belongs in it or it does not
belong on the row — so it was updated rather than loosened, and it gained an
ordering assertion that the four Part C marks land in sequence on a real driven
turn (`stt_final <= final <= turn_built <= request_sent`). That assertion is
independent confirmation the three marks are in the right places, which the unit
test alone does not give.

**A measurement of mine was invalid and was discarded rather than reported.** I
started `make test` in the background and, in a parallel call, ran `git stash
push` / `pop` on `marks.py` and `session.py` to re-drive the pre-fix failures.
The suite therefore read stashed files part-way through and reported `6 failed`
— a number describing neither the old code nor the new. It was re-run with
nothing concurrent. Same family as the rest of this file: a tool answering
confidently about a tree that no longer existed when it looked.

### Scope and state

`marks.py`, `session.py` (the bar was lifted for this round),
`tests/rules/test_first_sound_instrument.py`, `tests/test_turn_marks.py`.

`make lint` clean. `make test`: **6,140 passed, 25 skipped, 1 xfailed, 0
failed** — up from 6,135, the five being the new sequence tests.

gx10-1 publishes at its next gated restart and runs B.2 on Ryan's next turns.
The legs that were 0 of 303 stay blocked until item (4)'s row is named.

## gx10-1, Part A and the first live table

*(gx10-1's dated sections)*

---


Read-only. Store opened `file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro`.
Nothing changed, nothing restarted, no source file touched.

## Verdict

**Part B is NOT a script, and it is not the fix that already landed.**
`eos_to_first_heard_ms` is still wrong on every one of Ryan's turns. The mark is
misplaced at **`brain/src/brain/gateway_voice/session.py:4020`**.

`f22a5c22` (live since `brain_started` 2026-09-24T08:12:31.219Z, `ledger.id`
593385) fixed the *tracker's* guard — a run-LESS stamp handed to a named run.
It did not fix the *caller*, which now asks with a run that is real, matching,
and the **previous reply's**:

```python
# session.py:4020
heard = self._heard_block(self._turn_run_id or self._audio_run_id)
```

On the microphone turn `_turn_run_id` is None (the turn ends at `_emit_final`,
before this turn's reply exists), so it falls back to `_audio_run_id`, which
`_finish_turn:4064` deliberately keeps past the row so a late cancel can name
the reply that just ended. The tracker is still holding that same reply's
first-sound stamp under that same run id, so `playback.first_sound`'s guard
(`playback.py:459`) matches — correctly — and `_heard_block` writes
`marks[first_heard]` (`session.py:3843`) with the instant the robot last spoke.

The file already knows this hazard, in the file, about this same attribute:
`session.py:3529` — *"`_audio_run_id` is deliberately not consulted. It survives
a terminal on purpose so a late cancel can name the reply that just ended, and
reading it here is exactly what declined replies 2 and 3."* Line 4020 consults it.

**Proof, 19 of 19:** on every populated `speech_end`-anchored row in the window,
the row's absolute `first_heard` (`anchor_ts + marks_ms.first_heard`) equals the
**previous** `attach`-anchored row's absolute `first_heard` to under 2 ms.
(`scratchpad/diag.py`.)

## A.1.1 — the count and the distribution

Window: `ts >= '2026-09-24T08:12:31'` (no trailing `Z`, written to below the
column's precision). **Bound driven both ways:** `ledger.id` 593382
(08:12:27.987Z) is OUT, 593599 (08:18:31.123Z) is IN. Control: the same
predicate without the bound returns 9,986 against 68.

```sql
with m as (
  select json_extract(json,'$.anchor') a,
         json_extract(json,'$.chain.eos_to_first_heard_ms') v
  from ledger
  where source='gateway' and json_extract(json,'$.event')='turn_marks'
    and json_extract(json,'$.session_id')='reachy'
    and ts >= '2026-09-24T08:12:31'
)
select 'window rows', count(*) from m
union all select 'populated (typeof real)', sum(typeof(v)='real') from m
union all select 'NULL',      sum(typeof(v)='null') from m
union all select 'negative',  sum(typeof(v)='real' and v<0) from m
union all select 'exactly 0', sum(typeof(v)='real' and v=0) from m
union all select '0<v<300',   sum(typeof(v)='real' and v>0 and v<300) from m
union all select 'v>=300',    sum(typeof(v)='real' and v>=300) from m
union all select 'v>=300 on anchor=speech_end',
                 sum(typeof(v)='real' and v>=300 and a='speech_end') from m;
```

| | n |
|---|---|
| `turn_marks` rows, `session_id='reachy'`, in window | 68 |
| `eos_to_first_heard_ms` populated (`typeof()='real'`) | **66** |
| NULL (`typeof()='null'`; checked, not eyeballed) | 2 |
| **NEGATIVE** | **20** |
| **exactly 0.000** | **15** |
| 0 < v < 300 | 0 |
| v >= 300 | 31 |
| **v >= 300 on a `speech_end` anchor (i.e. a real end-of-speech)** | **0** |

**Distribution, `speech_end`-anchored only (the only rows that carry Ryan's
actual end of speech), n = 21 rows, 19 populated:**

| | ms |
|---|---|
| min | **−892,080.6** |
| p50 | **−15,683.1** |
| p90 | −8,655.0 |
| max | **−2,880.8** |

**Every populated value is negative. Not one is positive. p50 −15.7 s.**

**All anchors pooled, n = 68 rows, 66 populated:** min −1,300,203.0, p50 0.000,
p90 1,596.2, max 3,295.1.

**All time (`ts >= '2026-09-06'`, the control), `speech_end`-anchored:** 328 of
5,496 populated; min −8,338,181.6, p50 −25,665.8, p90 −9,382.7, max +2,335.0;
**325 negative, 0 in (0,300), 3 positive.**

## The sanity test, and where it is not enough

The brief's filter — "negative or under 300 ms is the stamp fault" — is correct
and it fires: **20 of 66 negative, 15 more at exactly 0.000.** But it would pass
31 values that are also wrong, and they look like the best numbers in the file:

- **The 15 zeros** are rows whose *only* mark is `first_heard` (15 of 15;
  `marks_ms` has one key). `first_heard` is not in `_ANCHOR_ORDER`
  (`marks.py:132`), so the fallback at `marks.py:208` makes it its own anchor,
  `eos := first_heard`, and the chain reports end-of-speech-to-first-sound as
  **0.000 ms** on a row that never saw end of speech. A tautology rendered as a
  measurement.
- **The 31 values ≥ 300 ms** (p50 1,290.6, p90 1,833.6, max 3,295.1 — exactly
  the range a reader would accept) are all on `anchor='attach'`, the driven
  reply socket, which has no `speech_end` at all. There `eos := attach`, so the
  field is **attach → first_heard** under an `eos_` name. It is a real span of a
  real reply and it is not the number the field claims to be.

So: a 300 ms floor is necessary and **not sufficient** here. The second filter
is `json_extract(json,'$.anchor')='speech_end'` — and with it applied, the count
of usable end-to-end readings in the window is **zero**.

## A.1.2 — the seven legs beside it, for the same turns

`submit` has not been written on `session_id='reachy'` since **2026-09-11T04:31:42Z**
(358 rows all-time, 0 in the window; the only setter is `session.py:3248`, which
is not the deployed path). So legs 3 and 4 are **absent from `turn_marks`
entirely** — `final_to_send_ms` and `send_to_first_delta_ms` are n = 0 on every
row in the window and have been for a fortnight.

```sql
select j.key, count(*) from ledger l, json_each(l.json,'$.marks_ms') j
where l.source='gateway' and json_extract(l.json,'$.event')='turn_marks'
  and json_extract(l.json,'$.session_id')='reachy' and l.ts>='2026-09-24T08:12:31'
group by 1 order by 2 desc;
-- first_heard 66, last_audio 31, floor 31, first_delta 31, first_clause 31,
-- first_audio 31, attach 31, first_partial 22, final 22, commit 22, speech_end 21
-- submit: ABSENT
```

**And the marks split across two rows on 21 of 21 turns** (the amendment's
question, answered): the STT row carries `speech_end, first_partial, commit,
final`; the reply row carries `attach, floor, first_delta, first_clause,
first_audio, last_audio`. They share `socket_id`; the STT row's `run_id` is
JSON null (`typeof()='null'` on 21 of 21 — checked, not inferred from a blank
cell), so **there is no key to join them on.** The 3 all-time positive
`speech_end` rows (ids 330070, 459591, 569929) are exactly the rows where the
two did *not* split — one row carrying both halves and a real `run_id`.

### The table, reconstructed across the pair

Pairing each `speech_end` row with the next `attach` row on the same
`socket_id`; every instant taken as `anchor_ts + marks_ms.<mark>`, both
`anchor_ts` values computed on the **brain's own clock** in the same process
(`marks.py:224`), so no cross-box stamp is subtracted. 21 of 21 paired 1:1.
Script: `scratchpad/final.py`.

| leg | n | p50 | p90 | min | max |
|---|---|---|---|---|---|
| **TOTAL eos → first heard (reconstructed)** | 21 | **3,134.6** | 4,030.6 | 2,621.1 | 4,842.1 |
| 1 eos → commit | 21 | 512.0 | 512.0 | 511.9 | 512.0 |
| 2 commit → final (derived from `marks_ms`) | 21 | 44.3 | 108.4 | 41.1 | 128.5 |
| 3 final → request 1 (**residual**, see caveat) | 21 | 637.8 | 759.1 | 39.5 | 955.1 |
| 4 TTFT (`model_gateway`, `tags.consumer='turn'`) | 21 | 538.5 | 1,205.4 | 355.8 | 1,295.0 |
| 5 first token → first clause | 21 | 710.4 | 1,273.8 | 409.0 | 2,655.0 |
| 6 clause → first byte | 21 | 592.1 | 641.3 | 566.9 | 685.0 |
| 7 first byte → first heard | 21 | 79.3 | 105.1 | 56.4 | 109.7 |
| sum of the seven p50s | | 3,114.4 | | | |

**The reconstructed total, 2.6–4.8 s, p50 3.13 s, is the first number on this
box that matches what Ryan reported in results 44 ("2 to 4 seconds").** The
ledger's own field says −15.7 s.

**Caveat, stated rather than buried:** leg 3 is *derived* as
`(final → first_delta) − TTFT`, so the per-turn reconciliation `total − Σlegs`
is **0.000 ms by construction** and is not independent evidence. The directly
measured quantities are legs 1, 2, 5, 6, 7 and the composite
`final → first_delta` (n = 21, p50 **1,229.0**, p90 1,779.6, min 528.8, max
2,153.8). TTFT is joined from `model_gateway` **by time**, not by key —
`model_gateway` rows carry no `run_id`, only `ts` and `tags.consumer` — using
inferred request start `ts − total_ms/1000` inside `[final − 0.5 s, first_delta]`;
21 of 21 matched uniquely. `model_gateway.json` is double-encoded
(`json_type(json)='text'`), so it was decoded with `json.loads` twice in Python.

**The unclaimed leg:** ~690 ms at p50 sits between the STT final and the
request leaving the brain, and nothing in the ledger measures it. It is *larger
than TTFT*. If Part B wants a second item, that is it.

## Restarts and configuration changes the window spans

`brain_started` rows in the window (query: `select id, ts from ledger where
json_extract(json,'$.event')='brain_started' and ts >= '2026-09-24T08:12:31'`):
19:42:47.658Z, 21:08:18.039Z, 01:54:02.108Z, 04:04:02.295Z — the four the brief
names, confirmed to the second.

Where Ryan's 21 turns actually fall:

| segment | turns | prefix |
|---|---|---|
| 08:12:31 → 19:42:47 | **11** | 13,412 bootstrap tokens |
| 19:42:47 → 21:08:18 | 0 | — |
| 21:08:18 → 01:54:02 | 0 | — |
| 01:54:02 → 04:04:02 (style block live) | **10** | 13,539 |
| 04:04:02 → now (TOOLS.md live) | 0 | 13,688 |

So the split that is real is **11 / 10**, and the TOOLS.md change at 04:04:01Z
carries no turns at all. Split table:

| leg p50 | A (n=11, pre-style) | B (n=10, style live) |
|---|---|---|
| TOTAL | 3,195.9 | 2,973.7 |
| 1 eos → commit | 512.0 | 512.0 |
| 2 commit → final | 44.3 | 46.1 |
| 3 final → request 1 | 667.3 | 568.2 |
| 4 TTFT | 526.0 | 599.8 |
| 5 first token → first clause | 781.5 | 549.2 |
| 6 clause → first byte | 592.9 | 586.0 |
| 7 first byte → first heard | 74.7 | 92.6 |

n = 11 and n = 10; no difference here is a result.

Other contamination, checked and clear:
- **Tier B swap, 00:03–00:14Z:** **0** of Ryan's turns fall in it. Not a factor.
- **`BRAIN_VOICE_MIN_SILENCE_S` = 0.5:** in force across the whole window —
  `eos_to_commit_ms` reads 512.0 on 21 of 21 (min 511.9, max 512.0). My own
  control across the whole store on `anchor='speech_end'`: 29 rows at or after
  the 04:35:23Z restart span 511.9-512.0; the 5,453 rows before it span
  347.8-2,650.6. No split needed inside my window; it is entirely post-change.
- Ryan's turns in this window: 21. Two `speech_end` rows carry no `first_heard`
  at all (ids 593599, 623932) — the first turn after each brain restart, where
  `_audio_run_id` is still None. Those two are the only rows the instrument
  currently gets right, and it gets them right by accident.

## What contradicts the brief

1. **There is no "restart when the `speech_end` anchor went live."**
   `speech_end`-anchored `turn_marks` rows run continuously from
   **2026-09-06T09:00:12.333Z**, 5,570 all-time. Task 82/83 raised
   `BRAIN_VOICE_MIN_SILENCE_S` 0.35 → 0.5, which changed the **value** of
   `eos_to_commit_ms` (352 → 512), not the anchor. The brief's "task 82/83 added
   a `speech_end`-anchored marks row" is wrong. The restart that matters for
   A.1 is the one carrying **`f22a5c22`, the first-sound guard: 08:12:27Z, with
   `brain_started` at 2026-09-24T08:12:31.219Z** (handoff, 08:14Z entry). That
   is the window used above, and it is what the 08:18Z amendment actually asked
   for ("gx10-1 re-reads after a day of Ryan's turns").
2. **"If the field is populated and sane, Part B is a script, not a fix."**
   Part B was already a fix, it landed, and the field is still wrong. The
   decision rule as written has no branch for this outcome.
3. **results 95's own framing** — "a first-sound stamp recorded from a frame
   that carried no `run_id` was handed to every caller" — described only half
   the fault. The other half survives the fix: a caller handing the tracker a
   **stale but matching** run. `playback.py` is now right; `session.py:4020` is
   the misplaced mark.
4. **The under-300 ms filter is necessary and not sufficient.** 31 of 66
   populated values are ≥ 300 ms, p50 1,290.6, and every one of them is
   `attach → first_heard` under an `eos_` label. The filter that catches them is
   the anchor, not the magnitude.

## What Part B needs (not done here — read-only)

- `session.py:4020` must not fall back to `_audio_run_id`. On the mic turn the
  correct answer is **absent**, per `playback.py`'s own docstring. That is
  `session.py`, which B.4 puts out of scope — it needs the planning session's
  word, as the amendment anticipated.
- `first_heard` needs a place in `_ANCHOR_ORDER` (`marks.py:132`) or an
  exclusion from the `min(present)` fallback (`marks.py:208`), so a row whose
  only mark is `first_heard` stops reporting a 0.000 ms end-to-end.
- The field should be NULL on an `attach`-anchored row, or the chain should name
  the anchor in the key. `eos_to_first_heard_ms` on a row whose `eos` is
  `attach` is a different measurement wearing the same name.
- The STT row and the reply row need a shared key. They already share
  `socket_id`; the STT row's `run_id` is null, so the pairing above is a
  heuristic (next `attach` on the same socket) and would misread a turn that
  produced no reply or two.

## Files

- `scratchpad/a1.py` — the distributions and the by-anchor breakdown.
- `scratchpad/diag.py` — the 19-of-19 stale-stamp proof.
- `scratchpad/recon.py` — the per-turn reconstruction and the first leg table.
- `scratchpad/final.py` — the seven-leg table and the segment split.
- `scratchpad/gap2.py`, `scratchpad/ttft.py` — the TTFT join and its controls.

No text column was selected anywhere: every query names its keys, and
`turns.text` and `ledger event='turn_cut'`'s `partial` were never read.

## The join row, named before Part B's restart (gx10-1, 2026-09-25 ~06:0xZ)

Part A paired each `speech_end` row with the next `attach` row on the
same `socket_id` and called that a heuristic. **gx10-2 asked whether that
row is per-session or per-turn and declined to guess. It is
PER-SESSION.** Measured, not inferred:

    socket_id 7c8e29f4:  24 turn_marks rows -- 11 speech_end, 11 attach
                         spanning 05:39:41.559Z -> 05:59:35.258Z (20 minutes)
    sockets carrying more than one speech_end row: 1 of 1

**So results 95 A's item (4) is STRUCK AS WRITTEN.** It said "the STT row
and the reply row need a shared key; today only `socket_id`". They do
share `socket_id` -- but it identifies **the websocket session, not the
turn**, so it cannot pair a particular STT row with a particular reply
row on its own. Eleven turns sat on one socket tonight.

**The reader's contract is therefore `socket_id` PLUS TIME**: pair each
`speech_end` row with the **next** `attach` row on the same socket. That
is what Part A did, and it is correct for a session where every utterance
gets exactly one reply.

**And its failure mode is now named rather than left as "a heuristic":
it misreads a turn that produced NO reply, or two.** With one utterance
unanswered, every subsequent pairing on that socket is shifted by one and
**every leg after it is wrong while still looking plausible** -- there is
no key to catch it and no arithmetic that contradicts it. Tonight's 21
pairs were 1:1, so the reconstructed p50 of **3,134.6 ms** stands; a
session with a declined reply would not announce itself.

**For gx10-2:** the `run_id` is **not** needed to make the join possible,
since `socket_id` plus time already does it. It is needed to make the
join **checkable** -- a shared key would let a reader detect the shift
instead of trusting the ordering. That is a smaller claim than item (4)
made, and it is the honest one.

## gx10-2, B.5 — the reply names the mark it answers (2026-09-25)

gx10-1's read settled item (4): the row it joins on `socket_id` is **per
session** — one socket, 24 `turn_marks` rows over 20 minutes — so a `run_id`
on the `speech_end` row was never the fix. The reply row names the mark
instead.

**The failure being removed is silent and cumulative**, which is why a key and
not a better heuristic: an utterance that is never answered has a `speech_end`
row and no reply row, and a slow reply is overtaken by the next utterance.
Either way a nearest-in-time pairing hands a reply the wrong anchor, every
later reading on that socket is measured from the wrong end of speech, and
nothing in the output says so.

### What landed

* `row_keys.MARKS_SPEECH_END_KEY`, declared there and **re-exported** by
  `marks.py` — that file's own comment records the fault of "a reader and a
  writer with two strings for one key", so the constant has one home.
* `build_turn_marks_row(..., speech_end_key=...)`, written as the wall-clock
  stamp on the **same clock pair** `anchor_ts` uses, so the reply's key and the
  anchor row's `anchor_ts` compare by string equality and never by arithmetic.
* `marks.join_speech_end(reply, candidates, allow_key=True)` returning
  `(row, how)` with `how` in `key` / `time` / `none`. **The label is the
  point**: a time join is not wrong often, it is wrong silently, and a column
  mixing the two is unreadable without knowing which produced each row.
* `gateway_voice/speech_end_registry.SPEECH_ENDS` — one process-wide slot per
  session, the same shape as `turn/committed.COMMITS`, `turn/heard.HEARD` and
  `speech_outcome.RECORDER`, because the two halves are written by two sockets.
  `peek`, not `take`: one turn writes more than one row (a cut, a null run, the
  reply) and all of them answer the same mark, so clearing on the first would
  silently drop the rest to a time join. A slot older than 30 s is refused —
  a stale anchor would be labelled `key` and be wrong, which is worse than none.

### The tests, and what kind of evidence each is

Six, all failing before B.5 — on `ImportError`, because the code they call is
new. That is weaker evidence than an assertion and is said so here.

**One of them does better than that.** `test_a_slow_reply_takes_an_unanswered_
utterance_s_anchor_on_a_time_join` runs **both joins on the same data** and
asserts the time join takes the orphan:

```
assert by_time is orphan, (
    "precondition: a time join DOES take the orphan here -- if this fails "
    "the case no longer demonstrates the defect and must be rebuilt")
assert by_key is answered
```

so the defect is demonstrated rather than claimed, and the precondition fails
loudly if a future change makes the case stop exercising it.

The others: a socket rotation mid-turn (the key crosses it, and never crosses a
session); `none` rather than a guess when there is nothing to pair with; the
registry handover end to end; a stale slot refused; and `peek` not clearing.

**A verification of mine that proved nothing, and was redone.** The first
fail-first check ran `git stash push` on three paths, one of which
(`speech_end_registry.py`) was **untracked** — so nothing was stashed, the
tests ran against the new code, and they passed. `git stash pop` then reported
"No stash entries found", which is the only reason I noticed. Redone by
reverting the tracked files and moving the new module aside, which does fail on
import as reported above.

### Two contract tests caught it, correctly

`test_row_keys.py::test_the_writer_writes_exactly_what_is_declared[turn_marks]`
and `test_turn_cut.py::test_the_turn_marks_row_is_unchanged_by_the_instrument`
both failed on the undeclared field — the row-key contract doing exactly its
job. Declaring the key in `row_keys.py` fixed both.

`make lint` clean. `make test`: **6,174 passed, 0 failed.**

Lands on gx10-1 at a later gated restart.

## gx10-2, B.6 — the true leg, computed from the key (2026-09-25)

gx10-1's read: `eos_to_first_heard_ms` on a reply row is **attach-anchored**,
understating the leg by ~1.4 s — **1,381 / 1,460 ms against the true 2,813 /
2,858** on turns 7582 / 7584, all positive, the negative regression not
recurring.

**Why it was attach-anchored.** `eos` in `_CHAIN` is an alias for whichever
anchor won, and `_ANCHOR_ORDER` makes a reply row's winner `attach` — on
exactly the rows that carry `first_heard`. So the field was never wrong about
what it computed; it was wrong about what its name implies.

### What landed

The old name keeps its old meaning. Every row already written and every
existing reader means the attach-anchored span by `eos_to_first_heard_ms`, and
re-pointing it would silently change a column mid-history. The true leg is
carried beside it:

| field | |
|---|---|
| `chain.eos_to_first_heard_ms` | unchanged — attach-anchored on a reply row |
| **`speech_end_to_first_heard_ms`** | the true leg, or `None` |
| **`first_heard_anchor`** | which mark it was measured from |

**It is arithmetic, not a join, and that is the point.** `speech_end_key` (B.5)
is a wall-clock stamp on the same clock pair as `anchor_ts`, and
`first_heard`'s offset from the anchor is already in `marks_ms`. So the span
from the *other* row's `speech_end` to *this* row's first sound is computable
where the row is built, and **no reader has to hold two rows to get the number
Ryan feels**. `_epoch` is added as `_iso`'s inverse for the one span measured
across rows.

Three cases, each with its own test:

* **reply row with a key** — the true leg, `first_heard_anchor='speech_end'`.
  The test asserts both values on one row: attach-anchored 1,400 ms beside a
  true 2,800 ms, which is gx10-1's ~1.4 s understatement reproduced in a
  fixture.
* **reply row with no key** — `speech_end_to_first_heard_ms` is `None` and
  `first_heard_anchor` says `attach`. Absent, never wrong: a row that cannot
  know the true leg must not publish its attach-anchored value under the true
  name.
* **a row that is itself `speech_end`-anchored** — the mic socket's own row
  carrying both marks. Its chain value already *is* the true leg, so it is
  used directly and labelled `speech_end` rather than routed through a key it
  does not have.

### How the three were driven

`git stash push` on **`marks.py` and `row_keys.py` alone**, keeping the tests,
so the check could not pass against the code it was meant to test — the method
arm 2's shebang trap taught. Exactly the three B.6 tests failed; B.5's six
passed throughout, which is the right result and says the two are independent.

`make lint` clean. `make test`: **6,259 passed, 0 failed.**

Both keys are declared in `row_keys.py` and always written (`None` when
absent), for the reason task 108's block records: the row's shape is a
contract, and a key that appears and disappears makes every reader branch.

Lands on gx10-1 at a later gated restart; results 95's day read wants the true
number.

