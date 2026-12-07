"""BRIEF 862: the brain's start never waits on Tier A.

On 12-06 a brain restarted with the engine down sat `activating` for 40 min
(23:12:37Z-23:52:50Z) behind its unit's `wait-engine.sh tier-a` barrier: no
store socket, 5,639 failures in perception, and 842's spell never ran because
the process it lives in did not exist. The barrier is gone from the unit; this
module is what the brain does instead.

* AT BOOT, after the store socket and before the seal, ONE bounded read of
  Tier A's health route through the gateway (`ModelGateway.answers`). A
  refused or timed-out connect opens 842's spell then and there: the same
  `engine.down` row and mood cause, his first turn the same one spoken line,
  his later turns held. Nothing else at boot waits on the engine.
* THE STEPS THAT NEED THE MODEL -- the seal's `/tokenize` count and the
  startup warm (the prefill that pins the prefix in the engine's cache) -- are
  OWED, not tried: they run once, when the engine first answers.
* "ANSWERS" is the spell closing (`engine.up`), whoever's call closed it: a
  turn of his, a warm, or this module's own read every `BOOT_ENGINE_PROBE_S`
  while the spell holds. The owed work then runs exactly once per process;
  a later spell owes nothing (the brain is sealed and warm by then, and the
  periodic warm keeps it so).

A brain with no Tier A address (every offline test) reads nothing and owes
nothing: the boot it had before 862.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable, Mapping
from typing import Any

log = logging.getLogger("brain.boot_engine")

#: How often the watch reads Tier A's health while the boot's spell holds. A
#: loopback refusal costs milliseconds; a cold load is ~9 min (results 265),
#: so a few seconds of lag on the engine's return is the whole cost.
BOOT_ENGINE_PROBE_S = 5.0

#: The owed steps, in the order they run.
OWED_ALIGN = "align"
OWED_WARM = "warm"


class BootEngine:
    """Tier A at boot, and the boot work that waits for it to answer."""

    def __init__(self, *, tier: str = "a", probe_s: float = BOOT_ENGINE_PROBE_S,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.tier = tier
        self.probe_s = max(0.0, float(probe_s))
        self.clock = clock
        self.gateway: Any = None
        #: True / False after the boot read; None when nothing was read.
        self.answered: bool | None = None
        #: The spell the boot read opened (`ModelGateway.engine_down`), or None.
        self.spell: int | None = None
        self.owed: list[str] = []
        #: Times the owed work ran: 0 or 1, never more.
        self.ran = 0
        self.ran_after_s: float | None = None
        self.result: dict[str, Any] | None = None
        self.probes = 0
        self._read_at: float | None = None
        self._up: asyncio.Event | None = None

    # -- the boot read ------------------------------------------------------

    async def at_boot(self, gateway: Any, *, url: str | None) -> bool | None:
        """One read. True: the engine answered. False: it did not, and the
        spell is open if it was a refusal. None: no address, nothing read."""
        self.gateway = gateway
        if not url or gateway is None or not callable(getattr(gateway, "answers", None)):
            return None
        self._read_at = self.clock()
        self.probes += 1
        try:
            self.answered = bool(await gateway.answers(self.tier))
        except Exception:  # noqa: BLE001 - the boot never fails on the engine
            log.warning("boot engine: the Tier A read raised", exc_info=True)
            self.answered = False
        if not self.answered:
            self.spell = self._spell_now()
            log.warning("boot engine: Tier A did not answer at boot (spell %s); the "
                        "brain serves now and the seal and warm run when it answers",
                        self.spell)
        return self.answered

    @property
    def down_at_boot(self) -> bool:
        """The boot read opened (or found) a spell: the model steps are owed."""
        return self.spell is not None

    def owe(self, step: str) -> None:
        if step not in self.owed:
            self.owed.append(step)

    def _spell_now(self) -> int | None:
        reader = getattr(self.gateway, "engine_down", None)
        if not callable(reader):
            return None
        try:
            spell = reader(self.tier)
        except Exception:  # noqa: BLE001 - unreadable is not down
            return None
        return spell if isinstance(spell, int) and not isinstance(spell, bool) else None

    # -- the spell's close ----------------------------------------------------

    def spell_tap(self, inner: Callable[[Mapping[str, Any]], None] | None
                  ) -> Callable[[Mapping[str, Any]], None]:
        """The gateway's `spells` observer: `inner` (849's ledger writer) first,
        then this watch is woken by the tier's `engine.up`."""
        def tell(event: Mapping[str, Any]) -> None:
            try:
                if inner is not None:
                    inner(event)
            finally:
                if (event.get("event") == "engine.up"
                        and str(event.get("tier") or "") == self.tier
                        and self._up is not None):
                    self._up.set()
        return tell

    async def wait_and_run(self, work: Callable[[], Awaitable[dict[str, Any]]]) -> None:
        """Until the spell closes: wait for `engine.up`, reading the engine
        every `probe_s` meanwhile. Then the owed work, once."""
        if self._up is None:
            self._up = asyncio.Event()
        while self._spell_now() is not None:
            self._up.clear()
            if self._spell_now() is None:
                break
            try:
                await asyncio.wait_for(self._up.wait(), self.probe_s)
            except TimeoutError:
                self.probes += 1
                try:
                    await self.gateway.answers(self.tier)
                except Exception:  # noqa: BLE001 - the next read tries again
                    log.debug("boot engine: the read raised", exc_info=True)
        await self.run_owed(work)

    async def run_owed(self, work: Callable[[], Awaitable[dict[str, Any]]]) -> bool:
        """The owed work, at most once per process. False when already run or
        nothing is owed."""
        if self.ran or not self.owed:
            return False
        self.ran = 1
        if self._read_at is not None:
            self.ran_after_s = round(self.clock() - self._read_at, 3)
        log.info("boot engine: Tier A answered %.1f s after boot; running the owed %s",
                 self.ran_after_s or 0.0, ", ".join(self.owed))
        try:
            self.result = await work()
        except Exception as exc:  # noqa: BLE001 - owed work never kills the brain
            log.warning("boot engine: the owed work failed (%s: %s)",
                        type(exc).__name__, exc)
            self.result = {"error": type(exc).__name__}
        return True

    def snapshot(self) -> dict[str, Any]:
        """`/health.boot_engine`. `engine_down` is the spell holding NOW."""
        return {
            "answered_at_boot": self.answered,
            "spell_at_boot": self.spell,
            "engine_down": self._spell_now() if self.gateway is not None else None,
            "owed": list(self.owed),
            "ran": self.ran,
            "ran_after_s": self.ran_after_s,
            "probes": self.probes,
        }
