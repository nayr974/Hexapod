"""252: a boot probe that fails on a dead engine is re-attempted until it lands.

The 2026-10-22 instance: the brain started at 08:21:03Z with Tier A refusing
connections, `Brain._align` logged a warning and returned with `self.aligned`
still `None`, the engine returned at ~08:27Z, and nothing re-attempted. The
brain served an unaligned prefix for 5 h 33 m until a restart.

Every fixture here drives the production entry point — `BootProbes.tick` —
against a brain double whose engine refuses for N ticks and then answers,
and asserts the probe lands AFTER the return with its delay on the row. The
double is built from the attributes the real `Brain` sets, so a rename on
the brain is a failure here rather than a test that keeps passing.
"""

from __future__ import annotations

import pytest
from brain.boot_probes import (
    ALIGNMENT,
    ENGINE_BOOT,
    BootProbes,
)


class _Config:
    align = True


class _Store:
    def __init__(self):
        self.rows: list[dict] = []

    def append(self, table, value, *, writer):
        assert table == "ledger"
        self.rows.append({"writer": writer, **value})
        return len(self.rows)


class _Brain:
    """A brain whose engine refuses until `answers_at`.

    The attribute names are the real `Brain`'s: `config.align`, `aligned`,
    `engine_verification`, `warm_tool_specs`, `_align_now`, `_log_alignment`,
    `_verify_engine_boot`, `store`.
    """

    def __init__(self, *, answers_at: float):
        self.config = _Config()
        self.aligned = None
        self.engine_verification = {"status": "unavailable", "warnings": []}
        self.store = _Store()
        self.answers_at = answers_at
        self.now = 0.0
        self.align_calls = 0
        self.verify_calls = 0
        self.logged: list[str] = []

    def warm_tool_specs(self):
        return []

    def _align_now(self, specs):
        self.align_calls += 1
        if self.now < self.answers_at:
            raise ConnectionError("Tier A /tokenize is unreachable")
        self.aligned = object()
        return self.aligned

    def _log_alignment(self, note="prefix aligned"):
        self.logged.append(note)

    async def _verify_engine_boot(self):
        self.verify_calls += 1
        if self.now >= self.answers_at:
            self.engine_verification = {"status": "verified", "warnings": []}


def _probes(brain, period_s=120.0):
    return BootProbes(brain, period_s=period_s, tick_s=1.0,
                      clock=lambda: brain.now)


@pytest.mark.asyncio
async def test_252_A_AN_ALIGNMENT_THAT_FAILED_AT_BOOT_LANDS_AFTER_THE_RETURN():
    """**THE 2026-10-22 INSTANCE, DRIVEN.** The engine answers at t=300 s;
    the probe must land after that and not before, with no restart."""
    brain = _Brain(answers_at=300.0)
    probes = _probes(brain)

    brain.now = 0.0
    await probes.tick()
    assert brain.aligned is None, "it cannot land while the engine refuses"
    assert ALIGNMENT in probes.outstanding()

    #: the period gates the ATTEMPT, so a tick inside it tries nothing
    tried = brain.align_calls
    brain.now = 30.0
    await probes.tick()
    assert brain.align_calls == tried, "the period did not gate the attempt"

    brain.now = 120.0
    await probes.tick()
    assert brain.aligned is None
    brain.now = 360.0
    await probes.tick()

    assert brain.aligned is not None, "it never landed after the engine returned"
    assert ALIGNMENT not in probes.outstanding()
    assert "prefix REaligned" in brain.logged


@pytest.mark.asyncio
async def test_252_B_THE_ROW_CARRIES_THE_DELAY():
    """A census must be able to read both the deferral and the recovery, and
    the recovery must carry how long it took. `_align`'s only trace was a
    `log.warning`, which is why the 5 h 33 m window had to be established
    from the ABSENCE of a line."""
    brain = _Brain(answers_at=300.0)
    probes = _probes(brain)

    brain.now = 0.0
    await probes.tick()
    brain.now = 360.0
    await probes.tick()

    rows = [r["json"] for r in brain.store.rows if r["json"]["probe"] == ALIGNMENT]
    assert [r["landed"] for r in rows] == [False, True], rows
    landed = rows[-1]
    assert landed["delay_s"] == pytest.approx(360.0)
    assert landed["deferred_at"] == pytest.approx(0.0)
    assert landed["attempts"] >= 2


@pytest.mark.asyncio
async def test_252_C_ENGINE_VERIFICATION_RETRIES_TOO():
    """The second subject. The brief names three probes and the
    `models.lock` comparison is inside `compare_boot`, so re-running the
    verification re-runs it: three probes, two retry subjects."""
    brain = _Brain(answers_at=200.0)
    probes = _probes(brain)

    brain.now = 0.0
    await probes.tick()
    assert brain.engine_verification["status"] == "unavailable"
    assert ENGINE_BOOT in probes.outstanding()

    brain.now = 240.0
    await probes.tick()
    assert brain.engine_verification["status"] == "verified"
    assert ENGINE_BOOT not in probes.outstanding()


@pytest.mark.asyncio
async def test_252_D_A_PROBE_THAT_LANDED_ELSEWHERE_DROPS_OFF_UNTOLD():
    """**NO CACHED FAILURE STATE**, which is the whole difference from a
    retry counter. `_on_tools_changed`'s realign and the nightly rebuild
    both align without going through this loop; `outstanding()` is computed
    from the brain's own attributes every tick, so such a probe simply stops
    being outstanding and nobody has to notify anything.
    """
    brain = _Brain(answers_at=1e9)
    probes = _probes(brain)
    brain.now = 0.0
    await probes.tick()
    assert ALIGNMENT in probes.outstanding()

    #: somebody else aligned it
    brain.aligned = object()
    assert ALIGNMENT not in probes.outstanding()


@pytest.mark.asyncio
async def test_252_E_A_QUIET_TICK_TOUCHES_NOTHING():
    """With nothing outstanding the tick must not call the probes at all:
    this loop runs for the life of the process and the healthy case is the
    one it spends almost all its time in."""
    brain = _Brain(answers_at=0.0)
    brain.aligned = object()
    brain.engine_verification = {"status": "verified", "warnings": []}
    probes = _probes(brain)

    brain.now = 500.0
    out = await probes.tick()

    assert out["outstanding"] == []
    assert brain.align_calls == 0 and brain.verify_calls == 0
    assert brain.store.rows == []


@pytest.mark.asyncio
async def test_252_F_RECOVERED_IS_ABSENT_FOR_A_PROBE_THAT_NEVER_DEFERRED():
    """`/health.boot_probes.recovered` carries a probe only if it had to
    recover. Absent, not 0 — "landed at boot" and "recovered after 300 s"
    are different facts and a zero would read as the second."""
    brain = _Brain(answers_at=0.0)
    brain.aligned = object()
    brain.engine_verification = {"status": "verified", "warnings": []}
    probes = _probes(brain)
    brain.now = 10.0
    await probes.tick()

    snap = probes.snapshot()
    assert snap["recovered"] == {}
    assert snap["deferred_at"] == {}
    assert snap["outstanding"] == []


@pytest.mark.asyncio
async def test_252_G_REVERSE_APPLY_THE_PRE_FIX_PATH_HOLDS_None_FOR_EVER():
    """**THE PRE-FIX BEHAVIOUR, DRIVEN ON THE SAME FIXTURE.**

    Pre-fix there is no loop to run, so this cannot be a worktree run of
    these arms — it reproduces the pre-fix SHAPE instead: `Brain.start`
    calls `_align` once, the failure path swallows and returns, and nothing
    else ever attempts. The fixture's engine returns at t=300 s exactly as
    in arm A, and the assertion is that the engine's return changes nothing.

    That is the 5 h 33 m of 2026-10-22 in miniature, and the reason the
    window could only be established from the absence of a log line: one
    attempt, one warning, no row, no second chance.
    """
    brain = _Brain(answers_at=300.0)

    #: the pre-fix `_align`: one attempt at boot, exception swallowed
    brain.now = 0.0
    try:
        brain._align_now(brain.warm_tool_specs())
    except ConnectionError:
        pass
    assert brain.aligned is None

    #: the engine comes back, and nothing in the pre-fix code notices
    for t in (300.0, 600.0, 3600.0, 5 * 3600.0 + 33 * 60.0):
        brain.now = t
        assert brain.aligned is None, (
            f"pre-fix, nothing re-attempts; still None at t={t}")
    assert brain.align_calls == 1, "pre-fix made exactly one attempt"
    assert brain.store.rows == [], "pre-fix wrote no row a census could read"

    #: and the fixed loop on the SAME brain lands it on the first tick past
    #: the return, which is the whole difference
    probes = _probes(brain)
    brain.now = 5 * 3600.0 + 34 * 60.0
    await probes.tick()
    assert brain.aligned is not None


# =============== TASK 288: a probe whose input cannot succeed stops asking
#
# 252's loop cannot LATCH, and that is a different property from being able to
# GIVE UP. The 2026-10-24 instance is the second half: `engine_boot` stayed
# outstanding for five days -- 3,069 `engine_boot_verified` rows from
# 2026-10-24T18:30:12Z to 2026-10-29T01:19:59Z, every one `unavailable`, every
# one with `errors: 0`, while the engine served -- because its input could not
# succeed under the conditions it ran in. `attempts` rose and nothing else
# moved, which is a counter that cannot fail.


class _StuckBrain(_Brain):
    """A brain whose engine_boot verification can never succeed.

    It is the 2026-10-24 shape and not a dead engine: `_verify_engine_boot`
    RETURNS, raises nothing, and leaves the status `unavailable` with the
    reader's own reason code on it. That is why `errors` stayed 0.
    """

    def __init__(self, *, reason_code: str = "boot_not_in_readable_log"):
        super().__init__(answers_at=1e9)
        self.aligned = object()          # only engine_boot is outstanding
        self.engine_verification = {"status": "unavailable", "warnings": [],
                                    "reason_code": reason_code}

    async def _verify_engine_boot(self):
        self.verify_calls += 1           # returns, never raises, never lands


@pytest.mark.asyncio
async def test_288_A_THE_PRE_FIX_LOOP_IS_A_COUNTER_THAT_CANNOT_FAIL():
    """**THE DEFECT, DRIVEN ON THE PRE-FIX BOUND.**

    `max_attempts` is a constructor argument, so the pre-fix behaviour is this
    class with the bound out of reach -- the same code path, with the one
    number 288 adds set beyond the run. Five days on the 120 s cadence is
    3,600 attempts; this drives 200 ticks of it and asserts the shape the live
    brain published: `attempts` rising alone, `errors` 0, `recovered` empty,
    `outstanding` unchanged, and not one row after the first deferral.
    """
    brain = _StuckBrain()
    probes = BootProbes(brain, period_s=120.0, tick_s=1.0,
                        max_attempts=10 ** 9, clock=lambda: brain.now)

    for i in range(200):
        brain.now = float(i) * 120.0
        await probes.tick()

    snap = probes.snapshot()
    assert snap["attempts"][ENGINE_BOOT] == 200
    assert snap["errors"] == 0, "nothing threw; that is the whole point"
    assert snap["recovered"] == {}
    assert snap["outstanding"] == [ENGINE_BOOT]
    assert snap["gave_up"] == {}, "pre-fix there is no third number"
    rows = [r["json"] for r in brain.store.rows]
    assert [r["landed"] for r in rows] == [False], (
        "pre-fix, 200 attempts wrote exactly one row -- the deferral")


@pytest.mark.asyncio
async def test_288_B_THE_BOUND_ENDS_IT_WITH_A_ROW_THAT_SAYS_WHY():
    """The same brain under the real bound: it stops, and the row carries the
    reader's reason code and the bound it hit.

    THE BOUND'S VALUE IS ARGUED, NOT CHOSEN: 30 attempts on the 120 s cadence
    is 3,600 s, 4.1 times the engine's own 877.2 s readiness barrier (results
    265, 42 served cold loads, worst 584.5 s). A probe still outstanding an
    hour after a boot is not waiting for the engine.
    """
    brain = _StuckBrain()
    probes = BootProbes(brain, period_s=120.0, tick_s=1.0,
                        max_attempts=30, clock=lambda: brain.now)

    for i in range(40):
        brain.now = float(i) * 120.0
        await probes.tick()

    snap = probes.snapshot()
    assert snap["attempts"][ENGINE_BOOT] == 30, "it kept asking past the bound"
    assert snap["gave_up"] == {ENGINE_BOOT: "boot_not_in_readable_log"}
    assert snap["max_attempts"] == 30
    assert snap["errors"] == 0
    #: and `outstanding` still says the true thing: it has not landed
    assert snap["outstanding"] == [ENGINE_BOOT]
    assert brain.verify_calls == 30

    rows = [r["json"] for r in brain.store.rows]
    assert len(rows) == 2, rows
    gave_up = rows[-1]
    assert gave_up["gave_up"] is True and gave_up["landed"] is False
    assert gave_up["reason"] == "boot_not_in_readable_log"
    assert gave_up["attempts"] == 30 and gave_up["max_attempts"] == 30


@pytest.mark.asyncio
async def test_288_C_A_PROBE_THAT_RAISES_EVERY_TIME_IS_BOUNDED_TOO():
    """A bound that holds only for the quiet failure has a hole in exactly the
    shape of the loud one. The alignment probe raises while Tier A refuses, so
    pre-288 that path `continue`d past everything and re-attempted for ever --
    visible in `errors`, unbounded all the same."""
    brain = _Brain(answers_at=1e9)
    brain.engine_verification = {"status": "verified", "warnings": []}
    probes = BootProbes(brain, period_s=120.0, tick_s=1.0, max_attempts=5,
                        clock=lambda: brain.now)

    for i in range(12):
        brain.now = float(i) * 120.0
        await probes.tick()

    snap = probes.snapshot()
    assert snap["attempts"][ALIGNMENT] == 5
    assert snap["errors"] == 5, "every attempt raised and every one was counted"
    assert snap["gave_up"] == {ALIGNMENT: "did_not_land"}
    assert brain.align_calls == 5


@pytest.mark.asyncio
async def test_288_D_A_GIVE_UP_IS_DROPPED_THE_MOMENT_THE_PROBE_LANDS_ELSEWHERE():
    """**NOT A FAILURE CACHE**, which is 252's whole argument and must survive
    288. `outstanding()` is computed from the brain every tick; somebody else
    aligning -- `_on_tools_changed`'s realign, the nightly rebuild -- clears
    the give-up with it, and a probe that goes outstanding again is attempted
    again."""
    brain = _Brain(answers_at=1e9)
    brain.engine_verification = {"status": "verified", "warnings": []}
    probes = BootProbes(brain, period_s=120.0, tick_s=1.0, max_attempts=2,
                        clock=lambda: brain.now)

    for i in range(6):
        brain.now = float(i) * 120.0
        await probes.tick()
    assert probes.snapshot()["gave_up"] == {ALIGNMENT: "did_not_land"}

    #: somebody else aligned it
    brain.aligned = object()
    brain.now = 10_000.0
    await probes.tick()
    assert probes.snapshot()["gave_up"] == {}
    assert probes.snapshot()["outstanding"] == []

    #: and it is attempted again if it comes back
    brain.aligned = None
    tried = brain.align_calls
    brain.now = 20_000.0
    await probes.tick()
    assert brain.align_calls == tried + 1, "the give-up outlived its subject"


@pytest.mark.asyncio
async def test_288_E_A_BOUND_PROBE_THAT_LANDS_INSIDE_IT_STILL_LANDS():
    """The bound must not cost the thing 252 bought. The engine answers at
    t=300 s, three attempts in, with the bound at 30."""
    brain = _Brain(answers_at=300.0)
    probes = BootProbes(brain, period_s=120.0, tick_s=1.0, max_attempts=30,
                        clock=lambda: brain.now)

    for t in (0.0, 120.0, 240.0, 360.0):
        brain.now = t
        await probes.tick()

    snap = probes.snapshot()
    assert snap["gave_up"] == {}
    assert snap["outstanding"] == []
    assert ALIGNMENT in snap["recovered"] and ENGINE_BOOT in snap["recovered"]
