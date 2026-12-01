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
from tests.rules.live_state import no_live_state_dir  # noqa: F401
from tests.rules.test_mind_loom import residents_line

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
    """s10: all five were default-OFF in RRRobot code, and arch.md s3.9 records
    Loom, Reverie and Preoccupation as having "earned arm-and-fire voice paths".

    **ALL FIVE READ ON SINCE BRIEF 332 (2026-10-30, Ryan's decision 83).** The
    two that read `False` here -- replay and belief -- had never once run; the
    flip is driven before it is made in
    `tests/rules/test_332_the_two_built_off_faculties_run.py`, and the knobs
    keep their allowlist form so `=0` is the way back for either."""
    config = reflective.ReflectiveConfig()
    assert config.enabled == {
        "predict": True, "loom": True, "reverie": True, "replay": True,
        "preoccupation": True, "belief": True,
        #: 344: on by decision 83, as the other faculties.
        "relief": True,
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
        {"realization": "he waits for the kettle",
         residents.TO_HIM_FIELD: residents_line("he waits for the kettle"), "beat_ids": ids,
         "watch_terms": ["kettle"]}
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
    #: ONE DURABLE HALF-LIFE BACK, read off the constant rather than typed: the
    #: literal `10 * 86400` was the half-life written a second time and went
    #: red when Ryan halved it (decision 120, task 310 step 8) although the job
    #: this test drives had not changed. 0.5 is the definition of a half-life
    #: and is what stays asserted.
    from mind import residents as _residents

    store.set(
        "state", "curiosity.a",
        {"json": {"question": "a", "salience": 1.0,
                  "last_decay_ts": NOW - _residents.SALIENCE_HALFLIFE_D * 86400,
                  "last_touched_ts": NOW}},
        writer="test",
    )
    #: BRIEF 625: the job ages a question only while he could be asked --
    #: here, present in perception's room row with the mute off.
    store.set("state", "room_now", {"json": {"ts": iso(NOW),
                                             "identity_states": {"Ryan": "present"}}},
              writer="test")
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
    #: BRIEF 482 (1): a held fire names its holder beside the word.
    assert out == {"skipped": "held", "held_by": "the robot speaking (speaking)"}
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
    return {"concern": concern, "beat_ids": list(ids), "watch_terms": ["gate"],
            residents.TO_HIM_FIELD: residents_line(concern)}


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
    #: BRIEF 721: a closed yes/no is JUDGING (it was greedy, 0.0).
    assert (check.temperature, check.top_p, check.top_k, check.presence_penalty) == (
        0.2, 0.8, 20, None)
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


# ------------------------------------------- task 100 D: the start-up line

#: The line the live brain prints today, character for character. Every knob
#: in `KNOB_OF` is ABSENT from the running process (`/proc/1306190/environ`
#: filtered to `BRAIN_MIND*` on 2026-09-24 holds `BRAIN_MIND_LOOP`,
#: `BRAIN_MIND_YIELD` and `BRAIN_MIND_PRESENCE_WAKES` and nothing else, and
#: `~/.config/hexapod/brain.env` sets the same three), so every state on it is
#: a dataclass default -- which is exactly the fact that could not be read off
#: a log before this line existed.
#: **BRIEF 332, 2026-10-30: replay and belief read `on(default)` here now.**
#: Both names are still ABSENT from the brain's environ -- 332 changed no
#: knob, only the two `ENABLED_DEFAULT`s under Ryan's decision 83 -- so
#: `(default)` is the whole point of these two words: the line says "nobody
#: set this, the tree did", which is the one reading the 2026-09-24 incident
#: could not get off a log.
#: **BRIEF 344, 2026-10-31: `relief=on(default)` joins the line** -- the
#: deliberation the activity picker asks before music, on by decision 83.
LIVE_LINE = (
    "reflective: enabled set predict=on(default) loom=on(default) "
    "reverie=on(default) replay=on(default) preoccupation=on(default) "
    "belief=on(default) relief=on(default) preoccupation_recheck=on(default) "
    "[knob BRAIN_MIND_<NAME>; (default) = the name is absent from this "
    "process's environment and the value is the dataclass default]"
)


async def test_the_enabled_set_names_itself_in_one_start_up_line(store, caplog):
    """**The line prints the config the handlers hold, at the one place it is
    known to be theirs.**

    TASK 100 D, against the fault `brain.app.log_send_ahead`'s docstring
    states and results 83 Part B paid for: on 2026-09-24 confirming that
    Ryan's "turn them on" had taken took a read of `/proc/<child pid>/environ`
    and a hand re-run of `from_env`, because the preoccupation knobs are not
    in that environ and read `on` from code. Same rule as `log_decode_pacing`
    and the `thinking` line: a knob only a restart can move is named at
    start-up, and `off` gets a line too.

    It asserts through `register_jobs` rather than by calling `describe()`,
    because the thing that can rot is the WIRING: a line printed from a fresh
    `ReflectiveConfig.from_env()` at boot would be a label for a config the
    loop need not be using, and this drives the config the nine handlers
    actually read.
    """
    loop = MindLoop(store=store, gateway=None, config=MindConfig(enabled=True),
                    clock=lambda: NOW)
    loop.reflective = reflective.ReflectiveJobs(
        loop, reflective.ReflectiveConfig.from_env({})
    )
    with caplog.at_level("INFO", logger="brain.mind_loop.reflective"):
        reflective.register_jobs(FakeScheduler(), loop)
    lines = [r.getMessage() for r in caplog.records
             if r.name == "brain.mind_loop.reflective"]
    assert LIVE_LINE in lines, lines

    # **The wiring arm.** This config's `belief` knob is set in an environment
    # only IT was read from; the process running this test has no such name.
    # So a line built from a fresh `ReflectiveConfig.from_env()` at boot --
    # the tempting shape, and the one the module docstring refuses -- prints
    # `belief=off(default)` here and fails, while a line printed from the
    # config the handlers hold prints `belief=on(env)`.
    caplog.clear()
    other = MindLoop(store=store, gateway=None, config=MindConfig(enabled=True),
                     clock=lambda: NOW)
    other.reflective = reflective.ReflectiveJobs(
        other, reflective.ReflectiveConfig.from_env({"BRAIN_MIND_BELIEF": "1"})
    )
    with caplog.at_level("INFO", logger="brain.mind_loop.reflective"):
        reflective.register_jobs(FakeScheduler(), other)
    assert any("belief=on(env)" in r.getMessage() for r in caplog.records), [
        r.getMessage() for r in caplog.records
    ]


def test_the_line_separates_a_knob_from_a_default(store):
    """**`on(env)` and `on(default)` are the same behaviour and different
    facts, and only the second was unreadable.**

    Driven over every name in `KNOB_OF`, one at a time, so a knob this table
    spells differently from `from_env`'s own string shows up here: it would
    take the value (the flag is read) and still print `(default)` (the name is
    not in `env_seen`), which is the "label, not the arithmetic" fault in
    miniature. Seen to fail: with `"belief"` mapped to `BRAIN_MIND_BELIEFS`
    the belief case read `off(default)` against the expected `on(env)`.
    """
    for name, knob in reflective.KNOB_OF.items():
        config = reflective.ReflectiveConfig.from_env({knob: "1"})
        line = config.describe()
        assert f"{name}=on(env)" in line, line
        others = [f"{n}=" for n in reflective.KNOB_OF if n != name]
        for other in others:
            assert f"{other}on(env)" not in line and f"{other}off(env)" not in line, line
    # The empty string is `from_env`'s own "absent" (`flag` returns the default
    # for `None` and for `""`), so it must read as a default here too and not
    # as an operator who said anything at all. **332 inverted the polarity of
    # this arm without weakening it**: belief's default was `off`, so the
    # assertion used to be `belief=off(default)`. The fact under test is not
    # which way the default points but that `""` takes the DEFAULT and is
    # labelled `(default)`, while a real `0` is an operator and is labelled
    # `(env)` -- so both halves are driven and they must differ.
    assert "belief=on(default)" in reflective.ReflectiveConfig.from_env(
        {"BRAIN_MIND_BELIEF": ""}
    ).describe()
    assert "belief=off(env)" in reflective.ReflectiveConfig.from_env(
        {"BRAIN_MIND_BELIEF": "0"}
    ).describe()


def test_an_injected_config_says_so_rather_than_guessing_a_provenance(store):
    """A config a caller passed in was never read from an environment, so no
    state on it is attributable to a knob.

    `ReflectiveJobs.__init__` takes an optional `config`, so this is a real
    path, and CLAUDE.md's gate rule is the reason it gets its own word: "I
    could not find it" and "it is not running" are different answers.
    """
    line = reflective.ReflectiveConfig().describe()
    assert "preoccupation=on(injected)" in line
    assert "this config was injected, not read from the environment" in line
    assert "(default)" not in line


def test_the_mind_loop_off_case_still_leaves_a_line(caplog):
    """**The other half of the rule: an absent line must not be evidence.**

    `ReflectiveConfig` is built when the loop attaches, so with
    `BRAIN_MIND_LOOP=0` nothing above ever runs. That case is not silent --
    `Brain._build_mind` logs `mind: disabled (BRAIN_MIND_LOOP=0)` -- and this
    test is what stops that line being deleted out from under the one above.
    """
    from brain.app import Brain, Config

    brain = Brain(Config.from_env({"BRAIN_MIND_LOOP": "0"}))
    with caplog.at_level("INFO", logger="brain.app"):
        assert brain._build_mind() is None
    assert "mind: disabled (BRAIN_MIND_LOOP=0)" in [
        r.getMessage() for r in caplog.records if r.name == "brain.app"
    ]


# =====================================================================
# TASK 100 Part E: a tier failure is not a pass
# =====================================================================
#
# What the box recorded on 2026-09-24. The brain restarted at 19:42:46Z;
# `mind_preoccupation` fired at 19:50:17.703Z while gx10-2, which serves tier
# b, was inside an announced outage; the `jobs` row read
#
#     mind_preoccupation  last_start=...19:50:17.703Z  last_end=...710Z
#                         last_status=success
#
# -- seven milliseconds, `success`, `detail=""`. What actually happened was in
# three other places and in none of the scheduler's:
#
#     19:50:17,709 INFO brain.mind_loop.reflective: preoccupation: model call
#       failed (TierUnavailable: tier b is not answering:
#       ConnectError('All connection attempts failed'))
#
# a `model_gateway` ledger row (consumer=mind.preoccupation, tier=b,
# error=TierUnavailable), and the persisted `mind.reflective` stamp carrying
# `preoccupation_error`. `Scheduler._run_capped` reads only `work.exception()`
# and discards the handler's return value, and these jobs are `quiet=True`, so
# six outcomes arrive as one indistinguishable row.
#
# Two consequences, one part each: the outcome could not be READ (E.2), and
# the failure STAMPED the refractory, so the faculty's next attempt was a full
# 1800 s away (E.3).
#
# What the live store said an hour later (read-only, 20:52Z, `model_gateway`
# rows since 19:40Z grouped by `$.tags.consumer` and `$.error`, unwrapped once
# because those rows are double-encoded): preoccupation 19:50:17, 20:20:17 and
# 20:50:17Z, three attempts, three `TierUnavailable`, three `success` rows in
# `jobs`; `mind_predict` on the SAME tier at the SAME priority, fourteen calls
# in the same hour, six answered (20:12:53, 20:32:53, 20:37:52, 20:42:52,
# 20:52:53Z). Tier B was flapping, not down -- which corrects the brief's
# "tier B came back at 20:12:53" (one sample) and is the case a refractory
# charged for a failure handles worst.


def _at(t):
    """A clock a test moves by hand."""
    box = {"t": float(t)}
    return box, (lambda: box["t"])


async def test_a_clean_pass_clears_the_error_a_failed_one_left(store):
    """**E.2.1: the sticky key.** `stamp()` only ever set the keys it was
    handed, so `<faculty>_error` was written by the failure path and never
    cleared by anything. After the next good pass the store carried a fresh
    `last_loom_at` beside a stale error string with no way to date it -- the
    reading an operator would take as "this faculty is failing".

    The clearing is in `residents._write_extras` rather than an `error=None`
    from the success paths: six writers of a clean stamp against one writer of
    the error, and a rule at the writer cannot be forgotten by the next caller.

    Seen to fail: with the `state.pop(error_key(name), None)` line removed,
    `loom_error` still read "tier b is not answering" after the clean pass.
    """
    ids = [f"m{i}" for i in _beats(store)]
    box, clock = _at(NOW)
    residents.stamp(store, "loom", NOW - loom.REFRACTORY_S - 1)
    gateway = SeqGateway([
        RuntimeError("tier b is not answering"),
        {"realization": "he waits for the kettle",
         residents.TO_HIM_FIELD: residents_line("he waits for the kettle"), "beat_ids": ids,
         "watch_terms": ["kettle"]},
    ])
    jobs = build(store, gateway=gateway, clock=clock)
    jobs._scheduler = FakeScheduler()

    assert (await jobs.run_loom())["skipped"] == reflective.UNREACHABLE
    assert "tier b is not answering" in residents.load_reflective(store)["loom_error"]

    box["t"] = NOW + reflective.RETRY_S
    assert (await jobs.run_loom())["armed"].startswith("curiosity.loom-")
    state = residents.load_reflective(store)
    assert "loom_error" not in state, state
    assert state["last_loom_at"] == NOW + reflective.RETRY_S


async def test_a_failed_attempt_does_not_advance_the_refractory_stamp(store):
    """**E.3's fault, in one assertion.** The failure path called
    `stamp(..., error=...)`, which advances `last_<faculty>_at` -- while the
    `_Held` branch two lines above it is explicit that a hold "is not a run:
    the stamp stays where it is". An unreachable tier is the same category:
    nothing happened. It was charged a full refractory anyway, 1800 s for
    preoccupation, which is the thirty minutes the box measured.

    Seen to fail: with `stamp_attempt` changed back to `stamp`, `last_loom_at`
    read NOW instead of the untouched NOW - 901.
    """
    _beats(store)
    residents.stamp(store, "loom", NOW - loom.REFRACTORY_S - 1)
    jobs = build(store, gateway=StubGateway(error=RuntimeError("tier b is gone")),
                 clock=lambda: NOW)
    jobs._scheduler = FakeScheduler()
    assert (await jobs.run_loom())["skipped"] == reflective.UNREACHABLE
    state = residents.load_reflective(store)
    assert state["last_loom_at"] == NOW - loom.REFRACTORY_S - 1, "not a run"
    assert state["last_loom_attempt_at"] == NOW, "but it did try, and that is recorded"
    # And the two stamps together are what `_rearm` reads, so the reader is
    # asserted here too rather than only through the scheduler.
    assert residents.last_attempt(state, "loom") == NOW


async def test_the_fail_retry_succeed_sequence_and_the_refractory_it_returns_to(store):
    """**E.3's whole rule, as the sequence rather than as three predicates.**

    fail -> re-arm at `RETRY_S` -> succeed -> the normal refractory resumes.

    `RETRY_S` is 300 s and not the 1 s floor because simply not stamping is
    the task 18 finding F4 pathology (`_rearm`'s own docstring): a pass that
    never stamps re-arms at the floor for ever, and `mind_replay` and
    `mind_belief` measured 116.8 log lines a minute between them that way. 300
    s is at most twelve attempts an hour against a dead tier, and it is
    `mind_predict`'s cadence -- the interval that landed six calls in the hour
    preoccupation landed none.

    Seen to fail three ways: with the `attempt is not None` clause removed
    from `_rearm` the first re-arm read 1.0 s (F4, exactly); with `RETRY_S`
    moved to 600 it read 600.0; and with `stamp_attempt` left as `stamp` the
    third re-arm read 300.0 instead of the faculty's own 900.
    """
    ids = [f"m{i}" for i in _beats(store)]
    box, clock = _at(NOW)
    residents.stamp(store, "loom", NOW - loom.REFRACTORY_S - 1)
    gateway = SeqGateway([
        RuntimeError("tier b is not answering"),
        {"realization": "he waits for the kettle",
         residents.TO_HIM_FIELD: residents_line("he waits for the kettle"), "beat_ids": ids,
         "watch_terms": ["kettle"]},
    ])
    jobs = build(store, gateway=gateway, clock=clock)
    jobs._scheduler = FakeScheduler()

    assert (await jobs.run_loom())["skipped"] == reflective.UNREACHABLE
    assert jobs._scheduler.armed == [("mind_loom", reflective.RETRY_S)]
    assert reflective.RETRY_S == 300.0

    # The tier is still gone when it comes back, and the second failure does
    # not compound: another 300 s, not 600 and not 1 s.
    box["t"] = NOW + reflective.RETRY_S
    gateway.script.insert(0, RuntimeError("tier b is still not answering"))
    assert (await jobs.run_loom())["skipped"] == reflective.UNREACHABLE
    assert jobs._scheduler.armed[-1] == ("mind_loom", reflective.RETRY_S)

    # The tier answers. The pass stamps, and the faculty goes back to its own
    # refractory -- the retry interval is not sticky either.
    box["t"] = NOW + 2 * reflective.RETRY_S
    assert (await jobs.run_loom())["armed"].startswith("curiosity.loom-")
    assert jobs._scheduler.armed[-1] == ("mind_loom", loom.REFRACTORY_S)
    assert residents.last_attempt(residents.load_reflective(store), "loom") is None


async def test_the_retry_never_arms_a_faculty_slower_than_its_own_refractory(store):
    """`_rearm` applies `min(refractory, RETRY_S)`, and no faculty in `PHASES`
    has a refractory under 300 s today (600 is the smallest), so that `min`
    would be a branch no input can take -- the "comparison that can never be
    true" CLAUDE.md says is a check that measures nothing. It is driven here
    with a faculty given a 120 s refractory, which is the shape a sixth
    faculty could arrive in.

    Seen to fail: with `min(refractory, RETRY_S)` written as `RETRY_S` the
    re-arm read 300.0 against the faculty's own 120.
    """
    _beats(store)
    residents.stamp(store, "loom", NOW - 1000)
    jobs = build(store, gateway=StubGateway(error=RuntimeError("gone")),
                 clock=lambda: NOW)
    jobs._scheduler = FakeScheduler()
    original = reflective.PHASES["loom"]
    reflective.PHASES["loom"] = (120.0, 0.0)
    try:
        assert (await jobs.run_loom())["skipped"] == reflective.UNREACHABLE
        assert jobs._scheduler.armed[-1] == ("mind_loom", 120.0)
    finally:
        reflective.PHASES["loom"] = original


async def test_every_outcome_of_one_faculty_is_counted_apart(store, monkeypatch):
    """**E.2.3: the operator-facing half, and the reason the investigation was
    needed at all.**

    Six outcomes -- knob off, refractory not elapsed, nothing to work on,
    held, the tier unreachable, and a real completed pass -- produced one
    `jobs` row reading `success` with `detail=""`, and "is this faculty firing
    or declining, and why" had no answer anywhere but a 452 MB `brain.log`
    that is not even in the journal. `self.counters` existed and counted only
    successes.

    Driven as ONE faculty walked through the whole vocabulary in sequence,
    not as six tests that each build the state they want: a counter that is
    bumped from the wrong branch is invisible to the second shape and obvious
    in the first.

    Seen to fail: with `_counted`'s `finally` bumping `RAN` instead of the
    branch's own outcome, the table read `{'ran': 7}`.
    """
    box, clock = _at(NOW)
    jobs = build(store, loom=False, gateway=None, clock=clock)
    jobs._scheduler = FakeScheduler()

    # 1. the knob is off.
    assert (await jobs.run_loom()) == {"skipped": reflective.KNOB_OFF}

    # 2. the knob is on and the refractory has not elapsed.
    jobs.config.loom = True
    residents.stamp(store, "loom", NOW)
    assert (await jobs.run_loom())["skipped"] == reflective.REFRACTORY

    # 3. due, and there is nothing to look at.
    box["t"] = NOW + loom.REFRACTORY_S + 1
    assert (await jobs.run_loom())["skipped"] == reflective.NOTHING_TO_DO

    # 4. due, substrate, and the robot is speaking.
    ids = [f"m{i}" for i in _beats(store)]
    box["t"] += loom.REFRACTORY_S + 1
    jobs.mind.hold(True, "speaking")
    jobs.gateway = SeqGateway([
        RuntimeError("tier b is not answering"),
        {"realization": "he waits for the kettle",
         residents.TO_HIM_FIELD: residents_line("he waits for the kettle"), "beat_ids": ids,
         "watch_terms": ["kettle"]},
    ])
    assert (await jobs.run_loom())["skipped"] == reflective.HELD

    # 5. the valve opens and the tier is dead. This is 19:50:17Z.
    jobs.mind.hold(False, "done")
    assert (await jobs.run_loom())["skipped"] == reflective.UNREACHABLE

    # 6. the tier comes back.
    box["t"] += reflective.RETRY_S
    assert (await jobs.run_loom())["armed"].startswith("curiosity.loom-")

    # 7. the handler itself raises -- the one outcome the `jobs` row does tell
    #    apart, counted here so the table sums to the number of fires.
    box["t"] += loom.REFRACTORY_S + 1

    def boom(*a, **kw):
        raise ValueError("the store went away")

    monkeypatch.setattr(reflective.loom_engine, "prepare", boom)
    with pytest.raises(ValueError):
        await jobs.run_loom()

    assert jobs.counters["loom"] == {
        reflective.KNOB_OFF: 1,
        reflective.REFRACTORY: 1,
        reflective.NOTHING_TO_DO: 1,
        reflective.HELD: 1,
        reflective.UNREACHABLE: 1,
        reflective.RAN: 1,
        reflective.RAISED: 1,
    }
    assert sum(jobs.counters["loom"].values()) == 7, "one entry per fire"
    health = jobs.health()
    assert health["outcomes"]["loom"] == jobs.counters["loom"]
    # `passes` keeps its old meaning -- fires that reached `apply` -- and is a
    # VIEW of the table rather than a second counter, so the two cannot drift.
    assert health["passes"]["loom"] == 1


async def test_the_counters_name_the_outcome_the_row_names(store):
    """The `skipped` string a handler returns and the counter key are one
    constant, so a row and a counter can never disagree about what happened
    (`pcm_sec` against `pcm_seconds`, CLAUDE.md).

    Seen to fail: with `KNOB_OFF` given the value "off" the knob-off handler's
    row and its counter key parted and this assertion caught it; the existing
    `test_a_faculty_re_arms_even_when_its_knob_is_off` caught the row half.
    """
    jobs = build(store, loom=False)
    jobs._scheduler = FakeScheduler()
    row = await jobs.run_loom()
    assert row["skipped"] in reflective.OUTCOMES
    assert list(jobs.counters["loom"]) == [row["skipped"]]
    # And the vocabulary is closed: every name in it is a string the code can
    # actually produce, and nothing else is.
    assert set(reflective.OUTCOMES) == {
        "ran", "knob off", "refractory", "nothing to work on", "held",
        "model unreachable", "gate closed", "raised",
        #: BRIEF 608: a reading step that lost its source, not an attempt.
        "source lost",
    }


async def test_predict_is_counted_too_and_needs_no_attempt_stamp(store):
    """**The ruling on `mind_predict`, checked rather than assumed.**

    It is an `every_s=300` job with no refractory stamp of its own, and the
    scheduler re-arms an `every_s` job at dispatch whatever the handler
    returns -- so a failed fire costs it nothing and E.3's attempt stamp would
    be a key nobody reads. The outage measured exactly that: in the hour from
    19:50Z predict made fourteen calls to tier B and six answered, while
    preoccupation made three and none did.

    What it DID share with the armed five is E.2's fault, so it is counted.

    Seen to fail: with `run_predict` left uncounted, `counters` had no
    `predict` key at all.
    """
    store.set(
        "state", "room_now",
        {"json": {"ts": iso(NOW), "camera_ok": True, "people": 1, "names": []}},
        writer="test",
    )
    jobs = build(store, gateway=StubGateway(error=RuntimeError("tier b is gone")))
    out = await jobs.run_predict()
    assert out["skipped"] == reflective.UNREACHABLE
    assert jobs.counters["predict"] == {reflective.UNREACHABLE: 1}
    # No stamp of either kind: predict does not own one, and nothing here
    # invented one for it.
    state = residents.load_reflective(store)
    assert "last_predict_at" not in state and "last_predict_attempt_at" not in state
    # The consumable is still published on a fire that reached no model (s9,
    # "every run, idle or not"), which is the behaviour the refactor had to
    # carry over unchanged.
    assert out["consumable"]["at"] == iso(NOW)

    jobs.gateway = StubGateway([{"quiet": 0.9}])
    assert (await jobs.run_predict())["forecast"]["p"]["quiet"] == 0.9
    assert jobs.counters["predict"] == {reflective.UNREACHABLE: 1, reflective.RAN: 1}


async def test_the_reflective_block_is_on_the_health_the_brain_serves(store):
    """**`/health.mind.reflective` did not exist until this part.**

    `ReflectiveJobs.health`'s docstring has said "what `/health.mind.reflective`
    reports" since task 18 and nothing in the tree called it: `register_jobs`
    leaves the object on the loop as `.reflective`, and `MindLoop.health`
    -- which is what `Brain.health()["mind"]` returns -- never looked. So
    E.2.3's counters would have been reachable only from a test. CLAUDE.md's
    rule pointed at a docstring: a docstring that names a caller is checked
    for a caller that exists.

    Seen to fail: with the `"reflective"` key removed from `MindLoop.health`,
    this read a KeyError -- which is what it read before the key was added.
    """
    jobs = build(store)
    reflective.register_jobs(FakeScheduler(), jobs.mind)
    block = jobs.mind.health()["reflective"]
    assert block["enabled"]["loom"] is True
    assert block["retry_s"] == reflective.RETRY_S
    assert block["outcomes"] == {}, "nothing has fired yet"
    assert block["last_attempt"] == {k: None for k in reflective.PHASES}
    assert block["error"] == {k: None for k in reflective.PHASES}

    # A loop with no reflective jobs says so rather than omitting the key:
    # "not attached yet" and "attached and idle" are different answers.
    bare = MindLoop(store=store, gateway=None, config=MindConfig(enabled=True),
                    clock=lambda: NOW)
    assert bare.health()["reflective"] is None


async def test_the_health_block_shows_a_faculty_retrying_against_a_dead_tier(store):
    """The state the 19:50:17Z fire was in, as an operator would now read it:
    `last_attempt` newer than `last`, and the error beside it.

    Seen to fail: with `last_attempt` and `error` dropped from `health()` the
    block carried a `last` that had not moved and nothing to say why.
    """
    _beats(store)
    residents.stamp(store, "loom", NOW - loom.REFRACTORY_S - 1)
    jobs = build(store, gateway=StubGateway(
        error=RuntimeError("tier b is not answering")), clock=lambda: NOW)
    jobs._scheduler = FakeScheduler()
    await jobs.run_loom()
    block = jobs.health()
    assert block["last"]["loom"] == NOW - loom.REFRACTORY_S - 1
    assert block["last_attempt"]["loom"] == NOW
    assert block["last_attempt"]["loom"] > block["last"]["loom"]
    assert "tier b is not answering" in block["error"]["loom"]
    assert block["outcomes"]["loom"] == {reflective.UNREACHABLE: 1}
    # The faculty HAS a row -- it fired -- and its pass count is zero, which is
    # the reading "it is being tried and getting nowhere". An absent row and a
    # zero are different answers and this keeps them apart.
    assert block["passes"] == {"loom": 0}, "it fired; no pass completed"
