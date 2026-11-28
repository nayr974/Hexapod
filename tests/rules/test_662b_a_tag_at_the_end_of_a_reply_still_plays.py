"""**Brief 662b: a tag at the end of a reply still plays.**

Ryan, 2026-11-28: "in the last sentance the robot spoke there was an emotion
tag at the end that never acted, the robot never displayed 'happy'". Run
`r85b7305b65c0` (turn 45006): both tags anchored, `happy` dated `flush` at
354,960 samples -- the whole reply, its trailing pause included -- and the
body declares a reply drained with its device position still short of the
last sample, so the end-drop threw it away. Not 662: the same `flush` at the
exact total is on 11-08, 11-14 and 11-22. Origin: cf6f0ea5 (the brain dates a
trailing tag at the reply's last sample) against 2f75fcfe (the shell drops
what is queued when the reply drains). The shell half is body 0.8.31's,
`tests/body/test_shell_audio.py`.

The rule: a tag after the last spoken character of a clause, or of the reply,
is dated at that clause's last sample SENT, before its pause, never past the
audio sent; what a cut-short reply still holds is dropped and counted; and
nothing of a reply is pending when its turn ends.
"""

from __future__ import annotations

import asyncio

import pytest
from brain.gateway_voice.anchors import ANCHORS
from brain.gateway_voice.marks import TURN_MARKS_EVENT
from brain.gateway_voice.playback import PLAYBACK

from tests.rules.test_emotion_anchor import Harness

asyncio_test = pytest.mark.asyncio

#: The reply Ryan heard, verbatim.
REPLY = (
    "[EMOTION:curious] The charred one sounds like the better thing to try "
    "first. That smoky taste is the whole point of it, nothing to hide "
    "behind.\n\nAnd you eat it at home and never mentioned it once while I "
    "sat here naming it as my favorite. [EMOTION:happy]"
)


class Ends(Harness):
    """The emotion harness, recording each clause's last sample sent.

    The drain budget is longer: the live reply is three clauses and fourteen
    seconds of stub audio, paced like the real socket.
    """

    def __init__(self, **kw):
        super().__init__(**kw)
        self.clause_ends: list[int] = []
        real = self.session._resolve_anchors_in_clause

        def spy(item, base, end_samples):
            self.clause_ends.append(end_samples)
            return real(item, base, end_samples)

        self.session._resolve_anchors_in_clause = spy

    async def drain(self) -> None:
        for _ in range(60_000):
            if not self.session._speech_pending():
                return
            await asyncio.sleep(0.001)
        raise AssertionError("the TTS queue never drained")

    def tag_at(self, tag: str) -> int | None:
        found = [f.get("anchor_samples") for f, _ in self.emitted if f["tag"] == tag]
        assert len(found) == 1, (tag, self.emitted)
        return found[0]


@pytest.fixture(autouse=True)
def _clean_registries():
    ANCHORS.clear()
    PLAYBACK.clear()
    yield
    ANCHORS.clear()
    PLAYBACK.clear()


@asyncio_test
async def test_that_reply_fires_happy_at_the_end_of_its_last_clause():
    """The live reply: `happy` is dated at the last clause's last sample sent,
    which is before the trailing pause and so inside what the body can reach."""
    h = Ends()
    try:
        await h.deliver(REPLY)
        await h.finish()
    finally:
        h.close()

    sent = h.sends.pcm_bytes // 2
    assert len(h.clause_ends) == 3
    assert h.tag_at("curious") == 0
    assert h.tag_at("happy") == h.clause_ends[-1]
    assert h.tag_at("happy") < sent, "dated past the last spoken sample"
    assert h.session.anchors_capped == 0


@asyncio_test
async def test_a_tag_at_a_blank_line_boundary_fires_at_the_boundary():
    """A tag after a clause's last character, before a blank line, is that
    clause's end -- not the next clause's start after the pause."""
    h = Ends()
    try:
        await h.deliver("[EMOTION:happy]One two three. [EMOTION:curious]\n\nFour five six.")
        await h.finish()
    finally:
        h.close()

    assert len(h.clause_ends) == 2
    assert h.tag_at("curious") == h.clause_ends[0]
    # The paired half: a tag touching the next clause's first word still
    # goes at that clause's start, pause included (task 44's rule).
    g = Ends()
    try:
        await g.deliver("[EMOTION:happy]One two three. ", "[EMOTION:curious]Four five six.")
        await g.finish()
    finally:
        g.close()
    assert g.tag_at("curious") > g.clause_ends[0]


@asyncio_test
async def test_a_trailing_tag_on_a_barged_reply_is_dropped_and_counted():
    """Cut short before its last clause played: the trailing tag never goes
    out, and the row says it was dropped."""
    h = Ends()
    try:
        h.tap(h.session_id,
              {"type": "assistant_delta", "run_id": h.run_id, "text": REPLY})
        speaking = asyncio.ensure_future(h.session._on_delta(REPLY))
        for _ in range(20_000):
            if h.sends.pcm_bytes:
                break
            await asyncio.sleep(0.001)
        assert h.sends.pcm_bytes, "the reply never started"
        await h.session._cancel_tts(notify=True, reason="barge_in")
        h.session._finish_turn("barge_in")
        speaking.cancel()
        await asyncio.gather(speaking, return_exceptions=True)
    finally:
        h.close()

    assert [f["tag"] for f, _ in h.emitted] == ["curious"]
    assert h.session.anchors_dropped == 1
    rows = [r for r in h.rows if r.get("event") == TURN_MARKS_EVENT]
    assert rows and rows[-1]["heard"]["dropped"] == 1


@asyncio_test
async def test_no_anchor_is_pending_at_turn_end():
    """A reply that ends on a path that never flushed leaves nothing held,
    and what it held is counted, not silently cleared."""
    h = Ends()
    try:
        await h.deliver("[EMOTION:happy]One two three.")
        h.tap(h.session_id, {"type": "assistant_delta", "run_id": h.run_id,
                             "text": " Four[EMOTION:curious] five."})
        assert len(h.session._pending_anchors) == 1
        h.session._finish_turn("tts_cancel")
    finally:
        h.close()

    assert h.session._pending_anchors == []
    assert h.session.anchors_dropped == 1
    rows = [r for r in h.rows if r.get("event") == TURN_MARKS_EVENT]
    assert rows and rows[-1]["heard"]["dropped"] == 1


@asyncio_test
async def test_the_brain_writes_first_in_room_on_the_turn_row():
    """Body 0.8.31's `first_in_room_ms` becomes the `first_in_room` mark:
    `first_heard` plus the body's reading, on the brain's clock. Absent, never
    zero, when the body saw no rise."""
    from tests.rules.test_emotion_anchor import _playback

    def run_with(room_ms):
        async def go():
            h = Ends()
            try:
                h.session.marks["speech_end"] = 100.0
                await h.deliver("[EMOTION:happy]Hello there, Ryan.")
                PLAYBACK.note(h.session_id, _playback(
                    h.run_id, 480, first_speech_sample=0, first_in_room_ms=None))
                PLAYBACK.note(h.session_id, _playback(
                    h.run_id, 4800, first_speech_sample=0, first_in_room_ms=room_ms))
                await h.finish()
            finally:
                h.close()
            return [r for r in h.rows if r.get("event") == TURN_MARKS_EVENT][-1]
        return go()

    row = await run_with(212.5)
    marks = row["marks_ms"]
    assert marks["first_in_room"] == pytest.approx(marks["first_heard"] + 212.5, abs=0.01)
    assert row["heard"]["first_in_room_ms"] == 212.5
    PLAYBACK.clear()
    row = await run_with(None)
    assert "first_in_room" not in row["marks_ms"]
    assert row["heard"]["first_in_room_ms"] is None
