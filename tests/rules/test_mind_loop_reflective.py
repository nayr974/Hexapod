"""The nine reflective jobs: the table, the knobs, the phases, the yield.

`docs/rules/mind-inner-voice.md` s1.2 and s1.3, `mind-faculties.md` s10, and
`REWRITE-PLAN.md` 6.4 ("plus one job per reflective faculty"). Nothing here
reaches a model or a clock: the gateway is a stub, the store is a real SQLite
file in `tmp_path`, and every `now` is a number the test chooses.
"""

from __future__ import annotations

import datetime as _dt
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from brain.mind_loop import reflective
from brain.mind_loop.loop import MindConfig, MindLoop
from brain.scheduler.hold import SpeechHold
from brain.store import Store
from mind.common import iso, read_state

from mind import belief, loom, predict, preoccupation, replay, residents, reverie

pytestmark = pytest.mark.asyncio

TZ = ZoneInfo("America/Vancouver")
NOW = _dt.datetime(2026, 9, 7, 12, 0, tzinfo=TZ).timestamp()


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


class StubGateway:
    """`complete_json`, scripted. One reply per call, or one exception."""

    def __init__(self, replies=None, error: Exception | None = None) -> None:
        self.replies = list(replies or [])
        self.error = error
        self.requests: list[Any] = []

    async def complete_json(self, req):
        self.requests.append(req)
        if self.error is not None:
            raise self.error
        return self.replies.pop(0) if self.replies else {}


class FakeScheduler:
    """Just enough of `Scheduler` for `register_jobs` and the re-arms."""

    def __init__(self) -> None:
        self.added: list[tuple[str, Any]] = []
        self.armed: list[tuple[str, float]] = []
        self.ambient: list[str] = []
        self.handlers: dict[str, Any] = {}
        self.speech_hold = SpeechHold()

    def add_job(self, spec, handler=None, *, delay_s=None, now=None):
        self.added.append((spec.name, delay_s))
        self.handlers[spec.name] = handler
        return spec

    def schedule_in(self, name, delay_s, *, now=None):
        self.armed.append((name, float(delay_s)))

    def mark_ambient(self, *names):
        self.ambient.extend(names)


def build(store, *, gateway=None, clock=None, **knobs):
    loop = MindLoop(
        store=store,
        gateway=gateway,
        config=MindConfig(enabled=True),
        clock=clock or (lambda: NOW),
    )
    return reflective.ReflectiveJobs(loop, reflective.ReflectiveConfig(**knobs))


# ------------------------------------------------------------- the table


def test_the_nine_jobs_and_their_shapes():
    """The module's job table. Every one is `quiet` (task 12 Part D): between
    them they fire about 26,000 times a day and `ledger` is never pruned."""
    specs = {s.name: s for s in reflective.JOB_SPECS}
    assert list(specs) == [
        "mind_predict", "mind_loom", "mind_reverie", "mind_replay", "mind_preoccupation",
        "mind_belief", "mind_curiosity_decay", "mind_rest_beats", "mind_writeback",
    ]
    assert all(s.quiet for s in specs.values())
    assert all(s.misfire == "skip" for s in specs.values())
    # `jobs.yaml:169-173`: predict is `*/5`; `IV:2551-2555`: the decay commit
    # is 300 s; `IV:83`: the two "every spin" residents ride the 10 s tick.
    assert specs["mind_predict"].every_s == 300
    assert specs["mind_curiosity_decay"].every_s == 300
    assert specs["mind_rest_beats"].every_s == 10
    assert specs["mind_writeback"].every_s == 10
    # The five faculties are armed, so their phase offsets survive
    # `Scheduler.arm()` (module docstring).
    for name in ("mind_loom", "mind_reverie", "mind_replay", "mind_preoccupation",
                 "mind_belief"):
        assert specs[name].every_s is None and specs[name].cron is None


def test_the_phases_are_the_rules_own_numbers():
    """s10's table: 900/0, 1500/300, 600/150, 1800/450, 900/600."""
    assert reflective.PHASES == {
        "loom": (900.0, 0.0),
        "reverie": (1500.0, 300.0),
        "replay": (600.0, 150.0),
        "preoccupation": (1800.0, 450.0),
        "belief": (900.0, 600.0),
    }
    assert reflective.ARMED == {
        "mind_loom": 0.0, "mind_reverie": 300.0, "mind_replay": 150.0,
        "mind_preoccupation": 450.0, "mind_belief": 600.0,
    }


def test_the_knob_defaults_are_the_recorded_live_values():
    """s10: all five are default-OFF in code, but arch.md s3.9 records Loom,
    Reverie and Preoccupation as having "earned arm-and-fire voice paths"."""
    config = reflective.ReflectiveConfig()
    assert config.enabled == {
        "predict": True, "loom": True, "reverie": True, "replay": False,
        "preoccupation": True, "belief": False,
    }
    assert config.writebacks == {"loom": True, "reverie": True, "preoccupation": True}
    assert (config.predict_consume, config.predict_likely_next, config.predict_offers) == (
        False, False, False
    )
    assert (config.predict_tier, config.predict_priority) == ("b", 1)


ENV_CASES = [
    ("BRAIN_MIND_LOOM", "0", "loom", False),
    ("BRAIN_MIND_REPLAY", "1", "replay", True),
    ("BRAIN_MIND_BELIEF", "on", "belief", True),
    ("BRAIN_MIND_PREDICT_CONSUME", "yes", "predict_consume", True),
    ("BRAIN_MIND_REST_BEATS", "0", "rest_beats", False),
    ("BRAIN_MIND_WRITEBACK", "false", "writeback", False),
    ("BRAIN_MIND_CURIOSITY_DECAY", "0", "curiosity_decay", False),
]


@pytest.mark.parametrize("var,value,field,expected", ENV_CASES, ids=[c[0] for c in ENV_CASES])
def test_every_faculty_is_behind_its_own_knob(var, value, field, expected):
    config = reflective.ReflectiveConfig.from_env({var: value})
    assert getattr(config, field) is expected


# ---------------------------------------------------------------- attach


async def test_register_jobs_arms_each_faculty_at_its_offset(store):
    """The armed jobs' first fire IS the phase offset (`IV:695-697`)."""
    jobs = build(store)
    scheduler = FakeScheduler()
    names = reflective.register_jobs(scheduler, jobs.mind)
    assert len(names) == 9
    delays = dict(scheduler.added)
    assert delays["mind_loom"] == 0.0
    assert delays["mind_replay"] == 150.0
    assert delays["mind_reverie"] == 300.0
    assert delays["mind_preoccupation"] == 450.0
    assert delays["mind_belief"] == 600.0
    assert delays["mind_predict"] is None, "an every_s job needs no arming"


async def test_attach_seeds_the_stamps_so_a_cold_start_is_phased(store):
    jobs = build(store)
    reflective.register_jobs(FakeScheduler(), jobs.mind)
    state = residents.load_reflective(store)
    assert state["last_loom_at"] == NOW - 900.0
    assert state["last_belief_at"] == NOW - 300.0, "900 - 600"


async def test_only_predict_is_marked_ambient(store):
    """The five armed faculties cannot be ambient: `Scheduler.run_job` refuses
    a held ambient job's fire before the handler runs, and an armed job that
    does not run does not re-arm. Their yield is at the Tier call instead."""
    scheduler = FakeScheduler()
    reflective.register_jobs(scheduler, build(store).mind)
    assert scheduler.ambient == ["mind_predict"]


# ------------------------------------------------------- the armed passes


async def test_a_faculty_re_arms_even_when_its_knob_is_off(store):
    """An armed job that returns without re-arming stops for the life of the
    process."""
    jobs = build(store, loom=False)
    jobs._scheduler = FakeScheduler()
    out = await jobs.run_loom()
    assert out == {"skipped": "knob off"}
    assert jobs._scheduler.armed[0][0] == "mind_loom"


async def test_a_faculty_re_arms_when_the_refractory_is_not_up(store):
    residents.stamp(store, "loom", NOW)
    jobs = build(store)
    jobs._scheduler = FakeScheduler()
    out = await jobs.run_loom()
    assert out["skipped"] == "refractory"
    assert jobs._scheduler.armed == [("mind_loom", 900.0)]


async def test_a_faculty_re_arms_after_a_model_failure(store):
    _beats(store)
    jobs = build(store, gateway=StubGateway(error=RuntimeError("tier down")))
    jobs._scheduler = FakeScheduler()
    out = await jobs.run_loom()
    assert out["skipped"] == "model unreachable"
    assert jobs._scheduler.armed[0][0] == "mind_loom"


async def test_a_pass_with_nothing_to_work_on_still_stamps(store):
    """Otherwise the faculty re-prepares on every fire."""
    jobs = build(store, gateway=StubGateway())
    jobs._scheduler = FakeScheduler()
    assert (await jobs.run_loom())["skipped"] == "nothing to work on"
    assert residents.load_reflective(store)["last_loom_at"] == NOW


def _beats(store, n=3):
    return [
        residents.admit_moment(
            store, f"the kettle boiled twice before he came back ({i})",
            now=NOW - 60 * (n - i), source="felt_unnamed",
        )
        for i in range(n)
    ]


async def test_loom_calls_tier_b_at_priority_one(store):
    """s2's "LAN Qwen path" -> Tier B; 6.4 puts the Tier B consumers at
    priority 1."""
    ids = [f"m{i}" for i in _beats(store)]
    gateway = StubGateway([
        {"realization": "he waits for the kettle", "beat_ids": ids, "watch_terms": ["kettle"]}
    ])
    jobs = build(store, gateway=gateway)
    jobs._scheduler = FakeScheduler()
    out = await jobs.run_loom()
    assert out["armed"].startswith("curiosity.loom-")
    req = gateway.requests[0]
    assert (req.tier, req.priority) == ("b", 1)
    assert req.tags == {"consumer": "mind.loom"}
    assert req.max_tokens == loom.MAX_TOKENS
    assert residents.load_reflective(store)["last_loom_at"] == NOW


async def test_a_held_faculty_yields_and_does_not_stamp(store):
    """6.1: "ambient consumers yield while the robot is speaking". The valve is
    the scheduler's `SpeechHold`; only the place it is asked differs."""
    _beats(store)
    gateway = StubGateway()
    jobs = build(store, gateway=gateway)
    jobs._scheduler = FakeScheduler()
    jobs.mind.hold(True, "speaking")
    out = await jobs.run_loom()
    assert out["skipped"] == "held"
    assert gateway.requests == [], "the Tier call never left"
    assert residents.load_reflective(store).get("last_loom_at") is None
    assert jobs.mind.hold_state["held_by"].get("mind.loom") == 1
    assert jobs._scheduler.armed[0][0] == "mind_loom", "it comes back"


async def test_belief_is_the_one_faculty_with_no_model_call(store):
    gateway = StubGateway()
    residents.seed(store, {"belief": reflective.PHASES["belief"]}, NOW - 600)
    jobs = build(store, belief=True, gateway=gateway)
    jobs._scheduler = FakeScheduler()
    out = await jobs.run_belief()
    assert gateway.requests == []
    assert "tally" in out
    assert residents.load_reflective(store)["last_belief_at"] == NOW


# ------------------------------------------------------------- predict


async def test_predict_scores_forecasts_and_publishes(store):
    """`jobs.yaml:169-173` + s9. Tier B at priority 1, and the consumable is
    written "every run, idle or not"."""
    store.set(
        "state", "room_now",
        {"json": {"ts": iso(NOW), "camera_ok": True, "people": 1, "names": []}},
        writer="test",
    )
    gateway = StubGateway([{"quiet": 0.9}])
    jobs = build(store, gateway=gateway)
    out = await jobs.run_predict()
    assert out["forecast"]["p"]["quiet"] == 0.9
    assert (gateway.requests[0].tier, gateway.requests[0].priority) == ("b", 1)
    assert out["consumable"]["at"] == iso(NOW)


async def test_predict_publishes_its_consumable_even_with_the_gate_shut(store):
    jobs = build(store, gateway=StubGateway())
    out = await jobs.run_predict()
    assert out["skipped"] == "gate closed"
    assert read_state(store, predict.STATE)["consumable"]["at"] == iso(NOW)


async def test_predict_off_does_nothing(store):
    assert (await build(store, predict=False).run_predict()) == {"skipped": "knob off"}


# ------------------------------------------------------------ residents


async def test_the_rest_beat_job(store):
    store.set("state", "rest", {"json": {"resting": False}}, writer="test")
    jobs = build(store)
    await jobs.run_rest_beats()
    store.set("state", "rest", {"json": {"resting": True}}, writer="test")
    out = await jobs.run_rest_beats()
    assert out["beat"] is not None


async def test_the_curiosity_decay_job(store):
    store.set(
        "state", "curiosity.a",
        {"json": {"question": "a", "salience": 1.0, "last_decay_ts": NOW - 10 * 86400,
                  "last_touched_ts": NOW}},
        writer="test",
    )
    out = await build(store).run_curiosity_decay()
    assert out["decayed"] == 1
    assert store.get("state", "curiosity.a")["json"]["salience"] == pytest.approx(0.5, abs=1e-6)


async def test_the_writeback_job_cools_a_voiced_preoccupation(store):
    """The drain's `on_voiced` hook is preoccupation's cool (s10.3)."""
    from mind.common import write_state

    write_state(
        store, preoccupation.STATE,
        {"concerns": [{"id": "po-1", "concern": "c", "strength": 1.0, "last": NOW,
                       "beat_ids": ["m1"]}]},
        writer="test",
    )
    residents.record_reflective_fire(
        store, now=NOW, faculty="preoccupation", arm_id="preoccupation-po-1",
        run_id="r1", text="c",
    )
    jobs = build(store)
    jobs.mind.clock = lambda: NOW + 30
    out = await jobs.run_writeback()
    # The exact-identity resolver cannot answer yet, so the entry waits rather
    # than being credited to an unrelated delivery (`IV:938-948`).
    assert out["pending"] == 1
    assert preoccupation.load(store)["concerns"][0]["strength"] == 1.0


RESIDENT_OFF_CASES = [
    ("rest beats", "run_rest_beats", {"rest_beats": False}),
    ("the decay commit", "run_curiosity_decay", {"curiosity_decay": False}),
    ("the writeback drain", "run_writeback", {"writeback": False}),
]


@pytest.mark.parametrize(
    "name,handler,knobs", RESIDENT_OFF_CASES, ids=[c[0] for c in RESIDENT_OFF_CASES]
)
async def test_a_resident_behind_its_knob(store, name, handler, knobs):
    jobs = build(store, **knobs)
    assert (await getattr(jobs, handler)()) == {"skipped": "knob off"}


# -------------------------------------------------------------- health


async def test_health_reports_the_knobs_the_phases_and_the_stamps(store):
    jobs = build(store)
    reflective.register_jobs(FakeScheduler(), jobs.mind)
    health = jobs.mind.reflective.health()
    assert health["enabled"]["loom"] is True
    assert health["phases"]["belief"] == {"refractory_s": 900.0, "offset_s": 600.0}
    assert health["last"]["loom"] == NOW - 900.0
    assert health["unheard"] == 0, "no delivered reply has lost its mark yet"


# ------------------------------------------------ the engines' own tables


def test_every_faculty_module_agrees_with_the_job_table():
    """The knob defaults live beside the constants they belong to; this is the
    assertion that the two tables never drift."""
    assert (loom.REFRACTORY_S, loom.OFFSET_S) == reflective.PHASES["loom"]
    assert (reverie.REFRACTORY_S, reverie.OFFSET_S) == reflective.PHASES["reverie"]
    assert (replay.REFRACTORY_S, replay.OFFSET_S) == reflective.PHASES["replay"]
    assert (preoccupation.REFRACTORY_S, preoccupation.OFFSET_S) == (
        reflective.PHASES["preoccupation"]
    )
    assert (belief.REFRACTORY_S, belief.OFFSET_S) == reflective.PHASES["belief"]


# ------------------------------------- F4: a knob-off job's re-arm interval


async def test_a_knob_off_faculty_re_arms_at_its_refractory_not_at_the_floor(store):
    """Task 18 Part F, finding F4, and the ruling of 2026-09-07 on it.

    "knob-off jobs do not re-arm at the floor; they arm at their refractory or
    not at all". A refused pass never stamps, so `remaining` is computed from a
    stamp that never advances, comes back non-positive, and floors at 1 s --
    for ever. Measured on the box: `mind_replay` and `mind_belief` wrote 116.8
    lines a minute between them, 76.9 % of `brain.log`
    (`bench/18/partF7/11-log-rate-before.txt`).

    Both default-off faculties are checked, and `mind_belief` is the one with
    no model call at all -- its own `finally` re-arms, so the fix has to be in
    `_rearm` and not in `_pass` for it to cover both.
    """
    for faculty, handler, refractory in (("replay", "run_replay", 600.0),
                                         ("belief", "run_belief", 900.0)):
        jobs = build(store, **{faculty: False})
        jobs._scheduler = FakeScheduler()
        assert (await getattr(jobs, handler)()) == {"skipped": "knob off"}
        # Fires again immediately: the stamp did not move, and it still must
        # not come back in a second.
        assert (await getattr(jobs, handler)()) == {"skipped": "knob off"}
        assert jobs._scheduler.armed == [
            (reflective.JOB_OF[faculty], refractory)] * 2, faculty
        assert refractory == reflective.PHASES[faculty][0]


async def test_the_floor_still_holds_for_a_faculty_whose_knob_is_on(store):
    """The 1 s floor is not removed: a pass refused for a transient reason
    (held, or a refractory that has just run out) still comes back at the right
    instant. Only "the knob is off" -- which no amount of waiting changes --
    arms at the refractory."""
    _beats(store)
    jobs = build(store, loom=True, gateway=StubGateway())
    jobs._scheduler = FakeScheduler()
    jobs.mind._hold.hold("speaking")
    out = await jobs.run_loom()
    assert out == {"skipped": "held"}
    assert jobs._scheduler.armed == [("mind_loom", 1.0)]


# ------------------------------- the preoccupation second read (task 90 D.7)


class SeqGateway:
    """`complete_json` scripted per call: a Mapping is returned, an Exception
    is raised. Lets a test fail the SECOND call only, which is the one the
    resolution check makes."""

    def __init__(self, script) -> None:
        self.script = list(script)
        self.requests: list[Any] = []

    async def complete_json(self, req):
        self.requests.append(req)
        item = self.script.pop(0) if self.script else {}
        if isinstance(item, Exception):
            raise item
        return item


#: Preoccupation carries a 1800 s refractory and a 450 s offset, and on FRESH
#: reflective state `due` never reports ready -- the offset is measured from a
#: stamp that is not there yet. So these tests stamp one refractory into the
#: past, which is the state a running robot is actually in.
def _preocc_jobs(store, gateway, **knobs):
    residents.stamp(store, "preoccupation", NOW - preoccupation.REFRACTORY_S - 1)
    jobs = build(store, gateway=gateway, **knobs)
    jobs._scheduler = FakeScheduler()
    return jobs


def _concern(ids, concern="the back gate is still unlatched"):
    return {"concern": concern, "beat_ids": list(ids), "watch_terms": ["gate"]}


async def test_the_second_read_refuses_a_resolved_thread_through_the_wired_path(store):
    """D.7: the wired sequence -- one call for the concern, one for the check,
    and a `resolved: true` drops it."""
    ids = [f"m{i}" for i in _beats(store)]
    gateway = SeqGateway([_concern(ids), {"resolved": True, "by_beat_id": ids[0]}])
    jobs = _preocc_jobs(store, gateway)
    out = await jobs.run_preoccupation()
    assert out["concern"] is None
    assert out["why"] == "a second read finds the thread resolved"
    assert len(gateway.requests) == 2
    check = gateway.requests[1]
    assert (check.tier, check.priority) == ("b", 1)
    assert check.tags == {"consumer": preoccupation.RESOLVED_CHECK_CONSUMER}
    assert check.max_tokens == preoccupation.RESOLVED_CHECK_MAX_TOKENS
    assert check.deadline_s == preoccupation.RESOLVED_CHECK_TIMEOUT_S
    assert check.schema == preoccupation.RESOLVED_CHECK_SCHEMA
    assert check.temperature == 0.0
    assert check.messages[0]["content"] == preoccupation.RESOLVED_CHECK_SYSTEM
    assert check.messages[1]["content"].startswith("CONCERN: the back gate is still unlatched")


async def test_the_second_read_lets_an_unresolved_thread_through(store):
    ids = [f"m{i}" for i in _beats(store)]
    gateway = SeqGateway([_concern(ids), {"resolved": False, "by_beat_id": ""}])
    jobs = _preocc_jobs(store, gateway)
    out = await jobs.run_preoccupation()
    assert out["concern"] is not None
    assert len(gateway.requests) == 2


async def test_a_raising_second_read_drops_the_concern_with_its_own_reason(store):
    """Fail-closed (ruling 2026-09-24), and countable: the check's failure is
    `why="check failed"`, not the resolved reason and not silence."""
    ids = [f"m{i}" for i in _beats(store)]
    gateway = SeqGateway([_concern(ids), RuntimeError("tier b fell over")])
    jobs = _preocc_jobs(store, gateway)
    out = await jobs.run_preoccupation()
    assert out["concern"] is None
    assert out["why"] == "check failed"
    # The FIRST call still happened and the pass still ran: this is a refusal,
    # not a skipped job.
    assert len(gateway.requests) == 2
    assert residents.load_reflective(store)["last_preoccupation_at"] == NOW


async def test_the_knob_off_makes_no_second_call_at_all(store):
    """With `BRAIN_MIND_PREOCCUPATION_RECHECK` off the faculty is exactly what
    it was before D.7: one call, no check, and the concern stands."""
    ids = [f"m{i}" for i in _beats(store)]
    gateway = SeqGateway([_concern(ids)])
    jobs = _preocc_jobs(store, gateway, preoccupation_recheck=False)
    out = await jobs.run_preoccupation()
    assert out["concern"] is not None
    assert len(gateway.requests) == 1


async def test_the_recheck_knob_defaults_on_and_is_reported(store):
    """D.6 is the measurement that earned the default."""
    assert reflective.ReflectiveConfig().preoccupation_recheck is True
    jobs = build(store, gateway=SeqGateway([]))
    assert jobs.health()["preoccupation_recheck"] is True
    # It is NOT in the faculty map: it modifies a faculty, it is not one.
    assert "preoccupation_recheck" not in jobs.health()["enabled"]
