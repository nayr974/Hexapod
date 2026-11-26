"""`register_core_families`: the one wiring point for the five families.

RRRobot's equivalent is `brain/reachyd/tools/__init__.py:16-25`,
`build_registry(cfg, store, router)`, and `docs/rules/archive/tools-rrrobot-2026-09-06.md` section 1
carries the rule: "One wiring point ... `build_registry(cfg, store)` is the
single wiring point". The port note keeps the wiring point and drops the
router argument with the Claude CLI.

    from brain.tools import ToolRegistry, register_core_families

    registry = ToolRegistry()
    names = register_core_families(registry, store=store, gateway=gateway,
                                   config=config)     # -> ["camera", ...]
    engine = RunEngine(..., tools=registry)

`config` is `brain.app.Config`. Two fields are read off it, both optional:
`config.tools` (a `ToolsConfig`, if the app builds one) and `config.token`
(the shared bearer, for the camera endpoint). Nothing else, so this function
works against today's `Config` unchanged -- when `config.tools` is absent the
knobs are read from `os.environ` here instead. See `deploy/brain.env.example`,
"THE TOOLS", for the names.

**The store and the gateway do not arrive here.** They ride each call in the
`ToolContext` the loop builds (`brain.turn.engine._execute_tool`), so a family
built at start does not close over a store that may be re-opened. They are
still *arguments* to this function, because they decide what can be
registered at all: no gateway means no `camera` and no `deep_think` (both are
Tier A calls), and no store means no `memory`. A family that cannot work is
not registered, which is the plan's shape (`REWRITE-PLAN.md:494-498`): the
model is told what it has, and what it does not have is absent rather than
clean-failing per call. `docs/rules/archive/tools-rrrobot-2026-09-06.md` section 6 records what that
costs when it is done the other way -- commit `0171643`, a clean-failing
`briefing` tool that cost "~a dozen tool calls" of improvisation.

**Integrations are not here.** `brain/integrations/` (task 12 Part D) owns
`home_assistant`, `roon` and `briefing`, and registers and withdraws them on
its probe against the same registry.
"""

from __future__ import annotations

import logging
from typing import Any

from . import camera as _camera
from . import deep_think as _deep_think
from . import enrolment as _enrolment
from . import memory as _memory
from . import web as _web
from .config import CORE_FAMILIES, ToolsConfig
from .registry import Tool, ToolRegistry

log = logging.getLogger(__name__)

#: family name -> (builder, what it needs). The builders all take the
#: `ToolsConfig` and return a list of `Tool`.
_BUILDERS: dict[str, Any] = {
    "camera": (_camera.build, "gateway"),
    "deep_think": (_deep_think.build, "gateway"),
    # Task 32 Part B.1. It needs the store (the label and the provisional row
    # both live there) and nothing else: the face list is a file perception
    # writes, so no gateway and no socket.
    "enrolment": (_enrolment.build, "store"),
    "memory": (_memory.build, "store"),
    "web": (_web.build, None),
}


def build_core_families(
    config: ToolsConfig, *, have_store: bool = True, have_gateway: bool = True,
    camera_look_ms: float | None = None, camera_close_look: Any = None,
) -> dict[str, list[Tool]]:
    """The families this configuration can build, in `CORE_FAMILIES` order.

    Separate from the registration so a caller (a test, the console, a later
    slice's "what tools would this brain have") can ask without mutating a
    registry. `camera_look_ms` is brief 430's boot read
    (`camera.look_median_ms`); None is "no look recorded".
    `camera_close_look` is brief 651's `CloseLook` (or a reader of one).
    """
    built: dict[str, list[Tool]] = {}
    wanted = [name for name in CORE_FAMILIES if name in config.families]
    for unknown in sorted(set(config.families) - set(CORE_FAMILIES)):
        log.warning("tools: BRAIN_TOOL_FAMILIES names %r, which is not a core family", unknown)
    for name in wanted:
        builder, needs = _BUILDERS[name]
        if needs == "gateway" and not have_gateway:
            log.info("tools: family %s not registered (no model gateway)", name)
            continue
        if needs == "store" and not have_store:
            log.info("tools: family %s not registered (no store)", name)
            continue
        if name == "camera":
            built[name] = list(builder(config, look_ms=camera_look_ms,
                                       close_look=camera_close_look))
        else:
            built[name] = list(builder(config))
    return built


def register_core_families(
    registry: ToolRegistry, *, store: Any, gateway: Any, config: Any,
    camera_look_ms: float | None = None, camera_close_look: Any = None,
) -> list[str]:
    """Register camera, deep_think, enrolment, memory and web. Returns the names.

    The return value is the list of families actually registered, in
    registration order -- what `/health` and the start-up log should say, and
    what tells a caller that (say) `memory` was left out because the store was
    not open yet.
    """
    resolved = ToolsConfig.resolve(config)
    built = build_core_families(
        resolved, have_store=store is not None, have_gateway=gateway is not None,
        camera_look_ms=camera_look_ms, camera_close_look=camera_close_look,
    )
    registered: list[str] = []
    for name, tools in built.items():
        registry.register_family(name, tools)
        registered.append(name)
    log.info(
        "tools: %d core famil%s registered (%s), %d tool(s)",
        len(registered),
        "y" if len(registered) == 1 else "ies",
        ", ".join(registered) or "-",
        sum(len(t) for t in built.values()),
    )
    return registered
