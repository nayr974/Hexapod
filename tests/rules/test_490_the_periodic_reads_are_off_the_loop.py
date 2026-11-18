"""BRIEF 490 (1), the periodic half: timer-driven store reads off the loop.

The console's half is `tests/contract/test_490_no_store_read_on_the_loop.py`.
These are the periodic tasks on the brain's loop whose store SCANS ran on it
(the scheduler runs every job's handler on the loop, so a job's synchronous
read is the loop's):

* `deliver.await_terminal` -- the `runs` poll, every 0.2 s for up to the whole
  wake or delivery timeout (`mind_propose`, `mind_deliver`, the inner life's
  pass), and the `turns` read after it;
* `Subconscious.run` -- the `ledger` and `turns` scans past its cursor, every
  `WATCH_S` (2 s);
* `InnerLife.run` -- `take_readings` (three `_conn.execute` scans) and the
  cursor, every 60 s;
* `MindLoop.run_deliver` -- `residents.reflective_open` (a `turns` query) was
  an argument to `to_thread`, so it ran on the loop before the thread did;
* `Brain.reseal_prelude` -- `prelude_for_store` (the day boundary, the session
  id, the curiosity scan), every 120 s when owed;
* `InnerLife._mull(topic=)` -- 544: `page_cards.card_for`, the subject's page
  card for the pass.

Each arm records, for the read it names, whether the calling thread was
running an event loop (488's `LoopSpy` idea). Seen to fail first: on the
pre-490 tree every read below was on the loop.
"""

from __future__ import annotations

import ast
import asyncio
import inspect
from pathlib import Path
from typing import Any

import pytest
from brain.store import Store

pytestmark = pytest.mark.asyncio

SESSION = "bench-490"


def _on_loop() -> bool:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return False
    return True


class LoopSpy:
    """The store, with every `query` noted as (table, on the loop)."""

    def __init__(self, store: Any) -> None:
        self._store = store
        self.queries: list[tuple[str, bool]] = []

    def __getattr__(self, name: str) -> Any:
        found = getattr(self._store, name)
        if name != "query":
            return found

        def query(table: str, *args: Any, **kwargs: Any) -> Any:
            self.queries.append((table, _on_loop()))
            return found(table, *args, **kwargs)

        return query


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "bench-490.db") as handle:
        handle.day_boundary(writer="test", session_id=SESSION)
        yield handle


async def test_the_terminal_poll_reads_off_the_loop(store) -> None:
    from brain.mind_loop import deliver

    store.append("runs", {"run_id": "run-490", "session_id": SESSION, "state": "FINAL"},
                 writer="test")
    store.append("turns", {"session_id": SESSION, "role": "assistant", "text": "ok",
                           "run_id": "run-490"}, writer="test")
    spy = LoopSpy(store)
    got = await deliver.await_terminal(spy, "run-490", timeout_s=2.0, poll_s=0.01)
    assert got.state == "FINAL" and got.text == "ok"
    assert {t for t, _ in spy.queries} == {"runs", "turns"}
    held = [t for t, on in spy.queries if on]
    assert not held, f"read on the loop: {held}"


class _Mind:
    def __init__(self, store: Any, now: float) -> None:
        from brain.mind_loop.loop import MindConfig

        self.store = store
        self.gateway = None
        self.config = MindConfig(subconscious=True, session_id=SESSION)
        self._now = now
        self.camera_config = None

    def now(self) -> float:
        return self._now


async def test_the_subconscious_scans_past_its_cursor_off_the_loop(store) -> None:
    from brain.mind_loop import subconscious as sc
    from mind.common import append_ledger, epoch

    append_ledger(store, "route", {"event": "bench.490.seed"}, writer="test")
    now = float(epoch(store.query("ledger", order="id desc", limit=1)[0]["ts"]))
    spy = LoopSpy(store)
    fac = sc.Subconscious(_Mind(spy, now), onset=lambda: (False, 1),
                          speaking=lambda: False, room_text=lambda _now: "ROOM")
    fac.read_rows(now)  # first sight adopts the cursor
    store.append("turns", {"session_id": SESSION, "role": "user", "source": "voice",
                           "text": "I think I'll make tea"}, writer="test")
    spy.queries.clear()
    await fac.run()
    scans = [(t, on) for t, on in spy.queries if t in ("ledger", "turns")]
    assert scans, "the run scanned nothing, so the arm has no subject"
    held = [t for t, on in scans if on]
    assert not held, f"scans on the loop: {held}"


async def test_the_inner_life_takes_its_readings_off_the_loop(store, monkeypatch) -> None:
    from brain.mind_loop import inner_life

    seen: list[bool] = []

    class Stop(Exception):
        pass

    def readings(*_a: Any, **_k: Any) -> Any:
        seen.append(_on_loop())
        raise Stop

    monkeypatch.setattr(inner_life, "take_readings", readings)

    class Mind:
        def __init__(self) -> None:
            self.store = store
            self.now = lambda: 1_788_000_000.0
            self.config = None

    with pytest.raises(Stop):
        await inner_life.InnerLife(Mind()).run()
    assert seen == [False], "take_readings ran on the loop"


async def test_a_mull_on_a_subject_reads_its_card_off_the_loop(store, monkeypatch) -> None:
    """544 (topic pages 3.6): a mull the robot chose the subject of is shown
    that subject's card (`page_cards.card_for`, two or three state rows),
    read in a thread, and the card is in the pass's observation."""
    from brain.mind_loop import inner_life

    from mind import page_cards

    seen: list[bool] = []
    passed: list[Any] = []

    def card_for(_store: Any, subject: str) -> str:
        seen.append(_on_loop())
        return f"CARD about {subject}"

    async def _pass(self: Any, trigger: Any, **_k: Any) -> dict[str, Any]:
        passed.append(trigger)
        return {"ran": True}

    monkeypatch.setattr(page_cards, "card_for", card_for)
    monkeypatch.setattr(inner_life.InnerLife, "_pass", _pass)

    class Mind:
        def __init__(self) -> None:
            self.store = store
            self.now = lambda: 1_788_000_000.0
            self.config = None
            self.engine = object()

    got = await inner_life.InnerLife(Mind())._mull("restless", topic="Allison")
    assert got == {"ran": True}, got
    assert seen == [False], "the card was read on the loop"
    assert "CARD about Allison" in passed[0].observation


async def test_the_delivery_reads_its_reflective_window_off_the_loop(store, monkeypatch) -> None:
    from brain.mind_loop import loop as loopmod
    from brain.mind_loop.loop import MindConfig, MindLoop

    seen: list[bool] = []
    real = loopmod.residents.reflective_open

    def reflective_open(*args: Any, **kwargs: Any) -> Any:
        seen.append(_on_loop())
        return real(*args, **kwargs)

    monkeypatch.setattr(loopmod.residents, "reflective_open", reflective_open)
    # Any engine: the spool is empty, so `pick` answers None before it is used.
    mind = MindLoop(store=store, gateway=None, engine=object(),
                    config=MindConfig(enabled=True), clock=lambda: 1_788_000_000.0,
                    asleep=None)
    got = await mind.run_deliver()
    assert got == {"skipped": "nothing to deliver"}, got
    assert seen == [False], "reflective_open ran on the loop"


def test_the_reseal_builds_its_prelude_off_the_loop() -> None:
    """`Brain.reseal_prelude` needs a whole brain to run; the call's shape is
    pinned instead: `prelude_for_store` is handed to `asyncio.to_thread`, not
    called."""
    import brain.app as app

    tree = ast.parse(Path(inspect.getsourcefile(app)).read_text(encoding="utf-8"))
    (fn,) = [n for n in ast.walk(tree)
             if isinstance(n, ast.AsyncFunctionDef) and n.name == "reseal_prelude"]
    direct = [n.lineno for n in ast.walk(fn)
              if isinstance(n, ast.Call) and ast.unparse(n.func) == "prelude_for_store"]
    threaded = [n.lineno for n in ast.walk(fn)
                if isinstance(n, ast.Call) and ast.unparse(n.func) == "asyncio.to_thread"
                and n.args and ast.unparse(n.args[0]) == "prelude_for_store"]
    assert not direct, f"prelude_for_store called on the loop at {direct}"
    assert threaded, "prelude_for_store is not handed to asyncio.to_thread"
