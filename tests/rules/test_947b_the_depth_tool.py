"""BRIEF 947b, the migration: `tools/catch_up_947b_depth.py` on a synthesized
store. Occasions are rebuilt from the ledger's verdict rows (not the rows'
truncated evidence), grouped into exchanges at each exchange's own time; the
dry run writes nothing and names the deepest and the shallowest; the apply
is refused while the brain is active and unless `--expect` matches, and
then flips the readers with nothing deleted."""

from __future__ import annotations

import datetime as dt
import importlib.util
import sys
import time
from pathlib import Path

import pytest
from brain.mind_loop.loop import MindConfig
from brain.store import Store

from mind import taste

ROOT = Path(__file__).resolve().parents[2]
SESSION = MindConfig().session_id
NOW = time.time()
DAY = 86400.0


def tool():
    path = ROOT / "tools/catch_up_947b_depth.py"
    spec = importlib.util.spec_from_file_location("catch_up_947b_depth", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def turn(store, role: str, text: str, *, at: float) -> int:
    turn_id = store.append("turns", {"session_id": SESSION, "role": role, "text": text},
                           writer="test")
    store._conn.execute("UPDATE turns SET ts = ? WHERE id = ?",
                        (dt.datetime.fromtimestamp(at, dt.UTC).isoformat(), turn_id))
    store._conn.commit()
    return turn_id


def verdict(store, turn_id: int, target: str, polarity: int = 1, *, concept: bool = True,
            minted: bool = True) -> None:
    from mind.common import append_ledger

    append_ledger(store, "taste", {
        "event": "verdict_shadow", "id": turn_id, "target": target, "polarity": polarity,
        "minted": minted, "concept": concept, "ts": NOW}, writer="mind.taste")


def seeded(tmp_path) -> tuple[Path, dict]:
    db = tmp_path / "depth947b.db"
    starts = {}
    with Store.open(db) as store:
        state = taste.empty_state()
        #: the row's own evidence is TRUNCATED (one ref) while the ledger holds five
        state["targets"] = {
            "concept::jazz": {"label": "jazz", "charge": 0.7, "conf": 0.9, "src": "distill",
                              "receipts": [{"moment_id": 2, "felt": 0.7}]},
            "rain": {"label": "rain", "charge": -0.7, "conf": 0.9, "src": "verdict",
                     "evidence": [2]},
            "tea": {"label": "tea", "charge": 0.35, "conf": 0.7, "src": "opinion"}}
        taste.save(store, state)
        for n in range(5):
            at = NOW - (40 - 7 * n) * DAY
            first = turn(store, "user", "jazz?", at=at)
            starts[first] = at
            #: BRIEF 970: each exchange's lines its own words (the same line in
            #: a later exchange is a repeat, not a return)
            own = " ".join(f"w{n}x{i}" for i in range(8))
            for k in range(3):                     # three lines in one exchange
                verdict(store, turn(store, "assistant", f"I like jazz {own}",
                                    at=at + 10 + k), "jazz")
        at = NOW - 3 * DAY
        first = turn(store, "user", "rain?", at=at)
        verdict(store, turn(store, "assistant", "rain is grim", at=at + 5), "rain", -1,
                concept=False)
        verdict(store, turn(store, "assistant", "never minted", at=at + 6), "fog",
                minted=False)
    return db, starts


def test_the_rebuild_reads_the_ledger_one_occasion_per_exchange_at_its_own_time(tmp_path):
    mod = tool()
    db, starts = seeded(tmp_path)
    with Store.open_read_only(db) as store:
        got = mod.dry_run(store, session_id=SESSION, now=NOW)
        time_of, exchange_of = mod.turn_reader(store, SESSION)
        rebuilt = mod.rebuild(taste.load(store)["targets"], mod.verdict_rows(store),
                              time_of=time_of, exchange_of=exchange_of)
    jazz = rebuilt["occasions"]["concept::jazz"]
    assert len(jazz) == 5                         # 15 lines, five exchanges
    assert sorted(o["at"] for o in jazz) == pytest.approx(sorted(starts.values()), abs=1.0)
    assert rebuilt["totals"]["occasions"] == 6
    assert "tea" not in rebuilt["occasions"]     # a promoted copy takes none
    deep = {h["label"]: h for h in got["deepest"]}
    assert deep["jazz"]["occasions"] == 5 and deep["jazz"]["K"] > 0
    assert deep["rain"]["sign"] == -1
    assert got["totals"]["occasions"] == 6
    assert len(got["deepest"]) <= mod.SHOWN and len(got["shallowest"]) <= mod.SHOWN


def test_the_dry_run_writes_nothing(tmp_path):
    mod = tool()
    db, _ = seeded(tmp_path)
    before = db.read_bytes()
    with Store.open_read_only(db) as store:
        mod.dry_run(store, session_id=SESSION, now=NOW)
    assert db.read_bytes() == before


@pytest.mark.parametrize("expect,word", [(6, "active"), (5, "inactive"), (None, "inactive")])
def test_the_apply_is_refused_and_writes_nothing(tmp_path, expect, word):
    mod = tool()
    db, _ = seeded(tmp_path)
    before = db.read_bytes()
    with pytest.raises(SystemExit, match="refused"):
        mod.apply(str(db), session_id=SESSION, expect=expect, now=NOW,
                  active=lambda: word)
    assert db.read_bytes() == before


def test_the_apply_flips_the_readers_and_deletes_nothing(tmp_path):
    mod = tool()
    db, _ = seeded(tmp_path)
    with Store.open_read_only(db) as store:
        keys = set(taste.load(store)["targets"])
    got = mod.apply(str(db), session_id=SESSION, expect=6, now=NOW,
                    active=lambda: "inactive")
    assert got["totals"]["occasions"] == 6
    with Store.open_read_only(db) as store:
        state = taste.load(store)
        standing = taste.load_standing(store)
        events = [r["json"].get("event") for r in store.query(
            "ledger", where={"source": "taste"}, limit=1000)]
    assert taste.depth_on(state) and taste.depth_on(standing)
    assert set(state["targets"]) == keys
    assert all(taste.has_depth(r) for r in state["targets"].values())
    assert state["targets"]["concept::jazz"]["charge"] == 0.7     # old fields kept
    assert "jazz" in state["line"] and state["concept_line"] == ""
    assert mod.APPLIED_EVENT in events
    with pytest.raises(SystemExit, match="already"):
        mod.apply(str(db), session_id=SESSION, expect=6, now=NOW, active=lambda: "inactive")
