"""`brain/console/`: the console API, its event bus, and the static SPA mount.

`docs/contracts/console-api.md` is the whole specification; `REWRITE-PLAN.md`
5.6 is why it exists -- one authenticated HTTP API plus one server-sent event
stream, both served by the brain, replacing the reachyd `/web/*` routes, the
FRS reverse proxy, the perception debug server and the Cortex settings
endpoints.

Six modules:

* `events.py`  the 1,000-event ring, `Last-Event-ID` replay, the SSE stream,
               and the two taps that feed it (the engine's frames, the store's
               writes).
* `knobs.py`   the knob catalogue -- nothing declared one before -- its
               validation against `type`/`min`/`max`/`choices`, and the small
               list of knobs whose change reaches a running object.
* `health.py`  `GET /api/health`: the brain, the five units (`systemctl --user
               show` plus each engine's own `/health` on loopback), the store,
               perception, the integrations and the prefix, cached 3 s.
* `voice.py`   the voice-clone write into the TTS unit's voices directory, and
               the restart it needs.
* `prompt_views.py`
               *(task 98)* `GET /api/prompt*`: the assembled context of the
               last few turns, read out of the assembler's in-memory ring.
               Reads nothing, writes nothing, persists nothing.
* `api.py`     the router: every route in the contract, the bearer token, and
               the `ledger` row with `source='console'` behind every write.

`mount_console(app, ...)` is the one entry point `brain.app` calls.
"""

from __future__ import annotations

import contextlib
import logging
import os
import pathlib
from typing import Any

from .api import ConsoleAPI, build_router
from .errors import ConsoleError, console_error_handler
from .events import (
    HEARTBEAT_S,
    RING_MAX,
    Event,
    EventBus,
    asides_tap,
    dots_tap,
    frame_tap,
    noticed_tap,
    parse_last_event_id,
    sse_stream,
    store_tap,
)
from .health import HealthMonitor
from .knobs import APPLIERS, CATALOGUE

log = logging.getLogger("brain.console")

#: The env key `docs/contracts/console-api.md` names: "One bearer token,
#: `CONSOLE_TOKEN`, from the env file. ... There is one token name; the three
#: the current surfaces use are retired."
TOKEN_ENV = "CONSOLE_TOKEN"
#: Where the SPA is served from, and where Part B's bundle lands:
#: `console/` at the repo root (`REWRITE-PLAN.md` section 4).
DEFAULT_CONSOLE_DIR = pathlib.Path(__file__).resolve().parents[4] / "console"
CONSOLE_PATH = "/console"


def console_dir(override: str | None = None) -> pathlib.Path:
    raw = override or os.environ.get("CONSOLE_DIR") or DEFAULT_CONSOLE_DIR
    return pathlib.Path(raw).expanduser()


def mount_console(
    app: Any,
    *,
    store: Any,
    token: str | None,
    brain: Any = None,
    bus: EventBus | None = None,
    session_id: str = "reachy",
    #: TASK 191: the inner life's session, from the MIND's own config
    #: (`brain.app._mount_console`). `None` on a brain with no mind, and the
    #: `inner_life` scope word then reads as the conversation -- narrower.
    proposer_session: str | None = None,
    hub: Any = None,
    engine: Any = None,
    systemctl: Any = None,
    voice_post: Any = None,
    static_dir: pathlib.Path | None = None,
    seed_knobs: bool = True,
    serve_static: bool = True,
    heartbeat_s: float = HEARTBEAT_S,
    faces_path: str | pathlib.Path | None = None,
    frame_path: str | pathlib.Path | None = None,
    mint_crops_dir: str | pathlib.Path | None = None,
) -> ConsoleAPI | None:
    """Mount `/api/*` and `/console/` on `app`. `None` when there is no token.

    **No token means no console.** The contract says every request and the SSE
    connection carry `CONSOLE_TOKEN`; `/robot`'s "an empty token means every
    connection is accepted" is not carried here, because this API reads the
    whole store and writes the knobs, and the brain binds the LAN addresses
    (`BRAIN_HOST=127.0.0.1,10.0.0.44,10.0.0.42`). A brain started without
    `CONSOLE_TOKEN` logs one line and serves `/robot`, `/v1/realtime` and
    `/health` exactly as before.
    """
    if not token:
        log.warning(
            "console: %s is unset, so no console API is mounted "
            "(set it in the env file; the console is authenticated or absent)",
            TOKEN_ENV,
        )
        return None

    bus = bus if bus is not None else EventBus()
    api = ConsoleAPI(
        store=store,
        token=token,
        bus=bus,
        brain=brain,
        hub=hub,
        engine=engine,
        session_id=session_id,
        proposer_session=proposer_session,
        systemctl=systemctl,
        voice_post=voice_post,
        heartbeat_s=heartbeat_s,
        faces_path=faces_path,
        frame_path=frame_path,
        mint_crops_dir=mint_crops_dir,
    )
    app.add_exception_handler(ConsoleError, console_error_handler)
    app.include_router(build_router(api))

    if seed_knobs:
        from .knobs import seed

        #: TASK 244: a fresh row for a gate knob is seeded from the RUNNING
        #: config, not from the catalogue's default, so a new store does not
        #: start by misreporting the robot's gate modes to Ryan.
        added = seed(store, live=brain)
        log.info(
            "console: %d knob(s) declared, %d seeded now (%s)",
            len(CATALOGUE),
            len(added),
            ", ".join(added) or "-",
        )

    #: BRIEF 971 addendum: the names it answers to, as the console last set
    #: them, on the running gate stack (a seeded row leaves the boot's names).
    try:
        from .knobs import install_wake_names

        named = install_wake_names(store, brain)
        if named:
            log.info("console: wake names from the console: %s", ", ".join(named))
    except Exception:  # noqa: BLE001 - the boot's names stand
        log.warning("console: the stored wake names were not installed", exc_info=True)

    # The voice reply's sampling (`console/turn_sampling.py`): the stored
    # console values installed on the running engine, over its env default.
    # No row, or a NULL one, leaves the env default as it was.
    with contextlib.suppress(Exception):
        from . import turn_sampling

        installed = turn_sampling.install(api.engine, turn_sampling.read_rows(store))
        log.info("console: reply sampling from the console: %s",
                 ", ".join(f"{k}={v}" for k, v in installed.items()) or "none (env default)")
        #: Brief 721: the table's groups, installed by the same call.
        from ..turn import sampling as _table

        log.info("console: sampling groups from the console: %s",
                 "; ".join(f"{g} {d}" for g, d in _table.installed_groups().items())
                 or "none (the table's defaults)")

    # BRIEF 722: the console's word list, installed on the running engine from
    # the stored row (no row: nothing turned down). A row that does not parse
    # is logged and installs nothing.
    try:
        from . import word_bias as _word_bias

        groups = _word_bias.install(api.engine, _word_bias.read_row(store))
        log.info("console: word list from the console: %s",
                 "; ".join(f"{g} {len(v['entries'])} entr(ies)" for g, v in groups.items())
                 or "none")
    except Exception:
        log.exception("console: the stored word list was not installed")

    # TASK 116: the console's STT rules, live from boot. Only a STORED table is
    # installed (a store with no row leaves the process's rules as they are),
    # and a table stored before task 116 that the stricter rules refuse is
    # logged and NOT installed: the eight built-ins go on working either way.
    with contextlib.suppress(Exception):
        row = store.get("state", "stt_substitutions")
        stored = ((row or {}).get("json") or {}).get("rules") if row else None
        if stored is not None:
            from ..turn import fixups

            try:
                live = fixups.set_console_rules(stored)
                log.info("console: %d STT rule(s) from state.stt_substitutions", len(live))
            except ValueError as exc:
                log.warning("console: state.stt_substitutions not applied: %s", exc)

    # The `turn`, `job`, `knob` and `integration` events of the contract's
    # table. Registered for those four tables only, so no other write pays for
    # it -- `ledger` in particular, which takes tens of rows per turn.
    with contextlib.suppress(Exception):
        store.register_view_hook(
            "console.events",
            store_tap(bus, store),
            tables=("turns", "jobs", "knobs", "state"),
        )
    #: BRIEF 593: `noticed`, from the subconscious's own ledger row, on the
    #: APPEND hook (it is told the source, so it reads nothing per write).
    with contextlib.suppress(Exception):
        store.register_append_hook("console.noticed", noticed_tap(bus, store))
    #: BRIEF 649 SLICE 7 (the plan's 7.11): the map's dots, each from the
    #: ledger row it stands for, on the same append hook and by the same rule.
    with contextlib.suppress(Exception):
        store.register_append_hook("console.dots", dots_tap(bus, store))
    #: BRIEF 691: the chat log's quiet lines (how lively the talk is, what the
    #: after-reply check thought of adding, a remark it started), each from
    #: the rows its writers already write, on the same append hook.
    with contextlib.suppress(Exception):
        store.register_append_hook("console.asides", asides_tap(bus, store))

    if serve_static:
        directory = static_dir if static_dir is not None else console_dir()
        if directory.is_dir():
            from starlette.staticfiles import StaticFiles

            class _RevalidatedPage(StaticFiles):
                """BRIEF 702d: the PAGE is revalidated on every load.

                With no Cache-Control a browser caches it by heuristic (a
                fraction of its age since Last-Modified), and Ryan read a
                landed page as missing. `no-cache` asks each time; the ETag
                and Last-Modified the mount already sends keep an unchanged
                page a 304, which carries the header too."""

                def file_response(self, full_path: Any, *args: Any, **kwargs: Any) -> Any:
                    response = super().file_response(full_path, *args, **kwargs)
                    if str(full_path).endswith(".html"):
                        response.headers["Cache-Control"] = "no-cache"
                    return response

            # The bundle itself is unauthenticated: it is HTML and JavaScript
            # and carries no data. Everything it then asks for -- every /api/*
            # route and the SSE stream -- carries the token.
            app.mount(
                CONSOLE_PATH, _RevalidatedPage(directory=str(directory), html=True), name="console"
            )
            log.info("console: serving %s/ from %s", CONSOLE_PATH, directory)
        else:
            log.info("console: %s does not exist; %s/ is not served", directory, CONSOLE_PATH)

    log.info("console: API mounted on /api (token set, %d-event ring)", bus.ring_max)
    return api


__all__ = [
    "APPLIERS",
    "CATALOGUE",
    "CONSOLE_PATH",
    "DEFAULT_CONSOLE_DIR",
    "HEARTBEAT_S",
    "RING_MAX",
    "TOKEN_ENV",
    "ConsoleAPI",
    "ConsoleError",
    "Event",
    "EventBus",
    "HealthMonitor",
    "build_router",
    "console_dir",
    "console_error_handler",
    "frame_tap",
    "mount_console",
    "parse_last_event_id",
    "sse_stream",
    "store_tap",
]
