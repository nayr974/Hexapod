"""Task 10 Part D: decode paced to speech, and the knobs that turn it on.

`REWRITE-PLAN.md` 6.1, last of the "re-derive differently" bullets: "The
reply's own decode yields to its speech ... Decode at 7 to 11 tok/s outruns
speech at about 3 tok/s, so the brain does not need the whole reply early.
Task 10 measures decode in sentence-sized bursts paced to playback against
continuous decode; if it holds first audio and removes the underruns, it
becomes the rule."

This module is the *mechanism*, not the decision. It holds three things and
no state machine:

1. **`PacingConfig`** -- the knobs, read from the environment.
   `turn.decode_pacing` is `BRAIN_DECODE_PACING` and it defaults to `off`, so
   nothing here runs unless it is asked for. **Four values:**

   * `off` -- one streaming request at `BRAIN_MAX_TOKENS`. The path since
     task 08, byte for byte.
   * `paced` -- sentence-sized bursts (`BRAIN_PACING_BURST_TOKENS`), each
     issued when the unspoken buffer has drained under
     `BRAIN_PACING_BUFFER_S` of speech.
   * `paced_first_clause` -- the same, except that burst 1 is small
     (`BRAIN_PACING_FIRST_BURST_TOKENS`, 24, extended once up to
     `BRAIN_PACING_BURST_TOKENS`) and is cut at the **first clause boundary**,
     and burst 2 waits not for the buffer but for the speaker to report that
     the **first audio frame has been sent** (`note_first_audio_sent`). From
     burst 2 on it is `paced` exactly. The mode exists because the opening
     clause is the whole of the robot's first-audio latency: everything after
     it can be decoded while the Pi is already talking.
   * `first_clause_hold` -- task 11 Part F, the planning peer's mode, and the
     only one that is not a burst loop. **Exactly two requests.** Request 1
     **ends at the first clause itself**: it is issued with
     `BRAIN_PACING_BURST_TOKENS` as a *ceiling* and the engine ABORTS it --
     closes the stream, which disconnects the HTTP response, which is how vLLM
     is told to stop generating -- on the delta that completes the first
     clause boundary. Decode is then HELD until the voice gateway marks the
     first audio chunk sent, with a safety cap
     (`BRAIN_FIRST_CLAUSE_HOLD_MAX_S`, 4 s); then request 2 runs to the end of
     the reply cap in one go, with no pacing after it. It is `paced_first_clause`
     with the buffer loop deleted: the same first-audio win, none of the
     per-burst re-prefill that task 10's addendum priced ("the cache holds, but
     in blocks").

     **Why request 1 is aborted and not merely cut afterwards.** Part F
     measured the first version of this mode, which decoded the whole 40-token
     burst and cut the clause out of it post hoc: at the 6-7 tok/s this box
     decodes at, 40 tokens is about 6 s, while the TTS needs about 3.3 s from
     the clause to the first audio frame, so the first audio had *already*
     gone out before the hold began and `hold_s` was 0.000-0.753 s. "The mode
     did not hold decode; it just split every reply into two full-prefix
     requests. If the idea is to be retried, the lever is the size of request
     1, not the wait." (`docs/results/11-brain-slice-2.md`, Part F
     Measurement.) The abort makes request 1 the clause and nothing more.

     **Why the boundary is found here and not with a stop string.** vLLM 0.28.0
     accepts both `stop` and the `min_tokens` extra (verified against this
     box's `/openapi.json`, task 11 Part F), but neither can express the
     boundary the *speaker* uses: `ClauseCutter._first_boundary` takes a clause
     mark only after `FIRST_CUT_MIN_WORDS` = 8 words and only when whitespace
     follows it, and `min_tokens` masks EOS and `stop_token_ids` -- not stop
     strings -- so a `,` two tokens in would still end request 1. A stop
     string is also removed from the output unless `include_stop_str_in_output`
     is set, which would hand the TTS a clause with its punctuation missing.
     So `cut_at_first_clause` is applied incrementally to the deltas as they
     arrive -- the same rule, in the same module, as the speaker's own first
     cut -- and the first boundary ends the request.

     **The fallback**, `BRAIN_FIRST_CLAUSE_ABORT=0`: request 1 is issued at
     `BRAIN_FIRST_CLAUSE_REQUEST1_TOKENS` (16, about half a clause more than
     the eight-word floor needs) and cut post hoc, exactly as the Part F
     version did, with no abort. It exists because an abort that the engine
     did not take cleanly -- a request left running, an error in the engine
     log, a continuation that stalls -- must have a knob that turns it off
     without turning the mode off. The ledger's `abort_used` says which path
     a turn actually took.
2. **`SpeechProgress`** -- the "unspoken text buffer" as a number the run
   engine can read. Task D's threshold is "6 s of speech at the measured
   15 chars/s", and the only honest way to know how much speech is still
   owed is to compare what has been *emitted* as reply text with what has
   had its *audio sent to the Pi*. The voice session owns both sides of
   that: it sees every `assistant_delta` on the hub and it is the thing
   that writes PCM frames down the socket. So the voice session updates
   this object and the engine only reads it.
3. **`cut_at_sentence_end`** and **`cut_at_first_clause`** -- the post-hoc
   truncation of a burst, using the *same* boundary rules the TTS adapter
   cuts clauses with (`gateway_voice/tts.py`, `ClauseCutter`). Imported,
   never re-spelled: a second copy of "what ends a sentence" is a bug waiting
   for a decimal point.

   **Which knob governs which opening** (task 29 Part A). Two cutters can
   decide a reply's FIRST clause and they are not the same object:

   * The turn engine's, here. `cut_at_first_clause` cuts the opening in
     `paced_first_clause` and `first_clause_hold`, and in the hold mode the
     boundary it finds also ABORTS request 1 -- so on the robot's own
     `first_clause_hold` path this is the cut, and the session cutter only
     ever sees clauses after it. Its floor is `BRAIN_FIRST_CLAUSE_MIN_S`,
     seconds, through `PacingConfig.first_clause_min_chars`.
   * The voice session's (`gateway_voice/session.py`, one `ClauseCutter` per
     run). It cuts its own opening on any path where the engine did not --
     drive-mode sockets and every mode other than `first_clause_hold`. Its
     floor is fd29951's `BRAIN_VOICE_TTS_FIRST_CUT_MIN_CHARS`, characters.

     **Task 30 Part C**: on the one path where the engine DID cut it -- a
     driven socket under `first_clause_hold` -- the session cutter no longer
     takes that floor alone. It takes `PacingConfig.first_cut_min_chars`,
     which is the larger of the two, so the engine's seconds reach the
     session and one knob sets both cutters. Run `rbca4b25d2703` is why: the
     engine cut a 51-character head and the session re-cut it to `"Ryan."`.

   Task 28 set the second one and measured the first one's opener coming back
   at 7 characters three runs out of three: the knob was real, the path was
   not. `brain.env` sets the turn engine's.

   **What the floor COUNTS** (results 29). Both cutters are the same object --
   `cut_at_first_clause` builds a `ClauseCutter` -- and that object now
   measures a candidate head with `spoken_len`: `parse_tags` plus the
   whitespace strip `_cut` applies when it emits the clause. The engine cuts
   RAW model text, so measuring its length was measuring tags: run
   `r9823dacd9764` counted 78 characters into a floor and handed the speaker
   15, 63 of them tags and whitespace and 18 of them one `[EMOTION:thinking]`.
   Tags buy no audio, so they buy no floor. `decode_pacing` carries both
   numbers (`first_clause_chars`, `first_clause_spoken_chars`) so the gap is
   readable from one row.

**The deadlock this module used to have.** Task 10 Part D's paced arm hung on
turn 3 of ten (`bench/10/runs/d-paced/BLOCK.md`): the release threshold is
`buffer_s x chars_per_s` = 90 characters at the defaults, but the speaker's
`ClauseCutter` holds text with no sentence mark in it up to
`LATER_CUT_MAX_CHARS` = 200 characters before it forces a cut, and text inside
the cutter is *emitted* and not *spoken*. The engine waited for the cutter and
the cutter waited for the engine. The fix is `SpeechProgress.set_flush` /
`request_flush`: the speaker registers "cut what you are holding and speak it",
and the engine calls it from the wait as soon as a whole poll interval passes
with the buffer not draining. The alternative -- flooring the threshold at
`LATER_CUT_MAX_CHARS / chars_per_s`, 13.3 s at the defaults -- was rejected:
it removes the deadlock by removing the pacing.

**Degrading to continuous.** A brain with no voice socket attached -- a
text-only `/robot` turn, the conformance client, the prefix warm -- has no
`SpeechProgress` for its session, so there is nothing to pace against.
`paced` in that case *is* `off`: the engine takes the continuous path, and so
does `first_clause_hold` -- a hold on an audio frame nobody is going to send
would be a 4-second pause in front of nothing. That is deliberate. Pacing
exists to stop the reply outrunning the speaker; with no speaker there is
nothing to outrun, and a turn that waited on a buffer that never drains would
simply hang.

**What the voice gateway calls** (task 10 Part C.2 / D; the hook ships here so
the wiring stays small):

    from ..turn.pacing import PROGRESS, SpeechProgress

    # once per SESSION, in `driven.RunObserver.start()` -- while any voice
    # socket on the session is open, not while one socket is speaking, because
    # the Pi opens one socket per reply and a hook that came and went with it
    # was never there when a run started:
    self.progress = PROGRESS.attach(self.session_id, SpeechProgress())
    #    ... and PROGRESS.detach(...) when the last socket closes

    # per turn, on the session's `user_message_ack`:
    self.progress.reset()

    # in _on_delta(), after parse_tags, on the speakable text:
    self._progress.note_emitted(speech)

    # in _speak(), once the clause's audio (and its pause) has gone out:
    self._progress.note_spoken(item.text)

`note_emitted` takes the text *after* the tag and cue strip, because
`[EMOTION:curious]` is never spoken and must not be counted as speech owed.
`note_spoken` is credited per clause, when the clause's frames have been
handed to `send_bytes`; that is the coarsest the accounting gets (a clause
is 1 to 4 s at 15 chars/s) and it is the point at which the bytes are the
Pi's problem, which is what "sent" means here.
"""

from __future__ import annotations

import dataclasses
import logging
import math
import os
import threading
from collections.abc import Callable, Mapping

from ..gateway_voice.tts import SENTENCE_MARKS, ClauseCutter

log = logging.getLogger(__name__)

__all__ = [
    "DEFAULT_BUFFER_S",
    "DEFAULT_BURST_TOKENS",
    "DEFAULT_CHARS_PER_S",
    "DEFAULT_FIRST_BURST_TOKENS",
    "DEFAULT_FIRST_CLAUSE_AUDIO_MS_FIXED",
    "DEFAULT_FIRST_CLAUSE_AUDIO_MS_P5_RESIDUAL",
    "DEFAULT_FIRST_CLAUSE_AUDIO_MS_PER_CHAR",
    "DEFAULT_FIRST_CLAUSE_MIN_S",
    "DEFAULT_HOLD_ABORT",
    "DEFAULT_HOLD_FLUSH_STALL_ONLY",
    "DEFAULT_HOLD_MAX_S",
    "DEFAULT_HOLD_RELEASE",
    "DEFAULT_HOLD_REQUEST1_TOKENS",
    "DEFAULT_EARLY_CONTINUATION",
    "DEFAULT_EARLY_CONTINUATION_LEAD_S",
    "DEFAULT_CONTINUE_EVERY_CLAUSE",
    "HOLD_RELEASE_AT_CUT",
    "HOLD_RELEASE_AUDIO",
    "HOLD_RELEASE_CAP",
    "HOLD_RELEASE_NO_SESSION",
    "HOLD_RELEASE_SHORT_CLAUSE",
    "MODE_FIRST_CLAUSE_HOLD",
    "MODE_OFF",
    "MODE_PACED",
    "MODE_PACED_FIRST_CLAUSE",
    "PROGRESS",
    "RELEASE_EVENT",
    "RELEASE_MODES",
    "RELEASE_POLL",
    "PacingConfig",
    "SpeechProgress",
    "SpeechProgressRegistry",
    "cut_at_first_clause",
    "cut_at_sentence_end",
]

#: `turn.decode_pacing`. `off` is the continuous path; the other two pace.
MODE_OFF = "off"
MODE_PACED = "paced"
#: The addendum's third arm: burst 1 ends at the *first clause* boundary and
#: burst 2 waits for the first audio frame to have been sent, rather than for
#: the unspoken buffer. Everything after burst 2 is `paced` exactly.
MODE_PACED_FIRST_CLAUSE = "paced_first_clause"
#: Task 11 Part F: one clause, a hold on first audio, one continuation. Two
#: requests and no buffer loop. `engine._stream_first_clause_hold`.
MODE_FIRST_CLAUSE_HOLD = "first_clause_hold"
#: The two modes that take the burst loop, in the order they were added.
#: `first_clause_hold` is NOT one of them: it has its own path.
PACED_MODES = (MODE_PACED, MODE_PACED_FIRST_CLAUSE)
#: Every value `BRAIN_DECODE_PACING` accepts. Anything else reads as `off`.
MODES = (MODE_OFF, *PACED_MODES, MODE_FIRST_CLAUSE_HOLD)

#: Why the `first_clause_hold` hold ended, on the ledger row.
HOLD_RELEASE_AUDIO = "audio_sent"
HOLD_RELEASE_CAP = "cap"
HOLD_RELEASE_NO_SESSION = "no_session"
#: BRIEF 675: there was no hold. Clause 0 is too short to cover request 2's
#: lead (`PacingConfig.continues_at_cut`), so request 2 left at the cut.
HOLD_RELEASE_SHORT_CLAUSE = "short_clause"
#: BRIEF 675b: there was no hold, and clause 0 was NOT short: every clause 0
#: starts request 2 at its cut (`DEFAULT_CONTINUE_EVERY_CLAUSE`). Kept apart
#: from `short_clause` so a row still says which side of 675's 21 characters
#: the opener fell on.
HOLD_RELEASE_AT_CUT = "at_cut"
#: BRIEF 680: there was no hold and no request 2. Request 1 was not aborted at
#: clause 0's cut; it read on and the cutter took every clause from the one
#: stream (`PacingConfig.one_request`).
HOLD_RELEASE_ONE_REQUEST = "one_request"

#: HOW the `first_clause_hold` hold notices the first audio, which is a
#: different question from WHY it ended (`HOLD_RELEASE_*` above).
#:
#: `poll` is the shipped behaviour and the one task 11's addendum measured:
#: the wait sleeps `PACING_POLL_S` (0.25 s) at a time and reads
#: `first_audio_sent` on each pass, so the continuation is submitted up to one
#: poll interval after the audio actually went out. That interval is not a
#: guess -- `bench/11/addendum/runs/first_clause_hold/ledger-audit.txt` puts
#: request 2's start **0.046-0.246 s after** the `first_audio` mark (p50
#: 0.213) on all NINE of the arm's aborted requests, which is the whole of it.
#:
#: `event` keeps the same poll (the cap, the `no_session` check and the
#: speaker's flush nudge all still need it) and additionally wakes the sleep
#: the moment `note_first_audio_sent` fires, so the continuation is submitted
#: on the mark instead of after it. Nothing else about the mode changes: the
#: hold still ends on audio, still ends at the cap, and no work is moved
#: EARLIER into the window where the TTS is synthesising the opening clause.
RELEASE_POLL = "poll"
RELEASE_EVENT = "event"
RELEASE_MODES = (RELEASE_POLL, RELEASE_EVENT)

#: "about one sentence" (task 10 Part D). Qwen3 averages a little over two
#: characters a token in English prose, so 40 tokens is ~90 characters, which
#: is one sentence of the reply template plus its trailing space.
DEFAULT_BURST_TOKENS = 40
#: "6 s of speech" -- the unspoken buffer the next burst is issued under.
DEFAULT_BUFFER_S = 6.0
#: Task 09's measured speaking rate, `docs/results/09-...md` Part D.
DEFAULT_CHARS_PER_S = 15.0
#: `paced_first_clause`: the opening burst, sized to "about the first clause"
#: rather than about a sentence. It is a ceiling, not a target -- the burst is
#: truncated post-hoc at the first clause boundary and the remainder is
#: carried -- and it is extended once, up to `burst_tokens` in total, when the
#: model has not reached a boundary yet.
DEFAULT_FIRST_BURST_TOKENS = 24
#: Task 29: the opening clause's floor, **in seconds of speech**, for the
#: clause the turn engine cuts (`cut_at_first_clause`, `paced_first_clause`'s
#: burst 1 and `first_clause_hold`'s request 1). 0.0 is today's behaviour,
#: byte-identical, until `BRAIN_FIRST_CLAUSE_MIN_S` sets it.
#:
#: WHY SECONDS AND NOT CHARACTERS. Task 28 shipped the same floor on the
#: *session* cutter as a character count (`FIRST_CUT_MIN_CHARS`,
#: `BRAIN_VOICE_TTS_FIRST_CUT_MIN_CHARS`) and task 29's brief retires that
#: spelling for this path: "A fixed character count is also a race: run 1 of
#: `elicit-min20` waited 1,594 ms on Tier A's continuation against the 1,540
#: ms that 20 characters buys at the worst measured playback rate, and the
#: continuation's tail lengthens with every sample. The floor is expressed as
#: time." What the floor has to cover is a WAIT -- the hold, plus the
#: continuation's first token, plus one synthesis -- and a wait is seconds.
#: The characters are only how the cutter, which is looking at text before any
#: audio exists, spends them: `first_clause_min_chars` is the one place that
#: conversion happens, and results 29 makes that conversion the fit's affine
#: form at its p5 lower bound rather than a fixed chars-per-second rate.
DEFAULT_FIRST_CLAUSE_MIN_S = 0.0
#: **Results 29, fitted 2026-09-11 over 833 clauses** of one day's `tts_trace`
#: (characters already through `parse_tags`, audio from
#: `bytes / (24000 * 2) * 1000`): the opening clause's audio is AFFINE in its
#: spoken characters, not proportional to them.
#:
#:     audio_ms = 697.80 + 60.146 * spoken_chars
#:     residuals: p5 -913.9, p50 -38.5, p95 +1405.5, sd 840.0, chars 1..196
#:
#: The fixed term is the lead-in and the trailing pause -- audio every clause
#: pays for whatever it says, and a five-character clause is nearly all of
#: it. It is what results 28 recorded as "a 2.8x varying
#: exchange rate" -- 5 chars -> 999 ms -> 199.7 ms/char (recorded 192), 63
#: chars -> 4,487 ms -> 71.2 ms/char (recorded ~77). The rate was never
#: varying; it is `a + b*n` read as if it were `b*n`, which is why
#: `BRAIN_PACING_CHARS_PER_S` is retired FROM THIS PATH (it still sizes the
#: burst loop's unspoken buffer, `SpeechProgress.unspoken_seconds`, and is
#: still on the `decode_pacing` row).
#:
#: **PROVENANCE, and when these three stop being true.** They are ONE DAY'S
#: FIT -- 2026-09-11, 833 clauses -- ON ONE MODEL AND ONE TTS ENGINE. They are
#: a measurement of how many milliseconds of audio one spoken character buys
#: from *that* voice saying *that* model's prose, not a property of speech, and
#: they MUST BE RE-FITTED WHENEVER EITHER CHANGES: a different Tier A model or
#: a prompt change that moves the reply template (which moves the character
#: distribution `a` is estimated from), or a different TTS engine, build,
#: voice, seed, `instruct` string or sample rate (which move `b`, the speaking
#: rate, and `a`, the lead-in and trailing pause). Until they are re-fitted
#: after such a change the floor is converting with somebody else's numbers,
#: which is the failure mode task 28 shipped in a different spelling.
#:
#: The command, read-only against the live store::
#:
#:     uv run python bench/30/gx10-1/refit_clause_audio.py
#:
#: It prints `a`, `b`, the residual percentiles and `n` for clause 0 and for
#: all clauses separately -- two populations, because the opening pays a
#: lead-in the later clauses do not -- and its `--help` states what
#: invalidates a fit. Replace all three constants together, from ONE
#: population (all clauses, as here), and record the date, the count, and the
#: model and engine it was taken on.
DEFAULT_FIRST_CLAUSE_AUDIO_MS_FIXED = 697.80
#: Results 29, fitted 2026-09-11 over 833 clauses on one model and one TTS
#: engine -- same fit, same provenance, same re-fit rule and same command as
#: `DEFAULT_FIRST_CLAUSE_AUDIO_MS_FIXED` above, and the three are replaced
#: together or not at all.
#:
#: `b`, the marginal cost of one SPOKEN character. `chars_per_s = 15.0` claimed 66.7 ms/char with no
#: fixed term at all, which is why the old floor and the raw-character count
#: cancelled: the floor under-bought and the count over-measured.
DEFAULT_FIRST_CLAUSE_AUDIO_MS_PER_CHAR = 60.146
#: Results 29, fitted 2026-09-11 over 833 clauses on one model and one TTS
#: engine -- same fit and same provenance as the two above; re-fit all three
#: together with `bench/30/gx10-1/refit_clause_audio.py` when the model or the
#: engine changes.
#:
#: The p5 residual, and the reason the floor is derived from the fit's
#: LOWER BOUND rather than its mean.
#: A floor sized on `a + b*n` buys the clause its EXPECTED audio, and one
#: clause in twenty comes back 913.9 ms shorter than that -- so half the time
#: the floor is not a floor. `a + p5` is the pessimistic lead-in, and a floor
#: derived from it cannot under-buy on a clause the fit already knows about.
#: At `min_s = 2.0` it is 37 characters, against the retired constant's 30 and
#: the fit's own mean of 21.7.
DEFAULT_FIRST_CLAUSE_AUDIO_MS_P5_RESIDUAL = -913.9
#:
#: **THE FRAME, RECOVERED 2026-09-11T20:01Z, AND IT IS PART OF THE NUMBER.**
#: The three constants above were fitted on a snapshot whose selection was not
#: written down, and two boxes independently concluded they could not be
#: reproduced. They can. Sweeping snapshot cutoffs against four percentile rules
#: recovers all fifteen published figures (`n`, `a`, `b`, `p5`, `sd` on three
#: populations) at exactly:
#:
#:     frame       2026-09-11, snapshot cutoff 18:22:31Z
#:     exclusions  chars > 0 ONLY -- zero-audio clauses are INCLUDED
#:     percentile  nearest-rank, ceil(0.05n) - 1
#:
#: Each of those three lines changes the floor. The percentile rule alone is
#: worth two characters (the six common conventions span -551.7 to -676.5 ms on
#: clause 0). The missing exclusion matters more: the fit CONTAINS two
#: `tts_cancel` clause 0s with `chars > 0, audio = 0` -- speech that was never
#: synthesised -- and at n=158 the 5th percentile is the 8th-lowest residual, so
#: those two points do not influence the clause-0 statistic, they SET it.
#: Dropping them moves clause-0 p5 by 356 ms and its floor from 36 to 30. The
#: all-clause population, which these constants come from, is unaffected: 2
#: points in 833 never reach the p5 rank, and the floor is 37 either way.
#:
#: **WHY THESE HAVE NOT BEEN REFITTED ON POST-FIX DATA.** Since the task 32 tag
#: fix went live at 19:59:58Z the population is tag-free by construction, which
#: is the cleanest frame this system has ever had -- and it is far too small.
#: Filtered to `audio_end` rows with `chars > 0`, `audio > 0` and `t_end_ms`
#: set, it holds **169 clauses and 21 clause 0s**. A 5th percentile at n=21 is
#: not estimable: at n=163 the bootstrapped floor already spans 8 characters.
#: The post-fix numbers, recorded so the next session need not re-derive them:
#:
#:     clause 0   n= 21  a=1042.1  b=65.469  p5=-1246.3  floor 34  boot p95 38
#:     all        n=169  a= 841.0  b=58.150  p5= -889.8  floor 36  boot p95 40
#:
#: They sit slightly ABOVE the deployed 37 at the bootstrap p95, which is the
#: direction the tag contamination predicted, and they are not yet worth
#: shipping. **Refit when the post-fix `audio_end` population passes roughly 800
#: clauses**, and state frame, exclusions and percentile rule beside the values.
#:
#: A conservative choice that is invisible is indistinguishable from an error,
#: and a coefficient whose selection cannot be reproduced cannot be checked.
#: `first_clause_hold`: the longest decode is held waiting for the first audio
#: chunk. The hold exists to keep the opening clause's TTS off the engine, and
#: task 10 measured the driven first chunk at 2.1 s (Part A), so 4 s is "the
#: speaker had every chance and something is wrong". A cap that is reached is
#: recorded (`hold_release: cap`), never silent.
DEFAULT_HOLD_MAX_S = 4.0
#: `first_clause_hold` with the abort turned OFF (`BRAIN_FIRST_CLAUSE_ABORT=0`):
#: request 1's `max_tokens`. The whole point of the fallback is that request 1
#: must end near the clause without the engine being asked to stop, and the
#: speaker's floor is `FIRST_CUT_MIN_WORDS` = 8 words -- about 11 tokens of
#: Qwen3 English prose -- so 16 is "the floor, plus the mark, plus a little".
DEFAULT_HOLD_REQUEST1_TOKENS = 16
#: `first_clause_hold`: how the hold notices the first audio. `poll` is what
#: the addendum measured and stays the default -- this is an experiment behind
#: a knob, and the measurement that would justify flipping it has not been run.
DEFAULT_HOLD_RELEASE = RELEASE_POLL
#: Is the abort used at all? `True` is the mode as specified: request 1 ends
#: AT the first clause. `False` is the Part F shape at a smaller ceiling.
DEFAULT_HOLD_ABORT = True
#: `first_clause_hold`: does the hold's flush require a STALL, or does it fire
#: whenever the speaker is idle? `False` is what ships and is byte-identical.
#:
#: **THE FRAME, AND WHAT IT COSTS TO GET THIS WRONG** (results 29, "The flush
#: is an idle-speaker filler", 2026-09-11T21:25Z). The hold's poll asks the
#: speaker to cut what it is holding when a whole interval passes with the
#: unspoken buffer not draining. Two things make that question reach the wrong
#: cutter at the wrong moment:
#:
#: * **`SpeechProgress` is the SESSION's**, and its flush hook belongs to
#:   whichever socket is speaking right now (`session.py:_progress_if_speaker`
#:   re-registers it on every delta and every spoken clause). The Pi opens one
#:   socket per reply, so while reply *n* is still draining, run *n+1*'s hold
#:   loop is calling `request_flush` on reply *n*'s cutter -- one run's wait
#:   cutting another run's buffer, at clause 1, 2, 3 and on.
#: * **The buffer is reset at `user_message_ack`** (`driven.RunObserver._begin`)
#:   and run *n+1*'s text reaches no socket until its own attaches, so
#:   `unspoken` sits at 0 and the staleness test reads `0 >= 0` -- true on every
#:   0.25 s poll because NOTHING HAS HAPPENED. The stall detector fires
#:   continuously precisely where there is no speech to stall.
#:
#: Measured over one day's clauses: **the flush produced 24 of the 38 clause
#: pairs that split a word or a phrase**, its median clause text is **4
#: characters**, and all 34 flushes with a predecessor landed within 1 ms of
#: the previous clause's end -- the instant the speaker went idle, never a
#: stall.
#:
#: `True` makes the flush say what it is documented to say: it is addressed to
#: the socket that was handed THIS turn's text (`request_flush(owned=True)`),
#: and a buffer with nothing unspoken in it is not a buffer that failed to
#: drain. `bench/10/runs/d-paced/BLOCK.md` -- the deadlock the flush exists for
#: -- is unaffected: that deadlock is text HELD in the cutter, so `unspoken` is
#: positive and the holder is this turn's speaker by construction.
#:
#: **WHY IT IS OFF UNTIL IT IS MEASURED, AND WHAT INVALIDATES THAT.**
#: Production sits at **1.8 % dry gaps against a 7.7 % baseline** and the idle
#: filler may be why: a flush that fires the moment the speaker goes quiet is
#: also a flush that keeps it talking. Restricting it to stalls could trade
#: word-splits for silence. So this knob is decided by the two-turn
#: `bench19-speak` overlap check -- **dry-gap rate and clauses per reply, on
#: and off** -- and not by this docstring. Re-measure it whenever the TTS
#: engine, the clause cutter's rules, `PACING_POLL_S` or the Pi's
#: one-socket-per-reply contract changes; each of those moves either the idle
#: window this fills or the stall it is meant to break.
DEFAULT_HOLD_FLUSH_STALL_ONLY = False
#: `first_clause_hold`: the multiplier in the arrival greeting's continuation
#: bound, `max(FLOOR, k * first_clause_spoken_chars)`.
#: `BRAIN_PACING_GREETING_BOUND_K`.
#:
#: **Where 3 comes from, and where it does NOT.**
#: `docs/results/arrival-greeting-read-aloud-20261010.md`, "THE BOUND". It is
#: sized on the KNOWN-GOOD days' first-clause distribution -- 36-74 spoken
#: characters, 2.1-4.5 s of audio over 2026-10-05 .. 2026-10-09 -- with
#: headroom, and explicitly **not** on the two runs that produced the complaint
#: (n = 2, 345-471 characters / 26-35 s): sizing a bound on the evidence that
#: made it is sizing on the evidence. At the live first clause of 54 spoken
#: characters, k = 3 gives 162 characters, which `first_clause_min_chars`'s own
#: fit prices at about 10.4 s -- a LOOSENING of every good day in that table
#: and a 2-3x tightening of the two bad runs.
DEFAULT_GREETING_BOUND_K = 3
#: `first_clause_hold`: the floor under that same bound, in SPOKEN characters.
#: `BRAIN_PACING_GREETING_BOUND_FLOOR_CHARS`.
#:
#: **Why a floor exists at all.** `k * first_clause_spoken_chars` is
#: proportional to a quantity that can be tiny: results 29's run
#: `r9823dacd9764` handed the speaker a 15-character clause off 78 characters
#: of model text, and a 5-character clause would license a 15-character reply.
#: The floor is what stops a short opening from bounding the whole greeting to
#: nothing; 120 characters is above the longest good day's whole greeting (74
#: spoken characters on 2026-10-06), so the floor cannot cut a greeting that
#: any of those days would have produced.
DEFAULT_GREETING_BOUND_FLOOR_CHARS = 120
#: BRIEF 675, `BRAIN_FIRST_CLAUSE_EARLY_CONTINUATION`, ON (decision 220).
#: **Why request 2 waits for clause 0's first audio at all**, and why that
#: reason does not cover a short clause. The hold was task 10/11's, when the
#: reply's decode and the opening clause's synthesis shared one engine: it
#: "exists to keep the opening clause's TTS off the engine" (`DEFAULT_HOLD_MAX_S`)
#: and it was safe because a long clause 0 plays for longer than request 2
#: needs to reach clause 1. Neither half holds for a one-word opener: Tier A
#: is on gx10-1 and the voice on gx10-2, so request 2's decode takes nothing
#: from clause 0's synthesis, and "Hey." (0.4-1.4 s of audio) ends long before
#: a request 2 started at its FIRST AUDIO (cut + ~0.55 s + a poll) has
#: decoded clause 1 and had it voiced: 61 replies on 11-28 show the 0->1 gap
#: at 1.1-2.3 s and the Pi dry for 0.7-1.7 s. So a SHORT clause 0 does not
#: hold: request 2 leaves at the cut and clause 1's text reaches the voice
#: while clause 0 is still being synthesised or played. A long one held as
#: before -- until brief 675b, which drops the hold for every clause 0
#: (`DEFAULT_CONTINUE_EVERY_CLAUSE`).
DEFAULT_EARLY_CONTINUATION = True
#: BRIEF 675: what "short" means, in seconds of clause 0's EXPECTED audio --
#: `BRAIN_FIRST_CLAUSE_EARLY_LEAD_S`. It is request 2's lead: from its start to
#: clause 1's first audio, which is its time to clause 1's sentence end plus
#: one first chunk (~0.55 s). The 11-28 replies put clause 1's request ~2 s
#: after clause 0's, so a clause 0 whose audio is shorter than that cannot
#: cover it and a hold on it is pure gap. Priced through results 29's fit at
#: its MEAN (`first_clause_audio_ms`), 2.0 s is a clause of at most 21 spoken
#: characters: the openers the brief's DONE reads ("under 21 chars").
DEFAULT_EARLY_CONTINUATION_LEAD_S = 2.0
#: BRIEF 675b, `BRAIN_FIRST_CLAUSE_CONTINUE_EVERY`, ON (decision 220): THE
#: CONTINUATION ALWAYS STARTS AT THE CUT, for EVERY clause 0 and not only one
#: under `early_continuation_lead_s`. The 675 rule kept the hold on a long
#: opener so that "the text runs no further ahead of the voice than it did";
#: planning withdrew that (the console showing text further ahead is
#: accepted), and the replies since 08:05Z on 11-28 show what the hold cost a
#: long opener: the c0->c1 send gap at 583-1366 ms (median ~1080) and the Pi
#: dry at the hand-over on 8 of 10. A barge-in still records only the words
#: spoken: the cut mark counts what the voice played, never what was written
#: (`test_675b_*`). Off is 675's lead rule exactly.
DEFAULT_CONTINUE_EVERY_CLAUSE = True
#: BRIEF 680, `BRAIN_FIRST_CLAUSE_ONE_REQUEST`, ON (decision 220): THE REPLY IS
#: WRITTEN IN ONE REQUEST. Request 1 is no longer aborted at clause 0's cut:
#: it reads on to the end, at the whole reply budget, and the session cutter
#: cuts every clause from that one stream. No continuation, no second
#: first-token wait (679's read on 18 traces: request 2's lead, cut to its
#: first delta, median 731 ms, the largest single term in the hand-over).
#: The abort was task 10/11's, when the reply's decode and clause 0's
#: synthesis shared one engine; the voice is on gx10-2 now and 675b had
#: already dropped the hold for every clause 0, so request 2 only restarted.
#: What still takes a second request keeps it: 645's fold and a tool lap.
#: Off is today's two requests (675b's `at_cut`) byte for byte.
DEFAULT_ONE_REQUEST = True
ONE_REQUEST_ENV = "BRAIN_FIRST_CLAUSE_ONE_REQUEST"


def _flag_int(value: str | None, default: int) -> int:
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return default


def _flag_bool(value: str | None, default: bool) -> bool:
    """`app.py:111`'s spelling: unset is the default, anything falsy is off."""
    if value is None:
        return default
    return str(value).strip().lower() not in ("0", "false", "off", "no", "")


def _flag_choice(value: str | None, allowed: tuple[str, ...], default: str) -> str:
    """One of `allowed`, case- and space-insensitively, or the default.

    The same rule `BRAIN_DECODE_PACING` follows: an unknown value is the
    default, because a typo in the env file must not turn an experiment on in
    front of a person.
    """
    picked = (value or "").strip().lower()
    return picked if picked in allowed else default


def _flag_float(value: str | None, default: float) -> float:
    try:
        return float(str(value).strip())
    except (TypeError, ValueError):
        return default


@dataclasses.dataclass(frozen=True, slots=True)
class PacingConfig:
    """The knobs. `off` is the default and the byte-identical path."""

    mode: str = MODE_OFF
    burst_tokens: int = DEFAULT_BURST_TOKENS
    buffer_s: float = DEFAULT_BUFFER_S
    chars_per_s: float = DEFAULT_CHARS_PER_S
    #: `paced_first_clause` only: the opening burst's ceiling.
    first_burst_tokens: int = DEFAULT_FIRST_BURST_TOKENS
    #: Task 29: the opening clause's floor in SECONDS of speech, converted to
    #: characters by `first_clause_min_chars` below and by nothing else.
    #: `paced_first_clause` and `first_clause_hold` both cut their opening with
    #: `cut_at_first_clause`, so both take it; 0.0 is the byte-identical path.
    first_clause_min_s: float = DEFAULT_FIRST_CLAUSE_MIN_S
    #: Results 29's fit, `audio_ms = a + b * spoken_chars`, and the p5 residual
    #: the floor is derived from. `BRAIN_FIRST_CLAUSE_AUDIO_MS_FIXED`,
    #: `BRAIN_FIRST_CLAUSE_AUDIO_MS_PER_CHAR` and
    #: `BRAIN_FIRST_CLAUSE_AUDIO_MS_P5_RESIDUAL`. They are read by
    #: `first_clause_min_chars` and by nothing else; changing any of the three
    #: moves the floor, which is what makes this a conversion and not a knob.
    first_clause_audio_ms_fixed: float = DEFAULT_FIRST_CLAUSE_AUDIO_MS_FIXED
    first_clause_audio_ms_per_char: float = DEFAULT_FIRST_CLAUSE_AUDIO_MS_PER_CHAR
    first_clause_audio_ms_p5_residual: float = DEFAULT_FIRST_CLAUSE_AUDIO_MS_P5_RESIDUAL
    #: `first_clause_hold` only: the safety cap on the hold.
    hold_max_s: float = DEFAULT_HOLD_MAX_S
    #: `first_clause_hold` only: end request 1 by aborting the stream at the
    #: first clause boundary. Off is the post-hoc cut at a small ceiling.
    hold_abort: bool = DEFAULT_HOLD_ABORT
    #: `first_clause_hold` only, and only with `hold_abort` off: request 1's
    #: `max_tokens`. With the abort on, request 1's ceiling is `burst_tokens`
    #: and the boundary -- not the ceiling -- is what ends it.
    hold_request1_tokens: int = DEFAULT_HOLD_REQUEST1_TOKENS
    #: `first_clause_hold` only: `poll` (the 0.25 s wait, as measured) or
    #: `event` (wake on `note_first_audio_sent`). See `RELEASE_MODES`.
    hold_release: str = DEFAULT_HOLD_RELEASE
    #: `first_clause_hold` only: the hold's flush fires on a STALL of this
    #: run's own speaker rather than on any idle speaker.
    #: `BRAIN_FIRST_CLAUSE_FLUSH_STALL_ONLY`, and `False` -- the default -- is
    #: today's behaviour byte for byte. See `DEFAULT_HOLD_FLUSH_STALL_ONLY`
    #: for the frame, the measurement it is decided by, and what invalidates
    #: it.
    hold_flush_stall_only: bool = DEFAULT_HOLD_FLUSH_STALL_ONLY
    #: `first_clause_hold` only: the arrival greeting's continuation bound,
    #: as its two terms. `greeting_bound_chars` below is the only place they
    #: are combined. See `DEFAULT_GREETING_BOUND_K` and
    #: `DEFAULT_GREETING_BOUND_FLOOR_CHARS` for where each number comes from.
    greeting_bound_k: int = DEFAULT_GREETING_BOUND_K
    greeting_bound_floor_chars: int = DEFAULT_GREETING_BOUND_FLOOR_CHARS
    #: BRIEF 675, `first_clause_hold` only: a short clause 0 starts request 2
    #: at the cut. See `DEFAULT_EARLY_CONTINUATION` and `continues_at_cut`.
    early_continuation: bool = DEFAULT_EARLY_CONTINUATION
    early_continuation_lead_s: float = DEFAULT_EARLY_CONTINUATION_LEAD_S
    #: BRIEF 675b: and with this on, a clause 0 of ANY length does
    #: (`DEFAULT_CONTINUE_EVERY_CLAUSE`). Only under `early_continuation`.
    continue_every_clause: bool = DEFAULT_CONTINUE_EVERY_CLAUSE
    #: BRIEF 680: the reply in one request (`DEFAULT_ONE_REQUEST`).
    one_request: bool = DEFAULT_ONE_REQUEST

    def first_clause_audio_ms(self, spoken_chars: int) -> float:
        """Results 29's fit read FORWARDS at its mean: `a + b * n` ms.

        `first_clause_min_chars` inverts the same fit at its p5 lower bound to
        buy a floor; this prices a clause that already exists, so it takes the
        expected audio and not the pessimistic one. Same three constants, same
        re-fit rule.
        """
        return (self.first_clause_audio_ms_fixed
                + self.first_clause_audio_ms_per_char * max(0, spoken_chars))

    def continues_at_cut(self, spoken_chars: int) -> bool:
        """BRIEF 675/675b: does request 2 leave at clause 0's cut, no hold?

        Only under `first_clause_hold` with `early_continuation` on. Then, by
        675b, for EVERY clause 0 (`continue_every_clause`); with that off, by
        675, only when the clause's expected audio is shorter than request 2's
        lead (`short_first_clause`).
        """
        if not (self.hold and self.early_continuation):
            return False
        # BRIEF 675b: every clause 0, whatever its length.
        return self.continue_every_clause or self.short_first_clause(spoken_chars)

    def short_first_clause(self, spoken_chars: int) -> bool:
        """BRIEF 675's test on its own: is clause 0's expected audio shorter
        than request 2's lead? It names the release (`short_clause` or
        `at_cut`) and, with `continue_every_clause` off, decides it."""
        lead_ms = max(0.0, self.early_continuation_lead_s) * 1000.0
        return self.first_clause_audio_ms(spoken_chars) < lead_ms

    def greeting_bound_chars(self, first_clause_spoken_chars: int) -> int:
        """The arrival greeting's reply bound, in SPOKEN characters.

        `max(FLOOR, k * first_clause_spoken_chars)`, the magnitude decided in
        `docs/results/arrival-greeting-read-aloud-20261010.md` ("THE BOUND").
        The engine applies it to the WHOLE utterance -- request 1's clause plus
        the continuation -- because what Ryan heard was the whole utterance.

        **IT IS A BOUND PLUS AT MOST ONE SENTENCE, NOT A CEILING.** The engine
        releases the sentence that crosses this number and then cuts the
        stream, so the utterance can exceed it by the length of one sentence.
        That is deliberate -- `turn/engine.py`'s `_past_bound` carries the
        trade and why the exact-ceiling alternative produced half-greetings --
        and anything quoting this number as a maximum is quoting it wrong.

        **This is not a chars<->time conversion and must not become one.**
        `first_clause_min_chars` is the one expression in the brain that turns
        seconds into characters and its docstring says so; this one multiplies
        characters by a dimensionless number and takes a maximum with a
        character count. Nothing here reads `chars_per_s` or the three
        `first_clause_audio_ms_*` fit values. If you want this bound in
        seconds, price it THROUGH that fit; do not add a second rate here.

        WHO is bounded is not decided here. The gate -- a `presence` trigger
        AND a non-empty per-turn `system_context` -- lives at the one call
        site (`turn/engine.py`, `_continuation_bound`), because a magnitude
        that is safe only behind a gate must not be reachable without it.
        """
        return max(
            max(0, self.greeting_bound_floor_chars),
            max(0, self.greeting_bound_k) * max(0, first_clause_spoken_chars),
        )

    @property
    def first_clause_min_chars(self) -> int:
        """The opening clause's floor in SPOKEN CHARACTERS. **The only
        arithmetic.**

        `first_clause_min_s` is a duration and `ClauseCutter._first_boundary`
        counts characters, so exactly one expression in the brain converts
        between them and every call site reads this property rather than
        multiplying for itself. Task 29's brief: "One property,
        `first_clause_min_chars`, is the only place the arithmetic lives."

        **The conversion is results 29's affine fit, inverted at its p5 lower
        bound** (fitted 2026-09-11 over 833 clauses)::

            audio_ms  = a + b * n                      a = 697.80, b = 60.146
            worst_ms  = a + p5_residual + b * n        p5_residual = -913.9
            n         = ceil((min_s * 1000 - (a + p5_residual)) / b)

        At `min_s = 2.0`: `(2000 - (697.80 - 913.9)) / 60.146 = 2216.1 /
        60.146 = 36.85`, so **37 characters** -- against the 30 that the
        retired `min_s * chars_per_s` gave and the 21.7 the fit's own MEAN
        would give. The floor is derived from the lower bound precisely so it
        cannot under-buy: sized on the mean, one clause in twenty is 913.9 ms
        short of what was asked for, and a floor that misses one time in
        twenty is what the underrun was made of.

        `chars_per_s` is NOT read here any more. It described a proportional
        exchange rate that does not exist (see
        `DEFAULT_FIRST_CLAUSE_AUDIO_MS_FIXED`); it keeps its other job, sizing
        the burst loop's unspoken buffer.

        The conversion rounds UP: a floor that lands between two characters
        must buy the longer clause, because the whole point of the floor is
        that the shorter one did not cover the next decode. 0.0 s is 0
        characters, which is `FIRST_CUT_MIN_CHARS`'s own default and therefore
        the unchanged cut -- and the `<= 0.0` return below is what makes an
        unset `BRAIN_FIRST_CLAUSE_MIN_S` byte-identical no matter what the
        three fit values are set to.
        """
        if self.first_clause_min_s <= 0.0:
            return 0
        per_char = self.first_clause_audio_ms_per_char
        if per_char <= 0.0:
            # A zero or negative slope is not a conversion. Refuse it rather
            # than divide: an unusable fit must not become an unbounded floor.
            return 0
        floor_ms = self.first_clause_audio_ms_fixed + self.first_clause_audio_ms_p5_residual
        return max(0, math.ceil((self.first_clause_min_s * 1000.0 - floor_ms) / per_char))

    def first_cut_min_chars(self, session_min_chars: int, *, driven: bool) -> int:
        """The floor the **session** cutter takes. **The only place the two
        knobs meet**, and the reason there is no longer a pair to set by hand.

        **Which knob governs which path**, now that the engine's floor reaches
        the session:

        * **A driven socket under `first_clause_hold`** -- the robot's own
          path. The engine has already cut this reply's opening
          (`cut_at_first_clause` at `first_clause_min_chars`, and with the
          abort on that cut also ended request 1), so the text the session
          cutter is handed IS that clause and re-cutting it is the session
          deciding an opening the engine already decided. Both floors apply
          here and the larger wins: `BRAIN_FIRST_CLAUSE_MIN_S` alone is now
          enough, and `BRAIN_VOICE_TTS_FIRST_CUT_MIN_CHARS` alone still is.
        * **Every other path** -- drive-mode sockets (`?drive=1`, which cut
          their own opening because their socket, not the engine, is the
          first thing between the model and the TTS), and any mode that is
          not `first_clause_hold` (`off`, `paced`, and `paced_first_clause`,
          whose opening burst is EMITTED whole and only cut for the next
          request's prompt, so the engine's head is not what the Pi hears
          first). `BRAIN_VOICE_TTS_FIRST_CUT_MIN_CHARS`, fd29951's, alone and
          unchanged.

        **Why both and not "the engine's wins".** Run `rbca4b25d2703`: the
        engine cut a 51-character head and the session, with its own knob
        unset, cut it back to `"Ryan."` -- 5 characters, 960 ms of audio and a
        +351 ms dry gap. One knob set and one unset did not fail cleanly; it
        produced a plausible wrong diagnosis (`elicit-min20` returned
        7-character openers with the session knob at 20, and that was read as
        "the knob never reached the cut" when it had). `max` is what makes
        either knob alone sufficient and neither one silently discarded.

        At the defaults both are 0 and this returns 0, which is
        `FIRST_CUT_MIN_CHARS` and therefore today's cut byte for byte --
        `test_the_driven_session_default_is_todays_cut_byte_for_byte` proves
        that from the clauses the session actually speaks, not from here.
        """
        if not (driven and self.hold):
            return session_min_chars
        return max(session_min_chars, self.first_clause_min_chars)

    @property
    def paced(self) -> bool:
        """Does this mode take the burst loop at all? Both paced ones do."""
        return self.mode in PACED_MODES

    @property
    def first_clause(self) -> bool:
        """`paced_first_clause`: a short opening burst, then first audio."""
        return self.mode == MODE_PACED_FIRST_CLAUSE

    @property
    def hold(self) -> bool:
        """`first_clause_hold`: one clause, a hold, one continuation."""
        return self.mode == MODE_FIRST_CLAUSE_HOLD

    @property
    def hold_release_event(self) -> bool:
        """Does the hold wake on the audio mark rather than on the next poll?

        Only `first_clause_hold` has a hold, so this is False in every other
        mode whatever the env file says: a knob for a mode that is off must
        not read as on anywhere.
        """
        return self.hold and self.hold_release == RELEASE_EVENT

    @property
    def one_request_reply(self) -> bool:
        """BRIEF 680: is a `first_clause_hold` reply written in ONE request?
        Only in that mode; every other mode is untouched by the switch."""
        return self.hold and self.one_request

    @property
    def request1_max_tokens(self) -> int:
        """`first_clause_hold`: the `max_tokens` request 1 is issued with.

        With the abort on it is a ceiling the request is not expected to
        reach -- the clause boundary ends it first -- and with the abort off it
        is the whole of request 1, because nothing else will stop it.
        """
        return self.burst_tokens if self.hold_abort else self.hold_request1_tokens

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> PacingConfig:
        get = (os.environ if env is None else env).get
        mode = (get("BRAIN_DECODE_PACING") or MODE_OFF).strip().lower()
        if mode not in MODES:
            # An unknown value is `off`: a typo in the env file must not turn
            # an experiment on in front of a person.
            mode = MODE_OFF
        return cls(
            mode=mode,
            burst_tokens=max(1, _flag_int(get("BRAIN_PACING_BURST_TOKENS"), DEFAULT_BURST_TOKENS)),
            buffer_s=max(0.0, _flag_float(get("BRAIN_PACING_BUFFER_S"), DEFAULT_BUFFER_S)),
            chars_per_s=max(
                1.0, _flag_float(get("BRAIN_PACING_CHARS_PER_S"), DEFAULT_CHARS_PER_S)
            ),
            first_burst_tokens=max(
                1,
                _flag_int(get("BRAIN_PACING_FIRST_BURST_TOKENS"), DEFAULT_FIRST_BURST_TOKENS),
            ),
            first_clause_min_s=max(
                0.0,
                _flag_float(get("BRAIN_FIRST_CLAUSE_MIN_S"), DEFAULT_FIRST_CLAUSE_MIN_S),
            ),
            # Results 29's fit, as three values rather than one rate, because
            # the audio a clause buys is affine in its spoken characters and
            # not proportional to them. Re-fitting the box moves these three
            # and nothing else.
            first_clause_audio_ms_fixed=max(
                0.0,
                _flag_float(
                    get("BRAIN_FIRST_CLAUSE_AUDIO_MS_FIXED"),
                    DEFAULT_FIRST_CLAUSE_AUDIO_MS_FIXED,
                ),
            ),
            first_clause_audio_ms_per_char=max(
                0.0,
                _flag_float(
                    get("BRAIN_FIRST_CLAUSE_AUDIO_MS_PER_CHAR"),
                    DEFAULT_FIRST_CLAUSE_AUDIO_MS_PER_CHAR,
                ),
            ),
            # A residual, so it is signed and NOT clamped: the p5 of a fit
            # whose clauses come in short is negative, and clamping it at 0
            # would quietly turn the lower bound back into the mean.
            first_clause_audio_ms_p5_residual=_flag_float(
                get("BRAIN_FIRST_CLAUSE_AUDIO_MS_P5_RESIDUAL"),
                DEFAULT_FIRST_CLAUSE_AUDIO_MS_P5_RESIDUAL,
            ),
            hold_max_s=max(
                0.0, _flag_float(get("BRAIN_FIRST_CLAUSE_HOLD_MAX_S"), DEFAULT_HOLD_MAX_S)
            ),
            hold_abort=_flag_bool(get("BRAIN_FIRST_CLAUSE_ABORT"), DEFAULT_HOLD_ABORT),
            hold_request1_tokens=max(
                1,
                _flag_int(
                    get("BRAIN_FIRST_CLAUSE_REQUEST1_TOKENS"), DEFAULT_HOLD_REQUEST1_TOKENS
                ),
            ),
            hold_release=_flag_choice(
                get("BRAIN_FIRST_CLAUSE_RELEASE"), RELEASE_MODES, DEFAULT_HOLD_RELEASE
            ),
            hold_flush_stall_only=_flag_bool(
                get("BRAIN_FIRST_CLAUSE_FLUSH_STALL_ONLY"), DEFAULT_HOLD_FLUSH_STALL_ONLY
            ),
            early_continuation=_flag_bool(
                get("BRAIN_FIRST_CLAUSE_EARLY_CONTINUATION"), DEFAULT_EARLY_CONTINUATION
            ),
            early_continuation_lead_s=max(0.0, _flag_float(
                get("BRAIN_FIRST_CLAUSE_EARLY_LEAD_S"), DEFAULT_EARLY_CONTINUATION_LEAD_S
            )),
            continue_every_clause=_flag_bool(
                get("BRAIN_FIRST_CLAUSE_CONTINUE_EVERY"), DEFAULT_CONTINUE_EVERY_CLAUSE
            ),
            one_request=_flag_bool(get(ONE_REQUEST_ENV), DEFAULT_ONE_REQUEST),
            # The arrival greeting's bound. Clamped at 0 rather than at 1: a
            # `k` of 0 leaves the FLOOR standing, and a floor of 0 leaves `k`
            # standing, so either one can be taken out of the expression from
            # the env file without the other becoming unbounded. Both at 0 is
            # a bound of 0 characters, which `_continuation_bound` reads as
            # "no bound" so that a mis-set env file cannot mute the robot.
            greeting_bound_k=max(
                0, _flag_int(get("BRAIN_PACING_GREETING_BOUND_K"), DEFAULT_GREETING_BOUND_K)
            ),
            greeting_bound_floor_chars=max(
                0,
                _flag_int(
                    get("BRAIN_PACING_GREETING_BOUND_FLOOR_CHARS"),
                    DEFAULT_GREETING_BOUND_FLOOR_CHARS,
                ),
            ),
        )


def _flush_owner(flush: Callable[[], bool] | None) -> object | None:
    """WHICH speaker a flush hook belongs to, stable across re-registration.

    `session.py:_progress_if_speaker` re-registers the hook on every delta and
    on every spoken clause, so the callable handed to `set_flush` is a fresh
    bound method each time and its identity says nothing at all. `__self__` --
    the `VoiceSession`, which owns the `ClauseCutter` a flush would cut -- is
    the same object across all of them, and it is what "whose cutter is this?"
    means. A plain function (a test's fake, a closure) is its own owner.
    """
    if flush is None:
        return None
    return getattr(flush, "__self__", flush)


class SpeechProgress:
    """The unspoken text buffer: chars emitted, chars whose audio has gone.

    Plain counters behind a lock, because the writer (the voice session's
    tasks) and the reader (the run engine's drive task) are different tasks
    on the same loop today and there is no reason to make the type depend on
    that staying true. Both counters are monotonic within a turn and are
    reset together by `reset()`.
    """

    __slots__ = (
        "_audio_waiters",
        "_emitted",
        "_first_audio",
        "_flush",
        "_head_end",
        "_lock",
        "_spoken",
        "_turn_flush_owner",
        "chars_per_s",
    )

    def __init__(self, chars_per_s: float = DEFAULT_CHARS_PER_S) -> None:
        self.chars_per_s = float(chars_per_s)
        self._emitted = 0
        self._spoken = 0
        self._first_audio = False
        self._flush: Callable[[], bool] | None = None
        self._head_end: Callable[[], bool] | None = None
        self._audio_waiters: list[Callable[[], None]] = []
        #: The speaker that was holding the flush hook when THIS turn's text
        #: was last credited. None until some socket has been handed text of
        #: the current turn. `request_flush(owned=True)` is the only reader.
        self._turn_flush_owner: object | None = None
        self._lock = threading.Lock()

    # -- the voice session's side ----------------------------------------

    def note_emitted(self, text: str | int) -> None:
        """Reply text that has left the brain, tags and cues already stripped.

        It also records WHOSE cutter now holds this turn's text, which is the
        one fact `request_flush(owned=True)` needs and the one moment it is
        knowable. The voice session registers the flush hook and credits the
        text in the same two lines -- `progress = self._progress_if_speaker()`
        registers it, `progress.note_emitted(speech)` is the next statement
        (`gateway_voice/session.py:_consume_delta`) -- so the hook standing
        here belongs, by construction, to the socket that was just handed this
        turn's words. Nothing else in the buffer can say that: the hook is the
        session's and the session's speaker changes mid-reply.
        """
        n = text if isinstance(text, int) else len(text)
        with self._lock:
            self._emitted += max(0, n)
            if n > 0 and self._flush is not None:
                self._turn_flush_owner = _flush_owner(self._flush)

    def note_spoken(self, text: str | int) -> None:
        """Text whose audio has been handed to the socket."""
        n = text if isinstance(text, int) else len(text)
        with self._lock:
            self._spoken += max(0, n)

    def note_first_audio_sent(self) -> None:
        """The turn's first PCM frame has gone down the socket.

        `paced_first_clause` holds burst 2 on exactly this and nothing else,
        and `first_clause_hold` holds its single continuation on it: the point
        of both modes is that the opening clause is *audible* before the rest
        of the reply is asked for. The voice session marks it where
        it marks `first_audio` (`gateway_voice/session.py:_begin_audio`), which
        is the `audio.start` that precedes the first frame.
        """
        with self._lock:
            already = self._first_audio
            self._first_audio = True
            waiters, self._audio_waiters = self._audio_waiters, []
        if already:
            return
        for wake in waiters:
            try:
                wake()
            except Exception:  # noqa: BLE001 - a waiter must not stop the audio
                log.exception("a first-audio waiter raised; the audio is unaffected")

    def add_first_audio_waiter(self, wake: Callable[[], None]) -> bool:
        """Register a one-shot wake-up for the first audio mark.

        Returns True when the audio has ALREADY gone, in which case nothing is
        registered and `wake` is not called -- the caller has its answer from
        the return value and a callback would be a second one.

        `RELEASE_EVENT` is the only caller. The callback is invoked from
        whichever task calls `note_first_audio_sent`, exactly as the flush hook
        is invoked from the engine's wait, so it must not block: the engine
        hands in a `call_soon_threadsafe` that resolves a future and nothing
        else. Waiters are cleared when they fire and by `reset`, so a waiter
        never outlives its turn.
        """
        with self._lock:
            if self._first_audio:
                return True
            self._audio_waiters.append(wake)
            return False

    def discard_first_audio_waiter(self, wake: Callable[[], None]) -> None:
        """Drop a waiter that is no longer wanted. Idempotent."""
        with self._lock:
            try:
                self._audio_waiters.remove(wake)
            except ValueError:
                pass

    @property
    def first_audio_sent(self) -> bool:
        with self._lock:
            return self._first_audio

    # -- the deadlock escape (the Part D addendum) -----------------------

    def set_flush(self, flush: Callable[[], bool] | None) -> None:
        """Register the speaker's "release what you are holding" callback.

        The speaker cuts the reply into clauses before it synthesises them
        (`gateway_voice/tts.py`, `ClauseCutter`), and a clause with no sentence
        mark in it is held until `LATER_CUT_MAX_CHARS`. That text is *emitted*
        and not *spoken*, so it counts against the release threshold while
        nothing can release it but more text -- which is what the engine is
        waiting to send. Task 10 Part D's arm 2 hung on exactly that
        (`bench/10/runs/d-paced/BLOCK.md`).

        The callback returns True when it had something to release. It is
        called from the engine's wait, so it must not block: the voice session
        spawns the synthesis and returns.
        """
        with self._lock:
            self._flush = flush

    def request_flush(self, *, owned: bool = False) -> bool:
        """Ask the speaker to cut and speak the tail it is holding.

        False when there is no speaker hook or it was holding nothing, which
        is what tells the engine that waiting longer is all it can do.

        **`owned` addresses the request** (`BRAIN_FIRST_CLAUSE_FLUSH_STALL_ONLY`;
        `False`, the default, is every caller's behaviour byte for byte and
        the path `_stream_paced`'s two waits take). With it, the hook is asked
        only when it belongs to the speaker that was handed THIS turn's text
        -- the owner `note_emitted` recorded, cleared by `reset()` at each
        `user_message_ack`. Two things follow, and they are the whole of it:

        * a hold loop cannot reach a socket still draining the PREVIOUS reply,
          because that socket's ownership died with its turn's `reset()`;
        * a hold loop does nothing until its own run's socket has been handed
          text, because until then there is no owner at all -- and a speaker
          that has been handed nothing of this turn can be holding nothing of
          this turn, so there is no deadlock there to break.
        """
        with self._lock:
            flush = self._flush
            if owned and (
                self._turn_flush_owner is None
                or _flush_owner(flush) is not self._turn_flush_owner
            ):
                return False
        if flush is None:
            return False
        try:
            return bool(flush())
        except Exception:  # noqa: BLE001 - a broken speaker must not stop decode
            log.exception("the speaker's flush hook failed; the wait continues")
            return False

    # -- the head's end (task 32 item 3) ---------------------------------

    def set_head_end(self, head_end: Callable[[], bool] | None) -> None:
        """Register "request 1 is over; speak the head you are holding".

        The twin of `set_flush`, registered from the same place and belonging
        to the same thing -- the socket, not the turn. `VoiceSession._head_end`
        is the callback and has the whole reason; in one line, it is that
        `first_clause_hold` holds decode on the first audio frame, so a
        clause 0 the speaker is withholding for the floor has nothing left that
        could arrive to lift it and waits out `hold_max_s`.

        Like the flush hook it is called from the engine's own wait and must
        not block: the session spawns the synthesis and returns.
        """
        with self._lock:
            self._head_end = head_end

    def note_head_end(self) -> bool:
        """**The engine's request 1 has completed and the hold is armed.**

        Tell the speaker, and report whether it had a head to release. False
        when there is no speaker hook, when clause 0 has already gone out by
        some other route (a boundary at or above the floor, the ceiling), or
        when nothing is held -- all three of which mean first audio is not
        waiting on the floor, which is the only thing this call is for.

        It is a NOTIFICATION, not a request: the head is done, and that is a
        fact about the run whether or not anyone acts on it. The engine calls
        it once, where the hold is armed, and never repeats it.
        """
        with self._lock:
            head_end = self._head_end
        if head_end is None:
            return False
        try:
            return bool(head_end())
        except Exception:  # noqa: BLE001 - a broken speaker must not stop decode
            log.exception("the speaker's head-end hook failed; the hold continues")
            return False

    def reset(self) -> None:
        """A new turn starts with an empty buffer, and no audio sent yet.

        The flush hook is *not* cleared, and neither is the head-end hook:
        both belong to the socket, not to the turn, and the socket
        re-registers them on every delta anyway.
        """
        with self._lock:
            self._emitted = 0
            self._spoken = 0
            self._first_audio = False
            # The hook stays (it is the socket's); the OWNERSHIP does not. A
            # new turn has been handed to nobody yet, and the socket that was
            # speaking the last one is still draining it -- which is exactly
            # the window `request_flush(owned=True)` must not fire in.
            self._turn_flush_owner = None
            # A waiter belongs to the turn it was registered in. The wait it
            # belongs to has its own `finally` that discards it, so this is the
            # backstop for a turn that ended some other way.
            self._audio_waiters.clear()

    # -- the engine's side -----------------------------------------------

    @property
    def emitted_chars(self) -> int:
        with self._lock:
            return self._emitted

    @property
    def spoken_chars(self) -> int:
        with self._lock:
            return self._spoken

    def unspoken_chars(self) -> int:
        with self._lock:
            return max(0, self._emitted - self._spoken)

    def unspoken_seconds(self, chars_per_s: float | None = None) -> float:
        """Seconds of speech the Pi still owes, at `chars_per_s`."""
        rate = self.chars_per_s if chars_per_s is None else float(chars_per_s)
        if rate <= 0:
            return 0.0
        return self.unspoken_chars() / rate

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return (
            f"SpeechProgress(emitted={self.emitted_chars}, spoken={self.spoken_chars}, "
            f"unspoken={self.unspoken_seconds():.2f}s, first_audio={self.first_audio_sent})"
        )


class SpeechProgressRegistry:
    """Session id to `SpeechProgress`, so the engine takes no new constructor.

    One process-wide instance (`PROGRESS`) is the wiring between the voice
    gateway and the run engine: the gateway attaches one per session while a
    voice socket that could lead to speech is open (`driven.RunObserver`) and
    detaches it when the last one closes, and the engine looks up by
    `session_id` -- at every burst boundary, so the socket that speaks a reply
    may attach after the run started. A session with nothing attached reads as
    `None`, which is how a text-only turn degrades to continuous decode.
    """

    __slots__ = ("_by_session", "_lock")

    def __init__(self) -> None:
        self._by_session: dict[str, SpeechProgress] = {}
        self._lock = threading.Lock()

    def attach(self, session_id: str, progress: SpeechProgress) -> SpeechProgress:
        with self._lock:
            self._by_session[session_id] = progress
        return progress

    def detach(self, session_id: str, progress: SpeechProgress | None = None) -> None:
        """Remove the session's hook; a stale detach (the socket that is no
        longer the attached one) is a no-op, so two overlapping sockets on one
        session cannot unhook each other."""
        with self._lock:
            current = self._by_session.get(session_id)
            if current is not None and (progress is None or current is progress):
                del self._by_session[session_id]

    def get(self, session_id: str) -> SpeechProgress | None:
        with self._lock:
            return self._by_session.get(session_id)

    __call__ = get

    def clear(self) -> None:
        with self._lock:
            self._by_session.clear()


#: The process-wide registry. `app.py` hands it to the engine; the voice
#: session attaches to it. Tests build their own rather than touching this.
PROGRESS = SpeechProgressRegistry()


# --------------------------------------------------------------------------
# the burst boundary
# --------------------------------------------------------------------------


def cut_at_sentence_end(text: str) -> tuple[str, str]:
    """Split a burst into (whole sentences, the partial tail after them).

    The boundary rule is `ClauseCutter`'s, imported rather than restated: a
    sentence mark counts only when the next character is whitespace, "'1.5'
    and 'e.g.' would cut mid-number/abbreviation". A mark at the very end of
    `text` is **not** taken as a boundary here, because a burst that stopped
    on `max_tokens` may have stopped inside "..." or "3." -- the tail is
    carried into the next burst's prefix instead, where the model finishes it.

    `head + tail == text` always, so a caller that accumulates `head` and
    keeps `tail` loses and duplicates nothing:

        head, tail = cut_at_sentence_end(tail + burst_text)
        prefix += head
        # the next request continues from `prefix + tail`
    """
    if not text:
        return "", ""
    cut = 0
    off = 0
    while off < len(text):
        index = ClauseCutter._first_mark(text[off:], SENTENCE_MARKS)
        if index is None:
            break
        off += index + 1
        if off >= len(text):
            # The mark is the last character: not a boundary yet (see above).
            break
        # Whitespace after the mark belongs to the completed sentence, so the
        # tail never opens with a space and `prefix + tail` reads as written.
        while off < len(text) and text[off].isspace():
            off += 1
        cut = off
    return text[:cut], text[cut:]


def cut_at_first_sentence(text: str) -> tuple[str, str]:
    """`cut_at_sentence_end`, stopped at its FIRST boundary: (one sentence, rest).

    TASK 360. The post-tool echo guard (`turn/echo.py`) judges a continuation
    one sentence at a time, and the sentence is this module's boundary rule
    and not a new one -- the same `ClauseCutter._first_mark`, the same "a mark
    that is the last character is not a boundary yet", the same whitespace
    carried with the completed sentence. `("", text)` while there is none.
    It decides no OPENING clause (the floor is `cut_at_first_clause`'s alone).
    """
    if not text:
        return "", ""
    index = ClauseCutter._first_mark(text, SENTENCE_MARKS)
    if index is None or index + 1 >= len(text):
        return "", text
    off = index + 1
    while off < len(text) and text[off].isspace():
        off += 1
    return text[:off], text[off:]


def cut_at_first_clause(text: str, first_min_chars: int = 0) -> tuple[str, str]:
    """Split at the **first clause** boundary: (the opening clause, the rest).

    `paced_first_clause`'s burst 1. The rule is `ClauseCutter._first_boundary`,
    imported and not restated -- "comma, semicolon, colon, dash, or a sentence
    end; a sentence end anywhere, a clause mark only after
    `FIRST_CUT_MIN_WORDS` words" (task 10 Part C.2) -- so the burst ends where
    the speaker's own first cut will fall and the opening clause is complete
    the moment it is emitted.

    `("", text)` when there is no boundary yet, which is the engine's signal to
    extend the opening burst once. As in `cut_at_sentence_end`, a mark that is
    the last character of `text` is not a boundary: a burst truncated by
    `max_tokens` may have stopped inside "3." or "e.g.", and the next request
    finishes it.

    **`first_min_chars` is task 29's floor**, fd29951's rule applied to the
    clause the TURN ENGINE cuts rather than the one the session cutter cuts: a
    sentence mark below the floor is not a boundary and the scan takes a later
    one. Nothing else about the rule changes, and the two ways out of a floor
    that is never reached are the ones fd29951 already has -- a reply shorter
    than the floor ends at end of stream (here: `("", text)`, and the engine's
    own `done` branch emits it), and `ClauseCutter._cut`'s forced cut at
    `first_max_chars` still fires for the session's copy.

    The default is 0, which is `FIRST_CUT_MIN_CHARS` and therefore today's cut
    byte for byte. Callers inside the engine pass
    `self.pacing.first_clause_min_chars` and never a number of their own:
    `PacingConfig.first_clause_min_chars` is the only place the seconds are
    converted, and `test_no_call_site_cuts_the_opening_without_the_floor`
    fails on a call site that forgets it.
    """
    if not text:
        return "", ""
    index = ClauseCutter(first_min_chars=first_min_chars)._first_boundary(text)
    if index is None or index + 1 >= len(text):
        return "", text
    off = index + 1
    while off < len(text) and text[off].isspace():
        off += 1
    return text[:off], text[off:]
