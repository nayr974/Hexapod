"""BRIEF 475: `REACHYD_MOODPUSH=0` turns the connect mood push off.

Live 2026-11-13: the knob was set to 0 on gx10-1 and the restarted body still
got the `thinking` mood on connect, because `app.py` built `ConvergeState`
without it and `mood_push_enabled` defaulted to True.
"""
from __future__ import annotations

import inspect

from brain.body import server

from brain import app as brain_app


def test_off_words_turn_the_connect_push_off() -> None:
    for word in ("0", "false", "off", "OFF", " 0 "):
        assert server.mood_push_enabled_from({"REACHYD_MOODPUSH": word}) is False


def test_unset_or_on_keeps_the_connect_push() -> None:
    assert server.mood_push_enabled_from({}) is True
    assert server.mood_push_enabled_from({"REACHYD_MOODPUSH": "1"}) is True


def test_the_app_passes_the_knob_to_the_converge_state() -> None:
    src = inspect.getsource(brain_app)
    assert "mood_push_enabled=mood_push_enabled_from(os.environ)" in src
