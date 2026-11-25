"""Brief 638b: an answered question warms the person it was about.

`curiosity.resolve` took the `people` hook as an argument and, on the asked
route with his words (brief 540), imported the `people` module under the same
name, so `_warm` called the module: "curiosity: the person note failed" on the
live brain at 638's first answer. The hook is the caller's, or nothing.

The store is a temporary file; every instant is the test's own clock.
"""

from __future__ import annotations

import logging
import time

import pytest
from brain.store import Store

from mind import curiosity

SESSION = "reachy"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def _asked(store, now: float) -> tuple[str, str]:
    row = curiosity.add(store, "What does Allison do for work?", now=now, about="allison")
    key = str(row.get("key") or row.get("id") or "")
    assert key, row
    turn_id = store.append("turns", {"session_id": SESSION, "role": "user", "source": "voice",
                                     "text": "She's a nurse."}, writer="test")
    return key, f"{curiosity.TOLD_SOURCE_PREFIX}{turn_id}"


def test_his_answer_warms_the_person_through_the_hook(store, caplog):
    now = time.time()
    key, source = _asked(store, now)
    warmed = []
    with caplog.at_level(logging.WARNING, logger="mind.curiosity"):
        out = curiosity.resolve(store, key, "She's a nurse.", now=now + 1,
                                people=lambda about, warm: warmed.append((about, warm)),
                                via=curiosity.ROUTE_ASKED, source=source)
    assert out["ok"], out
    assert warmed == [("allison", curiosity.RESOLVE_PERSON_WARM)]
    assert "the person note failed" not in caplog.text


def test_with_no_hook_nothing_is_called_and_nothing_fails(store, caplog):
    now = time.time()
    key, source = _asked(store, now)
    with caplog.at_level(logging.WARNING, logger="mind.curiosity"):
        out = curiosity.resolve(store, key, "She's a nurse.", now=now + 1,
                                via=curiosity.ROUTE_ASKED, source=source)
    assert out["ok"], out
    assert "the person note failed" not in caplog.text
