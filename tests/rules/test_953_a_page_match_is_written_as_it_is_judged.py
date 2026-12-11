"""BRIEF 953: a page match is written as it is judged; the night's short legs
run before the long one.

`docs/architecture/personality.md` 5.3. Live 12-10 21:38Z to 12-11: 12,283
Tier B `pages.matched` calls and 0 `page.match_judged` rows, because
`page_reads.file_matched_rows` wrote only after the whole batch and every run
died first (25 restarts, a window cap). Now each row's judgement is written
when it is made, so a run cut by a cancel (a stop, the window's end) loses at
most the call in flight and a judged row is never due again; and the run
ends between rows once its holder's stop began (`holders.stopping`).

The 12-10 nightly: `page_reads`' matched part ran to the job's cap, and
`finding_vectors`, `scene_vectors` and `_run_owed`, ordered after it, never
ran. They now run first.

The embedder and the model are stubs on the brain gateway's own surface;
every stamp is the store's own (`H.wall`) and the day is the note day it
derives (`H.day_of`). No order is decided by a sleep: each test waits on an
event its stub sets.
"""

from __future__ import annotations

import asyncio
import contextlib
import datetime as _dt
from typing import Any

import pytest
from brain.context import page_reads
from brain.scheduler.nightly import NightlyConfig, NightlyWindow
from brain.store import Store, holders
from mind.common import DEFAULT_TZ

from mind import nightly as n
from mind import page_cards, pages
from tests.rules import pages_harness as H
from tests.rules.test_932_what_goes_on_a_page_is_judged_by_meaning import _page, _vec

ROWS = 6
CUT = 3


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "pages-953.db") as handle:
        yield handle


class Gateway:
    """Answers each `pages.matched` call with the Work page until call
    `cut + 1`, which sets `reached` and then waits for ever (until its
    caller's cancel), or, with `holder`, sets the holder's stop on call
    `cut` and answers it."""

    ambient_hold = None

    def __init__(self, work: str, *, cut: int, holder: holders.Holder | None = None) -> None:
        self.work, self.cut, self.holder = work, cut, holder
        self.calls = 0
        self.reached = asyncio.Event()
        self.never = asyncio.Event()

    async def embed(self, texts, **_kw):
        return [_vec(t) for t in texts]

    async def complete_json(self, request):
        self.calls += 1
        if self.holder is not None and self.calls == self.cut:
            self.holder.stopping.set()
        if self.holder is None and self.calls > self.cut:
            self.reached.set()
            await self.never.wait()
        return {"pages": [{"page": self.work, "words": "work"}]}


def _seed(store) -> tuple[dict, float]:
    work = _page(store, "Work")
    for k in range(ROWS):
        H.his_turn(store, f"My work shift number {k} at the plant ran long.")
    return work, H.wall(store)


def _judged(store) -> list[str]:
    return [str(r["json"]["key"]) for r in store.query(
        "ledger", where={"source": pages.LEDGER_SOURCE, "event": pages.EV_MATCH_JUDGED})]


def _due(store, at: float) -> set[str]:
    return {str(i["key"]) for i in pages.due_matched(store, H.day_of(at), tz=DEFAULT_TZ)}


def test_a_run_cut_after_n_judgements_leaves_n_written_and_none_due(store) -> None:
    """RED before: the judgements were written only after the whole batch, so
    a cancel at call N+1 left 0 written and every row due again."""
    work, at = _seed(store)
    assert len(_due(store, at)) == ROWS
    gw = Gateway(work["id"], cut=CUT)

    async def go() -> None:
        task = asyncio.create_task(page_reads.file_matched_rows(
            store, gw, target_date=H.day_of(at), now=H.night_now(at), tz=DEFAULT_TZ))
        await gw.reached.wait()
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task

    asyncio.run(go())
    judged = _judged(store)
    assert len(judged) == CUT, judged
    due = _due(store, at)
    assert not set(judged) & due, (judged, due)
    assert len(due) == ROWS - CUT
    #: Each judged row is on the page it was judged onto.
    on_work = {str(m["ref"]) for m in pages.members(pages.load_page(store, work["id"]))}
    assert set(judged) <= on_work, (judged, on_work)


def test_a_stop_ends_the_run_between_rows_with_what_was_judged_written(store) -> None:
    """The holder's stop begins during call N: the run ends at the next row's
    edge, N written and the rest due. RED before: the stop was not read, every
    row was judged."""
    work, at = _seed(store)
    holder = holders.Holder("test.953")
    gw = Gateway(work["id"], cut=CUT, holder=holder)

    async def go() -> dict[str, Any]:
        with holders.bound(holder):
            return await page_reads.file_matched_rows(
                store, gw, target_date=H.day_of(at), now=H.night_now(at), tz=DEFAULT_TZ)

    got = asyncio.run(go())
    assert gw.calls == CUT, gw.calls
    assert len(_judged(store)) == CUT
    assert len(_due(store, at)) == ROWS - CUT
    assert got["stopped"] is True


# ------------------------------------------------- the night's order


def test_the_short_legs_are_stamped_on_a_night_whose_filing_runs_to_the_end(
        store, monkeypatch) -> None:
    """`page_reads` runs until the window's cap cancels it: `finding_vectors`
    and `scene_vectors` are stamped and `_run_owed` ran before it. RED before:
    they were ordered after it and never ran."""
    wall = _dt.datetime.fromtimestamp(H.wall(store), _dt.UTC)
    at = _dt.datetime.combine(wall.date(), _dt.time(2, 0), tzinfo=_dt.UTC)
    monkeypatch.setattr(page_cards, "window_clock", lambda: at.timestamp())
    owed: list[_dt.date] = []

    class Embedder:
        async def embed(self, texts, **_kw):
            return [[1.0] + [0.0] * 383 for _ in texts]

    window = NightlyWindow(store=store, gateway=Embedder(),
                           pool=n.NightlyPool(faculties=[], size=1),
                           config=NightlyConfig(gateway=True), session_id=H.SESSION)

    async def go() -> None:
        filing = asyncio.Event()
        never = asyncio.Event()

        async def page_reads_leg(_day, _now):
            filing.set()
            await never.wait()
            return {}

        real_owed = window._run_owed

        async def run_owed(day):
            owed.append(day)
            return await real_owed(day)

        monkeypatch.setattr(window, "_page_reads", page_reads_leg)
        monkeypatch.setattr(window, "_run_owed", run_owed)
        task = asyncio.create_task(window.run_window(at=at))
        await filing.wait()
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task

    asyncio.run(go())
    for leg in ("page_vectors", "finding_vectors", "scene_vectors"):
        rows = [r for r in store.query("jobs", where={"key": {"like": f"nightly:{leg}@%"}})]
        assert len(rows) == 1, leg
    assert len(owed) == 1, owed
    assert not list(store.query("jobs", where={"key": {"like": "nightly:page_reads@%"}}))
