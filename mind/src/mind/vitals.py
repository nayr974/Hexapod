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

from .common import StoreLike, as_float, epoch

log = logging.getLogger("mind.soma")

#: Rule 72, `soma.py:68`: the order is precedence, and the self block prints
#: the degraded lines in it (`mind-inner-voice.md` section 6, row 4).
VITALS = ("sight", "room-sense", "mind", "memory-pressure", "disk", "motion",
          "heat", "motor-fault", "head-follow")
#: BRIEF 656 (decision 257, "yes it can talk to it about its own body"): the
#: sixth, `motion`, is THE PHYSICAL BODY as the brain already hears it -- the
#: v2 status frame's `motion` flag (contract 3.10), with `motion_detail`'s
#: words for the reason. Last in the order: the five keep their precedence.
#: BRIEF 655 appends three, from what the body 0.8.30 frame now carries:
#: `heat` and `motor-fault` from `status.motor_detail` (each motor's hardware
#: error flags as the daemon logs them -- NO temperature is exposed, so the
#: servo's own "Overheating Error" flag is the one heat reading, and it is
#: `heat`'s alone: `motor-fault` reads every OTHER flag, so one fault is felt
#: once), and `head-follow` from `motion_detail.head_follow` (the body's
#: frozen-head watch). An older body sends none and each reads `unknown`.

#: Rule 73, `soma.py:54`: "30 min continuous; robot reboots + prompt deploy
#: relaunches don't beat".
SIGHT_DARK_S = 1800.0
#: BRIEF 745 (3): THE ROOM ROW'S BOUND IS ITS WRITER'S OWN PERIOD TIMES A STATED
#: MULTIPLE, not rule 75's 360 s. `state.room_now` is rewritten at least once
#: per `perception/room.py:HEARTBEAT_S` (5 s, copied here because `mind`
#: imports neither `perception` nor `brain`; `tests/rules/
#: test_745_the_room_sense_vital_is_prompt.py` holds the two equal), so a row
#: twelve periods old is a room stage that has written nothing for a minute.
#: The same bound is where the addressing gate and the agenda's presence
#: readers stop reading the row as presence (745 (4)).
ROOM_WRITER_PERIOD_S = 5.0
ROOM_STALE_PERIODS = 12
ROOM_UNKNOWN_AFTER_S = ROOM_WRITER_PERIOD_S * ROOM_STALE_PERIODS
#: Perception's own row of its stage set (`perception.row_keys.STAGES_STATE_KEY`,
#: held equal by the same test): what room-sense names when the room is unwritten.
PERCEPTION_STAGES_KEY = "perception.stages"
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
#:
#: BRIEF 656 WIRED IT: the brain hands soma an `EngineProbe` over the four
#: endpoints its running config names (`Brain._soma_engine_probe`), so on the
#: brain the `mind` vital reads the engines and this empty default is only a
#: bare `soma.tick`'s.
MIND_UNITS: tuple[str, ...] = ()
#: The probe is a subprocess, and soma ticks every 10 min while a consumer may
#: read more often; one cached answer per this many seconds is plenty and keeps
#: `systemctl` off the critical path.
MIND_CACHE_S = 60.0
#: BRIEF 656: one engine `/health` GET's bound, the console's own
#: (`brain/console/health.py:PROBE_TIMEOUT_S`): four in a row stay under
#: `MIND_TIMEOUT_S` plus a margin even when every one times out.
ENGINE_PROBE_TIMEOUT_S = 1.5
#: BRIEF 656: a status frame arrives every 5 s (`body/frames.py:STATUS_PERIOD_S`);
#: one older than this says the body is not talking, which is not a reading
#: of its motion (and the link going down is not a motor fault).
BODY_STATUS_STALE_S = 60.0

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


def room_unknown(room: Any, now: float) -> bool:
    """BRIEF 745 (4): True when a room row exists, carries a `ts`, and is older
    than `ROOM_UNKNOWN_AFTER_S` -- its people are a statement about an earlier
    instant, not presence. No row (or no `ts`) is each reader's own case, as
    before (`no-perception`, `unknown`)."""
    if not hasattr(room, "get"):
        return False
    observed = epoch(room.get("ts"))
    return observed is not None and now - observed > ROOM_UNKNOWN_AFTER_S


def read_stages(store: StoreLike) -> dict[str, Any] | None:
    """`state.perception.stages`'s body, or None. Never raises."""
    try:
        row = store.get("state", PERCEPTION_STAGES_KEY)
    except Exception:  # noqa: BLE001 - a read must never kill a tick
        return None
    body = (row or {}).get("json") if isinstance(row, dict) else None
    return body if isinstance(body, dict) else None


def _span(seconds: float) -> str:
    return (f"{seconds:.0f} seconds" if seconds < 90
            else f"{seconds / 60.0:.0f} minutes")


def room_unwritten_reason(age: float, stages: dict[str, Any] | None) -> str:
    """BRIEF 745 (3): WHICH stage is missing, from perception's own row.

    The room row's writer is the room stage; perception up in `ingest` mode
    runs no stage at all, and its row carries the failed build's last line."""
    if isinstance(stages, dict) and stages.get("mode") not in (None, "full"):
        error = stages.get("error")
        why = f" ({error})" if error else " (ingest only by its setting)"
        return f"my room stage is not running: perception is up without its stages{why}"
    return f"my room stage has written nothing for {_span(age)}"


def read_room_sense(room: dict[str, Any] | None, sample_ts: float | None, now: float,
                    *, stages: dict[str, Any] | None = None) -> Reading:
    """Rules 75-76: heartbeat first, sampling second; daemon-dead dominates.

    BRIEF 745 (3): the heartbeat band is `ROOM_UNKNOWN_AFTER_S` (60 s, twelve
    of the writer's 5 s periods), and the bad reading's reason names the
    missing stage (`room_unwritten_reason`, off `stages`).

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
    if age > ROOM_UNKNOWN_AFTER_S:
        return Reading("bad", room_unwritten_reason(age, stages), round(age, 1))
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


class EngineProbe(MindProbe):
    """BRIEF 656: the `mind` vital probes THE ENGINES WHERE THEY NOW ARE.

    `engines` is a callable returning `({"name", "url"}, ...)`: the four the
    brain talks to (Tier A, Tier B, speech out, speech in), built by the brain
    from its RUNNING config (`brain/console/health.py:engines_from`, each
    URL already its `/health`), read on every probe so a moved engine is
    probed where it moved to. One GET each, `ENGINE_PROBE_TIMEOUT_S`, the
    same read `/api/health` makes. Any that does not answer 2xx is
    `unreachable`; none configured is `unknown` (task 77's no-claim rule).
    Cached `MIND_CACHE_S` like the unit probe it replaces on the brain.
    """

    def __init__(
        self,
        engines: Any,
        *,
        getter: Any = None,
        cache_s: float = MIND_CACHE_S,
        clock: Any = time.monotonic,
    ) -> None:
        super().__init__((), cache_s=cache_s, clock=clock)
        self.engines = engines
        self._get = getter or self._http_ok

    def targets(self) -> list[dict[str, str]]:
        try:
            listed = list(self.engines() or ())
        except Exception:  # noqa: BLE001 - an unreadable config is no claim
            log.warning("soma: the engine list could not be read", exc_info=True)
            return []
        return [{"name": str(e.get("name") or ""), "url": str(e.get("url") or "")}
                for e in listed if isinstance(e, dict) and e.get("url")]

    def _probe(self) -> Reading:
        targets = self.targets()
        if not targets:
            return Reading("unknown", "no engines are configured")
        started = time.monotonic()
        down = [t["name"] for t in targets if not self._get(t["url"])]
        rtt = time.monotonic() - started
        value = {"engines": [t["name"] for t in targets], "rtt_s": round(rtt, 3)}
        if down:
            return Reading("bad", f"unreachable: {', '.join(down)}", value)
        if rtt > MIND_SLOW_S:
            return Reading("bad", "slow", value)
        return Reading("ok", "engines up", value)

    @staticmethod
    def _http_ok(url: str) -> bool:
        """One GET, never raises: True on a 2xx (vLLM's empty 200 is health)."""
        import urllib.error
        import urllib.request

        try:
            with urllib.request.urlopen(url, timeout=ENGINE_PROBE_TIMEOUT_S) as resp:  # noqa: S310
                return 200 <= int(resp.status) < 300
        except (OSError, ValueError, urllib.error.URLError):
            return False


# ------------------------------------------------------------------ motion


def read_motion(body: Any, now: float) -> Reading:
    """BRIEF 656: the body's motion, from the status frame the brain holds.

    `body` is `BodyTelemetry.motion_health()`: `{"motion", "detail", "at"}`
    or None. HEALTH IS THE FLAG (contract 3.10: "a reader never derives
    health from" the detail); the detail only supplies the reason's words.
    Fail open: no frame, a stale frame or `unknown` read `unknown`.
    """
    if not isinstance(body, dict):
        return Reading("unknown", "no status frame from the body")
    at = as_float(body.get("at"), 0.0)
    if now - at > BODY_STATUS_STALE_S:
        return Reading("unknown", "the body has not reported", round(now - at, 1))
    flag = body.get("motion")
    if flag == "ok":
        return Reading("ok", "motion ok")
    if flag != "fault":
        return Reading("unknown", "the body has not looked at its motion")
    return Reading("bad", motion_reason(body.get("detail")))


#: BRIEF 655: the daemon's spelling of its one heat flag
#: (`reachy_mini/daemon/backend/robot/backend.py:697`).
HEAT_FLAG = "Overheating Error"


def _body_reading(body: Any, now: float, key: str, what: str) -> Any:
    """The object `key` off `BodyTelemetry.motion_health()`, or a Reading
    `unknown` saying why there is none (no frame, a stale frame, an older
    body that sends no such object)."""
    if not isinstance(body, dict):
        return Reading("unknown", "no status frame from the body")
    at = as_float(body.get("at"), 0.0)
    if now - at > BODY_STATUS_STALE_S:
        return Reading("unknown", "the body has not reported", round(now - at, 1))
    got = body.get(key)
    if not isinstance(got, dict):
        return Reading("unknown", f"the body reports no {what}")
    return got


def joint_words(motor: str) -> str:
    """`right_antenna` -> `right antenna`: the joint in its own words."""
    return str(motor).replace("_", " ").strip()[:40]


def _motor_flags(body: Any, now: float) -> Any:
    motors = _body_reading(body, now, "motors", "motor flags")
    if isinstance(motors, Reading):
        return motors
    if motors.get("connected") is not True:
        return Reading("unknown", "the daemon's motor flags are unread")
    errors = motors.get("errors")
    if not isinstance(errors, dict):
        return Reading("unknown", "the body reports no motor flags")
    return {str(m): [str(f) for f in flags] for m, flags in sorted(errors.items())
            if isinstance(flags, list)}


def read_heat(body: Any, now: float) -> Reading:
    """BRIEF 655: a motor reporting overheating, by name. Fail open."""
    flags = _motor_flags(body, now)
    if isinstance(flags, Reading):
        return flags
    hot = [m for m, f in flags.items() if HEAT_FLAG in f]
    if not hot:
        return Reading("ok", "no motor reports overheating")
    names = ", ".join(joint_words(m) for m in hot)
    return Reading("bad", f"my {names} {'motor reports' if len(hot) == 1 else 'motors report'}"
                          " overheating", hot)


def read_motor_fault(body: Any, now: float) -> Reading:
    """BRIEF 655: a motor reporting any flag but heat, by name. Fail open."""
    flags = _motor_flags(body, now)
    if isinstance(flags, Reading):
        return flags
    faults = {m: [x for x in f if x != HEAT_FLAG] for m, f in flags.items()}
    faults = {m: f for m, f in faults.items() if f}
    if not faults:
        return Reading("ok", "no motor reports a fault")
    words = "; ".join(f"my {joint_words(m)}: {', '.join(f).lower()}"
                      for m, f in faults.items())
    return Reading("bad", words[:160], sorted(faults))


def read_head_follow(body: Any, now: float) -> Reading:
    """BRIEF 655: the body's frozen-head watch (`limiter.FollowWatch`):
    `active` is a head that has stayed away from the pose sent for longer
    than its hold, with the sends acknowledged. Fail open."""
    watch = _body_reading(body, now, "head_follow", "head-follow watch")
    if isinstance(watch, Reading):
        return watch
    if watch.get("available") is not True:
        return Reading("unknown", "the body cannot read where its head is")
    if watch.get("active") is True:
        gap = watch.get("last_gap_deg")
        far = f"{float(gap):.0f} degrees" if isinstance(gap, (int, float)) else "far"
        return Reading("bad", f"it is {far} from where I sent it", watch.get("episodes"))
    return Reading("ok", "the head follows")


def motion_reason(detail: Any) -> str:
    """The fault in the body's own words, most specific first."""
    detail = detail if isinstance(detail, dict) else {}
    dead = detail.get("dead")
    if dead:
        return f"my motion has stopped: {str(dead)[:120]}"
    stalled = detail.get("stalled") if isinstance(detail.get("stalled"), dict) else {}
    if stalled.get("send"):
        return "my head is not taking what it is sent"
    if stalled.get("tick"):
        return "my motion loop has stalled"
    last = detail.get("last_fault")
    if isinstance(last, str) and last:
        return f"a motion fault: {last[:120]}"
    return "my motion reports a fault"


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
        #: BRIEF 661b: the reason IS the line's subject (`soma.BEAT_TEMPLATES`'s
        #: disk entry is `{reason} — {dur} now.`), so the voice box's can name
        #: its box; this one is the brain's own, the store's disk.
        return Reading("bad", f"I'm nearly out of room to keep things ({free_gb:.0f} GB left)",
                       round(free_gb, 1))
    return Reading("ok", f"{free_gb:.0f} GB free", round(free_gb, 1))


#: BRIEF 661b: THE SPEECH BOX'S ROOT, read off its TTS unit's `/health`
#: (`deploy/tts-qwen3-vc/run_server.py`, the one served code on gx10-2 that is
#: the project's own). `BRAIN_BOX` is where this process and its store run.
BRAIN_BOX = "gx10-1"
VOICE_BOX = "gx10-2"
VOICE_DISK_FREE = "disk_root_free_bytes"
VOICE_DISK_TOTAL = "disk_root_total_bytes"
#: THE SAME KIND OF FLOOR AS `DISK_MIN_GB`, AND THE SAME NUMBER: a model must
#: still be re-pullable. gx10-2's own lock (`deploy/gx10-2/models.lock`) pins the
#: same largest single file, Tier A's `model.safetensors` at 22,568,192,096 B
#: (21.0 GiB), so its floor is the brain's 25 GB.
VOICE_DISK_MIN_GB = DISK_MIN_GB


def _byte_count(value: Any) -> int | None:
    """A whole, non-negative byte count, or None. A bool is not a count."""
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return None
    return value


def read_voice_disk(health: Any) -> Reading:
    """BRIEF 661b: THE BRAIN'S BOUNDARY for the speech box's disk figures.

    `health` is the TTS unit's `/health` body, or None when it did not answer
    (a timeout, a refusal: the voice being unreachable is the `mind` vital's,
    656, so here it is only `unknown`). An answer without both fields is
    `unknown`; a field that is not a whole non-negative byte count, a total of
    zero or more free than total is REFUSED, never trusted, and is `unknown`.
    """
    if health is None:
        return Reading("unknown", f"the box that carries my voice ({VOICE_BOX}) did not answer")
    if not isinstance(health, dict):
        return Reading("unknown", f"refused: {VOICE_BOX}'s health is not an object")
    if VOICE_DISK_FREE not in health or VOICE_DISK_TOTAL not in health:
        return Reading("unknown", f"{VOICE_BOX} reports no disk figure")
    free = _byte_count(health.get(VOICE_DISK_FREE))
    total = _byte_count(health.get(VOICE_DISK_TOTAL))
    if free is None or total is None or total == 0 or free > total:
        log.warning("soma: %s's disk figures refused as malformed: free=%r total=%r",
                    VOICE_BOX, health.get(VOICE_DISK_FREE), health.get(VOICE_DISK_TOTAL))
        return Reading("unknown", f"refused: {VOICE_BOX}'s disk figures are malformed")
    free_gb, total_gb = free / 1e9, total / 1e9
    value = {"box": VOICE_BOX, "free_gb": round(free_gb, 1), "total_gb": round(total_gb, 1)}
    if free_gb < VOICE_DISK_MIN_GB:
        return Reading("bad", f"The box that carries my voice ({VOICE_BOX}) is nearly full "
                              f"({free_gb:.0f} GB left)", value)
    return Reading("ok", f"{free_gb:.0f} GB free on {VOICE_BOX}", value)


def combine_disks(here: Reading, voice: Reading) -> Reading:
    """BRIEF 661b: one disk vital over both roots, the brain's and the voice's.

    Bad if either is bad (each bad one's reason, the brain's first); else
    unknown if either is unknown, so a voice box that does not answer can never
    read `ok`; else ok. `value` keeps each box's own status and figures.
    """
    def box(r: Reading) -> dict[str, Any]:
        if isinstance(r.value, dict):
            figures = {k: v for k, v in r.value.items() if k != "box"}
        elif isinstance(r.value, (int, float)) and not isinstance(r.value, bool):
            figures = {"free_gb": r.value}
        else:
            figures = {}
        return {"status": r.status, **figures}

    value = {BRAIN_BOX: box(here), VOICE_BOX: box(voice)}
    bad = [r for r in (here, voice) if r.status == "bad"]
    if bad:
        words = [r.reason for r in bad if r.reason]
        reason = words[0] if len(words) < 2 else (
            f"{words[0]}, and {words[1][:1].lower()}{words[1][1:]}")
        return Reading("bad", reason, value)
    blind = [r for r in (here, voice) if r.status == "unknown"]
    if blind:
        return Reading("unknown", "; ".join(r.reason for r in blind if r.reason), value)
    return Reading("ok", f"{here.reason or 'my disk is fine'}; {voice.reason}", value)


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
