"""BRIEF 702e: `tools/object_joins_repair_702e.py` on a real temporary Store.

The live row (12-01) held 16 applied joins beside the 3 fixed aliases and 17
pending pairs; this seeds a row of that shape by its own fields, and checks
the dry run writes nothing, `--apply` refuses while perception's unit is
active and when the counts moved, and the apply retracts, discards, moves the
named counts, writes one ledger row and deletes nothing.
"""

from __future__ import annotations

import importlib.util
import json
import pathlib

import pytest
from brain.store import Store

from perception import vocabulary as voc

ROOT = pathlib.Path(__file__).resolve().parents[2]


def _tool():
    path = ROOT / "tools" / "object_joins_repair_702e.py"
    spec = importlib.util.spec_from_file_location("object_joins_repair_702e", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _rec(name, **kw):
    base = voc.NameRecord(name=name).as_row()
    base.update(kw)
    return base


WALL = 1_800_000_000.0


def _seed(store, *, standing_row: bool = False) -> None:
    book = [
        _rec("model rocket", tier="standing", source="seed", named=40, last_named=WALL,
             confirmations=3066, aliases=["microphone arm", "toy airplane"]),
        _rec("microphone arm", tier=None, source="look", named=3, last_named=WALL - 900,
             left_at=WALL - 600),
        _rec("toy airplane", tier=None, source="seed", left_at=WALL - 500),
        _rec("shelf", tier="standing", source="seed", named=2, aliases=["shelve"]),
        _rec("lamp", tier="standing", source="seed"),
    ]
    store.set("state", "perception.objects.vocabulary", {"json": {
        "at": "x", "aliases": {**voc.FIXED_ALIASES, "microphone arm": "model rocket",
                               "toy airplane": "model rocket", "shelve": "shelf",
                               "speaker cone": "speaker"},
        "pending_joins": [["lamp", "desk lamp"], ["shelf", "bookshelf"]],
        "book": book, "tiers": {}}}, writer="test")
    if standing_row:
        store.set("state", "mind.objects.standing", {"json": {
            "names": ["lamp"], "joins": [["lamp", "desk lamp"]]}}, writer="test")


@pytest.fixture()
def db(tmp_path):
    path = tmp_path / "hexapod.db"
    with Store.open(path) as store:
        _seed(store)
    return path


def _row(path, key="perception.objects.vocabulary"):
    with Store.open_read_only(path) as store:
        got = store.get("state", key)
        return got["json"] if got else None


def _ledger(path):
    with Store.open_read_only(path) as store:
        return store.query("ledger", {"source": "perception"}, "id asc", 50) or []


def test_the_fixed_aliases_are_the_vocabulary_s():
    assert _tool().FIXED_ALIASES == voc.FIXED_ALIASES


def test_the_dry_run_names_every_pair_and_writes_nothing(db, capsys):
    mod = _tool()
    before = _row(db)
    assert mod.main(["--db", str(db)], active=lambda: True) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["dry_run"] is True
    assert (out["joins_to_retract"], out["pending_to_discard"]) == (4, 2)
    tiers = {r["alias"]: r["tier_after"] for r in out["retract"]}
    assert tiers == {"microphone arm": None, "toy airplane": "standing",
                     "shelve": None, "speaker cone": None}
    assert _row(db) == before and _ledger(db) == []


def test_apply_refuses_while_the_stage_runs(db):
    mod = _tool()
    before = _row(db)
    assert mod.main(["--db", str(db), "--apply"], active=lambda: True) == 2
    assert _row(db) == before and _ledger(db) == []


def test_apply_refuses_when_the_count_is_not_the_dry_run_s(db):
    mod = _tool()
    before = _row(db)
    with pytest.raises(SystemExit):
        mod.main(["--db", str(db), "--apply", "--expect", "16,17"], active=lambda: False)
    assert _row(db) == before and _ledger(db) == []


def test_the_stage_check_reads_the_unit():
    mod = _tool()

    class _Out:
        def __init__(self, s):
            self.stdout = s

    seen = []

    def run(argv, **kw):
        seen.append(argv)
        return _Out("active\n")

    assert mod.stage_active(run) is True
    assert seen == [["systemctl", "--user", "is-active", "perception"]]
    assert mod.stage_active(lambda *a, **k: _Out("inactive\n")) is False
    assert mod.stage_active(lambda *a, **k: (_ for _ in ()).throw(OSError())) is True


def test_apply_retracts_discards_moves_named_and_deletes_nothing(db, capsys):
    mod = _tool()
    with Store.open_read_only(db) as store:
        n_state = len(store.query("state", {}, None, 1000) or [])
    assert mod.main(["--db", str(db), "--apply", "--expect", "4,2"],
                    active=lambda: False) == 0
    capsys.readouterr()
    row = _row(db)
    assert row["aliases"] == voc.FIXED_ALIASES
    assert row["pending_joins"] == []
    book = {r["name"]: r for r in row["book"]}
    assert book["model rocket"]["aliases"] == []
    assert book["model rocket"]["named"] == 0 and book["model rocket"]["last_named"] is None
    moved = book["model rocket"]["named_across_joins"]
    assert moved["named"] == 40 and moved["aliases"] == ["microphone arm", "toy airplane"]
    assert book["model rocket"]["confirmations"] == 3066 and \
        book["model rocket"]["tier"] == "standing"
    assert book["toy airplane"]["tier"] == "standing"
    assert book["microphone arm"]["tier"] is None and book["microphone arm"]["left_at"] is None
    assert book["microphone arm"]["named"] == 3
    assert {j["alias"] for j in row["joins"]} == {"microphone arm", "toy airplane",
                                                 "shelve", "speaker cone"}
    assert all(j["state"] == "retracted" and j["rule"] == "pre_702e_flip"
               for j in row["joins"])
    (ledger,) = _ledger(db)
    body = ledger["json"] if isinstance(ledger["json"], dict) else json.loads(ledger["json"])
    assert body["event"] == "objects.joins_repair"
    assert ["microphone arm", "model rocket", None] in body["retracted"]
    assert body["discarded_pending"] == [["lamp", "desk lamp"], ["shelf", "bookshelf"]]
    with Store.open_read_only(db) as store:
        assert len(store.query("state", {}, None, 1000) or []) == n_state
        assert store.get("state", "mind.objects.standing") is None     # not created
    # The book the stage restores from it: both names their own.
    book2 = voc.TierBook(["model rocket", "toy airplane", "shelf", "lamp"])
    book2.restore(row)
    assert book2.resolve("microphone arm") == "microphone arm"
    assert {"model rocket", "toy airplane"} <= set(book2.listed())
    assert book2.unjoin("microphone arm") is False          # a retracted record
    book2.propose(["microphone arm"])
    assert "microphone arm" in book2.candidates()
    # A second run finds nothing.
    assert mod.main(["--db", str(db), "--apply"], active=lambda: False) == 0
    assert len(_ledger(db)) == 1


def test_the_standing_row_s_joins_are_emptied_only_if_it_exists(tmp_path, capsys):
    mod = _tool()
    path = tmp_path / "h.db"
    with Store.open(path) as store:
        _seed(store, standing_row=True)
    assert mod.main(["--db", str(path), "--apply"], active=lambda: False) == 0
    standing = _row(path, "mind.objects.standing")
    assert standing["joins"] == [] and standing["joins_was"] == [["lamp", "desk lamp"]]
    assert standing["names"] == ["lamp"]
