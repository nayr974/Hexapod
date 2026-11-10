"""The common shape: one probe, one backoff, one status row, one family.

`REWRITE-PLAN.md:494-498` is the whole specification:

> Integrations are one module each (`roon`, `home_assistant`, `briefing`)
> behind a common shape: a reachability probe with backoff, a tool family
> that is registered only while reachable, and a status row the console and
> the self block can read. The model sees "music control unavailable" as a
> fact, not an error.

`docs/rules/archive/tools-rrrobot-2026-09-06.md` T9 is why the withdraw half matters: RRRobot's
registry only ever adds, so an unreachable integration is discovered *by the model*,
one tool call at a time. Commit `0171643` (2026-06-21) is the recorded cost --
a clean-failing `briefing` tool cost "~a dozen tool calls" of improvisation
before the model gave up. Here the family is not on the request at all while
the thing behind it is down, and the Self block says so in one sentence.

Four pieces:

* `ProbeOutcome` -- what one probe says. Three states, not two: reachable,
  unreachable, and **unconfigured**, which is not an error (the briefing with
  no sources is the case the brief names).
* `Backoff` -- the state machine. 10 s to 600 s, doubling per consecutive
  failure, reset to the floor on success. A pure object with no clock in it,
  so `tests/rules/test_integrations.py` can walk the whole sequence.
* `Integration` -- the definition: `(name, probe, families, status)` plus the
  sentence the Self block prints when it is down. The wording lives here and
  not in `brain/context/blocks.py`, so a new integration brings its own line.
* `IntegrationRunner` -- one probe executed: the transition, the registry
  mutation, the `state.integration.<name>` row, the `ledger` row. It never
  raises, on the same argument as `ToolRegistry.execute`: an integration that
  is down is a fact, and a fact must not be able to kill the job that found it.

The row is written **only when it changes**. Two reasons. A healthy
integration is probed every `HEALTHY_INTERVAL_S` (600 s; it was the brief's
10 s retry floor until 2026-10-14), and a `state` write on every probe would
fire the rendered-view hook (`brain/context/views.py`, `VIEW_TABLES =
("state", "entities")`) on every probe of every integration for no new
information. And `since` only means anything if the row's `updated_at`
is the moment the state changed. Liveness of the *probe* is the `jobs` row the
scheduler keeps, not this row.
"""

from __future__ import annotations

import asyncio
import dataclasses
import datetime as _dt
import logging
import re
from collections.abc import Awaitable, Callable, Mapping, Sequence
from typing import Any

from ..tools import Tool

log = logging.getLogger("brain.integrations")

#: The `writer` on every row this package writes.
WRITER = "brain.integrations"

#: `state` keys are `integration.<name>` (`docs/contracts/store.md`).
STATE_PREFIX = "integration."

#: The backoff LADDER's floor and ceiling. Task 12 Part D: "exponential
#: backoff between 10 s and 10 min ... reset to 10 s on success."
#:
#: **THE FLOOR IS NOT THE HEALTHY POLL, AND IT WAS UNTIL 2026-10-14.** "Reset
#: to 10 s on success" was implemented as re-arming the next probe at 10 s, so
#: a WORKING integration was probed every ten seconds -- about 8,400 GETs a day
#: to cbc.ca for the briefing, while a BROKEN one waited 600 s. The ladder was
#: upside down with respect to the thing being probed: the fast retry belongs
#: to the failure, which is recovering, and the slow poll to the success, which
#: is only being watched (gx10-1 read it live, task 172's window). So the floor
#: is now the floor of the RETRY ladder and `HEALTHY_INTERVAL_S` is what a
#: reachable integration waits.
MIN_INTERVAL_S = 10.0
MAX_INTERVAL_S = 600.0
BACKOFF_FACTOR = 2.0

#: What a REACHABLE integration waits before its next liveness probe. The
#: ladder's ceiling, deliberately the same number rather than a fourth knob: a
#: healthy poll and a maxed-out retry are asking the same question at the same
#: rate, and every knob in this file has a polarity somebody can get backwards
#: (CLAUDE.md's `_flag` denylist entry). The cost of the slower poll is named
#: rather than hidden: a service that comes back is noticed up to 600 s later,
#: so its tool family registers up to 600 s later, which is why
#: `/health.integrations.<name>.next_probe_s` exists.
HEALTHY_INTERVAL_S = MAX_INTERVAL_S

#: How long after start the first probe runs. Not zero: "Integrations must not
#: block startup: the first probe runs shortly after start on the scheduler,
#: not inline." Not long either -- until the first probe lands, the console has
#: no reachability for the integration and the Self block says nothing about it.
FIRST_PROBE_S = 2.0

#: Successive integrations are staggered by this much, so three probes do not
#: leave the box in the same millisecond on every cycle. Deterministic (it is
#: the definition order), which is why there is no random jitter by default.
STAGGER_S = 0.5

#: A probe's own budget. It is well inside the job's `wall_cap_s`, so the
#: scheduler's cap is a backstop for a hung socket and never the normal path.
PROBE_TIMEOUT_S = 5.0

#: `last_error` is truncated to this. A stack of nested exception text on the
#: model's Self block is worse than a short sentence.
ERROR_CHARS = 200


def utc_iso(when: _dt.datetime) -> str:
    """UTC ISO 8601 with milliseconds -- `docs/contracts/console-api.md`."""
    return when.astimezone(_dt.UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


#: Everything from a `?` to the end of a URL-ish token. A Home Assistant long
#: lived token rides an `Authorization` header, but a Roon or briefing URL can
#: carry a key in its query and an `httpx` error message quotes the URL it
#: failed on, verbatim, query and all.
_QUERY = re.compile(r"(?P<url>[a-zA-Z][a-zA-Z0-9+.-]*://[^\s'\"]*?)\?[^\s'\"]*")
#: `user:password@host` in a URL.
_USERINFO = re.compile(r"(://)[^/\s:@'\"]+:[^/\s@'\"]*@")
#: `token=...`, `api_key=...`, `Bearer ...`, anywhere in the text. The same
#: shapes `brain.app.mask_secrets` masks on the logging side; this one runs on
#: the way *into* the store, because a `state` row is not a log line and the
#: log filter never sees it.
_ASSIGNED = re.compile(
    r"(?i)(?<![\w-])([\w.-]*(?:token|api[_-]?key|apikey|password|passwd|secret"
    r"|credential)[\w.-]*)\s*[=:]\s*\S+"
)
_BEARER = re.compile(r"(?i)\bBearer\s+\S+")

MASKED = "<masked>"


def sanitize_error(message: object, *, limit: int = ERROR_CHARS) -> str:
    """A probe failure as text that is safe to store, render and speak.

    The rule from the brief: "`last_error` must never contain a token or a URL
    query". Nothing here is allowed to trust the caller: an `httpx` exception
    message carries the request URL, a `ConnectionRefusedError` carries the
    address, and either could have been built from a configured URL with a key
    in its query string. So the query goes, the userinfo goes, and any
    `token=` / `Bearer` shape goes, before the length cap.
    """
    text = " ".join(str(message).split())
    text = _QUERY.sub(lambda m: m.group("url") + "?" + MASKED, text)
    text = _USERINFO.sub(r"\1" + MASKED + "@", text)
    text = _ASSIGNED.sub(lambda m: m.group(1) + "=" + MASKED, text)
    text = _BEARER.sub("Bearer " + MASKED, text)
    if len(text) > limit:
        text = text[: limit - 1].rstrip() + "…"
    return text


# ------------------------------------------------------------------ outcomes


@dataclasses.dataclass(frozen=True, slots=True)
class ProbeOutcome:
    """What one probe found. Build it with `reachable`, `down` or `absent`."""

    ok: bool
    #: One line for the console and the `detail` column: what answered, or what
    #: is missing. Never a secret; `sanitize_error` runs over it too.
    detail: str = ""
    #: `None` on success, and on the *unconfigured* path -- the briefing with
    #: no sources is "not an error", so it has no `last_error`.
    error: str | None = None
    #: True when the integration has nothing to probe: no credentials, no core
    #: address, no sources. Not a failure of the thing; a failure to have one.
    unconfigured: bool = False

    @classmethod
    def reachable(cls, detail: str = "") -> ProbeOutcome:
        return cls(ok=True, detail=sanitize_error(detail, limit=ERROR_CHARS))

    @classmethod
    def down(cls, error: object, detail: str = "") -> ProbeOutcome:
        clean = sanitize_error(error)
        return cls(ok=False, detail=sanitize_error(detail or clean), error=clean)

    @classmethod
    def absent(cls, detail: str) -> ProbeOutcome:
        """Unreachable, no error: there is nothing configured to reach."""
        return cls(ok=False, detail=sanitize_error(detail), error=None, unconfigured=True)


@dataclasses.dataclass
class IntegrationStatus:
    """The live status, and the `state.integration.<name>` row it renders to.

    `reachable is None` is "never probed", which is the state between the
    brain starting and the first probe landing. It writes no row and shows no
    Self line: the brain does not claim music is unavailable before it has
    looked.
    """

    name: str
    reachable: bool | None = None
    since: str | None = None
    last_error: str | None = None
    detail: str = ""
    line: str = ""
    family: str | None = None
    probes: int = 0
    failures: int = 0
    #: Not part of the row. What the backoff will wait before the next probe,
    #: for `/health` and the console.
    next_probe_s: float = MIN_INTERVAL_S

    def row(self) -> dict[str, Any]:
        """The `state` row payload. Frozen in `docs/contracts/store.md`."""
        return {
            "name": self.name,
            "reachable": bool(self.reachable),
            "since": self.since,
            "last_error": self.last_error,
            "detail": self.detail,
            "line": self.line,
            "family": self.family,
        }

    def event(self) -> dict[str, Any]:
        """The console API's `integration` SSE payload plus what it costs
        nothing to add (`docs/contracts/console-api.md`, Event stream).

        `reachable` is `null` -- not `false` -- until the first probe lands, a
        couple of seconds after start. There is no `state` row in that window
        either: the brain does not claim the music is down before it looked.
        """
        return {
            "name": self.name,
            "reachable": self.reachable,
            "detail": self.detail,
            "since": self.since,
            "last_error": self.last_error,
        }

    def health(self) -> dict[str, Any]:
        """`GET /api/health`: "integrations' reachability"."""
        return {
            **self.event(),
            "family": self.family,
            "registered": bool(self.reachable) and self.family is not None,
            "probes": self.probes,
            "failures": self.failures,
            "next_probe_s": round(self.next_probe_s, 1),
        }


# ------------------------------------------------------------------- backoff


class Backoff:
    """10 s, 20, 40 ... capped at 600 while failing; `healthy` when it works.

    The delay returned by `failure()` is the one that *precedes* the next
    probe, so the first failure waits the floor and the doubling starts after
    it: 10, 20, 40, 80, 160, 320, 600, 600, ... A `jitter` fraction is
    supported and off by default -- the brief calls it optional, and the three
    integrations are already staggered by `STAGGER_S` at arming time, which is
    deterministic and therefore testable.

    **`success()` RETURNS THE HEALTHY INTERVAL AND RESETS THE LADDER**, which
    are two different numbers and were one until 2026-10-14. The ladder resets
    to `minimum`, so the next failure waits the floor and recovers fast; the
    PROBE is re-armed at `healthy` (the ceiling by default), so a working
    integration is watched rather than hammered. Before this, "reset to 10 s on
    success" armed the next probe at 10 s and the briefing's probe made about
    8,400 requests a day to cbc.ca while a broken integration waited 600 s
    (`MIN_INTERVAL_S`'s own comment carries the reading and who took it).

    `delay` therefore means "what the next FAILURE will wait", which is what it
    always meant; it is not what the next probe waits after a success, and the
    caller reads the returned value rather than the property for that.
    """

    def __init__(
        self,
        *,
        minimum: float = MIN_INTERVAL_S,
        maximum: float = MAX_INTERVAL_S,
        healthy: float | None = None,
        factor: float = BACKOFF_FACTOR,
        jitter: float = 0.0,
        rng: Any = None,
    ) -> None:
        if minimum <= 0 or maximum < minimum:
            raise ValueError(f"backoff bounds are wrong: {minimum} .. {maximum}")
        self.minimum = float(minimum)
        self.maximum = float(maximum)
        #: `None` means the ceiling, so a caller that passes only the two
        #: bounds gets the behaviour this class documents. A caller may ask for
        #: a faster healthy poll, and it is validated against the same floor as
        #: the ladder rather than left to a negative or a zero.
        self.healthy = self.maximum if healthy is None else float(healthy)
        if self.healthy <= 0:
            raise ValueError(f"the healthy interval must be positive: {self.healthy}")
        self.factor = float(factor)
        self.jitter = float(jitter)
        self._rng = rng
        self._delay = self.minimum
        self.consecutive_failures = 0

    @property
    def delay(self) -> float:
        """What the next probe will wait, before jitter."""
        return self._delay

    def success(self) -> float:
        """Reset the retry ladder to its floor; return the HEALTHY interval."""
        self.consecutive_failures = 0
        self._delay = self.minimum
        return self._jittered(self.healthy)

    def failure(self) -> float:
        self.consecutive_failures += 1
        wait = self._delay
        self._delay = min(self._delay * self.factor, self.maximum)
        return self._jittered(wait)

    def _jittered(self, wait: float) -> float:
        if not self.jitter:
            return wait
        rng = self._rng
        if rng is None:
            import random

            rng = self._rng = random.Random(0)
        return wait * (1.0 + self.jitter * (rng.random() * 2.0 - 1.0))


# --------------------------------------------------------------- definitions

#: A probe: no arguments, one outcome, and it is allowed to raise -- the runner
#: turns an exception into `ProbeOutcome.down`, so a module never has to.
Probe = Callable[[], Awaitable[ProbeOutcome]]

#: A family is built the first time it is registered, not at start: a family
#: whose integration is never reachable never constructs its tools.
FamilyFactory = Callable[[], Sequence[Tool]]


@dataclasses.dataclass
class Integration:
    """`Integration(name, probe, families, status)` -- the brief's shape.

    `families` maps a family name to the callable that builds its tools. It is
    a mapping and not one family because nothing in the shape says an
    integration owns exactly one, and because `ToolRegistry`'s whole mutation
    API is per family; the three here own one each.

    `unavailable_line` is the sentence the Self block prints while this is
    unreachable -- "music control is unavailable". It is here and not in
    `brain/context/blocks.py` because the block must not know what Roon is.
    """

    name: str
    probe: Probe
    families: Mapping[str, FamilyFactory] = dataclasses.field(default_factory=dict)
    status: IntegrationStatus | None = None
    unavailable_line: str = ""
    #: Closed at shutdown, if the module opened a client.
    aclose: Callable[[], Awaitable[None]] | None = None

    def __post_init__(self) -> None:
        if self.status is None:
            self.status = IntegrationStatus(
                name=self.name,
                family=next(iter(self.families), None),
                line=self.unavailable_line,
            )
        if not self.unavailable_line:
            self.unavailable_line = f"{self.name} is unavailable"
            self.status.line = self.unavailable_line


# ------------------------------------------------------------------- running


class IntegrationRunner:
    """One integration's probe, executed. Never raises for a failed probe.

    The transitions, in full:

    | before | probe | after |
    |---|---|---|
    | never probed | ok | families registered, row written `reachable: true` |
    | never probed | fails | row written `reachable: false`, no family |
    | reachable | ok | nothing written unless the detail changed |
    | reachable | fails | **families withdrawn**, row written, `ledger` row |
    | unreachable | ok | **families registered**, row written, `ledger` row |
    | unreachable | fails | row written only if `last_error` changed |

    "Registers the tool family on the first success and withdraws it on the
    first failure" is the transition, not the probe: a family is registered
    once and stays until a probe fails, and `ToolRegistry.withdraw_family` is
    safe mid-turn (`docs/rules/archive/tools-rrrobot-2026-09-06.md` T9) precisely so this can happen
    while the model is mid-answer.
    """

    def __init__(
        self,
        integration: Integration,
        *,
        registry: Any,
        store: Any = None,
        backoff: Backoff | None = None,
        clock: Callable[[], _dt.datetime] | None = None,
        writer: str = WRITER,
        logger: logging.Logger | None = None,
    ) -> None:
        self.integration = integration
        self.registry = registry
        self.store = store
        self.backoff = backoff or Backoff()
        self._clock = clock or (lambda: _dt.datetime.now(_dt.UTC))
        self.writer = writer
        self.log = logger or log
        self.registered = False
        self.next_probe_s = FIRST_PROBE_S

    # ------------------------------------------------------------- reading

    @property
    def name(self) -> str:
        return self.integration.name

    @property
    def status(self) -> IntegrationStatus:
        assert self.integration.status is not None  # set in __post_init__
        return self.integration.status

    @property
    def state_key(self) -> str:
        return STATE_PREFIX + self.name

    # -------------------------------------------------------------- probing

    async def probe_once(self) -> IntegrationStatus:
        """Run the probe, apply the transition, return the status.

        A probe that raises is a failed probe. A probe that is *cancelled* --
        the scheduler's wall-clock cap, or the brain shutting down -- is not:
        the backoff advances so the next attempt is not immediate, and the
        `CancelledError` is re-raised, because swallowing it would leave the
        job's row `running` and the task alive.
        """
        try:
            outcome = await self.integration.probe()
        except asyncio.CancelledError:
            self.next_probe_s = self.backoff.failure()
            self.status.next_probe_s = self.next_probe_s
            raise
        except Exception as exc:  # noqa: BLE001 - a down integration is a fact
            outcome = ProbeOutcome.down(f"{type(exc).__name__}: {exc}")
            self.log.debug("integration %s: probe raised", self.name, exc_info=True)
        return self.apply(outcome)

    def apply(self, outcome: ProbeOutcome) -> IntegrationStatus:
        """The transition, the registry mutation and the rows. Synchronous."""
        status = self.status
        was = status.reachable
        status.probes += 1
        if not outcome.ok:
            status.failures += 1

        if outcome.ok and not self.registered:
            self._register()
        elif not outcome.ok and self.registered:
            self._withdraw(outcome)

        changed = (
            was is not outcome.ok
            or status.detail != outcome.detail
            or status.last_error != outcome.error
        )
        now = utc_iso(self._clock())
        if was is not outcome.ok:
            status.since = now
        status.reachable = outcome.ok
        status.detail = outcome.detail
        status.last_error = outcome.error
        self.next_probe_s = self.backoff.success() if outcome.ok else self.backoff.failure()
        status.next_probe_s = self.next_probe_s

        if changed:
            self._write_state()
            if was is not outcome.ok:
                self._write_ledger(was)
                self.log.info(
                    "integration %s: %s (%s); next probe in %.0f s",
                    self.name,
                    "reachable" if outcome.ok else "unreachable",
                    outcome.detail or outcome.error or "-",
                    self.next_probe_s,
                )
            else:
                self.log.debug(
                    "integration %s: still %s (%s)",
                    self.name,
                    "reachable" if outcome.ok else "unreachable",
                    outcome.detail or outcome.error or "-",
                )
        return status

    # -------------------------------------------------------- the two halves

    def _register(self) -> None:
        for family, factory in self.integration.families.items():
            try:
                tools = list(factory())
            except Exception as exc:  # noqa: BLE001 - a family is not a start
                self.log.warning(
                    "integration %s: family %s could not be built (%s); "
                    "the integration is up but the tools are not",
                    self.name, family, exc,
                )
                continue
            try:
                self.registry.register_family(family, tools)
            except Exception as exc:  # noqa: BLE001
                self.log.warning(
                    "integration %s: family %s was refused by the registry (%s)",
                    self.name, family, exc,
                )
                continue
            self.registered = True

    def _withdraw(self, outcome: ProbeOutcome) -> None:
        for family in self.integration.families:
            try:
                self.registry.withdraw_family(family)
            except Exception:  # noqa: BLE001 - never worth the probe
                self.log.warning("integration %s: withdrawing %s failed",
                                 self.name, family, exc_info=True)
        self.registered = False
        self.log.info(
            "integration %s: family %s withdrawn (%s)",
            self.name,
            ", ".join(self.integration.families) or "-",
            outcome.error or outcome.detail or "unreachable",
        )

    # ---------------------------------------------------------------- rows

    def _write_state(self) -> None:
        if self.store is None:
            return
        try:
            self.store.set("state", self.state_key, {"json": self.status.row()},
                           writer=self.writer)
        except Exception:  # noqa: BLE001 - the probe is worth more than the row
            self.log.warning("integration %s: %s could not be written",
                             self.name, self.state_key, exc_info=True)

    def _write_ledger(self, was: bool | None) -> None:
        """One `ledger` row per *transition*, `source = "integration"`.

        The schema already allows the source (`brain/store/schema.sql:106-114`).
        Per transition and not per probe: a healthy integration probes six
        times a minute and `ledger` is never pruned (store contract rule 2).
        """
        if self.store is None:
            return
        payload = {
            "integration": self.name,
            "reachable": bool(self.status.reachable),
            "was": was,
            "detail": self.status.detail,
            "last_error": self.status.last_error,
            "family": self.status.family,
            "probes": self.status.probes,
            "at": self.status.since,
        }
        try:
            self.store.append("ledger", {"source": "integration", "json": payload},
                              writer=self.writer)
        except Exception:  # noqa: BLE001
            self.log.warning("integration %s: ledger append failed", self.name, exc_info=True)


__all__ = [
    "BACKOFF_FACTOR",
    "ERROR_CHARS",
    "FIRST_PROBE_S",
    "HEALTHY_INTERVAL_S",
    "MAX_INTERVAL_S",
    "MIN_INTERVAL_S",
    "PROBE_TIMEOUT_S",
    "STAGGER_S",
    "STATE_PREFIX",
    "WRITER",
    "Backoff",
    "FamilyFactory",
    "Integration",
    "IntegrationRunner",
    "IntegrationStatus",
    "Probe",
    "ProbeOutcome",
    "sanitize_error",
    "utc_iso",
]
