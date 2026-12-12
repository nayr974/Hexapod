"""BRIEF 947a, the parts of design 3.1 Part A that need no join.

ITEM 1: one answer per thing per exchange. The miner's occasions are told
apart by the exchange (its first turn id, the 20-minute gap rule of 946's
exchange), never by the line: ten lines about one thing in one exchange
write one receipt and one opinion step; a new exchange is a new occasion; an
exchange split across two scans is still one.

ITEM 5: a row does not drift. The first wording stays the label; a later
wording of the same key goes to a bounded `said_as`, display only.
"""

from __future__ import annotations

import datetime as dt
import time

import pytest
from brain.mind_loop.loop import MindConfig
from brain.store import Store

from mind import becoming, taste

NOW = time.time()
SESSION = MindConfig().session_id
KEY = taste.CONCEPT_PREFIX + "jazz"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "taste947a.db") as handle:
        yield handle


def turn(store, role: str, text: str, *, at: float, voiced: bool = False) -> int:
    turn_id = store.append("turns", {"session_id": SESSION, "role": role, "text": text},
                           writer="test")
    #: the store stamps `ts` itself; the exchange's gaps are the test's own.
    store._conn.execute("UPDATE turns SET ts = ? WHERE id = ?",
                        (dt.datetime.fromtimestamp(at, dt.UTC).isoformat(), turn_id))
    store._conn.commit()
    if voiced:
        store.set_speech_outcome(turn_id, outcome="spoken", spoken_ms=1200, chunks=3,
                                 writer="test")
    return turn_id


def exchange(store, *, at: float, lines: int) -> None:
    turn(store, "user", "what do you make of jazz?", at=at)
    for n in range(lines):
        turn(store, "assistant", f"I really like jazz, that is my take number {n}.",
             at=at + 10 * (n + 1), voiced=True)


def likes_jazz(text, candidates):
    return taste.Verdict(target="jazz", polarity=1, sincere=True, kind="topic",
                         answer="likes")


def mine(store, *, limit: int = taste.VERDICT_BATCH) -> dict:
    return taste.tick(store, NOW, session_id=SESSION, classify=likes_jazz, limit=limit)


def jazz(store) -> dict:
    return taste.load(store)["targets"][KEY]


def stance(store) -> float:
    return becoming.opinions_load(store)["opinions"]["jazz"]["stance"]


# --------------------------------------------------------------- item 1

def test_ten_lines_about_one_thing_in_one_exchange_are_one_occasion(store):
    exchange(store, at=NOW - 3600, lines=10)
    got = mine(store)
    assert len(jazz(store)["receipts"]) == 1
    assert stance(store) == pytest.approx(taste.VERDICT_MAG)   # one step, not ten
    assert got["same_occasion"] == 9


def test_a_new_exchange_after_the_gap_is_a_new_occasion(store):
    exchange(store, at=NOW - 7200, lines=3)
    exchange(store, at=NOW - 3600, lines=3)          # an hour on: over the 20-minute gap
    mine(store)
    assert len(jazz(store)["receipts"]) == 2
    assert len(jazz(store)[taste.EXCHANGES]) == 2


def test_an_exchange_split_across_two_scans_is_still_one_occasion(store):
    exchange(store, at=NOW - 3600, lines=6)
    mine(store, limit=3)
    mine(store, limit=3)
    assert len(jazz(store)["receipts"]) == 1
    assert stance(store) == pytest.approx(taste.VERDICT_MAG)


def test_the_shadow_row_says_which_lines_were_the_same_occasion(store):
    exchange(store, at=NOW - 3600, lines=3)
    mine(store)
    rows = [r["json"] for r in store.query("ledger", where={"source": "taste"})
            if r["json"].get("event") == "verdict_shadow"]
    assert [r["same_occasion"] for r in rows] == [False, True, True]
    assert len({r["exchange"] for r in rows}) == 1


def test_the_exchange_starts_after_the_last_gap(store):
    from mind import taste_origin

    turn(store, "user", "old talk", at=NOW - 5000)
    first = turn(store, "user", "a new talk", at=NOW - 600)
    turn(store, "user", "[inner life; private] a mull", at=NOW - 590)
    last = turn(store, "assistant", "I like it", at=NOW - 580)
    assert taste_origin.exchange_start(store, session_id=SESSION, ref=last) == first
    assert taste_origin.exchange_start(store, session_id=SESSION, ref=None) is None


# --------------------------------------------------------------- item 5

def test_a_concept_row_keeps_its_first_wording_and_says_the_later_ones():
    state = taste.empty_state()
    for label in ("Bing Bong, in", "bing bong in", "BING BONG IN", "bing bong in"):
        taste.note_concept(state, "bing bong in", now_date="d", felt=0.7,
                           moment_id=label, label=label)
    row = state["targets"][taste.CONCEPT_PREFIX + "bing bong in"]
    assert row["label"] == "Bing Bong, in"
    assert row[taste.SAID_AS] == ["BING BONG IN", "bing bong in"]


def test_a_plain_row_keeps_its_first_wording_and_said_as_is_bounded():
    state = taste.empty_state()
    taste.note(state, "rain", "topic", 0.7, "verdict", now=NOW, label="rain")
    for n in range(taste.SAID_AS_MAX + 4):
        taste.note(state, "rain", "topic", 0.7, "verdict", now=NOW, label=f"Rain {n}")
    row = state["targets"]["rain"]
    assert row["label"] == "rain"
    assert len(row[taste.SAID_AS]) == taste.SAID_AS_MAX
    assert row[taste.SAID_AS][-1] == f"Rain {taste.SAID_AS_MAX + 3}"
