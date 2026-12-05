"""`GET /api/health`: the brain, this box's units, the engines, the store, tools.

`docs/contracts/console-api.md`: "brain, each engine's `/health`, store,
perception socket, integrations' reachability, uptime, versions", and the task
brief adds "the four engine units ... `systemctl --user show` by unit + each
engine's own `/health` or `/metrics` GET with a short timeout, cached a few
seconds", plus the prefix state.

WHAT IS CACHED AND WHY. Two of the five sources cost a process or a socket:
`systemctl --user show` forks, and an engine's `/health` is a loopback request
to a box that may be mid-model-load. The other three -- the brain's own
`health()`, the store, the event bus -- are dictionary reads. So the two
expensive ones share one `TTL_S` (3 s) cache and the cheap ones are read fresh
on every request: a console polling once a second sees a live brain and a
three-second-old view of the units, and a page reload costs at most one fork
per unit. One in-flight refresh is shared by every concurrent caller
(`asyncio.Lock` plus a monotonic stamp), so ten SSE-driven polls at once are
one `systemctl` fork and not ten.

CONTRACT RULE 3, "No engine endpoint is exposed through the console; vLLM and
the TTS container stay on loopback": the probe is made *by the brain*, from
loopback, and what the console receives is the status line and the small body
the engine returned. There is no proxy route -- nothing the console sends
reaches an engine, and no engine path is reachable through this API.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import platform
import shutil
import time
from collections.abc import Awaitable, Callable
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from ..row_keys import (
    HEALTH_GATES,
    HEALTH_INTEGRATIONS,
    HEALTH_PREFIX_BLOCK,
    HEALTH_PREFIX_TOKENS,
    HEALTH_PREFIX_TOOLS,
    HEALTH_PREFIX_WARM,
    HEALTH_PRELUDE,
    HEALTH_REALIGN,
    HEALTH_RECALL,
    HEALTH_REWARM,
    HEALTH_TOOLS,
    OBJECT_RE_MINTS,
    OBJECT_RE_MINTS_REHYDRATED,
    TICK_STAGE_COUNTERS,
    TICK_STAGE_OBJECTS,
    TICK_SUMMARY,
)
from .events import _utcnow

log = logging.getLogger("brain.console.health")

#: The cache window for the two expensive sources.
TTL_S = 3.0
#: One `systemctl --user show`, and one engine `/health` GET.
SYSTEMCTL_TIMEOUT_S = 2.0
PROBE_TIMEOUT_S = 1.5

#: TASK 151 STEP 4. How long the object counters lifted off perception's newest
#: `tick_summary` row are held. Longer than `TTL_S` ON PURPOSE and not for
#: tidiness: `tick_summary` is written once a MINUTE (`tick.py`'s
#: `_summary_every_s`), so a shorter window buys a console polling once a second
#: nothing at all -- the newest row cannot have changed -- at the cost of one
#: more indexed read per poll. The number this serves is cumulative for the
#: life of the perception process, so a reader is differencing two scrapes
#: minutes apart in any case.
#:
#: IT IS NOT WHAT MAKES THE READ CHEAP, and it must not be mistaken for that.
#: The read is 0.24 ms because the predicate uses `ledger_source_event_id`
#: (see `_object_counters`); while it was a `LIKE` the cache only meant that
#: one poll in thirty cost 3.8 s instead of every poll, which is a 3.8 s
#: `/api/health` either way.
PERCEPTION_COUNTERS_TTL_S = 30.0

#: The properties one `systemctl --user show` asks for. Deliberately few: this
#: runs every few seconds for five units.
SHOW_PROPERTIES = (
    "Id",
    "LoadState",
    "ActiveState",
    "SubState",
    "UnitFileState",
    "Result",
    "MainPID",
    "NRestarts",
    "ExecMainStartTimestamp",
    "ActiveEnterTimestamp",
)

#: TASK 118: the `--user` units that run on THIS box, which are the only ones
#: `systemctl` here can read or act on. The list used to be the five units of
#: task 13's single-box `deploy/`, and by 2026-09-30 three of them ran on the
#: other box (Tier B, TTS and STT moved to gx10-2 in tasks 17 and 19) and the
#: fourth was retired: Tier A serves from the `qwen38-flash` container, not
#: `tier-a-vllm.service`. So the table showed units that are not here, probed
#: loopback ports nothing listens on, and offered start / stop / restart on them.
#: Perception was missing, though it is this box's unit and the wipe stops it.
#: `brain` is this process; its health body comes from `Brain.health()`.
UNITS: tuple[dict[str, Any], ...] = (
    {"name": "perception", "unit": "perception.service", "url": None},
    {"name": "brain", "unit": "brain.service", "url": None},
)

#: The engines the brain USES, by name, with THIS MODULE'S OWN fallback
#: addresses. The live list is built from the running config by
#: `engines_from(brain)`, so the page probes what the robot talks to and not
#: what a constant says.
#:
#: **THE TIER TWO ARE NO LONGER "THE BRAIN'S OWN DEFAULTS", AND THIS COMMENT
#: USED TO SAY THEY WERE** (it cited `app.py:DEFAULT_TIER_*_URL`): 147 B.2
#: deleted those constants, so the brain HAS no default tier address and
#: `config_from` refuses to start without both names set. The `stt` and `tts`
#: literals below ARE still their modules' defaults.
#:
#: These four are LEFT AS THEY ARE, deliberately and as adjacent work: they
#: are a CONSOLE READING's last resort, reached only through `engines_from`'s
#: `or e["url"]` when the running config has no address, which on a live box
#: cannot happen any more. Removing them is a change to what the console
#: renders with no brain attached, which is its own decision and not this
#: one. Named here so the next reader does not take them for the brain's.
#:
#: Their `/health` answers without a key (the gx10-2 README's exposure table).
#: An engine is a READING: it runs on the other box or in a container, and
#: this console has no button for it.
ENGINES: tuple[dict[str, Any], ...] = (
    {"name": "tier_a", "url": "http://127.0.0.1:8000"},
    {"name": "tier_b", "url": "http://127.0.0.1:8004"},
    {"name": "tts", "url": "http://127.0.0.1:8013"},
    {"name": "stt", "url": "ws://127.0.0.1:18801/v1/realtime"},
)


def health_url(url: str) -> str:
    """The engine's `/health`, from the address the brain talks to it on.

    `ws://host:port/v1/realtime` becomes `http://host:port/health`; an http
    base keeps its scheme and host and drops any path (`/v1`)."""
    parts = urlsplit(str(url))
    scheme = {"ws": "http", "wss": "https"}.get(parts.scheme, parts.scheme or "http")
    return urlunsplit((scheme, parts.netloc, "/health", "", ""))


def engines_from(brain: Any) -> tuple[dict[str, Any], ...]:
    """The four engines from the running brain's config, else `ENGINES`."""
    cfg = getattr(brain, "config", None)
    voice = getattr(cfg, "voice", None)
    found = {
        "tier_a": getattr(cfg, "tier_a_url", None),
        "tier_b": getattr(cfg, "tier_b_url", None),
        "tts": getattr(voice, "tts_url", None),
        "stt": getattr(voice, "stt_url", None),
    }
    return tuple({"name": e["name"], "url": found.get(e["name"]) or e["url"]}
                 for e in ENGINES)

Runner = Callable[[list[str]], Awaitable[tuple[int, str, str]]]
Prober = Callable[[str], Awaitable[dict[str, Any]]]


async def run_systemctl(argv: list[str]) -> tuple[int, str, str]:
    """`systemctl --user ...` as a subprocess. Returns `(rc, stdout, stderr)`.

    `systemctl` is resolved with `shutil.which` and the command is a list, so
    nothing here goes through a shell. A box without systemd (or a test) gets
    rc 127 and an empty stdout rather than an exception.
    """
    binary = shutil.which("systemctl")
    if binary is None:
        return 127, "", "systemctl is not on PATH"
    try:
        proc = await asyncio.create_subprocess_exec(
            binary,
            "--user",
            *argv,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
    except OSError as exc:
        return 127, "", str(exc)
    try:
        out, err = await asyncio.wait_for(proc.communicate(), SYSTEMCTL_TIMEOUT_S)
    except TimeoutError:
        with contextlib.suppress(ProcessLookupError):
            proc.kill()
        return 124, "", f"systemctl --user {' '.join(argv)} timed out"
    return proc.returncode or 0, out.decode("utf-8", "replace"), err.decode("utf-8", "replace")


async def probe_http(url: str) -> dict[str, Any]:
    """One GET on loopback with a short timeout. Never raises.

    The body is returned decoded when it is JSON and short, as a truncated
    string when it is text, and as `null` when it is empty -- vLLM's `/health`
    answers 200 with no body at all, so an absent body is health and not a
    fault.
    """
    import httpx

    started = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=PROBE_TIMEOUT_S) as client:
            response = await client.get(url)
    except Exception as exc:
        return {
            "url": url,
            "ok": False,
            "status": None,
            "ms": round((time.perf_counter() - started) * 1000, 1),
            "body": None,
            "error": type(exc).__name__,
        }
    body: Any = None
    text = response.text or ""
    if text.strip():
        try:
            body = response.json()
        except ValueError:
            body = text[:2000]
    return {
        "url": url,
        "ok": response.is_success,
        "status": response.status_code,
        "ms": round((time.perf_counter() - started) * 1000, 1),
        "body": body,
        "error": None,
    }


def parse_show(text: str) -> dict[str, str]:
    """`systemctl show`'s `KEY=value` lines, one dict."""
    out: dict[str, str] = {}
    for line in text.splitlines():
        key, sep, value = line.partition("=")
        if sep:
            out[key.strip()] = value.strip()
    return out


def unit_state(properties: dict[str, str]) -> str:
    """One word for a view: `active`, `inactive`, `failed`, `absent`, `unknown`."""
    load = properties.get("LoadState")
    active = properties.get("ActiveState")
    if not properties:
        return "unknown"
    if load in ("not-found", "masked"):
        return "absent"
    if active in ("active", "inactive", "failed", "activating", "deactivating"):
        return active
    return "unknown"


class HealthMonitor:
    """The health object, its cache, and the `health` SSE event on a change.

    `bus` is optional: the monitor is useful (and tested) without one. With
    one, a component whose one-word state changes publishes a `health` event
    carrying the whole object, which is the contract's "the health object when
    any component changes state".
    """

    def __init__(
        self,
        *,
        brain: Any = None,
        store: Any = None,
        bus: Any = None,
        units: tuple[dict[str, Any], ...] = UNITS,
        engines: tuple[dict[str, Any], ...] | None = None,
        runner: Runner = run_systemctl,
        prober: Prober = probe_http,
        ttl_s: float = TTL_S,
        clock: Callable[[], float] = time.monotonic,
        started_at: float | None = None,
        pulls: Any = None,
    ) -> None:
        self.brain = brain
        self.store = store
        self.bus = bus
        self.units = tuple(units)
        self.engines = tuple(engines) if engines is not None else engines_from(brain)
        self.runner = runner
        self.prober = prober
        self.ttl_s = float(ttl_s)
        self.clock = clock
        self.started_at = clock() if started_at is None else started_at
        #: `console.pulls.PullCounters`, set here or by `ConsoleAPI`. None in
        #: a monitor built without one, and the key below then reads `null`
        #: rather than vanishing -- an absent instrument must look absent.
        self.pulls = pulls
        self._cache: list[dict[str, Any]] | None = None
        self._engines_cache: list[dict[str, Any]] = []
        self._cached_at = -1e9
        #: TASK 151 STEP 4. `_object_counters`' own cache, on its own window.
        self._objects_cache: dict[str, Any] | None = None
        self._objects_cached_at = -1e9
        self._lock = asyncio.Lock()
        self._last_states: dict[str, str] = {}

    # ----------------------------------------------------------- the units

    async def _refresh_units(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for spec in self.units:
            rc, stdout, stderr = await self.runner(
                ["show", spec["unit"], "--property=" + ",".join(SHOW_PROPERTIES)]
            )
            properties = parse_show(stdout) if rc == 0 else {}
            entry: dict[str, Any] = {
                "name": spec["name"],
                "unit": spec["unit"],
                "state": unit_state(properties),
                "load_state": properties.get("LoadState"),
                "active_state": properties.get("ActiveState"),
                "sub_state": properties.get("SubState"),
                "enabled": properties.get("UnitFileState"),
                "result": properties.get("Result"),
                "main_pid": _int(properties.get("MainPID")),
                "restarts": _int(properties.get("NRestarts")),
                "since": properties.get("ActiveEnterTimestamp") or None,
                "systemctl_rc": rc,
                "systemctl_error": (stderr.strip() or None) if rc else None,
                "health": None,
            }
            if spec["url"]:
                entry["health"] = await self.prober(spec["url"])
            out.append(entry)
        return out

    async def _refresh_engines(self) -> list[dict[str, Any]]:
        """One `/health` per engine, concurrently, so a dead one costs one
        timeout and not four in a row."""
        async def one(spec: dict[str, Any]) -> dict[str, Any]:
            url = health_url(spec["url"])
            return {"name": spec["name"], "host": urlsplit(url).netloc, "url": url,
                    "health": await self.prober(url)}
        return list(await asyncio.gather(*(one(e) for e in self.engines)))

    async def units_health(self, *, force: bool = False) -> list[dict[str, Any]]:
        now = self.clock()
        if not force and self._cache is not None and now - self._cached_at < self.ttl_s:
            return self._cache
        async with self._lock:
            now = self.clock()
            if not force and self._cache is not None and now - self._cached_at < self.ttl_s:
                return self._cache
            try:
                self._cache = await self._refresh_units()
                self._engines_cache = await self._refresh_engines()
            except Exception:
                log.exception("console: refreshing the unit health failed")
                self._cache = self._cache or []
            self._cached_at = self.clock()
            return self._cache

    # ------------------------------------------------------- the whole object

    async def health(self, *, force: bool = False) -> dict[str, Any]:
        units = await self.units_health(force=force)
        brain_health: dict[str, Any] = {}
        if self.brain is not None:
            #: BRIEF 526: the store reads inside `brain.health()` (the last
            #: bid) are AWAITED here first, then `health()` publishes what
            #: they kept, reading nothing on the loop.
            refresh = getattr(self.brain, "refresh_social_store_health", None)
            #: BRIEF 798b (2): `health_off_the_loop`'s first pass makes them.
            if refresh is not None and not callable(
                    getattr(self.brain, "health_off_the_loop", None)):
                with contextlib.suppress(Exception):
                    await refresh()
            #: BRIEF 798b (2): its store reads on a worker thread, the live
            #: state copied on the loop with no I/O (`health_off_the_loop`).
            off = getattr(self.brain, "health_off_the_loop", None)
            with contextlib.suppress(Exception):
                brain_health = (await off() if callable(off) else self.brain.health())
        #: BRIEF 490 (1): the console's own store reads off the loop -- the
        #: store block (`state.session_id`, `schema_version`, a PRAGMA) and
        #: perception's (the camera outage pair, the newest `tick_summary`).
        #: BRIEF 798b (2): `brain.health()` above no longer reads on the loop:
        #: its snapshot is taken there from reads made on a worker thread.
        store = await asyncio.to_thread(self._store_health)
        perception = await asyncio.to_thread(self._perception_health)
        obj = {
            "ts": _utcnow(),
            "status": brain_health.get("status", "unknown"),
            "uptime_s": round(self.clock() - self.started_at, 3),
            "versions": self._versions(brain_health, store),
            "brain": brain_health,
            "units": units,
            "engines": list(self._engines_cache),
            # Task 119 Part D: where a cloned voice goes. Its PRESENCE is what
            # the console's upload form waits for: a brain without Part D
            # wrote clones on this box, where nothing reads them.
            "voice_clone": self._voice_clone(),
            "store": store,
            # The contract's own field name, and the shape of task 12 Part D:
            # `{credentials, integrations}` with no value of any key rendered.
            "integrations": brain_health.get(HEALTH_INTEGRATIONS),
            "tools": brain_health.get(HEALTH_TOOLS),
            "prefix": {
                "tokens": brain_health.get(HEALTH_PREFIX_TOKENS),
                "block": brain_health.get(HEALTH_PREFIX_BLOCK),
                "tools": brain_health.get(HEALTH_PREFIX_TOOLS),
                "warm": brain_health.get(HEALTH_PREFIX_WARM),
                "realign": brain_health.get(HEALTH_REALIGN),
                "prelude": brain_health.get(HEALTH_PRELUDE),
                "rewarm": brain_health.get(HEALTH_REWARM),
            },
            "gates": brain_health.get(HEALTH_GATES),
            # Task 14 Part D: the mind, lifted to the top level beside the
            # other brain sub-blocks the console reads, so `mind.hold` -- the
            # 6.1 yield valve's {active, since, reason, held_count} -- is one
            # key deep in `GET /api/health` and not two. Same object as
            # `brain.mind`; nothing is copied or reshaped.
            "mind": brain_health.get("mind"),
            "decode_pacing": brain_health.get("decode_pacing"),
            "recall": brain_health.get(HEALTH_RECALL),
            "voice": brain_health.get("voice"),
            "perception": perception,
            # Task 34: what the Pi pulled. `brain/console/pulls.py` has the
            # whole argument; the short version is that the listener runs
            # `access_log=False`, so without this there is no row anywhere
            # saying whether the reverse channel was ever reached.
            "pulls": self._pulls_health(),
            "events": self.bus.health() if self.bus is not None else None,
        }
        self._maybe_publish(obj, units, store)
        return obj

    def _pulls_health(self) -> dict[str, Any] | None:
        """The counters, and the once-a-minute sample they are flushed by.

        Reading `/api/health` is one of the two things that can trigger a
        flush (a pull is the other), which is deliberate and costs nothing: the
        flush writes only when a minute has passed AND a counter moved, so a
        console left open on an idle brain writes no rows at all.
        """
        if self.pulls is None:
            return None
        with contextlib.suppress(Exception):
            self.pulls.maybe_flush()
        with contextlib.suppress(Exception):
            return self.pulls.snapshot()
        return None  # pragma: no cover - snapshot() touches nothing that raises

    def _versions(self, brain_health: dict[str, Any], store: dict[str, Any]) -> dict[str, Any]:
        from .. import __version__

        return {
            "brain": brain_health.get("version", __version__),
            "python": platform.python_version(),
            "schema": store.get("schema_version"),
            "console_api": 1,
        }

    def _voice_clone(self) -> dict[str, Any]:
        from .voice import VOICES_PATH, tts_target

        base, key = tts_target(self.brain)
        return {"forwards_to": (base + VOICES_PATH) if base else None, "keyed": bool(key)}

    def _store_health(self) -> dict[str, Any]:
        store = self.store if self.store is not None else getattr(self.brain, "store", None)
        if store is None:
            return {"open": False, "path": None, "schema_version": None}
        out: dict[str, Any] = {"open": True}
        with contextlib.suppress(Exception):
            out["path"] = str(store.path)
        with contextlib.suppress(Exception):
            out["schema_version"] = store.schema_version
        with contextlib.suppress(Exception):
            out["session_id"] = store.current_session_id()
        with contextlib.suppress(Exception):
            out["tables"] = list(store.tables)
        with contextlib.suppress(Exception):
            out["journal_mode"] = store.pragma("journal_mode")
        with contextlib.suppress(Exception):
            path = out.get("path")
            out["bytes"] = os.path.getsize(path) if path else None
        socket = getattr(self.brain, "store_server", None)
        out["socket"] = str(socket.path) if socket is not None else None
        # Task 39 Part F.1: the socket's counters, not only its path. A bound
        # socket that is refusing every line its only client sends reads as
        # healthy on a path alone -- which is what it did for a day and a half.
        with contextlib.suppress(Exception):
            out["socket_server"] = socket.snapshot() if socket is not None else None
        return out

    def _perception_health(self) -> dict[str, Any]:
        """The socket is the store's; perception is its only client.

        CORRECTED 2026-09-25 (task 111 A.2). The Phase 4 sentence below --
        "`perception/` holds one empty `__init__.py` in this phase, so there
        is nothing to be reachable ... no perception process is expected yet"
        -- was true when this was written and has been false since task 31
        (2026-09-12). Perception is a real package on its own venv, running
        as its own `--user` unit (`deploy/perception.service`), and it has
        written **140,225** ledger rows under `source='perception'`
        (2026-09-11T23:56:34.817Z -> 2026-09-25T19:54:38.797Z, read-only
        count taken for task 111) including its `tick_started` process rows.

        `available` STAYS FALSE AND THE KEY STILL MEANS WHAT IT SAID: the
        brain never imports perception (`console/api.py:206-232` argues the
        separation) and has no reachability probe for it, so this endpoint
        cannot answer "is perception up". What changes is the `reason`, which
        said no such process exists and now says where its health IS read --
        the rows it writes into this store. Adding perception to `UNITS` (a
        `systemctl` read and a probe) is the real fix and is a restart, so it
        is not taken here.
        """
        socket = getattr(self.brain, "store_server", None)
        return {
            "available": False,
            "reason": ("perception runs as its own unit (perception.service) on its own "
                       "venv and writes to this store socket; the brain never imports "
                       "it, so its health is read from the rows it writes to the store "
                       "(source 'perception'), not from this endpoint"),
            "store_socket": str(socket.path) if socket is not None else None,
            "store_socket_up": socket is not None,
            #: TASK 151 STEP 4. NESTED INSIDE THIS BLOCK DELIBERATELY: a new
            #: TOP-LEVEL `/health` key must be declared in
            #: `brain/row_keys.py:HEALTH_WRITES` and is asserted EQUAL there,
            #: and this is not a key of `Brain.health()` at all -- it is this
            #: endpoint's own, read off a row, exactly as the `reason` above
            #: says perception's health is read.
            "objects": self._object_counters(),
            #: BRIEF 272 STEP 2: WHETHER THE CAMERA IS BLIND RIGHT NOW, AND
            #: SINCE WHEN. Nested here for the same reason `objects` is -- it
            #: is this endpoint's own key read off perception's rows, not a key
            #: of `Brain.health()`, so `HEALTH_WRITES` is untouched (that
            #: equality is over the BRAIN's `/health` route, a different
            #: surface from this one).
            #:
            #: It sits under `perception` and not at the top level because it
            #: IS perception's reading: the `reason` above says perception's
            #: health is read from the rows it writes, and this is the one row
            #: pair that says whether the eye is open. On 2026-10-23 the
            #: camera's fault stood from 22:57:25.524Z to 04:59:42.437Z and
            #: `/api/health` said nothing
            #: about it; the 20-key curated summary carried `available: false`
            #: and a reason, and a human reading this endpoint had no way to
            #: learn the camera had been faulted for six hours.
            #:
            #: NOT CACHED, deliberately, where `objects` above is. The block
            #: carries `fault_row_age_s` -- an age computed at read time -- and
            #: a cached age is a wrong age. The cost is two index seeks on
            #: `ledger_source_event_id` (`camera_fault` limit 1,
            #: `camera_recovered` limit 500 against 39 rows all-time), which is
            #: the same read `_object_counters` measured at 0.24 ms.
            "camera": self._camera_outage(),
        }

    def _camera_outage(self) -> dict[str, Any]:
        """`perception_views.camera_outage` off this console's store.

        ONE IMPLEMENTATION, CALLED TWICE. `/api/perception/room` carries the
        same block under `camera.outage` by calling the same function. Two
        surfaces computing one outage two ways is how they come to disagree
        about whether the robot can see, and the rule has two terms and three
        rejected alternatives -- it is not a thing to spell twice.

        EVERY FAILURE IS A REASON AND NOT A ZERO, the discipline
        `_object_counters` states at length: no store and a read that raises
        are distinct states, and neither of them is "the camera is well".
        """
        from .perception_views import camera_outage

        store = self.store if self.store is not None else getattr(self.brain, "store", None)
        if store is None or not callable(getattr(store, "query", None)):
            return {"state": None,
                    "reason": "no store with a query is attached to this console"}
        missing: list[str] = []
        try:
            out = camera_outage(store, missing=missing)
        except Exception:  # noqa: BLE001 -- a read that fails is a reason
            log.warning("console: the camera outage pair could not be read",
                        exc_info=True)
            return {"state": None, "reason": "the ledger could not be read"}
        if missing:
            out = {**out, "missing": missing}
        return out

    def _object_counters(self) -> dict[str, Any]:
        """`stage_counters.objects` off perception's newest `tick_summary` row.

        TASK 151 STEP 4 -- WHERE THE RE-MINT COUNTER SURFACES, AND WHY IT IS A
        ROW READ AND NOT A PROBE. The brain does not import perception and has
        no reachability probe for it (`_perception_health`'s `reason`), so the
        only live reading of a perception counter available here is the row
        perception already writes once a minute. `tick.stage_counters` collects
        every stage's `counters` dict onto `tick_summary`, which is why nothing
        in perception had to be plumbed for this surface.

        **EVERY FAILURE IS A REASON AND NOT A ZERO.** A missing store, a ledger
        that will not read, no `tick_summary` row yet, a row with no `objects`
        counters, and a perception process that predates this counter are five
        distinct states and NONE of them is "no re-mints happened". They each
        leave `re_mints` None and name themselves in `reason`, because a
        counter that reads 0 when it was never measured is the false-ZERO fault
        (CLAUDE.md), and this counter exists to be believed.

        `ts` is the row's own timestamp, so a reader can tell a live number
        from one left behind by a perception process that died an hour ago.
        """
        from .perception_views import PERCEPTION_SOURCE

        now = self.clock()
        if (self._objects_cache is not None
                and now - self._objects_cached_at < PERCEPTION_COUNTERS_TTL_S):
            return self._objects_cache
        out: dict[str, Any] = {
            OBJECT_RE_MINTS: None,
            OBJECT_RE_MINTS_REHYDRATED: None,
            "ts": None,
            "read_from": (f"the newest `ledger` row with source "
                          f"'{PERCEPTION_SOURCE}' and event '{TICK_SUMMARY}', "
                          f"`{TICK_STAGE_COUNTERS}.{TICK_STAGE_OBJECTS}`"),
            "reason": None,
        }
        store = self.store if self.store is not None else getattr(self.brain, "store", None)
        query = getattr(store, "query", None)
        if store is None or not callable(query):
            out["reason"] = "no store with a query is attached to this console"
            self._objects_cache, self._objects_cached_at = out, now
            return out
        try:
            #: **`event` IS A QUERYABLE COLUMN ON `ledger` AND THE INDEX IS
            #: BUILT FOR EXACTLY THIS READ.** Migration 0016 added
            #: `ledger_source_event_id ON ledger (source,
            #: json_extract(json, '$.event'), id DESC)` -- an EXPRESSION index
            #: -- and `store.py:_EXPR_COLUMNS` maps the `event` key to that
            #: same `json_extract`, so this predicate, the index and the
            #: `ORDER BY id DESC` are one thing and the row comes back off a
            #: three-column index seek.
            #:
            #: THIS WAS WRITTEN AS A `LIKE` OVER THE `json` TEXT FIRST, AND THE
            #: COMMENT HERE SAID THE EVENT NAME "LIVES INSIDE THE json TEXT, SO
            #: THE EVENT HALF IS A LIKE". A `LIKE` over the text cannot use an
            #: expression index, so the predicate filtered on `source` alone
            #: and sorted a temp B-tree over every perception row in the store:
            #: measured on the live store (1,621,678 ledger rows, gx10-1)
            #: **3838.61 ms against 0.24 ms, the same returned id -- 16,000x**,
            #: growing with a table that never prunes. The two forms return the
            #: SAME ANSWER, which is why no value-asserting test could catch it
            #: and why `tests/rules/test_perception_part_d.py` pins the QUERY
            #: PLAN of the statement this line issues instead.
            rows = query("ledger",
                         {"source": PERCEPTION_SOURCE, "event": TICK_SUMMARY},
                         "id desc", 1)
        except Exception:  # noqa: BLE001 -- a read that fails is a reason
            log.warning("console: the perception object counters could not be read",
                        exc_info=True)
            out["reason"] = "the ledger could not be read"
            self._objects_cache, self._objects_cached_at = out, now
            return out
        row = dict(rows[0]) if rows else None
        if row is None:
            out["reason"] = (f"no '{TICK_SUMMARY}' row from perception in this "
                             f"store yet")
            self._objects_cache, self._objects_cached_at = out, now
            return out
        out["ts"] = row.get("ts")
        payload = row.get("json")
        counters = None
        if isinstance(payload, dict):
            stages = payload.get(TICK_STAGE_COUNTERS)
            if isinstance(stages, dict):
                counters = stages.get(TICK_STAGE_OBJECTS)
        if not isinstance(counters, dict):
            out["reason"] = (f"that row carries no "
                             f"`{TICK_STAGE_COUNTERS}.{TICK_STAGE_OBJECTS}`")
        elif OBJECT_RE_MINTS not in counters:
            out["reason"] = (f"that row's `{TICK_STAGE_OBJECTS}` counters have "
                             f"no `{OBJECT_RE_MINTS}`: the perception process "
                             f"that wrote it predates task 151 step 4")
        else:
            out[OBJECT_RE_MINTS] = counters[OBJECT_RE_MINTS]
            #: The rehydration subset, beside the total. Absent on a process
            #: that carries the total and not this one, and `None` then rather
            #: than 0 for the same reason as everything else in this block.
            out[OBJECT_RE_MINTS_REHYDRATED] = counters.get(
                OBJECT_RE_MINTS_REHYDRATED)
        self._objects_cache, self._objects_cached_at = out, now
        return out

    def _maybe_publish(
        self, obj: dict[str, Any], units: list[dict[str, Any]], store: dict[str, Any]
    ) -> None:
        if self.bus is None:
            return
        states = {f"unit.{u['name']}": str(u.get("state")) for u in units}
        states["brain"] = str(obj.get("status"))
        states["store"] = "open" if store.get("open") else "closed"
        if states != self._last_states:
            changed = sorted(
                k for k in set(states) | set(self._last_states)
                if states.get(k) != self._last_states.get(k)
            )
            self._last_states = states
            with contextlib.suppress(Exception):
                self.bus.publish("health", {"changed": changed, "health": obj})


def _int(value: str | None) -> int | None:
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None


__all__ = [
    "PROBE_TIMEOUT_S",
    "SHOW_PROPERTIES",
    "SYSTEMCTL_TIMEOUT_S",
    "TTL_S",
    "ENGINES",
    "UNITS",
    "engines_from",
    "health_url",
    "HealthMonitor",
    "parse_show",
    "probe_http",
    "run_systemctl",
    "unit_state",
]
