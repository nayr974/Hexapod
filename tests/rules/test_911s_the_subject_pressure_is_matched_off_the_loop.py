"""BRIEF 911s, rider: the initiate gate's subject pressure ran ON THE LOOP.

gx10-1 brain.log 2026-12-09 07:21:58Z: "loop watch: the event loop was held
588 ms (task social-moment) in match_words (subject.py:510); stack:
subject.py:510 match_words <- subject.py:680 subject_matches <- moment.py:7831
_matched <- moment.py:7744 _subject_pressure <- moment.py:7309 price <-
moment.py:3810 _price <- moment.py:3695 _initiate <- moment.py:3476 tick <-
moment.py:4685 _tick_read_ahead" (and 891 ms on 12-08), with a
`read_curiosities` frame in the same hold.

650 matched the offers ahead of the tick, against the lines as the worker
read them; but the tick re-read the newest turn id at its own instant, served
by the read-ahead's prefetch. A turn landing while the worker matched (the
matching is the long part: hundreds of ms) made the prefetch's id newer than
the matched lines', so the tick re-read the lines and re-matched every offer
on the loop.

Now the tick weighs the lines and matches `Gate.ahead_of_tick` made on the
worker at its own instant (`subject.pressure_from`), as 910's rider weighs
the overheard reading. The numbers are the old on-loop price's on the same
inputs.

DOUBLES ONLY: a real `Store` under tmp_path (never the live one). Every
assertion is about the thread a call ran on or the answer it gave.
"""

from __future__ import annotations

from typing import Any

import pytest
from brain.store import Store
from brain.store.read_ahead import on_the_loop

from mind import subject
from tests.rules.test_557_the_social_moment_reads_the_store_off_the_loop import (
    SESSION,
    WHO,
    _plain_gate,
)
from tests.rules.test_650_the_moments_subject_matching_does_not_hold_the_loop import (
    _offer,
    _rig,
    _served,
    _session,
)


@pytest.fixture()
def store(tmp_path):
    """A real `Store` on tmp_path. Never the live one."""
    with Store.open(tmp_path / "bench-911s.db") as handle:
        yield handle


class Spy:
    """Counts the calls made on the loop and off it."""

    def __init__(self, real: Any) -> None:
        self.real = real
        self.on_loop = 0
        self.off_loop = 0

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        if on_the_loop():
            self.on_loop += 1
        else:
            self.off_loop += 1
        return self.real(*args, **kwargs)


def _spied(monkeypatch) -> tuple[Spy, Spy]:
    matches = Spy(subject.subject_matches)
    words = Spy(subject.match_words)
    monkeypatch.setattr(subject, "subject_matches", matches)
    monkeypatch.setattr(subject, "match_words", words)
    return matches, words


def _subject_of(price: dict[str, Any]) -> tuple[Any, ...]:
    return price["subject_pressure"], price["subject_words"], price["said_lately"]


@pytest.mark.asyncio
async def test_the_served_price_is_the_old_on_loop_price_on_the_same_inputs(store) -> None:
    """GUARD: four offers over a seeded session, priced by a plain store's
    gate (the old on-loop matching) and by a served tick weighing what was
    matched ahead: the same prices, every field."""
    wall = _session(store, seed=911, lines=200) + 5.0
    offers = [_offer(store, wall, text) for text in (
        "magic gathering card sleeves", "the hexapod servo motor",
        "a weekend hiking by the river", "the library novel chapter")]
    want = [_plain_gate(store, wall + 1.0).price(c, episode="e1", present=[WHO])
            for c in offers]
    assert any(w["subject_pressure"] > 0.0 for w in want), want
    clock = [wall]
    _slow, ahead, gate = await _rig(store, clock, spy=False)

    def tick() -> list[dict[str, Any]]:
        clock[0] = wall + 1.0
        return [gate.price(c, episode="e1", present=[WHO]) for c in offers]

    assert await _served(ahead, gate, tick) == want


@pytest.mark.asyncio
async def test_on_the_loop_a_turn_landing_during_the_match_is_not_matched_on_it(
        store, monkeypatch) -> None:
    """A turn of the session lands while the worker matches (after
    `ahead_of_tick` read the lines, before the prefetch), and the tick runs a
    second later. RED before 911s: the prefetch held the newer turn id, so the
    tick re-read the lines and re-matched every offer ON THE LOOP (the 588 ms
    hold). Now the tick weighs the lines and matches made ahead at its own
    instant. Guard: its subject pressure is the old on-loop price's over those
    same lines at the tick's instant."""
    wall = _session(store, seed=912, lines=200) + 5.0
    candidate = _offer(store, wall, "magic gathering card sleeves")
    clock = [wall]
    _slow, ahead, gate = await _rig(store, clock, spy=False)
    #: The tick before: the gate knows the offer and the lines.
    await _served(ahead, gate, lambda: gate.price(candidate, episode="e1", present=[WHO]))
    want = _plain_gate(store, wall + 1.0).price(candidate, episode="e1", present=[WHO])
    assert want["subject_pressure"] > 0.0, want
    real = gate.ahead_of_tick

    def matching_then_a_turn() -> None:
        real()
        store.append("turns", {"session_id": SESSION, "role": "assistant",
                               "source": "social",
                               "text": "Your magic gathering sleeves came today"},
                     writer="test")
        clock[0] = wall + 1.0

    monkeypatch.setattr(gate, "ahead_of_tick", matching_then_a_turn)
    matches, words = _spied(monkeypatch)
    got = await _served(ahead, gate, lambda: gate.price(candidate, episode="e1",
                                                        present=[WHO]))
    assert matches.on_loop == 0 and words.on_loop == 0, (
        f"the subject matching ran on the loop: subject_matches {matches.on_loop}x, "
        f"match_words {words.on_loop}x")
    assert _subject_of(got) == _subject_of(want), (got, want)
