# Task 71: one clause of lookahead in the speech pipeline

**Box:** gx10-1. **Results:** `docs/results/71-clause-lookahead.md`, raw
under `bench/71/gx10-1/`. Written 2026-09-23 04:59Z on Ryan's words: "yes we should
build a clause of lookahead", after results 70's pipeline read: the
clause pipeline is strictly serial (`session.py:2144-2145` awaits
`_speak` for clause N before clause N+1's `tts_engine.stream()` is
called), the per-boundary gap equals the TTS engine's time to first
byte (558.6 to 575.4 ms over five nights, 588 boundaries, the brain
adding 0.1 ms), 95.1 percent of boundaries had the next clause's text
already queued, and the wait was 12.4 percent of all speaking time.
The 200 ms sentence pause (`tts.py:111`) stays as Ryan's prosody rule.
The first-clause floor stays as it is (task 70 B held). No engine, model
or context change.

## Goal

Clause N+1's synthesis starts when its text is cut, while clause N
plays; its audio is held in a bounded queue of one clause and sent when
N's frames are done. Nothing else about what the robot says or when it
stops changes: a cancel or barge-in discards the held audio as well as
the current clause, the expression anchors still fire at the right
frame, the end-of-reply drain still means what it means, and synthesis
still stops when the socket cannot take audio.

## Part A: the build, with the tests that fail first

A.1 `_run_queue` split into a producer (cuts → `tts_engine.stream()` →
PCM into a bounded queue of one clause) and a sender (queue → 20 ms
frames → the socket), with file:line for every changed site.
A.2 Every buffered frame carries the cancel epoch; `_cancel_tts`,
`_drop` and the `audio.end` drain check are taught the new state
(`session.py:2137-2147` today; the `_cancel_epoch` comparison in
`_speak`; `_drop` in `_send_frames`); a cancel discards the held clause
and any in-flight synthesis, and `post_cancel_input_bytes == 0` holds
on the sender's side as task 67's harness asserts it.
A.3 Task 44's expression-anchor guarantee (`session.py:2156-2163`:
`_pcm_bytes` is byte-for-byte what it will be at the clause's first
send) re-derived for a producer that runs ahead: the anchor is bound at
the SENDER, on the frame actually sent, never on production; a test
that plays two clauses with an emote on the second and asserts the
frame it lands on.
A.4 Backpressure kept: the producer blocks on the bounded queue, the
sender blocks on the socket, so a stalled Pi still throttles the TTS
read within one clause; a test with a slow sink asserting the producer
does not run past the bound.
A.5 The sequence tests, each seen to fail against the serial code first
(a reverted copy on tmpfs, as task 70 did): the next clause's TTS
request leaves before the current clause's last frame is sent; a cancel
during the held state sends no held frame and leaves zero buffered
bytes; a barge-in during clause N's playback with N+1 synthesised
discards both; the emote anchor on a held clause lands on its first
sent frame; `audio.end` is not sent while the queue is non-empty; a
socket that stops reading stops the producer within one clause.
A.6 Task 67's harness gains its fourth phase ("clause N+1 synthesised
and waiting, then cancel") and passes it, offline, on gx10-1 or gx10-2
under the same ceilings as before; its result is the publish's
precondition. A.7 The whole tree's tests; the count from a real
summary line; the one environmental failure named if it recurs.

## Part B: the publish and the read

B.1 One announced brain publish at the three-clause gate, the tree
clean and the commit named, the installed unit's no-op stated; the
switch back is the serial path behind a setting
(`BRAIN_CLAUSE_LOOKAHEAD=0`), tested both ways. B.2 The read on Ryan's
next hour of turns from the ledger, the same joins as results 70 Part
A: the per-boundary gap (clause N's audio end to N+1's first audio)
against the five-night 558 to 576 ms; the modelled underrun share
against 8.0 percent, with the model's assumption stated; the cut mix
unchanged (the cutter is untouched); barge-in and cancel rows on his
turns with `post_cancel_input_bytes`. B.3 The frozen suite once under a
producer hold as the regression control (task 69's manifest shape, a
new nonce), the blinded review as B.3 of task 69 defines it, since the
suite's replies do not speak but the tool loop and terminal delivery
must be unchanged. B.4 Ryan's judgement, asked once in his words: do
the pauses he heard remain.

## Out of scope

The 70-character ceiling and sentence-only cuts (only if this does not
land); the re-seal transient on continuation requests (invariant 4;
the deferred re-seal or a larger prefill budget, a later brief); the
first-clause floor (held); continuous generation against the hold
(Task 67's comparison, later); MTP.

## Rules

CLAUDE.md's, all, and the invariants file updated in the same push as
the results: invariant 8b gains the fix and its measured gap. A publish
is preceded by the whole tree's tests; a check is seen to fail; the
sequence is tested, not the predicates; the quiet gate as worded; Ryan
told the brain is restarting.
