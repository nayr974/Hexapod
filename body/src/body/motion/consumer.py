"""Brain-to-body frames, routed into the motion system.

TASK 38 D.6 (`emotion` and `sfx` as frames), and the assembly the rest of
Part D hangs off: `gaze` (D.2) into `GazeConsumer`, `look_at` (D.4) into the
person branch or an open-loop turn, `mood` and `rest` into the manager,
`session_reset` into everything that holds per-run state.

WHAT THIS MODULE IS NOT

  It is not a second protocol consumer. `body/frames.py:apply` is the
  contract's consumer and it stays the only writer of `BodyState`; this
  module runs AFTER it, on the same frame, and does the part that needs a
  motion system. `handle` therefore takes a frame that `apply` has already
  seen and never re-parses a field `apply` owns.

`sfx` PLAYS NOTHING IN THIS SLICE, AND SAYS SO

  Audio is slice 3's: the shell opens no ALSA device, so `status.audio` is
  `unknown` and a `sfx` frame can do nothing but be counted. The whole point
  of counting it is the fault family CLAUDE.md names twice and results 38
  names again -- **a frame accepted and dropped in silence**. A body that
  returned `True` for `sfx` and played nothing would look, from the brain and
  from every surface, exactly like a body playing fillers.

  So every `sfx` frame lands in `SfxCounts`: accepted, dropped, which banks,
  how many were gated off by `beeps` rather than by the missing audio stack
  (two different reasons that must not pool), and the first drop per bank
  logs at WARNING once. It is on `/status` under `motion.sfx`, which is what
  gx10-1 reads without ssh -- the same surface that diagnosed window 1 in two
  minutes.

  The counter is on the LOCAL status surface and NOT on the wire, and that is
  a decision. Adding a field to `status` means the frozen-contract procedure:
  schema, prose, conformance tests in both directions, a CHANGE-LOG line.
  That is the right price for a health surface that will outlive the slice
  (`camera_detail`, `motion_detail`); it is the wrong price for a counter
  whose entire purpose is to disappear in slice 3 when `sfx` starts playing.
  The visibility requirement is met by the surface that is actually read.

THE INTENSITY SCALE, WHICH IS A TRAP AND IS MADE IMPOSSIBLE (the D.1 pattern)

  Contract 4.12: `emotion.intensity` is `0 <= x <= 1`. It is an ALPHA.

  `EmotionState` stores a RAW intensity with `MAX_INTENSITY = 1.5`, and
  `alpha(name)` is `intensity / MAX_INTENSITY` (`emotion.py:270-274`). So
  passing the wire's `1.0` straight into `queue_emotion` produces a raw 1.0,
  an alpha of 0.667, and an emotion expressed at two thirds of what the brain
  asked for -- silently, at every intensity, with a symptom that reads as
  "the specs are too subtle" and would be chased in the specs.

  Same shape as trap 2's 57.3x, one module over. So:

    * `raw_intensity` is the only conversion, KEYWORD-ONLY, and it is what
      `handle` calls -- there is no path from a wire frame to `queue_emotion`
      that does not go through it;
    * `test_a_wire_intensity_of_one_reaches_the_voice_as_alpha_one` runs the
      identity form (the wire number passed straight through) and fails it.

WHAT THE ROBOT HAS EXERCISED, BY COUNTER (`/status`, 2026-10-14)

  `http://192.168.88.2:8765/status` carries this consumer's own counters
  under `motion.*` -- re-measure there rather than trusting this list.

  * `look_at` with `kind != "person"` calls `manager.look_yaw_with_hold`,
    and `motion.look_at.open_loop` reads 0: that arm has never run on the
    robot, so its `DirectedTurnVoice` has never turned a real head from this
    package. The pair's other half is the moving control --
    `motion.look_at.as_target` reads 96, so the counter and the frame path
    are live and the 0 is an ABSENCE, not a blind instrument.
  * `emotion` frames HAVE been applied on the live robot:
    `motion.emotion.applied` reads 392, with `facing_off` 16, `facing_bad` 0,
    `unknown_tag` 0, `cleared` 0 and `last_tag` "thinking". The line that
    stood here until 2026-10-14 said "no `emotion` frame has driven a servo";
    392 applications through `_on_emotion` refute it. The counter sits at
    THIS consumer's own manager call and not at the servo, so what it proves
    is that the frames arrived and were applied. What the tests here cover is
    unchanged: the right manager call, with the right numbers.
  * `sfx` is still a counter and nothing else: `motion.sfx.accepted` reads
    601 with `dropped_no_audio` 601 -- every frame accepted, none played,
    which is `_on_sfx` by construction until slice 3.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from typing import Any

from .emotion import MAX_INTENSITY
from .emotion_specs import EMOTION_SPECS

log = logging.getLogger(__name__)

#: Contract 4.12: `emotion.tag` is the `mood_tag` set, "because that is the
#: set the body's emotion specs are written against". Spelled as the SPECS'
#: OWN KEYS rather than as a list typed here, so a tag the brain may send and
#: the body has no spec for is a test failure and not a silent drop
#: (`test_every_tag_the_wire_allows_has_a_spec`, which reads the schema).
EMOTION_TAGS: frozenset[str] = frozenset(EMOTION_SPECS)

#: What the `sfx` counter means, in the words that go on `/status`. One
#: string, read by the counter and by the test, never two.
SFX_UNPLAYED_REASON = "accepted and not played: audio is slice 3 (contract 4.12)"

#: Turning the old app's open-loop `[LOOK:…]` answer into a frame: the
#: defaults task 35 Part H's replacement would have used, carried so the
#: non-person branch behaves as the thing it replaces.
LOOK_TURN_DURATION_S = 0.5
LOOK_HOLD_DURATION_S = 2.5


def raw_intensity(*, alpha: float) -> float:
    """Wire alpha `[0, 1]` to `EmotionState`'s raw scale. See the docstring.

    Keyword-only with no default: an intensity that can be passed positionally
    is an intensity that can be passed unconverted, and unconverted is a
    silent 0.667x on every expression the robot makes.
    """
    return min(1.0, max(0.0, float(alpha))) * MAX_INTENSITY


@dataclass
class SfxCounts:
    """Every `sfx` frame that reached a body that cannot play it."""

    accepted: int = 0
    #: Dropped because there is no audio stack. The slice-2 case.
    dropped_no_audio: int = 0
    #: Dropped because the body's own last `beeps` said no (contract 4.7).
    #: A SEPARATE number: "the brain told me not to" and "I cannot" are
    #: different facts and pooling them would hide either one.
    gated_by_beeps: int = 0
    stops: int = 0
    banks: dict[str, int] = field(default_factory=dict)

    def detail(self) -> dict[str, Any]:
        return {
            "accepted": self.accepted,
            "dropped_no_audio": self.dropped_no_audio,
            "gated_by_beeps": self.gated_by_beeps,
            "stops": self.stops,
            "banks": dict(self.banks),
            "reason": SFX_UNPLAYED_REASON,
        }


@dataclass
class EmotionCounts:
    applied: int = 0
    cleared: int = 0
    #: A tag the wire allows and this body has no spec for. Should be zero for
    #: ever -- `EMOTION_TAGS` is the specs' own keys -- and it is counted
    #: anyway, because "should be zero for ever" is how the last three silent
    #: drops were described.
    unknown_tag: int = 0
    last_tag: str | None = None
    #: Frames that said `facing: false` and so animated without aiming the
    #: head (body 0.8.10, brief 156(b)). A counter and not a flag, because
    #: "did the brain's half reach this body" is a question with a number for
    #: an answer, and a boolean on the wire leaves no other trace.
    facing_off: int = 0
    #: Frames carrying a `facing` key whose value is neither `true` nor
    #: `false`. Those frames keep the FULL animation (the parse is an
    #: allowlist and a typo fails SAFE, never into a quieter robot), and the
    #: count exists so a brain sending `0` or `"no"` is visible here rather
    #: than silently getting what it did not ask for. `BRAIN_GAZE_POLICY`'s
    #: denylist, where `00` reads ON, is why this is spelled the other way.
    facing_bad: int = 0


class MotionFrames:
    """Routes one already-applied brain frame into the motion system.

    Every collaborator is optional so the shell can wire a partial system --
    a body with a gaze consumer and no manager is exactly what a test wants,
    and a body with neither still answers `handle` with `False` rather than
    raising on a frame it was handed.
    """

    def __init__(
        self,
        *,
        manager: Any = None,
        gaze: Any = None,
        glances: Any = None,
        clock: Any = None,
        eyes: Any = None,
    ) -> None:
        self.manager = manager
        self.gaze = gaze
        self.glances = glances
        self.clock = clock
        #: The LED eyes, when there are any (`shell/eyes.py`, task 38 window
        #: 5). Only `rest` reaches them from here; `emotion` reaches them
        #: through `MovementManager.set_on_emotion`, which is the old app's
        #: own wiring and the hook that carries the recorded reason for
        #: firing once per bump rather than on every sustain tick
        #: (`manager.py:407-411`). Optional like every other collaborator.
        self.eyes = eyes
        self.sfx = SfxCounts()
        self.emotion = EmotionCounts()
        self.looks_open_loop = 0
        self.looks_as_target = 0
        self._sfx_logged: set[str] = set()

    # -- the router ---------------------------------------------------------

    def handle(self, frame: dict, *, beeps_enabled: bool = True) -> bool:
        """One frame. True when this module did something with it.

        `beeps_enabled` is passed in from `BodyState` rather than read here:
        `frames.apply` owns that field and reading it twice from two places
        is how the two copies start disagreeing.
        """
        if not isinstance(frame, dict):
            return False
        kind = frame.get("type")
        if kind == "gaze":
            return self._on_gaze(frame)
        if kind == "look_at":
            return self._on_look_at(frame)
        if kind == "emotion":
            return self._on_emotion(frame)
        if kind == "sfx":
            return self._on_sfx(frame, beeps_enabled=beeps_enabled)
        if kind == "mood":
            return self._on_mood(frame)
        if kind == "rest":
            return self._on_rest(frame)
        if kind == "session_reset":
            return self._on_session_reset()
        return False

    # -- 4.10 ---------------------------------------------------------------

    def _on_gaze(self, frame: dict) -> bool:
        """The STATE is `frames.apply`'s; only the counts are this module's."""
        if self.gaze is None:
            return False
        self.gaze.note_frame(frame)
        return True

    # -- 4.11 ---------------------------------------------------------------

    def _on_look_at(self, frame: dict) -> bool:
        """D.4's decision, at the branch. See `gaze.GazeConsumer.look_at`.

        `person` goes to the gaze slot as a provisional target so perception's
        next frame supersedes it in one tick. Every other `kind` is treated as
        `raw` -- an open-loop directed turn, which is what a shelf wants and
        what contract 4.11 says a conformant body may do with all four.
        """
        yaw = float(frame.get("yaw_deg") or 0.0)
        pitch = float(frame.get("pitch_deg") or 0.0)
        kind = str(frame.get("kind") or "raw")
        hold_ms = frame.get("hold_ms")
        if kind == "person" and self.gaze is not None:
            taken = self.gaze.look_at(
                yaw,
                pitch,
                kind=kind,
                hold_ms=None if hold_ms is None else int(hold_ms),
                now_iso=self._now_iso(frame),
            )
            if taken:
                self.looks_as_target += 1
                return True
        if self.manager is None:
            return False
        hold_s = (
            LOOK_HOLD_DURATION_S if hold_ms is None else max(0.0, float(hold_ms) / 1000.0)
        )
        self.manager.look_yaw_with_hold(
            yaw, LOOK_TURN_DURATION_S, hold_s, pitch_deg=_contract_pitch_to_turn(pitch)
        )
        self.looks_open_loop += 1
        return True

    # -- 4.12 ---------------------------------------------------------------

    def _on_emotion(self, frame: dict) -> bool:
        """`tag` + `intensity`, through the ONE conversion. `null` clears.

        A null tag "returns the body to the ambient mood pose" (4.12), which
        on this motion system is `queue_emotion_clear()`: the emotion
        intensities go, `MoodVoice` is untouched, and the ambient mood pose is
        what is left. That is the same thing the old app's empty-tag path did.
        """
        if self.manager is None:
            return False
        tag = frame.get("tag")
        if tag is None:
            self.manager.queue_emotion_clear()
            if self.eyes is not None:
                # The face is part of "the ambient mood pose". The emotion
                # hook fires on `queue_emotion` and NOT on
                # `queue_emotion_clear` (`manager.py:407-411`), so without
                # this line a cleared emotion would leave the eyes on the old
                # colour until the decay lapsed -- a body whose posture had
                # returned to ambient and whose face had not. The old app
                # never called `set_idle` at all; this is its one caller.
                self.eyes.set_idle()
            self.emotion.cleared += 1
            self.emotion.last_tag = None
            return True
        tag = str(tag)
        if tag not in EMOTION_TAGS:
            # Never expected: `EMOTION_TAGS` is the specs' own keys and the
            # wire's enum is asserted equal to it. Counted anyway.
            self.emotion.unknown_tag += 1
            log.warning(
                "emotion tag %r has no spec in this body; ignored "
                "(the wire's set and %d specs should be identical)",
                tag, len(EMOTION_TAGS),
            )
            return False
        facing = self._read_facing(frame)
        self.manager.queue_emotion(
            tag, raw_intensity(alpha=frame.get("intensity") or 0.0),
            facing=facing,
        )
        self.emotion.applied += 1
        self.emotion.last_tag = tag
        return True

    def _read_facing(self, frame: dict) -> bool:
        """4.12's optional `facing`, parsed as an ALLOWLIST (body 0.8.10).

        BRIEF 156(b)'s wire half. The brain sends `facing: false` on the
        emotion frame of a COMPOSED ACT during an active conversation, and
        this body answers by withholding that activation's pulls on the
        channels that decide where the head points -- which channels those
        are is `channels.FACING_CHANNELS`, the body's own vocabulary, and is
        deliberately NOT on the wire.

        `False` is the only value that disables it. Absent, null, `0`, `"no"`,
        `"false"`, `""` and anything else all return True, the full
        animation, and ONLY `True`/absent/null are silent about it; every
        other value is counted in `facing_bad`.

        The polarity is the whole point. `_flag` in the brain is a DENYLIST
        and `BRAIN_GAZE_POLICY=00` reads ON, which is this project's scar: a
        typo there turns a knob on. Here a typo must fail SAFE, and safe is
        the behaviour Ryan asked for -- the FULL ranges. A frame carrying
        `facing: 0` therefore animates in full and announces itself in a
        counter, rather than quietly flattening the animation he has just
        had restored. Note that `isinstance(False, int)` is True in Python,
        so the test is on the bool TYPE and not on truthiness.
        """
        if "facing" not in frame:
            return True
        value = frame["facing"]
        if value is True or value is None:
            return True
        if value is False:
            self.emotion.facing_off += 1
            return False
        self.emotion.facing_bad += 1
        log.warning(
            "emotion frame carried facing=%r (%s); only the JSON booleans "
            "are honoured, so this act keeps its full animation",
            value, type(value).__name__,
        )
        return True

    def _on_sfx(self, frame: dict, *, beeps_enabled: bool) -> bool:
        """Counted, named, and not played. See the module docstring."""
        bank = str(frame.get("bank") or "")
        self.sfx.accepted += 1
        if frame.get("stop"):
            self.sfx.stops += 1
        if bank:
            self.sfx.banks[bank] = self.sfx.banks.get(bank, 0) + 1
        if not beeps_enabled:
            self.sfx.gated_by_beeps += 1
            return True
        self.sfx.dropped_no_audio += 1
        if bank and bank not in self._sfx_logged:
            self._sfx_logged.add(bank)
            log.warning("sfx bank %r %s", bank, SFX_UNPLAYED_REASON)
        return True

    # -- 4.5, 4.8, 4.9 ------------------------------------------------------

    def _on_mood(self, frame: dict) -> bool:
        """Contract 4.5. Body 0.8.22, brief 629: the frame's `valence` and
        `arousal` reach the manager too (the held posture); a frame without
        them, or with one that is not a number, holds none."""
        if self.manager is None:
            return False
        self.manager.set_mood(
            frame.get("dominant"), float(frame.get("intensity") or 0.0),
            valence=_finite_or_none(frame.get("valence")),
            arousal=_finite_or_none(frame.get("arousal")),
        )
        return True

    def _on_rest(self, frame: dict) -> bool:
        """Both halves of `rest`, and they are different signals (rules 11).

        The continuous `depth` reaches `RestingVoice` and fades the eight
        attending voices; the `resting` BOOLEAN gates the idle glances
        outright. The third gated behaviour -- sound-seeking head turns -- is
        slice 3's and is recorded here rather than silently absent.

        The eyes are the fourth consumer of this one frame, added in window 5:
        brightness fades with `depth`, goes off while `resting`, and the
        `event` shapes the transition (a `stir` is an ember through the dark,
        a `surface` a low glow held while the Inner Voice deliberates). The
        old app fanned `rest` out at ITS assembly point too
        (`RRRobot main.py:665-669`) rather than through the manager, and this
        package's manager has no rest observer to hang one on.
        """
        depth = frame.get("depth")
        try:
            depth = min(1.0, max(0.0, float(depth)))
        except (TypeError, ValueError):
            depth = 0.0  # fail-awake, matching `frames.apply`
        resting = bool(frame.get("resting"))
        event = frame.get("event") or None
        if self.manager is not None:
            #: BRIEF 637: `sleep` passed only when the frame carries a number
            #: (a brain before 637 sends none, and the full pose is shown).
            sleep = _finite_or_none(frame.get("sleep"))
            if sleep is None:
                self.manager.set_resting(
                    depth, resting, event, str(frame.get("reason") or "")
                )
            else:
                self.manager.set_resting(
                    depth, resting, event, str(frame.get("reason") or ""),
                    sleep=min(1.0, max(0.0, sleep)),
                )
        if self.glances is not None:
            self.glances.resting = resting
        if self.eyes is not None:
            # `set_rest` is a bounded enqueue that swallows everything; this
            # call cannot raise and cannot block the link's frame path.
            self.eyes.set_rest(depth, resting, event)
        return (
            self.manager is not None
            or self.glances is not None
            or self.eyes is not None
        )

    def _on_session_reset(self) -> bool:
        """4.9: "the body drops every per-run buffer, releases a held gaze,
        and stops any sfx bank."

        The held gaze is `GazeConsumer.on_session_reset`. There is no sfx bank
        to stop, which is the honest answer and is why the counter exists.
        """
        if self.gaze is not None:
            self.gaze.on_session_reset()
        return True

    # -- the surface --------------------------------------------------------

    def emotion_detail(self) -> dict[str, Any]:
        """`/status` `motion.emotion`, and since brief 655 `status.
        emotion_detail`: the gesture and emotion last played, with counts."""
        return {
            "applied": self.emotion.applied,
            "cleared": self.emotion.cleared,
            "unknown_tag": self.emotion.unknown_tag,
            "last_tag": self.emotion.last_tag,
            "facing_off": self.emotion.facing_off,
            "facing_bad": self.emotion.facing_bad,
        }

    def snapshot(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "sfx": self.sfx.detail(),
            "emotion": self.emotion_detail(),
            "look_at": {
                "as_target": self.looks_as_target,
                "open_loop": self.looks_open_loop,
            },
        }
        if self.gaze is not None:
            out["gaze"] = self.gaze.snapshot()
        if self.glances is not None:
            out["glances"] = self.glances.snapshot()
        return out

    def _now_iso(self, frame: dict) -> str:
        """The frame's own `ts` if it has one, else this body's clock.

        The frame's is preferred because every deadline in 4.10 and 4.11 runs
        from the SENDER's clock (invariant 14) and a `hold_ms` measured from
        the receiver's would drift by the link latency.
        """
        ts = frame.get("ts")
        if isinstance(ts, str) and ts:
            return ts
        return "" if self.clock is None else self.clock.wall_iso()


def _finite_or_none(value: Any) -> float | None:
    """A finite number, or None (a bool is not a number here)."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return float(value) if math.isfinite(value) else None


def _contract_pitch_to_turn(pitch_deg: float) -> float:
    """Contract pitch (positive UP) to `look_yaw_with_hold`'s (negative UP).

    `manager.look_yaw_with_hold`'s own docstring: "`pitch_deg` (NEGATIVE =
    head UP on this hardware)". The contract says positive up. One negation,
    in one place, next to the quote that justifies it -- and
    `headframe.py`'s docstring is where the convention itself lives.
    """
    return -float(pitch_deg)


__all__ = [
    "EMOTION_TAGS",
    "LOOK_HOLD_DURATION_S",
    "LOOK_TURN_DURATION_S",
    "SFX_UNPLAYED_REASON",
    "EmotionCounts",
    "MotionFrames",
    "SfxCounts",
    "raw_intensity",
]
