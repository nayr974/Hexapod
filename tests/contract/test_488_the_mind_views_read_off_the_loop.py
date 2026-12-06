"""BRIEF 488 (3), the console half: the mind's history views read off the loop.

The loop watch's first live boot (gx10-1, 2026-11-15) named a recurring hold:
2376 ms at 06:49:12Z and 1560 ms at 06:51:11Z, the console's `/mind/speech`
poll -> `mind_views._gateway_rows` -> `store.query`, synchronous, on the
brain's event loop. Its four siblings under "the mind's history views"
(`affect`, `route`, `night`, `inner_life`) had the same shape; every other
`/mind/*` route already went through `asyncio.to_thread`.

The double is the fixture's real store behind a spy that records, for every
store call, whether the calling thread is running an event loop. Seen to fail
first: on the pre-fix code every call of all five routes was on the loop.
"""

from __future__ import annotations

import asyncio
from typing import Any

import pytest

from . import test_console_api as _console_api
from .test_console_api import auth

#: 838: THIS MODULE OWNS THE CONSOLE FIXTURES IT USES. A module-level fixture is
#: bound to its module; `tests/contract/conftest.py`'s re-exports were bound to a
#: Dir node that a root-level `tests/` path in the same run replaces, and then
#: they were "not found" (tests/test_838_collection_order_owns_its_fixtures.py).
store = _console_api.store
seeded = _console_api.seeded
hub = _console_api.hub
systemctl = _console_api.systemctl
app = _console_api.app
client = _console_api.client

ROUTES = (
    "/api/mind/affect",
    "/api/mind/route",
    "/api/mind/night",
    "/api/mind/speech",
    "/api/mind/inner_life",
)


class LoopSpy:
    """The store, with every method call noted as on or off a loop thread."""

    def __init__(self, store: Any) -> None:
        self._store = store
        self.calls: list[tuple[str, bool]] = []

    def __getattr__(self, name: str) -> Any:
        found = getattr(self._store, name)
        if not callable(found):
            return found

        def call(*args: Any, **kwargs: Any) -> Any:
            try:
                asyncio.get_running_loop()
                on_loop = True
            except RuntimeError:
                on_loop = False
            self.calls.append((name, on_loop))
            return found(*args, **kwargs)

        return call


@pytest.mark.parametrize("path", ROUTES)
def test_the_mind_view_reads_the_store_off_the_event_loop(app, client, path: str) -> None:
    api = app.state.console
    spy = LoopSpy(api.store)
    api.store = spy
    r = client.get(path, headers=auth())
    assert r.status_code == 200, r.text
    assert spy.calls, "the route read nothing, so the arm has no subject"
    held = [name for name, on_loop in spy.calls if on_loop]
    assert not held, f"{len(held)} of {len(spy.calls)} store calls on the loop: {held}"
