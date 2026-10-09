# FINDING: every brain restart silently kills face tracking

**Unnumbered deliberately** — this is a finding looking for a brief, not the results of
one. Written 2026-10-09 by the gx10-1 session, after I caused the fault myself and
then misread it as a perception failure. gx10-2 confirmed the mechanism and the rule
independently. The highest numbered results file is 148; planning owns the numbering,
so this file claims no number.

## The fault, in one paragraph

`deploy/brain.service:234` declares `RuntimeDirectory=hexapod` — and **says nothing
about `RuntimeDirectoryPreserve`, which the string does not appear in that file at
all.** The value is systemd's **default** of `no`, which `systemctl --user show
brain.service` reports on the running unit. Either way **the brain's stop deletes
`/run/user/1000/hexapod` and everything in it**, and that is measured; but the
directive is not written down anywhere, so a reader sent to line 234 to see it will
not find it.

> **CORRECTED 2026-10-09.** This file first said the unit "declares
> `RuntimeDirectory=hexapod` with `RuntimeDirectoryPreserve=no` (both confirmed on
> the running unit)", and that is wrong about the file. Caught by the agent that
> built task 149. **Worse: the repo already had it right and I wrote over it** —
> `docs/results/111-phase-5-carried-items.md:335` records "`deploy/brain.service:234-235`
> is still `RuntimeDirectory=hexapod` with **no `RuntimeDirectoryPreserve=` anywhere
> in `deploy/`**". A prior results file had the precise form and this finding
> restated it loosely, which is the citation-not-read-this-hour fault against our own
> records rather than against the source. 149 pins the honest version: a test asserts
> `"\nRuntimeDirectory=hexapod\n" in unit` **and** `"RuntimeDirectoryPreserve" not in unit`. Three documents live there. `faces.json` and `frame.jpg` come back
within one tick, because their writers are **periodic**. `gaze.json` does not, because
its writer is **edge-driven**: `perception/src/perception/gaze.py`'s `GazeStage`
writes only on a `send()`, `select()` returns `None` with no detected track, and
`release()` (`:825`) returns immediately when `_locked is None` — its own docstring
says the release happens *"ONCE, on the edge"*, explicitly not as a heartbeat. So with
no face present at the moment of the restart, **the gaze document is never written
again until the next person walks into frame**, and the brain's `GazeRelay` runs a
synthetic `explore` sweep in the meantime.

**Measured on 2026-10-09:** a gated brain restart at 15:37:50Z removed the directory.
At 15:50Z `faces.json` (75 B) and `frame.jpg` (58 KB) were current to the second and
`gaze.json` was still absent, 12 minutes later, with the relay reporting
`last_refusal: absent`, `policy: explore`, counts `passed 0, dropped 0,
synthetic 3452`. Perception logged **0 ERROR and 0 WARNING** throughout.

## Why it was not noticed, which is the worse half

The relay's `absent` is **ambiguous across four distinct conditions** that need
different responses:

| what is true | what the relay reports |
|---|---|
| no face is in frame (correct, harmless) | `absent` |
| perception is dead | `absent` |
| `PERCEPTION_GAZE_PATH` is wrong | `absent` |
| the brain's own restart just deleted it | `absent` |

And it is silent by construction: the `absent` branch logs only on the
present→absent **transition**, so a feed that has published nothing for twelve
minutes produces no line at any level. This is the **fail-open-below-ERROR** class —
a degradation whose only symptom is an absence — expressed in a *file* rather than a
log line. It is the fifth instance this project has recorded (see results 147 §1.1)
and the first in which the absent thing is a document.

It also cost two wrong diagnoses in one hour, both mine: I read the stale and then
absent file as a perception failure and reported "perception detects zero faces while
Ryan sits there" **over an empty room** — he had left at 15:31:33, his last turn was
15:24:24, and fourteen sampled frames show an empty chair. A null result from a
window in which the trigger never occurred, committed inside the brief that warned an
agent against exactly that.

## The rule this yields

> **A file placed in another unit's `RuntimeDirectory` qualifies only if BOTH hold:
> its writer rewrites it continuously, AND its absent-value is harmless and
> unambiguous.** An edge-driven writer fails the first clause.

Our own code had already written the first half down and `gaze.json` was measured
against it nowhere: `faces_feed.default_faces_path()`'s docstring (task 111 D.7)
states the precondition as *"this writer rewrites the file every tick, so the loss is
bounded by one tick; and an absent file makes the console show no faces, which is the
truthful answer."* `sev.default_pause_path` was **moved out** of that directory for
precisely this shape. `gaze.json` is the same shape and was missed.

## Two candidate repairs, neither taken

Not fixed here: it touches a live document contract that the head-motion work is
consuming, and changing the path requires the **writer's and the reader's** settings
to move together — a mismatch breaks tracking silently, which is the same failure in
a new place.

- **(a) One env line, no code.** Point `PERCEPTION_GAZE_PATH` at a directory
  perception owns (e.g. `~/.local/state/hexapod/gaze.json`), exactly as D.7 did for
  the SEV pause file. Removes the deletion. **Does not** remove the ambiguity. Note
  the brain's `GazeRelay` resolves its own path (`gaze_relay.py:463`,
  `default_gaze_path()`), so both sides must be changed in one step and verified
  equal afterwards.
- **(b) Make the writer continuous.** A no-target heartbeat rewriting the envelope
  with an **unchanged `seq`** and a moving `ts`. The relay's cursor is on `seq`, so
  nothing new would be pushed, but `absent` would then mean *"perception is not
  writing"* — a real fault — and `stale` would mean *"the writer died"*. This is the
  one that makes the reader's vocabulary honest, and it should re-read the relay's
  400 ms `stale` horizon in the same pass.

**(b) is the better fix and (a) is the cheaper one; they are not exclusive.**

## What recovery does NOT need

A restart. `GazeRelay.poll` never latches — `_poll_document` (`gaze_relay.py:942`)
increments `counters.absent`, sets `last_refusal`, and returns 0, and the next poll
re-reads the path. The moment a face is detected the file reappears and relaying
resumes within a tick.

## One figure withdrawn

I reported "74.5% of 2.84M relay polls read stale" as chronic starvation. The reading
was real but the conclusion was not: that brain had been up 31.5 hours in a mostly
empty room, so most of that fraction is **"nobody in frame"**, which is the correct
and harmless case above. The counters were in-memory and died with the 15:37:50Z
restart, so the figure is no longer re-checkable and should not be carried forward.
Against it stands the measurement that matters: perception built and sent **3,475
head targets at ~8/s between 15:24:02 and 15:31:03Z with `targets_dropped` 0** while
Ryan was present. **The feed was never starved.**
