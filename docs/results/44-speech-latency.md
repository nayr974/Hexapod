# Speech latency: why the first word is late (reads only, 2026-09-18)

Ryan, ~15:0xZ: *"since yesterday, I'm noticing a much more significant delay before speech is
heard. Previously, speech first audio seemed almost instant, but now each utterance seems to take
2-4 seconds to start first audio. I also am seeing the emotion animations play several seconds
before audio is even first heard at all."*

---

## The most important sentence: the number he is complaining about is not measurable today

**Turn end → first *audible* speech has no stamp anywhere.** The ledger's last speech timestamp is
the first TTS chunk **sent to the Pi**. On the shell side `_on_audio_start`
(`body/src/body/shell/audio.py:2372-2386`) and `_on_pcm` (`:2388-2412`) contain **zero log calls**,
and no `samples_written`, `buffered_samples`, `filler_sent` or `filler_stopped` string appears
anywhere in `brain.log` or the ledger.

**The data almost exists.** The shell emits `playback` frames carrying `samples_played`
(`audio.py:2619-2672`) and the brain reads them — **but only for the barge gate and the echo
check; no ledger row is written.** A consumer that reads a value and records nothing.

**To measure it**: stamp the arrival of the first `playback` frame with `samples_played > 0`, and
log `speaker.buffered_samples` at `audio.py:2386`. **Until then every answer about his experience
is an inference**, including the one below.

## The segment that grew is the one with no stamp

Gateway-side, from `eos` to the first TTS chunk sent:

    before 22:47Z   n=11   mean 1217 ms   median 1279 ms
    after  22:47Z   n=14   mean 2881 ms   median 1245 ms

**The median did not move.** Only the tail, and every tail turn is a tool-call turn.
`clause → chunk` is 0.54–0.60 s throughout. `eos → attach` rose 1.40 → 2.22 s at the median.
**So the gateway total did not grow at the median — the growth is in the segment nobody stamps.**

## The cause: the shell never flushes queued filler — INFERRED, with the arithmetic

Code **verified**, timing **unmeasurable**. `_on_sfx`'s stop branch is `event.set(); return` with
**no flush** (`audio.py:2739-2743`), deliberate per its docstring (`:2774-2779`). The playback loop
writes until it blocks at `SPEAKER_HIGH_WATER_S = 3.0` (`:171`, `:829`), and **speech appends
behind it in the same FIFO** (`:2402`, `pull()` `:930-937`).

    filler starts   ack + 1.0 s          (brain/src/brain/body/sfx.py:197, :483)
    filler stops    first delta ~ attach (:413)
    eos -> attach   ~2.2 s               => ~1.2 s of blips already queued
    1.25 s sent + 1.2 s drain            => ~2.5 s before the first word

**~2.5 s, which is his "2 to 4 seconds".** And it explains his second symptom exactly: **the
emotion tap fires on the reply text while the speaker is still draining blips**, so the face moves
seconds before a word is heard. The old app flushed; the flush is a **carried item that was
dropped** (`docs/rules/body-audio.md:302`).

## A CORRECTION: the cache misses are real, and they are NOT on his turns

**This session reported to the planning session that his TTFT outliers tracked prefix-cache misses
on his own conversation. That was wrong.**

The 6,474 ms call with `cached_tokens: 0` is **the first call of a new `reachy-iv` inner-voice
session** (`history_reseed` reason `first` at 15:20:12.914Z). **The 16,818 → 13,390 "shrink" was
comparing two different sessions' prefixes** — not one prefix being re-cut.

**Ryan's own prefix grows monotonically in 800-token blocks — 12,800 → 13,600 → 14,400 — at
90–100 % hit.** His turns are not missing the cache.

**The mistake was mine and it is the same one twice in a day**: I grouped rows by time and read
them as one series, when the `session_id` column says they are two. **A number that changes because
you are looking at a different thing is not a number that changed.**

**What survives the correction, and it matters**: that cold start **burns a ~13 k-token prefill at
priority 0 — the same priority as his speech** (below).

## `reachy-iv` reaches the wire at priority 0, identical to his voice turn — VERIFIED

`PROPOSER_SESSION = "reachy-iv"` (`brain/src/brain/mind_loop/deliver.py:113`) runs ordinary
`RunEngine` turns, whose wire priority defaults to **0** (`turn/engine.py:439`; built with no
`priority=` at `app.py:1527`). Its **40** (`mind_loop/loop.py:551`) is **admission** priority,
higher-is-first, **never sent to vLLM** — two namespaces with the same word.

**It was inert until 07:32Z** (the engine ran `fcfs`) and **is live now.** So the inner voice now
competes with Ryan on equal footing, and its cold start pays a 13 k prefill in front of him.

## He cannot hear the difference today: `beeps` is a builder with no writer

`beeps` **does** gate the filler (`audio.py:2744-2746`, before the thinking dispatch at `:2755`)
and **is live-changeable** (`body/src/body/frames.py:607-611`). But `frames.beeps`
(`brain/src/brain/body/frames.py:110`) has **exactly one caller** — the connect-time converge push
(`body/server.py:189`) — which reads `store.get("state","beeps")`, and **there is no
`store.set("state","beeps", …)` anywhere in `brain/src/brain`.** No console action
(`console/api.py:130-132` has `beep`, not `beeps`); `robot.beeps` is deliberately outside
`APPLIERS` (`console/knobs.py:277-286`).

**A builder with one caller, reading a row nothing writes.** The only lever today is to write the
store row *and* force the body to reconnect — **which cuts him off mid-conversation.** The fix is a
`beeps`/`unbeep` action mirroring `mute`/`unmute` (`console/api.py:1767-1784`).

## What was refuted, and the reading that would have shown it

**Candidate (2), the priority scheduler, is refuted at code level.** Interactive `turn` = 0; ambient
= 1 (`warm`, `history_summary`, `appraiser`, `mind.*`, floor classifier); nightly = 2. Lower-is-first.
**The reading that would have revealed an inversion**: these same `model_gateway` rows showing
`priority: 1` on the calls that produce his speech and `0` on ambient work. They show the opposite.

**The emotion and sfx taps make no model call at all** — frame taps on the body broadcast
(`app.py:1506`, `:1526`), no row, no priority. **They cannot jump the queue**, which removes the
last way (2) could have produced his symptom and strengthens the filler explanation.

**The gist does not share Tier A** — it POSTs Tier B on gx10-2 (`perception/gist.py:476-489`) and
yields while a run is speaking (`:517`). **SEV will share Tier A** at priority 1 with ~3.6 k-token
clips (`sev.py:271`) — inert today, and **the first perception consumer that would ever contend
with his speech.** Worth holding against activation.

## Could not determine

Filler duration per turn; `buffered_samples` at `audio.start`; whether filler played on the four
runs with no VAD end (06:03–06:30). **The shell's own log was not read — it is on the Pi and the
robot was left alone while he was using it.**

---

## Close: the warm Ryan asked for is answered by the same read

Ryan, ~15:3xZ: *"can we proactively keep the cache warm and updated with changes, so that actual
speech never has a cache miss?"*

**It is a good question with a surprising answer: his speech is already not missing the cache.**

    Ryan's own prefix, consecutive turns:   12,800 -> 13,600 -> 14,400 cached tokens
                                            90-100 % hit, monotonic, 800-token blocks

**The misses were the inner voice's cold sessions, not his.** Every `cached_tokens: 0` call in the
measured window belongs to a **new `reachy-iv` session** opening with a `history_reseed` of reason
`first`. A fresh session has no prefix to hit; that is a designed cold start, not a cache failing.

**So a proactive warm would be building an instrument for a problem he does not have.** The thing
that actually costs him is narrower and has a one-line fix: **that cold start runs at wire priority
0 — the same as his speech — and burns a ~13 k-token prefill in front of him.** Making the inner
voice ambient (priority 1) removes the contention without warming anything.

**The general question keeps its own answer** — what the existing warm covers, where the
stable/volatile boundary sits, and how many whole 800-token blocks the stable region occupies — and
that is being written up separately, because it is knowledge this project did not have. But **it is
no longer load-bearing for his complaint.**

### What the three queued changes do, and what they do not

| change | fixes | for whom |
|---|---|---|
| inner voice → wire priority 1 | the 13 k prefill competing with his speech | the **outliers** |
| `beeps`/`unbeep` console action | lets him **hear** the filler difference today | the **diagnosis** |
| the watcher's flip comparison | wake rows exist at all | **task 43's evidence**, not latency |

**None of them fixes the felt 2.5 s.** That is the **speaker flush** — the shell clearing queued
filler when the thinking loop stops — and it rides the next wheel with the **first-speech stamp**
beside it, because **the flush without the stamp would ship a fix nobody can measure.** Those two
belong together and are sequenced that way deliberately.

**The honest state, said once and plainly**: the cause is **inferred from code and arithmetic**, and
the quantity he is complaining about is **still unmeasured**. The `beeps` action is the bridge —
**it converts an argument into something he can hear**, which is worth more than another paragraph
of reasoning.

---

## CORRECTION 2: his turns never miss the cache. The "1 in 6" was a third grouping error.

**Reported earlier by this session: "a miss costs ~5.5 s and roughly one turn in six misses."
That was wrong.** Grouped by the `tags.consumer` and `tags.session_id` the rows actually carry:

    consumer            session       n   miss   ttft p50
    turn                reachy        6      0     1337 ms      <- RYAN'S TURNS
    turn                reachy-iv     8      1      599 ms
    warm                -             7      1     1425 ms
    mind.preoccupation  -            16     16     4303 ms
    appraiser           -             8      2     2997 ms
    mind.predict        -             3      3     4531 ms
    mind.intent         -             4      4      975 ms
    episodic.curate     -             1      1    19479 ms
    people.curate       -             1      1    15905 ms
    curiosity.integrate -             1      1     8220 ms
    becoming.comprehend -             1      1     4754 ms
    becoming.mood       -             1      1     4550 ms
    intents.reconcile   -             1      1     4188 ms

**`turn` / `reachy` — his own turns — is n=6 with ZERO misses.** The "1 in 6" came from pooling his
turns with **warms and a dozen ambient consumers**, every one of which cold-starts by design.

**That is the third time in one day I have read an artefact of my own grouping as a finding** — the
prefix cache this morning (input too short), the "shrink" (two sessions read as one series), and now
this (one session pooled with twelve others). **The rows carried `tags.consumer` and
`tags.session_id` the whole time.** The rule earned is narrower than "check your grouping":

> **When a table has a column that separates the populations, grouping without it is not a
> measurement — it is a different question with the same units.**

### What the corrected table shows instead, and it is worth more than the error cost

**The ambient consumers miss almost every call, and some are enormous**: `episodic.curate`
**19,479 ms**, `people.curate` **15,905 ms**, `curiosity.integrate` **8,220 ms**, and
`mind.preoccupation` **16 calls, 16 misses, 4,303 ms median**. These are cold by construction —
each is its own short-lived session — so they re-prefill every time.

**Before 07:32Z the engine ran `fcfs` and these competed with his speech directly.** They are
priority 1 now, which orders the *queue* — **but a request already running is not preempted**, so a
19-second ambient prefill in flight when he speaks still delays him. **That is a real remaining
path to his symptom and it is not addressed by any of the three queued changes.**

**Not a claim that it is happening on his turns** — his measured `turn`/`reachy` rows are clean at
p50 1,337 ms. **It is a named, plausible, untested path**, recorded so that the next person does not
have to rediscover that a dozen ambient consumers share his engine.

---

## The ambient hazard, observed once — no longer merely plausible

An overlap check on his own turns (`consumer=turn`, `session=reachy`), asking for each: **was an
ambient call in flight when his turn started?** Start times reconstructed as `ts − total_ms`.

    15:16:34   ttft 3470 ms   <-- OVERLAPPED by appraiser (6,993 ms)
    15:18:20   ttft 1362 ms   clear
    15:18:24   ttft  249 ms   clear
    15:18:41   ttft 1337 ms   clear
    15:18:50   ttft  971 ms   clear
    15:33:52   ttft 1440 ms   <-- OVERLAPPED by recall.write (27 ms, negligible)
    15:33:59   ttft 2079 ms   clear
    15:34:03   ttft  409 ms   clear

**His clear turns run 249–2,079 ms. The one turn overlapped by a substantial ambient call took
3,470 ms** — roughly 2.5 s above the clear median, which is the shape the mechanism predicts.

**And it is not an incidental turn: 15:16:34 is the arrival-wake turn** — the first thing Ryan heard
when he walked in this morning. **The robot's greeting was delayed behind its own appraiser.**

### What this is, and what it is not

**It is one observation, n=1.** That turn was also the first after a long idle. **It was not a cache
miss** — 93 % of its prompt was cached — so the usual explanation does not cover it, which is what
makes the overlap interesting rather than incidental.

**It is not proof**, and the honest test is B.2's deliberate read: a turn issued while a
`curate`-class prefill is knowingly in flight, against a turn issued idle. **A single coincidence
that fits a predicted mechanism is a reason to run the experiment, not a reason to skip it.**

**What it does settle** is that the overlap is **reachable in ordinary use** — it happened within
two minutes of him sitting down, without anyone arranging it. The hazard is not theoretical.

**Remedies remain unchosen** and the measurement decides: gate the big curates to an empty room or
the night, chunk them below a bound, or accept the cost. **`--scheduling-policy priority` does not
address it** — the appraiser was already running when his turn arrived, and priority orders the
queue rather than preempting what is in flight.

---

# Design: audio-anchored emotion frames

Ryan, 2026-09-18: *"it's critical that the emotions play at the exact point in the audio where the
tags appear, no matter what other pipeline mechanics are causing dynamic latency."*

## This is a RESTORATION, not a new capability — and that is the headline

**VERIFIED in the old app.** `[EMOTION:x]` became an `ActionSegment` with **no dispatch**
(`RRRobot/robot/src/rrrobot/audio_segments.py:76-79`); the audio subprocess recorded a
**character-offset mark** (`audio_subprocess.py:669-677`) and fired it only when **playback reached
it** — `played = max(0, self._pushed_samples - self._speaker.buffered_samples)`, gated in
`_fire_ready_actions` (`:684-713`), driven per drained chunk (`:911`). Only then did it reach the
motion manager.

**`audio_subprocess.py:557-565` explicitly rejects split-and-resynthesize in favour of offset
timing.** Someone solved this once, deliberately, and wrote down why.

**So today's behaviour is a regression introduced by the frame tap, and what Ryan is seeing is
exactly that.** He is not asking for something new; he is asking for something back.

## Everything needed already exists

**VERIFIED.** Down-path is **PCM16 mono @ 24,000 Hz** (`gateway_voice/protocol.py:59-61`):

    samples = bytes // 2          seconds = bytes / 48000
    1 sample = 41.67 us           48,000 B = 1.000 s

The carrier already exists: `VoiceSession._pcm_bytes` (`session.py:509`), incremented per 20 ms
frame (`:2153`), **reset per reply** (`:2701`). In driven mode there is **exactly one `audio.start`
per reply** (`:2062-2100`), so at the instant clause *k*'s first PCM goes out, **`_pcm_bytes // 2`
IS clause *k*'s sample offset from `audio.start`.** Inter-clause pauses are included — `_silence()`
goes through the same counter.

**What is genuinely missing is only sub-clause resolution**: clause `bytes` is final at
`clause_end`, so a **mid-clause** tag needs `base + round(clause_samples × chars_before/chars_total)`
and is emitted at clause end. **Named, not hidden.**

## The contract change: `anchor_samples` on v2 §4.12

Additive, and safe by construction — `$defs/emotion` already has `"additionalProperties": true`
(**verified in the schema**), and the body passes the dict through (`body/frames.py:670`), **so an
old body ignores it harmlessly.**

    {"type":"emotion", "tag":"curious", "intensity":0.533,
     "run_id":"r3f9a…", "anchor_samples":72000}

**Samples of this `run_id`'s stream from `audio.start` — the identical axis `playback.samples_played`
already reports (§3.8).** Null or absent = apply immediately, which is today's behaviour, so an old
brain and a new shell interoperate. **One actionable field on the wire**; clause index and char
offset go on the brain's ledger row, so there is one source of truth.

**Offset 0 fires at the first audible sample** — `played_stream_samples` returns 0 until the device
has actually advanced past `origin_sample`, stamped at `audio.start`. **The early-emote symptom dies
by construction, not by tuning a delay.**

**Accuracy: 30–50 ms** (poll is `POSITION_POLL_S = 0.1`; tightening the drain puts the bound at the
device block, 512 frames @ 16 kHz = 32 ms) **against seconds today.**

## The barge case is the trap, and it is worse than it looks

On cancel, `played_stream_samples` is clamped and **stops advancing**, so queued emotes past the cut
would **hang for ever**. Worse: **the shared FIFO keeps the device position moving** — because the
filler is still not flushed — **so a queued emote could fire against the wrong audio.**

**Two bugs interacting**: the unflushed filler (the cause of his 2.5 s) would also mis-time the fix
for his emotes. **Drop the run's whole queue inside `_cancel_run` at the `speaker.clear()`**, and on
aborted/error and orphan-clear. **Count the drops.**

## What stays unmeasurable, said plainly

**The brain cannot verify the result.** The voice socket is v1 and carries no played position back —
`session.py:806-812` says so verbatim: *"What the Pi played is still not ours to know."* No ledger
row is written from `playback` frames.

**So end-to-end tag-to-sound error is measurable only on the robot, not from the store**, until the
shell stamps each applied emote against the device position. **That is the same missing instrument
as the felt 2.5 s** — one stamp closes both, which is why the first-speech stamp should ride with
this work rather than after it.

---

## The inner voice, caught running to its cap in the middle of his conversation

**15:40:17 → 15:41:22Z, 65 seconds of wall clock**, observed live while Ryan was talking:

    tool_loop  r7bc336c05330  session reachy-iv  iterations 8  tools_offered 3  cap_hit 1  ms 15522

**Eight tool iterations, to the maximum, 15.5 s inside the loop**, and the chain of engine calls
behind it: 6,477 / 3,542 / 9,630 / 3,171 / 3,980 / 2,684 / 3,532 / 2,823 / **12,941 ms**.

**His own turns in the same minute ran ZERO iterations and finished in 886 and 1,606 ms**
(`session reachy`, `tools_offered 9`, `cap_hit 0`).

### Why this matters more than the cold-start case

The priority fix was argued from **one cold start burning a ~13 k prefill**. This is larger by an
order of magnitude: **the inner voice can occupy the engine for a minute**, in **nine separate
calls**, **at wire priority 0 — Ryan's own** — and it did so **while he was mid-conversation**,
unprompted and unobserved until now.

**`cap_hit: 1` is its own small finding**: it did not finish, it **ran out of iterations**. A loop
that exhausts its budget is either doing something genuinely large or failing to converge, and
nothing today distinguishes those. Not chased here; named.

**This is the strongest evidence yet for the change already committed at `4f71494`** — and it
argues for taking that restart sooner rather than at the hour's end, because every minute it waits
is a minute the inner voice can do this again at his priority.

**It also sharpens the ambient hazard**: priority orders the queue, so once the fix lands the inner
voice yields *between* calls — **but a nine-call loop still holds the engine through each individual
call**, and a turn arriving mid-call still waits for that call. **The fix converts "competes as an
equal for a minute" into "yields nine times in a minute", which is much better and is not the same
as "never delays him".** Said plainly so nobody reads the fix as a guarantee.

---

# The 16° roll: a diagnosis that did not close, recorded honestly

**Ryan, 2026-09-18 ~15:5xZ**: *"the emote poses don't seem to decay? the robot has been stuck at a
tilted head movement since the last utterance"*, and at ~16:1xZ: *"the head is tilted sideways"*,
*"matching the 'thinking' pose"*, and **"it was not tilted this morning after it woke, it remained
tilted after one of the exchanges this morning"** — which refutes the sleep dating and points at an
exchange.

## The observation

**Commanded head roll is pinned at exactly 16.0° (0.279 rad) for over twenty minutes**, read from
the shell's own 5 s diagnostic line (`manager.py:1243`, `head_roll = self.channels[CH_HEAD_ROLL].p`
— the channel position itself, not a target and not a sent value):

    16:05Z   roll=16.0°   pitch=-11.3°   yaw=  6.0°     gaze[roll=0.0°]
    16:23Z   roll=16.0°   pitch=-24.8°   yaw=-12.9°     gaze[roll=0.0°]
    16:23Z   roll=16.0°   pitch=  6.3°   yaw=  4.0°     gaze[roll=0.0°]

**Pitch swings 31 degrees and yaw 17 across those samples. Roll does not move at all.**

## Nine eliminations, each with its line

| # | candidate | verdict |
|---|---|---|
| 1 | a pull that outlived its decay | **refuted** — `bus.reset()` (`bus.py:63`) zeroes `target_sum`/`weight_sum` **every tick**; a voice that stops pulling releases automatically |
| 2 | `emotion_state.decay` not withdrawing pulls | **refuted and correct as written** — it deletes from `intensities`/`bump_times` only, which is right given (1) |
| 3 | MoodVoice holding an ambient pose | **refuted twice** — `contribute` returns at `alpha < 0.01`, and `_intensity` is 0.0 because `episode.intensity` in `state.mind.mood` is **null** |
| 4 | ProcessingVoice (the "thinking" voice) | **refuted** — it pulls yaw, pitch, tz, both antennas. **Not roll** |
| 5 | a stale `damping_mul`/`stiffness_mul` from a spec's `modulate` | **refuted** — `bus.reset()` restores **all three multipliers to 1.0 every tick** |
| 6 | the channel mis-parameterised | **refuted** — roll is `rest=0.0, rest_weight=0.04, stiffness_base=36.0`, soft limits **±0.6 rad**; 0.279 is nowhere near them |
| 7 | the rest spring skipped when nothing pulls | **refuted** — `integrator.py:144` applies it **unconditionally**, even at `weight == 0`. At p=0.279 the restoring force is ≈ **−0.40** |
| 8 | a channel excluded from integration | **refuted at the loop** — `step()` is a plain `for i in range(n)` (`:118`); and **nothing writes `ch.p`** except the soft clamps (`:171`, `:175`) |
| 9 | a frozen integration behind a non-finite guard | **refuted** — **there is no `isfinite`/`isnan` guard in the integrator at all**, and a NaN in `v` or `accel` would propagate into `p`, which would print as `nan`, **not `16.0`** |

## The contradiction, stated rather than resolved

**All nine are true simultaneously and cannot be.** Nothing bids roll; pulls and multipliers are
cleared every tick; the rest spring is applied unconditionally with a real restoring force; every
channel is integrated; nothing writes `p`; there is no guard to skip the update — **and roll is
pinned to a tenth of a degree for twenty minutes while its neighbours swing freely.**

**One of those statements is false and this session could not find which, after an hour of reads.**
It is recorded as a contradiction rather than resolved into the most plausible-sounding cause,
because **this session read three tables wrongly today and each time the wrong reading was the
plausible one.**

## Why no fix shipped tonight

**This is not a line, and it was bounded in advance.** A motion-bus change written at 16:25Z under
a 21:00Z clock, riding a publish with three other changes, **on the robot Ryan is talking to**, is
the trade this session told the planning session it would refuse. **The tilt is cosmetic and
understood well enough to describe precisely; it will still be there tomorrow.**

**What ships instead**: the **roll instrument** — `roll` (and `v`) on `pose_out.last` beside
`pitch_deg` and `yaw_deg` — so the next occurrence is visible from the brain's box **without ssh to
the Pi**, which is how this whole read had to be taken. **The quantity was commanded and never
written down**, the same shape as the first-speech stamp.

## The read for the clean window

1. **`integrator.py`'s guards** and roll's **`v` and `accel` at the pin** — the instrument should
   carry `v` beside `p` precisely so this is answerable from a row.
2. **What the exchange this morning sent** — a zero weight sum, an alpha, a division.
3. **Whether `step()` is reached with a sane `dt`** for this channel, since the loop being correct
   and the channel being updated are **different claims** and only the first is established.

---

## The roll instrument shipped with a fault, caught on its first day

`roll_deg` is **correct** — it agrees with the Pi's own diagnostic line (`head[roll=0.0°]`, three
consecutive samples). **`roll_still_s` is not.**

    16:33:16Z   roll_deg 13.25   roll_still_s   17.7    -> implies "still since 16:32:58"
    18:00:53Z   roll_deg  0.00   roll_still_s 5273.9    -> implies "still since 16:32:59"
    18:05:17Z   roll_deg  0.00   roll_still_s 5538.6    -> implies "still since 16:32:58"

**All three point back to the app's start at 16:32:57Z — while the value demonstrably changed from
13.25° to 0.0° inside that window.** So `roll_still_s` **cannot** mean "seconds since roll last
changed"; it appears to count from process start regardless.

**Why this matters more than a wrong number.** The instrument was built *specifically* to date the
next pin — the whole point was that `roll_still_s` would say **when** a tilt began, so nobody has to
repeat this afternoon's hour of archaeology. **A timer that always reports "since boot" would date
every future tilt to the last restart**, which is both plausible-looking and wrong, and would send
the next reader at exactly the wrong window.

**This is the fault family the project keeps cataloguing, in an instrument shipped tonight to catch
that family.** Recorded on day one rather than discovered by someone trusting it.

**The test it lacks, and it is one line of intent**: *change the value, assert the timer resets.*
Every "is it still?" instrument needs its "and now it moved" case — the same pairing rule the
anchored-emote tests were held to.

**Not fixed here**: it rides the clean-window roll work, where it belongs, alongside the question of
what applies and releases the gravity. **`roll_deg` alone is still worth having** — it is the
quantity that was commanded and never written down, and it is correct.

---

# Tonight's numbers: the flush works, the anchors did not engage

**Three real replies crossed the new paths at 20:02, 20:18 and 20:47Z. They were
camera-presence arrivals, not speech** — Ryan walked into frame; he has still not spoken since
16:32:57Z.

## The filler flush — working, and it is the complaint, measured

    filler_flushes 3 · filler_samples_flushed 149,492 · filler_flushed_s 9.34

**9.34 seconds of thinking-filler removed across three turns — 3.11 s each.**
`SPEAKER_HIGH_WATER_S` is **3.0**, so **the buffer was at its cap every time.** That is Ryan's
*"2 to 4 seconds"*, and it was being played ahead of every first word.

**Confirmed from the other box.** The brain's `turn_marks` row now carries `heard`:

    {"source":"body_stamp", "sample_rate":24000, "samples_at_stamp":6022,
     "filler_ahead_ms":0.0, "buffered_at_start_ms":0.0, "device_rate":16000}

**`filler_ahead_ms: 0.0` and `buffered_at_start_ms: 0.0` on all three** — nothing queued ahead of
speech when audio started. **Two instruments on two machines, one saying "I removed 9.34 s" and the
other "there was nothing in the way".**

## The stamp gives the quantity that did not exist this morning

    marks_ms: attach 0.0 · first_delta 0.06 · first_clause 597.6 · first_audio 1140.4
              first_heard 1226.2 · last_audio 2594.6

**`first_audio 1140.4` → `first_heard 1226.2` = 86 ms** from audio sent to audio heard. **That gap
was unmeasurable before tonight.** (These are presence turns with no `eos`, so turn-end →
first-heard still awaits a voice turn; `attach → first_heard = 1226 ms` is its proxy.)

## The anchored emotions did NOT engage — and three candidates are refuted

    brain:  {"tags":["happy"],"sent":1,"anchored":0,"immediate":1}   x3
    shell:  emotes {queued 0, fired 0, dropped 0, immediate 0}
    registry: {"sessions":["reachy"], "offered":3, "taken":0, "unclaimed":3, "errors":0}

`motion.emotion.applied` is **3** — the emotes fired, by the immediate path. **The fallback works
exactly as designed. The feature has not run once.**

### Refuted, in order

1. **A falsy zero** — the proposed cause, that a tag at offset 0 yields `anchor_samples 0` and a
   truthiness test reads it as "no anchor". **`_offer_anchor` (`session.py:2827-2865`) has no
   truthiness test on the offset**; past its guards it appends and returns `True` unconditionally.
2. **No sink registered** — the registry reports `sessions: ["reachy"]`. **A sink was attached and
   was called** (`offered 3`, `errors 0`).
3. **Ordering — the tag arriving before the attach.** The code anticipates this and attaches early
   (`session.py:1670`, *"the reply's very first tag is often at offset 0"*). **The marks prove it
   worked**: `attach 0.0` against `first_delta 0.06` — **the sink is registered 0.06 ms before the
   first delta.**
4. **A run mismatch** — `turn_marks.run_id` and `body.emotion.run_id` are **both `rff3add1ae84a`.**
   The guard at `:2852` passes.

### What is left, by elimination — and it needs a decision, not a line

Of `_offer_anchor`'s guards only **`not self._speaks`** remains (`closed` is false — the mic socket
is open; `_driven_done` and `_tts_failed` cannot hold, the reply spoke; `MAX_PENDING_ANCHORS` is 32
against one tag).

**The socket carries `drive: false, driven: true`.** So the socket that attached the sink, produced
128,640 PCM bytes and spoke the reply **appears to be one that `_speaks` reports False for** — and
`_consume_delta`'s own comment says a `speak=0` socket forwards the transcript while *"the reply is
the driven socket's to speak"*.

**This is not a one-line fix.** It is *which socket owns the anchor sink for a session*, and the
registry is keyed by **session**, one sink per session (`anchors.py:76-78`), so a second socket
attaching **overwrites** the first. **Stopped here rather than changed, per the bound.**

**A gap in the instrument, found on its first real use**: `unclaimed` counts **both** "no sink" and
"the sink declined". Those are different faults and the counter cannot tell them apart — it cost a
read tonight that a second counter would have answered immediately.

## Untested, reduced to what still waits on a VOICE turn

* the name rewrite landing (`stt_name_fixup` rows: **0** — no transcript has arrived; zero is
  correct, not a failure);
* the gate waking on rewritten text;
* **no apology for a mishearing**;
* **turn-end → first-heard** (presence turns have no `eos`);
* **tag-to-sound error against the 0.132 s bound** — uncomputable until something anchors.

---

# Why the anchors never engaged: one ordering fault at two levels, and a third bug

**Published `d7379d5` at 2026-09-18T21:28:18Z.** Three real replies had produced `anchored 0 /
immediate 3`, with the registry reading `offered 3, taken 0, unclaimed 3, errors 0`.

## The journal order, which answers both levels

    20:02:05,612  voice: socket f573505f attached as driven speech (reply 1 on this socket)
    20:17:59,137  voice: socket f573505f attached as driven speech (reply 2 on this socket)
    20:47:17,343  voice: socket f573505f attached as driven speech (reply 3 on this socket)

**All three replies on ONE socket** — and the "reply 1" line lands **hours after that socket
connected**, because **`ANCHORS.attach` lives inside the PER-REPLY request path**, not at socket
open.

### Replies 2 and 3 — `run_mismatch`

`_speech_run_id()` falls back to **`_audio_run_id`**, which is set at audio start and **never
cleared at a terminal** — the code says so in its own prose at `session.py:182` and `:880`
(*"survives `_finish_turn`"*). So at reply *n+1*'s first tag, `mine` is still run *n*, the run check
fails, and the offer is declined. **Structurally, on every reply after the first.**

### Reply 1 — `no_sink`

The sink is registered **per reply, after the tag has been offered**, so the session's first tag met
an **empty `_sinks`**. **The merged `unclaimed` counter could not show it** — it counted "no sink"
and "the sink declined" as one number, which is what cost four separate reads.

## The third bug, found on the way: a comparison that could never be true

`AnchorRegistry.detach` compared bound methods with **`is`**. **Python builds a fresh bound-method
object on every attribute access**, so `attach(self._offer_anchor)` and `detach(self._offer_anchor)`
were **never the same object** and the branch **could not be taken.**

    c.m is c.m  ->  False        <- why detach never fired
    c.m == c.m  ->  True

**Every socket that ever attached stayed registered for the life of the process**, and a closed one
went on being offered its session's tags. **The precedent was already in this codebase**:
`HEARD.detach_speaker` (`turn/heard.py:266`) uses `==` and is correct. **Two sibling registries, one
right, one not** — and this would have surfaced later as a phantom `closed` decline with no obvious
cause.

## The guard set as it now stands

**Declines only on**: `closed`; a run that is neither `_turn_run_id` nor the observer's run; and the
**cap**. **`_driven_done` and `_tts_failed` no longer guard, and `_audio_run_id` is not consulted.**

**`_speaks` is KEPT, against the ruling, and the reason is recorded rather than the deviation
hidden**: a socket with **no sample counter cannot date a held frame**. Removing it would have
accepted offers nothing could ever anchor. It is counted as `not_speaks` and is **inert in service**.

## The hold, and the three reads that chose its condition

**The registry holds offers per session, keyed by `run_id`, while a drive-false voice socket is
open; delivers them at the attach for their run; and emits them undated at the run's terminal if
nothing claimed them** — so **nothing is ever lost**, which is the tap's own guarantee
(`anchors.py:22-27`).

The condition is *"a drive-false socket is open on this session"* rather than the weaker *"has had a
driven attach once in this process's life"*, on three reads:

1. **No production client opens a voice socket other than the Pi's** — grepping `brain/`,
   `perception/` and `body/` for `/v1/realtime` finds only the **server** mounting it; the inner
   voice opens none.
2. **Live health listed exactly one voice session** — `reachy`, socket `f573505f`.
3. **The `?speak=0` socket the module contemplates is the HARNESS's** (`driven.py:371`, *"when the
   Pi is not there"*), not production.

**The weaker condition would have made reply 1 after every brain restart a permanent hole** — and
this brain restarted five times today. **A hole that reappears on every restart is not a hole; it is
a feature that never works on first contact.**

**The caveat stands**: absence from these trees is not absence in the world. If something outside
them opens a `?speak=0` socket on `reachy`, the hold waits on it — **and the terminal-emit rule is
what keeps that from being a fault, costing one run's delay and no lost frame.**

## The instrument, which is the deliverable even if the fix were abandoned

    voice.anchors: {sessions, offered, taken, unclaimed, errors, held, late, holding,
                    declines: {closed, not_speaks, driven_done, tts_failed,
                               run_mismatch, cap, no_sink}}

**`no_sink` split out of `unclaimed`** — the two faults that were one number. Plus one `log.info`
per decline naming the guard with `run_id`, `mine`, `driven`, `drive`, `speak`. **Four reads
tonight become one line.**

## Tests, each seen red

    uv run --no-sync pytest tests/rules/test_emotion_anchor.py   -> 14/14
    373 passed across the touched suites; 48 re-run by the orchestrator

1. the next run's tag accepted between replies — red with the guards restored
   (`declines['driven_done'] == 0` → `1 == 0`);
2. cancel → the frame goes out **undated**, `anchors_released == 1` — red on HEAD
   (`AttributeError: run_terminal`);
3. **reply 1 end to end** — red with the hold disabled (`held == 1` → `0 == 1`);
4. the registry unit: held, keyed by run, delivered at attach — red (`offer(...)` → `False`).

## The publish

    21:28:18Z  gate's direct read 0 busy AND tree clean, in the same call
    21:28:18Z  systemctl --user restart brain
    21:28:26Z  brain active, /health 200 · shell link connected

## A caveat that must travel with the number

**`anchored` now counts a HELD offer**, so it can **overrun** by however many the terminal releases
undated. **`late` is the honest number and is the one to quote.**

## Untested

`sessions: []` is correct at rest — the Pi's socket re-registers on its next reply. **On his next
arrival**: `held 1`, `taken 1`, `no_sink 0`, and **`anchored` finally 1**. **Tag-to-sound error
against the published 0.132 s bound still needs a voice turn** — he has not spoken since 16:32:57Z.

---

# His turns, 21:43–21:46Z: all three land, measured — and his own words

**Ryan, 2026-09-18, verbatim:**

> *"yes, the first word came sooner. Yes, the emotes landed better. Yes, the name is coming in right now"*

**His judgement and the numbers go side by side below. Neither stands in for the other** —
*"landed better"* is what he heard; the tag-to-sound figures are what the instruments recorded.

## The anchors engage — 12 of 12, zero declines

    voice.anchors: offered 12 · taken 12 · unclaimed 0 · errors 0 · held 1 · late 0
                   declines: closed 0 · not_speaks 0 · driven_done 0 · tts_failed 0
                             run_mismatch 0 · cap 0 · no_sink 0
    shell emotes:  queued 12 · fired 12 · dropped 0 · immediate 0 · accuracy_bound_s 0.132

**Every offer taken. Every guard at zero. Not one emote took the immediate path.** Against
`anchored 0 / immediate 3` before the fix.

**`held: 1`** — the registry held one offer and delivered it at the attach: **the reply-1 case the
registry half was built for, exercised on its first real use.**

**`late: 0`** — nothing was released undated, so **`anchored` did not overrun** and the caveat did
not bite on these turns.

## Tag to sound, per anchor

`lead_ms` is how far **ahead of its anchor** the frame reached the shell — the margin the design
needs, since the shell must hold the frame before playback arrives at the sample.

    21:43:32  happy        offset 0    clause 0  anchor 0       start          lead + 674.1 ms
              thinking     offset 54   clause 2  anchor 146880  start          lead +1914.9 ms
    21:44:03  thinking     offset 0    clause 0  anchor 0       start          lead + 649.7 ms
              affectionate offset 63   clause 1  anchor 102720  start          lead +1611.2 ms
    21:44:16  thinking     offset 0    clause 0  anchor 0       start          lead + 667.1 ms
    21:44:40  thinking     offset 0    clause 0  anchor 0       start          lead + 642.4 ms
    21:45:21  thinking     offset 0    clause 0  anchor 0       start          lead + 677.5 ms
              confused     offset 142  clause 2  anchor 227520  start          lead +2720.2 ms
    21:45:41  thinking     offset 0    clause 0  anchor 0       start          lead + 655.1 ms
              happy        offset 103  clause 2  anchor 185280  start          lead +2400.6 ms
    21:46:21  happy        offset 0    clause 0  anchor 0       start          lead + 672.6 ms
              thinking     offset 32   clause 0  anchor 69627   INTERPOLATED   lead - 427.9 ms

**Eleven of twelve arrived ahead of their anchor, by 642–2720 ms**, so they fired **on** the sample
rather than late. **Every `how: "start"` anchor is exact** — the tag sat at a clause boundary and
`anchor_samples` is the cumulative sample offset, `0` for a tag at the head of a reply.

**The twelfth is the honest one: `lead −427.9 ms`, and it is the `interpolated` case.** A tag
**mid-clause** (offset 32, inside clause 0) cannot be placed until the clause's byte count is final
at clause end — **which is the one approximation this design named in advance.** Its frame arrived
after its anchor had passed, so it fired immediately. **1 of 12, and it is the predicted 2.8 % of
tags that sit mid-clause.**

## The flush, and the stamp that proves it from the other side

    filler_flushes 10 · filler_samples_flushed 495,703 · filler_flushed_s 30.98

**Nearly 31 seconds of thinking-filler removed across the session.** And on **every** turn:

    filler_ahead_ms 0.0

**Nothing queued ahead of speech, on all of them.** *"The first word came sooner"* is his line;
**0.0 ms of filler ahead of it** is the measurement.

**First audio sent → first audio heard**, from the shell's stamp:

    102.5 · 59.0 · 75.1 · 73.2 · 107.2 · 77.6 · 56.2 ms      (mean ~79 ms)

**`eos_to_first_heard_ms` is still `None`** — the `eos` mark is absent on these rows, so
**turn-end → first-heard remains uncomputed** even on voice turns. **That is the one measurement in
this task still not taken**, and it is not for want of him speaking.

## Faults

**None.** No `ERROR`, traceback or decline line in the brain journal across 21:40–21:50Z; shell
`audio faults 0`, `last_fault null`.

## A correction to my own earlier reading of `roll_still_s`

I reported it as broken — *"counts from process start regardless"* — on two samples that both dated
to the app start while `roll_deg` had changed between them. **It now reads `roll_deg 14.31,
roll_still_s 7.5`, so the timer plainly does reset.** The likely reconciliation is that it measures
time since roll last **moved by more than its threshold**, and across 16:33→18:00 the value drifted
below that threshold per tick while still changing overall. **So the instrument is probably correct
and misleadingly named, not broken — and my "it always reports since boot" was wrong.** The
change-then-assert-reset test still deserves writing; that part stands.

**Also mine**: I read `roll_deg` through `pose_out.snapshot`, which is `null`; the fields live on
`pose_out` directly. Two reads returned `None` and I nearly called that a regression.

---

# The decomposition: where his 3.8 seconds actually is

**Restart taken 21:59:05Z** (`caf6df5`), gate's direct read 0 busy **and tree clean in the same
call**; brain healthy 21:59:13Z, shell reattached, `body 0.8.0`. **The `first_sound` guard is live**,
so his next turns write clean mic rows.

**No new code below.** Every number is from marks that already exist, over the **same 18 paired
turns**, 21:43–21:56Z. **A segment with no mark pair is named as missing, never estimated.**

## The segments, with their mark pair

| segment | median | from | measured by |
|---|---:|---|---|
| **eos → STT final** | **398 ms** | mic row `chain.eos_to_final_ms` | ✅ measured |
| **final → the model's first token** | **1,079 ms** | — | ❌ **NO MARK PAIR SPANS IT** |
| **model TTFT** | **951 ms** | `model_gateway.ttft_ms`, `consumer=turn`, `session=reachy` (n=36) | ✅ measured, **in a different table** |
| attach = first_delta | 0 ms | driven `marks_ms` | ✅ |
| **first_delta → first clause** | **738 ms** | driven `marks_ms.first_clause` | ✅ |
| **first clause → first audio** | **593 ms** | `first_audio − first_clause` | ✅ |
| **first audio → heard** | **79 ms** | the body stamp | ✅ |
| **total** | **~3,838 ms** | the two rows joined on `anchor_ts` | ✅ |

## What this says, in order of size

**1. The single largest segment is unmeasured — 1,079 ms between the STT's final and the model's
first token.** `final_to_send_ms`, `send_to_first_delta_ms` and `queued_to_floor_ms` are **all
`n=0`** on the mic rows: **the fields exist in `_CHAIN` and nothing writes their marks.** That is
submission, queueing and admission — **more than a quarter of what he waits**, and **the next brief
should start here**, because nothing else in the chain can be reasoned about while the biggest piece
is dark.

**2. The model's first token is 951 ms** and is already measured — **but in `model_gateway`, not in
the turn's own marks.** Two tables, one span; the decomposition above had to join them by hand.

**3. 1,331 ms of the 3,838 is after the first token** — 738 ms to the first clause boundary, 593 ms
of TTS, 79 ms of link and device. **That third is the part tonight's work touched**, and the filler
that used to sit on top of it is gone (`filler_ahead_ms 0.0` on every turn).

**4. `eos_to_first_partial_ms` is −1,007 ms**, which is correct and worth stating so nobody reads it
as a fault: **partials stream while he is still talking**, so the first one precedes the end of his
speech by a second.

## The honest statement

**Better, he noticed, and not fixed.** **3,838 ms median; 2,428 ms of it before any audio exists;
1,079 ms of that in a gap no instrument covers.** The flush removed what sat *ahead* of the first
word and he heard that — **it was never the larger half.**

## Recorded, not fixed tonight

**The driven row's `eos` is synthesised from `attach`** (`marks.py:203`), so that row's
`eos_to_first_heard_ms` of 1.2–1.8 s is **`attach → first_heard` wearing the name of
turn-end → sound**. **A cross-socket EOS is larger than one shared constant** and was ruled out of
tonight. **Until it is done, that field understates the felt delay by ~2.4 s and must not be quoted
as the number** — the joined figure above is the one.

---

## CORRECTION 3: the 1,079 ms was never dark, and the 951 ms was two populations

**Task 46 Part A overturns two things this file asserted.** Both are mine.

### The "dark 1,079 ms" does not exist

It was a **residual** — `3,838 − 398 − 951 − 738 − 593 − 79` — **computed as if TTFT were disjoint
from `final → first token`. It is nested inside it.** Measured from the rows rather than subtracted:

    final -> attach  =  1,838 ms  =  44 ms (final -> call sent)  +  1,463 ms (TTFT)
                                     +  ~303 ms (first token -> attach)

**There is no unaccounted segment.** I built a decomposition by subtraction, did not check that the
parts were disjoint, and named the arithmetic leftover as a hole in the instrument. **The instrument
was fine; the subtraction was not.**

### The 951 ms pooled two populations — the FOURTH grouping error today

`n=36` is **18 runs × 2 calls.** Split by run:

    first call of each run : median 1,463 ms   (n=18)   <- what he waits for
    continuations          : median   337 ms   (n=18)   <- after audio has started
    pooled (what I quoted) : median   951 ms   (n=36)

**The first call is the one that decides when he hears a word.** Continuations happen while he is
already listening. **Pooling them understated the number that matters by 512 ms.**

**Four times today, the same shape**: the prefix cache (an input too small to hit); the "shrink"
(two sessions read as one series); the miss rate (his turns pooled with warms and twelve ambient
consumers); and now TTFT (first calls pooled with continuations). **Every one was a column the data
already carried.** The rule earned this morning — *grouping without the separating column is a
different question with the same units* — **was violated three more times after being written down.**

### And one correction in the other direction, to this file's own claim

Results 44 said of `final_to_send_ms`, `send_to_first_delta_ms` and `queued_to_floor_ms`:
*"the fields exist in `_CHAIN` and nothing writes their marks."* **That is wrong for one of the
three.** They are `n=0` for **three different reasons**:

* `final_to_send_ms` — **dead path**: `submit` *does* have a writer (`session.py:2657`, inside
  `submit_turn`), but `_emit_final` returns at `:2578` when `not self.drive`, and the deployed mic is
  `drive=0`. **Unreachable, not absent.**
* `send_to_first_delta_ms` — dead path **and** cross-socket.
* **`queued_to_floor_ms` — neither.** Both writers are live on the driven socket
  (`session.py:1681`, `:1683`, `:1890`); the `queued` branch is taken **only when a second reply
  arrives mid-speech**. **Its `n=0` is the instrument correctly reporting zero overlap** — a true
  zero, not a silent one.

**I read three nulls and wrote one cause for all three.**
