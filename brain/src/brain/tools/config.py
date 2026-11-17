"""Every knob the five tool families read, in one dataclass.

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
their reason. `docs/rules/archive/tools-rrrobot-2026-09-06.md` sections 3, 4, 5 and 7 hold the
numbers that were carried and the "reason not recorded" notes for the ones that were
not.
"""

from __future__ import annotations

import dataclasses
import os
from collections.abc import Mapping
from typing import Any

#: The Reachy's frame route, **over the head link**. A knob because the
#: transport is "whatever the deployed body serves" and body protocol v2 will
#: move it.
#: Confirmed answering 2026-09-06: `bench/12/partC/00-camera-probe.txt`,
#: HTTP 200 image/jpeg 1920x1080, ~200 KB, 30 ms. **GET only** -- HEAD is 501
#: from that `BaseHTTP` server, so nothing here ever probes with HEAD.
#:
#: IT WAS THE LAN IP (`10.0.0.43:8765`) UNTIL TASK 40 B3, and `docs/rules/
#: tools.md` section 3 still quotes the old app's comment for it ("which is
#: 10.0.0.43:8765 -- the robot's LAN IP, not a separate camera server"). The
#: shell's local surface no longer binds a wildcard: it binds loopback and
#: the head link only, so the LAN address does not answer and this default
#: would 404-by-connection-refused on any brain that lost its override.
#:
#: The deployment was never using it -- `BRAIN_CAMERA_URL` and
#: `PERCEPTION_CAMERA_URL` are both `http://192.168.88.2:8765/camera/
#: latest.jpg` in `~/.config/hexapod/*.env` on gx10-1 -- which is precisely
#: the problem: a default that works only because something else overrides it
#: is a trap for whoever drops the override. The default and the deployment
#: now agree.
DEFAULT_CAMERA_URL = "http://192.168.88.2:8765/camera/latest.jpg"

#: `DESIGN-SUMMARY.md:467`: "Camera frames on demand, downscaled to 640 px".
DEFAULT_CAMERA_MAX_PX = 640

#: **Which tier looks.** Task 12, closing addition 2, the planning session's
#: decision verbatim:
#:
#:     "Camera policy: the camera tool runs on Tier B by default, which is a
#:     vision model and is the tier the plan gives the scene gist
#:     (REWRITE-PLAN 6.4); Tier A vision only when the tool is called with a
#:     detail flag the prompt reserves for explicit requests."
#:
#: `REWRITE-PLAN.md:637`: "Scene gist and enrichment on Tier B, as today".
#: Tier B is `Qwen/Qwen3.5-4B` served with `--limit-mm-per-prompt
#: '{"image":4}'` (`deploy/tier-b-vllm.service:180`), so it takes the same
#: four image parts per request Tier A does, and `gateway._body` builds the
#: identical request for either tier -- it does not branch on `tier` at all,
#: so an image part is an image part on both. `BRAIN_CAMERA_TIER` and
#: `BRAIN_CAMERA_DETAIL_TIER`; both accept "a" or "b".
#:
#: The reason it is the default and not merely available: a camera call on
#: Tier A is decode time taken from the turn that is waiting for it, on the
#: engine holding the 15,680-token interactive prefix. Part C measured the
#: describe call at 6.7-14.2 s live on Tier A. Tier B's own look time is
#: measured once by `bench/12/camera/look_time.py`.
DEFAULT_CAMERA_TIER = "b"
DEFAULT_CAMERA_DETAIL_TIER = "a"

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
#: before the call (`prompts/TOOLS.md`). The token ceiling that sat here used to
#: be "220, ~2x the observed answer"; task 88 Part B.1 moved it to 600 and its
#: reasoning is on `DEFAULT_CAMERA_MAX_TOKENS` below, including why 25 s is now
#: the binding number of the two.
DEFAULT_CAMERA_DEADLINE_S = 25.0

#: **TASK 88 PART B.1, 2026-09-24: 220 -> 600, and it is a ceiling.**
#:
#: 220 was "~2x the observed answer" of a prompt that asked for two or three
#: sentences, and it was 220 because the scene gist shared it
#: (`perception/src/perception/gist.py`, which spelled the camera tool's
#: `DESCRIBE_SYSTEM` and this number out again so task 31 Part D measured the
#: same call). Ryan, 2026-09-24: "I think the camera tool should return a much
#: more detailed description." `camera.DESCRIBE_SYSTEM` now asks for a
#: thorough paragraph description -- every person, every object, readable text,
#: colours, materials, setting, light, with the `question` answered first --
#: and 220 would cut that off mid-sentence. 600 is the ceiling that ask needs;
#: the model stops itself and B.3 reads the measured length back.
#:
#: **THE ONE THING TO KNOW BEFORE RAISING IT FURTHER: THE DEADLINE, NOT THE
#: CEILING, IS WHAT BINDS.** `DEFAULT_CAMERA_DEADLINE_S` above is 25.0 s and
#: `gateway.complete` enforces it as a hard `asyncio.timeout` around the whole
#: request. At Tier B's measured decode rate -- ~20.4 tok/s,
#: `bench/85/gx10-2/TIER-B-GIST-LATENCY.md`, 3,898 requests -- 600 tokens is
#: ~29 s of decode, which is PAST that deadline: a reply that actually ran to
#: this ceiling on Tier B would not come back as a long description, it would
#: come back as "could not look". 600 is therefore a ceiling on the model's own
#: stopping point and NOT a length to aim at, and B.3 has to read
#: `completion_tokens` and `finish_reason` on both tiers before anyone treats
#: it as a budget. If B.3 finds descriptions landing near 600, the deadline is
#: the number to change, not this one. **Not changed here**: the deadline is a
#: live-behaviour knob and the measurement that would justify it has not run.
DEFAULT_CAMERA_MAX_TOKENS = 600

#: Pillow's JPEG quality for the re-encode. 85 is Pillow's usual "visually
#: lossless enough"; the 640 px frame lands around 40-60 KB at it.
DEFAULT_CAMERA_JPEG_QUALITY = 85

#: `deep_think`'s three numbers, all re-derived by the 6.1 additions of
#: 2026-09-06. The planning session's decision, verbatim:
#:
#:     "deep_think: the 120 s watchdog is the inactivity timer from 6.1, so
#:     reasoning deltas must count as provider events; verify that and test
#:     it. deep_think then gets its own wall cap as a knob, default 180 s, a
#:     thinking budget knob default 1,200 tokens, and the spoken placeholder
#:     from the rules before the call starts; when the cap is hit the model is
#:     asked once, without thinking, to answer from what it has."
#:
#: **What changed under them.** Part C sized these against the run engine's
#: 120 s watchdog, on the reading that it caps every tool. It does not: the
#: watchdog is armed by the streaming paths and DISARMED in their `finally`,
#: so before this change a tool ran with no watchdog at all and was bounded
#: only by its own `Tool.timeout_s`. It is armed across tool execution now
#: (`engine.py` `_tool_loop`), and a tool ticks it through `ctx.progress`, so
#: the bound on `deep_think` is this wall cap and not 120 s. Both readings are
#: recorded in `docs/results/12-brain-slice-3.md`, "deep_think (6.1 additions)".
#:
#: **The wall cap, 180 s.** The tool's own clock over the whole thinking
#: stream. At the 10.5-10.8 tok/s Part C measured five times it buys about
#: 1,900 tokens, which is more than `deep_think_max_tokens` below, so on a
#: healthy box the budget ends the call and the cap never fires; the cap is
#: for the box under load. `BRAIN_DEEP_THINK_DEADLINE_S` is still read as the
#: source of this value, because that is the name a deployed `brain.env` has
#: and "how long may deep_think take" is what it meant.
DEFAULT_DEEP_THINK_WALL_S = 180.0

#: **The thinking budget, 1,200 tokens.** vLLM's own `thinking_token_budget`,
#: not a `max_tokens` standing in for one: verified on the wire against Tier A
#: 2026-09-06 16:27:40Z -- `thinking_token_budget: 32` produced
#: `reasoning_tokens: 31`, `</think>` closed for the model, `finish_reason:
#: "stop"` and a 221-character answer
#: (`bench/12/deep-think-6.1/00-reasoning-stream-probe.txt`). That is the whole
#: of Part C's third finding undone: a budget that runs out mid-reasoning is
#: no longer an empty answer, because the budget CLOSES the reasoning instead
#: of truncating the reply. 1,200 is a little under the 1,683 thinking tokens
#: one small question needed to close `</think>` on its own
#: (`bench/12/partC/02b-deep-think-thinking-length.txt`), so a long thinker is
#: cut and still answers, and a short one is never touched.
DEFAULT_DEEP_THINK_THINKING_BUDGET = 1_200

#: **The reply ceiling, 1,600 tokens**, up from 960. It has to cover the
#: thinking budget AND the answer, because on vLLM they share `max_tokens`:
#: 1,200 + 400 for the answer. 1,600 tokens at 10.7 tok/s is ~150 s, inside
#: the 180 s wall cap. Part C's 960 was the largest that fitted under a 120 s
#: bound that turned out not to exist, and it was smaller than one Qwen3
#: thinking pass, which is why the tool returned `empty reasoning`.
DEFAULT_DEEP_THINK_MAX_TOKENS = 1_600

#: `web.py:21`, carried.
DEFAULT_WEB_FETCH_TIMEOUT_S = 10.0

#: New. `web_search` has no timeout in RRRobot (`docs/rules/archive/tools-rrrobot-2026-09-06.md` T3,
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
#: `docs/rules/archive/tools-rrrobot-2026-09-06.md` section 7 flags 12,000 as "large against a
#: 500-token volatile tail" (`REWRITE-PLAN.md:417-425`), and a tool result rides the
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

#: TASK 77 PART C. `brain.app.Config.session_id`'s own default, repeated here
#: because `ToolsConfig.from_env` reads the environment on its own and must
#: land on the same answer the app does.
DEFAULT_SESSION_ID = "reachy"
#: The inner voice's session is the live one plus this suffix
#: (`brain/mind_loop/deliver.py:PROPOSER_SESSION`, "reachy-iv"). It is the
#: robot thinking to itself about its own day, so its memories are its own.
INNER_VOICE_SUFFIX = "-iv"


def memory_sessions(session_id: str) -> tuple[str, ...]:
    """The sessions whose memory writes are the robot's own life.

    The live conversation and its inner voice, and nothing else. See
    `ToolsConfig.memory_sessions` for why this is an allow-list.
    """
    live = (session_id or "").strip()
    if not live:
        return ()
    return (live, live + INNER_VOICE_SUFFIX)

#: Task 32 Part B.1. `enrol_face` reads `faces.json` -- the document
#: `perception/faces_feed.py` writes atomically every tick -- to find the single
#: attentive unknown it is being asked to name. Empty means "the same default
#: perception computes": `$XDG_RUNTIME_DIR/hexapod/faces.json`, else the state
#: directory. `PERCEPTION_FACES_PATH` is read as the fallback name on purpose:
#: it is the name BOTH env files already carry (`deploy/perception.env.example`
#: writes it, `deploy/brain.env.example` reads it for the console route), and a
#: box that has pinned the path once should not have to pin it twice.
DEFAULT_ENROLMENT_FACES_PATH = ""

#: `perception/faces_feed.py:STALE_S`, which is rules 12's "the face snapshot no
#: older than 1.5 s" and the same number `brain/console/api.py:FACES_STALE_S`
#: refuses to serve past. Not re-derived: a tool that named a face from a
#: document the Pi would itself have thrown away would be naming the room as it
#: was, not as it is.
DEFAULT_ENROLMENT_STALE_S = 1.5

#: How long an unconfirmed name lives (task 32 Part B.2). `IDENTITY_LINGER_S`
#: (`perception/people.py`, rules 6, 600 s): past it the room model has stopped
#: believing the person is still about, so a guess at their name has nothing
#: left to attach to. The session rule is the real one and is enforced
#: separately; this is its ceiling.
DEFAULT_ENROLMENT_PROVISIONAL_TTL_S = 600.0

#: The five families this module builds, in registration order. `enrolment` is
#: task 32 Part B's and sorts where the other four already sorted.
CORE_FAMILIES = ("camera", "deep_think", "enrolment", "memory", "web")


def _tier(raw: str | None, default: str) -> str:
    """"a" or "b", and anything else is the default with a warning.

    A typo here would send the camera at a tier the gateway has no config for
    and every call would come back "could not look: KeyError"; the two names
    are the whole of `GatewayConfig.for_tier`.
    """
    value = (raw or "").strip().lower()
    if value in ("a", "b"):
        return value
    if value:
        import logging

        logging.getLogger(__name__).warning(
            "tools: %r is not a tier ('a' or 'b'); using %r", raw, default
        )
    return default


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
    """The five families' knobs. Every field has a working default."""

    # -- which families ----------------------------------------------------
    #: `BRAIN_TOOL_FAMILIES`: a comma-separated subset of `CORE_FAMILIES`, or
    #: empty for all four. A family named here that this module does not build
    #: is ignored with a warning; a family left out is simply not registered,
    #: which is a supported state (`ToolRegistry.specs` renders what is there).
    families: tuple[str, ...] = CORE_FAMILIES

    # -- camera ------------------------------------------------------------
    camera_url: str = DEFAULT_CAMERA_URL
    #: The tier the describe call goes to. `b` by default (the decision and
    #: `REWRITE-PLAN.md:637`); `camera_detail_tier` is where a call that asks
    #: for `detail` goes instead.
    camera_tier: str = DEFAULT_CAMERA_TIER
    camera_detail_tier: str = DEFAULT_CAMERA_DETAIL_TIER
    camera_fetch_timeout_s: float = DEFAULT_CAMERA_FETCH_TIMEOUT_S
    camera_deadline_s: float = DEFAULT_CAMERA_DEADLINE_S
    camera_max_px: int = DEFAULT_CAMERA_MAX_PX
    camera_max_bytes: int = DEFAULT_CAMERA_MAX_BYTES
    camera_max_tokens: int = DEFAULT_CAMERA_MAX_TOKENS
    camera_jpeg_quality: int = DEFAULT_CAMERA_JPEG_QUALITY

    # -- deep_think --------------------------------------------------------
    #: The wall clock the thinking stream may spend, `BRAIN_DEEP_THINK_WALL_S`
    #: (or the older `BRAIN_DEEP_THINK_DEADLINE_S`, which meant the same
    #: thing). It is the tool's own cap and the request's `deadline_s`.
    deep_think_wall_s: float = DEFAULT_DEEP_THINK_WALL_S
    #: `thinking_token_budget` on the request: vLLM closes `</think>` here.
    deep_think_thinking_budget: int = DEFAULT_DEEP_THINK_THINKING_BUDGET
    #: `max_tokens`: the thinking budget and the answer share it.
    deep_think_max_tokens: int = DEFAULT_DEEP_THINK_MAX_TOKENS

    # -- web ---------------------------------------------------------------
    web_fetch_timeout_s: float = DEFAULT_WEB_FETCH_TIMEOUT_S
    web_search_timeout_s: float = DEFAULT_WEB_SEARCH_TIMEOUT_S
    web_max_bytes: int = DEFAULT_WEB_MAX_BYTES
    web_max_text: int = DEFAULT_WEB_MAX_TEXT
    web_max_results: int = DEFAULT_WEB_MAX_RESULTS

    # -- memory ------------------------------------------------------------
    memory_ledger_source: str = DEFAULT_MEMORY_LEDGER_SOURCE
    #: TASK 77 PART C. **The sessions whose memory writes are the robot's.**
    #:
    #: `remember_fact`, `note_curiosity` and `mark_moment` write durable rows
    #: -- a keyed `state` row for the first two, a recallable `ledger` row for
    #: all three -- and until this field existed they wrote them for whoever
    #: called them, including a bench harness. 13 of the 69 memory-tool ledger
    #: rows in gx10-1's store were written by probe sessions (`parte-probe`,
    #: `history-probe`, `partE-baseline`, `ceiling-4`, `per-turn-8`,
    #: `per-turn-8b`, `t22-probe`, `bench19-speak`, `bench-73-d4-111722`) and
    #: two of them -- `partE-baseline`, 2026-09-06T21:27:40Z -- are the
    #: kitchen light and the 2 pm delivery Ryan is still being told about
    #: seventeen days later. One of them, from `t22-probe`, is a false durable
    #: fact about him.
    #:
    #: The list is an ALLOW-list and not a bench blocklist on purpose: the
    #: probe session names in that store are `t22-probe`, `fold-probe`,
    #: `per-turn-8b`, `ceiling-4`, `bench19-speak`, `partE-baseline` and a
    #: dozen more, and no prefix rule covers them. What *is* nameable is the
    #: robot's own life: `BRAIN_SESSION_ID` (the live conversation) and its
    #: inner voice, `<session>-iv` (`mind_loop/deliver.py:PROPOSER_SESSION`).
    #: Anything else is a harness and its memories are not the robot's.
    #:
    #: Empty means "no scope configured", which admits every session -- the
    #: behaviour before this task, and what a test that does not care gets.
    memory_sessions: tuple[str, ...] = ()
    #: **BRIEF 317: `BRAIN_MIND_STORY_RECALL`, AND IT IS ON.** `recall_memory`
    #: gains the autobiography's two levels -- `kind="day"` (an L1 episode or
    #: an archived vivid day) and `kind="week"` (a chapter) -- backed by
    #: `mind.episodic.recall`, which had no caller at all before this. They
    #: rank LAST inside `any` and they are never on the turn's automatic path
    #: (`brain/context/recall.py` reads no `episodic` row).
    #:
    #: ON because the three levels have been WRITTEN nightly since task 18
    #: with nothing able to read them back, so the knob's whole purpose is the
    #: way BACK: off, `recall_memory` is the pre-317 tool exactly -- the four
    #: old kinds, no `until`, the old scope line -- and the nightly keeps
    #: writing days and chapters that nobody asks for.
    #:
    #: Read through `_flag`, the ALLOWLIST (1/true/yes/on), and read under the
    #: SAME NAME on `MindConfig` so `/health.mind` publishes it from the
    #: running child. `social_moment` states that precedent and the reason.
    story_recall: bool = True
    #: BRIEF 533: `BRAIN_HISTORY_ROBOT_LABEL`, the robot's name on its own
    #: lines in the history, so `recall_memory`'s conversation lines name it
    #: as the history and the turn's recall block do. Empty is the history's
    #: own default; `resolve` takes the app's `history_robot_label`.
    robot_label: str = ""

    # -- enrolment ---------------------------------------------------------
    enrolment_faces_path: str = DEFAULT_ENROLMENT_FACES_PATH
    enrolment_stale_s: float = DEFAULT_ENROLMENT_STALE_S
    enrolment_provisional_ttl_s: float = DEFAULT_ENROLMENT_PROVISIONAL_TTL_S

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
            camera_tier=_tier(get("BRAIN_CAMERA_TIER"), DEFAULT_CAMERA_TIER),
            camera_detail_tier=_tier(
                get("BRAIN_CAMERA_DETAIL_TIER"), DEFAULT_CAMERA_DETAIL_TIER
            ),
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
            deep_think_wall_s=_float(
                get("BRAIN_DEEP_THINK_WALL_S") or get("BRAIN_DEEP_THINK_DEADLINE_S"),
                DEFAULT_DEEP_THINK_WALL_S,
                low=1.0,
            ),
            deep_think_thinking_budget=_int(
                get("BRAIN_DEEP_THINK_THINKING_BUDGET"),
                DEFAULT_DEEP_THINK_THINKING_BUDGET,
                low=32,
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
            enrolment_faces_path=(
                get("BRAIN_ENROLMENT_FACES_PATH")
                or get("PERCEPTION_FACES_PATH")
                or DEFAULT_ENROLMENT_FACES_PATH
            ),
            enrolment_stale_s=_float(
                get("BRAIN_ENROLMENT_STALE_S"), DEFAULT_ENROLMENT_STALE_S, low=0.1
            ),
            enrolment_provisional_ttl_s=_float(
                get("BRAIN_ENROLMENT_PROVISIONAL_TTL_S"),
                DEFAULT_ENROLMENT_PROVISIONAL_TTL_S,
                low=1.0,
            ),
            token=get("BRAIN_TOKEN") or "",
            memory_sessions=memory_sessions(get("BRAIN_SESSION_ID") or DEFAULT_SESSION_ID),
            story_recall=_flag(get("BRAIN_MIND_STORY_RECALL"), True),
            robot_label=(get("BRAIN_HISTORY_ROBOT_LABEL") or "").strip(),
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
        # TASK 77 PART C: the app's own `session_id` wins, the same way `token`
        # does -- `brain.app.Config` has already read `BRAIN_SESSION_ID` and a
        # `ToolsConfig` built from a bare environment would not have.
        session = getattr(config, "session_id", None)
        if session:
            sessions = memory_sessions(str(session))
            if sessions != resolved.memory_sessions:
                resolved = dataclasses.replace(resolved, memory_sessions=sessions)
        # BRIEF 533: the app's history label wins, as `session_id` does.
        label = str(getattr(config, "history_robot_label", "") or "")
        if label and label != resolved.robot_label:
            resolved = dataclasses.replace(resolved, robot_label=label)
        return resolved
