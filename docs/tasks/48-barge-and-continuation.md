# Task 48: the barge cancels what it overtakes, and a continuation is one turn

**Box:** gx10-1 (the brain's run engine and voice gateway). **Depends on:**
results 48 Part A (d849a1f, 2026-09-19 08:40Z). **Results:** the build and
the read appended to `docs/results/48-barge-and-queued-turns.md`, raw under
`bench/48/gx10-1/`. Written 2026-09-19 08:45Z on Ryan's report of
2026-09-19 (quoted at the top of results 48).

## Goal

Results 48 Part A confirmed Ryan's three claims with three mechanisms:

1. **A pause commits two turns, both replied to.** Voice and web share
   priority 100 (`states.py:67-83`), so voice never preempts voice; a new
   turn on a busy session goes to `_queue_locked` (`engine.py:743-782`),
   which coalesces only when the slot holds a QUEUED turn. The first final
   is ACTIVE, so the first and second finals of one utterance can never
   merge; only the third and later do (5 of 145 finals, 3.4 percent).
2. **Replies queue.** A user turn row's `ts` is its admission time; the
   depth-1 queue holds the next turn until the active run finishes.
3. **A barge starts the queued turn rather than cancelling it.**
   `RunEngine.abort` covers the active run only (its docstring at
   `engine.py:915-916`: an abort naming a queued run is a silent no-op);
   `_finalize` defaults `promote=True` (`engine.py:906`) and
   `body/server.py:541-546` passes no override, so six of twelve barge
   aborts were followed 1 ms later by a PENDING row for the promoted turn,
   one of which spoke 12,320 ms answering material five seconds overtaken.
   The worst sequence, 08:10:53 to 08:11:11Z: eight commits in seventeen
   seconds, five runs, four barge aborts, five replies, four spoken in part.

The old app had the first rule (`RRRobot robot/src/rrrobot/voice/
turn_route.py:46-50`): a four-way speaker-aware route, NEW / MERGE /
OVERHEAR / SUPERSEDE, `MERGE_WINDOW_S = 12.0`, `MERGE_MAX_CHARS = 800`,
where MERGE aborted the in-flight run and resent the joined text
(`audio_coordinator.py:1536-1539`); its docstring names claim 1 ("ONE
spoken utterance become many brain turns"). Parity is Ryan's standard and
here it is also the answer. This task lifts that route and closes the
barge hole, with the instruments that made Part A's read hard.

## The semantics, ruled

- **The newest utterance wins.** A barge (speech from the person the robot
  is answering, arriving while a reply is in flight) cancels the current
  reply and every queued reply to earlier turns; the queued turn is not
  promoted. Ryan's words: "even when the barge cuts it off it is still
  responding to the next, earlier, turn", said as the fault.
- **A continuation is one turn.** A final from the same speaker within the
  merge window of the previous commit joins that turn: the in-flight run
  is aborted and the joined text resent as one turn, whether or not the
  previous run has produced audio (Part A: every barge in the run of eight
  arrived after the previous reply's first audio, so a "before first
  audio" clause catches none of them). The old app's window of 12.0 s is
  the carried value; Part A's sizing (3.0 s catches half of the plausibly
  one-utterance pairs, 12.0 s a quarter of all pairs, nothing under 1.0 s
  by construction) is the number Ryan reads when he judges the result.
- **OVERHEAR and SUPERSEDE** are read from the old source before the
  build and lifted where the diarizer's speaker label makes them
  decidable; where it does not, the rule is recorded untested, not
  implemented.

## Part A: the old route, read verbatim

Gating question (added 2026-09-19 08:44Z, from the worker's C.0): the merge assumes
one speaker across the fragments, and this system's diarizer label may
be a per-session cluster rather than an enrolled identity. The merge's
speaker test is therefore "not a different confirmed speaker", never
"the same speaker": an absent, uncertain or re-formed label does not
defeat a merge; a merge is refused only when the second final's label
is confirmed different (a differing bound name, or a differing cluster
with the room row's presence count above one as the second witness).
Part A reports what that test does to the eight fragments of 08:10:53
to 08:11:11Z and to the 35 plausibly-one-utterance pairs; where the
label is the only signal and unstable, the rule falls to the window
and the room count and the label is recorded untested. The window
12.0 s and cap 800 are carried as the old app's values, unsourced, if
no derivation is found; Part A's sizing is what Ryan reads.

The four cases of `turn_route.py` with their conditions, the window, the
cap, and what each did to the in-flight run, the queue and the text, with
source lines; what "same speaker" meant there and what the diarizer gives
here (contract 4.2/4.10, the bound name beside the raw tag); the joined
text's shape (`" / "` per brain-core.md:26 or the old app's) and the
directive combination rule kept.

## Part B: the build

1. The route as one function on the ingest path with the four outcomes,
   one constant per window and cap, defaults the old app's, settable.
2. MERGE: the active run aborted and the joined text submitted as one
   turn under the first turn's identity, the second final's row kept and
   marked merged; the queue's coalesce left for the queued case it already
   covers.
3. Barge: `abort` names the session, cancels the active run, drops every
   queued turn for that session with a row saying so, and `_finalize` does
   not promote on a barge; the shell's cancel frame follows as today.
4. Instruments Part A had to work around: `audio.cancelled` written as a
   row, not only a wire frame; a coalesce and a merge each write a row
   naming the turns joined; the user turn row carries the commit time
   beside the admission time, one constant each with the writer and the
   reader sharing it.

## Part C: tests seen to fail

The run of eight (08:10:53 to 08:11:11Z) replayed from its rows as a
fixture through the route: the expected outcome is stated first (which
finals merge, which barges cancel what, how many replies are spoken) and
the test is red before the build; a continuation inside the window and
one outside it; a barge with a queued turn, the queue emptied and nothing
promoted; a different speaker's final not merged; the rows read back out
of the store. The whole tree's tests before the publish, the count from a
real summary line.

## Part D: the publish and the read

Publish at the quiet gate as its own announced restart, the tree read in
the same call. Then Ryan's next conversation: pairs inside the window and
how many merged, barge aborts and what followed each (nothing, as ruled),
replies spoken per utterance against Part A's five for one, the merge
row's join shape read for sense, and any turn merged that should not have
been. Ryan's judgement asked once, in his words: does the robot now answer
what he said last, and only that.

## Out of scope

The 0.35 s silence window itself (task 47's replay and Ryan's choice);
gaze (item 22); the fixups; speaker-aware OVERHEAR beyond what the label
decides today.

## Rules

CLAUDE.md's, all. A restart is a publish at the quiet gate with the tree
read in the same call; the whole tree's tests before it; every check seen
to fail; a reader and a writer share the key; a rule that cannot be
exercised is recorded untested; one line to the planning session per
push. Clock: Part A and the build committed and tested by 10:30Z, or the
blocker; the publish at the gate after; the read as Ryan's turns arrive.
