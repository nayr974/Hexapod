"""BRIEF 702c: a thing known by a former name is not new to the room.

702b B's finding: the room line, the look-at route and the curiosity's
`thing_new` read the LIVE joins (`room_now.object_aliases`, an object's
`names`), but three readers still used the FIXED alias table:
`mind/labels.ALIASES` (the watch-term match, `mind.pursuit`), the brain's
`OBJECT_CLASS_ALIASES` (`console/perception_views._normalise_ref`, applied
before the live table) and `residents.label_held_before`'s exact label match
(the new-object curiosity's "held before" read). Each now reads the live
table and, for the held-before read, the thing's names: a thing held under a
FORMER NAME is not new to the room.

The reds were seen failing on 702b B's tree (10255d666). The guards: a truly
new thing still raises one curiosity, and the fixed aliases still resolve when
`room_now` carries no table. Every store is a `Store` on `tmp_path`; no test
reads `~/.local/state`.
"""

from __future__ import annotations

import time
from typing import Any

import pytest
from brain.console import perception_views as pv
from brain.social.moment import VIEW_NEW_AFTER_S
from brain.store import Store
from mind.common import epoch, iso

from brain import row_keys as bk
from mind import labels, residents

TZ = "UTC"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "test-702c.db") as handle:
        yield handle


def _entity(store, label: str, key: str | None = None) -> float:
    """One perception object row; returns its store-stamped birth (epoch)."""
    name = key or f"obj:{label}:1"
    store.set("entities", name, {"kind": "object", "label": label,
                                 "last_seen": iso(time.time()), "confidence": 0.9},
              writer="perception.objects")
    return float(epoch(store.get("entities", name)["ts"]))


def _moment(store, now: float, room: dict[str, Any] | None) -> Any:
    """`Moment._note_view`'s own state, as tests 444 and 449 build it, with the
    room payload the verdict was taken on (`_room_seen`)."""
    from brain.social import moment as moment_mod

    made = moment_mod.Moment.__new__(moment_mod.Moment)
    made._store = store              # noqa: SLF001
    made._view_noted = None          # noqa: SLF001
    made._wall = lambda: now         # noqa: SLF001
    made._room_seen = room           # noqa: SLF001
    made.curiosities_noted = 0
    return made


def _key(label: str) -> str:
    """The row `_arm_view` keys a glance on (`view.object.<label, dashed>`)."""
    return f"{residents.CURIOSITY_PREFIX}view.object.{label.replace('_', '-')}"


def _row(store, key: str) -> dict | None:
    got = store.get("state", key)
    return dict(got["json"]) if got else None


def _view(label: str, *, names: list[str] | None = None,
          aliases: dict[str, str] | None = None) -> dict[str, Any]:
    entry: dict[str, Any] = {"key": f"obj:{label}:9", "label": label, "bearing_deg": 0.0,
                             bk.ROOM_OBJECT_THING_NEW: True}
    if names is not None:
        entry[bk.ROOM_OBJECT_NAMES] = names
    room: dict[str, Any] = {"objects": [entry]}
    if aliases is not None:
        room[bk.ROOM_OBJECT_ALIASES] = aliases
    return room


# ======================================================================
# (1) THE HELD-BEFORE READ: residents.label_held_before
# ======================================================================


def test_a_thing_held_under_a_former_name_raises_no_curiosity(store):
    """RED on 10255d666: the read matched `desk_lamp` exactly, found no row,
    and minted "I haven't seen a desk_lamp in this room before." for the lamp
    the room has held for hours under its former name."""
    born = _entity(store, "lamp")
    sighting = born + VIEW_NEW_AFTER_S + 1.0
    room = _view("desk_lamp", names=["desk_lamp", "lamp"])
    _moment(store, sighting, room)._note_view(why="object", subject="desk_lamp")  # noqa: SLF001
    assert _row(store, _key("desk_lamp")) is None


def test_a_name_joined_to_a_former_one_raises_no_curiosity(store):
    """RED on 10255d666: the join (`room_now.object_aliases`) said the old
    name IS the new one, and the read never asked the table."""
    born = _entity(store, "model_rocket")
    sighting = born + VIEW_NEW_AFTER_S + 1.0
    room = _view("toy_airplane", names=["toy_airplane"],
                 aliases={"model_rocket": "toy_airplane"})
    _moment(store, sighting, room)._note_view(why="object", subject="toy_airplane")  # noqa: SLF001
    assert _row(store, _key("toy_airplane")) is None


def test_a_truly_new_thing_still_raises_one(store):
    """GUARD: no row under the name, its history or any alias of it."""
    born = _entity(store, "lamp")
    sighting = born + VIEW_NEW_AFTER_S + 1.0
    room = _view("kettle", names=["kettle"], aliases={"model_rocket": "toy_airplane"})
    _moment(store, sighting, room)._note_view(why="object", subject="kettle")  # noqa: SLF001
    row = _row(store, _key("kettle"))
    assert row is not None
    assert row["question"] == "I haven't seen a kettle in this room before."


def test_the_fixed_aliases_still_resolve_when_the_room_carries_no_table(store):
    """GUARD (and red on 10255d666 on this path): with no room table the fixed
    entries stand, so a screen the room held as `monitor` is not new."""
    born = _entity(store, "monitor")
    sighting = born + VIEW_NEW_AFTER_S + 1.0
    _moment(store, sighting, None)._note_view(why="object", subject="screen")  # noqa: SLF001
    assert _row(store, _key("screen")) is None
    assert labels.former_names("screen") == ("screen", "laptop", "monitor")


def test_the_held_before_read_takes_the_names_and_refuses_as_before(store):
    born = _entity(store, "lamp")
    at = born + VIEW_NEW_AFTER_S + 1.0
    assert residents.label_held_before(store, "desk_lamp", at) is False
    assert residents.label_held_before(store, "desk_lamp", at, names=("lamp",)) is True
    assert residents.label_held_before(store, "", at, names=("lamp",)) is None


# ======================================================================
# (2) THE WATCH-TERM MATCH: mind/labels (mind.pursuit)
# ======================================================================


def test_a_watch_term_matches_a_thing_under_its_joined_name(store):
    """RED on 10255d666: a thought watching for `model rocket` never met the
    `object.enter` of the thing the detector now calls `toy_airplane`, though
    the room's own table joins the two."""
    from mind import pursuit

    now = time.time()
    key = residents.arm_curiosity(store, now=now, faculty="test", kind=residents.KIND_LOOM,
                                  arm_id="loom-702c", question="Did the rocket move?",
                                  watch_terms=["model rocket"], refractory_s=60.0)
    born = float(_row(store, key)["last_touched_ts"])
    store.set("state", bk.ROOM_STATE_KEY, {"json": {
        "ts": iso(born), "objects": [],
        bk.ROOM_OBJECT_ALIASES: {"model_rocket": "toy_airplane"}}}, writer="perception.room")
    pursuit.tick(store, now=born, tz=TZ)
    store.append("ledger", {"source": "perception", "json": {
        "event": "object.enter", "key": "obj:toy_airplane:1", "label": "toy_airplane"}},
        writer="perception.objects")
    counts = pursuit.tick(store, now=born + 1.0, tz=TZ)
    assert counts["opportunities"] == 1


def test_the_normaliser_reads_the_live_table_and_keeps_the_fixed_one():
    live = {"model_rocket": "toy_airplane", "monitor": "display"}
    assert labels.same("model rocket", "toy_airplane", aliases=live)
    assert not labels.same("model rocket", "toy_airplane")
    assert labels.normalise("Monitor", aliases=live) == labels.normalise("display")
    #: GUARD: no table (None, or a room without objects: `{}`) is the fixed one.
    for none in (None, {}):
        assert labels.same("laptop", "monitor", aliases=none)
        assert labels.normalise("Water Bottle", aliases=none) == labels.normalise("bottle")
    assert labels.ROOM_OBJECT_ALIASES == bk.ROOM_OBJECT_ALIASES


# ======================================================================
# (3) THE LOOK-AT ROUTE: perception_views._normalise_ref
# ======================================================================


def _look(tmp_path, ref: str, label: str, aliases: dict[str, str] | None) -> dict:
    now = time.time()
    room: dict[str, Any] = {"ts": iso(now), "objects": []}
    if aliases is not None:
        room[bk.ROOM_OBJECT_ALIASES] = aliases
    with Store.open(tmp_path / "look702c.db") as store:
        store.set("state", bk.ROOM_STATE_KEY, {"json": room}, writer="perception.room")
        store.set("entities", f"obj:{label}:3", {
            "kind": "object", "label": label, "yaw": 0.1, "frame": "head_camera",
            "last_seen": iso(now - 1), "confidence": 0.9, "source": "head"},
            writer="perception.objects")
        return pv.object_bearing(store, ref, now=now)


def test_the_look_at_route_reads_the_live_table_before_the_fixed_one(tmp_path):
    """RED on 10255d666: `monitor` went through the FIXED table to `screen`
    first, so a live join of `monitor` to `display` was never reached."""
    answer = _look(tmp_path, "monitor", "display", {"monitor": "display"})
    assert answer["found"] is True and answer["class"] == "display"


@pytest.mark.parametrize("aliases", [None, {}])
def test_the_look_at_route_keeps_the_fixed_aliases_with_no_table(tmp_path, aliases):
    answer = _look(tmp_path, "laptop", "monitor", aliases)
    assert answer["found"] is True and answer["class"] == "screen"
