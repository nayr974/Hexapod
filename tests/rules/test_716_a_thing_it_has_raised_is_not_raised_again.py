"""Brief 716: a thing it has raised is not raised again.

11-30 22:24Z and 12-01 01:09Z, the live session: the robot raised its head
wobble twice (turns 47719, 47769); his challenges and his assent to the
confession were read as answers. This file holds the one-shot cleanup
(`tools/subject_retire_716.py`) and the forward rules.
"""

from __future__ import annotations

import importlib.util
import pathlib

import pytest
from brain.store import Store

from mind import agenda, curiosity
from tests.rules.live_state import no_live_state_dir  # noqa: F401

ROOT = pathlib.Path(__file__).resolve().parents[2]


@pytest.fixture()
def store(tmp_path):
    return Store.open(tmp_path / "hexapod.db")


def _tool():
    path = ROOT / "tools" / "subject_retire_716.py"
    spec = importlib.util.spec_from_file_location("subject_retire_716", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _seed(store, mod) -> None:
    """The live rows as they stood at 01:30Z 12-01, by their own fields."""
    for key in mod.NOT_HIS:
        store.set("state", key, {"json": {"question": "Did the head wobble ...?",
                                          "status": "open", "kind": "question"}},
                  writer="test")
    for key in mod.RECLOSE:
        store.set("state", key, {"json": {
            "question": "Do your head wobbles bother you?", "status": "resolved",
            "answer": "There's absolutely nothing in the log about that.",
            "resolve_via": "asked", "resolved_source": "turn:47724",
            "resolved_why": "he answered it in turn 47724"}}, writer="test")
    (told,) = list(mod.TOLD)
    store.set("state", told, {"json": {
        "question": "Something I said to you on Friday about my head -- did you "
                    "actually say it, or did I invent it?",
        "status": "resolved", "answer": "That is true.", "resolve_via": "asked",
        "resolved_source": "turn:47770", "resolved_why": "he answered it in turn 47770"}},
        writer="test")
    wobble = "curiosity.did-the-head-wobble-he-called-an-earthq-ee8b407f"
    ref, _ = agenda.offer(store, agenda.Item(
        subject=wobble, origin="curiosity", target="id:Ryan", best_moment="any",
        why="curiosity", store_key=wobble, family=wobble), now=1796088000.0)
    assert ref


def test_the_716_cleanup_dry_runs_then_closes_by_the_routes(store):
    mod = _tool()
    _seed(store, mod)
    wobble = "curiosity.did-the-head-wobble-he-called-an-earthq-ee8b407f"
    plan = mod.plan(store)
    assert [r["would_act"] for r in plan] == [True] * 6
    by = {r["key"]: r for r in plan}
    assert by[wobble]["agenda_items"], "the live item is shown before"
    assert by[wobble]["before"]["status"] == "open"
    # the dry run wrote nothing
    assert curiosity.is_open(store.get("state", wobble)["json"])

    done = mod.apply(store, now=1796090000.0)
    assert all(d["done"] for d in done)
    for key in (*mod.NOT_HIS, *mod.RECLOSE):
        row = store.get("state", key)["json"]
        assert curiosity.declined_by_him(row), key
        assert not curiosity.answered_by_him(row), key
        assert row["answer"] == ""
    for key in mod.RECLOSE:
        assert store.get("state", key)["json"]["answer_was"].startswith("There's")
    (told,) = list(mod.TOLD)
    row = store.get("state", told)["json"]
    assert row["status"] == "resolved" and row["answer"] == ""
    assert row["answer_was"] == "That is true."
    assert row["told"] == {"line_turn": 47769, "reply_turn": 47770}
    assert not curiosity.answered_by_him(row), "told, not answered"
    assert {d["key"]: d["agenda_items_left"] for d in done}[wobble] == []
    events = [r["json"].get("event") for r in store.query("ledger", where={"source": "memory"})]
    assert events.count(mod.EVENT) == 1
    # idempotent
    assert not any(r["would_act"] for r in mod.plan(store))
