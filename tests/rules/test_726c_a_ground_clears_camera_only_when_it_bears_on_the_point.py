"""BRIEF 726c: A TOLD OR FOUND GROUND CLEARS CAMERA-ONLY ONLY WHEN IT BEARS
ON THE ITEM'S OWN POINT.

726b read camera-only from the item's grounds and let ANY ground that was not
the camera's clear it. That loosened 726: the typing row ("Is the typing burst
a form or a search box ...") carries one piece resting on his turn 41984
("That wasn't my ticket, so uh I'm not sure."), which says nothing about the
typing, and 726b offered the row again. Planning: "a told or found ground
clears camera-only ONLY when it bears on the item's own point (shares a
subject word with it, as 726 had it for a detail citing his turn); a told line
attached to a camera question about something else leaves it camera-only."

NOW (`worth.camera_alone`, `worth.clears_camera`): an item is camera-only
when it carries at least one ground of the camera's standing and none that
clears it. His words (`told`) and a sourced finding (`found`) clear it only
when they share a subject word (`worth.subject_words`, the JOINS door's
measure) with the item's point (a record's question; else its own words, a
finding its goal's title and what it found). A thought clears it only when it
itself rests on such a ground: a detail whose source names his turns, by
those turns' words; a page line's ref to another curiosity, by that row's told
and found grounds. A thought resting on words of his that cannot be read is
taken as bearing (726's rule); one resting on nothing told or found (its own
reasoning, a reflection) clears nothing. The typing row's own case is in
`test_726_...` (`test_the_typing_rows_piece_on_his_turn_leaves_it_camera_only`).
"""

from __future__ import annotations

import time

import pytest
from brain.store import Store
from mind.common import iso

from mind import telling, worth

WRITER = "test.726c"
HOUR = 3600.0
QUESTION = ("Is the typing burst a form or a search box, given the mouse comes back "
            "inside a minute each time?")
SEEN_DETAIL = {"text": "The scene events show him switching from typing to the mouse again.",
               "source": "scene events, 2:38-2:42pm"}


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "bench-726c.db") as s:
        yield s


def _turn(store, text: str) -> int:
    return int(store.append("turns", {"session_id": "s", "role": "user", "source": "voice",
                                      "text": text}, writer=WRITER))


def _row(*details: dict, **extra) -> dict:
    now = time.time()
    return {"question": QUESTION, "status": "open", "kind": "question", "origin": "live",
            "first_seen": iso(now - HOUR), "last_touched_ts": now,
            "details": [{**d, "ts": now - 60.0} for d in details], **extra}


def test_a_piece_on_his_turn_that_bears_on_the_point_clears_it(store):
    """The counterpart of the typing row: his turn shares a subject word with
    the question ("search box"), so the thought resting on it is not the
    camera's alone."""
    his = _turn(store, "It's the search box on the ticket page, I keep retyping it.")
    rec = _row({"text": "He said it is the search box.", "source": f"turn {his}"}, SEEN_DETAIL)
    assert worth.camera_only(store, rec, "curiosity.x") is False


def test_a_piece_on_his_turn_about_something_else_leaves_it_camera_only(store):
    his = _turn(store, "That wasn't my ticket, so uh I'm not sure.")
    rec = _row({"text": "Not his ticket, so he is adjacent to it.", "source": f"turn {his}"},
               SEEN_DETAIL)
    assert worth.camera_only(store, rec, "curiosity.x") is True


def test_a_cited_turn_clears_only_when_it_bears_on_the_point(store):
    """A record's `cites` of his turn is a told ground: by the same rule."""
    other = _turn(store, "That wasn't my ticket, so uh I'm not sure.")
    rec = _row(SEEN_DETAIL, cites=[{"table": "turns", "id": other}])
    assert worth.camera_only(store, rec, "curiosity.x") is True
    about = _turn(store, "I'm filling in a form for the quarterly report.")
    rec = _row(SEEN_DETAIL, cites=[{"table": "turns", "id": about}])
    assert worth.camera_only(store, rec, "curiosity.x") is False


def test_a_found_detail_clears_only_when_it_bears_on_the_point(store):
    off = {"text": "Mechanical keyboards last about fifty million keystrokes.",
           "source": "https://example.org/keyboards"}
    assert worth.camera_only(store, _row(off, SEEN_DETAIL), "curiosity.x") is True
    on = {"text": "A search box autocompletes after a pause, so typing comes in bursts.",
          "source": "https://example.org/search-ux"}
    #: BRIEF 741b, planning's ruling (a): this row asks about him, and what
    #: its own search read says nothing of what he was doing, so even a
    #: finding on the point leaves an ask the camera's (it was False here).
    assert worth.camera_only(store, _row(on, SEEN_DETAIL), "curiosity.x") is True


def test_a_thought_resting_on_nothing_told_or_found_clears_nothing(store):
    """Its own reasoning shares the question's words but rests on no word of
    his and no finding: the item is still the camera's alone."""
    mine = {"text": "A search form would explain the burst.", "source": "my own reasoning"}
    assert worth.camera_only(store, _row(mine, SEEN_DETAIL), "curiosity.x") is True


def test_a_thought_on_his_words_that_cannot_be_read_is_taken_as_bearing(store):
    """726's rule kept: a piece of his whose words cannot be read clears it."""
    recall = {"text": "He mentioned the form last week.", "source": "recall"}
    assert worth.camera_only(store, _row(recall, SEEN_DETAIL), "curiosity.x") is False


def test_no_seen_ground_is_never_camera_only(store):
    """A ground that clears nothing does not make an item the camera's: one
    resting on its own reasoning alone is not camera-only."""
    mine = {"text": "A search form would explain the burst.", "source": "my own reasoning"}
    assert worth.camera_only(store, _row(mine), "curiosity.x") is False


def test_a_connect_on_his_turn_is_read_against_its_own_words(store):
    """An item with no record (a connect) is read against its own words: his
    turn about something else and a scene event leave it the camera's."""
    other = _turn(store, "That wasn't my ticket, so uh I'm not sure.")
    lid = int(store.append("ledger", {"source": "perception", "json": {
        "event": "sev_event", "text": "takes the small ship from the shelf"}}, writer=WRITER))
    row = {"origin": "connect", "subject": "he takes the small ship from the shelf",
           "event_text": "he takes the small ship from the shelf",
           "why": f"event {lid} met t{other}: he takes the small ship from the shelf"}
    found = telling.all_grounds(store, worth.decision_of(row))
    assert {g.standing for g in found} == {telling.SEEN, telling.TOLD}
    assert worth.camera_of(store, row) is True
    ship = _turn(store, "That small ship is the one I painted.")
    row["why"] = f"event {lid} met t{ship}: he takes the small ship from the shelf"
    assert worth.camera_of(store, row) is False
