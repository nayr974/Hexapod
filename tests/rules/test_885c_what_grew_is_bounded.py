"""BRIEF 885 (3): what grew with uptime is bounded by its meaning, the full
collection runs at the measured count, and the subconscious's offer reads off
the loop.

The census of one boot (12-08, +5 min to +2 h) named the store's per-thread
`last_set` record (`['sets'][('jobs', 'mind_timers')]`) among the +89,011
lists and +66,853 dicts: every worker thread kept a decoded copy of every row
it had ever set, while its only readers (the write's own view hooks and its
caller) read it before the thread writes again. The other growers it named
are bounded where they stand (the console's event ring, the prompt ring,
`re`'s own cache, sqlite's statement cache, the reach context's 30-day
window). The collector ran 37 full collections a minute, each finding 84.5
objects; `CollectorHold.freeze` now sets the old generation's threshold from
those counts. And step 2's hold lines named `subconscious.offer ->
read_state -> store.get` on the loop.

DOUBLES ONLY: a real `Store` under tmp_path, never the live one; the collector
arm patches `gc` so the test process's own collector is untouched.

Seen to fail first: on 2a2d7f4a9 the thread's record held every key it set
(500 after 500 writes), `freeze` set no threshold, and the offer's reads ran
on the loop.
"""

from __future__ import annotations

import asyncio
import gc
from typing import Any

import pytest
from brain.store import Store

from tests.rules.live_state import no_live_state_dir  # noqa: F401

SESSION = "bench-885c"
#: Distinct keys the writer is driven through: past any bound by far.
KEYS = 500


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "bench-885c.db") as handle:
        handle.day_boundary(writer="test", session_id=SESSION)
        yield handle


def _held(store: Any) -> int:
    return len(getattr(store._appended, "sets", None) or {})


def test_a_threads_set_rows_are_kept_until_its_next_write(store) -> None:
    """One thread sets KEYS distinct keys: its record holds the last write's
    row alone, and that row is still `last_set`'s answer."""
    for n in range(KEYS):
        store.set("state", f"bench.885c.{n}", {"json": {"n": n, "tags": [n]}}, writer="test")
    last = f"bench.885c.{KEYS - 1}"
    assert store.last_set("state", last) == store.get("state", last)
    assert _held(store) == 1, f"the thread's record holds {_held(store)} rows after {KEYS} writes"
    assert store.last_set("state", "bench.885c.0") is None


def test_a_write_a_hook_makes_keeps_the_outer_writes_row(store) -> None:
    """A view hook that writes another key: the outer write's row is still
    there for its caller when the hooks return, and the hook's own too; the
    next write outside any hook starts the record afresh."""

    def hook(table: str, key: str | None) -> None:
        if key == "bench.885c.outer":
            store.set("state", "bench.885c.inner", {"json": {"by": "hook"}}, writer="test")

    store.register_view_hook("bench-885c", hook, tables=("state",))
    store.set("state", "bench.885c.outer", {"json": {"by": "caller"}}, writer="test")
    assert store.last_set("state", "bench.885c.outer") == store.get("state", "bench.885c.outer")
    assert store.last_set("state", "bench.885c.inner") == store.get("state", "bench.885c.inner")
    store.set("state", "bench.885c.after", {"json": {}}, writer="test")
    assert _held(store) == 1


def test_the_start_up_freeze_sets_the_old_generations_threshold(monkeypatch) -> None:
    """`CollectorHold.freeze` collects, freezes, and sets the old generation's
    threshold to the measured count, keeping the young generations'."""
    from brain.scheduler import collector as module

    calls: list[Any] = []
    monkeypatch.setattr(module.gc, "collect", lambda *a: calls.append("collect") or 0)
    monkeypatch.setattr(module.gc, "freeze", lambda: calls.append("freeze"))
    monkeypatch.setattr(module.gc, "get_threshold", lambda: (700, 10, 10))
    monkeypatch.setattr(module.gc, "set_threshold", lambda *t: calls.append(("threshold", t)))
    module.CollectorHold().freeze()
    want = getattr(module, "OLD_GENERATION_THRESHOLD", None)
    assert want == 636, want
    assert calls == ["collect", "freeze", ("threshold", (700, 10, 636))], calls
    assert gc.isenabled()


class _GetSpy:
    """The store, with every `get` noted as (key, on the loop)."""

    def __init__(self, store: Any) -> None:
        self._store = store
        self.gets: list[tuple[str, bool]] = []
        #: Noting, until the offer returns (`maybe_start` after it is not
        #: the offer's).
        self.noting = True

    def __getattr__(self, name: str) -> Any:
        found = getattr(self._store, name)
        if name != "get":
            return found

        def get(table: str, key: str, *args: Any, **kwargs: Any) -> Any:
            from brain.store.read_ahead import on_the_loop

            if self.noting:
                self.gets.append((f"{table}.{key}", on_the_loop()))
            return found(table, key, *args, **kwargs)

        return get


@pytest.mark.asyncio
async def test_the_subconscious_offer_reads_off_the_loop(store) -> None:
    """`Subconscious.run` with a turn of his past the cursor: the offer is
    made, and its reads (the cursor row, the room, its own row) ran off the
    loop (798's `on_the_loop`). Only the reads up to the offer's return are
    the arm's: `maybe_start`'s, after it, are not the holder 885 named."""
    from brain.mind_loop import subconscious as sc
    from mind.common import append_ledger, epoch, iso

    from tests.rules.test_490_the_periodic_reads_are_off_the_loop import _Mind

    append_ledger(store, "route", {"event": "bench.885c.seed"}, writer="test")
    now = float(epoch(store.query("ledger", order="id desc", limit=1)[0]["ts"]))
    spy = _GetSpy(store)
    mind = _Mind(spy, now)
    fac = sc.Subconscious(mind, onset=lambda: (False, 1),
                          speaking=lambda: False, room_text=lambda _now: "ROOM")
    fac.read_rows(now)  # first sight adopts the cursor
    #: Someone in the room, so the offer reads on to its own row.
    store.set("state", "room_now", {"json": {
        "ts": iso(now), "camera_ok": True, "people": 1, "names": ["Ryan"],
        "unknowns": 0}}, writer="test")
    store.append("turns", {"session_id": mind.config.session_id, "role": "user",
                           "source": "voice",
                           "text": "I think I'll make tea"}, writer="test")
    offered: list[int] = []
    plain = fac.offer

    def offer(*args: Any, **kwargs: Any) -> int:
        offered.append(len(args[0]))
        try:
            return plain(*args, **kwargs)
        finally:
            spy.noting = False

    fac.offer = offer  # type: ignore[method-assign]
    spy.gets.clear()
    await asyncio.wait_for(fac.run(), timeout=30)
    assert offered and offered[0] > 0, "no offer was made, so the arm has no subject"
    wanted = {f"state.{sc.CURSOR_STATE}", "state.room_now", f"state.{sc.STATE}"}
    seen = {k for k, _on in spy.gets}
    assert wanted <= seen, f"the offer's reads were not made: {sorted(wanted - seen)}"
    held = [k for k, on in spy.gets if on and k in wanted]
    assert not held, f"the offer's reads ran on the loop: {held}"
