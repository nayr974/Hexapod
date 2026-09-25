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
