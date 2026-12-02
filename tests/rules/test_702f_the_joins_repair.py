"""BRIEF 702f: `tools/object_joins_repair_702f.py` on a real temporary Store.

The live row after 702e's first hour (read 2026-12-01 23:52Z) held 36 judged
joins since 22:04:48Z, 6 near-text ones (4 of them moved on by a later
join), the fixed aliases overridden three ways and 86 verdicts under the old
question. This seeds a row of that shape by its own fields -- one record
chain, the three fixed overrides, a judged join from before `--since`, a
near-text join in the chain and one outside it -- and checks the dry run
writes nothing, `--apply` refuses while perception's unit is active and when
the counts moved, and the apply retracts the judged and chained joins, keeps
the rest, restores and checks the fixed aliases, hands each spelling's
namings back, keeps the old verdicts as rows, writes one ledger row and
deletes nothing.
"""

from __future__ import annotations

import importlib.util
import json
import pathlib

import pytest
from brain.store import Store

from perception import vocabulary as voc

ROOT = pathlib.Path(__file__).resolve().parents[2]
VOCAB = "perception.objects.vocabulary"


def _tool():
    path = ROOT / "tools" / "object_joins_repair_702f.py"
    spec = importlib.util.spec_from_file_location("object_joins_repair_702f", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _rec(name, **kw):
    base = voc.NameRecord(name=name).as_row()
    base.update(kw)
    return base


def _join(alias, keep, rule, at, *, moved=(), alias_tier=None, keep_tier="standing"):
    return {"alias": alias, "keep": keep, "rule": rule, "at": at, "state": "applied",
            "before": {"keep_tier": keep_tier, "alias_tier": alias_tier,
                       "alias_left_at": None}, "moved": list(moved), "cos": 0.9}


def _seed(store) -> None:
    joins = [
        _join("speaker cone", "speaker", "judged", "2026-12-01T21:30:00Z"),
        _join("window blinds", "blinds", "near_text", "2026-12-01T22:05:05Z"),
        _join("vinyl records", "vinyl record", "near_text", "2026-12-01T22:05:05Z"),
        _join("vinyl record", "record player", "judged", "2026-12-01T22:05:10Z",
              moved=["vinyl records"], alias_tier="standing"),
        _join("monitor", "monitor arm", "judged", "2026-12-01T22:05:12Z",
              alias_tier="standing", keep_tier=None),
        _join("water bottle", "thermos", "judged", "2026-12-01T22:05:12Z",
              alias_tier="standing", keep_tier=None),
        _join("mechanical keyboard", "keyboard", "judged", "2026-12-01T22:05:13Z"),
        _join("record player", "records", "judged", "2026-12-01T22:06:02Z",
              moved=["vinyl record", "vinyl records"], alias_tier="standing",
              keep_tier=None),
        _join("screen", "computer monitor", "judged", "2026-12-01T22:06:02Z",
              alias_tier="standing", keep_tier=None),
        _join("records", "record collection", "judged", "2026-12-01T22:06:06Z",
              moved=["record player", "vinyl record", "vinyl records"],
              alias_tier="standing", keep_tier=None),
    ]
    aliases = {"laptop": "screen", "monitor": "monitor arm", "water bottle": "thermos",
               "screen": "computer monitor", "speaker cone": "speaker",
               "window blinds": "blinds", "vinyl records": "record collection",
               "vinyl record": "record collection", "record player": "record collection",
               "records": "record collection", "mechanical keyboard": "keyboard"}
    book = [
        _rec("record collection", tier="standing", source="look", named=10,
             aliases=["records", "record player", "vinyl record", "vinyl records"],
             named_across={"records": 2, "vinyl record": 4}),
        _rec("records", tier=None, source="look", named=1),
        _rec("record player", tier=None, source="seed", named=3),
        _rec("vinyl record", tier=None, source="seed", named=5),
        _rec("keyboard", tier="standing", source="seed", named=7,
             aliases=["mechanical keyboard"], named_across={"mechanical keyboard": 2}),
        _rec("monitor arm", tier="standing", source="look", aliases=["monitor"]),
        _rec("monitor", tier=None, source="seed"),
        _rec("screen", tier=None, source="seed"),
        _rec("computer monitor", tier="standing", source="look", aliases=["screen"]),
        _rec("blinds", tier="standing", source="seed", aliases=["window blinds"]),
        _rec("speaker", tier="standing", source="seed", aliases=["speaker cone"]),
    ]
    judgements = {
        voc.pair_key("record collection", "record player"): {
            "pair": ["record collection", "record player"], "verdict": "different",
            "general": None, "cos": 0.8544, "reply": "DIFFERENT", "by": "tier_b",
            "at": "2026-12-01T22:05:18Z"},
        voc.pair_key("monitor", "monitor arm"): {
            "pair": ["monitor", "monitor arm"], "verdict": "same", "general": "monitor arm",
            "cos": 0.8537, "reply": "FIRST", "by": "tier_b", "at": "2026-12-01T22:05:10Z"},
        voc.pair_key("lamp", "lamp arm"): {
            "pair": ["lamp", "lamp arm"], "verdict": "different", "general": None,
            "by": "unjoin", "at": "2026-12-01T22:30:00Z"},
    }
    store.set("state", VOCAB, {"json": {
        "at": "x", "aliases": aliases, "joins": joins, "judgements": judgements,
        "book": book, "tiers": {}, "size": 5}}, writer="test")


@pytest.fixture()
def db(tmp_path):
    path = tmp_path / "hexapod.db"
    with Store.open(path) as store:
        _seed(store)
    return path


def _row(path, key=VOCAB):
    with Store.open_read_only(path) as store:
        got = store.get("state", key)
        return got["json"] if got else None


def _ledger(path):
    with Store.open_read_only(path) as store:
        return store.query("ledger", {"source": "perception"}, "id asc", 50) or []


def test_the_dry_run_names_every_join_and_writes_nothing(db, capsys):
    mod = _tool()
    before = _row(db)
    assert mod.main(["--db", str(db)], active=lambda: True) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["dry_run"] is True
    # 7 judged since 22:04:48Z; 1 near-text moved on by a later join; 3 fixed.
    assert out["counts"] == [7, 1, 3]
    assert out["near_text_kept"] == [["window blinds", "blinds"]]
    assert out["fixed_restored"] == {"monitor": "screen", "water bottle": "bottle",
                                     "screen": None}
    assert {r[0] for r in out["retracted"]} == {
        "vinyl record", "monitor", "water bottle", "mechanical keyboard", "record player",
        "screen", "records", "vinyl records"}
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
        mod.main(["--db", str(db), "--apply", "--expect", "36,4,3"], active=lambda: False)
    assert _row(db) == before and _ledger(db) == []


def test_apply_retracts_restores_the_fixed_and_deletes_nothing(db, capsys):
    mod = _tool()
    with Store.open_read_only(db) as store:
        n_state = len(store.query("state", {}, None, 1000) or [])
    assert mod.main(["--db", str(db), "--apply", "--expect", "7,1,3"],
                    active=lambda: False) == 0
    capsys.readouterr()
    row = _row(db)
    assert row["aliases"] == {**voc.FIXED_ALIASES, "window blinds": "blinds",
                              "speaker cone": "speaker"}
    joins = {j["alias"]: j for j in row["joins"]}
    assert joins["window blinds"]["state"] == "applied"
    assert joins["speaker cone"]["state"] == "applied"        # before --since
    for alias in ("vinyl record", "record player", "records", "vinyl records",
                  "monitor", "water bottle", "screen", "mechanical keyboard"):
        assert joins[alias]["state"] == "retracted", alias
        assert joins[alias]["retracted_by"] == "702f"
    book = {r["name"]: r for r in row["book"]}
    # Each spelling's namings back on its own record; the kept name keeps its own.
    assert book["record collection"]["named"] == 4
    assert book["records"]["named"] == 3 and book["vinyl record"]["named"] == 9
    assert book["keyboard"]["named"] == 5 and book["mechanical keyboard"]["named"] == 2
    assert book["record collection"]["aliases"] == []
    assert book["vinyl record"]["tier"] == "standing"
    # Old verdicts kept as rows, not read; an unjoin's stays read.
    assert set(row["judgements"]) == {voc.pair_key("lamp", "lamp arm")}
    assert {v["rule"] for v in row["judgements_pre_702f"].values()} == {"pre_702f"}
    assert len(row["judgements_pre_702f"]) == 2
    (ledger,) = _ledger(db)
    body = ledger["json"] if isinstance(ledger["json"], dict) else json.loads(ledger["json"])
    assert body["event"] == "objects.joins_repair" and body["brief"] == "702f"
    assert ["records", "record collection", "judged", "standing"] in body["retracted"]
    assert body["fixed_restored"]["monitor"] == "screen"
    with Store.open_read_only(db) as store:
        assert len(store.query("state", {}, None, 1000) or []) == n_state
    # The book the stage restores from it: every name its own, the fixed fixed.
    again = voc.TierBook(["screen", "monitor", "record player"])
    again.restore(row)
    assert again.resolve("record player") == "record player"
    assert again.resolve("monitor") == "screen" and "screen" not in again.aliases
    # A second run finds nothing.
    assert mod.main(["--db", str(db), "--apply"], active=lambda: False) == 0
    assert len(_ledger(db)) == 1
