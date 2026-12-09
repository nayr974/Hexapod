"""BRIEF 921: THE TELLING FRAME SAYS WHAT HE KNOWS OF THE ITEM IT WORDS.

Live 12-09 17:29:04Z an unprompted line on a subject never raised with him
("Oh, and I was wrong about Against the Day. It wasn't shortlisted for
anything in 2007 ... So the book I admired for its near-miss didn't even
miss.") read as the next remark of a talk they never had, and retracted a view
it never held: the finding corrected a bookseller's blurb, the page held no
position and no line of its own ever said "admired". The frame now carries,
worked out in code from the store (`agenda.stamp_he_knows` at the collect,
`telling.he_knows_of`, worded by `telling.HE_KNOWS_WORDS`):

(i) talked about with him, with the day of the last; (ii) told him before;
(iii) never raised with him, with where it comes from; and (iv) with no view
or line of its own behind it, no past view, liking or mistake of its own,
and the finding's own words on what it corrects.

Every day is derived from the rows the test seeds.
"""

from __future__ import annotations

import time
from typing import Any

import pytest
from brain.social import l4
from brain.store import Store
from mind.common import epoch

from mind import agenda, telling
from tests.rules.live_state import no_live_state_dir  # noqa: F401

WRITER = "test.921"
SESSION = "reachy"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "bench-921.db") as handle:
        yield handle


def _turn(store, role: str, text: str, session: str = SESSION,
          outcome: str = "spoken") -> dict[str, Any]:
    payload: dict[str, Any] = {"session_id": session, "role": role, "text": text,
                               "run_id": f"r-{role}-{time.monotonic_ns()}"}
    if role == "user":
        payload["source"] = "voice"
        payload["speaker"] = "Ryan"
    else:
        payload["speech_outcome"] = outcome
    ident = int(store.append("turns", payload, writer=WRITER))
    return store.query("turns", where={"id": ident}, limit=1)[0]


def _frame(row: dict[str, Any], grounds: list[telling.Ground] = ()) -> str:
    origin = str(row.get("origin") or "")
    return l4.words_frame(subject=str(row["subject"]), origin=origin,
                          grounds=telling.ground_lines(grounds),
                          he_knows=telling.he_knows_lines(row.get(agenda.HE_KNOWS_FIELD),
                                                          origin=origin, grounds=grounds))


def test_an_item_no_talk_of_his_touched_is_never_raised_with_its_source(store):
    """(iii): a news-feed item on a subject with no turn of his and no line of
    its own: never raised, and the frame names the news feed."""
    _turn(store, "user", "Can you turn the music down a little?")
    _turn(store, "assistant", "Turned it down.")
    row = {"id": "feed:1", "origin": "feed", "subject": "the Rosetta comet lander"}
    state = {"items": [row]}
    agenda.stamp_he_knows(store, state, now=time.time())
    assert row.get(agenda.HE_KNOWS_FIELD, {}).get("kind") == telling.NEVER_RAISED
    frame = _frame(row)
    assert "never talked about this" in frame and "the news feed" in frame, frame


def test_a_subject_he_discussed_is_talked_about_with_the_day(store):
    """(i): his turn on the subject; the frame says the day of the last."""
    his = _turn(store, "user", "What do you make of the Mars sample return plan?")
    row = {"id": "found:1", "origin": "found", "subject": "Mars sample return"}
    state = {"items": [row]}
    agenda.stamp_he_knows(store, state, now=time.time())
    stamp = row.get(agenda.HE_KNOWS_FIELD, {})
    assert stamp.get("kind") == telling.TALKED
    day = telling.day_words(epoch(his["ts"]))
    assert f"talked about this subject, last on {day}" in _frame(row)


def _view_page(told: list[str]) -> dict[str, Any]:
    return {"id": "against-the-day", "name": "Against the Day",
            "position": {"state": "revised", "call": "c2", "claim": "now",
                         "told": told, "history": [{"claim": "before"}]}}


def test_a_revised_view_whose_first_form_was_told_is_told_him():
    """(ii): the earlier state's key was told; the revision is told him."""
    row = {"id": "position:1", "origin": "position", "subject": "against-the-day view",
           "store_key": "position.against-the-day"}
    stamp = telling.he_knows_of(row, turns=[], about="Against the Day",
                                page=_view_page(["c1:held"]), rode={})
    assert stamp.get("kind") == telling.TOLD_HIM


def test_a_revised_view_never_told_is_never_raised_and_its_view_first():
    """(iii) for a view: never heard, so its change is its own thinking."""
    row = {"id": "position:1", "origin": "position", "subject": "against-the-day view",
           "store_key": "position.against-the-day"}
    stamp = telling.he_knows_of(row, turns=[], about="Against the Day",
                                page=_view_page([]), rode={})
    assert stamp.get("kind") == telling.NEVER_RAISED
    lines = telling.he_knows_lines(stamp, origin="position")
    assert telling.HE_KNOWS_WORDS[telling.REVISED_UNHEARD] in lines, lines


def test_two_items_in_one_pass_each_get_their_own(store):
    """One collect's pass over two items: each its own kind and frame."""
    _turn(store, "user", "Tell me about the Mars sample return plan again.")
    talked = {"id": "found:1", "origin": "found", "subject": "Mars sample return"}
    never = {"id": "interest:1", "origin": "interest", "subject": "Venetian glassblowing"}
    state = {"items": [talked, never]}
    assert agenda.stamp_he_knows(store, state, now=time.time()) == 2
    kinds = [r.get(agenda.HE_KNOWS_FIELD, {}).get("kind") for r in state["items"]]
    assert kinds == [telling.TALKED, telling.NEVER_RAISED]
    a, b = _frame(talked), _frame(never)
    assert "talked about this subject" in a and "never talked about this" not in a
    assert "never talked about this" in b and "my own reading" in b, b


#: The live item of 17:29:04Z (a39bb0ff69ceb301): origin topic, its one
#: ground finding 9338848 (bookcritics.org), the correction past the cut.
ATD_FINDING = (
    "The prize half of the reception story, and a correction to it. Against the "
    "Day was not shortlisted for any prize in 2007 and won none; the reviews were "
    "split. The claim that it was a finalist for the Rosenthal award came from a "
    "bookseller blurb that copied the line from The Crying of Lot 49's blurb, and "
    "the bookseller blurb was wrong.")


def test_the_against_the_day_frame_names_the_blurb_and_retracts_no_view_of_its_own():
    """(iv): the page holds no position and no line of its own was on it: the
    frame names the bookseller blurb as what was wrong (the finding's own
    words, past the ground's cut) and holds no view of its own to retract."""
    assert len(ATD_FINDING) > telling.GROUND_CHARS
    row = {"id": "a39bb0ff69ceb301", "origin": "topic", "subject": "Against the Day",
           "store_key": "curiosity.about-against-the-day-novel-how-was-against-the"}
    ground = telling.Ground(standing=telling.FOUND, text=ATD_FINDING,
                            source="https://www.bookcritics.org/x")
    row[agenda.HE_KNOWS_FIELD] = telling.he_knows_of(
        row, turns=[], about="Against the Day", note=ATD_FINDING,
        page={"id": "against-the-day", "name": "Against the Day"}, rode={})
    frame = _frame(row, [ground])
    assert "the bookseller blurb was wrong" in frame
    assert telling.HE_KNOWS_WORDS[telling.NO_OWN_PRIOR] in frame
    assert "my own reading (bookcritics.org)" in frame


# ---- the riders (planning, before it lands) ---------------------------------

def test_the_choice_instruction_is_the_frames_last_line_after_what_he_knows():
    """Rider 1: the he_knows lines come BEFORE the choice, and the choice
    (`l4.WORDS_FRAME`, which asks for `SAY:`, `STAY_SILENT` or `INSTEAD:`)
    is the frame's final line. Bench 921 at b3f23dceb, item 3: no `SAY:`."""
    row = {"id": "found:9", "origin": "found", "subject": "octopus arms taste",
           agenda.HE_KNOWS_FIELD: {"kind": telling.NEVER_RAISED, "at": None,
                                   "own_prior": False, "revised": False}}
    frame = _frame(row)
    last = frame.rstrip().splitlines()[-1]
    assert last == l4.WORDS_FRAME.splitlines()[-1], last
    assert frame.index("What he knows of it") < frame.index(l4.WORDS_FRAME)


def test_a_silent_line_of_its_own_on_the_subject_leaves_it_never_raised(store):
    """Rider 2: "told" means heard. A line of its own on the subject whose
    audio never reached the room (silent) is not told and not talked."""
    _turn(store, "user", "Can you turn the music down a little?")
    _turn(store, "assistant", "I read that the Rosetta comet lander woke up again.",
          outcome="silent")
    row = {"id": "feed:2", "origin": "feed", "subject": "the Rosetta comet lander"}
    state = {"items": [row]}
    agenda.stamp_he_knows(store, state, now=time.time())
    assert row.get(agenda.HE_KNOWS_FIELD, {}).get("kind") == telling.NEVER_RAISED
