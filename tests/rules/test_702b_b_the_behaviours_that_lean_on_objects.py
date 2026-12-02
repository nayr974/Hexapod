"""BRIEF 702b, PART B: the behaviours that lean on objects.

`docs/tasks/702b-the-detector-looks-for-what-the-scene-holds-now.md`, landing
B. Each test was seen failing on part A's tree (70f33e904):

* (a) an object is a thing in a place: a renamed object keeps its id and its
  history; a rename mints nothing; existing rows are carried;
* (b) an object whose name was off the list -- or whose place was out of
  view -- is not forgotten;
* (c) a new word for a known box raises no curiosity, nor does a trial name;
* (d) the room line and the look-at tool resolve aliases, and the fixed
  aliases of today are entries in the same table.

No test reads `~/.local/state`: the stage's store is an in-memory double with
the production signatures, the look route's a `Store` on `tmp_path`.
"""

from __future__ import annotations

import datetime as _dt
import math

import numpy as np
import pytest
from brain.console import perception_views as pv
from brain.context import blocks
from brain.social import moment
from brain.store import Store
from perception.body_pose import FramePose
from perception.persistence import OBJECT_FORGET_TH

from brain import row_keys as bk
from perception import detect_objects as do
from perception import objects as obj
from perception import row_keys as pk
from perception import vocabulary as voc

W, H = 1920, 1080
F = (W / 2.0) / math.tan(math.radians(49.0))
WALL0 = 1_800_000_000.0


def _det(name: str, bearing_deg: float, width_deg: float = 4.0,
         score: float = 0.9) -> do.ObjectDetection:
    """A box centred on `bearing_deg` (positive RIGHT), `width_deg` wide."""
    def x(deg: float) -> float:
        return W / 2.0 + F * math.tan(math.radians(deg))

    lo, hi = x(bearing_deg - width_deg / 2.0), x(bearing_deg + width_deg / 2.0)
    return do.ObjectDetection(bbox=(lo, 400.0, hi, 600.0), score=score,
                              label=do.normalise(name), raw_label=name)


def _iso(wall: float) -> str:
    return (_dt.datetime.fromtimestamp(wall, _dt.UTC)
            .isoformat(timespec="milliseconds").replace("+00:00", "Z"))


# ======================================================================
# (a) A THING IN A PLACE, NOT A LABEL
# ======================================================================


def test_a_renamed_object_keeps_its_id_and_its_history():
    """CHANGED BY 702f revision: 702b's out-count rename is gone into the
    weight table (three detector sightings move no label), so the better name
    comes from the look: two namings of "toy airplane" pass the detector's
    "model rocket" by the margin. What 702b asserts holds: the id and the
    history are kept and the rename mints nothing."""
    model = obj.ObjectModel()
    clock = {"t": WALL0}
    model.wall = lambda: clock["t"]
    for t in (0.0, 1.0):
        model.sight([_det("model rocket", 10.0)], t, (W, H))
    (key,) = model.entities
    for t in (2.0, 3.0, 4.0):
        model.sight([_det("toy airplane", 10.0)], t, (W, H))
    assert model.entities[key].label == "model_rocket"
    for _ in range(2):
        clock["t"] += 60.0
        model.look(["toy_airplane"])
    assert list(model.entities) == [key], "a better name mints nothing"
    thing = model.entities[key]
    assert thing.label == "toy_airplane"
    assert thing.names == {"model_rocket": 2, "toy_airplane": 3}
    assert [r[1:] for r in thing.renames] == [["model_rocket", "toy_airplane"]]
    assert model.renames == 1 and model.re_mints == 0
    (event,) = model.rename_events
    assert (event["event"], event["key"], event["from"], event["to"], event["why"]) == (
        pk.OBJECT_RENAME, key, "model_rocket", "toy_airplane", "look")


def test_a_name_never_flickers_the_label_on_one_vote():
    """The leader keeps the label until it is out-counted, not tied."""
    model = obj.ObjectModel()
    for t in (0.0, 1.0):
        model.sight([_det("model rocket", 10.0)], t, (W, H))
    for t in (2.0, 3.0):
        model.sight([_det("toy airplane", 10.0)], t, (W, H))
    (thing,) = model.entities.values()
    assert thing.label == "model_rocket" and model.renames == 0


def test_a_name_joined_to_another_renames_its_thing_at_once():
    model = obj.ObjectModel()
    model.sight([_det("model rocket", 10.0)], 0.0, (W, H))
    model.resolve_label = lambda label: {"model_rocket": "toy_airplane"}.get(label, label)
    model.sight([_det("toy airplane", 10.0)], 1.0, (W, H))
    (thing,) = model.entities.values()
    assert thing.label == "toy_airplane"
    assert model.rename_events[-1]["why"] == "alias"


def test_one_box_named_twice_on_one_frame_is_one_thing():
    model = obj.ObjectModel()
    model.sight([_det("desk lamp", 0.0), _det("lamp", 0.0)], 0.0, (W, H))
    (thing,) = model.entities.values()
    assert thing.names == {"desk_lamp": 1, "lamp": 1}
    assert model.same_frame_votes == 1


def test_another_name_at_another_place_is_still_another_thing():
    model = obj.ObjectModel()
    model.sight([_det("lamp", 0.0)], 0.0, (W, H))
    model.sight([_det("desk", 20.0)], 1.0, (W, H))
    model.sight([_det("mug", 0.3, width_deg=0.8)], 2.0, (W, H))
    assert sorted(e.label for e in model.entities.values()) == ["desk", "lamp", "mug"]


class _Faces:
    def __init__(self) -> None:
        self._frame = np.zeros((H, W, 3), np.uint8)
        self.n = 0

    @property
    def last(self):
        self.n += 1
        return type("Last", (), {"fresh": True, "etag": f"e{self.n}"})()


class _Detector:
    takes_vocabulary = False

    def __init__(self, classes) -> None:
        self.classes = list(classes)
        self.next: list[do.ObjectDetection] = []

    def detect(self, _frame):
        return list(self.next)

    def describe(self):
        return {"classes": len(self.classes)}

    def close(self) -> None:
        pass


class _Pose:
    def __init__(self) -> None:
        self.yaw = 0.0

    def frame_pose(self, _wall):
        return FramePose(yaw_deg=self.yaw, pitch_deg=0.0, source="measured", age_s=0.0)


class _Clock:
    def __init__(self, t: float) -> None:
        self.t = t

    def __call__(self) -> float:
        return self.t


class _Store:
    """Perception's store client, in memory: `set`/`get`/`query`/`append`
    with the production signatures (`append(value, *, writer)`)."""

    def __init__(self) -> None:
        self.tables: dict[str, dict[str, dict]] = {"entities": {}, "state": {}}
        self.ledger: list[dict] = []

    def set(self, table, key, value, *, writer):
        row = self.tables.setdefault(table, {}).setdefault(key, {"key": key})
        row.update(value)

    def get(self, table, key):
        return self.tables.get(table, {}).get(key)

    def query(self, table, where=None, order=None, limit=None):
        if table == "ledger":
            return list(self.ledger)
        rows = [r for r in self.tables.get(table, {}).values()
                if all(r.get(k) == v for k, v in (where or {}).items())]
        return rows[:limit] if limit else rows

    def append(self, value, *, writer):
        self.ledger.append(dict(value))


def _stage(classes=("lamp",), *, store=None, pose=None, vocabulary=None):
    mono, wall = _Clock(100.0), _Clock(WALL0)
    det = _Detector(classes)
    stage = obj.ObjectsStage(_Faces(), detector=det, store=store, clock=mono, wall=wall,
                             pose=pose, rehydrate=store is not None,
                             vocabulary=vocabulary, start_worker=False)
    return stage, det, mono, wall


def _run(stage, mono, wall, seconds: float, step: float = 1.0) -> None:
    end = mono.t + seconds
    while mono.t < end:
        mono.t += step
        wall.t += step
        stage(None)


def test_existing_rows_are_carried_and_a_rename_survives_a_restart():
    """CHANGED BY 702f revision: the rename is the look's (two namings of
    "bookcase"), not two detector sightings out-counting one."""
    store = _Store()
    store.set("entities", "obj:shelf:12", {
        "kind": "object", "label": "shelf", "yaw": 0.0, "frame": "head_camera",
        "last_seen": _iso(WALL0), "confidence": 0.9, "source": "head",
    }, writer="perception.objects")
    stage, det, mono, wall = _stage(("shelf", "bookcase"), store=store)
    det.next = [_det("shelf", 0.0, width_deg=30.0)]
    _run(stage, mono, wall, 1.0)
    det.next = [_det("bookcase", 0.0, width_deg=30.0)]
    _run(stage, mono, wall, 2.0)
    for _ in range(2):
        wall.t += 60.0
        stage.model.look(["bookcase"])
        stage._names_dirty = True       # noqa: SLF001 -- the stage's own look path sets it
    _run(stage, mono, wall, 1.0)
    assert list(stage.model.entities) == ["obj:shelf:12"], "a carried row, never re-minted"
    assert stage.model.entities["obj:shelf:12"].label == "bookcase"
    stage.close()
    rows = store.query("entities", {"kind": "object"})
    assert [(r["key"], r["label"]) for r in rows] == [("obj:shelf:12", "bookcase")]
    (renamed,) = [r for r in store.ledger if r["event"] == pk.OBJECT_RENAME]
    assert (renamed["key"], renamed["from"], renamed["to"]) == (
        "obj:shelf:12", "shelf", "bookcase")
    assert store.get("state", pk.OBJECT_NAMES_STATE_KEY)["json"]["things"][
        "obj:shelf:12"]["names"] == {"shelf": 1, "bookcase": 3}   # CHANGED BY 731:
    # the third "bookcase" box (the last run) is now written at close; before
    # 731 a sighting did not dirty the row and the restart lost it.

    again, det2, mono2, wall2 = _stage(("shelf", "bookcase"), store=store)
    mono2.t, wall2.t = mono.t, wall.t
    again(None)
    thing = again.model.entities["obj:shelf:12"]
    assert thing.label == "bookcase"
    assert thing.names == {"shelf": 1, "bookcase": 3}       # CHANGED BY 731
    assert [r[1:] for r in thing.renames] == [["shelf", "bookcase"]]


# ======================================================================
# (b) A MISS COUNTS ONLY WHEN IT WAS LOOKED FOR
# ======================================================================


def test_an_object_whose_name_was_off_the_list_is_not_forgotten():
    stage, det, mono, wall = _stage(("lamp", "desk"))
    det.next = [_det("lamp", 0.0)]
    _run(stage, mono, wall, 3.0)
    (thing,) = stage.model.entities.values()
    assert thing.admitted
    held = thing.persistence
    det.classes, det.next = ["desk"], []
    _run(stage, mono, wall, 120.0)
    assert stage.model.entities[thing.key].persistence == held, (
        "a name off the list is not a thing gone")
    det.classes = ["desk", "lamp"]
    _run(stage, mono, wall, 120.0)
    assert stage.model.entities[thing.key].persistence < OBJECT_FORGET_TH


def test_an_alias_on_the_list_is_the_name_looked_for():
    stage, det, mono, wall = _stage(("monitor",))
    det.next = [_det("monitor", 0.0)]
    _run(stage, mono, wall, 3.0)
    (thing,) = stage.model.entities.values()
    assert thing.label == "screen"
    det.next = []
    _run(stage, mono, wall, 120.0)
    assert thing.persistence < OBJECT_FORGET_TH, "`monitor` on the list looks for the screen"


def test_a_place_out_of_view_is_not_charged_a_miss():
    pose = _Pose()
    stage, det, mono, wall = _stage(("lamp",), pose=pose)
    det.next = [_det("lamp", 0.0)]
    _run(stage, mono, wall, 3.0)
    (thing,) = stage.model.entities.values()
    det.next, pose.yaw = [], 90.0
    # The pose is read once a detect: the second it takes to learn the head
    # turned is charged, and nothing after it.
    _run(stage, mono, wall, 1.0)
    held = thing.persistence
    _run(stage, mono, wall, 120.0)
    assert thing.persistence == held, "the head looked away: nothing was missed"
    for _ in range(4):
        stage.model.bump_viewpoint()
    assert thing.head_positions_since_seen == 0
    pose.yaw = 0.0
    _run(stage, mono, wall, 120.0)
    assert thing.persistence < OBJECT_FORGET_TH


# ======================================================================
# (c) NEW MEANS A NEW THING
# ======================================================================


def test_a_new_word_for_a_known_box_raises_no_curiosity():
    """CHANGED BY 702f revision: three detector sightings of "desk lamp" no
    longer rename the thing (the weight table); the new word lands on the
    known thing as an also-called name, mints nothing, and raises nothing."""
    stage, det, mono, wall = _stage(("lamp", "desk lamp"))
    det.next = [_det("lamp", 0.0)]
    _run(stage, mono, wall, 2.0)
    (thing,) = stage.model.entities.values()
    assert stage.thing_new(thing), "a thing at a place where none was known"
    det.next = [_det("desk lamp", 0.0)]
    _run(stage, mono, wall, 3.0)
    assert list(stage.model.entities.values()) == [thing]
    assert thing.label == "lamp" and thing.also_called == ["desk_lamp"]

    entry = {"key": thing.key, "label": "desk_lamp", "bearing_deg": 0.0,
             bk.ROOM_OBJECT_THING_NEW: False}
    room = {"objects": [entry]}
    seen = {"lamp": WALL0}
    assert moment.interesting_view(room=room, previous={"objects": []},
                                   label_last_seen=seen, now=WALL0 + 10)[0] is False
    entry[bk.ROOM_OBJECT_THING_NEW] = True
    assert moment.interesting_view(room=room, previous={"objects": []},
                                   label_last_seen=seen, now=WALL0 + 10) == (
        True, "object", "desk_lamp")


def test_a_trial_name_raises_no_curiosity_until_it_is_confirmed():
    book = voc.TierBook(("lamp",), wall=_Clock(WALL0),
                        similar=lambda a, b: 1.0 if a == b else 0.0)
    book.propose(["mug"])
    book.step()
    assert book.tier(voc.TRIAL) == ["mug"]
    stage, det, mono, wall = _stage(book.listed(), vocabulary=(book, None))
    det.next = [_det("mug", 5.0, width_deg=2.0)]
    _run(stage, mono, wall, 2.0)
    (thing,) = stage.model.entities.values()
    assert thing.admitted and stage.thing_new(thing) is False
    _run(stage, mono, wall, 2.0)
    assert book.tier(voc.RECENT) == ["mug"]
    stage._refresh_list()
    assert stage.thing_new(thing) is True


def test_a_thing_at_a_let_go_place_is_not_new():
    model = obj.ObjectModel()
    for t in (0.0, 1.0):
        model.sight([_det("lamp", 0.0)], t, (W, H))
    model.bump_viewpoint()
    model.bump_viewpoint()
    model.tick(1.0)
    model.tick(200.0)
    assert not model.entities
    model.sight([_det("desk lamp", 0.0)], 201.0, (W, H))
    (thing,) = model.entities.values()
    assert thing.known_place and thing.thing_new is False


def test_the_room_row_says_which_objects_are_new_things():
    assert bk.ROOM_OBJECT_THING_NEW in bk.ROOM_OBJECTS_WRITES
    assert bk.ROOM_OBJECT_THING_NEW in bk.ROOM_OBJECTS_READS
    assert bk.ROOM_OBJECT_ALIASES in bk.ROOM_NOW_WRITES


# ======================================================================
# (d) THE ROOM LINE AND THE LOOK-AT TOOL RESOLVE ALIASES
# ======================================================================


def test_the_fixed_aliases_are_entries_in_the_one_table():
    assert do.ALIASES == {"laptop": "screen", "monitor": "screen", "water_bottle": "bottle"}
    book = voc.TierBook(("lamp", "monitor"))
    assert book.label("monitor") == "screen" and book.label("water bottle") == "bottle"
    book.records["model rocket"] = voc.NameRecord(name="model rocket", tier=voc.RECENT)
    book.records["toy airplane"] = voc.NameRecord(name="toy airplane", tier=voc.RECENT)
    book.join("toy airplane", "model rocket")
    stage, *_ = _stage(("lamp",), vocabulary=(book, None))
    stage._refresh_list()
    assert stage.label_aliases() == {"laptop": "screen", "monitor": "screen",
                                     "water_bottle": "bottle",
                                     "model_rocket": "toy_airplane"}


def test_the_room_line_shows_the_confirmed_name():
    now = WALL0
    room = {"ts": _iso(now), "camera_ok": True, "people": 0, "unknowns": 0, "names": [],
            bk.ROOM_OBJECT_ALIASES: {"model_rocket": "toy_airplane", "monitor": "screen"}}
    rows = [{"key": "obj:model_rocket:3", "kind": "object", "label": "model_rocket",
             "last_seen": _iso(now - 2)},
            {"key": "obj:monitor:4", "kind": "object", "label": "monitor",
             "last_seen": _iso(now - 3)}]
    text = blocks.render_room(room, rows, now=now)
    assert "- toy_airplane (object)" in text and "- screen (object)" in text
    assert "model_rocket" not in text and "monitor" not in text
    assert rows[0]["label"] == "model_rocket", "the rows themselves are not mutated"


@pytest.mark.parametrize("ref", ["toy_airplane", "model_rocket"])
def test_the_look_at_tool_resolves_aliases(tmp_path, ref):
    now = WALL0
    with Store.open(tmp_path / "look702.db") as store:
        store.set("state", bk.ROOM_STATE_KEY, {"json": {
            "ts": _iso(now), "objects": [],
            bk.ROOM_OBJECT_ALIASES: {"model_rocket": "toy_airplane"}}},
            writer="perception.room")
        store.set("entities", "obj:model_rocket:3", {
            "kind": "object", "label": "model_rocket", "yaw": 0.1,
            "frame": "head_camera", "last_seen": _iso(now - 1), "confidence": 0.9,
            "source": "head"}, writer="perception.objects")
        answer = pv.object_bearing(store, ref, now=now)
    assert answer["found"] is True
    assert answer["class"] == "toy_airplane"
    assert answer["object_id"] == "obj:model_rocket:3"
