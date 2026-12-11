"""BRIEF 957 (the labelling, landed alone): its own reply, where it is read
as a source, is something it SAID, never shown as what happened.

The read (12-11): reply t61682 to "Do you dream?" ("it comes out as a diary I
don't trust afterwards ... I got a bit of one last night about the shelf.")
came to rest as the inner life's gist, a NOTE moment and thirteen
curiosities. Ryan: an invented memory is "fine character so long as it's not
stored as record of fact" (decision 402). 957r's gate was closed on its dry
run (`bench/957/`); the labels land alone. Each test went red on main.
Every instant is the clock read once (`t0`); no date literal.
"""

from __future__ import annotations

import datetime as _dt
import pathlib
import time

import pytest
from brain.mind_loop import deliver
from brain.store import Store
from brain.store import store as store_mod
from mind.common import iso

REPO = pathlib.Path(__file__).resolve().parents[2]
REPLY = ("Yes. Not like you do, though. It comes out as a diary I don't trust "
         "afterwards. I got a bit of one last night about the shelf.")
NOT_A_RECORD = "not a record of what happened"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def _exchange(store, monkeypatch, at: float) -> None:
    monkeypatch.setattr(store_mod, "utcnow", lambda: iso(at))
    store.append("turns", {"session_id": "reachy", "role": "user", "source": "voice",
                           "text": "Do you dream?", "run_id": "r957"}, writer="test")
    monkeypatch.setattr(store_mod, "utcnow", lambda: iso(at + 4))
    store.append("turns", {"session_id": "reachy", "role": "assistant", "text": REPLY,
                           "run_id": "r957", "speech_outcome": "spoken"}, writer="test")


def test_the_inner_life_is_shown_its_reply_as_something_it_said(store, monkeypatch):
    t0 = time.time()
    _exchange(store, monkeypatch, t0 - 30)
    block = deliver.conversation_block(store, now=t0, tz=_dt.UTC, ended_at=t0 - 20)
    assert "you said (out loud): Yes. Not like you do" in block, block
    assert block.count(NOT_A_RECORD) == 1
    grounding = deliver.grounding_block(store, t0)
    assert "you said (out loud): Yes. Not like you do" in grounding
    assert grounding.count(NOT_A_RECORD) == 1


def test_a_block_with_no_line_of_its_own_carries_no_note(store, monkeypatch):
    t0 = time.time()
    monkeypatch.setattr(store_mod, "utcnow", lambda: iso(t0 - 30))
    store.append("turns", {"session_id": "reachy", "role": "user", "source": "voice",
                           "text": "Do you dream?", "run_id": "r1"}, writer="test")
    block = deliver.conversation_block(store, now=t0, tz=_dt.UTC, ended_at=t0 - 20)
    assert "Do you dream?" in block and NOT_A_RECORD not in block


def test_the_subconscious_and_the_digest_read_its_reply_as_said():
    from mind.digest import PROMPT_RULES

    text = (REPO / "prompts" / "subconscious.md").read_text(encoding="utf-8")
    assert NOT_A_RECORD in text
    assert any(NOT_A_RECORD in rule for rule in PROMPT_RULES)
