"""Task 36 Part D: the write path honours the tombstone; state moves with the bank.

TWO DEFECTS, BOTH MEASURED ON gx10-1 ON 2026-09-13 AND NEITHER FIXED THAT NIGHT.

D.1 -- THE TOMBSTONE IS INVISIBLE TO THE WRITER (results 35, W.8). After the
Part C.2 repair retired `anon:450ed9` into `id:Ryan`,

    SELECT ts FROM ledger WHERE source='perception'
      AND json_extract(json,'$.event')='person.enter'
      AND json_extract(json,'$.key')='anon:450ed9'

returned **eight rows between 20:52:21.067Z and 21:20:18.185Z**, against an
`entities` row whose `merged_into` was already `id:Ryan` and whose `last_seen`
kept advancing. A track is born at the anonymous key and migrates to the named
one, and nothing on the write path asked whether the row it was about to touch
had been retired. `persons_store.load` skips retired banks on the READ side
(`retired_banks_skipped` 4), so "one row per person, kept" (results 35 C.3) held
on the read side only.

D.2 -- THE STATE ENTRY DOES NOT MOVE WITH THE BANK (results 35, G.4). At the
20:52 start `persons_store.load` read `wake_fired: 0` of 1 restored with
`persons_without_state: 1`: Ryan's live pid at the stop was `f1d0c1`, the repair
made `450ed9` canonical, and `450ed9` had a bank in `face_prototypes` with no
entry in `state.perception.persons`. The loader took its documented conservative
branch and **re-armed his dwell wake**. It healed by itself on the next save,
which is precisely why it would be rediscovered rather than remembered.

    The general rule: any pid whose bank exists while its pid is absent from
    the state row comes back re-armed -- which is exactly what a merge or a
    repair that changes the canonical pid produces.

WHAT THIS FILE PINS.

  1. `load_gallery` carries the retirement pointer out of the `entities` query
     it already runs, and `Gallery.canonical_key` follows it (chains and
     cycles included).
  2. Every `entities` write and every room event row resolves `merged_into`
     first and lands on the surviving row.
  3. The redirect is COUNTED and the count is published into the ledger on the
     tick summary's own cadence -- live, not only in the replay report. Task 35
     Part G added `wakes_withheld_labelled` and it reached the replay report
     only (`tick.py:1293`, inside `_replay`); `SELECT COUNT(*) FROM ledger
     WHERE source='perception' AND json LIKE '%wakes_withheld_labelled%'` -> 0.
     That is the mistake this counter must not repeat.
  4. THE REPAIR FIXTURE, the `450ed9` case exactly: a bank under the canonical
     pid, no state entry for it, and the retired pid's state entry still
     present. The survivor comes back with `wake_fired` TRUE.
  5. A CONSOLIDATE MERGE OF TWO ANONYMOUS PIDS is recorded as a retirement, so
     the merge survives the restart and the survivor is not re-armed. This is
     the case task 35 Part G.2's gate does NOT cover: G withholds the unknown
     dwell wake for a pid bound to a LABELLED person, and neither pid here has
     a name.
  6. One dwell wake per person across the merge, counted across the restart.

These run offline: no ONNX, no GPU, no camera, no store socket.
"""

from __future__ import annotations

import numpy as np
import pytest
from perception.align import Pose
from perception.detect_faces import Detection
from perception.faces_stage import Face, FrameFaces
from perception.gallery import Gallery, Match, load_gallery
from perception.people import Event, PersonsStage
from perception.persons import (
    ANON_WAKE_DWELL_S,
    AnonLedger,
    Person,
    Prototype,
)
from perception.persons_store import LedgerStore
from perception.room import RETIRED_REPORT_EVERY_S, RETIRED_WRITE_EVENT, RoomStage
from perception.tick import FrameSlot, LogLedger

from perception import persons as persons_mod

TICK = 0.125
DIM = 512


# ------------------------------------------------------------------ vectors


def axis(i: int) -> np.ndarray:
    v = np.zeros(DIM, dtype=np.float32)
    v[i] = 1.0
    return v


def at_cos(base: np.ndarray, target: float, *, other: int = 400) -> np.ndarray:
    perp = axis(other)
    perp = perp - float(np.dot(perp, base)) * base
    perp /= float(np.linalg.norm(perp))
    v = target * base + float(np.sqrt(max(0.0, 1.0 - target * target))) * perp
    return (v / float(np.linalg.norm(v))).astype(np.float32)


RYAN = axis(0)
#: Two banks that `AnonLedger.consolidate` will fold together: its bar is
#: `CONSOLIDATE_MIN_PAIRS` 3 pairs at `CONSOLIDATE_MIN_COS` 0.6.
NEAR = at_cos(RYAN, 0.95)


def _bank(vectors, *, ts: float = 0.0, bucket0: int = 0) -> list[Prototype]:
    return [Prototype(bucket=(bucket0, 0, i), vector=np.asarray(v, dtype=np.float32),
                      ts=ts + i, quality=None)
            for i, v in enumerate(vectors)]


# ------------------------------------------------------------------ the rig


#: TASK 112 C.13: THE REAL `Match`, NOT A STAND-IN OF THE SAME NAME.
#:
#: Seven test files carried their own hand-written `_Match` with the five fields
#: the tracker happened to read. `Match` gained `gap` and two of the seven raised
#: `AttributeError` while five sat latent, breaking only once their path reached
#: the new attribute. That is the hand-written-fixture fault multiplied by seven
#: -- and the tempting repair, `getattr(det.match, "gap", None)` in the tracker,
#: would have let every future divergence pass in silence. Built from the real
#: class, a field added to `Match` is a field this fixture has.
def _match(label: str, score: float, *, gap: float | None = None) -> Match:
    return Match(label=label, key=label, score=score, best=score, n_compared=1,
                 gap=gap)


#: TASK 113 B.3: A PERSON MOVES. The guard refuses a pid to a bbox that never
#: moved, so a fixture that means a person calls this and one that means a
#: photograph calls `face` directly and says so.
MOVE_PX_PER_TICK = 3.0


def moving_face(*args, tick_n: int = 0, **kw):
    return face(*args, **{**kw, "x": kw.get("x", 860.0) + MOVE_PX_PER_TICK * tick_n})


def face(x: float = 860.0, *, emb, label: str | None = None,
         cos: float = 0.0) -> Face:
    det = Detection(
        bbox=(x, 440.0, x + 200.0, 640.0), score=0.9,
        landmarks=np.zeros((5, 2), dtype=np.float32),
        pose=Pose(yaw_ratio=0.1, eye_roll_deg=0.0),
        admitted=True, identifiable=True,
    )
    return Face(detection=det, embedding=emb,
                match=_match(label, cos) if label else None)


class _StubFaces:
    """A `FaceStage` seen through the attributes the stages read."""

    def __init__(self, gallery: Gallery | None = None) -> None:
        self.last = FrameFaces(fresh=False, camera="ok", age_s=float("inf"))
        self.frame = None
        self.gallery = gallery if gallery is not None else Gallery()

    def see(self, faces) -> None:
        self.last = FrameFaces(fresh=True, camera="ok", age_s=0.0,
                               faces=list(faces), frame_wh=(1920, 1080))

    def blind(self) -> None:
        self.last = FrameFaces(fresh=False, camera="ok", age_s=99.0,
                               frame_wh=(1920, 1080))


def slot() -> FrameSlot:
    return FrameSlot(frame=None, fresh=True, age_s=0.0, camera="ok",
                     camera_ok=True, dark_s=0.0, frozen_s=0.0)


class Rig:
    """B.2 + B.3 with both clocks under the test's hand and a real gallery."""

    def __init__(self, gallery: Gallery | None = None) -> None:
        self.mono = [1000.0]
        self.wall = [1_800_000_000.0]
        self.faces = _StubFaces(gallery)
        self.persons = PersonsStage(self.faces, clock=lambda: self.mono[0])
        self.store = LogLedger("test")
        self.room = RoomStage(self.persons, faces=self.faces, store=self.store,
                              wall=lambda: self.wall[0])

    def tick(self, faces=(), *, dt: float = TICK) -> None:
        if faces:
            self.faces.see(faces)
        else:
            self.faces.blind()
        self.persons.assign_stage(None)
        self.persons.update_stage(None)
        self.room(slot())
        self.mono[0] += dt
        self.wall[0] += dt

    def run(self, seconds: float, faces=()) -> None:
        end = self.mono[0] + seconds
        _n = 0
        while self.mono[0] < end:
            self.tick(faces(_n) if callable(faces) else faces)
            _n += 1

    def entity_keys(self) -> list[str]:
        return [k for t, k, _ in self.store.sets if t == "entities"]

    def event_rows(self, event: str) -> list[dict]:
        return [r for r in self.store.rows if r.get("event") == event]


class _Store:
    """The three methods `LedgerStore` needs, over a dict of tables."""

    def __init__(self) -> None:
        self.tables: dict[str, dict[str, dict]] = {}

    def set(self, table, key, value, writer=""):  # noqa: ARG002
        self.tables.setdefault(table, {})[key] = dict(value)

    def get(self, table, key):
        return self.tables.get(table, {}).get(key)

    def query(self, table, where=None, order=None, limit=None):  # noqa: ARG002
        return [{"key": key, **value}
                for key, value in self.tables.get(table, {}).items()]


# =====================================================================
# D.1.0 the gallery carries the tombstone out of the query it already runs
# =====================================================================


def test_the_gallery_carries_the_retirement_pointer():
    """`load_gallery` already reads `merged_into` to SKIP a retired row
    (`gallery.py`, "belt and braces"); it threw the pointer away. The write
    path needs it, and it is one dict off a query that already runs -- no
    second query, refreshed on the same 60 s `reload_gallery` pass."""
    rows = {
        "entities": [
            {"key": "id:Ryan", "kind": "person", "label": "Ryan",
             "face_person_id": "450ed9"},
            {"key": "anon:450ed9", "kind": "person", "label": None,
             "face_person_id": "450ed9", "merged_into": "id:Ryan"},
            {"key": "anon:7e02e9", "kind": "person", "label": None,
             "face_person_id": "7e02e9"},
        ],
        "face_prototypes": [
            {"person_key": "anon:450ed9", "prototype_index": 0,
             "embedding": [float(v) for v in RYAN]},
        ],
    }
    gallery = load_gallery(lambda table, **_kw: rows.get(table, []))

    assert gallery.canonical_key("anon:450ed9") == "id:Ryan", (
        "the row results 35 W.8 counted eight person.enter rows against")
    assert gallery.canonical_key("anon:7e02e9") == "anon:7e02e9"
    assert gallery.canonical_key("id:Ryan") == "id:Ryan"
    assert gallery.retired == {"anon:450ed9": "id:Ryan"}
    # The skip on the read side is unchanged: a retired row is still not a
    # gallery entry, and the provenance still counts it.
    assert gallery.keys() == ["id:Ryan"]
    assert gallery.provenance["merged_rows"] == 1


def test_the_pointer_is_followed_through_a_chain_and_survives_a_cycle():
    """`merged_into` is written by the enrolment side and by the one-time
    repair, neither of which promises a single hop -- a pid retired into a pid
    that is later retired into a name is two hops. A cycle cannot be produced
    by either writer, and a resolver that loops for ever on a table somebody
    hand-edited would take the tick with it, so the walk is bounded."""
    chain = Gallery(retired={"anon:a": "anon:b", "anon:b": "id:Ryan"})
    assert chain.canonical_key("anon:a") == "id:Ryan"

    loop = Gallery(retired={"anon:a": "anon:b", "anon:b": "anon:a"})
    assert loop.canonical_key("anon:a") in {"anon:a", "anon:b"}

    # A pointer at a row nobody kept is still a pointer; the writer follows it
    # rather than inventing a survivor.
    assert Gallery(retired={"anon:a": "id:Gone"}).canonical_key("anon:a") == "id:Gone"
    # And a gallery built with no tombstones resolves everything to itself,
    # which is what keeps every caller that never heard of this safe.
    assert Gallery().canonical_key("anon:a") == "anon:a"


# =====================================================================
# D.1.1 every write resolves the pointer first
# =====================================================================


def _room(retired: dict[str, str]) -> Rig:
    return Rig(Gallery(people={"id:Ryan": [RYAN]}, labels={"id:Ryan": "Ryan"},
                       pids={"id:Ryan": "450ed9"}, retired=retired))


def test_an_entities_write_to_a_retired_row_goes_to_the_survivor():
    """W.8's second half: `entities.anon:450ed9.last_seen` kept advancing on a
    row whose `merged_into` was already `id:Ryan`."""
    rig = _room({"anon:450ed9": "id:Ryan"})
    rig.room._set_entity("anon:450ed9", {"kind": "person", "last_seen": "x"})

    written = [(k, v) for t, k, v in rig.store.sets if t == "entities"]
    assert [k for k, _ in written] == ["id:Ryan"], (
        "the tombstone is still invisible to the writer")
    assert rig.room.counters.retired_entity_writes == 1
    assert rig.room.counters.entity_writes == 1


def test_a_room_event_for_a_retired_key_is_written_to_the_survivor():
    """The eight rows themselves. The row keeps `retired_from` so the redirect
    is auditable from the row and not only from a counter."""
    rig = _room({"anon:450ed9": "id:Ryan"})
    rig.room._ledger_event(Event(type="person.enter", at=1000.0,
                                 key="anon:450ed9", identity=None, pid="450ed9"))

    rows = rig.event_rows("person.enter")
    assert len(rows) == 1
    assert rows[0]["key"] == "id:Ryan", "the retired key is still on the row"
    assert rows[0]["retired_from"] == "anon:450ed9"
    assert rig.room.counters.retired_events == 1


def test_a_live_run_writes_nothing_to_the_retired_row(monkeypatch):
    """End to end, through the stages, with the pid the box actually saw.

    The mint is pinned to `450ed9` so the tombstone can be in place BEFORE the
    first sighting -- which is the live ordering: the repair ran at 20:51 and
    the eight rows start at 20:52:21.067Z.
    """
    monkeypatch.setattr(persons_mod.secrets, "token_hex", lambda _n: "450ed9")
    rig = _room({"anon:450ed9": "id:Ryan"})
    rig.run(40.0, lambda n: [moving_face(emb=RYAN, tick_n=n)])

    keys = rig.entity_keys()
    assert keys, "the run wrote no entities rows at all; the rig is not exercising it"
    assert "anon:450ed9" not in keys, (
        f"still writing the retired row: {sorted(set(keys))}")
    assert "id:Ryan" in keys
    enters = rig.event_rows("person.enter")
    assert enters, "nobody entered the room"
    #: **`person.enter` IS KEYED `tr:` NOW, AND THAT IS THE LADDER WORKING.**
    #:
    #: This asserted `id:Ryan` on every enter. After task 113 B.3 the mint waits
    #: for the track to move or be recognised, while admission still counts
    #: detections -- so the enter fires first and rules 5's ladder gives a face
    #: with no pid its third rung, `tr:<track>`. The pre-guard distribution is
    #: TASK 35 PART C's, not results 113 Part A's -- my own miscitation here on
    #: 2026-09-28 sent gx10-1 looking for it in the wrong file (329 of 372 enters
    #: `anon:`, 34 `tr:`, 9 `id:`, over the rows from the store's first
    #: (2026-09-12T01:34:40.868Z) through 2026-09-13T10:37:17.983Z); the
    #: guard moves that towards `tr:`, and a consumer joining an enter to a pid
    #: must follow the `was_key` edge rather than read the enter's key.
    #:
    #: What this test is FOR is unchanged and still asserted above: the retired
    #: row is never written, and the entity ends up `id:Ryan`.
    assert all(not r["key"].startswith("anon:450ed9") for r in enters), (
        f"an enter was keyed on the retired row: {[r['key'] for r in enters]}")
    assert {r["key"] for r in enters} <= {"tr:450ed9", "id:Ryan"}, (
        f"person.enter keys: {[r['key'] for r in enters]}")
    assert rig.room.counters.retired_entity_writes > 0


def test_a_row_that_is_not_retired_is_written_where_it_says():
    """Seen to fail in the other direction: a redirect that fires on every row
    would pass every assertion above and be catastrophic."""
    rig = _room({"anon:450ed9": "id:Ryan"})
    rig.room._set_entity("anon:7e02e9", {"kind": "person", "last_seen": "x"})
    assert [k for t, k, _ in rig.store.sets if t == "entities"] == ["anon:7e02e9"]
    assert rig.room.counters.retired_entity_writes == 0
    assert rig.room.counters.retired_writes == 0


def test_a_departure_on_a_retired_key_does_not_close_a_live_survivor():
    """The one way the redirect could be worse than the defect.

    A departure writes the row one last time at `ABSENT_CONFIDENCE` 0.0, which
    is how `entities` says "gone" in a table with no delete. Redirected
    blindly, a departure on `anon:450ed9` writes that zero over `id:Ryan` --
    and `brain/context/blocks.py` renders confidence, so the robot would be
    told Ryan left while Ryan is in the frame. Two live tracks is exactly the
    state a retired row exists in, so this is not hypothetical.
    """
    rig = _room({"anon:450ed9": "id:Ryan"})
    rig.room._entity_rows = {"anon:450ed9": {"kind": "person", "confidence": 1.0}}
    rig.room.persons.last_events = [Event(type="person.leave", at=1000.0,
                                          key="anon:450ed9", identity=None,
                                          pid="450ed9")]
    # `id:Ryan` is in the room this tick, under its own key.
    rows = {"id:Ryan": {"kind": "person", "label": "Ryan", "confidence": 1.0,
                        "last_seen": "now"}}
    rig.room.entity_rows = lambda *a, **k: dict(rows)
    rig.room._write_entities({}, mono=1000.0, wall=1_800_000_000.0)

    written = [(k, v) for t, k, v in rig.store.sets if t == "entities"]
    assert [k for k, _ in written] == ["id:Ryan"]
    assert written[0][1]["confidence"] == 1.0, (
        "the departure of the retired row closed the survivor")
    assert rig.room.counters.retired_departures_dropped == 1

    # With the survivor NOT in the room, the departure is redirected normally:
    # one row per person, and it is the surviving row that says "gone".
    rig.store.sets.clear()
    rig.room.entity_rows = lambda *a, **k: {}
    rig.room._write_entities({}, mono=1000.0, wall=1_800_000_000.0)
    written = [(k, v) for t, k, v in rig.store.sets if t == "entities"]
    assert [k for k, _ in written] == ["id:Ryan"]
    assert written[0][1]["confidence"] == 0.0


def test_no_gallery_means_no_redirect_and_no_crash():
    """A replay and a box with no store socket have no gallery to ask. The
    write path must behave exactly as it did before this part."""
    rig = Rig()
    rig.faces.gallery = None
    rig.room._set_entity("anon:450ed9", {"kind": "person"})
    assert [k for t, k, _ in rig.store.sets if t == "entities"] == ["anon:450ed9"]
    assert rig.room.counters.retired_writes == 0


# =====================================================================
# D.1.2 the count is visible LIVE, which is the whole point of counting it
# =====================================================================


def test_the_redirect_is_published_to_the_ledger_on_the_summary_cadence():
    """Task 35 Part G.6's finding, not repeated: `wakes_withheld_labelled`
    lives on `AnonLedger.describe()`, `PersonsStage.describe()` carries it, and
    the only caller is `tick.py:1293` inside `_replay` -- so it reached the
    replay report and never a row. `RoomCounters` is in exactly the same
    position (`tick.summary_row`'s `stages` block is the timing ring's
    p50/p95/max/mean/n and carries no stage counter at all), so the room
    publishes its own row rather than assuming somebody else will."""
    rig = _room({"anon:450ed9": "id:Ryan"})
    rig.tick()
    assert not rig.event_rows(RETIRED_WRITE_EVENT), "nothing has been redirected yet"

    rig.room._set_entity("anon:450ed9", {"kind": "person", "last_seen": "x"})
    rig.tick()
    rows = rig.event_rows(RETIRED_WRITE_EVENT)
    assert len(rows) == 1, "the first redirect is reported at once, not in a minute"
    assert rows[0]["entity_writes"] == 1
    assert rows[0]["total"] == 1
    assert rows[0]["keys"] == {"anon:450ed9": "id:Ryan"}

    # ... and then at most once per window, so a person sitting in front of a
    # retired row cannot turn this into eight rows a second.
    for _ in range(40):
        rig.room._set_entity("anon:450ed9", {"kind": "person", "last_seen": "y"})
        rig.tick()
    assert len(rig.event_rows(RETIRED_WRITE_EVENT)) == 1

    rig.mono[0] += RETIRED_REPORT_EVERY_S
    rig.room._set_entity("anon:450ed9", {"kind": "person", "last_seen": "z"})
    rig.tick()
    rows = rig.event_rows(RETIRED_WRITE_EVENT)
    assert len(rows) == 2
    assert rows[1]["total"] == 1 + 40 + 1, "the total is cumulative"
    assert rows[1]["entity_writes"] == 41, "the window's own count is the window's"


def test_the_counter_is_on_the_stage_report_too():
    rig = _room({"anon:450ed9": "id:Ryan"})
    rig.room._set_entity("anon:450ed9", {"kind": "person"})
    counters = rig.room.describe()["counters"]
    assert counters["retired_entity_writes"] == 1
    assert counters["retired_events"] == 0


# =====================================================================
# D.2 the state entry moves with the bank
# =====================================================================


def _repair_fixture(store: _Store, *, wall: float) -> None:
    """THE 450ed9 CASE, built exactly as the box held it at 2026-09-13T20:52Z.

    `bench/35/gx10-1/repair_one_bank.py` step 4 adds `merged[<pid>] = {"into":
    <keep pid>}` to `state.perception.persons` and leaves `payload["persons"]`
    alone -- so Ryan's live pid at the stop (`f1d0c1`) keeps its state entry,
    with `wake_fired` true, and `450ed9` -- which the repair made canonical --
    has twelve prototypes in `face_prototypes` and no state entry at all.
    """
    from perception.persons_store import iso, vector_bytes

    for index in range(12):
        store.set("face_prototypes", f"anon:450ed9#{index}", {
            "person_key": "anon:450ed9", "prototype_index": index,
            "embedding": vector_bytes(at_cos(RYAN, 0.99, other=10 + index)),
            "bucket": f"0,0,{index}", "quality": 0.9,
            "first_seen": iso(wall - 7200.0), "last_seen": iso(wall - 60.0),
        })
    store.set("state", "perception.persons", {"json": {
        "version": 1, "ts": iso(wall - 60.0), "theta": 0.48,
        "persons": [{
            "pid": "f1d0c1", "entity_key": "anon:f1d0c1",
            "first_seen": iso(wall - 7200.0), "last_seen": iso(wall - 60.0),
            "visit_start": iso(wall - 3600.0), "last_matched": iso(wall - 60.0),
            "observations": 412, "wake_fired": True,
            "wake_fired_at": iso(wall - 3580.0), "prototypes": 12,
        }],
        "merged": {"f1d0c1": {"pid": "f1d0c1", "into": "450ed9",
                              "absorbed": 12, "refused": 0, "by": "task35.repair"}},
    }})


def test_the_repair_fixture_brings_450ed9_back_greeted():
    """results 35 G.4: `persons_store.load.wake_fired: 0` of 1 restored with
    `persons_without_state: 1`, and the loader's conservative branch re-armed
    Ryan's dwell wake twenty seconds after the robot greeted him by name."""
    wall = 1_800_000_000.0
    store = _Store()
    _repair_fixture(store, wall=wall)

    ledger = AnonLedger()
    record = LedgerStore(store, wall=lambda: wall).load(ledger, now=5000.0)

    assert record["persons"] == 1 and list(ledger.persons) == ["450ed9"]
    assert record["wake_fired"] == 1, (
        "the survivor came back re-armed: G.4's defect, live")
    assert record["persons_without_state"] == 0
    assert record["state_carried_from_merged"] == 1
    person = ledger.persons["450ed9"]
    assert person.wake_fired is True
    assert person.wake_fired_at is not None
    assert person.observations == 412, "the visit came with the bank"
    # The dwell clock is the retired pid's, not this process's start: a visit
    # that was three thousand six hundred seconds old does not begin again.
    assert person.dwell_s(5000.0) == pytest.approx(3600.0, abs=1.0)
    # And the rule it serves, in the units rules 5 writes it in. G.2's gate is
    # deliberately handed nothing: `labelled_pids` is empty, because until the
    # gallery names him this pid is anonymous to the ledger, and G.2 is what
    # MASKED this case on the night it was found.
    ledger._live_tokens.add("450ed9")
    assert ledger.due_wakes(5000.0, labelled_pids=()) == [], (
        "the robot asks the man it just greeted by name who he is")
    assert ledger.wakes_withheld_labelled == 0


def test_the_carried_entry_does_not_overwrite_one_the_survivor_already_has():
    """A merge whose survivor has its own state entry keeps the survivor's,
    with `wake_fired` sticky -- the same rule `AnonLedger.merge_into` applies
    in memory. Seen to fail in the other direction: a carry that clobbered the
    live entry would move the dwell clock backwards on every restart."""
    from perception.persons_store import iso, vector_bytes

    wall = 1_800_000_000.0
    store = _Store()
    _repair_fixture(store, wall=wall)
    state = store.get("state", "perception.persons")["json"]
    state["persons"].append({
        "pid": "450ed9", "entity_key": "anon:450ed9",
        "first_seen": iso(wall - 600.0), "last_seen": iso(wall - 10.0),
        "visit_start": iso(wall - 300.0), "last_matched": iso(wall - 10.0),
        "observations": 9, "wake_fired": False, "wake_fired_at": None,
        "prototypes": 12,
    })
    store.set("state", "perception.persons", {"json": state})
    assert vector_bytes(RYAN) is not None  # the fixture's vectors are real width

    ledger = AnonLedger()
    LedgerStore(store, wall=lambda: wall).load(ledger, now=5000.0)
    person = ledger.persons["450ed9"]
    assert person.wake_fired is True, "wake_fired is sticky across the carry"
    assert person.observations == 412 + 9
    # `last_seen` is the newer of the two; the survivor's own entry is newer.
    assert person.last_seen == pytest.approx(5000.0 - 10.0, abs=0.01)


def test_a_retirement_with_no_survivor_carries_nothing():
    """The repair's phantom branch writes `merged[pid] = {"into": None}` -- an
    anonymous bank whose pid never resolved to anybody. There is nowhere to
    carry the entry to, and inventing a person called `anon:None` would be
    worse than the defect."""
    wall = 1_800_000_000.0
    store = _Store()
    _repair_fixture(store, wall=wall)
    state = store.get("state", "perception.persons")["json"]
    state["merged"]["dead01"] = {"pid": "dead01", "into": None,
                                 "retired_reason": "phantom_bank"}
    state["merged"]["dead02"] = {"pid": "dead02", "into": ""}
    store.set("state", "perception.persons", {"json": state})

    ledger = AnonLedger()
    record = LedgerStore(store, wall=lambda: wall).load(ledger, now=5000.0)
    assert list(ledger.persons) == ["450ed9"]
    assert record["state_carried_from_merged"] == 1


# =====================================================================
# D.2.2 the consolidate merge of two ANONYMOUS pids -- the case G does not cover
# =====================================================================


def test_a_consolidate_merge_records_the_retirement():
    """`AnonLedger.merge_into` records `self.merged[gone]`; `consolidate` --
    rules 5's "merge persons with >= 3 prototype pairs at cos >= 0.6" -- did
    not. So the survivor kept `wake_fired` in memory and the store was left
    with a bank nothing pointed away from."""
    ledger = AnonLedger()
    ledger.persons["aaa111"] = Person(pid="aaa111", prototypes=_bank([RYAN] * 4),
                                      first_seen=900.0, last_seen=990.0,
                                      visit_start=900.0, wake_fired=True,
                                      wake_fired_at=920.0, observations=40)
    ledger.persons["bbb222"] = Person(pid="bbb222",
                                      prototypes=_bank([NEAR] * 4, bucket0=1),
                                      first_seen=950.0, last_seen=995.0,
                                      visit_start=950.0, observations=10)

    assert ledger.consolidate(1000.0) == 1
    assert list(ledger.persons) == ["aaa111"]
    assert ledger.merged["bbb222"]["into"] == "aaa111", (
        "the merge left no retirement behind, so nothing keeps it merged")
    assert ledger.merged["bbb222"]["by"] == "consolidate"


def test_an_anonymous_merge_is_not_re_armed_by_the_restart():
    """THE CASE TASK 35 PART G.2 DOES NOT CLOSE. G withholds the unknown dwell
    wake when the pid is bound to a LABELLED person; neither pid here has a
    name, so the gate never looks at them. Before this part the retired pid's
    bank came back out of `face_prototypes` with no state entry, `wake_fired`
    False -- and the person the robot had already asked about was owed a second
    "someone whose face you have not registered" twenty seconds later."""
    wall = 1_800_000_000.0
    store = _Store()
    saver = LedgerStore(store, wall=lambda: wall)

    before = AnonLedger()
    before.persons["aaa111"] = Person(pid="aaa111", prototypes=_bank([RYAN] * 4),
                                      first_seen=900.0, last_seen=990.0,
                                      visit_start=900.0, wake_fired=True,
                                      wake_fired_at=920.0)
    before.persons["bbb222"] = Person(pid="bbb222",
                                      prototypes=_bank([NEAR] * 4, bucket0=1),
                                      first_seen=950.0, last_seen=995.0,
                                      visit_start=950.0)
    saver.save(before, now=1000.0)
    assert {"anon:aaa111#0", "anon:bbb222#0"} <= set(store.tables["face_prototypes"])

    before.consolidate(1001.0)
    saver.save(before, now=1001.0)

    after = AnonLedger()
    record = LedgerStore(store, wall=lambda: wall).load(after, now=5000.0)
    assert list(after.persons) == ["aaa111"], (
        f"the restart rebuilt the merged bank: {sorted(after.persons)}")
    assert record["retired_banks_skipped"] == 1
    assert record["persons_without_state"] == 0
    assert after.persons["aaa111"].wake_fired is True


def test_one_dwell_wake_per_person_across_the_merge():
    """The rule, end to end and in the units it is written in: rules 5, "One
    wake per person" -- `dwell_s >= ANON_WAKE_DWELL_S` and not `wake_fired`.

    The merged pid is the one that had NOT been greeted, and the survivor is
    the one that had. A second wake after the restart is the defect.
    """
    wall = 1_800_000_000.0
    store = _Store()
    saver = LedgerStore(store, wall=lambda: wall)

    before = AnonLedger()
    # `aaa111` was greeted at 920.0; `bbb222` is the re-mint of the same face.
    before.persons["aaa111"] = Person(pid="aaa111", prototypes=_bank([RYAN] * 4),
                                      first_seen=900.0, last_seen=990.0,
                                      visit_start=900.0, wake_fired=True,
                                      wake_fired_at=920.0)
    before.persons["bbb222"] = Person(pid="bbb222",
                                      prototypes=_bank([NEAR] * 4, bucket0=1),
                                      first_seen=950.0, last_seen=995.0,
                                      visit_start=950.0)
    saver.save(before, now=1000.0)
    before.consolidate(1001.0)
    saver.save(before, now=1001.0)

    after = AnonLedger()
    LedgerStore(store, wall=lambda: wall).load(after, now=5000.0)
    # EVERY restored pid is put in front of the camera, not just the survivor.
    # The defect is that the RETIRED pid comes back as a second person with
    # `wake_fired` False, so a test that only looked at the survivor would
    # pass while the robot asked the same face who it was a second time.
    for pid in after.persons:
        after._live_tokens.add(pid)
    # Well past the dwell bar, and with no label anywhere: G.2's gate is not
    # what is being tested here and is handed nothing to withhold on.
    now = max(p.visit_start for p in after.persons.values()) + ANON_WAKE_DWELL_S + 5.0
    assert after.due_wakes(now, labelled_pids=()) == [], (
        "a second unknown dwell wake for a person already greeted: "
        f"{sorted(after.persons)}")
    assert after.wakes_withheld_labelled == 0, (
        "G.2's gate would have masked this; it must not be what passed it")


def test_a_track_that_lives_and_dies_on_the_rung_writes_no_durable_row():
    """**THE SECOND WRITER, found by gx10-1's R5 red on the golden sequences
    and by its read of 90 `tr:` rows in the live table (2026-09-28T06:58:21Z,
    pre-B.3): 90 live, 0 ever named, given a pid, merged or retired, since
    2026-09-12.**

    `entity_rows` refuses to persist a `tr:<track_id>` row and says why at
    `room.py:1012-1017` -- "`entities` is the durable WHO table; a track id is
    not a who", and such a row "can never be matched, merged, named or retired
    -- it is a tombstone the minute it is written, and `entities` cannot delete
    one".

    **`_departed_rows` was not covered by that guard.** It builds one row per
    `person.leave` from `self._entity_rows.get(event.key) or fallback`, and for
    a rung key there IS no entry -- because the guard skipped it -- so the
    `fallback` mints the very row the guard exists to prevent, at the moment
    the person is gone for good. One guard on the live path, none on the
    departure, and the departure is the one that lasts.

    Pre-existing, and task 113 B.3 MULTIPLIES it rather than causes it: the
    mint guard refuses a face that has not moved, and a picture on a wall or a
    face in profile is exactly the track that now lives and dies on the rung.
    """
    rig = _room({})
    rig.room._entity_rows = {}
    rig.room.entity_rows = lambda *a, **k: {}
    rig.room.persons.last_events = [Event(type="person.leave", at=1000.0,
                                          key="tr:6c1d52", identity=None,
                                          pid=None)]
    rig.room._write_entities({}, mono=1000.0, wall=1_800_000_000.0)

    written = [k for t, k, _ in rig.store.sets if t == "entities"]
    assert written == [], (
        "a departure minted the durable `tr:` row the live path refuses: "
        f"{written}")


def test_the_departure_guard_does_not_silence_a_departure_that_has_a_who():
    """The assertion is not deleted, only narrowed to what the live guard
    already says. A departure carrying a pid or a name still closes its row at
    `ABSENT_CONFIDENCE`, which is how a table with no delete says "gone" -- and
    that is every departure the robot actually cares about."""
    rig = _room({})
    rig.room._entity_rows = {}
    rig.room.entity_rows = lambda *a, **k: {}
    rig.room.persons.last_events = [Event(type="person.leave", at=1000.0,
                                          key="anon:450ed9", identity=None,
                                          pid="450ed9")]
    rig.room._write_entities({}, mono=1000.0, wall=1_800_000_000.0)
    written = [(k, v) for t, k, v in rig.store.sets if t == "entities"]
    assert [k for k, _ in written] == ["anon:450ed9"]
    assert written[0][1]["confidence"] == 0.0

    # ...and a NAMED departure, the other half of the live guard's condition.
    rig.store.sets.clear()
    rig.room.persons.last_events = [Event(type="person.leave", at=1000.0,
                                          key="id:Ryan", identity="Ryan",
                                          pid=None)]
    rig.room._write_entities({}, mono=1000.0, wall=1_800_000_000.0)
    assert [k for t, k, _ in rig.store.sets if t == "entities"] == ["id:Ryan"]


def test_a_rung_departure_still_closes_a_row_that_already_exists():
    """The narrow case the guard must NOT take: a `tr:` row that is already in
    the durable table (one of the 90) and whose track then departs. The row
    exists, nothing this guard does can unwrite it, and leaving it at its last
    live confidence would say "present" for ever. It is closed."""
    rig = _room({})
    rig.room._entity_rows = {"tr:6c1d52": {"kind": "person", "confidence": 1.0}}
    rig.room.entity_rows = lambda *a, **k: {}
    rig.room.persons.last_events = [Event(type="person.leave", at=1000.0,
                                          key="tr:6c1d52", identity=None,
                                          pid=None)]
    rig.room._write_entities({}, mono=1000.0, wall=1_800_000_000.0)
    written = [(k, v) for t, k, v in rig.store.sets if t == "entities"]
    assert [k for k, _ in written] == ["tr:6c1d52"]
    assert written[0][1]["confidence"] == 0.0
# =====================================================================
# TASK 174: THE MIGRATION ROW READS A DEMOTION AS A PROMOTION
#
# These belong in THIS file because the thing they are about is the redirect
# above -- `_ledger_event` canonicalising `key` and stamping `retired_from` --
# and the fix's whole claim is that the redirect is UNCHANGED while the row
# gains two fields that say the truth without it. A new file would have had to
# hand-build this rig; the rule is that a reader's fixture is built by calling
# the writer, and here the writer is two writers in sequence.
# =====================================================================


def _migration_event(was_key: str, to_key: str) -> Event:
    """THE FIXTURE, BUILT BY CALLING THE WRITER -- never a hand-written dict.

    `PeopleModel._bind` is the writer: it pops the entity held under `was_key`
    for this track, rebinds it under `to_key`, bins the direction into its
    counters and emits the row. We give it exactly the state that makes it take
    the migration branch and let it produce the Event.

    `status`/`label` are left at their defaults so `_bind` takes the
    `person.key_migrated` arm and not `person.identity_resolved`: a demotion is
    by definition a track that is no longer claiming a name.
    """
    from perception.people import PeopleModel, PersonEntity
    from perception.track import Track

    model = PeopleModel()
    track = Track(track_id="t174", bbox=(0.0, 0.0, 10.0, 10.0),
                  first_seen=900.0, last_seen=1000.0)
    model.entities[was_key] = PersonEntity(
        key=was_key, track_id=track.track_id, first_seen=900.0, last_seen=1000.0)

    emitted: list[Event] = []
    model._bind(to_key, track, 1000.0, emitted)

    rows = [e for e in emitted if e.type == "person.key_migrated"]
    assert len(rows) == 1, (
        f"the writer emitted {[e.type for e in emitted]} rather than one "
        "migration row -- the branch this fixture is about was not taken")
    return rows[0]


def test_THE_DEMOTION_ROW_SAYS_DOWN_WHILE_THE_REDIRECT_STILL_READS_AS_A_PROMOTION():
    """THE FAULT AND THE FIX IN ONE ROW, end to end through both writers.

    `id:Ryan` -> `anon:450ed9` is the 252-row column Ryan felt. The room's
    redirect map points the anon key back at the id survivor, so
    `_ledger_event` rewrites `key` to `id:Ryan` and stamps
    `retired_from=anon:450ed9` -- and `was_key` is `id:Ryan` too, which is why
    the row read as a promotion and why 588 of 1,314 rows binned on the raw
    `key` recorded a down-migration as reaching or keeping the top rung.

    **Both halves are asserted in one place**: the redirect behaves exactly as
    it did (that is the regression guard -- it is right for `person.enter`
    against a retired row, task 36 D.1), and the two new fields carry the truth
    the redirect destroys.
    """
    event = _migration_event("id:Ryan", "anon:450ed9")
    rig = _room({"anon:450ed9": "id:Ryan"})
    rig.room._ledger_event(event)

    rows = rig.event_rows("person.key_migrated")
    assert len(rows) == 1
    row = rows[0]

    #: UNCHANGED, and this is the half a fix could have broken.
    assert row["key"] == "id:Ryan", "the redirect still names the survivor"
    assert row["retired_from"] == "anon:450ed9", "and still stamps the original"
    assert rig.room.counters.retired_events == 1

    #: THE ROW AS WRITTEN STILL READS AS A PROMOTION on its old fields, which
    #: is why the new ones had to exist rather than the redirect being changed.
    assert row["was_key"] == "id:Ryan"
    assert row["key"] == row["was_key"], (
        "key == was_key is exactly how a demotion disguised itself: both read "
        "`id:Ryan`, and nothing on the old fields distinguishes this row from "
        "a track that stayed on the top rung")

    #: THE FIX: readable from the row's own fields, no COALESCE.
    assert row["to_key"] == "anon:450ed9", (
        "`to_key` is the spelling the entity actually migrated TO, written "
        "before the redirect touched anything")
    assert row["direction"] == "down"


def test_a_promotion_and_a_lateral_take_the_other_two_values():
    """The other two directions, so `down` is a reading and not a constant.

    A test that only ever drives the interesting value cannot tell a working
    classifier from `return "down"`.
    """
    up = _migration_event("tr:fc6421", "anon:450ed9")
    lateral = _migration_event("anon:7e02e9", "anon:450ed9")

    assert up.as_dict()["direction"] == "up"
    assert up.as_dict()["to_key"] == "anon:450ed9"
    assert lateral.as_dict()["direction"] == "lateral"

    #: and the top rung, the one the alarm is about
    down = _migration_event("id:Ryan", "tr:fc6421")
    assert down.as_dict()["direction"] == "down"


def test_the_two_new_fields_are_FLATTENED_onto_the_row_and_not_nested():
    """`$.detail` IS NOT A PATH on perception's ledger rows.

    `Event.as_dict` splats `**self.detail`, which is why the all-time query
    reads `json_extract(json,'$.was_key')` and why
    `json_extract(json,'$.detail.was_key')` is NULL for ever (CLAUDE.md,
    2026-09-26). A reader will reach for `$.direction`, so that is asserted to
    be where it is -- the fix is worth nothing if the field lands one level
    down from every query written against it.
    """
    row = _migration_event("id:Ryan", "anon:450ed9").as_dict()
    assert "detail" not in row, "the dataclass flattens; a `detail` key means it stopped"
    assert row["direction"] == "down"
    assert row["to_key"] == "anon:450ed9"


def test_the_direction_vocabulary_is_CLOSED_and_declared_in_both_key_modules():
    """Four values, declared, so a producer cannot add a fifth in silence.

    `MIGRATION_UNKNOWN` is the one no production path reaches today, which is
    exactly where a wrong value waits through a green gate -- so it is in the
    declared set and driven below.
    """
    from perception.people import migration_direction

    from brain import row_keys as bk
    from perception import row_keys as pk

    assert pk.MIGRATION_DIRECTIONS == frozenset({"up", "down", "lateral", "unknown"})
    assert bk.MIGRATION_DIRECTIONS == pk.MIGRATION_DIRECTIONS
    assert (pk.PERSON_MIGRATION_TO_KEY, pk.PERSON_MIGRATION_DIRECTION) == ("to_key", "direction")

    #: every answer the function can give is in the declared set
    for was, to in (("tr:a", "id:b"), ("id:b", "tr:a"), ("anon:a", "anon:b"),
                    ("person:Ryan", "id:Ryan"), ("id:Ryan", "person:Ryan")):
        assert migration_direction(was, to) in pk.MIGRATION_DIRECTIONS

    #: AND THE FOURTH VALUE IS REACHED, not merely declared: `key_rung` returns
    #: -1 for a spelling perception never writes, and -1 against a real rung
    #: would otherwise read as a DIRECTION.
    assert migration_direction("person:Ryan", "id:Ryan") == "unknown", (
        "a pair this ladder cannot order must say so rather than produce "
        "`up` from a sentinel")
    assert migration_direction("id:Ryan", "person:Ryan") == "unknown"


def test_the_row_direction_and_the_counters_cannot_disagree():
    """ONE INSTRUMENT, TWO SPELLINGS -- said out loud, because agreement
    between two readings of one quantity is not corroboration (CLAUDE.md).

    `_bind` bins its counters from `key_rung(old) vs key_rung(new)` and
    `migration_direction` compares the same two values, so they agree on every
    pair the ladder orders BY CONSTRUCTION. This pins that, and names the one
    pair where they genuinely differ instead of leaving it to be discovered:
    with a rung-less key the COUNTERS still bin up/lateral off the -1 sentinel
    while the ROW says `unknown`. The row is the honest one; the counters are
    unchanged by task 174 because changing them would move a live alarm's
    arithmetic in a commit about legibility.
    """
    from perception.people import PeopleModel, PersonEntity, migration_direction
    from perception.track import Track

    for was, to, counter in (("tr:a", "anon:b", "key_migrated_up"),
                             ("id:a", "anon:b", "key_migrated_down"),
                             ("anon:a", "anon:b", "key_migrated_lateral")):
        model = PeopleModel()
        track = Track(track_id="t", bbox=(0.0, 0.0, 1.0, 1.0),
                      first_seen=0.0, last_seen=1.0)
        model.entities[was] = PersonEntity(key=was, track_id="t",
                                           first_seen=0.0, last_seen=1.0)
        emitted: list[Event] = []
        model._bind(to, track, 1.0, emitted)
        row = emitted[0].as_dict()

        assert getattr(model, counter) == 1, (was, to, counter)
        assert row["direction"] == migration_direction(was, to)
        assert row["direction"] == counter.removeprefix("key_migrated_")

    #: THE ONE DISAGREEMENT, NAMED. `key_rung('person:x')` is -1, so the
    #: counter's `new_rung > was_rung` reads this as UP while the row refuses
    #: to call it a direction at all.
    model = PeopleModel()
    track = Track(track_id="t", bbox=(0.0, 0.0, 1.0, 1.0), first_seen=0.0, last_seen=1.0)
    model.entities["person:x"] = PersonEntity(key="person:x", track_id="t",
                                              first_seen=0.0, last_seen=1.0)
    emitted = []
    model._bind("tr:a", track, 1.0, emitted)
    assert model.key_migrated_up == 1, "the counter's -1 arithmetic, unchanged"
    assert emitted[0].as_dict()["direction"] == "unknown", (
        "and the row declining to agree with it, which is the point")
