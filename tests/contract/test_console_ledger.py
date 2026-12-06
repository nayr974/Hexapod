"""Brief 649 slice 3 (the plan's 7.2): `GET /api/ledger` by event and by kind,
with a count per day.

The route read the newest rows of a whole SOURCE. Gate decisions share
`gateway` with all the body's telemetry, so the console's gate trace asked for
the newest forty gateway rows and picked the gate rows out of whatever the
body had left: `test_the_gate_trace_is_gate_rows_however_busy_the_body_was`
is that defect, driven.

The rules asserted here:
  * `event` returns only that event's rows of that source, newest first, and
    several events are the newest across them;
  * `kind` finds the rows that carry NO event (a gate decision is
    `{"kind": "gate"}`), under a bound it reports;
  * `days` counts each named event per UTC day, and a count that could not
    reach the start of its window says it is a floor;
  * every query is the existing event index (the plans are read, not assumed);
  * every bad parameter is a 400 before the store is read;
  * the row cap holds; the count sheds and the page does not;
  * a read with none of the three is the route as it was.

The arms that take `client` go through the route. The rest call
`brain.console.ledger_views` over the real store, which is what the route
hands the request to.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
from brain.console import ledger_views
from brain.console.errors import ConsoleError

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

REPO_ROOT = Path(__file__).resolve().parents[2]
SCHEMA = REPO_ROOT / "brain" / "src" / "brain" / "store" / "schema.sql"
CONTRACT = REPO_ROOT / "docs" / "contracts" / "console-api.md"

WRITER = "test-649-s3"
DAY_S = 86400.0


def _row(store: Any, source: str, payload: dict[str, Any]) -> int:
    return store.append("ledger", {"source": source, "json": payload}, writer=WRITER)


class ShutGate:
    """The composite gate, shut, and REFUSING to be queued on: a route that
    skipped its shed check and waited would otherwise hang the test that
    patches `locked()` (a real `Semaphore` then waits for ever), not fail it."""

    def locked(self) -> bool:
        return True

    async def __aenter__(self) -> None:
        raise AssertionError("a read queued behind the gate instead of shedding")

    async def __aexit__(self, *exc: object) -> None:
        return None


def _busy_body(store: Any, poses: int = 60) -> dict[str, list[int]]:
    """A gateway source as the robot leaves it: a few rows a person asks
    about, then a run of the body's own telemetry on top of them."""
    ids: dict[str, list[int]] = {"gate": [], "doa": [], "dropped": [], "asleep": []}
    for index in range(3):
        ids["gate"].append(_row(store, "gateway", {
            #: `turn/gates.py:_record`'s shape: `gate` is the deciding verdict,
            #: `reason` its prose, `trace` each gate's verdict in order.
            "kind": "gate", "admit": index != 1,
            "gate": "addressing:name" if index != 1 else "rest:asleep",
            "reason": "" if index != 1 else "asleep: only its name wakes it",
            "trace": ["rest:awake", "addressing:name"] if index != 1 else ["rest:asleep"],
            "ms": 1.0}))
        ids["doa"].append(_row(store, "gateway", {
            "event": "body.doa", "doa_deg": 10.0 * index, "doa_confidence": 0.5}))
        ids["dropped"].append(_row(store, "gateway", {
            "event": "turn_dropped", "reason": "addressing", "text_chars": 12}))
    #: A row with no event that is NOT a gate decision, and a row that has an
    #: event AND a kind: neither is the gate's.
    ids["asleep"].append(_row(store, "gateway", {"kind": "rest_asleep_refusal"}))
    _row(store, "gateway", {"event": "social.act", "kind": "gate"})
    #: The same event name on another source is another source's row.
    _row(store, "mood", {"event": "turn_dropped", "reason": "not the gateway's"})
    for index in range(poses):
        _row(store, "gateway", {"event": "body.pose", "moving": bool(index % 2)})
    return ids


def _ask(**params: Any) -> ledger_views.Ask:
    return ledger_views.parse({key: str(value) for key, value in params.items()})


def _clock(store: Any) -> float:
    """The newest ledger row's own stamp, as an epoch: the arm's clock, so no
    arm names a date."""
    row = store.query("ledger", order="id desc", limit=1)[0]
    at = ledger_views._epoch(row["ts"])
    assert at is not None
    return at


def _events(rows: list[dict[str, Any]]) -> list[Any]:
    return [row["json"].get("event") for row in rows]


# ---- the source list --------------------------------------------------------


def test_the_sources_are_the_schemas_own_check_list() -> None:
    """`SOURCES` is transcribed from `ledger.source`'s CHECK. Held equal to the
    schema's own text, so a source a migration adds fails HERE and not as a
    400 on a real source."""
    table = SCHEMA.read_text(encoding="utf-8").split("CREATE TABLE IF NOT EXISTS ledger (", 1)[1]
    check = table.split("CHECK (source IN (", 1)[1].split("))", 1)[0]
    in_schema = re.findall(r"'([a-z_]+)'", check)
    assert len(in_schema) > 20, "the extraction did not find the CHECK list"
    assert tuple(in_schema) == ledger_views.SOURCES
    assert len(set(ledger_views.SOURCES)) == len(ledger_views.SOURCES)


# ---- event ------------------------------------------------------------------


def test_an_event_filter_returns_only_that_event(seeded: Any) -> None:
    """A seeded ledger with mixed events returns only the asked event, of the
    asked source, newest first; the answer says what it applied."""
    ids = _busy_body(seeded)
    found = ledger_views.read(seeded, _ask(source="gateway", event="body.doa"), limit=40)
    assert [row["id"] for row in found["rows"]] == sorted(ids["doa"], reverse=True)
    assert set(_events(found["rows"])) == {"body.doa"}
    assert {row["source"] for row in found["rows"]} == {"gateway"}
    assert found["filter"] == {"source": "gateway", "event": ["body.doa"],
                               "kind": None, "since": None}
    assert "scan" not in found and "counts" not in found

    dropped = ledger_views.read(seeded, _ask(source="gateway", event="turn_dropped"), limit=40)
    assert [row["id"] for row in dropped["rows"]] == sorted(ids["dropped"], reverse=True), (
        "the mood source's row of the same event name came back")
    #: The payload is the stored one, decoded as the route has always served it.
    assert dropped["rows"][0]["json"]["text_chars"] == 12


def test_several_events_are_the_newest_rows_across_them(seeded: Any) -> None:
    """Up to eight names, one bounded query each; the page is the newest
    `limit` across them, in one order."""
    ids = _busy_body(seeded)
    both = sorted(ids["doa"] + ids["dropped"], reverse=True)
    found = ledger_views.read(
        seeded, _ask(source="gateway", event="body.doa,turn_dropped"), limit=4)
    assert [row["id"] for row in found["rows"]] == both[:4]
    assert found["filter"]["event"] == ["body.doa", "turn_dropped"]
    #: A name given twice is one name.
    again = _ask(source="gateway", event="body.doa, body.doa ,turn_dropped")
    assert again.events == ("body.doa", "turn_dropped")


def test_an_event_nothing_writes_is_an_empty_page_and_a_zero_count(seeded: Any) -> None:
    """A name is checked by SHAPE: the code has no registry of event names. One
    of the right shape that nothing writes is an empty page and a zero, which
    is the truth about the store, with the filter echoed."""
    _busy_body(seeded)
    found = ledger_views.read(
        seeded, _ask(source="gateway", event="never.written", days=1), limit=10,
        now=_clock(seeded))
    assert found["rows"] == []
    assert found["filter"]["event"] == ["never.written"]
    count = found["counts"]["events"]["never.written"]
    assert (count["total"], count["today"], count["newest_ts"]) == (0, 0, None)
    assert count["newest_age_s"] is None and count["capped"] is False


def test_since_cuts_the_rows_read_and_adds_no_scan(seeded: Any) -> None:
    """`since` with a filter is applied to the rows read, newest first."""
    ids = _busy_body(seeded)
    stamps = {row["id"]: row["ts"] for row in seeded.query(
        "ledger", where={"source": "gateway", "event": "body.doa"}, order="id desc", limit=10)}
    since = stamps[ids["doa"][1]]
    found = ledger_views.read(
        seeded, _ask(source="gateway", event="body.doa", since=since), limit=40)
    assert [row["id"] for row in found["rows"]] == sorted(
        (i for i in ids["doa"] if stamps[i] >= since), reverse=True)
    assert found["filter"]["since"] == since
    late = ledger_views.read(
        seeded, _ask(source="gateway", event="body.doa", since="9999"), limit=40)
    assert late["rows"] == []


# ---- kind: the gate trace ---------------------------------------------------


def test_a_kind_finds_the_rows_that_carry_no_event(seeded: Any) -> None:
    """A gate decision is `{"kind": "gate"}` with no `event` key
    (`turn/gates.py:_record`), so the event filter cannot find one. `kind`
    reads the source's no-event rows and keeps that kind: not another kind's
    row, and not a row that has an event as well."""
    ids = _busy_body(seeded)
    found = ledger_views.read(seeded, _ask(source="gateway", kind="gate"), limit=40)
    assert [row["id"] for row in found["rows"]] == sorted(ids["gate"], reverse=True)
    for row in found["rows"]:
        assert row["json"]["kind"] == "gate" and "event" not in row["json"]
        assert set(row) == {"id", "ts", "writer", "source", "json"}
        assert isinstance(row["json"]["trace"], list), "the payload was not decoded"
    #: The bound it was found under: the no-event rows of the source, counted.
    assert found["scan"] == {"name": "KIND_SCAN", "value": ledger_views.KIND_SCAN,
                             "scanned": len(ids["gate"]) + len(ids["asleep"]),
                             "capped": False}
    assert found["filter"]["kind"] == "gate" and found["filter"]["event"] == []


def test_the_gate_writer_still_writes_a_kind_and_no_event() -> None:
    """THE SHAPE `kind=gate` RESTS ON, read at the writer. If the gate's row
    ever gains an `event`, the trace must ask by event instead, and this is
    where that is found out."""
    gates = (REPO_ROOT / "brain" / "src" / "brain" / "turn" / "gates.py").read_text(
        encoding="utf-8")
    record = gates.split("    def _record(", 1)[1].split("\n    def ", 1)[0]
    assert '"kind": "gate",' in record
    assert '"event"' not in record, "the gate row carries an event now"
    assert '"source": LEDGER_SOURCE,' in record
    assert re.search(r'^LEDGER_SOURCE = "gateway"$', gates, re.M)


def test_the_gate_trace_is_gate_rows_however_busy_the_body_was(client: Any, seeded: Any) -> None:
    """THE DEFECT, DRIVEN THROUGH THE ROUTE. Three gate decisions, then sixty
    rows of the body's telemetry. The newest forty rows of the source hold no
    gate row at all, which is what the console's trace was reading; asked by
    kind, the same limit returns the three.

    On the route as it was, `kind` is ignored and this fails on the first
    assert: forty `body.pose` rows.
    """
    ids = _busy_body(seeded)
    newest = client.get("/api/ledger?source=gateway&limit=40", headers=auth()).json()
    assert not [row for row in newest["ledger"] if row["json"].get("kind") == "gate"], (
        "the fixture does not reproduce the defect")
    body = client.get("/api/ledger?source=gateway&kind=gate&limit=40", headers=auth()).json()
    assert [row["json"].get("kind") for row in body["ledger"]] == ["gate"] * 3
    assert [row["id"] for row in body["ledger"]] == sorted(ids["gate"], reverse=True)
    assert body["filter"]["kind"] == "gate" and body["scan"]["capped"] is False
    #: The route's own envelope is unchanged round the page.
    assert body["count"] == body["returned"] == 3 and body["total"] is None
    assert body["limit"] == 40


def test_the_kind_scan_is_bounded_and_says_when_it_was_reached(
        seeded: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """The kind is tested over the newest `KIND_SCAN` no-event rows. A gate
    row older than that is not found, and the answer says the bound was
    reached rather than reading as "there is none"."""
    monkeypatch.setattr(ledger_views, "KIND_SCAN", 4)
    old = _row(seeded, "gateway", {"kind": "gate", "admit": True})
    for _ in range(6):
        _row(seeded, "gateway", {"kind": "rest_asleep_refusal"})
    found = ledger_views.read(seeded, _ask(source="gateway", kind="gate"), limit=40)
    assert found["rows"] == []
    assert found["scan"] == {"name": "KIND_SCAN", "value": 4, "scanned": 4, "capped": True}
    newer = _row(seeded, "gateway", {"kind": "gate", "admit": False})
    found = ledger_views.read(seeded, _ask(source="gateway", kind="gate"), limit=40)
    assert [row["id"] for row in found["rows"]] == [newer], (
        f"the row past the scan ({old}) came back, or the newest did not")


# ---- the count per day ------------------------------------------------------


def test_a_named_event_is_counted_per_utc_day(seeded: Any) -> None:
    """Rows per UTC day, today last, a day with none as zero; and the event's
    newest row at any age. The day is the rows' own: the clock is read off the
    newest row and moved, never typed."""
    ids = _busy_body(seeded)
    now = _clock(seeded)
    today = ledger_views.counts(seeded, "gateway", ["turn_dropped", "body.doa"], 1, now=now)
    assert today["day"] == "utc" and today["days"] == 1
    assert today["from"] == today["to"]
    dropped = today["events"]["turn_dropped"]
    assert (dropped["total"], dropped["today"]) == (len(ids["dropped"]), len(ids["dropped"]))
    assert dropped["by_day"] == {today["to"]: len(ids["dropped"])}
    assert dropped["capped"] is False and dropped["floor_day"] is None
    assert today["events"]["body.doa"]["today"] == len(ids["doa"])
    assert today["unread"] == {}
    assert today["cap"] == {"name": "COUNT_SCAN", "value": ledger_views.COUNT_SCAN}

    #: A day later the same rows are yesterday's, and today is a zero that was
    #: looked for.
    later = ledger_views.counts(seeded, "gateway", ["turn_dropped"], 3, now=now + DAY_S)
    days = sorted(later["events"]["turn_dropped"]["by_day"])
    assert len(days) == 3 and days[0] == later["from"] and days[-1] == later["to"]
    assert days[1] == today["to"]
    assert later["events"]["turn_dropped"]["by_day"] == {
        days[0]: 0, days[1]: len(ids["dropped"]), days[2]: 0}
    assert later["events"]["turn_dropped"]["today"] == 0

    #: Past the window nothing is counted, and the newest row is still named:
    #: "when did it last happen" has an answer.
    gone = ledger_views.counts(seeded, "gateway", ["turn_dropped"], 2, now=now + 5 * DAY_S)
    count = gone["events"]["turn_dropped"]
    assert count["total"] == 0 and count["scanned"] == 0
    assert count["newest_ts"] == dropped["newest_ts"]
    assert count["newest_age_s"] == pytest.approx(dropped["newest_age_s"] + 5 * DAY_S, abs=0.2)


def test_a_count_through_the_route_rides_beside_the_page(client: Any, seeded: Any) -> None:
    """`days` adds `counts` to the page it was asked with: one request serves
    a card its rows and its day."""
    ids = _busy_body(seeded)
    body = client.get("/api/ledger?source=gateway&event=turn_dropped&days=7&limit=2",
                      headers=auth()).json()
    assert [row["id"] for row in body["ledger"]] == sorted(ids["dropped"], reverse=True)[:2]
    count = body["counts"]["events"]["turn_dropped"]
    assert count["total"] == len(ids["dropped"]), "the count is not the page"
    assert len(count["by_day"]) == 7 and body["counts"]["days"] == 7


def test_a_count_that_cannot_reach_its_window_is_a_floor_and_says_so(
        seeded: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """The walk reads at most `COUNT_SCAN` rows of an event. When it stops with
    the window's start still behind it, the day it stopped in is a floor and
    the days before it are LEFT OUT: a zero there would say nothing happened."""
    monkeypatch.setattr(ledger_views, "COUNT_SCAN", 5)
    monkeypatch.setattr(ledger_views, "COUNT_PAGE", 2)
    for index in range(8):
        _row(seeded, "gateway", {"event": "body.doa", "doa_deg": float(index)})
    now = _clock(seeded)
    #: A three-day window whose middle day holds all eight rows.
    count = ledger_views.counts(seeded, "gateway", ["body.doa"], 3, now=now + DAY_S)
    doa = count["events"]["body.doa"]
    days = [count["from"], doa["floor_day"], count["to"]]
    assert doa["capped"] is True and doa["scanned"] == 5
    assert days == sorted(days) and len(set(days)) == 3
    assert doa["by_day"] == {days[1]: 5, days[2]: 0}, "the unreached day is served as a zero"
    assert doa["total"] == 5 and doa["today"] == 0
    assert count["cap"]["value"] == 5


def test_the_count_walks_in_pages_and_stops_when_it_leaves_the_window(
        seeded: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """Bounded by time as well as by rows: the walk stops at the first row
    older than the window, so a rare event's count does not read the cap."""
    monkeypatch.setattr(ledger_views, "COUNT_PAGE", 3)
    for index in range(7):
        _row(seeded, "gateway", {"event": "body.touch", "sensor": "head", "touched": bool(index)})
    now = _clock(seeded)
    reads: list[tuple[Any, ...]] = []
    real = seeded.read_sql

    def spy(sql: str, params: tuple[Any, ...] = ()) -> Any:
        reads.append(tuple(params))
        return real(sql, params)

    monkeypatch.setattr(seeded, "read_sql", spy)
    count = ledger_views.counts(seeded, "gateway", ["body.touch"], 1, now=now)
    assert count["events"]["body.touch"]["today"] == 7
    assert len(reads) == 3, "seven rows in pages of three is three reads"
    assert all(params[3] == 3 for params in reads), "a page asked for more than its size"
    reads.clear()
    count = ledger_views.counts(seeded, "gateway", ["body.touch"], 1, now=now + 2 * DAY_S)
    assert count["events"]["body.touch"]["today"] == 0
    assert len(reads) == 1, "it kept walking rows older than the window"


def test_an_event_that_cannot_be_counted_is_null_with_its_reason(
        seeded: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """A count that could not be read is `null`, never a zero."""
    _busy_body(seeded)

    def refuse(*_a: Any, **_kw: Any) -> Any:
        raise RuntimeError("the read connection is gone")

    monkeypatch.setattr(seeded, "read_sql", refuse)
    count = ledger_views.counts(seeded, "gateway", ["body.doa"], 1)
    assert count["events"] == {"body.doa": None}
    assert "RuntimeError" in count["unread"]["body.doa"]


# ---- the bounds -------------------------------------------------------------


def test_every_query_is_the_existing_event_index(seeded: Any) -> None:
    """NO INDEX WAS ADDED, so each query must be served by migration 0016's
    (`ledger_source_event_id`). The plans are READ: a query that fell back to
    a scan of the table, or sorted before its LIMIT, fails here."""
    _busy_body(seeded)
    #: The statement the store's own `event` key builds, with its literal.
    by_event = ("SELECT id, ts, writer, source, json FROM ledger WHERE source = ? "
                "AND json_extract(json, '$.event') = ? ORDER BY id DESC LIMIT ?")
    for name, sql, params in (
            ("event", by_event, ("gateway", "body.doa", 40)),
            ("kind", ledger_views._KIND_SQL, ("gateway", ledger_views.KIND_SCAN, "gate", 40)),
            ("kind scanned", ledger_views._KIND_SCANNED_SQL,
             ("gateway", ledger_views.KIND_SCAN)),
            ("stamps", ledger_views._STAMPS_SQL,
             ("gateway", "body.doa", ledger_views._NO_CURSOR, ledger_views.COUNT_PAGE))):
        plan = " | ".join(str(row[3]) for row in seeded.read_sql(
            "EXPLAIN QUERY PLAN " + sql, params))
        assert "ledger_source_event_id" in plan, f"{name}: {plan}"
        assert "SCAN ledger" not in plan and "SCAN TABLE ledger" not in plan, (
            f"{name} scans the table: {plan}")
        assert "TEMP B-TREE" not in plan, f"{name} sorts before its LIMIT: {plan}"
    schema = SCHEMA.read_text(encoding="utf-8")
    assert ("CREATE INDEX IF NOT EXISTS ledger_source_event_id\n"
            "    ON ledger (source, json_extract(json, '$.event'), id DESC);") in schema
    #: The literal the index is built on is the one each query spells.
    for sql in (ledger_views._KIND_SQL, ledger_views._KIND_SCANNED_SQL,
                ledger_views._STAMPS_SQL):
        assert "json_extract(json, '$.event')" in sql


def test_the_row_cap_holds(seeded: Any) -> None:
    """`limit` bounds the page however many rows match and however many
    events were named."""
    for index in range(30):
        _row(seeded, "gateway", {"event": "body.doa", "doa_deg": float(index)})
        _row(seeded, "gateway", {"event": "body.touch", "touched": True})
        _row(seeded, "gateway", {"kind": "gate", "admit": True})
    for ask in (_ask(source="gateway", event="body.doa"),
                _ask(source="gateway", event="body.doa,body.touch"),
                _ask(source="gateway", kind="gate")):
        found = ledger_views.read(seeded, ask, limit=5)
        assert len(found["rows"]) == 5, ask
        ids = [row["id"] for row in found["rows"]]
        assert ids == sorted(ids, reverse=True), "the page is not newest first"
    assert ledger_views.EVENTS_MAX == 8 and ledger_views.DAYS_MAX == 31


def test_the_route_keeps_its_limit_bound(client: Any) -> None:
    """`limit` past the route's cap is refused as it always was (422, the
    bound every paged route shares), with a filter or without one."""
    for query in ("source=gateway&event=body.doa&limit=1001", "source=gateway&limit=0",
                  "source=gateway&kind=gate&limit=nope"):
        assert client.get(f"/api/ledger?{query}", headers=auth()).status_code == 422, query


#: Every refusal, as `(parameters, a word its message carries)`.
BAD = (
    ({"source": "nope"}, "not a ledger source"),
    ({"source": "gateway,nope"}, "not a ledger source"),
    ({"source": "gateway", "event": "Bad Event"}, "shape"),
    ({"source": "gateway", "event": "body.doa;drop"}, "shape"),
    ({"source": "gateway", "event": "x" * 65}, "longer"),
    ({"source": "gateway", "kind": "g" * 65}, "longer"),
    ({"source": "gateway", "event": ",".join(f"e{i}" for i in range(9))}, "at most 8"),
    ({"source": "gateway", "kind": "gate,other"}, "at most 1"),
    ({"event": "body.doa"}, "exactly one"),
    ({"source": "gateway,mood", "event": "body.doa"}, "exactly one"),
    ({"kind": "gate"}, "exactly one"),
    ({"source": "gateway", "event": "body.doa", "kind": "gate"}, "by its event or"),
    ({"source": "gateway", "kind": "gate", "days": "1"}, "named event"),
    ({"source": "gateway", "days": "1"}, "named event"),
    ({"source": "gateway", "event": "body.doa", "days": "0"}, "out of range"),
    ({"source": "gateway", "event": "body.doa", "days": "32"}, "out of range"),
    ({"source": "gateway", "event": "body.doa", "days": "-1"}, "out of range"),
    ({"source": "gateway", "event": "body.doa", "days": "seven"}, "whole number"),
    ({"source": "gateway", "event": "body.doa", "days": "1.5"}, "whole number"),
    ({"source": "gateway", "event": "body.doa", "order": "id asc"}, "newest first"),
    ({"source": "gateway", "kind": "gate", "order": "ts desc"}, "newest first"),
)


def test_every_bad_parameter_is_refused_with_400_before_any_read() -> None:
    """VALIDATED AT THE BOUNDARY (CLAUDE.md). `parse` is handed no store, so a
    refusal cannot have read one."""
    for params, word in BAD:
        with pytest.raises(ConsoleError) as refused:
            ledger_views.parse(params)
        error = refused.value
        assert error.status == 400, (params, error.status)
        assert word in error.message, (params, error.message)
        assert isinstance(error.detail, dict) and error.detail, params
    #: An over-long value is cut before it is echoed back.
    with pytest.raises(ConsoleError) as refused:
        ledger_views.parse({"source": "gateway", "event": "x" * 4000})
    assert len(repr(refused.value.detail)) < 200


def test_what_is_not_refused() -> None:
    """The bounds' inside edges, so a refusal above is the bound and not a
    parser that refuses everything."""
    ask = ledger_views.parse({"source": "gateway", "event": "x" * 64, "days": "31"})
    assert ask.filtered and ask.days == 31
    eight = ",".join(f"e{i}" for i in range(8))
    assert len(ledger_views.parse({"source": "gateway", "event": eight}).events) == 8
    assert ledger_views.parse({"source": "gateway", "kind": "arrival:id:someone"}).kind
    assert ledger_views.parse({"source": "gateway", "event": "a", "order": "ID  DESC"}).events
    plain = ledger_views.parse({"source": "gateway,mood", "order": "id asc"})
    assert not plain.filtered and plain.sources == ("gateway", "mood")
    assert not ledger_views.parse({}).filtered
    assert not ledger_views.parse({"source": "", "event": "", "kind": " ", "days": ""}).filtered


def test_the_route_answers_400_in_the_contracts_error_shape(client: Any) -> None:
    """Through the route: the status, and the one error envelope."""
    for params, word in BAD:
        query = "&".join(f"{key}={value}" for key, value in params.items())
        response = client.get(f"/api/ledger?{query}", headers=auth())
        assert response.status_code == 400, (query, response.status_code)
        error = response.json()["error"]
        assert error["code"] == 400 and word in error["message"], query
    #: The token is asked for first, as on every route.
    assert client.get("/api/ledger?source=nope").status_code in (401, 403)


def test_a_read_with_none_of_the_three_is_the_route_as_it_was(client: Any, seeded: Any) -> None:
    """ADDITIVE. One source, several, none; `since` and `order` as before; and
    no `filter` on the answer, which is how a page tells a brain that
    filtered from one that did not."""
    _busy_body(seeded, poses=5)
    one = client.get("/api/ledger?source=scheduler", headers=auth()).json()
    assert one["count"] == 1 and one["ledger"][0]["json"] == {"job": "digest"}
    assert "filter" not in one and "counts" not in one and "scan" not in one
    two = client.get("/api/ledger?source=scheduler,mood&order=id asc", headers=auth()).json()
    assert [row["source"] for row in two["ledger"]] == ["scheduler", "mood"]
    every = client.get("/api/ledger?limit=1000", headers=auth()).json()
    assert {row["source"] for row in every["ledger"]} >= {"scheduler", "mood", "gateway"}
    none = client.get("/api/ledger?source=gateway&since=9999", headers=auth()).json()
    assert none["ledger"] == []


def test_the_count_sheds_and_the_page_does_not(
        client: Any, seeded: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """A count walks thousands of rows, so it goes through the gate the
    overview and the series share and answers 503 rather than queue. A page
    with no count is one bounded read and is never shed."""
    from brain.console import api as apimod

    _busy_body(seeded, poses=5)
    monkeypatch.setattr(apimod, "_overview_gate", ShutGate())
    shed = client.get("/api/ledger?source=gateway&event=body.doa&days=1", headers=auth())
    assert shed.status_code == 503
    assert shed.json()["error"]["detail"]["retry_after_s"] == 1
    for query in ("source=gateway&event=body.doa", "source=gateway&kind=gate",
                  "source=gateway"):
        assert client.get(f"/api/ledger?{query}", headers=auth()).status_code == 200, query


def test_a_shed_count_does_not_latch(client: Any, seeded: Any) -> None:
    """The gate is released: the next count is answered."""
    _busy_body(seeded, poses=5)
    for _ in range(3):
        response = client.get("/api/ledger?source=gateway&event=body.doa&days=2",
                              headers=auth())
        assert response.status_code == 200


def test_the_filtered_read_writes_nothing(seeded: Any) -> None:
    """Read-only: no ledger row for a read, of any of the three kinds."""
    _busy_body(seeded, poses=5)
    before = seeded.query("ledger", order="id desc", limit=1)[0]["id"]
    ledger_views.read(seeded, _ask(source="gateway", event="body.doa", days=3), limit=10)
    ledger_views.read(seeded, _ask(source="gateway", kind="gate"), limit=10)
    assert seeded.query("ledger", order="id desc", limit=1)[0]["id"] == before


# ---- the events the console's cards ask for ---------------------------------

#: Each event a card of slice 3 reads, with its source and the file that
#: writes it, as `(source, event, writer's file, the text that spells the
#: event there)`. TRANSCRIBED from the page's reads and checked both ways
#: below: against the writer, and against the page.
CARD_EVENTS = (
    ("gateway", "body.doa", "brain/src/brain/row_keys.py", 'BODY_DOA_EVENT = "body.doa"'),
    ("gateway", "body.touch", "brain/src/brain/row_keys.py", 'BODY_TOUCH_EVENT = "body.touch"'),
    ("gateway", "body.imu_event", "brain/src/brain/row_keys.py",
     'BODY_IMU_EVENT = "body.imu_event"'),
    ("gateway", "body.gesture", "brain/src/brain/row_keys.py",
     'BODY_GESTURE_EVENT = "body.gesture"'),
    ("gateway", "body.emotion", "brain/src/brain/row_keys.py",
     'BODY_EMOTION_EVENT = "body.emotion"'),
    ("gateway", "body.sfx", "brain/src/brain/row_keys.py", 'BODY_SFX_EVENT = "body.sfx"'),
    ("gateway", "body.sfx_suppressed", "brain/src/brain/row_keys.py",
     'BODY_SFX_SUPPRESSED_EVENT = "body.sfx_suppressed"'),
    ("gateway", "recall", "brain/src/brain/turn/engine.py", '"event": "recall",'),
    ("gateway", "turn_dropped", "brain/src/brain/row_keys.py",
     'TURN_DROPPED_EVENT = "turn_dropped"'),
    ("gateway", "turn_merged", "brain/src/brain/row_keys.py",
     'TURN_MERGED_EVENT = "turn_merged"'),
    ("gateway", "stt_name_fixup", "brain/src/brain/turn/engine.py",
     '"event": "stt_name_fixup",'),
    ("gateway", "echo_suppressed", "brain/src/brain/turn/engine.py",
     '"event": "echo_suppressed",'),
    ("mood", "mood.exchange", "brain/src/brain/mind_loop/exchange_appraisal.py",
     'LEDGER_EVENT = "mood.exchange"'),
    ("social", "social.openness", "brain/src/brain/social/rows.py",
     'OPENNESS_ROW = "social.openness"'),
    #: BRIEF 649 SLICE 6: what it began and ended for itself, and what it saw
    #: him doing that was new or had come back.
    ("social", "activity.start", "brain/src/brain/mind_loop/activities.py",
     'EVENT_START = "activity.start"'),
    ("social", "activity.stop", "brain/src/brain/mind_loop/activities.py",
     'EVENT_STOP = "activity.stop"'),
    ("rhythm", "seen_activity.novel", "mind/src/mind/seen_activity.py",
     'EVENT_NOVEL = "seen_activity.novel"'),
    ("rhythm", "seen_activity.returning", "mind/src/mind/seen_activity.py",
     'EVENT_RETURNING = "seen_activity.returning"'),
)


def test_every_event_a_card_asks_for_has_a_writer_and_passes_the_boundary() -> None:
    """A card over an event nothing writes is an empty card for ever, with a
    reason that is false. Each event is found spelled at its writer, is a name
    the boundary takes, and is on a source the schema has."""
    from brain.body.telemetry import LEDGER_SOURCE as BODY_SOURCE
    from brain.mind_loop import exchange_appraisal
    from brain.social import rows as social_rows

    for source, event, rel, spelled in CARD_EVENTS:
        assert spelled in (REPO_ROOT / rel).read_text(encoding="utf-8"), (event, rel)
        ask = ledger_views.parse({"source": source, "event": event, "days": "1"})
        assert ask.events == (event,) and ask.sources == (source,)
    assert BODY_SOURCE == "gateway"
    assert (exchange_appraisal.LEDGER_SOURCE, exchange_appraisal.LEDGER_EVENT) == (
        "mood", "mood.exchange")
    assert (social_rows.SOURCE, social_rows.OPENNESS_ROW) == ("social", "social.openness")
    #: SLICE 6: the two writers' own sources, and the fields a page reads.
    from brain.mind_loop import activities

    from mind import seen_activity

    assert activities.LEDGER_SOURCE == "social"
    assert (activities.EVENT_START, activities.EVENT_STOP) == ("activity.start", "activity.stop")
    assert seen_activity.LEDGER_SOURCE == "rhythm"
    assert seen_activity.EVENTS == ("seen_activity.novel", "seen_activity.returning")
    source = (REPO_ROOT / "brain/src/brain/mind_loop/activities.py").read_text(encoding="utf-8")
    for field in ('"activity": choice.name, "reason": REASON_CHOSEN,', '"why": choice.why,',
                  '"activity": name, "reason": reason, "held_s": held,'):
        assert field in source, field
    source = (REPO_ROOT / "mind/src/mind/seen_activity.py").read_text(encoding="utf-8")
    for field in ('"cell": cell, "key": key, "text": text, "who": who or None,',
                  '"gap_days": gap_days, "last_seen": iso(float(last)),', '"count": n_sight,'):
        assert field in source, field
    assert len({event for _source, event, _rel, _spelled in CARD_EVENTS}) == len(CARD_EVENTS)


def test_the_contract_carries_the_parameters_and_their_bounds() -> None:
    """`docs/contracts/console-api.md` gains the three parameters, the bounds
    by value, the 400s and the answer's new keys."""
    text = CONTRACT.read_text(encoding="utf-8")
    assert "| `GET /api/ledger?source=&event=&kind=&days=&since=&limit=` |" in text
    section = text.split("## The ledger by event and by kind (brief 649 slice 3)", 1)
    assert len(section) == 2, "the contract has no section for the filters"
    body = section[1].split("\n## ", 1)[0]
    for said in ("`event`", "`kind`", "`days`", "`filter`", "`scan`", "`counts`",
                 "`floor_day`", "`newest_age_s`", "ledger_source_event_id", "**400",
                 "**503**", "No index and no migration"):
        assert said in body, f"the contract does not say {said}"
    for value in (ledger_views.EVENTS_MAX, ledger_views.DAYS_MAX, ledger_views.NAME_MAX,
                  len(ledger_views.SOURCES)):
        assert f"**{value}**" in body or f" {value} " in body or f" {value}\n" in body, value
    assert f"{ledger_views.KIND_SCAN:,}" in body and f"{ledger_views.COUNT_SCAN:,}" in body
    assert f"{ledger_views.COUNT_PAGE} at a time" in body
