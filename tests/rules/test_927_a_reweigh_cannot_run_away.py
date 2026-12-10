"""BRIEF 927: a re-weigh cannot run away (`docs/architecture/personality.md`
section 5.3).

THE LIVE FAULT (12-09 13:00Z on): the Runa page's re-weigh failed 18 times,
the last 12 at one argument (the JSON lost its structure and ran to 900
tokens, about 40 s of Tier A each), and the analogue-productions page 4:
907's halving stops at one argument, so the same call was tried again every
`BACKOFF_S` and at every boot. Now the test call's schema carries a bound on
every free-text field and list, the cap is set from those bounds, a reply
past a bound is refused before it is used, and a page whose call fails at
one argument rests under a pressure of its own.

The model is a scripted stub (or the engine at a `MockTransport` under the
REAL gateway): NO model call is made.
"""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest
from brain.gateway import GatewayConfig, ModelGateway, TierConfig
from brain.mind_loop.position_pass import gateway_ask
from brain.store import Store

from mind import interests, pages
from mind import position as P
from tests.rules import pages_harness as H
from tests.rules.test_762_a_position_on_a_page import (
    A_URL,
    B_URL,
    ROW_A,
    ROW_B,
    Script,
    _finding,
    _form,
    _run,
)
from tests.rules.test_907_a_reweigh_is_never_cut_by_its_own_length import (
    ARGS,
    Weigher,
    _armed,
    _held,
    _pass,
)


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "pages-927.db") as handle:
        yield handle


@pytest.fixture(autouse=True)
def _fresh():
    P.forget_want()
    P._RUNNING.clear()
    P._BACKOFF.clear()
    P._LAST["pid"] = ""
    yield
    P.forget_want()
    P._RUNNING.clear()
    P._BACKOFF.clear()
    P._LAST["pid"] = ""


class Engine:
    """Tier A at the transport: every body the gateway sent is kept, and
    each argument shown is answered outweighed."""

    def __init__(self) -> None:
        self.sent: list[dict[str, Any]] = []

    def handle(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        self.sent.append(body)
        shown = [q for q in ARGS if q in body["messages"][1]["content"]]
        reply = {"arguments": [{"n": n, "verdict": P.OUTWEIGHED, "defeats": 0, "stands": 1,
                                "evidence": [], "why": "a reason of mine stands"}
                               for n in range(1, len(shown) + 1)],
                 "claim": _form()["claim"], "brief": ""}
        return httpx.Response(200, json={
            "id": "chatcmpl-927", "object": "chat.completion", "model": "tier-a",
            "choices": [{"index": 0, "message": {"role": "assistant",
                                                 "content": json.dumps(reply)},
                         "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 10, "total_tokens": 20}})


def _rested(store) -> tuple[str, float]:
    """A held position with eight of his arguments open whose call failed at
    three arguments (cut: the batch halves to one), then at one: it rests.
    Returns the page and the time of the failure at one argument."""
    pid, at = _armed(store)
    ask = Weigher(fits=0)
    _pass(store, pid, ask, at + 10.0)
    second = at + 10.0 + P.BACKOFF_S + 1.0
    _pass(store, pid, ask, second)
    assert [len(c["shown"]) for c in ask.calls] == [3, 1]
    return pid, second


def _other_page(store, at: float) -> dict:
    """A second subject's page, two hosts, as 762's `_page` builds one."""
    subject = "Wood stoves"
    seed = H.his_turn(store, "tell me about wood stoves")
    state = interests.load(store)
    interests.touch(state, subject, source=interests.SOURCE_THEME, ref=f"turn:{seed}", now=at)
    interests.assign_ids(state)
    interests.save(store, state, now=at)
    entry = interests.find(interests.load(store), subject)
    page = pages.empty_page(entry[interests.ID_FIELD], name=subject)
    pages.save_page(store, page, now=at)
    _finding(store, page, ROW_A, A_URL, at=at, subject=subject)
    _finding(store, page, ROW_B, B_URL, at=at, subject=subject)
    return pages.load_page(store, page["id"])


# ------------------------------- 1. the request carries the schema and its bounds


def test_the_request_carries_the_schema_with_its_bounds(store) -> None:
    """The re-weigh's call, through the REAL gateway: its `response_format`
    is the strict schema with a bound on every free-text field and list, and
    its cap is the one those bounds set."""
    pid, at = _armed(store)
    engine = Engine()
    gateway = ModelGateway(GatewayConfig(
        a=TierConfig(base_url="http://tier-a.invalid/v1", served_model_name="tier-a"),
        b=TierConfig(base_url="http://tier-b.invalid/v1", served_model_name="tier-b")),
        transport=httpx.MockTransport(engine.handle))
    out = _pass(store, pid, gateway_ask(gateway), at + 10.0)
    assert out["outcome"] == P.HELD, out
    fmt = engine.sent[0]["response_format"]
    schema = fmt["json_schema"]["schema"]
    item = schema["properties"]["arguments"]["items"]["properties"]
    bounds = {"arguments": schema["properties"]["arguments"].get("maxItems"),
              "why": item["why"].get("maxLength"),
              "claim": schema["properties"]["claim"].get("maxLength"),
              "brief": schema["properties"]["brief"].get("maxLength"),
              "evidence": item["evidence"].get("maxItems")}
    assert bounds == {"arguments": P.TEST_BATCH, "why": P.LINE_CHARS, "claim": P.LINE_CHARS,
                      "brief": P.BRIEF_CHARS, "evidence": 4}, bounds
    assert fmt["type"] == "json_schema" and fmt["json_schema"]["strict"] is True
    assert engine.sent[0]["max_tokens"] == P.cap_of(schema) == P.TEST_MAX_TOKENS


# ------------------------- 2. a reply over a field's bound is refused before use


def test_a_reply_over_a_fields_bound_is_refused_before_it_is_used(store) -> None:
    """A reply whose `why` runs past its bound (as an engine that did not
    honour `maxLength` would let through inside the cap) is a failed call:
    nothing of it is read, the arguments stay open, and the failure says
    what it was."""
    pid, at = _armed(store)
    long_why = "because " * 60
    reply = {"arguments": [{"n": 1, "verdict": P.OUTWEIGHED, "defeats": 0, "stands": 1,
                            "evidence": [], "why": long_why}],
             "claim": _form()["claim"], "brief": ""}
    out = _pass(store, pid, Script(test=reply), at + 10.0)
    assert out["outcome"] == "unreachable", out
    assert out["why"] == P.OVER_BOUND
    assert all(g["verdict"] == P.UNWEIGHED for g in _held(store, pid)["offered"])
    assert len(long_why) > P.WHY_CHARS
    assert P.cap_of(P.TEST_SCHEMA) * P.REPLY_CHARS_PER_TOKEN >= P._widest(P.TEST_SCHEMA)


# -------------- 3. a page that failed at one argument rests until eased or new


@pytest.mark.parametrize("new", ["source", "argument"])
def test_a_page_failed_at_one_argument_rests_until_eased_or_something_new(store,
                                                                          new) -> None:
    pid, failed = _rested(store)
    #: Past the half-hour backoff, and a restart: everything in memory gone.
    P._BACKOFF.clear()
    P.forget_want()
    assert P.want(store, failed + P.BACKOFF_S + 1.0, fresh=True) == "", \
        "a page that failed at one argument was tried again at the half hour"
    page = pages.load_page(store, pid)
    rest = page[P.FAILED_FIELD][P.REST_FIELD]
    assert rest["n"] == 1 and rest["at"] == pytest.approx(failed, abs=0.01)
    eased = P.rest_until(page)
    assert eased is not None and eased - failed >= 6 * P.BACKOFF_S
    P.forget_want()
    assert P.want(store, eased - 1.0, fresh=True) == ""
    P.forget_want()
    assert P.want(store, eased + 1.0, fresh=True) == pid, "the rest never eased"
    #: Something new before it eases clears it.
    later = failed + 2 * P.BACKOFF_S
    if new == "source":
        page = pages.load_page(store, pid)
        _finding(store, page, "A new survey found heat pumps quiet at night.",
                 "https://survey.example.net/quiet", at=later)
    else:
        held = _held(store, pid)
        tid = H.his_turn(store, "they are loud at night though")
        assert P.note_tagged(store, pid, now=later, talk="2", call=str(held["call"]),
                             new=[{"turn": f"t{tid}", "quote": "they are loud at night"}],
                             conceded=[])
    P.forget_want()
    assert P.want(store, later + 1.0, fresh=True) == pid, f"a new {new} did not clear it"


# --------------------------------- 4. another page's re-weigh is not held by it


def test_another_pages_reweigh_is_not_held_by_it(store) -> None:
    """The resting page held nothing but itself: the other page, worked
    last, is still the want (before, the resting page took it back)."""
    resting, failed = _rested(store)
    other = _other_page(store, failed)
    assert _run(store, other["id"], Script(form=_form()), now=failed,
                clock=lambda: failed)["outcome"] == P.HELD
    held = dict(pages.load_page(store, other["id"])[P.FIELD])
    tid = H.his_turn(store, "wood stoves smoke out the street")
    held["offered"] = [{"turn": f"t{tid}", "verdict": P.UNWEIGHED,
                        "quote": "wood stoves smoke out the street", "talk": "1"}]
    assert P.record(store, other["id"], now=failed + 1.0, what="tagged", position=held)
    P._BACKOFF.clear()
    P.forget_want()
    assert P.want(store, failed + P.BACKOFF_S + 1.0, fresh=True) == other["id"]
    ask = Weigher()
    _pass(store, other["id"], ask, failed + P.BACKOFF_S + 2.0)
    assert len(ask.calls) == 1, "the other page's re-weigh made no call"
    assert P.rest_of(pages.load_page(store, resting), failed + P.BACKOFF_S + 3.0) is not None
