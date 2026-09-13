# Task 30 results: the first word of the morning, the gate's reason, and one voice

Brief: `docs/tasks/30-voice-gateway-morning-faults.md`. Raw under `bench/30/`.


## gx10-2 (the speech box)

### Part A.1 — the STT upload limit: what it measures, its value, and whether it can be reset

Read-only. Nothing on gx10-2 was changed, started, stopped or reconfigured.

**What it is.** A single HTTP request-body cap that is *also* applied to the
cumulative audio of a realtime WebSocket session. The service's own
documentation says so in one sentence, and it is the whole answer to the
question the brief asks:

> `nemo-speech-0.1.0-linux-aarch64-cuda13/share/doc/nemo-speech/docs/server.md:179-180`
> "Uploads are capped at 512 MiB by default (`--max-upload-mb`); the same limit
> applies to **cumulative audio on a realtime WebSocket stream**."

So: **cumulative session audio, not the audio since the last commit and not the
buffered audio.** The unit is bytes of received PCM, expressed in MiB.

**Its value here is the built-in default, 512 MiB, and nothing overrides it.**

| where an override could live | state |
|---|---|
| `ExecStart` in `stt-nemo-speech.service` | no `--max-upload-mb` (unit line 387-394) |
| running process argv | no `--max-upload-mb` (`/proc/766641/cmdline`, 13 args) |
| `deploy/gx10-2/box.env` | not present |
| `~/.config/hexapod/speech-box.env` | not present (five key variables only) |
| a YAML config (`http.max-upload-mb`) | no config file exists at any default path |

The flag's own help text is `--max-upload-mb N   Maximum request body (default: 512)`
and the server table at `server.md:89` gives `--max-upload-mb / http.max-upload-mb, 512, request-body limit`.

**The arithmetic, at 16 kHz mono PCM16 (32,000 bytes/s):**

| reading of "512" | bytes | continuous audio before the cap |
|---|---|---|
| 512 MiB (what `server.md` says) | 536,870,912 | **16,777.2 s = 4 h 39 m 37 s** |
| 512 MB decimal (if the flag name is literal) | 512,000,000 | 16,000.0 s = 4 h 26 m 40 s |

Both readings are in the document; `server.md` says MiB and the flag is named
`-mb`, so treat **4 h 27 m** as the safe floor for any threshold chosen on the
gateway side, not 4 h 40 m.

**Whether a per-session reset exists: no.** The realtime event vocabulary in the
binary is exactly eleven strings, and none of them resets a session counter:

    session.created   session.update   session.updated
    input_audio_buffer.append   .commit   .committed   .clear   .cleared
    conversation.item.input_audio_transcription.delta   .completed
    response.cancel

`input_audio_buffer.clear` and `response.cancel` are documented at `api.md:70-71`
as discarding **buffered** audio — the same distinction the limit does not use.
There is no `session.reset`, no `session.close`, and no HTTP route that resets a
live session. **The only way to return the cumulative counter to zero is to
close the WebSocket and open a new one.**

That is also the shipped reference client's own lifecycle. The playground
JavaScript embedded in the binary closes the socket the moment the server
acknowledges the commit:

    else if(m.type==='input_audio_buffer.committed'){socket.close()}

One socket per utterance is what the vendor's own client does.

**The enforcement point: `commit`, settled from gx10-1's timeline.** I could not
read it here — the realtime path is in a statically linked binary with no
exported symbols for it, and I did not open a session against the live engine to
find out. gx10-1 answered it from its own ledger without needing either:

| moment | cumulative audio | what happened |
|---|---|---|
| 06:44:33Z, last commit before the gap | 17.4 MiB, 0.03x the cap | fine |
| 11:14:41Z, 16,777 s of stream | 512 MiB, exactly the cap | **nothing** |
| 15:16:47Z, Ryan's first utterance | 955.3 MiB, 1.87x the cap | failed immediately |

*(Corrected 2026-09-11T16:37Z: this row first read 28.6 MiB. That figure was gx10-1's and it was wrong — a stray term in the expression added 369 s to the 569 s between the 06:35:04Z session open and the 06:44:33Z commit. 569 s x 32,000 B/s = 17.4 MiB. gx10-2 caught it by noticing the failure row fits 32,000 B/s exactly and this one did not. Nothing else in the table or the conclusion changes; a larger figure here would only have strengthened it.)*

Zero turns of any session and zero voice-path turn-end lines between 06:44:34Z
and 15:16:00Z. The cap was crossed at 11:14:41Z and the service said nothing,
because nothing was committed; the very next commit failed. Enforcement on
`append` would have errored at 11:14:41Z. So it is at `commit` — or surfaces
only there, which is the same thing for the fix.

**The consequence is worse than "the error is not a prompt signal".** The delay
between crossing the cap and reporting it is not latency; it is *exactly the
idle gap*. The fault is silent for as long as nobody speaks and then lands on
the first person who does. It had been over the limit for four hours when it
took Ryan's first utterance of the day.

(gx10-1's figures above are computed at 512 MiB, the *generous* reading of the
ambiguity — which is the one that makes the silent window longer. The 512 MB
reading crosses it earlier still, at 11:01:44Z, lengthening the silent window. Both readings
agree.)

**There is no server-side record of this fault on gx10-2 and there will not be
one.** `stt-nemo-speech.log` is 45 lines, all of them startup: model load,
fadvise, MemFree, listen address. There are no timestamps and no per-session or
per-request lines, because `--access-log` is off — and turning it on would not
help, since it logs *completed HTTP requests* and a realtime session is a
WebSocket upgrade. The whole evidence trail for Part A lives on gx10-1. Anyone
looking here for the 15:16Z failure will find nothing, which is worth knowing
before someone spends time looking.

**A second constraint on the same socket, which bounds A.2's options.**
`server.md:180-182` states the 30-second socket read and write timeouts in the
same paragraph as the cumulative cap: "Socket reads and writes time out after 30
seconds by default (`--read-timeout` and `--write-timeout`)." Neither is
overridden here, so both are 30 s. That makes the design space three-cornered,
not two:

| shape | cap behaviour | what bounds it |
|---|---|---|
| socket only during an utterance | never approached | first word pays one socket open |
| socket persists, streams continuously | grows at 32,000 B/s | must reopen on a **clock**; a turn-end trigger does not fire during the fault |
| socket persists, streams nothing while silent | never approached | `--read-timeout` 30 s kills the idle socket unless a keepalive holds it |

The binary contains a `pong timeout` string, so a ping/pong keepalive exists,
but whether the server pings or expects the client to is not determinable from
outside and I did not open a session against the live engine to find out.

The middle row is worth stating plainly because it is the tempting one. A reset
at **turn end** fires at 06:44:33Z and then never again, because the fault is
defined by the absence of turns: the clock runs 30,734 s = 8 h 32 m after that
reset, reaching 937.9 MiB — **1.83x the cap** — and crossing it at 11:24:10Z,
nine minutes later than it actually did. It would have failed on Ryan's first
word exactly as it did. A turn-end reset helps precisely when it is not needed.

(gx10-1's stream is continuous through silence, and its own figures show it:
955.3 MiB over 31,303 s is 32,000 B/s to four decimal places, which is 16 kHz
mono PCM16 with no gaps.)

**Out of scope, found while reading, flagged not fixed.** The STT API key is
passed as `--api-key <value>` in argv, so it is readable by any local account
in `/proc/<pid>/cmdline` (mode 444, `/proc` mounted without `hidepid`). Task 22
recorded the mechanism and why it is unavoidable — NeMo-Speech.cpp has no
environment variable for its key — but not this consequence. Tier B has no such
flag (vLLM reads `VLLM_API_KEY` from the environment). No change made; the key
is not reproduced anywhere in this repo or these notes.


## gx10-1 (the brain's box)

### Written before the window: what tonight can and cannot prove

*Recorded 2026-09-11T17:02Z, before the brain is restarted with the fix, so that
it is a stated criterion rather than a reading of whatever happens.*

The fault presented as **the first utterance after eight hours of unattended
silence**. The only test of that is eight hours of unattended silence.

So tonight's window demonstrates **the mechanism**, not the fix:

| tonight shows | tonight does not show |
|---|---|
| the rotation fires, with the audio clock it reset named in the line | that the clock never reaches the cap unattended |
| a first word after a rotation still transcribes | that the first word after a *night* transcribes |
| the socket-open cost in ms | anything about an eight-hour session |

**If tonight passes, that is evidence the mechanism works, not evidence the fault
is fixed.** The acceptance for task 30 Part A is **tomorrow's first word after the
night**, recorded then. Stating it now because a criterion written after the result
is not a criterion.

### The rotation's margin, checked against both readings of the cap

1800 s × 32,000 B/s = 57,600,000 B = 54.9 MiB:

* **10.7 %** of 512 MiB — cap at 16,777 s, a **9.3×** margin
* **11.2 %** of 512 MB — cap at 16,000 s, a **8.9×** margin

The point is not the margin's size but that **the number is safe without the
binary-versus-decimal ambiguity being resolved**. A turn-based rotation could not
have that property, because its interval is set by conversation rather than by a
constant.

### Which of the three shapes this is, since two of them look alike

gx10-2 enumerated three coherent designs. This is **(2): the socket persists and
carries silence frames, so it is cap-bound and must rotate on a clock.** It is
explicitly **not (3)**, "the socket persists but streams nothing during silence",
which would make the cap irrelevant and instead put the service's 30 s
`--read-timeout` on the critical path — a keepalive whose ownership cannot be
determined from outside. From the outside those two shapes look identical; only one
of them works, and the difference is whether frames flow while nobody is speaking.

That is also why the live window is cheap. **The audio clock advances on keepalive
silence**, so the rotation fires 1800 s after the restart whether or not anyone
speaks — no quiet is required to trigger it. The mechanism that makes the window
cheap is the mechanism that makes the fix correct: if quiet were needed to trigger
the rotation, the rotation would have the turn-end defect it was built to avoid.

### Task 29's floor: one knob now sets both cutters, and two defects are cancelling

`578d1f9` makes the driven session cutter derive its floor from
`PacingConfig.first_cut_min_chars`, so `BRAIN_FIRST_CLAUSE_MIN_S` reaches both
cutters and the pair can no longer be set by halves. Measured with **only** the
engine knob set, session knob removed, three runs on `bench19-speak` through the
stand-in speaker, 18:19:20Z–18:22:39Z:

| run | clause 0 chars | audio | slack to clause 1 | dry gaps |
|---|---:|---:|---:|---:|
| `r29ae8a0e0a45` | 33 | 3,680 ms | −711.2 ms | 0 |
| `r9823dacd9764` | **15** | 3,120 ms | −546.7 ms | 0 |
| `r41a92effbd46` | 30 | 4,560 ms | −1,260.6 ms | 0 |

**The underrun is gone and the acceptance criterion failed.** It required three of
three at or above 30 characters; run 2 returned 15. Both statements are the result.

#### Defect 1 — the floor counts characters that are never spoken

    run 2   engine `first_clause_chars` = **78** (raw model text)
            `tts_trace` clause 0        = **15** (post-`parse_tags`)
            "Ryan. [EMOTION:thinking] I'm not going to answer that with another diagnosis…"

**CORRECTED 2026-09-11T19:36Z — the arithmetic here never worked, and the gap it
failed to explain is the real defect.** This section read the 78-vs-15 as tag
*counting*: the floor measured on raw model text and spent on stripped text, so
`[EMOTION:thinking]` counts toward a floor whose only purpose is buying audio and
buys none. That effect is real and the coupled fix addresses it — but **it cannot
account for this gap.** The quoted reply carries exactly one tag, 18 characters.
Stripping it leaves **60**, not 15:

    raw first_clause_chars        78
    minus [EMOTION:thinking]     -18
    stripped                    = 60        but the speaker's row records 15

**Forty-five characters are unaccounted for, and tag counting does not explain one
of them.** Runs 1 and 3 lost a single character each (34->33, 31->30) because their
tags fell after the cut -- that is what tag counting looks like. Run 2 lost 63.

**The leading explanation is tag *fragmentation*, not tag counting:** if
`[EMOTION:thinking]` is split across two streaming deltas, `parse_tags` cannot match
it, the unmatched `[` survives into the text the session cutter sees, and the cut
lands mid-tag -- yielding `"Ryan. [EMOTION:"`, which is **exactly 15 characters**.

**This is not confirmed and cannot be, from data we hold.** `tts_trace` records a
count and never the text (see results 29, *What the row cannot say*), and
`"Ryan. Eighteen."` is also 15 characters. The reconstruction that produces the
fragment feeds *raw* text to the cutter while the live session cutter receives
*post-`parse_tags`* text, so it is not the live path. A bounded `text` field on the
clause row lands with the fix; the first post-restart runs settle it from record.

It fails **silently**: `decode_pacing` records 78 and nothing in it reveals the
shortfall. Only `tts_trace` beside it shows the 78-vs-15, and gx10-2 cannot see it
at all — the TTS access log carries no payload or length, and port 8013 is the one
service its byte sampler marks `UNOBSERVABLE` because docker owns the socket.

#### Defect 2 — the conversion rate is 1.7× to 3.1× wrong, in the opposite direction

| run | chars | audio | ms/char | **chars/s** | chars for 2,000 ms |
|---|---:|---:|---:|---:|---:|
| 1 | 33 | 3,680 ms | 111.5 | **8.97** | 17.9 |
| 2 | 15 | 3,120 ms | 208.0 | **4.81** | 9.6 |
| 3 | 30 | 4,560 ms | 152.0 | **6.58** | 13.2 |

The floor converts 2.0 s at an assumed **15 chars/s**. The measured rate in this
arm is **4.81–8.97**. So 30 characters buys **3,120–4,560 ms against a 2,000 ms
target**.

#### The two cancel, and fixing the obvious one first makes the hidden one live

Run 2's 15 stripped characters bought 3,120 ms — **56 % above the floor's target —
not because the floor worked but because the conversion is wrong in the
compensating direction.**

**Correcting `chars_per_s` alone, from 15 to the measured ~6, halves the floor to
about 12 characters and removes the margin that is currently hiding defect 1.**
Run 2 would then be a 15-character opener against a ~12-character floor, with 18 of
its raw characters being a tag that buys no audio — passing while buying almost
nothing.

**So the two changes are coupled and must land together: count post-`parse_tags`
characters, and convert at a measured rate. Either alone is worse than neither.**
This is gx10-2's finding; it is visible only with this box's character counts beside
that box's audio durations, which is the join neither has alone.

#### What this run does and does not show

It shows **one knob now reaches both cutters** — the change works, and the
underrun did not occur in any of the three. It does **not** show the floor
enforcing what it claims. That is task 29's to fix properly rather than something to
bolt on, and the coupling above is the reason it is not a one-line change.


## Part B.3 — the first live day of `why`, and a number that must be explained before Part C (2026-09-11T20:56Z)

The `run_aborted` row shipped this morning had its first real day. Ryan's session,
`reachy`, **20:16:13Z–20:42:23Z, 26 minutes**:

| | count |
|---|---:|
| turns (`decode_pacing`) | 187 |
| **`run_aborted`** | **143 (76 % of turns)** |
| `why` = `body_abort`, `reason` = `user` | **143 of 143** |
| gate, identical on all 143 | `presence:no-perception rest:awake floor:solo` |
| STT `speech_end` finals | **210** |

**The `why` column does its job and gives one answer: every abort is the body
reporting user speech.** No other cause fired all evening. That is the column
working — and it is also the limit of what it can tell us.

**The shape of the aborts:**

    ttft at abort   p50   814 ms        chars produced   p50  80   p90 264   max 509
    time to abort   p50 3,060 ms        deltas           p50  18            max 119
    2 aborted <1 s | 31 at 1-2 s | 63 at 2-4 s | 39 at 4-8 s | 8 at >=8 s
    88 of 143 had begun speaking (a tts_trace row exists); 55 had NO audio at all
    median 3.3 s between consecutive aborts; 32 landed within 2 s of the previous

**Why 143 must be explained before Part C's queue is designed on it.** The stated
requirement is *"overlapping replies queue, but a barge clears the queue"*. That
design assumes a barge is **deliberate**. Three readings fit these rows equally well:

1. **Deliberate testing** — Ryan was exercising barge-in, which is exactly the
   behaviour he specified at 16:10Z. 143 barges in 26 minutes is plausible for that.
2. **Non-directed speech** — the mic picking up talk not aimed at the robot. Ryan
   raised this himself at ~15:15Z: *"it's probably picking up speech with me in the
   room."* At 210 speech-ends in 26 minutes — **8 detected utterances per minute,
   sustained** — this cannot be dismissed.
3. **The robot hearing itself** — ruled out as the *whole* story but not as a part:
   **55 of 143 aborts happened before any audio existed**, so at least 38 % cannot be
   self-barge.

**The ledger cannot separate these**, and that is the finding. These rows carry no
transcript, and the gate reads `presence:no-perception` on every one — perception was
never built, so the robot cannot tell who spoke or whether anyone was addressing it.
**A queue built on "a barge is the user choosing to interrupt" would, under reading 2,
be a queue that discards the robot's reply whenever the room is noisy.**

**What Part C needs first, and it is small:** the abort path should record *what was
heard* — the transcript or its length — beside `why`. `ClauseMark.text` settled the
same class of question for the speaker side tonight in one field, after a day of
reconstruction; the abort side is one field behind it. Until then the barge rate is
**measured and unexplained**, and it is 76 % of every reply Ryan received.


### Ryan's answer, and it is the second reading (2026-09-11T21:02Z)

Asked at 21:05Z whether the barging was deliberate:

> *"The robot was overhearing me on a phone call to somebody else, so yes the
> barge-in was intentional in that I was speaking without waiting for it to speak."*

**So the 187 turns were the robot answering a phone call it was not part of, and the
143 aborts were Ryan continuing to talk to the person on the other end.** Reading 2.
The three readings above are resolved by one sentence from the only party who could
resolve them, and no instrument we could have built tonight would have done it —
the abort rows cannot distinguish *addressed* from *overheard*, because nothing in
the pipeline represents that distinction.

**The gate line those 143 turns carried says why, and it is a designed behaviour
meeting a case it was never designed for:**

    presence:no-perception rest:awake floor:solo

**With no perception, the floor gate's `solo` bypass answers everything.** Perception
was never built (results 28), so the robot cannot see whether anyone is present, who
spoke, or whether the speech was aimed at it. `solo` then means "there is one voice,
so it must be for me" — a **fail-open** default that is correct in an empty room with
one user and wrong the moment that user takes a phone call. The robot behaved exactly
as specified; the specification did not contain a phone call.

### How often this shape has happened before, over the whole store

Read-only over all 218 five-minute buckets, 2026-09-06T09:00Z to 2026-09-11T20:40Z.
The shape: **a single voice producing STT finals at a sustained rate while runs are
being answered**, i.e. no pause for the reply.

| finals/min bar | buckets matching (with ≥10 runs) | of which **before** tonight 20:16Z |
|---:|---:|---:|
| ≥ 8 | 2 | **0** |
| ≥ 6 | 11 | 7 |
| ≥ 5 | 11 | 7 |
| ≥ 4 | 16 | 11 |
| ≥ 3 | 23 | 18 |

**The answer depends on the bar and both halves should be said.** At 8 finals a minute
tonight is **unprecedented — zero prior occurrences in six days.** Relax to 6 a minute
and the shape has happened **7 times before**, the closest being 2026-09-07T03:40Z and
2026-09-07T18:35Z, each ~6.8/min with ~34 runs answered.

**The three busiest buckets in the entire store are tonight's:**

    2026-09-11 20:25   57 finals  11.4/min   46 runs
    2026-09-11 20:20   54 finals  10.8/min   47 runs
    2026-09-11 20:15   38 finals   7.6/min   32 runs
    2026-09-07 03:40   34 finals   6.8/min   35 runs
    2026-09-07 18:35   34 finals   6.8/min   33 runs

So tonight is the most extreme instance by a clear margin, and it is **not the first
time the robot has answered a stream of speech that never paused for it.** Whether
those earlier episodes were also overheard conversation is not answerable from the
store — and that is the addressed-or-overheard question, which is its own brief.

**93 runs sit inside the two strict-bar buckets, of 1,511 runs in the store.**


### Deferred by Ryan (2026-09-11T21:04Z)

> *"these are problems to solve at a future time when we have completed the complete
> stack."*

**The addressed-or-overheard question is deferred until perception exists**, and no
brief is opened on it. This section stands as the record. The `solo` bypass is left
as designed.

Nothing here is a defect to be fixed later — it is a **capability that was never
built** meeting a case nobody had written down, and the fix is perception, not a
gateway rule. A future session finding the 76 % abort rate should read Ryan's two
sentences above before treating it as a fault.

---

## Part C — one voice at a time (2026-09-11T22:00Z, code only; the live check is separate)

Ryan's rule, 16:10Z: **a new reply admitted while the robot is speaking waits for the
current reply to finish (queue); a barge-in cancels the speaking reply and clears the
queue.** Results 28 Part G class 2 is the defect, and it was seen live the same
evening: **two sockets synthesised and sent the same reply in full, ~4 s apart, on 3
of 7 harness runs**, each with its own TTS connection into the one engine.

### Where each half lives, and why there

| piece | file | why there |
|---|---|---|
| the floor (who speaks, who waits) | `brain/gateway_voice/floor.py`, new | process-wide, keyed by session id, exactly as `turn/heard.py` and `turn/pacing.py` are: the microphone socket, the speaking socket and the engine are three objects, and the first two are different *sockets* on the deployed topology (contract 2.3), so the floor can live on none of them |
| admission | `session.py:attach_driven` | "the path the brain speaks on" — the only place a driven reply's speech can begin, so the only place the question has to be asked |
| the wait, and the start | `session.py:on_run_text` / `take_floor` / `_end_audio` | text accumulates in `_held_text` and is replayed WHOLE through `_on_delta` on promotion, which is what `RunObserver.attach` already does with a run's unspoken tail; the promotion is at `_end_audio`, after the last PCM frame and after the frame that tells the Pi so |
| the barge | `driven.py:on_frame`, the `run_state` branch | the run the Pi aborts is usually **not** the one that is audible — reply *n* is still draining when run *n+1* is acked, so the abort lands on *n+1*, which may have no socket at all. The observer is the one object that sees every run's terminal for the session |
| the judgement "is this a barge" | `turn/why.py:is_body_barge` | beside `abort_why`, from the same closed vocabulary: a reason that names a barge, or the body's unlabelled `user` abort. The engine's own aborts (`preempt`, `stall-timeout`, `robot-overflow`, `queue-age-cap`, `shutdown`, `reset`) name themselves and are excluded |
| the record | `turn/why.py:build_dropped_speech_row`, event `speech_dropped` | beside `run_aborted`, not inside it: most silenced replies have no `run_aborted` row at all (their run is `final`) |
| the outcome | `mind_loop/speech_outcome.py:note_cancelled` | a queued reply is `cancelled` **without** classification: `classify` reads `SpeechProgress`, which is the SESSION's, and while a reply waits those counters belong to the reply being heard — classifying against them marks a reply nobody heard a word of `cut` |

### The queue bound

`QUEUE_MAX = 2`. The **head** of the queue is never displaced — it is the reply that
speaks next, and reordering the conversation is worse than dropping one — so a third
arrival takes the *tail* slot and the one it displaces (`queue[-2]`) is dropped with
`speech_outcome` `cancelled` and one `speech_dropped` row, `why: queue_replaced`.

### `speech_outcome`, exactly

| reply | value | who decides |
|---|---|---|
| queued, dropped by a barge | `cancelled` | `RECORDER.note_cancelled`, forced |
| queued, displaced by a third | `cancelled` | same |
| queued, its own run ends `aborted`/`error` | `cancelled` | same |
| **speaking**, cancelled by a barge | `cancelled` when none of it was heard, `cut` when some was | the existing classifier, through the existing cancel path — unchanged |
| both replies of an ordinary queue | `spoken` | unchanged |

The speaking reply keeps the `cut`/`cancelled` distinction task 21 Part B established.
The brief's test case ("both `cancelled`") is the case where the barge lands inside the
first clause, which is when `spoken_chars` is 0 — the classifier reaches `cancelled` on
its own, with no change to it.

### The `speech_dropped` row

`source='gateway'` (no migration), `json.event = "speech_dropped"`:

```
why              barge | queue_replaced | run_terminal
role             speaking | queued
run_id           the reply that was silenced
session_id, socket_id, client_msg_id
barge_run_id     the run the floor was cleared for
queue_depth      how many were waiting
queued_ms        how long THIS one had waited (null for the speaking reply)
unspoken_chars   accumulated and never said
spoke            had it made any sound at all
+ the twelve `heard.Listening` fields, the same ones `run_aborted` carries
```

It deliberately does **not** carry `speech_outcome`: that has one home
(`turns.speech_outcome`, migration 0009) and a second copy can disagree with it.

`turn_marks` gains two marks, `queued` and `floor`, and one chain span
`queued_to_floor_ms` — so "zero overlap" is a number on the row rather than an
inference from two rows' timestamps.

### What is unchanged, and the evidence

* **the ambient yield rule** — `driven.py:_speech` / `note_audio(hold=)` and
  `RunObserver.on_speech` are untouched; `tests/rules/test_yield.py` and
  `test_ambient_abort.py` unchanged and passing.
* **the first-clause hold** — `engine.py:_await_first_clause_hold` untouched.
* **the cutter** — untouched by Part C (the separate cut-point fix below is its own
  change).
* **the spoken-outcome recorder's existing outcomes** — `classify` is byte-for-byte
  unchanged; `note_cancelled` writes `cancelled`, which already existed.

### Tests

`tests/rules/test_one_voice_at_a_time.py`:

* `test_a_second_reply_is_queued_and_starts_at_the_first_s_last_audio`
* `test_a_barge_cancels_the_speaker_and_clears_the_queue`
* `test_the_third_reply_in_the_queue_replaces_the_second`
* `test_a_holder_that_died_without_releasing_does_not_mute_the_session`
* `test_a_stale_release_cannot_unhook_the_socket_that_replaced_it`

### Two existing tests adapted, and why

* `tests/rules/test_speech_outcome.py::test_a_draining_socket_marks_its_reply_after_another_claims_the_speaker`
  (task 21 B.7) used `attach_driven` to hand the speaker over while reply A was
  still draining. That is exactly what Part C stops, so the handover is now
  made with `observer.claim(socket_b)` directly -- the mixed topology (a
  `drive=1&speak=1` socket speaking, a driven socket attaching) still does it,
  and the floor governs only driven attaches. The property under test is
  unchanged. It also now waits for A's own audio to open before the handover,
  because `audio_open` is the session's single-valued flag and the assertion is
  that A's end does not clear it -- so A has to be what set it.
* `tests/test_turn_marks.py::test_a_driven_row_keeps_the_run_it_spoke_when_the_next_run_overlaps`
  (task 21 B.1) asserted that reply B's socket had already asked the TTS engine
  for its clause while reply A's audio was still in flight -- the overlap
  itself, written down as an expectation. It now asserts `tts_b.requests == []`
  at that instant and the clause after A's last audio. The run binding it
  exists to check is unchanged and still checked.
* `tests/rules/test_clause_emit_reason.py::test_the_unset_floor_flushes_exactly_as_it_did_before`
  now compares against a bare cutter taking the socket's own **two** calls, the
  mid-stream flush and the stream's end. They were one call before the
  cut-point rule; see that section.

### A latent defect found while testing, not fixed here

`VoiceSession._run_queue` wraps `await self._current` in
`contextlib.suppress(asyncio.CancelledError)`. That is right for the clause
task's own cancellation (`_cancel_tts`) and wrong for the worker's: a
`CancelledError` delivered to the WORKER at that await is swallowed too, and
the worker goes back to `self._queue.get()` and never dies. In a test it wedges
the event loop's teardown (`asyncio.Runner` gathers the tasks it cancelled);
in service it is a task that outlives its socket. It is older than this task
and is not changed by it -- every test here closes what it opens, which is what
the Pi does -- but it is worth a line in a brief.

### The limit of the barge signal, stated plainly

The gateway sees a barge only when the Pi's `chat.abort` finds a **live run** to
abort. When the reply has finished streaming and only its audio is still draining,
`RunEngine.abort` returns False and broadcasts nothing (`engine.py:826-830`), so the
following turn is **queued** rather than treated as a barge. That is no worse than
before Part C — the two would simply have overlapped — but it is not the whole of
Ryan's rule, and closing it needs either a reason on the wire from the Pi or a signal
the brain does not have today. Recording it rather than guessing at a heuristic is
deliberate: the addressed-or-overheard question is deferred (above).

---

## A cut inside a word: Ryan heard the gap in "THAT'S" (2026-09-11T21:32Z, from the coordinator)

Separate from Part C and in different files; recorded here because it was found the
same evening and in the same trace.

### The mechanism, which is not the one that was assumed

Run `rd7b7413aa25b`, 21:20:14Z:

```
idx0  forced    'A woodchuck would chuck all it could chuck if a woodchuck could chuck'
idx1  flush     'wood, that'
idx2  boundary  "'s the actual answer, and the number people like is about 700 pounds..."
```

`that` and `'s` are separate clauses, so separate TTS requests with a pause between
them. **`_END_OK` accepting an apostrophe as a clause end is not the cause**: the cut
lands *after* a complete word and the apostrophe *opens* the next clause. Four
instances, all the same shape — `'wood, that'`, `'Camera'`, `'they'` (flush) and
`'...Give me a moment, I'` (head_end). Over 413 clauses since 19:59:58Z, **38 clause
pairs continue the same word or phrase**: flush 24, forced 12, head_end 2, **boundary
never**.

Boundary never, because `_first_mark` has always required the mark it cuts on to be
followed by whitespace ("1.5", "e.g."). The fix is that one requirement, generalised.

### The rule

`tts.last_word_end`: **a mid-stream cut may land only where the next character is
whitespace**, with one second position — **the end of the held text when a sentence or
clause mark is its last character**, since a mark cannot be continued into a word
(except a decimal, so a mark preceded by a digit is not a cut point).

That is "at the end of a complete word" with no dictionary and no suffix list: an
apostrophe (`'` or `’`) followed by a letter is inside a word, `o'clock` cannot be
split anywhere, and a genuine closing quote (`...is what she said."`) stays a legal end
because a space follows it. It also retires `"at 3:"` + `"30 pm"`, which `_forced`'s
mark fallback could produce and which nobody had noticed.

Applied on the three paths the evidence names — `flush`, `head_end` (both through
`ClauseCutter.flush`) and `_forced`'s mark fallback. `boundary` is untouched.

### The deadlock the flush exists for still cannot come back

`bench/10/runs/d-paced/BLOCK.md`: text in the cutter counts as *emitted* and never
*spoken*, so the engine waits for the cutter and the cutter waits for the engine. The
flush breaks it, and a cut-point rule that could refuse forever would put it back. It
cannot: held text with any whitespace in it has a cut point, and a single unbroken
token that reaches the ceiling (`first_max_chars` / `later_max_chars`, `_cut`'s own
escape) goes out whole. `ClauseCutter.has_flush_point` reports the same answer the
flush will give, so `VoiceSession._flush_cutter` returns `False` — "nothing to release;
waiting is all you can do", which the engine already handles — rather than spawning a
flush that emits nothing. `test_the_deadlock_escape_still_always_releases_at_the_ceiling`
is the test.

The one cost, stated: a `head_end` whose held text has **no whitespace at all** is now
held, and under `first_clause_hold` nothing more arrives until the audio does, so first
audio waits out `hold_max_s`. That is the pre-task-32 latency for a one-word head, and
it is the side to err on.

### The flush trigger: what the second path is

The coordinator found one `request_flush` call site (`engine.py:1725`, inside
`_await_first_clause_hold`, which breaks on `first_audio_sent` and should therefore
only ever produce clause 0) and asked which of two explanations covers flushes at
clause index 1 and later.

**Neither. `session.py`'s `voice:flush` spawn is not a second trigger** —
`_flush_cutter_now` is only ever spawned by `_flush_cutter`, which is only ever called
through `SpeechProgress.request_flush`. And the loop's exit does do what its code says.

There are two further `request_flush` sites (`_await_buffer` at 1922, `_await_first_audio`
at 1971), but both belong to `_stream_paced` and the live mode is
`first_clause_hold` (`~/.config/hexapod/brain.env:96`), which uses
`_stream_first_clause_hold` — request 1, the hold, then one unpaced continuation. So
1725 really is the only site that fires live.

**The second path is not a second call site; it is a second victim.** `progress` is
the *session's* `SpeechProgress`, and its flush hook is registered by whichever socket
is currently the speaker (`session.py:_progress_if_speaker`, "registered on every read
... because which socket is the speaker can change mid-reply"). While reply *n* is
still draining, *n*'s socket holds that hook — and run *n+1*'s hold loop is running.
So `request_flush()` from *n+1*'s hold cuts **reply *n*'s cutter, at clause index 1,
2, 3...**

And it fires on every poll, not on a stall. `RunObserver._begin` resets the progress at
`user_message_ack`, and run *n+1*'s text reaches no socket until its own socket
attaches, so `unspoken` sits at **0**; the predicate is `unspoken >= last`, i.e.
`0 >= 0`, true on every 0.25 s pass until *n+1*'s first audio. That is the measured
"fires the instant the speaker goes idle", and the 0 ms gap the coordinator measured is
the trace's clause *request* time — a fragment cut at some poll sits in `_queue` and is
requested the moment the previous clause's send completes.

**The trigger is not changed.** Production is at 1.8 % dry gaps against a 7.7 %
baseline and the immediate flush may be why; the cut-point rule above fixes the audible
symptom without that risk. The routing defect — a flush asked for on behalf of run
*n+1* cutting run *n*'s reply — is recorded here and left for a brief.

### Tests

`tests/rules/test_clause_cut_points.py`, including `rd7b7413aa25b`'s exact buffer,
`that's` / `Camera's` / `they're` / `I'll` / a curly `’s` / `o'clock`, a genuine closing
quote, and a buffer with no whitespace at all.


### The re-speak: the mechanism is `RunObserver.attach`, not `take_floor` (2026-09-11T22:19Z)

In the Part C live check two sockets spoke run `rd39cef4e9dd9` in full, 6.3 s then
6.1 s, cut differently, **strictly sequential — overlap 0.000 s**. Named from the code,
as asked.

**It is not `take_floor`.** That replays only `_held_text`, the text accumulated *while
a socket was queued* (`session.py:1193`). The second socket was never queued: the first
had already released the floor at `_end_audio`, which is when the rig re-attaches.

**It is `RunObserver.attach`** (`driven.py:181`), and it is deliberate:

    tail = self.text[self.consumed:]
    if self.done is not None and not tail:
        return                      # spoken by somebody else; wait for the next run
    self.consumed = len(self.text)
    if tail:
        self._bind(sink); await sink.on_run_text(tail)

The docstring says why: *"a socket that arrives late still speaks the reply and still
ends it — the Pi is waiting for exactly one `audio.end`."* The guard that stops a
re-speak is **`not tail`**, and `tail` is empty only when `consumed` has advanced.

**`consumed` advances in exactly two places, and both are conditional:** on attach
(line 198), and on a delta **only if a sink is attached** — `if self._sinks:
self.consumed = len(self.text)` (line 336). At a run boundary the observer also
*filters* `_sinks`, dropping the sockets that were speaking the previous run
(lines 393–400, for a real reason: the Pi opens one socket per reply and reply *n*'s
socket is still draining when *n+1* is acked). **So a window exists in which a run's
text arrives with `_sinks` empty, `consumed` stays 0, and the next socket to attach is
handed the whole reply.**

**The exact sequence in the observed case is NOT established** and is not claimed. What
is established: the mechanism lives in `attach`'s `consumed` bookkeeping and its
interaction with the run-boundary sink filter, and **not** in anything Part C added.

**Production does not do this.** Ryan's 26-minute session earlier tonight: **0 of 129
runs had more than one trace row.** The Pi opens one socket per reply and does not
re-attach on `audio.end`; the benchmark rig does, which is its third artefact of the
night after the overlapping sockets and the 30 s row-wait. **Re-checked against
tomorrow's production rows for any run with two trace rows; fixed only if production
shows it.**


## Incident: the camera was dark for about fourteen hours (2026-09-11T23:04Z)

Found during Phase 4 reconnaissance, fixed by a daemon-API restart of the Pi app.

| | |
|---|---|
| symptom | `GET 192.168.88.2:8765/camera/latest.jpg` → **503** `{"error": "no camera frame available"}` |
| the app | `/api/apps/current-app-status` → `{"name":"rrrobot","state":"running","error":null}` |
| uptime | `rrrobot.main` pid 13777 up **1-02:21:42** (since ~2026-09-10T20:23Z); coral sidecar pid 13855 alongside it |
| the link | `ping 192.168.88.2` → **0 % loss, 1.761/2.015/2.153 ms** |
| dark since | **~06:45Z, and this is the robot's own word, not a measurement** — it told Ryan at 21:15Z that its eyes had been dark "fourteen and a half hours" |

**The pipeline died inside a process that stayed up and kept reporting healthy.**
The app had been running 26 hours; the camera stopped somewhere around hour 10.

**The cause is not recorded and cannot be recovered.** The app writes no log file
and `journalctl _PID=13777` returns **no entries** — its stdout is captured nowhere
readable as `pollen`. So there is no line naming the moment the frames stopped, and
the incident is dated only by what the robot said about itself.

**CORRECTED 2026-09-13T02:52Z — this is WRONG and was inherited three times.**
The Pi app's stdout **is** captured: it lands in the **system** journal under
`reachy-mini-daemon.service` as `daemon_launcher.sh[13629]: …`, because the app is a
**child** whose output is piped to the launcher. `journalctl _PID=<app>` is empty for
exactly that reason, and reading the child's own PID is how the original reading went
wrong. Verified 2026-09-13: 200 matching lines in the system journal, zero in the user
journal. It also prints `rrrobot.camera_pipeline: <sink>: N frames / 10.0s` per sink —
**zero through the 2026-09-12 dead window and 363 in the 24 minutes after recovery**, so
the death signature was recorded all along and unread. Two caveats that make it less
useful than it sounds: the journal is **tmpfs, about 35 hours deep**, and it prints
**BST (+0100)** while our rows are UTC. See results 34, the camera section.


### The fix, and the times

    23:02:42Z   POST http://192.168.88.2:8000/api/apps/restart-current-app
                -> HTTP 200, {"state":"starting"}
    23:03:33Z   GET  :8765/camera/latest.jpg -> 200, 190 944 B, ETag "6aa488c3-j359"
                51 seconds
    23:03:5xZ   ETag j417 -> j426 -> j437 over three samples a second apart

**Frames are live, not one stuck frame** — the `j` prefix is the hardware encoder's
capture sequence and it advances ~10/s, consistent with results 15 §E.2's `jpeg_sink`
at ~8 Hz. No sudo on the Reachy was needed: the daemon's own HTTP API over the head
link, as `pollen`.

**The precedent is real but was cited wrongly.** There is no camera addendum in
results 21; the record is the handoff's 2026-09-07 entry, where the same fault — the
Pi app's camera pipeline dead while the app reported running, taking the face-gated
transcript path with it — was cleared by `make robot-deploy` with the same wheel. The
daemon restart used here is the lighter equivalent and was sufficient.

**What this costs Phase 4 if it recurs:** a gaze loop cannot be measured against a
camera that reports healthy and produces nothing, and nothing in the system noticed
for fourteen hours. **The brain already models `camera_ok` and `SIGHT_DARK_S`
(results 11, 14) — it knew it was blind and said so to Ryan, and no alert existed
above that.** That gap is worth a brief of its own before gaze is built on top.


## CORRECTION (2026-09-12T04:16Z): the rig's overlapping sockets were TWO PROCESSES, not its design

Results 29 and 30 record the 2026-09-11T20:00Z double-speaker — and the six-fold TTS
latency inflation and 68 % dry-gap rate that followed — as a property of
`stand_in_speaker.py`'s **design**: *"it holds an anchor socket AND a rotating speaker
socket whose lifetimes overlap across adjacent runs."* **That is wrong, and the design is
innocent.**

**The anchor cannot speak.** It is opened `?drive=0&speak=0` and the code says why at
`stand_in_speaker.py:170-172`: *"`speak=0` as well as `drive=0`: this socket must never
become a second speaker beside the driven one."*

**What actually happened: two INSTANCES of the script were attached at once.** gx10-2
matched the pids across the night:

    18:49:28.559Z  speaker attached for `elicit-coupled`, worker pid 1866119
    18:51-18:54    elicit-coupled: 3 sockets, ONE PER RUN, no overlap -- clean
    20:00:33.7Z    speaker attached for `elicit-tagfix`,  worker pid 1915698
    20:00-20:08    elicit-tagfix: 4 sockets, THREE overlaps
    04:14:17Z      pid 1866119 killed -- 9 h 24 m 33 s old

**`1866119` was the legitimate speaker for the earlier arm and was never stopped.** I
killed its **wrapper** and reported the work dead; the worker outlived it and kept
attaching as a speaker for every subsequent reply on `bench19-speak` for nine hours.

**What this changes and what it does not:**
* **Changes:** the *mechanism*. The conclusion — *the overlap was the harness and not the
  tag fix* — stands, and so does not reverting. But the harness was not badly designed;
  **it was badly stopped.**
* **Does not change:** the tag result. Ten rows across seven runs, **no bracket in any
  clause 0**. *A second socket speaking the same text does not put a bracket into a
  clause.* Nor gx10-2's pre-registered residual test, which still fails at +1,138 against
  its +1,000 bar — a duplicate speaker changes how many clauses are synthesised, not how
  much audio a given clause's characters buy.
* **Needs re-reading, not retracting:** the **68 % dry-gap rate** at 20:11Z. Two speakers
  interleaving on one engine is exactly the shape that manufactures apparent dry gaps,
  because the metric subtracts this clause's playback end from the **next clause's** first
  byte — and the next clause may have been the *other speaker's*. The number was measured;
  what it measures is now in doubt.

**gx10-2 is correcting its own 20:12Z message**, which framed the overlapping sockets as
independent confirmation of a regression in the tag fix. It was independent confirmation
of a leaked process.

**The trap, three times on this box in one night and once on gx10-2's:** *the thing you can
name is not the thing holding the resource.* A wrapper pid, a `pgrep -f` self-match.
**Killing by a pid the process reported for itself is the only version that has worked for
either of us**, and the task 31 C.2 runner now reproduces the wrapper trap as a live test.
