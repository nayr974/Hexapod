"""BRIEF 827: the moment's gate, told once (personality.md 3.5).

(1) One `social.initiate` (8802952, 12-05 20:53:12Z) made two submits for
    one item (`topic:-:curiosity given that relation r grades rather th`):
    8802967 (run rfe919d95b47f) and 8802993 (rac742eb3b7ba), turns 53221 and
    53223, 4 s apart. The second was the rung-4 line check's retry (690 (5)):
    the first line was withheld at its terminal (turn 53221 `silent`, "reply
    hold down ... (run silent)", no `tts_trace`), the retry was heard
    (13,660 ms), and the one `social.l4` row (8803059, `retried: true`) named
    the retry alone. Pinned: the row names the withheld first run and why, and
    a first line that WAS heard (a slow first whose audio went out before its
    SILENT terminal) withdraws the retry: one initiate, one line.

(2) The item was asked on 12-02 (turn 50256, from its DETAIL: were "Tom
    Deluxe" and "Dave Nichols" real?) and he answered "Those were not real
    people, no." (50257). The booking matched the question to another row,
    so `resolve_asked` closed nothing on the item's own record ("named by the
    raise but its line did not ask it", brain.log 12-02 18:39:04Z) and the
    take-up's pressure cleared 12-05 06:30Z. Pinned: an item whose DETAIL
    was asked and answered is not offered again, until new work lands.
"""

from __future__ import annotations

import asyncio
import time
from typing import Any

import pytest
from brain.social import l4
from brain.store import Store

from mind import agenda, curiosity, topics, voiced
from tests.rules import test_690_a_remark_it_decided_to_make_is_heard as t690
from tests.rules.live_state import no_live_state_dir  # noqa: F401

SESSION = t690.SESSION


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


# ---------------------------------------------- (1) one initiate, one line


class _SlowFirstEngine(t690._Engine):
    """`t690._Engine` whose FIRST submit is slow: it returns only once an
    event the test sets has fired, and its line's audio went out (the turn is
    `spoken`) although its terminal reads SILENT with the withheld words."""

    def __init__(self, store: Any, script: list[tuple[str, str]], *,
                 heard_first: bool) -> None:
        super().__init__(store, script)
        self.heard_first = heard_first
        self.released: asyncio.Event | None = None

    async def submit(self, turn: Any):
        from brain.turn.states import Admission

        self.turns.append(turn)
        state, said = self.script.pop(0)
        run_id = f"r827-{len(self.turns)}"
        if len(self.turns) == 1:
            self.released = asyncio.Event()
            asyncio.get_running_loop().call_soon(self.released.set)
            await self.released.wait()
        for one in ("PENDING", state):
            self.store.append("runs", {"run_id": run_id, "session_id": SESSION,
                                       "state": one}, writer="brain.turn.engine")
        row = {"session_id": SESSION, "turn_seq": len(self.turns), "role": "assistant",
               "text": said, "run_id": run_id}
        if len(self.turns) == 1 and self.heard_first:
            row["speech_outcome"] = "spoken"
        self.store.append("turns", row, writer="brain.turn.engine")
        return run_id, Admission.RUN_NOW


def _bad() -> str:
    return t690.lulls()[43947]["words"]


def test_1_a_slow_first_line_that_was_heard_is_the_one_line_and_the_retry_is_withdrawn(store):
    engine = _SlowFirstEngine(store, [("SILENT", _bad()), ("FINAL", t690.GOOD)],
                              heard_first=True)
    out = t690.words(store, engine)
    assert len(engine.turns) == 1, "a second line was submitted for one initiate"
    assert out["outcome"] == "spoken", out
    row = t690.l4_rows(store)[-1]
    assert row["retry_withdrawn"] is True and row["retried"] is False, row
    assert row["run_id"] == "r827-1", row


def test_1_the_retry_names_the_withheld_first_line_and_only_one_is_heard(store):
    engine = _SlowFirstEngine(store, [("SILENT", _bad()), ("FINAL", t690.GOOD)],
                              heard_first=False)
    out = t690.words(store, engine)
    assert len(engine.turns) == 2, "a withheld first line is asked for once more"
    assert out["outcome"] == "spoken" and out["text"] == t690.GOOD, out
    row = t690.l4_rows(store)[-1]
    assert row["run_id"] == "r827-2" and row["retried"] is True, row
    assert row["withheld_run_id"] == "r827-1", row
    assert row["withheld_reason"] in l4.RETRY_REASONS, row
    assert row["retry_withdrawn"] is False, row
    assert not l4.line_heard(store, "r827-1")


# ------------------------------ (2) an asked and answered DETAIL is closed

KEY = "curiosity.given-that-relation-r-grades-rather-tha-6da97470"
OTHER = "curiosity.was-the-tongue-twister-a-transcription-80e5fe63"
LINE = ("Ryan, quick check on something I thought I saw. During the meeting a few names "
        "came through my ears all mangled, like \"Tom Deluxe\" and \"Dave Nick or Dave "
        "Nichols.\" Were those real people on the call, or did I just hear it wrong?")
REPLY = "Those were not real people, no."


def _iso(at: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(at))


def _topic(now: float) -> dict[str, Any]:
    return {"question": "Given that Relation R grades rather than passes, what would "
                        "actually raise my score: more anchors holding who I am, or "
                        "better retrieval over the one I have?",
            "status": "open", "kind": "question", "origin": "live", "salience": 0.95,
            "first_seen": _iso(now - 86400 * 3), "expires_at": _iso(now + 86400 * 4),
            "work": [{"kind": "detail", "pass": f"{now - 86400 * 2 + i * 600:.3f}",
                      "ts": now - 86400 * 2 + i * 600,
                      "text": "The garbled names came through the input channel, not "
                              f"the store: Tom Deluxe, Dave Nichols (pass {i})."}
                     for i in range(2)]}


def _settled(now: float) -> dict[str, Any]:
    """The 12-02 check's shape: his reply inside the window, the raise named
    the item's record, and the line's booking voiced another row."""
    return {"event": "answered", "key": "k827", "family": KEY, "raised_ts": now - 700,
            "declined": False, "told": False, "line_turn": 50256, "line_text": LINE,
            "reply_turn": 50257, "reply_text": REPLY, "line_run": "rf4e7dbe97e32",
            "asked": {"curiosity": KEY, "turn_id": 50257, "text": REPLY}}


def _book_other(store: Any, now: float) -> None:
    """The 12-02 booking: the line's question voiced another row by meaning."""
    voiced.book(store, "rf4e7dbe97e32",
                [{"question": "Were those real people on the call, or did I just hear "
                              "it wrong?", "key": OTHER, "how": voiced.MEANING}],
                now=now - 650)


def _offered(store: Any, now: float) -> list[str]:
    return [i.store_key for i in topics.agenda_items(store, now=now)]


def test_2_an_item_whose_DETAIL_was_asked_and_answered_is_not_offered_again(store):
    now = time.time()
    store.set("state", KEY, {"json": _topic(now)}, writer="test")
    items = topics.agenda_items(store, now=now)
    assert KEY in [i.store_key for i in items], "fixture: the worked topic is raisable"
    state = agenda.load(store, now=now)
    for item in items:
        agenda.add(state, item, now=now - 800)
    agenda.save(store, state)
    _book_other(store, now)
    agenda.resolve_asked(store, [_settled(now)], now=now)
    assert KEY not in _offered(store, now), "the topic offered its answered ask again"
    left = [agenda.source_of(r) for r in agenda.load(store, now=now)["items"]]
    assert KEY not in left, "the item of an answered ask stayed on the agenda"
    row = curiosity._raw_row(store, KEY)
    assert curiosity.is_open(row), "its own question was not answered: the row stays open"


def test_2_new_work_on_the_record_makes_it_offerable_again(store):
    now = time.time()
    store.set("state", KEY, {"json": _topic(now)}, writer="test")
    _book_other(store, now)
    agenda.resolve_asked(store, [_settled(now)], now=now)
    assert KEY not in _offered(store, now)
    assert topics.note_work(store, KEY, "Retrieval over one long row beats more anchors: "
                            "the second pass scored it on the held set.", kind="detail",
                            now=now + 60) == topics.STATE_WORK
    assert KEY in _offered(store, now + 120)


def test_2_a_line_that_asked_nothing_marks_nothing(store):
    now = time.time()
    store.set("state", KEY, {"json": _topic(now)}, writer="test")
    told = {**_settled(now), "line_text": "The garbled names came through my ears, not my "
                                          "memory."}
    voiced.book(store, "rf4e7dbe97e32", [], now=now - 650)
    agenda.resolve_asked(store, [told], now=now)
    assert KEY in _offered(store, now)
