"""Task 219 step 4(b): ONE reader of `state.room_now`, with ONE age bound.

WHAT THIS FILE EXISTS TO PIN, from the ruling of 2026-10-17 22:12Z: "the
stale-room reader is `presence.py:576-592` `read_room`, which checks no age at
all, so a frozen room row reads as PRESENCE; `gates.read_room` is a second
spelling of the same reader, also unbounded, while `gates.py:541-561` reads
stale as blind and `:564+` as one person: three answers."

THE SHAPE OF THE REPAIR, and why it is not "make a stale row read as nobody
there". A stale row is not an absence -- it is a true statement about an earlier
instant -- so the repair is ONE arithmetic (`gates.room_age`) and ONE declared
bound (`gates.ROOM_MAX_AGE_S`, derived from perception's own cadence), with each
consumer's reading of a stale row kept as it was and WRITTEN DOWN where it is
made. `presence_decision`'s fail-open and `n_present_from`'s solo 1 are
deliberate and this file asserts they did not move.

WHAT MAKES EACH TEST HERE FAIL is stated on the test, because a green that
nobody read the failure path of is a green that means nothing.
"""

from __future__ import annotations

import ast
import datetime as dt
import pathlib
import time
from typing import Any

import pytest
from brain.mind_loop import presence
from brain.row_keys import (
    GIST_PEOPLE_IN_FRAME,
    ROOM_GIST,
    ROOM_STATE_KEY,
    ROSTER_STATUS_UNKNOWN_STABLE,
)
from brain.store import Store
from brain.turn import gates
from perception.ingest_head import FrameSlot
from perception.people import PeopleModel, PersonEntity, PersonsStage
from perception.room import RoomStage

from perception import gist as gist_mod
from perception import ingest_head as ingest_mod
from perception import room as room_mod
from perception import track as track_mod

#: Wall clock, like `test_presence_name_ask`: the row's `ts` is a wall stamp and
#: a frozen `now` would make every fixture decades old.
NOW = time.time()

#: One monotonic reading, the way a tick takes one.
MONO = 5000.0

#: The pid on the 2026-10-04 asks, carried through so the fixture and the
#: incident are the same sequence.
PID = "450ed9"


def _iso(wall: float) -> str:
    return dt.datetime.fromtimestamp(wall, dt.UTC).strftime(
        "%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as opened:
        yield opened


class Sink:
    """Perception's two store legs onto a real `Store`, as the socket puts them."""

    def __init__(self, store: Store) -> None:
        self.store = store

    def append(self, value: dict[str, Any], *, writer: str = room_mod.WRITER) -> None:
        self.store.append("ledger", {"source": "perception", "json": value},
                          writer=writer)

    def set(self, table: str, key: str, value: dict, *, writer: str) -> None:
        self.store.set(table, key, value, writer=writer)


# ======================================================================
# the fixtures, BUILT THROUGH PERCEPTION'S OWN WRITER
# ======================================================================
#
# A hand-written room dict is how a field gets omitted and a red gets blamed on
# the code. Every payload below comes out of `RoomStage.payload`, the function
# that writes the live row, so a key perception adds later is a key these
# fixtures have.


def _gist(*, frame_wall: float, count_line: str | None = "people_in_frame: 2"):
    raw = "A man sits at a desk." + (f"\n{count_line}" if count_line else "")
    answer = gist_mod.parse_answer(raw)
    result = gist_mod.GistResult(
        ts=_iso(frame_wall), text=answer.text, ok=True, tier="b",
        activity=answer.activity, interruptible=answer.interruptible,
        activity_raw=answer.activity_raw, people_in_frame=answer.people_in_frame,
    )
    stage = gist_mod.GistStage(None, clock=lambda: MONO, start=False,
                               yield_to_speech=False, onset_enabled=False)
    stage.last_good, stage.last_good_at = result, MONO
    return stage


def _people(*, ryan_in_view: bool = False) -> PeopleModel:
    """His own face under a fresh anon key, and `id:Ryan` inside the linger."""
    people = PeopleModel()
    people.entities[f"anon:{PID}"] = PersonEntity(
        key=f"anon:{PID}", track_id="t1", first_seen=MONO - 25.0, last_seen=MONO,
        pid=PID, status=ROSTER_STATUS_UNKNOWN_STABLE, confidence=0.9,
        bbox=(100.0, 100.0, 300.0, 400.0))
    seen = MONO if ryan_in_view else MONO - 120.0
    people.entities["id:Ryan"] = PersonEntity(
        key="id:Ryan", track_id="t0", first_seen=MONO - 600.0, last_seen=seen,
        identity="Ryan", pid="d03af7", status=track_mod.STATUS_KNOWN,
        bbox=(600.0, 100.0, 800.0, 400.0))
    people.identity_last_seen["Ryan"] = seen
    return people


def room_payload(*, wall: float, count_line: str | None = "people_in_frame: 2",
                 ryan_in_view: bool = False) -> dict[str, Any]:
    """`state.room_now`'s payload as `RoomStage` writes it, stamped at `wall`."""
    people = _people(ryan_in_view=ryan_in_view)
    stage = RoomStage(PersonsStage(faces=None, people=people), store=None,
                      entities=False, gist=_gist(frame_wall=wall,
                                                 count_line=count_line),
                      wall=lambda: wall)
    slot = FrameSlot(frame=None, fresh=True, age_s=0.1, camera="ok", camera_ok=True,
                     dark_s=0.0, frozen_s=0.0)
    return stage.payload(slot, people.snapshot(MONO), mono=MONO, wall=wall)


def write_room(store, payload: dict[str, Any]) -> None:
    store.set("state", ROOM_STATE_KEY, {"json": payload}, writer=room_mod.WRITER)


#: 61 s old: SIX missed heartbeats, well past `ROOM_MAX_AGE_S` (10.07 s), just
#: past the presence gate's 60 s, and well INSIDE the floor gate's 90 s and the
#: name-ask's 120 s fold bound. That gap is the whole defect, so the fixture
#: sits in it rather than at some age no window disagrees about.
#:
#: NOT 60.0, which sat ON the presence gate's boundary (`age <= fresh_s` is
#: fresh): perception's `_iso` rounds the wall to the microsecond and then
#: truncates to the millisecond, so a stamp of `NOW - 60.0` parses back up to
#: half a microsecond LATE whenever NOW's sub-millisecond digits are >= 999.5
#: us (and exactly 60.0 when they are zero), the age reads <= 60 s and the gate
#: says "present". It failed once in a full `make test` on gx10-2 for exactly
#: that; `test_the_stale_fixture_is_not_on_the_ts_quantum` pins the NOW. One
#: whole second clears the 1 ms quantum by three orders and keeps the
#: refusal's `f"{age:.0f}s old"` an integer that names this constant.
STALE_AGE_S = 61.0

#: A NOW that put a `NOW - 60.0` stamp on the fresh side of the 60 s gate:
#: sub-ms digits 999.6 us round up to the next millisecond in `_iso`.
FUSE_NOW = 1793000000.1239996

#: The contract's `ts` resolution: "UTC ISO 8601 with milliseconds".
TS_QUANTUM_S = 0.001


# ======================================================================
# 1. the bound, derived from perception's cadence and held to it
# ======================================================================


def test_the_transcribed_cadence_is_perceptions_own():
    """FAILS IF: either transcribed number drifts from the perception constant
    it is a copy of. `brain` cannot import `perception` (two packages, two
    venvs), so the numbers are copied, and this test -- where both packages
    import -- is the only thing holding them together. The same bargain
    `body/gaze_relay.py` takes, and the drift it caught on 2026-09-16 is why it
    asserts EQUALITY and not `>=`.
    """
    assert gates.PERCEPTION_ROOM_HEARTBEAT_S == room_mod.HEARTBEAT_S
    assert gates.PERCEPTION_MAX_PULL_HZ == ingest_mod.MAX_PULL_HZ


def test_the_bound_is_two_heartbeats_and_a_tick_and_not_a_round_number():
    """FAILS IF: the bound stops being derived -- if someone types 10.0, or 15,
    or anything that is not two publish heartbeats plus one tick period. The
    reasoning is in the constant's comment; this is the arithmetic.

    Perception publishes this row at least once per `HEARTBEAT_S`, so a row
    older than two heartbeats means ~140 consecutive ticks published nothing.
    """
    assert gates.ROOM_MAX_AGE_S == (
        2.0 * gates.PERCEPTION_ROOM_HEARTBEAT_S + 1.0 / gates.PERCEPTION_MAX_PULL_HZ
    )
    assert gates.ROOM_MAX_AGE_S == pytest.approx(10.0667, abs=1e-4)


def test_the_bound_is_tighter_than_every_window_this_row_is_read_against():
    """FAILS IF: the one bound is ever widened past a gate window, which would
    mean a consumer reading content this bound had already called stale.

    The ordering is the finding, not a decoration: 10.07 s < 60 s < 90 s <
    120 s. Three windows existed before step 4(b) and NONE of them was
    perception's cadence, which is why a 60 s-old row -- six missed heartbeats,
    a perception that has plainly stopped -- was inside all three.
    """
    assert gates.ROOM_MAX_AGE_S < gates.VOICE_PRESENCE_FRESH_S
    assert gates.VOICE_PRESENCE_FRESH_S < gates.FLOOR_N_PRESENT_FRESH_S
    assert gates.FLOOR_N_PRESENT_FRESH_S < presence.CONFIRM_MAX_FRAME_AGE_S
    assert STALE_AGE_S > gates.ROOM_MAX_AGE_S
    #: strictly past the presence window, by more than the `ts` quantum
    #: (1 ms), and strictly inside the floor gate's: the gap the row sits in
    assert STALE_AGE_S - TS_QUANTUM_S > gates.VOICE_PRESENCE_FRESH_S
    assert STALE_AGE_S + TS_QUANTUM_S < gates.FLOOR_N_PRESENT_FRESH_S
    assert STALE_AGE_S + TS_QUANTUM_S < presence.CONFIRM_MAX_FRAME_AGE_S


# ======================================================================
# 2. ONE reader: the census, by dataflow and not by name
# ======================================================================

#: EVERY READ OF `state.room_now` IN `brain/`, DECLARED. Each entry is
#: `(file, enclosing function)` and each is here with a reason in
#: `gates.read_room`'s own docstring. The census is taken on the DATAFLOW --
#: a `.get("state", <room_now>)` call, whatever the enclosing function is
#: called -- because a census keyed on the name `read_room` is exactly the
#: search that would have returned "one reader" while four others sat in the
#: tree under other names.
DECLARED_ROOM_READS = {
    ("brain/turn/gates.py", "read_room"),
    ("brain/mind_loop/residents.py", "present_now"),
    ("brain/social/scene.py", "SceneTask.compute"),
    ("brain/social/scene.py", "SceneTask.read"),
}


def _room_reads() -> set[tuple[str, str]]:
    root = pathlib.Path(gates.__file__).resolve().parents[1]

    def key_of(node: ast.AST) -> str | None:
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return node.value
        if isinstance(node, ast.Name):
            return node.id
        if isinstance(node, ast.Attribute):
            return node.attr
        return None

    found: set[tuple[str, str]] = set()
    for path in sorted(root.rglob("*.py")):
        rel = "brain/" + str(path.relative_to(root))
        tree = ast.parse(path.read_text())

        class V(ast.NodeVisitor):
            def __init__(self, where: str = rel) -> None:
                self.stack: list[str] = []
                self.where = where

            def visit_ClassDef(self, node):            # noqa: N802
                self.stack.append(node.name)
                self.generic_visit(node)
                self.stack.pop()

            def visit_FunctionDef(self, node):         # noqa: N802
                self.stack.append(node.name)
                self.generic_visit(node)
                self.stack.pop()

            visit_AsyncFunctionDef = visit_FunctionDef

            def visit_Call(self, node):                # noqa: N802
                fn = node.func
                if (isinstance(fn, ast.Attribute) and fn.attr == "get"
                        and len(node.args) == 2
                        and key_of(node.args[0]) == "state"
                        and key_of(node.args[1]) in {"room_now", "ROOM_STATE_KEY"}):
                    found.add((self.where, ".".join(self.stack) or "<module>"))
                self.generic_visit(node)

        V().visit(tree)
    return found


def test_the_two_spellings_are_one_reader_and_no_third_appears_in_the_brain():
    """FAILS IF: a function in `brain/` reads `state.room_now` for itself and is
    not on the declared list -- including if `presence.read_room` comes back.

    The assertion is EQUALITY against the declared set, so it fails in both
    directions: a new reader, and a declared one quietly deleted. The failure
    message prints what the pattern matched, because a census that reports only
    a count has told nobody which population it counted.
    """
    found = _room_reads()
    assert found == DECLARED_ROOM_READS, (
        f"matched: {sorted(found)}\ndeclared: {sorted(DECLARED_ROOM_READS)}")
    #: And the second spelling by NAME is gone from the module that held it.
    assert not hasattr(presence, "read_room"), (
        "mind_loop/presence.read_room is the second spelling step 4(b) removed")


@pytest.mark.asyncio
async def test_the_wake_drain_calls_the_one_reader_and_not_a_sibling(store,
                                                                    monkeypatch):
    """FAILS IF: `mind_loop/loop.py` stops routing through `gates.read_room`.

    Asserted by REPLACING that function and DRIVING THE REAL DRAIN until the
    call arrives -- a dataflow fact. An arm that only checked an import, or that
    the module object is the gates module, would pass over a drain that had
    quietly grown its own read; this one cannot, because the recorder is the
    only thing that can produce the row the refusal below is made from.
    """
    from brain.mind_loop import loop as loop_mod
    from brain.mind_loop.loop import MindConfig, MindLoop

    calls: list[Any] = []
    payload = room_payload(wall=NOW - STALE_AGE_S, ryan_in_view=True)

    def recorder(got):
        calls.append(got)
        return payload

    monkeypatch.setattr(loop_mod.gates_mod, "read_room", recorder)
    assert loop_mod.gates_mod is gates

    #: one dwell wake, written through perception's own sink
    from perception import persons as persons_mod
    wake = persons_mod.Wake(pid=PID, dwell_s=20.1, at=MONO)
    room_mod.LedgerWakeSink(Sink(store)).deliver(PersonsStage._wake_row(wake))

    loop = MindLoop(
        store=store, gateway=None, engine=None,
        config=MindConfig(enabled=True, presence_wakes=True, intent_enabled=False,
                          presence_confirm=True),
        clock=lambda: NOW)
    presence.save_cursor(store, now=NOW, last=0, enabled=True)
    result = await loop.tick_presence()

    assert calls, "the drain never reached gates.read_room"
    assert calls == [store]
    #: and the row the recorder handed back is the row the rule judged: the
    #: refusal names the row's age, which only this payload can produce
    assert result["consumed"] == 1
    rows = [r["json"] for r in store.query("ledger",
                                           where={"writer": presence.WRITER},
                                           order="id asc")
            if (r["json"] or {}).get("event") == "wake_delivered"]
    assert len(rows) == 1
    assert rows[0]["spoke"] is False
    assert rows[0]["why"] == f"unconfirmed: room row {STALE_AGE_S:.0f}s old"


# ======================================================================
# 3. A STALE ROW, through the one reader, consumer by consumer
# ======================================================================


def test_a_stale_row_at_each_consumer(store):
    """EVERY CONSUMER'S STATED READING OF A STALE ROW, ASSERTED PER CONSUMER.

    FAILS IF: any consumer's reading of a 61 s-old row changes -- the two
    deliberate fail-opens being WIDENED or TIGHTENED is a red here, which is
    the point: step 4(b) must not have moved them, and a later task must not
    move them by accident.
    """
    #: `ryan_in_view=True` ON PURPOSE, and it is the reverse-apply probe that
    #: demanded it. With him out of view the row's OWN occupancy is 1, and
    #: `n_present_from` returning 1 below would have been true whether the
    #: blind fallback fired or not -- an arm indistinguishable from one that
    #: cannot fail. In view, the row says 2 and the fallback's 1 is a reading
    #: only the fallback can produce.
    payload = room_payload(wall=NOW - STALE_AGE_S, ryan_in_view=True)
    write_room(store, payload)
    assert gates._count(payload.get("people")) + gates._unknowns(payload) == 2

    # the one READ is still unbounded, on purpose: a stale row is not absence
    read = gates.read_room(store)
    assert read == payload
    assert read is not None

    # the one BOUND says so, and says how old
    age = gates.room_age(read, NOW)
    assert age.why == "stale"
    assert age.fresh is False
    assert age.age_s == pytest.approx(STALE_AGE_S, abs=1.5)

    # 1. the record (`GateStack._room_seen` makes this same comparison)
    assert gates.room_age(read, NOW,
                          max_age_s=gates.FLOOR_N_PRESENT_FRESH_S).fresh is True

    # 2. the presence gate: BLIND, fail-open, respond
    assert gates.presence_decision(
        read, NOW, fresh_s=gates.VOICE_PRESENCE_FRESH_S) == (True, "daemon-stale")

    # 3. the floor gate's occupancy: the solo bypass, and NOT the row's count.
    #    The second line is the discriminator: the SAME row read against the
    #    floor gate's own 90 s window is inside it, so it answers 2 -- which is
    #    what makes the 1 above the blind fallback and not an occupancy.
    assert gates.n_present_from(read, NOW, fresh_s=gates.ROOM_MAX_AGE_S) == 1
    assert gates.n_present_from(
        read, NOW, fresh_s=gates.FLOOR_N_PRESENT_FRESH_S) == 2

    # 4. gaze: missing data never punishes
    assert gates.gaze_on_robot(read, "ryan", NOW) is False

    # 5. the name-ask: REFUSED, naming the row's age. This is the consumer step
    #    4(b) changed, and the only one where stale is read as a refusal.
    verdict = presence.name_ask_allowed(read, pid=PID, now_wall=NOW)
    assert verdict.allow is False
    assert verdict.why.startswith("room row ")
    assert f"{STALE_AGE_S:.0f}s old" in verdict.why


def test_the_stale_fixture_is_not_on_the_ts_quantum():
    """FAILS IF: the stale fixture moves back onto the presence gate's 60 s
    boundary, where its verdict depends on NOW's sub-millisecond digits.

    `FUSE_NOW` is a NOW that did it: at 60.0 the stamp's millisecond rounding
    lands the age a hair UNDER 60 s and the gate reads the row fresh. The first
    assertion shows the boundary really is a fuse at that NOW (so this test is
    about a reachable state); the rest are the per-consumer readings at
    `STALE_AGE_S`, and must hold there as at any NOW.
    """
    on_edge = room_payload(wall=FUSE_NOW - gates.VOICE_PRESENCE_FRESH_S)
    edge_age = gates.room_age(on_edge, FUSE_NOW,
                              max_age_s=gates.VOICE_PRESENCE_FRESH_S)
    assert edge_age.age_s < gates.VOICE_PRESENCE_FRESH_S and edge_age.fresh
    assert gates.presence_decision(
        on_edge, FUSE_NOW, fresh_s=gates.VOICE_PRESENCE_FRESH_S) == (True, "present")

    payload = room_payload(wall=FUSE_NOW - STALE_AGE_S, ryan_in_view=True)
    assert gates.presence_decision(
        payload, FUSE_NOW, fresh_s=gates.VOICE_PRESENCE_FRESH_S) == (
        True, "daemon-stale")
    assert gates.room_age(payload, FUSE_NOW,
                          max_age_s=gates.FLOOR_N_PRESENT_FRESH_S).fresh is True
    assert gates.n_present_from(
        payload, FUSE_NOW, fresh_s=gates.FLOOR_N_PRESENT_FRESH_S) == 2
    verdict = presence.name_ask_allowed(payload, pid=PID, now_wall=FUSE_NOW)
    assert verdict.why == f"room row {STALE_AGE_S:.0f}s old"

    # and at every sub-millisecond phase of NOW, not only the pinned one: the
    # stamp is written by perception's own `_iso`, the writer of the live row
    for us in range(1000):
        now = FUSE_NOW - 0.0009996 + us * 1e-6
        row = {"ts": room_mod._iso(now - STALE_AGE_S)}
        age = gates.room_age(row, now, max_age_s=gates.VOICE_PRESENCE_FRESH_S)
        assert age.fresh is False, (now, row)


def test_a_stale_rows_name_ask_refusal_is_numbers_and_fixed_phrases_only():
    """FAILS IF: the refusal's `why` ever carries a name, a roster key or any
    part of a model answer -- it is written to the `wake_delivered` row and read
    out of the store, and `NameAsk`'s own docstring forbids words.
    """
    payload = room_payload(wall=NOW - STALE_AGE_S)
    why = presence.name_ask_allowed(payload, pid=PID, now_wall=NOW).why
    assert "Ryan" not in why and PID not in why and "desk" not in why
    assert why == f"room row {STALE_AGE_S:.0f}s old"


def test_a_row_with_no_readable_ts_is_its_own_refusal():
    """FAILS IF: an unstamped row is read as fresh (or as 0 s old). A row that
    does not say when it was taken is not evidence about now, and `no-ts` is a
    distinct `why` from `stale` so a reader can tell the two apart.
    """
    payload = dict(room_payload(wall=NOW))
    payload["ts"] = "not a timestamp"
    age = gates.room_age(payload, NOW)
    assert age.why == "no-ts"
    assert age.age_s is None and age.fresh is False
    assert presence.name_ask_allowed(payload, pid=PID, now_wall=NOW).why == (
        "room row has no readable ts")
    # the two gates keep their own older spellings of the same refusal
    assert gates.presence_decision(payload, NOW, fresh_s=60.0) == (
        True, "no-perception")
    assert gates.n_present_from(payload, NOW, fresh_s=60.0) == 1


# ======================================================================
# 4. A FRESH ROW: nothing changed
# ======================================================================


def test_a_fresh_row_reads_exactly_as_it_did(store):
    """FAILS IF: the one bound leaks into a fresh row's reading anywhere -- if
    `presence_decision` stops saying `present`, if `n_present_from` stops
    returning the row's own count, or if the name-ask stops reaching its own
    rule and starts refusing on the row's age.

    This is the arm that makes the stale arm mean something: without it, a
    reader that refused EVERYTHING would pass every assertion above.
    """
    payload = room_payload(wall=NOW - 1.0, ryan_in_view=True)
    write_room(store, payload)
    read = gates.read_room(store)
    assert read is not None

    age = gates.room_age(read, NOW)
    assert age.why == "fresh" and age.fresh is True
    assert age.age_s == pytest.approx(1.0, abs=1.5)

    assert gates.presence_decision(
        read, NOW, fresh_s=gates.VOICE_PRESENCE_FRESH_S) == (True, "present")
    #: the row's OWN count, not the blind 1
    assert gates.n_present_from(read, NOW, fresh_s=gates.ROOM_MAX_AGE_S) == (
        gates._count(read.get("people")) + gates._unknowns(read))
    assert gates.n_present_from(read, NOW, fresh_s=gates.ROOM_MAX_AGE_S) >= 2

    #: and the name-ask gets past the row's age to its own rule, whose answer
    #: here is the 2026-10-04 refusal -- a refusal with a DIFFERENT reason,
    #: which is how we know the row bound was not what produced it
    verdict = presence.name_ask_allowed(read, pid=PID, now_wall=NOW)
    assert not verdict.why.startswith("room row ")
    assert read[ROOM_GIST][GIST_PEOPLE_IN_FRAME] == 2


def test_a_fresh_row_can_still_ALLOW_an_ask(store):
    """FAILS IF: step 4(b)'s row bound closed the gate for everybody -- a rule
    that can only refuse is indistinguishable from a rule that is switched off.

    Two in frame against one identity the room model holds, on a row one second
    old: the one shape this rule is supposed to allow.
    """
    payload = room_payload(wall=NOW - 1.0, ryan_in_view=True)
    verdict = presence.name_ask_allowed(payload, pid=PID, now_wall=NOW)
    assert verdict.allow is True, verdict.why
    assert verdict.people_in_frame == 2 and verdict.identified == 1


# ======================================================================
# 5. the reverse-apply, stated
# ======================================================================


def test_the_pre_fix_reading_of_this_exact_row_is_recorded():
    """THE LIVE DEFECT, AND WHAT THE PRE-FIX TREE DOES WITH THIS FIXTURE.

    Measured against `task-219-step4a` (the parent commit) with a separate
    checkout and a cleared `__pycache__`, not by mutating this one:

      * `brain.mind_loop.presence.read_room` EXISTS there -- the second
        spelling -- so `test_the_two_spellings_are_one_reader...` is red.
      * `name_ask_allowed` on the 60 s-old payload above returns
        `allow=True, why="2 in frame, 1 identified"`: the frozen census is
        served as current and the robot asks a man who has been standing there
        for a minute what his name is. That is the ruling's "a frozen row reads
        as PRESENCE", in one row.
      * `gates.room_age` and `gates.ROOM_MAX_AGE_S` do not exist there at all.

    FAILS IF: nothing -- this is the record of a measurement, kept beside the
    arms it explains. The measurement itself is in results 219; what is
    asserted here is only that the fixture which produced it still produces a
    row the fix refuses, so the record stays about a reachable state.
    """
    payload = room_payload(wall=NOW - STALE_AGE_S, ryan_in_view=True)
    #: the pre-fix inputs, unchanged: the fold is INSIDE its own 120 s bound and
    #: the frame count really does exceed the census, so every other clause of
    #: the rule passes and only the row's age refuses it
    assert payload[ROOM_GIST][GIST_PEOPLE_IN_FRAME] == 2
    assert len(payload["identity_states"]) == 1
    fold_age = NOW - presence.epoch(payload[ROOM_GIST]["ts"])
    assert fold_age < presence.CONFIRM_MAX_FRAME_AGE_S
    assert presence.name_ask_allowed(payload, pid=PID, now_wall=NOW).allow is False
