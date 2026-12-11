"""BRIEF 943 (d) (decision 393, the rows split as 941 split the pages): the
turn reads `mind.asked` by its small STANDING row (`mind.standing.asked`:
the asks still talked about and the `ask_which` hold), written by the row's
one writer (every change is `asked.cas_update`) whenever the row lands. The
whole row stays the record and the archive (dropped and merged asks), read
off the turn; nothing is deleted.

The arms on a real store in `tmp_path`: the turn-side readers' bytes decoded
do not grow with the archive (10,000 dropped and merged asks); a dead ask is
absent from the turn's read; the off-turn readers still see it; the catch-up
is a dry run by default, refuses while the brain is active, is idempotent.
"""

from __future__ import annotations

import importlib.util
import json
import pathlib

import pytest
from brain.context import warm_memory as wm
from brain.store import Store

from mind import asked
from tests.rules.live_state import no_live_state_dir  # noqa: F401

ROOT = pathlib.Path(__file__).resolve().parents[2]
HISTORY = 10_000
STANDING = "mind.standing.asked"
LIVE = [{"id": "a1", "state": asked.OPEN, "subject": "the hall lamp",
         "what": "fix the hall lamp"},
        {"id": "a2", "state": asked.DROPPED, "subject": "the kettle", "what": "a new kettle"},
        {"id": "a3", "state": asked.MERGED, "subject": "the hall lamp",
         "what": "the lamp again", asked.MERGED_INTO: "a1"}]


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod-943d-asked.db") as handle:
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


def _write(store, items) -> None:
    """Through the row's one writer, as every change to it is."""
    def op(row):
        row[asked.ITEMS] = [dict(i) for i in items]
    assert asked.cas_update(store, asked.STATE, [op], writer=asked.WRITER,
                            shape=asked._shape) is not None


def _archive() -> list[dict]:
    return [{"id": f"old-{i}", "state": asked.DROPPED if i % 2 else asked.MERGED,
             "subject": f"an old ask number {i}", "what": "something he once asked " * 3}
            for i in range(HISTORY)]


def _turn_reads(store) -> tuple[Counting, tuple]:
    spy = Counting(store)
    got = (asked.held_lines(spy, what="the hall lamp"), asked.ask_which_block(spy),
           asked.working_block(spy, session="bench-943d", pending="the hall lamp"))
    return spy, got


def test_a_turn_side_read_does_not_grow_with_the_asks_history(store) -> None:
    """RED before 943 (d): `think_over`'s held lines, the `ask_which` block
    and the working block read the whole row, every dropped and merged ask
    decoded on the turn."""
    _write(store, LIVE)
    before, got_before = _turn_reads(store)
    _write(store, LIVE + _archive())
    after, got_after = _turn_reads(store)
    assert got_after == got_before
    assert after.bytes <= before.bytes + 64, (
        f"the turn decoded {after.bytes - before.bytes} more bytes as the archive grew")
    whole = len(json.dumps(store.get("state", asked.STATE)["json"]))
    assert after.bytes * 50 < whole, "the turn's read is not small beside the whole row"


def test_a_dead_ask_is_absent_from_the_turn(store) -> None:
    _write(store, LIVE)
    row = (store.get("state", STANDING) or {}).get("json")
    assert row is not None, "no standing row beside the asks row"
    assert [i["id"] for i in row[asked.ITEMS]] == ["a1"]
    assert wm.ASKED_STATE == getattr(asked, "STANDING_STATE", None) == STANDING
    warm = wm.WarmMemory(store)
    warm.load()
    assert {k for k in warm._items if k[0] == wm.ASKED} == {(wm.ASKED, "a1")}
    lines = asked.held_lines(store)
    assert not any("kettle" in line for line in lines), "a dropped ask was on the turn"


def test_the_off_turn_readers_still_see_everything(store) -> None:
    _write(store, LIVE + _archive())
    whole = asked.load(store)
    assert len(whole[asked.ITEMS]) == HISTORY + 3
    assert asked.find(whole, "a2")["state"] == asked.DROPPED
    row = (store.get("state", STANDING) or {}).get("json")
    assert row is not None, "no standing row beside the whole one"
    assert row == asked.standing_row(store.get("state", asked.STATE)["json"])


def _tool():
    path = ROOT / "tools/catch_up_943d_standing.py"
    spec = importlib.util.spec_from_file_location("catch_up_943d_standing", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_the_catch_up_writes_the_standing_row_dry_first_refused_live_and_idempotent(
        tmp_path) -> None:
    db = tmp_path / "catch-up-943d-asked.db"
    with Store.open(db) as store:
        _write(store, LIVE)
        store._conn.execute("DELETE FROM state WHERE key = ?", (STANDING,))
        store._conn.commit()
    tool = _tool()
    dry = tool.run(str(db), apply=False, names=["asked"])
    assert dry["to_write"] == 1
    assert dry["asked"]["whole_items"] == 3 and dry["asked"]["standing_items"] == 1
    with Store.open(db) as store:
        assert store.get("state", STANDING) is None, "the dry run wrote"
    with pytest.raises(SystemExit, match="refused"):
        tool.run(str(db), apply=True, names=["asked"], active=lambda: "active")
    assert tool.run(str(db), apply=True, names=["asked"], active=lambda: "inactive")[
        "written"] == 1
    assert tool.run(str(db), apply=False, names=["asked"])["to_write"] == 0
    with Store.open(db) as store:
        assert [i["id"] for i in asked.load_standing(store)[asked.ITEMS]] == ["a1"]
