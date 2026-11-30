"""BRIEF 693b: an addition is actually spoken, and costs more after a long reply.

THE READ (gx10-1, read-only, since 693 went live 11-29 22:24:23Z): eight
afterthoughts offered (five additions, three corrections), none spoken.

* The three refused `speaking` at `social.submit` (11-30 00:50:11.531Z,
  04:42:41.096Z, 04:43:00.487Z) were each refused 0.19, 0.04 and 0.10 s
  after HIS first voiced frame (the onset's `first_voiced_wall` on the
  `sev_aborted`/`sev_held` rows), while the reply's own audio had ended 3.4,
  3.9 and 4.4 s before (`speech_outcome_set` `audio.end`). The `speaking`
  door is `SpeechHold.held()`, which is also up for his voice turn (the
  task-57 admission); his onset had withdrawn the offer as well
  (`on_onset`), so a correction lost its exemption too. Not the robot's own
  audio: his turn, named `speaking`.
* The five with no `social.act`: 04:42:11.9Z withdrawn by his onset at
  04:42:12.6Z, before the decider's next occasion (04:42:15.7Z); 22:51:36Z,
  23:29:51Z, 23:42:09Z and 23:48:25Z refused at the decider under the mic's
  mute damper (10, `muted` or a full `post_unmute`, against an addition's 9
  and a correction's 11), the 22:51 one decided only at 22:53:29Z, and the
  occasion row named only its best candidate, so no row named them.

THE FIX. A follow-up that finds the robot's OWN audio playing at the submit
waits for its end (`submit`'s `wait_s`, up to the offer's shelf) and is then
submitted at once, the moment task ticking on meanwhile (`waiting`); shut by
HIS turn it is refused `his_turn`, never waited. A correction keeps 660's
exemption from the robot's own audio. Every offer leaves a row with its
reason: the decider's verdict at each occasion (`social.afterthought`) and
its end (`afterthought.settled`). An ADDITION's floor rises with the seconds
the reply spoke (`afterthought.reply_cost`), on the decision row and the chat
log's afterthought line.

No sleep beyond a few hundredths, no model, temp-file stores only.
"""

from __future__ import annotations

import asyncio
from math import comb
from typing import Any

import pytest
from brain.console import asides
from brain.scheduler.hold import HOLDER_HIS_TURN, HOLDER_SPEAKING
from brain.social import rows
from brain.social import submit as submit_mod
from brain.store import Store
from brain.turn import afterthought as at_mod

from mind import agenda
from tests.rules import test_social_initiate as si
from tests.rules.test_646_after_a_reply_it_may_add_one_thing import Hold, Wall

SESSION = "reachy"
ORIGIN = "afterthought"
MUTE = ("state", "mute")
#: The live reply seconds per turn since 693 (the brief's figures).
MEDIAN_S, P90_S = 11.6, 21.2


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod-693b.db") as handle:
        yield handle


@pytest.fixture(autouse=True)
def _clean():
    tables = [getattr(at_mod, name, {}) for name in ("_KINDS", "_REPLY", "_SPOKEN", "_BEARS")]
    for table in tables:
        table.clear()
    yield
    for table in tables:
        table.clear()


class FloorHold:
    """The speech hold as `submit` reads it: held, by whom, and a release."""

    def __init__(self, holder: str) -> None:
        self._holder = holder
        self.shut = True
        self._waiters: list[Any] = []

    def held(self) -> bool:
        return self.shut

    def holder(self) -> str:
        return self._holder if self.shut else ""

    def on_release(self, callback: Any) -> bool:
        if not self.shut:
            return False
        self._waiters.append(callback)
        return True

    def release(self) -> None:
        self.shut = False
        waiters, self._waiters = self._waiters, []
        for callback in waiters:
            callback("audio.end")


class Engine:
    def __init__(self) -> None:
        self.turns: list[Any] = []

    async def submit(self, turn: Any):
        self.turns.append(turn)
        return f"r-follow-{len(self.turns)}", "run_now"


def submits(store: Any) -> list[dict[str, Any]]:
    return [r["json"] for r in store.query("ledger", where={"source": rows.SOURCE}, order="id")
            if r["json"].get("event") == rows.SUBMIT]


def gateway_rows(store: Any, event: str) -> list[dict[str, Any]]:
    return [r["json"] for r in store.query("ledger", where={"source": "gateway"}, order="id")
            if isinstance(r["json"], dict) and r["json"].get("event") == event]


# =========================================================== (1) the speaking shape


async def _submit(store: Any, hold: Any, *, correction: bool = False,
                  stands: Any = lambda: True) -> tuple[dict, Engine, list[str]]:
    engine = Engine()
    said: list[str] = []
    kw = dict(wait_s=60.0, waiting=lambda: said.append("waiting"), stands=stands)
    task = asyncio.ensure_future(submit_mod.submit(
        engine, store, enabled=True, rest_factor=1.0, hold=hold, tts_ok=lambda: True,
        session_id=SESSION, agenda_id="afterthought:-:x", why="addition",
        directive=submit_mod.AFTERTHOUGHT_DIRECTIVE, correction=correction, **kw))
    for _ in range(20):
        await asyncio.sleep(0.005)
        if task.done() or said:
            break
    return task, engine, said  # type: ignore[return-value]


@pytest.mark.asyncio
async def test_a_follow_up_at_the_robots_own_audio_WAITS_for_its_end_and_is_submitted(store):
    """Red on e9f79e1c6: refused `speaking` (submit took no wait)."""
    hold = FloorHold(HOLDER_SPEAKING)
    task, engine, said = await _submit(store, hold)
    assert said == ["waiting"] and not task.done(), "it waits while the reply plays"
    assert engine.turns == []
    hold.release()
    out = await asyncio.wait_for(task, 2.0)
    assert out["delivered"] is True and out["reason"] == "", out
    assert len(engine.turns) == 1
    (row,) = submits(store)
    assert row["delivered"] is True and row["waited_s"] >= 0.0, row


@pytest.mark.asyncio
async def test_the_live_shape_his_onset_is_refused_his_turn_and_never_waited(store):
    """11-30 04:42:41.096Z: the door was his turn's (`HOLDER_HIS_TURN`), not
    the robot's audio. Red on e9f79e1c6: named `speaking`."""
    hold = FloorHold(HOLDER_HIS_TURN)
    task, engine, said = await _submit(store, hold)
    out = await asyncio.wait_for(task, 2.0)
    assert out["delivered"] is False and out["reason"] == "his_turn", out
    assert said == [] and engine.turns == []
    assert submits(store)[-1]["shut"] == ["his_turn"]


@pytest.mark.asyncio
async def test_a_follow_up_withdrawn_while_it_waited_is_refused_withdrawn(store):
    hold = FloorHold(HOLDER_SPEAKING)
    task, engine, said = await _submit(store, hold, stands=lambda: False)
    hold.release()
    out = await asyncio.wait_for(task, 2.0)
    assert out["reason"] == "withdrawn" and engine.turns == [], out


def test_a_correction_keeps_660s_exemption_from_the_robots_own_audio(store):
    got = submit_mod.pre_checks(store, enabled=True, engine=object(),
                                hold=FloorHold(HOLDER_SPEAKING), tts_ok=lambda: True,
                                session_id=SESSION, correction=True)
    assert got["open"], got
    over_him = submit_mod.pre_checks(store, enabled=True, engine=object(),
                                     hold=FloorHold(HOLDER_HIS_TURN), tts_ok=lambda: True,
                                     session_id=SESSION, correction=True)
    assert over_him["refusal"] == "his_turn", over_him


@pytest.mark.asyncio
async def test_l4_hands_an_addition_the_wait_and_a_correction_none(store, monkeypatch):
    """The words job: an afterthought that is not a correction waits at the
    door for the offer's shelf, its offer read as standing; a correction and
    an ordinary remark get no wait."""
    from brain.social import l4

    seen: list[dict] = []

    async def spy(*args, **kw):
        seen.append(kw)
        return {"delivered": False, "reason": "speaking"}

    monkeypatch.setattr(submit_mod, "submit", spy)
    at_mod._KINDS["afterthought:-:add"] = at_mod.ADDITION
    at_mod._KINDS["afterthought:-:cor"] = at_mod.CORRECTION
    for agenda_id, origin in (("afterthought:-:add", ORIGIN), ("afterthought:-:cor", ORIGIN),
                              ("notice:-:mug", "notice")):
        await l4.words(object(), store, enabled=True, rest_factor=1.0,
                       hold=FloorHold(HOLDER_SPEAKING), tts_ok=lambda: True,
                       session_id=SESSION, agenda_id=agenda_id, why="x", subject="x",
                       origin=origin, waiting=lambda: None)
    add, cor, notice = seen
    assert add["wait_s"] == at_mod.shelf_life_s() == 60.0
    assert add["stands"]() is True and callable(add["waiting"])
    assert "wait_s" not in cor and cor["correction"] is True
    assert "wait_s" not in notice


# =========================================================== (1) every offer has a row


async def _offered(store: Any, *, spoken_s: float | None = 9.0,
                   kind: str = "addition") -> at_mod.Afterthought:
    hold = Hold(speaking=False)
    wall = Wall()

    class Check:
        async def complete_json(self, req):
            return {"kind": kind, "gist": "Elm Street's shop opens at nine on Sundays.",
                    "agenda_item": False, "tool": "", "bears_on": "the shop on Elm"}

    after = at_mod.Afterthought(store, Check(), None, hold=lambda: hold,
                                in_view=lambda _w: True, now=wall, session_id=SESSION,
                                spoken_s=lambda _run: spoken_s)
    assert after.exchange(heard="Is the shop on Elm open Sundays?",
                          said="It is, I think.", who="id:Ryan", run_id="r-reply",
                          session_id=SESSION, final=True)
    await after.drain()
    return after


@pytest.mark.asyncio
async def test_the_0442_11_shape_withdrawn_by_his_onset_leaves_a_row(store):
    """Offered 04:42:11.934Z, his onset 04:42:12.642Z, no decider occasion
    between: no row said what became of it. Red on e9f79e1c6."""
    after = await _offered(store)
    (check,) = gateway_rows(store, at_mod.LEDGER_EVENT)
    assert check["outcome"] == "offered", check
    after.on_onset()
    await after.drain()
    (row,) = gateway_rows(store, at_mod.SETTLED_EVENT)
    assert row["outcome"] == "withdrawn" and row["reason"] == "his_onset", row
    assert row["agenda_id"] == check["agenda_id"] and row["kind"] == "addition"


def _decide(store: Any, *, why: str, reply_s: float | None, muted: bool = False):
    now = [1000.0]
    _m, _g, task = si.build(store, now=now, answerer=si._Answerer())
    item = agenda.Item(subject=f"the {why}", origin=ORIGIN,
                       value_asked=at_mod.VALUE_BY_KIND[why], why=why, event_id="r-reply",
                       event_text="Elm Street's shop opens at nine on Sundays.",
                       topic_key=at_mod.topic_key())
    agenda.offer(store, item, now=si.BASE_WALL)
    at_mod._KINDS[item.ident()] = why
    at_mod._REPLY[item.ident()] = (reply_s, at_mod.reply_cost(why, reply_s))
    if muted:
        store.set(*MUTE, {"json": True}, writer="brain.body.mute")
    si.scene_row(store, speaking=False)
    si.an_opening(store, kind=rows.OPENING_NOTICED)
    out = task.tick() or {}
    found = [r["json"] for r in store.query("ledger", where={"source": rows.SOURCE},
                                            order="id")
             if r["json"].get("event") == rows.AFTERTHOUGHT_DECISION]
    return out.get("decisions") or [], found, item.ident()


def test_the_2329_shape_refused_under_the_mute_leaves_a_row_with_its_reason(store):
    """23:29:52Z: an addition (9) under the mute damper (10) was refused
    `no_drive` and only the occasion's best candidate was named. Red on
    e9f79e1c6: no `social.afterthought` row."""
    decided, found, ident = _decide(store, why="addition", reply_s=MEDIAN_S, muted=True)
    assert not [d for d in decided if d.get("agenda_id") == ident]
    (row,) = found
    assert row["agenda_id"] == ident and row["act"] is False
    assert row["why"] == "no_drive" and row["damper_why"] == "muted", row


# =========================================================== (2) the cost slope


def _beta44_above(x: float) -> float:
    return 1.0 - sum(comb(7, j) * x ** j * (1 - x) ** (7 - j) for j in range(4, 8))


def test_the_cost_slope_median_as_today_p90_rare():
    value = at_mod.VALUE_BY_KIND[at_mod.ADDITION]
    rung = 5.0

    def p_act(seconds: float) -> float:
        floor = rung + at_mod.reply_cost(at_mod.ADDITION, seconds)
        return _beta44_above(floor / (value + floor))

    today = _beta44_above(rung / (value + rung))
    assert at_mod.reply_cost(at_mod.ADDITION, MEDIAN_S) == 0.0
    assert at_mod.reply_cost(at_mod.ADDITION, 5.0) == 0.0
    assert p_act(MEDIAN_S) == pytest.approx(today)
    assert p_act(P90_S) <= 0.06, p_act(P90_S)
    assert p_act(15.0) < p_act(13.0) < p_act(MEDIAN_S)
    assert at_mod.reply_cost(at_mod.ADDITION, P90_S) == pytest.approx(2.7 * 9.6)
    assert at_mod.reply_cost(at_mod.ADDITION, None) == 0.0


@pytest.mark.parametrize("why", ["correction", "undone_act"])
def test_a_correction_is_exempt_from_the_reply_cost(why):
    assert at_mod.reply_cost(why, 40.0) == 0.0


def test_at_the_median_the_addition_acts_as_today(store):
    decided, found, ident = _decide(store, why="addition", reply_s=MEDIAN_S)
    assert [d for d in decided if d.get("agenda_id") == ident], decided
    (row,) = found
    assert row["act"] is True and row["reply_cost"] == 0.0 and row["floor"] == 5.0, row


def test_at_the_p90_the_decider_refuses_it_on_the_reply_term(store):
    """Red on e9f79e1c6: the floor was rung 4's 5.0 whatever the reply's length."""
    decided, found, ident = _decide(store, why="addition", reply_s=P90_S)
    assert not [d for d in decided if d.get("agenda_id") == ident], decided
    (row,) = found
    assert row["act"] is False and row["held_by"] == "reply", row
    assert row["reply_s"] == P90_S and row["reply_cost"] == pytest.approx(25.92)
    assert row["floor"] == pytest.approx(5.0 + 25.92)


def test_a_correction_after_the_p90_reply_still_acts(store):
    decided, found, ident = _decide(store, why="correction", reply_s=P90_S)
    assert [d for d in decided if d.get("agenda_id") == ident], decided
    assert found[0]["reply_cost"] == 0.0


@pytest.mark.asyncio
async def test_the_check_row_and_the_offer_carry_the_reply_seconds(store):
    await _offered(store, spoken_s=P90_S)
    (check,) = gateway_rows(store, at_mod.LEDGER_EVENT)
    assert check["reply_s"] == P90_S and check["reply_cost"] == pytest.approx(25.92), check
    assert at_mod.reply_cost_of(check["agenda_id"]) == (P90_S, pytest.approx(25.92))


def test_the_chat_logs_afterthought_line_shows_the_cost():
    """691's line. Red on e9f79e1c6: no cost on it."""
    check = {"kind": "addition", "bears_on": "the shop on Elm", "outcome": "offered",
             "reply_s": 21.2, "reply_cost": 25.92}
    line = asides.afterthought_line(check, "offered, not said yet")
    assert line.endswith("after a 21.2 s reply its bar is +25.9"), line
    assert "bar" not in (asides.afterthought_line(
        {"kind": "correction", "outcome": "offered"}, "said") or "")


@pytest.mark.asyncio
async def test_the_moment_loop_does_not_wait_with_a_follow_up_waiting_for_the_audio(
        store, monkeypatch):
    """`MomentTask._perform` returns when the words job starts its wait
    (`waiting`), the perform settling on its own task, and opens no reply
    window until the line is voiced."""
    from brain.social import perform as perform_mod

    released = asyncio.Event()

    async def perform(decision, **kw):
        kw["waiting"]()
        await released.wait()
        kw["voiced"]("Oh, and it opens at nine.")
        return {"performed": True, "reason": "", "rung": 4}

    monkeypatch.setattr(perform_mod, "perform", perform)
    _m, _g, task = si.build(store, now=[1000.0], answerer=si._Answerer())
    spoke: list = []
    monkeypatch.setattr(task, "_note_spoke", lambda d, r: spoke.append(r))
    out = await asyncio.wait_for(task._perform({"act": False, "rung": 4}), 2.0)
    assert out.get("settling") is True and spoke == [], out
    released.set()
    for pending in list(getattr(task, "_settling", ())):
        await asyncio.wait_for(pending, 2.0)
    assert spoke and spoke[0]["words"]["text"].startswith("Oh, and"), spoke
