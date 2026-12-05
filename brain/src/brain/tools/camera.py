"""camera: one frame on demand, downscaled, described by Tier B.

Task 12 Part C.1 and `docs/rules/archive/tools-rrrobot-2026-09-06.md` section 3 (port note:
**re-derive**). RRRobot's `camera.py` is a 4 s HTTP GET of the Reachy's debug
API that returns up to 4 MB of base64 JPEG in the tool result, which the
caller then re-injects as a follow-up user image message
(`cortex_resident.py:176-185`). Three things change here, all named in the
port note:

1. **The frame is downscaled to 640 px** before it goes anywhere.
   `DESIGN-SUMMARY.md:467`: "Camera frames on demand, downscaled to 640 px, as
   the perception doctrine already specifies". RRRobot does no downscale.
2. **The tool returns the model's description**, not the base64. The image
   part is one model call *inside* the executor, so the frame never rides the
   conversation and never enters the prefix. A picture that stays in the
   transcript is a picture re-sent on every later request of the turn.
3. **The transport is a knob** (`BRAIN_CAMERA_URL`). Today it is the Pi debug
   API's `/camera/latest.jpg`, confirmed answering on 2026-09-06 --
   `bench/12/partC/00-camera-probe.txt`, HTTP 200 `image/jpeg`, 1920x1080,
   ~200 KB in 30 ms. **GET only**: that server is a `BaseHTTP` and answers
   HEAD with 501, so nothing here ever probes with HEAD.

Carried verbatim: the **fail-soft rule**. `camera.py:1-11`, initial commit
2026-06-09: "Fail-soft: a dict with `ok=False` + reason, never a raised
exception (the model decides whether to retry / narrate)." A blind camera is a
fact for the model, never an exception -- so every failure below is a result
body, and the registry's own catch-all is the second line of defence, not the
first. Also carried: the 4 s fetch timeout, the 4 MB frame cap, the three
guards (non-200, empty body, too large), and the bearer that is sent even
though the endpoint ignores it ("so it keeps working once the robot adds
auth", `docs/rules/archive/tools-rrrobot-2026-09-06.md` section 3).

**Frames on demand only.** Nothing here polls, and nothing here is called by
the scheduler. `DESIGN-SUMMARY.md` 8.

**Read-only, and the only thing sent to the robot is a GET.** `read_only=True`
matches RRRobot's `mcp_ro` membership (`camera.py:63`, "read-only: visible to
the read-only IV proposer proc").

**Which tier looks: Tier B, unless the call asks for detail.** Task 12's
closing addition 2, the planning session's decision verbatim:

    "Camera policy: the camera tool runs on Tier B by default, which is a
    vision model and is the tier the plan gives the scene gist (REWRITE-PLAN
    6.4); Tier A vision only when the tool is called with a detail flag the
    prompt reserves for explicit requests."

`REWRITE-PLAN.md:637`, in 6.4: "Scene gist and enrichment on Tier B, as
today". Three things make it work as written:

* Tier B is a vision model. `deploy/tier-b-vllm.service` serves
  `Qwen/Qwen3.5-4B` with `--limit-mm-per-prompt '{"image":4}'`, the same four
  image parts per request Tier A takes.
* **The request shape is identical.** `gateway._body` does not branch on
  `tier` at any point -- it builds `model`, `messages`, `priority`,
  `chat_template_kwargs` and the optional fields from the request object and
  posts them to that tier's client -- and `_check_images` applies one
  `MAX_IMAGES` to both. So `CompletionRequest(tier="b", ...)` with an
  `image_url` part is the Tier A call with one field changed.
* **The cost of getting it wrong is on the interactive turn.** A describe call
  on Tier A time-slices with the decode of the very turn that is waiting for
  it, on the engine holding the 15,680-token interactive prefix. Part C
  measured that call at 6.7-14.2 s live.

`detail: true` routes to `camera_detail_tier` (Tier A). The description
reserves it for "read this" and "look closely at this", which is what the
decision means by "explicit requests"; every other call, including every
unprompted one, is Tier B's.

**Tier B's own look time is not measured yet.** `bench/12/camera/look_time.py`
times one frame through each tier with the same question and records the
tokens and both descriptions; it is the orchestrator's to run after the live
pass, and until it has, `camera_deadline_s` is still Part C's Tier A number.
"""

from __future__ import annotations

import asyncio
import base64
import contextlib
import io
import logging
import statistics
import time
from collections.abc import Mapping
from typing import Any

import httpx

from .. import speech_onset
from ..room_sight import ROOM_FRESH_S
from ..row_keys import (
    ONSET_BUSY,
    ONSET_FIRST_VOICED_WALL,
    ONSET_REASON,
    ONSET_RUN_ID,
    ONSET_SEQ,
    ONSET_SESSION_ID,
)
from .config import ToolsConfig
from .registry import Tool

log = logging.getLogger(__name__)

FAMILY = "camera"

# =========================================================================
# TASK 93 PART B.1: the look is called off when the person starts to speak
# =========================================================================
#
# WHY IT IS HERE AT ALL, AND WHY ONLY NOW. `perception/gist.py` has aborted an
# in-flight call at voice onset since task 75 (`GistStage.abort_for_voice`,
# `gist.py:1332`), built on task 75 Part A's measurement of a gist in flight
# costing **+814 ms p50 on Ryan's first audio**. This tool had nothing of the
# kind, and until 2026-09-24 that was defensible: the look went to Tier B and
# Tier B is not the engine his voice is served from. Task 88 moved it
# (`BRAIN_CAMERA_TIER=a`, live on the running brain), and a 600-token look with
# a 25 s deadline now sits on Tier A with nothing able to call it off.
#
# **THE VOCABULARY IS THE GIST'S, NOT A SECOND ONE.** `REASON_ABORTED_VOICE`
# is `gist.py:280` word for word, so one `like '%aborted_for_voice%'` over the
# ledger finds both consumers' aborts and the two populations can be counted
# in one query. Nothing here re-spells the decision: the shapes below are
# `gist._onset_read`, `gist._watch` and `gist.abort_for_voice` on an event loop
# instead of a thread.
#
# **THE COUNTER RULE, CARRIED FROM CLAUDE.md AND FROM RESULTS 54.** The
# engine's `request_success_total{finished_reason="abort"}` is **never
# incremented** by an abort -- results 54 measured it 0.0 -> 0.0 across a real
# one. The instrument that moves is `time_to_first_token_seconds_count` minus
# `request_queue_time_seconds_count` with the engine idle at both scrapes, and
# it is a **LOWER bound, blind to an abort taken before the first token** --
# which at voice onset is the common case. So an abort confirmed live is
# confirmed by that bound or not at all, and a zero there refutes nothing.
#
# **WHAT THE GIST DOES NOT HAVE TO DECIDE, AND THIS TOOL DOES.** The gist fires
# unbidden on its own minute grid, so any busy onset it sees belongs to someone
# else. This tool is called *inside a run that a person's own utterance
# started*, and `speech_onset`'s state stays busy for that whole run: the
# default end point is `END_FINAL` (`speech_onset.py:167`, and
# `BRAIN_SPEECH_ONSET_END` is unset on the running brain), so the state is
# cleared by the run's TERMINAL -- which is after the tool loop, not before it.
# A naive "abort while busy" would therefore abort **every look ever taken**,
# with a plausible reason on every row: the "check that measures nothing"
# fault, with the camera as the cost.
#
# **THE IN-PROCESS PRECEDENT.** `brain/voice_admission.py` (task 57) already
# does the loop below for the prefix warm: `writer().snapshot()` with
# `enabled and busy_effective`, a `POLL_S = 0.05` wait on the call's own task,
# and `task.cancel()` -- "the gateway's existing abort closes the HTTP stream
# and labels its ledger row correctly". This is that, with the `seq` rule
# added, because the warm is ambient work with no turn of its own and this is
# not.
#
# So the test is not `busy`, it is **a NEW onset**: `seq` at the moment the
# look started against `seq` now. `OnsetWriter._seq` is bumped by `note_onset`
# and by nothing else (`note_run_state`'s binding and `_expire_locked` both
# rewrite the row without touching it), so a higher `seq` means a mouth opened
# after this look did, and an equal one means the state is still the turn's
# own. See `is_new_onset`.

#: `perception/src/perception/gist.py:280`, verbatim. One word, two consumers.
REASON_ABORTED_VOICE = "aborted_for_voice"

#: The model-facing message of an aborted look. `docs/tasks/93-camera-abort-on-
#: voice.md` B.1 fixes this string, and it is a *result body*, never an
#: exception, because that is `camera.py:1-11`'s carried fail-soft rule and
#: because the point of the abort is that **the turn still answers**: the
#: person has started talking and the reply owes them a short honest line now,
#: not a wedged tool and 25 s of deadline. It says what happened in words the
#: model can speak as they stand.
ABORTED_ERROR = "look cancelled: the person spoke"

#: How often the watcher asks. `gist.onset_watch_s` is 50 ms and the reason is
#: the same one: the read costs a dict copy under a lock here (the gist pays
#: one ~9 us tmpfs read), the call it guards lasts seconds, and an onset is
#: acted on within one period.
ONSET_WATCH_S = 0.05

#: The not-busy verdicts, so a reader of an aborted look can tell "he is not
#: speaking" from "there is no onset channel". Spelled here rather than
#: imported because `perception/speech_onset.py` spells them for its own side
#: of the same file and the two packages may not import each other -- the same
#: bargain `row_keys` makes, and the same one `default_state_path` makes there.
NOT_BUSY_OFF = "off"
NOT_BUSY_QUIET = "quiet"
NOT_BUSY_CEILING = "ceiling"
NOT_BUSY_UNREADABLE = "no_state"


def onset_state(writer: Any = None) -> tuple[bool, int | None, dict[str, Any]]:
    """One read of the gateway's voice-onset state. **Never raises.**

    `gist._onset_read` across a process boundary; this one is in the SAME
    process as the writer, so it reads `OnsetWriter.snapshot()` rather than the
    file `perception.OnsetReader` opens. There is no staleness question and no
    PID check to make: a snapshot that is not this process's own cannot exist,
    and `busy_effective` has already applied the ceiling that the file's reader
    has to apply for itself.

    EVERY UNKNOWN IS NOT BUSY -- `speaking_verdict`'s rule and
    `OnsetReader.read`'s, kept here for the same reason: the failure that
    matters is a look that is never taken, not a look that is not called off.
    The detail says which unknown it was, so an aborted-look row can be read
    apart from a look nobody interrupted.
    """
    try:
        snapshot = (writer if writer is not None else speech_onset.writer()).snapshot()
    except Exception:  # noqa: BLE001 - a read is never worth a turn
        log.debug("camera: the onset state would not read", exc_info=True)
        return False, None, {ONSET_BUSY: False, ONSET_REASON: NOT_BUSY_UNREADABLE}
    if not snapshot.get("enabled"):
        return False, None, {ONSET_BUSY: False, ONSET_REASON: NOT_BUSY_OFF}
    busy = bool(snapshot.get("busy_effective"))
    raw_seq = snapshot.get(ONSET_SEQ)
    try:
        seq = None if raw_seq is None else int(raw_seq)
    except (TypeError, ValueError):
        seq = None
    if busy:
        reason = snapshot.get(ONSET_REASON)
    elif snapshot.get("expired"):
        reason = NOT_BUSY_CEILING
    else:
        reason = NOT_BUSY_QUIET
    return busy, seq, {
        ONSET_BUSY: busy,
        ONSET_REASON: reason,
        ONSET_SEQ: seq,
        ONSET_SESSION_ID: snapshot.get(ONSET_SESSION_ID),
        ONSET_RUN_ID: snapshot.get(ONSET_RUN_ID),
        ONSET_FIRST_VOICED_WALL: snapshot.get(ONSET_FIRST_VOICED_WALL),
    }


def is_new_onset(busy: bool, seq: int | None, seq_at_start: int | None) -> bool:
    """Did somebody start speaking AFTER this look did? Pure.

    The discrimination the header argues for. `seq_at_start` of None is the
    read that could not establish a baseline (the channel is off, or the one
    read that mattered failed), and it answers **False**: without a baseline
    there is no way to tell a new onset from the turn's own, and guessing in
    the other direction would abort every look the moment the channel hiccuped.
    """
    if not busy or seq is None or seq_at_start is None:
        return False
    return seq > seq_at_start


async def watch_for_onset(seq_at_start: int | None, *, writer: Any = None,
                          interval_s: float = ONSET_WATCH_S) -> dict[str, Any]:
    """THE WATCHER. Returns the state that decided; runs until it does.

    `gist._watch` is a third thread polling at 50 ms for the seconds a call is
    out; this is a task on the loop the tool is already on. It is cancelled by
    its caller the instant the look returns, so nothing here polls between
    looks -- the gist's "it reads nothing while idle", kept by construction
    rather than by a flag.
    """
    while True:
        await asyncio.sleep(interval_s)
        busy, seq, state = onset_state(writer)
        if is_new_onset(busy, seq, seq_at_start):
            return state


def aborted_result(state: dict[str, Any], *, look_ms: int) -> dict[str, Any]:
    """The tool result of a look that was called off. `ok=False`, and a reason.

    `aborted_for_voice` rides the result rather than only the log because the
    result is what `tool_calls` stores: without it an abort and a describe call
    that failed are the same row, and B.3's "how often did this fire" would
    have to be counted from a log file.
    """
    return {
        "ok": False,
        "error": ABORTED_ERROR,
        REASON_ABORTED_VOICE: True,
        "look_ms": look_ms,
        "onset": state,
    }

#: The system prompt of the describe call.
#:
#: **TASK 88 PART B.1, 2026-09-24: this was three sentences long until today,
#: and it was three sentences because it was ALSO the scene gist's prompt.**
#: `perception/src/perception/gist.py` carried this constant spelled out word
#: for word, so that task 31 Part D's number was "the same call with a
#: different frame source". The comparison is made and the reason is spent, and
#: the two callers want opposite things. Ryan ruled it, 2026-09-24 05:0xZ,
#: verbatim:
#:
#:     "I think the camera tool should return a much more detailed
#:      description."
#:
#: So this prompt got longer and the gist's got shorter (`gist.GIST_SYSTEM`,
#: one sentence, `GIST_MAX_TOKENS` 60, and 81 since task 132 raised it by the
#: measured cost of the two structured lines -- still an order below this
#: tool's 600). The two constants must not be
#: re-unified by a later tidy-up; `tests/rules/test_perception_part_d.py`
#: holds them apart, and that test is the regression guard for this whole
#: task because the coupling is what created the problem.
#:
#: **THE QUESTION IS ANSWERED FIRST, AND THAT ORDER IS THE POINT.** A person
#: who asks "is the lamp on?" waits through the whole look for three words;
#: putting the scenery first spends their patience before the answer arrives,
#: and the reply the brain speaks is built from the front of this text. When
#: no question was asked, `DEFAULT_QUESTION` stands in and the description is
#: the whole answer.
#:
#: IT IS NO LONGER SHORT, AND THE COST OF THAT IS KNOWN: this shares no prefix
#: with the turn's own stable prefix, so every token of it is a token nobody
#: caches. It is ~150 prompt tokens against the frame's ~300 and a reply of up
#: to `DEFAULT_CAMERA_MAX_TOKENS`; the decode is what the person waits on, not
#: this.
DESCRIBE_SYSTEM = (
    "You are the robot's eyes. Describe the frame thoroughly, in plain "
    "paragraphs rather than a list. If a question was asked, ANSWER IT FIRST, "
    "directly and in full, before anything else; then describe the rest. "
    "Cover each person -- where they are, their posture, what they are "
    "holding, where they are looking, their expression, their clothing -- "
    "then every object you can make out and where it sits, any text you can "
    "read, the colours and materials, the setting, and the light. Report only "
    "what is visible. No preamble, no speculation about what is out of frame, "
    "no commentary about the image or the camera."
)

#: What the model is asked when the caller asks nothing in particular.
DEFAULT_QUESTION = "What is in front of you right now?"

#: **BRIEF 430: HOW LONG A LOOK TAKES IS READ OFF THE TOOL'S OWN LOOKS.**
#:
#: Task 88 left a token here for a measurement (B.3) that never landed, and
#: the model was told the camera "takes about `__B3_LOOK_P50_S__` seconds"
#: in its tool spec and in `prompts/TOOLS.md`. The number is now DERIVED: the
#: median `look_ms` of the last `LOOK_RECENT` successful `camera` rows in
#: `tool_calls`, rounded to whole seconds, never under `LOOK_FLOOR_S`. With no
#: such row the sentence says `LOOK_UNMEASURED` and names no number.
#:
#: **READ ONCE PER BOOT, ABOVE THE SEAL** (`Brain.start`, before
#: `register_core_families` and the `ContextAssembler`), and handed to both:
#: the tool description is fixed in the `Tool` and the TOOLS.md phrase in the
#: assembler's `bootstrap_prefix`, so neither moves mid-boot and the prefix
#: cache is not broken by a look. A look taken today reaches the prompt at
#: the next restart.
LOOK_RECENT = 20
LOOK_FLOOR_S = 2
#: The row ceiling on the one boot read: aborted and failed looks are skipped
#: in python, so the scan is wider than `LOOK_RECENT` and still bounded.
LOOK_SCAN_ROWS = 200
LOOK_UNMEASURED = "a few seconds"
#: The `{{name}}` the phrase fills in `prompts/TOOLS.md`
#: (`context.bootstrap.render_bootstrap`).
PROMPT_VAR_LOOK = "camera_look"

#: How long a look takes, for the announce rule (`Tool.expected_s`,
#: `SLOW_TOOL_S`), when no look is recorded. Part C's five live looks ran
#: 6.7-14.2 s on Tier A (`bench/12/partC/01-camera-live.txt`). Brief 430: with
#: a recorded look it is the same median the model is told
#: (`expected_s_for`), so the announce rule follows the live engine.
EXPECTED_S_DEFAULT = 6.7


def look_median_ms(store: Any) -> float | None:
    """The median `look_ms` of the last `LOOK_RECENT` successful looks, or None.

    Successful means the call raised nothing (`error` NULL) and the result is
    `ok` with an integer `look_ms` -- an aborted look carries `look_ms` too and
    is `ok: False`, so it is not counted. A store that cannot answer is no
    measurement, never a failed boot.
    """
    if store is None:
        return None
    try:
        rows = store.query("tool_calls", where={"name": "camera"},
                           order="id desc", limit=LOOK_SCAN_ROWS)
    except Exception:  # noqa: BLE001 - a duration is never worth a failed boot
        log.warning("camera: the recent looks could not be read", exc_info=True)
        return None
    looks: list[int] = []
    for row in rows:
        result = row.get("result")
        if row.get("error") is not None or not isinstance(result, Mapping):
            continue
        ms = result.get("look_ms")
        if result.get("ok") is not True or isinstance(ms, bool) or not isinstance(ms, int):
            continue
        looks.append(ms)
        if len(looks) == LOOK_RECENT:
            break
    if not looks:
        return None
    return float(statistics.median(looks))


def look_seconds(median_ms: float | None) -> int | None:
    """Whole seconds, half up, floor `LOOK_FLOOR_S`; None when unmeasured."""
    if median_ms is None:
        return None
    return max(LOOK_FLOOR_S, int(median_ms / 1000.0 + 0.5))


def look_phrase(median_ms: float | None) -> str:
    """`about N seconds`, or `a few seconds` when no look is recorded."""
    seconds = look_seconds(median_ms)
    return LOOK_UNMEASURED if seconds is None else f"about {seconds} seconds"


def expected_s_for(median_ms: float | None) -> float:
    """The announce rule's figure: the same whole seconds, 6.7 with no data."""
    seconds = look_seconds(median_ms)
    return EXPECTED_S_DEFAULT if seconds is None else float(seconds)


def prompt_variables(median_ms: float | None) -> dict[str, str]:
    """The bootstrap's variables this module owns, for the seal."""
    return {PROMPT_VAR_LOOK: look_phrase(median_ms)}

#: The dead-air backstop, spoken by the engine only when the turn has said
#: nothing at all. `prompts/TOOLS.md` gives this exact line for the camera --
#: 'It takes a moment, so say a short line first ("let me take a look")' --
#: so the backstop and the model's own habit say the same thing.
PLACEHOLDER = "Let me take a look."

#: The model-facing description. RRRobot's (`camera.py:59-60`) promised "a
#: base64 JPEG so you can see what is in front of Reachy right now", which is
#: no longer true of the result, and a description that lies to the model is
#: the same bug `docs/rules/archive/tools-rrrobot-2026-09-06.md` T8 records against `web_search`.
#:
#: **Rewritten by task 12's closing addition 2**, to the decision's own two
#: conditions and its one prohibition:
#:
#:     "The tool description says the camera is for when the user asks about
#:     what is visible or the room block is older than the freshness window,
#:     never to decorate an answer."
#:
#: The freshness window is named, not alluded to: `ROOM_FRESH_S` in
#: `brain/context/blocks.py:53`, 360 s, carried from
#: `docs/rules/brain-core.md` section 8 ("Room model freshness",
#: `ROOM_NOW_FRESH_S` 360 s). The model can *see* that window has passed --
#: past it the `Room model (live)` block in its own tail is replaced by
#: "Blind: the room model is stale (..., the freshness window is 360 s). The
#: roster is withheld." -- so this is a condition it can check, not a number
#: it has to keep. Part E is the reason the prohibition is in the text: the
#: camera was called unprompted on 4 of 10 turns, including for "is the
#: kitchen light on right now?", which is a room-model question and not a
#: look. **That is a QUOTED RECORD of a real bench call and is kept verbatim
#: for that reason** (`docs/results/12-brain-slice-3.md:1921`, the
#: `parte-homeassistant` turn). **It is not an example to copy (2026-09-24):**
#: the repo's example fixture is the **lighthouse lamp**, because task 77
#: found a real-sounding household fixture named in a prompt was taken for a
#: fact about the room and talked about for days -- `prompts/TOOLS.md:118-122`
#: carries the convention with that parenthesis, and
#: `tests/rules/test_prompt_examples.py` guards it. The guard scans only
#: `prompts/*.md`, so it cannot reach this file or the tool spec below.
#: **TASK 88 B.1 added the two sentences about what comes back and how long it
#: takes.** `docs/rules/archive/tools-rrrobot-2026-09-06.md` T8's rule is that a description which
#: no longer matches the result is a lie to the model, and B.1 changed the result:
#: the tool used to return two or three sentences and now returns a thorough
#: paragraph description, with the `question` answered first when one is given.
#: A model told "a description" and handed six times as much text will pad its
#: reply with the scenery; told what it is getting, it can pick the answer out.
#: Brief 430: the duration is `look_phrase`, filled by `description_for`.
#: BRIEF 454: the third reason, `prompts/TOOLS.md`'s and AGENTS.md's.
DESCRIPTION_TEMPLATE = (
    "Look through the robot's eyes: take one frame from the camera now and "
    "return a detailed description of what is in it -- every person and what "
    "they are doing, the objects and where they sit, any readable text, the "
    "setting and the light. If you pass a question, it is answered first and "
    "in full, then the rest of the scene. Three reasons to call it, and no "
    "others: (1) the person asks about what is visible -- 'look at this', "
    "'what am I holding', 'how does this look' -- or (2) your Room model "
    #: BRIEF 613: the window is the room block's own, read; and (3) said
    #: "at most once per turn", which nothing keeps, so it is gone.
    "block says it is blind or stale (the freshness window is "
    f"{ROOM_FRESH_S:.0f} seconds) "
    "and the answer depends on who or what is actually here, or (3) one step "
    "on an open question or goal of yours. Do NOT call it "
    "to decorate an answer, to confirm something the Room model already "
    "says, or because a reply would sound better with a detail in it. It "
    "takes {look} and the person waits through "
    "them, so say a short line before you call it. Set detail=true "
    "only when asked to look closely at something small or to read text in "
    "the scene. To look at a thing, pass it as target and the head turns "
    "to it and holds there until the frame is taken; do not turn first and "
    "then call."
)


def description_for(median_ms: float | None) -> str:
    """The model-facing description with the look's duration filled in."""
    return DESCRIPTION_TEMPLATE.format(look=look_phrase(median_ms))


#: The description at no measurement -- what a test or a store-less build sees.
DESCRIPTION = description_for(None)

PARAMETERS: Mapping[str, Any] = {
    "type": "object",
    "properties": {
        "question": {
            "type": "string",
            "description": (
                "Optional: what to look for, e.g. 'is the desk lamp on?'. "
                "Omit for a general description of the scene."
            ),
        },
        "detail": {
            "type": "boolean",
            "description": (
                "Look closely, with the larger model. Only when the person "
                "has asked you to read something in the scene or to examine "
                "something small; it is slower. Default false."
            ),
        },
        #: BRIEF 651 (decision 252): the closer look. Validated at the
        #: boundary by `close_look.CloseLook.resolve`; a name that is none of
        #: the three forms is refused before anything moves.
        "target": {
            "type": "string",
            "description": (
                "Optional: what to turn to and hold the head on until the "
                "frame is taken -- an object name from your Room model "
                "roster, a person who is here, or left, right, up, down, "
                "front. Omit to take the frame where the head is."
            ),
        },
    },
    "required": [],
    "additionalProperties": False,
}


class CameraError(Exception):
    """Raised inside this module only; every caller turns it into a result."""


async def fetch_frame(
    config: ToolsConfig, *, transport: httpx.AsyncBaseTransport | None = None
) -> bytes:
    """GET one frame. Raises `CameraError` with the model-facing message.

    The three guards are `camera.py:36-42` verbatim in behaviour: a non-200 is
    "camera returned HTTP <code>", an empty body is "camera returned an empty
    frame", and a body over the cap is "frame too large (<n> bytes)".
    """
    headers = {"Accept": "image/jpeg"}
    if config.token:
        headers["Authorization"] = f"Bearer {config.token}"
    try:
        async with httpx.AsyncClient(
            timeout=config.camera_fetch_timeout_s, transport=transport
        ) as client:
            t0 = time.monotonic()
            response = await client.get(config.camera_url, headers=headers)
            fetch_ms = (time.monotonic() - t0) * 1000.0
    except (httpx.HTTPError, OSError) as exc:
        log.warning("camera unreachable at %s: %s", config.camera_url, exc)
        raise CameraError(f"camera unreachable: {exc}") from exc
    if response.status_code != 200:
        raise CameraError(f"camera returned HTTP {response.status_code}")
    frame = response.content
    if not frame:
        raise CameraError("camera returned an empty frame")
    if len(frame) > config.camera_max_bytes:
        raise CameraError(f"frame too large ({len(frame)} bytes)")
    # Task 31: name the FRAME, not just the fetch. The Pi's ETag carries the
    # hardware encoder's capture sequence ("<salt>-j<seq>"), and perception
    # records the same counter for every frame it pulls -- so when the model
    # says "an empty room" while perception reports a face, the two paths can
    # be compared by sequence number instead of by argument. 2026-09-12: the
    # first live wake produced exactly that disagreement and nothing stored
    # said which frame the tool had looked at.
    #
    # AND HOW LONG THE FETCH TOOK, on the same line and on the same
    # instrument either side of a change of route. `config.camera_url` was
    # found on 2026-09-12 to be the Wi-Fi address (10.0.0.43) while perception
    # pulls the identical endpoint over the head link (192.168.88.2), which
    # results 15 B measured at RTT p50 51.72 ms against 21.06 ms, max 2,107 ms
    # against 235. Moving the tool to the link is one env value; this number is
    # what says whether the move did what the measurement predicted, with no
    # new instrument on either side of it. It times the `client.get` and
    # nothing else -- connect, request, response -- not the decode, not the
    # downscale, not the describe call, each of which `look()` already times
    # separately.
    log.info(
        "camera tool fetched frame: etag=%s bytes=%d fetch_ms=%.1f url=%s",
        response.headers.get("ETag", "-"),
        len(frame),
        fetch_ms,
        config.camera_url,
    )
    return frame


def downscale(
    frame: bytes, *, max_px: int, quality: int
) -> tuple[bytes, tuple[int, int, int, int]]:
    """Decode, fit the longest edge to `max_px`, re-encode JPEG. Synchronous.

    Returns the encoded bytes and `(source_w, source_h, sent_w, sent_h)`. A
    frame already inside the box is still re-encoded, so the caller gets one
    format (baseline JPEG, no EXIF, RGB) whatever the body served -- the Pi's
    frame carries a Broadcom EXIF block that nothing downstream reads.

    Called on a worker thread: Pillow's decode of a 1920x1080 JPEG is tens of
    milliseconds of CPU and the event loop is a voice path.
    """
    from PIL import Image  # imported here so `import brain.tools` stays cheap

    with Image.open(io.BytesIO(frame)) as image:
        image.load()
        source = (image.width, image.height)
        converted = image.convert("RGB") if image.mode != "RGB" else image
        longest = max(converted.width, converted.height)
        if longest > max_px:
            scale = max_px / float(longest)
            size = (max(1, round(converted.width * scale)), max(1, round(converted.height * scale)))
            converted = converted.resize(size, Image.LANCZOS)
        buffer = io.BytesIO()
        converted.save(buffer, format="JPEG", quality=quality, optimize=True)
        return buffer.getvalue(), (source[0], source[1], converted.width, converted.height)


def data_url(jpeg: bytes) -> str:
    """The OpenAI `image_url` form the gateway counts and vLLM accepts."""
    return "data:image/jpeg;base64," + base64.b64encode(jpeg).decode("ascii")


def describe_messages(jpeg: bytes, question: str) -> list[dict[str, Any]]:
    """The two messages of the describe call: system, then text + image."""
    return [
        {"role": "system", "content": DESCRIBE_SYSTEM},
        {
            "role": "user",
            "content": [
                {"type": "text", "text": question or DEFAULT_QUESTION},
                {"type": "image_url", "image_url": {"url": data_url(jpeg)}},
            ],
        },
    ]


def _looked_at(aimed: Any, pointed: dict[str, Any] | None,
               result: dict[str, Any]) -> dict[str, Any]:
    """BRIEF 651: every result of an aimed look says what it was aimed at."""
    if aimed is not None and pointed is not None:
        result["pointed"] = pointed
    return result


def build(
    config: ToolsConfig, *, transport: httpx.AsyncBaseTransport | None = None,
    look_ms: float | None = None, close_look: Any = None,
) -> list[Tool]:
    """The camera family: one tool.

    `transport` is for the tests (`httpx.MockTransport`); production passes
    nothing and each call opens its own client, as RRRobot's did.

    `look_ms` is brief 430's median (`look_median_ms`), read once at boot by
    the caller; it fixes the description's duration and `expected_s` for the
    life of this `Tool`. None is "no look recorded".

    `close_look` is BRIEF 651's `brain.body.close_look.CloseLook`, or a
    zero-argument reader of one (late-bound: `brain/app.py` builds the gaze
    relay after the tools). None: no head to turn, and a `target` is refused.
    """
    from ..body import close_look as cl
    from ..body.gaze_relay import (
        LOOK_ENDED_CANCELLED,
        LOOK_ENDED_FAILED,
        LOOK_ENDED_FRAME,
        LOOK_ENDED_VOICE,
    )
    from ..gateway import CompletionRequest
    from ..turn import sampling as _sampling

    def _close() -> Any:
        if close_look is None or isinstance(close_look, cl.CloseLook):
            return close_look
        try:
            return close_look()
        except Exception:  # noqa: BLE001 - a reader never stops a look
            return None

    async def camera(arguments: Mapping[str, Any], ctx: Any) -> dict[str, Any]:
        # BRIEF 651: THE TARGET IS CHECKED FIRST, at the boundary, and a bad
        # one is refused before anything moves or any frame is taken.
        looker = _close()
        aim = None
        source = "target"
        if "target" in arguments and arguments.get("target") is not None:
            if looker is None or looker.relay() is None:
                return {"ok": False, "refused": True,
                        "error": "the head cannot be turned from here; call "
                                 "camera without a target"}
            #: BRIEF 798b (5): the resolve reads the room's objects
            #: (`perception_views._located_objects`, 1,048 and 6,413 ms on the
            #: loop live): on a worker thread.
            aim, why = await asyncio.to_thread(looker.resolve, arguments.get("target"))
            if aim is None:
                return {"ok": False, "refused": True, "error": why}
        elif looker is not None and looker.relay() is not None:
            # (2) THE OLD ORDER: a `[LOOK:]` this reply sent, then a bare call.
            aim = looker.from_tag(getattr(ctx, "run_id", "") or "")
            source = "look"
        question = str(arguments.get("question") or "").strip()
        # `detail` is the one argument that changes where the frame goes. Only
        # a literal `true` counts: the model writes `"detail": "false"` often
        # enough that treating any truthy value as detail would route half the
        # ordinary looks to Tier A, which is the thing this policy is for.
        detail = arguments.get("detail") is True
        tier = config.camera_detail_tier if detail else config.camera_tier
        if ctx.gateway is None:
            return {"ok": False, "error": "camera unavailable (no model gateway)"}
        # TASK 93 B.1: the baseline, taken BEFORE the fetch. Everything after
        # this line is measured against it -- a mouth that opens during the
        # 4 s fetch is as much a reason not to send the describe as one that
        # opens while it is out.
        onset_writer = speech_onset.writer()
        _busy_at_start, onset_seq, _state_at_start = onset_state(onset_writer)
        pointed: dict[str, Any] | None = None
        settle = None
        if aim is not None:
            # BRIEF 651: TURN, HOLD, WAIT FOR THE MEASURED HEAD, FRAME,
            # RELEASE. The hold's wire TTL is this call's own deadline (the
            # registry's), the backstop for a brain that dies mid-act; the
            # release below is the event that ends it.
            settle = await looker.arm(aim, ttl_ms=int(float(ctx.timeout_s) * 1000))

        def heard() -> dict[str, Any] | None:
            busy, seq, state = onset_state(onset_writer)
            return state if is_new_onset(busy, seq, onset_seq) else None

        ended = LOOK_ENDED_CANCELLED
        try:
            if settle is not None:
                waited = await looker.wait(settle, voice=heard,
                                           bound_s=config.camera_fetch_timeout_s)
                pointed = settle.pointed(source=source)
                if waited.voice is not None:
                    ended = LOOK_ENDED_VOICE
                    log.info("camera: close look %s before the frame (%s)",
                             REASON_ABORTED_VOICE, waited.voice)
                    return _looked_at(aim, pointed,
                                      aborted_result(waited.voice, look_ms=0))
            t0 = time.monotonic()
            try:
                frame = await fetch_frame(config, transport=transport)
            except CameraError as exc:
                ended = LOOK_ENDED_FAILED
                return _looked_at(aim, pointed, {"ok": False, "error": str(exc)})
            ended = LOOK_ENDED_FRAME
        finally:
            # ONE RELEASE, on the event that ended the hold: the frame, the
            # fetch failing, his voice, or the call cancelled under it.
            if settle is not None:
                looker.release(ended)
        fetch_ms = int((time.monotonic() - t0) * 1000)

        t1 = time.monotonic()
        try:
            jpeg, (src_w, src_h, out_w, out_h) = await asyncio.to_thread(
                downscale,
                frame,
                max_px=config.camera_max_px,
                quality=config.camera_jpeg_quality,
            )
        except Exception as exc:  # noqa: BLE001 - a bad frame is a fact, not a crash
            log.warning("camera frame would not decode", exc_info=True)
            return _looked_at(aim, pointed,
                              {"ok": False, "error": f"camera frame would not decode: {exc}"})
        downscale_ms = int((time.monotonic() - t1) * 1000)

        t2 = time.monotonic()
        # DO NOT SEND ONE, AND ABORT ONE ALREADY RUNNING -- the two halves of
        # `speech_onset`'s own header, and the gist keeps both. This is the
        # first: the fetch and the decode have just cost 100-200 ms and he may
        # have started talking inside them, and a request not sent is an abort
        # that costs the engine nothing at all.
        busy, seq, state = onset_state(onset_writer)
        if is_new_onset(busy, seq, onset_seq):
            log.info("camera: look %s before the describe went out (%s)",
                     REASON_ABORTED_VOICE, state)
            return _looked_at(aim, pointed, aborted_result(state, look_ms=0))
        look = asyncio.ensure_future(
            ctx.gateway.complete(
                CompletionRequest(
                    tier=tier,
                    # The turn that called this is already waiting on it, and
                    # the placeholder has been spoken: this is interactive.
                    priority=0,
                    deadline_s=config.camera_deadline_s,
                    messages=describe_messages(jpeg, question),
                    max_tokens=config.camera_max_tokens,
                    thinking=False,
                    **_sampling.request_kwargs(_sampling.DESCRIBING),
                    tags={"tool": "camera", "tier": tier,
                          "detail": "1" if detail else "0"},
                )
            )
        )
        watch = asyncio.ensure_future(watch_for_onset(onset_seq, writer=onset_writer))
        try:
            await asyncio.wait({look, watch}, return_when=asyncio.FIRST_COMPLETED)
        finally:
            # BOTH, IN A `finally`, AND THIS IS THE CANCELLED-RUN CASE. B.2
            # found that the barge's own route does reach this tool -- the Pi's
            # `chat.abort` cancels the drive task and the `await` above is
            # inside it -- and a `CancelledError` delivered here would leave
            # two tasks on the loop, one of them holding an HTTP stream to
            # Tier A. That is the very thing this part exists to prevent, so
            # the teardown is unconditional and is not in the success path.
            if not watch.done():
                watch.cancel()
            if not look.done():
                look.cancel()
        describe_ms = int((time.monotonic() - t2) * 1000)
        if watch.done() and not watch.cancelled() and not look.done():
            # Cancelling the future aborts the gateway's HTTP stream in its own
            # `finally` -- the same mechanism `RunEngine.abort` relies on
            # (`gateway.stream_turn`'s docstring: "close the iterator and the
            # HTTP stream is aborted"). Awaited so the abort has actually been
            # delivered before the tool result goes back, which is what makes
            # "the engine is free by the time the turn answers" true rather
            # than hoped for.
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await look
            state = watch.result()
            log.info("camera: look %s after %d ms on tier %s (%s)",
                     REASON_ABORTED_VOICE, describe_ms, tier, state)
            return _looked_at(aim, pointed, aborted_result(state, look_ms=describe_ms))
        try:
            completion = look.result()
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - fail-soft, `camera.py:1-11`
            log.warning("camera describe call failed", exc_info=True)
            return _looked_at(aim, pointed, {
                "ok": False, "error": f"could not look: {type(exc).__name__}: {exc}"})

        description = (completion.text or "").strip()
        if not description:
            return _looked_at(aim, pointed, {
                "ok": False, "error": "the frame came back with no description"})
        return _looked_at(aim, pointed, {
            "ok": True,
            "description": description,
            "tier": tier,
            # Brief 430: the key the next boot's duration is read from
            # (`look_median_ms`), the same name an aborted look carries.
            "look_ms": describe_ms,
            "frame": (
                f"{src_w}x{src_h} -> {out_w}x{out_h}, {len(frame)} -> {len(jpeg)} bytes, "
                f"fetch {fetch_ms} ms, downscale {downscale_ms} ms, "
                f"look {describe_ms} ms on tier {tier}"
            ),
        })

    return [
        Tool(
            name="camera",
            description=description_for(look_ms),
            parameters=PARAMETERS,
            executor=camera,
            # The fetch and the describe call each carry their own budget; the
            # registry's timeout is the backstop over both plus the decode.
            # BRIEF 651: and the head's turn, bounded by the fetch's own budget.
            timeout_s=(2.0 * config.camera_fetch_timeout_s
                       + config.camera_deadline_s + 3.0),
            family=FAMILY,
            read_only=True,
            # Task 12, closing addition 3: over `SLOW_TOOL_S`, so the engine
            # announces it. Brief 430: the recorded looks' median in whole
            # seconds (floor 2, so always over the line), 6.7 with none.
            expected_s=expected_s_for(look_ms),
            placeholder=PLACEHOLDER,
        )
    ]
