"""BRIEF 884: a kept clip joins to its turn by id.

Results 880: `turn_marks.run_id` was null on 971 of 992 rows, so the kept
clips (`clip_path`) were matched to their turns by time and text, and 52 were
lost. On the deployed microphone (`drive=0`) the row is written as soon as the
final goes out, and the turn is admitted later, when the Pi's `chat.send`
reaches `RunEngine.submit`; nothing went back to the row.

As built: the gateway registers each row it writes under the capture's commit
instant (`turn/capture_fate.py`), the engine says what that capture became
when it knows (admitted, merged, overheard, dropped), and whichever comes
second writes `run_id` and `became` onto the row by the store's update
(`Store.set_turn_marks_became`), never a new row kind. A capture closed with
no words carries `became="empty"` and its why on the row as written.

The real `VoiceSession` (`drive=0`), the real `RunEngine`, the real store
under tmp_path. Names new in 884 are imported inside the helpers, so each
test fails on its assertions against the code before this landing.
"""

from __future__ import annotations

import asyncio
import time

import pytest
from brain.gateway_voice.config import VoiceConfig
from brain.gateway_voice.marks import store_marks_sink
from brain.gateway_voice.session import VoiceSession
from brain.store import Store
from brain.turn import GateDecision, ManualClock, Turn
from brain.turn.committed import COMMITS

from tests.rules.live_state import no_live_state_dir  # noqa: F401
from tests.rules.test_turn_route import HeldGateway, make_engine, turns_of

SESSION = "reachy"


@pytest.fixture
def store(tmp_path):
    COMMITS.clear()
    _reset_fates()
    with Store.open(tmp_path / "hexapod.db") as st:
        yield st
    COMMITS.clear()
    _reset_fates()


def _reset_fates() -> None:
    try:
        from brain.turn.capture_fate import CAPTURES
    except ImportError:  # before 884: nothing to reset
        return
    CAPTURES.clear()


async def _settle() -> None:
    """The row's update runs off the loop; wait for it, by its own handle."""
    try:
        from brain.turn.capture_fate import CAPTURES
    except ImportError:  # before 884: there is no update to wait for
        return
    await CAPTURES.drain()


def _socket(store) -> VoiceSession:
    async def _json(frame):
        return None

    async def _bytes(data):
        return None

    return VoiceSession(send_json=_json, send_bytes=_bytes,
                        config=VoiceConfig.from_env({}), stt_engine=None,
                        tts_engine=None, ledger=store_marks_sink(store),
                        session_id=SESSION, live_session_id=SESSION, drive=False)


async def _capture(s: VoiceSession, text: str) -> None:
    """One capture on the deployed `drive=0` microphone: committed, its final
    sent, its `turn_marks` row written."""
    s.marks["commit"] = time.monotonic()
    await s._emit_final(text, "pause", False)
    pending = [t for t in list(s._tasks) if not t.done()]
    if pending:
        await asyncio.gather(*pending, return_exceptions=True)


def _marks(store) -> list[dict]:
    rows = store.query("ledger", order="id asc")
    return [r["json"] for r in rows
            if isinstance(r.get("json"), dict) and r["json"].get("event") == "turn_marks"]


def his(text: str, i: int) -> Turn:
    """What the Pi sends back as `chat.send`: the final's words, verbatim."""
    return Turn(text=text, session_id=SESSION, speaker="speaker_1",
                speaker_epoch="e1", trigger="voice", via="voice",
                client_msg_id=f"m{i}")


# =====================================================================
# 1. AN ADMITTED CAPTURE'S MARK CARRIES ITS RUN ID
# =====================================================================

@pytest.mark.asyncio
async def test_an_admitted_captures_mark_carries_its_run_id(store):
    """RED before 884: the row was written before the turn existed and kept
    `run_id: null` for good -- 971 of 992 on the live store."""
    s = _socket(store)
    await _capture(s, "turn the lights down a bit")
    (before,) = _marks(store)
    assert before["run_id"] is None, "written before the Pi's chat.send"

    gateway = HeldGateway()
    engine, _ = make_engine(store, gateway, ManualClock(1_000.0))
    run_id, _ = await engine.submit(his("turn the lights down a bit", 0))
    gateway.release.set()
    await engine.drain()
    await _settle()

    (row,) = _marks(store)
    (user,) = turns_of(store, "user")
    assert run_id and row["run_id"] == run_id == user["run_id"]
    assert row.get("became") == "admitted"
    assert "clip_path" in row, "the same row the clip ring names, not a new one"


# =====================================================================
# 2. THREE MERGED FRAGMENTS EACH NAME THE ONE RUN THEY BECAME
# =====================================================================

@pytest.mark.asyncio
async def test_three_merged_fragments_each_name_the_one_run(store):
    """RED before 884: three rows, three nulls. A merge folds each fragment
    into the next run, so the run each fragment was first admitted as is
    aborted; every row names the joined run that answered."""
    clock = ManualClock(1_000.0)
    gateway = HeldGateway()
    engine, _ = make_engine(store, gateway, clock)
    s = _socket(store)
    for i, text in enumerate(("one", "two", "three")):
        await _capture(s, text)
        await engine.submit(his(text, i))
        await asyncio.sleep(0)
        clock.advance(0.9)
    gateway.release.set()
    await engine.drain()
    await _settle()

    users = turns_of(store, "user")
    assert [u["text"] for u in users] == ["one", "one two", "one two three"]
    joined = users[-1]["run_id"]
    rows = _marks(store)
    assert len(rows) == 3
    assert [r["run_id"] for r in rows] == [joined] * 3
    assert [r.get("became") for r in rows] == ["merged"] * 3


# =====================================================================
# 3. AN OVERHEARD CAPTURE NAMES NO RUN AND SAYS OVERHEARD
# =====================================================================

class _Overhears:
    def decide(self, turn: Turn):
        return GateDecision(False, "addressing:overheard", "not addressed",
                            overhear=True)


class _Drops:
    def decide(self, turn: Turn):
        return GateDecision(False, "quiet", "be quiet")


@pytest.mark.asyncio
async def test_an_overheard_capture_names_no_run_and_says_overheard(store):
    """RED before 884: the row said nothing of what became of it."""
    s = _socket(store)
    await _capture(s, "and then the chorus comes in")
    engine, _ = make_engine(store, HeldGateway(), ManualClock(1_000.0),
                            gate=_Overhears())
    run_id, _ = await engine.submit(his("and then the chorus comes in", 0))
    await engine.drain()
    await _settle()

    (row,) = _marks(store)
    assert run_id is None and row["run_id"] is None
    assert row.get("became") == "overheard"


@pytest.mark.asyncio
async def test_a_dropped_capture_names_no_run_and_names_the_gate(store):
    s = _socket(store)
    await _capture(s, "what time is it")
    engine, _ = make_engine(store, HeldGateway(), ManualClock(1_000.0),
                            gate=_Drops())
    run_id, _ = await engine.submit(his("what time is it", 0))
    await engine.drain()
    await _settle()

    (row,) = _marks(store)
    assert run_id is None and row["run_id"] is None
    assert row.get("became") == "dropped"
    assert row.get("became_why") == "quiet"


# =====================================================================
# 4. A CAPTURE CLOSED EMPTY NAMES NOTHING AND SAYS WHY
# =====================================================================

@pytest.mark.asyncio
async def test_a_capture_closed_empty_names_nothing_and_says_why(store):
    """No words: the Pi submits nothing, so nothing will ever come back to
    this row. It says so as written."""
    s = _socket(store)
    await _capture(s, "")
    await _settle()

    (row,) = _marks(store)
    assert row["run_id"] is None
    assert row.get("became") == "empty"
    assert row.get("became_why") == "no_words"
