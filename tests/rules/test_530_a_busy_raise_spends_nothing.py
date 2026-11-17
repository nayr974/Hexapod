"""Brief 530 follow-up (planning): a non-person turn that comes back BUSY is
dropped, and the want it carried must stay unspent -- offered again at the
next opening, not stamped raised, told or done.

530's guard sends a non-person turn arriving past his run in flight to
`_queue_locked`, which refuses it `BUSY`. The social words path
(`perform._words` -> `l4.words` -> `social.submit`) spent two wants BEFORE the
words were asked for and kept them spent on a refusal:

* an intention or due task: `intentions.fired` stamped the refractory, closed
  a `once` row (a task: done, or its finding told), and `_drop_item` took the
  item off the agenda;
* a ritual beat: `rituals.claim` stamped `last_fired`, the refusal was
  honoured `silent` (`skip_recent += 1`) and the item was dropped.

A refusal never reached speech, so neither is the "chose silence" cost 6.3
and 6.4 accept: the intention's row is restored and the beat's claim reverted
(`rituals.honor`'s third outcome), and both items stay on the agenda.
"""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from brain.social import perform as perform_mod
from brain.store import Store

from tests.rules import test_315_intentions_written_where_read as t315
from tests.rules import test_316_a_ritual_is_claimed_and_honoured as t316


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


class _BusyEngine:
    """The engine's answer to a non-person turn past his run: no run, BUSY."""

    def __init__(self) -> None:
        self.submitted = 0

    async def submit(self, turn: Any):
        from brain.turn.states import Admission

        self.submitted += 1
        return None, Admission.BUSY


def perform(store: Any, decision: dict[str, Any], *, at: float,
            present: list[str] | None = None) -> tuple[dict[str, Any], _BusyEngine]:
    engine = _BusyEngine()
    result = asyncio.run(perform_mod.perform(
        decision, store=store, engine=engine, speech_enabled=True,
        rest_factor=0.0, tts_ok=lambda: True, session_id=t315.SESSION,
        present=present or [], now=at))
    return result, engine


def test_a_busy_intention_is_not_fired_and_stays_on_the_agenda(store):
    at = t315.epoch(t315.SAID_ON, hour=14)
    row = t315.seed_intention(store, at=at)

    result, engine = perform(store, t315.decision_for(row), at=at)
    assert engine.submitted == 1, "the words were asked for and refused"
    assert result["performed"] is False, result

    after = t315.one_row(store)
    assert after["status"] == "open", after
    assert after["fired_count"] == 0 and after["last_fired_ts"] is None, after
    assert after.get("closed_run") in (None, ""), after
    assert t315.collect(store, now=at + 1.0), "the item left the agenda on a BUSY"


def test_a_busy_ritual_beat_is_reverted_not_honoured_silent(store):
    seeded = t316.seed_beats(store)
    key = t316.roster_key(label="Ryan")
    t316.person_row(store, key, label="Ryan")
    at = t316.in_window(seeded)
    item = t316.ritual_item(store, seeded, now=at)

    result, engine = perform(store, t316.decision_for(item), at=at, present=[key])
    assert engine.submitted == 1
    assert result["performed"] is False, result

    after = t316.beat(store)
    assert after["pending"] is None, after
    assert after["skip_recent"] == 0, f"a BUSY counted as a skipped day: {after}"
    assert after["last_fired"] is None, f"the claim was not reverted: {after}"
    assert t316.events(store)[-1] == "reverted", t316.ritual_rows(store)
    assert t316.on_agenda(store, item), "the beat's item left the agenda on a BUSY"
