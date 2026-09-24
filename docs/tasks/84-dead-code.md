# Task 84: remove the dead code (gx10-1)

Box: **gx10-1**. Written 2026-09-24 from Ryan's words: "Let's clean up
any dead code such as the speech lookahead."

## What is dead, and why

- The clause lookahead (task 71): the producer running a clause ahead,
  the per-lane hold and byte budget, the ContextVar trace cursor, the
  held-audio cancel path, `BRAIN_CLAUSE_LOOKAHEAD` and its `=0` path,
  the sequence and gap tests built for it. Results 78 Part C measured
  the speech service's lock as structural (one graph set with shared
  buffers and KV caches per process), so a second synthesis can never
  overlap the first in this engine; the lookahead can gain nothing here
  and results 71's park is closed. The two-process route, if ever
  taken, would be a new design, not this code.
- The rolling tail window of 18:05Z (`_roll_tail` and
  `CLAUSE_TRIM_POSTROLL_MS`), already replaced by the pause subtraction;
  confirm nothing remains.
- Any other path tonight's work retired: the bench-only stand-in hooks
  live under `deploy/tts-standin/` and are gx10-2's, not this brief's;
  the `MIND_UNITS` probe list is empty by design and stays (its probe
  returning `unknown` is the fix, not dead code).

## Part A: the inventory (read first)

A.1. List every symbol, env knob, test, and doc line that exists only
for the lookahead, with file:line, and for each whether anything else
references it (a grep for every name, including in tests and in
`docs/rules/`). Anything shared with the serial path (the cutter, the
pause, the trim, `_speech_pending`) stays and is named as shared.

A.2. The same for the tail window, and for any knob whose only remaining
value is its default because the feature behind it is gone.

## Part A result and amendments (2026-09-24 03:17Z, gx10-1, 2ef0b039)

58 lookahead-only items; 22 do-not-remove rows and 11 shared sites to
edit in place; 6 uncertain, each with its settling check. Five
plausible deletions that would have been wrong: `tests/rules/
test_tool_turn_lookahead.py` holds two of task 74's trim-rule tests and
is cited BY PATH at `tts.py:1099` and `:1197` as the reason
`BRAIN_CLAUSE_TRIM_HEAD` defaults off (and loaded by
`bench/74/gx10-1/arms.py:21`); `TtsTrace.t_last_sent_ms` is a name
collision with task 71's `ClauseMark.t_last_sent_ms` and predates it
(two more collisions beside it); the contract test
`test_tts_cancel_before_any_audio_start_says_nothing` was WEAKENED by
2f6e0f73 and is repaired to its stronger serial assertion, not deleted;
`_speech_pending()` has nine other consumers; `_cancel_epoch` is task
09's. The `tts_trace` row-schema items (`ClauseMark.take`,
`t_first_sent_ms`, `t_last_sent_ms`, `clause_first_sent`,
`clause_last_sent`, the `"take"` key) are lookahead-only and change a
live row's key set: a contract change, noted as such in the commit and
the contract's CHANGE-LOG.

B.1 corrected: results 71's five `=0` receipts prove the `=0` BRANCH
matched pre-lookahead behaviour, not byte-identity of the source, since
`_run_queue`/`_speak` were edited by tasks 74 and 80 afterwards. The
receipt is the one results 71 itself used: `git archive 5ee00de0^` onto
`/dev/shm`, diff `session.py` against the tree after the removal, and
the diff must be task 74's and task 80's changes and nothing else; the
five tests run before and after as well.

B.2 corrected: `docs/rules/voice-gateway.md` has no mention of the
lookahead; only `turn-latency-invariants.md` does, one live-behaviour
block (`:160-169`, false once the sent-pair fields go) rewritten as
history and four history blocks kept in past tense with the structural
reason added; its three stale line numbers at `:463-465` (one repeated
in results 71 §2) fixed in the same edit.

Out of scope, on the items list: a test docstring describes
`BRAIN_CLAUSE_TRIM_HEAD` as 1 where the live process reads 0.

PART B IS HELD until task 83's in-flight-audio read lands, because the
removal touches `_run_queue` and `_speak`, the code that read may
implicate; it starts on the planning session's word.

## Part B: the removal

B.1. Remove what A names as lookahead-only, in one commit per feature,
each message naming the results file that retired it. The serial path's
behaviour is byte-identical afterwards: the tests that drove the
`BRAIN_CLAUSE_LOOKAHEAD=0` path against the pre-lookahead code (results
71) are the receipt for that, run before and after. Tests that existed
only to exercise the lookahead go with it; tests that exercise the
serial path stay.

B.2. `docs/rules/turn-latency-invariants.md` and `voice-gateway.md` are
updated in the same push: the lookahead entry reads as history with
its results and the structural reason it is gone, never deleted.

B.3. Whole-tree receipt on a clean tree; one gated restart with the
knobs printed (the `BRAIN_CLAUSE_LOOKAHEAD` line removed from the env
file, with the backup and comment as before); Ryan's next replies read
for the boundary table unchanged against tonight's.

## Record

`docs/results/84-dead-code.md`: the inventory, the commits, the
before-and-after receipt, and the list of what was judged shared and
kept. Done means the tree carries no lookahead symbol outside the
history sections of the rules and results.
