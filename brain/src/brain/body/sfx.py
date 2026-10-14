"""The three sounds the old app made that were not speech, given their caller.

Task 39 Part F.2. `v2.build_sfx` was written by Part A.3 with the rest of the
v2 emitters and **had no caller anywhere in `brain/src/brain`**. The body's half
was finished and waiting: `body/shell/audio.py:_on_sfx` handles the frame,
`body/shell/sfx.py` renders nine banks at construction (361,564 bytes,
synthesised, no asset file), `beeps_enabled` is true, and `sfx.played` on the
body's `/status` has read **0 for the whole life of the shell**. The robot has
never made a sound that was not speech.

WHAT THIS SENDS, AND WHY EXACTLY THESE THREE

  `docs/rules/body-audio.md` sections 13 and 14 extract the old app's sfx
  behaviour, and a read of `~/Repos/RRRobot` at `487a4db` gives the cadence
  each sound actually had. Of the nine banks, **three are events the brain
  owns** -- it is the brain that knows a turn was admitted, the brain that
  knows a reply is being waited for, and the brain that calls a tool -- and
  those three are the ones here:

  1. **The acknowledgement chirp.** Task 39 Part G, and see THE ACK CHIRP
     below: it is the sound Ryan asked for on 2026-09-15 ("yes I would like an
     acknowledgement chirp"), and it is suppressed by exactly the two
     conditions the old app suppressed it by.

     **WHERE IT FIRES DEPENDS ON WHO PRODUCED THE TURN (task 143 item 5,
     ruled 2026-10-05).** For a turn A PERSON spoke it is at the ack, as it
     always was, and means "I heard you". For a turn the ROBOT produced there
     is no utterance to acknowledge, the tone is a PROMISE OF SPEECH, and it
     fires at the reply's FIRST WORD instead -- or never, if there is no first
     word. The measurement that ordered the move is in WHERE THE CHIRP GOES
     below.

  2. **The filler on a long hold.** The old app armed a delayed task the moment
     the brain's ack came back with a real `run_id`
     (`audio_coordinator.py:1762`, right after the null-run early return at
     `:1746-1752`, whose comment is "Stay silent (no chirp, no thinking loop)")
     and cancelled it on the first reply delta. The delay is
     `_THINKING_DELAY_S: Final[float] = 1.0` (`audio_coordinator.py:107`),
     declared as "How long chat.send is allowed to wait for a first reply delta
     before the looping 'thinking' sound starts... Cancelled on first delta (no
     sound at all) for the median case (~700 ms response)". **That is this
     module's whole shape**, moved one hop upstream: the brain now arms the
     timer, because under body protocol v2 the brain is what knows.

  3. **The tool chirp, on tool START only.** `main.py:641-643` wires
     `set_on_tool_call(lambda _name: self.audio.bridge.play_tool_chirp())` to
     the brain's `tool_call` frame, which the old brain broadcast *before*
     executing ("Surface the call AS IT HAPPENS", `engine.py:1289-1291`).
     **There is no tool-end or tool-result frame in that protocol at all** --
     one `"type": "tool"` broadcast exists in the whole of the old brain -- so
     one chirp per call, at the start, is not a choice this module is making.
     This brain's `turn/engine.py:2644` emits the same frame at the same point.

WHAT THIS DELIBERATELY DOES NOT SEND, AND THAT IS MOST OF THEM

  A sound the person did not ask for is worse than silence, and six of the nine
  banks are not the brain's to fire:

  * `clobber` and `reject` are **VAD facts**. The clobber beep is queued after
    `speaker.clear()` on a barge that interrupted audible audio, and the
    ordering is the rule (13); `reject` needs the retracted burst's duration
    against `_REJECT_BEEP_MIN_DURATION_S = 0.5`. Both are known on the body,
    at the moment they happen, and neither survives the trip to the brain and
    back with its timing intact.
  * `face_lock` is a **camera fact** -- the genuine scanning-to-tracking edge
    (`camera_worker.py:1588-1590`), deliberately not the CALM_HOLD re-acquire.
  * `greeting` is the first sound the app makes, at its own startup, before any
    brain is necessarily reachable.
  * `ack` was left out by Part F.2 for want of the speaker state, and Part G
    is that state arriving. It is sent here now; see THE ACK CHIRP below.
  * `thinking_intro` is not sent by anybody: the body plays it itself as phase
    one of the loop (`_start_thinking_loop`), exactly as the old app did.

THE ACK CHIRP: WHERE THE DECISION IS MADE, AND WHY IT IS NOT LATER

  Ryan, 2026-09-15: "yes I would like an acknowledgement chirp". The rule is
  the old app's, and the old app's rule is ONE LINE
  (`audio_coordinator.py:1589-1591`):

      play_chirp = not (reply_was_audible or clobbered_tts)
      if supersedes_run_id is not None:      # MERGE resend: one chirp per
          play_chirp = False                 # utterance

  **Read around it and both terms turn out to be facts about the PAST.**
  `reply_was_audible` is `phase is ReplyPhase.SPEAKING` (`:1508`) sampled
  BEFORE this utterance is routed -- "the robot was talking when you talked",
  not "the robot will talk". `clobbered_tts` (`audio_ipc.py:316-324`) is "this
  final interrupted TTS audio that was already playing". The comment above the
  line says so in the app's own words: "`play_chirp` carries the barge-in skip
  condition (no chirp piled on top of a just-cleared speaker)." And the chirp
  itself fires at the ACK (`:1759-1760`, `if play_chirp: self.bridge.
  play_filler()`), immediately, in the same breath as arming the filler.

  So the decision point for A PERSON'S TURN is **the `user_message_ack` frame
  carrying a real `run_id`** -- in practice the `user_message` frame one
  statement later, which is where the two fields that say a person produced it
  arrive (see WHERE THE CHIRP GOES) -- and that is the FIRST instant every fact
  the SUPPRESSION rule needs is certain:

    * *the turn was admitted* -- `run_id` is null exactly when a gate dropped
      it (contract 4.2), and a gate decision is final. Before the ack this is
      unknown; after it, it never changes.
    * *the robot was audible when the person spoke* -- the gateway reports
      both edges of that already (`gateway_voice/driven.py:RunObserver._speech`,
      "the first streamed token" and "the last audio chunk is out"), and the
      ack frame is observed here SYNCHRONOUSLY on the broadcast, before the
      observer's own pump has resumed to consume it. So `speaking` still holds
      the previous reply's answer at exactly the moment the rule asks.
    * *the person cut the previous reply off* -- the `run_state: aborted`
      terminal carrying one of the body's own closed reasons has already gone
      out (contract 3.2; the Pi's barge is `chat.abort` then `chat.send`).

  **A later decision point was considered and rejected on the measurement.**
  "No audible reply is coming" -- the run reaching a terminal with
  `speech_outcome: silent`, or no driven socket attaching -- is knowable, but
  only afterwards, and results 39 says how long afterwards: the clause hold is
  capped at 4.0 s and was **measured at its cap** (`hold_release: "cap"`,
  `hold_s` 4.001), `t_first_chunk_ms` across F.2's four `tts_trace` rows is
  575-599 ms, and the slowest measured attach-to-first-audio is therefore
  **~4.6 s**. A chirp that waits for that certainty arrives four and a half
  seconds after the person stopped talking, which is a chirp arriving after
  they have moved on. **A late chirp is worse than none**, so there is no
  bound here and no timer: for a person's turn the rule is evaluated once, at
  the ack, and the answer is already known.

  **THAT ARGUMENT IS ABOUT HIS TURNS AND DOES NOT CARRY TO THE ROBOT'S OWN**,
  which is what task 143 item 5 found: there is nobody waiting to be
  acknowledged, so "late" costs nothing and the only thing the tone can mean
  is "I am about to speak". See WHERE THE CHIRP GOES.

  The same measurement is why the chirp does not need to wait to avoid the
  reply: the `ack` bank renders at 180 ms (`body/shell/sfx.py:ACK_MAX_S` is
  0.25 and asserted), and the FASTEST first audio chunk measured tonight is
  575 ms. The clip is over before the reply's first PCM, which is the property
  `filler_sounds.py:10-20` wrote down -- "total duration <250 ms so it never
  overlaps with the actual TTS reply" -- and tonight's numbers confirm on this
  stack.

  **One chirp per utterance** needs no counter of utterances, and this module
  deliberately does not add one: one ack IS one admitted utterance (contract
  4.2, one `chat.send` -> one ack), and the MERGE resend the old app suppressed
  arrives here as the body's `superseded` / `superseded_merge` abort reason --
  the same terminal the barge does, caught by the same predicate.

WHERE THE CHIRP GOES (task 143 item 5, ruled 2026-10-05)

  THE MEASUREMENT. The arrival greeting of 2026-10-05: `body.sfx` at
  06:16:31.277Z, on `turn_admitted`, and the robot's voice at `body.speaker
  played_s=2.688` 06:16:47.788Z. **16.5 s between the promise and the speech**,
  of which 12.4 s was a cold prefix prefill. The ruling: "the gap is ~14 s and
  not the ~2 s that would have let it stay."

  THE RULE. A turn a PERSON spoke chirps at the ack; a turn the ROBOT produced
  chirps at its FIRST `assistant_delta`, and makes NO SOUND if there never is
  one. `_person_spoke` is the predicate and its docstring carries the argument
  for reading BOTH `via` and `trigger`.

  WHY THE FIRST WORD AND NOT THE FIRST AUDIO. It is downstream of the decision
  to speak -- a token exists, so there is something to say -- and upstream of
  the audio with room to spare: the `ack` bank renders at 180 ms and the
  measured first-token-to-first-TTS-byte gap on that same greeting was
  535.7 ms, so the clip is over before the reply's first PCM. That is the same
  headroom argument this docstring already makes for the ack, in the one other
  place the ordering holds. The first AUDIO chunk is not available here at all
  -- it is the Pi's, reported afterwards on `body.speaker` -- and waiting for
  it would be the late-certainty trade rejected above.

  WHY NO TONE AT ALL ON A REFUSAL. "A tone that promises speech and is then
  refused is worse than no tone." Every refusal upstream of a run --
  `tts_down`, `too_soon`, `capped`, `resting`, `speaking` -- never reaches
  `engine.submit`, so no ack is ever emitted and this tap is never called. The
  three that DO reach a run are SILENT (the robot chose not to speak after
  all), ERROR (a cold engine) and an abort before the first token (a voice
  turn pre-empting the remark): all three reach a terminal with no
  `assistant_delta`, so the `run_state` arm drops the promise and counts it as
  `ack_dropped_unspoken`.

  NOT SPECIAL-CASED PER WAKE KIND. The arrival greeting and the name-ask are
  both `trigger="presence"` from the same `presence.turn_for`, so they take
  one arm by construction; so do a remark (`proactive`) and the inner voice's
  delivery.


THE ACK BANK IS `ack`, AND THAT IS PROVEN ON THE RENDERED BYTES

  The name is not the evidence; the bytes are, by the same method that chose
  `ambient` over `thinking`. What the old app actually PLAYED for the
  acknowledgement is `filler_sounds.build_bank()` -- assigned to
  `_filler_bank` (`audio_subprocess.py:1496`) and picked from by `_play_filler`
  (`:2975`), which is the only consumer. Its render has three properties:
  peak `_PEAK_AMPLITUDE = 0.18` (`filler_sounds.py:57`), pitch ASCENDING in
  every clip (C5->G5, A4->E5, a 500->800 Hz sweep), and every clip at most
  180 ms.

  Decoding all eleven of the shell's rendered banks and measuring them, `ack` is
  the ONLY bank that is all three -- 0.180 peak, 0.180 s, and a second half
  higher in pitch than the first (511->878, 544->989, 478->833 Hz). The one
  other ascending bank, `greeting`, renders at 0.360 s (over `ACK_MAX_S`) and
  0.160 peak; `clobber` descends (707->507); `reject` and `face_lock` are flat
  single tones at 0.100. `tests/rules/test_body_sfx.py` asserts this on the
  decoded PCM, not on the constants.

THE LOOP BANK IS `ambient`, NOT `thinking`, AND THAT IS NOT A TYPO

  The old app's two-phase wait is one `_thinking_intro_bank` clip and then a
  loop over **`_ambient_bank`** (`audio_subprocess.py:2434-2442`, then
  `2443-2466`). `build_thinking_bank` is built at boot and reached only as the
  fallback `self._ambient_bank or self._thinking_bank` (`:2443`) -- and
  `_ambient_bank` is never empty, so in service **the `thinking` bank never
  played a single clip**. The shell reproduces the split faithfully: its
  `ambient` bank is rendered at `think * 0.6` and its `thinking` bank at
  `think`, matching the old peaks (`_AMBIENT_PEAK = 0.040 * _THINKING_VOL`
  against the intro's `0.21`). Sending `thinking` would work, and would be
  louder than anything the robot has ever played under a reply. So: `ambient`.

WHAT THE BODY DOES WITH IT, WHICH IS WHY THERE IS NO TIMER DOWNSTREAM

  `_on_sfx` dispatches `thinking` and `ambient` into `_start_thinking_loop`,
  whose cadence is the speaker's backpressure and never a clock (rules 14, "the
  loop is `while not stop: pick a clip; await speaker.write(clip)`"). It also
  breaks itself the moment a speech run starts. The `stop` frame this tap sends
  on the first delta is therefore the second of two independent stops, not the
  only one -- which is the right way round for a sound that must not outlive
  the wait it fills.
"""

from __future__ import annotations

import asyncio
import logging
from collections import OrderedDict
from collections.abc import Callable
from typing import Any

from ..row_keys import (
    BODY_SFX_EVENT,
    BODY_SFX_SUPPRESSED_EVENT,
    EVENT,
    SFX_SUPPRESSED,
    SFX_SUPPRESSED_CLOBBERED,
    SFX_SUPPRESSED_SPEAKING,
)
from . import v2

log = logging.getLogger(__name__)

Frame = dict[str, Any]

#: `audio_coordinator.py:107`'s `_THINKING_DELAY_S`, carried whole with its
#: reason: "Cancelled on first delta (no sound at all) for the median case
#: (~700 ms response)". It is a value to re-measure against this brain's
#: latency, not a constant of nature -- but it is carried rather than invented,
#: because the number a person already lived with is the safe starting point
#: for a sound they did not ask for. Note the old app's own docstrings still
#: say "3 s" in two places (`audio_ipc.py:181`, `filler_sounds.py:1074`); the
#: live value was 1.0, and `docs/rules/body-audio.md` section 17 is the list of
#: comments that disagree with their code.
THINKING_DELAY_S = 1.0

#: The bank the wait LOOPS. See the module docstring: the old app looped
#: ambient and never played the `thinking` bank at all.
THINKING_BANK = "ambient"

#: One chirp per tool call, at the call's start. There is no end frame.
TOOL_BANK = "tool"

#: The acknowledgement chirp, chosen on the RENDERED BYTES and not on the
#: name -- see THE ACK BANK section of the module docstring, and
#: `tests/rules/test_body_sfx.py`, which decodes all nine of the shell's banks
#: and asserts this is the only one that matches what the old app played.
ACK_BANK = "ack"

#: Contract 3.2's abort reasons that mean **the person ended the previous
#: reply**, which is `clobbered_tts` and the MERGE resend of
#: `audio_coordinator.py:1589-1591` arriving as one fact instead of two.
#:
#: Every member is checked against `v2.ABORT_REASONS` + `v2.LEGACY_ABORT_REASONS`
#: by a test, for the reason `SFX_BANKS` is checked against the shell's asset
#: list: a reason spelled wrong here is a suppression that silently never
#: fires. The engine's own causes (`preempt`, `stall-timeout`, `shutdown`,
#: `queue-age-cap`, `reset`) are deliberately absent -- nobody spoke -- and an
#: abort the body sent with NO reason at all is caught by `why.is_body_barge`
#: instead, which is what RRRobot sends and what `WHY_BODY_ABORT` is for.
CLOBBER_ABORT_REASONS: tuple[str, ...] = (
    "barge_in",
    "superseded",
    "superseded_merge",
    "superseded-merge",
)

#: How many sessions' pending waits are tracked at once. A bound, not a
#: tuning: this brain serves one robot and `reachy` is the only session that
#: has ever reached a body, but a tap that grew a dict entry per session id
#: for ever is the fault `look.py:MAX_LIVE_RUNS` exists to refuse.
MAX_LIVE_SESSIONS = 8


class _Wait:
    """One session's pending or running filler, and nothing else.

    `timer` is armed and cancelled; `playing` says whether a `stop` is owed.
    Both are needed: a wait cancelled before the delay elapsed must NOT send a
    stop for a loop that never started, or the body pops a `_sfx_stop` entry
    that is not there and the next real stop has nothing to set.
    """

    __slots__ = ("run_id", "timer", "playing")

    def __init__(self, run_id: str) -> None:
        self.run_id = run_id
        self.timer: asyncio.TimerHandle | None = None
        self.playing = False


class SfxTap:
    """`frame_tap`-shaped: wraps `broadcast`, watches, and puts `sfx` on it.

    Modelled on `look.py:LookAtTap`, including the two rules that matter more
    than anything this class decides: **the robot is served first** (the
    downstream call happens before a single byte is looked at), and **the tap
    never breaks the broadcast** (every observation is inside a `try`, because
    a reply must not be lost over a beep).
    """

    def __init__(
        self,
        downstream: Callable[[str, Frame], None],
        *,
        delay_s: float = THINKING_DELAY_S,
        max_sessions: int = MAX_LIVE_SESSIONS,
        ledger: Callable[[dict[str, Any]], Any] | None = None,
    ) -> None:
        self.downstream = downstream
        #: One `body.sfx` row per frame SENT. `None` is a tap with no store
        #: behind it -- every test that is not about the record, and a brain
        #: assembled without one -- and it costs the counters below nothing.
        self.ledger = ledger
        self.rows = 0
        self.row_errors = 0
        self.delay_s = float(delay_s)
        self.max_sessions = max_sessions
        self._waits: OrderedDict[str, _Wait] = OrderedDict()
        #: **The one bit of state Part G adds**, and the only fact the rule
        #: needs that nothing on the wire still holds at the ack: the person
        #: cut the previous reply off. The terminal that says so goes out
        #: BEFORE the ack it suppresses (the Pi's barge is `chat.abort` then
        #: `chat.send`), so it has to be latched for exactly one ack. Bounded
        #: by `max_sessions` like `_waits`, and popped by the ack it belongs
        #: to whether or not that ack chirps -- a latch left set would
        #: suppress the NEXT utterance too.
        #:
        #: It is NOT a second record of a turn: it holds no run, no text and
        #: no count, it is written only from the terminal frame this tap
        #: already reads, and it is consumed once.
        self._clobbered: OrderedDict[str, str] = OrderedDict()
        #: **TASK 143 ITEM 5: THE RUN THAT HAS BEEN ACKED AND NOT YET CHIRPED.**
        #: session_id -> run_id, bounded like `_clobbered` and consumed exactly
        #: once. A turn a PERSON spoke clears it on the `user_message` frame
        #: that arrives microseconds later and chirps there; a turn the ROBOT
        #: initiated keeps it until the first `assistant_delta`, which is
        #: immediately before the audio. A run that never produces a delta --
        #: refused, SILENT, ERROR, aborted -- clears it at its terminal and
        #: makes NO SOUND, which is the whole point: a tone that promises
        #: speech and is then refused is worse than no tone.
        self._promised: OrderedDict[str, str] = OrderedDict()
        #: `reply_was_audible` (`audio_coordinator.py:1508`), relayed rather
        #: than re-derived. `gateway_voice/driven.py:RunObserver._speech` owns
        #: this fact -- "the first streamed token" to "the last audio chunk is
        #: out" -- and `brain/app.py:_on_speech` is already the one line
        #: between it and the rest of the brain; `note_speech` is a second
        #: reader on that same line. Defaults False, which is a brain with no
        #: voice gateway mounted: nothing can be audible, so every admitted
        #: turn chirps.
        self.speaking = False
        self.armed = 0
        self.filler_sent = 0
        self.filler_stopped = 0
        self.tool_sent = 0
        self.cancelled_before_sound = 0
        #: Acks carrying a real `run_id`: **the denominator**, and the count
        #: of admitted utterances by contract 4.2's own definition (one
        #: `chat.send` -> one ack). The reading on `/health` is
        #: `ack_sent / utterances`, never the raw count.
        self.utterances = 0
        self.ack_sent = 0
        #: The two suppressions, told apart. A ratio below 1 with both of
        #: these at 0 would mean a third cause nobody has named yet.
        self.ack_suppressed_speaking = 0
        self.ack_suppressed_clobbered = 0
        #: TASK 143 ITEM 5, the two halves of where the chirp went, so the
        #: reading below can say which rule each utterance took.
        self.ack_at_ack = 0
        self.ack_at_first_word = 0
        #: TASK 169, RYAN 2026-10-14: filler timers DISARMED because the turn
        #: was the robot's own social bid. **Its own counter and not
        #: `cancelled_before_sound`**, which means "the reply beat the delay"
        #: -- a good outcome of the wait. This means "there was no wait to
        #: fill", a different silence, and folding them would make one name
        #: carry two meanings (the counter-whose-meaning-changes rule).
        self.social_silent = 0
        #: Runs acked that reached a terminal with no reply delta, and so made
        #: NO SOUND. **The number that says the promise rule is working**: a
        #: refused remark, a SILENT run, an engine error. Before task 143 item 5
        #: every one of these had already chirped.
        self.ack_dropped_unspoken = 0
        #: TASK 111 D.4: `body.sfx_suppressed` rows written for the two above.
        #: Counted SEPARATELY from `rows`, whose whole reading is "one per
        #: frame SENT" -- a suppression sends no frame, so folding these in
        #: would break the one check the record has on itself.
        self.suppressed_rows = 0

    def __call__(self, session_id: str, frame: Frame) -> None:
        try:
            self.downstream(session_id, frame)
        finally:
            try:
                self._observe(session_id, frame)
            except Exception:  # noqa: BLE001 - never break the broadcast
                log.exception(
                    "sfx: the tap raised on a %s frame", (frame or {}).get("type")
                )

    def snapshot(self) -> dict[str, Any]:
        """`health()["body"]["sfx"]`. Counters only; no state is exported.

        `utterances` beside `ack_sent` is the point: **the ratio is the
        reading**. A window sees "the robot acknowledged 9 of 11 turns" and
        the two suppression counters say why the other two were silent, which
        is three different silences told apart rather than one number that
        could mean any of them.
        """
        return {
            "armed": self.armed,
            "filler_sent": self.filler_sent,
            "filler_stopped": self.filler_stopped,
            "tool_sent": self.tool_sent,
            "cancelled_before_sound": self.cancelled_before_sound,
            "waiting": len(self._waits),
            "utterances": self.utterances,
            "ack_sent": self.ack_sent,
            "ack_suppressed_speaking": self.ack_suppressed_speaking,
            "ack_suppressed_clobbered": self.ack_suppressed_clobbered,
            #: TASK 143 ITEM 5. `ack_at_ack + ack_at_first_word` is `ack_sent`
            #: less the two suppressions, and the split says which rule each
            #: took; `ack_dropped_unspoken` is the promises that were never
            #: made, which is the reading the move exists for.
            "ack_at_ack": self.ack_at_ack,
            "ack_at_first_word": self.ack_at_first_word,
            "ack_dropped_unspoken": self.ack_dropped_unspoken,
            #: TASK 169. Read against `utterances`: a social bid that was
            #: admitted and made no thinking noise. A zero here with social
            #: runs in the window means the suppression is not reaching them.
            "social_silent": self.social_silent,
            "speaking": self.speaking,
            #: The record's own health. `rows` below the frames sent, or
            #: `row_errors` off zero, means the ledger is not the instrument
            #: it claims to be -- which is the failure a missing instrument
            #: cannot report about itself.
            "rows": self.rows,
            #: TASK 111 D.4. Beside `rows` and not inside it: `rows` is one
            #: per frame sent and this is one per frame deliberately NOT sent,
            #: so `suppressed_rows` against the two counters above is the same
            #: self-check on the record that `rows` is for the frames.
            "suppressed_rows": self.suppressed_rows,
            "row_errors": self.row_errors,
        }

    def note_speech(self, active: bool, reason: str = "") -> None:
        """The gateway's `(active, reason)`, relayed. **One reader, no record.**

        `brain/app.py:_on_speech` is called on the first streamed token of a
        reply and again when its last audio chunk is out (task 14 Part D,
        `REWRITE-PLAN.md` 6.1). This is a second consumer of that same call,
        not a second derivation: nothing here decides when speech starts or
        ends, and a missed call makes the tap chirp, never double-speak.

        Signature note: `_on_speech` carries no `session_id`, because the yield
        valve it feeds is process-wide for the same reason -- one robot, one
        session. The flag here follows it rather than inventing a per-session
        answer the gateway does not have.
        """
        self.speaking = bool(active)

    def close(self) -> None:
        """Cancel every pending timer. For a test's teardown and a shutdown."""
        for wait in list(self._waits.values()):
            self._disarm(wait)
        self._waits.clear()
        self._clobbered.clear()
        self._promised.clear()

    # -- the watch ----------------------------------------------------------

    def _observe(self, session_id: str, frame: Frame) -> None:
        if not isinstance(frame, dict):
            return
        kind = frame.get("type")
        run_id = str(frame.get("run_id") or "")

        if kind == "user_message_ack":
            # The old app's exact gate: a turn the brain DROPPED acks with
            # `run_id: null` (`turn/engine.py:586`) and the robot stays silent
            # -- no chirp, no thinking loop (`audio_coordinator.py:1746-1752`).
            # An empty room, a resting name-gate: nothing the person needs a
            # sound about, because nothing is being waited for.
            if run_id:
                # **TASK 143 ITEM 5: THE CHIRP IS NO LONGER SENT HERE.** The
                # filler is still armed here -- that is about the WAIT and is
                # unchanged -- and the chirp now waits for the next frame,
                # which says whether a person spoke this turn.
                #
                # WHY: for a turn Ryan spoke, the ack and the audio are
                # seconds apart and the chirp means "I heard you". For a turn
                # the ROBOT initiated there is no utterance to acknowledge and
                # the tone is a PROMISE OF SPEECH -- and on 2026-10-05 06:16
                # that promise was 16.5 s early (`body.sfx` 06:16:31.277Z,
                # `body.speaker played_s=2.688` 06:16:47.788Z). Worse, a
                # promise the run then refuses (`tts_down`, `too_soon`, a
                # SILENT reply, an engine error) was a tone followed by
                # nothing at all.
                #
                # `_arm` still first, for its own reason: a stale filler
                # loop's `stop` must go out ahead of any chirp, as the old
                # app's `_cancel_inflight` called `_stop_thinking()` before
                # the send.
                self.utterances += 1
                self._arm(session_id, run_id)
                self._promise(session_id, run_id)
            return

        if kind == "user_message":
            # **THE CLASSIFICATION, AND THE ONLY FRAME THAT CARRIES IT.**
            # `frames.user_message` has `via` and `trigger` (contract 4.2) and
            # the engine emits it synchronously on this same broadcast
            # immediately after the ack (`turn/engine.py:2411`), so a person's
            # chirp lands at the instant it always did -- the next frame, not
            # the next second. Ryan asked for the acknowledgement chirp
            # (2026-09-15) and nothing about his turns changes.
            # **TASK 169: NO THINKING NOISES ON THE ROBOT'S OWN SOCIAL BID**
            # (Ryan, 2026-10-14: "I'd rather the robot not make the thinking
            # beeps on a internal social bid"). A ruling, held whatever the
            # latency turns out to be.
            #
            # WHY HERE AND NOT AT THE ACK, which is where `_arm` runs. The ack
            # frame carries `run_id` and NOTHING ELSE that classifies the turn
            # (`frames.user_message_ack`); this frame is the only one that
            # carries `trigger` (contract 4.2), and the engine emits it
            # SYNCHRONOUSLY on this same broadcast immediately after the ack
            # (`turn/engine.py:2415-2434`), so the armed window is zero-length
            # in production -- no loop iteration separates them and
            # `THINKING_DELAY_S` is 1.0 s. That ordering is load-bearing, so it
            # is PINNED by a test that drives the real engine rather than
            # planted frames, and the `if run.turn.text:` guard the frame sits
            # behind is pinned too (`remark_turn`'s text is the DIRECTIVE, so
            # it is non-empty by construction -- a future change that empties
            # it would silently restore the beeps).
            #
            # `_arm` STAYS at the ack: its cancel-and-replace stops a previous
            # turn's loop, and moving it would make a stale filler outlive the
            # run it was filling for.
            #
            # THE COMPARISON IS THE ONE TRIGGER, NEVER `person_triggers()`.
            # That set is voice+web, so its complement is every robot-initiated
            # turn -- the presence greeting, the name-ask, the inner voice and
            # its two delivery kinds. Ryan ruled on the SOCIAL BID; suppressing
            # the filler for an arrival greeting would be a behaviour change
            # nobody asked for, and the widened list is exactly the
            # `_turn_source` shape this repo has paid for twice.
            if run_id and _is_social_bid(frame):
                self._suppress_social(session_id, run_id)
            if run_id and self._promised.get(session_id) == run_id and _person_spoke(
                    frame):
                self._promised.pop(session_id, None)
                self.ack_at_ack += 1
                self._chirp(session_id, run_id)
            return

        if kind == "tool_call":
            # Tool START. `_on_sfx` writes one clip -- and THE SHELL'S SPEAKER
            # DOES NOT MIX. This comment said it did ("the old app's 'the
            # ambient keeps flowing underneath'") and that was never true of
            # this body: `SpeakerBuffer` is one serial FIFO shared by speech
            # and filler, as `drop_filler`'s own docstring says ("Filler and
            # speech share one FIFO"). Nothing is summed; `pull` hands the
            # device whole chunks in the order they were written.
            #
            # THE CONSEQUENCE, which is the half nobody carried across. The
            # module docstring's argument at :118-121 -- the clip is over
            # before the reply's first PCM -- is true of the ACK because the
            # ack PRECEDES the reply. A tool cue has no such property: a call
            # made mid-reply is queued BEHIND whatever speech is already in
            # the FIFO, so it plays in the pause after the sentence rather
            # than at the call (on the night this was found, ~1.4 s behind).
            # A cue sent BEFORE the reply is the other ordering and it is the
            # common one; that path needed the body's `cue=True`, or the
            # run-start filler flush deleted the clip outright
            # (`body/shell/audio.py`, `SpeakerBuffer._pending`, 2026-09-23).
            self.tool_sent += 1
            self._send(session_id, TOOL_BANK, run_id=run_id or None)
            return

        if kind == "assistant_delta":
            # The first word of the reply. The wait is over whether or not it
            # ever made a sound -- and in the median case it did not, which is
            # the design.
            #
            # **AND IT IS WHERE A ROBOT-INITIATED TURN CHIRPS (task 143 item
            # 5).** Downstream of the decision to speak -- the model has
            # produced a token, so there is something to say -- and upstream
            # of the audio: the `ack` bank renders at 180 ms
            # (`body/shell/sfx.py:ACK_MAX_S`) and the measured gap from the
            # first token to the first TTS byte was 535.7 ms on the 06:16
            # greeting, so the clip is over before the reply's first PCM. That
            # is the same headroom argument the module docstring makes for the
            # ack, in the one other place the ordering holds.
            #
            # `_end` FIRST, so the stale filler's `stop` goes out ahead of the
            # chirp -- the ordering rule from the ack path, unchanged.
            promised = self._promised.get(session_id) == run_id and bool(run_id)
            self._end(session_id, run_id)
            if promised:
                self._promised.pop(session_id, None)
                self.ack_at_first_word += 1
                self._chirp(session_id, run_id)
            return

        if kind == "run_state":
            # Contract 4.5's one terminal. An aborted or errored run ends the
            # wait exactly as a finished one does; a filler that outlived its
            # run is the worst version of this sound.
            if _person_cut_it_off(frame):
                self._latch_clobbered(session_id, run_id)
            # **TASK 143 ITEM 5: A PROMISE THE RUN DID NOT KEEP MAKES NO
            # SOUND.** A run that reaches its terminal with no `assistant_delta`
            # said nothing -- SILENT, ERROR, an abort before the first token,
            # and every refusal upstream of a run never gets here at all -- so
            # the latch is dropped and counted rather than chirped. This is the
            # case the ruling names: a tone that promises speech and is then
            # refused is worse than no tone.
            if run_id and self._promised.get(session_id) == run_id:
                self._promised.pop(session_id, None)
                self.ack_dropped_unspoken += 1
                log.debug("sfx: no chirp for run %s (it reached %s unspoken)",
                          run_id, frame.get("state"))
            self._end(session_id, run_id)

    # -- the acknowledgement --------------------------------------------------

    def _chirp(self, session_id: str, run_id: str) -> None:
        """`play_chirp = not (reply_was_audible or clobbered_tts)`, evaluated.

        The latch is consumed FIRST and unconditionally. A clobber that was
        also suppressed by `speaking` must not stay set for the next
        utterance: that would turn one barge into two silent turns, and the
        person would read the second as the robot not hearing them.
        """
        clobbered = self._clobbered.pop(session_id, None)
        if self.speaking:
            # `reply_was_audible`. The robot is talking right now -- the old
            # app's comment is "no chirp piled on top of a just-cleared
            # speaker", and the shell has no guard of its own here: its
            # `_on_sfx` writes a one-shot clip straight to the speaker, where
            # the old app's `_play_filler` refused while a streaming session
            # was open (`audio_subprocess.py:2961-2971`). This IS that guard.
            self.ack_suppressed_speaking += 1
            log.debug("sfx: no ack chirp for run %s (the robot is speaking)", run_id)
            # TASK 111 D.4. After the counter and the log, before the return:
            # the row is the durable half of both. Off the frame path -- no
            # frame is waiting on it, because the whole point of this branch is
            # that none is sent.
            self._write_suppressed_row(session_id, run_id, SFX_SUPPRESSED_SPEAKING)
            return
        if clobbered is not None:
            # `clobbered_tts`, and the MERGE resend's "one chirp per
            # utterance" -- the same terminal carries both.
            self.ack_suppressed_clobbered += 1
            log.debug(
                "sfx: no ack chirp for run %s (run %s was cut off)", run_id, clobbered
            )
            self._write_suppressed_row(
                session_id, run_id, SFX_SUPPRESSED_CLOBBERED, clobbered_run=clobbered
            )
            return
        self.ack_sent += 1
        self._send(session_id, ACK_BANK, run_id=run_id)

    def _promise(self, session_id: str, run_id: str) -> None:
        """Latch this run as acked-and-not-yet-chirped. TASK 143 ITEM 5.

        Cancel-and-replace, like `_arm`: a second ack on the same session
        supersedes the first, and the superseded run's promise is DROPPED
        rather than carried -- a chirp for a run nobody is waiting on any more
        is the stale-filler fault in a one-shot sound.
        """
        previous = self._promised.pop(session_id, None)
        if previous is not None and previous != run_id:
            self.ack_dropped_unspoken += 1
            log.debug("sfx: run %s was superseded before it chirped", previous)
        self._promised[session_id] = run_id
        self._promised.move_to_end(session_id)
        while len(self._promised) > self.max_sessions:
            self._promised.popitem(last=False)

    def _latch_clobbered(self, session_id: str, run_id: str) -> None:
        self._clobbered[session_id] = run_id
        self._clobbered.move_to_end(session_id)
        while len(self._clobbered) > self.max_sessions:
            self._clobbered.popitem(last=False)

    # -- the wait -----------------------------------------------------------

    def _arm(self, session_id: str, run_id: str) -> None:
        """Cancel-and-replace, as `_kick_thinking_delay` is.

        Back-to-back turns must not stack two timers: the second ack replaces
        the first wait rather than adding to it, and the first wait's loop --
        if it had started -- is stopped on the way out, because the run it was
        filling for is no longer the one being waited on.
        """
        previous = self._waits.pop(session_id, None)
        if previous is not None:
            self._stop_if_playing(session_id, previous)

        wait = _Wait(run_id)
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            # No loop: a synchronous caller, which in this repo is a test that
            # is not exercising the wait. The tool chirp above still works, and
            # a filler that cannot be scheduled is silence -- the safe failure.
            log.debug("sfx: no running loop; the filler for run %s is not armed", run_id)
            return
        wait.timer = loop.call_later(self.delay_s, self._fire, session_id, run_id)
        self._waits[session_id] = wait
        self._waits.move_to_end(session_id)
        self.armed += 1
        while len(self._waits) > self.max_sessions:
            dropped_id, dropped = self._waits.popitem(last=False)
            self._disarm(dropped)
            log.info("sfx: dropped the pending filler for session %s (bound)", dropped_id)

    def _fire(self, session_id: str, run_id: str) -> None:
        """The delay elapsed with no reply delta. Start the loop."""
        wait = self._waits.get(session_id)
        if wait is None or wait.run_id != run_id:
            return
        wait.timer = None
        wait.playing = True
        self.filler_sent += 1
        self._send(session_id, THINKING_BANK, run_id=run_id)

    def _suppress_social(self, session_id: str, run_id: str) -> None:
        """TASK 169. Drop this run's filler wait without counting it as a
        cancel-before-sound.

        Shaped like `_end` deliberately, including the different-run guard: the
        brain can be streaming a previous run while this one is being waited
        for, and dropping the wrong wait is a filler that plays under the reply
        it was meant to precede. It does NOT touch `self._promised`, because the
        CHIRP is a separate decision with its own rule (task 143 item 5 puts a
        robot-initiated turn's chirp at its first word, and a bid that stays
        silent reaches a terminal unspoken and is counted there).

        `_stop_if_playing` is called for completeness rather than because it can
        fire today: the trigger-carrying frame arrives in the same synchronous
        broadcast as the ack, so nothing has had 1.0 s to start playing. If that
        ordering ever changes, this stops the loop instead of leaving it on.
        """
        wait = self._waits.get(session_id)
        if wait is None:
            return
        if run_id and wait.run_id != run_id:
            return
        self._waits.pop(session_id, None)
        self._disarm(wait)
        self._stop_if_playing(session_id, wait)
        self.social_silent += 1

    def _end(self, session_id: str, run_id: str) -> None:
        wait = self._waits.get(session_id)
        if wait is None:
            return
        # A delta or terminal for a DIFFERENT run leaves this wait alone: the
        # brain can be finishing a previous run's stream while the new one is
        # still being waited for, and ending the wrong wait is a filler that
        # keeps playing under the reply it was supposed to precede.
        if run_id and wait.run_id != run_id:
            return
        self._waits.pop(session_id, None)
        if wait.timer is not None:
            self.cancelled_before_sound += 1
        self._disarm(wait)
        self._stop_if_playing(session_id, wait)

    def _stop_if_playing(self, session_id: str, wait: _Wait) -> None:
        if not wait.playing:
            return
        wait.playing = False
        self.filler_stopped += 1
        self._send(session_id, THINKING_BANK, run_id=wait.run_id, stop=True)

    @staticmethod
    def _disarm(wait: _Wait) -> None:
        if wait.timer is not None:
            wait.timer.cancel()
            wait.timer = None

    def _send(
        self, session_id: str, bank: str, *, run_id: str | None, stop: bool = False
    ) -> None:
        """One `sfx` frame onto the same broadcast the reply goes down.

        `build_sfx` refuses a bank outside `v2.SFX_BANKS`, so the two names
        this module holds are checked against the body's asset list by
        `tests/rules/test_body_sfx.py` rather than by the robot's silence.

        AND ONE LEDGER ROW PER FRAME (2026-09-23):

            select ts, json from ledger
             where source='gateway' and writer='brain.body'
               and json_extract(json, '$.event') = 'body.sfx'

        Until this line the only record of a cue was `snapshot()`'s in-memory
        counters, which a brain restart wipes -- so "did the robot chirp for
        that tool call, and when" was an hour of reading rather than a query,
        which is exactly what it cost on 2026-09-23. The row is written AFTER
        the frame is on the broadcast, never before, and it cannot fail the
        send: `_write_row` swallows and counts. `frame_ts` is the stamp that
        went out on the wire; the store stamps the row's own `ts` column as it
        writes, so there is no second clock read and no third spelling of the
        same instant. `variant` is `None` and stays `None` -- the body's
        `pick()` is unseeded on purpose and the brain does not know which clip
        played; recording the absence is the honest field.
        """
        frame = v2.build_sfx(bank, run_id=run_id, stop=stop)
        self.downstream(session_id, frame)
        self._write_row(session_id, frame)

    def _write_row(self, session_id: str, frame: Frame) -> None:
        """The record. Never raises, never blocks on anything but the store.

        The tap is in the broadcast chain (emotion -> sfx -> look -> console),
        so this is deliberately four dict lookups and one append: the same
        shape and the same sink `emotion.py:_write_row` uses, which is a
        synchronous SQLite insert under the store's own lock. A record is
        never worth a reply, so the failure path is a counter and a log line.
        """
        self._append({
            EVENT: BODY_SFX_EVENT,
            "session_id": session_id,
            "run_id": frame.get("run_id"),
            "bank": frame.get("bank"),
            "variant": frame.get("cue"),
            "stop": bool(frame.get("stop")),
            "frame_ts": frame.get("ts"),
        })

    def _write_suppressed_row(
        self,
        session_id: str,
        run_id: str,
        cause: str,
        *,
        clobbered_run: str | None = None,
    ) -> None:
        """TASK 111 D.4: the record of a chirp that did NOT happen.

        `_write_row` above is called from `_send` only -- one row per frame
        SENT -- so until this method a suppressed acknowledgement left nothing
        durable at all. The only record was `ack_suppressed_speaking` /
        `ack_suppressed_clobbered` on `/health`, in-memory counters a restart
        zeroes, and they read "untested" for a week while their triggers fired
        dozens of times: a counter whose window nobody was watching is the same
        hole as no counter, one layer down.

        Its own event name rather than a `suppressed` field on `body.sfx`, for
        the reason written above `BODY_SFX_SUPPRESSED_EVENT` in `row_keys`:
        that row means "a frame went out" to every reader of the rows written
        since 2026-09-23.

        `run_id` is the utterance that was NOT acknowledged. `clobbered_run` is
        the run the person cut off, which is the join from this silence to the
        barge that bought it -- and it is `None` on the `speaking` branch,
        which has no second run in it, rather than absent, so both causes read
        the same way in one query.
        """
        self._append({
            EVENT: BODY_SFX_SUPPRESSED_EVENT,
            "session_id": session_id,
            "run_id": run_id,
            # The chirp that would have been sent, so the two names join.
            "bank": ACK_BANK,
            SFX_SUPPRESSED: cause,
            "clobbered_run": clobbered_run,
        }, suppressed=True)

    def _append(self, row: dict[str, Any], *, suppressed: bool = False) -> None:
        """The one `try` both rows go through, so the discipline cannot drift.

        `rows` counts `body.sfx` and `suppressed_rows` counts
        `body.sfx_suppressed`; `row_errors` is shared, because it answers one
        question -- is this tap's record trustworthy at all.
        """
        if self.ledger is None:
            return
        try:
            self.ledger(row)
        except Exception:  # noqa: BLE001 - the instrument never stops the robot
            self.row_errors += 1
            log.exception("sfx: the %s row could not be written", row.get(EVENT))
            return
        if suppressed:
            self.suppressed_rows += 1
        else:
            self.rows += 1


def person_triggers() -> frozenset[str]:
    """The triggers a PERSON arrives on, DERIVED from the admission table.

    TASK 143 ITEM 5. `turn/states.py`'s `PRIORITY` is the one table of these,
    and `voice` and `web` are the two at the top of it; everything else --
    `presence`, `proactive`, `ritual`, `inner_voice`, `iv_proposal`,
    `iv_proposal_deliver` -- is the robot's own. So the set is "every trigger
    whose admission priority equals `voice`'s", never a second list typed here:
    a seventh robot-initiated trigger added to that table joins this answer by
    arithmetic, and `tests/rules/test_presence_greeting_latency.py` already
    pins that nothing but `voice` and `web` reaches 100.

    The import is deferred for `_person_cut_it_off`'s reason: `brain.turn`
    pulls in the run engine, which is this module's peer and not its
    dependency.
    """
    from ..turn.states import PRIORITY

    top = PRIORITY["voice"]
    return frozenset(name for name, level in PRIORITY.items() if level == top)


def _is_social_bid(frame: Frame) -> bool:
    """Is this `user_message` frame the robot's own social bid? (TASK 169.)

    ONE TRIGGER, read from the one place it is spelled. `social/submit.py`
    imports `SOCIAL_TRIGGER` from `turn/states.py` for exactly this reason
    ("so there is ONE spelling and the engine does not import this package"),
    and this is a third reader of that same constant rather than the literal
    `"proactive"` typed a fourth time.

    NOT the complement of `person_triggers()`. That would take in `presence`,
    `ritual`, `inner_voice`, `iv_proposal` and `iv_proposal_deliver` -- five
    other robot-initiated kinds Ryan said nothing about -- and a sixth added to
    the admission table would join by arithmetic, which is the right behaviour
    for the chirp's question ("did a person produce this turn") and the wrong
    one for this ruling ("is this the social bid").

    Never raises, and an unreadable frame reads as NOT a social bid, which
    leaves the filler armed. That is the fail-OPEN direction and it is chosen
    with its eyes open: the alternative silences the filler on every turn whose
    frame cannot be parsed, including Ryan's, and a sound he has lived with
    since 2026-09-15 is not removed by a parse failure. The frame is a dict
    built by `frames.user_message` in the same process, so the except is for
    the broadcast's safety and not for a shape anybody expects.

    The import is deferred for `person_triggers`' reason: `brain.turn` pulls in
    the run engine, which is this module's peer and not its dependency.
    """
    try:
        from ..turn.states import SOCIAL_TRIGGER
        return str(frame.get("trigger") or "") == SOCIAL_TRIGGER
    except Exception:  # noqa: BLE001 - never break the broadcast
        return False


def _person_spoke(frame: Frame) -> bool:
    """Did a PERSON produce this turn, or did the robot produce it itself?

    TASK 143 ITEM 5, and the chirp's whole meaning turns on it: for a person's
    turn the tone says "I heard you" and belongs at the ack (Ryan, 2026-09-15:
    "yes I would like an acknowledgement chirp"); for the robot's own turn
    there is nothing to acknowledge and the tone is a promise of speech, which
    belongs immediately before the speech.

    **BOTH FIELDS, AND THE `and` IS DELIBERATE.** `frames.user_message` carries
    `via` and `trigger` (contract 4.2) and either one alone would do today:

      * `via` is the documented one -- `social/submit.py` states its meaning
        outright, "`via` names the channel a PERSON arrived on, and nobody
        arrived" -- and all four robot-initiated builders set it to None
        (`presence.turn_for`, `submit.remark_turn`, `deliver.proposer_turn`,
        `deliver.deliver_turn`).
      * `trigger` is the one the admission table owns, and every builder sets
        it explicitly because it decides admission priority.

    The reason for the conjunction is that **`Turn.via` and `Turn.trigger` both
    DEFAULT to `"voice"`** (`turn/turns.py:36-37`), so a new robot-initiated
    builder that forgot one would read as a person's on that field alone -- the
    default-that-selects-a-pipeline fault, and the wrong direction here,
    because it brings back a tone 16 s early. Under `and`, getting EITHER field
    right gives the safe answer, and `tests/rules/test_body_sfx.py` drives all
    four production builders and asserts both.

    Never raises, and an unreadable frame reads as the ROBOT's -- which defers
    the chirp to the first word rather than sending it early. That is the
    fail-safe direction for this decision: late is a tone before speech, early
    is a tone before silence.
    """
    try:
        via = frame.get("via")
        trigger = str(frame.get("trigger") or "")
    except Exception:  # noqa: BLE001 - never break the broadcast
        return False
    return bool(via) and trigger in person_triggers()


def _person_cut_it_off(frame: Frame) -> bool:
    """Did THE PERSON end this run, or did the brain?

    `turn/why.py` owns the judgement and this adds none of its own. The
    import is deferred for the reason `gateway_voice/driven.py:_is_barge`
    defers the same one: `brain.turn` pulls in the run engine, which is this
    module's peer and not its dependency. Never raises -- a reason that cannot
    be read is not a clobber, and the cost of being wrong in that direction is
    one extra chirp rather than one missing acknowledgement.
    """
    if str(frame.get("state") or "") != "aborted":
        return False
    reason = frame.get("reason")
    if str(reason or "").strip().lower() in CLOBBER_ABORT_REASONS:
        return True
    try:
        from ..turn.why import is_body_barge

        return is_body_barge(None if reason is None else str(reason))
    except Exception:  # noqa: BLE001
        log.debug("sfx: classifying an abort reason failed", exc_info=True)
        return False


def sfx_tap(downstream: Callable[[str, Frame], None], **kwargs: Any) -> SfxTap:
    """`frame_tap`-shaped constructor, for `brain/app.py`'s wiring line."""
    return SfxTap(downstream, **kwargs)


__all__ = [
    "ACK_BANK",
    "CLOBBER_ABORT_REASONS",
    "MAX_LIVE_SESSIONS",
    "THINKING_BANK",
    "THINKING_DELAY_S",
    "TOOL_BANK",
    "SfxTap",
    "sfx_tap",
]
