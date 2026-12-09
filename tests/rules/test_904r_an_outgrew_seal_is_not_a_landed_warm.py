"""Brief 904 rider (the warm read on the 900b boot): a prompt build's "outgrew"
signal (`Brain._on_history_reseed`) started `per_turn_seal`, which took the
landed path (`landed=self._lands_at_once(session)`) whatever the cause and
ended in `warm_landed`: live, 6 of 9 landed-path warms in an hour came from
seals no reply caused. Now the "outgrew" seal warms as a reseal did before
900 (`warm_prefix`), and a reply's own seal keeps 900/900b's landed warm.

On 900's rig (`test_900_a_warm_finishes_after_each_reply_lands`): 583's
assembler, the store hook armed, the fake one-slot engine.
"""

from __future__ import annotations

import types

import pytest

from tests.rules import test_583_the_tail_is_warm_before_he_speaks as t583
from tests.rules import test_900_a_warm_finishes_after_each_reply_lands as t900
from tests.rules.live_state import no_live_state_dir  # noqa: F401

SESSION = t900.SESSION
store = t900.store


def _count_landed(brain) -> list[str]:
    calls: list[str] = []
    real = brain.warm_landed

    async def spy(session_id):
        calls.append(session_id)
        return await real(session_id)

    brain.warm_landed = spy
    return calls


@pytest.mark.asyncio
async def test_an_outgrew_reseed_with_no_new_reply_sends_no_landed_warm(store, monkeypatch):
    engine = t900._Engine()
    brain, _hold = t900._brain(store, monkeypatch, engine, speaking=False)
    landed = _count_landed(brain)
    t583.his(store, "r1", "is the kitchen light on")
    t583.answer(store, "r1", "The kitchen light is off.")
    await t900._settle(brain)
    assert landed == [SESSION], "the reply's own seal did not send its landed warm"

    #: a prompt build outgrew its padding; no reply row was written
    brain._on_history_reseed(types.SimpleNamespace(session_id=SESSION))
    await t900._settle(brain)
    assert landed == [SESSION], "an outgrew seal sent a landed warm where no reply landed"


@pytest.mark.asyncio
async def test_a_landed_reply_after_an_outgrew_seal_still_sends_its_landed_warm(
        store, monkeypatch):
    engine = t900._Engine()
    brain, _hold = t900._brain(store, monkeypatch, engine, speaking=False)
    landed = _count_landed(brain)
    brain._on_history_reseed(types.SimpleNamespace(session_id=SESSION))
    await t900._settle(brain)
    assert landed == []
    t583.his(store, "r2", "and the hall light")
    t583.answer(store, "r2", "The hall light is on.")
    await t900._settle(brain)
    assert landed == [SESSION], "a reply's landed warm was lost"
