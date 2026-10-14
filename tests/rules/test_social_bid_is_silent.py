"""TASK 169 steps 2 and 3: the robot's own social bid makes no thinking noise.

RYAN, 2026-10-14: "When the robot gets a social bid, it makes 'thinking noises'
for a relatively long period, like 10-15s. If unavoidable, I'd rather the robot
not make the thinking beeps on a internal social bid". A RULING, held whatever
the latency turns out to be -- step 1 measures the wait and this does not wait
for it.

**WHY THE SEAM IS THE `user_message` FRAME AND NOT THE ACK.** `_arm` runs on
`user_message_ack`, which carries `run_id` and nothing that classifies the turn.
`frames.user_message` is the only frame carrying `trigger` (contract 4.2) and
`turn/engine.py` emits it synchronously on the same broadcast immediately after
the ack, so the armed window is zero-length in production against a 1.0 s delay.
Two tests below pin that ordering structurally, because the whole design rests on
it: `test_THE_ACK_CARRIES_NO_TRIGGER...` reads the ack writer's own output, and
`test_THE_TRIGGER_FRAME_FOLLOWS_THE_ACK...` reads the engine's statement order.

**WHY ONE TRIGGER AND NOT THE COMPLEMENT OF `person_triggers()`.** That set is
voice+web, so its complement is every robot-initiated turn: the arrival greeting,
the name-ask, the inner voice and its two delivery kinds. Ryan ruled on the
SOCIAL BID. Three tests here keep their filler on purpose, and they are the arms
that go red if somebody later "simplifies" this to `not _person_spoke(frame)` --
which reads like the same thing and silences five sounds nobody discussed.

**STEP 3 NEEDED NO CODE, AND THAT IS A FINDING RATHER THAN A SHORTCUT.** A bid
that stays silent holds the sentinel at `seq == 0` (`engine.py:_terminal_for`,
"a run that emitted anything can never end SILENT"), so it terminates SILENT with
zero deltas, the first-word chirp never fires, and the `run_state` arm drops the
promise as `ack_dropped_unspoken`. Task 143 item 5 already covers it. The arms
below ASSERT that rather than rebuild it, and one of them drives the whole frame
sequence a silent bid really produces and asserts the sink is EMPTY.
"""

from __future__ import annotations

import ast
import asyncio
import pathlib

import pytest
from brain.body import frames
from brain.body import sfx as brain_sfx
from brain.turn.states import SOCIAL_TRIGGER

from .test_body_sfx import RUN_1, RUN_2, Sink, person_ack, robot_ack

REPO = pathlib.Path(__file__).resolve().parents[2]
SFX_SRC = REPO / "brain" / "src" / "brain" / "body" / "sfx.py"
ENGINE_SRC = REPO / "brain" / "src" / "brain" / "turn" / "engine.py"


def social_ack(tap, run_id, *, session: str = "reachy") -> None:
    """The two frames a SOCIAL BID really produces, built by the real writer.

    `robot_ack` with the one trigger, so the fixture cannot invent a spelling
    the reader also invented -- the fixture rule. `submit.remark_turn` builds
    `via=None, trigger=SOCIAL_TRIGGER`, and a test below drives that builder
    directly to prove this fixture matches it.
    """
    robot_ack(tap, run_id, client_msg_id="social:1", session=session,
              trigger=SOCIAL_TRIGGER, text="(nothing was said to you ...)")


# --------------------------------------------------------------- the ruling


@pytest.mark.asyncio
async def test_A_SOCIAL_BID_MAKES_NO_THINKING_NOISE() -> None:
    """Ryan's ruling, driven end to end through the tap.

    The delay is shortened and nothing else; the frames are the production
    writer's. RED on the pre-fix tap, which is what `bench/152/reverse_apply.py`
    arm `social_filler` proves by reverse-applying the source.
    """
    sink = Sink()
    tap = brain_sfx.sfx_tap(sink, delay_s=0.02)
    try:
        social_ack(tap, RUN_1)
        await asyncio.sleep(0.10)
        assert sink.filler() == [], "the robot made thinking noises on its own bid"
        snap = tap.snapshot()
        assert snap["social_silent"] == 1
        assert snap["filler_sent"] == 0
    finally:
        tap.close()


@pytest.mark.asyncio
async def test_HIS_VOICE_TURN_STILL_MAKES_ONE() -> None:
    """The control, and the half that makes the arm above mean anything.

    A tap that armed nothing at all would pass the test above. Ryan has had this
    sound since 2026-09-15 and the ruling does not touch it.
    """
    sink = Sink()
    tap = brain_sfx.sfx_tap(sink, delay_s=0.02)
    try:
        person_ack(tap, RUN_1)
        await asyncio.sleep(0.10)
        assert len(sink.filler()) == 1, "his own turn lost its thinking noise"
        assert sink.filler()[0]["bank"] == brain_sfx.THINKING_BANK
        assert tap.snapshot()["social_silent"] == 0
    finally:
        tap.close()


# ------------------------------------------- the scope, in three red arms


@pytest.mark.parametrize("trigger", ["presence", "inner_voice",
                                     "iv_proposal", "iv_proposal_deliver",
                                     "ritual"])
@pytest.mark.asyncio
async def test_EVERY_OTHER_ROBOT_TURN_KEEPS_ITS_FILLER(trigger: str) -> None:
    """**THE ARM THAT CATCHES A WIDENED LIST.**

    Each of these is robot-initiated, so `_person_spoke` is False for all of
    them and a suppression written as `not _person_spoke(frame)` would pass
    every test above and silence all five. Ryan ruled on the social bid alone.
    The arrival greeting is the one with a person standing in front of it.
    """
    assert trigger != SOCIAL_TRIGGER, "this arm must not include the subject"
    sink = Sink()
    tap = brain_sfx.sfx_tap(sink, delay_s=0.02)
    try:
        robot_ack(tap, RUN_1, trigger=trigger)
        await asyncio.sleep(0.10)
        assert len(sink.filler()) == 1, (
            f"the {trigger} turn lost its filler -- the suppression is matching "
            f"more than SOCIAL_TRIGGER")
        assert tap.snapshot()["social_silent"] == 0
    finally:
        tap.close()


def test_THE_SUPPRESSION_READS_THE_ONE_SPELLING_OF_THE_TRIGGER() -> None:
    """`SOCIAL_TRIGGER`, not a fourth `"proactive"` literal.

    `turn/states.py:90` owns the string and `social/submit.py` imports it for
    exactly this reason ("so there is ONE spelling"). Asserted on the AST's
    non-docstring string constants, never a grep: a grep's denominator includes
    the prose that explains the rule, which is how a dead address once sat
    inside the comment saying there is none.
    """
    tree = ast.parse(SFX_SRC.read_text("utf-8"))
    docstrings = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef,
                             ast.AsyncFunctionDef)):
            doc = ast.get_docstring(node, clean=False)
            if doc is not None:
                docstrings.add(doc)
    literals = [
        n.value for n in ast.walk(tree)
        if isinstance(n, ast.Constant) and isinstance(n.value, str)
        and n.value not in docstrings
    ]
    assert SOCIAL_TRIGGER == "proactive", "the constant moved; re-read this test"
    assert SOCIAL_TRIGGER not in literals, (
        f"{SFX_SRC.name} spells {SOCIAL_TRIGGER!r} itself instead of importing "
        f"SOCIAL_TRIGGER")
    #: And the import exists, so the test above cannot pass by the module
    #: simply not making the comparison at all.
    assert "SOCIAL_TRIGGER" in SFX_SRC.read_text("utf-8")


# ------------------------------------------------- why the seam is where it is


def test_THE_ACK_CARRIES_NO_TRIGGER_WHICH_IS_WHY_THE_SEAM_IS_THE_NEXT_FRAME() -> None:
    """Read off the ack writer's own output, not off a comment about it.

    If the ack ever starts carrying `trigger`, this goes red and the seam can
    move back to `_arm`, which is the simpler design -- so this test is the
    trigger for that improvement rather than an obstacle to it.
    """
    ack = frames.user_message_ack("m1", RUN_1)
    keys = sorted(ack)
    assert "trigger" not in keys, (
        f"the ack now carries a trigger ({keys}) -- the suppression can move to "
        f"_arm and this file's design note is out of date")
    assert "via" not in keys
    assert "run_id" in keys, keys


def test_THE_TRIGGER_FRAME_FOLLOWS_THE_ACK_WITH_NOTHING_AWAITED_BETWEEN() -> None:
    """The ordering the zero-length armed window depends on, read from the AST.

    The filler is armed at the ack and dropped at the next frame, so if anything
    could AWAIT between the two emissions the loop could run, the 1.0 s timer
    could fire, and the robot would beep on a bid. Today they are adjacent
    statements in one function. A grep could not see adjacency and a comment
    could not be trusted to stay true.
    """
    tree = ast.parse(ENGINE_SRC.read_text("utf-8"))

    def calls(node: ast.AST, name: str) -> bool:
        return any(
            isinstance(c, ast.Call) and isinstance(c.func, ast.Attribute)
            and c.func.attr == name
            for c in ast.walk(node)
        )

    found = []
    for parent in ast.walk(tree):
        body = getattr(parent, "body", None)
        if not isinstance(body, list):
            continue
        for i, stmt in enumerate(body):
            if not calls(stmt, "user_message_ack"):
                continue
            rest = body[i + 1:]
            if not rest:
                continue
            nxt = rest[0]
            if calls(nxt, "user_message"):
                assert not any(isinstance(n, ast.Await) for n in ast.walk(nxt.test)
                               if isinstance(nxt, ast.If)), (
                    "the trigger frame is now guarded by an awaited condition")
                found.append(nxt)
    assert found, (
        "no site emits `user_message` as the statement immediately after "
        "`user_message_ack` -- the suppression's zero-length window is gone and "
        "a social bid can beep before its trigger frame arrives")


def test_THE_SOCIAL_TURN_CARRIES_TEXT_SO_ITS_TRIGGER_FRAME_IS_EMITTED() -> None:
    """The `if run.turn.text:` guard the trigger frame sits behind.

    **THE ONE FAIL-OPEN IN THIS DESIGN, PINNED.** The engine emits
    `user_message` only for a turn with text; a social bid's text is the
    DIRECTIVE, so it is non-empty by construction. A future change that moved
    the directive into `system_context` and left `text` empty would emit no
    trigger frame, the suppression would never run, and the beeps would come
    back silently on the one population this task exists for.

    Driven through the PRODUCTION builder, never a constructed Turn.
    """
    from brain.social import submit as submit_mod

    turn = submit_mod.remark_turn()
    assert turn.trigger == SOCIAL_TRIGGER, turn.trigger
    assert turn.via is None, "a social bid must not look like a person's channel"
    assert turn.text and turn.text.strip(), (
        "the social turn has no text, so `engine.py`'s `if run.turn.text:` "
        "emits no `user_message` frame, so the filler is never suppressed")
    assert turn.text == submit_mod.DIRECTIVE


# --------------------------------------------------- step 3: a silent bid


@pytest.mark.asyncio
async def test_A_BID_THAT_STAYS_SILENT_MAKES_NO_SOUND_AT_ALL() -> None:
    """STEP 3, and the whole frame sequence a silent bid produces.

    The directive's last clause invites silence ("If it no longer seems worth
    saying, stay silent"), and such a run reaches its terminal with ZERO deltas
    by construction, so there is no first word to chirp at. The assertion is on
    the SINK being empty rather than on the filler alone: a chirp is also a
    sound, and "no sound at all" is what Ryan asked for.
    """
    sink = Sink()
    tap = brain_sfx.sfx_tap(sink, delay_s=0.02)
    try:
        social_ack(tap, RUN_1)
        await asyncio.sleep(0.10)
        tap("reachy", {"type": "run_state", "run_id": RUN_1, "state": "SILENT",
                       "reason": "structural-silence"})
        assert sink.sfx() == [], (
            f"a silent bid made {len(sink.sfx())} sound(s): "
            f"{[f.get('bank') for f in sink.sfx()]}")
        snap = tap.snapshot()
        assert snap["social_silent"] == 1
        assert snap["ack_dropped_unspoken"] == 1, (
            "the promise was not dropped -- 143 item 5's arm is not covering "
            "the social path")
        assert snap["ack_sent"] == 0
    finally:
        tap.close()


@pytest.mark.asyncio
async def test_A_BID_THAT_SPEAKS_STILL_CHIRPS_AT_ITS_FIRST_WORD() -> None:
    """143 item 5 is UNCHANGED by this task: the promise of speech stays.

    The ruling was about the thinking loop, not the chirp. A bid that does speak
    still gets its tone immediately before the words -- so this arm is the one
    that fails if the suppression is implemented by dropping the promise too.
    """
    sink = Sink()
    tap = brain_sfx.sfx_tap(sink, delay_s=0.02)
    try:
        social_ack(tap, RUN_1)
        await asyncio.sleep(0.10)
        assert sink.filler() == [], "the filler played before the first word"
        tap("reachy", {"type": "assistant_delta", "run_id": RUN_1, "seq": 0,
                       "text": "I've been meaning to say"})
        chirps = sink.sfx(brain_sfx.ACK_BANK)
        assert len(chirps) == 1, "the bid's promise-of-speech chirp was lost"
        snap = tap.snapshot()
        assert snap["ack_at_first_word"] == 1
        assert snap["social_silent"] == 1
        assert snap["filler_sent"] == 0
    finally:
        tap.close()


# ------------------------------------------------------- the counter's meaning


@pytest.mark.asyncio
async def test_THE_SUPPRESSION_IS_NOT_COUNTED_AS_A_CANCEL_BEFORE_SOUND() -> None:
    """Two silences, told apart, because one name for both hides the reading.

    `cancelled_before_sound` means "the reply beat the delay", which is the
    design working. `social_silent` means "there was no wait to fill". A window
    that pooled them could not say whether the robot is fast or quiet.
    """
    sink = Sink()
    tap = brain_sfx.sfx_tap(sink, delay_s=0.5)
    try:
        social_ack(tap, RUN_1)
        snap = tap.snapshot()
        assert snap["social_silent"] == 1
        assert snap["cancelled_before_sound"] == 0, (
            "the social suppression is being counted as a fast reply")

        person_ack(tap, RUN_2)
        tap("reachy", {"type": "assistant_delta", "run_id": RUN_2, "seq": 0,
                       "text": "Yes."})
        snap = tap.snapshot()
        assert snap["cancelled_before_sound"] == 1, "the fast reply stopped counting"
        assert snap["social_silent"] == 1, "the fast reply moved the social counter"
    finally:
        tap.close()


def test_SOCIAL_SILENT_IS_ON_THE_HEALTH_SURFACE() -> None:
    """Readable from `/health`, or the suppression cannot be verified live.

    Nested inside the `sfx` block, so `row_keys.HEALTH_WRITES` -- which is
    asserted EQUAL to the TOP-LEVEL keys of `health()` -- needs no change. A
    zero here with social bids in the window means the suppression is not
    reaching them, which is the fail-open this counter exists to make visible.
    """
    sink = Sink()
    tap = brain_sfx.sfx_tap(sink, delay_s=0.02)
    try:
        assert tap.snapshot()["social_silent"] == 0
    finally:
        tap.close()


@pytest.mark.asyncio
async def test_A_SOCIAL_FRAME_FOR_ANOTHER_RUN_LEAVES_THIS_WAIT_ALONE() -> None:
    """The different-run guard, which `_end` has for the same reason.

    The brain can be streaming a previous run while a new one is being waited
    for, so dropping the wrong wait is a filler that plays under the reply it
    was meant to precede.
    """
    sink = Sink()
    tap = brain_sfx.sfx_tap(sink, delay_s=0.06)
    try:
        person_ack(tap, RUN_1)
        tap("reachy", frames.user_message(
            run_id=RUN_2, text="(a bid for a different run)", speaker=None,
            label=None, seq=1, via=None, trigger=SOCIAL_TRIGGER,
            client_msg_id="social:other"))
        await asyncio.sleep(0.14)
        assert len(sink.filler()) == 1, (
            "a social frame for another run cancelled this run's wait")
        assert tap.snapshot()["social_silent"] == 0
    finally:
        tap.close()


@pytest.mark.asyncio
async def test_AN_UNREADABLE_FRAME_LEAVES_THE_FILLER_ARMED() -> None:
    """The fail-open direction, chosen with its eyes open and asserted.

    The alternative silences the filler on any frame that cannot be parsed,
    including Ryan's own turns, and a sound he has lived with since 2026-09-15
    is not removed by a parse failure. So an unreadable frame is NOT a social
    bid and the wait stands.
    """
    #: Hostile on `trigger` ONLY. My first version raised on every `get`,
    #: including `frame.get("type")` at the top of `_observe`, which the module
    #: has never claimed to survive -- so the test failed for a reason the
    #: docstring does not promise and would have been "fixed" by widening a
    #: real except. The guarantee being tested is `_is_social_bid`'s own, so the
    #: fixture breaks exactly the field that predicate reads.
    class Hostile(dict):
        def get(self, key, default=None):  # noqa: ANN001, ANN201
            if key == "trigger":
                raise RuntimeError("this field cannot be read")
            return super().get(key, default)

    sink = Sink()
    tap = brain_sfx.sfx_tap(sink, delay_s=0.02)
    try:
        person_ack(tap, RUN_1)
        tap("reachy", Hostile({"type": "user_message", "run_id": RUN_1}))
        await asyncio.sleep(0.10)
        assert len(sink.filler()) == 1, "an unreadable frame silenced his filler"
        assert tap.snapshot()["social_silent"] == 0
    finally:
        tap.close()
