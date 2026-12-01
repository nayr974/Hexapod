"""BRIEF 702b, PART A: the model, the input and the tiers.

`docs/tasks/702b-the-detector-looks-for-what-the-scene-holds-now.md`. The
brief's tests, each seen failing on the pre-702b tree (origin/main 715bb9e00):

* the 40 through the input give the bench's boxes;
* a looked-for name is detecting by the next tick after its encoding;
* a trial name with no detection never reaches the recent set, and one
  confirmed does;
* a name at the edge of a tier does not flicker under alternating evidence;
* two near-names become one with an alias;
* no plan is built in the tick;

and the look's boundary, the nightly's rebuild, the tokenizer, and the row the
console and /health read. No test here reads `~/.local/state`: every cache is
`path=None` and every model directory is `tmp_path`.
"""

from __future__ import annotations

import ast
import datetime as _dt
import json
import pathlib

import numpy as np
import pytest
from brain.mind_loop import look as look_mod
from perception.ingest_head import FrameSlot

from brain import row_keys as bk
from perception import detect_objects as do
from perception import objects as obj
from perception import row_keys as pk
from perception import text_encoder as te
from perception import vocabulary as voc

REPO = pathlib.Path(__file__).resolve().parents[2]
DIM = 512
SLOTS = 160

# ======================================================================
# doubles: a class-input graph whose score is the feature's dot product
# ======================================================================


def onehot(i: int) -> np.ndarray:
    v = np.zeros(DIM, np.float32)
    v[i] = 1.0
    return v


class _Graph:
    """Stands in for the `yoloe26s_tpe160` plan. Each OBJECT in the scene is a
    vector and a box; slot i scores `feats[i] . vector` at that box, so a
    name is found only if its feature is in the input. Records every feed."""

    input_names = ["images", "text_feats"]
    output_names = ["output0", "output1"]

    def __init__(self, scene: list[tuple[np.ndarray, tuple[float, float, float, float]]]):
        self.scene = scene
        self.feeds: list[dict] = []
        self.info = type("I", (), {"as_dict": lambda self: {"name": "fake"}})()

    def run(self, feed):
        self.feeds.append({k: np.array(v) for k, v in feed.items()})
        feats = np.asarray(feed["text_feats"])[0]            # (slots, 512)
        anchors = max(1, len(self.scene))
        out = np.zeros((1, 4 + SLOTS + 32, anchors), np.float32)
        for a, (vec, (cx, cy, w, h)) in enumerate(self.scene):
            out[0, 0:4, a] = (cx, cy, w, h)
            out[0, 4:4 + SLOTS, a] = feats @ vec
            out[0, 4 + SLOTS:, a] = 7.0                      # mask coefficients: never read
        return [out, np.zeros((1, 32, 160, 160), np.float32)]

    def close(self):
        pass


def _model_dir(tmp_path, seed: list[str], seed_feats: np.ndarray) -> pathlib.Path:
    d = tmp_path / "m"
    d.mkdir()
    (d / f"{do.TPE_MODEL}.classes.json").write_text(json.dumps(
        {"imgsz": 640, "text_feats": {"slots": SLOTS, "dim": DIM},
         "seed": seed, "classes": seed}))
    np.savez(d / f"{do.TPE_MODEL}.seed.npz", names=np.asarray(seed), feats=seed_feats)
    return d


def _detector(tmp_path, scene, seed=("lamp", "desk"), feats=None):
    seed = list(seed)
    feats = np.stack([onehot(i) for i in range(len(seed))]) if feats is None else feats
    graph = _Graph(scene)
    det = do.ObjectDetector(model_dir=_model_dir(tmp_path, seed, feats), runner=graph,
                            name=do.TPE_MODEL)
    return det, graph


@pytest.fixture(autouse=True)
def _no_cv2(monkeypatch):
    """The letterbox needs cv2, which is the unit's overlay and not this venv's
    (`make test-overlay`); these tests feed a blank blob of the right shape."""
    monkeypatch.setattr(do, "letterbox", lambda bgr, imgsz=640: (
        np.zeros((1, 3, imgsz, imgsz), np.float32), 1.0, 0.0, 0.0))


class _Clock:
    def __init__(self, wall: float = 1_800_000_000.0):
        self.t = wall

    def __call__(self) -> float:
        return self.t


def _box(name: str, x: float = 300.0, score: float = 0.9):
    return do.ObjectDetection(bbox=(x, 100.0, x + 100.0, 200.0), score=score,
                              label=do.normalise(name), raw_label=name)


# ======================================================================
# 1. THE MODEL AND THE INPUT
# ======================================================================


def test_the_detector_is_yoloe_with_its_list_as_an_input_and_the_old_plan_is_one_line_back():
    assert do.MODEL_NAME == do.TPE_MODEL == "yoloe26s_tpe160"
    assert do.LEGACY_MODEL == "yolo_world_v2s_640"
    assert do.default_model_dir(do.LEGACY_MODEL) == do.DEFAULT_MODEL_DIR
    assert do.default_model_dir(do.TPE_MODEL) == do.TPE_MODEL_DIR != do.DEFAULT_MODEL_DIR


def test_the_seed_goes_into_the_first_slots_and_every_other_slot_is_zero(tmp_path):
    det, graph = _detector(tmp_path, [(onehot(1), (320, 320, 64, 64))])
    det.detect(np.zeros((640, 640, 3), np.uint8))
    fed = graph.feeds[-1]["text_feats"]
    assert fed.shape == (1, SLOTS, DIM)
    assert np.array_equal(fed[0, 0], onehot(0)) and np.array_equal(fed[0, 1], onehot(1))
    assert not fed[0, 2:].any()


def test_an_unused_slot_can_never_be_reported(tmp_path):
    """Only the first len(classes) class rows are read: a padded slot that
    scored would still not be a detection."""
    det, graph = _detector(tmp_path, [(onehot(5), (320, 320, 64, 64))])
    det._feats[0, 50] = onehot(5)                     # a slot past the list scores 1.0
    assert det.detect(np.zeros((640, 640, 3), np.uint8)) == []


def test_set_vocabulary_is_the_next_detect_and_refuses_a_bad_list(tmp_path):
    det, _graph = _detector(tmp_path, [(onehot(9), (320, 320, 64, 64))])
    frame = np.zeros((640, 640, 3), np.uint8)
    assert det.detect(frame) == []
    det.set_vocabulary(["lamp", "desk", "speaker"], np.stack([onehot(0), onehot(1), onehot(9)]))
    assert [d.raw_label for d in det.detect(frame)] == ["speaker"]
    with pytest.raises(ValueError):
        det.set_vocabulary(["a"] * (SLOTS + 1), np.zeros((SLOTS + 1, DIM)))
    with pytest.raises(ValueError):
        det.set_vocabulary(["a", "b"], np.zeros((3, DIM)))


def test_the_forty_through_the_input_gave_the_bench_s_boxes():
    """The bench run on gx10-1 (`bench/702b/scripts/sequences.py.txt`): this
    package's ObjectDetector, the offline-built 160-slot plan, the fixed 40's
    features from the exported encoder and this tokenizer, over 702's 133
    frames, against 702's fused 40 plan: every box the same label within 2 px."""
    got = json.loads((REPO / "bench/702b/raw/sequences.json").read_text())
    forty = got["forty_through_the_input"]
    assert forty["frames"] == 133
    assert forty["same_label_within_2px"] == forty["fused_plan_boxes"] == forty["boxes"] - 1
    assert got["looked_for"]["found_on_the_next_detect"]
    assert not got["looked_for"]["found_before"]


def test_the_sighting_number_was_re_derived_for_the_new_model_and_stated():
    from perception import persistence as pe

    raw = json.loads((REPO / "bench/702b/raw/rederive.json").read_text())
    cal = raw["calibration"]
    # the YOLOE score at the live 0.35's quantile, carried up to the 0.05 grid
    grid = np.ceil(cal["yoloe_score_at_that_quantile"] * 20) / 20
    assert round(grid, 2) == pe.OBJECT_SIGHTING_SCORE
    assert do.SCORE_THRESHOLD == voc.CONFIRM_SCORE == pe.OBJECT_SIGHTING_SCORE
    at = next(r for r in raw["yoloe26s_tpe_40"] if r["threshold"] == pe.OBJECT_SIGHTING_SCORE)
    live = raw["live_at_035"]
    assert at["kept_share"] >= live["kept_share"]
    assert at["admitted_per_100_boxes"] <= live["admitted_per_100_boxes"]
    assert at["gaps_past_forget"] / at["gaps"] <= live["gaps_past_forget"] / live["gaps"]
    src = (REPO / "perception/src/perception/persistence.py").read_text()
    for stated in ("0.317", "55.7%", "7.43", "10.31", "0.7%", "2.5%"):
        assert stated in src


# ======================================================================
# 2. THE BIG MODEL NAMES THE THINGS
# ======================================================================


def test_the_look_asks_for_the_names_in_the_same_call_and_states_its_bound():
    assert look_mod.OBJECTS_PREFIX in look_mod.LOOK_SYSTEM
    assert f"at most {look_mod.MAX_LOOK_OBJECTS} things" in look_mod.LOOK_SYSTEM
    assert look_mod.MAX_LOOK_OBJECTS == voc.MAX_LOOK_OBJECTS


@pytest.mark.parametrize("raw,want", [
    ("desk lamp", "desk lamp"), ("The mug.", "mug"), ("lamp arm", "lamp arm"),
    ("game controller", "game controller"), ("a person", None), ("Ryan", None),
    ("his hand", None), ("hand", None), ("typing", None), ("the robot", None),
    ("a very long name of four", None), ("café", None), ("", None), (3, None),
])
def test_the_boundary_takes_a_short_noun_phrase_and_nothing_else(raw, want):
    assert look_mod.valid_object_name(raw) == want


def test_the_names_line_leaves_the_account_and_is_clipped_and_counted():
    text = ("A man works at a desk.\nObjects: desk lamp; mug; his hand; laptop; typing; "
            "a; b1; c1; d1; e1; f1; g1; mug")
    account, names, refused = look_mod.split_objects(text)
    assert account == "A man works at a desk."
    assert names == ["desk lamp", "mug", "laptop", "b1", "c1", "d1", "e1", "f1"]
    assert refused == 3                                   # his hand, typing, a bare article
    assert look_mod.split_objects("Nothing listed.") == ("Nothing listed.", [], 0)


@pytest.mark.asyncio
async def test_the_look_row_carries_the_names_and_not_the_line():
    class _Got:
        text = "A desk.\nObjects: desk lamp; a person"
        usage = None

    class _Gateway:
        async def complete(self, req):
            return _Got()

    got = await look_mod.look(_Gateway(), "data:x", onset=lambda: (False, None))
    row = got.row()
    assert row["text"] == "A desk."
    assert row[bk.LOOK_OBJECTS] == ["desk lamp"] and row[bk.LOOK_OBJECTS_REFUSED] == 1


# ======================================================================
# 3 and 4. THE TIERS, AND WHAT MAKES THEM STABLE
# ======================================================================


def _book(seed=("lamp", "desk"), similar=None, clock=None):
    return voc.TierBook(seed, wall=clock or _Clock(),
                        similar=similar or (lambda a, b: 1.0 if a == b else 0.0))


def test_the_shares_spend_the_plan_s_slots():
    assert voc.SLOTS == SLOTS == sum(voc.SLOT_SHARES.values())
    assert voc.SLOT_SHARES == {"standing": 96, "recent": 48, "trial": 16}
    assert voc.SLOT_SHARES["trial"] == te.ENCODER_BATCH


def test_a_trial_name_with_no_detection_never_reaches_the_recent_set():
    book = _book()
    book.propose(["speaker"])
    book.step()
    assert book.tier("trial") == ["speaker"]
    for _ in range(voc.TRIAL_TICKS):
        book.observe([], book.listed())
        book.step()
    assert "speaker" not in book.tier("recent")
    assert book.records["speaker"].tier is None and book.records["speaker"].tried == 1


def test_naming_alone_never_gives_standing():
    book = _book()
    for _ in range(50):
        book.propose(["speaker"])
        book.observe([], book.listed())
        book.step()
    assert "speaker" not in book.tier("recent") + book.tier("standing")


def test_a_trial_name_confirmed_on_enough_ticks_joins_the_recent_set():
    book = _book()
    book.propose(["speaker"])
    book.step()
    for i in range(voc.PROMOTE_TICKS):
        assert "speaker" in book.tier("trial"), i
        book.observe([_box("speaker")], book.listed())
        book.step()
    assert book.tier("recent") == ["speaker"]


def test_a_confirmation_below_the_sighting_score_does_not_count():
    book = _book()
    book.propose(["speaker"])
    book.step()
    for _ in range(voc.PROMOTE_TICKS * 3):
        book.observe([_box("speaker", score=voc.CONFIRM_SCORE - 0.01)], book.listed())
        book.step()
    assert "speaker" not in book.tier("recent")


def test_a_name_at_the_edge_of_a_tier_does_not_flicker_under_alternating_evidence():
    """Found, missed, found, missed ... at a rate far below what entry takes:
    once in, it stays (staying takes one confirmation per hold window)."""
    book = _book()
    book.propose(["speaker"])
    book.step()
    for _ in range(voc.PROMOTE_TICKS):
        book.observe([_box("speaker")], book.listed())
        book.step()
    seen = []
    for i in range(4 * voc.RECENT_HOLD_TICKS // 100):
        hit = (i % 2 == 0)
        for _ in range(50):                            # 50 ticks of one kind, then the other
            book.observe([_box("speaker")] if hit else [], book.listed())
        book.step()
        seen.append(book.records["speaker"].tier)
    assert set(seen) == {"recent"}
    moves = [c[2] for c in book.changes if c[1] == "speaker"]
    assert moves == ["+trial", "-trial", "+recent"]       # in once, and never out


def test_leaving_the_recent_set_takes_the_hold_window_of_looked_for_ticks():
    book = _book()
    book.propose(["speaker"])
    book.step()
    for _ in range(voc.PROMOTE_TICKS):
        book.observe([_box("speaker")], book.listed())
        book.step()
    for _ in range(voc.RECENT_HOLD_TICKS - 1):
        book.observe([], book.listed())
    book.step()
    assert book.records["speaker"].tier == "recent"
    book.observe([], book.listed())
    book.step()
    assert book.records["speaker"].tier is None
    assert "speaker" not in book.listed()               # not re-tried until named again


def test_a_name_off_the_list_is_not_charged_a_miss():
    book = _book()
    book.propose(["speaker"])
    book.step()
    for _ in range(voc.PROMOTE_TICKS):
        book.observe([_box("speaker")], book.listed())
        book.step()
    for _ in range(voc.RECENT_HOLD_TICKS * 2):
        book.observe([], ["lamp", "desk"])              # speaker not on this list
    book.step()
    assert book.records["speaker"].tier == "recent"


def test_a_tried_name_not_found_costs_more_to_try_again_and_the_cost_fades():
    clock = _Clock()
    book = _book(clock=clock)

    def fail_trial():
        book.propose(["speaker"])
        book.step()
        assert "speaker" in book.tier("trial")
        for _ in range(voc.TRIAL_TICKS):
            book.observe([], book.listed())
        book.step()

    fail_trial()
    rec = book.records["speaker"]
    assert rec.cost == pytest.approx(1.0)
    clock.t += voc.RETRY_BASE_S * 1.5                     # past the base, short of 2^1 x base
    book.propose(["speaker"])
    book.step()
    assert "speaker" not in book.tier("trial")
    clock.t += voc.RETRY_BASE_S                           # now past 2^cost x base
    fail_trial()                                          # tried again: no count forbids it
    assert rec.cost == pytest.approx(0.5 ** ((voc.RETRY_BASE_S * 2.5)
                                             / voc.RETRY_COST_HALF_LIFE_S) + 1.0)
    clock.t += 10 * voc.RETRY_COST_HALF_LIFE_S
    assert rec.cost_now(clock.t) < 0.01


def test_two_near_names_by_their_text_become_one_with_an_alias():
    sims = {frozenset({"shelf", "shelve"}): 0.9876, frozenset({"dvd", "cd"}): 0.9448}

    def similar(a, b):
        return 1.0 if a == b else sims.get(frozenset({a, b}), 0.1)

    book = _book(seed=("shelf", "cd"), similar=similar)
    book.propose(["shelve", "dvd"])
    book.step()
    # PART B (d): the fixed aliases of today are entries in the same table.
    assert book.aliases == {**voc.FIXED_ALIASES, "shelve": "shelf"}
    assert "shelve" in book.records["shelf"].aliases
    assert book.tier("trial") == ["dvd"]                  # 0.945 is two things


def test_two_names_the_detector_flips_between_on_one_box_stay_two_names():
    """CHANGED BY BRIEF 702e (was `..._become_one`): 702b joined two names the
    detector traded on one box; geometry never joins names now (a cup set
    where a bottle stood is two things). The two names stay listed, no alias."""
    book = _book(seed=("lamp",))
    for n in ("toy airplane", "model rocket"):
        book.propose([n])
    book.step()
    for i in range(voc.PROMOTE_TICKS + 10):
        a = "model rocket" if i % 2 else "toy airplane"
        book.observe([_box(a)], book.listed())
        book.step()
    assert book.aliases == voc.FIXED_ALIASES
    assert {"toy airplane", "model rocket"} <= set(book.listed())


def test_two_standing_names_traded_on_one_box_hold_nothing_for_the_nightly():
    """CHANGED BY BRIEF 702e (was `test_a_join_that_would_move_a_standing_name_
    waits_for_the_nightly`): no pair is held, and the nightly joins nothing."""
    book = _book(seed=("toy airplane", "model rocket"))
    for i in range(20):
        name = "toy airplane" if i % 2 else "model rocket"
        book.observe([_box(name)], book.listed())
        book.step()
    assert set(book.tier("standing")) == {"toy airplane", "model rocket"}
    assert "pending_joins" not in book.snapshot() and book.joins == []


def test_the_standing_set_changes_only_at_its_rebuild():
    book = _book(seed=("lamp", "desk"))
    for _ in range(voc.RECENT_HOLD_TICKS * 2):
        book.observe([], book.listed())
    book.step()
    assert set(book.tier("standing")) == {"lamp", "desk"}   # never confirmed, still standing
    book.apply_standing(["lamp", "speaker"], built="night")
    assert set(book.tier("standing")) == {"lamp", "speaker"}


def test_the_nightly_enters_at_three_hours_and_keeps_at_one():
    from mind import standing_objects as so

    assert (so.STANDING_ENTER_HOURS, so.STANDING_KEEP_HOURS, so.STANDING_SHARE) == (
        voc.STANDING_ENTER_HOURS, voc.STANDING_KEEP_HOURS, voc.SLOT_SHARES["standing"])
    out = so.rebuild({
        "tiers": {"standing": {"lamp": {}, "desk": {}}, "recent": {"mug": {}}},
        "day": {"lamp": {"hours": 1}, "desk": {"hours": 0}, "mug": {"hours": 3},
                "cup": {"hours": 2}, "rocket": {"hours": 9}, "toy plane": {"hours": 9}},
        "pending_joins": [["rocket", "toy plane"]]})
    # CHANGED BY BRIEF 702e: a held pair is not read; "toy plane" stands on
    # its own nine hours (it was dropped as the pair's alias).
    assert out["names"] == ["rocket", "toy plane", "mug", "lamp"]
    assert out["entered"] == ["mug", "rocket", "toy plane"] and out["left"] == ["desk"]
    assert out["joins"] == []


def test_the_nightly_writes_nothing_on_a_day_with_no_evidence():
    from mind import standing_objects as so

    class _S:
        sets: list = []

        def get(self, table, key):
            return None

        def set(self, *a, **k):
            self.sets.append(a)

    s = _S()
    assert so.nightly(s, None, _dt.date.fromtimestamp(0))["rebuilt"] is False
    assert s.sets == []


def test_the_standing_faculty_is_registered_in_the_night():
    from mind import faculties

    assert "standing_objects" in faculties.ENGINE_MODULES
    assert "standing_objects" in faculties.ORDER


# ======================================================================
# 5 and 6. IT IS SEEN; THE ENCODER RUNS OFF THE TICK
# ======================================================================


class _Faces:
    def __init__(self):
        self._frame = np.zeros((640, 640, 3), np.uint8)
        self.last = type("L", (), {"fresh": True, "etag": "e0", "frame_wh": (640, 640)})()


class _Store:
    def __init__(self, looks=()):
        self.looks = list(looks)
        self.sets: dict[str, dict] = {}

    def query(self, table, where=None, order=None, limit=None):
        assert table == "ledger" and where["event"] == pk.LOOK_EVENT
        floor = (where.get("id") or {}).get(">", -1)
        rows = [r for r in self.looks if r["id"] > floor]
        return list(reversed(rows))[:1] if order == "id desc" else rows

    def get(self, table, key):
        return self.sets.get(key)

    def set(self, table, key, value, *, writer):
        self.sets[key] = value

    def append(self, value, *, writer):
        pass


class _Encoder:
    def __init__(self, vectors):
        self.vectors = vectors
        self.calls = 0

    def encode(self, names):
        self.calls += 1
        return np.stack([self.vectors[n] for n in names])

    def close(self):
        pass


def _look_row(i, names):
    return {"id": i, "json": {"event": pk.LOOK_EVENT, pk.LOOK_OBJECTS: names}}


def test_a_looked_for_name_is_detecting_by_the_next_tick_after_its_encoding(tmp_path):
    speaker = onehot(9)
    det, _graph = _detector(tmp_path, [(speaker, (320, 320, 64, 64))])
    cache = te.FeatureCache(path=None)
    cache.put(["lamp", "desk"], np.stack([onehot(0), onehot(1)]))
    store = _Store()
    worker = voc.VocabularyWorker(store, cache,
                                  encoder_factory=lambda: _Encoder({"speaker": speaker}))
    book = voc.TierBook(det.classes, similar=voc.cosine(cache))
    t = [0.0]
    faces = _Faces()
    stage = obj.ObjectsStage(faces, detector=det, store=None, clock=lambda: t[0],
                             build=False, entities=False, rehydrate=False,
                             vocabulary=(book, worker), start_worker=False)

    def tick():
        t[0] += 1.0
        faces.last.etag = f"e{t[0]}"
        stage(FrameSlot(frame=None, fresh=True, camera="ok", age_s=0.0, dark_s=0.0,
                        frozen_s=0.0, camera_ok=True))
        return [d.raw_label for d in stage.last]

    worker.pump()                                    # the cursor adopts the newest look
    assert tick() == []
    store.looks.append(_look_row(1, ["speaker"]))
    assert tick() == []                              # the look is written, not yet read or encoded
    assert "speaker" not in det.classes
    worker.pump()                                    # off the tick: read and encoded
    assert cache.get("speaker") is not None
    assert tick() == ["speaker"]                     # the very next tick looks for it and finds it
    assert book.records["speaker"].trial_hits == 1


def test_the_stage_never_encodes_and_the_worker_publishes_the_row(tmp_path):
    det, _graph = _detector(tmp_path, [])
    cache = te.FeatureCache(path=None)
    cache.put(["lamp", "desk"], np.stack([onehot(0), onehot(1)]))
    enc = _Encoder({"speaker": onehot(9)})
    store = _Store([_look_row(1, ["speaker"])])
    worker = voc.VocabularyWorker(store, cache, encoder_factory=lambda: enc)
    worker.cursor = 0
    book = voc.TierBook(det.classes, similar=voc.cosine(cache))
    faces = _Faces()
    t = [0.0]
    stage = obj.ObjectsStage(faces, detector=det, store=None, clock=lambda: t[0],
                             build=False, entities=False, rehydrate=False,
                             vocabulary=(book, worker), start_worker=False)
    worker.pump()
    assert enc.calls == 1
    book.propose(["mug"])                            # named, not encoded
    enc.vectors["mug"] = onehot(11)
    for i in range(5):
        t[0] = float(i + 1)
        faces.last.etag = f"e{i}"
        stage(FrameSlot(frame=None, fresh=True, camera="ok", age_s=0.0, dark_s=0.0,
                        frozen_s=0.0, camera_ok=True))
    assert enc.calls == 1                            # the tick asked, the tick did not encode
    assert "mug" not in det.classes
    worker.pump()
    assert enc.calls == 2 and cache.get("mug") is not None
    row = store.sets[pk.VOCAB_STATE_KEY]["json"]
    assert row[pk.VOCAB_SIZE] == 3                      # lamp, desk, and speaker on trial
    assert set(row[pk.VOCAB_TIERS]["trial"]) == {"speaker"}
    assert set(row[pk.VOCAB_TIERS]) == {"standing", "recent", "trial"}
    assert row[pk.VOCAB_TIERS]["standing"]["lamp"]["source"] == "seed"
    assert "speaker" in {r["name"] for r in row["book"]}


def test_a_restart_carries_the_book_from_the_row():
    book = _book()
    book.propose(["speaker"])
    book.step()
    for _ in range(voc.PROMOTE_TICKS):
        book.observe([_box("speaker")], book.listed())
        book.step()
    row = json.loads(json.dumps(book.snapshot()))
    again = _book()
    again.restore(row)
    assert again.tier("recent") == ["speaker"]
    assert again.records["speaker"].confirmations == voc.PROMOTE_TICKS


def test_the_console_and_health_read_the_row():
    from brain.console import world_views

    book = _book()
    book.propose(["speaker"])
    book.step()
    snap = json.loads(json.dumps(book.snapshot()))

    class _S:
        def query(self, table, where=None, order=None, limit=None):
            return [{"key": pk.VOCAB_STATE_KEY, "json": snap}]

    view = world_views.vocabulary(_S(), limit=10, days=1, now=1_800_000_100.0)
    assert view["summary"]["size"] == 3 and view["summary"]["trial"] == 1
    assert [x["name"] for x in view["tiers"]["trial"]] == ["speaker"]
    assert view["summary"]["changes_last_hour"] == 1
    src = (REPO / "brain/src/brain/app.py").read_text()
    assert '"objects_list": objects_list' in src
    assert "/api/perception/vocabulary" in (REPO / "console/index.html").read_text()


def test_the_keys_are_declared_in_both_modules():
    for name in ("LOOK_OBJECTS", "LOOK_OBJECTS_REFUSED", "VOCAB_STATE_KEY", "STANDING_STATE_KEY",
                 "VOCAB_TIERS", "VOCAB_SIZE", "VOCAB_CHANGES_LAST_HOUR", "VOCAB_DAY"):
        assert getattr(bk, name) == getattr(pk, name)


# ======================================================================
# the tokenizer, and no plan in the tick
# ======================================================================


def test_the_tokenizer_is_clip_s_bpe_on_a_small_table():
    """CLIP's merge loop on a hand table: 'lamp' merges to one token, the
    end-of-word marker rides the last symbol, and a row is sot ... eot, 0-padded."""
    merges = [("l", "a"), ("la", "m"), ("lam", "p</w>"), ("d", "e"), ("de", "s")]
    tok = te.ClipTokenizer(merges)
    ids = tok.encode("Lamp")
    assert ids == [tok.encoder["lamp</w>"]]
    assert [tok.encoder["des"], tok.encoder["k</w>"]] == tok.encode("desk")
    row = tok(["lamp"])[0]
    assert row[0] == tok.sot and row[1] == tok.encoder["lamp</w>"] and row[2] == tok.eot
    assert not row[3:].any() and row.shape == (te.CONTEXT_LENGTH,)


def test_the_tokenizer_and_encoder_matched_the_shipped_ones_on_702s_names():
    got = json.loads((REPO / "bench/702b/raw/parity-trt.json").read_text())
    assert got["tokens_equal"] == got["names"] and not got["tokens_differ"]
    assert got["encoder_vs_torchscript"]["min_cos"] > 0.9999
    assert got["runtime"]["name"] == "tensorrt"


def test_the_near_name_bar_is_the_measured_one():
    got = json.loads((REPO / "bench/702b/raw/parity.json").read_text())
    above = [p for p in got["top_pairs"] if p[2] >= voc.NEAR_TEXT_COS]
    assert {(a, b) for a, b, _ in above} == {
        ("shelf", "shelve"), ("walk", "walking"), ("bookshelf", "bookcase"),
        ("computer monitor", "computer screen"), ("monitor", "computer monitor")}
    below = [p for p in got["top_pairs"] if p[2] < voc.NEAR_TEXT_COS]
    assert below[0][:2] == ["dvd", "cd"]


TICK_MODULES = ("objects.py", "vocabulary.py", "text_encoder.py", "detect_objects.py", "tick.py")


def test_no_plan_is_built_in_the_tick():
    """No module the tick loads calls the builder or imports the offline tool,
    and a missing encoder plan is an error, not a build."""
    base = REPO / "perception/src/perception"
    for name in TICK_MODULES:
        tree = ast.parse((base / name).read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                assert node.module not in ("object_plans", "perception.object_plans"), name
                assert "build_engine" not in [a.name for a in node.names], name
            if isinstance(node, ast.Attribute):
                assert node.attr != "build_engine", name
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                assert node.value != "PERCEPTION_TRT_BUILD", name


def test_a_missing_encoder_plan_fails_without_building(tmp_path, monkeypatch):
    monkeypatch.delenv("PERCEPTION_TRT_BUILD", raising=False)
    import perception.onnx_runtimes as rt

    built = []
    monkeypatch.setattr(rt, "build_engine", lambda *a, **k: built.append(a))
    (tmp_path / te.BPE_NAME).write_bytes(b"")
    with pytest.raises(RuntimeError, match="no inference runtime"):
        te.TextEncoder(model_dir=tmp_path, tokenizer=te.ClipTokenizer([]), prefer="tensorrt")
    assert built == []
