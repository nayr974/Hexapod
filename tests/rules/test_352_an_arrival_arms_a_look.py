"""BRIEF 352: an arrival arms a look. `personality.md` 4.5.

342 built the Glance gated on `EYES_EVENT_TRIGGERS = (TRIGGER_SCENE,)` or the
1800 s gap, and nothing arms `scene_change`, so on the robot a look opened on
the gap alone and the one event 4.5 names -- an arrival -- never opened one.

**THE INNER LIFE RIDES PERCEPTION'S DECISION OF WHO ARRIVED.** The arrival is
the `wake` row `perception/people.py:_maybe_arrival_wake` mints and
`perception/room.py:LedgerWakeSink` appends; every row seeded here is built by
THOSE two functions onto a real `Store` through the two lines the deployed
socket writes (`tick.StoreSocket.append`), so the subject spelling, the payload
and the store-stamped `ts` are the writer's own. Nothing here hand-writes a
wake dict.

**THREE STATES, KEPT APART BY ONE VALUE EDGE** (`seen["arrival_ts"]`): an
arrival that ARMED and fired; one that armed and was HELD (a conversation
block, a cap) and must survive to fire later; and NO NEW arrival (the same
stamp), which arms nothing. Plus a fourth the brief did not list and the
publish makes real: an arrival older than the faculty's first sight of the
stamp (a cursor written before 352) is ADOPTED and never fires.

Built on 342's harness (`Bench`: the camera tool's real executor, a real
`ModelGateway` over a mocked transport). Times derive from rows this file
seeds; no date literal (`make test-clock`).
"""

from __future__ import annotations

import json
import types
from typing import Any

import pytest
from brain.mind_loop import deliver, presence
from brain.mind_loop import inner_life as il
from brain.store import Store
from mind.common import epoch, iso, read_state, state_key, write_state
from perception.people import PeopleModel, PersonEntity
from perception.track import STATUS_KNOWN

from perception import room as room_mod
from tests.rules.test_342_the_inner_life_has_eyes import (
    FIRST,
    SAME_ROOM,
    Bench,
)


@pytest.fixture()
def store(tmp_path):
    """A real store, NOT named `hexapod.db`: gx10-2 must never have one."""
    with Store.open(tmp_path / "bench-352.db") as handle:
        yield handle


class Sink:
    """Perception's ledger leg onto a real `Store`: the one line
    `tick.StoreSocket.append` writes, and nothing else."""

    def __init__(self, store: Store) -> None:
        self.store = store

    def append(self, value: dict[str, Any], *, writer: str = room_mod.WRITER) -> None:
        self.store.append("ledger", {"source": "perception", "json": value},
                          writer=writer)


def arrive(store, *, name: str | None = "Ryan", pid: str = "7") -> dict[str, Any]:
    """One arrival, minted by perception's OWN rule and appended by its OWN
    sink. Returns the ledger row as the store holds it (its `ts` is the
    store's stamp, the only writer of that column)."""
    model = PeopleModel()
    mono = 5000.0          # perception's monotonic clock; never compared here
    if name:
        entity = PersonEntity(key=f"id:{name}", track_id="t1", first_seen=mono,
                              last_seen=mono, identity=name, pid=pid,
                              status=STATUS_KNOWN)
    else:
        entity = PersonEntity(key=f"anon:{pid}", track_id="t1", first_seen=mono,
                              last_seen=mono, pid=pid)
    model._maybe_arrival_wake(entity, mono)
    if not name:
        # TASK 358: an unnamed arrival is HELD for the identity grace and
        # written when it lapses with the person still in view.
        model.entities[entity.key] = entity
        entity.last_seen = mono + model.arrival_id_grace_s
        model._resolve_held_arrivals(mono + model.arrival_id_grace_s)
    (wake,) = model.wakes
    room_mod.LedgerWakeSink(Sink(store)).deliver(wake)
    (row,) = store.query("ledger", where={"source": "perception"},
                         order="id desc", limit=1)
    return row


def arrive_later(store, prior: dict[str, Any], **kwargs: Any) -> dict[str, Any]:
    """An arrival whose store stamp is STRICTLY later than `prior`'s. The
    store stamps to the millisecond, so two appends can share one; this waits
    on the store's own clock, never on a typed interval."""
    from brain.store.store import utcnow

    while utcnow() <= str(prior["ts"]):
        pass
    return arrive(store, **kwargs)


def conversing(store, ts: str) -> None:
    """`social.scene` as its writer builds it, with a run in flight: the
    conversation the social gate refuses a mull under."""
    from brain.social import scene as scene_mod

    store.set("state", "social.scene", {"json": scene_mod.scene_row(
        people=[], ts=ts, conversation=scene_mod.conversation_block(
            runs_in_flight=1, speaking=True, onset_busy=False,
            since_last_turn_end_s=1.0, muted=False))}, writer="test")


def quiet_room(store, ts: str) -> None:
    from brain.social import scene as scene_mod

    store.set("state", "social.scene", {"json": scene_mod.scene_row(
        people=[], ts=ts, conversation=scene_mod.conversation_block(
            runs_in_flight=0, speaking=False, onset_busy=False,
            since_last_turn_end_s=600.0, muted=False))}, writer="test")


def cursor(store) -> dict[str, Any]:
    return read_state(store, il.STATE) or {}


def armed(store) -> dict[str, Any]:
    return dict(cursor(store).get("armed") or {})


async def tick(bench: Bench, at: float | None = None) -> dict[str, Any]:
    """The faculty's own minute tick (`InnerLife.run`), at `at`."""
    if at is not None:
        bench.now = at
    return await bench.faculty.run()


# ------------------------------------------------------ the writer, read first


def test_the_writer_stamps_one_format_so_the_edge_may_compare_with_less_than(store):
    """`ts` is the STORE's stamp (`Store.append` -> `utcnow`), the one writer of
    that column; perception's payload `at` is monotonic and is not read. So a
    later arrival sorts after an earlier one as a string."""
    first = arrive(store)
    second = arrive_later(store, first)
    for row in (first, second):
        assert str(row["ts"]).endswith("Z") and len(str(row["ts"])) == 24
    assert str(first["ts"]) < str(second["ts"])
    body = second["json"] if isinstance(second["json"], dict) else json.loads(second["json"])
    assert body["event"] == "wake" and body["kind"] == "arrival:Ryan"
    readings = il.take_readings(store, epoch(second["ts"]))
    assert readings.arrival_ts == second["ts"]
    assert readings.arrival_kind == "arrival:Ryan"


# ------------------------------------------------------- the three states


@pytest.mark.asyncio
async def test_a_new_arrival_arms_once_and_the_same_stamp_arms_nothing(store):
    bench = Bench(store)
    await tick(bench)                                   # first sight: adopts ""
    row = arrive(store)
    got = await tick(bench, epoch(row["ts"]))
    assert il.TRIGGER_ARRIVAL in got["armed"] and got["changed"] is True
    assert cursor(store)["seen"]["arrival_ts"] == row["ts"]

    again = await tick(bench, epoch(row["ts"]) + 60.0)  # NO new arrival
    assert again["changed"] is False
    assert armed(store)[il.TRIGGER_ARRIVAL] == "arrival:Ryan", "held, not lost"

    later = arrive_later(store, row, name="Sam")        # a NEW stamp arms anew
    await tick(bench, epoch(later["ts"]))
    assert armed(store)[il.TRIGGER_ARRIVAL] == "arrival:Sam"
    assert cursor(store)["seen"]["arrival_ts"] == later["ts"]


@pytest.mark.asyncio
async def test_an_arrival_older_than_the_faculty_is_adopted_and_never_fires(store):
    """The publish case: a cursor written before 352 has no `arrival_ts`, and
    the newest arrival in the ledger may be days old. It is adopted, not armed:
    a stale arrival must not fire."""
    row = arrive(store)
    bench = Bench(store)
    write_state(store, il.STATE, {"armed": {}, "levels": {}, "seen": {}},
                writer="test")
    got = await tick(bench, epoch(row["ts"]) + 5.0)
    assert il.TRIGGER_ARRIVAL not in got["armed"]
    assert cursor(store)["seen"]["arrival_ts"] == row["ts"]
    await tick(bench, epoch(row["ts"]) + 65.0)
    assert il.TRIGGER_ARRIVAL not in armed(store)


@pytest.mark.asyncio
async def test_an_armed_arrival_survives_the_conversation_block_and_fires_after(store):
    bench = Bench(store)
    await tick(bench)
    row = arrive(store)
    at = epoch(row["ts"])
    conversing(store, iso(at))
    await tick(bench, at)
    await tick(bench, at + 60.0)                        # still blocked
    assert armed(store).get(il.TRIGGER_ARRIVAL) == "arrival:Ryan"
    #: The want the social gate prices reads it (it is in `TRIGGERS`).
    from brain.social.moment import MomentTask

    assert MomentTask._armed_events(types.SimpleNamespace(_store=store)) == 1

    #: The block clears: the conversation ending outranks the arrival
    #: (`TRIGGERS` order), and the arrival is still there for the next mull.
    quiet_room(store, iso(at + 120.0))
    bench.now = at + 120.0
    first = await bench.faculty.mull()
    assert first["trigger"] == il.TRIGGER_ENDED
    second = await bench.faculty.mull()
    assert second["trigger"] == il.TRIGGER_ARRIVAL
    assert il.TRIGGER_ARRIVAL not in armed(store), "spent by the pass that took it"
    third = await bench.faculty.mull()
    assert third["trigger"] == il.TRIGGER_QUIET, "a spent arrival never re-fires"


# ------------------------------------------------------------- the pass


@pytest.mark.asyncio
async def test_the_pass_fires_on_an_arrival_and_names_him_from_the_wake(store):
    bench = Bench(store)
    await tick(bench)
    row = arrive(store)
    bench.now = epoch(row["ts"])
    got = await bench.faculty.mull()

    assert got["trigger"] == il.TRIGGER_ARRIVAL
    (pass_row,) = [r for r in bench.rows() if "run_id" in r]
    assert pass_row["trigger"] == "arrival"
    assert "Ryan" in pass_row["why"]
    assert "Ryan" in bench.frame()


@pytest.mark.asyncio
async def test_an_unnamed_arrival_reads_someone_never_a_roster_key(store):
    bench = Bench(store)
    await tick(bench)
    row = arrive(store, name=None, pid="7")
    body = row["json"] if isinstance(row["json"], dict) else json.loads(row["json"])
    assert body["kind"] == "arrival:anon:7", "the writer's own subject"
    bench.now = epoch(row["ts"])
    #: BRIEF 413 (1): a stranger's key arms only when the frame bears one
    #: more person than it has identified, so the room says so.
    from tests.rules.test_presence_name_ask import gist_stage, people_model, write_room

    write_room(store, people_model(ryan_in_view=True),
               gist_stage("people_in_frame: 2", frame_wall=bench.now - 5.0),
               wall=bench.now)
    await bench.faculty.mull()

    (pass_row,) = [r for r in bench.rows() if "run_id" in r]
    assert pass_row["trigger"] == "arrival"
    assert "someone" in pass_row["why"].lower()
    for text in (pass_row["why"], bench.frame()):
        assert "anon:" not in text and "anon" not in text.lower()


# ---------------------------------------------------------------- the look


@pytest.mark.asyncio
async def test_an_arrival_inside_the_gap_looks(store):
    bench = Bench(store)
    await tick(bench)
    row = arrive(store)
    bench.now = epoch(row["ts"])
    write_state(store, il.EYES_STATE,
                {"looks_today": 1, "last_look_at": iso(bench.now - 60.0),
                 "last_gist": "x"}, writer="test")
    await bench.faculty.mull()

    assert bench.pi.calls == 1 and len(bench.tier_b.sent) == 1
    (pass_row,) = [r for r in bench.rows() if "run_id" in r]
    assert pass_row["trigger"] == "arrival"
    assert pass_row["eyes"]["looked"] is True and pass_row["eyes"]["blind"] is False
    assert il.EYES_HEADER in bench.frame() and FIRST in bench.frame()


@pytest.mark.asyncio
async def test_a_second_arrival_into_an_unchanged_room_is_habituated(store):
    bench = Bench(store, descriptions=(FIRST, SAME_ROOM))
    await tick(bench)
    first = arrive(store)
    bench.now = epoch(first["ts"])
    await bench.faculty.mull()
    second = arrive_later(store, first, name="Sam")
    bench.now = epoch(second["ts"])
    await bench.faculty.mull()

    rows = [r for r in bench.rows() if "run_id" in r]
    assert [r["trigger"] for r in rows] == ["arrival", "arrival"]
    assert "Sam" in rows[-1]["why"]
    assert rows[-1]["eyes"] == {"looked": True, "habituated": True,
                                "blind": False, "gist": il.eyes_gist(FIRST)}
    assert "The room looks as it did at" in bench.frame(-1)


@pytest.mark.asyncio
async def test_an_arrival_after_two_fresh_looks_is_held_and_says_pressure(store):
    """Held is NOT blind: the row says pressure (BRIEF 484 (7); was the cap)."""
    bench = Bench(store)
    await tick(bench)
    row = arrive(store)
    bench.now = epoch(row["ts"])
    write_state(store, il.EYES_STATE,
                {"looks_today": 12, "last_look_at": iso(bench.now - 1.0), "last_gist": "x",
                 il.EYES_LOOKS: [{"at": bench.now - 2.0}, {"at": bench.now - 1.0}]},
                writer="test")
    await bench.faculty.mull()

    assert bench.pi.calls == 0 and bench.tier_b.sent == []
    (pass_row,) = [r for r in bench.rows() if "run_id" in r]
    assert pass_row["trigger"] == "arrival"
    eyes = dict(pass_row["eyes"])
    assert eyes.pop("pressure") > il.EYES_EVENT_WANT
    assert eyes == {"looked": False, "habituated": False, "blind": False, "gist": None,
                    "skipped": il.EYES_SKIP_PRESSURE}
    assert bench.faculty.eyes_counts["held"] == 1
    assert bench.faculty.eyes_counts["blind"] == 0


# ---------------------------------------------------- it is not the greeting


@pytest.mark.asyncio
async def test_an_arrival_pass_greets_nobody_and_touches_no_greeting_state(store):
    """No `wake` row, no `turns` row in the robot's session, and
    `state.mind.presence_wakes` byte-for-byte untouched: the greeting is
    `mind_presence`'s."""
    bench = Bench(store)
    await tick(bench)
    row = arrive(store)
    write_state(store, presence.CURSOR_STATE,
                {"last_id": int(row["id"]) - 1, "at": row["ts"]},
                writer=presence.WRITER)
    before_cursor = store.get("state", state_key(presence.CURSOR_STATE))

    def wakes() -> list[Any]:
        out = []
        for r in store.query("ledger", order="id asc"):
            body = r["json"] if isinstance(r["json"], dict) else json.loads(r["json"])
            if body.get("event") == "wake":
                out.append(r["id"])
        return out

    wakes_before = wakes()
    turns_before = [t["id"] for t in store.query("turns", order="id asc")]
    bench.now = epoch(row["ts"])
    got = await bench.faculty.mull()
    assert got["trigger"] == il.TRIGGER_ARRIVAL

    assert wakes() == wakes_before
    new_turns = [t for t in store.query("turns", order="id asc")
                 if t["id"] not in turns_before]
    #: The pass's own thinking is turns in the INNER LIFE's session (every
    #: pass, since 181); nothing lands in the robot's conversation.
    assert new_turns, "the pass ran through the engine"
    assert {str(t["session_id"]) for t in new_turns} == {deliver.PROPOSER_SESSION}
    assert store.get("state", state_key(presence.CURSOR_STATE)) == before_cursor


@pytest.mark.asyncio
async def test_the_arming_keeps_the_last_thought_on_the_shared_row(store):
    """`state.mind.inner_life` carries the cursor AND `last_thought` (330).
    An arrival arming rewrites the row; the thought must survive it."""
    bench = Bench(store)
    write_state(store, il.STATE, {"armed": {}, "levels": {},
                                  "seen": {"arrival_ts": ""}}, writer="test")
    row = arrive(store)
    kept = il.note_thought(store, "An older thought of mine.",
                           trigger="quiet_pressure", now=epoch(row["ts"]) - 60.0)
    await tick(bench, epoch(row["ts"]))
    assert armed(store).get(il.TRIGGER_ARRIVAL) == "arrival:Ryan"
    assert cursor(store)[il.LAST_THOUGHT] == kept


# ------------------------------------------------------------ the tables


def test_the_trigger_table_order_and_the_eyes_events_are_pinned():
    assert il.TRIGGER_ARRIVAL == "arrival"
    #: Brief 380 returned `scene_change` third, after the arrival.
    #: Brief 457 put the subconscious's mull after expectation.
    assert il.TRIGGERS == (il.TRIGGER_ENDED, il.TRIGGER_ARRIVAL,
                           il.TRIGGER_SCENE, il.TRIGGER_EXPECTATION,
                           il.TRIGGER_SUBCONSCIOUS,
                           il.TRIGGER_BRIEFING, il.TRIGGER_QUIET)
    assert il.EYES_EVENT_TRIGGERS == (il.TRIGGER_SCENE, il.TRIGGER_ARRIVAL)


def test_priority_ended_over_arrival_over_expectation():
    r = il.Readings()
    both = {"armed": {il.TRIGGER_ENDED: "x", il.TRIGGER_ARRIVAL: "arrival:Ryan",
                      il.TRIGGER_EXPECTATION: "k@1.000"}}
    assert il.choose_trigger(r, both, now=0.0).kind == il.TRIGGER_ENDED
    del both["armed"][il.TRIGGER_ENDED]
    assert il.choose_trigger(r, both, now=0.0).kind == il.TRIGGER_ARRIVAL


@pytest.mark.asyncio
async def test_health_counts_the_arrival_among_the_trigger_counters(store):
    bench = Bench(store)
    await tick(bench)
    row = arrive(store)
    bench.now = epoch(row["ts"])
    await bench.faculty.mull()
    triggers = bench.loop.health()["inner_life"]["triggers"]
    assert set(triggers) == set(il.TRIGGERS)
    assert triggers[il.TRIGGER_ARRIVAL] == 1
    assert sum(triggers.values()) == 1
