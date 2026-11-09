"""Brief 414: no new anon id for an identified face.

THE MORNING OF 2026-11-08 (read-only, gx10-1's store). Between 07:30 and
07:58Z the ledger minted seven pids -- e4dabb, 6db657, 6fac99, 4ab6b6, 5650d2,
c3ab35, 52a12b -- while the frame held one person and that person was Ryan:
every `person.minted` row reads `status: unknown_stable`, best cos 0.29 to 0.43
against `450ed9` (his bank) or against the phantom minted just before it, and
the brain's census beside them read "1 in frame, 1 identified". The detector
saw ONE face per tick (`faces.embed_divergence.faces_seen_tick` 1 throughout);
the tracker held a SECOND live track on it, never `known`, so neither the
linger (task 36 H) nor the identity hold covered it. Four of the seven survive
as rows (6db657, 4ab6b6, c3ab35, 52a12b).

(1) ONE FACE, ONE KEY: no new anon id while the persons in frame are no more
than the persons identified -- a flickering second detection of the same box,
and the one face hopping to a second track, both mint nothing; two people, one
identified, still mint one. (2) THE PHANTOM IS NAMED: each refused candidate is
counted once, with the identified key it coincided with, on the ledger, on
`state.room_now.anon_suppressed` and on the brain's
`/health.perception.anon_suppressed`.

Offline: no ONNX, no GPU, no camera, no store socket.
"""

from __future__ import annotations

from types import SimpleNamespace

from brain.app import Brain
from brain.row_keys import ROOM_ANON_SUPPRESSED, ROOM_STATE_KEY
from perception.gallery import Gallery
from perception.ingest_head import FrameSlot
from perception.people import SAME_BOX_IOU, PersonsStage
from perception.persons import MINT_FRAMES
from perception.room import RoomStage
from perception.tick import LogLedger
from perception.track import NEW_TRACK_NMS_IOU, iou

from tests.rules.test_perception_identity_linger import (
    RYAN,
    TICK,
    _StubFaces,
    axis,
    face,
    mix,
)

#: The drifted face: Ryan's own, scoring 0.30 against his bank -- the middle of
#: the 11-08 mints' 0.29-0.43 -- below `gallery.MATCH_THRESHOLD` 0.4 (not named)
#: and below `persons.ANON_THETA` 0.48 (not matched), so the ledger clusters it.
DRIFT = mix(RYAN, axis(3), 0.30)
STRANGER = axis(2)
MOVE = 3.0  # px per tick: a person, not a picture (task 113 B.3's guard)


def _rig():
    faces = _StubFaces(Gallery(people={"id:Ryan": [RYAN]}, labels={"id:Ryan": "Ryan"}))
    clock = [1000.0]
    stage = PersonsStage(faces, clock=lambda: clock[0])
    return stage, faces, clock


def _drive(stage, faces, clock, frames, seconds):
    """Run both stages; return every `person.minted` key in the window."""
    minted: list[str] = []
    end = clock[0] + seconds
    n = 0
    while clock[0] < end:
        faces.see(frames(n))
        stage.assign_stage(None)
        stage.update_stage(None)
        minted += [e.key for e in stage.last_events if e.type == "person.minted"]
        clock[0] += TICK
        n += 1
    return minted


def _ryan_named(stage, faces, clock):
    """Ryan, moving, recognised; his first pid is minted on his OWN track."""
    _drive(stage, faces, clock, lambda n: [face(100.0 + MOVE * n, emb=RYAN)], 10.0)
    known = [t for t in stage.tracker.live() if t.label == "Ryan"]
    assert len(known) == 1, [(t.status, t.label) for t in stage.tracker.live()]
    return known[0]


def test_a_flickering_second_detection_of_the_same_box_mints_no_anon():
    """One identified track; on every other tick a SECOND detection of the
    same box (shifted 100 px on a 200 px box, IoU 0.33), Ryan's face drifted to
    0.30. Above 0.4 the tracker's own split-detection NMS already drops it
    (`track.NEW_TRACK_NMS_IOU`); between `SAME_BOX_IOU` and that, it is born as
    a track of its own, moves, reaches `unknown_stable` and -- before 414 --
    minted a new anon id for a face already named."""
    stage, faces, clock = _rig()
    ryan = _ryan_named(stage, faces, clock)
    minted_before = stage.ledger.minted
    base = ryan.bbox[0]

    def frames(n):
        x = base + MOVE * n
        out = [face(x, emb=RYAN)]
        if n % 2 == 0:
            out.append(face(x + 100.0, emb=DRIFT))
        return out

    overlap = iou((base, 100, base + 200, 300), (base + 100, 100, base + 300, 300))
    assert SAME_BOX_IOU <= overlap <= NEW_TRACK_NMS_IOU, overlap
    minted = _drive(stage, faces, clock, frames, 30.0)

    assert minted == [], f"a second id for one face: {minted}"
    assert stage.ledger.minted == minted_before
    keys = {t.track_id: t for t in stage.tracker.live()}
    assert any(t.label == "Ryan" for t in keys.values()), "his id: key is kept"
    assert stage.ledger.anon_suppressed >= 1
    assert set(stage.ledger.anon_suppressed_by) == {"id:Ryan"}


def test_the_one_face_hopping_to_a_second_track_mints_no_anon():
    """THE 11-08 SHAPE: ONE detection per tick, landing on a second track while
    Ryan's coasts on its TTL and then dies into its linger. The census is one in
    frame, one identified (his, within the 600 s), so nothing is minted."""
    stage, faces, clock = _rig()
    ryan = _ryan_named(stage, faces, clock)
    minted_before = stage.ledger.minted
    far = ryan.bbox[0] + 700.0
    minted = _drive(stage, faces, clock,
                    lambda n: [face(far + MOVE * n, emb=DRIFT)], 30.0)

    assert minted == [], f"the 11-08 mints, again: {minted}"
    assert stage.ledger.minted == minted_before
    assert stage.ledger.anon_suppressed >= 1
    assert set(stage.ledger.anon_suppressed_by) == {"id:Ryan"}


def test_two_tracks_one_identified_mints_one_anon():
    """The control: Ryan and a real stranger across the room. Two in frame, one
    identified -- the stranger mints exactly one anon id, and nothing is
    suppressed."""
    stage, faces, clock = _rig()
    ryan = _ryan_named(stage, faces, clock)
    minted_before = stage.ledger.minted
    base = ryan.bbox[0]
    minted = _drive(stage, faces, clock, lambda n: [
        face(base + MOVE * n, emb=RYAN),
        face(1300.0 + MOVE * n, emb=STRANGER),
    ], 30.0)

    assert len(minted) == 1, minted
    assert stage.ledger.minted == minted_before + 1
    assert stage.ledger.anon_suppressed == 0
    assert stage.ledger.anon_suppressed_by == {}


def test_the_suppressed_count_is_once_per_candidate_with_its_key_on_every_surface():
    """(2): the count is CANDIDATES, once per provisional cluster, with the
    identified key; the refused ticks beside it; on the ledger's counters (and
    so on `tick_summary`), on `state.room_now` and on the brain's `/health`."""
    stage, faces, clock = _rig()
    ryan = _ryan_named(stage, faces, clock)
    far = ryan.bbox[0] + 700.0
    _drive(stage, faces, clock, lambda n: [face(far + MOVE * n, emb=DRIFT)], 30.0)

    ledger = stage.ledger
    assert ledger.anon_suppressed == 1, (
        "one cluster, one candidate -- not one per tick it was refused on")
    assert ledger.anon_suppressed_ticks > MINT_FRAMES
    assert ledger.anon_suppressed_by == {"id:Ryan": 1}
    counters = ledger.describe()["counters"]
    assert counters["anon_suppressed"] == 1
    assert counters["anon_suppressed_ticks"] == ledger.anon_suppressed_ticks
    record = ledger.describe()["anon_suppressed"]
    assert record["n"] == 1 and record["by_key"] == {"id:Ryan": 1}
    assert record["last"]["coincided_with"] == "id:Ryan"

    # state.room_now, through the real RoomStage
    store = LogLedger("test")
    room = RoomStage(stage, faces=faces, store=store, wall=lambda: 1_800_000_000.0)
    room(FrameSlot(frame=None, fresh=True, age_s=0.0, camera="ok",
                   camera_ok=True, dark_s=0.0, frozen_s=0.0))
    payload = room.last_payload
    assert payload[ROOM_ANON_SUPPRESSED]["n"] == 1
    assert payload[ROOM_ANON_SUPPRESSED]["by_key"] == {"id:Ryan": 1}

    # and the brain's /health.perception, read off that row
    class _Store:
        def get(self, table, key):
            assert (table, key) == ("state", ROOM_STATE_KEY)
            return {"json": payload}

    health = Brain._perception_health(SimpleNamespace(store=_Store()))
    assert health["anon_suppressed"]["n"] == 1
    assert health["anon_suppressed"]["by_key"] == {"id:Ryan": 1}
    assert health["room_ts"] == payload["ts"]
    assert Brain._perception_health(SimpleNamespace(store=None)) is None
