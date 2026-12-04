"""`[EMOTION:<tag>]` in the delta text -> one `emotion` frame each (contract 4.12).

Task 40 Part F. `v2.build_emotion` has existed since Part A.3 with **no caller
in `brain/src/brain`** -- the same hole `build_sfx` had until task 39 Part G,
and with the same consequence: the body's half is finished and has never been
fed. `emotion` is in `V2_ONLY_ROBOT_FRAMES`, so there is no v1 fallback either;
nothing the brain has ever sent has moved the emotion stack.

THE CHAIN, END TO END, AND THE ONE HOP THAT WAS MISSING

  The tag IS parsed already, and it already does something -- it steers the
  VOICE. `context/emotion_tags.py:parse_reply` strips it out of the spoken
  text and `gateway_voice/session.py:2613` arms an `EmotionSpan` from it, so
  the tag shapes how the reply SOUNDS. It has never shaped how the robot
  MOVES, because nothing built the frame.

  The receiving end is complete: `shell/app.py:690` -> `motion/consumer.py:196`
  -> `_on_emotion:253` -> `manager.queue_emotion` -> the emotion stack AND the
  eyes' `express` (the hook wired at `shell/app.py:668`). This module is the
  hop between the parser and `build_emotion`, and nothing else.

WHY IT ACCUMULATES AND PARSES RATHER THAN MATCHING EACH DELTA

  `look.py`'s reason, verbatim, and it is this tag's own scar: on run
  `rc6c907da4b13` an `[EMOTION:` split across two deltas matched neither half,
  stayed in the text as prose, "and the robot said 'EMOTION focused' out loud
  -- three times in one reply" (contract 4.3,
  `gateway_voice/session.py:2002-2015`). `[EMO` + `TION:happy]` is one complete
  tag by the time the second delta lands, and only the accumulated text can see
  it. The grammar is not re-spelled here: `context/emotion_tags.py:parse_tags`
  is the one parser for `[LABEL:param]`, and this reads its `ActionTag` list.

MANY PER REPLY, WHICH IS THE ONE PLACE THIS DIFFERS FROM `LookAtTap`

  `LookAtTap` spends one look per run on purpose (`look.py:260`): contract 4.11
  is a one-shot turn. This is deliberately the other way round.
  `prompts/AGENTS.md` asked for `[EMOTION:*]` "**very often** -- multiple per
  reply, freely mid-sentence as mood shifts" until brief 718 resolved that
  against the one-sentence reply (662's tag after the first sentence stands);
  a reply may still carry more than one, the body's `queue_emotion` is an
  ADDITIVE bump with per-emotion decay built for exactly that (the manager's
  exclusive policy resolves the overlap), and the old app fired one tool call
  per tag occurrence (`audio_coordinator.py:1914` -> `core_tools:_handle_emotion`).
  A tap that spent one frame per run would be a behaviour change dressed as
  plumbing.

  Measured, against this brain's own store on 2026-09-17, so the "many" is a
  number and not a word:

      sqlite3 ~/.local/share/hexapod/hexapod.db
        "SELECT text FROM turns WHERE role='assistant'
           AND ts >= '2026-09-15T19:10:52Z'"     -- then count /\\[EMOTION:(\\w+)\\]/

      330 assistant turns, 265 with a tag, 598 tags; per reply 0:65 1:74 2:99
      3:46 4:42 5:4. **The most any one reply carried is five.**

  `MAX_FRAMES_PER_RUN` below is a bound around that measurement, not a tuning.

THE FILTER, AND WHY IT IS HERE RATHER THAN IN THE BUILDER

  `build_emotion` validates nothing (`v2.py:628` -- unlike `build_sfx` and
  `build_look_at`, which raise on an unknown member) and `_validate_out` runs
  only under `BRAIN_DEBUG_FRAMES`, so an out-of-set tag would reach the Pi and
  die in `motion/consumer.py:_on_emotion`'s `log.warning` -- INFO-invisible on
  the robot, counted under `emotion.unknown_tag` on a `/status` block nobody
  reads during a conversation. Silent.

  So the eleven are applied BEFORE the frame is built, through the prompt's OWN
  near-miss table (`prompts/AGENTS.md:66`), and anything still unknown after
  that is **dropped, counted, and named on `/health`** -- `unknown_values`
  carries the value itself, because "three were dropped" without the word is
  the reading that cannot be acted on. It is not a warning nobody reads.

  This is not hypothetical by one instance: of the 598 tags above, exactly one
  was outside the eleven -- a single `[EMOTION:amused]`, which the prompt's own
  table maps to `happy`.

THE ALPHA, AND THE ARITHMETIC

  See `EMOTION_ALPHA`. The wire carries `[0, 1]`; the body multiplies by
  `MAX_INTENSITY = 1.5`. The old app sent a raw 0.8. 0.8 / 1.5 = 0.5333...,
  rounded to the wire's three places by `build_emotion` = **0.533**, which the
  body turns back into 0.533 x 1.5 = **0.7995** -- 0.0005 under the number the
  robot has been living with, or 0.06%. That is the whole difference, and it is
  written down rather than left to be re-derived.

WHAT THIS DELIBERATELY DOES NOT DO

  * **It does not strip the tag from the delta text.** Contract 4.3's "in v2
    the text is PLAIN" is not true of the live wire -- the engine emits deltas
    through the v1 builder with the raw text on purpose (`look.py`'s module
    docstring; `build_assistant_delta` has no caller either), because the
    deployed app parses the tag out of the delta itself and is the way back.
    That is a Phase 4 next-slice item with its own change. This part adds a
    frame and removes nothing, exactly as B.3 did.
  * **It never sends the null-tag clear.** Contract 4.12's `tag: null`
    "returns the body to the ambient mood pose"; the old app had no caller for
    that on the reply path either -- an emotion bump decays on its own
    half-life (`motion/emotion.py`) -- so a clear at the run's terminal would
    be new behaviour, invented here, that cuts an expression off mid-decay.
    UNTESTED-BY-DESIGN, recorded rather than silently absent.
  * **It sends no frame for `[DANCE:x]`, `[STOP]` or `[FACE_TRACKING:x]`.**
    The old app mapped all four labels to tools; the other three have no v2
    frame and are not this part's.

TASK 44: THE FRAME IS NO LONGER EMITTED WHERE IT IS DECIDED

  `docs/rules/body-audio.md` section 22, and Ryan on 2026-09-18: *"it's
  critical that the emotions play at the exact point in the audio where the
  tags appear."* The old app made the tag a POSITIONED MARK and fired it when
  playback reached its character offset
  (`RRRobot/robot/src/rrrobot/audio_subprocess.py:669-713`); this tap fired on
  the text, which arrives seconds before the sound. That is the regression he
  heard as "the emotion animations play several seconds before audio".

  So everything above this paragraph is unchanged -- the eleven, the near-miss
  table, the cap, the counters, the row -- and exactly one thing moves: a tag
  that survives `_decide` is now OFFERED to the voice socket together with its
  spoken character offset (`context/emotion_tags.parse_marks`), and the socket
  emits the frame with `anchor_samples` computed against its own PCM counter
  at the clause boundary (`gateway_voice/anchors.py`, `gateway_voice/session.py`).

  **The offer is never a dependency.** `anchor` returning False -- no voice
  socket, a `?speak=0` socket, a reply nothing is speaking -- emits the frame
  here and now with no anchor, which is this module's behaviour in every build
  before task 44. An expression that arrives early is a worse robot; an
  expression that never arrives is a broken one.
"""

from __future__ import annotations

import logging
from collections import OrderedDict
from collections.abc import Callable
from typing import Any

from mind.words import HeadLabels

from ..context.emotion_tags import EPISODE_TAGS, TagMark, parse_marks
from ..context.history import head_labels
from ..row_keys import BODY_EMOTION_EVENT, EVENT
from . import v2

log = logging.getLogger(__name__)

Frame = dict[str, Any]

#: `emotion_tags.ACTION_TAG_RE`'s label for this tag. One spelling.
EMOTION_LABEL = "EMOTION"

#: The eleven, from the brain's ONE table rather than a list typed here.
#: `REWRITE-PLAN.md` 6.1: "the brain owns that single table". A test asserts
#: this equals the wire schema's `mood_tag` enum and the body's `EMOTION_SPECS`
#: keys, which is the only way the three can disagree and stay quiet.
EMOTION_TAGS: frozenset[str] = frozenset(EPISODE_TAGS)

#: `prompts/AGENTS.md:66`, transcribed: "Map a near-miss to the closest of the
#: 11". THE PROMPT'S OWN TABLE, not a judgement made here -- the model is told
#: this mapping, so applying it in the brain agrees with what the model was
#: asked to do rather than substituting a second opinion for it. A value
#: outside both sets is dropped, because the same paragraph says "If none of
#: the 11 genuinely fit -- OMIT the tag entirely", and guessing one would be
#: the brain inventing an expression the model did not ask for.
NEAR_MISS: dict[str, str] = {
    # satisfied/proud/relieved/pleased/amused/playful/content -> happy
    "satisfied": "happy",
    "proud": "happy",
    "relieved": "happy",
    "pleased": "happy",
    "amused": "happy",
    "playful": "happy",
    "content": "happy",
    # determined/concentrating/serious -> focused
    "determined": "focused",
    "concentrating": "focused",
    "serious": "focused",
    # annoyed/frustrated/irritated -> angry
    "annoyed": "angry",
    "frustrated": "angry",
    "irritated": "angry",
    # sympathetic/sheepish/disappointed/embarrassed -> sad
    "sympathetic": "sad",
    "sheepish": "sad",
    "disappointed": "sad",
    "embarrassed": "sad",
    # triumphant/thrilled/eager -> excited
    "triumphant": "excited",
    "thrilled": "excited",
    "eager": "excited",
    # intrigued/interested -> curious
    "intrigued": "curious",
    "interested": "curious",
    # pensive/pondering -> thinking
    "pensive": "thinking",
    "pondering": "thinking",
    # shocked/startled/amazed -> surprised
    "shocked": "surprised",
    "startled": "surprised",
    "amazed": "surprised",
}

#: `RRRobot robot/src/rrrobot/motion/manager.py:295`:
#: `queue_emotion(self, emotion_name: str, delta: float = 0.8)`, and
#: `robot/src/rrrobot/tools/core_tools.py:404` -- the ONLY caller on the tag
#: path -- calls it `queue_emotion(emotion_name)` with **no delta**, so every
#: `[EMOTION:x]` the robot has ever acted on was a raw bump of 0.8. Read at
#: `487a4db`, cited not copied: that repo is never modified.
OLD_APP_RAW_DELTA = 0.8

#: `body/src/body/motion/emotion.py:31` (and `RRRobot`'s, the same number, the
#: same line: it is a lift). `body/motion/consumer.py:98`'s `raw_intensity`
#: multiplies the wire's alpha by it, so this module divides by it.
BODY_MAX_INTENSITY = 1.5

#: THE ARITHMETIC, WRITTEN OUT.
#:
#:     wire alpha = 0.8 / 1.5 = 0.53333...      -> 0.533 (build_emotion rounds
#:                                                 to three places, v2.py:637)
#:     body raw   = 0.533 * 1.5 = 0.7995        (consumer.py:105)
#:
#: 0.7995 against the old app's 0.8 is 0.0005 low -- 0.06% -- and the emotion
#: stack's own `alpha(name)` then divides by 1.5 again, so the specs see
#: 0.533 where they used to see 0.5333. Nothing downstream has a threshold
#: anywhere near that: `PRUNE_THRESHOLD` is the only cut in the stack and it
#: is two orders of magnitude away. The rounding is the wire's, not a choice
#: made here, and it is recorded rather than discovered later.
EMOTION_ALPHA = round(OLD_APP_RAW_DELTA / BODY_MAX_INTENSITY, 3)

#: How many live runs' reply text the tap holds at once, and how much of each.
#: `look.py:MAX_LIVE_RUNS`'s bound and its reason: a run whose terminal never
#: arrives must not grow a buffer for ever.
MAX_LIVE_RUNS = 8
MAX_RUN_CHARS = 16_384

#: A bound around the measurement in the module docstring, not a tuning: the
#: most any of 330 real replies carried was five. Sixteen is three times the
#: observed maximum, and it exists so that a decode that repeats one tag a
#: thousand times cannot put a thousand frames on the robot's socket. A run
#: that reaches it is counted (`capped`), never silent.
MAX_FRAMES_PER_RUN = 16


def resolve(value: str | None) -> tuple[str | None, bool]:
    """One tag value -> `(the member of the eleven, was it mapped)`.

    `(None, False)` is "drop this": not one of the eleven and not in the
    prompt's own near-miss table. Never raises and never guesses.

    The value is lower-cased first. `ACTION_TAG_RE` matches `\\w+`, so
    `[EMOTION:Happy]` parses as the tag `Happy`, which is not a member of any
    of these sets -- the eleven, `EMOTION_SPECS` and `EMOTION_RGB` are all
    lower-case. Case is not a near miss of meaning, it is a near miss of
    spelling, and dropping a reply's whole expression over a capital letter
    would be this module's own version of the fault it exists to close.
    """
    key = str(value or "").strip().lower()
    if not key:
        return None, False
    if key in EMOTION_TAGS:
        return key, False
    mapped = NEAR_MISS.get(key)
    if mapped is not None:
        return mapped, True
    return None, False


class _Run:
    """One live run's accumulated reply text and what it has already spent."""

    __slots__ = ("session_id", "text", "spent", "sent", "mapped", "dropped",
                 "capped", "tags", "axis_lost", "anchored", "immediate")

    def __init__(self, session_id: str) -> None:
        self.session_id = session_id
        self.text = ""
        #: How many COMPLETE `[EMOTION:x]` tags in `text` have been decided.
        #: The index, not the frame count: a dropped tag is spent too, or the
        #: next delta would re-decide it.
        self.spent = 0
        self.sent = 0
        self.mapped = 0
        self.dropped = 0
        self.capped = 0
        #: The tags actually sent, in order, for the run's ledger row.
        self.tags: list[str] = []
        #: Task 44. `text` is kept to `MAX_RUN_CHARS` by dropping its HEAD, and
        #: a spoken offset is counted from the reply's head -- so the moment
        #: the head goes, the axis goes with it. A run past the bound stops
        #: anchoring and says so rather than reporting offsets into a text that
        #: no longer starts where it says it does. A reply that long has
        #: already passed `MAX_FRAMES_PER_RUN`, so this is a guard, not a path.
        self.axis_lost = False
        #: Of `sent`, how many the voice socket took and will date.
        self.anchored = 0
        #: Of `sent`, how many went out at once with no anchor (no socket).
        self.immediate = 0

    @property
    def seen(self) -> int:
        return self.sent + self.dropped + self.capped


class EmotionTap:
    """The engine's `broadcast`, wrapped: deltas in, `emotion` frames out.

    One per brain process, with `broadcast`'s signature so it can be handed
    straight to `RunEngine(broadcast=...)`, which binds the callable it is
    given at construction. Two rules are `look.py`'s and matter more than
    anything this class decides: **the robot is served first** (the downstream
    call happens before a byte is looked at), and **the tap never breaks the
    broadcast** (a reply is never lost over an expression).
    """

    def __init__(
        self,
        downstream: Callable[[str, Frame], None],
        *,
        ledger: Callable[[dict[str, Any]], Any] | None = None,
        anchor: Callable[..., bool] | None = None,
        anchor_terminal: Callable[[str, str], None] | None = None,
        alpha: float = EMOTION_ALPHA,
        max_runs: int = MAX_LIVE_RUNS,
        max_chars: int = MAX_RUN_CHARS,
        max_frames_per_run: int = MAX_FRAMES_PER_RUN,
        in_conversation: Callable[[], bool] | None = None,
    ) -> None:
        self.downstream = downstream
        self.ledger = ledger
        #: **TASK 167: IS A CONVERSATION IN PROGRESS, ASKED AND NOT HELD.**
        #: A callable rather than a value because this object is built once at
        #: boot and the answer changes every few seconds; a value captured here
        #: would be the boot's answer for ever, which is the knob-read-once
        #: fault with a scene reading in it.
        #:
        #: WHY THE TAP NEEDS IT AT ALL. `v2.build_emotion` has two production
        #: callers. 164 gave `facing` to the act path
        #: (`perform.perform` -> `bid.initiate`); this one -- the reply's own
        #: `[EMOTION:<tag>]`, emitted on the voice socket -- passed none, so
        #: every frame it has ever sent carried no `facing` key, which on the
        #: wire means the full animation with both head-aiming channels live.
        #: The live counter says so: `motion.emotion.facing_off` read **0** on
        #: the robot at 2026-10-14T00:0xZ beside `emotes.fired` 99, so the
        #: body's withholding has never once engaged (gx10-1's read of the
        #: Pi's own `/status`).
        #:
        #: ABSENT MEANS `facing=True`, today's behaviour, and the boot line
        #: says so by name. The permissive default is deliberate and is Ryan's
        #: rule, stated at `moment.py:1802-1803`: a missing reading must fall
        #: on the side of ANIMATING, never of flattening, because he asked for
        #: the full ranges back. The production wiring always passes it
        #: (`app.py:2195`), asserted by a test that walks that construction.
        self.in_conversation = in_conversation
        #: Task 44. `(session_id, run_id, tag, spoken_offset, emit) -> took it`.
        #: `gateway_voice.anchors.ANCHORS.offer` in the brain; `None` here and
        #: in every test that does not care about timing, which is the same
        #: thing the wire's absent `anchor_samples` means. See the module
        #: docstring: the offer is never a dependency.
        self.anchor = anchor
        #: Task 44 (2026-09-18). `(session_id, run_id) -> None`, called at the
        #: run's terminal: `gateway_voice.anchors.ANCHORS.run_terminal` in the
        #: brain. An offer the registry is HOLDING for a socket that never
        #: asked to speak the run -- and one a socket took for a run it never
        #: spoke -- goes out undated here. The hold is what makes a tag offered
        #: before the reply's `tts` request datable at all; this is what bounds
        #: it to one run, so nothing can be held for ever.
        self.anchor_terminal = anchor_terminal
        self.alpha = float(alpha)
        self.max_runs = max_runs
        self.max_chars = max_chars
        self.max_frames_per_run = max_frames_per_run
        self._runs: OrderedDict[str, _Run] = OrderedDict()
        #: Tags seen, told apart. `sent` is frames on the socket; `mapped` is
        #: the near-miss table doing work (a rising `mapped` is a PROMPT
        #: finding, which is where the real fix is); `dropped` is the value
        #: the prompt says to omit and the model emitted anyway.
        self.sent = 0
        self.mapped = 0
        self.dropped = 0
        self.capped = 0
        #: Of `sent`, how the frame's timing was decided. `anchored` is a tag
        #: the voice socket took and will date against its own PCM counter;
        #: `immediate` is the pre-task-44 path, which is correct behaviour and
        #: not a fault -- but the two apart are the only way to see from
        #: `/health` whether the restoration is carrying traffic.
        self.anchored = 0
        self.immediate = 0
        #: TASK 167. Of `sent`, how the facing question was answered at emit.
        #: `facing_withheld` is the one that must MOVE on the first greeting
        #: after the publish: the body's own `motion.emotion.facing_off` read
        #: 0 on the robot before this landed, and a zero on a counter nobody
        #: has seen move cannot tell "the fix works and no act qualified" from
        #: "the fix is not reaching the wire". `facing_unreadable` is the
        #: callable raising, which keeps the full animation by Ryan's rule and
        #: must never be silent.
        self.facing_full = 0
        self.facing_withheld = 0
        self.facing_unreadable = 0
        self.runs_with_a_tag = 0
        self.rows = 0
        self.row_errors = 0
        #: WHICH values were dropped, and how many of each. A count with no
        #: word in it cannot be acted on, and the action is always a prompt
        #: change. Bounded so a decode loop cannot grow it without limit.
        self.unknown_values: dict[str, int] = {}

    def __call__(self, session_id: str, frame: Frame) -> None:
        try:
            self.downstream(session_id, frame)
        finally:
            try:
                self._observe(session_id, frame)
            except Exception:  # noqa: BLE001 - never break the broadcast
                log.exception(
                    "emotion: the tap raised on a %s frame", (frame or {}).get("type")
                )

    def snapshot(self) -> dict[str, Any]:
        """`health()["body"]["emotion"]`. Counters and the dropped words."""
        return {
            "sent": self.sent,
            "mapped": self.mapped,
            "dropped": self.dropped,
            "capped": self.capped,
            "anchored": self.anchored,
            "immediate": self.immediate,
            "facing_full": self.facing_full,
            "facing_withheld": self.facing_withheld,
            "facing_unreadable": self.facing_unreadable,
            "runs_with_a_tag": self.runs_with_a_tag,
            "unknown_values": dict(self.unknown_values),
            "rows": self.rows,
            "row_errors": self.row_errors,
            "live_runs": len(self._runs),
            "alpha": self.alpha,
        }

    # -- the watch ----------------------------------------------------------

    def _observe(self, session_id: str, frame: Frame) -> None:
        if not isinstance(frame, dict):
            return
        kind = frame.get("type")
        run_id = str(frame.get("run_id") or "")
        if kind == "run_state":
            # Contract 4.4/4.5: the terminal. Whatever this reply was going to
            # express, it has expressed.
            run = self._runs.pop(run_id, None)
            if run is not None:
                self._write_row(run_id, run)
            if self.anchor_terminal is not None and run_id:
                # Task 44: and whatever is still HELD for this run goes out
                # now, undated, rather than waiting for a reply that has
                # ended. Never raises past the tap's own guard.
                self.anchor_terminal(session_id, run_id)
            return
        if kind != "assistant_delta" or not run_id:
            return
        run = self._runs.get(run_id)
        if run is None:
            run = _Run(session_id)
            self._runs[run_id] = run
        run.text += str(frame.get("text") or "")
        self._runs.move_to_end(run_id)
        while len(self._runs) > self.max_runs:
            dropped_id, dropped = self._runs.popitem(last=False)
            # The row is written on the way out too, so a run whose terminal
            # never arrives is still in the record. Its terminal, if it ever
            # comes, finds nothing and writes nothing: one row per run either
            # way.
            self._write_row(dropped_id, dropped)
            log.info("emotion: dropped the buffer for run %s (bound)", dropped_id)

        marks = _emotion_marks(run.text, head_labels(session_id))  # BRIEF 792
        for mark in marks[run.spent:]:
            run.spent += 1
            self._decide(session_id, run_id, run, mark)

        if len(run.text) > self.max_chars:
            # Keep the tail, then RE-COUNT rather than subtracting: every
            # complete tag in the text has already been decided by the loop
            # above, so `spent` for the retained text is exactly the number of
            # complete tags it still contains. A tag cut in half by the
            # truncation parses as nothing, which is the right answer -- it was
            # decided while it was whole.
            run.text = run.text[-self.max_chars:]
            run.spent = len(_emotion_marks(run.text, head_labels(session_id)))
            # Task 44: the head is gone, so a spoken offset counted from the
            # head is no longer countable. Say so once and fall back to the
            # immediate path for the rest of this run, rather than reporting an
            # offset into a text that no longer starts where it claims to.
            if not run.axis_lost:
                run.axis_lost = True
                log.info("emotion: run %s passed the %d-char bound; the "
                         "remaining tags go out unanchored", run_id,
                         self.max_chars)

    def _decide(
        self, session_id: str, run_id: str, run: _Run, mark: TagMark
    ) -> None:
        value = mark.param
        if run.seen == 0:
            # The first tag of this run, whatever becomes of it. Counted
            # before the branches, so a run whose every tag was DROPPED is
            # still a run that carried one -- `runs_with_a_tag` beside `sent`
            # is what makes "the model tagged nothing" and "the model tagged
            # something the brain refused" different readings.
            self.runs_with_a_tag += 1
        tag, was_mapped = resolve(value)
        if tag is None:
            run.dropped += 1
            self.dropped += 1
            key = str(value or "").strip().lower() or "<empty>"
            if key in self.unknown_values or len(self.unknown_values) < 32:
                self.unknown_values[key] = self.unknown_values.get(key, 0) + 1
            log.info(
                "emotion: [EMOTION:%s] on run %s is not one of the eleven and "
                "has no near-miss mapping; dropped and counted (health: "
                "body.emotion.unknown_values)", value, run_id,
            )
            return
        if run.sent >= self.max_frames_per_run:
            run.capped += 1
            self.capped += 1
            log.info("emotion: run %s is at the %d-frame bound; [EMOTION:%s] "
                     "not sent", run_id, self.max_frames_per_run, value)
            return
        if was_mapped:
            run.mapped += 1
            self.mapped += 1
            log.info("emotion: [EMOTION:%s] -> %s on run %s (the prompt's own "
                     "near-miss mapping)", value, tag, run_id)
        run.sent += 1
        run.tags.append(tag)
        self.sent += 1

        def emit(anchor_samples: int | None) -> None:
            """Build and broadcast this tag's frame. The ONE emit path.

            Handed to the voice socket so that the frame is built with the
            tap's own tag and alpha wherever it is finally sent from -- the
            socket decides WHEN, never WHAT. Never raises past the tap's own
            guard: `__call__` wraps `_observe`, and the socket's caller wraps
            this (`anchors.AnchorRegistry.offer`, `session._flush_anchors`).
            """
            #: TASK 167. Asked at EMIT and not at parse: the tag may be
            #: anchored and held for a run whose audio has not started, so the
            #: honest question is whether a conversation is in progress when
            #: the frame actually goes, which is when the head would move.
            facing = True
            if self.in_conversation is not None:
                try:
                    facing = not bool(self.in_conversation())
                except Exception:  # noqa: BLE001 - a reading never costs a frame
                    self.facing_unreadable += 1
                    log.warning("emotion: the conversation reading raised; "
                                "the frame keeps its full animation",
                                exc_info=True)
            self.downstream(
                session_id,
                v2.build_emotion(
                    tag, self.alpha, run_id=run_id,
                    anchor_samples=anchor_samples, facing=facing,
                ),
            )
            if facing:
                self.facing_full += 1
            else:
                self.facing_withheld += 1

        # Task 44. The offer, and the fall-back that makes it an offer.
        if self.anchor is not None and not run.axis_lost:
            try:
                took = bool(
                    self.anchor(session_id, run_id, tag, mark.spoken_offset, emit)
                )
            except Exception:  # noqa: BLE001 - never break the broadcast
                took = False
                log.exception("emotion: offering run %s's anchor raised", run_id)
            if took:
                run.anchored += 1
                self.anchored += 1
                return
        run.immediate += 1
        self.immediate += 1
        emit(None)

    # -- the record ---------------------------------------------------------

    def _write_row(self, run_id: str, run: _Run) -> None:
        """One `body.emotion` ledger row per run that carried a tag.

            select json from ledger
             where source='gateway' and writer='brain.body'
               and json_extract(json, '$.event') = 'body.emotion'

        WHY A ROW PER RUN AND NOT A COLUMN ON `runs`. The brief asks for "the
        count per run on the run row". `runs` (`store/schema.sql:75`) has no
        column for it and no free-form field; adding one is a table rebuild
        (migration 0002's rule: a migration must also be correct against a
        database that already has the new shape, so it is a rebuild and not an
        `ADD COLUMN`) AND a new coupling, because `_append_run_row` is the
        engine's and this tap is outside the engine by construction -- it wraps
        the engine's `broadcast`. So the count is written where every other
        per-run fact the brain keeps about the body is written: a `gateway`
        ledger row carrying `run_id`, which joins to `runs` on that column in
        one query. `why.py` made the same call for the same reason ("a new
        source would need a table rebuild, which is why the brief says no
        migration") and `body/telemetry.py` and `body/gesture.py` wear the
        `body.` event prefix a later migration would relabel on.

        **This is a deviation from the brief's words and it is Ryan's to
        overrule.** If the count belongs on `runs` itself, it is migration
        0016 plus a handle from the engine to this tap, and it is a bigger
        change than the frame it records.

        Never raises: a record is never worth a reply.
        """
        if self.ledger is None or run.seen == 0:
            return
        try:
            self.ledger({
                EVENT: BODY_EMOTION_EVENT,
                "run_id": run_id,
                "session_id": run.session_id,
                #: Frames put on the socket for this run, in order.
                "sent": run.sent,
                "tags": list(run.tags),
                #: Of `sent`, how many needed the prompt's near-miss table.
                "mapped": run.mapped,
                #: Tags outside the eleven with no mapping. A reply's
                #: expression the robot never made.
                "dropped": run.dropped,
                #: Tags past `MAX_FRAMES_PER_RUN`. Expected to stay 0.
                "capped": run.capped,
                #: Task 44: of `sent`, how many carried an `anchor_samples`
                #: and how many went out at once. The char offset and the
                #: clause index stay OFF the wire and land on the voice
                #: socket's own `turn_marks` row, so there is one source of
                #: truth per fact (results 44, "one actionable field").
                "anchored": run.anchored,
                "immediate": run.immediate,
                "alpha": self.alpha,
            })
            self.rows += 1
        except Exception:  # noqa: BLE001 - the instrument never stops the robot
            self.row_errors += 1
            log.exception("emotion: the body.emotion row could not be written")


def _emotion_marks(text: str, labels: HeadLabels | None = None) -> list[TagMark]:
    """Every COMPLETE `[EMOTION:x]` in the accumulated reply, **with its offset**.

    Through `emotion_tags.parse_tags`, which is the one parser for this
    grammar. A half-arrived tag matches nothing there, which is what makes
    accumulating the right shape rather than a workaround -- and is why this
    returns a LIST and the caller keeps an index into it: the same list, one
    delta longer, is the same tags plus whatever has since completed.

    Imported at module scope, unlike `look.py`'s deferred one: that import is
    deferred because `console/perception_views.py` is the console's module on
    the socket path, and `context/emotion_tags.py` imports `re` and
    `dataclasses` and nothing else.

    TASK 44: `parse_marks`, not `parse_tags`, so each tag carries where it
    stood in the SPOKEN text -- the axis `gateway_voice/session.py` turns into
    samples. `head=True` because `text` accumulates from the reply's first
    delta, so its head IS the reply's head and a `SAY:` prefix is not spoken;
    the session strips it on the same terms (`_at_head`), and an axis the two
    ends count differently is not an axis.

    BRIEF 792: `labels`, the history's labels the session drops at the
    reply's head (`history.head_labels`), for the same reason.
    """
    return [mark for mark in parse_marks(text, head=True, labels=labels)
            if mark.label == EMOTION_LABEL and mark.param]


def emotion_tap(
    downstream: Callable[[str, Frame], None], **kwargs: Any
) -> EmotionTap:
    """`frame_tap`-shaped constructor, for `brain/app.py`'s wiring line."""
    return EmotionTap(downstream, **kwargs)


__all__ = [
    "BODY_MAX_INTENSITY",
    "EMOTION_ALPHA",
    "EMOTION_LABEL",
    "EMOTION_TAGS",
    "MAX_FRAMES_PER_RUN",
    "MAX_LIVE_RUNS",
    "MAX_RUN_CHARS",
    "NEAR_MISS",
    "OLD_APP_RAW_DELTA",
    "EmotionTap",
    "emotion_tap",
    "resolve",
]
