"""Brief 905: his turn's live reads do not queue behind ambient work.

Live 12-08: 9 of 10 slow voice turns carried 878-1,869 ms in `ahead_ms`, 7 of
them inside 21:54-22:02Z, after 900's landed warm began starting a seal and a
warm at every reply, while the reply plays. The reads take no seal's lock
(`Brain._prefix_lock` is never taken on that path) and no store writer's lock
(WAL read connections, 491). What they waited behind was the seal's store
work: the warm's `assembler.build` read every live block ON THE LOOP (no
reads taken ahead), so his turn's reads, done on their worker, could not
resume the turn until the warm's build gave the loop back. The warm now takes
its reads ahead on a worker too (`assembly.read_ambient`).

1. a voice turn arriving while a fake seal's warm holds a live read for 1 s
   has `ahead_ms` under its usual figure (the same turn with no seal);
2. the laps inside `ahead_ms` (`ahead_laps.LAPS`) are each present and sum
   to `ahead_ms`;
3. the reply's prompt is byte-equal to the one built with no seal running,
   and the warm's prompt is the one it built on the loop before.

Real `Store` on tmp_path and the production assembler; 896's harness.
"""

from __future__ import annotations

import asyncio
import contextvars
import json
import threading
import time

import pytest
from brain.context import assembly as assembly_mod
from brain.store import Store

from mind import subject
from tests.rules.live_state import no_live_state_dir  # noqa: F401
from tests.rules.test_667_recall_keeps_its_deadline import KETTLE, SESSION, Gateway
from tests.rules.test_896_every_wait_before_the_request_has_a_leg import (
    engine_for,
    his_turn,
    the_row,
)

#: The fake seal's hold on the contended resource.
SEAL_S = 1.0
#: The warm's text (`app.WARM_TEXT`'s role: a build no one speaks).
WARM_TEXT = "(warm)"
#: Set inside the fake seal: its reads are the slow ones.
IN_SEAL: contextvars.ContextVar[bool] = contextvars.ContextVar("in_seal", default=False)
#: Over the usual figure a turn's `ahead_ms` may run (scheduling noise).
SLACK_MS = 250.0
WITHIN_MS = 1.0
#: The laps, pinned by name: the readers key on them.
LAPS = (
    "ahead_wait_ms", "ahead_states_ms", "ahead_entities_ms", "ahead_events_ms",
    "ahead_lexicon_ms", "ahead_own_line_ms", "ahead_bid_ms", "ahead_log_check_ms",
    "ahead_sight_ms", "ahead_thread_ms", "ahead_ask_which_ms", "ahead_ask_working_ms",
    "ahead_tail_ms", "ahead_other_ms", "ahead_return_ms",
)


def _store(path):
    handle = Store.open(path)
    handle.append("turns", {"session_id": SESSION, "turn_seq": 0, "role": "user",
                            "text": KETTLE, "speaker": "ryan", "source": "voice"},
                  writer="test")
    return handle


async def _seal_build(asm) -> object:
    """The fake seal's warm build: the production one (`build_ambient`), or,
    before 905, the warm's own shape (`Brain.warm_prefix`): a synchronous
    `assembler.build` on the loop, reading every live block there."""
    IN_SEAL.set(True)
    build = getattr(assembly_mod, "build_ambient", None)
    if build is not None:
        return await build(asm, WARM_TEXT, session_id=SESSION)
    return asm.build(WARM_TEXT, session_id=SESSION)


async def _turn(tmp_path, name: str, *, seal: bool, monkeypatch,
                whole_recall: bool = False) -> tuple[dict, Gateway]:
    """One voice turn on its own store; with `seal`, a fake seal's warm
    starts while his reads are on their worker, and one of its live reads
    holds `SEAL_S`. `whole_recall`: recall has no wall deadline (the engine's
    wait and recall's own budget), so it always lands whole, however loaded
    the box is."""
    loop = asyncio.get_running_loop()
    store = _store(tmp_path / f"hexapod-905-{name}.db")
    try:
        gateway = Gateway(["Yes, it did."])
        engine = engine_for(store, gateway)
        if whole_recall:
            engine.recall_deadline_s = None
        asm = engine.assembler
        real_lexicon = subject.lexicon

        def lexicon(*args, **kwargs):
            if IN_SEAL.get():
                time.sleep(SEAL_S)
            return real_lexicon(*args, **kwargs)

        monkeypatch.setattr(subject, "lexicon", lexicon)
        seals: list[asyncio.Future] = []
        real_take = asm.take_ahead

        def take(session_id, **kwargs):
            if seal and not seals and not IN_SEAL.get():
                #: The seal's warm starts as his reads begin (900: at the
                #: reply's landing, while it plays).
                started = threading.Event()

                def start() -> None:
                    seals.append(asyncio.ensure_future(_seal_build(asm)))
                    loop.call_soon(started.set)

                loop.call_soon_threadsafe(start)
                started.wait(2.0)
            return real_take(session_id, **kwargs)

        monkeypatch.setattr(asm, "take_ahead", take)
        await his_turn(engine)
        if seals:
            await asyncio.gather(*seals)
        assert bool(seals) == seal
        return the_row(store), gateway
    finally:
        store.close()


def _prompt(gateway: Gateway) -> str:
    req = gateway.requests[0]
    return json.dumps(getattr(req, "messages", None), sort_keys=True, default=str)


@pytest.mark.asyncio
async def test_a_turn_during_a_seal_reads_in_its_usual_time(tmp_path, monkeypatch):
    usual, _ = await _turn(tmp_path, "quiet", seal=False, monkeypatch=monkeypatch)
    during, _ = await _turn(tmp_path, "seal", seal=True, monkeypatch=monkeypatch)
    usual_ms, during_ms = usual["legs"]["ahead_ms"], during["legs"]["ahead_ms"]
    assert during_ms < usual_ms + SLACK_MS, (usual_ms, during_ms, during["legs"])
    assert during_ms < SEAL_S * 1000 / 2, during["legs"]


@pytest.mark.asyncio
async def test_the_laps_sum_to_ahead_ms(tmp_path, monkeypatch):
    for name, seal in (("quiet", False), ("seal", True)):
        row, _ = await _turn(tmp_path, f"laps-{name}", seal=seal, monkeypatch=monkeypatch)
        legs = row["legs"]
        missing = [k for k in LAPS if legs.get(k) is None]
        assert not missing, (missing, legs)
        total = sum(legs[k] for k in LAPS)
        #: Each lap is rounded to 0.1 ms on the row.
        assert abs(total - legs["ahead_ms"]) <= WITHIN_MS, (total, legs)


@pytest.mark.asyncio
async def test_the_prompt_is_the_one_built_with_no_seal(tmp_path, monkeypatch):
    #: One wall clock for both builds, so the prompt's clock lines agree.
    #: 967: THE STORE'S STAMP TOO. A row's `ts` is `store.utcnow` (the real
    #: `datetime.now`, not `time.time`), and recall shows his turn's stamp to
    #: the minute: two stores written a second or more apart (more on a loaded
    #: box) could straddle a minute and the prompts differ by "02:16"/"02:17".
    #: And RECALL LANDS WHOLE: with its 2 s wall deadline a loaded box let one
    #: build go without the Recall block. Red once in the seam set under load
    #: (12-12 ~01:50Z); each was forced red on acb850c0d's harness.
    from brain.store import store as store_mod

    now = time.time()
    stamp = store_mod.utcnow()
    monkeypatch.setattr(time, "time", lambda: now)
    monkeypatch.setattr(store_mod, "utcnow", lambda: stamp)
    _, quiet = await _turn(tmp_path, "prompt-quiet", seal=False, monkeypatch=monkeypatch,
                           whole_recall=True)
    _, during = await _turn(tmp_path, "prompt-seal", seal=True, monkeypatch=monkeypatch,
                            whole_recall=True)
    assert _prompt(quiet) != "null"
    assert _prompt(during) == _prompt(quiet)


@pytest.mark.asyncio
async def test_the_warm_reads_ahead_and_builds_what_it_built(tmp_path, monkeypatch):
    """The seal's warm takes its reads on a worker (`read_ambient`, through
    `build_ambient`) and its prompt is byte-equal to the one it built
    reading on the loop; the warm (`Brain.warm_prefix`) reads through it."""
    import inspect

    from brain.app import Brain

    now = time.time()
    monkeypatch.setattr(time, "time", lambda: now)
    store = _store(tmp_path / "hexapod-905-warm.db")
    try:
        asm = engine_for(store, Gateway(["Yes."])).assembler
        build = getattr(assembly_mod, "build_ambient", None)
        assert build is not None
        on_loop = asm.build(WARM_TEXT, session_id=SESSION)
        ahead = await build(asm, WARM_TEXT, session_id=SESSION)
        assert (json.dumps(ahead.messages, sort_keys=True, default=str)
                == json.dumps(on_loop.messages, sort_keys=True, default=str))
    finally:
        store.close()
    #: 908: through `Brain._warm_reads`, which holds the read to the stop.
    assert "_warm_reads(" in inspect.getsource(Brain.warm_prefix)
    assert "read_ambient(" in inspect.getsource(Brain._warm_reads)
