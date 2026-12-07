"""BRIEF 871: a cardless page that needs a digest first gets it by day.

`docs/architecture/personality.md` 5.3 / 3.9 (a). 869's day card job
(`page_reads.CardDayJob`, kicked by `save_page`) answered "digest first" for
a page whose rows passed the card call's bound, and left it to the night. Now
its kick, for such a page, makes THE NIGHT LEG'S OWN DIGEST CALL
(`page_cards.ask_digest`: `DIGEST_SCHEMA`, consumer `pages.digest`), one span
after another, each through 869's deferrable `card_call` (it yields to a
reply and is asked again after it), until the page fits its bound
(`digest_span` is None), and then 869's card call. The resume point is the
page as stored: a span written is never planned again. No timer, no count;
the night leg is unchanged.

The bound is made small for the test (`INPUT_TOKENS`, as `test_pages_07`), so
a score of short facts is "more than one call can hold"; the rule is the
same. The model is a scripted stub on the brain gateway's surface; NO model
call.
"""

from __future__ import annotations

import asyncio
import contextlib
import threading
from typing import Any

import pytest
from brain.context import page_reads
from brain.context.assembly import PAGE_ON_TURN_SLOT
from brain.store import Store

from mind import page_cards, pages
from tests.rules import pages_harness as H
from tests.rules.live_state import no_live_state_dir  # noqa: F401
from tests.rules.test_404_what_is_on_its_mind_reaches_the_prompt import (
    SESSION,
    _clocked,
    sealed_brain,
)

THINGS = ("knitting", "sailing", "pottery", "chess", "baking", "cycling", "birdsong",
          "crosswords", "gardening", "archery", "fencing", "rowing", "origami", "juggling",
          "kayaking", "skating", "falconry", "beekeeping", "calligraphy", "astronomy")


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "pages-871.db") as handle:
        yield handle


@pytest.fixture()
def small_bound(monkeypatch):
    monkeypatch.setattr(page_cards, "INPUT_TOKENS", 120)
    monkeypatch.setattr(page_cards, "SPAN_TOKENS", 60)


class Gateway:
    """The brain gateway's surface: `complete_json(request)`, async. `answer`
    returns a reply, an exception to raise, or an awaitable to await."""

    ambient_hold = None

    def __init__(self, answer: Any) -> None:
        self.answer = answer
        self.requests: list[Any] = []

    async def complete_json(self, request):
        self.requests.append(request)
        got = self.answer(request)
        if isinstance(got, BaseException):
            raise got
        if asyncio.iscoroutine(got):
            return await got
        return got


def _consumer(request) -> str:
    return str(request.tags.get("consumer"))


def _digests(gw: Gateway) -> list[Any]:
    return [r for r in gw.requests if _consumer(r) == page_cards.DIGEST_CONSUMER]


def _shown(request) -> frozenset[str]:
    """The rows' lines a call was shown, by their words."""
    return frozenset(H.shown_rows(list(request.messages)).values())


def digest_reply(request) -> dict:
    """A scripted digest: one line citing every row it was shown."""
    rows = H.shown_rows(list(request.messages))
    assert rows, "a digest call with no rows"
    return {"lines": [{"text": "They keep many pastimes", "refs": list(rows)}]}


def answer_all(request):
    if _consumer(request) == page_cards.DIGEST_CONSUMER:
        return digest_reply(request)
    text = "\n".join(str(m.get("content") or "") for m in request.messages)
    name = "Marta" if "Marta" in text else "Theo"
    newest = f"{name} likes {THINGS[-1]}"
    return H.card_reply(known=[(f"{name} likes {THINGS[-1]}", [newest])],
                        gist=f"{name}: many pastimes",
                        summary=f"{name} keeps many pastimes.")(list(request.messages))


def seed(store, name: str, n: int = len(THINGS) - 1) -> str:
    """A cardless page with `n` facts on it, filed with no day job hooked."""
    for i, thing in enumerate(THINGS[:n]):
        H.told_fact(store, name, f"{name} likes {thing}", kind="pref",
                    run_id=f"run-{name}-{i}")
    page = pages.load_page(store, pages.person_id(name))
    assert page is not None and not page_cards.has_card(page)
    return str(page["id"])


def last_fact(store, name: str) -> None:
    """The write that kicks the day's job: one more member."""
    H.told_fact(store, name, f"{name} likes {THINGS[-1]}", kind="pref",
                run_id=f"run-{name}-last")


def over_bound(store, pid: str) -> bool:
    from mind.common import DEFAULT_TZ
    from mind.reach_out import robot_day

    page = pages.load_page(store, pid)
    #: The day `first_card` reads by, from the store's own stamp.
    day = robot_day(H.wall(store), DEFAULT_TZ)
    return page_cards.digest_span(page, page_cards.all_rows(store, page, day=day)) is not None


async def _job(store, gw: Gateway, write, *, on_card=None) -> page_reads.CardDayJob:
    """The day's card job running and hooked; `write` (on a worker thread, as
    the tool's own) kicks it; returns once every page kicked has its
    outcome. No nightly leg runs."""
    job = page_reads.CardDayJob(store, gw, on_card=on_card)
    job.kicked = []

    def hook(pid: str) -> None:
        job.kicked.append(pid)
        job.kick(pid)

    pages.on_card_due(hook)
    task = asyncio.create_task(job.run())
    try:
        while job.ran is None:
            await asyncio.sleep(0)
        await asyncio.to_thread(write, job)

        async def settled() -> None:
            while True:
                await job.ran.wait()
                job.ran.clear()
                #: Every page kicked has its outcome (a run's `once` takes
                #: its pages synchronously after the event, so the queue
                #: alone cannot say a run is still under way).
                got = getattr(job, "got", None)
                if got is None and not job._pending and not job._due.is_set():
                    return  # c33d0c7e8's job keeps no outcomes (the red run)
                if got is not None and set(job.kicked) <= {g["pid"] for g in got}:
                    return

        await asyncio.wait_for(settled(), 60.0)  # a fuse, not an order
    finally:
        pages.on_card_due(None)
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
    return job


# ------------------------------------------------------------------ the tests


def test_a_page_minted_over_its_bound_has_a_digest_and_a_card_and_is_drawn(
        store, small_bound) -> None:
    brain = sealed_brain(store)
    _clocked(brain)
    marta = seed(store, "Marta")
    assert over_bound(store, marta), "the setup is not over the bound"
    brain.mind_reseal.dirty = False
    gw = Gateway(answer_all)
    job = asyncio.run(_job(store, gw, lambda _j: last_fact(store, "Marta"),
                           on_card=page_reads.owe_reseal(brain)))
    page = pages.load_page(store, marta)
    assert page_cards.live_digests(page), ("no digest by day", job.got)
    assert page_cards.has_card(page), ("no card by day", job.got)
    assert not over_bound(store, marta), "the page fits its bound"
    consumers = [_consumer(r) for r in gw.requests]
    assert consumers[-1] == page_cards.CONSUMER
    assert set(consumers[:-1]) == {page_cards.DIGEST_CONSUMER}, consumers
    from brain.gateway import AMBIENT_PRIORITY

    assert {r.priority for r in gw.requests} == {AMBIENT_PRIORITY}
    #: Every digest line cites the page's own rows.
    members = {str(m["ref"]) for m in pages.members(page)}
    for digest in page_cards.live_digests(page):
        assert digest["refs"] and set(digest["refs"]) <= members
    #: Drawable without a nightly run: the card owes the re-seal.
    assert brain.mind_reseal.dirty
    result = asyncio.run(brain.mind_reseal.tick())
    assert result is not None and not result.get("held"), result
    assert marta in [e["id"] for e in brain.assembler.pages_on_turn]
    ctx = brain.assembler.build("Is Marta coming over on Saturday?", session_id=SESSION)
    slot = next((s.text for s in ctx.slots if s.name == PAGE_ON_TURN_SLOT), "")
    assert "many pastimes" in slot, slot


def test_a_voice_turn_mid_digest_cancels_it_and_the_next_kick_resumes_the_span_left(
        store, small_bound, monkeypatch) -> None:
    from brain.gateway import deferrable
    from brain.gateway.errors import AmbientAborted

    marta = seed(store, "Marta")
    real = page_cards.first_card
    done = threading.Event()

    def first_card(*a, **kw):
        try:
            return real(*a, **kw)
        finally:
            done.set()

    monkeypatch.setattr(page_cards, "first_card", first_card)

    async def first() -> tuple[Gateway, bool]:
        hit = asyncio.Event()

        def answer(request):
            n = len(_digests(gw))
            if _consumer(request) != page_cards.DIGEST_CONSUMER or n == 1:
                return answer_all(request)
            if n == 2:
                #: His reply becoming certain aborts the call in flight.
                deferrable.current().lost.append(page_cards.DIGEST_CONSUMER)
                return AmbientAborted("his onset took the tier", tier="a", priority=1)
            #: Asked again after the reply: and the brain shuts down mid-call.
            hit.set()
            return asyncio.Event().wait()

        gw = Gateway(answer)
        job = page_reads.CardDayJob(store, gw)
        pages.on_card_due(job.kick)
        task = asyncio.create_task(job.run())
        try:
            while job.ran is None:
                await asyncio.sleep(0)
            await asyncio.to_thread(last_fact, store, "Marta")
            waits = {asyncio.ensure_future(hit.wait()), asyncio.ensure_future(job.ran.wait())}
            _, pending = await asyncio.wait(waits, timeout=60.0,
                                            return_when=asyncio.FIRST_COMPLETED)
            for w in pending:
                w.cancel()
        finally:
            pages.on_card_due(None)
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
        return gw, hit.is_set()

    gw1, hit = asyncio.run(first())
    assert hit, ("no digest call was cut off", [_consumer(r) for r in gw1.requests])
    assert done.wait(60.0), "the worker did not end"  # a fuse, not an order
    cut = _digests(gw1)
    assert len(cut) == 3
    assert _shown(cut[1]) == _shown(cut[2]), "the aborted call is asked again on its span"
    assert _shown(cut[0]) != _shown(cut[1])
    page = pages.load_page(store, marta)
    #: What was written stands; the cut call wrote nothing.
    (kept,) = page_cards.live_digests(page)
    assert not page_cards.has_card(page)

    gw2 = Gateway(answer_all)
    asyncio.run(_job(store, gw2, lambda job: (job.kicked.append(marta), job.kick(marta))))
    page = pages.load_page(store, marta)
    assert page_cards.has_card(page)
    again = _digests(gw2)
    assert again and _shown(again[0]) == _shown(cut[1]), "resumed at the span not digested"
    answered = [_shown(cut[0]), *(_shown(r) for r in again)]
    seen: set[str] = set()
    for rows in answered:
        assert not rows & seen, "a row digested twice"
        seen |= rows
    held = [d["refs"] for d in page_cards.live_digests(page)]
    assert kept["id"] in [d["id"] for d in page_cards.live_digests(page)]
    flat = [r for refs in held for r in refs]
    assert len(flat) == len(set(flat)), "a row under two digests"
    assert len(held) == len(answered)


def test_two_pages_over_their_bound_each_get_their_own_digest(store, small_bound) -> None:
    marta, theo = seed(store, "Marta"), seed(store, "Theo")

    def write(_job) -> None:
        last_fact(store, "Marta")
        last_fact(store, "Theo")

    gw = Gateway(answer_all)
    job = asyncio.run(_job(store, gw, write))
    by_page: dict[str, list[frozenset[str]]] = {"Marta": [], "Theo": []}
    for request in _digests(gw):
        shown = _shown(request)
        mine = {"Marta" if "Marta" in line else "Theo" for line in shown}
        assert len(mine) == 1, ("a digest shown two pages' rows", shown)
        by_page[mine.pop()].append(shown)
    assert by_page["Marta"] and by_page["Theo"], (by_page, job.got)
    for pid in (marta, theo):
        page = pages.load_page(store, pid)
        assert page_cards.live_digests(page) and page_cards.has_card(page), (pid, job.got)
        members = {str(m["ref"]) for m in pages.members(page)}
        for digest in page_cards.live_digests(page):
            assert set(digest["refs"]) <= members, pid


def test_a_page_under_its_bound_makes_no_digest_call(store, small_bound) -> None:
    marta = seed(store, "Marta", n=1)
    assert not over_bound(store, marta)
    gw = Gateway(answer_all)
    job = asyncio.run(_job(store, gw, lambda _j: last_fact(store, "Marta")))
    assert [_consumer(r) for r in gw.requests] == [page_cards.CONSUMER]
    got = [g for g in job.got if g["pid"] == marta]
    assert got and got[-1]["written"] and got[-1]["digested"] == 0, got
    page = pages.load_page(store, marta)
    assert page_cards.has_card(page) and not page.get("digests")
