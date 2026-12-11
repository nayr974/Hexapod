"""BRIEF 930: a liking is its own, or it is not recorded (decision 391).

(a) Before the verdict miner writes a liking or a disliking (a taste row in
`mind.taste` and an opinion in `mind.opinions`), one structured Tier A
judgement decides its origin (own / shared / caught) from evidence cited by
row; the code checks every cited row exists and is of the kind claimed; own
and shared are written with their origin and grounds; caught is not written,
one `taste.declined` ledger row says why. (b) The cull retires the caught
ones by row, out of every reader.

The arms drive the production miner (`MindLoop.tick_taste`) over a stubbed
gateway that answers each schema by name: the verdict call and the origin
call, the latter scripted from the evidence rows the request carries.
"""

from __future__ import annotations

import re
import time

import pytest
from brain.decision import questions as q
from brain.mind_loop import activities
from brain.mind_loop import taste_verdict as tv
from brain.mind_loop.loop import MindConfig, MindLoop
from brain.store import Store

from mind import goals, spent, taste, taste_origin

NOW = time.time()
SESSION = MindConfig().session_id
TARGET = "jazz"
KEY = taste.CONCEPT_PREFIX + "jazz"
ROW = re.compile(r"^\[(E\d+)\] \((\w+)\) ", re.M)


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "taste930.db") as handle:
        yield handle


def his_turn(store, text: str) -> int:
    return store.append("turns", {"session_id": SESSION, "role": "user", "text": text},
                        writer="test")


def own_line(store, text: str, *, voiced: bool = False) -> int:
    turn_id = store.append("turns", {"session_id": SESSION, "role": "assistant",
                                     "text": text}, writer="test")
    if voiced:
        store.set_speech_outcome(turn_id, outcome="spoken", spoken_ms=1200, chunks=3,
                                 writer="test")
    return turn_id


def rows_of(request) -> list[tuple[str, str]]:
    return ROW.findall(request.messages[-1]["content"])


def gateway(verdict: str, origin):
    """`complete_json` by schema: the verdict, then `origin(rows)` for the
    origin judgement (the rows `[token, kind]` the request showed)."""

    class _Gateway:
        def __init__(self) -> None:
            self.requests: list = []

        async def complete_json(self, req):
            self.requests.append(req)
            #: BRIEF 946: the exchange's sign, and the origin's shown sign,
            #: answered as the verdict's own (the sign is not what is tested).
            sign = "liking" if verdict == q.VERDICT_LIKES else "disliking"
            if req.schema_name == tv.SIGN_SCHEMA_NAME:
                return {tv.SIGN_KEY: sign}
            if req.schema_name != q.VERDICT.kind:  # the origin judgement
                #: BRIEF 945: the write path's two more required answers.
                return {"target_is": "thing", "own_ground_found": "yes",
                        "shown_sign": sign, **origin(rows_of(req))}
            return {tv.ANSWER_KEY: verdict, tv.TARGET_KEY: TARGET}

    return _Gateway()


def cite(rows, *kinds) -> list[dict[str, str]]:
    return [{"row": t, "kind": k} for t, k in rows if k in kinds]


async def mine(store, gw) -> dict:
    loop = MindLoop(store=store, gateway=gw,
                    config=MindConfig(enabled=True, taste_verdicts=True),
                    clock=lambda: NOW)
    return await loop.tick_taste()


def declined(store) -> list[dict]:
    return [r["json"] for r in store.query("ledger", where={"source": "taste"})
            if r["json"].get("event") == taste.DECLINED_EVENT]


def opinion(store, key: str = "jazz"):
    return (store.get("state", "mind.opinions") or {}).get("json", {}) \
        .get("opinions", {}).get(key) if store.get("state", "mind.opinions") else None


@pytest.mark.asyncio
async def test_a_liking_voiced_right_after_his_own_with_nothing_of_its_own_is_not_written(store):
    his_turn(store, "I really love jazz, it is my favourite music")
    own_line(store, "I love jazz too!", voiced=True)
    gw = gateway(q.VERDICT_LIKES, lambda rows: {
        "origin": "caught", "cites": cite(rows, "his_turn"),
        "why": "said in agreement with him; nothing of its own behind it"})

    await mine(store, gw)

    assert KEY not in (taste.load(store).get("targets") or {}), "a caught liking was written"
    assert opinion(store) is None, "a caught liking became an opinion"
    rows = declined(store)
    assert len(rows) == 1 and rows[0]["origin"] == "caught" and rows[0]["why"], rows


@pytest.mark.asyncio
async def test_the_same_target_after_a_reading_pass_of_its_own_that_liked_it_is_shared(store):
    store.set("state", "curiosity.jazz-improvisation", {"json": {
        "status": "resolved", "question": "what makes jazz improvisation work",
        "answer": "listening and answering in the moment; I liked that about jazz"}},
        writer="test")
    his_turn(store, "I really love jazz")
    own_line(store, "I love jazz too, the improvising is wonderful", voiced=True)
    gw = gateway(q.VERDICT_LIKES, lambda rows: {
        "origin": "shared", "cites": cite(rows, "finding", "his_turn"),
        "why": "he loves it and its own reading liked the improvising"})

    await mine(store, gw)

    row = (taste.load(store).get("targets") or {}).get(KEY) or {}
    assert row.get("origin") == "shared", row
    assert {g["kind"] for g in row["grounds"]} == {"finding", "his_turn"}
    assert (opinion(store) or {}).get("origin") == "shared"
    assert declined(store) == []


@pytest.mark.asyncio
async def test_a_liking_it_held_before_he_spoke_is_own(store):
    own_line(store, "jazz is the music I keep coming back to")
    his_turn(store, "I love jazz")
    own_line(store, "I love jazz", voiced=True)
    gw = gateway(q.VERDICT_LIKES, lambda rows: {
        "origin": "own", "cites": cite(rows, "own_line"),
        "why": "it said so before he spoke"})

    await mine(store, gw)

    row = (taste.load(store).get("targets") or {}).get(KEY) or {}
    assert row.get("origin") == "own", row
    assert [g["kind"] for g in row["grounds"]] == ["own_line"]


@pytest.mark.asyncio
async def test_a_judgement_citing_a_row_that_does_not_exist_is_refused(store):
    own_line(store, "jazz is the music I keep coming back to")
    his_turn(store, "I love jazz")
    own_line(store, "I love jazz", voiced=True)
    gw = gateway(q.VERDICT_LIKES, lambda rows: {
        "origin": "own", "cites": [{"row": "E99", "kind": "own_line"}],
        "why": "an invented row"})

    await mine(store, gw)

    assert KEY not in (taste.load(store).get("targets") or {}), "a refused judgement wrote"
    rows = declined(store)
    assert len(rows) == 1 and "does not exist" in str(rows[0]["refused"]), rows


@pytest.mark.asyncio
async def test_a_disliking_is_judged_the_same_way(store):
    his_turn(store, "I can't stand jazz")
    own_line(store, "Ugh, I can't stand jazz either", voiced=True)
    gw = gateway(q.VERDICT_DISLIKES, lambda rows: {
        "origin": "caught", "cites": cite(rows, "his_turn"),
        "why": "his dislike repeated"})

    await mine(store, gw)

    assert KEY not in (taste.load(store).get("targets") or {})
    rows = declined(store)
    assert len(rows) == 1 and rows[0]["polarity"] == -1, rows


def test_a_retired_taste_is_read_by_none_of_the_four_readers(store):
    state = taste.empty_state()
    state["targets"]["miles davis"] = {"label": "Miles Davis", "kind": "topic",
                                       "charge": 0.8, "conf": 0.9, "n": 3, "last": NOW,
                                       "src": "verdict", "evidence": [1]}
    taste.refresh_lines(state)
    taste.save(store, state)
    store.set("state", "mind.music", {"json": {"last": {"artist": "Miles Davis"},
                                               "recent": [{"artist": "Miles Davis"}]}},
              writer="test")
    artists = {"miles davis"}
    #: Read by all four before the cull (the arm is not vacuous).
    assert taste.resolve(store, "miles davis") > 0
    assert activities._taste_match(store, artists) == "Miles Davis"
    assert "Miles Davis" in taste.taste_line(taste.load(store))
    assert "Miles Davis" in goals.own_ground(store)["tastes"][0]

    items = [{**item, "result": {"origin": "caught", "refused": "", "why": "his",
                                 "grounds": []}}
             for item in taste_origin.held(store)]
    assert taste_origin.retire(store, items, now=NOW)["taste"] == 1

    #: the gate's gain (`mood` through `taste.resolve`), music's match, the
    #: relief prompt's "What you like" (`taste_line`), the project slot's
    #: ground (`goals.own_ground`).
    assert taste.resolve(store, "miles davis") == 0.0
    assert activities._taste_match(store, artists) is None
    assert "Miles Davis" not in taste.taste_line(taste.load(store))
    assert not goals.own_ground(store)["tastes"]
    row = taste.load(store)["targets"]["miles davis"]
    assert row["charge"] == 0.8 and row[taste.RETIRED]["origin"] == "caught", "history kept"
    #: Idempotent: a second apply retires nothing.
    assert taste_origin.retire(store, items, now=NOW)["taste"] == 0
    assert spent.opinions_of({"opinions": {"x": {"retired": {"at": "x"}}}}) == {}
