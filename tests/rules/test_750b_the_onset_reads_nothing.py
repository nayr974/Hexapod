"""750, planning's fix (1): freezing the note at his onset reads nothing on
the event loop. The onset is the voice path; `freeze` read the note's row and
the conversation-ended edge from the store there (two reads). The note is now
carried in memory from its write, and the ended check is made where the
reply's reads are taken ahead, off the loop. The store is behind
`ReadAhead`, whose door raises and records a read on the loop under test
(`LOOP_READS`, 521/557's pattern). Seen RED on a26a282e6.
"""

from __future__ import annotations

import asyncio
import time

import pytest
from brain.store import read_ahead as ra
from brain.store.read_ahead import ReadAhead

from tests.rules.live_state import no_live_state_dir  # noqa: F401
from tests.rules.test_750_the_followers_note import (
    ORANGE,
    SESSION,
    Gateway,
    _asked_note,
    _follower,
    _turn,
    store,  # noqa: F401
)


@pytest.fixture(autouse=True)
def _thaw():
    from brain.social import thread_note

    def reset() -> None:
        thread_note._FROZEN.clear()
        getattr(thread_note, "reset", lambda: None)()

    reset()
    yield
    reset()


@pytest.fixture()
def drained():
    ra.LOOP_READS.clear()
    yield ra.LOOP_READS
    ra.LOOP_READS.clear()


def test_his_onset_reads_nothing_on_the_loop_and_the_reply_still_reads_the_note(
        store, drained):  # noqa: F811
    from brain.social import thread_note
    from brain.social.thread_note import Follower

    _turn(store, "user", "I'm back.", run="r1")
    asked = _turn(store, "assistant", f"Welcome back. {ORANGE}", run="r1")
    asyncio.run(_follower(store, Gateway(_asked_note(asked))).write(SESSION))

    guarded = Follower(ReadAhead(store), None, hold=lambda: None, now=time.time,
                       session_id=SESSION)

    async def onset() -> None:
        guarded.on_onset()  # on the loop, as `app._on_speech_onset` is

    asyncio.run(onset())
    assert list(drained) == [], drained
    #: The reply's read, off the loop (`take_ahead` on a worker thread).
    text = thread_note.block(store, SESSION)
    assert ORANGE in text and "I asked him" in text, text
