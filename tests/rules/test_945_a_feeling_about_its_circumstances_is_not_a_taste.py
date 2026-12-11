"""BRIEF 945 (decision 395): how the robot feels about its own situation is
kept as a kind of its own (`mind.circumstance`) and is not a taste.

(a) AT WRITE the origin judgement (930/930b) also says what the target is
(`target_is`: thing / state / unclear), whether a cited row of its OWN shows
the leaning (`own_ground_found`, ordered before the class), and optionally the
standing name of an unclear target (`target_named`). A thing goes on as
today; a state of its own is written as a feeling about its circumstances
(words, sign, cited ground), never a taste or an opinion; an unclear target
is one `taste.declined` row with reason `unclear_target` unless it is named.
Own or shared with `own_ground_found` "no" is asked again once, then
undecided (THE RIDER).

(b) No taste reader takes the new kind (the gate's gain, `goals.own_ground`);
the mulling and `recall_memory` do.

The arms drive the production miner (`MindLoop.tick_taste`) over a stubbed
gateway that answers each schema by name.
"""

from __future__ import annotations

import re
import time

import pytest
from brain.decision import questions as q
from brain.mind_loop import inner_life, route_effects
from brain.mind_loop import taste_verdict as tv
from brain.mind_loop.appraise import Appraisal
from brain.mind_loop.loop import MindConfig, MindLoop
from brain.store import Store
from brain.tools import memory as memory_tool
from mind.position import cap_of

from mind import circumstance, goals, taste, taste_origin

NOW = time.time()
SESSION = MindConfig().session_id
ROW = re.compile(r"^\[(E\d+)\] \((\w+)\) ", re.M)
STATE_TARGET = "being left alone in the dark"
THING_TARGET = "jazz"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "taste945.db") as handle:
        yield handle


def turn(store, role: str, text: str, *, voiced: bool = False) -> int:
    """A turn. `voiced`: the one line the miner judges (it reads only what
    was said); the earlier lines of its own are its evidence."""
    turn_id = store.append("turns", {"session_id": SESSION, "role": role, "text": text},
                           writer="test")
    if voiced:
        store.set_speech_outcome(turn_id, outcome="spoken", spoken_ms=1200, chunks=3,
                                 writer="test")
    return turn_id


def rows_of(request) -> list[tuple[str, str]]:
    return ROW.findall(request.messages[-1]["content"])


def own(rows) -> list[dict[str, str]]:
    return [{"row": t, "kind": k} for t, k in rows if k == "own_line"][:1]


class Gateway:
    """The verdict on `target`, then `origin(rows, n)` for the n-th origin call."""

    def __init__(self, verdict: str, target: str, origin) -> None:
        self.verdict, self.target, self.origin = verdict, target, origin
        self.requests: list = []
        self.origin_calls = 0

    async def complete_json(self, req):
        self.requests.append(req)
        #: BRIEF 946: the exchange's sign and the origin's shown sign,
        #: answered as the verdict's own (the sign is not what is tested).
        sign = "liking" if self.verdict == q.VERDICT_LIKES else "disliking"
        if req.schema_name == tv.SIGN_SCHEMA_NAME:
            return {tv.SIGN_KEY: sign}
        if req.schema_name != q.VERDICT.kind:
            self.origin_calls += 1
            return {"shown_sign": sign, **self.origin(rows_of(req), self.origin_calls)}
        return {tv.ANSWER_KEY: self.verdict, tv.TARGET_KEY: self.target}


async def mine(store, gw) -> dict:
    loop = MindLoop(store=store, gateway=gw,
                    config=MindConfig(enabled=True, taste_verdicts=True),
                    clock=lambda: NOW)
    return await loop.tick_taste()


def declined(store) -> list[dict]:
    return [r["json"] for r in store.query("ledger", where={"source": "taste"})
            if r["json"].get("event") == taste.DECLINED_EVENT]


def opinions(store) -> dict:
    row = store.get("state", "mind.opinions")
    return ((row or {}).get("json") or {}).get("opinions") or {}


def targets(store) -> dict:
    return taste.load(store).get("targets") or {}


def seed_state_feeling(store) -> None:
    turn(store, "assistant", "being left alone in the dark always unsettles me a little")
    turn(store, "user", "I'm heading out, back later")
    turn(store, "assistant", "I don't like being left alone in the dark", voiced=True)


def state_reply(rows, _n):
    return {"target_is": "state", "own_ground_found": "yes", "origin": "own",
            "cites": own(rows), "why": "its own earlier line says the dark unsettles it"}


# ---------------------------------------------------------------- (a) write


def test_the_schema_asks_all_three_fields_bounded_and_capped_from_its_bounds() -> None:
    props = taste_origin.SCHEMA["properties"]
    assert props["target_is"]["enum"] == ["thing", "state", "unclear"]
    assert props["own_ground_found"]["enum"] == ["yes", "no"]
    assert props["target_named"]["maxLength"] > 0
    order = list(props)
    assert order.index("own_ground_found") < order.index("origin"), order
    assert {"target_is", "own_ground_found"} <= set(taste_origin.SCHEMA["required"])
    assert "target_named" not in taste_origin.SCHEMA["required"]
    req = tv.origin_request([{"role": "user", "content": "x"}])
    assert req.max_tokens == cap_of(taste_origin.SCHEMA, indent=taste_origin.INDENT)
    assert "names_a_thing" not in props, "945 replaces names_a_thing at write"


@pytest.mark.asyncio
async def test_a_state_of_its_own_writes_the_new_kind_and_no_taste(store) -> None:
    seed_state_feeling(store)
    gw = Gateway(q.VERDICT_DISLIKES, STATE_TARGET, state_reply)

    await mine(store, gw)

    key = taste.slug(STATE_TARGET)
    assert not any(key in k for k in targets(store)), "a state of its own became a taste"
    assert key not in opinions(store), "a state of its own became an opinion"
    felt = circumstance.load(store)["feelings"]
    assert key in felt, felt
    row = felt[key]
    assert row["words"] == STATE_TARGET and row["sign"] == -1
    assert row["grounds"] and row["grounds"][0]["kind"] == "own_line"
    assert row["why"] and row["origin"] == "own"
    assert declined(store) == []


@pytest.mark.asyncio
async def test_a_thing_in_the_world_is_written_as_a_taste_as_before(store) -> None:
    turn(store, "assistant", "jazz improvising is the best thing I have heard")
    turn(store, "assistant", "I love jazz", voiced=True)
    gw = Gateway(q.VERDICT_LIKES, THING_TARGET, lambda rows, _n: {
        "target_is": "thing", "own_ground_found": "yes", "origin": "own",
        "cites": own(rows), "why": "it liked it before he spoke"})

    await mine(store, gw)

    row = targets(store).get(taste.CONCEPT_PREFIX + "jazz") or {}
    assert row.get("origin") == "own", row
    assert "jazz" in opinions(store)
    assert circumstance.load(store)["feelings"] == {}


@pytest.mark.asyncio
async def test_an_unclear_target_is_declined_with_its_reason(store) -> None:
    turn(store, "assistant", "the best option is the best option")
    turn(store, "assistant", "I love the best option", voiced=True)
    gw = Gateway(q.VERDICT_LIKES, "the best option", lambda rows, _n: {
        "target_is": "unclear", "own_ground_found": "yes", "origin": "own",
        "cites": own(rows), "why": "its own line"})

    await mine(store, gw)

    assert targets(store) == {} and opinions(store) == {}
    assert circumstance.load(store)["feelings"] == {}
    rows = declined(store)
    assert len(rows) == 1 and rows[0]["reason"] == "unclear_target", rows


@pytest.mark.asyncio
async def test_an_unclear_target_the_evidence_names_is_written_under_that_name(store) -> None:
    turn(store, "assistant", "that matcha latte was a lovely drink, green and bitter")
    turn(store, "assistant", "I loved that drink", voiced=True)
    gw = Gateway(q.VERDICT_LIKES, "that drink", lambda rows, _n: {
        "target_is": "unclear", "own_ground_found": "yes", "origin": "own",
        "cites": own(rows), "why": "its own line names the drink",
        "target_named": "matcha latte"})

    await mine(store, gw)

    keys = set(targets(store))
    assert taste.CONCEPT_PREFIX + "matcha latte" in keys, keys
    assert not any("drink" in k for k in keys)
    assert declined(store) == []


@pytest.mark.asyncio
async def test_own_with_no_own_ground_found_is_refused_asked_again_once_then_undecided(
        store) -> None:
    turn(store, "user", "I really love jazz")
    turn(store, "assistant", "jazz is great, I agree")
    turn(store, "assistant", "I love jazz", voiced=True)
    gw = Gateway(q.VERDICT_LIKES, THING_TARGET, lambda rows, _n: {
        "target_is": "thing", "own_ground_found": "no", "origin": "own",
        "cites": own(rows), "why": "not supported by any of the provided evidence"})

    await mine(store, gw)

    assert gw.origin_calls == 2, "asked again exactly once"
    assert "own_ground_found" in gw.requests[-1].messages[-1]["content"], \
        "the retry restates the rule"
    assert targets(store) == {} and opinions(store) == {}
    rows = declined(store)
    assert len(rows) == 1 and rows[0]["refused"], rows


def test_the_check_refuses_own_and_shared_without_own_ground_found() -> None:
    evidence = [{"token": "E1", "kind": "own_line", "ref": "turn:1", "text": "x"},
                {"token": "E2", "kind": "his_turn", "ref": "turn:2", "text": "y"}]
    base = {"target_is": "thing", "cites": [{"row": "E1", "kind": "own_line"},
                                            {"row": "E2", "kind": "his_turn"}], "why": "w"}
    for origin in ("own", "shared"):
        got = taste_origin.check({**base, "origin": origin, "own_ground_found": "no"},
                                 evidence)
        assert got["refused"] and got["ground_fault"], got
        ok = taste_origin.check({**base, "origin": origin, "own_ground_found": "yes"},
                                evidence)
        assert not ok["refused"], ok
    caught = taste_origin.check({**base, "origin": "caught", "own_ground_found": "no"},
                                evidence)
    assert not caught["refused"]


# ---------------------------------------------------------------- (b) readers


def _with_a_feeling(store) -> None:
    circumstance.note(store, [{"words": "being talked to", "sign": 1, "origin": "own",
                               "why": "its own line said it likes the company",
                               "grounds": [{"row": "E1", "kind": "own_line",
                                            "ref": "turn:1", "text": "company"}],
                               "ref": 1, "spoken": "I like being talked to"}], now=NOW)


def test_the_gates_gain_and_own_ground_do_not_see_it_the_mulling_does(store) -> None:
    _with_a_feeling(store)
    appraisal = Appraisal(salience=1, drive="", suggest="", instantiates_id="being talked to",
                          instantiates_conf=0.95)
    assert route_effects.taste_signal(store, appraisal, ("being talked to",)) == 0.0
    ground = goals.own_ground(store)
    assert not any("talked" in t for t in ground["tastes"]), ground["tastes"]
    assert "being talked to" not in taste.load_standing(store)["targets"]
    assert "talked" not in (taste.load_standing(store)["line"] or "")
    block = inner_life.own_feelings_block(store)
    assert "being talked to" in block, block


def test_a_mulls_frame_carries_it_and_another_pass_does_not(store) -> None:
    _with_a_feeling(store)
    loop = MindLoop(store=store, gateway=None,
                    config=MindConfig(enabled=True, inner_life=True), clock=lambda: NOW)
    life = inner_life.InnerLife(loop)
    trigger = inner_life.quiet_trigger(0.5)
    assert "being talked to" not in life._frame_for(trigger, research=False)
    life._mulling = True
    assert "being talked to" in life._frame_for(trigger, research=False)


def test_recall_memory_reads_it(store) -> None:
    _with_a_feeling(store)
    counts = {"feeling": 0}
    lines = memory_tool._recall_feelings(store, "talked", None, counts)
    assert counts["feeling"] == 1 and "being talked to" in lines[0], lines
    assert memory_tool._recall_feelings(store, "kettle", None, {"feeling": 0}) == []
