"""Brief 725: a question he has answered is closed.

12-01 05:45Z, the live session: his "Tell me all the things you're curious
about." (turn 47985) closed 24 questions because the robot's reply listed
them, his 47981 closed his job's name, and four raises closed the row their
agenda item named with words that answered the question the line actually
asked (bench/725). This file holds the one-shot cleanup
(`tools/answer_retire_725.py`).
"""

from __future__ import annotations

import importlib.util
import pathlib

import pytest
from brain.store import Store

from mind import curiosity

ROOT = pathlib.Path(__file__).resolve().parents[2]


@pytest.fixture()
def store(tmp_path):
    return Store.open(tmp_path / "hexapod.db")


def _tool():
    path = ROOT / "tools" / "answer_retire_725.py"
    spec = importlib.util.spec_from_file_location("answer_retire_725", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


#: A row the live store shows closed since by something else: left alone.
MOVED = "curiosity.about-magic-the-gathering-what-sleeve-brand-has"


def _seed(store, mod) -> None:
    """The live rows as they stood at 05:56Z 12-01, by their own fields."""
    for key, (source, _why) in mod.REOPEN.items():
        words = "Tell me all the things you're curious about."
        store.set("state", key, {"json": {
            "question": f"Q of {key}?", "status": "resolved", "kind": "question",
            "answer": words, "resolved_at": "2026-12-01T05:45:42.467Z",
            "resolve_via": "asked", "resolved_source": source,
            "resolved_why": f"he answered it in {source}", "resolved_frivolous": False}},
            writer="test")
    store.set("state", MOVED, {"json": {
        "question": "Which sleeve brand?", "status": "resolved", "answer": "Dragon Shield.",
        "resolve_via": "asked", "resolved_source": "turn:48100"}}, writer="test")
    for key, (cur, turn, _action, _why) in mod.FACTS.items():
        words = ("It's kind of the whole experiment to see if there is, you know, uh "
                 "something else inside you.") if turn == "turn:47402" else "What do you want?"
        store.set("state", key, {"json": {
            "who": "ryan", "fact": f'Asked "Q of {cur}?", he said: "{words}"',
            "kind": "state", "provenance": "stated", "told_in": turn,
            "question": f"Q of {cur}?", "curiosity": cur}}, writer="test")


def test_the_725_cleanup_dry_runs_then_reopens_by_the_routes(store):
    mod = _tool()
    _seed(store, mod)
    plan = mod.plan(store)
    assert list(plan) == ["facts", "keys"], "the facts are listed first"
    assert [f["would_act"] for f in plan["facts"]] == [True] * 4
    acts = {k["key"]: k["would_act"] for k in plan["keys"]}
    assert len(acts) == 29 and not acts[MOVED] and sum(acts.values()) == 28
    unlink = [f for f in plan["facts"] if f["action"] == mod.UNLINK]
    assert [f["his_words"] for f in unlink] == [
        "It's kind of the whole experiment to see if there is, you know, uh something "
        "else inside you."]
    # the dry run wrote nothing
    assert all(store.get("state", k)["json"]["status"] == "resolved" for k in mod.REOPEN)

    done = mod.apply(store, now=1796104000.0)
    assert all(d["done"] for d in done["facts"]) and all(d["done"] for d in done["keys"])
    for key, (source, why) in mod.REOPEN.items():
        row = store.get("state", key)["json"]
        if key == MOVED:
            assert row["status"] == "resolved" and row["answer"] == "Dragon Shield."
            continue
        assert curiosity.is_open(row) and not curiosity.answered_by_him(row), key
        for gone in ("answer", "resolved_at", "resolved_source", "resolved_why"):
            assert gone not in row, (key, gone)
        assert row["reopened"]["why"] == why and row["reopened"]["resolved_source"] == source
        assert row["answer_was"] and row["resolve_via"] == "asked"
    for key, (_cur, _turn, action, why) in mod.FACTS.items():
        row = store.get("state", key)["json"]
        if action == mod.RETRACT:
            assert row["status"] == "retracted" and row["why"] == why
        else:
            assert row["status"] == "superseded"
            new = store.get("state", row["superseded_by"])["json"]
            assert new["fact"].startswith("It's kind of the whole experiment")
            assert new["question"] == "" and new["curiosity"] == ""
            assert new["told_in"] == "turn:47402"
    events = [r["json"].get("event") for r in store.query("ledger", where={"source": "memory"})]
    assert events.count(mod.EVENT) == 1
    # idempotent
    again = mod.plan(store)
    assert not any(f["would_act"] for f in again["facts"])
    assert not any(k["would_act"] for k in again["keys"])
