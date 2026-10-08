"""The five vital readers, re-derived for the GX10.

`docs/rules/mind-affect.md` rule 72 fixes the set and its precedence order --
sight, room-sense, mind, memory-pressure, disk -- and the spec it cites is
quoted there: "The 5 vitals ... No more in v1" (Ryan, 2026-07-03). Discrepancy
5 is why this module exists at all:

> **Soma "five vitals"** are all platform-bound: memory-pressure is a macOS
> sysctl (`soma.py:276`), mind probes a cortex on another host (`soma.py:51`),
> disk floor assumes a 132-142 GB baseline, sight and room-sense read the Mac
> daemon's `room_now.json` and `presence_samples` heartbeat. The transition
> machine (rules 80-92) carries; every reader is a re-derive.

A reader returns a `Reading` -- one of `ok`, `bad`, `unknown`, `off` -- and the
machine in `soma.py` turns a stream of them into a status through rule 80's
hysteresis. Only the three-band *verdict* is a reader's business; nothing here
knows what a beat is.

**Fail open.** Every reader returns `unknown` when it cannot see, never `bad`.
Rule 80: "unknown never advances streak_good", and an unknown reading zeroes
both streaks, so a reader that cannot see can neither claim health nor mint a
complaint. That is the rule that lets sight and room-sense ship before
perception exists (Phase 4).
"""

from __future__ import annotations

import logging
import os
import subprocess
import time
from dataclasses import dataclass
from typing import Any

from .common import StoreLike, as_float, epoch, read_state

log = logging.getLogger("mind.soma")

#: Rule 72, `soma.py:68`: the order is precedence, and the self block prints
#: the degraded lines in it (`mind-inner-voice.md` section 6, row 4).
VITALS = ("sight", "room-sense", "mind", "memory-pressure", "disk")

#: Rule 73, `soma.py:54`: "30 min continuous; robot reboots + prompt deploy
#: relaunches don't beat".
SIGHT_DARK_S = 1800.0
#: Rule 75, `soma.py:56`: "the self_block.py:5 staleness convention".
ROOM_HEARTBEAT_S = 360.0
#: Rule 76, `soma.py:57`: "3x the samples writer's hard 600s throttle".
ROOM_STALE_S = 1800.0
#: Rule 77, `soma.py:58-59`: the slow and the timeout bands of the mind probe.
MIND_SLOW_S = 5.0
MIND_TIMEOUT_S = 6.0

#: Rule 77, re-derived. "cortex is the GX10 itself in the rewrite" (port note),
#: and 6.4: "the 'mind' vital becomes a self-probe of the brain's own engines".
#:
#: **EMPTY SINCE TASK 77 PART B, AND THE REASON IS THE WHOLE POINT OF THE
#: FIELD.** This tuple used to name four units --
#: ``tier-a-vllm.service``, ``tier-b-vllm.service``, ``tts-qwen3-vc.service``
#: and ``stt-nemo-speech.service`` -- and on gx10-1 not one of them has been
#: the thing the brain talks to since 2026-09-07:
#:
#: * Tier A is the ``qwen38-flash`` container on ``127.0.0.1:18300``
#:   (`BRAIN_TIER_A_URL`); the unit is still installed, `disabled`, and dead
#:   (its log stops 2026-09-08).
#: * Tier B, TTS and STT run on **gx10-2** -- `BRAIN_TIER_B_URL`,
#:   `BRAIN_VOICE_TTS_URL` and `BRAIN_VOICE_STT_URL` name it. `deploy/gx10-2/`
#:   holds their units. The copies under `deploy/` are gx10-1's leftovers and
#:   can never be active here.
#:   (The three addresses this entry quoted when it was written were the 200G
#:   fabric's, ``192.168.200.2`` at :8004, :8013 and :18801; Ryan unplugged
#:   that cable on 2026-10-07/08 and all three now answer at ``10.0.0.45`` on
#:   the LAN, task 147. The REASON the tuple is empty does not depend on the
#:   address and is not restated: those four local units are dead whatever
#:   address the live engines are at. The keys are named instead of their
#:   values so this entry cannot go stale again.)
#:
#: So the probe read four local units that were dead by construction and the
#: vital reported ``bad`` on every tick for sixteen days. Its line --
#: "Part of my thinking is offline (unreachable: tier-a-vllm, tier-b-vllm,
#: tts-qwen3-vc, stt-nemo-speech), ... now." -- went into the Self block of
#: every turn, and the model narrated it to Ryan as "my eyes and ears have
#: been out since yesterday morning" while STT was transcribing him, Tier A
#: was serving the turn and TTS was speaking the sentence.
#:
#: The read was never wrong about systemd. It was pointed at the wrong things,
#: which is a check that cannot be right on this box, so the vital is
#: `unknown` here and says nothing until it is wired to what the brain
#: actually talks to. **The wiring it needs** (task 77 item): probe the four
#: endpoints the brain is configured with, or -- better, and what Ryan's rule
#: asks for -- read the brain's own per-turn outcomes, which verify three of
#: the four inside the turn itself (a served `runs` row is Tier A, a
#: `turns.source = 'voice'` row is STT, a `speech_outcome = 'spoken'` row is
#: TTS).
#:
#: A box whose engines really are systemd units passes them in: the machinery
#: below is unchanged and correct, it just has nothing to read by default.
MIND_UNITS: tuple[str, ...] = ()
#: The probe is a subprocess, and soma ticks every 10 min while a consumer may
#: read more often; one cached answer per this many seconds is plenty and keeps
#: `systemctl` off the critical path.
MIND_CACHE_S = 60.0

#: Rule 78, re-derived. `/proc/meminfo` on this box, not a macOS sysctl.
#:
#: `MemFree` is read and reported because CUDA's free figure on GB10 follows it
#: -- established three times: `docs/results/04-stt-bakeoff.md` Finding 6,
#: `bench/05` section 6, and `docs/results/07-phase2-box-kickoff.md` Finding 2
#: ("With Tier A and Tier B up, `MemFree` is ~1 GiB and `MemAvailable` ~20-27
#: GiB, and CUDA's free figure follows `MemFree`: `cuDevicePrimaryCtxRetain`
#: returned `CUDA_ERROR_OUT_OF_MEMORY` on three container start attempts").
#:
#: That same finding is why the *threshold* is not on `MemFree`: ~1 GiB free is
#: this box's healthy steady state with the engines up, so a `MemFree` floor
#: would report a permanent fault. The floor is on `MemAvailable`, which is what
#: the kernel says it could reclaim, and it sits at 8 GiB -- under half the
#: lowest `MemAvailable` ever recorded here under load (17.9 GiB,
#: `docs/results/08-brain-slice-1.md`).
MEMINFO_PATH = "/proc/meminfo"
MEM_AVAILABLE_MIN_GB = 8.0

#: Rule 79, re-derived. The Mac's 10 GB floor was "one runaway-log week
#: (baseline 132-142GB)". This box's store lives on a 916 GB NVMe
#: (`/dev/nvme0n1p2`), and the number that matters is not a log week but a
#: model: the largest single file `deploy/models.lock` pins is Tier A's
#: `model.safetensors` at 22,568,192,096 B (21.0 GiB), and the whole manifest is
#: 36.93 GiB. A floor below that is a floor that only fires once re-pulling a
#: model has already become impossible, so it is 25 GB.
DISK_MIN_GB = 25.0

#: Where the store lives, and therefore the filesystem soma measures
#: (`brain/store/__init__.py:8`, `deploy/brain.env.example:60`).
DEFAULT_DISK_PATH = "~/.local/share/hexapod"


@dataclass(frozen=True)
class Reading:
    """One vital's verdict this tick, before the hysteresis sees it.

    `status` is one of `ok`, `bad`, `unknown`, `off` -- the four the state shape
    names. `reason` is the short phrase the beat templates interpolate and the
    console shows; `value` is the number behind it, for the console only.
    """

    status: str
    reason: str = ""
    value: Any = None

    @property
    def ok(self) -> bool:
        return self.status == "ok"


OK = Reading("ok")
UNKNOWN = Reading("unknown")


# ------------------------------------------------------------------- sight


def read_sight(
    room: dict[str, Any] | None,
    now: float,
    *,
    effective_on: bool,
    anchor_ts: float | None,
    dark_since: float | None,
) -> Reading:
    """Rule 85, `soma.py:202-224`, with `camera_dark_s` re-derived.

    The bands are the source's, in the source's order: off when the intent is
    off, unknown when the room is unreadable, `eff_dark = max(0, min(dark_s,
    now - anchor_ts))`, ok only when `camera_ok is True`, bad at
    `SIGHT_DARK_S`, unknown otherwise. Its docstring is the reason ok is
    checked before the dark clock: "an EFF_DARK-only read would fabricate a
    false recovery over a dark camera at the 03:45 kickstart".

    Re-derivation: `state.room_now` (`docs/contracts/store.md`) carries
    `camera_ok` but no `camera_dark_s`, so the dark clock is soma's own --
    `dark_since` is stamped the first tick the camera reads dark and cleared
    the first tick it reads live. The rule is unchanged; only the source of the
    seconds is.
    """
    if not effective_on:
        return Reading("off", "camera intended off")
    if not isinstance(room, dict):
        return Reading("unknown", "no room row")
    camera_ok = room.get("camera_ok")
    if camera_ok is True:
        return Reading("ok", "camera live", 0.0)
    dark_s = 0.0 if dark_since is None else max(0.0, now - dark_since)
    if anchor_ts is not None:
        dark_s = max(0.0, min(dark_s, now - anchor_ts))
    if dark_s >= SIGHT_DARK_S:
        return Reading("bad", "the camera has been dark", round(dark_s, 1))
    return Reading("unknown", "camera dark", round(dark_s, 1))


# --------------------------------------------------------------- room sense


def read_room_sense(room: dict[str, Any] | None, sample_ts: float | None, now: float) -> Reading:
    """Rules 75-76: heartbeat first, sampling second; daemon-dead dominates.

    Re-derivation: the heartbeat is `state.room_now`'s observation `ts` (the
    contract is explicit that freshness is measured from it and never from the
    row's `updated_at`, "so a re-write of an unchanged snapshot cannot make a
    dead camera look live"), and the sampling clock is the newest `ledger` row
    with `source = "perception"`, which is what `presence_samples.jsonl` became.
    Both are absent until Phase 4, and both absences read `unknown`.
    """
    observed = epoch((room or {}).get("ts")) if isinstance(room, dict) else None
    if observed is None:
        return Reading("unknown", "no room row")
    age = now - observed
    if age > ROOM_HEARTBEAT_S:
        return Reading("bad", "the room daemon is dead", round(age, 1))
    if sample_ts is None:
        return Reading("unknown", "no perception rows")
    sample_age = now - sample_ts
    if sample_age > ROOM_STALE_S:
        return Reading("bad", "sampling is frozen", round(sample_age, 1))
    return Reading("ok", "room sense live", round(age, 1))


# ---------------------------------------------------------------- the mind


class MindProbe:
    """Rule 77 re-derived: the four engine units, read-only, cached.

    `systemctl --user show <unit> -p ActiveState -p SubState -p Result` and
    nothing else: no start, no stop, no restart. A unit that is not
    `active/running` is the rewrite's "unreachable"; a probe that takes longer
    than `MIND_SLOW_S` is "slow" (the source's own two bands); a probe that
    cannot run at all -- no systemd, not this box -- is `unknown`, not bad.
    """

    def __init__(
        self,
        units: tuple[str, ...] = MIND_UNITS,
        *,
        cache_s: float = MIND_CACHE_S,
        runner: Any = None,
        clock: Any = time.monotonic,
    ) -> None:
        self.units = units
        self.cache_s = cache_s
        self._runner = runner or self._systemctl
        self._clock = clock
        self._cached: Reading | None = None
        self._cached_at: float | None = None

    def __call__(self) -> Reading:
        at = self._clock()
        if (
            self._cached is not None
            and self._cached_at is not None
            and at - self._cached_at < self.cache_s
        ):
            return self._cached
        reading = self._probe()
        self._cached, self._cached_at = reading, at
        return reading

    def _probe(self) -> Reading:
        if not self.units:
            # TASK 77 PART B: no units, no claim. An empty probe used to fall
            # through the loop and return `ok, "engines up"`, which is the same
            # fault as the one `MIND_UNITS` carried, pointing the other way: a
            # reading nothing produced. "A beat never speaks a precision it did
            # not measure" (`soma.coarse`), and a status is a measurement too.
            return Reading("unknown", "no engine units are probed on this box")
        started = time.monotonic()
        down: list[str] = []
        for unit in self.units:
            state = self._runner(unit)
            if state is None:
                return Reading("unknown", "systemd is not answering")
            if state != "active":
                down.append(unit.removesuffix(".service"))
        rtt = time.monotonic() - started
        if down:
            return Reading("bad", f"unreachable: {', '.join(down)}", round(rtt, 3))
        if rtt > MIND_SLOW_S:
            return Reading("bad", "slow", round(rtt, 3))
        return Reading("ok", "engines up", round(rtt, 3))

    @staticmethod
    def _systemctl(unit: str) -> str | None:
        try:
            proc = subprocess.run(  # noqa: S603 - a fixed argv, no shell
                ["systemctl", "--user", "show", unit, "-p", "ActiveState", "--value"],
                capture_output=True,
                text=True,
                timeout=MIND_TIMEOUT_S,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            return None
        if proc.returncode != 0:
            return None
        return proc.stdout.strip() or None


# ------------------------------------------------------------------ memory


def read_memory(path: str = MEMINFO_PATH) -> Reading:
    """Rule 78 re-derived: `/proc/meminfo`, `MemFree` reported, `MemAvailable` judged.

    See `MEM_AVAILABLE_MIN_GB` for why the number the CUDA finding names is the
    one on the row and not the one in the comparison.
    """
    fields = read_meminfo(path)
    if fields is None:
        return Reading("unknown", "meminfo unreadable")
    free_gb = fields.get("MemFree", 0.0) / 1e6
    avail_gb = fields.get("MemAvailable", 0.0) / 1e6
    value = {"mem_free_gb": round(free_gb, 2), "mem_available_gb": round(avail_gb, 2)}
    if avail_gb < MEM_AVAILABLE_MIN_GB:
        return Reading("bad", f"memory is tight ({avail_gb:.1f} GB reclaimable)", value)
    return Reading("ok", f"{avail_gb:.0f} GB reclaimable", value)


def read_meminfo(path: str = MEMINFO_PATH) -> dict[str, float] | None:
    """`/proc/meminfo` as kilobyte floats, or None. Never raises."""
    try:
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
    except OSError:
        return None
    out: dict[str, float] = {}
    for line in text.splitlines():
        name, _, rest = line.partition(":")
        parts = rest.split()
        if parts:
            out[name.strip()] = as_float(parts[0])
    return out or None


# -------------------------------------------------------------------- disk


def read_disk(path: str = DEFAULT_DISK_PATH) -> Reading:
    """Rule 79 re-derived: `os.statvfs` on the NVMe the store lives on."""
    try:
        stat = os.statvfs(os.path.expanduser(path))
    except OSError:
        return Reading("unknown", "statvfs failed")
    free_gb = stat.f_bavail * stat.f_frsize / 1e9
    if free_gb < DISK_MIN_GB:
        return Reading("bad", f"the disk is nearly full ({free_gb:.0f} GB left)", round(free_gb, 1))
    return Reading("ok", f"{free_gb:.0f} GB free", round(free_gb, 1))


# ------------------------------------------------------------- store shims


def perception_heartbeat(store: StoreLike, now: float) -> float | None:
    """The newest `ledger` row with `source = "perception"`, as an epoch.

    This is `presence_samples.jsonl`'s last write, re-derived. Absent until
    Phase 4; `None` then, which rule 76 reads as unknown.
    """
    del now
    try:
        rows = store.query("ledger", where={"source": "perception"}, order="id desc", limit=1)
    except Exception:  # noqa: BLE001
        return None
    if not rows:
        return None
    return epoch(rows[0].get("ts"))


def room_row(store: StoreLike) -> dict[str, Any] | None:
    """`state.room_now`, the contract's row, or None."""
    try:
        row = store.get("state", "room_now")
    except Exception:  # noqa: BLE001
        return None
    payload = (row or {}).get("json")
    if isinstance(payload, dict):
        return payload
    return read_state(store, "room_now")
