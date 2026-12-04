"""BRIEF 731 (names weights): a detector sighting's weight rides the names row.

702f's weight table (`ObjectModel._vote` adds `DETECT_WEIGHT` per sighting)
"rides the names row" (5aacb2d1b), but the stage marked that row dirty only
on a look (`_vocabulary_step`) or a rename (`_drain_events`). A weight the
detector alone put on a thing was therefore never written -- not on the
60 s cadence and not at `close()`, whose `force` passes the throttle but not
the dirty check -- and a restart read the thing back with `weights {}`.

The seed is the live row on gx10-1 at 2026-12-02T08:39:06.687Z
(`state.perception.objects.names`, `obj:guitar:1534547`: label "speaker"
from 702e's look rename at 07:10:37Z, names guitar 551 / speaker 1,
weights {}).
"""
from __future__ import annotations

from perception import row_keys as pk
from tests.rules.test_702b_b_the_behaviours_that_lean_on_objects import (
    WALL0,
    _det,
    _iso,
    _run,
    _stage,
    _Store,
)

KEY = "obj:guitar:1534547"


def _seeded() -> _Store:
    store = _Store()
    store.set("entities", KEY, {
        "kind": "object", "label": "speaker", "yaw": 0.0, "frame": "head_camera",
        "last_seen": _iso(WALL0), "confidence": 0.9, "source": "head",
    }, writer="perception.objects")
    store.set("state", pk.OBJECT_NAMES_STATE_KEY, {"json": {
        "at": _iso(WALL0), "things": {KEY: {
            "label": "speaker", "names": {"guitar": 551, "speaker": 1},
            "renames": [["2026-12-02T07:10:37.699Z", "guitar", "speaker"]],
            "also_called": ["guitar"], "weights": {}}}}}, writer="perception.objects")
    return store


def _land_then_guitar(store: _Store, seconds: float):
    """A "speaker" box lands on the carried thing (a rehydrated row has no
    width, so 702b never renames it blind), then only "guitar" boxes."""
    stage, det, mono, wall = _stage(("guitar", "speaker"), store=store)
    det.next = [_det("speaker", 0.0, width_deg=10.0)]
    _run(stage, mono, wall, 1.0)
    det.next = [_det("guitar", 0.0, width_deg=10.0)]
    _run(stage, mono, wall, seconds)
    assert list(stage.model.entities) == [KEY], "the boxes land on the carried thing"
    return stage, det, mono, wall


def test_the_detector_s_weight_is_written_and_carried_across_a_restart():
    store = _seeded()
    stage, det, mono, wall = _land_then_guitar(store, 20.0)
    thing = stage.model.entities[KEY]
    assert thing.weight("guitar", wall.t) > 0.0, "the sightings weigh in memory"
    stage.close()

    row = store.get("state", pk.OBJECT_NAMES_STATE_KEY)["json"]["things"][KEY]
    assert row["weights"].get("guitar", [0.0])[0] > 0.0, (
        "a detector-only weight never reached the names row")

    again, _det2, mono2, wall2 = _stage(("guitar", "speaker"), store=store)
    mono2.t, wall2.t = mono.t, wall.t
    again(None)
    assert again.model.entities[KEY].weight("guitar", wall2.t) > 0.0, (
        "the restart read the thing back with an empty table")


def test_the_detector_alone_corrects_the_guitar_within_minutes():
    """The behaviour 702f promised, from the live row: no look, only the
    detector's "guitar" boxes, and the label comes back. A characterisation:
    green before 731's fix too (the relabel's rename event dirtied the row)."""
    store = _seeded()
    stage, _det_, _mono, wall = _land_then_guitar(store, 300.0)
    assert stage.model.entities[KEY].label == "guitar"
    stage.close()
    assert store.get("state", pk.OBJECT_NAMES_STATE_KEY)["json"]["things"][KEY][
        "label"] == "guitar"
