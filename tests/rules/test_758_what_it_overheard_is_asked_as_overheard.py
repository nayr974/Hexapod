"""BRIEF 758: A QUESTION ON SOMETHING OVERHEARD IS ASKED, AS OVERHEARD.

His words, 2026-12-02, reversing planning's ruling in 741 (4): "A question
resting on something overheard can be asked, but it should know that it wasn't
part of a conversation and that it overheard it."

737's chain: overheard 47706 ("three more plates to print") became "he said"
in a thought-fact, and 48955 asked him about it as his; he: "I literally have
no idea what you're talking about." So the item is raised again, priced as a
thought (0.6), and its wording is held in code: the frame says it overheard,
when, and that it was not said to it; the line must say it overheard; "you
said / told me / mentioned" on what only an overheard ground holds is refused
once and asked again. 733's unplaced rule stands.

Each test fails on d49fc9185.
"""

from __future__ import annotations

import time

import pytest
from brain.social import l4
from brain.store import Store

from mind import agenda, pursuit, telling, worth

KEY = "curiosity.are-the-three-plates-for-the-card-shuffler"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as s:
        yield s


def _turn(store, text, source):
    return store.append("turns", {"session_id": "reachy", "role": "user", "text": text,
                                  "source": source, "speaker": "speaker_1",
                                  "run_id": None}, writer="test")


def _question(now, cites):
    return {"question": "Are the three plates for the card shuffler?",
            "why": "inner_life", "status": "open", "kind": "question", "origin": "live",
            "resolve_via": "ask him", "salience": 0.9,
            "first_seen": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - 600)),
            "cites": [{"table": "turns", "id": i} for i in cites]}


def _lines(store, row):
    return telling.ground_lines(telling.record_grounds(store, row))


def test_an_overheard_only_ask_is_raised_and_its_line_says_it_overheard(store):
    now = time.time()
    heard = _turn(store, "Three more plates to print.", "overheard")
    row = _question(now, [heard])
    store.set("state", KEY, {"json": row}, writer="test")
    #: Raised, as any ask.
    assert KEY in [k for k, _r in pursuit.asked_rows(store, now=now)]
    #: Priced with a thought's consequence, whatever its kind.
    assert worth.ground_of(store, row, KEY) == worth.HEARD_GROUND
    assert agenda.consequence({worth.GROUND_FIELD: worth.HEARD_GROUND,
                               worth.KIND_FIELD: "event"}) == 0.6
    #: The frame says it overheard, when, and not to it.
    lines = _lines(store, row)
    frame = l4.words_frame(subject="plates", origin="curiosity", why="gate",
                           note=row["question"], store_key=KEY, grounds=lines, form="ask")
    day = telling.day_words(telling.record_grounds(store, row)[0].at)
    assert l4.OVERHEARD_FRAME.format(when=f" on {day}") in frame
    assert "was not part of a talk with me" in frame
    #: The line must say so.
    held = l4.held_lines(lines)
    assert l4.overheard_said("What are the three plates for?", l4.heard_lines(lines), held,
                             alone=True) == l4.UNSPEAKABLE_OVERHEARD
    assert l4.overheard_said("I overheard you mention three more plates to print the "
                             "other day. What are they for?", l4.heard_lines(lines), held,
                             alone=True) == ""


def test_you_said_from_an_overheard_ground_is_refused_once_and_asked_again(store):
    now = time.time()
    heard = _turn(store, "Three more plates to print.", "overheard")
    lines = _lines(store, _question(now, [heard]))
    run = "run-758"
    l4._note_context(run, {"note": "Are the three plates for the card shuffler?"},
                     held=l4.held_lines(lines), seen=[],
                     heard=(l4.heard_lines(lines), l4.overheard_alone(lines)))
    try:
        reason = l4.precheck_run(run, "You said three more plates to print. For what?")
    finally:
        l4._forget_run(run)
    assert reason == l4.UNSPEAKABLE_OVERHEARD
    assert reason in l4.RETRY_REASONS


def test_a_told_ground_beside_may_be_said_as_his_and_the_overheard_may_not(store):
    now = time.time()
    heard = _turn(store, "Three more plates to print.", "overheard")
    his = _turn(store, "I'm printing plates for the shuffler.", "voice")
    lines = _lines(store, _question(now, [heard, his]))
    assert not l4.overheard_alone(lines)
    heard_l, held = l4.heard_lines(lines), l4.held_lines(lines)
    assert l4.overheard_said("You said you're printing plates for the shuffler. Done yet?",
                             heard_l, held) == ""
    assert l4.overheard_said("You said three more plates to print.", heard_l, held) \
        == l4.UNSPEAKABLE_OVERHEARD


def test_the_unplaced_rule_still_stands(store):
    """733: nothing of his, no source and only a failure text is not raised."""
    now = time.time()
    row = dict(_question(now, []), details=[
        {"text": "Both readings are still unsupported and I now know why I cannot "
                 "settle it", "source": "my recall", "ts": now - 60}])
    store.set("state", KEY, {"json": row}, writer="test")
    assert KEY not in [k for k, _r in pursuit.asked_rows(store, now=now)]
