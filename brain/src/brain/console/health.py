"""`GET /api/health`: the brain, the five units, the store, perception, tools.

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
)
from .events import _utcnow

log = logging.getLogger("brain.console.health")

#: The cache window for the two expensive sources.
TTL_S = 3.0
#: One `systemctl --user show`, and one engine `/health` GET.
SYSTEMCTL_TIMEOUT_S = 2.0
PROBE_TIMEOUT_S = 1.5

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

#: The five units of `deploy/`, in start order, with the health endpoint each
#: one answers on loopback. `brain` is this process: its unit is named so the
#: console can show whether systemd thinks it is running, and its health body
#: comes from `Brain.health()` in-process rather than from an HTTP call to
#: itself.
UNITS: tuple[dict[str, Any], ...] = (
    {"name": "tier_a", "unit": "tier-a-vllm.service", "url": "http://127.0.0.1:8000/health"},
    {"name": "tier_b", "unit": "tier-b-vllm.service", "url": "http://127.0.0.1:8004/health"},
    {"name": "tts", "unit": "tts-qwen3-vc.service", "url": "http://127.0.0.1:8013/health"},
    {"name": "stt", "unit": "stt-nemo-speech.service", "url": "http://127.0.0.1:18801/health"},
    {"name": "brain", "unit": "brain.service", "url": None},
)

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
        self._cached_at = -1e9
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
            with contextlib.suppress(Exception):
                brain_health = self.brain.health()
        store = self._store_health()
        obj = {
            "ts": _utcnow(),
            "status": brain_health.get("status", "unknown"),
            "uptime_s": round(self.clock() - self.started_at, 3),
            "versions": self._versions(brain_health, store),
            "brain": brain_health,
            "units": units,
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
            "perception": self._perception_health(),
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
        }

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
    "UNITS",
    "HealthMonitor",
    "parse_show",
    "probe_http",
    "run_systemctl",
    "unit_state",
]
