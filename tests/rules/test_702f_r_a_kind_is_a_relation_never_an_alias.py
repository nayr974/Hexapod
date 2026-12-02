"""BRIEF 702f REVISION: a kind-of verdict is a relation, never an alias.

The Tier B replay of 702e's first live hour through 702f's first build
(gx10-1 /home/ryan/build/replay-tierb-702f.txt) joined every kind under its
general name: remote control became "electronic device", wall poster "wall
art", desk lamp "lamp", armchair "chair", and soda can and trash can both
"can" -- two things under one word. Planning: "The moving list exists to name
things specifically." So:

* (A) aliases come only from near-text, a MUTUAL verdict and the fixed three;
  every other name stays its own, and kind verdicts are a relation list;
* (B)(i) a name related by kind to one already held is not new to the room;
* (B)(ii) two related names on one thing are one thing, called the more
  specific name;
* (C) one weight table settles a thing's label; the detector alone does not
  flap it.

Each test was run on b0a63c1d0 (702f's first build) and failed there.
"""

from __future__ import annotations

import math
import time

import pytest
from brain.social.moment import VIEW_NEW_AFTER_S
from brain.store import Store
from mind.common import epoch, iso

from brain import row_keys as bk
from mind import labels, residents
from perception import detect_objects as do
from perception import objects as obj
from perception import row_keys as pk
from perception import vocabulary as voc
from tests.rules.test_702f_a_kind_joins_its_general_name_one_level import (
    _KindClient,
    _Room,
)

# ------------------------------------------------------------- (A) relations


def test_remote_control_stays_remote_control_with_electronic_device_a_relation():
    """RED on b0a63c1d0: the kind was joined under its general name, so the
    look's "remote control" became "electronic device"."""
    room = _Room(("electronic device",), _KindClient({("remote control", "electronic device")}),
                 sims={frozenset({"remote control", "electronic device"}): 0.85})
    room.propose("remote control")
    book = room.book
    assert book.resolve("remote control") == "remote control"
    assert book.aliases == voc.FIXED_ALIASES
    assert ["remote control", "electronic device"] in book.relations()
    assert ["remote_control", "electronic_device"] in book.label_relations()
    assert "remote control" in book.tier("trial")
    assert book.snapshot()["relations"] == [["remote control", "electronic device"]]


def test_soda_can_and_trash_can_are_two_names():
    """RED on b0a63c1d0: both became "can", two different things under one
    word."""
    sims = {frozenset({"soda can", "can"}): 0.9093, frozenset({"trash can", "can"}): 0.812,
            frozenset({"soda can", "trash can"}): 0.83}
    room = _Room(("can",), _KindClient({("soda can", "can"), ("trash can", "can")}), sims=sims)
    room.propose("soda can")
    room.propose("trash can")
    book = room.book
    assert book.resolve("soda can") == "soda can"
    assert book.resolve("trash can") == "trash can"
    assert book.label("soda can") != book.label("trash can")
    assert {("soda can", "can"), ("trash can", "can")} <= {tuple(r) for r in book.relations()}
    assert book.aliases == voc.FIXED_ALIASES


def test_a_mutual_verdict_is_an_alias_and_a_different_member_blocks_it():
    """Each a kind of the other is one name (coffee cup / coffee mug): joined.
    An alias group admits a name only if it is the same name as every member:
    shelving unit mutual with shelf but different from shelf's spelling
    shelves is refused, naming that pair."""
    room = _Room(("coffee mug",), _KindClient({("coffee cup", "coffee mug"),
                                               ("coffee mug", "coffee cup")}),
                 sims={frozenset({"coffee cup", "coffee mug"}): 0.9116})
    room.propose("coffee cup")
    assert room.book.resolve("coffee cup") == "coffee mug"
    (join,) = [j for j in room.book.joins if j["state"] == "applied"]
    assert join["rule"] == "mutual" and join["judgement"]["verdict"] == "mutual"

    sims = {frozenset({"shelf", "shelves"}): 0.9691, frozenset({"shelf", "shelving unit"}): 0.9,
            frozenset({"shelves", "shelving unit"}): 0.88}
    room = _Room(("shelf",), _KindClient({("shelf", "shelving unit"),
                                          ("shelving unit", "shelf")}), sims=sims)
    room.propose("shelves")
    room.propose("shelving unit")
    book = room.book
    assert book.resolve("shelves") == "shelf"
    assert book.resolve("shelving unit") == "shelving unit"
    (refused,) = [j for j in book.joins if j.get("state") == "refused"]
    assert sorted(refused["blocked_by"]) == ["shelves", "shelving unit"]
    assert refused["why"] == "different"


# --------------------------------------------- (B)(ii) one thing named twice

W, H = 1920, 1080
F = (W / 2.0) / math.tan(math.radians(49.0))


def _det(name: str, bearing_deg: float, width_deg: float = 4.0) -> do.ObjectDetection:
    def x(deg: float) -> float:
        return W / 2.0 + F * math.tan(math.radians(deg))

    lo, hi = x(bearing_deg - width_deg / 2.0), x(bearing_deg + width_deg / 2.0)
    return do.ObjectDetection(bbox=(lo, 400.0, hi, 600.0), score=0.9,
                              label=do.normalise(name), raw_label=name)


class _Clock:
    def __init__(self, wall: float = 1_800_000_000.0):
        self.t = wall

    def __call__(self) -> float:
        return self.t


def test_a_mug_box_and_a_coffee_mug_box_at_0_9_are_one_thing_called_coffee_mug():
    """The same-frame twin (IoU >= 0.9) of two names related by kind: one
    thing, and it keeps the more specific name. RED on b0a63c1d0: the twin was
    a vote that never out-counted the mug (a tie), so the thing stayed "mug"."""
    clock = _Clock()
    model = obj.ObjectModel()
    model.wall = clock
    model.relations = frozenset({("coffee_mug", "mug")})
    for t in range(30):
        model.sight([_det("mug", 10.0), _det("coffee mug", 10.0)], float(t), (W, H))
        clock.t += 1.0
    (thing,) = model.entities.values()
    assert thing.label == "coffee_mug"
    assert model.renames == 1 and model.rename_events[-1]["why"] == "specific"
    assert thing.also_called == ["mug"]
    # The general name never takes it back, however often the detector says it.
    for t in range(30, 300):
        model.sight([_det("mug", 10.0)], float(t), (W, H))
        clock.t += 1.0
    assert thing.label == "coffee_mug" and model.renames == 1


# ------------------------------------------------------ (C) one weight table

def test_the_arm_cluster_s_detector_flap_yields_one_label():
    """lamp arm and monitor arm by turns on one box, in runs of two (the live
    hour's top replayed renames were lamp_arm <-> monitor_arm; the runs make
    each name take the lead by one in turn). RED on
    b0a63c1d0: 702b's out-count renamed it every time a run took the lead."""
    clock = _Clock()
    model = obj.ObjectModel()
    model.wall = clock
    for k in range(400):
        name = "lamp arm" if ((k + 1) // 2) % 2 == 0 else "monitor arm"
        model.sight([_det(name, 10.0)], float(k), (W, H))
        clock.t += 2.5
    (thing,) = model.entities.values()
    assert model.renames == 0, [e["to"] for e in model.rename_events][:10]
    assert thing.label == "lamp_arm" and thing.also_called == ["monitor_arm"]


# -------------------------------------------------------- (B)(i) is it new

@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "test-702f-r.db") as handle:
        yield handle


def _moment(store, now: float, room):
    from brain.social import moment as moment_mod

    made = moment_mod.Moment.__new__(moment_mod.Moment)
    made._store = store              # noqa: SLF001
    made._view_noted = None          # noqa: SLF001
    made._wall = lambda: now         # noqa: SLF001
    made._room_seen = room           # noqa: SLF001
    made.curiosities_noted = 0
    return made


def _held(store, label: str) -> float:
    key = f"obj:{label}:1"
    store.set("entities", key, {"kind": "object", "label": label,
                                "last_seen": iso(time.time()), "confidence": 0.9},
              writer="perception.objects")
    return float(epoch(store.get("entities", key)["ts"]))


def _room(label: str, relations):
    return {"objects": [{"key": f"obj:{label}:9", "label": label, "bearing_deg": 0.0,
                         bk.ROOM_OBJECT_THING_NEW: True, bk.ROOM_OBJECT_NAMES: [label]}],
            bk.ROOM_OBJECT_ALIASES: {}, "object_relations": relations}


def _key(label: str) -> str:
    return f"{residents.CURIOSITY_PREFIX}view.object.{label.replace('_', '-')}"


def test_a_white_mug_where_a_mug_was_held_is_not_new(store):
    """RED on b0a63c1d0: the held-before read knew no relation, found no
    "white_mug" row and minted "I haven't seen a white_mug in this room
    before." for the mug the room has held."""
    born = _held(store, "mug")
    sighting = born + VIEW_NEW_AFTER_S + 1.0
    room = _room("white_mug", [["white_mug", "mug"]])
    _moment(store, sighting, room)._note_view(why="object", subject="white_mug")  # noqa: SLF001
    assert store.get("state", _key("white_mug")) is None
    # The other way too: a mug where a white mug was held.
    assert "white_mug" in labels.former_names("mug", relations=[["white_mug", "mug"]])


def test_an_unrelated_new_thing_still_raises_one(store):
    """GUARD: a relation that does not touch the name changes nothing."""
    born = _held(store, "mug")
    sighting = born + VIEW_NEW_AFTER_S + 1.0
    room = _room("kettle", [["white_mug", "mug"]])
    _moment(store, sighting, room)._note_view(why="object", subject="kettle")  # noqa: SLF001
    assert store.get("state", _key("kettle")) is not None


def test_the_relations_key_is_one_spelling_everywhere():
    assert pk.ROOM_OBJECT_RELATIONS == bk.ROOM_OBJECT_RELATIONS == labels.ROOM_OBJECT_RELATIONS
    assert bk.ROOM_OBJECT_RELATIONS in bk.ROOM_NOW_WRITES
    assert pk.ROOM_OBJECT_RELATIONS in pk.ROOM_NOW_WRITES
