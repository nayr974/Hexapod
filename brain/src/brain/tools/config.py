"""Every knob the four tool families read, in one dataclass.

Task 12 Part C. `brain.app.Config` is the process's one env reader and it has
no generic `env` mapping, so the families read their own names here through
`ToolsConfig.from_env`. Two ways in:

* `register_core_families(..., config=cfg)` uses `cfg.tools` when the app's
  `Config` carries one (the field Part D is asked to add:
  `tools: Any = None` with `tools=ToolsConfig.from_env(env)` in
  `Config.from_env`), and
* falls back to `ToolsConfig.from_env(os.environ)` when it does not, so the
  families work today against the unmodified `Config`.

`token` and `session_id` are read off the app `Config` object rather than the
environment, because the process already has them; everything else is
`BRAIN_*` and is listed in `deploy/brain.env.example` under "the tools".

Every default here is a decision, and the ones that are not RRRobot's carry
their reason. `docs/rules/tools.md` sections 3, 4, 5 and 7 hold the numbers
that were carried and the "reason not recorded" notes for the ones that were
not.
"""

from __future__ import annotations

import dataclasses
import os
from collections.abc import Mapping
from typing import Any

#: The Reachy's debug API frame (`docs/rules/tools.md` section 3,
#: `camera.py:1-11`, "which is 10.0.0.43:8765 -- the robot's LAN IP, not a
#: separate camera server"). A knob because the transport is "whatever the
#: deployed body serves" and body protocol v2 will move it.
#: Confirmed answering 2026-09-06: `bench/12/partC/00-camera-probe.txt`,
#: HTTP 200 image/jpeg 1920x1080, ~200 KB, 30 ms. **GET only** -- HEAD is 501
#: from that `BaseHTTP` server, so nothing here ever probes with HEAD.
DEFAULT_CAMERA_URL = "http://10.0.0.43:8765/camera/latest.jpg"

#: `DESIGN-SUMMARY.md:467`: "Camera frames on demand, downscaled to 640 px".
DEFAULT_CAMERA_MAX_PX = 640

#: `camera.py:24-25`, carried: 4 s on the fetch, 4 MB on the frame.
DEFAULT_CAMERA_FETCH_TIMEOUT_S = 4.0
DEFAULT_CAMERA_MAX_BYTES = 4_000_000

#: New here. The frame goes to Tier A as an image part and the tool returns
#: the model's description (task 12 Part C.1), so the tool has a model call
#: inside it and needs a budget for it. **Both numbers are measured, not
#: guessed**: `bench/12/partC/01-camera-live.txt`, 2026-09-06, one live frame
#: through the real engine -- 306 prompt tokens (the 640x360 image plus the
#: system line), 101 completion tokens, and 9.4 s wall for the describe call
#: (6.4 s on the run before it). 25 s is that with room for a busy engine; the
#: robot is not silent through it, because the model says its placeholder line
#: before the call (`prompts/TOOLS.md`). 220 tokens is ~2x the observed answer.
DEFAULT_CAMERA_DEADLINE_S = 25.0
DEFAULT_CAMERA_MAX_TOKENS = 220

#: Pillow's JPEG quality for the re-encode. 85 is Pillow's usual "visually
#: lossless enough"; the 640 px frame lands around 40-60 KB at it.
DEFAULT_CAMERA_JPEG_QUALITY = 85

#: `deep_think` has NO timeout in RRRobot (`docs/rules/tools.md` section 4,
#: T3) and the brief asks for one: "deadline from a knob
#: (BRAIN_DEEP_THINK_DEADLINE_S)".
#:
#: **Both of these are bounded by something outside this module: the run
#: engine's 120 s inactivity watchdog** (`brain/turn/engine.py:128`,
#: `STALL_TIMEOUT_S`, `REWRITE-PLAN.md` 6.1 as corrected). The watchdog is
#: armed before the tool runs and re-armed only after
#: (`engine.py:787-788`), so a tool that takes longer than 120 s aborts the
#: run it belongs to. 90 s leaves room for the request that preceded the call.
#:
#: And Tier A decodes at **10.5-10.8 tok/s** with thinking on
#: (`bench/12/partC/02a-deep-think-calibration.txt`, two runs; task 10 and 11
#: measured 6-11 tok/s for ordinary decode on this box), so 90 s is about 960
#: tokens. That is the budget below -- and it is **smaller than one Qwen3
#: thinking pass needs**: a small question took 1,683 completion tokens and
#: 157 s to close `</think>` and produce a 307-character answer
#: (`bench/12/partC/02b-deep-think-thinking-length.txt`). With
#: `--reasoning-parser qwen3` on Tier A the reasoning goes to a separate
#: field and `content` stays EMPTY until the model closes the tag, so a
#: budget that runs out mid-reasoning is an empty answer by construction.
#:
#: The consequence, recorded rather than hidden: **on this box `deep_think`
#: as the brief specifies it does not fit inside a turn.** These defaults are
#: the largest that fit under the watchdog; raising them past ~110 s buys
#: nothing until the watchdog is addressed. See
#: `docs/results/12-brain-slice-3.md` Part C.3 for the four ways out.
DEFAULT_DEEP_THINK_DEADLINE_S = 90.0
DEFAULT_DEEP_THINK_MAX_TOKENS = 960

#: `web.py:21`, carried.
DEFAULT_WEB_FETCH_TIMEOUT_S = 10.0

#: New. `web_search` has no timeout in RRRobot (`docs/rules/tools.md` T3,
#: section 7: "a hung DuckDuckGo call is bounded only by the run watchdog").
#: `ddgs.DDGS(timeout=...)` takes whole seconds and is the inner bound; the
#: `Tool.timeout_s` is the outer one and is a little larger, so a search that
#: is merely slow returns ddgs's own error rather than the registry's.
DEFAULT_WEB_SEARCH_TIMEOUT_S = 8.0

#: `web.py:23`, re-derived down. RRRobot aborts the stream past 3 MB; 2 MB is
#: ample for text and the tool refuses non-text content types before it reads
#: a byte anyway.
DEFAULT_WEB_MAX_BYTES = 2_000_000

#: `web.py:22` is 12,000 characters. Re-derived to 4,000 (~1,000 tokens):
#: `docs/rules/tools.md` section 7 flags 12,000 as "large against a 500-token
#: volatile tail" (`REWRITE-PLAN.md:417-425`), and a tool result rides the
#: volatile tail of every later request of the turn.
DEFAULT_WEB_MAX_TEXT = 4_000

#: `web.py:76`, carried: five results.
DEFAULT_WEB_MAX_RESULTS = 5

#: The `ledger.source` a memory tool writes.
#:
#: **`memory` since migration 0005.** Task 12 Part C.3 asked for
#: `source='memory'` and could not have it: `ledger.source` was
#: CHECK-constrained to five values, `memory` was not one, and SQLite rejected
#: the row -- difference C1 in `docs/results/12-brain-slice-3.md` Part C. The
#: rows went in as `gateway` (the source the tool loop's own `tool_loop` row
#: uses) with `"family": "memory"` and an `"event"` in the payload, and this
#: knob was the whole of the change. `migrations/0005_ledger_sources.sql`
#: rebuilt `ledger` with a ten-value CHECK, so the default is now the honest
#: label and nothing has to read a key out of the json to tell a memory write
#: from the tool loop's accounting. `brain/context/recall.py`'s
#: `LEDGER_SOURCES` reads `memory`; it never read `gateway`.
#:
#: **The knob stays** as the way back: a brain running against a store that is
#: still at schema 4 (the migration applies at the next start) needs
#: `BRAIN_MEMORY_LEDGER_SOURCE=gateway` to write at all. `deploy/brain.env.example`
#: is the other copy of this value and pins it explicitly.
DEFAULT_MEMORY_LEDGER_SOURCE = "memory"

#: The four families this module builds, in registration order.
CORE_FAMILIES = ("camera", "deep_think", "memory", "web")


def _flag(raw: str | None, default: bool) -> bool:
    if raw is None or raw == "":
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def _float(raw: str | None, default: float, *, low: float = 0.0) -> float:
    if raw is None or raw.strip() == "":
        return default
    try:
        return max(low, float(raw))
    except ValueError:
        return default


def _int(raw: str | None, default: int, *, low: int = 1) -> int:
    if raw is None or raw.strip() == "":
        return default
    try:
        return max(low, int(raw))
    except ValueError:
        return default


@dataclasses.dataclass(frozen=True, slots=True)
class ToolsConfig:
    """The four families' knobs. Every field has a working default."""

    # -- which families ----------------------------------------------------
    #: `BRAIN_TOOL_FAMILIES`: a comma-separated subset of `CORE_FAMILIES`, or
    #: empty for all four. A family named here that this module does not build
    #: is ignored with a warning; a family left out is simply not registered,
    #: which is a supported state (`ToolRegistry.specs` renders what is there).
    families: tuple[str, ...] = CORE_FAMILIES

    # -- camera ------------------------------------------------------------
    camera_url: str = DEFAULT_CAMERA_URL
    camera_fetch_timeout_s: float = DEFAULT_CAMERA_FETCH_TIMEOUT_S
    camera_deadline_s: float = DEFAULT_CAMERA_DEADLINE_S
    camera_max_px: int = DEFAULT_CAMERA_MAX_PX
    camera_max_bytes: int = DEFAULT_CAMERA_MAX_BYTES
    camera_max_tokens: int = DEFAULT_CAMERA_MAX_TOKENS
    camera_jpeg_quality: int = DEFAULT_CAMERA_JPEG_QUALITY

    # -- deep_think --------------------------------------------------------
    deep_think_deadline_s: float = DEFAULT_DEEP_THINK_DEADLINE_S
    deep_think_max_tokens: int = DEFAULT_DEEP_THINK_MAX_TOKENS

    # -- web ---------------------------------------------------------------
    web_fetch_timeout_s: float = DEFAULT_WEB_FETCH_TIMEOUT_S
    web_search_timeout_s: float = DEFAULT_WEB_SEARCH_TIMEOUT_S
    web_max_bytes: int = DEFAULT_WEB_MAX_BYTES
    web_max_text: int = DEFAULT_WEB_MAX_TEXT
    web_max_results: int = DEFAULT_WEB_MAX_RESULTS

    # -- memory ------------------------------------------------------------
    memory_ledger_source: str = DEFAULT_MEMORY_LEDGER_SOURCE

    # -- taken from the process, not the environment ------------------------
    #: The shared bearer, sent to the camera endpoint even though it ignores
    #: it today (`camera.py:1-11`, "so it keeps working once the robot adds
    #: auth"). `brain.app.Config.token`.
    token: str = ""

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> ToolsConfig:
        values = dict(env if env is not None else os.environ)
        get = values.get
        raw_families = (get("BRAIN_TOOL_FAMILIES") or "").strip()
        families = (
            tuple(name.strip() for name in raw_families.split(",") if name.strip())
            if raw_families
            else CORE_FAMILIES
        )
        return cls(
            families=families,
            camera_url=get("BRAIN_CAMERA_URL") or DEFAULT_CAMERA_URL,
            camera_fetch_timeout_s=_float(
                get("BRAIN_CAMERA_TIMEOUT_S"), DEFAULT_CAMERA_FETCH_TIMEOUT_S, low=0.1
            ),
            camera_deadline_s=_float(
                get("BRAIN_CAMERA_DEADLINE_S"), DEFAULT_CAMERA_DEADLINE_S, low=0.1
            ),
            camera_max_px=_int(get("BRAIN_CAMERA_MAX_PX"), DEFAULT_CAMERA_MAX_PX, low=32),
            camera_max_bytes=_int(
                get("BRAIN_CAMERA_MAX_BYTES"), DEFAULT_CAMERA_MAX_BYTES, low=1_000
            ),
            camera_max_tokens=_int(
                get("BRAIN_CAMERA_MAX_TOKENS"), DEFAULT_CAMERA_MAX_TOKENS, low=16
            ),
            camera_jpeg_quality=min(
                95,
                _int(get("BRAIN_CAMERA_JPEG_QUALITY"), DEFAULT_CAMERA_JPEG_QUALITY, low=10),
            ),
            deep_think_deadline_s=_float(
                get("BRAIN_DEEP_THINK_DEADLINE_S"), DEFAULT_DEEP_THINK_DEADLINE_S, low=0.1
            ),
            deep_think_max_tokens=_int(
                get("BRAIN_DEEP_THINK_MAX_TOKENS"), DEFAULT_DEEP_THINK_MAX_TOKENS, low=64
            ),
            web_fetch_timeout_s=_float(
                get("BRAIN_WEB_FETCH_TIMEOUT_S"), DEFAULT_WEB_FETCH_TIMEOUT_S, low=0.1
            ),
            web_search_timeout_s=_float(
                get("BRAIN_WEB_SEARCH_TIMEOUT_S"), DEFAULT_WEB_SEARCH_TIMEOUT_S, low=0.1
            ),
            web_max_bytes=_int(get("BRAIN_WEB_MAX_BYTES"), DEFAULT_WEB_MAX_BYTES, low=1_000),
            web_max_text=_int(get("BRAIN_WEB_MAX_TEXT"), DEFAULT_WEB_MAX_TEXT, low=200),
            web_max_results=min(
                20, _int(get("BRAIN_WEB_MAX_RESULTS"), DEFAULT_WEB_MAX_RESULTS, low=1)
            ),
            memory_ledger_source=get("BRAIN_MEMORY_LEDGER_SOURCE")
            or DEFAULT_MEMORY_LEDGER_SOURCE,
            token=get("BRAIN_TOKEN") or "",
        )

    @classmethod
    def resolve(cls, config: Any = None, env: Mapping[str, str] | None = None) -> ToolsConfig:
        """The `brain.app.Config` object to a `ToolsConfig`.

        `config.tools` when the app carries one (Part D's field), otherwise a
        fresh read of the environment. Either way `token` comes off the app's
        own `Config`, which has already read it from the env file.
        """
        if config is not None and isinstance(getattr(config, "tools", None), ToolsConfig):
            resolved: ToolsConfig = config.tools
        else:
            resolved = cls.from_env(env)
        token = getattr(config, "token", None) or resolved.token or ""
        if token != resolved.token:
            resolved = dataclasses.replace(resolved, token=token)
        return resolved
