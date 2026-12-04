"""BRIEF 766 (11), (12): the second review of the mind library.

personality.md 3.4 and 7.2. Each test was red on d49fc9185 before its fix:

(11) A belief yields only to an opposite that ends up HELD: talk 5, quiet 3,
     music 2 on one situation holds talk and music (two things happening are
     no opposites), and quiet yields to talk.
(12) A thought cites a turn of HIS only when the turn is his words (his
     role, his channel, not talked past) on the live session.
"""

from __future__ import annotations

import pytest
from brain.store import Store

from mind import belief, people

NOW = 1_800_000_000.0
SITUATION = {"band": "evening", "room": belief.HERE}


def _belief(outcome: str, confirmations: int) -> dict:
    return {"situation": dict(SITUATION), "outcome": outcome,
            "confirmations": confirmations, "misses": 0, "last_test": NOW, belief.HELD: True}


def test_a_belief_yields_only_to_an_opposite_that_is_held() -> None:
    beliefs = {belief.belief_key(SITUATION, o): _belief(o, n)
               for o, n in ((belief.TALK, 5), (belief.QUIET, 3), (belief.MUSIC, 2))}
    belief._settle(beliefs, NOW, [])
    held = {b["outcome"] for b in beliefs.values() if b[belief.HELD]}
    assert held == {belief.TALK, belief.MUSIC}, beliefs
    quiet = beliefs[belief.belief_key(SITUATION, belief.QUIET)]
    assert quiet[belief.YIELDS_TO] == belief.belief_key(SITUATION, belief.TALK)
    assert belief.YIELDS_TO not in beliefs[belief.belief_key(SITUATION, belief.MUSIC)]


def test_quiet_stronger_than_both_holds_alone() -> None:
    beliefs = {belief.belief_key(SITUATION, o): _belief(o, n)
               for o, n in ((belief.TALK, 2), (belief.QUIET, 5), (belief.MUSIC, 3))}
    belief._settle(beliefs, NOW, [])
    held = {b["outcome"] for b in beliefs.values() if b[belief.HELD]}
    assert held == {belief.QUIET}
    assert beliefs[belief.belief_key(SITUATION, belief.MUSIC)][belief.YIELDS_TO] == \
        belief.belief_key(SITUATION, belief.QUIET)


# ------------------------------------------------------------- (12) his turn


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as s:
        yield s


def _turn(store, *, session: str = "reachy", role: str = "user", source: str = "voice",
          superseded: int | None = None) -> int:
    row = {"session_id": session, "role": role, "source": source, "text": "my sister"}
    tid = int(store.append("turns", row, writer="test"))
    if superseded is not None:
        import sqlite3

        con = sqlite3.connect(store.path)
        try:
            con.execute("UPDATE turns SET superseded_by = ? WHERE id = ?", (superseded, tid))
            con.commit()
        finally:
            con.close()
    return tid


def test_a_cited_turn_is_his_only_as_his_words_on_the_live_session(store, monkeypatch) -> None:
    from mind import interests

    monkeypatch.setenv(interests.SESSION_ENV, "reachy")
    his = _turn(store)
    assert people.his_turn_cited(store, f"he said so in turn {his}")
    bench = _turn(store, session="bench-766")
    robot = _turn(store, role="assistant")
    past = _turn(store, superseded=his)
    for tid in (bench, robot, past):
        assert not people.his_turn_cited(store, f"he said so in turn {tid}"), tid
