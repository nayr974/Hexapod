"""Task 35 Part C: one bank per person, and it stays one.

WHAT WENT WRONG (results 34, and it was still wrong in the table when this was
written). Ryan's `face_id` drifted `450ed9` -> `7e02e9` **while he sat
continuously in frame**. The embedding moved far enough that the anonymous
ledger found no person above `ANON_THETA`, clustered him afresh and minted a
second pid; it then banked twelve prototypes under `anon:7e02e9`. The gallery
went on naming him -- it matches on cosine against `id:Ryan`'s bank, which is
keyed `anon:450ed9` -- so the ROOM was right about who he was the whole time
and the LEDGER had two banks for one face. `id:Ryan.face_person_id` still
points at the old one; the twelve fresh prototypes are an orphan nothing will
ever read.

    sqlite> SELECT person_key, count(*) FROM face_prototypes GROUP BY 1;
            anon:450ed9|12        <- id:Ryan.face_person_id
            anon:7e02e9|12        <- the orphan
            ... 15 more anonymous banks

Task 34 Part C merged the two `entities` rows that existed, and **nothing kept
the merge merged**, because nothing ran again.

AND IT IS NOT TWO PIDS, IT IS FOUR. On gx10-1 today:

    sqlite> SELECT json_extract(json,'$.pid'), count(*) FROM ledger
            WHERE json_extract(json,'$.event') = 'person.identity_resolved'
            GROUP BY 1;
            450ed9|31   7e02e9|9   bc079e|1   d7c99f|1

so `bc079e` (10 prototypes) and `d7c99f` (4) each resolved to Ryan once as
well. That is why the merge has a COSINE BAR on it and is not a dictionary
move: `gallery.MATCH_THRESHOLD` names a frame at a 0.4 top-3 mean, and
`persons.ABSORB_MIN_COS` 0.6 on the best single prototype is rules 5's "learn
conservatively" -- what stops one lucky frame putting a picture's vector into
an enrolled person's bank for ever.

WHAT THIS FILE PINS.

  1. The rule in the tick: two pids, one label, ONE bank afterwards, and the
     retired pid is recorded with what it was merged into.
  2. Ryan's own prototypes are not thrown away for the newcomer's, and what
     survives is the best twelve by bucket.
  3. A prototype that does not clear the absorb bar is refused, and the pid is
     retired anyway -- one bank, always.
  4. The orphan case: the named person's bank is not in memory, so the re-mint
     is REKEYED to the canonical pid rather than merged into nothing.
  5. It stays merged across a restart: `LedgerStore` publishes the retirement
     and its own `load` refuses to rebuild the retired bank.

These run offline: no ONNX, no GPU, no camera, no store socket.
"""

from __future__ import annotations

import numpy as np
import pytest
from perception.align import Pose
from perception.detect_faces import Detection
from perception.faces_stage import Face, FrameFaces
from perception.gallery import Gallery, Match, load_gallery
from perception.people import PersonsStage
from perception.persons import (
    ABSORB_MIN_COS,
    K_PROTOTYPES,
    AnonLedger,
    Person,
    Prototype,
)
from perception.persons_store import LedgerStore, person_entity_key

TICK = 0.125


#: 512 float32 is what migration 0011's `CHECK (length(embedding) = 2048)`
#: counts and what `persons_store.vector_bytes` refuses anything else for, so
#: every vector in this file is the real width.
DIM = 512


def axis(i: int) -> np.ndarray:
    v = np.zeros(DIM, dtype=np.float32)
    v[i] = 1.0
    return v


def at_cos(base: np.ndarray, target: float, *, other: int = 400) -> np.ndarray:
    """A unit vector at exactly `target` cosine from `base`."""
    perp = axis(other)
    perp = perp - float(np.dot(perp, base)) * base
    perp /= float(np.linalg.norm(perp))
    v = target * base + float(np.sqrt(max(0.0, 1.0 - target * target))) * perp
    return (v / float(np.linalg.norm(v))).astype(np.float32)


RYAN = axis(0)
#: THE LIVE SHAPE, AND IT IS NOT AN ACCIDENT. The re-mint happens because the
#: ledger's `best_cos` fell below `ANON_THETA` 0.48, and the absorb bar is
#: `ABSORB_MIN_COS` 0.6 on the same quantity -- so a prototype banked at the
#: moment of the drift can NEVER clear the absorb bar. What does clear it are
#: prototypes the re-minted pid collected later, when the face had drifted
#: back: on gx10-1, 4 of `anon:7e02e9`'s 12 prototypes score 0.618-1.000
#: against `anon:450ed9` and the other 8 score 0.306-0.582. Both vectors are
#: here, named for which side of that they are.
RYAN_DRIFTED = at_cos(RYAN, 0.42)          # under theta: this is why it re-mints
RYAN_RETURNED = at_cos(RYAN, 0.70)         # over the absorb bar: learnable
#: A different face: well under the absorb bar, so its prototypes are refused.
STRANGER = axis(2)


def _bank(vectors, *, ts: float = 0.0, bucket0: int = 0) -> list[Prototype]:
    """One prototype per bucket, which is the shape `absorb` enforces."""
    return [Prototype(bucket=(bucket0, 0, i), vector=np.asarray(v, dtype=np.float32),
                      ts=ts + i, quality=None)
            for i, v in enumerate(vectors)]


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


def face(x: float = 100.0, *, emb, label: str | None = None,
         cos: float = 0.62) -> Face:
    det = Detection(
        bbox=(x, 100.0, x + 200.0, 300.0), score=0.9,
        landmarks=np.zeros((5, 2), dtype=np.float32),
        pose=Pose(yaw_ratio=0.1, eye_roll_deg=0.0),
        admitted=True, identifiable=True,
    )
    return Face(detection=det, embedding=emb,
                match=_match(label, cos) if label else None)


class _StubFaces:
    """A `FaceStage` seen through the four attributes the stages read."""

    def __init__(self, gallery: Gallery | None = None) -> None:
        self.last = FrameFaces(fresh=False, camera="ok", age_s=float("inf"))
        self.frame = None
        self.gallery = gallery if gallery is not None else Gallery()

    def see(self, faces) -> None:
        self.last = FrameFaces(fresh=True, camera="ok", age_s=0.0,
                               faces=list(faces), frame_wh=(1920, 1080))


# =====================================================================
# 0. the gallery answers "which pid is this name's bank"
# =====================================================================


def test_the_gallery_carries_the_named_rows_pid():
    """`entities.face_person_id` is the only thing that says where a named
    person's bank is, because the bank never moves off `anon:<pid>`
    (migration 0012, decision 2). The tick needs it without a second query."""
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

    def query(table, **_kwargs):
        return rows.get(table, [])

    gallery = load_gallery(query)
    assert gallery.pid_for("Ryan") == "450ed9"
    assert gallery.pid_for("ryan") == "450ed9", "the label match is the vote's"
    assert gallery.pid_for("Nobody") is None
    # And the anonymous rows are still not gallery entries.
    assert gallery.keys() == ["id:Ryan"]


# =====================================================================
# 1. THE RULE IN THE TICK
# =====================================================================


def _rig(canonical: str = "450ed9", *, bank=None):
    """A `PersonsStage` whose gallery names one person and knows their pid."""
    gallery = Gallery(
        people={"id:Ryan": [RYAN]}, labels={"id:Ryan": "Ryan"},
        pids={"id:Ryan": canonical},
    )
    faces = _StubFaces(gallery)
    clock = [1000.0]
    stage = PersonsStage(faces, clock=lambda: clock[0])
    if bank is not None:
        stage.ledger.persons[canonical] = Person(
            pid=canonical, prototypes=list(bank), first_seen=900.0,
            last_seen=900.0, visit_start=900.0, observations=50,
            wake_fired=True, banked_at=900.0,
        )
    return stage, faces, clock


def _run(stage, faces, clock, frames, seconds: float) -> None:
    end = clock[0] + seconds
    while clock[0] < end:
        faces.see(frames)
        stage.assign_stage(None)
        stage.update_stage(None)
        clock[0] += TICK


def test_a_re_mint_is_folded_back_into_the_labelled_persons_one_bank():
    """THE FIXTURE THE BRIEF ASKS FOR: two pids, one label, one bank after the
    tick.

    Ryan is enrolled with a bank under `450ed9`. Perception is driven with a
    face the gallery names "Ryan" whose embedding has drifted far enough to be
    clustered and minted afresh -- which is exactly the 06:25Z-07:45Z drift of
    results 34. After the tick the ledger holds ONE person for him, the bank
    is the canonical one, and the re-mint is recorded as retired into it.
    """
    stage, faces, clock = _rig(bank=_bank([RYAN]))
    _run(stage, faces, clock, [face(emb=RYAN_DRIFTED, label="Ryan")], 4.0)

    assert list(stage.ledger.persons) == ["450ed9"], (
        f"a labelled person has more than one bank: "
        f"{sorted(stage.ledger.persons)}")
    assert stage.ledger.merges == 1
    (retired_pid, record), = stage.ledger.merged.items()
    # NEVER ASSERT A PID LITERAL: `persons.py` mints with
    # `secrets.token_hex(3)`, so the minted string is not reproducible across
    # runs (task 35 Part A's finding). What is asserted is its SHAPE and where
    # it went.
    assert len(retired_pid) == 6 and retired_pid != "450ed9"
    assert record["into"] == "450ed9"
    # The drifted vector is BELOW `ANON_THETA` against Ryan's bank -- that is
    # why it re-minted at all -- and the absorb bar is higher still, so
    # nothing is learned from it and the pid is retired all the same. One
    # bank is the invariant; absorbing is the exception.
    assert record["refused"] == record["had"] and record["absorbed"] == 0
    # And the live track now carries the canonical pid, so `entity_key` and
    # `entities.face_person_id` both say it from this tick on.
    track = next(iter(stage.tracker.tracks.values()))
    assert track.pid == "450ed9"
    assert list(stage.people.entities) == ["id:Ryan"]


def test_the_merge_keeps_ryans_own_prototypes_and_the_best_twelve_by_bucket():
    """"No prototype of Ryan's is deleted" is only literally true while the
    bank has room, and this test says which half of it the code keeps.

    The absorb rule is `K_PROTOTYPES` slots, one per (brightness, yaw, roll)
    bucket, the most redundant evicted when full -- so merging a full bank
    into a full bank cannot keep twenty-four prototypes and was never going to.
    What it must not do is throw Ryan's bank away for the newcomer's. Here his
    bank has room, so every one of his survives and the re-mint's are added.
    """
    ledger = AnonLedger()
    ryan_bank = _bank([RYAN, at_cos(RYAN, 0.95), at_cos(RYAN, 0.9)])
    ledger.persons["450ed9"] = Person(pid="450ed9", prototypes=list(ryan_bank))
    ledger.persons["7e02e9"] = Person(
        pid="7e02e9",
        prototypes=_bank([RYAN_RETURNED, at_cos(RYAN, 0.75)], bucket0=1))
    before = [p.vector.tolist() for p in ryan_bank]

    record = ledger.merge_into("450ed9", "7e02e9", now=10.0)

    kept = ledger.persons["450ed9"].prototypes
    assert len(kept) <= K_PROTOTYPES
    now_vectors = [p.vector.tolist() for p in kept]
    for v in before:
        assert v in now_vectors, "a prototype of Ryan's was dropped for the re-mint"
    assert record["absorbed"] == 2 and record["refused"] == 0
    assert len(kept) == len(before) + 2, "the re-mint's prototypes were not absorbed"


def test_a_prototype_under_the_absorb_bar_is_refused_and_the_pid_still_retires():
    """rules 5's "learn conservatively", applied to the merge.

    Four pids resolved to "Ryan" on gx10-1 today and two of them did it once
    each -- the ghost-match the phantom banks make possible. A pid that the
    gallery named but whose prototypes do not clear `ABSORB_MIN_COS` against
    the enrolled bank contributes NOTHING to it. It is still retired: the
    invariant is one bank per person, and evidence too weak to learn from is
    too weak to keep a second bank alive for.
    """
    ledger = AnonLedger()
    ledger.persons["450ed9"] = Person(pid="450ed9", prototypes=_bank([RYAN]),
                                      first_seen=0.0, last_seen=0.0)
    ledger.persons["bc079e"] = Person(pid="bc079e",
                                      prototypes=_bank([STRANGER], bucket0=1),
                                      first_seen=0.0, last_seen=0.0)
    assert float(np.dot(RYAN, STRANGER)) < ABSORB_MIN_COS

    record = ledger.merge_into("450ed9", "bc079e", now=10.0)
    assert record["refused"] == 1 and record["absorbed"] == 0
    assert list(ledger.persons) == ["450ed9"]
    assert [p.vector.tolist() for p in ledger.persons["450ed9"].prototypes] == \
        [RYAN.tolist()]
    assert ledger.merged["bc079e"]["into"] == "450ed9"


def test_the_orphan_case_rekeys_rather_than_merging_into_nothing():
    """`id:Ryan.face_person_id` points at a bank this process does not hold --
    the 14-day read dropped it, or it was never loaded. The re-mint is REKEYED
    to the canonical pid, which is the one move that puts the bank exactly
    where the named row already points."""
    ledger = AnonLedger()
    ledger.persons["7e02e9"] = Person(
        pid="7e02e9", prototypes=_bank([RYAN, at_cos(RYAN, 0.9), at_cos(RYAN, 0.8)]),
        first_seen=0.0, last_seen=5.0, wake_fired=True)
    record = ledger.merge_into("450ed9", "7e02e9", now=10.0)

    assert record["rekeyed"] is True
    assert list(ledger.persons) == ["450ed9"]
    person = ledger.persons["450ed9"]
    assert person.pid == "450ed9" and len(person.prototypes) == 3
    assert person.wake_fired, "the rekey re-greeted somebody already greeted"
    assert person_entity_key(person.pid) == "anon:450ed9"


def test_merging_a_pid_into_itself_is_a_no_op():
    ledger = AnonLedger()
    ledger.persons["450ed9"] = Person(pid="450ed9", prototypes=_bank([RYAN]))
    assert ledger.merge_into("450ed9", "450ed9", now=1.0) is None
    assert ledger.merge_into("450ed9", "nosuch", now=1.0) is None
    assert list(ledger.persons) == ["450ed9"]
    assert ledger.merged == {}


# =====================================================================
# 2. AND IT STAYS MERGED
# =====================================================================


class _Store:
    """The three methods `LedgerStore` needs, over a dict of tables."""

    def __init__(self) -> None:
        self.tables: dict[str, dict[str, dict]] = {}

    def set(self, table, key, value, writer=""):  # noqa: ARG002
        self.tables.setdefault(table, {})[key] = dict(value)

    def get(self, table, key):
        return self.tables.get(table, {}).get(key)

    def query(self, table, where=None, order=None, limit=None):  # noqa: ARG002
        rows = []
        for key, value in self.tables.get(table, {}).items():
            rows.append({"key": key, **value})
        return rows


def test_a_merge_survives_the_restart_that_used_to_undo_it():
    """"Nothing keeps a merge merged" -- this is what keeps it.

    The store has no `delete` (this is the module header's own decision, and
    `acl.py` refuses a fifth method), so the retired bank's `face_prototypes`
    rows stay in the table for the 14-day sweep and for anyone auditing the
    repair. What must not happen is the LOADER rebuilding them into a second
    live bank on the next restart -- which is exactly how task 34 Part C's
    merge came undone.
    """
    store = _Store()
    save = LedgerStore(store, wall=lambda: 1_800_000_000.0)

    before = AnonLedger()
    before.persons["450ed9"] = Person(pid="450ed9", prototypes=_bank([RYAN]),
                                      first_seen=900.0, last_seen=990.0)
    before.persons["7e02e9"] = Person(pid="7e02e9",
                                      prototypes=_bank([RYAN_DRIFTED], bucket0=1),
                                      first_seen=950.0, last_seen=995.0)
    save.save(before, now=1000.0)
    assert {"anon:450ed9#0", "anon:7e02e9#0"} <= set(store.tables["face_prototypes"])

    before.merge_into("450ed9", "7e02e9", now=1001.0)
    save.save(before, now=1001.0)
    # The rows are still there -- nothing was deleted, and nothing could be.
    assert "anon:7e02e9#0" in store.tables["face_prototypes"]
    published = store.tables["state"]["perception.persons"]["json"]["merged"]
    assert published["7e02e9"]["into"] == "450ed9"

    after = AnonLedger()
    record = LedgerStore(store, wall=lambda: 1_800_000_000.0).load(after, now=2000.0)
    assert list(after.persons) == ["450ed9"], (
        "the restart rebuilt the retired bank: the merge came undone again")
    assert record["retired_banks_skipped"] == 1
    assert after.merged["7e02e9"]["into"] == "450ed9"


def test_the_retirement_is_republished_so_it_survives_two_restarts():
    """A retirement that survives one restart and not two is not a retirement:
    the second save would drop the map and the third process would rebuild the
    bank."""
    store = _Store()
    ledger = AnonLedger()
    ledger.persons["450ed9"] = Person(pid="450ed9", prototypes=_bank([RYAN]),
                                      first_seen=900.0, last_seen=990.0)
    ledger.merged["7e02e9"] = {"pid": "7e02e9", "into": "450ed9"}
    LedgerStore(store, wall=lambda: 1_800_000_000.0).save(ledger, now=1000.0)

    second = AnonLedger()
    LedgerStore(store, wall=lambda: 1_800_000_000.0).load(second, now=2000.0)
    LedgerStore(store, wall=lambda: 1_800_000_000.0).save(second, now=2001.0)
    assert (store.tables["state"]["perception.persons"]["json"]["merged"]
            ["7e02e9"]["into"] == "450ed9")


def test_the_merge_is_in_the_tick_report():
    stage, faces, clock = _rig(bank=_bank([RYAN]))
    _run(stage, faces, clock, [face(emb=RYAN_DRIFTED, label="Ryan")], 4.0)
    described = stage.describe()["ledger"]
    assert described["merges"] == 1
    assert len(stage.merges) == 1 and stage.merges[0]["into"] == "450ed9"


def test_a_stage_with_no_gallery_pid_does_nothing():
    """A replay, or a box with no store socket: `load_gallery` returns no pid
    for any label, and the rule must be a no-op rather than a guess."""
    stage, faces, clock = _rig()
    stage.faces.gallery = Gallery(people={"id:Ryan": [RYAN]},
                                  labels={"id:Ryan": "Ryan"})  # no pids
    _run(stage, faces, clock, [face(emb=RYAN, label="Ryan")], 4.0)
    assert stage.ledger.merges == 0 and stage.ledger.merged == {}
    assert len(stage.ledger.persons) == 1


@pytest.mark.parametrize("canonical", ["450ed9"])
def test_the_canonical_pid_wins_even_when_the_re_mint_is_the_one_in_frame(canonical):
    """The tracker's pid is the re-mint and the gallery's is canonical, because
    the gallery's is the one `load_gallery` will read next time. A bank nothing
    reads is not a bank."""
    stage, faces, clock = _rig(canonical, bank=_bank([RYAN]))
    _run(stage, faces, clock, [face(emb=RYAN_DRIFTED, label="Ryan")], 4.0)
    assert list(stage.ledger.persons) == [canonical]


# ------------------------------- task 113 B.0: the merge record's own fields


#: What `AnonLedger.merge_into` writes, less `at`. `at` is `time.monotonic()`
#: -- the box's uptime -- so it is deliberately not published: a stamp that
#: survives a reboot as a SMALLER number than it was is worse than no stamp.
MERGE_FIELDS = ("pid", "into", "had", "absorbed", "refused", "rekeyed", "by")


def test_every_field_of_a_merge_record_survives_a_restart():
    """TASK 113 B.0, and the defect is a SECOND save, not the first.

    `save` republishes `ledger.merged` verbatim, and `load` used to seed it
    with a three-field stub -- `pid`, `into`, `restored_from_store`. So the
    first save after a restart wrote the stub back over the full record and
    `by`, `had`, `absorbed`, `refused` and `rekeyed` were gone from the store
    for ever. **Consolidate has no other sink**: nothing else records how many
    prototypes a merge absorbed or refused, so once they were overwritten
    there was nowhere left to ask. On the live store all 48 of 48 records had
    lost them (task 113 Part A).

    This drives the whole cycle -- merge, save, reload, SAVE AGAIN, reload --
    because one save and one load would have passed on the old code for the
    fields the stub happened to carry.
    """
    store = _Store()
    ledger = AnonLedger()
    ledger.persons["450ed9"] = Person(pid="450ed9", prototypes=_bank([RYAN]),
                                      first_seen=900.0, last_seen=990.0)
    ledger.persons["7e02e9"] = Person(pid="7e02e9",
                                      prototypes=_bank([RYAN_DRIFTED], bucket0=1),
                                      first_seen=950.0, last_seen=995.0)
    LedgerStore(store, wall=lambda: 1_800_000_000.0).save(ledger, now=1000.0)

    written = ledger.merge_into("450ed9", "7e02e9", now=1001.0, by="consolidate")
    assert written is not None
    for field in MERGE_FIELDS:
        assert field in written, f"the writer does not record {field}"
    LedgerStore(store, wall=lambda: 1_800_000_000.0).save(ledger, now=1001.0)

    # restart one
    second = AnonLedger()
    LedgerStore(store, wall=lambda: 1_800_000_000.0).load(second, now=2000.0)
    restored = second.merged["7e02e9"]
    for field in MERGE_FIELDS:
        assert field in restored, f"{field} did not survive the load"
        assert restored[field] == written[field], field

    # and the save that used to destroy them, then restart two
    LedgerStore(store, wall=lambda: 1_800_000_000.0).save(second, now=2001.0)
    republished = store.tables["state"]["perception.persons"]["json"]["merged"]
    for field in MERGE_FIELDS:
        assert field in republished["7e02e9"], (
            f"the save after a restart destroyed {field}")

    third = AnonLedger()
    LedgerStore(store, wall=lambda: 1_800_000_000.0).load(third, now=3000.0)
    for field in MERGE_FIELDS:
        assert third.merged["7e02e9"][field] == written[field], field


def test_a_merge_says_which_pass_made_it():
    """Two merges that mean different things must not read the same afterwards.

    Consolidate's 60 s pass and an enrolment naming somebody both retire a pid;
    only one of them is evidence about the matcher. `by` is how a reader of the
    restored record tells them apart, and this path had none before B.0.
    """
    ledger = AnonLedger()
    for pid in ("450ed9", "7e02e9"):
        ledger.persons[pid] = Person(pid=pid, prototypes=_bank([RYAN]),
                                     first_seen=900.0, last_seen=990.0)
    record = ledger.merge_into("450ed9", "7e02e9", now=1001.0,
                               by="identity_resolved")
    assert record is not None
    # Presence before value: without this the failure is a KeyError, which says
    # the same thing far less clearly and is harder to tell from a broken test.
    assert "by" in record, "the merge record does not say who made it"
    assert record["by"] == "identity_resolved"
    assert ledger.merged["7e02e9"]["by"] == "identity_resolved"


def test_the_pair_count_is_documented_as_a_cross_product():
    """No behaviour change -- the number is recorded as what it IS, so the next
    reader does not take it for a prototype count and conclude the 0.6 floor
    was the binding constraint. Task 113 Part A: the most-agreeing pair in the
    live table (0.7256) has one prototype each and can never consolidate."""
    import inspect

    from perception import persons as persons_mod

    src = inspect.getsource(persons_mod)
    head = src.split("CONSOLIDATE_MIN_PAIRS = 3", 1)[0]
    note = head.rsplit("CONSOLIDATE_EVERY_S", 1)[1]
    assert "m * n >= 3" in note or "m * n" in note
    assert "PAIRS" in note or "pairs" in note
    assert persons_mod.CONSOLIDATE_MIN_PAIRS == 3
