"""BRIEF 555: a nightly child's failed model call reaches the log.

553 made a failed card or digest call visible (a WARNING in
`page_cards.ask`), but every other `call_json` caller in the nightly
children still logged a failure at INFO, and a SPAWNED child has no handler
but logging's last resort (`logging.lastResort`: WARNING and above, to the
unit's stderr, which is `brain.log`). So a goal pass, an episode or a people
pass that lost its model reply did so without a trace. Two more holes: the
brain's `stream_json` parsed with no finish reason, so a streamed reply its
ceiling cut read as a malformed one; and a call that succeeded carried no
finish reason back over the pool's pipe (553's `card_try` showed null).

THE DOUBLE IS THE ENGINE, NOT THE GATEWAY, as in 553: a vLLM-shaped answer
at the transport (`httpx.MockTransport`, a JSON body or an SSE stream) under
the REAL `ModelGateway`, called through the brain's real `gateway_caller` on
a real loop, served by the pool's real `_serve` into the child's real
`GatewayProxy`. The first test spawns a real child (the shipped start
method) and reads the stderr it shares with the parent. Nothing reaches an
engine, a live store or a service: the stores are tmp_path files.
"""

from __future__ import annotations

import asyncio
import datetime as _dt
import json
import logging
import pathlib
import threading
from typing import Any

import httpx
import pytest
from brain.gateway import BadJson, GatewayConfig, JsonRequest, ModelGateway, TierConfig
from brain.scheduler.nightly import StoreFactory, gateway_caller
from brain.store import Store
from mind.nightly import DONE, Faculty, GatewayProxy, NightlyPool

from mind import becoming, page_cards, pages
from tests.rules import pages_harness as H

SCHEMA = {"type": "object", "properties": {"goals": {"type": "array"}},
          "required": ["goals"]}
GOOD = json.dumps({"goals": [{"text": "learn the names of the birds at the feeder"}]})
#: A schema'd reply its ceiling cut inside a string: what the live night saw.
CUT = GOOD[:30]
CONSUMER = "goals.nightly"
#: Any day: no row here is dated, and nothing compares it with a clock.
DAY = _dt.datetime.now(_dt.UTC).date()


class Engine:
    """Tier A at the transport. Each scripted `(content, finish)` is one
    completion, in order, as a JSON body or (when the request streams) as an
    SSE stream: the content in two chunks, the finish chunk, the usage."""

    def __init__(self, *replies: tuple[str, str]) -> None:
        self.replies = list(replies)
        self.sent: list[dict[str, Any]] = []

    def handle(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        self.sent.append(body)
        if not self.replies:
            raise AssertionError("an unscripted model call")
        content, finish = self.replies.pop(0)
        if body.get("stream"):
            half = len(content) // 2
            chunks = [{"choices": [{"index": 0, "delta": {"content": part},
                                    "finish_reason": None}]}
                      for part in (content[:half], content[half:])]
            chunks.append({"choices": [{"index": 0, "delta": {}, "finish_reason": finish}]})
            chunks.append({"choices": [], "usage": {"prompt_tokens": 10,
                                                    "completion_tokens": 10,
                                                    "total_tokens": 20}})
            text = "".join(f"data: {json.dumps({'id': 'chatcmpl-555', **c})}\n\n"
                           for c in chunks) + "data: [DONE]\n\n"
            return httpx.Response(200, content=text.encode(),
                                  headers={"content-type": "text/event-stream"})
        return httpx.Response(200, json={
            "id": "chatcmpl-555", "object": "chat.completion", "model": "tier-a",
            "choices": [{"index": 0, "message": {"role": "assistant", "content": content},
                         "finish_reason": finish}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 10, "total_tokens": 20}})


def gateway(engine: Engine) -> ModelGateway:
    return ModelGateway(GatewayConfig(
        a=TierConfig(base_url="http://tier-a.invalid/v1", served_model_name="tier-a"),
        b=TierConfig(base_url="http://tier-b.invalid/v1", served_model_name="tier-b")),
        transport=httpx.MockTransport(engine.handle))


@pytest.fixture()
def loop():
    """The brain's loop, on its own thread, as `gateway_caller` expects."""
    running = asyncio.new_event_loop()
    thread = threading.Thread(target=running.run_forever, daemon=True)
    thread.start()
    yield running
    running.call_soon_threadsafe(running.stop)
    thread.join(5)
    running.close()


def proxy(engine: Engine, loop: asyncio.AbstractEventLoop) -> GatewayProxy:
    """The child's gateway, wired as the box wires it."""
    pool = NightlyPool(gateway_call=gateway_caller(gateway(engine), loop))
    return GatewayProxy(pool._serve, "a", 2)


def ask(store: Any, digest: Any, target_date: _dt.date) -> dict[str, Any]:
    """A goal pass's one call, as a faculty in the child makes it. Module
    level: the pool spawns, so the child imports this by name."""
    payload, why = becoming.call_json(digest, [{"role": "user", "content": "goals?"}],
                                      SCHEMA, schema_name="goals", consumer=CONSUMER)
    return {"why": why, "payload": payload}


def call_warnings(records: list[logging.LogRecord]) -> list[logging.LogRecord]:
    return [r for r in records if r.name.startswith("mind.") and CONSUMER in r.getMessage()]


# ------------------------------------------- the spawned child's own log


def test_a_failed_call_in_a_spawned_child_writes_one_warning_to_the_log(
        tmp_path, loop, capfd, monkeypatch) -> None:
    """A REAL spawned child (the pool's shipped start method, so no handler
    but the last resort), a real pipe, the parent's real gateway. The cut
    reply's failure reaches the stderr the child shares with the brain,
    once, naming the consumer, the error kind, the reply's length and the
    finish reason. MUTATION: `call_json` back to `log.info` and the child
    writes nothing."""
    #: The child imports `ask` by its module's name; pytest's importlib mode
    #: does not put the repository root on `sys.path`, which spawn copies.
    monkeypatch.syspath_prepend(str(pathlib.Path(__file__).resolve().parents[2]))
    #: The pool pickles the target date into the child, and pickle finds a
    #: date's class by its name, `datetime.date`. `make test-clock`'s plugin
    #: rebinds that name to its shifted subclass in this process, so a real
    #: date no longer pickles there ("not the same object as datetime.date")
    #: and the faculty fails before it runs: the instrument, not the calendar
    #: (nothing here compares a date with a clock). The real class is put back
    #: for this test alone; without the plugin it is the same object.
    monkeypatch.setattr(_dt, "date", type(_dt.datetime.fromtimestamp(0).date()))
    path = tmp_path / "nightly-555.db"
    engine = Engine((CUT, "length"))
    with Store.open(path) as store:
        pool = NightlyPool(store_factory=StoreFactory(str(path)),
                           gateway_call=gateway_caller(gateway(engine), loop),
                           faculties=[Faculty("goals_probe", ask, timeout_s=60.0, order=1)],
                           size=1, start_method="spawn")
        capfd.readouterr()
        out = pool.run(store, target_date=DAY, resume=False)
    err = capfd.readouterr().err
    (run,) = out["faculties"]
    assert run["state"] == DONE, (run, err)
    assert len(engine.sent) == 1
    lines = [line for line in err.splitlines() if CONSUMER in line]
    assert len(lines) == 1, err
    (line,) = lines
    assert "BadJson" in line and f"reply {len(CUT)} chars" in line, line
    assert "finish_reason length" in line, line


def test_the_failure_is_one_warning_from_call_json_with_the_four_fields(
        loop, caplog) -> None:
    """In process, the level itself: exactly one record for the failure, at
    WARNING, from `call_json`; no caller line beside it. MUTATION: put the
    goals pass's own INFO line back and there are two."""
    ctx = H.ctx(DAY, proxy(Engine((CUT, "length")), loop))
    with caplog.at_level(logging.DEBUG, logger="mind"):
        out = ask(None, ctx, ctx.target_date)
    assert out["payload"] is None and "BadJson" in out["why"], out
    (record,) = call_warnings(caplog.records)
    assert record.levelno == logging.WARNING and record.name == "mind.becoming", record
    text = record.getMessage()
    assert f"reply {len(CUT)} chars" in text and "finish_reason length" in text, text
    assert "error BadJson" in text, text


def test_an_engine_error_is_a_warning_with_no_reply(loop, caplog) -> None:
    """A failure with no reply at all (the engine's 500) is still one
    WARNING, its kind named and its length and finish reason None."""
    def broken(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"error": "the engine fell over"})

    gw = ModelGateway(GatewayConfig(
        a=TierConfig(base_url="http://tier-a.invalid/v1", served_model_name="tier-a"),
        b=TierConfig(base_url="http://tier-b.invalid/v1", served_model_name="tier-b")),
        transport=httpx.MockTransport(broken))
    pool = NightlyPool(gateway_call=gateway_caller(gw, loop))
    ctx = H.ctx(DAY, GatewayProxy(pool._serve, "a", 2))
    with caplog.at_level(logging.DEBUG, logger="mind"):
        ask(None, ctx, ctx.target_date)
    (record,) = call_warnings(caplog.records)
    assert record.levelno == logging.WARNING, record
    text = record.getMessage()
    assert "error EngineError" in text and "reply None chars" in text, text
    assert "finish_reason None" in text, text


@pytest.fixture()
def store_cards(tmp_path):
    with Store.open(tmp_path / "pages-555.db") as handle:
        yield handle


# -------------------------------------------------- stream_json's finish


def test_stream_json_reports_a_length_cut_as_a_length_cut() -> None:
    """A streamed reply its ceiling cut raises `BadJson` with
    `finish_reason == "length"`, as `complete_json`'s does. MUTATION: drop
    the finish reason from `stream_json`'s parse and it is None."""
    engine = Engine((CUT, "length"))
    req = JsonRequest(tier="a", priority=2, deadline_s=10.0,
                      messages=[{"role": "user", "content": "goals?"}],
                      schema=SCHEMA, schema_name="goals", max_tokens=64)

    async def go() -> None:
        async with gateway(engine) as gw:
            await gw.stream_json(req)

    with pytest.raises(BadJson) as caught:
        asyncio.run(go())
    assert engine.sent[0]["stream"] is True
    assert caught.value.finish_reason == "length" and caught.value.raw == CUT


def test_a_streamed_cut_crosses_the_pipe_as_a_length_cut(loop) -> None:
    """Through the pool: `call_json(stream=True)` (becoming's comprehension
    path) fills its detail with the length cut and the reply's size."""
    ctx = H.ctx(DAY, proxy(Engine((CUT, "length")), loop))
    detail: dict[str, Any] = {}
    payload, why = becoming.call_json(ctx, [{"role": "user", "content": "goals?"}], SCHEMA,
                                      consumer=CONSUMER, stream=True, detail=detail)
    assert payload is None and "BadJson" in why
    assert detail["finish_reason"] == "length" and detail["reply_chars"] == len(CUT)


# -------------------------------------------- a success's finish reason


@pytest.mark.parametrize("stream", [False, True], ids=["complete_json", "stream_json"])
def test_a_successful_call_returns_its_finish_reason(stream: bool) -> None:
    """The gateway's parsed object carries the engine's finish reason and is
    still the object (a dict, equal to the reply)."""
    engine = Engine((GOOD, "stop"))
    req = JsonRequest(tier="a", priority=2, deadline_s=10.0,
                      messages=[{"role": "user", "content": "goals?"}],
                      schema=SCHEMA, schema_name="goals", max_tokens=64)

    async def go() -> Any:
        async with gateway(engine) as gw:
            return await (gw.stream_json(req) if stream else gw.complete_json(req))

    out = asyncio.run(go())
    assert out == json.loads(GOOD) and isinstance(out, dict)
    assert out.finish_reason == "stop"


@pytest.mark.parametrize("stream", [False, True], ids=["complete_json", "stream_json"])
def test_a_successful_calls_finish_reason_crosses_the_pipe(loop, stream: bool) -> None:
    """Beside the reply, over the pool's pipe, into `call_json`'s detail.
    MUTATION: drop it from `_serve`'s reply and the detail has none."""
    ctx = H.ctx(DAY, proxy(Engine((GOOD, "stop")), loop))
    detail: dict[str, Any] = {}
    payload, why = becoming.call_json(ctx, [{"role": "user", "content": "goals?"}], SCHEMA,
                                      consumer=CONSUMER, stream=stream, detail=detail)
    assert why == "" and payload == json.loads(GOOD)
    assert detail["finish_reason"] == "stop"


def test_a_written_cards_attempt_carries_its_finish_reason(store_cards, loop) -> None:
    """553's `card_try`: the call that wrote the card now says how it ended.
    And the card failure is ONE warning, `call_json`'s, naming the page."""
    store = store_cards
    at = H.wall(store)
    H.told_fact(store, "Allison", "Allison is his partner", run_id="run-a")

    def card(messages: Any) -> str:
        return json.dumps(H.card_reply(known=[("She is his partner",
                                               ["Allison is his partner"])],
                                       gist="Allison: his partner",
                                       summary="His partner.")(messages))

    class Scripted(Engine):
        def handle(self, request: httpx.Request) -> httpx.Response:
            body = json.loads(request.content)
            content, finish = self.replies[0]
            if callable(content):
                self.replies[0] = (content(body["messages"]), finish)
            return super().handle(request)

    engine = Scripted(("{\"gist\": \"Alli", "length"), (card, "stop"))
    H.run_pages(store, at)
    pool = NightlyPool(gateway_call=gateway_caller(gateway(engine), loop))
    with logging_at(logging.DEBUG):
        records = _collect(lambda: H.run_cards(store, at, GatewayProxy(pool._serve, "a", 2)))
    page = pages.load_page(store, "allison")
    assert [t["finish_reason"] for t in page["card_try"]["tries"]] == ["length", "stop"]
    failed = [r for r in records if r.levelno >= logging.WARNING
              and page_cards.CONSUMER in r.getMessage()]
    assert len(failed) == 1 and failed[0].name == "mind.becoming", failed
    assert "allison" in failed[0].getMessage()


class logging_at:
    def __init__(self, level: int) -> None:
        self.level = level

    def __enter__(self) -> None:
        self.old = logging.getLogger("mind").level
        logging.getLogger("mind").setLevel(self.level)

    def __exit__(self, *exc: Any) -> None:
        logging.getLogger("mind").setLevel(self.old)


def _collect(fn: Any) -> list[logging.LogRecord]:
    seen: list[logging.LogRecord] = []

    class Keep(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            seen.append(record)

    handler = Keep(logging.DEBUG)
    logging.getLogger("mind").addHandler(handler)
    try:
        fn()
    finally:
        logging.getLogger("mind").removeHandler(handler)
    return seen
