"""Brief 725c, second part: the backlog reports what the rule refuses, and the
live nearest-path closes made since 725 went live are judged again.

(A) `AnswerJudge.backlog` (dry) lists each refused pick once per key, at its
first turn, and each close carries the judgement's statement;
`tools/answer_backlog_725.py` counts the refusals by reason.

(B) `tools/answer_rejudge_725c.py`: the `curiosity.answered` rows inside the
window, each key closed that its row had NOT voiced (a sibling follows its
key), asked again under 725c; a row keeps its close only when the new
judgement closes it again, and a re-open goes by 725's retire route (the
row re-opened, his told fact kept as his words alone, one ledger row,
nothing deleted). A real store on a temporary file stands in for the live
one. Times derive from the clock the rows are seeded at, never a literal.
"""

from __future__ import annotations

import asyncio
import importlib.util
import json
import pathlib
import time

import pytest
from brain.store import Store
from mind.common import append_ledger, iso

from mind import curiosity

from .test_725_a_question_he_has_answered_is_closed import _question, _row, _turn
from .test_725c_a_neighbour_closes_only_on_a_statement import (
    MUST_CLOSE,
    SESSION,
    Gateway,
    _judge,
    picks,
)

ROOT = pathlib.Path(__file__).resolve().parents[2]


def _tool(name: str):
    path = ROOT / "tools" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture()
def store(tmp_path):
    return Store.open(tmp_path / "hexapod.db")


# ---- (A) the backlog reports what it refuses ---------------------------------

def test_A_the_backlog_dry_run_lists_each_refusal_once_and_each_statement(store):
    """RED before: the report had no `refused`, and a close no statement."""
    making = _question(store, "What are you making?")
    question, heard, statement = MUST_CLOSE[1]
    thai = _question(store, question)
    for run, words in (("r-1", "Doing what?"), ("r-2", "Doing what?"), ("r-3", heard)):
        _turn(store, "user", words, run_id=run, source="voice")
        _turn(store, "assistant", "Mm.", run_id=run)
    gw = Gateway(picks({"What are you making": "Doing what?", question[:30]: statement}))
    before = sorted((r["key"], str(r["json"])) for r in store.query("state"))
    report = asyncio.run(_judge(store, gw).backlog())
    assert [(r["key"], r["why"]) for r in report["refused"]] == [
        (making, "his words are a question")]
    first = report["refused"][0]
    assert first["heard"] == "Doing what?" and first["voiced"] is False
    assert first["question"] == "What are you making?" and first["statement"] == "Doing what?"
    assert first["turn"] == min(int(t["id"]) for t in store.query(
        "turns", where={"role": "user"}))
    (close,) = [c for c in report["closes"] if c["key"] == thai]
    assert close["statement"] == statement
    assert sorted((r["key"], str(r["json"])) for r in store.query("state")) == before
    counts = _tool("answer_backlog_725").refused_by_why(
        {"refused": [*report["refused"], {"why": "not drawn from his words alone: chicken"},
                     {"why": "not drawn from his words alone: rice"}]})
    assert counts == {"not drawn from his words alone": 2, "his words are a question": 1}


# ---- (B) the live closes, judged again ----------------------------------------

def _closed(store, text: str, turn_id: int, *, kind: str = "question", key: str = "") -> str:
    key = _question(store, text, kind=kind, key=key)
    curiosity.resolve(store, key, "his words", now=time.time(), via="asked",
                      source=f"turn:{turn_id}", why=f"he answered it in turn {turn_id}")
    assert _row(store, key)["status"] == "resolved"
    return key


def _judged(store, at: float, turn: int, *, voiced=(), closed=(), settled=(),
            pass_name: str = "exchange") -> int:
    return int(append_ledger(store, "memory", {
        "event": "curiosity.answered", "at": iso(at), "pass": pass_name, "run_id": "r",
        "turn": turn, "outcome": "judged", "voiced": list(voiced), "shown": [],
        "answered": [], "closed": [{"key": k, "why": w} for k, w in closed],
        "settled": list(settled)}, writer="test.725c"))


def test_B_selection_takes_the_unvoiced_closes_inside_the_window(store):
    """RED before: no tool."""
    mod = _tool("answer_rejudge_725c")
    #: whole seconds: a bound's own `at` reads back as the bound (`iso` keeps ms)
    now = float(int(time.time()))
    start, end = now - 600.0, now + 600.0
    inside = _judged(store, now, 7, voiced=["V"], closed=[
        ("V", "he answered it in turn 7"), ("N", "he answered it in turn 7"),
        ("S", "the same question as N"), ("SV", "the same question as V")],
        settled=["R", "V"])
    _judged(store, start - 1.0, 5, closed=[("EARLY", "he answered it in turn 5")])
    _judged(store, end, 9, closed=[("LATE", "he answered it in turn 9")])
    _judged(store, now, 8, closed=[("BACKLOG", "he answered it in turn 8")],
            pass_name="backlog")
    _judged(store, now, 6, closed=[("SWEPT", "he answered it in turn 6")],
            pass_name="sweep")
    got = mod.select(store, start, end)
    assert [(s["ledger"], s["keys"], s["siblings"]) for s in got] == [
        (inside, ["N", "R"], {"S": "N"}), (inside + 4, ["SWEPT"], {})]
    assert got[0]["voiced"] == ["V"] and got[0]["turn"] == 7


HEARD = "Doing what?"
THAI_Q, THAI_WORDS, THAI_STATEMENT = MUST_CLOSE[1]


def _live_closes(store) -> dict:
    """Two live judgements: "Doing what?" closed a neighbour (with a sibling
    and his told fact), and his Thai words closed one rightly."""
    now = time.time()
    t1 = _turn(store, "user", HEARD, run_id="r-1", source="voice")
    _turn(store, "assistant", "Mm.", run_id="r-1")
    t2 = _turn(store, "user", THAI_WORDS, run_id="r-2", source="voice")
    _turn(store, "assistant", "Curry, nice.", run_id="r-2")
    making = _closed(store, "What are you making?", t1)
    sibling = _closed(store, "What is he making at the desk?", t1)
    thai = _closed(store, THAI_Q, t2)
    fact = "fact.ryan.state.asked-what-are-you-making"
    store.set("state", fact, {"json": {
        "who": "ryan", "fact": f'Asked "What are you making?", he said: "{HEARD}"',
        "kind": "state", "provenance": "stated", "told_in": f"turn:{t1}",
        "question": "What are you making?", "curiosity": making}}, writer="test.725c")
    _judged(store, now, t1, closed=[(making, f"he answered it in turn {t1}"),
                                    (sibling, f"the same question as {making}")])
    _judged(store, now, t2, closed=[(thai, f"he answered it in turn {t2}")])
    return {"making": making, "sibling": sibling, "thai": thai, "fact": fact, "t1": t1,
            "start": now - 600.0, "end": now + 600.0}


def _plan(store, mod, seeded) -> dict:
    gw = Gateway(picks({"What are you making": "Doing what?", THAI_Q[:30]: THAI_STATEMENT}))
    judge = _judge(store, gw)
    out = asyncio.run(mod.rejudge(store, judge, mod.select(store, seeded["start"],
                                                           seeded["end"]),
                                  session_id=SESSION))
    assert len(gw.requests) == 2, "one call per judgement"
    return out


def test_B_the_dry_run_asks_again_and_writes_nothing(store):
    mod = _tool("answer_rejudge_725c")
    seeded = _live_closes(store)
    before = sorted((r["key"], str(r["json"])) for r in store.query("state"))
    ledger = len(store.query("ledger"))
    plan = _plan(store, mod, seeded)
    verdicts = {k["key"]: (k["verdict"], k["why"]) for k in plan["keys"]}
    assert verdicts == {
        seeded["making"]: ("reopen", "his words are a question"),
        seeded["sibling"]: ("reopen", "his words are a question"),
        seeded["thai"]: ("keep", "")}
    (thai,) = [k for k in plan["keys"] if k["key"] == seeded["thai"]]
    assert thai["statement"] == THAI_STATEMENT and thai["heard"] == THAI_WORDS
    assert plan["counts"] == {"keep": 1, "reopen": 2, "unjudged": 0, "moved": 0}
    assert sorted((r["key"], str(r["json"])) for r in store.query("state")) == before
    assert len(store.query("ledger")) == ledger


def test_B_apply_reopens_by_the_route_keeps_his_words_and_refuses_a_stale_plan(store):
    mod = _tool("answer_rejudge_725c")
    seeded = _live_closes(store)
    plan = json.loads(json.dumps(_plan(store, mod, seeded)))
    done = mod.apply(store, plan, now=time.time())
    assert [k["done"] for k in done["keys"]] == [True, True]
    for key in (seeded["making"], seeded["sibling"]):
        row = _row(store, key)
        assert curiosity.is_open(row) and not curiosity.answered_by_him(row)
        assert row["answer_was"] == "his words" and row["resolve_via"] == "asked"
        assert row["reopened"]["resolved_source"] == f"turn:{seeded['t1']}"
        assert row["reopened"]["why"].startswith("brief 725c: judged again")
        assert "answer" not in row and "resolved_source" not in row
    assert _row(store, seeded["thai"])["status"] == "resolved"
    old = _row(store, seeded["fact"])
    assert old["status"] == "superseded"
    new = _row(store, old["superseded_by"])
    assert HEARD in new["fact"]
    assert new["question"] == "" and new["curiosity"] == ""
    assert new["told_in"] == f"turn:{seeded['t1']}"
    events = [r["json"].get("event") for r in store.query("ledger", where={"source": "memory"})]
    assert events.count(mod.EVENT) == 1
    # the plan is spent: the store no longer matches it, so nothing is written
    with pytest.raises(mod.PlanMismatch):
        mod.apply(store, plan, now=time.time())
    assert events.count(mod.EVENT) == 1
