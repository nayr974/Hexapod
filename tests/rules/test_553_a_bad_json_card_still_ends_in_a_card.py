"""BRIEF 553: a card call whose reply is bad JSON still ends in a card.

The first live card pass (08:50:49Z 2026-11-18, gx10-1) made 14 calls and
wrote 8 cards; the 6 others ended `GatewayFailed: BadJson: tier a: reply is
not JSON` in four shapes: "Unterminated string starting at" (2), "Expecting
',' delimiter" (1) and "Expecting property name enclosed in double quotes"
(3). Every one of the three is what `json.loads` says of a schema'd reply CUT
SHORT (a string cut open; an array cut after a value; an object cut after a
member's comma), and the ceiling was `MODEL_MAX_TOKENS` 500 against a card
whose own bounds are more than twice that. The last is also what a reply
that was not cut says when a key is not double-quoted, so the fourth shape is
that, finished `stop`.

THE DOUBLE IS THE ENGINE, NOT THE GATEWAY: a vLLM-shaped answer at the
transport (`httpx.MockTransport`) under the REAL `ModelGateway`, called
through the brain's real `gateway_caller` on a real loop, served by the pool's
real `_serve` into the child's real `GatewayProxy`. So the `BadJson`, its
message and its `finish_reason` are the gateway's own, and what crosses into
the faculty is what crosses on the box. Nothing reaches an engine, a live
store or a service: the store is a tmp_path `Store`.
"""

from __future__ import annotations

import asyncio
import json
import logging
import threading
import time
from collections.abc import Callable
from typing import Any

import httpx
import pytest
from brain.gateway import GatewayConfig, ModelGateway, TierConfig
from brain.scheduler.nightly import gateway_caller
from brain.store import Store
from mind.nightly import GatewayProxy, NightlyPool

from mind import page_cards, pages
from tests.rules import pages_harness as H

PARTNER = "Allison is his partner"
CLINIC = "Allison works at the clinic"
GIST = "Allison: his partner"
SUMMARY = "Allison is his partner, and she works at a clinic in the town."


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "pages-553.db") as handle:
        yield handle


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


def card_of(messages: Any) -> dict[str, Any]:
    """The card a good reply holds, over the rows the call was shown."""
    return H.card_reply(known=[("She is his partner", [PARTNER]),
                               ("She works at a clinic", [CLINIC])],
                        missing=["what she does there"], gist=GIST, gist_from=(1,),
                        summary=SUMMARY, summary_from=(1, 2))(messages)


def good(messages: Any) -> str:
    return json.dumps(card_of(messages))


# The four shapes of the live night, each made from the good reply.
def cut_in_a_string(messages: Any) -> str:
    text = good(messages)
    return text[: text.index(SUMMARY) + 12]


def cut_after_a_value(messages: Any) -> str:
    text = good(messages)
    start = text.index('"refs": ["') + len('"refs": ["')
    return text[: text.index('"', start) + 1]


def cut_after_a_comma(messages: Any) -> str:
    text = good(messages)
    return text[: text.index('"gist_from"')]


def single_quoted(messages: Any) -> str:
    return good(messages).replace('"gist"', "'gist'", 1)


SHAPES = [
    pytest.param(cut_in_a_string, "length", "Unterminated string starting at", id="unterminated"),
    pytest.param(cut_after_a_value, "length", "Expecting ',' delimiter", id="delimiter"),
    pytest.param(cut_after_a_comma, "length",
                 "Expecting property name enclosed in double quotes", id="cut-property"),
    pytest.param(single_quoted, "stop",
                 "Expecting property name enclosed in double quotes", id="malformed"),
]

Reply = tuple[Callable[[Any], str], str]


class Engine:
    """Tier A at the transport: each scripted `(content(messages), finish)`
    is one chat completion, in order. Records every body the gateway sent."""

    def __init__(self, *replies: Reply, first_sleep_s: float = 0.0) -> None:
        self.replies = list(replies)
        self.sent: list[dict[str, Any]] = []
        self.first_sleep_s = first_sleep_s

    def handle(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        self.sent.append(body)
        if not self.replies:
            raise AssertionError("an unscripted model call")
        if len(self.sent) == 1 and self.first_sleep_s:
            time.sleep(self.first_sleep_s)
        content, finish = self.replies.pop(0)
        if finish == "http-500":
            return httpx.Response(500, json={"error": "the engine fell over"})
        return httpx.Response(200, json={
            "id": "chatcmpl-553", "object": "chat.completion", "model": "tier-a",
            "choices": [{"index": 0, "message": {"role": "assistant",
                                                 "content": content(body["messages"])},
                         "finish_reason": finish}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 10, "total_tokens": 20}})


def proxy(engine: Engine, loop: asyncio.AbstractEventLoop) -> GatewayProxy:
    """The child's gateway, wired as the box wires it."""
    gateway = ModelGateway(GatewayConfig(
        a=TierConfig(base_url="http://tier-a.invalid/v1", served_model_name="tier-a"),
        b=TierConfig(base_url="http://tier-b.invalid/v1", served_model_name="tier-b")),
        transport=httpx.MockTransport(engine.handle))
    pool = NightlyPool(gateway_call=gateway_caller(gateway, loop))
    return GatewayProxy(pool._serve, "a", 1)


def two_facts(store) -> float:
    at = H.wall(store)
    H.told_fact(store, "Allison", PARTNER, run_id="run-a")
    H.told_fact(store, "Allison", CLINIC, kind="life", run_id="run-b")
    return at


def card_fields(page: dict[str, Any]) -> dict[str, Any]:
    keep = ("gist", "gist_from", "summary", "summary_from", "known", "missing", "unsure",
            "short", "rev", "card_at", "dirty", "jumps", "earlier", "run")
    return {k: page.get(k) for k in keep}


# ------------------------------------------------------- the four shapes


@pytest.mark.parametrize(("bad", "finish", "words"), SHAPES)
def test_each_failure_shape_ends_in_a_card_after_one_retry(store, loop, bad, finish,
                                                           words) -> None:
    """A truncated reply and a malformed one: the gateway's own `BadJson`
    (the live night's words), then ONE retry naming the parse error, and the
    card is written. MUTATION: take the retry out and no card is written."""
    at = two_facts(store)
    engine = Engine((bad, finish), (good, "stop"))

    out = H.night(store, at, proxy(engine, loop))

    assert out["written"] == ["allison"] and out["calls"] == 2, out
    assert out["failed"] == {}, out
    page = pages.load_page(store, "allison")
    assert [k["text"] for k in page["known"]] == ["She is his partner", "She works at a clinic"]
    #: The retry is the same request with the parse error named to the model.
    first, again = engine.sent
    assert again["messages"][: len(first["messages"])] == first["messages"]
    note = again["messages"][-1]
    assert note["role"] == "user" and words in note["content"], note
    assert ("cut off" in note["content"]) == (finish == "length"), note
    #: The review page's per-page record of the last attempt.
    tried = page["card_try"]
    assert tried["outcome"] == "written" and len(tried["tries"]) == 2, tried
    assert words in tried["tries"][0]["why"] and tried["tries"][0]["finish_reason"] == finish
    assert tried["tries"][0]["reply_chars"] == len(bad(first["messages"]))
    assert tried["tries"][1]["why"] == ""


def test_two_failures_leave_the_page_due_unchanged_and_first_tomorrow(store, loop) -> None:
    """Nothing is half-applied: the card, its version, its want and the
    events that raised it are as they were, the page is still due, and the
    next night takes it before a page never written. MUTATION: drop the
    first-next-night mark and the never-written page sorts first."""
    at = two_facts(store)
    assert H.night(store, at, H.Gateway(card_of))["written"] == ["allison"]
    H.told_fact(store, "Allison", "Allison likes sailing", kind="pref", run_id="run-c")
    H.run_pages(store, at)
    before = pages.load_page(store, "allison")
    assert page_cards.wants_card(before, H.night_now(at))
    versions = page_cards.versions(store, "allison")
    engine = Engine((cut_in_a_string, "length"), (cut_after_a_comma, "length"))

    out = page_cards.nightly(store, H.ctx(H.day_of(at), proxy(engine, loop)), H.day_of(at),
                             now=H.night_now(at))

    assert out["written"] == [] and out["calls"] == 2, out
    assert "Expecting property name" in out["failed"]["allison"], out
    after = pages.load_page(store, "allison")
    assert card_fields(after) == card_fields(before)
    assert page_cards.versions(store, "allison") == versions
    now = H.night_now(at)
    assert page_cards.wants_card(after, now)
    assert page_cards.want(after, now) == page_cards.want(before, now)
    assert after["card_try"]["outcome"] == "failed" and len(after["card_try"]["tries"]) == 2
    #: The next night: a page never written would go before a carded one,
    #: but the page whose card failed goes first.
    H.told_fact(store, "Bea", "Bea is his sister", run_id="run-d")
    H.run_pages(store, at)
    order = [p["id"] for p in page_cards.due_pages(store, now=now)]
    assert order[0] == "allison" and "bea" in order, order
    #: And it is written then, and no longer marked.
    done = page_cards.nightly(store, H.ctx(H.day_of(at), H.Gateway(card_of, H.card_reply(
        known=[("She is his sister", ["Bea is his sister"])], gist="Bea: his sister",
        summary="His sister."))), H.day_of(at), now=now)
    assert done["written"][0] == "allison", done
    assert not pages.load_page(store, "allison").get("card_failed_at")


def test_the_warning_carries_the_page_its_error_length_and_finish_reason(
        store, loop, caplog) -> None:
    """At WARNING, which is what reaches `brain.log` from a spawned child (no
    handler there but logging's last resort, WARNING and above to the
    unit's stderr). MUTATION: back to `log.info` and nothing is caught.
    BRIEF 555: the line is `call_json`'s own, the page named on it, and it is
    the only one (the card leg's duplicate went)."""
    at = two_facts(store)
    engine = Engine((cut_in_a_string, "length"), (good, "stop"))
    with caplog.at_level(logging.WARNING, logger="mind"):
        H.night(store, at, proxy(engine, loop))
    (record,) = [r for r in caplog.records if r.name.startswith("mind.")
                 and r.levelno == logging.WARNING]
    assert record.name == "mind.becoming", record
    text = record.getMessage()
    assert "allison" in text and "finish_reason length" in text, text
    assert f"{len(cut_in_a_string(engine.sent[0]['messages']))} chars" in text, text
    assert "Unterminated string" in text, text


# ------------------------------------------------------------ the ceiling


def fullest_card() -> dict[str, Any]:
    """The longest card 3.3's bounds allow (each line at `LINE_CHARS`, the
    summary and gist at their word bounds, four refs a line)."""
    line = ("word " * page_cards.LINE_CHARS)[: page_cards.LINE_CHARS]
    refs = ["r100", "r101", "r102", "r103"]
    cited = [{"text": line, "refs": refs}]
    return {"gist": " ".join(["seven"] * page_cards.GIST_WORDS),
            "gist_from": list(range(1, page_cards.KNOWN_MAX + 1)),
            "summary": " ".join(["seven"] * page_cards.SUMMARY_WORDS),
            "summary_from": list(range(1, page_cards.KNOWN_MAX + 1)),
            "known": cited * page_cards.KNOWN_MAX,
            "missing": [line] * page_cards.MISSING_MAX,
            "unsure": cited * page_cards.UNSURE_MAX, "not_about": []}


def test_the_ceiling_holds_the_fullest_card_and_rides_a_schema(store, loop) -> None:
    """The reply's ceiling is sized from the card's own bounds, and the
    request is schema-constrained (`response_format` json_schema, strict).
    MUTATION: back to 500 and the fullest card does not fit."""
    at = two_facts(store)
    engine = Engine((good, "stop"))
    H.night(store, at, proxy(engine, loop))
    (body,) = engine.sent
    assert body["max_tokens"] >= page_cards._tokens(json.dumps(fullest_card()))
    assert body["response_format"]["type"] == "json_schema"
    assert body["response_format"]["json_schema"]["strict"] is True


def test_a_retry_is_not_started_past_the_legs_wall(store, loop, monkeypatch) -> None:
    """Inside the leg's wall: a first call that ends past the point where the
    leg stops starting calls gets no retry; the page goes first tomorrow."""
    monkeypatch.setattr(page_cards, "FACULTY_TIMEOUT_S", page_cards.LEG_MARGIN_S + 0.3)
    at = two_facts(store)
    engine = Engine((cut_in_a_string, "length"), (good, "stop"), first_sleep_s=0.5)

    out = H.night(store, at, proxy(engine, loop))

    assert out["calls"] == 1 and out["written"] == [], out
    page = pages.load_page(store, "allison")
    assert page["card_try"]["outcome"] == "failed" and page.get("card_failed_at")


# ------------------------------------------------------------- the digest


def test_a_truncated_digest_is_retried_and_written(store, loop, monkeypatch) -> None:
    """The digest call shares the card's shape: the same retry, the same
    WARNING, a ceiling from its own bounds."""
    at = H.wall(store)
    H.told_fact(store, "Allison", PARTNER, run_id="run-p")
    things = ("gardening", "sailing", "pottery", "chess", "baking", "cycling")
    for n, thing in enumerate(things):
        H.told_fact(store, "Allison", f"Allison likes {thing}", kind="pref", run_id=f"run-{n}")
    assert H.night(store, at, H.Gateway(H.card_reply(
        known=[("She is his partner", [PARTNER])], gist=GIST, summary="His partner.")))["written"]
    monkeypatch.setattr(page_cards, "INPUT_TOKENS", 120)
    monkeypatch.setattr(page_cards, "SPAN_TOKENS", 60)
    H.told_fact(store, "Allison", "Allison likes hiking", kind="pref", run_id="run-new")

    def digest(messages: Any) -> str:
        rows = H.shown_rows(messages)
        return json.dumps({"lines": [{"text": "She likes several pastimes",
                                      "refs": list(rows)}]})

    def digest_cut(messages: Any) -> str:
        return digest(messages)[:-12]

    def card(messages: Any) -> str:
        return json.dumps(H.card_reply(known=[("She is his partner", [PARTNER])], gist=GIST,
                                       summary="His partner.")(messages))

    engine = Engine((digest_cut, "length"), (digest, "stop"), (card, "stop"))
    out = H.night(store, at, proxy(engine, loop))

    assert out["calls"] == 3 and out["written"] == ["allison"], out
    assert [b["response_format"]["json_schema"]["name"] for b in engine.sent] == \
        ["page_digest", "page_digest", "page_card"]
    assert "cut off" in engine.sent[1]["messages"][-1]["content"]
    page = pages.load_page(store, "allison")
    assert [d["lines"][0]["text"] for d in page["digests"]] == ["She likes several pastimes"]
    line = ("word " * page_cards.LINE_CHARS)[: page_cards.LINE_CHARS]
    fullest = {"lines": [{"text": line, "refs": ["r100", "r101", "r102", "r103"]}]
               * page_cards.DIGEST_LINES_MAX}
    assert engine.sent[0]["max_tokens"] >= page_cards._tokens(json.dumps(fullest))


# --------------------------------------------------------- the review page


def test_the_review_page_shows_each_pages_last_card_attempt(store, loop) -> None:
    """Per page, the last card attempt's outcome: the list row and the page
    view both carry it, with each call's reason and finish reason."""
    from brain.console import pages_views

    at = two_facts(store)
    H.night(store, at, proxy(Engine((cut_after_a_comma, "length"), (good, "stop")), loop))

    (row,) = pages_views.pages(store)["pages"]
    assert row["card_try"]["outcome"] == "written", row
    #: BRIEF 555: the reply that parsed carries its finish reason back too.
    assert [t["finish_reason"] for t in row["card_try"]["tries"]] == ["length", "stop"]
    assert pages_views.page(store, "allison")["summary"]["card_try"] == row["card_try"]


def test_a_failure_that_is_not_a_parse_is_not_asked_again(store, loop) -> None:
    """Only a reply that did not parse is asked again: an engine error is one
    call, the page stays due as it always did, and it is not put first.
    MUTATION: retry every failure and a second call is made."""
    at = two_facts(store)
    engine = Engine((good, "http-500"), (good, "stop"))

    out = H.night(store, at, proxy(engine, loop))

    assert out["calls"] == 1 and out["written"] == [], out
    assert out["failed"]["allison"].startswith("GatewayFailed: EngineError"), out
    page = pages.load_page(store, "allison")
    assert page["card_try"]["outcome"] == "failed" and not page.get("card_failed_at")
    assert page["card_try"]["tries"][0]["error"] == "EngineError"
