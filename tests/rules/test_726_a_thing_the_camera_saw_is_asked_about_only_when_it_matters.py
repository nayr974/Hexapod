"""BRIEF 726: a thing the camera saw is asked about only when it matters.

Ryan, 2026-12-01: "The object questions are still very mundane: "Ryan, quick
question. Where does the white phone go when you carry it out of my sight?"
and "You've been typing and reaching for the mouse in bursts for a while now.
... Is that a form you're filling out or a search box you're arguing."" His
fourth report of the kind.

THE TRACE (gx10-1, read-only): both lines were agenda curiosities raised
unprompted -- `curiosity.is-the-typing-burst-a-form-or-a-search-6d49e02b`
(an inner-life WONDER on scene events, 2026-11-25T20:00:14Z, raised as a topic
2026-12-01T17:57:26Z, act 8088534) and
`curiosity.about-talking-phone-where-the-white-phone-he-pic` (a gap line the
page writer put on the page a seen activity made, armed 2026-11-30T11:08:18Z,
raised 18:08:14Z, act 8090234). Each was kinded "a thing" (no shelf), and the
one Tier B question scored each "plainly builds on" (2) something unrelated:
an MTG goal and a letter-C topic. 711's worth was x1.40 and x1.43.

The rows below are those rows as they stood at the raise (his answers
stripped), the page as it stood, his turn 41984 re-seeded under the id the
store gives it. Real `Store`; the agenda's load and the gate's one crossing
(`MomentTask._agenda_candidates`), the Tier B joins (`ask_worth.score_new`)
and the answer judgement (`AnswerJudge.judge`) are the production ones, with
the model calls scripted.
"""

from __future__ import annotations

import asyncio
import time
from typing import Any

import pytest
from brain.mind_loop import ask_worth
from brain.social import moment as moment_mod
from brain.social import sight_close
from brain.store import Store
from mind.common import iso

from mind import agenda, cooling, curiosity, page_cards, worth
from tests.rules.test_725_a_question_he_has_answered_is_closed import (
    SESSION,
    Gateway,
    _his,
    _judge,
    _raise,
)

HOUR = 3600.0

TYPING_KEY = "curiosity.is-the-typing-burst-a-form-or-a-search-6d49e02b"
TYPING_Q = ("Is the typing burst a form or a search box, given the mouse comes back inside "
            "a minute each time?")
#: The row's three details, verbatim, sources as written (the first's turn id
#: is re-seeded: `{his}`).
TYPING_DETAILS = (
    ("He's now said the December conditional-logic decision is \"not my ticket\", so the "
     "thing he's been typing-and-clicking at is work he's adjacent to rather than owning; "
     "the mouse-return pattern is probably not a form he's personally accountable for.",
     "turn {his}"),
    ("The scene events at 2:38pm show him switching from typing to the mouse again, the "
     "same short typing-then-mouse loop as earlier, so it holds as text being typed in "
     "bursts rather than long-form work.", "scene events, 2:38-2:42pm"),
    ("At 3:08pm he raised his right arm while his hand stayed near the mouse and his gaze "
     "went left, so the arm raise is not a mouse gesture and not a keyboard one; the hand "
     "shuffle I keep describing is punctuated by reaches that go somewhere I can't see.",
     "scene events plus live frame, 3:08pm"),
)
#: Turn 41984, verbatim.
HIS_41984 = "That wasn't my ticket, so uh I'm not sure."
TYPING_JOINS = {"score": 2, "why": "The question directly addresses the goal to find out if "
                "Ryan is playing MTG and what format, using the observed mouse behavior as "
                "evidence.", "at": 1796089885.937}

PAGE_ID = "activity-talking-phone"
PHONE_KEY = "curiosity.about-talking-phone-where-the-white-phone-he-pic"
PHONE_Q = ("About talking phone: Where the white phone he picks up goes when he carries it "
           "out of frame.")
PHONE_LINE = "Where the white phone he picks up goes when he carries it out of frame?"
PHONE_JOINS = {"score": 2, "why": "It directly addresses the open topic regarding the "
               "misinterpretation of the letter 'C' as a keyboard key versus a person.",
               "at": 1796147260.217}
THREE_KEY = "curiosity.about-talking-phone-does-the-three-phones-mentio"
THREE_Q = ("About talking phone: Does the 'three phones' mention refer to his own devices or "
           "Allison's?")
THREE_LINE = "Does the 'three phones' mention refer to his own devices or Allison's?"
CONTENT_KEY = "curiosity.about-talking-phone-what-content-he-reads-or-typ"
#: The page as it stood (mind.page.activity-talking-phone, 12-01 10:57Z).
PAGE = {
    "id": PAGE_ID, "name": PAGE_ID, "kind": "person",
    "known": [
        {"id": "kdcec97b4", "text": "I recorded myself singing for an assignment using a "
         "phone and keyboard.", "standing": "told",
         "refs": ["fact.activity-talking-phone.state.asked-someone-was-talking-on-a-phone-an-"
                  "50a3157f", "curiosity.someone-was-talking-on-a-phone-and-using-a-keybo"
                  "#answer"]},
        {"id": "kadb0b18b", "text": "I found him holding a small black object at the desk with "
         "headphones.", "standing": "found",
         "refs": ["curiosity.ryan-was-holding-a-small-black-rectangular-objec"]},
        {"id": "k7df6a4d8", "text": "He stated his phone fell into a trap beside his bed and "
         "serves as his alarm.", "standing": "told", "refs": ["t44421", "t44422"]},
        {"id": "k54e61739", "text": "He clarified that a boom arm holds the microphone for "
         "meetings.", "standing": "told",
         "refs": ["fact.ryan.state.asked-whether-the-boom-arm-is-for-the-d-6ca5500f"]},
    ],
    "missing": ["Who he speaks to on the phone?",
                "What content he reads or types on his phone?", PHONE_LINE],
    "unsure": [{"text": THREE_LINE,
                "refs": ["curiosity.about-activity-talking-phone-the-purpose-of-the",
                         "curiosity.was-the-three-phones-he-confirmed-about-e23448ec"]}],
    "asks": {
        "k64321a0a": {"key": CONTENT_KEY, "route": "search",
                      "line": "What content he reads or types on his phone?",
                      "question": "About talking phone: What content he reads or types on his "
                                  "phone?", "status": "open", "n": 1},
        "k68323548": {"key": PHONE_KEY, "route": "search", "line": PHONE_LINE,
                      "question": PHONE_Q.rstrip(".") + "?", "status": "open", "n": 1},
        "k4b0ea4b4": {"key": THREE_KEY, "route": "search", "line": THREE_LINE,
                      "question": THREE_Q, "status": "open", "n": 2},
    },
}
WRITER = "test.726"


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "bench-726.db") as s:
        yield s


def _set(store, key: str, row: dict[str, Any]) -> None:
    store.set("state", key, {"json": row}, writer=WRITER)


def _his_turn(store, text: str) -> int:
    return int(store.append("turns", {"session_id": SESSION, "role": "user",
                                      "source": "voice", "text": text}, writer=WRITER))


def _typing(store, now: float, *, his_piece: bool = True) -> None:
    """BRIEF 726b: `his_piece=False` is the row on its two camera pieces
    alone; with the piece on his turn 41984 it is not camera-only (a thought
    resting on his words is a ground that is not the camera's)."""
    his = _his_turn(store, HIS_41984)
    details = TYPING_DETAILS if his_piece else TYPING_DETAILS[1:]
    _set(store, TYPING_KEY, {
        "question": TYPING_Q, "topic": None, "why": "inner_life", "status": "open",
        "kind": "question", "origin": "live", "ephemeral": False, "salience": 0.783,
        "first_seen": iso(now - 6 * 86400.0), "last_touched_ts": now - 60.0,
        "details": [{"text": t, "source": s.format(his=his), "ts": now - HOUR}
                    for t, s in details],
        worth.KIND_FIELD: worth.THING, worth.JOINS_FIELD: dict(TYPING_JOINS)})


def _phone(store, now: float) -> None:
    _set(store, page_key(), dict(PAGE))
    for key, question in ((PHONE_KEY, PHONE_Q), (THREE_KEY, THREE_Q)):
        _set(store, key, {
            "question": question, "about": PAGE_ID, "resolve_via": "asked",
            "salience": 0.947, "status": "open", "ephemeral": False, "kind": "question",
            "origin": "page", "created_at": iso(now - 31 * HOUR),
            "last_touched_ts": now - 60.0, worth.KIND_FIELD: worth.THING,
            **({worth.JOINS_FIELD: dict(PHONE_JOINS)} if key == PHONE_KEY else {})})


def page_key() -> str:
    from mind import pages

    return pages.page_key(PAGE_ID)


def _joins(store, entries: dict[str, dict[str, Any]]) -> None:
    state = worth.read(store)
    state[worth.JOINS_KEY] = {**dict(state.get(worth.JOINS_KEY) or {}), **entries}
    _set(store, worth.STATE, state)


def _put(store, key: str, question: str, now: float) -> None:
    item = agenda.Item(subject=key, origin="topic", best_moment=agenda.MOMENT_ANY,
                       why="topic", store_key=key, family=key,
                       topic_key=cooling.topic_key(question))
    state = agenda.load(store, now=now)
    agenda.add(state, item, now=now)
    assert agenda.save(store, state)


def _candidates(store, now: float) -> dict[str, Any]:
    """What the gate is offered, through the real crossing."""
    clock = [0.0]
    moment = moment_mod.Moment(store, clock=lambda: clock[0], wall=lambda: now)
    task = moment_mod.MomentTask(store, moment, clock=lambda: clock[0])
    return {c.meta["store_key"]: c for c in task._agenda_candidates({"people": []}, 0.0)}


def _item_row(store, key: str, now: float) -> dict[str, Any]:
    return next(r for r in agenda.load(store, now=now)["items"] if r.get("store_key") == key)


# ------------------------------------------------- the two rows he heard


def test_the_white_phone_and_the_typing_rows_are_no_candidates_for_speech(store):
    """His two lines, from their rows: each rests on the camera alone, its
    Tier B "join" named nothing it holds, and neither is unusual here. RED
    before 726: both were offered to the gate (8.40 and 18.03 there).

    BRIEF 726b: camera-only is read from the grounds. The typing row as it
    stood carries a piece on his turn 41984 ("not my ticket"): a thought
    resting on his words, so that row is NOT camera-only and is offered; on
    its two camera pieces alone it is shut."""
    now = time.time()
    _typing(store, now, his_piece=False)
    _phone(store, now)
    _joins(store, {TYPING_KEY: dict(TYPING_JOINS), PHONE_KEY: dict(PHONE_JOINS)})
    _put(store, TYPING_KEY, TYPING_Q, now)
    _put(store, PHONE_KEY, PHONE_Q, now)
    offered = _candidates(store, now)
    assert TYPING_KEY not in offered and PHONE_KEY not in offered, sorted(offered)
    #: NOT LOST: both stay on the agenda and stay open thoughts
    for key in (TYPING_KEY, PHONE_KEY):
        row = _item_row(store, key, now)
        assert row[worth.CAMERA_FIELD] is True
        #: no origin exempts a camera-only row from the check of what it saw
        assert row[worth.EYES_FIELD] is True
        assert curiosity.is_open(store.get("state", key)["json"])
        got = worth.factor(row, worth.read(store), now=now)
        assert got["camera"] is True and got["door"] == "" and got["product"] == 0.0


def test_the_typing_row_with_his_turns_piece_is_not_camera_only(store):
    """BRIEF 726b: the typing row as it stood, with its piece on his turn: a
    ground that is not the camera's, so not camera-only and offered as any
    curiosity is (711's worth)."""
    now = time.time()
    _typing(store, now)
    _put(store, TYPING_KEY, TYPING_Q, now)
    row = _item_row(store, TYPING_KEY, now)
    assert row[worth.CAMERA_FIELD] is False
    assert TYPING_KEY in _candidates(store, now)


def test_a_page_row_built_from_a_seen_activity_is_camera_only(store):
    """Ruling (2): by provenance, not origin. The white-phone gap was written
    with no refs on the page a seen activity made: the camera's. The page's
    "three phones" line cites rows of his words: not the camera's. RED before
    726 (`page` was exempt from the check of what it saw)."""
    now = time.time()
    _phone(store, now)
    phone = store.get("state", PHONE_KEY)["json"]
    three = store.get("state", THREE_KEY)["json"]
    assert worth.camera_only(store, phone, PHONE_KEY) is True
    assert worth.camera_only(store, three, THREE_KEY) is False
    #: a person page's gap with no camera in it is not the camera's
    _set(store, "mind.page.alec", {"id": "alec", "name": "Alec", "kind": "person",
                                   "missing": ["How does Alec define the 'bit'?"],
                                   "asks": {"k1": {"key": "curiosity.alec-bit",
                                                   "line": "How does Alec define the 'bit'?"}}})
    alec = {"question": "About Alec: How does Alec define the 'bit'?", "origin": "page",
            "about": "alec", "status": "open"}
    assert worth.camera_only(store, alec, "curiosity.alec-bit") is False


# ------------------------------------------------------------- the doors


def test_a_camera_only_row_that_joins_an_open_topic_is_a_candidate(store):
    """THE JOINS DOOR (ruling 3): the Tier B answer names a held line that is
    not the camera's, sharing a subject word with the question. The typing
    row, with an open question of his words about the search form at work.
    The judgement is shown no camera-only open row (the white phone is not
    something it holds). RED before 726."""
    now = time.time()
    _typing(store, now, his_piece=False)
    _phone(store, now)
    work = "curiosity.the-search-form-at-work"
    _set(store, work, {"question": "Is the search form he fills in at work the conservation "
                                   "complaints system he said Alec reviews?",
                       "status": "open", "kind": "question", "origin": "live",
                       "salience": 0.99, "first_seen": iso(now - HOUR),
                       "last_touched_ts": now})
    _joins(store, {TYPING_KEY: dict(TYPING_JOINS)})
    _put(store, TYPING_KEY, TYPING_Q, now)
    assert TYPING_KEY not in _candidates(store, now)
    gw = _Joins({"joins": 2, "line": 1, "why": "the search form he fills in at work"})
    out = asyncio.run(ask_worth.score_new(store, gw, now=now))
    assert out["scored"] == 1
    shown = str(gw.requests[0].messages[-1]["content"])
    assert "1. Is the search form he fills in at work" in shown
    assert "white phone" not in shown
    offered = _candidates(store, now)
    assert TYPING_KEY in offered and offered[TYPING_KEY].value > 0.0
    got = offered[TYPING_KEY].meta["worth"]
    assert got["door"] == worth.DOOR_JOINS
    assert set(worth.read(store)[worth.JOINS_KEY][TYPING_KEY]["shares"]) >= {"search", "form"}


def test_the_tier_b_score_alone_opens_no_door(store):
    """Its "joins 2" naming no held line, or one sharing no subject word
    (the MTG goal), opens nothing."""
    now = time.time()
    _typing(store, now, his_piece=False)
    _put(store, TYPING_KEY, TYPING_Q, now)
    worth.note_joins(store, TYPING_KEY, 2, TYPING_JOINS["why"], now=now,
                     held="Find out if Ryan is playing MTG and what format", question=TYPING_Q)
    assert TYPING_KEY not in _candidates(store, now)


def test_a_first_ever_sighting_of_a_new_thing_is_a_candidate(store):
    """THE UNUSUAL DOOR: a glance at a label new to the room (444/448's
    rule) passes at full weight; a seen activity by its own history in the
    what-is-usual ledger (one sighting, 1.0; ten, 0.1). RED before 726 (no
    door is read)."""
    now = time.time()
    rocket = worth.VIEW_OBJECT_PREFIX + "model_rocket"
    _set(store, rocket, {"question": "Something new to the room: a model rocket on the "
                                     "shelf. What is it, and what is it for?",
                         "status": "open", "kind": worth.KIND_VIEW_OBJECT, "origin": "live",
                         "salience": 0.7, "first_seen": iso(now - HOUR),
                         "last_touched_ts": now})
    _put(store, rocket, "a model rocket", now)
    offered = _candidates(store, now)
    assert rocket in offered and offered[rocket].value > 0.0
    got = offered[rocket].meta["worth"]
    assert got["camera"] is True and got["door"] == worth.DOOR_UNUSUAL
    assert got["door_weight"] == 1.0
    from mind import seen_activity

    act = {"question": "Ryan was juggling for the first time I've seen. What was that about?",
           "origin": seen_activity.MINT_ORIGIN, "about": "activity-juggling",
           "status": "open"}
    _set(store, seen_activity.LEDGER_STATE, {"activities": {"juggling@wkdy:10": {
        "phrase": "juggling", "count": 1, "first_seen": now - 60.0, "last_seen": now}}})
    assert worth.unusual_of(store, act, "curiosity.juggling") == 1.0
    _set(store, seen_activity.LEDGER_STATE, {"activities": {"juggling@wkdy:10": {
        "phrase": "juggling", "count": 10, "first_seen": now - 9 * 86400.0,
        "last_seen": now}}})
    assert worth.unusual_of(store, act, "curiosity.juggling") == pytest.approx(0.1)


def test_a_thing_he_said_is_asked_about_as_today(store):
    """Curiosity about his words is untouched: no door, 711's worth as
    before. RED before 726 only in that the reading did not exist."""
    now = time.time()
    said = "curiosity.what-is-he-printing"
    his = _his_turn(store, "There are three more plates to print.")
    question = "What is he printing, given he said there are three more plates?"
    _set(store, said, {"question": question, "status": "open", "kind": "question",
                       "origin": "live", "salience": 0.8,
                       "first_seen": iso(now - HOUR), "last_touched_ts": now,
                       "cites": [{"table": "turns", "id": his}]})
    _put(store, said, question, now)
    offered = _candidates(store, now)
    got = offered[said].meta["worth"]
    assert got["camera"] is False and got["door"] is None and got["door_weight"] == 1.0
    assert got["product"] == pytest.approx(got["shelf"] * got["joins"] * got["standing"])


# ------------------------------------------- ruling (1): his premise-denial


def test_his_premise_denial_closes_the_row_lowers_the_kind_and_closes_the_sighting(store):
    """12-01 18:08: the raise, then "I don't have a white phone, I only have a
    black phone." It closed as ANSWERED and counted a WIN for "a thing"
    (ask_worth.learned 8090087), and the page's gap line stood. Now: closed,
    a brush-off for the kind, the gap line retired (not deleted), and the
    sighting closed by 720's route. RED before 726."""
    now = time.time()
    _phone(store, now)
    line = "Ryan, quick question. Where does the white phone go when you carry it out of my sight?"
    at = _raise(store, PHONE_KEY, line, "r0cd2c5999db8")

    def judged(req):
        content = str(req.messages[-1]["content"])
        voiced = [int(ln.split(".", 1)[0]) for ln in content.splitlines()
                  if ln[:1].isdigit() and "white phone" in ln]
        return {"answered": voiced, "settled": [], "denied": voiced}

    heard = "I don't have a white phone, I only have a black phone."
    row = _his(store, _judge(store, Gateway(judged)), heard,
               "Oh, right. My mistake. I'll ask about the black one instead, then.",
               "r0d2cd10cc364")
    assert row.get("denied") == [PHONE_KEY], row
    record = store.get("state", PHONE_KEY)["json"]
    assert record["status"] == "resolved"
    assert record[worth.DENIED_FIELD]["turn"] == row["turn"]
    agenda.collect(store, now=at + cooling.WINDOW_S + 1.0)
    stand = worth.standing(worth.read(store), worth.THING)
    assert stand["losses"] == 1.0 and stand["wins"] == 0.0, stand
    page = store.get("state", page_key())["json"]
    assert PHONE_LINE not in page["missing"]
    assert [r["text"] for r in page[page_cards.RETIRED_FIELD]] == [PHONE_LINE]
    assert page["asks"]["k68323548"]["status"] == page_cards.RETIRED_FIELD
    #: the writer never writes it back
    card, _counts, _notes = page_cards._read(page, {"missing": [PHONE_LINE, "Who else?"]}, [])
    assert card["missing"] == ["Who else?"]
    closed = sight_close.reads(store, session_id=SESSION)
    assert {"white", "phone"} & set(closed["stems"]), closed


def test_a_denial_in_words_the_correction_rule_misses_still_closes_the_sighting(store):
    """12-01 05:45: "The toy airplane is not a toy airplane, it's a rocket,
    remember?" -- 720's correction words miss it; the judgement's denial
    closes it. RED before 726."""
    now = time.time()
    key = "curiosity.what-is-the-toy-airplane-for"
    _set(store, key, {"question": "What is the toy airplane on the shelf for?",
                      "status": "open", "kind": "question", "origin": "live",
                      "salience": 0.8, "first_seen": iso(now - HOUR),
                      "last_touched_ts": now, worth.KIND_FIELD: worth.THING})
    _raise(store, key, "I still don't know what the toy airplane is for. It's been on the "
           "shelf every night and you've never once touched it.", "r-line")

    def judged(req):
        content = str(req.messages[-1]["content"])
        voiced = [int(ln.split(".", 1)[0]) for ln in content.splitlines()
                  if ln[:1].isdigit() and "airplane" in ln]
        return {"answered": voiced, "settled": [], "denied": voiced}

    _his(store, _judge(store, Gateway(judged)), "I think we already went over some of these. "
         "The toy airplane is not a toy airplane, it's a rocket, remember?", "Right, a rocket.",
         "r-his")
    closed = sight_close.reads(store, session_id=SESSION)
    assert "airplane" in set(closed["stems"]), closed


class _Joins:
    def __init__(self, reply: dict) -> None:
        self.reply = reply
        self.requests: list[Any] = []

    async def complete_json(self, req):
        self.requests.append(req)
        return self.reply
