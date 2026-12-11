"""BRIEF 943 (d) (decision 393, the rows split as 941 split the pages): the
turn reads `mind.goals` by its small STANDING row (`mind.standing.goals`:
the open goals without their history lists, the focus, the line), written by
the row's one writer (`goals.save`, inside its guarded run) whenever the row
lands. The whole row stays the record and the archive (done and abandoned
goals), read off the turn; nothing is deleted.

The arms on a real store in `tmp_path`: the turn-side readers' bytes decoded
do not grow with the archive (10,000 archived goals); a dead goal is absent
from the turn's read; the off-turn readers still see it; the catch-up
(`tools/catch_up_943d_standing.py`) is a dry run by default, refuses while the
brain is active and is idempotent.
"""

from __future__ import annotations

import importlib.util
import json
import pathlib

import pytest
from brain.context import blocks, invited, self_block
from brain.store import Store

from mind import goals, subject
from tests.rules import pages_harness as H
from tests.rules.live_state import no_live_state_dir  # noqa: F401

ROOT = pathlib.Path(__file__).resolve().parents[2]
HISTORY = 10_000
STANDING = "mind.standing.goals"


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod-943d.db") as handle:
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


def _seed(store, at: float) -> dict:
    state = goals.load(store)
    goals.mint(state, title="learn the garlic planting calendar", now=at,
               next_step="ask him when he plants garlic")
    done = goals.mint(state, title="finish the chessboard sketch", now=at)
    done["status"] = goals.DONE
    assert goals.save(store, state, now=at)
    return goals.load(store)


def _grow_history(store, at: float, monkeypatch) -> None:
    """The archive: 10,000 closed goals, each with its log; and the open
    goal's lookup findings. None of it is the row's standing face."""
    monkeypatch.setattr(goals, "ARCHIVE_KEEP", HISTORY + 10)
    state = goals.load(store)
    state["archived"] = [
        {"id": f"old-goal-{i}", "title": f"an old closed goal number {i} about bridges",
         "status": goals.ABANDONED if i % 2 else goals.DONE,
         "log": [{"at": goals.iso(at), "note": "a step it took once " * 3}]}
        for i in range(HISTORY)]
    state["goals"][0]["findings"] = [{"n": i, "text": "a finding it kept " * 4}
                                     for i in range(200)]
    assert goals.save(store, state, now=at + 1.0)


def _turn_reads(store, at: float, open_id: str) -> tuple[Counting, tuple]:
    spy = Counting(store)
    lexicon = subject.lexicon(spy)
    got = (dict(lexicon.carried), lexicon.subjects,
           goals.raised_pressure_of(spy, now=at),
           subject.offer_texts(spy, {"origin": "goal", "subject": open_id}),
           [g["goal"] for g in invited.mind_contents(spy, topic=None, now=at)["goals"]])
    return spy, got


def test_a_turn_side_read_does_not_grow_with_the_goals_history(store, monkeypatch) -> None:
    """RED before 943 (d): the gate's lexicon, raise pressure and offer
    words and the `on_my_mind` tool read the whole row, so 10,000 archived
    goals were decoded on the turn."""
    at = H.wall(store)
    open_id = _seed(store, at)["goals"][0]["id"]
    before, got_before = _turn_reads(store, at, open_id)
    _grow_history(store, at, monkeypatch)
    after, got_after = _turn_reads(store, at, open_id)
    assert got_after == got_before
    assert after.bytes <= before.bytes + 64, (
        f"the turn decoded {after.bytes - before.bytes} more bytes as the archive grew")
    whole = len(json.dumps(store.get("state", goals.STATE)["json"]))
    assert after.bytes * 50 < whole, "the turn's read is not small beside the whole row"


def test_a_dead_goal_is_absent_from_the_turn(store) -> None:
    """A done goal (still on `goals[]` before the night archives it) and an
    archived one are not on the standing row, nor in any turn-side read."""
    at = H.wall(store)
    state = _seed(store, at)
    done_id = next(g["id"] for g in state["goals"] if g["status"] == goals.DONE)
    row = (store.get("state", STANDING) or {}).get("json")
    assert row is not None, "no standing row beside the goals row"
    assert [g["status"] for g in row["goals"]] == [goals.ACTIVE]
    assert "archived" not in row
    texts = subject.offer_texts(store, {"origin": "goal", "subject": done_id})
    #: The offer's own words only (its subject, its event text): no goal's
    #: title, subject and step were added.
    assert texts == [done_id, ""], "the gate read a dead goal"
    told = invited.mind_contents(store, topic=None, now=at)["goals"]
    assert [g["goal"] for g in told] == ["learn the garlic planting calendar"]
    #: The self block, the prelude and the lexicon read the standing key.
    assert self_block.GOALS_KEY == blocks.GOALS_STATE_KEY == STANDING
    assert subject.GOALS_STANDING_STATE == getattr(goals, "STANDING_STATE", None) == STANDING
    assert (STANDING, "Working toward") in blocks.SELF_LINES


def test_the_off_turn_readers_still_see_everything(store, monkeypatch) -> None:
    """Nothing is deleted or moved off the whole row: the archive, the done
    goal and the open goal's findings are there for `load`."""
    at = H.wall(store)
    _seed(store, at)
    _grow_history(store, at, monkeypatch)
    whole = goals.load(store)
    assert len(whole["archived"]) == HISTORY
    assert any(g["status"] == goals.DONE for g in whole["goals"])
    assert len(whole["goals"][0]["findings"]) == 200
    row = (store.get("state", STANDING) or {}).get("json")
    assert row is not None, "no standing row beside the whole one"
    assert row == goals.standing_row(whole) | {"row_ts": whole["ts"]}
    assert "findings" not in row["goals"][0]


def _tool():
    path = ROOT / "tools/catch_up_943d_standing.py"
    spec = importlib.util.spec_from_file_location("catch_up_943d_standing", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_the_catch_up_writes_the_standing_row_dry_first_refused_live_and_idempotent(
        tmp_path) -> None:
    db = tmp_path / "catch-up-943d.db"
    with Store.open(db) as store:
        at = H.wall(store)
        _seed(store, at)
        #: A row written before 943 (d): no standing row.
        store._conn.execute("DELETE FROM state WHERE key = ?", (STANDING,))
        store._conn.commit()
    tool = _tool()
    dry = tool.run(str(db), apply=False, names=["goals"])
    assert dry["dry_run"] and dry["to_write"] == 1
    assert dry["goals"]["whole_items"] == 2 and dry["goals"]["standing_items"] == 1
    with Store.open(db) as store:
        assert store.get("state", STANDING) is None, "the dry run wrote"
    with pytest.raises(SystemExit, match="refused"):
        tool.run(str(db), apply=True, names=["goals"], active=lambda: "active")
    assert tool.run(str(db), apply=True, names=["goals"], active=lambda: "inactive")[
        "written"] == 1
    assert tool.run(str(db), apply=False, names=["goals"])["to_write"] == 0
    with Store.open(db) as store:
        assert [g["title"] for g in goals.load_standing(store)["goals"]] == [
            "learn the garlic planting calendar"]
