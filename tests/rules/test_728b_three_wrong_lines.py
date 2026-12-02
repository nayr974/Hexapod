"""BRIEF 728b: THREE OF THE THIRTY NEW LINES WERE WRONG, each traced from
`bench/728/lines.md` and the frame that was sent (`bench/728/lines-new.jsonl`),
and each test here is on that item's REAL frame or row, red on `ecb7b319b`.

(1) ITEM 9 (curiosity): "Do you two argue over the picks, or do you just take
    turns?" came back as "We take turns, mostly." Its form WAS `ask` and its
    recall held nothing about turns; the frame opened "I have something of my
    own to tell him" and quoted the question as "The point", so the model told
    the answer, in his voice. An `ask` item's frame names the quoted note as
    the question it asks HIM, whose answer is his.
(2) ITEM 12 (goal finding; its tests are in
    `test_728b_the_findings_note_names_whose.py`): the note was "What I found
    out for clarify the
    'Regina' reference: ..." -- the goal's TITLE, which dropped whose reference
    it was; the goal's own `subject` ("the 'Regina' reference in Ryan's
    rebuke") carried it. A finding's note names the goal by its subject.
(3) ITEM 15 (connect): "I would try a proper Japanese curry." The connect's
    event was an OVERHEARD turn, which no ground can quote (`telling.his_turn`
    is his words only), so the frame held a point and nothing it was about. A
    connect whose event is a turn that is not his words offers no item: it
    stays a thought.

Fixture text is the bench's and the store's own words; the store is a tmp one.
"""

from __future__ import annotations

import json
import pathlib

import pytest
from brain.social import l4
from brain.store import Store
from mind.common import epoch

from mind import agenda, attention, curiosity, telling

BENCH = pathlib.Path(__file__).resolve().parents[2] / "bench" / "728"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as s:
        yield s


def _bench_item(i: int) -> dict:
    for line in (BENCH / "lines-new.jsonl").read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        if row.get("i") == i:
            return row
    raise AssertionError(f"bench/728 has no item {i}")


def _sent_frame(row: dict) -> str:
    """The frame as `l4.words` builds it for this bench row, from the row's own
    note, grounds, recall and form (`perform._words` -> `l4.words_frame`)."""
    decision = row["decision"]
    knows = [x[2:] for x in _knows_lines(row)]
    return l4.words_frame(subject=decision["subject"], origin=decision["origin"],
                          why=decision["why"], note=row["note"],
                          store_key=decision["store_key"], grounds=row["grounds"],
                          knows=knows, form=row["form"])


def _knows_lines(row: dict) -> list[str]:
    text = row["frames"][0]["system_context"]
    block = text.split("What I already know about it:\n", 1)
    if len(block) < 2:
        return []
    return [ln for ln in block[1].split("\n") if ln.startswith("- ")]


# ------------------------------------------------------------- (1) item 9


def test_item_9_a_question_row_is_framed_as_his_to_answer(store):
    row = _bench_item(9)
    sent = row["frames"][0]["system_context"]
    #: NOT THE FORM: the row is a curiosity, and its form was `ask`.
    assert row["form"] == "ask"
    assert telling.form_of(store, row["decision"]) == "ask"
    assert l4.FORM_FRAMES["ask"].split(",")[0] in sent
    #: NOT RECALL: nothing recall returned (nor the frame's knows) says "take turns".
    assert "take turns" not in row["attempts"][0]["recall"]["block"].lower()
    assert all("take turns" not in x.lower() for x in _knows_lines(row))
    assert row["attempts"][0]["speech"] == "We take turns, mostly."
    #: THE FRAME THAT WAS SENT told it it had something to TELL, with the
    #: question as "The point".
    assert "I have something of my own to tell him" in sent
    assert f"The point: “{row['note']}”" in sent

    frame = _sent_frame(row)
    note = row["note"]
    #: THE CAUSE: an ask is not something it has to tell him...
    assert "I have something of my own to tell him" not in frame, frame
    #: ...the quoted note is the question it asks him...
    assert f"My question for him: “{note}”" in frame, frame
    #: ...and the answer is his: it never answers it, never speaks as him or "we".
    clause = l4.FORM_FRAMES["ask"]
    assert clause in frame
    assert "never answer it" in clause and "as him" in clause and "“we”" in clause


def test_a_tell_frame_is_unchanged_by_item_9():
    """The tell frame's words stay byte for byte (646 pins `WANT_FRAME`)."""
    tell = l4.words_frame(subject="x", origin="goal", note="a found thing", store_key="k",
                          form="tell")
    assert "I have something of my own to tell him. Nobody asked for it." in tell
    assert "My question for him" not in tell


# ------------------------------------------------------------ (3) item 15


#: The store's own rows (gx10-1, read-only): turn 45013, `overheard`, and the
#: curiosity the connect touched (`curiosity.preoccupation-po-1a21aa6410c`).
CURRY = "If you could try any curry of any type, what would you try?"
MUSIC = "The music stopped abruptly after a request, leaving silence and frustration unresolved."


def _turn(store, text: str, source: str) -> tuple[int, float]:
    tid = store.append("turns", {"session_id": "reachy", "turn_seq": 1, "role": "user",
                                 "text": text, "source": source, "speaker": "Ryan"},
                       writer="brain.turn.engine")
    row = store.query("turns", where={"id": int(tid)}, limit=1)[0]
    return int(tid), float(epoch(row["ts"]))


def _connects(store) -> list[dict]:
    return [r for r in agenda.load(store, now=0.0).get("items") or ()
            if r.get("origin") == attention.CONNECT_ORIGIN]


def test_item_15_a_connect_on_an_overheard_turn_stays_a_thought(store):
    row = _bench_item(15)
    thought = row["decision"]["event_text"]
    assert thought == "he asks what I would try if I could choose any curry"
    #: The frame that was sent: a point, and nothing it was about.
    assert row["grounds"] == []
    assert "Where it comes from:" not in row["frames"][0]["system_context"]
    tid, at = _turn(store, CURRY, "overheard")
    decision = dict(row["decision"], candidate_why=f"event t{tid} met q5f40: {thought}",
                    event_id=f"t{tid}")
    assert telling.grounds(store, decision, now=at) == [], "no ground can quote it"
    key = curiosity.add(store, MUSIC, now=at)["key"]
    spikes = int(dict(curiosity.open_rows(store))[key].get("spikes") or 0)

    got = attention.connect(store, thought=thought, strength=8.0, event_row=f"t{tid}",
                            met_row=key, touches=key, about=key, now=at + 1.0)

    assert not got["ok"] and got["agenda_ref"] is None, got
    assert got["why"] == attention.REFUSED_NOT_HIS, got
    assert _connects(store) == [], "it stays a thought: no item is offered"
    assert int(dict(curiosity.open_rows(store))[key].get("spikes") or 0) == spikes


def test_the_same_connect_on_his_own_turn_is_offered(store):
    """The control: his voice turn with the same words is a ground, so the
    connect offers its one item, and the frame can say what it is about."""
    thought = "he asks what I would try if I could choose any curry"
    tid, at = _turn(store, CURRY, "voice")
    key = curiosity.add(store, MUSIC, now=at)["key"]

    got = attention.connect(store, thought=thought, strength=8.0, event_row=f"t{tid}",
                            met_row=key, touches=key, about=key, now=at + 1.0)

    assert got["ok"], got
    assert len(_connects(store)) == 1
    decision = {"origin": "connect", "candidate_why": f"event t{tid} met q5f40: {thought}"}
    lines = telling.ground_lines(telling.grounds(store, decision, now=at))
    assert lines and lines[0].startswith("he told me") and CURRY in lines[0]
