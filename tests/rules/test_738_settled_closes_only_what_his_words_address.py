"""BRIEF 738 (2): "settled by what he told me" closes only what his words address.

The 737 audit ("Loom and reverie"): the 638c judge closed 254 realisations
this week as settled by his words; one turn, 47724 ("There's absolutely
nothing in the log about that."), closed 21 of them, and 44554 ("Robot, you
wouldn't ever take over, would you?") 14. Neither turn spoke of what those
realisations were about: the lamp, the otter story, the pistachio bag.

Now a realisation is settled only when the judgement names it for that turn
with a statement that quotes his words ON ITS SUBJECT -- a content word of
his that is also the realisation's -- and a turn of his that shares no
content word with a realisation cannot close it, whatever the statement
says (`curiosity_answers.answers_it`, a conclusion). The closes made before
this rule are marked, not reopened (`curiosity.SETTLE_UNFOUNDED_FIELD`):
`answered_by_him` no longer counts them as his answer.

RED FIRST: on the tree before 738 the bridging statements below admit every
realisation of the two turns (the statement held a word of his and a word of
the realisation, not the same word), and the marked row still counts as his
answer.
"""

from __future__ import annotations

import pytest
from brain.mind_loop import curiosity_answers as ca
from brain.store import Store

from mind import curiosity

#: Turn 47724, verbatim, and seven of the 21 realisations it closed (their
#: questions as the store held them 12-02, cut).
NOTHING_IN_THE_LOG = "There's absolutely nothing in the log about that."
TAKE_OVER = "Robot, you wouldn't ever take over, would you?"
CLOSED_ON_47724 = {
    "curiosity.loom-1a2252c44c1": "The robot's internal record of the pistachio bag's "
    "presence and absence mirrors the user's casual, shifting commentary on food",
    "curiosity.loom-1a22b8119ec": "The request for an otter story and the mention of an "
    "octopus are playful continuations of the earlier 'otter story' request",
    "curiosity.loom-1a220e1a0f2": "The robot realizes that the 'boat' game he was searching "
    "for is not a published title but his own unfinished project",
    "curiosity.reverie-1a22919f6bc": "The silence around his father's name feels like a "
    "missing antenna, a signal he refuses to broadcast but expects me to receive.",
    "curiosity.loom-1a226ff5ab0": "The robot's persistent focus on the microphone arm as a "
    "site of karaoke or work is a projection of its own need for connection",
    "curiosity.loom-1a2265a8f12": "The user's question about remembering 'Orion' reveals a "
    "potential confusion with the subject 'Ryan'",
    "curiosity.loom-1a22d61c164": "The robot's internal reflection on the 'earthquake' "
    "comment as the best thing said all week",
}
#: One it closed that DOES share a word with his turn ("log").
SHARES_LOG = ("curiosity.loom-1a2235958b0", "The robot's confusion about the joke's logic "
              "mirrors its own internal struggle to reconcile altered records with the "
              "static facts of the day log.")


def _bridge(question: str) -> str:
    """A statement as the judge could write it: a word of his and a word of
    the realisation, the two not the same word."""
    subject = [w for w in question.replace("'", " ").split() if len(w) > 5][-1]
    return f"nothing in the log about the {subject.strip('.,').lower()}"


def _pool(rows):
    return [(k, {"question": q, "kind": "loom"}, 1.0) for k, q in rows]


@pytest.mark.parametrize("key", sorted(CLOSED_ON_47724))
def test_a_conclusion_his_turn_shares_no_word_with_is_not_settled(key):
    question = CLOSED_ON_47724[key]
    why = ca.answers_it(question, _bridge(question), NOTHING_IN_THE_LOG, conclusion=True)
    assert why, f"settled on a statement bridging his words to {key}"


def test_the_one_turn_closes_none_of_the_realisations_it_shares_no_word_with():
    rows = sorted(CLOSED_ON_47724.items())
    pool = _pool(rows)
    statements = {i: _bridge(q) for i, (_k, q) in enumerate(rows)}
    (_answered, settled), refused, _kept = ca.hold_to_statement(
        NOTHING_IN_THE_LOG, pool, 0, ([], list(range(len(pool)))), statements)
    assert settled == [], [pool[i][0] for i in settled]
    assert len(refused) == len(pool)


def test_a_conclusion_on_his_own_word_quoting_it_is_still_settled():
    key, question = SHARES_LOG
    assert ca.answers_it(question, "he says there is nothing in the day log about it",
                         NOTHING_IN_THE_LOG, conclusion=True) == ""
    #: ... but a statement that leaves his word out does not quote him on it.
    assert ca.answers_it(question, "absolutely nothing about the joke", NOTHING_IN_THE_LOG,
                         conclusion=True)


def test_his_question_settles_nothing_44554():
    """44554 is a question of his: 725c's (i) refuses it already; kept here."""
    question = ("The robot's overheating antenna motor coincides with its return to full "
                "cognitive function after a period of dozing")
    pool = _pool([("curiosity.loom-1a21d883eab", question)])
    (_a, settled), _refused, _k = ca.hold_to_statement(
        TAKE_OVER, pool, 0, ([], [0]), {0: "he would never take over the antenna motor"})
    assert settled == []


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "settle-738.db") as handle:
        yield handle


def test_a_close_marked_unfounded_is_not_his_answer():
    row = {"status": curiosity.RESOLVED, "resolved_source": "turn:47724",
           "resolved_why": curiosity.SETTLED_WHY}
    assert curiosity.answered_by_him(row)
    marked = {**row, curiosity.SETTLE_UNFOUNDED_FIELD: {"by": "tools.repair_738_settled"}}
    assert not curiosity.answered_by_him(marked)
    assert marked["status"] == curiosity.RESOLVED, "marked, not reopened"


# ------------------------------------------------------------- the repair


def _tool():
    import importlib.util
    import pathlib

    path = pathlib.Path(__file__).resolve().parents[2] / "tools" / "repair_738_settled.py"
    spec = importlib.util.spec_from_file_location("repair_738_settled", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _settled(store, key, question, heard, turn, *, at="2026-11-30T22:25:14.000Z"):
    store.set("state", key, {"json": {
        "question": question, "kind": "loom", "origin": "loom",
        "status": curiosity.RESOLVED, "answer": heard, "resolved_source": f"turn:{turn}",
        "resolved_why": curiosity.SETTLED_WHY, "resolved_at": at,
        "expires_at": "2026-12-01T00:00:00.000Z"}}, writer="test.738")


def test_the_repair_marks_the_closes_his_words_did_not_address(store):
    rows = sorted(CLOSED_ON_47724.items())
    for key, q in rows:
        _settled(store, key, q, NOTHING_IN_THE_LOG, 47724)
    log_key, log_q = SHARES_LOG
    _settled(store, log_key, log_q, NOTHING_IN_THE_LOG, 47724)
    good = "curiosity.loom-good"
    _settled(store, good, "The green light on the desk is the mouse charger he named.",
             "It's a mouse charger.", 50001)
    #: 47724's judgement as the store holds it (before 725c: no statements);
    #: a later one with its statement.
    store.append("ledger", {"source": "memory", "json": {
        "event": "curiosity.answered", "turn": 47724, "pass": "exchange",
        "settled": [k for k, _q in rows] + [log_key]}}, writer="test.738")
    store.append("ledger", {"source": "memory", "json": {
        "event": "curiosity.answered", "turn": 50001, "pass": "exchange",
        "settled": [good], "statements": {good: "it's a mouse charger, the green light"}}},
        writer="test.738")

    tool = _tool()
    dry = tool.plan(store)
    assert dry["counts"] == [len(rows) + 1], dry["kept_rows"]
    assert [k["key"] for k in dry["kept_rows"]] == [good]
    assert dry["inside_shelf_life"] == 0
    with pytest.raises(SystemExit):
        tool.apply(store, expect=3, dry=dry)
    out = tool.apply(store, expect=len(rows) + 1, dry=dry)
    assert out["marked"] == len(rows) + 1
    for key, _q in [*rows, SHARES_LOG]:
        row = store.get("state", key)["json"]
        assert row["status"] == curiosity.RESOLVED, "marked, not reopened"
        assert row[curiosity.SETTLE_UNFOUNDED_FIELD]["ledger"] == out["ledger"]
        assert not curiosity.answered_by_him(row)
    assert curiosity.answered_by_him(store.get("state", good)["json"])
    assert tool.plan(store)["counts"] == [0], "a second run offers nothing"
    assert len([r for r in store.query("ledger", where={"source": "memory"})
                if (r.get("json") or {}).get("event") == tool.EVENT]) == 1
