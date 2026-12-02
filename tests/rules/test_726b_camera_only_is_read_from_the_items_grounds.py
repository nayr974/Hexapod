"""BRIEF 726b: CAMERA-ONLY IS READ FROM THE ITEM'S GROUNDS, FOR EVERY ORIGIN.

His fourth-time complaint ("the object questions are still very mundane") was
still live after 726. Counted on 728's bench (`bench/728/`): 9 of its 30 items
rest on the camera alone (items 2, 18, 20 to 24, 27, 28) and 726's doors
refused one (item 2), because a notice and a reaction carry no curiosity record
(726 read only records), a loom row was not flagged by provenance (726 read the
question's words), and the word tests misfired both ways ("carried" made item
5 the camera's; `about_body` would shut items 1 and 9).

NOW: an item is camera-only when it carries at least one ground and EVERY
ground has the camera's standing (`telling.SEEN`: a scene event, a notice, a
look's account, a camera's source) -- none is his words, a finding with a
source, or a thought (which rests on something other than the camera). The
grounds are `mind/telling.py`'s, read off the refs the item carries, for every
origin; 726's two doors then apply unchanged, and a camera-only item through
neither is no candidate at `agenda.to_candidate` (its wordless acts are not
the agenda's and are untouched).

The rows are the bench's real rows (`tests/fixtures/726b_bench_rows.json`,
read read-only from gx10-1's store): every curiosity row the items name (its
answer stripped and its status open, as it stood when the bench raised it),
the five goals of items 10 to 14, the turns and the perception rows the items
cite, re-seeded under the ids this store gives them. The crossing is the
production one: `agenda.load`'s first touch, `worth.factor` and
`agenda.to_candidate`, as `MomentTask._agenda_candidates` calls them.
"""

from __future__ import annotations

import asyncio
import json
import pathlib
import time
from typing import Any

import pytest
from brain.mind_loop import ask_worth
from brain.store import Store
from mind.common import iso

from mind import agenda, attention, cooling, goals, telling, worth

FIXTURE = pathlib.Path(__file__).resolve().parents[1] / "fixtures" / "726b_bench_rows.json"
WRITER = "test.726b"
HOUR = 3600.0

#: The brief's count: the nine bench items that rest on the camera alone.
CAMERA_ONLY = (2, 18, 20, 21, 22, 23, 24, 27, 28)
#: The brief's three the word tests misfired on: not the camera's.
NOT_CAMERA = (1, 5, 9)


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "bench-726b.db") as s:
        yield s


@pytest.fixture(scope="module")
def bench() -> dict[str, Any]:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def _set(store, key: str, row: dict[str, Any]) -> None:
    store.set("state", key, {"json": row}, writer=WRITER)


def _seed(store, bench: dict[str, Any]) -> tuple[dict[str, int], dict[str, int]]:
    """The bench's rows into a real store. Returns the turn and ledger ids
    re-seeded: `{old id: new id}`."""
    turn_ids: dict[str, int] = {}
    for old in sorted(bench["turns"], key=int):
        t = bench["turns"][old]
        turn_ids[old] = int(store.append("turns", {
            "session_id": t["session_id"], "role": t["role"], "source": t["source"],
            "text": t["text"]}, writer=WRITER))
    ledger_ids: dict[str, int] = {}
    for old in sorted(bench["ledger"], key=int):
        r = bench["ledger"][old]
        ledger_ids[old] = int(store.append("ledger", {"source": r["source"],
                                                      "json": dict(r["json"])},
                                           writer=WRITER))
    for key, row in bench["curiosity"].items():
        _set(store, key, dict(row))
    found = []
    for goal in bench["goals"]:
        g = dict(goal)
        g["cites"] = [f"t{turn_ids[c[1:]]}" if c[1:] in turn_ids else c
                      for c in g.get("cites") or ()]
        found.append(g)
    _set(store, goals.STATE, {"goals": found})
    #: 711's one Tier B judgement as each record carries it.
    _set(store, worth.STATE, {worth.JOINS_KEY: {
        k: dict(r[worth.JOINS_FIELD]) for k, r in bench["curiosity"].items()
        if isinstance(r.get(worth.JOINS_FIELD), dict)}})
    return turn_ids, ledger_ids


def _item(it: dict[str, Any], turn_ids: dict[str, int],
          ledger_ids: dict[str, int]) -> agenda.Item:
    """A bench item as its writer puts it on the agenda."""
    origin = it["origin"]
    if origin in ("topic", "curiosity"):
        key = it["store_key"]
        return agenda.Item(subject=key, origin=origin, target=it.get("target"),
                           best_moment=agenda.MOMENT_ANY, why=origin, store_key=key,
                           family=key, topic_key=cooling.topic_key(key))
    if origin == "goal":
        return agenda.Item(subject=f"found {it['n']} {it['goal']}", origin="goal",
                           best_moment=agenda.MOMENT_ANY,
                           why=f"you looked something up for {it['title']}",
                           store_key=f"{goals.FINDING_KEY_PREFIX}{it['goal']}#{it['n']}")
    if origin == "connect":
        old = str(it["event"])
        event = (f"t{turn_ids[old[1:]]}" if old.startswith("t")
                 else ledger_ids[old])
        return attention.connect_item(it["thought"], strength=8.0, event_row=event,
                                      met_row=it["meets"])
    if origin == "notice":
        return agenda.Item(subject=it["text"], origin="notice",
                           value_asked=12.0 * float(it["novelty"]),
                           best_moment=agenda.MOMENT_ANY,
                           why=f"What made it new: the nearest thing I saw before was "
                               f"“{it['nearest']}”.",
                           event_id=str(ledger_ids[str(it["ledger_id"])]),
                           event_text=it["text"])
    raise AssertionError(origin)


def _rows(store, items: list[agenda.Item], now: float) -> list[dict[str, Any]]:
    state = agenda.load(store, now=now)
    for item in items:
        agenda.add(state, item, now=now)
    assert agenda.save(store, state)
    #: the first touch (`worth.stamp`) runs in the load, as every reader's
    by_id = {str(r.get("id")): r for r in agenda.load(store, now=now)["items"]}
    return [by_id[item.ident()] for item in items]


def _crossing(store, row: dict[str, Any], now: float):
    """The gate's one crossing, as `MomentTask._agenda_candidates` makes it."""
    return agenda.to_candidate(row, now=now,
                               worth_of=worth.factor(row, worth.read(store), now=now))


def _bench_rows(store, bench, now) -> dict[int, dict[str, Any]]:
    turn_ids, ledger_ids = _seed(store, bench)
    items = [_item(it, turn_ids, ledger_ids) for it in bench["items"]]
    return dict(zip((it["i"] for it in bench["items"]), _rows(store, items, now),
                    strict=True))


# ------------------------------------------------------- the bench's rows


def test_the_nine_camera_only_bench_items_are_no_candidates_for_words(store, bench):
    """Items 18, 20 to 24, 27 and 28 rest on the camera alone and pass neither
    door: no candidate for words. Item 2 still is not. RED before 726b: 726
    refused item 2 only (notices and connects have no record it read; the
    loom rows were not the camera's by their words)."""
    now = time.time()
    rows = _bench_rows(store, bench, now)
    offered = {i for i, row in rows.items() if _crossing(store, row, now) is not None}
    assert not offered & set(CAMERA_ONLY), sorted(offered & set(CAMERA_ONLY))
    for i in CAMERA_ONLY:
        row = rows[i]
        assert row[worth.CAMERA_FIELD] is True, i
        got = worth.factor(row, worth.read(store), now=now)
        assert got is not None and got["camera"] is True and got["door"] == "", (i, got)
        #: NOT LOST: the item stays on the agenda; only words are refused
        assert any(r.get("id") == row["id"] for r in agenda.load(store, now=now)["items"])


def test_items_1_5_and_9_are_not_camera_only_and_are_candidates(store, bench):
    """The word tests misfired both ways: item 5's "carried over" made it the
    camera's (726's regex), and `about_body` reads items 1 and 9 as his body.
    By their grounds none rests on the camera alone (item 1 carries a thought
    on his turns, item 5 carries no ground, item 9 a thought of its own): each
    is a candidate. RED before 726b for item 5."""
    now = time.time()
    rows = _bench_rows(store, bench, now)
    for i in NOT_CAMERA:
        assert rows[i][worth.CAMERA_FIELD] is False, i
        assert _crossing(store, rows[i], now) is not None, i


def test_every_bench_item_is_read_by_its_grounds(store, bench):
    """The whole bench, by origin: exactly the brief's nine are camera-only.
    The grounds are `telling`'s (the same the frame words), read for every
    origin: topics, curiosities and loom rows by their record, goals by the
    finding and the turn it grew from, connects by the event and the turn it
    met, notices by the scene event. RED before 726b."""
    now = time.time()
    rows = _bench_rows(store, bench, now)
    camera = sorted(i for i, row in rows.items() if row.get(worth.CAMERA_FIELD))
    assert camera == list(CAMERA_ONLY)
    #: and the reading is the grounds' own: every one of the nine has grounds,
    #: all of the camera's standing
    for i in CAMERA_ONLY:
        found = telling.all_grounds(store, worth.decision_of(rows[i]))
        assert found and {g.standing for g in found} == {telling.SEEN}, (i, found)


def test_the_word_tests_no_longer_decide_camera_only():
    """726's regex (`_CAMERA`) is gone from the camera-only reading; 723's
    `about_body` stays where 720 and 723 use it (a moment of his body's
    shelf, what a raise quotes)."""
    assert not hasattr(worth, "_CAMERA")
    assert worth.about_body("he leans back with his hand on his face")


# ------------------------------------------------------ the two doors, any origin


def _notice(store, text: str, ledger: dict[str, Any], now: float) -> dict[str, Any]:
    lid = int(store.append("ledger", ledger, writer=WRITER))
    item = agenda.Item(subject=text, origin="notice", value_asked=9.0,
                       best_moment=agenda.MOMENT_ANY, why="What made it new: nothing.",
                       event_id=str(lid), event_text=text)
    return _rows(store, [item], now)[0]


def test_a_notice_of_a_person_arriving_passes_by_the_unusual_door(store):
    """A notice bound to perception's own arrival row (`person.enter`) is the
    camera's, and unusual in full: a candidate. A notice bound to an ordinary
    scene event is not unusual here (381's rule): no candidate."""
    now = time.time()
    came = _notice(store, "Allison came in", {"source": "perception", "json": {
        "event": "person.enter", "key": "id:Allison", "identity": "Allison"}}, now)
    assert came[worth.CAMERA_FIELD] is True
    cand = _crossing(store, came, now)
    assert cand is not None and cand.value > 0.0
    assert cand.meta["worth"]["door"] == worth.DOOR_UNUSUAL
    assert cand.meta["worth"]["door_weight"] == 1.0
    usual = _notice(store, "puts down the pen", {"source": "perception", "json": {
        "event": "sev_event", "kind": "event", "text": "puts down the pen",
        "emitted": True}}, now)
    assert usual[worth.CAMERA_FIELD] is True
    assert _crossing(store, usual, now) is None


def test_a_notice_of_a_thing_new_to_the_room_passes_by_the_unusual_door(store):
    """A notice bound to a glance at a label new to the room (444/448's
    `view.object` curiosity, the memory's own row): unusual in full."""
    now = time.time()
    new = _notice(store, "a model rocket on the shelf", {"source": "memory", "json": {
        "event": "note_curiosity", "kind": worth.KIND_VIEW_OBJECT,
        "key": worth.VIEW_OBJECT_PREFIX + "model_rocket"}}, now)
    assert new[worth.CAMERA_FIELD] is True
    cand = _crossing(store, new, now)
    assert cand is not None and cand.meta["worth"]["door"] == worth.DOOR_UNUSUAL


class _Joins:
    def __init__(self, reply: dict) -> None:
        self.reply = reply
        self.requests: list[Any] = []

    async def complete_json(self, req):
        self.requests.append(req)
        return self.reply


def test_a_notice_that_joins_an_open_topic_of_his_passes(store):
    """THE JOINS DOOR for a notice: the one Tier B question is asked of the
    notice itself (its own words, its own key; a notice has no record), and
    its answer names a held line that is not the camera's -- an open topic on
    his words -- sharing a subject word. Before the answer it is no
    candidate; after, it passes. RED before 726b (a notice was never asked)."""
    now = time.time()
    his = int(store.append("turns", {"session_id": "reachy", "role": "user",
                                     "source": "voice",
                                     "text": "I'm reading a book for the club."},
                           writer=WRITER))
    club = "curiosity.which-book-for-the-club"
    _set(store, club, {"question": "Which book is he reading for the club he mentioned?",
                       "status": "open", "kind": "question", "origin": "live",
                       "salience": 0.9, "first_seen": iso(now - HOUR),
                       "last_touched_ts": now, "cites": [{"table": "turns", "id": his}]})
    row = _notice(store, "puts down the book", {"source": "perception", "json": {
        "event": "sev_event", "kind": "event", "text": "puts down the book",
        "emitted": True}}, now)
    assert row[worth.CAMERA_FIELD] is True
    assert _crossing(store, row, now) is None
    todo = worth.unjoined(store)
    assert (worth.joins_key(row), "puts down the book") in todo, todo
    gw = _Joins({"joins": 2, "line": 1, "why": "the book he is reading for the club"})
    while worth.unjoined(store):
        out = asyncio.run(ask_worth.score_new(store, gw, now=now))
        assert out["scored"] == 1, out
    shown = [str(r.messages[-1]["content"]) for r in gw.requests]
    assert any("puts down the book" in s and "1. Which book is he reading" in s
               for s in shown), shown
    row = next(r for r in agenda.load(store, now=now)["items"] if r["id"] == row["id"])
    cand = _crossing(store, row, now)
    assert cand is not None and cand.meta["worth"]["door"] == worth.DOOR_JOINS
    assert "book" in worth.read(store)[worth.JOINS_KEY][worth.joins_key(row)]["shares"]


def test_a_camera_only_items_wordless_acts_are_not_the_agendas(store):
    """(4) A camera-only item through neither door keeps its wordless acts: the
    agenda offers words only (rung 4, `agenda.RUNG_RAISE`), so refusing the
    item refuses words and nothing else; the look and the antennas are the
    wordless occasion's own candidates (`moment.wordless_candidates`), which
    read no agenda row."""
    from brain.social import moment as moment_mod

    assert agenda.RUNG_RAISE == agenda.RUNG_OBLIGATION == 4
    got = moment_mod.wordless_candidates({"kind": "ambient_gate", "who": "id:Ryan"},
                                         emotion="curious")
    assert got and all(c.lowest_rung < agenda.RUNG_RAISE for c in got)


def test_a_shut_reaction_holds_no_wordless_bid(store, monkeypatch):
    """(4) An ordinary reaction (380) rests on the camera alone; through
    neither door it is no candidate for words, and it does not hold the
    want-less glance back as a due reaction with something to say does
    (380 (3)): its wordless acts go on as they would without it."""
    from brain.mind_loop import say as say_task
    from brain.store import store as store_mod

    from tests.rules.test_367_a_bid_knows_what_caused_it import WHO, _felt, rig

    now = time.time()
    monkeypatch.setattr(store_mod, "utcnow", lambda: iso(now))
    r = rig(store, at=now)
    say_task.offer_reaction(store, "that was a big lift, is the mug alright",
                            event={"ledger_id": 11,
                                   "text": "picks up the blue mug and raises it overhead"},
                            now=now)
    (row,) = [x for x in agenda.load(store, now=now)["items"] if agenda.is_reaction(x)]
    assert row[worth.CAMERA_FIELD] is True
    assert r.task._agenda_candidates({"people": []}, now) == []
    free = r.gate.decide(_felt("music_absent", text="quiet, where there's usually music"),
                         episode="free", present=[WHO])
    assert free["reaction_due"] is False and free["empty_bid_hold"] == 0.0, free
