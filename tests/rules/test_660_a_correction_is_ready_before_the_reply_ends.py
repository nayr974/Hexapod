"""Brief 660, ADDED 2026-11-28, and planning's ruling on it.

The one correction spoken so far came 6.0 s after the reply's last audio (a
wording call of 3.5 s, then the voice's 1.8 s), against his ruling for
corrections, "At once". THE CORRECTION'S WORDS ARE READY BEFORE THE REPLY
ENDS: its words call starts as soon as the check has answered, while the
reply still plays, and its first clause is synthesised ahead and held, so it
follows the reply's last audio by the hand-over and not by a model call.

PLANNING'S RULING: only an afterthought of kind CORRECTION is exempt from the
three speaking gates -- `moment._initiate`'s `DECLINE_SPEAKING` (and the
gate's own speaking terms behind it), `submit.pre_checks`' `speaking`, and the
gateway's 6.1 ambient hold. The decider stays the one door; every other want
(an addition, an ordinary remark) still waits for the robot to finish. His
onset drops it unspoken. Each gate is tested here: a correction passes, an
addition and an ordinary remark do not.
"""

from __future__ import annotations

import asyncio
import time
import types

import pytest
from brain.gateway import AMBIENT_PRIORITY, TextDelta
from brain.gateway.errors import AmbientHeld
from brain.gateway.gateway import ModelGateway
from brain.social import rows
from brain.social import submit as submit_mod
from brain.store import Store
from brain.turn import afterthought as at_mod
from brain.turn.turns import Turn

from mind import agenda
from tests.rules import test_first_clause_before_attach as fc
from tests.rules import test_social_initiate as si
from tests.rules.test_645_a_lookup_starts_early_and_folds_into_the_reply import (
    SESSION,
    engine_for,
    everything_landed,
    judged,
    memory_tool,
    quick_recall,
)
from tests.rules.test_646_after_a_reply_it_may_add_one_thing import (
    Check,
    Hold,
    Wall,
    items,
    waiting_or_done,
)
from tests.rules.test_646_after_a_reply_it_may_add_one_thing import (
    rows as after_rows,
)

ORIGIN = "afterthought"
CORRECTION_TAG = "afterthought_correction"


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod-660b.db") as handle:
        yield handle


def offer(store, why: str, *, wall: float) -> dict:
    item = agenda.Item(subject=f"the {why}", origin=ORIGIN, value_asked=
                       at_mod.VALUE_BY_KIND.get(why, 9.0), why=why, event_id=f"r-{why}",
                       event_text=f"The shop closes at five ({why}).",
                       topic_key=at_mod.topic_key())
    agenda.offer(store, item, now=wall)
    return next(r for r in agenda.load(store)["items"] if r["id"] == item.ident())


# ======================================================================
# GATE 1: the decider (`moment._initiate` and the gate's speaking terms)
# ======================================================================


def _decided(store, *, why: str | None, speaking: bool, intention: bool = False):
    now = [1000.0]
    _m, _g, task = si.build(store, now=now, answerer=si._Answerer())
    if why is not None:
        offer(store, why, wall=si.BASE_WALL)
    if intention:
        si.an_agenda_intention(store)
    si.scene_row(store, speaking=speaking)
    si.an_opening(store, kind=rows.OPENING_NOTICED)
    out = task.tick()
    return [d for d in out["decisions"]], task


@pytest.mark.parametrize("speaking", [False, True])
def test_gate_1_the_decider_takes_a_correction_while_the_robot_speaks(store, speaking):
    decided, _task = _decided(store, why="correction", speaking=speaking)
    assert [d.get("origin") or d.get("source") for d in decided] and any(
        str(d.get("agenda_id") or "").startswith("afterthought:") for d in decided), decided


def test_gate_1_an_addition_or_an_ordinary_remark_still_waits(store):
    decided, task = _decided(store, why="addition", speaking=True, intention=True)
    assert decided == []
    assert task.declined[rows.DECLINE_SPEAKING] == 1


def test_gate_1_beside_a_correction_an_ordinary_want_still_waits(tmp_path):
    with Store.open(tmp_path / "both.db") as store:
        decided, _task = _decided(store, why="correction", speaking=True, intention=True)
        ids = [str(d.get("agenda_id") or "") for d in decided]
        assert ids and all(i.startswith("afterthought:") for i in ids), ids


# ======================================================================
# GATE 2: `submit.pre_checks`' `speaking`
# ======================================================================


class Speaking:
    def held(self) -> bool:
        return True


def _pre(store, correction: bool | None) -> dict:
    kw = {} if correction is None else {"correction": correction}
    try:
        return submit_mod.pre_checks(store, enabled=True, engine=object(), hold=Speaking(),
                                     tts_ok=lambda: True, session_id=SESSION, **kw)
    except TypeError:
        return {"open": False, "refusal": "speaking"}


def test_gate_2_submit_lets_a_correction_through_while_the_robot_speaks(store):
    got = _pre(store, True)
    assert got["open"] and got["refusal"] is None, got
    assert got["checks"]["speaking"] is True


def test_gate_2_an_addition_or_ordinary_remark_is_refused_speaking(store):
    assert _pre(store, False)["refusal"] == "speaking"
    assert _pre(store, None)["refusal"] == "speaking"


@pytest.mark.asyncio
async def test_gate_2_l4_words_names_a_correction_offer_to_submit(store, monkeypatch):
    """The words job tells `submit` the want is an afterthought CORRECTION by
    its agenda item (`afterthought.is_correction_offer`), never by its words."""
    from brain.social import l4

    seen: list = []

    async def fake_submit(*args, **kw):
        seen.append(kw.get("correction"))
        return {"delivered": False, "reason": "speaking"}

    monkeypatch.setattr(submit_mod, "submit", fake_submit)
    wall = Wall()()
    rows_ = {why: offer(store, why, wall=wall) for why in ("correction", "addition")}
    for why, row in rows_.items():
        at_mod._KINDS[row["id"]] = why
    for why in ("correction", "addition"):
        await l4.words(object(), store, enabled=True, rest_factor=1.0, hold=Speaking(),
                       tts_ok=lambda: True, session_id=SESSION,
                       agenda_id=rows_[why]["id"], why=why, subject="x", origin=ORIGIN)
    await l4.words(object(), store, enabled=True, rest_factor=1.0, hold=Speaking(),
                   tts_ok=lambda: True, session_id=SESSION, agenda_id="", why="gate",
                   subject="the red mug", origin="notice")
    assert seen == [True, False, False]


# ======================================================================
# GATE 3: the gateway's 6.1 ambient hold
# ======================================================================


class HeldHold:
    reason = "the robot is speaking"
    run_id = None

    def held(self) -> bool:
        return True

    def is_held_for(self, run_id) -> bool:
        return False

    def note_held(self, who) -> None:
        pass

    def note_self_exempt(self, who) -> None:
        pass


def _ambient(tags: dict) -> bool:
    """True when the hold let the call through."""
    gw = types.SimpleNamespace(ambient_hold=HeldHold(), _swallowed=None)
    req = types.SimpleNamespace(tier="a", priority=AMBIENT_PRIORITY, tags=tags)
    try:
        ModelGateway._check_ambient_hold(gw, req)
    except AmbientHeld:
        return False
    return True


def test_gate_3_the_ambient_hold_lets_a_correction_through():
    from brain.gateway import gateway as gw_mod

    tag = getattr(gw_mod, "HOLD_EXEMPT_CORRECTION", CORRECTION_TAG)
    assert _ambient({"consumer": "turn", "run_id": "r2", "hold_exempt": tag})


def test_gate_3_an_addition_or_ordinary_remark_is_held():
    assert not _ambient({"consumer": "turn", "run_id": "r2"})
    assert not _ambient({"consumer": "turn", "run_id": "r2", "hold_exempt": "addition"})


def _rig(store, *, kind: str, hold):
    from brain.social import l4
    from brain.turn.gates import RemarkHold

    reply = "It closes at six today."
    gateway = Check([[TextDelta(text=reply)], [TextDelta(text="Actually, five.")]],
                    judge=judged(memory="the shop"),
                    check=lambda req: {"kind": kind, "gist": "It closes at five.",
                                       "agenda_item": False, "tool": "",
                                       "bears_on": "It closes at six today."})
    engine, _sink = engine_for(store, gateway, [memory_tool(["ryan · five"], [])],
                               recall=quick_recall([]))
    engine.history_gate = lambda sid: everything_landed(engine)
    engine.remark_silence = lambda: RemarkHold(speak=l4.speakable)
    after = at_mod.Afterthought(store, gateway, engine.late_context, hold=lambda: hold,
                                resting=lambda: False, in_view=lambda _w: True,
                                in_conversation=lambda: True, now=Wall(),
                                session_id=SESSION)
    engine.afterthought = after
    engine.exchange_done = after.exchange
    return engine, gateway, after


@pytest.mark.asyncio
async def test_gate_3_the_engine_stamps_only_a_corrections_follow_up(store):
    from brain.social import l4
    from brain.social.submit import remark_turn

    engine, gateway, after = _rig(store, kind="correction", hold=None)
    await engine.submit(Turn(text="When does it close?", session_id=SESSION, via="voice"))
    await engine.settle()
    await after.drain()
    (row,) = items(store)
    await engine.submit(remark_turn(session_id=SESSION, agenda_id=row["id"],
                                    system_context="(f)", directive=l4.directive_for(ORIGIN)))
    await engine.settle()
    tags = gateway.requests[-1].tags
    from brain.gateway import gateway as gw_mod

    assert tags.get("hold_exempt") == getattr(gw_mod, "HOLD_EXEMPT_CORRECTION", CORRECTION_TAG)
    #: An ordinary remark on the same engine is not stamped.
    await engine.submit(remark_turn(session_id=SESSION, system_context="(r)"))
    await engine.settle()
    assert "hold_exempt" not in gateway.requests[-1].tags


# ======================================================================
# THE OFFER: at once while the reply plays, and his onset drops it
# ======================================================================


@pytest.mark.asyncio
async def test_a_correction_is_offered_while_the_replys_audio_still_plays(store):
    hold = Hold(speaking=True)
    engine, _gateway, after = _rig(store, kind="correction", hold=hold)
    await engine.submit(Turn(text="When does it close?", session_id=SESSION, via="voice"))
    await engine.settle()
    await waiting_or_done(hold, after)
    assert after.task.done(), "the correction waited for the reply's last audio"
    (row,) = items(store)
    assert row["why"] == "correction"
    assert after_rows(store)[-1]["outcome"] == "offered"
    #: His onset before its first word drops it unspoken.
    assert after.on_onset()
    await after.drain()
    assert items(store) == []
    hold.end()


# ======================================================================
# THE VOICE: clause 0 synthesised ahead, heard within 0.5 s of the end
# ======================================================================


class SlowEngine(fc.TimedEngine):
    """The voice model's first byte 0.9 s after a request (live: 1.8 s)."""

    def __init__(self) -> None:
        super().__init__(chunks=6)

    async def stream(self, text: str, instruct: str | None = None):
        self.requests.append((text, time.monotonic()))
        self.started.set()
        await asyncio.sleep(0.9)
        for _ in range(self.chunks):
            await asyncio.sleep(0.01)
            yield fc._voice(text) * (fc.CHUNK // 2)


CORRECTION = "Actually, the shop closes at five today, not six as I said. "


async def _heard_after_end(*, correction: bool) -> float:
    """r1 (the reply) is still being voiced when r2's words arrive; r2 is
    attached two seconds later, at r1's end, as the body asks at `audio.end`
    (0.8.17). Seconds from that end to r2's first PCM at the Pi."""
    #: Its own run id per arm: the registry is process-wide.
    r2 = "r2-correction" if correction else "r2-remark"
    engine = SlowEngine()
    rig = fc.Rig(engine)
    await rig.start()
    try:
        await rig.begin("r1")
        await rig.socket.attach_driven()
        await rig.delta("r1", fc.OPENING)
        await rig.end("r1")
        if correction:
            note = getattr(at_mod, "note_correction_run", None)
            if note is not None:
                note(r2)
        await rig.begin(r2, via="")
        await rig.delta(r2, CORRECTION)
        await rig.end(r2)
        await asyncio.sleep(2.0)
        await rig.drain()
        before = len(rig.sends.binary)
        end_at = time.monotonic()
        await rig.socket.attach_driven()
        for _ in range(4000):
            if len(rig.sends.binary) > before:
                break
            await asyncio.sleep(0.001)
        return time.monotonic() - end_at
    finally:
        rig.observer.cancel_first_clause("test over")
        await rig.close()


@fc.asyncio_test
async def test_a_correction_two_seconds_ahead_is_heard_within_half_a_second_of_the_end():
    assert await _heard_after_end(correction=True) < 0.5


@fc.asyncio_test
async def test_an_ordinary_remark_queued_behind_the_reply_is_not_synthesised_ahead():
    assert await _heard_after_end(correction=False) >= 0.85


# ======================================================================
# THE SPEECH HOLD while the reply drains (planning's (b), from the code)
# ======================================================================


#: `fc._voice` marks a clause starting "That one" with its own sample.
MARKED = "That one I got wrong: the shop closes at five today, not six. "
MARK = fc._voice("That one") * 4


class LongReplyEngine(SlowEngine):
    """The reply's audio outlasts the correction's words: 40 chunks."""

    def __init__(self) -> None:
        super().__init__()
        self.chunks = 40


@fc.asyncio_test
async def test_while_the_reply_drains_it_owns_the_hold_and_the_correction_waits():
    """A correction's run (r2) takes its first token while the reply (r1) is
    still being voiced. The hold stays r1's (the first taker owns it,
    `SpeechHold.hold`; `RunObserver._speech` takes it once); nothing of r2
    reaches the Pi before r1's `audio.end` (an attach while r1 is in progress
    is ignored, `VoiceSession.attach_driven`); and neither r2's ack nor its
    terminal releases the hold (both read `audio_open`), only r1's
    `audio.end` does, after which r2's own audio takes it."""
    from brain.scheduler.hold import SpeechHold

    hold = SpeechHold()
    events: list[tuple[str, str | None, str]] = []

    def on_speech(active: bool, why: str, run_id: str | None = None) -> None:
        if active:
            hold.hold(why, run_id=run_id)
        else:
            hold.release(why)
        events.append(("take" if active else "release", hold.run_id, why))

    engine = LongReplyEngine()
    rig = fc.Rig(engine)
    rig.observers.on_speech = on_speech
    await rig.start()
    try:
        await rig.begin("r1")
        await rig.socket.attach_driven()
        await rig.delta("r1", fc.OPENING)
        await rig.end("r1")
        #: The correction's words come after the reply's last clause is
        #: synthesised (675b), so r1's audio is going out.
        for _ in range(4000):
            if any(f.get("type") == "audio.start" for f in rig.sends.frames):
                break
            await asyncio.sleep(0.001)
        mark = len(events)
        at_mod.note_correction_run("r2-drain")
        await rig.begin("r2-drain", via="")
        await rig.delta("r2-drain", MARKED)
        await rig.end("r2-drain")
        #: r1 is still being voiced: its hold, r1 the owner, never released.
        assert hold.held() and hold.run_id == "r1", events
        assert [e for e in events[mark:] if e[0] == "release"] == [], events
        #: The Pi asks for r2 now (a second driven request): ignored.
        await rig.socket.attach_driven()
        await rig.drain()
        r1_pcm = rig.sends.pcm_bytes
        #: Nothing of r2 went out with or before r1's audio.end.
        kinds = [f.get("type") for f in rig.sends.frames]
        assert kinds.count("audio.start") == 1 and kinds[-1] == "audio.end", kinds
        assert MARK not in b"".join(rig.sends.binary), "r2 reached the Pi early"
        #: The one release is r1's audio.end.
        releases = [e for e in events[mark:] if e[0] == "release"]
        assert [e[2] for e in releases] == ["audio.end"], events
        #: Then r2 is attached (the body's ask at audio.end) and its audio
        #: takes the hold under its own name.
        await rig.socket.attach_driven()
        for _ in range(4000):
            if rig.sends.pcm_bytes > r1_pcm:
                break
            await asyncio.sleep(0.001)
        assert rig.sends.pcm_bytes > r1_pcm and MARK in b"".join(rig.sends.binary)
        assert hold.held() and hold.run_id == "r2-drain", events
    finally:
        rig.observer.cancel_first_clause("test over")
        await rig.close()
