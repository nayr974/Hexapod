"""BRIEF 728b (2), ITEM 12 of bench/728: a goal finding's note named the goal
by its TITLE ("What I found out for clarify the 'Regina' reference: ..."),
which had lost whose reference it was; the goal's own `subject` ("the 'Regina'
reference in Ryan's rebuke") carried it. The note names the goal by its subject.
Red on `ecb7b319b`. Fixture text is the store's goal row; the store is a tmp one.
"""

from __future__ import annotations

import time

import pytest
from brain.social import l4
from brain.store import Store
from mind.common import epoch

from mind import goals

from .test_728b_three_wrong_lines import _bench_item


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as s:
        yield s


# ------------------------------------------------------------ (2) item 12


#: The goal row as the store holds it (gx10-1, read-only, 2026-12-02), cut to
#: what a finding's note reads.
REGINA_FINDING = (
    "No known fictional AI or robot named Regina is a plausible reference: searches "
    "turn up only character.ai chatbots of Regina George and a 2020 low-budget film "
    "\"R.E.G.I.N.A. I Am\", neither a household name. Better fit: Reachy Mini is sold "
    "by Pollen Robotics with a magnetic \"Crown\" sold in an NFC Accessory Pack that "
    "snaps on and switches the robot to a new character, and Regina is literally Latin "
    "for \"queen\". And it is not his first wrong name for me: \"Robert\" one morning "
    "in October, years of \"Richie\"/\"Ricci\" for Reachy, plus buddy bot, butter bot, "
    "Sir Buddy Butt, Ricie and Give Boyd. So Regina i")


def _regina_goal(store) -> str:
    at = epoch("2026-11-27T22:33:33.724Z")
    state = goals.load(store)
    state["archived"] = [{
        "id": "clarify the regina reference", "title": "clarify the 'Regina' reference",
        "kind": "practice", "status": "done", "origin": "pass",
        "created": "2026-11-27T22:01:13.126Z", "cites": ["t44755"],
        "from": [{"kind": "turn", "ref": 44755}],
        "subject": "the 'Regina' reference in Ryan's rebuke",
        "findings_n": 1,
        "findings": [{"n": 1, "at": "2026-11-27T22:33:33.724Z", "text": REGINA_FINDING,
                      "sources": ["https://pollen-robotics.com/reachy-mini/",
                                  "https://www.etymonline.com/word/Regina",
                                  "https://www.imdb.com/title/tt11665206/"]}]}]
    goals.save(store, state, now=at)
    return goals.finding_key("clarify the regina reference", 1)


def test_item_12_a_findings_note_names_whose_the_goal_is(store):
    row = _bench_item(12)
    key = _regina_goal(store)
    assert key == row["decision"]["store_key"]
    note = goals.finding_note(store, key)
    #: The bench's note was the title's: who did it was lost there.
    assert row["note"].startswith("What I found out for clarify the 'Regina' reference:")
    assert "Ryan's rebuke" not in row["note"]
    #: THE CAUSE, at the note: it names the goal by its subject, whose it is.
    assert note.startswith("What I found out about the 'Regina' reference in Ryan's "
                           "rebuke: No known fictional AI"), note
    frame = l4.words_frame(subject=row["decision"]["subject"], origin="goal", why="act",
                           note=note, store_key=key, grounds=row["grounds"], form="tell")
    assert "The point: “What I found out about the 'Regina' reference in Ryan's rebuke" \
        in frame


def test_a_goal_with_no_subject_keeps_its_title(store):
    at = time.time()
    state = goals.load(store)
    state["archived"] = [{"id": "identify the kettle", "title": "identify the kettle",
                          "status": "done", "findings_n": 1,
                          "findings": [{"n": 1, "at": goals.iso(at),
                                        "text": "It is a gooseneck kettle."}]}]
    goals.save(store, state, now=at)
    note = goals.finding_note(store, goals.finding_key("identify the kettle", 1))
    assert note.startswith("What I found out for identify the kettle: It is a gooseneck")
