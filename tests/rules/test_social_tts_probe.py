"""TASK 143 ITEM 1: the TTS probe the app never wired, and the spacing it needs.

**THE FAULT, AND WHY THIS FILE EXISTS RATHER THAN ONE MORE ASSERTION IN
`test_social_l4.py`.** `social/submit.py`'s `_tts_ok` is fail-closed and its
comment says who closes it -- "NO PROBE IS NOT A PASS. The app wires the real
one" -- and `app.py` wired `tts_ok=None`. Measured consequence in the live store
on 2026-10-05T16:0xZ:

    SELECT json_extract(json,'$.job'), json_extract(json,'$.admitted'),
           json_extract(json,'$.reason'), count(*), min(ts), max(ts)
      FROM ledger
     WHERE source='social' AND json_extract(json,'$.event')='social.l4'
     GROUP BY 1,2,3;
    -> words | 0 | tts_down | 799 | 2026-10-04T21:51:19.410Z
                                  | 2026-10-05T16:05:55.162Z

799 attempts, EVERY rung-4 remark the robot has ever decided to make, and no
admitted words row at all -- while TTS answered throughout (`/health` 200, the
bare endpoint 401, and the quiet gate's clause 4 OPEN).

**NOTHING CAUGHT IT FOR 18 HOURS BECAUSE EVERY TEST SUPPLIED ITS OWN PROBE.**
`test_social_l4.py`'s `words_kwargs` passes `tts_ok=lambda: True`;
`test_social_perform.py` and `test_social_initiate.py` build their own
`MomentTask`. The only statement that got it wrong was the one no test drove,
and `test_social_initiate.py`'s wiring block says so in its own words ("ASSERTED
ON THE SOURCE, and that is the WEAKER check"). So the first test below drives
**`Brain._bind_social_speech` on a real `Brain`** -- the production bind, now a
seam for exactly this reason -- and it is red the moment any of the four
arguments goes back to `None`.

NO SOCKET IS OPENED. `tests/conftest.py`'s task 97 D.3 guard forbids it, and the
probe is driven by replacing `urllib.request.urlopen` with doubles that raise
what the real one raises.
"""

from __future__ import annotations

import asyncio
import pathlib
import urllib.error
import urllib.request

import pytest
from brain.gateway_voice import answering
from brain.social import l4
from brain.social import moment as moment_mod
from brain.social import rows as social_rows
from brain.social import submit as submit_mod
from brain.store import Store

SESSION = "reachy"
TTS = "http://127.0.0.1:1/"


@pytest.fixture()
def store(tmp_path):
    return Store.open(tmp_path / "hexapod.db")


def run(coro):
    return asyncio.run(coro)


# --------------------------------------------------------- the urlopen doubles
#
# One per answer the real `urlopen` can give, raising what it raises, so the two
# implementations below are driven over the SAME outcomes rather than over two
# authors' ideas of them.


def _status(code: int):
    class _Response:
        status = code

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    def _open(request, timeout=None):
        if code >= 400:
            raise urllib.error.HTTPError(
                request.full_url, code, "no", {}, None)  # type: ignore[arg-type]
        return _Response()

    return _open


def _refused(request, timeout=None):
    raise urllib.error.URLError(ConnectionRefusedError(111, "Connection refused"))


def _timeout(request, timeout=None):
    raise TimeoutError()


#: (name, urlopen double, ANSWERING?) -- the table both implementations are held
#: to. 401 and 404 are ANSWERING and that is the measured part of the definition:
#: both of gx10-2's endpoints read 401 on 2026-09-26 11:57Z with the box healthy,
#: and the bare TTS base reads 401 today while its `/health` reads 200.
OUTCOMES = (
    ("200", _status(200), True),
    ("401", _status(401), True),
    ("404", _status(404), True),
    ("500", _status(500), True),
    ("refused", _refused, False),
    ("timeout", _timeout, False),
)


# ------------------------------------------------- THE PRODUCTION BIND, DRIVEN


def _brain(*, tts_url: str = TTS, **knobs):
    """A real `Brain` from a real `Config`, with the voice config the box has.

    `Config().voice` is `None` in a bare dataclass and `VoiceConfig()` on the box
    (`app.py:2623`, `self.config.voice or VoiceConfig()`), so the fixture supplies
    one: a bare `Config` would exercise the arm production never takes, which is
    the default-that-selects-a-pipeline fault.
    """
    from brain.app import Brain, Config
    from brain.gateway_voice.config import VoiceConfig

    root = pathlib.Path(__file__).resolve().parents[2]
    return Brain(Config(prompts_root=str(root / "prompts"),
                        tier_a_url="http://127.0.0.1:1",
                        voice=VoiceConfig(tts_url=tts_url), **knobs))


def _task(store):
    return moment_mod.MomentTask(store, moment_mod.Moment(store))


def test_THE_PRODUCTION_BIND_WIRES_A_REAL_PROBE(store, monkeypatch):
    """**THE TEST THAT WOULD HAVE CAUGHT IT.** Driven through `app.py`'s own bind.

    Not a hand-made `MomentTask`: the object is bound by the method `_lifespan`
    calls, on a real `Brain` built from a real `Config`, and the probe is then
    ASKED -- so "a probe is wired" and "the wired probe answers" are both
    asserted, which is the difference between this and a `is not None`.
    """
    brain, task = _brain(), _task(store)
    brain._bind_social_speech(task)

    #: THE HEADLINE. `tts_ok=None` here is what shipped, and `submit._tts_ok`
    #: turns a None probe into `tts_down` on every remark for ever.
    assert task._tts_ok is not None, "app.py wired no TTS probe"

    monkeypatch.setattr(urllib.request, "urlopen", _status(401))
    assert task._tts_ok() is True, "the wired probe reads a 401 as not answering"
    monkeypatch.setattr(urllib.request, "urlopen", _refused)
    assert task._tts_ok() is False, "the wired probe reads a refusal as answering"

    #: The other three of the four, because the same statement is where all four
    #: are set and two of them were wrong.
    assert task._engine is brain.engine
    assert task._speech is not None and task._speech() is False
    brain.config.social_speech = True
    assert task._speech() is True, "the knob is captured, not read at use"


def test_THE_BOUND_PROBE_READS_THE_URL_THE_ROBOT_SPEAKS_TO(store, monkeypatch):
    """One address, not two. A probe pointed at a different box than the voice is
    a check that cannot fail for the reason it exists, and the brain already has
    the address: `BRAIN_VOICE_TTS_URL` on `config.voice.tts_url`, which is what
    `Qwen3TtsEngine` is built with. No new knob (RYAN-DECISIONS 41)."""
    brain = _brain(tts_url="http://127.0.0.1:2/the-voice-box")
    task = _task(store)
    brain._bind_social_speech(task)

    asked: list[str] = []

    def _open(request, timeout=None):
        asked.append(request.full_url)
        raise urllib.error.URLError(ConnectionRefusedError())

    monkeypatch.setattr(urllib.request, "urlopen", _open)
    task._tts_ok()
    assert asked == ["http://127.0.0.1:2/the-voice-box"]

    #: AND AN UNCONFIGURED URL IS NOT A PASS, the same direction as a missing
    #: probe: a process that does not know where TTS is has not checked it.
    brain.config.voice.tts_url = ""
    assert task._tts_ok() is False


def test_THE_BOUND_HOLD_IS_RESOLVED_AT_USE_AND_NOT_CAPTURED_AS_NONE(store):
    """The second defect in the same statement (task 143 item 1).

    It read `getattr(getattr(self, "scheduler", None), "speech_hold", None)`, and
    `Brain.__init__` sets `self.scheduler = None` while the lifespan builds the
    scheduler about forty lines BELOW the bind -- so the captured hold was `None`
    on every box and `submit.pre_checks`'s `speaking` door read OPEN for ever,
    under a comment claiming it was bound there precisely because the valve
    existed by then.

    Driven as a SEQUENCE, because that is the shape of the fault: bound before a
    scheduler exists, then asked after one appears. A predicate taken after the
    scheduler was in place would pass on the broken code too.
    """
    brain, task = _brain(), _task(store)
    assert brain.scheduler is None, "the fixture no longer reproduces the bind order"
    brain._bind_social_speech(task)
    assert task._hold is not None, "the hold was captured as None"

    class _Hold:
        def __init__(self) -> None:
            self.shut = False
            self.admission = None

        def held(self) -> bool:
            return self.shut

    class _Scheduler:
        def __init__(self) -> None:
            self.speech_hold = _Hold()

    #: A scheduler appearing AFTER the bind is the production order.
    brain.scheduler = _Scheduler()
    assert task._hold.held() is False
    brain.scheduler.speech_hold.shut = True
    assert task._hold.held() is True, "the hold was resolved once and captured"

    #: FAIL CLOSED on a valve whose `held()` raises, the direction `submit._held`
    #: takes: the thing behind this door is the robot talking over Ryan.
    class _Raising:
        admission = None

        def held(self):
            raise RuntimeError("the valve cannot be read")

    brain.scheduler.speech_hold = _Raising()
    assert task._hold.held() is True

    #: A SCHEDULER THAT RAISES ON LOOKUP falls back to `_admission_hold`, which is
    #: `_speech_hold`'s own documented order and a real valve (its `admission` is
    #: wired to `voice_admission.busy` in `__init__`) -- so this reads the voice
    #: admission rather than failing closed, and that is the designed answer, not
    #: an accident of this proxy.
    class _RaisingScheduler:
        speech_hold = property(
            lambda self: (_ for _ in ()).throw(RuntimeError("x")))

    brain.scheduler = _RaisingScheduler()
    assert task._hold.held() is False
    assert brain._speech_hold() is brain._admission_hold


def test_A_MISSING_PROBE_IS_STILL_NOT_A_PASS(store):
    """`submit.pre_checks` stays fail-closed, which is the half that was RIGHT.

    The fix is the app wiring a probe, never `_tts_ok` becoming permissive: a
    caller that wires none must go on being refused, or the next unwired bind is
    a robot speaking into a voice path nobody checked.
    """
    gate = submit_mod.pre_checks(store, enabled=True, engine=object(),
                                 asleep=False, hold=None, tts_ok=None,
                                 session_id=SESSION)
    assert gate["open"] is False and gate["refusal"] == "tts_down"
    #: And a probe that RAISES is refused too, not treated as silence.
    gate = submit_mod.pre_checks(
        store, enabled=True, engine=object(), asleep=False, hold=None,
        tts_ok=lambda: (_ for _ in ()).throw(RuntimeError("x")),
        session_id=SESSION)
    assert gate["refusal"] == "tts_down"


def test_THE_PROBE_IS_NOT_CALLED_WHEN_A_CHEAPER_DOOR_IS_SHUT(store):
    """One request on the voice box, and only when the remark would otherwise go.

    `pre_checks` already orders the checks for this and says so; the property is
    pinned here because wiring a real probe is what gives it a cost. A per-tick
    probe would be traffic on gx10-2 for every scene change in the house.
    """
    calls = []

    def probe() -> bool:
        calls.append(1)
        return True

    #: ASLEEP, so the remark is refused before the voice box is asked anything.
    #: **DECISION 69 changed this door's input**: it was `rest_factor=0.0`
    #: under a comment reading "the gain clamps at any depth", and the door now
    #: takes the one `asleep` predicate (full sleep) with the factor travelling
    #: for the row -- the any-depth form had never once shut in production.
    gate = submit_mod.pre_checks(store, enabled=True, engine=object(),
                                 asleep=True, hold=None, tts_ok=probe,
                                 session_id=SESSION)
    assert gate["refusal"] == "resting" and calls == []
    #: And the row records it as NOT CALLED rather than as False, which would read
    #: as "TTS is down" in a census.
    assert gate["checks"]["tts_down"] is True

    gate = submit_mod.pre_checks(store, enabled=True, engine=object(),
                                 asleep=False, hold=None, tts_ok=probe,
                                 session_id=SESSION)
    assert gate["open"] is True and calls == [1], "the open path asked once"


# ----------------------------------------- ONE DEFINITION OF "TTS ANSWERING"


def test_THE_GATE_AND_THE_BRAIN_AGREE_ABOUT_WHAT_ANSWERING_MEANS(monkeypatch):
    """The drift lock between `quiet_gate.clause4` and `gateway_voice.answering`.

    **IT COMPARES VERDICTS OVER A TABLE OF OUTCOMES, NOT CONSTANTS.** A test that
    asserted the gate's default URL equalled the brain's would be green while the
    two disagreed about whether a 401 or a timeout is "up", which is the part that
    decides. (And from 2026-10-08 there is no constant left to assert: both sides
    read `BRAIN_VOICE_TTS_URL` and the gate FAILS clause 4 when it cannot, task
    147 Part B.2.) So both are driven over the six answers the real `urlopen` can give
    and the verdicts are asserted equal, answer by answer.

    WHY A TEST AND NOT AN IMPORT: `tools/quiet_gate.py`'s docstring refuses both
    directions with a measured reason ("a half-applied refactor in the live tree
    is un-importable for as long as it takes to finish ... a gate that cannot run
    in that minute is a gate that is missing when it is most needed", and "Nothing
    under `brain/` may become an import of this file"), `tools/` is not a
    workspace member so the brain service cannot import it, and there is no third
    importable home (`base/` and `console/` are not members either). This is the
    arrangement that file already prescribes for every other name it copies:
    "THE TESTS IMPORT THE WRITER; THE TOOL DOES NOT."
    """
    import sys

    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "tools"))
    try:
        import quiet_gate
    finally:
        sys.path.pop(0)

    #: NEITHER SIDE HAS A DEFAULT ADDRESS ANY MORE, which is the point of task
    #: 147 Part B.2: the gate's `DEFAULT_STT`/`DEFAULT_TTS` were the 200G
    #: fabric's literals and are gone, and clause 4 now reads
    #: `BRAIN_VOICE_STT_URL`/`BRAIN_VOICE_TTS_URL` or FAILS. So this test hands
    #: both sides the same fake, RFC 5737 TEST-NET-1 (unroutable, reserved for
    #: documentation), through `resolve_speech_url`'s OPERATOR OVERRIDE arm --
    #: which also means no env file is read here. What is compared is the
    #: VERDICTS, as it always was.
    fake_tts = "http://192.0.2.1:8013"
    fake_stt = "ws://192.0.2.1:18801/v1/realtime"
    for name, opener, is_answering in OUTCOMES:
        monkeypatch.setattr(urllib.request, "urlopen", opener)
        brain_says = answering.tts_answering(fake_tts)
        #: Clause 4's own verdict, through the gate's entry point for TTS: the STT
        #: url is given the same opener, so OPEN/SHUT is TTS's answer here.
        clause = quiet_gate.clause4(
            quiet_gate.resolve_speech_url("STT", fake_stt, "/nonexistent.env"),
            quiet_gate.resolve_speech_url("TTS", fake_tts, "/nonexistent.env"),
            0.1)
        gate_says = clause["tts"]["answered"]
        assert brain_says is is_answering, name
        assert gate_says is is_answering, name
        assert brain_says == gate_says == (clause["verdict"] == quiet_gate.OPEN), name

    #: The PATH is part of the definition and is the bare base, not `/health`:
    #: clause 4 probes the base, and on this box `/health` reads 200 where the
    #: base reads 401. A brain that probed `/health` would be asking a stricter
    #: question than the gate and the two would part on a 404 there.
    asked: list[str] = []

    def _open(request, timeout=None):
        asked.append(request.full_url)
        raise urllib.error.URLError(ConnectionRefusedError())

    monkeypatch.setattr(urllib.request, "urlopen", _open)
    answering.tts_answering(fake_tts)
    quiet_gate.probe(fake_tts, 0.1)
    assert asked == [fake_tts] * 2

    #: And the websocket rewrite travels with the rule, so the shared function is
    #: usable for the STT half too and cannot drift from clause 4 there either.
    assert answering.answering("ws://127.0.0.1:1/v1/realtime", 0.1)["probed"] == (
        quiet_gate.probe("ws://127.0.0.1:1/v1/realtime", 0.1)["probed"])


def test_THE_PROBE_NEVER_RAISES_AND_IS_BOUNDED(monkeypatch):
    """A probe that raised would reach `submit._tts_ok`'s handler and read as
    `tts_down`, which is the right answer by the wrong route; and the budget is
    small because the call is synchronous on the brain's event loop."""
    def _explode(request, timeout=None):
        raise ValueError("not a URLError at all")

    monkeypatch.setattr(urllib.request, "urlopen", _explode)
    reading = answering.answering(TTS, 0.1)
    assert reading["answered"] is False and reading["status"] == "000"

    seen: list[float | None] = []

    def _record(request, timeout=None):
        seen.append(timeout)
        raise urllib.error.URLError(ConnectionRefusedError())

    monkeypatch.setattr(urllib.request, "urlopen", _record)
    answering.tts_answering(TTS)
    assert seen == [answering.TTS_PROBE_TIMEOUT_S]
    assert 0.0 < answering.TTS_PROBE_TIMEOUT_S <= 2.0


# ------------------------------------------- THE BURST, AND THE 600 s SPACING


class _SubmitEngine:
    """The engine's `submit` contract plus the terminal the run leaves behind.

    The same shape as `test_social_l4.py`'s, and for its reason: it writes the
    `runs` and `turns` rows the real engine writes, so `deliver.await_terminal`
    -- which is NOT stubbed -- reads what it would really read.
    """

    def __init__(self, store, said: str = "There's a kestrel on the aerial.") -> None:
        self.store, self.said, self.turns = store, said, []

    async def submit(self, turn):
        from brain.turn.states import Admission

        run_id = f"r{len(self.turns)}"
        self.turns.append(turn)
        for state in ("PENDING", "FINAL"):
            self.store.append("runs", {"run_id": run_id, "session_id": SESSION,
                                       "state": state},
                              writer="brain.turn.engine")
        self.store.append("turns", {"session_id": SESSION, "turn_seq": 2,
                                    "role": "assistant", "text": self.said,
                                    "run_id": run_id},
                          writer="brain.turn.engine")
        return run_id, Admission.RUN_NOW


def _burst(store, engine, *, count: int, apart_s: float, base: float):
    """`count` rung-4 words attempts, through the production entry point."""
    out = []
    for index in range(count):
        out.append(run(l4.words(
            engine, store, enabled=True, rest_factor=1.0, hold=None,
            tts_ok=lambda: True, session_id=SESSION, who=None, why="agenda",
            now=base + index * apart_s)))
    return out


def test_A_BURST_OF_ADMITTED_RUNG4_CANDIDATES_YIELDS_AT_MOST_ONE_REMARK(store):
    """**WHAT RYAN WOULD HAVE HEARD HAD THE PROBE BEEN WIRED YESTERDAY.**

    The gate admitted SEVEN rung-4 candidates inside twenty seconds, and twenty
    inside one minute, on 2026-10-05:

        SELECT ts FROM ledger WHERE source='social'
          AND json_extract(json,'$.event')='social.l4'
          AND json_extract(json,'$.job')='words'
          AND ts LIKE '2026-10-05T13:41%' ORDER BY id;
        -> 13:41:00.554 .555 .557 .565 .566 .568 .569  (seven in 15 ms)
           13:41:43.886 ... 13:41:59.081                (twenty in the minute)

    **AND THE 600 s REFRACTORY COULD NOT HAVE STOPPED IT.** `moment.Gate._refuse`
    applies `refractory` and `drawn_this_episode` only `if isinstance(who, str)`,
    and every rung-4 words candidate in production carries NO TARGET -- all 799
    `social.act` rows at rung 4 in the live store have `who IS NULL`. So the only
    backstop was the hourly cap, which is a rate with no spacing inside it and
    counts admitted rows only. The spacing now lives in `l4.pre_checks`, derived
    from `rows.RUNG4_REFRACTORY_S` -- the same constant `L4_CAPS`'s six is derived
    from -- and scoped to the words job, so rungs 0 to 3 are untouched.

    Driven with `who=None`, which is the production shape and the one the
    per-person rules cannot see.
    """
    engine = _SubmitEngine(store)
    base = 1_791_000_000.0
    out = _burst(store, engine, count=7, apart_s=3.0, base=base)

    spoke = [one for one in out if one["admitted"] is True and one["reason"] == ""]
    assert len(spoke) == 1, "a burst spoke more than once"
    assert [one["reason"] for one in out[1:]] == ["too_soon"] * 6
    #: ONE TURN SUBMITTED, not seven: the refusal is in front of the submitter, so
    #: the six that were too soon cost no Tier A call and no turn on his session.
    assert len(engine.turns) == 1

    #: AND THE SPACING IS THE 600 s, NOT A NUMBER OF ITS OWN: one second short of
    #: the refractory is still refused and one second past it is admitted.
    short = run(l4.words(
        engine, store, enabled=True, rest_factor=1.0, hold=None,
        tts_ok=lambda: True, session_id=SESSION, who=None, why="agenda",
        now=base + social_rows.RUNG4_REFRACTORY_S - 1.0))
    assert short["reason"] == "too_soon"
    past = run(l4.words(
        engine, store, enabled=True, rest_factor=1.0, hold=None,
        tts_ok=lambda: True, session_id=SESSION, who=None, why="agenda",
        now=base + social_rows.RUNG4_REFRACTORY_S + 1.0))
    assert past["admitted"] is True and past["reason"] == ""


def test_SIX_AN_HOUR_IS_THE_ARITHMETIC_MAXIMUM_and_the_two_numbers_are_one(store):
    """The hourly cap and the spacing are the SAME quantity read two ways.

    `rows.py` prices the budget as "the rung-4 refractory's rate, which is 600 s
    between remarks, so six an hour", and `L4_CAPS[words]` is
    `L4_WINDOW_S // RUNG4_REFRACTORY_S`. So six is not a cap beside an interval;
    it is the interval's rate, and an hour of perfectly spaced remarks reaches it
    exactly. Driven as the sequence rather than asserted as arithmetic: six
    admitted at 600 s apart, and the seventh inside the same hour refused.
    """
    assert l4.spacing_for(social_rows.L4_WORDS) == social_rows.RUNG4_REFRACTORY_S
    assert social_rows.L4_CAPS[social_rows.L4_WORDS] == int(
        social_rows.L4_WINDOW_S // social_rows.RUNG4_REFRACTORY_S) == 6
    #: The interpretation job has a cap and NO spacing: design 3.8 states its 6/h
    #: outright and it is not an interval.
    assert l4.spacing_for(social_rows.L4_INTERPRET) == 0.0

    engine = _SubmitEngine(store)
    base = 1_791_000_000.0
    out = _burst(store, engine, count=6, apart_s=social_rows.RUNG4_REFRACTORY_S,
                 base=base)
    assert [one["reason"] for one in out] == [""] * 6
    assert len(engine.turns) == 6

    seventh = run(l4.words(
        engine, store, enabled=True, rest_factor=1.0, hold=None,
        tts_ok=lambda: True, session_id=SESSION, who=None, why="agenda",
        now=base + 6 * social_rows.RUNG4_REFRACTORY_S))
    #: `capped`, not `too_soon`: at 600 s past the sixth the spacing is met and the
    #: hour is not, which is the one window where the two differ and so the one
    #: that proves they are both there.
    assert seventh["reason"] == "capped"


def test_A_NEVER_SPOKEN_ROBOT_IS_NOT_A_ROBOT_THAT_JUST_SPOKE(store):
    """`since_last_admitted` returns None, never 0, when there is no admitted row.

    A zero would read as "it spoke this instant" and refuse the robot's FIRST
    remark for ten minutes after every brain restart -- the convincing-zero fault
    in a spacing. Driven on the store that has never carried one.
    """
    assert l4.since_last_admitted(store, social_rows.L4_WORDS) is None
    gate = l4.pre_checks(store, social_rows.L4_WORDS, enabled=True,
                         engine=object(), now=1_791_000_000.0)
    assert gate["open"] is True and gate["checks"]["too_soon"] is True
    assert gate["since_s"] is None

    #: AND AN UNREADABLE LEDGER FAILS CLOSED, the direction the cap's own
    #: unreadable branch takes: "it just spoke" costs one remark, while "it has
    #: never spoken" would uncap the robot for as long as the store stayed
    #: unreadable.
    class _Broken:
        class _Conn:
            def execute(self, *a, **k):
                raise RuntimeError("the ledger is gone")

        _conn = _Conn()

    assert l4.since_last_admitted(_Broken(), social_rows.L4_WORDS) == 0.0


def test_THE_SPACING_IS_SCOPED_TO_THE_WORDS_JOB_and_leaves_the_others_alone(store):
    """Rungs 0 to 3 and the interpretation job are untouched.

    The spacing could have gone in `Gate._refuse` by dropping its
    `isinstance(who, str)` guard, and that would have changed rung 2 as well --
    595 who-less `social.act` rows at rung 2 in the live store, every one a glance
    or a tick Ryan already gets. It is in `l4.pre_checks` instead, which only the
    words job passes through.
    """
    engine_json = type("E", (), {"complete_json": None})
    assert l4.spacing_for(social_rows.L4_INTERPRET) == 0.0
    assert l4.spacing_for(social_rows.L4_THOUGHT) == 0.0
    del engine_json

    #: The interpretation job admitted twice 60 s apart, which the words job now
    #: refuses -- the discriminating pair, because it is where a spacing applied to
    #: every job and a spacing applied to this one give different answers.
    class _Engine:
        def __init__(self) -> None:
            self.calls = 0

        async def complete_json(self, request):
            self.calls += 1
            return {"kind": "settled_in", "note": "ok"}

    engine = _Engine()
    base = 1_791_000_000.0
    scene = {"event": social_rows.SCENE_STATE, "ts": "2026-10-05T04:00:00.000Z",
             "people": [{"who": "id:Ryan", "attentive": True}],
             "conversation": {"state": social_rows.CONVERSATION_IDLE, "ended": True}}
    for index in range(2):
        out = run(l4.interpret(engine, store, enabled=True, scene=scene,
                               now=base + index * 60.0))
        assert out["admitted"] is True, out["reason"]
    assert engine.calls == 2
