"""BRIEF 828: told once (personality.md 3.5), the hole 827 left.

827 marked an ask answered (`curiosity.ask_answered`) on ANY reply of his
inside the ask window, even "what?" or "what are you talking about?",
because `mind` could not reach `own_line.ASKS_AGAIN`. The test now lives in
`mind.cooling` (one definition; `brain.social.own_line` re-exports it) and
`agenda.resolve_asked` does not mark an ask answered by a reply that asks
again or answers nothing: the item stays under its ordinary pressure.
"""

from __future__ import annotations

import time
from typing import Any

import pytest
from brain.social import own_line
from brain.store import Store

from mind import agenda, cooling, curiosity
from tests.rules import (
    test_827_one_initiate_one_line_and_an_answered_ask_is_not_offered_again as t827,
)
from tests.rules.live_state import no_live_state_dir  # noqa: F401


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def _reply(store: Any, text: str) -> float:
    """The 827 shape (the item's DETAIL asked, the booking voicing another
    row), his reply inside the window being `text`."""
    now = time.time()
    store.set("state", t827.KEY, {"json": t827._topic(now)}, writer="test")
    t827._book_other(store, now)
    check = t827._settled(now)
    check = {**check, "reply_text": text, "asked": {**check["asked"], "text": text}}
    agenda.resolve_asked(store, [check], now=now)
    return now


@pytest.mark.parametrize("text", ["what?", "What?", "What did you say?",
                                  "what are you talking about?"])
def test_an_ask_followed_by_what_is_not_marked_answered(store, text):
    now = _reply(store, text)
    assert not curiosity.ask_answered(curiosity._raw_row(store, t827.KEY)), text
    assert t827.KEY in t827._offered(store, now), (
        f"{text!r} marked the ask answered and held the item off")


def test_an_ask_followed_by_his_answer_is_marked_answered(store):
    now = _reply(store, "no, those names never came up")
    assert curiosity.ask_answered(curiosity._raw_row(store, t827.KEY))
    assert t827.KEY not in t827._offered(store, now)


def test_the_test_is_one_definition_the_brain_re_exports():
    assert own_line.ASKS_AGAIN is cooling.ASKS_AGAIN
    assert own_line.CLARIFY is cooling.CLARIFY
    assert own_line.asks_again is cooling.asks_again
    assert own_line.clarifies is cooling.clarifies
