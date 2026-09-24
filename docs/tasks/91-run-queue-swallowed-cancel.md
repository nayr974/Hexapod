# Task 91: `_run_queue` swallows its own cancellation (gx10-1)

Box: **gx10-1**. Written 2026-09-24 by the planning session from gx10-1's
task 84 Part B report (the defect found, deliberately not fixed inside
the removal, and named). After the 84/88 restart, not before.

## Why

`brain/src/brain/gateway_voice/session.py:3037-3052` (`_run_queue`, the
serial clause loop the robot has run since 2026-09-23 08:18:56Z) awaits
each clause task inside `contextlib.suppress(asyncio.CancelledError)`.
That suppress is meant for the clause (`self._current`, cancelled by
`tts_cancel`), but a `CancelledError` delivered to `_run_queue` ITSELF
while it awaits `self._current` is swallowed too: the loop returns to
`await self._queue.get()` and lives on. A `_worker` cancelled from
anywhere other than `aclose` (which queues `None` first) is a task that
cannot be killed. It wedged a whole-tree test run for eight minutes
(faulthandler dump in 84 B's record). It was invisible until task 84 B
because the offline suite's bare `VoiceConfig()` defaulted
`clause_lookahead` to 1 and never spawned `_run_queue`. It is
pre-task-71 code, byte-identical to the pre-lookahead source, which is
why 84 B left it: the archive-diff receipt certifies that identity.

## Part A: the fix, on the sequence

A.1. Distinguish the two cancellations: on `CancelledError` while awaiting
`self._current`, if `_run_queue`'s own task is being cancelled
(`asyncio.current_task().cancelling()` on 3.11+, or a flag the canceller
sets; name the interpreter version the unit runs and pick accordingly),
cancel `self._current`, re-raise, and let `_maybe_finish_turn` not run;
otherwise the clause was cancelled and the loop continues as today.

A.2. Tests on the sequence, each seen to fail on the current code first:
(1) `tts_cancel` mid-clause: the loop continues, `audio_end` bookkeeping
as today; (2) the worker task cancelled from outside while a clause is
in flight: the worker ends within one tick, the clause task is cancelled,
no `_maybe_finish_turn`; (3) the worker cancelled while parked on
`queue.get()`: ends as before. A fourth: `aclose` still drains by the
`None` sentinel.

A.3. Live impact stated with the live callers: every site that cancels
`self._worker` or a task group containing it, by file:line, and which of
them can fire on the robot.

## Part B: the restart

Rides the next gated brain restart after 84/88 (never its own unless a
live caller in A.3 can fire). Whole tree's tests; the archive-diff
discipline no longer applies to this hunk (the removal's receipt is
already taken); the step line names the commit.

## Record

`docs/results/91-run-queue-swallowed-cancel.md`; a dated line in
`docs/rules/turn-latency-invariants.md` 8b (the serial loop's code is
no longer byte-identical to the pre-lookahead source, and why).
