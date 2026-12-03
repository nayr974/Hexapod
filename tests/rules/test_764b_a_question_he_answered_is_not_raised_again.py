"""BRIEF 764 (2): AN ANSWERED QUESTION CAME BACK THROUGH A TOPIC.

Live 12-03 01:13:51Z (`social.act` 8358185): a topic offered "Did you say
'slight spire' or 'Slay the Spire'?" (`curiosity.loom-1a2369bed94`, armed
12-02 11:55Z, five reflections of work). He had answered "Was 'Slight Ispire'
a typo for Slay the Spire, or a different game?" at 12-02 03:58:47Z ("Another
slight spire boss.", resolved via asked). A question he has answered is not
raised again by any writer: the topic writer and the asked route hold it back.

Why 740's own-hearing check did not hold it: 740 judges what a realisation is
about at the ARM (`residents.about_of`, refusing "its machinery"); this arm
predates 740's landing and carries no `about`, and the topic's offer never
re-reads it. Fails on d49fc9185. Rows: gx10-1, read-only, 12-03.
"""

from __future__ import annotations

import time

import pytest
from brain.store import Store

from mind import pursuit, topics

ANSWERED_KEY = "curiosity.about-general-game-play-was-slight-ispire-a-typo"
ANSWERED = {"question": "About General Game Play: Was 'Slight Ispire' a typo for Slay the "
                        "Spire, or a different game?",
            "status": "resolved", "resolve_via": "asked", "kind": "question",
            "origin": "live", "answer": "Another slight spire boss."}
TOPIC_KEY = "curiosity.loom-1a2369bed94"


def _topic(now):
    return {"question": "Did you say 'slight spire' or 'Slay the Spire'?",
            "status": "open", "origin": "loom", "kind": "loom", "salience": 0.74,
            "first_seen": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - 3600)),
            "expires_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now + 86400 * 4)),
            "work": [{"kind": "reflection", "pass": f"{now - 3000 + i * 300:.3f}",
                      "ts": now - 3000 + i * 300,
                      "text": f"I misheard 'Slay the Spire' as 'slight spire', pass {i}."}
                     for i in range(5)]}


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as s:
        yield s


def test_the_topic_does_not_raise_a_question_he_answered(store):
    now = time.time()
    store.set("state", TOPIC_KEY, {"json": _topic(now)}, writer="test")
    offered = [i.store_key for i in topics.agenda_items(store, now=now)]
    assert TOPIC_KEY in offered, "fixture: the worked topic is raisable"
    store.set("state", ANSWERED_KEY, {"json": ANSWERED}, writer="test")
    assert topics.answered_twin(store, _topic(now)) == ANSWERED_KEY
    assert TOPIC_KEY not in [i.store_key for i in topics.agenda_items(store, now=now)]


def test_a_new_question_on_the_same_game_is_not_held(store):
    store.set("state", ANSWERED_KEY, {"json": ANSWERED}, writer="test")
    assert topics.answered_twin(
        store, {"question": "Which Slay the Spire boss defeated you today?"}) == ""


def test_the_asked_route_holds_it_too(store):
    now = time.time()
    key = "curiosity.did-you-say-slight-spire-or-slay-the-spire"
    store.set("state", key, {"json": {
        "question": "Did you say 'slight spire' or 'Slay the Spire'?", "status": "open",
        "kind": "question", "origin": "live", "resolve_via": "ask him", "salience": 0.9,
        "first_seen": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - 600)),
        "cites": []}}, writer="test")
    store.set("state", ANSWERED_KEY, {"json": ANSWERED}, writer="test")
    assert key not in [k for k, _r in pursuit.asked_rows(store, now=now)]
