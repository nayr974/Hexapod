"""BRIEF 733 (B): his answer to a line the robot just volunteered is built with
that line in front of it.

`personality.md` section 4 (the reply) and section 8 (how it reaches speech).
Ryan, 2026-12-02 15:11Z: the robot asked "... a print job labeled "designed for
C" ... Who's C?" (turn 48955, run rff9892289698); he said "I literally have no
idea what you're talking about." (48956) and the reply was "Ha. You said the
pistachios were literally wonderful." (48957).

THE READ (gx10-1, read-only). The reply's `turn_request` (ledger 8252113) held
`history_row_ids` ending at 48947 with `fold.last_row_id` 48955: the line and
its cue were taken into the region and left out, and the tail was empty. The
line's `speech_outcome` was set `silent` at its run's terminal
(8252041, 15:11:14.140Z, "terminal final") and `spoken` at `audio.end`
(8252064, 15:11:25.305Z): a social line is spoken AFTER its run ends, and a
refresh in between took the provisional `silent` as final (727 (a)'s
undelivered cut). The same happened to 48923 (Michael Caine, 14:56) and 48941
(Jon Funk, 15:03); 48904 (14:47) had no refresh in its window and kept its
line. And 506's `own_line` slot was empty: the reply was the speculation's
build (recall `reused: spec-...`, 8252135), whose live reads ran before his
turn's row was written, so `own_line.carried` found no turn of his
(`his_turn`). The only thing left that named the subject was a topic page
matched on "literally" ("What I know about Literally Wonderful pistachios
quality").

DOUBLES ONLY: a real `Store` under tmp_path, the real `ContextAssembler`,
`HistorySource` and `LiveBlockSource`. Every arm was seen to fail on 148346f34.
"""

from __future__ import annotations

from brain.context import history as history_mod
from brain.context.assembly import LiveBlockSource
from brain.context.blocks import match_page_on_turn
from brain.social import own_line

from tests.rules.live_state import no_live_state_dir  # noqa: F401
from tests.rules.test_582_the_conversation_as_messages import (
    SESSION,
    assembler,
    reply,
    robot,
    seal,
    stamped_ago,
    store,  # noqa: F401 - the fixture
    system,
    turn,
)

LINE = ("Hey Ryan, quick one. I've been chewing over a print job labeled \"designed "
        "for C\" and I can't land it. C isn't anybody I know, and a keyboard key "
        "makes no sense on a print. Who's C?")
HIS = "I literally have no idea what you're talking about."


def _volunteered(store, *, outcome: str = "silent") -> int:  # noqa: F811
    """The line as the social path writes it: the cue, then the reply, whose
    outcome is `silent` at the run's terminal until its audio ends."""
    return robot(store, "rsoc", "social", LINE, outcome=outcome)


# ------------------------------------------- (1) the line is in the conversation


def test_a_line_still_marked_silent_at_its_terminal_is_held_not_cut(store, monkeypatch):  # noqa: F811
    """A refresh between the line's terminal and its `audio.end` holds it
    out of the region; once spoken, his answer's request carries it as the
    turn he is answering. The exchange before it is past the idle gap, as
    15:04 was to 15:11. RED on 148346f34: the region took the provisional
    `silent` and cut the line for good."""
    asm = assembler(store)
    stamped_ago(monkeypatch, history_mod.TAIL_IDLE_S + 60)
    reply(store, "r1", "He's a DevOps engineer I contract to.", "Got it.")
    seal(asm)
    monkeypatch.undo()
    line_id = _volunteered(store)
    seal(asm)  # the warm after the social run's terminal
    store.set_speech_outcome(line_id, outcome="spoken", writer="test")
    built = turn(asm, store, HIS)
    whole = "\n".join(str(m.get("content") or "") for m in built.messages)
    assert LINE in whole, "the line he is answering is in no part of the request"
    assert LINE not in system(built), "the line went to the region, not the tail"
    assert built.messages[-2]["role"] == "assistant"
    assert built.messages[-2]["content"] == LINE


def test_a_line_that_stayed_silent_still_leaves_once_a_turn_follows(store, monkeypatch):  # noqa: F811
    """PIN (727 (a)): a line that never reached the room is still not a turn
    once the conversation has moved past it."""
    asm = assembler(store)
    stamped_ago(monkeypatch, history_mod.TAIL_IDLE_S + 60)
    reply(store, "r1", "what are you up to", "Watching the room.")
    seal(asm)
    monkeypatch.undo()
    _volunteered(store)
    seal(asm)
    built = turn(asm, store, "Mm.")
    whole = "\n".join(str(m.get("content") or "") for m in built.messages)
    assert LINE not in whole


def test_tail_start_holds_a_newest_line_marked_silent(store):  # noqa: F811
    """`tail_start` over rows ending on an unprompted line marked `silent`
    starts at that line's run. RED on 148346f34: it started past it."""
    rows = [
        {"id": 1, "role": "user", "source": "social", "run_id": "rsoc",
         "text": "(cue)", "ts": "2026-12-02T15:11:10.867Z"},
        {"id": 2, "role": "assistant", "run_id": "rsoc", "text": LINE,
         "speech_outcome": "silent", "ts": "2026-12-02T15:11:14.081Z"},
    ]
    assert history_mod.tail_start(rows, now=1796224280.0) == 1


# ------------------------------------- (2) the speculation's build carries it


def _line_row(store) -> None:  # noqa: F811
    line_id = _volunteered(store, outcome="spoken")
    row = store.query("turns", where={"id": line_id}, limit=1)[0]
    own_line.record(store, at=1796224274.081, said=LINE, session_id=SESSION,
                    run_id=str(row["run_id"]), origin="curiosity",
                    agenda_ref="ba24174a432ecb64",
                    want="Neither candidate I was handed holds up.")


def test_the_line_is_carried_for_his_turn_before_its_row_is_written(store):  # noqa: F811
    """The speculation reads ahead at his pause, before his row exists: the
    line is carried for the words it was handed. RED on 148346f34: `carried`
    saw no turn of his and the slot was ""."""
    _line_row(store)
    ahead = LiveBlockSource(store).take_ahead(SESSION, user_text=HIS, pending=HIS)
    assert own_line.HEADER in ahead.own_line
    assert LINE in ahead.own_line


def test_the_line_is_carried_once_when_his_row_is_written(store):  # noqa: F811
    """PIN: the commit's build (his row written) carries it as before."""
    _line_row(store)
    store.append("turns", {"session_id": SESSION, "role": "user", "text": HIS,
                           "source": "voice", "run_id": "rhis", "speaker": "Ryan"},
                 writer="test")
    text = own_line.block(store, session_id=SESSION, pending=HIS)
    assert text.count(LINE) == 1


def test_no_pending_words_and_no_turn_of_his_is_still_no_line(store):  # noqa: F811
    """PIN: an inner pass or the robot's own next line is built without it."""
    _line_row(store)
    assert own_line.block(store, session_id=SESSION) == ""


# ----------------------------------- (3) the page is the exchange's, not a word's


#: Live, the page "Literally Wonderful pistachios quality" matched his turn
#: through the pages lexicon on "literally"; here one name of the page is the
#: word, so the matcher's turn mode finds it the same way.
PISTACHIOS = {"id": "p1", "name": "Literally Wonderful pistachios quality",
              "names": ("Literally Wonderful pistachios quality", "Literally"),
              "gist": "pistachios", "short": {"summary": "He calls them literally wonderful.",
                                              "known": (), "missing": ""}}


def test_a_page_is_matched_on_the_exchange_when_he_answers_its_line():
    """His answer to the line is on the line's subject: a page matched only on
    "literally" in his words is not the page the turn is on. RED on
    148346f34: `match_page_on_turn` took no line and matched the pistachios."""
    assert match_page_on_turn([PISTACHIOS], HIS) is not None  # the stray word, alone
    assert match_page_on_turn([PISTACHIOS], HIS, line=LINE) is None


def test_a_page_his_answer_and_the_line_share_is_still_given():
    """PIN: a page on the exchange is still handed to the turn."""
    page = {**PISTACHIOS, "id": "p2", "name": "keyboard", "names": ("keyboard",)}
    assert match_page_on_turn([page], "The keyboard, yes.", line=LINE) is not None
