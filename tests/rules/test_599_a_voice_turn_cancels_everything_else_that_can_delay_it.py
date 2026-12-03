"""BRIEF 599 (decision 216): a voice turn cancels everything else that can delay it.

His words: "a voice turn absolutely should cancel anything that will cause a
delay". 598 built the one mechanism -- the reply hold
(`SpeechHold.reply_coming`, raised by `RunEngine._reply_coming` the moment a
reply is certain and lowered at its last audio), `wait_to_start` on it, and
the `gateway.deferrable` scope whose calls `abort_deferrable` cancels -- and
gave it to the mull and the inner life's look. This file gives the same two
things to every other daytime workload on the brief's list, and adds nothing
of its own: no hold, timer, counter or cap.

For each workload made cancellable, a pair, each seen RED on the tree before
599:

* IN FLIGHT when a reply becomes certain: its call is aborted, it writes,
  stamps and spends nothing, stays due, and runs again after the last audio;
* DUE while a reply is coming: it does not start until the last audio.

"A reply becomes certain" is `RunEngine._reply_coming`'s own two lines
(`_coming`, below): the reply hold rises for the run and the gateway's
deferrable calls are aborted. 598's tests drive that through the engine; the
fake wire here tracks a call on the scope it was made in exactly as
`ModelGateway._register_ambient` does, and its `abort_deferrable` is the
gateway's loop over that registry.
"""

from __future__ import annotations

import asyncio
import threading
from types import SimpleNamespace
from typing import Any

import pytest
from brain.gateway import AmbientAborted, deferrable
from brain.scheduler.hold import SpeechHold
from brain.store import Store
from mind.common import append_ledger, epoch, read_state, write_state

SPIN = 60
RUN = "r-his-reply"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "bench-599.db") as handle:
        yield handle


def seeded_now(store) -> float:
    """The test's instant, derived from a row it seeds (no date literal)."""
    append_ledger(store, "route", {"event": "bench.599.seed"}, writer="test")
    got = store.query("ledger", order="id desc", limit=1)
    ts = epoch(got[0].get("ts"))
    assert ts is not None
    return float(ts)


async def _spin() -> None:
    """Let the loop and its worker threads (a pass's `to_thread` prepare) run."""
    for _ in range(SPIN):
        await asyncio.sleep(0.004)


class _Out:
    """One call out on the wire, as the gateway holds it (`_Ambient`)."""

    def __init__(self, consumer: str, scope: Any) -> None:
        self.consumer = consumer
        self.scope = scope
        self.aborted = False
        self.future: asyncio.Future = asyncio.get_running_loop().create_future()

    def abort(self, _reason: str, *, force: bool = False) -> bool:
        if self.future.done():
            return False
        self.aborted = True
        self.future.cancel()
        return True


class Wire:
    """`complete`, `complete_json` and `embed`, each held out until `answer`.

    A call made inside a deferrable scope is tracked on it, the way
    `ModelGateway._register_ambient` tracks it; `abort_deferrable` aborts
    every tracked call and records the loss on its scope, as the gateway's
    own does; an aborted call raises `AmbientAborted` at its caller."""

    def __init__(self, hold: SpeechHold, reply: Any = None) -> None:
        self.ambient_hold = hold
        self.reply = reply if reply is not None else (lambda _req: {})
        self.out: list[_Out] = []
        self.embeds: list[list[str]] = []

    @property
    def asked(self) -> int:
        return len(self.out)

    async def _call(self, req: Any) -> Any:
        call = _Out(str((req.tags or {}).get("consumer") or ""), deferrable.current())
        self.out.append(call)
        try:
            await call.future
        except asyncio.CancelledError:
            if call.aborted:
                raise AmbientAborted("aborted: a reply is coming", tier=str(req.tier),
                                     priority=int(req.priority)) from None
            raise
        return self.reply(req)

    async def complete_json(self, req: Any) -> Any:
        return await self._call(req)

    async def complete(self, req: Any) -> Any:
        got = await self._call(req)
        return SimpleNamespace(text=str(got.get("text") or "") if isinstance(got, dict)
                               else str(got))

    async def embed(self, texts, **_kw) -> list[list[float]]:
        self.embeds.append(list(texts))
        return [[1.0] + [0.0] * 383 for _ in texts]

    def answer(self) -> None:
        for call in self.out:
            if not call.future.done():
                call.future.set_result(None)

    def abort_deferrable(self, *, reason: str = "") -> list[str]:
        stopped = []
        for call in self.out:
            if call.scope is not None and call.abort(reason):
                stopped.append(call.consumer)
                call.scope.lost.append(call.consumer)
        return stopped


def _coming(hold: SpeechHold, wire: Wire, run_id: str = RUN) -> None:
    """`RunEngine._reply_coming`'s entry: the hold up, deferrable work aborted."""
    assert hold.reply_coming(run_id)
    wire.abort_deferrable(reason=f"reply coming ({run_id})")


def _over(hold: SpeechHold, run_id: str = RUN) -> None:
    """`RunEngine._lower_reply_hold`'s callback: the reply's last audio."""
    assert hold.reply_over(run_id, "last audio")


async def _settle(wire: Wire, task: asyncio.Future, *, asked: int) -> Any:
    """Wait for the `asked`-th call to be out, answer it, return the result."""
    for _ in range(500):
        if wire.asked >= asked:
            break
        await asyncio.sleep(0.004)
    assert wire.asked == asked, (wire.asked, asked)
    wire.answer()
    return await asyncio.wait_for(task, 5.0)


# ====================================================== the reflective faculties


def _loom_jobs(store, hold):
    from .test_mind_loop_reflective import FakeScheduler, _beats, build

    ids = [f"m{i}" for i in _beats(store)]
    wire = Wire(hold, lambda _req: {"realization": "he waits for the kettle",
                                    "beat_ids": ids, "watch_terms": ["kettle"]})
    jobs = build(store, loom=True, gateway=wire)
    jobs._scheduler = FakeScheduler()
    jobs.mind._hold = hold
    return jobs, wire


@pytest.mark.asyncio
async def test_a_reflective_pass_in_flight_is_aborted_unstamped_and_runs_after(store):
    """Loom's Tier B call is out when a reply becomes certain. It is aborted;
    the pass stamps nothing (its pressure is kept), does not end, and asks
    again only after the reply's last audio, when it runs and stamps once.
    Loom stands for the five: reverie, replay, preoccupation and predict make
    their call through the same `ReflectiveJobs._ask`; belief makes none.
    RED before 599: the call ran on beside the reply."""
    from mind import residents

    hold = SpeechHold()
    jobs, wire = _loom_jobs(store, hold)
    task = asyncio.ensure_future(jobs.run_loom())
    await _spin()
    assert wire.asked == 1, "loom's call is not out"
    _coming(hold, wire)
    await _spin()
    assert wire.out[0].future.cancelled(), "the call in flight was left to finish"
    assert not task.done(), "the aborted pass ended instead of running again"
    assert residents.load_reflective(store).get("last_loom_at") is None, \
        "the aborted pass stamped its refractory"
    assert residents.last_attempt(residents.load_reflective(store), "loom") is None, \
        "the aborted pass stamped an attempt"
    assert wire.asked == 1, "the pass asked again while the reply was coming"
    _over(hold)
    await _settle(wire, task, asked=2)
    assert residents.load_reflective(store).get("last_loom_at") is not None


@pytest.mark.asyncio
async def test_a_reflective_pass_due_while_a_reply_is_coming_starts_after_its_last_audio(
        store):
    """A reply is coming (the reply hold up, the audio hold not yet). Loom
    falls due: it does not reach Tier B until the last audio. RED before 599:
    `_ask` asked `held()` only, which is down until the first token."""
    hold = SpeechHold()
    jobs, wire = _loom_jobs(store, hold)
    assert hold.reply_coming(RUN)
    task = asyncio.ensure_future(jobs.run_loom())
    await _spin()
    assert wire.asked == 0, "loom started while a reply was coming"
    _over(hold)
    await _settle(wire, task, asked=1)


# ================================================ goal steps (`run_asked`)


def _asked(jobs, store, now):
    """A goal step through `run_asked`, the harness every asked faculty (the
    day's goal step, a proposal, relief, mind.say) shares."""
    from brain.mind_loop import reflective

    from mind import goals as goals_engine

    applied: list[Any] = []

    def prepare(_store, _now):
        return SimpleNamespace(system="s", user="u", schema={"type": "object"},
                               tier="b", priority=1, timeout_s=20.0, max_tokens=20)

    def apply(_store, _now, reply, _pass):
        applied.append(reply)
        return {"advanced": True}

    run = jobs.run_asked(goals_engine.STEP_NAME, prepare, apply,
                         phase=reflective.GOAL_STEP_PHASE, enabled=True, budget_s=30.0)
    return run, applied


@pytest.mark.asyncio
async def test_a_goal_step_in_flight_is_aborted_still_due_and_runs_after(store):
    """A goal step's Tier B call is out when a reply becomes certain. It is
    aborted, and no ATTEMPT is stamped -- before 599 an aborted step fell to
    the unreachable branch and stamped one, so the mull that reran found the
    step not due for 300 s (598's rerun lost its step) -- and the step runs
    after the last audio. RED before 599."""
    from mind import goals as goals_engine
    from mind import residents

    hold = SpeechHold()
    now = seeded_now(store)
    wire = Wire(hold, lambda _req: {"step": "read the manual"})
    from .test_mind_loop_reflective import FakeScheduler, build

    jobs = build(store, relief=True, gateway=wire, clock=lambda: now)
    jobs._scheduler = FakeScheduler()
    jobs.mind._hold = hold
    run, applied = _asked(jobs, store, now)
    task = asyncio.ensure_future(run)
    await _spin()
    assert wire.asked == 1
    _coming(hold, wire)
    await _spin()
    assert wire.out[0].future.cancelled() and not task.done()
    state = residents.load_reflective(store)
    assert residents.last_attempt(state, goals_engine.STEP_NAME) is None, \
        "an aborted step stamped an attempt, as an unreachable tier"
    assert applied == [] and wire.asked == 1
    _over(hold)
    got = await _settle(wire, task, asked=2)
    assert applied == [{"step": "read the manual"}], (got, applied)


@pytest.mark.asyncio
async def test_a_goal_step_due_while_a_reply_is_coming_starts_after_its_last_audio(store):
    """RED before 599: `run_asked` asked `held()` only."""
    hold = SpeechHold()
    now = seeded_now(store)
    wire = Wire(hold, lambda _req: {"step": "read the manual"})
    from .test_mind_loop_reflective import FakeScheduler, build

    jobs = build(store, relief=True, gateway=wire, clock=lambda: now)
    jobs._scheduler = FakeScheduler()
    jobs.mind._hold = hold
    assert hold.reply_coming(RUN)
    run, applied = _asked(jobs, store, now)
    task = asyncio.ensure_future(run)
    await _spin()
    assert wire.asked == 0, "the step started while a reply was coming"
    _over(hold)
    await _settle(wire, task, asked=1)
    assert applied == [{"step": "read the manual"}]


# ================================================================ mind.intent


def _utterance(store, now: float) -> None:
    from brain.mind_loop import residents

    write_state(store, residents.UTTERANCE_STATE, {"cursor": 1, "items": [
        {"ts": now, "speaker": "Ryan", "text": "I'll water the plants tonight",
         "seen": False}]}, writer="test")


@pytest.mark.asyncio
async def test_an_intent_call_in_flight_is_aborted_and_the_utterance_extracted_after(store):
    """`mind.intent`'s call is out when a reply becomes certain: aborted, the
    utterance not lost, and extracted after the last audio. RED before 599:
    the call was not deferrable (and an abort would have marked it seen)."""
    from brain.mind_loop import residents

    from mind import route as route_engine

    hold = SpeechHold()
    now = seeded_now(store)
    _utterance(store, now)
    wire = Wire(hold, lambda _req: {"intent": "water the plants", "fulfilling": []})
    task = asyncio.ensure_future(residents.extract_intents(store, wire, now))
    await _spin()
    assert wire.asked == 1
    _coming(hold, wire)
    await _spin()
    assert wire.out[0].future.cancelled(), "the intent call was left to finish"
    assert not task.done() and wire.asked == 1
    _over(hold)
    await _settle(wire, task, asked=2)
    assert [i["intent"] for i in read_state(store, route_engine.STATE)["intents"]] == [
        "water the plants"]


@pytest.mark.asyncio
async def test_an_intent_due_while_a_reply_is_coming_starts_after_its_last_audio(store):
    from brain.mind_loop import residents

    hold = SpeechHold()
    now = seeded_now(store)
    _utterance(store, now)
    wire = Wire(hold, lambda _req: {"intent": "water the plants", "fulfilling": []})
    assert hold.reply_coming(RUN)
    task = asyncio.ensure_future(residents.extract_intents(store, wire, now))
    await _spin()
    assert wire.asked == 0, "the intent call started while a reply was coming"
    _over(hold)
    got = await _settle(wire, task, asked=1)
    assert got["intents"] == 1, got


# ============================================================ the subconscious


def _subconscious(store, hold):
    from brain.mind_loop import subconscious

    from .test_457_the_subconscious_notices import Mind, Onset, present, sev, thought

    now = seeded_now(store)
    present(store, now)
    wire = Wire(hold, lambda _req: thought("notice"))
    mind = Mind(store, [now], wire)
    mind._hold = hold
    fac = subconscious.Subconscious(mind, onset=Onset(), speaking=lambda: False,
                                    room_text=lambda _now: "ROOM: Ryan at the desk")
    fac.read_rows(now)
    sev(store)
    return fac, wire


def _thoughts(store) -> list[Any]:
    from .test_457_the_subconscious_notices import rows

    return rows(store)


@pytest.mark.asyncio
async def test_a_subconscious_pass_in_flight_is_aborted_its_events_kept_and_it_runs_after(
        store):
    """The pass's Tier B call is out when a reply becomes certain (a greeting:
    no onset, no speech yet, so the pass's own watch sees nothing). It is
    aborted, writes no thought, its events wait, and the next pass starts only
    after the last audio. RED before 599."""
    hold = SpeechHold()
    fac, wire = _subconscious(store, hold)
    await fac.run()
    await _spin()
    assert wire.asked == 1, "the pass's call is not out"
    _coming(hold, wire)
    await _spin()
    assert wire.out[0].future.cancelled(), "the pass's call was left to finish"
    assert _thoughts(store) == [], "the aborted pass wrote a thought"
    assert wire.asked == 1, "a pass started again while the reply was coming"
    _over(hold)
    await _settle(wire, fac._task, asked=2)
    assert len(_thoughts(store)) == 1


@pytest.mark.asyncio
async def test_a_subconscious_pass_due_while_a_reply_is_coming_starts_after_its_last_audio(
        store):
    """RED before 599: `can_start` asked his onset and the speaking state
    only, both down while a greeting's run is coming."""
    hold = SpeechHold()
    fac, wire = _subconscious(store, hold)
    assert hold.reply_coming(RUN)
    await fac.run()
    await _spin()
    assert wire.asked == 0, "the pass started while a reply was coming"
    _over(hold)
    await _settle(wire, fac._task, asked=1)
    assert len(_thoughts(store)) == 1


# ================================================ the scene pass's look


def _eyes(store, hold):
    from brain.mind_loop import inner_life

    now = seeded_now(store)
    wire = Wire(hold, lambda _req: {"text": "a desk, a lamp"})
    mind = SimpleNamespace(store=store, now=lambda: now, gateway=wire, _hold=hold,
                           config=SimpleNamespace(session_id="bench-599", eyes=True,
                                                  tz="UTC"),
                           asleep=lambda: False)
    faculty = inner_life.InnerLife(mind)

    async def describe():
        from brain.gateway import CompletionRequest

        got = await wire.complete(CompletionRequest(
            tier="a", priority=0, deadline_s=20.0, messages=[{"role": "user",
                                                              "content": "look"}],
            tags={"tool": "camera"}))
        return {"ok": True, "description": got.text}

    faculty._describe = lambda: describe
    trigger = inner_life.Trigger(kind="scene", why="a look", observation="")
    return faculty, wire, trigger, now


def _eyes_state(store):
    from brain.mind_loop import inner_life

    return read_state(store, inner_life.EYES_STATE) or {}


@pytest.mark.asyncio
async def test_the_scene_passs_look_in_flight_is_aborted_and_looks_once_after(store):
    """The tick's own scene pass has its describe out when a reply becomes
    certain: aborted, the looks' state does not move, and it looks again
    after the last audio, moving the state once. RED before 599: the pass's
    look was in no deferrable scope."""
    hold = SpeechHold()
    faculty, wire, trigger, now = _eyes(store, hold)
    task = asyncio.ensure_future(faculty._glance(trigger, now=now))
    await _spin()
    assert wire.asked == 1
    _coming(hold, wire)
    await _spin()
    assert wire.out[0].future.cancelled(), "the look was left to finish"
    assert not task.done() and _eyes_state(store) == {}, "the aborted look moved the state"
    _over(hold)
    block, _row = await _settle(wire, task, asked=2)
    assert block and "a desk" in block
    assert _eyes_state(store).get("looks_today") == 1


@pytest.mark.asyncio
async def test_the_scene_passs_look_due_while_a_reply_is_coming_starts_after(store):
    hold = SpeechHold()
    faculty, wire, trigger, now = _eyes(store, hold)
    assert hold.reply_coming(RUN)
    task = asyncio.ensure_future(faculty._glance(trigger, now=now))
    await _spin()
    assert wire.asked == 0, "the look started while a reply was coming"
    _over(hold)
    await _settle(wire, task, asked=1)


# ===================================================== the briefing's call


def _briefing(store):
    from brain.tools import ToolRegistry

    from .test_409_a_held_briefing_keeps_its_fresh_row import HELD_AT, seed_cache

    seed_cache(store, fetched_at=HELD_AT)
    return ToolRegistry(), HELD_AT


@pytest.mark.asyncio
async def test_the_briefings_summary_in_flight_is_aborted_and_summarised_after(store):
    """`briefing_summarize`'s Tier A call is out when a reply becomes certain:
    aborted, the summary row untouched, and the call asked again after the
    last audio, which writes the summary. RED before 599."""
    from brain.integrations import briefing as briefing_module

    from .test_409_a_held_briefing_keeps_its_fresh_row import SUMMARY_TEXT

    hold = SpeechHold()
    registry, at = _briefing(store)
    wire = Wire(hold, lambda _req: {"text": SUMMARY_TEXT})
    task = asyncio.ensure_future(briefing_module.summarize_handler(
        store=store, gateway=wire, clock=lambda: at, registry=registry)())
    await _spin()
    assert wire.asked == 1
    _coming(hold, wire)
    await _spin()
    assert wire.out[0].future.cancelled(), "the summary call was left to finish"
    assert not task.done()
    assert store.get("state", briefing_module.SUMMARY_KEY) is None, \
        "the aborted summary wrote its row"
    _over(hold)
    payload = await _settle(wire, task, asked=2)
    assert payload["stories"], payload


@pytest.mark.asyncio
async def test_the_briefings_summary_due_while_a_reply_is_coming_starts_after(store):
    from brain.integrations import briefing as briefing_module

    from .test_409_a_held_briefing_keeps_its_fresh_row import SUMMARY_TEXT

    hold = SpeechHold()
    registry, at = _briefing(store)
    wire = Wire(hold, lambda _req: {"text": SUMMARY_TEXT})
    assert hold.reply_coming(RUN)
    task = asyncio.ensure_future(briefing_module.summarize_handler(
        store=store, gateway=wire, clock=lambda: at, registry=registry)())
    await _spin()
    assert wire.asked == 0, "the summary started while a reply was coming"
    _over(hold)
    payload = await _settle(wire, task, asked=1)
    assert payload["stories"]


# ============================== the embeds: they do not start; in flight is a CPU thread


@pytest.mark.asyncio
async def test_the_notice_embed_due_while_a_reply_is_coming_starts_after_its_last_audio(
        store):
    """592's scene-vector embed at a notice does not start while a reply is
    coming. One in flight is a few ms of CPU on a worker thread and cannot be
    cancelled (it is not). RED before 599."""
    from brain.mind_loop import notice

    hold = SpeechHold()
    now = seeded_now(store)
    wire = Wire(hold)
    assert hold.reply_coming(RUN)
    task = asyncio.ensure_future(notice.judge(
        store, wire, {"text": "Ryan picks up a green mug", "ledger_id": None},
        now=now, session_id="bench-599"))
    await _spin()
    assert wire.embeds == [], "the notice was embedded while a reply was coming"
    _over(hold)
    await asyncio.wait_for(task, 5.0)
    assert wire.embeds == [["Ryan picks up a green mug"]]


@pytest.mark.asyncio
async def test_a_findings_embed_due_while_a_reply_is_coming_starts_after_its_last_audio(
        store, monkeypatch):
    """A pass's findings are embedded at their write (566): the batch waits
    out a reply coming. RED before 599."""
    from brain.context import findings

    hold = SpeechHold()
    wire = Wire(hold)
    monkeypatch.setattr(findings, "available", lambda _s: True)
    monkeypatch.setattr(findings, "_rows_to_embed", lambda _s, ids: [(i, "a finding")
                                                                      for i in ids])
    monkeypatch.setattr(findings, "_write_vectors", lambda _s, batch, _v: len(batch))
    assert hold.reply_coming(RUN)
    task = asyncio.ensure_future(findings.embed_rows(store, wire, [7]))
    await _spin()
    assert wire.embeds == [], "a finding was embedded while a reply was coming"
    _over(hold)
    assert await asyncio.wait_for(task, 5.0) == 1


# ======================= a web read does not hold the loop (decision 216, the loop)


@pytest.mark.asyncio
async def test_a_web_reads_text_is_extracted_off_the_brains_loop(monkeypatch):
    """A goal's web read decodes and strips up to 2 MB of HTML: that CPU half
    runs on a worker thread, not on the loop his turn shares. RED before 599:
    `extract_text` ran on the loop."""
    import httpx
    from brain.tools import web
    from brain.tools.config import ToolsConfig

    loop_thread = threading.current_thread()
    seen: list[Any] = []
    real = web.extract_text

    def spy(body, content_type):
        seen.append(threading.current_thread())
        return real(body, content_type)

    monkeypatch.setattr(web, "extract_text", spy)

    def handler(_request):
        return httpx.Response(200, headers={"content-type": "text/html"},
                              content=b"<html><body><p>the manual</p></body></html>")

    got = await web.fetch("https://example.test/manual", ToolsConfig(),
                          transport=httpx.MockTransport(handler))
    assert got["ok"] and "the manual" in got["text"], got
    assert seen and seen[0] is not loop_thread, "the text was extracted on the loop"


# ================================== a reply's own work never waits on its own hold


@pytest.mark.asyncio
async def test_a_reply_runs_own_call_never_waits_on_its_own_reply_hold():
    """A tool of his turn that reaches a deferrable workload (a goal step, a
    look) runs `outside()` any scope: it goes at once under its own reply
    hold, and is never aborted by it."""
    from brain.scheduler.hold import ask_deferrable

    hold = SpeechHold()
    wire = Wire(hold, lambda _req: {"ok": True})
    assert hold.reply_coming(RUN)
    with deferrable.outside():
        task = asyncio.ensure_future(ask_deferrable(
            hold, "his look", lambda: wire.complete_json(
                SimpleNamespace(tags={}, tier="b", priority=0))))
    await _spin()
    assert wire.asked == 1, "a reply's own call waited on its own reply hold"
    assert wire.abort_deferrable() == [], "a reply's own call was deferrable"
    wire.answer()
    assert await asyncio.wait_for(task, 5.0) == {"ok": True}


@pytest.fixture(autouse=True)
def _hold_749():
    """BRIEF 749: these rules are the `hold` setting's (voice.tier_b, the way
    back); `share` is the default and has its own rules (test_749)."""
    from brain.gateway_voice import tier_b_yield

    before = tier_b_yield.TIER_B_YIELD.mode
    tier_b_yield.TIER_B_YIELD.mode = tier_b_yield.HOLD
    yield
    tier_b_yield.TIER_B_YIELD.mode = before
