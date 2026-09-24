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

## Part C: the fix in place (added 2026-09-23 06:37Z on Ryan's words "instead of abandoning the lookahead, should we fix it?")

The live read of B.2 on Ryan's turns at 06:19 to 06:20Z was negative: the
lookahead path ran (the sent pair non-None on every clause) and the gap
did not close (566.4 ms p50, n 8, against the five-night 558 to 576),
because the producer never ran ahead: clause N+1's TTS request left 0.4
to 1.9 ms after clause N's last sent frame on eight of eight boundaries
and nothing was ever held, while the engine's RTF is 0.67 (it can get
ahead) and the offline harness, driving the same real session with
clauses that also exceed the byte budget, read 20.4 ms. The lookahead
stays live at its default (its behaviour is identical to serial and the
cancel paths passed the harness and mutants); the rollback is cancelled.
C.1 A scoped commit instrumenting the gate: one row per producer
decision at `_await_lookahead_room` (`session.py:2342`) and per
`_clause_done` (`:2585-2587`) with the clause index, `_ahead`,
`_lookahead`, `_ahead_room`'s state, the bytes held, the byte budget's
reading, the reason the producer waited and for how long; the same rows
in the harness; the boot line printing the pipeline setting beside
decode_pacing; the whole tree's tests; the publish at the gate,
announced. C.2 The read: on his next turns, the row that says why the
producer waited at the first boundary when `_ahead` should be 1
against `_lookahead` 1; the harness run with identical instrumentation
beside it; the divergence is the cause. C.3 The fix as its own scoped
commit with a sequence test reproducing the live coupling (the
producer must not wait on the sender's clause-done when room exists),
seen to fail on the current code; the publish; the same live read
against the 558 to 576 band; then B.2 to B.4 as written.

### Part C amendment (2026-09-23 06:59Z): the cause, and the fix's commit

Found from data already on disk before the instrumentation was
published: `_produce_queue` awaits the whole of clause N's `_produce`
(`session.py:2376`, `await self._current`) before it takes clause N+1,
so two engine calls never overlap; clause N+1's request leaves 0.62 to
4.06 ms after clause N's last chunk on all eight live boundaries. The
hold never fills because the live socket accepts at about 1.49× real
time, the same rate the engine produces (1/0.67), so `_produce` is
never blocked on the budget and simply ends when the stream ends. The
offline harness's sink took 20 ms per 20 ms (1.0×, slower than the
engine), so its hold saturated at the budget, `_produce` blocked inside
the stream, and clause N+1's request left two seconds early: the
harness's sink rate was the variable. The fix: the producer spawns
N+1's synthesis while N is still streaming, and the existing
`_ahead`/`_ahead_room` bound limits it to one. Requirements on the
fix's commit: the harness's sink set to the live rate so it reproduces
the live state (held bytes about 0) before the fix, the sequence test
written against that sink (failing on the current code, passing on the
fixed one: N+1's request leaving while N streams, `_ahead` 1 with room,
held bytes non-zero), the 1.0× sink kept as a second arm; the cancel,
barge-in and drain tests and the harness's fourth phase re-run on the
fixed code, since the hold is now genuinely non-empty live. One
publish carries the instrumentation and the fix. Prediction for the
live read: the sent-pair gap at the boundaries after the first well
under the 558 to 576 band; the first boundary still pays one TTFB.

## Out of scope

The 70-character ceiling (raised to 120 on 2026-09-23, task 74 R.3, CORRECTION 2026-09-24 04:17Z (planning session, docs sweep)) and sentence-only cuts (only if this does not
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
