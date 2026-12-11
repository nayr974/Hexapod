"""BRIEF 943 (e, decision 393): a cut-off structured reply is recorded as such.

The model gateway writes one `ledger` row per call. For a STRUCTURED call (a
`JsonRequest`: `complete_json`, and `stream_json`, whose row's method is
`stream_turn`) the row carries the gateway's own marks (`row_keys.STRUCTURED`,
its `schema_name`, the `consumer` at the top level, and the engine's
`finish_reason`), and a `length` finish -- the token ceiling cut the reply --
marks it `cut_off`. One row per call, whether the cut reply parsed or raised
`BadJson`, so `CUT_OFF_SQL` answers "how many structured calls were cut off in
7 days, by consumer" next week. A turn's stream cut by `length` is not a
structured call and is not counted.

Real store (tmp) behind the live sink (`store_ledger_sink`); the engine is an
`httpx.MockTransport`; no engine, no socket.
"""

from __future__ import annotations

import json
from dataclasses import replace
from typing import Any

import httpx
import pytest
from brain.gateway import GatewayConfig, ModelGateway, TierConfig, store_ledger_sink
from brain.gateway.errors import BadJson
from brain.gateway.types import JsonRequest, TurnRequest
from brain.store import Store

from tests.rules.live_state import no_live_state_dir  # noqa: F401

#: THE READ-ONLY COUNT (run on the live store opened `mode=ro`): structured
#: calls cut off in the last 7 days, by consumer. A SEARCH of
#: `ledger_source_ts`. `model_gateway` rows are DOUBLE-ENCODED (the live sink,
#: `store_ledger_sink`, hands the store a JSON string, which the store encodes
#: again: bench/70's note), hence `json_extract(json, '$')` first.
CUT_OFF_SQL = (
    "SELECT json_extract(j, '$.consumer') AS consumer, count(*) AS cut_off FROM ("
    "SELECT json_extract(json, '$') AS j FROM ledger WHERE source = 'model_gateway' "
    "AND ts >= strftime('%Y-%m-%dT%H:%M:%fZ', 'now', '-7 days')) "
    "WHERE json_extract(j, '$.structured') = 1 AND json_extract(j, '$.cut_off') = 1 "
    "GROUP BY 1 ORDER BY 2 DESC")
#: And every structured call in the same window, by consumer and finish.
STRUCTURED_SQL = (
    "SELECT json_extract(j, '$.consumer'), json_extract(j, '$.finish_reason'), count(*) "
    "FROM (SELECT json_extract(json, '$') AS j FROM ledger WHERE source = 'model_gateway' "
    "AND ts >= strftime('%Y-%m-%dT%H:%M:%fZ', 'now', '-7 days')) "
    "WHERE json_extract(j, '$.structured') = 1 GROUP BY 1, 2 ORDER BY 1, 2")

SCHEMA = {"type": "object", "properties": {"verdict": {"type": "string"}},
          "required": ["verdict"]}


class Engine:
    """The engine double: each POST answers with the next (content, finish)."""

    def __init__(self, replies: list[tuple[str, str]]) -> None:
        self.replies = list(replies)

    def handle(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        content, finish = self.replies.pop(0)
        usage = {"prompt_tokens": 10, "completion_tokens": 24}
        if not body.get("stream"):
            return httpx.Response(200, json={
                "id": "chatcmpl-943", "usage": usage, "choices": [{
                    "index": 0, "message": {"role": "assistant", "content": content},
                    "finish_reason": finish}]})
        chunks = [{"id": "chatcmpl-943", "choices": [
            {"index": 0, "delta": {"content": content}, "finish_reason": None}]},
            {"id": "chatcmpl-943", "choices": [
                {"index": 0, "delta": {}, "finish_reason": finish}], "usage": usage}]
        text = "".join(f"data: {json.dumps(c)}\n\n" for c in chunks) + "data: [DONE]\n\n"
        return httpx.Response(200, content=text.encode(),
                              headers={"content-type": "text/event-stream"})


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod-943e.db") as handle:
        yield handle


def _gateway(store: Any, engine: Engine) -> ModelGateway:
    return ModelGateway(
        GatewayConfig(a=TierConfig(base_url="http://tier-a.test", served_model_name="tier-a"),
                      b=TierConfig(base_url="http://tier-b.test", served_model_name="tier-b")),
        ledger=store_ledger_sink(store), transport=httpx.MockTransport(engine.handle))


def _json(consumer: str, *, tier: str = "b") -> JsonRequest:
    return JsonRequest(tier=tier, priority=1, deadline_s=None,
                       messages=[{"role": "user", "content": "verdict?"}],
                       schema=SCHEMA, schema_name="verdict", max_tokens=24,
                       tags={"consumer": consumer})


def _rows(store: Any) -> list[dict[str, Any]]:
    return [r["json"] if isinstance(r["json"], dict) else json.loads(r["json"])
            for r in store.query("ledger", where={"source": "model_gateway"}, order="id")]


@pytest.mark.asyncio
async def test_a_cut_off_structured_call_writes_one_countable_row(store) -> None:
    """Four structured calls (two cut by `length`: one non-streamed that did
    not parse, one streamed that did) and a turn's stream cut by `length`:
    five rows, the structured four marked with their consumer and finish,
    and `CUT_OFF_SQL` counts exactly the two. MUTATION: drop the marks from
    `_Call.row` and the count is empty."""
    engine = Engine([('{"verdict": "ye', "length"), ('{"verdict": "yes"}', "stop"),
                     ('{"verdict": "no"}', "length"), ('{"verdict": "no"}', "stop"),
                     ("and then he", "length")])
    async with _gateway(store, engine) as gw:
        with pytest.raises(BadJson):
            await gw.complete_json(_json("taste.origin"))
        assert (await gw.complete_json(_json("taste.origin")))["verdict"] == "yes"
        assert (await gw.stream_json(_json("page_links.judge")))["verdict"] == "no"
        assert (await gw.stream_json(_json("page_links.judge")))["verdict"] == "no"
        turn = TurnRequest(tier="a", priority=0, deadline_s=None, max_tokens=8,
                           messages=[{"role": "user", "content": "hi"}],
                           tags={"consumer": "turn"})
        _ = [d async for d in gw.stream_turn(turn)]

    rows = _rows(store)
    assert len(rows) == 5, rows
    structured = [r for r in rows if r.get("structured") is True]
    assert [(r["method"], r["consumer"], r["schema_name"], r["finish_reason"],
             r.get("cut_off", False)) for r in structured] == [
        ("complete_json", "taste.origin", "verdict", "length", True),
        ("complete_json", "taste.origin", "verdict", "stop", False),
        ("stream_turn", "page_links.judge", "verdict", "length", True),
        ("stream_turn", "page_links.judge", "verdict", "stop", False)]
    #: The turn cut by its ceiling is not a structured call.
    assert "structured" not in rows[-1] and "cut_off" not in rows[-1], rows[-1]
    assert rows[-1]["finish_reason"] == "length"

    got = store.read_sql(CUT_OFF_SQL)
    assert sorted(tuple(r) for r in got) == [("page_links.judge", 1), ("taste.origin", 1)]
    assert sum(r[2] for r in store.read_sql(STRUCTURED_SQL)) == 4
    plan = " | ".join(str(r[3]) for r in store.read_sql("EXPLAIN QUERY PLAN " + CUT_OFF_SQL))
    assert "ledger_source_ts" in plan, plan


@pytest.mark.asyncio
async def test_a_callers_extra_cannot_hide_the_marks(store) -> None:
    """The marks are the gateway's own, put on after the caller's
    `ledger_extra`, as 817's `aborted_in` is."""
    engine = Engine([('{"verdict": "y', "length")])
    req = replace(_json("taste.origin"), ledger_extra={
        "structured": False, "cut_off": False, "consumer": "someone else"})
    async with _gateway(store, engine) as gw:
        with pytest.raises(BadJson):
            await gw.complete_json(req)
    (row,) = _rows(store)
    assert (row["structured"], row["cut_off"], row["consumer"]) == (True, True, "taste.origin")
