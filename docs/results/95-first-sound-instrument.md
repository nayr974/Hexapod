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

## gx10-1, Part A and the first live table

*(gx10-1's dated sections)*
