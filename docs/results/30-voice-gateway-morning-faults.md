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
