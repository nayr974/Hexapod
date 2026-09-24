# Results 74: the clause silence trim's head hold, at the live state

Box: **gx10-1**. Raw under `bench/74/gx10-1/`. HEAD `46a72742`, working tree
otherwise clean. Written 2026-09-23 20:2xZ (`date -u`, this box).

Parts J to M added **2026-09-23 23:27:01Z** (`date -u`, this box) at HEAD
`9bad59b9`. Their source line numbers are at `9bad59b9`, where `tts.py` is
byte-identical to `46a72742` and `session.py` has moved by 15 lines above the
cited one (`git diff --stat 46a72742 9bad59b9 -- <the four files>`, this box).
Their measurements are the working session's, taken at the stamps each section
names; where a literal query is not carried here, the figure is attributed
rather than given a command it did not come from.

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

**Parts J to M follow Part H** and are the evening's other half: J the three
trim states and the regression at 18:05, **K the head trim's retraction** —
the section that matters most, and a retraction of my own change — L the
character ceiling's read (the brief's R.3) and the pick of 120, and M the
boundary table by terminal mark (the brief's R.2). Part H's arms read a state
the live brain left at 22:52:13Z; K says so in its own words.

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
under test asserts. (CORRECTION 2026-09-24, task 84: there is no such knob any
more. Task 84 removed the clause lookahead and `BRAIN_CLAUSE_LOOKAHEAD` with
it, on results 78 Part C's structural reading of the speech engine's lock; the
`la` column is the record of these arms as they ran on 2026-09-23 and there is
no `la=1` arm to take again. The arms' own numbers stand.) `ttft` is the continuation's time to first delta, at the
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

---

## Part J — the three trim states of 2026-09-23, and the regression I shipped at 18:05

The clause silence trim reached the live brain three times in five and a half
hours and was retracted in part twice more. Part H reads the state the evening
ended in and says nothing about how it got there; this is the sequence, because
the first of the three was a **latency regression of my own**.

| state live | commit | what was live |
|------------|--------|----------------|
| `18:05:18Z` | `21d6232a` | tail trimmed **by holding**, head off — **a regression** |
| `19:07:21Z` | `173c4b4e` | head hold ON, tail still by holding |
| `19:43:20Z` | `46a72742` | head ON, tail by **pause subtraction** |
| `22:52:13Z` | env only | head **OFF** again — the retraction, Part K |
| `23:15:26Z` | env only | first-clause ceiling **70 → 120**, Part L |

The state stamps are the working session's, taken as each state went live. The
three commits landed 20 to 30 s before their states — `18:04:51Z`, `19:06:52Z`,
`19:43:03Z` (`git log --format='%H %cI %s' -1 <sha>`, this box, 2026-09-23T23:27:01Z) — and
the difference is the restart that published each one.

**The 18:05 state was a regression I shipped.** `_roll_tail` held a **rolling**
440 ms window: to know whether the last 440 ms of what it had was silence, it
kept the last 440 ms of *everything*, so every byte of the clause left the
gateway 440 ms of audio late — speech included. A trim whose whole purpose is
to take silence away was adding delay to sound.

Measured on the harness at the next state (`173c4b4e`, "the tail trim's own
cost, measured"; the figures are the working session's, taken at that stamp):
first **audible** byte at **0.456 s** with the trim off against **0.714 s**
with it on — **258 ms of added latency**. My own arithmetic had said 295 ms,
which is that same 440 ms window through the same conversion H.1 uses (440 ms
of audio at 1.4925x); the measurement landed 37 ms under the prediction, and
the sign was never in question. The arithmetic was not what was wrong with the
change — the design was.

Fixed at `46a72742`: the tail is not held for, it is **subtracted from the
pause**. `flush()` measures the trailing silent run over bytes the socket
**already has** and appends `max(0, pause_ms − tail_ms)`, so knowing the tail
costs nothing, because it is known after the fact rather than waited for. H.1
is the same change read from the test file; Part M's `applied` column is this
arithmetic on tonight's clauses.

---

## Part K — the head trim is OFF again: it was cutting into the first word

**This is a retraction of my own change**, and after Part A it is the most
important thing in this file. The head hold went live at 19:07:21Z, and it was
wrong for the clauses Ryan's robot actually speaks.

**The report that opened it was his ear.** Ryan reported *"a lot of small gaps
in the audio playback"*, and that words sounded clipped.

Measured over the 27 clauses spoken since 19:07Z (the working session's
figures, taken at the retraction):

```
head_trim_ms                p50  610      p90 1010      MAX 1100 ms
the engine's real heads     450-900,  median 490,  MAX 990 ms   (gx10-2, from stored PCM)

4 of 27 trims EXCEEDED 990 ms — longer than the longest head silence that exists
12 of 27 onsets landed within 5 dB of the -50 dBFS floor (min -49.0, p50 -44.3)
```

**THE TWO FIGURES IN THE BLOCK ABOVE DO NOT STAND ALONE — carried here
2026-09-24 (protocol audit), because the retraction below is four paragraphs
away and these numbers have been read without it.** "4 of 27 trims EXCEEDED
990 ms" and "12 of 27 onsets within 5 dB of the floor" are **WITHDRAWN AS
REASONING** by the correction at the end of this section: the 990 ms ceiling
they are compared against is results 72 §B.7b's, measured on task 78's
**STAND-IN** at `127.0.0.1:8014` and **not on the engine the robot speaks
with**, and 12 of 27 (44 %) is not a property of the trimmed clauses at all —
with the head hold OFF the same detector fires within 5 dB on 49 of 119
(41 %). **The retraction of the head trim stands on Ryan's ear and on nothing
in this block.**

Both figures were **re-derived from the store on 2026-09-24 06:4xZ and both
hold as measurements** — see §N.2 for the query. What does not hold is the
inference drawn from them.

The engine's own head figures are gx10-2's, measured from stored PCM, and they
are cited from `docs/results/72-tts-service-gap.md` §B.7b (`:448`, "the head is
constant, not proportional"), with §B.7 (`:410`), §B.7c (`:486`), §B.7d (`:513`)
and "What B.7–B.7d bound for a head trim" (`:544`) beside it.

**A correction to this paragraph, 2026-09-23 23:5xZ.** When it was first
written it said the figures had no home in a results file: the brief attributed
them to "results 72 B.7" (`docs/tasks/74-text-stall.md:79-82`), this box's copy
of results 72 carried no section by that name, and the debt was recorded as
owed. gx10-2 wrote B.7 to B.7d into results 72 as sections in `9258ef77`, about
an hour after the debt was recorded and before this file was pushed; the raw
rows remain under `bench/72/gx10-2/` as `B7b-*`, not `B7-*`. The sentence is
corrected rather than deleted because the gap was real when it was found —
figures the head trim was built and retracted against had lived only in bench
files and in messages, which is the same fault as the morning's unreproducible
base rate one box over.

Two faults with one symptom:

* **A trim past the silence is a trim into the first word.** The longest head
  the engine produces is 990 ms and the median is 490; the median trim was 610
  and four trims were longer than the longest head that exists. What those
  trims took past the silence was the beginning of a word. That is the clipping
  Ryan heard, and it is not recoverable downstream — the bytes were never sent.
* **An onset detected barely above the floor is a late onset.** Twelve of the
  27 first-loud frames were within 5 dB of the `CLAUSE_TRIM_LEVEL_DBFS` floor
  (−50 dBFS), the quietest at −49.0. A soft start ramps up through the floor,
  so the frame the detector calls the onset is not where the word begins, and
  the trim's 40 ms of pre-roll does not cover a ramp that began below the floor
  before it. The threshold and the pre-roll were chosen against a synthetic
  clause shape, not against his.

> **CORRECTION, 2026-09-24 (task 80's live-record read,
> `bench/80/gx10-1/live-trim-record.md`). BOTH BULLETS ABOVE ARE WITHDRAWN AS
> REASONING. The retraction stands on Ryan's ear alone.**
>
> The two bullets are left in place because they are what was argued at the
> time, and a rewrite would hide that the feature was retracted for reasons
> that did not hold. What the live record says:
>
> * **`head_trim_ms` is the onset position, and the trim cut exactly where it
>   said it cut** — `onset(−50 dBFS) − 40 ms`, confirmed byte-exact
>   (`r1aea5c68d71a#1` recorded 1,100 ms with a first delivered chunk of 8,640
>   bytes; 1,100 ms = 52,800 B = 30,720 + 22,080 and 30,720 − 22,080 = 8,640)
>   and invariant across five different chunkings. Four candidate mechanisms
>   for it being something else — chunk-grid accounting, the first-clause
>   hold's release point, accumulation across chunks, a path where the detector
>   never ran — were each refuted in the source and, for the first, empirically
>   (the first chunk after the cut is a partial on 27 of 27). **So the trim
>   cannot have cut audio that a 10 ms frame read above −50 dBFS**, and "four
>   trims longer than the longest head that exists" compares a live measurement
>   against an off-path one: the 990 ms ceiling is results 72 §B.7b's, measured
>   on task 78's STAND-IN at `127.0.0.1:8014`, not on the engine the robot
>   speaks with. The arithmetic was right and the inference carried no verdict.
> * **Near-floor firing is what this detector does on this engine always, and
>   it is the CONSERVATIVE case.** With the head hold OFF the onset is still
>   measured (only its position is discarded), which makes every clause since
>   the retraction a free control: **49 of 119 (41 %) within 5 dB of the floor,
>   against 12 of 27 (44 %) while it was on.** The second bullet's figure is
>   not a property of the trimmed clauses. And its direction is backwards: a
>   leading segment at −42/−48 dBFS is CAUGHT and kept, while one at −52/−56 is
>   skipped and cut, so the danger sign is a HIGH `onset_level_db`, not a low
>   one.
> * **A third claim in this section's vicinity is also wrong**:
>   `head_trim_bounded` does not mean the bound did the cutting. On that path
>   `_release_head(0)` (`tts.py:1327`) cuts **nothing** — bytes out equal bytes
>   in. **No cut-limiting bound exists in the code**; `CLAUSE_TRIM_HEAD_MAX_MS
>   = 1200` bounds the SCAN, whose live ceiling is about 1,230 ms at the
>   engine's 640 ms deliveries and is **unbounded** when a clause arrives in a
>   single delivery.
>
> **What is NOT withdrawn: Ryan reported clipped words, and that report is
> unexplained.** It is a separate observation from the three figures above and
> it is why the knob is still off. The two are deliberately not merged. The
> instrument that could settle it does not exist yet: a cut that removed 1,100
> ms of true silence and one that removed 800 ms of silence plus a 300 ms
> fricative at −55 dBFS produce identical rows today. Task 80 step 1 adds the
> two fields that separate them (`head_max_db`, the loudest 10 ms frame among
> the bytes actually dropped, which `_scan_head` already computes and discards;
> and `onset_ms`, recorded whether or not the hold is on, so a live population
> can be gathered with the knob off and nothing cut).

**Turned off at 22:52:13Z** (env only). **Ryan then reported "my last few turns
have been good with no gaps" — his ear is the confirmation**, the same
instrument that found it, and the only one in this whole file that was
measuring what a listener hears.

**What the retraction costs.** The ~390 to 990 ms of first-audio gain the head
hold was buying is given back, and it stays given back until the design is
re-derived — threshold, pre-roll and an upper bound on the trim — on clauses
shaped like the ones he gets. That is **task 80**, and it is not this file's to
settle. Part H's arms stand as a reading of the state at the time they were
taken, and the live brain is no longer in that state: `BRAIN_CLAUSE_TRIM_HEAD`
is 0 from 22:52:13Z.

**CAVEAT CARRIED WITH THE FIGURE, 2026-09-24 (protocol audit).** The "~390 to
990 ms" is the head-trim distribution of the **27 clauses of this one window**
(p50 610, p90 1010, max 1100 ms, re-derived today — §N.2), read as first-audio
gain. It is **not** a measured first-audio saving: no arm measured what the
listener's first sound cost with the hold off on those clauses, and the
correction above withdraws the 990 ms comparison it is anchored on as a
**stand-in's** figure rather than this engine's. Read it as the size of what
was given back to the nearest few hundred milliseconds, not as a benchmark.

### K.1 — the apostrophe hypothesis, refuted from the cutter's source

The hypothesis on the table was that the cutter was breaking clauses on
apostrophes. It cannot: no apostrophe is in any mark set the cutter reads
(source at `9bad59b9`, `sed -n '133,134p;221p'
brain/src/brain/gateway_voice/tts.py`, this box, 2026-09-23T23:27:01Z):

```
tts.py:133   SENTENCE_MARKS      = ".!?…"
tts.py:134   CLAUSE_MARKS        = ",;:"
tts.py:221   FIRST_CLAUSE_MARKS  = CLAUSE_MARKS + "—–―"   (em, en, horizontal dash)
```

`FIRST_CLAUSE_MARKS` adds only the three dashes. And **zero of the six
boundaries in question ended in an apostrophe** (the working session's read of
the rows). Two of the six *looked* mid-word in the record and were
`text_truncated` rows — the recorded text stops at `CLAUSE_TEXT_MAX_CHARS`,
which is not where the clause stopped. That trap is measured in L.5.

---

## Part L — the ceiling read (brief R.3), and why 120

R.3 asked whether the first-clause character ceiling should be raised "once
long clauses are cheap". The read is that long clauses were already cheap, and
that the ceiling was firing on one clause 0 in five.

### L.1 — the length term is flat, and the speaker never starves

The working session's read over the ledger's clause rows (figures taken at the
stamp; the queries are the working session's):

```
clause-0 first byte vs length    n=1478   mean 784.6 ms   slope -0.37 ms/char   r = -0.0097
group means                      short (<30 ch)  786.8 | mid (30-55)  792.7 | long (>=56)  771.0 ms
```

A slope of −0.37 ms per character at r = −0.0097 is no relationship at all, and
the three group means differ by 22 ms across a spread of characters that more
than doubles. **A longer first clause does not cost first audio.** The first
byte is the engine's fixed per-clause cost and the length term is lost in it.

```
clause 0            1660 rows, forced 298 (18.0 %), of which MID-SENTENCE 182 (61 %)
forced rate         first ceiling (70)  298/1493 = 20.0 %  |  later ceiling (200)  29/2898 = 1.0 %
production rate     0.912x realtime over 5034 clauses
```

The two forced-rate denominators are the working session's two populations as
labelled (all clause-0 rows, and clause-0 rows with the first ceiling in
force); they are not the same population and are not reconciled here.

**One clause 0 in five was cut by the ceiling, and three in five of those cuts
landed mid-sentence.** That is what "the robot sounds like it stops mid-thought"
was. And the speaker cannot starve behind a longer clause 0: production runs at
**0.912x realtime** over 5034 clauses, so the gateway produces audio faster
than it is spoken and a clause 0 that takes longer to cut is spent out of a
lead, not out of the listener's silence.

### L.2 — the live window was [37, 70], 33 characters wide

`FIRST_CUT_MIN_CHARS = 0` in source (`tts.py:217`), which reads as "no floor".
It was not 0 live. `BRAIN_FIRST_CLAUSE_MIN_S=2.0` is converted to **37 spoken
characters** by `Pacing.first_clause_min_chars` (`pacing.py:545`, whose own
docstring does the arithmetic: `(2000 − (697.80 − 913.9)) / 60.146 = 36.85`,
rounded up), and that floor is `max()`-ed against the session's own on the path
`session.py:1236` → `pacing.py:633` (`return max(session_min_chars,
self.first_clause_min_chars)`). Line numbers at `9bad59b9`.

So the cutter's live search window for clause 0 was **[37, 70] — 33 characters
wide**, not [0, 70]. A sentence mark had to fall inside 33 characters or the
ceiling fired, which is why a 20 % forced rate was possible at all. **None of
that interaction is visible from `tts.py`**, where both constants read 0 and 70.

**The general form, which outlives this ceiling: a constant's live value is the
one after every knob that touches it, not the one in the file.** It is the
running-process rule (`CLAUSE_TRIM_HEAD`, 19:5xZ, same night) with the env
variable one call further away — here the env variable does not even name the
constant it moves.

### L.3 — Ryan picked 120, and 120 is not a round number

Set as `BRAIN_VOICE_TTS_FIRST_CUT_CHARS=120` at 23:15:26Z, env only: the knob
was already plumbed (`config.py:212`, `get("BRAIN_VOICE_TTS_FIRST_CUT_CHARS",
tts.FIRST_CUT_MAX_CHARS)`), and the 70 it defaults to is only a default
(`tts.py:155`). No code changed.

* **What it buys:** ~92 % of the sentences the ceiling had been splitting now
  fit under it (the working session's read of the same rows as L.1).
* **What it costs:** ~**125 ms** of mean first audio on the ~1 reply in 6 where
  it still fires — 6.46 ms/char × ~19 extra characters. Against L.1's flat
  slope this is the cutter waiting for more text, not the engine charging for
  it, and against 0.912x realtime it is spent out of the lead.
* **Why exactly 120:** it is `CLAUSE_TEXT_MAX_CHARS` (`tts.py:603`), the bound
  on the `text` the ledger records (`tts.py:559-560`). Above 120, clause 0
  becomes `text_truncated`-able, and the invariant stated in that constant's own
  docstring — "120 characters is over the first cut's own ceiling (70), so
  clause 0 ... is always whole" (`tts.py:598-603`) — retires **silently**, with
  every downstream reader of clause-0 text quietly becoming a reader of a
  prefix. 120 is the largest ceiling that keeps that sentence true. A ceiling
  of 150 would have bought a few more sentences and paid for them in L.5's
  currency.
* **`LATER_CUT_MAX_CHARS` 200 is untouched** (`tts.py:156`): it fires on 1.0 %
  of later clauses, and when it fires `_forced` finds a comma.

### L.4 — a false premise in my own brief, corrected

I asked whether the ceiling should "prefer the nearest earlier word boundary".
**It already does, and has.** `_forced` (`tts.py:1900-1943`) takes the last
`,;:` in the window that is followed by whitespace and not inside brackets, and
failing that the last space; both exits end the cut on a whole word by
construction. `safe_release` (`tts.py:1426`) holds a trailing partial word
besides.

The defect is a different thing wearing the same description: the cut lands
**mid-sentence at a clean word boundary**. The words are whole and the thought
is not, which is what a listener hears and what no word-boundary rule can fix.
A question built on a premise the source refutes cannot be answered by a
measurement — the answer would have been "yes, and it changes nothing".

### L.5 — the truncation trap, measured rather than argued

The same `CLAUSE_TEXT_MAX_CHARS` bound is a trap for anyone reading the last
character of a recorded clause to decide how it ended. Measured on tonight's 87
clause rows (the working session's read):

```
text[-1] reader       reports 19 'none'
recorded terminal_mark         3 'none'
                               ^ a 6.3x OVERCOUNT of exactly the class the read is about
every one of the 16 errors is a truncated row; on untruncated rows the two agree 71/71
```

The arithmetic closes: 19 − 3 = 16, which is exactly tonight's truncated count,
and 87 − 16 = 71, exactly the rows on which the two readings agree. The reader
is not noisy; it is wrong on precisely the rows whose text was cut and right on
every other one.

```
truncated clause rows    all history   376 of 6,765  (5.6 %)
                         tonight         16 of 87    (18.4 %)
```

**This is the fault that produced the unearned-pause finding retracted this
morning**, now with a number on it. A reader that is right 71 times out of 71
on the rows it can see and silently wrong on 5.6 % of history is the shape that
reaches a results file: the error rate is low enough to look like noise and
concentrated enough to invent a class. The terminal mark is recorded on the row
(Part M); it is never re-derived from the text.

---

## Part M — the boundary table by terminal mark (brief R.2), tonight

All 87 clauses of tonight's driven sockets, grouped by the **recorded**
`terminal_mark` (the working session's read, taken at the stamp). `chars` is
min/mean/max of the full character count, `audio` the mean audio seconds,
`pause` the nominal `pause_ms` for the class, `applied` the mean pause actually
appended after Part J's tail subtraction, `tail` the mean measured trailing
silence, and `truncated` the count of `text_truncated` rows.

| terminal mark | n | chars min/mean/max | audio | pause | applied | tail | truncated |
|---------------|---|--------------------|-------|-------|---------|------|-----------|
| sentence | 72 | 5 / 68.2 / 178 | 4.53 s | 200 ms | 44.6 ms | 187.6 ms | 14 |
| clause   | 12 | 6 / 64.0 / 189 | 4.40 s |   0 ms |  0.0 ms | 138.0 ms |  2 |
| none     |  3 | 60 / 62.3 / 64 | 5.01 s |   0 ms |  0.0 ms |  73.3 ms |  0 |

Three things the table settles:

* **The pause subtraction is working and is not merely 200 − 187.6.** The mean
  applied pause on sentence ends is 44.6 ms where the means alone would predict
  12.4, because the subtraction is `max(0, pause − tail)` clamped **per
  clause**: clauses whose tail exceeds 200 ms contribute 0 rather than a
  negative, so the mean of the clamped quantity sits above the clamp of the
  means. Reading 44.6 against 12.4 as a discrepancy would be reading Jensen's
  inequality as a fault.
* **`none` is three rows, not nineteen.** L.5's reader would have called 19 of
  these 87 clauses unterminated — 16 truncated rows wearing a `none` that the
  recording never claimed. The real mid-sentence population tonight is three
  clauses, and none of the three was truncated.
* **14 + 2 + 0 = 16**, tonight's truncated count from L.5, and it sits almost
  entirely in the sentence class — the longest clauses are the ones the 120-char
  record bound cuts.

---

## Part N — AUDIT ADDENDUM, 2026-09-24: the queries carried, and the open list

**Added 2026-09-24 06:4x–07:0xZ** (`date -u`, gx10-1), by a protocol audit
against CLAUDE.md's handoff section. **Nothing above this line was rewritten
and nothing was deleted**; where a figure could be rebuilt it is rebuilt here
with its query, and where it could not, that is recorded rather than invented.

The store was opened **read-only**
(`file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro`, `uri=True`) while
the brain served on pid 3998410. Nothing was restarted, no knob was read or
set, no engine, TTS, STT, Pi or gx10-2 was touched. **No clause text was
selected**: the reader below names the clause fields it wants and never
`SELECT json`, because `tts_trace` clause records carry a `text` key with up to
`CLAUSE_TEXT_MAX_CHARS` of what the robot said.

### N.1 The reader

Every figure in N.2 comes from one query shape, run with different bounds:

```sql
SELECT l.ts,
       json_extract(l.json,'$.driven')             AS driven,
       json_extract(je.value,'$.index')            AS idx,
       json_extract(je.value,'$.head_trim_ms')     AS head_trim_ms,
       json_extract(je.value,'$.onset_level_db')   AS onset_level_db,
       json_extract(je.value,'$.terminal_mark')    AS terminal_mark,
       json_extract(je.value,'$.text_truncated')   AS text_truncated,
       json_extract(je.value,'$.chars')            AS chars,
       json_extract(je.value,'$.audio_seconds')    AS audio_seconds,
       json_extract(je.value,'$.pause_ms')         AS pause_ms,
       json_extract(je.value,'$.pause_applied_ms') AS pause_applied_ms,
       json_extract(je.value,'$.tail_ms')          AS tail_ms,
       json_extract(je.value,'$.emit_reason')      AS emit_reason
  FROM ledger l, json_each(json_extract(l.json,'$.clauses')) je
 WHERE l.source='gateway'
   AND json_extract(l.json,'$.event')='tts_trace'
   AND l.ts >= :lo AND l.ts < :hi
```

**Bounds carry no trailing `Z`.** `ledger.ts` is ISO **TEXT** and `'.'` sorts
below `'Z'`, so `ts >= '2026-09-23T19:07:21Z'` silently drops every row in its
own boundary second. Every windowed count below was checked against its
all-time control in the same call.

### N.2 Re-derived — what HOLDS

| § | figure as published 2026-09-23 | re-read 2026-09-24 | bounds |
|---|---|---|---|
| K | the window's clause count | **27** | `driven`, `19:07:21 .. 22:52:13` |
| K | `head_trim_ms` p50 **610** / MAX **1100 ms** | **610 / 1100** (p90 1000 against the published 1010 — a percentile-rule difference on n = 27, not a data difference) | same |
| K | **4 of 27** trims exceeded 990 ms | **4 of 27** | same |
| K | **12 of 27** onsets within 5 dB of −50 dBFS, min **−49.0**, p50 **−44.3** | **12 of 27, −49.0, −44.3** | same |
| M | the table's population, "all 87 clauses of tonight's driven sockets" | **87** | `driven`, `terminal_mark IS NOT NULL`, `substr(ts,1,10)='2026-09-23'` — see N.3 |
| M | sentence **72** \| 5 / 68.2 / 178 \| 4.53 s \| 200 ms \| **44.6 ms** \| 187.6 ms \| 14 truncated | **identical, every cell** | same |
| M | clause **12** \| 6 / 64.0 / 189 \| 4.40 s \| 0 \| 0.0 \| 138.0 \| 2 | **identical** | same |
| M | none **3** \| 60 / 62.3 / 64 \| 5.01 s \| 0 \| 0.0 \| 73.3 \| 0 | **identical** | same |
| L.5 | truncated clause rows, all history **376 of 6,765 (5.6 %)** | **376 of 6,765** with the cutoff `ts < '2026-09-24T00:00:00'`; **395 of 6,886 (5.7 %)** all-time today | all sockets |
| L.5 | tonight **16 of 87 (18.4 %)** | **16 of 87** | as M |
| L.1 | forced clause 0 = **298**; first ceiling **298/1493 = 20.0 %**; later ceiling **29/2898 = 1.0 %** | **298 / 1493 / 29 / 2898 — all four exact** with `emit_reason IS NOT NULL` and the cutoff `ts < '2026-09-23T23:27:01'` | all sockets |

**Part M's table is reproduced cell for cell**, which is what makes its three
conclusions — the per-clause clamp, `none` being three rows and not nineteen,
and 14 + 2 + 0 = 16 — checkable by anyone with the store.

### N.3 Part M's population has a PREDICATE, and it is not a clock

Part M says "tonight's driven sockets" and a reader has to guess the window. It
is not a window. On 2026-09-23 there are **344** driven clause records, and
**257** of them carry `terminal_mark: null` because the field had not shipped
yet. 344 − 257 = **87**. The population is *"driven clause records of
2026-09-23 that carry a recorded `terminal_mark`"* — a predicate, not an hour —
and it is exact. (A clock bound reaches it too, `18:00:00 .. 23:27:01`, but
only by accident of when the field landed.)

### N.4 Figures with NO reproducible command

Recorded as owed, dated, **not invented and not dropped** — the precedent
results 75 set today for a 400-shift permutation null.

| § | figure | what was tried, and why it failed |
|---|---|---|
| L.1 | `clause-0 first byte vs length  n=1478  mean 784.6 ms  slope −0.37 ms/char  r = −0.0097`, and the three group means 786.8 / 792.7 / 771.0 | **the population cannot be rebuilt.** Two candidate predicates were run at the file's own 23:27:01Z cutoff: clause-0 rows carrying both `chars` and `t_first_chunk_ms` gives **n = 1,742**; adding `emit_reason IS NOT NULL` gives **n = 1,316**. Neither is 1,478, and neither reproduces 784.6 or −0.37. **The finding survives both** — slope ≈ 0, \|r\| < 0.01, group means inside 30 ms on a character spread that more than doubles — so "a longer first clause does not cost first audio" holds on two populations while its numbers hold on none |
| L.1 | `clause 0  1660 rows, forced 298 (18.0 %)` | **1,660 is not reachable.** At the 23:27:01Z cutoff there are **1,939** clause-0 records and **1,824** driven ones; the 298 and the 1,493 of the very next line both reproduce exactly. The file already flags these two denominators as unreconciled; this is the measurement of the gap. **18.0 % rests on the unreachable one and 20.0 % on the exact one** |
| L.1 | `MID-SENTENCE 182 (61 %)` of the 298 forced cuts | needs `terminal_mark`, which exists on **208** clause records in the whole store (87 of them tonight's). It cannot have been read off the ledger for a 298-row population and no other source is named |
| L.1 | `production rate 0.912x realtime over 5034 clauses` | not reachable: the traces to 23:27:01Z sum to **6,765** clauses and an aggregate `produce_ms / audio_seconds` of **0.8926**. Neither the rate nor the denominator reproduces, and the file names no script |
| L.3 | "~92 % of the sentences the ceiling had been splitting now fit under 120" and the "~125 ms" cost | "the working session's read of the same rows as L.1", no command, no stamp |
| L.5 | `text[-1] reader reports 19 'none'` against the recorded `terminal_mark`'s 3 | reproducible **only by reading the recorded clause text**, which this audit does not do and which CLAUDE.md's privacy rule keeps out of a results file. The arithmetic is checkable and closes: 19 − 3 = 16 = tonight's truncated count (**re-derived, exact**), and 87 − 16 = 71 |
| H.1–H.6 | every arm figure, the audibility ledger, the cancel sweep | these are **harness** measurements, not store reads. `bench/74/gx10-1/arms.py`, `cancel_sweep.py` and `waiter_probe.py` are named and committed; re-running them was **out of scope for this audit**, because `tests/rules/test_tool_turn_lookahead.py` and `session.py` are held by another agent (task 91) |
| J | first audible byte `0.456 s` trim-off against `0.714 s` trim-on, "258 ms of added latency" | "the figures are the working session's, taken at that stamp" at `173c4b4e`; no command, and the state no longer exists to re-take |
| K | "the engine's real heads 450-900, median 490, MAX 990 ms" | results 72 §B.7b's, **gx10-2's**, and the correction in Part K already records that it is task 78's **stand-in** and not this engine. Not this box's to re-derive |

### N.5 OPEN / UNTESTED — gathered, not invented

This file had no such list; its owed items sat inline. Each line below names
where it came from and **adds nothing**.

1. **The brief's Parts B and C are not run and should not be run as written.**
   Their population is misnamed — the class is GATEWAY SEND-BLOCKED, not TEXT
   STALL. *(Part A, `:40-42`.)*
2. **Ryan's report of clipped words is UNEXPLAINED and is not withdrawn.** The
   three figures that were argued against it are; his ear is not. *(Part K's
   2026-09-24 correction, `:457-461`.)*
3. **The instrument that could settle it does not exist yet.** A cut that
   removed 1,100 ms of true silence and one that removed 800 ms of silence
   plus a 300 ms fricative at −55 dBFS produce identical rows today. Task 80
   step 1 adds `head_max_db` and `onset_ms`. *(Same correction, `:462-467`.)*
   **Re-read by this audit, 2026-09-24 06:5xZ: step 1 HAS landed, and the
   population it exists to gather has 48 rows so far.** Both keys appear on the
   clause record from **2026-09-24T02:42:59.579Z**, on **48** clause records to
   06:00Z (`json_each` over `$.clauses`, key name only):

       onset_ms      key on 48 rows, a VALUE on 48
       head_max_db   key on 48 rows, a VALUE on  0

   `head_max_db` being null on every row it appears on is what the field's own
   definition predicts with `BRAIN_CLAUSE_TRIM_HEAD=0` — it is the loudest
   frame **among the bytes actually dropped**, and with the hold off nothing is
   dropped. **That reading is not tested here**, and "48 rows" is a count, never
   a population: nothing has been gathered on them yet. The item stays open.
4. **The head trim's design is not re-derived.** Threshold, pre-roll and an
   upper bound on the trim have to be chosen against clauses shaped like the
   ones Ryan gets, and until then the ~390–990 ms is given back. That is
   **task 80**, not this file. *(Part K, `:473-479`.)*
5. **L.1's two forced-rate denominators are not reconciled**, and N.4 now
   measures the gap: 298/1493 = 20.0 % rebuilds exactly and 298/1660 = 18.0 %
   does not rebuild at all. *(L.1, `:538-540`.)*
6. **`LATER_CUT_MAX_CHARS = 200` is untouched and unmeasured since.** It fires
   on 1.0 % of later clauses and `_forced` finds a comma when it does; no arm
   tested moving it. *(L.3, `:592-593`.)*
7. **`BRAIN_CLAUSE_LOOKAHEAD` no longer exists.** Task 84 removed the knob, so
   there is **no `la=1` arm to take again** and H.2's `la` column is a record
   of a state, not a reproducible arm. *(H.2's 2026-09-24 correction,
   `:133-137`.)*
