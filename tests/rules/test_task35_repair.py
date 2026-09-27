"""Task 35 Part C.2: the one-time repair, on a store built to look like the box.

THE REPAIR IS THE ONE THING IN THIS SLICE THAT CANNOT BE UNDONE BY A RESTART,
so it is the one thing that has to be tested before it is run. It is run by
the orchestrator against `~/.local/share/hexapod/hexapod.db`, after an archive;
this file runs it against a store built here, whose shape is copied from the
live one as it stood on 2026-09-13 at 10:40Z (the SHAPE is copied; every stamp
in the fixture is now-relative, for the reason written above `LIVE_AGO_S`):

    SELECT count(*) FROM entities WHERE kind='person';                      455
    SELECT count(*) FROM entities WHERE kind='person' AND key LIKE 'anon:%'; 390
    SELECT count(DISTINCT person_key), count(*) FROM face_prototypes;     17 107
    SELECT key,label,face_person_id FROM entities WHERE label <> '';
        id:Ryan|Ryan|450ed9
    SELECT json_extract(json,'$.pid'), count(*) FROM ledger
     WHERE json_extract(json,'$.event')='person.identity_resolved' GROUP BY 1;
        450ed9|31   7e02e9|9   bc079e|1   d7c99f|1

WHAT IS PINNED.

  1. The gate: `--apply` without an archive, or with an archive whose sha256
     does not match, writes NOTHING. This is the rule ("the archive copy
     precedes every write to the table") as an assertion and not as a habit.
  2. The merge: a pid that resolved to Ryan is folded into `450ed9` at the
     absorb bar, and a pid that never resolved to anybody is not.
  3. No prototype of Ryan's is DELETED: every `face_prototypes` row of every
     pid that resolved to him is still in the table afterwards. The rows of
     the banks that never resolved are gone -- that is the point.
  4. The `entities` rows are all still there. Nothing in this system deletes
     one, and the repair does not start.
  5. It stays repaired: the perception loader that runs at the next restart
     rebuilds exactly ONE bank for Ryan, and the gallery names him from one
     row. That is the whole "nothing keeps a merge merged" defect, closed.
"""

from __future__ import annotations

import importlib.util
import json
import pathlib
import sqlite3

import numpy as np
import pytest
from brain.store import Store
from perception.gallery import load_gallery
from perception.persons import ABSORB_MIN_COS, TTL_S, AnonLedger
from perception.persons_store import LedgerStore, vector_bytes

REPO = pathlib.Path(__file__).resolve().parents[2]
REPAIR_PATH = REPO / "bench" / "35" / "gx10-1" / "repair_one_bank.py"

DIM = 512


def _load_repair():
    """Import the repair by path: `bench/` is raw material, not a package."""
    spec = importlib.util.spec_from_file_location("task35_repair", REPAIR_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


repair = _load_repair()


def axis(i: int) -> np.ndarray:
    v = np.zeros(DIM, dtype=np.float32)
    v[i] = 1.0
    return v


def at_cos(base: np.ndarray, target: float, *, other: int = 400) -> np.ndarray:
    """A unit vector at `target` cosine from `base`, along axis `other`.

    EVERY FIXTURE VECTOR HERE USES A DIFFERENT `other`, and that is not
    decoration: two vectors built on the SAME perpendicular lie in one plane,
    so the cosine between them is the cosine of the difference of their angles
    and a "cos 0.45" crop ends up 0.69 from a "cos 0.94" one -- over the
    absorb bar, for a reason that is an artefact of the fixture and not of the
    rule. On different perpendiculars the arithmetic is `a . c`: a candidate at
    `c` from Ryan scores `c` (times his own 0.999) against every slot of his
    bank, which is what the bar is supposed to be measuring.
    """
    perp = axis(other)
    perp = perp - float(np.dot(perp, base)) * base
    perp /= float(np.linalg.norm(perp))
    v = target * base + float(np.sqrt(max(0.0, 1.0 - target * target))) * perp
    return (v / float(np.linalg.norm(v))).astype(np.float32)


RYAN = axis(0)


#: EVERY STAMP IN THIS FILE IS NOW MINUS A STATED INTERVAL, never a literal.
#:
#: The fixture used to hard-code `2026-09-13T06:30:00.000Z` on every prototype,
#: and `persons_store`'s 14-day drop is ENFORCED AT THE READ (`persons_store.py:
#: 54-63`: `load` asks for `face_prototypes` with `last_seen >= now - TTL_S`, and
#: nobody reaps the rows). So at 2026-09-27T06:30:00Z -- fourteen days to the
#: second after that stamp -- every bank in the fixture crossed the cutoff at
#: once, `retired_banks_skipped` fell from 2 to 0, `ledger.persons` went from six
#: pids to none, and two tests went red on both boxes with NOTHING ON DISK
#: CHANGED. Only the clock moved.
#:
#: That is task 105 B.7's rule in the mirror -- there a test built its day from
#: `date.today()` against rows stamped in UTC and failed for seven hours a day;
#: here the rows were fixed and the clock walked into them. Either way a gate
#: that fails on the calendar trains the push past it. The intervals below are
#: read against `TTL_S` itself, imported rather than retyped, so a change to the
#: TTL moves the fixture with it.
LIVE_AGO_S = 86_400.0
#: Comfortably outside the window, and stated as the TTL plus a day rather than
#: as 15 days, so it cannot drift inside if the TTL shrinks.
EXPIRED_AGO_S = TTL_S + 86_400.0


def _ago(seconds: float) -> str:
    """An ISO stamp `seconds` before now, to the store's own precision."""
    import datetime as _dt

    when = _dt.datetime.now(_dt.UTC) - _dt.timedelta(seconds=seconds)
    return when.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _slot(store, key: str, index: int, vector, *, bucket="0,0,0",
          seen: str | None = None) -> None:
    seen = _ago(LIVE_AGO_S) if seen is None else seen
    store.set("face_prototypes", f"{key}#{index}", {
        "person_key": key, "prototype_index": index,
        "embedding": vector_bytes(vector), "bucket": bucket,
        "quality": 100.0 + index, "first_seen": seen, "last_seen": seen,
    }, writer="test")


def _one_bank(tmp_path, pid: str, ago_s: float) -> pathlib.Path:
    """One person, one bank, every prototype stamped `ago_s` seconds ago."""
    db = tmp_path / f"{pid}.db"
    with Store.open(db) as store:
        store.set("entities", f"anon:{pid}",
                  {"kind": "person", "face_person_id": pid}, writer="test")
        for i in range(3):
            _slot(store, f"anon:{pid}", i, axis(30 + i), bucket=f"0,0,{i}",
                  seen=_ago(ago_s))
    return db


def test_a_bank_inside_the_ttl_is_reconstructed_and_one_outside_it_is_not(tmp_path):
    """**THE TTL AS BEHAVIOUR, WHICH IS WHAT THE FIXTURE ABOVE USED TO ASSERT BY
    ACCIDENT.** The drop is enforced at the read, so `load` reconstructs a bank
    last seen inside the window and silently does not reconstruct one outside it,
    counting the latter in `record["expired"]`.

    Nothing asserted that counter before. The old fixture's every prototype
    carried ONE hard-coded stamp, so it could not tell a working cutoff from a
    missing one -- and then the clock walked past that stamp and took all six
    banks at once. Both sides are driven here, a day inside the window and a day
    outside it, because a fixture where everything is inside the TTL proves only
    that the query returns rows.
    """
    live = AnonLedger()
    record = LedgerStore(Store.open(_one_bank(tmp_path, "aaaaaa", LIVE_AGO_S))
                         ).load(live, now=1000.0)
    assert sorted(live.persons) == ["aaaaaa"]
    assert record["expired"] == 0

    gone = AnonLedger()
    record = LedgerStore(Store.open(_one_bank(tmp_path, "bbbbbb", EXPIRED_AGO_S))
                         ).load(gone, now=1000.0)
    assert gone.persons == {}, "a bank past the TTL was reconstructed"
    #: ...AND THE RECORD SAYS SO. This read 0 until task 112 C.12: the drop is
    #: the QUERY's cutoff, and only the in-memory refusals were counted.
    assert record["expired"] == 1
    assert record["expired_by_cutoff"] == 1
    assert record["expired_in_memory"] == 0
    assert "expired_capped" not in record


def test_the_record_tells_no_banks_dropped_from_all_of_them(tmp_path):
    """**FLIPPED FROM A PINNING TEST TO THE FIX (task 112 C.12).**

    It used to assert the gap: `record["expired"]` counted only the banks
    `_person_from` refuses in memory (`persons_store.py:558`), while the TTL's
    real drop is one level earlier in the query's `last_seen >= cutoff`, so an
    expired bank's rows never arrived and nothing incremented. The loader
    reported `expired: 0` whether nothing was dropped or EVERYTHING was -- which
    is exactly why 2026-09-27's failure stayed invisible until two unrelated
    assertions broke: six banks vanished and the record said nothing had expired.

    `expired` is now both mechanisms, with each half beside it. The two cases a
    reader needs to tell apart are driven here in one test, because a test that
    only showed the non-zero could pass on a counter that is always non-zero.
    """
    nothing = AnonLedger()
    live = LedgerStore(Store.open(_one_bank(tmp_path, "eeeeee", LIVE_AGO_S)))
    record = live.load(nothing, now=1000.0)
    assert sorted(nothing.persons) == ["eeeeee"]
    assert record["expired"] == 0, "nothing was dropped: that is a real 0"

    ledger = AnonLedger()
    record = LedgerStore(Store.open(_one_bank(tmp_path, "dddddd", EXPIRED_AGO_S))
                         ).load(ledger, now=1000.0)
    assert ledger.persons == {}, "the bank was dropped"
    assert record["expired"] == 1, "...and the record no longer says nothing was"
    assert record["persons"] == 0
    assert record["cutoff"]


def test_the_expired_count_is_banks_and_not_rows(tmp_path):
    """The field means BANKS and `face_prototypes` holds up to `K_PROTOTYPES`
    rows per person, so a row count would read high by the size of each bank.
    `_one_bank` writes three prototypes, and three banks past the cutoff must
    read 3 and not 9."""
    db = tmp_path / "many.db"
    with Store.open(db) as store:
        for pid in ("f0f0f0", "f1f1f1", "f2f2f2"):
            store.set("entities", f"anon:{pid}",
                      {"kind": "person", "face_person_id": pid}, writer="test")
            for i in range(3):
                _slot(store, f"anon:{pid}", i, axis(40 + i), bucket=f"0,0,{i}",
                      seen=_ago(EXPIRED_AGO_S))

    ledger = AnonLedger()
    record = LedgerStore(Store.open(db)).load(ledger, now=1000.0)
    assert ledger.persons == {}
    assert record["expired"] == 3, "nine rows, three banks"
    assert record["expired_by_cutoff"] == 3


def test_a_capped_expired_scan_says_so_instead_of_reporting_a_total(tmp_path, monkeypatch):
    """Nobody reaps these rows (migration 0011: four store methods, no `delete`,
    and `acl.py` refuses a fifth), so the expired side grows for the life of the
    store. Past the cap the count is a FLOOR and the record says which -- a cap
    reported as a population is the fault this file's own history is full of.
    Driven by lowering the cap rather than by writing 12,001 rows: the cap is the
    thing under test, not the number."""
    from perception import persons_store as ps

    monkeypatch.setattr(ps, "EXPIRED_SCAN", 2)
    db = tmp_path / "capped.db"
    with Store.open(db) as store:
        for pid in ("aaa111", "bbb222", "ccc333"):
            store.set("entities", f"anon:{pid}",
                      {"kind": "person", "face_person_id": pid}, writer="test")
            for i in range(3):
                _slot(store, f"anon:{pid}", i, axis(50 + i), bucket=f"0,0,{i}",
                      seen=_ago(EXPIRED_AGO_S))

    record = ps.LedgerStore(Store.open(db)).load(AnonLedger(), now=1000.0)
    assert record["expired_capped"] == 2
    assert record["expired_by_cutoff"] <= 2, "the scan's count, not the table's"


def test_a_read_failure_on_the_expired_side_is_a_zero_and_not_a_raise(tmp_path):
    """The count is a number on a report and must never be the reason a restart
    does not restore a face. A store whose `query` raises for
    `face_prototypes` still loads the live banks."""
    db = _one_bank(tmp_path, "aaaaaa", LIVE_AGO_S)
    store = Store.open(db)
    real_query = store.query
    calls: list[str] = []

    def angry(table, where=None, **kw):
        calls.append(table)
        if table == "face_prototypes" and (where or {}).get("last_seen", {}).get("<"):
            raise sqlite3.OperationalError("no")
        return real_query(table, where=where, **kw)

    store.query = angry  # type: ignore[method-assign]
    ledger = AnonLedger()
    record = LedgerStore(store).load(ledger, now=1000.0)
    assert sorted(ledger.persons) == ["aaaaaa"], "the live bank still loaded"
    assert record["expired_by_cutoff"] == 0
    assert "expired_capped" not in record

def test_the_cutoff_the_loader_reports_is_the_ttl_behind_now(tmp_path):
    """`record["cutoff"]` is the bound the scan used, and it is the one field
    that would have named this fault while it was happening: a fixture stamped
    before the cutoff and a cutoff nobody printed look identical from the test's
    side."""
    import datetime as _dt

    ledger = AnonLedger()
    record = LedgerStore(Store.open(_one_bank(tmp_path, "cccccc", LIVE_AGO_S))
                         ).load(ledger, now=1000.0)
    cutoff = _dt.datetime.fromisoformat(record["cutoff"].replace("Z", "+00:00"))
    age = (_dt.datetime.now(_dt.UTC) - cutoff).total_seconds()
    assert abs(age - TTL_S) < 60, f"the cutoff is {age} s back, not TTL_S {TTL_S}"


@pytest.fixture
def box(tmp_path) -> pathlib.Path:
    """A store shaped like gx10-1's: one named human, four of his pids, and a
    wall full of phantoms."""
    db = tmp_path / "hexapod.db"
    with Store.open(db) as store:
        store.set("entities", "id:Ryan", {
            "kind": "person", "label": "Ryan", "face_person_id": "450ed9",
            "enrolled_by": "conversation",
            "last_seen": _ago(LIVE_AGO_S)}, writer="test")
        store.set("entities", "anon:450ed9", {
            "kind": "person", "face_person_id": "450ed9",
            "merged_into": "id:Ryan"}, writer="test")

        # Ryan's canonical bank: four slots, four buckets, all within a
        # whisker of one direction (his face) on four different axes.
        for i in range(4):
            _slot(store, "anon:450ed9", i, at_cos(RYAN, 0.999, other=401 + i),
                  bucket=f"0,0,{i}")

        # The re-mint. Two of its four clear the absorb bar against his bank,
        # two do not -- which is the live shape (4 of 12 on the box).
        store.set("entities", "anon:7e02e9",
                  {"kind": "person", "face_person_id": "7e02e9"}, writer="test")
        for i, cos in enumerate((0.95, 0.80, 0.50, 0.45)):
            _slot(store, "anon:7e02e9", i, at_cos(RYAN, cos, other=411 + i),
                  bucket=f"1,0,{i}")

        # A pid that resolved to him ONCE, whose prototypes are all under the
        # bar: the ghost-match. Retired, nothing absorbed.
        store.set("entities", "anon:bc079e",
                  {"kind": "person", "face_person_id": "bc079e"}, writer="test")
        for i in range(2):
            _slot(store, "anon:bc079e", i, at_cos(RYAN, 0.40 + 0.02 * i,
                                                  other=421 + i),
                  bucket=f"2,0,{i}")

        # Three phantoms that never resolved to anybody.
        for n, pid in enumerate(("cda8c2", "831a8e", "20658d")):
            store.set("entities", f"anon:{pid}",
                      {"kind": "person", "face_person_id": pid}, writer="test")
            for i in range(3):
                _slot(store, f"anon:{pid}", i, axis(10 + n * 5 + i),
                      bucket=f"0,1,{i}")

        for pid, times in (("450ed9", 3), ("7e02e9", 2), ("bc079e", 1)):
            for _ in range(times):
                store.append("ledger", {
                    "source": "perception",
                    # `Store` owns the encoding of a json column
                    # (`_JSON_COLUMNS`), so the dict goes in as a dict; a
                    # pre-dumped string would be double-encoded and
                    # `json_extract` would find nothing -- which is the exact
                    # shape of the "pcm_bytes" class of fault this slice is
                    # already carrying two of.
                    "json": {"event": "person.identity_resolved",
                             "key": "id:Ryan", "identity": "Ryan",
                             "pid": pid, "was_key": f"anon:{pid}"},
                }, writer="test")
    return db


def _table(db: pathlib.Path) -> dict[str, int]:
    conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        banks = dict(conn.execute(
            "SELECT person_key, count(*) FROM face_prototypes GROUP BY 1").fetchall())
        rows = conn.execute("SELECT count(*) FROM entities").fetchone()[0]
    finally:
        conn.close()
    return {"banks": banks, "entity_rows": rows}


# =====================================================================
# 1. THE GATE
# =====================================================================


def test_apply_without_an_archive_writes_nothing(box):
    """"The archive copy precedes every write to the table" (task 35's rules),
    enforced in the script and not left to whoever runs it."""
    before = _table(box)
    with pytest.raises(SystemExit) as exc:
        repair.main(["--db", str(box), "--apply"])
    assert "archive" in str(exc.value)
    assert _table(box) == before


def test_apply_with_a_wrong_sha256_writes_nothing(box, tmp_path):
    """The sha is RE-COMPUTED, never trusted: a recorded hash that does not
    match the file is the one case where an archive is worse than none."""
    before = _table(box)
    arc = tmp_path / "arc.db"
    record = repair.archive(box, arc)
    assert record["sha256"] == repair.sha256(arc)
    assert _table(box) == before, "taking the archive wrote to the source"

    with pytest.raises(SystemExit) as exc:
        repair.main(["--db", str(box), "--apply", "--archive", str(arc),
                     "--sha256", "0" * 64])
    assert "sha256" in str(exc.value)
    assert _table(box) == before


def test_the_archive_refuses_to_overwrite_one_that_exists(box, tmp_path):
    arc = tmp_path / "arc.db"
    repair.archive(box, arc)
    with pytest.raises(SystemExit):
        repair.archive(box, arc)


def test_a_dry_run_writes_nothing_and_says_what_it_would_do(box):
    before = _table(box)
    conn = sqlite3.connect(f"file:{box}?mode=ro", uri=True)
    try:
        plan = repair.plan(conn)
    finally:
        conn.close()
    assert _table(box) == before

    merged = {m["pid"]: m for m in plan["merges"]}
    assert set(merged) == {"7e02e9", "bc079e"}
    assert merged["7e02e9"]["into"] == "450ed9"
    assert merged["7e02e9"]["absorbed"] == 2 and merged["7e02e9"]["refused"] == 2
    assert merged["bc079e"]["absorbed"] == 0, (
        f"a prototype under cos {ABSORB_MIN_COS} was learned into Ryan's bank")
    assert {p["pid"] for p in plan["phantom_banks"]} == {"cda8c2", "831a8e", "20658d"}
    assert plan["phantom_prototypes"] == 9


# =====================================================================
# 2. WHAT IT DOES
# =====================================================================


@pytest.fixture
def repaired(box, tmp_path) -> pathlib.Path:
    arc = tmp_path / "arc.db"
    record = repair.archive(box, arc)
    repair.main(["--db", str(box), "--apply", "--archive", str(arc),
                 "--sha256", record["sha256"],
                 "--report", str(tmp_path / "report.json")])
    return box


def test_no_prototype_of_ryans_is_deleted_from_the_table(repaired):
    """Task 35's standing rule, checked at the only level it can be checked
    at: every row of every pid that resolved to Ryan is still there.

    What the merge changes is which twelve the LEDGER loads, not which rows
    the table holds -- and the slots that are displaced from `anon:450ed9` by
    the absorb rule are written out in full, base64, in the report, so they are
    recoverable without the archive.
    """
    banks = _table(repaired)["banks"]
    assert banks["anon:7e02e9"] == 4, "a prototype of Ryan's was deleted"
    assert banks["anon:bc079e"] == 2, "a prototype of Ryan's was deleted"
    # His canonical key holds the merged bank: his own four, plus the two of
    # the re-mint's four that cleared the absorb bar. The two that did not,
    # and both of `bc079e`'s, are still in the table under their own keys --
    # unread by the loader (they are retired) and unlost.
    assert banks["anon:450ed9"] == 6


def test_the_phantom_banks_lose_their_prototypes_and_keep_their_rows(box, repaired):
    banks = _table(repaired)["banks"]
    for pid in ("cda8c2", "831a8e", "20658d"):
        assert f"anon:{pid}" not in banks, f"{pid} still has a matching surface"
    # The rows themselves are all still there -- nothing in this system
    # deletes an `entities` row, and the 390 anonymous rows are left to the
    # existing 14-day rule.
    assert _table(repaired)["entity_rows"] == 7
    with Store.open(repaired) as store:
        row = store.get("entities", "anon:cda8c2")
        assert row["retired_reason"] == repair.PHANTOM_REASON
        assert not row.get("merged_into"), (
            "a phantom has no survivor to forward to; merged_into must stay null")
        merged = store.get("entities", "anon:7e02e9")
        assert merged["merged_into"] == "id:Ryan"
        assert merged["retired_reason"] == "merged_into_id:Ryan"
        assert merged["face_person_id"] == "7e02e9", (
            "the pid is left in place so the row still finds its way home")


def test_the_report_carries_the_surviving_twelve_and_the_displaced(box, tmp_path):
    arc = tmp_path / "arc.db"
    record = repair.archive(box, arc)
    out = tmp_path / "report.json"
    repair.main(["--db", str(box), "--apply", "--archive", str(arc),
                 "--sha256", record["sha256"], "--report", str(out)])
    report = json.loads(out.read_text(encoding="utf-8"))

    survivors = report["surviving_banks"]["450ed9"]
    assert len(survivors) == 6, [s["was"] for s in survivors]
    assert sum(1 for s in survivors if s["was"] == "absorbed") == 2
    # Nothing was displaced here -- Ryan's bank had room -- and the key must
    # still be present and empty rather than absent, so a reader can tell
    # "none" from "not computed".
    assert report["displaced"]["450ed9"] == []
    assert report["displaced_vectors"]["450ed9"] == []
    assert report["archive"]["sha256"] == record["sha256"]
    assert report["applied"] is True
    assert report["applied_result"]["prototypes_deleted"] == 9


def test_a_displaced_prototype_is_written_out_in_full(tmp_path):
    """A FULL bank absorbing into a FULL bank cannot keep twenty-four, so the
    absorb rule replaces by bucket and evicts the most redundant -- and some of
    the twelve that were there are not among the twelve that remain. On gx10-1
    that is three of Ryan's. They are written out base64 so the report alone,
    not only the archive, can put them back."""
    db = tmp_path / "full.db"
    with Store.open(db) as store:
        store.set("entities", "id:Ryan", {"kind": "person", "label": "Ryan",
                                          "face_person_id": "450ed9"}, writer="t")
        for i in range(12):
            _slot(store, "anon:450ed9", i, at_cos(RYAN, 0.999, other=401 + i),
                  bucket=f"0,0,{i}")
        store.set("entities", "anon:7e02e9",
                  {"kind": "person", "face_person_id": "7e02e9"}, writer="t")
        _slot(store, "anon:7e02e9", 0, at_cos(RYAN, 0.99, other=450),
              bucket="9,9,9")
        store.append("ledger", {"source": "perception", "json": {
            "event": "person.identity_resolved", "identity": "Ryan",
            "pid": "7e02e9"}}, writer="t")

    arc = tmp_path / "arc.db"
    record = repair.archive(db, arc)
    out = tmp_path / "r.json"
    repair.main(["--db", str(db), "--apply", "--archive", str(arc),
                 "--sha256", record["sha256"], "--report", str(out)])
    report = json.loads(out.read_text(encoding="utf-8"))
    displaced = report["displaced_vectors"]["450ed9"]
    assert len(displaced) == 1, report["displaced"]
    assert len(displaced[0]["embedding_b64"]) > 2000
    # And it is still in the table under the key it was displaced from? No --
    # that slot was rewritten. This is exactly why the vector is in the report.
    assert _table(db)["banks"]["anon:450ed9"] == 12


# =====================================================================
# 3. AND IT STAYS REPAIRED
# =====================================================================


def test_the_next_restart_loads_one_bank_for_ryan_and_names_him_from_one_row(
        box, repaired):
    """THE WHOLE DEFECT, CLOSED. Before the repair the perception loader builds
    a live `Person` for every bank in the table -- four of them Ryan's -- and
    the gallery names him from a row whose `face_person_id` points at one of
    them. Afterwards there is one.
    """
    # Before, for contrast, measured on the archive's own shape: the fixture
    # had four banks and three of them were Ryan's.
    with Store.open(repaired) as store:
        ledger = AnonLedger()
        record = LedgerStore(store).load(ledger, now=1000.0)
        assert sorted(ledger.persons) == ["450ed9"], (
            f"the restart rebuilt {sorted(ledger.persons)}: the merge came undone")
        assert record["retired_banks_skipped"] == 2
        assert set(record["retired_pids"]) == {"7e02e9", "bc079e", "cda8c2",
                                               "831a8e", "20658d"}

        gallery = load_gallery(lambda table, **kw: store.query(table, **kw))
        assert gallery.keys() == ["id:Ryan"], "the room view names Ryan twice"
        assert gallery.pid_for("Ryan") == "450ed9"
        assert len(gallery._people["id:Ryan"]) == 6    # noqa: SLF001


def test_the_unrepaired_store_is_the_defect_this_measures_against(box):
    """The same two assertions against the store BEFORE the repair, so the
    test above is known to be measuring something. Without this, a repair that
    did nothing at all would pass."""
    with Store.open(box) as store:
        ledger = AnonLedger()
        LedgerStore(store).load(ledger, now=1000.0)
        assert sorted(ledger.persons) == ["20658d", "450ed9", "7e02e9",
                                          "831a8e", "bc079e", "cda8c2"], (
            "the fixture does not reproduce the defect")
