# Results 135 Part B: `played_ms_pi`, and the row it could not be written on

**Box:** gx10-1. **Written:** 2026-10-03, this box's `date -u`. **Raw:**
`~/bench-archive/135b/`, `~/bench-archive/playedseam-20261003/`.

**This file exists because Part B did not have one.** Results 135 `:8` records
that Part B is not in it — *"Planning ruled it gx10-1's… it owns the deploy that
makes `played_s` real and the live store to read the field's first rows in"* —
and gx10-1 then landed Part B and wrote nothing. `grep -rln played_ms_pi
docs/results/` returned **nothing** until this file. CLAUDE.md's rule is that a
result existing only in a commit does not exist, so for a day Part B did not.
That omission was found while writing up the reversal below, which is a smaller
thing than the record it was missing from.

## 1. What Part B landed, and the design was sound

Pushed **2026-10-03 as `91215387`** (`a29110bf..bd3907da`'s union receipt, four
gates exit 0, 7,479 passed; receipt at `~/bench-archive/union-20261003/receipt.log`).
It put the Pi's own `played_s` — what the device was actually handed — on two
brain rows as `played_ms_pi`, beside `speech_outcome`, so a reader could compare
what reached the room against what the gateway thought it sent.

Three decisions of it stand and are not touched by section 3:

* **`null`, never `0`.** A reply whose report has not arrived reads absent, and a
  seen-to-fail holds that `0.0` and `None` cannot be confused — `0.0` is "the
  device was given nothing", which is a measurement.
* **Keyed on the run, never the session.** `session.py:4297`'s comment names the
  failure it exists to prevent: *"a reply whose report has not arrived cannot be
  handed the previous reply's figure -- the silent, cumulative failure
  `speech_end_registry` was written about."*
* **The registry is written BEFORE the row** (`telemetry.py:330`), so a store
  write that raises loses the row and not the figure.

## 2. THE MEASUREMENT NOBODY TOOK, and it needed a live reply

**`played_ms_pi` was null on 12 of 12 `turn_marks` rows** written after the
04:42:22Z restart that landed it — every real reply Ryan had that morning. The
key was present on all twelve; its value on none.

The cause is an ordering, not a missing value, and it is two subtractions:

| run | `turn_marks` written | `body.speaker` arrives | gap |
| --- | --- | --- | --- |
| `r97fd202e8351` | 11:10:07.288Z | 11:10:08.821Z | **+1.53 s** |
| `r844afa20cea4` | 11:13:58.256Z | 11:14:00.211Z | **+1.96 s** |

`PLAYED.peek(run_id)` runs when the row is written; `PLAYED.note(run_id,
played_s)` runs when the Pi's speaker frame lands, after the audio finishes
draining. So the guard quoted above is **correct reasoning on a false premise**:
it treats "a reply whose report has not arrived" as the exception, and on the
normal path it is **every reply**. Nothing in Part B's own tests could see it —
they supply the figure, so the ordering never arises — and it took a live reply
to produce.

**And the figure was never missing.** Over the same twelve replies,
`body.speaker` carries **12 rows, 12 with `played_s`, 12 with `run_id`** — a row
written after the drain, keyed by the run, complete. There were two homes for one
number and the one that could hold it was not the one being read.

## 3. THE REVERSAL, and it is a reversal and not a fix

Landed **`8e46d55b`** (receipt 17:41:23→18:28:32Z, four gates exit 0, 3 clock
verdicts, 0 anchored failures, `nvrm-in-window 0`; log at
`~/bench-archive/playedseam-20261003/receipt.log`).

* **`played_ms_pi` comes off `turn_marks`.** A field that is structurally
  unfillable on a row is a promise the row cannot keep.
* **It stays on `run_aborted`.** `engine.py:4962`'s comment argues the untidy
  case — an abort after the audio finished — *"has its report already in hand
  here"*, a genuinely different ordering. **This path is UNMEASURED: 0
  `run_aborted` rows carry the key, all-time, because no run has aborted since
  it landed.** Kept on an argument from the writers, said as such in the code and
  its test, and not claimed to work.
* **The reader joins `body.speaker` by `run_id`.** One tuple: `PLAYED_EVENTS`
  from `(turn_marks, run_aborted)` to `(body.speaker, run_aborted)`. No new
  query and no new plumbing, because `_played_by_run` was **already** a
  `run_id`-keyed map over the day's `source='gateway'` rows and
  `telemetry.py:110` already put `body.speaker` in that source.

**Two of the brief's claims were wrong and were corrected from the code**, which
is the reason the change is one tuple rather than new plumbing:

1. `engine.py:1297` was briefed as a `turn_marks` peek site. It feeds
   `why.build_aborted_row` from `_drop_queued`, so it writes **`run_aborted`**.
   `turn_marks` had exactly **one** peek site; `run_aborted` has two.
2. The reader was briefed as needing plumbing. It needed a tuple.

**The seen-to-fail reproduces the live defect in a fixture**, which is the thing
Part B's own mutants could not do: reverse-applying the source changes gives **18
failed, 26 passed**, and the headline is `assert None == 640.0` — the reply's
`body.speaker` row exists and says 0.640 s while the old reader renders a blank.
Green after: **44 passed**, from 32. The fixture's playback rows now come through
the real dispatcher, parser and sink into a real `Store` rather than a
hand-written dict.

**Also in that commit, declared:** `perception/row_keys.py:1328`'s comment said
the two non-event reasons were *"named once so a reader and a writer spell them
alike"*. They are named **twice** (`sev.py:1505-1506` and there) and are now held
equal by a test; the comment says so.

## 4. Two void receipt starts, and an absence check that could not fail

The receipt for section 3 was started **twice wrongly before it ran**, and both
were one fault. It was derived from `~/bench-archive/receipt-template.sh` with
`sed` substitutions for `hexapod-sevdoc` and `SEVDOC RECEIPT` — **the template
had been saved from the gatetext receipt, so neither string was present and both
substitutions silently did nothing.**

* **Run 1 gated the wrong worktree**: `WT` still pointed at `hexapod-gatetext`,
  re-gating a tree landed two hours earlier. `receipt-VOID-wrong-worktree.log`.
* **Run 2 gated the right tree under a title naming the wrong task**, which would
  also have left the completion waiter hunting an END line the script never
  emits. `receipt-VOID-mislabelled.log`.
* **The verification passed because it was wrong.** It printed `stale sevdoc
  refs: 0` and that was read as clean. It was zero because `sevdoc` was never in
  the file.

Caught by reading the receipt's own first lines, where `worktree HEAD` did not
match the commit just rebased. Both stops were by unit, cgroup verified gone,
census 0, partial logs kept.

**The rule, in gx10-2's sharper form rather than mine.** I wrote it as "list
what the script will emit; never assert an absence". Its version is narrower and
better: **a verification that counts what a change was supposed to REMOVE cannot
distinguish success from a no-op, so the check must count what the change was
supposed to PRODUCE.** What actually caught this was exactly that — the receipt's
own `worktree HEAD` line against the commit just rebased. Its receipts name the
tree from `git rev-parse HEAD^{tree}` inside the receipt for the same reason: a
title can lie about which tree ran, a tree id cannot.

Same shape as a log file read all night that did not exist, a grep that matched
test names, and a `__file__` guard comparing a path against itself: all four
reported clean by looking for the wrong thing, and all four failed in the
direction that looks like success.

## 5. What is NOT established

* **The `run_aborted` path has never run.** 0 rows carry the key. Its ordering is
  an argument from `engine.py:4962`'s comment, not a measurement, and the first
  real abort after a completed playback is what would settle it.
* **The brain is still writing the `turn_marks` copy.** `8e46d55b` is on origin;
  the running child predates it. The console's read is live either way, because
  the rows it now joins were always in its source.
* **`played_s` has never been compared against what the room heard.** The
  arithmetic is asserted and the device figure is recorded; whether 0.640 s of
  samples is 0.640 s of sound in Ryan's room is a measurement only he can make.
* **`NULL_RUN_LIMIT = 8000`**, newest-first over `source='gateway'` for a day, is
  unchanged and is a pre-existing risk to this page: `body.pose` alone wrote
  **518 rows in one present hour**, so a busy day can spend the cap and drop the
  *earliest* replies off the read. Named, not acted on.
