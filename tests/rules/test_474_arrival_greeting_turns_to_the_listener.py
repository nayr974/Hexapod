"""Brief 474: the arrival greeting turns to the listener too.

Decision 182 (Ryan, 2026-11-13: "It should always attempt to look in the
direction the person it is addressing was last seen if speaking up"). 473
claimed the head for every line `perform._words` asks for; the arrival-wake
greeting is its own turn (`MindLoop.tick_presence` -> `presence.turn_for` ->
`engine.submit`) and never reached `_words`. Every line the robot speaks with
no turn of the listener's before it now takes the SAME entry,
`perform.address_listener` (-> `Answerer.address` -> `GazeRelay.claim_head`),
before its turn is submitted, and settles it the same way
(`perform.address_settled`: the run's speech end releases, no run releases
now). The routes, grepped: `perform._words` (473), the presence wakes (the
arrival greeting and the stranger's name-ask) and `run_deliver` (a spooled
proposal, said on the robot's own session).

The rig is the production chain from the wake row: a perception `wake` row
through `MindLoop.tick_presence`, the loop's `answerer` seam bound the way
`app._build_mind` binds it, the engine replaced by one that records where the
head was commanded at the moment the greeting was submitted. The seam is set
after construction, so on the pre-474 tree these run and fail on their
assertions. Times derive from the wake row this file seeds.
"""

from __future__ import annotations

import datetime as _dt
import pathlib
import time
from typing import Any

import pytest
from brain.body.gaze_policy import Explore, Follow, Orient
from brain.body.gaze_relay import GazeRelay
from brain.body.hub import Hub
from brain.mind_loop import deliver, presence
from brain.mind_loop.loop import MindConfig, MindLoop
from brain.social import perform, rows
from brain.social.bid import Answerer
from brain.store import Store
from mind.common import epoch

WHO = "id:Ryan"
HIS_YAW = 30.0
SEEN_YAW = -42.0
T0 = 1000.0
RUN = "r474greeting01"


class Clock:
    def __init__(self) -> None:
        self.t = T0

    def __call__(self) -> float:
        return self.t


class Engine:
    """Records the head at the instant the turn is submitted: the first word
    cannot come before this."""

    def __init__(self, relay: GazeRelay, run_id: str | None = RUN) -> None:
        self.relay = relay
        self.run_id = run_id
        self.asked: list[dict[str, Any]] = []

    async def submit(self, turn):
        self.asked.append({"turn": turn, "policy": self.relay.policy.policy,
                           "claim": self.relay.claim})
        return self.run_id, "run_now"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "bench-474.db") as handle:
        yield handle


class Room:
    def __init__(self, store, tmp_path, *, kind: str = "arrival:Ryan",
                 run_id: str | None = RUN) -> None:
        self.store = store
        store.append("ledger", {"source": "perception", "json": {
            "event": "wake", "event_type": "person.enter", "kind": kind,
            "delivered": False}}, writer="perception.room")
        stored = store.query("ledger", where={"source": "perception"},
                             order="id desc", limit=1)[0]
        self.wake_id = int(stored["id"])
        self.at = epoch(stored["ts"])
        presence.save_cursor(store, now=self.at, last=self.wake_id - 1, enabled=True)
        self.clock = Clock()
        hub = Hub()
        hub.register("reachy", "robot")
        self.relay = GazeRelay(hub, session_id="reachy", path=tmp_path / "gaze.json",
                               clock=self.clock)
        self.relay.set_policy(Explore(), now=self.clock())
        self.answerer = Answerer(store, None, hub=hub, relay=self.relay,
                                 session_id="reachy", clock=lambda: 5.0)
        self.engine = Engine(self.relay, run_id)
        self.loop = MindLoop(
            store=store, gateway=None, engine=self.engine,
            config=MindConfig(enabled=True, presence_wakes=True, intent_enabled=False),
            clock=lambda: self.at)
        #: 474's seam, bound the way `app._build_mind` binds it (late, a
        #: callable over the brain's own answerer).
        self.loop.answerer = lambda: self.answerer

    def face(self, yaw: float = HIS_YAW) -> None:
        self.relay.policy.on_frame(
            {"target": {"yaw_deg": yaw, "pitch_deg": 0.0}, "label": "Ryan",
             "who": WHO, "track_id": 1, "ttl_ms": 500}, self.clock())

    def delivery(self) -> dict[str, Any]:
        got = [r["json"] for r in self.store.query("ledger", order="id asc")
               if (r.get("json") or {}).get("event") == "wake_delivered"]
        assert len(got) == 1, got
        return got[0]


def _seed_last_seen(store, *, yaw_deg: float, age_s: float) -> None:
    at = time.time() - age_s
    store.set("entities", WHO, {
        "kind": "person", "label": "Ryan",
        "last_seen": _dt.datetime.fromtimestamp(at, _dt.UTC).isoformat(),
        "yaw": 0.3, "frame": "head_camera", "confidence": 1.0, "source": "head",
        "body_yaw_deg": yaw_deg, "yaw_frame": "body", "head_yaw_deg": 10.0,
        "pose_age_s": 0.1}, writer="perception.persons")


# ============================================================ the arrival greeting


@pytest.mark.asyncio
async def test_THE_ARRIVAL_GREETING_WITH_HIS_LIVE_TRACK_COMMANDS_THE_LOOK_FIRST(
        store, tmp_path):
    room = Room(store, tmp_path)
    room.face()
    assert room.relay.face_live(WHO) is True

    await room.loop.tick_presence()

    assert len(room.engine.asked) == 1, "the greeting was not submitted"
    asked = room.engine.asked[0]
    assert asked["turn"].trigger == presence.TRIGGER
    assert asked["policy"] == Follow(WHO), "the head was not on him before the greeting"
    assert asked["claim"] is not None and asked["claim"].reason == "addressing"
    assert asked["claim"].who == WHO
    row = room.delivery()
    assert row["spoke"] is True and row["run_id"] == RUN
    assert row["look"] == rows.ADDRESS_LOOK_LIVE
    assert row["look_bearing_deg"] == pytest.approx(HIS_YAW)


@pytest.mark.asyncio
async def test_THE_ARRIVAL_GREETING_WITH_ONLY_A_STORED_BEARING_ORIENTS_THERE(
        store, tmp_path):
    """Days old and still the bearing (decision 83, as in 473)."""
    room = Room(store, tmp_path)
    _seed_last_seen(store, yaw_deg=SEEN_YAW, age_s=3 * 86400.0)
    assert room.relay.face_live(WHO) is False

    await room.loop.tick_presence()

    assert len(room.engine.asked) == 1
    policy = room.engine.asked[0]["policy"]
    assert isinstance(policy, Orient), policy
    assert policy.yaw_deg == pytest.approx(SEEN_YAW)
    assert room.relay.policy.previous == Follow(WHO), "his face, when it comes, is followed"
    row = room.delivery()
    assert row["look"] == rows.ADDRESS_LOOK_LAST_SEEN
    assert row["look_bearing_deg"] == pytest.approx(SEEN_YAW)


@pytest.mark.asyncio
async def test_THE_GREETING_HOLDS_THE_HEAD_UNTIL_ITS_SPEECH_END(store, tmp_path):
    room = Room(store, tmp_path)
    room.face()
    await room.loop.tick_presence()
    assert room.relay.claim is not None, "the greeting holds no look"
    room.clock.t += 2.0                          # the greeting is being spoken
    assert room.relay.set_policy(Explore(), now=room.clock()) is False
    room.answerer.note_speech_end(RUN, reason="reply_drained")
    assert room.relay.claim is None
    assert room.relay.set_policy(Explore(), now=room.clock()) is True


@pytest.mark.asyncio
async def test_A_GREETING_THE_ENGINE_DID_NOT_ADMIT_HOLDS_NO_LOOK(store, tmp_path):
    room = Room(store, tmp_path, run_id=None)
    room.face()
    await room.loop.tick_presence()
    assert room.engine.asked and room.engine.asked[0]["claim"] is not None
    assert room.relay.claim is None, "a greeting nobody heard left the head claimed"
    assert room.delivery()["spoke"] is False


@pytest.mark.asyncio
async def test_WITH_NO_BEARING_THE_GREETING_IS_SPOKEN_AND_READS_LOOK_NONE(
        store, tmp_path):
    room = Room(store, tmp_path)
    await room.loop.tick_presence()
    assert room.engine.asked[0]["claim"] is None
    assert room.engine.asked[0]["policy"] == Explore()
    row = room.delivery()
    assert row["spoke"] is True
    assert row["look"] == rows.ADDRESS_LOOK_NONE and row["look_bearing_deg"] is None


# ============================================================ the other route


@pytest.mark.asyncio
async def test_A_SPOOLED_PROPOSAL_DELIVERED_TURNS_TO_THE_ONE_PERSON_PRESENT(
        store, tmp_path, monkeypatch):
    """`run_deliver` says a proposal on the robot's own session with no turn
    of his before it: the same entry, the one person present (473's rule)."""
    room = Room(store, tmp_path)
    room.face()
    picked = {"id": "p1", "row": 1, "shape": "remark", "block": "b",
              "directive": "d", "run": "r-prop"}
    monkeypatch.setattr(deliver, "pick", lambda *a, **k: picked)

    class Outcome:
        state = "FINAL"
        ms = 1.0

    async def terminal(*a, **k):
        return Outcome()

    monkeypatch.setattr(deliver, "await_terminal", terminal)
    monkeypatch.setattr(deliver, "respool_or_consume", lambda *a, **k: "consumed")
    room.loop.say_task.known_present = lambda now: [WHO]

    out = await room.loop.run_deliver()

    assert len(room.engine.asked) == 1, out
    assert room.engine.asked[0]["turn"].trigger == deliver.DELIVER_TRIGGER
    assert room.engine.asked[0]["policy"] == Follow(WHO)
    assert out["look"] == rows.ADDRESS_LOOK_LIVE


# ============================================================ one entry


def test_EVERY_NON_REPLY_ROUTE_TO_SPEECH_TAKES_THE_ONE_ENTRY():
    """The claim has one door (`Answerer.address`, from `perform` only) and the
    entry has these callers: `_words` and the mind loop's two submits of a
    line on the robot's own session. A new `engine.submit` in the mind loop
    reds here until it is read."""
    src = pathlib.Path(perform.__file__).resolve().parents[1]

    def having(needle: str) -> list[str]:
        return sorted(str(p.relative_to(src)) for p in src.rglob("*.py")
                      if needle in p.read_text())

    assert having("answerer.address(") == ["social/perform.py"]
    assert having("address_listener(") == ["mind_loop/loop.py", "social/perform.py"]
    loop_src = (src / "mind_loop" / "loop.py").read_text()
    assert loop_src.count("self.engine.submit(") == 3, "a new submit: is it speech?"
    assert loop_src.count("address_listener(") == 1, "one door in the loop"
    #: the two speaking submits (presence, deliver) each take it; the third
    #: submit is the proposer's hidden, read-only `reachy-iv` turn.
    assert loop_src.count("look = await self._address(") == 2
