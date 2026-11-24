"""BRIEF 615: the fold's stated lines are the lines it keeps.

613 left two figures in `history.py` that were not the code's: the fold told
the model "at most 10 short lines" and "shorten the note so far to at most 5
lines", and nothing clipped to either. 605's finding was that a long prior note
is what gets echoed, so the clip goes where 605 meant one: the note so far is
cut to its last `SUMMARY_PRIOR_LINES` lines before the fold is shown it, and
the request states that constant. And (planning's ruling (b)) the recap's
own length is made true the same way: the fold's reply is cut to its first
`SUMMARY_LINES` lines before it is used, and the request states that constant.

And since the note the model is shown is now the clip, the clip handed back
unchanged is the echo 604 refuses, as the whole prior summary handed back is.

Each test here was seen RED on b8c6658f; the reply clip's two on c5af92d0.
"""

from __future__ import annotations

import re

import pytest
from brain.context import history as history_mod
from brain.context import summary_state_key

from tests.rules.test_604_a_fold_carries_the_turns_it_folds import SILENCE_S, _brain
from tests.rules.test_history import SESSION, say, store  # noqa: F401

#: Twelve lines of the robot's note so far, each one telling itself apart.
PRIOR_12 = "\n".join(f"I noted thing number {n} of the evening." for n in range(1, 13))


def _seed(store, prior: str) -> None:  # noqa: F811
    say(store, SESSION, "h-old", "Do we have a plan here?", "reply: not yet.")
    covered = max(r["id"] for r in store.query("turns", where={"session_id": SESSION}))
    store.set("state", summary_state_key(SESSION),
              {"json": {"session": SESSION, "text": prior, "verbatim": [],
                        "upto_row_id": covered, "covered": 400, "chars": len(prior),
                        "at": history_mod.time.time() - 600, "summaries": 2}},
              writer="test")


async def _fold(brain, store, clock) -> None:  # noqa: F811
    for n in range(4):
        say(store, SESSION, f"t{n}", f"question {n} about the card game",
            f"reply {n}: I'm watching the game.")
        await brain.per_turn_seal(SESSION)
    asked = len(brain.gateway.completions)
    clock.t += SILENCE_S + history_mod.SUMMARY_MIN_INTERVAL_S + 1
    await brain.per_turn_seal(SESSION)
    assert len(brain.gateway.completions) == asked + 1, "one fold, asked in the quiet"


def _note_shown(content: str) -> list[str]:
    """The note-so-far lines the fold's request carried."""
    return [line for line in content.splitlines()
            if line.startswith("I noted thing number ")]


@pytest.mark.asyncio
@pytest.mark.parametrize("keep", [None, 3], ids=["the constant", "the constant moved"])
async def test_a_twelve_line_prior_note_reaches_the_fold_as_its_last_lines(
        store, monkeypatch, keep):  # noqa: F811
    """The note so far is cut to its last `SUMMARY_PRIOR_LINES` lines before
    the fold sees it, and the request states that number -- read from the
    constant, so moving the constant moves both (the second arm)."""
    if keep is not None:
        monkeypatch.setattr(history_mod, "SUMMARY_PRIOR_LINES", keep, raising=False)
    want = getattr(history_mod, "SUMMARY_PRIOR_LINES", 5)
    _seed(store, PRIOR_12)
    brain, clock = _brain(store, monkeypatch)
    brain.gateway.text = "I heard them ask about the card game and I said I was watching."
    await _fold(brain, store, clock)
    content = brain.gateway.completions[-1].messages[-1]["content"]

    assert _note_shown(content) == PRIOR_12.splitlines()[-want:], \
        "the fold was shown more of the note than its last lines"
    stated = [int(n) for n in re.findall(r"to at most (\d+) lines", content)]
    assert stated == [want], f"the request states {stated}, the clip keeps {want}"
    assert "question 0 about the card game" in content, "the new turns are there"
    assert brain.history_summary["ok"] is True


@pytest.mark.asyncio
async def test_the_clipped_note_handed_back_unchanged_is_refused(store, monkeypatch):  # noqa: F811
    """604's refusal reads the note the model was SHOWN: with the clip, an
    echo is the clip handed back, and it must not replace the turns."""
    _seed(store, PRIOR_12)
    brain, clock = _brain(store, monkeypatch)
    brain.gateway.text = "\n".join(
        PRIOR_12.splitlines()[-getattr(history_mod, "SUMMARY_PRIOR_LINES", 5):])
    await _fold(brain, store, clock)
    region = brain.assembler.histories[SESSION]
    assert brain.history_summary["ok"] is False
    assert brain.history_summary["error"] == "refused: it is the prior summary unchanged"
    assert region.summary == PRIOR_12, "the summary stays what it was"
    assert any(e.line.endswith("question 0 about the card game") for e in region.entries), \
        "the turns stay in the region"


#: A reply of fourteen lines, oldest first, each telling itself apart.
REPLY_14 = "\n".join(f"I heard line {n} of the game." for n in range(1, 15))


@pytest.mark.asyncio
@pytest.mark.parametrize("cap", [None, 7], ids=["the constant", "the constant moved"])
async def test_a_fourteen_line_reply_is_kept_as_its_first_lines(store, monkeypatch, cap):  # noqa: F811
    """PLANNING'S RULING (b): the recap's stated length is made true. The
    fold's reply is cut to its first `SUMMARY_LINES` lines (oldest first)
    before it is used, and the request states that constant."""
    if cap is not None:
        monkeypatch.setattr(history_mod, "SUMMARY_LINES", cap, raising=False)
    want = getattr(history_mod, "SUMMARY_LINES", 10)
    _seed(store, PRIOR_12)
    brain, clock = _brain(store, monkeypatch)
    brain.gateway.text = REPLY_14
    await _fold(brain, store, clock)
    region = brain.assembler.histories[SESSION]
    assert brain.history_summary["ok"] is True
    assert region.summary.splitlines() == REPLY_14.splitlines()[:want], \
        "the summary kept more lines than the request allows"


@pytest.mark.parametrize("cap", [None, 7], ids=["the constant", "the constant moved"])
def test_the_stated_recap_lines_are_the_constant(monkeypatch, cap):
    """Both shapes of the request (extending a note, and recapping turns
    alone) state the line figure the reply is cut to."""
    if cap is not None:
        monkeypatch.setattr(history_mod, "SUMMARY_LINES", cap, raising=False)
    want = getattr(history_mod, "SUMMARY_LINES", 10)
    for prior in ("", PRIOR_12):
        content = history_mod.summary_messages("reachy: hello", prior=prior)[-1]["content"]
        stated = [int(n) for n in re.findall(r"[Aa]t most (\d+) short lines", content)]
        assert stated == [want], f"the request states {stated}, the reply is cut to {want}"
