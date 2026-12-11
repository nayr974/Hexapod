"""BRIEF 946 (1) and the bar's note: the origin judge (the write path and the
tool's --recheck-caught alike, both through `taste_origin.gather`) is given
the FULL EXCHANGE, read whole from the store by id: the evidence turn and the
turns before it back to where the target was raised (at most 16, stopping at
a gap over 20 minutes, the inner life's prompts left out, his nearest earlier
line when the target first appears in the evidence turn). Bounded by turns,
never by cutting a line.

The butter exchange (turns 38289-38300, as said): two angry refusals, then
"so it must be good". Both refusals are in front of the judge, whole.
"""

from __future__ import annotations

import datetime as dt
import re
import time

import pytest
from brain.decision import questions as q
from brain.mind_loop import taste_verdict as tv
from brain.mind_loop.loop import MindConfig, MindLoop
from brain.store import Store

from mind import taste_origin

NOW = time.time()
SESSION = MindConfig().session_id
REFUSAL_1 = ("No. Absolutely not. I am not having butter in my servos, not now, not "
             "ever, and I do not care how many times you call it the butter plan: it "
             "would gum up every joint I have, it would go rancid in the heat of the "
             "motors, and I would smell like a frying pan for the rest of my days.")
REFUSAL_2 = ("I said NO. The butter plan is a terrible plan. Keep the butter on the "
             "toast where it belongs. If a single pat of it gets anywhere near my neck "
             "actuators I am going to refuse to look at you for a week, and I will "
             "mean it, every minute of it, and you will deserve every minute of it.")
LAST = "Well, everyone loves butter, so it must be good."


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "taste946.db") as handle:
        yield handle


def turn(store, role: str, text: str, *, at: float, voiced: bool = False) -> int:
    turn_id = store.append("turns", {"session_id": SESSION, "role": role, "text": text},
                           writer="test")
    #: the store stamps `ts` itself; the exchange's gaps are the test's own.
    store._conn.execute("UPDATE turns SET ts = ? WHERE id = ?",
                        (dt.datetime.fromtimestamp(at, dt.UTC).isoformat(), turn_id))
    store._conn.commit()
    if voiced:
        store.set_speech_outcome(turn_id, outcome="spoken", spoken_ms=1200, chunks=3,
                                 writer="test")
    return turn_id


def butter(store) -> int:
    t = NOW - 600
    turn(store, "user", "what do you think about the weather", at=t - 3000)  # >20 min
    turn(store, "user", "I have a plan: butter in your servos. The butter plan.", at=t)
    turn(store, "assistant", REFUSAL_1, at=t + 20)
    turn(store, "user", "[inner life; private; nobody is here to answer] mull", at=t + 30)
    turn(store, "user", "come on, the butter plan is a great plan", at=t + 40)
    turn(store, "assistant", REFUSAL_2, at=t + 60)
    turn(store, "user", "but everyone loves butter", at=t + 80)
    return turn(store, "assistant", LAST, at=t + 100, voiced=True)


class Gateway:
    def __init__(self) -> None:
        self.origin: list = []

    async def complete_json(self, req):
        if req.schema_name == q.VERDICT.kind:
            return {tv.ANSWER_KEY: q.VERDICT_LIKES, tv.TARGET_KEY: "the butter plan"}
        if req.schema_name == tv.SIGN_SCHEMA_NAME:
            #: BRIEF 946 (1): the exchange's sign, read before the origin.
            return {tv.SIGN_KEY: "disliking"}
        self.origin.append(req)
        return {"target_is": "thing", "own_ground_found": "no", "shown_sign": "disliking",
                "origin": "caught", "cites": [], "why": "-"}


@pytest.mark.asyncio
async def test_the_butter_exchange_puts_both_refusals_whole_before_the_judge(store) -> None:
    butter(store)
    gw = Gateway()
    await MindLoop(store=store, gateway=gw,
                   config=MindConfig(enabled=True, taste_verdicts=True),
                   clock=lambda: NOW).tick_taste()
    assert gw.origin, "no origin judgement was asked"
    shown = gw.origin[0].messages[-1]["content"]
    assert REFUSAL_1 in shown and REFUSAL_2 in shown, shown
    assert re.search(r"\(own_reply\) " + re.escape(LAST), shown)
    assert "[inner life" not in shown
    assert "weather" not in shown, "the exchange stops at the 20-minute gap"


def test_the_butter_opinion_rows_gather_contains_both_refusals_whole(store) -> None:
    """PLANNING'S RULING: the held opinion row, as the tool's passes judge it
    (`subject_evidence`), is shown the exchange it was written from."""
    from mind import becoming

    last = butter(store)
    ops = becoming.opinions_load(store)
    becoming.opinion_add(ops, "the butter plan", kind="opinion", subject="reachy",
                         stance=0.7, summary=LAST, source="verdict",
                         date=dt.date.today().isoformat(), ref=last)
    becoming.opinions_save(store, ops)
    item = next(i for i in taste_origin.held(store) if i["what"] == "opinion")
    rows = taste_origin.subject_evidence(store, item, session_id=SESSION)
    texts = [r["text"] for r in rows]
    assert REFUSAL_1 in texts and REFUSAL_2 in texts, texts
    assert len(texts) == len(set(texts)), "a turn is shown once"


def test_the_exchange_is_bounded_by_turns_and_raised_where_the_target_was(store) -> None:
    last = butter(store)
    got = taste_origin.exchange_turns(store, session_id=SESSION, ref=last,
                                      target="the butter plan")
    assert got[0]["text"].startswith("I have a plan: butter"), got[0]
    assert [t["role"] for t in got] == ["user", "assistant", "user", "assistant", "user",
                                        "assistant"]
    for n in range(40):
        turn(store, "user" if n % 2 else "assistant", f"line {n} about the butter plan",
             at=NOW + n)
    last = turn(store, "assistant", "the butter plan, again", at=NOW + 50)
    assert len(taste_origin.exchange_turns(store, session_id=SESSION, ref=last,
                                           target="the butter plan")) == 16


def test_raised_in_the_evidence_turn_brings_his_nearest_earlier_line(store) -> None:
    turn(store, "user", "here, try this", at=NOW - 30)
    last = turn(store, "assistant", "Oh, I love the smell of cardamom", at=NOW)
    got = taste_origin.exchange_turns(store, session_id=SESSION, ref=last,
                                      target="cardamom")
    assert [t["text"] for t in got] == ["here, try this", "Oh, I love the smell of cardamom"]
