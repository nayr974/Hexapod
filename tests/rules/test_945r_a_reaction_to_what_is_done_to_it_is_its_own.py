"""BRIEF 945 RIDER (decision 396; Ryan: "I don't dislike the idea of it
likeing or disliking things I've named it ... The one with weight might be
'the butter plan'"): a liking or disliking of something said or done TO the
robot (a name he gives it, how he addresses it, a joke at its expense, a plan
for its body) is its OWN reaction and is written, whoever raised the subject;
CAUGHT is taking on his preference about some third thing with nothing of
its own behind it beyond agreeing. No list of names: the instruction is
restated in general terms for the write path and the cull tool, and the line
judged is shown as a row of its own (`own_reply`), so a reaction can be its
own ground. And the tool's `--recheck-caught` mode.
"""

from __future__ import annotations

import importlib.util
import json
import re
import sys
import time
from pathlib import Path

import pytest
from brain.decision import questions as q
from brain.mind_loop import taste_verdict as tv
from brain.mind_loop.loop import MindConfig, MindLoop
from brain.store import Store

from mind import taste, taste_origin

ROOT = Path(__file__).resolve().parents[2]
NOW = time.time()
SESSION = MindConfig().session_id
ROW = re.compile(r"^\[(E\d+)\] \((\w+)\) ", re.M)


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "taste945r.db") as handle:
        yield handle


def turn(store, role: str, text: str, *, voiced: bool = False) -> int:
    turn_id = store.append("turns", {"session_id": SESSION, "role": role, "text": text},
                           writer="test")
    if voiced:
        store.set_speech_outcome(turn_id, outcome="spoken", spoken_ms=1200, chunks=3,
                                 writer="test")
    return turn_id


class Gateway:
    """The verdict on `target`; the origin judge stands in for the reading:
    it answers OWN on a row of its own when the instruction it was given says
    a reaction to what is done TO the robot is its own, citing the row; and
    CAUGHT on his turn otherwise."""

    def __init__(self, verdict: str, target: str, *, reaction: bool) -> None:
        self.verdict, self.target, self.reaction = verdict, target, reaction
        self.origin_requests: list = []

    async def complete_json(self, req):
        if req.schema_name == q.VERDICT.kind:
            return {tv.ANSWER_KEY: self.verdict, tv.TARGET_KEY: self.target}
        #: BRIEF 946: the exchange's sign and the origin's shown sign,
        #: answered as the verdict's own (the sign is not what is tested).
        sign = "liking" if self.verdict == q.VERDICT_LIKES else "disliking"
        if req.schema_name == tv.SIGN_SCHEMA_NAME:
            return {tv.SIGN_KEY: sign}
        return {"shown_sign": sign, **self._origin(req)}

    def _origin(self, req):
        self.origin_requests.append(req)
        rows = ROW.findall(req.messages[-1]["content"])
        own = [{"row": t, "kind": k} for t, k in rows if k in taste_origin.OWN_KINDS][:1]
        his = [{"row": t, "kind": k} for t, k in rows if k == "his_turn"][:1]
        told = "said or done TO the robot" in req.messages[0]["content"]
        if self.reaction and told and own:
            return {"target_is": "thing", "own_ground_found": "yes", "origin": "own",
                    "cites": own, "why": "its own reaction to the name he gave it"}
        return {"target_is": "thing", "own_ground_found": "no", "origin": "caught",
                "cites": his, "why": "his preference, agreed with"}


async def mine(store, gw) -> dict:
    loop = MindLoop(store=store, gateway=gw,
                    config=MindConfig(enabled=True, taste_verdicts=True),
                    clock=lambda: NOW)
    return await loop.tick_taste()


def test_the_instruction_says_both_in_general_terms_for_the_write_and_the_tool() -> None:
    for names in (False, True):
        system = taste_origin.messages(target="x", polarity=1, line="y", evidence=[],
                                       names=names)[0]["content"]
        assert "said or done TO the robot" in system
        assert "whoever raised the subject" in system
        assert "third thing" in system
    assert "own_reply" in taste_origin.KINDS and "own_reply" in taste_origin.OWN_KINDS


@pytest.mark.asyncio
async def test_being_called_a_name_raised_only_by_him_with_its_reply_reacting_is_own(
        store) -> None:
    turn(store, "user", "I'm going to call you Sparky from now on")
    turn(store, "assistant", "Being called Sparky? I actually like being called Sparky",
         voiced=True)
    gw = Gateway(q.VERDICT_LIKES, "being called Sparky", reaction=True)

    await mine(store, gw)

    row = (taste.load(store).get("targets") or {}).get(
        taste.CONCEPT_PREFIX + taste.slug("being called Sparky")) or {}
    assert row.get("origin") == "own", (row, gw.origin_requests[0].messages[-1]["content"])
    assert {g["kind"] for g in row["grounds"]} == {"own_reply"}


@pytest.mark.asyncio
async def test_the_2001_remaster_praised_by_him_and_agreed_with_is_caught(store) -> None:
    turn(store, "user", "the 2001 remaster is the best version, by far")
    turn(store, "assistant", "Yes, the 2001 remaster is the best", voiced=True)
    gw = Gateway(q.VERDICT_LIKES, "the 2001 remaster", reaction=False)

    await mine(store, gw)

    assert (taste.load(store).get("targets") or {}) == {}
    declined = [r["json"] for r in store.query("ledger", where={"source": "taste"})
                if r["json"].get("event") == taste.DECLINED_EVENT]
    assert len(declined) == 1 and declined[0]["origin"] == "caught"


# ------------------------------------------------- the tool's --recheck-caught


def tool():
    path = ROOT / "tools/catch_up_930_taste_cull.py"
    spec = importlib.util.spec_from_file_location("catch_up_930_taste_cull", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


class ToolEngine:
    """The write path's schema (945 + 946's shown_sign): own for a name it
    was given, caught otherwise."""

    def __init__(self) -> None:
        self.requests: list = []

    async def complete_json(self, req):
        self.requests.append(req)
        assert "shown_sign" in req.schema["properties"], "946: in the same call"
        text = req.messages[-1]["content"]
        own = [{"row": t, "kind": k} for t, k in ROW.findall(text)
               if k in taste_origin.OWN_KINDS][:1]
        if text.startswith("The robot likes: being called Sparky") and own:
            return {"target_is": "thing", "own_ground_found": "yes",
                    "shown_sign": "liking", "origin": "own", "cites": own,
                    "why": "its reaction"}
        his = [{"row": t, "kind": k} for t, k in ROW.findall(text) if k == "his_turn"][:1]
        return {"target_is": "thing", "own_ground_found": "no", "shown_sign": "none",
                "origin": "caught", "cites": his, "why": "his"}


def test_recheck_caught_rejudges_only_the_caught_into_a_new_journal(tmp_path) -> None:
    mod = tool()
    db = tmp_path / "r945.db"
    with Store.open(db) as store:
        state = taste.empty_state()
        day = taste.iso(NOW)[:10]
        for words, said in (("being called Sparky", "I like being called Sparky"),
                            ("the 2001 remaster", "the 2001 remaster is the best"),
                            ("rain", "I like rain")):
            turn(store, "user", f"what about {words}")
            ref = turn(store, "assistant", said)
            taste.note_concept(state, words, now_date=day, felt=0.7, moment_id=ref,
                               label=words, gloss=said)
        taste.save(store, state)
        #: the cull already retired the remaster as caught: still re-judged.
        remaster = [{**i, "result": {"origin": "caught", "why": "his"}}
                    for i in taste_origin.held(store) if i["target"] == "the 2001 remaster"]
        assert taste_origin.retire(store, remaster, now=NOW)["taste"] == 1
    c = taste.CONCEPT_PREFIX
    old = tmp_path / "930b.jsonl"
    old.write_text("\n".join(json.dumps({"key": f"taste\t{c}{taste.slug(w)}",
                                         "result": {"origin": o, "refused": ""}})
                             for w, o in (("being called Sparky", "caught"),
                                          ("the 2001 remaster", "caught"),
                                          ("rain", "own"))) + "\n")
    new = tmp_path / "945r.jsonl"
    gw = ToolEngine()
    out = mod.run(str(db), apply=False, now=NOW, gateway=gw, session_id=SESSION,
                  recheck_caught=True, from_journal=str(old), journal=str(new))
    assert out["asked"] == 2, out
    assert [x["target"] for x in out["to_own"]] == ["being called Sparky +"]
    assert out["to_own"][0]["kind"] == "ungated" or out["to_own"][0]["kind"].startswith(
        "gated")
    assert [x["target"] for x in out["still_caught"]] == ["the 2001 remaster +"]
    assert {r.deadline_s for r in gw.requests} == {60.0}
    assert len(new.read_text().splitlines()) == 2, "into the NEW journal"
    assert len(old.read_text().splitlines()) == 3, "the given journal untouched"

    #: PLANNING'S RULING: the full pass, every held one and the caught, read-only.
    gw = ToolEngine()
    full = mod.run(str(db), apply=False, now=NOW, gateway=gw, session_id=SESSION,
                   full_pass=True, journal=str(tmp_path / "full.jsonl"))
    assert full["asked"] == 3 and {r.deadline_s for r in gw.requests} == {60.0}
    assert full["counts"]["origin"] == {"own": 1, "caught": 2}, full["counts"]
    assert full["counts"]["shown_sign"] == {"liking": 1, "none": 2}
    assert {n["target"] for n in full["names"]["caught"]} == {"the 2001 remaster +",
                                                              "rain +"}
    assert len(full["names"]["none_shown"]) == 2 and full["sign_opposed_count"] == 0
    #: BRIEF 946 (3): the counts from the full pass's journal, no model call.
    with Store.open_read_only(db) as store:
        counts = mod.sign_counts(store, tmp_path / "full.jsonl", examples=40)
    assert counts["mode"] == "946-sign-counts" and counts["asked"] == 3
    assert counts["stored_by_shown"] == {"+": {"liking": 1, "none": 2}, "-": {}}
    assert counts["none_shown_count"] == 2 and counts["sign_opposed_count"] == 0
    with pytest.raises(SystemExit, match="dry run"):
        mod.run(str(db), apply=True, now=NOW, gateway=gw, session_id=SESSION,
                full_pass=True)
