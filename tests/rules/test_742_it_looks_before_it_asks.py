"""BRIEF 742: LOOK BEFORE ASKING (design `docs/research/what-it-brings-up-design-
2026-12-01.md` 3.7 and section 7 row E; 737's proposal 2).

737's sleeves chain: the robot asked "I've been wondering what set was worth
that much trouble" (turn 48165, 12-01 18:29Z) after he had told it, on the live
session, "All those magic cards I talked to you about" (47967) and "Double
sleeving the whole set!" (48069, 17:16Z); his reply was "You know the answer to
this, Robot." (48166). Nothing read his turns before asking.

Each test fails on d49fc9185:

1. the sleeves case: his told line on the subject is in the item's `knows`, the
   form is `tell_ask`, and the frame says what he said; the curiosity row is
   not closed;
2. an ask with nothing known stays an ask, priced as a cold ask;
3. no store read on the loop: the look runs in the agenda's collect, and the
   gate's pricing of the looked row reads nothing.

Fixture rows are the live rows' words (gx10-1, read-only, 2026-12-03).
"""

from __future__ import annotations

import time

import pytest
from brain.social import l4
from brain.store import Store

from mind import agenda, interests, prices, telling

WRITER = "test"
SESSION = "reachy"
SLEEVES_KEY = "curiosity.the-sleeves-at-the-desk-on-nov-20-quiet-d23a48e8"
SLEEVES = {
    "question": ("the sleeves at the desk on Nov 20 | quiet_settled — he was sorting "
                 "sleeves and scissors five days after the dust complaint and it went "
                 "unremarked, so ask once whether the matte ones behaved or whether he'd "
                 "switched, rather than saying \"the newest batch\""),
    "topic": "the sleeves at the desk on Nov 20",
    "why": "inner_life idea", "status": "open", "kind": "question", "origin": "live",
}
LAMP_KEY = "curiosity.which-bulb-is-in-the-hall-lamp"
LAMP = {"question": "Which bulb is in the hall lamp?", "topic": "the hall lamp bulb",
        "status": "open", "kind": "question", "origin": "live"}


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as s:
        yield s


def _turn(store, role, text, *, source=None):
    payload = {"session_id": SESSION, "role": role, "text": text, "run_id": "r742"}
    if source:
        payload["source"] = source
    if role == "assistant":
        payload["speech_outcome"] = "spoken"
    return int(store.append("turns", payload, writer=WRITER))


def _seed_sleeves(store, now):
    _turn(store, "user", "You misread it, it was a box of dragon shield card protectors, "
                         "but it wasn't the game.", source="voice")
    _turn(store, "user", "All those magic cards I talked to you about.", source="voice")
    _turn(store, "assistant", "I've been thinking about those Star Trek cards you're "
                              "sleeving — matte Dragon Shields. Are you doing the "
                              "whole set or just the foils?")
    told = _turn(store, "user", "Double sleeving the whole set!", source="web")
    #: The live interests row's entry (12-03): "Dragon Shield Sleeves", active.
    state = interests.empty_state()
    interests.touch(state, "Dragon Shield Sleeves", source=interests.SOURCE_THEME,
                    ref=f"turn:{told}", now=now)
    store.set("state", interests.STATE, {"json": state}, writer=WRITER)
    store.set("state", SLEEVES_KEY, {"json": dict(SLEEVES)}, writer=WRITER)
    return told


def _item(store, key, subject, now, origin="topic", work=2):
    state = agenda.load(store, now=now)
    item = agenda.Item(subject=subject, origin=origin, store_key=key, work=work)
    agenda.add(state, item, now=now)
    agenda.save(store, state)
    return item.ident()


def _row(store, ident):
    return next(r for r in store.get("state", agenda.STATE)["json"]["items"]
                if r["id"] == ident)


def test_the_sleeves_question_he_answered_becomes_a_tell_ask_that_says_what_he_said(store):
    now = time.time()
    told = _seed_sleeves(store, now)
    ident = _item(store, SLEEVES_KEY, SLEEVES_KEY, now)
    before = store.get("state", SLEEVES_KEY)["json"]
    agenda.collect(store, now=now + 1, writers=())
    decision = {"origin": "topic", "store_key": SLEEVES_KEY, "agenda_id": ident}
    assert telling.form_of(store, decision, now=now) == "tell_ask"
    row = _row(store, ident)
    assert row[agenda.FORM_FIELD] == telling.TELL_ASK, row
    refs = [k["ref"] for k in row[agenda.KNOWS_FIELD]]
    assert f"turn:{told}" in refs
    assert row[agenda.KNOWS_FIELD][0]["standing"] == telling.TOLD
    lines = telling.ground_lines(telling.grounds(store, decision, now=now))
    assert any(line.startswith("he told me") and "Double sleeving the whole set!" in line
               for line in lines), lines
    frame = l4.words_frame(subject="sleeves", origin="topic", why="gate",
                           note=SLEEVES["question"], store_key=SLEEVES_KEY,
                           grounds=lines, form=telling.form_of(store, decision, now=now))
    assert "Double sleeving the whole set!" in frame
    assert l4.FORM_FRAMES[l4.TELL_ASK_FORM] in frame
    #: The overlap with what he said makes it less new.
    assert row[agenda.NEW_FIELD] < 1.0
    #: Preparation never closes a question (the collect's own 711 stamp,
    #: `ask_kind`, is not the look's).
    after = store.get("state", SLEEVES_KEY)["json"]
    assert after["status"] == "open" and after["question"] == before["question"]
    assert not any(k.startswith("resolved") for k in after)


def test_an_ask_with_nothing_known_stays_an_ask(store):
    now = time.time()
    _seed_sleeves(store, now)
    store.set("state", LAMP_KEY, {"json": dict(LAMP)}, writer=WRITER)
    ident = _item(store, LAMP_KEY, LAMP_KEY, now, origin="curiosity", work=0)
    agenda.collect(store, now=now + 1, writers=())
    row = _row(store, ident)
    assert row[agenda.FORM_FIELD] == telling.ASK
    assert row[agenda.KNOWS_FIELD] == []
    decision = {"origin": "curiosity", "store_key": LAMP_KEY, "agenda_id": ident}
    assert telling.form_of(store, decision, now=now) == telling.ASK
    #: Still a cold ask, at the cold-ask base.
    item = agenda.from_row(row)
    assert agenda.cold_ask(row)
    value, terms = agenda.priced(item, row, prices.DEFAULTS)
    assert "cold_ask" in terms and terms.get("new", 1.0) == 1.0


def test_the_look_is_the_collects_and_the_gates_pricing_reads_nothing(store, monkeypatch):
    now = time.time()
    _seed_sleeves(store, now)
    ident = _item(store, SLEEVES_KEY, SLEEVES_KEY, now)
    calls = []
    real = telling.look
    monkeypatch.setattr(telling, "look", lambda *a, **k: calls.append(1) or real(*a, **k))
    agenda.collect(store, now=now + 1, writers=())
    assert calls, "the collect did not look"
    row = _row(store, ident)

    def boom(*_a, **_k):
        raise AssertionError("a look on the loop")

    monkeypatch.setattr(telling, "look", boom)
    candidate = agenda.to_candidate(row, now=now + 2, prices=prices.DEFAULTS)
    assert candidate is not None
    assert candidate.meta["price"]["new"] == row[agenda.NEW_FIELD]
