# Results 74: the clause silence trim's head hold, at the live state

Box: **gx10-1**. Raw under `bench/74/gx10-1/`. HEAD `46a72742`, working tree
otherwise clean. Written 2026-09-23 20:2xZ (`date -u`, this box).

## Part A — the text stall was not a text stall

The brief `docs/tasks/74-text-stall.md` was written to characterise 42 "text
stalls" and four that Ryan heard. **Its population is misnamed and its premise
is refuted.** That correction is recorded in full in results 71 (dated
2026-09-23 16:0xZ) and in invariant 8b; the short form, because a results file
should not make its reader chase a correction in another file:

The cause rule was "the next clause's `t_request` delta exceeds the previous
clause's `audio_seconds`", read as *the brain had no next clause to send*. On
the serial path that reading is arithmetically impossible: `t_request_{N+1}`
**is** `t_end_N`, 0.0 to 0.4 ms apart on every boundary of both of Ryan's
2026-09-23 replies, because `_run_queue` (`gateway_voice/session.py:2894`)
cannot start clause N+1 until clause N's `_speak` (`:2911`) returns and
`_speak` ends awaiting `_send_frames`. The rule measures the PREVIOUS CLAUSE'S
SEND TIME and says nothing about text.

In all seven measured gaps the model had finished the **entire reply** 14 to
51 seconds earlier, completion tokens inside every gap were 0, the engine read
`Running: 0 reqs, Waiting: 0 reqs`, and no ambient consumer entered any
window. The mechanism is the gateway blocked in `await
websocket.send_bytes()` on a bounded downstream buffer — an 8.60 s ceiling
across 200 replies, only 13 of 200 ever reaching it because it takes ~30 s of
speech to build the lead. The tell is on the row: `produce_ms` exceeds
`audio_seconds` **only** on the blocked clauses.

**The class is GATEWAY SEND-BLOCKED, not TEXT STALL.** Parts B and C of the
brief are not run, and should not be run as written: they would characterise a
population whose name is wrong.

**And the consequence for the instrument, which outlives the brief.** Every
term of the task 71 margin (`audio_N + pause_N − (t_first_chunk_{N+1} −
t_first_chunk_N)`) is production-side. Once the gateway runs more than about a
second ahead of realtime, that quantity is not the buffer the Pi holds and
cannot indicate an audible gap. `0/491` stays true as a measurement of the
production pipeline and is **not** evidence about what a listener heard.

## Part H is below, and it is the head hold's own reading

`docs/tasks/74-text-stall.md`'s Parts B and C remain unwritten by the decision
above, not by omission.

---

## Part H — the head hold and the tool boundary: is the filler's sound lost?

**The question.** The live brain runs `BRAIN_CLAUSE_TRIM_HEAD=1` **and**
`BRAIN_FIRST_CLAUSE_RELEASE=event` (pid 2550066's `/proc/<pid>/environ`, read
2026-09-23 19:5xZ; `BRAIN_CLAUSE_LOOKAHEAD=0` beside them). A previous reading
computed that the pair inverts an ordering
`tests/rules/test_tool_turn_lookahead.py` asserts — the filler clause's first
PCM reaching the socket before the tool runs — by about **−52 ms** at the fast
end of the measured continuation TTFT. The ordering is not the harm, though:
the head hold does not delay the first non-silent frame, it drops the silence
before it. What would be harm is the filler's **sound being lost** — held bytes
discarded by a cancel at the tool boundary, so the robot promises to look
something up and then goes quiet on the promise.

**The answer is A: the sound is not lost, and the ordering does not invert
either.** At the live state, at the worst measured corner, the filler's first
sound reaches the socket **228 ms before** the tool runs, and **every audible
sample the engine produced reaches the socket** in every arm, with no
`_cancel_tts` and no `audio.cancelled`. Both knobs stay.

### H.1 — why the reasoned −52 ms was wrong: a term the tree had already removed

The margin was built on "the first PCM cannot leave before the engine has made
the clause's silent head AND the trim's tail window: (480 + 440) ms of audio at
1.4925x = 616 ms" (`test_tool_turn_lookahead.py`'s `CONTINUATION_TTFT_S`
docstring, as it stood).

**The tail window no longer exists.** `46a72742` — "the tail is not trimmed by
holding: the pause pays for it instead" — replaced the rolling 440 ms window
with a pause subtraction; `ClauseSilenceTrim.feed` now returns the chunk it was
given, whole, past the head, and `flush()` measures the trailing run off bytes
the socket **already has**. So the head's 480 ms less the trim's 40 ms of
pre-roll is the whole hold: **440 ms of audio, 295 ms of wall clock**, not 920
and 616. Every margin computed off 616 is short by 176 ms. The docstring was
one commit behind the code it described, and it has been corrected in the same
change as this file.

Measured, against the engine's own first byte (arm 1 below): first PCM at
0.4571 s against `audio.start` at 0.1353 s — **322 ms**, the 295 plus frame
granularity. Not 616.

### H.2 — the arms

`tests/rules/test_tool_turn_lookahead.py`'s harness, driven by
`bench/74/gx10-1/arms.py`; a real `RunEngine` in `first_clause_hold`, a real
`Hub`, a real driven `VoiceSession`, the model emitting a filler clause,
request 1 aborted at it, a continuation that asks for a tool, the tool, and the
rest of the reply. The engine emits the measured clause shape (480 ms silent
head, 30 ms ramped onset, 140 Hz at 0.2 FS, 165 ms tail). All times are wall
seconds from `engine.submit`. `1stPCM` is the first byte at the socket;
`1stSOUND` is the first frame over `CLAUSE_TRIM_LEVEL_DBFS`, which is what the
person in the room waits for. `margin` is `tool_ran − 1stSOUND`.

| # | arm | `hold_s` | `audio.start` | 1stPCM | 1stSOUND | `tool_ran` | margin | aud in | aud out | cancels | `tool_loop` |
|---|-----|---------|---------------|--------|----------|-----------|--------|--------|---------|---------|-------------|
| 1 | head=1 event ttft=0.563 la=1 live-socket | 0.251 | 0.1353 | 0.4571 | 0.4717 | 0.8160 | **+344 ms** | 102313 | 102313 | 0 | 1/1 |
| 2 | head=1 event ttft=0.977 la=1 live-socket | 0.250 | 0.1353 | 0.4581 | 0.4720 | 1.2301 | +758 ms | 102313 | 102313 | 0 | 1/1 |
| 3 | head=1 event ttft=0.563 la=1 slow-sink | 0.250 | 0.1367 | 0.4597 | 0.4816 | 0.8173 | +336 ms | 102313 | 102313 | 0 | 1/1 |
| 4 | head=1 event ttft=0.977 la=1 slow-sink | 0.250 | 0.1358 | 0.4579 | 0.4785 | 1.2287 | +750 ms | 102313 | 102313 | 0 | 1/1 |
| 5 | head=1 event ttft=0.563 **la=0** live-socket | 0.251 | 0.1365 | 0.4589 | 0.4732 | 0.8165 | +343 ms | 102313 | 102313 | 0 | 1/1 |
| 6 | head=1 event ttft=0.977 **la=0** live-socket | 0.250 | 0.1363 | 0.4582 | 0.4726 | 1.2295 | +757 ms | 102313 | 102313 | 0 | 1/1 |
| 7 | **head=0** event ttft=0.563 la=1 (control) | 0.251 | 0.1361 | 0.1362 | 0.4576 | 0.8163 | +359 ms | 102313 | 102313 | 0 | 1/1 |
| 8 | **head=1 event ttft=0.563 la=1 req1=0.30** | **0.135** | 0.4360 | 0.7578 | 0.7721 | 1.0001 | **+228 ms** | 102313 | 102313 | 0 | 1/1 |
| 9 | head=1 **poll** ttft=0.563 la=1 req1=0.30 | 0.251 | 0.4364 | 0.7576 | 0.7720 | 1.1181 | +346 ms | 102313 | 102313 | 0 | 1/1 |
| 10 | **head=1 event ttft=0.977 la=1 req1=0.30** | **0.135** | 0.4368 | 0.7591 | 0.7736 | 1.4152 | **+642 ms** | 102313 | 102313 | 0 | 1/1 |
| 11 | head=1 poll ttft=0.563 la=1 (control) | 0.252 | 0.1361 | 0.4573 | 0.4718 | 0.8171 | +345 ms | 102313 | 102313 | 0 | 1/1 |

`la` is `BRAIN_CLAUSE_LOOKAHEAD`; 0 is the live value and 1 is the arm the file
under test asserts. `ttft` is the continuation's time to first delta, at the
two ends of the live range (0.563 s, `bench/12/release/decision.txt:15`; 0.977 s
median, `docs/results/65-continuation-and-clause-benchmarks.md:16`). `req1` is
request 1's own time to first delta — see H.4, which is why arms 8 to 10 are
the ones that count.

**Rows 8 and 10 are the live state.** Worst corner, arm 8: the promise is
audible **228 ms** before the tool runs. Every arm's first PCM precedes
`tool_ran`; the assertion `index_of("pcm", 1) < index_of("tool_ran")` passed
11 of 11.

### H.3 — the audibility ledger: nothing was lost

Counted in samples over the trim's own threshold (`CLAUSE_TRIM_LEVEL_DBFS`,
−50 dBFS), on the engine's side as it yields and on the socket's side as it
receives — the same quantity counted twice, not two quantities that agree.

* **102,313 audible samples produced, 102,313 delivered, in all 11 arms.**
* The filler alone: **85,680 bytes produced, 27,009 of them audible; 66,240
  bytes delivered, 27,009 of them audible.** The 19,440-byte difference is
  exactly accounted: 21,120 bytes of head silence dropped (440 ms) **minus**
  1,680 bytes of pause appended (the 200 ms sentence pause less the 165 ms
  measured tail, `pause_after`). Residual 0.
* With the head hold OFF (arm 7) the same clause delivers 87,360 bytes and the
  same 27,009 audible samples. **The head hold changes the byte count and not
  the sound**, which is what it is for.
* Frames on the wire in every arm: `audio.start`, `audio.end`. No
  `audio.cancelled`. `_cancel_tts` fired **zero** times, and the check is the
  `speech_cancelled` ledger row, which task 48 Part B made unconditional, so
  cancels that send no frame are counted too.
* Cost of the head hold in **sound**: arm 1 vs arm 7, 0.4717 s against 0.4576 s
  = **+14 ms**, about two-thirds of one TTS frame. Cost in **first byte**:
  0.4571 against 0.1362 = +321 ms, all of it silence withheld.

### H.4 — the fault this measurement found in the harness: `release=event` was inert

The first eight arms were run without a time to first delta on request 1, which
is what the harness shipped. In that shape **`BRAIN_FIRST_CLAUSE_RELEASE=event`
does nothing**: `hold_s` reads 0.251 s under `event` and 0.251 s under `poll`,
while the `decode_pacing` row records `hold_release_mode: event` and
`hold_release: audio_sent`. A knob that reads on and behaves off.

The mechanism, from `bench/74/gx10-1/waiter_probe.py`:

```
('add_first_audio_waiter', 0.0179, <progress>, 'registered')
('_audio_waiter',          0.0179, 'waiter',   <progress>)
('reset',                  0.0181, <progress>, 1, [... 'driven.py:435:_begin'])
('note_first_audio_sent',  0.1538, <progress>, 0)     <- zero waiters left
```

The driven run observer resets the session's `SpeechProgress` on
`user_message_ack` (`gateway_voice/driven.py:435`), and a reset drops the
first-audio waiters. With request 1 answering in zero wall time the engine's
deltas, the clause abort and the hold all run inside one scheduling step, so
the hold registers its waiter **2 ms before** the hub's pump delivers the ack —
and the ack's reset throws it away. The hold then polls.

**This is the stub's fault, not the brain's**, and it cannot happen live: the
ack goes out at the top of the turn and request 1 costs hundreds of
milliseconds. Confirmed by giving request 1 a 0.30 s time to first delta (arms
8 to 10): `hold_s` **0.135 s** under `event` against **0.251 s** under `poll`,
and the continuation goes out on the `audio.start` mark to the millisecond
(request 2 at 0.4364 s against `audio.start` at 0.4361 s). So the event release
works, it is worth **118 ms** of the margin in this harness (arm 8 vs arm 9),
and the margin survives it with 228 ms to spare.

It is the family the file's own header names — an engine of infinite speed
makes a feature look like whatever the scheduler happened to do — arriving on
the other side of the turn. The harness now takes `req1_ttft_s`, section 5 sets
it, and the test asserts `hold_s < PACING_POLL_S` so an arm that quietly polls
fails instead of passing with wider margins.

### H.5 — a cancel while the head is held: what it costs, measured

The other half of the question. `bench/74/gx10-1/cancel_sweep.py` synthesises
one clause and cancels it at a fixed wall time, head hold on and off, both
cancel sites (`tts_cancel` via `on_json`, and `barge_in`). Audible samples
produced against audible samples delivered:

| cancel at | head on: in → out | head off: in → out | sound lost to the hold |
|-----------|-------------------|--------------------|------------------------|
| (none)    | 57845 → 57845     | 57845 → 57845      | 0 |
| 0.10 s    | 0 → 0             | 0 → 0              | 0 |
| 0.20 s    | 0 → 0             | 0 → 0              | 0 |
| 0.30 s    | 0 → 0             | 0 → 0              | 0 |
| 0.35 s    | 0 → 0             | 0 → 0              | 0 |
| 0.40 s    | 0 → 0             | 0 → 0              | 0 |
| 0.50 s    | 1866 → 1392       | 1866 → 1866        | **474 samples (19.8 ms)** |
| 0.70 s    | 8982 → 8508       | 8982 → 8982        | 474 samples (19.8 ms) |
| 1.00 s    | 19419 → 18945     | 19419 → 19419      | 474 samples (19.8 ms) |

Identical for `tts_cancel` and `barge_in`. Read it two ways:

* **While the head is actually held (0.10 to 0.40 s) nothing audible is lost,
  because there is nothing audible yet.** The engine has produced only its
  silent head; the hold discards silence and the no-hold arm delivers silence.
  A cancel in the head window costs the same amount of speech either way:
  none. The 0.10 s row produces nothing at all and sends no frames; the 0.20 to
  0.40 s rows send `audio.start` then `audio.cancelled`, with the head hold
  having put zero bytes on the wire and no-hold having put 4,800 to 19,200
  bytes of silence on it.
* **Past the onset the hold is one frame behind**, so a cancel there loses the
  474 audible samples (19.8 ms) that no-hold would already have delivered. It
  is constant, it is the same 14 ms of first-sound delay seen from the other
  end, and it is under one TTS frame. It is also a **cancel** — a barge-in or
  a `tts_cancel`, where the reply is meant to stop.

So: a cancel while the head is held does not cost the filler its sound, and no
cancel fires at a tool boundary at all. The turn engine has no `_cancel_tts`
call site at a tool boundary (`test_the_tool_boundary_cancels_no_synthesis` has
the structural argument); the session cancels on `tts_cancel`, a barge-in, an
`aborted`/`error` terminal and `aclose`, and a tool turn that ends `final`
meets none of them. Request 1's abort is not a run terminal: the arms above end
`final` with `request1_finish_reason: aborted:first_clause` and zero cancels.

### H.6 — verdict, and what changed

**A.** The filler's sound reaches the socket and plays regardless of the tool
starting earlier. The ordering assertion and the audibility verdict both pass,
stated separately:

* **Ordering:** `index_of("pcm", 1) < index_of("tool_ran")` — **passes, 11 of
  11 arms**, margin +242 ms at the worst live corner (first PCM 0.7578 against
  `tool_ran` 1.0001, arm 8). The reasoned figure was −52 ms; the error was the
  176 ms of removed tail window plus the 118 ms the event release really costs
  rather than the 212 ms borrowed from the live poll figure.
* **Audibility:** every audible sample produced reached the socket in every
  arm; no `_cancel_tts`, no `audio.cancelled`; the first sound precedes the
  tool by 228 ms at the worst corner and 642 ms at the median.

**Both knobs stay.** No brain code changed. What changed is the test file:

* `CONTINUATION_TTFT_S`'s docstring, which carried the removed tail window, the
  616 ms sum, and the sentence "Two knobs, both off today" about a brain that
  had been running the head hold since 19:07:21Z the evening before.
* `RealTimeSink` and `TtfbTts` now count audible samples on both sides.
* `ScriptedGateway` takes `req1_ttft_s`, with H.4's mechanism in its docstring.
* `ToolTurn` takes `release` and `ttft_s`, and stamps `tool_at`.
* **Section 5**, `test_the_filler_is_heard_whole_at_the_live_state`, two arms
  (fast and median TTFT) at head hold on, `release=event`, request 1 at 0.30 s.
  It asserts the hold really released on the mark, that nothing cancelled, that
  audible in equals audible out, and only then the ordering.

Each of section 5's four assertions was **seen to fail** before it was trusted,
against input built to take it:

| assertion | refuting input | failure |
|-----------|----------------|---------|
| hold released on the mark | `req1_ttft_s=0.0` | `the hold released on a poll, not on the audio mark: hold_s=0.251 s against a 0.25 s poll` |
| nothing cancelled | `_cancel_tts(reason="barge_in")` at 0.30 s | `something cancelled the reply on a tool turn: [{'event': 'speech_cancelled', ..., 'reason': 'barge_in', 'was_speaking': True, 'notified': True}]` |
| audible in == audible out | the same barge at 0.60 s | `sound was lost between the engine and the socket: the engine made 5187 audible samples ([5187]) and the socket was given 4713` |
| sound before the tool | `ttft_s=0.0` | `the tool ran 335 ms before the filler was audible at the socket (ttft 0.000 s)` |

Receipt, whole tree, clean, after every edit:
`uv run pytest -p no:randomly -m "not live and not slow"` →
**5886 passed, 12 skipped, 13 deselected, 1 xfailed in 264.64s** (2026-09-23
20:18Z). Baseline 5884 + section 5's two arms = 5886; skips, deselects and the
xfail unchanged. An earlier run of the same command read `1 failed, 5885
passed` on
`test_perception_mint_crops.py::test_the_crop_costs_the_tick_less_than_a_millisecond`,
the timing test the 2026-09-23 19:09Z handoff already records as flaky 2 of 5
on a loaded box; it passed 3 of 3 in isolation and passed in the clean run.

Nothing was restarted, nothing was sent to any engine, brain, TTS, the Pi or
gx10-2, and nothing is committed.
