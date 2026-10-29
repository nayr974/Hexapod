# 297 results: a phantom "Thank you" at the head of his replies since Granite

Serves `docs/architecture/personality.md` section 2.5 (Hearing).
Step 1 was a READ and moved no row; **that header field is WITHDRAWN by step 2**
(gx10-2, 2026-10-29, section 7), which moves 2.5's second-pass row, so the
exemption no longer holds and the audit's `Dated` line carries the same day.

Box: gx10-1, step 1. Author: gx10-1's subagent for brief 297, 2026-10-29.
Every figure is **measured here** from
`sqlite3 'file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro'`, on
gx10-1's clock (`Etc/UTC`). The STT key was never read, printed or matched in
this task: nothing here dialled the second pass, the STT or the TTS -- gx10-2
owns those services and this is a read of our own rows. Citations into
`brain/` are by SYMBOL and carry no line number (gx10-2 edits this layer for
step 2). The texts quoted are his and the robot's, which decision 107 permits.

## 0. The answer in one line

**The clip handed to the second pass is not the utterance -- it is every mic
frame since the PREVIOUS final, capped at 60 s** -- so when a long gap precedes
his sentence, Granite is given up to 60 s of leading non-speech and writes the
most common opening of its training data in front of his words.
**20 of 22** second-pass turns whose row says the clip hit that cap carry a
phantom "thank you"; **7 of 314** that did not. The Parakeet control over the
72 h before the swap: **0 of 35** truncated and **0 of 342** not -- the
truncation happened there too, the phantom did not, so the cap is the OCCASION
and Granite is the AUTHOR.

## 1. The mechanism, read at the writer

`brain/src/brain/gateway_voice/second_pass.py`'s `UtteranceBuffer` accumulates
every frame handed to `add` and is emptied only by `take`. In
`brain/src/brain/gateway_voice/session.py` the mic-frame handler calls
`self._second_pass_audio.add(data)` and then `self.stt.push(data)` -- the
buffer and the streaming model receive **identical bytes** -- and `take` is
called in exactly one place, `_maybe_second_pass`, reached only from
`_emit_final`.

**`UtteranceBuffer.reset()` HAS NO PRODUCTION CALLER.** The census is the whole
tracked tree:

```
$ grep -rn "_second_pass_audio" --include=*.py brain/src/brain/ | wc -l
5
```

Five lines, all in `brain/src/brain/gateway_voice/session.py`, re-resolved
against the worktree at origin/main `be4d88bd` as this was written. Line
numbers are deliberately omitted (gx10-2 is editing this file for step 2); the
five are, by symbol: the construction in `VoiceSession.__init__`; the `add`
inside the mic-frame handler; and in `_maybe_second_pass` the `take`, the read
of `truncated` and the clearing of `truncated`. **No line calls `reset`.**

Four call sites, one construction, one `add`, one `take`, no `reset`. So:

* a commit that produced **no final** does not clear the buffer. The
  `turn_marks` rows with `reason: audio_end` are exactly those (the robot's own
  reply-end bookkeeping): the row at 2026-10-29T03:50:54.936Z reads
  `transcript_chars: 0` with `stt_source` **absent**, which is the
  `_emit_final`-never-ran case `gateway_voice/marks.py` documents.
* the clip is therefore **the mic audio between two FINALS**, not the
  utterance, and the only bound on it is `MAX_BUFFER_S = 60.0`, past which
  `add` drops the oldest chunks and sets `truncated`.

**`second_pass_truncated` on the `turn_marks` row is the writer's own word for
"this clip was 60 s long and the head was being dropped".** It is the
instrument used throughout below, in preference to my derived clip length.

## 2. The count, with its denominator, and the control beside it

The population: `turn_marks` rows with `stt_source='second_pass'` that can be
read for a head at all -- a `turn_cut` row carrying the streaming `partial`
(joined by `turn_cut.$.turn_marks_id` = the marks row's ledger id) AND a
`turns` row within 3 s after it carrying the final text, both non-empty.
`turn_marks` carries no text (counts only, by design), so the streaming text is
`turn_cut.$.partial` and the second pass's text is `turns.text`.

Both windows read in one call at **2026-10-29T04:16:07Z**, both closed.

| | GRANITE, since 285's restart | PARAKEET control, the 72 h before it |
|---|---|---|
| window | [2026-10-26T05:15:37Z, 2026-10-29T04:14:00Z) | [2026-10-23T05:15:37Z, 2026-10-26T05:15:37Z) |
| `turn_marks` rows, all | 497 | 725 |
| `stt_source='second_pass'` | 398 | 526 |
| `second_pass_model` on the row | `granite-speech-4.1-2b` 398 of 398 | **absent on 526 of 526** (the key is 285's) |
| **the population** | **336 of 398** | **377 of 526** |
| head ABSENT from the streaming head | 85 of 336 | 176 of 377 |
| of those, a STRICT PREPEND | 29 of 336 | 51 of 377 |
| of those, a head REWRITE | 56 of 336 | 125 of 377 |
| head AGREED (the within-window control) | 251 of 336 | 201 of 377 |
| **"thank you" in the final's head and NOWHERE in the streaming text** | **27 of 336** | **0 of 377** |

**The Parakeet control is PRESENT and it is not blind**: 526 second-pass rows,
377 readable pairs, and it finds 176 of 377 heads differing and 51 strict
prepends of its own (`'what'` x2, `'so'` x2, `'ready for our three forty
five'`, `'thats true wheres this email from though'`, ...). It is therefore a
control that CAN report the shape and reports **zero** of this phrase. The
engine is named on the row only in the Granite window, so the control window is
identified by the model key's ABSENCE, which 285 section 11.4 established
(`second_pass_model` present on 0 of 481 rows before the restart).

The prepended phrases in the Granite window, by count: `'thank you'` **10**,
`'thank you thank you'` 1, then eighteen singletons
(`'bfwatch tv 2021'`, `'loon'`, `'but'`, `'the'`, `'dont'`, `'then'`,
`'that was'`, `'on'`, `'its'`, `'sorry'`, `'i'`, `'thats'`, `'okay'`,
`'however what ive been here'`, `'and'`, `'this'`, `'or'`, `'thats okay'`).
The other 16 of the 27 thank-you rows are classed as REWRITES because the
streaming text survived nowhere in the final (e.g. turn 12104: "Um, now the
ones are at all. I don't know how to find the actual" became "thank you").

Of the 27, **20 are on the `overheard` channel and 7 on his `voice` channel**.
Channel is not a person: `overheard` carries room speech as well as his refused
replies, and the ones in section 4 are his by his own report.

## 3. What discriminates the 27: the clip hit the 60 s cap

The cross-tab, from the writer's own `second_pass_truncated` field, same two
windows, same populations, read in the same call as the table above:

| | phantom "thank you" | n |
|---|---|---|
| GRANITE, `second_pass_truncated=1` | **20** | **22** |
| GRANITE, `second_pass_truncated=0` | **7** | **314** |
| PARAKEET, `second_pass_truncated=1` | 0 | 35 |
| PARAKEET, `second_pass_truncated=0` | 0 | 342 |

**Both halves are needed and each has a real denominator.** Truncation alone
does not do it (0 of 35 on Parakeet); Granite alone does not do it (7 of 314
untruncated). A 60 s clip handed to Granite does it 20 times in 22.

My own derived clip length agrees and is given because it is continuous where
the flag is binary. Clip length = the difference in `mic.seconds` between this
row and the previous row that TOOK the buffer (same `socket_id` and
`mic.armed_ts`), capped at 60:

| class | n | clip_s min | med | max |
|---|---|---|---|---|
| thank-you heads | 27 | 14.08 | **60.00** | 60.00 |
| strict prepends | 29 | 1.66 | 10.37 | 60.00 |
| head rewrites | 56 | 1.34 | 7.74 | 60.00 |
| **head AGREED (control)** | **251** | **1.09** | **4.42** | **33.92** |

The 20 rows my derivation puts at exactly 60.00 s are the same 20 the row's own
`truncated` flag names, which is the cross-check: a derived figure agreeing with
the field the writer set.

## 4. The clip-head gap to the robot's last audible frame -- the hypothesis, TESTED

The brief's hypothesis is that the second pass is transcribing the robot's own
tail. Measured: clip start = the marks row's `ts` minus the clip length; the
robot's last audible frame = the most recent `body.speaker` row with
`end_reason='drained'` at or before it. A NEGATIVE gap means the clip began
while the robot was still speaking, so the robot's own audio is inside it.

* **thank-you heads: 9 of 27 NEGATIVE**, range -58.81 s to +3994.78 s.
* strict prepends: 5 of 29 negative. head rewrites: 6 of 56.
* head AGREED (control): 7 of 249 negative.

**So the hypothesis holds on 9 of 27 and is REFUTED as the general cause**: the
other 18 thank-you heads sat **+6.91 s to +3994.78 s** after the robot's last
audible frame -- some of them more than an hour -- and produced the identical
phantom. What covers all 27 is the clip's LENGTH (section 3), not the robot.
The robot's reply is one common way to fill 60 s of clip; a quiet room is
another, and the record holds both.

### 4.1 His own turn tonight, where the gap is negative

Turn **12157**, 2026-10-29T03:51:03.742Z, `source='overheard'` -- the same turn
brief 296 is about:

```
turn_cut   $.partial : "Can you give me more details on that"      (37 chars)
turns.text           : "thank you. can you give me more details on that"  (47)
turn_marks: stt_source second_pass, texts_differ true, second_pass_ms 274.6,
            second_pass_model granite-speech-4.1-2b,
            second_pass_truncated FALSE, mic.seconds 61.696
```

* previous take: the 03:50:19.785Z marks row, `mic.seconds` 17.984. Clip =
  **43.712 s** of mic audio (under the 60 s cap, which is why `truncated` is
  false), clip start **03:50:19.660Z**.
* the robot's last audible frame: `body.speaker` drained **03:50:57.080Z**
  (Pi `frame_ts` 03:50:56.976Z), `played_s` 31.872, so its speech ran
  03:50:25.104Z to 03:50:57.080Z.
* **clip-head gap to the robot's last audible frame: -37.42 s.** There is no
  audio BETWEEN the robot's last sound and the clip start: the clip started
  37.42 s BEFORE it. The head is 5.44 s of room, then the robot's entire
  31.87 s reply, then 4.34 s, then his 1.52 s of speech.
* nothing cleared the buffer in between: the only marks row between them is
  03:50:54.936Z, `reason: audio_end`, `stt_source` absent (section 1).

**And the streaming pass recognised nothing in those 31.87 s**: zero `turn_cut`
rows exist between 03:50:25Z and 03:51:00Z. Since the buffer and the STT get
identical bytes, whatever the mic carried while the robot spoke was not
recognisable speech to the streaming model -- leading NON-SPEECH, which is the
brief's other named shape, rather than an intelligible robot tail.

### 4.2 The clip head's energy profile is ABSENT, not flat

The brief asks for the clip's leading silence or energy profile "if a mark
records it". **No mark records it.** `turn_cut` carries `rms` and `prob`
arrays, but they are `frames: 48` at `frame_s: 0.032` -- **1.536 s** centred on
`commit_index: 31`, i.e. the commit, not the head -- and `pre_have_s` is
1.024 s. `clauses_played` is absent from the window entirely (0 rows carry the
key between 03:49Z and 03:53Z). No audio is stored. So the head's content is
reported **ABSENT**; its DURATION (section 3) and what overlapped it in wall
time (section 4) are what the store can answer.

## 5. What step 2 is owed by this reading

1. **(a) is the fix and it is bigger than the brief's phrasing.** The brief's
   (a) starts the clip at the streaming pass's first speech onset. That is
   right, and the reason is stronger than "the clip head holds the robot's
   tail": the clip is not the utterance at all, because nothing resets the
   buffer between finals. A `reset()` on the commit that produced no final, or
   a clip bounded at the onset the gateway already has, both cure all 27.
2. **The 60 s cap is the discriminator to test against**: 20 of 22 truncated
   clips produced the phantom. A fix is proved by driving a bench clip with a
   long non-speech head and asserting the head is gone, and the row should
   carry the clip's leading-silence seconds so the next reader does not have to
   derive it from `mic.seconds` deltas as section 3 did.
3. **(b), the head guard, is still worth having** for the 7 of 314
   untruncated cases, and the brief's "never a word list" is right: `'loon'`,
   `'bfwatch tv 2021'` and `'thats okay'` are the same defect as `'thank you'`.
4. **Do not expect the fix to remove every head difference**: 85 of 336 heads
   differ in the Granite window and 176 of 377 did under Parakeet. Most of
   that is ordinary disagreement between two recognisers. The subject is the
   27, and the measurement that closes step 3 is that count, not the 85.

## 6. Faults and deviations, mine, named

1. **I RAN THE CENSUS OVER A WINDOW THAT HAD NOT HAPPENED YET.** My first two
   passes ended at `2026-10-29T04:20:00Z` and were run at 04:1xZ, so the
   population grew between two scripts that were supposed to share it (377 and
   379 for the same window) and the paired counts did not reconcile. Every
   figure published here comes from one script over windows that had closed,
   read at 04:16:07Z with `date -u` in the same call. The disagreement is what
   caught it; a single run would have published a tidy wrong number.
2. **Two scripts, two definitions of "the population", one name.** The 379 and
   the 337 above were not the same predicate -- one dropped rows whose
   normalised word lists were empty and one did not -- and I nearly reported
   `27 of 379` and `29 of 337` side by side as if they shared a denominator.
   Merged into one population before anything was written.
3. **I assumed the clip was the committed utterance** because that is what
   `_maybe_second_pass`'s docstring calls it ("re-read the committed
   utterance") and what `UtteranceBuffer`'s own docstring says ("the committed
   utterance's audio"). The prose is wrong about the code: with no `reset`
   caller the buffer spans finals. Found by greping for the WRITER's callers
   rather than trusting the comment.
4. **`word_start_s` is not the clip's clock, and I read it as one.** Its values
   run to 1675.84 s, past `MAX_BUFFER_S` of 60, so it is the STT stream's own
   clock and cannot be the clip offset; the 41.76 s on turn 12157 agreeing with
   my 43.712 s clip was a coincidence of two clocks that restart on the same
   event. The clip length in section 3 is derived from `mic.seconds` instead,
   and cross-checked against the `truncated` flag.
5. **`pcm_bytes` on `turn_marks` is the robot's TTS audio, not the clip.** The
   row for 12157 reads `pcm_bytes: 0` and the `audio_end` row beside it reads
   1,145,280 -- which at 24 kHz is 23.86 s, matching that reply's `spoken_ms`
   of 23860. I had briefly read the 0 as "the second pass got no audio".

## 7. Step 2, gx10-2: the clip starts at the speech onset (route a)

Box: gx10-2, step 2, by gx10-2's subagent for brief 297, 2026-10-29; UTC stamps are `date -u` in the call that produced them. Serves `docs/architecture/personality.md` section 2.5 and **MOVES its second-pass audit row**, IN THE TREE and NOT YET LIVE (gx10-1 publishes at step 3). That row's "the engine swap is in the tree and NOT LIVE" clause is CORRECTED to LIVE from gx10-1's 2026-10-26T05:15:37Z restart, on section 2's own census of 398 of 398 rows naming `granite-speech-4.1-2b`: stale, not wrong when written.

**THE FIX.** `UtteranceBuffer.mark_onset` is called from the VAD's `speech_start` in `VoiceSession`'s mic-frame handler and drops everything in front of it bar `ONSET_PRE_ROLL_S` = 0.5 s -- five times Silero's 0.10 s open latency, so the trim reaches back past the syllable the VAD opened on. Only the FIRST onset after a final counts, which is `turn_end.TurnEndpointer._speech_start_at`'s own semantics; `take` clears the mark. **Section 1's other half needed no code**: `take` already emptied the buffer at every final, unconditionally, before the flag is read, so the clip was bounded on the RIGHT all along and only the left was missing. With no VAD nothing marks and the whole buffer goes as before -- the fail-open contract is unchanged. The row gains `second_pass_clip_s` and `second_pass_lead_s`, which section 5.2 asked for by name, and `second_pass_truncated` is cleared at the mark: audio the cap dropped BEFORE the onset was never part of the utterance, which is what that field's own comment says it reports.

## 8. The fixture measurement: 14 of 14 cured, 0 of 35 left

`bench/297/gx10-2/b1_onset.py`, run 2026-10-29T11:07:35Z against this box's own `stt-granite.service` (fp8, `192.168.88.3:18806`; unkeyed 401 then keyed 200 asserted before the first clip, the key read by a non-executing parser and never printed). 50 fixtures: results 103's ten B4 clips, each inside five inter-final spans -- none, 43.7 s of quiet room (section 4.1's own span), 62 s of it (the capped class), and the robot's own reply at -20 dB and at -50 dB (section 4's negative-gap half, above and below this VAD's floor, measured here between -40 and -45 dB). Both arms are the SHIPPED buffer and both take at every final, the final being `turn_end.complete` CALLED and not retyped; they differ in the one `mark_onset` call and their order alternates fixture by fixture. Per-fixture rows, transcripts, onsets and clip lengths: `bench/297/gx10-2/out/b1-onset.json` (sha256 in `~/bench-archive/297/`).

| arm | readable AND anchored | unreadable | read, no anchor | phantom head | "thank you" |
|---|---|---|---|---|---|
| PRE, no mark (the pre-fix call graph) | 31 of 50 | 6 | 13 | **14 of 31** | 8 |
| POST, route (a) | 35 of 50 | 6 | 9 | **0 of 35** | 0 |

**THE ZERO CARRIES ITS POSITIVE CONTROL INSIDE THE RUN**, which is the property section 2's Parakeet control has and a blind control would not: a clip counts only where the checker could see words (a non-empty transcript AND the clip's own reference first word inside it). The paired population is the 14 PRE phantoms, each with its POST twin in the same run -- **14 cured, 0 surviving, 0 lost to an unreadable POST clip**. The 19 excluded fixtures are excluded in BOTH arms and named in the JSON, never counted as "no phantom": that and "a clip the checker could not read" are different states. A phantom is leading text the clip's own sentence does not contain, never a word list -- the -50 dB spans' PRE heads are the ROBOT's words rather than "thank you", and route (a) removes those too.

**WHY (b) IS NOT IN THIS LANDING, AND WHAT THAT DOES NOT SETTLE.** The brief adds the head guard only if (a) leaves phantoms in the fixture set; it left none, so it is not here. THE POWER LINE: this set says nothing about section 3's other class, the 7 of 314 UNTRUNCATED. At that 2.2 % rate the seven no-head fixtures expect 0.15 phantoms, so their zero is consistent with the rate rather than evidence against it. Step 3's day-after count is the measurement with power over that class, and (b) is the answer if it still finds a head.

## 9. Faults and deviations, mine, named

1. **My first negative-gap fixture was not a clip the gateway can produce.** It put the robot's -20 dB echo and his sentence in ONE span; Silero opens on that echo (6.37 s), so `turn_end`'s path 1 finalises when it stops and the span is TWO clips. Both arms now model the final by calling `complete`, and the shape that IS one span is the -50 dB one -- section 4.1's measured case, where the streaming pass recognised nothing in the robot's 31.87 s.
2. **The first draft would have changed a counter's meaning in silence.** Leaving the trim out of `second_pass_truncated` would have left that flag reporting a gap the clip no longer contains, under the name step 1's cross-tab was built on. It is cleared at the mark, with the reason in the method, and the clip's own length is a NEW field rather than a re-used one.
3. **Seen to fail before trusted.** The two production-path tests were run against origin/main's `session.py` with everything else from this tree: both red (the clip not trimmed; `KeyError: 'second_pass_clip_s'`). The buffer-level tests pass on both trees by design -- they are the fail-open.
4. **My wiring test took three OTHER tests red, and my first two fixes for it were wrong.** Driving a real `VoiceSession` publishes BUSY to the speech-onset state through `_note_onset`, and that turn never ends, so it stayed busy for the 30 s ceiling; `perception`'s SEV stage and `social.scene` both read it, and three `tests/rules/test_social_gaze_promotion.py` tests went red in the same session while each passed alone -- the head followed `id:Ryan` where the stranded-key control wants `anon:...`. **Found by a control, not by reading**: the same 84-file span set on a pristine `origin/main` tree was 2667 passed and 0 failed, so the failures were mine; bisecting the test body put it on the `speech_start` emission. `speech_onset.set_writer` AFTER the constructor does nothing (`self._onset` binds at construction) and redirecting only the path does not help either; the cure is the constructor's own `onset=` seam, so no global is touched at all. A green `make test` on the pre-rebase tree had not caught it, because the span set is what pairs those two files in one session.

## 10. The receipt

`gates297a`, **LIGHT**, armed 13:39:58Z and green at 13:51:42Z on tree `5cabf4ff43a54c8f5ec2b1895ad9bddba34917ac`: **sum-of-exits 0 over 2 gates (lint 0, test 0)**, 10,813 passed / 15 skipped / 17 deselected / 1 xfailed, box census foreign=0 at every point, dirty-lines 0 either side. The classifier's reason, quoted: "LIGHT: no perception path, no replay-marked test, no shared test infrastructure, and nothing collected only by test-overlay". The replay set is OUT OF SCOPE and says so on the receipt (6 of 10,845 collected and not run, `REPLAY_GATE=0`, 283 step 5). `make precheck` certified the same tree first (2,677 passed over the span's 84 files). Raw: `bench/297/gx10-2/out/gates297a-receipt.txt` and `gates297a-watcher.log`. Landed as `48c9ce7a` at 2026-10-29T13:52:43Z, both take refs released in the push's own call.

**Five arms and rebases cost this landing about 100 minutes and none of them were this span's.** The receipt was armed once and refused at its first edge (origin had moved), then held through 283's, 294's and 298's windows on the planning session's ordering; 298's own fix -- `make test REPLAY_GATE=0` reaching the nested make by BOTH the environment and `MAKEFLAGS` -- is the reason this LIGHT receipt is green rather than red on `tests/test_four_gates.py`, and it landed under this tree before the arm. A hold line announced BEFORE arming was retracted to both sessions when the arm refused, because a window nobody is in is a hold nobody should keep.
