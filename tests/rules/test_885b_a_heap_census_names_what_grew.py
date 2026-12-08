"""BRIEF 885 (3a): a heap census the live brain can be asked for.

Step 1 found the event loop's holds GROW WITH UPTIME (0-60 an hour in the first
hour, 210-560 an hour at 2 to 3.4 h) and a generation-2 collection inside at
least half of most holds. A rate that climbs with uptime is a heap that keeps
what it should let go; so the brain answers `GET /api/debug/heap`, keyed by the
console token, with the collector's own counts, the process's RSS, the top
types by count, and -- against the PREVIOUS call's counts, kept in memory --
the types that grew, each with the container holding a few of its objects and
that container's module-level or attribute name. It runs only when asked, on a
worker thread, never on the loop, and says how long its own walk held the GIL.

Seen to fail first: before this the route was a 404, `brain.heap_census` did
not exist, and nothing named an owner.
"""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from brain.console import mount_console
from brain.store import Store
from brain.store.read_ahead import on_the_loop
from fastapi import FastAPI
from fastapi.testclient import TestClient

from tests.rules.live_state import no_live_state_dir  # noqa: F401

TOKEN = "console-token-for-the-885b-tests"
ROUTE = "/api/debug/heap"
#: How many objects the test grows each holder by between the two calls.
GROWN_BY = 600


class Grain885b:
    """An object only this test makes, so its count is the test's alone."""

    __slots__ = ("n",)

    def __init__(self, n: int) -> None:
        self.n = n


class Seed885b:
    """A second such type, held through an instance's attribute."""

    def __init__(self, n: int) -> None:
        self.n = n


class Silo885b:
    def __init__(self) -> None:
        self.kept: list[Seed885b] = []


#: The module-level owner the census must name.
GROWN_885B: list[Grain885b] = []
#: The attribute owner the census must name (`Silo885b.kept`).
SILO_885B = Silo885b()


@pytest.fixture()
def opened(tmp_path):
    with Store.open(tmp_path / "bench-885b.db") as store:
        application = FastAPI()
        api = mount_console(application, store=store, token=TOKEN,
                            serve_static=False, seed_knobs=False)
        assert api is not None
        with TestClient(application) as client:
            yield client, api


def auth() -> dict[str, str]:
    return {"Authorization": f"Bearer {TOKEN}"}


def test_the_heap_census_is_keyed(opened) -> None:
    """RED before 885 (3a): 404, no such route."""
    client, _api = opened
    bare = client.get(ROUTE)
    assert bare.status_code == 401, (bare.status_code, bare.text)
    assert client.get(ROUTE, headers={"Authorization": "Bearer nope"}).status_code == 401
    assert TOKEN not in bare.text
    assert client.get(ROUTE, headers=auth()).status_code == 200


def test_the_census_runs_off_the_loop(opened) -> None:
    """RED before 885 (3a): no census to run. 798's check: the census's own
    call is made on a thread with no running loop."""
    client, api = opened
    seen: dict[str, int] = {"on": 0, "off": 0}
    real = api.heap.take

    def spy(*args: Any, **kwargs: Any) -> Any:
        seen["on" if on_the_loop() else "off"] += 1
        return real(*args, **kwargs)

    api.heap.take = spy
    assert client.get(ROUTE, headers=auth()).status_code == 200
    assert seen == {"on": 0, "off": 1}, seen


def test_the_census_body_carries_the_collector_the_rss_the_types_and_its_gil_cost(
        opened) -> None:
    """RED before 885 (3a)."""
    client, _api = opened
    body = client.get(ROUTE, headers=auth()).json()
    gc_block = body["gc"]
    assert len(gc_block["get_count"]) == 3 and len(gc_block["get_stats"]) == 3
    assert len(gc_block["objects_per_generation"]) == 3
    assert sum(gc_block["objects_per_generation"]) > 0
    assert body["rss_bytes"] > 0
    assert 0 < len(body["types"]) <= 40
    top = body["types"][0]
    assert set(top) == {"type", "objects"} and top["objects"] >= body["types"][-1]["objects"]
    held = body["gil_ms"]
    assert held["walk"] >= 0 and held["referrers"] >= 0 and held["longest"] >= held["walk"]
    #: The first call has nothing to diff against, and says so.
    assert body["since"] is None and body["growers"] == []
    print(f"\n885b census: {sum(gc_block['objects_per_generation'])} objects, "
          f"gil_ms {held}")


def test_a_second_call_names_what_grew_and_who_holds_it(opened) -> None:
    """RED before 885 (3a): the second call reports the growth of a list this
    test grows between the calls, and names its owner -- a module global and
    an instance's attribute."""
    client, _api = opened
    GROWN_885B.clear()
    SILO_885B.kept.clear()
    assert client.get(ROUTE, headers=auth()).status_code == 200
    GROWN_885B.extend(Grain885b(i) for i in range(GROWN_BY))
    SILO_885B.kept.extend(Seed885b(i) for i in range(GROWN_BY))
    try:
        body = client.get(ROUTE, headers=auth()).json()
    finally:
        GROWN_885B.clear()
        SILO_885B.kept.clear()
    assert body["since"] is not None
    growers = {g["type"]: g for g in body["growers"]}
    grain = growers[f"{__name__}.Grain885b"]
    assert grain["grew"] >= GROWN_BY, grain
    assert 1 <= len(grain["owners"]) <= 5
    assert {o["referrer"] for o in grain["owners"]} == {"builtins.list"}, grain["owners"]
    assert {o["name"] for o in grain["owners"]} == {f"{__name__}.GROWN_885B"}, grain["owners"]
    seed = growers[f"{__name__}.Seed885b"]
    assert seed["grew"] >= GROWN_BY, seed
    assert {o["name"] for o in seed["owners"]} == {f"{__name__}.Silo885b.kept"}, seed["owners"]


def test_the_census_has_no_timer(opened) -> None:
    """It runs only when called: two quiet loop turns take no census."""
    client, api = opened
    calls = {"n": 0}
    real = api.heap.take

    def spy(*args: Any, **kwargs: Any) -> Any:
        calls["n"] += 1
        return real(*args, **kwargs)

    api.heap.take = spy

    async def idle() -> None:
        for _ in range(3):
            await asyncio.sleep(0)

    asyncio.run(idle())
    assert calls["n"] == 0
    assert client.get(ROUTE, headers=auth()).status_code == 200
    assert calls["n"] == 1
