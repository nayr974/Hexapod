"""Task 31 Part C.3: the recorder and the replayer, and the clock they run on.

`docs/tasks/31-head-perception-slice-1.md` C.3: "record three sequences from the
live pull ... as JPEG files with their receive times under `~/bench-archive/31/`
..., replay them through the tick with the clock from the file times, and assert
the rules".

Everything here is offline. The Pi is never contacted, no real detector is
loaded and no CUDA runtime is needed: the recorder is driven by hand-built
`FetchResult`s and the replay runs `HeadIngest` with `stages=()`, because what
these tests pin is the ingest seam and the clock, not Part B (which has its own
tests). Four things:

  1. A recording keeps the ETag, the encoder sequence and the receive time on
     EVERY tick -- a 304 and a 503 included -- so the replay can reproduce
     caveat 8's two signatures instead of a tidied stream of fresh frames.
  2. **The replay's clock is the file times.** `time.monotonic()` and
     `time.time()` are not read for any decision: a replayed 15 s gap between
     two frames makes the camera `frozen` even though the replay took
     milliseconds.
  3. The frames are re-hashed against the manifest, so a sequence that has been
     touched fails loudly rather than replaying something else.
  4. The assertions are the PERSON rules, not the object ones (caveat 4): a
     person at persistence 1.0 on its first sighting passes R1, a person minted
     at 0.25 fails it, two dwell wakes for one pid fail R4, and the rules that
     need a gallery or a second viewpoint are reported as `cannot-assert`
     rather than silently dropped.
"""

from __future__ import annotations

import json

import pytest
from perception.ingest_head import (
    CAMERA_FROZEN,
    CAMERA_OK,
    DARK,
    FRESH,
    UNCHANGED,
    Config,
    FetchResult,
    HeadIngest,
)
from perception.ingest_head import WARMUP_JPEG as JPEG
from perception.people import PERSON_LEAVE_HOLD_S
from perception.persistence import PERSON_TTL_S
from perception.replay import (
    ReplayClock,
    ReplayFetcher,
    Sequence,
    SequenceRecorder,
    assert_rules,
)


def _result(kind: str, *, t: float, seq: int | None = None, payload: bytes | None = None,
            status: int | None = None) -> FetchResult:
    etag = f'"salt-j{seq}"' if seq is not None else None
    return FetchResult(
        kind=kind, status=status, etag=etag, seq=seq, salt="salt",
        payload=payload, fetch_ms=12.5, recv_monotonic=1000.0 + t,
        recv_ts=f"2026-09-12T00:00:{t:06.3f}Z".replace("00:0", "00:0"),
    )


def _record(tmp_path, rows):
    rec = SequenceRecorder(tmp_path / "seq", name="seq", config=Config())
    for r in rows:
        rec.observe(r)
    rec.close()
    return Sequence.load(tmp_path / "seq")


def test_a_recording_keeps_every_tick_not_every_frame(tmp_path):
    """A 304 and a 503 are rows with no file. Caveat 8 needs them."""
    seq = _record(tmp_path, [
        _result(FRESH, t=0.0, seq=1, payload=JPEG, status=200),
        _result(UNCHANGED, t=0.125, seq=1, status=304),
        _result(DARK, t=0.250, status=503),
        _result(FRESH, t=0.375, seq=2, payload=JPEG, status=200),
    ])
    assert [r["kind"] for r in seq.rows] == [FRESH, UNCHANGED, DARK, FRESH]
    assert [r["seq"] for r in seq.rows] == [1, 1, None, 2]
    # The ETag and the receive time survive per frame -- the brief's two
    # reasons: the replay's clock, and C.5's sequence numbers.
    assert all(r["recv_ts"] for r in seq.rows)
    assert seq.rows[0]["etag"] == '"salt-j1"'
    # Only the fresh ticks carry a file, and each carries its own sha256.
    assert sum(1 for r in seq.rows if r.get("file")) == 2
    assert all(len(r["sha256"]) == 64 for r in seq.rows if r.get("file"))
    assert seq.meta["frames_fresh"] == 2
    assert seq.meta["frames_unchanged"] == 1
    assert seq.meta["frames_dark"] == 1
    assert seq.verify() == []


def test_the_replay_clock_is_the_file_times_and_nothing_else(tmp_path):
    """A 15 s gap in the FILES freezes the camera, in a replay that took ms.

    `CameraHealth` calls the camera frozen after `frozen_after_s` (15 s) without
    a new ETag. Here the wall clock advances by microseconds and the file clock
    by 20 s, and it is the file clock that decides -- which is the whole claim
    "the replay's clock comes from the file times" reduced to one assertion.
    """
    seq = _record(tmp_path, [
        _result(FRESH, t=0.0, seq=1, payload=JPEG, status=200),
        _result(UNCHANGED, t=20.0, seq=1, status=304),
    ])
    clock = ReplayClock()
    fetcher = ReplayFetcher(seq, clock)
    ingest = HeadIngest(Config(), fetcher=fetcher, clock=clock.mono)

    slot, _ = ingest.poll()
    assert clock.mono() == 0.0
    assert slot.camera == CAMERA_OK
    assert slot.fresh is True

    slot, _ = ingest.poll()
    assert clock.mono() == pytest.approx(20.0)
    assert slot.fresh is False
    assert slot.camera == CAMERA_FROZEN      # 20 s > frozen_after_s, on file time
    assert slot.camera_ok is False
    assert slot.age_s == pytest.approx(20.0)
    # And the slot still carries the LAST DECODED frame, which is what makes a
    # frozen camera age tracks instead of blanking them (caveat 8).
    assert slot.frame is not None
    assert slot.frame.etag == '"salt-j1"'
    # The recorded receive time is what the frame carries, not "now".
    assert slot.frame.recv_ts == seq.rows[0]["recv_ts"]
    assert fetcher.exhausted is False
    ingest.poll()
    assert fetcher.exhausted is True


def test_a_touched_frame_fails_the_hash_rather_than_replaying_something_else(tmp_path):
    seq = _record(tmp_path, [_result(FRESH, t=0.0, seq=1, payload=JPEG, status=200)])
    (seq.dir / seq.rows[0]["file"]).write_bytes(JPEG + b"\x00")
    bad = seq.verify()
    assert len(bad) == 1 and "sha256 mismatch" in bad[0]


def test_a_missing_manifest_is_not_a_sequence(tmp_path):
    (tmp_path / "empty").mkdir()
    with pytest.raises(FileNotFoundError):
        Sequence.load(tmp_path / "empty")


# ---------------------------------------------------------------- assertions


class _FakeObserver:
    """The per-tick timeline `RunObserver` builds, without a tick to build it."""

    def __init__(self, rows, events):
        self.rows = rows
        self.events = events


def _timeline(persistence: float, *, n: int = 40, dt: float = 0.125):
    rows = []
    for i in range(n):
        t = round(i * dt, 3)
        rows.append({
            "i": i, "t": t, "ts": None, "fresh": True, "camera": "ok",
            "camera_ok": True, "n_present": 1, "people": 0, "unknowns": 1,
            "names": [], "faces": 1,
            # Task 35 Part B.1: the fake timeline now carries what the real
            # one does -- the ledger's minted pids and, per row, `present_s`
            # (the key `room.RoomStage._person` actually publishes; the old
            # fixture wrote `present_duration_s`, which nothing produces, and
            # that is why R2 asserted nothing against real recordings) and the
            # row's own `in_view` flag.
            "minted": ["p1"], "banked": ["p1"],
            "roster": [{"key": "anon:p1", "identity": None, "pid": "p1",
                        "status": "unknown_stable", "persistence": persistence,
                        "entered": t >= 3.0, "in_view": True,
                        "last_seen_age_s": 0.0, "present_s": t}],
        })
    return rows


def _ladder(*, mint_at: int = 8, n: int = 40, dt: float = 0.125):
    """TASK 113 B.3's ladder: `tr:<track>` with no pid, then `anon:<pid>`.

    The rekey and the mint happen on the same tick, and the `tr:` key vanishes
    in it -- which is what makes the appearance of `anon:p1` a MIGRATION and not
    a birth. `minted` is empty before that tick because the ledger has not
    minted anything yet, which is the honest fixture: a `minted` that already
    carried `p1` would have let the birth clause pass for the wrong reason.
    """
    rows = []
    for i in range(n):
        t = round(i * dt, 3)
        on_rung = i < mint_at
        rows.append({
            "i": i, "t": t, "ts": None, "fresh": True, "camera": "ok",
            "camera_ok": True, "n_present": 1, "people": 0, "unknowns": 1,
            "names": [], "faces": 1,
            "minted": [] if on_rung else ["p1"],
            "banked": [] if on_rung else ["p1"],
            "roster": [{
                "key": "tr:t1" if on_rung else "anon:p1",
                "identity": None,
                "pid": None if on_rung else "p1",
                "status": "identifying" if on_rung else "unknown_stable",
                "persistence": 1.0, "entered": t >= 0.571, "in_view": True,
                "last_seen_age_s": 0.0, "present_s": t,
            }],
        })
    return rows


def _sequence(tmp_path):
    return _record(tmp_path, [_result(FRESH, t=0.0, seq=1, payload=JPEG, status=200)])


def test_r1_is_the_person_rule_not_the_object_ramp(tmp_path):
    """Caveat 4: a person is 1.0 on the first sighting. 0.25 is the object ramp."""
    seq = _sequence(tmp_path)
    ok = assert_rules(_FakeObserver(_timeline(1.0), []), [], sequence=seq)
    r1 = next(c for c in ok if c.name.startswith("R1"))
    assert r1.status == "pass"

    ramped = assert_rules(_FakeObserver(_timeline(0.25), []), [], sequence=seq)
    r1 = next(c for c in ramped if c.name.startswith("R1"))
    assert r1.status == "fail"


def test_r2_fails_a_person_admitted_without_the_ledgers_mint(tmp_path):
    """TASK 35 PART B.1. R2's rule changed, so this test did: there is no 3.0 s
    hold to be early for. What R2 now catches is a row BORN without the mint
    evidence -- the shape of the eleven phantoms, and the shape of the second
    entity the old floor opened for one human on `34-c3-enter-dwell-leave`."""
    seq = _sequence(tmp_path)
    enter = [{"type": "person.enter", "t": 1.0, "key": "anon:p1", "at": 1.0,
              "identity": None, "pid": "p1"}]
    #: B.3: `person.enter` is keyed `tr:<track>` now, because entry happens at
    #: 0.571 s and the mint at 3.142 s (results 113 B.3's measured table).
    enter_rung = [{"type": "person.enter", "t": 1.0, "key": "tr:t1", "at": 1.0,
                   "identity": None, "pid": None}]

    ok = _timeline(1.0)
    assert next(c for c in assert_rules(_FakeObserver(ok, enter), [], sequence=seq)
                if c.name.startswith("R2")).status == "pass"

    # The ledger never minted p1: the row appeared on a timer.
    unminted = [{**r, "minted": []} for r in _timeline(1.0)]
    assert next(c for c in assert_rules(_FakeObserver(unminted, enter), [],
                                        sequence=seq)
                if c.name.startswith("R2")).status == "fail"

    # TASK 113 B.3 INVERTED THIS CASE. A `tr:<track_id>` row with a null pid was
    # "the same fault wearing the old key" until the mint guard landed; it is now
    # the DESIGNED RUNG every person enters on, because admission is the
    # tracker's evidence and only the PID waits for the mint. The assertion is
    # not deleted, it is moved: see the three cases below, which keep every
    # shape R2 was built to catch.
    rung = [{**r, "minted": [],
             "roster": [{**r["roster"][0], "key": "tr:t1", "pid": None}]}
            for r in _timeline(1.0)]
    assert next(c for c in assert_rules(_FakeObserver(rung, enter_rung), [],
                                        sequence=seq)
                if c.name.startswith("R2")).status == "pass"

    # THE MUST-FAIL, and the reason "accept `tr:`" is not the fix: a row that is
    # PID-LESS AND NOT ON THE RUNG is still an admission with no evidence of any
    # kind, and R2 still refuses it. This is the shape a relaxation to "accept
    # anything pid-less" would have made green for ever.
    pidless = [{**r, "roster": [{**r["roster"][0], "key": "anon:p1", "pid": None}]}
               for r in _timeline(1.0)]
    assert next(c for c in assert_rules(_FakeObserver(pidless, enter), [],
                                        sequence=seq)
                if c.name.startswith("R2")).status == "fail"

    # And the structural guard: `people.entity_key` returns `tr:<track_id>` ONLY
    # when `track.pid` is falsy, so a `tr:` key carrying a pid means the key and
    # the pid came apart in the writer. Today's writer cannot produce it, and
    # that is exactly why it is worth asserting -- it is the shape B.3's own
    # provisional-token bug would have taken had the key followed the pid.
    forked = [{**r, "roster": [{**r["roster"][0], "key": "tr:t1", "pid": "p1"}]}
              for r in _timeline(1.0)]
    assert next(c for c in assert_rules(_FakeObserver(forked, enter), [],
                                        sequence=seq)
                if c.name.startswith("R2")).status == "fail"

    # THE WHOLE LADDER, which is what the two golden sequences actually do and
    # what R2 failed on gx10-1 at tick 8, t=1.126: `tr:` with no pid, then a
    # rekey to `anon:<pid>` on the tick the ledger mints it, the `tr:` key
    # vanishing in the same tick. One person, one row, two keys, no birth.
    assert next(c for c in assert_rules(_FakeObserver(_ladder(), enter_rung), [],
                                        sequence=seq)
                if c.name.startswith("R2")).status == "pass"

    # And an enter later than the mint window could not have come from it.
    late = [{**enter[0], "t": 6.0, "at": 6.0}]
    assert next(c for c in assert_rules(_FakeObserver(_timeline(1.0), late), [],
                                        sequence=seq)
                if c.name.startswith("R2")).status == "fail"


def test_r5_does_not_call_a_migrated_rung_key_a_person_who_was_never_forgotten(
    tmp_path,
):
    """**THE SECOND INSTRUMENT B.3 MOVED, found by gx10-1 on the real
    recordings once R2 stopped masking it.**

    `34-c3-enter-dwell-leave` failed R5 with
    `absent longer than 42.0 s and never forgotten: [('tr:83ec56', 122.126)]`
    while R4 passed with one dwell wake for pid `139e06`. Those are the SAME
    PERSON: `tr:83ec56` is the rung they entered on and `anon:139e06` is the key
    they were rekeyed to when the ledger minted them.

    R5 asks "did every key that stopped being sighted emit a `person.leave`?".
    Under B.3 a rung key stops being sighted for a reason that is not absence --
    it is MIGRATED, and the entity goes on living under the new key. A key that
    vanished by rekey was never a person who failed to be forgotten.

    **The distinction is kept, not deleted.** A `tr:` key that simply stops
    being sighted with nothing taking its place is still a person who should
    have been forgotten, and B.3 made that case COMMON rather than rare -- a
    face that never moves never mints, so it lives and dies on the rung. That
    is the second half of this test and the reason "ignore `tr:` keys" is the
    wrong fix.
    """
    seq = _sequence(tmp_path)
    floor = PERSON_TTL_S + PERSON_LEAVE_HOLD_S

    #: Long enough that the rung key's silence passes the 42 s floor by a
    #: margin, which is the whole precondition R5 needs to accuse anyone.
    migrated = _ladder(mint_at=8, n=400)
    end_t = migrated[-1]["t"]
    rung_last_seen = migrated[7]["t"]
    assert end_t - rung_last_seen > floor + 2.0, "the fixture must clear R5's floor"

    r5 = next(c for c in assert_rules(_FakeObserver(migrated, []), [], sequence=seq)
              if c.name.startswith("R5"))
    assert r5.status != "fail", (
        "a rung key that was REKEYED is not a person who was never forgotten: "
        + r5.detail)

    #: And the case that must still accuse: the rung key stops being sighted and
    #: NOTHING takes its place -- an empty roster, no migration, no leave.
    orphaned = [dict(r) for r in _ladder(mint_at=8, n=400)]
    for row in orphaned[8:]:
        row["roster"] = []
        row["n_present"] = 0
        row["unknowns"] = 0
    r5 = next(c for c in assert_rules(_FakeObserver(orphaned, []), [], sequence=seq)
              if c.name.startswith("R5"))
    assert r5.status == "fail", (
        "a rung key that vanished with nothing taking its place IS the forget "
        "fault, and B.3 made it the common case: " + r5.detail)
    assert "tr:t1" in r5.detail


def test_r3_fails_a_published_n_present_the_roster_does_not_support(tmp_path):
    seq = _sequence(tmp_path)
    rows = _timeline(1.0)
    rows[7]["n_present"] = 3                      # published 3, roster holds 1
    r3 = next(c for c in assert_rules(_FakeObserver(rows, []), [], sequence=seq)
              if c.name.startswith("R3 "))
    assert r3.status == "fail"


def test_r3_fails_a_roster_row_whose_in_view_flag_and_age_disagree(tmp_path):
    """TASK 35 PART B.3's second clause. The count, the flag and the age are
    one occupancy pass at one instant; a row that publishes an age inside the
    4.0 s grace and a flag saying otherwise is the pass having come apart,
    which is exactly the fault at tick 157 of `34-c3-enter-dwell-leave` seen
    from the roster's side."""
    seq = _sequence(tmp_path)
    rows = _timeline(1.0)
    rows[7]["roster"] = [{**rows[7]["roster"][0], "last_seen_age_s": 0.5,
                          "in_view": False}]
    r3 = next(c for c in assert_rules(_FakeObserver(rows, []), [], sequence=seq)
              if c.name.startswith("R3 "))
    assert r3.status == "fail" and "in_view" in r3.detail


def test_r3b_says_it_cannot_assert_without_a_label_and_checks_one_when_given(tmp_path):
    seq = _sequence(tmp_path)
    rows = _timeline(1.0)
    none = next(c for c in assert_rules(_FakeObserver(rows, []), [], sequence=seq)
                if c.name.startswith("R3b"))
    assert none.status == "cannot-assert"         # never silently "pass"

    want_one = {"spans": [{"from_s": 0, "to_s": 4, "n_present": 1}]}
    good = next(c for c in assert_rules(_FakeObserver(rows, []), [], sequence=seq,
                                        expect=want_one) if c.name.startswith("R3b"))
    assert good.status == "pass"
    want_none = {"spans": [{"from_s": 0, "to_s": 4, "n_present": 0}]}
    bad = next(c for c in assert_rules(_FakeObserver(rows, []), [], sequence=seq,
                                       expect=want_none) if c.name.startswith("R3b"))
    assert bad.status == "fail"


def test_r4_is_one_wake_per_pid_at_twenty_seconds_and_nothing_delivered(tmp_path):
    seq = _sequence(tmp_path)
    rows = _timeline(1.0, n=200)                  # 25 s of dwell
    one = [{"kind": "unknown:p1:dwell", "pid": "p1", "dwell_s": 20.4,
            "delivered": False}]
    assert next(c for c in assert_rules(_FakeObserver(rows, []), one, sequence=seq)
                if c.name.startswith("R4")).status == "pass"

    twice = one + [{**one[0], "dwell_s": 40.8}]
    assert next(c for c in assert_rules(_FakeObserver(rows, []), twice, sequence=seq)
                if c.name.startswith("R4")).status == "fail"

    early = [{**one[0], "dwell_s": 9.0}]
    assert next(c for c in assert_rules(_FakeObserver(rows, []), early, sequence=seq)
                if c.name.startswith("R4")).status == "fail"

    spoke = [{**one[0], "delivered": True}]       # nothing may speak
    assert next(c for c in assert_rules(_FakeObserver(rows, []), spoke, sequence=seq)
                if c.name.startswith("R4")).status == "fail"


def test_r4_and_r5_say_not_exercised_rather_than_passing_on_nothing(tmp_path):
    """A short clip must not report the dwell wake and the forget as PASSED."""
    seq = _sequence(tmp_path)
    checks = assert_rules(_FakeObserver(_timeline(1.0, n=40), []), [], sequence=seq)
    assert next(c for c in checks if c.name.startswith("R4")).status == "not-exercised"
    assert next(c for c in checks if c.name.startswith("R5")).status == "not-exercised"


def test_r5_fails_a_person_who_was_absent_long_enough_and_was_never_forgotten(tmp_path):
    """The fourteen-hour fault's shape, and the viewpoint clause caveat 4 removes."""
    seq = _sequence(tmp_path)
    rows = _timeline(1.0, n=8)
    # Sixty more seconds of ticks in which nobody is seen, and the entity stays.
    for i in range(8, 500):
        t = round(i * 0.125, 3)
        rows.append({**rows[-1], "i": i, "t": t,
                     "roster": [{**rows[7]["roster"][0], "last_seen_age_s": t - 0.875}]})
    r5 = next(c for c in assert_rules(_FakeObserver(rows, []), [], sequence=seq)
              if c.name.startswith("R5"))
    assert r5.status == "fail"
    assert "never forgotten" in r5.detail


def test_the_rules_that_need_a_gallery_or_a_viewpoint_are_reported_not_dropped(tmp_path):
    seq = _sequence(tmp_path)
    checks = assert_rules(_FakeObserver(_timeline(1.0), []), [], sequence=seq)
    cannot = {c.name: c.detail for c in checks if c.status == "cannot-assert"}
    assert any("arrival:<name>" in n for n in cannot)
    assert any("two viewpoints" in n for n in cannot)
    assert all(("GALLERY" in d or "VIEWPOINT" in d or "OBJECT" in d
                or "LABELLED" in d or "ground truth" in d) for d in cannot.values())
    # And every check names the rules-file row it came from.
    assert all(c.rule for c in checks)


def test_the_meta_records_the_path_and_the_hashes_the_results_need(tmp_path):
    seq = _record(tmp_path, [_result(FRESH, t=0.0, seq=1, payload=JPEG, status=200)])
    meta = json.loads((seq.dir / "meta.json").read_text())
    assert len(meta["manifest_sha256"]) == 64
    assert meta["task"] == "31 C.3"
    assert "bench-archive" in meta["privacy"]
    assert meta["bytes"] == len(JPEG)
