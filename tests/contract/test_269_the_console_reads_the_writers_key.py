"""Brief 269 step 1: the route page's three intents tables read the writer's key.

`brain/console/mind_views.py` read `mind.route_intents_durable.rows`. Every
writer of that row -- `mind/route.py:add_durable`, which mints them, and
`mind/intentions.py:reconcile_durable`, which expires and resolves them --
spells the member `intents`. So all three tables on the route page rendered
empty against a row holding ten, and did it silently: an empty table and a
quiet day look the same.

WHY IT SURVIVED A CONTRACT TEST. `test_console_mind_views.py` asserted the
`open` and `resolved` tables and passed, because its fixture wrote
`{"rows": [...]}` with `writer="test"` -- hand-written to the reader's
spelling rather than built by calling the writer. A reader's fixture that
agrees with the reader tests nothing, which is why CLAUDE.md requires it be
BUILT BY CALLING THE WRITER. Every row here is minted through
`route_engine.add_durable` and moved off `open` by
`intentions.reconcile_durable`; nothing writes the member by hand, so if the
reader and the writer ever disagree again these arms go red rather than the
page going blank.
"""

from __future__ import annotations

import datetime as _dt
from datetime import date
from typing import Any
from zoneinfo import ZoneInfo

from mind.common import read_state, write_state
from mind.nightly import Digest as Context

from mind import becoming, intentions
from mind import route as route_engine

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

TZ = ZoneInfo("America/Vancouver")
DAY = date(2026, 9, 6)
NOON = becoming.ref_epoch(DAY)
#: `intentions.DURABLE_MAX_AGE_DAYS` is 14; these sit either side of it.
OLD = NOON - 20 * 86400
RECENT = NOON - 3600


class Gateway:
    """The reconcile's one model call, stubbed. Mirrors the real signature."""

    def __init__(self, *replies: Any) -> None:
        self.replies = list(replies)
        self.calls: list[dict] = []

    def complete_json(self, messages, schema, *, schema_name="response",
                      max_tokens=None, deadline_s=None, consumer="nightly") -> Any:
        self.calls.append({"consumer": consumer, "messages": messages})
        if not self.replies:
            raise RuntimeError("no reply queued")
        return self.replies.pop(0)


DIGEST = {
    "day_summary": "Ryan talked about the shelf and the plumber.",
    "events": ["the shelf came up again"],
    "people": [], "emotional_texture": "", "themes": [], "reactions": [],
    "questions": [], "intentions": [],
}


def ctx(gateway: Any = None) -> Context:
    return Context(target_date=DAY, data=dict(DIGEST), gateway=gateway)


def mint(store, items: list[tuple[str, float]]) -> None:
    """Build the row THROUGH THE WRITER, the way `residents.extract_intents` does.

    `(intent, ts)` pairs. The read-modify-write around `add_durable` is
    `brain/mind_loop/residents.py:440,505,517` verbatim in shape: that is the
    production path, and a fixture that skipped it is what let this defect
    live.
    """
    durable = read_state(store, route_engine.DURABLE_STATE) or {}
    for intent, ts in items:
        route_engine.add_durable(
            durable, now=ts,
            date=_dt.datetime.fromtimestamp(ts, TZ).date().isoformat(),
            speaker="ryan", text=intent, intent=intent, when_hint="soon",
        )
    write_state(store, route_engine.DURABLE_STATE, durable,
                writer=route_engine.WRITER)


def ids(table: list[dict[str, Any]]) -> list[str]:
    return [str(r.get("id")) for r in table]


def intents_of(client) -> dict[str, list[dict[str, Any]]]:
    """The page's three tables, taken from THE ROUTE'S ANSWER through the client."""
    body = client.get("/api/mind/route", headers=auth()).json()
    return body["intents"]


# ------------------------------------------------- the key, shared as one constant


def test_the_reader_and_the_writer_share_the_member_as_one_constant() -> None:
    """The pin that makes the two spellings impossible to drift apart again.

    `mind_views` must not carry its own string literal for this member: the
    defect was exactly one module spelling it differently from the rest.
    """
    from brain.console import mind_views

    assert route_engine.DURABLE_MEMBER == "intents"
    assert intentions.DURABLE_MEMBER is route_engine.DURABLE_MEMBER
    assert mind_views.DURABLE_MEMBER is route_engine.DURABLE_MEMBER, (
        "the console must import the member from the writer, not re-spell it"
    )


# ------------------------------------------------------------- the three tables


def test_ten_expired_intents_reach_the_consoles_expired_table(client, store) -> None:
    """Brief 269 step 1's named arm, and the one that is red on the pre-fix code.

    Ten intents, all minted by the writer and all older than fourteen days.
    With none left open `reconcile_durable` takes its "nothing open" branch,
    expires all ten deterministically and keeps the last ten non-open -- so
    the store holds exactly ten `expired` rows and the page must show ten.
    Pre-fix the reader asked the row for `rows`, got nothing, and rendered an
    empty table over a full row.
    """
    mint(store, [(f"thing {i}", OLD - i) for i in range(10)])
    outcome = intentions.reconcile_durable(store, ctx(Gateway()), DAY)
    assert len(outcome["expired"]) == 10, "the writer's own count, before the page"
    held = read_state(store, intentions.DURABLE_STATE)[route_engine.DURABLE_MEMBER]
    assert [r["status"] for r in held] == ["expired"] * 10

    tables = intents_of(client)
    assert len(tables["expired"]) == 10
    assert tables["open"] == [] and tables["resolved"] == []


def test_all_three_tables_carry_what_the_writer_put_in_them(client, store) -> None:
    """Not just the one that showed: `open`, `resolved` and `expired` together.

    Three old intents expire deterministically; of the three recent ones the
    reconcile call marks one done. Seven rows is under
    `DURABLE_HISTORY_KEEP`, so nothing is trimmed and each table's membership
    is exactly what the writer decided.
    """
    mint(store, [(f"old {i}", OLD - i) for i in range(3)]
                + [(f"new {i}", RECENT - i) for i in range(3)])
    _, rows = intentions.durable_rows(store)
    recent = [r["id"] for r in rows if r["intent"].startswith("new")]

    outcome = intentions.reconcile_durable(
        store, ctx(Gateway({"done": [recent[0]], "due": []})), DAY)
    assert len(outcome["expired"]) == 3 and outcome["done"] == [recent[0]]

    tables = intents_of(client)
    assert len(tables["expired"]) == 3
    assert ids(tables["resolved"]) == [recent[0]]
    assert sorted(ids(tables["open"])) == sorted(recent[1:])


def test_the_tables_are_empty_on_a_store_the_writer_never_touched(client) -> None:
    """The empty store still renders three empty tables, not a 500 and not a None.

    The fix must not turn "no intents yet" into a missing key: the page is
    opened on a box that has never run a night.
    """
    tables = intents_of(client)
    assert tables == {"open": [], "resolved": [], "expired": []}


def test_the_route_page_still_needs_the_token(client) -> None:
    assert client.get("/api/mind/route").status_code == 401
