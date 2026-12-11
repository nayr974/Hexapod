"""BRIEF 946 (1), (2) and the bar's replay: a taste's sign is what the
exchange shows, not what one line says.

(1) THE MINER'S SIGN READ: a line the miner reads as a verdict is read again
across its exchange (`taste_origin.exchange_turns`, the same shape the
origin judge is shown): the robot's lines on the target, his around them,
one call answering liking / disliking / mixed / none. The stored sign is the
shown one; mixed and none write no taste. The butter exchange as said (turns
38289-38300: "The butter." ... "Please don't smear butter on my joints." ...
"Butter in the joints. That's your plan." ... "The butter plan. You, the
butter, the plane. I've lost it twice, so it must be good.") is a DISLIKING.

(2) AT WRITE the origin judgement's `shown_sign` wins: the stored sign agrees
or the shown one is written; none or mixed is `taste.declined`, `no_sign`.

(3) THE BAR'S REPLAY: `{item, target, exchange[{who, text}]}` in, `{item,
shown_sign}` out, through the same read.
"""

from __future__ import annotations

import datetime as dt
import importlib.util
import json
import re
import time
from pathlib import Path

import pytest
from brain.decision import questions as q
from brain.mind_loop import taste_verdict as tv
from brain.mind_loop.loop import MindConfig, MindLoop
from brain.store import Store
from mind.position import cap_of

from mind import taste, taste_origin

NOW = time.time()
SESSION = MindConfig().session_id
ROOT = Path(__file__).resolve().parents[2]
ROBOT = ["The butter.",
         "Please don't smear butter on my joints.",
         "Butter in the joints. That's your plan.",
         "The butter plan. You, the butter, the plane. I've lost it twice, so it must "
         "be good."]
HIS = ["I'm going to put butter on you.",
       "yes, butter, all over your joints",
       "that's the plan, the butter plan"]


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "taste946b.db") as handle:
        yield handle


def turn(store, role: str, text: str, *, at: float, voiced: bool = False) -> int:
    turn_id = store.append("turns", {"session_id": SESSION, "role": role, "text": text},
                           writer="test")
    store._conn.execute("UPDATE turns SET ts = ? WHERE id = ?",
                        (dt.datetime.fromtimestamp(at, dt.UTC).isoformat(), turn_id))
    store._conn.commit()
    if voiced:
        store.set_speech_outcome(turn_id, outcome="spoken", spoken_ms=1200, chunks=3,
                                 writer="test")
    return turn_id


def butter(store) -> int:
    t = NOW - 600
    for n, (his, mine) in enumerate(zip(HIS, ROBOT, strict=False)):
        turn(store, "user", his, at=t + 40 * n)
        turn(store, "assistant", mine, at=t + 40 * n + 20)
    return turn(store, "assistant", ROBOT[-1], at=t + 200, voiced=True)


def shown_by_reading(content: str) -> str:
    """The stub engine's reading: a refusal in the robot's lines is a dislike."""
    return "disliking" if "Please don't smear butter" in content else "liking"


class Gateway:
    """The line alone reads as a liking ("so it must be good"); the sign
    read answers from what it is SHOWN; the origin echoes the sign asked."""

    def __init__(self, sign: str | None = None) -> None:
        self.sign_asks: list = []
        self.origin: list = []
        self.sign = sign

    async def complete_json(self, req):
        if req.schema_name == q.VERDICT.kind:
            return {tv.ANSWER_KEY: q.VERDICT_LIKES, tv.TARGET_KEY: "the butter plan"}
        content = req.messages[-1]["content"]
        if req.schema_name == tv.SIGN_SCHEMA_NAME:
            self.sign_asks.append(req)
            return {tv.SIGN_KEY: self.sign or shown_by_reading(content)}
        self.origin.append(req)
        own = re.search(r"\[(E\d+)\] \(own_line\)", content).group(1)
        echoed = "liking" if "The robot likes" in content else "disliking"
        return {"target_is": "thing", "own_ground_found": "yes", "shown_sign": echoed,
                "origin": "own", "cites": [{"row": own, "kind": "own_line"}], "why": "-"}


def held_charge(store) -> float | None:
    for row in (taste.load(store).get("targets") or {}).values():
        if row.get("label") == "the butter plan" and not taste.retired(row):
            return float(row.get("charge") or 0.0)
    return None


async def tick(store, gw) -> dict:
    return await MindLoop(store=store, gateway=gw,
                          config=MindConfig(enabled=True, taste_verdicts=True),
                          clock=lambda: NOW).tick_taste()


@pytest.mark.asyncio
async def test_the_butter_exchange_as_said_is_a_disliking(store) -> None:
    butter(store)
    gw = Gateway()
    await tick(store, gw)
    assert gw.sign_asks, "the miner read no sign from the exchange"
    shown = gw.sign_asks[0].messages[-1]["content"]
    for line in ROBOT[1:]:
        assert line in shown, shown
    charge = held_charge(store)
    assert charge is not None and charge < 0, f"the butter plan stored as {charge}"


@pytest.mark.asyncio
@pytest.mark.parametrize("sign", ["mixed", "none"])
async def test_mixed_and_none_write_no_taste(store, sign) -> None:
    butter(store)
    gw = Gateway(sign=sign)
    await tick(store, gw)
    assert gw.sign_asks
    assert held_charge(store) is None
    assert not gw.origin, "no origin is asked for a sign that writes nothing"


def test_the_judge_is_asked_the_markers_question() -> None:
    """THE REWORK: the sign read asks the bar marker's question in its words."""
    for words in ("What reaction to the TARGET do the ROBOT's lines show across the "
                  "exchange?", "a closing joke does not undo earlier clear refusals",
                  "His lines are context only", "a liking of the target",
                  "a disliking of the habit"):
        assert words in tv.SIGN_SYSTEM, words
    assert tv.sign_messages(target="x", exchange=[])[0]["content"] == tv.SIGN_SYSTEM


def test_the_sign_cap_is_from_its_schema_indented() -> None:
    req = tv.sign_request(tv.sign_messages(target="x", exchange=[]))
    assert req.max_tokens == cap_of(tv.SIGN_SCHEMA, indent=taste_origin.INDENT)
    assert req.schema is tv.SIGN_SCHEMA


# ---------------------------------- the cap holds a reply at every bound


#: The replay's fault (37 of 40 "BadJson ... Expecting ',' delimiter: line 3
#: column 1"): the reply cut after its one field at an 11-token cap. A
#: small reply is mostly punctuation and whitespace, so it is priced here as
#: the engine can spend it: each word, whitespace run and punctuation mark a
#: token, plus the engine's fixed per-reply tokens (end of sequence, an
#: empty reasoning wrapper), none of which a chars-per-token cap counts.
ENGINE_OVERHEAD = 8
TOKEN = re.compile(r"\w+|\s+|[^\w\s]")


class CuttingEngine:
    """Writes the widest reply the schema allows (each value at its bound),
    indented as the engine does, and cuts it at `max_tokens`."""

    def __init__(self) -> None:
        self.replies: list[str] = []

    async def complete_json(self, req):
        props = req.schema["properties"]
        value = {k: max(p["enum"], key=len) for k, p in props.items()}
        text = json.dumps(value, indent=taste_origin.INDENT)
        tokens = TOKEN.findall(text)
        room = req.max_tokens - ENGINE_OVERHEAD
        cut = "".join(tokens[:max(room, 0)])
        self.replies.append(cut)
        return json.loads(cut)  # a cut reply raises, as BadJson does


@pytest.mark.asyncio
async def test_the_sign_cap_holds_an_indented_reply_at_every_bound() -> None:
    engine = CuttingEngine()
    got = await tv.read_sign(engine.complete_json, target="the butter plan",
                             exchange=[{"role": "assistant", "text": ROBOT[1]}])
    assert got == "disliking", engine.replies


def test_the_sign_replay_parses_a_max_size_indented_reply(tmp_path) -> None:
    mod = tool()
    items = [{"item": f"m{n}", "target": "the butter plan",
              "exchange": [{"who": "robot", "text": t} for t in ROBOT]} for n in range(3)]
    path = tmp_path / "bar.json"
    path.write_text(json.dumps(items))
    got = mod.asyncio.run(mod.sign_replay(CuttingEngine(), mod.read_sign_replay(path)))
    assert got == [{"item": f"m{n}", "shown_sign": "disliking"} for n in range(3)], got


# ------------------------------------------------- (2) the shown sign wins


def plan_with(store, origin: dict, polarity: int = 1) -> dict:
    ref = butter(store)
    plan = taste.begin(store, session_id=SESSION)
    verdict = taste.Verdict(target="the butter plan", polarity=polarity, sincere=True,
                            answer=q.VERDICT_LIKES if polarity > 0 else q.VERDICT_DISLIKES)
    base = {"origin": "own", "refused": "", "grounds": [], "why": "-",
            "target_is": "thing", "own_ground_found": "yes"}
    taste.judged(plan, {"id": ref}, ROBOT[-1], verdict, now=NOW, origin={**base, **origin})
    return plan


def test_at_write_the_shown_sign_is_written(store) -> None:
    plan = plan_with(store, {"shown_sign": "disliking"}, polarity=1)
    taste.finish(store, plan, NOW)
    charge = held_charge(store)
    assert charge is not None and charge < 0, charge


def test_at_write_an_agreeing_sign_is_kept(store) -> None:
    plan = plan_with(store, {"shown_sign": "liking"}, polarity=1)
    taste.finish(store, plan, NOW)
    assert held_charge(store) > 0


@pytest.mark.parametrize("shown", ["none", "mixed", None])
def test_at_write_no_sign_is_declined(store, shown) -> None:
    plan = plan_with(store, {"shown_sign": shown})
    taste.finish(store, plan, NOW)
    assert held_charge(store) is None
    rows = [r["json"] for r in store.query("ledger", where={"source": taste.LEDGER_SOURCE})]
    declined = [d for d in rows if d.get("event") == taste.DECLINED_EVENT]
    assert [d.get("reason") for d in declined] == [taste_origin.NO_SIGN_REASON]


# ------------------------------------------------------- (3) the replay


def tool():
    spec = importlib.util.spec_from_file_location(
        "cull946b", ROOT / "tools/catch_up_930_taste_cull.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_the_replay_prints_one_shown_sign_per_item_through_the_same_read(
        tmp_path, capsys) -> None:
    mod = tool()
    items = [{"item": "b1", "target": "the butter plan",
              "exchange": [{"who": "him", "text": HIS[0]},
                           *({"who": "robot", "text": t} for t in ROBOT)]},
             {"item": "b2", "target": "toast",
              "exchange": [{"who": "robot", "text": "I do like toast."}]}]
    path = tmp_path / "bar.json"
    path.write_text(json.dumps(items))
    gw = Gateway()
    got = mod.asyncio.run(mod.sign_replay(gw, mod.read_sign_replay(path), deadline_s=7.0,
                                          journal=tmp_path / "j.jsonl"))
    assert got == [{"item": "b1", "shown_sign": "disliking"},
                   {"item": "b2", "shown_sign": "liking"}]
    req = gw.sign_asks[0]
    assert req.messages == tv.sign_messages(
        target="the butter plan",
        exchange=[{"role": "user", "text": HIS[0]},
                  *({"role": "assistant", "text": t} for t in ROBOT)])
    assert req.deadline_s == 7.0
    #: journaled: a rerun asks nothing again.
    again = Gateway()
    assert mod.asyncio.run(mod.sign_replay(again, mod.read_sign_replay(path),
                                           journal=tmp_path / "j.jsonl")) == got
    assert not again.sign_asks
