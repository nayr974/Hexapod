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

So this class holds no attempt counter and no backoff (835 adds one, for
a verdict that names a field no source has: `BOOT_PROBE_BACKOFF_CAP_S`). Each tick asks each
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

#: ===================== TASK 288: THE BOUND, AND WHY A BOUND AT ALL
#:
#: 252 argued that a probe which is simply asked again cannot latch, and that
#: is right about LATCHING and silent about GIVING UP. The 2026-10-24 instance
#: is the other half: `engine_boot` was outstanding for FIVE DAYS -- 3,069
#: `engine_boot_verified` rows from 2026-10-24T18:30:12Z to
#: 2026-10-29T01:19:59Z, every one `unavailable`, `errors: 0` throughout --
#: because its input could not succeed under the conditions it ran in
#: (`engine_boot`'s header: docker's time-filtered log read stopped at the
#: power cut). A probe that re-attempts for ever with no errors is a counter
#: that cannot fail; the planning session's rule is to split it into numbers
#: that discriminate, which is `outstanding` / `recovered` / `gave_up`.
#:
#: THE BOUND IS THE LONGEST DEFERRAL EITHER PROBE LEGITIMATELY WAITS OUT,
#: times four. Both probes wait on the engine, and the engine's own readiness
#: barrier is 877.2 s, measured over 42 served cold loads with a worst case of
#: 584.5 s (results 265; results 270's evicted load took 508.690 s). Thirty
#: attempts on the 120 s cadence is 3,600 s, 4.1 times that bound, so a cold
#: load -- even one four times slower than any measured here -- lands well
#: inside it. A probe still outstanding an hour after a boot is not waiting
#: for the engine.
BOOT_PROBE_MAX_ATTEMPTS = 30

#: ===================== BRIEF 835: A FIELD NO SOURCE HAS BACKS OFF
#:
#: When the engine's verdict names a field no source could give (`missing`,
#: set by `engine_boot.read_boot`), asking again on the same 120 s cadence is
#: asking a torn log the same question. The wait before the next attempt
#: doubles with each consecutive attempt that ends with a field still missing
#: -- 120, 240, 480 ... s -- up to this cap; an attempt that ends without one
#: resets it. A verdict with no `missing` (an engine still to be inspected,
#: or one written before 835) keeps the plain period, which is 252's cadence
#: and the cold load's.
BOOT_PROBE_BACKOFF_CAP_S = 3600.0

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
                 max_attempts: int = BOOT_PROBE_MAX_ATTEMPTS,
                 clock: Any = None) -> None:
        self.brain = brain
        self.period_s = max(0.0, float(period_s))
        self.tick_s = max(0.1, float(tick_s))
        self.max_attempts = max(1, int(max_attempts))
        self.clock = clock or time.time
        self._task: asyncio.Task[None] | None = None
        self._last_try: dict[str, float] = {}
        #: When each probe was first seen outstanding, so the row that
        #: records the recovery can carry the DELAY rather than only the
        #: instant. Absent until a probe is seen outstanding -- a delay
        #: nobody measured is not zero.
        self._deferred_at: dict[str, float] = {}
        self.recovered: dict[str, float] = {}
        #: 288. Probe -> the reason it stopped being ATTEMPTED, in the
        #: reader's own closed vocabulary (`engine_boot.UNAVAILABLE_*`), never
        #: docker's output. It is NOT a failure cache: `outstanding()` still
        #: computes "has not landed" from the brain's attributes every tick,
        #: and an entry here is dropped the moment the probe stops being
        #: outstanding -- so a probe that lands by another route clears its own
        #: give-up without anyone telling it, exactly as 252 required.
        self.gave_up: dict[str, str] = {}
        self.attempts: dict[str, int] = {}
        self.errors = 0
        #: 365. Probe -> the engine key `(Id, StartedAt)` a SETTLED give-up
        #: was reached on. While it stands, one `docker inspect` per period
        #: (no log read, no WARNING) asks whether the engine has restarted;
        #: a different key re-arms the probe, so a fresh boot that later
        #: appears in the log still lands.
        self._settled_on: dict[str, tuple[Any, Any]] = {}
        #: 835. Probe -> consecutive attempts that ended with a field missing.
        self._missing_streak: dict[str, int] = {}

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

    # -- 365: settled, in flight, re-armed --------------------------------

    def _verdict(self) -> dict[str, Any]:
        return getattr(self.brain, "engine_verification", None) or {}

    def _settled(self, probe: str) -> bool:
        """365. The reader said no later read of THIS engine can succeed: the
        boot window closed before the read, the log does not hold the boot
        and no kept record matches the running key. 30 attempts every 120 s
        cannot change that, so the probe stops at once."""
        if probe != ENGINE_BOOT:
            return False
        v = self._verdict()
        return v.get("status") == "unavailable" and v.get("retryable") is False

    def _wait_s(self, probe: str) -> float:
        """835. The period before the next attempt: doubled per attempt that
        ended with a field missing, capped; otherwise the plain period."""
        n = self._missing_streak.get(probe, 0)
        if n <= 0:
            return self.period_s
        return min(self.period_s * (2 ** n), max(self.period_s, BOOT_PROBE_BACKOFF_CAP_S))

    def _count_missing(self, probe: str) -> None:
        v = self._verdict() if probe == ENGINE_BOOT else {}
        if v.get("status") == "unavailable" and v.get("missing"):
            self._missing_streak[probe] = self._missing_streak.get(probe, 0) + 1
        else:
            self._missing_streak.pop(probe, None)

    def _in_flight(self, probe: str) -> bool:
        """365. The startup verification is still running: a second read
        beside it is a duplicate attempt and, pre-365, a second WARNING."""
        if probe != ENGINE_BOOT:
            return False
        task = getattr(self.brain, "_engine_verify_task", None)
        return task is not None and not task.done()

    def _settle(self, probe: str, at: float) -> None:
        reason = self._give_up_reason(probe)
        v = self._verdict()
        self.gave_up[probe] = reason
        self._settled_on[probe] = (v.get("container_id"), v.get("started_at"))
        self._last_try[probe] = at
        log.info("boot probes: %s settled after %d attempt(s) (%s); it is "
                 "re-attempted only when the engine restarts", probe,
                 self.attempts.get(probe, 0), reason)
        self._row(probe, landed=False, at=at, gave_up=reason)

    async def _restarted(self, probe: str, at: float) -> bool:
        last = self._last_try.get(probe)
        if last is not None and at - last < self.period_s:
            return False
        self._last_try[probe] = at
        reader = getattr(self.brain, "_engine_boot_key", None)
        if reader is None:
            return False
        try:
            key = await reader()
        except Exception:  # noqa: BLE001 - an unreadable key is not a restart
            self.errors += 1
            return False
        if key is None or tuple(key) == self._settled_on.get(probe):
            return False
        log.info("boot probes: the engine restarted; %s is re-attempted", probe)
        del self.gave_up[probe]
        del self._settled_on[probe]
        self.attempts[probe] = 0
        self._last_try.pop(probe, None)
        self._missing_streak.pop(probe, None)
        return True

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

    def _row(self, probe: str, *, landed: bool, at: float,
             gave_up: str | None = None) -> None:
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
        if gave_up is not None:
            #: 288. THE THIRD TRANSITION. A deferral and a recovery were the
            #: only two rows a census could find, so "it never landed" was
            #: readable only as the ABSENCE of the second -- which is the
            #: absence 252 was written to abolish. This one says it in a row,
            #: with the bound it hit and the reader's word for why.
            payload["gave_up"] = True
            payload["reason"] = gave_up
            payload["max_attempts"] = self.max_attempts
            #: 365: stopped because the reader said no read can succeed,
            #: not because the bound was spent.
            payload["settled"] = probe in self._settled_on
        try:
            self.brain.store.append(
                "ledger", {"source": BOOT_PROBE_SOURCE, "json": payload},
                writer=BOOT_PROBE_WRITER,
            )
        except Exception:  # noqa: BLE001 - a probe row never costs a boot
            self.errors += 1
            log.warning("boot probes: the %s row could not be written", probe,
                        exc_info=True)

    def _give_up_reason(self, probe: str) -> str:
        """288. WHY it stopped, from the reader that knows.

        For `engine_boot` that is `read_boot`'s own `reason_code`: a closed
        vocabulary of five words (`engine_not_running`,
        `boot_not_in_readable_log`, ...) which it sets beside the exception
        type, so the row says which of the five without carrying one byte of
        docker's output. `status` is the fallback for a verdict written before
        288 landed; `alignment` has no such reader and says only that it did
        not land, which is all this class knows about it.
        """
        if probe == ENGINE_BOOT:
            verdict = getattr(self.brain, "engine_verification", None) or {}
            return str(verdict.get("reason_code")
                       or verdict.get("status") or "unknown")
        return "did_not_land"

    async def tick(self, now: float | None = None) -> dict[str, Any]:
        at = float(self.clock() if now is None else now)
        pending = self.outstanding()
        #: 288. A probe that stopped being outstanding takes its give-up with
        #: it. `outstanding()` is computed fresh, so this is the same
        #: no-cached-failure contract arm D drives: whoever landed it, the
        #: give-up is gone and the loop would attempt again if it came back.
        for landed_elsewhere in [p for p in self.gave_up if p not in pending]:
            del self.gave_up[landed_elsewhere]
            self._settled_on.pop(landed_elsewhere, None)
        for probe in pending:
            if self._in_flight(probe):
                continue
            if probe in self.gave_up:
                if probe not in self._settled_on or not await self._restarted(probe, at):
                    continue
            elif self._settled(probe):
                #: 365: settled at first sight -- no deferral WARNING, no
                #: attempt; the verification's own WARNING is the one line.
                self._deferred_at.setdefault(probe, at)
                self._settle(probe, at)
                continue
            if probe not in self._deferred_at:
                self._deferred_at[probe] = at
                log.warning(
                    "boot probes: %s did not land at boot; re-attempting "
                    "every %.0f s until it does", probe, self.period_s)
                self._row(probe, landed=False, at=at)
            last = self._last_try.get(probe)
            if last is not None and at - last < self._wait_s(probe):
                continue
            self._last_try[probe] = at
            self.attempts[probe] = self.attempts.get(probe, 0) + 1
            try:
                landed = await self._attempt(probe)
            except Exception as exc:  # noqa: BLE001 - the tier is allowed to be down
                self.errors += 1
                landed = False
                #: 288. THE BOUND APPLIES TO A RAISING PROBE TOO, so this path
                #: falls through to the give-up check instead of `continue`.
                #: It used to continue, which is a second way to re-attempt
                #: for ever -- visible in `errors` rather than silent, but
                #: unbounded all the same, and a bound that holds only for the
                #: quiet failure is a bound with a hole in exactly the shape
                #: of the loud one.
                log.info("boot probes: %s still unreachable (%s)", probe, exc)
            self._count_missing(probe)
            if landed:
                self.recovered[probe] = at
                first = self._deferred_at.get(probe)
                log.info(
                    "boot probes: %s landed after %.1f s and %d attempt(s)",
                    probe, at - first if first is not None else -1.0,
                    self.attempts.get(probe, 0))
                self._row(probe, landed=True, at=at)
                continue
            if self._settled(probe):
                self._settle(probe, at)
                continue
            if self.attempts.get(probe, 0) >= self.max_attempts:
                reason = self._give_up_reason(probe)
                self.gave_up[probe] = reason
                log.warning(
                    "boot probes: %s did not land in %d attempts over %.0f s "
                    "(%s); it will not be attempted again on this process",
                    probe, self.attempts.get(probe, 0),
                    at - self._deferred_at.get(probe, at), reason)
                self._row(probe, landed=False, at=at, gave_up=reason)
        return {"outstanding": list(self.outstanding()),
                "attempts": dict(self.attempts),
                "gave_up": dict(self.gave_up)}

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
        the second.

        **288: THREE NUMBERS THAT DISCRIMINATE, and each one's subject.**
        `outstanding` is "has not landed", computed from the brain this
        instant and never from anything remembered. `recovered` is "did not
        land at boot and did later", with when. `gave_up` is "is no longer
        being attempted", with the reader's word for why. `errors` counts
        EXCEPTIONS only, as it always has -- which is precisely why the five
        days of 2026-10-24 read `errors: 0`: nothing threw, the input simply
        could not succeed. Before this, `attempts` rising with all three of
        the others empty was the only sign, and it is not one a census can
        act on.
        """
        return {
            "period_s": self.period_s,
            "max_attempts": self.max_attempts,
            "outstanding": list(self.outstanding()),
            "attempts": dict(self.attempts),
            "recovered": dict(self.recovered),
            "gave_up": dict(self.gave_up),
            "deferred_at": dict(self._deferred_at),
            #: 835: the wait before each backing-off probe's next attempt.
            "backoff_s": {p: self._wait_s(p) for p in self._missing_streak},
            "errors": self.errors,
        }
