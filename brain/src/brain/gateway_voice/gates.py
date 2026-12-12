"""**The Pi's barge-in and echo gates, as gateway rules keyed on `playback`.**

Task 39 Part E; REWRITE-PLAN 6.6 ("the hallucination cascade, the echo and
barge-in gates ... become gateway rules"); `docs/rules/voice-gateway.md`
sections 3, 4, 6, 8 and 9, which are the extraction this table is built from
and which carry every value's source and quoted reason.

WHAT MOVED, AND WHAT CHANGED IN MOVING

  The Pi keyed its gates on TEXT: a `partial` arriving during playback meant
  "the user started talking", and the echo check asked whether the normalised
  partial was a substring of the TTS text it had most recently sent. Both are
  guesses about what the room sounds like, made from what the robot INTENDED to
  say. Body protocol v2's `playback` frame (3.8) reports what the LISTENER has
  actually heard, from the device's own clock, so:

  * the **echo check is a playback-position check**, and the text check is kept
    as a **second vote** -- the position bounds WHICH words could possibly be
    echoing, the text says whether those are the words the microphone heard.
    Neither alone is the answer and the row says which agreed.
  * the **barge-in trigger is Silero onset during playback PLUS the playback
    position**, so the robot's own speech is never a barge.
  * a **barge clears the queue**, as results 30 Part C ruled. That is
    `floor.barge`, already built; this module decides WHETHER, and `session.py`
    calls the floor.

THE END OF PLAYBACK IS NOT `audio.end`. See `playback.py`'s header: `audio.end`
is the gateway's own send ending and is up to 3 s before the listener stops
hearing (task 39 Part D). No rule here reads it, and no rule here CAN: the only
position accessor on this module's input is `PlaybackWindow.heard_through_s()`,
which returns a number only when a real `playback` frame from a trusted device
source produced it. `tests/rules/test_playback_gates.py` walks this file with
`ast` and fails on an identifier `_speaking`, `_utterance_open`, `speaking` or
`audio_end`, and on any comparison against the literal spelling of the
gateway's end frame.

TABLE-DRIVEN, AND WHY THAT IS NOT DECORATION

  Each gate is one `Gate` row: its name, the `reason` it writes on the gate row
  when it decides, its source line in the rules document, the quoted reason the
  value has, and a pure predicate over one frozen `BargeInput`. `decide_barge`
  walks the table in order and returns the FIRST gate that suppresses, plus
  every vote. So:

  * the vocabulary of reasons is a closed tuple (`BARGE_REASONS`) and the gate
    rows task 30 already writes carry it;
  * a gate cannot be added without its source and its reason, because the
    NamedTuple has no defaults for them;
  * the fixture-day test is one case per row, driven through the real
    `decide_barge`, and a row with no case fails the test that walks the table.

WHAT IS NOT EXERCISED YET, SAID HERE RATHER THAN ONLY IN A REPORT

  `CARRIED` holds the rules of sections 3, 8 and 9 whose subject is the BODY's
  speaker and sound banks, not a gateway decision: the prefill cushion, the
  thinking-sound cadence, the ack-chirp gate. They are carried with their
  values, sources and reasons and are marked `exercised=False`, because the
  gateway does not yet act on any of them -- the `sfx` frame that will is slice
  3's body half. `HALLUCINATION_TIERS` is carried the same way and for a harder
  reason, written out at the table.
"""

from __future__ import annotations

import dataclasses
import math
import re
from collections.abc import Callable
from typing import Any, NamedTuple

from .playback import SOURCE_UNREAD, Audible, PlaybackWindow

__all__ = [
    "BARGE_GATES",
    "BARGE_REASONS",
    "CARRIED",
    "ECHO_FRESHNESS_S",
    "ECHO_MIN_WORDS",
    "REASON_ECHO_SHORT",
    "SHORT_ECHO_EVENT",
    "SHORT_ECHO_FROM_POSITION",
    "SHORT_ECHO_FROM_RECENT",
    "SHORT_ECHO_MAX_WORDS",
    "SHORT_ECHO_WINDOW_S",
    "HALLUCINATION_TIERS",
    "BARGE_COOLDOWN_S",
    "BARGE_COOLDOWN_OVERRIDE_S",
    "BARGE_TRUST_WORDS",
    "TRIGGER_COMMIT",
    "TRIGGER_ONSET",
    "TRIGGER_PARTIAL",
    "TRIGGERS",
    "MIN_BARGE_SPEECH_RUN_S",
    "BargeInput",
    "BargeVerdict",
    "Carried",
    "EchoVerdict",
    "Gate",
    "Vote",
    "decide_barge",
    "echo_check",
    "normalise",
    "recent_own_text",
    "short_echo",
]

# =========================================================================
# the values, each with the line of `docs/rules/voice-gateway.md` it came
# from and the reason recorded there
# =========================================================================

#: Rules 4: "`_BARGE_IN_TRUST_WORDS` | `3`; partials shorter than this wait for
#: the final". Reason, quoted: "the robot's own TTS bleeding into the mic chops
#: the user's run into sub-threshold fragments ... A 3+-word transcript is not
#: something Scribe hallucinates from noise" (`audio_subprocess.py:300-309`).
#: Carried unchanged: the reason is about the microphone and the room, and
#: neither moved.
BARGE_TRUST_WORDS = 3

#: Rules 4: "`MIN_BARGE_IN_SPEECH_RUN_S` | `0.4` s of continuous VAD speech".
#: Reason, quoted: "Brief ambient noise (~300 ms) can't pass this; real user
#: barge-in (typically >700 ms ...) passes" (`robot/src/rrrobot/config.py:
#: 278-281`). The VAD that measures it is now the gateway's Silero
#: (`vad.py`), which is the same model at the same window; the number is a
#: property of ambient noise, not of where the detector runs.
MIN_BARGE_SPEECH_RUN_S = 0.4

#: Rules 4: "`BARGE_IN_COOLDOWN_S` / `BARGE_IN_COOLDOWN_OVERRIDE_RUN_S` |
#: `2.5` s / `1.2` s, partial leg only". Reason, quoted: "stops solo partial
#: machine-gunning re-killing each fresh reply" (A3, 2026-07-09 `127b87b`).
#: The override is the shorter cooldown a long speech run earns.
BARGE_COOLDOWN_S = 2.5
BARGE_COOLDOWN_OVERRIDE_S = 1.2
#: The speech run that earns the override. `audio_subprocess.py:2673-2681`
#: gates it on a run long enough to be unmistakably a person; twice the
#: barge-in floor is that run and is written out rather than left implicit.
BARGE_COOLDOWN_OVERRIDE_RUN_S = 2 * MIN_BARGE_SPEECH_RUN_S

#: Rules 4: "`ECHO_FRESHNESS_S` | `5.0` s". Reason: "numeric value: reason not
#: recorded (present in initial commit)" -- carried, and carried as UNEXPLAINED
#: rather than re-derived, which is what the rules document asks for.
ECHO_FRESHNESS_S = 5.0

#: Rules 4: "`_ECHO_CHECK_MIN_WORDS` | `3`". Reason, quoted: "a single common
#: word like 'yes' appears in too many sentences" (`audio_subprocess.py:
#: 2463-2467`). Carried.
ECHO_MIN_WORDS = 3

#: How far past what the listener has heard the echo check will still credit a
#: match. The position is the device's, the microphone frame is a moment old
#: and the STT's partial is a few hundred milliseconds behind that, so an exact
#: "not one sample past the position" test would refuse every true echo. One
#: second is longer than the measured link plus partial latency (18.8 ms p50
#: link, results 31 C.5.2; ~300-400 ms partial lead, rules 4) and far shorter
#: than `ECHO_FRESHNESS_S`, so it cannot become the freshness test by accident.
ECHO_POSITION_SLACK_S = 1.0

#: BRIEF 389: A SHORT ECHO IS NOT A BARGE. `ECHO_MIN_WORDS` keeps the text
#: vote off a one- or two-word transcript, for its own reason ("a single common
#: word like 'yes' appears in too many sentences"), and 388's word legs then
#: let such a turn barge at its commit: an "Okay" of the robot's own voice
#: coming back as a committed turn cut the robot off. So a FINAL of one or two
#: words is tested against a narrower text than the reply -- what the robot
#: itself spoke in the last few seconds -- where "too many sentences" is one:
#:
#:   position known  the tail of the body's `text_played` covering the last
#:                   `SHORT_ECHO_WINDOW_S` of what the listener has heard;
#:   else            the text this gateway handed to the TTS in the last
#:                   `SHORT_ECHO_WINDOW_S` (`BargeInput.tts_recent_text`).
#:
#: The words must appear there IN ORDER AND WHOLE ("okay" is in "Okay, then";
#: "stop" is not, and barges as 388 built). A partial is not tested: rules 4's
#: trust words already hold a one- or two-word partial for its final.
SHORT_ECHO_MAX_WORDS = ECHO_MIN_WORDS - 1
#: "the last 5 s of text": the window is the echo freshness rule's own number.
SHORT_ECHO_WINDOW_S = ECHO_FRESHNESS_S
#: Where the short echo's text came from, on its row.
SHORT_ECHO_FROM_POSITION = "position"
SHORT_ECHO_FROM_RECENT = "recent_text"
#: BRIEF 389: the row a short echo writes (`source='gateway'` ledger), with the
#: matched words: the robot's OWN words, which may be recorded.
SHORT_ECHO_EVENT = "barge_short_echo"

#: BRIEF 388: what put the question to the table. Spelled here rather than
#: imported from `floor.py` so this module keeps its one import; asserted equal
#: to `floor.BARGE_TRIGGERS` by `tests/rules/test_388_a_barge_on_his_words.py`.
#:
#:   onset    Silero's arm, asked on every frame and partial (task 39 Part E,
#:            UNCHANGED by 388: every gate applies exactly as before).
#:   partial  his words on a turn whose onset never armed a barge or was spent:
#:            a partial while the robot is audible OR the floor has a holder.
#:            The trust-word gate still applies -- rules 4: "partials shorter
#:            than this wait for the final" -- and so do the echo, the cooldown
#:            and the crowd gate. The speech-run gate does not: it measures an
#:            onset's run, and this leg has none by definition.
#:   commit   the commit's own final on such a turn. A final, so trust words
#:            and the crowd gate already pass it; the cooldown does not apply,
#:            because its reason is "solo PARTIAL machine-gunning" and a
#:            committed turn is a turn. The echo gate still applies: the
#:            robot's own voice must never be a barge, on any leg.
TRIGGER_ONSET = "onset"
TRIGGER_PARTIAL = "partial"
TRIGGER_COMMIT = "commit"
TRIGGERS: tuple[str, ...] = (TRIGGER_ONSET, TRIGGER_PARTIAL, TRIGGER_COMMIT)

#: `BARGE_REASONS` is closed, and it is what the `speech_dropped` gate rows
#: carry in `barge_gate`. Each is the name of the gate that decided.
REASON_FIRED = "onset_during_playback"
#: BRIEF 388: the same verdict when HIS WORDS decided it -- a partial the
#: gates trust, or the commit's final -- on a turn that never armed an onset.
#: Its own member rather than `REASON_FIRED` because that name says "onset",
#: and a row naming an onset that never happened is the fault this table's
#: vocabulary exists to stop.
REASON_FIRED_WORDS = "words_during_playback"
REASON_NOT_AUDIBLE = "not_audible"
REASON_TRUST_WORDS = "short_partial"
REASON_SPEECH_RUN = "speech_run_too_short"
REASON_COOLDOWN = "cooldown"
REASON_ECHO_POSITION = "echo_position"
REASON_ECHO_TEXT_ONLY = "echo_text_only"
REASON_NAME_GATE = "crowd_without_name"
#: The echo gate's reason when the heard text matched nothing in the reply --
#: there was no candidate echo for the position to confirm or refute, which is
#: a different answer from "the position refuted it" and is spelled so.
REASON_ECHO_NO_MATCH = "no_text_match"
#: Not a suppression: the text matched the robot's own speech and the DEVICE
#: says those words have not been played yet, so the match is not an echo.
#: This is the reading Part D's finding exists for and the one the deployed
#: app could not make; it is in the vocabulary because a barge that fires with
#: this vote on the row is the evidence that the position check earned its
#: keep.
REASON_ECHO_REFUTED = "echo_refuted_by_position"
#: BRIEF 389: a one- or two-word final whose words are in what the robot itself
#: spoke in the last few seconds (`SHORT_ECHO_MAX_WORDS`). Suppresses.
REASON_ECHO_SHORT = "short_echo"
BARGE_REASONS: tuple[str, ...] = (
    REASON_FIRED,
    REASON_FIRED_WORDS,
    REASON_ECHO_NO_MATCH,
    REASON_NOT_AUDIBLE,
    REASON_TRUST_WORDS,
    REASON_SPEECH_RUN,
    REASON_COOLDOWN,
    REASON_ECHO_POSITION,
    REASON_ECHO_TEXT_ONLY,
    REASON_NAME_GATE,
    REASON_ECHO_REFUTED,
    REASON_ECHO_SHORT,
)
#: **EVERY MEMBER ABOVE IS PRODUCED BY A PATH IN THIS MODULE**, asserted by
#: `tests/rules/test_playback_gates.py`. A `position_untrusted` member was
#: drafted here and deleted before it shipped: no path produced it -- the
#: untrusted-position case is already `echo_text_only`, which says the same
#: thing and says which vote decided -- and a declared reason no path can write
#: is a row field that can only ever be absent. The degradation itself is on
#: the row as `barge_position_source`, which carries the body's own value.


# =========================================================================
# the input: one frozen object, and the only position on it is the device's
# =========================================================================


@dataclasses.dataclass(frozen=True, slots=True)
class BargeInput:
    """Everything a barge gate may read. Frozen, and deliberately narrow.

    THERE IS NO `speaking` FIELD. "Is the robot audible" is answered by
    `audible`, which prefers the body's `playback` frame and falls back to the
    gateway's own send state held for `DRAIN_GUARD_S` -- and says which it used.
    THERE IS NO POSITION FIELD EITHER: the position is reached only through
    `playback.heard_through_s()`, which returns `None` for every source a
    threshold may not be tuned against.
    """

    #: The body's last `playback` frame for this session. `PlaybackWindow()` --
    #: the empty one -- is the honest reading for a session that has never sent
    #: a frame, and every rule treats it as "no position", not as position 0.
    playback: PlaybackWindow
    #: The gateway's own "a PCM stream is open on this socket". Named for what
    #: it is. Never used for a position; see the class docstring.
    gateway_sending: bool = False
    #: Seconds since `gateway_sending` last went False, or None if it never has.
    sending_stopped_s: float | None = None

    #: What the microphone's STT just produced, and whether it was a final.
    heard_text: str = ""
    heard_is_final: bool = False
    #: Continuous VAD speech behind this text, in seconds (Silero, `vad.py`).
    speech_run_s: float = 0.0

    #: The reply text the gateway has most recently handed to the TTS engine,
    #: and how old that handing is. The echo check's second vote.
    tts_text: str = ""
    tts_text_age_s: float | None = None
    #: BRIEF 389: the part of it handed over in the last `SHORT_ECHO_WINDOW_S`
    #: -- the short echo's text when the body gives no position. Empty from a
    #: caller that does not fill it, which then reads `tts_text` while fresh.
    tts_recent_text: str = ""

    #: Seconds since this session last barged, or None if it never has.
    since_last_barge_s: float | None = None

    #: Rules 4's multi-person name gate: "with 2+ faces, a partial clobbers only
    #: with the wake-name". `faces` is perception's count; `wake_name_heard` is
    #: whether the heard text carries one of the configured wake names.
    faces: int = 0
    wake_name_heard: bool = False

    #: BRIEF 388. Which leg asked (`TRIGGERS`), and whether the session's
    #: floor has a holder. `floor_held` is read ONLY by the word legs: the
    #: onset leg's audibility is exactly what it was.
    trigger: str = TRIGGER_ONSET
    floor_held: bool = False

    @property
    def on_words(self) -> bool:
        return self.trigger != TRIGGER_ONSET

    @property
    def words(self) -> int:
        return len(self.heard_text.split())

    @property
    def audible(self) -> Audible:
        return self.playback.audible(
            gateway_sending=self.gateway_sending,
            sending_stopped_s=self.sending_stopped_s,
        )


class Vote(NamedTuple):
    """One gate's opinion. `suppress` False is an opinion too, and is kept."""

    gate: str
    reason: str
    suppress: bool
    #: Free-form, for the row: what the gate actually measured.
    detail: str = ""


@dataclasses.dataclass(frozen=True, slots=True)
class BargeVerdict:
    """What `decide_barge` decided, and every vote behind it.

    `votes` goes on the gate row whole: task 30's rows already answer "was this
    barge deliberate" and this is the half that says *which rule believed it*.
    """

    fire: bool
    reason: str
    votes: tuple[Vote, ...]
    audible: Audible
    #: `playback.position_source` as the window carried it when this was
    #: decided. See `as_row`.
    position_source: str = SOURCE_UNREAD
    #: BRIEF 388: which leg asked. On the row as `barge_trigger`.
    trigger: str = TRIGGER_ONSET

    @property
    def suppressed_by(self) -> str | None:
        return None if self.fire else self.reason

    def as_row(self) -> dict[str, Any]:
        """The fields the `speech_dropped` gate row carries.

        `barge_echo` is the echo gate's reason **whether or not it suppressed**,
        and it is a separate field for a reason that the cooldown counter in
        `body/gesture.py` makes the same way: `REASON_ECHO_REFUTED` is a
        NON-suppressing outcome, so a row built only from the suppressing votes
        could never carry it -- a vocabulary member that can never appear is a
        counter that can only read zero. And it is the one this rewrite exists
        for: "the microphone heard words that are in the reply, and the device
        says the listener has not heard them yet, so a person said them". A
        barge that fired with `echo_refuted_by_position` here is the evidence
        that the playback-position check earned its keep, and without the field
        that evidence is nowhere.
        """
        echo = next((v for v in self.votes if v.gate == "echo"), None)
        return {
            "barge_gate": self.reason,
            "barge_fired": self.fire,
            "barge_audible_source": self.audible.source,
            "barge_votes": [v.reason for v in self.votes if v.suppress],
            "barge_echo": None if echo is None else echo.reason,
            #: Contract 3.8's `position_source` as the body reported it, so a
            #: reader can tell a decision made against the DEVICE's own
            #: position from one made against `buffer` (the deployed app's
            #: ~256 ms-early depth) or `unread` (no answer yet). `unread` here
            #: with `barge_echo: echo_text_only` is the Pi's old answer, on a
            #: row that says so.
            "barge_position_source": self.position_source,
            #: BRIEF 388: `onset`, `partial` or `commit` -- what put the
            #: question. Present on every gateway barge row from 388 on.
            "barge_trigger": self.trigger,
        }


@dataclasses.dataclass(frozen=True, slots=True)
class EchoVerdict:
    """The two votes of the echo check, and which of them decided.

    `is_echo` is the answer; `reason` is one of `REASON_ECHO_POSITION`,
    `REASON_ECHO_TEXT_ONLY`, `REASON_ECHO_REFUTED` or `""` (no text match at
    all, so there was nothing for the position to refute or confirm).
    """

    is_echo: bool
    reason: str
    text_match: bool
    #: Seconds of the reply the listener has heard, or None when there was no
    #: trusted position. `None` with `text_match` True is the `text_only` path.
    heard_through_s: float | None = None
    #: BRIEF 389: on a short echo, the matched words (normalised) and where
    #: the text they matched came from (`SHORT_ECHO_FROM_*`). Empty otherwise.
    matched: str = ""
    matched_from: str = ""


_WORD = re.compile(r"[^a-z0-9 ]+")


def normalise(text: str) -> str:
    """`audio_subprocess.py:2479-2499`'s normalisation, carried.

    Lowercase, punctuation stripped, whitespace collapsed. The Pi's echo check
    is a substring test and a substring test is only as good as its
    normalisation: without this, "Hi there." and "hi there" are different
    strings and the check never fires.
    """
    return " ".join(_WORD.sub(" ", (text or "").lower()).split())


def _contains_words(haystack: str, words: list[str]) -> bool:
    """Whether `words` occur in `haystack` in order, contiguous and whole."""
    hay = haystack.split()
    n = len(words)
    return n > 0 and any(hay[i:i + n] == words for i in range(len(hay) - n + 1))


def recent_own_text(inp: BargeInput) -> tuple[str, str]:
    """BRIEF 389: what the robot itself spoke in the last few seconds.

    Returns `(normalised text, SHORT_ECHO_FROM_*)`, or `("", "")` when there is
    none. The body's position first: the tail of `text_played` that the last
    `SHORT_ECHO_WINDOW_S` of heard audio covers, taken in proportion to the
    seconds heard (the gateway knows the text, the body the audio, and this is
    the one place they meet). Else the gateway's own last window of text.
    """
    played = normalise(inp.playback.text_played)
    heard_through = inp.playback.heard_through_s()
    if played and heard_through is not None:
        words = played.split()
        if heard_through > SHORT_ECHO_WINDOW_S:
            keep = math.ceil(len(words) * SHORT_ECHO_WINDOW_S / heard_through)
            words = words[-max(keep, SHORT_ECHO_MAX_WORDS):]
        return " ".join(words), SHORT_ECHO_FROM_POSITION
    recent = normalise(inp.tts_recent_text)
    if not recent and inp.tts_text_age_s is not None \
            and inp.tts_text_age_s <= SHORT_ECHO_WINDOW_S:
        recent = normalise(inp.tts_text)
    return (recent, SHORT_ECHO_FROM_RECENT) if recent else ("", "")


def short_echo(inp: BargeInput) -> EchoVerdict | None:
    """BRIEF 389: a one- or two-word FINAL that is the robot's own recent words.

    None when the rule does not apply (a partial, no words, three or more) or
    the words are not in what it spoke in the last few seconds.
    """
    heard = normalise(inp.heard_text).split()
    if not inp.heard_is_final or not 1 <= len(heard) <= SHORT_ECHO_MAX_WORDS:
        return None
    own, source = recent_own_text(inp)
    if not own or not _contains_words(own, heard):
        return None
    return EchoVerdict(True, REASON_ECHO_SHORT, True, inp.playback.heard_through_s(),
                       matched=" ".join(heard), matched_from=source)


def echo_check(inp: BargeInput) -> EchoVerdict:
    """**Is what the microphone heard the robot's own voice coming back?**

    THE PLAN'S RE-DERIVATION, AND THE PI'S CHECK KEPT AS A SECOND VOTE.

    The Pi asked one question: is the normalised partial a substring of the
    normalised TTS text the robot is currently saying, within
    `ECHO_FRESHNESS_S`, at `ECHO_MIN_WORDS` or more? That test cannot tell an
    echo from a person reading the robot's next sentence aloud, and -- the
    fault that matters -- it credits words the robot has **sent to the speaker
    but not yet played**, because the Pi had no device position. Suppressing on
    those is suppressing words the user has not heard yet
    (`body/shell/audio.py:874-878`, `DevicePosition`).

    So the position bounds the match and the text makes it:

      text vote      the normalised heard text is a substring of the normalised
                     reply text, fresh, and at least `ECHO_MIN_WORDS` long.
      position vote  the matched words end at or before what the device says
                     the listener has heard, plus `ECHO_POSITION_SLACK_S`.

    and the three outcomes are all recorded:

      both agree                 -> echo, `echo_position`
      no trusted position        -> echo, `echo_text_only` (the Pi's answer,
                                    marked as the degraded one)
      position refutes the match -> NOT an echo, `echo_refuted_by_position`

    The third is the one this rewrite is for. A body reporting `buffer` or
    `unread` (`playback.TRUSTED_SOURCES`) never reaches it: its position is not
    compared at all, and the check falls back to the Pi's answer with the
    degradation named on the row.
    """
    heard = normalise(inp.heard_text)
    reply = normalise(inp.tts_text)
    words = len(heard.split())
    fresh = inp.tts_text_age_s is not None and inp.tts_text_age_s <= ECHO_FRESHNESS_S
    text_match = bool(
        heard and reply and words >= ECHO_MIN_WORDS and fresh and heard in reply
    )
    heard_through = inp.playback.heard_through_s()
    if not text_match:
        #: BRIEF 389: below `ECHO_MIN_WORDS`, a final is still the robot's own
        #: voice when its words are in what the robot spoke a moment ago.
        short = short_echo(inp)
        if short is not None:
            return short
        return EchoVerdict(False, "", False, heard_through)
    if heard_through is None:
        return EchoVerdict(True, REASON_ECHO_TEXT_ONLY, True, None)
    #: Where in the reply the match ends, as a fraction of the reply's
    #: characters, turned into seconds through what the listener has heard of
    #: it. The reply's own duration is not known here -- the gateway knows the
    #: text and the body knows the audio -- so the comparison is made in the
    #: body's units: the matched words end before the heard prefix does.
    played_prefix = normalise(inp.playback.text_played)
    if played_prefix and heard in played_prefix:
        return EchoVerdict(True, REASON_ECHO_POSITION, True, heard_through)
    #: No `text_played` to compare against (a body that reports samples and no
    #: text), so fall back to the sample position with the slack.
    if not played_prefix and heard_through > ECHO_POSITION_SLACK_S:
        return EchoVerdict(True, REASON_ECHO_POSITION, True, heard_through)
    return EchoVerdict(False, REASON_ECHO_REFUTED, True, heard_through)


# =========================================================================
# the table
# =========================================================================


class Gate(NamedTuple):
    """One barge-in gate. No defaults on `source` or `why`: a gate cannot be
    added to the table without saying where its value came from and why."""

    name: str
    #: The string the gate row carries when this gate decides. From
    #: `BARGE_REASONS`, asserted by the table test.
    reason: str
    #: `docs/rules/voice-gateway.md` section and row.
    source: str
    #: The reason recorded there, quoted.
    why: str
    #: `(BargeInput) -> Vote`.
    vote: Callable[[BargeInput], Vote]


def _gate_audible(inp: BargeInput) -> Vote:
    audible = inp.audible
    if (inp.on_words and audible.audible and audible.source == "gateway_send"
            and not inp.gateway_sending and not inp.floor_held):
        #: BRIEF 388: with no body position, the drain guard after the send
        #: stopped (`playback.DRAIN_GUARD_S`) is the ONSET leg's bridge over
        #: `audio.end`. It also covers a send that stopped because the reply
        #: was CANCELLED, after which nothing is playing; his words on a body
        #: that reports no position barge only an open send or a reply
        #: holding the floor. A body sending `playback` frames (every v2
        #: body) never reaches this branch.
        return Vote("audible", REASON_NOT_AUDIBLE, True,
                    "source=gateway_send drain only, no send open, floor free")
    if inp.on_words and inp.floor_held and not audible.audible:
        #: BRIEF 388: "while the robot is audible, OR WHILE THE FLOOR HAS A
        #: HOLDER". A reply that has taken the floor and not made a sound yet
        #: is the reply his words are about to be answered over -- case (b),
        #: his onset before the reply's audio began. The onset leg does not
        #: read this: it is unchanged.
        return Vote("audible", REASON_NOT_AUDIBLE, False,
                    f"source={audible.source} floor_held=True")
    return Vote(
        "audible", REASON_NOT_AUDIBLE, not audible.audible,
        f"source={audible.source}",
    )


def _gate_trust_words(inp: BargeInput) -> Vote:
    #: Rules 4: "partials shorter than this wait for the final; 3+ words skip
    #: the speech-run gate". Three things this gate does NOT apply to, each for
    #: its own reason:
    #:
    #: * a FINAL -- the Pi's finals went through `_final_disposition`, not the
    #:   partial leg;
    #: * NO TEXT AT ALL -- rules 4's trigger is "first non-empty `{partial}`
    #:   during active TTS", so with nothing transcribed there is no partial to
    #:   distrust. The evidence in that case is the VAD run length, and the
    #:   speech-run gate below is the one that holds it. Found by the
    #:   fixture day: with this gate applying to the empty case it suppressed
    #:   EVERY barge that the gateway's own Silero-onset path would ever make,
    #:   with `short_partial` on the row -- a plausible reason for a gate that
    #:   could never open.
    if inp.heard_is_final or not inp.heard_text.strip():
        return Vote("trust_words", REASON_TRUST_WORDS, False,
                    "skipped: no partial to distrust")
    return Vote("trust_words", REASON_TRUST_WORDS,
                inp.words < BARGE_TRUST_WORDS, f"words={inp.words}")


def _gate_speech_run(inp: BargeInput) -> Vote:
    #: Rules 4, the 3+-word skip: "3+ words skip the speech-run gate", because
    #: a three-word transcript is itself the evidence the run length stands in
    #: for. So the gate only applies below the trust-word count.
    if inp.words >= BARGE_TRUST_WORDS:
        return Vote("speech_run", REASON_SPEECH_RUN, False, "skipped: 3+ words")
    if inp.on_words:
        #: BRIEF 388: the run is an ONSET's measure and a word leg has no
        #: onset. Its evidence is the words: three on a partial (the gate
        #: above), the final on a commit.
        return Vote("speech_run", REASON_SPEECH_RUN, False,
                    f"skipped: {inp.trigger}, no onset to measure")
    short = inp.speech_run_s < MIN_BARGE_SPEECH_RUN_S
    return Vote("speech_run", REASON_SPEECH_RUN, short, f"run={inp.speech_run_s:.3f}s")


def _gate_cooldown(inp: BargeInput) -> Vote:
    since = inp.since_last_barge_s
    if inp.trigger == TRIGGER_COMMIT:
        #: BRIEF 388, case (c): the reason is "solo PARTIAL machine-gunning
        #: re-killing each fresh reply", and a committed turn is not a
        #: partial. Its own turn will be answered; the reply it barges would
        #: otherwise play out over it.
        return Vote("cooldown", REASON_COOLDOWN, False, "skipped: a committed turn")
    if since is None:
        return Vote("cooldown", REASON_COOLDOWN, False, "no earlier barge")
    #: The override: a long speech run is a person, not partial machine-gunning,
    #: so it serves the shorter cooldown.
    limit = (BARGE_COOLDOWN_OVERRIDE_S
             if inp.speech_run_s >= BARGE_COOLDOWN_OVERRIDE_RUN_S
             else BARGE_COOLDOWN_S)
    return Vote("cooldown", REASON_COOLDOWN, since < limit,
                f"since={since:.3f}s limit={limit}s")


def _gate_echo(inp: BargeInput) -> Vote:
    verdict = echo_check(inp)
    reason = verdict.reason or REASON_ECHO_NO_MATCH
    detail = f"text_match={verdict.text_match} heard_through={verdict.heard_through_s}"
    if verdict.matched:
        #: BRIEF 389: the short echo's own evidence, for the row.
        detail += f" matched={verdict.matched!r} from={verdict.matched_from}"
    return Vote("echo", reason, verdict.is_echo, detail)


def _gate_name(inp: BargeInput) -> Vote:
    #: Rules 4: "with 2+ faces, a partial clobbers only with the wake-name".
    #: Quoted reason: "don't yield the floor's audio to unlabeled speech;
    #: 'Reachy, stop' stays instant" (A3, 2026-07-09).
    #:
    #: **UNTESTED ON THE ROBOT, AND NOT BECAUSE NOBODY HAS TRIED.** Nothing in
    #: `session.py` fills `faces` or `wake_name_heard` yet: the room count is
    #: perception's `state.room_now` and the wake names are
    #: `turn/gates.py`'s, and wiring either into the voice socket is a reach
    #: across two module boundaries that this part does not make. So the gate
    #: is INERT in production today -- `faces` is 0 on every input the gateway
    #: builds, and this predicate can only ever vote False.
    #:
    #: It is carried live rather than left out because the predicate is the
    #: rule and the rule is what was extracted; it is recorded as untested here
    #: (CLAUDE.md) and asserted inert by `tests/rules/test_playback_gates.py`,
    #: so the day somebody fills the field the test that says "inert" fails and
    #: names itself.
    crowd = inp.faces >= 2 and not inp.wake_name_heard and not inp.heard_is_final
    return Vote("name_gate", REASON_NAME_GATE, crowd,
                f"faces={inp.faces} wake={inp.wake_name_heard}")


#: **THE TABLE.** Order is the decision order and it is not arbitrary:
#:
#: 1. `audible` first, because a barge is only defined during playback -- and
#:    because it is the gate that reads the `playback` frame, so a session with
#:    no playback evidence declares that before any threshold is consulted.
#: 2. `echo` next, because the robot's own voice must never be treated as a
#:    barge and every gate below it is about the PERSON. This is rules 6's
#:    "Order | filter runs before the barge-in gate | ... so a hallucinated
#:    transcript during TTS can't needlessly cut off a reply", applied to the
#:    echo check for the same reason.
#: 3. `trust_words`, `speech_run`, `cooldown`, `name_gate`: the four remaining
#:    gates of rules 4, cheapest evidence first.
BARGE_GATES: tuple[Gate, ...] = (
    Gate(
        "audible", REASON_NOT_AUDIBLE,
        "rules 4, 'Gateway barge-in trigger' + contract 3.8",
        "'L3 barge-in: if Silero detects speech onset while TTS is playing' "
        "(config.py:72-73, 2026-06-24). The 'while TTS is playing' half is now "
        "the body's `playback` frame rather than the gateway's send state, "
        "because the two are up to 3 s apart (task 39 Part D).",
        _gate_audible,
    ),
    Gate(
        "echo", REASON_ECHO_POSITION,
        "rules 4, 'Pi echo check (text)' + REWRITE-PLAN 6.6",
        "'treat as AEC residual leaking through and suppress' "
        "(config.py:283-288); re-derived as a playback-position check with the "
        "text check kept as a second vote, per the plan.",
        _gate_echo,
    ),
    Gate(
        "trust_words", REASON_TRUST_WORDS,
        "rules 4, '_BARGE_IN_TRUST_WORDS'",
        "'the robot's own TTS bleeding into the mic chops the user's run into "
        "sub-threshold fragments ... A 3+-word transcript is not something "
        "Scribe hallucinates from noise' (audio_subprocess.py:300-309).",
        _gate_trust_words,
    ),
    Gate(
        "speech_run", REASON_SPEECH_RUN,
        "rules 4, 'MIN_BARGE_IN_SPEECH_RUN_S'",
        "'Brief ambient noise (~300 ms) can't pass this; real user barge-in "
        "(typically >700 ms ...) passes' (config.py:278-281).",
        _gate_speech_run,
    ),
    Gate(
        "cooldown", REASON_COOLDOWN,
        "rules 4, 'BARGE_IN_COOLDOWN_S / _OVERRIDE_RUN_S'",
        "'stops solo partial machine-gunning re-killing each fresh reply' "
        "(A3, 2026-07-09 127b87b).",
        _gate_cooldown,
    ),
    Gate(
        "name_gate", REASON_NAME_GATE,
        "rules 4, 'Multi-person name gate'",
        "'don't yield the floor's audio to unlabeled speech; \"<its name>, stop\" "
        "stays instant' (A3, 2026-07-09).",
        _gate_name,
    ),
)


def decide_barge(inp: BargeInput) -> BargeVerdict:
    """**Walk the table; the first gate that suppresses decides.**

    Every gate votes, including the ones after the deciding one, because the
    row is evidence and "the cooldown would also have stopped this" is worth
    having when a barge is argued about later. The gates are pure and cheap --
    six predicates over one frozen object -- so running them all costs nothing
    a microphone frame would notice.
    """
    votes = tuple(gate.vote(inp) for gate in BARGE_GATES)
    audible = inp.audible
    source = inp.playback.source
    for vote in votes:
        if vote.suppress:
            return BargeVerdict(False, vote.reason, votes, audible, source,
                                inp.trigger)
    return BargeVerdict(
        True, REASON_FIRED_WORDS if inp.on_words else REASON_FIRED, votes,
        audible, source, inp.trigger)


# =========================================================================
# carried, and not exercised: the rules whose subject is the body's speaker
# =========================================================================


class Carried(NamedTuple):
    """A rule moved here with its value and its reason, and a flag saying
    whether anything in this process acts on it yet.

    CLAUDE.md: "A rule that cannot be exercised yet is recorded as untested,
    not as implemented." `exercised=False` is that record, in the module rather
    than only in a results file, and `tests/rules/test_playback_gates.py`
    asserts every False one against `docs/rules/voice-gateway.md` so the value
    cannot drift from the extraction while nobody is running it.
    """

    key: str
    value: Any
    section: str
    why: str
    exercised: bool
    #: Where the rule will be acted on, when it is. Empty for one that already
    #: is. A named module that does not exist is the "docstring naming a caller
    #: that does not exist" fault, so these name FILES that exist today.
    owner: str = ""


CARRIED: tuple[Carried, ...] = (
    # -- section 3, Silero VAD. Live: `vad.py` implements all of it.
    Carried("VAD_WINDOW", 512, "rules 3, 'WINDOW'",
            "'fixed by the model'", True, "brain/src/brain/gateway_voice/vad.py"),
    Carried("VAD_MIN_SPEECH_S", 0.10, "rules 3, 'VAD_MIN_SPEECH_S'",
            "reason not recorded; carried as the onset", True,
            "brain/src/brain/gateway_voice/vad.py"),
    # -- section 8, the speaker prefill cushion. The BODY's speaker owns it.
    Carried("TTS_SPEAKER_PREFILL_MS", 80.0, "rules 8, 'TTS_SPEAKER_PREFILL_MS'",
            "'eliminates the few-ms mid-clip underruns (skips) that occur when "
            "cortex STREAMS TTS PCM at ~real-time ... VALIDATED LIVE "
            "2026-06-26'. The rules document's own port note says the value is "
            "a jitter budget for the Pi-to-cortex LAN hop, which the plan "
            "removes -- so it is carried as a number to re-derive on the "
            "body's own speaker, not applied here.",
            False, "body/src/body/shell/audio.py"),
    Carried("SPEAKER_HIGH_WATER_S", 3.0, "rules 8, 'High-water cap'",
            "'the cap only sets how far AHEAD the drain loop may run before "
            "backpressure. Cost is ~192 KB' (io.py:256-260)",
            False, "body/src/body/shell/audio.py"),
    # -- section 9, the thinking-sound cadence. The `sfx` frame's, and the
    #    gateway is the end that must gate it.
    Carried("ACK_CHIRP_GATE", "run_id is not null and no barge just cleared",
            "rules 9, 'Ack chirp trigger'",
            "'This is what keeps a sleeping/ignored robot from making \"I'm "
            "processing\" sounds for speech it discards'. The rules document's "
            "port note is explicit: 'gateway `sfx` frame must carry the same "
            "gate'.",
            False, "brain/src/brain/body/v2.py"),
    Carried("THINKING_DELAY_S", 1.0, "rules 9, '_THINKING_DELAY_S'",
            "'The acknowledgment chirp covers the first ~250 ms; this kicks in "
            "when the LLM is noticeably slow'. Port note: re-derive against "
            "measured Tier A TTFT (3.2 s warm, task 01) -- at that latency the "
            "loop runs every turn, so the value is carried UNCHANGED and "
            "flagged, not silently re-tuned.",
            False, "brain/src/brain/body/v2.py"),
    Carried("THINKING_SUPPRESSED_WHILE_TTS", True,
            "rules 9, 'Loop suppressed if TTS active'",
            "'TTS already started — thinking would overlap badly'", False,
            "brain/src/brain/body/v2.py"),
    Carried("NO_MIC_MUTE_DURING_LOOP", True, "rules 9, 'No mic mute during loop'",
            "'otherwise a slow brain response with the thinking loop active "
            "would block all interrupt attempts'. This one is already true by "
            "construction on the duplex socket: the body's microphone is "
            "continuous during playback (REWRITE-PLAN 5.2) and the 1.5 s "
            "self-mute window is NOT carried (task 39 Part D).",
            True, "body/src/body/shell/audio.py"),
)


#: **RULES SECTION 6, CARRIED AND OFF, WITH THE HARDER REASON.**
#:
#: The cascade's ten constants were tuned on the ElevenLabs Scribe STT and the
#: Pi microphone in May and June 2026. Rules 6's last row is the finding:
#: `_rms_match_1word`, `_rms_match_2word` and `_energy_floor_match` all carry
#: `not self._cortex_stt`, `_cortex_stt` is hard-set True, and so **the cascade
#: is fully inert on the deployed robot, not merely untested** -- "the RMS-based
#: gates were calibrated for the ElevenLabs mic level ... these floors were
#: silently dropping real speech".
#:
#: Three of the four tiers also need signals this gateway does not have:
#: per-word logprob and word timestamps. `NeMo-Speech` emits neither today
#: (`stt.py`), so a tier keyed on them would be a rule that always abstains --
#: which is the "check that measures nothing" fault, written into the table on
#: purpose so that the next reader sees it declared rather than discovers it.
#:
#: What IS carried live is the pre-gate and the growth bypass, both of which are
#: pipeline-independent: `has_speech` (`session.py`) is the pre-gate, and
#: `TurnEvidence.partial_growth` (`turn_end.py`) is the bypass. The tiers below
#: are the record of what the numbers were and what each would need.
HALLUCINATION_TIERS: tuple[Carried, ...] = (
    Carried("PRE_GATE_NON_LEXICAL", "no alphanumeric char -> drop",
            "rules 6, 'Pre-gate'",
            "'a \"...\" final after a Scribe reconnect was sent to the brain "
            "and clobbered a turn' (2026-05-29)", True,
            "brain/src/brain/gateway_voice/session.py:has_speech"),
    Carried("PARTIAL_GROWTH_BYPASS", 0, "rules 6, 'Shared gate: partial_growth'",
            "'Real speech that grew during the partial stream bypasses every "
            "tier' (audio_subprocess.py:3730-3732)", True,
            "brain/src/brain/gateway_voice/turn_end.py:TurnEvidence"),
    Carried("HALL_FILTER_MAX_WORDS", 1, "rules 6, 'C1'",
            "'tightened MAX_WORDS 2 -> 1 after a captured false-reject "
            "(\"Hey, Reachy.\" at avg_rms=662)' (2026-05-23). Needs RMS, which "
            "the gateway does not compute; and inert under cortex.", False),
    Carried("HALL_FILTER_MIN_AVG_RMS", 700, "rules 6, 'C2'",
            "'2026-05-22 initial ship: words <= 2 AND avg_rms < 700'. int16 RMS "
            "on the PI mic; the body's mic level is not proved the same.",
            False),
    Carried("HALL_FILTER_MIN_PEAK_RMS", 6500, "rules 6, 'C3'",
            "'peak < 6500 sits in the clean gap between hall peaks (<= 2544) "
            "and the lowest real-speech peak observed (6595)' (2026-05-23)",
            False),
    Carried("HALL_FILTER_MAX_MIN_LOGPROB", -1.5, "rules 6, 'C4'",
            "'1-word halls clustered min_logprob <= -1.51; the one real 1-word "
            "sample sat at -1.14'. NEEDS PER-WORD LOGPROB, which this STT does "
            "not emit.", False),
    Carried("HALL_FILTER_2WORD_MIN_AVG_RMS", 300, "rules 6, 'C5'",
            "'gap between the L487 hall (avg=72, peak=569) and the lowest real "
            "2-word (avg=584, peak=5346) is ~2x'", False),
    Carried("HALL_FILTER_2WORD_MIN_PEAK_RMS", 1500, "rules 6, 'C6'",
            "same capture as C5", False),
    Carried("HALL_FILTER_3WORD_MIN_DENSITY", 0.15, "rules 6, 'C7'",
            "'A 0.15 floor sits 0.27 below the lowest real ... and 0.03 above "
            "the captured hall'. NEEDS WORD TIMESTAMPS.", False),
    Carried("HALL_FILTER_FLOOR_AVG_RMS", 900, "rules 6, 'C8'",
            "'the quietest directed utterance measured avg_rms~1201 ... the "
            "loudest quiet phantom 777. 900 sits in that gap'", False),
    Carried("HALL_FILTER_OVERFLOW_MIN_DENSITY", 1.0, "rules 6, 'C9'",
            "'Real directed speech in the capture topped out at density 0.71 "
            "... the 3 loud phantoms all sit >= 1.0'. NEEDS WORD TIMESTAMPS.",
            False),
    Carried("HALL_FILTER_OVERFLOW_MAX_AVG_LOGPROB", -1.8, "rules 6, 'C10'",
            "'a mangled long monologue at density 7.05 / avg_logprob -0.15; "
            "\"What's that?\" at 1.12 / -1.47' spared. NEEDS LOGPROB.", False),
)
