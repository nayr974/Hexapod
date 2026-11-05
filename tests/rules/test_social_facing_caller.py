"""TASK 164: `facing: false` reaches the body from the production act path.

**THE FAULT, IN FULL.** Since 2026-10-12, on every reply during which the social
layer initiates an act, the robot's head leaves Ryan's face: peak `head.yaw`
48.70 deg during a reply, measured through both halves on gx10-2 (results 152
section 1.2). Task 156(b) added `facing=not in_conversation` on a composed act's
emotion frame so the body withholds the two channels that aim the head
(`channels.FACING_CHANNELS`) while he is in conversation, and **nothing ever
sent it**:

  * `MomentTask.tick` is the only production site that computes
    `in_conversation` (`moment.py:1790`) and until 164 it handed that reading to
    `Answerer.answer` ALONE. `answer` gets no `episode_s`, and `rung_for` needs
    `episode_s >= EPISODE_RUNG1_S` for any emotion-bearing rung, so the answer
    path reaches only the glance rung -- and in a conversation the same tick's
    hold has already set `Follow(id:Ryan)`, where that arm declines outright
    (measured: `acts` 0, no act row). The one wired consumer could never animate.
  * The two sites that CAN animate took the permissive default: `perform.py:98`
    (the decision performer) and `l4.py:558` (the INSTEAD route).

**WHY THE FIX IS ONE KEYWORD AT ONE FUNNEL.** `perform.perform` is the single
place every initiated act passes through: rungs 0 to 3 reach `bid.initiate`
from it directly, rungs 4 and 5 through `_words` -> `l4.words`. So the reading
is threaded tick -> `_perform` -> `perform` -> both, and it is never
re-derived: a second reader of `conversation.state` would be the two-spellings
fault, and 152's own stage 2 showed what re-deriving costs.

**WHAT THIS FILE ASSERTS AND WHAT IT DELIBERATELY DOES NOT.** The brief's step 3
is explicit that the glance-only answer path is RECORDED, not changed: `answer`
without `episode_s` reaching only the glance rung stays exactly as it is, and
the test that pins it lives in `tests/rules/test_rearm_sequence.py` with its
measured `acts 0`. Nothing here widens the answer path.
"""

from __future__ import annotations

import ast
import asyncio
import pathlib
import warnings

import pytest
from brain.social import l4, rows
from brain.social import perform as perform_mod
from brain.store import Store

from .test_rearm_sequence import Rig, _scene, _tick

REPO = pathlib.Path(__file__).resolve().parents[2]
SESSION = "reachy"

#: The packages whose calls are PRODUCTION. `tests/` is excluded on purpose --
#: a test may legitimately call `initiate` without the reading, and including
#: it would make this pin fail for the wrong reason.
PRODUCTION = ("brain/src", "mind/src", "perception/src", "body/src")


@pytest.fixture()
def store(tmp_path):
    return Store.open(tmp_path / "hexapod.db")


def _emotion_frames(rig: Rig) -> list[dict]:
    return [f for f in rig.client.queue
            if isinstance(f, dict) and f.get("type") == "emotion"]


def _decision(*, rung: int, who: str = "id:Ryan") -> dict:
    """A gate decision at an emotion-bearing rung, in `perform`'s own shape.

    Only the keys `perform` reads: `act`, `rung`, `who`, `why`. Built here
    rather than through `Gate.decide` because the gate cannot be made to choose
    a rung in a fixture -- 139.1 measured that no rung 0-3 candidate clears its
    cost with `pressure=0.0` passed as a literal at `moment.py:1234` -- and the
    subject of this file is the THREADING, not the economics. The arm that does
    go through the production tick is below.
    """
    return {"act": True, "rung": rung, "who": who, "why": "gate"}


# ------------------------------------------------- the walk over every caller


def _initiate_calls() -> list[tuple[str, int, list[str]]]:
    """Every `.initiate(...)` call under the production packages, by AST.

    AST and not grep, for the reason gx10-1's 19:4xZ reading makes concrete:
    `grep -n agenda_id brain/src/brain/social/l4.py` returns two hits that are
    the SUBMIT path forwarding a parameter, not the row's payload, so a
    grep-level answer to "does this module know about the name" is yes and is
    wrong about the thing being asked. The question here is what a CALL passes.
    """
    found: list[tuple[str, int, list[str]]] = []
    #: **PARSING EVERY PRODUCTION FILE EMITS TWO `SyntaxWarning`s THAT ARE NOT
    #: MINE AND ARE WORTH NAMING.** `console/perception_views.py:1755` and
    #: `context/blocks.py:736` carry `\w` inside a NON-RAW string, so every
    #: `ast.parse` of them warns "invalid escape sequence". Harmless at runtime
    #: (CPython keeps the literal) and invisible to `make lint`, because ruff's
    #: W605 is not among the enabled rules -- a rule that is not enabled is a
    #: rule nobody is keeping, which is the shape worth recording. Suppressed
    #: HERE rather than fixed there: two unrelated files are not 164's scope and
    #: a walk that adds two warnings to every receipt from now on is noise this
    #: test introduced. Recorded in results 164; enabling W605 is a lint-config
    #: decision for both boxes, not a drive-by.
    for prefix in PRODUCTION:
        for path in sorted((REPO / prefix).rglob("*.py")):
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", SyntaxWarning)
                tree = ast.parse(path.read_text())
            for node in ast.walk(tree):
                if (isinstance(node, ast.Call)
                        and isinstance(node.func, ast.Attribute)
                        and node.func.attr == "initiate"):
                    found.append((str(path.relative_to(REPO)), node.lineno,
                                  sorted(k.arg for k in node.keywords if k.arg)))
    return found


def test_EVERY_PRODUCTION_INITIATE_CALLER_PASSES_IN_CONVERSATION():
    """The acceptance line, as a walk rather than two named files.

    Named files would pass the day a third caller arrives without the reading,
    which is exactly how this fault got here: 156(b) added the parameter and
    the two callers that existed were never visited. The walk's own denominator
    is asserted, because a walk that found nothing would pass silently -- the
    empty-instrument shape, and this pin is one `rglob` away from it.
    """
    calls = _initiate_calls()
    assert len(calls) >= 2, (
        f"the walk found {len(calls)} `.initiate(` call(s) under {PRODUCTION}: "
        f"{calls}. Under two it has stopped seeing the two sites this task is "
        f"about, so an empty pass would mean nothing")
    missing = [(path, lineno, kw) for path, lineno, kw in calls
               if "in_conversation" not in kw]
    assert missing == [], (
        f"these production `.initiate(` callers pass no `in_conversation`, so "
        f"an act they start animates the head during his reply: {missing}. "
        f"All callers seen: {calls}")


def test_THE_FUNNEL_IS_ONE_PLACE_AND_THE_WALK_SAYS_WHERE():
    """The two call sites are `perform` and `l4`, and the record says so.

    If a third ever appears, this test names it rather than letting the walk
    above pass quietly on a caller nobody reviewed.
    """
    files = sorted({path for path, _lineno, _kw in _initiate_calls()})
    assert files == ["brain/src/brain/social/l4.py",
                     "brain/src/brain/social/perform.py"], files


# ------------------------------------------- the active/idle pair, end to end


def _run(coro):
    return asyncio.run(coro)


@pytest.mark.parametrize("runs_in_flight,expect_facing_key", [(1, True), (0, False)])
def test_THE_TICK_READS_IT_AND_PERFORM_SENDS_IT(store, tmp_path,
                                                runs_in_flight, expect_facing_key):
    """**THE WHOLE CHAIN, NO DOUBLE ANYWHERE**: a writer-built scene, the real
    `MomentTask.tick`, the real `_perform`, the real `perform`, the real
    `Answerer`, the real hub -- and the frame read off the robot client's queue.

    ARM 1 (`runs_in_flight=1`, state `to_robot`): the frame carries
    `facing: False`. ARM 2 (idle): the key is ABSENT, which is today's full
    behaviour on both sides of the wire by the `anchor_samples` convention, and
    is the arm that stops this from becoming a second blanket flattening.

    The two arms differ only in the conversation row, so the reading under test
    is the only moving part -- and `conversation_block` DERIVES the state, so
    neither arm types the word the code branches on.
    """
    rig = Rig(store, tmp_path, gaze_policy_env="1", social_moment_env="1")
    _scene(rig, runs_in_flight=runs_in_flight)
    _tick(rig)
    assert rig.task._in_conversation is (runs_in_flight > 0), (
        f"the tick stashed {rig.task._in_conversation!r} from a scene whose "
        f"state is "
        f"{rig.task._scene()['conversation']['state']!r}")

    before = len(_emotion_frames(rig))
    out = _run(rig.task._perform(_decision(rung=rows.RUNG_COMPOSED)))
    assert out.get("performed") is True, out
    frames = _emotion_frames(rig)
    assert len(frames) == before + 1, (
        f"the act emitted {len(frames) - before} emotion frames; the chain is "
        f"broken somewhere between `_perform` and the hub")
    frame = frames[-1]
    assert frame["tag"] == "curious", frame
    if expect_facing_key:
        assert frame.get("facing") is False, (
            f"the act during a conversation sent {frame!r} -- without "
            f"`facing: false` the body applies the full 49 deg curious sway "
            f"while the robot is answering him, which is the lurch")
    else:
        assert "facing" not in frame, (
            f"the act at IDLE sent facing={frame.get('facing')!r}; absent means "
            f"today's full behaviour and flattening an idle animation is the "
            f"regression 0.8.10 was reverted to avoid")


def test_THE_INSTEAD_ROUTE_FORWARDS_IT_TOO(store):
    """Rungs 4 and 5 reach `bid.initiate` through `l4.words`, so the reading has
    to survive two more hops. Driven through `l4.words` itself with the suite's
    own engine shape, because `perform` would need the speech knob and a Tier A
    call to get here and the hop under test is the last one.
    """
    recorded: list[bool] = []

    class _Answerer:
        """`bid.Answerer.initiate`'s signature, recording the one keyword."""

        def initiate(self, *, rung, who, why, valence=0.0, beeps=True,
                     speaking=False, in_conversation=False,
                     want="", subject_chars=0, origin="", agenda_id="",
                 cause=None, opening=None, bid_key=None):
            recorded.append(bool(in_conversation))
            return {"event": rows.ACT, "rung": rung, "who": who}

    class _Engine:
        """Answers INSTEAD: 2, which is the route that acts."""

        def __init__(self) -> None:
            self.run_id = "r-164"

        async def submit(self, turn):
            from brain.turn.states import Admission

            for state in ("PENDING", "FINAL"):
                store.append("runs", {"run_id": self.run_id,
                                      "session_id": SESSION, "state": state},
                             writer="brain.turn.engine")
            store.append("turns", {"session_id": SESSION, "turn_seq": 2,
                                   "role": "assistant", "text": "INSTEAD: 2",
                                   "run_id": self.run_id},
                         writer="brain.turn.engine")
            return self.run_id, Admission.RUN_NOW

    #: `tts_ok` is the suite's own shape (`test_social_l4.words_kwargs`): with
    #: it absent the route refuses `tts_down` before reaching `initiate`, which
    #: is the 799-consecutive-refusals story and not this hop.
    out = _run(l4.words(_Engine(), store, enabled=True, rest_factor=1.0,
                        tts_ok=lambda: True,
                        answerer=_Answerer(), session_id=SESSION,
                        who="id:Ryan", why="agenda", in_conversation=True,
                        now=1_791_000_000.0))
    assert out["reason"] == "instead" and out["rung"] == rows.RUNG_COMPOSED, out
    assert recorded == [True], (
        f"the INSTEAD route's act recorded in_conversation={recorded}; "
        f"`l4.words` is dropping the reading between `perform` and `initiate`")


def test_PERFORM_PASSES_IT_AT_THE_RUNG_0_TO_3_SITE_WITHOUT_A_TICK(store, tmp_path):
    """`perform` alone, so a failure here is the funnel and not the tick.

    The pair above is the end-to-end claim; this is the narrower arm that says
    WHICH hop broke when it fails, which is the whole reason to have both.
    """
    rig = Rig(store, tmp_path, gaze_policy_env="1", social_moment_env="1")
    out = _run(perform_mod.perform(
        _decision(rung=rows.RUNG_COMPOSED), store=store,
        answerer=rig.answerer, session_id=SESSION,
        in_conversation=True, now=rig.clock()))
    assert out.get("performed") is True, out
    frames = _emotion_frames(rig)
    assert frames and frames[-1].get("facing") is False, frames[-1:]
