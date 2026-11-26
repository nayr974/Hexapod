"""Brief 489 (decision 188): when he leaves, the console mute comes off.

Ryan: "when I go away for long enough to trigger a camera-presence event, let's
have the robot microphone unmute (the console mute)".

THE MUTE is the console's: `state.mute`, whose one writer is
`brain/body/mute.py:MuteSwitch.set` (the console's `POST /api/robot/unmute`
and the double tap both reach it). THE LEAVE is perception's `person.leave`
row, consumed by the brain's presence job (`mind_loop/loop.py:tick_presence`);
its dwell is perception's own leave hold (`perception/people.py:_maybe_leave`,
`PERSON_LEAVE_HOLD_S`), cancelled by a re-sighting.

AMENDED BY 644 (decision 244): the release now comes on the mind's ordinary
tick once his last leave is `MUTE_LEAVE_COOLDOWN_S` old with no enter of his
since (`tests/rules/test_644_...`). Every `tick` below therefore runs the
presence consumer and the ordinary tick with the loop's clock set that long
past the newest row the store stamped; 489's own clauses are unchanged.

Everything here runs on doubles: a temp-file store, a list for a hub, the
perception tracker driven by hand. Nobody unmutes the live mic as a test.
"""

from __future__ import annotations

import asyncio
import functools
import types
from typing import Any

import pytest
from brain.app import Brain
from brain.body import mute as mutemod
from brain.body.mute import MUTE_KNOB, MUTE_STATE_KEY, MUTE_STATE_TABLE, MuteSwitch
from brain.mind_loop.loop import MindConfig, MindLoop
from brain.row_keys import PERSON_ENTER, PERSON_LEAVE
from brain.store import Store
from mind.common import epoch, iso
from perception.people import PERSON_LEAVE_HOLD_S, PeopleModel
from perception.persistence import PERSON_TTL_S
from perception.track import TrackManager

from brain import row_keys
from tests.rules.test_perception_tracker import TICK, A, face, run

KEY = "id:Ryan"
AT = 1_788_600_000.0
#: Pre-489 there is no such row; the name is spelled here only so every arm
#: below fails on what the robot DID rather than on a missing import.
RELEASED = {"source": "gateway",
            "event": getattr(row_keys, "BODY_MUTE_RELEASED_EVENT", "body.mute_released")}
SOURCE_LEAVE = getattr(mutemod, "SOURCE_LEAVE", "leave")
COOLDOWN_S = mutemod.MUTE_LEAVE_COOLDOWN_S


class _Hub:
    """`ConsoleAPI.broadcast`'s shape: `(frame, session) -> clients`."""

    def __init__(self) -> None:
        self.frames: list[tuple[dict, Any]] = []

    def broadcast(self, frame: dict, session: Any = None) -> int:
        self.frames.append((frame, session))
        return 1


@pytest.fixture()
def rig(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as store:
        hub = _Hub()
        switch = MuteSwitch(store, broadcast=hub.broadcast, writer="brain.body")
        #: The app's own seam, over a brain-shaped object holding the switch.
        seam = getattr(Brain, "_leave_unmute", None)
        clock = [0.0]
        kw = {} if seam is None else {
            "leave_unmute": functools.partial(seam, types.SimpleNamespace(mute=switch))}
        loop = MindLoop(store=store, gateway=None, engine=None,
                        config=MindConfig(enabled=True, presence_wakes=True,
                                          intent_enabled=False),
                        clock=lambda: clock[0], **kw)
        rig = types.SimpleNamespace(store=store, hub=hub, switch=switch, loop=loop,
                                    clock=clock)
        tick(rig)  # the initialising tick
        yield rig


def room_event(store: Any, event: str, *, at: float = AT, key: str = KEY,
               identity: str | None = "Ryan") -> int:
    """One room event as `perception/room.py:_ledger_event` writes it."""
    return int(store.append("ledger", {"source": "perception", "json": {
        "event": event, "at": iso(at), "key": key, "identity": identity,
        "pid": "p489"}}, writer="perception.room"))


def released_rows(store: Any) -> list[dict]:
    return list(store.query("ledger", RELEASED, "id", 50) or ())


def tick(rig: Any) -> None:
    """The presence consumer, then the ordinary tick (644's release), with the
    clock 644's cooldown past the newest stamp in the ledger (derived from the
    rows, never typed)."""
    newest = rig.store.query("ledger", order="ts desc", limit=1)
    rig.clock[0] = float(epoch(newest[0]["ts"]) if newest else 0.0) + COOLDOWN_S
    asyncio.run(rig.loop.tick_presence())
    asyncio.run(rig.loop.tick_residents())


# =========================================================================
# the brief's four tests
# =========================================================================


def test_1_muted_his_leave_takes_the_mute_off_and_one_row_names_the_leave(rig):
    rig.switch.set(True, source=mutemod.SOURCE_CONSOLE)
    rig.hub.frames.clear()
    leave_id = room_event(rig.store, PERSON_LEAVE)
    tick(rig)

    assert rig.switch.read() is False
    assert rig.store.get(MUTE_STATE_TABLE, MUTE_STATE_KEY)["json"] is False
    assert rig.store.get("knobs", MUTE_KNOB)["value"] == 0, "the console's mirror moved"
    assert rig.hub.frames == [({"type": "mute", "muted": False}, None)]
    rows = released_rows(rig.store)
    assert len(rows) == 1, rows
    line = rows[0]["json"]
    assert line["action"] == "unmute" and line["muted"] is False
    assert line["source"] == SOURCE_LEAVE
    gone = line["cause"].pop("gone_s")
    assert line["cause"] == {"event": PERSON_LEAVE, "row_id": leave_id,
                             "at": iso(AT), "key": KEY, "identity": "Ryan"}
    assert gone >= COOLDOWN_S, "644: it comes off once he has been gone ten minutes"
    tick(rig)
    assert len(released_rows(rig.store)) == 1, "a leave is acted on once"


def test_2_unmuted_a_leave_writes_nothing(rig):
    rig.switch.set(False, source=mutemod.SOURCE_CONSOLE)
    before = rig.store.get(MUTE_STATE_TABLE, MUTE_STATE_KEY)
    rig.hub.frames.clear()
    room_event(rig.store, PERSON_LEAVE)
    tick(rig)

    assert rig.store.get(MUTE_STATE_TABLE, MUTE_STATE_KEY) == before, "not rewritten"
    assert rig.hub.frames == []
    assert released_rows(rig.store) == []
    _the_next_leave_of_his_does_release(rig)


def _the_next_leave_of_his_does_release(rig: Any) -> None:
    """Each "nothing" arm is followed by this one, so a consumer that acts on
    no leave at all (the pre-489 robot) cannot pass a test of restraint."""
    rig.switch.set(True, source=mutemod.SOURCE_CONSOLE)
    room_event(rig.store, PERSON_LEAVE)
    tick(rig)
    assert rig.switch.read() is False, "his next leave releases it"
    assert len(released_rows(rig.store)) == 1


def _perceive(*, comes_back: bool) -> list[Any]:
    """Perception's own tracker: he is seen, goes, and the departure is held
    `PERSON_LEAVE_HOLD_S`; with `comes_back` he is re-sighted inside it."""
    mgr, model, events = TrackManager(), PeopleModel(), []
    t = 1000.0

    def step(faces: list) -> None:
        run(mgr, faces, t)
        events.extend(model.tick(mgr.live(), t))

    while t < 1005.0:
        step([face(emb=A, label="Ryan", cos=0.6)])
        t += TICK
    while t < 1005.0 + PERSON_TTL_S + 2 * TICK:          # into the hold
        step([])
        t += TICK
    assert any(e.leave_pending_since for e in model.entities.values()), "in the dwell"
    while t < 1005.0 + PERSON_TTL_S + PERSON_LEAVE_HOLD_S + 2.0:
        step([face(emb=A, label="Ryan", cos=0.6)] if comes_back else [])
        t += TICK
    return events


def _write_events(store: Any, events: list[Any]) -> list[str]:
    for e in events:
        rest = {k: v for k, v in e.as_dict().items() if k not in ("type", "at")}
        store.append("ledger", {"source": "perception",
                                "json": {"event": e.type, "at": iso(e.at), **rest}},
                     writer="perception.room")
    return [e.type for e in events]


def test_3_a_leave_perception_retracts_inside_its_dwell_releases_nothing(rig):
    rig.switch.set(True, source=mutemod.SOURCE_CONSOLE)
    kinds = _write_events(rig.store, _perceive(comes_back=True))
    assert PERSON_ENTER in kinds and PERSON_LEAVE not in kinds, kinds
    tick(rig)
    assert rig.switch.read() is True
    assert released_rows(rig.store) == []
    # The same departure held to the hold's term: the leave perception DOES
    # deliver releases, so the arm above is not vacuous.
    kinds = _write_events(rig.store, _perceive(comes_back=False))
    assert kinds.count(PERSON_LEAVE) == 1, kinds
    tick(rig)
    assert rig.switch.read() is False
    assert len(released_rows(rig.store)) == 1


def test_4_the_consoles_status_reads_unmuted_after_the_release(rig):
    from brain.console import mount_console
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    token = "console-token-for-the-tests"
    auth = {"Authorization": f"Bearer {token}"}
    app = FastAPI()
    mount_console(app, store=rig.store, token=token,
                  brain=types.SimpleNamespace(hub=None, engine=None),
                  session_id="reachy", serve_static=False)
    with TestClient(app) as client:
        assert client.post("/api/robot/mute", json={}, headers=auth).status_code == 200
        assert client.get("/api/overview", headers=auth).json()["act"]["muted"] is True
        room_event(rig.store, PERSON_LEAVE)
        tick(rig)
        assert client.get("/api/overview", headers=auth).json()["act"]["muted"] is False


# =========================================================================
# the brief's two further clauses
# =========================================================================


def test_a_mute_set_while_he_is_already_absent_waits_for_the_next_leave(rig):
    room_event(rig.store, PERSON_LEAVE)
    tick(rig)                                       # he has gone; mute was off
    rig.switch.set(True, source=mutemod.SOURCE_CONSOLE)
    tick(rig)
    assert rig.switch.read() is True, "no new leave, no release"
    room_event(rig.store, PERSON_ENTER)
    tick(rig)
    assert rig.switch.read() is True
    room_event(rig.store, PERSON_LEAVE)
    tick(rig)
    assert rig.switch.read() is False, "the next leave releases it"
    assert len(released_rows(rig.store)) == 1


def test_a_mute_set_after_the_leave_row_but_before_it_is_read_is_not_released(rig):
    """The cursor alone cannot see this one: the leave is written, the mute is
    set, THEN the consumer reads the leave. He was already gone when it was set."""
    room_event(rig.store, PERSON_LEAVE)
    rig.store._conn.execute(                       # the row is a second old
        "UPDATE ledger SET ts = ? WHERE id = (SELECT MAX(id) FROM ledger)",
        (iso(AT - 1.0),))
    rig.switch.set(True, source=mutemod.SOURCE_CONSOLE)
    tick(rig)
    assert rig.switch.read() is True
    assert released_rows(rig.store) == []
    _the_next_leave_of_his_does_release(rig)


def test_his_return_does_not_re_mute(rig):
    rig.switch.set(True, source=mutemod.SOURCE_CONSOLE)
    room_event(rig.store, PERSON_LEAVE)
    tick(rig)
    assert rig.switch.read() is False
    rig.hub.frames.clear()
    room_event(rig.store, PERSON_ENTER)
    tick(rig)
    assert rig.switch.read() is False
    assert rig.hub.frames == []


def test_a_strangers_leave_releases_nothing(rig):
    rig.switch.set(True, source=mutemod.SOURCE_CONSOLE)
    room_event(rig.store, PERSON_LEAVE, key="anon:abc123", identity=None)
    room_event(rig.store, PERSON_LEAVE, key="id:Visitor", identity="Visitor")
    tick(rig)
    assert rig.switch.read() is True
    assert released_rows(rig.store) == []
    _the_next_leave_of_his_does_release(rig)


def test_the_brain_wires_the_seam_into_its_mind_loop():
    import inspect

    assert "leave_unmute=self._leave_unmute" in inspect.getsource(Brain._build_mind)
    assert Brain._leave_unmute(types.SimpleNamespace(mute=None), None) is None
