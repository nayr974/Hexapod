"""The nightly window against `docs/rules/mind-faculties.md` and task 18 Part A.

Nothing here sleeps for a schedule: `brain.scheduler.FakeTime` is the clock in
`test_nightly_week.py`, and the pool's own waiting is a real `poll` on a real
child in the two tests that spawn one -- with `fork`, so a faculty defined in
this file needs no pickling and the two-stage kill is still SIGTERM to a real
process.

Every test names the rule it holds:

* the target date is the service day that ended at the 04:00 boundary
  (task 11 D9, `jobs.yaml`'s `boundary_0400`; `becoming.py:62-77`);
* a failed dependency runs the faculty anyway and records the gap (D1);
* the stamp is per (faculty, target date), so a restart resumes only what is
  missing (s4.4's re-run guard, generalised the way D4 says it is not today);
* the window's calls are Tier A at priority 2, Tier B at priority 1, and the
  yield rule holds them like any priority >= 1 call (D5, task 14 Part D.10).
"""

from __future__ import annotations

import datetime as _dt
import time
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from brain.store import Store
from mind.nightly import (
    DONE,
    FAILED,
    OK_KEY,
    SKIPPED,
    TIMEOUT,
    TIMEOUT_EXIT_CODE,
    Digest,
    Faculty,
    FacultyRun,
    NightlyPool,
    cron_at,
    failed_outcome,
    inline_runner,
    missing_for,
    parse_window,
    register,
    registry,
    stamp,
    stamp_name,
    stamp_row,
    stamped,
    target_date_for,
    unregister,
    window_bounds,
)

from mind import faculties as faculty_registry

TZ = ZoneInfo("America/Vancouver")


def at(text: str) -> _dt.datetime:
    return _dt.datetime.strptime(text, "%Y-%m-%d %H:%M").replace(tzinfo=TZ)


def day(text: str) -> _dt.date:
    return _dt.date.fromisoformat(text)


@pytest.fixture
def store(tmp_path):
    s = Store.open(tmp_path / "hexapod.db")
    try:
        yield s
    finally:
        s.close()


@pytest.fixture(autouse=True)
def clean_registry():
    """The registry is module state; every test gets it empty and leaves it so."""
    from mind import nightly

    saved = list(nightly.FACULTIES)
    nightly.FACULTIES.clear()
    yield
    nightly.FACULTIES.clear()
    nightly.FACULTIES.extend(saved)


# --------------------------------------------------------------- the record


class Recorder:
    """A faculty that records what it was handed. The whole grounding test."""

    def __init__(self, name: str, *, outcome: dict | None = None,
                 raises: BaseException | None = None, digest: dict | None = None) -> None:
        self.name = name
        self.seen: list[tuple[Any, Digest, _dt.date]] = []
        self.outcome = outcome or {"ok": True}
        self.raises = raises
        self.digest = digest

    def __call__(self, store, digest, target_date):
        self.seen.append((store, digest, target_date))
        if self.raises is not None:
            raise self.raises
        if self.digest is not None:
            digest.data.update(self.digest)
        return dict(self.outcome)

    @property
    def dates(self) -> list[_dt.date]:
        return [d for _, _, d in self.seen]


def faculty(name: str, run, **kw) -> Faculty:
    kw.setdefault("timeout_s", 5.0)
    kw.setdefault("order", 10)
    return Faculty(name=name, run=run, **kw)


def pool(**kw) -> NightlyPool:
    kw.setdefault("size", 1)
    kw.setdefault("runner", inline_runner(kw.pop("gateway_call", None)))
    return NightlyPool(**kw)


# ---------------------------------------------------------- the target date


@pytest.mark.parametrize(
    ("when", "expected"),
    [
        # The brief's own example: a window starting 01:45 on the 8th targets
        # the 7th, because 04:00 is the day boundary (task 11's boundary_0400).
        ("2026-09-08 01:45", "2026-09-07"),
        ("2026-09-08 03:15", "2026-09-07"),  # becoming's hour
        ("2026-09-08 03:59", "2026-09-07"),
        ("2026-09-08 04:00", "2026-09-08"),  # the boundary itself
        ("2026-09-08 04:45", "2026-09-08"),  # rhythm-fold, past the boundary
        ("2026-09-08 23:30", "2026-09-08"),
        ("2026-09-08 00:01", "2026-09-07"),
        # D2: a catch-up that fires after noon the following day. The rule is
        # applied to the window's SCHEDULED fire, not to this instant; asked
        # about this instant it answers honestly for this instant.
        ("2026-09-08 14:00", "2026-09-08"),
        ("2026-03-08 03:00", "2026-03-07"),  # a DST spring-forward morning
        ("2026-11-01 03:00", "2026-10-31"),  # a DST fall-back morning
    ],
)
def test_target_date_is_the_service_day_that_ended(when, expected):
    assert target_date_for(at(when)) == day(expected)


def test_target_date_needs_a_local_datetime():
    with pytest.raises(ValueError, match="aware"):
        target_date_for(_dt.datetime(2026, 9, 8, 1, 45))


def test_window_bounds_and_knob_parsing():
    begin, end = window_bounds(day("2026-09-08"))
    assert (begin.hour, begin.minute) == (1, 45)
    assert (end.hour, end.minute) == (4, 45)
    assert parse_window("01:45-04:45") == ("01:45", "04:45")
    assert parse_window(" 1:45 - 4:5 ") == ("01:45", "04:05")
    assert cron_at("01:45") == "45 1 * * *"
    with pytest.raises(ValueError):
        parse_window("01:45")
    with pytest.raises(ValueError):
        parse_window("25:00-04:45")


# ------------------------------------------------------------- the registry


def test_register_is_idempotent_by_name_and_orders_by_the_table():
    first = faculty("becoming", Recorder("becoming"), order=30)
    register(first)
    register(faculty("predict", Recorder("predict"), order=80))
    register(faculty("opinions", Recorder("opinions"), order=10))
    assert [f.name for f in registry()] == ["opinions", "becoming", "predict"]
    again = faculty("becoming", Recorder("becoming"), order=30, timeout_s=99.0)
    register(again)
    assert len([f for f in registry() if f.name == "becoming"]) == 1
    assert next(f for f in registry() if f.name == "becoming").timeout_s == 99.0
    assert unregister("predict") is True
    assert unregister("predict") is False


def test_assemble_skips_a_module_that_is_not_written_yet():
    """Part A ships before Parts B to D: absence is a logged reason, not a crash."""
    faculty_registry.assemble(modules=("becoming", "not_a_module"))
    reasons = faculty_registry.skipped()
    assert "not a module" not in reasons  # the name, not the sentence
    assert "not_a_module" in reasons
    assert "not importable" in reasons["not_a_module"]


def test_assemble_calls_register_faculties(monkeypatch):
    import types

    from mind import nightly

    module = types.ModuleType("mind.fakeengine")
    recorder = Recorder("fake")

    def register_faculties() -> None:
        nightly.register(faculty("fake", recorder, order=1))

    module.register_faculties = register_faculties
    monkeypatch.setitem(__import__("sys").modules, "mind.fakeengine", module)
    out = faculty_registry.assemble(modules=("fakeengine",))
    assert [f.name for f in out] == ["fake"]
    assert faculty_registry.skipped() == {}


def test_order_table_fills_in_an_unplaced_faculty(monkeypatch):
    import sys
    import types

    from mind import nightly

    module = types.ModuleType("mind.fakeengine2")
    module.register_faculties = lambda: nightly.register(
        Faculty(name="episodic", run=Recorder("episodic"), timeout_s=5.0))
    monkeypatch.setitem(sys.modules, "mind.fakeengine2", module)
    out = faculty_registry.assemble(modules=("fakeengine2",))
    assert out[0].order == faculty_registry.ORDER["episodic"]


# ------------------------------------------------------- the pool, in order


def test_the_window_runs_in_order_and_grounds_every_faculty_on_the_target_date(store):
    """The extraction's D3 bug, fixed: nobody consults the wall clock."""
    people = Recorder("people")
    rituals = Recorder("rituals")
    becoming = Recorder("becoming", digest={"day_summary": "a quiet day"})
    p = pool(faculties=[
        faculty("becoming", becoming, order=30),
        faculty("people", people, order=50, deps=("becoming",)),
        faculty("rituals", rituals, order=52, deps=("becoming",)),
    ])
    target = day("2026-09-07")
    out = p.run(store, target_date=target)

    assert [f["name"] for f in out["faculties"]] == ["becoming", "people", "rituals"]
    assert [f["state"] for f in out["faculties"]] == [DONE, DONE, DONE]
    assert out["target_date"] == "2026-09-07"
    for r in (becoming, people, rituals):
        assert r.dates == [target]
        assert r.seen[0][1].target_date == target
    # becoming's digest reaches the faculties that declare it a dependency.
    assert people.seen[0][1].get("day_summary") == "a quiet day"
    assert rituals.seen[0][1].get("day_summary") == "a quiet day"


def test_a_failed_dependency_runs_with_what_exists_and_records_the_gap(store):
    """D1: the pool design needs an explicit 'dep failed' policy. This is it."""
    becoming = Recorder("becoming", raises=RuntimeError("comprehension failed"))
    people = Recorder("people")
    p = pool(faculties=[
        faculty("becoming", becoming, order=30),
        faculty("people", people, order=50, deps=("becoming", "opinions")),
    ])
    out = p.run(store, target_date=day("2026-09-07"))

    states = {f["name"]: f for f in out["faculties"]}
    assert states["becoming"]["state"] == FAILED
    assert "comprehension failed" in states["becoming"]["detail"]
    # The dependent ran anyway...
    assert states["people"]["state"] == DONE
    assert people.dates == [day("2026-09-07")]
    # ...and both gaps are on its row: the one that failed and the one that
    # was never registered at all.
    gaps = states["people"]["outcome"]["gaps"]
    assert "failed" in gaps["becoming"]
    assert gaps["opinions"] == "not registered"
    # And the faculty saw them, so it can say so in its own outcome.
    assert set(people.seen[0][1].gaps) == {"becoming", "opinions"}


def test_dependencies_hold_a_faculty_until_its_dep_is_terminal(store):
    """becoming waits on the digest and opinions the way s4.4's RUN_ORDER says."""
    seen: list[str] = []
    p = pool(size=2, faculties=[
        faculty("opinions", lambda s, d, t: (seen.append("opinions"), {"ok": 1})[1], order=10),
        faculty("becoming", lambda s, d, t: (seen.append("becoming"), {"ok": 1})[1],
                order=30, deps=("opinions",)),
        faculty("episodic", lambda s, d, t: (seen.append("episodic"), {"ok": 1})[1],
                order=56, deps=("becoming",)),
    ])
    p.run(store, target_date=day("2026-09-07"))
    assert seen == ["opinions", "becoming", "episodic"]


# --------------------------------------------------------------- the stamp


def test_the_stamp_is_one_jobs_row_per_faculty_per_target_date(store):
    p = pool(faculties=[faculty("becoming", Recorder("becoming"), order=30)])
    p.run(store, target_date=day("2026-09-07"))

    row = stamp_row(store, "becoming", day("2026-09-07"))
    assert row is not None
    assert row["key"] == "nightly:becoming@2026-09-07" == stamp_name(
        "becoming", day("2026-09-07"))
    assert row["last_status"] == "success"
    assert row["schedule"] == "01:45-04:45"
    assert row["wall_cap_s"] == 5.0
    assert row["after_guards"]["target_date"] == "2026-09-07"
    assert row["after_guards"]["state"] == DONE
    assert row["last_start"] and row["last_end"]
    assert stamped(store, "becoming", day("2026-09-07")) is True
    # A different date is a different row: nothing is finished for the 8th.
    assert stamped(store, "becoming", day("2026-09-08")) is False


def test_a_failure_is_stamped_too_so_the_gap_is_visible(store):
    p = pool(faculties=[faculty("people", Recorder("people", raises=ValueError("nope")),
                                order=50)])
    p.run(store, target_date=day("2026-09-07"))
    row = stamp_row(store, "people", day("2026-09-07"))
    assert row["last_status"] == "error"
    assert stamped(store, "people", day("2026-09-07")) is False
    assert missing_for(store, day("2026-09-07"),
                       [faculty("people", Recorder("x"), order=50)]) == ["people"]


def test_resume_only_missing_across_a_restart_on_the_same_target_date(store):
    """s4.4's re-run guard, and the reason it exists: the integrators are not
    idempotent ('interest deltas re-apply, mood re-nudges', 2026-06-11)."""
    becoming = Recorder("becoming")
    people = Recorder("people", raises=RuntimeError("killed"))
    target = day("2026-09-07")
    first = pool(faculties=[
        faculty("becoming", becoming, order=30),
        faculty("people", people, order=50),
    ])
    first.run(store, target_date=target)
    assert becoming.seen and people.seen

    # The brain restarts; the window is armed again for the SAME target date.
    becoming2 = Recorder("becoming")
    people2 = Recorder("people")
    second = pool(faculties=[
        faculty("becoming", becoming2, order=30),
        faculty("people", people2, order=50),
    ])
    out = second.run(store, target_date=target)

    states = {f["name"]: f for f in out["faculties"]}
    assert states["becoming"]["state"] == SKIPPED
    assert states["becoming"]["detail"] == "already done for this target date"
    assert becoming2.seen == []           # not re-integrated
    assert states["people"]["state"] == DONE
    assert people2.dates == [target]      # the missing one ran, on the same date
    assert stamped(store, "people", target) is True


def test_a_new_night_targets_a_new_date_and_re_runs_everything(store):
    becoming = Recorder("becoming")
    p = pool(faculties=[faculty("becoming", becoming, order=30)])
    p.run(store, target_date=day("2026-09-07"))
    p.run(store, target_date=day("2026-09-08"))
    assert becoming.dates == [day("2026-09-07"), day("2026-09-08")]


def test_only_runs_a_named_subset(store):
    a, b = Recorder("a"), Recorder("b")
    p = pool(faculties=[faculty("a", a, order=1), faculty("b", b, order=2)])
    out = p.run(store, target_date=day("2026-09-07"), only=["b"])
    states = {f["name"]: f["state"] for f in out["faculties"]}
    assert states == {"a": SKIPPED, "b": DONE}
    assert a.seen == []


# ------------------------------------------------------------- the timeout


def hang(store, digest, target_date):  # pragma: no cover - killed by the pool
    time.sleep(60)
    return {"never": True}


def quick(store, digest, target_date):
    return {"ok": True, "pid_differs": True}


@pytest.mark.filterwarnings("ignore:This process .* fork.*:DeprecationWarning")
def test_a_timeout_kills_that_faculty_alone_and_the_others_still_run(store):
    """The rules' per-job hard timeout, as a signal to ONE child.

    `fork` here so the faculties in this file need no pickling; the shipped
    pool spawns. What is being tested is the same either way: the parent stops
    waiting, SIGTERMs that child, records exit 124, and carries on.
    """
    p = NightlyPool(
        store_factory=lambda: store,
        size=1,
        start_method="fork",
        faculties=[
            faculty("slow", hang, order=10, timeout_s=0.5),
            faculty("fast", quick, order=20),
        ],
    )
    out = p.run(store, target_date=day("2026-09-07"))
    states = {f["name"]: f for f in out["faculties"]}
    assert states["slow"]["state"] == TIMEOUT
    assert states["slow"]["exit_code"] == TIMEOUT_EXIT_CODE
    assert "timed out after 0.5s" in states["slow"]["detail"]
    assert states["fast"]["state"] == DONE           # the tree was not killed
    assert stamp_row(store, "slow", day("2026-09-07"))["last_status"] == "timeout"
    assert stamped(store, "fast", day("2026-09-07")) is True


def test_the_next_night_does_not_re_run_what_finished_for_that_date(store):
    """The timed-out one comes back; the completed one does not."""
    target = day("2026-09-07")
    stamp(store, FacultyRun(name="fast", state=DONE, started=time.time(),
                            ended=time.time()), target, writer="test")
    stamp(store, FacultyRun(name="slow", state=TIMEOUT, started=time.time(),
                            ended=time.time()), target, writer="test")
    fast, slow = Recorder("fast"), Recorder("slow")
    p = pool(faculties=[faculty("slow", slow, order=10), faculty("fast", fast, order=20)])
    out = p.run(store, target_date=target)
    states = {f["name"]: f["state"] for f in out["faculties"]}
    assert states == {"slow": DONE, "fast": SKIPPED}
    assert fast.seen == []
    assert slow.dates == [target]


def boom(store, digest, target_date):  # pragma: no cover - dies in the child
    raise SystemExit(3)


@pytest.mark.filterwarnings("ignore:This process .* fork.*:DeprecationWarning")
def test_a_child_that_dies_is_a_failed_row_not_a_dead_window(store):
    p = NightlyPool(
        store_factory=lambda: store, size=1, start_method="fork",
        faculties=[faculty("boom", boom, order=10), faculty("fast", quick, order=20)],
    )
    out = p.run(store, target_date=day("2026-09-07"))
    states = {f["name"]: f["state"] for f in out["faculties"]}
    assert states["boom"] == FAILED
    assert states["fast"] == DONE


# ------------------------------------------------- tier, priority, the hold


def test_every_faculty_carries_its_tier_and_priority_onto_its_calls(store):
    """D5's new design: Tier A at priority 2 in the window, Tier B at 1 for
    the taste verdicts and predict. The pool forces both; a faculty cannot
    promote itself out of the yield rule."""
    calls: list[dict] = []

    def gateway_call(req: dict) -> dict:
        calls.append(dict(req))
        return {"ok": True}

    def ask(store, digest, target_date):
        digest.gateway.complete_json([{"role": "user", "content": "?"}], {"type": "object"})
        return {"asked": True}

    p = pool(gateway_call=gateway_call, faculties=[
        faculty("becoming", ask, order=30),                       # Tier A, 2
        faculty("predict", ask, order=80, tier="b", priority=1),  # Tier B, 1
    ])
    p.run(store, target_date=day("2026-09-07"))
    assert [(c["tier"], c["priority"]) for c in calls] == [("a", 2), ("b", 1)]


def test_the_ambient_hold_blocks_a_window_faculty_tier_a_call(store):
    """`REWRITE-PLAN.md` 6.1 and task 14 Part D.10: the gateway keys the hold
    on tier and priority, so the window is held exactly like the appraiser --
    with no registry it could be left off."""
    from brain.gateway import AmbientHeld, GatewayConfig, ModelGateway, TierConfig
    from brain.scheduler import SpeechHold

    hold = SpeechHold()
    #: Spelled out: `GatewayConfig.default()` was removed, because a service
    #: URL has no code default (147 B.2). `_gateway_call_through` replaces the
    #: call below, so neither address is dialled.
    config = GatewayConfig(
        a=TierConfig(base_url="http://127.0.0.1:9000", served_model_name="tier-a"),
        b=TierConfig(base_url="http://127.0.0.1:9004", served_model_name="tier-b"),
    )
    gateway = ModelGateway(config=config, ambient_hold=hold)
    call = _gateway_call_through(gateway)

    outcomes: list[str] = []

    def ask(store, digest, target_date):
        try:
            digest.gateway.complete_json([{"role": "user", "content": "?"}], {})
        except Exception as exc:  # noqa: BLE001
            outcomes.append(type(exc).__name__)
            return {"held": True, "why": str(exc)}
        return {"held": False}

    hold.hold("speaking")
    p = pool(gateway_call=call, faculties=[faculty("becoming", ask, order=30)])
    out = p.run(store, target_date=day("2026-09-07"))
    assert outcomes == ["GatewayHeld"]
    assert out["faculties"][0]["outcome"]["held"] is True
    assert "speaking" in out["faculties"][0]["outcome"]["why"]
    assert AmbientHeld is not None  # the type the gateway raised, named here


def _gateway_call_through(gateway):
    """Issue the pool's request against a real gateway, synchronously.

    The brain's own `gateway_caller` submits to the running loop; this is the
    same two lines without one, which is all the hold test needs: the refusal
    happens at `_check_ambient_hold`, before any socket.
    """
    import asyncio

    from brain.gateway import JsonRequest

    def call(req: dict) -> dict:
        async def issue():
            return await gateway.complete_json(JsonRequest(
                tier=req["tier"], priority=req["priority"], deadline_s=None,
                tags={"consumer": "nightly"},
                messages=list(req.get("messages") or []),
                schema=dict(req.get("schema") or {}),
            ))

        return asyncio.run(issue())

    return call


# ------------------------------------------------- the per-faculty timeouts


#: What `docs/rules/mind-faculties.md` gives as a *wall cap*, faculty by
#: faculty, with the line each number comes from. The doc has exactly two of
#: them: s1's per-job 1800 s (`scheduler.py:34,255-258`), which is the ceiling
#: for the window as a whole and never one faculty's kill, and s4.4's per-child
#: 900 s (`becoming.py:307-322`), which every child of the nightly pass ran
#: under and which the pool makes the per-faculty timeout. Every *other* number
#: the doc calls a timeout is a call deadline -- s4 90 s, s5 60 s, s6 90 s,
#: s7 60 s, s9 8 s, s21 60 s, s22 30 s -- carried by each engine module as
#: `MODEL_TIMEOUT_S` and never as a kill: becoming alone makes one comprehend
#: plus up to eight integration calls at 90 s, so a 90 s faculty cap would kill
#: every night before it finished. Where the rules give a faculty no cap of its
#: own, the number is the one that pass justifies (Parts C and D), and
#: `BRAIN_NIGHTLY_TIMEOUTS` overrides any of them by name.
RULE_TIMEOUTS: dict[str, tuple[float, str]] = {
    # becoming's `after:` guards. Their own jobs (s1.1, jobs.yaml:88-92 and
    # 79-83) ran under s1's 1800 s, which is this window's ceiling, so as peers
    # in the pool they take the same per-child cap as everything else.
    "daily_digest": (900.0, "s4.4, becoming.py:307-322"),
    "opinions": (900.0, "s4.4, becoming.py:307-322"),
    # The pass itself and its children (s4.4's RUN_ORDER), all at the cap the
    # rules put on a child: "an infinite hang would block EVERY future run".
    "becoming": (900.0, "s4.4, becoming.py:307-322"),
    "mood_integrate": (900.0, "s4.4, becoming.py:307-322"),
    "people": (900.0, "s4.4, becoming.py:307-322"),
    "rituals": (900.0, "s4.4, becoming.py:307-322"),
    "intentions": (900.0, "s4.4, becoming.py:307-322"),
    # Task 324. s4.4's `goals` slot is one of becoming's children in RUN_ORDER
    # ("interests before goals"), so it takes the same per-child cap as its
    # peers; s12's model call has no deadline of its own, and `MODEL_TIMEOUT_S`
    # (90 s) is what `call_json` gives it -- the call's give-up, not the
    # faculty's kill, exactly as for `curiosity` below.
    "goals": (900.0, "s4.4, becoming.py:307-322"),
    # BRIEF 450. s4.4's `interests` slot (ORDER 44, "interests before goals").
    # No rule: s13's pass is model-free arithmetic over one row and three
    # bounded scans, so it takes `predict`'s short cap.
    "interests": (120.0, "no rule (brief 450: model-free, three bounded scans)"),
    # 541 (topic pages, landing 1). ORDER 45. No rule: filing by key is
    # model-free over the keyed rows, so it takes the same short cap.
    "pages": (120.0, "no rule (541: model-free filing by key)"),
    # 543 (topic pages, landing 3). ORDER 62, one model call per due page, in
    # becoming's shape: the rules' 900 s cap, the leg's own deadline inside it.
    "page_cards": (900.0, "s4.4, becoming.py:307-322 (543: the card writer)"),
    # Task 20 Part B.4. s4.4's `curiosity` slot is one of becoming's children in
    # RUN_ORDER, so it takes the same per-child cap as its peers; s11's own
    # "timeout 90" is the model call's deadline, not the faculty's kill.
    "curiosity": (900.0, "s4.4, becoming.py:307-322"),
    "episodic": (900.0, "s4.4, becoming.py:307-322"),
    "concepts": (900.0, "s4.4, becoming.py:307-322"),
    "self_intentions": (900.0, "s4.4, becoming.py:307-322"),
    # 739: `predict` (120 s, model-free scoring) is retired: no nightly pass.
    # No rule: the five reflective passes ran on an inner-voice daemon thread
    # with no cap at all. s10's numbers (900 / 1500 / 600 / 1800 / 900 s) are
    # refractories -- the gap between passes -- and their nightly halves here
    # are deterministic: arm expiry, a prune, a count, the 0.98 decay.
    # Task 20 Part B.1. Rule 160 gives the fold no cap of its own; it is
    # deterministic arithmetic over one day of samples plus a threshold over the
    # occurrence ledger, with no model call, so it takes a short one.
    "rhythm_fold": (60.0, "no rule (rule 160 gives the fold no cap; it is model-free)"),
    # BRIEF 381. No rule: the old activity ledger had no nightly half. The fold
    # moves the closed days' sightings into the ledger -- arithmetic over one
    # state row, no model -- so it takes `rhythm_fold`'s short cap beside it.
    "seen_activity_fold": (60.0, "no rule (brief 381's fold is model-free)"),
    # Task 141 commit 2. No rule: design 3.10 names the posteriors and no deadline.
    # Deterministic arithmetic over one cursor's worth of `social.outcome` rows plus
    # a multiply per person, no model call, so it takes `rhythm_fold`'s short one --
    # the two are the window's pair of model-free folds, at orders 97 and 98.
    "receptivity": (60.0, "no rule (design 3.10 gives no cap; it is model-free)"),
    # BRIEF 325. No rule: `personality.md` 3.8 names the gains and no deadline.
    # The THIRD model-free fold, at order 99 beside the pair above: one cursor's
    # worth of `social.outcome` rows, a multiply per origin and a clamp, no model
    # call, so it takes the same short cap for the same reason.
    "motive_gains": (60.0, "no rule (personality.md 3.8 gives no cap; it is model-free)"),
    # BRIEF 456. No rule: s4.4's `correspond` slot (ORDER 70) is the nightly
    # note, a deterministic gather of ledger rows and one agenda write, no
    # model call, so it takes the model-free folds' short cap.
    "correspond": (60.0, "no rule (brief 456's note is model-free)"),
    # BRIEF 730 (3): one Tier A call over his turns of the day; the call's
    # deadline plus a minute, as reflect's.
    "followups": (300.0, "no rule (brief 730's 240 s call) + 60 s"),
    # Task 20 Part C, the two weekly jobs. s18 gives reflect "timeout 120"; s17
    # gives eras no number of its own and borrows becoming's 90 s. Each faculty
    # cap is the call's deadline plus a minute, so a model that answers at the
    # limit is not killed by its own wrapper.
    "reflect": (180.0, "s18 reflect.py:42-43 (120 s call) + 60 s"),
    "eras": (150.0, "s17 (no cap; becoming's 90 s call) + 60 s"),
    "loom": (60.0, "no rule (s10's 900 s is a refractory)"),
    "reverie": (60.0, "no rule (s10's 1500 s is a refractory)"),
    "replay": (60.0, "no rule (s10's 600 s is a refractory)"),
    "preoccupation": (60.0, "no rule (s10's 1800 s is a refractory)"),
    "belief": (60.0, "no rule (s10's 900 s is a refractory/tally window)"),
    # No rule: their own jobs ran under s1's blanket 1800 s. s21's 60 s
    # (briefing-summarize.py:40-41) is the digest call's deadline, kept as
    # `MODEL_TIMEOUT_S` with the faculty's cap above it; s22's 30 s
    # (music-scrobble.py:23-45) is a `roon.sh` subprocess deadline.
    "briefing": (120.0, "no rule (s21's 60 s is the digest call)"),
    "music": (60.0, "no rule (s22's 30 s is the roon subprocess)"),
    # BRIEF 686. No rule: the soul's nightly edit is up to two 120 s calls per
    # change and saves each proposal as it is made, so it takes s1's window
    # ceiling.
    "soul": (1800.0, "no rule (brief 686: s1's 1800 s window ceiling)"),
    # BRIEF 702b: deterministic, one row read and one written; no model call.
    "standing_objects": (60.0, "no rule (702b: a deterministic fold, no model call)"),
    # BRIEF 826: deterministic, one read of the person rows and a write per row
    # retired; no model call.
    "people_expiry": (60.0, "no rule (826: a deterministic retirement, no model call)"),
    # BRIEF 831: deterministic, one read of `state`, a range read of the old
    # object rows and a delete per chunk; no model call.
    "objects_expiry": (120.0, "no rule (831: a deterministic delete, no model call)"),
}


def test_every_faculty_timeout_is_the_rules_number():
    """s1.2 and s4.4: the pool's per-faculty kill is the rules' per-child cap.

    The registry is the thing under test, not the constants: an engine that
    changes its `timeout_s` changes what the window kills, so the number moves
    only with a rules line to move it.
    """
    live = faculty_registry.assemble()
    assert faculty_registry.skipped() == {}
    assert {f.name for f in live} == set(RULE_TIMEOUTS)
    assert {f.name: f.timeout_s for f in live} == {
        name: seconds for name, (seconds, _) in RULE_TIMEOUTS.items()
    }
    # Nothing may exceed s1's 1800 s, the window's own ceiling.
    assert max(f.timeout_s for f in live) <= 1800.0


# ------------------------------------------ F2: `ok: false` is a gap, not a success
#
# Task 18 Part F, finding F2, and the planning session's ruling of 2026-09-07,
# verbatim: "`ok: false` is a gap, not a success. The stamp records the
# outcome, downstream faculties see it in `digest.gaps`, and the resume guard
# retries it on the next window for that target date. Record it as a
# correction to A.4's stamping shape."
#
# What it cost on the night of 2026-09-06: becoming's comprehension failed at
# its deadline, becoming returned `{"ok": False, ...}`, the pool stamped
# `success`, and `digest.gaps` was empty for all seven faculties downstream of
# it -- the three that noticed said so in their own outcomes instead, and the
# resume guard would have called becoming done for that date for ever.


@pytest.mark.parametrize(
    ("outcome", "expected"),
    [
        ({"ok": False, "error": "the tier went away"}, FAILED),
        ({"ok": True, "skipped": "no texture and no summary"}, DONE),
        ({"ok": True}, DONE),
        ({"scored": 0}, DONE),          # no `ok` key at all: unchanged
        ({"ok": 0}, DONE),              # only an explicit False counts
        (None, DONE),
    ],
)
def test_only_an_explicit_ok_false_demotes_a_run(outcome, expected):
    assert failed_outcome(DONE, outcome) == expected
    # A state that was never `done` is never touched by this rule.
    assert failed_outcome(TIMEOUT, outcome) == TIMEOUT
    assert failed_outcome(SKIPPED, outcome) == SKIPPED
    assert OK_KEY == "ok"


def test_a_faculty_that_returns_ok_false_is_stamped_error_and_is_a_gap(store):
    """F2's whole shape in one window: the stamp, the gap, the resume.

    `becoming` runs, its model call fails, and it returns an outcome saying so
    rather than raising -- which is what a faculty is supposed to do (D1: the
    window is worth more than one faculty's call). Before this fix that was a
    terminal success.
    """
    target = day("2026-09-07")
    becoming = Recorder("becoming", outcome={
        "ok": False, "action": "comprehend", "error": "GatewayFailed: DeadlineExceeded"})
    people = Recorder("people")
    p = pool(faculties=[
        faculty("becoming", becoming, order=30),
        faculty("people", people, order=50, deps=("becoming",)),
    ])
    out = p.run(store, target_date=target)

    states = {f["name"]: f for f in out["faculties"]}
    assert states["becoming"]["state"] == FAILED
    assert states["becoming"]["outcome"]["ok"] is False       # the outcome is kept whole
    assert "DeadlineExceeded" in states["becoming"]["detail"]

    # The stamp records the outcome, and it is not a success.
    row = stamp_row(store, "becoming", target)
    assert row["last_status"] == "error"
    assert row["after_guards"]["outcome"]["error"].endswith("DeadlineExceeded")
    assert row["after_guards"]["state"] == FAILED
    assert stamped(store, "becoming", target) is False

    # The dependant ran (D1) and saw the gap -- which on the night it did not.
    assert states["people"]["state"] == DONE
    assert states["people"]["outcome"]["gaps"]["becoming"].startswith("failed")
    assert people.seen[0][1].gaps["becoming"].startswith("failed")


def test_the_resume_guard_retries_an_ok_false_faculty_on_the_same_date(store):
    """"the resume guard retries it on the next window for that target date"."""
    target = day("2026-09-07")
    outcomes = [{"ok": False, "error": "tier a is down"}, {"ok": True, "action": "comprehend"}]

    class Flaky:
        def __init__(self) -> None:
            self.runs = 0

        def __call__(self, store, digest, target_date):
            self.runs += 1
            return outcomes[min(self.runs - 1, len(outcomes) - 1)]

    becoming, people = Flaky(), Recorder("people")
    specs = [faculty("becoming", becoming, order=30),
             faculty("people", people, order=50, deps=("becoming",))]

    pool(faculties=specs).run(store, target_date=target)
    assert becoming.runs == 1 and len(people.seen) == 1
    assert stamp_row(store, "becoming", target)["last_status"] == "error"
    assert missing_for(store, target, specs) == ["becoming"]

    # The same date, armed again: becoming runs, and it is the only one that
    # does -- `people` finished for this date and its integrations are not
    # idempotent ("interest deltas re-apply, mood re-nudges", 2026-06-11).
    out = pool(faculties=specs).run(store, target_date=target)
    states = {f["name"]: f["state"] for f in out["faculties"]}
    assert becoming.runs == 2 and len(people.seen) == 1
    assert states == {"becoming": DONE, "people": SKIPPED}
    assert stamped(store, "becoming", target) is True
    assert missing_for(store, target, specs) == []


# --------------------------------------- F3: the pool's RPC, on the streamed path


class _RecordingGateway:
    """A brain-side gateway with one or both JSON paths."""

    def __init__(self, *, streaming: bool = True) -> None:
        self.seen: list[tuple[str, Any]] = []
        if not streaming:
            # An older brain: the attribute is simply not there, which is what
            # `gateway_caller` looks for.
            self.stream_json = None

    async def stream_json(self, req):
        self.seen.append(("stream_json", req))
        return {"day_summary": "the day of the streamed call"}

    async def complete_json(self, req):
        self.seen.append(("complete_json", req))
        return {"day_summary": "the day of the blocking call"}


def _through_the_rpc(gateway, request: dict) -> tuple[dict, Any]:
    """Run one pool request through the real `gateway_caller`, off a loop."""
    import asyncio
    import threading

    from brain.scheduler.nightly import gateway_caller

    loop = asyncio.new_event_loop()
    thread = threading.Thread(target=loop.run_forever, daemon=True)
    thread.start()
    try:
        return gateway_caller(gateway, loop)(dict(request)), gateway.seen[-1]
    finally:
        loop.call_soon_threadsafe(loop.stop)
        thread.join(timeout=5)


def test_a_streamed_json_call_goes_out_streamed_and_asks_for_the_exemption():
    """[F3] "stream it so the exempt-past-prefill rule applies".

    The tag is the same one `Brain._summary_completion` sets on the backstop
    fold (task 18 Part E): abort me freely while I am prefilling, leave me
    alone once my first token is out. Only a streaming call can ever earn it,
    which is why this path exists at all.
    """
    from brain.gateway import AMBIENT_EXEMPT_TAG, EXEMPT_PAST_PREFILL

    gateway = _RecordingGateway()
    out, (method, req) = _through_the_rpc(gateway, {
        "method": "stream_json", "tier": "a", "priority": 2, "deadline_s": 298.6,
        "messages": [{"role": "user", "content": "the day"}],
        "schema": {"type": "object"}, "schema_name": "digest",
        "max_tokens": 1600, "consumer": "becoming.comprehend",
    })
    assert method == "stream_json"
    assert out == {"day_summary": "the day of the streamed call"}
    assert (req.tier, req.priority, req.deadline_s) == ("a", 2, 298.6)
    assert req.schema_name == "digest" and req.max_tokens == 1600
    assert req.tags[AMBIENT_EXEMPT_TAG] == EXEMPT_PAST_PREFILL
    assert req.tags["consumer"] == "becoming.comprehend"
    assert req.tags["component"] == "nightly"


def test_a_gateway_with_no_streaming_json_path_falls_back():
    """[F3] a night that comprehends without the exemption beats a night that
    does not comprehend."""
    gateway = _RecordingGateway(streaming=False)
    out, (method, req) = _through_the_rpc(gateway, {
        "method": "stream_json", "tier": "a", "priority": 2, "deadline_s": 90.0,
        "messages": [{"role": "user", "content": "the day"}],
        "schema": {"type": "object"}, "schema_name": "digest",
        "consumer": "becoming.comprehend",
    })
    assert method == "complete_json"
    assert out == {"day_summary": "the day of the blocking call"}
    assert "ambient_exempt" not in req.tags


def test_the_proxy_offers_both_json_paths_with_one_signature():
    """The faculty's side: `GatewayProxy.stream_json` is `complete_json` with
    one word changed, so `becoming.call_json(stream=True)` is the only place
    that has to know which one it wants."""
    from mind.nightly import GatewayProxy

    sent: list[dict] = []

    def send(req: dict) -> dict:
        sent.append(dict(req))
        return {"ok": True, "value": {"day_summary": "x"}}

    proxy = GatewayProxy(send, "a", 2)
    args = ([{"role": "user", "content": "?"}], {"type": "object"})
    kwargs = {"schema_name": "digest", "max_tokens": 1600, "deadline_s": 298.6,
              "consumer": "becoming.comprehend"}
    assert proxy.stream_json(*args, **kwargs) == proxy.complete_json(*args, **kwargs)
    assert [r["method"] for r in sent] == ["stream_json", "complete_json"]
    assert sent[0] == {**sent[1], "method": "stream_json"}
    # Tier and priority are still the pool's on both paths.
    assert all((r["tier"], r["priority"]) == ("a", 2) for r in sent)
