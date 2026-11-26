"""Brief 644 (decision 244, amends 188/489): the console mute comes off only
ten minutes after he leaves.

Ryan: "the robot unmutes itself too quickly when I walk away. There should be
a good 10 minute cooldown before it unmutes".

Before 644 the release fired as `mind_presence` consumed his `person.leave`
(about 42 s out of view: `PERSON_TTL_S` 30 + `PERSON_LEAVE_HOLD_S` 12). Now it
is derived from rows on the mind's ordinary tick (`mind_residents`, every
`TICK_S`): the mute on, set before his last `person.leave`, no `person.enter`
of his since, and that leave `MUTE_LEAVE_COOLDOWN_S` old. Nothing is held in
memory, so a fresh loop over the same store (a restart) neither releases early
nor loses the release.

Every instant is derived from the row the test seeds (the store stamps `ts`);
the loop's clock is set from it. Doubles only: a temp-file store and a list for
a hub. Nobody unmutes the live mic as a test.
"""

from __future__ import annotations

import asyncio
import functools
import types
from typing import Any

import pytest
from brain.app import Brain
from brain.body import mute as mutemod
from brain.body.mute import MUTE_STATE_KEY, MUTE_STATE_TABLE, MuteSwitch
from brain.mind_loop.loop import MindConfig, MindLoop
from brain.row_keys import PERSON_ENTER, PERSON_LEAVE
from brain.store import Store
from mind.common import epoch, iso

from brain import row_keys

KEY = "id:Ryan"
#: Pre-644 there is no such constant; his figure is spelled here only so every
#: arm below fails on what the robot DID rather than on a missing name.
COOLDOWN_S = float(getattr(mutemod, "MUTE_LEAVE_COOLDOWN_S", 600.0))
RELEASED = {"source": "gateway", "event": row_keys.BODY_MUTE_RELEASED_EVENT}


class _Hub:
    """`ConsoleAPI.broadcast`'s shape: `(frame, session) -> clients`."""

    def __init__(self) -> None:
        self.frames: list[tuple[dict, Any]] = []

    def broadcast(self, frame: dict, session: Any = None) -> int:
        self.frames.append((frame, session))
        return 1


def _loop(store: Any, switch: MuteSwitch, clock: list[float]) -> MindLoop:
    """A mind loop over the app's own seam, the way `Brain._build_mind` wires it."""
    return MindLoop(
        store=store, gateway=None, engine=None,
        config=MindConfig(enabled=True, presence_wakes=True, intent_enabled=False),
        clock=lambda: clock[0],
        leave_unmute=functools.partial(Brain._leave_unmute,
                                       types.SimpleNamespace(mute=switch)))


@pytest.fixture()
def rig(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as store:
        hub = _Hub()
        switch = MuteSwitch(store, broadcast=hub.broadcast, writer="brain.body")
        clock = [_newest_ts(store)]
        loop = _loop(store, switch, clock)
        asyncio.run(loop.tick_presence())  # the initialising tick
        yield types.SimpleNamespace(store=store, hub=hub, switch=switch, loop=loop,
                                    clock=clock)


def _newest_ts(store: Any) -> float:
    """The newest row's store stamp; a fresh store has the migration's stamp."""
    rows = store.query("ledger", order="id desc", limit=1)
    if rows:
        return float(epoch(rows[0]["ts"]))
    store.append("ledger", {"source": "gateway", "json": {"event": "test.seed"}},
                 writer="brain.body")
    return _newest_ts(store)


def room_event(store: Any, event: str, *, key: str = KEY,
               identity: str | None = "Ryan") -> tuple[int, float]:
    """One room event as `perception/room.py:_ledger_event` writes it; returns
    its id and its store-stamped instant."""
    row_id = int(store.append("ledger", {"source": "perception", "json": {
        "event": event, "key": key, "identity": identity, "pid": "p644"}},
        writer="perception.room"))
    ts = float(epoch(store.query("ledger", {"id": row_id}, limit=1)[0]["ts"]))
    #: The row's own "at" is its instant, as perception writes it.
    return row_id, ts


def restamp(store: Any, row_id: int, at: float) -> float:
    """Move one seeded row's store stamp to `at` (derived from another row),
    so a later leave is later on the clock the tick reads, not only by id."""
    store._conn.execute("UPDATE ledger SET ts = ? WHERE id = ?", (iso(at), row_id))
    return float(epoch(store.query("ledger", {"id": row_id}, limit=1)[0]["ts"]))


def released_rows(store: Any) -> list[dict]:
    return list(store.query("ledger", RELEASED, "id", 50) or ())


def tick(rig: Any, at: float, loop: MindLoop | None = None) -> None:
    """Both of the mind's jobs that could act, at `at`: the presence consumer
    (the pre-644 release) and the ordinary tick (644's)."""
    rig.clock[0] = at
    loop = loop or rig.loop
    asyncio.run(loop.tick_presence())
    asyncio.run(loop.tick_residents())


def muted_by_console(rig: Any) -> None:
    rig.switch.set(True, source=mutemod.SOURCE_CONSOLE)
    rig.hub.frames.clear()


# =========================================================================
# the brief's six tests
# =========================================================================


def test_1_at_nine_minutes_he_is_still_muted_and_no_row(rig):
    muted_by_console(rig)
    _, at = room_event(rig.store, PERSON_LEAVE)
    tick(rig, at + 5.0)                      # the leave is consumed
    tick(rig, at + 9 * 60.0)
    assert rig.switch.read() is True, "released at the leave (pre-644)"
    assert released_rows(rig.store) == []
    assert rig.hub.frames == []


def test_2_at_ten_minutes_it_comes_off_with_one_row(rig):
    muted_by_console(rig)
    leave_id, at = room_event(rig.store, PERSON_LEAVE)
    tick(rig, at + 5.0)
    tick(rig, at + COOLDOWN_S - 1.0)
    assert rig.switch.read() is True
    tick(rig, at + COOLDOWN_S)
    assert rig.switch.read() is False
    assert rig.hub.frames == [({"type": "mute", "muted": False}, None)]
    rows = released_rows(rig.store)
    assert len(rows) == 1, rows
    line = rows[0]["json"]
    assert line["action"] == "unmute" and line["source"] == mutemod.SOURCE_LEAVE
    cause = line["cause"]
    assert cause["event"] == PERSON_LEAVE and cause["row_id"] == leave_id
    assert cause["key"] == KEY and cause["identity"] == "Ryan"
    assert cause["gone_s"] == pytest.approx(COOLDOWN_S), "how long he was gone"
    tick(rig, at + COOLDOWN_S + 60.0)
    tick(rig, at + 3 * COOLDOWN_S)
    assert len(released_rows(rig.store)) == 1, "exactly one row"


def test_3_a_return_at_five_cancels_and_his_next_leave_starts_a_fresh_ten(rig):
    muted_by_console(rig)
    _, first = room_event(rig.store, PERSON_LEAVE)
    tick(rig, first + 5.0)
    room_event(rig.store, PERSON_ENTER)
    tick(rig, first + 5 * 60.0)
    tick(rig, first + COOLDOWN_S)
    tick(rig, first + 2 * COOLDOWN_S)
    assert rig.switch.read() is True, "he came back: nothing released"
    assert released_rows(rig.store) == [] and rig.hub.frames == []
    second_id, _ = room_event(rig.store, PERSON_LEAVE)
    second = restamp(rig.store, second_id, first + 2 * COOLDOWN_S + 1.0)
    tick(rig, second + COOLDOWN_S - 1.0)
    assert rig.switch.read() is True, "ten from the second leave, not the first"
    tick(rig, second + COOLDOWN_S)
    assert rig.switch.read() is False
    rows = released_rows(rig.store)
    assert len(rows) == 1 and rows[0]["json"]["cause"]["row_id"] == second_id


def test_4_a_mute_set_after_the_leave_is_held_for_the_next_leave(rig):
    _, at = room_event(rig.store, PERSON_LEAVE)
    tick(rig, at + 5.0)
    muted_by_console(rig)                     # he was already gone
    tick(rig, at + COOLDOWN_S)
    tick(rig, at + 2 * COOLDOWN_S)
    assert rig.switch.read() is True
    assert released_rows(rig.store) == []
    room_event(rig.store, PERSON_ENTER)
    next_id, nxt = room_event(rig.store, PERSON_LEAVE)
    tick(rig, nxt + 5.0)
    assert rig.switch.read() is True, "the next leave too waits its ten"
    tick(rig, nxt + COOLDOWN_S)
    assert rig.switch.read() is False
    rows = released_rows(rig.store)
    assert len(rows) == 1 and rows[0]["json"]["cause"]["row_id"] == next_id


def test_5_a_restart_at_five_still_releases_at_ten_from_the_leave(rig):
    muted_by_console(rig)
    leave_id, at = room_event(rig.store, PERSON_LEAVE)
    tick(rig, at + 5.0)
    tick(rig, at + 5 * 60.0)
    assert rig.switch.read() is True
    #: The restart: a fresh loop and a fresh switch over the same store.
    switch = MuteSwitch(rig.store, broadcast=rig.hub.broadcast, writer="brain.body")
    reborn = _loop(rig.store, switch, rig.clock)
    tick(rig, at + 5 * 60.0 + 1.0, reborn)
    assert switch.read() is True, "a restart does not release early"
    tick(rig, at + COOLDOWN_S, reborn)
    assert switch.read() is False, "nor does it lose the release"
    rows = released_rows(rig.store)
    assert len(rows) == 1 and rows[0]["json"]["cause"]["row_id"] == leave_id


def test_6_the_mute_off_writes_nothing(rig):
    rig.switch.set(False, source=mutemod.SOURCE_CONSOLE)
    before = rig.store.get(MUTE_STATE_TABLE, MUTE_STATE_KEY)
    rig.hub.frames.clear()
    _, at = room_event(rig.store, PERSON_LEAVE)
    tick(rig, at + 5.0)
    tick(rig, at + COOLDOWN_S)
    tick(rig, at + 2 * COOLDOWN_S)
    assert rig.store.get(MUTE_STATE_TABLE, MUTE_STATE_KEY) == before, "not rewritten"
    assert rig.hub.frames == [] and released_rows(rig.store) == []
    # Not a test of restraint a do-nothing robot passes: his next leave, muted,
    # releases -- at its ten minutes and not before.
    room_event(rig.store, PERSON_ENTER)
    muted_by_console(rig)
    _, nxt = room_event(rig.store, PERSON_LEAVE)
    tick(rig, nxt + 5.0)
    assert rig.switch.read() is True
    tick(rig, nxt + COOLDOWN_S)
    assert rig.switch.read() is False and len(released_rows(rig.store)) == 1


def test_7_his_identity_resolved_cancels_the_wait_as_his_enter_does(rig):
    """Planning's ruling on 644: he can come back unnamed and be named a moment
    later; `person.identity_resolved` naming him is his return. An unnamed
    arrival never resolved to him is not."""
    muted_by_console(rig)
    first_id, first = room_event(rig.store, PERSON_LEAVE)
    tick(rig, first + 5.0)
    room_event(rig.store, PERSON_ENTER, key="anon:back644", identity=None)
    tick(rig, first + 4 * 60.0)
    room_event(rig.store, row_keys.PERSON_IDENTITY_RESOLVED, key="id:Ryan")
    tick(rig, first + 5 * 60.0)
    tick(rig, first + COOLDOWN_S)
    tick(rig, first + 2 * COOLDOWN_S)
    assert rig.switch.read() is True, "he was named back: nothing released"
    assert released_rows(rig.store) == [] and rig.hub.frames == []
    second_id, _ = room_event(rig.store, PERSON_LEAVE)
    second = restamp(rig.store, second_id, first + 2 * COOLDOWN_S + 1.0)
    # An unnamed arrival after his second leave, never resolved to him.
    room_event(rig.store, PERSON_ENTER, key="anon:other644", identity=None)
    tick(rig, second + COOLDOWN_S - 1.0)
    assert rig.switch.read() is True, "a fresh ten from his next leave"
    tick(rig, second + COOLDOWN_S)
    assert rig.switch.read() is False, "an unnamed arrival does not cancel"
    rows = released_rows(rig.store)
    assert len(rows) == 1 and rows[0]["json"]["cause"]["row_id"] == second_id
    assert first_id != second_id


# =========================================================================
# the one constant, and the hook
# =========================================================================


def test_the_cooldown_is_his_ten_minutes_in_one_named_constant():
    assert mutemod.MUTE_LEAVE_COOLDOWN_S == 600.0
    assert "MUTE_LEAVE_COOLDOWN_S" in mutemod.__all__


def test_a_strangers_leave_after_his_does_not_restart_or_cancel_his_ten(rig):
    muted_by_console(rig)
    leave_id, at = room_event(rig.store, PERSON_LEAVE)
    room_event(rig.store, PERSON_ENTER, key="anon:abc644", identity=None)
    room_event(rig.store, PERSON_LEAVE, key="anon:abc644", identity=None)
    tick(rig, at + COOLDOWN_S - 1.0)
    assert rig.switch.read() is True
    tick(rig, at + COOLDOWN_S)
    assert rig.switch.read() is False
    assert released_rows(rig.store)[0]["json"]["cause"]["row_id"] == leave_id


def test_his_leave_reads_go_through_the_ledger_event_index(rig):
    """Every ledger read the ordinary tick makes for the release is planned on
    `ledger_source_event_id` with no sort and no self-join. The statements are
    the ones the store really ran (a trace on its read connection), muted and
    with a stranger's enter after his leave so both walks run."""
    import contextlib

    statements: list[str] = []
    real = rig.store.reading

    @contextlib.contextmanager
    def traced() -> Any:
        with real() as conn:
            conn.set_trace_callback(statements.append)
            try:
                yield conn
            finally:
                conn.set_trace_callback(None)

    muted_by_console(rig)
    _, at = room_event(rig.store, PERSON_LEAVE)
    room_event(rig.store, PERSON_ENTER, key="anon:abc644", identity=None)
    room_event(rig.store, row_keys.PERSON_IDENTITY_RESOLVED, key="anon:abc644",
               identity="Visitor")
    asyncio.run(rig.loop.tick_presence())
    rig.clock[0] = at + COOLDOWN_S
    rig.store.reading = traced
    try:
        rig.loop._leave_release(rig.clock[0])
    finally:
        rig.store.reading = real
    assert rig.switch.read() is False, "the release ran"
    walks = [q for q in statements if "FROM \"ledger\"" in q and "$.event" in q]
    kinds = (PERSON_ENTER, PERSON_LEAVE, row_keys.PERSON_IDENTITY_RESOLVED)
    events = {e for e in kinds if any(f"'{e}'" in q for q in walks)}
    assert events == set(kinds), statements
    with real() as conn:
        for sql in walks:
            assert sql.count("FROM") == 1, sql
            plan = " | ".join(str(r[-1]) for r in conn.execute(
                "EXPLAIN QUERY PLAN " + sql).fetchall())
            assert "ledger_source_event_id" in plan, (sql, plan)
            assert "TEMP B-TREE" not in plan, (sql, plan)
