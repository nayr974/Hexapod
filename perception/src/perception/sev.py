"""The SEV detector: an ego-compensated motion trigger, a clip, and one record.

Task 42 Part B. The rules are `docs/rules/sev-detector.md` (sixteen sections,
extracted from RRRobot at `487a4db`); the reads that fix the design are
`docs/results/42-sev-port.md` Part A, measured on this box on 2026-09-18.
**Every number below is either CARRIED from the rules file with its section, or
RE-DERIVED from a Part A measurement that is cited.** Nothing is guessed, and
the three values that could not be measured before the first night say so.

WHAT PART A CHANGED, AND IT CHANGED THE SHAPE OF THE BUFFER.

  1. **Cost is duration, not frame count.** The served Qwen3.8-Flash-Next
     samples video at `fps=2`, `min_frames=4` (transformers class defaults --
     the checkpoint's `video_preprocessor_config.json` carries no fps keys),
     and `prompt_tokens = 444 x sampled_frames + 63`. The same 4 s scene at 8,
     16 and 32 input frames all billed 3615 tokens. So the clip is BUILT at
     2 fps and never above it: a frame above the sampling rate is discarded by
     the processor and costs upload and nothing else. `SAMPLE_HZ` is that.
  2. **A 1-frame mp4 is an HTTP 400**, not a soft drop
     (`video_processing_qwen3_vl.py:84-85`, "t:1 must be larger than
     temporal_factor:2"). Section 2's `len(jpegs) < 2` guard is therefore not a
     policy, it is the thing standing between this stage and a 400 in
     production. `MIN_CLIP_FRAMES`.
  3. **The container wins on cost, not on capability.** Section 15.5's stated
     reason -- that a frame list does not take the temporal path -- was
     REFUTED on this engine: 16, 8 and even 2 JPEGs as separate `image_url`
     parts answered a falsifiable direction-and-growth question correctly. The
     mp4 is still the transport because it is 3.9x cheaper and 2.9x faster for
     the identical content (3615 tokens / 3.54 s against 14173 / 10.37 s).
     The rule is carried; its reason is not.
  4. **Nothing in perception kept a frame.** `ingest_head` holds exactly one
     `Frame` and dropped `result.payload` after decode. It now keeps the JPEG
     bytes (`ingest_head.Frame.payload`), which is this stage's whole input.

THE BUFFER'S SIZE IS THE DESIGN, AND IT IS ARITHMETIC, NOT TASTE. At the pull
rate (14.7 Hz, ~235 KB per JPEG -- results 38 window 4, quoted in
`perception/src/perception/ingest_head.py`'s pull-rate docstring, the
15.0 entry) an 8 s window costs:

    decoded RGB 1920x1080, 5.93 MiB x 14.7 Hz x 8 s   697 MiB   REFUSED
    raw JPEG at the pull rate, 235 KB x 14.7 Hz x 8 s  27.6 MB   refused
    raw JPEG at the model's 2 fps ceiling              3.8 MB    kept
    160x90 gray at the pull rate, 14.4 KB x 14.7 Hz    1.7 MB    kept
                                                       ------
                                                       ~5.5 MB

The two rates are different because the two consumers are: the model cannot
see faster than 2 fps, and the motion signal wants every frame it can get.
`ClipBuffer.bytes_held()` reports the real number rather than this table.

WHAT THIS STAGE COSTS THE TICK. Almost nothing, on purpose, and for the same
reason `GistStage` costs nothing: the tick pushes one 160x90 gray (a resize and
a colour convert on a host array the face detector already built) and, twice a
second, a reference to the JPEG bytes `ingest_head` already has. The decode,
the mux, the HTTP call and the scoring are the worker thread's.

IT NEVER ACTS AND NEVER RAISES (section 1, "Always runs and writes log-only").
Every downstream gate in sections 10-13 assumes the producer is log-only, and
every consumer this slice has is a row.

THE ONE TRAP PART A LEFT A SIGN ON. `body_pose.HeadPoseMotion.shift()` returns
the pose delta SINCE THE LAST CALL and consumes its state; `TrackManager` owns
the only instance and a second caller would silently steal the face tracker's
compensation. This stage reads the ring directly through
`PoseReader.frame_pose` (the measured head, brief 639d), which consumes
nothing, and computes its own delta with the module-level `pose_shift_px`.
**Nothing in this file calls `shift()`.**
"""

from __future__ import annotations

import base64
import contextlib
import json
import logging
import math
import os
import re
import secrets
import socket as socketlib
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Any

from . import sampling as _sampling
from .gist import SpeechProbe, _env
from .ingest_head import FrameSlot, _iso, _split_url
from .row_keys import (
    SEV_ABORTED,
    SEV_CALL,
    SEV_DROPPED,
    SEV_EVENT,
    SEV_HELD,
    SEV_LOWFIRE_FAILOPEN,
    SEV_MOTIONFIRE_FAILOPEN,
    SEV_PAUSED,
    SEV_RECOVERED,
    SEV_RESUMED,
    SEV_SILENT,
    SEV_SKIPPED_LOWMOTION_ABSENT,
    SEV_SKIPPED_MOTION_ABSENT,
    SWALLOWED_SITE_SEV_PAUSE_VERDICT,
    SWALLOWED_SITE_SEV_SPEECH_BUSY,
)
from .speech_onset import (
    NOT_BUSY_SCHEMA,
    NOT_BUSY_UNPARSEABLE,
    OnsetReader,
    OnsetState,
)
from .swallow import no_swallow_recorder

log = logging.getLogger(__name__)


# =====================================================================
# the constants, each with its section and its port note
# =====================================================================

#: RE-DERIVED, results 42 A.1. The model samples video at 2 fps whatever it is
#: sent, so this is a CEILING and not a preference: the clip is built at it and
#: frames above it are never encoded. Section 2's live 4 fps was measured
#: against a different model and billed the same tokens as 2 fps does here.
SAMPLE_HZ = 2.0

#: Section 2, the buffered design (built, never deployed): `sev_preroll_s` 2.0,
#: `sev_postroll_s` 2.5. CARRIED, and section 15.3's finding is the reason --
#: a motion trigger fires AFTER the onset it names, so a post-trigger-only clip
#: structurally misses the thing that fired it.
PREROLL_S = 2.0
POSTROLL_S = 2.5

#: Section 2's clamp, CARRIED: the eviction span is never shorter than the clip
#: it has to be able to cut, "so a live-edited `buffer_s` that's too small
#: can't silently truncate the event ONSET pre-roll exists to capture". 8 s is
#: the span Part A's memory table priced; the clamp is what makes the knob
#: safe rather than the number.
BUFFER_S = 8.0

#: Section 8, CARRIED. `sev_motion_thresh` 8.0 (unrecorded in the source, and
#: section 16 says so), `sev_lowmotion_interval_s` 25.0. The periodic trigger
#: is what lets the detector see a person sitting still and what makes the
#: sustained state a continuous stream rather than a motion-gated one.
MOTION_THRESH = 8.0
LOWMOTION_INTERVAL_S = 25.0

#: TASK 47, AND IT IS A DELIBERATE DIVERGENCE FROM THE OLD APP RATHER THAN
#: DRIFT. **WHAT SHIPPED IN RRRobot: the low-motion trigger fired every
#: `sev_lowmotion_interval_s` 25 s REGARDLESS OF PRESENCE** -- `low_fire =
#: (t0 - last_low) >= low_iv` with no other term
#: (`~/Repos/RRRobot workspace-engines/scripts/sev_detector.py:552`, and the
#: buffered path the same way at `sev_capture.py:114`; the knob's default is
#: `sev_common.py:42`). `docs/rules/sev-detector.md:195` carries the pair as a
#: rule: "the periodic trigger is what lets the detector see a person sitting
#: still". That reason is kept for an OCCUPIED room and dropped for an empty
#: one, because results 42 Part D measured what "regardless" costs here:
#:
#:   the 11Z and 12Z hours of 2026-09-19 were EXACTLY 144 lowmotion fires
#:   each -- one per 25.0 s -- all described, all filtered, ZERO events; the
#:   last event was 09:55:54Z and `fires_motion` had not moved since 10:59Z.
#:   144 VLM calls an hour, ~544,000 prompt tokens an hour, 17.4 % of the
#:   engine, for nothing, in an empty room.
#:
#: RRRobot never paid that bill because its detector ran on a Mac against a
#: metered nothing; ours shares one GB10 with the robot's own speech.
#: ON by default: the gate is the behaviour we want, and the switch exists so
#: it can be turned OFF for a measurement, not so it has to be turned on.
LOWFIRE_NEEDS_PRESENCE = True

#: THE SETTING, and it is named HERE rather than in `tick.py` beside
#: `PERCEPTION_SEV` because results 42 Part D's finding about the trigger
#: constants was that they were "constructor kwargs, but `tick.py`'s `PerceptionTick.__init__`
#: passes no trigger arguments and no env key exists -- changing either is a
#: code edit and a restart, not a config line". The knob and its default live
#: with the code that obeys them; `tick.py` reads this name and passes the
#: answer in. **Default ON** -- `_env_on(LOWFIRE_PRESENCE_ENV,
#: LOWFIRE_NEEDS_PRESENCE)`, so an absent or empty variable is the gate ON,
#: and `PERCEPTION_SEV_LOWFIRE_PRESENCE=0` is the A/B cell that restores
#: RRRobot's "every 25 s regardless".
LOWFIRE_PRESENCE_ENV = "PERCEPTION_SEV_LOWFIRE_PRESENCE"

#: Why a low-fire was allowed or refused, on `describe()` and on the skip
#: record. Strings, not booleans, because "it fired" and "it fired because
#: nothing could read presence" are the two cases a reader must not confuse.
#:
#: TASK 111 E.9: these four are now the vocabulary of BOTH presence gates.
#: `_presence_verdict` is the one mechanism and `_lowfire_allowed` /
#: `_motionfire_allowed` are its two callers, differing only in the interval
#: they measure `absent_s` against. The constants keep the `LOWFIRE_` prefix
#: they were published under: they are already on the `health` surface, in
#: `presence()`, in `__all__` and in `tests/rules/test_perception_sev.py`, and
#: renaming a live published spelling for a tidier prefix is the thing
#: CLAUDE.md refuses ("neither is renamed, because renaming `filtered` would
#: change a live counter's meaning for a spelling").
LOWFIRE_PRESENT = "present"
LOWFIRE_ABSENT = "absent"
LOWFIRE_GATE_OFF = "gate_off"
LOWFIRE_FAILOPEN = "failopen"

#: TASK 111 E.9. THE MOTION TRIGGER'S PRESENCE GATE, WITH A GRACE WINDOW, AND
#: IT DEFAULTS OFF: 0.0 IS OFF, and so is any value that is not a positive
#: number (`tick._env_float` returns the default on a non-numeric, an empty
#: string and on anything <= 0). Ryan's decision on task 111 E.9 is a knob
#: flip, not a build; nothing changes until the number is set.
#:
#: WHAT IT IS EXPECTED TO SAVE, and the file that measured it --
#: `docs/results/106-sev-describe-cost-and-visibility.md` D.6.2 and D.6.3
#: (D.6.2 is in `docs/tasks/106-sev-describe-cost-and-visibility.md`; D.6.3 is
#: the results file's last section):
#:
#:   After the room emptied at 2026-09-25T18:23:33.256Z: **1,286 describes
#:   over 7.47 h, 1,264 of them finding nothing, 3,570 s -- 59.5 minutes of
#:   Tier A inference on an empty room** (D.6.2). It is the MOTION trigger:
#:   1,909 of the day's 1,932 describes, firing above its 8.0 threshold with
#:   nobody there. The low-motion trigger was already presence-gated (task 47,
#:   `LOWFIRE_NEEDS_PRESENCE`) and fired 23 times all day.
#:
#: WHY PRESENCE AND NOT A HIGHER THRESHOLD (D.6.3). On `trigger='motion'`
#: rows, occupied n=622 yield 20.4 % events and empty n=1,289 yield 1.7 % --
#: twelvefold -- and `gate_motion` does not separate the two populations
#: (occupied p50 13.53, empty p50 10.46; a threshold of 20.0 keeps 24.0 % of
#: the occupied calls and still keeps 10.2 % of the empty ones). What moves in
#: an empty room moves as hard as what moves in an occupied one, so there is
#: no threshold that keeps the room's events and drops the empty room's work.
#:
#: WHY A GRACE WINDOW AND NOT A BARE GATE, AND WHAT IT COSTS. D.6.3 read the
#: 22 empty-room events: **21 of the 22 fall between 18:26:26Z and 18:40:42Z,
#: inside seventeen minutes of the 18:23:33Z leave** -- the tail of a
#: departure, not a room that keeps producing news. Exactly ONE is later:
#: **23:16:30.936Z**. So a grace window of about that seventeen minutes keeps
#: 21 of the 22 and still drops the seven hours, and **the single event at
#: 23:16:30.936Z is the whole of what this gate is known to lose in 7.5 h.**
#: That one row is the cost; the 59.5 minutes is the saving.
#:
#: THE SECOND COST, NOT IN D.6.3 AND NOT MEASURED: presence LAGS an arrival.
#: `people.MINT_FRAMES` 8 consistent hits inside `MINT_WINDOW_S` 5 s before
#: the room model admits an entity at all, so with the gate ON a person
#: walking into a long-empty room has their first seconds of motion declined
#: until the model mints them. The clip that fires today at the doorway is the
#: one this gate delays. `_motionfire_allowed`'s docstring carries it too.
MOTIONFIRE_ABSENT_GRACE_S = 0.0

#: THE SETTING, read the way `LOWFIRE_PRESENCE_ENV` is read -- named here with
#: the code that obeys it, passed in by `tick.build_stages`, and a config line
#: rather than a code edit (results 42 Part D's finding). `_env_float` and not
#: `_env_on`, because the knob is the grace window in SECONDS and the OFF
#: state is the number 0: one value carries both "is it on" and "how long",
#: so there is no way to turn it on without saying how long, which is the
#: mistake a separate boolean would make possible.
#:
#: THE NAME IS `MOTIONFIRE_` AND NOT `LOWFIRE_`. `LOWFIRE_*` is the
#: low-motion trigger's fire (`TRIGGER_LOWMOTION`); this gates the motion
#: trigger's (`TRIGGER_MOTION`), which is the half task 47 deliberately left
#: ungated. Two gates on two triggers with one prefix would be the pair of
#: spellings CLAUDE.md's key rule is made of, in the other direction.
MOTIONFIRE_GRACE_ENV = "PERCEPTION_SEV_MOTIONFIRE_GRACE_S"

#: Where the presence number came from, for the same reason.
PRESENCE_OCCUPANCY = "occupancy.n_present"
PRESENCE_SNAPSHOT = "snapshot.n_present"
PRESENCE_NO_PERSONS = "no_persons"
PRESENCE_UNREADABLE = "unreadable"

#: The one sentence that says which signal this is, quoted onto `describe()`
#: so a reader of the running stage never has to take it from a comment.
PRESENCE_SOURCE_IS = (
    "people.Occupancy.n_present (perception/people.py:356-358), reached by "
    "PersonsStage.n_present -> PeopleModel.occupancy (people.py:859), the "
    "SAME single pass room.RoomStage publishes one stage later as "
    "state.room_now.n_present -- the value brain/turn/gates.py:512-524 "
    "re-derives and brain/mind_loop/residents.py:139-143 stops the appraise "
    "spin on. The pre-`room` sibling gist._room_active (gist.py:786-791) "
    "already reads the same number the same way."
)

#: Section 2's `sev_cooldown_s` 6.0, the refractory period. CARRIED.
COOLDOWN_S = 6.0

#: Section 8, CARRIED WITH A FLAG. `sev_egomotion_px` was 25.0 in code and
#: **50 live**, because "25 dropped every head-tracking clip (25-48px confident
#: pans, whole-clip max over 15 pairs)". The rules file's own port note is the
#: warning: the number is a MAX OVER FRAME-PAIRS, so it scales with the clip's
#: length and its spacing, and "50 px belongs to a 16-frame clip on that head
#: at that resolution and to nothing else". This clip is ~9 frames 0.5 s apart
#: instead of 16 frames 0.25 s apart -- half the pairs, each spanning twice the
#: time -- so 50 is carried as the starting value and is **UNTESTED against
#: this head**. It is the first thing the first night re-derives; a run that
#: drops most clips for ego-motion is this number and not the world.
EGOMOTION_PX = 50.0

#: Section 8, CARRIED, and the rules file is emphatic about why: without the
#: confidence floor the guard "systematically deletes the events the system
#: exists to catch -- a filter whose false positives are correlated with the
#: signal". A wave has no global translation, so `phaseCorrelate` emits a
#: garbage 50-70 px shift at response ~0.03; counting those dropped exactly the
#: action-rich clips.
EGOMOTION_MIN_CONF = 0.15

#: Section 8's metric: Sobel magnitude difference, mean absolute, over 160x90
#: grays. The gray is small on purpose -- it is a motion signal, not a picture.
MOTION_METRIC = "gradient"
GRAY_W, GRAY_H = 160, 90

#: Section 2's `sev_motion_window` 3: how many of the newest grays the GATE is
#: scored over. The record's score is taken again over the assembled clip
#: (section 8, "the clip is scored twice").
MOTION_WINDOW = 3

#: Section 8's crop, CARRIED: `min(20, max(|dx|, |dy|) + 2)` px off every edge
#: after the warp, so the border the warp invented is never differenced.
MARGIN_MAX_PX = 20

#: Section 2, CARRIED as a hard guard rather than a policy: results 42 A.1
#: measured a 1-frame mp4 as an HTTP 400 from the engine.
MIN_CLIP_FRAMES = 2

#: Results 42 A.1: `min_frames = 4`, so a clip shorter than 2 s bills four
#: frames however few it carries. Recorded on the row as `billed_frames` so the
#: token arithmetic in the results is checkable from the row.
MIN_BILLED_FRAMES = 4

#: Section 2's live values, RE-DERIVED against this engine's cost model: at
#: 1280x720 a sampled frame bills 444 tokens (results 42 A.1), which is the
#: measurement the clip's long edge is chosen against. Quality 65 is carried.
#:
#: **1280 IS WHAT SHIPPED** -- the old app's value, carried through this port
#: and served until now. It is 960 here on a MEASUREMENT, not on drift:
#: results 50 Part B (2026-09-19, `docs/results/50-clip-path.md`) sent the same
#: frames at three sizes, interleaved, distinct clips per call, and found
#: 960x540 costs **2,814 prompt tokens against 1280x720's 4,664 (-39.7 %)** and
#: is **admitted in 1,945 ms against 2,904 (-33 %)**, while its descriptions
#: **tracked 720p in all five quality windows** -- same subject, same EVENT,
#: SIGNIFICANCE within 0.1. 640 was measured in the same run and is **NOT
#: licensed**: it invented a detail the prompt forbids ("a laptop" for a mouse)
#: and disagreed with the larger sizes at 2 of 5 windows. Do not go below 960
#: on that evidence.
#:
#: DEFAULT 960, and settable: this is the default of `build_clip(max_edge=...)`,
#: which any caller may override per clip.
CLIP_MAX_EDGE = 960
CLIP_JPEG_Q = 65

#: Section 9, CARRIED: `sev_ring_size` 40, `sev_ring_decay_s` 1800 ("30 min
#: default event memory"). Size is unrecorded in the source and section 16
#: says so.
RING_SIZE = 40
RING_DECAY_S = 1800.0

#: Section 9's dedup-on-write threshold, CARRIED: writing an event REWRITES the
#: ring, collapsing any prior with Jaccard >= 0.6 into this fresh occurrence.
#: "A size-capped recency ring over a bursty stream is not a memory of what
#: happened; it is a memory of the last flood."
DEDUP_JACCARD = 0.6

#: Section 10's blend, CARRIED AS CARRIED AND DELIBERATELY NOT RE-RUN. The
#: brief's own instruction is to re-run the METHOD -- drop the term, count the
#: flipped emits, check the distribution -- **on the first fifty real clips**,
#: and there are none: this stage has never run against a camera. Re-running
#: the method on synthetic clips would produce a number with a measurement's
#: shape and no measurement in it, which is the fault CLAUDE.md names. So the
#: weights are the old app's, the composition is logged on every row with every
#: term beside it (section 10, "EVERY term is returned and logged so the eval
#: harness can re-measure each signal's AUC"), and the re-run is owed.
W_NOVELTY, W_MOTION, W_VL = 0.25, 0.15, 0.60
MOTION_REF = 100.0
COMPOSE = "blend"

#: Section 10, CARRIED WITH ITS ARGUMENT: 0.4 -> 0.3 was safe "because the
#: consumer ranks and caps -- a producer threshold and a consumer cap are two
#: knobs on the same quantity, and only one of them needs to be conservative".
EMIT_THRESHOLD = 0.3

#: Section 10, CARRIED AS TELEMETRY ONLY. `passed_floor` is computed and logged
#: and is NOT a gate: "Novelty's job is to DEDUP repeats, not to be the sole
#: gate for an intrinsically-salient action" -- the bug that made lifting
#: weights at motion 111 unable to emit.
NOVELTY_FLOOR = 0.35

#: RESULTS 42 A.3, AND IT GATES THE TERM, NEVER THE VALUE. Section 9 says an
#: empty novelty ring is novelty 1.0 -- "the first event after a restart is
#: maximally novel by construction" -- and `mind-faculties.md` section 23's
#: activity-novelty gate says the opposite, that **blind is not novel**. A.3
#: settled it FAIL-CLOSED, and this is where that ruling is spent, because
#: under these weights the fail-open reading leaves the emit bar nearly
#: vacuous: 0.25 x 1.0 is five sixths of the 0.3 threshold bought with no
#: evidence at all, so with an unpopulated ring any motion past ~33 clears it
#: and the first clip after every restart emits on motion alone. The novelty
#: TERM therefore contributes nothing until the ring holds at least this many
#: entries, while `NoveltyRing.score()` still returns 1.0 and the row still
#: records it: the gate is visible IN the data rather than hidden BY it.
#: Three and not one because one or two priors is the same near-empty memory
#: wearing evidence's clothes. A gated term is a ZERO CONTRIBUTION and not a
#: dropped term -- the weight stays in the no-vl renormaliser -- so this can
#: only ever lower a salience, never raise one.
NOVELTY_MIN_RING = 3

#: Section 11, CARRIED. A brief event confirms by PERSISTENCE (a token-similar
#: event offered again within 8 s), never by recurrence -- "a quick drink never
#: recurs". A sustained state confirms by RECURRENCE (>= 2 observations >= 120 s
#: apart). They are different observations and cannot share a rule.
PERSIST_WINDOW_S = 8.0
CONFIRM_TTL_S = 240.0
CONFIRM_JACCARD = 0.5
CONFIRM_WINDOW_S = 120.0

#: Section 12, CARRIED WITH ITS REASONING: retention is TIME, not count, "NOT a
#: count cap, which evicts in ~2.4min under SEV-busy load, exactly when
#: event-wakes fire". Pruned by file mtime on each write, and every part of the
#: housekeeping swallows its own failures: a keyframe never breaks the emit.
KEYFRAME_KEEP_S = 1800.0

#: Section 4, CARRIED AS A STANDING HAZARD and not as a config line. The
#: cortex-thinking-disable trap happened THREE TIMES in one repo: a reasoning
#: model burns the budget narrating and never emits the keys, which looks like
#: a dead feed rather than a parse error. Both halves, together, plus the
#: defensive `</think>` strip at the parse site.
MAX_TOKENS = 256
#: BRIEF 721: the temperature is the sampling table's DESCRIBING row
#: (`perception/sampling.py`, mirrored from `brain/turn/sampling.py`), read at
#: each call so the console's setting reaches it; 0.2 is that row's default.

#: Section 4, CARRIED, non-negotiable: "a live resident turn (priority=0)
#: preempts SEV vision under vLLM `--scheduling-policy priority`, so speech
#: never queues behind a scene `describe()`". VERIFIED on this box 2026-09-18:
#: the engine's running argv (pid 1059511) carries `--scheduling-policy
#: priority`, so the number is honoured rather than ignored by an fcfs
#: scheduler. `gateway.AMBIENT_PRIORITY` is 1 and this is the same 1.
PRIORITY = 1

#: Which tier the clip goes to. Tier A: results 42 A.1 measured 3615 prompt
#: tokens in 3.54 s for a 4 s clip there, against 2.26 s on Tier B -- but Tier
#: B's `max_model_len` is 16384 and it is the box that also serves the TTS,
#: which results 33 A.3.6 measured the robot's mouth going below real time
#: behind. Tier A is on this box, is the bigger model, and is what the brief
#: routes clips to.
TIER = "a"

#: The engine's deadline. A clip is 3.5 s at p50 on Tier A (results 42 A.1) and
#: this is the same 25 s the gist gives Tier B: long enough that a queued call
#: behind a turn is waited for, short enough that a dead engine is a failure and
#: not a hung worker.
DEADLINE_S = 25.0

#: SECTION 15.9, AND IT IS THE REASON THIS STAGE HAS A FAULT AT ALL. Twice the
#: old detector's feed died without alerting -- the thinking trap and the 25 px
#: ego guard -- and both were found by a person noticing an empty block. "A
#: producer that emits nothing is indistinguishable from a quiet room unless
#: something watches the DESCRIBE rate rather than the EMIT rate." So the two
#: rates are separate numbers on `describe()` and on the minute row, and a
#: describe rate of zero for longer than three trigger intervals is a FAULT.
#: Three intervals and not one: the low-motion trigger is the floor under the
#: describe rate, so one missed interval is a yielded slot and three in a row
#: is a producer that has stopped.
SILENT_AFTER_S = 3.0 * LOWMOTION_INTERVAL_S

#: How often a standing silence is re-reported, so a fault that lasts all night
#: is one row a minute and not one row a tick.
SILENT_REPORT_EVERY_S = 60.0

#: `docs/contracts/store.md`: "`writer` is the process or module name".
SEV_WRITER = "perception.sev"

#: The hand-off queue between the worker and the tick thread, the same bound
#: and the same reason as `gist.ROWS_MAX`: the worker never touches the store
#: socket, because `StoreSocketLedger` is one socket with no lock and a strict
#: request/reply pairing.
ROWS_MAX = 64

#: Section 5's prompt, QUOTED WHOLE from `sev_detector.py:79-90`. It is carried
#: verbatim, including the two clauses that pull against each other on purpose
#: (name the specific object / never invent a detail): "dropping either changes
#: the event vocabulary".
#:
#: NOT re-derived as a JSON schema, and the decision is section 15.6's own
#: caveat turned around. CLAUDE.md records that `tool_choice` is not enforced,
#: so a schema is a request and the parse must survive a prose reply anyway --
#: which means the parse, not the schema, is the guarantee. A schema would also
#: be an engine feature this slice cannot test: the robot is asleep and the
#: engine is not to be loaded, so a guided-decoding request would ship
#: unexercised in front of the one thing (a parseable reply) whose absence
#: looks exactly like a dead feed. The three-line form is what the four-way
#: permissive parse below is written against. RE-DECIDED, recorded, untested.
#:
#: BRIEF 397 DEPARTS FROM THE QUOTE IN ONE CLAUSE, on the DOING line: it offers
#: the literal `NONE` for a room where no one is doing anything (the EVENT
#: line's own sentinel) and says the camera moving is not an activity. DOING
#: had no null class, so the model wrote "No activity observed.", "NONE" or
#: "No specific activity is visible in the room." in its own words and the
#: mind had to guess (396's rows 5045708, 5048282, 5145567), and narrated the
#: robot's own pan as something a person did ("Camera pans slowly across a
#: room...", row 5047662). `classify_doing` below is the guarantee; the clause
#: only makes the guarantee's job smaller.
#:
#: BRIEF 617: the DOING line asked for "<=16 words" and nothing holds it to
#: sixteen (only `MAX_TOKENS` bounds the reply), so it asks for a short phrase
#: and states no count (613's rule). No limit is added or changed.
PROMPT = (
    "Short video clip. Reply with EXACTLY three lines, nothing else:\n"
    "DOING: <the ongoing activity, in a short phrase. Name the specific object/food/device "
    "you clearly see ('typing on a laptop', 'drinking from a blue bottle'); stay "
    "general only if you can't tell; or NONE if no one is doing anything. The "
    "camera moving is not an activity.>\n"
    "EVENT: <what JUST CHANGED across the clip — a person's new action, named "
    "concretely ('picks up a yellow bag of chips', 'puts on a jacket', 'stands up', "
    "'hands a mug to someone'); or NONE if nothing really changed. NEVER invent a "
    "detail (brand, color, kind) you can't actually see.>\n"
    "SIGNIFICANCE: <0.0-1.0, be decisive: 0.8+ = change of activity, whole-body or "
    "social event; ~0.5 = deliberate action on an object; <=0.2 = idle fidgeting or "
    "no real change.>\n"
    "Only what is visible. Ignore camera motion. Don't describe decor."
)

#: The two triggers, one constant each so a query and a row spell them alike.
TRIGGER_MOTION = "motion"
TRIGGER_LOWMOTION = "lowmotion"

#: Why a clip never reached the engine. Each is a `sev_dropped` row's `reason`
#: AND the suffix of a counter, so a reader grepping for one finds the other.
DROP_SHORT = "too_few_frames"
DROP_EGOMOTION = "egomotion"
DROP_NO_CV = "no_cv2"
DROP_MUX = "mux_failed"
#: TASK 54 PART B. Two more, and they are here rather than in a set of their
#: own so that `dropped_speech_held` and `dropped_speech_abort` appear on the
#: `tick_summary` counters beside `dropped_egomotion` with no second
#: mechanism. Both are drops: a held clip and an aborted describe are equally
#: gone, and neither is ever re-sent.
DROP_HELD = "speech_held"
DROP_ABORTED = "speech_abort"
#: TASK 106 PART D.5, AND IT WAS A BARE STRING AT ITS ONLY CALL SITE.
#: `_do` calls `self._drop("call_failed", ...)` when the engine raises, and
#: `call_failed` was not in `DROP_REASONS` -- so `by_drop` grew the key at
#: runtime and `describe()["counters"]`, which iterates `DROP_REASONS`, never
#: published it. It is **2,264 of the 2,269 `sev_dropped` rows ever written**
#: on this box (all of them 09-19 to 09-22, the engine outages of tasks
#: 54/55): the DOMINANT drop reason had no counter at all, while the four
#: that have fired five times between them did. Query, `hexapod.db` read-only
#: at 2026-09-25T06:4xZ:
#:   SELECT json_extract(json,'$.reason'), COUNT(*), MIN(ts), MAX(ts)
#:   FROM ledger WHERE source='perception'
#:    AND json_extract(json,'$.event')='sev_dropped' GROUP BY 1
#:   -> ('call_failed', 2264, 2026-09-19T23:21:08.629Z, 2026-09-22T16:58:43.007Z)
#:      ('too_few_frames', 5, 2026-09-20T22:17:40.166Z, 2026-09-24T04:34:51.169Z)
DROP_CALL_FAILED = "call_failed"
DROP_REASONS = (DROP_SHORT, DROP_EGOMOTION, DROP_NO_CV, DROP_MUX,
                DROP_HELD, DROP_ABORTED, DROP_CALL_FAILED)

#: TASK 106 PART D.5: WHICH DROPS WRITE A `sev_dropped` ROW, and this tuple
#: is the whole answer to "does a zero mean nothing dropped, or nothing
#: recorded".
#:
#: `clips_dropped` counts SIX things and only four of them write that row:
#: `speech_held` writes `sev_held` and `speech_abort` writes `sev_aborted`,
#: for results 54 A.3's reason (an abort must not reach the engine-failure
#: surface). So a reader differencing `clips_dropped` across a window and
#: counting `sev_dropped` rows in the same window gets two different numbers
#: and no field says why. Measured on the live epoch (perception up since
#: 2026-09-24T08:24:30Z, read 2026-09-25T06:4xZ from the newest
#: `tick_summary`): `clips_dropped` 13, `dropped_speech_abort` **13**, and
#: `dropped_too_few_frames` / `_egomotion` / `_no_cv2` / `_mux_failed` /
#: `_speech_held` all **0**, with `rows_lost` 0 and `sev_aborted` 70
#: all-time. **The writer is not broken; those paths have genuinely not
#: fired.** `describe()` publishes the sum over this tuple under the row's
#: own name, so the counter a reader compares against the ledger is the one
#: that counts the same rows.
DROPPED_ROW_REASONS = (DROP_SHORT, DROP_EGOMOTION, DROP_NO_CV, DROP_MUX,
                       DROP_CALL_FAILED)


# =====================================================================
# TASK 54 PART B.2/B.3: the hold and the abort
# =====================================================================

#: The whole behaviour, switchable off. `PERCEPTION_SEV_ONSET=0` restores
#: today's path exactly: no reader is built, no watcher thread is started, the
#: two read points are not taken, `complete()` publishes no socket, and the
#: only gate left is `gist.SpeechProbe`'s at clip assembly. The brain has its
#: own switch; either one off is off, and off on the brain's side alone still
#: leaves this side reading `no_state`, which is not busy.
ONSET_ENV = "PERCEPTION_SEV_ONSET"
ONSET_PATH_ENV = "PERCEPTION_SEV_ONSET_PATH"
ONSET_WATCH_ENV = "PERCEPTION_SEV_ONSET_WATCH_S"

#: How often the watcher re-reads the state WHILE A DESCRIBE IS IN FLIGHT, and
#: it is the abort's latency: an onset is seen at worst one period plus one
#: read after it is published, which is 50 ms + ~9 us measured
#: (`bench/54/gx10-1/B/read-cost.txt`).
#:
#: WHY NOT THE TICK THREAD. The tick runs at `PERCEPTION_PULL_HZ` = 15 Hz, so
#: driving the watch from it would put the abort's latency at 66.7 ms plus the
#: tick's own jitter -- and the tick has an `overruns` counter precisely
#: because that jitter is real, since the same thread pulls the camera,
#: decodes, scores motion and runs every other stage. 50 ms of a dedicated
#: thread is both tighter and independent of what the tick is doing, and the
#: cost is one tmpfs read per 50 ms ONLY while a describe is in flight: the
#: watcher waits on an Event and reads nothing at all when SEV is idle.
ONSET_WATCH_S = 0.05

#: How many per-event latencies are kept in memory for the median on health.
#: A bound and not a list, because this process runs for days.
ONSET_LATENCY_MAX = 256

#: TASK 106 PART D.2. How many per-describe wall times are kept for the
#: median on health. The same bound as `ONSET_LATENCY_MAX` and for the same
#: sentence: a bound and not a list, because this process runs for days. At
#: the measured 252.1 describes an hour (results 106 A.1.1) 256 floats is the
#: last ~61 minutes, which is the window a health read is about.
CALL_MS_MAX = 256

#: Where an abort landed, on every `sev_aborted` row, because results 54 A.4
#: establishes three regimes and they do not cost the same thing:
#:
#:  1. `pre_send`      -- the abort fired before the body finished going out.
#:                        The request never becomes a model request: costs
#:                        NOTHING.
#:  2. `admission`     -- inside the admission window. `with_cancellation` is
#:                        not armed until the body is parsed (results 52 A.4),
#:                        so the abort is DEFERRED, not lost.
#:  3. `post_admission`-- after admission. Costs ONE SCHEDULER STEP, because
#:                        the dispatched forward pass finishes.
#:
#: The elapsed time on the row is measured against SEND COMPLETION and not
#: send start, which is what makes regimes 1 and 2 distinguishable at all.
ABORT_REGIME_PRE_SEND = "pre_send"
ABORT_REGIME_ADMISSION = "admission"
ABORT_REGIME_POST_ADMISSION = "post_admission"

#: The admission window, and it is a LABEL on a row rather than a decision the
#: code takes -- nothing branches on it, so an imprecise boundary costs
#: nothing and Part D can reclassify from `elapsed_since_send_ms`, which is on
#: the same row.
#:
#: 0.09 s is the task brief's figure (`docs/tasks/54-no-describe-in-flight.md`
#: line 70 -- results 54 A.4 cites it at line 145, which is a different
#: sentence; the brief has 167 lines and the admission clause is at 70).
#: Results 53 is the measurement behind it and agrees for THIS path: "admission
#: is 91 ms on the robot's engine (C.4 on gx10-1)" at `53:2986`, and the single
#: pixel clip at `53:2593` reads 104.3 ms by C.4's own definition. Both are the
#: PIXEL front end, which is what SEV sends.
ADMISSION_S = 0.09

#: Which of the two read points held a clip. Both are `sev_held` rows; the
#: field tells them apart, because they cost different things -- one is a clip
#: never encoded, the other is a clip encoded and thrown away.
HOLD_AT_ASSEMBLE = "assemble"
HOLD_AT_SEND = "pre_send"

#: Which read verdicts are the CHANNEL being broken rather than the room being
#: quiet. A missing file is not an error -- it is what a box with the writer
#: switched off looks like, and counting it as one would put a switched-off
#: feature on the fault surface. A file that is there and cannot be understood
#: is an error.
ONSET_ERROR_REASONS = (NOT_BUSY_UNPARSEABLE, NOT_BUSY_SCHEMA)


# =====================================================================
# TASK 106 PART D.4: the RUNTIME pause
# =====================================================================
#
# WHY A NEW MECHANISM WHEN `PERCEPTION_SEV` ALREADY EXISTS. It exists and it
# is not a pause. `tick.py`'s `SEV_ENV` is read ONCE, at `build_tick`, so
# using it costs a perception restart, and the restart is the instrument:
#
#   1. It RESETS EVERY SEV COUNTER. `described`, `events`, `filtered_*`, the
#      whole of `SevCounters` lives in this process. A bench window is
#      measured by differencing `tick_summary` rows, so a bench that quiets
#      SEV by restarting perception destroys its own before-figure. Results
#      106 reconstructs seven counter resets since 09-19 from `described`
#      going backwards; that is what the restart looks like from the record.
#   2. It REBUILDS THE ROOM -- the gallery, the persons banks, identity, and
#      the arrival-wake bookkeeping of task 35.
#   3. It BLINDS THE ROBOT for the restart, and the way back is a second one.
#
# WHAT THIS IS INSTEAD: one small JSON file on tmpfs, re-read on every tick,
# and the shape is deliberately `speech_onset`'s -- the same channel, the
# same atomic rewrite, the same fail direction, the same ~9 us read measured
# in `bench/54/gx10-1/B/read-cost.txt`. Three alternatives were considered
# and each loses to it:
#
#   a SIGNAL      -- a toggle has no state to read back, a doubled or lost
#                    signal leaves the robot's eyes in a state nobody can
#                    query, and the brief for this part forbids signalling
#                    the live process at all. A file can be `cat`-ed.
#   the `knobs`   -- perception does not read the brain's `knobs` table
#      table        today and nothing in perception is brain-side (`knobs`
#                   holds 15 rows, all `gate.*`/`turn.*`/`robot.*`/`tts.*`).
#                   Adding that read would make the robot's EYES depend on
#                   the brain's store round trip at 15 Hz and would couple
#                   perception to the brain's restarts -- the same objection
#                   results 106 B.2 raised against routing SEV's describes
#                   through the gateway.
#   an HTTP knob  -- perception has no control surface to hang it on.
#
# IT DEFAULTS TO ON, AND IT EXPIRES. Absent file, unreadable file,
# unparseable file, wrong schema, a deadline in the past: every one of them
# is RUNNING. A pause is the only state a bench can leave behind, so a bench
# that crashes with the file written must not be able to blind the robot for
# ever -- `until_wall` bounds it, and a file with no `until_wall` expires
# `PAUSE_MAX_S` after it was written. This is the `speech_onset` ceiling
# rule, for the same reason and in the same direction.

#: The file, and the env that moves it. Spelled like `ONSET_PATH_ENV`.
PAUSE_PATH_ENV = "PERCEPTION_SEV_PAUSE_PATH"
PAUSE_FILENAME = "sev-pause"

#: The schema version on the file. A file this reader does not recognise is
#: RUNNING, never paused -- see `PAUSE_SCHEMA` below.
PAUSE_VERSION = 1

#: The longest a pause with no explicit `until_wall` survives its own writer,
#: in seconds. Thirty minutes is longer than any bench arm in `bench/` and
#: far shorter than a night: a forgotten pause costs half an hour of the
#: robot's ambient vision, not the night.
PAUSE_MAX_S = 1800.0

#: The verdicts, on `describe()` and on the `sev_paused`/`sev_resumed` rows,
#: so a reader can tell "a bench paused it" from "the channel is broken"
#: without the source. Every one but `PAUSE_PAUSED` means RUNNING.
PAUSE_RUNNING = "running"
PAUSE_PAUSED = "paused"
PAUSE_ABSENT = "no_file"
PAUSE_UNREADABLE = "unreadable"
PAUSE_UNPARSEABLE = "unparseable"
PAUSE_SCHEMA = "schema"
PAUSE_EXPIRED = "expired"
PAUSE_OFF = "off"
#: Which verdicts are the CHANNEL broken rather than nobody having paused.
#: A missing file is not an error; it is what an unpaused box looks like.
PAUSE_ERROR_REASONS = (PAUSE_UNREADABLE, PAUSE_UNPARSEABLE, PAUSE_SCHEMA)

#: Why the CHANNEL exists, which is not why any particular pause was taken.
#: It rides every `sev_paused` row under its own key (`channel_why`) and
#: never under `why`, which belongs to whoever called `set_pause` -- see
#: `SevStage._pause_tick`'s docstring for the drive that separated them.
PAUSE_CHANNEL_WHY = ("a runtime pause, re-read every tick: PERCEPTION_SEV is "
                     "a start-time switch and using it costs a perception "
                     "restart, which resets every SEV counter (task 106 D.4)")


#: Perception's OWN state directory. Not `$XDG_RUNTIME_DIR/hexapod`, which is
#: the BRAIN's (`deploy/brain.service:234`, `RuntimeDirectory=hexapod`, mode
#: 0700) -- and `RuntimeDirectoryPreserve` defaults to `no`, so systemd deletes
#: that directory on every brain stop. See `default_pause_path`.
PERCEPTION_STATE_DIR = "~/.local/state/hexapod"

#: The keyframes' own directory, under perception's name rather than the
#: brain's. A plain subdirectory of `$XDG_RUNTIME_DIR` needs no unit line: the
#: directory is the user's and `write_keyframe` creates it. Named for
#: perception so that nothing else's lifecycle reaches it.
PERCEPTION_RUNTIME_SUBDIR = "hexapod-perception"


def default_pause_path() -> str:
    """Perception's own state directory, and NOT the brain's runtime one.

    **TASK 111 D.7. IT USED TO SIT IN A DIRECTORY ANOTHER UNIT OWNS AND
    DELETES.** `$XDG_RUNTIME_DIR/hexapod` is the BRAIN's `RuntimeDirectory`
    (`deploy/brain.service:234`, mode 0700), and `RuntimeDirectoryPreserve`
    defaults to `no`, so systemd removed it on every brain stop -- taking the
    pause file with it. `PauseReader` treats an absent file as RUNNING, which is
    the correct fail-open for a file that may never have been written, so SEV
    silently resumed on every brain restart and left NO ROW saying it had: the
    pause simply stopped existing. A bench that paused SEV and then restarted
    the brain was measuring an unpaused SEV and could not tell.

    So the default is durable now, and durable is also the right SEMANTICS
    rather than merely the available fix: a pause is a WINDOW an operator asked
    for, bounded by its own `until_wall` and expiring on its own, and neither
    unit's restart is a reason for it to end early. The one-file cost is a read
    per tick, which is a page-cache hit after the first one wherever the file
    lives -- measured, not assumed, in results 111 D.7.

    `PERCEPTION_SEV_PAUSE_PATH` still overrides, so a bench keeps its own file
    and no bench reads the robot's state by accident.
    """
    return str(os.path.expanduser(f"{PERCEPTION_STATE_DIR}/{PAUSE_FILENAME}"))


@dataclass(frozen=True)
class PauseState:
    """One read. `paused` is the answer; everything else is the record."""

    paused: bool
    #: One of the `PAUSE_*` verdicts. Never empty, so a row never has to
    #: distinguish "" from absent.
    reason: str
    why: str | None = None
    pid: int | None = None
    written_wall: float | None = None
    until_wall: float | None = None
    #: What the read itself cost, in microseconds -- the whole argument for a
    #: file over anything else is this number, so it is measured and not
    #: claimed.
    read_us: float = 0.0
    #: Seconds left before the pause expires on its own. `None` when running.
    remaining_s: float | None = None
    #: TASK 106 D.4, found by the 08:23:10.810Z drive. The DURATION THE
    #: CALLER ASKED FOR, and `None` means the caller asked for none -- not
    #: "unknown". It is not derivable from the pair above: `until_wall -
    #: written_wall` is `PAUSE_MAX_S` both when nobody gave a deadline and
    #: when somebody gave exactly 1800, so the one thing a reader of a bench
    #: row needs -- is this window BOUNDED by its own writer, or merely
    #: capped by the channel's ceiling? -- has to be recorded at the write
    #: and cannot be reconstructed afterwards.
    for_s: float | None = None

    def as_row(self) -> dict[str, Any]:
        return {
            "paused": self.paused,
            "reason": self.reason,
            "why": self.why,
            "pid": self.pid,
            "written_wall": self.written_wall,
            "until_wall": self.until_wall,
            "remaining_s": self.remaining_s,
            "for_s": self.for_s,
            "read_us": round(self.read_us, 1),
        }


class PauseReader:
    """Zero-round-trip reader of the SEV pause. Every failure is RUNNING.

    One `open`/`read`/`close` of a couple of hundred bytes on tmpfs, then
    `json.loads`. `OnsetReader`'s shape, and `_verdict`'s fail direction is
    the opposite one for the opposite reason: there, every unknown resolves
    to NOT BUSY so an unreadable channel never stops the robot seeing; here,
    every unknown resolves to RUNNING for exactly the same end.

    NO LOCK, AND UNLIKE `OnsetReader` THAT IS NOT AN OVERSIGHT. Three threads
    call `OnsetReader.read` (the tick at assembly, the worker before the POST,
    the watcher at 20 Hz) and its counters are read-modify-writes that lose
    increments when two interleave. This one is called from the TICK THREAD
    ONLY, at exactly one place -- `SevStage._pause_tick`. If a second caller
    is ever added, the counters below need the lock that `_onset_read` has,
    and that sentence is here so the next writer does not have to rediscover
    why the two readers differ.

    Cost, measured on this box 2026-09-25 07:0xZ, 20,000 reads an arm through
    this method's own `read_us`: **p50 2.66 us absent** (the live default, the
    state every tick reads) and 6.34 us paused, p99 6.08 / 9.66 us. At 15 Hz
    that is 40 us a second.
    """

    def __init__(self, path: str | None = None, *, enabled: bool = True,
                 now: Callable[[], float] = time.time,
                 max_s: float = PAUSE_MAX_S, swallowed: Any = None) -> None:
        #: TASK 113 B.7: injected. `_verdict` decides NOT PAUSED on a torn read,
        #: so SEV keeps running -- the direction nobody notices.
        self._swallowed = swallowed or no_swallow_recorder
        self.path = path or default_pause_path()
        self.enabled = bool(enabled)
        self._now = now
        self.max_s = float(max_s)
        self.reads = 0
        self.read_errors = 0
        self.paused_reads = 0
        self.expired = 0
        self.read_us_max = 0.0
        self.read_us_last = 0.0
        self.last: PauseState | None = None

    def read(self) -> PauseState:
        if not self.enabled:
            return PauseState(False, PAUSE_OFF)
        t0 = time.perf_counter()
        raw: bytes | None = None
        error: str | None = None
        try:
            with open(self.path, "rb") as handle:
                raw = handle.read()
        except FileNotFoundError:
            error = PAUSE_ABSENT
        except OSError:
            error = PAUSE_UNREADABLE
        state = self._verdict(raw, error)
        read_us = (time.perf_counter() - t0) * 1e6
        # `replace` and not a positional rebuild: the rebuild listed seven of
        # the dataclass's fields by position, so a field added anywhere but
        # the end silently landed in the wrong slot and a field added AT the
        # end (`for_s`, task 106 D.4) was silently dropped here on every read.
        # A stamp on the way out is one field's business, not eight.
        state = replace(state, read_us=read_us)
        self.reads += 1
        self.read_us_last = read_us
        if read_us > self.read_us_max:
            self.read_us_max = read_us
        if state.paused:
            self.paused_reads += 1
        elif state.reason in PAUSE_ERROR_REASONS:
            self.read_errors += 1
        elif state.reason == PAUSE_EXPIRED:
            self.expired += 1
        self.last = state
        return state

    def _verdict(self, raw: bytes | None, error: str | None) -> PauseState:
        """Every branch that is not a well-formed LIVE pause is RUNNING."""
        if error is not None or raw is None:
            return PauseState(False, error or PAUSE_ABSENT)
        try:
            obj = json.loads(raw.decode("utf-8"))
        except Exception as exc:  # noqa: BLE001 -- a torn read is not a pause
            self._swallowed(SWALLOWED_SITE_SEV_PAUSE_VERDICT, exc)
            return PauseState(False, PAUSE_UNPARSEABLE)
        if not isinstance(obj, dict) or obj.get("v") != PAUSE_VERSION:
            return PauseState(False, PAUSE_SCHEMA)
        if not obj.get("paused"):
            return PauseState(False, PAUSE_RUNNING, why=obj.get("why"))
        written = obj.get("written_wall")
        until = obj.get("until_wall")
        if not isinstance(written, int | float):
            # No stamp means no ceiling could be derived, and an uncapped
            # pause is the one failure this reader exists to make impossible.
            return PauseState(False, PAUSE_SCHEMA)
        if not isinstance(until, int | float):
            until = float(written) + self.max_s
        now = float(self._now())
        asked = obj.get("for_s")
        # A non-number (or an absent key, which is what every file written
        # before task 106 D.4's fix looks like) is `None`: the caller asked
        # for no deadline of its own. NOT a schema refusal -- the key is
        # optional on purpose, so `PAUSE_VERSION` did not move and a pause
        # file written by the running process stays readable across the
        # publish that lands this.
        for_s = float(asked) if isinstance(asked, int | float) else None
        common = dict(why=obj.get("why"), pid=obj.get("pid"),
                      written_wall=float(written), until_wall=float(until),
                      for_s=for_s)
        if now >= float(until):
            return PauseState(False, PAUSE_EXPIRED, **common)
        return PauseState(True, PAUSE_PAUSED,
                          remaining_s=round(float(until) - now, 3), **common)

    def describe(self) -> dict[str, Any]:
        last = self.last
        return {
            "path": self.path,
            "enabled": self.enabled,
            "env": PAUSE_PATH_ENV,
            "version": PAUSE_VERSION,
            "max_s": self.max_s,
            "reads": self.reads,
            "paused_reads": self.paused_reads,
            "read_errors": self.read_errors,
            "expired": self.expired,
            "read_us_max": round(self.read_us_max, 1),
            "read_us_last": round(self.read_us_last, 1),
            "paused_now": bool(last.paused) if last is not None else False,
            "reason": last.reason if last is not None else None,
            "remaining_s": last.remaining_s if last is not None else None,
            # The CALLER's two values on the health surface as well as on the
            # row (task 106 D.4): "who paused my eyes and how long did they
            # ask for" is the first question of anyone who finds the robot
            # quiet, and `remaining_s` alone answers neither.
            "why": last.why if last is not None else None,
            "for_s": last.for_s if last is not None else None,
            "default": "ON -- absent, unreadable, unparseable or expired is RUNNING",
        }


def set_pause(paused: bool, *, path: str | None = None, why: str = "",
              for_s: float | None = None, now: Callable[[], float] = time.time,
              max_s: float = PAUSE_MAX_S) -> str:
    """Write (or clear) the pause file atomically. Returns the path.

    THE WRITER SIDE IS A FUNCTION AND NOT A CLI because the whole point of
    the file is that anything can set it -- a bench script, a test, or a
    shell:

        python -c 'from perception.sev import set_pause; \
                   set_pause(True, why="bench-106", for_s=600)'
        python -c 'from perception.sev import set_pause; set_pause(False)'

    `os.replace` and not a plain write, for `write_keyframe`'s reason: the
    reader takes no lock, so a torn read must be impossible rather than
    merely unlikely. It is also why the reader treats an unparseable file as
    RUNNING -- belt as well as braces.

    `for_s` IS WRITTEN AS WELL AS APPLIED (task 106 D.4, 2026-09-25). Until
    the 08:23:10.810Z drive it was consumed here -- folded into `until_wall`
    and never named -- so the `sev_paused` row could show the deadline and
    not the ASK, and `until_wall - written_wall == PAUSE_MAX_S` reads the
    same for "no deadline given" and for "1800 given". The key is optional
    on the read side, so `PAUSE_VERSION` does not move for it.
    """
    target = path or default_pause_path()
    if not paused:
        try:
            os.unlink(target)
        except FileNotFoundError:
            pass
        return target
    when = float(now())
    ceiling = float(max_s if for_s is None else for_s)
    body = json.dumps({
        "v": PAUSE_VERSION,
        "paused": True,
        "why": why or None,
        "pid": os.getpid(),
        "written_wall": when,
        "until_wall": when + ceiling,
        "for_s": None if for_s is None else float(for_s),
    }).encode("utf-8")
    os.makedirs(os.path.dirname(target) or ".", exist_ok=True)
    tmp = target + ".tmp"
    with open(tmp, "wb") as handle:
        handle.write(body)
    os.replace(tmp, target)
    return target


# =====================================================================
# section 8: the motion signal, ego-compensated
# =====================================================================


def _sobel_mag(gray: Any) -> Any:
    import cv2

    gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
    return cv2.magnitude(gx, gy)


def motion_and_shift(g0: Any, g1: Any, *, margin_max: int = MARGIN_MAX_PX
                     ) -> tuple[float, float, float, float]:
    """One frame pair: `(residual, dx, dy, response)`. Section 8, CARRIED.

    **COMPENSATE, DO NOT GATE**, and the rules file's reason is the whole
    design: "The camera is on a panning head that tracks faces, so it slews
    CONSTANTLY -- gating on raw global shift dropped ~75% of clips AND ate every
    locomotion event (you walk across the room -> the head pans to follow ->
    huge global shift -> 'camera slew' -> dropped). So instead of GATING on the
    camera motion, COMPENSATE for it." A pure pan leaves residual ~0; a person
    walking while the camera pans to follow leaves a large residual.

    The steps, in order, and each one is load-bearing:

      1. `cv2.phaseCorrelate` estimates the global shift between the two grays
         and returns a RESPONSE with it. The response is not decoration -- see
         `EGOMOTION_MIN_CONF`.
      2. The second frame is warped by `-(dx, dy)` to cancel that shift.
      3. A margin of `min(20, max(|dx|, |dy|) + 2)` px is cropped off every
         edge, so the border the warp invented is never differenced.
      4. The residual is the mean absolute difference of the two SOBEL
         MAGNITUDES, which is the illumination-robust form (section 8,
         `sev_motion_metric = "gradient"`).

    The shift is returned unswallowed because the caller needs it for the slew
    guard, which is a decision about the CLIP and not about this pair.
    """
    import cv2
    import numpy as np

    a = np.asarray(g0, dtype=np.float32)
    b = np.asarray(g1, dtype=np.float32)
    (dx, dy), response = cv2.phaseCorrelate(a, b)
    h, w = a.shape[:2]
    matrix = np.float32([[1.0, 0.0, -dx], [0.0, 1.0, -dy]])
    warped = cv2.warpAffine(b, matrix, (w, h), flags=cv2.INTER_LINEAR,
                            borderMode=cv2.BORDER_REPLICATE)
    margin = min(int(margin_max), int(max(abs(dx), abs(dy))) + 2)
    margin = max(0, min(margin, min(h, w) // 2 - 1))
    if margin:
        a = a[margin:h - margin, margin:w - margin]
        warped = warped[margin:h - margin, margin:w - margin]
    residual = float(np.mean(np.abs(_sobel_mag(a) - _sobel_mag(warped))))
    return residual, float(dx), float(dy), float(response)


@dataclass
class MotionScore:
    """What a sequence of grays says, scored once. Section 8's "scored twice"
    is two calls of this -- one on the sliding window for the gate, one on the
    assembled clip for the record -- and never one number used for both."""

    motion: float = 0.0
    pairs: int = 0
    #: The max CONFIDENT global shift over the pairs, in gray pixels. This is
    #: the number the slew guard compares against `EGOMOTION_PX`.
    shift_px: float = 0.0
    #: The response `phaseCorrelate` gave the pair that set `shift_px`.
    shift_conf: float = 0.0
    #: The largest shift of ANY pair, confident or not. Logged beside the
    #: confident one because the gap between them IS the confidence floor's
    #: work, and a night where they are equal means the floor never bit.
    shift_px_raw: float = 0.0
    #: What the head pose says the content should have moved, over the same
    #: pairs, in gray pixels. Section 8's "the pose is the confidence check on
    #: the residual, not the gate".
    pose_shift_px: float = 0.0
    poses_used: int = 0

    def as_dict(self) -> dict[str, Any]:
        return {"motion": round(self.motion, 3), "pairs": self.pairs,
                "shift_px": round(self.shift_px, 2),
                "shift_conf": round(self.shift_conf, 4),
                "shift_px_raw": round(self.shift_px_raw, 2),
                "pose_shift_px": round(self.pose_shift_px, 2),
                "poses_used": self.poses_used}


def score_sequence(grays: list[tuple[float, Any]], *,
                   pose_px: Callable[[float, float], float | None] | None = None,
                   min_conf: float = EGOMOTION_MIN_CONF) -> MotionScore:
    """Score a list of `(wall_ts, gray)` -- the gate's window or the clip.

    The motion is the MEAN residual over the pairs (a clip is as active as its
    pairs are, not as its single busiest pair is); the shift is the MAX over
    them, because the slew guard asks "did the head slew at any point in this
    clip", which is a question about the worst pair.

    THE CONFIDENCE FLOOR, AND THE POSE AS THE SECOND WITNESS. A shift counts
    toward `shift_px` when `phaseCorrelate`'s response clears `min_conf` --
    carried verbatim from section 8, because counting the garbage large shifts
    a wave produces at response ~0.03 "dropped exactly the action-rich clips".
    The pose is the other direction: when the response is BELOW the floor but
    the head demonstrably slewed (the pose-predicted shift for that pair is
    itself past the guard), the shift is promoted and counted. That promotion
    can only fire when the body says the head moved, so it cannot re-open the
    failure the floor closed -- a wave has no head slew. It is **UNTESTED
    against a real head**: no pose reaches this box while the robot is asleep.
    """
    score = MotionScore()
    if len(grays) < 2:
        return score
    residuals: list[float] = []
    for (t0, g0), (t1, g1) in zip(grays, grays[1:], strict=False):
        residual, dx, dy, response = motion_and_shift(g0, g1)
        residuals.append(residual)
        shift = math.hypot(dx, dy)
        score.shift_px_raw = max(score.shift_px_raw, shift)
        predicted = None if pose_px is None else pose_px(t0, t1)
        if predicted is not None:
            score.poses_used += 1
            score.pose_shift_px = max(score.pose_shift_px, abs(predicted))
        confident = response >= min_conf or (
            predicted is not None and abs(predicted) >= EGOMOTION_PX)
        if confident and shift > score.shift_px:
            score.shift_px, score.shift_conf = shift, response
    score.pairs = len(residuals)
    score.motion = float(sum(residuals) / len(residuals))
    return score


# =====================================================================
# the rolling buffer -- section 15.4's missing organ
# =====================================================================


class ClipBuffer:
    """The last `buffer_s` of the world, at two rates and in two forms.

    JPEG BYTES AT `SAMPLE_HZ` AND GRAYS AT THE PULL RATE, and the asymmetry is
    the point: the model cannot see faster than 2 fps (results 42 A.1) and the
    motion signal wants every frame there is. Holding JPEGs at the pull rate
    would be 27.6 MB for the same window and would buy the clip nothing;
    holding decoded frames would be 697 MiB, which is why `Frame.image` is
    never what lands here.

    `bytes_held()` is the measurement, not the estimate: it adds the real
    payload lengths and the real array sizes, so the number in the results is
    the buffer's own accounting.

    EVICTION IS BY TIME AND THE SPAN IS CLAMPED (section 2, CARRIED): the span
    is never shorter than `preroll + postroll + one sample interval`, "so a
    live-edited `buffer_s` that's too small can't silently truncate the event
    ONSET pre-roll exists to capture". The clamp warns once and then holds.
    """

    def __init__(self, *, buffer_s: float = BUFFER_S, sample_hz: float = SAMPLE_HZ,
                 preroll_s: float = PREROLL_S, postroll_s: float = POSTROLL_S) -> None:
        self.sample_hz = float(sample_hz)
        self.sample_iv = 1.0 / float(sample_hz)
        need = float(preroll_s) + float(postroll_s) + self.sample_iv
        self.buffer_s = max(float(buffer_s), need)
        self.clamped = self.buffer_s > float(buffer_s)
        if self.clamped:
            log.warning("perception.sev: buffer_s %.1f is shorter than the clip it "
                        "must cut (%.1f); held at %.1f", buffer_s, need, self.buffer_s)
        self._jpegs: deque[tuple[float, bytes]] = deque()
        self._grays: deque[tuple[float, Any]] = deque()
        self._last_jpeg_at: float | None = None
        self.jpegs_kept = 0
        self.jpegs_skipped = 0
        self.grays_kept = 0

    # -- the tick's side -------------------------------------------------

    def push_gray(self, ts: float, gray: Any) -> None:
        self._grays.append((float(ts), gray))
        self.grays_kept += 1
        self._evict(ts)

    def push_jpeg(self, ts: float, payload: bytes | None) -> bool:
        """The 2 fps decimation, and it is a decision and not a coincidence.

        Returns whether the payload was kept. A frame offered inside the sample
        interval is dropped HERE rather than at encode time, which is what makes
        the memory table true: the buffer holds 2 Hz of JPEGs however fast the
        camera is pulled.
        """
        if payload is None:
            return False
        ts = float(ts)
        if self._last_jpeg_at is not None and (ts - self._last_jpeg_at) < self.sample_iv:
            self.jpegs_skipped += 1
            return False
        self._last_jpeg_at = ts
        self._jpegs.append((ts, payload))
        self.jpegs_kept += 1
        self._evict(ts)
        return True

    def _evict(self, now: float) -> None:
        cutoff = float(now) - self.buffer_s
        while self._jpegs and self._jpegs[0][0] < cutoff:
            self._jpegs.popleft()
        while self._grays and self._grays[0][0] < cutoff:
            self._grays.popleft()

    # -- the worker's side -----------------------------------------------

    def window(self, n: int = MOTION_WINDOW) -> list[tuple[float, Any]]:
        """The newest `n` grays, for the GATE's score."""
        if n <= 0 or not self._grays:
            return []
        return list(self._grays)[-n:]

    def slice_jpegs(self, t0: float, t1: float) -> list[tuple[float, bytes]]:
        return [(t, p) for t, p in self._jpegs if t0 <= t <= t1]

    def slice_grays(self, t0: float, t1: float) -> list[tuple[float, Any]]:
        return [(t, g) for t, g in self._grays if t0 <= t <= t1]

    # -- the measurement -------------------------------------------------

    def bytes_held(self) -> dict[str, int]:
        """What this buffer costs RIGHT NOW, counted rather than estimated."""
        jpeg = sum(len(p) for _, p in self._jpegs)
        gray = 0
        for _, g in self._grays:
            nbytes = getattr(g, "nbytes", None)
            gray += int(nbytes) if nbytes is not None else 0
        return {"jpeg_bytes": jpeg, "jpeg_frames": len(self._jpegs),
                "gray_bytes": gray, "gray_frames": len(self._grays),
                "total_bytes": jpeg + gray}

    def describe(self) -> dict[str, Any]:
        return {"buffer_s": round(self.buffer_s, 3), "sample_hz": self.sample_hz,
                "clamped": self.clamped, **self.bytes_held(),
                "counters": {"jpegs_kept": self.jpegs_kept,
                             "jpegs_skipped": self.jpegs_skipped,
                             "grays_kept": self.grays_kept}}


# =====================================================================
# section 9: novelty -- a TERM, not a verdict
# =====================================================================

_WORD = re.compile(r"[a-z0-9']+")


def tokens(text: str) -> frozenset[str]:
    return frozenset(_WORD.findall((text or "").lower()))


def jaccard(a: str, b: str) -> float:
    ta, tb = tokens(a), tokens(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


@dataclass
class NoveltyResult:
    novelty: float = 1.0
    similarity: float = 0.0
    prior: str | None = None
    prior_ts: float | None = None
    mode: str = "lexical"

    def as_dict(self) -> dict[str, Any]:
        return {"novelty": round(self.novelty, 4),
                "novelty_sim": round(self.similarity, 4),
                "novelty_prior": self.prior,
                "novelty_mode": self.mode}


class NoveltyRing:
    """Section 9, CARRIED, with one deliberate substitution and one flag.

    `novelty(text) = 1 - max over ring( similarity(text, prior) x
    0.5^((now - prior.ts) / decay) )`. "novelty 1.0 = nothing like it in recent
    memory; 0.0 = an exact recent repeat."

    THE SUBSTITUTION: the similarity is the LEXICAL Jaccard, which the old app
    carried as the fallback for when fastembed was absent. It is the primary
    here because `perception/pyproject.toml` declares `dependencies = []` on
    purpose -- "a dependency added there is installed into the LIVE brain's
    venv at its next start" -- and an ONNX embedder is not a thing this stage
    may drag into that venv. The seam is open: `similarity=` takes any
    `(a, b) -> float`, `mode` names which ran, and every row carries the mode,
    so the day an embedder is available in a venv this process may use, the
    swap is one argument and the rows say which scored which.

    DEDUP ON WRITE, CARRIED WHOLE (section 9): writing an event REWRITES the
    ring, collapsing any prior with Jaccard >= 0.6 into this fresh occurrence,
    "instead of appending raw occurrences -- which let a flood of idle-fidget
    repeats evict genuine events from the size-capped ring". A size-capped
    recency ring over a bursty stream is a memory of the last flood, not of
    what happened.

    THE EMPTY RING IS 1.0, AND THE TWO ORGANS DISAGREE ABOUT IT. Section 9 says
    an empty ring is maximally novel; `mind-faculties.md` section 23's gate
    says "blind != novel". Results 42 A.3 settled the contradiction by making
    section 23 the organ that mints and demoting this number to a TERM inside
    salience -- so the fail-open 1.0 here can no longer, by itself, cause the
    robot to ask Ryan a question. It is flagged on `describe()` all the same.
    """

    def __init__(self, *, size: int = RING_SIZE, decay_s: float = RING_DECAY_S,
                 similarity: Callable[[str, str], float] | None = None,
                 mode: str = "lexical") -> None:
        self.size = int(size)
        self.decay_s = float(decay_s)
        self._similarity = similarity or jaccard
        self.mode = mode
        self._ring: list[tuple[float, str]] = []      # (ts, text), oldest first
        self.scored = 0
        self.written = 0
        self.deduped = 0
        self.empty_ring_scores = 0

    def score(self, text: str, *, now: float,
              override: float | None = None) -> NoveltyResult:
        """The novelty of `text` against the ring, without writing it.

        `override` is section 9's reproducibility hook, CARRIED: the eval
        harness passes a precomputed novelty so a fixed corpus replays
        identically. "A stateful scorer that cannot be replayed cannot be
        tuned."
        """
        self.scored += 1
        if override is not None:
            return NoveltyResult(novelty=float(override), mode="override")
        if not self._ring:
            self.empty_ring_scores += 1
            return NoveltyResult(novelty=1.0, mode=self.mode)
        best = 0.0
        best_prior: tuple[float, str] | None = None
        for ts, prior in self._ring:
            age = max(0.0, float(now) - ts)
            decayed = self._similarity(text, prior) * (0.5 ** (age / self.decay_s))
            if decayed > best:
                best, best_prior = decayed, (ts, prior)
        return NoveltyResult(novelty=max(0.0, 1.0 - best), similarity=best,
                             prior=None if best_prior is None else best_prior[1],
                             prior_ts=None if best_prior is None else best_prior[0],
                             mode=self.mode)

    def write(self, text: str, *, now: float) -> None:
        kept = []
        for ts, prior in self._ring:
            if jaccard(text, prior) >= DEDUP_JACCARD:
                self.deduped += 1
                continue
            kept.append((ts, prior))
        kept.append((float(now), text))
        self._ring = kept[-self.size:]
        self.written += 1

    def __len__(self) -> int:
        return len(self._ring)

    def describe(self) -> dict[str, Any]:
        return {"size": self.size, "decay_s": self.decay_s, "mode": self.mode,
                "held": len(self._ring),
                "empty_ring_is": 1.0,
                "flag": ("section 9's empty ring is novelty 1.0; "
                         "mind-faculties section 23's gate says blind is not "
                         "novel. Results 42 A.3: section 23 is the organ that "
                         "mints, this number is a term in salience"),
                "counters": {"scored": self.scored, "written": self.written,
                             "deduped": self.deduped,
                             "empty_ring_scores": self.empty_ring_scores}}


# =====================================================================
# section 10: salience -- the blend, with every term returned
# =====================================================================


def salience(*, novelty: float, motion: float, vl_score: float | None,
             ring_held: int = 0, min_ring: int = NOVELTY_MIN_RING,
             w_novelty: float = W_NOVELTY, w_motion: float = W_MOTION,
             w_vl: float = W_VL, motion_ref: float = MOTION_REF,
             threshold: float = EMIT_THRESHOLD) -> dict[str, Any]:
    """Section 10's blend, CARRIED, with EVERY TERM RETURNED.

    `0.25*novelty + 0.15*min(motion/100, 1) + 0.60*vl_score`, emit at 0.3.

    Every component and the composition mode ride the answer because that is
    what made the old app's one production measurement possible at all
    (section 10: "EVERY term is returned and logged so the eval harness can
    re-measure each signal's AUC against a gold set"). `passed_floor` is
    computed and is NOT a gate -- section 10's bold sentence, carried: "Novelty's
    job is to DEDUP repeats, not to be the sole gate for an intrinsically-salient
    action", the bug that made lifting weights at motion 111 unable to emit.

    WHEN THE MODEL GIVES NO SCORE the vl term is dropped and the two remaining
    weights are renormalised, rather than substituting a zero or a half. A
    missing score is missing information, and both substitutes are a claim: 0
    says the model judged it trivial, 0.5 says it judged it average. The row
    says `vl_score: null` and `compose: "blend_no_vl"`, so the re-run on the
    first fifty clips can exclude them instead of averaging them in.

    AND `ring_held` IS WHAT KEEPS THE THRESHOLD FROM BEING VACUOUS AFTER A
    RESTART (`NOVELTY_MIN_RING`, results 42 A.3). An unpopulated ring scores
    everything 1.0, which is 0.25 of a 0.3 bar bought with no evidence at all;
    below `min_ring` entries the novelty term contributes ZERO. The returned
    `novelty` is UNCHANGED -- section 9's value, the one the row reports --
    and `novelty_term`, `novelty_gated` and `novelty_ring_held` say what it
    was worth, so the arithmetic on a row still adds up. The default is 0 on
    purpose: a caller that does not say how full the ring is gets the
    fail-closed answer, which is A.3's ruling.
    """
    motion_norm = min(max(float(motion), 0.0) / float(motion_ref), 1.0)
    gated = int(ring_held) < int(min_ring)
    novelty_term = 0.0 if gated else float(novelty)
    if vl_score is None:
        total_w = w_novelty + w_motion
        value = (w_novelty * novelty_term + w_motion * motion_norm) / total_w
        compose = "blend_no_vl"
    else:
        value = (w_novelty * novelty_term + w_motion * motion_norm
                 + w_vl * float(vl_score))
        compose = COMPOSE
    return {"salience": round(value, 4), "compose": compose,
            "novelty": round(novelty, 4), "motion": round(float(motion), 1),
            "novelty_term": round(novelty_term, 4), "novelty_gated": gated,
            "novelty_ring_held": int(ring_held),
            "novelty_min_ring": int(min_ring),
            "motion_norm": round(motion_norm, 4),
            "motion_metric": MOTION_METRIC,
            "vl_score": (None if vl_score is None else round(float(vl_score), 4)),
            "passed_floor": bool(novelty >= NOVELTY_FLOOR),
            "emitted": bool(value >= threshold)}


# =====================================================================
# section 15.6: the parse, and section 7's four filters
# =====================================================================

_THINK = re.compile(r"<think>.*?</think>|</?think>", re.IGNORECASE | re.DOTALL)
_DOING = re.compile(r"^\s*DOING\s*[:\-]\s*(.+?)\s*$", re.IGNORECASE | re.MULTILINE)
_EVENT = re.compile(r"^\s*EVENT\s*[:\-]\s*(.+?)\s*$", re.IGNORECASE | re.MULTILINE)
_SIG = re.compile(r"^\s*SIGNIFICANCE\s*[:\-]\s*([0-9]*\.?[0-9]+)", re.IGNORECASE | re.MULTILINE)
#: The same three keys ANYWHERE in a line, for the reply that wrapped them in
#: prose ("Here is my answer. DOING: ..."). Tried only after the line forms.
_DOING_LOOSE = re.compile(r"DOING\s*[:\-]\s*(.+?)(?:\n|$)", re.IGNORECASE)
_EVENT_LOOSE = re.compile(r"EVENT\s*[:\-]\s*(.+?)(?:\n|$)", re.IGNORECASE)
_SIG_LOOSE = re.compile(r"SIGNIFICANCE\s*[:\-]?\s*([0-9]*\.?[0-9]+)", re.IGNORECASE)

#: Section 7, filter 1. CARRY THE LESSON, NOT THE REGEX: "an open-vocabulary
#: model will not say NONE the way you asked; the sentinel value has to be
#: matched as language".
_NON_EVENT = re.compile(
    r"^\s*(none|n/a|nothing(\s+(changed|happened|really\s+\w+))?|"
    r"no\s+(real\s+)?change|no\s+significant|no\s+notable|"
    r"nothing\s+of\s+note)\b", re.IGNORECASE)

#: Section 7, filter 2. The prompt already says "Ignore camera motion" and the
#: model does it anyway -- the text backstop exists BECAUSE the instruction was
#: not sufficient.
_CAMERA_TALK = re.compile(
    r"\b(camera|the view|the frame|viewpoint|pans?|panning|tilts?|tilting|"
    r"zooms?|zooming|scrolls?|scrolling)\b", re.IGNORECASE)

#: Section 7, filter 3, AND ITS SUBJECT/OBJECT DISTINCTION, which is the whole
#: value of it: "a naive 'drop anything mentioning the robot' filter deletes
#: the most interesting events the robot will ever see" -- hands the robot a
#: mug, shows the robot a drawing. Only the robot (or "I") as the SUBJECT of a
#: motion verb is dropped.
_EGO_TALK = re.compile(
    r"\b(the\s+)?(robot|i)\b('s)?\s+(is\s+|am\s+|are\s+|was\s+|were\s+)?"
    r"(turn|mov|look|glanc|pan|tilt|rotat|shift|swivel|head|gaz)", re.IGNORECASE)

FILTER_NON_EVENT = "non_event"
FILTER_CAMERA = "camera_narration"
FILTER_EGO = "ego_narration"
FILTER_STATIC_ONSET = "static_onset"
FILTERS = (FILTER_NON_EVENT, FILTER_CAMERA, FILTER_EGO, FILTER_STATIC_ONSET)

#: TASK 106 PART D.1. THE SPLIT OF `FILTER_NON_EVENT` INTO ITS TWO REAL
#: CONDITIONS, AND IT IS THE HIGHEST-VALUE FIELD ON THE NEW ROW.
#:
#: `filter_event` below returns `FILTER_NON_EVENT` from two different `return`
#: statements and labels them identically. Over the 21.7 h epoch of
#: 2026-09-24/25 that one label held **3,925 describes, 71.8 % of every call
#: SEV made and 3.49 h of Tier A inference a day** (results 106 A.1.1), and
#: the two conditions point at opposite fixes:
#:
#:   `no_event_line`  the reply carried no EVENT line at all -- the model did
#:                    not answer in the shape the prompt asked for, or
#:                    `MAX_TOKENS` cut it off before the line. **The fix is
#:                    the prompt.** `form` and `finish_reason` on the same row
#:                    narrow it further: `form='prose'` is a reply that drifted
#:                    out of the three-line shape (and `parse_reply` leaves
#:                    `event=None` on that rung by construction, so `form` is
#:                    `lines` on 6,240 of 6,240 `sev_event` rows all-time --
#:                    the drift is INVISIBLE in today's record), and
#:                    `finish_reason='length'` is the 256-token ceiling.
#:   `model_none`     the model looked and said nothing had changed. The call
#:                    was well formed and the room was quiet. **The fix is the
#:                    trigger** -- results 106 B.1's levers -- and no prompt
#:                    change touches it.
#:
#: Results 106 B.1 closes with "which of the two `FILTER_NON_EVENT`
#: conditions is firing ... nobody can tell them apart", and every trigger
#: lever in its table is verdicted UNKNOWABLE for want of exactly this ratio.
NON_EVENT_NO_LINE = "no_event_line"
NON_EVENT_SAID_NONE = "model_none"
NON_EVENT_REASONS = (NON_EVENT_NO_LINE, NON_EVENT_SAID_NONE)

#: `result_class` for a describe that survived all four filters. Every other
#: value it takes is a member of `FILTERS`, so a count of `sev_call` rows per
#: class reconciles against `by_filter` with no translation table.
RESULT_EVENT = "event"

#: TASK 111 E.9. `result_class` for a motion fire the presence gate DECLINED,
#: and it is deliberately NOT a member of `FILTERS`.
#:
#: The four filters run on a reply, so every `FILTERS` value implies a describe
#: happened and is counted in `by_filter`, which the identity `described ==
#: events + filtered_all` sums. This class is the opposite: no clip, no engine
#: call, no reply, nothing to filter -- the row exists because the DECLINE has
#: to be as visible as every other outcome, and a decline that only moved a
#: counter would be invisible to the `result_class` query every reader of this
#: row already runs (results 106 D.6's own crosstab). Adding it to `FILTERS`
#: would put a non-describe into `by_filter` and break that identity, so it is
#: added to `RESULT_CLASSES` -- the enum the row is checked against -- and to
#: nothing else.
#:
#: WHAT IT COSTS A READER, stated because it is real: `describe_n` is `None` on
#: these rows, so D.3's reconciliation (`count(rows) == max(describe_n) -
#: min(describe_n) + 1`) is now over the rows with `describe_n IS NOT NULL`,
#: equivalently `result_class != 'filtered_absent'`. `call_ms`,
#: `prompt_tokens`, `completion_tokens`, `raw_chars`, `form`, `motion`,
#: `clip_frames` and `clip_bytes` are `None` too, and `None` is the answer: no
#: engine call was made. `gate_motion` IS set -- it is the number that would
#: have fired -- and so are `trigger`, `fire_at` and `at`.
RESULT_FILTERED_ABSENT = "filtered_absent"

RESULT_CLASSES = (RESULT_EVENT, RESULT_FILTERED_ABSENT, *FILTERS)

_DONNING = re.compile(r"\b(puts?\s+on|putting\s+on|dons?)\b\s+(.+)$", re.IGNORECASE)

# =====================================================================
# BRIEF 397: the DOING line's closed classes, at the boundary
# =====================================================================

#: What a DOING line IS, decided here before anything downstream reads it.
#: `activity` is the only class that becomes `room_now.doing.text`; the other
#: two publish an EMPTY text with their class, so the sustained state says
#: "nobody is doing anything" instead of keeping the last activity for 75 s,
#: and the mind's ledger (`mind/seen_activity.py`) refuses them by class
#: before its own text normalisation (396's), which is now the second line.
DOING_ACTIVITY = "activity"
DOING_NULL = "none"
DOING_NOT_ACTIVITY = "not_activity"
DOING_CLASSES = (DOING_ACTIVITY, DOING_NULL, DOING_NOT_ACTIVITY)

#: THE NULL CLASS: the prompt's literal `NONE`, and the few whole-field words
#: that mean the same. Matched on the WHOLE field only; a sentence that says
#: nothing happened in its own words is the mind's second line (`is_null`).
_DOING_NULL = re.compile(
    r"^[\s\"'(\[<*_]*(none|n/?a|nothing|null|nil|nobody|no one|unknown|empty)"
    r"[\s\"')\]>*_.!]*$", re.IGNORECASE)

#: THE CAMERA IS NOT AN ACTOR. Matched on `not_activity_words` (lowercased,
#: apostrophes dropped, everything else a space). A DOING whose SUBJECT is the
#: camera, the view, the frame, the lens or the robot itself, or that opens on
#: the camera's own motion or a static view, is not something a person did.
#: The object of a person's action is NOT matched: "looking at the camera",
#: "walks into the frame", "adjusting the camera", "holding a camera" and
#: "tilting head back" are activities (the live survey in brief 397's DONE).
#:
#: DECLARED TWICE ON PURPOSE, here and in `mind/seen_activity.py`, because
#: perception takes no dependency on the mind; `tests/rules/
#: test_397_doing_has_a_null_class.py` holds the two tuples equal.
NOT_ACTIVITY_PATTERNS: tuple[str, ...] = (
    #: The subject opens the field: "Camera pans slowly across a room",
    #: "The view shifts", "The frame shows a desk", "The robot looks left".
    r"^(the |a |my |this |our )?(robots? )?(camera|camera view|cameras view|view|"
    r"viewpoint|frame|lens|footage|robot)\b(?! (vacuum|vac|mower|toy|arm)\b)",
    #: The camera's motion with no subject at all: "Panning across a room".
    r"^(slowly |slow |a slow |gently )?(pan|pans|panning|panned)\b",
    #: A static view as the activity: "Recording a static view of a room",
    #: "A still view of the desk", "View of a dark room".
    r"^(recording|showing|filming|capturing) (a |the )?(static |still |fixed |wide )?"
    r"(view|shot|scene|image|footage)\b",
    r"^(a |the )?(static|still|fixed|wide|slow) (view|shot|image|frame)\b",
    #: The robot as "I", subject of its own motion (`_EGO_TALK`'s verbs).
    r"^i (am |was )?(turn|turning|move|moving|look|looking|glance|glancing|pan|"
    r"panning|tilt|tilting|rotate|rotating|shift|shifting|swivel|swiveling|scan|"
    r"scanning)\b",
)
_NOT_ACTIVITY = tuple(re.compile(p) for p in NOT_ACTIVITY_PATTERNS)
_NOT_ACTIVITY_WORD = re.compile(r"[a-z0-9]+")


def not_activity_words(text: Any) -> str:
    """The field's words, lowercased, apostrophes dropped ("robot's" is
    "robots"), one space between. The mind's copy is the same function."""
    raw = str(text or "").lower().replace("'", "").replace("\u2019", "")
    return " ".join(_NOT_ACTIVITY_WORD.findall(raw))


def is_not_activity(text: Any) -> bool:
    """BRIEF 397: is this DOING the camera, the view or the robot narrated as
    if it were something a person did?"""
    words = not_activity_words(text)
    return bool(words) and any(p.search(words) for p in _NOT_ACTIVITY)


def classify_doing(text: str | None) -> str | None:
    """BRIEF 397: the DOING field's class at the boundary, or None when the
    reply carried no DOING at all (no observation; the sustained state is
    left as it was, the pre-397 behaviour).

    An EMPTY field ("DOING:" with nothing after it) and the literal `NONE`
    are the null class; camera narration is `not_activity`; anything else is
    an activity.
    """
    if text is None:
        return None
    if not text.strip() or _DOING_NULL.match(text):
        return DOING_NULL
    if is_not_activity(text):
        return DOING_NOT_ACTIVITY
    return DOING_ACTIVITY


#: A key line captured as a value: `^DOING:\s*(.+?)$` lets `\s*` run past the
#: end of an EMPTY field and take the NEXT line ("DOING:\nEVENT: NONE" parsed
#: DOING as "EVENT: NONE"). A captured value that is itself a key line is the
#: empty field it really was.
_KEY_LINE = re.compile(r"^(DOING|EVENT|SIGNIFICANCE)\s*[:\-]", re.IGNORECASE)


def _field(match: re.Match[str] | None) -> str | None:
    if match is None:
        return None
    value = match.group(1).strip()
    return "" if _KEY_LINE.match(value) else value


@dataclass
class Reply:
    doing: str | None = None
    event: str | None = None
    vl_score: float | None = None
    #: How the three were found: `lines` (the asked-for form), `loose` (the
    #: keys inside prose), `prose` (no keys at all). On every row, because "the
    #: model stopped answering in the requested shape" is a thing that must be
    #: visible BEFORE the feed goes quiet -- the thinking trap's third
    #: occurrence looked like a dead feed, not like a parse error.
    form: str = "none"
    raw_chars: int = 0
    #: BRIEF 397: `classify_doing`'s answer. `doing` is the text ONLY for
    #: `DOING_ACTIVITY`; for the null class and camera narration it is None
    #: and this says which, so nothing downstream sees the refused words.
    doing_class: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {"doing": self.doing, "event": self.event,
                "vl_score": self.vl_score, "form": self.form,
                "raw_chars": self.raw_chars, "doing_class": self.doing_class}


def parse_reply(text: str) -> Reply:
    """Section 15.6, RE-DECIDED: three keys, parsed four ways down to prose.

    The `</think>` strip is section 4's belt-and-braces and it is kept because
    the belt failed twice: a reasoning model that ignores
    `enable_thinking: false` emits its reasoning in band, and the three keys
    are usually still in there after it.

    The ladder, in order, and each rung is a real reply shape:

      `lines`  the asked-for form -- the key at the start of a line.
      `loose`  the keys present but wrapped ("Sure! DOING: typing.").
      `prose`  no keys at all. The first sentence becomes `doing`, `event`
               stays None, and `vl_score` stays None. A prose reply is a
               sustained-state observation and nothing else; inventing an
               EVENT out of a sentence that was never asked to name one is how
               a narrator starts reporting the room's furniture as news.
    """
    raw = text or ""
    body = _THINK.sub(" ", raw).strip()
    doing = _DOING.search(body)
    event = _EVENT.search(body)
    sig = _SIG.search(body)
    form = "lines"
    if doing is None and event is None and sig is None:
        doing, event, sig = (_DOING_LOOSE.search(body), _EVENT_LOOSE.search(body),
                             _SIG_LOOSE.search(body))
        form = "loose"
    if doing is None and event is None and sig is None:
        sentence = re.split(r"(?<=[.!?])\s+", body.strip(), maxsplit=1)[0].strip()
        #: BRIEF 397: the prose rung's sentence is a DOING too, and is
        #: classified like one (camera narration arrives in prose as well).
        kind = classify_doing(sentence) if sentence else None
        return Reply(doing=(sentence if kind == DOING_ACTIVITY else None), event=None,
                     vl_score=None, form="prose" if sentence else "none",
                     raw_chars=len(raw), doing_class=kind)
    score: float | None = None
    if sig is not None:
        try:
            score = min(max(float(sig.group(1)), 0.0), 1.0)
        except ValueError:
            score = None
    text = _field(doing)
    kind = classify_doing(text)
    return Reply(doing=(text if kind == DOING_ACTIVITY else None),
                 event=_field(event) or None,
                 vl_score=score, form=form, raw_chars=len(raw), doing_class=kind)


def filter_event(event: str | None, doing: str | None
                 ) -> tuple[str | None, str | None, str | None]:
    """Section 7's four filters on the EVENT line, in order.

    `(text, dropped_by, why)`. TASK 106 PART D.1 ADDED THE THIRD VALUE and it
    is the only reason this signature changed: `FILTER_NON_EVENT` is returned
    from two different conditions -- no EVENT line at all, and an EVENT line
    that says "none" -- and they were labelled identically, so 71.8 % of every
    describe SEV makes landed in one bucket that cannot say whether the fix is
    the PROMPT or the TRIGGER (see `NON_EVENT_REASONS` above). `why` is
    `None` for every outcome except those two; it is not a second name for
    `dropped_by`.

    The fourth filter is the one worth reading twice -- the static onset. "You
    cannot put on what you're already wearing, so it's a static state
    mis-narrated as a transition." It costs at most the single genuine put-on
    that lands in the same clip as an already-on DOING, and section 7 accepts
    that cost in writing. The generalisation is the reusable half:
    **cross-check the transition against the state, since the same call
    produced both.**
    """
    if not event or not event.strip():
        return None, FILTER_NON_EVENT, NON_EVENT_NO_LINE
    text = event.strip()
    if _NON_EVENT.match(text):
        return None, FILTER_NON_EVENT, NON_EVENT_SAID_NONE
    if _CAMERA_TALK.search(text):
        return None, FILTER_CAMERA, None
    if _EGO_TALK.search(text):
        return None, FILTER_EGO, None
    donning = _DONNING.search(text)
    if donning is not None and doing:
        worn = tokens(donning.group(2))
        if worn and worn <= tokens(doing):
            return None, FILTER_STATIC_ONSET, None
    return text, None, None


# =====================================================================
# section 11: confirmation -- a state and a change are not one observation
# =====================================================================


@dataclass
class Confirmation:
    confirmed: bool = False
    via: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {"confirmed": self.confirmed, "confirm_via": self.via}


class Confirmer:
    """Section 11, CARRIED, and the split is the point.

    A BRIEF EVENT confirms by PERSISTENCE: a token-similar event (Jaccard >=
    0.5) offered again within `PERSIST_WINDOW_S` confirms it. Not by
    recurrence -- "**a quick drink never recurs**", and "a single
    recurrence-confirm is a sustained-state detector that structurally never
    confirms a one-shot event" (spike S4).

    A SUSTAINED STATE confirms by RECURRENCE: two distinct observations at
    least `CONFIRM_WINDOW_S` apart.

    `confirmed` is not `emitted` (section 11): a confirmed-but-trivial fidget
    and an emitted-but-unconfirmed event both exist, and both are on the row.

    The window is a function of the cadence and moves with it: at a ~6 s
    cooldown an 8 s window is "the next clip", which is exactly what section 11
    says it has to mean.
    """

    def __init__(self, *, persist_window_s: float = PERSIST_WINDOW_S,
                 ttl_s: float = CONFIRM_TTL_S,
                 jaccard_min: float = CONFIRM_JACCARD,
                 state_window_s: float = CONFIRM_WINDOW_S) -> None:
        self.persist_window_s = float(persist_window_s)
        self.ttl_s = float(ttl_s)
        self.jaccard_min = float(jaccard_min)
        self.state_window_s = float(state_window_s)
        self._pending: list[tuple[float, str]] = []
        self._states: dict[str, list[float]] = {}
        self.events_confirmed = 0
        self.states_confirmed = 0

    def offer_event(self, text: str, *, now: float) -> Confirmation:
        now = float(now)
        self._pending = [(ts, t) for ts, t in self._pending if now - ts <= self.ttl_s]
        for ts, prior in self._pending:
            if now - ts <= self.persist_window_s and jaccard(text, prior) >= self.jaccard_min:
                self.events_confirmed += 1
                self._pending.append((now, text))
                return Confirmation(confirmed=True, via="persistence")
        self._pending.append((now, text))
        return Confirmation()

    def offer_state(self, text: str, *, now: float) -> Confirmation:
        if not text:
            return Confirmation()
        now = float(now)
        key = " ".join(sorted(tokens(text)))
        seen = [t for t in self._states.get(key, []) if now - t <= self.ttl_s]
        confirmed = any(now - t >= self.state_window_s for t in seen)
        seen.append(now)
        self._states[key] = seen[-8:]
        if confirmed:
            self.states_confirmed += 1
            return Confirmation(confirmed=True, via="recurrence")
        return Confirmation()

    def describe(self) -> dict[str, Any]:
        return {"persist_window_s": self.persist_window_s, "ttl_s": self.ttl_s,
                "jaccard_min": self.jaccard_min,
                "state_window_s": self.state_window_s,
                "rule": ("a brief event confirms by PERSISTENCE (the same event "
                         "offered again inside the window), a sustained state by "
                         "RECURRENCE (two observations state_window_s apart); "
                         "section 11, and they may not share a rule"),
                "counters": {"events_confirmed": self.events_confirmed,
                             "states_confirmed": self.states_confirmed,
                             "pending": len(self._pending),
                             "states_held": len(self._states)}}


# =====================================================================
# the clip: JPEG bytes in, one mp4 at 2 fps out
# =====================================================================

#: Where the mux's scratch file goes. **tmpfs, never the NVMe**, and this is
#: not tidiness: CLAUDE.md records that a bulk write to this box's NVMe evicts
#: the engine's n-gram table from the page cache while it serves ("seven GiB of
#: cache in 43 s"). A clip is only ~200 KB, but one every six seconds all night
#: is a steady write to the device the engine reads its table from, for a file
#: whose whole life is the two hundred milliseconds between mux and read.
def default_scratch_dir() -> str:
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if runtime:
        return str(os.path.join(runtime, "hexapod"))
    return "/dev/shm"


def default_keyframe_dir() -> str:
    """Section 12's keyframes: still on tmpfs, under PERCEPTION's name.

    Tmpfs for the reason this docstring has always given -- "retention is 1800 s,
    so a keyframe that does not survive a restart was going to be pruned within
    the half hour anyway" -- and there is a second reason not to move these to
    the state directory the pause file just moved to: on gx10-1 that path is the
    ENGINE's NVMe, and a steady trickle of JPEG writes plus a directory listing
    per prune is a write stream on the device whose page cache holds the n-gram
    table. It is a trickle and not a bulk write, so it is named at its true size
    rather than as a hazard; the point is that it buys nothing, because these
    files are disposable by design.

    TASK 111 D.7: the subdirectory is `hexapod-perception` and no longer
    `hexapod`, which is the BRAIN's `RuntimeDirectory` and is deleted on every
    brain stop. Losing keyframes to that was harmless -- they are pruned by age
    anyway -- but they were in somebody else's directory, and the pause file
    beside them was not harmless at all.
    """
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if runtime:
        return str(os.path.join(runtime, PERCEPTION_RUNTIME_SUBDIR, "sev-keyframes"))
    return str(os.path.expanduser(f"{PERCEPTION_STATE_DIR}/sev-keyframes"))


@dataclass
class Clip:
    """The assembled clip, before it is a request."""

    frames: list[tuple[float, bytes]] = field(default_factory=list)
    fps: float = SAMPLE_HZ
    onset: float = 0.0
    end: float = 0.0
    mp4: bytes = b""
    width: int = 0
    height: int = 0
    mux_ms: float = 0.0

    @property
    def duration_s(self) -> float:
        return max(0.0, self.end - self.onset)

    @property
    def billed_frames(self) -> int:
        """What the engine will actually bill, by results 42 A.1's model:
        `int(duration * 2)` clamped up to `min_frames = 4`. On the row so the
        token count in the results is checkable against the clip that produced
        it rather than against an assumption."""
        return max(MIN_BILLED_FRAMES, int(self.duration_s * SAMPLE_HZ))

    def as_dict(self) -> dict[str, Any]:
        return {"frames": len(self.frames), "fps": self.fps,
                "duration_s": round(self.duration_s, 3),
                "billed_frames": self.billed_frames,
                "bytes": len(self.mp4), "wh": [self.width, self.height],
                "mux_ms": round(self.mux_ms, 3)}


def build_clip(frames: list[tuple[float, bytes]], *, fps: float = SAMPLE_HZ,
               max_edge: int = CLIP_MAX_EDGE, scratch_dir: str | None = None) -> Clip:
    """JPEG bytes -> one h264/mp4 at `fps`, through `cv2.VideoWriter`.

    THE FRAMES ARE ALREADY DECIMATED (`ClipBuffer.push_jpeg` keeps 2 Hz), so
    this does not sub-sample: sending faster than the model samples is upload
    and prefill spent on frames the processor discards, and the decimation
    belongs where the memory is spent, not here.

    The downscale to `max_edge` is the only place the clip's token cost is
    decided: results 42 A.1 measured 444 tokens per sampled frame at 1280x720.
    `max_edge` defaults to `CLIP_MAX_EDGE` (960 -- see the measurement recorded
    there) and is settable per call. Even dimensions are forced because h264
    requires them.

    A FILE, BRIEFLY, BECAUSE `cv2.VideoWriter` TAKES A PATH. It goes on tmpfs
    (see `default_scratch_dir`) and is unlinked in a `finally`. `bench/42/gx10-1/
    mkclip.py` built Part A's clips with exactly this fourcc, and those are the
    clips the engine answered, so the container form is the measured one.
    """
    import cv2
    import numpy as np

    clip = Clip(frames=list(frames), fps=float(fps))
    if not clip.frames:
        return clip
    clip.onset, clip.end = clip.frames[0][0], clip.frames[-1][0]
    if len(clip.frames) < MIN_CLIP_FRAMES:
        return clip
    t0 = time.perf_counter()
    decoded = []
    for _, payload in clip.frames:
        image = cv2.imdecode(np.frombuffer(payload, dtype=np.uint8), cv2.IMREAD_COLOR)
        if image is None:
            continue
        h, w = image.shape[:2]
        longest = max(h, w)
        if longest > max_edge:
            scale = max_edge / float(longest)
            image = cv2.resize(image, (max(2, round(w * scale)), max(2, round(h * scale))),
                               interpolation=cv2.INTER_AREA)
        h, w = image.shape[:2]
        if w % 2 or h % 2:                      # h264 needs even dimensions
            image = image[: h - (h % 2), : w - (w % 2)]
        decoded.append(image)
    if len(decoded) < MIN_CLIP_FRAMES:
        clip.frames = clip.frames[: len(decoded)]
        return clip
    clip.height, clip.width = decoded[0].shape[:2]
    directory = scratch_dir or default_scratch_dir()
    os.makedirs(directory, exist_ok=True)
    path = os.path.join(directory, f"sev-{secrets.token_hex(8)}.mp4")
    try:
        writer = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"mp4v"),
                                 float(fps), (clip.width, clip.height))
        try:
            for image in decoded:
                writer.write(image)
        finally:
            writer.release()
        with open(path, "rb") as handle:
            clip.mp4 = handle.read()
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass
    clip.mux_ms = (time.perf_counter() - t0) * 1000.0
    return clip


def clip_messages(mp4: bytes) -> list[dict[str, Any]]:
    """One `video_url` data-URI part and the prompt, in one message.

    The shape is `bench/42/gx10-1/probe.py:18`'s -- the request Part A actually
    measured -- and the whole clip goes in ONE request (section 2: "every frame
    goes in one message"). There is no system message: section 5's prompt is
    self-contained and the 2026-07-02 rewrite's lesson was that a producer
    prompt describing the robot's own situation spends tokens teaching the
    model something it cannot verify, and then the model narrates it.
    """
    url = "data:video/mp4;base64," + base64.b64encode(mp4).decode("ascii")
    return [{"role": "user", "content": [
        {"type": "video_url", "video_url": {"url": url}},
        {"type": "text", "text": PROMPT},
    ]}]


class DescribeAborted(Exception):
    """TASK 54 PART B.3: this describe's socket was shut down on purpose.

    IT IS NOT A FAILURE AND MUST NEVER BE COUNTED AS ONE. Results 54 A.3:
    `self.client.complete(...)` raises into the same `except Exception` as a
    real engine failure, and that handler sets `last_error`, increments
    `calls_failed` and drops with `"call_failed"` -- and `calls_failed` is on
    the `tick_summary` fault surface. Without this type, every abort would
    read as a broken engine, and the more successfully the feature worked the
    more broken the engine would look.
    """


class TierAClient:
    """One `POST /v1/chat/completions` with a video part. Stdlib only.

    `gist.TierBClient`'s body with three differences, each a decision:
    `temperature` 0.2 and `max_tokens` 256 are section 4's pair against the
    thinking trap; the tier is A, which is this box's own engine, because
    results 42 A.1 put Tier B at `max_model_len` 16384 on the box that also
    serves the TTS that results 33 A.3.6 measured the robot's mouth failing
    behind. `priority` is the same ambient 1 and is now honoured: the running
    engine's argv carries `--scheduling-policy priority`.
    """

    def __init__(self, url: str = "", key: str = "", model: str = "",
                 *, timeout_s: float = DEADLINE_S) -> None:
        self.url = url or _env("PERCEPTION_SEV_URL", "BRAIN_TIER_A_URL")
        self.key = key or _env("PERCEPTION_SEV_KEY", "BRAIN_TIER_A_KEY")
        self.model = model or _env("PERCEPTION_SEV_MODEL", "BRAIN_TIER_A_MODEL",
                                   default="tier-a")
        self.timeout_s = float(timeout_s)
        #: BRIEF 721: the store the console's sampling rows are read through
        #: (`sampling.request_fields`), set by the stage; None is the table.
        self.store: Any = None
        # -- TASK 54 PART B.3: THE CANCEL SEAM ---------------------------
        #: `conn` was a method local and nothing outside `complete()` could
        #: reach it (results 54 A.3: `grep -nE 'self\.conn|def abort|shutdown|
        #: SHUT_'` over this file returned nothing at all, and `close()` joins
        #: the worker for 2.0 s against a 25.0 s deadline, so a call in flight
        #: outlived it by up to 23 s). It is published here, under this lock,
        #: and cleared in the same `finally` that closes it.
        self._abort_lock = threading.Lock()
        self._conn: Any = None
        #: Identity of the call whose socket is currently published, and of
        #: the call an `abort()` was aimed at. Comparing the two is what makes
        #: "I shut this socket down" different from "the engine died", which
        #: is the single most important distinction in this file: without it
        #: every abort raises into the same `except` as a real failure, counts
        #: `calls_failed`, and trips the fault surface at `describe()`.
        self._token: object | None = None
        self._aborted_token: object | None = None
        #: Aborts attempted, and aborts that found no socket to shut down.
        self.aborts = 0
        self.aborts_missed = 0

    def abort(self) -> bool:
        """Shut the in-flight POST's socket down. Returns whether it hit one.

        `shutdown(SHUT_RDWR)` and not `close()`, because this runs on a
        different thread from the one inside `getresponse()`: `close()` would
        drop the file descriptor under the reader and the next `open` could
        hand the number back out, while `shutdown` leaves the descriptor alive
        and makes the read return. It is exactly the primitive
        `bench/50/gx10-1/partC/abortC5.py:174-183` used, so it is already
        proven on this box.

        The engine's side, results 54 A.4: TCP disconnect ->
        `with_cancellation` -> `AsyncLLM.abort` -> `finish_requests(
        FINISHED_ABORTED)` at the scheduler's STEP BOUNDARY. The forward pass
        already dispatched finishes, so a describe whose first chunk is
        executing still costs that step; only the second chunk and the decode
        are saved. And the engine records nothing: `log_requests` is off with
        no flag in the container's argv, and
        `vllm:request_success_total{finished_reason="abort"}` is never
        incremented because `AsyncLLM.abort` pops the output processor's state
        before telling the core. SEV's own row is the only record there is.
        """
        with self._abort_lock:
            conn = self._conn
            token = self._token
            if conn is None or token is None:
                self.aborts_missed += 1
                return False
            sock = getattr(conn, "sock", None)
            if sock is None:
                # The connection object exists but has not dialled yet. Mark
                # the call aborted anyway: `complete()` checks the token on
                # every failure, so a raise from the dial is attributed
                # correctly, and a call that goes on to succeed simply never
                # looks at it again.
                self._aborted_token = token
                self.aborts += 1
                return False
            self._aborted_token = token
            self.aborts += 1
        try:
            sock.shutdown(socketlib.SHUT_RDWR)
        except OSError:
            # Already closed, already reset, or the peer got there first --
            # all of which mean the same thing to the caller.
            return False
        return True

    def complete(self, messages: list[dict[str, Any]],
                 *, on_sent: Callable[[], None] | None = None
                 ) -> tuple[str, dict[str, Any], str | None]:
        """One POST. `(text, usage, finish_reason)`.

        TASK 106 PART D.1 ADDED THE THIRD VALUE. `_do` unpacks it
        tolerantly -- a two-value return still works and defaults
        `finish_reason` to `None` -- because the shared-type rule's other
        half is defaulting the new field for construction sites outside this
        tree: `bench/54/gx10-1/C/mutants54.py` wraps this method twice, and a
        client double in a bench script is not in any grep of `perception/`.

        `on_sent` fires the instant the body is out.

        It is SEND COMPLETION and it exists because results 54 A.4's
        three abort regimes are only distinguishable against it: an abort
        before the upload finishes costs nothing, one inside the admission
        window is deferred rather than lost, and one after admission costs a
        step. Timed from the POST's start those first two are the same number.
        """
        import http.client

        host, port, _ = _split_url(self.url)
        body = json.dumps({
            "model": self.model,
            "messages": messages,
            "priority": PRIORITY,
            "chat_template_kwargs": {"enable_thinking": False},
            "max_tokens": MAX_TOKENS,
            **_sampling.request_fields(_sampling.DESCRIBING, self.store),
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
            if on_sent is not None:
                on_sent()
            response = conn.getresponse()
            payload = response.read()
            if response.status != 200:
                raise RuntimeError(f"tier {TIER} returned HTTP {response.status}: "
                                   f"{payload[:200].decode('utf-8', 'replace')}")
        except Exception as exc:
            # THE BRANCH THE WHOLE ABORT PATH RESTS ON. An aborted
            # `complete()` raises an ordinary socket error, indistinguishable
            # by type from a dead engine; without this every abort would reach
            # `_do`'s `except`, count `calls_failed` and trip the fault
            # surface. The token says which call the abort was aimed at, so a
            # late abort cannot be charged to the next describe.
            with self._abort_lock:
                aborted = self._aborted_token is token
            if aborted:
                raise DescribeAborted(f"{type(exc).__name__}: {exc}") from exc
            raise
        finally:
            with self._abort_lock:
                if self._token is token:
                    self._conn, self._token = None, None
            conn.close()
        data = json.loads(payload)
        choice = data["choices"][0]
        message = choice["message"]
        text = (message.get("content") or "").strip()
        if not text:
            # The thinking trap's signature, third occurrence in one repo: the
            # model reasoned in band and the content is empty. Keep the
            # reasoning so the parse can still find the three keys in it, and
            # so a dead feed reads as a parse problem rather than as silence.
            text = (message.get("reasoning_content") or "").strip()
        # TASK 106 PART D.1: the third value is `finish_reason`, `gist.py`'s
        # shape (task 88 A) and for a sharper reason here. `MAX_TOKENS` is
        # 256 and the reply is DOING, then EVENT, then SIGNIFICANCE -- so a
        # truncation loses the EVENT line and lands in `no_event_line`,
        # indistinguishable from a model that answered in the wrong shape.
        # The engine's own word for why it stopped is the only thing that
        # tells those two apart, and it is returned rather than inferred from
        # `completion_tokens`.
        return text, dict(data.get("usage") or {}), choice.get("finish_reason")

    def describe(self) -> dict[str, Any]:
        return {"url": self.url, "model": self.model, "keyed": bool(self.key),
                "tier": TIER, "priority": PRIORITY, "max_tokens": MAX_TOKENS,
                "sampling": _sampling.request_fields(_sampling.DESCRIBING),
                "timeout_s": self.timeout_s,
                # TASK 54 B.3: the cancel seam, on the surface, so "SEV can be
                # aborted" is a readable fact and not a claim in a docstring.
                "abortable": True, "aborts": self.aborts,
                "aborts_missed": self.aborts_missed}


# =====================================================================
# section 12: the keyframe
# =====================================================================


def write_keyframe(frames: list[tuple[float, bytes]], *, event_id: str,
                   directory: str | None = None,
                   keep_s: float = KEYFRAME_KEEP_S,
                   now: float | None = None) -> str | None:
    """The MID frame of an emitted event, atomically, then prune by mtime.

    Section 12, CARRIED, including the part that is easy to drop: **retention is
    TIME, not count** -- "NOT a count cap, which evicts in ~2.4min under
    SEV-busy load, exactly when event-wakes fire". A count cap on a bursty
    producer is a retention window that shrinks precisely when the system is
    busiest, which is when the artefact is wanted.

    It never raises. Section 12: "a keyframe write must never raise into the
    emit path (the event still emits)". Both halves -- the write and the prune
    -- swallow their own failures and the caller gets `None`.

    The filename is the EVENT ID and not its `ts`. Section 6's own note says
    the old app used the ts "so a consumer can reconstruct the path from the
    record", and section 15.7 says the absent id is what forced that; with an
    id the record carries, the path is derivable and the float-formatting
    contract disappears.
    """
    if not frames:
        return None
    directory = directory or default_keyframe_dir()
    when = time.time() if now is None else float(now)
    path = os.path.join(directory, f"{event_id}.jpg")
    try:
        os.makedirs(directory, exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "wb") as handle:
            handle.write(frames[len(frames) // 2][1])
        os.replace(tmp, path)
    except OSError:
        log.warning("perception.sev: keyframe write failed", exc_info=True)
        return None
    try:
        for name in os.listdir(directory):
            if not name.endswith(".jpg"):
                continue
            candidate = os.path.join(directory, name)
            if when - os.path.getmtime(candidate) > keep_s:
                os.unlink(candidate)
    except OSError:
        log.warning("perception.sev: keyframe prune failed", exc_info=True)
    return path


# =====================================================================
# the record, and the stage that produces it
# =====================================================================


def _scene_reading(reply: Reply, result_class: str,
                   emitted: bool | None) -> dict[str, Any]:
    """BRIEF 781: the describe's answer as the collector's sidecar carries it."""
    return {"event": reply.event, "doing": reply.doing,
            "doing_class": reply.doing_class, "vl_score": reply.vl_score,
            "result_class": result_class, "emitted": emitted}


def _p50(xs: Any) -> float:
    """TASK 54 B.5. The median of a counter list, as a NUMBER, because the
    scalars-only dict at `describe()` drops anything else. Empty reads 0.0,
    which is the same convention `rates()` uses for a window with nothing in
    it -- and the count beside it (`onset_busy`) is what says whether the 0.0
    is a measurement or an absence."""
    ordered = sorted(xs)
    if not ordered:
        return 0.0
    return round(ordered[(len(ordered) - 1) // 2], 3)


@dataclass
class SevCounters:
    ticks: int = 0
    grays: int = 0
    #: The two rates section 15.9 insists are SEPARATE numbers.
    described: int = 0
    emitted: int = 0
    events: int = 0
    calls_failed: int = 0
    fires_motion: int = 0
    fires_lowmotion: int = 0
    #: TASK 47. One count per LOW-FIRE the presence gate refused, never per
    #: tick -- `row_keys.SEV_SKIPPED_LOWMOTION_ABSENT` carries the argument
    #: and `skipped_cooldown` is the cautionary sibling.
    skipped_lowmotion_absent: int = 0
    #: Low-fires taken because presence could not be read. Fail-open is
    #: silent by construction; this number is the only evidence of it.
    lowfire_failopen: int = 0
    #: TASK 111 E.9, and they are SEPARATE from the two above for the
    #: group-by-identity reason: one is the low-motion trigger's gate and one
    #: is the motion trigger's, they run against different intervals (25.0 s
    #: against `motionfire_absent_grace_s`), and pooling them would make
    #: either number a function of how the other's interval was set.
    #:
    #: `skipped_motion_absent` is ONE COUNT PER DECLINED FIRE and never one
    #: per tick: the decline stamps `_last_motionfire_skip_at` and the
    #: refractory above the gate reads it, so a room that goes on moving costs
    #: one count per `postroll_s + cooldown_s` exactly as a fire would. It is
    #: an UPPER bound on the fires avoided, not an exact one: a real fire's
    #: refractory also contains the describe's own wall time (p50 3,579 ms,
    #: results 106 D.2), which a decline never pays and cannot know. The
    #: saving itself is read from `described` falling, never from this.
    skipped_motion_absent: int = 0
    #: Motion fires taken because presence could not be read, the sibling of
    #: `lowfire_failopen` and for its exact reason: with the gate ON and the
    #: presence signal broken the motion path behaves as it did before the
    #: gate, so `skipped_motion_absent == 0` alone cannot tell "the room was
    #: occupied" from "the gate was inert all day". This number is the only
    #: thing that can.
    motionfire_failopen: int = 0
    clips_dropped: int = 0
    skipped_stale: int = 0
    skipped_cooldown: int = 0
    skipped_inflight: int = 0
    skipped_speech: int = 0
    yield_checks: int = 0
    yield_errors: int = 0
    filtered: int = 0
    silences: int = 0
    rows_written: int = 0
    rows_lost: int = 0
    # -- TASK 54 PART B ------------------------------------------------
    #: Clips not sent because Ryan had begun to speak, split by which of the
    #: two read points caught them. `held_assemble` is a clip never encoded;
    #: `held_send` is one encoded and thrown away. The sum is `sev_held`.
    held_assemble: int = 0
    held_send: int = 0
    #: Describes whose socket was shut down mid-flight, and the aborts that
    #: found nothing to shut down (the call had already returned).
    aborted: int = 0
    aborts_missed: int = 0
    #: An abort that raised something other than `DescribeAborted` anyway --
    #: the race where the socket error arrives before the token is set. It is
    #: counted so that "the branch never fires" is a number and not a belief.
    aborts_unattributed: int = 0
    #: The onset channel's own health, read-side. `onset_reads` counts every
    #: read at either point; `onset_busy` is how many said he was speaking.
    onset_reads: int = 0
    onset_busy: int = 0
    onset_errors: int = 0
    #: The watcher's reads, counted apart from the two gate reads. It polls at
    #: 20 Hz while a describe is in flight and at no rate at all otherwise, so
    #: pooling them would make `onset_busy / onset_reads` a function of how
    #: long describes take rather than of how often he speaks -- the
    #: group-by-identity rule, inside one counter.
    onset_watch_reads: int = 0
    #: PER EVENT, and per event is the brief's word: one entry per `sev_held`
    #: or `sev_aborted` row, never one per read, because the watcher takes
    #: hundreds of reads per turn and a median over those would be a median of
    #: the poll interval. Wall milliseconds from the FIRST VOICED FRAME to the
    #: read that acted. Bounded, like every other in-memory series here.
    onset_to_read_ms: deque[float] = field(
        default_factory=lambda: deque(maxlen=ONSET_LATENCY_MAX))
    # -- TASK 106 PART D ------------------------------------------------
    #: D.3, THE RECONCILIATION. `filtered` counts only the non-`non_event`
    #: filters (`_do` increments it under `if dropped_by != FILTER_NON_EVENT`),
    #: which is not what the name says to a reader: the identity is
    #:
    #:     described == events + filtered + filtered_non_event
    #:
    #: and results 106's "smaller things noticed" flags it as worth a line
    #: wherever these are read. `filtered_all` is that line as a NUMBER --
    #: every describe the four filters dropped, so `described == events +
    #: filtered_all` holds without the reader knowing which sibling excludes
    #: what. Both are published; neither is renamed, because renaming
    #: `filtered` would change a live counter's meaning for a spelling.
    filtered_all: int = 0
    #: D.4, the runtime pause. `paused_ticks` is ticks swallowed, `pauses` is
    #: EDGES (one per `sev_paused` row), `pause_errors` is the channel broken
    #: rather than a bench pausing, and `paused_disarmed` is the armed clip a
    #: pause threw away rather than fire stale on resume.
    paused_ticks: int = 0
    pauses: int = 0
    pause_errors: int = 0
    paused_disarmed: int = 0
    paused_s: float = 0.0
    by_drop: dict[str, int] = field(default_factory=lambda: dict.fromkeys(DROP_REASONS, 0))
    by_filter: dict[str, int] = field(default_factory=lambda: dict.fromkeys(FILTERS, 0))
    #: TASK 106 PART D.1. The two conditions behind `FILTER_NON_EVENT`, split.
    #: Their sum is `by_filter[FILTER_NON_EVENT]` and that identity is
    #: asserted, so a third condition added to `filter_event` without a name
    #: fails a test instead of silently rejoining the bucket.
    by_non_event: dict[str, int] = field(
        default_factory=lambda: dict.fromkeys(NON_EVENT_REASONS, 0))
    #: BRIEF 397: describes whose DOING was refused at the boundary, by class.
    #: Published as `doing_null` and `doing_not_activity`.
    doing_null: int = 0
    doing_not_activity: int = 0
    #: TASK 106 PART D.2. A BOUNDED DEQUE, and it was the only unbounded
    #: series in this dataclass -- `onset_to_read_ms` is
    #: `deque(maxlen=ONSET_LATENCY_MAX)` four fields up and says so in its own
    #: docstring ("Bounded, like every other in-memory series here"), which
    #: this one was not. Appended once per describe and, until Part D, never
    #: read or trimmed: ~5,500 floats after 21.7 h of uptime, trivial today
    #: and unbounded by construction in a process that runs for days. Now it
    #: is read, too -- `_p50` of it rides `describe()`, so the series that
    #: costs the memory answers a question.
    call_ms: deque[float] = field(
        default_factory=lambda: deque(maxlen=CALL_MS_MAX))


class SevStage:
    """One `Stage`, named `sev`. The trigger on the tick, the clip on a worker.

    THE TICK SIDE IS THREE THINGS: push a 160x90 gray, push the JPEG bytes at
    2 Hz, and score the newest `MOTION_WINDOW` grays for the gate. Everything
    with a decode, an encode, an HTTP call or a store write in it is either the
    worker's or is done on the tick thread by the tick thread's own rule
    (`gist.ROWS_MAX`: the worker never touches the store socket).

    THE SHAPE OF ONE DETECTION, END TO END:

      t          motion in the last 3 grays clears 8.0, or 25 s have passed
      t + 2.5 s  the post-roll is in the buffer; the clip is cut from
                 [t - 2.0, t + 2.5] and handed to the worker
      worker     < 2 frames -> dropped (an HTTP 400 otherwise, results 42 A.1)
                 confident shift >= 50 px -> dropped (section 8's slew guard)
                 else mux one mp4 at 2 fps, one request, parse, filter, score
      row        one `sev_event` per surviving EVENT, emitted or not

    `emitted` IS A FIELD AND NOT A FILTER (section 6, carried): sub-threshold
    events are written with `emitted: false`, because "a producer that writes
    only what it surfaces cannot be re-tuned afterwards" -- and the re-run of
    the salience method on the first fifty clips is owed against exactly these
    rows.

    IT NEVER ACTS. Section 1: "Always runs and writes log-only -- it never
    wakes the agent or moves a value." Every consumer is a row or the fold.
    """

    name = "sev"

    def __init__(self, faces: Any, *, client: TierAClient | None = None,
                 swallowed: Any = None,
                 pose: Any = None, persons: Any = None, store: Any = None,
                 clock: Callable[[], float] = time.monotonic,
                 wall: Callable[[], float] = time.time,
                 buffer: ClipBuffer | None = None,
                 ring: NoveltyRing | None = None,
                 confirmer: Confirmer | None = None,
                 motion_thresh: float = MOTION_THRESH,
                 lowmotion_interval_s: float = LOWMOTION_INTERVAL_S,
                 lowfire_needs_presence: bool = LOWFIRE_NEEDS_PRESENCE,
                 # TASK 111 E.9. 0.0 IS OFF, and it is the default: with it
                 # unset this stage behaves exactly as it does today, which is
                 # the only thing that makes a default safe to land while the
                 # decision is still Ryan's.
                 motionfire_absent_grace_s: float = MOTIONFIRE_ABSENT_GRACE_S,
                 cooldown_s: float = COOLDOWN_S,
                 egomotion_px: float = EGOMOTION_PX,
                 preroll_s: float = PREROLL_S, postroll_s: float = POSTROLL_S,
                 emit_threshold: float = EMIT_THRESHOLD,
                 keyframe_dir: str | None = None,
                 silent_after_s: float = SILENT_AFTER_S,
                 speech: Any = None, yield_to_speech: bool = True,
                 onset: Any = None, onset_enabled: bool = True,
                 onset_watch_s: float = ONSET_WATCH_S,
                 # TASK 106 PART D.4. Both default to the live behaviour: a
                 # reader of the real file, and RUNNING. `pause=` takes a
                 # double for the tests; `pause_enabled=False` is the way
                 # back to a stage that never looks at the file at all.
                 pause: Any = None, pause_enabled: bool = True,
                 start: bool = True, scenes: Any = None) -> None:
        #: TASK 113 B.7: injected, defaulting to a no-op, and passed to the
        #: readers this stage builds so the one recorder reaches them.
        self._swallowed = swallowed or no_swallow_recorder
        self.faces = faces
        self.pose = pose
        self.persons = persons
        #: BRIEF 781: `scenes_kept.ScenesKept`, or None. Offered each clip that
        #: went to the describer, from the worker, after the reply.
        self.scenes = scenes
        self.store = store
        self.client = client if client is not None else TierAClient()
        #: BRIEF 721: the client reads the console's sampling rows through it.
        if getattr(self.client, "store", None) is None:
            with contextlib.suppress(Exception):
                self.client.store = store
        self._clock = clock
        self._wall = wall
        self.buffer = buffer if buffer is not None else ClipBuffer(
            preroll_s=preroll_s, postroll_s=postroll_s)
        self.ring = ring if ring is not None else NoveltyRing()
        self.confirmer = confirmer if confirmer is not None else Confirmer()
        self.motion_thresh = float(motion_thresh)
        self.lowmotion_interval_s = float(lowmotion_interval_s)
        self.lowfire_needs_presence = bool(lowfire_needs_presence)
        # TASK 111 E.9. A non-number never reaches here (`tick._env_float`
        # answers the default and logs), but a caller can pass one, and a
        # stage that will not build is a camera that goes blind for a config
        # line -- `_env_float`'s own rule, applied on this side too. Anything
        # unusable, negative or zero is OFF.
        try:
            grace = float(motionfire_absent_grace_s)
        except (TypeError, ValueError):
            log.warning("perception.sev: motionfire_absent_grace_s=%r is not a "
                        "number; the motion presence gate is OFF",
                        motionfire_absent_grace_s)
            grace = 0.0
        self.motionfire_absent_grace_s = grace if grace > 0.0 else 0.0
        self.cooldown_s = float(cooldown_s)
        self.egomotion_px = float(egomotion_px)
        self.preroll_s = float(preroll_s)
        self.postroll_s = float(postroll_s)
        self.emit_threshold = float(emit_threshold)
        self.keyframe_dir = keyframe_dir or default_keyframe_dir()
        self.silent_after_s = float(silent_after_s)
        self.counters = SevCounters()
        #: The sustained state, section 6's `sev_current_doing`, rewritten
        #: every cycle that produced a DOING line. It is the fold onto
        #: `state.room_now`, and results 42 A.3 makes it the feed that
        #: `mind-faculties.md` section 23's ledger is re-pointed at.
        self.doing: dict[str, Any] | None = None
        self.last_event: dict[str, Any] | None = None
        self.last_drop: dict[str, Any] | None = None
        self.last_error: str | None = None
        self._started_at = float(self._wall())
        self._last_describe_at: float | None = None
        self._last_emit_at: float | None = None
        self._silent = False
        self._silent_reported_at = 0.0
        self._silent_since: float | None = None
        self._cv2: bool | None = None
        self._last_fire_at: float | None = None
        #: TASK 47, AND IT IS A SECOND TIMER ON PURPOSE. A refused low-fire
        #: must restart the low-motion interval without touching
        #: `_last_fire_at`, which is ALSO the cooldown's clock
        #: (`poll`, the `skipped_cooldown` branch): stamping that one would
        #: suppress MOTION fires for `cooldown_s` after every skip, and the
        #: motion path is the half of the trigger this change must not touch.
        #: RRRobot kept the two apart for the same reason and by the same
        #: means -- `last_low` beside `last_dispatch_t`
        #: (`sev_capture.py:113-116`).
        self._last_lowfire_skip_at: float | None = None
        #: TASK 111 E.9, AND IT IS A THIRD TIMER FOR TASK 47'S OWN REASON.
        #: A declined MOTION fire must start the refractory a taken one would
        #: have started -- otherwise the gate declines at the tick rate (8-15
        #: Hz) for as long as the room keeps moving, and writes a row for each
        #: -- without touching `_last_fire_at`, which is also the LOW-MOTION
        #: interval's base (`_lowfire_due`): stamping that one would let a
        #: declined motion fire postpone the low-fire, and the low-fire's own
        #: gate is the one part of task 47 this change must leave alone.
        self._last_motionfire_skip_at: float | None = None
        #: The tick's own presence stamp: the last `poll` at which the signal
        #: said somebody is in view. Read only by the low-fire gate.
        self._last_present_at: float | None = None
        self._first_tick_at: float | None = None
        self._presence_readable = True
        self._presence_why = PRESENCE_NO_PERSONS
        self._presence_n = 0
        self.last_lowfire_skip: dict[str, Any] | None = None
        #: TASK 111 E.9, `last_lowfire_skip`'s sibling and on `presence()` the
        #: same way: the last declined motion fire, so a health reader sees
        #: WHICH decline was last without joining the ledger.
        self.last_motionfire_skip: dict[str, Any] | None = None
        self._armed: tuple[float, str, MotionScore] | None = None
        # The yield, and it is `gist.SpeechProbe` itself rather than a second
        # copy of the question: results 33's rule is one rule, and two
        # spellings of "is a run speaking" is the fault CLAUDE.md names.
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
        # -- TASK 54 PART B: the speech-onset reader ---------------------
        #: A SECOND reader and not a second call to `SpeechProbe`, and the
        #: reasons are in `speech_onset`'s header. The short one: it asks a
        #: different question (has he BEGUN to speak, not is a run live) over
        #: a different channel (one tmpfs file, no round trip) from THREE
        #: threads, where `SpeechProbe` is tick-thread-only and mutates its
        #: counters with no lock. The old gate is not replaced; it still runs
        #: at assembly, because it catches the case this one cannot -- a turn
        #: already under way when SEV started.
        #: Floored, because a zero here is a spin loop on a thread that runs
        #: while the engine is busy. `tick._env_float` refuses a
        #: non-positive setting too; this is the constructor's own guard.
        self.onset_watch_s = max(0.005, float(onset_watch_s))
        self._onset_lock = threading.Lock()
        if onset is not None:
            self.onset: Any = onset
        elif onset_enabled:
            self.onset = OnsetReader(os.environ.get(ONSET_PATH_ENV) or None,
                                     swallowed=self._swallowed)
        else:
            self.onset = OnsetReader(enabled=False)
        # -- TASK 106 PART D.4: the runtime pause ------------------------
        if pause is not None:
            self.pause: Any = pause
        elif pause_enabled:
            self.pause = PauseReader(os.environ.get(PAUSE_PATH_ENV) or None,
                                     now=self._wall,
                                     swallowed=self._swallowed)
        else:
            self.pause = PauseReader(enabled=False)
        #: The last read, so `describe()` reports the state the tick saw
        #: rather than taking a fresh read of its own -- `onset_busy_now`'s
        #: rule, for its reason: a health call must not be able to change
        #: what the next clip sees.
        self._paused = False
        self._paused_since: float | None = None
        #: THE SILENCE CLOCK'S THIRD FLOOR. A deliberate pause is proof the
        #: tick ran and the stage chose not to call -- exactly what
        #: `_last_lowfire_skip_at` is, and `_check_silence` folds it in the
        #: same way. Without it a paused bench window would write a
        #: `sev_silent` row every 60 s about a detector working as ordered,
        #: which is how an instrument stops being read (task 47's lesson,
        #: quoted in `_check_silence`).
        self._last_pause_tick_at: float | None = None
        self._lock = threading.Lock()
        self._pending: dict[str, Any] | None = None
        self._in_flight = False
        self._rows: deque[dict[str, Any]] = deque()
        self._rows_lock = threading.Lock()
        self._event = threading.Event()
        self._stopping = False
        self._thread: threading.Thread | None = None
        #: TASK 54 PART B.3. THE THIRD THREAD, and it is a new one: until now
        #: this stage had exactly two, the tick's and the worker's. It watches
        #: the onset channel ONLY while a describe is in flight -- idle, it
        #: blocks on an Event and reads nothing -- so its cost is one ~9 us
        #: tmpfs read per `onset_watch_s` for the two or three seconds a
        #: describe lasts, and nothing at all the rest of the time.
        self._flight: dict[str, Any] | None = None
        self._flight_lock = threading.Lock()
        self._watch_wake = threading.Event()
        self._watcher: threading.Thread | None = None
        if start:
            self._thread = threading.Thread(target=self._run, name="perception-sev",
                                            daemon=True)
            self._thread.start()
            if getattr(self.onset, "enabled", True):
                self._watcher = threading.Thread(target=self._watch,
                                                 name="perception-sev-onset",
                                                 daemon=True)
                self._watcher.start()

    # ---- the tick ------------------------------------------------------

    def __call__(self, slot: FrameSlot) -> None:
        c = self.counters
        c.ticks += 1
        self._drain_rows()
        now = float(self._wall())
        # TASK 106 PART D.4. THE PAUSE IS READ BEFORE THE SILENCE CHECK and
        # before the gate, and it is read EVERY TICK -- that is the whole
        # difference from `PERCEPTION_SEV`, which is read once at process
        # start and costs a restart to change. The file read is ~9 us on
        # tmpfs (the onset channel's measured cost, same mechanism); the
        # gate below decodes a frame and scores three grays.
        paused = self._pause_tick(now)
        if not paused:
            self._check_silence(now)
        gray = self._gray(slot)
        if gray is None:
            c.skipped_stale += 1
            return
        c.grays += 1
        if self._first_tick_at is None:
            self._first_tick_at = now
        # TASK 47. STAMPED ON EVERY TICK THAT HAS A FRAME, and not at the
        # moment a low-fire falls due, because the gate asks "how long has
        # the room been empty" and a stamp that stopped advancing during the
        # 8.5 s of post-roll and cooldown after every fire would answer that
        # question with a number manufactured by the detector's own
        # refractory -- which fails CLOSED, and the failure a closed gate
        # produces is the robot going blind with a person present.
        self._note_presence(now)
        self.buffer.push_gray(now, gray)
        payload = getattr(slot.frame, "payload", None) if slot.frame is not None else None
        self.buffer.push_jpeg(now, payload)
        # TASK 106 PART D.4. THE PAUSE RETURNS HERE AND NOT FIVE LINES
        # EARLIER, and the placement is the design: the buffer goes on
        # filling, so the first clip after a resume has its full 2.0 s of
        # pre-roll instead of a pre-roll of nothing. What is skipped is
        # everything from the gate down -- no fire, no assemble, no encode,
        # no engine call. `_note_presence` also goes on running, so the
        # low-fire's "how long has the room been empty" clock is not
        # manufactured by the pause (task 47's failure mode, from the other
        # side).
        if paused:
            c.paused_ticks += 1
            if self._armed is not None:
                # An armed clip is thrown away rather than fired stale on
                # resume. Ryan's rule: "a scene described a minute after it
                # happened is a worse row than no row" (`_hold`).
                self._armed = None
                c.paused_disarmed += 1
            return
        # The post-roll: a clip that has fired is waiting for the world to
        # finish happening. Section 15.3's whole finding is that the trigger
        # fires AFTER the onset, so the cut spans both sides of it.
        if self._armed is not None:
            fire_at, _, _ = self._armed
            if now >= fire_at + self.postroll_s:
                self._assemble(now)
            return
        # TASK 111 E.9. THE REFRACTORY READS THE DECLINE STAMP TOO, and
        # `_last_motionfire_skip_at` is `None` unless the motion presence gate
        # is ON and has declined, so with the knob at its 0.0 default this is
        # the identical comparison it was.
        #
        # IT IS NOT AN EXTRA RULE, IT IS THE SAME ONE. A taken fire is followed
        # by `postroll_s` of arming and then `cooldown_s`, so the trigger
        # cannot re-ask for ~8.5 s. A DECLINED fire arms nothing, so without
        # this the gate would be re-asked and re-declined on every tick the
        # room went on moving -- 8 to 15 a second, each writing a `sev_call`
        # row -- and `skipped_motion_absent` would count ticks, which is
        # exactly the unusable quantity `skipped_cooldown` is (17,605, results
        # 42 Part D). `_lowfire_due` solves the same problem the same way.
        cool_base = self._last_fire_at
        skip_at = self._last_motionfire_skip_at
        if skip_at is not None and (cool_base is None
                                    or skip_at + self.postroll_s > cool_base):
            # The decline's refractory is `postroll_s + cooldown_s`, a taken
            # fire's whole refractory, so one count is one fire that would have
            # happened. Written as an offset on the same base rather than as a
            # second comparison, so there is one cooldown test in this method.
            cool_base = skip_at + self.postroll_s
        if cool_base is not None and (now - cool_base) < self.cooldown_s:
            c.skipped_cooldown += 1
            return
        window = self.buffer.window(MOTION_WINDOW)
        gate = score_sequence(window, pose_px=self._pose_px)
        if gate.motion >= self.motion_thresh:
            # THE MOTION PATH IS NOT GATED, and that is what makes the
            # presence gate safe rather than merely cheap. Presence LAGS a
            # person walking in -- `persons.MINT_FRAMES` 8 consistent hits
            # inside `MINT_WINDOW_S` 5 s before the room model admits an
            # entity at all (`people.py:1418-1421`) -- and a person walking
            # in is motion. So the arrival fires this branch while
            # `n_present` is still 0, and `_last_fire_at` restarts the
            # low-motion interval from it: **the first motion fire when
            # somebody returns is what resumes the low-fire.**
            #
            # TASK 111 E.9 QUALIFIES THAT PARAGRAPH AND DOES NOT DELETE IT.
            # With `motionfire_absent_grace_s` at its 0.0 default the branch is
            # ungated exactly as described above. With the knob SET, an arrival
            # into a room empty for longer than the grace window has its first
            # motion declined until `people` mints the entity -- the cost
            # `_motionfire_allowed`'s docstring names as unmeasured -- and the
            # low-fire then resumes off `_last_present_at` rather than off this
            # branch's `_last_fire_at`, because the presence stamp advances on
            # the tick whether or not anything fired (`_note_presence`).
            #
            # THE `> 0.0` IS AT THE CALL SITE AS WELL AS INSIDE THE GATE, AND
            # THAT IS NOT A SECOND RULE. `_motionfire_allowed` answers
            # `gate_off` when the knob is 0 because `presence()` must be able to
            # ask it unconditionally (exactly as `_lowfire_allowed` answers
            # `gate_off` for a health reader); this line means the TICK does not
            # ask at all, which is what makes "with the knob OFF nothing
            # changed" an assertion a test can TAKE rather than a sentence in a
            # docstring. Task 106 D.4's paused arm is the precedent: the strong
            # form of "checked before the gate" is the gate function never being
            # called, and inferring it from a counter that did not move is the
            # weak form that a gate which ran and discarded its answer passes.
            if self.motionfire_absent_grace_s > 0.0:
                allowed, why, absent_s = self._motionfire_allowed(now)
            else:
                allowed, why, absent_s = True, LOWFIRE_GATE_OFF, None
            if not allowed:
                c.skipped_motion_absent += 1
                self._last_motionfire_skip_at = now
                self.last_motionfire_skip = {
                    "at": _iso(now), "why": why,
                    "absent_s": None if absent_s is None else round(absent_s, 3),
                    "grace_s": self.motionfire_absent_grace_s,
                    "n_present": self._presence_n,
                    "source": self._presence_why,
                    "gate_motion": round(gate.motion, 3),
                }
                # THE DECLINE IS A ROW, not only a counter. `sev_call`'s whole
                # reason for existing (task 106 D.1) is that an outcome with no
                # row is an outcome no reader can find: a filtered describe was
                # 76 % of SEV's engine calls and left no trace. A decline is
                # the same shape one step earlier, and it is the outcome this
                # knob is judged by, so it carries `result_class =
                # 'filtered_absent'` on the row every other class is on.
                self._queue_row(self._call_row(
                    event_id="sev_" + secrets.token_hex(6), describe_n=None,
                    at=now, result_class=RESULT_FILTERED_ABSENT,
                    non_event_reason=None, reply=None, usage={},
                    finish_reason=None, call_ms=None, started=None,
                    trigger=TRIGGER_MOTION, fire_at=now, gate=gate, score=None,
                    clip=None, emitted=None, event_chars=None))
                return
            if why == LOWFIRE_FAILOPEN:
                c.motionfire_failopen += 1
            trigger = TRIGGER_MOTION
            c.fires_motion += 1
        elif self._lowfire_due(now):
            allowed, why, absent_s = self._lowfire_allowed(now)
            if not allowed:
                c.skipped_lowmotion_absent += 1
                self._last_lowfire_skip_at = now
                self.last_lowfire_skip = {
                    "at": _iso(now), "why": why,
                    "absent_s": None if absent_s is None else round(absent_s, 3),
                    "n_present": self._presence_n,
                    "source": self._presence_why,
                }
                # TASK 153 B: THE OTHER HALF OF 111 E.9's RULING, and the
                # branch that was left behind by it.
                #
                # The motion decline above has written a `filtered_absent` row
                # since 111 E.9; THIS decline -- the low-motion trigger's,
                # presence-gated since task 47, four years of robot-time
                # earlier -- incremented a counter, set `last_lowfire_skip` and
                # returned. Both of those are LIVE surfaces and both are kept:
                # `presence()["last_skip"]` and
                # `describe()["health"][skipped_lowmotion_absent]` are read by
                # `/health` and by tests, and this row is beside them, not
                # instead of them.
                #
                # WHY A ROW AS WELL AS A COUNTER, in one line, because the
                # argument is already made at `_call_row` and at :2655: a
                # counter is a number since the process started and a
                # `last_*` field is the MOST RECENT one only. Neither can
                # answer "why did `sev_call` stop between 18:23 and 18:59" --
                # the question `docs/results/130-phase-a-arming.md`:1813 names
                # this exact site for -- because a monotonic counter has no
                # timestamps in it and a single sticky dict has one. The rows
                # do, and they are the same rows every other outcome class is
                # on, so one query over `result_class` answers it for all of
                # them.
                #
                # THE TRIGGER IS `TRIGGER_LOWMOTION`, AND THAT IS A DECISION.
                # The motion decline writes `TRIGGER_MOTION`; the symmetric
                # reading of "write what the motion decline writes" would be
                # to copy that value, and it would make the row LIE. Three
                # reasons, and the first is sufficient:
                #
                #   1. This branch is the `elif` to `gate.motion >=
                #      self.motion_thresh`, so `gate.motion < motion_thresh`
                #      is the CONDITION for being here. A row stamped
                #      `trigger='motion'` would assert a motion fire while
                #      carrying, in its own `gate_motion` field, the
                #      measurement that there was no motion fire to make.
                #   2. The fire this declined would have been a low-motion
                #      fire: eight lines below, the allowed path of this same
                #      branch sets `trigger = TRIGGER_LOWMOTION`. The decline
                #      is the same fire, not taken.
                #   3. The two declines come from DIFFERENT GATES behind
                #      DIFFERENT KNOBS -- `motionfire_absent_grace_s` (0.0,
                #      off by default) against `lowfire_needs_presence` (True)
                #      with the interval `lowmotion_interval_s` -- and they
                #      have different counters. `trigger` is the only field on
                #      the row that separates them, so collapsing both onto
                #      `motion` would make "which gate declined this, and
                #      therefore which knob moved it" unrecoverable from the
                #      ledger, which is the one thing the row is for.
                #
                # `gate` IS passed and everything else is `None`, exactly as
                # the motion decline does it: `gate_motion` is the number the
                # trigger compared and the reason the row exists, and a
                # declined fire made no engine call, so `describe_n`, `reply`,
                # `clip`, `score`, `call_ms`, `started`, `finish_reason` and
                # `event_chars` are `None` -- not zero, which would read as a
                # call that returned nothing (`_call_row`'s own docstring).
                self._queue_row(self._call_row(
                    event_id="sev_" + secrets.token_hex(6), describe_n=None,
                    at=now, result_class=RESULT_FILTERED_ABSENT,
                    non_event_reason=None, reply=None, usage={},
                    finish_reason=None, call_ms=None, started=None,
                    trigger=TRIGGER_LOWMOTION, fire_at=now, gate=gate,
                    score=None, clip=None, emitted=None, event_chars=None))
                return
            if why == LOWFIRE_FAILOPEN:
                c.lowfire_failopen += 1
            trigger = TRIGGER_LOWMOTION
            c.fires_lowmotion += 1
        else:
            return
        self._armed = (now, trigger, gate)

    # ---- task 106 D.4: the runtime pause --------------------------------

    def _pause_tick(self, now: float) -> bool:
        """One read of the pause file, and the two edge rows. Never raises.

        THE TICK STAMP IS TAKEN WHETHER OR NOT THE STATE CHANGED, because
        `_check_silence` reads it as a floor: the pause has to keep saying
        "the tick ran and I chose not to call", exactly as a low-fire skip
        does, or the first `_check_silence` after a long pause writes a
        `sev_silent` row about a detector that was working as ordered.

        THE ROWS ARE PER EDGE. A row per paused tick would be 15 a second.
        The pair is what a reader of a bench window needs: `sev_paused` says
        a window was quiet on purpose and until when, `sev_resumed` says how
        long it lasted and how many ticks it swallowed. Without them,
        `described` flat across a window is indistinguishable from a dead
        detector -- `sev-detector.md` 15.9's silent death, which is the one
        fault this stage was built knowing about.

        THE ROW'S `why` IS THE CALLER'S, AND ONLY THE CALLER'S (task 106
        D.4, found by driving the live detector at 08:23:10.810Z). It used
        to be this module's own rationale for the channel, a long constant
        that shadowed the bench's `why="106 D publish drive"` one level down
        at `pause.why`, so the field a reader names to ask "what was this
        window for?" answered with something no caller had said -- and a
        bench that pauses with a reason could not label its own window,
        which is most of what a `why` is for. The rationale is NOT used as a
        fallback: a constant standing in for a caller's intent is exactly
        the shape being fixed (`intent_call.gate`, the same night), and a
        reader cannot tell a stand-in from a statement. It keeps its own
        key, `channel_why`, where it is unmistakably the module's; `why` is
        `None` when the caller gave none, and `None` is an answer.
        """
        c = self.counters
        try:
            state = self.pause.read()
        except Exception:  # noqa: BLE001 -- a pause read never costs a tick
            c.pause_errors += 1
            log.warning("perception.sev: pause read failed", exc_info=True)
            self._paused = False
            return False
        if state.reason in PAUSE_ERROR_REASONS:
            c.pause_errors += 1
        paused = bool(state.paused)
        if paused and not self._paused:
            c.pauses += 1
            self._paused_since = now
            self._queue_row({
                "event": SEV_PAUSED,
                "at": _iso(now),
                "pause": state.as_row(),
                "describes": c.described,
                "events": c.events,
                "emits": c.emitted,
                # THE CALLER'S TWO VALUES, at the top level where a reader of
                # the row names them. `for_s` is the ask and `None` means
                # unbounded by its writer (the channel's own ceiling applies,
                # and `pause.until_wall` is where it lands either way).
                "why": state.why,
                "for_s": state.for_s,
                "channel_why": PAUSE_CHANNEL_WHY,
            })
        elif self._paused and not paused:
            since = self._paused_since
            held = 0.0 if since is None else max(0.0, now - since)
            c.paused_s += held
            self._paused_since = None
            self._queue_row({
                "event": SEV_RESUMED,
                "at": _iso(now),
                "paused_s": round(held, 3),
                "reason": state.reason,
                "paused_ticks": c.paused_ticks,
                "paused_disarmed": c.paused_disarmed,
                "describes": c.described,
            })
        self._paused = paused
        if paused:
            self._last_pause_tick_at = now
        return paused

    def paused(self) -> bool:
        """What the LAST tick read, never a fresh read. `onset_busy_now`'s
        rule: a health call must not change what the next clip sees."""
        return self._paused

    # ---- task 47: the presence gate on the low-motion fire --------------

    def _note_presence(self, now: float) -> None:
        """One presence read per tick, onto `_last_present_at`.

        `_presence_readable` is STICKY UNTIL THE NEXT READ and not latched:
        a signal that comes back answers the next tick, and a signal that
        stops answering leaves the gate open (see `_lowfire_allowed`).
        """
        n, why = self._presence()
        self._presence_why = why
        if n is None:
            self._presence_readable = False
            return
        self._presence_readable = True
        self._presence_n = n
        if n > 0:
            self._last_present_at = now

    def _presence(self) -> tuple[int | None, str]:
        """`room_now.n_present`, live, one stage before `room` publishes it.

        `None` means UNREADABLE, which is not the same as zero and must never
        be collapsed into it -- that collapse is the whole risk this gate
        carries, and `residents.present_now` makes the same choice at the
        brain's seam ("an unreadable row is `present`",
        `brain/mind_loop/residents.py:127-130`).

        `PRESENCE_SOURCE_IS` names the signal and says why it is the same one
        every other consumer reads. The fallback rung is `snapshot()`, which
        is what `gist._room_active` and this stage's own `_actor` call, so a
        `persons` double carrying only `snapshot` still gates correctly -- and
        both rungs return `Occupancy.n_present`, never a second number.
        """
        persons = self.persons
        if persons is None:
            return None, PRESENCE_NO_PERSONS
        direct = getattr(persons, "n_present", None)
        if callable(direct):
            try:
                return int(direct()), PRESENCE_OCCUPANCY
            except Exception:  # noqa: BLE001 -- presence never costs a tick
                return None, PRESENCE_UNREADABLE
        snapshot = getattr(persons, "snapshot", None)
        if not callable(snapshot):
            return None, PRESENCE_NO_PERSONS
        try:
            value = snapshot(self._clock()).get("n_present")
        except Exception:  # noqa: BLE001
            return None, PRESENCE_UNREADABLE
        if value is None:
            return None, PRESENCE_UNREADABLE
        try:
            return int(value), PRESENCE_SNAPSHOT
        except (TypeError, ValueError):
            return None, PRESENCE_UNREADABLE

    def _lowfire_due(self, now: float) -> bool:
        """Has a low-motion interval elapsed since the last fire OR skip?

        A skip advances the interval, so an empty room costs ONE presence
        read and ONE count per `lowmotion_interval_s` -- not one per tick.
        That is the difference between this counter and `skipped_cooldown`,
        which results 42 Part D found at 17,605 and unusable.
        """
        base = self._last_fire_at
        skip = self._last_lowfire_skip_at
        if skip is not None and (base is None or skip > base):
            base = skip
        return base is None or (now - base) >= self.lowmotion_interval_s

    def _presence_verdict(self, now: float, *, enabled: bool,
                          window_s: float) -> tuple[bool, str, float | None]:
        """TASK 111 E.9: THE ONE MECHANISM BOTH PRESENCE GATES ARE.

        This is `_lowfire_allowed`'s body, unchanged, with the two things that
        differ between the two triggers lifted into arguments: whether the gate
        is on, and the interval `absent_s` is measured against. Extracted
        rather than copied, because two implementations of "has the room been
        empty for longer than X" is how they drift -- and drift here is
        silent, since a gate that answers the wrong verdict looks exactly like
        a quiet room.

        `_lowfire_allowed` keeps its name, its signature and its docstring;
        every existing caller, test and `presence()` field is untouched.
        """
        if not enabled:
            return True, LOWFIRE_GATE_OFF, None
        if not self._presence_readable:
            return True, LOWFIRE_FAILOPEN, None
        since = self._last_present_at
        if since is None:
            since = self._first_tick_at
        if since is None:
            return True, LOWFIRE_FAILOPEN, None
        absent_s = now - since
        if absent_s >= window_s:
            return False, LOWFIRE_ABSENT, absent_s
        return True, LOWFIRE_PRESENT, absent_s

    def _motionfire_allowed(self, now: float) -> tuple[bool, str, float | None]:
        """TASK 111 E.9. The MOTION trigger's presence gate, OFF by default.

        FAIL OPEN, and the same four verdicts as `_lowfire_allowed`, off the
        same `_presence_verdict`. The only difference is the interval: this one
        measures the absence against `motionfire_absent_grace_s`, the GRACE
        WINDOW, where the low-fire measures it against its own 25.0 s fire
        interval.

        WHY A GRACE WINDOW AT ALL. `MOTIONFIRE_ABSENT_GRACE_S` carries the
        measurement in full; in one line: of the 22 events the empty room
        produced in the 7.5 h after the 2026-09-25T18:23:33.256Z leave, 21 fall
        inside seventeen minutes of that leave and exactly one is later, at
        23:16:30.936Z, so a bare gate and a gate with a seventeen-minute grace
        save the same 59.5 minutes of Tier A and the grace keeps 21 of the 22
        events. The single 23:16:30.936Z event is the known cost.

        THE UNMEASURED COST IS AN ARRIVAL. Presence lags: `people.MINT_FRAMES`
        8 consistent hits inside `MINT_WINDOW_S` 5 s before the room model
        admits anybody, and `_last_present_at` only advances once it has. With
        the gate ON, a person walking into a long-empty room has their first
        motion declined until the mint lands -- and today that doorway clip is
        exactly what the ungated motion path catches. The gate NEVER LATCHES,
        so the recovery is automatic and bounded by the mint, not by the grace
        window: the moment `n_present > 0` the stamp advances, `absent_s` falls
        to zero and the very next motion fires. That is the fourth state the
        tests drive explicitly.

        OFF IS 0.0. The knob and the gate are one value, so "on" cannot exist
        without a window, and the default is the behaviour that runs today.
        """
        return self._presence_verdict(
            now, enabled=self.motionfire_absent_grace_s > 0.0,
            window_s=self.motionfire_absent_grace_s)

    def _lowfire_allowed(self, now: float) -> tuple[bool, str, float | None]:
        """FAIL OPEN. The only case that refuses a low-fire is a presence
        signal that was READ and said the room has been empty for at least
        one whole `lowmotion_interval_s`.

        THE ABSENCE IS A DURATION, NOT AN INSTANT, and the duration is the
        fire interval itself because that is the brief's own rule: "a person
        absent for longer than the fire interval means no low-fire". Two
        things follow, and they are the answer to "does this starve a person
        who simply sits still":

          * the room model already holds a still person for
            `IN_VIEW_GRACE_S` 4.0 s past their last sighting
            (`people.py:287-290`), so a face lost for a moment is still
            present;
          * the gate is re-asked every interval and NEVER latches, so the
            worst case for a returning-and-motionless person is ONE interval
            (25 s) of no low-fire, after which presence reads present and the
            cadence resumes with no motion required at all.

        `_first_tick_at` is the floor for a stage that has never seen anybody:
        absence is measured from the first tick with a frame, so a restart
        into an empty room still takes exactly one clip -- which is also the
        only proof the engine is reachable -- and then stops.

        TASK 111 E.9: the body moved to `_presence_verdict`, which
        `_motionfire_allowed` shares. Nothing about this gate changed -- same
        verdicts, same fail-open, same interval, same three-tuple.
        """
        return self._presence_verdict(
            now, enabled=self.lowfire_needs_presence,
            window_s=self.lowmotion_interval_s)

    def presence(self, now: float | None = None) -> dict[str, Any]:
        """What the gate would decide right now, for `describe()` and a test."""
        when = float(self._wall() if now is None else now)
        allowed, why, absent_s = self._lowfire_allowed(when)
        motion_allowed, motion_why, _ = self._motionfire_allowed(when)
        return {
            "enabled": self.lowfire_needs_presence,
            "source": PRESENCE_SOURCE_IS,
            "read": self._presence_why,
            "readable": self._presence_readable,
            "n_present": self._presence_n,
            "absent_s": None if absent_s is None else round(absent_s, 3),
            "absent_needed_s": self.lowmotion_interval_s,
            "lowfire_allowed": allowed,
            "why": why,
            "fails": "OPEN -- an unreadable presence signal fires as it did "
                     "before the gate (RRRobot's behaviour)",
            "old_app": ("RRRobot fired every sev_lowmotion_interval_s 25 s "
                        "regardless of presence: sev_detector.py:552, "
                        "sev_capture.py:114"),
            "last_skip": self.last_lowfire_skip,
            # TASK 111 E.9, THE SECOND GATE ON THE SAME SURFACE. It is here and
            # not in a block of its own because the two gates read ONE presence
            # signal and one `absent_s`; a reader who found them in two places
            # would have no way to see that. `motionfire_allowed` is `True`
            # whenever the knob is 0, and `motionfire_why` then reads
            # `gate_off`, which is how a reader of `/health` tells "nobody has
            # turned it on" from "it is on and the room is occupied".
            "motionfire_grace_s": self.motionfire_absent_grace_s,
            "motionfire_env": MOTIONFIRE_GRACE_ENV,
            "motionfire_allowed": motion_allowed,
            "motionfire_why": motion_why,
            "motionfire_last_skip": self.last_motionfire_skip,
            "motionfire_costs": ("the one empty-room event later than the "
                                 "grace window: 2026-09-25T23:16:30.936Z, 1 of "
                                 "22 in 7.5 h (results 106 D.6.3); and an "
                                 "arrival's first motion until people.py mints "
                                 "the entity, which is unmeasured"),
        }

    def _gray(self, slot: FrameSlot) -> Any:
        """The 160x90 gray the motion signal runs on, off the host BGR array
        `FaceStage` already built -- the same reference `GistStage` takes, and
        for the same reason: the decode is already paid."""
        if self._cv2 is None:
            try:
                import cv2  # noqa: F401
            except ImportError:
                self._cv2 = False
                log.warning("perception.sev: cv2 is absent; the detector will "
                            "record %s and do nothing", DROP_NO_CV)
            else:
                self._cv2 = True
        if not self._cv2:
            return None
        last = getattr(self.faces, "last", None)
        frame = getattr(self.faces, "_frame", None)
        if frame is None or not getattr(last, "fresh", False):
            return None
        import cv2

        small = cv2.resize(frame, (GRAY_W, GRAY_H), interpolation=cv2.INTER_AREA)
        if getattr(small, "ndim", 2) == 3:
            small = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        return small

    def _pose_px(self, t0: float, t1: float) -> float | None:
        """What the head pose says the content moved between two frames, in
        GRAY pixels.

        `PoseReader.frame_pose` and NOT `HeadPoseMotion.shift()`. `shift()`
        returns the delta since the LAST CALL and consumes its state,
        `TrackManager` owns the only instance, and a second caller would
        silently steal the face tracker's camera-motion compensation
        (`body_pose.py:479`, `:489-496`). `frame_pose` reads the ring and
        consumes nothing. **Nothing in this file calls `shift()`.**

        BRIEF 639d: THE MEASURED HEAD AT EACH FRAME'S INSTANT, NOT THE SENT
        POSE. The picture moved by what the head DID; the pose the body was
        SENT differs from it by every degree the head failed to follow (a
        refused pose, a stalled motor, a limiter clipping), so a sent delta
        promoted a slew that did not happen and missed one that did.
        `PoseReader.frame_pose` is the one reader (639), interpolated to each
        frame's `wall_ts`; `sent_fallback=False` because with no measurement
        fresh enough for either frame the answer is None -- this pair's
        existing no-pose path (not used, `poses_used` unmoved) -- and never
        the sent pose as a stand-in. Two frames between the same two
        measurements get two interpolated poses, so the old same-`seq`
        refusal (a nearest-pose read could not tell them apart) is gone.
        """
        if self.pose is None:
            return None
        try:
            p0 = self.pose.frame_pose(t0, sent_fallback=False)
            p1 = self.pose.frame_pose(t1, sent_fallback=False)
        except Exception:  # noqa: BLE001 -- a pose never costs a tick
            return None
        if p0 is None or p1 is None:
            return None
        from .body_pose import pose_shift_px
        from .pixel_scale import DECODED_W

        dx, dy = pose_shift_px(d_yaw_deg=p1.yaw_deg - p0.yaw_deg,
                               d_pitch_deg=p1.pitch_deg - p0.pitch_deg)
        return math.hypot(dx, dy) * (GRAY_W / float(DECODED_W))

    def _assemble(self, now: float) -> None:
        """The cut, on the tick thread, and the hand-off.

        Section 8's "the clip is scored twice" is here and it is two calls, not
        one number used twice: the gate scored the sliding window, and this
        scores the assembled clip for the record and for the slew guard.
        """
        c = self.counters
        fire_at, trigger, gate = self._armed
        self._armed = None
        self._last_fire_at = fire_at
        t0, t1 = fire_at - self.preroll_s, fire_at + self.postroll_s
        # THE YIELD, results 33's rule, and it is here rather than at the fire
        # because this is the line a call becomes expensive at: the probe runs
        # once per clip, not once per tick. A call already in flight is not
        # cancelled -- the cost of a yield is at most one clip.
        if self.speech is not None:
            busy, reason, detail = self._speech_busy()
            if busy:
                c.skipped_speech += 1
                self.last_drop = {"reason": f"speech:{reason}", "detail": detail}
                return
        # TASK 54 PART B.2, READ POINT ONE. The brief's reason for a gate here
        # as well as before the POST: a clip assembled during a turn is not
        # encoded at all, and the encode is the expensive half of this thread.
        # It is a separate question from the gate above -- that one asks
        # whether a RUN is live, which results 52 Part D stage 1 measured
        # 2,638 ms p50 behind the first voiced frame; this one asks whether he
        # has begun to speak, at the instant the VAD opened.
        state = self._onset_read()
        #: BRIEF 600 (decision 216): and while a reply the brain holds as
        #: certain is coming (its reply hold, published beside the onset): a
        #: greeting or a bid has no onset of his, and shares Tier A with this.
        if state.busy or state.reply_coming:
            c.held_assemble += 1
            self._hold(HOLD_AT_ASSEMBLE, state, fire_at=fire_at, trigger=trigger,
                       at=now, score=gate)
            return
        with self._lock:
            if self._pending is not None or self._in_flight:
                c.skipped_inflight += 1
                return
            jpegs = self.buffer.slice_jpegs(t0, t1)
            self._pending = {
                "fire_at": fire_at, "trigger": trigger, "gate": gate,
                "jpegs": jpegs,
                # BRIEF 781: the head at each frame, read here (the pose
                # reader's thread) and only when the collector would keep it.
                "heads": self._scene_heads(now, jpegs),
                "clip_score": score_sequence(self.buffer.slice_grays(t0, t1),
                                             pose_px=self._pose_px),
                "at": _iso(now),
            }
        self._event.set()

    def _speech_busy(self) -> tuple[bool, str, dict[str, Any]]:
        c = self.counters
        c.yield_checks += 1
        try:
            busy, reason, detail = self.speech.busy()
        except Exception as exc:  # noqa: BLE001 -- a probe never kills a tick
            c.yield_errors += 1
            self._swallowed(SWALLOWED_SITE_SEV_SPEECH_BUSY, exc)
            return True, "probe_error", {"error": f"{type(exc).__name__}: {exc}"}
        if reason == "store_unreadable":
            c.yield_errors += 1
        return busy, reason, detail

    # ---- TASK 54 PART B: the onset read, the hold and the abort ---------

    def _onset_read(self, *, watch: bool = False) -> OnsetState:
        """One read of the gateway's voice-busy state, from any thread.

        It never raises: `OnsetReader.read` resolves every unknown to NOT
        BUSY, and the reasons it can give are on the row. See
        `speech_onset`'s header for why that direction and not the other.

        THE COUNTERS ARE TAKEN UNDER A LOCK. Three threads reach this -- the
        tick at clip assembly, the worker before the POST, and the watcher at
        20 Hz while a describe is in flight -- and `c.onset_reads += 1` is a
        read-modify-write that loses increments when two of them interleave.
        An instrument that silently under-counts is worse than no instrument.
        """
        c = self.counters
        state = self.onset.read()
        with self._onset_lock:
            if watch:
                c.onset_watch_reads += 1
            else:
                c.onset_reads += 1
            if state.busy:
                c.onset_busy += 1
            elif state.reason in ONSET_ERROR_REASONS:
                c.onset_errors += 1
        return state

    def _hold(self, where: str, state: OnsetState, *, fire_at: float,
              trigger: str, at: float, score: MotionScore,
              clip: Clip | None = None, frames: int | None = None) -> None:
        """A clip not sent because he had begun to speak. ONE ROW, NO QUEUE.

        Ryan's rule is that event loss is acceptable, so the clip is dropped
        rather than held for later: a scene described a minute after it
        happened is a worse row than no row, and a queue of them would fire
        into the very silence after his turn that the describe is competing
        for.

        The row carries the onset stamp AND the clip's own stamp, so the
        record can answer "how far into his sentence was this clip" without a
        join, and `onset_to_read_ms` so Part D has the channel's latency per
        event rather than as an average.

        `_queue_row` AND NOT `_append_row`, and this is not a style
        preference: `StoreSocketLedger` is one socket with no lock and a
        strict request/reply pairing, so a second thread writing to it
        interleaves two JSON lines and hands each caller the other's reply
        (`_queue_row`'s own docstring, results 54 A.3). The assembly hold is
        on the tick thread and the pre-send hold is on the worker's; both go
        through the deque, which is capped at ROWS_MAX with overflow counted
        as `rows_lost`.
        """
        c = self.counters
        if state.onset_to_read_ms is not None:
            c.onset_to_read_ms.append(state.onset_to_read_ms)
        if where == HOLD_AT_SEND:
            # A clip that was encoded and thrown away is a DROP; one never
            # encoded is a skip, like `skipped_speech` beside it.
            c.clips_dropped += 1
            c.by_drop[DROP_HELD] = c.by_drop.get(DROP_HELD, 0) + 1
        row = {
            "event": SEV_HELD,
            "at": _iso(self._wall()),
            "where": where,
            "trigger": trigger,
            "fire_at": round(fire_at, 3),
            "clip_at": _iso(at),
            "frames": frames,
            "motion": round(score.motion, 3),
            "clip": None if clip is None else clip.as_dict(),
            "onset": state.as_row(),
        }
        self.last_drop = row
        self._queue_row(row)

    def _aborted(self, state: OnsetState, job: dict[str, Any], clip: Clip,
                 score: MotionScore, *, started: float, posted: float,
                 sent_at: float | None, error: str) -> None:
        """A describe whose socket was shut down mid-flight. Counted as a drop.

        ELAPSED IS MEASURED AGAINST SEND COMPLETION, not send start, and the
        regime is named on every row. Results 54 A.4: an abort before the
        upload finishes costs nothing (the request never becomes a model
        request), one inside the admission window is deferred rather than lost
        (`with_cancellation` arms only after the body is parsed), and one after
        admission costs a scheduler step (the dispatched forward pass
        finishes). Timed from the POST's start the first two are the same
        number, which is why `sent_at` exists.

        THE RESIDUAL, STATED ON THE ROW AND NOT ONLY IN THE BRIEF: a describe
        whose first chunk is already executing still costs that step. Only the
        second chunk and the decode are saved.
        """
        c = self.counters
        if state.onset_to_read_ms is not None:
            c.onset_to_read_ms.append(state.onset_to_read_ms)
        c.aborted += 1
        c.clips_dropped += 1
        c.by_drop[DROP_ABORTED] = c.by_drop.get(DROP_ABORTED, 0) + 1
        now = time.perf_counter()
        if sent_at is None:
            regime, since_send = ABORT_REGIME_PRE_SEND, None
        else:
            since_send = (now - sent_at) * 1000.0
            regime = (ABORT_REGIME_ADMISSION if since_send <= ADMISSION_S * 1000.0
                      else ABORT_REGIME_POST_ADMISSION)
        row = {
            "event": SEV_ABORTED,
            "at": _iso(self._wall()),
            "regime": regime,
            "regime_rule": ("elapsed is against SEND COMPLETION; pre_send "
                            "costs nothing, admission is deferred not lost, "
                            "post_admission costs one scheduler step "
                            f"(admission_s={ADMISSION_S}, results 53:2986)"),
            "trigger": job.get("trigger"),
            "fire_at": round(float(job.get("fire_at") or 0.0), 3),
            "posted_at": _iso(posted),
            "elapsed_since_send_ms": (None if since_send is None
                                      else round(since_send, 3)),
            "elapsed_since_post_ms": round((now - started) * 1000.0, 3),
            "frames": len(clip.frames),
            "motion": round(score.motion, 3),
            "clip": clip.as_dict(),
            "onset": state.as_row(),
            "error": error,
        }
        self.last_drop = row
        self._queue_row(row)

    def _watch(self) -> None:
        """THE WATCHER. A third thread, and it reads nothing while SEV is idle.

        MECHANISM AND LATENCY: a second reader on the same channel, polled at
        `onset_watch_s` (default 50 ms) for as long as a describe is in
        flight. An onset published by the gateway is therefore acted on within
        one period plus one read -- 50 ms + ~9 us measured
        (`bench/54/gx10-1/B/read-cost.txt`) -- and never later, since the file
        is rewritten atomically and the reader takes no lock.

        Not the file's mtime: the mtime would say the state CHANGED, and a
        rewrite that clears the state changes it too. The object's own `busy`
        is the fact, and reading it costs the same syscall as stat-ing it.

        Not the tick thread: 15 Hz is 66.7 ms of period before any of the
        tick's own jitter, and the tick already counts `overruns`.
        """
        while not self._stopping:
            self._watch_wake.wait(timeout=1.0)
            self._watch_wake.clear()
            while not self._stopping:
                with self._flight_lock:
                    flight = self._flight
                if flight is None:
                    break
                state = self._onset_read(watch=True)
                #: BRIEF 600: or a reply the brain holds as certain (598's
                #: reply hold): the describe is aborted and the clip dropped,
                #: Ryan's event-loss rule (`_hold`): SEV's next clip is its
                #: own due state.
                if state.busy or state.reply_coming:
                    # He started speaking while this describe was in flight.
                    #
                    # THE ABORT IS TAKEN UNDER `_flight_lock`, and the flight
                    # is re-checked for identity first. Without that there is
                    # a window -- the worker finishing this call, clearing the
                    # flight, and starting the NEXT describe between this
                    # thread's read and its `abort()` -- in which the shutdown
                    # would land on an innocent call. It is a window of
                    # microseconds against a worker that must mux an mp4 to
                    # reach it, so it would never be seen; it would simply be
                    # wrong. The worker's own `finally` takes this lock to
                    # clear the flight, so holding it here means the call
                    # cannot be swapped underneath. The client's token is the
                    # second belt: an abort aimed at a call that has already
                    # returned finds no socket and counts `aborts_missed`.
                    flight["onset"] = state
                    with self._flight_lock:
                        current = self._flight is flight
                        hit = self.client.abort() if current else False
                    if not hit:
                        with self._onset_lock:
                            self.counters.aborts_missed += 1
                    break
                time.sleep(self.onset_watch_s)

    # ---- section 15.9: the silent detector ------------------------------

    def _check_silence(self, now: float) -> None:
        """A DESCRIBE rate of zero for three trigger intervals is a FAULT.

        Not the emit rate, and the distinction is the whole of section 15.9: a
        quiet room produces describes with no events in them, and a dead
        producer produces nothing. Watching emits cannot tell them apart, and
        twice the old app's feed died and was found by a person noticing an
        empty block.

        The floor under the describe rate is the low-motion trigger, which
        fires every 25 s regardless of the world -- so one missed interval is a
        yielded slot, two is bad luck, and three in a row is a producer that
        has stopped. The clock starts at construction, so a detector that never
        described ONCE faults exactly like one that stopped.

        TASK 47 REMOVED THAT FLOOR IN AN EMPTY ROOM, AND THIS IS THE LINE
        THAT HAD TO MOVE WITH IT. "Fires every 25 s regardless of the world"
        was the premise of the whole fault; with the presence gate on, an
        empty room describes nothing and this watcher would have written a
        `sev_silent` row every 60 s all night -- an instrument screaming
        about a producer that is working exactly as designed, which is how an
        instrument stops being read. So a DELIBERATE low-fire skip resets the
        silence clock the same way a describe does: it is proof the tick ran,
        the gate was asked and the stage chose not to call.

        WHAT THAT COSTS, SAID RATHER THAN HIDDEN: while the room is empty
        this watcher can no longer see a broken engine, because nothing is
        asking the engine anything. It still sees a dead TICK (the skip stamp
        stops advancing too), and the first low-fire or motion fire after
        somebody returns restores the full check. An empty room's unreachable
        engine is a fault with no consequence until there is something to
        describe.
        """
        floor = self._last_describe_at or self._started_at
        if self._last_lowfire_skip_at is not None and self._last_lowfire_skip_at > floor:
            floor = self._last_lowfire_skip_at
        # TASK 106 PART D.4, THE THIRD FLOOR, AND IT IS THE SAME ARGUMENT AS
        # THE SECOND. A deliberate pause is proof the tick ran, the stage was
        # asked and it chose not to call -- the sentence four paragraphs up,
        # about a low-fire skip. Without this line a ten-minute bench pause
        # would write a `sev_silent` row every 60 s and then, on resume,
        # would go on writing them until the first describe landed: an
        # instrument screaming about a producer doing exactly what it was
        # told. The stamp is taken on every paused tick, so it also gives the
        # resume its grace: the clock starts from the last paused tick, not
        # from the last describe before the pause.
        if self._last_pause_tick_at is not None and self._last_pause_tick_at > floor:
            floor = self._last_pause_tick_at
        since = now - floor
        if since > self.silent_after_s:
            if not self._silent or (now - self._silent_reported_at) >= SILENT_REPORT_EVERY_S:
                self.counters.silences += 1
                if not self._silent:
                    self._silent_since = now
                self._silent = True
                self._silent_reported_at = now
                self._append_row({
                    "event": SEV_SILENT,
                    "at": _iso(now),
                    "silent_s": round(since, 3),
                    "threshold_s": self.silent_after_s,
                    "ever_described": self._last_describe_at is not None,
                    "describes": self.counters.described,
                    "emits": self.counters.emitted,
                    "last_error": self.last_error,
                    "lowfire_gated": self.lowfire_needs_presence,
                    "last_lowfire_skip": self.last_lowfire_skip,
                    "why": ("the describe rate, not the emit rate: a producer "
                            "that emits nothing is indistinguishable from a "
                            "quiet room (sev-detector.md 15.9)"),
                })
        elif self._silent:
            self._silent = False
            self._silent_since = None
            self._append_row({
                "event": SEV_RECOVERED,
                "at": _iso(now),
                # The WHOLE silence, not the time since the last re-report: a
                # recovery row whose duration was the report interval would say
                # 60 s for a night-long outage.
                "silent_s": round(now - (self._silent_since or now), 3),
                "describes": self.counters.described,
                "emits": self.counters.emitted,
            })

    def rates(self, *, now: float | None = None) -> dict[str, Any]:
        """The two rates, SEPARATELY, and the fault. Section 15.9.

        Per MINUTE and not per hour: the low-motion trigger is 25 s, so a
        per-minute figure has two or three describes in it when the detector is
        healthy and a visible zero when it is not.
        """
        when = float(self._wall() if now is None else now)
        elapsed = max(1e-6, when - self._started_at)
        minutes = elapsed / 60.0
        since_describe = when - (self._last_describe_at or self._started_at)
        return {
            "uptime_s": round(elapsed, 3),
            "describe_per_min": round(self.counters.described / minutes, 4),
            "emit_per_min": round(self.counters.emitted / minutes, 4),
            "event_per_min": round(self.counters.events / minutes, 4),
            "since_describe_s": round(since_describe, 3),
            "since_emit_s": (None if self._last_emit_at is None
                             else round(when - self._last_emit_at, 3)),
            "silent_after_s": self.silent_after_s,
            "fault": bool(since_describe > self.silent_after_s),
            # TASK 47. THE SAVING, ON THE SURFACE CALLED `health`, so it is
            # measured rather than assumed. The keys are
            # `row_keys.SEV_PRESENCE_COUNTERS` -- one constant, two readers.
            SEV_SKIPPED_LOWMOTION_ABSENT: self.counters.skipped_lowmotion_absent,
            SEV_LOWFIRE_FAILOPEN: self.counters.lowfire_failopen,
            "lowfire_saved_per_min": round(
                self.counters.skipped_lowmotion_absent / minutes, 4),
            # TASK 111 E.9, the same two numbers for the motion gate, under
            # `row_keys.SEV_PRESENCE_COUNTERS`' own constants -- one constant,
            # two readers, the rule `SEV_SKIPPED_LOWMOTION_ABSENT` is here for.
            SEV_SKIPPED_MOTION_ABSENT: self.counters.skipped_motion_absent,
            SEV_MOTIONFIRE_FAILOPEN: self.counters.motionfire_failopen,
            "motionfire_saved_per_min": round(
                self.counters.skipped_motion_absent / minutes, 4),
            "presence": self.presence(now=when),
            "rule": ("a describe rate of zero for longer than three trigger "
                     "intervals is a fault; the emit rate is reported beside it "
                     "and is never the thing watched (sev-detector.md 15.9)"),
        }

    # ---- the worker -----------------------------------------------------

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
            except Exception as exc:  # noqa: BLE001 -- section 1: never raises
                self.last_error = f"{type(exc).__name__}: {exc}"
                log.warning("perception.sev: %s", self.last_error, exc_info=True)
            finally:
                with self._lock:
                    self._in_flight = False

    def _do(self, job: dict[str, Any]) -> None:
        c = self.counters
        jpegs: list[tuple[float, bytes]] = job["jpegs"]
        clip_score: MotionScore = job["clip_score"]
        trigger: str = job["trigger"]
        fire_at: float = job["fire_at"]

        # 1. THE TWO-FRAME FLOOR, AND IT IS THE HARDEST RULE IN THE FILE.
        #    Results 42 A.1: a 1-frame mp4 is an HTTP 400 from this engine
        #    ("t:1 must be larger than temporal_factor:2"), not a soft drop.
        #    Without this line the detector 400s in production.
        if len(jpegs) < MIN_CLIP_FRAMES:
            self._drop(DROP_SHORT, job, frames=len(jpegs), score=clip_score)
            return
        if self._cv2 is False:
            self._drop(DROP_NO_CV, job, frames=len(jpegs), score=clip_score)
            return
        # 2. Section 8's slew guard, on the CONFIDENT max shift only.
        if clip_score.shift_px >= self.egomotion_px:
            self._drop(DROP_EGOMOTION, job, frames=len(jpegs), score=clip_score)
            return
        clip = build_clip(jpegs)
        if len(clip.frames) < MIN_CLIP_FRAMES or not clip.mp4:
            self._drop(DROP_MUX, job, frames=len(clip.frames), score=clip_score)
            return

        # TASK 54 PART B.2, READ POINT TWO, AND IT DID NOT EXIST IN ANY FORM:
        # results 54 A.3 records that there was nothing at all between the
        # worker taking the job and the POST leaving. The body is built first
        # so the read sits as close to the send as it can -- `clip_messages`
        # base64s the whole mp4, and a gate read before that is a gate read
        # several milliseconds early.
        messages = clip_messages(clip.mp4)
        state = self._onset_read()
        if state.busy or state.reply_coming:  # BRIEF 600: as at assembly
            c.held_send += 1
            self._hold(HOLD_AT_SEND, state, fire_at=fire_at, trigger=trigger,
                       at=self._wall(), score=clip_score, clip=clip,
                       frames=len(clip.frames))
            return

        started = self._wall()
        t0 = time.perf_counter()
        usage: dict[str, Any] = {}
        text = ""
        error: str | None = None
        #: Set by `complete()` the instant the body is out. Every abort regime
        #: is measured against it and not against `t0`.
        sent: list[float] = []
        flight = {"t0": t0, "onset": None}
        with self._flight_lock:
            self._flight = flight
        self._watch_wake.set()
        finish_reason: str | None = None
        try:
            # TASK 106 PART D.1. TOLERANT UNPACK, and it is the shared-type
            # rule's "default new fields" half: `TierAClient.complete` now
            # returns three values, and a client double that returns two --
            # `bench/54/gx10-1/C/mutants54.py` wraps this call twice, and no
            # grep of `perception/` sees a bench script's stub -- keeps
            # working with `finish_reason` defaulted to None. Driven both
            # ways in `tests/rules/test_perception_part_d_sev.py`, because a
            # branch nobody has watched take is a branch that measures
            # nothing.
            answer = self.client.complete(
                messages, on_sent=lambda: sent.append(time.perf_counter()))
            if len(answer) == 3:
                text, usage, finish_reason = answer
            else:
                text, usage = answer
        except DescribeAborted as exc:
            # THE BRANCH THE TRAP NEEDS. An abort is not a failure: it does
            # not touch `calls_failed`, it does not set `last_error`, and it
            # does not reach the `"call_failed"` drop -- all three of which
            # would put a working feature on the fault surface at
            # `describe()`. It is its own row and its own counter.
            with self._flight_lock:
                self._flight = None
            # NOT appended to `c.call_ms`: that series is what a DESCRIBE
            # costs, and an aborted call is a different population. The
            # abort's own elapsed is on its own row, twice -- against send
            # completion and against the POST.
            onset = flight["onset"] or self._onset_read()
            self._aborted(onset, job, clip, clip_score, started=t0,
                          posted=started, sent_at=(sent[0] if sent else None),
                          error=f"{type(exc).__name__}: {exc}")
            self._keep_scene(job, event_id=None, description=None,
                             speech_stopped=True, reading=None)
            return
        except Exception as exc:  # noqa: BLE001 -- a blind detector is a fact
            error = f"{type(exc).__name__}: {exc}"
            if flight["onset"] is not None:
                # The watcher fired but the raise was not attributed to it --
                # the socket error beat the token. Counted rather than
                # reasoned about, because "the branch never fires" is only
                # worth saying as a number.
                c.aborts_unattributed += 1
            self.last_error = error
            c.calls_failed += 1
            log.warning("perception.sev: describe failed: %s", error)
        finally:
            with self._flight_lock:
                self._flight = None
        call_ms = (time.perf_counter() - t0) * 1000.0
        c.call_ms.append(call_ms)
        if error is not None:
            # TASK 106 PART D.5: `DROP_CALL_FAILED`, not the bare string it
            # was. `call_failed` was absent from `DROP_REASONS`, so `by_drop`
            # grew the key at runtime and `describe()["counters"]` -- which
            # iterates `DROP_REASONS` -- never published it, while it is
            # 2,264 of the 2,269 `sev_dropped` rows this box has ever
            # written.
            self._drop(DROP_CALL_FAILED, job, frames=len(clip.frames),
                       score=clip_score, clip=clip, error=error)
            return

        # A DESCRIBE IS A DESCRIBE WHETHER OR NOT IT NAMED AN EVENT. This is
        # the counter section 15.9's fault watches, and counting it here --
        # after a reply came back, before any filter -- is what makes "the room
        # is quiet" and "the producer is dead" different readings.
        c.described += 1
        describe_n = c.described
        self._last_describe_at = float(self._wall())
        reply = parse_reply(text)

        now = float(self._wall())
        # TASK 106 PART D.1. THE ID IS MINTED HERE, BEFORE THE FILTERS, and
        # it used to be minted eighteen lines down, inside the branch only a
        # surviving event reaches. Every describe now has one, so the call
        # row and the event row of the same describe carry the same `id` and
        # a reader joins them; a filtered describe gets a primary key for a
        # row that previously did not exist at all.
        event_id = "sev_" + secrets.token_hex(6)
        # 3. The sustained state, rewritten every cycle that produced a DOING.
        if reply.doing:
            state_confirm = self.confirmer.offer_state(reply.doing, now=now)
            self.doing = {"text": reply.doing, "ts": _iso(now), "wall": now,
                          "actor": self._actor(), "trigger": trigger,
                          "class": DOING_ACTIVITY, **state_confirm.as_dict()}
        elif reply.doing_class in (DOING_NULL, DOING_NOT_ACTIVITY):
            # BRIEF 397: REFUSED AT THE BOUNDARY. Counted, never offered to the
            # confirmer, and the sustained state becomes an EMPTY doing with
            # its class: nobody is doing anything now, so the last activity is
            # not carried for another 75 s, and every reader that renders
            # `text` already renders nothing for "".
            if reply.doing_class == DOING_NULL:
                c.doing_null += 1
            else:
                c.doing_not_activity += 1
            self.doing = {"text": "", "ts": _iso(now), "wall": now, "actor": None,
                          "trigger": trigger, "class": reply.doing_class,
                          "confirmed": False, "confirm_via": None}
        # 4. Section 7's four filters, on the EVENT line only, before novelty
        #    or salience are computed.
        event_text, dropped_by, non_event_why = filter_event(reply.event, reply.doing)
        if event_text is None:
            if dropped_by and dropped_by != FILTER_NON_EVENT:
                c.filtered += 1
            if dropped_by:
                c.filtered_all += 1
                c.by_filter[dropped_by] = c.by_filter.get(dropped_by, 0) + 1
            if non_event_why:
                c.by_non_event[non_event_why] = c.by_non_event.get(non_event_why, 0) + 1
            # TASK 106 PART D.1: THE LINE THAT MADE 76 % OF SEV'S ENGINE
            # CALLS INVISIBLE WAS THIS `return`. It is still a return -- a
            # filtered describe is not an event and must not become one --
            # but it leaves a row now.
            self._keep_scene(job, event_id=event_id, description=text,
                             speech_stopped=False, reading=_scene_reading(
                                 reply, dropped_by or FILTER_NON_EVENT, None))
            self._queue_row(self._call_row(
                event_id=event_id, describe_n=describe_n, at=now,
                result_class=dropped_by or FILTER_NON_EVENT,
                non_event_reason=non_event_why, reply=reply, usage=usage,
                finish_reason=finish_reason, call_ms=call_ms, started=started,
                trigger=trigger, fire_at=fire_at, gate=job.get("gate"),
                score=clip_score, clip=clip, emitted=None,
                event_chars=len(reply.event or "")))
            return
        c.events += 1
        novelty = self.ring.score(event_text, now=now)
        # `len(self.ring)` is read BEFORE `self.ring.write()` two lines down,
        # so the count is the memory this score was taken against and not the
        # one it is about to become (`NOVELTY_MIN_RING`).
        scored = salience(novelty=novelty.novelty, motion=clip_score.motion,
                          vl_score=reply.vl_score, ring_held=len(self.ring),
                          threshold=self.emit_threshold)
        confirm = self.confirmer.offer_event(event_text, now=now)
        self.ring.write(event_text, now=now)
        keyframe = None
        if scored["emitted"]:
            c.emitted += 1
            self._last_emit_at = now
            keyframe = write_keyframe(clip.frames, event_id=event_id,
                                      directory=self.keyframe_dir, now=now)
        row = self._event_row(
            event_id=event_id, at=_iso(now), ts=_iso(now), text=event_text,
            doing=reply.doing, trigger=trigger, scored=scored, novelty=novelty,
            confirm=confirm, keyframe=keyframe, clip=clip, score=clip_score,
            reply=reply, usage=usage, call_ms=call_ms, started=started,
            fire_at=fire_at)
        self.last_event = row
        log.info("perception.sev: %s", json.dumps(row, default=str))
        self._queue_row(row)
        self._keep_scene(job, event_id=event_id, description=text,
                         speech_stopped=False, reading=_scene_reading(
                             reply, RESULT_EVENT, bool(scored["emitted"])))
        # TASK 106 PART D.1. THE CALL ROW IS WRITTEN FOR AN EVENT TOO, and
        # that is what makes it one instrument rather than two: `sev_call` is
        # EVERY describe, `sev_event` is the subset that survived, they share
        # an `id`, and `described` on the `tick_summary` row stays the count
        # of record. Results 106 B.2's own mitigation for the "two
        # instruments" objection, which is `gist_call`'s shape already.
        self._queue_row(self._call_row(
            event_id=event_id, describe_n=describe_n, at=now,
            result_class=RESULT_EVENT, non_event_reason=None, reply=reply,
            usage=usage, finish_reason=finish_reason, call_ms=call_ms,
            started=started, trigger=trigger, fire_at=fire_at,
            gate=job.get("gate"), score=clip_score, clip=clip,
            emitted=bool(scored["emitted"]), event_chars=len(event_text)))

    # ---- BRIEF 781: the scene collector's two seams --------------------

    def _scene_heads(self, now: float, jpegs: list[tuple[float, bytes]]) -> list[Any] | None:
        scenes = self.scenes
        if scenes is None:
            return None
        try:
            if not scenes.clip_due(now):
                return None
            return scenes.heads([t for t, _ in jpegs])
        except Exception:  # noqa: BLE001 -- the collector never costs a tick
            return None

    def _keep_scene(self, job: dict[str, Any], *, event_id: str | None,
                    description: str | None, speech_stopped: bool,
                    reading: dict[str, Any] | None) -> None:
        """The clip's SOURCE frames (the Pi's JPEGs, before `build_clip`'s
        downscale) and what came back. The collector's offer never raises and
        this guard is the second wall: nothing here reaches the emit path."""
        scenes = self.scenes
        if scenes is None:
            return
        try:
            scenes.offer_clip(job.get("jpegs") or [], wall=float(self._wall()),
                              event_id=event_id, trigger=job.get("trigger"),
                              description=description,
                              speech_stopped=speech_stopped, reading=reading,
                              heads=job.get("heads"))
        except Exception:  # noqa: BLE001 -- never into the emit path
            log.warning("perception.sev: the scene collector failed", exc_info=True)

    # ---- the rows -------------------------------------------------------

    def _call_row(self, *, event_id: str, describe_n: int | None, at: float,
                  result_class: str, non_event_reason: str | None,
                  reply: Reply | None, usage: dict[str, Any],
                  finish_reason: str | None, call_ms: float | None,
                  started: float | None,
                  trigger: str, fire_at: float, gate: MotionScore | None,
                  score: MotionScore | None, clip: Clip | None,
                  emitted: bool | None,
                  event_chars: int | None) -> dict[str, Any]:
        """ONE ROW PER DESCRIBE -- and **not** the scene text. Task 106 D.1.

        WHAT IT IS FOR. `sev_event` is written only when a describe survives
        the four filters, so 76 % of SEV's engine calls left no trace at all:
        over the 21.7 h epoch of 2026-09-24/25 SEV made 5,463 describes and
        the ledger held 1,320 SEV rows, so a reader of the gateway ledger
        under-reports SEV's Tier A calls **4.14x** and this engine's TOTAL
        Tier A call count **7.50x** (results 106 A.1.1, B.2). Everything that
        follows from that is a floor rather than a figure: results 106 A.2's
        +1,230 ms cost of a turn landing inside a describe is measured
        against a control arm that means "no *event* describe within +-10 s",
        which three quarters of the engine's describe time sits inside; and
        A.2's specified arm has n = 5 because `started_at` + `call_ms` exist
        for one describe in four. THE ROW IS WHAT MAKES THE MITIGATION
        MEASURABLE, which is the point of the part.

        WHAT IS NOT ON IT: the scene text, and `gist.GistStage._call_row`'s
        docstring is the whole argument, unchanged here --
        `docs/contracts/store.md` rule 2 never prunes `ledger` while
        `perception.log` rotates; `brain/context/recall.py`'s
        `LEDGER_SOURCES` makes a `perception` row recall's corpus and
        `ledger_fts` indexes the entire `json`, so prose on this row would
        become the model's retrieved memory five thousand times a day
        without anybody deciding it should; and the live descriptions are of
        Ryan in his own house. `raw_chars` and `event_chars` are LENGTHS.
        The one thing a length cannot hide is a length, and that is on
        purpose: "did this call produce an EVENT line, how long a one, and
        in what shape" is answerable without the sentence.

        WHY IT IS THE SMALL ROW. A full `sev_event` is 1,352 bytes; this is
        `gist_call`'s shape, ~439 bytes, and at 5,463 describes a day that is
        about +1.8 MB against a ledger already writing 18-25 MB a day
        (results 106 B.2's pricing). The clip is two integers here, not
        `sev_event`'s whole block.

        THE TWO MOTION NUMBERS ARE BOTH HERE AND THEY ARE NOT THE SAME
        QUANTITY. `gate_motion` is what the trigger compared against
        `MOTION_THRESH` -- `score_sequence` over the newest `MOTION_WINDOW`
        (3) grays -- and it was written NOWHERE before this row, which is
        why results 106 B.1 could not replay a frame-diff lever at all.
        `motion` is the CLIP score, `score_sequence` over ~8 grays spanning
        4.0 s: a mean over seven pairs, which divides a 0.2 s movement down
        by the clip's length. 58 % of the day's real events read BELOW the
        gate's own threshold of 8.0 in that second column. A lever tuned on
        the wrong one of these deletes 754 events.

        TASK 111 E.9: IT IS ALSO THE ROW FOR A FIRE THAT NEVER HAPPENED, and
        that is ONE writer on purpose. `result_class = 'filtered_absent'` is a
        motion fire the presence gate declined: no clip, no engine call, no
        reply, so `reply`, `clip`, `score`, `call_ms`, `started`,
        `describe_n`, `finish_reason` and `event_chars` are all `None` and the
        row's corresponding fields read `None`. `None` is the answer -- no
        engine call was made -- and it is not zero, which would read as a call
        that returned nothing. `gate_motion` IS set, because the gate's number
        is the whole reason the row exists.

        A SECOND BUILDER WAS THE ALTERNATIVE AND IS THE WRONG ONE. The round
        trip in `tests/rules/test_row_keys.py` asserts `set(row) ==
        SEV_CALL_WRITES` on equality, so a decline row must carry every key
        this row carries; two functions producing one key set is precisely the
        drift that file exists to prevent. One builder, `None` where nothing
        happened.
        """
        return {
            "event": SEV_CALL,
            "at": _iso(at),
            "ts": _iso(at),
            "id": event_id,
            # D.3, THE RECONCILIATION AS ONE INTEGER: `described`'s value for
            # this call. `count(rows) == max(describe_n) - min(describe_n) + 1`
            # over an epoch, the per-class counts sum to it, and a gap in the
            # sequence is a row this process lost (`rows_lost`). The three
            # sibling counters do not sum the way their names suggest --
            # `filtered` excludes `non_event` -- so the row carries the
            # arithmetic instead of asking the reader to know that.
            #
            # TASK 111 E.9 NARROWS THAT IDENTITY AND SAYS SO HERE, where the
            # next reader of the field is: it holds over the rows with
            # `describe_n IS NOT NULL`, equivalently `result_class !=
            # 'filtered_absent'`. A declined fire never reached the engine, so
            # it has no place in the `described` sequence -- and a 0 or a
            # repeated integer would have put a hole in it instead.
            "describe_n": describe_n,
            # D.1, THE FIELD THE ROW EXISTS FOR. `result_class` is `event` or
            # the filter that dropped it (exactly `by_filter`'s keys);
            # `non_event_reason` splits the one bucket that held 71.8 % of
            # every describe into the two conditions that point at opposite
            # fixes -- see `NON_EVENT_REASONS`.
            "result_class": result_class,
            "non_event_reason": non_event_reason,
            # BRIEF 397: the DOING line's class (`activity`, `none`,
            # `not_activity`), None when there was no reply or no DOING. A
            # class, never the text, for the reason above.
            "doing_class": (None if reply is None else reply.doing_class),
            # TASK 111 E.9. EVERY FIELD BELOW THAT DESCRIBES A CALL IS `None`
            # WHEN THERE WAS NO CALL (`result_class='filtered_absent'`), and
            # `None` is distinguishable from the zero a call could return.
            "form": (None if reply is None else reply.form),
            "raw_chars": (None if reply is None else reply.raw_chars),
            "event_chars": event_chars,
            "started_at": (None if started is None else _iso(started)),
            "call_ms": (None if call_ms is None else round(call_ms, 3)),
            "prompt_tokens": usage.get("prompt_tokens"),
            "completion_tokens": usage.get("completion_tokens"),
            "finish_reason": finish_reason,
            "trigger": trigger,
            "fire_at": round(fire_at, 3),
            "gate_motion": (None if gate is None else round(gate.motion, 3)),
            "motion": (None if score is None else round(score.motion, 3)),
            "clip_frames": (None if clip is None else len(clip.frames)),
            "clip_bytes": (None if clip is None else len(clip.mp4 or b"")),
            # `None` on a filtered describe, because a filtered describe was
            # never offered to the salience threshold -- not `False`, which
            # would read as "it was scored and did not pass".
            "emitted": emitted,
            "tier": TIER,
            "priority": PRIORITY,
        }

    def _event_row(self, *, event_id: str, at: str, ts: str, text: str,
                   doing: str | None, trigger: str, scored: dict[str, Any],
                   novelty: NoveltyResult, confirm: Confirmation,
                   keyframe: str | None, clip: Clip, score: MotionScore,
                   reply: Reply, usage: dict[str, Any], call_ms: float,
                   started: float, fire_at: float) -> dict[str, Any]:
        """Section 6's record, plus section 15.7's three missing fields.

        WHAT 15.7 ADDS AND WHY EACH ONE WAS WORKED AROUND DOWNSTREAM:

          `id`        the old record had none -- "SEV events are keyed by `ts`
                      everywhere downstream" -- and the workaround was riding
                      the keyframe's absolute path on the row so consumers
                      never had to reconstruct it. With an id the path is
                      derivable and the float-formatting contract is gone.
          `actor`     the old app had no actor column: a single known person's
                      name was substituted INTO the text. That destroys the
                      distinction between "the model saw a person" and
                      "perception believes it is Ryan", and the consumers then
                      re-extracted nouns from that same string. A field with a
                      confidence is the right shape, and it fails closed.
          `interval`  the record of a TEMPORAL event carried one timestamp --
                      the moment the reply was parsed. With pre-roll the onset
                      is in the clip and is knowable; nothing recorded it.

        And section 6's own emphatic carry: EVERY TERM RIDES THE ROW, including
        the composition mode and the terms that were not used, because that is
        what made the one production ablation this design has possible.
        """
        return {
            "event": SEV_EVENT,
            "at": at,
            "id": event_id,
            "ts": ts,
            "kind": "event",
            "text": text,
            "doing": doing,
            "actor": self._actor(),
            "interval": {"onset": _iso(clip.onset), "end": _iso(clip.end),
                         "fired_at": _iso(fire_at),
                         "clip_s": round(clip.duration_s, 3)},
            "trigger": trigger,
            "salience": scored["salience"],
            "compose": scored["compose"],
            "novelty": scored["novelty"],
            "novelty_sim": novelty.as_dict()["novelty_sim"],
            "novelty_prior": novelty.prior,
            "novelty_mode": novelty.mode,
            "motion": scored["motion"],
            "motion_norm": scored["motion_norm"],
            "motion_metric": scored["motion_metric"],
            "vl_score": scored["vl_score"],
            "passed_floor": scored["passed_floor"],
            "emitted": scored["emitted"],
            "confirmed": confirm.confirmed,
            "confirm_via": confirm.via,
            "keyframe": keyframe,
            "tier": TIER,
            "priority": PRIORITY,
            "prompt_tokens": usage.get("prompt_tokens"),
            "completion_tokens": usage.get("completion_tokens"),
            "call_ms": round(call_ms, 3),
            "started_at": _iso(started),
            "clip": clip.as_dict(),
            "egomotion": {**score.as_dict(), "guard_px": self.egomotion_px,
                          "min_conf": EGOMOTION_MIN_CONF},
            "form": reply.form,
        }

    def _drop(self, reason: str, job: dict[str, Any], *, frames: int,
              score: MotionScore, clip: Clip | None = None,
              error: str | None = None) -> None:
        """A clip that never reached the engine is a ROW, not an absence.

        The 25 px ego guard is one of section 15.9's two silent deaths: it
        "dropped every head-tracking clip", "the feed went silent and *nothing
        alerted* -- it was found by a human noticing the Happening block was
        empty". A drop that leaves no trace is that failure with the reason
        already known and thrown away.
        """
        c = self.counters
        c.clips_dropped += 1
        c.by_drop[reason] = c.by_drop.get(reason, 0) + 1
        row = {
            "event": SEV_DROPPED,
            "at": _iso(self._wall()),
            "reason": reason,
            "trigger": job.get("trigger"),
            "frames": frames,
            "motion": round(score.motion, 3),
            "egomotion": {**score.as_dict(), "guard_px": self.egomotion_px,
                          "min_conf": EGOMOTION_MIN_CONF},
            "clip": None if clip is None else clip.as_dict(),
            "error": error,
        }
        self.last_drop = row
        self._queue_row(row)

    def _actor(self) -> dict[str, Any]:
        """Who the event is about, FAIL-CLOSED. Results 42 A.3's rule, carried
        from `mind-faculties.md` section 23's own gate: "someone" unless the
        room holds exactly one known person and no unknowns. A name on a
        two-person row is a claim nothing checked, and the consumers of this
        field mint questions to ask Ryan."""
        if self.persons is None:
            return {"name": None, "confidence": 0.0, "source": "no_persons"}
        try:
            snapshot = self.persons.snapshot(self._clock())
        except Exception:  # noqa: BLE001 -- an actor never costs a row
            return {"name": None, "confidence": 0.0, "source": "unreadable"}
        names = list(snapshot.get("names") or [])
        unknowns = int(snapshot.get("unknowns") or 0)
        if len(names) == 1 and unknowns == 0:
            confidence = 0.0
            for person in snapshot.get("people") or []:
                if person.get("identity") == names[0]:
                    confidence = float(person.get("confidence") or 0.0)
                    break
            return {"name": names[0], "confidence": round(confidence, 4),
                    "source": "room_now"}
        if not names and not unknowns:
            return {"name": None, "confidence": 0.0, "source": "empty_room"}
        return {"name": None, "confidence": 0.0, "source": "ambiguous"}

    def _queue_row(self, row: dict[str, Any]) -> None:
        """The WORKER's leg. `gist.ROWS_MAX`'s rule, and the reason is the
        socket: `StoreSocketLedger` is one socket with no lock and a strict
        request/reply pairing, so a second thread writing to it would
        interleave two JSON lines and hand each caller the other's reply."""
        if self.store is None:
            return
        with self._rows_lock:
            while len(self._rows) >= ROWS_MAX:
                self._rows.popleft()
                self.counters.rows_lost += 1
            self._rows.append(row)

    def _append_row(self, row: dict[str, Any]) -> None:
        if self.store is None:
            return
        try:
            self.store.append(row, writer=SEV_WRITER)
            self.counters.rows_written += 1
        except Exception:  # noqa: BLE001 -- a row never costs a tick
            self.counters.rows_lost += 1
            log.warning("perception.sev: ledger append failed: %s",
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

    # ---- what the publisher folds ---------------------------------------

    def fold(self) -> dict[str, Any] | None:
        """The sustained state for `state.room_now.doing`.

        Returned rather than written, for rules 9's reason: the render is a
        pure function and the disk I/O belongs to the publisher. Withheld past
        `GIST_MAX_AGE_S`'s sibling -- three low-motion intervals, the same
        number the silence fault uses -- because a "currently doing" older than
        the detector's own liveness bound is not a current anything.
        """
        if self.doing is None:
            return None
        age = float(self._wall()) - float(self.doing.get("wall") or 0.0)
        if age > self.silent_after_s:
            return None
        return {"text": self.doing["text"], "ts": self.doing["ts"],
                "age_s": round(age, 3), "actor": self.doing["actor"],
                "confirmed": self.doing.get("confirmed", False),
                "confirm_via": self.doing.get("confirm_via"),
                #: BRIEF 397: `activity`, `none` or `not_activity`.
                "class": self.doing.get("class", DOING_ACTIVITY)}

    # ---- the record ------------------------------------------------------

    def describe(self) -> dict[str, Any]:
        c = self.counters
        return {
            "trigger": {"motion_thresh": self.motion_thresh,
                        "lowmotion_interval_s": self.lowmotion_interval_s,
                        "cooldown_s": self.cooldown_s,
                        "metric": MOTION_METRIC, "window": MOTION_WINDOW,
                        "gray": [GRAY_W, GRAY_H],
                        # TASK 47: the setting, its default and the old app's
                        # behaviour, on the row the running stage writes.
                        "lowfire_needs_presence": self.lowfire_needs_presence,
                        "lowfire_needs_presence_default": LOWFIRE_NEEDS_PRESENCE,
                        "lowfire_env": LOWFIRE_PRESENCE_ENV,
                        # TASK 111 E.9: the motion trigger's gate, its default
                        # and the measurement it is judged by, on the surface
                        # the running stage writes -- so "is it on, and what is
                        # it expected to save" is answerable off `/health`
                        # without the source. 0.0 is OFF.
                        "motionfire_absent_grace_s":
                            self.motionfire_absent_grace_s,
                        "motionfire_absent_grace_s_default":
                            MOTIONFIRE_ABSENT_GRACE_S,
                        "motionfire_env": MOTIONFIRE_GRACE_ENV,
                        "motionfire_measurement": (
                            "results 106 D.6.2/D.6.3: 1,286 describes over "
                            "7.47 h after the 2026-09-25T18:23:33.256Z leave, "
                            "1,264 finding nothing, 3,570 s = 59.5 min of "
                            "Tier A on an empty room; occupied motion rows "
                            "yield 20.4 % events against empty 1.7 %, and "
                            "gate_motion does not separate them (p50 13.53 "
                            "against 10.46), so presence is the lever and the "
                            "threshold is not"),
                        "lowfire_presence": self.presence()},
            "clip": {"sample_hz": SAMPLE_HZ, "preroll_s": self.preroll_s,
                     "postroll_s": self.postroll_s, "max_edge": CLIP_MAX_EDGE,
                     "min_frames": MIN_CLIP_FRAMES,
                     "why_min_frames": ("results 42 A.1: a 1-frame mp4 is an "
                                        "HTTP 400 from this engine, not a soft "
                                        "drop")},
            "egomotion": {"guard_px": self.egomotion_px,
                          "min_conf": EGOMOTION_MIN_CONF,
                          "pose": self.pose is not None,
                          "shift_is_never_called": True,
                          "untested": ("50 px is carried from a 16-frame 0.25 s "
                                       "clip on another head; this clip is ~9 "
                                       "frames 0.5 s apart and the number is "
                                       "re-derived on the first night")},
            "salience": {"w_novelty": W_NOVELTY, "w_motion": W_MOTION,
                         "w_vl": W_VL, "motion_ref": MOTION_REF,
                         "threshold": self.emit_threshold,
                         "novelty_floor": NOVELTY_FLOOR,
                         "floor_is_telemetry_only": True,
                         "weights_rerun": ("owed: the brief re-runs the method "
                                           "on the first fifty real clips, "
                                           "which do not exist yet")},
            "novelty": self.ring.describe(),
            "confirm": self.confirmer.describe(),
            "buffer": self.buffer.describe(),
            "client": self.client.describe(),
            "yield": self.yield_describe(),
            "health": self.rates(),
            "keyframes": {"dir": self.keyframe_dir, "keep_s": KEYFRAME_KEEP_S,
                          "retention": "time, never a count (section 12)"},
            "ledger": {"writer": SEV_WRITER,
                       "events": [SEV_EVENT, SEV_CALL, SEV_DROPPED,
                                  SEV_SILENT, SEV_RECOVERED, SEV_HELD,
                                  SEV_ABORTED, SEV_PAUSED, SEV_RESUMED],
                       # TASK 106 PART D. Which row counts what, on the
                       # surface, because "two instruments" is the one real
                       # objection to the call row and the answer is that
                       # one is a labelled subset of the other.
                       "rows": ("`sev_call` is EVERY describe; `sev_event` is "
                                "the subset that survived the four filters, "
                                "joined on `id`; `described` on tick_summary "
                                "stays the count of record"),
                       "row_reconciliation": ("described == events + "
                                              "filtered_all; filtered_all == "
                                              "filtered + filtered_non_event"),
                       "dropped_rows": ("`clips_dropped` counts speech_held "
                                        "and speech_abort too, which write "
                                        "sev_held/sev_aborted; the counter "
                                        "named `sev_dropped` counts the "
                                        "sev_dropped rows")},
            # TASK 106 PART D.4: the RUNTIME pause, on the surface, so "SEV
            # can be quieted without a restart" is a readable fact and not a
            # claim in a docstring -- `TierAClient.describe`'s `abortable`
            # rule. `PERCEPTION_SEV` is named beside it because the two are
            # confusable and only one of them is free.
            "pause": {**self.pause_describe(),
                      "start_time_switch": "PERCEPTION_SEV (tick.py), a RESTART",
                      "restart_costs": ("every SEV counter, the gallery and "
                                        "persons bookkeeping, and the robot's "
                                        "sight for the restart"),
                      "set": ("perception.sev.set_pause(True, why=..., "
                              "for_s=...) / set_pause(False)"),
                      "expires": ("a pause is BOUNDED: absent, unreadable, "
                                  "unparseable, wrong schema or past its "
                                  "until_wall all read RUNNING, so a crashed "
                                  "bench cannot blind the robot for ever")},
            # TASK 54 PART B.5: the busy state and the channel, on perception's
            # health. `describe()` carries the whole reader; the scalars below
            # carry the numbers, because `tick.stage_counters` takes only the
            # dict literally named `counters` and drops anything that is not a
            # number.
            "onset": {**self.onset_describe(),
                      "watch_s": self.onset_watch_s,
                      "watcher": self._watcher is not None,
                      "admission_s": ADMISSION_S,
                      "ceiling": ("the writer's, on the brain's /health under "
                                  "`voice.speech_onset`; this side only "
                                  "enforces the deadline it is handed"),
                      "residual": ("an abort lands at the scheduler's step "
                                   "boundary, so a describe whose first chunk "
                                   "is already executing still costs that "
                                   "step; only the second chunk and the decode "
                                   "are saved")},
            "last_event": self.last_event,
            "last_drop": self.last_drop,
            "last_error": self.last_error,
            # SCALARS ONLY -- `tick.stage_counters` takes the numbers under a
            # dict literally named `counters` and drops the rest. The two rates
            # section 15.9 wants on health are here as well as in `health`,
            # because `tick_summary` is the row a reader already has once a
            # minute for the life of the unit.
            "counters": {
                "ticks": c.ticks, "grays": c.grays,
                "described": c.described, "emitted": c.emitted,
                "events": c.events, "calls_failed": c.calls_failed,
                "fires_motion": c.fires_motion,
                "fires_lowmotion": c.fires_lowmotion,
                SEV_SKIPPED_LOWMOTION_ABSENT: c.skipped_lowmotion_absent,
                SEV_LOWFIRE_FAILOPEN: c.lowfire_failopen,
                # TASK 111 E.9. Scalars, so `tick.stage_counters` carries them
                # onto every `tick_summary` -- which is the row a reader of a
                # window already has once a minute, and the only place a
                # `skipped_motion_absent` of zero can be told from a knob
                # nobody set (`motionfire_grace_s` is on `health.presence`).
                SEV_SKIPPED_MOTION_ABSENT: c.skipped_motion_absent,
                SEV_MOTIONFIRE_FAILOPEN: c.motionfire_failopen,
                "clips_dropped": c.clips_dropped,
                "skipped_stale": c.skipped_stale,
                "skipped_cooldown": c.skipped_cooldown,
                "skipped_inflight": c.skipped_inflight,
                "skipped_speech": c.skipped_speech,
                "yield_checks": c.yield_checks, "yield_errors": c.yield_errors,
                "filtered": c.filtered, "silences": c.silences,
                "rows_written": c.rows_written, "rows_lost": c.rows_lost,
                # TASK 106 PART D.3. THE ARITHMETIC, PUBLISHED. `filtered`
                # above counts only the non-`non_event` filters, so
                # `described == events + filtered + filtered_non_event` and
                # nothing in those three names says so. `filtered_all` is
                # every filtered describe, so the identity a reader needs is
                # `described == events + filtered_all` -- and the identities
                # are asserted in `tests/rules/test_perception_part_d_sev.py`
                # rather than left as a sentence in a docstring.
                "filtered_all": c.filtered_all,
                # TASK 106 PART D.1. The split of `filtered_non_event` into
                # the two conditions behind it; their sum is
                # `filtered_non_event` below, which is what makes this a
                # split rather than a second opinion.
                **{f"non_event_{reason}": c.by_non_event.get(reason, 0)
                   for reason in NON_EVENT_REASONS},
                # BRIEF 397: DOING lines refused at the boundary, by class.
                "doing_null": c.doing_null,
                "doing_not_activity": c.doing_not_activity,
                # TASK 106 PART D.5. THE COUNTER THAT COUNTS THE ROW.
                # `clips_dropped` counts six things and only five of them
                # write a `sev_dropped` row -- `speech_held` writes
                # `sev_held` and `speech_abort` writes `sev_aborted` -- so a
                # reader who differenced `clips_dropped` over a window and
                # counted `sev_dropped` rows in the same window got two
                # numbers with no field to explain the gap. This one counts
                # the rows, under the row's own name, beside `sev_held` and
                # `sev_aborted` which already do exactly that.
                SEV_DROPPED: sum(c.by_drop.get(reason, 0)
                                 for reason in DROPPED_ROW_REASONS),
                # TASK 106 PART D.4, the runtime pause.
                "paused_now": int(self._paused),
                "paused_ticks": c.paused_ticks,
                "pauses": c.pauses,
                "pause_errors": c.pause_errors,
                "paused_disarmed": c.paused_disarmed,
                "paused_s": round(c.paused_s, 3),
                # TASK 106 PART D.2: the bounded series, now READ. A series
                # that costs memory and answers nothing is the thing D.2 was
                # about; `call_ms` is the client-side wall time of a describe
                # (p50 3,579 ms over the measured epoch, against ~3.2 s of
                # the engine's own inference -- the gap is the ~290 KB mp4
                # upload plus HTTP, results 106 A.1.2).
                "call_ms_p50": _p50(c.call_ms),
                "call_ms_max": (round(max(c.call_ms), 3) if c.call_ms else 0.0),
                "call_ms_held": len(c.call_ms),
                # TASK 54 PART B.5, AND EVERY ONE OF THESE IS LISTED BY HAND
                # BECAUSE THIS DICT IS SCALARS ONLY: `tick.stage_counters`
                # drops anything that is not a number, so a counter added to
                # `SevCounters` and not added here is a counter nobody can
                # ever query.
                SEV_HELD: c.held_assemble + c.held_send,
                SEV_ABORTED: c.aborted,
                "held_assemble": c.held_assemble,
                "held_send": c.held_send,
                "aborts_missed": c.aborts_missed,
                "aborts_unattributed": c.aborts_unattributed,
                "onset_reads": c.onset_reads,
                "onset_busy": c.onset_busy,
                "onset_errors": c.onset_errors,
                "onset_watch_reads": c.onset_watch_reads,
                # The busy state itself, as a number, from the LAST read this
                # stage took -- not a fresh read, because `describe()` is
                # called from the tick and a health call must not be able to
                # change what the next clip sees.
                "onset_busy_now": int(bool(
                    getattr(getattr(self.onset, "last", None), "busy", False))),
                "onset_read_us_max": round(
                    float(getattr(self.onset, "read_us_max", 0.0)), 1),
                "onset_to_read_ms_p50": _p50(c.onset_to_read_ms),
                "onset_to_read_ms_max": (round(max(c.onset_to_read_ms), 3)
                                         if c.onset_to_read_ms else 0.0),
                "describe_per_min": self.rates()["describe_per_min"],
                "emit_per_min": self.rates()["emit_per_min"],
                "since_describe_s": self.rates()["since_describe_s"],
                **{f"dropped_{reason}": c.by_drop.get(reason, 0)
                   for reason in DROP_REASONS},
                **{f"filtered_{name}": c.by_filter.get(name, 0)
                   for name in FILTERS},
            },
        }

    def pause_describe(self) -> dict[str, Any]:
        """The pause reader's own surface, or why there is none. Shaped like
        `onset_describe` and for the same reason: a stage built with a
        stand-in must still answer `/health` rather than raise inside it.

        THE STAND-IN BRANCH DOES NOT SPELL ITS EXPLANATION `why`, and that is
        the one place this differs from `onset_describe` and `yield_describe`.
        On THIS surface `why` is the CALLER's reason for pausing (task 106
        D.4, published beside `for_s`), so a stand-in answering under the
        same key would answer "who paused my eyes?" with "a reader with no
        describe()" -- a constant standing in for a caller's intent, which is
        the exact fault D.4 was opened to fix one level down at `pause.why`.
        It answers under `no_describe`, where it is unmistakably the stage's
        own word and never a pauser's.
        """
        describe = getattr(self.pause, "describe", None)
        if callable(describe):
            return dict(describe())
        return {"enabled": bool(getattr(self.pause, "enabled", False)),
                "no_describe": "a reader with no describe()"}

    def onset_describe(self) -> dict[str, Any]:
        """The reader's own surface, or why there is none. Shaped like
        `yield_describe` and for the same reason: a stage built with a stand-in
        probe must still answer `/health` rather than raise inside it."""
        describe = getattr(self.onset, "describe", None)
        if callable(describe):
            return dict(describe())
        return {"enabled": bool(getattr(self.onset, "enabled", False)),
                "why": "a reader with no describe()"}

    def yield_describe(self) -> dict[str, Any]:
        if self.speech is None:
            return {"enabled": False, "why": self._yield_off_why or "no probe"}
        describe = getattr(self.speech, "describe", None)
        if callable(describe):
            return describe()
        return {"enabled": True, "why": "a probe with no describe()"}

    def close(self) -> None:
        self._stopping = True
        self._event.set()
        # TASK 54 B.3: the watcher is woken so it does not sit out its 1.0 s
        # idle wait before noticing. It is a daemon thread and its join is
        # short for the same reason the worker's is: `close()` is not allowed
        # to outlive the tick's own shutdown budget, and a describe in flight
        # can outlive both (DEADLINE_S is 25.0 s).
        self._watch_wake.set()
        thread = self._thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=2.0)
        watcher = self._watcher
        if watcher is not None and watcher.is_alive():
            watcher.join(timeout=1.0)
        self._drain_rows()


__all__ = [
    "BUFFER_S", "CLIP_JPEG_Q", "CLIP_MAX_EDGE", "COMPOSE", "COOLDOWN_S",
    "CONFIRM_JACCARD", "CONFIRM_TTL_S", "CONFIRM_WINDOW_S", "DEADLINE_S",
    "DEDUP_JACCARD", "DROP_EGOMOTION", "DROP_MUX", "DROP_NO_CV",
    "DROP_ABORTED", "DROP_HELD",
    "DROP_REASONS", "DROP_SHORT", "EGOMOTION_MIN_CONF", "EGOMOTION_PX",
    "EMIT_THRESHOLD", "FILTERS", "FILTER_CAMERA", "FILTER_EGO",
    "FILTER_NON_EVENT", "FILTER_STATIC_ONSET", "GRAY_H", "GRAY_W",
    # -- TASK 106 PART D --------------------------------------------------
    "CALL_MS_MAX", "DROP_CALL_FAILED", "DROPPED_ROW_REASONS",
    "NON_EVENT_NO_LINE", "NON_EVENT_REASONS", "NON_EVENT_SAID_NONE",
    "RESULT_CLASSES", "RESULT_EVENT",
    # -- TASK 111 E.9 -----------------------------------------------------
    "MOTIONFIRE_ABSENT_GRACE_S", "MOTIONFIRE_GRACE_ENV",
    "RESULT_FILTERED_ABSENT",
    "PAUSE_ABSENT", "PAUSE_CHANNEL_WHY", "PAUSE_ERROR_REASONS",
    "PAUSE_EXPIRED", "PAUSE_FILENAME",
    "PERCEPTION_RUNTIME_SUBDIR", "PERCEPTION_STATE_DIR",
    "PAUSE_MAX_S", "PAUSE_OFF", "PAUSE_PATH_ENV", "PAUSE_PAUSED",
    "PAUSE_RUNNING", "PAUSE_SCHEMA", "PAUSE_UNPARSEABLE", "PAUSE_UNREADABLE",
    "PAUSE_VERSION", "PauseReader", "PauseState", "default_pause_path",
    "set_pause",
    "KEYFRAME_KEEP_S", "LOWFIRE_ABSENT", "LOWFIRE_FAILOPEN",
    "LOWFIRE_GATE_OFF", "LOWFIRE_NEEDS_PRESENCE", "LOWFIRE_PRESENCE_ENV",
    "LOWFIRE_PRESENT", "LOWMOTION_INTERVAL_S", "MARGIN_MAX_PX", "MAX_TOKENS",
    "MIN_BILLED_FRAMES", "MIN_CLIP_FRAMES", "MOTION_METRIC", "MOTION_REF",
    "MOTION_THRESH", "MOTION_WINDOW", "NOVELTY_FLOOR", "POSTROLL_S",
    "PREROLL_S", "PRIORITY", "PROMPT", "RING_DECAY_S", "RING_SIZE",
    "ABORT_REGIME_ADMISSION", "ABORT_REGIME_POST_ADMISSION",
    "ABORT_REGIME_PRE_SEND", "ADMISSION_S", "HOLD_AT_ASSEMBLE",
    "HOLD_AT_SEND", "ONSET_ENV", "ONSET_ERROR_REASONS", "ONSET_PATH_ENV",
    "ONSET_WATCH_ENV", "ONSET_WATCH_S",
    "ROWS_MAX", "SAMPLE_HZ", "SEV_WRITER", "SILENT_AFTER_S",
    "SILENT_REPORT_EVERY_S", "TIER", "TRIGGER_LOWMOTION",
    "TRIGGER_MOTION", "W_MOTION", "W_NOVELTY", "W_VL",
    "Clip", "ClipBuffer", "Confirmation", "Confirmer", "MotionScore",
    "NoveltyRing", "NoveltyResult", "Reply", "SevCounters", "SevStage",
    "DescribeAborted",
    "TierAClient", "build_clip", "clip_messages", "default_keyframe_dir",
    "default_scratch_dir", "filter_event", "jaccard", "motion_and_shift",
    "parse_reply", "salience", "score_sequence", "tokens", "write_keyframe",
]
