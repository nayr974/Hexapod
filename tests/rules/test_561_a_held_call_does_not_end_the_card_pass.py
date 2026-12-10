"""BRIEF 561: a held model call does not end the night's card pass.

The 11-19 08:45Z window: 16 cards were due; the third call came back
`GatewayHeld` at 08:46:55Z because he was in a voice turn; the pass stopped
there, 13 pages unreached, and the window reported done at 08:48:12Z with
nearly three hours of it left. A hold is the gateway giving his turn the
model, not a reason to give up the night.

The gateway's own signal that a hold has lifted is `SpeechHold.on_release`
(`brain/scheduler/hold.py`): the pass makes ONE sleeping wait on it, through
the pool's pipe (`GatewayProxy.wait_free`, `NightlyPool._serve`,
`brain.scheduler.nightly.hold_waiter`), bounded by the window's end, and then
asks again. The card-leg tests drive it with a scripted gateway whose
`wait_free` says what the pool's would; the last two drive the real pieces
(a real `SpeechHold` released from another thread, the pool's `_serve`).
Nothing reaches an engine, a live store or a service.
"""

from __future__ import annotations

import asyncio
import logging
import threading
import time
from typing import Any

import pytest
from brain.console import pages_views
from brain.scheduler.hold import SpeechHold
from brain.store import Store
from mind.nightly import GatewayHeld, GatewayProxy, NightlyPool

from mind import page_cards, page_links, pages
from tests.rules import pages_harness as H

#: Five people, one fact each: five pages, five cards due, none written.
PEOPLE = (("Allison", "Allison is his partner"), ("Bruno", "Bruno is his brother"),
          ("Chloe", "Chloe is his neighbour"), ("Dmitri", "Dmitri is his colleague"),
          ("Esme", "Esme is his niece"))


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "pages-561.db") as handle:
        yield handle


def any_card(messages: Any) -> dict[str, Any]:
    """A card over whatever row the call was shown first."""
    shown = H.shown_rows(messages)
    tok, line = next(iter(shown.items()))
    return {"gist": "someone he knows", "gist_from": [1],
            "summary": "Someone he knows.", "summary_from": [1],
            "known": [{"text": line[:80] or "someone he knows", "refs": [tok]}],
            "missing": [], "unsure": [], "not_about": []}


def page_of(messages: Any) -> str:
    head = messages[-1]["content"].splitlines()[0]
    return head.removeprefix("Page: ").split(" (")[0]


class Scripted(H.Gateway):
    """A scripted nightly gateway with the pool's `wait_free`: each entry of
    `frees` is what one wait returns (True: the hold lifted; False: the
    window ended first). Records the pages each call was for, in order."""

    def __init__(self, *replies: Any, frees: tuple[bool, ...] = ()) -> None:
        super().__init__(*replies)
        self.frees = list(frees)
        self.waits = 0
        self.pages: list[str] = []

    def complete_json(self, messages, schema, **kw):
        self.pages.append(page_of(messages))
        return super().complete_json(messages, schema, **kw)

    def wait_free(self) -> bool:
        self.waits += 1
        if not self.frees:
            raise AssertionError("an unscripted wait")
        return self.frees.pop(0)


def held() -> GatewayHeld:
    return GatewayHeld("tier a: page_cards is ambient (priority 2) and the robot is speaking")


def five_pages(store) -> float:
    at = H.wall(store)
    for who, fact in PEOPLE:
        H.told_fact(store, who, fact, run_id=f"run-{who.lower()}")
    H.run_pages(store, at)
    due = page_cards.due_pages(store, now=H.night_now(at))
    assert len(due) == 5, [p["id"] for p in due]
    return at


# ------------------------------------------------ 1. the pass waits and goes on


def test_a_hold_on_the_third_of_five_calls_still_ends_in_five_cards(store) -> None:
    """The third call is held; the pass waits once on the gateway's signal,
    asks that page again, and writes all five cards."""
    at = five_pages(store)
    gw = Scripted(any_card, any_card, held(), any_card, any_card, any_card, frees=(True,))

    out = H.run_cards(store, at, gw)

    assert len(out["written"]) == 5, out
    assert out["unreached"] == [] and out["ok"] is True
    assert gw.waits == 1, "one sleeping wait for the one hold"
    assert gw.pages[2] == gw.pages[3], "the held page is asked again once the hold lifts"
    assert out["held"] == 1
    for pid in out["written"]:
        assert page_cards.has_card(pages.load_page(store, pid))


# --------------------------------- 2. held to the window's end: first next night


def test_a_hold_to_the_windows_end_leaves_the_rest_due_and_first_next_night(store) -> None:
    """Held on the second call and the window ends during the wait: the held
    page and the three after it are left due and unchanged, and the next
    night asks them before a page that would otherwise go first."""
    at = five_pages(store)
    gw = Scripted(any_card, held(), frees=(False,))

    out = H.run_cards(store, at, gw)

    assert len(out["written"]) == 1 and gw.waits == 1
    left = list(out["unreached"])
    assert len(left) == 4, out
    held_page = pages.load_page(store, left[0])
    assert held_page is not None and page_cards.wants_card(held_page)
    assert not page_cards.has_card(held_page)
    assert held_page.get("unreached_at"), "the held page goes first the next night"
    assert "card_try" not in held_page, "a held call leaves its page unchanged"
    for pid in left:
        assert pages.load_page(store, pid).get("unreached_at")

    #: The next night: a new page whose id sorts ahead of all four.
    H.told_fact(store, "Aaron", "Aaron is his cousin", run_id="run-aaron")
    H.run_pages(store, at)
    order = [str(p["id"]) for p in page_cards.due_pages(store, now=H.night_now(at))]
    assert "aaron" in order
    assert set(order[:4]) == set(left), order


# ------------------------------------------------------ 3. a hold is no WARNING


def test_a_hold_writes_no_warning_and_one_info_line_with_the_count(store, caplog) -> None:
    at = five_pages(store)
    gw = Scripted(any_card, held(), any_card, held(), any_card, any_card, any_card,
                  frees=(True, True))

    with caplog.at_level(logging.DEBUG, logger="mind"):
        out = H.run_cards(store, at, gw)

    assert len(out["written"]) == 5
    warnings = [r for r in caplog.records if r.levelno >= logging.WARNING]
    assert warnings == [], [r.getMessage() for r in warnings]
    lines = [r for r in caplog.records if r.levelno == logging.INFO
             and r.name == "mind.page_cards" and "held" in r.getMessage()]
    assert len(lines) == 1, [r.getMessage() for r in lines]
    assert "2 held" in lines[0].getMessage()


# ------------------------------------------------- 4. the list's link counts


def test_the_pages_list_carries_the_links_proposed_kept_and_refused(store) -> None:
    at = five_pages(store)
    assert len(H.run_cards(store, at, Scripted(*[any_card] * 5))["written"]) == 5
    now = H.night_now(at)
    a, b, c = (pages.load_page(store, pid) for pid in ("allison", "bruno", "chloe"))
    #: BRIEF 935: a link is the writer's keep (`judged`); a shared row only proposes.
    page_links.keep_pair(store, a, b, why="they came together", refs=[], source="shared",
                         now=now, judged=True)
    page_links.refuse_pair(store, a, c, why="not the same thing", now=now)
    for p in (a, b, c):
        pages.save_page(store, p, now=now)
    assert page_links.propose_pair(store, "allison", "dmitri", 0.8, now=now)

    listed = pages_views.pages(store)

    by_id = {p["id"]: p for p in listed["pages"]}
    assert by_id["allison"]["links"] == {"proposed": 1, "kept": 1, "refused": 1, "withdrawn": 0}
    assert by_id["bruno"]["links"] == {"proposed": 0, "kept": 1, "refused": 0, "withdrawn": 0}
    assert by_id["chloe"]["links"] == {"proposed": 0, "kept": 0, "refused": 1, "withdrawn": 0}
    assert by_id["dmitri"]["links"] == {"proposed": 1, "kept": 0, "refused": 0, "withdrawn": 0}
    assert by_id["esme"]["links"] == {"proposed": 0, "kept": 0, "refused": 0, "withdrawn": 0}
    #: In total, a pair is counted once, though both its pages hold it.
    assert listed["links"] == {"proposed": 1, "kept": 1, "refused": 1, "withdrawn": 0}


# ------------------------------------------ the live wait path, piece by piece


@pytest.fixture()
def loop():
    running = asyncio.new_event_loop()
    thread = threading.Thread(target=running.run_forever, daemon=True)
    thread.start()
    yield running
    running.call_soon_threadsafe(running.stop)
    thread.join(5)
    running.close()


class _Gateway:
    def __init__(self, hold: SpeechHold) -> None:
        self.ambient_hold = hold


def test_the_wait_sleeps_on_the_holds_release_and_ends_at_the_windows_end(loop) -> None:
    from brain.scheduler.nightly import hold_waiter

    hold = SpeechHold()
    wait = hold_waiter(_Gateway(hold), loop)
    assert wait(5.0) is True, "an open valve is free at once"

    hold.hold("speaking", run_id="r1")
    timer = threading.Timer(0.2, lambda: loop.call_soon_threadsafe(hold.release, "done"))
    timer.start()
    t0 = time.monotonic()
    assert wait(5.0) is True
    assert 0.1 < time.monotonic() - t0 < 3.0, "woken by the release, not by the bound"

    hold.hold("speaking", run_id="r2")
    t0 = time.monotonic()
    assert wait(0.2) is False, "held to the window's end"
    assert time.monotonic() - t0 < 3.0
    timer.join()


def test_the_pool_serves_the_wait_until_the_windows_end_only() -> None:
    asked: list[float] = []

    def waiter(left: float) -> bool:
        asked.append(left)
        return True

    pool = NightlyPool(gateway_call=lambda req: {}, faculties=[])
    proxy = GatewayProxy(pool._serve, "a", 2)
    assert proxy.wait_free() is False, "no signal: the leg yields"
    pool.hold_wait = waiter
    pool.window_end = time.time() - 1.0
    assert proxy.wait_free() is False and asked == [], "the window has closed"
    pool.window_end = time.time() + 600.0
    assert proxy.wait_free() is True
    assert len(asked) == 1 and 0 < asked[0] <= 600.0


def test_call_json_waits_only_when_asked_and_counts_the_holds() -> None:
    """The seam the looping children share (`people.curate`,
    `rituals.relational`, `goals.first_step` and the card leg pass
    `wait_held=True`): held, it waits and asks again; not asked, it returns
    the gateway's own word at once and never waits."""
    from mind.becoming import call_json
    from mind.nightly import HELD_WHY, Digest

    asked = [{"role": "user", "content": "Page: x"}]
    gw = Scripted(held(), {"ok": 1}, frees=(True,))
    detail: dict[str, Any] = {}
    payload, why = call_json(Digest(target_date=H.day_of(time.time()), gateway=gw),
                             asked, {}, detail=detail, wait_held=True)
    assert payload == {"ok": 1} and why == "" and gw.waits == 1 and detail["held"] == 1

    once = Scripted(held())
    payload, why = call_json(Digest(target_date=H.day_of(time.time()), gateway=once), asked, {})
    assert payload is None and why == HELD_WHY and once.waits == 0
