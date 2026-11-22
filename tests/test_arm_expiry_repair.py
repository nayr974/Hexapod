"""TASK 190: `tools/arm_expiry_repair.py` is driven against a store it armed.

Task 178 stamps `expires_at` on every NEW loom and reverie arm; the arms
already in the store carry none and hold both caps until
`DURABLE_ABANDON_S`. This file drives the one-shot repair that gives them
one, and the thing it has to prove is as much what the repair does NOT touch
as what it does.

**THE FIXTURE IS BUILT BY CALLING `arm_curiosity`, NEVER BY HAND-WRITING A
ROW.** A reader's fixture that invents the row shape passes for the shape it
invented. Every arm here is armed the pre-178 way -- `expires_in_s=None`,
which is exactly what loom and reverie passed before 178 and what
`preoccupation` still may -- so the rows under test have the spelling the
live store's rows have.

**AND THE EXPIRY IS REACHED BY THE PRODUCTION PATH.** An arm is armed at a
`now` that is genuinely older than its TTL, and `live_arms` is asked at the
suite's `NOW`; nothing here solves the boundary out of the formula and then
asserts against the formula, which would land on whichever side the
comparison happens to fall.
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import pathlib
import sqlite3
import sys
from zoneinfo import ZoneInfo

import pytest
from brain.store import Store

from mind import loom, preoccupation, residents, reverie

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tools"))
import arm_expiry_repair as repair  # noqa: E402

TZ = ZoneInfo("America/Vancouver")
NOW = _dt.datetime(2026, 10, 15, 12, 0, tzinfo=TZ).timestamp()
DAY = 86400.0
#: The arms each faculty held when 190 ran: loom's and reverie's old caps
#: (BRIEF 590 removed `ARM_CAP` from both; the fixture keeps the shape).
LOOM_ARMS = 4
REVERIE_ARMS = 3


def arm(store, faculty: str, arm_id: str, *, at: float) -> str:
    """The PRE-178 call: no `expires_in_s`, so the row carries no `expires_at`."""
    return residents.arm_curiosity(
        store, now=at, faculty=faculty, kind=faculty, arm_id=arm_id, question=f"q-{arm_id}",
        watch_terms=["kettle"], refractory_s=600.0,
    )


@pytest.fixture()
def seeded(tmp_path):
    """Three faculties' arms, all armed the pre-178 way, all genuinely old.

    `old` is older than loom's five days and reverie's two, so after the
    repair every one of them is already past its expiry at `NOW` -- the state
    the live store's seven held arms are in.
    """
    db = tmp_path / "hexapod.db"
    old = NOW - 6 * DAY
    with Store.open(db) as store:
        for i in range(LOOM_ARMS):
            arm(store, "loom", f"loom-{i}", at=old)
        for i in range(REVERIE_ARMS):
            arm(store, "reverie", f"reverie-{i}", at=old)
        for i in range(3):
            arm(store, "preoccupation", f"preoccupation-{i}", at=old)
    return db


def payload(db: pathlib.Path, key: str) -> dict:
    with Store.open(db) as store:
        return store.get("state", key)["json"]


def digest(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(db, *extra, copy_dir):
    return repair.main(["--db", str(db), "--copy-dir", str(copy_dir), *extra])


# ------------------------------------------------- the population repaired


def test_the_fixture_is_the_pre_178_shape(seeded):
    """The premise, asserted rather than assumed: no arm carries an expiry."""
    with Store.open(seeded) as store:
        for pfx, cap in (("loom-", LOOM_ARMS), ("reverie-", REVERIE_ARMS)):
            live = residents.live_arms(store, pfx, NOW)
            assert len(live) == cap, f"{pfx} starts at its cap"
            assert all("expires_at" not in r for _k, r in live), "pre-178: no shelf life"
        assert len(residents.live_arms(store, "preoccupation-", NOW)) == 3


def test_loom_and_reverie_gain_their_expiry_and_free_the_cap(seeded, tmp_path):
    assert run(seeded, "--apply", copy_dir=tmp_path / "copy") == 0
    for faculty, spec, cap in (("loom", loom.LOOM, LOOM_ARMS),
                               ("reverie", reverie.REVERIE, REVERIE_ARMS)):
        for i in range(cap):
            row = payload(seeded, f"curiosity.{spec.prefix}{i}")
            assert "expires_at" in row, f"{faculty} arm {i} has no expiry after the repair"
            #: the value 178 WOULD have written, from the same `now`
            #: `arm_curiosity` stamped `last_touched_ts` with.
            assert residents.epoch(row["expires_at"]) == pytest.approx(
                row["last_touched_ts"] + spec.arm_ttl_s, abs=0.001)
        with Store.open(seeded) as store:
            assert residents.live_arms(store, spec.prefix, NOW) == [], (
                f"{faculty} still holds its cap after the repair")
            assert len(residents.expired_arms(store, spec.prefix, NOW)) == cap


def test_preoccupation_is_not_touched(seeded, tmp_path):
    """The default-admit trap. `preoccupation` has no `Spec` and so no
    `arm_ttl_s` to read; "every arm lacking `expires_at`" would sweep its
    rows in, and a faculty that chose no shelf life must keep it."""
    before = {i: payload(seeded, f"curiosity.preoccupation-{i}") for i in range(3)}
    assert run(seeded, "--apply", copy_dir=tmp_path / "copy") == 0
    for i in range(3):
        after = payload(seeded, f"curiosity.preoccupation-{i}")
        assert "expires_at" not in after, "the repair gave preoccupation a shelf life"
        assert after == before[i]
    with Store.open(seeded) as store:
        assert len(residents.live_arms(store, "preoccupation-", NOW)) == 3


def test_the_population_comes_from_the_specs_not_a_literal(seeded):
    """`specs()` reads `arm_ttl_s` off the faculty's own `Spec`, so a TTL
    changed in `loom.py` moves the repair with it and a faculty with no
    `Spec` is absent rather than defaulted in."""
    got = {name: ttl for name, _pfx, ttl in repair.specs()}
    assert got == {"loom": loom.LOOM.arm_ttl_s, "reverie": reverie.REVERIE.arm_ttl_s}
    assert "preoccupation" not in got
    assert preoccupation.ARM_TTL_S == 172800.0, "preoccupation has a TTL but no Spec to read"


# --------------------------------------------------------- reverse-apply


def test_the_dry_run_writes_nothing(seeded, tmp_path):
    """Reverse-apply is the DRY RUN, and the assertion is the store's BYTES,
    not the exit code: an exit of 0 is what a script that did nothing and a
    script that did the wrong thing both return."""
    before, size = digest(seeded), seeded.stat().st_size
    copy_dir = tmp_path / "copy"
    assert run(seeded, copy_dir=copy_dir) == 0
    assert digest(seeded) == before and seeded.stat().st_size == size
    assert not copy_dir.exists(), "a dry run must not even take a copy"
    with Store.open(seeded) as store:
        assert len(residents.live_arms(store, "loom-", NOW)) == LOOM_ARMS


def test_the_apply_takes_a_vacuum_copy_first(seeded, tmp_path):
    copy_dir = tmp_path / "copy"
    before = digest(seeded)
    assert run(seeded, "--apply", copy_dir=copy_dir) == 0
    copies = list(copy_dir.glob("hexapod-pre190-*.db"))
    assert len(copies) == 1, copies
    assert digest(copies[0]) != before, "VACUUM INTO rewrites the page layout"
    with Store.open(copies[0]) as store:
        assert len(residents.live_arms(store, "loom-", NOW)) == LOOM_ARMS, (
            "the copy must hold the UNREPAIRED store")


def test_a_second_apply_is_a_no_op(seeded, tmp_path):
    assert run(seeded, "--apply", copy_dir=tmp_path / "c1") == 0
    after = digest(seeded)
    assert run(seeded, "--apply", copy_dir=tmp_path / "c2") == 0
    assert digest(seeded) == after, "the repaired rows no longer match the predicate"


# ------------------------------------------------------------ the refusals


def test_a_row_with_no_last_touched_ts_stops_the_write(seeded, tmp_path):
    """There is no basis for that row's expiry, so the script stops rather
    than invent one. Driven RED: without this the plan would silently repair
    the other three and leave the fourth held forever."""
    with Store.open(seeded) as store:
        row = store.get("state", "curiosity.loom-0")["json"]
        row.pop("last_touched_ts")
        store.set("state", "curiosity.loom-0", {"json": row}, writer="test")
    before = digest(seeded)
    assert run(seeded, "--apply", copy_dir=tmp_path / "copy") == 2
    assert digest(seeded) == before, "the stop must leave the store untouched"


def test_a_json_null_last_touched_ts_stops_the_write(seeded, tmp_path):
    """A JSON `null` is not an ABSENT key, and SQLite tells them apart only if
    you ask the right question.

    `json_type(json, '$.last_touched_ts')` returns the *string* `'null'` for a
    JSON null, which is not SQL NULL, so an `IS NOT NULL` guard ADMITS the row.
    `json_extract` then yields NULL, `NULL + ttl` is NULL, and
    `json_set(json, '$.expires_at', NULL)` writes a JSON null -- on which
    `residents.epoch(None)` returns None and `live_arms` reads the arm as
    NEVER EXPIRING, holding the cap forever while the script reports it
    repaired. So this row must STOP the run exactly as the absent key does.
    """
    with Store.open(seeded) as store:
        row = store.get("state", "curiosity.loom-0")["json"]
        row["last_touched_ts"] = None
        store.set("state", "curiosity.loom-0", {"json": row}, writer="test")
    with sqlite3.connect(f"file:{seeded}?mode=ro", uri=True) as ro:
        assert ro.execute(
            "SELECT json_type(json, '$.last_touched_ts') FROM state WHERE key = ?",
            ["curiosity.loom-0"],
        ).fetchone()[0] == "null", "the fixture must plant a JSON null, not drop the key"
    before = digest(seeded)
    assert run(seeded, "--apply", copy_dir=tmp_path / "copy") == 2
    assert digest(seeded) == before, "the stop must leave the store untouched"


def test_the_plan_assertion_can_fail(seeded, tmp_path):
    """The live-count-equals-the-plan stop, driven by a planted difference:
    a plan one row larger than the store must roll back and write nothing."""
    with sqlite3.connect(f"file:{seeded}?mode=ro", uri=True) as ro:
        planned = repair.plan(ro, False)
    for r in planned:
        r["n"] += 1
    before = digest(seeded)
    rw = sqlite3.connect(str(seeded))
    try:
        assert repair.apply(rw, planned, False) == 2
    finally:
        rw.close()
    assert digest(seeded) == before


def test_the_query_plan_seeks_the_key_index(seeded):
    """`--plan-only`, with its own control: the `LIKE` form must degrade to a
    SCAN, so the assertion is capable of failing."""
    assert repair.main(["--db", str(seeded), "--plan-only"]) == 0
    with sqlite3.connect(f"file:{seeded}?mode=ro", uri=True) as ro:
        where, params = repair.predicate("curiosity.loom-", False)
        good = "\n".join(
            r[3] for r in ro.execute(
                f"EXPLAIN QUERY PLAN SELECT COUNT(*) FROM state WHERE {where}", params))
        ctrl = "\n".join(
            r[3] for r in ro.execute(
                "EXPLAIN QUERY PLAN SELECT COUNT(*) FROM state WHERE key LIKE ?",
                ["curiosity.loom-%"]))
    assert "key>? AND key<?" in good and "SEARCH" in good
    assert "TEMP B-TREE" not in good and "SCAN" not in good
    assert "SCAN" in ctrl, "the control must degrade, or the assertion above means nothing"


def test_the_key_range_is_the_whole_prefix_and_no_more():
    lo, hi = repair.key_range("curiosity.loom-")
    assert (lo, hi) == ("curiosity.loom-", "curiosity.loom.")
    assert lo <= "curiosity.loom-" + "￿" * 4 < hi
    assert not lo <= "curiosity.loomx" < hi
    assert not lo <= "curiosity.reverie-1" < hi


# ------------------------------------------- the plan the brief asked for


def test_updated_at_is_the_wrong_basis_and_last_touched_ts_is_the_right_one(seeded, tmp_path):
    """TASK 190 CONTRADICTS ITS OWN BRIEF, and this is the measurement.

    The brief says `expires_at = updated_at + spec.arm_ttl_s`.
    `decay_curiosities` rewrites every OPEN curiosity every 300 s and
    `Store.set` stamps `updated_at` on every write, so an arm's `updated_at`
    is always minutes old however long ago it was armed: on gx10-1
    2026-10-15 all seven held arms read the same `updated_at`, to the
    millisecond. That basis would have stamped expiries five and two days in
    the FUTURE and freed none of them. `last_touched_ts` is written by
    `arm_curiosity` and by no decay path, which this drives.
    """
    with Store.open(seeded) as store:
        residents.decay_curiosities(store, NOW)
        row = store.get("state", "curiosity.loom-0")
    touched = row["json"]["last_touched_ts"]
    assert touched == pytest.approx(NOW - 6 * DAY), "decay must not move last_touched_ts"
    bumped = residents.epoch(row["updated_at"])
    assert bumped - touched > 5 * DAY, "decay DOES move updated_at"
    assert bumped + loom.LOOM.arm_ttl_s > NOW, (
        "the brief's basis would put the expiry in the future and free nothing")
    assert run(seeded, "--apply", copy_dir=tmp_path / "copy") == 0
    with Store.open(seeded) as store:
        assert residents.live_arms(store, "loom-", NOW) == []
