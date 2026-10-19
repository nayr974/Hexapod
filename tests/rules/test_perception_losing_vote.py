"""Task 237: a vote that loses says by how much.

THE FAULT, AND BOTH CITATIONS AS THEY READ ON `origin/main` AT 385de9c1.

`gallery.Gallery.match` (def at `:227`) built the best score per LABEL for
EVERY candidate BEFORE the threshold filter -- its own comment said so,
because `Match.gap`'s runner-up may itself be under the bar -- and then, with
nothing over `MATCH_THRESHOLD` 0.4 (`:68`, refused at `:252`), ran
`return None` and let `by_label` go out of scope with the losing best score in
it. `track.Track.vote` (`:981`) kept the number only when a label came back::

    self.last_match_score = float(cos) if label is not None else None   # :997

And the docstring immediately above that line (`:988-991`) is the sharpest part
of the whole thing: "a `None` here means 'embedded, and the gallery did not
name it', which is a real vote and the one unknown-stable counts". **THE VOTE
SURVIVED AND ONLY THE NUMBER WAS THROWN AWAY.**

So on the night of 2026-10-19 the robot followed Ryan as an unrecognised
person for 26 min 52 s with his bank intact, the gallery loaded and the room
lit: every tick voted, every vote counted, and not one recorded how close the
gallery came. Results 231's mechanism is open for want of exactly that number.

WHAT THIS FILE ASSERTS, AND WHY EACH ARM IS SHAPED THE WAY IT IS.

  1. THE BANK IS BUILT BY CALLING THE WRITER. `_writer_built_gallery` drives
     `Person.absorb` and then `persons_store.LedgerStore.save`, and reads the
     gallery back with `load_gallery` off the same store. Nothing here
     hand-writes a row dict: a reader and a mutant that share an invented
     spelling are both green, and a `face_prototypes` row assembled by hand
     would prove the test's own spelling and nothing about the writer's.

  2. THE REVERSE-APPLY IS AGAINST THE LIVE ABSENCE, not against a mutant.
     `test_the_pre_fix_shape_leaves_the_losing_vote_with_no_number_anywhere`
     reproduces the pre-237 `match`/`vote` pair on the SAME writer-built
     fixture and asserts `last_match_score is None` with no number on any
     surface -- which is the 2026-10-19 reading itself, not a near relative
     of it.

  3. THE BANDS ARE DRIVEN AT EVERY EDGE, with every band printed including
     the empty ones, and the partition is asserted CLOSED. A band census whose
     zero bands are not listed cannot tell a measured zero from a band
     somebody forgot to emit.

  4. THE TRANSITION ROW IS COUNTED OVER FORTY FRAMES, not merely found. One
     row per transition per track means the writer must not emit per frame,
     and the only assertion that distinguishes those is the count.

PRIVACY. Every assertion here is on a THRESHOLD, a COUNT or a BAND. The
losing label is asserted ABSENT from the row (`test_the_losing_row_carries_no
_label_no_key_and_no_pid_of_the_bank_that_nearly_won`); the vectors are
deterministic fixtures from `numpy.random.default_rng` and are nobody's face.
"""

from __future__ import annotations

import numpy as np
import pytest
from perception.align import Pose
from perception.detect_faces import Detection
from perception.faces_stage import FaceStage
from perception.gallery import (
    BELOW_BAND_EDGES,
    BELOW_BAND_NAMES,
    MATCH_THRESHOLD,
    SCORE_TOPK,
    MatchOutcome,
    below_band,
    load_gallery,
)
from perception.ingest_head import Frame, FrameSlot
from perception.people import PersonsStage, key_prefix
from perception.persons import AnonLedger, Person
from perception.persons_store import LedgerStore, person_entity_key
from perception.room import RoomStage
from perception.track import TrackManager

from perception import row_keys as pk

DIM = 512
TICK = 0.125

# --------------------------------------------------------------- vectors


def unit(seed: int):
    """One deterministic L2-normalised 512-d float32 vector."""
    rng = np.random.default_rng(seed)
    v = rng.standard_normal(DIM).astype(np.float32)
    return (v / np.linalg.norm(v)).astype(np.float32)


def near(base, seed: int, spread: float = 0.05):
    """A vector of the same person: the base, nudged and renormalised.

    A bank of three UNRELATED vectors scores about 1/3 against any one of them
    under the top-`SCORE_TOPK` mean and names nobody, which is the rule working
    rather than a fixture to work around.
    """
    rng = np.random.default_rng(seed)
    v = base + spread * rng.standard_normal(DIM).astype(np.float32)
    return (v / np.linalg.norm(v)).astype(np.float32)


def at_cosine(base, target: float, seed: int):
    """A unit vector whose cosine against `base` is `target`.

    Built from an exactly orthogonal complement, so the SCORE the gallery
    computes is the number this function was asked for and not approximately
    it. A band test whose input is "about 0.25" cannot assert an edge.
    """
    rng = np.random.default_rng(seed)
    r = rng.standard_normal(DIM).astype(np.float32)
    perp = r - float(r @ base) * base
    perp = (perp / np.linalg.norm(perp)).astype(np.float32)
    v = target * base + np.sqrt(max(0.0, 1.0 - target * target)) * perp
    return (v / np.linalg.norm(v)).astype(np.float32)


# ----------------------------------------------------------------- store


@pytest.fixture
def store(tmp_path):
    from brain.store.store import Store

    with Store.open(tmp_path / "hexapod.db") as opened:
        yield opened


class DirectSink:
    """A `brain.store.Store` in the shape `perception` writes through."""

    def __init__(self, store) -> None:
        self.store = store
        self.rows: list[dict] = []

    def append(self, value: dict, *, writer: str = "perception.tick") -> None:
        self.rows.append(value)
        self.store.append("ledger", {"source": "perception", "json": value},
                          writer=writer)

    def set(self, table: str, key: str, value: dict, *, writer: str) -> None:
        self.store.set(table, key, value, writer=writer)

    def get(self, table: str, key: str):
        return self.store.get(table, key)

    def query(self, table: str, where=None, order=None, limit=None):
        return self.store.query(table, where, order, limit)


def _wall_base() -> float:
    """One day back, for `test_perception_persist.py`'s reason: `LedgerStore`
    takes the TTL cutoff from the real clock, so a fixed literal here would
    have put these tests on a timer."""
    import datetime as _dt

    return _dt.datetime.now(_dt.UTC).timestamp() - 86_400.0


WALL0 = _wall_base()


def _writer_built_gallery(store, *, label: str = "Ryan",
                          pid: str = "a1b2c3", seed: int = 7,
                          vectors: int = 3):
    """A gallery whose bank came out of the WRITER, and the base vector.

    THE CHAIN, EVERY HOP A REAL CALL:

      `Person.absorb`        the only thing that appends to a durable bank
      `LedgerStore.save`     the `face_prototypes` writer
      `store.set(entities)`  the enrolment ACL's own columns, which is what
                             makes the bank NAMED and so visible to the gallery
      `load_gallery`         the reader, off the same store

    Nothing is hand-assembled. `banked()` in `test_perception_persist.py`
    builds a `Person` with hand-made `Prototype` objects and says so in its
    own docstring ("a full hand-built bank"); brief 237 forbids that here, and
    the reason is that a hand dict agreeing with a reader proves the test's
    spelling rather than the writer's.
    """
    sink = DirectSink(store)
    now = 1000.0
    base = unit(seed)
    ledger = AnonLedger(now=now)
    person = Person(pid=pid, first_seen=now - 60.0, last_seen=now,
                    visit_start=now - 60.0, observations=42)
    for i in range(vectors):
        assert person.absorb(near(base, seed + 1 + i), (i, 0, 0), now - 10.0 + i), (
            "the bank writer refused a vector; the fixture is not built")
    ledger.persons[pid] = person
    record = LedgerStore(sink, wall=lambda: WALL0).save(ledger, now)
    assert record["saved"] is True, record
    rows = store.query("face_prototypes")
    assert len(rows) == vectors, (
        f"the writer wrote {len(rows)} prototype rows, not {vectors}")
    store.set("entities", person_entity_key(pid),
              {"kind": "person", "label": label, "enrolled_by": "conversation"},
              writer="brain.enrol_face")
    gallery = load_gallery(sink.query)
    described = gallery.describe()
    assert described["named_rows"] == 1 and described["vectors"] == vectors, described
    return gallery, base, sink, pid


# =====================================================================
# 1. THE LOSING VOTE'S NUMBER EXISTS
# =====================================================================


def test_a_losing_gallery_read_publishes_its_best_score_and_its_margin(store):
    """The whole task, on a bank the writer built."""
    gallery, base, _sink, _pid = _writer_built_gallery(store)

    #: A face that is NOT this person: a vector at a chosen cosine to the bank's
    #: base, so the top-K mean lands under the bar by construction rather than
    #: by luck.
    stranger = at_cosine(base, 0.25, seed=99)
    outcome = gallery.match_detail(stranger)

    assert outcome.match is None, "the fixture must LOSE or it tests nothing"
    assert outcome.best_below is not None, (
        "THE FAULT: the losing best score was computed and discarded")
    assert outcome.best_below < MATCH_THRESHOLD
    #: ONE LABEL IN THE GALLERY, so there is no other label to compare with and
    #: the margin is ABSENT. Not 0.0 -- a gap of zero is a dead heat between two
    #: refused banks, which is a different reading and is asserted below.
    assert outcome.below_gap is None, (
        "a one-label gallery has no runner-up; None and 0.0 are not the same")
    #: And the old contract is untouched: every caller that only wants the
    #: naming reads `match` and reads it exactly as before.
    assert gallery.match(stranger) is None
    assert gallery.match(base) is not None


def test_the_margin_is_the_distance_to_the_next_label_and_only_to_a_label(store):
    """`below_gap` mirrors `Match.gap` one rung down, by the same rule.

    Two NAMED banks, both refused. The margin is the distance between the two
    labels' best scores, and it is a real number here where the one-label
    gallery above had none.
    """
    gallery, base, sink, _pid = _writer_built_gallery(store, label="Ryan")
    #: A second named person, written through the same writer pair.
    other_base = unit(41)
    ledger = AnonLedger(now=1000.0)
    other = Person(pid="d4e5f6", first_seen=940.0, last_seen=1000.0,
                   visit_start=940.0, observations=42)
    for i in range(3):
        assert other.absorb(near(other_base, 50 + i), (i, 0, 0), 990.0 + i)
    ledger.persons["d4e5f6"] = other
    assert LedgerStore(sink, wall=lambda: WALL0).save(ledger, 1000.0)["saved"]
    sink.store.set("entities", person_entity_key("d4e5f6"),
                   {"kind": "person", "label": "Sam",
                    "enrolled_by": "conversation"}, writer="brain.enrol_face")
    gallery = load_gallery(sink.query)
    assert gallery.describe()["named_rows"] == 2

    #: A face closer to Ryan's bank than to Sam's, both under the bar.
    stranger = at_cosine(base, 0.3, seed=123)
    outcome = gallery.match_detail(stranger)
    assert outcome.match is None
    assert outcome.best_below is not None
    assert outcome.below_gap is not None, (
        "two labels in the gallery: there IS a runner-up to measure against")
    assert outcome.below_gap >= 0.0, "the best is not below the runner-up"

    #: THE CONTROL THAT MAKES THE NUMBER MEAN SOMETHING: the margin is the
    #: difference between the two labels' own best scores, re-derived here from
    #: the per-key scores rather than taken from the same statement.
    q = np.asarray(stranger, dtype=np.float32)
    by_label: dict[str, float] = {}
    for key in gallery.keys():
        bank = np.asarray(gallery._people[key], dtype=np.float32)
        sims = np.sort(bank @ q)[::-1][:SCORE_TOPK]
        lab = gallery._labels.get(key, key)
        by_label[lab] = max(by_label.get(lab, -2.0), float(sims.mean()))
    ranked = sorted(by_label.values(), reverse=True)
    assert outcome.best_below == pytest.approx(ranked[0], abs=1e-6)
    assert outcome.below_gap == pytest.approx(ranked[0] - ranked[1], abs=1e-6)


def test_an_empty_gallery_reports_absent_and_not_a_band(store):
    """ABSENT is not a zero, and a box with no enrolment must not publish a
    confident distribution of near misses it never measured.

    `gallery.NO_ENROLMENT` is the live state of gx10-1 for most of its history
    (results 231 section 2.1's census), so this is the common case and not an
    edge one.
    """
    empty = load_gallery(None)
    assert empty.is_empty
    outcome = empty.match_detail(unit(5))
    assert outcome == MatchOutcome(None, None, None)
    assert outcome.best_below is None, "an empty gallery scored nothing"


def test_a_winning_vote_carries_no_best_below(store):
    """At most one of the two is non-null on any row, which is what makes them
    readable side by side. A `best_below` beside a winner's `score` would be a
    second quantity under a name a reader would take for the first."""
    gallery, base, _sink, _pid = _writer_built_gallery(store)
    outcome = gallery.match_detail(base)
    assert outcome.match is not None and outcome.match.label == "Ryan"
    assert outcome.best_below is None and outcome.below_gap is None


# =====================================================================
# 2. THE REVERSE-APPLY: THE LIVE ABSENCE OF 2026-10-19
# =====================================================================


def _pre_237_match(gallery, embedding):
    """`Gallery.match`'s body as it stood at `385de9c1`, verbatim.

    The loop is the loop that is still there -- `by_label` for every candidate
    BEFORE the threshold filter, for `Match.gap`'s sake -- and the one
    difference is the two statements at the bottom. This is not a mutant: it is
    the deployed code of 2026-10-19 reproduced so the absence it produced can
    be asserted rather than described.
    """
    from perception.gallery import Match

    if gallery.is_empty:
        return None
    q = np.asarray(embedding, dtype=np.float32).reshape(-1)
    best = None
    by_label: dict[str, float] = {}
    for key, bank in gallery._people.items():
        sims = np.asarray(bank, dtype=np.float32).reshape(-1, q.shape[0]) @ q
        if sims.size == 0:
            continue
        score = float(np.sort(sims)[::-1][:SCORE_TOPK].mean())
        label = gallery._labels.get(key, key)
        if score > by_label.get(label, float("-inf")):
            by_label[label] = score
        if score < MATCH_THRESHOLD:
            continue
        if best is None or score > best.score:
            best = Match(label=label, key=key, score=score,
                         best=float(sims.max()), n_compared=int(sims.size))
    if best is None:
        return None                      # <-- `by_label` is discarded HERE
    others = [v for k, v in by_label.items() if k != best.label]
    from dataclasses import replace
    return replace(best, gap=None if not others else best.score - max(others))


def test_the_pre_fix_shape_leaves_the_losing_vote_with_no_number_anywhere(store):
    """THE REVERSE-APPLY, AGAINST THE LIVE ABSENCE AND NOT AGAINST A MUTANT.

    The same writer-built bank, the same stranger, the pre-237 `match` and the
    pre-237 call into `vote` (which is `_apply`'s own call with `det.match`
    None: `label=None`, `score=0.0`, `gap=None` and nothing else). Every one of
    the four numbers is absent afterwards, which IS the reading of 2026-10-19:
    the vote ran, the vote counted, and no surface holds how close it came.
    """
    gallery, base, _sink, _pid = _writer_built_gallery(store)
    stranger = at_cosine(base, 0.25, seed=99)

    #: 1. the pre-fix matcher returns None and keeps nothing.
    assert _pre_237_match(gallery, stranger) is None

    #: 2. the pre-fix caller's vote. `score` 0.0 is `_apply`'s own literal for
    #:    a frame with no Match, and it is NOT a measurement -- which is half
    #:    of why the old `last_match_score` had to be nulled.
    mgr = TrackManager()
    track = _bare_track(mgr)
    track.vote(None, 0.0, 10.0, gap=None)

    assert track.last_match_score is None, (
        "the pre-fix line: a score is kept only when a label was returned")
    assert track.last_match_gap is None
    #: AND THE TWO NEW FIELDS ARE ALSO ABSENT, because the pre-fix caller
    #: passes neither. This is the exact shape of the night: FOUR nulls on a
    #: vote that happened, counted and decided the room.
    assert track.last_match_below is None, (
        "the live absence of 2026-10-19 must reproduce here")
    assert track.last_match_below_gap is None

    #: 3. and the VOTE ITSELF SURVIVED -- which is what makes the absence a
    #:    fault and not a non-event. `vote`'s own docstring: "a `None` here
    #:    means 'embedded, and the gallery did not name it', which is a real
    #:    vote and the one unknown-stable counts".
    assert len(track.votes) == 1
    assert track.votes[0].label is None

    #: 4. the FIXED path, on the same fixture, has the number.
    outcome = gallery.match_detail(stranger)
    fixed = _bare_track(mgr, tid="fixed")
    fixed.vote(None, 0.0, 10.0, gap=None,
               below=outcome.best_below, below_gap=outcome.below_gap)
    assert fixed.last_match_score is None, "still a losing vote"
    assert fixed.last_match_below is not None, "and now it says by how much"
    assert fixed.last_match_below < MATCH_THRESHOLD


def _bare_track(mgr, tid: str = "t0"):
    """One track in a manager, with no detection behind it.

    `Track` is constructed directly because this arm is about `vote`'s two
    statements and nothing else; every other arm in this file drives the real
    `assign`/`update` pair.
    """
    from perception.track import Track

    t = Track(track_id=tid, first_seen=0.0, last_seen=0.0,
              bbox=(100.0, 100.0, 200.0, 200.0))
    mgr.tracks[tid] = t
    return t


# =====================================================================
# 3. THE BANDS, EVERY EDGE DRIVEN AND EVERY BAND PRINTED
# =====================================================================


def test_the_band_edges_are_the_threshold_and_are_not_retyped():
    """The top edge IS `MATCH_THRESHOLD`, read rather than spelled again.

    A band table that re-typed 0.4 could drift off the refusal it is a census
    of, and then "how many came close" would be a distribution against a bar
    the matcher is not using.
    """
    assert BELOW_BAND_EDGES[-1] is MATCH_THRESHOLD or \
        BELOW_BAND_EDGES[-1] == MATCH_THRESHOLD
    assert len(BELOW_BAND_EDGES) == len(BELOW_BAND_NAMES) == 3
    assert BELOW_BAND_EDGES == (0.2, 0.3, 0.4)
    assert list(BELOW_BAND_EDGES) == sorted(BELOW_BAND_EDGES)


def test_the_row_spellings_are_the_gallerys_own_band_names():
    """`row_keys` declares the row and `gallery` defines the bands; this is the
    hop that keeps them one declaration, across a boundary with no third
    module to put the constant in -- the same arrangement as
    `YAW_DIST_BUCKET_KEYS` against `track.YAW_BUCKET_NAMES`."""
    assert pk.VOTE_CENSUS_BAND_KEYS == tuple(
        f"votes_lost_{name}" for name in BELOW_BAND_NAMES)
    import brain.row_keys as bk

    assert bk.VOTE_CENSUS_BAND_KEYS == pk.VOTE_CENSUS_BAND_KEYS


@pytest.mark.parametrize(("score", "band"), [
    # EVERY EDGE, FROM BOTH SIDES, and the bottom is OPEN: a cosine between
    # unit vectors runs to -1, so a face scoring -0.3 against every bank is a
    # real reading and must land somewhere.
    (-1.0, "lt_020"),
    (-0.3, "lt_020"),
    (0.0, "lt_020"),
    (0.19999, "lt_020"),
    (0.2, "020_030"),
    (0.25, "020_030"),
    (0.29999, "020_030"),
    (0.3, "030_040"),
    (0.39999, "030_040"),
])
def test_the_classifier_at_every_edge(score, band):
    assert below_band(score) == band


@pytest.mark.parametrize("score", [MATCH_THRESHOLD, 0.5, 1.0])
def test_a_score_that_cleared_the_bar_is_not_a_losing_vote(score):
    """It raises instead of answering. A classifier that quietly returned
    `030_040` for a winner would mix cleared votes into the refusal census, and
    the band table would then be a distribution over two populations."""
    with pytest.raises(ValueError, match="not below MATCH_THRESHOLD"):
        below_band(score)


def _face(emb=None, *, x: float = 860.0, best_below=None, below_gap=None,
          match=None, tick_n: int = 0):
    """One detected, embedded face, with the bbox ADVANCING per tick.

    The movement is not decoration: the motion guard (task 113 B.3) refuses a
    status to a face that never moves four pixels, so a still fixture is a
    photograph on the wall and 39 tests in this tree once said so.
    """
    from perception.faces_stage import Face

    xx = x + 3.0 * tick_n
    det = Detection(
        bbox=(xx, 440.0, xx + 200.0, 640.0), score=0.9,
        landmarks=np.zeros((5, 2), dtype=np.float32),
        pose=Pose(yaw_ratio=0.1, eye_roll_deg=0.0),
        admitted=True, identifiable=True,
    )
    return Face(detection=det, embedding=emb, match=match,
                best_below=best_below, below_gap=below_gap)


def test_the_census_partition_is_closed_and_every_band_is_printed():
    """THE WHOLE BAND TABLE, driven one vote into each band plus the two
    absences, with the closed partition asserted in both halves.

    A band census that printed only its non-empty buckets could not tell a
    measured zero from a band the writer forgot, and a census whose halves do
    not add up is counting something other than its own subject.
    """
    mgr = TrackManager()
    now = 0.0
    #: one losing vote per band, by driving `_apply` through the real `assign`
    plan = [0.05, 0.25, 0.35, 0.25]
    for i, below in enumerate(plan):
        mgr.assign([_face(emb=unit(1), best_below=below, tick_n=i)], now)
        now += TICK
    #: a losing vote with NO candidate at all -- the gallery held nothing it
    #: could score. ABSENT, and it must not land in `lt_020`.
    mgr.assign([_face(emb=unit(1), best_below=None, tick_n=4)], now)
    now += TICK
    #: and one that CLEARED, so `votes_cleared` has a denominator of its own
    from perception.gallery import Match

    won = Match(label="Ryan", key="id:Ryan", score=0.81, best=0.9, n_compared=3)
    mgr.assign([_face(emb=unit(1), match=won, tick_n=5)], now)

    counters = mgr.describe(now)["counters"]

    #: EVERY KEY, including the empty band, named explicitly
    assert counters["votes"] == 6
    assert counters["votes_cleared"] == 1
    assert counters["votes_lost"] == 5
    assert counters["votes_lost_no_candidate"] == 1
    assert counters["votes_lost_lt_020"] == 1
    assert counters["votes_lost_020_030"] == 2
    assert counters["votes_lost_030_040"] == 1

    #: THE PARTITION, BOTH HALVES
    assert counters["votes"] == counters["votes_cleared"] + counters["votes_lost"]
    bands = sum(counters[k] for k in pk.VOTE_CENSUS_BAND_KEYS)
    assert counters["votes_lost"] == counters["votes_lost_no_candidate"] + bands

    #: and the declared key set IS the writer's key set, in both directions
    assert pk.VOTE_CENSUS_KEYS <= set(counters), (
        f"declared and not written: {sorted(pk.VOTE_CENSUS_KEYS - set(counters))}")
    assert {k for k in counters if k.startswith("votes")} == set(pk.VOTE_CENSUS_KEYS)


def test_a_process_that_has_seen_no_face_reads_absent_and_not_a_distribution():
    """Zero is not absent, and `votes` is the denominator that tells them
    apart. Every band 0 under `votes` 0 says nothing whatever about the
    gallery; the same bands under `votes` 4,000 say the gallery named
    everybody."""
    counters = TrackManager().describe(0.0)["counters"]
    assert counters["votes"] == 0
    assert all(counters[k] == 0 for k in pk.VOTE_CENSUS_BAND_KEYS)
    assert set(pk.VOTE_CENSUS_KEYS) <= set(counters), (
        "the bands exist from construction; an absent KEY and a zero COUNT "
        "are different readings and the row must not confuse them")


# =====================================================================
# 4. THE CHAIN: GALLERY -> FACE -> VOTE -> TRACK -> ENTITY -> ROSTER ROW
# =====================================================================


class _StubDetector:
    """A detector with no model behind it; `cv2` is absent from this venv."""

    size = "1080p"

    def __init__(self) -> None:
        self.calls = 0
        self.bbox = (860.0, 440.0, 1060.0, 640.0)
        #: `persons.prototype_bucket` bands on (brightness, |yaw|, |roll|), so
        #: a fixture with ONE pose fills ONE bucket and `Person.absorb`
        #: replaces that slot in place for ever -- the bank never GROWS and the
        #: `person.bank_append` arm measures nothing. The banking test drives
        #: this instead of leaving it at a constant.
        self.yaw = 0.1
        self.roll = 0.0

    def detect(self, bgr, *, keep_rejected: bool = False):
        self.calls += 1
        x0, y0, x1, y1 = self.bbox
        return [Detection(
            bbox=(x0, y0, x1, y1), score=0.9,
            landmarks=np.array([[x0 + 40, y0 + 50], [x0 + 120, y0 + 50],
                                [x0 + 80, y0 + 100], [x0 + 50, y0 + 140],
                                [x0 + 110, y0 + 140]], np.float32),
            pose=Pose(yaw_ratio=self.yaw, eye_roll_deg=self.roll),
            admitted=True, identifiable=True)]

    def describe(self):
        return {"model": "stub"}

    def close(self):
        pass


class _StubEmbedder:
    """Returns whatever vector the rig is currently showing the camera."""

    def __init__(self) -> None:
        self.vector = None
        self.calls = 0

    def embed_face(self, frame, landmarks):
        self.calls += 1
        return self.vector

    def describe(self):
        return {}

    def close(self):
        pass


def _slot(image=None):
    frame = None
    if image is not None:
        frame = Frame(etag='"salt-j1"', seq=1, salt="salt",
                      recv_ts="2026-10-19T14:00:00.000Z", recv_monotonic=0.0,
                      fetch_ms=1.0, decode_ms=2.0, bytes_len=10, image=image,
                      decoder="stub")
    return FrameSlot(frame=frame, fresh=True, age_s=0.0, camera="ok",
                     camera_ok=True, dark_s=0.0, frozen_s=0.0)


class Rig:
    """The deployed stages on a clock the test holds, with a REAL `FaceStage`.

    This is the chain the brief's step 1 is about, end to end: the gallery is
    consulted by `identify_stage`, the numbers land on the `Face`, the tracker
    votes from the `Face`, the entity copies the track in `sight` and the
    roster row is built by `room.RoomStage._person`. No hop is simulated.
    """

    def __init__(self, sink, gallery, *, step: float = TICK) -> None:
        self.mono = [1000.0]
        self.wall = [WALL0]
        self.step = step
        self.detector = _StubDetector()
        self.embedder = _StubEmbedder()
        self.faces = FaceStage(detector=self.detector, embedder=self.embedder,
                               gallery=gallery)
        self.persons = PersonsStage(self.faces, clock=lambda: self.mono[0])
        self.room = RoomStage(self.persons, faces=self.faces, store=sink,
                              wall=lambda: self.wall[0], wakes=_Wakes())
        self.events: list = []
        #: WHAT WAS EMITTED, counted per tick BEFORE `room()` runs. It has to
        #: be taken here: `update_stage` replaces `last_events` every tick, so
        #: after the fact there is nothing left to compare the ledger against
        #: -- which is exactly why the drop this file's section 7 asserts
        #: against went unnoticed.
        from collections import Counter

        self.emitted: Counter = Counter()
        self.image = np.zeros((1080, 1920, 3), np.uint8)

    def tick(self, vector) -> None:
        self.embedder.vector = vector
        x0, y0, x1, y1 = self.detector.bbox
        self.detector.bbox = (x0 + 3.0, y0, x1 + 3.0, y1)
        slot = _slot(self.image)
        self.faces.detect_stage(slot)
        self.faces.identify_stage(slot)
        self.persons.assign_stage(None)
        self.persons.update_stage(None)
        self.events.extend(self.persons.last_events)
        self.emitted.update(e.type for e in self.persons.last_events)
        self.room(slot)
        self.mono[0] += self.step
        self.wall[0] += self.step

    def roster(self):
        payload = self.room.payload(self.room.last_slot) \
            if hasattr(self.room, "last_slot") else None
        return payload

    def of_type(self, name: str):
        return [e for e in self.events if e.type == name]


class _Wakes:
    def __init__(self):
        self.seen = []

    def __call__(self, *a, **kw):
        self.seen.append((a, kw))

    def deliver(self, *a, **kw):
        self.seen.append((a, kw))
        return None


def test_the_roster_row_carries_the_losing_votes_number(store):
    """THE SURFACE A READER ACTUALLY WATCHES, with the number on it.

    Before this task `room_now.roster[]` carried NO match score of any kind:
    `match_score`/`match_gap` existed only in `people._resolution_evidence`,
    the detail of `person.identity_resolved`, so a night in which the vote
    never resolved produced no scored row anywhere.
    """
    gallery, base, sink, _pid = _writer_built_gallery(store)
    stranger = at_cosine(base, 0.25, seed=99)
    rig = Rig(sink, gallery)
    for _ in range(12):
        rig.tick(stranger)

    row = _roster_row(sink)
    assert row is not None, "no roster row was published"
    assert row["match_score"] is None, "the vote LOST; there is no winner"
    assert row["match_best_below"] is not None, (
        "THE WHOLE TASK: the roster row says how close the gallery came")
    assert row["match_best_below"] < MATCH_THRESHOLD
    assert row["match_below_gap"] is None, "one label in the gallery"


def test_a_recognised_person_carries_the_winning_score_and_no_best_below(store):
    """The other side of the bar, on the same chain and the same row."""
    gallery, base, sink, _pid = _writer_built_gallery(store)
    rig = Rig(sink, gallery)
    for _ in range(12):
        rig.tick(base)
    row = _roster_row(sink)
    assert row is not None
    assert row["match_score"] is not None and row["match_score"] >= MATCH_THRESHOLD
    assert row["match_best_below"] is None
    assert row["match_below_gap"] is None


def _roster_row(sink):
    """The newest `state.room_now` roster row for the only person in it.

    THE ROW IS ONE HOP DOWN AND THAT HOP IS WHERE A READER GOES WRONG:
    `RoomStage._write_state` writes `{"json": payload}`, and the `state` row the
    store hands back wraps that again with its own `key`, `ts`, `writer` and
    `id` columns. A reader that took `row["roster"]` would get None for ever
    and print a clean pass over nothing -- which is `present_duration_s`'s
    fault (task 35 B.4) one level up.
    """
    row = sink.store.get("state", "room_now")
    assert row, "the room stage wrote no state row at all"
    payload = row["json"]
    assert "roster" in payload, sorted(payload)
    roster = payload["roster"]
    return roster[0] if roster else None


def test_the_losing_row_carries_no_label_no_key_and_no_pid_of_the_bank(store):
    """THE PRIVACY ASSERTION, and it is an assertion and not a comment.

    A near miss against a named person is that person's name beside a
    stranger's face. The roster row of a losing vote may carry a score and a
    margin and nothing that identifies whose bank nearly won -- so the label
    the gallery refused must appear in NO value on the row.
    """
    gallery, base, sink, pid = _writer_built_gallery(store, label="Ryan")
    stranger = at_cosine(base, 0.25, seed=99)
    rig = Rig(sink, gallery)
    for _ in range(12):
        rig.tick(stranger)
    row = _roster_row(sink)
    assert row is not None and row["match_best_below"] is not None
    blob = repr(row)
    assert "Ryan" not in blob, (
        f"the refused label reached the row: {blob}")
    assert "id:Ryan" not in blob
    #: the pid of the bank that nearly won is not on it either
    assert pid not in blob, f"the losing bank's pid reached the row: {blob}"
    #: and the row's own key is the STRANGER's, which is a `tr:` or `anon:`
    #: rung and never the refused `id:` one
    assert not str(row["key"]).startswith("id:")


# =====================================================================
# 5. ONE ROW PER TRANSITION PER TRACK -- COUNTED OVER FORTY FRAMES
# =====================================================================


def test_forty_frames_with_one_transition_write_exactly_one_row(store):
    """THE COUNT, NOT THE PRESENCE. Brief 237 step 3.

    A transition row is not a state row. The whole risk in this writer is that
    it emits on every tick a track is in the losing state, which at 8 Hz is
    about eight rows a second per person -- the `camera_motion.shifts` reading
    (180,310 rows taken for a day's worth) all over again, and useless for the
    question "when did the vote let go". So the assertion is `== 1`, and a
    writer that emitted per frame fails it with 40 (or 34, or whatever the
    window arithmetic gives), which "a row exists" could never catch.

    THE WARM-UP IS NOT COUNTED and that is the point of the fixture: the forty
    frames are forty frames WITH ONE TRANSITION IN THEM, so the track reaches
    `known` first and the event list is cleared at that boundary. Counting
    from a cold track would include the lost-to-named edge as well and the
    assertion would be 2, which measures something the brief did not ask for.
    """
    gallery, base, sink, _pid = _writer_built_gallery(store)
    stranger = at_cosine(base, 0.25, seed=99)
    #: 0.5 s a frame, so `track.WINDOW_SECONDS` (10 s) is 20 votes and the
    #: window turns over inside forty frames. At 0.125 s it would not, and the
    #: transition would fall outside the span being counted -- a fixture that
    #: asserted 0 and read as a pass.
    rig = Rig(sink, gallery, step=0.5)
    for _ in range(24):
        rig.tick(base)
    track = next(iter(rig.persons.tracker.tracks.values()))
    assert (track.status, track.label) == ("known", "Ryan"), (
        "the warm-up did not reach `known`; nothing below would be a transition")

    #: THE CONTROL: the warm-up ITSELF produced an edge row, so this writer is
    #: not simply silent. Without this line a `== 1` below is indistinguishable
    #: from a writer that emits once and never again.
    warm = [e for e in rig.events if e.type == pk.PERSON_IDENTITY_EDGE]
    assert len(warm) == 1 and warm[0].detail[pk.IDENTITY_EDGE_DIRECTION] == \
        pk.IDENTITY_EDGE_LOST_TO_NAMED

    rig.events.clear()
    for _ in range(40):
        rig.tick(stranger)

    rows = [e for e in rig.events if e.type == pk.PERSON_IDENTITY_EDGE]
    assert len(rows) == 1, (
        f"forty frames with one transition wrote {len(rows)} rows: "
        + repr([r.detail[pk.IDENTITY_EDGE_DIRECTION] for r in rows]))
    detail = rows[0].detail
    assert detail[pk.IDENTITY_EDGE_DIRECTION] == pk.IDENTITY_EDGE_NAMED_TO_LOST
    assert detail[pk.IDENTITY_EDGE_DIRECTION] in pk.IDENTITY_EDGE_DIRECTIONS
    #: THE SCORE AT THE TRANSITION, which is the half that did not exist:
    #: no winner, and a number saying how close the refusal came.
    assert detail[pk.MATCH_SCORE] is None
    assert detail[pk.MATCH_BEST_BELOW] is not None
    assert detail[pk.MATCH_BEST_BELOW] < MATCH_THRESHOLD
    #: and the track it is about, so the row joins to the tracker's own story
    assert detail[pk.IDENTITY_EDGE_TRACK_ID] == track.track_id
    assert detail[pk.IDENTITY_EDGE_WAS_STATUS] == "known"
    #: `identity` is null: there is no name NOW. The `key` is the entity's own
    #: and still `id:` through the identity linger -- see the writer's
    #: docstring for why that is the room model's key and not a leak.
    assert rows[0].identity is None


def test_a_track_that_never_voted_produces_no_edge_row(store):
    """The arm that says the writer is not firing on everything. A face with no
    embedding casts no vote at all (rules 2, "Inline embed failure": no `None`
    is injected), so there is no edge to record and no row."""
    gallery, _base, sink, _pid = _writer_built_gallery(store)
    rig = Rig(sink, gallery)
    for _ in range(20):
        rig.embedder.vector = None
        rig.tick(None)
    assert rig.faces.faces_embedded >= 1
    assert [e for e in rig.events if e.type == pk.PERSON_IDENTITY_EDGE] == []
    counters = rig.persons.tracker.describe()["counters"]
    assert counters["votes"] == 0, (
        "a face with no embedding is not a vote, so it is not in the census "
        "either -- a denominator that counted it would understate the "
        "gallery's hit rate")


# =====================================================================
# 6. ONE ROW PER BANKING DECISION -- THE ROW RESULTS 231 SECTION 4 LACKED
# =====================================================================


def _bank_run(sink, gallery, *, ticks: int = 140, seed: int = 300):
    """A dwelling, attentive person whose POSE MOVES THROUGH THE BUCKETS.

    `persons.prototype_bucket` bands on (brightness, |yaw|, |roll|) and
    `Person.absorb` replaces the slot of an existing bucket IN PLACE, so a
    fixture with one pose fills one bucket and the bank never GROWS. A banking
    test built on a constant pose measures zero appends and reads as a pass.
    """
    rig = Rig(sink, gallery, step=0.25)
    base = at_cosine(unit(7), 0.25, seed=99)
    yaws = [0.05, 0.15, 0.25, 0.35, 0.05]
    for i in range(ticks):
        rig.detector.yaw = yaws[(i // 10) % len(yaws)]
        rig.tick(near(base, seed + i, spread=0.02))
    return rig


def test_a_banking_decision_writes_one_row_naming_the_rung_and_never_a_label(store):
    """Brief 237 step 2's second row, and the rate that made it an APPEND row.

    `absorbs` counts GATE OPENINGS and is 60 over 35 s of one dwelling person;
    `Person.absorb` returning True is also 60 of 60, because it replaces an
    existing bucket's slot in place. The bank GROWING is 2. The row is the
    third of those, which is brief 237's own words -- "a new prototype
    appended" -- and the only one of the three that is bounded by anything
    other than the tick rate.
    """
    gallery, _base, sink, bank_pid = _writer_built_gallery(store, label="Ryan")
    rig = _bank_run(sink, gallery)
    led = rig.persons.ledger

    rows = [e for e in rig.events if e.type == pk.PERSON_BANK_APPEND]
    #: THE RATE, MEASURED, with its denominators beside it -- which is what
    #: brief 237 means by "counted first by a fixture night before the rate is
    #: believed". The three numbers are three different quantities and the row
    #: is deliberately the smallest.
    assert led.absorbs > 10, "the banking gate never opened; nothing is driven"
    assert led.bank_appends == len(rows), (
        "the counter and the rows must be the same event, counted twice")
    assert len(rows) < led.absorbs / 5, (
        f"{len(rows)} rows against {led.absorbs} gate openings: an append row "
        "at the tick rate is 28,800 ledger rows an hour of presence")

    detail = rows[0].detail
    #: THE RUNG AND NOTHING MORE
    assert detail[pk.BANK_APPEND_RUNG] == "anon:"
    assert detail[pk.BANK_APPEND_RUNG] in ("id:", "anon:", "tr:")
    #: the score the decision stood on, and the bank's size after it
    assert detail["cos"] >= 0.6, "the absorb bar is ABSORB_MIN_COS"
    assert detail["prototypes"] >= 1
    assert rows[-1].detail["prototypes"] > rows[0].detail["prototypes"], (
        "the rows must show the slots filling, which is results 231 section "
        "4's twelve-slot reading from the writer instead of a census")
    #: results 231 section 6b's discriminating question, from the writer
    assert detail[pk.BANK_APPEND_TRACK_STATUS] in (
        "identifying", "unknown_stable", "known", "uncertain")

    #: NOT MERGED, and said as a resolver plus a null rather than one null:
    #: `merged_resolver` names WHO answered, so "no gallery was reachable" and
    #: "the key is live" are two readings and not one absence.
    assert detail[pk.BANK_APPEND_MERGED_RUNG] is None
    assert detail[pk.BANK_APPEND_MERGED_RESOLVER] == pk.BANK_RESOLVER_GALLERY

    #: THE PRIVACY ASSERTION. The row is about a stranger's bank; the named
    #: person in the gallery must not appear in it, and neither must the
    #: NAMED bank's pid.
    blob = repr(rows[0].detail) + repr(rows[0].key) + repr(rows[0].identity)
    assert "Ryan" not in blob, blob
    assert bank_pid not in blob, blob
    assert not rows[0].key.startswith("id:")


def test_the_row_says_when_a_bank_is_merged_into_another_by_rung(store):
    """RESULTS 231 SECTION 4'S OWN FINDING, from the writer this time.

    That note measured a 12-vector bank built while Ryan sat in front of the
    robot whose entity row is `merged_into` another NAMED person, and could
    state it only as a correlation because the append path wrote nothing. Here
    the tombstone is written through the enrolment ACL, the gallery is reloaded
    off the store the way `FaceStage.reload_gallery` does, and the next append
    row says so -- as the SURVIVOR'S RUNG and never the survivor's name.
    """
    gallery, _base, sink, _bank_pid = _writer_built_gallery(store, label="Ryan")
    rig = _bank_run(sink, gallery, ticks=140)
    pid = next(iter(rig.persons.ledger.persons))

    #: the tombstone, through the column set `brain/store/acl.py` permits
    sink.store.set("entities", f"anon:{pid}",
                   {"kind": "person", "merged_into": "id:Ryan"},
                   writer="brain.enrol_face")
    reloaded = load_gallery(sink.query)
    assert reloaded.retired.get(f"anon:{pid}") == "id:Ryan", (
        f"the tombstone did not reach the gallery: {reloaded.retired}")
    rig.faces.gallery = reloaded

    before = len(rig.persons.ledger.persons[pid].prototypes)
    rig.events.clear()
    rows: list = []
    base = at_cosine(unit(7), 0.25, seed=99)
    for i in range(240):
        rig.detector.yaw = [0.05, 0.15, 0.25, 0.35][i % 4]
        rig.detector.roll = [0.0, 20.0, 35.0][(i // 7) % 3]
        rig.tick(near(base, 900 + i, spread=0.02))
        rows = [e for e in rig.events if e.type == pk.PERSON_BANK_APPEND]
        if rows:
            break
    assert rows, (
        f"no further append in 240 ticks (slots were {before}); the arm "
        "would be green over nothing")
    detail = rows[0].detail
    assert detail[pk.BANK_APPEND_MERGED_RUNG] == "id:", (
        "a bank appending into a key that resolves to a NAMED person is the "
        "shape of results 231 section 4, and this is the field that says so")
    assert detail[pk.BANK_APPEND_RUNG] == "anon:"
    #: and the survivor's NAME is not on the row, only its rung
    assert "Ryan" not in repr(detail), repr(detail)


def test_the_two_new_event_names_are_declared_and_linted(store):
    """An event name is the one key both sides select on; a bare string in a
    registered file is what the lint exists to forbid."""
    import brain.row_keys as bk

    for name in (pk.PERSON_IDENTITY_EDGE, pk.PERSON_BANK_APPEND):
        assert name in pk.PERCEPTION_EVENTS
        assert name in pk.LINTED_EVENTS
        assert name in bk.PERCEPTION_EVENTS
    #: and they are NOT room events: an instrument does not belong in ROOM.md
    from perception.people import ROOM_EVENT_TYPES

    assert pk.PERSON_IDENTITY_EDGE not in ROOM_EVENT_TYPES
    assert pk.PERSON_BANK_APPEND not in ROOM_EVENT_TYPES


def test_the_rung_helper_publishes_a_prefix_and_never_a_key():
    """`key_prefix` is the one place the rung rule is implemented, so a row
    cannot reimplement it by slicing a key at the call site."""
    assert key_prefix("id:Ryan") == "id:"
    assert key_prefix("anon:450ed9") == "anon:"
    assert key_prefix("tr:6c4374") == "tr:"
    #: a key this ladder does not recognise answers None rather than raising:
    #: this feeds a published row, and an instrument that raises stops the tick
    #: it was added to observe.
    assert key_prefix("whatever") is None
    for key in ("id:Ryan", "anon:450ed9", "tr:6c4374"):
        assert key_prefix(key) is not None
        assert key[len(key_prefix(key)):] not in (key_prefix(key),)
        assert len(key_prefix(key)) < len(key), "a prefix, never the key"


# =====================================================================
# 7. EVERY EMITTED ROW REACHES THE LEDGER -- the defect this task found
# =====================================================================


def test_every_emitted_event_reaches_the_ledger_on_a_skipped_write_tick(store):
    """THE DEFECT FOUND BY MEASURING THE DELIVERY AND NOT BY READING IT.

    `RoomStage._maybe_write` drained `persons.last_events` into the ledger
    BELOW its own early `return`, so a tick's events were written only when the
    room stage had also decided to write `state.room_now` -- a signature change
    or the 5 s heartbeat. `PersonsStage.update_stage` REPLACES `last_events`
    every tick, so an event emitted on a skipped tick was not deferred, it was
    destroyed.

    `_signature_of` is narrow by design and `payload["events"]` filters to
    `ROOM_EVENT_TYPES`, so an event that is an INSTRUMENT is invisible to the
    signature that decides whether its own row gets written. Measured on this
    fixture before the repair: `person.bank_append` EMITTED 2, LEDGERED 0,
    against `state_writes` 9 and `state_skipped` 131.

    THE ASSERTION IS EMITTED == LEDGERED PER EVENT TYPE, with `state_skipped`
    asserted LARGE first -- on a run where every tick wrote, this arm cannot
    fail and would be green-first.
    """
    gallery, _base, sink, _pid = _writer_built_gallery(store)
    rig = _bank_run(sink, gallery, ticks=140)
    emitted = rig.emitted
    assert rig.room.counters.state_skipped > 50, (
        f"only {rig.room.counters.state_skipped} ticks skipped the state "
        "write; on a run that writes every tick this arm cannot fail")
    assert emitted.get(pk.PERSON_BANK_APPEND, 0) > 0, "nothing was emitted"

    from collections import Counter

    ledgered = Counter(r["json"].get("event")
                       for r in sink.store.query("ledger"))
    for name, n in sorted(emitted.items()):
        assert ledgered.get(name, 0) == n, (
            f"{name}: emitted {n}, ledgered {ledgered.get(name, 0)} -- "
            "an event emitted on a skipped write tick is destroyed, not "
            "deferred")
