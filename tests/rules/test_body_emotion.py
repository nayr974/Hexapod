"""Task 40 Part F: `[EMOTION:x]` becoming an `emotion` frame the body acts on.

WHAT COULD BE WRONG HERE AND WOULD BE SILENT, WHICH IS WHY EACH TEST EXISTS

  * **The tag arriving split across two deltas.** It is this tag's own scar:
    on run `rc6c907da4b13` an `[EMOTION:` split across a delta boundary matched
    neither half and was SPOKEN ALOUD as prose, three times in one reply
    (contract 4.3). A per-delta matcher would pass every other test in this
    file and lose those.
  * **A value outside the eleven.** `v2.build_emotion` validates nothing and
    `_validate_out` runs only under `BRAIN_DEBUG_FRAMES`, so an unknown tag
    reaches the Pi and dies in a `log.warning` on a body nobody is reading at
    INFO. One of the 598 tags the live robot emitted since 2026-09-15 was
    exactly that (`amused`).
  * **One frame per run instead of many.** `LookAtTap` spends one look per run
    by design and this is modelled on it; copying that would quietly halve
    -- or worse -- what the prompt asks for.
  * **The alpha.** The wire is `[0, 1]` and the body multiplies by 1.5. A
    number carried across that boundary unconverted is a silent 0.667x on
    every expression the robot makes, which is the fault
    `motion/consumer.py:raw_intensity` was written keyword-only to refuse.

Each has its seen-to-fail beside it. WHAT IS NOT HERE AND NEEDS THE ROBOT:
that the eyes change colour and the antennas move. This file proves the brain
emits a conformant frame and that the assembled shell turns it into a bump on
the eyes' queue; it proves nothing about an LED.
"""

from __future__ import annotations

import json
import pathlib
import re

import jsonschema
import pytest
from brain.body import v2
from brain.body.emotion import (
    BODY_MAX_INTENSITY,
    EMOTION_ALPHA,
    EMOTION_TAGS,
    MAX_FRAMES_PER_RUN,
    NEAR_MISS,
    OLD_APP_RAW_DELTA,
    EmotionTap,
    resolve,
)
from brain.context.emotion_tags import EPISODE_TAGS, parse_tags
from brain.row_keys import BODY_EMOTION_EVENT, EVENT

REPO = pathlib.Path(__file__).resolve().parents[2]
V2_SCHEMA = json.loads(
    (REPO / "docs" / "contracts" / "body-protocol-v2.schema.json").read_text("utf-8")
)


def _valid(frame):
    jsonschema.Draft202012Validator(V2_SCHEMA).validate(frame)
    defs = V2_SCHEMA["$defs"]
    jsonschema.Draft202012Validator(
        {**defs[frame["type"]], "$defs": defs}
    ).validate(frame)
    missing = [f for f in defs[frame["type"]].get("x-emitter-required", ())
               if f not in frame]
    assert not missing, missing
    return frame


class _Downstream:
    """The broadcast the tap wraps: every frame, in order, with its session."""

    def __init__(self) -> None:
        self.frames: list[tuple[str, dict]] = []

    def __call__(self, session_id: str, frame: dict) -> None:
        self.frames.append((session_id, frame))

    def of(self, kind: str) -> list[dict]:
        return [f for _, f in self.frames if f.get("type") == kind]


class _Ledger:
    def __init__(self, *, raises: bool = False) -> None:
        self.rows: list[dict] = []
        self.raises = raises

    def __call__(self, row: dict) -> int:
        if self.raises:
            raise RuntimeError("no store")
        self.rows.append(row)
        return len(self.rows)


def _rid(n: int) -> str:
    """A run id the wire's own pattern accepts: `r` + 12 lowercase hex.

    `$defs.run_id`, unchanged from v1 (`engine.py:330-331`). A short made-up
    id passes every assertion in this file except the schema's, which is the
    reason the schema is validated here at all.
    """
    return f"r{n:012x}"


def _delta(run_id: str, seq: int, text: str) -> dict:
    return {"type": "assistant_delta", "run_id": run_id, "seq": seq, "text": text}


def _terminal(run_id: str) -> dict:
    return {"type": "run_state", "run_id": run_id, "state": "final", "reason": ""}


# =====================================================================
# 1. the eleven, in one set
# =====================================================================


def test_the_eleven_are_one_set_across_the_prompt_the_wire_and_the_body():
    """Four spellings of one vocabulary, asserted equal rather than assumed.

    `REWRITE-PLAN.md` 6.1: "the brain owns that single table". The sender is
    the first thing that would break if the four ever drifted, because it
    filters on the brain's copy and the body acts on its own.
    """
    from body.motion.emotion_specs import EMOTION_SPECS
    from body.shell.eyes import EMOTION_RGB

    wire = set(V2_SCHEMA["$defs"]["mood_tag"]["enum"])
    assert EMOTION_TAGS == set(EPISODE_TAGS) == wire
    assert EMOTION_TAGS == set(EMOTION_SPECS) == set(EMOTION_RGB)
    assert len(EMOTION_TAGS) == 11

    # and the prompt's own list, read from the file the model is given
    line = next(
        line for line in (REPO / "prompts" / "AGENTS.md").read_text("utf-8").splitlines()
        if "accepts ONLY these 11 verbatim values" in line
    )
    prompt_names = set(re.findall(r"`(\w+)`", _next_nonblank(line)))
    assert prompt_names == EMOTION_TAGS


def _next_nonblank(marker_line: str) -> str:
    text = (REPO / "prompts" / "AGENTS.md").read_text("utf-8").splitlines()
    start = text.index(marker_line)
    for line in text[start + 1:]:
        if line.strip():
            return line
    raise AssertionError("the eleven are not listed under their own heading")


def test_the_near_miss_table_is_the_prompts_own_and_lands_inside_the_eleven():
    """Every mapping the prompt names, and nothing invented beside it.

    A near-miss table that pointed at a twelfth name would be a value the body
    has no spec for, dropped in a warning on the robot -- the exact failure the
    filter exists to prevent, reintroduced by the filter itself.
    """
    paragraph = next(
        line for line in (REPO / "prompts" / "AGENTS.md").read_text("utf-8").splitlines()
        if "Map a near-miss to the closest of the 11" in line
    )
    # "satisfied/proud/... -> `happy`; determined/... -> `focused`; ..."
    declared: dict[str, str] = {}
    for group, target in re.findall(r"([a-z/]+) → `(\w+)`", paragraph):
        for name in group.split("/"):
            declared[name] = target
    assert declared, "the prompt's mapping paragraph did not parse"
    assert NEAR_MISS == declared
    assert set(NEAR_MISS.values()) <= EMOTION_TAGS
    assert not (set(NEAR_MISS) & EMOTION_TAGS), "a near miss is never a member"


def test_an_unknown_value_resolves_to_nothing_rather_than_to_a_guess():
    assert resolve("curious") == ("curious", False)
    assert resolve("amused") == ("happy", True)
    assert resolve("flabbergasted") == (None, False)
    assert resolve("") == (None, False)
    assert resolve(None) == (None, False)
    # case is a near miss of spelling, not of meaning
    assert resolve("Happy") == ("happy", False)


# =====================================================================
# 2. the frame
# =====================================================================


def test_a_tag_becomes_a_conformant_emotion_frame_and_the_delta_is_untouched():
    """The whole of Part F, and the constraint beside it.

    The deployed app parses `[EMOTION:x]` out of the delta itself, so the bytes
    it receives must not change: contract 4.3's plain text is a later slice's.
    This part adds a frame and removes nothing.
    """
    down = _Downstream()
    tap = EmotionTap(down)
    tap("reachy", _delta(_rid(1), 0, "[EMOTION:curious] What is that?"))
    tap("reachy", _terminal(_rid(1)))

    frames = down.of("emotion")
    assert len(frames) == 1
    _valid(frames[0])
    assert frames[0]["tag"] == "curious"
    assert frames[0]["run_id"] == _rid(1)
    assert v2.reaches_robot_socket("emotion") is True

    delta = down.of("assistant_delta")[0]
    assert delta["text"] == "[EMOTION:curious] What is that?"
    # and the expression follows the delta rather than displacing it
    assert [f["type"] for _, f in down.frames] == [
        "assistant_delta", "emotion", "run_state"]


def test_many_frames_per_reply_and_not_one_per_run():
    """The one place this deliberately differs from `LookAtTap`.

    `prompts/AGENTS.md`: "multiple per reply, freely mid-sentence as mood
    shifts". `look.py:260` spends one look per run and a tap copied from it
    without this test would do the same here and look correct.
    """
    down = _Downstream()
    tap = EmotionTap(down)
    tap("reachy", _delta(_rid(2), 0, "[EMOTION:thinking] Hold on. "))
    tap("reachy", _delta(_rid(2), 1, "[EMOTION:happy] Got it! [EMOTION:excited] Look."))
    assert [f["tag"] for f in down.of("emotion")] == ["thinking", "happy", "excited"]
    assert tap.sent == 3
    assert tap.snapshot()["runs_with_a_tag"] == 1


def test_a_tag_seen_once_is_not_sent_again_on_the_next_delta():
    """The index, not the text, is what makes "already expressed" a fact.

    Every delta re-parses the WHOLE accumulated reply, so a tap that sent every
    tag it found would re-send the first one on every remaining delta of the
    reply -- twelve frames for a three-tag sentence, and additive bumps that
    would saturate the stack.
    """
    down = _Downstream()
    tap = EmotionTap(down)
    for seq, text in enumerate(("[EMOTION:sad] ", "oh. ", "well. ", "never mind.")):
        tap("reachy", _delta(_rid(3), seq, text))
    assert [f["tag"] for f in down.of("emotion")] == ["sad"]


# =====================================================================
# 3. the split tag -- the fault class this shape exists for
# =====================================================================


def test_a_tag_split_across_two_deltas_still_expresses():
    """SEEN TO FAIL, in the first two assertions.

    Contract 4.3 and `gateway_voice/session.py:2002-2015`: on run
    `rc6c907da4b13` an `[EMOTION:` split across two deltas matched neither
    strip and was spoken as prose. The first two assertions are what a
    per-delta matcher sees -- nothing, twice -- and the third is what the
    accumulated text sees.
    """
    halves = ("Wait. [EMO", "TION:confused] I do not follow.")
    assert parse_tags(halves[0])[1] == []          # SEEN TO FAIL, per delta
    assert parse_tags(halves[1])[1] == []
    assert parse_tags("".join(halves))[1] != []    # ... and together

    down = _Downstream()
    tap = EmotionTap(down)
    for seq, half in enumerate(halves):
        tap("reachy", _delta(_rid(4), seq, half))
    assert [f["tag"] for f in down.of("emotion")] == ["confused"]


def test_a_tag_split_three_ways_and_at_the_colon_still_expresses():
    """The boundary can fall anywhere. A tokeniser does not respect brackets."""
    down = _Downstream()
    tap = EmotionTap(down)
    for seq, part in enumerate(("[EMOTION", ":", "aff", "ectionate", "] hey.")):
        tap("reachy", _delta(_rid(5), seq, part))
    assert [f["tag"] for f in down.of("emotion")] == ["affectionate"]


# =====================================================================
# 4. the filter
# =====================================================================


def test_an_unknown_value_is_dropped_counted_and_named():
    """Dropped, and the WORD kept -- not logged as a warning and forgotten.

    The fix for a value outside the eleven is always a prompt change, and a
    bare count cannot name the value to fix.
    """
    down = _Downstream()
    tap = EmotionTap(down)
    tap("reachy", _delta(_rid(6), 0, "[EMOTION:flabbergasted] well then. "))
    tap("reachy", _delta(_rid(6), 1, "[EMOTION:happy] anyway."))
    tap("reachy", _terminal(_rid(6)))

    assert [f["tag"] for f in down.of("emotion")] == ["happy"]
    snap = tap.snapshot()
    assert snap["dropped"] == 1 and snap["sent"] == 1
    assert snap["unknown_values"] == {"flabbergasted": 1}
    # a dropped tag still makes this a run that carried one
    assert snap["runs_with_a_tag"] == 1


def test_an_unknown_value_is_seen_to_fail_at_the_body():
    """SEEN TO FAIL: what an UNFILTERED tag does when it reaches the body.

    This is the assertion that makes the filter worth having. `build_emotion`
    builds the frame happily, the wire schema REFUSES it, and the body's own
    router drops it into a counter and a warning -- which on the robot is
    nothing at all. The filter's job is that this never leaves the brain.
    """
    from body.motion.consumer import MotionFrames

    loose = v2.build_emotion("flabbergasted", EMOTION_ALPHA, run_id=_rid(7))
    assert loose["tag"] == "flabbergasted"          # the builder validates nothing
    with pytest.raises(jsonschema.ValidationError):
        _valid(loose)                               # the wire would refuse it

    class FakeManager:
        def __init__(self) -> None:
            self.bumps: list[tuple] = []

        def queue_emotion(self, name, delta, *, facing=True):
            # Mirrors the real signature (body 0.8.10). This double is never
            # called in this test -- the tag is refused upstream -- but a
            # double that drifts from its writer is how the next change
            # discovers its stubs one TypeError at a time.
            self.bumps.append((name, delta, facing))

    manager = FakeManager()
    router = MotionFrames(manager=manager)
    assert router.handle(loose) is False            # ... and the body refuses it
    assert manager.bumps == []
    assert router.emotion.unknown_tag == 1


def test_the_prompts_own_near_miss_mapping_is_applied():
    """`[EMOTION:amused]` -> `happy`, which is the one real instance.

    Of the 598 tags the robot emitted between 2026-09-15T19:10:52Z and
    2026-09-17, exactly one was outside the eleven and it was this one.
    """
    down = _Downstream()
    tap = EmotionTap(down)
    tap("reachy", _delta(_rid(8), 0, "[EMOTION:amused] that is ridiculous."))
    frames = down.of("emotion")
    assert [f["tag"] for f in frames] == ["happy"]
    _valid(frames[0])
    assert tap.snapshot()["mapped"] == 1
    assert tap.snapshot()["dropped"] == 0


# =====================================================================
# 5. the alpha
# =====================================================================


def test_the_alpha_is_the_old_apps_own_number_through_the_bodys_multiplier():
    """The arithmetic, asserted end to end rather than asserted as a constant.

    `RRRobot motion/manager.py:295` is `queue_emotion(name, delta: float = 0.8)`
    and `tools/core_tools.py:404` -- the only caller on the tag path -- passes
    no delta, so every `[EMOTION:x]` the robot has acted on was a raw 0.8.

        0.8 / 1.5 = 0.5333... -> 0.533 on the wire (build_emotion rounds to 3)
        0.533 * 1.5 = 0.7995 at the body (consumer.py:105)

    0.0005 under the old number, which is 0.06%.
    """
    from body.motion.consumer import raw_intensity
    from body.motion.emotion import MAX_INTENSITY

    assert MAX_INTENSITY == BODY_MAX_INTENSITY == 1.5
    assert EMOTION_ALPHA == round(OLD_APP_RAW_DELTA / BODY_MAX_INTENSITY, 3) == 0.533

    down = _Downstream()
    tap = EmotionTap(down)
    tap("reachy", _delta(_rid(9), 0, "[EMOTION:focused] right."))
    frame = down.of("emotion")[0]
    assert frame["intensity"] == 0.533
    landed = raw_intensity(alpha=frame["intensity"])
    assert landed == pytest.approx(0.7995)
    assert abs(landed - OLD_APP_RAW_DELTA) < 0.001


# =====================================================================
# 6. the whole chain, to the eyes' queue
# =====================================================================


def test_a_tag_in_a_delta_reaches_the_eyes_queue_through_the_assembled_shell():
    """End to end from the reply text, against the real shell.

    `tests/body/test_shell_eyes.py` drives a hand-written wire frame into this
    same path; this drives the frame the BRAIN actually builds, from the text
    the model actually emits, so the two halves are joined by a test and not by
    a reading. The route is `EmotionTap` -> `emotion` frame ->
    `MotionFrames._on_emotion` -> `queue_emotion` -> the manager's observer ->
    `EyesController.express`. Nothing here starts a tick or opens a port.
    """
    from body.shell import config as configmod
    from body.shell.app import BodyShell

    class Sink:
        def set_target(self, *, head, antennas, body_yaw) -> None:
            pass

    app = BodyShell(
        configmod.Config(brain_url="", motion_enabled=True, eyes_enabled=True,
                         tick_s=0.01),
        robot_sink=Sink(),
        install_logging=False,
    )
    app.eyes._accepting = True  # noqa: SLF001 -- the controller is not started

    down = _Downstream()
    tap = EmotionTap(down)
    tap("reachy", _delta(_rid(10), 0, "[EMOTION:curious] What is that? [EMOTION:happy] Oh!"))

    frames = down.of("emotion")
    assert [f["tag"] for f in frames] == ["curious", "happy"]
    for frame in frames:
        _valid(frame)
        assert app.motion_frames.handle(frame) is True

    got = [app.eyes._q.get_nowait() for _ in range(app.eyes._q.qsize())]  # noqa: SLF001
    assert got == [("emotion", "curious"), ("emotion", "happy")]
    assert app.motion_frames.emotion.applied == 2
    assert app.motion_frames.emotion.unknown_tag == 0


# =====================================================================
# 7. the record, and the bounds
# =====================================================================


def test_the_per_run_count_lands_on_one_ledger_row_at_the_terminal():
    """"The count per run", joined to `runs` on `run_id`.

    One row per run that carried a tag, whatever became of the tags: a reply
    whose every expression was dropped is the row a reader most needs.
    """
    ledger = _Ledger()
    down = _Downstream()
    tap = EmotionTap(down, ledger=ledger)
    tap("reachy", _delta(_rid(11), 0, "[EMOTION:thinking] hmm [EMOTION:amused] ha "))
    tap("reachy", _delta(_rid(11), 1, "[EMOTION:smug] and there we are."))
    assert ledger.rows == []                      # nothing until the terminal
    tap("reachy", _terminal(_rid(11)))

    assert len(ledger.rows) == 1
    row = ledger.rows[0]
    assert row[EVENT] == BODY_EMOTION_EVENT
    assert row["run_id"] == _rid(11) and row["session_id"] == "reachy"
    assert row["sent"] == 2 and row["tags"] == ["thinking", "happy"]
    assert row["mapped"] == 1 and row["dropped"] == 1 and row["capped"] == 0
    assert row["alpha"] == EMOTION_ALPHA
    # a second terminal for the same run writes nothing: one row per run
    tap("reachy", _terminal(_rid(11)))
    assert len(ledger.rows) == 1


def test_a_run_with_no_tag_writes_no_row():
    ledger = _Ledger()
    tap = EmotionTap(_Downstream(), ledger=ledger)
    tap("reachy", _delta(_rid(12), 0, "just words, no tags at all."))
    tap("reachy", _terminal(_rid(12)))
    assert ledger.rows == []
    assert tap.snapshot()["runs_with_a_tag"] == 0


def test_a_ledger_that_raises_never_breaks_the_broadcast():
    """A record is never worth a reply. The counter is what says it happened."""
    ledger = _Ledger(raises=True)
    down = _Downstream()
    tap = EmotionTap(down, ledger=ledger)
    tap("reachy", _delta(_rid(13), 0, "[EMOTION:sleepy] night."))
    tap("reachy", _terminal(_rid(13)))
    assert [f["tag"] for f in down.of("emotion")] == ["sleepy"]
    assert tap.snapshot()["rows"] == 0 and tap.snapshot()["row_errors"] == 1


def test_the_terminal_drops_the_buffer_and_the_buffers_are_bounded():
    ledger = _Ledger()
    tap = EmotionTap(_Downstream(), ledger=ledger, max_runs=2)
    for run in (_rid(20), _rid(21), _rid(22), _rid(23)):
        tap("reachy", _delta(run, 0, "[EMOTION:happy] hi"))
    assert tap.snapshot()["live_runs"] == 2
    # the evicted runs are still in the record
    assert [r["run_id"] for r in ledger.rows] == [_rid(20), _rid(21)]
    tap("reachy", _terminal(_rid(23)))
    assert tap.snapshot()["live_runs"] == 1


def test_the_text_bound_does_not_re_express_what_the_reply_already_expressed():
    """The truncation keeps the tail and RE-COUNTS.

    A tap that left the spent index alone while cutting the front off the text
    would re-send every tag still in the retained tail -- the bound turning
    into a repeat, which is the worst version of this frame.
    """
    down = _Downstream()
    tap = EmotionTap(down, max_chars=64)
    tap("reachy", _delta(_rid(14), 0, "[EMOTION:angry] " + "x" * 200))
    tap("reachy", _delta(_rid(14), 1, " [EMOTION:sad] " + "y" * 20))
    tap("reachy", _delta(_rid(14), 2, "z" * 200))
    assert [f["tag"] for f in down.of("emotion")] == ["angry", "sad"]


def test_the_per_run_frame_bound_is_counted_and_not_silent():
    down = _Downstream()
    tap = EmotionTap(down)
    tap("reachy", _delta(_rid(15), 0, "[EMOTION:happy] " * (MAX_FRAMES_PER_RUN + 3)))
    assert len(down.of("emotion")) == MAX_FRAMES_PER_RUN
    assert tap.snapshot()["capped"] == 3


def test_the_tap_never_breaks_the_broadcast():
    """The robot is served first and this second; nothing here may cost a
    delta. A frame that makes the watch raise is logged and stepped over."""

    class _Boom(dict):
        def get(self, key, default=None):
            if key == "text":
                raise RuntimeError("boom")
            return super().get(key, default)

    down = _Downstream()
    tap = EmotionTap(down)
    frame = _Boom({"type": "assistant_delta", "run_id": _rid(16), "text": "[EMOTION:sad]"})
    tap("reachy", frame)
    assert down.frames and down.frames[0][1] is frame   # the delta still went out
    assert down.of("emotion") == []
