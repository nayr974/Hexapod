"""BRIEF 572: a big page's card has room to be written.

The 11-20 window: the wingspan-game card call ended `finish_reason: length`
twice (3,910 and 3,366 characters), so the card failed and would fail every
night. The page had 58 members; `card_ceiling` (1,233) was sized with
`not_about` for three rows and counted at four characters a token, where the
model's JSON runs at 3.16 (the five cut calls of that window, 19,482
characters over 6,165 `completion_tokens`).

Now the ceiling is the fixed parts, plus one ruling per row SENT up to
`NOT_ABOUT_MAX` (what reads a ruling is `apply_reply`; no card line shows
one, so a write rules on at most that many and the rest wait), plus the link
term, in the model's tokens (`reply_tokens`).

THE DOUBLE IS THE ENGINE, as in 553: a vLLM-shaped answer at the transport
under the REAL `ModelGateway`, through the brain's `gateway_caller` and the
pool's `_serve` into the child's `GatewayProxy`. The scripted model writes the
fullest card the prompt allows at 3.2 characters a token and is cut where its
`max_tokens` runs out, so a cut is the gateway's own `BadJson`.
"""

from __future__ import annotations

import asyncio
import json
import math
import re
import threading
from typing import Any

import httpx
import pytest
from brain.gateway import GatewayConfig, ModelGateway, TierConfig
from brain.scheduler.nightly import gateway_caller
from brain.store import Store
from mind.nightly import GatewayProxy, NightlyPool

from mind import interests, page_cards, page_links, pages, residents
from tests.rules import pages_harness as H

#: The model's output on the box runs about 3.2 characters a token.
MODEL_CHARS_PER_TOKEN = 3.2
TOPIC = "wingspan game"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "pages-572.db") as handle:
        yield handle


@pytest.fixture()
def loop():
    running = asyncio.new_event_loop()
    thread = threading.Thread(target=running.run_forever, daemon=True)
    thread.start()
    yield running
    running.call_soon_threadsafe(running.stop)
    thread.join(5)
    running.close()


def _line(n: int) -> str:
    return (f"line {n} " + "word " * page_cards.LINE_CHARS)[: page_cards.LINE_CHARS]


def _words(n: int) -> str:
    return " ".join(["seven"] * n)


def the_cap(messages: Any) -> int | None:
    """How many rulings the prompt allows, or None when it asks for every row."""
    system = next(str(m["content"]) for m in messages if m["role"] == "system")
    found = re.search(r"not_about: [^\n]*?at most (\d+)", system)
    return int(found.group(1)) if found else None


def fullest_reply(messages: Any) -> dict[str, Any]:
    """The longest card the prompt allows: every line at `LINE_CHARS`, each
    citing four rows (the told row first, so it may be known), the summary
    and gist at their word bounds, and a ruling, reason at `LINE_CHARS`, on
    each overheard row the prompt lets it rule on."""
    shown = H.shown_rows(messages)
    told = next(t for t, line in shown.items() if line.startswith("(told"))
    others = [t for t in shown if t != told]
    refs = [told, *others[:3]]
    #: BRIEF 961: no overheard row is shown any more; the rulings fall on the
    #: candidates the writer is shown (its own notes on the live shape).
    heard = [t for t, line in shown.items() if line.startswith("(heard")
             or (t != told and ", candidate" in line.split(")", 1)[0])]
    cap = the_cap(messages)
    ruled = heard if cap is None else heard[:cap]
    every = list(range(1, page_cards.KNOWN_MAX + 1))
    return {
        "gist": "Wingspan game: " + _words(page_cards.GIST_WORDS - 2), "gist_from": every,
        "summary": _words(page_cards.SUMMARY_WORDS), "summary_from": every,
        "known": [{"text": _line(n), "refs": refs} for n in range(page_cards.KNOWN_MAX)],
        "missing": [_line(100 + n) for n in range(page_cards.MISSING_MAX)],
        "unsure": [{"text": _line(200 + n), "refs": refs}
                   for n in range(page_cards.UNSURE_MAX)],
        "not_about": [{"ref": t, "reason": _line(300 + n),
                       "belongs_to": _words(page_cards.GIST_WORDS)}
                      for n, t in enumerate(ruled)]}


class Model:
    """Tier A at the transport, writing at `MODEL_CHARS_PER_TOKEN`: a reply
    longer than its `max_tokens` allow is cut there and ends `length`."""

    def __init__(self) -> None:
        self.sent: list[dict[str, Any]] = []
        self.replies: list[str] = []

    def handle(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        self.sent.append(body)
        if body["response_format"]["json_schema"]["name"] != "page_card":
            raise AssertionError("an unscripted model call")
        text = json.dumps(fullest_reply(body["messages"]))
        room = int(body["max_tokens"] * MODEL_CHARS_PER_TOKEN)
        finish = "length" if len(text) > room else "stop"
        text = text[:room]
        self.replies.append(text)
        return httpx.Response(200, json={
            "id": "chatcmpl-572", "object": "chat.completion", "model": "tier-a",
            "choices": [{"index": 0, "message": {"role": "assistant", "content": text},
                         "finish_reason": finish}],
            "usage": {"prompt_tokens": 10,
                      "completion_tokens": math.ceil(len(text) / MODEL_CHARS_PER_TOKEN),
                      "total_tokens": 20}})


def proxy(model: Model, loop: asyncio.AbstractEventLoop) -> GatewayProxy:
    gateway = ModelGateway(GatewayConfig(
        a=TierConfig(base_url="http://tier-a.invalid/v1", served_model_name="tier-a"),
        b=TierConfig(base_url="http://tier-b.invalid/v1", served_model_name="tier-b")),
        transport=httpx.MockTransport(model.handle))
    pool = NightlyPool(gateway_call=gateway_caller(gateway, loop))
    return GatewayProxy(pool._serve, "a", 1)


def wingspan_page(store, at: float) -> str:
    """The live wingspan-game page's shape (gx10-1, 2026-11-20): 58 members,
    1 told turn (his, kept), 4 of its own questions (kept, thought), 43
    overheard turns (heard candidates), 10 of its own notes (thought
    candidates; live 7 moments, 2 days, 1 seen fact)."""
    turn = H.his_turn(store, f"I have been thinking about the {TOPIC}")
    state = interests.load(store)
    interests.touch(state, TOPIC, source=interests.SOURCE_THEME, ref=f"turn:{turn}", now=at)
    interests.save(store, state, now=at)
    pid = str(interests.find(interests.load(store), TOPIC)[interests.ID_FIELD])
    for question in ("which wingspan game expansion adds the most birds",
                     "how long does a two player round of the wingspan game last",
                     "who designed the wingspan game and when was it published",
                     "does the wingspan game have a solo mode with an automa"):
        H.question(store, question, about=TOPIC, at=at)
    for n in range(43):
        H.his_turn(store, f"the wingspan game came up again, round {n}, someone said",
                   source="overheard")
    for n in range(10):
        residents.admit_moment(store, f"I keep thinking about the wingspan game, note {n}",
                               now=at, source="inner_life")
    H.run_pages(store, at)
    return pid


# ------------------------------------- 1. the 58-member page is written whole


def test_a_58_member_page_gets_a_whole_card_at_3_2_characters_a_token(store, loop) -> None:
    """The live shape, a model at 3.2 characters a token writing the fullest
    card the prompt allows: one call, no cut, the card written, and the
    rulings applied are the ones the ceiling has room for. MUTATION: the old
    ceiling (`_tokens` at four, `not_about` for three) and both calls are
    cut, the card failed (553), as on the box."""
    at = H.wall(store)
    pid = wingspan_page(store, at)
    page = pages.load_page(store, pid)
    held = [(m["held"], m["standing"]) for m in pages.members(page)]
    assert len(held) == 58, held
    assert held.count((pages.HELD_CANDIDATE, pages.HEARD)) == 43, held
    model = Model()

    out = H.run_cards(store, at, proxy(model, loop))

    assert out["written"] == [pid] and out["failed"] == {} and out["calls"] == 1, out
    (body,) = model.sent
    #: BRIEF 961: the 43 overheard members are held apart, never sent.
    assert len(H.shown_rows(body["messages"])) == 58 - 43
    assert body["max_tokens"] == page_cards.card_ceiling(page, sent=58 - 43)
    page = pages.load_page(store, pid)
    assert page["card_try"]["tries"][0]["finish_reason"] == "stop", page["card_try"]
    assert len(page["known"]) == page_cards.KNOWN_MAX, page["known"]
    assert page["run"]["unfiled"] == page_cards.NOT_ABOUT_MAX, page["run"]


# ------------------------------- 2. every field that grows with the rows has a term


def _arrays(schema: Any, path: str = "") -> set[str]:
    """Every array in a JSON schema, by its dotted path."""
    out: set[str] = set()
    if schema.get("type") == "array":
        out.add(path)
        out |= _arrays(schema.get("items") or {}, path)
    for name, sub in (schema.get("properties") or {}).items():
        out |= _arrays(sub, f"{path}.{name}" if path else name)
    return out


def test_every_field_that_grows_with_the_rows_has_a_term_in_the_ceiling() -> None:
    """Every array the card's schema (with a link ruling's) lets the model
    write is declared: either it grows with the rows sent
    (`PER_ROW_FIELDS`, an item each) or something else bounds it
    (`FIXED_FIELDS`). A reply holding one item of each growing field per row
    sent fits the ceiling at the measured ratio, up to the field's cap, and
    the ceiling stops growing there. MUTATION: drop the per-row term (the
    fullest card's `not_about` back to three) and a page of four rows has
    no room; drop `not_about` from `PER_ROW_FIELDS` and it is undeclared."""
    schema = {**page_cards.CARD_SCHEMA, "properties": {
        **page_cards.CARD_SCHEMA["properties"], "links": page_links.LINKS_SCHEMA}}
    found = _arrays(schema)
    assert found == set(page_cards.PER_ROW_FIELDS) | set(page_cards.FIXED_FIELDS), found
    assert not set(page_cards.PER_ROW_FIELDS) & set(page_cards.FIXED_FIELDS)
    assert "not_about" in page_cards.PER_ROW_FIELDS
    base = page_cards.fullest_card(0, sent=0)
    for field, (item, cap) in page_cards.PER_ROW_FIELDS.items():
        assert f"{field}: " in page_cards.SYSTEM and f"at most {cap}" in page_cards.SYSTEM
        for sent in range(1, cap + 1):
            reply = {**base, field: [dict(item) for _ in range(sent)]}
            need = len(json.dumps(reply)) / page_cards.REPLY_CHARS_PER_TOKEN
            assert need <= page_cards.card_ceiling(sent=sent), (field, sent)
        assert page_cards.card_ceiling(sent=cap + 50) == page_cards.card_ceiling(sent=cap)


# ----------------------------------- 3. a page of three keeps today's ceiling


def today_fullest_card() -> dict[str, Any]:
    """The fullest card 553 sized the ceiling from, `not_about` for three.
    BRIEF 972: the gist, the summary and each card line at TWICE the asked
    size, the guard code keeps whole; a ruling's reason stays at its size."""
    line = ("word " * page_cards.LINE_CHARS)[: page_cards.LINE_CHARS]
    whole = ("word " * 2 * page_cards.LINE_CHARS)[: 2 * page_cards.LINE_CHARS]
    refs = ["r100", "r101", "r102", "r103"]
    cited = {"text": whole, "refs": refs}
    every = list(range(1, page_cards.KNOWN_MAX + 1))
    return {"gist": _words(2 * page_cards.GIST_WORDS), "gist_from": every,
            "summary": _words(2 * page_cards.SUMMARY_WORDS), "summary_from": every,
            "known": [cited] * page_cards.KNOWN_MAX,
            "missing": [whole] * page_cards.MISSING_MAX,
            "unsure": [cited] * page_cards.UNSURE_MAX,
            "not_about": [{"ref": "r100", "reason": line,
                           "belongs_to": _words(page_cards.GIST_WORDS)}] * 3}


def test_a_page_of_three_rows_gets_the_ceiling_it_has_today(store, loop, monkeypatch) -> None:
    """Three rows sent: the ceiling is today's card (553's fullest, three
    rulings), now in the model's tokens; at the old four a token it is
    1,233 exactly, and with every card text at its guard (BRIEF 972)
    2,015. MUTATION: size the rulings at the cap whatever is
    sent and the small page's ceiling moves."""
    at = H.wall(store)
    H.told_fact(store, "Allison", "Allison is his partner", run_id="run-a")
    #: BRIEF 961: was an overheard turn, which is no longer sent to the
    #: writer; a turn of his keeps the page at three rows sent.
    H.his_turn(store, "Allison said the clinic is busy this week")
    model = Model()

    out = H.night(store, at, proxy(model, loop))

    assert out["written"] == ["allison"], out
    (body,) = model.sent
    assert len(H.shown_rows(body["messages"])) == 3, H.shown_rows(body["messages"])
    today = json.dumps(today_fullest_card())
    assert body["max_tokens"] == math.ceil(len(today) / page_cards.REPLY_CHARS_PER_TOKEN)
    monkeypatch.setattr(page_cards, "REPLY_CHARS_PER_TOKEN", 4.0)
    assert page_cards.card_ceiling(pages.load_page(store, "allison"), sent=3) == 2015
