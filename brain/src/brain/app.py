"""`uv run brain`: one asyncio process, the store, the gateway, `/robot`.

Task 08 Goal 1: "`brain/` runs as one asyncio process, `uv run brain`, serving
`/robot` on a configurable port, backed by the store and the model gateway,
with Tier A and Tier B reached over loopback."

What starting the brain does, in order:

1. Read the config: the process environment over an env file (`--env-file`,
   default `.env` beside the repo root), over the defaults below.
2. Open the store. **This process is the store's owner and the only one that
   opens the file for writing** (`docs/contracts/store.md`, Scope). Every
   other process reaches the same four methods over the unix socket started
   in step 3.
3. Start the store socket server, if its directory exists. A missing
   `/run/hexapod` is logged and skipped rather than fatal: perception is a
   later slice and a brain with no socket still serves the robot.
4. Reconcile the boot: non-terminal runs in the store become `error`
   (`docs/rules/brain-core.md` section 1, ops-6).
5. Build the gateway, with the store's `ledger` table as its sink, and load
   the recall embedder into this process (task 11 Part C; ~170 ms once, so no
   turn pays it). A box with no bge-small snapshot degrades to the hash
   embedder with a warning, and `/health` says which one it got.
6. Build the tool registry and register the four core families, **before the
   alignment** (task 12, the closing additions). The chat template renders the
   tool definitions at the head of the system message, so the tools text is
   part of the prefix the alignment has to seal; a registry built after
   `_align` sealed a prompt nobody sends.
7. Render the daily prelude into the stable prefix after the bootstrap files
   (task 11 Part D.2), then align that prefix against Tier A's `/tokenize`
   **with the registry's `tools` on the count**, once, logging the count
   before and after (task 08 Part D.3). A tier that is
   down is logged and the unaligned prefix is used; the brain still answers.
   The `SELF.md` / `ROOM.md` view hook is registered here too, and both files
   are rendered once (task 11 Part D.3).
8. Build the run engine with the three gates in order behind it
   (task 11 Part B, every mode `shadow` by default: the gate decides, the
   `ledger` records the ruling, the turn runs anyway), the structural-silence
   hold, and recall -- the block on the way in, the `embeddings` row after
   each `turns` row.
9. Mount the voice gateway's `/v1/realtime` on the same app (task 09 Part C;
   `REWRITE-PLAN.md` 6.2, "the gateway is a module inside the brain
   process"). No engine is contacted here: the STT socket is opened per
   client and the TTS client on the first clause, so a brain with neither
   engine up still serves `/robot`.
10. Serve `/robot`, `/v1/realtime` and `/health` with uvicorn, on one
   listener of one app per (host, port): the brain's port (18792) and the
   voice port (18800, the Pi's `CORTEX_WS_URL` default), each on every
   address `BRAIN_HOST` names (it takes a comma-separated list, so the
   deployed brain answers the robot on the LAN and its own unit's health
   barriers on 127.0.0.1 without binding 0.0.0.0).

11. Warm the prefix: one synthetic turn on the aligned prefix **carrying the
   registry's `tools`**, spawned on the ASGI lifespan's startup so it runs with
   the listener already up. `/health` answers 200 with `status: "warming"`
   until it finishes and `"ok"` after (task 10 Part A.3;
   `BRAIN_PREFIX_WARM=0` skips it). Task 09 finding 11: the first turn after a
   restart paid 6.6 s for a cold prefix, and it was a person's. Task 12 Part E
   finding 2 is the same bill paid twice, because the warm sent no `tools`:
   this model's chat template renders the tool definitions *before* the system
   content, so a warm without them warms a prompt that shares its first three
   tokens with the turn's and nothing after
   (`bench/12/partE/warmfix-00-tokenize-divergence.txt`). Since the closing
   additions the alignment counts that text too, so the whole tools-bearing
   system message ends on a block boundary: 15,680 tokens on this box against
   14,112 before (`bench/12/realign/00-aligned-totals.txt`).

Shutdown reverses it: uvicorn stops, every live run is aborted, the gateway's
pools close, the socket server stops, the store closes.
"""

from __future__ import annotations

import argparse
import asyncio
import collections
import contextlib
import dataclasses
import functools
import logging
import math
import os
import pathlib
import re
import sys
import time
from collections.abc import Awaitable, Callable, Mapping
from typing import TYPE_CHECKING, Any
from zoneinfo import ZoneInfo

from . import __version__
from .boot_engine import OWED_ALIGN, OWED_WARM, BootEngine
from .boot_probes import BootProbes
from .context import blocks as _blocks
from .context import bootstrap as _bootstrap_mod
from .context import history as _history_mod
from .context.align import DEFAULT_TIER_A_LOG, AlignmentError, alignment_health
from .context.emotion_tags import BRACKET_COUNTS
from .context.history import DEFAULT_FOLD_BACKSTOP_BLOCKS as HISTORY_FOLD_BACKSTOP_BLOCKS
from .context.history import DEFAULT_FOLD_SILENCE_S as HISTORY_FOLD_SILENCE_S
from .context.history import DEFAULT_LAYOUT as HISTORY_LAYOUT
from .context.history import DEFAULT_ROBOT_LABEL as HISTORY_ROBOT_LABEL
from .context.history import DEFAULT_SUMMARY_DEADLINE_S as HISTORY_SUMMARY_DEADLINE_S
from .context.history import DEFAULT_SUMMARY_MAX_TOKENS as HISTORY_SUMMARY_MAX_TOKENS
from .context.history import HISTORY_LAYOUTS, LAYOUT_PER_TURN, SUMMARY_HELD_RETRY_S, history_ceiling
from .context.history import SUMMARY_FRACTION as HISTORY_SUMMARY_FRACTION
from .context.history import SUMMARY_S_PER_INPUT_TOKEN as HISTORY_SUMMARY_S_PER_INPUT
from .context.history import SUMMARY_S_PER_OUTPUT_TOKEN as HISTORY_SUMMARY_S_PER_OUTPUT
from .context.recall import DEADLINE_S as _RECALL_DEADLINE_S
from .context.warm_loop import PREFIX_WARM_PERIOD_S, PeriodicWarm
from .engine_reverify import EngineReverify
from .gateway_voice import VoiceConfig
from .gateway_voice import protocol as voice_protocol
from .gateway_voice.anchors import ANCHORS as VOICE_ANCHORS
from .gateway_voice.clip_ring import CLIP_RING as VOICE_CLIP_RING
from .gateway_voice.driven import on_speech_unverified
from .gateway_voice.floor import SPEECH_COUNTS as VOICE_SPEECH_COUNTS
from .gateway_voice.ingest import INGEST
from .gateway_voice.offline import OFFLINE as VOICE_OFFLINE
from .gateway_voice.playback import PLAYBACK as VOICE_PLAYBACK
from .gateway_voice.presynth import presynth_counts
from .gateway_voice.second_pass import REFUSALS as SECOND_PASS_REFUSALS
from .gateway_voice.second_pass import SERVED_MODEL as SECOND_PASS_SERVED
from .gateway_voice.tier_b_yield import TIER_B_YIELD, exchange_chain
from .gateway_voice.vadratio import VAD_TURNS
from .integrations import (
    BOOT_PROBE_BUDGET_S,
    DEFAULT_INTEGRATIONS_ENV,
    FIRST_PROBE_S,
    MAX_INTERVAL_S,
    MIN_INTERVAL_S,
    PROBE_TIMEOUT_S,
)
from .row_keys import (
    ROOM_ANON_SUPPRESSED,
    ROOM_TS,
    STAGES_MODE,
    STAGES_STATE_KEY,
    SWALLOWED_EXC_SHA8,
    SWALLOWED_EXC_TYPE,
    SWALLOWED_EXCEPTION_EVENT,
    SWALLOWED_SESSION_ID,
    SWALLOWED_SINCE_START_S,
    SWALLOWED_SITE,
    SWALLOWED_SITE_BRIEFING_FAMILY_BOOT,
    SWALLOWED_SITE_HISTORY_RESEAL,
    SWALLOWED_SITE_HISTORY_ROW,
    SWALLOWED_SITE_MIND_ATTACH,
    SWALLOWED_SITE_NIGHTLY_ATTACH,
    SWALLOWED_SITE_PREFIX_WARM,
    SWALLOWED_SITE_SCROBBLER_SOURCE,
    SWALLOWED_SITE_WARM_OUTER,
    SWALLOWED_SOURCE,
    SWALLOWED_WRITER,
    SYSTEM_SHA,
    VOCAB_CHANGES_LAST_HOUR,
    VOCAB_SIZE,
    VOCAB_STATE_KEY,
    VOCAB_TIERS,
    WARM_SEALED_TAIL,
    WARM_TAIL_FALLBACK,
    system_sha,
)
from .speaking_state import writer as speaking_writer
from .speech_onset import writer as onset_writer
from .store import holders as _holders
from .tools import DEFAULT_TOOL_TIMEOUT_S, ToolRegistry
from .tools.memory import recall_budgets as _recall_budgets
from .turn import sampling as _sampling_table
from .turn.directive_echo import COUNTS as DIRECTIVE_COUNTS
from .turn.echo import DEFAULT_HOLD_MS as ECHO_GUARD_HOLD_MS
from .turn.echo import DEFAULT_SIMILARITY as ECHO_GUARD_SIMILARITY
from .turn.engine import (
    DEFAULT_THINKING,
    DEFAULT_THINKING_BUDGET,
    MAX_TOOL_ITERATIONS,
    tool_iterations,
)
from .turn.gates import GateConfig, read_room
from .turn.pacing import PROGRESS, PacingConfig
from .turn.sampling import TurnSampling

if TYPE_CHECKING:  # BRIEF 724: `build_assembler`'s annotations only
    from .context import ContextAssembler

log = logging.getLogger("brain.app")

#: `BRAIN_TOOL_REALIGN_MIN_S`: the floor between two runtime realigns of the
#: stable prefix (task 12, closing addition 1). Five minutes. An integration
#: probe fires every 600 s when it is healthy (`HEALTHY_INTERVAL_S`; it was
#: the 10 s retry floor until 2026-10-14), and a realign is up to ten
#: `/tokenize` POSTs plus one warm turn on Tier A; a family that flaps must
#: cost that once per window, not once per probe. The startup alignment and
#: the 04:00 rebuild are not throttled by it -- they happen once.
TOOL_REALIGN_MIN_S = 300.0

#: `BRAIN_HISTORY_RESEAL_MIN_S`: the floor between two history reseals of one
#: session's region (task 13 Part E). The same lever the tools realign has, and
#: for the same reason -- a reseal is up to ten `/tokenize` POSTs plus one warm
#: turn -- but a tenth of the window, because this one is driven by the
#: conversation rather than by a probe, and a person talking to the robot for
#: five minutes must not be made to wait a window for the seal to catch up. A
#: region that outgrows its padding inside the window keeps serving the old
#: seal, which costs a prefix that ends off a block boundary and nothing else.
HISTORY_RESEAL_MIN_S = 30.0

#: `docs/contracts/body-protocol-v1.md` section 1: the Pi's `REACHYD_URL`
#: default is `ws://localhost:18792/robot`, so the contract's port is 18792.
DEFAULT_PORT = 18792

#: THE SHUTDOWN BUDGET (task 36 Part A.2), in seconds, and it is a decision.
#:
#: Until this landed the brain had no bound at all: `systemctl stop brain` on
#: 2026-09-13T21:34:19.097Z was the first stop of this service by its unit in
#: its life and it ended in SIGKILL on all three processes 30 s later, unit
#: state `failed` (results 35, "The brain does not stop cleanly"). Every
#: restart-as-publish before it had ended the same way.
#:
#: WHY 5 s, and not the 0.3 s a clean stop actually costs. Measured on this
#: box against a throwaway brain (`bench/36/partA/repro_sigterm.sh`, no
#: store-socket client): SIGTERM to exit **0.306 s**, rc 143. The budget is
#: sixteen times that because three things in the path are allowed to be slow
#: and none of them is a hang:
#:   * a TTS chunk in flight. `RunEngine.aclose` aborts every live run and
#:     awaits its drive task (`turn/engine.py:517-528`); the drive task is
#:     cancelled, not waited for, so the cost is one cancellation delivered
#:     through httpx, not the rest of the clause. Task 33 A.3.6's first-chunk
#:     p50 is 586.4 ms and a whole clause chunk is under two seconds, so even
#:     if a chunk were waited for it fits.
#:   * the store's writer. `Store.close` takes a `threading.RLock`
#:     (`store/store.py:169-174`) that a worker thread can be holding for the
#:     length of one SQLite write. Writes here are milliseconds; a pathological
#:     one is not.
#:   * the store socket's clients. Ended from `StoreServer.stop` in one loop
#:     turn now (Part A.1), rather than waited for forever.
#: Under 5 s and a run mid-stream would start losing its abort; over 5 s and
#: the robot is deaf and mute for longer than the thing being fixed.
#:
#: `BRAIN_SHUTDOWN_TIMEOUT_S` overrides it. `deploy/brain.service`'s
#: `TimeoutStopSec` is the OUTER guard and is deliberately larger; see the
#: unit file.
DEFAULT_SHUTDOWN_TIMEOUT_S = 5.0

#: The share of the budget uvicorn is given to drain connections and ASGI
#: tasks before the lifespan teardown starts -- `uvicorn.Config
#: (timeout_graceful_shutdown=)`, which bounds `Server._wait_tasks_to_complete`
#: (`uvicorn/server.py:287-292`; with the default `None` that `asyncio.wait_for`
#: never fires and one stuck connection is a permanent hang).
#:
#: 2 s of the 5. Measured on the live stop: uvicorn's "Shutting down" at
#: 21:34:19.097Z and BOTH sockets closed by 21:34:19.199Z -- the body socket
#: and the voice socket, 102 ms for the pair, and uvicorn's own fixed
#: `await asyncio.sleep(0.1)` after `connection.shutdown()` is most of it.
#: The rest of the budget belongs to the teardown, which is where the work is.
DEFAULT_SHUTDOWN_DRAIN_S = 2.0

#: BRIEF 878 (`docs/architecture/personality.md` section 3): the store closes
#: after everything that reads or writes it has stopped. EVERY attribute of
#: `Brain` handed the store (or the brain itself) is named here with the stop
#: step that stops it, each ordered before `stop.store`, or in
#: `STORE_INERT` with why it has nothing to stop. `tests/rules/
#: test_878_the_store_closes_after_its_holders.py` reads `app.py`'s wiring: a
#: new holder with no entry, or an entry whose step is not before
#: `stop.store`, is red.
STORE_HOLDERS: dict[str, str] = {
    "scheduler": "scheduler",
    "boot_probes": "warm",
    "engine_reverify": "warm",
    "mind_reseal": "warm",
    "periodic_warm": "warm",
    "curiosity_answers": "warm",
    "gaze_relay": "gaze_relay",
    "rest_watch": "rest_watch",
    "body_app_start": "body_app_start",
    "social_moment_task": "social_settling",
    "social_scene": "social_scene",
    "gates": "gates",
    "social_gate": "gates",
    "body_telemetry": "body_telemetry",
    "exchange_appraisal": "stop.exchange_appraisal",
    "afterthought": "stop.afterthought",
    "late_context": "stop.late_context",
    "asked_again": "stop.asked_again",
    "voice_admission": "stop.voice_admission",
    "close_look": "stop.close_look",
    "look_first": "stop.look_first",
    "social_answerer": "stop.social_answerer",
    "warm_memory": "stop.warm_memory",
    "cut_lines_task": "stop.cut_lines_task",
    "_page_rows_day": "stop._page_rows_day",
    "_page_card_day": "stop._page_card_day",
    "integrations": "stop.integrations",
    "engine": "stop.engine",
    "gateway": "stop.gateway",
    "store_server": "stop.store_socket",
    "mind": "stop.mind",
    "views": "stop.views",
    "nightly": "stop.nightly",
    "loop_watch": "stop.loop_watch",
}

#: BRIEF 878: holders with no task or thread of their own -- each is called on
#: the loop (or inside a write) by something stopped above, so it cannot touch
#: the store after its caller has stopped.
STORE_INERT: dict[str, str] = {
    "camera_look_ms": "a number read once at boot",
    "tool_families": "tools, run by a turn (stop.engine)",
    "assembler": "the context's assembly, called by a turn (stop.engine)",
    "look_at": "a frame tap in the broadcast chain, called by a turn",
    "emotion": "a frame tap in the broadcast chain; its row goes on the writer",
    "app": "the body's routes, served by uvicorn and drained before the teardown",
    "identity": "read when the body connects, on the loop",
    "mute": "a switch called by the hub, on the loop",
    "social_moment": "the moment's object; its task is social_moment_task",
    "mood_push": "a store hook, run inside a write",
    "console": "routes served by uvicorn, drained before the teardown",
    "prelude": "the prelude's text, read by the assembler",
    "rewarm": "a callable the warm calls (stop at `warm`)",
    "_social_store_reads": "the social layer's read-ahead, called by its tasks",
}

#: BRIEF 878: the holders stopped by `_stop_held`, in this order, each the step
#: `stop.<name>`, after `stop.realign` and before the gateway closes.
HELD_STOPS: tuple[str, ...] = (
    "exchange_appraisal", "afterthought", "late_context", "asked_again",
    "voice_admission", "close_look", "look_first", "social_answerer",
    "warm_memory", "cut_lines_task", "_page_rows_day", "_page_card_day",
)


def _attr_values(obj: Any) -> list[Any]:
    try:
        return list(vars(obj).values())
    except TypeError:
        return []


def _held_tasks(obj: Any) -> list[asyncio.Task[Any]]:
    """The asyncio tasks `obj` holds: itself, its attributes, the items of
    its containers, and the attributes of those items (a per-turn record's
    `task`). An attribute that is another object (its gateway, its store) is
    NOT entered: that object is its own holder with its own step."""
    if isinstance(obj, asyncio.Task):
        return [obj]
    found: list[asyncio.Task[Any]] = []
    for value in _attr_values(obj):
        if isinstance(value, asyncio.Task):
            found.append(value)
        elif isinstance(value, (dict, list, tuple, set, frozenset, collections.deque)):
            items = list(value.values()) if isinstance(value, dict) else list(value)
            for item in items:
                if isinstance(item, asyncio.Task):
                    found.append(item)
                else:
                    found.extend(v for v in _attr_values(item) if isinstance(v, asyncio.Task))
    return found


async def _stop_held(obj: Any, hold: Any = None) -> None:
    """BRIEF 878: one holder of the store stopped: its tasks cancelled and
    awaited, then the threads its work started (`hold`) awaited, new ones
    refused. Bounded by `Brain.shutdown`'s one budget, no timer here."""
    me = asyncio.current_task()
    for task in _held_tasks(obj):
        if task is me or task.done():
            continue
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await task
    if hold is not None:
        await hold.stop()
DEFAULT_HOST = "127.0.0.1"
DEFAULT_STORE_PATH = "~/.local/share/hexapod/hexapod.db"
DEFAULT_PROMPTS_ROOT = "prompts"
#: **THERE IS NO CODE DEFAULT FOR EITHER TIER'S ADDRESS**, which is why there
#: is no `DEFAULT_TIER_A_URL` here any more. Until 2026-10-13 this module
#: carried loopback `:8000` and `:8004` and `Config.from_env` handed them to
#: any process whose env file had not set the names. NEITHER PORT IS WHAT THIS
#: BOX SERVES: on gx10-1 the engine is on 18300 and Tier B is on gx10-2 at
#: `:8004` OVER THE NETWORK, both set explicitly in `~/.config/hexapod/
#: brain.env`, so the two constants were addresses pointing at nothing on this
#: host. That is the fault class 147 B.2 exists to close -- it turns "you
#: forgot to configure me" into a connection attempt against whatever happens
#: to be on a loopback port, which fails late, in a different subsystem, with
#: a message about the wrong thing.
#:
#: `DEFAULT_HOST` above is NOT the same kind of thing and keeps its default: it
#: is a BIND address, which is this box's own and therefore knowable, where a
#: service's address is a fact about another process that this module cannot
#: know. The tier MODEL NAMES (`tier_a_model`) keep theirs for the same reason
#: the gateway's do: nothing can be reached by a model name, and a wrong one
#: fails on the first call with the engine's own message.



def objects_list_health(store: Any) -> dict[str, Any] | None:
    """BRIEF 702b (5): `/health.perception.objects_list`, the detector's
    list size and its changes in the last hour, read off perception's
    `state.perception.objects.vocabulary` (one keyed read). None with no
    row: the baked detector writes none."""
    try:
        got = store.get("state", VOCAB_STATE_KEY) if store is not None else None
    except Exception:  # noqa: BLE001 - the surface must not fail
        return None
    body = got.get("json") if isinstance(got, dict) else None
    if not isinstance(body, dict):
        return None
    tiers = body.get(VOCAB_TIERS) if isinstance(body.get(VOCAB_TIERS), dict) else {}
    return {"size": body.get(VOCAB_SIZE),
            "changes_last_hour": body.get(VOCAB_CHANGES_LAST_HOUR),
            "tiers": {k: len(v) for k, v in tiers.items() if isinstance(v, dict)},
            "at": body.get("at")}


def perception_stages_health(store: Any) -> dict[str, Any] | None:
    """BRIEF 745 (2): `/health.perception.stages`, perception's own
    `state.perception.stages` row (mode, the failed build's last traceback
    line, attempts, the process's start and pid). None with no row: a
    perception before 745 writes none. Never raises."""
    try:
        got = store.get("state", STAGES_STATE_KEY) if store is not None else None
    except Exception:  # noqa: BLE001 - the surface must not fail
        return None
    body = got.get("json") if isinstance(got, dict) else None
    return dict(body) if isinstance(body, dict) else None


class BrainUnconfigured(ValueError):
    """A tier's URL is absent, and this module has NO default for one.

    Task 147 B.2, already ruled: a service URL is read from the environment
    with no code default, or its absence fails loudly. A hardcoded
    `192.168.200.2` outlived the cable it named and every consumer carrying it
    went on calling a dead host while each one's own health check passed; an
    address a box cannot know is one this module must not invent.

    A plain `ValueError`, exactly as `gateway.types.GatewayUnconfigured` is and
    for the same reason: this is something the OPERATOR did not do, not
    something an engine did, and a caller that only guards against bad
    arguments still catches it.

    Raised by `_require_tier_urls` from `config_from` -- the BOOT path, where
    somebody is watching -- and never per call. NOT from `Config.from_env`:
    see `_require_tier_urls`' own docstring for why, and
    `tests/rules/test_tier_url_required.py` for the measurement behind it.
    """

#: Task 10 Part A.3, the warm turn's user text. Short, harmless, and never
#: persisted: it goes straight to the gateway, so it reaches no session, no
#: `turns` row and no robot. Task 09 finding 11: a cold prefix cost 6.6 s on
#: the first turn after a brain restart (`cached 0` against `cached 14112` on
#: every turn after it), and that turn was a person's.
WARM_TEXT = "Say ok."

#: Task 11 Part C: the voice recall budget, `docs/rules/brain-core.md`
#: section 11 ("Recall voice deadline"). Carried from the module that owns it
#: so the default cannot drift from the rule.
RECALL_DEADLINE_S = _RECALL_DEADLINE_S

#: The warm turn's own deadline. Generous: on a cold prefix task 09 measured
#: 6.6 s for the first turn, and a warm-up that gave up before the prefix was
#: cached would have cost the start time without buying the cache.
WARM_DEADLINE_S = 120.0

#: **The warm's priority, task 18's 2026-09-07 ruling.** It was 0 -- the turn's
#: own priority -- from task 10 Part A.3 until the engine-contention audit of
#: Ryan's spoken sessions (`docs/results/18-mind-slice-2.md`, "Engine
#: contention during Ryan's spoken sessions"), which measured this call
#: straddling roughly HALF the replies' audio windows in every session, at p50
#: 3.5-4.7 s and up to 12.4 s -- 76 to 77 of them in each of the long sessions
#: -- and immune to both halves of the yield rule for the same reason: at
#: priority 0 it is not ambient, so `ModelGateway._check_ambient_hold` does not
#: hold it and `abort_ambient` does not abort it.
#:
#: The ruling, verbatim: "the per-turn seal's background warm runs at the held
#: priority (1), so the speech hold defers it until the last audio chunk is
#: out, and it is never issued while a reply's audio is streaming; it still
#: runs before the next turn is likely, and if a turn arrives first the turn's
#: own prefill does the work."
#:
#: Priority 1 is what makes the deferral structural rather than polite: even if
#: `Brain._defer_warm` below were forgotten, the gateway's own check would
#: refuse the call. The warm is the one piece of work where being dropped costs
#: nothing at all -- the prefix it would have cached is cached by the next real
#: turn's own prefill, and that turn is a person's, which is why the drop is
#: preferred to running it behind the reply.
WARM_PRIORITY = 1

#: BRIEF 383 (3): how many align + reseal + re-warm passes one realign task
#: runs before it stops chasing a registry that keeps moving. Pass 2 is the
#: one 2026-11-07 needed (roon registering during home_assistant's re-warm);
#: a third covers a third family in the same boot burst. Past it the task
#: stops, marks `unsettled`, and `/health.prefix_tools_differ` says so.
REALIGN_MAX_PASSES = 3

#: BRIEF 407: how many late families `/health.boot_seal` keeps, newest last.
LATE_FAMILIES_KEPT = 20

#: BRIEF 488 (3): `Brain._align`'s "read the specs yourself" default. Not
#: `None`, which is a real reading: an empty registry's `warm_tool_specs()`.
_SPECS_UNREAD: Any = object()


# ---------------------------------------------------------------------------
# Task 36 Part K: the engine is the record.
#
# K.1's finding, from task 36 E.3 item 2: `deploy/models.lock` pinned
# `unsloth/Qwen3.8-27B-NVFP4@57926bac` while `GET /v1/models` answered
# `qwen3.8-flash-next` rooted at a `RadixArk--Qwen3.8-Flash-Next-NVFP4`
# snapshot, and had done for two days. A manifest says what is on the disk.
# Only the engine says what is loaded. So the brain asks the engine at every
# start and writes the answer down beside its own commit.
#
# One `ledger` row per start, `source='gateway'`. That is the source
# `reseal_history` and `RunEngine._record_stripped_cues` already use for "this
# side of the process", and the store contract's `ledger.source` list has no
# `deploy` or `boot` value to add without a migration this task does not need
# (`docs/contracts/store.md`, "the twenty-five values, and what a new one
# costs": widening the CHECK is a full rebuild of `ledger` and of the external
# -content FTS5 index over it).
# ---------------------------------------------------------------------------

#: The row's event name. One constant, shared by the writer and every reader:
#: CLAUDE.md, "a reader and a writer share the key as one constant, never as
#: two strings" -- the `pcm_sec`/`pcm_seconds` shape that has now cost five
#: findings. Read it back with
#: `select json from ledger where json_extract(json,'$.event')='brain_started'`
#: (results 35 W.8: the query is `json_extract(json,'$.event')`, not `event`).
BRAIN_STARTED_EVENT = "brain_started"

#: K.3's row. Not an exception and not a refusal to start: the robot serving a
#: model the manifest does not name is a fact to record, not a reason to be
#: silent, and a brain that refused to start over a stale text file would take
#: the robot down for a bookkeeping error.
MODELS_LOCK_DISAGREE_EVENT = "models_lock_engine_disagree"

#: TASK 111 D.5, 2026-09-26. There are TWO model-lock checks in this brain and
#: until now only one of them could write a row, so the rows could not say which
#: had spoken. `compare_lock_to_engine` below asks `GET /v1/models`;
#: `engine_boot.compare_boot` parses the container's own boot log. Every
#: `models_lock_engine_disagree` row written from here on carries `check`.
#: **The 52 rows written before this change have the key absent, and every one
#: of them is the probe's**: it was the only writer.
LOCK_CHECK_MODELS_PROBE = "/v1/models probe"
LOCK_CHECK_BOOT_LOG = "docker boot log"

#: TASK 111 D.5. WHERE THE SNAPSHOT THAT WAS COMPARED CAME FROM, on the row.
#: `ModelCard` (vLLM `entrypoints/openai/engine/protocol.py`) has eight fields
#: and no `revision`, `snapshot` or commit, so `/v1/models` `root` is the only
#: snapshot the probe can ever see -- and `root` is `args.model` verbatim. Since
#: the task-58 cutover to the MiaAI launcher that argv is a bare repo id
#: (`$MODEL_ID`, no `--revision`), so the probe's snapshot has been `None` on
#: every boot since 2026-09-22T07:01:27Z: 48 warnings that could not have gone
#: any other way. The cache's own `refs/main` on this host answers it, and the
#: substitution is recorded rather than taken silently -- a qualifier in the
#: DATA, not in the prose, because the row is what a reader has.
SNAPSHOT_SOURCE_PROBE = "/v1/models root"
SNAPSHOT_SOURCE_DISK = "refs/main on disk"

#: TASK 111 D.5. One row per boot verification, agreeing or not. `compare_boot`'s
#: verdict had NO durable sink at all -- `select count(*) from ledger where json
#: like '%lock_agrees%'` was 0, and the same for `block_agrees`, `boot_snapshot`
#: and `engine_verification` -- so it lived only on `/health`, which a restart
#: replaces and nobody reads afterwards. It is written whether or not the check
#: agrees, because "has this check ever agreed" is the question a sink exists to
#: answer; the escalating `models_lock_engine_disagree` row is written BESIDE it
#: when it does not.
ENGINE_BOOT_VERIFIED_EVENT = "engine_boot_verified"

#: BRIEF 417: seconds past the brain's first minute before the engine log is
#: read for that minute's tracebacks, so its last lines have been written.
BOOT_TRACEBACK_FLUSH_S = 5.0

#: Both rows' `ledger.source`, and the module that wrote them.
START_LEDGER_SOURCE = "gateway"
START_LEDGER_WRITER = "brain.app"

#: The lock's label for the files Tier A is expected to load, and the lock
#: itself, relative to the repository root. `deploy/models.lock` is
#: tab-separated: path, sha256, size, req, label, rel, blob, and (427) an
#: optional eighth column, the container that serves the label's files.
MODELS_LOCK_REL = "deploy/models.lock"
MODELS_LOCK_TIER_A_LABEL = "tier-a"
#: 427 (a): the lock `Config.from_env` reads the engine's container from when
#: `BRAIN_ENGINE_CONTAINER` is unset. A module attribute so a test can point it
#: at a fixture.
MODELS_LOCK_PATH = pathlib.Path(__file__).resolve().parents[3] / MODELS_LOCK_REL
#: Docker's own rule for a container name (the one `tools/engine_pin.py` holds).
_CONTAINER_NAME_RE = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*")


def lock_engine_container(lock_path: pathlib.Path,
                          label: str = MODELS_LOCK_TIER_A_LABEL) -> str | None:
    """427 (a): the container `deploy/models.lock` names for `label`. Never raises.

    The eighth column of the lines whose label is exactly `label`. `None` when
    the lock cannot be read, no such line carries one, the lines disagree, or
    the value is not a container name: the caller refuses rather than guess.
    `tools/engine_pin.py` reads the same column the same way.
    """
    try:
        text = lock_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    names = {f[7].strip() for f in (ln.split("\t") for ln in text.splitlines()
                                    if ln and not ln.startswith("#"))
             if len(f) > 7 and f[4] == label and f[7].strip()}
    if len(names) != 1:
        return None
    (name,) = names
    return name if _CONTAINER_NAME_RE.fullmatch(name) else None

#: One bounded GET, once, at start. Never a wait: see `_record_start` for why
#: an unreachable engine must produce a row rather than delay one.
ENGINE_PROBE_TIMEOUT_S = 2.0

#: `git rev-parse` and `git status` cost 1 ms and 10 ms on this box
#: (measured 2026-09-13 in /home/ryan/Repos/Hexapod), but a hung git is not
#: allowed to hold a start.
GIT_TIMEOUT_S = 5.0


def _felt_faults() -> Any:
    """BRIEF 849: the spell and lost-reply rows (imports the mind, so late)."""
    from .mind_loop import felt_faults

    return felt_faults


def _utc_now_iso() -> str:
    """The ledger's timestamp shape, as `scheduler/ledger.py` writes it."""
    import datetime as _dt

    return (
        _dt.datetime.now(_dt.UTC)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


def hf_repo_and_snapshot(root: str | None) -> tuple[str | None, str | None]:
    """Split a served-model root into (repo, snapshot), or (root, None).

    vLLM's `/v1/models` answers `root` with whatever it was launched on. On
    this box that is a resolved HF cache path inside the container --
    `/hf/hub/models--RadixArk--Qwen3.8-Flash-Next-NVFP4/snapshots/7b71...
    -fp8hybrid` -- and `/hf` is a bind mount of `/var/tmp/hf-qwen28`, so the
    *path* is not comparable across the container boundary but the repo and
    the snapshot are. That is the whole reason this compares those two fields
    and not the string: the manifest records host paths and the engine reports
    container paths, and a comparison on the path would report a disagreement
    on every start whether or not one existed.

    A root that is not cache-shaped (`vllm serve unsloth/Qwen3.8-27B-NVFP4`
    with the hub reachable answers the repo id itself) comes back as
    `(root, None)` rather than as a guess.
    """
    if not root:
        return None, None
    parts = [p for p in str(root).split("/") if p]
    repo: str | None = None
    snapshot: str | None = None
    for i, part in enumerate(parts):
        if part.startswith("models--"):
            repo = part[len("models--"):].replace("--", "/", 1)
            if i + 2 < len(parts) and parts[i + 1] == "snapshots":
                snapshot = parts[i + 2]
            break
    if repo is None:
        return str(root), None
    return repo, snapshot


#: A resolved HF snapshot: 40 lowercase hex. Anything else `refs/main` holds is
#: not a snapshot and is not guessed at.
_SNAPSHOT_SHA_RE = re.compile(r"^[0-9a-f]{40}$")


def hf_repo_dir(path: str | None) -> str | None:
    """The hub repo DIRECTORY of a cache path: everything above `snapshots/`.

    `.../hub/models--org--name/snapshots/<sha>/<file>` -> `.../hub/models--org--name`,
    which is the directory that holds `refs/main`. `None` for anything not
    cache-shaped -- the same refusal to guess `hf_repo_and_snapshot` makes when
    it finds no `models--` segment, and for the same reason: a path that is not
    a cache path has no `refs/` beside it and inventing one would read some
    other model's.
    """
    if not path:
        return None
    text = str(path)
    if "/snapshots/" not in text:
        return None
    head = text.split("/snapshots/", 1)[0]
    if not head.rsplit("/", 1)[-1].startswith("models--"):
        return None
    return head


def disk_snapshot(repo_dir: str | None) -> str | None:
    """What `main` resolves to for this repo ON THIS DISK. **Never raises.**

    `<repo_dir>/refs/main` is the HF cache's own record, 40 bytes, written by
    the download that put the snapshot there. It is a SECOND source for the
    snapshot the engine's `/v1/models` cannot report (see
    `SNAPSHOT_SOURCE_DISK`), and it is not the same fact: it says what this
    host's cache would resolve, not what the running engine loaded. That is
    why the source rides the row, and why the authoritative comparison is
    `engine_boot`'s, over the container's own boot log.

    Every failure is `None`: no directory, no `refs/main`, a permissions
    error, a short file, a branch name instead of a sha. `None` is "we could
    not read it", which `compare_lock_to_engine` keeps distinct from "they
    disagree" -- the task-99 G.1 rule, in the one place a file read would
    otherwise turn a missing answer into a wrong one.
    """
    if not repo_dir:
        return None
    try:
        text = (pathlib.Path(repo_dir) / "refs" / "main").read_text().strip()
    except Exception:  # noqa: BLE001 - a start is never worth a file read
        return None
    return text if _SNAPSHOT_SHA_RE.match(text) else None


def engine_identity(base_url: str, *, timeout: float = ENGINE_PROBE_TIMEOUT_S) -> dict[str, Any]:
    """What `GET {base_url}/v1/models` says is loaded. Never raises.

    **An engine that does not answer produces a row that says so**, never an
    absent row and never a guess: `reachable` is `False` and `error` carries
    the exception's text. `id`, `root`, `repo` and `snapshot` stay `None`,
    which is a value and not a blank -- it can never equal a model name, so a
    start with no engine can never be read as agreeing with anything.
    """
    import httpx

    url = base_url.rstrip("/") + "/v1/models"
    started = time.monotonic()
    out: dict[str, Any] = {
        "url": url,
        "reachable": False,
        "error": None,
        "id": None,
        "root": None,
        "repo": None,
        "snapshot": None,
        "max_model_len": None,
        "probe_ms": None,
    }
    try:
        with httpx.Client(timeout=timeout) as client:
            response = client.get(url)
            response.raise_for_status()
            payload = response.json()
        data = payload.get("data") or []
        if not data:
            out["error"] = "/v1/models answered with an empty data list"
        else:
            first = data[0]
            out["reachable"] = True
            out["id"] = first.get("id")
            out["root"] = first.get("root")
            out["max_model_len"] = first.get("max_model_len")
            out["repo"], out["snapshot"] = hf_repo_and_snapshot(first.get("root"))
            if len(data) > 1:
                # Recorded rather than dropped: a second entry means the
                # brain's `served_model_name` selects among them and the row
                # must not imply there was only ever one.
                out["also_served"] = [entry.get("id") for entry in data[1:]]
    except Exception as exc:  # noqa: BLE001 - an engine that is down must not stop the brain
        out["error"] = f"{type(exc).__name__}: {exc}"
    out["probe_ms"] = round((time.monotonic() - started) * 1000.0, 1)
    return out


def engine_endpoint(base_url: str, *,
                    timeout: float = ENGINE_PROBE_TIMEOUT_S) -> dict[str, Any]:
    """835: `engine_identity` plus the build the engine reports (`GET
    /version`, vLLM's `{"version": ...}`), for `engine_boot.read_boot`'s
    endpoint source. Never raises; a missing version is None."""
    out = engine_identity(base_url, timeout=timeout)
    out["version"] = None
    if out.get("reachable"):
        try:
            import httpx

            with httpx.Client(timeout=timeout) as client:
                response = client.get(base_url.rstrip("/") + "/version")
                response.raise_for_status()
                version = response.json().get("version")
            out["version"] = str(version) if version else None
        except Exception:  # noqa: BLE001 - the build is optional
            pass
    return out


def lock_tier_a(lock_path: pathlib.Path,
                label: str = MODELS_LOCK_TIER_A_LABEL) -> dict[str, Any]:
    """What `deploy/models.lock` says Tier A's files are. Never raises.

    Reads the label column exactly, not as a prefix: `check-models.sh --label`
    matches prefixes, and after task 36 K.2 this lock also carries
    `tier-a-unit-not-served` (the model `deploy/tier-a-vllm.service` would
    load, which is on this disk and is not running). A prefix match here would
    fold the two together and report a disagreement that is really two
    manifests agreeing about two different models.
    """
    out: dict[str, Any] = {
        "path": str(lock_path),
        "error": None,
        "files": 0,
        "repo": None,
        "snapshot": None,
        # TASK 111 D.5: the host directory column 1 names, above `snapshots/`.
        # Parsed here because this is the only place that reads those paths, and
        # thrown away until now: it is where `refs/main` lives.
        "repo_dir": None,
        "repos": [],
    }
    try:
        text = lock_path.read_text()
    except Exception as exc:  # noqa: BLE001
        out["error"] = f"{type(exc).__name__}: {exc}"
        return out
    seen: dict[tuple[str | None, str | None], int] = {}
    dirs: dict[tuple[str | None, str | None], str] = {}
    for line in text.splitlines():
        if not line or line.startswith("#"):
            continue
        fields = line.split("	")
        if len(fields) < 5 or fields[4] != label:
            continue
        out["files"] += 1
        key = hf_repo_and_snapshot(fields[0])
        seen[key] = seen.get(key, 0) + 1
        repo_dir = hf_repo_dir(fields[0])
        if repo_dir is not None:
            dirs.setdefault(key, repo_dir)
    if not out["files"]:
        out["error"] = f"no line in the lock carries label {label!r}"
        return out
    # Sorted so the row is stable, and a lock whose `tier-a` lines name more
    # than one snapshot says so rather than reporting whichever came first.
    out["repos"] = sorted(
        ({"repo": repo, "snapshot": snapshot, "files": count,
          "repo_dir": dirs.get((repo, snapshot))}
         for (repo, snapshot), count in seen.items()),
        key=lambda entry: (entry["repo"] or "", entry["snapshot"] or ""),
    )
    if len(out["repos"]) == 1:
        out["repo"] = out["repos"][0]["repo"]
        out["snapshot"] = out["repos"][0]["snapshot"]
        out["repo_dir"] = out["repos"][0]["repo_dir"]
    else:
        out["error"] = (
            f"the lock's {label!r} lines name {len(out['repos'])} different "
            "snapshots"
        )
    return out


def tree_provenance(repo_root: pathlib.Path, *,
                    timeout: float = GIT_TIMEOUT_S) -> dict[str, Any]:
    """The commit this process's own files came from, and what that cannot say.

    **Which source, and why this one.** `git rev-parse HEAD` in the tree the
    *loaded module* was imported from -- `pathlib.Path(__file__).parents[3]`,
    not the process's cwd, because cwd is systemd's `WorkingDirectory=` and
    happens to be the same tree only by arrangement. Task 36 Part E.2
    established that `git rev-parse HEAD` at *trace* time is not the commit a
    process was started on, and took the commit from the reflog at the unit's
    `ExecMainStartTimestamp` instead; HEAD was five commits on from what the
    brain was serving while that was written. That finding does not apply
    here and its fix is not available here: this runs *at* the start instant,
    so HEAD now and HEAD at exec differ only by the milliseconds between
    systemd's exec and this line, and the process cannot read a reflog entry
    for a start that systemd has not finished making.

    **What the row can claim.** That this is what HEAD pointed at in that tree
    when the row was written, with `pid` and `ts` beside it so a reader can
    place it.

    **What it cannot claim, and this is the load-bearing half.** The unit runs
    `uv run brain` from the working tree (`deploy/brain.service`, ExecStart),
    so the bytes this interpreter imported are whatever was on disk at import,
    and *no commit describes them* unless the tree was clean then. `dirty` is
    an honest observation -- `git status --porcelain`, counted at this
    instant -- but it is taken *after* the import, so `dirty: true` proves the
    commit does not describe the running code while `dirty: false` does **not**
    prove that it does: a file written between import and this call reads
    clean and ran anyway. Nothing inside the process can close that gap, which
    is why `tree_verified` is `false` **always**, stated rather than implied,
    exactly as E.2 states it.
    """
    import subprocess

    out: dict[str, Any] = {
        "repo": str(repo_root),
        "commit": None,
        "branch": None,
        "dirty": None,
        "dirty_paths": None,
        "tree_verified": False,
        "commit_source": ("git rev-parse HEAD in the tree this module was "
                          "imported from, read at start"),
        "error": None,
    }

    def _git(*args: str) -> str | None:
        try:
            done = subprocess.run(
                ["git", "-C", str(repo_root), *args],
                capture_output=True, text=True, timeout=timeout, check=False,
            )
        except Exception as exc:  # noqa: BLE001
            out["error"] = f"{type(exc).__name__}: {exc}"
            return None
        if done.returncode != 0:
            out["error"] = ((done.stderr or "").strip()[:200]
                            or f"git {args[0]} exit {done.returncode}")
            return None
        return done.stdout

    head = _git("rev-parse", "HEAD")
    if head is not None:
        out["commit"] = head.strip() or None
    branch = _git("rev-parse", "--abbrev-ref", "HEAD")
    if branch is not None:
        out["branch"] = branch.strip() or None
    status = _git("status", "--porcelain")
    if status is not None:
        paths = [line for line in status.splitlines() if line.strip()]
        out["dirty_paths"] = len(paths)
        out["dirty"] = bool(paths)
    return out


def compare_lock_to_engine(lock: dict[str, Any],
                           engine: dict[str, Any]) -> dict[str, Any]:
    """Do the manifest and the engine name the same model? Never raises.

    Three outcomes, and the third is not the second. `agrees` is `True`,
    `False`, or `None` -- **`None` is a value, not a blank** (task 36 E.2's
    `?`): it means one side could not be read, and it can never equal `False`,
    so "we did not ask" can never be counted as "they disagree".

    **TASK 111 D.5: THE SECOND SOURCE, AND WHY IT IS NOT A SILENT SWAP.**
    `/v1/models` `root` is `args.model` verbatim and `ModelCard` has no
    revision field, so since the task-58 cutover gave the engine a bare repo id
    this probe has had no snapshot to offer: 48 boots in a row warned "same repo
    ... different snapshot: the engine has None", which is not a finding, it is
    the check's own blind spot reported as one. **The engine has not always
    answered None** -- 2 of the 52 rows carry a real 40-char sha, both
    2026-09-21, parsed out of a cache-shaped root -- so the comparison is not
    broken by construction; it is unpassable for THIS ENGINE'S ARGV, and
    rewriting it would be fixing the wrong thing.

    So: when the engine reports NO snapshot **and** the two repos match -- the
    only case in which the substitution is sound, because a repo mismatch is
    already the answer and a cache dir for the wrong repo is the wrong file --
    the lock's own repo directory is asked what `main` resolves to on this disk
    (`disk_snapshot`). Which source answered rides the row as
    `engine_snapshot_source`, `disk_snapshot` carries what the file said, and
    `engine_snapshot` keeps the probe's verbatim answer, unchanged. A reader can
    always tell the engine's own word from this host's cache, which is the whole
    point: they are two different facts, and only the first is authoritative
    about what is loaded. `engine_boot.compare_boot`, over the container's own
    boot log, is the one that is.

    And with neither source readable the verdict is `None`, not `False`: an
    unread snapshot is not a disagreeing snapshot. That is a CHANGE of the
    answer this function used to give in two cases, both of them "nobody knows"
    -- see `tests/rules/test_brain_started_row.py`.
    """
    out: dict[str, Any] = {
        "agrees": None,
        "reason": None,
        "lock_repo": lock.get("repo"),
        "lock_snapshot": lock.get("snapshot"),
        "engine_repo": engine.get("repo"),
        # The probe's own answer, verbatim and never substituted.
        "engine_snapshot": engine.get("snapshot"),
        # TASK 111 D.5: which source the COMPARED snapshot came from, and what
        # this host's cache said. `None` for both means no snapshot was read
        # from anywhere -- including the cases where the disk was deliberately
        # not consulted, which is itself the record that it was not.
        "engine_snapshot_source": None,
        "disk_snapshot": None,
    }
    if not engine.get("reachable"):
        out["reason"] = f"the engine did not answer ({engine.get('error')})"
        return out
    if lock.get("error"):
        out["reason"] = f"the lock could not be read as a Tier A manifest ({lock['error']})"
        return out
    same_repo = lock.get("repo") == engine.get("repo")
    if not same_repo:
        # The repo answers it, and no file is read: a `refs/main` under the
        # lock's own repo dir cannot say anything about the repo the engine is
        # actually serving.
        out["agrees"] = False
        out["reason"] = (
            f"the lock's Tier A files are {lock.get('repo')!r}; the engine is "
            f"serving {engine.get('repo')!r}"
        )
        return out
    engine_snapshot = engine.get("snapshot")
    if engine_snapshot is not None:
        # The engine answered a cache-shaped root: ITS word wins and the disk
        # is not consulted at all. `disk_snapshot` staying `None` on the row is
        # the record that no file was read -- the way back
        # (`deploy/qwen38-flash-recreate.sh`) launches on a resolved path, and
        # on that engine this branch is the live one.
        out["engine_snapshot_source"] = SNAPSHOT_SOURCE_PROBE
    else:
        out["disk_snapshot"] = disk_snapshot(lock.get("repo_dir"))
        if out["disk_snapshot"] is not None:
            engine_snapshot = out["disk_snapshot"]
            out["engine_snapshot_source"] = SNAPSHOT_SOURCE_DISK
    if lock.get("snapshot") is None or engine_snapshot is None:
        # One side, or both, could not be read for a snapshot. `None`, never
        # `False`: nothing here says the two differ.
        # The disk is named only when it was ASKED: a reason that reports
        # "refs/main read None" where no file was opened is the same claim
        # about an instrument that was never run as the row it replaces.
        asked = engine.get("snapshot") is None
        out["reason"] = (
            f"same repo {lock.get('repo')!r}; no snapshot to compare (the lock "
            f"has {lock.get('snapshot')!r}, the engine reports "
            f"{engine.get('snapshot')!r}"
            + (f" and {SNAPSHOT_SOURCE_DISK} read {out['disk_snapshot']!r}"
               if asked else "")
            + ")"
        )
        return out
    out["agrees"] = lock.get("snapshot") == engine_snapshot
    if out["agrees"]:
        out["reason"] = (
            "the lock and the engine name the same repo and snapshot "
            f"({engine_snapshot}, from {out['engine_snapshot_source']})"
        )
    else:
        out["reason"] = (
            f"same repo {lock.get('repo')!r}, different snapshot: the lock has "
            f"{lock.get('snapshot')!r}, the engine has {engine_snapshot!r} "
            f"(from {out['engine_snapshot_source']})"
        )
    return out


def start_rows(*, config: Any, repo_root: pathlib.Path, lock_path: pathlib.Path,
               version: str, pid: int,
               probe: Any = engine_identity) -> list[dict[str, Any]]:
    """The `brain_started` row, and K.3's warning row when there is one.

    Pure apart from the three things it is *for* -- one GET, two `git` reads
    and one file read -- so the whole decision is testable without a brain,
    a store or an engine.
    """
    engine = probe(config.tier_a_url)
    lock = lock_tier_a(lock_path, getattr(config, "tier_a_lock_label",
                                          MODELS_LOCK_TIER_A_LABEL))
    verdict = compare_lock_to_engine(lock, engine)
    tree = tree_provenance(repo_root)
    ts = _utc_now_iso()

    started = {
        "event": BRAIN_STARTED_EVENT,
        "ts": ts,
        "pid": pid,
        "brain_version": version,
        "commit": tree["commit"],
        "branch": tree["branch"],
        "commit_source": tree["commit_source"],
        "repo": tree["repo"],
        # `true` proves the commit does NOT describe the running code.
        # `false` does not prove that it does -- see `tree_provenance`.
        "tree_dirty": tree["dirty"],
        "tree_dirty_paths": tree["dirty_paths"],
        # Always false. Nothing inside the process can bind the bytes it
        # imported to a commit (task 36 E.2).
        "tree_verified": False,
        "git_error": tree["error"],
        "engine": {
            "tier": "a",
            # What the brain will ASK for, which is not what the engine
            # answers with: on this box `BRAIN_TIER_A_MODEL` and the engine's
            # `id` happen to match, and the row records both rather than
            # assuming they always will.
            "requested_model": config.tier_a_model,
            **engine,
        },
        "lock": lock,
        "agrees": verdict["agrees"],
        "agrees_reason": verdict["reason"],
        # TASK 111 D.5: on the row that is written EVERY start, not only on the
        # warning. An agreeing boot has no second row, so without this the
        # source of the snapshot that agreed would be recorded nowhere.
        "engine_snapshot_source": verdict["engine_snapshot_source"],
        "disk_snapshot": verdict["disk_snapshot"],
    }
    rows = [started]
    if verdict["agrees"] is False:
        rows.append({
            "event": MODELS_LOCK_DISAGREE_EVENT,
            "ts": ts,
            "pid": pid,
            "severity": "warning",
            # TASK 111 D.5: WHICH of the brain's two model-lock checks spoke.
            "check": LOCK_CHECK_MODELS_PROBE,
            **{k: v for k, v in verdict.items() if k != "agrees"},
            "engine_id": engine.get("id"),
            "engine_root": engine.get("root"),
            "engine_url": engine.get("url"),
            "lock_path": lock.get("path"),
            "lock_files": lock.get("files"),
        })
    return rows



def _flag(value: str | None, default: bool) -> bool:
    if value is None:
        return default
    return value.strip().lower() not in ("0", "false", "off", "no", "")


#: The words `_on` accepts. `gates.py:442-443` reads `BRAIN_REST_CIRCADIAN`
#: this way and is the precedent CLAUDE.md names.
_ON_WORDS = ("1", "true", "yes", "on")


def _on(value: str | None) -> bool:
    """An ALLOWLIST flag: anything but these four words is OFF.

    `_flag` above is a DENYLIST, so a typo in `brain.env` turns its knob ON
    (`BRAIN_SOCIAL_SCNE=1` leaves the knob off because the NAME is unread, but
    `BRAIN_SOCIAL_SCENE=flase` reads ON). CLAUDE.md, 2026-10-02, after one box
    carried three knobs with two polarities: "a knob's polarity is read from
    its parser before its value is set from memory, and a new knob uses the
    allowlist form". The two cannot be merged -- every existing knob's live
    behaviour is the denylist's, and changing that would turn knobs on and off
    on both boxes -- so the new form sits beside the old one and new knobs use
    it. There is no `default` parameter: unset is off, which is what "a new
    feature is off until someone asks for it" means.
    """
    return (value or "").strip().lower() in _ON_WORDS


def _history_layout(value: str | None) -> str:
    """`BRAIN_HISTORY_LAYOUT`, or the compiled-in default. Task 14 Part E.2.

    A typo falls back with a warning rather than crashing, for `_int_or_none`'s
    reason: this knob decides the shape of every prompt the brain sends, and a
    misspelling must leave it on the layout the code was tested with.
    """
    raw = (value or "").strip().lower()
    if not raw:
        return HISTORY_LAYOUT
    if raw not in HISTORY_LAYOUTS:
        log.warning("BRAIN_HISTORY_LAYOUT=%r is not one of %s; using %r",
                    raw, ", ".join(HISTORY_LAYOUTS), HISTORY_LAYOUT)
        return HISTORY_LAYOUT
    return raw


#: BRIEF 582: `BRAIN_CONVERSATION_SHAPE`, read at boot. `messages` (the
#: default) puts the end of the conversation in the message list
#: (`context.history.tail_messages`) and holds it out of the region;
#: `system` is the pre-577 shape, every line in the system message's region,
#: kept for the bench's baseline (`tools/bench_582.py --shape baseline`).
CONVERSATION_SHAPES = ("messages", "system")
DEFAULT_CONVERSATION_SHAPE = "messages"


def build_assembler(cfg: Config, store: Any, *, block: int,
                    prompt_vars: Mapping[str, Any] | None = None,
                    swallowed: Callable[[str, BaseException], None] | None = None,
                    on_history_reseed: Callable[..., Any] | None = None,
                    cls: type[ContextAssembler] | None = None,
                    **extra: Any) -> ContextAssembler:
    """The brain's `ContextAssembler` over `store`, as `Brain` builds it at boot.

    BRIEF 724: ONE construction, so a bench that replays a turn sends the
    prompt the robot sends -- the conversation's end as real messages and the
    directive above his words (`BRAIN_CONVERSATION_SHAPE=messages`, 582), the
    tail bounded to about one block (583) -- by calling this, never a copy of
    it (`tests/bench645/live_shape.py`). `block` is the engine block the brain
    resolved at boot (`resolve_block_size`); `cfg.history_max_blocks` is read
    as the boot left it. `cls` and `extra` are a bench's seam (a subclass, a
    token counter, a prelude); the brain passes neither.
    """
    from .context import ContextAssembler, HistorySource, LiveBlockSource

    return (cls or ContextAssembler)(
        pathlib.Path(cfg.prompts_root).expanduser(),
        block=block,
        prompt_vars=None if prompt_vars is None else dict(prompt_vars),
        # Task 11 Part D.1: the `Room model` and `Self` blocks read the
        # store's `state` and `entities` rows on every turn. Read, never
        # cached: a cached room model is the ghost roster the 06-10 camera
        # outage put in front of the model (rules section 8).
        live=LiveBlockSource(store),
        # Task 13 Part E: the session's own turns, read from the same
        # store, scoped to the day boundary, appended to the stable prefix
        # once each run is terminal. `BRAIN_HISTORY=0` hands it `None` and
        # the prompt is the one task 12 sealed.
        #: BRIEF 582: the conversation's end is the message list, held out
        #: of the region until it leaves the tail (`BRAIN_CONVERSATION_SHAPE`).
        history=(HistorySource(store, logger=log, swallowed=swallowed,
                               tail=cfg.conversation_shape == "messages",
                               #: BRIEF 583: about one block.
                               tail_tokens=block if cfg.tail_pad else 0)
                 if cfg.history else None),
        history_max_blocks=cfg.history_max_blocks,
        history_robot_label=cfg.history_robot_label,
        # Task 14 Part E.2: `spend_down` or `per_turn`, one per process.
        history_layout=cfg.history_layout,
        # Task 18 Part E: the fold's silence gate and its backstop.
        history_fold_silence_s=cfg.history_fold_silence_s,
        history_fold_backstop_blocks=cfg.history_fold_backstop_blocks,
        on_history_reseed=on_history_reseed,
        **extra,
    )


def _conversation_shape(value: str | None) -> str:
    """`BRAIN_CONVERSATION_SHAPE`, or the default; a typo falls back with a
    warning (`_history_layout`'s reason)."""
    raw = (value or "").strip().lower()
    if not raw:
        return DEFAULT_CONVERSATION_SHAPE
    if raw not in CONVERSATION_SHAPES:
        log.warning("BRAIN_CONVERSATION_SHAPE=%r is not one of %s; using %r",
                    raw, ", ".join(CONVERSATION_SHAPES), DEFAULT_CONVERSATION_SHAPE)
        return DEFAULT_CONVERSATION_SHAPE
    return raw


def _positive_seconds(value: str | None, default: float) -> float:
    """A positive, finite seconds knob; unset, empty, junk or <= 0 is the
    default with one line, never a crash (`_int_or_none`'s reason)."""
    if value is None or not value.strip():
        return default
    try:
        parsed = float(value.strip())
    except ValueError:
        parsed = float("nan")
    if not math.isfinite(parsed) or parsed <= 0:
        log.warning("ignoring a seconds knob value %r; using %g", value, default)
        return default
    return parsed


def _int_or_none(value: str | None) -> int | None:
    """A positive int knob, or `None` when it is unset, empty or junk.

    Junk is `None` and not a crash on purpose: a typo in the env file must
    leave the brain asking the engine, not refusing to start.
    """
    if value is None or not value.strip():
        return None
    try:
        parsed = int(value.strip())
    except ValueError:
        log.warning("ignoring a non-integer knob value %r", value)
        return None
    return parsed if parsed > 0 else None


def _engine_container_from(env: dict[str, str]) -> dict[str, Any]:
    """427 (a): `engine_container` and its source, from the env else the lock."""
    raw = env.get("BRAIN_ENGINE_CONTAINER")
    if raw is not None:
        return {"engine_container": raw.strip() or None, "engine_container_source": "env"}
    label = env.get("BRAIN_TIER_A_LOCK_LABEL") or MODELS_LOCK_TIER_A_LABEL
    name = lock_engine_container(MODELS_LOCK_PATH, label)
    return {"engine_container": name, "engine_container_source": "lock" if name else None}


def _require_engine_container(config: Config) -> None:
    """427 (a): refuse to start when neither the env nor the lock names the engine.

    A bare name would point the health, the memwatch and the verifier at a
    container that may not be the live one, so there is none to fall back to.
    Called from `config_from` beside `_require_tier_urls`, the same one line.
    """
    if config.engine_container_source is None:
        raise BrainUnconfigured(
            "BRAIN_ENGINE_CONTAINER is not set and deploy/models.lock's "
            f"{config.tier_a_lock_label!r} lines name no container (427): set "
            "BRAIN_ENGINE_CONTAINER in the env file (~/.config/hexapod/brain.env), "
            "empty to declare no engine")


def _require_tier_urls(config: Config) -> None:
    """Refuse to start without both tier addresses (147 B.2).

    The deliberate opposite of `_int_or_none` directly above, and the contrast
    is the rule: a junk INTEGER leaves the brain asking the engine, so it
    degrades to `None` with a warning; a missing ADDRESS has nothing to
    degrade to, because the only fallback available is an address this box
    cannot know. So this raises, naming the name.

    A BLANK IS AN ABSENCE, and `from_env` has already stripped to `""`: an env
    file line left empty is a mistake, not a request for loopback. `_flag`'s
    denylist (where `=` reads as OFF rather than as the default) taught this
    repository what an empty value read as a default costs, and the gateway
    half of 147 B.2 treats a blank the same way.

    Called from `config_from` -- the BOOT path -- and not from `from_env`,
    which is the shape `BRAIN_PREFIX_BLOCK` already uses: `from_env` reads it
    to `None`, and `resolve_block_size` refuses at startup with
    `BlockSizeUnset`. `main` catches both the same way, so an operator gets
    one legible CRITICAL line naming the variable and a non-zero exit that
    makes systemd call the unit `failed` rather than `active`.
    """
    for field, name in (("tier_a_url", "BRAIN_TIER_A_URL"),
                        ("tier_b_url", "BRAIN_TIER_B_URL")):
        if not getattr(config, field):
            raise BrainUnconfigured(
                f"{name} is not set and this module has NO default: an "
                f"address a box cannot know is an address it must not invent "
                f"(147 B.2). Set {name} in the env file "
                f"(~/.config/hexapod/brain.env) or pass "
                f"--{name.removeprefix('BRAIN_').lower().replace('_', '-')}")


def load_env_file(path: pathlib.Path) -> dict[str, str]:
    """A `KEY=value` file, `#` comments, no interpolation, no shell.

    Deliberately not `python-dotenv`: the file this reads is the same one
    `deploy/brain.service`'s `EnvironmentFile=` reads, and systemd's parser
    has no interpolation either.
    """
    values: dict[str, str] = {}
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return values
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        values[key.strip()] = value
    return values


@dataclasses.dataclass
class Config:
    """Every knob this process reads at startup. One env file, one prefix."""

    host: str = DEFAULT_HOST
    port: int = DEFAULT_PORT
    store_path: str = DEFAULT_STORE_PATH
    store_socket: str | None = None
    prompts_root: str = DEFAULT_PROMPTS_ROOT
    #: **EMPTY, NOT A LOOPBACK ADDRESS, AND NOT REQUIRED HERE.** The two names
    #: are required at `config_from`, the boot path (`_require_tier_urls`); the
    #: FIELDS stay defaulted because `Config` defaults all ~30 of its fields
    #: and is built bare or near-bare throughout `tests/`, and because a field
    #: with no default cannot follow fields that have one -- making these two
    #: required would force the dataclass to be reordered or made `kw_only`,
    #: which is a change to how every caller constructs it and not a fix to
    #: this fault. An empty string is the honest "nobody configured me" value:
    #: `Brain._prefix_cache_totals` returns None at its first line on one
    #: (which is what the refused connection to the dead port produced anyway,
    #: minus the dial), and `tests/conftest.py`'s `OFFLINE_TIER_A = ""` was
    #: already the tree's own idiom for it.
    tier_a_url: str = ""
    tier_b_url: str = ""
    tier_a_model: str = "tier-a"
    tier_b_model: str = "tier-b"
    #: Task 22. Tier B's key, when Tier B is gx10-2's keyed engine. Empty means
    #: send no Authorization header, which is every keyless engine including a
    #: local Tier B, so the default changes nothing.
    #:
    #: There is deliberately no Tier A equivalent yet: Tier A runs on gx10-1
    #: itself, on loopback, and has nothing to authenticate to. When it needs
    #: one it is the same two lines.
    tier_b_key: str = ""
    session_id: str = "reachy"
    token: str | None = None
    #: Task 38 Part B.1, contract 2.0. `BRAIN_ID` pins the identity this brain
    #: puts on `hello`; unset, it is minted once into `state.brain_id` and read
    #: back on every start after that (`brain/body/identity.py`, which argues
    #: why it is neither a hostname nor an address).
    brain_id: str | None = None
    align: bool = True
    #: The attention block the stable prefix is padded to, from
    #: `BRAIN_PREFIX_BLOCK`. **REQUIRED since 2026-09-25**: `None` here is not
    #: "ask the engine" any more, it is a brain that refuses to start
    #: (`context.align.resolve_block_size` raises `BlockSizeUnset` naming the
    #: variable). It stays `int | None` because `Config` parses the
    #: environment and does not validate it -- the refusal belongs at the one
    #: place the number is used, where the message can say what to set.
    #: `/metrics` was the authority until this date and reports `4` on this
    #: engine; see `context/align.py`'s docstring for the two instruments that
    #: say 1,600.
    prefix_block: int | None = None
    #: Where the Tier A unit logs, for the block-size fallback when the engine
    #: is down at brain start. `BRAIN_TIER_A_LOG`; `~` is expanded.
    tier_a_log: str = DEFAULT_TIER_A_LOG
    #: Task 10 Part A.3: one synthetic turn on the aligned prefix before
    #: `/health` reports ready. `BRAIN_PREFIX_WARM=0` turns it off.
    engine_container: str | None = None
    #: 427 (a): where `engine_container` came from -- `env`
    #: (`BRAIN_ENGINE_CONTAINER` was set; empty disables the Docker read) or
    #: `lock` (unset, read from `deploy/models.lock`'s Tier A container
    #: column). `None` only from `from_env` when neither names one, which
    #: `config_from` refuses. `/health.engine.container_source`.
    engine_container_source: str | None = "env"
    #: 395 stage (ii): WHICH `deploy/models.lock` LABEL IS TIER A'S FILES.
    #: `BRAIN_TIER_A_LOCK_LABEL`, default `tier-a`. The lock is a file in the
    #: live tree and changes only by `git pull`; the engine changes in a
    #: window. A label PIN lets the swap and its way back move the lock with
    #: one `brain_env_set.py` line each, beside `BRAIN_PREFIX_BLOCK`, instead
    #: of a commit that a revert would have to undo (the brief: "a revert is
    #: the way back line, not a patch"). Matched exactly, like the default.
    tier_a_lock_label: str = MODELS_LOCK_TIER_A_LABEL
    #: 365: where the engine's boot identity is kept once read from its log,
    #: under the brain's state directory. `BRAIN_ENGINE_BOOT_KEPT`.
    engine_boot_kept_path: str | None = None
    voice_admission: bool = True
    prefix_warm: bool = True
    prefix_warm_max_tokens: int = 8
    prefix_warm_max_passes: int = 3
    #: BRIEF 488 (2): the event-loop hold, ms, that `loop_watch.LoopLagWatch`
    #: names with its callee. `BRAIN_LOOP_LAG_MS`; 0 turns it off. BRIEF 490
    #: (1): 200, `loop_watch.LOOP_LAG_MS`'s reason.
    loop_lag_ms: float = 200.0
    #: TASK 46 ITEM 3: seconds between PERIODIC warms while a voice session is
    #: open, and equally the minimum gap since a warm of any kind.
    #: `BRAIN_PREFIX_WARM_PERIOD_S`; 0 turns the loop off and leaves every
    #: other warm exactly as it was. The default comes from Part I's decay
    #: curve (the warm's gain intact at 101 s, gone by 757 s; n=2 pairs, one
    #: box, one prefix) and is expected to move when that is measured better.
    prefix_warm_period_s: float = PREFIX_WARM_PERIOD_S
    #: Task 11 Part D.3: where `SELF.md` and `ROOM.md` are rendered.
    #: `BRAIN_VIEWS_DIR`; the default is `views/` beside the store file, in
    #: the state directory and never in the repo. Empty turns them off.
    views_dir: str | None = None
    views: bool = True
    #: Task 11 Part D.2: `memory/<date>.md`, the daily prelude's source.
    #: `BRAIN_MEMORY_DIR`; the default is `memory/` beside the store file.
    memory_dir: str | None = None
    prelude: bool = True
    debug_frames: bool = False
    #: Task 38 Part E.4: the gaze relay, perception's tmpfs document onto the
    #: `/robot` socket. `BRAIN_GAZE_RELAY=0` builds no relay at all, and
    #: `/health.body.gaze_relay` then reads `null` rather than a live-looking
    #: object whose counters never move. It is an OFF switch and not the
    #: arming one: the feed is armed by the writer (`PERCEPTION_GAZE_PATH` in
    #: perception's env, which ships UNSET), and with no document the relay
    #: costs one failed `open` per poll and counts it.
    gaze_relay: bool = True
    #: TASK 363: `BRAIN_GAZE_FLAG_HEARTBEAT_S`, how often the relay sends the
    #: conversation flag ALONE while no gaze frame carries it (a resting
    #: robot's refused document). Default 1.0 s; its edge goes within a poll.
    gaze_flag_heartbeat_s: float = 1.0
    #: Social autonomy A1: `BRAIN_GAZE_POLICY=1` makes the relay's boot policy
    #: `Explore` (watch the room, check in on a face every 30-90 s) instead of
    #: `Follow(None)`, which relays every face frame exactly as before. OFF in
    #: code; the way back is removing the env line. See
    #: `brain/body/gaze_policy.py`.
    gaze_policy: bool = False
    #: **RYAN, 2026-10-01: "Looking at people can go on."**
    #: (`docs/RYAN-DECISIONS.md` entry 16.) `BRAIN_LOOK_AT_PERSONS=1` lets a
    #: `[LOOK:<name>]` in a reply resolve a PERSON's bearing and turn the head
    #: to them; the name is `brain.body.look.LOOK_AT_PERSONS_ENV`, named beside
    #: the code that obeys it and read here, which is how
    #: `PERCEPTION_SEV_MOTIONFIRE_GRACE_S` is done.
    #:
    #: OFF IN CODE, and the default is the fail-safe rather than a preference:
    #: results 36 G.5 item 2 found that the Pi's `_handle_look` falls THROUGH
    #: to its own wide-attention selector on `found: false`, so an answer from
    #: the brain replaces a closed loop with an open one
    #: (`look_yaw_with_hold(yaw_deg, 0.5, 2.5)`: 3 s, no lock, no re-acquire).
    #: Ryan overrode that, not refuted it. A brain whose env file is missing or
    #: predates this line looks at no one, and the way back from the ruling is
    #: removing one env line and restarting.
    #:
    #: It is passed to `look.look_at_tap` at construction in `start()`. That
    #: line carried NO `persons=` at all until today, so the tap silently took
    #: the module default and no amount of config could have moved it;
    #: `tests/rules/test_body_look_at.py` section 8 is the pin for the keyword
    #: itself, not only for its value.
    look_at_persons: bool = False
    #: TASK 131, plan B1. `BRAIN_SOCIAL_SCENE=1` builds the social scene: a
    #: `state.room_now` view hook that only enqueues, a task that computes the
    #: scene on change, and `social.opening` rows at the moments the robot COULD
    #: speak. **Nothing here speaks or moves** -- the openings are written to be
    #: measured, and acting on them is C1's.
    #:
    #: OFF IN CODE. With it unset no hook is registered, so the write path is
    #: byte-for-byte today's. The env name lives at
    #: `brain.social.scene.SOCIAL_SCENE_ENV`, beside the code that obeys it.
    #:
    #: Read with `_on`, the ALLOWLIST form, so a typo in `brain.env` leaves it
    #: off; every older `BRAIN_*` flag is a denylist and fails the other way.
    social_scene: bool = False
    #: TASK 135 PART A, plans C1 and C2. `BRAIN_SOCIAL_MOMENT=1` holds the
    #: openness, the focus per person and `state.social.moment`, and renders a
    #: gaze policy through `GazeRelay.set_policy`; `BRAIN_SOCIAL_ANSWER=1`
    #: answers a person's bid at rung 0 (a glance) or rung 1 (`emotion curious
    #: 0.2`). **Neither speaks.** Both read with `_on`, the ALLOWLIST form, so a
    #: typo leaves them off; both default off, which is the way back.
    #:
    #: ANSWER NEEDS MOMENT: the answerer reads the openness, the cooldowns and
    #: the rest factor off the moment, so `BRAIN_SOCIAL_ANSWER=1` alone is a
    #: knob with nothing behind it.
    #:
    #: CORRECTED 2026-10-03 (gx10-1, at the four-knob arming). This comment used
    #: to say `from_env` does not silently fix that -- that it "is a logged
    #: refusal at start-up, because a knob that quietly means nothing is worse
    #: than one that complains". **THERE IS NO SUCH REFUSAL.** `from_env` reads
    #: the knob at `:1319` and validates nothing; the construction block's
    #: `if cfg.social_answer:` is NESTED inside `if cfg.social_moment:`, so with
    #: ANSWER on and MOMENT off the whole block is skipped, `social_answerer`,
    #: `social_gate` and `social_moment_task` keep the `None` they are given in
    #: `__init__`, the attach is guarded on `social_moment_task is not None` and
    #: does nothing, and NOTHING IS LOGGED. The knob is silently inert, which is
    #: exactly the state the old comment claimed was refused.
    #:
    #: The argument the old wording made is still the better one, and refusing
    #: the pair is a NAMED TASK rather than a change made beside an arming
    #: restart: a start-up-path behaviour change is not something to land on the
    #: night four knobs are armed. Until it exists, read this attribute as
    #: "meaningful only with `social_moment`", enforced by nothing.
    #: `tests/rules/test_social_initiate.py:453-454` does not enforce it either:
    #: it asserts the ORDER of `if cfg.social_answer:` against app.py's own
    #: source text, which a missing refusal passes.
    social_moment: bool = False
    social_answer: bool = False
    #: TASK 137 PART E2. `BRAIN_SOCIAL_SPEECH=1` lets the proactive submitter put a
    #: turn on Ryan's own session -- **the first knob in this family that can make
    #: the robot SPEAK**, which is why it is separate from the three above rather
    #: than folded into one of them: arming the scene, the moment or the answerer
    #: must never arm speech as a side effect.
    #:
    #: `_on`, the ALLOWLIST form, and off by default, which is every box today.
    #: Nothing is wired behind it in this task either: E3 chooses the words and the
    #: caps. With it on and E3 unbuilt, the submitter is reachable only from a test.
    #:
    #: SPEECH NEEDS MOMENT in the same sense `social_answer` does -- the rest
    #: factor and the gate live there -- but it is NOT refused at start-up the way
    #: `social_answer` is, because the submitter takes its readings as ARGUMENTS
    #: rather than reading the moment itself, so the knob on its own is not a knob
    #: with nothing behind it; it is a door nothing is yet knocking on.
    social_speech: bool = False
    #: TASK 140. THE CAMERA FREEZE SELF-HEAL, AND IT IS TWO KNOBS ON PURPOSE.
    #: `BRAIN_CAMERA_HEAL` builds and runs the WATCHER -- two fetches every
    #: `WATCH_PERIOD_S`, the two signals, the rows, the `/health` reading -- and
    #: posts nothing. `BRAIN_CAMERA_HEAL_ARM` is what lets it take the daemon's
    #: two-call app restart on the robot.
    #:
    #: SPLIT, FOR THE REASON `social_speech` IS SPLIT FROM `social_moment`:
    #: arming the detector must never arm the ACTUATOR as a side effect. This
    #: one restarts the robot's app by itself, which is the single most
    #: disruptive thing this process can do unasked, and the retired
    #: `AppRestarter` it replaces was gated the same way
    #: (`perception/src/perception/ingest_head.py`'s `ARM_ENV` (`PERCEPTION_ALLOW_APP_RESTART`)).
    #: With HEAL on and ARM off the watcher still writes the dated row saying
    #: "this is where a heal would have fired", which is evidence the Pi's own
    #: journal does not keep -- it reached back about a day and a half when
    #: that was measured, and both recorded stalls lasted longer than that.
    #:
    #: `_on`, the ALLOWLIST form, both off by default on every box.
    camera_heal: bool = False
    camera_heal_arm: bool = False
    #: The document both sides name. Read here with perception's own env name,
    #: exactly as `PERCEPTION_FACES_PATH` is read by the console route, so
    #: there is one path and not two. `None` takes
    #: `brain.body.gaze_relay.default_gaze_path()`, which is the same
    #: `$XDG_RUNTIME_DIR/hexapod/` file `deploy/perception.env.example`
    #: carries commented out.
    gaze_path: str | None = None
    max_tokens: int = 512
    #: Task 40, 2026-09-17, on Ryan's word: reasoning ON for the interactive
    #: turn, bounded to 20 reasoning tokens (~0.96 s at the 20.83 tok/s
    #: measured that night). `BRAIN_THINKING=0` puts it back the way it was;
    #: `BRAIN_THINKING_BUDGET` retunes the bound. The argument for both
    #: numbers is on `turn.engine.DEFAULT_THINKING` and
    #: `DEFAULT_THINKING_BUDGET`, and it is not repeated here.
    #:
    #: **It is three wires, not one**, because `enable_thinking` changes the
    #: templated prompt: the turn (`RunEngine`), the prefix WARM
    #: (`warm_prefix`, whose whole job is to send the turn's own prompt) and
    #: the prefix ALIGNMENT (`prefix_token_counter`, which pads to a block
    #: boundary of the prompt the turn sends) all read this one field. The
    #: template puts a +38-token "Reasoning effort is set to xhigh..."
    #: preamble at the HEAD of the system message (measured 2026-09-17
    #: 22:17:54Z; the +36 first reported is the net shift of a turn, which
    #: also drops two tokens at the generation prompt), so a warm that
    #: disagreed with the turn would be caching a prompt that diverges from
    #: it within the first few tokens -- task 12 Part E finding 2 again,
    #: `cached 0` and a 7.4 s first turn. The ALIGNER's count is the same
    #: either way on this engine, because the 400-fallback's calibrated
    #: overhead absorbs the preamble (`context/tokenizer.py`, measured); it
    #: is passed the flag because it is the prompt that is actually sent,
    #: not because it moves a boundary here.
    thinking: bool = DEFAULT_THINKING
    thinking_budget: int = DEFAULT_THINKING_BUDGET
    log_level: str = "INFO"
    #: Task 36 Part A.2: the whole of SIGTERM-to-exit, in seconds. See
    #: `DEFAULT_SHUTDOWN_TIMEOUT_S` for the argument for the number.
    shutdown_timeout_s: float = DEFAULT_SHUTDOWN_TIMEOUT_S
    #: The share of it uvicorn gets for connections and ASGI tasks.
    shutdown_drain_s: float = DEFAULT_SHUTDOWN_DRAIN_S
    #: Task 10 Part D: `turn.decode_pacing` and its three sizes, all
    #: `BRAIN_PACING_*` except the mode itself (`BRAIN_DECODE_PACING`).
    #: Default `off`, which is the continuous path.
    pacing: Any = None
    #: TASK 94 A.1: the voice turn's sampling, all `BRAIN_TURN_*`. Every field
    #: unset -- the default, and what this box runs -- sends nothing and leaves
    #: the request body byte-for-byte what it was, so the engine goes on
    #: decoding at the checkpoint's `generation_config`. See
    #: `brain/turn/sampling.py` for what that config actually is and what the
    #: model card recommends for the non-thinking mode we run.
    turn_sampling: Any = None
    #: Task 09 Part C: the voice gateway's own keys, all `BRAIN_VOICE_*`.
    voice: Any = None
    #: Task 11 Part B: the three gates and their constants, all `BRAIN_GATE_*`
    #: / `BRAIN_REST_*` / `BRAIN_FLOOR_*` / `BRAIN_WAKE_*`
    #: (`brain.turn.gates.GateConfig.from_env`). Every mode defaults to
    #: `shadow`: the gate decides, the ledger records it, the turn runs.
    gates: Any = None
    #: `BRAIN_GATE_SILENCE`: hold the reply's head while it is still a prefix
    #: of `STAY_SILENT` (task 11 Part B.4). On; 0 restores the slice-1 path
    #: where every delta is emitted as it arrives.
    silence: bool = True
    #: Task 11 Part C: recall on the interactive turn, and the embed after
    #: each `turns` row. `BRAIN_RECALL=0` turns both off and the tail loses
    #: its recall slot; `BRAIN_RECALL_DEADLINE_S` is the voice budget
    #: (`docs/rules/brain-core.md` section 11, default 0.4 s).
    recall: bool = True
    recall_deadline_s: float = RECALL_DEADLINE_S
    #: Task 12 Part B: the tool loop's two knobs. `BRAIN_TOOL_MAX_ITERATIONS`
    #: is REWRITE-PLAN 6.1's "eight iterations max"; 0 turns the loop off
    #: entirely, so no request carries a `tools` field and a full registry
    #: behaves like an empty one. `BRAIN_TOOL_TIMEOUT_S` is the budget a
    #: `Tool` gets when it names none.
    tool_max_iterations: int = MAX_TOOL_ITERATIONS
    tool_timeout_s: float = DEFAULT_TOOL_TIMEOUT_S
    #: TASK 360: the post-tool re-say guard (`turn/echo.py`).
    #: `BRAIN_ECHO_GUARD_SIMILARITY` is the matched share at which a sentence of
    #: the post-tool continuation is a re-say; `BRAIN_ECHO_GUARD_HOLD_MS` bounds
    #: how long its first sentence may be held.
    echo_similarity: float = ECHO_GUARD_SIMILARITY
    echo_hold_ms: float = ECHO_GUARD_HOLD_MS
    #: Task 12, closing addition 1. The chat template renders the tool
    #: definitions at the head of the system message, so the aligned prefix is
    #: only correct while the registry is: an integration family that lands on
    #: its probe moves every block of it. `BRAIN_TOOL_REALIGN=0` keeps the
    #: startup seal and accepts the drift; `BRAIN_TOOL_REALIGN_MIN_S` is the
    #: floor between two realigns, so a flapping integration costs one realign
    #: and one warm turn per window and not one per probe.
    tool_realign: bool = True
    tool_realign_min_s: float = TOOL_REALIGN_MIN_S
    #: Task 12 Part C: the four core families' own knobs
    #: (`brain.tools.config.ToolsConfig.from_env`, every `BRAIN_TOOL_*` name it
    #: declares). `None` when that module is not importable, which is the only
    #: state in which this brain starts with no core families.
    tools: Any = None
    #: Task 12 Part D: the three integrations.
    #: `BRAIN_INTEGRATIONS=0` builds none of them -- no probe job, no status
    #: row, no family -- which is the pre-slice brain.
    integrations: bool = True
    #: `BRAIN_INTEGRATIONS_ENV`: the 600-mode file holding `HA_URL`,
    #: `HA_TOKEN`, `ROON_CORE` and `BRIEFING_SOURCES`. Never printed; only the
    #: key names and the words set/absent ever reach a log line.
    integrations_env: str = DEFAULT_INTEGRATIONS_ENV
    #: The probe backoff, `BRAIN_INTEGRATION_MIN_INTERVAL_S` /
    #: `_MAX_INTERVAL_S`. The defaults are the brief's: "exponential backoff
    #: between 10 s and 10 min ... reset to 10 s on success". A *reachable*
    #: integration is therefore re-probed at the floor; raising the floor is
    #: the knob for a house that does not want a request every ten seconds.
    integration_min_interval_s: float = MIN_INTERVAL_S
    integration_max_interval_s: float = MAX_INTERVAL_S
    #: How long after the scheduler starts the first probe runs. Not inline at
    #: start: "Integrations must not block startup."
    integration_first_probe_s: float = FIRST_PROBE_S
    integration_probe_timeout_s: float = PROBE_TIMEOUT_S
    #: BRIEF 407: `BRAIN_INTEGRATION_BOOT_PROBE_S`, the bound on the one probe
    #: per family-owning integration that runs BEFORE the boot seal, so the
    #: seal counts the families those probes register
    #: (`IntegrationSupervisor.probe_at_boot`). It amends "not inline at
    #: start" above by exactly this bound, which is the first probe's own
    #: 2 s. 0 is the old boot.
    integration_boot_probe_s: float = BOOT_PROBE_BUDGET_S
    #: Task 13 Part E: the session's own conversation in the stable prefix
    #: (`brain.context.history`). `BRAIN_HISTORY=0` sends the prompt this brain
    #: sent before the slice -- no conversation history at all -- which is the
    #: only way back to the task 12 prefix byte for byte.
    history: bool = True
    #: `BRAIN_HISTORY_MAX_BLOCKS`: the ceiling on the region, in whole engine
    #: blocks under `spend_down` and in whole turns under `per_turn`. When a
    #: reseal would pass it `spend_down` drops the oldest whole block of turns
    #: and `per_turn` replaces the sealed blocks with one summary block
    #: (`brain/context/history.py`, the `LAYOUT_*` constants).
    #: 432: `None` (no env line) is the 12,800-token span over the block the
    #: brain reads at boot (`history.history_ceiling`), filled in at startup
    #: once `resolve_block_size` has answered; a number is the override.
    history_max_blocks: int | None = None
    #: `BRAIN_HISTORY_LAYOUT`: `spend_down` (task 13 Part E) or `per_turn`
    #: (task 14 Part E.2). Anything else falls back to the default with a
    #: warning -- a typo must not silently change the prompt's shape.
    history_layout: str = HISTORY_LAYOUT
    #: BRIEF 582: `BRAIN_CONVERSATION_SHAPE` (`_conversation_shape`).
    conversation_shape: str = DEFAULT_CONVERSATION_SHAPE
    #: BRIEF 583: `BRAIN_TAIL_PAD`. On (the default), after each reply the
    #: system message is padded so it and the tail end on a block boundary
    #: (`ContextAssembler.pad_tail`), and the tail rolls into the seal past
    #: about one block (`HistorySource.tail_tokens`). Off is 582's shape.
    tail_pad: bool = True
    #: `BRAIN_HISTORY_SUMMARY_MAX_TOKENS` / `BRAIN_HISTORY_SUMMARY_DEADLINE_S`:
    #: the bounds on the `per_turn` ceiling's background summary call. Unused
    #: under `spend_down`, which makes no model call at all.
    history_summary_max_tokens: int = HISTORY_SUMMARY_MAX_TOKENS
    #: A **floor**, not the deadline, since task 14 Part D.10: the deadline is
    #: sized from the call by `context.history.summary_deadline_s`, which adds
    #: an allowance per input token and per output token to this number.
    history_summary_deadline_s: float = HISTORY_SUMMARY_DEADLINE_S
    #: `BRAIN_HISTORY_SUMMARY_S_PER_INPUT_TOKEN` /
    #: `BRAIN_HISTORY_SUMMARY_S_PER_OUTPUT_TOKEN`: the two allowances, both
    #: measured on this box (see the constants).
    history_summary_s_per_input: float = HISTORY_SUMMARY_S_PER_INPUT
    history_summary_s_per_output: float = HISTORY_SUMMARY_S_PER_OUTPUT
    #: `BRAIN_HISTORY_SUMMARY_FRACTION`: how much of the region one summary
    #: folds in. 0.5 is the oldest half; 1.0 is Part E.2's whole region.
    history_summary_fraction: float = HISTORY_SUMMARY_FRACTION
    #: `BRAIN_HISTORY_FOLD_SILENCE_S` / `BRAIN_HISTORY_FOLD_BACKSTOP_BLOCKS`:
    #: task 18 Part E, the task 14 ruling. The fold waits for this many
    #: seconds of session silence, and stops waiting at ceiling + this many
    #: sealed blocks (where it also runs exempt from the voice abort once it
    #: is past its prefill). The SEAL is not gated by either: it still runs
    #: after every terminal turn.
    history_fold_silence_s: float = HISTORY_FOLD_SILENCE_S
    history_fold_backstop_blocks: int = HISTORY_FOLD_BACKSTOP_BLOCKS
    #: `BRAIN_HISTORY_RESEAL_MIN_S`: the throttle above.
    history_reseal_min_s: float = HISTORY_RESEAL_MIN_S
    #: TASK 96 B lever (b). DEFAULTS TO TODAY. With it on, the per-turn
    #: `grew` re-seal is deferred until the speech valve releases, so the seal
    #: and its warm run back to back and a turn arriving mid-reply finds the
    #: region UNSEALED rather than sealed-and-uncached.
    #:
    #: WHY THAT IS CHEAPER, from gx10-1's measurement (results 96 B): on 12 of
    #: 12 turns that paid a whole extra 1,600-token block, his request arrived
    #: BEFORE the warm was sent -- the seal had fired at `_finalize`, its warm
    #: was deferred behind this same valve, and the warm was then dropped when
    #: he spoke. The unsealed overhang a `grew` seal pads is p50 94 / p90 216 /
    #: max 339 tokens, so those turns pay that instead of 1,600: 1,261-1,506
    #: tokens and ~595-710 ms saved, on 12 of 99 turns.
    #:
    #: It ships OFF because it changes how every turn is sealed, and a restart
    #: that does not name it must change nothing.
    history_defer_reseal: bool = False
    #: `BRAIN_HISTORY_ROBOT_LABEL`: what the robot's own replayed lines are
    #: labelled with (`compaction.py:_who` returned "reachy"). A knob because
    #: this repo's persona files are placeholders and the name is not in them.
    history_robot_label: str = HISTORY_ROBOT_LABEL
    #: Task 13 Part A: the console API and its SPA
    #: (`docs/contracts/console-api.md`). `CONSOLE_TOKEN` is the contract's own
    #: name -- not `BRAIN_*`, because "There is one token name; the three the
    #: current surfaces use are retired" -- and it is read from the same env
    #: file as everything else. **Empty means no console is mounted at all**:
    #: this API reads the whole store and writes the knobs, and the brain binds
    #: the LAN addresses, so an unauthenticated console is not a degraded mode
    #: it is allowed to fall into. `BRAIN_CONSOLE=0` turns it off with the
    #: token still set.
    console: bool = True
    console_token: str | None = None
    #: Task 14 Part C: the mind. `BRAIN_MIND_LOOP` gates the six affect-engine
    #: tick jobs AND the five inner-voice jobs together
    #: (`brain.mind_loop.loop.MindConfig`, every `BRAIN_MIND_*` name it reads),
    #: because a partially built tree that registers a job with no handler
    #: writes an error row every ten seconds. `None` when the package is not
    #: importable, which is the only state in which this brain starts with no
    #: mind at all.
    mind: Any = None
    #: `CONSOLE_DIR`: the static SPA. Default `console/` at the repo root
    #: (`REWRITE-PLAN.md` section 4); missing is fine and only the API is
    #: served. `CONSOLE_STATIC=0` mounts the API without the files.
    console_dir: str | None = None
    console_static: bool = True
    #: `PERCEPTION_FACES_PATH`: the document perception's tick writes every tick
    #: and `GET /api/perception/faces.json` serves (task 31 Part B.5). The SAME
    #: name perception reads, so the two ends of a file hand-off cannot be
    #: pointed at two different files by editing one env file; both
    #: `deploy/brain.env.example` and `deploy/perception.env.example` carry it,
    #: exactly as they both carry the store socket. Unset -> the runtime
    #: directory default in `brain.console.api.default_faces_path`.
    perception_faces_path: str | None = None

    #: `PERCEPTION_FRAME_PATH`: the thumbnail `perception/frame_snapshot.py`
    #: writes at most once a second, served by `GET /api/perception/frame`
    #: (task 33 Part C.3). One name on both sides, like the faces path above;
    #: unset falls back to the same `$XDG_RUNTIME_DIR` default in
    #: `brain.console.api.default_frame_path`. The WRITER ships off
    #: (`PERCEPTION_FRAME_SNAPSHOT`), so an unset path is the ordinary case and
    #: the route answers 503 naming the switch.
    perception_frame_path: str | None = None

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> Config:
        env = dict(env if env is not None else os.environ)
        get = env.get
        from .store import DEFAULT_SOCKET_PATH

        try:  # task 12 Part C; a brain whose tools package is older still starts
            from .tools import ToolsConfig

            tools: Any = ToolsConfig.from_env(env)
        except ImportError:  # pragma: no cover - the pre-Part-C tree
            log.warning("tools: brain.tools.config is not importable; no core families")
            tools = None

        try:  # task 14 Part C; a brain whose mind package is older still starts
            from .mind_loop import MindConfig

            mind: Any = MindConfig.from_env(env)
        except ImportError:  # pragma: no cover - the pre-Part-C tree
            log.warning("mind: brain.mind_loop is not importable; the loop is off")
            mind = None

        return cls(
            host=get("BRAIN_HOST", DEFAULT_HOST),
            port=int(get("BRAIN_PORT", str(DEFAULT_PORT))),
            store_path=get("BRAIN_STORE_PATH", DEFAULT_STORE_PATH),
            store_socket=get("BRAIN_STORE_SOCKET", DEFAULT_SOCKET_PATH),
            prompts_root=get("BRAIN_PROMPTS_ROOT", DEFAULT_PROMPTS_ROOT),
            #: **NO CODE DEFAULT, AND NO REFUSAL HERE.** Unset reads as `""`,
            #: exactly as `prefix_block` reads as `None`, and for the same
            #: reason: the REFUSAL belongs at the boot path that consumes the
            #: value (`config_from`, below -- `resolve_block_size` for the
            #: block), not at the mapping reader that 57 offline tests use to
            #: assert how one unrelated knob parses. `test_context.py:555`
            #: states that contract for the block in one line (it was `:547`
            #: on `d40358cd`, where this was written; the number MOVED by +8
            #: when this commit's own fixtures landed above it -- it was not
            #: wrong, and a corrected citation with no note reads the same as
            #: one that was always right):
            #: `Config.from_env({}).prefix_block is None, "unset means:
            #: refuse to start"`.
            tier_a_url=str(get("BRAIN_TIER_A_URL") or "").strip(),
            tier_b_url=str(get("BRAIN_TIER_B_URL") or "").strip(),
            tier_a_model=get("BRAIN_TIER_A_MODEL", "tier-a"),
            tier_b_model=get("BRAIN_TIER_B_MODEL", "tier-b"),
            tier_b_key=get("BRAIN_TIER_B_KEY", ""),
            session_id=get("BRAIN_SESSION_ID", "reachy"),
            token=get("BRAIN_TOKEN") or None,
            brain_id=get("BRAIN_ID") or None,
            align=_flag(get("BRAIN_ALIGN_PREFIX"), True),
            prefix_block=_int_or_none(get("BRAIN_PREFIX_BLOCK")),
            tier_a_log=get("BRAIN_TIER_A_LOG", DEFAULT_TIER_A_LOG),
            #: 427 (a): NO LITERAL FALLBACK. Set (even empty) is `env`; unset
            #: is the lock's Tier A container; neither is refused at boot by
            #: `_require_engine_container`.
            **_engine_container_from(env),
            tier_a_lock_label=(get("BRAIN_TIER_A_LOCK_LABEL", MODELS_LOCK_TIER_A_LABEL)
                               or MODELS_LOCK_TIER_A_LABEL),
            engine_boot_kept_path=get("BRAIN_ENGINE_BOOT_KEPT") or None,
            voice_admission=_flag(get("BRAIN_VOICE_ADMISSION"), True),
            prefix_warm=_flag(get("BRAIN_PREFIX_WARM"), True),
            prefix_warm_max_tokens=int(get("BRAIN_PREFIX_WARM_MAX_TOKENS", "8")),
            prefix_warm_max_passes=max(1, min(3, int(get("BRAIN_PREFIX_WARM_MAX_PASSES", "3")))),
            loop_lag_ms=max(0.0, float(get("BRAIN_LOOP_LAG_MS", "200"))),
            prefix_warm_period_s=max(
                0.0, float(get("BRAIN_PREFIX_WARM_PERIOD_S",
                               str(PREFIX_WARM_PERIOD_S)))
            ),
            views_dir=get("BRAIN_VIEWS_DIR") or None,
            views=_flag(get("BRAIN_VIEWS"), True),
            memory_dir=get("BRAIN_MEMORY_DIR") or None,
            prelude=_flag(get("BRAIN_PRELUDE"), True),
            debug_frames=_flag(get("BRAIN_DEBUG_FRAMES"), False),
            gaze_relay=_flag(get("BRAIN_GAZE_RELAY"), True),
            gaze_flag_heartbeat_s=_positive_seconds(
                get("BRAIN_GAZE_FLAG_HEARTBEAT_S"), 1.0),
            gaze_policy=_flag(get("BRAIN_GAZE_POLICY"), False),
            look_at_persons=_flag(get("BRAIN_LOOK_AT_PERSONS"), False),
            # `_on`, not `_flag`: a new knob uses the ALLOWLIST form, so a
            # typo in brain.env leaves the scene off (CLAUDE.md, 2026-10-02).
            social_scene=_on(get("BRAIN_SOCIAL_SCENE")),
            social_moment=_on(get("BRAIN_SOCIAL_MOMENT")),
            social_answer=_on(get("BRAIN_SOCIAL_ANSWER")),
            social_speech=_on(get("BRAIN_SOCIAL_SPEECH")),
            camera_heal=_on(get("BRAIN_CAMERA_HEAL")),
            camera_heal_arm=_on(get("BRAIN_CAMERA_HEAL_ARM")),
            gaze_path=get("PERCEPTION_GAZE_PATH") or None,
            max_tokens=int(get("BRAIN_MAX_TOKENS", "512")),
            thinking=_flag(get("BRAIN_THINKING"), DEFAULT_THINKING),
            thinking_budget=int(
                get("BRAIN_THINKING_BUDGET", str(DEFAULT_THINKING_BUDGET))
            ),
            log_level=get("BRAIN_LOG_LEVEL", "INFO"),
            shutdown_timeout_s=float(
                get("BRAIN_SHUTDOWN_TIMEOUT_S", str(DEFAULT_SHUTDOWN_TIMEOUT_S))
            ),
            shutdown_drain_s=float(
                get("BRAIN_SHUTDOWN_DRAIN_S", str(DEFAULT_SHUTDOWN_DRAIN_S))
            ),
            pacing=PacingConfig.from_env(env),
            turn_sampling=TurnSampling.from_env(env),
            voice=VoiceConfig.from_env(env),
            gates=GateConfig.from_env(env),
            silence=_flag(get("BRAIN_GATE_SILENCE"), True),
            recall=_flag(get("BRAIN_RECALL"), True),
            recall_deadline_s=float(get("BRAIN_RECALL_DEADLINE_S", str(RECALL_DEADLINE_S))),
            #: BRIEF 617: the one accessor the research frame states too.
            tool_max_iterations=tool_iterations(env),
            tool_timeout_s=max(
                0.1, float(get("BRAIN_TOOL_TIMEOUT_S", str(DEFAULT_TOOL_TIMEOUT_S)))
            ),
            echo_similarity=min(1.0, max(0.0, float(
                get("BRAIN_ECHO_GUARD_SIMILARITY", str(ECHO_GUARD_SIMILARITY))))),
            echo_hold_ms=max(0.0, float(
                get("BRAIN_ECHO_GUARD_HOLD_MS", str(ECHO_GUARD_HOLD_MS)))),
            tool_realign=_flag(get("BRAIN_TOOL_REALIGN"), True),
            tool_realign_min_s=max(
                0.0, float(get("BRAIN_TOOL_REALIGN_MIN_S", str(TOOL_REALIGN_MIN_S)))
            ),
            tools=tools,
            integrations=_flag(get("BRAIN_INTEGRATIONS"), True),
            integrations_env=get("BRAIN_INTEGRATIONS_ENV", DEFAULT_INTEGRATIONS_ENV),
            integration_min_interval_s=max(
                1.0, float(get("BRAIN_INTEGRATION_MIN_INTERVAL_S", str(MIN_INTERVAL_S)))
            ),
            integration_max_interval_s=max(
                1.0, float(get("BRAIN_INTEGRATION_MAX_INTERVAL_S", str(MAX_INTERVAL_S)))
            ),
            integration_first_probe_s=max(
                0.0, float(get("BRAIN_INTEGRATION_FIRST_PROBE_S", str(FIRST_PROBE_S)))
            ),
            integration_probe_timeout_s=max(
                0.1, float(get("BRAIN_INTEGRATION_PROBE_TIMEOUT_S", str(PROBE_TIMEOUT_S)))
            ),
            integration_boot_probe_s=max(
                0.0, float(get("BRAIN_INTEGRATION_BOOT_PROBE_S", str(BOOT_PROBE_BUDGET_S)))
            ),
            history=_flag(get("BRAIN_HISTORY"), True),
            history_max_blocks=(
                max(1, int(get("BRAIN_HISTORY_MAX_BLOCKS")))
                if get("BRAIN_HISTORY_MAX_BLOCKS") else None
            ),
            history_reseal_min_s=max(
                0.0, float(get("BRAIN_HISTORY_RESEAL_MIN_S", str(HISTORY_RESEAL_MIN_S)))
            ),
            history_fold_silence_s=max(
                0.0, float(get("BRAIN_HISTORY_FOLD_SILENCE_S",
                               str(HISTORY_FOLD_SILENCE_S)))
            ),
            history_fold_backstop_blocks=max(
                0, int(get("BRAIN_HISTORY_FOLD_BACKSTOP_BLOCKS",
                           str(HISTORY_FOLD_BACKSTOP_BLOCKS)))
            ),
            history_robot_label=get("BRAIN_HISTORY_ROBOT_LABEL", HISTORY_ROBOT_LABEL),
            history_layout=_history_layout(get("BRAIN_HISTORY_LAYOUT")),
            conversation_shape=_conversation_shape(get("BRAIN_CONVERSATION_SHAPE")),
            tail_pad=_flag(get("BRAIN_TAIL_PAD"), True),
            history_defer_reseal=_flag(get("BRAIN_HISTORY_DEFER_RESEAL"), False),
            history_summary_max_tokens=max(
                32, int(get("BRAIN_HISTORY_SUMMARY_MAX_TOKENS",
                            str(HISTORY_SUMMARY_MAX_TOKENS)))
            ),
            history_summary_s_per_input=max(
                0.0, float(get("BRAIN_HISTORY_SUMMARY_S_PER_INPUT_TOKEN",
                               str(HISTORY_SUMMARY_S_PER_INPUT)))
            ),
            history_summary_s_per_output=max(
                0.0, float(get("BRAIN_HISTORY_SUMMARY_S_PER_OUTPUT_TOKEN",
                               str(HISTORY_SUMMARY_S_PER_OUTPUT)))
            ),
            history_summary_fraction=min(1.0, max(
                0.05, float(get("BRAIN_HISTORY_SUMMARY_FRACTION",
                                str(HISTORY_SUMMARY_FRACTION)))
            )),
            history_summary_deadline_s=max(
                1.0, float(get("BRAIN_HISTORY_SUMMARY_DEADLINE_S",
                               str(HISTORY_SUMMARY_DEADLINE_S)))
            ),
            console=_flag(get("BRAIN_CONSOLE"), True),
            console_token=get("CONSOLE_TOKEN") or None,
            console_dir=get("CONSOLE_DIR") or None,
            console_static=_flag(get("CONSOLE_STATIC"), True),
            perception_faces_path=get("PERCEPTION_FACES_PATH") or None,
            perception_frame_path=get("PERCEPTION_FRAME_PATH") or None,
            mind=mind,
        )


def log_decode_pacing(pacing: PacingConfig) -> None:
    """One start-up line naming the decode path, in EVERY mode.

    Task 11's addendum flipped `BRAIN_DECODE_PACING` to `first_clause_hold`,
    and the running process then had no way to say so: this used to log only
    when `pacing.paced` -- the two burst-loop modes -- so the hold, and `off`,
    started silently. The only other trace of the mode is the `decode_pacing`
    ledger row, and that row is written per *paced turn*: a session with no
    voice socket has no `SpeechProgress`, takes the continuous path
    (`turn/engine.py:677`) and writes none, so a text probe against a brain in
    the hold mode looks exactly like a brain with pacing off
    (`bench/11/addendum/flip/probe.txt`). The mode a process is in must be
    readable from its own start-up, so `off` gets a line too -- an absent line
    is not evidence of anything, and this is the line a `grep` looks for.

    The knobs on the line are the ones that mode actually uses: the burst loop
    is sized by `burst_tokens` and released by the buffer, and the hold is
    sized by `request1_max_tokens` (the ceiling request 1 is issued with, which
    is `burst_tokens` with the abort on and `hold_request1_tokens` with it off)
    and bounded by `hold_max_s`.
    """
    if pacing.paced:  # `paced` or `paced_first_clause`
        log.info(
            "turn: decode_pacing=%s (burst %d tokens, buffer %.1f s at %.0f chars/s)",
            pacing.mode,
            pacing.burst_tokens,
            pacing.buffer_s,
            pacing.chars_per_s,
        )
    elif pacing.hold:
        log.info(
            "turn: decode_pacing=%s "
            "(request 1 %d tokens, abort %s, hold %.1f s max, release %s)",
            pacing.mode,
            pacing.request1_max_tokens,
            "on" if pacing.hold_abort else "off",
            pacing.hold_max_s,
            pacing.hold_release,
        )
    else:
        log.info("turn: decode_pacing=%s", pacing.mode)


def log_send_ahead(voice: VoiceConfig | None) -> None:
    """One start-up line naming the PCM send-ahead bound, in EVERY mode.

    TASK 83 PART B, and it is written against results 71's finding that
    `BRAIN_CLAUSE_LOOKAHEAD` was never logged here at all -- so the one knob
    that decided which speech pipeline the live process was running could only
    be recovered from `/proc/<pid>/environ`. The same rule as
    `log_decode_pacing` and the `thinking` line below it: a knob only a
    restart can move is named at start-up, `off` gets a line too, and an
    absent line is not evidence of either setting.

    The line prints the bound the pacer actually enforces, which is the knob
    PLUS one frame: `_send_frames` waits until the audio already sent has
    `send_ahead_max_s` left to play and then hands over one more 20 ms frame,
    so the live window of "audio in the link beyond realtime" is
    `[0, send_ahead_max_s + TTS_FRAME_MS/1000]`. Printing the knob alone would
    be the fault family CLAUDE.md calls "the label, not the arithmetic".
    """
    if voice is None or not voice.enabled:
        log.info("voice: send_ahead=n/a (voice gateway disabled)")
        return
    bound = float(getattr(voice, "send_ahead_max_s", voice_protocol.SEND_AHEAD_MAX_S))
    if bound <= 0.0:
        log.info(
            "voice: send_ahead=off (BRAIN_VOICE_SEND_AHEAD_MAX_S=0; the PCM "
            "sender is unpaced and bounded only by the transport)"
        )
        return
    log.info(
        "voice: send_ahead_max_s=%.2f (in flight <= %.3f s of audio beyond "
        "realtime, incl. the %d ms frame in hand)",
        bound,
        bound + voice_protocol.TTS_FRAME_MS / 1000.0,
        voice_protocol.TTS_FRAME_MS,
    )


# ---------------------------------------------------------------------------
# THE SWALLOWED-EXCEPTION ROW. `brain/row_keys.py` has the whole argument;
# in one line: two `except Exception` handlers below are CORRECT and stay --
# they exist so a background failure never costs Ryan a turn -- but on
# 2026-09-25 one of them swallowed the same `TypeError` 48 times over two days
# and left nothing anyone could COUNT. This is the countable trace.
# ---------------------------------------------------------------------------

def _windows_health(gates: Any) -> dict[str, Any]:
    """`/health.social.windows`: `opened` by opener and `none` by why (385).

    The gate owns the counts (`GateStack.windows_health`). None for both
    with no gate stack -- not zeros: a process with no gates opens no window
    because it cannot. A module function, like `_last_bid_cause_health`, so
    a double of `Brain` reaches it. Never raises.
    """
    if gates is None:
        return {"opened": None, "none": None, "who": None,
                "reason": "no gate stack on this process"}
    try:
        return gates.windows_health()
    except Exception as exc:  # noqa: BLE001 - /health never fails a start
        return {"opened": None, "none": None, "who": None, "error": repr(exc)}


def _social_reads(brain: Any) -> Any:
    """BRIEF 522: the store the social layer's reads go through: the moment's
    read-ahead when one was built (its loop door sees them), else the store."""
    return getattr(brain, "social_store", None) or getattr(brain, "store", None)


def _last_bid_cause_health(store: Any) -> dict[str, Any]:
    """BRIEF 367: `/health.social.last_bid_cause`. Never raises."""
    from .social import last_bid

    try:
        return last_bid.cause_health(store)
    except Exception as exc:  # noqa: BLE001 - health never raises
        return {**dict.fromkeys(last_bid.CAUSE_HEALTH_FIELDS), "error": repr(exc)}


def _social_store_health(brain: Any) -> dict[str, Any]:
    """BRIEF 522, 525: the two store reads `social_health` publishes
    (`last_bid`, `last_bid_cause`), on the calling thread. Never raises."""
    from .social import last_bid

    try:
        return {"last_bid": brain._last_bid_health(),
                "last_bid_cause": _last_bid_cause_health(_social_reads(brain))}
    except Exception as exc:  # noqa: BLE001 - health never raises
        return {"last_bid": {**dict.fromkeys(last_bid.HEALTH_FIELDS),
                             "error": repr(exc)},
                "last_bid_cause": {**dict.fromkeys(last_bid.CAUSE_HEALTH_FIELDS),
                                   "error": repr(exc)}}


def _bid_economy_health() -> dict[str, Any]:
    """BRIEF 367: `/health.social.bid_economy`, the three knobs as read now."""
    from mind import curiosity

    from .social import empty_bid

    try:
        return {"curiosity_habituation": curiosity.habituation(),
                "curiosity_recovery_s": curiosity.HABITUATION_RECOVERY_S,
                **empty_bid.knobs()}
    except Exception as exc:  # noqa: BLE001 - health never raises
        return {"error": repr(exc)}


def swallow_sha8(exc: BaseException) -> str:
    """The first 8 hex of sha256 over `repr(exc)`.

    WHY A HASH AND NOT THE MESSAGE. `str(exc)` is a field we do not control,
    and `reseal_history` sits on the history path, whose whole content is
    Ryan's conversation: a `KeyError` or `ValueError` raised from a
    text-handling line can carry a fragment of it. The hash gives the one
    thing a reader needs -- "is this the same failure as the other 47?" --
    and carries nothing back. `repr` rather than `str` so a bare
    `KeyError('x')` and `ValueError('x')` of the same class are still told
    apart by their arguments.
    """
    import hashlib

    return hashlib.sha256(repr(exc).encode("utf-8", "replace")).hexdigest()[:8]


def build_swallowed_exception_row(
    *, site: str, exc: BaseException, since_start_s: float,
    session_id: str | None = None, ts: str | None = None,
) -> dict[str, Any]:
    """One `ledger` row per swallowed exception. Pure, so the round trip in
    `tests/rules/test_row_keys.py` asserts `set(row) == SWALLOWED_WRITES`
    against the real writer."""
    return {
        "event": SWALLOWED_EXCEPTION_EVENT,
        "ts": ts or _utc_now_iso(),
        SWALLOWED_SITE: site,
        SWALLOWED_EXC_TYPE: type(exc).__name__,
        SWALLOWED_EXC_SHA8: swallow_sha8(exc),
        SWALLOWED_SINCE_START_S: round(max(0.0, since_start_s), 3),
        SWALLOWED_SESSION_ID: session_id,
    }


class _LazySpeechHold:
    """`SpeechHold`'s one method, resolved at the moment of use. TASK 143 ITEM 1.

    `social/submit.py`'s `pre_checks` asks exactly one question of the hold --
    `held()`, "is the robot speaking right now" -- and it is read on every remark
    attempt. The brain's own `_speech_hold()` already answers "which valve is
    the live one" (the scheduler's once the lifespan has built it, the mind's
    before that, `_admission_hold` otherwise); binding that lookup rather than
    its RESULT is what stops a hold captured before the scheduler existed from
    being `None` for the process's whole life, which is what the social task was
    given until this task (see `Brain._bind_social_speech`).

    `held()` NEVER RAISES and FAILS CLOSED, the same direction `submit._held`
    takes: an unreadable valve is not an open one, because the thing on the
    other side of this door is the robot talking over Ryan.
    """

    __slots__ = ("_brain",)

    def __init__(self, brain: Any) -> None:
        self._brain = brain

    def held(self) -> bool:
        try:
            hold = self._brain._speech_hold()
        except Exception:  # noqa: BLE001 - see the docstring: fail closed
            log.warning("social: the speech hold could not be resolved",
                        exc_info=True)
            return True
        if hold is None:
            #: NO VALVE AT ALL is the one case that reads OPEN, and it is a brain
            #: with neither a scheduler nor a mind -- a test double, never a box.
            return False
        try:
            return bool(hold.held())
        except Exception:  # noqa: BLE001 - see the docstring: fail closed
            log.warning("social: the speech hold could not be read", exc_info=True)
            return True


class Brain:
    """The process: everything built, wired and torn down in one place."""

    def __init__(self, config: Config) -> None:
        self.config = config
        #: Monotonic: the instant this process's `brain_started` row was
        #: built, and the zero of `swallowed_exception.since_start_s`.
        #: Stamped here so a brain that never reaches `_record_start` (no
        #: store, a test) still measures from something real, and re-stamped
        #: in `_record_start` so the number on the row and the `ts` on the
        #: `brain_started` row name the same instant rather than differing by
        #: however long `start()` took to open the store.
        self._started_mono: float = time.monotonic()
        self.store: Any = None
        self.store_server: Any = None
        #: Task 38 Part B. None until `start()`; `health()` answers before
        #: `start()` on this box (both `ExecStartPre` barriers curl it), so
        #: every reader of these three must tolerate None rather than assume
        #: a started brain.
        self.identity: Any = None
        self.body_telemetry: Any = None
        #: Task 39 Part E. The double-tap recogniser and the one mute switch it
        #: throws. None until `start()`, like the three above, so `health()`
        #: answering before `start()` reports `null` rather than raising.
        self.gesture: Any = None
        self.mute: Any = None
        self.look_at: Any = None
        #: Task 39 Part F.2: the `sfx` tap. `None` before `start()`, like
        #: the rest; its counters are on `health()` for the reason the
        #: `look_at` ones are, and with a sharper case behind them -- this
        #: whole part exists because `sfx.played` read 0 for the life of
        #: the shell and nothing anywhere said so.
        self.sfx: Any = None
        #: Task 40 Part F: the `emotion` tap. `None` before `start()`, like the
        #: rest, and here for the same reason `sfx` is: `v2.build_emotion` has
        #: had no caller since Part A.3, so 598 `[EMOTION:x]` tags in 265
        #: replies since 2026-09-15 steered the VOICE and moved nothing.
        self.emotion: Any = None
        #: Task 38 Part E.4: the gaze relay. `None` when `BRAIN_GAZE_RELAY` is
        #: off or before `start()`; `health()` must answer either way.
        self.gaze_relay: Any = None
        #: BRIEF 668: the close look before a thing seen is asked about; None
        #: with the relay off or `BRAIN_LOOK_FIRST` off.
        self.look_first: Any = None
        #: Social autonomy A3; BRIEF 629: always built, no knob (`mood_push.wire`).
        self.mood_push: Any = None
        #: Social autonomy A2. `None` unless `BRAIN_GAZE_POLICY=1`.
        self.orient: Any = None
        #: Task 43 Part A: the rest watcher. `None` before `start()`, and
        #: `health()` must answer either way. It is the ONLY thing that
        #: advances `W` when no turn is arriving -- `self.gates.rest.tick` had
        #: one call site, inside `GateStack._decide` (`turn/gates.py:1201`).
        self.rest_watch: Any = None
        #: TASK 140: `None` unless `BRAIN_CAMERA_HEAL` is on.
        self.camera_heal: Any = None
        #: BRIEF 894 (c): built in every brain; `body.antennas_present` governs.
        self.body_app_start: Any = None
        #: TASK 131 B1: the social scene and the feed that drives it. Both
        #: `None` unless `BRAIN_SOCIAL_SCENE=1`. The task is the drainer; the
        #: feed is what the store calls.
        #:
        #: NEITHER IS IN `health()`, deliberately: B1's measures are queries
        #: over `state.social.scene` and the `social.opening` rows (brief,
        #: Landing), so nothing needs a readiness surface yet. The counters
        #: live in `SceneTask.describe()` and are logged once at attach; a
        #: `/health` block is C1's to add when something reads it.
        self.social_scene: Any = None
        self.social_scene_feed: Any = None
        self._social_scene_task: Any = None
        #: TASK 139: the moment, its answerer, its gate and the task that ticks it.
        #: All None until `BRAIN_SOCIAL_MOMENT` is on -- and until task 139 they were
        #: None on EVERY box, which is the gap 139 exists to close: the knobs were
        #: declared and read here and nothing constructed what they named, so arming
        #: the knob changed nothing at all.
        self.social_moment: Any = None
        self.social_answerer: Any = None
        #: BRIEF 493 (3): the loop his answer's release is scheduled on.
        self._answered_loop: Any = None
        self.social_gate: Any = None
        self.social_moment_task: Any = None
        #: TASK 355: the take-up hook for the bid's want (`_bind_last_bid_take_up`).
        self.last_bid_watch: Any = None
        self._social_moment_task_handle: Any = None
        #: TASK 46 ITEM 3: the periodic prefix warm's loop. `None` before
        #: `start()`, and `health()` must answer either way.
        self.periodic_warm: Any = None
        #: BRIEF 488 (2): the event loop's own report of what held it.
        self.loop_watch: Any = None
        #: BRIEF 612: `scheduler.collector.CollectorHold`, set by `serve` only.
        self.collector: Any = None
        #: 252: the re-attempt loop for the boot probes a dead engine
        #: defeats. Built beside `periodic_warm` because it waits on the
        #: same thing and runs on the same cadence.
        self.boot_probes: Any = None
        #: BRIEF 862: Tier A read once at boot, and the seal and warm it owes
        #: when the engine was down (`boot_engine`); its watch task.
        self.boot_engine = BootEngine()
        self._boot_engine_task: Any = None
        self.gateway: Any = None
        self.assembler: Any = None
        self.engine: Any = None
        #: Task 11 Part B: the three gates, built in `start()` and handed to
        #: the engine. `/health` reports their modes.
        self.gates: Any = None
        #: Task 10 Part D / task 11 Part F: the decode pacing the engine was
        #: built with. `start()` sets it; `/health` reports it as
        #: `decode_pacing`, which is the only way to see the mode a running
        #: brain is in without a paced turn to read off the ledger.
        self.pacing: Any = None
        #: Task 11 Part C: the in-process recall embedder and what it is.
        self.embedder: Any = None
        self.embedder_info: dict[str, Any] = {}
        self.hub: Any = None
        self.app: Any = None
        self.stt: Any = None
        self.tts: Any = None
        self.aligned: Any = None
        #: TASK 253: 158's one decision client, set by `_bind_deciders` and
        #: read by `_ask_dismissal`. None until the deciders are bound and on
        #: any box with no service configured, which is a row and not an error.
        self._decision_client: Any = None
        #: The attention block the prefix was padded to, and which of the
        #: four sources named it (`context.align.resolve_block_size`).
        #: Reported on `/health` as `prefix_block`.
        self.block_size: Any = None
        #: Task 11 Part D: the rendered-view writer (`SELF.md`, `ROOM.md`) and
        #: the last 04:00 prelude rebuild, both surfaced on `/health`.
        self.views: Any = None
        self.prelude: Any = None
        self.rewarm: Any = None
        #: BRIEF 404: the `## On my mind` section's off-turn re-seal
        #: (`context.mind_reseal.MindReseal`), built in `start()` once the
        #: prefix is aligned and polled from the lifespan.
        self.mind_reseal: Any = None
        #: 544: a forgotten person is listed in the sealed pages index, so
        #: the next off-turn re-seal renders the index fresh
        #: (`_on_people_written`, `reseal_prelude`).
        self._pages_index_owed = False
        #: BRIEF 404: ONE LOCK OVER EVERY CHANGE TO THE BASE AND EVERY SEAL
        #: MEASURED FROM IT -- the tools realign's align and re-seal, the 04:00
        #: rebuild, the per-turn reseal's `seal_history`, and the On-my-mind
        #: re-seal. A seal measured from a base another path is moving is the
        #: `StaleAlignmentError` family (invariant 3). Never held across a
        #: warm, which re-enters `seal_history` through `_seal_before_warm`.
        self._prefix_lock = asyncio.Lock()
        #: Task 11 Part E: built and started on the lifespan, not in `start()`.
        self.scheduler: Any = None
        #: Task 14 Part C. Built in `start()` when `BRAIN_MIND_LOOP` is on and
        #: attached to the scheduler in `_lifespan`, beside the integrations.
        self.mind: Any = None
        #: Task 18 Part A: the nightly window (01:45-04:45 local) as a pool of
        #: faculties with one target date. Built and attached on the lifespan
        #: beside the mind, for the same reason: which faculties exist depends
        #: on which engine modules this tree carries. `None` is a brain with
        #: `BRAIN_NIGHTLY=0`, or one whose `mind` package has no `nightly`.
        self.nightly: Any = None
        #: Task 12 Part B/C: the tool registry, and the core families that were
        #: registered onto it at start. The integration families are not here:
        #: they come and go with their probes.
        self.tools: Any = None
        self.tool_families: list[str] = []
        #: Task 12, closing addition 1: the rendered `tools` the current
        #: alignment was sealed with. `None` means "no tools were counted",
        #: which is what an empty registry sends. `_on_tools_changed` compares
        #: against it, so a probe that re-registers the same family with the
        #: same tools moves nothing and costs nothing.
        self.aligned_tool_specs: list[dict[str, Any]] | None = None
        #: The last `realign_and_rewarm` result, on `/health` as `realign`.
        self.realign: dict[str, Any] | None = None
        self._realign_task: Any = None
        #: BRIEF 407: the boot seal -- its tool count, its families, the boot
        #: probes -- and every family that changed the specs AFTER it
        #: (`late_families`, bounded). `/health.boot_seal`. `None` until
        #: `start()` has sealed.
        self.boot_seal: dict[str, Any] | None = None
        self._boot_sealed_at: float | None = None
        #: Monotonic: the earliest a runtime realign may run. The throttle.
        self._realign_after: float = 0.0
        #: Task 13 Part E: the last history reseal's result, on `/health` as
        #: `history.last_reseed`, and its own throttle and pending task. Keyed
        #: by nothing: one reseal at a time across every session, because they
        #: share one prefix and one engine to warm it on.
        self.history_reseed: dict[str, Any] | None = None
        self._history_task: Any = None
        self._history_after: float = 0.0
        #: Task 14 Part E.2, `per_turn` only: the last summary call's record on
        #: `/health` as `history_summary`, the loop the store's view hook hands
        #: work back to (the hook may fire on a worker thread), and the session
        #: whose seal is owed one more pass because a turn landed while the
        #: last one was still running.
        self.history_summary: dict[str, Any] | None = None
        self._history_loop: Any = None
        self._history_owed: str | None = None
        #: BRIEF 900: the warm a landed reply starts at once (`warm_landed`),
        #: one in flight per session as `(head key, task)`; the seal task
        #: that is only awaiting one (`_history_busy` lets a newer reply's
        #: seal start beside it); and the counts of what it did.
        self._landed_flights: dict[str, tuple[tuple[str, int], Any]] = {}
        #: BRIEF 900: the last reply row landed per session (`_on_turn_row`,
        #: which has just read it): a held tail's rows never move the
        #: region's `last_row_id`, so the head a warm covers is this.
        self._landed_heads: dict[str, int] = {}
        #: BRIEF 900b: the reply row each session's last seal was started for,
        #: and how its line renders (`_said_key`), so a re-fire of the `turns`
        #: hook on that same row is not taken for a reply landing.
        self._landed_said: dict[str, tuple[int, tuple[bool, bool]]] = {}
        self._history_warming: Any = None
        self.landed_warms: dict[str, int] = {"started": 0, "shared": 0,
                                             "superseded": 0}
        #: BRIEF 531: overheard words open per session since the last seal
        #: (`_on_overheard_row`).
        self._overheard_open: dict[str, int] = {}
        #: Task 14 Part D.10: at most one summary call in flight in this
        #: process, whatever the sessions are doing. `SessionHistory` already
        #: allows one per region; on a robot with a second session open (the
        #: console's, the mind's `reachy-iv`) that would be two Tier A calls at
        #: priority 1 at once, which is the load D-D1 was made of.
        self._summary_session: str | None = None
        #: BRIEF 600 (planning's ruling 2(ii)): Tier A's `max_model_len`, off
        #: the boot probe (`brain_started`), and the fold at the context's hard
        #: edge while it is in flight: `(session, done)`, awaited by that
        #: session's next run (`RunEngine.history_gate`).
        self._tier_a_max_model_len: int | None = None
        self._edge_fold: tuple[str, asyncio.Event] | None = None
        #: BRIEF 602: the deferrable scope of a Tier B fold in flight, which
        #: his speech onset aborts (`_on_speech_onset`); None otherwise.
        self._fold_scope: Any = None
        #: The self-retry for a summary that was deferred (the robot was
        #: speaking) or that failed (the backoff). Without it a region that
        #: reaches its ceiling on the LAST turn of a conversation -- or that is
        #: already over it at a restart -- waits for the next person to speak,
        #: because `needs_summary` is only ever asked after a seal.
        self._summary_retry: Any = None
        #: Task 12 Part D: the integration supervisor. Built in `start()`,
        #: attached to the scheduler on the lifespan.
        self.integrations: Any = None
        #: Task 13 Part A: the console's in-process event bus, built BEFORE
        #: the engine because the engine's `broadcast` is tapped through it
        #: (`brain.console.frame_tap`), and the console API object once it is
        #: mounted (`None` with no `CONSOLE_TOKEN`).
        self.events: Any = None
        self.console: Any = None
        #: Task 10 Part A.3: `/health` reports `warming` until the synthetic
        #: turn on the aligned prefix has finished (or failed).
        self.ready = not config.prefix_warm
        self.warm: dict[str, Any] | None = None
        self._warm_task: Any = None
        #: TASK 46 ITEM 3. `time.monotonic()` at the end of the last warm of
        #: ANY kind -- startup, a reseal's re-warm, the 04:00 rebuild, a tools
        #: realign, or the periodic loop's own -- because every one of them is
        #: this method. `PeriodicWarm.hold` measures its interval from here, so
        #: the loop can never pile onto a warm another caller just paid for.
        #: `None` until the first warm is ISSUED (a deferred warm sends
        #: nothing and does not stamp it).
        self._warm_last_at: float | None = None
        #: TASK 46, the tail item. `True` while the warm's prompt ends at the
        #: SEALED BOUNDARY (stable prefix + sealed history + an empty user
        #: message, `SEALED_TAIL_TOKENS` above the seal and no more). Latched
        #: to `False` -- for the life of the process, loudly, and on the
        #: ledger row -- only if this engine answers `400 "No user query found
        #: in messages."` to that shape, which is the one way it can be
        #: rejected and the thing a silent fallback would hide. See
        #: `warm_prefix`.
        self._warm_sealed_tail: bool = True
        #: Task 18, the 2026-09-07 ruling on the per-turn seal's warm. One
        #: pending warm per session, latest wins: a session that seals ten
        #: times while the robot is talking owes one warm when the audio
        #: stops, not ten. `session -> {"session", "seal_first"}`.
        self._warm_pending: dict[str, dict[str, Any]] = {}
        #: TASK 96 B lever (b): the per-turn seal deferred behind the same
        #: valve its warm already waits on, so the two run back to back. One
        #: per session, latest wins -- ten seals under one reply owe ONE when
        #: the audio stops, exactly as `_warm_pending` does above.
        self._seal_pending: dict[str, dict[str, Any]] = {}
        self._seal_hold: Any = None
        self._seal_loop: Any = None
        self._seal_backstop_task: Any = None
        self._seal_deferred = 0
        self._seal_resumed = 0
        #: How many deferred seals the BACKSTOP had to take, because no
        #: release ever came. Non-zero means replies are ending without an
        #: `audio.end` and is worth a look; it is reported rather than
        #: silently absorbed.
        self._seal_backstop_fired = 0
        #: The bound on a deferral. Results 96 B measured today's exposure
        #: window at p50 ~13 s wide (`[_finalize, audio.end + warm]`), so a
        #: normal release lands far inside this; 60 s is the "no release is
        #: coming" case -- a cancel, a barge, a closed socket -- and bounds
        #: how long the region may grow unsealed.
        self._history_defer_backstop_s = 60.0
        #: The loop the deferral was taken on, so a release that arrives from
        #: anywhere hands the work back to it, and the valve the live release
        #: waiter sits on. Both set in `_defer_warm`.
        self._warm_loop: Any = None
        self._warm_hold: Any = None
        #: The task that runs the warms a release let go, and the counters
        #: `/health.prefix_warm_deferrals` reports: deferred, dropped for a
        #: voice turn, and resumed after the last audio chunk.
        self._warm_resume: Any = None
        self._warm_deferred = 0
        self._warm_dropped = 0
        self._warm_resumed = 0
        self._stopped = False
        #: BRIEF 878: a boot task's holder of the store, by its attribute.
        self._holds: dict[str, Any] = {}
        from .scheduler import SpeechHold
        from .voice_admission import VoiceAdmission
        self.voice_admission = VoiceAdmission(self, enabled=config.voice_admission)
        self._admission_hold = SpeechHold()
        self._admission_hold.admission = self.voice_admission.busy
        self._warm_voice_waiter: Any = None
        self._engine_verify_task: Any = None
        self.engine_verification: dict[str, Any] = {"status": "pending", "warnings": []}
        #: BRIEF 426: re-runs `_verify_engine_boot` when the running engine's
        #: key (`Id`, `StartedAt`) differs from the verified one -- seen by the
        #: first Tier A success after a connection failure (the gateway's
        #: `reachability`) or by a periodic inspect at most once a minute.
        #: Built here, pure; its loop starts in `_lifespan`.
        self.engine_reverify = EngineReverify(self)
        #: BRIEF 417: when `start()` began (UTC), and the engine log's jinja2
        #: traceback count over the minute after it -- `/health.engine`.
        #: `None` until read, which is a different fact from a read 0.
        self._boot_started_at: Any = None
        self._boot_tracebacks_task: Any = None
        self.engine_boot_tracebacks: dict[str, Any] = {"boot_tracebacks": None,
                                                       "reason_code": "pending"}

    #: The teardown step in flight, for the line `shutdown` logs on the
    #: deadline. Task 36 Part A.2.
    _shutdown_step: str = "none"

    def _scene_in_conversation(self) -> bool:
        """TASK 167: the emotion tap's reading, from the one shared reader.

        `social.scene.in_conversation` is the single speller of
        `conversation.state in CONVERSATION_ACTIVE_STATES`; this method exists
        only to bind the store, so the tap can be built before the scene has
        ever been written. Never raises -- the helper swallows and returns
        False, which is the permissive direction (a missing reading animates
        in full, Ryan's rule).
        """
        from .social import scene as social_scene

        return social_scene.in_conversation(self.store)

    def _gaze_decision(self) -> dict[str, Any]:
        """The decider's own inputs for a gaze row, or `{}`. TASK 242.

        **LATE-BOUND, FOR `_aside_band`'S REASON**: `self.social_moment` is
        built at the social block far below the relay's construction, so this
        cannot be a value handed to the row writers; it is read at row time,
        by which point the moment exists -- or does not, and the row carries
        the four fields not at all.

        **AND THE ABSENT CASE WRITES NOTHING RATHER THAN ZEROS**, which is the
        2026-10-14 `rest_factor` lesson: a `getattr` with a safe default over a
        duck-typed object can never report ABSENT, and `best_f: 0.0` beside
        `policy: follow` would read as a decision taken at zero focus rather
        than as a row written with no decider in the process. With
        `BRAIN_SOCIAL_MOMENT=0` there IS no decider and the fields are
        honestly missing; `GAZE_POLICY_KEYS` is a containment set for exactly
        this reason.
        """
        moment = getattr(self, "social_moment", None)
        reading = getattr(moment, "gaze_decision", None)
        if reading is None:
            return {}
        try:
            out = reading()
        except Exception:  # noqa: BLE001 - a row never costs the head
            log.warning("gaze row: the decision reading raised", exc_info=True)
            return {}
        return dict(out) if isinstance(out, dict) else {}

    def _gaze_policy_row(self, policy: Any, previous: Any, at: float) -> None:
        """One `social.gaze_policy` row per policy change. Social autonomy A1.

        TASK 242 puts the decider's own numbers on it: `best_who`, `best_f`,
        the band and the SIZE of `present`. `best_f` went to `openness_for`
        and to `render` and decided every one of these rows and appeared on
        none of them (0 of 16,582), so an exchange in which the head followed
        the wrong person could only be read by reconstructing the decider's
        input from other rows.
        """
        from .body.gaze_policy import describe
        from .social import rows as social_rows

        row = {"event": social_rows.GAZE_POLICY, **describe(policy),
               "from": previous.kind, **self._gaze_decision()}
        self.store.append("ledger", {"source": social_rows.SOURCE, "json": row},
                          writer="brain.body.gaze_policy")

    def _gaze_aside_row(self, dwell_s: float, bearing_deg: float, at: float,
                        return_deg: float | None = None,
                        conversation: bool | None = None) -> None:
        """One `social.gaze_policy` row of kind `aside`. TASK 226, BRIEF 378.

        Separate from `_gaze_policy_row` because an aside is NOT a policy
        change -- `set` is never called for one -- so it cannot ride the
        `on_change` callback. Numbers only: the dwell and the bearing the head
        actually went to, never who it looked away from.

        BRIEF 378: written ONCE per aside, at its END, with `return_deg` -- the
        bearing the head was sent back to (None: nothing to return to, or a
        policy change cut it off) -- and `conversation`, whether the flag was
        open when it began.
        """
        from .social import rows as social_rows

        row = {"event": social_rows.GAZE_POLICY, "policy": "aside",
               "from": "follow", "dwell_s": round(float(dwell_s), 3),
               "bearing_deg": round(float(bearing_deg), 1),
               social_rows.GAZE_ASIDE_RETURN_DEG: (
                   None if return_deg is None else round(float(return_deg), 1)),
               social_rows.GAZE_ASIDE_CONVERSATION: (
                   None if conversation is None else bool(conversation)),
               #: TASK 242: the same four as the policy row, so a row that
               #: says the head looked AWAY says who it was looking at.
               **self._gaze_decision()}
        self.store.append("ledger", {"source": social_rows.SOURCE, "json": row},
                          writer="brain.body.gaze_policy")

    def _look_first_busy(self) -> bool:
        """BRIEF 668: his turn or the robot's own reply is live. Never raises;
        an unreadable state is not busy (the camera's own onset watch still
        calls a look off at his voice)."""
        from . import speaking_state
        from .tools.camera import onset_state

        try:
            if onset_state()[0]:
                return True
            return bool(speaking_state.writer().describe().get("busy"))
        except Exception:  # noqa: BLE001
            return False

    def _offline_glance(self, run: Any) -> None:
        """BRIEF 842 (1): the body's quiet acknowledgement of a turn of his
        while Tier A is down -- a glance at the face in view, no speech. A
        brain without a body (no gaze relay) does nothing."""
        relay = self.gaze_relay
        if relay is None:
            return
        from .body.gaze_policy import Glance
        from .social import rows as _social_rows

        dwell = sum(_social_rows.GLANCE_ASIDE_DWELL_S) / 2.0
        relay.set_policy(Glance(who=None, dwell_s=dwell))

    def _conversation_open(self) -> bool | None:
        """TASK 356: `GateStack.conversation_open`, or None with no gates."""
        gates = self.gates
        if gates is None:
            return None
        return gates.conversation_open()

    def _aside_band(self, factor: float) -> tuple[float, float] | None:
        """The look-aside period band now, or None. TASK 226's cadence seam.

        **LATE-BOUND ON PURPOSE.** `self.social_moment` is built at the social
        block far below the relay's own construction, so this cannot be a value
        handed to `GazePolicyDriver`; it is a method the driver calls per draw,
        by which time the moment exists (or does not, and the driver counts the
        refusal rather than going quiet).

        `f` is the moment's own best focus. `robot_speaking` comes from the
        SCENE'S conversation row and not from the moment, because the moment
        does not retain it -- it is threaded through the decision pass and
        discarded. `rest_factor` is the DRIVER's, passed in, so the cadence and
        the slew that executes it scale by one reading of one quantity.
        """
        moment = self.social_moment
        if moment is None:
            return None
        from .social.moment import glance_aside_period_s

        try:
            speaking = bool((self._scene_conversation() or {}).get("speaking"))
        except Exception:  # noqa: BLE001 - a cadence read never stops the head
            speaking = False
        return glance_aside_period_s(f=float(getattr(moment, "_best_f", 0.0)),
                                     robot_speaking=speaking, rest_factor=factor,
                                     engagement=self._engagement_level())

    def _engagement_level(self) -> float:
        """BRIEF 633 (4): 632's level of the person it is talking with, off
        the moment (`Moment.engagement_level`, memory); 0.0 with none."""
        moment = self.social_moment
        reader = getattr(moment, "engagement_level", None)
        if reader is None:
            return 0.0
        try:
            return float(reader())
        except Exception:  # noqa: BLE001 - a gaze read never stops the head
            return 0.0

    def _aside_dwell(self) -> tuple[float, float]:
        """BRIEF 633 (4): the look-aside dwell band now, per draw
        (`moment.glance_aside_dwell_s`): it returns to him sooner when the
        talk is raised."""
        from .social.moment import glance_aside_dwell_s

        return glance_aside_dwell_s(engagement=self._engagement_level())

    def _scene_conversation(self) -> Any:
        """The scene's conversation row, or None.

        BRIEF 798b (4): from the scene task's own last row in memory (the row
        it writes, and reloads at boot), not a keyed `get` on the loop per
        aside draw (`_aside_defer`, `_aside_band`). Without a scene task the
        row is read off the loop and held (`_gaze_read`)."""
        scene = getattr(self, "social_scene", None)
        if scene is not None:
            payload = getattr(scene, "_last_row", None) or {}
        else:
            def read() -> Any:
                row = self.store.get("state", "social.scene")
                return (row or {}).get("json") or {}

            payload = Brain._gaze_read(self, ("scene",), read, pending=None) or {}
        got = payload.get("conversation") if isinstance(payload, dict) else None
        return got if isinstance(got, dict) else None

    #: BRIEF 798b (4): how long a gaze read's held answer serves before it is
    #: read again (the driver's own room re-check, `ROOM_RECHECK_S`).
    GAZE_READ_FRESH_S = 1.0

    def _gaze_read(self, key: tuple[Any, ...], read: Callable[[], Any], *,
                   pending: Any) -> Any:
        """BRIEF 798b (4): a gaze-policy read, made on the gaze's own worker
        thread and HELD: the policy is asked on the loop at 8 Hz, and
        `binder.left_since`, `room_holds`, `key_bound_to` and the scene row
        were store reads there. The held answer is returned, and a new read
        started when it is older than `GAZE_READ_FRESH_S`; with none held
        yet, `pending`. Off the loop the read is made here. Never raises."""
        from .store.read_ahead import on_the_loop, submit_off_the_loop

        if not on_the_loop():
            try:
                return read()
            except Exception:  # noqa: BLE001 - a gaze read never stops the head
                return None
        held: dict[tuple[Any, ...], tuple[Any, float]] = self.__dict__.setdefault(
            "_gaze_held", {})
        reading: set[tuple[Any, ...]] = self.__dict__.setdefault("_gaze_reading", set())
        got = held.get(key)
        now = time.monotonic()
        if key not in reading and (got is None or now - got[1] >= Brain.GAZE_READ_FRESH_S):
            reading.add(key)
            if len(held) > 256:
                held.clear()

            def made() -> None:
                try:
                    value = read()
                except Exception:  # noqa: BLE001 - unread is released, as before
                    value = None
                held[key] = (value, time.monotonic())
                reading.discard(key)

            try:
                submit_off_the_loop("gaze-reads", made)
            except Exception:  # noqa: BLE001 - a pool that will not take it
                reading.discard(key)
        return pending if got is None else got[0]

    def _aside_defer(self) -> bool | None:
        """TASK 226 step 2: hold a due aside while a turn of HIS is live.

        `his_turn_live` is task 227 step 1's own function, reused rather than
        retyped -- the rule that a check a tracked tool already answers is not
        written again.

        **BRIEF 378: THE IMPORT IS FROM WHERE IT LIVES, INSIDE THE GUARD.** From
        226 to 378 this line read `from .social.scene import his_turn_live`,
        OUTSIDE the try; the function lives in `social/moment.py`, so every call
        raised ImportError, the driver read the throw as "not his turn", and the
        deferral never held once (live `/health` `policy.last_error` said so).
        Now any failure answers None -- "could not tell" -- which the driver
        DEFERS on and counts as `asides_defer_failed`: fail closed.
        """
        try:
            from .social.moment import his_turn_live

            conversation = self._scene_conversation()
            if not conversation:
                return False
            return bool(his_turn_live(conversation))
        except Exception:  # noqa: BLE001 - a deferral never stops the head
            log.warning("gaze aside: the deferral could not be read; deferring",
                        exc_info=True)
            return None

    def _leave_unmute(self, wake: Any, gone_s: float | None = None) -> dict[str, Any] | None:
        """BRIEF 489 (decision 188): his `person.leave` releases the console mute;
        BRIEF 644 (decision 244): called by the mind's ordinary tick once he has
        been gone `MUTE_LEAVE_COOLDOWN_S`, with `gone_s` for the row's cause.

        Late-bound over `self.mute`, the ONE `MuteSwitch` the double tap holds
        and the switch the console's button reaches the same state through;
        `release_on_leave` is a `set(False)`, so the console, the body and the
        knob mirror see one state. None before `start()` builds the switch.
        """
        mute = self.mute
        if mute is None:
            return None
        return mute.release_on_leave(wake.payload or {}, row_id=wake.row_id, ts=wake.at,
                                     gone_s=gone_s)

    def _voice_mute(self, cause: Any) -> dict[str, Any] | None:
        """BRIEF 501 (decision 190): his "mute yourself" sets the console mute.

        Called by the gate stack once the acknowledgement's run has played
        (`GateStack.note_speaker_drained`). Late-bound over `self.mute`, the
        ONE `MuteSwitch` the double tap and the leave hold;
        `mute_by_voice` is a `set(True)`, so the console, the body and the
        knob mirror see one state. None before `start()` builds the switch.
        """
        mute = self.mute
        if mute is None:
            return None
        return mute.mute_by_voice(cause or {})

    def _voice_mute_taken_back(self, cause: Any) -> dict[str, Any] | None:
        """BRIEF 511: his barging words took a "mute yourself" back; one
        `body.mute_taken_back` row (`MuteSwitch.mute_taken_back`), nothing set.
        None before `start()` builds the switch."""
        mute = self.mute
        if mute is None:
            return None
        return mute.mute_taken_back(cause or {})

    def _gaze_room_hold(self, who: str, since: float, at: float) -> str | None:
        """BRIEF 386: does the room still hold `who` while his face is lost?

        `ROOM_LEFT` when a `person.leave` naming him was written since his last
        face (`binder.left_since`); else 383's test, reused and not retyped
        (`binder.room_holds`: `identity_states` names him, or his `entities`
        row was seen inside `IDENTITY_LINGER_S`): `ROOM_HOLDS` or
        `ROOM_EXPIRED`. None -- release -- when the ledger cannot be read.
        """
        from .body import gaze_policy as gp
        from .turn import binder

        if not who.startswith(binder.KNOWN_ENTITY_PREFIX):
            return None
        name = who[len(binder.KNOWN_ENTITY_PREFIX):]
        store = self.store

        def read() -> str | None:
            left = binder.left_since(store, name, since)
            if left is None:
                return None
            if left:
                return gp.ROOM_LEFT
            return gp.ROOM_HOLDS if binder.room_holds(store, name, at) else gp.ROOM_EXPIRED

        #: BRIEF 798b (4): read off the loop and held; until the first answer
        #: lands (within the driver's next re-check) the room holds him, the
        #: state his face was in a frame ago.
        return Brain._gaze_read(self, ("room", name, since), read, pending=gp.ROOM_HOLDS)

    def _gaze_bound(self, key: str, who: str) -> bool | None:
        """BRIEF 386: is the face key `key` the room's for `who` (a re-keyed
        track)? `binder.key_bound_to`."""
        from .turn import binder

        store = self.store
        #: BRIEF 798b (4): read off the loop and held; unanswered is "not
        #: bound yet", and the next frame asks again.
        return Brain._gaze_read(self, ("bound", key, who),
                               lambda: binder.key_bound_to(store, key, who), pending=None)

    async def start(self) -> Any:
        import datetime as _dt

        #: BRIEF 878: first, before any `to_thread`: the default executor
        #: counts each holder's threads, so its stop step can await them.
        _holders.install()

        from .body import BodyTelemetry, BrainIdentity, Hub, build_app
        from .body import emotion as body_emotion
        from .body import look as body_look
        from .body import sfx as body_sfx
        from .body.gaze_policy import GazePolicyDriver, boot_policy
        from .body.gaze_relay import GazeRelay
        from .body.gesture import GestureRecogniser
        from .body.mute import MuteSwitch
        from .body.rest_watch import WRITER as REST_WATCH_WRITER
        from .body.rest_watch import RestWatcher
        from .body.telemetry import LEDGER_SOURCE as TELEMETRY_SOURCE
        from .body.telemetry import WRITER as TELEMETRY_WRITER
        from .console import EventBus as ConsoleEventBus
        from .console import frame_tap as console_frame_tap
        from .context import resolve_block_size
        from .context.recall import embed_turn, recall_for_turn
        from .gateway import GatewayConfig, ModelGateway, TierConfig, store_ledger_sink
        from .social import rows as _social_rows
        from .social.l4 import check_run as _l4_check_run
        from .social.l4 import precheck_run as _l4_precheck_run
        from .social.l4 import speakable as _l4_speakable
        from .store import Store, StoreServer
        from .turn import LoopClock, RunEngine
        from .turn.gates import GateStack, RemarkHold, SilenceHold

        # BRIEF 417: the start of the brain's first minute, the window
        # `/health.engine.boot_tracebacks` is read over.
        self._boot_started_at = _dt.datetime.now(_dt.UTC)
        cfg = self.config
        # BRIEF 488 (2): FIRST, so the boot itself is on the trace.
        self._start_loop_watch()
        self.store = Store.open(pathlib.Path(cfg.store_path).expanduser())
        log.info(
            "store: %s (schema version %s)", self.store.path, self.store.schema_version
        )
        # Task 20 Part A: the voice gateway records what became of each reply's
        # audio on the turn (migration 0009). Without this bind the recorder has
        # no store and every call is a silent no-op, so the column stays empty
        # and looks like a bug in the corpus rather than a missing wire.
        from .mind_loop.speech_outcome import RECORDER

        RECORDER.bind(self.store)
        # BRIEF 960 (A), (C): a reply that tells today's briefing is a
        # delivery, tool or no tool; and one already spoken today is marked
        # given now, so the open task does not survive the restart.
        from .integrations.briefing import bind_delivery

        bind_delivery(self.store)
        # TASK 75 PART B.2: the same wire, for the state row perception's scene
        # gist yields on. Without this bind `SpeakingWriter.note` is a no-op,
        # `state.voice.speaking` never appears, and the gist reads a missing
        # row as NOT BUSY -- which is the pre-task-75 behaviour, not a new
        # failure, and is why the no-op is silent rather than loud.
        from .speaking_state import WRITER as SPEAKING_WRITER

        SPEAKING_WRITER.bind(self.store)
        #: 260 STEP 2: and the same writer's FALLING edge re-stamps the
        #: addressing window's base. Bound here beside the store because it
        #: is the same object's wiring, in a method so a test can drive it.
        self._bind_speech_edges(SPEAKING_WRITER)
        if self.store.current_session_id() is None:
            # First boot: open the day so `state.session_id` exists and the
            # 04:00 boundary has a previous session to name.
            self.store.day_boundary(writer="brain.app", session_id=cfg.session_id)

        self.store_server = await self._start_store_socket(StoreServer)

        #: BRIEF 917 (3): the recall embedder's load (`embed.load`, onnxruntime
        #: building its session: 201-203 ms of CPU at 06:20:44Z, 11:56:26Z,
        #: 13:24:04Z 12-09) is still made here at boot, on a worker thread:
        #: the body's socket and the console are served while it builds.
        embedder = await asyncio.to_thread(self._build_embedder)
        self.gateway = ModelGateway(
            GatewayConfig(
                a=TierConfig(base_url=cfg.tier_a_url, served_model_name=cfg.tier_a_model),
                b=TierConfig(
                    base_url=cfg.tier_b_url,
                    served_model_name=cfg.tier_b_model,
                    # Task 22: `gateway.py` sends `Authorization: Bearer` only
                    # when this is non-empty, so an unkeyed Tier B is untouched.
                    api_key=cfg.tier_b_key,
                ),
            ),
            ledger=store_ledger_sink(self.store),
            # Task 123: `_check_ambient_hold`'s swallowed exception, recorded.
            swallowed=self._record_swallow,
            # Task 11 Part C: the recall embedder, in this process and behind
            # the same ledger. Built (and loaded) here so no turn pays the
            # 187 ms, and so `/health` can say which one this box got.
            embedder=embedder,
            # BRIEF 426: each Tier A request's transport outcome, so the first
            # success after a connection failure checks the engine's key.
            reachability=self.engine_reverify.note_transport,
            # BRIEF 849: each down spell's opening and closing on the ledger
            # (`engine.down`, `engine.up`), the opening felt. BRIEF 862: and
            # the boot's engine watch is woken by `engine.up`.
            spells=self.boot_engine.spell_tap(_felt_faults().spell_writer(self.store)),
        )
        # BRIEF 862: ONE bounded read of Tier A, after the store socket and
        # before anything that needs the model. Down, it opens 842's spell now
        # and the seal and the warm below are owed until it answers.
        await self._engine_at_boot()

        # Task 12 Part B, moved AHEAD of the alignment by the closing
        # additions. The registry is built and the four core families are
        # registered here, before `_align`, because the chat template renders
        # the tool definitions at the HEAD of the system message: the tools
        # text is a whole block and a half of stable prefix, and an alignment
        # that does not count it seals a boundary that far past a block
        # (`docs/results/12-brain-slice-3.md`, "Prefix warm with tools").
        #
        # THE SIZE IS DATED, BECAUSE IT GROWS WITH THE REGISTRY and a literal
        # here went stale for five weeks: **1,436 tokens was measured
        # 2026-09-06 on a SEVEN-tool registry**, before `enrolment` and `rest`
        # existed. The same head is **2,165** through Tier A's `/tokenize`
        # (gx10-1, 2026-10-14) and **2,170** rendered from the engine's own
        # template on gx10-2 the same hour, at nine tools -- so anything
        # budgeting 1,436 today is ~730 light (task 172, gx10-1's find, after
        # the figure had been recited unqualified at four sites in this file).
        # Nothing here depends on the number: the aligner COUNTS the rendered
        # specs (`prefix_token_counter`) rather than reading a constant, which
        # is why a stale comment cost nothing but a reader's confidence.
        # Integration families still come and go with their probes
        # (`REWRITE-PLAN.md:494-496`), which is what `_on_tools_changed`
        # below is for; an empty registry renders no specs, so the request
        # carries no `tools` field and the loop never runs.
        self.tools = ToolRegistry()
        log.info(
            "tools: registry built, loop cap %d iteration(s), default timeout %.3g s",
            cfg.tool_max_iterations,
            cfg.tool_timeout_s,
        )
        # Task 12 Part C: the four families that do not sit behind a probe --
        # camera, deep_think, memory, web. Guarded, because a brain whose tools
        # package predates Part C must still start: an empty registry renders no
        # specs, the request carries no `tools` field, and the loop never runs.
        # BRIEF 430: THE CAMERA'S DURATION, READ ONCE, HERE, ABOVE THE SEAL.
        # The median `look_ms` of its last 20 successful looks fixes both the
        # tool's description and TOOLS.md's `{{camera_look}}` for this boot;
        # nothing re-reads it, so a look taken now cannot move the prefix.
        from .tools.camera import look_median_ms, look_phrase
        #: BRIEF 917 (1): read on a worker (12-09 12:13:57Z, 205 ms in
        #: `_query` here, on the loop).
        self.camera_look_ms = await asyncio.to_thread(look_median_ms, self.store)
        log.info("tools: camera look median %s over the recent looks; the "
                 "prompt says %r for this boot",
                 "none" if self.camera_look_ms is None
                 else f"{self.camera_look_ms:.0f} ms",
                 look_phrase(self.camera_look_ms))
        try:
            from .tools import register_core_families
        except ImportError as exc:  # pragma: no cover - the pre-Part-C tree
            log.warning("tools: no core families (%s)", exc)
            self.tool_families = []
        else:
            #: BRIEF 651: the camera's closer look, bound to the gaze relay and
            #: the look tap by READERS -- both are built further down.
            from .body.close_look import CloseLook

            self.close_look = CloseLook(self.store, relay=lambda: self.gaze_relay,
                                        tap=lambda: self.look_at)
            self.tool_families = register_core_families(
                self.tools, store=self.store, gateway=self.gateway, config=cfg,
                camera_look_ms=self.camera_look_ms,
                camera_close_look=self.close_look,
            )
            log.info(
                "tools: %d core famil%s registered (%s), %d tool(s): %s",
                len(self.tool_families),
                "y" if len(self.tool_families) == 1 else "ies",
                ", ".join(self.tool_families) or "-",
                len(self.tools),
                ", ".join(self.tools.names()) or "-",
            )

        # Task 11 Part F: what block to pad to. A prefix padded to the wrong
        # multiple ends mid-block and is re-prefilled from there on every turn
        # (results 11, D.2; task 55 Part D again, worse).
        #
        # CHANGED 2026-09-25: THIS RAISES RATHER THAN GUESSING. Task 11 asked
        # the engine -- `/metrics` first, "the authority" -- and fell back to
        # a compiled-in 1,568. On this engine `/metrics` reports
        # block_size="4" and the cache demonstrably hits in 1,600-token steps
        # (n = 2,201 non-zero `cached_tokens` since the serve line, GCD
        # exactly 1,600, zero violations), so the authority was off by a
        # factor of 400 and the fallback belonged to a dead engine.
        # `BRAIN_PREFIX_BLOCK` is now required and this line refuses to start
        # the brain without it, naming the variable
        # (`context.align.BlockSizeUnset`). The refusal is the point: a brain
        # that starts on the wrong block still answers, and only
        # `cached_tokens` would ever say otherwise.
        self.block_size = resolve_block_size(override=cfg.prefix_block, logger=log)
        # Brief 432: the history ceiling's default is a span in tokens, so it
        # is turned into blocks HERE, on the block just read -- not a constant
        # sized for one engine's block.
        cfg.history_max_blocks = history_ceiling(cfg.history_max_blocks,
                                                 self.block_size.tokens)
        from .tools.camera import prompt_variables
        self.assembler = build_assembler(
            cfg, self.store, block=self.block_size.tokens,
            # Brief 430: the same boot read the camera tool was built with.
            prompt_vars=prompt_variables(self.camera_look_ms),
            swallowed=self._record_swallow,
            on_history_reseed=self._on_history_reseed,
        )
        # BRIEF 686 (5): THE SOUL AS LOADED IS SEEDED ONCE into the robot's
        # self-ledger, every sentence an observation of origin `seed`; a text
        # that moved on disk since is noted as his hand. Never fatal.
        self._seed_soul()
        # Task 14 Part E.2: `per_turn` needs one event the process did not have
        # -- "a turn became terminal" -- and the store already fires one.
        # `spend_down` registers nothing and is byte for byte what it was.
        if cfg.history and cfg.history_layout == LAYOUT_PER_TURN:
            self._arm_per_turn_seal()
        # Task 11 Part B, the two lines that part named: the three gates in
        # order behind the engine's `Gate` protocol, and the structural-silence
        # classifier. Every mode defaults to `shadow` -- the gate decides, the
        # `ledger` records the ruling, the turn runs anyway -- so wiring this
        # cannot make the robot go quiet in front of a person, and Part F can
        # read what the gates would have done.
        #
        # ONE clock for both. The rest scalar's decay and the floor gate's
        # windows are durations on the engine's monotonic clock; the gates take
        # a second, wall clock of their own for `state.room_now.ts`, which
        # another process wrote in wall time.
        clock = LoopClock()
        self.gates = GateStack(
            config=cfg.gates or GateConfig(),
            store=self.store,
            gateway=self.gateway,
            clock=clock,
            swallowed=self._record_swallow,
            #: 643: whose waiting question the room's emptying ends.
            session_id=cfg.session_id,
        )
        #: TASK 228: the dismissal's thirty minutes (fifteen until
        #: RYAN-DECISIONS 98 amended it), wired LATE-BOUND for
        #: `_gaze_decision`'s reason -- `self.social_moment` is built later
        #: and may be None for the whole process (`BRAIN_SOCIAL_MOMENT=0`), so
        #: the callable reads it at the call and the gate owns no reference to
        #: an object that might never exist.
        #:
        #: TASK 253: `ask_dismissal` is late-bound for a second reason --
        #: `DecisionClient.from_env` is read at the ASK and not here, so a
        #: service configured after boot is reachable without a restart, and a
        #: box with none configured binds a callable that returns None rather
        #: than leaving the gate unable to tell "not configured" from "no
        #: answer". The two are different rows.
        #: TASK 255 step 1: `ask_addressed` is bound the same way and for the
        #: same reasons. It is the SHADOW ask -- nothing consumes its answer
        #: -- and binding it costs nothing on a box whose knob is off,
        #: because `_addressed_shadow` checks the config before it is called.
        #: BRIEF 501: his "mute yourself", late-bound over `self.mute` (built
        #: in `start()`), for `_leave_unmute`'s reason.
        self.gates.bind(withdraw=self._social_withdraw,
                        ask_dismissal=self._ask_dismissal,
                        ask_addressed=self._ask_addressed,
                        mute_by_voice=self._voice_mute,
                        #: BRIEF 511: and his barging words taking it back.
                        mute_taken_back=self._voice_mute_taken_back)
        #: BRIEF 637 (5): how it woke reaches the mood's fast layer. Bound to
        #: the ONE scalar, late-bound over `self.mind` for the tz and who.
        self.gates.rest.on_woke = self._rest_woke
        # TASK 70 PART A.3, why the gate stack and the `rest` family are built
        # ABOVE `_render_prelude`/`_align` and not below them: `rest` is a tool
        # like any other, so registering it after the alignment left the boot
        # seal counted with eight tools and the registry rendering nine. The
        # subscription below then scheduled a realign, and every region sealed
        # inside that realign took its base from the EIGHT-tool measurement
        # `self.aligned` still held -- 164 tokens of `rest`'s own spec block
        # recorded into the region's size and never taken out again, which the
        # boot log of 2026-09-22 carries line by line (12,728 -> 12,800 with 8
        # on the count, 12,892 -> 14,400 with 9, and a region sealed 16,000 ->
        # 17,600 that was worth 1,436 -- the head at seven tools, that
        # September). Built here, the boot align counts nine,
        # `_on_tools_changed` never fires at boot, and the startup seal's base
        # is a nine-tool count of a nine-tool prefix. Nothing below this line
        # and above `_render_prelude` is used here: `GateStack` takes only
        # `config`, `store`, `gateway` and the clock, all of which exist above.
        #
        # Task 43 Part B.3: the `rest` tool, registered HERE and not in
        # `brain/tools/families.py`, because it is the one tool whose
        # capability is not the store or the gateway but the gate stack's own
        # `RestScalar` -- the object built two lines above and the same one
        # the watcher turns. `register_core_families` ran before this line
        # (the registry is built with the engine's config), so the family that
        # needs this object is registered where the object first exists,
        # exactly as `brain/integrations/` registers its own on its probe.
        # Guarded for the same reason the core families are: a tree without
        # this module must still start, with one tool fewer.
        try:
            from .tools.rest import build as build_rest_tools
        except ImportError as exc:  # pragma: no cover - a tree without Part B
            log.warning("tools: no rest family (%s)", exc)
        else:
            self.tools.register_family("rest", build_rest_tools(self.gates.rest))
            self.tool_families = list(self.tool_families) + ["rest"]
            log.info("tools: the rest family is registered (self-doze over the gate "
                     "stack's own scalar)")
        #: BRIEF 882: `mute_microphone`, over the same gate stack, so his
        #: asking in any wording takes 501's path (ack, then the mute when it
        #: drains). Registered beside `rest`, before the startup alignment.
        from .tools.mute import FAMILY as MUTE_FAMILY
        from .tools.mute import build as build_mute_tools

        self.tools.register_family(MUTE_FAMILY, build_mute_tools(lambda: self.gates))
        self.tool_families = list(self.tool_families) + [MUTE_FAMILY]
        #: BRIEF 886: `go_quiet`, over the same gate stack, so his "be quiet"
        #: in any wording takes the dismissal's own path (close, withdraw).
        from .tools.quiet import FAMILY as QUIET_FAMILY
        from .tools.quiet import build as build_quiet_tools

        self.tools.register_family(QUIET_FAMILY, build_quiet_tools(lambda: self.gates))
        self.tool_families = list(self.tool_families) + [QUIET_FAMILY]
        #: BRIEF 904 (a): `not_for_me`, over the same gate stack, so the
        #: reply's own reading that a line was not said to it closes the
        #: conversation `doubt` and marks his turn overheard, saying nothing.
        from .tools.not_for_me import FAMILY as NOT_FOR_ME_FAMILY
        from .tools.not_for_me import build as build_not_for_me_tools

        self.tools.register_family(NOT_FOR_ME_FAMILY,
                                   build_not_for_me_tools(lambda: self.gates))
        self.tool_families = list(self.tool_families) + [NOT_FOR_ME_FAMILY]
        #: TASK 218 STEP 1b: **THE `briefing` FAMILY IS APPLIED AT BOOT, AND
        #: THE POSITION IS THE POINT.** Before this line nothing applied it at
        #: a boot at all: the family is keyed on the SUMMARY ROW and not on the
        #: probe (`integrations/briefing.py:1255`'s docstring, the 2026-10-14
        #: ruling), so `IntegrationRunner`'s probe transition -- the thing that
        #: registers every other integration's family -- deliberately leaves
        #: the briefing's `families` dict empty and could never have covered a
        #: restart. `apply_family`'s only two callers were the two jobs'
        #: `finally` blocks, so `briefing_read` arrived at the first
        #: `briefing_fetch` AFTER a restart and not at the restart. Measured on
        #: this box at 16:39:07Z: `/health.tools` dropped from 14 tools in 8
        #: families to 13 in 7 with no `briefing` family, while `summary_state`
        #: read `fresh=True` at age 1611.6 s against a 21600 s window. A fresh
        #: briefing the robot could not be asked for.
        #:
        #: **ABOVE `_align()`, WHICH IS WHAT MAKES IT CALLABLE AND NOT MERELY
        #: REGISTERED.** `:4308-4311` states the rule in `_on_tools_changed`
        #: itself -- "the startup alignment renders the specs itself, so a
        #: family registered before it is already counted" -- and `:2284-2289`
        #: below says why the core families sit on this side of the seal.
        #: Registered AFTER the seal, `briefing_read` would be in
        #: `self.tools` and NOT in `aligned_tool_specs`: the model is served
        #: the seal, so the tool would be visible on `/health.tools` and
        #: uncallable. Getting into the prompt would then depend on
        #: `_on_tools_changed`, which is gated by `BRAIN_TOOL_REALIGN`
        #: (`:1491`, default True -- so `BRAIN_TOOL_REALIGN=0` would lose the
        #: tool entirely), floored by `BRAIN_TOOL_REALIGN_MIN_S`
        #: (`:155`, 300 s) and costs a realign and a warm turn. Inside the
        #: seal there is no realign, no throttle, no warm turn and no knob.
        #: This is the `rest` family's own position -- `:2208`, immediately
        #: above this block -- for the same reason.
        #:
        #: `self.store` (`:2015`) and `self.tools` (`:2084`) are both built
        #: above this line in this same method, and `start()` runs to
        #: completion before uvicorn enters `_lifespan`, so the family is also
        #: registered before any job of the boot catch-up can fire.
        #:
        #: `clock=None` is what the two job call sites really pass:
        #: `_build_integrations` does not pass `clock` to `build_integrations`
        #: and `IntegrationSupervisor` does not keep one, so their
        #: `clock=clock` is `None` on this box too and `summary_state` reads
        #: `datetime.now(UTC)`.
        #:
        #: WRAPPED, AND THE HANDLER IS NAMED. `apply_family` guards its own
        #: registry mutation but NOT `summary_state`'s
        #: `from mind.briefing import FRESH_S`; an unimportable `mind` on the
        #: startup path would be a brain that does not start, which is strictly
        #: worse than a brain with no briefing tool. The row is why this is not
        #: a bare `suppress`: a boot that failed to apply the family looks
        #: exactly like a boot with no fresh summary.
        try:
            from .integrations.briefing import apply_family as apply_briefing_family

            if apply_briefing_family(self.tools, self.store, clock=None):
                #: NOT appended to `self.tool_families`, which the `rest`
                #: family above does: that list is published as
                #: `/health.core_families` (`:5973`) and is never updated on a
                #: WITHDRAWAL, so one fresh boot would make `/health` claim
                #: `briefing` as a core family for the life of the process --
                #: and this family leaves again the moment the summary goes
                #: stale. `self.tools` is the live surface; that list is not.
                log.info("tools: the briefing family is registered at boot, "
                         "inside the startup seal")
        except Exception as exc:  # noqa: BLE001 - no tool is worth a failed start
            log.error("briefing: the family could not be applied at boot "
                      "(%s: %s); the tool arrives at the next fetch",
                      type(exc).__name__, exc)
            self._record_swallow(SWALLOWED_SITE_BRIEFING_FAMILY_BOOT, exc)
        # BRIEF 407: THE INTEGRATIONS ARE BUILT AND PROBED HERE, ABOVE THE
        # SEAL. Built below it, their probes landed 2 s into the scheduler's
        # loop and every boot on gx10-1 sealed three times (2026-11-08 05:32,
        # 06:35, 07:37: 11 tools, then 15 at home_assistant, then 23 at roon),
        # each a full re-prefill of the warm. One bounded probe per
        # family-owning integration now runs first, and a probe that misses
        # the bound still arrives through `_on_tools_changed`.
        self.integrations = self._build_integrations()
        await self._probe_integrations_at_boot()
        # Task 11 Part D.2: the prelude joins the stable prefix *before* it is
        # aligned, so the padding lands after it and the whole thing caches.
        self._render_prelude()
        # BRIEF 488 (3): the seal's POSTs run on a worker thread, not on the
        # loop the watch and the probes share (2062 ms held at 2026-11-15
        # 06:47:24Z). A family that lands in that gap is handed back below.
        missed = await self._align_at_boot()
        self._note_boot_seal()
        self._arm_mind_reseal()
        # AFTER the alignment, never before: the four core families above are
        # inside the seal `_align` just computed, and subscribing first would
        # have each of them schedule a realign of a prefix they are already
        # counted in. From here on a family that arrives or leaves -- which
        # means an integration probe (`REWRITE-PLAN.md:494-496`) -- moves the
        # prefix, and `_on_tools_changed` is what follows it.
        with contextlib.suppress(Exception):
            self.tools.subscribe(self._on_tools_changed)
        # BRIEF 488 (3): the families that registered while the seal counted
        # on its thread, replayed now the realign watcher is armed. While the
        # seal held the loop none could land there; now one can, and it is
        # counted against `aligned_tool_specs` like any late family.
        for family in missed:
            self._on_tools_changed(family)
        #: BRIEF 490 (3): the first render's reads off the loop.
        await asyncio.to_thread(self._start_views)
        #: BRIEF 669: his page's one backfill, off the loop; a no-op after.
        await asyncio.to_thread(self._backfill_his_page)

        self.hub = Hub()
        pacing: PacingConfig = cfg.pacing or PacingConfig()

        gate_cfg = self.gates.config
        log.info(
            "gates: rest=%s floor=%s addressing=%s (wake names: %s), silence hold %s",
            gate_cfg.rest_mode,
            gate_cfg.floor_mode,
            gate_cfg.addressing_mode,
            ", ".join(gate_cfg.wake_names),
            "on" if cfg.silence else "off",
        )
        # Task 12 Part D: the three integrations. BRIEF 407 moved their build
        # (and one bounded probe each) ABOVE `_align()`; the families they own
        # are still registered by a successful probe and withdrawn by the first
        # failure, which is `REWRITE-PLAN.md:494-496`.
        # Task 13 Part A: the console's event bus, and the tap that feeds it.
        # The tap wraps `Hub.broadcast` rather than replacing it -- the robot
        # is served first and the bus second -- and it has to be applied HERE,
        # because the engine binds the callable it is given at construction.
        # With the console off the bus still exists and still rings: it costs a
        # `deque` append per frame, and a console mounted later (or a test)
        # then has the last 1,000 events to replay.
        self.events = ConsoleEventBus()
        # Task 38 Part B.3: `[LOOK:<ref>]` -> one `look_at` frame. Wrapped
        # OUTSIDE the console tap, so the frame it emits is seen by the
        # console's event bus as well as by the robot, and applied here for
        # the same reason the console tap is: the engine binds the callable it
        # is given at construction. It strips nothing -- the tag stays in the
        # delta text for the deployed app's own parser (`brain/body/look.py`).
        #
        # `persons=` IS PASSED EXPLICITLY, and that is today's fix: this line
        # took no `persons=` at all, so the tap fell to `look.LOOK_AT_PERSONS`
        # and Ryan's ruling of 2026-10-01 could not have reached the robot
        # however the env was written. The default in code stays False; the
        # config is what moves it (`Config.look_at_persons`).
        self.look_at = body_look.look_at_tap(
            self.store, console_frame_tap(self.events, self.hub.broadcast),
            persons=cfg.look_at_persons,
            #: BRIEF 378: late-bound, the relay is built further down.
            face_live=self._face_live,
        )
        log.info("look_at: tap installed; persons %s (%s)",
                 "ON" if cfg.look_at_persons else "off",
                 body_look.LOOK_AT_PERSONS_ENV)
        # TASK 39 PART F.2: the two sounds that are not speech, given their
        # caller. `v2.build_sfx` has existed since Part A.3 with NO caller in
        # `brain/src/brain`, and the body's `sfx.played` has read 0 for the
        # whole life of the shell -- the robot has never made a non-speech
        # sound. This tap watches the same broadcast for the two events the
        # brain owns (`user_message_ack` with a real run, and `tool_call`) and
        # puts an `sfx` frame on it (`brain/body/sfx.py` has the cadence and
        # the RRRobot lines it is carried from).
        #
        # OUTSIDE the look tap, so its own frames reach the console's event bus
        # too, and so a `look_at` never passes through the sfx watch: the order
        # here is the order the frames are decided in, and each wrapper sees
        # only what the one inside it emitted.
        #
        # TASK 73, 2026-09-23: and one `body.sfx` ledger row per frame it
        # sends. The tap had no sink at all, so every cue this brain has ever
        # ordered left nothing behind but a counter a restart wipes. Same sink
        # and same shape as `emotion_ledger` below, written after the frame is
        # on the broadcast and unable to fail the send (`_write_row`).
        def sfx_ledger(row: dict[str, Any]) -> Any:
            #: BRIEF 798b (3): on the store's writer, in its order: the tap is
            #: in his reply's broadcast chain and this append held his turn 14
            #: times. Nothing reads its id.
            from .store.read_ahead import write_off_the_loop

            return write_off_the_loop(
                self.store.append,
                "ledger", {"source": TELEMETRY_SOURCE, "json": dict(row)},
                writer=TELEMETRY_WRITER,
            )

        self.sfx = body_sfx.sfx_tap(self.look_at, ledger=sfx_ledger)
        # TASK 40 PART F: `[EMOTION:x]` -> one `emotion` frame per tag. The
        # third watcher of the same broadcast and the last one out, so its
        # frames reach the console's event bus like the other two, and so the
        # order of the wrappers is still the order the frames are decided in.
        #
        # It differs from `look_at` in exactly one way and it is deliberate:
        # MANY per reply, not one per run. `prompts/AGENTS.md` asked for the
        # tag "very often -- multiple per reply" until brief 718 (a reply may
        # still carry more than one), and the body's bump is additive with decay. The per-run
        # count goes on a `body.emotion` ledger row carrying `run_id`
        # (`brain/body/emotion.py:_write_row` says why it is not a column on
        # `runs`). The ledger sink is the telemetry one, so the expression and
        # the pose it moved come back in one query.
        def emotion_ledger(row: dict[str, Any]) -> Any:
            return self.store.append(
                "ledger", {"source": TELEMETRY_SOURCE, "json": dict(row)},
                writer=TELEMETRY_WRITER,
            )

        # TASK 44: the tag no longer fires on the text. `ANCHORS` is the hop
        # between this tap and the voice socket that owns the reply's sample
        # counter, and `offer` returning False is the tap's old immediate path
        # -- so a session with no voice socket (the inner voice, a console
        # turn) behaves exactly as it did. `docs/rules/body-audio.md` 22;
        # Ryan, 2026-09-18: "it's critical that the emotions play at the exact
        # point in the audio where the tags appear".
        self.emotion = body_emotion.emotion_tap(
            self.sfx,
            ledger=emotion_ledger,
            #: TASK 167: the reply's own emotion tag may not aim the head
            #: while a conversation is in progress. The reading goes through
            #: `scene.in_conversation`, which is the helper for callers with
            #: no scene row in hand -- this tap is built once at boot and
            #: holds none. `MomentTask.tick` spells the same expression
            #: inline (grep its `in_conversation = (` read in `moment.py`)
            #: because it already holds this tick's row and must not re-fetch
            #: it; the comment above that read is the argument. What is named
            #: ONCE is the SET, `rows.CONVERSATION_ACTIVE_STATES`, and
            #: neither site re-spells it. A callable, because the answer
            #: changes every few seconds.
            in_conversation=self._scene_in_conversation,
            anchor=VOICE_ANCHORS.offer,
            # 2026-09-18: the offer may now be HELD for a run whose driven
            # `tts` request has not arrived (that is what made reply 1 fire
            # early). This is the bound on the hold: at the run's terminal the
            # registry releases anything still held, undated.
            anchor_terminal=VOICE_ANCHORS.run_terminal,
        )
        #: BRIEF 799b (d): quick recall's turn matrix, warm by the warm
        #: memory's keeper (`_build_warm_memory`); recall's vector leg reads
        #: vec0 until its first load is done.
        from .context.warm_memory import TurnMatrix

        self.turn_matrix = TurnMatrix() if cfg.recall else None
        self.engine = RunEngine(
            store=self.store,
            gateway=self.gateway,
            assembler=self.assembler,
            broadcast=self.emotion,
            max_tokens=cfg.max_tokens,
            # Task 40: reasoning on, bounded. The warm and the aligner read
            # the same two fields; see `Config.thinking`.
            thinking=cfg.thinking,
            thinking_budget=cfg.thinking_budget,
            # TASK 94 A.1. `None` builds an all-None `TurnSampling`, which
            # sends nothing -- today's body.
            sampling=cfg.turn_sampling,
            clock=clock,
            gate=self.gates,
            silence=(
                (lambda: SilenceHold(gate_cfg.head_hold_max_chars)) if cfg.silence else None
            ),
            #: TASK 219 STEP 2: THE REMARK'S HOLD, AND THE ONE PLACE THE TWO
            #: HALVES MEET. The engine holds a remark run's speech to the
            #: terminal and asks THIS predicate whether the classified reply may
            #: be spoken; the predicate is `brain.social.l4.speakable`, which is
            #: `parse_words` plus the 400-character bound pinned beside the
            #: frame text that asks for "a sentence or two". `turn/` cannot
            #: import `social/` (the cycle `turn/states.py`'s `SOCIAL_TRIGGER`
            #: note names), so the wiring is here, where both are already in
            #: scope -- the same arrangement the gates and the recall hooks have.
            #:
            #: Behind `cfg.silence` beside `silence` itself: with the head-hold
            #: off there is no hold to extend, and a remark then streams as it
            #: did before 219, which is the honest meaning of that knob.
            remark_silence=(
                #: BRIEF 690 (5): and a rung-4 line's checks (`l4.check_run`,
                #: keyed by the run the engine sets on the hold).
                #: BRIEF 715 (i): and the recount's search, off the loop.
                (lambda: RemarkHold(speak=_l4_speakable, check=_l4_check_run,
                                    precheck=_l4_precheck_run))
                if cfg.silence else None
            ),
            # Task 11 Part C: the recall block on the interactive turn, and the
            # `embeddings` row after each `turns` row (store contract rule 6).
            # Both are `None` when `BRAIN_RECALL=0`, which is the slice-1 path.
            #: TASK 211: recall's stamps are rendered in the ROBOT'S zone, and
            #: the zone is taken from THE ASSEMBLER'S OWN `tz` rather than
            #: from a second source, so the recall lines and the `## Now`
            #: line cannot disagree — which is the whole defect. Before
            #: 2026-10-16 recall rendered the stored UTC stamp and `## Now`
            #: rendered `ZoneInfo(tz)`, seven hours apart in the same prompt,
            #: and the inner life spent a pass reasoning about the gap
            #: (Ryan, 23:0xZ). A tzinfo and never a name: 110 B.5 passed a
            #: name into a `tzinfo | None` and cost every turn for six
            #: minutes after the unmute.
            recall=(
                #: BRIEF 533: and under the history's robot name, so a
                #: recalled reply and its history line are the same speaker.
                functools.partial(recall_for_turn, tz=ZoneInfo(self.assembler.tz),
                                  robot_label=cfg.history_robot_label,
                                  turn_matrix=self.turn_matrix)
                if cfg.recall else None
            ),
            recall_deadline_s=cfg.recall_deadline_s,
            embed=embed_turn if cfg.recall else None,
            # Task 10 Part D. `PROGRESS` is the process-wide registry the
            # voice session attaches its unspoken-buffer hook to; a session
            # with nothing attached reads as None and the paced mode degrades
            # to continuous for that turn (`turn/pacing.py`).
            pacing=pacing,
            speech_progress=PROGRESS.get,
            tools=self.tools,
            max_tool_iterations=cfg.tool_max_iterations,
            echo_similarity=cfg.echo_similarity,
            echo_hold_ms=cfg.echo_hold_ms,
            # Task 32 Part C.1. Reads the same `faces.json` the enrolment tool
            # reads, under the same 1.5 s window, through the same reader --
            # one document, one freshness rule, one parser. `None` when the
            # tools config is not importable, which is the same tree that has
            # no `enrol_face` either.
            face_binder=self._build_face_binder(cfg),
        )
        #: BRIEF 600 (planning's ruling 2(ii)): a run waits for its session's
        #: history fold only at the context's hard edge (`await_history`).
        self.engine.history_gate = self.await_history
        #: BRIEF 942 (b1): the merge's supersede mark drops the line he
        #: talked past from quick recall's warm turn matrix.
        if self.turn_matrix is not None:
            self.engine.on_superseded = self.turn_matrix.drop
        #: BRIEF 842 (1): a turn of his answered without speech while Tier A
        #: is down gets a glance. Late-bound: the gaze relay is built later.
        self.engine.quiet_ack = self._offline_glance
        self.pacing = pacing
        log_decode_pacing(pacing)
        log_send_ahead(cfg.voice)
        # Task 40: the same rule as the line above -- a knob that only a
        # restart can move is named at start-up, so `off` and `on` both leave
        # a line and an absent line is not evidence of either.
        log.info(
            "turn: thinking %s, thinking_token_budget %d (~%.2f s of reasoning "
            "at the 20.83 tok/s measured 2026-09-17)",
            "on" if cfg.thinking else "off",
            cfg.thinking_budget,
            max(0, cfg.thinking_budget - 1) / 20.83 if cfg.thinking else 0.0,
        )
        # TASK 94 A.1, the same rule again: a knob only a restart can move is
        # named at start-up, and the unset line is printed too, because an
        # absent line is not evidence of either state.
        log.info("%s", (cfg.turn_sampling or TurnSampling()).describe())
        # Task 14 Part C: the mind. Built here -- it needs the store, the
        # gateway and the engine -- and started nowhere: `_lifespan` attaches
        # its ten jobs to the scheduler, and nothing it does happens off the
        # scheduler's own loop.
        self.mind = self._build_mind()
        if self.mind is not None:
            self.mind._hold.admission = self.voice_admission.busy
        #: BRIEF 628: how each exchange landed reaches the mood -- one Tier B
        #: appraisal at the reply's last token (decision 220: live, no knob).
        self.exchange_appraisal = self._build_exchange_appraisal()
        #: BRIEF 638: a curiosity he answers is resolved -- one Tier B
        #: judgement at the same last token (decision 220: live, no knob).
        self.curiosity_answers = self._build_curiosity_answers()
        #: BRIEF 645: a lookup starts early and folds into the reply -- the
        #: early judgement on Tier B at his turn's commit, its web and memory
        #: lookups, and their holding place (decision 220: live, no knob).
        self.late_context = self._build_late_context()
        #: BRIEF 646: after a reply it may add one thing -- one Tier B check at
        #: the same last token, ahead of the appraisal, offering to the agenda
        #: (decision 220: live, no knob).
        self.afterthought = self._build_afterthought()
        #: BRIEF 727 (b): a reply does not ask again what he has answered --
        #: its opening question checked against the session's resolved ones.
        self.asked_again = self._build_asked_again()
        self.hub.on_robot_overflow = self.engine.on_robot_overflow
        closed = self.engine.reconcile_boot()
        log.info("boot reconcile: %d non-terminal run(s) closed as error", len(closed))
        self._record_start()

        # Task 38 Part B.1 and B.2. Both are built HERE, after the store is
        # open and before the app: the identity's first resolution reads (and
        # on a first run writes) `state.brain_id`, and the telemetry sink
        # holds the `moving` edge detector for the life of the process, across
        # every reconnect the body makes.
        self.identity = BrainIdentity(self.store, configured=cfg.brain_id)
        self.body_telemetry = BodyTelemetry(self.store)
        # 260 AMENDMENT: the window's base is re-stamped off this object's
        # `speaker_report`, which is the brain's first knowledge that the
        # ROOM went quiet. Bound here and not in the lifespan, so a test can
        # drive the bind (`_bind_speech_edges`'s reason, one hook over).
        self._bind_speaker_base(self.body_telemetry)
        # Task 39 Part E. The double tap is the SAME mute the console's button
        # sets (Ryan, 2026-09-15 05:57Z), so the switch is built here, beside
        # the store it writes, and both askers hold this one object. The
        # recogniser is process-wide for the reason the telemetry sink is: a
        # per-connection detector would lose its cooldown on every reconnect,
        # and the body reconnects with a 250 ms to 5 s backoff (contract 2.4).
        # `for_hub`, NOT `broadcast=self.hub.broadcast`: `Hub.broadcast` takes
        # `(session_id, frame)` and `ConsoleAPI.broadcast` takes
        # `(frame, session_id)`, and this line held the second shape with the
        # first callable until Part E's pre-flight ran the real dispatcher.
        # `body/mute.py:MuteSwitch` has what that would have cost.
        self.mute = MuteSwitch.for_hub(
            self.store, self.hub, session_id=cfg.session_id,
            writer=TELEMETRY_WRITER,
        )
        # The `body.gesture` row's sink: the same table, source and writer
        # `BodyTelemetry` uses for the raw `touch` edge, so the gesture row and
        # the edges it was recognised from come back in one query.
        def gesture_ledger(row: dict[str, Any]) -> Any:
            return self.store.append(
                "ledger", {"source": TELEMETRY_SOURCE, "json": dict(row)},
                writer=TELEMETRY_WRITER,
            )

        self.gesture = GestureRecogniser(self.mute, ledger=gesture_ledger)
        # Task 38 Part E.4: perception's `gaze` document onto this hub. BUILT
        # here and STARTED on the lifespan -- it is a poll task and belongs on
        # the running loop, beside the scheduler, not on the startup path.
        # It pushes through `hub.broadcast_robot`, which is drop-and-count and
        # cannot abort a run; see `brain/body/gaze_relay.py` for the whole
        # argument, including why a document that is absent (today's state,
        # since perception ships with `PERCEPTION_GAZE_PATH` unset) is a
        # counter on `/health` rather than a silence.
        if cfg.gaze_relay:
            # Social autonomy A1: the policy the relay consults. `Follow(None)`
            # unless `BRAIN_GAZE_POLICY=1`; every change writes one
            # `social.gaze_policy` row (kinds and keys, never a bearing).
            # `rest=`: Ryan's second rule on the idle head (2026-10-02,
            # "if the robot is falling asleep it should essentially stop
            # moving ... once the eyes are blank it should stop completely").
            # The policy scales its idle motion by `1 - depth` and goes silent
            # at `resting`; see `body/gaze_policy.py`'s "idle head and the rest
            # scalar" block.
            #
            # A LAMBDA OVER `self.gates.rest`, which is THE scalar -- the same
            # object `GateStack._decide` ticks and wakes and `RestWatcher`
            # broadcasts (built at `:1864`, 280 lines above this). Not a copy,
            # and NOT the `body.rest` ledger row: that row is the RECORD of
            # this object and a reader of it would be a second copy that can
            # disagree with the process. Late-bound on purpose, so the binding
            # does not depend on the gate stack still being constructed above
            # this line. Read-only: the driver never ticks or wakes the scalar.
            # TASK 168 ITEM 2: one `body.gaze_drop` row per CHANGE of the
            # relay's drop state. `camera_heal_ledger`'s shape and its reason:
            # the relay must not learn the store. The counter pair this makes
            # durable (`passed` against `policy_dropped`) reached `/health` and
            # NO ROW, so the 27.449 s freeze of 2026-10-13T23:40Z could only be
            # reconstructed by inference seventy minutes later.
            from .body.gaze_relay import GAZE_BOOT_QUIET_S
            from .body.gaze_relay import LEDGER_SOURCE as GAZE_DROP_SOURCE
            from .body.gaze_relay import WRITER as GAZE_DROP_WRITER

            def gaze_drop_ledger(row: dict[str, Any]) -> Any:
                return self.store.append(
                    "ledger", {"source": GAZE_DROP_SOURCE, "json": dict(row)},
                    writer=GAZE_DROP_WRITER,
                )

            self.gaze_relay = GazeRelay(
                self.hub, session_id=cfg.session_id, path=cfg.gaze_path,
                ledger=gaze_drop_ledger,
                #: TASK 242: the aside counters' window, derived from the
                #: aside band in `social/rows.py` and handed down, because
                #: `body/` must not import `social/` and a default inside the
                #: relay would be a second copy of Ryan's own constant.
                aside_window_s=_social_rows.ASIDE_WINDOW_S,
                #: TASK 356: the addressing gate's open/closed bit, stamped on
                #: every gaze frame for the body's overheard eye shade.
                #: Late-bound, so it reads the live `self.gates` each push.
                conversation=self._conversation_open,
                #: TASK 363: and the same bit ALONE while no gaze frame
                #: carries it, so the resting colour does not hang on gaze
                #: freshness.
                flag_heartbeat_s=cfg.gaze_flag_heartbeat_s,
                #: BRIEF 390: nothing reported until the first fresh document
                #: or `GAZE_BOOT_QUIET_S`, so the outgoing perception's last
                #: document is not called stale at every boot.
                boot_quiet_s=GAZE_BOOT_QUIET_S,
                policy=GazePolicyDriver(
                    boot_policy(cfg.gaze_policy),
                    on_change=self._gaze_policy_row,
                    #: TASK 226: the look-aside's three seams. All READERS,
                    #: called per draw rather than values handed over here --
                    #: `self.social_moment` does not exist yet at this line.
                    aside_band=self._aside_band,
                    aside_dwell=self._aside_dwell,
                    on_aside=self._gaze_aside_row,
                    aside_defer=self._aside_defer,
                    #: BRIEF 378: the conversation flag, so an aside in an
                    #: open conversation is small and rare.
                    conversation=self._conversation_open,
                    #: BRIEF 386: his face lost while the room holds him keeps
                    #: his last bearing; his re-keyed track is followed.
                    room_hold=self._gaze_room_hold,
                    bound=self._gaze_bound,
                    #: BRIEF 459: and `quiet`, third -- the glance, explore
                    #: and face-follow stop there; the sleep pose stays at
                    #: `resting`.
                    rest=lambda: (self.gates.rest.depth, self.gates.rest.resting,
                                  self.gates.rest.quiet)))
            # TASK 210 RULING 2: every `body_pose` row carries the gaze
            # command in force when the frame came back, which is what makes
            # arrival-to-first-look one join over append-only rows. Through
            # the SETTER, which re-checks the callable -- the telemetry is
            # built at :2431, before this relay exists, so this cannot be a
            # constructor argument and a bare attribute assignment would walk
            # past the guard. With the relay off nothing is pointed at it and
            # every pose row reads `who: None`, which is true: with no relay
            # nothing is commanding the head.
            self.body_telemetry.set_gaze_target(self.gaze_relay.gaze_target)
            #: BRIEF 469: and every pose back to the relay, whose Follow opens
            #: a new look only after the head settled on the last one.
            self.body_telemetry.on_pose = self.gaze_relay.note_pose
            #: BRIEF 668: THE CLOSE LOOK BEFORE A THING SEEN IS ASKED ABOUT,
            #: taken at the opening where the head would otherwise look
            #: around (the policy's idle goal), by 651's route: the camera
            #: tool's own executor with a target. `BRAIN_LOOK_FIRST`, on.
            from mind import sighting as _sighting

            if _sighting.enabled() and getattr(self, "close_look", None) is not None:
                from .body.look_first import LookFirst, camera_executor
                from .tools.config import ToolsConfig

                self.look_first = LookFirst(
                    self.store, busy=self._look_first_busy,
                    camera=camera_executor(ToolsConfig.resolve(cfg), self.gateway,
                                           self.close_look),
                    loop=asyncio.get_running_loop())
                self.gaze_relay.policy.on_look_around = self.look_first.opening
                log.info("look first: on (%s); a thing seen only by the scene line "
                         "is looked at before it is asked about", _sighting.ENV)
            #: BRIEF 640: the face map reads back the settled looks on a face
            #: (`body.pose` edge rows) of the last `FACE_MAP_SEED_S`, off the
            #: loop, so a restart keeps where faces have been found. The live
            #: learning is `note_pose`'s, just wired above.
            from .body.gaze_policy import FACE_MAP_SEED_S
            from .body.telemetry import settled_face_poses

            seed_at = time.time()
            face_rows = await asyncio.to_thread(
                settled_face_poses, self.store, seed_at - FACE_MAP_SEED_S)
            log.info("gaze relay: face map read back %d settled look(s) on a face",
                     self.gaze_relay.policy.seed_face_map(face_rows, seed_at))
            log.info("gaze relay: policy %s (BRAIN_GAZE_POLICY=%s)",
                     self.gaze_relay.policy.policy.kind,
                     "1" if cfg.gaze_policy else "0")
            if cfg.gaze_policy:
                # Social autonomy A2: the orient reflex, fed each DoA reading
                # by the telemetry sink. Only with the policy on: it SETS a
                # policy, and with the knob off the relay stays `Follow(None)`.
                from .body.orient import OrientReflex

                self.orient = OrientReflex(self.gaze_relay)
                self.body_telemetry.on_doa = self.orient.feed
        else:
            log.info("gaze relay: off (BRAIN_GAZE_RELAY); no gaze frame will "
                     "reach /robot from perception's document")
        # Task 43 Part A. The rest scalar's clock. BUILT here beside the hub
        # and the store it needs, STARTED on the lifespan with the gaze relay
        # and the scheduler, for the same reason: it is a timer task and
        # nothing it does belongs on the startup path.
        #
        # It holds `self.gates.rest` -- the SAME object `GateStack._decide`
        # ticks and wakes, not a second scalar -- so a turn's `wake` and this
        # loop's decay are the same `W`, and the hysteresis cannot be split
        # between two copies. It writes `state.rest` through the scalar's own
        # `save`, which stays the sole writer of that row, and it pushes
        # through `for_hub` for the reason `body/mute.py` gives at the same
        # seam: a hub that raises must not leave the state half-written.
        #
        # `gate.rest` mode is untouched by this and stays at its default; the
        # watcher turns the scalar, it does not enforce it.
        def rest_ledger(row: dict[str, Any]) -> Any:
            #: BRIEF 917 (1): on the store's writer (12-09 05:02:35Z, 200 ms
            #: in `append` under `rest_watch.tick`); nobody reads its id.
            from .store.read_ahead import write_off_the_loop

            return write_off_the_loop(
                self.store.append,
                "ledger", {"source": TELEMETRY_SOURCE, "json": dict(row)},
                writer=REST_WATCH_WRITER,
            )

        self.rest_watch = RestWatcher.for_hub(
            self.gates.rest, self.hub, session_id=cfg.session_id,
            store=self.store, ledger=rest_ledger,
        )
        if cfg.camera_heal:
            # TASK 140: the camera freeze self-heal. Built here beside the rest
            # watcher and for its reason -- the constructor touches no loop --
            # and started in `_lifespan`.
            #
            # THE ARM IS A SECOND KNOB and `arm=cfg.camera_heal_arm` is the
            # only place it is read. The whole argument for the split is on
            # `Config.camera_heal`.
            from .body.camera_heal import WRITER as CAMERA_HEAL_WRITER
            from .body.camera_heal import CameraHealWatcher

            def camera_heal_ledger(row: dict[str, Any]) -> Any:
                return self.store.append(
                    "ledger", {"source": TELEMETRY_SOURCE, "json": dict(row)},
                    writer=CAMERA_HEAL_WRITER,
                )

            self.camera_heal = CameraHealWatcher(
                arm=cfg.camera_heal_arm, ledger=camera_heal_ledger,
                session_id=cfg.session_id)
            log.info("camera heal: built (armed=%s)", cfg.camera_heal_arm)
        # BRIEF 894 (c): no env flag (planning's ruling, decision 220) --
        # the setting governs: a pass with `body.antennas_present` true or
        # a robot attached makes no call. Beside the camera heal and for
        # its reason -- the constructor touches no loop. Reads the setting
        # from the row the converge push reads, the attached count off the
        # hub.
        from .body.app_start import WRITER as BODY_APP_START_WRITER
        from .body.app_start import BodyAppStarter

        def body_app_start_ledger(row: dict[str, Any]) -> Any:
            return self.store.append(
                "ledger", {"source": TELEMETRY_SOURCE, "json": dict(row)},
                writer=BODY_APP_START_WRITER,
            )

        self.body_app_start = BodyAppStarter(
            setting=self._antennas_present_setting,
            attached=self._robot_clients_attached,
            ledger=body_app_start_ledger, session_id=cfg.session_id)
        log.info("body app start: built")
        if cfg.social_scene:
            # TASK 131 B1. Built here and attached in `_lifespan`, the pattern
            # A1 to A3 use: the constructor reads the store (it reloads the
            # scene the previous process left) and touches no loop, so nothing
            # here needs one, and the hook is registered where the loop that
            # drains it exists. Off by default in the dataclass, which is the
            # way back.
            from .social.scene import SceneFeed, SceneTask
            self.social_scene_feed = SceneFeed()
            #: BRIEF 490 (3): built on a worker thread -- the reload and the two
            #: ledger cursors (`_newest_id`) held the loop 395 ms at a live boot.
            self.social_scene = await asyncio.to_thread(
                lambda: SceneTask(self.store, self.social_scene_feed))
            log.info("social scene: built (reloaded=%s)", self.social_scene.loaded)
        if cfg.social_moment:
            # TASK 139: THE WIRING, which until now did not exist. `Moment`,
            # `Answerer`, the social `Gate` and `MomentTask` had no constructor
            # anywhere in `brain/src` -- gx10-2 found it reading for 139's site --
            # so C1's openness, C2's answering, D2's gate, D3's acts and E3's words
            # were unreachable on every box however the knobs were set. The knobs
            # were read into `Config` (`:1318-1319`) and consulted by nothing.
            #
            # Built HERE and attached in `_lifespan`, the scene's own pattern and for
            # its reason: the constructors read the store (the moment reloads the
            # openness, the focus and the cooldowns the previous process left) and
            # touch no loop, and the hook is registered where the loop that drains it
            # runs.
            #
            # THE ANSWERER IS BEHIND ITS OWN KNOB. `BRAIN_SOCIAL_ANSWER` without
            # `BRAIN_SOCIAL_MOMENT` is a knob with nothing behind it. CORRECTED
            # 2026-10-03: this line used to add "and `from_env` refuses that pair
            # already", in the past tense, and no such refusal has ever existed --
            # see the Config attribute's own comment. ANSWER alone is silently
            # inert, because this block is what would build it and the `if
            # cfg.social_moment:` above gates the block. The other way round is
            # meaningful -- a moment
            # that holds openness and focus and initiates, without answering -- so the
            # answerer is built only when its own knob is on, and `MomentTask` takes
            # `answerer=None` happily (its `tick` skips the answer path).
            from .social.bid import Answerer
            from .social.moment import Gate, Moment, MomentTask, gate_rng

            #: **TASK 171: THE SCALAR, NOT THE WATCHER.** This line passed
            #: `rest=self.rest_watch` from the day it was written, and
            #: `RestWatcher` has NO `depth` (AST walk of the class: it carries
            #: `last_depth`, `last_resting`, `last_w`, `_row_depth`), so
            #: `Moment.rest_factor()` -- `1 - getattr(self._rest, "depth",
            #: 0.0)` -- returned 1.0 at EVERY depth and every social decision
            #: on this box has been taken by a robot that believed it was
            #: awake. `submit.py:140`'s resting door reads `factor >= 1.0`, so
            #: it was permanently OPEN: 0 of 1,951 `social.submit` rows carry
            #: `resting` in `shut`, 0 of 403 `social.openness` rows ever read
            #: `OPENNESS_RESTING`, and the robot spoke 2,890 ms at depth 1.0 at
            #: 08:17:57Z on 2026-10-14, 88.5 s after Ryan asked it to sleep,
            #: then again at 08:28:50Z (gx10-1's measurement, brief 171).
            #: `moment.py:695` states the intent this constructor did not have:
            #: "THE REST FACTOR COMES FROM THE IN-PROCESS SCALAR". `:2474`
            #: already hands the gaze relay the same scalar, and `self.gates`
            #: is built well above this line.
            from .store.read_ahead import ReadAhead

            #: BRIEF 490 (3): the four share one `ReadAhead` over the store,
            #: so `MomentTask.run` takes the tick's reads on a worker thread
            #: before the tick (`MomentTask._tick_read_ahead`); outside the
            #: tick it is the store. Each constructor's own reload is read on
            #: a worker thread too (`await asyncio.to_thread` below).
            social_store = ReadAhead(self.store)
            #: BRIEF 522: kept, so the deciders and `/health`'s last-bid reads
            #: pass the same front and its loop door (`_social_reads`).
            self.social_store = social_store
            self.social_moment = await asyncio.to_thread(
                lambda: Moment(social_store, relay=self.gaze_relay, rest=self.gates.rest))
            if cfg.social_answer:
                #: BRIEF 389: and the answerer the same instant, so the
                #: minute after boot holds its answers to a look too.
                self.social_answerer = Answerer(
                    social_store, self.social_moment, hub=self.hub,
                    relay=self.gaze_relay, session_id=cfg.session_id,
                    booted_at=self._started_mono)
            #: BRIEF 387: the boot instant, on the gate's own (monotonic)
            #: clock, so no want-less bid goes in the minute after boot.
            #: BRIEF 453: and an rng seeded from the clock at boot. With none,
            #: every welcome was the prior's mean (0.5) and epsilon never fired.
            self.social_gate = await asyncio.to_thread(
                lambda: Gate(social_store, self.social_moment,
                             booted_at=self._started_mono, rng=gate_rng()))
            self.social_moment_task = await asyncio.to_thread(
                lambda: MomentTask(
                    social_store, self.social_moment, answerer=self.social_answerer,
                    gate=self.social_gate,
                    #: TASK 212: `BRAIN_REST_CIRCADIAN`, late-bound like
                    #: `mood_push`'s rest reading above, and taken from the
                    #: GateConfig the rest scalar itself reads -- so the needs'
                    #: night curve and the rest scalar's can never disagree about
                    #: what the operator set. Consulted only on the mull's
                    #: cold-store fallback; the warm path reads the multiplier off
                    #: `state.mind.drives`.
                    circadian=lambda: self.gates.config.rest_circadian))
            log.info("social moment: built (answerer=%s, gate=yes)",
                     self.social_answerer is not None)
            #: BRIEF 756: the slim pass's act (751's `LateContext.reacted`)
            #: is performed by `social.react` through this one gate.
            self._wire_late_react(social_store)
            if self.social_answerer is not None:
                #: BRIEF 493 (3): his answer releases the addressing claim.
                self._answered_loop = asyncio.get_running_loop()
                self.store.register_view_hook(
                    "addressing-answered", self._addressing_answered, tables=("turns",))
        log.info(
            "body identity on hello: brain_id=%s instance_id=%s (%s)",
            self.identity.brain_id, self.identity.instance_id, self.identity.source,
        )
        #: BRIEF 629 (decision 220): the mood frame goes to the body at every
        #: connect AND on every change of the mood row, with no knob -- A3's
        #: on-change switch and 475's connect switch are gone and no env is
        #: read for either. Built here, attached to the store on the running loop in
        #: `_lifespan` (the hook posts to that loop).
        from .body import mood_push
        from .context import felt_mood

        converge, self.mood_push = mood_push.wire(
            self.store, self.hub, session_id=cfg.session_id,
            #: TASK 171: a late binding, because `self.gates` is built
            #: before this line but a lambda keeps the reading at PUSH
            #: time -- the depth at the instant of the push is the only
            #: one that answers "is it asleep now".
            asleep=lambda: self.gates.rest.asleep if self.gates else False)
        #: BRIEF 629 (1): the felt mood every reply's speech starts from, held
        #: in memory and kept current by a view hook on the mood row's writes
        #: (decision 216: the reply's path never reads the store for it).
        felt_mood.attach(self.store)
        self.app = build_app(
            engine=self.engine,
            hub=self.hub,
            converge=converge,
            token=cfg.token,
            debug_frames=cfg.debug_frames,
            default_session_id=cfg.session_id,
            #: BRIEF 526: awaited, so the loop is free during the store read.
            health=self.health_awaited,
            lifespan=self._lifespan,
            identity=self.identity,
            telemetry=self.body_telemetry,
            gesture=self.gesture,
            # Task 39 Part E: contract 3.8's frames into the voice gateway's
            # barge-in and echo gates. The registry is process-wide because the
            # frame arrives on `/robot` and the gate that reads it is on the
            # voice socket (body protocol v2, 1198-1200).
            playback=VOICE_PLAYBACK,
        )
        self._mount_voice()
        self._mount_console()
        return self.app

    def _antennas_present_setting(self) -> bool:
        """BRIEF 894 (c): `state.antennas_present`, the row the converge push
        reads (`ConvergeState.antennas_frame`); unreadable is the default."""
        from .body import v2 as body_v2

        row = self.store.get("state", "antennas_present")
        held = None if row is None else row.get("json")
        return held if isinstance(held, bool) else body_v2.DEFAULT_ANTENNAS_PRESENT

    def _robot_clients_attached(self) -> int:
        """BRIEF 894 (c): robot clients on the live session's hub."""
        if self.hub is None:
            return 0
        return len(self.hub.clients(self.config.session_id))

    def _mount_console(self) -> None:
        """Task 13 Part A: `/api/*` and `/console/` on the same app and port.

        Nothing is contacted here and nothing is started: `mount_console` adds
        routes, seeds the knob catalogue into the store for any name that has
        no row, registers the store view hook that publishes `turn`, `job` and
        `knob` events, and mounts the static bundle if `console/` exists. The
        unit probes in `GET /api/health` are made per request (cached 3 s), so
        a brain whose engines are all down still answers the console.

        With `CONSOLE_TOKEN` unset this logs one line and mounts nothing --
        see `brain.console.mount_console` for why an open console is not a
        mode this brain has.
        """
        cfg = self.config
        if not cfg.console:
            log.info("console: disabled (BRAIN_CONSOLE=0)")
            return
        from .console import mount_console
        from .mind_loop import deliver as _deliver

        try:
            self.console = mount_console(
                self.app,
                store=self.store,
                token=cfg.console_token,
                brain=self,
                bus=self.events,
                session_id=cfg.session_id,
                #: TASK 191: the inner life's session, so the console can ask
                #: for it by the word `inner_life` and never by its name. The
                #: mind's own config is the source -- `inner_life.py:1039`
                #: reads the same attribute to BUILD the turn, so the console
                #: and the writer cannot disagree -- and the fallback is the
                #: module constant rather than a literal typed here. `None`
                #: when there is no mind: the word then narrows to the
                #: conversation instead of widening to everything.
                proposer_session=getattr(
                    getattr(self.mind, "config", None), "proposer_session",
                    _deliver.PROPOSER_SESSION) if self.mind is not None else None,
                hub=self.hub,
                engine=self.engine,
                static_dir=pathlib.Path(cfg.console_dir).expanduser() if cfg.console_dir else None,
                serve_static=cfg.console_static,
                faces_path=cfg.perception_faces_path,
                frame_path=cfg.perception_frame_path,
            )
        except Exception:
            # A console that cannot be built must not stop the robot answering.
            log.exception("console: mounting failed; /robot and /health are unaffected")
            self.console = None

    def _build_face_binder(self, cfg: Config) -> Any:
        """`brain.turn.binder.FaceSpeakerBinder`, or `None`.

        Task 32 Part C.1. The path and the staleness come from `ToolsConfig`
        (`BRAIN_ENROLMENT_FACES_PATH`, falling back to `PERCEPTION_FACES_PATH`,
        and `BRAIN_ENROLMENT_STALE_S`), so the binder and `enrol_face` cannot
        be pointed at two different documents or two different windows by
        editing one env value. Guarded exactly as the tool families are: a tree
        without `brain.tools` starts, with no binder and no enrolment.
        """
        tools_cfg = getattr(cfg, "tools", None)
        if tools_cfg is None:
            log.info("speaker binder: off (no tools config)")
            return None
        try:
            from .tools.enrolment import faces_path
            from .turn.binder import FaceSpeakerBinder
        except ImportError as exc:  # pragma: no cover - the pre-Part-B tree
            log.warning("speaker binder: off (%s)", exc)
            return None
        path = faces_path(tools_cfg)
        log.info("speaker binder: %s, stale after %.2f s",
                 path, tools_cfg.enrolment_stale_s)
        return FaceSpeakerBinder(path, stale_s=tools_cfg.enrolment_stale_s)

    def _bind_social_speech(self, task: Any) -> None:
        """Give the social task what performing a rung 4 or 5 needs. TASK 139/143.

        **IT IS A METHOD SO THAT A TEST CAN DRIVE IT, and that is the whole of
        task 143 item 1's test story.** This was four keyword arguments inside
        `_lifespan`, which no test in this tree drives (`Brain.start()` opens the
        store and spends `/tokenize` POSTs on the live engine; the lifespan starts
        the scheduler and the warm on top of it -- see
        `tests/rules/test_social_scene_wiring.py` and
        `tests/rules/test_social_initiate.py`'s "ASSERTED ON THE SOURCE, and that
        is the WEAKER check" block). So the one argument that mattered,
        `tts_ok=None`, was asserted by nobody: every test supplied its own probe,
        and the robot refused 799 consecutive rung-4 remarks `tts_down` over 18
        hours with the voice box answering. The bind is now a seam with a test on
        it, and `test_social_tts_probe.py` fails if any of the four goes back to
        `None`.

        STILL CALLED FROM THE LIFESPAN AND NOT FROM `start()`: the hook hands its
        notifications to the running loop, and the engine exists by then.

        THE TWO CALLABLES ARE READ AT THE MOMENT OF USE, never captured:

          `tts_ok`  `_tts_answering`, one GET at `BRAIN_VOICE_TTS_URL` when the
                    remark would otherwise go. Task 143 item 1.
          `speech`  `BRAIN_SOCIAL_SPEECH`, because the robot's one irreversible
                    act is the last place to act on an hour-old value.

        AND SO IS THE SPEECH HOLD, FROM TASK 143 ITEM 1, which is a second defect
        this statement carried: it read
        `getattr(getattr(self, "scheduler", None), "speech_hold", None)`, and
        `self.scheduler` is `None` until `build_brain_scheduler` runs about forty
        lines BELOW this call (`__init__` sets it to None; the lifespan builds it
        after this block), so the captured hold was `None` on every box and
        `submit.pre_checks`'s `speaking` door -- `not (hold is not None and
        hold.held())` -- read OPEN for ever. The comment above it claimed the
        opposite ("bound HERE because ... the yield valve exist only once the
        scheduler is built"), which is the comment-asserts-a-property-the-line-
        does-not fault. Not an unguarded hazard, because the gate refuses a
        candidate on the scene's own `conversation.speaking` and `pre_checks`
        still asks `runs_in_flight` -- but a door the design wanted shut.
        `_speech_hold()` already resolves the scheduler's hold lazily, with the
        mind's and `_admission_hold` as its fallbacks, so the bind passes a thin
        proxy over it rather than a captured object.
        """
        task.bind_speech(
            engine=self.engine,
            hold=_LazySpeechHold(self),
            tts_ok=self._tts_answering,
            speech=lambda: bool(self.config.social_speech),
        )

    def _bind_social_mull(self, task: Any) -> None:
        """Give the social task the inner life, as a LATE-RESOLVED callable. 202.

        **IT IS A METHOD SO THAT A TEST CAN DRIVE IT**, which is task 143 item
        1's whole story and the reason `_bind_social_speech` is one: a bind
        buried in the lifespan is asserted by nobody, and an unbound muller
        reads exactly like `BRAIN_MIND_INNER_LIFE` being off -- the gate
        decides to think, `perform` records `no_muller`, and nothing anywhere
        says the wire is missing rather than the knob.

        **AND IT IS A CALLABLE, WHICH IS THE LOAD-BEARING PART.**
        `inner_life.register_jobs` sets `mind.inner_life` while the scheduler
        is built, and that happens BELOW the social block in `_lifespan`. This
        is the `_bind_social_speech` hold fault exactly (`self.scheduler` was
        `None` forty lines above its own use, so the captured hold was `None`
        on every box and a designed door read OPEN for ever) -- so nothing is
        captured: `perform` calls this at the act and gets whatever the mind
        has registered by then, including `None` on a box with the knob off.
        """
        task.bind_mull(lambda: getattr(self.mind, "inner_life", None))
        #: BRIEF 665: and the warm a bid waits for. Bound beside the mull,
        #: resolved at the act for the same reason: `periodic_warm` is built
        #: later in `_lifespan`.
        bind_restore = getattr(task, "bind_restore", None)
        restore = getattr(self, "restore_prefix", None)
        if callable(bind_restore) and callable(restore):
            bind_restore(restore)

    async def restore_prefix(self) -> dict[str, Any] | None:
        """BRIEF 665: warm his prefix now, for a bid; returns when it is done.

        `PeriodicWarm.restore` with the `bid` trigger, or `None` when the loop
        is off -- and then the bid waits for nothing, as it did before.
        """
        from .context.warm_loop import TRIGGER_BID

        loop = getattr(self, "periodic_warm", None)
        if loop is None:
            return None
        return await loop.restore(TRIGGER_BID)

    def _bind_social_addressing(self, task: Any) -> None:
        """228 step 1b: give the social task the two addressing producers.

        **IT IS A METHOD SO THAT A TEST CAN DRIVE IT**, for the reason
        `_bind_social_speech` and `_bind_social_mull` are methods: a bind
        buried in `_lifespan` is asserted by nobody. That matters more here
        than anywhere, because the thing being fixed IS an unbound producer
        -- `step_tick` and `step_robot_spoke` shipped with brief 228, were
        covered by a green suite that called them directly, and had no
        production caller for nine days.

        The callables resolve `self.gates` AT THE CALL and do not capture
        it, so a task bound before the gate stack exists still works and a
        process with no gate stack is a no-op rather than an exception.
        """
        if task is None:
            return
        task.bind_addressing(tick=self._addressing_tick,
                             robot_spoke=self._addressing_robot_spoke)

    def _attach_look_back(self, loop: asyncio.AbstractEventLoop) -> bool:
        """BRIEF 652 (decision 254): looking away is not an empty room.

        The gate stack's look-back gets the head's yaw now (the body's
        telemetry, `BodyTelemetry.head_yaw_deg`), the look (`_look_back`, the
        gaze relay's addressing route), the loop the look runs on, and a view
        hook on `state` that observes the room off the loop once a second
        (`GateStack.room_written`). Switched on, no knob (decision 220).
        False when there is no gate stack. Never raises."""
        gates = self.gates
        if gates is None:
            return False
        try:
            gates.bind_look_back(
                head_yaw=lambda: (None if self.body_telemetry is None
                                  else self.body_telemetry.head_yaw_deg),
                look=self._look_back, loop=loop)
            self.store.register_view_hook("look-back", gates.room_written,
                                          tables=("state",))
            #: 652d: the start's one read -- who was last seen, when and where
            #: -- so a restart does not forget that he was just here.
            gates.seed_look_back()
            return True
        except Exception:  # noqa: BLE001 - a look never costs the start
            log.warning("look back: not attached", exc_info=True)
            return False

    def _look_back(self, who: str | None, yaw_deg: float) -> bool:
        """652 (2): the head back to `yaw_deg`, where `who` was last seen.

        Through the relay's addressing claim (`claim_head`: `Follow(who)` with
        an `Orient` at the bearing over it, decision 182's route to where a
        person was last seen; the conversation hold does not refuse a look at
        the person it is held for), for one orient's length
        (`orient.ORIENT_TTL_S`), then his face, if it comes, is followed. Not
        while a claim or a close look (651) already has the head; with no
        name, a plain `Orient`. Never raises; True when the head was sent."""
        relay = self.gaze_relay
        if relay is None:
            return False
        try:
            from .body.gaze_policy import Orient
            from .body.gaze_relay import CLAIM_ADDRESSING
            from .body.orient import ORIENT_TTL_S

            if relay.claimed() is not None or relay.looking() is not None:
                return False
            if who:
                return bool(relay.claim_head(who, reason=CLAIM_ADDRESSING,
                                             half_life_s=ORIENT_TTL_S,
                                             yaw_deg=float(yaw_deg)))
            return bool(relay.set_policy(Orient(yaw_deg=float(yaw_deg),
                                                ttl_s=ORIENT_TTL_S)))
        except Exception:  # noqa: BLE001 - a look never costs a turn
            log.warning("look back: the head was not sent", exc_info=True)
            return False

    def _addressing_tick(self, **kw: Any) -> str | None:
        """One social tick's room, to the addressing state machine's timeouts."""
        if self.gates is None:
            return None
        return self.gates.note_tick(**kw)

    def _addressing_robot_spoke(self, who: str | None, *, bid: bool = False,
                                none: str | None = None,
                                who_source: str | None = None) -> str | None:
        """The robot acted of its own. Delivered words open the window; a
        wordless `bid` (359) and an act that said nothing (`none`, 385) open
        none and are counted. `who_source` is how `who` was chosen (394)."""
        if self.gates is None:
            return None
        return self.gates.note_robot_spoke(who, bid=bid, none=none,
                                           who_source=who_source)

    def _bind_last_bid_take_up(self, loop: Any) -> Any:
        """TASK 355: the `turns` hook that takes the bid's want up. A method so a
        test can drive it, for `_bind_social_addressing`'s stated reason.

        The session is the live one (`cfg.session_id`): a bench session's
        turns never take a want up, and neither does the robot's own remark
        (`source = 'social'`, `last_bid.take_up_run`'s population rule).
        """
        from .social.last_bid import TakeUpWatch

        if self.store is None:
            return None
        watch = TakeUpWatch(self.store, session_id=self.config.session_id)
        watch.bind_loop(loop)
        try:
            watch.register()
        except Exception:  # noqa: BLE001 - a hook that will not register is not a failed start
            log.exception("social: the last bid's take-up hook could not be registered")
            return None
        self.last_bid_watch = watch
        return watch

    def _bind_speech_edges(self, writer: Any) -> None:
        """260 step 2 and 296 step 2: the speaking writer's two edges.

        **RENAMED FROM THE END-ONLY BIND BY 296, BECAUSE IT NOW BINDS
        BOTH.** The falling edge is the reply window's base (260); the
        rising edge is what tells the state machine the base has not
        happened yet, without which the window ran against the PREVIOUS
        reply's end and closed the conversation `unanswered` 11.189 s
        before the robot's own last audible frame (results 296).

        **IT IS A METHOD SO THAT A TEST CAN DRIVE IT**, for the reason
        `_bind_social_addressing` is one, and that reason is this change's
        own history: `step_tick` and `step_robot_spoke` shipped green and
        unreachable for nine days because the bind lived in `_lifespan`,
        where nothing asserts it.

        The callable resolves `self.gates` AT THE CALL and does not capture
        it, so a process with no gate stack is a no-op rather than an
        exception -- the same contract `_addressing_tick` keeps.
        """
        if writer is None:
            return
        writer.bind_speech_started(self._addressing_speech_started)
        writer.bind_speech_ended(self._addressing_speech_ended)
        #: BRIEF 511: and a reply the gateway could not speak at all.
        if hasattr(writer, "bind_reply_unspoken"):
            writer.bind_reply_unspoken(self._addressing_reply_unspoken)

    def _addressing_reply_unspoken(self, reason: str,
                                   run_id: str | None = None) -> Any:
        """BRIEF 511: the gateway could not speak this run's reply (TTS
        unreachable); a "mute yourself" on it is set now
        (`GateStack.note_reply_unspoken`)."""
        #: BRIEF 849: a reply it could not speak is a reply lost to a fault.
        try:
            faults = _felt_faults()
            faults.reply_lost(getattr(self, "store", None), run_id, faults.mood.LOST_FAULT,
                              cause=reason)
        except Exception:  # noqa: BLE001 - a record never costs the hook
            log.warning("the unspoken reply was not recorded lost", exc_info=True)
        if self.gates is None:
            return None
        return self.gates.note_reply_unspoken(run_id, reason)

    def _addressing_speech_started(self, reason: str,
                                   run_id: str | None = None) -> str | None:
        """The robot's audio started. The reply window is not running (296)."""
        if self.gates is None:
            return None
        return self.gates.note_speech_started(reason, run_id)

    def _addressing_answered(self, table: str, key: Any = None) -> bool:
        """BRIEF 493 (3): A TURN OF HIS LANDED, SO HE ANSWERED: the addressing
        claim on the head is released (`Answerer.note_answered`), on the loop.

        A `turns` view hook, so it runs in the writer's thread: nothing is read
        unless a claim is held (`GazeRelay.claim`), and then one newest-row
        read -- a `user` row from `voice` or `web` on the live session is his.
        Returns whether a release was scheduled. Never raises.
        """
        answerer = getattr(self, "social_answerer", None)
        relay = getattr(self, "gaze_relay", None)
        loop = getattr(self, "_answered_loop", None)
        if answerer is None or loop is None or getattr(relay, "claim", None) is None:
            return False
        try:
            rows = self.store.query("turns", order="id desc", limit=1)
            row = rows[0] if rows else None
            if (not row or row.get("role") != "user"
                    or row.get("source") not in ("voice", "web")
                    or str(row.get("session_id") or "") != self.config.session_id):
                return False
            loop.call_soon_threadsafe(answerer.note_answered)
            return True
        except Exception:  # noqa: BLE001 - a release never costs a turn
            log.warning("social: his answer did not release the claim", exc_info=True)
            return False

    def _addressing_speech_ended(self, reason: str,
                                 run_id: str | None = None) -> str | None:
        """The robot's audio stopped. Re-stamps the window's base (260).

        **AND SINCE BRIEF 326 IT ALSO OPENS THE RAISE'S OUTCOME WINDOW.** The
        two consumers are one edge and they are bound in one place for the
        reason `_bind_speech_edges` is a method at all: a second
        `bind_speech_ended` would silently replace the first, since
        `SpeakingWriter` keeps ONE callback in `self._ended`. So the answerer is
        told here, FIRST and inside its own guard -- a social layer that is not
        built (`BRAIN_SOCIAL_ANSWER` off) is a no-op, and a raise's lost window
        must never cost 260 its base.
        """
        answerer = getattr(self, "social_answerer", None)
        if answerer is not None:
            try:
                answerer.note_speech_end(run_id, reason=reason)
            except Exception:  # noqa: BLE001 - never costs 260 its base
                log.warning("social: the raise's outcome window did not open "
                            "at the speech's end", exc_info=True)
        if self.gates is None:
            return None
        return self.gates.note_speech_ended(reason, run_id)

    def _bind_speaker_base(self, telemetry: Any) -> None:
        """260 AMENDMENT: give the body's telemetry the window's re-stamp.

        `_bind_speech_edges` above takes the GATEWAY's drain and this is the
        ROOM's, 1.929 s later on results 267's measurement, which is the
        instant RYAN-DECISIONS 103 names. The two binds are separate methods
        for one reason: they hang off two different objects that arrive at
        two different points of the start-up, and a bind buried in the
        lifespan is asserted by nobody -- `step_tick` and `step_robot_spoke`
        shipped green and unreachable for nine days that way.

        **THE DIRECTION IS WHY THIS IS A CALLBACK.** `brain/body/` must not
        import `social/` (personality.md 3.2), so the telemetry is HANDED the
        question rather than asking it, exactly as `body.gaze_asides`' window
        is handed down. The callable resolves `self.gates` AT THE CALL, so a
        process with no gate stack answers None instead of raising.
        """
        if telemetry is None:
            return
        telemetry.set_window_base(self._addressing_speaker_base)
        #: BRIEF 502 (4): and the refused report, which moves no window.
        if hasattr(telemetry, "set_never_spoken"):
            telemetry.set_never_spoken(self._addressing_never_spoken)
        #: BRIEF 511: and the cancelled report -- the line cut mid-way, as a
        #: barge cuts it -- so a mute asked on that run waits for his words.
        if hasattr(telemetry, "set_speech_cut"):
            telemetry.set_speech_cut(self._addressing_speech_cut)

    def _addressing_speaker_base(self, run_id: str | None) -> str | None:
        """The Pi's speaker report landed: which base this run is on."""
        if self.gates is None:
            return None
        return self.gates.note_speaker_drained(run_id)

    def _addressing_speech_cut(self, run_id: str | None) -> Any:
        """BRIEF 511: the Pi cut this run's audio mid-line; a mute asked on it
        is held for his barging words (`GateStack.note_speaker_cut`)."""
        if self.gates is None:
            return None
        return self.gates.note_speaker_cut(run_id)

    def _addressing_never_spoken(self, run_id: str | None) -> Any:
        """BRIEF 502 (4): the Pi refused this run's audio; a mute asked on it
        is still set (`GateStack.note_speaker_refused`)."""
        if self.gates is None:
            return None
        return self.gates.note_speaker_refused(run_id)

    def _addressing_arrival(self, who: str | None) -> str | None:
        """Opener 2: perception saw somebody arrive and the robot is greeting.

        Called by the mind loop from the ARRIVAL WAKE, not from the turn the
        wake becomes: the greeting reaches the engine with `via=None` and a
        NULL `turns.source` (brief 163), so the turn cannot say who it is
        about and only the wake's `arrival:<name>` kind carries the person.
        """
        if self.gates is None:
            return None
        return self.gates.note_arrival(who)

    def _addressing_in_conversation(self) -> str | None:
        """BRIEF 357: is a conversation already going, so no arrival greeting?

        Asked by the mind loop for an arrival wake before its greeting is
        submitted. Resolves `self.gates` at the call, so a brain with no gate
        stack answers None and greets as before.
        """
        if self.gates is None:
            return None
        return self.gates.arrival_in_conversation()

    def _bind_social_deciders(self, task: Any) -> None:
        """TASK 158 D3 and D2: the decision engine's two consumers. A SEAM, tested.

        **ONE CLIENT FOR BOTH QUESTIONS, TWO CONSUMERS.** The client holds the
        connection and the budget and counts its own fallbacks; the consumers
        hold a knob, a floor and the counters for their own question, and giving
        them one client each would open two connections to one service and make
        the fallback counts unreadable as a total.

        **THE CLIENT IS None WHEN THE ADDRESS IS NOT CONFIGURED, AND THE
        CONSUMERS ARE STILL BUILT.** `DecisionClient.from_env` returns None and
        logs why (no `BRAIN_DECISION_URL`, no key), rather than raising, so a
        brain with these knobs off and no service configured boots unchanged.
        The consumers are built anyway because a knob ON with no client must be a
        ROW with `fallback_reason: not_configured` and not a silent pass-through
        -- "D3 is armed" and "D3 is answering" are different readings, and only
        the consumer can write the row that tells them apart.

        THE KNOBS ARE NOT READ HERE. Each consumer reads its own at the moment of
        use, through the same `get` the rest of the config uses, for
        `_speech_enabled`'s reason: this path's irreversible act is speaking to
        Ryan, and a knob read at boot is the last thing that should decide it.
        """
        from .decision.client import DecisionClient
        from .social.decide import ResponseDecider, WorthDecider

        get = self._decision_env
        client = DecisionClient.from_env(get)
        #: TASK 253: the gate's dismissal question is this client's THIRD
        #: consumer and holds no client of its own -- see `_ask_dismissal`.
        self._decision_client = client
        task.bind_deciders(
            #: BRIEF 522: over the social read-ahead, so a decider's read on
            #: the loop outside the tick meets 521's door.
            worth=WorthDecider(client=client, get=get, store=_social_reads(self),
                               moment=self.social_moment),
            response=ResponseDecider(client=client, get=get, store=_social_reads(self)),
        )
        log.info("social deciders: bound (client=%s, worth=%s, response=%s)",
                 client is not None,
                 task._decider.on() if task._decider else False,
                 task._response_decider.on() if task._response_decider else False)

    @staticmethod
    def _decision_env(name: str, default: str = "") -> str:
        """The env, read LIVE, for the decision knobs and the service's address.

        `os.environ` and not a captured `Config`: `Config` is built once at boot
        and the three `BRAIN_DECIDE_*` knobs plus their floors are meant to be
        raiseable without a deploy (brief 158 step 8's "read from the env at the
        call site"). The address and the key are read once, at `from_env`, which
        is the one place a change there does need a restart -- stated rather than
        implied, because a knob that is live and an address that is not is
        exactly the pair a reader gets wrong.
        """
        import os

        return os.environ.get(name, default)

    def _tts_answering(self) -> bool:
        """Is the voice box answering? TASK 143 ITEM 1, the social path's probe.

        ONE REQUEST, AND ONLY WHEN THE REMARK WOULD OTHERWISE GO.
        `social/submit.py`'s `pre_checks` calls this LAST and only when every
        cheaper door is open, deliberately ("one request on the voice box, and
        only when the remark would otherwise go"); nothing calls it per tick, and
        the words job's own pressure (`social/rows.py`'s `L4_W`, `L4_HL_S`; BRIEF
        484, was the 600 s refractory and its six an hour) spaces the remarks.

        THE DEFINITION IS NOT HERE. It is `gateway_voice.answering`, which is the
        one definition of "answering" that `tools/quiet_gate.py`'s clause 4 also
        uses, held equal by a test rather than by an import -- the gate's own
        docstring forbids importing `brain/` in either direction, with a measured
        reason. This method is the WIRING only: which URL, read live.

        The URL is `BRAIN_VOICE_TTS_URL` on the voice config, the address this
        brain's `Qwen3TtsEngine` is built with (`:2541`), so the probe cannot
        check one box while the robot speaks to another. No new knob.
        """
        from .gateway_voice.answering import tts_answering

        voice = getattr(self.config, "voice", None)
        return tts_answering(getattr(voice, "tts_url", None))

    def _on_speech(self, active: bool, reason: str, run_id: str | None = None) -> None:
        """Task 14 Part D: the robot started or stopped speaking.

        `run_id` is 2026-10-13's and is WHOSE speech this is: it becomes the
        hold's owner, so `ModelGateway._check_ambient_hold` can let that run's
        own continuation through rather than killing the reply the hold exists
        to protect (`scheduler/hold.py`'s module docstring has the fault). It
        is defaulted rather than required because this is the only in-tree
        implementor of the callback a *test* might double with two arguments;
        `driven.py` always passes three.

        `REWRITE-PLAN.md` 6.1: "the scheduler holds the appraiser, gist and
        enrichment from the first streamed token until the last audio chunk is
        out, then resumes them". The voice gateway's per-session observer
        (`gateway_voice/driven.py`) reports both instants; this is the one line
        between it and `Scheduler.speech_hold`.

        Looked up per call, never captured: `_mount_voice` runs at build time
        and `self.scheduler` is not made until the ASGI lifespan starts. The
        mind's own valve is the same object once `MindLoop.attach` has adopted
        it, and is the fallback for the window before that.
        """
        try:
            if self.scheduler is not None:
                if active:
                    self.scheduler.hold(reason, run_id=run_id)
                else:
                    self.scheduler.release(reason)
            elif self.mind is not None:
                self.mind.hold(active, reason, run_id=run_id)
        except Exception:  # noqa: BLE001 - a yield valve never breaks a reply
            log.exception("yield: could not %s the hold", "set" if active else "clear")
        # TASK 39 PART G: the acknowledgement chirp's `reply_was_audible`.
        # A SECOND READER on this one line, not a second derivation -- the
        # gateway's observer owns both instants and this method is already
        # the only wire between it and the rest of the brain. Its own `try`,
        # after the valve: the yield rule is the reply's and must not be at
        # the mercy of a beep (`sfx.py`'s standing rule, the other way round).
        try:
            if self.sfx is not None:
                self.sfx.note_speech(active, reason)
        except Exception:  # noqa: BLE001 - a beep never breaks a reply
            log.exception("sfx: could not note speech %s", active)

    def _mount_voice(self) -> None:
        """Task 09 Part C.5: `/v1/realtime` on the same app and the same port.

        Nothing is contacted here. `NemoSpeechWsEngine` dials
        `stt-nemo-speech.service` when a client connects -- the brain opens no
        CUDA context of its own (task 09 Part B) -- and `Qwen3TtsEngine` opens
        its HTTP client on the first clause, so a brain with neither engine up
        still serves `/robot` and answers `/health`.
        """
        voice: VoiceConfig = self.config.voice or VoiceConfig()
        if not voice.enabled:
            log.info("voice: gateway disabled (BRAIN_VOICE_ENABLED=0)")
            return
        from .gateway_voice import NemoSpeechWsEngine, Qwen3TtsEngine, mount_voice

        # TASK 54 PART B.1. THE ONLY `start()` IN THE PROCESS, and it is here
        # because this is the line that knows it is a real gateway and not a
        # fixture: building the writer touches no file, so importing
        # `turn/engine.py` or constructing a `VoiceSession` in a test cannot
        # publish a state. It publishes the opening NOT-BUSY object, so a
        # fresh gateway with no turn yet reads not busy from a row that says
        # `writer_start` rather than from a missing file -- "the writer is up
        # and quiet" and "there is no writer" are two readings.
        #
        # With `BRAIN_SPEECH_ONSET=0` this REMOVES the file instead, which is
        # what restores today's behaviour exactly: perception then reads
        # `no_state`, which is not busy, on every clip.
        onset_writer().start()
        voice.debug_frames = voice.debug_frames or self.config.debug_frames
        self.stt = NemoSpeechWsEngine(
            url=voice.stt_url,
            language=voice.stt_language,
            punctuation=voice.stt_punctuation,
            connect_timeout=voice.stt_connect_timeout,
            # Task 22: empty until the key is in brain.env, so this changes
            # nothing until gx10-2's engines are restarted with theirs.
            api_key=voice.stt_key,
            # Task 34 D.2: ask for speaker tags on every STT session, at open
            # and at every rotation. The switch exists to turn it OFF, because
            # the engine rejects the field once audio has started and a
            # service without a diarizer loaded refuses it outright.
            diarization=voice.stt_diarization,
        )
        self.tts = Qwen3TtsEngine(
            url=voice.tts_url,
            voice=voice.tts_voice,
            model=voice.tts_model,
            sample_rate=voice.tts_sample_rate,
            api_key=voice.tts_key,
        )
        if voice.second_pass:
            # BRIEF 710b: the second listen's model id is read from its
            # server's `/v1/models`, not pinned; enabling contacts nothing
            # (the first read is the lifespan's, off the startup path).
            SECOND_PASS_SERVED.enable(voice.second_pass_key or None)
        mount_voice(
            self.app,
            config=voice,
            stt_engine=self.stt,
            tts_engine=self.tts,
            engine=self.engine,
            hub=self.hub,
            default_session_id=self.config.session_id,
            # Task 14 Part D: `REWRITE-PLAN.md` 6.1's yield rule. The gateway
            # reports the two instants; the scheduler owns the valve.
            on_speech=self._on_speech,
        )
        log.info(
            "voice: serving %s (drive_turns=%s, stt=%s, token=%s)",
            voice.path,
            voice.drive_turns,
            voice.stt_url,
            "set" if voice.token else "open",
        )

    @contextlib.asynccontextmanager
    async def _lifespan(self, app: Any):
        """Startup warms the prefix; teardown runs inside uvicorn's shutdown.

        uvicorn's `capture_signals` re-raises the signal it caught once
        `serve()` returns, so a `finally` after `serve()` is not reached on a
        SIGTERM -- which is exactly how `systemctl stop` ends this process.
        Hanging the teardown on the ASGI lifespan puts it inside "Waiting for
        application shutdown", where it is reached every time.

        The warm turn (task 10 Part A.3) is spawned here rather than awaited
        in `start()`, so the listener is already up while it runs: `/health`
        answers 200 with `status: warming` throughout, which is what makes the
        state observable to anything waiting on readiness instead of on a
        socket.

        The scheduler (task 11 Part E) starts here for the same reason: its
        boot catch-up may run the 04:00 boundary and a prefix re-warm, and
        neither belongs on the startup path (`docs/rules/brain-core.md` s10,
        "Catch-up off the startup path").
        """
        from .scheduler import build_brain_scheduler

        #: BRIEF 799c: the warm memory's boot load (its items, kept vectors
        #: and quick recall's turn matrix, each one read) on a worker thread,
        #: started first and awaited below beside the store's warm, so it is
        #: ready before the socket answers a first turn.
        warm_boot = asyncio.ensure_future(self.warm_memory_boot())
        #: BRIEF 793 (2): the store's read pool, opened and warmed on a worker
        #: thread before the socket answers (the first turn read cold).
        await self.warm_store_reads()
        await warm_boot
        self._engine_verify_task = asyncio.create_task(self._verify_engine_boot())
        voice_cfg = self.config.voice
        if SECOND_PASS_SERVED.enabled and voice_cfg is not None:
            # BRIEF 710b: the first `/v1/models` read, in its own daemon
            # thread, so the first turn already sends and records the id.
            SECOND_PASS_SERVED.model_for(voice_cfg.second_pass_url,
                                         voice_cfg.second_pass_model)
        self._boot_tracebacks_task = asyncio.create_task(
            self._read_boot_tracebacks(), name="engine-boot-tracebacks")
        #: BRIEF 799: the warm memory's keeper (every read on a worker
        #: thread, the items' embeds deferring to a reply); 799c: it finds
        #: the boot load above done.
        warm = getattr(self, "warm_memory", None)
        if warm is not None:
            with _holders.bound(self._hold("warm_memory")):
                self._warm_memory_task = asyncio.create_task(
                    warm.keep(self.gateway), name="warm-memory")
        if self.config.prefix_warm and self.boot_engine.down_at_boot:
            # BRIEF 862: the warm is owed with the seal; `ready`, because
            # readiness is the brain answering, as for a warm that failed.
            self.boot_engine.owe(OWED_WARM)
            self.warm = {"ran": False, "ok": False, "deferred": True,
                         "reason": "engine_down_at_boot", "ms": 0}
            self.ready = True
        elif self.config.prefix_warm:
            # `seal_first`: defect D-E3. The robot session's region is padded
            # to its block boundary BEFORE this request is built, so the start
            # pays one warm on the prefix its first real turn sends instead of
            # one on an unsealed region plus the reseal's re-warm behind it.
            self._warm_task = asyncio.create_task(
                self.warm_prefix(seal_first=True), name="prefix-warm")
        if self.boot_engine.down_at_boot:
            # BRIEF 862: the engine watch; the owed work runs once on `engine.up`.
            self._boot_engine_task = asyncio.create_task(
                self.boot_engine.wait_and_run(self._run_owed_boot_work),
                name="boot-engine")
        # Task 38 Part E.4. On the running loop, like the scheduler, and for
        # the same reason: nothing it does belongs on the startup path. Its
        # only await is an `asyncio.sleep`, so the teardown's cancel is a loop
        # turn -- see `_teardown`'s `gaze_relay` step and task 36 Part A.
        if self.gaze_relay is not None:
            self.gaze_relay.start()
        #: 652: the look-back's three wires and its once-a-second room hook.
        self._attach_look_back(asyncio.get_running_loop())
        if self.mood_push is not None:
            self.mood_push.attach(self.store, asyncio.get_running_loop())
        # Task 43 Part A, here for the reason above it: a 20 s timer whose only
        # await is a sleep, so the teardown's cancel is a loop turn.
        if self.rest_watch is not None:
            self.rest_watch.start()
        # TASK 140, here for the reason the rest watcher is: its only awaits are
        # a sleep and a `to_thread`, so the teardown's cancel is a loop turn.
        if self.camera_heal is not None:
            # ONE RESTART AT A TIME, ACROSS THE WHOLE PROCESS, AND THIS IS THE
            # SHARED OBJECT THAT MAKES IT TRUE. Two interleaved stop/start
            # sequences against the Pi's daemon are how its own field wedges at
            # "stopping" for good (task 124; CLAUDE.md on 2026-09-28, where the
            # only lever left was `sudo systemctl restart reachy-mini-daemon`).
            # `_robot_action`'s `app_restart` holds `api.app_restart_lock`
            # (`console/api.py:2309-2311`) and this loop can now heal by
            # itself, so the two askers take THE SAME lock rather than two
            # locks that exclude nothing.
            #
            # BOUND HERE AND NOT IN THE CONSTRUCTOR because `_mount_console`
            # runs AFTER the watcher is built (`start()`: the build is beside
            # the rest watcher, the mount is the last step), and because an
            # `asyncio.Lock` belongs to the loop that will await it -- this one.
            #
            # `BRAIN_CONSOLE=0` leaves it `None`, which is correct rather than
            # a gap: with no console route there is no second asker, and a
            # single loop task is its own exclusion. `/health` publishes
            # `restart_lock_shared` so which case is in force is readable.
            if self.console is not None:
                self.camera_heal.lock = self.console.app_restart_lock
            self.camera_heal.start()
        if self.body_app_start is not None:
            # BRIEF 894 (c): a sleep and a `to_thread`, like the camera heal.
            self.body_app_start.start()
        # TASK 131 B1, here for the reason the three above are, and for one of
        # its own: the hook hands its notifications to THIS loop with
        # `call_soon_threadsafe`, so the loop must be the one that drains them.
        # Registering in `start()` would arm a hook whose queue nothing reads.
        if self.social_scene is not None:
            from .social.scene import register as register_scene
            self.social_scene_feed.bind_loop(asyncio.get_running_loop())
            register_scene(self.store, self.social_scene_feed)
            self._social_scene_task = asyncio.create_task(
                self.social_scene.run(), name="social-scene")
            log.info("social scene: attached (%s)", self.social_scene.describe())
        # TASK 139, here for the reason the scene above is: `MomentTask`'s hook hands
        # its notifications to THIS loop, so the loop must be the one that drains
        # them, and registering in `start()` would arm a hook whose queue nothing
        # reads. The task is what makes every social decision reachable; before 139
        # nothing created it and the whole layer below the scene was dead code on
        # every box.
        if self.social_moment_task is not None:
            from .social.moment import register as register_moment
            self.social_moment_task.bind_loop(asyncio.get_running_loop())
            register_moment(self.store, self.social_moment_task)
            #: TASK 139: what performing a rung 4 or 5 needs. TASK 143 ITEM 1
            #: moved the call itself into `_bind_social_speech` so a test can
            #: DRIVE it; the reason it happens in the lifespan and not in
            #: `start()` is in that method's docstring.
            self._bind_social_speech(self.social_moment_task)
            #: TASK 158: beside the speech bind and for the same reasons -- both
            #: are seams with their own tests, and both are what makes an
            #: otherwise-built consumer reachable at all.
            self._bind_social_deciders(self.social_moment_task)
            #: 228 step 1b: the addressing timeouts and the remark's window.
            self._bind_social_addressing(self.social_moment_task)
            #: TASK 202: rung 6's performer, bound here for the two reasons
            #: above and one of its own -- the faculty does not exist yet. The
            #: mind's jobs are registered during the scheduler build, which is
            #: below this block, so a captured object would be `None` on every
            #: box; the callable is resolved by `perform` at the act.
            self._bind_social_mull(self.social_moment_task)
            #: TASK 355: the take-up of the bid's want, on the reply's terminal.
            self._bind_last_bid_take_up(asyncio.get_running_loop())
            self._social_moment_task_handle = asyncio.create_task(
                self.social_moment_task.run(), name="social-moment")
            log.info("social moment: attached (%s)",
                     self.social_moment_task.describe())
        # TASK 46 ITEM 3, here for the reason the two above are: nothing it
        # does belongs on the startup path, and its guards refuse to fire
        # until the startup warm has landed (`PeriodicWarm.hold`, `ready`).
        if self.config.prefix_warm and self.config.prefix_warm_period_s > 0:
            self.periodic_warm = PeriodicWarm(
                self, period_s=self.config.prefix_warm_period_s)
            self.periodic_warm.start()
        # BRIEF 404: the On-my-mind re-seal's poll, here for the periodic
        # warm's reason: nothing it does belongs on the startup path.
        if self.mind_reseal is not None:
            self.mind_reseal.start()
        # 252: AND THE BOOT PROBES, unconditionally -- not behind
        # `prefix_warm`, because the fault it repairs is an alignment that
        # never happened and an engine verification that reads `unavailable`
        # for the life of the process, neither of which is a warm concern.
        # A tick with nothing outstanding is a few attribute reads.
        self.boot_probes = BootProbes(self)
        self.boot_probes.start()
        # BRIEF 426: the periodic key check, one `docker inspect` a minute off
        # the event loop; a voice turn never waits on it.
        self.engine_reverify.start()
        self.scheduler = build_brain_scheduler(self)
        self.scheduler.speech_hold.admission = self.voice_admission.busy
        #: BRIEF 600: the reply hold is published beside the speech onset, so
        #: perception's scene gist (its own process, out of reach of
        #: `abort_deferrable`) aborts a call in flight when a reply becomes
        #: certain and is due again after its last audio.
        self.scheduler.speech_hold.publish = onset_writer().note_reply_hold
        #: BRIEF 612: and the garbage collector's full collections wait while
        #: a reply is coming, run when it falls (`scheduler.collector`). Only
        #: `serve` makes one; a brain built anywhere else leaves it None.
        self.scheduler.speech_hold.collector = getattr(self, "collector", None)
        #: BRIEF 616: and the loop watch's floor is one audio block while a
        #: reply is coming, each hold over it a row (`_wire_reply_watch`).
        self._wire_reply_watch()
        #: BRIEF 602: and his onset stops a Tier B fold under way (it shares
        #: gx10-2's GPU with his STT, which is on the reply's path).
        onset_writer().on_onset = self._on_speech_onset
        #: BRIEF 638 (5): the answer rule, run once over the curiosities that
        #: stand (its cursor resumes it; done, it never runs again). After the
        #: scheduler, so its calls wait on the hold the scheduler owns.
        judge = getattr(self, "curiosity_answers", None)
        if judge is not None:
            judge.start_sweep()
        #: BRIEF 654: once, the records minted from a line a pass's output was
        #: cut off inside are retracted, and his denials stored as answers are
        #: re-closed with their told facts withdrawn (`cut_lines.sweep`; done,
        #: it never runs again). The cut is the engine's own bound.
        if self.store is not None and getattr(self, "engine", None) is not None:
            from .mind_loop import cut_lines

            with _holders.bound(self._hold("cut_lines_task")):
                self.cut_lines_task = cut_lines.start(self.store,
                                                      bound=int(self.engine.max_tokens))
        # Task 14 Part D.10: `REWRITE-PLAN.md` 6.1's yield rule in its final
        # form. The scheduler holds the jobs it fires; the gateway holds every
        # ambient call to Tier A, whoever issues it -- which is what makes the
        # history summariser (a store view hook, not a job) yield, and what
        # will make the scene gist and enrichment yield the day they exist,
        # with no registry to remember. The floor classifier is on tier B and
        # is exempt by that structure rather than by an exception.
        if self.gateway is not None:
            self.gateway.ambient_hold = self.scheduler.speech_hold
        # BRIEF 864: route 1's rows deferred to their meaning are judged during
        # the day, kicked by the write that deferred them (`page_reads.DayJob`).
        if self.gateway is not None and self.store is not None:
            from .context import page_reads

            self._page_rows_day = page_reads.DayJob(self.store, self.gateway)
            page_reads.install(self._page_rows_day)
            with _holders.bound(self._hold("_page_rows_day")):
                self._page_rows_task = asyncio.create_task(self._page_rows_day.run())
            # BRIEF 869: a page minted, or with no card and a new member, gets
            # its first card by day: the night leg's card call for that page,
            # deferrable, kicked by the write (`pages.on_card_due`); the card
            # owes the off-turn re-seal that refreshes `pages_on_turn`.
            self._page_card_day = page_reads.CardDayJob(
                self.store, self.gateway, on_card=page_reads.owe_reseal(self))
            page_reads.install_cards(self._page_card_day)
            with _holders.bound(self._hold("_page_card_day")):
                self._page_card_task = asyncio.create_task(self._page_card_day.run())
        # Task 12 Part D: one probe job per integration, plus `briefing_fetch`,
        # registered before the loop starts. `attach` arms them and probes
        # nothing; the first probe lands a couple of seconds into the loop.
        if self.integrations is not None:
            with contextlib.suppress(Exception):
                self.integrations.attach(self.scheduler)
        # Task 14 Part C: the mind's ten jobs, registered the same way and for
        # the same reason (`brain.mind_loop.loop.MindLoop.attach`).
        if self.mind is not None:
            #: **LOUD, NOT SUPPRESSED** (211 step 2c). `contextlib.suppress`
            #: here meant a mind whose ten jobs failed to register started a
            #: brain that looked perfectly healthy: no line, no row, and the
            #: faculties simply never ran. That is the fail-open-below-ERROR
            #: family at the registration of everything the mind does, and the
            #: absence it produces is indistinguishable from a quiet night.
            try:
                self.mind.attach(self.scheduler)
            except Exception as exc:  # noqa: BLE001 - a broken mind is not a dead brain
                log.error("mind: attach failed (%s: %s); the mind's jobs are "
                          "NOT registered", type(exc).__name__, exc)
                self._record_swallow(SWALLOWED_SITE_MIND_ATTACH, exc)
        # Task 18 Part A: the nightly window's job, and its mid-window resume.
        # After the mind's attach because the faculties read the mind's state
        # rows, and before `start()` because `add_job` arms a job the loop has
        # not yet computed a first fire for.
        self.nightly = self._build_nightly()
        if self.nightly is not None:
            #: ITS TWIN, TWO LINES BELOW, AND FIXED IN THE SAME BREATH. Brief
            #: 211 step 2c names the mind's attach above; this one is the same
            #: shape with the same failure mode, and repairing one while its
            #: twin sat silent is how the next reader concludes the pattern
            #: was considered and kept.
            try:
                self.nightly.attach(self.scheduler)
            except Exception as exc:  # noqa: BLE001 - a broken nightly is not a dead brain
                log.error("nightly: attach failed (%s: %s); the window job is "
                          "NOT registered", type(exc).__name__, exc)
                self._record_swallow(SWALLOWED_SITE_NIGHTLY_ATTACH, exc)
        await self.scheduler.start()
        # BRIEF 612: start-up is done; what it built is frozen out of every
        # later full collection (`CollectorHold.freeze`). On the loop, once,
        # before the brain is ready -- boot work, as the store open is.
        collector = getattr(self, "collector", None)
        if collector is not None:
            collector.freeze()
        yield
        # Task 36 Part A.2: the teardown runs under ONE deadline, and it
        # always returns. `_lifespan` is inside uvicorn's "Waiting for
        # application shutdown", and `LifespanOn.shutdown` waits on its event
        # with no timeout of its own, so a teardown that does not return is a
        # process that does not exit. That is what 2026-09-13T21:34:19Z was.
        await self.shutdown()

    def _turn_tool_count(self) -> int:
        """`len(warm_tool_specs())`, the count a turn sends. Never raises."""
        try:
            return len(self.warm_tool_specs() or ())
        except Exception:  # noqa: BLE001 - a health field is not worth a 500
            return 0

    def warm_tool_specs(self) -> list[dict[str, Any]] | None:
        """The `tools` field the warm sends: the registry's, or `None`.

        Task 12 Part E finding 2. `RunEngine._tool_specs` is
        `self.tools.specs()` behind the same guard, and `ToolRegistry.specs`
        takes no arguments and sorts by name, so the two render the same list
        in the same order from the same registry object -- which is what makes
        the warmed prompt the turn's prompt and not a near neighbour of it.
        `tests/test_prefix_warm.py` asserts that identity against the engine's
        own renderer rather than trusting this comment.

        `None` (never `[]`) for an empty or broken registry, exactly as the
        engine does: `ToolRegistry.specs` renders `None` when there is nothing
        to offer and `gateway._body` then omits the field, so a brain whose
        families have not landed yet warms the no-tools prompt -- which is the
        prompt its turns send.
        """
        if self.tools is None:
            return None
        try:
            return self.tools.specs()
        except Exception:  # noqa: BLE001 - a broken registry is not a failed start
            log.exception("tools: the registry could not render its specs; "
                          "the prefix warm carries no tools")
            return None

    async def warm_prefix(self, session_id: str | None = None, *,
                          seal_first: bool = False,
                          repeat: bool = False,
                          resumed: bool = False,
                          ledger_extra: Any = None,
                          audio_ok: bool = False) -> dict[str, Any]:
        """Warm the aligned prefix, then `/health` is ready.

        **BRIEF 665: `audio_ok`** is the periodic loop's (`PeriodicWarm`): the
        robot's audio does not defer this warm, and the request is on his
        turn's path for the speech hold (`HOLD_EXEMPT_TAG`). The read: a bid's
        audio deferred the warm of his prefix and his onset then dropped it,
        and he paid a cold prefill. The voice model is on gx10-2, so the audio
        shares nothing with Tier A; a reply's own decode is a run on his
        session, which the loop's `hold()` already refuses to warm beside.
        His voice still aborts it (`voice_admission.run_warm`).

        Startup and reseals repeat to observed cache stability, at most three
        requests. Ordinary/periodic warms keep one pass and their shape retry.

        Task 10 Part A.3, from task 09 finding 11: the first turn after a
        brain restart paid 6.6 s for a cold prefix, and it was a spoken one.
        This turn is the same shape as a real one -- the assembler's own
        `messages` and the registry's own `tools`, so the prompt Tier A caches
        is the prompt the next turn sends -- with a tiny `max_tokens`,
        priority 0 and thinking off. It goes straight to the gateway: no run,
        no session, no `turns` row, no frame to the robot. The gateway's
        ledger row (tagged `consumer=warm`) is the only trace, and that is the
        record.

        **The `tools` field is not decoration.** Task 12 Part E finding 2: the
        warm was issued without one, and this model's chat template
        (`unsloth/Qwen3.8-27B-NVFP4`) opens the system message with the tool
        definitions and puts the merged system content *after* them. The two
        prompts therefore diverge at token index 3 and the tools-bearing turn
        reused nothing: `prompt 15946, cached 0, TTFT 7366 ms` on the first
        turn after a restart against `cached 14112, TTFT 1032 ms` on the
        second. Measured again in `bench/12/partE/`.

        The four fields that change the prompt Tier A templates are
        `messages`, `tools`, `thinking` (`chat_template_kwargs.enable_thinking`)
        and `continue_final_message`; `priority`, `deadline_s`, `max_tokens`
        and `tags` do not. This request matches a turn's on all four: it sends
        `config.thinking`, which is the same field `RunEngine` is built with
        (task 40, 2026-09-17 -- until that night both were the `TurnRequest`
        default `False`, and the sentence here said so), and neither sets
        `continue_final_message`.

        A tier that is down must not leave the brain unready forever: the
        failure is logged, `ready` is set anyway, and the next real turn pays
        what task 09 measured.

        **`session_id` is defect D-E1's fix** (E.13.5, E.14). The warm carries
        a session's history region, so it must carry the region of the session
        the caller is warming FOR: `reseal_history` passes the session it has
        just sealed. Before E.14 this method built with `self.config.session_id`
        unconditionally, so all five reseals of the closing pass -- three of
        them on probe sessions -- warmed a prompt carrying the ROBOT's
        transcript, and the block the reseal had just added stayed cold.
        `None` still means the robot's own session, which is every other
        caller (startup, the 04:00 rebuild, a tools realign).

        **`seal_first` is defect D-E3's fix.** The startup warm builds the
        robot session's region for the first time in this process, and a
        region that has never been sealed `needs_reseal` by definition
        (`SessionHistory.needs_reseal`, `sealed_blocks <= 0`): the warm was
        therefore issued on an UNSEALED region, `build` signalled the reseed
        from inside it, and the reseal that followed re-warmed the same prefix
        a second time -- 6.9 s at `cached 14112` plus 6.7 s at
        `cached 23520`, 13.7 s of `warming` against 402 ms before Part E.
        With `seal_first` the order is seal, then warm, once: the region is
        padded to its block boundary before the request is built, so the warm
        prefills the prefix the next real turn sends and `build` has nothing
        to signal.

        **TASK 46, THE TAIL ITEM: THE WARM'S PROMPT ENDS AT THE SEALED
        BOUNDARY.** The stable prefix plus the sealed history region plus an
        empty user message -- no `now`, no `room`, no `self`, no recall, no
        `Say ok.`. Part P, read 2026-09-19 on gx10-1: the warm's tail was
        **291-318 tokens and 0 of them were ever reused by a turn**, because
        the cache unit is **800**, prefix and history are both padded to 800,
        and the whole tail is under half a block -- it starts on-grid and can
        never join a hittable block. The one `system_sha`-matched warm/turn
        pair cached exactly `14,400 + 3x800`, the system-message boundary,
        with not one tail token carried. `## Self` was byte-identical across
        three renders and still unreusable, because the room block above it
        changes length and moves its offset: prefix caching is positional.

        **The ~290 ms saved is incidental; the probe is the point.** With the
        tail gone a warm's `uncached` reads `SEALED_TAIL_TOKENS` (17 on this
        template, thinking off -- `context/assembly.sealed_tail_tokens`) while
        the prefix is resident and `17 + 800k` when a block has been evicted.
        A flat ~310 cannot tell "still resident" from "evicted and re-paid",
        and that distinction is the whole reason the loop exists.

        **`system_sha` and `tools` are untouched by this.** The tail was never
        in the system message: `assembly.build` renders `now`/`room`/`self`/
        `recall` into the USER message and only `system_context` (which a warm
        never carries) reaches the system one. `row_keys.system_sha` hashes
        the leading system message and the `tools` list and nothing else, so
        the turn's own cache hit against this warm is bit-for-bit what it was.

        **The floor is 17, not 0, and the code is written against 17.** A
        system-only message list is REFUSED by this template -- `400 "No user
        query found in messages."` from `/tokenize` and from the chat endpoint
        both. See the `EngineError` handler below for what happens if an
        engine refuses the empty-user shape as well: it latches, it retries
        with the full tail, and it says so on the ledger row.

        **TASK 46 ITEM 3: every warm carries the prefix-cache probe, not only
        the periodic one.** The eviction question is about all warms. The
        periodic loop passes its own `ledger_extra` provider (it holds the
        injected counter reader its tests drive); every other caller -- the
        startup warm, the fold's re-warm, a tools realign -- gets the one
        built here, from the same `warm_loop.cache_deltas` and the same five
        `row_keys` constants, and its row says `periodic: false`. The cost is
        two `/metrics` GETs on loopback: one off the event loop before the
        request, one inside the gateway's `finally` bounded by
        `ROW_TIME_TIMEOUT_S` and skipped entirely when the call failed or was
        aborted. A brain with no `tier_a_url` reads nothing and the fields are
        absent, which is the rule for every reading this probe cannot take.
        """
        from .context.align import NoUserTurnError, refuse_without_user_turn
        from .context.warm_loop import row_provider
        from .gateway import (
            AmbientAborted,
            AmbientHeld,
            EngineError,
            TurnRequest,
            UsageDelta,
        )
        from .gateway.gateway import HOLD_EXEMPT_TAG, HOLD_EXEMPT_TURN_PATH

        repeat = (repeat or seal_first) and self.config.prefix_warm_max_passes > 1
        session = session_id or self.config.session_id
        if not audio_ok and self._defer_warm(session, seal_first=seal_first,
                                             repeat=repeat):
            # Task 18's 2026-09-07 ruling: deferred, not skipped and not
            # aborted. `_defer_warm` has the pending record and the wake-up;
            # this is what the caller (`reseal_history`, and through it the
            # per-turn seal) sees, and it is not a failure.
            deferred: dict[str, Any] = {
                "ran": False, "ok": False, "session": session, "deferred": True,
                "reason": "the robot is speaking; the warm waits for the last "
                          "audio chunk", "ms": 0,
            }
            self.warm = deferred
            # A deferred warm must never leave `/health` saying `warming`, for
            # the same reason a failed one does not: readiness is about the
            # brain answering, and the next real turn pays what task 09
            # measured either way.
            self.ready = True
            return deferred
        t0 = time.monotonic()
        result: dict[str, Any] = {
            "ran": True, "ok": False, "session": session,
            "max_tokens": self.config.prefix_warm_max_tokens,
            "priority": WARM_PRIORITY,
            "passes": [], "pass_count": 0, "pass_state": "not_started",
        }
        #: What the ledger row carried, so `/health.prefix_warm` shows the
        #: reading the row shows and not a second one from another window.
        probed: dict[str, Any] = {}
        if ledger_extra is None:
            before = await asyncio.to_thread(self._prefix_cache_totals)
            ledger_extra = row_provider(self._prefix_cache_totals, before,
                                        periodic=False, seen=probed)
        #: TASK 46, the tail item: which SHAPE actually went on the wire, read
        #: by the wrapper below at ledger-row time. A mutable box and not a
        #: closed-over bool because the fallback rewrites it between the two
        #: calls, and the row must say what its own request was.
        shape: dict[str, Any] = {WARM_SEALED_TAIL: bool(self._warm_sealed_tail)}
        inner_extra = ledger_extra
        own_probe = repeat  # periodic warms remain one pass, using their supplied probe
        previous: tuple[str, int] | None = None
        fingerprint = ""
        #: BRIEF 488: the sealed boundary of the prompt `_issue` last built, to
        #: the last full block -- the prefix two identical passes REPEAT.
        #: `None` with no alignment (nothing is sealed, so nothing is owed).
        repeated: int | None = None
        limit = min(3, self.config.prefix_warm_max_passes) if repeat else 2
        # Single-pass rollback retains the pre-existing one shape-fallback retry.

        def covers(cached: int, prompt: Any) -> bool:
            """BRIEF 488: did this pass's hits reach the whole repeated prefix?

            The target is the sealed boundary floored to the engine's block,
            and never past the last full block the engine can hit
            (`(prompt - 1) // block`, vLLM keeps one token to compute). On
            2026-11-15 05:25:34Z `reachy-iv`'s pass 2 cached 24000 of 25617
            with the same fingerprint and the same count as pass 1, and was
            called "stable": the third block (24000..25600) was repeated and
            not cached, and no third pass was sent.
            """
            if repeated is None:
                return True
            block = int(getattr(self.assembler, "block", 0) or 0)
            target = repeated
            if block > 0 and isinstance(prompt, int) and prompt > 0:
                target = min(target, (prompt - 1) // block * block)
            return cached >= target

        def pass_state(cached: Any, error: Any = None, prompt: Any = None) -> str:
            if error is not None:
                return "interrupted"
            if cached is None:
                return "usage_unavailable"
            if previous is not None and previous[0] == fingerprint:
                if cached < previous[1]:
                    return "regressed"
                if covers(cached, prompt) and (cached == previous[1] or repeated is not None):
                    # BRIEF 488: a repeat whose hits reach the sealed boundary;
                    # with a seal to measure against, also one that grew past
                    # its partner to reach it (05:25:24Z's pass 3, 24000 of
                    # 24017, read `incomplete_at_cap`).
                    return "stable"
                # BRIEF 488: short of the repeated prefix, even at the same
                # count twice. Not stable: the next pass is sent, and at the
                # cap it is `incomplete_at_cap`, never "stable".
            if not repeat:
                return "single_pass"
            return "incomplete_at_cap" if result["pass_count"] >= limit else "growing"

        def _with_shape(row: Any) -> dict[str, Any]:
            base = inner_extra(row) if callable(inner_extra) else (inner_extra or {})
            out = dict(base or {})
            out.update(shape)
            out.update(warm_pass=result["pass_count"], warm_pass_limit=limit,
                       warm_pass_state=pass_state(row.cached_tokens, row.error,
                                                  getattr(row, "prompt_tokens", None)))
            return out

        def _shape_prefetch() -> None:
            #: BRIEF 895: the inner provider's blocking read, which the
            #: gateway awaits on a thread before it builds the row.
            fetch = getattr(inner_extra, "prefetch", None)
            if callable(fetch):
                fetch()

        _with_shape.prefetch = _shape_prefetch  # type: ignore[attr-defined]
        ledger_extra = _with_shape
        result[WARM_SEALED_TAIL] = bool(self._warm_sealed_tail)

        async def _issue(sealed: bool) -> None:
            """Build at the chosen shape and stream it. One request."""
            import hashlib
            import json
            nonlocal fingerprint, repeated
            if self.voice_admission.busy():
                raise AmbientHeld("speech onset before warm send", tier="a", priority=1,
                                  consumer="warm")
            # Missing terminal usage is unknown, never the last pass's value.
            for key in ("prompt_tokens", "cached_tokens", "completion_tokens"):
                result[key] = None
            result["pass_count"] += 1
            # Task 13 Part E: the warm turn carries the session's history too,
            # or it would warm a prefix one region short of the one every real
            # turn sends -- exactly the mistake task 12 Part E found with the
            # `tools` field (`cached 0`, TTFT 7,366 ms). This is also what
            # makes a reseal's re-warm pay for the block the reseal just
            # added, rather than leaving the next person's turn to.
            #: BRIEF 905: and its live reads too (`read_ambient`): they were
            #: read on the loop, and his next turn's reads waited behind them.
            #: BRIEF 908: on the warm's holder (`_warm_reads`).
            ahead = await self._warm_reads(session)
            if self.voice_admission.busy():
                raise AmbientHeld("speech onset during the warm's reads", tier="a",
                                  priority=1, consumer="warm")
            #: BRIEF 798 (4): the tail's hold read ahead, off the loop.
            with await self._tail_ahead(session):
                built = self.assembler.build(WARM_TEXT, session_id=session,
                                             sealed_only=sealed, **ahead)
            fingerprint = hashlib.sha256(json.dumps(
                [built.messages, specs, self.config.thinking], sort_keys=True,
                default=str).encode()).hexdigest()
            block = int(getattr(self.assembler, "block", 0) or 0)
            repeated = (int(built.prefix_tokens) // block * block
                        if block > 0 and getattr(self.assembler, "aligned", None) is not None
                        and isinstance(getattr(built, "prefix_tokens", None), int)
                        else None)
            shape[WARM_SEALED_TAIL] = sealed
            result[WARM_SEALED_TAIL] = sealed
            result["history_turns"] = built.history_turns
            result["history_blocks"] = built.history_blocks
            # TASK 46 INSTRUMENT B: the fingerprint of the system message THIS
            # request renders, on the warm's own row (`/health.prefix_warm`),
            # beside the `prompt_tokens`/`cached_tokens` the stream returns
            # below. The turn's calls carry the same key from the same recipe
            # (`gateway/ledger.py:LedgerRow.system_sha`), so "did the warm warm
            # the prefix the turn sends" is one comparison of two hashes
            # instead of six readings of `cached_tokens` on the turn after it.
            # It is `None` only when the assembler rendered no system message
            # at all, which on this path would itself be the finding.
            result[SYSTEM_SHA] = system_sha(built.messages, specs)
            # BRIEF 417: a warm with no user turn is refused HERE, with one
            # WARNING naming this caller, and never reaches the engine (whose
            # template would 400 it with a jinja2 traceback in its log).
            refuse_without_user_turn(built.messages, caller="warm_prefix", logger=log)
            req = TurnRequest(
                tier="a",
                priority=WARM_PRIORITY,
                deadline_s=WARM_DEADLINE_S,
                # Task 40: the turn's flag, not `False`. This request exists
                # to cache the prompt the next real turn sends, and
                # `enable_thinking` is one of the four fields that change
                # what the template renders -- see the docstring above, which
                # named `thinking=False` as matching the engine and no longer
                # does. `thinking_budget` is NOT sent: it is a sampling cap
                # and changes no token of the prompt, and this request is
                # eight tokens of nothing.
                thinking=self.config.thinking,
                messages=built.messages,
                tools=specs,
                max_tokens=self.config.prefix_warm_max_tokens,
                #: BRIEF 721: its decode is discarded; nothing sent.
                **_sampling_table.request_kwargs(_sampling_table.ON_CARD),
                tags=({"consumer": "warm", HOLD_EXEMPT_TAG: HOLD_EXEMPT_TURN_PATH}
                      if audio_ok else {"consumer": "warm"}),
                # TASK 46 ITEM 3. Resolved by the gateway at ledger-row time,
                # which is the only moment at which this call is over and its
                # row is not yet written. See `context/warm_loop.row_provider`.
                ledger_extra=ledger_extra,
            )
            async for delta in self.gateway.stream_turn(req):
                if isinstance(delta, UsageDelta):
                    result["prompt_tokens"] = delta.prompt_tokens
                    result["cached_tokens"] = delta.cached_tokens
                    result["completion_tokens"] = delta.completion_tokens

        async def _passes(sealed: bool) -> None:
            nonlocal previous, inner_extra
            while result["pass_count"] < limit:
                if self.voice_admission.busy():
                    raise AmbientHeld("speech onset or voice run", tier="a", priority=1,
                                      consumer="warm")
                if result["pass_count"] and own_probe:
                    before_pass = await asyncio.to_thread(self._prefix_cache_totals)
                    inner_extra = row_provider(self._prefix_cache_totals, before_pass,
                                               periodic=False, seen=probed)
                count_before = result["pass_count"]
                try:
                    await self.voice_admission.run_warm(lambda: _issue(sealed))
                except BaseException:
                    if result["pass_count"] > count_before:
                        result["passes"].append({"pass": result["pass_count"],
                            "cached_tokens": result.get("cached_tokens"),
                            "sealed_tail": sealed, "state": "interrupted"})
                    result["pass_state"] = "interrupted"
                    raise
                cached = result.get("cached_tokens")
                status = pass_state(cached, None, result.get("prompt_tokens"))
                result["passes"].append({"pass": result["pass_count"],
                    "cached_tokens": cached, "prompt_tokens": result.get("prompt_tokens"),
                    "sealed_tail": sealed, "state": status, "repeated_prefix": repeated})
                result["repeated_prefix"] = repeated
                result["pass_state"] = status
                if status in {"stable", "regressed", "usage_unavailable"} or not repeat:
                    break
                previous = (fingerprint, cached)

        try:
            if seal_first:
                result["sealed"] = await self._seal_before_warm(session)
            specs = self.warm_tool_specs()
            result["tools"] = len(specs) if specs else 0
            await _passes(bool(self._warm_sealed_tail))
            result["ok"] = True
            #: BRIEF 583: the tail pad this warm carried is cached; a turn may
            #: send it now (`ContextAssembler.confirm_tail_pad`).
            confirm = getattr(self.assembler, "confirm_tail_pad", None)
            if callable(confirm):
                confirm(session)
        except asyncio.CancelledError:
            raise
        except _holders.HolderStopped as exc:
            #: BRIEF 908: the stop has begun; its reads were refused, never
            #: attempted, and nothing was built or sent.
            result.update({"ran": False, "refused": True, "reason": str(exc)})
            log.info("context: the prefix warm for session %s was refused at the "
                     "stop (%s)", session, exc)
        except AmbientHeld as exc:
            # Task 18's 2026-09-07 ruling, the structural half: a reply started
            # between `_defer_warm` and the request leaving, and the gateway --
            # which is asked of every call and cannot be forgotten -- refused
            # it. Nothing was sent. Defer it again rather than count a failure.
            result.update({"ran": False, "deferred": True, "reason": str(exc)})
            self._defer_warm(session, seal_first=False, repeat=repeat)
            log.info("context: the prefix warm for session %s was held (%s); "
                     "it waits for the last audio chunk", session, exc)
        except AmbientAborted as exc:
            # A person spoke while the warm was decoding. The turn's own
            # prefill warms the same prefix, so there is nothing to retry and
            # nothing has failed.
            result.update({"ran": False, "aborted": True, "reason": str(exc)})
            if self.voice_admission.busy():
                self._defer_warm(session, seal_first=False, repeat=repeat)
            log.info("context: the prefix warm for session %s was %s (%s)",
                     session, AmbientAborted.REASON, exc)
        except NoUserTurnError as exc:
            # BRIEF 417: refused before it was sent, and the WARNING is
            # `refuse_without_user_turn`'s -- one line, not a second here.
            result["error"] = f"{type(exc).__name__}: {exc}"
        except EngineError as exc:
            # TASK 46, the tail item: THE ONE WAY THE SEALED SHAPE CAN FAIL,
            # and it is not allowed to fail quietly.
            #
            # This template answers `400 "No user query found in messages."`
            # to a system-only message list, so the sealed warm sends a system
            # message AND AN EMPTY USER MESSAGE -- the 17-token floor
            # (`assembly.SEALED_TAIL_TOKENS`), measured on this engine, not
            # zero. If some other engine, template or vLLM version refuses
            # that shape as well, the brain must keep warming rather than stop
            # warming, so it latches back to the full turn tail for the life
            # of the process and retries HERE, once.
            #
            # **THE FALLBACK IS LOUD AND IT IS ON THE LEDGER.** The same 400
            # already produced one silent wrong answer on this box tonight --
            # `context/tokenizer.py:_calibrate`, 2,096 tokens subtracted from
            # every count for a day -- because a fallback wrote nothing
            # durable. `WARM_SEALED_TAIL` goes `false` on the row and
            # `WARM_TAIL_FALLBACK` carries the engine's own refusal string.
            #
            # The retry's probe window spans BOTH calls (the `before` counters
            # were read once, above), so its `uncached` is the pair's and its
            # `uncached_clean` will be `false`. Stated rather than hidden: it
            # is a path that should never run twice in a process.
            refused = (getattr(exc, "status_code", None) == 400
                       and bool(result.get(WARM_SEALED_TAIL)))
            if not refused:
                result["error"] = f"{type(exc).__name__}: {exc}"
                log.warning("context: prefix warm failed (%s); serving anyway", exc)
            else:
                self._warm_sealed_tail = False
                shape[WARM_TAIL_FALLBACK] = str(exc)[:300]
                result[WARM_TAIL_FALLBACK] = shape[WARM_TAIL_FALLBACK]
                log.error(
                    "context: the engine REFUSED the sealed-boundary warm (%s). "
                    "Every warm from here carries the full turn tail, its ledger "
                    "row says %s=false with the refusal on it, and `uncached` "
                    "stops being an eviction signal until this is fixed.",
                    exc, WARM_SEALED_TAIL)
                try:
                    previous = None  # fallback is a different prompt, never a convergence pair
                    if result["pass_count"] < limit:
                        await _passes(False)
                        result["ok"] = True
                    else:
                        result["pass_state"] = "incomplete_at_cap"
                        result["ok"] = False
                except asyncio.CancelledError:
                    raise
                except (AmbientHeld, AmbientAborted) as retry_exc:
                    result.update(deferred=True, reason=str(retry_exc))
                    self._defer_warm(session, seal_first=False, repeat=repeat)
                except Exception as retry_exc:  # noqa: BLE001 - see above
                    result["error"] = f"{type(retry_exc).__name__}: {retry_exc}"
                    log.warning("context: the fallback prefix warm failed too "
                                "(%s); serving anyway", retry_exc)
        except Exception as exc:  # noqa: BLE001 - a tier that is down must not block readiness
            result["error"] = f"{type(exc).__name__}: {exc}"
            # The countable trace, and a SEPARATE site from the pre-seal's
            # above: on 2026-09-25 both fired on the same `TypeError`, because
            # `refresh_history` sits on the pre-seal AND on this method's own
            # build path. A census that collapsed them would read one failure
            # where two handlers swallowed.
            #
            # THIS HANDLER ALSO SET READINESS. The `finally` immediately below
            # sets `self.ready = True` whatever was swallowed here, so a row at
            # this site says the brain reported itself ready and went on
            # serving turns in that state -- a fact about what the robot DID,
            # which the WARNING line never said and a reader had to know the
            # code to infer. Nothing about that behaviour changes here.
            self._record_swallow(SWALLOWED_SITE_WARM_OUTER, exc,
                                 session_id=session)
            log.warning("context: prefix warm failed (%s); serving anyway", exc)
        finally:
            result["ms"] = int((time.monotonic() - t0) * 1000)
            result.update(probed)
            self.warm = result
            self.ready = True
            # TASK 46 ITEM 3: the interval the periodic loop measures from.
            # In the `finally`, so an aborted or failed warm counts too: the
            # request went out either way, and the point of the gap is to keep
            # this loop off an engine another warm has just used.
            self._warm_last_at = time.monotonic()
        if result["ok"]:
            log.info(
                "context: prefix warm %d ms for session %s (prompt %s, cached %s, "
                "%s completion token(s), %s tool spec(s) on the request, "
                "history %s turn(s) / %s block(s), sealed tail %s; pass %s %s, "
                "repeated prefix %s)",
                result["ms"],
                session,
                result.get("prompt_tokens"),
                result.get("cached_tokens"),
                result.get("completion_tokens"),
                result.get("tools"),
                result.get("history_turns"),
                result.get("history_blocks"),
                result.get(WARM_SEALED_TAIL),
                result.get("pass_count"), result.get("pass_state"),
                result.get("repeated_prefix"),
            )
        return result

    def _prefix_cache_totals(self, timeout: float | None = None
                             ) -> tuple[float, float] | None:
        """`(queries_total, hits_total)` from Tier A's `/metrics`. Never raises.

        TASK 46 ITEM 3, the warm's probe. Blocking by design -- its two
        callers are `asyncio.to_thread` before the request and the ledger-row
        provider inside the gateway's `finally` -- and `None` rather than a
        zero whenever the engine did not answer, because a zero is a reading
        and an absence is not (`context/align.prefix_cache_totals`).
        """
        from .context.align import prefix_cache_totals
        from .context.warm_loop import ROW_TIME_TIMEOUT_S

        url = getattr(self.config, "tier_a_url", None)
        if not url:
            return None
        try:
            return prefix_cache_totals(
                url, timeout=ROW_TIME_TIMEOUT_S if timeout is None else timeout)
        except Exception:  # noqa: BLE001 - a probe never costs a warm
            return None

    async def _seal_before_warm(self, session_id: str) -> dict[str, Any]:
        """Seal `session_id`'s region, if it has one, before the warm builds.

        Defect D-E3. Never raises and never blocks the warm: a region that
        cannot be sealed (no alignment, no history source, `/tokenize` down)
        leaves the warm exactly where it was before this method existed -- one
        request on an unsealed region -- and the reseed hook still fires from
        the build.
        """
        out: dict[str, Any] = {"ran": False}
        if not self.config.history or self.assembler is None or self.aligned is None:
            out["reason"] = "no sealable region"
            return out
        try:
            #: BRIEF 798 (4): the tail's hold read ahead, off the loop.
            with await self._tail_ahead(session_id):
                region = self.assembler.refresh_history(session_id)
            if region is None or not region.needs_reseal:
                out["reason"] = ("the region is already sealed" if region is not None
                                 else "history is off")
                return out
            out["ran"] = True
            t0 = time.monotonic()
            reseed = await asyncio.to_thread(
                self.assembler.seal_history, session_id, self.prefix_token_counter())
            out["align_ms"] = int((time.monotonic() - t0) * 1000)
            if reseed is None:
                out["reason"] = "there was nothing to seal"
                return out
            out["reseed"] = reseed.as_dict()
            self._record_history_row(reseed)
            # The startup seal is a reseal like any other as far as the
            # throttle is concerned: the next one waits its window.
            self._history_after = time.monotonic() + max(
                0.0, self.config.history_reseal_min_s)
            if region.needs_summary:
                # Task 14 Part D.10: a region rebuilt from `turns` can be over
                # its ceiling before anyone has said anything (E.2.9, "a
                # restart now summarises the day"). Arm it here rather than
                # leaving the robot over its ceiling until the next person
                # speaks; the retry sleeps, so the start is not behind it.
                out["summary_armed"] = True
                self._arm_summary_retry(session_id, SUMMARY_HELD_RETRY_S)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - a failed seal is not a failed start
            out["error"] = f"{type(exc).__name__}: {exc}"
            # The countable trace. The handler still swallows -- nothing below
            # re-raises and the return value is unchanged.
            self._record_swallow(SWALLOWED_SITE_PREFIX_WARM, exc,
                                 session_id=session_id)
            log.warning("history: the pre-warm seal of session %s failed (%s); "
                        "the warm runs on the region as it stands", session_id, exc)
        return out

    def _record_start(self) -> None:
        """Task 36 Part K.1 and K.3: one `brain_started` row per unit start.

        It is also where `swallowed_exception.since_start_s` takes its zero:
        that field claims to be "seconds since this process's `brain_started`"
        and must therefore be measured from the instant that row is built,
        not from `__init__`.

        **Where, and why here.** After `reconcile_boot` and before
        `build_app`: the store is open (so the row has a sink and is not
        buffered anywhere it could be lost), the gateway is built (so
        `tier_a_url` is the URL this process will actually dial and not the
        default), and `_align` has already made this process's first Tier A
        contact -- so the probe adds one GET to a start that already spends up
        to ten POSTs on `/tokenize`.

        **Before or after the engine is reachable: neither. It does not wait.**
        One GET with a 2 s ceiling, and the row is written whatever comes
        back. `deploy/brain.service`'s two ExecStartPre barriers wait on the
        TTS engine (:8013) and the STT engine (:18801) and *not* on Tier A --
        that unit's own header says so, and says what follows: "With Tier A
        down that alignment is skipped with a warning and the brain serves an
        unaligned prefix". A brain start with Tier A down is therefore a
        supported, real state of this box, and it is the start most worth
        recording. A row that waited for reachability would be missing exactly
        then; worse, an absent row is indistinguishable from a start that
        never happened, from a store that never opened, and from a brain
        running code that predates this method. So: a row that says the engine
        did not answer, never an absent row and never a guess.

        **Failing to record is not a reason to fail to start.** Same rule as
        `_record_reseed`: the row is the instrument, and an instrument that can
        take the robot down is worse than one that misses a reading. A store
        that refuses the insert is logged and stepped over.
        """
        #: The zero of `swallowed_exception.since_start_s`, taken beside the
        #: `ts` `start_rows` is about to stamp on the `brain_started` row.
        self._started_mono = time.monotonic()
        rows = start_rows(
            config=self.config,
            repo_root=pathlib.Path(__file__).resolve().parents[3],
            lock_path=pathlib.Path(__file__).resolve().parents[3] / MODELS_LOCK_REL,
            version=__version__,
            pid=os.getpid(),
        )
        started = rows[0]
        engine = started["engine"]
        with contextlib.suppress(TypeError, ValueError):
            self._tier_a_max_model_len = (int(engine["max_model_len"])
                                          if engine.get("max_model_len") else None)
        log.info(
            "start: commit %s (%s, tree %s, verified false), tier A %s -> %s @ %s (%s), "
            "lock %s @ %s, agrees=%s (snapshot from %s)",
            (started["commit"] or "?")[:10],
            started["branch"] or "?",
            "dirty" if started["tree_dirty"]
            else ("clean" if started["tree_dirty"] is False else "?"),
            engine["url"],
            engine["id"] or "?",
            engine["snapshot"] or "?",
            "reachable" if engine["reachable"] else f"unreachable: {engine['error']}",
            started["lock"].get("repo") or "?",
            started["lock"].get("snapshot") or "?",
            started["agrees"],
            # TASK 111 D.5: the `@ %s` above is the PROBE's snapshot and reads
            # `?` on every boot of this engine. Without this, a line saying
            # `agrees=True` beside `@ ?` looks like a check that passed on
            # nothing.
            started["engine_snapshot_source"] or "nowhere",
        )
        if (started["agrees"] is None and engine["reachable"]
                and not started["lock"].get("error")):
            # TASK 111 D.5: **the silence this change could have introduced.**
            # Before it, a reachable engine that reported no snapshot was
            # `agrees=False` and warned on every boot -- 48 of them, which is
            # the fault. Now it is `None` unless a snapshot can be established,
            # and `None` writes no `models_lock_engine_disagree` row, so
            # without this line a cache whose `refs/main` had gone missing
            # would be indistinguishable from a boot that agreed. It warns
            # only when both sides WERE readable and the snapshot still could
            # not be compared: an engine that is down is a supported state of
            # this box and is on the INFO line above, not here.
            log.warning("start: %s", started["agrees_reason"])
        for row in rows:
            if row["event"] == MODELS_LOCK_DISAGREE_EVENT:
                # K.3: a row, not an exception and not a refusal to start.
                log.warning("start: %s", row["reason"])
            try:
                self.store.append(
                    "ledger",
                    {"source": START_LEDGER_SOURCE, "json": row},
                    writer=START_LEDGER_WRITER,
                )
            except Exception:  # noqa: BLE001 - the instrument never stops the start
                log.warning(
                    "start: the %s ledger row could not be written", row["event"],
                    exc_info=True,
                )

    async def _start_store_socket(self, store_server_cls: Any) -> Any:
        path = self.config.store_socket
        if not path:
            return None
        parent = pathlib.Path(path).expanduser().parent
        if not parent.is_dir():
            log.warning(
                "store socket directory %s does not exist; the socket is not "
                "started (perception is a later slice)",
                parent,
            )
            return None
        server = store_server_cls(self.store, path)
        try:
            await server.start()
        except OSError as exc:
            log.warning("store socket %s could not be started: %s", path, exc)
            return None
        log.info("store socket: %s", server.path)
        return server

    # ------------------------------------------------- task 11 Part C
    def _build_embedder(self) -> Any:
        """The recall embedder: the real one if its snapshot is here, else a hash.

        `bench/11/partC/MODELS-NOTE.md` and `deploy/models.md` row 6:
        `BAAI/bge-small-en-v1.5`, the repo's own fp32 `onnx/model.onnx`, on
        onnxruntime's CPU provider in this process. It is loaded here, at
        start, because the load is 171-187 ms and a turn must not pay it.

        A box with no snapshot degrades to `HashEmbedder` -- a deterministic
        vector from the text's bytes, which is NOT a semantic model. That is
        deliberate ("recall is garnish", section 11): the turn still goes out
        and the lexical legs still work. It is logged as a WARNING and it is a
        flag on `/health`, because a silent downgrade from retrieval to
        word-hashing is exactly the kind of thing that goes unnoticed for a
        month.
        """
        from .gateway.embed import MODEL_REPO, MODEL_REVISION, BgeSmallEmbedder, HashEmbedder

        info: dict[str, Any] = {
            "enabled": self.config.recall,
            "deadline_s": self.config.recall_deadline_s,
            "model": MODEL_REPO,
            "revision": MODEL_REVISION,
            "available": False,
            "load_ms": None,
        }
        real = BgeSmallEmbedder()
        info["snapshot"] = str(real.model_dir)
        if real.available():
            try:
                load_s = real.load()
            except Exception as exc:  # noqa: BLE001 - never worth a failed start
                log.warning(
                    "embedder: %s is on disk but did not load (%s); recall degrades to "
                    "the hash embedder and will be weak",
                    MODEL_REPO,
                    exc,
                )
            else:
                info["available"] = True
                info["load_ms"] = int(load_s * 1000)
                self.embedder_info = info
                self.embedder = real
                log.info(
                    "embedder: %s @ %s in process on CPU, loaded in %d ms",
                    MODEL_REPO, MODEL_REVISION[:8], info["load_ms"],
                )
                return real
        else:
            log.warning(
                "embedder: no %s snapshot at %s; recall falls back to HashEmbedder "
                "and will be WEAK (fetch it with "
                "`uv run python bench/11/partC/fetch_bge_small.py`)",
                MODEL_REPO,
                real.model_dir,
            )
        info["model"] = "hash"
        self.embedder_info = info
        self.embedder = HashEmbedder()
        return self.embedder

    # ------------------------------------------------- task 12 Part D
    def _soma_engine_probe(self) -> Any:
        """BRIEF 656: the `mind` vital's probe over the engines this brain USES:
        `console/health.py:engines_from` (Tier A, Tier B, TTS, STT from the
        running config), each its `/health` (`health_url`), the read
        `/api/health` makes. Read on every probe, never captured."""
        from mind.vitals import EngineProbe

        from .console.health import engines_from, health_url

        return EngineProbe(lambda: tuple(
            {"name": e["name"], "url": health_url(e["url"])} for e in engines_from(self)))

    def _voice_health_door(self) -> Any:
        """BRIEF 661b: the speech box's TTS `/health`, through the client the
        brain speaks with (`Qwen3TtsEngine.health()` at `BRAIN_VOICE_TTS_URL`,
        no new address), as an awaitable; None when this brain has no TTS
        client, so the disk vital is this box's alone. Late-bound: `self.tts`
        is built with the voice gateway."""
        if getattr(self, "tts", None) is None:
            return None
        return self.tts.health()

    def _build_mind(self) -> Any:
        """The inner-voice loop, or None. Task 14 Part C.

        Guarded twice over: the knob, and an import that a tree without the
        package must survive. A brain with `self.mind is None` is the pre-slice
        brain -- no mind jobs are registered, `/health.mind` says `enabled:
        false`, and every other path is byte-identical.
        """
        cfg = self.config.mind
        if cfg is None or not getattr(cfg, "enabled", False):
            log.info("mind: disabled (BRAIN_MIND_LOOP=0)")
            return None
        try:
            from .mind_loop import MindLoop
        except ImportError as exc:  # pragma: no cover - the pre-Part-C tree
            log.warning("mind: brain.mind_loop is not importable (%s)", exc)
            return None
        try:
            loop = MindLoop(
                store=self.store, gateway=self.gateway, engine=self.engine, config=cfg,
                #: TASK 171's FOLLOW-UP (results 171 section 9): the
                #: producer-side door, the same callable `mood_push` takes. The
                #: gate's refusal stays behind it as the backstop; this keeps a
                #: sleeping robot from spending its pending observation and a
                #: spooled proposal to be refused.
                #:
                #: `self.gates` is truthy here -- `_build_mind` runs after the
                #: gate stack is built at `start()` -- and the `if` is the same
                #: shape as the mood push's for the same reason: a brain built
                #: without a stack reads AWAKE rather than raising inside a
                #: lambda somebody calls every ten seconds.
                #: BRIEF 459: bound to `RestScalar.quiet`, NOT `asleep`: the
                #: loop's `asleep` door is every mind-side bid (the proposer,
                #: the deliverer, the scene pass, `mind_say`, the activities),
                #: and decision 176 shuts them all from the first heavy blink.
                asleep=lambda: self.gates.rest.quiet if self.gates else False,
                #: BRIEF 618: `state.rest` from its sole writer's memory.
                rest_row=lambda: self.gates.rest.rest_row() if self.gates else None,
                #: TASK 210 RULING 1: end sleep on the ARRIVAL EVENT, with no
                #: turn behind it. THIS LINE IS WHAT MAKES THE FIX REACHABLE --
                #: `MindLoop` defaults it to None and a loop built without it
                #: is the pre-210 robot with every other line of 210 in the
                #: tree, which is the `Gate.decide`-has-no-caller shape and is
                #: pinned by a test over this construction rather than left to
                #: a reader of the constructor.
                arrival_wake=self._arrival_rest_wake,
                #: 228 step 1b: opener 2, on the greeting and not on the wake.
                addressing_arrival=self._addressing_arrival,
                #: 357: an arrival into a conversation is not greeted.
                addressing_in_conversation=self._addressing_in_conversation,
                #: 489: his `person.leave` releases the console mute.
                leave_unmute=self._leave_unmute,
                #: **318's SEAMS (personality.md 4.4).** Each is a bound
                #: method or a lambda over an object this brain already holds,
                #: and each is LATE-BOUND for `_arrival_rest_wake`'s reason:
                #: `_build_mind` runs at `start()` after the relay and the gate
                #: stack exist, but a reference captured here could not be
                #: re-pointed and the three constructions are hundreds of lines
                #: apart. `gaze_set` is the relay's own `set_policy`, which is
                #: the one brain-side writer of the gaze slot and writes the
                #: `social.gaze_policy` row itself -- 318 adds no second writer.
                gaze_set=self._activity_gaze_set,
                gaze_read=self._activity_gaze_read,
                #: BRIEF 378: the conversation flag, and whom the hold is on.
                conversation_open=self._conversation_open,
                gaze_conversant=self._activity_gaze_conversant,
                doze=self._activity_doze,
                music_tool=self._activity_tool,
                rest_depth=lambda: self.gates.rest.depth if self.gates else 0.0,
                music_zone=self._music_zone(),
                #: BRIEF 342: the inner life's eyes are the camera tool's own
                #: describe, built from this brain's `ToolsConfig`.
                camera_config=self.config.tools,
                #: BRIEF 474: a line the loop says unprompted (the arrival
                #: greeting, the name-ask, a delivered proposal) turns the head
                #: to its listener through 473's entry; late-bound for
                #: `_arrival_rest_wake`'s reason.
                answerer=lambda: getattr(self, "social_answerer", None),
                #: BRIEF 476 (4): the periodic warm's last reading, for the
                #: subconscious's warm guard around a Tier A look; late-bound
                #: (the warm loop starts after the mind is built).
                warm_last=lambda: getattr(getattr(self, "periodic_warm", None),
                                          "last", None),
                #: BRIEF 865: a position call opens with the soul the mull
                #: carries: the assembler's loaded files, late-bound (a night
                #: re-seal re-reads them).
                soul=lambda: _bootstrap_mod.soul_section(
                    getattr(self.assembler, "files", None) or (),
                    getattr(self.assembler, "prompt_vars", None)),
                #: BRIEF 538: "be quiet" from him, read off the moment that
                #: owns the withdrawal; late-bound (the moment is built later).
                withdrawn=lambda who: bool(
                    getattr(self, "social_moment", None) is not None
                    and self.social_moment.withdrawn_from(who)),
                #: BRIEF 656: soma feels the body the brain hears (the status
                #: frame's `motion`) and probes the engines where the running
                #: config says they are; late-bound for `_arrival_rest_wake`'s
                #: reason.
                body_status=lambda: (None if self.body_telemetry is None
                                     else self.body_telemetry.motion_health()),
                soma_probe=self._soma_engine_probe(),
                #: BRIEF 661b: the speech box's disk, through the TTS client.
                voice_health=self._voice_health_door,
            )
            #: TASK 215 step 4: THE SCROBBLER'S SOURCE, AND IT HAD NO WRITER.
            #: `briefing_music.py:129` reads `mind.roon_now_playing` and
            #: NOTHING IN ANY PACKAGE SET IT (grep: one reader, zero writers),
            #: so `roon.stub_now_playing` was not the default it is documented
            #: as -- it was the only path, and retiring the stub meant
            #: creating this writer rather than swapping a value. The
            #: reader-with-no-writer fault, found by following the call rather
            #: than by reading the docstring that describes the seam.
            #:
            #: Late-binding by construction: `now_playing_source` reads the
            #: token on every call, so the scrobbler starts reading the real
            #: zone on the first scrobble after Ryan's Enable click, with no
            #: restart.
            #: TASK 218 STEP 1: **LOUD, NOT SUPPRESSED**, the shape 211 step
            #: 2c built for the two attaches in `_lifespan` -- `:3236-3240`
            #: (the mind) and `:3253-3257` (the nightly), re-read at merge
            #: because step 1b's own block moved both. The
            #: FALLBACK IS CORRECT AND DOES NOT CHANGE: `briefing_music.py:129`
            #: reads `getattr(mind, "roon_now_playing", None)`, so a failure
            #: here leaves the attribute absent, the scrobbler uses
            #: `roon.stub_now_playing`, and its caller records `skipped, no
            #: transport`. What was missing is that this is the SAME record a
            #: box with no Roon core produces, so a raise here was
            #: indistinguishable from an unconfigured house -- and no reader of
            #: `skipped, no transport` could ever tell them apart.
            try:
                from .integrations.roon import now_playing_source
                from .integrations.secrets import load_integration_env

                loop.roon_now_playing = now_playing_source(
                    load_integration_env(self.config.integrations_env))
            except Exception as exc:  # noqa: BLE001 - the stub is still a scrobbler
                log.error("mind: the scrobbler's now-playing source is NOT "
                          "wired (%s: %s); the stub answers and every scrobble "
                          "records `skipped, no transport`",
                          type(exc).__name__, exc)
                self._record_swallow(SWALLOWED_SITE_SCROBBLER_SOURCE, exc)
            # Read the appraiser prompt now, so a missing `prompts/appraiser.md`
            # is one line at start rather than an error row every ten seconds.
            tokens = len(loop.prompt)
        except Exception as exc:  # noqa: BLE001 - a broken mind is not a dead brain
            log.warning("mind: could not be built (%s: %s)", type(exc).__name__, exc)
            return None
        log.info(
            "mind: loop built, appraiser on tier %s at priority %d "
            "(deadline %.3g s, %d max tokens, prompt %d chars)",
            cfg.appraiser.tier,
            cfg.appraiser.priority,
            cfg.appraiser.timeout_s,
            cfg.appraiser.max_tokens,
            tokens,
        )
        return loop

    # ---------------------------------------------------- 318: the activities

    def _music_zone(self) -> str:
        """His office zone BY NAME, from the brain's integrations env.

        One reading at build, because `MUSIC_ZONE` cannot change under a
        running brain without an env edit and the restart that follows it --
        unlike the Roon TOKEN above, which appears when he clicks Enable and
        is therefore read on every call. Only the zone NAME leaves this
        method: the env mapping it comes from also holds `HA_TOKEN` and the
        token's path, and the mind has no business with either.
        """
        from .integrations.secrets import load_integration_env
        from .mind_loop.activities import zone_from_env

        try:
            return zone_from_env(load_integration_env(self.config.integrations_env))
        except Exception as exc:  # noqa: BLE001 - his rule's default is his office
            from .mind_loop.activities import MUSIC_ZONE

            log.warning("activities: the music zone could not be read (%s: %s); "
                        "his rule's own default %r stands",
                        type(exc).__name__, exc, MUSIC_ZONE)
            return MUSIC_ZONE

    def _activity_gaze_set(self, policy: Any) -> bool:
        """Offer one body signature to the relay. False when there is no relay."""
        if self.gaze_relay is None:
            return False
        return bool(self.gaze_relay.set_policy(policy))

    def _face_live(self, who: str) -> bool:
        """BRIEF 378: is a live face track on `who`? False with no relay."""
        if self.gaze_relay is None:
            return False
        return bool(self.gaze_relay.face_live(who))

    def _activity_gaze_conversant(self) -> str | None:
        """BRIEF 378: the person the relay's hold is on, or None."""
        if self.gaze_relay is None:
            return None
        return self.gaze_relay.conversant()

    def _activity_gaze_read(self) -> Any:
        """The policy in force, so an activity can put back what it displaced."""
        if self.gaze_relay is None:
            return None
        return self.gaze_relay.policy.policy

    def _activity_doze(self) -> bool:
        """3.1's rest path, both halves, in this one call.

        `RestScalar.request_doze` ARMS the one-shot and `consume_doze_intent`
        honours it; the intent exists because a RUN that spoke would otherwise
        snap the body awake at its terminal (`gates.py:1213-1229`). **An
        activity has no run**, so there is no terminal to honour it at and a
        bare `request_doze` here would be a writer with no consumer -- armed,
        expired at `DOZE_INTENT_TTL_S`, and nothing in the record to say the
        robot never lay down. So this call is the terminal: arm, then consume,
        in the gate's own public order, with the TTL trivially satisfied.
        """
        if self.gates is None:
            return False
        self.gates.rest.request_doze("doze")
        return bool(self.gates.rest.consume_doze_intent())

    async def _activity_tool(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        """One call into the brain's OWN tool registry. Never raises.

        The music goes through `roon_volume`, `roon_play_music` and
        `roon_transport` exactly as the robot's own turn would -- the same zone
        resolution, the same volume cap, the same `tool_calls` row -- so the
        first play is readable afterwards by the census that reads every other
        Roon call. `read_only` is False because this one DOES change the world,
        which is the whole point of it.
        """
        import json as _json

        from .tools import ToolContext

        if self.tools is None:
            return {"ok": False, "reason": "no tool registry"}
        result = await self.tools.execute(
            name, _json.dumps(dict(args)),
            ToolContext(store=self.store, gateway=self.gateway,
                        session_id=self.config.session_id, tool_name=name,
                        read_only=False))
        if not result.ok:
            return {"ok": False, "reason": str(result.error or "")}
        return (dict(result.result) if isinstance(result.result, dict)
                else {"ok": False, "reason": "the tool answered no object"})

    def _rest_woke(self, how: str, reason: str, who: str | None) -> None:
        """BRIEF 637 (5): a wake that SHOWS, to 627's fast layer -- the lift of
        surfacing by itself, or the grogginess of a trigger out of deep sleep.

        `RestScalar.on_woke`, called inside the wake on the event loop, so the
        mood row's read and write go to a worker thread (618's reason) when a
        loop is running. A trigger's `who` is usually a diarizer tag; then the
        first named person present is the one who woke it. Never raises."""
        store = self.store

        def feel() -> None:
            from mind.common import DEFAULT_TZ

            from mind import mood as mood_engine

            name = who
            if how == mood_engine.WOKE_GROGGY and mood_engine.woke_who(name) == "someone":
                with contextlib.suppress(Exception):
                    say = getattr(self.mind, "say_task", None)
                    present = say.known_present(time.time()) if say is not None else []
                    name = present[0] if present else name
            cfg = getattr(self.mind, "config", None)
            tz = str(getattr(cfg, "tz", "") or DEFAULT_TZ)
            try:
                applied = mood_engine.woke_row(store, time.time(), how=how, who=name, tz=tz)
            except Exception:  # noqa: BLE001 - a feeling never costs the wake
                log.warning("rest: the %s wake (%s) was not felt", how, reason, exc_info=True)
                return
            log.info("rest: woke %s (%s): %s", how, reason, applied)

        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            feel()
            return
        loop.run_in_executor(None, feel)

    def _arrival_rest_wake(self, reason: str) -> None:
        """TASK 210 RULING 1: a person arrived; wake, and push the awake frame.

        The mind loop's presence job calls this when it reads an arrival wake
        row, named or not, BEFORE `BRAIN_MIND_PRESENCE_WAKES` is consulted:
        that knob governs whether the robot SPEAKS about an arrival, and a
        robot that may not speak may still open its eyes.

        TWO THINGS IT DOES AND A THIRD IT DELIBERATELY DOES NOT.

        * `GateStack.wake_now` -- the turn gate's own three lines (wake, take
          the frame, save the row), factored in 210 so both callers run them in
          one order. Checked for a gate stack because `_build_mind` can be
          reached on a brain that failed to build one.
        * The frame goes to the hub HERE, because this caller has no
          `frames_out` to append to -- there is no decision and no run. Without
          it the body would not hear about the wake until the rest watcher's
          next tick, up to `WATCH_PERIOD_S` (20 s) later, which is most of what
          Ryan was complaining about.
        * It does NOT consult `rest_mode`. `GateStack._early_wake` checks
          it for the turn path and the mind loop's wiring is the policy for
          this one; `MODE_OFF` means the gate does not REFUSE on rest, not that
          the scalar stops being the robot's wakefulness, and a robot whose
          rest gate is off still has eyes.

        Never raises: the loop wraps the call, and a wake that costs the
        presence consumer its tick would be a worse bargain than a late wake.
        """
        if self.gates is None:
            return
        frame = self.gates.wake_now(reason)
        if frame is None:
            return
        with contextlib.suppress(Exception):
            self.hub.broadcast(self.config.session_id, frame)

    def _build_nightly(self) -> Any:
        """The nightly window, or None. Task 18 Part A.

        Guarded the way `_build_mind` is -- the knob, then an import a tree
        without `mind.nightly` must survive -- and built on the lifespan
        rather than in `start()` because it needs the running loop: a
        faculty's model call comes back from its own process to this loop,
        which is what keeps it under the gateway's ambient hold.
        """
        try:
            from .scheduler.nightly import build_nightly
        except ImportError as exc:  # pragma: no cover - the pre-task-18 tree
            log.warning("nightly: brain.scheduler.nightly is not importable (%s)", exc)
            return None
        window = build_nightly(self)
        if window is None:
            return None
        log.info(
            "nightly: window %s for %d faculties, pool %d%s",
            "-".join(window.config.window),
            len(window.faculties),
            window.config.size,
            f", one-shot armed for {window.config.once_at}" if window.config.once_at else "",
        )
        return window

    def _build_integrations(self) -> Any:
        """The three integrations, built and not probed.

        Nothing here opens a socket. `home_assistant` reads `HA_URL` and
        `HA_TOKEN` out of `~/.config/hexapod/integrations.env` (600, never
        printed) and, without them, is an integration whose probe is the
        constant `credentials absent`; `roon` does the same for `ROON_CORE`;
        `briefing` has an empty source list this slice and reports "no sources
        configured", which is an absence and not an error.

        A failure here is not worth a failed start: the brain answers the robot
        without the house.
        """
        if not self.config.integrations:
            log.info("integrations: disabled (BRAIN_INTEGRATIONS=0)")
            return None
        from .integrations import build_integrations

        try:
            supervisor = build_integrations(
                registry=self.tools, store=self.store, config=self.config,
                #: TASK 170: `briefing_summarize`'s one Tier A call, at the
                #: ambient priority so the gateway's own speech hold keeps it
                #: off his turns. ORDERING CHECKED rather than assumed, the
                #: three lines re-read in the hour this landed: `self.gateway`
                #: is DECLARED `None` at `:1791`, assigned exactly once at
                #: `:2034` (`ModelGateway(`), and `_build_integrations` is
                #: CALLED from `:2224`, so the real gateway is in hand here and
                #: the closure cannot capture a `None` later filled. If someone
                #: reorders those, the job writes `no_news` with
                #: `reason: "no gateway"` -- a degradation a census can READ,
                #: which is what the fail-open rule asks for, rather than a
                #: silent "no news today" that looks like a quiet news day.
                gateway=self.gateway,
            )
        except Exception as exc:  # noqa: BLE001 - never worth a failed start
            log.warning("integrations: could not be built (%s)", exc, exc_info=True)
            return None
        log.info(
            "integrations: %d built (%s); probes arm on the scheduler",
            len(supervisor),
            ", ".join(supervisor.names),
        )
        return supervisor

    # ------------------------------------------- task 12, closing additions
    def prefix_token_counter(self, specs: list[dict[str, Any]] | None = None) -> Any:
        """Tier A's `/tokenize` as a `TokenCounter`, **with this brain's tools**.

        The one place the counter is built, so the startup alignment, the
        04:00 rebuild (`context.prelude._realign` prefers this method when the
        object has it) and the runtime realign all count the same prompt.

        `specs` defaults to `warm_tool_specs()`, which is
        `RunEngine._tool_specs` verbatim -- so the text the aligner pads is the
        text the turn sends, tool definitions and all. That is the whole of
        decision 1: the template puts the tools first, so a boundary computed
        without them is a boundary the whole tool head into the prompt --
        1,436 tokens when that was measured (2026-09-06,
        `bench/12/realign/00-aligned-totals.txt`, a seven-tool registry) and
        2,165 to 2,170 at nine tools on 2026-10-14 (task 172). The count is
        taken, never assumed, which is what this method is for.
        """
        from .context import tier_a_counter

        return tier_a_counter(
            self.config.tier_a_url,
            self.config.tier_a_model,
            tools=self.warm_tool_specs() if specs is None else specs,
            # Task 40: **with the turn's own thinking flag.** The template
            # prepends "Reasoning effort is set to xhigh..." -- +38 tokens,
            # measured on this box 2026-09-17 22:17:54Z -- at the HEAD of the
            # system message when `enable_thinking` is true, exactly where it
            # puts the tool definitions. Same fault as counting without
            # `tools`, same fix: count the prompt that is actually sent.
            #
            # **It moves no boundary on gx10-1 and that is said here rather
            # than discovered later**: this engine 400s the system-only form,
            # so the counter runs task 28's fallback, whose calibrated
            # overhead is measured through this same flag and absorbs the
            # preamble exactly (10 vs 48, same count either way, measured
            # 22:18:39Z). The flag is passed because it is the prompt the
            # turn sends -- which is what makes the count right on an engine
            # that does NOT take the fallback -- and not because the seal
            # moves here.
            enable_thinking=self.config.thinking,
        )

    def _align_now(self, specs: list[dict[str, Any]] | None) -> Any:
        """One alignment against Tier A, with `specs` on the count. Blocking.

        Called from a worker thread on the startup path (`_align_at_boot`,
        brief 488 (3)) and by `realign_and_rewarm` (where it must not be on the
        event loop: `tokenizer.tier_a_counter` uses a synchronous client and
        one alignment is up to ten POSTs).
        """
        aligned = self.assembler.align(self.prefix_token_counter(specs))
        self.aligned = aligned
        #: BRIEF 686 (4): the room the seal gives the soul, as measured.
        head = getattr(self.assembler, "bootstrap_aligned", None)
        if head is not None and getattr(self, "store", None) is not None:
            with contextlib.suppress(Exception):
                from mind import selfhood

                selfhood.set_room(self.store, int(head.padding_tokens))
        # What the seal was computed with. `_on_tools_changed` compares
        # against it, so a family that re-registers the same tools -- which is
        # what a healthy integration probe does every ten seconds -- moves
        # nothing and costs nothing.
        self.aligned_tool_specs = specs
        return aligned

    def _log_alignment(self, note: str = "prefix aligned") -> None:
        if self.aligned is None:
            return
        block = self.assembler.block
        log.info(
            "context: %s %d -> %d tokens (+%d padding, %d block(s) of %d, "
            "block size from %s, %d tool(s) counted)",
            note,
            self.aligned.tokens_before,
            self.aligned.tokens_after,
            self.aligned.padding_tokens,
            self.aligned.tokens_after // block,
            block,
            self.block_size.source if self.block_size else "default",
            len(self.aligned_tool_specs or ()),
        )

    async def _align_at_boot(self) -> list[str]:
        """BRIEF 488 (3): `start()`'s seal, off the event loop.

        The specs are read HERE, on the loop that owns the registry, and the
        alignment (up to ten synchronous `/tokenize` POSTs) runs in a worker
        thread -- `boot_probes._attempt`'s and `_realign_locked`'s idiom. The
        loop watch named the old shape on its first live boot (gx10-1,
        2026-11-15T06:47:24Z, 2062 ms in `tokenizer._post` from
        `align._search`).

        Returns the families that changed the registry while the thread
        counted, in order: `_on_tools_changed` is not yet subscribed then, so
        `start()` replays them once it is.
        """
        if self.boot_engine.down_at_boot:
            # BRIEF 862: Tier A did not answer at boot; the seal is owed and
            # runs when it does (`_run_owed_boot_work`), not before the socket.
            self.boot_engine.owe(OWED_ALIGN)
            log.info("context: the boot seal is owed until Tier A answers")
            return []
        specs = self.warm_tool_specs()
        missed: list[str] = []
        unsubscribe = None
        with contextlib.suppress(Exception):
            unsubscribe = self.tools.subscribe(missed.append)
        try:
            await asyncio.to_thread(self._align, specs)
        finally:
            if unsubscribe is not None:
                unsubscribe()
        return missed

    async def _engine_at_boot(self) -> bool | None:
        """BRIEF 862: Tier A, read once through the gateway. Never raises."""
        return await self.boot_engine.at_boot(self.gateway, url=self.config.tier_a_url)

    async def _run_owed_boot_work(self) -> dict[str, Any]:
        """BRIEF 862: what the boot owed Tier A, run once when it answers:
        the seal (unless something else has sealed meanwhile), then the
        startup warm on it."""
        out: dict[str, Any] = {}
        owed = self.boot_engine.owed
        if OWED_ALIGN in owed and self.config.align and self.aligned is None:
            await asyncio.to_thread(self._align, self.warm_tool_specs())
            out["aligned"] = self.aligned is not None
        if OWED_WARM in owed and self.config.prefix_warm:
            warm = await self.warm_prefix(seal_first=True)
            out["warm_ok"] = bool((warm or {}).get("ok"))
        return out

    def _align(self, specs: Any = _SPECS_UNREAD) -> None:
        """Task 08 Part D.3: pad once at startup and log before and after.

        `specs` is what to count; unread, it is `warm_tool_specs()` now.
        `_align_at_boot` reads it on the loop and calls this on a thread.

        The count carries the registry's `tools` since task 12's closing
        additions -- which is why `start()` builds the registry above this
        line and not below it. The counter comes from `prefix_token_counter`,
        the one place it is built, rather than from an argument: the runtime
        realign and the 04:00 rebuild must use the same one or the three seal
        different prompts.
        """
        before = self.assembler.count_tokens(self.assembler.base_prefix)
        if not self.config.align:
            log.info("context: prefix alignment disabled; %d tokens (approx)", before)
            return
        if specs is _SPECS_UNREAD:
            specs = self.warm_tool_specs()
        log.info(
            "context: aligning the stable prefix (%d tokens by word budget, "
            "%d tool(s) on the count)", before, len(specs or ()),
        )
        try:
            self._align_now(specs)
        except AlignmentError as exc:
            # 405: the engine ANSWERED; the search did not land. The old line
            # called this "unreachable" (2026-11-08 04:29:12Z), which sent the
            # reader to the network when the cause was the arithmetic.
            log.warning(
                "context: the prefix alignment did not land (%s); serving the "
                "unaligned prefix",
                exc,
            )
            return
        except Exception as exc:  # noqa: BLE001 - a tier that is down must not stop the brain
            log.warning(
                "context: Tier A /tokenize is unreachable (%s); serving the "
                "unaligned prefix",
                exc,
            )
            return
        self._log_alignment()

    async def _probe_integrations_at_boot(self) -> dict[str, Any] | None:
        """BRIEF 407: one probe per family-owning integration, before the seal.

        Bounded by `BRAIN_INTEGRATION_BOOT_PROBE_S`; never raises, because no
        integration is worth a failed start. `None` when there are none.
        """
        if self.integrations is None:
            return None
        try:
            return await self.integrations.probe_at_boot(
                self.config.integration_boot_probe_s)
        except Exception as exc:  # noqa: BLE001 - the house is never worth a start
            log.warning("integrations: the boot probes failed (%s); every family "
                        "arrives on the scheduler, after the seal", exc)
            return None

    def _note_boot_seal(self) -> None:
        """BRIEF 407: what the boot seal counted, once, on `/health.boot_seal`.

        `tools` equals `/health.prefix_tools` at boot and should equal
        `/health.turn_tools` for as long as `late_families` is empty.
        """
        boot = getattr(self.integrations, "boot", None) if self.integrations else None
        families = list(self.tools.families()) if self.tools is not None else []
        tools = len(self.aligned_tool_specs or ()) if self.aligned is not None else None
        self._boot_sealed_at = time.monotonic()
        self.boot_seal = {
            "sealed": self.aligned is not None,
            "tools": tools,
            "registry_tools": len(self.tools) if self.tools is not None else 0,
            "families": families,
            "prefix_tokens": self.aligned.tokens_after if self.aligned else None,
            "probes": boot,
            "late_families": [],
        }
        log.info(
            "tools: the boot seal counts %s tool(s) in %d famil%s (%s); a family "
            "that arrives after it realigns",
            "no" if tools is None else tools, len(families),
            "y" if len(families) == 1 else "ies", ", ".join(families) or "-")

    def _note_late_family(self, family: str) -> None:
        """BRIEF 407: a family that moved the specs after the boot seal."""
        if self.boot_seal is None or self._boot_sealed_at is None:
            return
        late = self.boot_seal["late_families"]
        after_s = round(time.monotonic() - self._boot_sealed_at, 1)
        late.append({"family": family or "?", "after_s": after_s,
                     "turn_tools": self._turn_tool_count()})
        del late[:-LATE_FAMILIES_KEPT]
        log.info("tools: family %r changed the specs %.1f s after the boot seal",
                 family or "?", after_s)

    def _on_tools_changed(self, family: str = "") -> None:
        """A family came or went, so the prefix moved. Schedule a realign.

        **The rule decision 1 asks for.** The template puts every tool
        definition *before* the bootstrap files, so a registry change is not a
        change to the tail: it shifts the whole stable prefix and invalidates
        every cache block of it. An integration family that lands on its first
        successful probe therefore leaves the brain aligned to a prompt it no
        longer sends -- the core tools' whole head was the measured cost of
        exactly that mistake (1,436 tokens at seven tools on 2026-09-06, 2,165
        to 2,170 at nine on 2026-10-14) -- and an integration's family is
        smaller but lands in the same place.

        So: **any registry change that moves the rendered specs triggers a
        realign and a re-warm, throttled.** Three guards, in this order:

        * `BRAIN_TOOL_REALIGN=0` turns it off, and the brain keeps the startup
          seal -- which is what a box that never has an integration wants and
          costs nothing there, because nothing changes.
        * a change that renders the same specs is not a change. A reachable
          integration is re-probed on a timer and `register_family` replaces
          it wholesale every time; comparing the rendered JSON is what keeps
          that from re-aligning on every probe. **The frequency in this
          sentence was "the 10 s floor" and is now the 600 s healthy
          interval** (`integrations/base.py`'s `HEALTHY_INTERVAL_S`, changed
          2026-10-14 because a working integration was being probed every ten
          seconds while a broken one waited ten minutes). The guard is not
          weaker for it -- it is what made the old frequency survivable, and
          it is why this change could be made without touching the realign.
        * `BRAIN_TOOL_REALIGN_MIN_S` (default 300 s) is the floor between two
          realigns. A flapping integration therefore costs at most one
          realign and one warm turn every five minutes, and the realign that
          the throttle delays re-reads the registry when it runs, so a burst
          of probes collapses into one.

        Never raises: this is called from inside `ToolRegistry.register_family`,
        on an integration probe's own task, and a registry mutation must not
        fail because the brain could not schedule a warm.
        """
        if self._stopped or not self.config.tool_realign:
            return
        if self.assembler is None or self.aligned is None:
            # Nothing sealed yet: `start()` has not aligned, or Tier A was
            # down when it tried. The startup alignment renders the specs
            # itself, so a family registered before it is already counted.
            return
        try:
            if self.warm_tool_specs() == self.aligned_tool_specs:
                return
        except Exception:  # noqa: BLE001 - a broken registry is not a failed probe
            log.exception("tools: the registry could not render its specs for the realign")
            return
        self._note_late_family(family)
        if self._realign_task is not None and not self._realign_task.done():
            # One is already pending or RUNNING. BRIEF 383: this comment used
            # to say "it re-reads the registry when it runs, so this change is
            # in it" -- true of a task still in its throttle sleep, and false
            # of one already past its read: `realign_and_rewarm` took the
            # specs at its start, so on 2026-11-07 roon's eight tools,
            # registered 514 ms after home_assistant's realign began and while
            # it re-warmed, were never counted (15 in the prefix, 23 on every
            # turn) and every reseal after it was refused as stale. The task
            # now re-reads the registry after its re-warm and runs again on a
            # difference (`REALIGN_MAX_PASSES`), so this change IS in it.
            log.info(
                "tools: family %r changed the rendered specs while a realign is "
                "pending; it re-reads the registry after its re-warm",
                family or "?",
            )
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            log.warning(
                "tools: family %r changed the prefix off the event loop; "
                "the seal is stale until the next re-warm", family or "?",
            )
            return
        log.info(
            "tools: family %r changed the rendered specs; the prefix moved, "
            "scheduling a realign and a re-warm", family or "?",
        )
        self._realign_task = loop.create_task(
            self.realign_and_rewarm(), name="tools-realign")

    async def realign_and_rewarm(self) -> dict[str, Any]:
        """Re-pad the prefix to the block with today's tools, then re-warm.

        The runtime half of decision 1, and deliberately the same two steps
        the 04:00 job runs in `context.prelude.rebuild_prelude_and_rewarm`:
        pad against Tier A's own count, then spend one synthetic turn on the
        result. What is different is only what moved -- the tools text rather
        than the prelude -- and that this one is throttled, because a probe
        can fire far more often than 04:00 does.

        Never raises: the result dict carries the failure, and a brain that
        could not realign keeps the prefix it had, which costs cache and not
        the turn.
        """
        result: dict[str, Any] = {"ran": False, "ok": False}
        try:
            delay = self._realign_after - time.monotonic()
            if delay > 0:
                result["throttled_s"] = round(delay, 3)
                await asyncio.sleep(delay)
            specs = self.warm_tool_specs()
            if specs == self.aligned_tool_specs:
                result["reason"] = "the specs are what the prefix was sealed with"
                return result
            if not self.config.align or self.assembler is None:
                result["reason"] = "alignment is disabled"
                return result
            result["ran"] = True
            result["prefix_tokens_before"] = self.aligned.tokens_after if self.aligned else None
            passes = 0
            while True:
                passes += 1
                await self._realign_pass(specs, result)
                # BRIEF 383 (3): THE REGISTRY IS RE-READ AFTER THE RE-WARM. A
                # family that registered while this pass aligned, re-sealed or
                # warmed returned early from `_on_tools_changed` on the promise
                # that this task would count it, so the promise is kept here:
                # no await lies between this read and the task's end, so no
                # registration can fall between them.
                latest = self.warm_tool_specs()
                if latest == specs:
                    break
                if passes >= REALIGN_MAX_PASSES:
                    result["unsettled"] = True
                    log.warning(
                        "tools: the registry moved again during realign pass %d "
                        "(%d -> %d tools); stopping at the cap -- /health "
                        "prefix_tools_differ says so until the next change",
                        passes, len(specs or ()), len(latest or ()))
                    break
                log.info(
                    "tools: the registry moved while the realign ran (%d -> %d "
                    "tools); realigning again (pass %d)",
                    len(specs or ()), len(latest or ()), passes + 1)
                specs = latest
            result["passes"] = passes
            result["ok"] = True
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - a failed realign is not a failed brain
            result["error"] = f"{type(exc).__name__}: {exc}"
            log.warning("tools: the realign failed (%s); keeping the previous prefix", exc)
        finally:
            if result["ran"]:
                # Only when work was actually done. A wake-up that found the
                # specs already sealed -- the registry moved and moved back
                # inside one window -- cost nothing and must not delay the
                # next real change by a full window. A realign that FAILED
                # does count: a tier that is down should not be hammered.
                self._realign_after = time.monotonic() + max(
                    0.0, self.config.tool_realign_min_s)
            self.realign = result
        return result

    async def _realign_pass(self, specs: list[dict[str, Any]] | None,
                            result: dict[str, Any]) -> None:
        """One align + reseal + re-warm with `specs`. Raises; the caller records.

        Split out of `realign_and_rewarm` by brief 383 so a registration that
        lands during a pass gets a second pass of exactly the same steps.
        """
        result["tools"] = len(specs or ())
        t0 = time.monotonic()
        # BRIEF 404: the align and the re-seal under the prefix lock, so the
        # On-my-mind re-seal and the per-turn reseal cannot measure from a base
        # this pass is moving. The warm below is outside it.
        async with self._prefix_lock:
            await self._realign_locked(specs, result, t0)
        if self.config.prefix_warm:
            result["warm"] = await self.warm_prefix()

    async def _realign_locked(self, specs: list[dict[str, Any]] | None,
                              result: dict[str, Any], t0: float) -> None:
        """`_realign_pass`'s align and re-seal; the caller holds the lock."""
        # Off the loop: one alignment is up to ten synchronous POSTs and
        # this runs while the brain is serving turns.
        await asyncio.to_thread(self._align_now, specs)
        result["prefix_tokens"] = self.aligned.tokens_after if self.aligned else None
        result["align_ms"] = int((time.monotonic() - t0) * 1000)
        self._log_alignment("prefix REaligned")
        # TASK 70 PART A.3, the durable half. The prefix under every
        # history region has just moved, so every region sealed onto the
        # old one is sealed against a base that no longer exists: its
        # recorded size is a subtraction across two different prompts and
        # its padding lands nowhere. Nothing said so until this line, and
        # a region keeps the bytes it was sealed with for ever.
        #
        # Before the warm, never after: the warm's whole job is to put the
        # prompt the next turn sends into Tier A's prefix cache, and until
        # the regions are re-sealed that is not the prompt the next turn
        # sends.
        result["resealed"] = await self._reseal_regions(specs)

    async def _reseal_regions(self, specs: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
        """Re-seal every history region against the prefix as it stands now.

        Task 70 Part A.3. Called by `realign_and_rewarm` once the new seal is
        installed. The same two steps every other reseal path runs, with the
        one addition a moved base needs: the old seal is dropped first
        (`SessionHistory.invalidate_seal`), because `seal` measures the next
        boundary from what it believes is already sealed and every one of
        those numbers was taken above the old prefix.

        `specs` is what the alignment above was counted with, so the counter
        here renders the same tools -- which is the invariant
        `ContextAssembler.seal_history` now refuses to seal without.

        Never raises: a region that cannot be re-sealed is a region serving an
        unsealed tail, which costs cache and not the turn, exactly as a failed
        reseal does everywhere else in this file.
        """
        out: list[dict[str, Any]] = []
        if not self.config.history or self.assembler is None:
            return out
        counter = self.prefix_token_counter(specs)
        for session_id in list(self.assembler.histories):
            region = self.assembler.histories.get(session_id)
            if region is None or not region.entries:
                continue
            try:
                region.invalidate_seal()
                # Off the loop, like every other alignment: up to ten
                # synchronous POSTs while the brain is serving turns.
                reseed = await asyncio.to_thread(
                    self.assembler.seal_history, session_id, counter)
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001 - a failed reseal is not a failed realign
                log.warning("history: session %s could not be re-sealed onto the "
                            "realigned prefix (%s); it serves an unsealed tail "
                            "until the next seal", session_id, exc)
                out.append({"session": session_id,
                            "error": f"{type(exc).__name__}: {exc}"})
                self._note_realign_reseal(session_id, ok=False,
                                          error=f"{type(exc).__name__}: {exc}")
                continue
            if reseed is None:
                continue
            self._record_history_row(reseed)
            out.append(reseed.as_dict())
            self._note_realign_reseal(session_id, ok=True, reseed=reseed.as_dict())
        return out

    def _note_realign_reseal(self, session_id: str, *, ok: bool,
                             reseed: dict[str, Any] | None = None,
                             error: str | None = None) -> None:
        """BRIEF 383: a realign's reseal IS a reseal, so `/health.history_reseed`
        says so.

        Until 383 only `reseal_history` wrote this field, so a per-turn reseal
        refused as stale while a realign was settling stayed on `/health` as
        `ok: false` after the realign had re-sealed every region onto the new
        prefix -- the reading the publishing restart's first-minute step line
        is taken from. `via` tells the two writers apart.
        """
        record: dict[str, Any] = {"ran": True, "ok": ok, "session": session_id,
                                  "via": "realign"}
        if reseed is not None:
            record["reseed"] = reseed
        if error is not None:
            record["error"] = error
        self.history_reseed = record

    # ------------------------------------------------- brief 404
    def _realign_owed(self) -> bool:
        """A realign is pending or running AND the registry has moved past
        the seal: it will re-seal every region itself (`_reseal_regions`)."""
        task = self._realign_task
        if not self.config.tool_realign or task is None or task.done():
            return False
        try:
            return self.warm_tool_specs() != self.aligned_tool_specs
        except Exception:  # noqa: BLE001 - an unreadable registry owes nothing
            return False

    def _arm_mind_reseal(self) -> None:
        """BRIEF 404: the `## On my mind` re-seal's flag and window.

        Built only when the prelude is on and the prefix is aligned -- a box
        that serves an unaligned prefix has no seal to keep current. The view
        hook is scoped to `state`; its body is one string test
        (`mind_reseal.is_signal`). The poll is started on the lifespan.
        """
        if self.config.prelude and self.store is not None:
            try:
                self.store.register_view_hook("pages-forget", self._on_people_written,
                                              tables=("state",))
            except Exception:  # noqa: BLE001 - a hook that will not register is not a failed start
                log.exception("pages: the forget hook could not be registered")
            #: BRIEF 923 (c): a page written after the turn's list was built,
            #: by id, so a turn on it the list could not hand says so.
            try:
                self.store.register_view_hook("pages-written",
                                              self.assembler.note_page_written,
                                              tables=("state",))
            except Exception:  # noqa: BLE001 - a hook that will not register is not a failed start
                log.exception("pages: the written hook could not be registered")
        if not self.config.prelude or self.aligned is None or self.store is None:
            return
        from .context.mind_reseal import MIND_RESEAL_TABLES, MindReseal

        self.mind_reseal = MindReseal(self)
        self.mind_reseal.note_built()
        #: BRIEF 876: a position write that changes a page's riding view
        #: owes the off-turn re-seal (869's way for a card written by day),
        #: whose `reseal_prelude` refreshes `pages_on_turn`: a view held after
        #: the prelude was built rides on the next turn without a restart.
        try:
            from mind import position as _position

            from .context import page_reads

            _position.on_view_changed(page_reads.owe_reseal(self))
        except Exception:  # noqa: BLE001 - a hook that will not install is not a failed start
            log.exception("position: the view hook could not be installed")
        try:
            self.store.register_view_hook(
                "on-my-mind-reseal", self.mind_reseal.signal,
                tables=MIND_RESEAL_TABLES)
        except Exception:  # noqa: BLE001 - a hook that will not register is not a failed start
            log.exception("on my mind: the re-seal hook could not be registered")

    def _on_people_written(self, table: str, key: Any = None) -> None:
        """544: `people.forget` takes the person's page off the turn AT ONCE.

        A view hook on `state`, so it runs on the forgetting writer's thread:
        for any other key it is one string test. On `mind.people` it reads
        that row's tombstones (one keyed get), drops their pages from the
        assembler's in-memory list (`blocks.forget_on_turn`, one tuple
        assignment), and when the SEALED index lists one of them it owes a
        fresh index to the next off-turn re-seal, which is the only place the
        prefix may move during the day. Never raises."""
        try:
            from mind import people as _people

            if table != "state" or key != _people.STATE:
                return
            assembler = self.assembler
            held = tuple(getattr(assembler, "pages_on_turn", ()) or ())
            listed = set(getattr(self.prelude, "pages_index_ids", ()) or ())
            if not held and not listed:
                return
            from mind import pages as _pages

            from .context.blocks import forget_on_turn

            gone = _pages.forgotten_ids(self.store)
            if not gone:
                return
            kept = forget_on_turn(held, gone)
            if len(kept) != len(held):
                assembler.pages_on_turn = kept
            if gone & listed:
                self._pages_index_owed = True
                if self.mind_reseal is not None:
                    self.mind_reseal.dirty = True
        except Exception:  # noqa: BLE001 - a hook never costs a write
            log.warning("pages: the forget hook failed", exc_info=True)

    async def reseal_prelude(self) -> dict[str, Any]:
        """BRIEF 404 (2): re-render the prelude and re-seal it OFF-TURN.

        The tools realign's own three steps -- align, re-seal every region,
        warm -- with the base being the prelude rather than the tools, under
        the same lock. Four properties, each a line below:

        * **Against the current base.** The counter renders
          `aligned_tool_specs`, the tools the seal was measured with, and the
          re-seal is refused while a realign is owed (it would move the base
          again and re-seal everything itself).
        * **Measured off the loop, installed at once.** `prepare_prelude` runs
          in a thread while turns are served on the old prefix; then the guard
          is asked again and only a still-quiet brain installs the prelude and
          both seals in one synchronous step (`install_prelude`).
        * **No session boundary and no history cut.** Every region is
          re-sealed onto the new base exactly as the realign re-seals it: the
          session id, its turns and its entries are untouched.
        * **Never raises.** The result dict carries the failure; the brain
          keeps the seal it had, which costs a stale section and not a turn.
        """
        result: dict[str, Any] = {"ran": False, "ok": False}
        guard = self.mind_reseal.hold if self.mind_reseal is not None else (lambda **_: None)
        try:
            async with self._prefix_lock:
                held = guard(check_window=False)
                if held:
                    result["held"] = held
                    return result
                import json

                from .context.blocks import on_my_mind_diff
                from .context.prelude import prelude_for_store

                #: BRIEF 412 (3): THE CHECK IS THE SECTION, rendered with the
                #: seal's own wording per key. Anything else in the prelude
                #: (the notes, the people) is the 04:00 rebuild's to carry;
                #: before 412 the whole prelude was compared and every reseal
                #: on gx10-1 (2026-11-08, ten in 3.5 h) found it changed.
                sealed = self.prelude
                index_owed = self._pages_index_owed
                #: BRIEF 490 (1): the prelude's store reads (the day boundary,
                #: the session id, the curiosity scan) off the loop, as the
                #: alignment below already is.
                prelude = await asyncio.to_thread(
                    prelude_for_store,
                    self.store, self.config.memory_dir,
                    count_tokens=self.assembler.count_tokens,
                    on_my_mind_wording=getattr(sealed, "on_my_mind_wording", None) or None,
                    #: TOPIC PAGES (3.7): the index is NOT re-sealed during
                    #: the day; the sealed text rides through as it is --
                    #: unless a forget owes a fresh one (544).
                    pages_index=None if index_owed else getattr(sealed, "pages_index", None),
                    pages_index_ids=getattr(sealed, "pages_index_ids", ()) or ())
                if sealed is not None:
                    unchanged = (prelude.on_my_mind == sealed.on_my_mind
                                 and prelude.pages_index == getattr(sealed, "pages_index", ""))
                else:
                    unchanged = prelude.text.strip() == self.assembler.prelude
                #: BRIEF 502 (1): the held items reach the tail whether or
                #: not the section moved -- a change there costs no re-seal.
                self.assembler.on_my_mind_held = prelude.on_my_mind_held
                #: BRIEF 641: and what it carries, for the invited section.
                self.assembler.on_my_mind_carried = tuple(
                    prelude.on_my_mind_wording.items())
                #: TOPIC PAGES (3.7): the in-memory list is refreshed here,
                #: off the turn, so a page born today reaches a turn on it
                #: through the tail without moving the seal.
                self.assembler.pages_on_turn = prelude.pages_on_turn
                self.assembler.pages_lexicon = prelude.pages_lexicon
                if unchanged:
                    self._pages_index_owed = False
                    result["reason"] = "unchanged"
                    return result
                diff = on_my_mind_diff(getattr(sealed, "on_my_mind", "") or "",
                                       prelude.on_my_mind)
                specs = self.aligned_tool_specs
                counter = self.prefix_token_counter(specs)
                before = self.aligned.tokens_after if self.aligned else None
                t0 = time.monotonic()
                text, head, aligned = await asyncio.to_thread(
                    self.assembler.prepare_prelude, prelude.text, counter)
                result["align_ms"] = int((time.monotonic() - t0) * 1000)
                held = guard(check_window=False)
                if held:
                    # A turn arrived while the candidate was measured. Nothing
                    # was installed; the old seal serves it untouched.
                    result["held"] = held
                    return result
                turns_before = {sid: len(region.entries)
                                for sid, region in self.assembler.histories.items()}
                self.assembler.install_prelude(text, head, aligned)
                self.aligned = aligned
                self.prelude = prelude
                if index_owed:
                    self._pages_index_owed = False
                    result["pages_index"] = "fresh"
                result["ran"] = True
                result.update({"prefix_tokens_before": before,
                               "prefix_tokens_after": aligned.tokens_after,
                               "prelude_tokens": prelude.tokens,
                               "on_my_mind": dict(prelude.on_my_mind_counts)})
                self._log_alignment("prefix RE-SEALED for On my mind")
                #: BRIEF 412 (1): ONE INFO line, the section's diff, so the next
                #: read sees what moved. JSON, so a line inside it cannot be
                #: mistaken for the separator.
                result["diff"] = diff
                log.info("on my mind: re-seal diff, %d line(s): %s", len(diff),
                         json.dumps(diff, ensure_ascii=False))
                result["resealed"] = await self._reseal_regions(specs)
                result["turns_unchanged"] = all(
                    len(region.entries) == turns_before.get(sid, len(region.entries))
                    for sid, region in self.assembler.histories.items())
            if self.config.prefix_warm and result["ran"]:
                # A moved base: repeat to observed stability, as the 04:00
                # rebuild's warm does (`warm_resealed_prefix`).
                result["warm"] = await self.warm_prefix(repeat=True)
            result["ok"] = True
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - a failed re-seal is not a failed brain
            result["error"] = f"{type(exc).__name__}: {exc}"
            log.warning("on my mind: the re-seal failed (%s); keeping the previous seal", exc)
        return result

    def _on_my_mind_health(self) -> dict[str, Any]:
        """`/health.prelude.on_my_mind`: what the seal carries and the cadence."""
        prelude = self.prelude
        body: dict[str, Any] = {
            "tokens": (self.assembler.count_tokens(prelude.on_my_mind)
                       if prelude is not None and getattr(prelude, "on_my_mind", "")
                       and self.assembler is not None else 0),
            "counts": dict(getattr(prelude, "on_my_mind_counts", {}) or {}),
        }
        if self.mind_reseal is not None:
            body.update(self.mind_reseal.snapshot())
        return body

    # ------------------------------------------------- task 13 Part E
    def _on_history_reseed(self, region: Any) -> None:
        """A session's history outgrew its padding. Schedule a reseal.

        Deliberately the same shape as `_on_tools_changed`, and for the same
        reasons: the work is a blocking `/tokenize` alignment plus one warm
        turn, it is called from the turn path (inside `ContextAssembler.build`,
        on the event loop), and it must never raise there. Three guards, in
        this order:

        * `BRAIN_HISTORY=0`, a stopped brain or an unaligned prefix: nothing to
          re-seal onto, and the region keeps growing past its boundary, which
          costs a prefix that ends mid-block and no correctness;
        * one pending reseal at a time -- it re-reads the region when it runs,
          so a turn that arrives while it is throttled is inside it;
        * `BRAIN_HISTORY_RESEAL_MIN_S` is the floor between two.

        The turn that signalled this is served with the seal it already had.
        Re-padding underneath a paced turn's bursts would hand
        `continue_final_message` a prompt the engine never saw
        (`RunEngine._stream_paced`), and re-padding between a tool call and its
        result would do the same to the tool loop.
        """
        if self._stopped or not self.config.history or self.assembler is None:
            return
        if self.aligned is None or not self.config.align:
            return
        session = getattr(region, "session_id", "") or self.config.session_id
        if self._history_busy():
            if self.config.history_layout == LAYOUT_PER_TURN:
                # Part E.2: the running per-turn seal picks the owed session up
                # on its next pass, so this signal is not lost.
                self._history_owed = session
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            log.debug("history: session %s outgrew its seal off the event loop; "
                      "the region keeps its padding until the next turn", session)
            return
        if self.config.history_layout == LAYOUT_PER_TURN:
            # Task 14 Part E.2: under `per_turn` this signal is the race's
            # fallback -- a turn arrived before the seal its predecessor owed
            # had finished -- so it takes the per-turn path, unthrottled, and
            # checks the ceiling on the way out.
            # TASK 96 B lever (b): ENTRY POINT TWO OF TWO. See
            # `_schedule_per_turn_seal`; both gates or neither.
            #: BRIEF 904 RIDER: this seal is a prompt build's "outgrew", not a
            #: reply landing, so it does not take the landed warm (900/900b);
            #: it warms as a reseal did before 900.
            if self._defer_per_turn_seal(session, landed=False):
                return
            self._history_task = loop.create_task(
                self.per_turn_seal(session, landed=False), name="history-per-turn")
            return
        self._history_task = loop.create_task(
            self.reseal_history(session), name="history-reseal")

    # ------------------------------------------------- task 14 Part E.2
    def _arm_per_turn_seal(self) -> None:
        """`per_turn`: seal after every terminal turn, driven by the store.

        The layout needs one event this process did not have -- "a turn became
        terminal" -- and the only honest source of it is the write itself:
        `RunEngine._finalize` appends the assistant `turns` row, and
        `Store.register_view_hook` (contract rule 4) fires after that write has
        committed, with its exceptions logged and swallowed so a hook can never
        cost a turn. Nothing else in this process registers one.

        Why not `ContextAssembler.build`'s reseed signal, which the
        `spend_down` layout uses: `build` runs *while* a turn's prompt is being
        assembled, so a seal driven from it is always one turn late -- the
        request has already been built on the region with the open block in it,
        which is precisely the cost `per_turn` exists to remove.
        """
        try:
            self._history_loop = asyncio.get_running_loop()
        except RuntimeError:  # pragma: no cover - start() is always awaited
            self._history_loop = None
            log.warning("history: per-turn sealing needs a running loop; "
                        "the region falls back to sealing when it outgrows its padding")
            return
        try:
            self.store.register_view_hook(
                "history-per-turn", self._on_turn_row, tables=("turns",))
        except Exception:  # noqa: BLE001 - a hook that will not register is not a failed start
            log.exception("history: the per-turn seal hook could not be registered")
            return
        log.info("history: per-turn sealing armed (layout=%s, ceiling %s turn(s))",
                 self.config.history_layout, self.config.history_max_blocks)

    def _on_turn_row(self, table: str, key: Any = None) -> None:
        """A `turns` row landed. If it is a reply, seal that session's region.

        Runs inside the store write's caller, which may be a worker thread, so
        the only thing it does on this side is one indexed read and a
        `call_soon_threadsafe`. Never raises: `Store._fire_view_hooks` logs and
        swallows, but a hook that throws on every turn is still noise.
        """
        if self._stopped or self._history_loop is None or self.store is None:
            return
        try:
            rows = self.store.query("turns", order="id desc", limit=1)
        except Exception:  # noqa: BLE001 - a store hiccup is not a lost turn
            return
        row = rows[0] if rows else None
        if row and row.get("role") == "user" and row.get("source") == "overheard":
            self._on_overheard_row(row)
            return
        # The user row of the same run is written first and is not terminal;
        # the assistant row is what `_finalize` writes, silence included.
        if not row or row.get("role") != "assistant":
            return
        session = str(row.get("session_id") or "")
        if not session:
            return
        self._overheard_open.pop(session, None)
        #: BRIEF 949 (design 3.3 (3)): THE EXCHANGE CLOSED: his reply's line is
        #: voiced (`audio.end` wrote `spoken`), so the miner reads it now
        #: (`MindLoop.taste_at_close`, `BRAIN_MIND_TASTE_AT_CLOSE`). Before
        #: 900b's check: a NULL row now `spoken` renders the same bytes and
        #: is returned there, and this is the write that matters here.
        self._taste_close_on(row, session)
        #: BRIEF 900b: THE SAME ROW AGAIN IS NOT A REPLY LANDING. The reply's
        #: `audio.end` writes its `speech_outcome` (`Store.set_speech_outcome`),
        #: which fires this hook on the row already sealed and warmed at its
        #: terminal; that second seal's warm went out at the last audio chunk
        #: and his next turn aborted and dropped it (live 12-08 21:52-21:54Z).
        #: Taken again only when the mark changed how the line renders (a
        #: provisional `silent` now `spoken`, a `cut`): those bytes are new.
        with contextlib.suppress(TypeError, ValueError):
            row_id = int(row.get("id") or 0)
            said = self._said_key(row)
            if row_id and self._landed_said.get(session) == (row_id, said):
                return
            self._landed_said[session] = (row_id, said)
        with contextlib.suppress(TypeError, ValueError):
            self._landed_heads[session] = max(self._landed_heads.get(session, 0),
                                              int(row.get("id") or 0))
        try:
            self._history_loop.call_soon_threadsafe(self._schedule_per_turn_seal, session)
        except RuntimeError:  # pragma: no cover - the loop closed under us
            return

    def _taste_close_on(self, row: Mapping[str, Any], session: str) -> bool:
        """BRIEF 949: hand a voiced reply row of the mind's session to the
        miner at the exchange's close, on the loop. Reads nothing (invariant
        22: this hook runs on whoever wrote). Never raises."""
        mind = self.mind
        try:
            if (mind is None or self._history_loop is None
                    or str(row.get("speech_outcome") or "") != "spoken"
                    or session != str(getattr(getattr(mind, "config", None), "session_id",
                                              ""))
                    or not callable(getattr(mind, "taste_at_close", None))):
                return False
            self._history_loop.call_soon_threadsafe(mind.taste_at_close)
            return True
        except Exception:  # noqa: BLE001 - a close never costs the turn
            return False

    @staticmethod
    def _said_key(row: Mapping[str, Any]) -> tuple[bool, bool]:
        """BRIEF 900b: what of a reply row's outcome changes its history line
        (`history.said_line`): left out (`silent`, `cancelled`) or cut. NULL
        and `spoken` render the same words."""
        from .context.history import UNDELIVERED_OUTCOMES

        outcome = str(row.get("speech_outcome") or "")
        return (outcome in UNDELIVERED_OUTCOMES, outcome == "cut")

    def _on_overheard_row(self, row: dict[str, Any]) -> None:
        """BRIEF 531: seal the region once a block of overheard lines is open.

        An overheard row ends no run, so the reply-driven seal above never
        took it, and while he was away the music's lines piled up open
        between the last seal and the tail: his arrival prefilled them all
        (step 0: 0.650 to 0.924 cached, each `cached_tokens` exactly the last
        seal's prefix). Summed in the region's words and sealed a block at a
        time -- a seal per line would pad a block per line toward the
        ceiling -- so the open span a turn meets stays under one block, as
        the per-turn seal keeps it for his own turns.
        """
        session = str(row.get("session_id") or "")
        assembler = self.assembler
        if not session or assembler is None:
            return
        from .context.history import WORDS_PER_TOKEN, overheard_line_words

        total = self._overheard_open.get(session, 0) + overheard_line_words(row)
        if total < int(max(1, int(getattr(assembler, "block", 0) or 0)) * WORDS_PER_TOKEN):
            self._overheard_open[session] = total
            return
        self._overheard_open.pop(session, None)
        try:
            self._history_loop.call_soon_threadsafe(self._schedule_per_turn_seal, session)
        except RuntimeError:  # pragma: no cover - the loop closed under us
            return

    def _schedule_per_turn_seal(self, session_id: str) -> None:
        """One seal task at a time; a turn that lands during one is owed."""
        if self._stopped or self.assembler is None or self.aligned is None:
            return
        if not self.config.history or self.config.history_layout != LAYOUT_PER_TURN:
            return
        if self._history_busy():
            # The running task re-reads the region when it is done, so the
            # only thing that can be lost is the *session*: remember it.
            self._history_owed = session_id
            return
        # TASK 96 B lever (b): ENTRY POINT ONE OF TWO. `_on_history_reseed`
        # creates the same task and must carry the same gate -- a knob on one
        # leaves the other firing mid-reply (results 96 B section 5b).
        if self._defer_per_turn_seal(session_id):
            return
        self._history_owed = None
        self._history_task = self._history_loop.create_task(
            self.per_turn_seal(session_id), name="history-per-turn")

    def _start_per_turn_seal(self, session_id: str, *, landed: bool = True) -> None:
        """Create the seal task, with no deferral question asked.

        The release and the backstop both land here: by the time either runs
        the decision to defer has already been taken and spent, and asking the
        valve again would defer the seal a second time behind the NEXT reply.
        """
        if self._stopped or self.assembler is None or self.aligned is None:
            return
        if self._history_busy():
            self._history_owed = session_id
            return
        self._history_owed = None
        self._history_task = self._history_loop.create_task(
            self.per_turn_seal(session_id, landed=landed), name="history-per-turn")

    def _history_busy(self) -> bool:
        """Is a seal task running that a new reply must be owed to?

        BRIEF 900: not when that task is only awaiting the warm a landed reply
        started (`warm_landed`). A reply landing then was owed to a loop that
        had already finished its passes, and nobody ran it until the next
        reply; now its seal starts beside the waiting task, and its warm
        supersedes the one that task awaits.
        """
        task = self._history_task
        if task is None or task.done():
            return False
        return task is not self._history_warming

    def _lands_at_once(self, session_id: str) -> bool:
        """BRIEF 900: does a reply landing on this session start its warm at
        once (`warm_landed`)? Every session whose prompt holds the tail: his
        replies and the robot's unprompted lines alike. NOT the inner voice
        (`NO_TAIL_SESSIONS`): its rows are not in his prompt, so its warm
        covers none of his next turn's bytes, and 665 measured its bursts
        evicting his prefix; its seal keeps the deferred warm."""
        from .context.history import NO_TAIL_SESSIONS

        return bool(session_id) and session_id not in NO_TAIL_SESSIONS

    def _landed_key(self, session_id: str) -> tuple[str, int]:
        """The head a landed warm covers: the session and the last `turns` row
        it carries -- the last reply landed (`_landed_heads`) or the region's
        own `last_row_id`, whichever is later. Read from memory, never the
        store (the loop reads no store, 490)."""
        region = (self.assembler.histories.get(session_id)
                  if self.assembler is not None else None)
        return (session_id, max(int(getattr(region, "last_row_id", 0) or 0),
                                int(self._landed_heads.get(session_id, 0))))

    def landed_warm_in_flight(self, session_id: str | None = None) -> Any:
        """The landed warm in flight for `session_id` (his by default), or
        `None`. `PeriodicWarm` shares it rather than sending a second warm of
        the same rows."""
        flight = self._landed_flights.get(session_id or self.config.session_id)
        if flight is None or flight[1].done():
            return None
        return flight[1]

    async def warm_landed(self, session_id: str) -> dict[str, Any]:
        """BRIEF 900: the warm that covers a reply just landed, started NOW.

        Read 899: on 353 of 676 of his turns no warm had finished since the
        last reply, and the history rows past the cached head cost a mean 278
        uncached tokens against 34. The warm waited for the reply's last
        audio chunk (`_defer_warm`) and his next turn dropped it. This one is
        `audio_ok` (665's reading: the voice is on gx10-2 and shares nothing
        with Tier A), so it runs as ambient work while the reply still
        speaks, and his next turn aborts it exactly as before
        (`RunEngine.submit` -> `abort_ambient`; `voice_admission.run_warm`).
        No timer.

        One in flight per session, keyed on the head it covers
        (`_landed_key`): the same head shares the warm in flight; a newer
        head cancels the older one (its rows are a prefix of the newer
        head's, so one warm of the later head covers both) and starts its
        own. The superseded caller gets `superseded: True`, never an error.
        """
        key = self._landed_key(session_id)
        flight = self._landed_flights.get(session_id)
        task = None
        if flight is not None and not flight[1].done():
            if key[1] <= flight[0][1]:
                task = flight[1]
                self.landed_warms["shared"] += 1
            else:
                flight[1].cancel()
                self.landed_warms["superseded"] += 1
        if task is None:
            task = asyncio.get_running_loop().create_task(
                self.warm_prefix(session_id, repeat=True, audio_ok=True),
                name="prefix-warm-landed")
            self._landed_flights[session_id] = (key, task)
            self.landed_warms["started"] += 1
            task.add_done_callback(
                lambda t, s=session_id: self._landed_done(s, t))
        me = asyncio.current_task()
        if me is not None and me is self._history_task:
            self._history_warming = me
        try:
            return await asyncio.shield(task)
        except asyncio.CancelledError:
            if task.cancelled() and not (me is not None and me.cancelling()):
                return {"ran": False, "ok": False, "session": session_id,
                        "superseded": True,
                        "reason": "a newer reply landed; its warm covers these rows"}
            raise
        finally:
            if self._history_warming is me:
                self._history_warming = None

    def _landed_done(self, session_id: str, task: Any) -> None:
        """A landed warm ended: clear its flight if it is still the one."""
        flight = self._landed_flights.get(session_id)
        if flight is not None and flight[1] is task:
            self._landed_flights.pop(session_id, None)
        if not task.cancelled():
            task.exception()  # retrieved: `warm_prefix` raises nothing else

    async def _tail_ahead(self, session_id: str) -> Any:
        """BRIEF 798 (4): the session tail's hold (`ContextAssembler.read_tail`)
        read on a worker thread, as a context for the synchronous refresh or
        build that follows on the loop (`tail_held`): `hold_tail` takes it and
        reads nothing there. A null context for an assembler without it."""
        held_of = getattr(self.assembler, "tail_held", None)
        read = getattr(self.assembler, "read_tail", None)
        if not callable(held_of) or not callable(read) or not session_id:
            return contextlib.nullcontext()
        try:
            held = await asyncio.to_thread(read, session_id)
        except Exception:  # noqa: BLE001 - an unread tail is a hold kept
            held = None
        return held_of(held)

    async def per_turn_seal(self, session_id: str, *, landed: bool = True) -> dict[str, Any]:
        """Seal the region to the next boundary, warm it, summarise at the top.

        The whole of the `per_turn` layout's runtime, in order: re-pad (never
        throttled -- a per-turn seal that waited a 30 s window would leave the
        open block in the prompt for every turn inside it), re-warm the block
        it just added in the background, and, if the region has reached its
        ceiling, ask Tier A for the summary that replaces the sealed blocks.

        Bounded at three passes: a turn that lands while this is running is
        picked up by the loop rather than by another task, and a region that
        somehow never settles gives up rather than spinning.

        BRIEF 904 RIDER: `landed` False is a seal no reply caused (a prompt
        build's "outgrew", `_on_history_reseed`): it never takes the landed
        warm (`warm_landed`) and warms as a reseal did before 900. Live, 6 of
        9 landed-path warms in an hour came from such seals.
        """
        result: dict[str, Any] = {"ran": False, "session": session_id, "passes": 0}
        #: BRIEF 900: was this the seal task when it began? A newer reply's
        #: seal may start beside it while it awaits a landed warm
        #: (`_history_busy`); from then the newer task owns the session.
        mine = asyncio.current_task()
        mine = mine if mine is not None and mine is self._history_task else None
        his_turn_came = False
        for _ in range(3):
            session = self._history_owed or session_id
            self._history_owed = None
            # The reply that triggered this landed AFTER the turn's own
            # `build`, so the region has not seen it yet: read the new rows in
            # before asking whether there is anything to seal. (`spend_down`'s
            # reseal is signalled from inside `build`, which has just refreshed
            # it, so it needs no equivalent.)
            with contextlib.suppress(Exception):
                if self.assembler is not None:
                    #: BRIEF 798 (4): the tail's hold read ahead, off the loop
                    #: (history.py `read_tail` held it 735 and 455 ms at 00:11Z).
                    with await self._tail_ahead(session):
                        self.assembler.refresh_history(session)
            sealed = await self.reseal_history(
                session, throttle=False, landed=landed and self._lands_at_once(session))
            result["passes"] += 1
            result.setdefault("seals", []).append(sealed)
            warm = sealed.get("warm") if isinstance(sealed, Mapping) else None
            if isinstance(warm, Mapping) and (
                    warm.get("superseded")
                    or (mine is not None and self._history_task is not mine)):
                #: BRIEF 900: a newer reply's seal took over; its warm covers
                #: these rows too.
                result["superseded"] = True
                return result
            if isinstance(warm, Mapping) and warm.get("aborted"):
                #: His turn aborted it: his own prefill does the work, and a
                #: second warm now would sit beside his turn.
                his_turn_came = True
            if sealed.get("ran"):
                result["ran"] = True
            region = (self.assembler.histories.get(session)
                      if self.assembler is not None else None)
            if region is not None and region.needs_summary:
                summary = await self.summarise_history(session)
                result["summary"] = summary
                if not summary.get("ok") and region.next_fold_at():
                    # Deferred (the session is still talking, or the robot is
                    # speaking) or failed (the backoff): come back to it rather
                    # than waiting for the next turn. Task 18 Part E: under
                    # silence there IS no next turn, which is exactly when the
                    # fold is owed, so this arming is the schedule the deferred
                    # fold runs on.
                    self._arm_summary_retry(
                        session, max(SUMMARY_HELD_RETRY_S,
                                     region.next_fold_at() - time.time()))
            if self._stopped or self._history_owed is None:
                break
        #: BRIEF 582: WARM THE CONVERSATION'S SHAPE. With the tail held out of
        #: the region (`BRAIN_CONVERSATION_SHAPE=messages`) a reply inside a
        #: run adds nothing to seal, so the reseal above warms nothing; the
        #: warm here carries the tail through the reply just delivered
        #: (`build(sealed_only=True)` on this shape), so the next turn's
        #: request is cached up to his new message. Repeated to stable as a
        #: reseal's warm is (brief 488): one pass does not cache the block it
        #: ends in. BRIEF 900: a reply still speaking no longer defers it to
        #: its last audio chunk; it starts at once (`warm_landed`).
        warmed = any(isinstance(s, Mapping) and "warm" in s
                     for s in result.get("seals", ()))
        #: BRIEF 583: first pad the system message so it and the tail through
        #: this reply end on a block boundary; the warm then holds every byte
        #: the next request begins with, and his turn's only new work is his
        #: message. A pad moves the system message, so it is always warmed.
        if (not self._stopped and self.config.tail_pad and self.assembler is not None
                and self._holds_tail(session_id)):
            try:
                async with self._prefix_lock:
                    result["pad"] = await asyncio.to_thread(
                        self.assembler.pad_tail, session_id, self.prefix_token_counter())
            except Exception as exc:  # noqa: BLE001 - an unpadded tail is 582's shape
                result["pad"] = {"ran": False, "error": f"{type(exc).__name__}: {exc}"}
            if result["pad"].get("ran"):
                warmed = False
        if his_turn_came:
            result["warm_skipped"] = "his turn aborted this seal's warm"
        elif (not warmed and not self._stopped and self.config.prefix_warm
                and self._holds_tail(session_id)):
            #: BRIEF 900: started at once (`warm_landed`), not at the reply's
            #: last audio chunk; one per head in flight.
            result["warm"] = (await self.warm_landed(session_id)
                              if landed and self._lands_at_once(session_id)
                              else await self.warm_prefix(session_id, repeat=True))
            if result["warm"].get("superseded"):
                result["superseded"] = True
        elif result.get("pad", {}).get("ran") and not self.config.prefix_warm:
            #: No warm will ever carry it: the pad is the turn's to send now.
            self.assembler.confirm_tail_pad(session_id)
        return result

    def _holds_tail(self, session_id: str) -> bool:
        """BRIEF 582: does this session's prompt carry a held tail?"""
        from .context.history import NO_TAIL_SESSIONS

        source = getattr(self.assembler, "history", None) if self.assembler else None
        return bool(getattr(source, "holds_tail", False)) and session_id not in NO_TAIL_SESSIONS

    async def summarise_history(self, session_id: str) -> dict[str, Any]:
        """The ceiling under `per_turn`: one summary block, written by Tier A.

        Task 14 Part E.2, and the replacement for drop-oldest. Part E.6
        measured the turn after a drop paying **8.2 s** -- a drop shifts every
        byte above it, so the whole region is re-prefilled -- and the trade
        taken here is a shorter verbatim memory instead: at the ceiling the
        sealed blocks become ONE summary block and the count restarts.

        Three properties, all of them the point:

        * **Nothing waits for it.** One `complete` on Tier A at priority 1,
          behind every spoken turn, under `BRAIN_HISTORY_SUMMARY_DEADLINE_S`,
          off the turn path entirely. `docs/rules/brain-core.md` section 11's
          "no model calls in the turn path" holds.
        * **The region stays intact until it lands.** `begin_summary` only
          claims the call; every turn in flight is served the full verbatim
          region, so there is no window in which the robot has no history.
        * **A failure keeps the region.** `fail_summary` puts it back as it
          was and the next terminal turn tries again.

        One `ledger` row per call, success or failure, `source='gateway'` and
        `event='history_summary'` -- the same source and shape the reseal row
        uses, so no migration and no new `ledger.source` value.
        """
        from .context.history import (
            HistorySummary,
            approx_region_tokens,
            summary_body,
            summary_deadline_s,
            summary_messages,
        )
        from .gateway import AmbientAborted, AmbientHeld

        result: dict[str, Any] = {"ran": False, "ok": False, "session": session_id}
        region = (self.assembler.histories.get(session_id)
                  if self.assembler is not None else None)
        if region is None or not region.needs_summary:
            result["reason"] = "there is nothing to summarise"
            return result
        if self._summary_session is not None:
            # D-D1 (c): one in flight in the process, not one per region.
            result["reason"] = f"a summary of {self._summary_session} is in flight"
            return result
        if not region.fold_ready():
            # Task 18 Part E, the task 14 ruling: the fold is background work
            # and waits for `BRAIN_HISTORY_FOLD_SILENCE_S` of session silence.
            # Nothing is claimed, no call is made, no backoff moves, and the
            # region goes on being sealed and warmed after every turn -- it
            # just runs over its ceiling meanwhile, at ~45 ms a block, until
            # the room stops or the backstop below fires.
            wait = region.defer_for_silence()
            result["reason"] = (f"the session last spoke "
                                f"{region.silent_for():.0f}s ago and the fold waits "
                                f"for {region.fold_silence_s:.0f}s of silence")
            result["deferred"] = True
            result["waiting_for_silence"] = True
            result["silent_for_s"] = (None if region.last_turn_at is None
                                      else round(region.silent_for(), 1))
            result["retry_in_s"] = round(wait, 1)
            return result
        # The other half of the ruling: at ceiling + N sealed blocks the fold
        # stops waiting, and asks the gateway for the past-prefill exemption so
        # that a voice turn cannot abort it once its first token is out. Below
        # the backstop it is abortable exactly as it was.
        exempt = bool(region.at_backstop)
        #: BRIEF 600 (planning's ruling 2(ii)): THE ONE FOLD A REPLY WAITS FOR.
        edge = self._history_at_hard_edge(session_id)
        #: BRIEF 600 (decision 216): nor while a reply is coming (598's reply
        #: hold, from the run's start to its last audio): `_speech_deferring`.
        #: The hard edge does not defer: see `_history_at_hard_edge`.
        if not edge and self._speech_deferring():
            # The yield rule, asked before the region is claimed so a deferred
            # call costs nothing at all. The gateway asks it again on the way
            # out (`ModelGateway._check_ambient_hold`), which is the check that
            # cannot be forgotten; this one is the polite version of it.
            #
            # The backstop does NOT bypass this. The hold is up from the first
            # streamed token to the last audio chunk, so a conversation always
            # leaves gaps in it -- task 14 F.6.2.3 measured nine summary calls
            # getting out under continuous speech and every one of them
            # ABORTED, not held. The abort was the binding constraint, and the
            # exemption is the thing that had to change.
            region.defer_summary()
            result["reason"] = "the robot is speaking"
            result["deferred"] = True
            return result
        text, upto, turns = region.begin_summary(self.config.history_summary_fraction)
        if exempt:
            region.note_backstop_fold()
        blocks_before = region.blocks
        max_tokens = self.config.history_summary_max_tokens
        #: BRIEF 605: the request carries the prior summary as the note the
        #: turns extend (`fold_prior`), so the deadline is sized on both.
        prior = region.fold_prior
        input_tokens = approx_region_tokens(f"{prior}\n{text}" if prior else text,
                                            region.scale)
        deadline = summary_deadline_s(
            input_tokens, max_tokens,
            floor=self.config.history_summary_deadline_s,
            per_input_token=self.config.history_summary_s_per_input,
            per_output_token=self.config.history_summary_s_per_output)
        result.update({"ran": True, "turns": turns, "blocks_before": blocks_before,
                       "upto_row_id": upto, "input_chars": len(text),
                       "input_tokens": input_tokens, "deadline_s": round(deadline, 1),
                       "kept": len(region.entries) - turns,
                       # Task 18 Part E: which branch of the ruling ran this.
                       "backstop": exempt, "exempt": exempt,
                       "silent_for_s": (None if region.last_turn_at is None
                                        else round(region.silent_for(), 1))})
        self._summary_session = session_id
        if edge:
            result["hard_edge"] = True
            self._edge_fold = (session_id, asyncio.Event())
            log.info("history: session %s is at the context's hard edge (%s tokens); its "
                     "fold runs now and its next turn waits for it", session_id,
                     self._tier_a_max_model_len)
        t0 = time.monotonic()
        usage: Any = None
        error: str | None = None
        chars = 0
        try:
            #: BRIEF 600 (decision 216): the fold is deferrable work, in a scope
            #: of its own. A reply that becomes certain aborts it in flight
            #: (`ModelGateway.abort_deferrable`, from `RunEngine._reply_coming`),
            #: PAST ITS PREFILL OR NOT: the backstop's exemption is the voice
            #: admission's (`abort_ambient`), and three backstop folds since
            #: 11-09 ran on 3.0 to 11.1 s into five of his replies. The abort is
            #: the deferral below: the region kept whole, no backoff, the fold
            #: due again by its own retry.
            from .gateway import deferrable as _deferrable

            #: BRIEF 600 (planning's ruling 2(ii)): at the hard edge the fold
            #: is outside every scope and at the turn's priority: no reply
            #: aborts or holds it, because without it the next turn fails.
            tier = self._fold_tier(edge)
            with (contextlib.nullcontext() if edge
                  else _deferrable.deferrable("history_summary", nested=True)) as scope:
                #: BRIEF 602: a Tier B fold is also stopped at his speech onset
                #: (`_on_speech_onset`), not only when the reply is certain.
                self._fold_scope = scope if tier == "b" else None
                try:
                    completion = await self._summary_completion(
                        # Task 14 Part F.6: the region's own robot label, so the
                        # recap is asked for in the first person as the robot.
                        #: BRIEF 605: the new turns are what it is asked
                        #: about; the prior summary is the note they extend.
                        messages=summary_messages(text, robot=region.robot_label,
                                                  prior=prior),
                        max_tokens=max_tokens, deadline=deadline,
                        session_id=session_id, exempt=exempt,
                        priority=0 if edge else 1, tier=tier)
                finally:
                    self._fold_scope = None
            #: BRIEF 604: AN ABORTED FOLD WRITES NOTHING. An abort that lands
            #: after the last token and before the stream has closed takes the
            #: call from the scope (`DeferrableScope.lost`: a reply coming, or
            #: his speech onset) without the stream raising, and the text is
            #: whole. It is still the abort's: the deferral below, the region
            #: as it was.
            lost = list(getattr(scope, "lost", ()) or ())
            if lost:
                raise AmbientAborted(
                    f"tier {tier}: history_summary was {AmbientAborted.REASON} "
                    f"({', '.join(lost)}) before it was installed",
                    tier=tier, priority=0 if edge else 1, consumer="history_summary")
            usage = completion.usage
            # A reply cut at `max_tokens` ends mid-sentence; drop that line
            # rather than put half a sentence in the system prompt.
            #: BRIEF 615: and keeps its first `SUMMARY_LINES` lines, the
            #: figure the request states (read at call time).
            body = summary_body(completion.text or "",
                                drop_partial=completion.finish_reason == "length",
                                lines=_history_mod.SUMMARY_LINES)
            #: BRIEF 604: A FOLD CARRIES THE TURNS IT FOLDS. An output not
            #: made from the turns it replaces -- the prior summary handed
            #: back unchanged, as Tier A did five times on 11-23 -- is not
            #: written, and the turns stay in the region for the next seal to
            #: fold again (`SessionHistory.refuse_summary`).
            refused = region.summary_refusal(body, upto)
            if refused is not None and edge:
                #: BRIEF 605: AT THE HARD EDGE A REFUSED FOLD'S TURNS LEAVE THE
                #: PROMPT'S HISTORY UNSUMMARISED -- A CORRECTNESS BOUND, NOT A
                #: TUNING ONE. Here the next request cannot be made until the
                #: region is smaller (`_history_at_hard_edge`: the last prompt
                #: plus the reply cap reaches `max_model_len`), and an echo here
                #: would have no end: so the oldest turns, the ones this fold
                #: was given, go from the region without a summary, the rows
                #: whole and recall reaching them, and the reply is made. The
                #: only place a turn is dropped unsummarised; one WARNING.
                dropped = region.drop_unsummarised(upto)
                error = f"refused: {refused}"
                result.update({"refused": refused, "dropped_unsummarised": dropped,
                               "finish_reason": completion.finish_reason})
                log.warning("history: the fold of session %s at the context's hard edge "
                            "was refused (%s); %d turn(s) left the prompt's history "
                            "unsummarised so the reply can be made (their rows are whole "
                            "and recall reaches them)", session_id, refused, dropped)
            elif refused is not None:
                region.refuse_summary()
                error = f"refused: {refused}"
                result.update({"refused": refused,
                               "finish_reason": completion.finish_reason})
                log.info("history: the fold of session %s was not written (%s); its %d "
                         "turn(s) stay in the region and the next seal folds them "
                         "from the new turns alone", session_id, refused, turns)
            else:
                folded = region.install_summary(body, upto)
                if not folded:
                    raise RuntimeError("the summary came back empty")
                chars = len(region.summary)
                result.update({"ok": True, "folded": folded, "chars": chars,
                               "finish_reason": completion.finish_reason})
                self._persist_summary(region)
        except asyncio.CancelledError:
            region.fail_summary()
            raise
        except AmbientAborted as exc:
            # Task 14 Part F.6, the yield rule's second half. A person spoke
            # while this call was decoding and the turn path took the engine
            # slot back. Like a deferral and unlike a failure: the region is
            # untouched, the backoff is untouched, and the retry is armed for
            # a few seconds' time -- by which point the hold is normally down
            # (it releases on the last audio chunk) and, if it is not, the
            # deferral arms it once more. One retry each time, never a loop.
            region.defer_summary()
            result["reason"] = str(exc)
            result["deferred"] = True
            result["aborted"] = True
            log.info("history: the summary of session %s was %s (%s)",
                     session_id, AmbientAborted.REASON, exc)
            self._summary_session = None
            return result
        except AmbientHeld as exc:
            # The gateway's structural check won the race with the one above:
            # a reply started between them. Not a failure, and no backoff.
            region.defer_summary()
            result["reason"] = str(exc)
            result["deferred"] = True
            self._summary_session = None
            return result
        except Exception as exc:  # noqa: BLE001 - a failed summary is not a failed brain
            wait = region.fail_summary()
            error = f"{type(exc).__name__}: {exc}"
            result["error"] = error
            result["retry_in_s"] = wait
            log.warning("history: the summary of session %s failed (%s); the region "
                        "keeps its %d turn(s) and the next attempt is in %.0f s",
                        session_id, exc, turns, wait)
        finally:
            self._summary_session = None
            if edge and self._edge_fold is not None:
                self._edge_fold[1].set()
                self._edge_fold = None
        ms = int((time.monotonic() - t0) * 1000)
        result["ms"] = ms
        record = HistorySummary(
            session_id=session_id, turns=turns, blocks_before=blocks_before,
            prompt_tokens=getattr(usage, "prompt_tokens", None),
            cached_tokens=getattr(usage, "cached_tokens", None),
            completion_tokens=getattr(usage, "completion_tokens", None),
            chars=chars, ms=ms, ok=error is None, error=error, at=time.time(),
            input_tokens=input_tokens, deadline_s=round(deadline, 1),
            kept=len(region.entries) if error is None else 0,
        )
        self.history_summary = record.as_dict()
        self._record_history_row(record)
        if error is None:
            log.info("history: session %s summarised -- the oldest %d of %d turn(s) in "
                     "%d block(s) -> one block of %d char(s), %s prompt / %s completion "
                     "token(s), %d ms of a %.0f s deadline; it wrote: %s",
                     session_id, turns, turns + len(region.entries), blocks_before, chars,
                     record.prompt_tokens, record.completion_tokens, ms, deadline,
                     region.summary[:300].replace("\n", " | "))
            # The region's first bytes have changed, so nothing of it is cached
            # any more: re-seal and re-warm before the next turn arrives.
            result["reseal"] = await self.reseal_history(session_id, throttle=False)
        elif result.get("dropped_unsummarised"):
            #: BRIEF 605: the hard edge's drop moved the region's first bytes too.
            result["reseal"] = await self.reseal_history(session_id, throttle=False)
        return result

    def _build_exchange_appraisal(self) -> Any:
        """BRIEF 628: the exchange appraisal, wired to the engine's reply
        terminal, or None in a brain without a mind (the mood is the mind's).
        Its hold is `_speech_hold`, late-bound: the scheduler's is built at
        the lifespan, after this."""
        if self.mind is None or self.engine is None:
            return None
        from mind.common import DEFAULT_TZ

        from .mind_loop.exchange_appraisal import ExchangeAppraiser

        cfg = getattr(self.mind, "config", None)
        appraiser = ExchangeAppraiser(
            self.store, self.gateway, hold=self._speech_hold,
            now=getattr(self.mind, "now", time.time),
            tz=str(getattr(cfg, "tz", "") or DEFAULT_TZ),
            session_id=str(getattr(cfg, "session_id", "") or "reachy"))
        self.engine.exchange_done = appraiser.exchange
        return appraiser

    def _build_curiosity_answers(self) -> Any:
        """BRIEF 638: the answer judgement, on the same reply terminal as 628's
        appraisal (`exchange_done` calls both, the appraisal first), or None
        in a brain without a mind. Its one-time pass starts in `_lifespan`."""
        if self.mind is None or self.engine is None:
            return None
        from .mind_loop.curiosity_answers import AnswerJudge

        cfg = getattr(self.mind, "config", None)
        judge = AnswerJudge(
            self.store, self.gateway, hold=self._speech_hold,
            now=getattr(self.mind, "now", time.time),
            session_id=str(getattr(cfg, "session_id", "") or "reachy"))
        #: BRIEF 750: the follower's note rides this judgement where it runs;
        #: an overheard utterance gets the follower's own call.
        from .social.thread_note import Follower, agenda_due_on
        from .tools import ToolContext

        engine = self.engine
        store = self.store

        async def owed_lookup(name: str, arguments_json: str) -> Any:
            """BRIEF 755 (b): an owed lookup, through the registry's own tool,
            read-only, under no run."""
            tools = getattr(engine, "tools", None)
            if tools is None:
                return None
            return await tools.execute(name, arguments_json, ToolContext(
                store=store, gateway=self.gateway, session_id=judge.session_id, run_id="",
                read_only=True, turn_source="voice"))

        follower = Follower(self.store, self.gateway, hold=self._speech_hold,
                            now=getattr(self.mind, "now", time.time),
                            session_id=judge.session_id,
                            due_tell=lambda on: agenda_due_on(store, on),
                            execute=owed_lookup)
        judge.follower = follower
        self.thread_follower = follower
        self.engine.utterance_heard = follower.overheard
        hooks = [h for h in (self.engine.exchange_done, judge.exchange) if h is not None]

        def exchange_done(**exchange: Any) -> None:
            for hook in hooks:
                try:
                    hook(**exchange)
                except Exception:  # noqa: BLE001 - one consumer never costs the other
                    log.exception("the exchange could not be handed to %r", hook)

        self.engine.exchange_done = exchange_done
        return judge

    def _build_late_context(self) -> Any:
        """BRIEF 645: the early judgement, the lookups and the holding place
        (`turn.late_context.LateContext`), handed to the engine; None in a
        brain with no engine."""
        if self.engine is None:
            return None
        from .turn.late_context import LateContext

        late = LateContext(self.gateway)
        self.engine.late_context = late
        #: BRIEF 799 (decision 352): the warm memory legs, started on his
        #: stable partial with no Tier B call in front; what they find in
        #: hand at the first request joins it. Kept warm by `keep` (started
        #: with the loop, `start`), refreshed on write by the store's hooks.
        self.warm_memory = self._build_warm_memory(late)
        #: BRIEF 673: clause 0's voice request makes the judgement and every
        #: other yielding Tier B call wait for its first byte, then go again.
        #: Keyed, so the brain built last is the one listening.
        TIER_B_YIELD.listen(late.yield_to_voice, key="late_context")
        #: BRIEF 749: the console's `voice.tier_b`, as it stands at start.
        try:
            from .gateway_voice.tier_b_yield import MODE_KNOB, set_mode

            row = self.store.get("knobs", MODE_KNOB) if self.store is not None else None
            if isinstance(row, dict) and row.get("value") is not None:
                set_mode(row.get("value"))
        except Exception:  # noqa: BLE001 - unread is the default, share
            log.warning("voice: the voice.tier_b knob was not read", exc_info=True)
        gateway_yield = getattr(self.gateway, "yield_to_voice", None)
        if callable(gateway_yield):
            TIER_B_YIELD.listen(gateway_yield, key="gateway")
        return late

    def _build_warm_memory(self, late: Any) -> Any:
        """BRIEF 799: `context.warm_memory.WarmMemory` on this brain's store,
        its hooks attached, and `late.memory_legs`. None with no store.
        BRIEF 799b: it keeps quick recall's turn matrix too."""
        if self.store is None:
            return None
        try:
            from .context.warm_memory import MemoryLegs, WarmMemory
            from .tools.config import DEFAULT_MEMORY_LEDGER_SOURCE

            source = str(getattr(getattr(self.config, "tools", None),
                                 "memory_ledger_source", "") or DEFAULT_MEMORY_LEDGER_SOURCE)
            from mind.reach import TurnWords

            from .mind_loop.line_repeat import AgendaLines, hold

            #: BRIEF 854: the open agenda items' line vectors, held warm by
            #: the same keeper and handed to 697c's repeat check.
            agenda = AgendaLines(self.store)
            hold(agenda)
            #: BRIEF 816: reach's words per turn id, kept warm beside it.
            warm = WarmMemory(self.store, moments_source=source,
                              turns=getattr(self, "turn_matrix", None),
                              turn_words=TurnWords(self.store), agenda=agenda)
            warm.attach()
            late.memory_legs = MemoryLegs(warm, self.gateway, store=self.store)
            return warm
        except Exception:  # noqa: BLE001 - no warm legs is the turn as before
            log.warning("warm memory: not built", exc_info=True)
            return None

    def _wire_late_react(self, social_store: Any) -> Any:
        """BRIEF 756: 751's slim pass hands its act to `LateContext.reacted`;
        here that is `social.react.late_sink` over one `Reactor` on the social
        moment task (the one decider's path) and answerer, read against the
        scene row. None when any part is absent (nobody performs it)."""
        late = getattr(self, "late_context", None)
        task = getattr(self, "social_moment_task", None)
        answerer = getattr(self, "social_answerer", None)
        if late is None or task is None or answerer is None:
            return None
        from .social import react, rows

        def scene() -> dict[str, Any]:
            got = social_store.get("state", rows.SCENE_STATE)
            payload = (got or {}).get("json")
            return payload if isinstance(payload, dict) else {}

        def present() -> list[str]:
            return [str(p["who"]) for p in (scene().get("people") or ())
                    if isinstance(p, dict) and p.get("who")]

        reactor = react.Reactor(task, answerer, present=present)
        late.reacted = react.late_sink(reactor, scene)
        return reactor

    def _build_asked_again(self) -> Any:
        """BRIEF 727 (b): the opening-question check
        (`turn.asked_again.Checker`) on 707's embedder, handed to the engine;
        None in a brain with no engine or no embedder."""
        embed = getattr(self.gateway, "embed", None)
        if self.engine is None or embed is None:
            return None
        from .turn.asked_again import Checker

        checker = Checker(self.store, embed, tz=getattr(self.assembler, "tz", None))
        self.engine.asked_again = checker
        return checker

    def _build_afterthought(self) -> Any:
        """BRIEF 646: the afterthought check (`turn.afterthought.Afterthought`)
        on 645's holding place, FIRST on the reply terminal's chain (it is
        time-bound; the appraisal waits for it), stopped by another reply
        coming (`RunEngine.afterthought`) and by his onset. None in a brain
        without a mind (the agenda is the mind's) or an engine."""
        if self.mind is None or self.engine is None:
            return None
        from .turn.afterthought import Afterthought

        cfg = getattr(self.mind, "config", None)

        def resting() -> bool:
            gates = getattr(self, "gates", None)
            return bool(gates is not None and gates.rest.quiet)

        after = Afterthought(
            self.store, self.gateway, getattr(self, "late_context", None),
            hold=self._speech_hold, resting=resting,
            now=getattr(self.mind, "now", time.time),
            session_id=str(getattr(cfg, "session_id", "") or "reachy"))
        self.engine.afterthought = after
        appraiser = getattr(self, "exchange_appraisal", None)
        if appraiser is not None:
            appraiser.ahead = after.ahead
        hooks = [h for h in (after.exchange, self.engine.exchange_done) if h is not None]
        engine = self.engine

        def speaking(session_id: str) -> bool:
            progress = getattr(engine, "speech_progress", None)
            return callable(progress) and progress(session_id) is not None

        #: 675b part 4 (under 673's hub): the chain starts at the reply's last
        #: chunk when a socket speaks it, at text-final when none does.
        self.engine.exchange_done = exchange_chain(hooks, afterthought=after.exchange,
                                                   speaking=speaking)
        return after

    def _on_speech_onset(self) -> None:
        """BRIEF 602 (decision 216): HIS SPEECH ONSET STOPS A TIER B FOLD UNDER
        WAY. The fold on Tier B shares gx10-2's GPU with his STT, and STT is on
        the reply's path, so it is aborted at his first voiced frame
        (`OnsetWriter.on_onset`) as well as when the reply becomes certain
        (`abort_deferrable`): past its prefill or not, as that abort is. The
        loss is the scope's, so `summarise_history` takes it as a deferral --
        the region whole, no backoff -- and the per-turn seal at the reply's
        last audio starts it again. A fold does not START while he is speaking
        (`_speech_deferring`: his onset is the admission half of the hold).
        Synchronous, non-blocking, never raises.

        BRIEF 628: and the exchange appraisal's call in flight, the same way
        (`ExchangeAppraiser.on_onset`); the next exchange's covers it."""
        appraiser = getattr(self, "exchange_appraisal", None)
        if appraiser is not None:
            appraiser.on_onset()
        #: BRIEF 949: and the miner at the exchange's close, while it asks.
        mind = getattr(self, "mind", None)
        if mind is not None and callable(getattr(mind, "taste_on_onset", None)):
            with contextlib.suppress(Exception):
                mind.taste_on_onset()
        #: BRIEF 645: and the early judgement and every lookup it started.
        late = getattr(self, "late_context", None)
        if late is not None:
            late.on_onset()
        #: BRIEF 646: and the afterthought's check, and an offer not yet said.
        after = getattr(self, "afterthought", None)
        if after is not None:
            after.on_onset()
        #: BRIEF 693 (b): and a remark following its audio is marked: a barge
        #: may be coming (`l4.on_onset`); its outcome is the speech outcome's.
        from .social import l4 as social_l4

        social_l4.on_onset()
        #: BRIEF 670: and a continuation under way (a promise's, an undone
        #: act's follow-up); what it already said stands.
        engine = getattr(self, "engine", None)
        if engine is not None and callable(getattr(engine, "on_onset", None)):
            engine.on_onset()
        #: 675b part 4: an exchange still waiting for its reply's last chunk
        #: starts now, without its afterthought.
        TIER_B_YIELD.on_onset()
        #: BRIEF 638: and the answer judgement's, asked again after.
        judge = getattr(self, "curiosity_answers", None)
        if judge is not None:
            judge.on_onset()
        #: BRIEF 750: the follower's own call stops, and the note is frozen
        #: for his turn -- after the chain release above, whose exchange
        #: spends the previous freeze.
        follower = getattr(self, "thread_follower", None)
        if follower is not None:
            follower.on_onset()
        scope = self._fold_scope
        if scope is None:
            return
        stopped: list[str] = []
        for call in list(getattr(scope, "calls", ()) or ()):
            try:
                if call.abort("speech onset", force=True):
                    consumer = str(getattr(call, "consumer", "") or "history_summary")
                    stopped.append(consumer)
                    scope.lost.append(consumer)
            except Exception:  # noqa: BLE001 - an abort never breaks an onset
                log.debug("history: the fold's onset abort failed", exc_info=True)
        counts = getattr(self.gateway, "ambient_aborts", None)
        for consumer in stopped:
            if isinstance(counts, dict):
                counts[consumer] = counts.get(consumer, 0) + 1
        if stopped:
            log.info("history: his speech onset stopped the Tier B fold (%s); it runs "
                     "again at the reply's last audio", ", ".join(stopped))

    def _fold_tier(self, edge: bool) -> str:
        """BRIEF 602: WHICH MODEL WRITES THE FOLD. Tier B, gx10-2's, whenever
        the brain has one; Tier A only at the hard edge or without a Tier B.

        A fold on Tier A is a fold on the reply's own model: 600 made it
        deferrable, so a reply coming aborts it, and its fixed summary decode
        (8.8 s at the median of 292 folds on gx10-1 since 11-09) outlasts the
        gap between his turns, so in a continuous conversation it was aborted
        under every reply and the region grew to the hard edge. On Tier B it
        shares nothing with the reply's decode, it is deferrable Tier B work
        under 598's hold like the mull (aborted when a reply becomes certain,
        `abort_deferrable`, so the TTS beside it is free, and at his speech
        onset, `_on_speech_onset`, so his STT is), and ten real
        histories folded there in 1.1 to 3.7 s at 68 tok/s (bench 602), which
        most gaps from a reply's last audio to his next turn hold (p10 3.6 s,
        p50 6.2 s, n=596 on gx10-1 since 11-09); the per-turn seal at that last
        audio is what starts it. Its text installs through the same
        `install_summary`, so the seal, the pad to the block edge and the warm
        after it (583) are the Tier A fold's exactly.

        At the hard edge (`_history_at_hard_edge`) the reply waits for the fold
        whatever writes it, and Tier A is the model whose context holds any
        fold input (Tier B's is 16,384 tokens; `SUMMARY_INPUT_CHARS` is 60,000
        characters): there it stays as 600 left it."""
        if edge or not str(getattr(self.config, "tier_b_url", "") or "").strip():
            return "a"
        return "b"

    def _history_at_hard_edge(self, session_id: str) -> bool:
        """BRIEF 600 (planning's ruling 2(ii)): IS THIS SESSION'S HISTORY AT THE
        CONTEXT'S HARD EDGE? A CORRECTNESS BOUND, NOT A TUNING ONE.

        Decision 216 lets no background work make a reply wait, and the fold
        is background work: a reply coming aborts it, and it is due again in
        the gaps. The one exception is the case in which the reply cannot
        happen at all without it. The session's last request carried
        `last_prompt_tokens` tokens; the next one carries at least as many plus
        the reply cap (`RunEngine.max_tokens`), and when that reaches Tier A's
        `max_model_len` the engine refuses it and the turn FAILS. Then, and only
        then, the fold is not deferrable: it runs while a reply is coming, at
        the turn's priority, aborted by nothing, and the session's next run
        waits for it (`await_history`). No timer, no count, no knob: both
        numbers are the engine's own (the boot probe's `max_model_len`, the
        last request's usage). Unknown is not at the edge."""
        limit = self._tier_a_max_model_len
        engine = self.engine
        last = (getattr(engine, "last_prompt_tokens", None) or {}).get(session_id)
        cap = getattr(engine, "max_tokens", None)
        if not limit or not last or not cap:
            return False
        try:
            return int(last) + int(cap) >= int(limit)
        except (TypeError, ValueError):
            return False

    async def await_history(self, session_id: str) -> None:
        """BRIEF 600 (planning's ruling 2(ii)): the session's next run waits for
        a fold at the hard edge in flight (`RunEngine.history_gate`), and for
        nothing else. Returns at once otherwise. The wait's bound is the
        fold's own deadline."""
        edge = self._edge_fold
        if edge is None or edge[0] != session_id:
            return
        await edge[1].wait()

    async def _summary_completion(self, *, messages: Any, max_tokens: int,
                                  deadline: float, session_id: str,
                                  exempt: bool, priority: int = 1,
                                  tier: str = "a") -> Any:
        """The summary call itself: one STREAMED request at priority 1, on the
        tier `_fold_tier` names (BRIEF 602: Tier B but at the hard edge).

        **Why it streams** (task 18 Part E). The ruling this part implements
        says the backstop fold "runs exempt from the voice abort once past its
        prefill", and on a non-streaming `complete` there is no such moment to
        observe: the first byte of the response is the whole response, so a
        call could only be declared past its prefill by a clock. The
        alternative considered was exactly that -- a proxy from the fitted
        prefill rate (`TTFT = 102.0 ms + 0.4840 ms x uncached token`,
        `docs/results/12-brain-slice-3.md`) -- and it was not taken, because
        the fit describes a request the engine has already started and says
        nothing about one queued behind another. It would have exempted calls
        that had done no work at all, which is the one case the exemption must
        not cover.

        Streaming gives the honest signal for nothing: the gateway flags the
        call past-prefill on the first delta the engine sends
        (`ModelGateway.stream_turn`), and `abort_ambient` skips a flagged call
        that asked for the exemption. Task 14 F.6.2.1 had measured that vLLM
        aborts a cancelled NON-streaming request too, so the move is not about
        whether the abort works -- it is about being able to say when the
        prefill ended. It also puts a real `ttft_ms` on every summary's ledger
        row, which the deadline model (a prefill term and a decode term) has
        never been able to check against itself.

        Everything else is unchanged: same messages, same `max_tokens`, same
        deadline, thinking off, one `model_gateway` ledger row. `stream_turn`
        yields the usage delta last and exactly once, so the counts the caller
        records are the engine's own. The one thing the stream does not carry
        is `finish_reason`; a reply that used its whole budget is what
        `drop_partial` is for, and `completion_tokens >= max_tokens` is that
        condition.
        """
        from .gateway import (
            AMBIENT_EXEMPT_TAG,
            EXEMPT_PAST_PREFILL,
            Completion,
            TurnRequest,
            Usage,
        )

        tags = {"consumer": "history_summary", "session": session_id}
        if exempt:
            tags[AMBIENT_EXEMPT_TAG] = EXEMPT_PAST_PREFILL
        req = TurnRequest(
            tier=tier,
            priority=priority,
            deadline_s=deadline,
            # Never on. A thinking summary spends the whole `max_tokens`
            # budget reasoning and returns nothing to install, and the decode
            # is the term the deadline is made of.
            thinking=False,
            messages=messages,
            max_tokens=max_tokens,
            #: BRIEF 721: the fold is filing (it was greedy, 0.0, until then).
            **_sampling_table.request_kwargs(_sampling_table.JUDGING),
            tags=tags,
        )
        parts: list[str] = []
        usage: Any = None
        async for delta in self.gateway.stream_turn(req):
            kind = getattr(delta, "kind", "")
            if kind == "text":
                parts.append(delta.text or "")
            elif kind == "usage":
                usage = delta
        completion_tokens = getattr(usage, "completion_tokens", None)
        return Completion(
            text="".join(parts),
            usage=Usage(prompt_tokens=getattr(usage, "prompt_tokens", None),
                        cached_tokens=getattr(usage, "cached_tokens", None),
                        completion_tokens=completion_tokens),
            finish_reason=("length" if completion_tokens is not None
                           and completion_tokens >= max_tokens else "stop"),
        )

    async def reseal_history(self, session_id: str, *,
                             throttle: bool = True,
                             landed: bool = False) -> dict[str, Any]:
        """Re-pad one session's history region, then re-warm. Never raises.

        The runtime half of task 13 Part E, and the third caller of the two
        steps `rebuild_prelude_and_rewarm` and `realign_and_rewarm` already
        share: pad against Tier A's own count, then spend one synthetic turn on
        the result. What is different is only what moved -- the transcript
        rather than the prelude or the tools -- and that the warm turn now
        carries the region, so the block the reseal added is cached before the
        next person speaks.

        One `ledger` row per reseal, `source='gateway'`. That is the source
        `RunEngine._record_stripped_cues` already uses for "this side of the
        process", and the store contract's `ledger.source` list has no
        `context` value to add without a migration this task does not need.

        `throttle` is task 14 Part E.2's one addition. A `per_turn` seal is
        driven by the conversation itself -- one per terminal turn, by design
        -- so `BRAIN_HISTORY_RESEAL_MIN_S` does not apply to it: a seal that
        waited a 30 s window would leave the open block in the prompt for every
        turn inside that window, which is the whole cost the layout removes. It
        still holds for `spend_down`, where a reseal is an occasional event a
        talkative minute could otherwise fire repeatedly.
        """
        result: dict[str, Any] = {"ran": False, "ok": False, "session": session_id,
                                  "throttled": throttle}
        try:
            delay = (self._history_after - time.monotonic()) if throttle else 0.0
            if delay > 0:
                result["throttled_s"] = round(delay, 3)
                await asyncio.sleep(delay)
            region = self.assembler.histories.get(session_id) if self.assembler else None
            if region is None or not region.needs_reseal:
                result["reason"] = "the region is already sealed"
                return result
            if self._realign_owed():
                # BRIEF 404, AND THE BOOT RACE OF 2026-11-08 05:32:48Z. The
                # registry has moved past the seal (11, then 15, then 23 tools
                # at boot) and a realign is pending or running; it re-seals
                # EVERY region when it settles (`_reseal_regions`). A seal now
                # would be measured with 23 tools against a base sealed with
                # 15 and refused as stale ("the aligned prefix counts 17069
                # tokens now and was sealed at 15744") -- a WARNING and a
                # swallow row for work the realign is about to do anyway.
                result["reason"] = "a realign is owed; it re-seals this region"
                result["deferred_to_realign"] = True
                return result
            result["ran"] = True
            t0 = time.monotonic()
            counter = self.prefix_token_counter()
            # Off the loop, like every other alignment: up to ten synchronous
            # POSTs while the brain is serving turns. BRIEF 404: under the
            # prefix lock, so no realign or re-seal moves the base mid-seal.
            async with self._prefix_lock:
                reseed = await asyncio.to_thread(
                    self.assembler.seal_history, session_id, counter)
            result["align_ms"] = int((time.monotonic() - t0) * 1000)
            if reseed is None:
                result["reason"] = "there was nothing to seal"
                return result
            result["reseed"] = reseed.as_dict()
            self._record_history_row(reseed)
            if self.config.prefix_warm:
                # D-E1: the session it just sealed, never `BRAIN_SESSION_ID`.
                # Everything below the new seal is already in Tier A's prefix
                # cache, so this request re-prefills the block the reseal
                # added and nothing else -- which is what the warm row's
                # `cached_tokens` is read for. BRIEF 900: a per-turn seal
                # after a landed reply warms at once (`warm_landed`).
                result["warm"] = (await self.warm_landed(session_id) if landed
                                  else await self.warm_prefix(session_id, repeat=True))
            result["ok"] = True
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - a failed reseal is not a failed brain
            result["error"] = f"{type(exc).__name__}: {exc}"
            # The countable trace. "Never raises" in the docstring above still
            # holds: this records and returns, it does not re-raise.
            self._record_swallow(SWALLOWED_SITE_HISTORY_RESEAL, exc,
                                 session_id=session_id)
            log.warning("history: the reseal failed (%s); keeping the previous seal", exc)
        finally:
            if result["ran"] and throttle:
                self._history_after = time.monotonic() + max(
                    0.0, self.config.history_reseal_min_s)
            self.history_reseed = result
        return result

    def _speech_held(self) -> bool:
        """Is the yield valve shut? Task 14 Part D.10.

        The scheduler's own hold, looked up per call and never captured: the
        summariser can run before the ASGI lifespan has built the scheduler
        (the pre-warm seal at start), and the mind's detached valve is the
        fallback for exactly that window, as `_on_speech` uses it.
        """
        hold = self._speech_hold()
        if hold is None:
            return False
        try:
            return bool(hold.held())
        except Exception:  # noqa: BLE001 - a valve that cannot be read holds nothing
            log.debug("history: the yield valve could not be read", exc_info=True)
        return False

    def _speech_deferring(self) -> bool:
        """BRIEF 600: `_speech_held`, or a reply coming (598's `deferring()`:
        the audio hold, his admission, or the reply hold). A valve with no
        `deferring` is `_speech_held`. Never raises."""
        hold = self._speech_hold()
        if hold is None:
            return False
        try:
            from .gateway_voice.tier_b_yield import sharing

            if sharing() and self._fold_tier(False) == "b":
                #: BRIEF 749: under share the Tier B fold waits for his turn
                #: only, never for the voice.
                from .scheduler.hold import his_turn

                return his_turn(hold)
            deferring = getattr(hold, "deferring", None)
            return bool(deferring() if callable(deferring) else hold.held())
        except Exception:  # noqa: BLE001 - a valve that cannot be read holds nothing
            log.debug("history: the yield valve could not be read", exc_info=True)
        return False

    def _speech_hold(self) -> Any:
        """The valve itself, for the deferral that has to wait on it.

        `_speech_held` asks it a question; the warm's deferral has to register
        for its release, so it needs the object. The same lookup order and the
        same reason: the scheduler's hold once the lifespan has built it, the
        mind's detached one before that, `None` in a brain with neither.
        """
        try:
            if self.scheduler is not None:
                self.scheduler.speech_hold.admission = self.voice_admission.busy
                return self.scheduler.speech_hold
            if self.mind is not None:
                hold = getattr(self.mind, "_hold", None)
                if hold is not None:
                    hold.admission = self.voice_admission.busy
                    return hold
        except Exception:  # noqa: BLE001 - a valve that cannot be read holds nothing
            log.debug("history: the yield valve could not be read", exc_info=True)
        return self._admission_hold

    # ------------------- the deferred warm, task 18's 2026-09-07 ruling

    def _defer_warm(self, session: str, *, seal_first: bool, repeat: bool = False) -> bool:
        """Hold this warm back until the last audio chunk. True if deferred.

        The ruling: "the speech hold defers it until the last audio chunk is
        out, and it is never issued while a reply's audio is streaming; it
        still runs before the next turn is likely, and if a turn arrives first
        the turn's own prefill does the work."

        Three properties, and each is a line here:

        * **Deferred, not skipped.** The pending record plus
          `SpeechHold.on_release` is the difference between this and the
          summariser's deferral, which waits for its own retry timer. The warm
          is owed to the block the seal just added and nothing else will pay
          it, so it is re-issued the moment the valve opens.
        * **One per session, latest wins.** `_warm_pending` is a dict keyed by
          session. A minute of talk seals the region after every turn; each
          seal owes a warm on the same prefix, and the last one covers all of
          them. The pile-up this prevents is the whole reason a deferral is
          not just a task per seal.
        * **A turn drops it.** The pending warm is registered with the gateway
          (`ModelGateway.defer_ambient`), and `abort_ambient` -- which
          `RunEngine.submit` already calls the moment a voice turn is admitted
          -- drops it. That is the ruling's "if a turn arrives first the turn's
          own prefill does the work": the person's own prompt prefills the
          prefix the warm was going to prefill, so running it afterwards would
          be pure contention for a cache that is already warm.

        Registration is `if not on_release(...)` rather than a check-then-add:
        the valve can open between asking `held()` and registering, and a
        callback added after the release fires would wait for the *next* reply.
        In that race the answer is "warm now", which is what returning False
        does.
        """
        hold = self._speech_hold()
        if hold is None:
            return False
        try:
            if not hold.held():
                return False
        except Exception:  # noqa: BLE001 - a valve that cannot be read holds nothing
            return False
        if self.voice_admission.busy():
            self.voice_admission.warm_held += 1
            if self._warm_voice_waiter is None or self._warm_voice_waiter.done():
                self._warm_voice_waiter = asyncio.create_task(self._wait_voice_warms())
        old = self._warm_pending.get(session, {})
        pending = {"session": session, "seal_first": bool(seal_first or old.get("seal_first")),
                   "repeat": bool(repeat or old.get("repeat"))}
        # `_warm_hold` is the valve the live waiter sits on. It matters at
        # start: `_speech_hold` answers the mind's detached hold until
        # `MindLoop.attach` adopts the scheduler's, and a waiter left on the
        # old object would never fire. A changed valve is re-registered.
        already = session in self._warm_pending and self._warm_hold is hold
        self._warm_pending[session] = pending
        self._warm_deferred += 1
        with contextlib.suppress(RuntimeError):
            self._warm_loop = asyncio.get_running_loop()
        armed = False
        try:
            armed = bool(hold.on_release(self._on_warm_release))
        except Exception:  # noqa: BLE001 - an old valve has no waiters
            armed = False
        if not armed and not already:
            # The valve opened between the two questions (or this hold has no
            # `on_release` at all -- a stub, an older tree). Nothing will wake
            # the pending record, so do not pretend it is deferred.
            self._warm_pending.pop(session, None)
            self._warm_deferred -= 1
            return False
        self._warm_hold = hold
        self._register_warm_drop(session)
        log.info("context: the prefix warm for session %s waits for the last "
                 "audio chunk", session)
        return True

    def _defer_per_turn_seal(self, session: str, *, landed: bool = True) -> bool:
        """Hold the per-turn `grew` seal until the speech valve releases.

        TASK 96 B lever (b). Returns True when the seal is now owed to the
        release and the caller must NOT create a task.

        **The same shape as `_defer_warm` above, deliberately and not by
        accident**: one pending record per session with latest-wins, the loop
        the deferral was taken on, registration as `if not on_release(...)`
        rather than check-then-add because the valve can open between asking
        `held()` and registering, and the same answer in that race -- "seal
        now", which is what returning False does. A second mechanism for the
        same problem is how two of them drift apart.

        **Only the per-turn entry points may ask.** `reseal_history`'s realign
        and prelude callers must never defer: their base has MOVED, and a
        delayed seal there is `StaleAlignmentError` territory
        (`assembly.py:905-925`). That is enforced by them not calling this,
        and asserted by a test that reads their source.

        **A deferral that could never resolve is not taken.** If nothing arms
        the release the pending record is dropped and False is returned, so the
        seal happens now rather than never; and a release that never comes is
        caught by the backstop.
        """
        if not self.config.history_defer_reseal:
            return False
        hold = self._speech_hold()
        if hold is None:
            return False
        try:
            if not hold.held():
                return False
        except Exception:  # noqa: BLE001 - a valve that cannot be read holds nothing
            return False
        already = session in self._seal_pending and self._seal_hold is hold
        #: BRIEF 904 RIDER: a reply's seal owed beside an "outgrew" one keeps
        #: its landed warm; an "outgrew" alone does not take it.
        was = self._seal_pending.get(session) or {}
        self._seal_pending[session] = {"session": session, "at": time.monotonic(),
                                       "landed": bool(landed or was.get("landed"))}
        self._seal_deferred += 1
        with contextlib.suppress(RuntimeError):
            self._seal_loop = asyncio.get_running_loop()
        armed = False
        try:
            armed = bool(hold.on_release(self._on_seal_release))
        except Exception:  # noqa: BLE001 - an old valve has no waiters
            armed = False
        if not armed and not already:
            self._seal_pending.pop(session, None)
            self._seal_deferred -= 1
            return False
        self._seal_hold = hold
        self._arm_seal_backstop()
        log.info("history: the per-turn seal for session %s waits for the last "
                 "audio chunk (task 96 B)", session)
        return True

    def _arm_seal_backstop(self) -> None:
        """One backstop task for however many deferrals are outstanding."""
        if self._seal_backstop_task is not None and not self._seal_backstop_task.done():
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        self._seal_backstop_task = loop.create_task(
            self._seal_backstop(), name="history-seal-backstop")

    async def _seal_backstop(self) -> None:
        """Seal anyway when no release comes, and SAY that is what happened.

        A reply can end without an `audio.end` -- a cancel, a barge, a closed
        socket -- and a deferred seal would then sit pending while the region
        grows past its boundary. This is the bound on that.

        The count is reported through `seal_deferrals()` because **a backstop
        that has never been seen to fire is not known to work**, which is the
        reader-with-no-writer family this tree keeps finding.
        """
        deadline = time.monotonic() + max(0.01, float(self._history_defer_backstop_s))
        while not self._stopped:
            await asyncio.sleep(0.05)
            if not self._seal_pending:
                return
            if time.monotonic() >= deadline:
                break
        if self._stopped or not self._seal_pending:
            return
        owed = list(self._seal_pending)
        lands = {k: bool((v or {}).get("landed", True)) for k, v in self._seal_pending.items()}
        self._seal_pending.clear()
        self._seal_backstop_fired += len(owed)
        log.warning("history: no audio release after %.1fs; the BACKSTOP is "
                    "taking the deferred seal for %s (task 96 B)",
                    self._history_defer_backstop_s, ", ".join(owed))
        for session in owed:
            self._start_per_turn_seal(session, landed=lands.get(session, True))

    def _on_seal_release(self, reason: str = "") -> None:
        """The valve let go: take the seals it was holding, once each."""
        owed = list(self._seal_pending)
        lands = {k: bool((v or {}).get("landed", True)) for k, v in self._seal_pending.items()}
        if not owed:
            return
        self._seal_pending.clear()
        self._seal_resumed += len(owed)
        log.info("history: audio released (%s); taking the deferred seal for %s",
                 reason or "release", ", ".join(owed))
        for session in owed:
            self._start_per_turn_seal(session, landed=lands.get(session, True))

    def seal_deferrals(self) -> dict[str, Any]:
        """What `/health` and the tests read: pending, and the three counts."""
        return {"pending": sorted(self._seal_pending),
                "deferred": self._seal_deferred,
                "resumed": self._seal_resumed,
                "backstop": self._seal_backstop_fired}

    async def _wait_voice_warms(self) -> None:
        # One observer regardless of reseal count. External expiry/terminal
        # flips release existing callbacks even if there was no audio reply.
        from .voice_admission import POLL_S
        while not self._stopped:
            await asyncio.sleep(POLL_S)
            hold = self._speech_hold()
            hold.held()
            if not self._warm_pending:
                return

    def _register_warm_drop(self, session: str) -> None:
        """Tell the gateway what a voice turn should drop. Never raises."""
        defer = getattr(self.gateway, "defer_ambient", None)
        if not callable(defer):
            return
        with contextlib.suppress(Exception):
            defer(f"warm:{session}",
                  lambda reason="voice", s=session: self._drop_pending_warm(s, reason),
                  tier="a", consumer="warm")

    def _drop_pending_warm(self, session: str, reason: str = "") -> None:
        """A voice turn arrived first. The turn's own prefill does the work."""
        if self._warm_pending.pop(session, None) is None:
            return
        self._warm_dropped += 1
        log.info("context: the deferred prefix warm for session %s was dropped "
                 "(%s); the turn's own prefill warms the same prefix",
                 session, reason or "voice")

    def _on_warm_release(self, why: str = "") -> None:
        """The last audio chunk went out. Hand the pending warms to the loop.

        Called from inside `SpeechHold.release`, which is on the voice
        gateway's path: nothing here awaits, allocates an engine call or
        raises. `call_soon_threadsafe` because a release can also come from the
        hold's own expiry, which is asked wherever `held()` is asked.
        """
        pending = list(self._warm_pending.values())
        self._warm_pending.clear()
        loop = self._warm_loop
        if not pending or loop is None or self._stopped:
            return
        with contextlib.suppress(RuntimeError):
            loop.call_soon_threadsafe(self._start_pending_warms, pending, why)

    def _start_pending_warms(self, pending: list[dict[str, Any]], why: str = "") -> None:
        """One task for the warms a release let go. On the loop, never nested."""
        if self._stopped or not pending:
            return
        if self._warm_resume is not None and not self._warm_resume.done():
            # A resume is already running; its own `warm_prefix` re-defers if
            # the robot has started speaking again, so the work is not lost.
            for spec in pending:
                self._warm_pending.setdefault(str(spec.get("session") or ""), spec)
            return
        loop = self._warm_loop
        if loop is None:
            return
        self._warm_resume = loop.create_task(
            self._run_pending_warms(pending, why), name="prefix-warm-deferred")

    async def _run_pending_warms(self, pending: list[dict[str, Any]],
                                 why: str = "") -> None:
        """Issue each deferred warm once, in order, after the hold released."""
        for spec in pending:
            if self._stopped:
                return
            session = str(spec.get("session") or self.config.session_id)
            undefer = getattr(self.gateway, "undefer_ambient", None)
            if callable(undefer):
                with contextlib.suppress(Exception):
                    undefer(f"warm:{session}")
            self._warm_resumed += 1
            log.info("context: the deferred prefix warm for session %s runs now "
                     "(%s)", session, why or "the audio finished")
            try:
                await self.warm_prefix(session, seal_first=bool(spec.get("seal_first")),
                                       repeat=bool(spec.get("repeat")), resumed=True)
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001 - a warm never breaks the brain
                log.debug("context: the deferred prefix warm failed", exc_info=True)

    def warm_deferrals(self) -> dict[str, Any]:
        """`/health.prefix_warm_deferrals`. Task 18's 2026-09-07 ruling.

        The evidence from outside the process that the ruling did anything:
        `deferred` counts warms the hold held back, `dropped` the ones a voice
        turn took over, `resumed` the ones a release let go, and `pending` is
        what is owed right now.
        """
        return {
            "deferred": self._warm_deferred,
            "dropped": self._warm_dropped,
            "resumed": self._warm_resumed,
            "pending": sorted(self._warm_pending),
            "priority": WARM_PRIORITY,
        }

    def _arm_summary_retry(self, session_id: str, wait: float) -> None:
        """Come back to a summary that could not be made now. Task 14 Part D.10.

        One task at a time, never on the turn path, and it re-asks every
        condition when it wakes: the region may have been summarised by a turn
        in the meantime, the robot may still be speaking (in which case the
        deferral arms it again, a few seconds later), and a stopped brain does
        nothing at all.
        """
        if self._stopped or self._history_loop is None or self.assembler is None:
            return
        if self._summary_retry is not None and not self._summary_retry.done():
            return

        async def _later() -> None:
            try:
                await asyncio.sleep(max(1.0, float(wait)))
                if self._stopped:
                    return
                region = self.assembler.histories.get(session_id) if self.assembler else None
                if region is None:
                    return
                if not region.needs_summary:
                    # Task 18 Part E. `needs_summary` is false while
                    # `summary_retry_at` is in the future, and the silence
                    # deferral sets that instant to "when the room will have
                    # been quiet long enough". Waking a moment early must not
                    # end the retry chain -- under silence there is no next
                    # terminal turn to restart it -- so a region that is still
                    # at its ceiling with a wait outstanding is re-armed.
                    left = region.next_fold_at() - time.time()
                    if (region.at_ceiling and not region.summary_in_flight
                            and left > 0):
                        self._summary_retry = None
                        self._arm_summary_retry(session_id, left + 0.25)
                    return
                result = await self.summarise_history(session_id)
                if result.get("ok"):
                    await self.reseal_history(session_id, throttle=False)
                elif result.get("deferred") or result.get("error"):
                    self._summary_retry = None
                    self._arm_summary_retry(
                        session_id,
                        max(SUMMARY_HELD_RETRY_S, region.next_fold_at() - time.time()))
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001 - a retry is never a failed brain
                log.debug("history: the summary retry failed", exc_info=True)

        self._summary_retry = self._history_loop.create_task(
            _later(), name="history-summary-retry")

    def _persist_summary(self, region: Any) -> None:
        """`state.history.summary.<session>`: the summary across a restart.

        Task 14 Part D.10, D-D1 fix (d). Part E.2 kept the summary in memory
        only, so a restart rebuilt the region from `turns`, found it over the
        ceiling and paid for the condensation again -- and on `reachy`, where
        the call never completed, it paid the failed call every ~50 s from
        every start (E.2.12.4). `HistorySource.adopt_summary` reads this row
        back before the first `turns` row and moves `last_row_id` past the
        range it covers.

        The row's shape is in `docs/contracts/store.md`. Never raises: a
        summary that cannot be persisted is still installed in the region.
        """
        from .context.history import summary_state_key

        if self.store is None or not getattr(region, "summary", ""):
            return
        record = {
            "session": region.session_id,
            "text": region.summary,
            # Task 14 Part F.6: the quoted replies ride the row, so a restart
            # keeps the robot's own examples of its own voice.
            "verbatim": list(getattr(region, "summary_verbatim", ()) or ()),
            "upto_row_id": region.summary_upto,
            "covered": region.summarised,
            "boundary_seq": region.boundary_seq,
            "chars": len(region.summary),
            "at": region.summary_at,
            "summaries": region.summaries,
        }
        try:
            self.store.set("state", summary_state_key(region.session_id),
                           {"json": record}, writer="brain.context.history")
        except Exception:  # noqa: BLE001 - the region has it either way
            log.debug("history: the summary state row could not be written",
                      exc_info=True)

    def _record_history_row(self, reseed: Any) -> None:
        """One `ledger` row per reseal or summary. Failing to record is not a
        failure."""
        if self.store is None:
            return
        try:
            self.store.append("ledger", {"source": "gateway", "json": reseed.as_dict()},
                              writer="brain.context.history")
        except Exception as exc:  # noqa: BLE001
            # The countable trace, and THIS ONE IS LOAD-BEARING BEYOND ITSELF.
            # The step-line clause landed 2026-09-28 is "a `history_reseed` row
            # present within 5 s of `brain_started`". If the reseal HAPPENS and
            # its row fails to write, the DEBUG line below hides it -- the
            # deployed brain does not emit DEBUG at all -- and that clause reads
            # ABSENT, indistinguishable from a reseal that never ran. Those two
            # want opposite repairs: one is a broken seal, the other a broken
            # store. This row is what separates them.
            #
            # THE RECURSION HAZARD, HANDLED DELIBERATELY. This site's failure
            # IS a failed ledger write, so the row reporting it goes to the
            # store that has just refused one. `_record_swallow`'s own handler
            # calls `log.error` and nothing else -- never itself, never another
            # row recorder -- so the depth is exactly two however the store
            # behaves, and a store refusing every insert costs two attempts and
            # one ERROR line rather than a stack.
            self._record_swallow(SWALLOWED_SITE_HISTORY_ROW, exc)
            log.debug("history: the reseed ledger row could not be written", exc_info=True)

    def _record_swallow(self, site: str, exc: BaseException, *,
                        session_id: str | None = None) -> None:
        """One `ledger` row per SWALLOWED exception, at the handler that
        swallowed it. `brain/row_keys.py` has the argument.

        **This method must not raise**, because it is called from inside an
        `except` block whose whole contract is that the caller never sees the
        failure. A swallow row that could take a turn down would be worse than
        the defect it records.

        **AND ITS OWN FAILURE MUST NOT VANISH INTO NOTHING**, which is the
        defect one level up. So the write is wrapped in its own handler --
        never the bare `except Exception` that motivated this -- and that
        handler logs at **ERROR** with the site name. `_record_history_row`
        above keeps its DEBUG line, which on this box is not emitted at all --
        which is precisely why that site now calls this method as well. ERROR
        is the level the first-minute WARNING/ERROR count sees, so an
        instrument that cannot write still leaves the one trace that is read.
        A brain with no store is the same case: there is no ledger to write
        to, and the log line is the only trace there can be.

        **THE DEPTH IS BOUNDED AT TWO, BY CONSTRUCTION.** One of the four
        sites (`history.reseed_row`) IS a failed ledger write, so this method
        is sometimes asked to write a row to a store that has just refused
        one. The handler below calls `log.error` and NOTHING else: it never
        calls itself, never calls `_record_history_row`, and writes no second
        row. So a store that refuses every insert costs exactly two attempts
        -- the original row, then this one -- and one ERROR line.
        `tests/rules/test_swallowed_exception.py` drives that store and counts
        the attempts rather than taking the argument on trust.
        """
        row = build_swallowed_exception_row(
            site=site, exc=exc, session_id=session_id,
            since_start_s=time.monotonic() - self._started_mono,
        )
        try:
            if self.store is None:
                raise RuntimeError("the store is not open")
            self.store.append(
                "ledger",
                {"source": SWALLOWED_SOURCE, "json": row},
                writer=SWALLOWED_WRITER,
            )
        except Exception:  # noqa: BLE001 - the instrument never costs a turn
            log.error(
                "swallowed: the %s row for %s at site %s could not be written",
                SWALLOWED_EXCEPTION_EVENT, row[SWALLOWED_EXC_TYPE], site,
                exc_info=True,
            )

    # ------------------------------------------------- task 11 Part D
    def _render_prelude(self) -> None:
        """The daily prelude into the stable prefix, after the bootstrap files.

        REWRITE-PLAN 6.1 as corrected by task 08: the prelude is about 700
        tokens and stable for the whole session, so it does not live in the
        500-token tail. It "sits in the stable prefix immediately after the
        bootstrap files", which means it must be rendered *before* `_align`
        pads: the padding is what puts the last cache block boundary at the end
        of the prefix, and a prelude added after it would be uncached on every
        turn of the day.
        """
        if not self.config.prelude:
            log.info("context: the daily prelude is disabled (BRAIN_PRELUDE=0)")
            return
        from .context.prelude import prelude_for_store

        try:
            self.prelude = prelude_for_store(
                self.store, self.config.memory_dir,
                count_tokens=self.assembler.count_tokens)
            self.assembler.set_prelude(self.prelude.text)
            #: BRIEF 502 (1): the items the section held out, for the tail.
            self.assembler.on_my_mind_held = self.prelude.on_my_mind_held
            #: BRIEF 641: and what it carries, for the invited section.
            self.assembler.on_my_mind_carried = tuple(
                self.prelude.on_my_mind_wording.items())
            #: TOPIC PAGES (3.7): what a turn on a page is handed, in memory.
            self.assembler.pages_on_turn = self.prelude.pages_on_turn
            self.assembler.pages_lexicon = self.prelude.pages_lexicon
        except Exception as exc:  # noqa: BLE001 - never worth a failed start
            log.warning("context: the daily prelude could not be rendered (%s)", exc)
            return
        log.info(
            "context: daily prelude for %s, %d tokens from %d memory file(s)%s",
            self.prelude.service_day, self.prelude.tokens, len(self.prelude.sources),
            (" (" + ", ".join(p.name for p in self.prelude.files) + ")")
            if self.prelude.sources else "",
        )

    def _backfill_his_page(self) -> None:
        """BRIEF 669: file the `fact.<him>.*` rows kept before he had a page,
        once (`mind.pages.backfill_primary`: a done-row, its count logged).
        Never raises: a backfill is never worth a start."""
        if self.store is None:
            return
        try:
            from mind import pages as mind_pages

            mind_pages.backfill_primary(self.store, now=time.time())
        except Exception:  # noqa: BLE001
            log.warning("pages: his page's backfill did not run", exc_info=True)

    def _start_views(self) -> None:
        """`SELF.md` and `ROOM.md`, written by the store's view hook.

        Task 11 Part D.3 and contract rule 4. They are an export: nothing in
        `brain/` reads them, and `tests/rules/test_context.py` asserts it. The
        first render happens here so the files exist before any write does.
        """
        if not self.config.views:
            log.info("views: disabled (BRAIN_VIEWS=0)")
            return
        from .context.views import RenderedViews

        try:
            self.views = RenderedViews.for_store(self.store, self.config.views_dir)
            self.views.register()
            self.views.render_all()
        except Exception as exc:  # noqa: BLE001 - a rendered view is never worth a start
            log.warning("views: could not be started (%s)", exc)
            self.views = None

    async def _verify_engine_boot(self, *, trigger: str | None = None) -> None:
        """`trigger` is None at boot and from `BootProbes`; BRIEF 426's
        `EngineReverify` names its own (`reconnect` or `periodic`)."""
        from .engine_boot import KeptBoot, compare_boot, read_boot
        # 835: the engine's own endpoint is the second source (after the live
        # argv) for which model and whether it serves; the log is read from
        # its end only for what neither gives.
        url = getattr(self.config, "tier_a_url", None)
        kw: dict[str, Any] = {"endpoint": functools.partial(engine_endpoint, url)} if url else {}
        boot = await asyncio.to_thread(read_boot, self.config.engine_container, **kw)
        # 365: the kept identity. A boot read from the log rewrites it; a boot
        # the log no longer holds is verified from it when the running key
        # (container Id and StartedAt) equals the kept one.
        kept = getattr(self, "_engine_kept", None)
        if kept is None:
            kept = self._engine_kept = KeptBoot(self.config.engine_boot_kept_path)
        boot = await asyncio.to_thread(kept.resolve, boot)
        pin = self.block_size.tokens if self.block_size else self.config.prefix_block
        lock = lock_tier_a(pathlib.Path(__file__).resolve().parents[3] / MODELS_LOCK_REL,
                           getattr(self.config, "tier_a_lock_label",
                                   MODELS_LOCK_TIER_A_LABEL))
        self.engine_verification = compare_boot(boot, pin, lock)
        # 365: ONE WARNING for one fact. 835: once per BOOT, not once per
        # change: a warning already said for this engine start (`StartedAt`)
        # is said again at INFO, so a verdict that alternates cannot repeat it.
        warned = getattr(self, "_engine_warned", None)
        if warned is None:
            warned = self._engine_warned = set()
        boot_key = self.engine_verification.get("started_at")
        for warning in self.engine_verification["warnings"]:
            first = (boot_key, warning) not in warned
            warned.add((boot_key, warning))
            log.log(logging.WARNING if first else logging.INFO,
                    "engine verification: %s", warning)
        self._record_engine_boot(self.engine_verification, lock=lock, pin=pin,
                                 trigger=trigger)

    async def _read_boot_tracebacks(self, wait_s: float | None = None) -> None:
        """BRIEF 417: `/health.engine.boot_tracebacks`, read once.

        Waits until the brain's first minute has closed (plus a few seconds
        for the engine's log to flush), then counts the jinja2 tracebacks the
        engine logged inside it -- `engine_boot.read_boot_tracebacks`, one
        `docker logs --tail` off the event loop. Never raises.
        """
        from . import engine_boot

        boot = self._boot_started_at
        if boot is None:
            self.engine_boot_tracebacks = {"boot_tracebacks": None,
                                           "reason_code": "no_boot_time"}
            return
        if wait_s is None:
            import datetime as _dt
            close = boot + _dt.timedelta(
                seconds=engine_boot.BOOT_TRACEBACK_WINDOW_S + BOOT_TRACEBACK_FLUSH_S)
            wait_s = max(0.0, (close - _dt.datetime.now(_dt.UTC)).total_seconds())
        if wait_s:
            await asyncio.sleep(wait_s)
        try:
            read = await asyncio.to_thread(engine_boot.read_boot_tracebacks,
                                           self.config.engine_container, boot)
        except Exception as exc:  # noqa: BLE001 - an instrument never stops the brain
            read = {"boot_tracebacks": None, "reason_code": type(exc).__name__}
        self.engine_boot_tracebacks = read
        n = read.get("boot_tracebacks")
        if n is None:
            log.info("engine: boot tracebacks unread (%s)", read.get("reason_code"))
        else:
            log.log(logging.WARNING if n else logging.INFO,
                    "engine: %d jinja2 traceback(s) in the engine log during the "
                    "brain's first minute (%s to %s)", n,
                    read.get("window_from"), read.get("window_until"))

    async def _engine_boot_key(self) -> tuple[str, str] | None:
        """365: the running engine's `(Id, StartedAt)`, one inspect, no log."""
        from .engine_boot import read_key
        return await asyncio.to_thread(read_key, self.config.engine_container)

    def _record_engine_boot(self, verdict: dict[str, Any], *,
                            lock: dict[str, Any], pin: int | None,
                            trigger: str | None = None) -> None:
        """TASK 111 D.5: the durable sink this verdict has never had.

        **It had none at all.** `select count(*) from ledger where json like
        '%lock_agrees%'` was 0, and the same for `block_agrees`, `boot_snapshot`
        and `engine_verification`: the whole verdict lived on `/health`
        (`:engine_verification`), which the next restart replaces and which
        nobody reads afterwards. So this check -- the one of the brain's two that
        actually HAS a snapshot on both sides, because `parse_boot` takes it out
        of the container's own `model='.../snapshots/<sha>'` line -- could not be
        asked "have you ever agreed", and results 111 §5a recorded the item as
        done while reading as covering the check that was warning.

        One row per verification, agreeing or not, because that is the question
        a sink answers. The escalating `models_lock_engine_disagree` row is
        written BESIDE it when the answer is no, under the same event name the
        start-row check uses and with `check` naming which spoke: an operator
        greps one name for "the manifest and the engine have diverged", which is
        one fact whichever instrument saw it.

        Failing to record is not a reason to fail: `_record_start`'s rule.
        """
        row = {
            "event": ENGINE_BOOT_VERIFIED_EVENT,
            "ts": _utc_now_iso(),
            "pid": os.getpid(),
            "status": verdict.get("status"),
            "unavailable_reason": verdict.get("reason"),
            #: 288. The exception TYPE was the whole answer on 3,069 rows and
            #: three different ValueErrors wore it, so neither of the two
            #: questions a reader has -- which of the five, and which log read
            #: answered -- could be asked of the sink at all. Both are our own
            #: closed vocabularies (`engine_boot.UNAVAILABLE_*`, `since` or
            #: `tail:<n>`); neither carries docker output.
            "reason_code": verdict.get("reason_code"),
            "log_route": verdict.get("log_route"),
            #: 365: which of the three states, and when the identity was
            #: read from the log (for `kept`, the original read).
            "source": verdict.get("source"),
            "verified_at": verdict.get("verified_at"),
            "kept_record": verdict.get("kept_record"),
            "kept_age_s": verdict.get("kept_age_s"),
            "kept_corrupt": verdict.get("kept_corrupt"),
            #: 835: each compared field's source (`inspect_argv`, `endpoint`
            #: or `end:<depth>`), the fields no source had with why, whether
            #: the end walk met a tear, the lines it skipped as unparseable,
            #: and the build the engine reports.
            "field_sources": verdict.get("field_sources"),
            "missing_fields": verdict.get("missing"),
            "log_torn": verdict.get("log_torn"),
            "log_skipped": verdict.get("log_skipped"),
            "endpoint_reachable": verdict.get("endpoint_reachable"),
            "engine_version": verdict.get("engine_version"),
            "boot_repo": verdict.get("repo"),
            "boot_snapshot": verdict.get("snapshot"),
            "boot_block": verdict.get("block"),
            "prefix_block_pin": pin,
            "block_agrees": verdict.get("block_agrees"),
            "lock_agrees": verdict.get("lock_agrees"),
            "lock_repo": lock.get("repo"),
            "lock_snapshot": lock.get("snapshot"),
            "lock_path": lock.get("path"),
            "lock_files": lock.get("files"),
            "lock_error": lock.get("error"),
            "started_at": verdict.get("started_at"),
            #: BRIEF 426: the boot this verdict describes, beside
            #: `verified_at`, and which re-verification wrote it (None for the
            #: brain's own boot and for `BootProbes`).
            "engine_started_at": verdict.get("started_at"),
            "reverify_trigger": trigger,
            "container_id": verdict.get("container_id"),
            "image_id": verdict.get("image_id"),
            "warnings": list(verdict.get("warnings") or ()),
        }
        rows: list[dict[str, Any]] = [row]
        if verdict.get("lock_agrees") is False:
            rows.append({
                "event": MODELS_LOCK_DISAGREE_EVENT,
                "ts": row["ts"],
                "pid": row["pid"],
                "severity": "warning",
                "check": LOCK_CHECK_BOOT_LOG,
                # The boot log is both the check and the snapshot's source here,
                # so a reader can select `engine_snapshot_source` across every
                # row of this event and get one three-valued field.
                "engine_snapshot_source": LOCK_CHECK_BOOT_LOG,
                "reason": next(
                    (w for w in row["warnings"] if w.startswith("model lock differs")),
                    "model lock differs from engine boot",
                ),
                "lock_repo": lock.get("repo"),
                "lock_snapshot": lock.get("snapshot"),
                "engine_repo": verdict.get("repo"),
                "engine_snapshot": verdict.get("snapshot"),
                "lock_path": lock.get("path"),
                "lock_files": lock.get("files"),
            })
        for out in rows:
            try:
                self.store.append(
                    "ledger",
                    {"source": START_LEDGER_SOURCE, "json": out},
                    writer=START_LEDGER_WRITER,
                )
            except Exception:  # noqa: BLE001 - the instrument never stops the brain
                log.warning(
                    "engine verification: the %s ledger row could not be written",
                    out["event"], exc_info=True,
                )

    async def warm_resealed_prefix(self) -> dict[str, Any]:
        return await self.warm_prefix(repeat=True)

    def _seed_soul(self) -> None:
        """BRIEF 686 (5): `mind.selfhood.seed` on the SOUL the assembler loaded."""
        store = getattr(self, "store", None)
        assembler = getattr(self, "assembler", None)
        soul = next((f for f in getattr(assembler, "files", ()) or () if f.name == "SOUL"), None)
        if store is None or soul is None:
            return
        try:
            from mind import selfhood

            out = selfhood.seed(store, soul.text, now=time.time())
            log.info("soul: %s", out)
        except Exception:  # noqa: BLE001 - the soul stands as loaded either way
            log.warning("soul: the self-ledger could not be seeded", exc_info=True)

    async def rewarm_prefix(self) -> Any:
        """The 04:00 job's callable: rebuild the prelude, re-pad, re-warm.

        Task 11 Part D.2 and `docs/rules/brain-core.md` section 9. The
        scheduler (Part E) calls this, or `brain.context.prelude.
        rebuild_prelude_and_rewarm(brain)` directly -- they are the same thing,
        and the signature is frozen in `bench/11/partD/SCHEDULER-NOTE.md`.

        It must run *after* `Store.day_boundary`, which is what the section 9
        order says ("store boundary -> fresh in-memory Session (prelude
        re-arms)") and what makes the new prelude name the new day. It never
        raises; the result object carries the failure.

        The re-warm is `warm_prefix` itself (`prelude._rewarm` calls this
        object's bound method), so the 04:00 turn carries the registry's
        `tools` for the same reason the startup one does (task 12 Part E
        finding 2) and there is one warm to reason about, not two.
        """
        from .context.prelude import rebuild_prelude_and_rewarm

        # BRIEF 404: under the prefix lock, like every other change to the base.
        async with self._prefix_lock:
            self.rewarm = await rebuild_prelude_and_rewarm(
                self, memory_root=self.config.memory_dir)
        if self.mind_reseal is not None:
            # The 04:00 rebuild IS a build of `## On my mind`; the window
            # counts from it.
            self.mind_reseal.note_built()
        if self.views is not None:
            with contextlib.suppress(Exception):
                #: BRIEF 490 (3): the render's reads off the loop.
                await asyncio.to_thread(self.views.render_all)
        return self.rewarm

    def social_health(self) -> dict[str, Any]:
        """`/health`'s social block: `MomentTask.describe()`, finally with a reader.

        **THE READER THIS LAYER NEVER HAD, AND ITS OWN COMMENT SAYS SO.**
        `MomentTask.describe()`'s task 139 comment has read "`/health` is where
        'the robot is not initiating' becomes answerable" since it was written,
        and `/health` carried no social key at all -- twenty-nine top-level
        blocks and not one of them this layer. So the reader that comment names
        did not exist, and `describe()` reached exactly one `log.info` at attach
        (the `social-moment` task's start, below). That is the shape task 145
        found in `leased_ticks` -- written, carried, accepted and rendered
        nowhere -- except here a comment asserted the surface, which is worse,
        because it answers the question "is this readable" with a yes.

        **IT IS AN ARMING SURFACE, WHICH IS THE WHOLE REASON IT IS OWED.**
        Results 141 §0 and 142 §11.10 both open by reading `scored`, `plainer`,
        `looks_raised` and `thoughts_raised` ONCE, before anything happens, all
        0 by construction -- and until this block not one of the four could be
        read at all. `scored` 0 beside `answered` above zero is this part's
        stated discriminator for 141 failing silently, and it needs both numbers
        in one place to be a discriminator at all.

        `enabled: false` with a `reason` is `BRAIN_SOCIAL_MOMENT=0` -- the knob's
        value since 2026-10-09T16:13:15Z, when it went back to 0 as half of the
        head-tracking mitigation -- and it reads differently from `enabled: true`
        with every counter at 0, which is the layer built and never firing. The
        knob is an `_on()` allowlist (`app.py:1337`), so a typo leaves it off.

        **EVERY NUMBER HERE IS PROCESS-LOCAL AND A RESTART ZEROES IT.** So
        `scored` 0 is not by itself evidence the posteriors are unfed: it is that
        only for an uptime that covers the answering. The durable count is the
        `social.outcome` rows on migration 0016's indexed `event` column, which
        survives the restart this block does not; an arming read taken here is a
        claim about THIS process. `error` is a `describe()` that raised, kept as
        a field rather than a log line for the reason the whole block exists --
        `health()` runs under `deploy/brain.service`'s `ExecStartPre`
        barriers, where an exception would turn a warm-up into a start failure.
        """
        task = self.social_moment_task
        #: TASK 228: THE ADDRESSING STATE IS PUBLISHED WHATEVER THE MOMENT IS
        #: DOING, and that is the point of putting it outside the early return
        #: below. The moment task is behind `BRAIN_SOCIAL_MOMENT`; the
        #: addressing gate is not, it ships enforcing, and "is the robot
        #: listening to me" must be answerable on a box where the moment is
        #: off. A key that appears only under one knob is the conditional-key
        #: fault, where a reader cannot tell "no target" from "not published".
        addressing = self._addressing_health()
        #: TASK 255 STEP 4, AND OUTSIDE THE EARLY RETURN FOR TASK 228's
        #: REASON ONE LINE UP. The floors are enforced by the turn gate and
        #: by the deciders, not by the moment task, so "has this floor ever
        #: cleared" must be answerable on a box where the moment is off. A key
        #: that appears only under one knob cannot tell "no answer" from "not
        #: published".
        decision = self._decision_health()
        #: TASK 335, AND OUTSIDE THE EARLY RETURN FOR THE TWO REASONS ABOVE:
        #: the shadow ask is the turn GATE's, not the moment task's, so "is a
        #: question still being asked on every turn of his, and is anything
        #: being written" has to be answerable on a box where the moment is
        #: off. It is also where a leaked background task becomes visible.
        shadow = self._addressed_shadow_health()
        #: TASK 355, OUTSIDE THE EARLY RETURN FOR THE REASONS ABOVE: the row is
        #: durable (`state.social.last_bid`), so "what did it last bid for and
        #: was it taken up" is answerable whatever this process's moment is doing.
        #: BRIEF 525, 526: the two last-bid blocks are store reads: read here
        #: off the loop; on the loop, the values the last awaited read kept
        #: (`read_social_store_health`), so nothing is read or waited on there.
        reads = self.read_social_store_health()
        last_bid = reads["last_bid"]
        #: BRIEF 367 (4), OUTSIDE THE EARLY RETURN FOR 355's REASON: what caused
        #: the last kept act (a SEPARATE key, because 355 pins `last_bid` to its
        #: five fields), and the two economies' knobs as the running child reads
        #: them -- curiosity habituation and the empty-bid cost.
        extra = {"last_bid_cause": reads["last_bid_cause"],
                 "bid_economy": _bid_economy_health(),
                 #: BRIEF 385: windows by what opened them, and acts that
                 #: opened none by why.
                 "windows": _windows_health(getattr(self, "gates", None))}
        if task is None:
            return {"enabled": False,
                    "reason": "BRAIN_SOCIAL_MOMENT=0 or unavailable",
                    "addressing": addressing, "decision": decision,
                    "addressed_shadow": shadow, "last_bid": last_bid, **extra}
        try:
            return {"enabled": True, "addressing": addressing,
                    "decision": decision, "addressed_shadow": shadow,
                    "last_bid": last_bid, **extra, **task.describe()}
        except Exception as exc:
            return {"enabled": True, "addressing": addressing,
                    "decision": decision, "addressed_shadow": shadow,
                    "last_bid": last_bid, **extra, "error": repr(exc)}

    def _last_bid_health(self) -> dict[str, Any]:
        """`/health.social.last_bid`: `at, rung, who, want_chars, taken_up` (355)."""
        from .social import last_bid

        try:
            return last_bid.health(_social_reads(self))
        except Exception as exc:  # noqa: BLE001 - health never raises
            return {**dict.fromkeys(last_bid.HEALTH_FIELDS), "error": repr(exc)}

    def read_social_store_health(self) -> dict[str, Any]:
        """BRIEF 522, 525, 526: `social_health`'s last-bid blocks.

        OFF the loop (a warm-up, a thread, a test) they are read here, on the
        caller's thread, and kept. ON the loop nothing is read and nothing is
        waited on (526: 525's synchronous wait on a pool thread held the loop
        exactly as long as the read): the values the last AWAITED read kept
        (`refresh_social_store_health`, which the body server's `/health` and
        the console's `HealthMonitor.health` await before `health()`) are
        published, as old as that read -- for those two callers, the read they
        awaited just before; for any other caller on the loop, the last such
        read. Before the first one, each field is None with an `error` saying
        so. Never raises."""
        from .social import last_bid
        from .store.read_ahead import _on_loop

        if not _on_loop():
            self._social_store_reads = _social_store_health(self)
            return self._social_store_reads
        kept = getattr(self, "_social_store_reads", None)
        if kept is not None:
            return kept
        why = "not yet read off the loop (no awaited health read since start)"
        return {"last_bid": {**dict.fromkeys(last_bid.HEALTH_FIELDS), "error": why},
                "last_bid_cause": {**dict.fromkeys(last_bid.CAUSE_HEALTH_FIELDS),
                                   "error": why}}

    async def refresh_social_store_health(self) -> None:
        """BRIEF 526: the last-bid reads, AWAITED on the read-ahead door's
        pool and kept for the `health()` that follows. Never raises."""
        from .store.read_ahead import awaited_off_the_loop

        self._social_store_reads = await awaited_off_the_loop(
            _social_store_health, self)

    async def health_awaited(self) -> dict[str, Any]:
        """BRIEF 526: `health()` for a coroutine caller (the body server's
        `/health`): the store reads awaited first, then the in-memory snapshot
        on the loop. BRIEF 798b (2): every store read of it on a worker thread
        (`health_off_the_loop`), whose first pass makes the last-bid reads
        526 awaited here, so they are not made twice."""
        return await self.health_off_the_loop()

    async def health_off_the_loop(self) -> dict[str, Any]:
        """BRIEF 798b (2), planning's ruling: `health()` with its store reads
        on a worker thread and the live in-memory state it iterates copied
        on the loop, with no I/O there.

        It read the store from some forty places on the loop (7.8 s in
        `briefing.last_run_state` under the console's `/health`, 6.0 s in
        `reach_out.health`, 4.7 s in `current_session_id`). Now the pass runs
        first on a worker thread with every read kept (`store.ReadCapture`,
        `RECORD`; its answer is dropped, and a fault in it is only a read
        not kept), then on the loop with those reads served (`SERVE`): the
        loop's pass touches no database, and its answer is copied there
        (containers only) so the caller may serialise it off the loop while
        the live state moves on. Its keys are `health()`'s, `HEALTH_WRITES`
        unchanged."""
        from .store.store import ReadCapture, _detached

        capture = ReadCapture()

        def record() -> None:
            with capture.capturing(ReadCapture.RECORD), contextlib.suppress(Exception):
                self.health()

        await asyncio.to_thread(record)
        with capture.capturing(ReadCapture.SERVE):
            got = self.health()
        if capture.missed:
            log.debug("health: %d read(s) not taken ahead, answered empty: %s",
                      len(capture.missed), capture.missed[:5])
        return _detached(got)

    def _addressed_shadow_health(self) -> dict[str, Any]:
        """`/health.social.addressed_shadow`: 335's four counters.

        The gate owns them (`GateStack.addressed_shadow_health`) and this is
        the surface; a second accounting here would be a second spelling of
        four numbers one object already holds.

        **THE FOUR KEYS ARE PUBLISHED WITH NO GATE STACK TOO, AS NULLS.** A
        process with no gates has not asked zero questions, it cannot ask one
        -- and a 0 there is the absent-versus-zero fault this page has been
        bitten by twice (`leased_ticks`, `camera_heal.readings`). None says
        ABSENT and the `reason` says why; the keys never disappear, because a
        key that comes and goes leaves a reader unable to tell "no answer"
        from "not published" (228's conditional-key fault).

        Never raises: this runs under `deploy/brain.service`'s `ExecStartPre`
        barriers, where an exception turns a warm-up into a start failure.
        """
        absent = {"enabled": None, "asked": None, "written": None,
                  "failed": None, "inflight": None}
        if self.gates is None:
            return {**absent, "reason": "no gate stack on this process"}
        try:
            return self.gates.addressed_shadow_health()
        except Exception as exc:  # noqa: BLE001 - /health never fails a start
            return {**absent, "error": repr(exc)}

    def _decision_health(self) -> dict[str, Any]:
        """`/health.social.decision`: every floor, and whether it has cleared.

        255 step 4. `worth` carried 0.8 for nine days and cleared it 0 times
        in 598 decisions, and nothing on any surface said so -- the engine
        changed nothing the robot did and the only evidence was an absence.
        This block is the reader that makes that absence countable: per
        question the floor in force, the highest `top_p` it has actually seen
        and how many decisions have passed since it last cleared.

        `inert` carries the questions that are quiet BY ACCIDENT only. The
        three in `questions.NOT_USABLE` are published with their figures and
        their stated reason, and are never in that list: an alarm that is
        always on is not read, and theirs is declared in source already.

        Every number is process-local and a restart zeroes it, like the rest
        of this block. The durable count is the `social.floor_inert` rows.

        Never raises: this runs under `deploy/brain.service`'s `ExecStartPre`
        barriers, where an exception turns a warm-up into a start failure.
        """
        try:
            from .decision.inert import WATCH

            return WATCH.describe()
        except Exception as exc:  # noqa: BLE001 - /health never fails a start
            return {"error": repr(exc)}

    def _addressing_health(self) -> dict[str, Any]:
        """`/health.social.addressing`: the state, its person and what it missed.

        Brief 228 step 1 asks for the state on `/health.social` and as a
        console badge. `window_left_s` is `None` when the robot has not spoken
        -- NOT 0.0, which means the reply window ran out -- because a blank
        that collapses "nothing is being waited for" into "the wait is over"
        is the fault 242 took out of the openness row's `why`.

        **260: `spoke_at` ON THIS PAGE IS THE END OF THE ROBOT'S SPEECH**, as
        `Addressing.spoke_at` has always claimed and as the code only does
        since 260 (RYAN-DECISIONS 103, "after the robot finishes speaking,
        not when it starts speaking"). The window it bases is
        `REPLY_WINDOW_S`, and the figure is not restated here -- a second
        spelling of a number Ryan moves is how this page came to say "20 s"
        about a 30 s window in the first place. Brief 260 step 5 asked for
        this word to be checked and it needed no correction, only the figure
        behind it. (It was 20 s under 94, 30 s under 103, and since 296 it
        is a FLOOR taken from his measured reply gaps with 103's 30 s as its
        lower bound -- which is the third move of that number and the reason
        this paragraph names none of them as the live one.)

        **296: AND `window_left_s` READS THE WHOLE WINDOW WHILE THE ROBOT IS
        SPEAKING.** The window is measured from the end of its speech, so
        during a reply it has not started; a figure counting down mid-
        sentence is the fault 296 fixes, and `None` is kept for its own
        meaning, "the robot has not spoken".

        **228 STEP 1b, TWO FAULTS ON THIS ONE SURFACE, BOTH FOUND BY gx10-1
        AND BOTH ABOUT A CLOCK.** Results 228's 6.5 part.

        1. `window_left_s` WAS COMPUTED ACROSS TWO CLOCKS. This passed
           `time.time()`; `Addressing.window_left` does
           `spoke_at + REPLY_WINDOW_S - now` and `spoke_at` is the gate's
           CLOCK_MONOTONIC stamp. The difference is about -1.79e9, which
           `max(0.0, ...)` floors to 0.0 -- so this surface published "the
           reply window ran out" with up to 20 s left on it, and published it
           as the very value whose 0.0-vs-None distinction the docstring
           above is at pains to preserve. The gate's own caller passes the
           monotonic `now` and was always right, so ONE field name meant two
           things on two surfaces. It takes the gate's clock now.

           It had 0 live exposures, and that is not luck: its only pin
           asserted `window_left_s is None`, which is the one branch the mix
           cannot reach, so the arm that would have failed was never
           written.

           **AND THE FIRST VERSION OF THIS SENTENCE WAS FALSE.** It said
           "`test_social_addressing.py` now drives the non-None branch", and
           it did not: the only surface pin ran OFF THE LOOP, which is the
           `now is None` arm, in which `state.window_left` is never called
           at all. So the fix for a two-clock fault shipped with zero pins
           that execute the fixed line, while a comment and results 228 §7.7
           both said otherwise -- the arm one step further from the bug than
           when gx10-1 found it. Corrected 2026-10-23 on its re-read:
           `test_WINDOW_LEFT_S_IS_DRIVEN_TO_A_REAL_NUMBER_AT_THE_SURFACE`
           drives an OPENING state with a real `spoke_at` and a clock that
           answers, and asserts the NUMBER.

        2. `since` IS NOT PUBLISHED RAW ANY MORE. It is `LoopClock.now()`,
           CLOCK_MONOTONIC, and it reached this page under a name that reads
           as an age with no unit and no consumer. Decoded against gx10-1's
           boot it was 34679.4 -- which read as an age claims the
           conversation opened five hours before the process started. The
           state row keeps it, because monotonic is correct FOR A STATE
           MACHINE comparing two of its own stamps; what changes is the human
           surface, which gets `open_for_s`, derived against the same clock
           the stamp came from.

        Never raises: this runs under `deploy/brain.service`'s
        `ExecStartPre` barriers, where an exception turns a warm-up into a
        start failure.
        """
        from .social import rows as social_rows

        if self.gates is None:
            return {"mode": None, "reason": "no gate stack on this process"}
        try:
            state = self.gates.addressing
            #: THE GATE'S OWN CLOCK, which is the one `since` and `spoke_at`
            #: were stamped on. Reading it through `self.gates` rather than
            #: importing a clock keeps one source: a second clock here is
            #: precisely what this fix removes.
            #:
            #: **IT IS READ IN ITS OWN `try` AND THAT IS NOT BELT-AND-BRACES.**
            #: `LoopClock.now()` is `asyncio.get_running_loop().time()` and
            #: RAISES off the loop. `/health` is served from the loop so this
            #: is fine in production, but the first version of this fix put
            #: the read above everything and turned every off-loop caller's
            #: whole addressing block into `{"mode": None, "error": ...}` --
            #: trading a wrong number for no block at all, and doing it for a
            #: reason that has nothing to do with addressing.
            try:
                now = self.gates.clock.now()
            except Exception:  # noqa: BLE001
                now = None
            row = state.as_row()
            since = row.pop(social_rows.ADDRESSING_SINCE, None)
            #: **260: AND `absent_since` GOES THE SAME WAY, FOR FAULT 2'S
            #: REASON.** It is another CLOCK_MONOTONIC stamp, it arrived on
            #: this page through `as_row()` the moment the field was added,
            #: and raw it would read as an age that predates the process --
            #: which is exactly what `since` did here until 228 step 1b. The
            #: state row keeps the stamp; the human surface gets the derived
            #: duration or nothing.
            row.pop(social_rows.ADDRESSING_ABSENT_SINCE, None)
            #: **296: AND `speaking_since` LEAVES BY THE SAME DOOR, THE THIRD
            #: MONOTONIC STAMP TO REACH THIS PAGE THROUGH `as_row()`.** Raw
            #: it reads as a wall time from before the box booted. The human
            #: surface gets the derived predicate below, which is the only
            #: thing a reader of this page wants from it: "is the robot
            #: talking right now", the answer that says why the window shows
            #: its whole length.
            row.pop(social_rows.ADDRESSING_SPEAKING_SINCE, None)
            return {
                "mode": self.gates.config.addressing_mode,
                #: **THREE STATES AND NOT TWO, UNCONDITIONALLY PUBLISHED.**
                #: False says the two derived fields below are None because
                #: the clock could not be read, not because there is no
                #: window and no stamp. Collapsing that into None would be
                #: the 0.0-vs-None fault this surface exists to avoid, one
                #: level up; a key that appeared only on failure would be the
                #: conditional-key fault named at `_health_social`.
                "clock_read": now is not None,
                "window_left_s": (None if now is None
                                  else state.window_left(now)),
                #: Seconds this state has been held. None when there is no
                #: stamp -- an absence, not a zero, for the same reason
                #: `window_left_s` distinguishes them.
                "open_for_s": (
                    None if now is None or not isinstance(since, (int, float))
                    else max(0.0, round(now - float(since), 3))
                ),
                #: 260: how long the room has READ empty, which after the
                #: amendment is a countdown to `departure` and not a close.
                #: None means the room reads present -- an absence of waiting
                #: and not a wait of zero, the distinction this whole block
                #: is written around. `absent_for` is the state's own method
                #: so the arithmetic has one home.
                "absent_for_s": (
                    None if now is None else state.absent_for(now)
                ),
                #: 296: the robot's own audio, derived and bounded. None when
                #: the clock could not be read -- `clock_read` above says
                #: which -- and False when nothing is playing, so "not
                #: speaking" and "cannot tell" stay two answers.
                "speaking": (None if now is None else state.speaking(now)),
                **row,
            }
        except Exception as exc:  # noqa: BLE001
            return {"mode": None, "error": repr(exc)}

    def _ask_dismissal(self, text: str) -> Any:
        """TASK 253: put one sentence to `questions.DISMISSAL`. BLOCKS.

        **CALLED OFF THE EVENT LOOP** -- `GateStack._dismissal_confirmed`
        wraps it in `asyncio.to_thread`, because `DecisionClient.decide`
        blocks by contract (166) and the pin that no production path calls it
        on the loop is `tests/rules/test_decision_off_the_loop.py`.

        Returns a `Decision`, or the STRING naming why there is none.

        **"NO SERVICE CONFIGURED" AND "THE SERVICE DID NOT ANSWER" ARE NOT THE
        SAME ROW**, and returning None for both would have made them one.
        158's rule, in its own words: "a knob ON with no client must be a ROW
        with `fallback_reason: not_configured` and not a silent pass-through
        -- 'D3 is armed' and 'D3 is answering' are different readings". This
        box is the case that proves it: gx10-2 has no `brain.env` at all, so
        every candidate here takes this branch, and a row reading `no_answer`
        would say the engine was asked and declined to speak when nothing was
        ever asked.

        The reason strings are `decision.client`'s own (`REASON_*`), not new
        words, so a reader greps one vocabulary across both consumers.

        **THE CLIENT IS 158's, NOT A SECOND ONE.** `_bind_deciders` builds one
        client for the whole process because "giving them one client each
        would open two connections to one service and make the fallback counts
        unreadable as a total"; a third consumer does not get to undo that.
        It is read at the ask and not captured, so a brain whose deciders are
        bound after the gate still asks.
        """
        from .decision import client as dclient
        from .decision.questions import DISMISSAL

        engine = self._decision_client
        if engine is None:
            return dclient.REASON_NOT_CONFIGURED
        return engine.decide(text, DISMISSAL)

    def _bootstrap_health(self) -> list[dict[str, Any]]:
        """`/health.bootstrap_files`: name, source, sha and bytes, per file.

        Never raises: this runs under `deploy/brain.service`'s
        `ExecStartPre` barriers, where an exception turns a warm-up into a
        start failure. A brain with no assembler reports an empty list,
        which is the honest reading for a process that has built no prefix.
        """
        out: list[dict[str, Any]] = []
        try:
            for f in getattr(self.assembler, "files", ()) or ():
                out.append({
                    "name": getattr(f, "name", ""),
                    "source": getattr(f, "source", "tree"),
                    "sha256": getattr(f, "sha256", ""),
                    "bytes": getattr(f, "bytes", 0),
                })
        except Exception:  # noqa: BLE001
            log.debug("bootstrap health read failed", exc_info=True)
        return out

    def _ask_addressed(self, text: str) -> Any:
        """TASK 255 step 1: put one sentence to `questions.ADDRESSED`. BLOCKS.

        The twin of `_ask_dismissal` in every respect that matters -- the same
        one process-wide client (158's rule, read at the ask and not captured),
        the same `REASON_*` vocabulary for why there is no answer, the same
        `asyncio.to_thread` at the caller because `decide` blocks by contract
        (166). Returns a `Decision`, or the STRING naming why there is none.

        **IT DIFFERS IN WHAT THE ANSWER IS FOR, AND THAT IS THE WHOLE POINT.**
        `_ask_dismissal`'s answer can silence the robot for thirty minutes;
        this one can do nothing at all. RYAN-DECISIONS 61 -- "we can start
        without 'is he talking to me' until we do some baseline measurements"
        -- is what 255 is discharging, not crossing: the ask exists so the
        measurement can, and the consumer is still not built.
        """
        from .decision import client as dclient
        from .decision.questions import ADDRESSED

        engine = self._decision_client
        if engine is None:
            return dclient.REASON_NOT_CONFIGURED
        return engine.decide(text, ADDRESSED)

    def _social_withdraw(self, who: str, for_s: float) -> bool:
        """Withdraw one person's bids for `for_s` seconds. Task 228.

        The gate calls this on a hard dismissal; `Moment.withdraw` is the
        owner of the window and this is its first production caller. Returns
        whether the withdrawal was taken, so a caller (and a test) can tell
        "no moment on this process" from "done" -- a bare None would collapse
        the two.
        """
        moment = self.social_moment
        if moment is None:
            return False
        moment.withdraw(who, for_s=float(for_s))
        return True

    def _perception_health(self) -> dict[str, Any] | None:
        """BRIEF 414 (2): `/health.perception`, read from `state.room_now`.

        `anon_suppressed` is perception's own record (`persons.AnonLedger.
        anon_suppressed_record`: `n` candidates refused a new anon id because
        every person in frame was already identified, `ticks`, `by_key` -- the
        identified key each coincided with -- and `last`), cumulative for the
        perception process that wrote the row; `room_ts` is that row's own
        stamp, so a frozen row reads as frozen. `None` with no store, and the
        record `None` on a row written before 414 or when the read fails.
        """
        if self.store is None:
            return None
        #: Through the one declared reader of the row (`gates.read_room`,
        #: `tests/rules/test_gates_room_age.py`), never a third spelling.
        row = read_room(self.store)
        objects_list = objects_list_health(self.store)
        stages = perception_stages_health(self.store)
        #: BRIEF 745 (2): the mode the running perception's stage set is in,
        #: `full` or `ingest`, off its own `state.perception.stages` row.
        mode = stages.get(STAGES_MODE) if isinstance(stages, dict) else None
        if not isinstance(row, dict):
            return {"anon_suppressed": None, "room_ts": None,
                    "objects_list": objects_list, "mode": mode, "stages": stages}
        return {"anon_suppressed": row.get(ROOM_ANON_SUPPRESSED),
                "room_ts": row.get(ROOM_TS), "objects_list": objects_list,
                "mode": mode, "stages": stages}

    def _subconscious_health(self) -> dict[str, Any]:
        """BRIEF 457 (7): `/health.subconscious`. Never raises."""
        try:
            from .mind_loop.subconscious import health as subconscious_health

            return subconscious_health(self.mind)
        except Exception as exc:  # noqa: BLE001 - the surface must not fail
            return {"enabled": False, "last_pass_ts": None,
                    "last_error": f"{type(exc).__name__}", "today": {}, "waiting": 0}

    def health(self) -> dict[str, Any]:
        """200 either way; `status` is `warming` until the warm turn is done.

        Task 10 Part A.3. The HTTP status never changes, because both
        `ExecStartPre` barriers in `deploy/brain.service` and every other
        waiter on this box are a bare `curl -sf .../health`: a 503 here would
        turn a warm-up into a start failure. Readiness is a field.
        """
        # Before `start()` there is no engine, so report the config the process
        # was built with; `Config()` with no env at all is the `off` default.
        pacing: PacingConfig = self.pacing or self.config.pacing or PacingConfig()
        return {
            "status": "ok" if self.ready else "warming",
            "prefix_warm": self.warm,
            # Task 18's 2026-09-07 ruling: the warm runs at the ambient
            # priority and the speech hold defers it, so how often that
            # happened is part of the warm's record.
            "prefix_warm_deferrals": self.warm_deferrals(),
            #: TASK 96 B: the seal's deferrals beside the warm's, because they
            #: wait on the SAME valve and a reader comparing them is the point
            #: -- a `deferred` here with no matching `resumed` is a seal the
            #: release never took, and a non-zero `backstop` means replies are
            #: ending without an `audio.end`.
            "history_seal_deferrals": self.seal_deferrals(),
            # TASK 46 ITEM 3: the periodic warm's loop. `held` by reason is
            # what answers "why has it never fired" without a log dive, and
            # `last.uncached` is the eviction this box actually measured
            # across the last interval rather than one inferred from
            # `cached_tokens`.
            #: BRIEF 426: the verdict plus the boot it describes and how many
            #: times it has been re-verified since the brain's boot. The two
            #: NESTED keys are `HEALTH_ENGINE_VERIFICATION_ADDS`.
            "engine_verification": {
                **self.engine_verification,
                "engine_started_at": self.engine_verification.get("started_at"),
                "reverified": self.engine_reverify.reverified,
            },
            #: BRIEF 417: the jinja2 tracebacks the engine logged in this
            #: brain's first minute (`None` until read, a minute in).
            "engine": {
                "boot_tracebacks": self.engine_boot_tracebacks.get("boot_tracebacks"),
                "boot_tracebacks_read": dict(self.engine_boot_tracebacks),
                #: 427 (a): `env` or `lock`; `HEALTH_ENGINE_KEYS`.
                "container_source": self.config.engine_container_source,
            },
            "voice_admission": self.voice_admission.health(),
            #: BRIEF 423: the fixed line spoken when Tier A does not answer.
            #: BRIEF 428: `clip_ring`, the kept clips and the three knobs as
            #: this child read them. A NESTED key, so no `HEALTH_WRITES` entry.
            #: The 2026-12-03 pool fault: `pool`, the Tier A connection
            #: pool's slots held and its size; None before the gateway is
            #: built. Nested (`row_keys.HEALTH_GATEWAY_POOL_KEYS`).
            "gateway": {**VOICE_OFFLINE.health(),
                        "clip_ring": VOICE_CLIP_RING.health(self.config.voice),
                        "pool": (self.gateway.pool_health("a")
                                 if hasattr(self.gateway, "pool_health") else None),
                        #: BRIEF 891: Tier B's pool, the 12-06 wedge's.
                        "pool_b": (self.gateway.pool_health("b")
                                   if hasattr(self.gateway, "pool_health") else None)},
            "prefix_warm_periodic": (self.periodic_warm.snapshot()
                                     if self.periodic_warm else None),
            #: 252. `None` when the loop was never built, which is a
            #: different fact from "built and nothing outstanding" -- the
            #: second publishes an empty `outstanding` list.
            "boot_probes": (self.boot_probes.snapshot()
                            if self.boot_probes else None),
            #: BRIEF 862: Tier A at boot, the spell holding now, the owed work.
            "boot_engine": (self.boot_engine.snapshot()
                            if getattr(self, "boot_engine", None) else None),
            "version": __version__,
            "session_id": self.store.current_session_id() if self.store else None,
            "store": str(self.store.path) if self.store else None,
            "schema_version": self.store.schema_version if self.store else None,
            "prefix_tokens": self.aligned.tokens_after if self.aligned else None,
            # Task 12, closing addition 1: how many tool definitions the
            # alignment above counted. `prefix_tokens` is the whole templated
            # system message including them, so a reader can tell the 15,680
            # of a sealed tools-bearing prefix from the 14,112 of a prefix
            # sealed without them.
            "prefix_tools": len(self.aligned_tool_specs or ()),
            #: BRIEF 383 (3): how many tool definitions a TURN sends now, and
            #: whether that differs from what the prefix was aligned with. On
            #: 2026-11-07 these were 15 and 23 for hours with nothing on this
            #: endpoint to say so -- every reseal was refused as stale and the
            #: only witness was a WARNING line per turn in `brain.log`.
            "turn_tools": self._turn_tool_count(),
            "prefix_tools_differ": (self.aligned is not None
                                    and self._turn_tool_count()
                                    != len(self.aligned_tool_specs or ())),
            "realign": self.realign,
            #: BRIEF 407: one seal at boot. `tools` equals `turn_tools` and
            #: `late_families` is empty unless a family truly arrived late.
            "boot_seal": self.boot_seal,
            # Task 11 Part F: the block the prefix was padded to, and which of
            # `env` | `metrics` | `log` | `default` said so. `default` means
            # the engine could not be asked and the boundary is a guess.
            "prefix_block": self.block_size.as_dict() if self.block_size else None,
            #: BRIEF 405: `filler` is the one measurement of the filler against
            #: the live tokenizer (`measurements` 1 after a healthy boot, never
            #: one per seal); `search` counts every alignment since boot, and
            #: `failures` is what used to be a WARNING per seal under Gemma.
            "prefix_alignment": alignment_health(),
            #: TASK 257: the identity files this brain actually LOADED, each
            #: with which copy it came from and the sha of the text that
            #: reached the prefix. The override is Ryan's, under the state
            #: directory; the tree copy is the snapshot of record.
            #:
            #: **THE SHA IS OF WHAT WAS LOADED, NOT OF THE FILE ON DISK.**
            #: An edit is inert until a gated restart, so a sha read from
            #: disk here would report the pending text as if it were running
            #: -- which is the one question this key exists to answer.
            "bootstrap_files": self._bootstrap_health(),
            "store_socket": str(self.store_server.path) if self.store_server else None,
            # TASK 39 PART F.1/F.3. `store_socket` above is a path and says
            # only that the socket was bound. THIS is the reading: `refused`
            # (a client writing outside its ACL) and `oversize` (a client
            # writing a line the socket will not carry) told apart, plus the
            # limit in force. `StoreServer.refused` has carried the comment
            # "for `/health`" since task 31 and nothing ever read it; on
            # 2026-09-14/15 `oversize` would have counted 304,957 while this
            # endpoint answered `"status": "ok"` and `state.room_now` had been
            # frozen for seventeen hours. A counter with no reader is a check
            # that measures nothing.
            "store_server": self.store_server.snapshot() if self.store_server else None,
            # Task 38 Part B: the body socket's v2 half, and the one place an
            # operator can READ `brain_id` off the running process. It has to
            # be readable somewhere other than a log line, because the value
            # is what goes into the robot's `.env` as `REACHYD_BRAIN_ID`
            # (contract 2.0) and a log rotates. `telemetry` and `look_at` are
            # counters, so "the brain received no pose" and "the brain was
            # never asked" are different readings rather than the same silence.
            # BRIEF 414 (2): perception's phantom candidates, read off the
            # room row perception publishes (the brain never imports it).
            "perception": self._perception_health(),
            "body": {
                **(self.identity.as_dict() if self.identity else
                   {"brain_id": None, "instance_id": None, "source": None}),
                "telemetry": (self.body_telemetry.snapshot()
                              if self.body_telemetry else None),
                "look_at": self.look_at.snapshot() if self.look_at else None,
                "sfx": self.sfx.snapshot() if self.sfx else None,
                # Task 40 Part F: tags sent, tags the prompt's near-miss table
                # mapped, and the values dropped for being outside the eleven
                # -- with the words, because the fix for a dropped value is
                # always a prompt change and a bare count cannot name it.
                "emotion": self.emotion.snapshot() if self.emotion else None,
                # Task 38 Part E.4. THE POINT OF THE COUNTERS IS THAT A RELAY
                # PUSHING NOTHING IS VISIBLE: window 1's whole lesson was that
                # a failure with no surface costs a window. `absent` climbing
                # with `polls` is today's correct reading -- perception ships
                # with `PERCEPTION_GAZE_PATH` unset -- and it reads differently
                # from `stale` (perception writing, its clock stopped) and from
                # `pushed` climbing (flowing). `null` means this brain builds
                # no relay at all (`BRAIN_GAZE_RELAY=0`).
                "gaze_relay": (self.gaze_relay.snapshot()
                               if self.gaze_relay else None),
                # Social autonomy A2: `null` when BRAIN_GAZE_POLICY is off.
                "orient": (self.orient.snapshot() if self.orient else None),
                # Social autonomy A3: `null` only before the build (629: no knob).
                "mood_push": (self.mood_push.snapshot()
                              if self.mood_push else None),
                # Task 39 Part E: the double tap. `detected` beside `fired`
                # beside `toggles` is three different failures told apart --
                # nobody tapped, the warm-up suppressed it, and the gesture
                # fired but the mute did not move.
                "gesture": (self.gesture.snapshot() if self.gesture else None),
                # Task 43 Part A. `period_s` says how often `W` advances at
                # all, `frames_sent` how many rest frames this process has put
                # on the socket, and `depth` what the scalar holds RIGHT NOW --
                # which is the number the whole part exists to stop being a
                # stale 0.0. `frames_sent` flat at 0 with `depth` 0.0 is the
                # healthy awake reading (the emit rule sends nothing while
                # fully awake), and it reads differently from `running: false`.
                "rest_watch": (self.rest_watch.snapshot()
                               if self.rest_watch else None),
                # TASK 145: THE HEAD-SPEED BUDGET'S READER. The cap is
                # enforced on the body (`body/motion/integrator.py:200`,
                # 61.25 deg/s = max(SLEW, ORIENT_SLEW) * HEADROOM 1.75) and
                # it has a deliberate hole: two one-shot gestures are faster
                # than any cap that leaves normal motion alone --
                # `LookVoice("left")` at 125.75 deg/s and
                # `ConfusedShakeVoice` at 335.43 deg/s, both measured -- so
                # they hold a counted `speed_cap_lease` and run uncapped.
                # THE ENTIRE JUSTIFICATION FOR THAT HOLE IS THAT IT IS
                # COUNTED, and until this line the count reached
                # `v2.parse` and stopped: `budget.py:305` wrote
                # `leased_ticks`, `motion/health.py:360` put it under
                # `head_speed`, `v2.py:1076` accepted it, and no human
                # surface in this repo rendered it. That is the shape of
                # `request_success_total{finished_reason="abort"}`,
                # registered and exported and never incremented, and of
                # `lowfire_failopen` reading 0 in every bucket including the
                # outage's.
                #
                # `None` means no `status` frame has arrived at all, which
                # reads differently from a body that is talking and
                # reporting no budget; inside it, `head_speed` is ABSENT
                # rather than zeroed for `camera_detail`'s reason, with
                # `head_speed_expected` and `head_speed_missing` as the
                # version discriminator that makes the absent case
                # judgeable. `moving_ticks` is the denominator and travels
                # with every other counter. See
                # `BodyTelemetry.motion_detail`'s docstring for the three
                # readings and the two ages.
                #
                # AND IT IS RENDERED WITHOUT A CONSOLE CHANGE, which is why
                # 145 item 1 needs no tile: `GET /api/health` embeds this
                # whole dict under `brain` (`console/health.py:340`) and the
                # console's Health page prints the whole object in its "Raw"
                # card (`console/index.html:4771`). No NAMED renderer carries
                # any key of this body block -- 0 hits for `gaze_relay`,
                # `rest_watch`, `sfx`, `telemetry` or `motion_detail` in
                # 4,957 lines -- so a tile would mean a new body-health
                # panel, not a row in an existing one. With the deploy's own
                # step 6 (`bench-archive/body088-20261006/deploy.sh`, which
                # names `moving_ticks` as the denominator and `leased_ticks`
                # as the hole) that is three readers, none of them a grep.
                "motion_detail": (self.body_telemetry.motion_detail()
                                  if self.body_telemetry else None),
                # BRIEF 331: THE DEVICE'S OWN SPEECH FIGURES. Task 40 put
                # `first_speech_sample`, `buffered_samples_at_start` and
                # `device_rate` on the `playback` frame on 2026-09-18 so the
                # brain could write turn-end -> first-heard, and it does:
                # the gateway's `FirstSound` reads them off the raw frame and
                # `gateway_voice/marks.py` writes `eos_to_first_heard_ms` on
                # every reply, which the console's latency series shows. What
                # did not exist was any way to read the figures THAT NUMBER
                # WAS COMPUTED FROM: `v2.parse` dropped all three, so
                # `/health.body` had the counters and not the evidence. 321's
                # rule test declared them OWED by name.
                #
                # `None` means no `playback` frame has reached this process,
                # which is the ordinary state of a quiet robot and is NOT a
                # zero. The five figures `null` inside it means frames are
                # arriving from a body older than task 40 -- honest, nothing
                # to fix. And `first_speech_sample: 0` with a `device_rate`
                # beside it is the HEALTHY reading: no audio of any kind
                # played before the first word, the filler flush working. A
                # zero default would have made the last two one silence,
                # which is `played_s` and results 118 8.5 over again.
                #
                # The two milliseconds are `device_ms`'s, the same function
                # the reply's marks use. One division, two callers.
                "playback": (self.body_telemetry.playback_detail()
                             if self.body_telemetry else None),
                # TASK 140: THE CAMERA FREEZE WATCHER'S READING. `null` means
                # `BRAIN_CAMERA_HEAL` is off and no process on this box is
                # watching for the fault that twice left the robot blind for
                # about a day. Inside it, `reading` is the one field that tells
                # "watching and healthy" from "watching and frozen" from
                # "healed and it worked" from "healed and it did not" from
                # "stopped healing, ceiling hit", and `armed` says whether the
                # POST is live at all. `last_heal` is the OUTCOME row, never
                # the attempt.
                "camera_heal": (self.camera_heal.snapshot()
                                if self.camera_heal else None),
            },
            #: **BRIEF 330: the prompt's own knobs, read from THIS CHILD.**
            #: CLAUDE.md's evidence rule -- "a knob's state is read from the
            #: running child (`/health`, environ), never a brief or a default"
            #: -- and `BRAIN_CONTEXT_LAST_THOUGHT` defaults ON, so a child
            #: taking the code default has the name ABSENT from its environ and
            #: there is nowhere else the setting could be read from. The
            #: reader is `brain.context.blocks.last_thought_on`, the same
            #: function `ContextAssembler.build` calls, so the surface and the
            #: behaviour cannot disagree about what the operator set.
            #: BRIEF 436: `seal`, what the stable prefix's elastic span gave up
            #: so the bootstrap seal could land on its lower boundary
            #: (`HEALTH_CONTEXT_SEAL_KEYS`).
            "context": {"last_thought": _blocks.last_thought_on(),
                        "seal": (self.assembler.seal_health() if self.assembler is not None
                                 else {"elastic_trimmed": 0, "elastic_span": None})},
            # Task 11 Part D: what the stable prefix carries beyond the
            # bootstrap files, and when it was last rebuilt.
            "prelude": {
                "service_day": str(self.prelude.service_day) if self.prelude else None,
                "tokens": self.prelude.tokens if self.prelude else None,
                "files": [p.name for p in self.prelude.files] if self.prelude else [],
                # BRIEF 404: `## On my mind`, what it carries and its re-seal.
                "reseals": self.mind_reseal.reseals if self.mind_reseal else 0,
                "on_my_mind": self._on_my_mind_health(),
            },
            "rewarm": self.rewarm.as_dict() if self.rewarm else None,
            # Task 13 Part E: the session's replayed conversation in the stable
            # prefix. `session`, `turns`, `tokens`, `blocks`, `sealed_at` and
            # `reseeds` are the brief's six; `enabled: false` is
            # `BRAIN_HISTORY=0` and means the prompt carries no history at all.
            "history": (
                self.assembler.history_health(self.config.session_id)
                if self.assembler is not None
                else {"enabled": False, "session": self.config.session_id,
                      "turns": 0, "tokens": 0, "blocks": 0,
                      "sealed_at": None, "reseeds": 0}
            ),
            "history_reseed": self.history_reseed,
            # Task 14 Part E.2: the last summary call under the `per_turn`
            # layout. `None` under `spend_down`, which makes no model call.
            "history_summary": self.history_summary,
            # Task 11 Part B: which gates are live, and in which mode. A
            # `shadow` gate records its ruling and admits the turn anyway.
            "gates": {
                "rest": self.gates.config.rest_mode if self.gates else None,
                "floor": self.gates.config.floor_mode if self.gates else None,
                #: TASK 228: the fourth gate, beside its three siblings, so a
                #: reader of this block sees the whole stack and not the three
                #: that existed when it was written. It is the only one whose
                #: default is `enforce`.
                "addressing": self.gates.config.addressing_mode if self.gates else None,
                #: BRIEF 359: `bid_no_window` and `reply_refused_no_who`. HERE
                #: and not on `/health.social.addressing` as the brief asks:
                #: 228's health arm pins that block's exact key set and is not
                #: this brief's to edit. None with no gate stack -- not a zero.
                "addressing_counts": (self.gates.addressing_counts()
                                      if self.gates else None),
                "wake_names": list(self.gates.config.wake_names) if self.gates else [],
                #: 228 STEP 1b, results 228's 6.5 part (c): THE FIELD THAT IS
                #: ABOUT THE QUESTION, beside the one that is not.
                #: `wake_names` is correct about its own subject -- the
                #: canonical wake names -- and a reader consulting it to
                #: explain why a conversation OPENED gets a wrong answer,
                #: because the addressing gate matches
                #: `(*config.all_names, ADDRESSING_ROBOT_TOKEN)`: the seeded
                #: ASR aliases and `robot` as well. Both live opens on gx10-1
                #: matched `robot`, so the field a reader consults did not
                #: contain the value that caused them.
                #:
                #: Widening `wake_names` was the obvious repair and is the
                #: wrong one: it would make a correct field wrong about its
                #: own subject so that it could answer a question it was
                #: never asked -- results 253 section 7.6's shape worn as a
                #: cure. A second field, whose subject IS "what opens a
                #: conversation", is the cure.
                #: 2026-10-23: read from `GateConfig.addressing_openers`, the
                #: one owner, and NOT rebuilt here. This was a second inline
                #: spelling of the gate's own matcher expression, equal today
                #: and with nothing to red if it drifted.
                "addressing_openers": (
                    list(self.gates.config.addressing_openers)
                    if self.gates else []
                ),
                "silence_hold": bool(self.config.silence),
                #: TASK 171. `asleep` is the ONE predicate every producer reads
                #: (`RestScalar.asleep`: enabled and resting or any depth), and
                #: `asleep_refusals` counts the robot-origin turns the gate has
                #: refused for it, BY TRIGGER -- "it tried to act in its sleep"
                #: and "which part of it tried" are different questions. Both
                #: are 0 / empty until Ryan next asks it to sleep, so a zero
                #: here is an instrument that has not fired, not a pass.
                "asleep": bool(self.gates.rest.asleep) if self.gates else None,
                "asleep_refusals": dict(self.gates.asleep_refusals) if self.gates else {},
            },
            # Task 10 Part D / task 11 Part F, added by the addendum's flip:
            # the decode path this process is on. `mode` is `BRAIN_DECODE_PACING`
            # as the process read it -- an unknown value reads as `off`
            # (`turn/pacing.py:299`), so this is the mode in force and not the
            # string in the env file. The other three are `first_clause_hold`'s
            # knobs: `request1_max_tokens` is the ceiling request 1 is issued
            # with (`burst_tokens` with the abort on, `hold_request1_tokens`
            # with it off), which is why it is reported rather than both.
            #: TASK 360: the post-tool re-say guard's knobs, its verdict counts
            #: since start and the last turn's verdict. `None` before `start()`.
            "turn": {
                "echo_guard": (self.engine.echo_guard_health()
                               if self.engine is not None else None),
                #: BRIEF 672: the speculative start's counters (started,
                #: adopted, aborted by cause, ms saved) since start.
                "speculation": (self.engine.speculation_health()
                                if self.engine is not None else None),
            },
            "decode_pacing": {
                "mode": pacing.mode,
                "hold_max_s": pacing.hold_max_s,
                "abort": pacing.hold_abort,
                "request1_max_tokens": pacing.request1_max_tokens,
                # `BRAIN_FIRST_CLAUSE_RELEASE`, task 12: how the hold notices
                # the first audio, `poll` (the 0.25 s wait task 11's addendum
                # measured) or `event` (on the mark). Reported for the same
                # reason the rest of this block is -- a flipped knob must be
                # readable from the running process, not inferred from a turn.
                "release": pacing.hold_release,
                # The arrival greeting's continuation bound, as its two terms
                # rather than as a number: the bound itself is per turn
                # (`max(floor, k * that turn's first clause)`) and lands on the
                # `decode_pacing` ledger row, so what a process can report
                # before any turn has run is the pair it will compute from.
                # Here for the same reason as the four above -- a knob only a
                # restart can move must be readable off the running process.
                "greeting_bound_k": pacing.greeting_bound_k,
                "greeting_bound_floor_chars": pacing.greeting_bound_floor_chars,
            },
            # Task 40, 2026-09-17, and here for that same reason: reasoning on
            # the interactive turn is a knob, it changes the templated prompt,
            # and a restart is the only way to move it. Read off the ENGINE
            # where there is one, so this is what the process is sending and
            # not what its config object was built with; before `start()` it
            # falls back to the config, like `decode_pacing` above.
            "thinking": {
                "enabled": bool(
                    self.engine.thinking if self.engine is not None
                    else self.config.thinking
                ),
                "budget": int(
                    self.engine.thinking_budget if self.engine is not None
                    else self.config.thinking_budget
                ),
            },
            # Task 11 Part C: recall, and WHICH embedder this box got.
            # `available: false` with `model: "hash"` means the snapshot is
            # missing and recall's vector leg is word-hashing, not retrieval.
            "recall": dict(self.embedder_info),
            # Task 12 Part B/C/D: what the model can actually call right now.
            # `families` is what is registered *at this moment*, so an
            # integration that has just gone unreachable is visible here as its
            # family disappearing, and `integrations` says why.
            "tools": {
                "count": len(self.tools) if self.tools is not None else 0,
                "families": list(self.tools.families()) if self.tools is not None else [],
                "core_families": list(self.tool_families),
                "names": list(self.tools.names()) if self.tools is not None else [],
                "max_iterations": self.config.tool_max_iterations,
                #: BRIEF 406: recall's two whole-day budgets, read from the
                #: module this child imported (his turn 6k, any other 2.5k).
                "recall_budgets": _recall_budgets(),
            },
            "integrations": (
                self.integrations.health() if self.integrations is not None else None
            ),
            # Task 14 Part F.6: the gateway's ambient registry -- the
            # priority-1 Tier A calls that are out RIGHT NOW, and the ones a
            # voice turn has aborted, by consumer. `in_flight` is what
            # `RunEngine.submit` would abort if a person spoke this instant,
            # and it is the one thing about the yield rule's second half that
            # cannot be read from the ledger after the fact.
            "ambient": {
                "in_flight": (self.gateway.ambient_in_flight()
                              if hasattr(self.gateway, "ambient_in_flight") else []),
                "aborts": dict(getattr(self.gateway, "ambient_aborts", {}) or {}),
                # Task 18 Part E: the aborts NOT made, by consumer, because
                # the call was past its prefill and had asked to be exempt.
                "exempted": dict(getattr(self.gateway, "ambient_exempted", {}) or {}),
                # TASK 112 C.7.2: the deferrals DROPPED, by consumer -- the work
                # the hold was holding when a voice turn arrived, which the
                # turn's own prefill then does instead.
                #
                # THE OTHER HALF OF THE SAME RULING, and it was the half with no
                # witness. The comment above says `aborts` is the one thing
                # about the yield rule's second half that cannot be read from
                # the ledger after the fact; `gateway.ambient_dropped` was in
                # the same position and worse off, exposed on no route, in no
                # ledger row and in no state row, so the only trace a drop left
                # was `gateway.py`'s `log.info` in `brain.log` -- a file that
                # carries Ryan's transcripts and may be read as counts or a
                # restricted cut, never raw. C.7 fixed a defect that had stopped
                # this path running at all (`for consumer in stopped:` rebinding
                # the `consumer` parameter that the next line tests for None),
                # and the fix's only live confirmation is a voice turn cutting
                # an ambient call. A quantity that costs nothing to keep is kept
                # BEFORE that window, not wanted after it.
                "dropped": dict(getattr(self.gateway, "ambient_dropped", {}) or {}),
            },
            # Task 14 Part C: the inner-voice loop. `enabled: false` with no
            # other key is `BRAIN_MIND_LOOP=0`, which is the pre-slice brain.
            "mind": (
                self.mind.health()
                if self.mind is not None
                else {"enabled": False, "reason": "BRAIN_MIND_LOOP=0 or unavailable"}
            ),
            # TASK 149 SIDE: the social layer, whose counters had no surface at
            # all until this key -- see `social_health` for why its absence was
            # worse than a gap. The hold counters are HERE and their refusals are
            # on `body.gaze_relay.counters.hold_*` deliberately (task 146 item 1:
            # the relay owns the bound, and a second copy would be a second thing
            # to keep equal), so the pair is read across the two blocks.
            "social": self.social_health(),
            #: BRIEF 457 (7): the subconscious -- enabled, its last pass and
            #: last error, today's count by kind, and what waits.
            "subconscious": self._subconscious_health(),
            # Task 18 Part A: the night. `window` and `target_date` are the
            # service day this window is for (the 04:00 boundary rule), and
            # every faculty's state, timing and outcome comes from the `jobs`
            # rows stamped per (faculty, target date) -- so a brain restarted
            # after the window still reports the night it ran.
            "nightly": (
                self.nightly.health()
                if self.nightly is not None
                else {"enabled": False, "reason": "BRAIN_NIGHTLY=0 or unavailable"}
            ),
            "views_dir": str(self.views.directory) if self.views else None,
            # Task 13 Part A: whether the console API is mounted, and the
            # event ring behind `GET /api/events`. `mounted: false` with
            # `token: false` is the documented state of a brain started with
            # no `CONSOLE_TOKEN`, not a fault.
            "console": {
                "mounted": self.console is not None,
                "token": bool(self.config.console_token),
                "enabled": bool(self.config.console),
                "events": self.events.health() if self.events is not None else None,
            },
            "voice": {
                "path": self.config.voice.path if self.config.voice else None,
                "enabled": bool(self.config.voice and self.config.voice.enabled),
                "drive_turns": bool(self.config.voice and self.config.voice.drive_turns),
                "port": self.config.voice.port if self.config.voice else None,
                "stt_url": self.config.voice.stt_url if self.config.voice else None,
                # TASK 39 PART E. **THE MICROPHONE-INGEST COUNTER, IN ONE
                # CALL.** Bytes that ARRIVED per socket and per second, which
                # `Session.on_binary` counted nowhere until this part -- the
                # only ingest measurement available on 2026-09-15 was `ss -tni`
                # against the kernel's socket counters (28.3 kB/s sustained,
                # 67 MB cumulative; `bench/39/gx10-1/partA/
                # 01-mic-ingest-rate.txt`), which measures a box and not a
                # session and cannot be read without a shell on the host.
                #
                # `null` HERE MEANS NOT MEASURED, and it is the only thing that
                # does: with the gateway unmounted there are no sockets and no
                # counters, so a `0` would be a claim nobody made. With it
                # mounted, `measured_s` is what separates a real zero from an
                # untested one (`gateway_voice/ingest.py`).
                "mic_ingest": (
                    INGEST.snapshot()
                    if (self.config.voice and self.config.voice.enabled)
                    else None
                ),
                # Which sessions report a playback position, and from which
                # source. A session sitting on `buffer` or `unread` is one
                # whose position votes are abstaining in the barge-in and echo
                # gates, and that has to be readable without opening the body's
                # own status page (`gateway_voice/playback.py`).
                "playback": (
                    VOICE_PLAYBACK.snapshot()
                    if (self.config.voice and self.config.voice.enabled)
                    else None
                ),
                # 2026-10-13: `on_speech` callbacks ACCEPTED WITHOUT a verified
                # signature (`gateway_voice/driven.py:_accept_on_speech`). The
                # arity check refuses a callback that cannot take
                # `(active, reason, run_id)` at the wire, because one that
                # cannot raises into `_speech`'s `except Exception` and the 6.1
                # speech hold is then never taken at all -- measured. An
                # UNINSPECTABLE callable is accepted instead of refused, since
                # refusing a working callback would be a new outage, and that
                # fail-open path is counted here rather than left invisible.
                # `{}` is the ordinary state and means every callback wired in
                # this process had its signature read. A NESTED key, so no
                # `HEALTH_WRITES` entry: that surface is asserted equal to this
                # method's TOP-LEVEL keys.
                "on_speech_unverified": on_speech_unverified(),
                # BRIEF 663: clause 0 sent to the voice model before the Pi's
                # driven socket attached -- started, adopted by its socket, cut
                # differently there (`mismatch`), or dropped unheard
                # (`cancelled:<why>`, `expired`). Nested, so no HEALTH_WRITES.
                "first_clause_presynth": presynth_counts(),
                # BRIEF 673: Tier B calls aborted while clause 0's voice
                # request left, re-issued at its first byte (or held by 6.1),
                # and the re-issued judgements in time for the reply or too
                # late. Nested, so no HEALTH_WRITES.
                "tier_b_yield": TIER_B_YIELD.health(),
                # TASK 44: is the emotion anchor carrying traffic? `taken` is
                # tags the speaking socket will date against its own audio;
                # `unclaimed` is tags that went out at once, which is correct
                # for every session with no voice socket and is the reading
                # that would show the restoration silently not running.
                #
                # 2026-09-18: and `declines` says WHICH GUARD refused, one
                # counter per guard, because `offered 3, taken 0, unclaimed 3`
                # was the entire live record of the night the anchors never
                # engaged -- "nothing was listening" and "the socket said no"
                # summed into one number, and they had different fixes.
                # `held`/`late` are the registry's hold: offers kept for a
                # socket whose per-reply request had not arrived yet, and the
                # ones a run's terminal had to release undated.
                "anchors": (
                    VOICE_ANCHORS.snapshot()
                    if (self.config.voice and self.config.voice.enabled)
                    else None
                ),
                # TASK 40 PART B3. **VAD EVENTS PER TURN, SO THE NEXT CAPTURE-
                # GAIN DRIFT IS A NUMBER AND NOT A REPORT FROM RYAN.** Silero
                # decides on an ABSOLUTE threshold while STT normalises, so a
                # microphone 60 dB down leaves every other instrument on this
                # page reading healthy -- bytes arriving, nothing dropped,
                # nothing muted, the model loaded -- and only this ratio
                # moves. On 2026-09-15/16 it would have read 0.0 for five
                # hours with `turns` climbing and `reasons.partial_stall`
                # taking every one (`docs/rules/body-audio.md` section 21).
                #
                # `null` HERE MEANS NO TURN HAS ENDED, the way `mic_ingest`'s
                # `null` means no socket: a ratio with no denominator is not
                # zero. Read `recent_per_turn`, not `per_turn` -- a lifetime
                # mean over a twelve-hour process dilutes exactly the drift
                # this exists to show.
                "vad_per_turn": (
                    VAD_TURNS.snapshot()
                    if (self.config.voice and self.config.voice.enabled)
                    else None
                ),
                # TASK 54 PART B.5: THE ONSET WRITER'S LAST STAMP. The brain's
                # half of the channel, so "is the publisher alive and what did
                # it last say" is answerable without reading a file on tmpfs
                # and without asking perception. `gap_ms` is the wall distance
                # between the first voiced frame and the VAD open on the LAST
                # onset -- the quantity results 54 A.1 records as never having
                # been instrumented, and whose 96 ms floor is arithmetic.
                "speech_onset": onset_writer().snapshot(),
                # BRIEF 328: THE SPEAKING WRITER'S OWN COUNTERS, which had no
                # reader at all. `SpeakingWriter.describe()` had exactly one
                # caller in `brain/` -- `social/scene.py`, for `busy` alone --
                # so `writes`, `write_errors`, `skipped_unchanged`, the two
                # hooks' `bound`/`fired`/`errors` and 328's own
                # `skipped_foreign_run` were written, correct and readable
                # nowhere: `MomentTask.describe()`'s task 139 fault, one module
                # over. `skipped_foreign_run` above zero is a session whose
                # sockets overlapped and whose reply kept its end; `ended_bound`
                # false with `writes` climbing is the unwired-hook fault 260's
                # own docstring names. A NESTED key, so no `HEALTH_WRITES`
                # entry: that surface is asserted equal to this method's
                # TOP-LEVEL keys.
                #
                # UNCONDITIONAL, as `speech_onset` above is: the writer is the
                # process's and exists whether or not the gateway is mounted,
                # and a `None` here would make "no socket ever opened"
                # indistinguishable from "the publisher is unbound".
                "speaking": speaking_writer().describe(),
                # BRIEF 388: gateway barges by what decided them (`onset`,
                # `partial`, `commit`), and replies never spoken -- the body's
                # own refusals (`speaker_report` `end_reason: refused`, body
                # 0.8.17) beside the brain's sight of a final run no socket
                # ever took (`driven.RunObserver._begin`), the one that reads
                # the fault on an older body. UNCONDITIONAL, like `speaking`:
                # process counters, zero until something happens. A NESTED
                # key, so no `HEALTH_WRITES` entry.
                "barges": VOICE_SPEECH_COUNTS.snapshot(),
                # BRIEF 400: brackets the speech path removed that are not
                # tags, by lowercased token (`whisper: 7`), and `[EMOTION:x]`
                # values outside the eleven, by value -- what the model wants
                # to say in brackets. Process counters, `{}` until it does;
                # nothing goes to the ledger. NESTED keys, so no
                # `HEALTH_WRITES` entry.
                **BRACKET_COUNTS.snapshot(),
                # BRIEF 398: spoken robot replies the deliverer refused for
                # restating a directive (`speech.refused_directive` rows), and
                # how many of those it retried once with the directive
                # removed. Process counters, zero until it happens. NESTED
                # keys, so no `HEALTH_WRITES` entry.
                **DIRECTIVE_COUNTS.snapshot(),
                # BRIEF 710: committed turns whose second listen was refused
                # for letters outside the Latin script (Cyrillic over his
                # English); the first listen's text stood. Process counter,
                # zero until it happens; the row half is `stt_source`
                # `second_pass_not_latin`. NESTED key, no `HEALTH_WRITES`.
                **SECOND_PASS_REFUSALS.snapshot(),
                # BRIEF 710b: the model id the second listen's server last
                # answered at `/v1/models` (`None` before a read, or with the
                # second pass off). NESTED key, no `HEALTH_WRITES`.
                **SECOND_PASS_SERVED.snapshot(),
            },
        }

    async def before_drain(self) -> None:
        """BRIEF 390: what must end BEFORE uvicorn drains its connections.

        Called by `draining_server` at the top of uvicorn's `Server.shutdown`,
        ahead of `timeout_graceful_shutdown` (`DEFAULT_SHUTDOWN_DRAIN_S`) and
        long before this brain's own `shutdown` (the lifespan teardown, which
        uvicorn runs only after the drain). Two things, each a loop turn:

          * the console's SSE streams are ended (`EventBus.close_streams`). A
            stream never ends on its own, so a console open at the stop was
            cancelled at the drain's timeout and wrote `Cancel 1 running
            task(s)` and `Exception in ASGI application` at ERROR -- at every
            routine restart since a console was left open;
          * the gaze relay stops polling. The robot's socket is about to close
            and perception may already be stopped (`tools/restart_ordered.py`
            stops it first), so there is nothing left to relay and nothing to
            report a silence about. `shutdown` stops it again; `stop` is
            idempotent.

        Never raises: a failure here is a line, and the drain goes on.
        """
        closed = 0
        if self.events is not None:
            try:
                closed = self.events.close_streams()
            except Exception:  # noqa: BLE001 - the drain still has to run
                log.warning("brain: the console streams could not be closed "
                            "before the drain", exc_info=True)
        if self.gaze_relay is not None:
            with contextlib.suppress(Exception):
                await self.gaze_relay.stop()
        log.info("brain: before the drain: %d console stream(s) ended, gaze "
                 "relay stopped", closed)

    async def shutdown(self) -> None:
        """The whole of SIGTERM-to-exit, under one deadline. Task 36 Part A.2.

        The order is the one the unit's header has always claimed: the
        scheduler stops, a warm in flight is cancelled, every live run is
        aborted, the pools and the sockets close, the store is flushed and
        closed. What is new is that it is BOUNDED and that it says where it
        got to. Nothing in `stop()` was time-bounded before -- every step sits
        under `contextlib.suppress(Exception)`, which bounds errors and not
        time -- so one step that never returned was a process that never
        exited, and the only thing that ever ended it was SIGKILL.

        **It always returns.** On the deadline the remaining work is cancelled
        and the fact is logged at ERROR with the step it died on, because a
        brain that exits late and loudly is strictly better than one that is
        killed silently: SQLite is crash-safe either way (results 35), and
        the difference between the two is whether the next person knows which
        step to read. `_step` is that record.
        """
        budget = max(0.1, float(self.config.shutdown_timeout_s)
                     - float(self.config.shutdown_drain_s))
        began = time.monotonic()
        self._shutdown_step = "start"
        try:
            await asyncio.wait_for(self._teardown(), timeout=budget)
        except TimeoutError:
            log.error(
                "brain: shutdown did not finish inside its %.1f s budget; "
                "last step %r, abandoning the rest and exiting (task 36 A.2)",
                budget, self._shutdown_step,
            )
        except Exception:  # noqa: BLE001 - a failed teardown is still an exit
            log.exception("brain: shutdown failed at step %r", self._shutdown_step)
        log.info(
            "brain: shutdown finished in %.3f s (budget %.1f s, last step %r)",
            time.monotonic() - began, budget, self._shutdown_step,
        )

    async def _teardown(self) -> None:
        """The steps, in order, each naming itself before it runs."""
        self._shutdown_step = "scheduler"
        if self.scheduler is not None:
            await self.scheduler.stop()
        self._shutdown_step = "warm"
        if self.boot_probes is not None:
            # 252: stopped before the warm loop for no reason but symmetry
            # with the order they were started in.
            await self.boot_probes.stop()
        # BRIEF 426: a cancel into its sleep or into a re-verification's read.
        if getattr(self, "engine_reverify", None) is not None:
            await self.engine_reverify.stop()
        if self.mind_reseal is not None:
            # BRIEF 404: a cancel into the poll's sleep or into a re-seal's
            # warm; `stop()` always returns.
            await self.mind_reseal.stop()
        if self.periodic_warm is not None:
            # TASK 46 ITEM 3, beside the two tasks below and for their reason:
            # a warm in flight must not hold "Waiting for application
            # shutdown" open. The cancel lands either in the tick's sleep or
            # in the gateway stream, and `stop()` always returns.
            await self.periodic_warm.stop()
        judge = getattr(self, "curiosity_answers", None)
        for task in (self._warm_task, self._warm_resume, self._warm_voice_waiter,
                     self._engine_verify_task, self._boot_tracebacks_task,
                     getattr(self, "_boot_engine_task", None),
                     getattr(self, "_warm_memory_task", None),
                     #: BRIEF 864: the day's meaning job.
                     getattr(self, "_page_rows_task", None),
                     #: BRIEF 869: the day's first card.
                     getattr(self, "_page_card_task", None),
                     #: BRIEF 638: the one-time pass and a judgement in flight.
                     getattr(judge, "sweep_task", None), getattr(judge, "task", None)):
            # Task 18: the deferred warm's resume task is cancelled with the
            # startup warm, and for the same reason -- a warm in flight must
            # not hold "Waiting for application shutdown" open.
            if task is not None and not task.done():
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await task
        #: BRIEF 908: the warms' reads (`_warm_reads`) in flight return here,
        #: inside the budget, and a new one is refused (as 892 holds the
        #: mind's threads at `stop.mind`).
        with contextlib.suppress(Exception):
            await self._hold("warm").stop()
        self._shutdown_step = "gaze_relay"
        if self.gaze_relay is not None:
            # Task 38 Part E.4, and it is here for task 36 Part A.2's reason:
            # every step in this teardown must RETURN. This one cancels a task
            # whose only await is a sleep and joins it, which is a loop turn;
            # it is before `stop()` so the relay cannot push into a hub whose
            # clients are being closed underneath it.
            await self.gaze_relay.stop()
        self._shutdown_step = "rest_watch"
        if self.rest_watch is not None:
            # Beside the relay and for its reason: a cancel into a sleep, and
            # before `stop()` so it cannot push into a hub whose clients are
            # being closed underneath it.
            await self.rest_watch.stop()
        self._shutdown_step = "camera_heal"
        if self.camera_heal is not None:
            # Beside the rest watcher. The cancel can land inside a
            # `to_thread` holding a heal in progress, which is why `stop`
            # suppresses and returns rather than waiting: a teardown must not
            # block on the daemon's 30 s stop budget.
            await self.camera_heal.stop()
        self._shutdown_step = "body_app_start"
        if self.body_app_start is not None:
            await self.body_app_start.stop()
        self._shutdown_step = "social_settling"
        if self.social_moment_task is not None and callable(
                getattr(self.social_moment_task, "aclose", None)):
            #: BRIEF 693 (b): a remark still following its audio is a task of
            #: the moment's own; cancelled here, above the store's close.
            await self.social_moment_task.aclose()
        self._shutdown_step = "social_scene"
        if self._social_scene_task is not None:
            # The feed is detached FIRST, because `Store` has no unregister and
            # the hook would otherwise keep filling an unbounded queue that no
            # longer has a drainer. Then the cancel, which is a loop turn: the
            # task's only await is the queue.
            self.social_scene_feed.detach()
            if not self._social_scene_task.done():
                self._social_scene_task.cancel()
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await self._social_scene_task
        self._shutdown_step = "gates"
        if self.gates is not None:
            #: TASK 335: the gate's shadow asks are background tasks whose
            #: last act is a `store.append`, so they are cancelled HERE --
            #: above `stop()`, which closes the store underneath them. The
            #: cancel lands in a `to_thread` await or in the row write and
            #: `aclose()` always returns, which is this teardown's one rule.
            await self.gates.aclose()
        self._shutdown_step = "body_telemetry"
        if self.body_telemetry is not None and hasattr(self.body_telemetry, "flush"):
            #: BRIEF 573: the pose and edge rows handed to the telemetry's
            #: worker land before `stop()` closes the store. Bounded (1 s) and
            #: awaited off the loop; it always returns.
            await asyncio.to_thread(self.body_telemetry.flush, 1.0)
        self._shutdown_step = "stop"
        await self.stop()

    async def warm_store_reads(self) -> int:
        """BRIEF 793 (2): `Store.warm_readers` awaited on a worker thread.

        Live 2026-12-04, the first turn after the 17:41:30Z boot made eight
        store reads on the loop (the reaction's decision through the
        read-ahead's door: `state` gets, `his_turn_ts`, the `social` ledger,
        `entities`) and the console tap held it 401 ms in a `get`, each on a
        read connection opened on first use (`sqlite_vec` loaded, the schema
        parsed). `_lifespan` awaits this before the socket answers: the
        loop runs on, and the first turn finds the pool open and warm.
        Returns the connections warmed; 0 with no store. Never raises."""
        store = self.store
        warm = getattr(store, "warm_readers", None)
        if warm is None:
            return 0
        try:
            return int(await asyncio.to_thread(warm))
        except Exception:  # noqa: BLE001 - a cold pool is the pre-793 boot
            log.warning("store: the read pool was not warmed at boot", exc_info=True)
            return 0

    async def warm_memory_boot(self) -> bool:
        """BRIEF 799c: `WarmMemory.boot` awaited on a worker thread, at most
        `warm_memory.BOOT_WAIT_S`. Live 12-05 the keeper, started with the
        boot's other work, was ready 7,063 ms (05:33Z) and 6,359 ms (05:48Z)
        after it began: its 37,000 row-by-row reads each waited for the GIL
        behind the boot's threads. One read per kind, begun before anything
        else starts, is ready before the socket answers; past the bound the
        socket answers and the keeper finishes it. True when ready. Never
        raises."""
        warm = getattr(self, "warm_memory", None)
        boot = getattr(warm, "boot", None)
        if not callable(boot):
            return False
        from .context.warm_memory import BOOT_WAIT_S

        try:
            #: BRIEF 892: the load's thread is the warm memory's work: a boot
            #: past its bound or cancelled leaves it running, and
            #: `stop.warm_memory` awaits it before the store closes.
            with _holders.bound(self._hold("warm_memory")):
                return bool(await asyncio.wait_for(asyncio.to_thread(boot), BOOT_WAIT_S))
        except TimeoutError:
            log.warning("warm memory: the boot load passed %.0f s; the socket answers "
                        "and the keeper finishes it", BOOT_WAIT_S)
        except Exception:  # noqa: BLE001 - the keeper loads it then
            log.warning("warm memory: the boot load failed", exc_info=True)
        return False

    def _start_loop_watch(self) -> Any:
        """BRIEF 488 (2): arm `LoopLagWatch` on the running loop, or nothing.

        Two boots running held the loop about 2.6 s in their second minute
        (04:19:05.954-08.921Z and 05:25:09.117-12.352Z, 2026-11-15) and the
        log could not say what. This names the callee on the next boot.
        """
        from .loop_watch import LoopLagWatch

        if self.loop_watch is None:
            self.loop_watch = LoopLagWatch(threshold_ms=self.config.loop_lag_ms,
                                           ready=lambda: bool(self.ready),
                                           on_reply_hold=self._record_loop_reply_hold)
        self.loop_watch.start()
        return self.loop_watch

    def _wire_reply_watch(self) -> None:
        """BRIEF 616: the speech hold tells the loop watch whose reply is coming,
        so from a reply's rise to its last audio a hold of one audio block is a
        row (`_record_loop_reply_hold`). `_lifespan` calls it beside 612's
        collector. Nothing to wire: nothing changes."""
        scheduler = getattr(self, "scheduler", None)
        hold = getattr(scheduler, "speech_hold", None)
        if hold is not None and self.loop_watch is not None:
            hold.loop_watch = self.loop_watch

    def _record_loop_reply_hold(self, row: dict[str, Any]) -> None:
        """BRIEF 616: one `loop.reply_hold` ledger row. On the loop watch's
        thread, never the loop's; raises to the watch, which logs it."""
        from .row_keys import LOOP_REPLY_HOLD_SOURCE

        store = self.store
        if store is None:
            return
        store.append("ledger", {"source": LOOP_REPLY_HOLD_SOURCE, "json": row},
                     writer="brain.loop_watch")

    async def _warm_reads(self, session: str) -> dict[str, Any]:
        """BRIEF 908: the warm's live reads (905's `read_ambient`, on a worker),
        as the work of the holder `warm`. A warm cancelled at the stop leaves
        its thread running (12-09 03:14:27Z: the stop overran its 3.0 s at
        `stop.warm_memory`, the first since 892); the `warm` step awaits it
        inside the budget, and once that stop has begun the read is refused
        (`HolderStopped`, raised) so none starts late."""
        from .context.assembly import read_ambient

        with _holders.bound(self._hold("warm")):
            return await read_ambient(self.assembler, WARM_TEXT, session_id=session)

    def _hold(self, name: str) -> Any:
        """BRIEF 878: the holder `stop.<name>` awaits; work started inside
        `_holders.bound(self._hold(name))` is counted under it."""
        hold = self._holds.get(name)
        if hold is None:
            hold = self._holds[name] = _holders.Holder(name)
        return hold

    async def stop(self) -> None:
        """Abort every run, close the pools, the socket and the store. Idempotent."""
        if self._stopped:
            return
        self._stopped = True
        self._shutdown_step = "stop.loop_watch"
        if self.loop_watch is not None:
            with contextlib.suppress(Exception):
                self.loop_watch.stop()
        self._shutdown_step = "stop.realign"
        if self._realign_task is not None and not self._realign_task.done():
            # It may be asleep on the throttle, and it would otherwise outlive
            # the gateway it is about to warm through.
            self._realign_task.cancel()
        if self._history_task is not None and not self._history_task.done():
            # Same: a history reseal asleep on its own throttle.
            self._history_task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                # Task 36 Part A.1: this awaited `self._realign_task`, the
                # task the branch ABOVE cancels, and when that one was `None`
                # the `await None` raised TypeError into the `suppress
                # (Exception)` beside it -- so the history reseal was
                # cancelled and never awaited, and the mistake could not be
                # seen. It is not what held the loop; it was found reading for
                # what did.
                await self._history_task
        #: BRIEF 900: a landed warm in flight, likewise, before the gateway.
        for _key, landed in list(self._landed_flights.values()):
            if not landed.done():
                landed.cancel()
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await landed
        #: BRIEF 878: every other holder of the store, each its own step: its
        #: tasks cancelled and awaited, and the threads its work started
        #: (`_hold`) awaited, refusing new ones. Before the gateway closes, so
        #: a call in flight is cancelled rather than failed into a row.
        for name in HELD_STOPS:
            self._shutdown_step = f"stop.{name}"
            with contextlib.suppress(Exception):
                await _stop_held(getattr(self, name, None), self._holds.get(name))
        self._shutdown_step = "stop.integrations"
        if self.integrations is not None:
            with contextlib.suppress(Exception):
                await self.integrations.aclose()
        self._shutdown_step = "stop.engine"
        if self.engine is not None:
            with contextlib.suppress(Exception):
                await self.engine.aclose()
        self._shutdown_step = "stop.voice_engines"
        for engine in (self.tts, self.stt):
            if engine is not None:
                with contextlib.suppress(Exception):
                    await engine.aclose()
        self._shutdown_step = "stop.gateway"
        if self.gateway is not None:
            with contextlib.suppress(Exception):
                await self.gateway.aclose()
        self._shutdown_step = "stop.store_socket"
        if self.store_server is not None:
            with contextlib.suppress(Exception):
                await self.store_server.stop()
        #: BRIEF 878: the mind loop. `scheduler` cancelled its jobs; a job's
        #: `to_thread` runs on after the cancel (12-07 17:54:53Z: `mind.mood`
        #: and `mind.taste` read after `stop.store`). Its threads return here,
        #: and a new one is refused. Before the views: a mind write renders.
        self._shutdown_step = "stop.mind"
        if self.mind is not None and callable(getattr(self.mind, "aclose", None)):
            with contextlib.suppress(Exception):
                await self.mind.aclose()
        self._shutdown_step = "stop.views"
        if self.views is not None:
            #: BRIEF 483: the views stop BEFORE the store. A write's hook can
            #: be rendering on another thread; closing the db under it was
            #: "views: STORY.md could not be rendered" (gx10-1, 2026-11-15
            #: 00:51:09Z). `stop` waits for that render and makes the rest inert.
            with contextlib.suppress(Exception):
                self.views.stop()
        #: BRIEF 867 (rider): a nightly leg still running in its thread ends
        #: unstamped (resumed at the next start), never stamped after the store
        #: has closed (12-07 11:28:50Z "Cannot operate on a closed database").
        self._shutdown_step = "stop.nightly"
        if self.nightly is not None:
            with contextlib.suppress(Exception):
                self.nightly.close()
        #: BRIEF 878 (798b (3)'s drain, now its own step): the writer refuses
        #: new writes FIRST, then drains, so every write queued before its stop
        #: lands and none queues behind the drain to run after `close` (12-07
        #: 17:54:53Z's lost row). No timer of its own: `shutdown`'s budget.
        self._shutdown_step = "stop.store_writer"
        if self.store is not None:
            from .store.read_ahead import stop_store_writer

            with contextlib.suppress(Exception):
                await stop_store_writer()
        self._shutdown_step = "stop.store"
        if self.store is not None:
            self.store.close()
        log.info("brain stopped")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="brain",
        description=(
            "The Hexapod brain: one asyncio process serving body protocol v1 "
            "on /robot, backed by the store and the model gateway."
        ),
        epilog=(
            "Configuration comes from the process environment, then --env-file "
            "(default .env), then the built-in defaults. Every setting has a "
            "BRAIN_* name; see deploy/brain.env.example."
        ),
    )
    parser.add_argument(
        "--host",
        default=None,
        help=(
            f"bind address, or several separated by commas -- one listening "
            f"socket each (default {DEFAULT_HOST})"
        ),
    )
    parser.add_argument(
        "--port",
        type=int,
        default=None,
        help=f"/robot port (default {DEFAULT_PORT}, the body contract's)",
    )
    parser.add_argument("--store", default=None, help=f"store path (default {DEFAULT_STORE_PATH})")
    parser.add_argument("--store-socket", default=None, help="unix socket for other processes")
    parser.add_argument("--prompts", default=None, help="prompts/ root for context assembly")
    #: No `default=` to name: there is no code default for a service address
    #: (147 B.2). The help says where the value comes from instead, because
    #: "default http://127.0.0.1:8000" was the one line of the CLI that told
    #: an operator a dead port was a supported way to run this process.
    parser.add_argument("--tier-a-url", default=None,
                        help="Tier A base URL (required; else BRAIN_TIER_A_URL)")
    parser.add_argument("--tier-b-url", default=None,
                        help="Tier B base URL (required; else BRAIN_TIER_B_URL)")
    parser.add_argument("--session", default=None, help="default session id (contract: reachy)")
    parser.add_argument(
        "--env-file", default=".env", help="KEY=value file read under the environment"
    )
    parser.add_argument(
        "--no-align",
        action="store_true",
        help="skip the startup prefix alignment against Tier A's /tokenize",
    )
    parser.add_argument(
        "--debug-frames",
        action="store_true",
        help="validate every frame against body-protocol-v1.schema.json",
    )
    parser.add_argument("--log-level", default=None, help="default INFO")
    parser.add_argument("--version", action="version", version=f"brain {__version__}")
    return parser.parse_args(argv)


def config_from(args: argparse.Namespace) -> Config:
    """The env file under the process environment, then the flags on top."""
    env = load_env_file(pathlib.Path(args.env_file).expanduser())
    env.update(os.environ)
    config = Config.from_env(env)
    for flag, field in (
        ("host", "host"),
        ("port", "port"),
        ("store", "store_path"),
        ("store_socket", "store_socket"),
        ("prompts", "prompts_root"),
        ("tier_a_url", "tier_a_url"),
        ("tier_b_url", "tier_b_url"),
        ("session", "session_id"),
        ("log_level", "log_level"),
    ):
        value = getattr(args, flag, None)
        if value is not None:
            setattr(config, field, value)
    if args.no_align:
        config.align = False
    if args.debug_frames:
        config.debug_frames = True
    #: LAST, so the flags above have had their say: a `--tier-a-url` on the
    #: command line configures the brain just as the env name does, and
    #: "absent" has to mean absent from BOTH. 147 B.2.
    _require_tier_urls(config)
    _require_engine_container(config)
    return config


async def serve(config: Config) -> None:
    """Build everything, run uvicorn, tear everything down.

    One app, one process, and one listening socket per (host, port) pair: the
    brain's port (the body contract's 18792) and the voice gateway's (the
    voice contract's 18800, which is the Pi's `CORTEX_WS_URL` default), each
    on every address `BRAIN_HOST` names. uvicorn takes them all as pre-bound
    sockets, so there is one server, one event loop and one run engine behind
    every one of them, and every route answers on all of them.

    `BRAIN_HOST` is a **comma-separated list** (task 09, before Part D). The
    robot reaches this box on the LAN address and everything else on it --
    both `ExecStartPre` health barriers in `deploy/brain.service`,
    `deploy/check-models.sh`, and Part E's tooling -- uses `127.0.0.1`, so
    the deployed value is `127.0.0.1,10.0.0.44,10.0.0.42`: three explicit
    addresses rather than `0.0.0.0`, which would also have published the brain
    on `docker0` (172.17.0.1) and on every interface added later. Both LAN
    addresses stay bound so that pointing the robot at either one is a
    `body/env/overrides.env` change and not a brain change; task 09 Part D
    added 10.0.0.42 and task 10 Part B counted the six resulting listeners.
    """
    import uvicorn

    brain = Brain(config)
    # BRIEF 612: the process's collector, here and nowhere else: a test that
    # builds a brain never freezes or retunes its own interpreter's collector.
    from .scheduler.collector import CollectorHold

    brain.collector = CollectorHold()
    app = await brain.start()
    hosts = _hosts(config.host)
    uconfig = uvicorn.Config(
        app,
        host=hosts[0],
        port=config.port,
        log_level=config.log_level.lower(),
        access_log=False,
        # "auto" rather than "websockets": uvicorn 0.52 deprecates the
        # named implementation and will repoint it at websockets-sansio.
        ws="auto",
        # Task 36 Part A.2. uvicorn's default here is `None`, and
        # `Server.shutdown` then does `asyncio.wait_for
        # (self._wait_tasks_to_complete(), timeout=None)` around two
        # `while ...: await asyncio.sleep(0.1)` loops over live connections
        # and live ASGI tasks (`uvicorn/server.py:280-306`). One connection
        # that does not go away is a shutdown that never reaches the lifespan.
        # It was not the 21:34:19Z hang -- the body and voice sockets were
        # both gone 102 ms in, and the lifespan was reached -- but it is the
        # same unbounded shape one layer up, and nothing else bounds it.
        timeout_graceful_shutdown=config.shutdown_drain_s,
    )
    server = draining_server(uvicorn, uconfig, before_drain=brain.before_drain)
    voice = config.voice
    second = voice.port if voice and voice.enabled else 0
    pairs = [(host, config.port) for host in hosts]
    if second and second != config.port:
        # `BRAIN_VOICE_HOST` overrides the list for the voice listener only;
        # empty (the default) means the same addresses as `/robot`.
        voice_hosts = _hosts(voice.host) if voice and voice.host else hosts
        pairs += [(host, second) for host in voice_hosts]
    sockets = [_bind(uvicorn, uconfig, host, port) for host, port in pairs]
    # Every `uvicorn.Config` above re-ran uvicorn's `dictConfig`, so
    # `uvicorn.error` -- which is the logger that prints the WebSocket request
    # line, query string and all -- has new handlers. Re-install the mask over
    # them before a single handshake is served (`bench/09/partD/03-verify.txt`,
    # FINDING 1).
    install_token_masking()
    log.info(
        "brain: serving /robot%s on %s",
        " and " + voice.path if voice and voice.enabled else "",
        ", ".join(f"ws://{host}:{port}" for host, port in pairs),
    )
    try:
        await server.serve(sockets=sockets)
    finally:
        await brain.stop()


def draining_server(uvicorn: Any, uconfig: Any, *,
                    before_drain: Callable[[], Awaitable[Any]]) -> Any:
    """BRIEF 390: a `uvicorn.Server` that runs `before_drain` first on stop.

    uvicorn's `Server.shutdown` closes the listeners, asks each connection to
    shut down, waits `timeout_graceful_shutdown` for them to finish and then
    cancels the rest. A response that never finishes on its own -- the
    console's SSE stream -- can only be cancelled there, which is the ERROR
    pair the outgoing child wrote at every restart. `before_drain` is where
    such a response is told to finish, so it ends inside the drain. A
    `before_drain` that raises is logged and the drain runs anyway.
    """

    class DrainingServer(uvicorn.Server):  # type: ignore[misc, name-defined]
        async def shutdown(self, sockets: Any = None) -> None:
            try:
                await before_drain()
            except Exception:  # noqa: BLE001 - the drain must still run
                log.warning("brain: before_drain raised; draining anyway",
                            exc_info=True)
            await super().shutdown(sockets=sockets)

    return DrainingServer(uconfig)


def _hosts(spec: str | None) -> list[str]:
    """`BRAIN_HOST` as a list of bind addresses, `,`-separated.

    One address is the ordinary case and reads exactly as it did before.
    Several is what the robot needs: the LAN address for the Pi and
    `127.0.0.1` for the unit's own health barriers, without `0.0.0.0`
    publishing the brain on `docker0` as well.
    """
    found = [host.strip() for host in (spec or "").split(",") if host.strip()]
    return found or [DEFAULT_HOST]


def _bind(uvicorn: Any, uconfig: Any, host: str, port: int) -> Any:
    """One listening socket for the same app, bound uvicorn's own way."""
    other = uvicorn.Config(
        uconfig.app,
        host=host,
        port=port,
        log_level=uconfig.log_level,
        access_log=False,
        ws="auto",
    )
    return other.bind_socket()


#: The voice token as it rides in a query string: `token=<value>` up to the
#: first delimiter. The character class is the one in the `sed` recorded in
#: `bench/09/partD/03-verify.txt`, so the live log and the historical one are
#: scrubbed by the same rule.
_TOKEN_IN_TEXT = re.compile(r"(\btoken=)[^\s&\"'<>]+", re.IGNORECASE)
#: The other carrier of the same secret: voice contract 1, "Auth carrier".
_BEARER_IN_TEXT = re.compile(r"(\bBearer\s+)[^\s\"'<>]+", re.IGNORECASE)
#: `"...?token=%s"`, `"Bearer %s"`: the value is in the args, with no
#: `token=` of its own, and the placeholder sits where the value would be --
#: so such a record is formatted first and masked after.
_SECRET_BEFORE_PLACEHOLDER = re.compile(r"(\btoken=|\bBearer\s+)\s*%", re.IGNORECASE)

MASKED = "<masked>"

#: Every logger seen to carry a token. `uvicorn.error` is not a typo and is
#: the one that matters: uvicorn logs the WebSocket request line through the
#: *error* logger, not the access logger (`uvicorn/protocols/websockets/
#: websockets_impl.py:281`), which is why `access_log=False` in `serve()`
#: never suppressed it.
MASKED_LOGGERS = ("uvicorn.access", "uvicorn.error", "uvicorn", "websockets")


def mask_secrets(text: str) -> str:
    """`token=<value>` -> `token=<masked>`; the same for `Bearer <value>`."""
    text = _TOKEN_IN_TEXT.sub(r"\1" + MASKED, text)
    return _BEARER_IN_TEXT.sub(r"\1" + MASKED, text)


class TokenMaskingFilter(logging.Filter):
    """Mask the voice token wherever a log record carries it.

    `bench/09/partD/03-verify.txt` FINDING 1: every WebSocket handshake wrote
    the robot's `CORTEX_AUTH_TOKEN` into `~/.local/state/hexapod/log/brain.log`
    in clear text, because uvicorn prints the request line verbatim and the
    voice contract's second auth carrier is `?token=<token>`
    (`docs/contracts/voice-protocol-v1.md` section 1). The gateway prefers the
    `Authorization: Bearer` header, but the Pi sends both carriers always, so
    the query form cannot be dropped and the log has to be filtered instead.

    Both halves of a record are masked, because either can carry the value:
    the message when it is preformatted, and the args when the message is a
    `%s` template -- which is exactly how uvicorn logs the path. Masking is
    done on the record itself, so it holds for every handler and for anything
    that reads `record.msg` later.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        # A `token=%s` template hides the value in an arg that carries no
        # `token=` of its own, and masking the template would eat the
        # placeholder itself. Such a record is formatted first -- into the
        # same text a handler would have produced -- and masked below as an
        # ordinary message with no args left.
        if (
            record.args
            and isinstance(record.msg, str)
            and _SECRET_BEFORE_PLACEHOLDER.search(record.msg)
        ):
            with contextlib.suppress(Exception):
                record.msg = record.getMessage()
                record.args = ()
        if isinstance(record.msg, str):
            record.msg = mask_secrets(record.msg)
        args = record.args
        if isinstance(args, tuple):
            record.args = tuple(
                mask_secrets(arg) if isinstance(arg, str) else arg for arg in args
            )
        elif isinstance(args, dict):
            record.args = {
                key: mask_secrets(value) if isinstance(value, str) else value
                for key, value in args.items()
            }
        return True


def install_token_masking(names: tuple[str, ...] = MASKED_LOGGERS) -> TokenMaskingFilter:
    """Attach one `TokenMaskingFilter` to the loggers that can leak, and root.

    A filter on a *logger* only sees records logged through that logger:
    records that arrive by propagation are filtered by the ancestors'
    *handlers*, never by the ancestor loggers. Each name therefore gets the
    filter on both sides -- on the logger, and on whatever handlers it owns --
    and so does the root, whose `basicConfig` handler is what a propagated
    record reaches.

    Call it again after building a `uvicorn.Config`: its constructor applies
    uvicorn's own `dictConfig`, which gives `uvicorn.error` a fresh handler
    and sets `propagate = False` (`uvicorn/config.py:297, 82-140`). Filters on
    a logger survive `dictConfig` -- it replaces handlers, not filters -- but
    the new handlers have none, and the root no longer sees those records at
    all. Idempotent, and it returns the one filter instance in use.
    """
    loggers = [logging.getLogger(name) for name in names] + [logging.getLogger()]
    targets: list[Any] = list(loggers)
    for logger in loggers:
        targets += logger.handlers
    existing = [flt for t in targets for flt in t.filters if isinstance(flt, TokenMaskingFilter)]
    masker = existing[0] if existing else TokenMaskingFilter()
    for target in targets:
        if not any(isinstance(flt, TokenMaskingFilter) for flt in target.filters):
            target.addFilter(masker)
    return masker


def main(argv: list[str] | None = None) -> int:
    # Local, like every other `brain.context` import in this module: the
    # package pulls in the tokenizer chain and `main` is also the import path
    # `--help` takes.
    from .context import BlockSizeUnset

    args = parse_args(argv)
    try:
        config = config_from(args)
    except BrainUnconfigured as exc:
        # 147 B.2, and DELIBERATELY the same line as `BlockSizeUnset` below:
        # both are "a required setting is missing", so an operator meets one
        # sentence and one exit code for the whole class, and a reader of
        # either arm is not learning two idioms.
        #
        # `basicConfig` has NOT run yet here -- its level comes from the config
        # this call failed to build -- so this goes out through logging's
        # `lastResort` handler, which emits WARNING and above to stderr. The
        # unit captures stderr into brain.log (`deploy/brain.service:427`,
        # `StandardError=append:...`, read on `d40358cd`), so the
        # sentence lands in the same file as the other arm's, and
        # `Restart=on-failure` will repeat it once every RestartSec until
        # somebody sets the variable.
        log.critical("brain: refusing to start -- %s", exc)
        return 1
    logging.basicConfig(
        level=getattr(logging, config.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
    )
    install_token_masking()
    try:
        asyncio.run(serve(config))
    except KeyboardInterrupt:
        log.info("brain: interrupted")
    except BlockSizeUnset as exc:
        # 2026-09-25. A required setting is missing, not a crash: one legible
        # CRITICAL line naming the variable, and a non-zero exit so systemd
        # calls the unit `failed` rather than `active`. A traceback would say
        # the same thing and bury it; the operator who hits this needs the
        # sentence, and `Restart=on-failure` will put it in brain.log once
        # every RestartSec until someone sets the variable.
        log.critical("brain: refusing to start -- %s", exc)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
