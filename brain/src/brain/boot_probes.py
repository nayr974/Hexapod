"""252: the boot probes a dead engine defeats, re-attempted until they land.

**THE FAULT.** After the 2026-10-22 08:15Z power cycle the brain started at
08:21:03Z with Tier A refusing connections. `Brain._align` is called once,
from `Brain.start`, and its failure path logs a warning and returns with
`self.aligned` still `None`. The engine came back at about 08:27Z and
nothing re-attempted: the brain served an unaligned prefix for **5 h 33 m**,
until the 13:54:03Z restart. Results 243 carries the queries; results 252
carries the source read.

**WHY A PERIOD-GATED TICK AND NOT A RETRY COUNT.** The warm loop is the
pattern that works, and the mechanism is worth naming because the fix must
copy the mechanism rather than the word: `PeriodicWarm` does not wrap a
failure in a retry. It is asked on every tick whether it should run and runs
when its period has elapsed, **regardless of what happened last time**. It
has no failure state to clear because it remembers no failure. A retry COUNT
bolted onto `_align` would heal the 2026-10-22 instance and reintroduce the
family at whatever bound it chose; a probe that is simply asked again cannot
latch at all.

So this class holds no attempt counter and no backoff. Each tick asks each
probe one question — *are you still outstanding?* — and tries the ones that
are. When none is outstanding the tick is a few attribute reads.

**WHAT IT DOES NOT DO.** It does not stop a probe from failing at boot, and
it does not make the first attempt succeed. It makes the failure RECOVERABLE
and READABLE: a deferral writes a row a census can find, and the eventual
success writes one carrying the delay, so "the engine was down at boot" and
"the brain never aligned" stop being the same silence.
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

log = logging.getLogger("brain.boot_probes")

#: The cadence. `PeriodicWarm`'s own period, deliberately: these probes are
#: waiting on exactly the thing it waits on -- Tier A answering -- and a
#: second number to tune would be a second number to get wrong. The warm
#: loop healed unaided on this cadence through the same outage.
BOOT_PROBE_PERIOD_S = 120.0

#: The sleep between ticks. The period above is what gates an ATTEMPT; this
#: is how often the gate is consulted, so a probe that becomes outstanding
#: between ticks is picked up within one of these rather than one period.
BOOT_PROBE_TICK_S = 10.0

#: One row per probe transition, both directions, on the start row's source
#: so a reader already looking at the boot finds them together.
BOOT_PROBE_EVENT = "boot_probe"
BOOT_PROBE_SOURCE = "gateway"
BOOT_PROBE_WRITER = "brain.boot_probes"

#: The two subjects. The brief names three probes -- the alignment, the
#: `deploy/models.lock` comparison and engine boot verification -- and the
#: last two are ONE retry subject: `_verify_engine_boot` computes the lock
#: comparison inside `compare_boot` and `_record_engine_boot` writes both on
#: the same row, so re-running the verification re-runs the comparison. Said
#: here because "three probes, two subjects" is the kind of arithmetic a
#: later reader checks.
ALIGNMENT = "alignment"
ENGINE_BOOT = "engine_boot"
PROBES: tuple[str, ...] = (ALIGNMENT, ENGINE_BOOT)


class BootProbes:
    """Re-attempt each outstanding boot probe on the warm loop's cadence."""

    def __init__(self, brain: Any, *, period_s: float = BOOT_PROBE_PERIOD_S,
                 tick_s: float = BOOT_PROBE_TICK_S,
                 clock: Any = None) -> None:
        self.brain = brain
        self.period_s = max(0.0, float(period_s))
        self.tick_s = max(0.1, float(tick_s))
        self.clock = clock or time.time
        self._task: asyncio.Task[None] | None = None
        self._last_try: dict[str, float] = {}
        #: When each probe was first seen outstanding, so the row that
        #: records the recovery can carry the DELAY rather than only the
        #: instant. Absent until a probe is seen outstanding -- a delay
        #: nobody measured is not zero.
        self._deferred_at: dict[str, float] = {}
        self.recovered: dict[str, float] = {}
        self.attempts: dict[str, int] = {}
        self.errors = 0

    # -- what is outstanding ----------------------------------------------

    def outstanding(self) -> tuple[str, ...]:
        """The probes that have not landed, asked fresh every tick.

        **NO CACHED FAILURE STATE.** Each answer is computed from the
        brain's own current attributes, so a probe that succeeded by some
        other route -- `_on_tools_changed`'s realign, the nightly rebuild --
        drops off this list without anyone telling it.
        """
        out: list[str] = []
        brain = self.brain
        if getattr(getattr(brain, "config", None), "align", False) \
                and getattr(brain, "aligned", None) is None:
            out.append(ALIGNMENT)
        verdict = getattr(brain, "engine_verification", None) or {}
        if verdict.get("status") in ("unavailable", "pending"):
            out.append(ENGINE_BOOT)
        return tuple(out)

    # -- the attempt -------------------------------------------------------

    async def _attempt(self, probe: str) -> bool:
        if probe == ALIGNMENT:
            specs = self.brain.warm_tool_specs()
            await asyncio.to_thread(self.brain._align_now, specs)
            if self.brain.aligned is None:
                return False
            self.brain._log_alignment("prefix REaligned")
            return True
        if probe == ENGINE_BOOT:
            await self.brain._verify_engine_boot()
            verdict = getattr(self.brain, "engine_verification", None) or {}
            return verdict.get("status") not in ("unavailable", "pending")
        return False

    def _row(self, probe: str, *, landed: bool, at: float) -> None:
        """One row per transition. **A DEFERRAL IS A ROW, which is the half
        `_align` never had**: its only trace was a `log.warning`, so the
        5 h 33 m window had to be established from the ABSENCE of a
        `prefix aligned` line. A census cannot read an absence."""
        payload: dict[str, Any] = {
            "event": BOOT_PROBE_EVENT,
            "probe": probe,
            "landed": landed,
        }
        first = self._deferred_at.get(probe)
        if landed and first is not None:
            payload["delay_s"] = round(at - first, 3)
            payload["deferred_at"] = first
        payload["attempts"] = self.attempts.get(probe, 0)
        try:
            self.brain.store.append(
                "ledger", {"source": BOOT_PROBE_SOURCE, "json": payload},
                writer=BOOT_PROBE_WRITER,
            )
        except Exception:  # noqa: BLE001 - a probe row never costs a boot
            self.errors += 1
            log.warning("boot probes: the %s row could not be written", probe,
                        exc_info=True)

    async def tick(self, now: float | None = None) -> dict[str, Any]:
        at = float(self.clock() if now is None else now)
        pending = self.outstanding()
        for probe in pending:
            if probe not in self._deferred_at:
                self._deferred_at[probe] = at
                log.warning(
                    "boot probes: %s did not land at boot; re-attempting "
                    "every %.0f s until it does", probe, self.period_s)
                self._row(probe, landed=False, at=at)
            last = self._last_try.get(probe)
            if last is not None and at - last < self.period_s:
                continue
            self._last_try[probe] = at
            self.attempts[probe] = self.attempts.get(probe, 0) + 1
            try:
                landed = await self._attempt(probe)
            except Exception as exc:  # noqa: BLE001 - the tier is allowed to be down
                self.errors += 1
                log.info("boot probes: %s still unreachable (%s)", probe, exc)
                continue
            if landed:
                self.recovered[probe] = at
                first = self._deferred_at.get(probe)
                log.info(
                    "boot probes: %s landed after %.1f s and %d attempt(s)",
                    probe, at - first if first is not None else -1.0,
                    self.attempts.get(probe, 0))
                self._row(probe, landed=True, at=at)
        return {"outstanding": list(self.outstanding()),
                "attempts": dict(self.attempts)}

    # -- the loop ----------------------------------------------------------

    async def run(self) -> None:
        """Tick for ever. Cancellation is the only way out."""
        while True:
            try:
                await self.tick()
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001 - `tick` already swallows
                self.errors += 1
                log.exception("boot probes: the tick raised; the loop continues")
            await asyncio.sleep(self.tick_s)

    def start(self) -> asyncio.Task[None] | None:
        if self.period_s <= 0:
            return None
        if self._task is None or self._task.done():
            self._task = asyncio.get_running_loop().create_task(
                self.run(), name="boot-probes")
            log.info("boot probes: re-attempting every %.0f s (tick %.0f s)",
                     self.period_s, self.tick_s)
        return self._task

    async def stop(self) -> None:
        task, self._task = self._task, None
        if task is None or task.done():
            return
        task.cancel()
        try:
            await task
        except (asyncio.CancelledError, Exception):  # noqa: BLE001
            pass

    def snapshot(self) -> dict[str, Any]:
        """`/health.boot_probes`. **`recovered` is ABSENT for a probe that
        never had to recover**, not 0 and not null: "landed at boot" and
        "recovered after 300 s" are different facts and a zero would read as
        the second."""
        return {
            "period_s": self.period_s,
            "outstanding": list(self.outstanding()),
            "attempts": dict(self.attempts),
            "recovered": dict(self.recovered),
            "deferred_at": dict(self._deferred_at),
            "errors": self.errors,
        }
