"""BRIEF 693: an addition is heard, and a barged remark is not called spoken.

(a) Since 660 went live (11-29 05:47Z) nine additions were judged on gx10-1
and all nine were refused `conversation_closed` at the SECOND `_may_offer`
check, after the reply's audio: `scene.in_conversation` is the scene's
MOMENTARY state (speaking, a run in flight, an onset;
`scene.conversation_block`), which is idle at the first tick after the audio
ends. His "Trying to make you more proactively conversational." (run
r218572883653): the reply's audio ended at 18:51:30.5Z, the refusal row came
at 18:51:32.7Z. The offer is now decided on the EXCHANGE's own state
(`afterthought.exchange_closed`): answered under `ENDED_QUIET_S` ago, no
denial (654/688's `cooling.declined`), no "not now", nothing said by him
since. The replay is `bench/693/closed.jsonl` (the nine, and the one refused
the same way at the FIRST check, 05:58:20Z).

(b) 690 named turn 46001's act (18:51:16Z) `spoken` at its run's FINAL; its
`speech_outcome` went `silent` at the terminal (18:51:20.515) and `cancelled`
on his barge (18:51:21.218), with only "Changing the subject." heard (640 ms,
one clause of 21 characters). `l4.words` now follows the audio: `spoken` only
at `audio.end`; barged before it, `barged`, with what was heard, not charged
as said and the item not marked raised.

No sleep beyond the rig's own few tenths, no model, temp-file stores only.
"""

from __future__ import annotations

import asyncio
import datetime as _dt
import json
import pathlib
from typing import Any

import pytest
from brain.mind_loop import speech_outcome
from brain.social import l4
from brain.social import perform as perform_mod
from brain.social import rows as social_rows
from brain.store import Store
from brain.turn import afterthought as at_mod

from mind import agenda
from tests.rules import test_315_intentions_written_where_read as t315
from tests.rules.test_646_after_a_reply_it_may_add_one_thing import Hold, Wall
from tests.rules.test_690_a_remark_it_decided_to_make_is_heard import _Engine

SESSION = "reachy"
REPO = pathlib.Path(__file__).resolve().parents[2]
CLOSED = REPO / "bench" / "693" / "closed.jsonl"

HEARD_1851 = "Trying to make you more proactively conversational."
SAID_1851 = ("That tracks. [EMOTION:thinking] Which is mildly awkward, since the test is "
             "me answering you and I'm the one who'd notice.")


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod-693.db") as handle:
        yield handle


def closed_rows() -> list[dict[str, Any]]:
    return [json.loads(line) for line in CLOSED.read_text().splitlines() if line.strip()]


def epoch(ts: str) -> float:
    return _dt.datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp()


# ====================================================================== (a)


class _Check:
    """The gateway as the check reads it: an addition bearing on his turn."""

    def __init__(self, heard: str, gist: str = "You want me to bring things up myself.") -> None:
        self.heard, self.gist = heard, gist
        self.asked = 0

    async def complete_json(self, req):
        self.asked += 1
        return {"kind": "addition", "gist": self.gist,
                "agenda_item": False, "tool": "", "bears_on": self.heard}


def scene(store: Any, state: str) -> None:
    """The scene row as the writer leaves it: `speaking` while the reply plays,
    `idle` at the first tick after its audio ends (nobody speaking, no run in
    flight, no onset) -- `scene.conversation_block`."""
    speaking = state == social_rows.CONVERSATION_SPEAKING
    store.set("state", social_rows.SCENE_STATE, {"json": {
        "event": social_rows.SCENE_STATE, "people": [],
        "conversation": {"state": state, "ended": False,
                         "runs_in_flight": 0, "speaking": speaking, "onset_busy": False,
                         "since_last_turn_end_s": 9.3, "muted": False}}},
        writer="brain.social.scene")


def idle_scene(store: Any) -> None:
    scene(store, social_rows.CONVERSATION_IDLE)


def rows_of(store: Any) -> list[dict[str, Any]]:
    return [r["json"] for r in store.query("ledger", where={"source": "gateway"}, order="id")
            if isinstance(r["json"], dict) and r["json"].get("event") == at_mod.LEDGER_EVENT]


async def _exchange(store: Any, heard: str, *, onset: bool = False,
                    late_s: float = 0.0, gist: str | None = None) -> tuple[Any, _Check]:
    hold = Hold(speaking=True)
    wall = Wall()
    gateway = _Check(heard) if gist is None else _Check(heard, gist)
    scene(store, social_rows.CONVERSATION_SPEAKING)
    after = at_mod.Afterthought(store, gateway, None, hold=lambda: hold,
                                in_view=lambda _w: True, now=wall, session_id=SESSION)
    assert after.exchange(heard=heard, said=SAID_1851, who="id:Ryan",
                          run_id="r218572883653", session_id=SESSION, final=True)
    waiting = asyncio.ensure_future(hold.waiting.wait())
    await asyncio.wait([waiting, after.task], return_when=asyncio.FIRST_COMPLETED)
    waiting.cancel()
    #: The reply's audio ends; the scene goes idle at its next tick, 2.2 s
    #: before the offer (18:51:30.5Z -> 18:51:32.7Z).
    idle_scene(store)
    wall.t += 2.2 + late_s
    if onset:
        after.on_onset()
    hold.end()
    await after.drain()
    return after, gateway


def test_a_the_1851Z_ADDITION_is_OFFERED_after_the_audio_with_the_scene_idle(store):
    """Red on 7be09e283: `conversation_closed`, as on gx10-1's row 7857452."""
    asyncio.run(_exchange(store, HEARD_1851))
    (row,) = rows_of(store)
    assert row["kind"] == "addition" and row["outcome"] == "offered", row
    (item,) = [r for r in agenda.load(store).get("items") or ()
               if r.get("origin") == at_mod.ORIGIN]
    assert item["why"] == "addition"


def test_a_his_ONSET_after_the_audio_still_stops_it(store):
    """His onset stops the check waiting on the audio (`on_onset`): nothing
    is offered, whatever the scene reads."""
    asyncio.run(_exchange(store, HEARD_1851, onset=True))
    assert rows_of(store)[-1]["outcome"] in ("aborted", "withdrawn")
    assert not [r for r in agenda.load(store).get("items") or ()
                if r.get("origin") == at_mod.ORIGIN]


@pytest.mark.parametrize("heard,outcome", [
    ("Not now, Reachy.", "conversation_closed"),
    ("I don't know what you're talking about.", "declined"),
])
def test_a_a_NOT_NOW_or_a_DENIAL_closes_the_exchange_and_spends_no_check(store, heard, outcome):
    _after, gateway = asyncio.run(_exchange(store, heard))
    assert rows_of(store)[-1]["outcome"] == outcome
    assert gateway.asked == 0, "no check is spent on a closed exchange"


def test_a_the_RULE_clause_by_clause():
    quiet = social_rows.ENDED_QUIET_S
    assert at_mod.exchange_closed(HEARD_1851, answered_s=2.2, onset=False) == ""
    assert at_mod.exchange_closed(HEARD_1851, answered_s=quiet, onset=False) == \
        "conversation_closed"
    assert at_mod.exchange_closed(HEARD_1851, answered_s=0.0, onset=True) == "withdrawn"
    assert at_mod.exchange_closed("Be quiet.", answered_s=0.0, onset=False) == \
        "conversation_closed"
    #: 688's rule is 654's `declined`, one reader.
    assert at_mod.exchange_closed("That's nonsense.", answered_s=0.0, onset=False) == \
        "declined"


def test_a_REPLAY_of_the_ten_refused_on_gx10_1():
    """The nine additions refused at the offer, and the one refused the same
    way at the check (05:58:20Z, `asked` 0): every one is now open."""
    rows = closed_rows()
    assert len(rows) == 10
    additions = [r for r in rows if r["kind"] == "addition"]
    assert len(additions) == 9
    offered = []
    for r in rows:
        answered_s = epoch(r["refused_ts"]) - epoch(r["audio_end_ts"])
        assert 0.0 <= answered_s < social_rows.ENDED_QUIET_S, r
        why = at_mod.exchange_closed(r["heard"], answered_s=answered_s,
                                     onset=r["his_turns_since"] > 0)
        if not why:
            offered.append(r["ledger_id"])
    assert len([r for r in additions if r["ledger_id"] in offered]) == 9
    assert len(offered) == 10


# ====================================================================== (b)


class _Obs:
    """The gateway's observer as the recorder reads it: the run, no progress."""

    def __init__(self, run_id: str) -> None:
        self.run_id = run_id
        self.progress = None


def tts_trace(store: Any, run_id: str) -> None:
    """46001's trace at the barge: one clause out, "Changing the subject."."""
    store.append("ledger", {"source": "gateway", "json": {
        "event": "tts_trace", "run_id": run_id, "session_id": SESSION, "reason": "barge",
        "totals": {"clauses": 1, "chunks": 1, "audio_seconds": 0.64},
        "clauses": [{"index": 0, "chars": 21, "chunks": 1, "bytes": 30720,
                     "audio_seconds": 0.64}]}}, writer="brain.gateway_voice.session")


async def _the_46001_sequence(rec: Any, store: Any, engine: Any, *, end: str,
                              voiced: list) -> None:
    while not engine.turns:
        await asyncio.sleep(0.01)
    rid = f"r690-{len(engine.turns)}"
    while not store.query("turns", where={"run_id": rid, "role": "assistant"}):
        await asyncio.sleep(0.01)
    obs = _Obs(rid)
    #: 18:51:20.515: `silent` at the terminal, before the first PCM.
    rec.note_run_end(obs, "final", run_id=rid)
    await asyncio.sleep(0.3)
    #: 18:51:20.528: the audio starts.
    rec.note_audio(obs, True, "audio.start", run_id=rid)
    await asyncio.sleep(0.3)
    voiced.append(("before_end", str(store.query(
        "turns", where={"run_id": rid, "role": "assistant"})[0].get("speech_outcome"))))
    if hasattr(rec, "note_audio_ms"):
        rec.note_audio_ms(obs, 640 if end != "audio.end" else 2400, run_id=rid)
    if end.startswith("onset"):
        #: His onset mid-line: it only marks that a barge may be coming.
        getattr(l4, "on_onset", lambda: 0)()
        await asyncio.sleep(1.3)
        end = end.split("_then_", 1)[1]
    if end == "barge":
        #: 18:51:21.218: his barge, 640 ms of audio out.
        rec.note_audio(obs, False, "barge", run_id=rid, spoken_ms=640)
        tts_trace(store, rid)
    elif end == "audio.end":
        rec.note_audio(obs, False, "audio.end", run_id=rid, spoken_ms=2400)
    #: "nothing": the audio neither ends nor is cut.


def follow(monkeypatch, store: Any, coro_of, *, end: str) -> tuple[Any, list]:
    rec = speech_outcome.SpeechOutcomeRecorder(store)
    monkeypatch.setattr(speech_outcome, "RECORDER", rec)
    voiced: list = []

    async def run():
        engine = _Engine(store, [("FINAL", "Changing the subject. I meant to mention "
                                           "those slides.")])
        driver = asyncio.ensure_future(_the_46001_sequence(rec, store, engine, end=end,
                                                           voiced=voiced))
        got = await coro_of(engine, voiced)
        await driver
        return got

    return asyncio.run(run()), voiced


def l4_rows(store: Any) -> list[dict[str, Any]]:
    return [r["json"] for r in store.query("ledger", where={"source": social_rows.SOURCE},
                                           order="id")
            if r["json"].get("event") == social_rows.L4]


def _has(fn: Any, name: str) -> bool:
    """A keyword 693 adds; a tree without it is driven without it, so each
    arm is red on what it pins and not on a TypeError."""
    import inspect

    return name in inspect.signature(fn).parameters


def _words(store):
    async def go(engine, voiced):
        extra = ({"voiced": lambda text: voiced.append(("voiced", text))}
                 if _has(l4.words, "voiced") else {})
        return await l4.words(engine, store, enabled=True, rest_factor=1.0, asleep=False,
                              hold=None, tts_ok=lambda: True, session_id=SESSION,
                              who="id:Ryan", why="act", subject="those slides",
                              origin="goal", item_why="send the slides",
                              now=1_791_000_000.0, **extra)
    return go


def test_b_turn_46001_BARGED_is_named_barged_with_what_was_heard(store, monkeypatch):
    """Red on 7be09e283: `spoken` at the FINAL, before a word was heard."""
    out, voiced = follow(monkeypatch, store, _words(store), end="barge")
    row = l4_rows(store)[-1]
    assert out["outcome"] == row["outcome"] == "barged", row
    assert row["reason"] == "barged" and row["charged"] is False, row
    assert (row["heard_ms"], row["heard_clauses"], row["heard_chars"]) == (640, 1, 21), row
    assert set(row) == social_rows.L4_ROW_KEYS
    #: not charged as said: the next call is not weighed by it.
    assert l4.pressure_of(store, social_rows.L4_WORDS, now=1_791_000_001.0) == 0.0
    #: the reply window opened at the FINAL, before the audio's outcome.
    assert voiced[0][0] == "voiced" and voiced[1] == ("before_end", "silent"), voiced


def test_b_a_line_heard_to_its_END_is_spoken_at_audio_end(store, monkeypatch):
    out, _voiced = follow(monkeypatch, store, _words(store), end="audio.end")
    row = l4_rows(store)[-1]
    assert out["outcome"] == row["outcome"] == "spoken" and row["charged"] is True, row
    assert row["heard_ms"] == 2400


def test_b_a_silent_terminal_with_NO_AUDIO_is_not_spoken(store, monkeypatch):
    rec = speech_outcome.SpeechOutcomeRecorder(store)
    monkeypatch.setattr(speech_outcome, "RECORDER", rec)
    monkeypatch.setattr(l4, "NO_AUDIO_GRACE_S", 0.3, raising=False)

    async def run():
        engine = _Engine(store, [("FINAL", "I meant to mention those slides.")])
        task = asyncio.ensure_future(_words(store)(engine, []))
        while not store.query("turns", where={"run_id": "r690-1", "role": "assistant"}):
            await asyncio.sleep(0.01)
        rec.note_run_end(_Obs("r690-1"), "final", run_id="r690-1")
        return await task

    out = asyncio.run(run())
    assert out["outcome"] == "error" and out["reason"] == "no_audio", out


def test_b_a_BARGED_remark_is_NOT_MARKED_RAISED_and_its_act_says_barged(store, monkeypatch):
    from brain.console import social_views

    at = t315.epoch(t315.SAID_ON, hour=14)
    row = t315.seed_intention(store, at=at)

    def go(engine, voiced):
        return perform_mod.perform(
            t315.decision_for(row), store=store, engine=engine, speech_enabled=True,
            rest_factor=0.0, tts_ok=lambda: True, session_id=SESSION, now=at,
            **({"voiced": lambda text: voiced.append(("voiced", text))}
               if _has(perform_mod.perform, "voiced") else {}))

    result, _voiced = follow(monkeypatch, store, go, end="barge")
    act = result["act"]
    assert act["outcome"] == "barged" and act["delivered"] is False, act
    assert result["heard"] is False
    state = agenda.load(store, now=at + 1.0)
    assert not (state.get("raised") or {}), state.get("raised")
    #: the intention is put back, as for any line nobody heard as said (690).
    assert t315.one_row(store)["status"] == "open"
    _standing, sentence = social_views.decision_sentence(social_rows.ACT, act)
    assert "spoke over it" in sentence, sentence


def test_b_the_same_remark_HEARD_TO_ITS_END_is_marked_raised(store, monkeypatch):
    at = t315.epoch(t315.SAID_ON, hour=14)
    row = t315.seed_intention(store, at=at)

    def go(engine, voiced):
        return perform_mod.perform(
            t315.decision_for(row), store=store, engine=engine, speech_enabled=True,
            rest_factor=0.0, tts_ok=lambda: True, session_id=SESSION, now=at)

    result, _ = follow(monkeypatch, store, go, end="audio.end")
    assert result["act"]["outcome"] == "spoken" and result["act"]["delivered"] is True
    assert agenda.load(store, now=at + 1.0).get("raised"), "a heard line is raised"


def test_b_with_NO_RECORDER_for_the_store_the_FINAL_is_named_as_before(store, monkeypatch):
    """Nothing in the process records audio for this store: not followed."""
    monkeypatch.setattr(speech_outcome, "RECORDER", speech_outcome.SpeechOutcomeRecorder())
    out = asyncio.run(_words(store)(_Engine(store, [("FINAL", "I meant to mention "
                                                              "those slides.")]), []))
    assert out["outcome"] == "spoken" and out["row"]["heard_ms"] is None, out


def test_b_heard_of_counts_only_the_clauses_that_went_out():
    trace = {"clauses": [{"chars": 21, "chunks": 1}, {"chars": 90, "chunks": 0}],
             "totals": {"audio_seconds": 0.64}}
    assert l4.heard_of(trace) == {"heard_ms": 640, "heard_clauses": 1, "heard_chars": 21}
    assert l4.heard_of(None, spoken_ms=900, spoken_chars=12) == {
        "heard_ms": 900, "heard_clauses": None, "heard_chars": 12}


def test_b_the_TASK_opens_the_reply_window_at_the_FINAL_and_once(store, monkeypatch):
    """The words job now returns at the audio's end (or the barge); the moment
    task opens the reply window when it is `voiced`, at the FINAL, so a turn of
    his over the line is not judged against CLOSED -- and not again at the end."""
    from tests.rules.test_385_a_window_opens_on_speech import WHO, Acts

    acts = Acts(store, monkeypatch)
    seen: list = []

    async def fake_perform(decision, **kw):
        voiced = kw.get("voiced")
        assert callable(voiced), "the task hands perform no `voiced`"
        voiced("Changing the subject.")
        seen.append(acts.state)
        return {"performed": False, "reason": "barged", "rung": social_rows.RUNG_WORDS,
                "act": {"event": social_rows.ACT, "rung": social_rows.RUNG_WORDS,
                        "delivered": False, "parts": []},
                "words": {"admitted": True, "reason": "barged", "text": ""},
                "outcome": "barged", "heard": False}

    monkeypatch.setattr(perform_mod, "perform", fake_perform)
    asyncio.run(acts.rig.task._perform({"who": WHO, "rung": social_rows.RUNG_WORDS,
                                        "act": True, "why": "act"}))
    assert seen == [social_rows.ADDRESSING_OPENING], seen
    assert acts.windows()["opened"][social_rows.ADDRESSING_BY_REMARK] == 1
    assert sum(acts.windows()["none"].values()) == 0, acts.windows()


# ====================================================================== (c)

#: 07:07Z on 11-29 (run r3a545fb42165, ledger 7825559): his turn, and the
#: check's addition as its row has it (`bears_on` his whole turn; the gist's
#: 49 characters are not stored, so it is rebuilt from that quote).
HEARD_0707 = "I actually asked what do you remember of Ryan?"
GIST_0707 = "You actually asked what I remember of Ryan."


def test_c_the_0707Z_ADDITION_that_RESTATES_HIM_is_dropped_and_counted(store):
    """Red on df35b9886: offered."""
    after, _gateway = asyncio.run(_exchange(store, HEARD_0707, gist=GIST_0707))
    row = rows_of(store)[-1]
    assert row["kind"] == "addition" and row["outcome"] == "restates_him", row
    assert after.counters.get("restates_him") == 1, after.counters
    assert not [r for r in agenda.load(store).get("items") or ()
                if r.get("origin") == at_mod.ORIGIN]


def test_c_the_measure_is_containment_IN_his_words_at_point_eight():
    assert at_mod.restates_him(GIST_0707, HEARD_0707)
    #: the 18:51 addition shares none of his content words: it is offered.
    assert not at_mod.restates_him("You want me to bring things up myself.", HEARD_1851)
    assert at_mod.RESTATES_SHARE == 0.8


# =================================================== (b) the loop does not wait


class _Loop:
    """`MomentTask.run` over one decision: the first tick decides the remark,
    every later tick records what the line's audio was when it ran."""

    def __init__(self, store: Any, monkeypatch, decision: dict[str, Any], engine: Any,
                 at: float):
        from tests.rules.test_385_a_window_opens_on_speech import Acts

        self.acts = Acts(store, monkeypatch)
        monkeypatch.setattr(perform_mod, "perform", _REAL_PERFORM)
        task = self.acts.rig.task
        task._engine = engine
        task._tts_ok = lambda: True
        task._moment._wall = lambda: at
        task.queue = asyncio.Queue()
        self.task, self.store, self.ticks = task, store, []
        self.decision = decision

        async def tick():
            if not self.ticks and not getattr(self, "decided", False):
                self.decided = True
                return {"decisions": [dict(self.decision)]}
            turns = store.query("turns", where={"role": "assistant"}, order="id desc",
                                limit=1)
            self.ticks.append(str((turns[0] if turns else {}).get("speech_outcome")))
            return {"decisions": []}

        task._tick_read_ahead = tick


_REAL_PERFORM = perform_mod.perform


def _remark(store: Any) -> tuple[dict[str, Any], float]:
    from tests.rules.test_385_a_window_opens_on_speech import WHO

    at = t315.epoch(t315.SAID_ON, hour=14)
    row = t315.seed_intention(store, at=at)
    return dict(t315.decision_for(row), who=WHO), at


async def _voiced(rec: Any, store: Any, engine: Any) -> str:
    """The run goes FINAL (`silent` at its terminal) and its audio opens."""
    assert await _until(lambda: bool(engine.turns)), "the remark was never submitted"
    rid = f"r690-{len(engine.turns)}"
    assert await _until(lambda: bool(store.query(
        "turns", where={"run_id": rid, "role": "assistant"})))
    rec.note_run_end(_Obs(rid), "final", run_id=rid)
    await asyncio.sleep(0.2)
    rec.note_audio(_Obs(rid), True, "audio.start", run_id=rid)
    return rid


async def _until(pred, timeout: float = 3.0) -> bool:
    end = asyncio.get_running_loop().time() + timeout
    while not pred():
        if asyncio.get_running_loop().time() >= end:
            return False
        await asyncio.sleep(0.02)
    return True


def _rig(store: Any, monkeypatch) -> tuple[Any, Any, _Loop, float]:
    rec = speech_outcome.SpeechOutcomeRecorder(store)
    monkeypatch.setattr(speech_outcome, "RECORDER", rec)
    engine = _Engine(store, [("FINAL", "I meant to mention those slides.")])
    decision, at = _remark(store)
    return rec, engine, _Loop(store, monkeypatch, decision, engine, at), at


def _act_rows(store: Any) -> list[dict[str, Any]]:
    return [r["json"] for r in store.query("ledger", where={"source": social_rows.SOURCE},
                                           order="id")
            if r["json"].get("event") == social_rows.ACT]


@pytest.mark.parametrize("end", ["audio.end", "barge"])
def test_b_a_TICK_runs_while_the_audio_is_open_and_the_outcome_still_SETTLES(
        store, monkeypatch, end):
    """Red on df35b9886: the loop waited in `perform` for the audio's end."""
    rec, engine, loop, at = _rig(store, monkeypatch)

    async def run():
        runner = asyncio.ensure_future(loop.task.run())
        await loop.task.queue.put(1)
        rid = await _voiced(rec, store, engine)
        await asyncio.sleep(0.1)
        await loop.task.queue.put(2)
        ticked = await _until(lambda: bool(loop.ticks))
        opened = list(loop.ticks)
        if end == "barge":
            rec.note_audio(_Obs(rid), False, "barge", run_id=rid, spoken_ms=640)
            tts_trace(store, rid)
        else:
            rec.note_audio(_Obs(rid), False, "audio.end", run_id=rid, spoken_ms=2400)
        settled = await _until(lambda: bool(_act_rows(store)), timeout=5.0)
        closing = getattr(loop.task, "aclose", None)
        if closing is not None:
            await closing()
        runner.cancel()
        with __import__("contextlib").suppress(asyncio.CancelledError):
            await runner
        return ticked, opened, settled

    ticked, opened, settled = asyncio.run(run())
    assert ticked, "no tick ran while the remark's audio was open"
    assert opened[0] in ("silent", "None"), opened
    assert settled, "the outcome never settled"
    act = _act_rows(store)[-1]
    raised = agenda.load(store, now=at + 1.0).get("raised") or {}
    if end == "barge":
        assert act["outcome"] == "barged" and act["delivered"] is False and not raised
    else:
        assert act["outcome"] == "spoken" and act["delivered"] is True and raised


def _leaks(*keep: Any) -> list[Any]:
    return [t for t in asyncio.all_tasks()
            if t is not asyncio.current_task() and t not in keep and not t.done()]


def test_b_SHUTDOWN_cancels_the_follow_cleanly_with_no_leaked_task(store, monkeypatch):
    rec, engine, loop, at = _rig(store, monkeypatch)

    async def run():
        result_task = asyncio.ensure_future(loop.task._perform(dict(loop.decision)))
        await _voiced(rec, store, engine)
        result = await asyncio.wait_for(result_task, 3.0)
        assert result.get("settling") is True, result
        assert len(loop.task._settling) == 1 and len(l4._FOLLOWS) == 1
        await loop.task.aclose()
        await asyncio.sleep(0)
        return _leaks()

    leaked = asyncio.run(run())
    assert leaked == [], leaked
    assert not loop.task._settling and not l4._FOLLOWS
    assert not (agenda.load(store, now=at + 1.0).get("raised") or {})


def test_b_an_ONSET_mid_line_with_the_audio_run_to_its_END_is_SPOKEN_and_charged(
        store, monkeypatch):
    """Red on 054492457: its one-second onset rule called it barged."""
    out, _voiced = follow(monkeypatch, store, _words(store), end="onset_then_audio.end")
    row = l4_rows(store)[-1]
    assert out["outcome"] == row["outcome"] == "spoken", row
    assert row["charged"] is True and row["heard_ms"] == 2400, row
    assert not l4._FOLLOWS


def test_b_an_ONSET_then_the_CUT_is_BARGED_with_heard_ms(store, monkeypatch):
    """Red on 054492457: settled a second after the onset, before the cut,
    with nothing heard on it."""
    out, _voiced = follow(monkeypatch, store, _words(store), end="onset_then_barge")
    row = l4_rows(store)[-1]
    assert out["outcome"] == row["outcome"] == "barged", row
    assert (row["heard_ms"], row["heard_clauses"], row["heard_chars"]) == (640, 1, 21), row
    assert row["charged"] is False


def test_b_NO_OUTCOME_by_the_audios_EXPECTED_END_is_the_error_charged_as_unheard(
        store, monkeypatch):
    """Red on 054492457: no expected end; it waited out `AUDIO_FOLLOW_S` and
    named it `no_audio`."""
    monkeypatch.setattr(l4, "AUDIO_END_MARGIN_S", 0.3, raising=False)
    monkeypatch.setattr(l4, "AUDIO_FOLLOW_S", 6.0)
    import time as _time

    t0 = _time.monotonic()
    out, _voiced = follow(monkeypatch, store, _words(store), end="nothing")
    #: settled at the expected end (0.64 s of audio) plus the margin, not by
    #: the outer bound.
    assert _time.monotonic() - t0 < 4.0
    row = l4_rows(store)[-1]
    assert out["outcome"] == "error" and row["reason"] == "no_outcome", row
    assert row["charged"] is False
    assert l4.pressure_of(store, social_rows.L4_WORDS, now=1_791_000_001.0) == 0.0
