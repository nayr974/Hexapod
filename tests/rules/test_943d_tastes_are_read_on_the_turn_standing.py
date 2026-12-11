"""BRIEF 943 (d) (decision 393, the rows split as 941 split the pages): the
turn reads `mind.taste` by its small STANDING row (`mind.standing.taste`: the
two precomputed lines and the targets not retired, each with only the fields
the turn-side readers use), written by the row's one writer (`taste.save`)
whenever the row lands. The whole row stays the record (every retired target
and its history), read off the turn; 930's retire and the cull work on it.

The arms on a real store in `tmp_path`: the turn-side readers' bytes decoded
do not grow with 10,000 retired targets; a retired taste is absent from the
turn's read; the off-turn readers still see it; the catch-up writes it.
"""

from __future__ import annotations

import importlib.util
import json
import pathlib

import pytest
from brain.context import blocks, self_block
from brain.mind_loop import activities, route_effects
from brain.mind_loop.appraise import Appraisal
from brain.store import Store

from mind import taste, taste_origin
from tests.rules.live_state import no_live_state_dir  # noqa: F401

ROOT = pathlib.Path(__file__).resolve().parents[2]
HISTORY = 10_000
STANDING = "mind.standing.taste"
NOW = 1_800_000_000.0
CONCEPT = "being talked to"


def _target(label: str, charge: float, **more) -> dict:
    return {"label": label, "kind": "artist", "charge": charge, "conf": 0.9,
            "evidence": [101, 102], "receipts": [{"moment_id": 7, "ts": NOW}],
            "sources": {"verdict": 2}, "gloss": f"the {label} thing", **more}


def _state(extra: dict | None = None) -> dict:
    state = taste.empty_state()
    state["targets"] = {
        "steve reich": _target("Steve Reich", 0.8),
        "the kettle song": _target("The Kettle Song", 0.7,
                                   retired={"at": "x", "origin": "caught", "why": "his"}),
        taste.CONCEPT_PREFIX + CONCEPT: _target(CONCEPT, 0.6, kind="concept"),
        **(extra or {})}
    state["updated_at"] = NOW
    return taste.refresh_lines(state)


def _retired_history() -> dict:
    mark = {"at": "2026-12-01T00:00:00Z", "origin": "caught", "why": "his, not its own"}
    return {f"old taste {i}": _target(f"Old Taste {i}", 0.5, retired=mark)
            for i in range(HISTORY)}


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod-943d-taste.db") as handle:
        yield handle


class Counting:
    """The store, counting the JSON bytes its `get` and `query` hand back."""

    def __init__(self, store) -> None:
        self.store = store
        self.bytes = 0

    def get(self, table, key):
        got = self.store.get(table, key)
        self.bytes += len(json.dumps((got or {}).get("json"))) if got else 0
        return got

    def query(self, table, where=None, order=None, limit=None):
        got = self.store.query(table, where, order, limit)
        self.bytes += sum(len(json.dumps(r.get("json"))) for r in got)
        return got

    def __getattr__(self, name):
        return getattr(self.store, name)


def _turn_reads(store) -> tuple[Counting, tuple]:
    """The self block's row, relief's `What you like`, music's taste match and
    the gate's taste gain."""
    spy = Counting(store)
    row = (spy.get("state", self_block.TASTE_KEY) or {}).get("json") or {}
    appraisal = Appraisal(salience=1, drive="", suggest="", instantiates_id=CONCEPT,
                          instantiates_conf=0.95)
    got = (row.get("line"), row.get("concept_line"), activities._relief_tastes(spy)
           if hasattr(activities, "_relief_tastes") else taste.taste_line(
               (spy.get("state", taste.STATE) or {}).get("json") or {}),
           activities._taste_match(spy, {"steve reich", "the kettle song"}),
           route_effects.taste_signal(spy, appraisal, (CONCEPT,)))
    return spy, got


def test_a_turn_side_read_does_not_grow_with_retired_tastes(store) -> None:
    """RED before 943 (d): the self block, relief, music's match and the gate's
    gain each read the whole row, every retired target decoded on the turn."""
    taste.save(store, _state())
    before, got_before = _turn_reads(store)
    taste.save(store, _state(_retired_history()))
    after, got_after = _turn_reads(store)
    assert got_after == got_before
    assert got_before[3] == "Steve Reich" and got_before[4] > 0
    assert after.bytes <= before.bytes + 64, (
        f"the turn decoded {after.bytes - before.bytes} more bytes as the retired grew")
    whole = len(json.dumps(store.get("state", taste.STATE)["json"]))
    assert after.bytes * 50 < whole, "the turn's read is not small beside the whole row"


def test_a_retired_taste_is_absent_from_the_turn(store) -> None:
    taste.save(store, _state())
    assert self_block.TASTE_KEY == getattr(taste, "STANDING_STATE", None) == STANDING
    assert (STANDING, "Taste") in blocks.SELF_LINES
    assert not any(key == taste.STATE for key, _ in blocks.SELF_LINES)
    row = (store.get("state", STANDING) or {}).get("json")
    assert row is not None, "no standing row beside the taste row"
    assert "the kettle song" not in row["targets"]
    assert set(row["targets"]) == {"steve reich", taste.CONCEPT_PREFIX + CONCEPT}
    assert set(row["targets"]["steve reich"]) <= {"label", "charge", "conf"}
    # 930's retire on the whole row takes a taste off the turn as it lands.
    reich = next(i for i in taste_origin.held(store) if i["key"] == "steve reich")
    taste_origin.retire(store, [{**reich, "result": {"origin": "caught", "why": "his"}}],
                        now=NOW + 60)
    row = store.get("state", STANDING)["json"]
    assert "steve reich" not in row["targets"]
    assert "Reich" not in (row.get("line") or "")


def test_the_off_turn_readers_still_see_the_retired(store) -> None:
    taste.save(store, _state(_retired_history()))
    whole = taste.load(store)
    assert len(whole["targets"]) == HISTORY + 3
    assert taste.retired(whole["targets"]["the kettle song"])
    assert whole["targets"]["the kettle song"]["evidence"] == [101, 102]
    row = (store.get("state", STANDING) or {}).get("json")
    assert row is not None, "no standing row beside the whole one"
    assert row == taste.standing_row(store.get("state", taste.STATE)["json"])
    assert "the kettle song" not in taste.load_standing(store)["targets"]


def _tool():
    path = ROOT / "tools/catch_up_943d_standing.py"
    spec = importlib.util.spec_from_file_location("catch_up_943d_standing", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_the_catch_up_writes_the_taste_standing_row(tmp_path) -> None:
    db = tmp_path / "catch-up-943d-taste.db"
    with Store.open(db) as store:
        taste.save(store, _state())
        store._conn.execute("DELETE FROM state WHERE key = ?", (STANDING,))
        store._conn.commit()
    tool = _tool()
    assert "taste" in tool.rows()
    dry = tool.run(str(db), apply=False, names=["taste"])
    assert dry["to_write"] == 1
    assert dry["taste"]["whole_items"] == 3 and dry["taste"]["standing_items"] == 2
    with pytest.raises(SystemExit, match="refused"):
        tool.run(str(db), apply=True, names=["taste"], active=lambda: "active")
    assert tool.run(str(db), apply=True, names=["taste"], active=lambda: "inactive")[
        "written"] == 1
    assert tool.run(str(db), apply=False, names=["taste"])["to_write"] == 0
