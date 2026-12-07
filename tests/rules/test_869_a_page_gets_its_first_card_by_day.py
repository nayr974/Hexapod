"""BRIEF 869: a page gets its first card by day.

`docs/architecture/personality.md` 5.3 / 3.7. Before 869 only the night's
card leg (`page_cards.nightly`) wrote a card, and `blocks.pages_on_turn` skips
a page with none, so a subject minted today could not be drawn by any turn
until tomorrow. Now a page minted, or a page with no card gaining a member,
KICKS the day's card job (`pages.on_card_due`, fired by `save_page` after the
write that filed the member), which makes THE SAME CARD CALL the night leg
makes (`page_cards.ask_card`) for that one page, deferrable
(`scheduler.hold.ask_deferrable`, decision 216): it does not start while a
reply is coming, a reply arriving mid-call aborts it, and it is asked again
after. No timer and no count. The written card owes the off-turn re-seal
(`MindReseal.dirty`), whose `Brain.reseal_prelude` refreshes the assembler's
`pages_on_turn`.

RIDER (867's, owed): the warm route (`WarmMemory.search` ->
`late_context._memory_text`) carries the no-view line under 867's rule.

The model is a scripted stub on the brain gateway's surface; NO model call.
Every stamp is the store's own (`H.wall`).
"""

from __future__ import annotations

import asyncio
import contextlib
from typing import Any

import pytest
from brain.context import page_reads
from brain.context import warm_memory as W
from brain.context.assembly import LATE_SLOT, PAGE_ON_TURN_SLOT
from brain.store import Store
from brain.turn import late_context as lc

from mind import page_cards, pages
from mind import position as P
from tests.rules import pages_harness as H
from tests.rules.live_state import no_live_state_dir  # noqa: F401
from tests.rules.test_404_what_is_on_its_mind_reaches_the_prompt import (
    SESSION,
    _clocked,
    sealed_brain,
)
from tests.rules.test_799_recall_in_the_first_request import (
    SHELF,
    Embedder,
    _legs_for,
    _seed_pages,
)
from tests.rules.test_866_a_tested_view_rides_with_its_page import held


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "pages-869.db") as handle:
        yield handle


def _slot(ctx, name: str) -> str:
    return next((s.text for s in ctx.slots if s.name == name), "")


# ------------------------------------------------ the rider: the warm no-view line


@pytest.mark.asyncio
async def test_the_warm_route_carries_the_no_view_line_under_867s_rule(store) -> None:
    _seed_pages(store)
    _warm, legs = _legs_for(store, Embedder())
    lines = await legs(SESSION, "What did we decide about the kitchen shelf bracket?")
    assert lines[0].startswith("Kitchen shelf bracket"), lines
    assert lines[1] == P.NO_VIEW_INSTRUCTION, "the card with no view is marked"
    run = lc._RunLate(run_id="", session_id="", heard="")
    facts = [f"ryan · a told fact number {n} with some words in it" for n in range(30)]
    with_line = lc.LateContext._memory_text(run, "q", {"ok": True,
                                                       "memories": [*lines[:2], *facts]})
    plain = lc.LateContext._memory_text(run, "q", {"ok": True,
                                                   "memories": [lines[0], *facts]})
    #: After the cards, last; it displaces no line of the bounded block.
    assert with_line.splitlines()[-1] == P.NO_VIEW_INSTRUCTION
    assert with_line.splitlines()[:-1] == plain.splitlines()
    #: Only where `no_view`: a page with a tested view carries its view, not it.
    page = store.get("state", f"mind.page.{SHELF}")["json"]
    page[P.FIELD] = held(brief="I think the bracket should be replaced.")
    assert W._page_item(SHELF, page, None).no_view is False
    #: With a view riding too, ONE instruction line per prompt, saying both.
    view = f"{P.RIDE_PREFIX}the bracket should go."
    both = lc.LateContext._memory_text(run, "q", {"ok": True, "memories": [
        lines[0], P.NO_VIEW_INSTRUCTION, "Another card · about something else", view]})
    from brain.context.blocks import one_view_instruction

    merged = "\n".join(one_view_instruction(["", both]))
    assert [x for x in merged.splitlines() if x in P.INSTRUCTIONS] == [P.BOTH_INSTRUCTION]
    #: In the prompt: paid for by widening and the first to yield, every other
    #: slot byte-equal with and without it.
    brain = sealed_brain(store)
    floor = brain.assembler.build("ok", session_id=SESSION, now=1.0e9).tail_tokens
    seen = set()
    for budget in range(floor, floor + 400, 3):
        brain.assembler.tail_budget = budget
        a = brain.assembler.build("ok", session_id=SESSION, now=1.0e9, late=plain)
        b = brain.assembler.build("ok", session_id=SESSION, now=1.0e9, late=with_line)
        assert {s.name: s.text for s in a.slots if s.name != LATE_SLOT} == \
            {s.name: s.text for s in b.slots if s.name != LATE_SLOT}, budget

        def words(text: str) -> list[str]:
            return text.removesuffix("…").split()

        kept_a, kept_b = words(_slot(a, LATE_SLOT)), words(_slot(b, LATE_SLOT))
        assert kept_b[:len(kept_a)] == kept_a, budget
        got = _slot(b, LATE_SLOT).splitlines()
        if P.NO_VIEW_INSTRUCTION in got:
            assert _slot(a, LATE_SLOT) == plain, "the cards whole before the line"
            assert got[-1] == P.NO_VIEW_INSTRUCTION, budget
            seen.add("line")
        else:
            seen.add("yielded")
    assert seen == {"line", "yielded"}, seen


# ------------------------------------------------------------ the day's card


class Gateway:
    """The brain gateway's surface: `complete_json(request)`, async."""

    ambient_hold = None

    def __init__(self, answer: Any) -> None:
        self.answer = answer
        self.requests: list[Any] = []

    async def complete_json(self, request):
        self.requests.append(request)
        got = self.answer(request)
        if isinstance(got, BaseException):
            raise got
        return got


MARTA = ("Marta", "Marta keeps bees on her roof", "keeps bees")
THEO = ("Theo", "Theo plays chess on Sundays", "plays chess")


def _card(who: tuple[str, str, str]):
    name, _fact, needle = who
    return H.card_reply(known=[(f"{name} {needle}", [needle])], gist=f"{name}: {needle}",
                        summary=f"{name} {needle}.")


def _cards_by_row(request) -> dict:
    """Each request answered by the card of the one person whose row it was
    shown; `card_reply` fails a call shown no row of that person."""
    text = "\n".join(str(m.get("content") or "") for m in request.messages)
    who = MARTA if MARTA[2] in text else THEO
    return _card(who)(list(request.messages))


def _tell(store, who: tuple[str, str, str], *, run_id: str) -> str:
    """His telling (the turn), then the tool's write. Returns the fact's key."""
    name, fact, _ = who
    H.his_turn(store, f"let me tell you something about {name}", run_id=run_id)
    return _remember(store, who, run_id=run_id)


def _remember(store, who: tuple[str, str, str], *, run_id: str) -> str:
    name, fact, _ = who
    got = H.call(store, "remember_fact", {"who": name, "fact": fact, "kind": "life"},
                 run_id=run_id, turn_source="voice")
    assert got["ok"], got
    return str(got["key"])


async def _day(store, gw: Gateway, write, *, until, on_card=None,
               kicked: list | None = None) -> Any:
    """The day's card job running and installed as the writers' hook; `write`
    (a writer, on a worker thread as the tool's own) kicks it; the job's runs
    are awaited until `until(job)` holds. No nightly leg runs."""
    job = page_reads.CardDayJob(store, gw, on_card=on_card)

    def hook(pid: str) -> None:
        if kicked is not None:
            kicked.append(pid)
        job.kick(pid)

    pages.on_card_due(hook)
    task = asyncio.create_task(job.run())
    try:
        while job.ran is None:
            await asyncio.sleep(0)
        await asyncio.to_thread(write, job)

        async def runs() -> None:
            while not until(job):
                await job.ran.wait()
                job.ran.clear()

        await asyncio.wait_for(runs(), 60.0)  # a fuse, not an order
    finally:
        pages.on_card_due(None)
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
    return job


def _carded(*pids: str):
    return lambda job: set(pids) <= set(job.written)


def test_a_page_minted_now_has_a_card_and_a_whole_name_turn_draws_it(store) -> None:
    brain = sealed_brain(store)
    _clocked(brain)
    marta = pages.person_id(MARTA[0])
    H.his_turn(store, "let me tell you something about Marta", run_id="run-m")
    #: The turn raised the re-seal's flag; the card must raise it again.
    brain.mind_reseal.dirty = False
    gw = Gateway(_cards_by_row)
    job = asyncio.run(_day(store, gw, lambda job: _remember(store, MARTA, run_id="run-m"),
                           until=_carded(marta), on_card=page_reads.owe_reseal(brain)))
    page = pages.load_page(store, marta)
    assert page_cards.has_card(page) and job.runs >= 1, page
    from brain.gateway import AMBIENT_PRIORITY

    assert [r.priority for r in gw.requests] == [AMBIENT_PRIORITY]
    assert gw.requests[0].tags["consumer"] == page_cards.CONSUMER
    #: THE EXISTING REFRESH PATH: the card owes the off-turn re-seal, whose
    #: `reseal_prelude` sets the assembler's `pages_on_turn`; no nightly run.
    assert brain.mind_reseal.dirty, "the card owes the re-seal"
    assert marta not in [e["id"] for e in brain.assembler.pages_on_turn]
    result = asyncio.run(brain.mind_reseal.tick())
    assert result is not None and not result.get("held"), result
    assert marta in [e["id"] for e in brain.assembler.pages_on_turn]
    ctx = brain.assembler.build("Is Marta coming over on Saturday?", session_id=SESSION)
    assert "keeps bees" in _slot(ctx, PAGE_ON_TURN_SLOT), "a whole-name turn draws it"


def test_a_reply_arriving_mid_call_cancels_it_and_it_is_asked_after(store) -> None:
    from brain.gateway import deferrable
    from brain.gateway.errors import AmbientAborted

    marta = pages.person_id(MARTA[0])
    carded_at_retry: list[bool] = []

    def answer(request):
        if len(gw.requests) == 1:
            #: His reply becoming certain aborts the call this scope has out.
            deferrable.current().lost.append(page_cards.CONSUMER)
            return AmbientAborted("his onset took the tier", tier="a", priority=1)
        carded_at_retry.append(page_cards.has_card(pages.load_page(store, marta)))
        return _cards_by_row(request)

    gw = Gateway(answer)
    asyncio.run(_day(store, gw, lambda job: _tell(store, MARTA, run_id="run-m"),
                     until=_carded(marta)))
    assert len(gw.requests) == 2, "asked again after the reply"
    assert carded_at_retry == [False], "the cancelled call wrote nothing"
    assert page_cards.has_card(pages.load_page(store, marta))


def test_a_page_with_no_members_gets_no_call(store) -> None:
    kicked: list[str] = []

    def answer(_request):
        return AssertionError("a model call for a page with no members")

    def write(job) -> None:
        at = H.wall(store)
        pages.save_page(store, pages.empty_page("lonely", name="Lonely"), now=at)
        #: The save kicks nothing; a kick by hand still makes no call.
        assert kicked == []
        job.kick("lonely")

    gw = Gateway(answer)
    job = asyncio.run(_day(store, gw, write, until=lambda job: job.runs >= 1,
                           kicked=kicked))
    assert gw.requests == [] and job.written == []
    assert not page_cards.has_card(pages.load_page(store, "lonely"))


def test_two_pages_minted_together_each_get_their_own_card(store) -> None:
    marta, theo = pages.person_id(MARTA[0]), pages.person_id(THEO[0])

    def write(_job) -> None:
        _tell(store, MARTA, run_id="run-m")
        _tell(store, THEO, run_id="run-t")

    gw = Gateway(_cards_by_row)
    asyncio.run(_day(store, gw, write, until=_carded(marta, theo)))
    assert len(gw.requests) == 2, "one call each"
    for request, mine, other in ((r, *((MARTA, THEO) if MARTA[2] in
                                       "\n".join(str(m.get("content")) for m in r.messages)
                                       else (THEO, MARTA))) for r in gw.requests):
        shown = "\n".join(str(m.get("content")) for m in request.messages)
        assert mine[1] in shown and other[1] not in shown, "neither is shown the other's"
    for pid, mine, other in ((marta, MARTA, THEO), (theo, THEO, MARTA)):
        page = pages.load_page(store, pid)
        card = " ".join([page_cards.gist_of(page), page_cards.summary_of(page),
                         *(str(k.get("text")) for k in page.get("known") or ())])
        assert mine[2] in card and other[2] not in card, (pid, card)
        cited = {r for k in page.get("known") or () for r in k.get("refs") or ()}
        assert cited and cited <= {str(m["ref"]) for m in pages.members(page)}, pid
