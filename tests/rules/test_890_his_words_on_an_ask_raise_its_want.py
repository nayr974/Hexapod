"""BRIEF 890 (personality.md 4, the ask; 888's placed words, 859e's standing
text): his words placed on an ask raise that ask's want, so a pass follows
the talk and takes them into its standing text.

Before: `asked.held_wants` read only `last_pass_at`/`asked_at`, and 859e's
restatement was asked only when a kept note had left the twelve, so what he
said on the subject waited for whenever the next pass happened to come. Now
each word of his placed on it since its last pass is pressure on its want
(more words, more want; no timer and no count that triggers), and the pass
shown them is asked to restate the standing text even with nothing lost;
once it has, they count as seen. The engine-down gate and the one pass at a
time stand (859c's harness: the gate prices the held wants against the
mull's floor, `InnerLife.mull` works the highest).

No engine is reached: the Tier A drive is 859c's double.
"""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from brain.mind_loop import inner_life as il
from brain.store import Store
from mind.common import cas_update

from mind import asked
from tests.rules.live_state import no_live_state_dir  # noqa: F401
from tests.rules.test_859c_an_ask_spends_what_caused_it_and_waits_out_a_dead_engine import (
    MULL_FLOOR,
    THINKS,
    Drive,
    Launcher,
    ledger_events,
    sent,
)

NOW = 1_796_700_000.0
#: Both asks were last passed on this long before NOW: their waits alone sum
#: under the mull's floor.
PASSED = 600.0
NAME = "a new name for itself"
TRIP = "where to go on the trip"
SAID = ["We could just call you Owlbot.", "Or Enya-B, like I said last night."]
STANDS = "Owlbot is his and new; Enya-B stays live. I lean to Owlbot now."
#: BRIEF 968: the list with it, as the restate asks (an ask with none owes it).
RESTATES = (f"REFLECT STANDING: {STANDS}\nREFLECT CANDIDATES: Owlbot, Enya-B\n"
            "REFLECT Owlbot is short.\nTHOUGHT Owlbot, maybe.")
RESTATE_ASK = "write one line REFLECT STANDING:"


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod-890.db") as handle:
        yield handle


def two_asks(store: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    """Two open asks, each passed on `PASSED` before NOW, nothing lost."""
    _, name = asked.ask(store, what="think about a name for yourself", turn=55029,
                        now=NOW - 7200.0, by=asked.BY_BACKSTOP, subject=NAME)
    _, trip = asked.ask(store, what="think about where we should go for the trip",
                        turn=55100, now=NOW - 7100.0, by=asked.BY_BACKSTOP, subject=TRIP)

    def op(rows: dict[str, Any]) -> None:
        for ident in (name["id"], trip["id"]):
            it = asked.find(rows, ident)
            it["last_pass_at"] = NOW - PASSED
            it["passes"] = 1

    cas_update(store, asked.STATE, [op], writer=asked.WRITER, shape=asked._shape)
    return asked.by_key(store, asked.key_of(name)), asked.by_key(store, asked.key_of(trip))


def placed(store: Any, item: dict[str, Any], turn: int, said: str, at: float) -> None:
    outcome, _held = asked.place_talk(store, asked.key_of(item), turn=turn, said=said,
                                      at=at, now=at)
    assert outcome == "placed"


def wants(store: Any, now: float) -> dict[str, float]:
    return dict(asked.held_wants(store, now))


def want(item: dict[str, Any]) -> str:
    return f"{asked.WANT_PREFIX}{item['id']}"


def test_an_ask_with_his_words_placed_since_its_last_pass_is_worked_before_one_without(store):
    name, trip = two_asks(store)
    launcher = Launcher(store, Drive(THINKS), NOW)
    assert asyncio.run(launcher.tick(NOW)) is None, "the waits alone are under the floor"
    placed(store, name, 56314, SAID[0], NOW - 60.0)
    held = wants(store, NOW)
    assert held[want(name)] > held[want(trip)], "his words are pressure on its want"
    assert sum(v for _k, v in il.held_wants(store, NOW)) >= MULL_FLOOR, \
        "the talk raised a mull"
    asyncio.run(launcher.tick(NOW))
    assert len(launcher.drive.requests) == 1, "one pass"
    prompt = sent(launcher.drive.requests[0])
    assert NAME in prompt and SAID[0] in prompt and TRIP not in prompt
    assert asked.by_key(store, asked.key_of(name))["passes"] == 2
    assert asked.by_key(store, asked.key_of(trip))["passes"] == 1


def test_the_pass_shown_his_words_restates_the_standing_text_with_nothing_lost(store):
    name, _trip = two_asks(store)
    placed(store, name, 56314, SAID[0], NOW - 60.0)
    item = asked.by_key(store, asked.key_of(name))
    assert not item.get(asked.LOST_SINCE), "no note has left the twelve"
    assert asked.standing_owed(item)
    launcher = Launcher(store, Drive(RESTATES), NOW)
    asyncio.run(launcher.mull(NOW, [want(name)]))
    prompt = sent(launcher.drive.requests[0])
    assert RESTATE_ASK in prompt and SAID[0] in prompt
    assert "dropped out of what you are shown" not in prompt, "nothing was lost"
    got = asked.by_key(store, asked.key_of(name))
    assert got[asked.STANDING_TEXT] == STANDS
    [row] = ledger_events(store, asked.EV_STANDING)
    assert row["text"] == STANDS
    assert not asked.standing_owed(got), "his words now count as seen"


def test_a_second_pass_with_no_new_words_of_his_does_not_restate_on_that_ground(store):
    name, _trip = two_asks(store)
    placed(store, name, 56314, SAID[0], NOW - 60.0)
    launcher = Launcher(store, Drive(RESTATES, THINKS), NOW)
    asyncio.run(launcher.mull(NOW, [want(name)]))
    assert RESTATE_ASK in sent(launcher.drive.requests[0]), "the first pass restated"
    assert wants(store, NOW)[want(name)] == 0.0, "the pass spent his words with the wait"
    asyncio.run(launcher.mull(NOW + 3600.0, [want(name)]))
    assert RESTATE_ASK not in sent(launcher.drive.requests[1])
    assert asked.by_key(store, asked.key_of(name))[asked.STANDING_TEXT] == STANDS
    assert len(ledger_events(store, asked.EV_STANDING)) == 1
    #: and new words of his owe it again
    placed(store, name, 56400, SAID[1], NOW + 3700.0)
    assert asked.standing_owed(asked.by_key(store, asked.key_of(name)))


def test_two_asks_each_rise_only_on_their_own_placed_words(store):
    name, trip = two_asks(store)
    before = wants(store, NOW)
    assert before[want(name)] == before[want(trip)]
    placed(store, name, 56314, SAID[0], NOW - 120.0)
    one = wants(store, NOW)
    assert one[want(name)] > before[want(name)]
    assert one[want(trip)] == before[want(trip)], "his words on the name raise only it"
    placed(store, trip, 56320, "Lisbon, for the light.", NOW - 100.0)
    placed(store, trip, 56322, "Or Porto, the flights are cheaper.", NOW - 90.0)
    two = wants(store, NOW)
    assert two[want(name)] == one[want(name)], "his words on the trip raise only it"
    assert two[want(trip)] > two[want(name)], "more placed words, more want"
    assert two[want(trip)] < asked.ASK_WANT_MAX
    assert asked.standing_owed(asked.by_key(store, asked.key_of(trip)))
