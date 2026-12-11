"""BRIEF 599 (decision 216), the nightly half: the legs and their embeds.

598 left the night out ("nightly legs are not aborted"), and a night's call
on Tier A at priority 2 was neither held by the reply hold (it asks `held()`,
which is down until a reply's first token) nor reachable by
`abort_deferrable`; a `stream_json` call past its prefill was exempt even
from the voice admission's abort; and an abort the child did see was a
failed call, a spent attempt.

The same one mechanism, no more: the pool parent's `issue` refuses a call as
a hold while a reply is coming (the child's one wait, `through_holds` ->
`hold_waiter`, now sleeps on the hold's `on_clear`: either hold's release),
and runs each call inside a deferrable scope, so a reply becoming certain
aborts it -- past its prefill or not -- and the child reads that abort as a
hold too (`failure_reply`): it waits, asks again, and a window that ends
first leaves a held leg (564), never an attempt. The embeds do not start a
batch while a reply is coming.

The pool is the real one with `_child` in process (562's `served_runner`),
the parent's call is the real `gateway_caller` on a real loop in a thread,
and the wire under it is 599's fake gateway. Each test seen RED before 599.
"""

from __future__ import annotations

import asyncio
import threading
import time
from typing import Any

import pytest
from brain.scheduler.hold import SpeechHold
from brain.store import Store
from mind.nightly import DONE, Faculty, NightlyPool, failure_reply

from mind import becoming

from .test_562_a_held_single_call_leg_is_offered_again import (
    DIGEST,
    MOOD,
    READ_ALL,
    cited_reply,
    seed_turn,
    served_runner,
    the_day,
)
from .test_599_a_voice_turn_cancels_everything_else_that_can_delay_it import (
    RUN,
    Wire,
    _coming,
    _over,
)


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod-599-nightly.db") as handle:
        yield handle


@pytest.fixture()
def loop():
    running = asyncio.new_event_loop()
    thread = threading.Thread(target=running.run_forever, daemon=True)
    thread.start()
    yield running
    running.call_soon_threadsafe(running.stop)
    thread.join(5)
    running.close()


def on_loop(loop, fn, *args) -> Any:
    """Run `fn` on the brain's loop (the hold and the wire live there)."""
    async def go():
        return fn(*args)
    return asyncio.run_coroutine_threadsafe(go(), loop).result(5)


def until(predicate, timeout: float = 5.0) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if predicate():
            return True
        time.sleep(0.005)
    return predicate()


def _wire(hold: SpeechHold) -> Wire:
    def reply(req):
        #: BRIEF 952: the digest as cited claims; 952r (1): their second read.
        consumer = str((req.tags or {}).get("consumer"))
        if "comprehend" in consumer:
            return cited_reply(DIGEST)
        return READ_ALL if "second_read" in consumer else MOOD
    return Wire(hold, reply)


def _night(store, loop, wire: Wire):
    """The real `becoming` and `mood_integrate` legs on the real pool, served
    by the real `gateway_caller` and `hold_waiter` over `wire`; started on a
    thread, as the brain runs the pool."""
    from brain.scheduler.nightly import gateway_caller, hold_waiter

    pool = NightlyPool(
        gateway_call=gateway_caller(wire, loop, timeout_s=30.0), size=1,
        faculties=[
            Faculty(name="becoming", run=becoming.nightly, timeout_s=60.0, deps=(),
                    tier="a", priority=2, order=30),
            Faculty(name="mood_integrate", run=becoming.nightly_mood, timeout_s=60.0,
                    deps=("becoming",), tier="a", priority=2, order=42),
        ])
    pool._runner = served_runner(pool)
    wait = hold_waiter(wire, loop)
    pool.hold_wait = wait
    pool.window_end = time.time() + 600.0
    day = the_day()
    seed_turn(store, day)
    box: dict[str, Any] = {}
    thread = threading.Thread(target=lambda: box.update(
        out=pool.run(store, target_date=day, resume=False)), daemon=True)
    thread.start()
    return thread, box


def _answer(loop, wire: Wire, asked: int) -> None:
    assert until(lambda: wire.asked >= asked), (wire.asked, asked)
    on_loop(loop, wire.answer)


def _runs(box) -> dict[str, Any]:
    return {f["name"]: f for f in box["out"]["faculties"]}


def test_a_nightly_call_in_flight_is_aborted_held_and_asked_again_after_the_reply(
        store, loop) -> None:
    """Comprehend's Tier A call (priority 2) is out when a reply becomes
    certain. It is aborted; the leg does not fail and spends no attempt: it
    waits out the reply on the one wait and asks again after the last audio,
    and the night goes on to DONE. RED before 599: the call was not
    deferrable, and an abort reached the child as a failed call."""
    hold = SpeechHold()
    wire = _wire(hold)
    thread, box = _night(store, loop, wire)
    assert until(lambda: wire.asked == 1), "comprehend's call is not out"
    on_loop(loop, _coming, hold, wire)
    assert until(lambda: wire.out[0].future.cancelled()), "the nightly call ran on"
    time.sleep(0.2)
    assert wire.asked == 1, "the leg asked again while the reply was coming"
    assert thread.is_alive(), "the aborted leg ended"
    on_loop(loop, _over, hold)
    _answer(loop, wire, 2)
    _answer(loop, wire, 3)
    _answer(loop, wire, 4)  # 952r (1): comprehend, its second read, then mood
    thread.join(10)
    runs = _runs(box)
    assert runs["becoming"]["state"] == DONE, runs["becoming"]
    assert runs["mood_integrate"]["state"] == DONE, runs["mood_integrate"]
    assert becoming.load_row(store)["digest"]["events"] == DIGEST["events"]


def test_a_nightly_call_due_while_a_reply_is_coming_starts_after_its_last_audio(
        store, loop) -> None:
    """A reply is coming (no first token yet, so `held()` is down) when the
    night's first call falls due: it does not leave the parent until the last
    audio. RED before 599: the call went at once."""
    hold = SpeechHold()
    wire = _wire(hold)
    on_loop(loop, hold.reply_coming, RUN)
    thread, box = _night(store, loop, wire)
    time.sleep(0.3)
    assert wire.asked == 0, "a nightly call started while a reply was coming"
    on_loop(loop, _over, hold)
    _answer(loop, wire, 1)
    _answer(loop, wire, 2)
    _answer(loop, wire, 3)  # 952r (1): comprehend, its second read, then mood
    thread.join(10)
    assert _runs(box)["becoming"]["state"] == DONE


def test_an_aborted_nightly_call_is_a_hold_to_the_child_never_an_attempt() -> None:
    """The pipe's word for an abort is `held` (564: a held leg is carried and
    is not an attempt; a failed one is). RED before 599."""
    from brain.gateway import AmbientAborted

    got = failure_reply(AmbientAborted("tier a: aborted (reply coming)", tier="a",
                                       priority=2))
    assert got["held"] is True, got


@pytest.mark.asyncio
async def test_the_page_vectors_batch_due_while_a_reply_is_coming_starts_after(
        store, monkeypatch) -> None:
    """The night's embed batch does not start while a reply is coming; one in
    flight is a CPU thread that cannot be cancelled (it is not). RED before
    599."""
    from brain.context import page_vectors

    hold = SpeechHold()
    wire = Wire(hold)
    monkeypatch.setattr(page_vectors, "stale", lambda _s: [("p1", "a page", "x")])
    monkeypatch.setattr(page_vectors, "_write", lambda _s, rows, _m, _t: len(rows))
    assert hold.reply_coming(RUN)
    task = asyncio.ensure_future(page_vectors.embed_pages(store, wire, now=time.time()))
    for _ in range(50):
        await asyncio.sleep(0.004)
    assert wire.embeds == [], "a page was embedded while a reply was coming"
    _over(hold)
    out = await asyncio.wait_for(task, 5.0)
    assert out["embedded"] == 1, out


@pytest.mark.asyncio
async def test_the_scene_vectors_batch_due_while_a_reply_is_coming_starts_after(
        store, monkeypatch) -> None:
    """592's backfill leg: the same. RED before 599."""
    from brain.mind_loop import notice

    hold = SpeechHold()
    wire = Wire(hold)
    monkeypatch.setattr(notice, "missing", lambda _s, session_id=None: [
        ("scene", 1, "x", "Ryan at the desk")])
    monkeypatch.setattr(notice, "_write_batch", lambda _s, batch, _v: len(batch))
    assert hold.reply_coming(RUN)
    task = asyncio.ensure_future(notice.backfill(store, wire, session_id="bench-599"))
    for _ in range(50):
        await asyncio.sleep(0.004)
    assert wire.embeds == [], "a scene line was embedded while a reply was coming"
    _over(hold)
    out = await asyncio.wait_for(task, 5.0)
    assert out["embedded"] == 1, out
