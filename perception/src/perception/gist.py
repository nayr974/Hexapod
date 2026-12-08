"""The scene gist on Tier B, from the decoded frame already in memory.
Task 31 Part D.

WHAT THE BRIEF ASKS, AND THE ONE THING IN IT THAT IS NOT TRUE OF THIS REPO.
`docs/tasks/31-head-perception-slice-1.md`, Part D: "Scene gist on Tier B from
the decoded frame in memory (the brain's existing gist call, fed a frame instead
of a JPEG fetched over HTTP), at the cadence the rules file gives".

**There is no gist call in this brain.** `grep -w gist` over `brain/`, `mind/`
and `perception/` finds the word only in prose: `REWRITE-PLAN.md:938` ("Scene
gist and enrichment on Tier B, as today, but from the decoded frame in memory
rather than a JPEG fetched over HTTP" -- the plan item this file implements),
the scheduler's hold (`scheduler.py:138`, `171`: "the scene gist when perception
exists", "Registering a name that is not a job is not an error"), and
`brain/src/brain/tools/camera.py`'s own docstring explaining which tier the plan
gives the gist to. What exists is the **`camera` tool**: one frame fetched over
HTTP, downscaled to 640 px, described by Tier B, the description returned to the
model. That is the call the brief means and it is the call reproduced here,
field for field, with three differences, each of which is a decision:

1. **The frame is the tick's, not a fetch.** That is the whole point of Part D
   and the number it is measured on.
2. **Priority is 1, not 0.** `camera.py` sends `priority=0` with the comment
   "The turn that called this is already waiting on it": a person is waiting
   through a camera call. Nobody waits on a gist. `REWRITE-PLAN.md` 6.1 and
   `brain/src/brain/scheduler/hold.py` put "the appraiser, gist and enrichment"
   on the ambient side of the hold, and `gateway.AMBIENT_PRIORITY` is 1. A gist
   at priority 0 would be an ambient job impersonating a turn -- it would not be
   held while the brain streams, and task 14 Part F.6 measured what a priority-1
   call already costs an interactive TTFT. So: 1.
3. **It returns prose, not `one_liner` / `scene_words` / `notable_objects`.**
   Rules 9's "Gist fold" row folds three structured fields into the render.
   The describe call returns plain prose and there is no JSON schema behind it.
   Inventing the three fields would be inventing a gist engine the brief did not
   ask for, so the prose is carried as one field, `text`, and the structured
   fold is named in the results as not done.

**AND A FOURTH DIFFERENCE SINCE 2026-09-24 (task 88 Part A): the prompt.** The
first three were the differences from `camera.py`'s call that task 31 chose; the
prompt was deliberately NOT one of them, so that Part D's number was the same
call with a different frame source. That comparison is made and spent. On Ryan's
word the two calls now ask for opposite things -- one sentence here
(`GIST_SYSTEM`, `GIST_MAX_TOKENS` 60), a thorough paragraph in the tool
(`camera.DESCRIBE_SYSTEM`, `DEFAULT_CAMERA_MAX_TOKENS` 600) -- and the constants
must not be re-unified. The frame is still the same frame: 640 px, q85.

THE CADENCE IS THE RULES FILE'S, QUOTED. `docs/rules/perception.md` section 9,
"Rendering as a pure function; gist folded at publish", the "Gist fold" row --
the cadence is in that row's own reason column:

    "The gist engine runs every 60s when the room is active"

and the staleness rule is in the row itself: the fold is "withheld when
`last_good.ts` older than `180 s`" (`room_renderer.py:232-238`, `250-270`,
`345-397`, `482-513`, `597-610`), which caveat 14 names as
`SCENE_GIST_MAX_AGE_S 180`. Both are carried below. "When the room is active"
is carried as an option and is **off by default** for the same reason the
object detector's person gate is; see `ACTIVE_ONLY`.

IT DOES NOT RUN IN THE TICK, AND THAT IS NOT AN OPTIMISATION.
A Tier B describe call is seconds. The tick's budget is 97 ms. RRRobot ran the
gist in a worker off a single-slot `FrameSlot` (rules 10, "Decode": "published
to a single-slot `FrameSlot` for the object, pose, depth and enrichment
workers") and so does this: the stage hands a **reference** to the host BGR
array the face detector already built and returns. The tick pays the hand-off
and nothing else; the JPEG encode and the HTTP call are the worker's. **Both
costs are measured separately in the results and neither is folded into the
other** -- the tick's `gist` stage row is one window, the worker's own
`encode_ms` / `call_ms` are another, and they are not the same number.

WHY A REFERENCE IS SAFE. `faces_stage.as_bgr` allocates a NEW host array per
fresh tick (`_rgb_to_bgr`, or `cv2.imdecode`'s own buffer), and `FaceStage`
rebinds `_frame` rather than writing into it, so the worker's reference keeps
the frame it was given alive and unmodified for as long as it needs it. If that
ever becomes a copy-in-place, this is the line that breaks and the test
`test_the_worker_sees_the_frame_it_was_given` is what catches it.

NO NEW DEPENDENCY. `http.client` and `json` from the standard library, and
`cv2` for the resize and the encode -- which the deployed unit already supplies
in its overlay and which `detect_faces.preprocess` already requires. A box
without cv2 falls back to Pillow (`brain/pyproject.toml` carries it) and, with
neither, the stage records the reason and does nothing.

TASK 36 PART B: THE GIST YIELDS TO SPEECH, AND EVERY SLOT LEAVES A ROW.

Results 33 A.3.6 measured what this file costs the robot's mouth. Nine runs on
`bench19-speak`, `remote-idle`: the first byte is untouched (first chunk p50
586.4 ms against the 579 ms pre-gist baseline), but the stream **crosses below
real time** when a gist call sits six seconds or more inside it -- RTF p50
**0.9625** with an overlap >= 6 s against **1.2383** without, on the eight clean
runs. Below 1.0 the robot cannot keep its own mouth fed. The cause is not this
file's cost on gx10-1: the gist's Tier B and the TTS engine are **the same
box**, and for the 3.9 s p50 (8.2 s max) of a call the TTS is sharing gx10-2
with it. (The addresses this paragraph quoted when it was written,
`192.168.200.2:8004` and `192.168.200.2:8013`, were the 200G fabric's and are
unreachable since 2026-10-07/08; both services answer at `10.0.0.45` on the
LAN today, task 147. THE MEASUREMENT IS UNCHANGED and is not restated: the
claim it rests on is that the two engines share one box, which they still do.)

So the cadence slot now **yields**: no call starts while a run is speaking or
queued (`SpeechProbe`).

TASK 75 (2026-09-23) CHANGED BOTH HALVES OF THAT SENTENCE.

* **Part B.2, the yield's third leg.** It asked `turns.speech_outcome`, which
  is an annotation on a turn and not the speech pipeline's state, and on the
  live driven path it is written at the RUN's terminal -- 0.41 to 0.59 s
  before the reply's first PCM chunk exists. Eight calls started 0.35 to
  3.42 s inside a reply with up to 9.7 s of audio still to produce. The leg
  now reads the gateway's own `state.voice.speaking` row, which carries
  `VoiceSession._speech_pending()`.
* **Part B.1, the call already in flight.** It used not to be cancelled --
  "the cost of a yield is at most one call". Part A measured what that call
  costs Ryan's first clause (+814 ms) and the ruling of 2026-09-19 allows a
  voice turn to cancel ambient work to avoid a delay of a second or more, so
  an in-flight call is now ABORTED at voice onset (`GistStage.abort_for_voice`)
  and its slot is skipped, never retried. **BRIEF 600 (decision 216) changed
  the second half and widened the first**: a call is aborted too when the
  brain's reply hold says a reply is certain (598's `SpeechHold.reply_coming`,
  published beside the onset, `OnsetState.reply_coming`: a greeting or a bid
  has no onset of his), and an aborted slot is DUE AGAIN, run at the first
  fresh frame after his turn and the reply's last audio, the grid untouched.
  **BRIEF 897 (b)**: an onset the brain rules overheard (`ONSET_OVERHEARD`)
  is nobody's turn: it aborts nothing and holds no rerun, so a call a voice in
  the room aborted is made again at its ruling; and a due-again slot the
  store's yield finds speaking waits (re-probed each `AGAIN_PROBE_S`) rather
  than being spent before its grid.

And results 33 A.3.5 found the other half: 869 calls in a day, zero failures,
median cadence 60.1 s -- **and not one ledger row**. All of that had to be
recovered by parsing `perception.log`, which rotates. Every slot now writes one
`ledger` row, `gist_call` or `gist_skipped`, so the cadence, its cost and its
yields are readable from the store.

WHAT IS NOT ON THAT ROW, AND WHY: `text`. See `_call_row`.
"""

from __future__ import annotations

import base64
import contextlib
import json
import logging
import os
import re
import socket as socketlib
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from . import sampling as _sampling
from .ingest_head import (
    RUN_LIVE,
    RUN_LOOKBACK_S,
    RUN_QUEUED,
    RUN_ROWS_LIMIT,
    RUN_TERMINAL,
    FrameSlot,
    _iso,
    _split_url,
    utcnow,
)
from .row_keys import (
    CANCELLED_ONSET,
    CONVERSATION_ACTIVE,
    GIST_ACTIVITY,
    GIST_INTERRUPTIBLE,
    GIST_PEOPLE_IN_FRAME,
    LOOK_CANCELLED,
    LOOK_GUARD_STATE,
    LOOK_GUARD_TRIPPED,
    LOOK_MS,
    LOOK_TIER,
    SCENE_STATE_KEY,
    SPEAKING_BUSY,
    SPEAKING_DEADLINE_WALL,
    SPEAKING_PID,
    SPEAKING_RUN_ID,
    SPEAKING_SCHEMA,
    SPEAKING_SEQ,
    SPEAKING_SESSION_ID,
    SPEAKING_STATE_KEY,
    SPEAKING_VERSION,
    SPEAKING_WRITTEN_WALL,
    SWALLOWED_SITE_GIST_ROOM_ACTIVE,
    SWALLOWED_SITE_GIST_RUNS_BUSY,
    SWALLOWED_SITE_GIST_SPEAKING_VERDICT,
    SWALLOWED_SITE_GIST_SPEECH_BUSY,
    SWALLOWED_SITE_GIST_STATE_BUSY,
)
from .speech_onset import OnsetReader, OnsetState
from .swallow import no_swallow_recorder

log = logging.getLogger(__name__)

#: rules 9, "Gist fold", reason column: "The gist engine runs every 60s when
#: the room is active". CARRY.
GIST_EVERY_S = 60.0

#: BRIEF 897 (b): how often a slot due again after an abort re-asks the
#: store's yield while that still reads the robot speaking (one store round
#: trip a second at most, never one per tick).
AGAIN_PROBE_S = 1.0

#: rules 9, same row: the fold is "withheld when `last_good.ts` older than
#: `180 s`"; caveat 14: `SCENE_GIST_MAX_AGE_S 180`. CARRY.
GIST_MAX_AGE_S = 180.0

#: rules 9, same reason: "when the room is active". Carried as a knob and OFF
#: by default this slice -- a gist of an empty room is exactly what tells the
#: model the room is empty, and Part D's measurement must not depend on
#: somebody standing in the frame. `GistStage(active_only=True)` carries it.
ACTIVE_ONLY = False

#: `brain/src/brain/tools/config.py`: `DEFAULT_CAMERA_MAX_PX` 640,
#: `DEFAULT_CAMERA_JPEG_QUALITY` 85, `DEFAULT_CAMERA_DEADLINE_S` 25.0. The
#: FRAME is still the camera tool's frame -- same size, same quality, same
#: deadline -- so the two calls still see the same picture.
#:
#: **THE TOKEN CEILING IS NO LONGER SHARED.** It was `DEFAULT_CAMERA_MAX_TOKENS`
#: 220 until 2026-09-24; see `GIST_MAX_TOKENS` below and `GIST_SYSTEM` for why
#: the two calls diverged on Ryan's word. The camera tool's own ceiling went
#: the other way, to 600.
MAX_PX = 640
JPEG_QUALITY = 85
DEADLINE_S = 25.0

#: TASK 88 PART A: THE GIST'S OWN CEILING, and it is a ceiling, not a target.
#: The one-sentence ask of `GIST_SYSTEM` was about twenty words; 60 tokens is
#: roughly three times that, so the model stops itself and this number only
#: catches a runaway. **A cap that cuts a sentence mid-word is the wrong cap**,
#: which is why it is not 30: the Scene line would then end on an ellipsis on
#: every turn and the thing task 88 bought would be spent on a worse render.
#:
#: WHETHER IT EVER BITES IS NOT ASSUMED: `finish_reason` rides the `gist_call`
#: row (`GistResult.finish_reason`, `_call_row`), so `finish_reason='length'`
#: is a query and not a guess. If it appears, this number goes up.
#:
#: NO ENV OVERRIDE EXISTS. Unlike the camera tool's `BRAIN_CAMERA_MAX_TOKENS`,
#: nothing reads an environment variable for this: the live value is this
#: value, read once at import and put on the wire by `TierBClient.complete`.
#: RAISED FROM 60 TO 81 BY TASK 132'S MEASUREMENT, not by a guess. The two
#: structured lines cost, paired on the identical frame and interleaved with
#: their control over 40 pairs on Tier B (`bench/132/two-lines-*.json`, 40 of 40
#: rows clean by the engine's own `_count` deltas): p50 +10 tokens, p95 +11,
#: MAX +21. The ceiling takes the MAX and not the median, because a ceiling's
#: whole job is the tail -- the median never needed it.
#:
#: WHAT THE MEASUREMENT COULD NOT SEE: its frames were an empty room (the one
#: real frame this box has, `bench/12/partC/00-camera-probe.jpg`), where the
#: sentence is "The room is empty." at 6 tokens. An occupied frame's sentence is
#: longer (the brain's own p50 is 111 chars), so the BASE is bigger live even
#: though the INCREMENT is the two fixed lines. The live base is a query on
#: gx10-1's store (`gist_call.completion_tokens`), and `finish_reason='length'`
#: per day is the instrument that says whether this number is still too low --
#: which is task 88's rule for this constant and the reason it is on the row.
GIST_MAX_TOKENS = 81

# ------------------------------- TASK 132 PART B2: the structured gist
#
# The gist answers a second and a third question in two extra LINES, and this
# module's job is to take them off the sentence before anything renders it. The
# prompt that asks for them is held as a patch under `bench/132/` until the
# landing; this parser is written to be correct against TODAY'S answers too (a
# sentence with no lines parses to `unknown`/`None`), so it lands first and the
# prompt lands second -- the prompt rule, from the parser's side.

#: THE ENUM IS CLOSED. A value outside it is `unknown`, never passed through:
#: the point of an enum is that a reader can switch on it, and a free-text
#: activity would be the prose this row exists not to carry.
ACTIVITY_IDLE = "idle"
ACTIVITY_DESK = "desk"
ACTIVITY_EATING = "eating"
ACTIVITY_TALKING = "talking"
ACTIVITY_MOVING = "moving"
ACTIVITY_RESTING = "resting"
#: Both "the model did not say" and "the model said something not in the list".
#: They are deliberately ONE value: a consumer's decision is the same for both
#: (do not act on the activity), and the two are told apart on the `gist_call`
#: row by whether `activity_raw` is null or a word.
ACTIVITY_UNKNOWN = "unknown"
ACTIVITIES: tuple[str, ...] = (
    ACTIVITY_IDLE, ACTIVITY_DESK, ACTIVITY_EATING, ACTIVITY_TALKING,
    ACTIVITY_MOVING, ACTIVITY_RESTING, ACTIVITY_UNKNOWN,
)

#: The two keys, as the fold publishes them and as the prompt asks for them.
#: IMPORTED, not spelled here: they are `room_now.gist`'s keys, so they live in
#: `row_keys.py` with the rest of that surface's census and this module is one
#: reader of them (the `pcm_sec`/`pcm_seconds` fault is two spellings, and a
#: local re-definition beside an imported one is exactly that).
ACTIVITY_KEY = GIST_ACTIVITY
INTERRUPTIBLE_KEY = GIST_INTERRUPTIBLE
#: TASK 133 PART B's third key, imported for the same reason as the other two.
PEOPLE_IN_FRAME_KEY = GIST_PEOPLE_IN_FRAME

#: How many CONSECUTIVE gists must agree before a change of activity is
#: published. Two, from the brief: one gist is a 640 px JPEG and a 60-token
#: answer, and the Scene line is read by the model that decides whether to
#: speak, so a single misread would move the robot's behaviour for 60 s.
ACTIVITY_CONFIRM_N = 2

#: `activity: desk` / `interruptible: 0.7`, anywhere in the answer and in
#: either order. Anchored at a line start so a sentence that happens to contain
#: the word (". . . talking: a man at a desk") is not eaten.
_STRUCTURED_LINE = re.compile(
    r"^\s*[-*]?\s*(activity|interruptible|people_in_frame)\s*[:=]\s*(.*)$",
    re.IGNORECASE)

#: TASK 133 PART B. The count's value: a WHOLE NUMBER and nothing else, at the
#: start of the value, up to three digits. Deliberately not `_LEADING_NUMBER`
#: (which accepts `0.`, `.7` and `1` because interruptibility is a fraction):
#: "1.5 people" is not a count, and a parser that read it as 1 would be
#: inventing a reading out of an answer that did not answer. Anything this does
#: not match leaves the count `None`, which every reader must treat as NO
#: READING -- not as zero, and not as one.
_COUNT_VALUE = re.compile(r"^(\d{1,3})(?!\d|\.\d)")

#: The leading number of a value like `0.7`, `0.`, `1`, or `0.7 (he is eating)`.
_LEADING_NUMBER = re.compile(r"^([01](?:\.\d*)?|\.\d+)")


@dataclass(frozen=True)
class Answer:
    """One gist answer, split into the sentence and the closed lines.

    TASK 133 PART B: this type exists because the answer grew a third field and
    `parse_structured`'s four-tuple is already the shape two benches recorded a
    measurement through (`bench/132/bench_two_lines.py`,
    `bench/133/gx10-2/bench_frames.py`). A bench is a record of what was run; it
    is not edited after it has produced a result file, so the parser returns a
    named shape and the four-tuple stays available as a view of it.

    `people_in_frame` is `None` for BOTH "the model did not answer" and "the
    answer was not a whole number" -- one value, because every consumer's
    decision is the same for both (no reading, so no action), and the two are
    told apart on the `gist_call` row by whether `chars` shows an answer at all.
    It is NEVER coerced to 0: zero people is a reading, and a missing reading is
    not one. Results 132 A4 measured this field parsing on 38 of 40 answers and
    agreeing with itself on 17 of 19 byte-identical frames **on the camera
    tool's body**, with both misses parse failures and never a different count;
    on THIS body it is unmeasured, which is exactly why no reader may guess.
    """

    text: str
    activity: str = ACTIVITY_UNKNOWN
    interruptible: float | None = None
    activity_raw: str | None = None
    people_in_frame: int | None = None


def parse_structured(raw: str) -> tuple[str, str, float | None, str | None]:
    """`parse_answer`'s first four fields, for the readers that predate the
    fifth. NO PARSING OF ITS OWN -- see `Answer`."""
    found = parse_answer(raw)
    return (found.text, found.activity, found.interruptible, found.activity_raw)


def parse_answer(raw: str) -> Answer:
    """Split a gist answer into the sentence and the closed lines.

    `people_in_frame` is task 133 Part B's closed count. `activity_raw` is what
    the model actually said when that word was not in the enum, and `None` when
    it said nothing or said something valid: it is the field that tells "the
    prompt is not landed yet" from "the model is inventing activities", which
    the enum alone cannot (both read `unknown`).

    THE SENTENCE IS WHAT IS LEFT, and that is the whole reason this runs before
    anything renders: `brain/context/blocks._gist_line` puts `gist["text"]` in
    front of the model, so a line left in `text` would be read to the model as
    part of the description of the room.

    A CUT-OFF ANSWER IS THE EXPECTED CASE, not an error: `GIST_MAX_TOKENS` ends
    the reply mid-token, so the last line can be `activity: ta`, `activity:` or
    a bare `interrup`. Each parses to `unknown`/`None` and is STRIPPED, because
    a fragment of a key name is not a description of the room either.
    """
    if not raw:
        return Answer(text="")
    activity = ACTIVITY_UNKNOWN
    activity_raw: str | None = None
    interruptible: float | None = None
    people: int | None = None
    kept: list[str] = []
    lines = raw.splitlines()
    for i, line in enumerate(lines):
        match = _STRUCTURED_LINE.match(line)
        if match is None:
            # A TRAILING FRAGMENT OF A KEY NAME, on the last line only, where
            # the ceiling cuts. `interrup` is not a sentence; `in` is, so the
            # fragment must be long enough to be unambiguous.
            bare = line.strip().strip("-*").strip().lower()
            if (i == len(lines) - 1 and len(bare) >= 4
                    and (ACTIVITY_KEY.startswith(bare)
                         or INTERRUPTIBLE_KEY.startswith(bare)
                         or PEOPLE_IN_FRAME_KEY.startswith(bare))):
                continue
            kept.append(line)
            continue
        key, value = match.group(1).lower(), match.group(2).strip()
        if key == ACTIVITY_KEY:
            word = value.strip().strip(".,;").lower()
            if word in ACTIVITIES:
                activity = word
            elif word:
                #: Kept as a READING, never as the activity: a word outside the
                #: enum is exactly what a closed vocabulary refuses.
                activity_raw = word[:32]
        elif key == PEOPLE_IN_FRAME_KEY:
            #: TASK 133 PART B. A WHOLE NUMBER OR NO READING. The line is
            #: stripped from the sentence either way -- that is what this branch
            #: being inside the one loop buys, and it is the half that matters
            #: most: an unparseable `people_in_frame:` line left in `text` would
            #: be read TO THE MODEL as part of the description of the room.
            count = _COUNT_VALUE.match(value)
            if count is not None:
                people = int(count.group(1))
        else:
            number = _LEADING_NUMBER.match(value)
            if number is not None:
                found = float(number.group(1))
                #: NOT CLAMPED. A number outside [0, 1] is a model that did not
                #: answer the question asked, and clamping it to 1.0 would
                #: invent a confident reading out of a broken one.
                if 0.0 <= found <= 1.0:
                    interruptible = found
    sentence = " ".join(part.strip() for part in kept if part.strip()).strip()
    return Answer(text=sentence, activity=activity, interruptible=interruptible,
                  activity_raw=activity_raw, people_in_frame=people)


class ActivityConfirm:
    """The two-gist confirm: a CHANGE is published only when two agree.

    One gist is one 640 px JPEG and one 60-token answer, and the Scene line it
    feeds is read by the model deciding whether to speak, so a single misread
    would steer the robot for the 60 s until the next gist. Requiring the new
    value twice in a row costs one cadence of lag on a real change and refuses
    every single-frame flicker.

    `unknown` IS CONFIRMED THE SAME WAY, deliberately: one unparseable answer
    must not wipe a known activity, so the fold keeps the last confirmed value
    until two consecutive gists fail to name one. The first publish therefore
    lags one gist, because `unknown` -> anything is itself a change.
    """

    def __init__(self, *, need: int = ACTIVITY_CONFIRM_N) -> None:
        self.need = int(need)
        self.value = ACTIVITY_UNKNOWN
        self.pending: str | None = None
        self.pending_n = 0
        self.changes = 0
        self.refused = 0

    def offer(self, activity: str) -> str:
        """One gist's reading. Returns the value the fold should publish."""
        word = activity if activity in ACTIVITIES else ACTIVITY_UNKNOWN
        if word == self.value:
            self.pending, self.pending_n = None, 0
            return self.value
        if word == self.pending:
            self.pending_n += 1
        else:
            self.pending, self.pending_n = word, 1
        if self.pending_n >= self.need:
            self.value = word
            self.pending, self.pending_n = None, 0
            self.changes += 1
        else:
            self.refused += 1
        return self.value

    def describe(self) -> dict[str, Any]:
        return {"activity": self.value, "pending": self.pending,
                "pending_n": self.pending_n, "need": self.need,
                "changes": self.changes, "refused": self.refused}


#: The two `finish_reason` values this call can come back with, one constant
#: each so a query, a log line and a test spell them the same way. `length` is
#: the engine saying `GIST_MAX_TOKENS` bit; `stop` is the model finishing.
FINISH_LENGTH = "length"
FINISH_STOP = "stop"

#: `gateway.AMBIENT_PRIORITY`. See the module docstring, difference 2.
PRIORITY = 1

# ------------------------------------------- TASK 36 PART B.1: the yield

#: THESE FOUR LIVE IN `ingest_head.py`, NOT HERE, and are imported rather than
#: re-spelled. `StoreIdleProbe` asks the same question about the same rows
#: (task 36 Part L), `ingest_head` is the lower module -- it cannot import this
#: one, which imports it -- and two spellings of "which states are live" is the
#: fault CLAUDE.md names. One constant, two readers.

#: THE AUDIO TAIL AFTER THE RUN ENDS, AND IT IS NOT SECONDS. A run reaches
#: FINAL when *generation* stops; the reply is still being spoken after that.
#: `turns.speech_outcome` is NULL until the gateway sees the end of the audio
#: (migration 0009), so an assistant turn with no outcome is a reply whose audio
#: has not finished -- and the tail is long. Measured on this box, 2026-09-13,
#: 826 traces:
#:
#:     audio end (tts_trace.t0_ts + totals.t_last_sent_ms) minus the run's
#:     terminal `runs.ts`:  p50 9.29 s, p95 30.44 s, max 123.14 s
#:
#: which is why this is 120 s and not the "seconds, not minutes" that
#: `StoreIdleProbe.UNSPOKEN_GRACE_S`'s docstring asserts from task 21. The
#: number is the same 120 s that probe already uses; only the justification is
#: now a measurement. The cost of it being too LONG is bounded and visible: a
#: turn whose outcome never arrives (1516 assistant rows in this store have
#: NULL forever -- `SELECT COUNT(*) FROM turns WHERE role='assistant' AND
#: speech_outcome IS NULL` -> 1516) suppresses at most two 60 s slots, each of
#: which writes its own `gist_skipped` row naming the turn.
#:
#: TASK 75 PART B.2: **this is no longer a query window.** The third leg does
#: not read `turns` any more (see `SpeechProbe`), so nothing here is compared
#: against 120 s. The measurement above is kept because it is what
#: `brain.speaking_state.CEILING_S` (180 s) is sized from -- that p95 of 30.4 s
#: and that max of 123.14 s are the quantity a ceiling on a busy row must
#: clear -- and because the next reader of this file will otherwise re-derive
#: it. Nothing reads the constant.
UNSPOKEN_GRACE_S = 120.0

#: Assistant turns read per check, when there was such a check. TASK 75 PART
#: B.2 removed the read; kept for the same reason as `UNSPOKEN_GRACE_S`, and
#: read by nothing.
TURN_ROWS_LIMIT = 20

#: The skip reasons, one constant each. These are the `reason` on the
#: `gist_skipped` ledger row AND the suffix of the counter on the tick_summary
#: row, so a reader grepping for one finds the other.
REASON_QUEUED = "run_queued"
REASON_STREAMING = "run_streaming"
#: HISTORIC, and still exported because 270 `gist_skipped` rows on this box
#: carry it (2026-09-14T02:21:14.367Z to 2026-09-23T19:52:43.050Z). It is what
#: the third leg said while that leg read `turns.speech_outcome`; nothing
#: writes it any more. Task 75 Part B.2 replaced the leg -- see
#: `REASON_SPEAKING` and `row_keys.SPEAKING_STATE_KEY`.
REASON_UNSPOKEN = "reply_unspoken"

#: The third leg's reason since task 75 Part B.2: the gateway's own
#: `state.voice.speaking` row says this reply still has audio to make.
REASON_SPEAKING = "reply_speaking"
REASON_UNREADABLE = "store_unreadable"
#: TASK 75 PART B.1: the in-flight call's own reason, on a `gist_call` row
#: and not a `gist_skipped` one -- the slot WAS taken and a request WAS sent,
#: and a row that said "skipped" would make the cadence unreadable. It is the
#: same designed-abort vocabulary the quiet gate already excludes from
#: engine-side errors (CLAUDE.md: "`AmbientAborted ... aborted_for_voice` is
#: the priority system working").
REASON_ABORTED_VOICE = "aborted_for_voice"

SKIP_REASONS = (REASON_QUEUED, REASON_STREAMING, REASON_SPEAKING,
                REASON_UNSPOKEN, REASON_UNREADABLE)

#: How often the watcher re-reads the onset channel while a call is in flight.
#: The same 50 ms `sev.ONSET_WATCH_S` uses, and for the same reason: an onset
#: is acted on within one period plus one ~9 us tmpfs read
#: (`bench/54/gx10-1/B/read-cost.txt`), and the tick's own 14 Hz (71 ms) is
#: slower than that before any of its jitter. Not imported from `sev`, which
#: imports THIS module.
ONSET_WATCH_S = 0.05

#: The onset file's path, and the switch. `sev.ONSET_PATH_ENV` is SEV's own
#: (`PERCEPTION_SEV_ONSET_PATH`) and is deliberately NOT reused: the two
#: stages read the same channel but are switched on independently, and one
#: env name for two consumers is how a box ends up with a stage nobody meant
#: to disable. Unset, `OnsetReader` finds the default path itself.
ONSET_PATH_ENV = "PERCEPTION_GIST_ONSET_PATH"
ONSET_ENV = "PERCEPTION_GIST_ABORT_ON_VOICE"

#: The two ledger events. Exported so a test, a console view and a query all
#: spell them the same way.
ROW_CALL = "gist_call"
ROW_SKIPPED = "gist_skipped"

#: `docs/contracts/store.md`: "`writer` is the process or module name". The
#: tick's rows are `perception.tick`, the room's `perception.room`, the object
#: worker's `perception.objects`; the gist is its own worker and its own name.
GIST_WRITER = "perception.gist"

#: The hand-off queue between the gist worker and the tick thread. THE WORKER
#: NEVER TOUCHES THE STORE: `StoreSocketLedger` is one socket with no lock and
#: a strict request/reply pairing, so a second thread writing to it would
#: interleave two JSON lines and hand each caller the other's reply. The worker
#: queues its row and the next tick (125 ms at 8 Hz) appends it, which keeps
#: every store call on the one thread that already makes them. Bounded because
#: a store that is refusing rows must not grow the heap; an overflow drops the
#: OLDEST row and counts it in `rows_lost`.
ROWS_MAX = 64

#: TASK 88 PART A, 2026-09-24: **THE TWO PROMPTS DIVERGED, ON RYAN'S WORD.**
#:
#: Until today this constant was `brain/src/brain/tools/camera.py`'s
#: `DESCRIBE_SYSTEM` spelled out again, word for word, because task 31 Part D
#: wanted "the brain's existing gist call, fed a frame instead of a JPEG" and
#: a different prompt would have made the comparison not a comparison. **That
#: reason is spent**: the comparison was made and recorded, and the two callers
#: want opposite things. Ryan, 2026-09-24 05:0xZ, both rulings verbatim:
#:
#:     "I think the camera tool should return a much more detailed
#:      description."
#:
#:     "otherwise the persistant scene gist is fine if shorter is useful"
#:
#: SHORTER IS USEFUL HERE BECAUSE NOTHING READS THE REST. The gist's only
#: model-facing reader is the Room block's Scene line, and that line is
#: `_clamp(text, GIST_MAX_CHARS)` -- 140 characters, a whole first sentence
#: when one fits and a word-boundary ellipsis when none does
#: (`brain/src/brain/context/blocks.py`, `_clamp` and `_gist_line`). Two thirds
#: of every gist was read by nothing while the call was 97 percent of Tier B's
#: traffic. The camera tool went the other way -- a thorough paragraph, its own
#: 600-token ceiling -- so the two constants must NOT be re-unified by a later
#: tidy-up; `tests/rules/test_perception_part_d.py` holds them apart.
#:
#: WHY ONE SENTENCE AND WHY TWENTY WORDS. `_clamp` only returns text ending on
#: a full stop when the first sentence FITS inside 140 characters; **a single
#: sentence longer than that still comes out with an ellipsis**, because the
#: terminator `_clamp` looks for is ". " and a one-sentence answer has its full
#: stop at the very end with no space after it. So "one sentence" alone does
#: not buy the whole thought -- the length has to be asked for too. Twenty
#: words is about 114 characters, which is where the fitting first sentences
#: already sat (p50 111 chars, `blocks.py`).
#:
#: **BRIEF 617: THE LENGTH IS ASKED FOR IN WORDS, WITH NO NUMBER.** Nothing
#: holds a gist to twenty words: perception applies only `GIST_MAX_TOKENS`, a
#: runaway catch, and the brain's Scene line clamps CHARACTERS
#: (`blocks.GIST_MAX_CHARS`). A figure nothing keeps is a limit the model is
#: told and never held to (613's rule), so the prompt asks for the sentence to
#: be kept short and states no count. No limit is added or changed.
#:
#: THE PERSON COUNT IS ASKED FOR EXPLICITLY. The Scene line renders directly
#: beside the roster in the same Room block, so a sentence that says "two
#: people" under a roster of one is a contradiction inside one prompt.
#:
#: TASK 133 PART B: AND IT IS ASKED AGAIN AS A CLOSED LINE, because the sentence
#: is PROSE. The sentence has said "how many people" since the gist landed and
#: that number is unreadable by anything but a model: `brain/mind_loop/presence`
#: now refuses a name-ask unless a FRESH frame holds more people than the room
#: model has identified, and a rule that gates speech cannot be fed by parsing
#: English numerals out of `GIST_TEXT`. So the count is asked for a second time
#: in the one shape a reader can switch on, and parsed off the sentence before
#: anything renders it (`parse_answer`).
#:
#: WHY THIS LINE IS FIRST AND NOT LAST, which is the opposite of the rule
#: `bench/132/gist-system-two-lines.patch` states for its own two lines ("the
#: lines are at the END ... a ceiling that bites must cost the structured lines
#: and never the sentence"). The sentence still comes first, so that rule is
#: kept. Among the STRUCTURED lines this one is first because it is the only one
#: that gates an action: `activity` and `interruptible` are telemetry today
#: (results 132 A2 -- `interruptible` disagreed with itself on 16 of 19
#: byte-identical frames and must not be consumed, and no consumer reads
#: `activity` yet), while a cut `people_in_frame` line is a name-ask refused for
#: a reason that is not about the room. WHOEVER APPLIES THE HELD 132 PATCH:
#: append its two lines AFTER this one and leave this one where it is.
#:
#: THE CEILING IS NOT RAISED, AND THAT IS MEASURED AND NOT ASSUMED. Results 132
#: section 3 set `GIST_MAX_TOKENS` at 81 as "60 + 21", the old ceiling plus the
#: measured MAX paired delta of the two-line prompt; the absolute max completion
#: over 40 frames was 27 tokens on the new prompt and 30 on the old. One further
#: closed line of ~8 tokens leaves the longest answer that run saw near 35,
#: under half of 81. `finish_reason='length'` on the `gist_call` row is the
#: standing instrument that says if that is ever wrong (132 section 3), and a
#: cut line parses to `None`, which is a NO-ASK -- the ceiling can cost a name
#: that should have been asked for, never a name asked for wrongly.
GIST_SYSTEM = (
    "You are the robot's eyes. In ONE plain sentence, kept short, "
    "say how many people are in the frame and what they are doing, "
    "and add the setting or the light only if the sentence still has room. "
    "If there is nobody in the frame, say the room is empty. Report only "
    "what is visible. One sentence only: no preamble, no list, no second "
    "sentence, no speculation, no commentary about the image or the camera. "
    "Then, on three further lines and nothing else, answer:\n"
    "people_in_frame: <integer>\n"
    "activity: one of idle, desk, eating, talking, moving, resting, unknown\n"
    "interruptible: a number from 0 to 1, how free the person looks to be "
    "interrupted right now (1 is free, 0 is deeply occupied)"
)
QUESTION = "What is in front of you right now?"


def _env(*names: str, default: str = "") -> str:
    for name in names:
        value = os.environ.get(name)
        if value and value.strip():
            return value.strip()
    return default


#: The verdicts `speaking_verdict` returns on the `detail` of a not-busy read,
#: so a reader of a `gist_skipped` row -- or of `describe()` -- can tell "the
#: gateway says it is quiet" from "there is no gateway".
SPEAKING_NO_ROW = "no_row"
SPEAKING_SCHEMA_UNKNOWN = "schema"
SPEAKING_EXPIRED = "ceiling"
SPEAKING_WRITER_GONE = "writer_gone"
SPEAKING_QUIET = "quiet"
SPEAKING_SPEAKING = "speaking"


def _writer_alive(pid: Any) -> bool:
    """`os.kill(pid, 0)`. EPERM means the process EXISTS and is not ours.

    Spelled the same way `speech_onset._pid_alive` spells it, and for the same
    reason: reading EPERM as "gone" would fail in the direction that happens to
    be safe here, and a wrong reading that happens to be safe is how a check
    stops measuring anything.
    """
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return True
    return True


def speaking_verdict(row: Any, now: float,
                     swallowed: Callable[[str, BaseException], None] | None = None,
                     ) -> tuple[bool, dict[str, Any]]:
    """Is the gateway still making audio? `state.voice.speaking`, read once.

    TASK 75 PART B.2. The row is `brain.speaking_state.SpeakingWriter`'s and
    carries `VoiceSession._speech_pending()` -- the gateway's own predicate for
    "is any of this reply's speech still anywhere in the pipeline", which is
    the one `_maybe_finish_turn` turns on. Nothing here recomputes it and
    nothing here reads `turns` or `speech_outcome`: that column is an
    annotation on a turn, written at the RUN's terminal by `note_run_end` on
    the live driven path, 0.41 to 0.59 s before the reply's first PCM chunk
    exists, and reading it as "the audio has ended" is what let eight Tier B
    calls start inside eight of Ryan's replies (task 75 Part A/B).

    EVERY UNKNOWN IS NOT BUSY, and the ceiling is what makes that safe in the
    other direction: a gateway killed mid-reply never writes its falling edge,
    and `_skip_slot` has no starvation floor, so a row that could stay busy
    for ever would silence the scene gist for ever. A missing row (no brain,
    or a brain that has not spoken since it started), an unrecognised schema,
    a row past `deadline_wall`, a busy row with NO deadline at all, and a busy
    row whose writer PID is gone all read not busy, each with its own verdict
    on the row.

    A store read that RAISES is NOT one of these: that is handled by the
    caller and stays `REASON_UNREADABLE`, "unknown is not quiet", because a
    socket that will not answer is a different fact from an absent claim.

    A json column that will not PARSE reads not busy like the rest, and says
    so on `swallowed` (task 122): that one decides silently in the direction
    that lets a gist call start inside a reply, so it writes the swallowed-
    exception row the stage's other silent handlers write.
    """
    if not isinstance(row, dict):
        return False, {"verdict": SPEAKING_NO_ROW}
    state = row.get("json")
    if isinstance(state, str):
        # The `model_gateway` trap's shape (CLAUDE.md, task 72 addendum): a
        # json column that arrives as a STRING. `Store.query` decodes it, but
        # a client that hands back the raw column must not read as quiet.
        try:
            state = json.loads(state)
        except Exception as exc:  # noqa: BLE001
            (swallowed or no_swallow_recorder)(SWALLOWED_SITE_GIST_SPEAKING_VERDICT, exc)
            return False, {"verdict": SPEAKING_SCHEMA_UNKNOWN}
    if not isinstance(state, dict) or state.get(SPEAKING_VERSION) != SPEAKING_SCHEMA:
        return False, {"verdict": SPEAKING_SCHEMA_UNKNOWN}
    detail = {"verdict": SPEAKING_SPEAKING,
              "seq": state.get(SPEAKING_SEQ),
              "pid": state.get(SPEAKING_PID),
              "session_id": state.get(SPEAKING_SESSION_ID),
              "run_id": state.get(SPEAKING_RUN_ID),
              "written_wall": state.get(SPEAKING_WRITTEN_WALL),
              "deadline_wall": state.get(SPEAKING_DEADLINE_WALL),
              "updated_at": row.get("updated_at")}
    if not state.get(SPEAKING_BUSY):
        return False, {**detail, "verdict": SPEAKING_QUIET}
    deadline = state.get(SPEAKING_DEADLINE_WALL)
    try:
        expired = deadline is None or float(now) >= float(deadline)
    except (TypeError, ValueError):
        expired = True
    if expired:
        return False, {**detail, "verdict": SPEAKING_EXPIRED}
    if not _writer_alive(state.get(SPEAKING_PID)):
        return False, {**detail, "verdict": SPEAKING_WRITER_GONE}
    return True, detail


class SpeechProbe:
    """"Is a run speaking or queued?", answered from the store's own rows.

    READ ONLY, AND OVER THE SAME SOCKET THE LEDGER ROWS GO OUT ON. It takes a
    `query(table, where=, order=, limit=)` callable, so the socket client, an
    in-process `Store` and a test stub all fit -- the same seam
    `StoreIdleProbe` uses.

    WHAT "SPEAKING OR QUEUED" IS, IN ROWS THAT ACTUALLY EXIST. Three, in the
    order they become true:

      1. **queued** -- a run whose newest `runs` row is `PENDING`. The model
         has not started generating. It is included because the first chunk of
         audio is 586 ms behind it (results 33 A.3.6) and a gist call is 3.9 s
         at p50: a call started at PENDING lands *entirely* inside the reply.
         Yielding only at STREAMING would yield too late to matter.
      2. **generating** -- newest row `STREAMING`. Audio is being produced
         clause by clause; this is the window A.3.6 measured the collapse in.
      3. **still being spoken** -- the gateway's own `state.voice.speaking`
         row (`row_keys.SPEAKING_STATE_KEY`) says this reply still has audio
         to make. FINAL is the end of *generation*; the audio runs on for a
         measured p50 of 9.3 s and a p95 of 30.4 s after it.

         **TASK 75 PART B.2 REPLACED THIS LEG, AND THE OLD ONE WAS WRONG.** It
         used to ask `turns.speech_outcome IS NULL`. That column is not the
         speech pipeline's state: it is an annotation written by
         `mind_loop/speech_outcome.py`, and on the live driven path the
         reply's FIRST PCM chunk arrives **0.41 to 0.59 s after the run's
         terminal** (task 75 Part B, all eight of Part A's calls). So
         `driven.RunObserver.on_frame`'s terminal branch finds `audio_open`
         False, calls `note_run_end`, and writes `speech_outcome='silent'` on
         a reply that has not made a sound. `audio.start` clears the
         recorder's in-memory `marked` flag half a second later so `audio.end`
         will write again -- but the COLUMN is non-NULL for the whole of the
         audio in between, and this leg read that as "already spoken". Eight
         gist calls started 0.35 to 3.42 s inside a reply with 0.7 to 9.7 s of
         audio still to produce. `bench/75/gx10-1/` holds the queries.

         The new leg reads what the gateway itself turns on
         (`VoiceSession._speech_pending`) and never `turns`. Its failure
         directions are in `speaking_verdict`.

    THE BUG THIS DOES NOT COPY. `StoreIdleProbe.idle()` asks the same question
    as `query("runs", where={"state": ["PENDING", "STREAMING"]}, order="id
    desc", limit=1)`. `runs` is append-only -- one row per transition -- so that
    query returns the newest PENDING/STREAMING row **ever written**, which on
    this box is `r4e0bc08f7c53` at 2026-09-13T21:40:25.483Z, a run that reached
    FINAL 462 ms later. It has been "not idle" since the first run of its life
    and will be for ever. The state of a run is the state on its newest row.

    NO SESSION IS EXEMPT. The TTS engine is one engine on one box; a bench
    session's reply contends with a gist exactly as the robot's does, and
    results 33 A.3.6 run 8 is what an exemption costs -- a whitelist is how a
    live turn got read as the effect under study. The probe reads every session
    and names the one it found on the row.

    A READ RAISES (`docs/contracts/store.md`, "Shutdown, and what a client may
    assume"; `tick.StoreSocketLedger.query`) and the raise is the answer:
    **unknown is not quiet**. The gist yields, the row says
    `store_unreadable`, and the counter says how often. The direction is chosen
    deliberately: a store that cannot be read is usually a brain that is not
    running, so the yield costs a gist and no speech; the other direction costs
    the robot's mouth, which is the fault this part exists to fix.
    """

    def __init__(self, query: Callable[..., list[dict]], *,
                 now: Callable[[], float] = time.time,
                 lookback_s: float = RUN_LOOKBACK_S,
                 swallowed: Callable[[str, BaseException], None] | None = None,
                 ) -> None:
        self._query = query
        self._now = now
        self.lookback_s = float(lookback_s)
        self.reads = 0
        self.read_errors = 0
        #: TASK 113. Injected, never a module singleton: this object holds no
        #: store and cannot write its own row, and a process-wide recorder
        #: would need a fixture in every test that builds a stage.
        self._swallowed = swallowed or no_swallow_recorder

    def busy(self) -> tuple[bool, str, dict[str, Any]]:
        """`(busy, reason, detail)`. `reason` is "" exactly when not busy."""
        self.reads += 1
        now = self._now()
        try:
            rows = self._query("runs",
                               where={"ts": {">=": _iso(now - self.lookback_s)}},
                               order="id desc", limit=RUN_ROWS_LIMIT) or []
        except Exception as exc:  # noqa: BLE001 -- a read raises on purpose
            self.read_errors += 1
            # TASK 113: this handler DECIDES, and used to decide in silence.
            # Returning BUSY stops the gist stage, which from outside is
            # indistinguishable from a quiet room.
            self._swallowed(SWALLOWED_SITE_GIST_RUNS_BUSY, exc)
            return True, REASON_UNREADABLE, {"table": "runs",
                                             "error": f"{type(exc).__name__}: {exc}"}
        seen: set[Any] = set()
        for row in rows:                      # newest first: the first row per
            run_id = row.get("run_id")        # run_id IS that run's newest row
            if run_id in seen:
                continue
            seen.add(run_id)
            state = row.get("state")
            if state in RUN_LIVE:
                reason = REASON_QUEUED if state == RUN_QUEUED else REASON_STREAMING
                return True, reason, {"run_id": run_id, "state": state,
                                      "session_id": row.get("session_id"),
                                      "ts": row.get("ts")}
        try:
            rows = self._query("state", where={"key": SPEAKING_STATE_KEY},
                               limit=1) or []
        except Exception as exc:  # noqa: BLE001 -- a read that RAISES is busy
            self.read_errors += 1
            self._swallowed(SWALLOWED_SITE_GIST_STATE_BUSY, exc)
            return True, REASON_UNREADABLE, {"table": "state",
                                             "key": SPEAKING_STATE_KEY,
                                             "error": f"{type(exc).__name__}: {exc}"}
        busy, detail = speaking_verdict(rows[0] if rows else None, now,
                                        swallowed=self._swallowed)
        if busy:
            return True, REASON_SPEAKING, detail
        return False, "", {}

    def describe(self) -> dict[str, Any]:
        return {"enabled": True, "lookback_s": self.lookback_s,
                "state_key": SPEAKING_STATE_KEY,
                "rule": ("no gist call starts while a run's newest `runs` row is "
                         "PENDING or STREAMING, or the gateway's own "
                         "`state.voice.speaking` row says this reply still has "
                         "audio to make; every session, no exemption"),
                "reads": self.reads, "read_errors": self.read_errors}


@dataclass
class GistResult:
    """One completed gist. `ts` is wall clock at the frame, not at the reply."""

    ts: str
    text: str
    ok: bool
    tier: str = "b"
    #: When the HTTP call began, as opposed to `ts` (the frame) and the row's
    #: `at` (when it ended). Task 36 Part B.2; see `GistStage._call_row`.
    started_at: str | None = None
    etag: str | None = None
    encode_ms: float = 0.0
    call_ms: float = 0.0
    jpeg_bytes: int = 0
    frame_wh: tuple[int, int] | None = None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    #: TASK 88 PART A: the engine's own word for why generation stopped --
    #: `stop` when the model finished the sentence, `length` when
    #: `GIST_MAX_TOKENS` cut it. None when the call did not reach a reply
    #: (aborted, failed, or a client that predates the field).
    finish_reason: str | None = None
    error: str | None = None
    #: TASK 132 B2: the two structured answers, parsed off `text` at the call
    #: site so no reader ever sees them in the sentence. `activity` is always
    #: one of `ACTIVITIES`; `interruptible` is None when the model did not give
    #: a number in [0, 1]; `activity_raw` carries the word it used when that
    #: word was outside the enum, which is what tells "the prompt is not landed"
    #: from "the model is inventing activities".
    activity: str = ACTIVITY_UNKNOWN
    interruptible: float | None = None
    activity_raw: str | None = None
    #: TASK 133 PART B: the closed count off the same parse, `None` when the
    #: model did not answer it or answered it with something that is not a
    #: whole number. `None` is NO READING and is never read as 0 or 1.
    people_in_frame: int | None = None
    #: TASK 75 PART B.1. `aborted` is a DESIGNED end, never a failure, and it
    #: is a field rather than an error string so no reader has to parse one.
    aborted: bool = False
    #: The onset that caused it plus the abort's own timing, or None. The row
    #: this lands on is the only record of the abort that exists on this box
    #: -- see `TierBClient.abort` on what the engine does and does not count.
    abort: dict[str, Any] | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "ts": self.ts, "ok": self.ok, "tier": self.tier, "etag": self.etag,
            "started_at": self.started_at,
            "text": self.text, "error": self.error,
            ACTIVITY_KEY: self.activity, "activity_raw": self.activity_raw,
            INTERRUPTIBLE_KEY: self.interruptible,
            "encode_ms": round(self.encode_ms, 3),
            "call_ms": round(self.call_ms, 3),
            "jpeg_bytes": self.jpeg_bytes,
            "frame": (list(self.frame_wh) if self.frame_wh else None),
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "finish_reason": self.finish_reason,
            "aborted": self.aborted,
            "abort": self.abort,
        }


@dataclass
class GistCounters:
    ticks: int = 0
    handoffs: int = 0
    skipped_cadence: int = 0
    skipped_stale: int = 0
    skipped_inflight: int = 0
    skipped_idle: int = 0
    ok: int = 0
    failed: int = 0
    # TASK 36 PART B.3. These are the ones that must reach the minute row:
    # `skipped_cadence` counts every tick inside a 60 s window (about 480 of
    # them) and says nothing, while ONE of these says the gist is yielding
    # constantly. `by_reason` is a dict and therefore deliberately NOT under
    # `describe()["counters"]`, which `tick.stage_counters` takes scalars from;
    # `describe()` flattens it to `skipped_<reason>` keys, pre-seeded at 0 so a
    # reason that has not fired is a zero on the row rather than a missing key.
    skipped_speech: int = 0
    #: TASK 75 PART B.1: calls ended on purpose because Ryan began to speak.
    #: SEPARATE FROM `failed`, which is the fault surface: an abort is the
    #: priority system working and must never read as a broken engine.
    aborted: int = 0
    aborts_missed: int = 0
    onset_reads: int = 0
    onset_busy: int = 0
    yield_checks: int = 0
    yield_errors: int = 0
    rows_written: int = 0
    rows_lost: int = 0
    by_reason: dict[str, int] = field(
        default_factory=lambda: dict.fromkeys(SKIP_REASONS, 0))
    encode_ms: list[float] = field(default_factory=list)
    call_ms: list[float] = field(default_factory=list)


def downscale_jpeg(bgr, *, max_px: int = MAX_PX, quality: int = JPEG_QUALITY) -> bytes:
    """The same downscale `camera.downscale` does, on a BGR array.

    `camera.py` decodes the fetched JPEG with Pillow, fits the longest edge to
    640 and re-encodes at quality 85. Here the decode has already happened --
    that is the saving -- so this is the fit and the re-encode only.
    """
    try:
        import cv2
    except ImportError:
        return _downscale_jpeg_pillow(bgr, max_px=max_px, quality=quality)
    h, w = bgr.shape[:2]
    longest = max(h, w)
    if longest > max_px:
        scale = max_px / float(longest)
        bgr = cv2.resize(bgr, (max(1, round(w * scale)), max(1, round(h * scale))),
                         interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", bgr, [int(cv2.IMWRITE_JPEG_QUALITY), int(quality)])
    if not ok:
        raise RuntimeError("cv2.imencode refused the frame")
    return bytes(buf)


def _downscale_jpeg_pillow(bgr, *, max_px: int, quality: int) -> bytes:
    import io

    from PIL import Image

    image = Image.fromarray(bgr[:, :, ::-1])          # BGR -> RGB
    longest = max(image.width, image.height)
    if longest > max_px:
        scale = max_px / float(longest)
        image = image.resize((max(1, round(image.width * scale)),
                              max(1, round(image.height * scale))), Image.LANCZOS)
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=quality, optimize=True)
    return buffer.getvalue()


def describe_messages(jpeg: bytes) -> list[dict[str, Any]]:
    """`camera.describe_messages`, verbatim in shape."""
    url = "data:image/jpeg;base64," + base64.b64encode(jpeg).decode("ascii")
    return [
        {"role": "system", "content": GIST_SYSTEM},
        {"role": "user", "content": [
            {"type": "text", "text": QUESTION},
            {"type": "image_url", "image_url": {"url": url}},
        ]},
    ]


class GistAborted(Exception):
    """TASK 75 PART B.1: this call's socket was shut down on purpose.

    IT IS NOT A FAILURE AND MUST NEVER BE COUNTED AS ONE -- the same sentence
    `sev.DescribeAborted` carries, and for the same reason. `complete()`
    raises into the same `except Exception` as a real engine failure, and that
    handler sets `error`, increments `counters.failed` and writes `ok: false`
    on the row. Without this type every abort would read as a broken Tier B,
    and the better the feature worked the more broken the engine would look.
    """


class TierBClient:
    """One `POST /v1/chat/completions`, stdlib only.

    The body is `gateway._body`'s, for a non-streaming completion: `model`,
    `messages`, `priority`, `chat_template_kwargs.enable_thinking`,
    `max_tokens`. Nothing else, because nothing else is sent on that path.
    """

    def __init__(self, url: str = "", key: str = "", model: str = "",
                 *, timeout_s: float = DEADLINE_S, tier: str = "b") -> None:
        self.url = url or _env("PERCEPTION_GIST_URL", "BRAIN_TIER_B_URL")
        self.key = key or _env("PERCEPTION_GIST_KEY", "BRAIN_TIER_B_KEY")
        self.model = model or _env("PERCEPTION_GIST_MODEL", "BRAIN_TIER_B_MODEL",
                                   default="tier-b")
        self.timeout_s = timeout_s
        #: BRIEF 702e: the reply's ceiling; the gist's own unless a caller
        #: (the vocabulary's one-word name judgement) sets it.
        self.max_tokens = GIST_MAX_TOKENS
        #: BRIEF 721: the store the console's sampling rows are read through
        #: (`sampling.request_fields`), set by the stage; None is the table.
        self.store: Any = None
        #: BRIEF 476 (2): the same client serves the gist on Tier A
        #: (`tier_a_client`); the tier names itself on its errors.
        self.tier = tier
        # -- TASK 75 PART B.1: THE CANCEL SEAM ---------------------------
        #: `conn` was a method local, exactly as `sev.TierAClient`'s was before
        #: task 54 Part B.3, so nothing outside `complete()` could reach the
        #: socket and a call in flight ran to completion whatever happened in
        #: the room. It is published here, under this lock, and cleared in the
        #: same `finally` that closes it.
        self._abort_lock = threading.Lock()
        self._conn: Any = None
        #: Identity of the call whose socket is published, and of the call an
        #: `abort()` was aimed at. Comparing the two is what makes "I shut this
        #: socket down" different from "the engine died" -- without it every
        #: abort counts `failed` and reads as a Tier B fault.
        self._token: object | None = None
        self._aborted_token: object | None = None
        self.aborts = 0
        self.aborts_missed = 0

    def abort(self) -> bool:
        """Shut the in-flight POST's socket down. Returns whether it hit one.

        `shutdown(SHUT_RDWR)` and NOT `close()`, because this runs on a
        different thread from the one inside `getresponse()`: `close()` would
        drop the file descriptor under the reader and the next `open` could be
        handed the same number, while `shutdown` leaves the descriptor alive
        and makes the read return. It is the primitive
        `bench/50/gx10-1/partC/abortC5.py:174-183` used and
        `sev.TierAClient.abort` already runs in service, so it is proven on
        this box; the `finally` in `complete()` still does the `close()`.

        THE CLOSE IS WHAT THE ENGINE SEES, and it is the whole mechanism: a
        FIN on the connection is uvicorn's `http.disconnect`, which is what
        `with_cancellation` (gx10-2's read of vLLM 0.28.0:
        `chat_completion/api_router.py:51`, `serve/utils/api_utils.py:36-93`)
        races the handler against; `AsyncLLM` then calls `abort(request_id)`.
        Merely stopping reading the response would abort nothing.

        WHAT THE ENGINE RECORDS OF IT IS AN OPEN QUESTION ON THIS BOX, AND
        THIS DOCSTRING IS NOT THE PLACE IT GETS SETTLED. Results 54 A.4 found
        `vllm:request_success_total{finished_reason="abort"}` is NOT
        incremented on an aborted request, "because `AsyncLLM.abort` pops the
        output processor's state before telling the core", and that finding is
        quoted in `sev.TierAClient.abort` against gx10-1's Tier A. Task 75's
        coordination message names the same counter on gx10-2's Tier B as the
        verification instrument with a clean 0.0 baseline. The two cannot both
        be right for the same code path, and the row below is written so the
        question is answerable either way: every abort carries `started_at`,
        the wall instant of the shutdown and the elapsed milliseconds, so a
        `/metrics` read taken on the other box can be bracketed against one
        named call instead of a window.
        """
        with self._abort_lock:
            conn = self._conn
            token = self._token
            if conn is None or token is None:
                self.aborts_missed += 1
                return False
            sock = getattr(conn, "sock", None)
            if sock is None:
                # Dialled but no socket yet. The call is marked aborted anyway:
                # `complete()` checks the token on every failure, so a raise
                # from the dial is attributed correctly, and a call that goes
                # on to succeed simply never looks at it again.
                self._aborted_token = token
                self.aborts += 1
                return False
            self._aborted_token = token
            self.aborts += 1
        try:
            sock.shutdown(socketlib.SHUT_RDWR)
        except OSError:
            # The socket closed itself between the read above and here, which
            # is the call finishing on its own. Not an error, and the token is
            # already set, so `complete()` will still call it an abort if it
            # raises -- which it will not, because it has already returned.
            return False
        return True

    def complete(
        self, messages: list[dict[str, Any]]
    ) -> tuple[str, dict[str, Any], str | None]:
        """The reply text, the engine's `usage`, and its `finish_reason`.

        TASK 88 PART A widened this from a pair to a triple rather than
        stashing the reason on the client, because a per-client attribute would
        be state read by the next call and the worker has exactly one call in
        flight only by convention. The third value is `None` only if the engine
        omits the field.
        """
        import http.client

        host, port, _ = _split_url(self.url)
        body = json.dumps({
            "model": self.model,
            "messages": messages,
            "priority": PRIORITY,
            "chat_template_kwargs": {"enable_thinking": False},
            "max_tokens": self.max_tokens,
            #: BRIEF 721: the sampling table's JUDGING row (the gist is a
            #: sentence and three closed lines), mirrored in `sampling.py`.
            **_sampling.request_fields(_sampling.JUDGING, self.store),
        }).encode("utf-8")
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if self.key:
            headers["Authorization"] = f"Bearer {self.key}"
        conn = http.client.HTTPConnection(host, port, timeout=self.timeout_s)
        token = object()
        with self._abort_lock:
            self._conn, self._token, self._aborted_token = conn, token, None
        try:
            conn.request("POST", "/v1/chat/completions", body=body, headers=headers)
            response = conn.getresponse()
            payload = response.read()
            if response.status != 200:
                raise RuntimeError(f"tier {self.tier} returned HTTP {response.status}: "
                                   f"{payload[:200].decode('utf-8', 'replace')}")
        except Exception:
            # THE BRANCH THE WHOLE ABORT PATH RESTS ON. An aborted call raises
            # an ordinary socket error, indistinguishable BY TYPE from a dead
            # engine; without this every abort would reach the failure surface
            # and `calls_failed` would count the feature working. The token
            # says which call the abort was aimed at, so a late abort cannot be
            # charged to the next call.
            with self._abort_lock:
                aborted = self._aborted_token is token
            if aborted:
                raise GistAborted("the gist call's socket was shut down for voice") from None
            raise
        finally:
            with self._abort_lock:
                if self._token is token:
                    self._conn, self._token = None, None
            conn.close()
        data = json.loads(payload)
        choice = data["choices"][0]
        text = (choice["message"].get("content") or "").strip()
        # TASK 88 PART A: the third value is `finish_reason`, and it is
        # returned rather than inferred from the length of the text. A gist cut
        # off by `GIST_MAX_TOKENS` and a gist the model finished are the same
        # shape on the wire -- prose, no terminator guaranteed -- so the only
        # way a truncated gist is visible rather than silent is to carry the
        # engine's own word for it onto the row. `stop` is a finished sentence;
        # `length` means the ceiling bit and the ceiling is wrong.
        return text, dict(data.get("usage") or {}), choice.get("finish_reason")

    def describe(self) -> dict[str, Any]:
        return {"url": self.url, "model": self.model, "keyed": bool(self.key),
                "tier": self.tier, "priority": PRIORITY, "max_tokens": self.max_tokens,
                "timeout_s": self.timeout_s}


def tier_a_client() -> TierBClient | None:
    """BRIEF 476 (2): the gist's Tier A client, SEV's engine (`sev.TierAClient`
    reads the same names), or None when no Tier A address is set."""
    url = _env("PERCEPTION_GIST_A_URL", "PERCEPTION_SEV_URL", "BRAIN_TIER_A_URL")
    if not url:
        return None
    return TierBClient(
        url=url, key=_env("PERCEPTION_GIST_A_KEY", "PERCEPTION_SEV_KEY", "BRAIN_TIER_A_KEY"),
        model=_env("PERCEPTION_GIST_A_MODEL", "PERCEPTION_SEV_MODEL", "BRAIN_TIER_A_MODEL",
                   default="tier-a"), tier="a")


def tier_for(store: Any, *, onset_busy: bool) -> str:
    """BRIEF 476 (2): THE SWITCH, `brain.mind_loop.look.why_not_tier_a` read
    from perception's side: Tier A when the scene's conversation state is idle
    (absent or unreadable as the brain's reader has it: no row is not a
    conversation), no onset is busy, and the brain's warm guard is not
    tripped. A READ THAT RAISES IS TIER B, the gist as it was before 476."""
    if onset_busy:
        return "b"
    query = getattr(store, "query", None)
    if not callable(query):
        return "a"
    try:
        for key in (SCENE_STATE_KEY, LOOK_GUARD_STATE):
            rows = query("state", where={"key": key}, limit=1) or []
            payload = (rows[0] or {}).get("json") if rows else None
            if not isinstance(payload, dict):
                continue
            if key == SCENE_STATE_KEY:
                conversation = payload.get("conversation")
                if (isinstance(conversation, dict)
                        and str(conversation.get("state") or "") in CONVERSATION_ACTIVE):
                    return "b"
            elif payload.get(LOOK_GUARD_TRIPPED):
                return "b"
    except Exception:  # noqa: BLE001 - unknown is the small model, as before
        log.debug("perception.gist: the tier switch could not read the store",
                  exc_info=True)
        return "b"
    return "a"


class GistStage:
    """One `Stage`, named `gist`. Hands a frame to a worker every 60 s."""

    name = "gist"

    def __init__(self, faces: Any, *, client: TierBClient | None = None,
                 persons: Any = None, clock: Callable[[], float] = time.monotonic,
                 every_s: float = GIST_EVERY_S, max_age_s: float = GIST_MAX_AGE_S,
                 active_only: bool = ACTIVE_ONLY, start: bool = True,
                 store: Any = None, wall: Callable[[], float] = time.time,
                 speech: Any = None, yield_to_speech: bool = True,
                 onset: Any = None, onset_enabled: bool = True,
                 onset_watch_s: float = ONSET_WATCH_S,
                 swallowed: Callable[[str, BaseException], None] | None = None,
                 client_a: Any = None,
                 scenes: Any = None,
                 ) -> None:
        #: TASK 113: injected by the tick, a no-op when a test or a bench builds
        #: the stage directly, so the instrument is opt-in at construction
        #: rather than a global the process carries.
        self._swallowed = swallowed or no_swallow_recorder
        self.faces = faces
        self.persons = persons
        #: BRIEF 781: `scenes_kept.ScenesKept`, or None. Offered each reading
        #: with its one frame, from the worker, after the reply.
        self.scenes = scenes
        self.client = client if client is not None else TierBClient()
        #: BRIEF 476 (2): outside a conversation the frame goes here (`tier_for`).
        #: None: no Tier A, every gist on Tier B as before.
        self.client_a = client_a
        self._clock = clock
        self._wall = wall
        self.every_s = float(every_s)
        self.max_age_s = float(max_age_s)
        self.active_only = active_only
        self.counters = GistCounters()
        self.last: GistResult | None = None          # the last completed call
        self.last_good: GistResult | None = None     # the last SUCCESSFUL one
        self.last_good_at: float | None = None       # monotonic
        #: TASK 132 B2: the two-gist confirm, over every SUCCESSFUL gist in
        #: order. It is the stage's and not the result's, because "two
        #: consecutive gists agree" is a fact about the sequence.
        self.activity = ActivityConfirm()
        self.last_handoff_at: float | None = None
        self.last_skip: dict[str, Any] | None = None  # the last `gist_skipped` row
        # TASK 36 PART B. The store is BOTH legs: `query` for the yield and
        # `append` for the row. A sink with no `query` -- `LogLedger`, the box
        # with no store socket -- gets no probe and never yields, which is the
        # right degradation: a box with no store is a box with no brain on it,
        # and there is nothing there for the gist to take the mouth from. The
        # reason is on `describe()`, never inferred.
        self.store = store
        #: BRIEF 721: both clients read the console's sampling rows through it.
        for each in (self.client, self.client_a):
            if each is not None and getattr(each, "store", None) is None:
                with contextlib.suppress(Exception):
                    each.store = store
        self._yield_off_why = ""
        if not yield_to_speech:
            self.speech, self._yield_off_why = None, "yield_to_speech=False"
        elif speech is not None:
            self.speech = speech
        else:
            query = getattr(store, "query", None)
            if callable(query):
                self.speech = SpeechProbe(query, now=wall)
            else:
                self.speech = None
                self._yield_off_why = ("the ledger sink has no `query` leg "
                                       "(no store socket)")
        #: The cadence is a DEADLINE, not an interval since the last call, so a
        #: skipped slot advances the grid by exactly one period instead of
        #: deferring it: the gist keeps its 60 s rhythm and the count of skipped
        #: slots is directly comparable with the count of calls. None means the
        #: first slot is due now, which is what `last_handoff_at is None` meant.
        self._next_slot_at: float | None = None
        self._lock = threading.Lock()
        self._pending: tuple[Any, str, str | None, str] | None = None
        self._in_flight = False
        #: BRIEF 600: THE ABORTED SLOT IS DUE AGAIN. Set by the worker when a
        #: call it had out was aborted (his onset, or a reply the brain holds
        #: as certain, `OnsetState.reply_coming`), cleared by the handoff that
        #: runs it and by a skipped slot. While it is set the cadence does not
        #: hold the slot back: the tick hands it over at the first fresh frame
        #: with no onset and no reply coming, and the store's yield
        #: (`SpeechProbe`) is asked as for any due slot. Nothing is spent by an
        #: abort: the grid (`_next_slot_at`) is where the handoff left it.
        self._due_again = False
        #: BRIEF 897 (b): when a due-again slot last found the store busy.
        self._again_probe_at: float | None = None
        # -- TASK 75 PART B.1: the onset channel and THE THIRD THREAD -------
        #: The SAME channel SEV reads (`speech_onset.OnsetReader`, task 54
        #: Part B): the gateway writes it at `vad.py:278`, the instant the VAD
        #: opens, which is the onset signal on the brain's side. A second
        #: reader and not a second call into SEV's, because `OnsetReader`
        #: counts its reads under its own lock per instance and two stages
        #: sharing one would make either stage's read rate a function of the
        #: other's -- the pooled-population fault, in an instrument.
        #:
        #: Its direction is the fail-open one and that is right here too: a
        #: missing file means no gateway, and a gist that cannot be aborted is
        #: the behaviour of every day before this one.
        if onset is not None:
            self.onset: Any = onset
        elif onset_enabled:
            self.onset = OnsetReader(os.environ.get(ONSET_PATH_ENV) or None)
        else:
            self.onset = OnsetReader(enabled=False)
        self.onset_watch_s = max(0.005, float(onset_watch_s))
        self._onset_lock = threading.Lock()
        #: The call in flight, or None. Read and cleared under `_flight_lock`,
        #: which is what stops an abort aimed at call N landing on call N+1.
        self._flight: dict[str, Any] | None = None
        self._flight_lock = threading.Lock()
        self._watch_wake = threading.Event()
        self._watcher: threading.Thread | None = None
        self._rows: deque[dict[str, Any]] = deque()
        self._rows_lock = threading.Lock()
        self._event = threading.Event()
        self._stopping = False
        self._thread: threading.Thread | None = None
        if start:
            self._thread = threading.Thread(target=self._run, name="perception-gist",
                                            daemon=True)
            self._thread.start()
            # It watches ONLY while a call is in flight -- idle it blocks on an
            # Event and reads nothing -- so its cost is one ~9 us tmpfs read
            # per `onset_watch_s` for the 3.9 s a call lasts, and nothing at
            # all for the other 56 seconds of the minute.
            if getattr(self.onset, "enabled", True) and self.client is not None:
                self._watcher = threading.Thread(target=self._watch,
                                                 name="perception-gist-onset",
                                                 daemon=True)
                self._watcher.start()

    # ---- the stage ---------------------------------------------------

    def __call__(self, slot: FrameSlot) -> None:
        """The tick side, and it is deliberately almost nothing."""
        self.counters.ticks += 1
        now = self._clock()
        # The worker's finished rows, appended on the thread that owns the
        # socket. At most one row per 60 s slot, so this is a no-op on 479 of
        # every 480 ticks and it is inside the `gist` stage's own ring window
        # on the 480th, which is where a store write belongs: visible.
        self._drain_rows()
        again = self._due_again
        if not again and self._next_slot_at is not None and now < self._next_slot_at:
            self.counters.skipped_cadence += 1
            return
        last = getattr(self.faces, "last", None)
        frame = getattr(self.faces, "_frame", None)
        if frame is None or not getattr(last, "fresh", False):
            self.counters.skipped_stale += 1
            return
        if self.active_only and not self._room_active():
            self.counters.skipped_idle += 1
            return
        if again and self._voice_or_reply():
            #: BRIEF 600: the aborted slot waits out his turn and the reply,
            #: on the onset file (one tmpfs read, no store round trip), and
            #: writes nothing while it waits: it is not a skipped slot.
            return
        # TASK 36 PART B.1: THE YIELD, LAST OF THE FREE CHECKS AND FIRST OF THE
        # COSTLY ONES. It is here and not at the top because it is the only
        # check that costs a store round trip: at this line the slot is due and
        # the frame is one the worker would actually send, so the probe runs
        # once per slot and not eight times a second.
        if self.speech is not None:
            if again and self._next_slot_at is not None and now < self._next_slot_at \
                    and self._again_probe_at is not None \
                    and now - self._again_probe_at < AGAIN_PROBE_S:
                return
            busy, reason, detail = self._speech_busy()
            if busy:
                if again and self._next_slot_at is not None and now < self._next_slot_at:
                    #: BRIEF 897 (b): A SLOT DUE AGAIN IS NOT SPENT BY THE
                    #: STORE'S YIELD before its grid: the robot's own speech
                    #: row can read busy a moment past the reply hold's fall,
                    #: and spending the slot there left the camera reading a
                    #: minute old. It waits, re-probed every `AGAIN_PROBE_S`,
                    #: and writes nothing while it waits; at the grid it is an
                    #: ordinary slot again.
                    self._again_probe_at = now
                    return
                self._skip_slot(now, reason, detail)
                return
        self._again_probe_at = None
        #: BRIEF 476 (2): the tier, by the subconscious's switch.
        tier = self._pick_tier()
        with self._lock:
            # `_in_flight` as well as `_pending`: between the worker taking the
            # job and finishing the call, `_pending` is None but a call IS
            # running, and "the cost of a yield is at most one call" is only
            # true if a slot that lands there is skipped rather than queued.
            if self._pending is not None or self._in_flight:
                self.counters.skipped_inflight += 1
                return
            # A REFERENCE, not a copy. See the module docstring.
            self._pending = (frame, utcnow(), getattr(last, "etag", None), tier,
                             self._scene_hold(slot, last))
        self.last_handoff_at = now
        #: BRIEF 600: a slot run again after its abort keeps the grid its
        #: first handoff set; only a slot past the grid moves it.
        if not again or self._next_slot_at is None or self._next_slot_at <= now:
            self._next_slot_at = now + self.every_s
        self._due_again = False
        self.counters.handoffs += 1
        self._event.set()

    def _pick_tier(self) -> str:
        if self.client_a is None:
            return "b"
        try:
            busy = bool(self._onset_read().busy)
        except Exception:  # noqa: BLE001 - an unread onset is the small model
            return "b"
        return tier_for(self.store, onset_busy=busy)

    # ---- the yield and the skipped slot --------------------------------

    def _speech_busy(self) -> tuple[bool, str, dict[str, Any]]:
        c = self.counters
        c.yield_checks += 1
        try:
            busy, reason, detail = self.speech.busy()
        except Exception as exc:  # noqa: BLE001 -- a probe never kills a tick
            c.yield_errors += 1
            self._swallowed(SWALLOWED_SITE_GIST_SPEECH_BUSY, exc)
            return True, REASON_UNREADABLE, {"error": f"{type(exc).__name__}: {exc}"}
        if reason == REASON_UNREADABLE:
            c.yield_errors += 1
        return busy, reason, detail

    def _skip_slot(self, now: float, reason: str, detail: dict[str, Any]) -> None:
        """This slot is not taken, and the fact of it is a row.

        A skip that leaves no trace is the same fault as the missing ledger row
        that results 33 A.3.5 found: 869 calls readable only from a log file.
        One row per SKIPPED SLOT -- not one per tick, which would be eight a
        second, and not one per conversation, which would make a three-minute
        conversation indistinguishable from a three-second one.

        The slot is skipped, not deferred: the deadline advances by exactly one
        period. So a long conversation writes one row a minute for as long as it
        lasts, the fold ages out at 180 s the way rules 9 says it should, and
        the gist does NOT fire the instant the person stops talking -- which is
        right, because nothing is waiting on a gist and the mouth has just been
        busy. There is deliberately no starvation floor: "run it anyway after N
        skips" would put a 3.9 s Tier B call inside the exact stream this part
        exists to protect.
        """
        c = self.counters
        c.skipped_speech += 1
        c.by_reason[reason] = c.by_reason.get(reason, 0) + 1
        #: BRIEF 600: a slot due again after an abort that the store's yield
        #: still finds busy AT ITS GRID is skipped like any due slot, and is
        #: spent (BRIEF 897 (b): before the grid it waits, `__call__`).
        self._due_again = False
        base = self._next_slot_at if self._next_slot_at is not None else now
        nxt = base + self.every_s
        self._next_slot_at = nxt if nxt > now else now + self.every_s
        row = {
            "event": ROW_SKIPPED,
            "reason": reason,
            "detail": detail,
            "every_s": self.every_s,
            "skipped_slots": c.skipped_speech,
            "since_last_call_s": (None if self.last_handoff_at is None
                                  else round(now - self.last_handoff_at, 3)),
            "last_good_age_s": (None if self.last_good_at is None
                                else round(now - self.last_good_at, 3)),
        }
        row = self._stamp(row)
        self.last_skip = row
        # Appended NOW, not queued: this decision was made on the tick thread,
        # which is the thread that owns the socket. Only the worker's row has
        # to wait for a tick.
        self._append_row(row)

    # ---- the ledger rows -----------------------------------------------

    def _stamp(self, row: dict[str, Any]) -> dict[str, Any]:
        """`at` is stamped on the thread that made the DECISION, never at drain.

        Stamping at drain time would date a worker's row by the tick that
        happened to pick it up, which is exactly the kind of quarter-second lie
        that makes an overlap analysis unreadable.
        """
        return {**row, "at": _iso(self._wall())}

    def _queue_row(self, row: dict[str, Any]) -> None:
        """The WORKER's leg: stamp now, append on the next tick."""
        if self.store is None:
            return
        row = self._stamp(row)
        with self._rows_lock:
            while len(self._rows) >= ROWS_MAX:
                self._rows.popleft()
                self.counters.rows_lost += 1
            self._rows.append(row)

    def _append_row(self, row: dict[str, Any]) -> None:
        if self.store is None:
            return
        try:
            self.store.append(row, writer=GIST_WRITER)
            self.counters.rows_written += 1
        except Exception:  # noqa: BLE001 -- a row never costs a tick
            self.counters.rows_lost += 1
            log.warning("perception.gist: ledger append failed: %s",
                        json.dumps(row, default=str), exc_info=True)

    def _drain_rows(self) -> None:
        if self.store is None:
            return
        while True:
            with self._rows_lock:
                if not self._rows:
                    return
                row = self._rows.popleft()
            self._append_row(row)

    def _call_row(self, result: GistResult) -> dict[str, Any]:
        """One row per completed call, ok or not -- and **not** `text`.

        WHAT IS ON IT is what results 33 A.3.5 had to parse a log file to get:
        the cadence (`ts`, `started_at`, `at`) and the cost (`call_ms`,
        `encode_ms`, `jpeg_bytes`, the two token counts), plus `ok`/`error` so a
        failure is a row and not an absence, and `etag` so the row names the
        frame it describes.

        THREE TIMESTAMPS, BECAUSE TWO WERE AMBIGUOUS. `ts` is the frame's, at
        hand-off; `started_at` is when the HTTP call began; `at` is when it
        ended. Results 33 A.3.6 intersected the gist's call windows with a
        speech run's window "(`ts` is the call's end, `call_ms` its duration)" --
        `ts` is the call's START, and a window placed from it as if it were the
        end sits `call_ms` (3.9 s at p50) too early. With all three on the row
        an overlap query cannot be written the wrong way round.

        WHAT IS NOT ON IT: `text`, and the argument is not about size.

          1. **The ledger is for ever.** `docs/contracts/store.md` rule 2 never
             prunes `ledger`. `perception.log` rotates. Moving the prose from
             one to the other does not copy a record, it converts a rotating
             observation into a permanent one, 1440 times a day.
          2. **It is not an operational field, it is a description of a person.**
             The live rows on this box read: *"A shirtless man with headphones
             sits before a microphone ... holding a coffee mug"*; *"A shirtless
             man with glasses, a green beard, and large headphones sits at a
             desk"*. That is Ryan, in his own house, minuted.
          3. **A `perception` ledger row is recall's corpus.**
             `brain/src/brain/context/recall.py`: `LEDGER_SOURCES = ("perception",
             "integration", "scheduler", "memory")`, and `ledger_fts` indexes the
             row's whole `json`. A gist row carrying prose would be MATCHable and
             would be rendered into the model's context as a retrieved memory --
             a thousand a day of them, competing with the turns that are
             actually memories. Nobody decided that the room's minute-by-minute
             description should be memory; it would simply become it.
          4. **It serves neither thing the row is for.** B.2 is "so the cadence
             and its cost are readable from the store". `text` is neither.

        AND IT IS NOT LOST. The current gist is on `state.room_now` through
        `fold()`, which is the copy anything actually reads; the day's prose is
        in `perception.log` for as long as that log keeps it. What is dropped is
        the *permanent, searchable* copy. `chars` and `completion_tokens` are on
        the row instead, so "did this call produce a description, and how long a
        one" is answerable without the description.

        WHAT WOULD CHANGE THIS: if the mind is ever meant to remember what the
        room looked like, that is a deliberate path with a retention and a
        consent behind it -- not a side effect of an instrumentation row.
        """
        return {
            "event": ROW_CALL,
            "ok": result.ok,
            LOOK_TIER: result.tier,
            "ts": result.ts,
            "started_at": result.started_at,
            "call_ms": round(result.call_ms, 3),
            "encode_ms": round(result.encode_ms, 3),
            "jpeg_bytes": result.jpeg_bytes,
            "frame": (list(result.frame_wh) if result.frame_wh else None),
            "etag": result.etag,
            "prompt_tokens": result.prompt_tokens,
            "completion_tokens": result.completion_tokens,
            # TASK 88 PART A. The one field that says whether the new ceiling
            # bit: `finish_reason='length'` on this row is a query, so "did 60
            # tokens ever cut a sentence" is answered from the store instead of
            # from the prose -- which is the whole point, because the prose is
            # deliberately not here.
            "finish_reason": result.finish_reason,
            # The LENGTH of the description, never the description.
            "chars": len(result.text),
            # TASK 132 B2: the ENUM and the NUMBER, which are operational and
            # bounded, beside the length of the prose that is not here. The
            # enum is seven words long and cannot carry a description of
            # anybody; `activity_raw` is capped at 32 characters and only ever
            # holds a word the model used where the enum was asked for, which
            # is the only way "the model is inventing activities" can be seen
            # from the store. `activity` here is THIS CALL'S reading; the
            # confirmed one is on the fold and in `describe()`, and the two are
            # different questions.
            ACTIVITY_KEY: result.activity,
            "activity_raw": result.activity_raw,
            INTERRUPTIBLE_KEY: result.interruptible,
            # TASK 133 PART B. A COUNT, AND IT IS THE PARSE-RATE INSTRUMENT.
            # NOT a new row and NOT a new counter: one integer on the row this
            # call already writes, because "the name-ask rule refused because
            # the model never answered the count" is otherwise invisible -- the
            # rule's own refusals are recorded by the wake consumer, and this is
            # the only place the PRODUCER's side of them can be counted. On this
            # body the field's parse rate is unmeasured (results 132 A4 measured
            # it on the camera tool's body), so the query that measures it is
            # `people_in_frame is null` over these rows.
            PEOPLE_IN_FRAME_KEY: result.people_in_frame,
            "activity_confirmed": self.activity.value,
            "error": result.error,
            "every_s": self.every_s,
            # TASK 75 PART B.1. `reason` is on the row so a reader grepping
            # `aborted_for_voice` finds it here as well as in the quiet gate's
            # exclusion list, and `abort` carries the instant and the elapsed
            # milliseconds a `/metrics` read on the other box is bracketed
            # against. `ok` is false on an aborted call and `error` is None:
            # the call produced nothing AND nothing was wrong.
            "aborted": result.aborted,
            "reason": REASON_ABORTED_VOICE if result.aborted else None,
            "abort": result.abort,
            # BRIEF 476 (3): the look's own two keys, shared with the
            # subconscious's look row: why the call was ended (his onset, or
            # None) and how many whole ms it ran.
            LOOK_CANCELLED: CANCELLED_ONSET if result.aborted else None,
            LOOK_MS: int(round(result.call_ms)),
        }

    def _abort_block(self, result: GistResult) -> dict[str, Any]:
        """What the `/metrics` read on the other box is bracketed against.

        THE REASON IT IS THIS AND NOT A COUNT. gx10-2 cannot be read from
        here, and results 54 A.4 and task 75's coordination message disagree
        about whether the engine increments
        `vllm:request_success_total{finished_reason="abort"}` at all. So the
        row carries the abort as a NAMED EVENT with both ends of its window --
        the wall instant the request went out and the wall instant its socket
        was shut down -- and a `/metrics` read taken either side of those two
        stamps settles the question against one call instead of a window full
        of them.
        """
        flight = None
        with self._flight_lock:
            if self._flight is not None:
                flight = dict(self._flight)
        abort_at = None if flight is None else flight.get("abort_at")
        return {
            "reason": REASON_ABORTED_VOICE,
            "started_at": result.started_at,
            "abort_at": None if abort_at is None else _iso(abort_at),
            "elapsed_ms": round(result.call_ms, 3),
            "jpeg_bytes": result.jpeg_bytes,
            "client_aborts": getattr(self.client, "aborts", None),
            "onset": None if flight is None else flight.get("onset"),
            # RESULTS 54 PART D, MEASURED: `finished_reason="abort"` stayed
            # at 0.0 for an abort the engine demonstrably performed (it
            # dropped the request 114 ms after the shutdown), because the
            # whole FINISHED-request surface skips an aborted request. The
            # instrument that does move is the gap between an ITERATION-level
            # observation and a finished-request one, and it is a lower bound
            # blind to an abort that lands before a first token.
            "metrics_note": ("the engine's own record is not readable from "
                             "gx10-1. Do NOT use finished_reason=abort: "
                             "results 54 Part D measured it at 0.0 across a "
                             "confirmed abort. Read "
                             "time_to_first_token_seconds_count minus "
                             "request_queue_time_seconds_count, engine idle at "
                             "both scrapes, bracketed on started_at/abort_at"),
        }

    def _room_active(self) -> bool:
        if self.persons is None:
            return True
        try:
            return int(self.persons.snapshot(self._clock()).get("n_present") or 0) > 0
        except Exception as exc:  # noqa: BLE001
            # TASK 113: `return True` means "treat the room as active", which
            # keeps the gist running -- the safe direction, and silent. A row
            # here is how anyone learns the snapshot has been raising.
            self._swallowed(SWALLOWED_SITE_GIST_ROOM_ACTIVE, exc)
            return True

    # ---- TASK 75 PART B.1: the onset read, the watch and the abort -----

    def _onset_read(self) -> OnsetState:
        """One read of the gateway's voice-busy state. Never raises.

        `OnsetReader.read` resolves every unknown to NOT BUSY and says which
        unknown on the state; the reasons are in `speech_onset`'s header. The
        counters are taken under a lock because two threads reach this -- the
        watcher and `abort_for_voice` when something else calls it -- and
        `c.onset_reads += 1` is a read-modify-write that loses increments when
        they interleave. An instrument that silently under-counts is worse
        than no instrument (`sev._onset_read`, same sentence, same reason).
        """
        c = self.counters
        state = self.onset.read()
        with self._onset_lock:
            c.onset_reads += 1
            if state.busy:
                c.onset_busy += 1
        return state

    def _watch(self) -> None:
        """THE WATCHER. A third thread, and it reads nothing while idle.

        WHY A WATCHER AND NOT THE TICK. The tick runs at 14 Hz (71 ms) before
        any of its own jitter and already counts `overruns`; the watcher polls
        at `onset_watch_s` (50 ms) only for the 3.9 s p50 a call lasts, so an
        onset is acted on within one period plus one ~9 us tmpfs read and
        never later. It is `sev._watch`'s loop, deliberately the same shape.

        WHY NOT THE FILE'S MTIME: the mtime says the state CHANGED, and the
        rewrite that CLEARS the state changes it too. The object's own `busy`
        is the fact, and reading it costs the same syscall as stat-ing it.
        """
        while not self._stopping:
            self._watch_wake.wait(timeout=1.0)
            self._watch_wake.clear()
            while not self._stopping:
                with self._flight_lock:
                    flight = self._flight
                if flight is None:
                    break
                state = self._onset_read()
                #: BRIEF 600: his onset, or a reply the brain holds as certain
                #: (598's reply hold, published beside the onset): either ends
                #: the call, which is then due again.
                #: BRIEF 897 (b): an onset ruled overheard is nobody's turn,
                #: so it neither aborts a call nor holds the rerun.
                if state.his_voice or state.reply_coming:
                    self.abort_for_voice(state, flight=flight)
                    break
                time.sleep(self.onset_watch_s)

    def _voice_or_reply(self) -> bool:
        """BRIEF 600: is he speaking or is a reply coming? One onset read.
        An unreadable channel is neither (`OnsetReader`'s fail-open rule)."""
        if not getattr(self.onset, "enabled", True):
            return False
        try:
            state = self._onset_read()
        except Exception:  # noqa: BLE001 - an unread onset holds nothing
            return False
        #: BRIEF 897 (b): a voice ruled overheard holds nothing.
        his = bool(getattr(state, "his_voice", state.busy))
        return bool(his or getattr(state, "reply_coming", ()))

    def abort_for_voice(self, state: OnsetState | None = None, *,
                        flight: dict[str, Any] | None = None) -> bool:
        """He has begun to speak: end the call in flight. Returns whether it hit.

        Ryan's ruling of 2026-09-19 is what authorises it: "a voice turn may
        cancel a describe or a decode to avoid a delay of a second or more;
        event loss is acceptable; the bound is a turn delayed under 1 s". Part
        A measured the delay this one causes at +814 ms on his first clause.

        THE ABORT IS TAKEN UNDER `_flight_lock` AND THE FLIGHT IS CHECKED FOR
        IDENTITY FIRST. Without that there is a window -- the worker finishing
        this call, clearing the flight and starting the next one between the
        read and the `abort()` -- in which the shutdown would land on an
        innocent call. It is microseconds wide against a worker that must
        encode a JPEG to reach it, so it would never be SEEN; it would simply
        be wrong. The client's token is the second belt: an abort aimed at a
        call that has already returned finds no socket and counts
        `aborts_missed`.

        BRIEF 600 (decision 216): THE SLOT IS DUE AGAIN. It used not to be
        retried; now the worker marks it `_due_again` and the tick runs it at
        the first fresh frame with no onset and no reply coming (the reply's
        last audio, by the brain's reply hold), so nothing an abort ends is
        spent. The grid is untouched here and by that rerun:
        `tests/rules/test_perception_gist_yield.py` asserts the deadline is
        untouched across an abort. A reply the brain holds as certain aborts
        exactly as his onset does (`_watch`).
        """
        with self._flight_lock:
            current = self._flight
            if current is None or (flight is not None and current is not flight):
                self.counters.aborts_missed += 1
                return False
            current["aborted"] = True
            current["abort_at"] = self._wall()
            current["onset"] = None if state is None else state.as_row()
            hit = current.get("client", self.client).abort()
        if not hit:
            # The call had no socket to shut down -- it had not dialled, or it
            # had already returned. The flight is still marked, because
            # `complete()` checks the client's token on every failure and a
            # call that goes on to succeed simply never looks at it again.
            self.counters.aborts_missed += 1
        return hit

    # ---- the worker --------------------------------------------------

    def _run(self) -> None:
        while not self._stopping:
            self._event.wait(timeout=0.5)
            self._event.clear()
            with self._lock:
                job, self._pending = self._pending, None
                self._in_flight = job is not None
            if job is None:
                continue
            try:
                self._do(job)
            finally:
                with self._lock:
                    self._in_flight = False

    def _do(self, job: tuple[Any, ...]) -> None:
        frame, ts, etag = job[:3]
        tier = job[3] if len(job) > 3 else "b"
        client = self.client_a if tier == "a" and self.client_a is not None else self.client
        h, w = (frame.shape[0], frame.shape[1]) if hasattr(frame, "shape") else (0, 0)
        result = GistResult(ts=ts, text="", ok=False, etag=etag, frame_wh=(w, h),
                            tier="a" if client is self.client_a else "b")
        try:
            t0 = time.perf_counter()
            jpeg = downscale_jpeg(frame)
            result.encode_ms = (time.perf_counter() - t0) * 1000.0
            result.jpeg_bytes = len(jpeg)
            result.started_at = _iso(self._wall())
            t1 = time.perf_counter()
            # TASK 75 PART B.1: the call is published for the watcher HERE,
            # after the encode and before the POST, so the window the watcher
            # can abort in is exactly the window the request is on the wire.
            with self._flight_lock:
                self._flight = {"started_at": result.started_at,
                                "t1": t1, "aborted": False, "client": client}
            self._watch_wake.set()
            raw, usage, finish_reason = client.complete(describe_messages(jpeg))
            result.call_ms = (time.perf_counter() - t1) * 1000.0
            # TASK 132 B2, AND IT HAPPENS HERE FOR ONE REASON: `result.text` is
            # what the fold publishes and what the brain puts in front of the
            # model, so the two structured lines come off the sentence before
            # anything else in this process can read it. Parsing in the fold
            # would leave the lines on `self.last`, the log row and `describe()`.
            answer = parse_answer(raw)
            text = answer.text
            result.text = text
            result.activity = answer.activity
            result.interruptible = answer.interruptible
            result.activity_raw = answer.activity_raw
            result.people_in_frame = answer.people_in_frame
            result.prompt_tokens = usage.get("prompt_tokens")
            result.completion_tokens = usage.get("completion_tokens")
            result.finish_reason = finish_reason
            # `ok` IS ABOUT THE SENTENCE, as it has always been: an answer that
            # is only the two lines describes no room, so the fold must withhold
            # it. The reading is not lost -- it rides the `gist_call` row, which
            # is where "the model answered the enum but not the question" has to
            # be visible or nobody will ever know it happened.
            result.ok = bool(text)
            if not text and raw:
                result.error = "tier b answered the structured lines and no sentence"
            elif not text:
                result.error = "tier b returned an empty description"
            elif finish_reason == FINISH_LENGTH:
                # NOT A FAILURE, AND NOT SILENT. The description is real and is
                # folded as usual; what is wrong is `GIST_MAX_TOKENS`, and a
                # ceiling that cuts sentences has to be visible in the log as
                # well as on the row -- the row is read at a gate, the log is
                # read when somebody is looking at a bad Scene line.
                log.warning("perception.gist: the reply hit the %d-token "
                            "ceiling (finish_reason=%s, %d chars); "
                            "GIST_MAX_TOKENS is too low",
                            GIST_MAX_TOKENS, finish_reason, len(text))
        except GistAborted:
            # TASK 75 PART B.1. A DESIGNED END, NOT A FAILURE: `error` stays
            # None and `counters.failed` is untouched, so the fault surface
            # reads the engine and not the feature. `_do`'s `ok` is already
            # False -- the call produced no description, which is true.
            result.aborted = True
            result.call_ms = (time.perf_counter() - t1) * 1000.0
            result.abort = self._abort_block(result)
            #: BRIEF 600: an aborted call is not spent; its slot is due again.
            self._due_again = True
            log.info("perception.gist: %s -- %s", REASON_ABORTED_VOICE,
                     json.dumps(result.abort, default=str))
        except Exception as exc:  # noqa: BLE001 -- a blind gist is a fact, never a crash
            result.error = f"{type(exc).__name__}: {exc}"
            log.warning("perception.gist: %s", result.error)
        finally:
            # Cleared under the lock the abort takes, so a watcher that has
            # read the flight cannot have it swapped underneath: see
            # `abort_for_voice`.
            with self._flight_lock:
                self._flight = None
        self.counters.encode_ms.append(result.encode_ms)
        if result.call_ms:
            self.counters.call_ms.append(result.call_ms)
        self.last = result
        if result.ok:
            self.last_good = result
            self.last_good_at = self._clock()
            # Only a SUCCESSFUL gist votes: a failed or aborted call is not a
            # reading of the room, and letting one vote `unknown` would make an
            # engine outage look like a change of activity.
            self.activity.offer(result.activity)
        # BRIEF 781: the frame and the reading, to the scene collector. Its
        # offer never raises and `_keep_scene` guards it again.
        self._keep_scene(job, frame, result)
        # THE WHOLE ROW, NOT A PREFIX. The first Part D cell logged this
        # `[:600]` and two of its three gists were cut mid-string, so
        # `encode_ms` and `call_ms` -- the two numbers the cell exists to
        # report -- were not in the record and the run had to be re-taken.
        # A truncated instrument reads as a missing measurement.
        log.info("perception.gist: %s", json.dumps(result.as_dict()))
        # TASK 36 PART B.2: and the same call, without the prose, on a row the
        # store keeps. Queued, not appended -- see `ROWS_MAX`.
        self._queue_row(self._call_row(result))
        # BRIEF 476: THE COUNTER IS THE LAST WRITE. `ok`/`aborted`/`failed`
        # say "this call is finished", and a reader that settles on them (a
        # test, `describe()`) then drains on the next tick; bumped before the
        # row was queued, that drain could run with no row yet (a FULL gate's
        # +30 d clock run, `rows(ROW_CALL)[0]` -> IndexError). The row is
        # built after the vote above (it carries `activity_confirmed`).
        if result.ok:
            self.counters.ok += 1
        elif result.aborted:
            self.counters.aborted += 1
        else:
            self.counters.failed += 1

    # ---- BRIEF 781: the scene collector's two seams ------------------

    def _scene_hold(self, slot: Any, last: Any) -> dict[str, Any] | None:
        """At the handoff, on the tick: the Pi's bytes of the frame handed
        over (a reference, when the slot still holds that frame) and the head
        at that instant -- only when the collector would keep a gist now."""
        scenes = self.scenes
        if scenes is None:
            return None
        try:
            wall = float(self._wall())
            if not scenes.gist_due(wall):
                return None
            got = getattr(slot, "frame", None)
            payload = None
            if got is not None and getattr(got, "etag", None) == getattr(last, "etag", None):
                payload = getattr(got, "payload", None)
            return {"payload": payload, "heads": scenes.heads([wall])}
        except Exception:  # noqa: BLE001 -- the collector never costs a tick
            return None

    def _keep_scene(self, job: tuple[Any, ...], frame: Any, result: GistResult) -> None:
        scenes = self.scenes
        if scenes is None or result.aborted:
            return
        if not result.ok and result.people_in_frame is None:
            return
        try:
            hold = job[4] if len(job) > 4 and isinstance(job[4], dict) else {}
            image = hold.get("payload") or frame
            scenes.offer_gist(image, wall=float(self._wall()), frame_ts=result.ts,
                              heads=hold.get("heads"), reading={
                                  "count": result.people_in_frame,
                                  "activity": result.activity,
                                  "activity_raw": result.activity_raw,
                                  INTERRUPTIBLE_KEY: result.interruptible,
                                  "text": result.text, "tier": result.tier,
                                  "source": "pi_jpeg" if hold.get("payload") else "decoded"})
        except Exception:  # noqa: BLE001 -- never into the fold
            log.warning("perception.gist: the scene collector failed", exc_info=True)

    # ---- what the publisher folds ------------------------------------

    def fold(self) -> dict[str, Any] | None:
        """rules 9: the gist, or nothing when `last_good` is older than 180 s.

        Returned rather than written, because rules 9's first row is that the
        render is a pure function and the disk I/O belongs to the publisher.
        `RoomStage` calls this and puts the result on `state.room_now`.
        """
        if self.last_good is None or self.last_good_at is None:
            return None
        age = self._clock() - self.last_good_at
        if age > self.max_age_s:
            return None
        return {"text": self.last_good.text, "ts": self.last_good.ts,
                "age_s": round(age, 3), "tier": self.last_good.tier,
                "etag": self.last_good.etag,
                # TASK 132 B2, siblings of `text` and never inside it. The
                # activity is the CONFIRMED one (two consecutive gists), so it
                # can differ from `last_good`'s own reading; the number is
                # `last_good`'s, because an interruptibility that needed
                # confirming would be stale by the time it published.
                ACTIVITY_KEY: self.activity.value,
                INTERRUPTIBLE_KEY: self.last_good.interruptible,
                # TASK 133 PART B: `last_good`'s OWN count, with NO confirm over
                # two gists and deliberately so. `activity` is confirmed because
                # a wrong activity steers the robot for the 60 s until the next
                # gist; this number is read once, at the instant a name-ask is
                # decided, against the room model of that same instant -- a
                # confirm would make it a reading about two different frames,
                # and the consumer's own rule (a count that does not EXCEED the
                # identified people means no ask) is already the conservative
                # direction. It is published beside `ts`, which is the wall
                # clock AT THE FRAME, so the consumer can age it.
                PEOPLE_IN_FRAME_KEY: self.last_good.people_in_frame}

    # ---- the record --------------------------------------------------

    def describe(self) -> dict[str, Any]:
        c = self.counters
        return {
            "every_s": self.every_s,
            "max_age_s": self.max_age_s,
            "active_only": self.active_only,
            "cadence_rules_row": ('docs/rules/perception.md section 9, "Gist fold": '
                                  '"The gist engine runs every 60s when the room is '
                                  'active"; withheld past SCENE_GIST_MAX_AGE_S 180 s'),
            "call": ("the gist's own one-sentence describe call (GIST_SYSTEM, "
                     f"640 px, q85, max_tokens {GIST_MAX_TOKENS} -- task 88 "
                     "Part A, raised by task 132's measurement; it was the "
                     "camera tool's DESCRIBE_SYSTEM at 220 until 2026-09-24), fed "
                     "the tick's decoded frame; priority 1 (ambient), not the "
                     "tool's 0"),
            "client": self.client.describe(),
            #: BRIEF 476 (2): the Tier A client outside a conversation, or None.
            "client_a": self.client_a.describe() if self.client_a is not None else None,
            # TASK 132 B2: the confirm's own state, so "why is the Scene line
            # still saying desk" is answered from `describe()` rather than from
            # two gist rows and an inference.
            "activity": self.activity.describe(),
            # TASK 75 PART B.1: the abort's own surface. "The reason is on
            # `describe()`, never inferred" -- the same rule the yield's
            # `_yield_off_why` keeps two lines below.
            "abort_on_voice": {
                "enabled": bool(getattr(self.onset, "enabled", False)),
                "watch_s": self.onset_watch_s,
                "watching": self._watcher is not None,
                "reason": REASON_ABORTED_VOICE,
                "rule": ("a call in flight is ended when the gateway's onset "
                         "channel says he has begun to speak; the slot is NOT "
                         "retried and the 60 s grid is untouched"),
                "onset": self.onset.describe() if hasattr(self.onset, "describe") else None,
                "aborted": c.aborted,
                "aborts_missed": c.aborts_missed,
                "onset_reads": c.onset_reads,
                "onset_busy": c.onset_busy,
            },
            "yield": self.yield_describe(),
            "ledger": {"writer": GIST_WRITER, "events": [ROW_CALL, ROW_SKIPPED],
                       "text_on_the_row": False,
                       "why": "see GistStage._call_row"},
            # SCALARS ONLY. `tick.stage_counters` (task 36 Part I) walks every
            # `describe()` for a dict called `counters`, takes the numbers under
            # it and puts them on the `tick_summary` row keyed `gist`; anything
            # that is not a number is dropped and logged. `by_reason` is
            # therefore flattened here rather than nested, pre-seeded at zero so
            # "the gist has not yielded once" and "the key is missing" cannot be
            # confused -- which is task 34's `pcm_sec`/`pcm_seconds` fault.
            "counters": {"ticks": c.ticks, "handoffs": c.handoffs, "ok": c.ok,
                         "failed": c.failed,
                         "skipped_cadence": c.skipped_cadence,
                         "skipped_stale": c.skipped_stale,
                         "skipped_inflight": c.skipped_inflight,
                         "skipped_idle": c.skipped_idle,
                         "skipped_speech": c.skipped_speech,
                         **{f"skipped_{reason}": c.by_reason.get(reason, 0)
                            for reason in SKIP_REASONS},
                         "yield_checks": c.yield_checks,
                         "yield_errors": c.yield_errors,
                         "rows_written": c.rows_written,
                         "rows_lost": c.rows_lost},
            # THE TWO THINGS THE CONSOLE'S CAMERA-HEALTH LINE NEEDS (task 36
            # Part B.2, deferred to the session holding
            # `brain/src/brain/console/perception_views.py`): the last call and
            # the last skip. Both are also `ledger` rows, which is where that
            # view should read them from -- `describe()` is this process's own
            # and the console is another process.
            #
            # `last` IS `_call_row`, not `GistResult.as_dict()`, and for the
            # same reason the ledger row is: `describe()` goes onto the
            # `tick_started` ledger row through `build_stages`' `stages_info`,
            # and today that is safe only because `last` is None at build time.
            # One future caller putting a live `describe()` on a row is all it
            # would take, so the prose is not in here either. It is on
            # `state.room_now` through `fold()`, which is where a reader wants
            # the CURRENT description, and in `perception.log` for the day.
            "last": self._call_row(self.last) if self.last is not None else None,
            "last_skip": self.last_skip,
        }

    def yield_describe(self) -> dict[str, Any]:
        """Whether the yield is on, and when it is off, WHY -- never inferred."""
        if self.speech is None:
            return {"enabled": False, "why": self._yield_off_why or "no probe"}
        describe = getattr(self.speech, "describe", None)
        if callable(describe):
            return describe()
        return {"enabled": True, "why": "a probe with no describe()"}

    def close(self) -> None:
        self._stopping = True
        self._event.set()
        # TASK 75 PART B.1: the watcher blocks on its own Event with a 1.0 s
        # timeout, so it would leave on its own; waking it makes `close()`
        # bounded by the join below and not by that timeout.
        self._watch_wake.set()
        watcher = self._watcher
        if watcher is not None and watcher.is_alive():
            watcher.join(timeout=2.0)
        thread = self._thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=2.0)
        # The last call's row, which the worker finished after the last tick.
        # Without this the row for the most interesting call there is -- the one
        # in flight when the unit was told to stop -- is the one that is missing,
        # which is the reason `MintCrops.close` drains its queue too.
        #
        # BEST EFFORT, and the ordering is why: `main()` calls `close_stages()`
        # in its own `finally`, which is AFTER `PerceptionTick.run` has written
        # `tick_stopped` and closed the ledger sink. `StoreSocketLedger`
        # reconnects on a write to a closed socket, so the row lands while the
        # brain is still up and is counted in `rows_lost` when it is not. At 8 Hz
        # the only row that can reach here at all is one the worker finished in
        # the last 125 ms; everything before it went out on a tick.
        self._drain_rows()


__all__ = [
    "ACTIVE_ONLY", "DEADLINE_S", "FINISH_LENGTH", "FINISH_STOP",
    "GIST_EVERY_S", "GIST_MAX_TOKENS",
    "GIST_MAX_AGE_S", "GIST_SYSTEM", "GIST_WRITER", "JPEG_QUALITY", "MAX_PX",
    "PRIORITY", "QUESTION", "REASON_QUEUED", "REASON_STREAMING",
    "GistAborted", "ONSET_ENV", "ONSET_PATH_ENV", "ONSET_WATCH_S",
    "REASON_ABORTED_VOICE",
    "REASON_SPEAKING", "REASON_UNREADABLE", "REASON_UNSPOKEN", "ROWS_MAX",
    "ROW_CALL",
    "ROW_SKIPPED", "RUN_LIVE", "RUN_LOOKBACK_S", "RUN_TERMINAL",
    "SKIP_REASONS", "TURN_ROWS_LIMIT", "UNSPOKEN_GRACE_S",
    "SPEAKING_EXPIRED", "SPEAKING_NO_ROW", "SPEAKING_QUIET",
    "SPEAKING_SCHEMA_UNKNOWN", "SPEAKING_SPEAKING", "SPEAKING_WRITER_GONE",
    "GistCounters", "GistResult", "GistStage", "SpeechProbe", "TierBClient",
    "speaking_verdict",
    "describe_messages", "downscale_jpeg",
]
