"""Brief 284: an object the robot saw before its restart is not new.

Ryan, 2026-10-25, in his own session: *"I'm still seeing a bunch of object
curiosities in the console"*.

THE FAULT 277 LEFT. `Moment._label_last_seen` is process memory. 277 seeds it
from the FIRST ROOM PAYLOAD after boot, which covers everything standing in
the room at that instant and nothing else -- so a label that had stepped out
of the room minutes before the restart comes back absent from the map, takes
the `last is None` branch, and arms as a novelty. Measured by gx10-1 on
2026-10-25: the `mouse` arm at 18:20:08Z fired 8.46 s after the brain
restarted at 18:20:00Z, for a label that had been in the room until 18:16:32Z
-- a 216 s gap against `VIEW_NEW_AFTER_S` of 10,578.2 s. The `lamp_base` arm
at 18:11:55Z, on the same brain, was genuine (a 60,158 s gap) and must stay.

THE REPAIR, AND WHERE IT COMES FROM. `perception/tick.py` already cures
exactly this on the PERSON path -- `identity_seed`, from `entities.last_seen`
on the `id:<name>` rows, "so the first sighting after a restart is not a
return". The object path gets the same seed from the same table: the
`kind='object'` rows, folded to a max per LABEL, read once on the first tick.

STEP 2: THE ACTIVITY MEETS THE SAME PREDICATE. 277 put `new_to_the_room`
inside the object loop only, so the 7 `view.activity` arms never met it and an
activity that flips back and forth re-armed every time (gx10-1's census:
`idle` 451 arming events, `desk` 332, `unknown` -- the gist's own "could not
tell" -- 114).

**THE `entities` FIXTURE IS BUILT BY CALLING THE WRITER**, `perception.objects
.ObjectsStage`, through a real `brain.store.Store`. The column this seed turns
on (`last_seen`, an ISO wall stamp of the SIGHTING and not of the write) is
computed inside `entity_rows()`; a fixture that spelled the row by hand would
pin this file's idea of that column instead of perception's.
"""

from __future__ import annotations

import datetime as _dt
from typing import Any

import pytest
from brain.social.moment import (
    VIEW_NEW_AFTER_S,
    VIEW_SEED_SCAN,
    interesting_view,
    seed_label_last_seen,
)
from brain.store import Store

#: THE DOUBLES ARE THE PERCEPTION SUITE'S OWN, imported and not retyped: a
#: second copy of a stand-in detector is a second speller of what perception
#: thinks a detection is, and this file's subject is the column its stage
#: writes. `tests/contract/test_console_curiosity_items.py` imports `auth`
#: across files the same way.
from tests.rules.test_perception_part_d import _det, _Detector, _Faces, _slot

NEAR = 1.0       # inside VIEW_NEAR_DEG
#: Wall seconds. `pen` is seen first, `mouse` 20,000 s later, and the brain
#: restarts 216 s after that -- the measured gap of the `mouse` arm. Every
#: window below is derived from THESE, never from `now` and never from a
#: calendar date.
WALL_PEN = 1_790_000_000.0
MOUSE_AFTER_PEN_S = 20_000.0
WALL_MOUSE = WALL_PEN + MOUSE_AFTER_PEN_S
RESTART_AFTER_MOUSE_S = 216.0
WALL_BOOT = WALL_MOUSE + RESTART_AFTER_MOUSE_S


def test_the_two_gaps_this_file_is_built_on_sit_either_side_of_the_bound() -> None:
    """The fixture is only a fixture if its two gaps straddle the bound.

    A silent drift in `VIEW_NEW_AFTER_S` would otherwise turn both arms below
    into the same arm, green and meaningless.
    """
    assert RESTART_AFTER_MOUSE_S < VIEW_NEW_AFTER_S < MOUSE_AFTER_PEN_S


# --------------------------------------------------- the seed, off the writer


class _AsPerception:
    """A `brain.store.Store` with the shape PERCEPTION holds it in.

    `ObjectsStage` calls `store.append(value, writer=...)` with ONE positional
    -- the socket client's signature, not `Store.append(table, value, *,
    writer=...)`. The stage swallows the TypeError and logs, so a bare `Store`
    would work and would fill the run's log with a warning about a row this
    file is not testing. The ledger rows are perception's own subject
    (`tests/rules/test_perception_part_d.py`); `entities` is this one's.
    """

    def __init__(self, store: Store) -> None:
        self._store = store
        self.appended: list[dict[str, Any]] = []

    def set(self, table: str, key: str, value: dict, *, writer: str) -> None:
        self._store.set(table, key, value, writer=writer)

    def append(self, value: dict, *, writer: str) -> None:
        self.appended.append(value)


@pytest.fixture()
def store(tmp_path):
    #: NOT `hexapod.db`: that name is the live store's, and no file on this
    #: box may carry it.
    with Store.open(tmp_path / "moment-284.db") as made:
        yield made


def _see(store: Store, label: str, *, wall: float, clock: float) -> None:
    """Perception sees `label` at `wall`, through the production writer.

    Two ticks, because an object is admitted on its SECOND sighting
    (`OBJECT_ADMIT_TH` against `OBJECT_SIGHTING_BOOST`) and only an admitted
    object reaches `entity_rows()`. The etag moves between them or the stage
    takes the frame for the one it already processed.
    """
    import numpy as np

    from perception import objects as obj

    faces = _Faces(np.zeros((1080, 1920, 3), dtype=np.uint8))
    now = [clock]
    stage = obj.ObjectsStage(faces, detector=_Detector([_det(label, 960, 300)]),
                             store=_AsPerception(store), clock=lambda: now[0],
                             wall=lambda: wall, build=False, rehydrate=False)
    stage(_slot())
    now[0] += 1.0
    faces.last.etag = "second"
    stage(_slot())


def test_the_seed_reads_what_perceptions_writer_wrote(store) -> None:
    """The whole chain: the stage writes `entities`, the seed folds it.

    This is the arm that would catch a renamed column or a changed stamp
    meaning, because neither side of it is hand-written.
    """
    _see(store, "pen", wall=WALL_PEN, clock=0.0)
    _see(store, "mouse", wall=WALL_MOUSE, clock=MOUSE_AFTER_PEN_S)

    seeded, record = seed_label_last_seen(store, wall_now=WALL_BOOT)

    assert set(seeded) == {"pen", "mouse"}, record
    #: The stamp is the SIGHTING's wall instant, to the millisecond the ISO
    #: column keeps.
    assert seeded["pen"] == pytest.approx(WALL_PEN, abs=0.002)
    assert seeded["mouse"] == pytest.approx(WALL_MOUSE, abs=0.002)
    assert record["seeded"] == 2
    assert record["scanned"] >= 2 and record["capped"] is False
    assert record["error"] is None
    assert record["skipped"] == {"unparseable": 0, "in_the_future": 0,
                                 "no_label": 0}


def test_an_empty_store_seeds_zero_and_says_it_read_something(store) -> None:
    """Step 1's third case, and the instrument's own control.

    A zero here has to be distinguishable from a zero that never looked: the
    record carries `scanned` and `error`, so "nothing in the table" and "the
    table could not be read" are different readings.
    """
    seeded, record = seed_label_last_seen(store, wall_now=WALL_BOOT)

    assert seeded == {}
    assert record == {
        "seeded": 0, "scanned": 0, "capped": False, "error": None,
        "skipped": {"unparseable": 0, "in_the_future": 0, "no_label": 0},
        "labels": [],
        "why": record["why"],
    }


class _Rows:
    """A store answering `query` with rows handed to it. For the skip paths.

    The real store cannot hold an unparseable `last_seen` or one in the
    future: the column is written by `_iso()`, and `Store.set` would take a
    future stamp but only a clock that had stepped could produce one. The
    skips are real branches with no real fixture, so the double is the only
    way to drive them -- and it is a double of the READ, which is one method.
    """

    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self.rows = rows
        self.calls: list[tuple] = []

    def query(self, table, where=None, order=None, limit=None):
        self.calls.append((table, where, order, limit))
        return list(self.rows)


def _iso_at(epoch: float) -> str:
    """An ISO stamp of `epoch`, the way `perception/room.py:_iso` writes one.

    **NO CALENDAR LITERAL REACHES THIS FILE.** A date typed into a test is a
    fuse: it is true on the day it is written and a red suite some weeks
    later. Every stamp below is derived from the fixture's own wall
    constants.
    """
    return (_dt.datetime.fromtimestamp(epoch, _dt.UTC)
            .isoformat(timespec="milliseconds").replace("+00:00", "Z"))


def _row(label: str | None, last_seen: Any) -> dict[str, Any]:
    return {"key": f"obj:{label}:1", "kind": "object", "label": label,
            "last_seen": last_seen}


def test_an_unreadable_stamp_is_skipped_and_counted_never_seeded_at_the_epoch() -> None:
    """Fail CLOSED and SAY SO, which is `people.seed_identity_last_seen`'s rule.

    A stamp that will not parse must not seed the epoch: 1970 is 56 years of
    absence, which would make the label NEW -- the fault inverted and
    invisible. `moment._epoch` answers 0.0 for exactly this input, which is
    why the seed has its own parser.
    """
    rows = _Rows([_row("lamp", "not a stamp"), _row("kettle", None),
                  _row("shelf", _iso_at(WALL_MOUSE))])

    seeded, record = seed_label_last_seen(rows, wall_now=WALL_BOOT)

    assert set(seeded) == {"shelf"}
    assert seeded["shelf"] == pytest.approx(WALL_MOUSE, abs=0.002)
    assert record["skipped"]["unparseable"] == 2
    assert record["seeded"] == 1 and record["scanned"] == 3


def test_a_stamp_in_the_future_is_skipped_and_counted() -> None:
    """A clock that stepped, not a sighting that has not happened: this box
    had an NTP jump of 5 h 21 m on 2026-09-13, and a negative age would make
    a real return look like one."""
    rows = _Rows([_row("ghost", _iso_at(WALL_BOOT + 60.0)),
                  _row("mouse", _iso_at(WALL_MOUSE))])

    seeded, record = seed_label_last_seen(rows, wall_now=WALL_BOOT)

    assert set(seeded) == {"mouse"}
    assert record["skipped"]["in_the_future"] == 1


def test_a_row_with_no_label_is_skipped_and_counted() -> None:
    """The map's unit is the LABEL; a row that cannot name one cannot seed."""
    rows = _Rows([_row(None, _iso_at(WALL_MOUSE)),
                  {"key": "obj:x:1", "kind": "object",
                   "last_seen": _iso_at(WALL_MOUSE)}])

    seeded, record = seed_label_last_seen(rows, wall_now=WALL_BOOT)

    assert seeded == {}
    assert record["skipped"]["no_label"] == 2


def test_the_newest_sighting_of_a_label_wins_whatever_order_arrives() -> None:
    """One row per tracker KEY and one entry per LABEL, so the fold is a max.

    Asserted against rows handed in OLDEST FIRST: the `last_seen desc` order
    is the store's promise and this is the arm that does not rest on it.
    """
    rows = _Rows([_row("mouse", _iso_at(WALL_PEN)),
                  _row("mouse", _iso_at(WALL_MOUSE))])
    rows.rows[0]["key"] = "obj:mouse:1"
    rows.rows[1]["key"] = "obj:mouse:2"

    seeded, _record = seed_label_last_seen(rows, wall_now=WALL_BOOT)

    assert seeded["mouse"] == pytest.approx(WALL_MOUSE, abs=0.002)


def test_the_read_asks_for_the_object_rows_newest_first() -> None:
    """The query is the claim: a count whose population is not stated is the
    figure this project keeps being burnt by. `last_seen desc` is what makes
    the first hit per label the newest one."""
    rows = _Rows([])

    seed_label_last_seen(rows, wall_now=WALL_BOOT, scan=7)

    assert rows.calls == [("entities", {"kind": "object"}, "last_seen desc", 8)]


def test_a_capped_scan_says_so_rather_than_passing_for_the_population() -> None:
    rows = _Rows([_row(f"l{i}", _iso_at(WALL_MOUSE)) for i in range(5)])

    _seeded, record = seed_label_last_seen(rows, wall_now=WALL_BOOT, scan=3)

    assert record["capped"] is True
    assert record["scanned"] == 3


def test_a_store_that_cannot_be_read_seeds_nothing_and_names_the_reason() -> None:
    """Every state this had before the seed existed, said out loud.

    A `None` store, a double with no `query`, a socket that is down: the
    robot runs exactly as it did, and the record says which -- so a boot line
    reading "0 labels" can be told from one that never looked.
    """
    for store_like in (None, object()):
        seeded, record = seed_label_last_seen(store_like, wall_now=WALL_BOOT)
        assert seeded == {}
        assert "no query" in str(record["error"])

    class _Angry:
        def query(self, *_a, **_k):
            raise RuntimeError("the socket is down")

    seeded, record = seed_label_last_seen(_Angry(), wall_now=WALL_BOOT)
    assert seeded == {}
    assert record["error"] == "RuntimeError: the socket is down"


def test_the_scan_bound_is_above_the_measured_population() -> None:
    """662 object rows over 26 labels is gx10-1's own count
    (`perception/objects.py:_rehydrate_once`). A bound below it would lose
    labels silently, which is the arming direction."""
    assert VIEW_SEED_SCAN >= 662


# ------------------------------------------ the mouse, through the Moment


class Rig:
    """`Moment._interesting_view` against a store, as the tick calls it."""

    def __init__(self, moment: Any) -> None:
        self.moment = moment
        self.payload: dict[str, Any] | None = None

    def tick(self, payload: dict[str, Any] | None, *, now: float) -> tuple:
        self.payload = payload
        self.moment._wall = lambda: now          # noqa: SLF001
        return self.moment._interesting_view()   # noqa: SLF001


def _rig(monkeypatch, store_like: Any) -> Rig:
    from brain.social import moment as moment_mod

    made = moment_mod.Moment.__new__(moment_mod.Moment)
    made._store = store_like                      # noqa: SLF001
    made._room_seen = None                        # noqa: SLF001
    made._label_last_seen = {}                    # noqa: SLF001
    made._activity_last_seen = {}                 # noqa: SLF001
    made._labels_seeded = False                   # noqa: SLF001
    made._store_seeded = False                    # noqa: SLF001
    made.view_seed = None
    harness = Rig(made)
    monkeypatch.setattr("brain.turn.gates.read_room",
                        lambda _store: harness.payload)
    return harness


def room(*objects: dict[str, Any], activity: str | None = None) -> dict[str, Any]:
    payload: dict[str, Any] = {"objects": list(objects)}
    if activity is not None:
        payload["gist"] = {"activity": activity}
    return payload


def obj_at(label: str, *, key: str | None = None, at: float = NEAR) -> dict[str, Any]:
    """An object as `perception/room.py` builds it: the key is NOT the label."""
    return {"key": key or f"{label}-track-1", "label": label, "bearing_deg": at}


def test_THE_MOUSE_ARM_A_LABEL_SEEN_BEFORE_THE_RESTART_DOES_NOT_ARM(
        store, monkeypatch) -> None:
    """**THE ARM THAT IS RED ON THE PRE-FIX CODE**, and it is Ryan's case.

    `mouse` is in `entities` with a sighting 216 s before the boot and is NOT
    in the room at boot, so 277's first-payload seed cannot know about it.
    Before this landing the second payload took the `last is None` branch and
    armed `curiosity.view.object.mouse`; after it, the store's sighting is in
    the map and 216 s is inside the bound.
    """
    _see(store, "mouse", wall=WALL_MOUSE, clock=0.0)
    rig = _rig(monkeypatch, store)

    #: boot: the room holds a lamp and no mouse
    assert rig.tick(room(obj_at("lamp")), now=WALL_BOOT) == (False, None, None)
    #: and the mouse comes back into view 8 s later, as it did on the robot.
    #: **THIS ASSERTION IS THE DEFECT AND IT COMES FIRST**: the instrument
    #: check below it would otherwise be what reds on the pre-fix code, and a
    #: test that fails before it reaches its subject has not reproduced
    #: anything.
    assert rig.tick(room(obj_at("lamp"), obj_at("mouse")),
                    now=WALL_BOOT + 8.46) == (False, None, None)
    assert rig.moment.view_seed["seeded"] == 1, rig.moment.view_seed


def test_the_lamp_base_arm_survives_the_seed(store, monkeypatch) -> None:
    """The other half of the same evening: a label absent LONGER than the
    bound is still new. A fix that suppressed this would be a mute, not a
    repair -- `lamp_base` at 18:11:55Z had a 60,158 s gap.
    """
    _see(store, "lamp_base", wall=WALL_PEN, clock=0.0)
    rig = _rig(monkeypatch, store)

    rig.tick(room(obj_at("lamp")), now=WALL_BOOT)
    #: WALL_BOOT - WALL_PEN is 20,216 s, past the bound by its own arithmetic
    assert rig.tick(room(obj_at("lamp"), obj_at("lamp_base")),
                    now=WALL_BOOT + 8.46) == (True, "object", "lamp_base")


def test_an_empty_store_arms_exactly_as_it_did_before_this_landing(
        store, monkeypatch) -> None:
    """Step 1's third case through the production path: nothing seeded, so the
    first object to arrive after the boot payload is new."""
    rig = _rig(monkeypatch, store)

    assert rig.tick(room(), now=WALL_BOOT) == (False, None, None)
    assert rig.tick(room(obj_at("mug")), now=WALL_BOOT + 5.0) \
        == (True, "object", "mug")
    assert rig.moment.view_seed["seeded"] == 0


def test_the_seed_is_taken_once_and_on_the_first_tick_payload_or_not(
        store, monkeypatch) -> None:
    """A tick that finds no `room_now` must not leave the memory unseeded.

    277's seed hangs off the first PAYLOAD; this one hangs off the first
    TICK, because the store read needs no payload and a brain that boots
    before perception writes the row would otherwise run unseeded until the
    row appeared -- and then seed from a payload, which is 277's behaviour
    and the fault above.
    """
    _see(store, "mouse", wall=WALL_MOUSE, clock=0.0)
    rig = _rig(monkeypatch, store)

    assert rig.tick(None, now=WALL_BOOT) == (False, None, None)
    assert rig.moment.view_seed["seeded"] == 1
    assert rig.moment._labels_seeded is False      # noqa: SLF001

    #: the read is not taken again on the next tick, whatever it would say now
    rig.moment._store = _Rows([_row("ghost", _iso_at(WALL_MOUSE))])   # noqa: SLF001
    rig.tick(room(obj_at("lamp")), now=WALL_BOOT + 1.0)
    assert "ghost" not in rig.moment._label_last_seen   # noqa: SLF001


def test_a_moment_whose_store_cannot_be_read_still_ticks(monkeypatch) -> None:
    """The seed is a courtesy, never a dependency: a brain with no store
    socket behaves as it did before this landing rather than failing a tick.
    """
    rig = _rig(monkeypatch, object())

    assert rig.tick(room(obj_at("lamp")), now=WALL_BOOT) == (False, None, None)
    assert "no query" in str(rig.moment.view_seed["error"])


# ----------------------------------------------- step 2: the activity


def test_an_activity_the_room_held_inside_the_bound_arms_nothing(
        store, monkeypatch) -> None:
    """Step 2's fixture: an activity re-keyed within the gap.

    `desk` -> `eating` -> `desk`: the flip back is a CHANGE, which is all 277
    asked of it, and `desk` was the room's activity 40 s ago. Before this
    landing the flip back armed `curiosity.view.activity.desk` again; the
    census's `idle` 451 and `desk` 332 are what that costs over 42 days.
    """
    rig = _rig(monkeypatch, store)

    rig.tick(room(activity="desk"), now=WALL_BOOT)
    assert rig.tick(room(activity="eating"), now=WALL_BOOT + 20.0) \
        == (True, "activity", "eating")
    assert rig.tick(room(activity="desk"), now=WALL_BOOT + 40.0) \
        == (False, None, None)


def test_an_activity_gone_longer_than_the_bound_is_new_again(
        store, monkeypatch) -> None:
    """The same one-sided cost the object bound has: the predicate can only
    delay a RETURN, never suppress a first appearance."""
    rig = _rig(monkeypatch, store)

    rig.tick(room(activity="desk"), now=WALL_BOOT)
    rig.tick(room(activity="eating"), now=WALL_BOOT + 20.0)
    late = WALL_BOOT + 20.0 + VIEW_NEW_AFTER_S + 1.0
    assert rig.tick(room(activity="desk"), now=late) == (True, "activity", "desk")


def test_the_activity_map_is_stamped_from_the_payload_not_the_verdict(
        store, monkeypatch) -> None:
    """The map holds what the room REPORTED, including the activity that did
    not arm anything -- otherwise an activity that changed while the robot was
    looking elsewhere would read as never seen."""
    rig = _rig(monkeypatch, store)

    rig.tick(room(activity="desk"), now=WALL_BOOT)
    rig.tick(room(activity="eating"), now=WALL_BOOT + 20.0)

    assert rig.moment._activity_last_seen == {          # noqa: SLF001
        "desk": WALL_BOOT, "eating": WALL_BOOT + 20.0}


def test_the_two_memories_do_not_share_a_vocabulary(store, monkeypatch) -> None:
    """An object called `idle` must not answer the activity's question, and
    the other way round. Two maps, asserted as two."""
    rig = _rig(monkeypatch, store)

    rig.tick(room(obj_at("idle"), activity="desk"), now=WALL_BOOT)

    assert rig.moment._label_last_seen == {"idle": WALL_BOOT}       # noqa: SLF001
    assert rig.moment._activity_last_seen == {"desk": WALL_BOOT}    # noqa: SLF001


def test_with_no_activity_map_the_reader_refuses_as_it_does_for_objects() -> None:
    """The same fallback direction, for the same reason: an unbuilt memory
    must not re-open the thing it was built to close. 277's own arm for this
    asserted the opposite for the activity and is amended in its file.
    """
    assert interesting_view(room={"gist": {"activity": "cooking"}, "objects": []},
                            previous={"gist": {"activity": "desk"}, "objects": []},
                            label_last_seen={}, now=WALL_BOOT) \
        == (False, None, None)
    assert interesting_view(room={"gist": {"activity": "cooking"}, "objects": []},
                            previous={"gist": {"activity": "desk"}, "objects": []},
                            label_last_seen={}, activity_last_seen={},
                            now=WALL_BOOT) == (True, "activity", "cooking")
