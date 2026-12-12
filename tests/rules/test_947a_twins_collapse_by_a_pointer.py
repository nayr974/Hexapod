"""BRIEF 947a (decision 414): the twin collapse, by pointer, in code.

docs/research/taste-depth-design-2026-12-11.md 3.1 Part A item 6. Held
taste rows whose labels are equal once folded (lower case, punctuation to
spaces) collapse into one survivor by pointers; a fold of mixed signs is left
apart and listed; the survivor is the row with most occasions, then the
earliest, then the key; a join is undone exactly. No model call here.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import pytest
from brain.store import Store

from mind import taste

NOW = time.time()
C = taste.CONCEPT_PREFIX


def tj():
    from mind import taste_join

    return taste_join


def row(label: str, charge: float, evidence=(), **more) -> dict:
    return {"label": label, "charge": charge, "conf": 0.6, "n": len(evidence) or 1,
            "evidence": list(evidence), **more}


#: The store's rows: twins of every kind the live pool shows.
TARGETS = {
    C + "jazz": {"label": "jazz", "charge": 0.5, "conf": 0.45, "kind": "concept",
                 "receipts": [{"date": "d", "felt": 0.7, "moment_id": 11},
                              {"date": "d", "felt": 0.7, "moment_id": 30}]},
    "jazz": row("jazz", 0.7, [12]),
    C + "that s": row("that's", -0.4, [40]),
    "that s": row("that s", -0.7, [41]),
    C + "bing bong in": row("Bing Bong, in", 0.6, [50]),
    "bing bong in": row("bing bong in", 0.7, [50]),
    C + "being talked to": row("being talked to", -0.1, [60]),
    "being talked to": row("being talked to", 0.43, [61]),
    "rain": row("rain", 0.7, [70]),
    C + "the heat": row("the heat", -0.6, [80], retired={"origin": "caught"}),
    "the heat": row("the heat", -0.7, [81]),
}


def seed(path: Path, targets=None) -> None:
    with Store.open(path) as store:
        state = taste.empty_state()
        state["targets"] = json.loads(json.dumps(targets or TARGETS))
        taste.save(store, state)


def targets_of(path: Path) -> dict:
    with Store.open(path) as store:
        return taste.load(store)["targets"]


def ledger(path: Path, event: str) -> list[dict]:
    with Store.open(path) as store:
        return [r["json"] for r in store.query("ledger", where={"source": "taste"})
                if r["json"].get("event") == event]


@pytest.mark.parametrize(("a", "b"), [("that's", "that s"), ("Bing Bong, in", "bing bong in"),
                                      ("  Jazz!! ", "jazz"), ("rock-and-roll", "rock and roll")])
def test_labels_equal_once_folded_are_one(a, b):
    assert tj().fold(a) == tj().fold(b)


def test_labels_that_differ_by_a_word_are_not_folded_together():
    assert tj().fold("being called robot") != tj().fold("getting called robotic")
    assert tj().fold("jazz") != tj().fold("jazzy")


def _groups(plan) -> dict:
    return {g["fold"]: g for g in plan["groups"]}


def test_same_signed_twins_collapse_and_mixed_signs_are_left_apart_and_listed():
    plan = tj().collapse_plan(TARGETS)
    groups = _groups(plan)
    assert set(groups) == {"jazz", "that s", "bing bong in"}
    assert [m["fold"] for m in plan["mixed"]] == ["being talked to"]
    assert {r["sign"] for r in plan["mixed"][0]["rows"]} == {1, -1}
    #: a retired row is not held: "the heat" has one held row, no group
    assert "the heat" not in groups
    assert plan["totals"]["joins"] == 3 and plan["totals"]["mixed_groups"] == 1


def test_the_survivor_is_the_row_with_most_occasions_then_the_earliest_then_the_key():
    groups = _groups(tj().collapse_plan(TARGETS))
    #: two receipts beat one evidence turn
    assert groups["jazz"]["survivor"]["key"] == C + "jazz"
    assert groups["jazz"]["survivor"]["occasions"] == 2
    assert [m["key"] for m in groups["jazz"]["joined"]] == ["jazz"]
    #: one each: the earlier first occasion (40 before 41)
    assert groups["that s"]["survivor"]["key"] == C + "that s"
    #: one each, the same turn: the key in sort order
    assert groups["bing bong in"]["survivor"]["key"] == "bing bong in"
    assert groups["bing bong in"]["joined"][0]["label"] == "Bing Bong, in"


def test_a_row_already_joined_is_not_held_and_its_target_stays_the_survivor():
    targets = {**TARGETS, "jazz": {**TARGETS["jazz"], tj().JOINED_INTO: "rain"}}
    assert "jazz" not in _groups(tj().collapse_plan(targets))
    anchored = {"a": row("Rain", 0.7, [1, 2, 3]), "b": row("rain", 0.7, [9]),
                "c": row("x", 0.7, [5], **{tj().JOINED_INTO: "b"})}
    got = _groups(tj().collapse_plan(anchored))["rain"]
    assert got["survivor"]["key"] == "b" and [m["key"] for m in got["joined"]] == ["a"]


def test_join_then_unjoin_restores_both_twin_rows_byte_identically(tmp_path):
    db = tmp_path / "s.db"
    seed(db)
    a, b = "jazz", C + "jazz"
    before = [json.dumps(targets_of(db)[k], sort_keys=True) for k in (a, b)]
    with Store.open(db) as store:
        tj().join(store, a, b, now=NOW, why="test")
    got = targets_of(db)
    assert got[a][tj().JOINED_INTO] == b
    assert got[a]["label"] == "jazz" and got[a]["evidence"] == [12]
    with Store.open(db) as store:
        tj().unjoin(store, a, now=NOW)
    assert [json.dumps(targets_of(db)[k], sort_keys=True) for k in (a, b)] == before
    assert [r["key"] for r in ledger(db, tj().EV_JOINED)] == [a]
    assert [r["into"] for r in ledger(db, tj().EV_UNJOINED)] == [b]


def test_the_collapse_is_refused_unless_the_count_matches_and_writes_nothing(tmp_path):
    db = tmp_path / "s.db"
    seed(db)
    before = json.dumps(targets_of(db), sort_keys=True)
    with Store.open(db) as store, pytest.raises(tj().JoinRefused):
        tj().collapse(store, expect=2, now=NOW)
    assert json.dumps(targets_of(db), sort_keys=True) == before
    assert ledger(db, tj().EV_JOINED) == []


def test_the_collapse_sets_one_pointer_per_twin_keeps_every_row_and_is_idempotent(tmp_path):
    db = tmp_path / "s.db"
    seed(db)
    before = targets_of(db)
    with Store.open(db) as store:
        tj().collapse(store, expect=3, now=NOW)
    after = targets_of(db)
    assert tj().pointers(after) == sorted([("jazz", C + "jazz"), ("that s", C + "that s"),
                                           (C + "bing bong in", "bing bong in")])
    assert set(after) == set(before)                  # nothing deleted
    for key, old in before.items():                   # nothing else changed
        assert {k: v for k, v in after[key].items() if k != tj().JOINED_INTO} == old, key
    rows = ledger(db, tj().EV_JOINED)
    assert len(rows) == 3 and {r["why"] for r in rows} == {tj().WHY_TWIN}
    assert tj().collapse_plan(after)["totals"]["joins"] == 0
    with Store.open(db) as store:
        tj().unjoin(store, "that s", now=NOW)
    assert targets_of(db)["that s"] == before["that s"]
