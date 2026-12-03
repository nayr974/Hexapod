"""BRIEF 733 (A): a question it could not resolve, whose only ground is a phrase
it does not understand, is not asked of him as a riddle.

`personality.md` section 8 (how it reaches speech). Live 2026-12-02 15:11:14Z
(turn 48955): "Hey Ryan, quick one. I've been chewing over a print job labeled
"designed for C" and I can't land it. ... Who's C?"; Ryan: "I literally have no
idea what you're talking about."

THE READ (gx10-1, read-only). The phrase entered as ROOM SPEECH: turn 47706,
2026-11-30 22:09:46Z, `source=overheard`, "This one is designed for C." (with
"Cards won't they be too fat?" and "Three more plates to print."). An inner
pass wrote it into a fact (ledger 8004854, "standing": "thought") and a
question; the question it asked him, `curiosity.was-that-c-a-person-or-the-
key-on-your-keyboard` (8016864, origin live, no cites), carried NO ground of
his and NO source: its two details are the resolver's own verdicts that
nothing settles it (8031888 "Both readings are still unsupported ...",
8065145 "Neither candidate I was handed holds up ..."), sourced to its own
recall and an empty web search. The note it was raised with (social.act
8252070, want) was that failure text, and the overheard turn it came from was
nowhere in the frame.

This morning's three good lines each had what it lacked: Michael Caine's
question a finding read at theguardian.com (8204148), Jon Funk's topic a
finding it fetched (7618929) on a name heard from him, the cucumber dressing
the night's note on his own turns. So the test is that difference: an ask
whose grounds hold nothing of his and no source, and whose findings are only
"I could not settle it", is not asked; the overheard turn a quoted phrase came
from is a ground, with its day, so a line that asks says where it came from;
and the failure text is never the note.

DOUBLES ONLY: a real `Store` under tmp_path. Every arm was seen to fail on
148346f34 except those marked PIN.
"""

from __future__ import annotations

import copy
import time

import pytest
from brain.store import Store

from mind import pursuit, residents, telling

KEY = "curiosity.was-that-c-a-person-or-the-key-on-your-keyboard"
DETAIL_1 = ("Both readings are still unsupported and I now know why I cannot settle it: "
            "the shuffler is for Magic sleeves, and the only C in his card life is the C in "
            "Commander, a format he has never named to me. Neither the keyboard C row nor a "
            "person is a source.")
DETAIL_2 = ("Neither candidate I was handed holds up. A keyboard key makes no sense in "
            "\"designed for C\" attached to a print job, and there is no C-person anywhere in "
            "my record of this house. The web turned up nothing for \"designed for C\" as a "
            "print label. The strongest remaining reading is that C names whatever the plate "
            "is a holder or a part for -- but that is inference from his hobby, not a source.")
OVERHEARD = "This one is designed for C."


def _row(now: float) -> dict:
    """The row as it stood at the raise (state, read on gx10-1), open."""
    return {
        "question": "Was that C a person, or the key on your keyboard?",
        "why": "inner_life", "status": "open", "kind": "question", "origin": "live",
        "resolve_via": "ask him", "salience": 0.99,
        "first_seen": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - 86400)),
        "thought": ("Whether \"designed for C\" was a person's name or the letter C on a "
                    "keyboard, since he built a mechanical keyboard in mid-November."),
        "work": [{"kind": "detail", "pass": "1", "ts": now - 80000, "text": DETAIL_1},
                 {"kind": "detail", "pass": "2", "ts": now - 40000, "text": DETAIL_2}],
        "details": [
            {"text": DETAIL_1, "ts": now - 80000,
             "source": "recall Ryan page depth=rows (the shuffler row, turn 47764)"},
            {"text": DETAIL_2, "ts": now - 40000,
             "source": "recall Ryan-page rows; web_search \"designed for C\" 3D print "
                       "(nothing); Bambu H2D docs"}],
    }


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "bench-733a.db") as handle:
        yield handle


def _put(store, key: str, row: dict) -> None:
    store.set("state", key, {"json": row}, writer="test")


def _overheard(store, text: str = OVERHEARD) -> int:
    return store.append("turns", {"session_id": "reachy", "role": "user", "text": text,
                                  "source": "overheard", "speaker": "speaker_1",
                                  "run_id": None}, writer="test")


# ---------------------------------------------- (1) not asked as a riddle


def test_an_ask_with_nothing_of_his_and_only_its_own_failure_is_not_asked(store):
    """RED on 148346f34: the asked route offered it (live: raised 15:11:09Z)."""
    now = time.time()
    _put(store, KEY, _row(now))
    assert telling.unplaced(store, _row(now))
    assert KEY not in [k for k, _r in pursuit.asked_rows(store, now=now)]


def test_the_failure_text_is_not_the_note(store):
    """An item whose note is the resolver's failure text is not a telling:
    the note is the question. RED on 148346f34: the note led with "Neither
    candidate I was handed holds up" (8252070's want)."""
    now = time.time()
    _put(store, KEY, _row(now))
    note = residents.note_for_key(store, KEY, now=now)
    assert "holds up" not in note and "still unsupported" not in note, note
    assert "Was that C a person" in note
    assert telling.sourced_details(_row(now), now=now) == []


@pytest.mark.parametrize("text,unresolved", [
    (DETAIL_1, True), (DETAIL_2, True),
    ("His stage work was confined to his 1953 apprenticeship at Horsham.", False),
    ("The only other public Jon Funk in BC is a Wushu BC banquet photo on Facebook.", False),
])
def test_the_resolvers_failure_reads_as_unresolved(text, unresolved):
    assert telling.unresolved(text) is unresolved


# --------------------------------- (2) if asked, it says where the phrase came from


def test_the_overheard_turn_a_quoted_phrase_came_from_is_a_ground_with_its_day(store):
    """The phrase is traced to the turn that holds it, overheard, with its
    day: a line that asks can place it for him. RED on 148346f34: the row's
    grounds were its own two verdicts."""
    now = time.time()
    turn_id = _overheard(store)
    row = _row(now)
    _put(store, KEY, row)
    found = telling.record_grounds(store, row, now=now)
    heard = [g for g in found if g.standing == telling.OVERHEARD]
    assert heard and heard[0].text == OVERHEARD and heard[0].ref == f"turn:{turn_id}"
    line = telling.ground_line(heard[0])
    #: BRIEF 741: the overheard standing's words.
    assert line.startswith("I overheard, not said to me, on ") and OVERHEARD in line, line
    assert telling.day_words(heard[0].at) in line
    assert not telling.unplaced(store, row)
    #: BRIEF 758 (his word, reversing 741 (4)): placed, on overheard speech
    #: alone, and raised, worded as overheard (`l4.OVERHEARD_FRAME`).
    assert telling.overheard_only(store, row, now=now)
    assert KEY in [k for k, _r in pursuit.asked_rows(store, now=now)]


def test_a_turn_that_does_not_hold_the_phrase_is_no_ground(store):
    """PIN: a turn sharing a word is not the phrase's source."""
    now = time.time()
    _overheard(store, "Designed by someone else entirely, for Allison.")
    assert not [g for g in telling.record_grounds(store, _row(now), now=now)
                if g.standing == telling.OVERHEARD]


# -------------------------------------------- what the three good lines had


def test_a_question_with_a_finding_it_read_is_still_asked(store):
    """PIN (Michael Caine, 14:56:31Z): a finding with a URL is a source."""
    now = time.time()
    row = copy.deepcopy(_row(now))
    row["question"] = "Did you ever see Michael Caine on stage, or just on film?"
    row["thought"] = "Did you ever see Michael Caine live, or only on film?"
    row["details"] = [{"text": "His stage work was confined to his 1953 apprenticeship at "
                               "Horsham.", "ts": now - 1000,
                       "source": "https://www.theguardian.com/film/2026/dec/01/obituary"}]
    _put(store, "curiosity.did-you-ever-see-michael-caine-on-stage-1e409870", row)
    assert not telling.unplaced(store, row)
    assert "curiosity.did-you-ever-see-michael-caine-on-stage-1e409870" in [
        k for k, _r in pursuit.asked_rows(store, now=now)]


def test_a_question_on_a_turn_of_his_is_still_asked(store):
    """PIN: a cite of his turn is a ground of his, whatever its findings say."""
    now = time.time()
    turn_id = store.append("turns", {"session_id": "reachy", "role": "user",
                                     "text": "This one is designed for C.", "source": "voice",
                                     "speaker": "Ryan", "run_id": "r1"}, writer="test")
    row = {**_row(now), "cites": [{"table": "turns", "id": turn_id}]}
    assert not telling.unplaced(store, row)
