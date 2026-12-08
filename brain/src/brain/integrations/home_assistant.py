"""Home Assistant: `GET /api/` as the probe, four typed tools as the family.

Task 12 Part D.1, and `docs/rules/archive/tools-rrrobot-2026-09-06.md` section 6 is what it
replaces. RRRobot's `home_assistant` tool is a *shell wrapper*: one parameter, `args`, a
free-form array of strings, handed straight to `bash {ws}/skills/home-assistant/ha.sh`
(`wrappers.py:69-75`, `84-85`). T6 records it as a discrepancy and the brief
removes it: "each a tool with a strict schema; no free-form service calls".

So the schemas here are closed. The four tools are:

| tool | HTTP | read-only |
|---|---|---|
| `ha_list_areas` | `POST /api/template`, a template **this module wrote** | yes |
| `ha_list_entities` | `GET /api/states`, filtered and capped | yes |
| `ha_get_state` | `GET /api/states/{entity_id}` | yes |
| `ha_call_service` | `POST /api/services/{domain}/{service}` | **no** |

Three properties hold across all four and are the point of the module:

* **The model never names an endpoint.** `domain` and `service` are enums,
  the `(domain, service)` pair is checked against `ALLOWED_SERVICES`, and
  `entity_id` must match `ENTITY_ID` *and* be in the domain the call named.
  There is no argument anywhere that reaches a URL path unvalidated.
* **The one free-form-looking call, `ha_list_areas`, takes no input at all.**
  Areas are not in Home Assistant's REST surface -- the area registry is a
  WebSocket API -- so the only way to answer "what rooms can you see" over
  REST is `POST /api/template` with a template that calls `areas()`. The
  template is a constant in this file. The model cannot supply one, and the
  tool takes no parameters, so nothing the model writes is ever rendered by
  Home Assistant's Jinja engine.
* **A failure is a result.** Every executor returns `{"ok": false, "error":
  ...}` rather than raising, which is `registry.py:7-8` ("Executors NEVER
  raise into the stream") and what makes an integration that goes down
  mid-turn survivable. The error text goes through `sanitize_error`, so a URL
  with a key in its query cannot reach the model, the store or a log line.

The token rides an `Authorization: Bearer` header and is never in a URL, a
log line, an error string or the status row.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import threading
from collections.abc import Mapping, Sequence
from typing import Any

import httpx

from ..tools import Tool, ToolContext
from .base import PROBE_TIMEOUT_S, Integration, ProbeOutcome, sanitize_error
from .secrets import IntegrationEnv

log = logging.getLogger("brain.integrations.home_assistant")

NAME = "home_assistant"
FAMILY = "home_assistant"

#: The sentence the Self block prints while this is unreachable. The brief's
#: example is "music control unavailable"; this is its Home Assistant sibling.
UNAVAILABLE_LINE = "Home control is unavailable: no lights, switches or sensors."

#: `GET /api/` is the documented liveness endpoint: 200 and
#: `{"message": "API running."}` when the token is accepted, 401 when it is not.
PROBE_PATH = "/api/"

#: A tool's own budget. The probe's is `PROBE_TIMEOUT_S`; a service call is
#: allowed longer because Home Assistant waits for the device.
READ_TIMEOUT_S = 6.0
CALL_TIMEOUT_S = 12.0

#: `GET /api/states` on a real house is hundreds of entities and every one of
#: them carries its attributes. The tool returns a projection, capped.
MAX_ENTITIES = 60
MAX_ATTRIBUTE_CHARS = 400

ENTITY_ID = re.compile(r"^[a-z][a-z0-9_]*\.[a-z0-9_]+$")

#: The domains the model may name. Everything else in the house is invisible
#: to it, which is the point: this is an allowlist, not a filter.
DOMAINS: tuple[str, ...] = (
    "light",
    "switch",
    "fan",
    "cover",
    "lock",
    "climate",
    "media_player",
    "scene",
    "script",
    "input_boolean",
    "sensor",
    "binary_sensor",
    "person",
    "device_tracker",
)

#: The `(domain, service)` pairs that may be called, and nothing else. Every
#: one of them is a no-payload service: the entity is the whole request body,
#: except `light.turn_on`'s optional brightness (below). `sensor`,
#: `binary_sensor`, `person` and `device_tracker` are read-only domains and
#: appear here with no services at all.
ALLOWED_SERVICES: Mapping[str, frozenset[str]] = {
    "light": frozenset({"turn_on", "turn_off", "toggle"}),
    "switch": frozenset({"turn_on", "turn_off", "toggle"}),
    "fan": frozenset({"turn_on", "turn_off", "toggle"}),
    "input_boolean": frozenset({"turn_on", "turn_off", "toggle"}),
    "cover": frozenset({"open_cover", "close_cover", "stop_cover", "toggle"}),
    "lock": frozenset({"lock", "unlock"}),
    "scene": frozenset({"turn_on"}),
    "script": frozenset({"turn_on"}),
    "media_player": frozenset(
        {
            "media_play",
            "media_pause",
            "media_stop",
            "media_next_track",
            "media_previous_track",
            "volume_up",
            "volume_down",
            "turn_on",
            "turn_off",
        }
    ),
    "climate": frozenset({"turn_on", "turn_off"}),
}

SERVICES: tuple[str, ...] = tuple(sorted({s for v in ALLOWED_SERVICES.values() for s in v}))

#: The one optional payload, and it is an integer with bounds. `light.turn_on`
#: with a brightness is the request a person actually makes ("turn the kitchen
#: light down"); everything else stays a bare entity call.
BRIGHTNESS_SERVICES = {("light", "turn_on")}

#: `POST /api/template`. Constant, and the model has no way to influence it.
#: Home Assistant's `areas()` returns area ids; `area_name` and `area_entities`
#: are its documented companions.
AREAS_TEMPLATE = (
    "["
    "{% for a in areas() %}"
    '{"area_id": {{ a | tojson }}, "name": {{ area_name(a) | tojson }}, '
    '"entities": {{ area_entities(a) | count }}}'
    '{{ "," if not loop.last }}'
    "{% endfor %}"
    "]"
)


class HomeAssistantError(RuntimeError):
    """An HTTP answer this module will not pretend to understand."""


class HomeAssistantClient:
    """One `httpx.Client` for the probe and the four tools, used off the loop.

    `transport` is the test seam: `tests/rules/test_integrations.py` passes an
    `httpx.MockTransport` carrying a stub Home Assistant, so the schemas, the
    allowlist and the error paths are exercised against a server that answers
    the way the real one documents, without a house.

    BRIEF 895: EVERY REQUEST IS SENT ON A WORKER THREAD (`asyncio.to_thread`,
    the route the loop's other blocking calls take). 885c's three-hour read
    named `home_assistant.request` holding the loop about 200-500 ms twice;
    the client is now a sync `httpx.Client`, opened on that thread, and
    `request` awaits the round trip. Its answers, its errors (the same
    `HomeAssistantError` mapping, the same `httpx` exceptions) and its timeout
    are unchanged; a cancelled caller is cancelled at once, and the thread's
    request ends by its own timeout.
    """

    def __init__(
        self,
        base_url: str,
        token: str,
        *,
        timeout_s: float = READ_TIMEOUT_S,
        transport: Any = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self._token = token
        self.timeout_s = timeout_s
        self._transport = transport
        self._client: httpx.Client | None = None
        self._lock = threading.Lock()

    #: The base URL with any query and any userinfo removed. This is the only
    #: form that reaches a status row, a log line or the model.
    @property
    def safe_url(self) -> str:
        return sanitize_error(self.base_url)

    def _open(self) -> httpx.Client:
        """The client, opened on the calling (worker) thread on first use:
        building it loads the TLS trust store, which is not loop work."""
        with self._lock:
            if self._client is None:
                self._client = httpx.Client(
                    base_url=self.base_url,
                    timeout=self.timeout_s,
                    headers={
                        "Authorization": f"Bearer {self._token}",
                        "Content-Type": "application/json",
                    },
                    transport=self._transport,
                )
            return self._client

    async def aclose(self) -> None:
        with self._lock:
            client, self._client = self._client, None
        if client is not None:
            await asyncio.to_thread(client.close)

    def _send(self, method: str, path: str, json_body: Any, timeout: float) -> httpx.Response:
        """The blocking round trip. Runs on a worker thread, never the loop."""
        return self._open().request(method, path, json=json_body, timeout=timeout)

    async def request(
        self, method: str, path: str, *, json_body: Any = None, timeout: float | None = None
    ) -> httpx.Response:
        response = await asyncio.to_thread(
            self._send, method, path, json_body, timeout or self.timeout_s
        )
        if response.status_code == 401:
            raise HomeAssistantError("the token was refused (HTTP 401)")
        if response.status_code == 403:
            raise HomeAssistantError("the token may not do that (HTTP 403)")
        if response.status_code == 404:
            raise HomeAssistantError(f"not found (HTTP 404): {path}")
        if response.status_code >= 400:
            raise HomeAssistantError(f"HTTP {response.status_code}")
        return response

    # ------------------------------------------------------------- the probe

    async def probe(self) -> ProbeOutcome:
        """`GET /api/`, the brief's probe. 200 is reachable, anything else is not."""
        try:
            response = await self.request("GET", PROBE_PATH, timeout=PROBE_TIMEOUT_S)
        except HomeAssistantError as exc:
            return ProbeOutcome.down(exc, detail=f"{self.safe_url}: {sanitize_error(exc)}")
        except (httpx.HTTPError, OSError) as exc:
            return ProbeOutcome.down(
                f"{type(exc).__name__}: {exc}",
                detail=f"{self.safe_url} is unreachable",
            )
        message = ""
        try:
            body = response.json()
            if isinstance(body, Mapping):
                message = str(body.get("message") or "")
        except ValueError:
            message = ""
        return ProbeOutcome.reachable(
            f"{self.safe_url}: {message or 'HTTP 200'}"
        )


# ------------------------------------------------------------------- helpers


def _fail(message: object) -> dict[str, Any]:
    return {"ok": False, "error": sanitize_error(message)}


def _entity_projection(row: Mapping[str, Any]) -> dict[str, Any]:
    attributes = row.get("attributes") or {}
    friendly = attributes.get("friendly_name") if isinstance(attributes, Mapping) else None
    unit = attributes.get("unit_of_measurement") if isinstance(attributes, Mapping) else None
    out: dict[str, Any] = {
        "entity_id": row.get("entity_id"),
        "state": row.get("state"),
    }
    if friendly:
        out["name"] = friendly
    if unit:
        out["unit"] = unit
    return out


def _check_entity(entity_id: Any, domain: str | None = None) -> str | None:
    if not isinstance(entity_id, str) or not ENTITY_ID.match(entity_id):
        return (
            f"entity_id must look like 'light.kitchen', not {entity_id!r}"
        )
    head = entity_id.split(".", 1)[0]
    if head not in DOMAINS:
        return f"the domain {head!r} is not one this robot may touch: {', '.join(DOMAINS)}"
    if domain is not None and head != domain:
        return f"entity_id {entity_id!r} is not in the domain {domain!r}"
    return None


# --------------------------------------------------------------------- tools


def build_family(client: HomeAssistantClient) -> list[Tool]:
    """The four tools, bound to one client. Built on the first reachable probe."""

    async def list_areas(args: Mapping[str, Any], ctx: ToolContext) -> Any:
        try:
            response = await client.request(
                "POST", "/api/template", json_body={"template": AREAS_TEMPLATE}
            )
        except HomeAssistantError as exc:
            # A Home Assistant with the template endpoint disabled answers 404
            # here. That is a fact about the house, not a failure of the robot.
            return _fail(f"areas are not available over this API ({exc})")
        except (httpx.HTTPError, OSError) as exc:
            return _fail(f"{type(exc).__name__}: {exc}")
        text = response.text.strip()
        try:
            areas = json.loads(text)
        except ValueError:
            return {"ok": True, "areas": [], "note": text[:MAX_ATTRIBUTE_CHARS]}
        return {"ok": True, "count": len(areas), "areas": areas}

    async def list_entities(args: Mapping[str, Any], ctx: ToolContext) -> Any:
        domain = args.get("domain")
        if domain is not None and domain not in DOMAINS:
            return _fail(f"domain must be one of {', '.join(DOMAINS)}")
        search = args.get("search")
        if search is not None and not isinstance(search, str):
            return _fail("search must be a string")
        needle = (search or "").strip().lower()
        try:
            response = await client.request("GET", "/api/states")
            rows = response.json()
        except HomeAssistantError as exc:
            return _fail(exc)
        except (httpx.HTTPError, OSError) as exc:
            return _fail(f"{type(exc).__name__}: {exc}")
        except ValueError as exc:
            return _fail(f"Home Assistant returned something that is not JSON ({exc})")
        if not isinstance(rows, Sequence):
            return _fail("Home Assistant returned no entity list")
        out: list[dict[str, Any]] = []
        total = 0
        for row in rows:
            if not isinstance(row, Mapping):
                continue
            entity_id = str(row.get("entity_id") or "")
            head = entity_id.split(".", 1)[0]
            if head not in DOMAINS:
                continue
            if domain and head != domain:
                continue
            projected = _entity_projection(row)
            if needle:
                hay = f"{entity_id} {projected.get('name', '')}".lower()
                if needle not in hay:
                    continue
            total += 1
            if len(out) < MAX_ENTITIES:
                out.append(projected)
        result: dict[str, Any] = {"ok": True, "count": total, "entities": out}
        if total > len(out):
            result["truncated"] = total - len(out)
            result["note"] = (
                f"{total} entities matched; the first {len(out)} are here. "
                "Narrow it with `domain` or `search`."
            )
        return result

    async def get_state(args: Mapping[str, Any], ctx: ToolContext) -> Any:
        entity_id = args.get("entity_id")
        bad = _check_entity(entity_id)
        if bad:
            return _fail(bad)
        try:
            response = await client.request("GET", f"/api/states/{entity_id}")
            row = response.json()
        except HomeAssistantError as exc:
            return _fail(exc)
        except (httpx.HTTPError, OSError) as exc:
            return _fail(f"{type(exc).__name__}: {exc}")
        except ValueError as exc:
            return _fail(f"Home Assistant returned something that is not JSON ({exc})")
        if not isinstance(row, Mapping):
            return _fail(f"no state for {entity_id}")
        attributes = row.get("attributes")
        rendered = ""
        if isinstance(attributes, Mapping):
            rendered = json.dumps(attributes)[:MAX_ATTRIBUTE_CHARS]
        return {
            "ok": True,
            **_entity_projection(row),
            "last_changed": row.get("last_changed"),
            "attributes": rendered,
        }

    async def call_service(args: Mapping[str, Any], ctx: ToolContext) -> Any:
        domain = args.get("domain")
        service = args.get("service")
        entity_id = args.get("entity_id")
        if domain not in ALLOWED_SERVICES:
            return _fail(
                f"domain must be one of {', '.join(sorted(ALLOWED_SERVICES))}, not {domain!r}"
            )
        if service not in ALLOWED_SERVICES[domain]:
            return _fail(
                f"{domain} accepts {', '.join(sorted(ALLOWED_SERVICES[domain]))}, "
                f"not {service!r}"
            )
        bad = _check_entity(entity_id, domain)
        if bad:
            return _fail(bad)
        body: dict[str, Any] = {"entity_id": entity_id}
        brightness = args.get("brightness_pct")
        if brightness is not None:
            if (domain, service) not in BRIGHTNESS_SERVICES:
                return _fail("brightness_pct is only accepted by light.turn_on")
            if isinstance(brightness, bool) or not isinstance(brightness, (int, float)):
                return _fail("brightness_pct must be a number from 1 to 100")
            level = int(brightness)
            if not 1 <= level <= 100:
                return _fail("brightness_pct must be from 1 to 100")
            body["brightness_pct"] = level
        try:
            response = await client.request(
                "POST", f"/api/services/{domain}/{service}",
                json_body=body, timeout=CALL_TIMEOUT_S,
            )
        except HomeAssistantError as exc:
            return _fail(exc)
        except (httpx.HTTPError, OSError) as exc:
            return _fail(f"{type(exc).__name__}: {exc}")
        changed: list[dict[str, Any]] = []
        try:
            payload = response.json()
        except ValueError:
            payload = None
        if isinstance(payload, Sequence):
            changed = [_entity_projection(r) for r in payload if isinstance(r, Mapping)]
        return {
            "ok": True,
            "called": f"{domain}.{service}",
            "entity_id": entity_id,
            "changed": changed[:MAX_ENTITIES],
        }

    return [
        Tool(
            name="ha_list_areas",
            description=(
                "List the areas (rooms) Home Assistant knows about, with how many "
                "devices are in each. Takes no arguments. Use it before guessing a "
                "room name."
            ),
            parameters={"type": "object", "properties": {}, "additionalProperties": False},
            executor=list_areas,
            timeout_s=READ_TIMEOUT_S,
            family=FAMILY,
            read_only=True,
        ),
        Tool(
            name="ha_list_entities",
            description=(
                "List the devices and sensors Home Assistant can see, with their "
                "current state. Filter by domain (light, switch, sensor, ...) or by "
                "a word in the name. Use it to find the exact entity_id before "
                "reading or changing anything."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "domain": {
                        "type": "string",
                        "enum": list(DOMAINS),
                        "description": "Only entities of this kind.",
                    },
                    "search": {
                        "type": "string",
                        "description": "A word from the entity's name or id, e.g. 'kitchen'.",
                    },
                },
                "additionalProperties": False,
            },
            executor=list_entities,
            timeout_s=READ_TIMEOUT_S,
            family=FAMILY,
            read_only=True,
        ),
        Tool(
            name="ha_get_state",
            description=(
                "Read one entity's current state and its attributes, by exact "
                "entity_id (for example 'light.kitchen' or "
                "'sensor.living_room_temperature')."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "entity_id": {
                        "type": "string",
                        "pattern": ENTITY_ID.pattern,
                        "description": "An exact entity id, 'domain.name'.",
                    }
                },
                "required": ["entity_id"],
                "additionalProperties": False,
            },
            executor=get_state,
            timeout_s=READ_TIMEOUT_S,
            family=FAMILY,
            read_only=True,
        ),
        Tool(
            name="ha_call_service",
            description=(
                "Act on one named device: turn a light or switch on or off, open or "
                "close a cover, lock or unlock a lock, control a media player. The "
                "domain, the service and the entity are all fixed lists -- there is "
                "no free-form call. Read the entity first if you are not sure of its id."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "domain": {"type": "string", "enum": sorted(ALLOWED_SERVICES)},
                    "service": {"type": "string", "enum": list(SERVICES)},
                    "entity_id": {"type": "string", "pattern": ENTITY_ID.pattern},
                    "brightness_pct": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": 100,
                        "description": "Only for light.turn_on.",
                    },
                },
                "required": ["domain", "service", "entity_id"],
                "additionalProperties": False,
            },
            executor=call_service,
            timeout_s=CALL_TIMEOUT_S,
            family=FAMILY,
            read_only=False,
        ),
    ]


# ------------------------------------------------------------------ building


def build(
    env: IntegrationEnv,
    *,
    transport: Any = None,
    timeout_s: float = READ_TIMEOUT_S,
) -> Integration:
    """The integration, real or credential-less.

    With no `HA_URL` / `HA_TOKEN` the probe is a constant: unreachable, with
    `last_error = "credentials absent"`, and the family is never built. On
    gx10-1 that is the live path -- `~/.config/hexapod/integrations.env` does
    not exist (`docs/results/12-brain-slice-3.md` Part D) -- and the brief
    names it as a tested one, not a gap.
    """
    url = env.get("HA_URL")
    token = env.get("HA_TOKEN")
    if not url or not token:
        missing = ", ".join(k for k in ("HA_URL", "HA_TOKEN") if k not in env)

        async def absent() -> ProbeOutcome:
            return ProbeOutcome(
                ok=False,
                detail=f"{missing} missing from {env.path}",
                error="credentials absent",
            )

        return Integration(
            name=NAME,
            probe=absent,
            families={},
            unavailable_line=UNAVAILABLE_LINE,
        )

    client = HomeAssistantClient(url, token, timeout_s=timeout_s, transport=transport)
    log.info("integrations: home_assistant at %s (token set)", client.safe_url)
    return Integration(
        name=NAME,
        probe=client.probe,
        families={FAMILY: lambda: build_family(client)},
        unavailable_line=UNAVAILABLE_LINE,
        aclose=client.aclose,
    )


__all__ = [
    "ALLOWED_SERVICES",
    "AREAS_TEMPLATE",
    "DOMAINS",
    "ENTITY_ID",
    "FAMILY",
    "NAME",
    "PROBE_PATH",
    "SERVICES",
    "UNAVAILABLE_LINE",
    "HomeAssistantClient",
    "HomeAssistantError",
    "build",
    "build_family",
]
