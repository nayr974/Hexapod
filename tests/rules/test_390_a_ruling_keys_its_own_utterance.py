"""BRIEF 390 (2): an overheard ruling keys the utterance it was submitted for.

389 keyed the ruling by the ruled utterance's commit, read from the
gateway's ONE slot per session (`committed.COMMITS.peek`) before the
classifier was asked. The slot holds the NEWEST commit. On the deployed path
the Pi submits each `final` back as `chat.send` a round trip later, so when a
newer utterance has already committed by the time the older one's
`RunEngine.submit` runs, the peek returned the NEWER commit, the newer onset
was found as "its" onset, and the older utterance's ruling marked the newer
one overheard (389's DONE: "LEFT: a ruling-order race").

As built: the gateway notes each commit WITH ITS WORDS (`COMMITS.note(...,
text=)`), and the engine keys a submission by the words it carries
(`COMMITS.key_for`): the oldest unclaimed commit of those words, never the
newest commit. Words that match no held commit key nothing and mark nothing
(`/health.voice.speech_onset.ruled_unmatched`).

The real `OnsetWriter`, the real `RunEngine` with an overhearing gate, the
real store under tmp_path; 389's fixtures.
"""

from __future__ import annotations

import ast
import pathlib
import time

import pytest
from brain.turn import Turn
from brain.turn.committed import COMMITS, CommitRegistry

from .test_389_one_ruling_per_utterance import SESSION, _speech, onset, store  # noqa: F401

REPO = pathlib.Path(__file__).resolve().parents[2]


class _Overhears:
    def decide(self, turn: Turn):
        from brain.turn import GateDecision

        return GateDecision(False, "addressing:overheard", "not addressed",
                            overhear=True)


async def _submit(store, turn: Turn):  # noqa: F811
    from brain.turn.clock import ManualClock

    from .test_run_engine import ScriptedGateway, make_engine

    engine, _sink = make_engine(store, ScriptedGateway([]), ManualClock(1000.0),
                                gate=_Overhears())
    run_id, _ = await engine.submit(turn)
    assert run_id is None


@pytest.mark.asyncio
async def test_a_newer_committed_utterance_is_not_keyed_by_an_older_ruling(
        store, onset):  # noqa: F811
    """THE RACE. RED BEFORE 390: the older submission peeked the newer commit,
    so its ruling marked the newer onset overheard."""
    t0 = time.time() - 4.0
    _speech(onset, t0)                                   # the older utterance
    COMMITS.note(SESSION, t0 + 1.2, text="and then the chorus comes in")
    _speech(onset, t0 + 2.0)                             # the newer one begins
    COMMITS.note(SESSION, t0 + 3.5, text="is it on")     # ...and COMMITS first
    #: Only now does the older utterance's `chat.send` reach `submit`.
    await _submit(store, Turn(text="and then the chorus comes in", session_id=SESSION))

    snap = onset.snapshot()
    assert snap["overheard"] is False, "the newer utterance was not ruled"
    assert snap["ruled_superseded"] == 1 and snap["ruled_overheard"] == 0

    #: ...and the newer one's own submission is keyed by its own commit.
    await _submit(store, Turn(text="is it on", session_id=SESSION))
    snap = onset.snapshot()
    assert snap["overheard"] is True and snap["ruled_overheard"] == 1


@pytest.mark.asyncio
async def test_words_that_match_no_commit_mark_nothing(store, onset):  # noqa: F811
    """No key is not the newest key: nothing is marked, and it is counted."""
    t0 = time.time() - 3.0
    _speech(onset, t0)
    COMMITS.note(SESSION, t0 + 1.0, text="something else entirely")
    await _submit(store, Turn(text="na na na", session_id=SESSION))
    snap = onset.snapshot()
    assert snap["overheard"] is False
    assert snap["ruled_unmatched"] == 1 and snap["ruled_unkeyed"] == 0


@pytest.mark.asyncio
async def test_the_fixed_up_words_are_not_the_key(store, onset):  # noqa: F811
    """`fix_turn` rewrites "Richie" to the robot's name at ingest and parks the
    microphone's words on `text_raw`; the gateway committed the microphone's."""
    t0 = time.time() - 3.0
    _speech(onset, t0)
    COMMITS.note(SESSION, t0 + 1.0, text="ask Richie")
    await _submit(store, Turn(text="ask Reachy", text_raw="ask Richie",
                              session_id=SESSION))
    snap = onset.snapshot()
    assert snap["overheard"] is True and snap["ruled_unmatched"] == 0


def test_the_same_words_twice_are_claimed_in_order():
    from brain.turn.committed import KEY_UNMATCHED, KEY_WORDS

    reg = CommitRegistry()
    now = time.time()
    reg.note("s", now - 3.0, text="Yeah")
    reg.note("s", now - 1.0, text="yeah ")
    assert reg.key_for("s", "yeah.", now=now) == (None, KEY_UNMATCHED), (
        "words, not a fuzzy match: the Pi relays the final's text verbatim")
    assert reg.key_for("s", " YEAH", now=now) == (now - 3.0, KEY_WORDS)
    assert reg.key_for("s", "yeah", now=now) == (now - 1.0, KEY_WORDS)
    assert reg.key_for("s", "yeah", now=now) == (None, KEY_UNMATCHED)
    #: The slot the admitted row takes is untouched by any of it.
    assert reg.take("s", now=now) == now - 1.0


def test_the_gateway_notes_the_words_it_commits():
    """`gateway_voice/session.py`'s one `COMMITS.note` carries `text=`."""
    tree = ast.parse((REPO / "brain" / "src" / "brain" / "gateway_voice"
                      / "session.py").read_text())
    notes = [node for node in ast.walk(tree) if isinstance(node, ast.Call)
             and isinstance(node.func, ast.Attribute) and node.func.attr == "note"
             and isinstance(node.func.value, ast.Name)
             and node.func.value.id == "COMMITS"]
    assert len(notes) == 1
    assert "text" in {kw.arg for kw in notes[0].keywords}
