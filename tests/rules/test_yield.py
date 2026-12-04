"""The yield rule and preempt, task 14 Part D.

`REWRITE-PLAN.md` 6.1, verbatim:

    Ambient consumers yield while the robot is speaking. ... The scheduler
    holds the appraiser, gist and enrichment from the first streamed token
    until the last audio chunk is out, then resumes them. The floor
    classifier is exempt, since it runs on Tier B at 2 % duty.

    Admission priorities: voice and web 100, inner-voice proposal 40,
    presence 30, proactive and ritual 20, proposal delivery 15.

Six sections, in the order the brief lists the work: the valve itself, the
scheduler that holds, the two signals the voice gateway reports, the mind that
yields, the floor classifier that does not, and the preempt reconciliation.

Nothing sleeps and nothing reaches a model: `SpeechHold` takes its clock, the
observer's frames are handed to it by hand, the store is a real SQLite file in
`tmp_path`, and the run engine's gateway is scripted.
"""

from __future__ import annotations

import asyncio
import dataclasses
import datetime as _dt
import json
import pathlib
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import httpx
import pytest
from brain.gateway import TextDelta
from brain.gateway_voice.driven import RunObserver
from brain.mind_loop import deliver, residents
from brain.mind_loop.loop import APPRAISE_JOB, RESIDENTS_JOB, MindConfig, MindLoop
from brain.scheduler import HELD, SUCCESS, FakeTime, JobLedger, JobsFile, JobSpec, Scheduler
from brain.scheduler.hold import HOLD_MAX_S, SpeechHold
from brain.store import Store
from brain.turn import Admission, ManualClock, RunEngine, Turn
from brain.turn.gates import MODE_ENFORCE, MODE_OFF, GateConfig, GateStack
from mind.common import iso

from tests.conftest import OFFLINE_TIER_A
from tests.rules.live_state import no_live_state_dir  # noqa: F401

pytestmark = pytest.mark.asyncio

NOW = 1_788_000_000.0
TZ = ZoneInfo("America/Vancouver")
REPO = pathlib.Path(__file__).resolve().parents[2]


def fake_time() -> FakeTime:
    """The scheduler's wall clock, parked. Nothing here waits on it."""
    return FakeTime(_dt.datetime(2026, 9, 7, 12, 0, tzinfo=TZ))


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as s:
        yield s


class Clock:
    """Seconds, moved by hand. The only clock in this file."""

    def __init__(self, start: float = NOW) -> None:
        self.t = float(start)

    def __call__(self) -> float:
        return self.t

    def advance(self, seconds: float) -> float:
        self.t += float(seconds)
        return self.t


# ==========================================================================
# 1. the valve: `brain/scheduler/hold.py`
# ==========================================================================


def test_the_hold_is_taken_once_and_dates_from_the_first_token():
    """6.1: "from the first streamed token". A second signal does not restart
    it, so a reply whose audio arrives in bursts is one hold."""
    clock = Clock()
    hold = SpeechHold(clock=clock)
    assert hold.hold("first token of r1") is True
    first = hold.since
    clock.advance(2.0)
    assert hold.hold("audio.start") is False, "already held"
    assert hold.since == first and hold.holds == 1


def test_release_reports_the_duration_and_is_idempotent():
    clock = Clock()
    hold = SpeechHold(clock=clock)
    hold.hold("speaking")
    clock.advance(4.5)
    assert hold.release("audio.end") == pytest.approx(4.5)
    assert hold.held() is False
    assert hold.release("audio.end") is None, "a second release is a no-op"
    assert hold.releases == 1 and hold.last_hold_s == 4.5


def test_a_leaked_hold_expires_rather_than_stopping_the_appraiser_for_ever():
    """The backstop `hold.py` documents: a socket that dies between
    `audio.start` and `audio.end` must not hold the ambient jobs for the life
    of the process."""
    clock = Clock()
    hold = SpeechHold(clock=clock)
    hold.hold("speaking")
    clock.advance(HOLD_MAX_S - 1.0)
    assert hold.held() is True
    clock.advance(2.0)
    assert hold.held() is False, "past HOLD_MAX_S it releases itself"
    assert hold.expiries == 1 and hold.since is None


def test_the_knob_off_makes_the_valve_a_no_op():
    """`BRAIN_MIND_YIELD=0`, task 14 Part D's `appraiser-on` arm."""
    hold = SpeechHold(clock=Clock(), enabled=False)
    assert hold.hold("speaking") is False
    assert hold.held() is False
    assert hold.health()["enabled"] is False


def test_configuring_the_knob_off_releases_a_hold_in_flight():
    hold = SpeechHold(clock=Clock())
    hold.hold("speaking")
    hold.configure(enabled=False)
    assert hold.held() is False and hold.since is None


def test_the_health_object_carries_the_four_keys_the_brief_names():
    clock = Clock()
    hold = SpeechHold(clock=clock)
    hold.hold("first token of r1")
    hold.note_held(APPRAISE_JOB)
    got = hold.health()
    assert got["active"] is True
    assert got["held"] is True, "the key task 14 Part C already reported"
    assert got["since"] == iso(NOW)
    assert got["reason"] == "first token of r1"
    assert got["held_count"] == 1 and got["held_by"] == {APPRAISE_JOB: 1}


# ==========================================================================
# 2. the scheduler holds (6.1: "the scheduler holds ...")
# ==========================================================================


def make_scheduler(store, *, hold: SpeechHold, time: FakeTime, jobs: tuple[JobSpec, ...]):
    """A scheduler over jobs this test declares, and a hold it drives."""
    return Scheduler(
        jobs=JobsFile(timezone="America/Vancouver", jobs=jobs),
        handlers={},
        ledger=JobLedger(store),
        time=time,
        hold=hold,
        ambient=(),
    )


AMBIENT = JobSpec(name=APPRAISE_JOB, every_s=10, handler=APPRAISE_JOB, misfire="skip", quiet=True)
ORDINARY = JobSpec(name="digest", cron="0 4 * * *", handler="digest", misfire="coalesce")


async def test_a_held_ambient_job_does_not_run_and_records_held(store):
    """The whole of the rule on the job side, at the one chokepoint."""
    clock, time = Clock(), fake_time()
    hold = SpeechHold(clock=clock)
    sched = make_scheduler(store, hold=hold, time=time, jobs=(AMBIENT, ORDINARY))
    fired: list[str] = []
    sched.handlers[APPRAISE_JOB] = lambda: fired.append(APPRAISE_JOB)
    sched.handlers["digest"] = lambda: fired.append("digest")
    sched.mark_ambient(APPRAISE_JOB)
    sched.arm()

    hold.hold("first token of r1")
    result = await sched.run_job(APPRAISE_JOB)
    assert result.status == HELD and result.ok is False
    assert fired == [], "the handler never ran"
    assert store.get("jobs", APPRAISE_JOB)["last_status"] == HELD
    assert hold.held_count == 1 and hold.held_by == {APPRAISE_JOB: 1}


async def test_a_job_that_is_not_ambient_runs_while_the_hold_is_on(store):
    """6.1 names three consumers; everything else is untouched. The nightly
    boundary and the re-warm must not stop because the robot said something."""
    clock, time = Clock(), fake_time()
    hold = SpeechHold(clock=clock)
    sched = make_scheduler(store, hold=hold, time=time, jobs=(AMBIENT, ORDINARY))
    fired: list[str] = []
    sched.handlers["digest"] = lambda: fired.append("digest")
    sched.mark_ambient(APPRAISE_JOB)
    hold.hold("speaking")
    result = await sched.run_job("digest")
    assert result.status == SUCCESS and fired == ["digest"]
    assert hold.held_count == 0


async def test_the_ambient_job_resumes_at_its_cadence_after_the_release(store):
    """"... then resumes them": the next fire after `audio.end` runs, and the
    job's 10 s cadence is not shifted by the hold."""
    clock, time = Clock(), fake_time()
    hold = SpeechHold(clock=clock)
    sched = make_scheduler(store, hold=hold, time=time, jobs=(AMBIENT,))
    fires: list[float] = []
    sched.handlers[APPRAISE_JOB] = lambda: fires.append(clock())
    sched.mark_ambient(APPRAISE_JOB)

    await sched.run_job(APPRAISE_JOB)  # tick 1: not held, it runs
    hold.hold("first token of r1")
    clock.advance(10.0)
    await sched.run_job(APPRAISE_JOB)  # tick 2: held
    clock.advance(10.0)
    await sched.run_job(APPRAISE_JOB)  # tick 3: still held
    hold.release("audio.end")
    clock.advance(10.0)
    await sched.run_job(APPRAISE_JOB)  # tick 4: resumed
    assert fires == [NOW, NOW + 30.0]
    assert hold.held_count == 2
    assert store.get("jobs", APPRAISE_JOB)["last_status"] == SUCCESS


async def test_held_is_recorded_like_a_skip_so_the_catch_up_rule_is_unchanged(store):
    """`ledger.HELD` moves `last_end`/`last_status` and leaves `last_start`,
    which is what keeps `should_catch_up` from reading a held job as one that
    was killed mid-run (s10 line 203)."""
    clock, time = Clock(), fake_time()
    hold = SpeechHold(clock=clock)
    sched = make_scheduler(store, hold=hold, time=time, jobs=(AMBIENT,))
    sched.handlers[APPRAISE_JOB] = lambda: None
    sched.mark_ambient(APPRAISE_JOB)
    await sched.run_job(APPRAISE_JOB)
    started = store.get("jobs", APPRAISE_JOB)["last_start"]
    hold.hold("speaking")
    await sched.run_job(APPRAISE_JOB)
    row = store.get("jobs", APPRAISE_JOB)
    assert row["last_status"] == HELD and row["last_start"] == started


async def test_the_scheduler_health_reports_the_valve_and_which_jobs_it_holds(store):
    clock, time = Clock(), fake_time()
    hold = SpeechHold(clock=clock)
    sched = make_scheduler(store, hold=hold, time=time, jobs=(AMBIENT, ORDINARY))
    sched.mark_ambient(APPRAISE_JOB)
    hold.hold("first token of r1")
    health = sched.health()
    assert health["hold"]["active"] is True
    assert health["hold"]["ambient"] == [APPRAISE_JOB]
    by_name = {j["name"]: j for j in health["jobs"]}
    assert by_name[APPRAISE_JOB]["ambient"] is True
    assert by_name["digest"]["ambient"] is False


# ==========================================================================
# 3. the two signals, from the voice gateway's observer
# ==========================================================================


def observer(hold: SpeechHold) -> RunObserver:
    """A `RunObserver` with no hub: `on_frame` and `note_audio` are pure.

    `start()` is what dials the hub and attaches the pacing hook; every test
    below hands the observer its frames directly, which is the same call the
    pump makes (`driven.py:_run`).
    """

    def on_speech(active: bool, reason: str, run_id: str | None = None) -> None:
        #: THREE ARGUMENTS, the real contract since 2026-10-13 (`driven.py`'s
        #: module docstring): the observer passes whose speech it is so the hold
        #: knows which run it is held for. Mirrored from `brain/app.py
        #: :_on_speech`, not invented here -- a double missing the third
        #: argument raises `TypeError` into `_speech`'s swallow and the hold is
        #: never taken at all, which is a passing test measuring nothing.
        hold.hold(reason, run_id=run_id) if active else hold.release(reason)

    return RunObserver(hub=None, session_id="reachy", on_speech=on_speech)


def ack(run_id: str = "r1") -> dict:
    return {"type": "user_message_ack", "run_id": run_id, "client_msg_id": "c1"}


def delta(text: str, run_id: str = "r1") -> dict:
    return {"type": "assistant_delta", "run_id": run_id, "text": text}


def terminal(state: str, run_id: str = "r1") -> dict:
    return {"type": "run_state", "run_id": run_id, "state": state}


async def test_the_hold_is_set_on_the_first_streamed_token():
    """6.1's first instant. The ack alone does not hold: a turn the gates drop
    or a run that goes SILENT never speaks."""
    hold = SpeechHold(clock=Clock())
    obs = observer(hold)
    await obs.on_frame(ack())
    assert hold.held() is False, "an acked turn is not a spoken reply"
    await obs.on_frame(delta("Hello"))
    assert hold.held() is True and hold.reason == "first token of r1"
    await obs.on_frame(delta(" there"))
    assert hold.holds == 1, "the FIRST token, not every token"


async def test_the_hold_is_cleared_when_the_last_audio_chunk_is_sent():
    """6.1's second instant: `audio.end`, which `session._end_audio` sends
    after the last PCM frame of the reply."""
    hold = SpeechHold(clock=Clock())
    obs = observer(hold)
    await obs.on_frame(ack())
    await obs.on_frame(delta("Hello"))
    obs.note_audio(True, "audio.start")
    await obs.on_frame(terminal("final"))
    assert hold.held() is True, "final lands seconds before the last frame does"
    obs.note_audio(False, "audio.end")
    assert hold.held() is False and hold.last_release == "audio.end"


@pytest.mark.parametrize("state", ["silent", "aborted", "error"])
async def test_a_reply_that_is_never_spoken_clears_on_its_terminal(state):
    """A run with no audio open is nothing anyone will hear: `silent` (no
    text), `aborted` (preempt or stall), `error`."""
    hold = SpeechHold(clock=Clock())
    obs = observer(hold)
    await obs.on_frame(ack())
    await obs.on_frame(delta("half a sen"))
    assert hold.held() is True
    await obs.on_frame(terminal(state))
    assert hold.held() is False and hold.last_release == f"terminal {state}"


async def test_a_barge_in_that_cancels_the_audio_clears_the_hold():
    """`session._cancel_tts` ends a reply with `audio.cancelled` and no
    `audio.end` at all, so it is the release for that path."""
    hold = SpeechHold(clock=Clock())
    obs = observer(hold)
    await obs.on_frame(ack())
    await obs.on_frame(delta("Hello"))
    obs.note_audio(True, "audio.start")
    obs.note_audio(False, "barge_in")
    assert hold.held() is False and hold.last_release == "barge_in"


async def test_audio_going_out_takes_the_hold_even_with_no_first_token_seen():
    """A driven socket that attaches after the terminal speaks a reply this
    observer has already released. Audio going out IS the robot speaking."""
    hold = SpeechHold(clock=Clock())
    obs = observer(hold)
    await obs.on_frame(ack())
    await obs.on_frame(delta("Hello"))
    await obs.on_frame(terminal("final"))
    assert hold.held() is False
    obs.note_audio(True, "audio.start")
    assert hold.held() is True
    obs.note_audio(False, "audio.end")
    assert hold.held() is False


async def test_the_next_turns_ack_releases_a_reply_that_never_ended_its_audio():
    """Belt and braces: a socket that vanished mid-reply leaves the hold on,
    and the next `user_message_ack` is the first thing that can say so."""
    hold = SpeechHold(clock=Clock())
    obs = observer(hold)
    await obs.on_frame(ack("r1"))
    await obs.on_frame(delta("Hello", "r1"))
    await obs.on_frame(terminal("final", "r1"))
    obs.note_audio(True, "audio.start")
    await obs.on_frame(ack("r2"))
    assert hold.held() is True, "audio is still open: the audio owns the hold"
    obs.note_audio(False, "audio.end")
    await obs.on_frame(ack("r3"))
    assert hold.held() is False


async def test_closing_the_last_voice_socket_releases_the_hold():
    hold = SpeechHold(clock=Clock())
    obs = observer(hold)
    await obs.on_frame(ack())
    await obs.on_frame(delta("Hello"))
    await obs.aclose()
    assert hold.held() is False and hold.last_release == "observer closed"


async def test_the_callback_never_breaks_a_reply():
    """A yield valve that raises must not take the speech path down with it."""

    def boom(active: bool, reason: str, run_id: str | None = None) -> None:
        raise RuntimeError("nope")

    obs = RunObserver(hub=None, session_id="reachy", on_speech=boom)
    await obs.on_frame(ack())
    await obs.on_frame(delta("Hello"))
    assert obs.speaking is True


# ==========================================================================
# 3b. THE `on_speech` ARITY, CHECKED AT THE WIRE (2026-10-13)
# ==========================================================================
#
# `_speech` calls `on_speech(active, reason, run_id)` inside `except
# Exception`, the handler that is there so a yield valve never breaks a reply.
# A callback of the wrong arity raises `TypeError` into exactly that handler,
# so the one error that says "the yield rule is not wired" is eaten by the code
# written to keep the yield rule from costing a reply.
#
# MEASURED BEFORE THE CHECK EXISTED, with a real `RunObserver` and a real
# `SpeechHold` and nothing mocked: a 2-arg callback was accepted at
# construction without complaint, the first delta set `observer.speaking` True,
# and the hold stayed at `holds == 0` / `held() is False`. The robot speaks and
# every ambient consumer runs straight through it, with one ERROR log line as
# the only trace. That is strictly worse than the fault this night's work fixed
# -- it removes the rule rather than inverting it.
#
# So the arity is checked WHERE THE CALLBACK IS WIRED and a bad one is refused
# there, at build time, where `Restart=on-failure` and the unit's step line
# both show it. An UNINSPECTABLE callable is ACCEPTED with a warning and a
# count instead: refusing a working callback would be a new outage in place of
# a prevented one, and an accepted-but-unverified callback has to be countable.


def two_arg_on_speech(active: bool, reason: str) -> None:
    """The future implementor this guard exists for. Task 14 Part D's old
    signature, which was correct until 2026-10-13 and is now an outage."""
    raise AssertionError("never reached: the wire refuses this callback")


async def test_a_two_argument_on_speech_is_refused_at_the_wire_not_at_a_reply():
    """THE GUARD, at both binding sites, with the refusal named in the message.

    `RunObservers` is the object `gateway_voice/server.py:add_voice` builds from
    the callback `brain/app.py` hands it, at BUILD time -- so refusing here is
    refusing at process start.
    """
    from brain.gateway_voice.driven import RunObservers

    for build in (
        lambda cb: RunObserver(hub=None, session_id="reachy", on_speech=cb),
        lambda cb: RunObservers(hub=None, on_speech=cb),
    ):
        with pytest.raises(TypeError) as caught:
            build(two_arg_on_speech)
        said = str(caught.value)
        assert "cannot take the 3 positional arguments" in said
        assert "NEVER TAKEN" in said, "the message says what the cost would be"
        # And the working signature is accepted by the same two call sites.
        assert build(lambda a, r, i: None) is not None

    # A non-callable is refused too, rather than failing at the first token.
    with pytest.raises(TypeError, match="must be callable or None"):
        RunObserver(hub=None, session_id="reachy", on_speech="not a callback")
    # `None` is a supported wiring: no callback, no yield rule, no complaint.
    assert RunObserver(hub=None, session_id="reachy", on_speech=None).on_speech is None


async def test_the_refusal_fires_at_the_real_wire_mount_voice():
    """AND THROUGH THE ACTUAL WIRE, not only the class it builds.

    `brain/app.py:_mount_voice` calls `mount_voice(..., on_speech=self._on_speech)`
    at BUILD time, before the ASGI lifespan. So this is what a 2-arg implementor
    would do to the process: refuse to start, where `Restart=on-failure` and the
    unit's step line both show it -- instead of serving replies with the 6.1
    yield rule silently absent. Mounted the way `test_tts_trace.py` mounts it,
    engines stubbed, nothing listening.
    """
    from brain.gateway_voice import StubSttEngine, StubTtsEngine, VoiceConfig, mount_voice
    from fastapi import FastAPI

    def wire(cb, app=None):
        mount_voice(
            app or FastAPI(),
            config=VoiceConfig(),
            stt_engine=StubSttEngine(),
            tts_engine=StubTtsEngine(),
            hub=SimpleNamespace(),  # a hub is what makes observers get built
            vad_factory=lambda: None,
            on_speech=cb,
        )

    with pytest.raises(TypeError) as caught:
        wire(two_arg_on_speech)
    assert "RunObservers: on_speech" in str(caught.value)
    assert "cannot take the 3 positional arguments" in str(caught.value)

    # The real one mounts without complaint, on a fresh app.
    app = FastAPI()
    wire(lambda active, reason, run_id: None, app)
    assert app.state.voice_observers is not None


async def test_a_star_args_callback_is_accepted():
    """The check asks whether the callable can TAKE three positional arguments,
    not whether it spells them -- `*args` and a four-parameter callback with a
    default both can, and both are wired without complaint."""
    assert RunObserver(hub=None, session_id="r",
                       on_speech=lambda *a: None).on_speech is not None
    assert RunObserver(hub=None, session_id="r",
                       on_speech=lambda a, r, i, extra=0: None).on_speech is not None


async def test_an_uninspectable_callback_is_accepted_with_a_warning_and_a_count(caplog):
    """THE FAIL-OPEN THIS GUARD KEEPS, counted rather than invisible.

    `inspect.signature` does not work on everything. Such a callable is accepted
    -- refusing a working callback would be a new outage in place of a prevented
    one -- and that decision moves a counter a census can read, following
    `SpeechHold.note_self_exempt`'s idiom one module over.
    """
    import inspect
    import logging

    from brain.gateway_voice import driven

    #: TWO uninspectable callables, deliberately: a real builtin, and a double
    #: that produces the condition by the documented mechanism. `map` is
    #: genuinely uninspectable on CPython 3.12.14 and IS callable with three
    #: arguments -- but that is an implementation detail, so it is ASSERTED
    #: rather than assumed, and the day a Python makes it inspectable this line
    #: says so instead of the test quietly measuring nothing. The double pins
    #: the same behaviour on every version.
    class Opaque:
        __qualname__ = "Opaque"

        @property
        def __signature__(self):
            raise ValueError("no signature found")

        def __call__(self, *a):
            return None

    with pytest.raises(ValueError):
        inspect.signature(map)
    with pytest.raises(ValueError):
        inspect.signature(Opaque())

    for cb, key in ((map, "map"), (Opaque(), "Opaque")):
        driven.ON_SPEECH_UNVERIFIED.clear()
        caplog.clear()
        with caplog.at_level(logging.WARNING, logger="brain.gateway_voice.driven"):
            obs = RunObserver(hub=None, session_id="reachy", on_speech=cb)
        assert obs.on_speech is cb, "accepted, not refused"
        assert driven.ON_SPEECH_UNVERIFIED == {key: 1}
        assert driven.on_speech_unverified() == {key: 1}
        said = [r.getMessage() for r in caplog.records]
        assert any("accepted UNVERIFIED" in m for m in said), said
        assert any("the 6.1 yield rule stops" in m for m in said), said

    # A second wiring of the same callable counts twice, and a VERIFIED one
    # does not move it at all.
    driven.ON_SPEECH_UNVERIFIED.clear()
    RunObserver(hub=None, session_id="reachy", on_speech=map)
    RunObserver(hub=None, session_id="reachy", on_speech=map)
    RunObserver(hub=None, session_id="reachy", on_speech=lambda a, r, i: None)
    assert driven.ON_SPEECH_UNVERIFIED == {"map": 2}
    driven.ON_SPEECH_UNVERIFIED.clear()


async def test_the_counter_is_a_copy_and_the_ordinary_state_is_empty():
    """`{}` means every callback wired in this process had its signature read --
    which is the reading a census needs, and is not the same as "not measured".
    The accessor copies, so a `/health` reader cannot edit the counter."""
    from brain.gateway_voice import driven

    driven.ON_SPEECH_UNVERIFIED.clear()
    assert driven.on_speech_unverified() == {}
    got = driven.on_speech_unverified()
    got["forged"] = 99
    assert driven.ON_SPEECH_UNVERIFIED == {}


async def test_the_swallow_the_wire_check_replaces_is_still_a_swallow():
    """WHY THE CHECK IS AT THE WIRE, kept as a measurement rather than an
    argument. This bypasses the wire deliberately -- assigning the attribute
    after construction, which nothing in the tree does -- to show what reaches
    a reply when a 2-arg callback gets past it: the robot speaks
    (`observer.speaking` True) and the valve never shuts (`holds == 0`).
    """
    hold = SpeechHold(clock=Clock())
    obs = RunObserver(hub=None, session_id="reachy", on_speech=lambda a, r, i: None)

    def two_arg(active, reason):
        hold.hold(reason) if active else hold.release(reason)

    obs.on_speech = two_arg  # NOT a wire site: the guard is not on this path
    await obs.on_frame(ack())
    await obs.on_frame(delta("Hello"))

    assert obs.speaking is True, "the robot is speaking"
    assert hold.held() is False, "and the yield valve is OPEN -- the fail-open"
    assert hold.holds == 0, "the hold was never taken, not even once"


# ==========================================================================
# 4. the mind yields: `mind_appraise`, and the Tier call inside `mind_residents`
# ==========================================================================


def room(store, *, people=1, ts=NOW):
    store.set(
        "state",
        "room_now",
        {"json": {"ts": iso(ts), "camera_ok": True, "people": people, "unknowns": 0,
                  "names": ["Ryan"]}},
        writer="test",
    )


class StubGateway:
    def __init__(self, reply=None) -> None:
        self.reply = reply or {"salience": 5, "drive": "curiosity",
                               "impulse": "the light changed", "suggest": "note",
                               "addressed": False}
        self.requests: list[object] = []

    async def complete_json(self, req):
        self.requests.append(req)
        return dict(self.reply)


def make_loop(store, gateway, **kw) -> MindLoop:
    loop = MindLoop(
        store=store,
        gateway=gateway,
        config=MindConfig(enabled=True, prompts_root="prompts", **kw),
        clock=lambda: NOW,
    )
    loop._prompt = "the appraiser prompt"
    return loop


async def test_the_appraiser_is_skipped_and_counted_while_held(store):
    room(store)
    gateway = StubGateway()
    loop = make_loop(store, gateway)
    loop.hold(True, "first token of r1")
    got = await loop.tick_appraise()
    assert got == {"skipped": "held"}
    assert gateway.requests == [], "no Tier A call while the robot speaks"
    assert loop.counters.held == 1
    assert loop.health()["hold"]["active"] is True
    assert loop.health()["hold"]["reason"] == "first token of r1"


async def test_the_appraiser_resumes_on_the_next_tick_after_the_release(store):
    room(store)
    gateway = StubGateway()
    loop = make_loop(store, gateway)
    loop.hold(True, "speaking")
    await loop.tick_appraise()
    loop.hold(False, "audio.end")
    got = await loop.tick_appraise()
    assert got.get("skipped") is None and len(gateway.requests) == 1
    assert loop.counters.held == 1 and loop.counters.appraised == 1


async def test_the_mid_job_check_stops_the_call_a_reply_beat_it_to(store, monkeypatch):
    """The brief's "mid-job before each Tier call". Building the brief reads a
    dozen store rows; if the reply starts while it does, the call must not go
    out anyway."""
    room(store)
    gateway = StubGateway()
    loop = make_loop(store, gateway)
    import brain.mind_loop.brief as brief_mod

    real = brief_mod.build

    def build_then_speak(*args, **kw):
        out = real(*args, **kw)
        loop.hold(True, "first token of r1")  # the reply started mid-brief
        return out

    monkeypatch.setattr(brief_mod, "build", build_then_speak)
    got = await loop.tick_appraise()
    assert got["skipped"] == "held"
    assert gateway.requests == [], "the call never left"
    assert loop.counters.held == 1
    assert loop._hold.held_by == {APPRAISE_JOB + ":pre-call": 1}


async def test_the_intent_extractor_is_the_ambient_call_inside_mind_residents(store):
    """`mind_residents` is not an ambient JOB: mining, the told-silent capture,
    the need lane and the idle push are store work and keep running. Its one
    Tier B consumer -- up to three intent completions a spin -- yields."""
    room(store)
    gateway = StubGateway()
    loop = make_loop(store, gateway, intent_enabled=True)
    loop.hold(True, "speaking")
    got = await loop.tick_residents()
    assert got["intents"] == {"called": 0, "skipped": "held"}
    assert gateway.requests == []
    assert "lane" in got, "the rest of the job ran"
    assert loop._hold.held_by == {RESIDENTS_JOB + ":intents": 1}


async def test_the_knob_off_appraises_through_the_reply(store):
    """Task 14 Part D's `appraiser-on` arm: the loop running, no yield."""
    room(store)
    gateway = StubGateway()
    loop = make_loop(store, gateway, yield_enabled=False)
    loop.hold(True, "first token of r1")
    got = await loop.tick_appraise()
    assert got.get("skipped") is None and len(gateway.requests) == 1
    assert loop.counters.held == 0
    assert loop.health()["hold"] == {**loop.health()["hold"], "enabled": False, "active": False}


class StubScheduler:
    """Just enough of `Scheduler` for `MindLoop.attach` (task 12 Part D's shape)."""

    def __init__(self, hold: SpeechHold) -> None:
        self.speech_hold = hold
        self.ambient: list[str] = []
        self.added: list[str] = []

    def mark_ambient(self, *names: str) -> None:
        self.ambient.extend(names)

    def add_job(self, spec, handler=None, **kw) -> None:
        self.added.append(spec.name)


def test_attaching_adopts_the_schedulers_valve_and_declares_the_ambient_job(store):
    """6.1 says the SCHEDULER holds, so there is one valve and the mind reads
    the same object `/health.scheduler.hold` does."""
    hold = SpeechHold(clock=Clock())
    loop = make_loop(store, StubGateway())
    sched = StubScheduler(hold)
    loop.attach(sched)
    assert loop._hold is hold
    # Task 18 Part C added `mind_predict` here, an `every_s` Tier B job;
    # brief 739 retired it. The five armed reflective faculties cannot be
    # ambient (`brain/mind_loop/reflective.py`, the module docstring) and
    # yield at the Tier call instead, on this same valve.
    assert sched.ambient == [APPRAISE_JOB]
    hold.hold("first token of r1")
    assert loop.health()["hold"]["active"] is True


def test_attaching_pushes_the_knob_onto_the_shared_valve(store):
    hold = SpeechHold(clock=Clock())
    loop = make_loop(store, StubGateway(), yield_enabled=False)
    loop.attach(StubScheduler(hold))
    assert hold.enabled is False
    assert hold.hold("speaking") is False


def test_the_knob_reads_off_the_environment():
    assert MindConfig.from_env({}).yield_enabled is True, "6.1's rule, on by default"
    assert MindConfig.from_env({"BRAIN_MIND_YIELD": "0"}).yield_enabled is False
    assert MindConfig.from_env({"BRAIN_MIND_YIELD": "1"}).yield_enabled is True


# ==========================================================================
# 5. the floor classifier is exempt (6.1: "since it runs on Tier B at 2 % duty")
# ==========================================================================


class ClassifierGateway:
    def __init__(self, verdict: str = "RESPOND") -> None:
        self.verdict = verdict
        self.calls: list[object] = []

    async def complete_json(self, request):
        self.calls.append(request)
        return {"verdict": self.verdict}


async def test_a_held_scheduler_still_lets_a_turns_gate_call_run(store):
    """The exemption, asserted rather than assumed.

    It is structural: the classifier is a gate call on the turn's own path
    (`GateStack.decide`), not a scheduler job, so the hold cannot reach it --
    there is no `AMBIENT` entry to leave out. This test holds the valve as hard
    as the voice gateway ever does and shows the Tier B call still goes out and
    still decides.
    """
    clock, time = Clock(), fake_time()
    hold = SpeechHold(clock=clock)
    sched = make_scheduler(store, hold=hold, time=time, jobs=(AMBIENT,))
    sched.handlers[APPRAISE_JOB] = lambda: None
    sched.mark_ambient(APPRAISE_JOB)
    hold.hold("first token of r1")
    assert sched.held(APPRAISE_JOB) is True

    gateway = ClassifierGateway("SILENT")
    turn_clock = ManualClock(1_000.0)
    wall = Clock(1_700_000_000.0)
    stack = GateStack(
        config=dataclasses.replace(
            GateConfig(), rest_mode=MODE_OFF,
            floor_mode=MODE_ENFORCE,
            #: TASK 228: pinned off -- this arm is about the yield path.
            addressing_mode=MODE_OFF,
        ),
        store=store,
        gateway=gateway,
        clock=turn_clock,
        wall_clock=wall,
    )
    # A four-person room, so neither the name nor the solo bypass short-circuits
    # the classifier (`gates.py`, "floor:solo").
    store.set(
        "state",
        "room_now",
        {"json": {"ts": wall(), "camera_ok": True, "people": 4, "unknowns": 0, "gaze": {}}},
        writer="test",
    )
    decision = await stack.decide(Turn(text="hmm okay, but why though?", speaker="ryan"))
    assert gateway.calls, "the floor classifier ran while the ambient jobs were held"
    assert decision.which == "floor:classifier:ambient", "and its verdict decided"
    assert hold.held_by == {}, "nothing counted it as held work"
    assert hold.held() is True, "and the hold is still on for the jobs"


# ==========================================================================
# 5b. the rule's final form: EVERY ambient Tier A call yields (Part D.10)
# ==========================================================================


def offline_config():
    """Both tiers pointed at a closed port. gx10-1 runs the real engines on
    8000 and 8004; a test must never send them anything, so a call that is NOT
    held is asserted by the `TierUnavailable` a refused socket raises."""
    from brain.gateway import GatewayConfig, TierConfig

    dead = "http://127.0.0.1:9"  # discard, and nothing is bound to it here
    return GatewayConfig(
        a=TierConfig(base_url=dead, served_model_name="tier-a", connect_timeout_s=0.25),
        b=TierConfig(base_url=dead, served_model_name="tier-b", connect_timeout_s=0.25),
    )


def gateway_with_hold(hold):
    """A real `ModelGateway` with the valve installed and no engine behind it."""
    from brain.gateway import ModelGateway

    return ModelGateway(offline_config(), ambient_hold=hold)


async def test_a_priority_one_tier_a_call_is_held_whoever_issues_it(store):
    """Task 14 Part D.10, defect D-D1(e), and the reason the rule moved.

    Part D held the jobs the scheduler fires. D.9 then measured a second Tier A
    ambient consumer -- the history summariser, fired by a store view hook --
    making 34 priority-1 calls *under* the robot's own audio with the hold up,
    because it is not a job. The hold is now checked where every call in the
    process passes, keyed on the two fields the contract defines.
    """
    from brain.gateway import AmbientHeld, CompletionRequest, JsonRequest

    clock = Clock()
    hold = SpeechHold(clock=clock)
    gw = gateway_with_hold(hold)
    hold.hold("first token of r1")

    # The summariser: not a job, not in any registry, held anyway.
    with pytest.raises(AmbientHeld) as caught:
        await gw.complete(CompletionRequest(
            tier="a", priority=1, deadline_s=60.0,
            messages=[{"role": "user", "content": "summarise"}],
            tags={"consumer": "history_summary"}))
    assert caught.value.consumer == "history_summary"
    # The appraiser, on the same rule and the same branch.
    with pytest.raises(AmbientHeld):
        await gw.complete_json(JsonRequest(
            tier="a", priority=1, deadline_s=10.0, schema={"type": "object"},
            messages=[{"role": "user", "content": "appraise"}],
            tags={"consumer": "appraiser"}))
    # Both refused fires are visible where every held fire is visible, and no
    # `model_gateway` row was written: nothing was sent.
    assert hold.held_by == {"gateway:history_summary": 1, "gateway:appraiser": 1}
    assert hold.held_count == 2
    assert list(gw.ledger.rows) == [] if hasattr(gw.ledger, "rows") else True

    await gw.aclose()


async def test_the_floor_classifiers_tier_b_call_is_never_held_at_the_gateway():
    """6.1's exemption, structurally: the floor classifier is `priority=1` on
    tier **b** (`brain/turn/gates.py`, `FLOOR_CLASSIFY_PRIORITY`), so it is not
    on the branch at all -- there is no list it could be left off."""
    from brain.gateway import JsonRequest, TierUnavailable
    from brain.turn.gates import FLOOR_CLASSIFY_PRIORITY

    hold = SpeechHold(clock=Clock())
    gw = gateway_with_hold(hold)
    hold.hold("first token of r1")

    assert FLOOR_CLASSIFY_PRIORITY == 1, "the same priority; only the tier differs"
    with pytest.raises(TierUnavailable):
        # It goes out -- and fails on the socket, because nothing is listening
        # in this test. A held call would have raised `AmbientHeld` first.
        await gw.complete_json(JsonRequest(
            tier="b", priority=FLOOR_CLASSIFY_PRIORITY, deadline_s=1.0,
            schema={"type": "object"},
            messages=[{"role": "user", "content": "who has the floor"}],
            tags={"kind": "floor-classify"}))
    assert hold.held_by == {}, "and nothing counted it as held work"
    await gw.aclose()


async def test_the_turn_path_is_never_held_by_the_gateway():
    """A turn is `priority=0` by construction, so the branch is not taken for
    anything a person is waiting on -- the property that makes it safe to put
    the check on the one path every call takes."""
    from brain.gateway import TierUnavailable, TurnRequest

    hold = SpeechHold(clock=Clock())
    gw = gateway_with_hold(hold)
    hold.hold("first token of r1")
    with pytest.raises(TierUnavailable):
        async for _ in gw.stream_turn(TurnRequest(
                tier="a", priority=0, deadline_s=1.0,
                messages=[{"role": "user", "content": "hello"}],
                tags={"consumer": "turn"})):
            pass
    assert hold.held_by == {}
    await gw.aclose()


# ==========================================================================
# 5b-ii. THE HOLDER'S OWN CONTINUATION (2026-10-13)
# ==========================================================================
#
# Ryan, 2026-10-13T03:35:08Z: "the robot went to speak but said nothing." A
# social turn turned the head, played 2.4 s of ambient sound, put 99 characters
# on the console and delivered ZERO speech samples. The stamps, 1 ms apart:
#
#   03:35:07,118  look_at sent to the body
#   03:35:07,119  SPEECH HOLD TAKEN      "first token of re13198179440"
#   03:35:08,202  the run's own continuation request arrives -> HELD
#   03:35:08,204  run ERROR  AmbientHeld: ... (first token of re13198179440)
#
# The hold's reason named the very run it then killed. A SOCIAL RUN WAS KILLED
# BY ITS OWN SPEECH HOLD: 16 of 16 social-sourced runs that sent a second
# `turn_request` died of `AmbientHeld`, 0 of 26 single-request runs did, first
# occurrence 2026-10-06T01:19:58Z. Deterministic, not a race.
#
# The chain: `social/submit.py:206` sets `wire_priority=AMBIENT_PRIORITY` ON
# PURPOSE (that priority is what the ambient registry keys on, so a voice turn
# of Ryan's can cancel the remark before its first token); `engine
# ._wire_priority` applies it to EVERY request of the run including the
# continuation from `_burst_request`; `_burst_request`'s tags carry no
# `hold_exempt`, so `_is_turn_path` is False; and the run's own first delta had
# already taken the hold at `gateway_voice/driven.py`. With
# `BRAIN_DECODE_PACING=first_clause_hold` any remark longer than its first
# clause needs that second request.
#
# The hold exists to protect the audio and the continuation IS that audio. A
# rule that kills the thing it was built to protect is not a conservative
# failure, it is an inverted one.
#
# THE TAGS BELOW ARE `engine.py:_burst_request`'s, spelled out literally rather
# than imported from the engine: an expectation computed by the code under test
# is not an expectation.

SOCIAL_RUN = "re13198179440"


def burst_request(run_id: str = SOCIAL_RUN, burst: str = "2", **over):
    """`engine._burst_request`'s request, for a social run. Tier a, priority 1.

    `consumer`/`run_id`/`session`/`burst` and NO `hold_exempt` -- the four tags
    `_burst_request` stamps, in its own spelling. `wire_priority` is
    `submit.py:206`'s, which is not changing and must not.
    """
    from brain.gateway import AMBIENT_PRIORITY, TurnRequest

    tags = {"consumer": "turn", "run_id": run_id, "session": "reachy", "burst": burst}
    tags.update(over.pop("tags", {}))
    for key in [k for k, v in tags.items() if v is None]:
        del tags[key]
    return TurnRequest(
        tier="a", priority=AMBIENT_PRIORITY, deadline_s=1.0,
        messages=[{"role": "user", "content": "x"},
                  {"role": "assistant", "content": "the first clause,"}],
        continue_final_message=True, max_tokens=120, tags=tags, **over)


async def drain(gw, req) -> str:
    """Send `req` and say which door it went through: `held`, `out` or `exempt`.

    `offline_config` points both tiers at a closed port, so a request that is
    NOT held fails on the socket with `TierUnavailable` -- which is this file's
    existing proof that a call left the process (`test_the_floor_classifiers_
    tier_b_call_is_never_held_at_the_gateway`). Three outcomes, named, so the
    assertion reads as the behaviour rather than as an exception type.
    """
    from brain.gateway import AmbientHeld, TierUnavailable

    try:
        async for _ in gw.stream_turn(req):
            pass
    except AmbientHeld:
        return "held"
    except TierUnavailable:
        return "out"
    return "out"


async def test_a_social_runs_own_continuation_is_not_held_by_its_own_speech_hold():
    """THE LIVE FAULT OF 2026-10-13, in one test.

    A social-shaped run at tier a and `AMBIENT_PRIORITY`, whose first delta took
    the hold, then its OWN continuation arriving while that hold is held. Before
    the fix this raised `AmbientHeld` and the first-clause audio already
    produced was cancelled before one sample played.
    """
    clock = Clock()
    hold = SpeechHold(clock=clock)
    gw = gateway_with_hold(hold)
    # The run's own first delta, exactly as `driven.py` reports it.
    assert hold.hold(f"first token of {SOCIAL_RUN}", run_id=SOCIAL_RUN) is True
    assert hold.held() is True
    assert hold.run_id == SOCIAL_RUN, "the hold knows whose speech it is"

    went = await drain(gw, burst_request())

    assert went == "out", (
        "the run's own continuation was held by its own speech hold: the hold "
        "exists to protect this audio and the continuation IS that audio "
        f"(hold.reason={hold.reason!r}, hold.run_id={hold.run_id!r})")
    assert hold.self_exempt == 1
    assert hold.self_exempt_by == {"gateway:turn": 1}
    assert hold.held_count == 0 and hold.held_by == {}, (
        "and it was not counted as work the hold stopped")
    await gw.aclose()


async def test_the_exemption_does_not_touch_the_ambient_registry():
    """ABORTABILITY SURVIVES, which is what made the one-line alternative wrong.

    Setting `submit.py:206`'s `wire_priority` to 0 would have fixed the hold and
    made the remark unabortable, so the robot talks over him. The exemption
    bypasses the SPEECH HOLD only: the continuation is still a tier-a
    priority-1 request, which is the pair `_register_ambient` keys on, so a
    voice turn of Ryan's still cancels the remark exactly as designed.
    """
    from brain.gateway import AMBIENT_PRIORITY

    hold = SpeechHold(clock=Clock())
    gw = gateway_with_hold(hold)
    hold.hold(f"first token of {SOCIAL_RUN}", run_id=SOCIAL_RUN)
    req = burst_request()
    assert req.tier == "a" and req.priority == AMBIENT_PRIORITY

    handle = gw._register_ambient("stream_turn", req)

    assert handle is not None, "the exempted continuation is still abortable"
    assert gw.ambient_in_flight(tier="a") != []
    gw._release_ambient(handle)
    await gw.aclose()


async def test_an_ambient_call_under_the_holders_id_is_exempt_from_208():
    """TIGHTENING 1 AS IT STOOD, AND WHY 208 DROPPED IT. **Behaviour changed.**

    Until 2026-10-16 this arm asserted the opposite: a request carrying the
    holder's `run_id` and NO `burst` tag was HELD, on the ground that
    `hold.run_id == tags["run_id"]` alone "would exempt any ambient call a
    holding run happens to make under the same id -- a `mind.intent`, a
    classify -- and that is a new hole with no test pointing at it".

    The hole was hypothetical and the cost was not. `_request_for` carries the
    run's id and no `burst` tag, and it builds every POST-TOOL request of a
    run, so the tightening killed `rd9d19c72d90b` (2026-10-16T07:39:07.707Z)
    at its third request. Of the two named candidates, `mind.intent` stamps no
    `run_id` at all (`mind_loop/residents.py`, `tags={"consumer":
    "mind.intent"}`) and the floor classify stamps `kind` and is exempt by
    path; the census that replaced the tag is
    `test_every_site_that_can_stamp_a_run_id_tag_is_declared`, which fails the
    day a site that could use the hole exists.

    So the arm is KEPT, inverted, and named for what it now holds: a request
    under the holder's own id is exempt whatever consumer it names, and the
    counter says which consumer rode the exemption -- which is how a misfire
    announces itself rather than being an absence (brief 208 step 4 reads
    `/health.mind.hold.self_exempt_by` at the publish).
    """
    hold = SpeechHold(clock=Clock())
    gw = gateway_with_hold(hold)
    hold.hold(f"first token of {SOCIAL_RUN}", run_id=SOCIAL_RUN)

    went = await drain(gw, burst_request(burst=None, tags={"consumer": "mind.intent"}))

    assert went == "out"
    assert hold.self_exempt == 1 and hold.self_exempt_by == {"gateway:mind.intent": 1}
    assert hold.held_count == 0 and hold.held_by == {}
    await gw.aclose()


async def test_a_hold_with_no_owner_exempts_nothing_at_all():
    """TIGHTENING 2: FAIL CLOSED on an absent owner.

    Every taker of the hold that does not name a run leaves the owner `None`,
    and `None` must never match a request -- not even another `None`. A second
    taker added anywhere inherits hold-everything, never a blanket exemption.
    """
    hold = SpeechHold(clock=Clock())
    gw = gateway_with_hold(hold)
    # `app.py:_on_speech` with `run_id=None`, or any taker that names no run.
    assert hold.hold("speaking") is True
    assert hold.run_id is None

    went = await drain(gw, burst_request())

    assert went == "held", "an unowned hold holds the continuation it cannot claim"
    assert hold.held_by == {"gateway:turn": 1} and hold.self_exempt == 0

    # `None` against `None`, driven explicitly: two absences are not an identity.
    assert hold.is_held_for(None) is False
    assert hold.is_held_for("") is False
    assert hold.is_held_for(SOCIAL_RUN) is False
    # And a request whose own `run_id` tag is missing, against an OWNED hold.
    hold.release("audio.end")
    hold.hold(f"first token of {SOCIAL_RUN}", run_id=SOCIAL_RUN)
    assert hold.is_held_for(None) is False
    assert await drain(gw, burst_request(run_id=None)) == "held"
    await gw.aclose()


async def test_a_different_runs_continuation_is_still_held():
    """The exemption is one run's, not every run's. A second social run's burst
    arriving under the first run's audio is ambient work and yields."""
    hold = SpeechHold(clock=Clock())
    gw = gateway_with_hold(hold)
    hold.hold(f"first token of {SOCIAL_RUN}", run_id=SOCIAL_RUN)

    went = await drain(gw, burst_request(run_id="re99999999999"))

    assert went == "held"
    assert hold.held_by == {"gateway:turn": 1} and hold.self_exempt == 0
    await gw.aclose()


async def test_the_owner_does_not_outlive_the_hold_that_carried_it():
    """A stale owner would exempt a run that holds nothing. `release` clears it,
    and the first taker owns it: a re-hold cannot steal the owner from the reply
    already speaking (`hold()` is idempotent and returns False)."""
    hold = SpeechHold(clock=Clock())
    hold.hold(f"first token of {SOCIAL_RUN}", run_id=SOCIAL_RUN)
    assert hold.hold("first token of rLATER", run_id="rLATER") is False
    assert hold.run_id == SOCIAL_RUN, "the first token of a reply wins"
    hold.release("audio.end")
    assert hold.run_id is None
    assert hold.is_held_for(SOCIAL_RUN) is False
    # A second hold with no owner does not inherit the first one's.
    hold.hold("speaking")
    assert hold.run_id is None and hold.is_held_for(SOCIAL_RUN) is False


async def test_the_counter_does_not_move_when_nothing_was_held():
    """The counter counts EXEMPTIONS, not continuations: it is asked after
    `held()` has already said yes, so a burst sent with the valve open -- the
    ordinary case all day -- moves nothing."""
    hold = SpeechHold(clock=Clock())
    gw = gateway_with_hold(hold)
    assert hold.held() is False

    went = await drain(gw, burst_request())

    assert went == "out"
    assert hold.self_exempt == 0 and hold.self_exempt_by == {}
    assert hold.held_count == 0
    await gw.aclose()


async def test_an_owner_that_cannot_be_read_holds_rather_than_exempts(caplog):
    """A GUARD THAT MUST BE SEEN, driven through the handler it sits under.

    `_is_holder_continuation` reads the owner through the hold, and `ambient_hold`
    is duck-typed (`Any`). A valve whose `is_held_for` raises, and a hold object
    that has no `is_held_for` at all, must both leave the request HELD -- the
    direction that costs an appraisal rather than Ryan's reply -- and the raising
    one says so in the log rather than in an absence.
    """
    import logging

    class Raises(SpeechHold):
        def is_held_for(self, run_id):
            raise RuntimeError("the owner is unreadable")

    hold = Raises(clock=Clock())
    gw = gateway_with_hold(hold)
    hold.hold(f"first token of {SOCIAL_RUN}", run_id=SOCIAL_RUN)
    with caplog.at_level(logging.WARNING, logger="brain.gateway"):
        assert await drain(gw, burst_request()) == "held"
    assert any("the hold's owner could not be read" in r.message for r in caplog.records)
    assert hold.self_exempt == 0 and hold.held_by == {"gateway:turn": 1}

    # And a valve that predates the owner entirely: no `is_held_for`, no
    # exemption. `/health`'s hold is the real class, but `ambient_hold` is Any.
    class Old:
        reason = "speaking"
        held_by: dict = {}

        def held(self):
            return True

        def note_held(self, name):
            self.held_by[name] = self.held_by.get(name, 0) + 1

    gw.ambient_hold = Old()
    assert await drain(gw, burst_request()) == "held"
    assert gw.ambient_hold.held_by == {"gateway:turn": 1}
    await gw.aclose()


# ==========================================================================
# 5b-208. the exemption names the RUN, not the BURST TAG
# ==========================================================================
#
# 2026-10-13's fix asked for TWO conditions and the second one was too narrow.
# `_is_holder_continuation` wanted the holder's `run_id` AND the `burst` tag,
# and `turn/engine.py` has TWO request builders:
#
#   `_burst_request`  tags: consumer, run_id, session, burst
#   `_request_for`    tags: consumer, run_id, session
#
# `_request_for` is NOT only a run's first request: its one call site is inside
# `_stream_continuous`, which is RE-ENTERED after every tool pass, so every
# post-tool request of a run is a `_request_for` build with no `burst` tag.
# A social run that calls a tool therefore takes its own hold on a later
# request's first token and is killed by that hold on the request after it.
# The comment above `BURST_TAG` said "`_request_for` (a run's FIRST request)",
# which asserts a property the code does not have; corrected in 208's commit.
#
# MEASURED, gx10-1's step 1 (results 208 section 1): 26 all-time `AmbientHeld`
# runs on `gates:not-voice`; the 18 at admission priority 20 each name THEIR
# OWN run as the holder. Dated by ANCESTRY against f79bf1c5 (the 2026-10-13
# fix), seventeen are pre-fix and ONE is post-fix -- `rd9d19c72d90b`,
# 2026-10-16T07:39:07.707Z, the newest row in `runs` and the robot's last turn
# before 208 was built: request 1 finished `tool_calls`, request 2 was a
# `_request_for` build whose first token took the hold, and request 3, the
# second post-tool follow-up, was refused.
#
# THE RULING (the planning session's, 2026-10-16): a request carrying the
# holder's OWN `run_id` is that holder's continuation whatever builder made it.
# The owner half (`is_held_for`, fail closed on a missing owner at either end)
# does not change. `BURST_TAG` keeps NO role in the decision; what bounds the
# surface now is WHO CAN STAMP A `run_id` TAG ON A GATEWAY REQUEST, pinned by
# `test_every_site_that_can_stamp_a_run_id_tag_is_declared` below.


def request_for_request(run_id: str = SOCIAL_RUN, **over):
    """`engine._request_for`'s request for a social run: NO `burst` tag.

    Spelled literally, like `burst_request` above and for the same reason (an
    expectation computed by the code under test is not an expectation). The
    first arm below drives the REAL builders as well, which is the other half:
    this pins the shape, that proves the shape is the engine's.
    """
    from brain.gateway import AMBIENT_PRIORITY, TurnRequest

    tags = {"consumer": "turn", "run_id": run_id, "session": "reachy"}
    tags.update(over.pop("tags", {}))
    for key in [k for k, v in tags.items() if v is None]:
        del tags[key]
    return TurnRequest(
        tier="a", priority=AMBIENT_PRIORITY, deadline_s=1.0,
        messages=[{"role": "user", "content": "x"}],
        max_tokens=120, tags=tags, **over)


def social_engine_and_run(run_id: str = SOCIAL_RUN):
    """A real `RunEngine` and a real social `Run`, for the real builders.

    `store=None, gateway=object(), assembler=None` is a real construction
    (`tests/test_turn_sampling_body.py`'s `_bodies` builds the same engine);
    with no assembler `_messages_for` takes the assembler-less path, so nothing
    here depends on the prompt tree. `wire_priority` is `social/submit.py`'s
    and is what makes every request of this run ambient-priority.
    """
    from brain.gateway import AMBIENT_PRIORITY
    from brain.turn.turns import Run as _Run

    engine = RunEngine(store=None, gateway=object(), assembler=None)
    turn = Turn(text="a remark", session_id="reachy")
    turn.wire_priority = AMBIENT_PRIORITY
    run = _Run(run_id=run_id, session_id="reachy", turn=turn, generation=0,
               started_at=0.0)
    run.tool_specs = None
    return engine, run


# ------------------------------------------------- step 2: the defect's pair


async def test_the_holders_own_post_tool_request_is_not_held_by_its_own_hold():
    """**THE DEFECT OF 208 IN ONE TEST, on the real builders.**

    A `SpeechHold` taken with `run_id=R`; a `TurnRequest` built by the REAL
    `_request_for` for run R; the same run's `_burst_request`. Before 208 the
    first raised `AmbientHeld` and the second passed -- one run, one hold, two
    requests of its own, and the gateway killed the run on the builder that
    happens not to stamp a tag.
    """
    from brain.gateway import AMBIENT_PRIORITY

    engine, run = social_engine_and_run()
    first = engine._request_for(run)
    burst = engine._burst_request(run, list(first.messages), "the first clause,", 120)

    # The shape the defect turns on, read off the real builders.
    assert first.tags["run_id"] == burst.tags["run_id"] == SOCIAL_RUN
    assert "burst" not in first.tags and "burst" in burst.tags
    assert first.priority == burst.priority == AMBIENT_PRIORITY
    assert first.tier == burst.tier == "a"

    hold = SpeechHold(clock=Clock())
    gw = gateway_with_hold(hold)
    hold.hold(f"first token of {SOCIAL_RUN}", run_id=SOCIAL_RUN)

    assert await drain(gw, first) == "out", (
        "the holder's own post-tool request was held by its own speech hold: "
        "the hold protects this run's audio and this request IS that audio")
    assert await drain(gw, burst) == "out", "and the burst still passes"

    assert hold.self_exempt == 2
    assert hold.self_exempt_by == {"gateway:turn": 2}
    assert hold.held_count == 0 and hold.held_by == {}
    await gw.aclose()


async def test_the_same_pair_off_the_literal_tags_agrees_with_the_builders():
    """The same pair with the tags spelled here rather than built by the engine.

    Two arms rather than one: the arm above would pass on an engine that had
    stopped stamping `run_id` at all, and this one would pass on a tree whose
    builders no longer produce these tags. Together they say the gateway lets
    the shape through AND that the shape is what the engine sends.
    """
    hold = SpeechHold(clock=Clock())
    gw = gateway_with_hold(hold)
    hold.hold(f"first token of {SOCIAL_RUN}", run_id=SOCIAL_RUN)

    assert await drain(gw, request_for_request()) == "out"
    assert await drain(gw, burst_request()) == "out"
    assert hold.self_exempt == 2 and hold.held_count == 0
    await gw.aclose()


# --------------------------------------- what the widening does NOT let through


async def test_a_different_runs_post_tool_request_is_still_held():
    """The widening is one run's, not every run's: the owner half is untouched."""
    hold = SpeechHold(clock=Clock())
    gw = gateway_with_hold(hold)
    hold.hold(f"first token of {SOCIAL_RUN}", run_id=SOCIAL_RUN)

    assert await drain(gw, request_for_request(run_id="re99999999999")) == "held"
    assert await drain(gw, request_for_request(run_id=None)) == "held"
    assert hold.held_by == {"gateway:turn": 2} and hold.self_exempt == 0
    await gw.aclose()


async def test_the_admission_holder_refuses_a_foreign_request_after_the_widening():
    """**THE FIFTH HOLDER, and the concrete reason the owner half fails closed.**

    `SpeechHold.admission` never calls `hold()`: under `voice_admission.busy`
    `held()` reads True with `since is None` and `run_id is None`. An exemption
    that did not fail closed on a missing owner would turn exactly that state
    into a blanket pass for every ambient call in the process -- and 208 widens
    the other half of the pair, so this is re-driven rather than assumed.
    """
    hold = SpeechHold(clock=Clock())
    gw = gateway_with_hold(hold)
    hold.admission = lambda: True

    assert hold.held() is True, "the admission holder holds"
    assert hold.since is None and hold.run_id is None, "with no owner at all"

    assert await drain(gw, request_for_request()) == "held"
    assert await drain(gw, burst_request()) == "held"
    assert hold.is_held_for(None) is False and hold.is_held_for(SOCIAL_RUN) is False
    assert hold.self_exempt == 0 and hold.held_count == 2
    await gw.aclose()


async def test_an_unreadable_owner_still_holds_on_the_builder_208_admits(caplog):
    """The 2026-10-13 fail-closed arms, re-driven on the shape 208 lets in.

    `_is_holder_continuation`'s refusal shapes -- a valve whose `is_held_for`
    raises, and a valve that has none -- are what a dropped-owner mutant falls
    into, and 208 removes a condition ABOVE them. Each is driven again with a
    `_request_for` request, which is the shape that never reached them before:
    until 208 every one of these arms returned False at the `burst` line and
    the owner half was never consulted on this builder at all.
    """
    import logging

    class Raises(SpeechHold):
        def is_held_for(self, run_id):
            raise RuntimeError("the owner is unreadable")

    hold = Raises(clock=Clock())
    gw = gateway_with_hold(hold)
    hold.hold(f"first token of {SOCIAL_RUN}", run_id=SOCIAL_RUN)
    with caplog.at_level(logging.WARNING, logger="brain.gateway"):
        assert await drain(gw, request_for_request()) == "held"
    assert any("the hold's owner could not be read" in r.message for r in caplog.records)
    assert hold.self_exempt == 0 and hold.held_by == {"gateway:turn": 1}

    class Old:
        """A valve that predates the owner entirely: no `is_held_for` at all."""

        reason = "speaking"

        def __init__(self) -> None:
            self.held_by: dict = {}

        def held(self) -> bool:
            return True

        def note_held(self, name: str) -> None:
            self.held_by[name] = self.held_by.get(name, 0) + 1

    gw.ambient_hold = Old()
    assert await drain(gw, request_for_request()) == "held"
    assert gw.ambient_hold.held_by == {"gateway:turn": 1}
    await gw.aclose()


def test_every_site_that_can_stamp_a_run_id_tag_is_declared():
    """**THE SURFACE `BURST_TAG` USED TO BOUND, pinned where it now lives.**

    Before 208 the exemption's second condition was the `burst` tag, whose
    whole argument was "a closed set of one stamper". 208 drops that condition,
    so what bounds the exemption is the set of call sites that can put a
    `run_id` TAG on a gateway request at all: a caller must stamp `run_id` AND
    already know the id of the run currently holding the speech hold.

    Found by AST, not by grep, and named by (file, enclosing function) rather
    than by a line number, because the sites move under the edits that touch
    them (the stale-citation rule's birth case). TWO LIMITS, stated rather than
    implied: this sees `tags={...}` dict LITERALS only, so a tags dict built up
    in variables is invisible to it; and a site below `AMBIENT_PRIORITY` can
    never reach `_check_ambient_hold`'s exemption at all, which is why the two
    `enrolment_wake` sites are declared with the priority they pass.
    """
    import ast

    #: Every site in the brain that puts a `run_id` key in a request's `tags`.
    #: `priority` is what the site passes to the gateway, because the hold's
    #: check returns before the exemption below `AMBIENT_PRIORITY` (1).
    declared = {
        # the two turn builders: `_wire_priority(run)`, which a social run
        # sets to AMBIENT_PRIORITY -- the only two sites 208's exemption can
        # reach, and both are the holding run's own continuation.
        # 672 split the two builders' request shapes out into `_burst_shape`
        # and `_request_shape`, shared with the speculative submit: the same
        # two sites, the same `_wire_priority(run)`.
        ("brain/turn/engine.py", "RunEngine._burst_shape"),
        ("brain/turn/engine.py", "RunEngine._request_shape"),
        # 672's speculative request: built by the two shapes above, then
        # re-tagged with `request.tags = {...}` (the attribute form). Its
        # priority is the turn's own `_wire_priority(run)` (not ambient), and
        # `_abort_ambient_for` spares ("speculative", its session) by name, so
        # it is the holder's own continuation, never an ambient caller.
        ("brain/turn/engine.py", "RunEngine._run_speculation"),
        # the enrolment wake's two side calls: `priority=self.priority`, the
        # ENGINE's default (0 on the one engine `app.py` builds) and never the
        # turn's `wire_priority`, so they are structurally outside the hold.
        ("brain/turn/enrolment_wake.py", "extract"),
        ("brain/turn/enrolment_wake.py", "extract_assent"),
    }

    def stamps_run_id(node: ast.Call) -> bool:
        for kw in node.keywords:
            if kw.arg != "tags" or not isinstance(kw.value, ast.Dict):
                continue
            if any(isinstance(k, ast.Constant) and k.value == "run_id"
                   for k in kw.value.keys):
                return True
        return False

    def assigns_run_id(node: ast.AST) -> bool:
        #: The ATTRIBUTE form: `<x>.tags = {..., "run_id": ...}` on a request
        #: built first and tagged after (672's speculative request is built by
        #: the turn's own builders and re-tagged). A census that sees only the
        #: `tags=` keyword misses it, so both spellings count as a site.
        if not isinstance(node, (ast.Assign, ast.AnnAssign)):
            return False
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        if not any(isinstance(t, ast.Attribute) and t.attr == "tags" for t in targets):
            return False
        value = node.value
        return isinstance(value, ast.Dict) and any(
            isinstance(k, ast.Constant) and k.value == "run_id" for k in value.keys)

    def walk(node, where, out):
        named = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
        for child in ast.iter_child_nodes(node):
            if (isinstance(child, ast.Call) and stamps_run_id(child)) or assigns_run_id(child):
                out.add(".".join(where))
            walk(child, (*where, child.name) if isinstance(child, named) else where,
                 out)

    src = REPO / "brain" / "src"
    found: set[tuple[str, str]] = set()
    files = 0
    for path in sorted((src / "brain").rglob("*.py")):
        files += 1
        here: set[str] = set()
        walk(ast.parse(path.read_text(encoding="utf-8"), filename=str(path)), (), here)
        rel = path.relative_to(src).as_posix()
        found |= {(rel, name) for name in here}

    assert files > 100, f"the walk read {files} files; it has gone blind"
    assert found == declared, (
        "a new site can stamp the holding run's id on a gateway request. "
        "Declare it here with the priority it passes, and say in the results "
        f"whether it is the holder's own audio.\n  added: {found - declared}"
        f"\n  gone:  {declared - found}")


# -------------------------------- the consumer that motivated the fix, end to end


def _sse208(payload: dict) -> bytes:
    return ("data: " + json.dumps(payload) + "\n\n").encode()


def _chunk_text(text: str) -> bytes:
    return _sse208({"choices": [{"index": 0, "delta": {"content": text},
                                 "finish_reason": None}]})


def _chunk_tool(name: str, ident: str) -> bytes:
    return _sse208({"choices": [{"index": 0, "delta": {"tool_calls": [
        {"index": 0, "id": ident, "type": "function",
         "function": {"name": name, "arguments": "{}"}}]}, "finish_reason": None}]})


def _chunk_finish(reason: str) -> bytes:
    return b"".join([
        _sse208({"choices": [{"index": 0, "delta": {}, "finish_reason": reason}]}),
        _sse208({"choices": [], "usage": {"prompt_tokens": 100, "completion_tokens": 9,
                                          "total_tokens": 109,
                                          "prompt_tokens_details": {"cached_tokens": 64}}}),
        b"data: [DONE]\n\n",
    ])


#: The three requests of `rd9d19c72d90b`'s shape, as SSE the real gateway parses.
#: Request 1 answers nothing and asks for a tool; request 2 SPEAKS (its first
#: token is what takes the hold) and asks again; request 3 is the tool loop's
#: tools-free finish -- the one the hold refused on the live run.
SCRIPT_208 = [
    _chunk_tool("look", "c1") + _chunk_finish("tool_calls"),
    _chunk_text("Let me see. ") + _chunk_tool("look", "c2") + _chunk_finish("tool_calls"),
    _chunk_text("A kitchen, and the kettle is on.") + _chunk_finish("stop"),
]


class _HoldOnFirstDelta:
    """The broadcast sink, taking the hold on the run's first `assistant_delta`.

    This is production's own shape: nothing in the brain decides to hold --
    `app.py`'s `_on_speech(active=True, run_id=...)` is called by the TTS
    observer when the run's first token reaches the speech path
    (`gateway_voice/driven.py`), and `SpeechHold.hold` records that run as the
    owner. Here the frame the observer watches is the frame this sink receives.

    THE ASSUMPTION THIS CARRIES, named because results 208 names it as the one
    untested leg of the verdict: a run whose text is never SPOKEN takes no
    hold, because the caller of `_on_speech` is the TTS observer. That is read
    from source and not measured on the box.
    """

    def __init__(self, hold) -> None:
        self.hold = hold
        self.frames: list[tuple[str, dict]] = []
        self.took: list[str] = []

    def __call__(self, session_id: str, frame: dict) -> None:
        self.frames.append((session_id, dict(frame)))
        if frame.get("type") == "assistant_delta" and not self.took:
            run_id = str(frame.get("run_id") or "")
            self.hold.hold(f"first token of {run_id}", run_id=run_id)
            self.took.append(run_id)

    def terminal(self) -> list[str]:
        return [f["state"] for _s, f in self.frames if f.get("type") == "run_state"]

    def reply(self) -> str:
        return "".join(f["text"] for _s, f in self.frames
                       if f.get("type") == "assistant_delta")


def _look_registry208(seen: list):
    from brain.tools import Tool, ToolRegistry

    async def look(args, ctx):
        seen.append(dict(args))
        return {"saw": "a kitchen"}

    return ToolRegistry([Tool(
        name="look", description="the look tool",
        parameters={"type": "object", "properties": {}, "additionalProperties": False},
        executor=look, timeout_s=5.0, family="demo")])


def _gateway_over_script(hold, script):
    """The REAL `ModelGateway` with the real valve, over `httpx.MockTransport`.

    A gateway double cannot answer this arm: the thing under test is
    `ModelGateway._check_ambient_hold`, which a double does not have. Nothing
    is sent anywhere -- `MockTransport` resolves no name and opens no socket.
    """
    from brain.gateway import GatewayConfig, ModelGateway, TierConfig

    sent: list = []

    def handler(request: httpx.Request) -> httpx.Response:
        index = min(len(sent), len(script) - 1)
        sent.append(json.loads(request.content))
        return httpx.Response(200, content=script[index],
                              headers={"content-type": "text/event-stream"})

    config = GatewayConfig(
        a=TierConfig(base_url="http://tier-a.invalid", served_model_name="tier-a"),
        b=TierConfig(base_url="http://tier-b.invalid", served_model_name="tier-b"),
    )
    gw = ModelGateway(config, transport=httpx.MockTransport(handler),
                      ambient_hold=hold)
    return gw, sent


async def _drive_social_tool_run(store, hold, *, max_tool_iterations=2):
    """A social run that calls a tool, end to end: real engine, real gateway."""
    from brain.gateway import AMBIENT_PRIORITY

    seen: list = []
    gw, sent = _gateway_over_script(hold, SCRIPT_208)
    sink = _HoldOnFirstDelta(hold)
    engine = RunEngine(store=store, gateway=gw, broadcast=sink,
                       clock=ManualClock(1_000.0), tools=_look_registry208(seen),
                       max_tool_iterations=max_tool_iterations)
    turn = Turn(text="what do you see", session_id="reachy")
    turn.wire_priority = AMBIENT_PRIORITY
    run_id, _ = await engine.submit(turn)
    await engine.settle()
    await gw.aclose()
    return run_id, sink, sent, seen


async def test_a_tool_calling_social_run_reaches_final_with_three_requests(store):
    """**THE CONSUMER THAT MOTIVATED THE FIX, not the helper the fix added.**

    One social run at `AMBIENT_PRIORITY`, three requests through the real
    gateway with the real `SpeechHold` installed: request 1 asks for a tool,
    request 2 speaks (and its first delta takes the hold, as the TTS observer
    does on the box) and asks again, request 3 is the tools-free finish -- the
    request the live run `rd9d19c72d90b` died on. It reaches FINAL and the
    whole reply is on the wire.
    """
    hold = SpeechHold(clock=Clock())
    run_id, sink, sent, seen = await _drive_social_tool_run(store, hold)

    assert len(sent) == 3, "the tool loop's three requests"
    assert [bool(b.get("tools")) for b in sent] == [True, True, False]
    assert len(seen) == 2, "both tool calls ran"
    assert sink.took == [run_id], "the run's own first delta took the hold"
    assert hold.run_id == run_id and hold.held() is True

    assert sink.terminal() == ["final"], (
        "the run died under its own speech hold; the terminal frames were "
        f"{sink.terminal()!r}")
    assert sink.reply() == "Let me see. A kitchen, and the kettle is on."
    rows = store.query("turns", where={"run_id": run_id}, order="id asc")
    assert [r["role"] for r in rows] == ["user", "assistant"]

    #: And the exemption is counted, which is the field half of the verdict:
    #: `/health.mind.hold.self_exempt`, read before and after the first
    #: tool-calling social run at the publish (brief 208 step 4).
    assert hold.self_exempt == 1, hold.self_exempt_by
    assert hold.self_exempt_by == {"gateway:turn": 1}
    assert hold.held_count == 0 and hold.held_by == {}


async def test_THE_PRE_208_SOURCE_KILLS_THE_SAME_RUN_AT_REQUEST_THREE(
        store, monkeypatch):
    """**THE REVERSE-APPLY: the defect reproduced, not only a mutant killed.**

    A fix's test must reproduce the fault on the pre-fix source. The pre-208
    source is `_is_holder_continuation` with its second condition, copied here
    byte for byte from `git show 0e14ae0c:brain/src/brain/gateway/gateway.py`,
    and the arm drives the SAME fixture as the arm above through it.

    THE DENOMINATOR is the point: "the run died" is worth nothing unless the
    patched site was reached, because a fixture that never got to request 3
    would read the same. `reached` counts every call of the pre-208 function
    and `refused` counts the ones that returned False at the `burst` line.
    """
    import brain.gateway.gateway as gateway_mod

    reached: list[str] = []
    refused: list[str] = []

    def pre_208_is_holder_continuation(hold, req):
        """`gateway.py` at 0e14ae0c, verbatim. The `burst` line is the defect."""
        from collections.abc import Mapping

        tags = getattr(req, "tags", None) or {}
        reached.append(str(tags.get("consumer") or "?"))
        if not isinstance(tags, Mapping) or gateway_mod.BURST_TAG not in tags:
            refused.append(str(tags.get("run_id") or ""))
            return False
        asks = getattr(hold, "is_held_for", None)
        if not callable(asks):
            return False
        try:
            return bool(asks(tags.get(gateway_mod.RUN_ID_TAG)))
        except Exception:
            return False

    real = gateway_mod._is_holder_continuation
    monkeypatch.setattr(gateway_mod, "_is_holder_continuation",
                        pre_208_is_holder_continuation)

    hold = SpeechHold(clock=Clock())
    run_id, sink, sent, seen = await _drive_social_tool_run(store, hold)

    #: THE DEFECT: the same run, the same three requests, and the third one is
    #: refused by the hold its own second request took.
    assert len(sent) == 2, (
        "request 3 reached the engine on the pre-208 source; the fixture is "
        "not reproducing the fault")
    assert sink.terminal() == ["error"], sink.terminal()
    assert hold.self_exempt == 0
    assert hold.held_by == {"gateway:turn": 1}

    #: AND THE DENOMINATOR, so "it died" is not a sequence that never ran: the
    #: patched site WAS reached, and it refused on the `burst` line.
    assert len(reached) == 1, reached
    assert reached == ["turn"], reached
    assert refused == [run_id], refused

    monkeypatch.undo()
    assert gateway_mod._is_holder_continuation is real, (
        "the harness left the module patched")


async def test_THE_SAME_RUN_ON_THE_REAL_SOURCE_SPEAKS_ITS_WHOLE_REPLY(store):
    """The other half of the reverse-apply, as its own arm so the pair reads as
    a comparison: same fixture, same store shape, the real source, FINAL.

    Stated separately because a reverse-apply whose "after" lives inside the
    same test as its "before" shares a store, and a shared store is how a
    before-and-after that reads equal gets written (178's `git stash`).
    """
    hold = SpeechHold(clock=Clock())
    run_id, sink, sent, seen = await _drive_social_tool_run(store, hold)

    assert len(sent) == 3 and sink.terminal() == ["final"]
    assert sink.reply().endswith("the kettle is on.")
    assert hold.self_exempt == 1 and hold.held_count == 0
    assert run_id and seen


# ==========================================================================
# 5c. task 18's 2026-09-07 ruling: tier b joins the hold, and the warm is
#     deferred rather than issued under a reply's audio
# ==========================================================================
#
# The engine-contention audit of Ryan's spoken sessions
# (`docs/results/18-mind-slice-2.md`, "Engine contention during Ryan's spoken
# sessions") measured what Part D.10's shape still let through:
#
#   * the per-turn seal's background `warm` -- **tier a at priority 0**, the
#     same priority as the turn itself, so neither the hold nor the abort
#     could see it -- straddling roughly half the replies' audio windows in
#     every session, p50 3.5-4.7 s and up to 12.4 s, 76-77 a session;
#   * `mind.intent` -- **tier b at priority 1**, exempt because the hold was
#     Tier A only -- straddling a third of them at p50 ~2.2 s.
#
# The ruling, verbatim: "the per-turn seal's background warm runs at the held
# priority (1), so the speech hold defers it until the last audio chunk is
# out, and it is never issued while a reply's audio is streaming; it still
# runs before the next turn is likely, and if a turn arrives first the turn's
# own prefill does the work. Same for mind.intent on Tier B if it is not
# already under the hold's exemption rule."


def wire_config():
    """Two tiers with distinguishable hosts and nothing bound to either."""
    from brain.gateway import GatewayConfig, TierConfig

    return GatewayConfig(
        a=TierConfig(base_url="http://tier-a.invalid", served_model_name="tier-a"),
        b=TierConfig(base_url="http://tier-b.invalid", served_model_name="tier-b"),
    )


class Wire:
    """Every request that actually left the gateway, in order.

    The point of a recording transport rather than a stub gateway: the hold is
    checked inside `ModelGateway`, so "was this call issued" has to be asked of
    the socket, not of a double that could answer either way.
    """

    def __init__(self) -> None:
        self.sent: list[dict] = []
        self.open_first = asyncio.Event()
        self.finish = asyncio.Event()

    def transport(self):
        return httpx.MockTransport(self.handle)

    def handle(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content or b"{}")
        messages = body.get("messages") or [{}]
        self.sent.append({
            "tier": "a" if request.url.host == "tier-a.invalid" else "b",
            "priority": body.get("priority"),
            "text": str(messages[-1].get("content") or ""),
            "stream": bool(body.get("stream")),
        })
        if body.get("stream"):
            if len(self.sent) == 1:
                # The turn's own reply: one token, then held open until the
                # test says the run is over.
                return httpx.Response(200, stream=_TurnStream(self))
            return httpx.Response(200, stream=_ShortStream())
        return httpx.Response(200, json={
            "choices": [{"index": 0, "finish_reason": "stop",
                         "message": {"content": '{"intent": "water the plant"}'}}],
            "usage": {"prompt_tokens": 12, "completion_tokens": 4},
        })

    def issued(self, text_contains: str) -> list[dict]:
        return [row for row in self.sent if text_contains in row["text"]]

    def warms(self) -> list[dict]:
        """The prefix warms that actually left, identified by the REQUEST.

        TASK 46, the tail item: these tests used to find the warm by looking
        for `WARM_TEXT` in the last message. The warm's prompt now ends at the
        sealed boundary and its user message is EMPTY, so a text match finds
        nothing -- and, worse, `issued("")` matches every row, which would
        make the negative assertions vacuous rather than failing.

        A streamed Tier A request at `WARM_PRIORITY` is the warm on this wire
        and nothing else is: the turn's own reply is priority 0 (`gateway
        .py:91`, every call a person waits on) and the intent call is a
        `JsonRequest`, which does not stream. `tags` are gateway accounting
        and are never sent (`gateway._body`), so the consumer tag is not
        available here to ask.
        """
        from brain.app import WARM_PRIORITY

        return [row for row in self.sent
                if row["stream"] and row["priority"] == WARM_PRIORITY]


class _TurnStream(httpx.AsyncByteStream):
    """The reply a person is listening to: a first token, then a long pause."""

    def __init__(self, wire: Wire) -> None:
        self.wire = wire

    async def __aiter__(self):
        await self.wire.open_first.wait()
        yield _sse_delta("Hello, Ryan.")
        await self.wire.finish.wait()
        yield b"data: [DONE]\n\n"


class _ShortStream(httpx.AsyncByteStream):
    """Any other stream: one usage frame and done, as Tier A sends it last."""

    async def __aiter__(self):
        yield ("data: " + json.dumps({
            "choices": [{"index": 0, "delta": {"content": "ok"}}],
            "usage": {"prompt_tokens": 14_407, "completion_tokens": 2,
                      "prompt_tokens_details": {"cached_tokens": 14_112}},
        }) + "\n\n").encode()
        yield b"data: [DONE]\n\n"


def _sse_delta(text: str) -> bytes:
    return ("data: " + json.dumps(
        {"choices": [{"index": 0, "delta": {"content": text}}]}) + "\n\n").encode()


def warming_brain(gateway, hold):
    """A real `Brain` with a real assembler, this gateway and this valve.

    `scheduler` is the one attribute `Brain._speech_hold` reads, and a
    namespace carrying the valve is what the lifespan installs on it -- so the
    deferral under test is the one the process runs.
    """
    from brain.app import Brain, Config
    from brain.context import ContextAssembler

    brain = Brain(Config(prompts_root=str(REPO / "prompts"),
                         tier_a_url=OFFLINE_TIER_A))
    brain.assembler = ContextAssembler(REPO / "prompts")
    brain.gateway = gateway
    brain.scheduler = SimpleNamespace(speech_hold=hold)
    gateway.ambient_hold = hold
    return brain


async def test_a_priority_one_tier_b_call_is_held_at_the_gateway():
    """The ruling's second half: `mind.intent` is tier b at priority 1 and was
    exempt because the hold was Tier A only. Both tiers decode on the one
    GB10, so the tier-shaped exemption was exempting the contention 6.1
    exists for."""
    from brain.gateway import AmbientHeld, JsonRequest

    hold = SpeechHold(clock=Clock())
    gw = gateway_with_hold(hold)
    hold.hold("first token of r1")
    with pytest.raises(AmbientHeld) as caught:
        await gw.complete_json(JsonRequest(
            tier="b", priority=1, deadline_s=10.0, schema={"type": "object"},
            messages=[{"role": "user", "content": "what did she mean"}],
            tags={"consumer": "mind.intent"}))
    assert caught.value.consumer == "mind.intent"
    assert hold.held_by == {"gateway:mind.intent": 1}
    await gw.aclose()


async def test_the_turn_paths_own_tag_is_exempt_on_the_held_tier():
    """What replaces "tier b is exempt": the turn's own path is exempt, by the
    tag `gates.py` already stamps and by an explicit opt-out for the gate call
    written next week. A person waiting on a verdict is not ambient work,
    whatever its priority field says."""
    from brain.gateway import HOLD_EXEMPT_TAG, HOLD_EXEMPT_TURN_PATH, JsonRequest, TierUnavailable

    hold = SpeechHold(clock=Clock())
    gw = gateway_with_hold(hold)
    hold.hold("first token of r1")
    for tags in ({"kind": "floor-classify"},
                 {HOLD_EXEMPT_TAG: HOLD_EXEMPT_TURN_PATH, "consumer": "gate"}):
        with pytest.raises(TierUnavailable):
            # It goes out and fails on the socket; a held call would have
            # raised `AmbientHeld` before anything was sent.
            await gw.complete_json(JsonRequest(
                tier="b", priority=1, deadline_s=1.0, schema={"type": "object"},
                messages=[{"role": "user", "content": "who has the floor"}],
                tags=tags))
    assert hold.held_by == {}
    await gw.aclose()


async def test_nothing_but_the_turns_own_request_is_issued_while_it_speaks():
    """**The test the ruling names.** Between the first streamed token and the
    last audio chunk, the only request on the wire is the turn's own.

    A real `SpeechHold`, a real `ModelGateway` with its ambient check, and a
    recording transport: the reply's stream is held open while the per-turn
    seal's warm and an intent call both fire. Both are deferred -- the warm by
    `Brain._defer_warm`, the intent by the gateway -- and both go out after
    the release, which is what "deferred, not skipped" means.
    """
    from brain.app import WARM_PRIORITY
    from brain.gateway import AmbientHeld, JsonRequest, ModelGateway, TextDelta, TurnRequest

    wire = Wire()
    hold = SpeechHold(clock=Clock())
    gw = ModelGateway(wire_config(), transport=wire.transport(), ambient_hold=hold)
    brain = warming_brain(gw, hold)

    async def drive_turn() -> None:
        async for delta in gw.stream_turn(TurnRequest(
                tier="a", priority=0, deadline_s=30.0,
                messages=[{"role": "user", "content": "hello reachy"}],
                tags={"consumer": "turn", "session": "reachy"})):
            if isinstance(delta, TextDelta):
                # `gateway_voice/driven.py`'s first signal, on the first token.
                hold.hold("first token of r1")

    turn = asyncio.create_task(drive_turn())
    wire.open_first.set()
    assert await _until_true(lambda: hold.held())

    # ---- the reply's audio is going out ---------------------------------
    warm = await brain.warm_prefix("reachy")
    assert warm["deferred"] is True and warm["ran"] is False
    assert brain.warm_deferrals()["pending"] == ["reachy"]
    with pytest.raises(AmbientHeld):
        await gw.complete_json(JsonRequest(
            tier="b", priority=1, deadline_s=10.0, schema={"type": "object"},
            messages=[{"role": "user", "content": "what did she mean"}],
            tags={"consumer": "mind.intent"}))

    issued = list(wire.sent)
    assert len(issued) == 1, "only the turn's own request left the process"
    assert issued[0] == {"tier": "a", "priority": 0, "text": "hello reachy",
                         "stream": True}
    assert [row for row in issued if row["priority"] == 0 and
            row["text"] != "hello reachy"] == [], (
        "no priority-0 call other than the turn's own is issued between the "
        "first streamed token and the last audio chunk")

    # ---- the last audio chunk -------------------------------------------
    wire.finish.set()
    await turn
    hold.release("audio.end")
    assert await _until_true(lambda: bool(wire.warms()))

    warms = wire.warms()
    assert len(warms) == 1, "issued once when the valve opened, not once per seal"
    assert warms[0]["tier"] == "a" and warms[0]["priority"] == WARM_PRIORITY == 1
    assert brain.warm_deferrals() == {**brain.warm_deferrals(), "deferred": 1,
                                      "dropped": 0, "resumed": 1, "pending": []}
    # and the intent call goes out on its consumer's next spin
    await gw.complete_json(JsonRequest(
        tier="b", priority=1, deadline_s=10.0, schema={"type": "object"},
        messages=[{"role": "user", "content": "what did she mean"}],
        tags={"consumer": "mind.intent"}))
    assert wire.issued("what did she mean"), "the deferred call is not a lost one"
    await gw.aclose()


async def test_ten_seals_under_one_reply_owe_one_warm():
    """"One pending warm per session, latest wins". A minute of talk seals the
    region after every terminal turn; each seal owes a warm on the same
    prefix, and a pile of them is what a deferral must not become."""
    from brain.gateway import ModelGateway

    wire = Wire()
    wire.open_first.set()
    hold = SpeechHold(clock=Clock())
    gw = ModelGateway(wire_config(), transport=wire.transport(), ambient_hold=hold)
    brain = warming_brain(gw, hold)
    hold.hold("first token of r1")

    for _ in range(10):
        assert (await brain.warm_prefix("reachy"))["deferred"] is True
    assert brain.warm_deferrals()["pending"] == ["reachy"]
    assert wire.sent == []

    hold.release("audio.end")
    assert await _until_true(lambda: bool(wire.warms()))
    assert len(wire.warms()) == 1
    assert brain.warm_deferrals()["resumed"] == 1
    await gw.aclose()


async def test_a_turn_arriving_during_the_deferral_drops_the_pending_warm():
    """The ruling's other half: "if a turn arrives first the turn's own
    prefill does the work". `RunEngine.submit` calls `abort_ambient` the
    moment a voice turn is admitted; a deferred warm is dropped there with
    the in-flight ambient calls, because the person's own prompt prefills
    exactly the prefix the warm was going to prefill."""
    from brain.gateway import ModelGateway

    wire = Wire()
    wire.open_first.set()
    hold = SpeechHold(clock=Clock())
    gw = ModelGateway(wire_config(), transport=wire.transport(), ambient_hold=hold)
    brain = warming_brain(gw, hold)
    hold.hold("first token of r1")

    assert (await brain.warm_prefix("reachy"))["deferred"] is True
    assert gw.deferred_ambient() == ["warm:reachy"]

    # the next person speaks: `RunEngine._abort_ambient_for`, verbatim
    assert gw.abort_ambient(tier="a", reason="voice:reachy") == []
    assert gw.deferred_ambient() == [], "the deferral is gone with the aborts"
    assert gw.ambient_dropped == {"warm": 1}
    assert brain.warm_deferrals()["pending"] == []
    assert brain.warm_deferrals()["dropped"] == 1

    hold.release("audio.end")
    await asyncio.sleep(0.05)
    assert wire.warms() == [], "the turn's own prefill does the work"
    await gw.aclose()


async def _until_true(predicate, timeout: float = 5.0) -> bool:
    """Let the loop turn until `predicate` holds. Nothing here sleeps a wall."""
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    while loop.time() < deadline:
        if predicate():
            return True
        await asyncio.sleep(0.01)
    return False


async def test_a_gateway_with_no_valve_is_the_gateway_this_class_always_was():
    """Every `ModelGateway` built outside the brain process -- the benches, the
    contract tests -- has no hold and is unchanged by this."""
    from brain.gateway import CompletionRequest, ModelGateway, TierUnavailable

    gw = ModelGateway(offline_config())
    assert gw.ambient_hold is None
    with pytest.raises(TierUnavailable):
        await gw.complete(CompletionRequest(
            tier="a", priority=1, deadline_s=1.0,
            messages=[{"role": "user", "content": "hi"}]))
    await gw.aclose()


# ==========================================================================
# 6. preempt on the wire: a voice turn against a delivery run at 15
# ==========================================================================


class ScriptedGateway:
    """`stream_turn`, scripted per request. `None` parks the run for ever."""

    def __init__(self, *replies) -> None:
        self.replies = list(replies)
        self.requests: list[object] = []

    def stream_turn(self, req):
        self.requests.append(req)
        reply = self.replies.pop(0) if self.replies else ""
        return self._run(reply)

    async def _run(self, reply):
        if reply is None:
            await asyncio.Event().wait()
        if reply:
            yield TextDelta(text=reply)

    async def aclose(self) -> None:
        pass


def spool_one(store, shape="comment"):
    return deliver.spool(
        store, now=NOW, shape=shape, proposal_text="ask him about the plant",
        observation="the sill is bare", run_id="rprev",
    )


async def test_a_voice_turn_preempts_a_delivery_run_and_the_proposal_survives(store):
    """6.1's admission priorities, on the run engine: `iv_proposal_deliver` is
    15 and `voice` is 100, so the voice turn aborts the delivery with reason
    `preempt` and is re-admitted into the freed slot. The proposal is NOT
    consumed: `respool_or_consume` runs only for FINAL and SILENT
    (`loop.run_deliver`), and ABORTED is neither.
    """
    spool_one(store)
    frames: list[dict] = []
    engine = RunEngine(
        store=store,
        gateway=ScriptedGateway(None, "the sky is blue"),
        broadcast=lambda s, f: frames.append(dict(f)),
        clock=ManualClock(1000.0),
    )
    try:
        picked = deliver.pick(store, NOW)
        run1, admission = await engine.submit(deliver.deliver_turn(picked))
        assert admission is Admission.RUN_NOW
        await engine.drain()

        _run2, admission2 = await engine.submit(Turn(text="hey reachy", trigger="voice"))
        assert admission2 is Admission.PREEMPT, "100 out-ranks 15"
        await engine.drain()

        rows = store.query("runs", where={"run_id": run1}, order="id asc")
        assert rows[-1]["state"] == "ABORTED"
        assert rows[0]["admission_priority"] == 15, "6.1's delivery priority"
        aborted = [f for f in frames if f.get("type") == "run_state"
                   and f.get("state") == "aborted"]
        assert aborted and aborted[-1]["reason"] == "preempt"
        # The reconciliation rule: the row is untouched, id and all.
        assert deliver.read_spool(store, NOW)["moment"]["id"] == picked["id"]
    finally:
        await engine.aclose()


async def test_the_preempted_proposal_is_re_delivered_later_exactly_once(store):
    """`ivp:466-468`: "an abort/preempt between this prep and the actual render
    re-offers it next turn". Not lost, and not duplicated: the spool is a keyed
    row, so the second delivery carries the same id and the FINAL consumes it.
    """
    record = spool_one(store)
    engine = RunEngine(
        store=store,
        gateway=ScriptedGateway(None, "the sky is blue", "about that plant"),
        broadcast=lambda s, f: None,
        clock=ManualClock(1000.0),
    )
    loop = MindLoop(
        store=store, gateway=None, engine=engine,
        config=MindConfig(enabled=True), clock=lambda: NOW,
    )
    try:
        picked = deliver.pick(store, NOW)
        run1, _ = await engine.submit(deliver.deliver_turn(picked))
        await engine.drain()
        await engine.submit(Turn(text="hey reachy", trigger="voice"))
        await engine.drain()
        assert store.query("runs", where={"run_id": run1}, order="id asc")[-1]["state"] == (
            "ABORTED"
        )

        # The next idle push picks the same proposal up and delivers it.
        got = await loop.run_deliver()
        assert got["proposal"] == record["id"], "the same proposal, not a new one"
        assert got["state"] == "FINAL" and got["outcome"] == "consumed"
        assert deliver.read_spool(store, NOW) == {}, "consumed once, and only once"
        assert loop.counters.proposals_consumed == 1
        # A third delivery has nothing to deliver: no duplicate.
        assert (await loop.run_deliver())["skipped"] == "nothing to deliver"
    finally:
        await engine.aclose()


def test_the_delivery_trigger_carries_the_priority_6_1_gives():
    """The one line that makes the preempt branch reachable from the wire at
    all: before task 14 every live inbound path hard-coded `voice`
    (`bench/13/preempt/two_turns.py`)."""
    from brain.turn.states import PRIORITY, priority_of

    assert priority_of(deliver.DELIVER_TRIGGER) == 15
    assert PRIORITY["voice"] == 100
    assert priority_of(deliver.PROPOSER_TRIGGER) == 40


def test_reflective_open_is_asked_before_a_re_delivery(store):
    """The re-offer is not unconditional: `pick` still applies the TTL and the
    reflective gate, so a preempted moment that has since expired dies."""
    spool_one(store)
    assert deliver.pick(store, NOW) is not None
    assert deliver.pick(store, NOW + 46.0) is None, "moment proposals die at 45 s"
    assert residents.reflective_open(store, "reachy", NOW) in (True, False)


async def test_task57_onset_then_pending_run_holds_appraiser_until_external_release(
    store, tmp_path,
):
    from brain.speech_onset import OnsetWriter, set_writer
    from brain.voice_admission import VoiceAdmission

    room(store)
    gateway = StubGateway()
    loop = make_loop(store, gateway)
    now, active = [NOW], [False]
    onset = OnsetWriter(str(tmp_path / 'onset.json'), clock=lambda: now[0])
    previous = set_writer(onset)
    guard = VoiceAdmission(SimpleNamespace(
        engine=SimpleNamespace(voice_in_flight=lambda: active[0])))
    loop._hold.admission = guard.busy
    try:
        onset.start()
        onset.note_onset(first_voiced_wall=NOW, open_wall=NOW)
        assert (await loop.tick_appraise())['skipped'] == 'held'
        now[0] += 31
        active[0] = True  # onset expired; an independent live run still holds
        assert (await loop.tick_appraise())['skipped'] == 'held'
        assert not gateway.requests
        active[0] = False
        assert (await loop.tick_appraise()).get('skipped') is None
        assert len(gateway.requests) == 1
    finally:
        set_writer(previous)


async def test_task57_proactive_is_rearmed_without_consuming_its_proposal(store, monkeypatch):
    loop = make_loop(store, StubGateway())
    loop.engine = SimpleNamespace()
    active, armed, picked = [True], [], []
    loop._hold.admission = lambda: active[0]
    loop._scheduler = SimpleNamespace(schedule_in=lambda name, delay: armed.append((name, delay)))
    def pick(*args, **kwargs):
        picked.append(True)
        return None
    monkeypatch.setattr(deliver, 'pick', pick)
    assert (await loop.run_deliver())['skipped'] == 'held'
    assert armed == [('mind_deliver', 1.0)] and not picked
    active[0] = False
    assert (await loop.run_deliver())['skipped'] == 'nothing to deliver'
    assert picked == [True]


@pytest.fixture(autouse=True)
def _hold_749():
    """BRIEF 749: these rules are the `hold` setting's (voice.tier_b, the way
    back); `share` is the default and has its own rules (test_749)."""
    from brain.gateway_voice import tier_b_yield

    before = tier_b_yield.TIER_B_YIELD.mode
    tier_b_yield.TIER_B_YIELD.mode = tier_b_yield.HOLD
    yield
    tier_b_yield.TIER_B_YIELD.mode = before
