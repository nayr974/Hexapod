"""BRIEF 878: the store closes after everything that reads or writes it has
stopped (`docs/architecture/personality.md` section 3).

gx10-1 brain.log 2026-12-07: 17:54:53,891 "brain stopped"; ,892 "store writer:
a write failed" (closed database); ,892 "shutdown finished ... last step
'stop.store'"; ,894/,895 "state mind.mood / mind.taste could not be read".
Three callers ran after `stop.store` (867 fixed the nightly stamp). The class:
every holder of the store has a named stop step before `stop.store`; the
off-loop writer is drained, not dropped; a write after its holder's stop is
refused there with its key, never attempted on a closed database.

No test here orders anything by a sleep: each waits on an event it sets.
"""

from __future__ import annotations

import ast
import asyncio
import functools
import logging
import pathlib
import threading
import types

import pytest
from brain.app import Brain, Config
from brain.row_keys import LOOP_REPLY_HOLD_SOURCE as SOURCE
from brain.store import Store

import brain
from tests.rules.live_state import no_live_state_dir  # noqa: F401

APP = pathlib.Path(brain.__file__).parent / "app.py"

#: A hang guard only (each wait is on an event); never an order.
HANG_S = 60.0


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def _bare_brain(store: Store) -> Brain:
    """`Brain.__init__` only assigns attributes: the real `stop`, a real store."""
    b = Brain(Config())
    b.scheduler = None
    b._warm_task = None
    b._warm_resume = None
    b.store = store
    return b


def _rows(store: Store, source: str) -> int:
    return len(store.query("ledger", where={"source": source}))


def _closes_into(store: Store, seen: list[object], probe) -> None:
    """`store.close` records `probe()` as the store closes."""
    real = store.close

    def close() -> None:
        store.close = real  # type: ignore[method-assign]
        seen.append(probe())
        real()

    store.close = close  # type: ignore[method-assign]


# ---------------------------------------------------------------- the writer


@pytest.mark.asyncio
async def test_a_holders_pending_off_loop_write_lands_before_the_store_closes(store):
    """A holder whose last act is a row on the off-loop writer (the appraisal's
    `apply`): its stop queues the write, and the writer's drain lands it
    before `stop.store`. On 7443f5143 the holder was never stopped and the
    row was not in the store when it closed."""
    from brain.store.read_ahead import write_off_the_loop

    brain_ = _bare_brain(store)
    parked = asyncio.Event()
    never = asyncio.Event()

    async def appraising() -> None:
        try:
            parked.set()
            await never.wait()
        except asyncio.CancelledError:
            write_off_the_loop(store.append, "ledger",
                               {"source": SOURCE, "json": {"t878": "pending"}},
                               writer="t878")
            raise

    task = asyncio.create_task(appraising())
    await parked.wait()
    brain_.exchange_appraisal = types.SimpleNamespace(task=task)
    at_close: list[object] = []
    _closes_into(store, at_close, lambda: _rows(store, SOURCE))
    try:
        await asyncio.wait_for(brain_.stop(), HANG_S)
    finally:
        if not task.done():
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
    assert at_close == [1], at_close


@pytest.mark.asyncio
async def test_a_write_after_the_writers_stop_is_refused_with_its_key(store, caplog):
    """After `stop.store_writer` a write is refused at the writer, its row's
    key said at WARNING once, and it is never attempted on the closed store
    (no "a write failed"). On 7443f5143 it was queued and failed there."""
    from brain.store.read_ahead import write_off_the_loop

    brain_ = _bare_brain(store)
    await asyncio.wait_for(brain_.stop(), HANG_S)
    with caplog.at_level(logging.WARNING, logger="brain.store.read_ahead"):
        first = write_off_the_loop(store.append, "ledger",
                                   {"source": SOURCE, "json": {"t878": "late"}}, writer="t878")
        again = write_off_the_loop(store.append, "ledger",
                                   {"source": SOURCE, "json": {"t878": "late"}}, writer="t878")
    assert first is None and again is None, (first, again)
    said = [r for r in caplog.records if "refused" in r.getMessage()]
    assert len(said) == 1 and said[0].levelno == logging.WARNING, said
    assert f"ledger:{SOURCE}" in said[0].getMessage()
    assert "a write failed" not in caplog.text


# ------------------------------------------------------------------ the mind


@pytest.mark.asyncio
async def test_the_minds_state_reads_do_not_run_after_stop_store(store):
    """A mind job's thread in flight when the scheduler cancels the job (a
    cancel does not stop a `to_thread`): `stop.mind` awaits it, so its
    `mind.mood` and `mind.taste` reads are made before the store closes."""
    from brain.mind_loop.loop import MindLoop
    from brain.store import holders

    holders.install()
    store.set("state", "mind.mood", {"json": {"v": 1}}, writer="t878")
    store.set("state", "mind.taste", {"json": {"v": 2}}, writer="t878")
    mind = types.SimpleNamespace(threads=holders.Holder("mind"))
    mind.aclose = functools.partial(MindLoop.aclose, mind)
    brain_ = _bare_brain(store)
    brain_.mind = mind
    order: list[str] = []
    errors: list[BaseException] = []
    started = threading.Event()
    go = threading.Event()

    def tick() -> None:
        started.set()
        go.wait(HANG_S)
        for key in ("mind.mood", "mind.taste"):
            try:
                store.get("state", key)
                order.append(key)
            except BaseException as exc:  # noqa: BLE001 - the defect under test
                errors.append(exc)

    async def job() -> None:
        await asyncio.to_thread(tick)

    with holders.bound(mind.threads):
        task = asyncio.create_task(job())
    assert await asyncio.to_thread(started.wait, HANG_S)
    task.cancel()  # what `Scheduler.stop` does to the job
    with pytest.raises(asyncio.CancelledError):
        await task
    _closes_into(store, order, lambda: "close")
    stopping = asyncio.create_task(brain_.stop())
    assert await asyncio.to_thread(mind.threads.stopping.wait, HANG_S)
    go.set()
    await asyncio.wait_for(stopping, HANG_S)
    assert errors == [] and order == ["mind.mood", "mind.taste", "close"], (order, errors)


@pytest.mark.asyncio
async def test_a_mind_thread_after_its_stop_is_refused(store, caplog):
    """After `stop.mind` a new thread of the mind's is refused and named."""
    from brain.store import holders

    holders.install()
    hold = holders.Holder("mind")
    await hold.stop()
    ran: list[str] = []
    #: BRIEF 939 (rider): the refusal is said at INFO (the stop working).
    with caplog.at_level(logging.INFO, logger="brain.store.holders"):
        with holders.bound(hold):
            with pytest.raises(holders.HolderStopped):
                await asyncio.to_thread(ran.append, "read")
    assert ran == []
    assert "list.append" in caplog.text or "append" in caplog.text


# -------------------------------------------------------------- the order


EXPECTED = [
    "start", "scheduler", "warm", "gaze_relay", "rest_watch", "camera_heal",
    # brief 894 (c): the body app starter, a cancel into a sleep
    "body_app_start",
    "social_settling", "social_scene", "gates", "body_telemetry", "stop",
    "stop.loop_watch", "stop.realign",
    "stop.exchange_appraisal", "stop.afterthought", "stop.late_context",
    "stop.asked_again", "stop.voice_admission", "stop.close_look",
    "stop.look_first", "stop.social_answerer", "stop.warm_memory",
    "stop.cut_lines_task", "stop._page_rows_day", "stop._page_card_day",
    "stop.integrations", "stop.engine", "stop.voice_engines", "stop.gateway",
    "stop.store_socket", "stop.mind", "stop.views", "stop.nightly",
    "stop.store_writer", "stop.store",
]


@pytest.mark.asyncio
async def test_the_stop_order_is_this_list(store):
    """The whole shutdown's named steps, as a list, from a real `shutdown`."""
    steps: list[str] = []

    class Recording(Brain):
        def __setattr__(self, name: str, value: object) -> None:
            if name == "_shutdown_step":
                steps.append(str(value))
            super().__setattr__(name, value)

    b = Recording(Config())
    b.scheduler = None
    b._warm_task = None
    b._warm_resume = None
    b.store = store
    del steps[:]
    await b.shutdown()
    assert steps == EXPECTED, steps


# ------------------------------------------------------------- the census


def _brain_class() -> ast.ClassDef:
    tree = ast.parse(APP.read_text())
    return next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Brain")


def _methods(cls: ast.ClassDef) -> dict[str, ast.AST]:
    return {n.name: n for n in cls.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}


def _self_attr(node: ast.AST) -> str | None:
    if (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)
            and node.value.id == "self"):
        return node.attr
    return None


def _touches_store(fn: ast.AST) -> bool:
    return any(_self_attr(n) == "store" or (isinstance(n, ast.Name) and n.id == "store")
               for n in ast.walk(fn))


def _handed_store(node: ast.AST, methods: dict[str, ast.AST]) -> bool:
    """`node` hands over the store: `self.store` or a local `store` /
    `social_store`, the brain itself (`self` as an argument), or a bound
    method of the brain's that touches the store (a callback)."""
    for n in ast.walk(node):
        if _self_attr(n) == "store":
            return True
        if isinstance(n, ast.Name) and n.id in ("store", "social_store"):
            return True
        if isinstance(n, ast.Call):
            for arg in list(n.args) + [k.value for k in n.keywords]:
                if isinstance(arg, ast.Name) and arg.id == "self":
                    return True
                name = _self_attr(arg)
                if name in methods and name != "store" and _touches_store(methods[name]):
                    return True
    return False


def holders_in_app() -> dict[str, int]:
    """Every attribute of `Brain` assigned something handed the store, the
    way `app.py` wires it: a call (or a lambda) given the store, an awaited
    one, a `self._build_*` whose body touches it, or an `attach`/`start`
    handed it."""
    cls = _brain_class()
    methods = _methods(cls)
    found: dict[str, int] = {}
    for node in ast.walk(cls):
        value, targets = None, []
        if isinstance(node, ast.Assign):
            value, targets = node.value, node.targets
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            value, targets = node.value, [node.target]
        if isinstance(value, ast.Await):
            value = value.value
        if isinstance(value, (ast.Call, ast.Lambda)):
            func = getattr(value, "func", None)
            builder = methods.get(_self_attr(func) or "") if func is not None else None
            handed = (_touches_store(builder) or _handed_store(builder, methods)
                      if builder is not None else _handed_store(value, methods))
            if handed:
                for target in targets:
                    for elt in (target.elts if isinstance(target, ast.Tuple) else [target]):
                        name = _self_attr(elt)
                        if name and name != "store" and name != "_shutdown_step":
                            found.setdefault(name, node.lineno)
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr in ("attach", "start") and _handed_store(node, methods)):
            owner = _self_attr(node.func.value)
            if owner:
                found.setdefault(owner, node.lineno)
    return found


def stop_steps() -> list[str]:
    """The steps `_teardown` then `stop` name, in source order; the one
    f-string step is `HELD_STOPS`, expanded where it stands."""
    from brain.app import HELD_STOPS

    methods = _methods(_brain_class())
    steps: list[tuple[int, list[str]]] = []
    for name in ("_teardown", "stop"):
        for node in ast.walk(methods[name]):
            if isinstance(node, ast.Assign) and any(
                    _self_attr(t) == "_shutdown_step" for t in node.targets):
                if isinstance(node.value, ast.Constant):
                    steps.append((node.lineno, [node.value.value]))
                elif isinstance(node.value, ast.JoinedStr):
                    steps.append((node.lineno, [f"stop.{h}" for h in HELD_STOPS]))
    flat: list[str] = []
    for _line, names in sorted(steps, key=lambda s: s[0]):
        flat.extend(names)
    return flat


def test_every_holder_of_the_store_in_app_py_has_a_stop_step_before_stop_store():
    """A census over `app.py`: every attribute handed the store is in
    `STORE_HOLDERS` with a step ordered before `stop.store`, or in
    `STORE_INERT` with why it has none. A new holder with neither is red."""
    from brain.app import STORE_HOLDERS, STORE_INERT

    found = holders_in_app()
    assert len(found) >= 40, sorted(found)  # the census found the wiring
    unnamed = sorted(n for n in found if n not in STORE_HOLDERS and n not in STORE_INERT)
    assert not unnamed, f"holders of the store with no stop step: {unnamed}"
    assert not set(STORE_HOLDERS) & set(STORE_INERT)
    steps = stop_steps()
    assert steps.index("stop.store") == len(steps) - 1, steps
    late = sorted(f"{h}->{s}" for h, s in STORE_HOLDERS.items()
                  if s not in steps or steps.index(s) >= steps.index("stop.store"))
    assert not late, f"holders whose step is missing or after stop.store: {late}"
    assert all(reason.strip() for reason in STORE_INERT.values())
    stale = sorted(n for n in list(STORE_HOLDERS) + list(STORE_INERT) if n not in found)
    assert not stale, f"named holders app.py no longer wires: {stale}"


def test_the_census_reads_the_steps_in_the_order_the_list_asserts():
    """`_teardown` and `stop` as written name the list `shutdown` runs."""
    assert ["start"] + stop_steps() == EXPECTED
