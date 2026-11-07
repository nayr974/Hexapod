"""BRIEF 359 (amended on decision 138): a glance opens no window. 3.2.

Two live cases on gx10-1's store, 2026-11-01 (read-only), one mechanism --
the robot's own WORDLESS bid (rung 2, glance+emotion+sfx, want "") took
addressing CLOSED to OPENING by `remark` with the whole reply window, and the
next unaddressed line was admitted as its `reply`:

  * 18:10:12Z "November the first today." (speaker_1, overheard); 18:10:18Z
    the bid at `id:Ryan`; 18:10:49.618Z, 31.5 s on, a second person's
    "Oh super freaked me out, Ryan." (speaker_2) admitted and answered;
  * 18:58:29Z "I lose I need I need I lost" (speaker_1, overheard);
    19:00:53Z the bid with `who` NULL (the opening fired on anon:450ed9);
    19:01:57.049Z, 63.5 s on, his own speaker_1 "I love you. I need you. I
    need it. I love you." admitted as the `reply` and answered.

Ryan's rule of record (decision 138): "if no new person is detected (no
greeting fired) and speech doesn't include Reachy or Ryan, it shouldn't open
the gate". So a wordless bid steps nothing and is counted `bid_no_window`; a
spoken rung keeps `remark` and its reply window; an opening with no `who`
admits nobody (`reply_refused_no_who`); a name or an arrival after a glance
opens as today.

The act's producer is driven exactly as `MomentTask._perform` reaches it
(`_note_spoke`, called after `perform` with its result since 385). Every
clock derives from a row this file seeds (`make test-clock`). The store is
never named `hexapod.db`: gx10-2 must never have one.
"""

from __future__ import annotations

import dataclasses

import pytest
from brain.social import addressing as addr
from brain.social import rows as social_rows
from brain.store import Store
from brain.turn import Admission, ManualClock, RunEngine, Turn
from brain.turn.gates import MODE_ENFORCE, MODE_OFF, GateConfig, GateStack
from mind.common import epoch


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "bench-359.db") as handle:
        yield handle


class Gateway:
    def __init__(self) -> None:
        self.calls = 0

    def stream_turn(self, request):
        self.calls += 1
        return self._run()

    async def _run(self):
        from brain.gateway import TextDelta

        yield TextDelta(text="mm.")

    async def complete_json(self, request):
        return {"verdict": None}

    async def aclose(self) -> None:
        pass


class Sink:
    def __call__(self, session_id, frame) -> None:
        pass


class Rig:
    """A real store, gate stack and RunEngine, him alone in a fresh room, the
    clock based on the `ts` of the first row seeded here."""

    def __init__(self, store) -> None:
        self.store = store
        store.append("ledger", {"source": "replay", "json": {
            "event": "seed", "what": "the overheard line before the glance"}},
            writer="bench-359")
        self.at = epoch(store.query("ledger", where={"source": "replay"},
                                    order="id desc", limit=1)[0]["ts"])
        self.elapsed = 0.0
        self.clock = ManualClock(self.at)
        cfg = dataclasses.replace(
            GateConfig(), presence_mode=MODE_OFF, rest_mode=MODE_OFF,
            floor_mode=MODE_OFF, addressing_mode=MODE_ENFORCE,
            wake_names=("Reggie", "Reachy"), wake_aliases=(),
            floor_classifier=False)
        self.gateway = Gateway()
        self.stack = GateStack(config=cfg, store=store, clock=self.clock,
                               wall_clock=lambda: self.at + self.elapsed)
        self.engine = RunEngine(store=store, gateway=self.gateway,
                                broadcast=Sink(), clock=self.clock, gate=self.stack)
        self._room()
        from brain.social.moment import MomentTask

        #: The act's producer, bound exactly as `_bind_social_addressing` binds it.
        self.task = MomentTask.__new__(MomentTask)
        self.task._note_addressing_tick = None
        self.task._note_robot_spoke = None
        self.task.bind_addressing(robot_spoke=self.stack.note_robot_spoke)

    def _room(self) -> None:
        self.store.set("state", "room_now", {"json": {
            "ts": self.at + self.elapsed, "people": ["id:Ryan"], "n_present": 1}},
            writer="perception.room")

    def advance(self, seconds: float) -> None:
        self.clock.advance(seconds)
        self.elapsed += seconds
        self._room()

    def act(self, who: str | None, rung: int) -> None:
        #: BRIEF 385: the producer is told what `perform` returned, and a
        #: spoken rung's window opens on DELIVERED words; this rig's spoken
        #: act is one that was said.
        said = {"performed": True, "reason": "", "rung": rung,
                "words": {"admitted": True, "reason": "", "text": "Hello there."}}
        self.task._note_spoke({"target": who, "rung": rung, "act": True}, said)

    async def say(self, text: str, speaker: str = "speaker_1",
                  speaker_epoch: str = "40926bc0"):
        _run, admission = await self.engine.submit(Turn(
            text=text, trigger="voice", speaker=speaker,
            speaker_epoch=speaker_epoch))
        await self.engine.settle()
        return admission

    def transitions(self) -> list[dict]:
        return [r["json"] for r in self.store.query(
            "ledger", where={"source": social_rows.SOURCE}, order="id asc")
            if r["json"].get("event") == social_rows.ADDRESSING_EVENT]

    def sources(self) -> list:
        return [t["source"] for t in self.store.query(
            "turns", where={"session_id": "reachy"}, order="id asc")]


# ------------------------------------------------- (1) a wordless bid, no window


@pytest.mark.asyncio
async def test_a_wordless_bid_opens_no_window_and_a_line_60s_later_is_overheard(store):
    rig = Rig(store)
    rig.act("id:Ryan", social_rows.RUNG_COMPOSED)

    assert rig.stack.addressing.state == social_rows.ADDRESSING_CLOSED
    assert rig.stack.addressing.overheard == 0
    assert rig.transitions() == [], "a glance wrote a transition"
    assert rig.stack.addressing_counts()["bid_no_window"] == 1

    rig.advance(60.0)
    assert await rig.say("I wonder what's for dinner") is Admission.DROPPED
    assert rig.gateway.calls == 0
    assert rig.sources() == ["overheard"]


@pytest.mark.asyncio
async def test_a_spoken_rung_keeps_remark_and_its_reply_window(store):
    """Rung 4 opens `remark` with the whole reply window and a line inside it
    is admitted as `reply` -- beside a glance, which counted and opened
    nothing (the arm that fails on the pre-359 code)."""
    rig = Rig(store)
    rig.act("id:Ryan", social_rows.RUNG_GLANCE)
    assert rig.stack.addressing.state == social_rows.ADDRESSING_CLOSED

    rig.act("id:Ryan", social_rows.RUNG_WORDS)
    state = rig.stack.addressing
    assert state.state == social_rows.ADDRESSING_OPENING
    assert state.opened_by == social_rows.ADDRESSING_BY_REMARK
    assert state.window_left(rig.clock.now()) == pytest.approx(addr.REPLY_WINDOW_S)
    assert [t["reason"] for t in rig.transitions()] == [
        social_rows.ADDRESSING_BY_REMARK]

    rig.advance(5.0)
    assert await rig.say("yes, I am") is Admission.RUN_NOW
    assert rig.transitions()[-1]["reason"] == social_rows.ADDRESSING_BY_REPLY
    assert rig.stack.addressing_counts()["bid_no_window"] == 1


# ------------------------------------------- (2) an opening with no who admits nobody


def test_an_opening_with_who_none_refuses_a_reply():
    t0 = 7_000.0
    state = addr.step_robot_spoke(addr.closed(t0), who=None, now=t0).state
    assert state.state == social_rows.ADDRESSING_OPENING and state.who is None

    step = addr.step_voice(state, text="I love you", speaker="speaker_1",
                           names=("Reggie", "Reachy"), now=t0 + 5.0,
                           roster="fresh")
    assert step.admit is False and step.overhear is True
    assert step.why == social_rows.ADDRESSING_WHY_NO_WHO
    assert step.transition is None
    assert step.state.state == social_rows.ADDRESSING_OPENING
    assert step.state.overheard == 1

    #: The name still opens it, as today.
    named = addr.step_voice(step.state, text="Reachy, hello", speaker="speaker_1",
                            names=("Reggie", "Reachy"), now=t0 + 6.0,
                            roster="fresh")
    assert named.admit is True
    assert named.transition.reason == social_rows.ADDRESSING_BY_NAME


@pytest.mark.asyncio
async def test_the_gate_counts_a_reply_refused_for_no_who(store):
    rig = Rig(store)
    rig.stack.note_robot_spoke(None)          # a SPOKEN act aimed at the room
    rig.advance(3.0)
    assert await rig.say("that's nice") is Admission.DROPPED
    assert rig.stack.addressing_counts()["reply_refused_no_who"] == 1
    assert rig.stack.addressing.state == social_rows.ADDRESSING_OPENING


# --------------------------------------- after a glance, the name and an arrival


@pytest.mark.asyncio
async def test_a_name_after_a_wordless_glance_opens_by_name(store):
    rig = Rig(store)
    rig.act("id:Ryan", social_rows.RUNG_COMPOSED)
    rig.advance(3.0)
    assert await rig.say("Reachy, what's up") is Admission.RUN_NOW
    assert [t["reason"] for t in rig.transitions()] == [
        social_rows.ADDRESSING_BY_NAME]
    assert rig.transitions()[0]["from"] == social_rows.ADDRESSING_CLOSED


def test_an_arrival_after_a_wordless_glance_opens_by_arrival(store):
    rig = Rig(store)
    rig.act("id:Ryan", social_rows.RUNG_EMOTION)
    rig.advance(2.0)
    rig.stack.note_arrival("id:Sam")
    reasons = [t["reason"] for t in rig.transitions()]
    assert reasons == [social_rows.ADDRESSING_BY_ARRIVAL]
    assert rig.transitions()[0]["from"] == social_rows.ADDRESSING_CLOSED
    assert rig.stack.addressing.who == "id:Sam"


# ------------------------------------------------------------------ the replays


@pytest.mark.asyncio
async def test_the_1810z_replay_admits_nothing_and_replies_to_nothing(store):
    """Overheard line (speaker_1), the wordless bid at id:Ryan 6 s on, then
    a DIFFERENT label 31.5 s after the bid."""
    rig = Rig(store)
    assert await rig.say("November the first today.", "speaker_1",
                         "1fabc540") is Admission.DROPPED
    rig.advance(6.0)
    rig.act("id:Ryan", social_rows.RUNG_COMPOSED)
    rig.advance(31.5)
    assert await rig.say("Oh super freaked me out, Ryan.", "speaker_2",
                         "1fabc540") is Admission.DROPPED

    assert rig.gateway.calls == 0, "the robot answered somebody else's line"
    assert rig.transitions() == []
    assert rig.sources() == ["overheard", "overheard"]


@pytest.mark.asyncio
async def test_the_1901z_replay_admits_nothing_and_replies_to_nothing(store):
    """Overheard line (speaker_1), the wordless bid with `who` None 144 s on,
    then the SAME label 63.5 s after the bid."""
    rig = Rig(store)
    assert await rig.say("I lose I need I need I lost") is Admission.DROPPED
    rig.advance(144.0)
    rig.act(None, social_rows.RUNG_COMPOSED)
    rig.advance(63.5)
    assert await rig.say("I love you. I need you. I need it. I love you."
                         ) is Admission.DROPPED

    assert rig.gateway.calls == 0, "the robot answered an unaddressed line"
    assert rig.transitions() == []
    assert rig.sources() == ["overheard", "overheard"]
    assert rig.stack.addressing_counts()["bid_no_window"] == 1
