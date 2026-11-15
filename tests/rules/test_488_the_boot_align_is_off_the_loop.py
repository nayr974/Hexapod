"""BRIEF 488 (3), the boot half: the startup alignment leaves the event loop.

The loop watch's first live boot (gx10-1, 2026-11-15T06:47:22Z) named it: the
loop held 2062 ms at 06:47:24Z in `tokenizer._post` -> `httpx.Client` ->
`ssl.create_default_context`, reached from `align._search`. `Brain.start` ran
`self._align()` -- up to ten synchronous `/tokenize` POSTs, each building a
fresh client and SSL context -- on the loop the watch and the probes share.

  1. The boot alignment's counter is called on a worker thread, with the specs
     read on the loop (`boot_probes._attempt`'s and `_realign_locked`'s idiom).
  2. A family that registers while that thread counts is not lost: it is handed
     back to `start`, which replays it through `_on_tools_changed` once
     subscribed (before, the held loop meant no probe could land in the gap).
  3. `tier_a_counter` builds ONE SSL context for the process, not one per POST.

Seen to fail first: (1)/(2) on the pre-fix code `Brain._align_at_boot` does
not exist and `start` calls `self._align()` on the loop; (3) every POST built a
client and every client built a context.
"""

from __future__ import annotations

import asyncio
import inspect
import ssl

import httpx
import pytest
from brain.app import Brain

from tests.rules.test_407_one_seal_after_the_tools_have_registered import a_brain
from tests.test_prefix_warm import tool


def _on_a_loop_thread() -> bool:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return False
    return True


@pytest.mark.asyncio
async def test_the_boot_alignment_counts_off_the_loop_thread():
    brain = a_brain()
    calls: list[bool] = []
    build = brain.prefix_token_counter

    def counter(specs=None):
        inner = build(specs)

        def count(text: str) -> int:
            calls.append(_on_a_loop_thread())
            return inner(text)

        return count

    brain.prefix_token_counter = counter  # type: ignore[method-assign]
    brain._render_prelude()
    missed = await brain._align_at_boot()

    assert brain.aligned is not None, "the arm has no subject: nothing sealed"
    assert calls, "the counter was never called"
    assert not any(calls), f"{sum(calls)} of {len(calls)} counts ran on the loop"
    assert missed == []
    assert len(brain.aligned_tool_specs or ()) == 2


@pytest.mark.asyncio
async def test_a_family_that_lands_while_the_thread_counts_is_handed_back():
    brain = a_brain()
    loop = asyncio.get_running_loop()
    build = brain.prefix_token_counter
    landed: list[bool] = []

    async def register() -> None:
        brain.tools.register_family("roon", [tool("roon_0", family="roon")])

    def counter(specs=None):
        inner = build(specs)

        def count(text: str) -> int:
            if not landed:
                landed.append(True)
                # The loop is free while the thread counts, so a probe task
                # can finish now: exactly the gap the old held loop closed.
                asyncio.run_coroutine_threadsafe(register(), loop).result(timeout=5)
            return inner(text)

        return count

    brain.prefix_token_counter = counter  # type: ignore[method-assign]
    brain._render_prelude()
    missed = await brain._align_at_boot()

    assert landed, "the registration never ran"
    assert missed == ["roon"]
    assert len(brain.aligned_tool_specs or ()) == 2, "the seal counted the specs read before"
    assert len(brain.warm_tool_specs() or ()) == 3


def test_start_aligns_off_the_loop_and_replays_what_it_missed():
    source = inspect.getsource(Brain.start)
    assert "self._align()" not in source, "the boot seal is back on the loop"
    align = source.index("await self._align_at_boot()")
    note = source.index("self._note_boot_seal()")
    subscribe = source.index("self.tools.subscribe(self._on_tools_changed)")
    replay = source.index("self._on_tools_changed(family)")
    assert align < note < subscribe < replay


def test_the_tokenize_counter_builds_one_ssl_context_for_the_process(monkeypatch):
    from brain.context import tokenizer

    cache = getattr(tokenizer, "_ssl_context", None)
    if cache is not None:
        cache.cache_clear()
    made: list[int] = []
    real = ssl.create_default_context

    def counting(*args, **kwargs):
        made.append(1)
        return real(*args, **kwargs)

    monkeypatch.setattr(ssl, "create_default_context", counting)

    def post(self, url, **kwargs):
        return httpx.Response(200, json={"count": 30},
                              request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx.Client, "post", post)
    for _ in range(2):
        count = tokenizer.tier_a_counter("http://127.0.0.1:9", "m")
        for text in ("one", "two", "three"):
            count(text)
    assert len(made) <= 1, f"{len(made)} SSL contexts for 10 POSTs"
