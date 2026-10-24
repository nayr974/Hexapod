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
