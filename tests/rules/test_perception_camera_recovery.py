"""BRIEF 275 STEP 3: the camera recovery ladder, red first, and offline.

`docs/tasks/275-the-boxes-fix-the-camera-themselves.md` steps 2 and 3, against
`perception/src/perception/camera_recovery.py`.

THE DEFECT, AND THE RED IT WAS SEEN AS. On the pre-fix tree the 2026-10-23
stall driven by the production path -- a frozen camera, then a refused fetch,
625 s of it -- wrote 62 `camera_fault` rows and **0** `camera_recovery` and
**0** `app_restart_requested`: the only automatic path was
`ingest_head.AppRestarter`, whose `if health.state != CAMERA_DARK: return None`
covers 4 of 47 outages all-time and none of that stall. Every arm below was
first run against the pre-fix tree with the module absent.

**NOTHING HERE CAN REACH THE REAL PI, AND IT IS NOT A PROMISE, IT IS FOUR
MECHANISMS.**

  1. The daemon's app routes and the camera route are served by
     `tests/rules/test_camera_heal.py`'s `FakeRobot`, a REAL loopback HTTP
     server on a port it binds itself, reached through the ladder's REAL
     `_get`/`_post` -- so the real parsers run against the robot's own shapes
     (the bare `null` from `stop-current-app`, the 400 "An app is already
     running" while the state is `running` or `stopping`). The one route it
     does not have is the shell's `/status`, which is where rung 1 reads the
     app name to start back; that route, and only that route, is answered
     inline by `_pi_get` below, by the same `$.app` path
     `tools/camera_wayback.sh` reads (`json_get "$STATUS" app`).
  2. `tests/conftest.py`'s session-wide outbound-socket guard refuses any
     AF_INET connect to an address this process did not bind, so a ladder built
     with the DEFAULT `Config` -- whose `camera_url` and `daemon_base` are
     192.168.88.2 -- cannot dial the robot even if an arm forgot to inject.
  3. That guard "does not reach a subprocess ... this patch is this
     interpreter's only" (`tests/conftest.py:377-378`, blob
     f67a4a8ce885fd12f2442e196f92a481cf29e074), so rung 2's spawner carries
     its own refusal: `camera_recovery._run_ssh` raises under `pytest` before
     `subprocess.run` is reached, and
     `test_the_ssh_spawner_refuses_under_pytest_and_no_env_lifts_it` drives it.
  4. Rung 2's key and target come from env names with NO code default, and
     `_ladder`'s `env` parameter defaults to the empty `NO_PI_ENV`, pinned by
     `inspect.signature` in
     `test_the_stubs_carry_the_production_signatures_and_the_default_cannot_reach_the_pi`
     -- so an arm that names nothing builds no argv at all.
"""

from __future__ import annotations

import datetime as _dt
import functools
import http.client
import inspect
import json
import pathlib
from typing import Any

import pytest
from perception.camera_recovery import (
    APP_STATUS_PATH,
    ATTEMPTS_PER_HOUR,
    BOUND_S,
    HOUR_S,
    MIN_ATTEMPT_GAP_S,
    OUTCOME_COOLING_DOWN,
    OUTCOME_FRAME_RETURNED,
    OUTCOME_NO_FRAME,
    OUTCOME_REFUSED_FIRING,
    OUTCOME_REFUSED_RATE,
    OUTCOME_REFUSED_SECOND_ACTUATOR,
    OUTCOME_REFUSED_SECOND_ACTUATOR_BLIND,
    OUTCOME_UNAVAILABLE,
    OUTCOMES,
    RUNG1_AFTER_S,
    RUNG2_AFTER_S,
    RUNG3_AFTER_S,
    RUNG_APP_WAY_BACK,
    RUNG_DAEMON_RESTART,
    RUNG_GIVE_UP,
    SHELL_STATUS_PATH,
    SSH_KEY_ENV,
    SSH_TARGET_ENV,
    START_PATH,
    STOP_PATH,
    CameraRecoveryLadder,
)
from perception.ingest_head import (
    CAMERA_ERROR,
    CAMERA_FROZEN,
    CAMERA_OK,
    Config,
    HeadIngest,
)
from perception.row_keys import (
    CAMERA_HEAL_DECIDED_EVENT,
    CAMERA_HEAL_OUTCOME_EVENT,
    CAMERA_RECOVERED,
    CAMERA_RECOVERY,
    CAMERA_WAYBACK,
)
from perception.tick import PerceptionTick, StoreNotYet

from perception import camera_recovery as cr

# `FakeRobot` ITSELF is imported -- the fake Pi is not re-spelled here -- and
# only its LIFECYCLE is local, as the `pi` fixture below. `test_camera_heal`'s
# own `robot` fixture cannot simply be imported under another name: a fixture
# is registered under the name of the FUNCTION, not the name it is bound to, so
# an aliased import registers nothing (driven: `pi` came back "fixture not
# found" for all eight arms); and importing it AS `robot` is `F811` in every
# arm that takes it as a parameter, because the parameter shadows the import.
# Six lines of teardown is the cheaper of the two, and the thing a second
# speller would be -- the fake robot -- is the same class.
from tests.rules.test_camera_heal import Clock, FakeRobot, build_watcher

# The fixtures brief 274 left, reused rather than re-spelled: a second copy of
# a response script factory is a second place a script can be attached to the
# wrong connection (task 229's own note on `_script_factory`). `dark_response`
# is the one of them NOT taken: the 2026-10-23 stall was `frozen` throughout
# and never `dark`, so an arm here that served a 503 would be testing a kind
# this fixture is not about. The trigger covers all three kinds; the FIXTURE
# is the brief's.
from tests.rules.test_perception_ingest import (  # noqa: F401  (fixtures reused)
    CountingDecoder,
    FakeClock,
    LogLedger,
    RecordingStage,
    _install,
    _raising,
    _run,
    _script_factory,
    _tick_for,
    frame_response,
    not_modified,
)

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]

#: WHAT AN ARM THAT NAMES NOTHING GETS: no key, no target, no argv. Pinned by
#: `inspect.signature` below, the shape `tests/test_four_gates.py:3707-3712`
#: uses for `_stub_make`'s `docker` default -- "a pin for a value a census
#: cannot reach".
NO_PI_ENV: dict[str, str] = {}


def _no_heal(table: str, where: Any = None, order: Any = None,
             limit: Any = None) -> list[dict]:
    """A store that ANSWERED and holds no brain-side heal.

    `_ladder`'s default read leg, and it is a real answer and not a stand-in
    for an absent one: `[]` from `query` means "I asked the brain's own rows
    and there are none inside the window", which is the state the live box is
    in (`BRAIN_CAMERA_HEAL_ARM` absent, the watcher disarmed). The arms that
    are ABOUT the interlock pass their own reader; the arms about the WALK
    would otherwise every one of them be refused by a blind interlock, which
    is a different test wearing their names.
    """
    return []


# ---------------------------------------------------------------- the harness


@pytest.fixture
def pi():
    """`FakeRobot`s, stopped at teardown. The fake itself is
    `tests/rules/test_camera_heal.py`'s; this is only its lifecycle."""
    made: list[FakeRobot] = []

    def build(**kwargs: Any) -> FakeRobot:
        bot = FakeRobot(**kwargs)
        made.append(bot)
        return bot

    yield build
    for bot in made:
        bot.stop_server()


class SshRecorder:
    """Rung 2's spawner, stubbed, with its production signature.

    `rc` is what the stub reports and it DEFAULTS TO A REFUSAL, not a success:
    an arm that does not say what sudo did gets "sudo said no", because the
    reading that would let a wrong default pass unnoticed is the hopeful one.
    """

    def __init__(self, rc: int | None = 1, text: str = "sudo: a password is required") -> None:
        self.rc = rc
        self.text = text
        self.argvs: list[tuple[str, ...]] = []

    def __call__(self, argv: tuple[str, ...], timeout: float) -> tuple[int | None, str]:
        self.argvs.append(tuple(argv))
        return self.rc, self.text


#: THE REAL `http.client.HTTPConnection`, SAVED AT IMPORT, AND WHY IT HAS TO BE.
#: The camera feed's stub (`_install`) patches `perception.ingest_head.http.
#: client.HTTPConnection` -- and that is not a per-module alias, it is the one
#: `http.client` module object, which `urllib.request` also builds its
#: connections from. So while the camera is being faked, the ladder's own
#: control-plane calls would go through the camera's fake too: a frozen-camera
#: script would answer `stop-current-app`, and a RAISING stub would turn the
#: daemon's routes into `AttributeError: no attribute 'debuglevel'` from inside
#: urllib. `_real_http` restores the real class for the duration of ONE
#: control-plane call, so the two subjects -- the camera's feed and the
#: daemon's routes -- are faked by the two different things that own them.
_REAL_HTTP_CONNECTION = http.client.HTTPConnection


def _real_http(fn):
    """Run `fn` with the real `http.client.HTTPConnection` in place.

    `functools.wraps` is not cosmetic here: the safety arm compares
    `inspect.signature` of these doubles against the production functions, and
    a wrapper without it reports `(*args, **kwargs)` and would pass that
    comparison while binding nothing.
    """
    @functools.wraps(fn)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        import perception.ingest_head as ih
        faked = ih.http.client.HTTPConnection
        ih.http.client.HTTPConnection = _REAL_HTTP_CONNECTION
        try:
            return fn(*args, **kwargs)
        finally:
            ih.http.client.HTTPConnection = faked
    return wrapper


def _pi_get(bot: FakeRobot):
    """The ladder's `get`, with the ONE route `FakeRobot` does not serve.

    Everything but the shell's `/status` goes through the ladder's real `_get`
    to the real loopback server, so the real parser reads the daemon's real
    bytes. `/status` is answered here with the two fields the hand tool reads
    off it -- `$.app` and `$.health.camera` -- and `$.app` is `bot.app`, which
    the fake's own `start-app` route assigns, so the app name the ladder starts
    back is the name the fake really has.
    """
    def get(url: str, timeout: float) -> tuple[int | None, str, str | None]:
        if url.endswith(SHELL_STATUS_PATH):
            if bot.app is None:
                return 200, json.dumps({"health": {"camera": "fault"}}), None
            return 200, json.dumps({"app": bot.app, "health": {"camera": "fault"}}), None
        return _real_http(cr._get)(url, timeout)
    return get


def _ladder(bot: FakeRobot | None, clock: FakeClock, *, env: dict[str, str] = NO_PI_ENV,
            query: Any = _no_heal, arm: bool = True, run_ssh: Any = None,
            wall: Any = None) -> tuple[CameraRecoveryLadder, Config]:
    """A ladder pointed at the fake robot, with every real parser in play."""
    if bot is None:
        cfg = Config()
        get = post = None
    else:
        base = f"http://127.0.0.1:{bot.port}"
        cfg = Config(camera_url=f"{base}/camera/latest.jpg", daemon_base=base)
        get, post = _pi_get(bot), _real_http(cr._post)
    ladder = CameraRecoveryLadder(
        cfg, clock=clock, wall=(wall or (lambda: 1_700_000_000.0)),
        get=get, post=post, run_ssh=run_ssh, query=query, arm=arm, env=env,
    )
    return ladder, cfg


def _tick_with(ladder: CameraRecoveryLadder, cfg: Config, clock: FakeClock,
               ledger: LogLedger, stage: RecordingStage) -> PerceptionTick:
    """`_tick_for`'s tick with the ladder attached and the fake's own config."""
    return PerceptionTick(
        cfg, ingest=HeadIngest(cfg, decoder=CountingDecoder(), clock=clock),
        stages=[stage], ledger=ledger, clock=clock, recovery=ladder,
        sleep=lambda s: clock.advance(s),
    )


def _drive(tick: PerceptionTick, clock: FakeClock, bot: FakeRobot, seconds: float,
           *, step: float = 0.5) -> None:
    """Tick for `seconds`, reaping the fake daemon's stopped app as its own does.

    `test_camera_heal.drive_stop` hangs that reap on its `Clock`'s `hooks`;
    `FakeClock` has none, so it is driven here. WITHOUT IT THE FAKE NEVER
    LEAVES `stopping` -- which is the WEDGE, not a walk, and a walk measured
    against it would record every rung 1 as a 60 s stop ceiling.
    """
    end = clock.t + seconds
    while clock.t < end:
        tick.tick()
        clock.advance(step)
        if bot.state == "stopping":
            bot.poll_stop_progress()


def _rows(ledger: LogLedger) -> list[dict[str, Any]]:
    return [r for r in ledger.rows if r["event"] == CAMERA_RECOVERY]


def _frozen_then_refused(monkeypatch, clock: FakeClock, ledger: LogLedger,
                         stage: RecordingStage, tick: PerceptionTick) -> None:
    """THE 2026-10-23 STALL, BY THE PRODUCTION PATH. One fresh frame, a 304
    streak until the camera is `frozen`, then a refused fetch until it is
    `error` -- brief 274's path C and the brief's own fixture. 0 of that
    outage's 2,160 `camera_fault` rows carry `state='error'`; the passage
    through error is unrecorded, not shown (brief 275's 19:22Z amendment), so
    the arm drives both kinds and the outage stays ONE `$.since`.
    """
    script = [frame_response(1)]
    script.extend(not_modified(1) for _ in range(400))
    _install(monkeypatch, _script_factory(script))
    _run(tick, clock, 25.0, step=0.125)
    assert stage.slots[-1].camera == CAMERA_FROZEN, "the arm never reached `frozen`"
    _install(monkeypatch, _raising(ConnectionRefusedError))
    _run(tick, clock, 30.0)
    assert stage.slots[-1].camera == CAMERA_ERROR, "the arm never reached `error`"


def _heal_rows(bot: FakeRobot) -> list[dict[str, Any]]:
    """The brain's own camera-heal rows, BUILT BY CALLING THE WRITER.

    `brain.body.camera_heal.CameraHealWatcher` is driven against the same
    `FakeRobot` through `test_camera_heal.build_watcher` -- its real `observe`,
    its real `_decide`, its real `_heal` -- so the rows the interlock reads are
    the rows the brain really writes, not a reader's idea of them. A fixture
    assigned by hand here would be a second speller for the one field the
    interlock keys on.
    """
    heal_clock = Clock()
    rows: list[dict[str, Any]] = []
    watcher = build_watcher(bot, heal_clock, rows)
    heal_clock.hooks.append(bot.poll_stop_progress)
    bot.freeze()
    watcher.consecutive = watcher.consecutive_required - 1
    obs = watcher.observe()
    watcher.consecutive = watcher.consecutive_required
    watcher._decide(obs)
    assert rows, "the writer wrote nothing; the interlock fixture is empty"
    return rows


def _ledger_rows(payloads: list[dict[str, Any]], *, writer: str, ts: str) -> list[dict]:
    """The `ledger` table's own row shape around a payload: `id`, `ts`,
    `writer`, `source`, `json` (`brain/src/brain/store/schema.sql:153-165`, blob
    4b59693bdb2477a49befb091a30cdc3d317193ec)."""
    return [{"id": 9_000 + i, "ts": ts, "writer": writer, "source": "gateway", "json": p}
            for i, p in enumerate(payloads)]


def _iso(epoch: float) -> str:
    return (_dt.datetime.fromtimestamp(epoch, _dt.UTC)
            .isoformat(timespec="milliseconds").replace("+00:00", "Z"))


# =====================================================================
# 1. the numbers: the bound, the budgets, the rate invariant
# =====================================================================

#: THE MAXIMUM QUALIFYING MERGED EPISODE, AND IT IS A NAMED CONSTANT HERE SO
#: THAT A RE-DERIVATION CANNOT QUIETLY SET THE BOUND EQUAL TO IT AGAIN.
#: Brief 275's 2026-10-25 15:35Z amendment derives the bound over MERGED
#: episodes, because the quantity the ladder compares is `health.fault_s` --
#: anchored at the first fault and cleared only by a fresh frame, so a fragment
#: and its successor are ONE episode to it (`ingest_head._recompute`'s
#: `was == CAMERA_OK` re-anchor guard). Its 16:12Z amendment then excludes the
#: one 267.947 s episode on the COLD-START ground: that span opens 8 ms after
#: the `tick_started` that ends a seven-hour perception outage, so it is a cold
#: start finding no frames rather than a camera stalling under watch, and the
#: latter is the population this bound protects.
MAX_QUALIFYING_MERGED_S = 205.663

#: THE MARGIN'S UNIT, AND IT IS A SAMPLING INTERVAL AND NOT A SAFETY MARGIN.
#: `Config.period_s` is `1.0 / pull_hz` and the live `pull_hz` is 14.0, so the
#: ladder reads `health.fault_s` once every 0.0714285714... s; that is the
#: granularity at which a threshold crossing can be observed at all, which is
#: what makes "the maximum is rung 0 and the bound is strictly above it" a
#: well-defined statement. THE MEASURED ACTUAL TICK PERIOD IS 0.088 s (mean
#: over 1,279 healthy-camera `tick_summary` windows in the 24 h to 2026-10-25,
#: relayed from the 275 merged-bound record), so this interval is SHORTER than
#: one real tick and nobody may read the margin as one real tick of slack.
#: Brief 275's 15:37Z amendment in its own words: "no physical safety margin is
#: intended".
TICK_INTERVAL_S = 1.0 / 14.0
MEASURED_TICK_PERIOD_S = 0.088


def test_the_bound_is_strictly_above_the_census_maximum_and_the_rule_sentence_travels():
    """BRIEF 275 STEP 1 UNDER THE 2026-10-25 15:35Z AND 16:12Z AMENDMENTS.

    THE BOUND IS STRICTLY ABOVE THE MAXIMUM, AND THAT IS THE WHOLE POINT OF
    THE MARGIN. The landed 108.604 s WAS the maximum, bit for bit -- the same
    IEEE double `0x405b26a7ef9db22d` as the episode that set it -- so "the
    maximum is rung 0" rested on `_next_rung`'s `<=` and on a float equality
    holding. One tick interval of margin makes it an inequality instead, and
    THIS ARM IS WHAT A FUTURE RE-DERIVATION THAT SETS THEM EQUAL REDS AGAINST.

    FLOAT IS SAFE HERE AND THAT IS NOT LEFT AS AN ASSUMPTION, because the
    defect being fixed is precisely a bit-identity: the margin is 0.071 s
    against an ulp of ~5.7e-14 at this magnitude, twelve orders of magnitude of
    room, so no `Decimal` is needed to tell 205.734 from 205.663.

    The figures are relayed from results 275 part 1 (the census, the bound) and
    the 275 merged-bound record; this file is not where they are derived.
    """
    #: THE QUALIFYING MERGED SELF-HEALS, in the population the bound protects:
    #: a fresh close with a new salt and no evidenced intervention inside the
    #: merged span.
    qualifying = [30.179, 36.293, 36.409, 40.835, 48.543, 48.787,
                  107.173, 108.604, MAX_QUALIFYING_MERGED_S]
    assert len(qualifying) == 9
    assert max(qualifying) == MAX_QUALIFYING_MERGED_S

    #: THE TWO CANDIDATES THAT ARE NOT IN THAT LIST, each for its own named
    #: reason, because a population with silent exclusions is not a population:
    #:  * 267.947 s is out of the POPULATION (16:12Z) -- a cold start 8 ms
    #:    after the `tick_started` that ended a seven-hour perception outage.
    #:    It is NOT excluded on its frame-identity reading, because that
    #:    reading would also invalidate the 108.604 s episode which set the
    #:    landed bound and still qualifies here.
    #:  * 169.929 s FAILS qualification -- an `app_restart_requested` row sits
    #:    0.108 s inside the predecessor's half of the merged span, so that
    #:    camera's return followed an intervention and was never a self-heal.
    #:    Immaterial to the maximum, recorded because the old census called it
    #:    a self-heal.
    assert 267.947 not in qualifying and 169.929 not in qualifying

    #: THE INEQUALITY, STRICTLY. This is the arm the ruling asks for.
    assert BOUND_S > max(qualifying), (
        f"BOUND_S {BOUND_S} is not STRICTLY above the maximum qualifying merged "
        f"episode {max(qualifying)}. A bound EQUAL to the maximum is the defect "
        f"brief 275's 15:35Z amendment removed: 108.604 and its own episode were "
        f"the same double, bit for bit, so the boundary rested on a float equality")
    assert BOUND_S == round(MAX_QUALIFYING_MERGED_S + TICK_INTERVAL_S, 3)
    assert BOUND_S - max(qualifying) == pytest.approx(0.071, abs=5e-4)
    #: AND THE MARGIN IS SHORTER THAN ONE REAL TICK, so it cannot be mistaken
    #: for slack: it buys a well-defined comparison and nothing else.
    assert 0.0 < BOUND_S - max(qualifying) < MEASURED_TICK_PERIOD_S
    #: THE ARM THAT PROTECTS THEM ALL, as arithmetic: `_next_rung` fires only on
    #: an age STRICTLY past the threshold, so not one of these is touched.
    assert [d for d in qualifying if d > BOUND_S] == []
    #: the rule sentence is one string, it carries no figure, and it is on every
    #: row
    assert "MAXIMUM time-to-close" in cr.BOUND_RULE
    assert "MERGED" in cr.BOUND_RULE


def test_the_rung_budgets_are_the_hand_tools_own_ceilings():
    """The three ceilings are READ FROM `tools/camera_wayback.sh`, not retyped
    from a brief: that script has walked this way back against the live Pi and
    it is the one place the walk's cost is written down. This arm reads its
    text, so a ceiling changed there without this module moving is a red."""
    text = (REPO_ROOT / "tools" / "camera_wayback.sh").read_text()
    for name, value in (("STOP_CEILING_S", cr.STOP_CEILING_S),
                        ("START_CEILING_S", cr.START_CEILING_S),
                        ("CAMERA_CEILING_S", cr.CAMERA_CEILING_S)):
        line = f"{name}=${{{name}:-{int(value)}}}"
        assert line in text, f"{line!r} is not in tools/camera_wayback.sh"
    assert cr.RUNG1_BUDGET_S == 60.0 + 90.0 + 60.0 == 210.0
    #: THE DAEMON CEILING IS A CHOSEN GUARD AND IT IS ITS OWN NAME. No
    #: measurement of a daemon-restart duration exists in the tree; it is NOT
    #: `START_CEILING_S` reused as if it had been measured for this, so a real
    #: measurement lands in one place.
    assert "DAEMON_CEILING_S" in cr.__all__
    #: brief 606: AND THE START 601 put between them, so rung 2's budget is its
    #: walk's three ceilings (240 s), not the daemon and the camera alone (150 s)
    assert cr.RUNG2_BUDGET_S == (cr.DAEMON_CEILING_S + cr.START_CEILING_S
                                 + cr.CAMERA_CEILING_S) == 240.0
    #: and each rung waits for the one below to have had its whole budget.
    #: `pytest.approx` ON THE TWO DERIVED THRESHOLDS AND NOT ON THE BOUND, and
    #: the asymmetry is a reading and not a convenience: `BOUND_S` is a 3-dp
    #: literal and is exact, while `205.734 + 210.0` is the double
    #: 415.73400000000004, so the 415.734 the 16:12Z amendment names (and
    #: brief 606's 655.734) are the DECIMAL values of the sums, not the doubles. Both halves are
    #: asserted -- the derivation exactly, the figure to 1e-6 -- so neither a
    #: changed offset nor a changed bound can pass here.
    assert RUNG1_AFTER_S == BOUND_S == 205.734
    assert RUNG2_AFTER_S == BOUND_S + cr.RUNG1_BUDGET_S
    assert RUNG2_AFTER_S == pytest.approx(415.734)
    assert RUNG3_AFTER_S == RUNG2_AFTER_S + cr.RUNG2_BUDGET_S
    assert RUNG3_AFTER_S == pytest.approx(655.734)


def test_the_floor_and_the_cap_leave_the_ceiling_reachable():
    """`camera_heal`'s 2026-10-12 incident as a guard, over OUR numbers.

    900 x 4 = 3600 against a 3600 s window makes the ceiling UNREACHABLE for
    ever: attempts at the floor land at 0, 900, 1800, 2700, the fifth decision
    cannot come before 3600, and by then the first has left the rolling window,
    so the count the gate reads tops out at three against a cap of four. That
    pair shipped once and healed twelve times in a row. The invariant is the
    PRODUCT, strictly under the window.
    """
    assert MIN_ATTEMPT_GAP_S * ATTEMPTS_PER_HOUR < HOUR_S, (
        f"{MIN_ATTEMPT_GAP_S} x {ATTEMPTS_PER_HOUR} = "
        f"{MIN_ATTEMPT_GAP_S * ATTEMPTS_PER_HOUR} is not strictly under "
        f"{HOUR_S}: at or above it the ceiling can never fire, because the "
        f"oldest attempt leaves the rolling window before the cap is reached")
    #: AND THE FLOOR IS STRICTLY BELOW THE LADDER'S OWN ESCALATION GAP, or it
    #: would refuse rung 2 on a near miss of a few milliseconds for ever.
    assert MIN_ATTEMPT_GAP_S < RUNG2_AFTER_S - RUNG1_AFTER_S
    #: approx on the DIFFERENCE for the same reason the thresholds carry it:
    #: 415.73400000000004 - 205.734 is 210.00000000000003
    assert RUNG2_AFTER_S - RUNG1_AFTER_S == pytest.approx(cr.RUNG1_BUDGET_S)
    #: neither number is `camera_heal`'s: the STRUCTURE is ported, the numbers
    #: are this census's
    from brain.body import camera_heal as ch
    assert MIN_ATTEMPT_GAP_S != ch.MIN_HEAL_GAP_S
    assert ATTEMPTS_PER_HOUR != ch.HEALS_PER_HOUR
    assert BOUND_S != ch.FROZEN_BOUND_S


def test_the_outcome_vocabulary_is_closed_and_the_two_row_names_differ():
    assert len(OUTCOMES) == len(set(OUTCOMES)) == 8
    #: ONE SUFFIX APART AND TWO DIFFERENT ROWS. `camera_recovered` is the
    #: camera's own return; `camera_recovery` is what the box DID about it.
    assert CAMERA_RECOVERY != CAMERA_RECOVERED
    assert CAMERA_RECOVERY == "camera_recovery"
    assert CAMERA_WAYBACK == "camera_wayback"


def test_the_four_pi_routes_are_shared_with_the_hand_tool():
    """BRIEF 275's 11:04Z amendment: "the two routes' URL paths are shared
    constants". The hand tool is a shell script and cannot import these, so
    the sharing is enforced here -- every path constant is read back out of
    `tools/camera_wayback.sh`'s own text, and the allowlist is exactly four.
    """
    text = (REPO_ROOT / "tools" / "camera_wayback.sh").read_text()
    for path in (STOP_PATH, APP_STATUS_PATH, START_PATH, SHELL_STATUS_PATH):
        assert path in text, f"{path!r} is not spelled in tools/camera_wayback.sh"
    assert CAMERA_WAYBACK in text, "the script's own event name"
    #: and no fifth route is reachable from this module
    assert sorted(n for n in cr.__all__ if n.endswith("_PATH")) == [
        "APP_STATUS_PATH", "SHELL_STATUS_PATH", "START_PATH", "STOP_PATH"]


# =====================================================================
# 1b. BRIEF 282's 15:15Z AMENDMENT: THE DRY RUN MUST NOT OPEN THE LIVE STORE
# =====================================================================


def test_the_dry_run_reads_the_store_without_opening_it_for_writing(tmp_path):
    """282's 15:15Z amendment, driven end to end through the real script.

    THE DEFECT. `tools/camera_wayback.sh` gate 2 called `Store.open` on
    `$HEXAPOD_STORE` under `DRY_RUN=1` as well as live, and `Store.open`
    CREATES the file if absent, sets `journal_mode = WAL` and runs the
    migrations -- three writes. On gx10-1 the live brain holds that file's
    write lock, so the DOCUMENTED dry run contended for it. The two existing
    `DRY_RUN` branches are at the row append and at the POST; gate 2's read
    was the gap, and it did not fire only because the agent who ran the dry
    run had pointed `HEXAPOD_STORE` at a scratch sentinel.

    THE EVIDENCE IS POSITIVE AND IT IS THE FILE's OWN mtime, with a control in
    this same arm showing that the instrument SEES an open for writing: an
    assertion that no error was raised would pass on a script that opened the
    store, wrote to it and exited 0.

    `-wal`/`-shm` ARE NOT THE INSTRUMENT, measured rather than assumed: a
    `mode=ro` reader of a WAL store still has SQLite create those two sidecars
    beside it when the directory is writable, so their existence says nothing
    about a write. The database file's size, mtime and row count do.

    NOTHING IS DIALLED. `tests/conftest.py`'s outbound-socket guard "does not
    reach a subprocess", so this arm does not rely on it: `curl` is a shim on
    `PATH` that answers `/status` from a string and never opens a socket, and
    every URL handed to the script is the discard port.
    """
    import os
    import sqlite3
    import subprocess
    import sys

    from brain.store.store import Store

    db = tmp_path / "sentinel.db"
    #: A CLOSED OUTAGE, so gate 2 refuses immediately after its read and the
    #: walk stops there: this arm is about gate 2's ROUTE, not about the steps
    #: beyond it. And the closing row is a 282 LATE CLOSE, which is the other
    #: half of what this heredoc had to be checked for: a late close turns
    #: gate 2's `open` into `recovered`, and refusing is right -- the camera is
    #: well, and the way back is for a camera that is not.
    with Store.open(db) as store:
        for row in (
            {"event": "camera_fault", "state": "error",
             "since": "2026-10-19T09:17:01.645Z", "seconds": 96.558,
             "camera_url": "http://127.0.0.1:9/camera/latest.jpg",
             "pull_hz": 14.0, "dark_s": 0.0, "frozen_s": 0.0,
             "last_fresh_ts": None, "last_etag": None, "last_seq": None,
             "consecutive": 9, "http_status": None, "error": "TimeoutError: "},
            {"event": "camera_recovered", "was": "error",
             "since": "2026-10-19T09:17:01.645Z",
             "at": "2026-10-19T09:21:36.507Z", "blind_for_s": None,
             "late_close": True,
             "degraded_since": "2026-10-19T09:18:46.491Z",
             "degraded_until": "2026-10-19T09:21:36.507Z",
             "degraded_s": 170.016},
        ):
            store.append("ledger", {"source": "perception", "json": row},
                         writer="perception.tick")

    def rows_ro() -> int:
        """The row count by a route that cannot itself write: `mode=ro`."""
        conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        try:
            return conn.execute("SELECT COUNT(*) FROM ledger").fetchone()[0]
        finally:
            conn.close()

    st = db.stat()
    before = (st.st_size, st.st_mtime_ns, rows_ro())
    assert before[2] == 2, before

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    curl = bin_dir / "curl"
    curl.write_text(
        "#!/bin/sh\n"
        "# AGENT 282-build: a curl that answers /status from a string and\n"
        "# opens no socket. Every other URL gets an empty object.\n"
        "for a in \"$@\"; do\n"
        "  case \"$a\" in\n"
        "    *status*) printf '%s' "
        "'{\"app\":\"sentinel_app\",\"health\":{\"camera\":\"fault\","
        "\"app_version\":\"0.0.0-sentinel\"}}'; exit 0 ;;\n"
        "  esac\n"
        "done\n"
        "printf '%s' '{}'\n")
    curl.chmod(0o755)

    env = dict(os.environ)
    env.update({
        "PATH": f"{bin_dir}:{env['PATH']}",
        "DRY_RUN": "1",
        "HEXAPOD_STORE": str(db),
        "HEXAPOD_PY": sys.executable,
        "LOG_DIR": str(tmp_path / "log"),
        "STATUS_URL": "http://127.0.0.1:9/status",
        "CAMERA_URL": "http://127.0.0.1:9/camera/latest.jpg",
        "DAEMON_BASE": "http://127.0.0.1:9",
    })
    proc = subprocess.run(
        [str(REPO_ROOT / "tools" / "camera_wayback.sh")],
        env=env, capture_output=True, text=True, timeout=180, check=False)
    out = proc.stdout + proc.stderr

    #: THE GATE RAN AND READ THE STORE. Exit 2 is its refusal, and `recovered`
    #: is a verdict it can only have reached by reading these two rows: a
    #: skipped read could not name the state this sentinel is in.
    assert proc.returncode == 2, f"rc {proc.returncode}\n{out}"
    assert "gate 2: the stall row" in out, out
    assert "REFUSED: the stall row is 'recovered', not 'open'" in out, out
    st2 = db.stat()
    after = (st2.st_size, st2.st_mtime_ns, rows_ro())
    assert after == before, (
        f"the dry run wrote to the store: {before} -> {after}\n{out}")

    #: AND IT SAYS WHICH ROUTE IT TOOK, because a dry run that reads the store
    #: has to be auditable as the safe route rather than trusted as one.
    assert "DRY RUN: the store is opened READ-ONLY" in out, out

    #: THE CONTROL, LAST, so it cannot contaminate the evidence above: an open
    #: FOR WRITING moves the mtime this arm just found unmoved. Without this
    #: the assertion above would also pass on a file nothing could change.
    with Store.open(db):
        pass
    assert db.stat().st_mtime_ns != before[1], (
        "`Store.open` did not move the mtime, so the unmoved mtime above was "
        "no evidence at all")

# =====================================================================
# 2. the safety arms: a test cannot restart the real Pi
# =====================================================================


def test_the_stubs_carry_the_production_signatures_and_the_default_cannot_reach_the_pi():
    """BRIEF 275 STEP 3's SAFETY ARM, and it is two assertions, not one.

    FIRST, the stubs bind to what production calls: `inspect.signature` of each
    injected double against the module function the ladder uses by default --
    the shape `tests/rules/test_decision_inert.py:68-70` uses for a store
    double's `writer` and `tests/test_four_gates.py:3707-3712` uses for a
    default a census cannot reach. A double whose parameters differ is a test
    that drove a call production cannot make.

    SECOND, the defaults. `_ladder`'s `env` is the EMPTY `NO_PI_ENV`, so an arm
    that names no key and no target builds no argv at all and rung 2 is
    UNAVAILABLE; and `DAEMON_RESTART_COMMAND` carries no address, so the only
    way 192.168.88.2 can enter an argv is through an env this suite never sets.
    """
    assert inspect.signature(SshRecorder.__call__).parameters.keys() == {
        "self", "argv", "timeout"}
    prod_ssh = inspect.signature(cr._run_ssh)
    stub_ssh = inspect.signature(SshRecorder().__call__)
    assert list(stub_ssh.parameters) == list(prod_ssh.parameters) == ["argv", "timeout"]
    assert inspect.signature(_pi_get(FakeRobot.__new__(FakeRobot))) == inspect.signature(cr._get)

    #: THE DEFAULT, PINNED. An arm that names nothing cannot reach the Pi.
    assert inspect.signature(_ladder).parameters["env"].default is NO_PI_ENV
    assert NO_PI_ENV == {}, "an arm that names no env must have no key and no target"
    argv_text = " ".join(cr.DAEMON_RESTART_COMMAND) + " " + " ".join(cr.SSH_OPTIONS)
    assert "192.168.88.2" not in argv_text
    assert cr.DAEMON_RESTART_COMMAND == ("sudo", "-n", "systemctl", "restart",
                                         "reachy-mini-daemon")

    #: and the production ladder's own defaults are the real functions, so the
    #: signature assertions above are about the calls production really makes
    ladder = CameraRecoveryLadder(Config())
    assert ladder._run_ssh is cr._run_ssh
    assert ladder._get is cr._get
    assert ladder._post.__name__ == "_post"


def test_the_ssh_spawner_refuses_under_pytest_and_no_env_lifts_it(monkeypatch):
    """THE MECHANISM BEHIND STEP 3's "a test must not be able to restart the
    real Pi" ON THE ONE LEG THE SOCKET GUARD CANNOT COVER.

    `tests/conftest.py:377-378` (blob
    f67a4a8ce885fd12f2442e196f92a481cf29e074) says the guard is "this
    interpreter's only" and names subprocesses as what it does not reach, so
    the refusal is inside the spawner, one statement before `subprocess.run`.
    Driven here with the arming env SET, like
    `test_a_test_run_can_never_issue_the_restart_post` drives its own.
    """
    monkeypatch.setenv(cr.ARM_ENV, "1")
    monkeypatch.setenv(SSH_KEY_ENV, "/dev/null")
    monkeypatch.setenv(SSH_TARGET_ENV, "nobody@127.0.0.1")
    with pytest.raises(RuntimeError) as exc:
        cr._run_ssh(("ssh", "-V"), 1.0)
    assert "test run (pytest)" in str(exc.value)
    assert "no environment variable lifts this" in str(exc.value)


def test_the_ladder_ships_disarmed_and_a_disarmed_ladder_writes_nothing(monkeypatch):
    """THE KNOB-OFF ARM. Landing this code changes no behaviour until
    `PERCEPTION_ALLOW_CAMERA_RECOVERY` says yes: the ladder is constructed,
    decides nothing and writes no row. Driven through `consider` at an age past
    rung 3's threshold, with no env set -- which is the live box today.
    """
    monkeypatch.delenv(cr.ARM_ENV, raising=False)
    clock = FakeClock()
    ladder, cfg = _ladder(None, clock, arm=None)
    assert cr.recovery_arm_reason() is not None
    assert cr.ARM_ENV in cr.recovery_arm_reason()
    health = _FaultedHealth(CAMERA_ERROR, RUNG3_AFTER_S + 1.0)
    assert ladder.consider(health, None) is None
    assert ladder.rows == 0 and ladder.attempts == 0
    #: and the polarity is an ALLOWLIST: a value that is not a yes is a no
    monkeypatch.setenv(cr.ARM_ENV, "maybe")
    assert cr.recovery_arm_reason() is not None
    monkeypatch.setenv(cr.ARM_ENV, "1")
    assert cr.recovery_arm_reason() is None


class _FaultedHealth:
    """A `CameraHealth` stand-in for the arms that are about the DECISION and
    not about the camera: it carries exactly the four members `consider` reads,
    and `test_the_health_stand_in_carries_what_the_real_one_does` asserts the
    real class has each of them. Every arm that is about the WALK drives the
    real `CameraHealth` through the real tick instead.
    """

    def __init__(self, state: str, fault_s: float, *, since: str = "2026-10-23T22:57:25.524Z",
                 seq: int | None = 5_542_031) -> None:
        self.state = state
        self.fault_s = fault_s
        self.fault_since_ts = since
        self.last_fresh_seq = seq


def test_the_health_stand_in_carries_what_the_real_one_does():
    """A test double is a second speller: these four are read off `health` by
    `CameraRecoveryLadder.consider`, and all four are the real class's."""
    from perception.ingest_head import CameraHealth
    real = CameraHealth(Config())
    for name in ("state", "fault_s", "fault_since_ts", "last_fresh_seq"):
        assert hasattr(real, name), f"CameraHealth has no {name}"
        assert hasattr(_FaultedHealth(CAMERA_ERROR, 1.0), name)
    #: and the real one's ZERO is a real reading: no outage, no age, no stamp
    assert real.state == CAMERA_OK and real.fault_s == 0.0
    assert real.fault_since_ts is None


# =====================================================================
# 3. the bound, driven: below it nothing fires, past it rung 1 walks
# =====================================================================


def test_an_outage_below_the_bound_is_never_touched(monkeypatch, pi):
    """THE ARM THAT PROTECTS THE ELEVEN SELF-HEALS, by the production path.

    The longest qualifying merged self-heal ran 205.663 s. This drives the stall
    fixture for 100 s of outage -- inside the bound, past `dark_after_s`, with
    `camera_fault` rows already flowing -- and asserts the ladder issued
    nothing and wrote nothing. A ladder that fires here restarts a camera that
    was coming back on its own, which is the one thing the bound exists to
    stop.
    """
    bot = pi()
    clock, ledger, stage = FakeClock(), LogLedger(), RecordingStage("detect")
    ladder, cfg = _ladder(bot, clock, run_ssh=SshRecorder())
    tick = _tick_with(ladder, cfg, clock, ledger, stage)
    _frozen_then_refused(monkeypatch, clock, ledger, stage, tick)
    #: ~55 s of outage so far; run to just under the bound, paced on the
    #: OUTAGE'S OWN AGE and not on a fault row's `seconds` -- those are written
    #: every 10 s, so the newest row's figure lags the real age by up to 10 s
    #: and a wait sized from it overshoots the bound.
    assert [r for r in ledger.rows if r["event"] == "camera_fault"], "no fault row"
    while tick.ingest.health.fault_s < BOUND_S - 3.0:
        tick.tick()
        clock.advance(0.5)
    assert tick.ingest.health.fault_s < BOUND_S
    assert _rows(ledger) == [], "the ladder fired inside the bound"
    assert ladder.attempts == 0
    assert bot.stops == 0 and bot.started == []
    assert tick.counters.recovery_rows == 0


def test_the_bound_is_driven_from_both_sides_through_the_production_path(pi):
    """THE BOUNDARY, FROM BOTH SIDES, THROUGH `consider` AND NOT `_next_rung`.

    Brief 275's 2026-10-25 15:35Z amendment: "an arm drives the boundary from
    both sides (the maximum itself is rung 0; maximum plus two ticks fires)".
    It is driven through the public call `tick.py` makes once per tick, so what
    is pinned is the BEHAVIOUR and not `_next_rung`'s shape, and the robot is
    `FakeRobot` on loopback -- its own call list is the instrument for "did the
    ladder touch it", and it cannot be the real Pi.

    THE TWO COMPARISONS IN `_next_rung` ARE ONE SENSE, and this arm is where
    that is visible rather than discovered. Rungs 1 and 2 return None while
    `fault_s <= RUNG_AFTER_S[rung]`; rung 3 is offered while
    `fault_s > RUNG_AFTER_S[RUNG_GIVE_UP]`. Those are complements, so at all
    three the threshold VALUE is the rung below and firing needs a strictly
    greater age. The margin is what makes that boundary well defined: no
    recorded episode's duration lands on it.
    """
    bot = pi()
    clock = FakeClock()
    ladder, _cfg = _ladder(bot, clock, run_ssh=SshRecorder())

    #: SIDE ONE, THE MAXIMUM QUALIFYING EPISODE ITSELF: RUNG 0, AND THE ROBOT
    #: IS NOT TOUCHED. 205.663 s is the merged 2026-09-14T05:23:10.690Z episode
    #: whose camera came back on a fresh frame with nothing done to it.
    assert ladder.consider(_FaultedHealth(CAMERA_ERROR, MAX_QUALIFYING_MERGED_S),
                           None) is None
    #: SIDE ONE AGAIN, THE BOUND ITSELF: also rung 0. The `<=` is load-bearing
    #: and it is pinned here instead of left to a reader of `_next_rung`.
    assert ladder.consider(_FaultedHealth(CAMERA_ERROR, BOUND_S), None) is None
    assert ladder.attempts == 0 and ladder.rows == 0, (
        f"the ladder acted at or below the bound: attempts {ladder.attempts}, "
        f"rows {ladder.rows}")
    assert bot.calls == [], f"the ladder touched the robot at the bound: {bot.calls}"
    assert bot.stops == 0 and bot.started == []

    #: SIDE TWO, THE MAXIMUM PLUS TWO TICK INTERVALS: IT FIRES. Two and not one
    #: because the ruling asks for two -- one interval is also strictly above
    #: the 3-dp bound (205.663 + 1/14 = 205.73442... > 205.734), so two is the
    #: side that holds under either rounding.
    fires_at = round(MAX_QUALIFYING_MERGED_S + 2.0 * TICK_INTERVAL_S, 3)
    assert fires_at == 205.806 and fires_at > BOUND_S
    health = _FaultedHealth(CAMERA_ERROR, fires_at)
    #: the firing tick is the APP READ and writes no row -- one request per
    #: tick, the stop is its own phase -- so there is no POST on it.
    assert ladder.consider(health, None) is None
    #: and the next tick posts the stop, which is the actuation itself
    assert ladder.consider(health, None) is None
    assert ladder.attempts == 1, (
        f"the ladder did not fire two tick intervals past the maximum "
        f"({fires_at} s against a bound of {BOUND_S} s)")
    assert bot.stops == 1, f"rung 1 did not post the stop: {bot.calls}"
    assert [p for m, p in bot.calls if m == "POST"] == [STOP_PATH], bot.calls


def test_the_2026_10_23_stall_reaches_rung_1_at_the_bound_and_walks_the_way_back(
        monkeypatch, pi):
    """THE BRIEF'S OWN FIXTURE, AND THE WHOLE POINT OF 275.

    A frozen camera, then a refused fetch, driven past `BOUND_S`: rung 1 reads
    the app off `/status`, posts the stop, polls `current-app-status` until the
    app is neither the shell nor error, posts `start-app/<the app that was
    running>`, polls until running, and then waits for a FRESH FRAME. The
    assertions are on the fake's own CALL LIST, in order, and on the row.

    PRE-FIX THIS ARM REDS AT ITS FIRST ASSERTION: there was no ladder, the
    retired `AppRestarter` returns None for every non-dark state, and 625 s of
    this fixture wrote 0 `camera_recovery` rows.
    """
    bot = pi()
    clock, ledger, stage = FakeClock(), LogLedger(), RecordingStage("detect")
    ladder, cfg = _ladder(bot, clock, run_ssh=SshRecorder())
    tick = _tick_with(ladder, cfg, clock, ledger, stage)
    _frozen_then_refused(monkeypatch, clock, ledger, stage, tick)

    #: past the bound. The fake's stop leaves the app `stopping` and only its
    #: own reap moves it on, exactly as the daemon's does; `_drive` is that
    #: reap, and without it the walk sits on `stopping` for the whole 60 s
    #: ceiling, which is the WEDGE.
    _drive(tick, clock, bot, BOUND_S - tick.ingest.health.fault_s + 5.0)
    assert bot.stops == 1, f"rung 1 did not post the stop: calls {bot.calls}"
    assert ladder.attempts == 1
    _drive(tick, clock, bot, 10.0)
    assert bot.started == ["body"], f"rung 1 started {bot.started}, calls {bot.calls}"
    #: AND THE START WAS NOT ISSUED WHILE THE STATE WAS STILL `stopping`: the
    #: fake answers 400 "An app is already running" to that, as the daemon does.
    assert bot.start_refusals == 0, "the start was posted before the stop was confirmed"
    assert bot.state_when_started == [None]

    #: the call sequence, in order, on the fake's own log
    seq = [p for m, p in bot.calls if m == "POST"]
    assert seq == [STOP_PATH, f"{START_PATH}body"], seq
    polls = [p for m, p in bot.calls if m == "GET" and p.endswith("current-app-status")]
    assert len(polls) >= 2, f"the walk did not poll both waits: {bot.calls}"

    #: THE WAIT IS FOR A FRAME AND THE ROW IS THE RESULT. No row yet: the walk
    #: is in `await-frame` and nothing has come.
    assert _rows(ledger) == []
    fresh = [frame_response(7)]
    fresh.extend(not_modified(7) for _ in range(40))
    _install(monkeypatch, _script_factory(fresh))
    _run(tick, clock, 12.0)

    rows = _rows(ledger)
    assert len(rows) == 1, f"one rung, one row: {rows}"
    row = rows[0]
    assert row["rung"] == RUNG_APP_WAY_BACK
    assert row["outcome"] == OUTCOME_FRAME_RETURNED
    assert row["app"] == "body"
    assert row["bound_s"] == BOUND_S
    assert row["rung_after_s"] == RUNG1_AFTER_S
    assert row["attempts_per_hour"] == ATTEMPTS_PER_HOUR
    assert row["min_attempt_gap_s"] == MIN_ATTEMPT_GAP_S
    assert "MAXIMUM time-to-close" in row["bound_rule"]
    assert row["steps"] == ["app read (body)", "stop posted",
                            "app stopped (state '')", "start posted (body)",
                            "app running"], row["steps"]
    #: THE AGE THE DECISION WAS TAKEN AT, not the age at the write: this row
    #: is written on the tick the fresh frame closed the outage, where
    #: `health.fault_s` is a true 0.0 about a different question.
    assert row["fault_s"] > BOUND_S
    assert row["elapsed_s"] is not None and row["elapsed_s"] > 0.0
    assert row["seq_after"] == 7 and row["seq_before"] == 1
    #: `blind_for_s` BY 274's ONE FORMULA, and the row's own `since` is the
    #: outage's -- the same `$.since` every `camera_fault` row of it carries.
    from perception.tick import _span_s
    assert row["blind_for_s"] == _span_s(row["since"], row["at"])
    assert row["since"] == [r for r in ledger.rows
                            if r["event"] == "camera_fault"][0]["since"]
    #: and the camera's OWN return row is still the camera's: two rows, two
    #: subjects, one outage
    recovered = [r for r in ledger.rows if r["event"] == CAMERA_RECOVERED]
    assert len(recovered) == 1 and recovered[0]["seq"] == 7
    assert "rung" not in recovered[0]
    assert tick.counters.recovery_rows == 1
    assert all(r["outcome"] in OUTCOMES for r in rows)


def test_a_fresh_status_code_is_not_a_fresh_frame(monkeypatch, pi):
    """"ANSWERING IS NOT SEEING". A 304 streak after the restart is a camera
    that answers and serves nothing new, so the frame wait runs to its ceiling
    and the row says `fired-and-no-frame` -- not `the-frame-returned`. This is
    the conjunction the row rests on: `kind == FRESH` with a NEW `seq`, never
    an ETag-only test."""
    bot = pi()
    clock, ledger, stage = FakeClock(), LogLedger(), RecordingStage("detect")
    ladder, cfg = _ladder(bot, clock, run_ssh=SshRecorder())
    tick = _tick_with(ladder, cfg, clock, ledger, stage)
    _frozen_then_refused(monkeypatch, clock, ledger, stage, tick)
    _drive(tick, clock, bot, BOUND_S - tick.ingest.health.fault_s + 16.0)
    assert bot.started == ["body"]
    #: the camera answers 304 for the same frame it froze on, for ever
    stale = [not_modified(1) for _ in range(4000)]
    _install(monkeypatch, _script_factory(stale))
    _run(tick, clock, cr.CAMERA_CEILING_S + 5.0)
    rows = _rows(ledger)
    assert [r["outcome"] for r in rows] == [OUTCOME_NO_FRAME], rows
    assert "waiting for a fresh frame" in rows[0]["why"]
    assert rows[0]["rung"] == RUNG_APP_WAY_BACK


# =====================================================================
# 4. rung 2: unavailable at build, refused at firing
# =====================================================================


def _to_rung_2(monkeypatch, robot_factory, *, env, run_ssh, query=_no_heal):
    """Drive the stall to rung 2's threshold with rung 1 already spent.

    Rung 1 is spent by a `/status` with no app name -- the fake's own state
    between a stop and a start -- which is the UNAVAILABLE case for rung 1 and
    costs the test no second mechanism.
    """
    bot = robot_factory()
    bot.app = None                      # `/status` carries no app name
    clock, ledger, stage = FakeClock(), LogLedger(), RecordingStage("detect")
    ladder, cfg = _ladder(bot, clock, env=env, run_ssh=run_ssh, query=query)
    tick = _tick_with(ladder, cfg, clock, ledger, stage)
    _frozen_then_refused(monkeypatch, clock, ledger, stage, tick)
    #: past rung 1's threshold, measured off the OUTAGE'S OWN AGE and not as a
    #: number of seconds: a literal here is a silent passenger of `BOUND_S`.
    _run(tick, clock, BOUND_S - tick.ingest.health.fault_s + 5.0)
    assert bot.stops == 0, "rung 1 posted a stop with no app name to start back"
    rows = _rows(ledger)
    assert [r["rung"] for r in rows] == [RUNG_APP_WAY_BACK]
    assert rows[0]["outcome"] == OUTCOME_UNAVAILABLE
    assert "no app name" in rows[0]["why"]
    _run(tick, clock, RUNG2_AFTER_S - RUNG1_AFTER_S + 5.0)   # past rung 2's
    return bot, ladder, ledger, tick, clock


def test_rung_2_with_the_env_absent_is_unavailable_and_builds_no_argv(monkeypatch, pi):
    """BRIEF 275 STEP 3's OWN ARM, under the 11:02Z/18:46Z reading of step 0.

    Step 0 READ 0 (`sudo -n true` from gx10-1's own Pi login at
    2026-10-25T10:49:09.054394303Z), so rung 2 is AVAILABLE and is NOT built as
    permanently unavailable -- UNAVAILABLE stays in the vocabulary for the case
    the brief's non-zero arm describes and for this one: the key or target env
    absent. With either absent NO ARGV IS BUILT AT ALL, which is the mechanism,
    not the row.
    """
    ssh = SshRecorder(rc=0, text="")
    bot, ladder, ledger, tick, clock = _to_rung_2(
        monkeypatch, pi, env={}, run_ssh=ssh)
    rows = [r for r in _rows(ledger) if r["rung"] == RUNG_DAEMON_RESTART]
    assert [r["outcome"] for r in rows] == [OUTCOME_UNAVAILABLE], rows
    assert SSH_KEY_ENV in rows[0]["why"] and SSH_TARGET_ENV in rows[0]["why"]
    assert "no code default" in rows[0]["why"]
    assert ssh.argvs == [], "an argv was built with no key and no target"
    #: HALF THE PAIR IS STILL UNAVAILABLE, and the row names which half
    ssh2 = SshRecorder(rc=0, text="")
    _, _, ledger2, _, _ = _to_rung_2(
        monkeypatch, pi, env={SSH_KEY_ENV: "/home/ryan/.ssh/id_ed25519"}, run_ssh=ssh2)
    row = [r for r in _rows(ledger2) if r["rung"] == RUNG_DAEMON_RESTART][0]
    assert row["outcome"] == OUTCOME_UNAVAILABLE
    assert SSH_TARGET_ENV in row["why"] and SSH_KEY_ENV not in row["why"]
    assert ssh2.argvs == []


def test_rung_2_refused_at_firing_is_a_distinct_reading_from_unavailable(monkeypatch, pi):
    """THE ONE HONEST LIMIT OF STEP 0, AS A ROW.

    `sudo -n true` returning 0 proves non-interactive sudo for `true`. It does
    NOT prove that `systemctl restart reachy-mini-daemon` is permitted by the
    sudoers policy, and the restart is not run against a healthy robot to find
    out -- its live session is not a bench. So rung 2's first real exit code is
    a reading still to be taken, and a non-zero at firing time is
    `refused-at-firing`, never `unavailable`.
    """
    ssh = SshRecorder(rc=1, text="sudo: a password is required")
    bot, ladder, ledger, tick, clock = _to_rung_2(
        monkeypatch, pi,
        env={SSH_KEY_ENV: "/home/ryan/.ssh/id_ed25519",
             SSH_TARGET_ENV: "pollen@192.168.88.2"},
        run_ssh=ssh)
    rows = [r for r in _rows(ledger) if r["rung"] == RUNG_DAEMON_RESTART]
    assert [r["outcome"] for r in rows] == [OUTCOME_REFUSED_FIRING], rows
    assert OUTCOME_REFUSED_FIRING != OUTCOME_UNAVAILABLE
    assert "exited 1" in rows[0]["why"]
    assert "non-interactive sudo for `true`" in rows[0]["why"]
    #: THE ARGV IS THE BRIEF'S, EXACTLY, and the command half is the constant
    assert len(ssh.argvs) == 1
    argv = ssh.argvs[0]
    assert argv == ("ssh", "-o", "BatchMode=yes", "-o", "IdentitiesOnly=yes",
                    "-i", "/home/ryan/.ssh/id_ed25519", "pollen@192.168.88.2",
                    "sudo", "-n", "systemctl", "restart", "reachy-mini-daemon")
    assert argv[-5:] == cr.DAEMON_RESTART_COMMAND
    #: nothing of the Pi's is in the argv but the constant and the two env
    #: values the deployed box supplies
    assert [a for a in argv if "192.168.88.2" in a] == ["pollen@192.168.88.2"]


def test_rung_2_that_fires_clean_waits_for_a_frame_and_rung_3_gives_up(monkeypatch, pi):
    """The whole climb: rung 1 unavailable, rung 2 fires and no frame comes,
    rung 3 gives up for a cooldown -- and the cooldown then refuses a rung
    whose threshold has passed, with `cooling-down` and the time left on the
    row."""
    ssh = SshRecorder(rc=0, text="")
    bot, ladder, ledger, tick, clock = _to_rung_2(
        monkeypatch, pi,
        env={SSH_KEY_ENV: "/k", SSH_TARGET_ENV: "pollen@host"}, run_ssh=ssh)
    assert len(ssh.argvs) == 1, "rung 2 did not fire"
    #: the camera stays refused: the frame wait runs to its ceiling
    _run(tick, clock, cr.CAMERA_CEILING_S + 5.0)
    rows = [r for r in _rows(ledger) if r["rung"] == RUNG_DAEMON_RESTART]
    assert [r["outcome"] for r in rows] == [OUTCOME_NO_FRAME], rows
    #: and on to rung 3
    _run(tick, clock, RUNG3_AFTER_S)
    give_up = [r for r in _rows(ledger) if r["rung"] == RUNG_GIVE_UP]
    assert [r["outcome"] for r in give_up] == [OUTCOME_COOLING_DOWN], give_up
    assert give_up[0]["cooldown_left_s"] == pytest.approx(cr.COOLDOWN_S)
    assert "rungs 1 and 2 are spent" in give_up[0]["why"]
    #: THE COOLDOWN HOLDS. A new outage inside it is refused, once, with the
    #: time left on the row -- and the ladder issues nothing more.
    before = len(ssh.argvs)
    _run(tick, clock, 300.0)
    assert len(ssh.argvs) == before
    assert bot.stops == 0


# =====================================================================
# 4b. brief 601: the rung that stops the body starts it again
# =====================================================================


class DaemonRestart(SshRecorder):
    """Rung 2's spawner, and what the real `systemctl restart` does to the fake.

    The 2026-11-23 07:35:48Z restart left the daemon active with NO app
    running and :8765 not listening (brief 601): the daemon does not start the
    app it lost. So a clean exit here also puts the fake daemon into that
    state -- `current-app-status` answers the bare `null` -- and `wedged`
    makes the start it is then asked for answer 400, as the real one does.
    """

    def __init__(self, *, wedged: bool = False, rc: int | None = 0, text: str = "") -> None:
        super().__init__(rc=rc, text=text)
        self.bot: FakeRobot | None = None
        self.wedged = wedged

    def __call__(self, argv: tuple[str, ...], timeout: float) -> tuple[int | None, str]:
        assert self.bot is not None, "the restart stub was never handed its robot"
        self.bot.state = None
        self.bot.app = None
        self.bot.wedged = self.wedged
        return super().__call__(argv, timeout)


def _restarted_with_no_app(monkeypatch, pi, ssh: DaemonRestart):
    def build() -> FakeRobot:
        bot = pi()
        ssh.bot = bot
        return bot
    out = _to_rung_2(monkeypatch, build,
                     env={SSH_KEY_ENV: "/k", SSH_TARGET_ENV: "pollen@host"}, run_ssh=ssh)
    assert len(ssh.argvs) == 1, "rung 2 did not fire"
    return out


def _posts(bot: FakeRobot) -> list[str]:
    return [p for m, p in bot.calls if m == "POST"]


def test_601_a_daemon_restarted_with_no_app_is_started_and_passes_on_frames(
        monkeypatch, pi):
    """BRIEF 601, ARM 1. The daemon restarted and no app came with it: the
    ladder issues the route's own start (`start-app/body`) and the rung
    passes when a fresh frame arrives -- no give-up, nobody needed.

    PRE-FIX: after the restart rung 2 only waited for a frame, so no start was
    ever posted and the body stayed down (the 11-23 outage)."""
    ssh = DaemonRestart()
    bot, ladder, ledger, tick, clock = _restarted_with_no_app(monkeypatch, pi, ssh)
    _run(tick, clock, 10.0)
    assert _posts(bot) == [f"{START_PATH}body"], bot.calls
    assert bot.started == ["body"] and bot.state == "running"
    fresh = [frame_response(7)]
    fresh.extend(not_modified(7) for _ in range(40))
    _install(monkeypatch, _script_factory(fresh))
    _run(tick, clock, 12.0)
    rows = [r for r in _rows(ledger) if r["rung"] == RUNG_DAEMON_RESTART]
    assert [r["outcome"] for r in rows] == [OUTCOME_FRAME_RETURNED], rows
    assert rows[0]["steps"][:2] == ["daemon restart issued", "daemon answered (state '')"]
    assert "start posted (body)" in rows[0]["steps"]
    assert "app running" in rows[0]["steps"]
    #: the outage closed on that frame, and nobody was called for
    assert tick.ingest.health.fault_since_ts is None
    assert [r for r in _rows(ledger) if r["rung"] == RUNG_GIVE_UP] == []


def test_601_a_refused_start_needs_a_person_and_the_line_names_the_start(
        monkeypatch, pi, caplog):
    """BRIEF 601, ARM 2. The start after the restart is refused (the wedged
    daemon's 400 "An app is already running"): the ladder ends at "needs a
    person", and the line says it was the START that failed."""
    ssh = DaemonRestart(wedged=True)
    bot, ladder, ledger, tick, clock = _restarted_with_no_app(monkeypatch, pi, ssh)
    caplog.set_level("CRITICAL", logger=cr.log.name)
    _run(tick, clock, RUNG3_AFTER_S)
    assert _posts(bot) == [f"{START_PATH}body"], bot.calls
    assert bot.start_refusals == 1
    rung2 = [r for r in _rows(ledger) if r["rung"] == RUNG_DAEMON_RESTART]
    assert [r["outcome"] for r in rung2] == [OUTCOME_NO_FRAME], rung2
    assert "the start POST answered 400" in rung2[0]["why"]
    give_up = [r for r in _rows(ledger) if r["rung"] == RUNG_GIVE_UP]
    assert [r["outcome"] for r in give_up] == [OUTCOME_COOLING_DOWN], give_up
    why = give_up[0]["why"]
    assert "needs a person: the app START after the daemon restart failed" in why, why
    assert "the start POST answered 400" in why, why
    assert "CAMERA" not in why, why
    line = [r.getMessage() for r in caplog.records if "GIVING UP" in r.getMessage()]
    assert len(line) == 1 and "the app START after the daemon restart failed" in line[0], line


def test_601_an_app_up_with_no_frames_needs_a_person_and_the_line_names_the_camera(
        monkeypatch, pi, caplog):
    """BRIEF 601, ARM 3. The start lands and the app runs, but the camera
    delivers no fresh frame: "needs a person", and the line says CAMERA."""
    ssh = DaemonRestart()
    bot, ladder, ledger, tick, clock = _restarted_with_no_app(monkeypatch, pi, ssh)
    caplog.set_level("CRITICAL", logger=cr.log.name)
    #: the camera stays refused for the whole frame wait and past rung 3
    _run(tick, clock, RUNG3_AFTER_S)
    assert _posts(bot) == [f"{START_PATH}body"], bot.calls
    assert bot.started == ["body"] and bot.state == "running"
    rung2 = [r for r in _rows(ledger) if r["rung"] == RUNG_DAEMON_RESTART]
    assert [r["outcome"] for r in rung2] == [OUTCOME_NO_FRAME], rung2
    assert "app running" in rung2[0]["steps"]
    give_up = [r for r in _rows(ledger) if r["rung"] == RUNG_GIVE_UP]
    assert [r["outcome"] for r in give_up] == [OUTCOME_COOLING_DOWN], give_up
    why = give_up[0]["why"]
    assert "needs a person: the CAMERA gave no fresh frame with the app running" in why, why
    assert "START" not in why, why
    line = [r.getMessage() for r in caplog.records if "GIVING UP" in r.getMessage()]
    assert len(line) == 1 and "the CAMERA gave no fresh frame" in line[0], line


def test_601_a_timed_out_restart_still_starts_the_app_and_its_row_says_timed_out(
        monkeypatch, pi):
    """BRIEF 601: a restart whose ssh did not finish (rc None, `_run_ssh`'s
    timeout) may still have restarted the daemon, which then has no app. The
    walk goes on to the daemon wait, the start and the frame as after a clean
    exit; the row is told apart by its first step, `timed-out`, and it is not
    `refused-at-firing`.

    PRE-FIX: rc None was rowed `refused-at-firing` and no start followed."""
    ssh = DaemonRestart(rc=None, text="timed out after 10 s")
    bot, ladder, ledger, tick, clock = _restarted_with_no_app(monkeypatch, pi, ssh)
    _run(tick, clock, 10.0)
    assert _posts(bot) == [f"{START_PATH}body"], bot.calls
    assert bot.started == ["body"] and bot.state == "running"
    fresh = [frame_response(7)]
    fresh.extend(not_modified(7) for _ in range(40))
    _install(monkeypatch, _script_factory(fresh))
    _run(tick, clock, 12.0)
    rows = [r for r in _rows(ledger) if r["rung"] == RUNG_DAEMON_RESTART]
    assert [r["outcome"] for r in rows] == [OUTCOME_FRAME_RETURNED], rows
    steps = rows[0]["steps"]
    assert steps[0] == "daemon restart timed-out (timed out after 10 s)", steps
    assert "daemon restart issued" not in rows[0]["steps"]
    #: AND A REAL NON-ZERO EXIT KEEPS ITS REFUSAL: covered by
    #: `test_rung_2_refused_at_firing_is_a_distinct_reading_from_unavailable`.


def test_601_rung_1_never_ends_on_a_stop(monkeypatch, pi):
    """BRIEF 601: "a rung never leaves the body with its app stopped as the
    last thing it did". A stop that is never confirmed (the fake is not
    reaped, so it sits at `stopping` to the 60 s ceiling) is still followed
    by the start, and the row says the stop was not confirmed.

    PRE-FIX: the stop ceiling rowed `fired-and-no-frame` with the stop as the
    walk's last request."""
    bot = pi()
    clock, ledger, stage = FakeClock(), LogLedger(), RecordingStage("detect")
    ladder, cfg = _ladder(bot, clock, run_ssh=SshRecorder())
    tick = _tick_with(ladder, cfg, clock, ledger, stage)
    _frozen_then_refused(monkeypatch, clock, ledger, stage, tick)
    _run(tick, clock, BOUND_S - tick.ingest.health.fault_s + cr.STOP_CEILING_S + 10.0)
    assert _posts(bot) == [STOP_PATH, f"{START_PATH}body"], bot.calls
    rows = _rows(ledger)
    assert [(r["rung"], r["outcome"]) for r in rows] == [
        (RUNG_APP_WAY_BACK, OUTCOME_NO_FRAME)], rows
    assert any(s.startswith("stop not confirmed") for s in rows[0]["steps"]), rows[0]["steps"]
    assert "the start POST answered 400" in rows[0]["why"]


# =====================================================================
# 4c. brief 606: the ladder says where it ended and waits its own worst case
# =====================================================================


def test_606_a_daemon_restart_that_never_restarted_names_the_daemon_restart(
        monkeypatch, pi, caplog):
    """BRIEF 606, ARM 1. Rung 2 never restarts the daemon -- sudo says no at
    firing, or its key and target are absent so no argv is built -- and the
    ladder's last line, "needs a person", names THE DAEMON RESTART.

    PRE-FIX: `_needs_person` was set only on a rung-2 `fired-and-no-frame`,
    so both of these ended on a give-up line with no clause at all."""
    for env, ssh, said in (
            ({SSH_KEY_ENV: "/k", SSH_TARGET_ENV: "pollen@host"},
             SshRecorder(rc=1, text="sudo: a password is required"), "exited 1"),
            ({}, SshRecorder(rc=0, text=""), "no code default")):
        caplog.clear()
        caplog.set_level("CRITICAL", logger=cr.log.name)
        bot, ladder, ledger, tick, clock = _to_rung_2(monkeypatch, pi, env=env, run_ssh=ssh)
        _run(tick, clock, RUNG3_AFTER_S)
        give_up = [r for r in _rows(ledger) if r["rung"] == RUNG_GIVE_UP]
        assert [r["outcome"] for r in give_up] == [OUTCOME_COOLING_DOWN], give_up
        why = give_up[0]["why"]
        assert "needs a person: the DAEMON RESTART" in why, why
        assert said in why, why
        assert "START after" not in why and "CAMERA" not in why, why
        line = [r.getMessage() for r in caplog.records if "GIVING UP" in r.getMessage()]
        assert len(line) == 1 and "needs a person: the DAEMON RESTART" in line[0], line


def test_606_every_end_of_the_ladder_names_its_failed_step():
    """BRIEF 606: every end names the step that failed -- the stop, the daemon
    restart, the app start, the camera check -- and the line is built from the
    walk's own phase, not from which rung happened to be last."""
    clock = FakeClock()
    ladder = CameraRecoveryLadder(Config(), clock=clock, get=lambda u, t: (None, "", "x"),
                                  post=lambda u, t: (None, "x"),
                                  run_ssh=SshRecorder(), query=_no_heal, arm=True, env={})
    health = _FaultedHealth(CAMERA_ERROR, RUNG3_AFTER_S + 1.0)
    cases = (
        (RUNG_APP_WAY_BACK, None, OUTCOME_UNAVAILABLE, "the STOP"),
        (RUNG_APP_WAY_BACK, cr._PHASE_START, OUTCOME_NO_FRAME, "the app START"),
        (RUNG_APP_WAY_BACK, cr._PHASE_AWAIT_RUNNING, OUTCOME_NO_FRAME, "the app START"),
        (RUNG_APP_WAY_BACK, cr._PHASE_AWAIT_FRAME, OUTCOME_NO_FRAME, "the CAMERA"),
        (RUNG_DAEMON_RESTART, None, OUTCOME_UNAVAILABLE, "the DAEMON RESTART"),
        (RUNG_DAEMON_RESTART, cr._PHASE_SSH, OUTCOME_REFUSED_FIRING, "the DAEMON RESTART"),
        (RUNG_DAEMON_RESTART, cr._PHASE_AWAIT_DAEMON, OUTCOME_NO_FRAME, "the DAEMON RESTART"),
        (RUNG_DAEMON_RESTART, cr._PHASE_START, OUTCOME_NO_FRAME, "the app START"),
        (RUNG_DAEMON_RESTART, cr._PHASE_AWAIT_FRAME, OUTCOME_NO_FRAME, "the CAMERA"),
    )
    for rung, phase, outcome, named in cases:
        ladder._needs_person = None
        ladder._rowed.clear()
        ladder._rung, ladder._phase = rung, phase
        ladder._verdict(outcome, health, why="because")
        assert ladder._needs_person is not None, (rung, phase, outcome)
        assert ladder._needs_person.startswith(named), (rung, phase, ladder._needs_person)
        assert "(because)" in ladder._needs_person, ladder._needs_person
    #: A STOP THAT WAS NOT CONFIRMED IS ON THE LINE TOO, beside the step that ended it
    ladder._needs_person = None
    ladder._rowed.clear()
    ladder._rung, ladder._phase = RUNG_APP_WAY_BACK, cr._PHASE_AWAIT_FRAME
    ladder._steps = ["app read (body)", "stop not confirmed: the stop POST answered None (x)"]
    ladder._verdict(OUTCOME_NO_FRAME, health, why="because")
    assert ladder._needs_person.startswith("the CAMERA"), ladder._needs_person
    assert "the STOP was not confirmed" in ladder._needs_person, ladder._needs_person
    #: AND A CLIMB THAT ISSUED NOTHING SAYS SO, rather than ending on no clause
    fresh = CameraRecoveryLadder(Config(), clock=clock, get=lambda u, t: (None, "", "x"),
                                 post=lambda u, t: (None, "x"), run_ssh=SshRecorder(),
                                 query=_no_heal, arm=True, env={})
    fresh._episode = health.fault_since_ts      # this episode, so the blocks stand
    fresh._blocked.update({RUNG_APP_WAY_BACK, RUNG_DAEMON_RESTART})
    row = fresh.consider(health, None)
    assert row["rung"] == RUNG_GIVE_UP
    assert "needs a person: no step of the way back was issued" in row["why"], row["why"]


def _worst_case_pi(clock: FakeClock, fired_at: float):
    """Doubles for rung 2 at its WORST CASE, keyed off the fake clock.

    The daemon answers `current-app-status` only at the LAST poll before its
    ceiling (with no app: the bare `null`), the started app reports `starting`
    until the last poll before the start's ceiling, and no fresh frame ever
    comes, so every wait of the walk runs to its own ceiling.
    """
    started: list[float] = []

    def get(url: str, timeout: float) -> tuple[int | None, str, str | None]:
        if url.endswith(SHELL_STATUS_PATH):
            return 200, json.dumps({"health": {"camera": "fault"}}), None
        assert url.endswith(APP_STATUS_PATH), url
        if not started:
            if clock.t + cr.POLL_EVERY_S < fired_at + cr.DAEMON_CEILING_S:
                return None, "", "connection refused"
            return 200, "null", None
        if clock.t + cr.POLL_EVERY_S < started[0] + cr.START_CEILING_S:
            return 200, json.dumps({"state": "starting"}), None
        return 200, json.dumps({"state": "running"}), None

    def post(url: str, timeout: float) -> tuple[int | None, str | None]:
        assert url.endswith(f"{START_PATH}body"), url
        started.append(clock.t)
        return 200, None

    return get, post, started


def test_606_rung_3_is_not_due_while_rung_2_at_its_worst_case_is_still_at_work():
    """BRIEF 606, ARM 2. Rung 2 fires at its threshold and every wait of its
    walk runs to its ceiling (the daemon, the start, the camera). Rung 3 does
    not start before rung 2 returns -- and not only because a walk owns the
    tick: rung 3's OWN threshold is not passed on any tick of that walk, so
    the decision the ladder would take on it is never "give up".

    PRE-FIX: `RUNG3_AFTER_S` was rung 2's threshold plus 150 s (the daemon and
    camera ceilings, written before 601 added the start), while this walk takes
    236 s; from 150 s in, every tick of it was past rung 3's threshold.
    """
    clock = FakeClock()
    step = 0.25                              # binary-exact, so the poll grid is exact
    fired_at = 2000.0
    clock.t = fired_at - cr.RUNG1_BUDGET_S   # rung 1's tick, one budget earlier
    fault_at_fire = RUNG2_AFTER_S + step     # strictly past rung 2's threshold
    get, post, started = _worst_case_pi(clock, fired_at)
    ssh = SshRecorder(rc=0, text="")
    ladder = CameraRecoveryLadder(Config(), clock=clock, get=get, post=post, run_ssh=ssh,
                                  query=_no_heal, arm=True, env={SSH_KEY_ENV: "/k",
                                                                 SSH_TARGET_ENV: "pollen@host"})

    def health() -> _FaultedHealth:
        return _FaultedHealth(CAMERA_ERROR, fault_at_fire + (clock.t - fired_at))

    #: rung 1 is spent by a `/status` with no app name (UNAVAILABLE)
    rows = [ladder.consider(health(), None)]
    assert rows[0]["rung"] == RUNG_APP_WAY_BACK and rows[0]["outcome"] == OUTCOME_UNAVAILABLE
    clock.t = fired_at
    in_walk: list[float] = []
    rung2_row = None
    while rung2_row is None:
        assert clock.t < fired_at + 3600.0, "rung 2 never returned"
        h = health()
        row = ladder.consider(h, None)
        if ssh.argvs and ladder._phase is not None:
            in_walk.append(h.fault_s)
            #: THE DECISION THE LADDER WOULD TAKE IF THE WALK DID NOT OWN THE TICK
            assert ladder._next_rung(h.fault_s) != RUNG_GIVE_UP, (
                f"rung 3 was due {clock.t - fired_at:.2f} s into rung 2's walk "
                f"(fault {h.fault_s:.3f} s past {RUNG3_AFTER_S:.3f} s)")
        if row is not None:
            assert row["rung"] == RUNG_DAEMON_RESTART, row
            rung2_row = row
        clock.advance(step)
    assert len(ssh.argvs) == 1 and len(started) == 1
    assert rung2_row["outcome"] == OUTCOME_NO_FRAME
    assert "app running" in rung2_row["steps"]
    #: AT ITS WORST CASE: every ceiling spent, short of it only by the poll grid
    elapsed = rung2_row["elapsed_s"]
    walked = cr.DAEMON_CEILING_S + cr.START_CEILING_S + cr.CAMERA_CEILING_S
    assert walked - 2 * cr.POLL_EVERY_S <= elapsed <= walked, elapsed
    assert max(in_walk) <= RUNG3_AFTER_S
    assert elapsed <= RUNG3_AFTER_S - RUNG2_AFTER_S
    #: and once it has returned, rung 3 comes at its own threshold
    give_up = None
    while give_up is None:
        assert clock.t < fired_at + 3600.0, "rung 3 never came"
        give_up = ladder.consider(health(), None)
        clock.advance(step)
    assert give_up["rung"] == RUNG_GIVE_UP
    assert give_up["fault_s"] > RUNG3_AFTER_S


def test_606_the_wait_before_a_rung_is_computed_from_the_rung_below_it():
    """BRIEF 606, ARM 3. The two constants cannot disagree: the wait before the
    next rung is COMPUTED from the rung below's worst case, and that worst case
    is the sum of the very ceilings its walk waits on -- read off the module's
    own source, so a second number typed beside them is a red, not a review
    note.

    PRE-FIX: `RUNG2_BUDGET_S = DAEMON_CEILING_S + CAMERA_CEILING_S`, the
    daemon and the camera but not the start 601 put between them."""
    import ast
    tree = ast.parse(pathlib.Path(cr.__file__).read_text())
    assigned: dict[str, ast.expr] = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 \
                and isinstance(node.targets[0], ast.Name):
            assigned[node.targets[0].id] = node.value

    def names(expr: ast.expr) -> list[str]:
        assert not [n for n in ast.walk(expr) if isinstance(n, ast.Constant)], (
            f"a literal in {ast.unparse(expr)!r}: a second number that can drift")
        return sorted(n.id for n in ast.walk(expr) if isinstance(n, ast.Name))

    #: each rung's worst case is the ceilings of the phases its walk waits on
    assert names(assigned["RUNG1_BUDGET_S"]) == sorted(
        ["STOP_CEILING_S", "START_CEILING_S", "CAMERA_CEILING_S"])
    assert names(assigned["RUNG2_BUDGET_S"]) == sorted(
        ["DAEMON_CEILING_S", "START_CEILING_S", "CAMERA_CEILING_S"])
    #: and each wait is the rung below's threshold plus its worst case
    assert names(assigned["RUNG2_AFTER_S"]) == sorted(["RUNG1_AFTER_S", "RUNG1_BUDGET_S"])
    assert names(assigned["RUNG3_AFTER_S"]) == sorted(["RUNG2_AFTER_S", "RUNG2_BUDGET_S"])
    assert RUNG3_AFTER_S - RUNG2_AFTER_S == pytest.approx(
        cr.DAEMON_CEILING_S + cr.START_CEILING_S + cr.CAMERA_CEILING_S)
    #: the walk's own deadlines are those same names: rung 2 sets its daemon
    #: deadline from DAEMON_CEILING_S, its start's from START_CEILING_S and its
    #: frame wait's from CAMERA_CEILING_S
    src = inspect.getsource(cr.CameraRecoveryLadder)
    for name in ("DAEMON_CEILING_S", "START_CEILING_S", "CAMERA_CEILING_S"):
        assert f"now + {name}" in src, name


# =====================================================================
# 5. the flap: the per-hour bound, and it is ON the row
# =====================================================================


def test_a_flapping_camera_is_not_restarted_in_a_loop(monkeypatch, pi):
    """BRIEF 275 STEP 2: "a flapping camera is not restarted in a loop:
    attempts per hour are bounded and the bound is on the row."

    Perception had no per-hour limiter at all. The STRUCTURE is
    `camera_heal._decide`'s -- a rolling list pruned to the hour, the gates in
    a fixed order so the FIRST refusal is the recorded one -- and the numbers
    are the census's: a floor of 113.002 s (the gap between the one fragment
    pair in the record) and four actuations an hour (double the worst hour the
    47 outages replay to).

    THE FLAP IS DRIVEN THROUGH THE PRODUCTION PATH: the camera comes back and
    dies again, so each cycle is a new `$.since` and a new episode, which is
    the only way the ladder can be asked to act twice.
    """
    bot = pi()
    clock, ledger, stage = FakeClock(), LogLedger(), RecordingStage("detect")
    ladder, cfg = _ladder(bot, clock, run_ssh=SshRecorder())
    tick = _tick_with(ladder, cfg, clock, ledger, stage)
    _frozen_then_refused(monkeypatch, clock, ledger, stage, tick)

    for cycle in range(6):
        #: past the bound, through the walk, and out the far side of rung 1's
        #: own frame wait -- so each cycle is one whole rung-1 decision.
        _drive(tick, clock, bot, BOUND_S + cr.CAMERA_CEILING_S + 20.0)
        #: the camera returns -- long enough for the fetch backoff to let a
        #: poll through, which is what closes the outage and ends the episode
        #: A STREAM OF DISTINCT FRAMES, not one frame and a 304 streak: one
        #: fresh frame followed by 304s is `frozen` again fifteen seconds later
        #: (`frozen_after_s`), which is the same outage wearing a second kind
        #: and not a flap.
        fresh = [frame_response(1000 + cycle * 500 + i) for i in range(200)]
        _install(monkeypatch, _script_factory(fresh))
        _drive(tick, clock, bot, 25.0)
        assert tick.ingest.health.state == CAMERA_OK, (
            f"cycle {cycle}: the camera never came back, so this is one long "
            f"outage and not a flap")
        #: and dies again: one flap, a new `$.since`, a new episode
        _install(monkeypatch, _raising(ConnectionRefusedError))
        _drive(tick, clock, bot, 25.0)

    assert ladder.attempts <= ATTEMPTS_PER_HOUR, (
        f"{ladder.attempts} actuations inside one hour against a ceiling of "
        f"{ATTEMPTS_PER_HOUR}; the flap was restarted in a loop")
    refused = [r for r in _rows(ledger) if r["outcome"] == OUTCOME_REFUSED_RATE]
    assert refused, f"the rate bound never fired: {[r['outcome'] for r in _rows(ledger)]}"
    #: THE BOUND IS ON THE ROW, both halves of it, and so is what was counted
    assert refused[0]["attempts_per_hour"] == ATTEMPTS_PER_HOUR
    assert refused[0]["min_attempt_gap_s"] == MIN_ATTEMPT_GAP_S
    assert refused[0]["attempts_in_hour"] >= 1
    assert ("floor is" in refused[0]["why"]
            or "at a ceiling of" in refused[0]["why"]), refused[0]["why"]
    #: and the stops the robot really took are bounded by the same number
    assert bot.stops <= ATTEMPTS_PER_HOUR


def test_the_floor_refuses_a_second_actuation_inside_the_fragment_gap():
    """THE FLOOR, DRIVEN DIRECTLY, because what it protects is a pair of
    outages 113 s apart that are ONE outage split by a perception restart --
    the 2026-09-15T03:20:29.525Z / 03:22:22.527Z pair, 113.002 s, which is
    where the floor's value comes from. The second fragment's rung 1 is
    refused with `refused-rate` and the time left on the row.
    """
    clock = FakeClock()
    ssh = SshRecorder(rc=0, text="")
    ladder, cfg = _ladder(None, clock, run_ssh=ssh,
                          env={SSH_KEY_ENV: "/k", SSH_TARGET_ENV: "u@h"})
    #: an actuation just happened (the first fragment's rung 1)
    ladder._attempts.append(clock.t)
    ladder.attempts = 1
    clock.advance(MIN_ATTEMPT_GAP_S - 1.0)
    row = ladder.consider(_FaultedHealth(CAMERA_ERROR, BOUND_S + 1.0,
                                         since="2026-09-15T03:22:22.527Z"), None)
    assert row is not None and row["outcome"] == OUTCOME_REFUSED_RATE
    assert row["rung"] == RUNG_APP_WAY_BACK
    assert row["next_allowed_in_s"] == pytest.approx(1.0)
    assert "floor is" in row["why"]
    #: ONCE PER DISTINCT (rung, outcome) PER EPISODE: a refusal that holds for
    #: a thousand ticks is one row. `ledger` is never pruned.
    clock.advance(0.5)
    assert ladder.consider(_FaultedHealth(CAMERA_ERROR, BOUND_S + 1.5,
                                          since="2026-09-15T03:22:22.527Z"), None) is None
    assert ladder.rows == 1


# =====================================================================
# 6. the interlock: the second actuator is excluded mechanically
# =====================================================================


def test_the_interlock_refuses_rung_1_on_a_recent_brain_side_heal(pi):
    """BRIEF 275's 2026-10-25 11:02Z AMENDMENT, AND IT IS MECHANICAL.

    The live brain constructs `brain.body.camera_heal.CameraHealWatcher`
    against the same camera. It is DISARMED today -- `BRAIN_CAMERA_HEAL` present
    and `BRAIN_CAMERA_HEAL_ARM` absent in the brain child's environ, both
    `camera heal` lines in `brain.log` reading `armed=False` -- and arming both
    actuators is a config error whose lever is Ryan's `BRAIN_CAMERA_HEAL_ARM`
    line in `brain.env`. The exclusion does not rest on that: rung 1 refuses on
    store evidence of a brain-side heal, and the evidence here is the row the
    REAL WRITER wrote, driven through its own `_decide`/`_heal`.
    """
    bot = pi()
    payloads = _heal_rows(bot)
    events = [p["event"] for p in payloads]
    assert CAMERA_HEAL_OUTCOME_EVENT in events, events
    #: the decided row that precedes a heal says so in its own field, which is
    #: the other half of what the interlock keys on
    decided = [p for p in payloads if p["event"] == CAMERA_HEAL_DECIDED_EVENT]
    assert decided and decided[0]["healing"] is True

    wall = 1_700_000_000.0
    rows = _ledger_rows(payloads, writer=cr.BRAIN_CAMERA_HEAL_WRITER,
                        ts=_iso(wall - 10.0))
    seen: list[dict] = []

    def query(table, where=None, order=None, limit=None):
        seen.append({"table": table, "where": where, "order": order, "limit": limit})
        return rows

    clock = FakeClock()
    ladder, cfg = _ladder(bot, clock, query=query, wall=lambda: wall)
    #: THE FAKE'S OWN COUNT BEFORE THE LADDER IS ASKED. It is not zero: the
    #: fixture above is the BRAIN's heal, which really posted a stop and a
    #: start to this robot, and that is the whole situation the interlock is
    #: about. What must not move is this number.
    stops_before, started_before = bot.stops, len(bot.started)
    assert stops_before == 1, f"the brain's own heal took no restart: {bot.calls}"
    row = ladder.consider(_FaultedHealth(CAMERA_ERROR, BOUND_S + 1.0), None)
    assert row is not None
    assert row["outcome"] == OUTCOME_REFUSED_SECOND_ACTUATOR
    assert row["rung"] == RUNG_APP_WAY_BACK
    assert "BRAIN_CAMERA_HEAL_ARM" in row["why"]
    assert ladder.attempts == 0, "rung 1 acted on top of the brain's own heal"
    assert (bot.stops, len(bot.started)) == (stops_before, started_before), (
        "rung 1 stacked a second restart on the brain's")

    #: THE QUERY IS KEYED BY DATAFLOW, NOT BY A GUESSED PATH: the `writer`
    #: COLUMN, whose value is the writer's own constant, and a `ts` floor that
    #: is an ISO string (an epoch against a text column matches everything).
    assert seen[0]["table"] == "ledger"
    assert seen[0]["where"]["writer"] == cr.BRAIN_CAMERA_HEAL_WRITER
    assert set(seen[0]["where"]["ts"]) == {">="}
    assert seen[0]["where"]["ts"][">="].endswith("Z")
    assert seen[0]["order"] == "id desc" and seen[0]["limit"] is not None


def test_the_interlock_reads_the_writers_own_writer_column_and_event_name():
    """READ THE PATH AT THE WRITER. Three dataflow assertions, because the
    interlock's whole soundness is that it selects on fields the brain really
    writes:

      1. `brain.body.camera_heal.WRITER` IS the string this package mirrors;
      2. `brain/app.py` wires that constant into the `writer=` of the sink it
         hands the watcher, so the `ledger` row really carries it;
      3. `camera_heal` writes the outcome event under `EVENT:` and sets
         `healing` True before it heals, which is what separates an ACTUATION
         from the `decided` row every episode gets whatever happens.
    """
    from brain.body import camera_heal as ch
    assert ch.WRITER == cr.BRAIN_CAMERA_HEAL_WRITER == "brain.body.camera_heal"
    app = (REPO_ROOT / "brain" / "src" / "brain" / "app.py").read_text()
    assert "from .body.camera_heal import WRITER as CAMERA_HEAL_WRITER" in app
    assert "writer=CAMERA_HEAL_WRITER," in app
    heal = (REPO_ROOT / "brain" / "src" / "brain" / "body" / "camera_heal.py").read_text()
    assert "EVENT: CAMERA_HEAL_OUTCOME_EVENT," in heal
    assert 'decided["healing"] = True' in heal
    #: AND THE DISTINCTION IS LOAD-BEARING: a disarmed watcher writes a
    #: `decided` row with `healing` False on every episode, so an interlock
    #: keyed on the writer alone would refuse rung 1 for ever -- an inert
    #: ladder. Driven: a decided row that is NOT a heal does not refuse.
    clock = FakeClock()
    wall = 1_700_000_000.0
    not_a_heal = [{"event": CAMERA_HEAL_DECIDED_EVENT, "reason": "disarmed",
                   "healing": False, "armed": False}]
    rows = _ledger_rows(not_a_heal, writer=ch.WRITER, ts=_iso(wall - 5.0))
    ladder, cfg = _ladder(None, clock, wall=lambda: wall,
                          query=lambda *a, **k: rows)
    blocked, why = ladder._second_actuator(clock.t)
    assert blocked is None, why
    assert "no brain-side heal" in why


def test_an_unreadable_interlock_is_absent_and_not_a_zero():
    """A BLIND CONTROL MEANS ABSENT, NEVER ZERO, and the row says which.

    Two blind cases, each with its own `why`: a sink with no read leg at all
    (the log fallback on a box with no brain), and a read that RAISED. Both
    refuse rung 1 with `refused-second-actuator-unreadable` -- a distinct word
    from the interlock firing on real evidence, because "I could not ask" and
    "I asked and there was none" are different readings and only one of them
    is a fact about the brain.
    """
    clock = FakeClock()
    ladder, cfg = _ladder(None, clock, query=None)
    row = ladder.consider(_FaultedHealth(CAMERA_ERROR, BOUND_S + 1.0), None)
    assert row["outcome"] == OUTCOME_REFUSED_SECOND_ACTUATOR_BLIND
    assert "no read leg" in row["why"] and "not a zero" in row["why"]
    assert OUTCOME_REFUSED_SECOND_ACTUATOR_BLIND != OUTCOME_REFUSED_SECOND_ACTUATOR

    def raising(*a, **k):
        raise StoreNotYet("no store yet: this sink wanted the store socket")

    clock2 = FakeClock()
    ladder2, _ = _ladder(None, clock2, query=raising)
    row2 = ladder2.consider(_FaultedHealth(CAMERA_ERROR, BOUND_S + 1.0), None)
    assert row2["outcome"] == OUTCOME_REFUSED_SECOND_ACTUATOR_BLIND
    assert "StoreNotYet" in row2["why"]
    assert ladder2.attempts == 0


def test_the_ticks_read_leg_refuses_an_unbound_sink_rather_than_answering_empty():
    """`PerceptionTick._recovery_query` asks the sink for its binding on EVERY
    call, because `RetryingLogLedger.store_bound` is the one of the three that
    MOVES -- and a plain `LogLedger` says False for ever and has no `query` at
    all. It raises `StoreNotYet`, never `[]`: an empty list from `query` is a
    legitimate answer (no brain-side heal) and would let both actuators fire.
    """
    clock, ledger, stage = FakeClock(), LogLedger(), RecordingStage("detect")
    tick = _tick_for(clock, ledger, stage)
    assert ledger.store_bound is False
    with pytest.raises(StoreNotYet):
        tick._recovery_query("ledger", where={"writer": "x"}, limit=1)
    #: and the production ladder really holds that leg
    assert tick.recovery._query == tick._recovery_query
    assert inspect.signature(tick._recovery_query).parameters.keys() == {
        "table", "where", "order", "limit"}


def test_a_refusal_after_a_walk_carries_no_field_of_that_walk():
    """THE WALK'S FIELDS DO NOT SURVIVE ITS VERDICT, and this arm is here
    because they did: SIX fields of the walk are read by the row builder --
    `elapsed_s` (`_started`), `steps`, `app`, `seq_before`, `since`
    (`_since_ts`) and `fault_s` (`_decided_fault_s`) -- so a value left
    standing after one rung's verdict was published on the NEXT row, which may
    be a refusal that started no walk at all. An `elapsed_s` measured from a
    walk that ended minutes ago, and a `steps` list naming calls that decision
    never made: a figure about the wrong subject, which is worse than an absent
    one.

    AND THIS ARM ASSERTED FOUR OF THE SIX, which is how `_since_ts` shipped:
    it was initialised, set by `_fire` and cleared NOWHERE, and the arm written
    for exactly this defect did not name it (brief 275's review, finding 1). It
    now asserts all six AND sweeps `camera_recovery._WALK_FIELDS`, so the next
    field can only be missed if it is missing from the module's own
    enumeration, which
    `test_every_attribute_of_the_ladder_is_enumerated_with_where_it_is_cleared`
    is the census against.

    Driven without the robot, because the subject is the ROW and not the walk:
    rung 2 fires (the stub refuses at firing, which ends its walk), and then a
    rung whose rate the floor refuses writes the next row.
    """
    clock = FakeClock()
    ssh = SshRecorder(rc=1, text="sudo: a password is required")
    ladder, cfg = _ladder(None, clock, run_ssh=ssh,
                          env={SSH_KEY_ENV: "/k", SSH_TARGET_ENV: "u@h"})
    #: RUNG 1 IS SPENT, SO RUNG 2 IS NEXT. The episode is seeded WITH the
    #: rung: `consider`'s first act is to clear the spent rungs when the
    #: outage's `$.since` differs from the one it holds, so seeding the set
    #: alone is wiped on the way in -- and rung 1 would then fire, which from
    #: a default `Config` means a real dial at 192.168.88.2 that the suite's
    #: socket guard refuses. That refusal is the guard doing its job, and it
    #: is how this seeding was found.
    health = _FaultedHealth(CAMERA_ERROR, RUNG2_AFTER_S + 1.0)
    ladder._episode = health.fault_since_ts
    ladder._rungs_done.add(RUNG_APP_WAY_BACK)
    fired = ladder.consider(health, None)
    assert fired["rung"] == RUNG_DAEMON_RESTART
    assert fired["outcome"] == OUTCOME_REFUSED_FIRING
    assert fired["steps"] == [] and fired["elapsed_s"] is not None
    assert fired["seq_before"] == 5_542_031
    #: THE FAMILY, NOT THE FIELD. `_verdict`'s own comment said "EVERY FIELD OF
    #: THE WALK IS CLEARED HERE" over a set nobody had enumerated: it cleared
    #: four of twelve. The module declares the twelve now, and `not` covers all
    #: four shapes a cleared field takes (None, [], (), 0.0), so a thirteenth
    #: field left standing after a verdict fails here whatever its type.
    for name in cr._WALK_FIELDS:
        assert not getattr(ladder, name), (
            f"{name} survived the verdict holding {getattr(ladder, name)!r}")

    #: a new outage, inside the floor: a refusal that walked nothing
    clock.advance(1.0)
    row = ladder.consider(_FaultedHealth(CAMERA_ERROR, BOUND_S + 1.0,
                                         since="2026-10-24T00:00:00.000Z"), None)
    assert row["outcome"] == OUTCOME_REFUSED_RATE
    assert row["elapsed_s"] is None, (
        f"a refusal that started no walk reported {row['elapsed_s']} s of one")
    assert row["steps"] == [], f"a refusal reported the last walk's steps: {row['steps']}"
    assert row["app"] is None
    assert row["seq_before"] is None
    #: THE FIFTH FIELD, WHICH THIS ARM DID NOT ASSERT AND IS THE WHOLE
    #: FINDING: `since` is read by `_row` out of `_since_ts`, `_since_ts` is
    #: set by `_fire` and was cleared NOWHERE, so this row -- a `refused-rate`
    #: refusal belonging to the 2026-10-24T00:00:00.000Z outage -- carried the
    #: PREVIOUS outage's `$.since` and a census grouping by `$.since` would
    #: file it under an outage that closed hours earlier. Four fields asserted
    #: and five mattering is how it survived the arm written for exactly this.
    assert row["since"] == "2026-10-24T00:00:00.000Z", (
        f"the row carries {row['since']!r}, which is the PREVIOUS outage's "
        "since on a refusal that belongs to a new episode")
    #: AND THE FAULT AGE IS THIS DECISION'S, never the ended walk's
    assert row["fault_s"] == pytest.approx(BOUND_S + 1.0)


# =====================================================================
# 8. BRIEF 275's REVIEW: the five findings, and the arm that holds each
# =====================================================================


def test_every_attribute_of_the_ladder_is_enumerated_with_where_it_is_cleared():
    """FINDING 1's FAMILY RATHER THAN ITS FIELD, AS A CLOSED CENSUS.

    `_since_ts` was initialised in `__init__`, set in `_fire` and cleared
    NOWHERE, so a new episode's refusal row carried the previous outage's
    `$.since`. It survived an arm written for exactly that defect because the
    arm asserted four fields and the module's own prose claimed twelve. The
    cure is a count with a denominator: the module declares its attributes in
    four groups, each group's comment proving where its members are cleared,
    and this asserts the ladder's `vars()` is EXACTLY their union -- so a new
    field cannot arrive without a clearing decision being taken for it.
    """
    clock = FakeClock()
    ladder, cfg = _ladder(None, clock)
    groups = (cr._WALK_FIELDS, cr._EPISODE_FIELDS, cr._BOX_FIELDS, cr._LADDER_FIELDS)
    declared = [n for g in groups for n in g]
    assert len(declared) == len(set(declared)), (
        "a name is in two groups: "
        f"{sorted({n for n in declared if declared.count(n) > 1})}")
    assert set(vars(ladder)) == set(declared), (
        f"undeclared: {sorted(set(vars(ladder)) - set(declared))}; "
        f"declared and absent: {sorted(set(declared) - set(vars(ladder)))}")
    #: the group sizes the comments claim, so a field moved between groups
    #: without its comment moving is a red and not a silent reclassification
    assert len(cr._WALK_FIELDS) == 12
    assert len(cr._EPISODE_FIELDS) == 5
    assert len(cr._BOX_FIELDS) == 2
    #: AND A FRESH LADDER HOLDS NO WALK, which is what makes `not` the right
    #: test for "cleared" in every arm that drives one.
    for name in cr._WALK_FIELDS:
        assert not getattr(ladder, name), name


def test_a_blind_interlock_costs_rung_1_and_not_the_whole_climb():
    """FINDING 2 OF BRIEF 275's REVIEW, AND THE RULING IS THE DESIGN.

    PRE-FIX, DRIVEN: 80 minutes of outage past rung 3's threshold with `query`
    raising `StoreNotYet` -- the case `PerceptionTick._recovery_query` exists
    for, before the store socket binds -- wrote ONE
    `refused-second-actuator-unreadable` row and then `None` for ever: attempts
    0, rungs_done [], no rung 2, no rung 3, no give-up. `_next_rung` offered
    only the lowest UNSPENT rung and the interlock's refusal deliberately
    spends none, so a store that could not be read meant the ladder could
    neither escalate nor give up for the whole outage.

    THE RULING, VERBATIM: "refusals have SCOPES and the scope decides what is
    still reachable. The interlock is rung-1-scoped: when it refuses, rung 1 is
    UNAVAILABLE FOR THIS EPISODE and `_next_rung` must offer rung 2 once rung
    2's threshold is passed. Rung 1 must NOT be counted as an attempt against
    the hourly ceiling -- so carry 'blocked this episode' in its own set,
    distinct from `_rungs_done`. The rate ceiling and the cooldown are
    box-scoped and must keep blocking ACTUATION, which is rungs 1 and 2. Rung
    3 is not an actuation -- it is the give-up record ('this needs a person'),
    so it must stay reachable past its threshold under every refusal scope,
    including a store that cannot be read, and it must be written exactly once
    per episode."
    """
    clock = FakeClock()
    ssh = SshRecorder(rc=0, text="")

    def raising(*a: Any, **k: Any) -> list[dict]:
        raise StoreNotYet("no store yet: this sink wanted the store socket")

    ladder, cfg = _ladder(None, clock, query=raising, run_ssh=ssh,
                          env={SSH_KEY_ENV: "/k", SSH_TARGET_ENV: "u@h"})
    rows: list[dict[str, Any]] = []
    fault_s = RUNG3_AFTER_S + 1.0
    for _ in range(8):                      # 80 minutes of outage
        row = ladder.consider(_FaultedHealth(CAMERA_ERROR, fault_s), None)
        if row is not None:
            rows.append(row)
        fault_s += 600.0
        clock.advance(600.0)

    assert [(r["rung"], r["outcome"]) for r in rows] == [
        (RUNG_APP_WAY_BACK, OUTCOME_REFUSED_SECOND_ACTUATOR_BLIND),
        (RUNG_DAEMON_RESTART, OUTCOME_NO_FRAME),
        (RUNG_GIVE_UP, OUTCOME_COOLING_DOWN),
    ], [(r["rung"], r["outcome"]) for r in rows]
    #: THE HONEST ABSENT COSTS THE HOURLY CEILING NOTHING: rung 1 issued
    #: nothing, so it is not an attempt -- which is why "blocked this episode"
    #: cannot be `_rungs_done`.
    assert ladder.attempts == 1, "the interlock's ABSENT was counted as an actuation"
    assert ladder._blocked == {RUNG_APP_WAY_BACK}
    assert ladder._rungs_done == {RUNG_DAEMON_RESTART, RUNG_GIVE_UP}
    assert rows[0]["attempts_in_hour"] == 0
    #: THE GIVE-UP ROW SAYS WHAT HAPPENED, which the old sentence could not:
    #: "rungs 1 and 2 are spent" over a rung 1 that never ran is a comment
    #: prescribing the report, and this repo has shipped that defect before.
    give_up = rows[-1]
    assert "rungs 1 and 2 are spent" not in give_up["why"], give_up["why"]
    assert "rung 1 was blocked for this episode and never ran" in give_up["why"]
    assert "rung 2 is spent" in give_up["why"]
    assert give_up["cooldown_left_s"] == pytest.approx(cr.COOLDOWN_S)
    assert give_up["since"] == "2026-10-23T22:57:25.524Z"
    #: NOT AN UNBOUNDED ROW WRITER: one row per rung attempted, and the dedupe
    #: holds for the rest of the episode however long it runs.
    for _ in range(50):
        fault_s += 600.0
        clock.advance(600.0)
        assert ladder.consider(_FaultedHealth(CAMERA_ERROR, fault_s), None) is None
    assert ladder.rows == 3, f"{ladder.rows} rows over 10 hours of one outage"
    #: and the real Pi was never dialled: one ssh, no HTTP leg at all
    assert len(ssh.argvs) == 1


def test_the_rate_ceiling_blocks_actuation_and_not_the_give_up_record():
    """THE OTHER HALF OF THE SCOPE RULING: box-scoped refusals keep blocking
    rungs 1 and 2, and rung 3 stays reachable past its threshold anyway.

    Rung 3 actuates nothing -- it is the record that this camera needs a
    person, and a box that has already spent its hourly ceiling on a camera
    still blind past `RUNG3_AFTER_S` is exactly the box that needs to say so. The
    give-up's sentence is built from what the climb really did, so a ceiling
    that held both actuating rungs reads as "never ran" and not as "spent".
    """
    clock = FakeClock()
    ssh = SshRecorder(rc=0, text="")
    ladder, cfg = _ladder(None, clock, run_ssh=ssh,
                          env={SSH_KEY_ENV: "/k", SSH_TARGET_ENV: "u@h"})
    #: THE CEILING'S OWN QUANTITY, seeded as the times the gate reads, far
    #: enough back that the FLOOR passes and the gate under test is the ceiling
    ladder._attempts = [clock.t - (MIN_ATTEMPT_GAP_S + 1.0)] * ATTEMPTS_PER_HOUR
    ladder.attempts = ATTEMPTS_PER_HOUR
    rows: list[dict[str, Any]] = []
    fault_s = RUNG3_AFTER_S + 1.0
    for _ in range(6):
        row = ladder.consider(_FaultedHealth(CAMERA_ERROR, fault_s), None)
        if row is not None:
            rows.append(row)
        fault_s += 1.0
        clock.advance(1.0)

    assert [(r["rung"], r["outcome"]) for r in rows] == [
        (RUNG_APP_WAY_BACK, OUTCOME_REFUSED_RATE),
        (RUNG_DAEMON_RESTART, OUTCOME_REFUSED_RATE),
        (RUNG_GIVE_UP, OUTCOME_COOLING_DOWN),
    ], [(r["rung"], r["outcome"]) for r in rows]
    assert "at a ceiling of" in rows[0]["why"]
    #: NOTHING ACTUATED: the ceiling held both actuating rungs
    assert ladder.attempts == ATTEMPTS_PER_HOUR, "the ceiling let an actuation through"
    assert ssh.argvs == []
    assert ladder._rungs_done == {RUNG_GIVE_UP}
    #: AND THE GIVE-UP SAYS SO, in the terms the row's reader can check
    assert rows[-1]["why"].startswith("rung 1 never ran; rung 2 never ran"), rows[-1]["why"]
    assert ladder._cooldown_until is not None


def _counting_pi(app: str = "body"):
    """An injected `get`/`post` pair that records the requests of EACH TICK.

    Not the `FakeRobot`: the subject is how many bounded requests ONE
    `consider` call pays, so the instrument is the call list and it has to be
    read per tick -- a total over the walk cannot tell one tick paying two
    requests from two ticks paying one, which is the whole finding. The three
    answers are the ones the walk really reads: `/status`'s `$.app`, a bare
    `null` for "no current app" (the shape `_app_state` returns "" for, and the
    shape that made a hand-run poll print `parse_fail` twelve times on
    2026-10-04) and `{"state": "running"}`.
    """
    state = {"running": True}
    calls: list[tuple[str, float]] = []

    def get(url: str, timeout: float) -> tuple[int | None, str, str | None]:
        calls.append((f"GET {url}", timeout))
        if url.endswith(SHELL_STATUS_PATH):
            return 200, json.dumps({"app": app, "health": {"camera": "fault"}}), None
        if url.endswith(APP_STATUS_PATH):
            if state["running"]:
                return 200, json.dumps({"state": "running"}), None
            return 200, "null", None
        return 404, "", "no such route on this stand-in"

    def post(url: str, timeout: float) -> tuple[int | None, str | None]:
        calls.append((f"POST {url}", timeout))
        state["running"] = not url.endswith(STOP_PATH)
        return 200, None

    return get, post, state, calls


def _counting_ladder(clock: FakeClock, get: Any, post: Any) -> CameraRecoveryLadder:
    """The ladder over `_counting_pi`, built directly: `_ladder(None, ...)`
    leaves `get`/`post` as the REAL ones, which against a default `Config` is
    the socket guard's job and not this arm's subject."""
    return CameraRecoveryLadder(
        Config(), clock=clock, wall=lambda: 1_700_000_000.0, get=get, post=post,
        run_ssh=SshRecorder(), query=_no_heal, arm=True, env=NO_PI_ENV)


def test_rung_1_pays_at_most_one_request_per_tick_and_the_stop_is_its_own_phase():
    """FINDING 3 OF BRIEF 275's REVIEW, AND THE CLAIM WAS IN TWO COMMENTS.

    "one phase, at most one request, per tick" (the module docstring) and "At
    most ONE row and at most ONE request per call" (`consider`) were both false
    on the one tick that matters: rung 1's firing tick paid GET `/status` for
    the app name AND POST `stop-current-app`. MEASURED PRE-FIX: 2 requests and
    a 6.0 s worst case at `timeout_s` 3.0, against a tick of 1/15 s. The stop
    is its own phase now -- `_PHASE_STOP`, the constant that was declared and
    never used -- one tick later, ~1/pull_hz, 67 ms at 15 Hz.
    """
    clock = FakeClock()
    get, post, state, calls = _counting_pi()
    ladder = _counting_ladder(clock, get, post)
    health = _FaultedHealth(CAMERA_FROZEN, BOUND_S + 1.0)
    per_tick: list[list[tuple[str, float]]] = []
    for _ in range(40):
        calls.clear()
        ladder.consider(health, None)
        per_tick.append(list(calls))
        clock.advance(cr.POLL_EVERY_S)

    worst = max(len(c) for c in per_tick)
    assert worst == 1, (
        f"a tick paid {worst} bounded requests: {[c for c in per_tick if len(c) > 1]}")
    #: AND THE WORST CASE IN SECONDS IS ONE TIMEOUT, which is the figure the
    #: docstring now names: 3.0 s, not the measured 6.0.
    worst_s = max(sum(t for _, t in c) for c in per_tick)
    assert worst_s == pytest.approx(Config().timeout_s)
    #: THE WALK IS THE SAME WALK, in the same order, one request per tick
    issued = [name for c in per_tick for name, _ in c]
    assert issued[0].endswith(SHELL_STATUS_PATH), issued[:4]
    assert issued[1].endswith(STOP_PATH), issued[:4]
    assert issued[2].endswith(APP_STATUS_PATH), issued[:4]
    assert issued[3].endswith(f"{START_PATH}body"), issued[:4]
    #: and the two that used to share a tick are on two CONSECUTIVE ticks
    firing = [i for i, c in enumerate(per_tick) if c and c[0][0].endswith(SHELL_STATUS_PATH)]
    stopping = [i for i, c in enumerate(per_tick) if c and c[0][0].endswith(STOP_PATH)]
    assert firing and stopping and stopping[0] == firing[0] + 1, (firing, stopping)


def test_a_camera_that_comes_back_before_the_stop_is_not_stopped():
    """THE ONE HOLE THE SPLIT OPENS, CLOSED IN THE SAME LANDING.

    Splitting the status read from the stop puts one tick between them, and the
    camera can come back inside it -- which is the one thing `BOUND_S` exists
    to prevent (11 of 11 self-healed outages not restarted) at a smaller scale.
    `_PHASE_STOP` is the only phase before an actuation, so it is the only
    phase that may abandon: nothing has been issued, so there is no start POST
    that has to follow a stop. No row, because the ladder issued nothing and
    perception writes `camera_recovered` for the return itself; and nothing
    against the rate budget, because nothing was actuated.
    """
    clock = FakeClock()
    get, post, state, calls = _counting_pi()
    ladder = _counting_ladder(clock, get, post)
    assert ladder.consider(_FaultedHealth(CAMERA_FROZEN, BOUND_S + 1.0), None) is None
    assert len(calls) == 1 and calls[0][0].endswith(SHELL_STATUS_PATH), calls
    assert ladder._phase == cr._PHASE_STOP, "the stop is not a phase of its own"
    #: the camera comes back in that one tick, in the shape the real
    #: `CameraHealth` reports it: no fault, no `$.since`
    clock.advance(1.0 / 15.0)
    calls.clear()
    assert ladder.consider(_FaultedHealth(CAMERA_OK, 0.0, since=None), None) is None
    assert calls == [], f"the app was stopped after its camera came back: {calls}"
    assert ladder.attempts == 0 and ladder.rows == 0
    assert ladder._attempts == [], "an actuation was counted against the rate budget"
    for name in cr._WALK_FIELDS:
        assert not getattr(ladder, name), (
            f"{name} survived an abandoned walk holding {getattr(ladder, name)!r}")


def test_the_faults_sub_keys_are_a_declared_surface_and_the_set_is_equal():
    """FINDING 4, AND IT WAS THE REVIEWER'S ERROR, NOT THE AUTHOR'S.

    `tick.py`'s comment said `recovery_rows` sits under `faults` because "this
    dict's sub-keys are not a declared surface (`TICK_FAULTS` is the only
    constant over it)". They ARE: `TICK_FAULT_WRITES` is a declared frozenset
    in BOTH key modules, enumerating exactly the seven sub-keys that existed
    before brief 275 -- so the declared set was 7 of 8 and nothing in the tree
    noticed, because its only consumer tests NON-MEMBERSHIP
    (`tests/rules/test_perception_store_sink_recovery.py`'s read-leg arm). An
    equality arm would have redded, and there was none. This is it: equality
    against the row the real writer produces.
    """
    import brain.row_keys as bk
    import perception.row_keys as pk

    clock, ledger, stage = FakeClock(), LogLedger(), RecordingStage("detect")
    tick = _tick_for(clock, ledger, stage)
    faults = tick.summary_row()["faults"]
    assert set(faults) == set(pk.TICK_FAULT_WRITES), (
        f"the writer writes {sorted(set(faults) - set(pk.TICK_FAULT_WRITES))} that "
        f"is not declared, and declares "
        f"{sorted(set(pk.TICK_FAULT_WRITES) - set(faults))} that it does not write")
    assert "recovery_rows" in pk.TICK_FAULT_WRITES
    assert len(pk.TICK_FAULT_WRITES) == 8
    #: ONE DECLARATION IN TWO MODULES: `test_row_keys.py`'s
    #: `test_the_two_keys_modules_agree` holds this for every mirrored name,
    #: asserted here too because this is the landing that moved both halves.
    assert bk.TICK_FAULT_WRITES == pk.TICK_FAULT_WRITES
    #: AND THE COMMENT AGREES WITH THE CODE, which is the other half: a comment
    #: that prescribes the next reader's report is a defect this repo has
    #: shipped, and this one said the surface was undeclared.
    src = (REPO_ROOT / "perception" / "src" / "perception" / "tick.py").read_text()
    assert "not a declared surface" not in src


def test_the_ladders_public_surface_is_exactly_what_production_calls():
    """FINDING 5: `snapshot()` HAD NO CALLER, AND IT REPORTED A STALE RUNG.

    No caller in `perception/`, `brain/` or `tests/`, and it published `_rung`,
    which `_fire` set and nothing cleared -- so the one reader it eventually
    got would have been told the rung of a walk that ended an hour ago, under
    the name of a live reading. Dead code that reports a stale reading gets a
    caller or gets deleted; brief 275 gives it no caller. The census is the
    pin, so a second uncalled public reader cannot arrive quietly.
    """
    public = {n for n, v in vars(CameraRecoveryLadder).items()
              if not n.startswith("_") and callable(v)}
    assert public == {"consider"}, (
        f"{sorted(public)} is public on the ladder: `tick.py` calls `consider` "
        "and nothing else, and an uncalled reader of walk state tells its first "
        "caller a stale reading under a live name")
    tick_src = (REPO_ROOT / "perception" / "src" / "perception" / "tick.py").read_text()
    assert "self.recovery.consider(" in tick_src
    assert "recovery.snapshot" not in tick_src
    #: and it was never exported, so nothing outside could have been reading it
    assert "snapshot" not in cr.__all__
