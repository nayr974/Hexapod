"""BRIEF 797: the console's free-text search over events goes with `ledger_fts`.

`GET /api/state/ledger_fts?where={"ledger_fts": "<words>"}` was the console's
search over every ledger row's json (`console/api.py` READABLE_TABLES). The
table is dropped (migration 0030), so the route is removed from the readable
set and answers 404 naming what IS readable -- never a 500 out of a store
that no longer has the table. The events are still found by the indexed
filters only: `/api/ledger` by source, event and time, and `/api/state/ledger`
refuses a `where` the ledger's indexes cannot answer (a `like` over `json`,
or a filter with no source in front of it), because each of those is a full
scan of an 8.7 M-row table.
"""

from __future__ import annotations

import json
from typing import Any

from brain.console import api as console_api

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


def test_ledger_fts_is_not_a_readable_table(client: Any, seeded: Any) -> None:
    assert "ledger_fts" not in seeded.tables
    assert "ledger_fts" not in console_api.READABLE_TABLES
    got = client.get("/api/state/ledger_fts",
                     params={"where": json.dumps({"ledger_fts": "digest"})}, headers=auth())
    assert got.status_code == 404, got.text
    assert "ledger_fts" not in got.json()["error"]["detail"]["tables"]


def test_the_events_answer_by_the_indexed_filters(client: Any, seeded: Any) -> None:
    got = client.get("/api/ledger", params={"source": "scheduler", "limit": 5}, headers=auth())
    assert got.status_code == 200, got.text
    assert [r["json"] for r in got.json()["ledger"]] == [{"job": "digest"}]

    by_source = client.get("/api/state/ledger", params={
        "where": json.dumps({"source": "scheduler", "id": {">": 0}}), "order": "id desc"},
        headers=auth())
    assert by_source.status_code == 200, by_source.text
    assert by_source.json()["count"] == 1


def test_a_free_text_or_unindexed_ledger_filter_is_refused(client: Any, seeded: Any) -> None:
    for where in ({"json": {"like": "%digest%"}},
                  {"source": "scheduler", "json": {"like": "%digest%"}},
                  {"writer": "test"},
                  {"ts": {">=": "2026-01-01T00:00:00.000Z"}},
                  {"source": {"like": "sched%"}}):
        got = client.get("/api/state/ledger", params={"where": json.dumps(where)},
                         headers=auth())
        assert got.status_code == 400, (where, got.text)
