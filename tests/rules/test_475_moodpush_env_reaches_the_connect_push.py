"""BRIEF 475 wired `REACHYD_MOODPUSH=0` to turn the connect mood push off.

Live 2026-11-13: the knob was set to 0 on gx10-1 and the restarted body still
got the `thinking` mood on connect, because `app.py` built `ConvergeState`
without it. 475 passed it through.

BRIEF 629 (decision 220: nothing lands switched off) removes the switch: the
body now holds a posture for the felt mood, and the frame goes to it at every
connect and on every change with no environment read. These tests now pin
that the old off words do nothing.
"""
from __future__ import annotations

import inspect
import time

from brain.body import mood_push, server
from brain.body.hub import Hub
from brain.store import Store
from mind.common import write_state

from brain import app as brain_app
from mind import mood


def test_the_switch_is_gone() -> None:
    assert not hasattr(server, "mood_push_enabled_from")
    assert not hasattr(server, "MOOD_PUSH_ENV")
    assert "mood_push_enabled_from" not in inspect.getsource(brain_app)


def test_the_off_words_leave_the_connect_push_on(tmp_path, monkeypatch) -> None:
    for word in ("0", "false", "off"):
        monkeypatch.setenv("REACHYD_MOODPUSH", word)
        with Store.open(tmp_path / f"bench-475-{word}.db") as store:
            now = time.time()
            state = mood.fresh_state(now, alone=False)
            mood.derive(state, now)
            write_state(store, mood.STATE, state, writer=mood.WRITER)
            converge, _ = mood_push.wire(store, Hub(), session_id="bench-475")
            assert [f["type"] for f in converge.frames()][0] == "mood", word
