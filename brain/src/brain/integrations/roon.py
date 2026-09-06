"""Roon: a TCP reachability probe against the core, and `roon_status` only.

Task 12 Part D.2: "probe against a Roon core address knob (`ROON_CORE` in
integrations.env, absent → same stub path); family stubbed to `roon_status`
only." The transport control family is its own slice, and
`docs/rules/tools.md` section 6 says why the wrapper it replaces cannot come
across: RRRobot's `roon` tool is `bash {ws}/skills/roon/scripts/roon.sh <args>`
with a free-form argv (`wrappers.py:102-103`), which is exactly the shape T6
removes.

**Why TCP and not HTTP.** Roon's core speaks its own WebSocket protocol to
extensions on port 9330 and has no unauthenticated HTTP liveness endpoint; the
`roonapi` client RRRobot used needs a paired extension token to say anything at
all (`workspace-engines/skills/roon/scripts/roon_cli.py:36`, `81`). Pairing is
that later slice's problem. What this slice needs is the plan's word:
*reachability*. A TCP connect to the core's port answers it exactly -- the core
is on the LAN and listening, or it is not -- with no credential, no library and
no state.

`ROON_CORE` is `host` or `host:port`; the port defaults to 9330.

`roon_status` is a stub in the honest sense: it is a real tool that returns
what this integration actually knows (the core address, that it answered, when
that started) and says plainly that transport control is not here yet. It is
registered only while the core answers, so the model never sees it during an
outage -- which is the whole mechanism (`REWRITE-PLAN.md:494-498`), and the
sentence the Self block prints instead is the brief's own example.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import Mapping
from typing import Any

from ..tools import Tool, ToolContext
from .base import PROBE_TIMEOUT_S, Integration, IntegrationStatus, ProbeOutcome, sanitize_error
from .secrets import IntegrationEnv

log = logging.getLogger("brain.integrations.roon")

NAME = "roon"
FAMILY = "roon"

#: The brief's own wording, and `REWRITE-PLAN.md:497-498`: "The model sees
#: 'music control unavailable' as a fact, not an error."
UNAVAILABLE_LINE = "Music control is unavailable: the Roon core is not answering."

#: Roon's extension broker port. The core also listens on 9100/9200 for its
#: own clients; 9330 is the one an extension dials, so it is the one whose
#: silence means "no extension will connect either".
DEFAULT_PORT = 9330


def split_core(value: str, *, default_port: int = DEFAULT_PORT) -> tuple[str, int]:
    """`host`, `host:port` or `roon://host:port` to `(host, port)`."""
    text = value.strip()
    if "://" in text:
        text = text.split("://", 1)[1]
    text = text.split("/", 1)[0]
    if text.startswith("["):  # a bare IPv6 literal, maybe with a port
        host, _, rest = text[1:].partition("]")
        port = rest.lstrip(":")
        return host, int(port) if port.isdigit() else default_port
    host, _, port = text.rpartition(":")
    if not host or not port.isdigit():
        return text, default_port
    return host, int(port)


class RoonProbe:
    """One TCP connect to the core, with a timeout, and nothing else."""

    def __init__(self, host: str, port: int = DEFAULT_PORT,
                 *, timeout_s: float = PROBE_TIMEOUT_S, connect: Any = None) -> None:
        self.host = host
        self.port = port
        self.timeout_s = timeout_s
        #: The test seam: a callable with `asyncio.open_connection`'s signature.
        self._connect = connect or asyncio.open_connection

    @property
    def address(self) -> str:
        return f"{self.host}:{self.port}"

    async def __call__(self) -> ProbeOutcome:
        try:
            reader, writer = await asyncio.wait_for(
                self._connect(self.host, self.port), self.timeout_s
            )
        except TimeoutError:
            return ProbeOutcome.down(
                f"no answer from {self.address} in {self.timeout_s:g} s",
                detail=f"{self.address} did not answer",
            )
        except (OSError, asyncio.CancelledError) as exc:
            if isinstance(exc, asyncio.CancelledError):
                raise
            return ProbeOutcome.down(
                f"{type(exc).__name__}: {exc}", detail=f"{self.address} is unreachable"
            )
        try:
            writer.close()
            with contextlib.suppress(Exception):
                await writer.wait_closed()
        except Exception:  # noqa: BLE001 - closing a probe socket is not news
            log.debug("roon: closing the probe socket failed", exc_info=True)
        del reader
        return ProbeOutcome.reachable(f"{self.address} answered")


def build_family(status: IntegrationStatus, address: str) -> list[Tool]:
    """`roon_status`, and nothing else this slice."""

    async def roon_status(args: Mapping[str, Any], ctx: ToolContext) -> Any:
        return {
            "ok": True,
            "core": address,
            "reachable": bool(status.reachable),
            "since": status.since,
            "detail": status.detail,
            "note": (
                "The Roon core is reachable. Transport control -- what is "
                "playing, play, pause, skip, volume, zones -- is not built yet; "
                "say so rather than pretending to have done it."
            ),
        }

    return [
        Tool(
            name="roon_status",
            description=(
                "Check the music system (Roon). Returns whether the core is "
                "reachable and from when. It cannot play, pause or change "
                "anything yet."
            ),
            parameters={"type": "object", "properties": {}, "additionalProperties": False},
            executor=roon_status,
            timeout_s=2.0,
            family=FAMILY,
            read_only=True,
        )
    ]


def build(
    env: IntegrationEnv,
    *,
    timeout_s: float = PROBE_TIMEOUT_S,
    connect: Any = None,
) -> Integration:
    """The integration, real or address-less."""
    core = env.get("ROON_CORE")
    if not core:

        async def absent() -> ProbeOutcome:
            return ProbeOutcome(
                ok=False,
                detail=f"ROON_CORE missing from {env.path}",
                error="core address absent",
            )

        return Integration(
            name=NAME, probe=absent, families={}, unavailable_line=UNAVAILABLE_LINE
        )

    host, port = split_core(core)
    probe = RoonProbe(host, port, timeout_s=timeout_s, connect=connect)
    integration = Integration(
        name=NAME,
        probe=probe,
        unavailable_line=UNAVAILABLE_LINE,
    )
    integration.families = {
        FAMILY: lambda: build_family(integration.status, probe.address)
    }
    integration.status.family = FAMILY
    log.info("integrations: roon core at %s", sanitize_error(probe.address))
    return integration


__all__ = [
    "DEFAULT_PORT",
    "FAMILY",
    "NAME",
    "UNAVAILABLE_LINE",
    "RoonProbe",
    "build",
    "build_family",
    "split_core",
]
