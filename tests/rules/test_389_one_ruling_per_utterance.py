"""BRIEF 389 (2): an overheard ruling marks one utterance.

387 kept the classifier's `overheard` ruling on the speech onset. Its DONE named
the gap: the ruling arrives after the classifier's ask, some hundreds of
milliseconds past the utterance's commit, and it marked whatever onset was
CURRENT when it arrived -- so a newer utterance that began in between was ruled
overheard before anything had heard it.

Built: the ruling is keyed by the ruled utterance's onset, found from its
commit (`Turn.committed_at`, else the gateway's `committed.COMMITS` mark, read
before the classifier is asked); an onset that began after that utterance keeps
its own standing (`ruled_superseded`) until it is ruled itself.

Every arm drives the real `OnsetWriter`, the real `RunEngine` with an
overhearing gate, and the real scene task on a real store under tmp_path.
"""

from __future__ import annotations

import asyncio
import time

import pytest
from brain.social import moment as moment_mod
from brain.store import Store
from brain.turn import GateDecision, Turn
from brain.turn.committed import COMMITS

from brain import speaking_state, speech_onset

from .test_387_overheard_is_not_his_turn import _conversation
from .test_run_engine import ScriptedGateway, make_engine

SESSION = "reachy"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "bench-389.db") as handle:
        yield handle


@pytest.fixture()
def onset(tmp_path):
    speaking_before = speaking_state.WRITER
    speaking_state.WRITER = speaking_state.SpeakingWriter()
    writer = speech_onset.OnsetWriter(str(tmp_path / "speech-onset.json"))
    before = speech_onset.set_writer(writer)
    writer.start()
    COMMITS.clear()
    yield writer
    COMMITS.clear()
    speech_onset.set_writer(before)
    speaking_state.WRITER = speaking_before


def _speech(writer, at: float) -> None:
    writer.note_onset(first_voiced_wall=at, open_wall=at + 0.096, session_id=SESSION)


class _SlowOverhear:
    """The addressing gate's enforced drop, ruled only once `release` is set:
    the classifier's ask, during which the room goes on speaking."""

    def __init__(self) -> None:
        self.release = asyncio.Event()

    async def decide(self, turn: Turn) -> GateDecision:
        await self.release.wait()
        return GateDecision(False, "addressing:overheard", "not addressed",
                            overhear=True)


async def _rule_while_a_new_onset_begins(store, onset, turn: Turn, *,
                                         new_onset_at: float) -> None:
    from brain.turn.clock import ManualClock

    gate = _SlowOverhear()
    engine, _sink = make_engine(store, ScriptedGateway([]), ManualClock(1000.0),
                                gate=gate)
    task = asyncio.create_task(engine.submit(turn))
    for _ in range(3):
        await asyncio.sleep(0)
    #: The NEWER utterance begins -- and here even commits -- while the
    #: classifier is still being asked about the older one.
    _speech(onset, new_onset_at)
    COMMITS.note(SESSION, new_onset_at + 1.5)
    gate.release.set()
    run_id, _admission = await task
    assert run_id is None


@pytest.mark.asyncio
async def test_a_newer_onset_is_not_marked_by_an_older_ruling(store, onset):
    """WHAT REDS THIS (pre-389): the ruling marks the CURRENT onset, which is
    the newer utterance's, so it reads overheard before it was ruled."""
    t0 = time.time() - 4.0
    _speech(onset, t0)                       # the older utterance's onset
    COMMITS.note(SESSION, t0 + 1.2)          # ...and its commit (deployed path)
    turn = Turn(text="and then the chorus comes in", session_id=SESSION)
    await _rule_while_a_new_onset_begins(store, onset, turn, new_onset_at=t0 + 2.0)

    snap = onset.snapshot()
    assert snap["busy_effective"] is True, "the newer utterance is under way"
    assert snap["overheard"] is False, "the older ruling did not mark it"
    assert snap["ruled_superseded"] == 1 and snap["ruled_overheard"] == 0
    assert [r["source"] for r in store.query("turns")] == ["overheard"]
    #: So the newer onset keeps its standing: it is his until it is ruled.
    conv = _conversation(store)
    assert conv["onset_overheard"] is False
    assert moment_mod.his_turn_live(conv) is True

    #: ...and its own ruling, keyed by its own commit, marks it.
    assert onset.note_overheard(session_id=SESSION, heard_at=t0 + 3.5) is True
    assert onset.snapshot()["overheard"] is True


@pytest.mark.asyncio
async def test_the_turn_s_own_commit_stamp_keys_the_ruling(store, onset):
    """The driven socket's turn carries `committed_at`; it wins over the
    registry's newest mark."""
    t0 = time.time() - 4.0
    _speech(onset, t0)
    turn = Turn(text="na na na", session_id=SESSION, committed_at=t0 + 1.0)
    await _rule_while_a_new_onset_begins(store, onset, turn, new_onset_at=t0 + 2.0)
    assert onset.snapshot()["overheard"] is False
    assert onset.snapshot()["ruled_superseded"] == 1


@pytest.mark.asyncio
async def test_the_ruling_still_marks_its_own_utterance(store, onset):
    """The ordinary case: no newer onset, so the ruling marks the onset under
    way, keyed -- 387's behaviour where 387 was right."""
    from brain.turn.clock import ManualClock

    class _Overhears:
        def decide(self, turn: Turn) -> GateDecision:
            return GateDecision(False, "addressing:overheard", "not addressed",
                                overhear=True)

    t0 = time.time() - 3.0
    _speech(onset, t0)
    _speech(onset, t0 + 0.8)     # a pause inside the same utterance
    COMMITS.note(SESSION, t0 + 1.6)
    engine, _sink = make_engine(store, ScriptedGateway([]), ManualClock(1000.0),
                                gate=_Overhears())
    run_id, _ = await engine.submit(Turn(text="when you try your best", session_id=SESSION))
    assert run_id is None
    snap = onset.snapshot()
    assert snap["overheard"] is True and snap["ruled_overheard"] == 1
    assert snap["ruled_superseded"] == 0 and snap["ruled_unkeyed"] == 0
    #: The commit mark was READ, not taken: the admitted row's take is intact.
    assert COMMITS.peek(SESSION) == pytest.approx(t0 + 1.6)


def test_an_unkeyed_ruling_marks_the_current_onset_as_387_did(onset):
    t0 = time.time()
    _speech(onset, t0)
    assert onset.note_overheard(session_id=SESSION) is True
    snap = onset.snapshot()
    assert snap["overheard"] is True and snap["ruled_unkeyed"] == 1


def test_a_ruling_older_than_every_onset_marks_nothing(onset):
    t0 = time.time()
    _speech(onset, t0)
    assert onset.note_overheard(session_id=SESSION, heard_at=t0 - 5.0) is False
    assert onset.snapshot()["overheard"] is False
    assert onset.snapshot()["ruled_superseded"] == 1
