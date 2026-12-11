"""BRIEF 930b: the taste-origin judgement's reply is never cut, a cite the
check refuses is asked again once, and the cull tool lists every caught one
by kind (personality.md 5.3, tastes).

THE LIVE FAULT (the 930 dry run, 12-10 22:47Z-01:37Z): 30 FAILED, all
"BadJson: tier a: reply is not JSON (Unterminated string starting at: line
~33-37 column 10)": the engine's reply is INDENTED, the cites take ~400
characters before `why` opens at column 10, and the cap (`cap_of` reckoned
the reply compact) ran out inside it. Now the cap is reckoned on the reply
as the engine writes it, so a reply at every bound parses whole under it.

The model is a scripted stub: NO model call is made.
"""

from __future__ import annotations

import json
import math
from typing import Any

import pytest
from brain.decision import questions as q
from brain.mind_loop import taste_verdict as tv
from brain.store import Store
from mind.position import REPLY_CHARS_PER_TOKEN

from mind import taste, taste_origin
from tests.rules.test_930_a_taste_is_its_own import (
    KEY,
    cite,
    declined,
    gateway,
    his_turn,
    mine,
    own_line,
)
from tests.rules.test_930_the_taste_cull_tool import (
    NOW,
    SESSION,
    Engine,
    synthesize,
    tool,
)


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "taste930b.db") as handle:
        yield handle


def at_every_bound(schema: dict[str, Any]) -> Any:
    """A reply at every bound of `schema`: each string its maxLength of
    words, each array its maxItems, each enum its longest word."""
    if "enum" in schema:
        return max(schema["enum"], key=lambda e: len(str(e)))
    kind = schema["type"]
    if kind == "string":
        return ("because it said so " * 40)[: schema["maxLength"]]
    if kind == "array":
        return [at_every_bound(schema["items"]) for _ in range(schema["maxItems"])]
    return {k: at_every_bound(v) for k, v in schema["properties"].items()}


def cut(reply: Any, max_tokens: int) -> str:
    """The reply as the engine writes it (indented 2: the live cut's column
    10), cut where the cap would cut it."""
    return json.dumps(reply, indent=2)[: math.floor(max_tokens * REPLY_CHARS_PER_TOKEN)]


# ------------------------------- 1. a why at its maxLength parses whole


def test_a_why_at_its_maxlength_parses_whole_under_the_cap() -> None:
    reply = at_every_bound(dict(taste_origin.SCHEMA))
    assert len(reply["why"]) == taste_origin.WHY_CHARS
    assert len(reply["cites"]) == taste_origin.CITES_MAX
    request = tv.origin_request([{"role": "user", "content": "x"}])
    text = cut(reply, request.max_tokens)
    try:
        got = json.loads(text)
    except ValueError as exc:
        pytest.fail(f"a reply at every bound was cut at max_tokens "
                    f"{request.max_tokens} ({len(text)} of "
                    f"{len(json.dumps(reply, indent=2))} chars): {exc}")
    assert got["why"] == reply["why"]


# ------------------ 2. a refused cite is asked again once, at the write


def scripted(*answers):
    """The origin answers in order; the requests' user texts kept."""
    seen: list[str] = []

    def origin(rows):
        seen.append(len(seen))
        #: BRIEF 945: the write path's two more required answers.
        return {"target_is": "thing", "own_ground_found": "yes",
                **answers[min(len(seen), len(answers)) - 1](rows)}

    return origin, seen


@pytest.mark.asyncio
async def test_a_refused_then_good_judgement_is_decided_on_the_retry(store) -> None:
    own_line(store, "jazz is the music I keep coming back to")
    his_turn(store, "I love jazz")
    own_line(store, "I love jazz", voiced=True)
    origin, seen = scripted(
        lambda rows: {"origin": "own", "cites": [{"row": "E99", "kind": "own_line"}],
                      "why": "an invented row"},
        lambda rows: {"origin": "own", "cites": cite(rows, "own_line"),
                      "why": "it said so before he spoke"})
    gw = gateway(q.VERDICT_LIKES, origin)

    await mine(store, gw)

    asks = [r for r in gw.requests if r.schema_name == tv.ORIGIN_SCHEMA_NAME]
    assert len(asks) == 2, f"the refused cite was asked {len(asks)} time(s)"
    assert "E99" in asks[1].messages[-1]["content"], "the retry does not say what was refused"
    row = (taste.load(store).get("targets") or {}).get(KEY) or {}
    assert row.get("origin") == "own", row
    assert declined(store) == []


@pytest.mark.asyncio
async def test_a_twice_refused_judgement_is_undecided_and_not_written(store) -> None:
    own_line(store, "jazz is the music I keep coming back to")
    his_turn(store, "I love jazz")
    own_line(store, "I love jazz", voiced=True)
    gw = gateway(q.VERDICT_LIKES, lambda rows: {
        "origin": "own", "cites": [{"row": "E1", "kind": "soul"}], "why": "wrong kind"})

    await mine(store, gw)

    asks = [r for r in gw.requests if r.schema_name == tv.ORIGIN_SCHEMA_NAME]
    assert len(asks) == 2, f"asked {len(asks)} time(s)"
    assert KEY not in (taste.load(store).get("targets") or {}), "a twice-refused one wrote"
    rows = declined(store)
    assert len(rows) == 1 and rows[0]["refused"], rows


class Refuser(Engine):
    """A cite of the wrong kind every time."""

    async def complete_json(self, req):
        self.tags.append(dict(req.tags))
        return {"origin": "caught", "cites": [{"row": "E1", "kind": "soul"}],
                "why": "wrong kind"}


def test_the_tool_asks_a_refused_cite_again_and_twice_refused_is_undecided(tmp_path):
    mod = tool()
    db = tmp_path / "cull930b.db"
    synthesize(db)
    engine = Refuser()
    out = mod.run(str(db), apply=True, now=NOW, gateway=engine, session_id=SESSION,
                  active=lambda: "inactive")
    assert len(engine.tags) == 2 * out["held"], "each refused cite is asked once more"
    assert out["by_class"].get("undecided") == out["held"], out["by_class"]
    assert out["retired"] == {"taste": 0, "opinion": 0, "skipped": 0}


# ---------------- 3. the tool lists every caught one by kind; names_a_thing


class Namer(Engine):
    """`Engine`, and `names_a_thing` no for rain."""

    def __init__(self) -> None:
        super().__init__()
        self.schemas: list[dict] = []

    async def complete_json(self, req):
        self.schemas.append(dict(req.schema))
        got = dict(await super().complete_json(req))
        target = req.messages[-1]["content"].split(": ", 1)[1].split("\n", 1)[0]
        got["names_a_thing"] = "no" if target == "rain" else "yes"
        return got


def test_the_output_lists_every_caught_item_by_kind_and_names_a_thing(tmp_path):
    mod = tool()
    db = tmp_path / "cull930b.db"
    synthesize(db)
    with Store.open_read_only(str(db)) as store:
        jazz = taste.load(store)["targets"]["concept::jazz"]
    g = taste.gated(jazz)
    kind = "gated+" if g > 0 else "gated-" if g < 0 else "ungated"
    engine = Namer()

    dry = mod.run(str(db), apply=False, now=NOW, gateway=engine, session_id=SESSION,
                  examples=1)

    caught = dry.get("caught_by_kind")
    assert caught is not None, "no full caught list in the output"
    assert {k: v for k, v in caught.items() if v} == {kind: ["jazz +"], "opinion": ["jazz +"]}
    assert set(caught) == {"ungated", "gated-", "gated+", "opinion"}
    assert all(e.get("kind") in caught for c in dry["examples"].values() for e in c), \
        "an example is not tagged with its kind"
    assert len(dry["examples"]["caught"]) == 1 < dry["by_class"]["caught"]

    names = dry.get("names_a_thing")
    assert names is not None, "no names_a_thing in the output"
    assert names["by_class"] == {"own": {"yes": 0, "no": 1}, "caught": {"yes": 2, "no": 0}}
    assert names["by_kind"] == {kind: {"yes": 1, "no": 1}, "opinion": {"yes": 1, "no": 0}}
    assert names["no"] == [{"target": "rain +", "kind": kind}]
    assert all("names_a_thing" in s["properties"] for s in engine.schemas)
    request = tv.origin_request([], schema=taste_origin.TOOL_SCHEMA)
    reply = at_every_bound(dict(taste_origin.TOOL_SCHEMA))
    assert json.loads(cut(reply, request.max_tokens)) == reply


def test_the_write_paths_schema_has_no_names_a_thing() -> None:
    assert "names_a_thing" not in taste_origin.SCHEMA["properties"]
    assert "names_a_thing" not in tv.origin_request([]).schema["properties"]
