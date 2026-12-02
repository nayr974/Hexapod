"""BRIEF 728: IT TELLS WHAT IT HAS (landing A of the redesign of what it brings up,
`docs/research/what-it-brings-up-design-2026-12-01.md` 3.2 and 7 row A).

Every unprompted line was built by one frame, "say the one thing you have been
meaning to say ... this note of your own", in the second person on his session,
and the model turned it onto him ("you were going to say something about Alec").
A topic's note led with its QUESTION and put what the robot found after it, so
research that answered a question was spoken as the question; and the raise's
recall was queried with the directive's own text, never with what the line was
about.

Each test here failed on the code before 728 (`4dc27f418`):

1. the frame for a raise holds no second-person sentence and not the words
   "meaning to say";
2. a told ground is worded as his telling with its day, a camera ground as the
   camera's account;
3. a topic with a sourced detail yields a note that leads with the detail and
   holds no question mark;
4. the raise's recall query is the note, and a told line on the subject is in
   the frame;
5. a `tell` item's frame forbids a closing question and an `ask` item's keeps it.

Fixture text only; the store is a tmp one.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import re
import time
from zoneinfo import ZoneInfo

import pytest
from brain.social import l4
from brain.social import submit as submit_mod
from brain.store import Store
from mind.common import DEFAULT_TZ

from .test_social_l4 import SESSION, _SubmitEngine, words_kwargs

#: A sentence in the second person: "you" or "your" outside a quotation. The
#: frame may name the pronoun it is to speak to him with (“you”), and the
#: note is the robot's own data, so both are taken out before the search.
_SECOND = re.compile(r"\byou(?:r|rs|rself)?\b", re.I)


def _second_person(text: str, *, note: str = "") -> list[str]:
    body = text.replace(note, " ") if note else text
    body = re.sub(r"“[^”]*”", " ", body)
    body = re.sub(r'"[^"]*"', " ", body)
    return [s for s in re.split(r"(?<=[.;:!?])\s+|\n", body) if _SECOND.search(s)]


def _day(ts: str) -> str:
    at = dt.datetime.fromisoformat(str(ts).replace("Z", "+00:00")).astimezone(
        ZoneInfo(DEFAULT_TZ))
    return f"{at:%A} {at.day} {at:%B}"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as s:
        yield s


NOTE = "The lamp on the shelf has been switched to a warmer bulb since last week"


# ------------------------------------------------ 1. no second person, no "meaning to say"


@pytest.mark.parametrize("origin", ["topic", "goal", "notice", "connect", "loom",
                                    "curiosity", "intention", ""])
def test_the_frame_for_a_raise_holds_no_second_person_sentence(origin):
    """The frame and the directive, as a raise is sent: the system position and
    the instruction that stands where a person's turn would be."""
    frame = l4.words_frame(subject="lamp", origin=origin, why="gate", note=NOTE,
                           store_key="curiosity.lamp", raised_today=2, unanswered=1,
                           topic_turn=True)
    sent = frame + "\n" + l4.directive_for(origin)
    assert "meaning to say" not in sent
    assert _second_person(sent, note=NOTE) == []
    #: The two outs and the bound's words stay.
    assert "STAY_SILENT" in frame and "INSTEAD" in frame


def test_the_empty_want_frame_and_the_retry_are_first_person_too():
    frame = l4.words_frame(subject="", origin="", why="")
    retry = l4.RETRY_FRAME.format(reason=l4.RETRY_WORDS[l4.UNSPEAKABLE_UNSUPPORTED])
    assert "meaning to say" not in frame + retry
    assert _second_person(frame) == [] and _second_person(retry) == []


def test_the_afterthought_keeps_its_own_frame():
    """'for every origin except afterthoughts'."""
    frame = l4.words_frame(subject="It closes at six.", origin=l4.AFTERTHOUGHT_ORIGIN,
                           why="addition")
    assert frame.startswith(l4.AFTERTHOUGHT_FRAME.split("{")[0])
    assert l4.directive_for(l4.AFTERTHOUGHT_ORIGIN) == submit_mod.AFTERTHOUGHT_DIRECTIVE


# ------------------------------------------------ 2. grounds worded by their standing


def _his_turn(store, text: str) -> tuple[int, str]:
    tid = store.append("turns", {"session_id": SESSION, "turn_seq": 1, "role": "user",
                                 "text": text, "source": "voice", "speaker": "Ryan"},
                       writer="brain.turn.engine")
    row = store.query("turns", where={"id": int(tid)}, limit=1)[0]
    return int(tid), str(row["ts"])


def test_a_told_ground_is_his_telling_with_its_day(store):
    from mind import telling

    tid, ts = _his_turn(store, "The guitar on the wall is only there for decoration")
    decision = {"origin": "connect", "subject": "the guitar is decoration",
                "candidate_why": f"event 9 met t{tid}: he says the guitar is decoration",
                "event_text": "the guitar is decoration"}
    lines = telling.ground_lines(telling.grounds(store, decision, now=time.time()))
    told = f"he told me on {_day(ts)}: “The guitar on the wall is only there for decoration”"
    assert told in lines
    frame = l4.words_frame(subject=decision["subject"], origin="connect", why="gate",
                           grounds=lines)
    assert "Where it comes from:" in frame and told in frame


def test_a_camera_ground_is_the_cameras_account(store):
    from mind import telling

    decision = {"origin": "notice", "subject": "a notice",
                "event_text": "he raises both arms and stretches", "candidate_why": ""}
    lines = telling.ground_lines(telling.grounds(store, decision, now=time.time()))
    #: BRIEF 741: the seen standing's words.
    assert lines == ["the camera's account, it looked like: "
                     "he raises both arms and stretches"]


def test_a_sourced_detail_is_what_it_read_with_its_source_and_day():
    from mind import telling

    at = time.time() - 86400.0
    g = telling.detail_ground({"text": "nine of the 35 are reversible",
                               "source": "https://scryfall.com/sets/abc", "ts": at})
    day = f"{dt.datetime.fromtimestamp(at, ZoneInfo(DEFAULT_TZ)):%A} " \
          f"{dt.datetime.fromtimestamp(at, ZoneInfo(DEFAULT_TZ)).day} " \
          f"{dt.datetime.fromtimestamp(at, ZoneInfo(DEFAULT_TZ)):%B}"
    assert telling.ground_line(g) == (f"I read (scryfall.com, {day}): "
                                      "nine of the 35 are reversible")
    mine = telling.detail_ground({"text": "the bulb looks warmer", "source": "my reasoning",
                                  "ts": at})
    #: BRIEF 741: the thought standing's words.
    assert telling.ground_line(mine) == "my guess, not confirmed: the bulb looks warmer"


# ------------------------------------------------ 3. a sourced detail leads


def _topic(store, *, details):
    from mind import residents

    key = "curiosity.whether-the-sleeves-are-for-the-new-set"
    now = time.time()
    store.set("state", key, {"json": {
        "question": "Which set are the new sleeves for, and are they all foils?",
        "status": "open", "kind": "question", "origin": "inner_life", "salience": 0.5,
        "work": [{"kind": "detail", "ts": now - 60, "text": d["text"]} for d in details],
        "details": details}}, writer="mind.curiosity")
    return residents.note_for_key(store, key, now=now)


def test_a_topic_with_a_sourced_detail_leads_with_it_and_asks_nothing(store):
    now = time.time()
    note = _topic(store, details=[
        {"text": "the set has 35 cards in its collector booster", "ts": now - 7200,
         "source": "https://example.org/set"},
        {"text": "nine of the 35 are reversible, so a side is chosen per card as he sleeves",
         "ts": now - 600, "source": "https://scryfall.com/sets/abc"}])
    assert note.startswith("nine of the 35 are reversible")
    assert "?" not in note
    assert "Which set are the new sleeves for" not in note


def test_a_topic_with_no_sourced_detail_keeps_its_question(store):
    note = _topic(store, details=[])
    assert note.startswith("Which set are the new sleeves for")


# ------------------------------------------------ 4. recall by the note


def test_the_raise_recall_is_queried_with_the_note_and_its_told_line_is_in_the_frame(store):
    from brain.context.recall import Hit, RecallResult

    tid, ts = _his_turn(store, "they're all foils, every one of them")
    asked: list[str] = []

    async def recall(_store, text, deadline_s=None, **kwargs):
        asked.append(text)
        return RecallResult(hits=(Hit(source_table="turns", source_id=tid,
                                      text="they're all foils, every one of them",
                                      score=0.9, legs=("fts",), ts=ts, role="user",
                                      source="voice", speaker="Ryan"),))

    engine = _SubmitEngine(store, "I looked up your set: nine of the 35 are reversible.")
    engine.recall = recall
    note = "nine of the 35 are reversible, so a side is chosen per card"
    got = asyncio.run(l4.words(engine, store, **words_kwargs(
        store, subject="sleeves", origin="topic", note=note,
        store_key="curiosity.sleeves", form="tell")))
    assert got["admitted"] is True
    assert asked == [note]
    frame = engine.turns[0].system_context or ""
    assert "What I already know about it:" in frame
    assert f"he told me on {_day(ts)}: “they're all foils, every one of them”" in frame
    #: Read once: the run is handed the result and queries nothing again.
    assert getattr(engine.turns[0], "recall_text", None) == note
    assert getattr(engine.turns[0], "recalled", None) is not None


def test_a_raise_with_no_note_reads_no_recall(store):
    asked: list[str] = []

    async def recall(_store, text, deadline_s=None, **kwargs):
        asked.append(text)
        raise AssertionError("no recall without a note")

    engine = _SubmitEngine(store, "Hello.")
    engine.recall = recall
    asyncio.run(l4.words(engine, store, **words_kwargs(store)))
    assert asked == []


# ------------------------------------------------ 5. the form


def test_a_tell_forbids_a_closing_question_and_an_ask_keeps_it():
    tell = l4.words_frame(subject="x", origin="goal", note=NOTE, store_key="k",
                          form="tell")
    ask = l4.words_frame(subject="x", origin="curiosity", note=NOTE, store_key="k",
                         form="ask")
    assert l4.FORM_FRAMES["tell"] in tell and "no question" in l4.FORM_FRAMES["tell"]
    assert l4.FORM_FRAMES["ask"] in ask and "the one question" in l4.FORM_FRAMES["ask"]
    assert l4.FORM_FRAMES["ask"] not in tell and l4.FORM_FRAMES["tell"] not in ask
    assert tell.count("I have something of my own to tell him. Nobody asked for it.") == 1
    #: BRIEF 728b (item 9): an ask is a question for him, never a telling.
    assert ask.count("I have a question of my own to ask him. Nobody asked for it.") == 1
    assert "I have something of my own to tell him" not in ask


def test_the_form_is_set_by_code_from_what_the_item_is(store):
    from mind import telling

    now = time.time()
    _topic(store, details=[{"text": "nine are reversible", "ts": now - 60,
                            "source": "https://scryfall.com/x"}])
    key = "curiosity.whether-the-sleeves-are-for-the-new-set"
    assert telling.form_of(store, {"origin": "topic", "store_key": key}) == "tell"
    assert telling.form_of(store, {"origin": "curiosity", "store_key": key}) == "ask"
    assert telling.form_of(store, {"origin": "goal",
                                   "store_key": "mind.goals.finding:g#1"}) == "tell"
    assert telling.form_of(store, {"origin": "notice"}) == "tell"
    assert telling.form_of(store, {"origin": "loom", "store_key": "curiosity.loom-1"}) == "tell"
    #: A topic whose row is a question and carries no sourced detail is asked.
    store.set("state", "curiosity.what-is-the-lamp", {"json": {
        "question": "What is the lamp for?", "status": "open", "kind": "question",
        "work": [{"kind": "reflection", "ts": now, "text": "a thought"}]}},
        writer="mind.curiosity")
    assert telling.form_of(store, {"origin": "topic",
                                   "store_key": "curiosity.what-is-the-lamp"}) == "ask"
    assert telling.TELL_ASK not in {telling.form_of(store, {"origin": o})
                                    for o in ("goal", "notice", "connect", "topic")}


def test_a_recalled_label_is_not_something_it_knows():
    """The bench's first item: recall's memory family returned the row's kind
    (`note_curiosity`) as its text; that is no line it knows."""
    from brain.context.recall import Hit

    from mind import telling

    hits = (Hit(source_table="ledger", source_id=1, text="note_curiosity", score=1.0,
                legs=("fts",), source="memory"),
            Hit(source_table="turns", source_id=2, text="Yep, cards. Star Trek magic cards.",
                score=1.0, legs=("fts",), role="user", source="voice",
                ts="2026-11-14T18:25:00.000Z"))
    assert [g.standing for g in telling.knows(hits)] == [telling.TOLD]


# ------------------------------------------------ 6. the line after it, in later prompts


WANT = "the lamp on the shelf has a warmer bulb now"


def _bid_row(*, rung: int, said: str = "") -> dict:
    from brain.social import last_bid

    return {"delivered": True, "state": last_bid.STATE_WANT, "want": WANT,
            "at": time.time() - 30.0, "rung": rung, "who": "id:Ryan",
            **({"said": said} if said else {})}


def test_the_self_blocks_just_now_line_is_first_person_and_not_meaning_to_say():
    """Planning's 728 ruling (2): `self_block._just_now` put the old frame back
    into every later prompt ("because you have been meaning to say: ..."),
    which is how the "Alec" line was made."""
    from brain.context import self_block
    from brain.social import last_bid

    for rung, said in ((4, "Hey, the lamp is warmer now."), (2, "")):
        ctx = self_block.Ctx(state={self_block.LAST_BID_KEY: _bid_row(rung=rung, said=said)},
                             now=time.time())
        line = self_block._just_now(ctx)
        if rung in last_bid.SLOT_RUNGS:
            continue
        assert line.startswith("Just now: I said"), line
        assert "meaning to say" not in line and WANT in line
        assert _second_person(line, note=WANT) == [], line


def test_the_kept_acts_reason_line_is_first_person_and_not_meaning_to_say():
    """Planning's 728 ruling (2): `last_bid.reason` (the tail slot after a
    wordless act) said "because you have been meaning to say"."""
    from brain.social import last_bid

    row = _bid_row(rung=sorted(last_bid.SLOT_RUNGS)[0])
    because = last_bid.reason(row)
    line = last_bid.line(row, now=time.time())
    assert line and WANT in line
    for text in (because, line):
        assert "meaning to say" not in text
        assert _second_person(text, note=WANT) == [], text
