"""Brief 774: the gist's `interruptible`, confirmed, and a line that checks first.

Decision 341 (Ryan): "I think I would like it to drive some hedging in the
robot's unprompted speaking, guiding it to check if I'm free before asking a
question out of the blue. If not, it holds the question. However, as with
everthing this shouldn't be a hard rule or a explicit script it reads".

STEP 1: `moment.interruptible_reading` is `occupied` or `free` only when two
consecutive gists agree and the newer is inside `GIST_MAX_AGE_S`; else
`unknown`. STEP 3: on a line it starts, an `occupied` reading, or `unknown`
with the activity desk, eating or talking, puts ONE ground in the telling
frame (the camera's account, and how old), and L4 gains `FIRST:`: a short
check line of its own, spoken, the want NOT spent; his yes offers the want
first, his "not now" holds it (one miss, cooled once). A `FIRST` line holding
the question or the item is refused once.
"""

from __future__ import annotations

import asyncio
import datetime as _dt
import time

import pytest
from brain.context.blocks import GIST_MAX_AGE_S
from brain.social import l4, last_bid, moment, perform, rows
from brain.store import Store
from brain.turn import gates

from mind import agenda, cooling, engagement, telling

SESSION = "reachy"
WHO = "id:Ryan"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def _iso(at: float) -> str:
    return _dt.datetime.fromtimestamp(at, _dt.UTC).isoformat()


def _gist(at: float, value, activity: str = "desk", ok: bool = True) -> dict:
    return {"event": "gist_call", "ok": ok, "ts": _iso(at), "interruptible": value,
            "activity_confirmed": activity}


def _seed_gists(store, *gists: dict) -> None:
    """Oldest first, as perception writes them."""
    for g in gists:
        store.append("ledger", {"source": "perception", "json": g},
                     writer="perception.gist")


# ================================================================ step 1


def test_ONE_OCCUPIED_GIST_MOVES_NOTHING_TWO_DO():
    now = 10_000.0
    one = moment.interruptible_reading(_gist(now - 5, 0.1), _gist(now - 65, 0.9), now=now)
    assert one == rows.INTERRUPTIBLE_UNKNOWN
    alone = moment.interruptible_reading(_gist(now - 5, 0.1), None, now=now)
    assert alone == rows.INTERRUPTIBLE_UNKNOWN
    two = moment.interruptible_reading(_gist(now - 5, 0.1), _gist(now - 65, 0.2), now=now)
    assert two == rows.INTERRUPTIBLE_OCCUPIED
    free = moment.interruptible_reading(_gist(now - 5, 0.9), _gist(now - 65, 0.8), now=now)
    assert free == rows.INTERRUPTIBLE_FREE
    #: a call that failed between them breaks the pair
    broken = moment.interruptible_reading(_gist(now - 5, 0.1, ok=False),
                                          _gist(now - 65, 0.1), now=now)
    assert broken == rows.INTERRUPTIBLE_UNKNOWN


def test_A_STALE_PAIR_IS_UNKNOWN():
    now = 10_000.0
    newer_at = now - GIST_MAX_AGE_S - 1.0
    stale = moment.interruptible_reading(_gist(newer_at, 0.1), _gist(newer_at - 60, 0.1),
                                         now=now)
    assert stale == rows.INTERRUPTIBLE_UNKNOWN
    fresh = moment.interruptible_reading(_gist(newer_at + 2, 0.1),
                                         _gist(newer_at - 60, 0.1), now=now)
    assert fresh == rows.INTERRUPTIBLE_OCCUPIED


def test_THE_READING_IS_TAKEN_FROM_THE_TWO_NEWEST_GIST_ROWS(store):
    now = time.time()
    _seed_gists(store, _gist(now - 125, 0.9), _gist(now - 65, 0.1), _gist(now - 5, 0.1))
    got = moment.recent_gists(store)
    assert len(got) == 2
    assert moment.interruptible_reading(got[0], got[1], now=now) == \
        rows.INTERRUPTIBLE_OCCUPIED


# ================================================================ step 3: the ground


def test_THE_BUSY_GROUND_IS_THE_CAMERAS_ACCOUNT_WITH_ITS_AGE():
    now = 10_000.0
    occupied = perform.busy_ground([_gist(now - 70, 0.1, "idle"), _gist(now - 130, 0.2)],
                                   now=now)
    assert occupied.startswith(telling.STANDING_WORDS[telling.SEEN] + ": ")
    assert "occupied" in occupied and "a minute ago" in occupied
    desk = perform.busy_ground([_gist(now - 5, 0.5, "desk"), _gist(now - 65, 0.6)], now=now)
    assert desk == f"{telling.STANDING_WORDS[telling.SEEN]}: he was busy at his desk (just now)"
    assert telling.standing_of_line(desk) == telling.SEEN
    assert perform.busy_ground([_gist(now - 5, 0.5, "idle"), _gist(now - 65, 0.6)],
                               now=now) == ""
    assert perform.busy_ground([_gist(now - 5, 0.9, "desk"), _gist(now - 65, 0.8)],
                               now=now) == "", "a confirmed free reading carries no ground"


def test_THE_FRAME_STATES_THE_GROUND_AND_OFFERS_FIRST_WITH_NO_WORDING():
    ground = f"{telling.STANDING_WORDS[telling.SEEN]}: he was busy at his desk (just now)"
    frame = l4.words_frame(subject="the window", origin="becoming", busy=ground)
    assert ground in frame and "FIRST:" in frame and "whether he has a moment" in frame
    assert "“" not in l4.BUSY_FRAME, "the check's wording is the robot's own"
    plain = l4.words_frame(subject="the window", origin="becoming")
    assert "FIRST:" not in plain and ground not in plain


def _decision(store, *, at: float, origin: str = "becoming") -> dict:
    item = agenda.Item(subject="the window", origin=origin, target=None, why=origin)
    state = agenda.load(store, now=at)
    agenda.add(state, item, now=at)
    assert agenda.save(store, state)
    return {"act": True, "rung": rows.RUNG_WORDS, "agenda_id": item.ident(),
            "origin": origin, "subject": "the window", "why": origin, "who": WHO}


def _perform(store, decision, *, at: float, in_conversation: bool = False) -> dict:
    return asyncio.run(perform.perform(decision, store=store, answerer=None,
                                       speech_enabled=True, now=at,
                                       in_conversation=in_conversation))


def _words(monkeypatch, reply: dict) -> list[dict]:
    calls: list[dict] = []

    async def words(engine, store, **kw):
        calls.append(kw)
        return dict(reply)

    monkeypatch.setattr(l4, "words", words)
    return calls


def test_THE_FRAME_CARRIES_THE_BUSY_GROUND_ONLY_ON_A_LINE_IT_STARTS(store, monkeypatch):
    at = time.time()
    _seed_gists(store, _gist(at - 65, 0.1), _gist(at - 5, 0.1))
    calls = _words(monkeypatch, {"admitted": True, "reason": "stay_silent",
                                 "outcome": "silent", "run_id": "r-1"})
    _perform(store, _decision(store, at=at), at=at)
    assert calls and calls[-1]["busy"].startswith(telling.STANDING_WORDS[telling.SEEN])

    _perform(store, _decision(store, at=at, origin=l4.AFTERTHOUGHT_ORIGIN), at=at)
    assert calls[-1]["busy"] == "", "an afterthought is not a line it starts"
    _perform(store, _decision(store, at=at), at=at, in_conversation=True)
    assert calls[-1]["busy"] == "", "inside his conversation with it he is not interrupted"


# ================================================================ step 3: FIRST


def _first(monkeypatch, run_id: str = "r-first") -> None:
    _words(monkeypatch, {"admitted": True, "reason": l4.OUTCOME_FIRST,
                         "outcome": l4.OUTCOME_FIRST, "kind": l4.OUTCOME_FIRST,
                         "text": "Have you got a moment?", "run_id": run_id})


def _his_turn(store, text: str, *, run_id: str) -> float:
    store.append("turns", {"session_id": SESSION, "role": "user", "text": text,
                           "speaker": "speaker_1", "source": "voice", "run_id": run_id},
                 writer="brain.turn.engine")
    got = store.query("turns", where={"run_id": run_id, "role": "user"}, limit=1)
    from brain.context.blocks import as_epoch

    return float(as_epoch(got[0]["ts"]))


def _raised(store, ident: str) -> bool:
    return ident in (agenda.load(store).get("raised") or {})


def test_FIRST_LEAVES_THE_WANT_DUE(store, monkeypatch):
    at = time.time()
    _first(monkeypatch)
    decision = _decision(store, at=at)
    out = _perform(store, decision, at=at)
    assert out["performed"] is False and out["heard"] is True
    assert out["act"]["delivered"] is True, "the check line was heard"
    assert not _raised(store, decision["agenda_id"]), "the want was spent by a check"
    row = last_bid.read(store)
    assert row["state"] == last_bid.STATE_FIRST and row["want"] == "the window"
    assert row["run_id"] == "r-first"
    pending = agenda.load(store).get(cooling.PENDING_KEY) or []
    assert [p.get("first") for p in pending] == [True], "no reply must cool it"


def test_HIS_YEAH_OFFERS_THE_WANT_NEXT(store, monkeypatch):
    at = time.time()
    _first(monkeypatch)
    decision = _decision(store, at=at)
    _perform(store, decision, at=at)
    heard_at = _his_turn(store, "yeah", run_id="r-his")
    text, _rec = last_bid.block(store, now=heard_at)
    assert "the window" in text and "first thing I bring up" in text
    assert "Have you got a moment?" in text
    assert last_bid.take_up_run(store, "r-his", session_id=SESSION) is True
    assert _raised(store, decision["agenda_id"]), "offered at his yes, so spent"
    assert last_bid.block(store, now=heard_at)[0] == "", "offered once"
    robot = {"first": True, "end": heard_at - 1.0}
    assert engagement.move_for(text="yeah", families=(), robot=robot,
                               start=heard_at)[0] == engagement.NEUTRAL


def test_HIS_NOT_NOW_HOLDS_THE_WANT_AS_ONE_MISS(store, monkeypatch):
    at = time.time()
    _first(monkeypatch)
    decision = _decision(store, at=at)
    _perform(store, decision, at=at)
    heard_at = _his_turn(store, "not now", run_id="r-his")
    assert last_bid.take_up_run(store, "r-his", session_id=SESSION) is True
    assert not _raised(store, decision["agenda_id"]), "not now spends nothing"
    robot = {"first": True, "end": heard_at - 1.0}
    move, why, _t, _p = engagement.move_for(text="not now", families=(), robot=robot,
                                            start=heard_at)
    assert (move, why) == (engagement.MISS, engagement.WHY_FIRST_HELD), "one miss, not zero"
    state = agenda.load(store)
    settled = cooling.settle(store, state, now=at + cooling.WINDOW_S + 1.0)
    assert [s["event"] for s in settled] == [cooling.EVENT_COOLED]
    assert settled[0]["unanswered"] == 1


def test_THE_CHECK_LINES_RUN_REACHES_THE_TALKS_LEVEL(store):
    assert engagement.FIRST_ROW_KEY == last_bid.STATE_KEY
    assert engagement.FIRST_STATE == last_bid.STATE_FIRST


def test_A_FIRST_LINE_HOLDING_THE_QUESTION_IS_REFUSED():
    note = "How did the Berlin trip go?"
    assert l4.first_holds_item("Got a moment? How did Berlin go?", note=note) == \
        l4.UNSPEAKABLE_FIRST_HOLDS_ITEM
    assert l4.first_holds_item("Have you got a moment for a quick question?",
                               note=note) == ""
    assert l4.UNSPEAKABLE_FIRST_HOLDS_ITEM in l4.RETRY_REASONS, "refused once, asked again"


def test_THE_HOLD_STRIPS_FIRST_AND_HOLDS_THE_LINE_TO_ITS_OWN_RULE():
    hold = gates.RemarkHold(speak=l4.speakable, check=l4.check_run)
    hold.run_id = "r-hold-774"
    l4._CONTEXT["r-hold-774"] = {"subject": "berlin trip",
                                 "note": "How did the Berlin trip go?", "why": "",
                                 "cause": "", "who": WHO, "greeting": False}
    try:
        hold.feed("FIRST: Got a minute? How was Berlin?")
        assert hold.flush() == ("", False), "a check holding the question is not spoken"
        assert gates.first_cued("r-hold-774")
    finally:
        l4._forget_run("r-hold-774")
    hold = gates.RemarkHold(speak=l4.speakable, check=l4.check_run)
    hold.run_id = "r-hold-774b"
    l4._CONTEXT["r-hold-774b"] = {"subject": "berlin trip",
                                  "note": "How did the Berlin trip go?", "why": "",
                                  "cause": "", "who": WHO, "greeting": False}
    try:
        hold.feed("FIRST: Have you got a moment?")
        assert hold.flush() == ("Have you got a moment?", False)
    finally:
        l4._forget_run("r-hold-774b")
