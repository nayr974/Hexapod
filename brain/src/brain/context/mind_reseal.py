"""Brief 404 (2): the `## On my mind` section, re-sealed off-turn.

The section lives in the daily prelude, inside the sealed prefix, so it is
rebuilt for free at boot and at the 04:00 boundary. Between them the mind
writes new preoccupations, curiosities and intentions, and this module is what
carries them into the prefix: at most once per `ON_MY_MIND_RESEAL_MIN_S`,
never inside a turn and never within `QUIET_AFTER_TURN_S` of the session's
last turn, and with NO session boundary and NO history cut.

Why that is possible without a boundary
---------------------------------------

The aligner's rule is that a region sealed onto a base that moved must be
re-sealed onto the new one (`SessionHistory.invalidate_seal`, task 70 Part
A.3). The runtime tools realign already does exactly that mid-session
(`Brain._reseal_regions`): the session id, its `turns` and its entries are
untouched and only the region's padding is measured again. So the mid-day
refresh is kept, and it is the same three steps -- align, re-seal every region,
warm -- under the same lock (`Brain._prefix_lock`).

What it costs, and why it is off-turn
-------------------------------------

A prelude change invalidates every cache block from the prelude onward: the
prelude's own block, every history region above it and -- under Gemma 4, whose
template renders the tools AFTER the system text -- the 23-tool block, about
4.2k tokens (turn-latency invariant 3's family). The warm that follows pays
that prefill so his next turn does not. That is why the cadence is bounded and
why every guard here is about WHEN, never whether.

The signal
----------

`signal` is a store view hook on the `state` table (`Store.register_view_hook`,
contract rule 4). It runs on the writer's thread, so it does one string test
and sets a flag -- invariant 22's lesson, a hook's cost is paid by whoever
wrote. The decision is the poll's: render the section as it would be now, and
re-seal only when it differs from the one in the seal.

BRIEF 412: "differs" is the SECTION's text, rendered with the seal's own
wording per ledger key and in the ledgers' stable order, so a strength that
decays inside its bucket, a musing minted below the ones carried, or a concern
re-worded by its faculty is not a change. Each re-seal that runs logs the
section's unified diff on one INFO line ("on my mind: re-seal diff") and
keeps it as `last_diff` here.
"""

from __future__ import annotations

import asyncio
import contextlib
import datetime as _dt
import logging
import time
from collections.abc import Callable
from typing import Any

from .blocks import (
    CURIOSITY_KEY_PREFIX,
    INTENTIONS_STATE_KEY,
    PREOCCUPATION_STATE_KEY,
)

log = logging.getLogger(__name__)

#: Brief 404 said "at most once per two hours"; BRIEF 406 (3), on his question
#: "why at most every two hours?", makes it 15 minutes. The two hours was a
#: guess, not a measurement, and the inner life's passes run minutes apart.
#: The cost is bounded by 404's guards (never inside a turn, never within
#: `QUIET_AFTER_TURN_S` of his last turn, only when the text differs), so this
#: floor only stops a chattering ledger from re-sealing on every pass.
ON_MY_MIND_RESEAL_MIN_S = 900.0
#: Brief 404: "never ... within 60 s after his last turn".
QUIET_AFTER_TURN_S = 60.0
#: How often the poll looks at the flag. A tick with the flag down is a few
#: attribute reads; a tick with it up renders the section once (one read of
#: the `curiosity.*` rows, about 500 live).
POLL_S = 120.0

#: The writes that can put something new in the section. The goal is in the
#: section too and is carried by any re-seal these cause, but a goal's
#: progress alone does not ask for one: the Self block carries a goal that
#: moved since the seal (`self_block._goal`, one owner).
SIGNAL_KEYS = (PREOCCUPATION_STATE_KEY, INTENTIONS_STATE_KEY)
#: **BRIEF 502 (3): AND A LINE SAID.** The section now holds out an item the
#: robot has lately spoken on (`blocks.ON_MY_MIND_HELD_AT`), so a `turns` row
#: can change its MEMBERSHIP. A turn only raises the flag: the poll renders
#: the section and re-seals only when its text differs, under every guard
#: above (never within `QUIET_AFTER_TURN_S` of his last turn, at most once per
#: `ON_MY_MIND_RESEAL_MIN_S`), so an unchanged membership costs no re-seal.
SIGNAL_TABLES = ("turns",)
#: The tables the view hook is scoped to (`Brain._arm_mind_reseal`).
MIND_RESEAL_TABLES = ("state", *SIGNAL_TABLES)

HELD_NO_WRITE = "no_write"
HELD_NOT_READY = "not_ready"
HELD_INTERVAL = "interval"
HELD_REALIGN = "realign_owed"
HELD_VOICE = "voice_admission"
HELD_RUN = "run_in_flight"
HELD_SPEAKING = "speaking"
HELD_AFTER_TURN = "after_turn"
HELD_UNALIGNED = "unaligned"


def is_signal(table: str, key: Any) -> bool:
    """Is this write one that can change `## On my mind`?"""
    if table in SIGNAL_TABLES:
        return True
    if table != "state" or not isinstance(key, str):
        return False
    return key in SIGNAL_KEYS or key.startswith(CURIOSITY_KEY_PREFIX)


class MindReseal:
    """The flag, the guards, the poll and the counters. The re-seal itself is
    `Brain.reseal_prelude`, which runs under the prefix lock."""

    def __init__(self, brain: Any, *, min_s: float = ON_MY_MIND_RESEAL_MIN_S,
                 poll_s: float = POLL_S, quiet_after_turn_s: float = QUIET_AFTER_TURN_S,
                 clock: Callable[[], float] = time.monotonic,
                 wall: Callable[[], float] = time.time) -> None:
        self.brain = brain
        self.min_s = max(0.0, float(min_s))
        self.poll_s = max(0.05, float(poll_s))
        self.quiet_after_turn_s = max(0.0, float(quiet_after_turn_s))
        self.clock = clock
        self.wall = wall
        self.dirty = False
        #: Monotonic stamp of the last time the section was BUILT into the
        #: seal: boot, the 04:00 rebuild, or a re-seal. The window counts
        #: from it, so a boot is the first of the two hours.
        self.built_at: float | None = None
        self.signals = 0
        self.ticks = 0
        self.reseals = 0
        self.unchanged = 0
        self.failures = 0
        self.held: dict[str, int] = {}
        self.last: dict[str, Any] | None = None
        #: BRIEF 412 (3): the section's diff at the last re-seal that ran, and
        #: when (UTC, ISO), for `/health.prelude.on_my_mind`.
        self.last_diff: list[str] | None = None
        self.last_diff_at: str | None = None
        self._task: asyncio.Task[None] | None = None

    # -- the hook ------------------------------------------------------------
    def signal(self, table: str, key: Any = None) -> None:
        """The view hook. One test and a flag; never raises."""
        try:
            if is_signal(table, key):
                self.dirty = True
                self.signals += 1
        except Exception:  # noqa: BLE001 - a hook never costs a write
            pass

    def note_built(self) -> None:
        """The section was just rendered into the seal (boot, 04:00, re-seal)."""
        self.built_at = self.clock()
        self.dirty = False

    # -- the guard -----------------------------------------------------------
    def hold(self, *, check_window: bool = True) -> str | None:
        """Why a re-seal must NOT run now, or None. Never raises.

        Called twice per re-seal: by the poll, and again by
        `Brain.reseal_prelude` under the lock and once more after the off-loop
        measure, so a turn that arrives during the measure stops the install.
        """
        brain = self.brain
        try:
            if getattr(brain, "assembler", None) is None or getattr(brain, "aligned", None) is None:
                return HELD_UNALIGNED
            if not getattr(brain, "ready", False):
                return HELD_NOT_READY
            if check_window and self.built_at is not None and \
                    self.clock() - self.built_at < self.min_s:
                return HELD_INTERVAL
            task = getattr(brain, "_realign_task", None)
            if task is not None and not task.done():
                return HELD_REALIGN
            with contextlib.suppress(Exception):
                if brain.warm_tool_specs() != brain.aligned_tool_specs:
                    return HELD_REALIGN
            admission = getattr(brain, "voice_admission", None)
            if admission is not None and admission.busy():
                return HELD_VOICE
            if self._runs_in_flight() > 0:
                return HELD_RUN
            speaking = getattr(brain, "_speech_held", None)
            if callable(speaking) and speaking():
                return HELD_SPEAKING
            if self._since_last_turn() < self.quiet_after_turn_s:
                return HELD_AFTER_TURN
        except Exception:  # noqa: BLE001 - an unreadable guard is a held one
            log.debug("on my mind: the re-seal guard could not be read", exc_info=True)
            return HELD_RUN
        return None

    def _runs_in_flight(self) -> int:
        """`PeriodicWarm.runs_in_flight`'s test. Fails closed."""
        engine = getattr(self.brain, "engine", None)
        if engine is None:
            return 0
        try:
            return sum(1 for sid in engine.sessions()
                       if engine.active_run_id(sid) or engine.queued_run_id(sid))
        except Exception:  # noqa: BLE001 - unreadable is busy
            return 1

    def _since_last_turn(self) -> float:
        """Seconds since HIS session's newest `turns` row; infinite when none.

        His session is `config.session_id` (the inner voice's `reachy-iv` is
        another region, and its runs are held by `_runs_in_flight` instead).
        """
        assembler = getattr(self.brain, "assembler", None)
        regions = getattr(assembler, "histories", None) or {}
        config = getattr(self.brain, "config", None)
        region = regions.get(getattr(config, "session_id", None))
        at = getattr(region, "last_turn_at", None)
        if at is None:
            return float("inf")
        return max(0.0, self.wall() - float(at))

    # -- one tick ------------------------------------------------------------
    async def tick(self) -> dict[str, Any] | None:
        """One guarded look. Never raises except `CancelledError`."""
        self.ticks += 1
        if not self.dirty:
            self.held[HELD_NO_WRITE] = self.held.get(HELD_NO_WRITE, 0) + 1
            return None
        reason = self.hold()
        if reason is not None:
            self.held[reason] = self.held.get(reason, 0) + 1
            return None
        try:
            result = await self.brain.reseal_prelude()
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - a failed re-seal is not a failed brain
            self.failures += 1
            log.warning("on my mind: the re-seal failed (%s); keeping the previous seal", exc)
            result = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
        held = result.get("held") if isinstance(result, dict) else None
        if held:
            self.held[held] = self.held.get(held, 0) + 1
        elif result.get("reason") == "unchanged":
            self.unchanged += 1
            self.dirty = False
        elif result.get("ran"):
            self.reseals += 1
            self.note_built()
            if isinstance(result.get("diff"), list):
                self.last_diff = list(result["diff"])
                self.last_diff_at = _dt.datetime.fromtimestamp(
                    self.wall(), _dt.UTC).isoformat(timespec="seconds").replace("+00:00", "Z")
            if not result.get("ok"):
                self.failures += 1
        self.last = result
        return result

    # -- the loop ------------------------------------------------------------
    def start(self) -> None:
        if self._task is None or self._task.done():
            self._task = asyncio.get_running_loop().create_task(
                self._run(), name="on-my-mind-reseal")

    async def _run(self) -> None:
        while True:
            await asyncio.sleep(self.poll_s)
            with contextlib.suppress(Exception):
                await self.tick()

    async def stop(self) -> None:
        task, self._task = self._task, None
        if task is not None and not task.done():
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task

    def snapshot(self) -> dict[str, Any]:
        """`/health.prelude.on_my_mind`'s cadence half."""
        since = None if self.built_at is None else round(self.clock() - self.built_at, 1)
        return {
            "reseal_min_s": self.min_s, "quiet_after_turn_s": self.quiet_after_turn_s,
            "dirty": self.dirty, "signals": self.signals, "ticks": self.ticks,
            "reseals": self.reseals, "unchanged": self.unchanged,
            "failures": self.failures, "held": dict(self.held),
            "built_s_ago": since, "last": self.last,
            "last_diff": self.last_diff, "last_diff_at": self.last_diff_at,
        }
