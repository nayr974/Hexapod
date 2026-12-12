"""The three gates, in order, plus structural silence.

`docs/rules/brain-core.md` sections 3, 4, 6 and 7, and task 11 Part B. The
order and the reason for it are `engine.py:776-800` in RRRobot, quoted in
the rules table:

    presence -> rest -> floor -> early `rest.wake`

* the **presence gate** ran first, so "an empty-room drop (TV) never stirs"
  the sleeper (`engine.py:494`). **643 (decision 243) folded it into the
  addressing decision**, the one gate that enforces who is answered: the
  room is still read first (`GateStack._room_word`, `presence_decision`'s
  words), and with nobody in view only the robot's name is admitted. Its
  `BRAIN_GATE_PRESENCE` knob is gone: `enforce` would have been a second
  enforcing gate refusing even the name, and `shadow` only recorded what
  the addressing row now says (`detail.addressing.room`);
* the **floor gate** runs last of the three "and BEFORE the early rest.wake
  below: an un-addressed group line must neither wake the doze nor become a
  turn (plan #6)" (`engine.py:760-761`);
* every gate **fails OPEN** on any exception, because "going mute on a
  camera or daemon hiccup is a worse failure than answering an empty room"
  (`engine.py:71`). Every `except` in this module is that rule, not laziness.

All three run for `trigger == "voice"` only (`engine.py:777`). The early
rest wake is for `voice` and `web`.

What a decision produces
------------------------

`GateStack.decide` returns a `GateDecision`:

* `admit` -- the engine's answer. A dropped turn is `RunHandle(run_id=None,
  admission=DROPPED)`: "no run, nothing persisted" (`engine.py:239`), which
  on this body's wire is a `user_message_ack` with `run_id: null` and no
  terminal (`docs/contracts/body-protocol-v1.md` 4.1, invariant 11).
* `which` -- the trace that lands in `runs.gate`, "which of the three gates
  decided, and how" (`docs/contracts/store.md`). For an admitted turn it is
  the space-joined verdict of every gate that ran, e.g.
  `rest:awake floor:solo addressing:open`, so one column answers all of them.
* `frames` -- the `rest` frames the decision earned. `engine.py:756-759`
  pushes the stir "after a stir drop" ("the body eases up, eyes ember") and
  `engine.py:765-768` pushes the early wake "before any speech".

**Where a DROP is recorded.** A dropped turn has no `runs` row to carry
`gate`, and that is a verbatim rule, not an oversight (`engine.py:239`, and
the contract's invariant 11 makes the null-run ack the only frame). So the
drop is recorded in `ledger` instead, `source='gateway'`, with the full
per-gate trace; `runs.gate` carries the trace only for the turns that
became runs. `select json from ledger where source='gateway'` answers "how
often did the floor gate drop a turn, and on whose margin".

Modes
-----

Each gate has an `off | shadow | enforce` knob, rest and floor defaulting to
**shadow** -- "log the decision, admit the turn" (task 11 Part B.1, and Part
F runs the robot with "the gates in shadow mode"), addressing to `enforce`.
`off` skips the gate's signal reads entirely (`floor.py:15-16`, "clean
bypass"). A shadow ruling is recorded as `floor:shadow:margin:ambient` and
the turn is admitted, so the
`ledger` rows measure what enforcement would have done before it is turned
on. A shadow gate emits no frames: a stir the turn did not actually take is
not a body event.

Structural silence
------------------

`SilenceHold` is the head-hold classifier of rules section 4, as REWRITE-PLAN
6.1 states it: "`STAY_SILENT` head-hold classify, 512-char fail-open". The
deltas are held while the lead-stripped text is still a prefix of the
sentinel and released the moment it is not, or at the cap. Extraction D8
records that RRRobot ALSO holds plain untagged prose indefinitely until a
line-start `SAY:`; that half is deliberately not carried -- its port note
says "re-derive: this exists to catch the resident's wake habit bleeding
into direct turns; with emotion tags parsed in the brain (plan 6.1) the tag
test changes", and holding prose costs first-token latency this brain does
not have to spend. The `HEARTBEAT_OK` alias is dropped too (rules section 4,
"drop the alias").

**The `SAY:` cue is recognised, though** (task 11 addendum, and a correction
to what this file said before it). Dropping the `SAY:` *grammar* -- prose is
not held waiting for a `SAY:` line -- is not the same as pretending the model
never writes one: `prompts/AGENTS.md` line 175 defines `SAY: STAY_SILENT` as
the way to decline, and task 11 Part F caught the robot saying those bytes
out loud, because the classifier stripped bracketed tags and not the cue. So
`strip_lead` peels the cue as well as the tags, and `classify_head` folds
case and trailing punctuation; the sentinel is recognised bare, cued,
tagged, quoted, and part-way through arriving.
"""

from __future__ import annotations

import asyncio
import contextlib
import dataclasses
import datetime as dt
import logging
import math
import os
import re
import time
from collections import deque
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from mind.common import REST_CIRCADIAN_CURVE, circadian_mult
from mind.robot_name import WAKE_MISHEARING
from mind.vitals import room_unknown
from mind.words import words_for_him

from ..body import frames
from ..gateway import GatewayError, JsonRequest
from ..row_keys import (
    DECISION_SOURCE,
    FLOOR_INERT_EVENT,
    PERSON_ENTER,
    PERSON_LEAVE,
    ROOM_CAMERA_OK,
    ROOM_IDENTITY_STATES,
    ROOM_LAST_PRESENT_TS,
    ROOM_ROSTER,
    ROOM_STATE_KEY,
    ROOM_UNKNOWNS,
    SPEAKING_REASON_CANCELLED,
    SWALLOWED_SITE_GATE_ADDRESSED,
    SWALLOWED_SITE_GATE_ADDRESSING,
    SWALLOWED_SITE_GATE_DISMISSAL,
    SWALLOWED_SITE_GATE_FLOOR,
    SWALLOWED_SITE_GATE_MUTE,
    SWALLOWED_SITE_GATE_PRESENCE,
    SWALLOWED_SITE_GATE_REST,
)
from . import look_back
from . import sampling as _sampling
from .clock import Clock, LoopClock
from .fixups import CANONICAL_NAME, FORMER_NAME, MISHEARD_AS_REACHY
from .gate import GateDecision
from .states import ROBOT_TRIGGERS, SPOKEN_ROBOT_TRIGGERS, WAKE_TRIGGERS, RunState
from .turns import SILENCE_BE_QUIET, Run, Turn
from .why import GateOutcome, RoomSeen, build_null_run_row, find_turn_marks_id, write_row

log = logging.getLogger(__name__)

Frame = dict[str, Any]

# ---------------------------------------------------------------- the modes

MODE_OFF = "off"
MODE_SHADOW = "shadow"
#: TASK 335: the name every background shadow ask carries on the loop, so
#: a leaked one is findable by name in `asyncio.all_tasks()` and the name
#: has ONE spelling rather than one per call site.
ADDRESSED_SHADOW_TASK = "gates.addressed_shadow"
MODE_ENFORCE = "enforce"
MODES = (MODE_OFF, MODE_SHADOW, MODE_ENFORCE)

# ------------------------------------------------------------ the constants
#
# Every value here is a row of `docs/rules/brain-core.md`. The port note is
# quoted where it is anything but "verbatim", because a re-derived value is a
# measurement this box has not taken yet and the comment is where that shows.

#: Rules 3, `VOICE_PRESENCE_FRESH_S`, `engine.py:75`: "heartbeat older =>
#: daemon down => respond". Port note: "re-derive against the new perception
#: heartbeat rate" -- perception does not exist yet, so the value stands.
VOICE_PRESENCE_FRESH_S = 60.0
#: Rules 3, `VOICE_PRESENCE_GRACE_S`, `engine.py:76`, `469-479`: occupancy is
#: "committed-tracks-only on a 20s write throttle -- during track churn it can
#: publish an EMPTY room with people on camera ... (07-04: 10 drops, silent to
#: a room of guests all evening)". Rule verbatim, value re-derive.
#: **652 / DECISION 254: TWO MINUTES, THE "LONGER BUFFER" HE ASKED FOR**
#: (the planning session's figure), replacing the 60 s this was through 643.
#: The room is empty only past it AND once the camera has looked back at his
#: last direction and found nobody (`look_back`); inside it he is held present
#: (`recent-presence-grace`), counted from the last frame that showed anyone
#: (652a).
VOICE_PRESENCE_GRACE_S = 120.0
#: 652d: the start's one read for the sighting a restart would forget: the
#: newest person `entities` rows (how many, for the newest with a body-frame
#: bearing), and perception's ledger source for `person.enter`/`person.leave`.
SEED_ENTITY_KIND = "person"
SEED_ENTITY_ROWS = 5
SEED_PERCEPTION_SOURCE = "perception"
#: 652: how often the room is observed off the loop for the look-back's
#: evidence (`GateStack.room_written`): a sampling rate on perception's own
#: writes, not a window on anything.
LOOK_OBSERVE_EVERY_S = 1.0
#: **643 / DECISION 243: THE ROOM'S WORDS BEYOND `presence_decision`'s.**
#: `nobody-visible` is that function's own word for a fresh, camera-working
#: row with nobody in it, and `rows.ADDRESSING_WHY_NOBODY_VISIBLE` is held
#: equal to it by test; `held` is a room whose tri-state still names
#: somebody with no face counted (a face lost is not gone: rulings 94, 103).
ROOM_NOBODY = "nobody-visible"
ROOM_HELD = "held"
#: **BRIEF 745 (4): A STALE ROOM IS NOT PRESENCE.** A row older than
#: room-sense's bound (`mind.vitals.ROOM_UNKNOWN_AFTER_S`, twelve of the room
#: writer's 5 s periods) is UNKNOWN, and addressing with the room unknown does
#: what it does with nobody visible: only the robot's name admits (no open
#: conversation, no waiting question, no "cannot tell" fail-open). On 12-02
#: 23:53:49Z and 23:54:47Z his fragments passed on a row 108.6 s and 166.4 s
#: old as `cannot_tell:stale` and `question`. Not a departure: the
#: empty-room refusal of the robot's own lines and the departure close still
#: read `nobody-visible` alone.
ROOM_UNKNOWN = "room-unknown"
#: The room words that admit only the robot's name.
ROOM_NAME_ONLY = frozenset({ROOM_NOBODY, ROOM_UNKNOWN})
#: 643 (4): the robot's own turns that are SPOKEN to the room, refused when
#: nobody is in view: the spoken robot triggers that are its own impulse
#: (`presence` is an arrival, a person reaching for it) and `ritual`, which
#: `think_filter.SPOKEN_TRIGGERS` names spoken too. Never `timer` (his).
UNPROMPTED_SPOKEN_TRIGGERS: tuple[str, ...] = tuple(
    t for t in (*SPOKEN_ROBOT_TRIGGERS, "ritual")
    if t in ROBOT_TRIGGERS and t not in WAKE_TRIGGERS)

#: Rules 3, "Wake names": `REST_NAMES`, word-boundary, case-insensitive. Task
#: 11 Part B.2 seeds the knob with RRRobot's two spoken names.
#: BRIEF 971 (decision 416): the robot is Runa and still answers to Reachy;
#: `BRAIN_WAKE_NAMES` is how he drops the old name live.
DEFAULT_WAKE_NAMES: tuple[str, ...] = (CANONICAL_NAME, FORMER_NAME, WAKE_MISHEARING)
#: Rules 3, "Name aliases": "canonical union ASR fixup aliases, exact match,
#: refreshed from the STT service" (`rest.py:129-139`). The source is
#: `cortex/config/stt_substitutions.json:1-51` in RRRobot: every rule whose
#: `to` is a canonical name, which `brain/reachyd/main.py:141-169` pulls into
#: the tracker. Seeded here because there is no STT substitution service on
#: this box yet; the port note says the source moves to the new STT table.
#: `Sydney -> Sidney` is in that file and is NOT here: its `to` is a person,
#: not the robot. Commit `cc0bd41` 2026-07-07 on why these are exact strings
#: and not a fuzzy match: "edit-distance scores 'reach'/'preachy' above the
#: real mishearings, so it would false-wake and miss".
#:
#: TASK 45: **THIS LIST NO LONGER LIVES HERE.** It is
#: `brain.turn.fixups.MISHEARD_AS_REACHY`, the one place the rules are written
#: down, minus whatever is already a canonical wake name above (`Reggie`) so
#: the two knobs keep the split they had. Same six strings, same set, and
#: `all_names` deduped the overlap anyway; what changes is that adding or
#: removing a mishearing is now one edit and not three. The third copy is
#: `enrolment_wake.ROBOT_NAMES`, which reads the same module.
SEEDED_WAKE_ALIASES: tuple[str, ...] = tuple(
    name for name in MISHEARD_AS_REACHY
    if name.strip().lower() not in {n.strip().lower() for n in DEFAULT_WAKE_NAMES}
)

#: Rules 6. `rest.py:36-43`. Discrepancy D5 records that these are knob
#: defaults with no derivation on record, and that only the hysteresis band
#: and the frame step are fixed code constants.
REST_TAU_MIN = 60.0
REST_TAU_FLOOR_S = 60.0
REST_NIGHT_MULT = 2.0
REST_DROWSY_AT = 0.35
REST_REST_AT = 0.15
REST_STIR = 0.15
#: `rest.py:42`, verbatim rule: "resting exits at rest_rest_at + band (stir
#: jitter can't flap it)". Entering is `W < rest_at`; leaving is
#: `W >= rest_at + _HYST_BAND`.
HYST_BAND = 0.06
#: `rest.py:43`: broadcast on a depth change of at least this.
FRAME_DEPTH_STEP = 0.05

#: BRIEF 501: how many "mute yourself" requests may wait for their run's
#: speaker report at once. One is the live case; the bound only keeps a run
#: that never reports (coalesced away, refused) from accumulating.
MUTE_PENDING_MAX = 8

#: BRIEF 882: the route that asked for a voice mute, on the row's `cause`:
#: 501's phrase list, or the reply's `mute_microphone` tool.
MUTE_ROUTE_PHRASE = "phrase"
MUTE_ROUTE_TOOL = "tool"
#: BRIEF 882: `GateStack.note_mute_tool`'s answers.
MUTE_TOOL_OWED = "owed"
MUTE_TOOL_PHRASE = "phrase"
MUTE_TOOL_NO_RUN = "no_run"
#: His words the tool quotes, as they ride the row: bounded by length.
MUTE_TOOL_WORDS_MAX = 200
#: BRIEF 886: `GateStack.note_quiet_tool`'s answers. `closed`: the reply's
#: `go_quiet` closed the conversation and withdrew his bids (or had already,
#: on this run); `phrase`: the dismissal list already read this run, so its
#: own path (and the decision engine's word) stands and the call adds
#: nothing; `no_run`: nothing to act on.
QUIET_TOOL_CLOSED = "closed"
QUIET_TOOL_PHRASE = "phrase"
QUIET_TOOL_NO_RUN = "no_run"
#: **BRIEF 843 (a): HOW MANY RUNS WHOSE LINE WAS NOT A REPLY ARE HELD** for
#: their audio's falling edge (`GateStack._not_replies`). Bounded by count,
#: never by a clock, as `MUTE_PENDING_MAX` is: an edge that never comes is
#: simply evicted.
NOT_A_REPLY_MAX = 16
#: BRIEF 904 (a): `GateStack.note_not_for_me`'s answers. `closed`: the
#: reply's `not_for_me` closed the conversation `doubt` and marked his turn
#: overheard (or had already, on this run); `no_run`: nothing to act on.
NOT_FOR_ME_CLOSED = "closed"
NOT_FOR_ME_NO_RUN = "no_run"
#: BRIEF 904 (b): the abort causes (`why.abort_why`) that are talk going on
#: over the reply: his next fragment merged over it, the Pi's barge, the
#: body's unlabelled abort, a voice pre-empt. The engine's own aborts (a
#: stall, a cap, a shutdown, a console cancel) are nobody talking.
ABORTED_OVER_TALK_WHYS: frozenset[str] = frozenset(
    {"superseded", "barge_in", "body_abort", "voice_preempt"})
#: BRIEF 904 (b): how many runs whose audio began are held, by count.
AUDIO_RUNS_MAX = 32
#: **BRIEF 459: THE DEPTH AT WHICH THE ROBOT IS QUIET.** The eyes' heavy-blink
#: stage starts here (`body/shell/eyes.py:HEAVY_BLINK_DEPTH`, the body's own
#: constant), and from the first heavy blink the robot bids for nothing
#: (decision 176: "once the eyes start blinking off, it should stop making
#: bids"). A deliberate duplicate -- the brain does not import the body's
#: shell -- held equal by `tests/rules/test_459_the_robot_naps_when_left_alone.py`.
QUIET_DEPTH = 0.3
#: `rest.py:45`: "a self-doze intent older than this = a crashed turn's
#: leftover -> ignore". Task 43 Part B.3; the same 120 s, and for the same
#: reason -- the intent is armed by the `rest` tool and consumed by the
#: terminal hook, so a run that died between the two must not put the robot to
#: sleep the next time it speaks.
DOZE_INTENT_TTL_S = 120.0
#: `rest.py:238-240`: "the KEEPALIVE the robot's 5-min staleness fade counts
#: on". Emitted by the caller's watch tick, not by a gate decision.
FRAME_KEEPALIVE_S = 60.0
#: Rules 6 and "Quiet hours default", `rest.py:72-85`: wrap-aware, 23 to 08.
QUIET_START = 23
QUIET_END = 8

#: A6 of `docs/architecture/social-autonomy-plan.md` (RYAN-DECISIONS 26.2,
#: "night is energy, not a gate"), behind `BRAIN_REST_CIRCADIAN`, default OFF.
#: With it on, the one-step quiet-hours halving above is replaced by this curve
#: on LOCAL hour: (hour, tau divisor) anchors, linear between, hours past
#: midnight written as 24+ so the list is monotone. 1x through the day, 2x at
#: 23:00, 4x flat from 01:00 to 05:00, back to 1x by 08:00. At 4x a 60-minute
#: tau is 15 minutes: awake to drowsy (W 0.35) in 15*ln(1/0.35) = 15.7 min.
#:
#: **THE CURVE AND ITS READER MOVED TO `mind/common.py` IN TASK 212** and are
#: IMPORTED above, not re-assigned here. RYAN-DECISIONS 86 (2026-10-17 00:52Z,
#: "I think we should slow them at night") makes the stimulation and connection
#: needs divide their ramps by this same curve, and `mind` must not import
#: `brain` -- so the one owner is the module both can read. These two names
#: stay in this namespace deliberately: `RestScalar` below reads them, and
#: every existing importer (`tests/rules/test_rest_circadian.py:42`) keeps
#: working, because a move that renames a reader's import is a move that breaks
#: a green test for no behavioural reason. Nothing about the rest scalar
#: changed; `REST_CIRCADIAN_CEILING_MIN`/`_MARGIN` below are the rest scalar's
#: OWN wake arithmetic and stay here, since no need reads them.
#: What a wake grants at the curve's peak: `wake_ceiling = 1 - (1 - this) *
#: (mult - 1) / (peak - 1)`, so 1.0 by day and 0.6 at 4x. Floored at
#: `rest_drowsy_at + REST_CIRCADIAN_CEILING_MARGIN` so a woken robot is awake.
REST_CIRCADIAN_CEILING_MIN = 0.6
REST_CIRCADIAN_CEILING_MARGIN = 0.2
#: The zone the curve reads its hour in. NOT the process zone: `RestScalar`'s
#: default `localtime` is `time.localtime`, the box's zone, which on gx10-1 is
#: Etc/UTC (CLAUDE.md, the scheduler-zone clock rule, 2026-09-27), and 03:00Z
#: is 20:00 in Vancouver. The same zone as `scheduler/jobs.yaml`'s `timezone:`
#: and `context.blocks.DEFAULT_TZ` (a test holds the three equal); spelled here
#: rather than imported so the gates keep no import edge onto `context`.
REST_CIRCADIAN_TZ = "America/Vancouver"

#: **BRIEF 637: A REST ENDS BY ITSELF** (decision 238; his words: "it feels
#: unnatural for it to sleep during the day forever"). ONE quantity, the SLEEP
#: NEED `need` in [0, 1]: it builds while the robot is not resting and is used
#: up while it rests; when it is spent the robot surfaces on its own (the rest
#: beat's cause `rested`). A pressure and no clock (decisions 83, 187): no nap
#: timer, no wake hour.
#:
#: THE RATES. Awake it builds linearly to full in `REST_NEED_BUILD_MIN`;
#: resting by day it is spent linearly in `REST_NEED_SPEND_MIN`. A full need is
#: therefore a 30-minute daytime doze (the planning range is 20 to 40). A rest
#: by decay comes no sooner than `tau * ln(1 / rest_at)` = 114 minutes of quiet
#: after a full wake at the day's 60-minute tau, and 114 minutes awake build
#: 114/180 = 0.63 of a need, so the shortest daytime doze by decay is about 19
#: minutes and one after three hours or more awake is the full 30.
REST_NEED_BUILD_MIN = 180.0
REST_NEED_SPEND_MIN = 30.0
#: THE NIGHT HOLDS IT UNDER. Spending is scaled by `need_spend_factor`, which
#: reads the SAME divisor the decay already reads (`tau_mult`: the circadian
#: curve with the knob on, `rest_night_mult` in quiet hours with it off):
#: 1 by day, falling linearly to 0 at this divisor and 0 above it. The curve
#: is 2.0 at 23:00, 4.0 from 01:00 to 05:00 and 2.0 again at 07:00, so from
#: 23:00 to 07:00 nothing is spent and no rest can end by itself; from 07:00
#: to 08:00 the factor climbs back to 1 and the need left over is spent
#: quickly -- a full need is spent by 08:00, half of one by 07:42.
REST_NEED_HOLD_MULT = 2.0
#: A need restored with no row (the first boot of 637) or out of range.
REST_NEED_START = 1.0
#: **BRIEF 637 (2): DEPTH.** Below the resting line W goes on falling, and
#: `sleep_depth` is how far: `(rest_at - W) / rest_at`, 0 at the line, 1 at
#: W = 0. By day W is floored at `REST_DOZE_FLOOR_W` times the spend factor
#: (so 0.10 by day, nothing at night), which bounds a daytime doze at a sleep
#: depth of (0.15 - 0.10) / 0.15 = 0.33: a doze, never the night's sleep.
REST_DOZE_FLOOR_W = 0.10
#: The sleep depth at and past which the robot is DEEPLY asleep: a wake
#: trigger here is groggy, the body shows the full sleep pose. Over the day's
#: bound (0.33) so no daytime doze reaches it; at night (tau 15 minutes past
#: 01:00) W falls from 0.15 to 0.09 in about 8 minutes. A deliberate duplicate
#: of `body.motion.voices.RestingVoice.DEEP_SLEEP_AT`, held equal by test.
REST_DEEP_AT = 0.4
#: BRIEF 637 (5): how it woke, the `on_woke` hook's first argument.
WOKE_RESTED = "rested"
WOKE_GROGGY = "groggy"

#: Rules 7, `floor.py:38`: "baseline bar (quiet room); the one bar knob worth
#: exposing".
FLOOR_THETA0 = 0.35
#: `floor.py:40-48`, the micro-params. Floor spec line 244: "code constants in
#: `floor.py` (micro-params aren't knobs -- doctrine)". Every one is marked
#: re-derive in the rules table except the gaze window, which is "fixed;
#: supersedes the spec's dur+delta formula".
FLOOR_TAU_E_S = 25.0
FLOOR_W_E = 0.6
FLOOR_W_GAZE = 0.6
FLOOR_W_SPEAKERS = 0.25
FLOOR_W_PRESENT = 0.15
FLOOR_THETA_MAX = 0.9
#: `floor.py:46`: "deterministic RESPOND margin (A - theta) when no classifier
#: verdict".
FLOOR_MARGIN_HI = 0.10
FLOOR_OBSERVE_WINDOW_S = 45.0
FLOOR_OBSERVE_PRUNE = 4
FLOOR_GAZE_WINDOW_S = 4.0
#: Rules 3, "`n_present` source": "`room_now.people + unknown_count`; missing
#: or stale > 90 s => 1", which is the solo bypass, which is respond.
FLOOR_N_PRESENT_FRESH_S = 90.0
#: Rules 7, "Overheard ring": deque maxlen 40.
OVERHEARD_RING = 40

#: Rules 3, "Classifier deadline": `engine.py:650`, "1.0s fail-open->margin".
#: Port note: "re-derive against Tier B latency on the GX10" -- task 02
#: measured that endpoint and the value stands until it is re-measured here.
FLOOR_CLASSIFY_DEADLINE_S = 1.0
#: `engine.py:644-657`: temperature 0, max_tokens 24, thinking off, priority 1.
FLOOR_CLASSIFY_MAX_TOKENS = 24
FLOOR_CLASSIFY_PRIORITY = 1
FLOOR_CLASSIFY_TIER = "b"

#: Rules 4, `HEAD_HOLD_MAX_CHARS`, `engine.py:45`: "safety bound on the
#: silence-classification head-hold". Verbatim; the plan states 512.
HEAD_HOLD_MAX_CHARS = 512
#: Rules 4, "Sentinel": `STAY_SILENT`, and only that -- "drop the alias
#: (plan 6.1 drops it)".
SILENT_SENTINEL = "STAY_SILENT"
SENTINELS: tuple[str, ...] = (SILENT_SENTINEL,)

#: `docs/contracts/store.md`: the `state` rows the gates read and write.
#: `ROOM_STATE_KEY` is imported from `brain/row_keys.py` (task 36 Part J); it
#: was one of three copies of the string.
REST_STATE_KEY = "rest"
#: BRIEF 467 (3): the rest beat's cause when W fell into rest on its own.
REST_CAUSE_DECAY = "decay"
#: BRIEF 637: the rest beat's cause, and the wake's reason, when the sleep
#: need was spent and the robot surfaced on its own.
REST_CAUSE_RESTED = "rested"
#: The `writer` on every row this module writes, and the `ledger` source the
#: contract allows for the brain's own side of the process.
WRITER = "brain.turn.gates"
LEDGER_SOURCE = "gateway"


# ----------------------------------------------------------- the classifier
#
# Rules 3, "Classifier call shape": the prompt is carried **verbatim**.
# Source: RRRobot `brain/reachyd/turn/engine.py:219-235` (commit `fae7481`),
# constant `_FLOOR_CLASSIFY_SYS`, introduced by commit `18288ef` 2026-07-09.
# The comment on the follow-up clause, kept here because it is the only
# recorded derivation of any floor constant:
#
#   "the follow-up clause below was probe-tuned 2026-07-09 (offline judgment
#   probe vs live qwen: bare 'hmm okay, but why though?' 8s after Reachy
#   answered that person scored SILENT -- the one real miss in 14 hard
#   scenarios; this sentence flipped it to RESPOND with zero cross-talk
#   regression, 13/14). Engagement decays past the margin at ~5-10s, so the
#   classifier IS the arbiter for exactly these -- the sentence encodes the
#   'follow-ups keep working' promise."
#
# The name in the prompt is the robot's. It said "Reachy" because that is the
# string the 13/14 probe was run against; BRIEF 971 (decision 416, Ryan:
# "we are going to rename the robot to Runa") renames it, so the prompt reads
# `CANONICAL_NAME` and names `FORMER_NAME` once, as the name it also answers
# to. The wake-name knob is a separate thing and does not rewrite it.
FLOOR_CLASSIFY_SYS = (
    f"You decide whether a robot named {CANONICAL_NAME} should speak, based on one overheard "
    f"utterance and the situation ({CANONICAL_NAME} also answers to its former name, "
    f"{FORMER_NAME}). {CANONICAL_NAME} is one participant in a room, not an assistant that must "
    f"answer everything. Reply with exactly one word: RESPOND — the utterance is addressed to "
    f"{CANONICAL_NAME} or invites it into the exchange; ACKNOWLEDGE — {CANONICAL_NAME} is "
    "referenced or relevant but a reply isn't warranted; SILENT — other people talking among "
    "themselves. Bias toward SILENT when several people are talking to each other and "
    f"{CANONICAL_NAME} was not named or looked at. A short follow-up or reaction from the person "
    f"{CANONICAL_NAME} spoke to moments ago is part of their exchange with {CANONICAL_NAME} — "
    "RESPOND. Do not explain."
)

#: The one port difference in the call, recorded here and in the results file.
#: RRRobot POSTs `/chat/completions` directly and reads the first word of the
#: reply (`engine.py:672-679`); this brain has one model gateway and its
#: `complete_json` (contract "complete_json ... the caller's JSON schema"), so
#: the one-word contract becomes a one-key schema over the same three words.
#: The prompt, temperature, max_tokens, thinking flag and priority are
#: unchanged, and the fold is the same: "ACKNOWLEDGE folds to AMBIENT (the cue
#: was cut for v1)".
FLOOR_CLASSIFY_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {"verdict": {"type": "string", "enum": ["RESPOND", "ACKNOWLEDGE", "SILENT"]}},
    "required": ["verdict"],
    "additionalProperties": False,
}
FLOOR_CLASSIFY_SCHEMA_NAME = "floor_verdict"

VERDICT_RESPOND = "respond"
VERDICT_AMBIENT = "ambient"


# ------------------------------------------------------------------- knobs


def _mode(value: str | None, default: str) -> str:
    got = (value or "").strip().lower()
    # An unknown value is the default, never a stricter mode: a typo in the env
    # file must not make the robot go quiet in front of a person.
    return got if got in MODES else default


def _float(value: str | None, default: float) -> float:
    try:
        return float(str(value).strip())
    except (TypeError, ValueError):
        return default


def _int(value: str | None, default: int) -> int:
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return default


def _names(value: str | None, default: tuple[str, ...]) -> tuple[str, ...]:
    parts = tuple(n.strip() for n in (value or "").split(",") if n.strip())
    return parts or default


@dataclasses.dataclass(frozen=True, slots=True)
class GateConfig:
    """Every knob the three gates read, with the rules doc's defaults.

    Read once at construction. The RRRobot originals were read per turn "so
    reachyd.env stays live" (`engine.py:450-457`); the port note says the env
    read "becomes a typed knob", and on this box that is the `knobs` table
    plus a restart, so a per-turn `os.environ` read would buy nothing.
    """

    #: 643: the room reading's windows (`_room_word`); the presence gate's
    #: mode knob is gone, its reading now the addressing decision's input.
    presence_fresh_s: float = VOICE_PRESENCE_FRESH_S
    presence_grace_s: float = VOICE_PRESENCE_GRACE_S

    #: **Why this stays `shadow` although the name-gate is finished and
    #: tested** (task 43 Part B.2). The old app shipped its equivalent knob
    #: off as well -- `rest_enabled: False`,
    #: `RRRobot/brain/reachyd/turn/rest.py:36` -- and the reason to keep it
    #: off here is not that the gate is unready. It is that enforcing it
    #: changes how the robot treats its user at night: while resting, a voice
    #: turn WITHOUT the robot's name earns a stir and no reply at all, so the
    #: robot will not answer at midnight unless Ryan says its name. Ryan has
    #: approved that behaviour ("I want feature parity"), having been told
    #: exactly that; WHEN it starts is his to throw, as its own announced
    #: restart. The switch is `BRAIN_GATE_REST=enforce` in
    #: `~/.config/hexapod/brain.env` (read by `from_env` below), not this
    #: default -- on this box the unit runs `uv run brain` from the working
    #: tree, so a flipped default on disk ships at the next restart whatever
    #: is committed and whoever asked for it.
    rest_mode: str = MODE_SHADOW
    wake_names: tuple[str, ...] = DEFAULT_WAKE_NAMES
    wake_aliases: tuple[str, ...] = SEEDED_WAKE_ALIASES
    rest_tau_min: float = REST_TAU_MIN
    rest_night_mult: float = REST_NIGHT_MULT
    rest_drowsy_at: float = REST_DROWSY_AT
    rest_rest_at: float = REST_REST_AT
    rest_stir: float = REST_STIR
    quiet_start: int = QUIET_START
    quiet_end: int = QUIET_END
    #: `BRAIN_REST_CIRCADIAN` (A6). OFF in code: off, `tau_s` and `wake` are
    #: today's byte for byte, and this default is the way back. On, the curve
    #: `REST_CIRCADIAN_CURVE` replaces `rest_night_mult`/`quiet_*` (both then
    #: unread by the scalar) and a wake is capped by `RestScalar.wake_ceiling`.
    rest_circadian: bool = False
    #: `BRAIN_REST_CIRCADIAN_TZ`: the zone the curve's hour is read in.
    rest_circadian_tz: str = REST_CIRCADIAN_TZ

    floor_mode: str = MODE_SHADOW
    floor_theta0: float = FLOOR_THETA0
    floor_classifier: bool = True
    floor_deadline_s: float = FLOOR_CLASSIFY_DEADLINE_S
    floor_tier: str = FLOOR_CLASSIFY_TIER
    floor_max_tokens: int = FLOOR_CLASSIFY_MAX_TOKENS
    floor_n_present_fresh_s: float = FLOOR_N_PRESENT_FRESH_S

    #: **TASK 228: THE ADDRESSING STATE, AND IT IS THE ONE GATE THAT SHIPS IN
    #: `enforce`.** The other three default to `shadow` because enforcing them
    #: changes how the robot treats its user and WHEN that starts is his to
    #: throw. This one is the opposite case: Ryan asked for the behaviour
    #: (RYAN-DECISIONS 94, on the design: "Agree with your design"), and a
    #: shadow addressing gate is indistinguishable from today -- the robot
    #: answers the room -- so shipping it in shadow would land the whole of 228
    #: as a no-op wearing a feature's name.
    #:
    #: THE WAY BACK IS ONE WORD: `BRAIN_GATE_ADDRESSING=shadow` in
    #: `~/.config/hexapod/brain.env`, which records every transition and admits
    #: everything, and `=off` skips the gate entirely. Named here because the
    #: unit runs `uv run brain` from the working tree, so this default is what
    #: the next restart publishes.
    addressing_mode: str = MODE_ENFORCE
    #: BRIEF 357: `BRAIN_PRESENCE_GREET_GRACE_S`, how long after an admitted
    #: voice turn an arrival wake is consumed unspoken (`addressing.
    #: PRESENCE_GREET_GRACE_S`, 30 s, the one declaration of the default;
    #: a factory for `dismissal_min_p`'s reason below).
    presence_greet_grace_s: float = dataclasses.field(
        default_factory=lambda: _addressing_mod().PRESENCE_GREET_GRACE_S)
    #: TASK 253: the floor the DISMISSAL question's answer must clear before a
    #: candidate phrase withdraws anybody's bids. It lives on the gate config,
    #: not read from the env at the call site like 158's three, because this
    #: caller is the gate and the gate's knobs are already live-replaceable
    #: through the console's appliers (244).
    #:
    #: **255 STEP 3: THE VALUE COMES FROM `questions.DEFAULT_MIN_P`, AND IT
    #: WAS A SECOND SPELLING UNTIL NOW.** This field held a literal 0.9 and
    #: `from_env` held another, while `DEFAULT_MIN_P[DISMISSAL.kind]` --
    #: the declaration, the thing results files cite and step 3 set from a
    #: measured distribution -- **had no reader anywhere in `brain/src`**.
    #: So the floor a reader looks up and the floor the gate applies were
    #: two numbers that happened to agree, and step 3 set the one nothing
    #: consulted. Caught by grepping for the readers after changing it,
    #: which is the only reason it is not shipping as a declared-and-dead
    #: figure -- the exact fault 255 exists to repair, committed inside the
    #: repair.
    #:
    #: `default_factory` because the import is function-local by this file's
    #: own rule, so the value cannot be named in a class body.
    dismissal_min_p: float = dataclasses.field(
        default_factory=lambda: _questions_mod().DEFAULT_MIN_P[
            _questions_mod().DISMISSAL.kind])
    #: TASK 255 step 1: ask D1 (`addressed`) IN SHADOW on every voice turn,
    #: writing its row and consuming nothing. OFF by default and read from
    #: 158's own declared knob name (`social.decide.KNOB_ADDRESSED`) rather
    #: than a new `BRAIN_GATE_*` spelling, because that name is what gx10-1's
    #: `brain.env` and the results files already use and a second spelling
    #: would make the two unreadable as one setting.
    #:
    #: **IT IS GATED RATHER THAN UNCONDITIONAL, AND THAT IS A COST DECISION.**
    #: This question has no candidate to bound it the way `dismissal` has a
    #: phrase, so an unconditional ask is a model call at the TURN rate --
    #: the cost 253 deliberately avoided. The knob keeps an off switch that
    #: needs no deploy, and `shadow` here means the ANSWER is unconsumed, not
    #: that the gate is in shadow mode: the two are independent.
    addressed_shadow: bool = False
    #: The floor the shadow row RECORDS, so step 3 can re-read a night of rows
    #: against the floor that was in force when they were written. Nothing
    #: reads it as a threshold yet -- `consumed` is false on every row this
    #: step writes -- and 255 step 3 is what sets it from the distribution
    #: instead of from `DEFAULT_MIN_P`'s 0.9, which came off a BINARY question
    #: (results 253 section 7.1, corrected).
    addressed_min_p: float = 0.9

    head_hold_max_chars: int = HEAD_HOLD_MAX_CHARS

    @property
    def all_names(self) -> tuple[str, ...]:
        """Canonical names union the fixup aliases, deduped, order kept.

        `rest.py:141-143` (`wake_names`): the name-gate and the floor gate's
        name bypass match the same list (`engine.py:576-579`).
        """
        seen: dict[str, None] = {}
        for name in (*self.wake_names, *self.wake_aliases):
            seen.setdefault(name.strip().lower(), None)
        return tuple(k for k in seen if k)

    @property
    def addressing_openers(self) -> tuple[str, ...]:
        """WHAT OPENS A CONVERSATION, in ONE place. 228 step 1b, 2026-10-23.

        The addressing gate matches `all_names` plus the `robot` token, and
        `/health.gates.addressing_openers` publishes it so a reader can
        explain an open -- `wake_names` cannot, because it omits the seeded
        ASR aliases and `robot`, and both live opens on gx10-1 matched
        `robot`.

        **IT IS A PROPERTY BECAUSE IT WAS TWO SPELLINGS.** The gate built the
        tuple inline and the health block built the list inline, equal
        element for element and with nothing that would go red if they
        diverged -- `a-name-two-components-both-spell` with the detector
        missing (gx10-1, 2026-10-23). Routing both through the owner is the
        cure; a test asserting two expressions equal would have been a third
        spelling of the same thing.
        """
        return (*self.all_names, _social_rows().ADDRESSING_ROBOT_TOKEN)

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> GateConfig:
        get = (os.environ if env is None else env).get
        return cls(
            presence_fresh_s=_float(get("BRAIN_GATE_PRESENCE_FRESH_S"), VOICE_PRESENCE_FRESH_S),
            presence_grace_s=_float(get("BRAIN_GATE_PRESENCE_GRACE_S"), VOICE_PRESENCE_GRACE_S),
            rest_mode=_mode(get("BRAIN_GATE_REST"), MODE_SHADOW),
            wake_names=_names(get("BRAIN_WAKE_NAMES"), DEFAULT_WAKE_NAMES),
            wake_aliases=_names(get("BRAIN_WAKE_ALIASES"), SEEDED_WAKE_ALIASES),
            rest_tau_min=_float(get("BRAIN_REST_TAU_MIN"), REST_TAU_MIN),
            rest_night_mult=_float(get("BRAIN_REST_NIGHT_MULT"), REST_NIGHT_MULT),
            rest_drowsy_at=_float(get("BRAIN_REST_DROWSY_AT"), REST_DROWSY_AT),
            rest_rest_at=_float(get("BRAIN_REST_REST_AT"), REST_REST_AT),
            rest_stir=_float(get("BRAIN_REST_STIR"), REST_STIR),
            quiet_start=_int(get("BRAIN_QUIET_START"), QUIET_START),
            quiet_end=_int(get("BRAIN_QUIET_END"), QUIET_END),
            rest_circadian=(get("BRAIN_REST_CIRCADIAN") or "").strip().lower()
            in ("1", "true", "yes", "on"),
            rest_circadian_tz=(get("BRAIN_REST_CIRCADIAN_TZ") or "").strip()
            or REST_CIRCADIAN_TZ,
            floor_mode=_mode(get("BRAIN_GATE_FLOOR"), MODE_SHADOW),
            floor_theta0=_float(get("BRAIN_FLOOR_THETA0"), FLOOR_THETA0),
            floor_classifier=(get("BRAIN_FLOOR_CLASSIFIER") or "1").strip().lower()
            not in ("0", "false", "no", "off"),
            floor_deadline_s=_float(
                get("BRAIN_FLOOR_CLASSIFY_DEADLINE_S"), FLOOR_CLASSIFY_DEADLINE_S
            ),
            floor_tier=(get("BRAIN_FLOOR_CLASSIFY_TIER") or FLOOR_CLASSIFY_TIER).strip().lower(),
            floor_max_tokens=_int(
                get("BRAIN_FLOOR_CLASSIFY_MAX_TOKENS"), FLOOR_CLASSIFY_MAX_TOKENS
            ),
            floor_n_present_fresh_s=_float(
                get("BRAIN_FLOOR_N_PRESENT_FRESH_S"), FLOOR_N_PRESENT_FRESH_S
            ),
            addressing_mode=_mode(get("BRAIN_GATE_ADDRESSING"), MODE_ENFORCE),
            presence_greet_grace_s=_float(
                get("BRAIN_PRESENCE_GREET_GRACE_S"),
                _addressing_mod().PRESENCE_GREET_GRACE_S,
            ),
            #: 255 step 3: the declared floor, not a second literal. Both
            #: sites read the one owner now; the field above says why.
            dismissal_min_p=_float(
                get("BRAIN_GATE_DISMISSAL_MIN_P"),
                _questions_mod().DEFAULT_MIN_P[_questions_mod().DISMISSAL.kind],
            ),
            #: 255: both names come from `social.decide`'s declarations and
            #: the floor's default from `questions.DEFAULT_MIN_P`, so this
            #: line adds no spelling of its own. `knob_on` is the ALLOWLIST
            #: form, so a typo leaves the ask OFF -- the safe direction here
            #: as everywhere, since the ask costs a model call per turn.
            addressed_shadow=_questions_mod().knob_on(
                get, _decide_mod().KNOB_ADDRESSED
            ),
            addressed_min_p=_float(
                get(_decide_mod().KNOB_ADDRESSED_MIN_P),
                _questions_mod().DEFAULT_MIN_P[_questions_mod().ADDRESSED.kind],
            ),
            head_hold_max_chars=_int(get("BRAIN_HEAD_HOLD_MAX_CHARS"), HEAD_HOLD_MAX_CHARS),
        )


# ------------------------------------------------------- reading the room


def _epoch(value: Any) -> float | None:
    """Seconds since the epoch from the contract's `ts`, or None.

    `docs/contracts/store.md` writes UTC ISO 8601 with milliseconds; RRRobot's
    room file carried a float, and `engine.py:88-92` already tolerated
    milliseconds. Both are accepted here so a perception process that writes
    either shape is readable, and anything else is "no-perception" -- which
    fails open.
    """
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        seconds = float(value)
        return seconds / 1000.0 if seconds > 1e12 else seconds  # tolerate ms
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        with contextlib.suppress(ValueError):
            return float(text)
        with contextlib.suppress(ValueError):
            return dt.datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()
    return None


def _count(value: Any) -> int:
    """Occupancy from either shape of the field.

    RRRobot's `room_now.people` is the roster LIST (`engine.py:98`,
    `len(people)`); the store contract's `state.room_now.people` is the count.
    A writer of either is read correctly, and anything else is zero.
    """
    if isinstance(value, bool):
        return 0
    if isinstance(value, int):
        return max(0, value)
    if isinstance(value, (list, tuple)):
        return len(value)
    with contextlib.suppress(TypeError, ValueError):
        return max(0, int(value))
    return 0


def _unknowns(room: Mapping[str, Any]) -> int:
    """`unknowns` (the store contract) or `unknown_count` (RRRobot's name)."""
    if ROOM_UNKNOWNS in room:
        return _count(room.get(ROOM_UNKNOWNS))
    # `unknown_count` is RRRobot's own name and is NOT declared in `row_keys`:
    # no writer in this repository has ever written it, so it is a legacy
    # fallback and not a key of this surface (task 36 Part J).
    return _count(room.get("unknown_count"))
#: `perception.room.HEARTBEAT_S`, TRANSCRIBED. `state.room_now` is "written
#: every tick that changes it and at least every 5 s regardless"
#: (`perception/src/perception/room.py`, `HEARTBEAT_S`), so this is the longest
#: a LIVE perception leaves the row untouched. The brain must not import
#: perception -- two packages, two venvs, `brain/pyproject.toml` -- so the
#: number is copied and `tests/rules/test_gates_room_age.py` asserts the two
#: EQUAL, where both packages import. That is the same bargain
#: `brain/body/gaze_relay.py` takes for `MAX_PULL_HZ`, and the test going red
#: the minute one of them drifts is the only reason copying is allowed.
PERCEPTION_ROOM_HEARTBEAT_S = 5.0

#: `perception.ingest_head.MAX_PULL_HZ`, TRANSCRIBED, and the CEILING rather
#: than the live rate on purpose. The deployed rate on gx10-1 is 14 Hz --
#: `PERCEPTION_PULL_HZ=14` in the unit's env, read there (not off a log line),
#: and it is `config.pull_hz` that `perception/tick.py`'s startup line prints --
#: so the live tick period is 71.4 ms. 15 Hz is the CODE constant a test can hold
#: this equal to, and it is the shorter period -- 66.7 ms -- so the bound below
#: comes out TIGHTER than the live cadence would make it. Tight is the right
#: direction: it calls a row stale sooner, and every consumer below already
#: fails that way.
PERCEPTION_MAX_PULL_HZ = 15.0

#: THE ROOM ROW'S ONE AGE BOUND, DERIVED AND NOT PICKED: 10.067 s.
#:
#: Perception ticks at `PERCEPTION_MAX_PULL_HZ` and rewrites this row at least
#: once per `PERCEPTION_ROOM_HEARTBEAT_S` whether anything changed or not. So a
#: row produced by a perception that is watching is 0-5 s old, and a row older
#: than one heartbeat means a whole heartbeat -- about 70 consecutive ticks --
#: published nothing.
#:
#: ONE missed heartbeat is not blindness: a long GC, a slow camera fetch or a
#: single failed store write can eat one. TWO consecutive missed heartbeats is
#: ~140 ticks of silence, and nothing measured on this box has produced that
#: while perception was actually looking. So the bound is two heartbeats plus
#: one tick period, the tick period being there only so that a row published
#: exactly one tick late at the boundary is not called stale by rounding.
#:
#: WHAT IT IS NOT. It is not any of the three windows the gates below are
#: GIVEN: `VOICE_PRESENCE_FRESH_S` (60 s) and `FLOOR_N_PRESENT_FRESH_S` (90 s)
#: are env-overridable gate windows with their own recorded reasons, each
#: deliberately wider than perception's cadence so that one slow heartbeat
#: cannot change a verdict; they stay as they are (task 219 step 4(b) does not
#: move a live gate's window). This is the bound for a consumer that is reading
#: the SNAPSHOT'S CONTENT -- its people, its counts, its census -- and needs to
#: know whether that content is a statement about now.
ROOM_MAX_AGE_S = 2.0 * PERCEPTION_ROOM_HEARTBEAT_S + 1.0 / PERCEPTION_MAX_PULL_HZ


@dataclasses.dataclass(frozen=True)
class RoomAge:
    """How old `state.room_now` is, from ONE reading of its `ts`.

    `why` is the word a record carries: `fresh`, `stale`, `no-row`, `no-ts`.
    `age_s` is None exactly when there is no readable `ts`, so a consumer can
    tell "the row does not say when" from "the row says, and it is old" --
    which the three readers this replaced could not.
    """

    age_s: float | None
    fresh: bool
    why: str


def room_age(
    room: Mapping[str, Any] | None, now: float, *, max_age_s: float = ROOM_MAX_AGE_S
) -> RoomAge:
    """THE ONE PLACE `state.room_now`'s AGE IS COMPUTED IN THE BRAIN.

    Task 219 step 4(b). Before this, the row's `ts` was read against a window
    in four places with three different answers to "it is stale": `read_room`
    gave none at all (so a frozen row's people and counts were served as
    current), `presence_decision` said BLIND and answered the turn,
    `n_present_from` said ONE PERSON. The arithmetic is one function now; the
    three ANSWERS are kept, because each one is deliberate and each is written
    down at its own consumer.

    Pure -- no IO, no clock of its own. `now` is the caller's wall clock, the
    same one the row's `ts` is stamped on (`perception/room.py`: "`room_now.ts`
    is the WALL CLOCK at the tick that produced the snapshot").

    A `ts` AHEAD of `now` is reported with a negative `age_s` and is `fresh`,
    which is what all three readers did before this and is left alone on
    purpose: making a future stamp stale would change a live verdict, and the
    one consumer that must refuse clock skew already refuses it for itself
    (`mind_loop/presence.CONFIRM_MAX_FRAME_SKEW_S`).
    """
    if not isinstance(room, Mapping):
        return RoomAge(None, False, "no-row")
    ts = _epoch(room.get("ts"))
    if ts is None:
        return RoomAge(None, False, "no-ts")
    age = now - ts
    return RoomAge(age, age <= max_age_s, "fresh" if age <= max_age_s else "stale")


def read_room(store: Any) -> dict[str, Any] | None:
    """`state.room_now`, or None on anything the gates must fail open over.

    **THE READER TASK 219 STEP 4(b) COLLAPSED THE SECOND SPELLING INTO.**
    `mind_loop/presence.read_room` was a byte-for-byte sibling of this function
    -- same row, same bare key, same fail-open to None, same absence of any age
    check -- and it is gone; `mind_loop/loop.py` calls this one.
    //
    **AND THE RULING SAID TWO SPELLINGS; AN AST CENSUS OF `brain/` FOUND FIVE.**
    Counted by DATAFLOW -- every `store.get("state", <room_now>)` in the
    package, not every function called `read_room` -- in
    `tests/rules/test_gates_room_age.py`, which asserts the closed set and
    fails on a sixth. The three that remain, each with why it is still its own
    read:
      * THIS ONE. The gates' reader, and `social/moment.py` routes through it.
      * `mind_loop/residents.py:present_now` -- its own read, on a BARE
        `"room_now"` literal rather than `ROOM_STATE_KEY` (the row-keys lint
        does not see it: it inspects the FIRST argument of a `.get`, which here
        is `"state"`). It DOES bound, at its own `ROOM_FRESH_S` 360 s, and
        returns `Presence(False, "room row <n>s old")`. Not collapsed by step
        4(b) -- a 360 s window and this 10 s one are different questions -- and
        owed in results 219.
      * `social/scene.py:SceneTask.compute` -- its own read, UNBOUNDED. A
        frozen row's roster is rendered into the scene as the people here now.
        The second live instance of this ruling's fault; owed in results 219,
        not fixed by step 4(b).
      * `social/scene.py:SceneTask.read` -- the same read as `compute`'s,
        taken on a worker thread for the tick (490 (3)); `compute` uses it and
        reads live only when called without one. Same row, same ruling.
    And `mind.common.read_room` is a sixth, outside this package and NOT
    collapsible: `mind/pyproject.toml` declares `dependencies = []`, so `mind`
    can import neither `brain` nor `perception`.
    //
    **IT STILL RETURNS THE ROW UNBOUNDED, AND THAT IS THE DECISION.** A stale
    row is not an absence: it is a true statement about an earlier instant, and
    some consumers need its age while others need its content. So the read and
    the bound are two named things -- this function and `room_age` above -- and
    every consumer says which it is doing. Making this function return None
    past the bound was considered and rejected: it would turn
    `presence_decision`'s recorded reason from `daemon-stale` into
    `no-perception` and would take the real `age_s` off `GateStack._room_seen`'s
    record, which is the instrument that would be read to find the next one of
    these.
    //
    **EVERY CONSUMER, AND WHAT A STALE ROW DOES AT EACH.** Seven, closed; by
    `file:symbol`, because these line numbers move.
    //
      1. `turn/gates.py:GateStack._room_seen` -- RECORD ONLY. Stale: `n_present`
         falls to the blind 1 and the row reads `fresh=False` with the true
         `age_s` beside it. Decides nothing; it is how a reader later tells a
         blind gate from an empty room.
      2. `turn/gates.py:GateStack._presence` -> `presence_decision` -- stale =>
         BLIND => respond, reason `daemon-stale`. Fail-open and deliberate
         (RRRobot `engine.py:469-479`: one stale sample "must never deafen a
         live conversation"). Window: `config.presence_fresh_s`, 60 s.
         BRIEF 745 (4): for ADDRESSING a row past room-sense's bound
         (`mind.vitals.ROOM_UNKNOWN_AFTER_S`, 60 s) is `room-unknown`
         (`_room_word`), which admits only the robot's name.
      3. `turn/gates.py:GateStack._floor` -> `n_present_from` -- stale => 1, the
         solo bypass. Deliberate, and the reason is in `n_present_from`'s own
         docstring rather than in the `engine.py:532-533` this line used to
         cite (TASK 228: those are a signature's defaults; see that docstring).
         Window: `config.floor_n_present_fresh_s`, 90 s. **SINCE TASK 228 THIS
         1 DECIDES NOTHING FOR A `voice` TURN**: the addressing gate runs after
         the floor gate and reads the roster's own freshness WORD, so an
         unreadable roster admits as "cannot tell" with its cause on the row
         instead of arriving as a count of one person nobody can see.
      4. `turn/gates.py:GateStack._floor` -> `gaze_on_robot` -- stale => False.
         Its own `FLOOR_GAZE_WINDOW_S` is 4 s, far inside `ROOM_MAX_AGE_S`, so
         a row this function would call stale can never present a gaze it would
         call fresh. "Missing data must never punish."
      5. `mind_loop/loop.py` (the presence-wake drain) ->
         `mind_loop/presence.name_ask_allowed` -- stale => REFUSE the name-ask,
         `room row <n>s old`. Bounded by `ROOM_MAX_AGE_S` as of 219 step 4(b);
         it was unbounded at the row level before, and the justification for
         treating stale as a refusal rather than as presence is at that
         function, where it belongs.
      6. `social/moment.py:MomentLoop._interesting_view` -> `interesting_view`
         -- stale => THE FROZEN SNAPSHOT IS READ AS THE VIEW RIGHT NOW and the
         held edge never breaks. **STILL UNBOUNDED.** 219 step 4(b) did not
         change it: `social/moment.py` was another agent's file in the hour
         this landed. Named here so the next reader does not have to
         rediscover it, and owed in results 219.
      7. `console/domain_views.py:objects` (BRIEF 702d) -- DISPLAY ONLY: the
         keys in `objects` lead the console's Objects page and carry
         `in_view`. Stale => a frozen row's objects are marked in view; the
         page shows each row's own `last_seen` age beside the mark.
    //
    For the record, the third spelling's consumers each bound for themselves
    where they bound at all: `mind/predict.py` at its own `ROOM_FRESH_S` 60 s,
    `mind/mood.py` at `ROOM_NOW_FRESH_S` 360 s, `mind_loop/brief.present_roster`
    at its own `ROOM_FRESH_S` 360 s, `mind/soma.py`'s room-sense band through
    `vitals.read_room_sense` at `ROOM_UNKNOWN_AFTER_S` 60 s (BRIEF 745). `mind/rhythm.py`'s
    `identities_in` takes no clock and so cannot bound at all; whether
    `rhythm.observe` bounds it downstream was not read by step 4(b) and is
    owed.
    """
    if store is None:
        return None
    try:
        row = store.get("state", ROOM_STATE_KEY)
    except Exception:
        log.debug("state.room_now read failed (fail-open)", exc_info=True)
        return None
    if not row:
        return None
    payload = row.get("json")
    return payload if isinstance(payload, dict) else None


def presence_decision(
    room: Mapping[str, Any] | None, now: float, *, fresh_s: float
) -> tuple[bool, str]:
    """(respond, reason) for a live voice turn. Pure -- no IO.

    Carried from `voice_presence_decision`, RRRobot `engine.py:91-121`:
    "Respond on EVERYTHING except the one state the bug produces: a fresh,
    camera-reachable snapshot that shows nobody at all."

    **ON A STALE ROW: respond, reason `daemon-stale`.** Fail-open, deliberate,
    unchanged by task 219 step 4(b) -- a frozen heartbeat means the robot
    cannot see, and a robot that cannot see must not refuse to answer. The age
    now comes from `room_age`, the one place the brain computes it, called with
    THIS gate's own window (`fresh_s`, 60 s by default) rather than with
    `ROOM_MAX_AGE_S`: the arithmetic is shared, the window is this gate's, and
    step 4(b) moved neither number.
    """
    if not isinstance(room, Mapping):
        return True, "no-perception"  # dev box / perception absent => never deafen
    age = room_age(room, now, max_age_s=fresh_s)
    if age.why == "no-ts":
        return True, "no-perception"
    if not age.fresh:
        return True, "daemon-stale"  # heartbeat frozen => blind => respond
    if not room.get(ROOM_CAMERA_OK, True):
        return True, "camera-dark"  # feed unreachable => blind => respond
    if _count(room.get("people")) > 0 or _unknowns(room) > 0:
        return True, "present"
    return False, "nobody-visible"


def n_present_from(room: Mapping[str, Any] | None, now: float, *, fresh_s: float) -> int:
    """Rules 3, "`n_present` source": people + unknowns, or 1 if blind.

    1 IS THE SOLO BYPASS, and the reason it is the right fallback is the
    ported rule it carries: "fail-open means SOLO means respond -- the floor
    gate must never mute a one-on-one chat over a dead perception file".

    **CITATION RE-POINTED, TASK 228:** the sentence quoted is RRRobot's
    `_floor_gate`, not a line in this tree's `engine.py` -- that file's
    532-533 are a function signature's defaults, and the citation was
    re-emitted from memory in three code comments and twice in brief 228
    before anyone opened it (brief 228's 12:07Z amendment (d)).
    those three comments now name, because it sits beside the `return 1`.

    **WHAT TASK 228 CHANGED, AND WHAT IT DID NOT.** The arithmetic here is
    untouched and still feeds `floor_score`. What moved is the AUTHORITY: for a
    `voice` turn the addressing gate decides (`GateStack._addressing`), and it
    reads `room_age(...).why` -- `fresh`, `stale`, `no-row`, `no-ts` -- so the
    fail-open is kept and its cause is on the row. The census is why: this
    bypass cleared 488 of 502 gated utterances in the week to 2026-10-22,
    because `n_present <= 1` is the ordinary state of this robot's room.

    **ON A STALE ROW: 1.** Deliberate, unchanged by task 219 step 4(b), and NOT
    the room's real count: a reader who needs to tell this 1 from a genuine
    one-person room reads `GateStack._room_seen`'s `fresh` flag beside it. The age
    comes from `room_age` with this gate's own window (`fresh_s`, 90 s by
    default).
    """
    if not isinstance(room, Mapping):
        return 1
    if not room_age(room, now, max_age_s=fresh_s).fresh:
        return 1
    return _count(room.get("people")) + _unknowns(room)
def gaze_on_robot(room: Mapping[str, Any] | None, speaker: str | None, now: float) -> bool:
    """Was the robot looked at within the 4 s window (`floor.py:48`)?

    `engine.py:581-601`: a BOUND speaker (a real name, not a raw `speaker_N`
    tag) is asked about specifically -- "is the person actually TALKING looking
    at me"; an unbound or unknown speaker falls back to the aggregate, "anyone
    looking counts -- degrade, never penalize the unresolved (plan #4)".
    Missing data is False: "missing data must never punish".
    """
    if not isinstance(room, Mapping):
        return False
    gaze = room.get("gaze")
    if not isinstance(gaze, Mapping) or not gaze:
        return False
    cutoff = now - FLOOR_GAZE_WINDOW_S

    def fresh(value: Any) -> bool:
        # Either the bare timestamp or RRRobot's `{"last_at_robot_ts": ...}`.
        if isinstance(value, Mapping):
            value = value.get("last_at_robot_ts")
        seen = _epoch(value)
        return seen is not None and seen >= cutoff

    if speaker and not speaker.lower().startswith("speaker_"):
        return fresh(gaze.get(speaker.lower(), gaze.get(speaker)))
    return any(fresh(v) for v in gaze.values())


# --------------------------------------------------------------- the names


def name_pattern(names: Sequence[str]) -> re.Pattern[str] | None:
    """One word-boundary alternation over the wake names and their aliases.

    `rest.py:99` and `floor.py:72-73`, verbatim: word-boundary and
    case-insensitive, so "'preachy' and 'reachyness' must NOT hit".
    """
    parts = [re.escape(n.strip()) for n in names if n and n.strip()]
    if not parts:
        return None
    return re.compile(r"\b(?:" + "|".join(parts) + r")\b", re.IGNORECASE)


def name_in(text: str, names: Sequence[str]) -> bool:
    pattern = name_pattern(names)
    return bool(pattern and pattern.search(text or ""))


# ------------------------------------------------------------------ rest


def is_quiet(hour: int, start: int, end: int) -> bool:
    """Wrap-aware quiet hours (`rest.py:72-85`).

    The comment there is the reason this is not the naive expression: "NB the
    naive `h >= qs or h < qe` is TRUE 24/7 for a same-day window".
    """
    start %= 24
    end %= 24
    if start == end:
        return False
    if start < end:
        return start <= hour < end
    return hour >= start or hour < end


def _zone_localtime(
    zone: str, wall_clock: Callable[[], float]
) -> Callable[[], time.struct_time]:
    """`time.localtime` in `zone` rather than the process's zone.

    An unknown zone falls back to `REST_CIRCADIAN_TZ` with a warning: a typo in
    the env file must not stop the brain from booting.
    """
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

    try:
        tz = ZoneInfo(zone)
    except (ZoneInfoNotFoundError, ValueError):
        log.warning("rest: unknown BRAIN_REST_CIRCADIAN_TZ %r; using %s",
                    zone, REST_CIRCADIAN_TZ)
        tz = ZoneInfo(REST_CIRCADIAN_TZ)

    def localtime() -> time.struct_time:
        return dt.datetime.fromtimestamp(wall_clock(), tz).timetuple()

    return localtime


class RestScalar:
    """Wakefulness `W` in [0, 1], its hysteresis, and the frames it earns.

    Rules 6, `rest.py`. "ONE boolean, `resting` ... flips only the genuinely
    binary things: the name-gate, eyes fully off" -- everything else reads
    `depth`. `W *= exp(-dt/tau)` per tick, snaps to 1.0 on interaction.

    Time comes from the injected `Clock` (monotonic, and a `ManualClock` in the
    tests); the hour of day for quiet hours comes from `localtime`, which is
    separate because a monotonic clock has no wall time in it.
    """

    def __init__(
        self,
        config: GateConfig,
        clock: Clock,
        *,
        localtime: Callable[[], time.struct_time] | None = None,
        wall_clock: Callable[[], float] | None = None,
    ) -> None:
        self.config = config
        self.clock = clock
        #: Wall seconds, for the one thing measured across a restart: the
        #: elapsed time in `load`, and (A6, knob on) the circadian hour.
        #: Everything else here is monotonic.
        self.wall_clock: Callable[[], float] = wall_clock or time.time
        #: Knob off: the process zone, as it always was (byte-identical). Knob
        #: on and nothing injected: the wall clock read in `rest_circadian_tz`,
        #: because the process zone on gx10-1 is UTC. An injected `localtime`
        #: (the tests) wins either way.
        if localtime is not None:
            self.localtime = localtime
        elif config.rest_circadian:
            self.localtime = _zone_localtime(config.rest_circadian_tz, self.wall_clock)
        else:
            self.localtime = time.localtime
        self.w = 1.0
        self.resting = False
        #: None until the first tick. A `LoopClock` has no time before the
        #: loop is running and this object is built at startup, so the first
        #: tick is the one that establishes the base rather than decaying
        #: against a zero.
        self.last_tick: float | None = None
        self.since = 0.0
        self.last_reset_reason = "boot"
        #: BRIEF 467 (3): THE CAUSE OF THE LAST `resting` FLIP, which the rest
        #: beat names: `decay` for W falling into rest, the wake's or stir's
        #: reason for coming up out of it, `self-doze:<variant>` for the tool.
        #: `last_reset_reason` is "boot" after every restart until a wake, so
        #: 462's four beats all read "(boot)" -- the 19:32 stir among them.
        #: `_cause` is what moved W in the call now running; `flip_cause` is
        #: kept in `state.rest` and survives a restart.
        self._cause = REST_CAUSE_DECAY
        self.flip_cause: str | None = None
        #: BRIEF 459: the last WAKE's cause and its monotonic instant, for
        #: `/health.body.rest_watch.last_wake` (a stir, a doze and the boot are
        #: not wakes, so `last_reset_reason` cannot answer it).
        self.last_wake_reason: str | None = None
        self.last_wake_at: float | None = None
        #: BRIEF 459: the latch under `quiet`. Set by `_latch_quiet` once depth
        #: reaches `QUIET_DEPTH`; cleared ONLY by `wake` (or 637's `_self_wake`)
        #: lifting W above the drowsy line. See `quiet`.
        self._quiet_latched = False
        #: Pending ("wake"|"stir"|"surface"|"settle", reason) for the next frame.
        self._event: tuple[str, str] | None = None
        #: (quantized depth, resting) as last broadcast, for the change gate.
        self._sent: tuple[float, bool] | None = None
        self._sent_at = 0.0
        #: BRIEF 618: `state.rest` as this scalar last wrote it (`save`) or
        #: restored it (`load`) -- this object is its sole writer, so this IS
        #: the row the store holds, and `mind_say`'s resting read is answered
        #: from it (`rest_row`) instead of a `get` on the loop. None: no row.
        self.saved: dict[str, Any] | None = None
        #: `self_block.py:228-252`: the 90 s groggy window after a wake-from-rest.
        self.woke_from_rest_at = 0.0
        #: Task 43 Part B.3: ("doze"|"drowsy", armed_at) or None -- the one-shot
        #: self-doze the `rest` tool arms and `GateStack.on_terminal` consumes.
        self._doze_intent: tuple[str, float] | None = None
        #: BRIEF 637 (1): the sleep need, built awake, spent resting.
        self.need = REST_NEED_START
        #: BRIEF 637 (5): called as `on_woke(how, reason, who)` when a wake
        #: SHOWS -- `WOKE_RESTED` for surfacing by itself with the need spent,
        #: `WOKE_GROGGY` for a trigger out of deep sleep; a wake out of a doze
        #: calls nothing. The app binds it to the mood's fast layer
        #: (`mind.mood.woke_row`). Never allowed to raise into the scalar.
        self.on_woke: Callable[[str, str, str | None], Any] | None = None
        #: BRIEF 637: the last wake that showed, ("rested"|"groggy", instant).
        self.last_woke: tuple[str, float] | None = None
        self.self_wakes = 0

    # -- dynamics ---------------------------------------------------------

    @property
    def enabled(self) -> bool:
        """`rest.py:147-150`: "knob off => held awake (flipping off wakes it)"."""
        return self.config.rest_mode != MODE_OFF

    @property
    def depth(self) -> float:
        """`rest.py:207-214`: clamp((drowsy - W) / (drowsy - rest_at), 0, 1)."""
        if not self.enabled:
            return 0.0
        span = max(1e-6, self.config.rest_drowsy_at - self.config.rest_rest_at)
        return max(0.0, min(1.0, (self.config.rest_drowsy_at - self.w) / span))

    @property
    def sleep_depth(self) -> float:
        """BRIEF 637 (2): how far below the resting line W has fallen while
        resting, `(rest_at - W) / rest_at` in [0, 1]; 0 when not resting.
        `depth` saturates at 1.0 on the line, so it cannot tell a doze from
        the night's sleep; this does."""
        if not self.enabled or not self.resting:
            return 0.0
        rest_at = max(1e-6, self.config.rest_rest_at)
        return max(0.0, min(1.0, (rest_at - self.w) / rest_at))

    @property
    def deep(self) -> bool:
        """BRIEF 637 (2): resting at or past `REST_DEEP_AT` -- the night's sleep."""
        return self.sleep_depth >= REST_DEEP_AT

    def need_spend_factor(self) -> float:
        """BRIEF 637 (1): the share of the day's spending rate the hour allows.

        1 by day; down linearly to 0 at `REST_NEED_HOLD_MULT` of the same
        divisor the decay reads (`tau_mult`), 0 above it. No clock of its own:
        the night is the curve's."""
        mult = self.tau_mult()
        span = max(1e-6, REST_NEED_HOLD_MULT - 1.0)
        return max(0.0, min(1.0, (REST_NEED_HOLD_MULT - mult) / span))

    def doze_floor(self) -> float:
        """BRIEF 637 (2): the lowest W a rest falls to now -- `REST_DOZE_FLOOR_W`
        by day, nothing at night, between them with the spend factor."""
        return REST_DOZE_FLOOR_W * self.need_spend_factor()

    @property
    def asleep(self) -> bool:
        """**TASK 171 STEP 2: THE ONE PREDICATE EVERY PRODUCER READS.**

        Ryan, 2026-10-14 08:3xZ (RYAN-DECISIONS 67), verbatim: *"it also
        shouldn't make bids for attention (brightening its eyes or moving)
        while asleep, sleep should supress those things"*.

        Three readers disagreed before this: `bid.py:316` called it resting
        only at `rest_factor() <= 0.0` (depth EXACTLY 1.0), `submit.py:139-140`
        at any `rest_factor < 1.0` (any depth), and the eyes and idle motion
        carry their own fades -- so a DOZING robot still glanced, brightened
        and moved, which is what he saw. The predicate lives here because this
        object IS the rest state: `resting` is the hysteretic boolean (`rules
        6`: "ONE boolean ... flips only the genuinely binary things") and
        `depth` is the continuous sink, and asleep is either of them.

**`resting` ALONE, AND NOT `or depth > 0.0`** (decision 69, the
        planning session's ruling on gx10-1's reading, 2026-10-14; the default
        pending Ryan's own word). The first cut was any depth, because brief
        171 step 2 asked for it and `submit.py` documents its own door that
        way -- **and that door had never shut**: `rest_factor()` returned 1.0
        at every depth for the life of the box, so `float(rest_factor) >= 1.0`
        was always open and the any-depth semantics never once executed (0 of
        1,951 `social.submit` rows shut on `resting`). A comment is not a
        precedent. Three doors switching on across the dozing band would have
        been a behaviour he has never seen, in a stretch 20.2 minutes long at
        the shipped tau (`body/gaze_policy.py:205-219`'s own figure for `W`
        0.21 -> 0.15) that the same file calls "precisely the stretch he is
        watching". His words -- "While asleep, it shouldn't wake up to act",
        and sleep "should supress those things" -- reach sleep and not
        drowsiness.

        So the line is the rest gate's own boolean, which is ALSO what the
        gaze side reads, leaving ONE notion of asleep in the tree rather than
        two 20.2 minutes apart. Below it the continuous scaling does the work,
        exactly as `gaze_policy.py:205-219` argues for itself: `depth` reaches
        1.0 at `W == rest_at` and `resting` turns true just below, so the
        gradient hands over to the stop at the same W.

        Knob off reads AWAKE, as `enabled` does everywhere: "knob off => held
        awake".

        **THIS IS NOT the glance fade.** s2.3's idle motion scales with depth
        through `rest_factor` and keeps doing so -- the brief's one motion that
        remains. What this predicate gates is every BID: the answer path's
        rungs, the initiate drain, the act funnel, the mood push.

        **WHAT WAS REVERSED, kept because the reversal is the lesson.** This
        docstring argued the any-depth reading in bold until 2026-10-14 and the
        line below it had already been changed to `resting` alone -- a comment
        asserting a ruling its own code no longer implemented, which is this
        repo's stale-claim fault inside the predicate the fault is about
        (gx10-1 read it on the live tree at the publish and said so; corrected
        here). Two things it was right about, and a reader touching this line
        still needs both:

        * **the band is 20.2 minutes.** `body/gaze_policy.py:205-219` works out
          that `depth` reaches 1.0 exactly at `W == rest_at` and `resting`
          turns true just below, so the gaze side's `resting` and full depth
          coincide, and at the shipped tau the robot spends 20.2 minutes
          decaying from `W` 0.21 to 0.15. That file calls the same stretch
          "precisely the stretch he is watching". Under this predicate the
          robot is AWAKE for all of it -- it glances, brightens and may bid --
          and goes quiet at full sleep.
        * **the precedent for the broad reading is UNTESTED BY CONSTRUCTION**
          (gx10-1's finding). `submit.py` documented its door as any-depth,
          which is why the first cut aligned with it rather than inventing a
          threshold -- and that door had never shut: `rest_factor()` returned
          1.0 at every depth for the life of the box, so the comparison was
          always open and the documented semantics never once executed, 0 of
          1,951 `social.submit` rows. A comment is not a precedent, which is
          the same lesson twice over in one predicate.

        **Ryan may widen it** ("quiet while dozing too"); that is the question
        put beside the `Follow` one in results 171 section 9, since they are
        the same question twice -- how much of the twenty minutes before sleep,
        and how much of sleep itself, should still look awake. Widening it is
        now one token HERE and nothing else: decision 69 moved
        `submit.py`'s second expression over the same quantity onto this
        predicate, so there is one place left to change.
        """
        return self.enabled and self.resting

    @property
    def quiet(self) -> bool:
        """**BRIEF 459: THE ONE LATCHED PREDICATE EVERY BID'S DOOR READS.**

        Ryan, decision 176: "once the eyes start blinking off, it should stop
        making bids". THE CONTRACT, for every reader (the answer path, the act
        funnel, social submit, the scene pass, the proposer and deliverer, the
        gate's robot-trigger backstop, the arrival glance, explore and
        face-follow; and 452's wordless answers, 455's openings, 457's passes
        and 458's attention, which are to read THIS and nothing else):

        * TRUE from `depth >= QUIET_DEPTH` (0.3, the eyes' heavy-blink stage:
          `body/shell/eyes.py:HEAVY_BLINK_DEPTH`, held equal by test), and
          therefore through all of `resting`.
        * LATCHED: once true it stays true until `wake` lifts W above
          `rest_drowsy_at` (the drowsy line). Nothing else clears it -- not a
          `stir` (an overheard line still adds its 0.15 and shows its ember),
          not W drifting back over the resting exit, not `surface`/`settle`.
          The robot counts as awake again only by a wake -- his, or (BRIEF
          637) its own once the sleep need is spent (`_self_wake`, cause
          `rested`).
        * A wake is HIS: `on_terminal` wakes only on a `WAKE_TRIGGERS` run
          (voice, web, a presence greeting), the early wake on an admitted turn
          of his, and the arrival wake (`GateStack.wake_now`). A run the robot
          started itself does not wake it, spoken or not.
        * Knob off (`BRAIN_GATE_REST=off`) reads NOT quiet, as `enabled` does
          everywhere ("knob off => held awake").
        * A pure read: never raises, never moves W. A reader with no scalar
          reads NOT quiet (the robot's default is to be available).

        `asleep` (full sleep) stays the predicate of the things that are SLEEP
        rather than bids: the head's centred sleep pose, the mood push, DOZE.
        """
        if not self.enabled:
            return False
        return self._quiet_latched or self.resting or self.depth >= QUIET_DEPTH

    def _latch_quiet(self) -> None:
        """Set the latch if the depth has reached the quiet line. Never clears."""
        if self.enabled and (self.resting or self.depth >= QUIET_DEPTH):
            self._quiet_latched = True

    def tau_mult(self) -> float:
        """The divisor on tau now. Knob off: today's one step (`rest_night_mult`
        inside quiet hours, else 1). Knob on: `circadian_mult` at local hour."""
        now = self.localtime()
        if self.config.rest_circadian:
            return circadian_mult(now.tm_hour + now.tm_min / 60.0 + now.tm_sec / 3600.0)
        if is_quiet(now.tm_hour, self.config.quiet_start, self.config.quiet_end):
            return max(1.0, self.config.rest_night_mult)
        return 1.0

    def wake_ceiling(self) -> float:
        """What a wake lifts W to (A6). 1.0 with the knob off or the scalar
        disabled; on, `1 - (1 - CEILING_MIN) * (mult - 1) / (peak - 1)`,
        never under `rest_drowsy_at + CEILING_MARGIN` and never over 1."""
        if not self.config.rest_circadian or not self.enabled:
            return 1.0
        peak = max(m for _, m in REST_CIRCADIAN_CURVE)
        mult = self.tau_mult()
        ceiling = 1.0 - (1.0 - REST_CIRCADIAN_CEILING_MIN) * (mult - 1.0) / (peak - 1.0)
        floor = self.config.rest_drowsy_at + REST_CIRCADIAN_CEILING_MARGIN
        return max(0.0, min(1.0, max(ceiling, floor)))

    def tau_s(self) -> float:
        """`rest.py:151-153`: tau in seconds, floored at 60 s, halved at night
        (A6, knob on: divided by the circadian curve instead)."""
        tau = max(REST_TAU_FLOOR_S, self.config.rest_tau_min * 60.0)
        mult = self.tau_mult()
        if mult != 1.0:
            tau /= mult
        return tau

    def tick(self, now: float | None = None) -> None:
        now = self.clock.now() if now is None else now
        # clock guard: never relax backwards, and never against a base that
        # was never set.
        dt = 0.0 if self.last_tick is None else max(0.0, now - self.last_tick)
        self.last_tick = now
        if not self.enabled:
            self.w = 1.0
            self._quiet_latched = False
            self._recompute(now)
            return
        was = self.w
        self.w = max(0.0, min(1.0, self.w * math.exp(-dt / self.tau_s())))
        #: BRIEF 637 (2): a rest by day is a doze -- W stops at the floor (and
        #: one already under it, by the `rest` tool, is never raised by it).
        if self.resting:
            self.w = max(self.w, min(was, self.doze_floor()))
        self._advance_need(dt)
        self._cause = REST_CAUSE_DECAY
        self._recompute(now)
        #: BRIEF 637 (1): the need spent, the robot surfaces by itself.
        if self.resting and self.need <= 0.0:
            self._self_wake(now)

    def _advance_need(self, dt: float) -> None:
        """BRIEF 637 (1): build while not resting, spend while resting (by the
        hour's spend factor). The state over `dt` is the state before this
        tick's recompute, as the decay's is."""
        if dt <= 0.0:
            return
        if self.resting:
            rate = self.need_spend_factor() / max(1.0, REST_NEED_SPEND_MIN * 60.0)
            self.need = max(0.0, self.need - rate * dt)
        else:
            self.need = min(1.0, self.need + dt / max(1.0, REST_NEED_BUILD_MIN * 60.0))

    def _self_wake(self, now: float) -> None:
        """BRIEF 637 (1, 5): up through `rest_at + HYST_BAND` on its own, to
        what a wake grants at this hour, its cause `rested`, and the small
        lift. The quiet latch clears as for any wake over the drowsy line, so
        the inner life and its passes are open again."""
        self.w = max(self.w, self.wake_ceiling()) if self.config.rest_circadian else 1.0
        self.last_tick = now
        self.last_reset_reason = REST_CAUSE_RESTED
        self.last_wake_reason = REST_CAUSE_RESTED
        self.last_wake_at = now
        self.woke_from_rest_at = now
        self._event = ("wake", REST_CAUSE_RESTED)
        if self.w > self.config.rest_drowsy_at:
            self._quiet_latched = False
        self._cause = REST_CAUSE_RESTED
        self.self_wakes += 1
        self._recompute(now)
        self._woke(WOKE_RESTED, REST_CAUSE_RESTED, None, now)

    def _woke(self, how: str, reason: str, who: str | None, now: float) -> None:
        """BRIEF 637 (5): record how a wake showed and hand it to `on_woke`."""
        self.last_woke = (how, now)
        hook = self.on_woke
        if hook is None:
            return
        try:
            hook(how, reason, who)
        except Exception:  # noqa: BLE001 - a feeling never costs the wake
            log.warning("rest: the %s wake was not felt", how, exc_info=True)

    def wake(self, reason: str, now: float | None = None, *,
             who: str | None = None) -> None:
        """`rest.py:157-170`. Full reset; an event only if there was a doze.

        A6, knob on: "full" is the circadian `wake_ceiling` (0.6 at 03:00),
        and a wake never LOWERS W -- a robot at 0.8 woken at 01:00 stays at
        0.8 -- so it is `max(W, ceiling)`. Knob off the ceiling is 1.0 and this
        is today's `W = 1.0` exactly.
        """
        now = self.clock.now() if now is None else now
        #: BRIEF 637 (5): out of deep sleep a trigger is groggy; out of a doze
        #: it is neither. Read before W moves.
        groggy = self.enabled and self.deep
        if self.resting or self.depth > 0.0:
            self._event = ("wake", reason)
            self.woke_from_rest_at = now
        self.w = max(self.w, self.wake_ceiling()) if self.config.rest_circadian else 1.0
        self.last_tick = now
        self.last_reset_reason = reason
        self.last_wake_reason = reason
        self.last_wake_at = now
        #: BRIEF 459: the ONLY place the quiet latch clears, and only when the
        #: wake lifted W above the drowsy line (A6's ceiling is floored there
        #: plus a margin, so every wake does today).
        if self.w > self.config.rest_drowsy_at:
            self._quiet_latched = False
        self._cause = reason
        self._recompute(now)
        if groggy:
            self._woke(WOKE_GROGGY, reason, who, now)

    def stir(self, reason: str, now: float | None = None) -> None:
        """`rest.py:172-180`: "lighten the sleep, don't wake".

        BRIEF 459: the latch is taken BEFORE W rises, so a stir out of the
        quiet band leaves `quiet` true: a stir never reopens the doors.
        """
        now = self.clock.now() if now is None else now
        self._latch_quiet()
        self.w = max(0.0, min(1.0, self.w + self.config.rest_stir))
        self.last_tick = now
        self._event = ("stir", reason)
        self._cause = reason
        self._recompute(now)

    def surface(self, reason: str) -> None:
        """`rest.py:182-189`: a deliberative wake half-rouses. W untouched."""
        if self.resting:
            self._event = ("surface", reason)

    def settle(self, reason: str) -> None:
        """`rest.py:191-195`: the deliberation ended without speech."""
        if self.resting:
            self._event = ("settle", reason)

    # -- the self-doze (task 43 Part B.3) ---------------------------------

    def request_doze(self, variant: str = "doze", now: float | None = None) -> str:
        """Arm the one-shot doze the terminal hook applies. `rest.py:67-78`.

        WHY THIS IS AN INTENT AND NOT A SINK. The old app's tool docstring
        states the catch it solves (`RRRobot/brain/reachyd/tools/rest.py:4-8`):
        "a run that SPOKE triggers the LATE wake-reset in engine._finalize
        (W->1) -- which would snap the body awake the instant 'okay, night
        night' finished". This brain has that same late reset, in
        `GateStack.on_terminal` (`wake("spoke")`), so a tool that lowered `W`
        directly would be undone by its own acknowledgement. The intent is
        armed here and honoured there, in place of that wake.

        The old app kept the handshake in a FILE because the tool could run in
        a stateless MCP subprocess. Here the executor runs in the brain's own
        process, on the very `RestScalar` the gate stack ticks, so the intent
        is an attribute -- and the TTL still applies, because the reason for it
        (a run that died between the arm and the terminal) is unchanged.
        """
        variant = "drowsy" if str(variant).strip().lower() == "drowsy" else "doze"
        self._doze_intent = (variant, self.clock.now() if now is None else float(now))
        return variant

    def consume_doze_intent(self, now: float | None = None) -> bool:
        """Honour an armed doze, if it is fresh. `rest.py:233-254`.

        "The intent is ALWAYS consumed (deleted); a stale one ... is dropped."
        Returns whether a doze was applied, so the caller knows to skip its
        own wake.
        """
        intent, self._doze_intent = self._doze_intent, None
        if intent is None:
            return False
        variant, armed_at = intent
        now = self.clock.now() if now is None else float(now)
        if now - armed_at > DOZE_INTENT_TTL_S:
            log.info("rest: a self-doze intent armed %.0f s ago is stale; ignored",
                     now - armed_at)
            return False
        self._apply_doze(variant, now)
        return True

    def _apply_doze(self, variant: str, now: float) -> None:
        """`rest.py:256-271`, verbatim in effect.

        "'doze' -> into the resting band (depth 1, eyes off, name-gate on);
        'drowsy' -> halfway down the ramp (visibly sleepy, still awake). Only
        ever LOWERS W -- a sink never wakes -- and does NOT lock: normal
        decay/name-gate/stir take over from here."
        """
        drowsy = self.config.rest_drowsy_at
        rest_at = self.config.rest_rest_at
        target = (drowsy + rest_at) / 2.0 if variant == "drowsy" else max(0.0, rest_at * 0.5)
        self.w = max(0.0, min(self.w, target))
        self.last_tick = now
        self.last_reset_reason = f"self-doze:{variant}"
        if variant != "drowsy":
            # `rest.py:269`: "the deliberate lie-down sigh (not a startle)".
            self._event = ("settle", "self-doze")
        self._cause = f"self-doze:{variant}"
        self._recompute(now)

    def _recompute(self, now: float) -> None:
        """`rest.py:197-205`: the hysteresis band, and only here."""
        was = self.resting
        rest_at = self.config.rest_rest_at
        if self.resting:
            self.resting = self.w < rest_at + HYST_BAND
        else:
            self.resting = self.w < rest_at
        if self.resting != was:
            self.since = now
            self.flip_cause = self._cause or REST_CAUSE_DECAY
        self._latch_quiet()

    # -- the frame --------------------------------------------------------

    def take_frame(self, now: float | None = None) -> Frame | None:
        """`rest.py:235-255`: emit on an event, a `resting` flip, or a depth
        step; else the 60 s keepalive while the body is down; else None.
        Consumes the pending event.
        """
        now = self.clock.now() if now is None else now
        depth = round(self.depth, 2)
        event = self._event
        self._event = None
        if event is None and self._sent is not None:
            sent_depth, sent_resting = self._sent
            unchanged = (
                sent_resting == self.resting and abs(sent_depth - depth) < FRAME_DEPTH_STEP
            )
            if unchanged:
                down = depth > 0.0 or self.resting
                if not down or (now - self._sent_at) < FRAME_KEEPALIVE_S:
                    return None
        self._sent = (depth, self.resting)
        self._sent_at = now
        return frames.rest(
            depth, self.resting, event[0] if event else None, event[1] if event else "",
            #: BRIEF 637: on every frame (0 when not resting), so the body
            #: knows from the first drowsy frame that this brain tells a doze
            #: from deep sleep.
            sleep=self.sleep_depth,
        )

    # -- persistence (`docs/contracts/store.md`, `state.rest`) -------------

    def snapshot(self) -> dict[str, Any]:
        #: `docs/contracts/store.md`: "All timestamps are UTC ISO 8601 with
        #: milliseconds". Spelled here rather than imported from the store so
        #: the gates keep no import edge onto it.
        now = dt.datetime.now(dt.UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")
        return {
            "w": round(self.w, 4),
            "resting": self.resting,
            "depth": round(self.depth, 4),
            "ts": now,
            "reason": self.last_reset_reason,
            #: BRIEF 459: the latch survives a restart mid-nap.
            "quiet": self.quiet,
            #: BRIEF 467 (3): what caused the last `resting` flip (the rest
            #: beat's label); None before the first flip this row has seen.
            "cause": self.flip_cause,
            #: BRIEF 637: the sleep need and how far under the line it sleeps.
            "need": round(self.need, 4),
            "sleep": round(self.sleep_depth, 4),
        }

    def save(self, store: Any, *, writer: str = WRITER,
             row: dict[str, Any] | None = None) -> None:
        """Sole writer of `state.rest` (`rest.py:17-18`). Never raises.

        BRIEF 917 (1): `row` is the snapshot its caller took on the loop, so
        the write itself can be made on the store's writer (`RestWatcher.
        tick`); None takes it here, as before."""
        if store is None:
            return
        if row is None:
            row = self.snapshot()
        try:
            store.set("state", REST_STATE_KEY, {"json": row}, writer=writer)
        except Exception:
            log.debug("state.rest write failed", exc_info=True)
            return
        #: BRIEF 618: refreshed by the write that changes the row, after it
        #: landed (a refused write leaves the store's row, and so this, as was).
        self.saved = row

    def rest_row(self) -> dict[str, Any] | None:
        """BRIEF 618: a copy of `state.rest` as the store holds it, from memory."""
        return None if self.saved is None else dict(self.saved)

    def load(self, store: Any) -> None:
        """Restore W and `resting` across a restart, decayed to now.

        `rest.py:257-282`, "survive a reachyd restart mid-doze". The stored
        `ts` is wall time and `clock.now()` is monotonic, so the elapsed time
        is measured in wall time and then applied to the scalar; a clock that
        went backwards is treated as no elapsed time at all.
        """
        if store is None:
            return
        try:
            row = store.get("state", REST_STATE_KEY)
            payload = (row or {}).get("json")
            if not isinstance(payload, Mapping):
                return
            #: BRIEF 618: the row as read, before anything here decays it.
            self.saved = dict(payload)
            self.w = max(0.0, min(1.0, float(payload.get("w", 1.0))))
            self.resting = bool(payload.get("resting", False))
            self._quiet_latched = bool(payload.get("quiet", False)) and self.enabled
            cause = payload.get("cause")
            self.flip_cause = cause if isinstance(cause, str) and cause else None
            try:
                need = float(payload.get("need", REST_NEED_START))
            except (TypeError, ValueError):
                need = REST_NEED_START
            self.need = need if 0.0 <= need <= 1.0 else REST_NEED_START
            saved = _epoch(payload.get("ts"))
            if saved is not None and self.enabled:
                elapsed = max(0.0, self.wall_clock() - saved)
                was = self.w
                self.w = max(0.0, min(1.0, self.w * math.exp(-elapsed / self.tau_s())))
                if self.resting:
                    self.w = max(self.w, min(was, self.doze_floor()))
                self._advance_need(elapsed)
            with contextlib.suppress(RuntimeError):
                self.last_tick = self.clock.now()
            self._recompute(self.last_tick or 0.0)
        except Exception:
            log.debug("state.rest read failed; starting awake", exc_info=True)


def rest_gate_decision(text: str, resting: bool, names: Sequence[str]) -> tuple[str, str]:
    """(action, reason) for a live voice turn. Pure -- no IO.

    `rest.py:59-69`, carried: "action in {pass, wake, stir}: pass = not resting
    (gate inert); wake = its name was spoken (respond); stir = overheard speech
    while resting (no reply turn, lighten sleep)".
    """
    if not resting:
        return "pass", "not-resting"
    if name_in(text, names):
        return "wake", "name-heard"
    return "stir", "resting-no-name"


# ------------------------------------------------------------------ floor


@dataclasses.dataclass(frozen=True, slots=True)
class FloorScore:
    """One utterance's deterministic read (`floor.py:60-68`)."""

    a: float
    theta: float
    margin: float
    name_hit: bool
    solo: bool


def floor_score(
    *,
    name_hit: bool,
    n_present: int,
    n_speakers: int,
    engagement: float,
    gaze: bool,
    theta0: float,
) -> FloorScore:
    """`floor.py:80-95`, carried verbatim in shape and constants.

    "The name is an absolute bypass (a pull that clears the damper IS the
    address); solo is flagged for the caller's fast-path ... Otherwise: A =
    engagement + gaze evidence, theta = baseline + a soft-saturating rise with
    room busyness (tanh -- NO hard cap, NO ratchet)."
    """
    if name_hit:
        return FloorScore(a=1.0, theta=0.0, margin=1.0, name_hit=True, solo=False)
    solo = n_present <= 1
    a = FLOOR_W_E * engagement + FLOOR_W_GAZE * (1.0 if gaze else 0.0)
    load = FLOOR_W_SPEAKERS * max(0, n_speakers - 1) + FLOOR_W_PRESENT * max(0, n_present - 1)
    theta = theta0 + (FLOOR_THETA_MAX - theta0) * math.tanh(load)
    return FloorScore(a=a, theta=theta, margin=a - theta, name_hit=False, solo=solo)


class FloorTracker:
    """The heard-voices window, the engagement decay, and the overheard ring.

    `floor.py:98-171`. In-memory only, and that is a rule: "wrong-for-seconds
    beats stale-forever (plan #12)".
    """

    def __init__(self) -> None:
        self._heard: dict[str, float] = {}
        self.engaged_with: str | None = None
        self.engaged_at: float = 0.0
        #: Rules 7, "Overheard ring": maxlen 40. The mirror to a JSONL file is
        #: dropped; this slice keeps the ring and nothing reads it yet.
        self.overheard: deque[dict[str, Any]] = deque(maxlen=OVERHEARD_RING)

    def observe(self, speaker: str, now: float) -> None:
        """`floor.py:139-147`: every heard voice, "including the cross-talk
        we're about to DROP -- because the busyness signal must see speech that
        never persists (observe-not-log, plan #1)".
        """
        self._heard[speaker] = now
        cutoff = now - FLOOR_OBSERVE_PRUNE * FLOOR_OBSERVE_WINDOW_S
        for key in [k for k, ts in self._heard.items() if ts < cutoff]:
            del self._heard[key]

    def n_speakers(self, now: float) -> int:
        """Distinct voices heard inside the 45 s window (`floor.py:149-152`)."""
        return sum(1 for ts in self._heard.values() if now - ts <= FLOOR_OBSERVE_WINDOW_S)

    def engaged(self, ident: str | None, now: float) -> None:
        """Mark a SPOKEN exchange. Called on FINAL only (`engine.py:1483-1490`):
        "a SILENT decline or an abort is not an exchange"."""
        if ident:
            self.engaged_with = ident
            self.engaged_at = now

    def engagement(self, ident: str | None, now: float) -> float:
        """`floor.py:163-170`: exp(-dt/25) iff `ident` is the engaged addressee.

        "A different speaker gets no credit (they need the name or gaze); this
        is conversation-mode/follow-up behavior as a decay, not a timed mode."
        """
        if not ident or ident != self.engaged_with or not self.engaged_at:
            return 0.0
        return math.exp(-max(0.0, now - self.engaged_at) / FLOOR_TAU_E_S)

    def overhear(self, text: str, speaker: str | None, now: float) -> None:
        self.overheard.append({"ts": now, "speaker": speaker, "text": (text or "")[:200]})


def _classifier_user_message(
    text: str,
    *,
    names: Sequence[str],
    n_present: int,
    n_speakers: int,
    gaze: bool,
    engaged_with: str | None,
    engaged_ago_s: float | None,
    tail: Sequence[str] = (),
    overheard: Sequence[str] = (),
) -> str:
    """The classifier's user turn, carried from `engine.py:655-671`.

    Same six parts in the same order: the utterance (200 chars), who is
    present and how many voices, whether anyone is looking, when the robot
    last spoke and to whom, the recent exchange, and the recent nearby talk.
    """
    who = ", ".join(names) if names else str(n_present)
    if engaged_with and engaged_ago_s is not None:
        spoke = f"{CANONICAL_NAME} last spoke {int(engaged_ago_s)}s ago to {engaged_with}."
    else:
        spoke = f"{CANONICAL_NAME} has not spoken to anyone recently."
    exchange = "Recent exchange:\n" + "\n".join(tail) if tail else ""
    nearby = (
        f"Recent nearby talk (not addressed to {CANONICAL_NAME}): "
        + " · ".join(f'"{t}"' for t in overheard)
        if overheard
        else ""
    )
    parts = (
        f'Utterance: "{(text or "").strip()[:200]}"',
        f"People present: {who}   Distinct voices in this exchange: {n_speakers}",
        f"Someone looking at {CANONICAL_NAME}: {'yes' if gaze else 'no'}",
        spoke,
        exchange,
        nearby,
    )
    return "\n".join(p for p in parts if p)


def parse_verdict(payload: Any) -> str | None:
    """RESPOND -> respond; ACKNOWLEDGE and SILENT -> ambient; anything else None.

    `engine.py:673-679`: "ACKNOWLEDGE folds to ambient -- the cue was cut for
    v1", and an unparseable reply takes the margin path. The `.split()[0]` and
    the punctuation strip are carried because a schema-constrained reply is not
    a guarantee, only a strong hint.
    """
    if isinstance(payload, Mapping):
        payload = payload.get("verdict")
    word = (str(payload or "").split() or [""])[0].upper().strip(".,!:\"'")
    if word == "RESPOND":
        return VERDICT_RESPOND
    if word in ("ACKNOWLEDGE", "SILENT"):
        return VERDICT_AMBIENT
    return None


# -------------------------------------------------------- structural silence

#: Strip leading `[EMOTION:...]` / `[LOOK:...]` action tags before classifying
#: (`engine.py:126`, `_LEADING_TAGS_RE`).
LEADING_TAGS_RE = re.compile(r"^(?:\[[^\]]*\]\s*)+")
#: **And the persona's own `SAY:` cue** (task 11 addendum). The port note said
#: to "drop if the new wake grammar has no `SAY:`" -- but `prompts/AGENTS.md`
#: line 175 still spells the decline `SAY: STAY_SILENT`, and Part F measured
#: what that costs: "Went to sleep." produced exactly those bytes in both arms,
#: `classify_head` read the cue as prose, the head-hold released on the first
#: delta, and **the robot said "SAY: STAY_SILENT" out loud** -- 2.32 s of PCM
#: on `re94a637bd4ae`'s `turn_marks` row. The cue is the model's grammar
#: whatever the port note hoped, so the classifier reads it.
#:
#: The cue is spelled as `emotion_tags.SAY_PREFIX_RE` spells it -- `SAY`, any
#: horizontal space, a colon -- and a test asserts the two agree on the bytes
#: Part F caught, because two spellings of "the persona's cue" drifting apart
#: is how the head hold and the speaker came to disagree in the first place.
#: It is matched case-insensitively, and since 2026-09-06 (task 13 Part C
#: ruling 4) so is `emotion_tags.SAY_PREFIX_RE`: one cue, one behaviour. The
#: asymmetry this comment used to record -- the classifier folding case and
#: the stripper not, "because a false positive eats a word" -- meant a
#: lowercase `say:` was held here as a possible decline and then spoken
#: verbatim by the stripper. `docs/rules/brain-core.md` section 4 records the
#: change. `contains_sentinel`, the decision one method later, has been
#: case-insensitive since it was carried.
#: `_LEAD_PIECE_RE` is one leading piece -- an action tag, the cue, or the
#: quoting/emphasis the model wraps a bare token in (``` `SAY: STAY_SILENT` ```
#: is in the same store snapshot) -- and `strip_lead` peels them in a loop, in
#: whatever order they arrive, because the model writes both
#: `[EMOTION:x] SAY: ...` and `SAY: [EMOTION:x] ...`.
_LEAD_PIECE_RE = re.compile(
    r"(?:\[[^\]]*\]|SAY[ \t]*:|[`\"'*_‘’“”]+)\s*", re.IGNORECASE
)
#: A head that has not finished arriving is not yet prose. `S`, `SA`, `SAY`,
#: `SAY:` are all still on their way to the cue, and `[EMOTI` is still on its
#: way to a tag; the 512-char fail-open is what bounds the wait.
_LEAD_PARTIALS = ("SAY:",)
#: Trailing punctuation the sentinel is allowed to carry: the model writes
#: `STAY_SILENT.` and ``STAY_SILENT` `` as readily as the bare token, and a
#: sentinel with a full stop on it is still a decline.
_SENTINEL_TRAILING = " \t\r\n.,!?;:`\"'*_)]}’”"
_SENTINEL_ALT = "|".join(re.escape(s) for s in SENTINELS)
#: `engine.py:170`, `_CONTAINS_SENTINEL_RE`, verbatim and for the reason given
#: there: "positional checks were whack-a-mole (each new wrapping leaked the
#: token to the speaker; 2026-06-29)". The underscore token never occurs in
#: genuine speech, so contains-anywhere cannot false-fire.
CONTAINS_SENTINEL_RE = re.compile(r"(?i)\b(?:" + _SENTINEL_ALT + r")\b")


def strip_lead(text: str) -> str:
    """The head with the leading tags, `SAY:` cues and quoting peeled off.

    Loops rather than matching once, so `[EMOTION:thinking] SAY: STAY_SILENT`
    and `SAY: [EMOTION:thinking] STAY_SILENT` strip to the same token. What is
    left keeps its own case and inner spacing; only the classifier folds case.
    """
    out = text.lstrip()
    while True:
        match = _LEAD_PIECE_RE.match(out)
        if match is None or match.end() == 0:
            return out.strip()
        out = out[match.end() :]


#: BRIEF 727 (d): THE CONTROL CUE AT THE HEAD OF A SPEAK-FIRST LINE, after
#: any leading tags (kept where they are). The voice already drops it at the
#: head (`emotion_tags.SAY_PREFIX_RE`, `parse_delta(head=True)`), but the
#: line left this hold with it, so `run.text` -- the `turns` row, the history,
#: recall's "said aloud" line, the Self block's "Just now: you said" -- kept
#: it: 9 spoken remark rows in seven days (47005 to 48153), retried or not.
#: Only the head: a "say:" inside the line is his words or the robot's.
#: BRIEF 730 (FEED rulings, round 5 (2)): and the cue in markdown emphasis,
#: "**SAY:**" or "*SAY:*", as the model writes it on a speak-first line.
#: BRIEF 788: the cue's spelling is the one owner's (`mind.words.SAY_LINE_RE`).


def strip_say(text: str) -> str:
    """BRIEF 727 (d): `text` without a `SAY:` cue at its head (after leading
    tags, which stay). Anything else is untouched. Pure.

    BRIEF 788: and on every line, through the one owner of the words that
    reach him (`mind.words.words_for_him`)."""
    return words_for_him(text or "", keep_tags=True)


#: BRIEF 774 (step 3): THE `FIRST:` ANSWER of a speak-first line -- a short line
#: of its own that checks whether he has a moment before the thing itself.
#: Like the `SAY:` cue it is control, not words: stripped at the head (after
#: leading tags, which stay) before anything is spoken or recorded, and the run
#: is noted (`first_cued`) so the words job can tell the line was a check.
_HEAD_FIRST_RE = re.compile(
    r"^(\s*(?:\[[^\]\n]*\]\s*)*)(?:\*{1,2}|_{1,2})?FIRST[ \t]*:(?:\*{1,2}|_{1,2})?[ \t]*")
#: The runs whose line was a `FIRST:` check, newest last, bounded.
_FIRST_CUED: dict[str, bool] = {}
FIRST_CUED_KEPT = 64


def strip_first(text: str) -> tuple[str, bool]:
    """BRIEF 774: `(text without a head `FIRST:` answer, whether it had one)`.
    Upper case only, as the frame spells it, so "First:" in prose is words.
    Pure."""
    out, n = _HEAD_FIRST_RE.subn(r"\1", text or "", count=1)
    return out, bool(n)


#: BRIEF 897 (a): THE SPEAK CHOICE of a remark's answer: `SAY:` at its head
#: (after leading tags), upper case as the frame spells it, the line after it
#: or on the line below. Like `FIRST:` it is control, stripped by `strip_say`.
_HEAD_SAY_RE = re.compile(
    r"^\s*(?:\[[^\]\n]*\]\s*)*(?:\*{1,2}|_{1,2})?SAY[ \t]*:")
#: Whether each run's answer carried a choice, as its hold read it at the
#: terminal (`note_choice`), newest last, bounded as `_FIRST_CUED`.
_CHOSE: dict[str, bool] = {}


def chose_say(text: str) -> bool:
    """BRIEF 897 (a): does this answer open with the `SAY:` choice? Pure."""
    return bool(_HEAD_SAY_RE.match(text or ""))


def note_choice(run_id: str, chose: bool) -> None:
    """BRIEF 897 (a): the hold read this run's answer: a choice or none."""
    if not run_id:
        return
    _CHOSE[str(run_id)] = bool(chose)
    while len(_CHOSE) > FIRST_CUED_KEPT:
        _CHOSE.pop(next(iter(_CHOSE)))


def choice_of(run_id: Any) -> bool | None:
    """BRIEF 897 (a): did this run's answer carry its choice? None when no
    hold has read it (a check called on its own). Read, never taken."""
    return _CHOSE.get(str(run_id or ""))


def note_first(run_id: str) -> None:
    """BRIEF 774: this run's line was a `FIRST:` check."""
    if not run_id:
        return
    _FIRST_CUED[str(run_id)] = True
    while len(_FIRST_CUED) > FIRST_CUED_KEPT:
        _FIRST_CUED.pop(next(iter(_FIRST_CUED)))


def first_cued(run_id: Any) -> bool:
    """BRIEF 774: was this run's line a `FIRST:` check? Read, never taken."""
    return bool(_FIRST_CUED.get(str(run_id or "")))


def contains_sentinel(text: str) -> bool:
    return bool(CONTAINS_SENTINEL_RE.search(text))


def _still_arriving(text: str) -> bool:
    """Is this head an unfinished lead -- a tag or a cue mid-delta?

    `classify_head` must not call `SAY` prose two characters before the colon
    that would have made it a cue, nor `[EMOTION` prose before its `]`. Both
    are `maybe` until the piece completes or the fail-open cap ends it.
    """
    if text.startswith("[") and "]" not in text:
        return True
    upper = text.upper()
    return any(piece.startswith(upper) for piece in _LEAD_PARTIALS)


def classify_head(head: str) -> str:
    """maybe | no | yes, carried from `_heartbeat_class` (`engine.py:358-370`).

    `maybe` while the lead-stripped head is still completing the sentinel (or
    the lead itself), `yes` when it IS the sentinel, `no` the moment it
    diverges into prose.

    Case is folded and trailing punctuation ignored, because
    `contains_sentinel` -- the same decision one method later, in `flush` -- has
    been case-insensitive since it was carried, and a classifier stricter than
    the test it feeds is a classifier that speaks the token aloud.
    """
    t = strip_lead(head.strip())
    if not t:
        return "maybe"  # empty-after-strip: could still become a sentinel
    if _still_arriving(t):
        return "maybe"
    token = t.rstrip(_SENTINEL_TRAILING).upper()
    if token in SENTINELS:
        return "yes"
    if any(s.startswith(token) for s in SENTINELS):
        return "maybe"
    return "no"  # diverged => real prose


class SilenceHold:
    """The head-hold classifier: hold, then release as speech or as silence.

    Rules 4. One per run. `feed` returns the text the engine may emit now --
    `""` while the head is still a possible sentinel -- and `flush` ends the
    classification, returning `(text, declined)`. Once released, the hold is
    inert and every later delta passes straight through, which is what makes
    "a run that emitted anything can never end SILENT" (the engine's invariant
    4 note) hold by construction.
    """

    __slots__ = ("_declined", "_flushed", "classifying", "held", "max_chars")

    def __init__(self, max_chars: int = HEAD_HOLD_MAX_CHARS) -> None:
        self.max_chars = max_chars
        self.held = ""
        self.classifying = True
        self._declined = False
        self._flushed = False

    @property
    def declined(self) -> bool:
        """True once `flush` has read a sentinel out of the held head."""
        return self._declined

    def feed(self, text: str) -> str:
        if not text:
            return ""
        if not self.classifying:
            return text
        self.held += text
        verdict = classify_head(self.held)
        over_cap = len(self.held) > self.max_chars
        if verdict != "no" and not over_cap:
            return ""  # still a possible sentinel => hold
        # Prose, or the 512-char fail-open. Release everything and stop.
        released, self.held = self.held, ""
        self.classifying = False
        return released

    def flush(self) -> tuple[str, bool]:
        """End the classification. Returns (text to emit, declined).

        `engine.py:1292-1301` is the whole-turn SILENT test: still classifying
        and the held text "contains a sentinel token anywhere". Otherwise
        `engine.py:1240-1245` (M1) applies -- flush the hold, "else withheld
        prose / a body-action tag is lost from wire AND log". Idempotent, so
        both the terminal path and the abort path may call it.
        """
        if self._flushed:
            return "", self._declined
        self._flushed = True
        held, self.held = self.held, ""
        if self.classifying and contains_sentinel(held):
            self.classifying = False
            self._declined = True
            return "", True
        self.classifying = False
        return held, False


class RemarkHold(SilenceHold):
    """**TASK 219 STEP 2: the remark's head-hold, extended to the TERMINAL.**

    A remark run (`states.SOCIAL_TRIGGER`, the string `"proactive"` -- never
    the admission priority 20, which `ritual` shares) is a DELIBERATION until
    its last token: `l4.words` reads the whole reply at the terminal and only
    then knows whether it was `words`, `STAY_SILENT` or an `INSTEAD: <n>`.
    `SilenceHold` releases at the first character that is not a possible
    sentinel, which for a remark is the first character of the deliberation --
    so on turn 9661 (2026-10-17 19:20:49.048Z, 1,085 chars, 14 clauses,
    76,900 ms of speech) four clauses were handed to TTS before the terminal
    existed, three had finished playing, and the first clause's audio was
    requested **12,910 ms before the reply could be classified**. The robot
    said its reasoning out loud. That is the live defect this subclass closes.

    So: `feed` **never** releases, and there is no fail-open cap -- the whole
    point is that the cap is what let the head out. `flush` is the one decision
    point, and it has three outcomes:

    * the reply carries the sentinel anywhere -> `("", True)`, the decline,
      byte-identical to `SilenceHold`'s own path, so `_terminal_for` reads
      `structural-silence` and the assistant row is `""` exactly as today;
    * `speak(reply)` is true -> `(reply, False)`: the words leave as ONE
      release, which is the first thing the speaker hears of this run;
    * otherwise -> `("", False)` with the text on `withheld`: the record keeps
      what the robot wrote (rules 4's M1, "else withheld prose ... is lost
      from wire AND log" -- and `l4` reads it off the `turns` row through
      `deliver.await_terminal` to write the `overlong` row), and the speaker
      never receives a byte of it.

    **THE MECHANISM'S COST, MEASURED, AND IT IS THE FIRST SPOKEN WORD.**
    Extending the hold to the terminal necessarily delays the first word of a
    remark by the time between the first clause's audio request and the run's
    terminal. Taken on gx10-1 2026-10-17 23:26Z over every `kind='words'`
    remark that has a `tts_trace` and a terminal (n=137, measured here):
    **median 54 ms**, mean 759 ms, p95 2,650 ms, p99 3,525 ms, max 12,910 ms.
    The max is turn 9661 itself, which this hold now refuses outright, so the
    cost on the replies that are still SPOKEN is the n=136 subset inside the
    400-character bound: mean 670 ms, **worst case 3,525 ms**. Half of all
    remarks are delayed by less than a sixteenth of a second. The query is in
    `docs/results` beside this step; it joins `l4_words.run_id` to the
    `tts_trace` row's `t0_ts` and `MIN(clauses[].t_request_ms)` and to the
    `runs` row's terminal `ts`, projecting those columns and never a clause.

    **`speak` IS INJECTED AND IS NOT SPELLED HERE.** The predicate is
    `l4.speakable` -- `parse_words` plus the 400-character bound, both of which
    live beside the frame text that asks for "a sentence or two". `turn/`
    importing `brain/social/` would be the cycle `turn/states.py` exists to
    avoid (its `SOCIAL_TRIGGER` note says so), and a second spelling of the
    bound here would be a gate and a row that could disagree about whether the
    robot was allowed to speak. `app.py` wires the two together; a hold built
    with no predicate speaks NOTHING, because no predicate is not a pass.
    """

    __slots__ = ("check", "edit", "guard", "precheck", "refused", "run_id", "speak", "withheld")

    #: Read by `engine._flush_hold`: this hold is not flushed by a mid-run
    #: event. The ToolCallDelta branch flushes the ordinary head-hold on
    #: purpose ("a tool call means this is a WORKING turn ... flush it as
    #: speech NOW"), and turn 9661's run made a tool call BETWEEN its two
    #: `turn_request`s -- so a hold that honoured that flush would hand the
    #: deliberation to the speaker through the one door this step closes.
    holds_to_terminal = True

    def __init__(self, speak: Any = None, check: Any = None, precheck: Any = None) -> None:
        # `max_chars` is the base class's 512-character fail-open and is DEAD
        # here -- `feed` below never consults it. Set to 0 rather than left at
        # 512 so a reader who prints this hold's `max_chars` is not told a
        # bound that is not applied; the only bound a remark has is `speak`'s.
        super().__init__(max_chars=0)
        self.speak = speak
        self.withheld = ""
        #: BRIEF 849b: the line's checks refused the line at the terminal.
        self.refused = False
        #: BRIEF 646: an afterthought follow-up's drop (`Afterthought.guard`),
        #: set by the engine on that run's hold only: the reply's text in, a
        #: reason out ("" speaks). None on every other remark.
        self.guard: Any = None
        #: BRIEF 660: the follow-up's cut (`Afterthought.edit`), before the
        #: guard: the reply's text in, the text to speak out. None on every
        #: other remark.
        self.edit: Any = None
        #: BRIEF 690 (5): a rung-4 line's checks (`l4.check_run`, wired by
        #: `app.py`): `(run_id, text)` in, a reason out ("" speaks). The run id
        #: is the engine's, set on the hold it makes (`_hold_for`).
        self.check: Any = check
        #: BRIEF 715 (i): the line's BLOCKING checks (`l4.precheck_run`: the
        #: recount's search of the store), run on a worker thread by
        #: `precheck_hold` before the terminal; `check` then reads the verdict.
        self.precheck: Any = precheck
        self.run_id: str = ""

    def feed(self, text: str) -> str:
        """Hold. Always, to the terminal, with no cap and no fail-open."""
        if not text:
            return ""
        if not self.classifying:
            # Post-flush, exactly as the base class: the hold is spent and a
            # late delta (a continuation after the terminal decision) passes.
            return text
        self.held += text
        return ""

    def flush(self) -> tuple[str, bool]:
        if self._flushed:
            return "", self._declined
        self._flushed = True
        held, self.held = self.held, ""
        self.classifying = False
        if contains_sentinel(held):
            self._declined = True
            return "", True
        held = self._edited(held)
        #: BRIEF 897 (a): the answer's choice, read before its cue is stripped.
        said = chose_say(held)
        #: BRIEF 727 (d): the speak-first line's control cue is not its words.
        held = strip_say(held)
        if said:
            held = held.lstrip()
        #: BRIEF 774: the `FIRST:` answer is control too; the run is noted
        #: before the line's checks, which hold a check line to its own rule.
        held, first = strip_first(held)
        if first:
            note_first(self.run_id)
        #: BRIEF 897 (a): noted for the line's checks (`l4.check_run`): an
        #: answer of the words job with no choice is no line to him.
        note_choice(self.run_id, said or first)
        #: BRIEF 849b: the length bound and an afterthought's drop are
        #: ordinary shaping; only the line's checks REFUSE a line it meant to
        #: say (`refused`, read by the engine for `reply.lost` `withheld`).
        if held and self._speakable(held) and not self._dropped(held):
            if not self._unspeakable(held):
                return held, False
            self.refused = True
        self.withheld = held
        return "", False

    def _edited(self, text: str) -> str:
        """BRIEF 660: the follow-up's cut, when this hold carries one."""
        if self.edit is None or not text:
            return text
        try:
            out = self.edit(text)
        except Exception:  # noqa: BLE001 - an unreadable cut cuts nothing
            return text
        return out if isinstance(out, str) else text

    def _dropped(self, text: str) -> bool:
        """BRIEF 646: the follow-up's drop, when this hold carries one."""
        if self.guard is None:
            return False
        try:
            return bool(self.guard(text))
        except Exception:  # noqa: BLE001 - an unreadable guard drops nothing
            return False

    def _unspeakable(self, text: str) -> bool:
        """BRIEF 690 (5): the line's checks, when this hold carries them."""
        if self.check is None:
            return False
        try:
            return bool(self.check(self.run_id, text))
        except Exception:  # noqa: BLE001 - an unreadable check withholds nothing
            return False

    def take_withheld(self) -> str:
        """The unspoken reply, ONCE, and emptied by the taking.

        **Why this is a take and not a read.** `_flush_hold` is called twice on
        every run -- `_terminal_for` first, then `_finalize` for the abort and
        error paths -- and `flush` itself is idempotent by a latch, so a reader
        that merely *read* an attribute here would append the whole reply to
        `run.text` a second time. It did, the first time this was written, and
        the arm that caught it is
        `test_an_overlong_remark_reaches_the_speaker_not_at_all`'s record
        assertion: the assistant row held 2,170 characters for an 1,085-
        character reply. A latch beside a latch is one latch too few.
        """
        held, self.withheld = self.withheld, ""
        return held

    def _speakable(self, text: str) -> bool:
        """The injected verdict, never an exception and never a default pass."""
        if self.speak is None:
            return False
        try:
            return bool(self.speak(text))
        except Exception:  # noqa: BLE001 - a raising predicate is a refusal
            log.warning("remark hold: the speakable predicate raised", exc_info=True)
            return False


# ------------------------------------------------------------- the stack


@dataclasses.dataclass(frozen=True, slots=True)
class Ruling:
    """One gate's verdict, before its mode knob is applied.

    `on_drop` is the side effect the ruling earns only when it actually
    STANDS -- the rest gate's stir, the floor gate's overheard append. In
    shadow the turn is admitted and becomes a real exchange, so stirring the
    sleeper or filing the line as overheard would be a lie about what
    happened. Signal reads (the floor's observe-not-log) are not in here:
    they run whatever the mode, because the busyness window must see the
    speech either way.
    """

    drop: bool
    verdict: str
    reason: str = ""
    frames: tuple[Frame, ...] = ()
    detail: dict[str, Any] = dataclasses.field(default_factory=dict)
    on_drop: Callable[[], None] | None = None
    #: TASK 228: does an ENFORCED drop of this ruling store the utterance as
    #: `turns.source='overheard'`? Only the addressing gate sets it, and only
    #: an enforced drop can carry it: in shadow the turn becomes a real
    #: exchange, so filing it as overheard as well would be two rows claiming
    #: two different things about one utterance -- the same reason `on_drop`
    #: exists above rather than firing at the ruling.
    overhear: bool = False


def _addressing_stamp(epoch: float) -> str:
    """The social layer's own ISO stamp, imported and not re-typed.

    `social/moment.py:886`'s `_iso` is the one that writes every other
    `social.*` row's `ts`, and a second formatter here would be two spellings
    of one stamp -- which is how this repo got a `T` against a space in a
    SQLite bound and read 63 rows in a window that held none.
    """
    from ..social.moment import _iso

    return _iso(epoch)


def _doubt_mod() -> Any:
    """843c: `social/doubt.py`, imported as `_addressing_mod` imports its
    module (function-local: `social` reaches `turn` that way already)."""
    from ..social import doubt

    return doubt


def _addressing_mod() -> Any:
    """`brain.social.addressing`, imported AT THE CALL and not at the top.

    `social` already reaches `turn` -- `social/moment.py:1506` takes
    `read_room` from this very file -- so a module-level import here would
    close the cycle at import time. A function-local import is this tree's own
    idiom for the pair (`moment.py` does it in the other direction, and
    `social/decide.py` does it for `mind.route`), and it keeps the state
    machine a module `turn.gates` can consult while owing it nothing.
    """
    from ..social import addressing

    return addressing


def _inert_mod() -> Any:
    """`brain.decision.inert`, function-locally for `_questions_mod`'s reason.

    255 step 4. Two members are read from here: `WATCH`, for the one question
    that never reaches `consume`, and `inert_rows`, for the store side the
    watch deliberately does not have.
    """
    from ..decision import inert

    return inert


def _questions_mod() -> Any:
    """`brain.decision.questions`, imported function-locally like its siblings.

    253: the gate names the question's vocabulary and its `consume`, and a
    module-level import would put `brain.decision` on the import path of every
    turn even with the question never asked.
    """
    from ..decision import questions

    return questions


def _social_rows() -> Any:
    """`brain.social.rows`, the addressing row's declared vocabulary."""
    from ..social import rows

    return rows


def _decide_mod() -> Any:
    """`brain.social.decide`, for D1's TWO DECLARED KNOB NAMES AND NOTHING ELSE.

    255 step 1. The names are declared there because that is where 158 put
    them so gx10-1's `brain.env` and the results files would have one
    spelling; reading them rather than retyping them is what keeps that true
    now that a reader exists. The module imports nothing from `turn`, so this
    closes no cycle -- it is function-local for the same reason as its three
    siblings, to keep `brain.social` off the import path of a process that
    never builds a gate config.
    """
    from ..social import decide

    return decide


def _decision_rows() -> Any:
    """`brain.decision.rows`, the `social.decision` row builder (158 step 4)."""
    from ..decision import rows

    return rows


def _decision_client() -> Any:
    """`brain.decision.client`, for its CLOSED set of fallback reason words.

    255 reuses `REASON_NOT_CONFIGURED` rather than spelling a fourth version
    of "there is no service here": `FALLBACK_REASONS` is what every count of
    these rows groups by, and a free string would make this box's rows
    ungroupable with gx10-1's.
    """
    from ..decision import client

    return client


class GateStack:
    """The three gates in order, behind the engine's `Gate` protocol.

    `decide` is a coroutine, because the floor gate's Tier B classifier is one
    (`engine.py:697-705`, "eager-when-idle"); `RunEngine._gate_decision`
    awaits whatever `decide` returns, so the synchronous `AdmitEveryTurn` stub
    still satisfies the same protocol.
    """

    def __init__(
        self,
        *,
        config: GateConfig | None = None,
        store: Any = None,
        gateway: Any = None,
        clock: Clock | None = None,
        wall_clock: Callable[[], float] | None = None,
        writer: str = WRITER,
        localtime: Callable[[], time.struct_time] | None = None,
        swallowed: Callable[[str, BaseException], None] | None = None,
        session_id: str | None = None,
        started_at: float | None = None,
    ) -> None:
        self.config = config or GateConfig()
        #: 652d: this process's start on the wall clock, from which the buffer
        #: counts while nobody has been seen (None: `wall_clock()` now; a test
        #: names an earlier instant for a stack that has been up a while).
        self._started_at = started_at
        #: 643: the robot's conversational session, whose waiting question
        #: the room's emptying ends (`_note_room_left`); the last voice
        #: turn's session when the app named none.
        self.session_id = session_id
        self._session_seen: str | None = None
        #: 643: this absence's emptying was acted on (reset by a present
        #: tick), and the worker-thread job that acted on it.
        self._left_noted = False
        self._question_left_job: Any = None
        #: Task 123: the brain's swallowed-exception recorder, or None. The
        #: three fail-open gates ADMIT the turn on an exception and keep only
        #: the ruling string; the row keeps which exception.
        self._swallowed = swallowed
        self.store = store
        self.gateway = gateway
        self.clock: Clock = clock or LoopClock()
        #: TWO clocks, deliberately. `clock` is the engine's monotonic one and
        #: is what the rest scalar decays on and the floor's windows measure
        #: in -- both are durations, and a monotonic base is what makes them
        #: testable with `ManualClock`. `wall_clock` is UTC seconds and is the
        #: only thing that may be compared with a `state.room_now.ts`, which
        #: another process wrote in wall time (`docs/contracts/store.md`).
        #: Comparing the two bases is the bug this pair exists to prevent.
        self.wall_clock: Callable[[], float] = wall_clock or time.time
        self.writer = writer
        #: TASK 171: trigger -> how many robot-origin turns this process has
        #: refused for being asleep. Published on `/health.gates`.
        #:
        #: **AN EMPTY MAP IS NOT A PASS, AND THE REASON IT IS EMPTY IS READ,
        #: NOT ASSUMED.** This comment said the counter "CANNOT MOVE until
        #: Ryan asks the robot to sleep", and a step line was written from it
        #: on 2026-10-14; the premise is too narrow, because the predicate is
        #: `rest.asleep` and the W-curve reaches it with nobody asking --
        #: 20 minutes after the publish `/health.gates.asleep` read true at
        #: depth 1.0 with `w` 0.0002 and this map still read `{}` (gx10-1,
        #: measured there). So the precondition was LIVE and the counter was
        #: armed and unfired, which is a third state the old wording could not
        #: express. What actually holds it empty is the producer-side
        #: backstops refusing first (`social/bid.py:412`), one layer above
        #: this gate. A reader of a zero here establishes which of the three
        #: it is -- precondition absent, precondition live and nothing
        #: reached the gate, or the gate itself not firing -- from
        #: `/health.gates.asleep` and the producers' own rows, never from this
        #: number alone.
        self.asleep_refusals: dict[str, int] = {}
        self.rest = RestScalar(
            self.config, self.clock, localtime=localtime, wall_clock=self.wall_clock
        )
        self.floor = FloorTracker()
        #: TASK 228: THE ADDRESSING STATE, AND A RESTART NEVER RESUMES A
        #: CONVERSATION. Built CLOSED here and NOT read back from the store,
        #: which is the whole of brief 228's "restored at boot as CLOSED": a
        #: persisted OPEN would outlive the process that earned it and answer
        #: the first thing said in an empty room hours later, which is the
        #: stale-status family (a `state` row answers "what is it now", and a
        #: restarted brain's now holds no conversation).
        #: `since` is 0.0 and not a clock read, because `LoopClock.now()` is
        #: the running loop's and there is no loop in `__init__` (it raised
        #: here, which is how this was found rather than at the first turn).
        #: A 0.0 `since` on a CLOSED state reads as "this process has never
        #: been in any other state", which is exactly true and tells itself
        #: apart from a real stamp.
        self.addressing = _addressing_mod().closed()
        #: BRIEF 357: when the addressing gate last ADMITTED a voice turn, on
        #: this stack's monotonic clock -- the stamp `arrival_in_conversation`
        #: reads, so the grace costs no store query. In memory only: after a
        #: restart there is no turn of his this process admitted.
        self._voice_admitted_at: float | None = None
        #: 652: the last frame that showed anyone (652a: the row's
        #: `last_present_ts`, or a present reading's instant), the bearing of
        #: the newest sighting, and whether the camera has looked back there
        #: since -- the evidence the room is empty on (`look_back`).
        #: 652d: with nobody ever seen, the buffer counts from this process's
        #: own start (`empty_from`), never from nothing.
        self._sight = look_back.Sighting(
            empty_from=started_at if started_at is not None else self._start_wall())
        #: 652: the head's yaw now (the body's telemetry), the look back at
        #: a bearing (the gaze relay's addressing route), and the loop the
        #: look is sent on; bound by `Brain._attach_look_back`. None: unbound
        #: -- no yaw means nothing is looked at, no look means none is sent.
        self.head_yaw: Callable[[], float | None] | None = None
        self.look: Callable[[str | None, float], bool] | None = None
        self._look_loop: asyncio.AbstractEventLoop | None = None
        self._observed_at = float("-inf")
        self._observe_job: Any = None
        self.look_counts = {"turn": 0, "buffer": 0, "sent": 0}
        #: Set by `RunEngine` through `bind`: is this session mid-reply?
        #: `engine.py:700-705`: "mid-reply = margin only (#29)".
        self.robot_busy: Callable[[str], bool] | None = None
        #: TASK 228: set by `Brain` through `bind` -- withdraw this person's
        #: bids for `for_s` seconds. The owner of the window is
        #: `Moment.withdraw`, which had NO production caller at all before
        #: this landing, so the `withdrawn` openness (one of design 3.3's five
        #: states) was unreachable in production. None on a stack built
        #: without a brain, and the dismissal still closes the conversation:
        #: the withdrawal is what a dismissal BUYS, not what it means.
        self.withdraw: Callable[[str, float], Any] | None = None
        #: TASK 253: set by `Brain` through `bind` -- put one sentence to the
        #: decision engine and return its `Decision` or None. BLOCKING by
        #: contract (166), which is why `_dismissal_confirmed` calls it through
        #: `asyncio.to_thread` and never on the loop. None on a box with no
        #: decision service configured, and the candidate then writes its row
        #: with `fallback: not_bound` and withdraws nothing.
        self.ask_dismissal: Callable[[str], Any] | None = None
        #: TASK 255 step 1: the same shape as `ask_dismissal` and the same
        #: client behind it -- put one sentence to D1 (`addressed`) and return
        #: its `Decision`, or the STRING naming why there is none. BLOCKING by
        #: contract (166), so `_addressed_shadow` calls it through
        #: `asyncio.to_thread` and never on the loop. None on a box with no
        #: decision service, and the turn then writes a row with
        #: `fallback_reason: not_bound` -- which is still a reading: "the
        #: question was put and this box cannot answer it" is what makes the
        #: absence countable rather than silent.
        self.ask_addressed: Callable[[str], Any] | None = None
        #: BRIEF 501: set by `Brain` through `bind` -- set the console mute on
        #: by his voice, `(cause) -> result` (`Brain._voice_mute`, over
        #: `MuteSwitch.mute_by_voice`). None on a stack built without a brain:
        #: the request is still recognised and acknowledged, and nothing mutes.
        self.mute_by_voice: Callable[[Mapping[str, Any]], Any] | None = None
        #: BRIEF 501: run id -> the cause of a "mute yourself" his admitted
        #: turn carried, waiting for that run's speaker report. Bounded by
        #: count (`MUTE_PENDING_MAX`), never by a clock: a run that never
        #: reports (coalesced away, refused) is simply evicted.
        self._mute_pending: dict[str, dict[str, Any]] = {}
        #: BRIEF 511: run id -> a request whose acknowledgement HIS BARGE cut
        #: (`{"cause": ..., "end": <what ended it>}`), held for his barging
        #: words (`_note_mute_words`): they mute it, or take it back. Bounded
        #: as `_mute_pending` is, never by a clock -- no timer is added.
        self._mute_cut: dict[str, dict[str, Any]] = {}
        #: BRIEF 886: run id -> the route that read a dismissal on that run
        #: (`phrase`: the candidate list at this gate; `tool`: `go_quiet`).
        #: Bounded as `_mute_pending` is, never by a clock.
        self._dismissal_read: dict[str, str] = {}
        #: BRIEF 886: run id -> the roster's word the addressing gate read on
        #: that run, so the tool's close row carries what the phrase's does.
        self._roster_read: dict[str, str | None] = {}
        #: BRIEF 843 (a): run id -> why its line was not a reply to him (a
        #: canned fault line, a silent or failed run, 842's notice), held for
        #: the audio's falling edge so that edge renews nothing.
        self._not_replies: dict[str, str] = {}
        #: BRIEF 904 (b): runs whose audio began (the rising edge), newest
        #: last, so an abort can tell "before any audio" (not held here).
        self._audio_runs: dict[str, None] = {}
        #: BRIEF 904: the doubt level as `_doubt_lines` last read it, for the
        #: run's terminal (no store read on the loop); None: doubt off.
        self._doubt_level_last: float | None = None
        #: BRIEF 904 (a): runs whose `not_for_me` already closed.
        self._not_for_me_runs: dict[str, None] = {}
        #: BRIEF 511: set by `Brain` through `bind` -- write the row for a
        #: request his barging words took back (`Brain._voice_mute_taken_back`,
        #: over `MuteSwitch.mute_taken_back`). None: nothing is written.
        self.mute_taken_back: Callable[[Mapping[str, Any]], Any] | None = None
        #: BRIEF 359's counters, process-local like every `/health` counter.
        self._addressing_counts: dict[str, int] = {
            "bid_no_window": 0, "reply_refused_no_who": 0}
        #: BRIEF 385: windows by what OPENED them (a transition out of
        #: CLOSED, by reason) and the robot's acts that opened NONE, by why.
        #: Process-local like every `/health` counter; filled lazily so the
        #: social vocabulary is imported where it is used, not at import.
        self._windows_opened: dict[str, int] = {}
        self._windows_none: dict[str, int] = {}
        #: BRIEF 394: the robot's spoken remark windows by how their `who`
        #: was chosen (`rows.WHO_SOURCES`), one per `remark` transition.
        self._windows_who: dict[str, int] = {}
        #: TASK 335: THE SHADOW ASK'S LIVE TASKS, AND WHY THEY ARE HELD.
        #: `asyncio.create_task` keeps no strong reference of its own, so a
        #: task nobody holds can be garbage-collected mid-flight and its
        #: exception never retrieved -- the classic swallow for exactly this
        #: shape. The set is the strong reference, the `inflight` reading and
        #: the thing `aclose` cancels, all three from one place.
        #:
        #: **IT IS NOT A BOOLEAN, AND THAT IS DELIBERATE.** One turn starts
        #: one task, but turns overlap (a second socket, a merged fragment
        #: arriving while the first ask is still in its thread), so `len` here
        #: can legitimately exceed 1 and a number is a leak detector where a
        #: flag is not: `asked` minus `written` minus `failed` is what is
        #: still owed, and this is what it should equal.
        self.addressed_asks: set[asyncio.Task[None]] = set()
        #: TASK 335: `asked` at creation, then exactly one of `written` or
        #: `failed` per task that was not cancelled -- so the three account
        #: for every ask and `asked - written - failed - len(addressed_asks)`
        #: is 0 on a process that has not been torn down. Process-local, like
        #: every other `/health` counter; the durable count is the rows.
        self._addressed_counts: dict[str, int] = {
            "asked": 0, "written": 0, "failed": 0}
        self.rest.load(self.store)

    def bind(
        self,
        *,
        robot_busy: Callable[[str], bool] | None = None,
        withdraw: Callable[[str, float], Any] | None = None,
        ask_dismissal: Callable[[str], Any] | None = None,
        ask_addressed: Callable[[str], Any] | None = None,
        mute_by_voice: Callable[[Mapping[str, Any]], Any] | None = None,
        mute_taken_back: Callable[[Mapping[str, Any]], Any] | None = None,
    ) -> None:
        """Wire the engine's and the brain's own state in.

        Called by `RunEngine` for `robot_busy` and by `Brain` for `withdraw`,
        each passing only its own, which is why both arguments are optional
        and neither call can unset the other's.
        """
        if robot_busy is not None:
            self.robot_busy = robot_busy
        if withdraw is not None:
            self.withdraw = withdraw
        if ask_dismissal is not None:
            self.ask_dismissal = ask_dismissal
        if ask_addressed is not None:
            self.ask_addressed = ask_addressed
        if mute_by_voice is not None:
            self.mute_by_voice = mute_by_voice
        if mute_taken_back is not None:
            self.mute_taken_back = mute_taken_back

    # -- the decision -----------------------------------------------------

    async def decide(self, turn: Turn) -> GateDecision:
        t0 = self.clock.now()
        trace: list[str] = []
        frames_out: list[Frame] = []
        seen: list[RoomSeen] = []
        #: TASK 228, FROM THE CENSUS (brief 228's 08:45Z amendment, point 6):
        #: `Ruling.detail` -- the floor gate's A, theta, margin, n_present,
        #: n_speakers, E, gaze and classifier -- was BUILT AND NEVER
        #: PERSISTED, so the eight days of shadow rows carry a verdict with
        #: none of the numbers behind it and step 6 has no before-distribution
        #: to compare against. Threaded like `trace` and `seen` rather than
        #: stashed on `self`, because `decide` is a coroutine and a field would
        #: be one turn's numbers on another turn's row.
        details: dict[str, Any] = {}
        try:
            decision = await self._decide(turn, trace, frames_out, seen, details)
        except Exception:
            # Rules 3, "Gate failure mode": every gate fails OPEN on any
            # exception. This is the backstop; each gate has its own too.
            log.exception("gate stack raised; failing open and admitting the turn")
            decision = GateDecision.admitted("gates:fail-open")
        decision = dataclasses.replace(decision, frames=tuple(frames_out))
        ms = (self.clock.now() - t0) * 1000.0
        # TASK 48 PART B, instrument 4, AND IT IS ONE LINE BECAUSE THE VALUE
        # WAS ALREADY COMPUTED. `_decide` reads the room once and appends a
        # `RoomSeen` to `seen`; until this task only the DROP path consumed it
        # (`_record_null_run`), so an ADMITTED turn -- which is every turn
        # that produces a run -- carried no record of how many people the gate
        # saw. Results 48 Part A.2: `n_present` is on no row after 01:57Z, 16
        # in the whole store, and the merge veto's second witness is
        # unauditable without it. Stamped on the turn here; written to the
        # `turn_admitted` row by `engine._persist_user_turn`.
        with contextlib.suppress(Exception):
            turn.room_seen = seen[0] if seen else None
        self._record(turn, decision, trace, ms, details)
        if not decision.admit:
            # Task 30 Part B: the drop's own row. AFTER `_record`, so a
            # failure here cannot cost the turn the `kind='gate'` row it has
            # always had, and outside every decision path, so nothing below
            # can change what was decided.
            #:
            #: BRIEF 494: AWAITED, AND ITS STORE WORK OFF THE LOOP. The
            #: `turn_marks` lookup (`why.find_turn_marks_id`, a ledger query)
            #: held the loop 209-283 ms about every seven minutes on gx10-1
            #: (loop watch, 2026-11-16 from 00:08Z). It and the row's write
            #: run in `asyncio.to_thread` (488-491's idiom); awaited HERE, so
            #: the row still precedes `decide`'s return and every read after
            #: it in the same handler, as it did on the loop.
            await self._record_null_run(turn, decision, trace, seen, ms)
        return decision

    async def _decide(
        self,
        turn: Turn,
        trace: list[str],
        frames_out: list[Frame],
        seen: list[RoomSeen],
        details: dict[str, Any] | None = None,
    ) -> GateDecision:
        now = self.clock.now()
        wall = self.wall_clock()
        self.rest.tick(now)
        if turn.trigger != "voice":
            #: **TASK 171 STEP 1: THE ASLEEP REFUSAL, AND IT IS THE ONLY GATE
            #: CLAUSE A ROBOT-ORIGIN TURN HAS EVER MET.** Ryan, 2026-10-14
            #: 08:1xZ (RYAN-DECISIONS 67): asleep, "it shouldn't wake up to
            #: act". Below this line the three gates are voice-only by design
            #: (`engine.py:777`), so the 08:17:57Z `proactive` turn that spoke
            #: 2,890 ms at depth 1.0 was never judged by the rest gate at all:
            #: `runs.gate` read `gates:not-voice` and the gate's own trigger
            #: census is `voice` 3,977 of 3,977 (gx10-1). The refusal is the
            #: BACKSTOP -- the producers refuse first, which is where this
            #: actually broke -- but a backstop that sits below a return is not
            #: one, so it goes here, above it.
            #:
            #: Shadow mode RECORDS and admits, like every other clause, through
            #: `_apply`. And the early wake is NOT reached on a refusal, which
            #: is the point: a robot-origin trigger must never wake the robot,
            #: and `WAKE_TRIGGERS` (which this refusal's complement is checked
            #: against by a partition test) does not contain one.
            asleep = self._asleep_ruling(turn)
            if asleep is not None:
                stands = self._apply(asleep, self.config.rest_mode, trace)
                if stands is not None:
                    return stands
            #: 643 (4): NO UNPROMPTED SPEECH TO AN EMPTY ROOM. The robot's
            #: own spoken turns, with the room fresh and nobody in view or
            #: held present: refused under the addressing gate's own mode.
            empty = self._empty_room_ruling(turn, wall)
            if empty is not None:
                stands = self._apply(empty, self.config.addressing_mode, trace)
                if stands is not None:
                    return stands
            #: 228 STEP 1b, OPENER 3: the console, and ONLY the console.
            #: `web` is a person reaching for the robot by
            #: `states.WAKE_TRIGGERS`' own declaration, so it opens the
            #: addressing state before the voice-only return below swallows
            #: it. Without this, Ryan typing to the robot and then speaking
            #: was two strangers: the console turn is admitted (it is not
            #: judged by this gate at all) and his next spoken sentence met
            #: a CLOSED state. `note_wake`'s docstring records why the touch
            #: half of opener 3 is unreachable rather than unwired.
            if turn.trigger == "web":
                self.note_wake(turn.speaker)
            # `engine.py:777`: the three gates are voice-only. `web` still
            # takes the early wake below.
            trace.append("gates:not-voice")
            return self._early_wake(turn, trace, frames_out)

        room = read_room(self.store)
        # Task 30 Part B: `n_present` and its freshness, read from the SAME
        # snapshot and the SAME wall clock the floor gate is about to use, so
        # the record says what the gate saw and not what a second read found.
        # It is pure (`n_present_from` and `_epoch` do no IO), it is in its own
        # `except`, and nothing below reads it -- the floor gate still computes
        # its own `n_present` inside its own fail-open, unchanged, because
        # hoisting that call would move which handler catches a raise and that
        # would change a verdict.
        seen.append(self._room_seen(room, wall))

        #: 643: the room, read once and first -- the presence gate's reading,
        #: now the addressing decision's input (no second enforcing gate).
        room_word = self._room_word(room, wall)
        self._session_seen = turn.session_id
        #: 652 (2): IT LOOKS BEFORE IT STOPS LISTENING. A voice with nobody in
        #: the picture and his direction not yet looked at is admitted as
        #: before (decision 216: nothing waits on this), and the head is sent
        #: back to where he was last seen so the check happens.
        if (turn.trigger == "voice"
                and room_word in (look_back.WORD_GRACE, look_back.WORD_CANNOT_SEE, ROOM_HELD)
                and look_back.look_wanted(self._sight)):
            self.send_look("turn")
        #: 643 (c, planning's ruling): A LINE REFUSED AS `nobody-visible`
        #: STIRS NOTHING AND WAKES NOTHING. Judged here, ahead of the rest
        #: stir and the early wake, as the old order had it ("an empty-room
        #: drop never stirs the sleeper", `engine.py:494`). Only when the
        #: addressing gate enforces and the line carries no name: a named
        #: line goes on to the name gate's wake as always, and in shadow the
        #: ordinary order runs and the addressing row records the ruling.
        #: 671: AND A NAME THAT IS NOT A CALL is refused here too, so a
        #: mention stirs and wakes nothing either; the near-name fixup is
        #: first put back where it was no call.
        nobody_enforced = (room_word in ROOM_NAME_ONLY
                           and self.config.addressing_mode == MODE_ENFORCE
                           and not turn.supersedes_run_id)
        if nobody_enforced:
            self._name_fixup_only_at_call(turn)
        if (nobody_enforced
                and _addressing_mod().name_call(
                    turn.text or "", self.config.all_names) is None):
            ruling = self._addressing(turn, room, now, wall, details, room_word=room_word)
            stands = self._apply(ruling, self.config.addressing_mode, trace)
            if stands is not None:
                return stands

        wake_on_name = False
        ruling = self._rest(turn, now)
        if ruling.verdict.endswith(":wake:name"):
            wake_on_name = True
        stands = self._apply(ruling, self.config.rest_mode, trace)
        if stands is not None:
            frames_out.extend(ruling.frames)
            # `engine.py:756-759`: "push the stir (body eases up, eyes ember)".
            frame = self.rest.take_frame(now)
            if frame is not None:
                frames_out.append(frame)
            self.rest.save(self.store, writer=self.writer)
            return stands

        ruling = await self._floor(turn, room, now, wall)
        if details is not None and ruling.detail:
            details["floor"] = dict(ruling.detail)
        stands = self._apply(ruling, self.config.floor_mode, trace)
        if stands is not None:
            frames_out.extend(ruling.frames)
            frame = self.rest.take_frame(now)
            if frame is not None:
                frames_out.append(frame)
            self.rest.save(self.store, writer=self.writer)
            return stands

        #: TASK 253: the ONE `await` the addressing path takes, and it is here
        #: rather than inside `_addressing` because `_addressing` is sync and
        #: `DecisionClient.decide` BLOCKS -- "must not be called from the event
        #: loop" (166). The ask happens only on a candidate phrase, so the cost
        #: is bounded by the phrase rate and not the turn rate, and a turn with
        #: no candidate in it does not touch a thread.
        confirmed = await self._dismissal_confirmed(turn, wall)
        #: TASK 255 step 1, AND TASK 335 TOOK IT OFF THE TURN'S PATH. D1 is
        #: still asked on every voice turn and its row still carries both
        #: answers; what changed is that the turn no longer waits for it.
        #: This was `addressed = await self._addressed_shadow(turn)` right
        #: here, ahead of the ruling, and NOTHING CONSUMES THE ANSWER
        #: (RYAN-DECISIONS 61), so the ask's own latency was additive on every
        #: turn of his: p50 85 ms, p90 112 ms, max 456 ms over 1,276 asks,
        #: 5.75 asks per turn (results 334, the measurement this is built off).
        #:
        #: **THE PLACEMENT'S REASON SURVIVES THE MOVE, WHICH IS WHY THE TASK
        #: IS HANDED THE RULING.** The row has to carry the shadow's answer
        #: AND the live path's, or the night's rows are a histogram instead of
        #: the labelled population 255 wanted -- and the ruling is computed
        #: WITHOUT the shadow's result: `_addressing` has no parameter for it,
        #: it was only ever read by `_addressed_row`, and `_addressed_shadow`
        #: assigns nothing on this object, so the await could not reach the
        #: ruling by data or by side effect. `now` and `wall` are the reads
        #: taken at the top of `_decide`, before any await, so the late row's
        #: `ts` is the same number it would have carried. The late row is the
        #: same row, written later.
        #: BRIEF 520: whether a question the robot put to him is pending.
        #: Its store reads run off the loop (494's idiom), and only when the
        #: state is not OPEN -- an open conversation admits him already.
        #: 643: not read with nobody in view, where no question admits.
        #: BRIEF 801: his console unmute, weighed -- read beside the question
        #: floor, off the loop, so the two reads cost one wait and not two.
        if room_word in ROOM_NAME_ONLY:
            question, unmute = None, None
        else:
            question, unmute = await asyncio.gather(
                self._question_floor(turn, room, wall),
                self._unmute_evidence(turn, room, now, wall))
        #: BRIEF 843b: who it knows by name, read only for a line that calls
        #: somebody by name (`addressing.other_call`, pure, first), so a line
        #: with no such call costs no read.
        known = await self._known_names(turn, room)
        #: BRIEF 843c: the doubt level, the console's `hearing.doubt_lines`,
        #: read off the loop at each line it weighs (live with no applier).
        doubt_lines = await self._doubt_lines()
        ruling = self._addressing(turn, room, now, wall, details,
                                  dismissal_confirmed=confirmed, question=question,
                                  room_word=room_word, unmute=unmute,
                                  known_names=known, doubt_lines=doubt_lines)
        stands = self._apply(ruling, self.config.addressing_mode, trace)
        #: AFTER `_apply` AND ABOVE ITS RETURN, so the ask still happens on
        #: every turn that reached this gate -- including the ones the gate
        #: suppresses, which are the only turns where the two answers differ.
        #: Starting it before `_apply` would be the same ask on the same
        #: turns; it is here because the ruling the row records is what
        #: `_apply` has just been given, and reading it from one variable at
        #: one instant is how the two cannot drift apart. The addressing
        #: ruling carries no `on_drop`, so `_apply` changes nothing the row
        #: reads.
        self._start_addressed_shadow(turn, wall=wall, ruling=ruling)
        if stands is not None:
            return stands
        #: BRIEF 501: past the addressing gate, so only a voice turn of his
        #: the robot is answering -- never overheard speech (dropped above,
        #: or `ruling.drop` in shadow) and never the robot's own (not voice,
        #: returned at the top) -- can ask for the mute.
        #: A fail-open verdict judged nothing, so it cannot carry the request.
        if (self.config.addressing_mode != MODE_OFF and not ruling.drop
                and ruling.verdict != "addressing:fail-open"):
            #: BRIEF 511: his words over a request still owed or cut first --
            #: they mute it or take it back -- then any request they carry.
            self._note_mute_words(turn, wall)
            self._note_mute_request(turn, wall)

        return self._early_wake(turn, trace, frames_out, name=wake_on_name)

    def _early_wake(
        self,
        turn: Turn,
        trace: list[str],
        frames_out: list[Frame],
        *,
        name: bool = False,
    ) -> GateDecision:
        """Rules 6, "Reset tiers", EARLY: an admitted voice/web/presence turn
        wakes fully and "the awake frame precedes any speech"
        (`engine.py:765-768`).

        TASK 43 PART B.1: `presence` JOINS THE TUPLE. An arrival reaches this
        brain as `trigger="presence"` (`brain/mind_loop/presence.py:118`), not
        as `voice`, so until now a person walking in front of a resting robot
        woke nothing: the greeting turn was admitted by `gates:not-voice` and
        `W` stayed where the decay had left it, so the body kept its sleeping
        pose and eyes through the whole greeting and only the LATE
        `wake("spoke")` in `on_terminal` -- which fires AFTER the speech --
        brought it up.

        The old app did it here too, and in this order:
        `RRRobot/brain/reachyd/app.py:594-599`, "A person appeared: EARLY rest
        reset so the awake frame precedes the greet's speech" --
        `st.engine.rest.wake("presence")` and then `_rest_broadcast()`. The
        equivalent of that broadcast on this side is the frame appended to
        `frames_out`: `RunEngine.submit` emits every `decision.frames` entry
        before the run starts (`brain/turn/engine.py:653`), so the awake frame
        is on the socket ahead of the first `assistant_delta` of the greeting.

        `reason` is the trigger, so the `rest` frame says `presence` and the
        ledger's own rest rows can be joined to the arrival that caused them.
        """
        #: BRIEF 535: and a timer, which wakes the robot to do what was asked.
        if turn.trigger in WAKE_TRIGGERS and self.config.rest_mode != MODE_OFF:
            frame = self.wake_now("name" if name else turn.trigger,
                                  who=getattr(turn, "speaker", None))
            if frame is not None:
                frames_out.append(frame)
        return GateDecision.admitted(" ".join(trace) or "gates:off")

    def wake_now(self, reason: str, *, who: str | None = None) -> Any:
        """Wake the scalar, take the frame, save the row. The frame, or None.

        TASK 210 FACTORED THIS OUT OF `_early_wake`, WHICH WAS ITS ONLY
        CALLER, because it has a second one now and the three lines are a
        sequence rather than three statements: the frame must be taken AFTER
        the wake (it is the change the wake made) and the row written whether
        or not a frame came back (`take_frame`'s change gate legitimately
        returns None for a wake that moved nothing, and the row is still the
        state). A second caller that reimplemented them in a different order
        would be a wake the body never hears about, or a row that disagrees
        with the frame already sent.

        The second caller is `brain/mind_loop/loop.py`'s presence job, which
        wakes on an ARRIVAL EVENT with no turn behind it (task 210 ruling 1):
        before 2026-10-16 the only way out of sleep on somebody walking in was
        a greeting turn, so a robot that had nothing to say stayed asleep and
        still while Ryan stood in front of it. That caller has no `frames_out`
        to append to -- there is no decision and no run -- so it pushes the
        returned frame itself; `rest_mode` is checked by `_early_wake`
        above and by the mind loop's own wiring, not here, because this method
        is the mechanism and the policy belongs with each caller.
        """
        #: BRIEF 637: `who` reaches a groggy wake's cause ("<who>:woke it").
        self.rest.wake(reason, who=who)
        frame = self.rest.take_frame()
        self.rest.save(self.store, writer=self.writer)
        return frame

    @staticmethod
    def _apply(ruling: Ruling, mode: str, trace: list[str]) -> GateDecision | None:
        """Turn one gate's ruling into an outcome under its mode knob.

        Returns a `GateDecision` when the stack must stop here (an enforced
        drop), or None to fall through to the next gate. A shadow drop is
        recorded with a `shadow:` marker and admits.
        """
        if mode == MODE_OFF:
            return None  # the gate did not run; nothing to record
        if not ruling.drop:
            trace.append(ruling.verdict)
            return None
        if mode == MODE_SHADOW:
            gate, _, rest = ruling.verdict.partition(":")
            trace.append(f"{gate}:shadow:{rest}" if rest else f"{gate}:shadow")
            log.info(
                "%s: would-drop (shadow) -- %s", ruling.verdict, ruling.reason or "no reason"
            )
            return None
        trace.append(ruling.verdict)
        log.info("%s: DROP -- %s", ruling.verdict, ruling.reason or "no reason")
        if ruling.on_drop is not None:
            with contextlib.suppress(Exception):
                ruling.on_drop()
        return GateDecision(
            False, ruling.verdict, ruling.reason, overhear=ruling.overhear
        )

    # -- the room: who is in view (643 folded gate 1 into addressing) ------

    def _room_word(self, room: Mapping[str, Any] | None, wall: float) -> str:
        """643: one word for the room, the addressing decision's input.

        `presence_decision`'s words, as the presence gate recorded them:
        `present`; the blind three (`no-perception`, `daemon-stale`,
        `camera-dark`), which are NOT an empty room and admit as before; and
        for a fresh, camera-working row with nobody counted, who is still
        held present -- `held` when the room's tri-state names somebody
        (perception's `identity_states`: a face lost within its linger is
        `uncertain`, not gone; rulings 94, 103), `recent-presence-grace`
        within `presence_grace_s` of the last frame that showed anyone
        (652a: the row's `last_present_ts`, or a turn's own present reading;
        `engine.py:469-479`: one stale sample "must never deafen a live
        conversation"); 652: past that buffer `cannot-see` while his last
        direction has not been looked at since (`look_back`: the camera sees
        only where the head points) -- and only then `nobody-visible`. Never
        raises: a fault is `fail-open`, which is not empty.
        """
        try:
            respond, reason = presence_decision(
                room, wall, fresh_s=self.config.presence_fresh_s)
            if (respond and reason != "present") or not isinstance(room, Mapping):
                #: 652d: a blind reading is no evidence of an empty room
                self._sight = look_back.blind(self._sight, at=wall)
                #: BRIEF 745 (4): and a row past room-sense's bound is unknown.
                if (reason == "daemon-stale" and isinstance(room, Mapping)
                        and room_unknown(dict(room), wall)):
                    return ROOM_UNKNOWN
                return reason
            #: 652: every fresh, camera-working reading is evidence, folded
            #: into the one sighting: who was seen last and where, and whether
            #: a frame with nobody in it has since been taken with that
            #: bearing in the camera's cone.
            self._sight = look_back.observe(
                self._sight, frame_at=_epoch(room.get("ts")), nobody=not respond,
                framed_at=_epoch(room.get(ROOM_LAST_PRESENT_TS)),
                roster=room.get(ROOM_ROSTER),
                head_yaw=None if respond else self._head_yaw_now(),
                present_at=wall if respond else None)
            if respond:
                return reason
            held = room.get(ROOM_IDENTITY_STATES)
            if isinstance(held, Mapping) and held:
                return ROOM_HELD
            #: 652a: THE GRACE COUNTS FROM THE LAST FRAME THAT SHOWED HIM --
            #: the row's own `last_present_ts` (perception's wall stamp of the
            #: last fresh frame that counted anyone, `perception/room.py`),
            #: read off the row already in hand, so it costs no store read.
            #: 652: and past it the room is empty only once the camera has
            #: looked back at his last direction and found nobody there;
            #: until then it cannot see, which is not empty.
            return look_back.word(self._sight, wall=wall,
                                  buffer_s=self.config.presence_grace_s)
        except Exception as exc:
            log.debug("room reading errored (fail-open)", exc_info=True)
            if self._swallowed is not None:
                self._swallowed(SWALLOWED_SITE_GATE_PRESENCE, exc)
            return "fail-open"

    def _start_wall(self) -> float | None:
        try:
            return float(self.wall_clock())
        except Exception:  # noqa: BLE001 - a rig's clock not wired yet: held
            return None

    def seed_look_back(self) -> dict[str, Any]:
        """BRIEF 652d: a restart does not forget that he was just here.

        ONE read of the store at the start (`Brain._attach_look_back`): the
        newest person `entities` rows (their `last_seen`, and the newest
        body-frame bearing, `body_yaw_deg`/`yaw_frame`, 639's measured pose)
        and, when no row has a `last_seen`, the newest `person.enter` /
        `person.leave` row's own instant. Folded into the sighting by
        `look_back.seeded`, so the grace counts from when he was last seen and
        the look has a direction to go to. Never raises; returns what it did.
        """
        record: dict[str, Any] = {"seen_at": None, "bearing_deg": None,
                                  "from": None, "error": None}
        store = self.store
        if store is None:
            return record
        seen_at: float | None = None
        source: str | None = None
        bearing: tuple[str | None, float, float] | None = None
        try:
            rows = store.query("entities", where={"kind": SEED_ENTITY_KIND},
                               order="last_seen desc", limit=SEED_ENTITY_ROWS)
            for row in rows or ():
                if not isinstance(row, Mapping):
                    continue
                at = look_back.wall_of(row.get("last_seen"))
                if at is None:
                    continue
                if seen_at is None or at > seen_at:
                    seen_at, source = at, "entities"
                yaw = row.get("body_yaw_deg")
                if (bearing is None and row.get("yaw_frame") == look_back.BODY_FRAME
                        and isinstance(yaw, (int, float)) and not isinstance(yaw, bool)):
                    key = row.get("key")
                    bearing = (key if isinstance(key, str) and key else None,
                               float(yaw), at)
            if seen_at is None:
                #: BRIEF 798b (7): one seek per event, the newer kept: an
                #: `event IN (...)` walks the source by id on the live plan.
                events = sorted(
                    (row for event in (PERSON_ENTER, PERSON_LEAVE)
                     for row in store.query("ledger", {"source": SEED_PERCEPTION_SOURCE,
                                                       "event": event}, "id desc", 1)),
                    key=lambda r: int(r.get("id") or 0), reverse=True)[:1]
                for row in events or ():
                    payload = row.get("json") if isinstance(row, Mapping) else None
                    payload = payload if isinstance(payload, Mapping) else {}
                    at = look_back.wall_of(payload.get("at")) or look_back.wall_of(
                        row.get("ts"))
                    if at is not None:
                        seen_at, source = at, str(payload.get("event") or "ledger")
        except Exception as exc:  # noqa: BLE001 - an unread seed is no presence
            record["error"] = f"{type(exc).__name__}: {exc}"
            log.warning("look back: the sighting was not seeded: %s", record["error"])
            return record
        wall = self.wall_clock()
        self._sight = look_back.seeded(
            self._sight, seen_at=seen_at,
            who=None if bearing is None else bearing[0],
            bearing_deg=None if bearing is None else bearing[1],
            bearing_at=None if bearing is None else bearing[2],
            wall=wall, buffer_s=self.config.presence_grace_s)
        record.update(seen_at=self._sight.seen_at, bearing_deg=self._sight.bearing_deg,
                      **{"from": source})
        log.info("look back: seeded from %s (last seen %s s ago, bearing %s)", source,
                 None if seen_at is None else round(wall - seen_at, 1),
                 self._sight.bearing_deg)
        return record

    def _head_yaw_now(self) -> float | None:
        reader = self.head_yaw
        if reader is None:
            return None
        try:
            yaw = reader()
        except Exception:  # noqa: BLE001 - an unread yaw looks at nothing
            log.debug("look back: the head's yaw was not read", exc_info=True)
            return None
        if isinstance(yaw, bool) or not isinstance(yaw, (int, float)):
            return None
        return float(yaw)

    # -- 652: it looks before it stops listening ----------------------------

    def bind_look_back(self, *, head_yaw: Callable[[], float | None] | None = None,
                       look: Callable[[str | None, float], bool] | None = None,
                       loop: asyncio.AbstractEventLoop | None = None) -> None:
        """652: wire the head's yaw, the look, and the loop the look runs on."""
        if head_yaw is not None:
            self.head_yaw = head_yaw
        if look is not None:
            self.look = look
        if loop is not None:
            self._look_loop = loop

    def _on_loop(self, fn: Callable[[], Any]) -> None:
        loop = self._look_loop
        if loop is None:
            fn()
            return
        try:
            loop.call_soon_threadsafe(fn)
        except RuntimeError:
            log.debug("look back: the loop is closed")

    def send_look(self, why: str) -> bool:
        """652 (2): turn the head back to his last known direction, so the
        check happens. `why` is `turn` (a voice turn arrived with nobody in the
        picture) or `buffer` (the buffer ran out, the direction unlooked-at:
        asked once per absence by `observe_room`, refused or not). Never
        raises; True when the gaze route took it."""
        sight = self._sight
        if not look_back.look_wanted(sight) or sight.bearing_deg is None:
            return False
        self.look_counts[why] = self.look_counts.get(why, 0) + 1
        if self.look is None:
            return False
        try:
            sent = bool(self.look(sight.who, float(sight.bearing_deg)))
        except Exception as exc:  # noqa: BLE001 - a look never costs a turn
            log.debug("look back: the look was not sent", exc_info=True)
            if self._swallowed is not None:
                self._swallowed(SWALLOWED_SITE_GATE_PRESENCE, exc)
            return False
        if sent:
            self.look_counts["sent"] += 1
            log.info("look back (%s): the head goes to %.1f deg, where %s was last seen",
                     why, sight.bearing_deg, sight.who or "somebody")
        return sent

    def room_written(self, table: str, key: str | None) -> None:
        """652: the store's view hook on `state`: at most once a second, the
        room is observed OFF THE LOOP (`observe_room` on a worker thread), so
        the camera's look at his direction is seen between his turns. Runs in
        perception's write path: compare, schedule, return. Never raises."""
        try:
            if table != "state" or key != ROOM_STATE_KEY or self._look_loop is None:
                return
            job = self._observe_job
            if job is not None and not job.done():
                return
            wall = self.wall_clock()
            if wall - self._observed_at < LOOK_OBSERVE_EVERY_S:
                return
            self._observed_at = wall
            self._on_loop(self._start_observe)
        except Exception:  # noqa: BLE001 - a hook never costs a write
            log.debug("look back: the room hook failed", exc_info=True)

    def _start_observe(self) -> None:
        loop = self._look_loop
        if loop is not None:
            self._observe_job = loop.run_in_executor(None, self.observe_room)

    def observe_room(self) -> str:
        """652: one observation of the room, and the buffer's look when due.
        Reads the store: called off the loop (`room_written`) or by a test."""
        wall = self.wall_clock()
        word = self._room_word(read_room(self.store), wall)
        if word == look_back.WORD_CANNOT_SEE and look_back.buffer_look_due(
                self._sight, wall=wall, buffer_s=self.config.presence_grace_s):
            #: once per absence, marked here and not at the send, so a second
            #: observation before the loop sends it cannot ask again
            self._sight = dataclasses.replace(
                self._sight, buffer_look_for=self._sight.seen_at)
            self._on_loop(lambda: self.send_look("buffer"))
        return word

    def _empty_room_ruling(self, turn: Turn, wall: float) -> Ruling | None:
        """643 (4): a robot-own SPOKEN turn into a room with nobody in view.

        `UNPROMPTED_SPOKEN_TRIGGERS`; never his timer (535: "even if nobody is
        around") or an arrival greeting, which are a person reaching for the
        robot, and never the inner life, which is not spoken. None when the
        turn is not one of those or the room is not read empty.
        """
        if turn.trigger not in UNPROMPTED_SPOKEN_TRIGGERS:
            return None
        if self.config.addressing_mode == MODE_OFF:
            return None
        word = self._room_word(read_room(self.store), wall)
        if word != ROOM_NOBODY:
            return None
        return Ruling(True, f"addressing:{ROOM_NOBODY}",
                      "nobody in view to speak to", detail={"room": word})

    # -- the asleep refusal (task 171) ------------------------------------

    def _asleep_ruling(self, turn: Turn) -> Ruling | None:
        """A robot-origin turn while the robot sleeps. `None` means not ours.

        `None` rather than an open `Ruling` so the trace carries a token only
        when this clause had something to say: a `web` turn is not the robot's
        and an awake robot has no refusal to record, and a token on every
        non-voice turn would move the `gates:not-voice` population gx10-1's
        census is built on.

        The counter is per TRIGGER, because "the robot tried to act in its
        sleep" and "which part of it tried" are different questions and the
        second is the one that names a producer still missing its own door.
        """
        if turn.trigger not in ROBOT_TRIGGERS:
            return None
        if self.config.rest_mode == MODE_OFF:
            return None
        try:
            #: BRIEF 459: `quiet`, not `asleep` -- the backstop shuts from the
            #: first heavy blink, with every producer's own door.
            if not self.rest.quiet:
                return None
            depth = round(self.rest.depth, 3)
        except Exception as exc:
            log.debug("asleep refusal errored (fail-open)", exc_info=True)
            if self._swallowed is not None:
                self._swallowed(SWALLOWED_SITE_GATE_REST, exc)
            return None
        self.asleep_refusals[turn.trigger] = self.asleep_refusals.get(turn.trigger, 0) + 1
        self._write_asleep_row(turn, depth)
        return Ruling(
            True,
            f"rest:asleep:{turn.trigger}",
            f"asleep (depth {depth:.2f}), and {turn.trigger} is the robot's own",
            detail={"w": round(self.rest.w, 3), "depth": depth,
                    "trigger": turn.trigger},
        )

    def _write_asleep_row(self, turn: Turn, depth: float) -> None:
        """Its OWN ledger event, never a `kind='gate'` row. Never raises.

        A gate row for this would be the first `kind='gate'` row in the store
        whose `trigger` is not `voice` (3,977 of 3,977 today), so every census
        built on that population would change meaning under the same name --
        the instrument-arriving fault. A new event name leaves those alone and
        gives the refusal a row a census can read, which `_write_gate_row`'s
        own `trigger != "voice"` return would otherwise deny it: a refusal
        whose only trace is a counter in a live process is lost at the next
        restart.
        """
        if self.store is None:
            return
        try:
            self.store.append(
                "ledger",
                {
                    "source": LEDGER_SOURCE,
                    "json": {
                        "kind": "rest_asleep_refusal",
                        "session_id": turn.session_id,
                        "trigger": turn.trigger,
                        "depth": depth,
                        "w": round(self.rest.w, 3),
                        "resting": self.rest.resting,
                        "mode": self.config.rest_mode,
                    },
                },
                writer=self.writer,
            )
        except Exception:
            log.debug("asleep refusal row write failed", exc_info=True)

    # -- gate 2: rest name-gate -------------------------------------------

    def _rest(self, turn: Turn, now: float) -> Ruling:
        if self.config.rest_mode == MODE_OFF:
            return Ruling(False, "rest:off")
        try:
            if not self.rest.resting:
                return Ruling(False, "rest:awake")
            action, reason = rest_gate_decision(turn.text, True, self.config.all_names)
            if action == "wake":
                # The W bump itself happens AFTER the floor gate, in
                # `_early_wake`: "an un-addressed group line must neither wake
                # the doze nor become a turn" (`engine.py:760-761`).
                return Ruling(False, "rest:wake:name", reason)
            return Ruling(
                True,
                "rest:stir",
                f"resting, no wake name (W={self.rest.w:.2f})",
                detail={"w": round(self.rest.w, 3), "depth": round(self.rest.depth, 3)},
                on_drop=lambda: self.rest.stir("speech", now),
            )
        except Exception as exc:
            log.debug("rest gate errored (fail-open)", exc_info=True)
            if self._swallowed is not None:
                self._swallowed(SWALLOWED_SITE_GATE_REST, exc)
            return Ruling(False, "rest:fail-open")

    # -- gate 3: floor ----------------------------------------------------

    async def _floor(
        self, turn: Turn, room: Mapping[str, Any] | None, now: float, wall: float
    ) -> Ruling:
        if self.config.floor_mode == MODE_OFF:
            return Ruling(False, "floor:off")
        if turn.supersedes_run_id:
            # Rules 3, "Continuations never re-gated" (`engine.py:674-680`):
            # "the floor was granted when fragment 1 passed". No observe here
            # either -- RRRobot returns before the try.
            return Ruling(False, "floor:continuation")
        try:
            speaker = (turn.speaker or "?").strip() or "?"
            # Observe-not-log: every gated voice, including the drops.
            self.floor.observe(speaker, now)
            n_present = n_present_from(room, wall, fresh_s=self.config.floor_n_present_fresh_s)
            n_speakers = self.floor.n_speakers(now)
            engagement = self.floor.engagement(speaker, now)
            gaze = gaze_on_robot(room, speaker, wall)
            score = floor_score(
                name_hit=name_in(turn.text, self.config.all_names),
                n_present=n_present,
                n_speakers=n_speakers,
                engagement=engagement,
                gaze=gaze,
                theta0=self.config.floor_theta0,
            )
            detail = {
                "speaker": speaker,
                "n_present": n_present,
                "n_speakers": n_speakers,
                "E": round(engagement, 3),
                "gaze": gaze,
                "A": round(score.a, 3),
                "theta": round(score.theta, 3),
                "margin": round(score.margin, 3),
            }
            if score.name_hit:
                return Ruling(False, "floor:name", detail=detail)
            if score.solo:
                return Ruling(False, "floor:solo", detail=detail)

            busy = self._busy(turn.session_id)
            verdict = None
            if not busy:
                verdict = await self._classify(
                    turn,
                    room=room,
                    n_present=n_present,
                    n_speakers=n_speakers,
                    gaze=gaze,
                    now=now,
                )
                if verdict is not None and (verdict == VERDICT_RESPOND) != (
                    score.margin >= FLOOR_MARGIN_HI
                ):
                    # `engine.py:706-709`: the live-watch signal.
                    log.info(
                        "floor: classifier overrode the margin (verdict=%s margin=%.2f spk=%s)",
                        verdict,
                        score.margin,
                        speaker,
                    )
            detail["classifier"] = verdict or ("mid-reply" if busy else "none")

            # Rules 3, "Verdict precedence" and discrepancy D3: the classifier
            # is the arbiter, not a tie-breaker. The margin decides only when
            # the verdict is None -- unavailable, late, unparseable, or the
            # robot is mid-reply.
            if verdict == VERDICT_RESPOND:
                return Ruling(False, "floor:classifier:respond", detail=detail)
            if verdict is None and score.margin >= FLOOR_MARGIN_HI:
                return Ruling(False, "floor:margin:respond", detail=detail)

            which = "floor:classifier:ambient" if verdict else "floor:margin:ambient"

            def ambient() -> None:
                # Rules 3, "AMBIENT drop side effects" (C4): the overheard
                # ring, and a stir when the body is already down -- "room talk
                # keeps the doze light, never wakes".
                self.floor.overhear(turn.text, turn.speaker, now)
                if self.rest.depth > 0.0:
                    self.rest.stir("overheard", now)

            return Ruling(
                True,
                which,
                f"A={score.a:.2f} theta={score.theta:.2f} margin={score.margin:.2f}",
                detail=detail,
                on_drop=ambient,
            )
        except Exception as exc:
            log.debug("floor gate errored (fail-open)", exc_info=True)
            if self._swallowed is not None:
                self._swallowed(SWALLOWED_SITE_GATE_FLOOR, exc)
            return Ruling(False, "floor:fail-open")

    def _busy(self, session_id: str) -> bool:
        if self.robot_busy is None:
            return False
        try:
            return bool(self.robot_busy(session_id))
        except Exception:
            log.debug("robot_busy lookup failed; treating as idle", exc_info=True)
            return False

    async def _classify(
        self,
        turn: Turn,
        *,
        room: Mapping[str, Any] | None,
        n_present: int,
        n_speakers: int,
        gaze: bool,
        now: float,
    ) -> str | None:
        """The Tier B one-shot, under the 1.0 s deadline. Never raises.

        `engine.py:658-660`: "1.0s fail-open->margin". The deadline is on the
        whole call, not on the socket, so a gateway that hangs before its own
        timeout still costs the turn one second and no more.
        """
        if not self.config.floor_classifier or self.gateway is None:
            return None
        text = (turn.text or "").strip()
        if not text:
            return None
        try:
            message = _classifier_user_message(
                text,
                names=self._room_names(room, n_present),
                n_present=n_present,
                n_speakers=n_speakers,
                gaze=gaze,
                engaged_with=self.floor.engaged_with,
                engaged_ago_s=(now - self.floor.engaged_at) if self.floor.engaged_at else None,
                tail=self._exchange_tail(turn.session_id),
                overheard=[str(e.get("text") or "")[:60] for e in list(self.floor.overheard)[-3:]],
            )
            request = JsonRequest(
                tier=self.config.floor_tier,
                priority=FLOOR_CLASSIFY_PRIORITY,
                deadline_s=self.config.floor_deadline_s,
                thinking=False,  # "the cortex trap: thinking strands the answer"
                messages=[
                    {"role": "system", "content": FLOOR_CLASSIFY_SYS},
                    {"role": "user", "content": message},
                ],
                schema=FLOOR_CLASSIFY_SCHEMA,
                schema_name=FLOOR_CLASSIFY_SCHEMA_NAME,
                max_tokens=self.config.floor_max_tokens,
                **_sampling.request_kwargs(_sampling.PINNED),
                tags={"kind": "floor-classify"},
            )
            payload = await asyncio.wait_for(
                self.gateway.complete_json(request), self.config.floor_deadline_s
            )
            return parse_verdict(payload)
        except TimeoutError:
            log.info("floor classifier missed the %.1fs deadline", self.config.floor_deadline_s)
            return None
        except GatewayError as exc:
            log.info("floor classifier unavailable (%s)", exc)
            return None
        except asyncio.CancelledError:
            raise
        except Exception:
            log.debug("floor classifier failed soft", exc_info=True)
            return None

    @staticmethod
    def _room_names(room: Mapping[str, Any] | None, n_present: int) -> list[str]:
        """`engine.py:655-663`: names when the room model carries them cheaply."""
        if isinstance(room, Mapping):
            names = room.get("names")
            if isinstance(names, (list, tuple)):
                return [str(n) for n in names if n][:6]
            people = room.get("people")
            if isinstance(people, (list, tuple)):
                out = []
                for p in people[:6]:
                    if isinstance(p, Mapping):
                        out.append(str(p.get("name") or p.get("identity") or "?"))
                    else:
                        out.append(str(p))
                return out
        return []

    def _exchange_tail(self, session_id: str) -> list[str]:
        """The last few turns, speaker-tagged and clipped (`engine.py:664-671`).

        Context garnish: a store hiccup costs the classifier one section, not
        the turn.
        """
        if self.store is None:
            return []
        try:
            rows = self.store.query(
                "turns", where={"session_id": session_id}, order="id desc", limit=4
            )
        except Exception:
            log.debug("classifier tail read failed", exc_info=True)
            return []
        out: list[str] = []
        for row in reversed(rows[:3]):
            text = (row.get("text") or "").strip()
            if not text:
                continue
            who = (CANONICAL_NAME if row.get("role") == "assistant"
                   else (row.get("speaker") or "someone"))
            out.append(f"  {who}: {text[:80]}")
        return out

    # -- the terminal hook ------------------------------------------------

    def on_terminal(self, run: Run, state: RunState) -> tuple[Frame, ...]:
        """Rules 5, "Finalize order": floor engagement (FINAL only), then the
        rest wake or settle, then the terminal frame. Never raises.

        Rules 6: "LATE (FINAL: `wake('spoke')`)" and `engine.py:1493-1495`,
        "SILENT declines never wake it" -- a non-FINAL terminal `settle`s the
        half-roused body instead, W untouched.
        """
        out: list[Frame] = []
        #: BRIEF 843 (a): his turn's run that ended with no reply to him
        #: (its own guard inside: a failure here costs the rest nothing).
        self._canned_or_silent_on_terminal(run, state)
        try:
            #: BRIEF 511: a "mute yourself" whose acknowledgement's run ended
            #: unheard (its own guard: a failure here costs the rest nothing).
            self._mute_on_terminal(run, state)
        except Exception as exc:  # noqa: BLE001
            log.warning("mute: the run's end was not read for a request", exc_info=True)
            if self._swallowed is not None:
                self._swallowed(SWALLOWED_SITE_GATE_MUTE, exc)
        try:
            now = self.clock.now()
            if state is RunState.FINAL:
                self.floor.engaged(run.turn.speaker, now)
                if self.config.rest_mode != MODE_OFF:
                    # Task 43 Part B.3: the `rest` tool's armed doze takes the
                    # place of this run's late wake, which is the whole point
                    # of arming it -- `rest.py:233-254`, and the tool's own
                    # "the doze takes hold AFTER the reply lands".
                    #: BRIEF 459 (decision 176): ONLY HE WAKES IT. A FINAL run
                    #: woke W for every trigger, the robot's own unspoken
                    #: inner-life passes on `reachy-iv` among them, so the
                    #: robot kept itself awake by thinking. A run the robot
                    #: started itself (inner life, proposer, ritual, remark,
                    #: activity) leaves W alone, spoken or not; his reply to a
                    #: remark wakes it by the admitted-turn path (`_early_wake`).
                    doze = self.rest.consume_doze_intent(now)
                    if not doze and run.turn.trigger in WAKE_TRIGGERS:
                        self.rest.wake("spoke", now)
            elif self.config.rest_mode != MODE_OFF:
                self.rest.settle(state.wire)
            if self.config.rest_mode != MODE_OFF:
                frame = self.rest.take_frame(now)
                if frame is not None:
                    out.append(frame)
                self.rest.save(self.store, writer=self.writer)
        except Exception:
            log.debug("gate terminal hook failed", exc_info=True)
        return tuple(out)

    # -- the record -------------------------------------------------------

    # -- gate 4: addressing (task 228) ------------------------------------

    def _name_fixup_only_at_call(self, turn: Turn) -> None:
        """BRIEF 671 (2): with nobody in view, the near-name is rewritten only
        where it CALLS the robot.

        `fixups.fix_turn` ran at the submitter, before anyone knew the room,
        and rewrote every "Richie" to "Reachy". Here, with the room read and
        empty, the line is rebuilt from the microphone's words with the
        robot-name rules applied only to the calling span (`name_call` over
        the heard text -- the mishearings are wake names, so the positions
        are the same), so "The one that Richie likes." stays as heard and
        "Richie, come here." still reads "Reachy, come here.". Never raises:
        a fault leaves the text as the submitter left it.
        """
        raw = getattr(turn, "text_raw", None)
        if not raw:
            return
        try:
            from . import fixups

            call = _addressing_mod().name_call(raw, self.config.all_names)
            spans = () if call is None else ((call.start, call.end),)
            text = fixups.apply_only_at(raw, spans)
            turn.text = text
            turn.text_raw = None if text == raw else raw
        except Exception:  # noqa: BLE001 - a transcript fix never costs a turn
            log.debug("671: the name fixup was not narrowed", exc_info=True)

    def _addressing(
        self,
        turn: Turn,
        room: Mapping[str, Any] | None,
        now: float,
        wall: float,
        details: dict[str, Any] | None = None,
        *,
        dismissal_confirmed: bool = False,
        question: tuple[bool, str, Mapping[str, Any]] | None = None,
        room_word: str | None = None,
        unmute: Mapping[str, Any] | None = None,
        known_names: frozenset[str] | None = None,
        doubt_lines: float | None = None,
    ) -> Ruling:
        """Is this utterance the robot's to answer? Design 3.2, brief 228.

        **801: `unmute`** is `_unmute_evidence`'s weighing of his console
        unmute (None: no unmute of his, or faded past counting). Its `admits`
        reaches the state machine as `unmuted`; the weighing rides the row as
        `detail.addressing.unmute` whenever there was one, and the row's
        `why` is `unmute` when it carried the decision.

        **643: `room_word`** is `_room_word`'s reading, taken at the top of
        `_decide`; `nobody-visible` there admits only the robot's name
        (`all_names`, the sleep name gate's list), and the word rides the
        row as `detail.addressing.room` whatever it is, so a blind room's
        admission says which blindness it was.

        THE GATE READS; THE STATE MACHINE DECIDES. Everything this method does
        is fetch facts (the wake list, the roster's freshness word, whether the
        turn is a continuation) and write what came back (the transition row,
        the state row). The decision itself is `social/addressing.py`, which is
        pure -- so every transition in step 5's table is driven from a
        writer-built row and none of them needs this gate, a store or a clock.

        **OPENER 1 IS THE LIVE WAKE LIST PLUS `robot`**, and the token lands on
        the row. The census sized that before it shipped: `\brobot\b` is in 48
        of 492 of his turns against the name's 11, a 5.4x widening of what
        opens a conversation (results 228's census part). A boolean `name_hit`
        would have made the two unreadable apart for ever after.

        FAIL-OPEN, LIKE EVERY GATE IN THIS FILE, and here it matters more than
        anywhere: an exception admits the turn and says so in the verdict,
        because the failure mode this gate can have is a robot that stops
        answering the man in the room.
        """
        if self.config.addressing_mode == MODE_OFF:
            return Ruling(False, "addressing:off")
        try:
            mod = _addressing_mod()
            names = self.config.addressing_openers
            #: THE ROSTER'S OWN WORD, from the one place the age is computed,
            #: with the FLOOR gate's window so the two gates cannot disagree
            #: about what "fresh" meant on the same turn.
            word = room_age(
                room, wall, max_age_s=self.config.floor_n_present_fresh_s
            ).why
            if turn.run_id:
                self._roster_read[str(turn.run_id)] = word
                while len(self._roster_read) > MUTE_PENDING_MAX:
                    self._roster_read.pop(next(iter(self._roster_read)))
            before = self.addressing
            from ..social.question_floor import WHY_SPOKE

            floor_why = question[1] if (question and question[0]) else None
            step = mod.step_voice(
                before,
                text=turn.text or "",
                speaker=turn.speaker,
                names=names,
                now=now,
                roster=word,
                #: A CONTINUATION IS NEVER RE-ASKED. The floor gate tested the
                #: same field and its clause fired 0 times against 80 merges,
                #: because `_merge_locked` sets it AFTER the gate runs. That
                #: hole is closed here by the STATE and not by this flag: the
                #: merged fragment of a named utterance arrives while the
                #: state is already OPEN, so it is admitted for the right
                #: reason. The flag stays as the cheap short-circuit it is.
                in_flight=bool(turn.supersedes_run_id),
                #: 253: the engine's answer, already taken and consumed by
                #: `_dismissal_confirmed`. The state machine is handed a bool
                #: and never a client.
                dismissal_confirmed=dismissal_confirmed,
                #: **336: THE TURN'S KEY, SO THE ROW THIS TURN CAUSES CAN BE
                #: JOINED TO IT.** `RunEngine.submit` minted it before this
                #: gate ran. Results 334 finding 3: without it every read of
                #: "what did the addressing layer do with this turn" joined
                #: by a two-second window, and 93% of the asks had no
                #: transition inside one. The producers that are NOT a turn
                #: (`note_arrival`, `note_robot_spoke`, the speech edges,
                #: `tick`) pass nothing and their rows keep the null.
                run_id=turn.run_id,
                #: BRIEF 520: the pending question, read by `_question_floor`;
                #: 532: or a line it spoke that asked nothing, in its window.
                question=floor_why is not None and floor_why != WHY_SPOKE,
                spoke=floor_why == WHY_SPOKE,
                #: 643: nobody in view or held present -- only the name.
                #: 745 (4): and a room unknown (a row past the bound).
                nobody=room_word in ROOM_NAME_ONLY,
                robot_names=self.config.all_names,
                #: 801: his unmute, weighed with the line's other evidence.
                unmuted=bool(unmute and unmute.get("admits")),
                #: 843: his gaze on the robot, the floor gate's own reading:
                #: evidence of his own inside an open conversation.
                gaze=gaze_on_robot(room, turn.speaker, wall),
                #: 843b: the people it knows by name; only a KNOWN person
                #: called is evidence against him. The floor's reading of the
                #: line (`answered`, `subject`, ...) refuses nothing since
                #: 843b and rides the row as `question` for reading.
                known_names=known_names,
                #: 843b: a second voice is evidence against only in a room
                #: holding more than one person (the floor gate's count).
                n_present=n_present_from(
                    room, wall, fresh_s=self.config.floor_n_present_fresh_s),
                #: 843c: the floor's reading of the line as fit (True: on
                #: the robot's line, False: off its subject, None: could not
                #: judge), and the doubt level (None: doubt off).
                fits=(None if question is None
                      else _doubt_mod().fit_of(bool(question[0]), question[1])),
                doubt_lines=doubt_lines,
            )
            if step.why == _social_rows().ADDRESSING_WHY_NO_WHO:
                self._addressing_counts["reply_refused_no_who"] += 1
            self._addressing_apply(step)
            if (step.transition is not None
                    and step.transition.reason == _social_rows().ADDRESSING_BY_DISMISSAL):
                #: BRIEF 676: "be quiet" acted on. His turn is still answered
                #: (decision 105), but a reply that says nothing is the
                #: silence he asked for and gets no answer-now step.
                turn.silence_ruled = SILENCE_BE_QUIET
            if step.admit:
                #: 357: the grace's stamp, on the clock `decide` read.
                self._voice_admitted_at = now
            detail = {
                "from": before.state,
                "to": step.state.state,
                "why": step.why,
                "who": step.state.who,
                "token": step.state.token,
                "roster": word,
                "overheard": step.state.overheard,
                "window_left_s": step.state.window_left(now),
                #: 643: the room as the decision read it.
                "room": room_word,
                #: 843: who renews the conversation next, and the evidence of
                #: its own the line carried inside OPEN (None: none).
                "renewal": step.state.renewal,
                "evidence": step.evidence,
                #: 843c: the conversation's doubt after this line (on a
                #: close, the doubt it closed on) and what moved it.
                "doubt": round(float(step.state.doubt), 3),
                "doubt_moved": step.doubt_moved,
            }
            if question is not None:
                #: 520: the floor's word on the gate row, and the question's
                #: turn and kind when there was one.
                detail["question"] = question[1]
                detail["question_turn"] = question[2].get("question_turn")
                detail["question_kind"] = question[2].get("kind")
            if unmute is not None:
                #: 801: what his unmute weighed, and against what.
                detail["unmute"] = dict(unmute)
            if details is not None:
                details["addressing"] = dict(detail)
            if step.admit:
                return Ruling(False, f"addressing:{step.why}", detail=detail)
            return Ruling(
                True,
                f"addressing:{step.why}",
                reason="not addressed to the robot; stored as overheard",
                detail=detail,
                overhear=step.overhear,
            )
        except Exception as exc:
            log.debug("addressing gate errored (fail-open)", exc_info=True)
            if self._swallowed is not None:
                self._swallowed(SWALLOWED_SITE_GATE_ADDRESSING, exc)
            return Ruling(False, "addressing:fail-open")

    async def _doubt_lines(self) -> float | None:
        """BRIEF 843c: the doubt level (`social/doubt.level`, its knobs row,
        off the loop). None with the gate OFF or no store: doubt is then off
        and 843b judges alone. Never raises."""
        try:
            if self.config.addressing_mode == MODE_OFF or self.store is None:
                return None
            level = await asyncio.to_thread(_doubt_mod().level, self.store)
            self._doubt_level_last = level
            return level
        except Exception as exc:  # noqa: BLE001
            log.debug("addressing: the doubt level was not read", exc_info=True)
            if self._swallowed is not None:
                self._swallowed(SWALLOWED_SITE_GATE_ADDRESSING, exc)
            return None

    async def _known_names(
        self, turn: Turn, room: Mapping[str, Any] | None
    ) -> frozenset[str] | None:
        """BRIEF 843b: the people the robot knows by name
        (`social/known_names.read`, off the loop), read only when the line
        calls somebody by name other than the robot (`addressing.other_call`).
        None when there is no such call, the gate is OFF, or the read failed:
        nobody known, so no name is evidence against him. Never raises."""
        try:
            if (self.config.addressing_mode == MODE_OFF or self.store is None
                    or _addressing_mod().other_call(
                        turn.text or "", self.config.all_names) is None):
                return None
            from ..social import known_names

            return await asyncio.to_thread(
                known_names.read, self.store, room=room,
                robot_names=self.config.addressing_openers)
        except Exception as exc:  # noqa: BLE001
            log.debug("addressing: who it knows was not read", exc_info=True)
            if self._swallowed is not None:
                self._swallowed(SWALLOWED_SITE_GATE_ADDRESSING, exc)
            return None

    async def _question_floor(
        self, turn: Turn, room: Mapping[str, Any] | None, wall: float
    ) -> tuple[bool, str, Mapping[str, Any]] | None:
        """BRIEF 520: is a question the robot put to him pending for this line?

        `social/question_floor.py` decides; this reads the room's count with
        the floor gate's own window and runs the store reads in a thread.
        None when there is nothing to ask: the gate is OFF or the line is a
        fragment already being answered. **843: READ IN AN OPEN
        CONVERSATION TOO**, where a pending question is the evidence of his
        own that renews it (`addressing.step_voice`); until 843 OPEN
        admitted every line and the read was skipped there.
        Never raises: a fault is no floor, and the ordinary rules judge.
        """
        try:
            if (self.config.addressing_mode == MODE_OFF or self.store is None
                    or bool(turn.supersedes_run_id)):
                return None
            from ..social import question_floor

            n_present = n_present_from(
                room, wall, fresh_s=self.config.floor_n_present_fresh_s)
            return await asyncio.to_thread(
                question_floor.read, self.store, session_id=turn.session_id,
                text=turn.text or "", speaker=turn.speaker,
                speaker_epoch=turn.speaker_epoch, n_present=n_present, wall=wall)
        except Exception as exc:  # noqa: BLE001
            log.debug("addressing: the question floor was not read", exc_info=True)
            if self._swallowed is not None:
                self._swallowed(SWALLOWED_SITE_GATE_ADDRESSING, exc)
            return None

    async def _unmute_evidence(
        self, turn: Turn, room: Mapping[str, Any] | None, now: float, wall: float
    ) -> dict[str, Any] | None:
        """BRIEF 801: his console unmute as evidence this line is to the robot.

        `social/unmute_evidence.py` reads (in a thread: his newest console
        mute row, the half-life setting, the lines heard since, the music)
        and weighs it with this line's other evidence: the floor gate's
        count of voices, the room's count, his gaze. None when there is
        nothing to weigh: the gate is OFF, the line is a fragment already
        being answered, or there is no unmute of his still above the
        evidence floor. **843: READ IN AN OPEN CONVERSATION TOO**, where it
        is evidence of his own that renews it. Never raises.
        """
        try:
            if (self.config.addressing_mode == MODE_OFF or self.store is None
                    or bool(turn.supersedes_run_id)):
                return None
            from ..social import unmute_evidence

            reading = await asyncio.to_thread(
                unmute_evidence.read, self.store, session_id=turn.session_id, wall=wall)
            if reading is None:
                return None
            return unmute_evidence.weigh(
                reading, speaker=turn.speaker, speaker_epoch=turn.speaker_epoch,
                n_speakers=self.floor.n_speakers(now),
                n_present=n_present_from(
                    room, wall, fresh_s=self.config.floor_n_present_fresh_s),
                gaze=gaze_on_robot(room, turn.speaker, wall))
        except Exception as exc:  # noqa: BLE001
            log.debug("addressing: his unmute was not weighed", exc_info=True)
            if self._swallowed is not None:
                self._swallowed(SWALLOWED_SITE_GATE_ADDRESSING, exc)
            return None

    async def _dismissal_confirmed(self, turn: Turn, wall: float) -> bool:
        """TASK 253: ask the engine whether this sentence silences the robot.

        **THE ASK IS ON A CANDIDATE ONLY.** No candidate, no thread, no row,
        no counter -- a turn that carries none of the eight phrases costs
        exactly one regex, which is what `dismissal_candidate_in` already was
        before 253. That is what bounds the model call to the phrase rate.

        **NEVER RAISES AND NEVER BLOCKS THE LOOP.** The client's `decide`
        blocks by design (166: "must not be called from the event loop"), so
        it goes through `asyncio.to_thread`.

        **271 (DECISION 106 (a)) INVERTS WHAT A FAILURE MEANS, AND THIS IS
        THE WHOLE CHANGE.** Under 253 an exception, a timeout, an unreachable
        service, no bound asker, no answer and a hedge ALL returned False and
        withdrew nothing: the engine could only ENABLE. Ryan's ruling is that
        only `not_dismissal` saves, so each of those now WITHDRAWS, and the
        engine can only VETO. 261 is why: it hedged on both of his real
        dismissals and neither acted.

        The failure direction is therefore reversed on purpose. A box with no
        decision service honours "be quiet" on the phrase alone, which is the
        pre-253 behaviour -- and the cost is a false friend buying
        `WITHDRAW_S` of silence instead of a repeated sentence. He chose that
        after living with the other one.

        **THE ONE THING THAT STILL DOES NOT WITHDRAW** is a candidate read
        that RAISED: "could not tell whether this sentence is a candidate" is
        not a candidate, so there is no question to answer and no row. That
        branch is below and it is deliberately not in `DISMISSAL_BRANCHES`.

        The row is written on EVERY candidate, confirmed or not, because the
        question step 5 asks is how many candidates were false friends, and
        271 adds `DISMISSAL_BRANCH` so the five withdrawing paths stay
        countable apart.
        """
        try:
            index = _addressing_mod().dismissal_candidate_in(turn.text or "")
        except Exception as exc:  # noqa: BLE001 - an opinion is never an outage
            #: **THE CANDIDATE READ HAS ITS OWN GUARD, under THIS site and not
            #: the gate's.** "Could not tell whether this was a candidate" is
            #: a failure of the dismissal question, and it costs a withdrawal
            #: that may have been owed; the addressing gate goes on and admits
            #: the turn under its own handler. Counting both under one slug
            #: would make the two indistinguishable, and only one of them is a
            #: reason to look at the decision service.
            log.debug("dismissal candidate read raised", exc_info=True)
            if self._swallowed is not None:
                self._swallowed(SWALLOWED_SITE_GATE_DISMISSAL, exc)
            return False
        if index is None:
            return False
        rows_mod = _social_rows()
        #: BRIEF 886: this run's dismissal is the phrase's, whatever the
        #: engine answers, so a `go_quiet` on its reply adds nothing.
        self._note_dismissal_read(turn.run_id, rows_mod.DISMISSAL_ROUTE_PHRASE)
        if self.ask_dismissal is None:
            #: 271: no asker bound at all. Withdraws, under `unconfigured`
            #: with the `not_bound` fallback that already distinguished it
            #: from a configured asker that declined.
            self._dismissal_row(index=index, turn=turn, wall=wall,
                                chosen=None, p=None, ms=None,
                                fallback="not_bound", consumed=True,
                                branch=rows_mod.DISMISSAL_BRANCH_UNCONFIGURED)
            return True
        started = self.wall_clock()
        try:
            decision = await asyncio.to_thread(self.ask_dismissal, turn.text or "")
        except Exception as exc:  # noqa: BLE001 - an opinion is never an outage
            #: 271: the ask itself failed -- a timeout, a connection refused,
            #: a malformed reply. WITHDRAWS now; the exception type stays on
            #: the row as the fallback so the cause is still countable.
            log.debug("dismissal question raised (271: withdrawing)", exc_info=True)
            if self._swallowed is not None:
                self._swallowed(SWALLOWED_SITE_GATE_DISMISSAL, exc)
            self._dismissal_row(index=index, turn=turn, wall=wall,
                                chosen=None, p=None, ms=None,
                                fallback=type(exc).__name__, consumed=True,
                                branch=rows_mod.DISMISSAL_BRANCH_UNREACHABLE)
            return True
        ms = int(round((self.wall_clock() - started) * 1000.0))
        if isinstance(decision, str):
            #: THE ASKER NAMING WHY THERE IS NO ANSWER. `not_configured` is
            #: the live case on a box with no decision service, and it must
            #: not read as `no_answer`: one says the engine was asked and
            #: said nothing, the other says it was never asked at all. 271:
            #: withdraws, and the asker's own word stays the fallback.
            self._dismissal_row(index=index, turn=turn, wall=wall,
                                chosen=None, p=None, ms=None,
                                fallback=decision, consumed=True,
                                branch=rows_mod.DISMISSAL_BRANCH_UNCONFIGURED)
            return True
        questions = _questions_mod()
        #: 271: `gated=False`. The floor is still COMPUTED and still fed to
        #: 255 step 4's inert watch from inside `consume`; it no longer
        #: vetoes. Decision 106 (a): a hedge under the floor acts.
        chosen = questions.consume(
            decision,
            min_p=self.config.dismissal_min_p,
            allowed=questions.DISMISSAL_WITHDRAWING,
            gated=False,
        )
        #: **THE BRANCH IS DECIDED FROM FACTS, NOT FROM `chosen` ALONE.**
        #: `consume` returns None for two opposite situations -- the engine
        #: said `not_dismissal` (the one answer that SAVES) and the engine
        #: gave no answer at all (a withdrawal) -- so reading `chosen is
        #: None` as "do not withdraw" would reinstate 253's direction for
        #: every failure mode while looking like 271. The save is asserted
        #: positively, against the one verdict that earns it.
        if decision is None:
            branch = rows_mod.DISMISSAL_BRANCH_NO_ANSWER
        elif decision.chosen == questions.DISMISSAL_NO:
            branch = None
        elif chosen == questions.DISMISSAL_YES:
            branch = rows_mod.DISMISSAL_BRANCH_CONFIRMED
        else:
            #: `unclear` -- and anything the engine returns that is not one
            #: of the three declared options. Only `not_dismissal` saves, so
            #: an answer nobody declared acts rather than being discarded
            #: into the saving path by its own unfamiliarity.
            branch = rows_mod.DISMISSAL_BRANCH_HEDGE
        self._dismissal_row(
            index=index, turn=turn, wall=wall,
            chosen=None if decision is None else decision.chosen,
            p=None if decision is None else decision.top_p,
            ms=ms,
            fallback=None if decision is not None else "no_answer",
            consumed=branch is not None,
            branch=branch,
        )
        #: 255 step 4: `consume` above fed the watch; this is the store-side
        #: half, and the gate is the only holder of a store on this path.
        _inert_mod().inert_rows(
            self.store, writer=self.writer,
            event=FLOOR_INERT_EVENT, source=DECISION_SOURCE, at=float(wall))
        return branch is not None

    def _dismissal_row(self, *, index: int | None, turn: Turn, wall: float,
                       chosen: str | None, p: float | None, ms: int | None,
                       fallback: str | None, consumed: bool = False,
                       branch: str | None = None,
                       route: str | None = None,
                       chars: int | None = None) -> None:
        """One `social.dismissal` row per CANDIDATE. 2026-10-13's shape.

        A decision's own numbers on its row: what was asked, what came back,
        how sure it was, how long it took, and whether it acted. The utterance
        is a LENGTH and the phrase is an INDEX -- neither can carry a fragment
        of what he said, which `ADDRESSING_CHARS` already established for the
        transition row and which matters more here, because the sentences this
        row samples are by construction the ones where he is telling the robot
        to go away.
        """
        if self.store is None:
            return
        rows_mod = _social_rows()
        try:
            self.store.append(
                "ledger",
                {
                    "source": rows_mod.SOURCE,
                    "json": {
                        "event": rows_mod.DISMISSAL_EVENT,
                        "ts": _addressing_stamp(wall),
                        rows_mod.DISMISSAL_PHRASE_INDEX: index,
                        rows_mod.DISMISSAL_CHARS: (
                            len(turn.text or "") if chars is None else int(chars)),
                        rows_mod.DISMISSAL_WHO: (turn.speaker or "").strip() or None,
                        rows_mod.DISMISSAL_VERDICT: chosen,
                        rows_mod.DISMISSAL_P: p,
                        rows_mod.DISMISSAL_MS: ms,
                        rows_mod.DISMISSAL_FALLBACK: fallback,
                        rows_mod.DISMISSAL_WITHDREW: bool(consumed),
                        rows_mod.DISMISSAL_FOR_S: (
                            _addressing_mod().WITHDRAW_S if consumed else None
                        ),
                        #: 271: which of the five withdrawing paths acted,
                        #: NULL on the one verdict that saves.
                        rows_mod.DISMISSAL_BRANCH: branch,
                        #: BRIEF 886: the list at this gate, or `go_quiet`.
                        rows_mod.DISMISSAL_ROUTE: (
                            route or rows_mod.DISMISSAL_ROUTE_PHRASE),
                    },
                },
                writer=self.writer,
            )
        except Exception:
            log.debug("social.dismissal row failed", exc_info=True)
        if consumed:
            #: BRIEF 848 (3): a dismissal that withdrew it is felt, as the
            #: mirror of an exchange he liked, under its own cause.
            try:
                from mind import mood as _mood

                who = (turn.speaker or "").strip().lower() or "someone"
                _mood.felt_row(self.store, time.time(), *_mood.DISMISSED,
                               source=rows_mod.DISMISSAL_EVENT, cause=f"{who}:sent it away")
            except Exception:
                log.debug("the dismissal was not felt", exc_info=True)

    def _note_dismissal_read(self, run_id: str | None, route: str) -> None:
        """BRIEF 886: remember which route read a dismissal on this run."""
        key = str(run_id or "")
        if not key:
            return
        self._dismissal_read[key] = route
        while len(self._dismissal_read) > MUTE_PENDING_MAX:
            self._dismissal_read.pop(next(iter(self._dismissal_read)))

    def note_quiet_tool(self, run_id: str | None, *, who: str | None = None,
                        text: str = "") -> str:
        """BRIEF 886: the reply's `go_quiet` tool read his "be quiet".

        The SAME path a confirmed dismissal phrase takes at this gate: one
        `social.dismissal` row that withdrew (`route: tool`, felt as the
        phrase's is, 848 (3)), and the close `step_voice` makes on it
        (`addressing.step_dismissed`, reason `dismissal`) taken by
        `_addressing_apply`, which writes the transition and withdraws that
        person's bids for `addressing.WITHDRAW_S`, and the told-silent damper
        (`route_effects.stamp_told_silent`, the mind loop's own stamp). His
        next lines are overheard; the tool rules his turn's silence
        (`Turn.silence_ruled`). No phrase is added; no timer.

        Returns `QUIET_TOOL_CLOSED` (done, or already done by the tool on this
        run), `QUIET_TOOL_PHRASE` (the candidate list already read this run:
        its path and the engine's answer stand) or `QUIET_TOOL_NO_RUN`.
        Never raises."""
        try:
            key = str(run_id or "")
            if not key:
                return QUIET_TOOL_NO_RUN
            rows_mod = _social_rows()
            held = self._dismissal_read.get(key)
            if held == rows_mod.DISMISSAL_ROUTE_PHRASE:
                return QUIET_TOOL_PHRASE
            if held == rows_mod.DISMISSAL_ROUTE_TOOL:
                return QUIET_TOOL_CLOSED
            self._note_dismissal_read(key, rows_mod.DISMISSAL_ROUTE_TOOL)
            who = (who or "").strip() or None
            wall = self.wall_clock()
            self._dismissal_row(
                index=None, turn=Turn(text="", speaker=who), wall=wall,
                chosen=None, p=None, ms=None, fallback=None, consumed=True,
                branch=rows_mod.DISMISSAL_BRANCH_CONFIRMED,
                route=rows_mod.DISMISSAL_ROUTE_TOOL, chars=len(text or ""))
            self._addressing_apply(_addressing_mod().step_dismissed(
                self.addressing, now=self.clock.now(), who=who, text=str(text or ""),
                names=self.config.addressing_openers,
                roster=self._roster_read.get(key), run_id=key))
            #: Planning's ruling: the told-silent damper, stamped as the mind
            #: loop's `capture_told_silent` stamps it for the phrase (its own
            #: write, at the wall clock; the capture cannot read other words).
            if self.store is not None:
                from ..mind_loop.route_effects import stamp_told_silent

                stamp_told_silent(self.store, wall)
            log.info("quiet: %s asked it to be quiet on run %s (the tool); closed "
                     "and withdrawn", who, key)
            return QUIET_TOOL_CLOSED
        except Exception as exc:  # noqa: BLE001 - a request never costs a turn
            log.warning("quiet: the tool's request did not take", exc_info=True)
            if self._swallowed is not None:
                self._swallowed(SWALLOWED_SITE_GATE_DISMISSAL, exc)
            return QUIET_TOOL_NO_RUN

    def _addressing_apply(self, step: Any) -> None:
        """Take a `Step`: store the state, write its row, honour a withdrawal.

        **228 STEP 1b EXTRACTED THIS, AND THE EXTRACTION IS THE POINT.** It
        was the tail of `_addressing` and the only producer was the voice
        path. Step 1b adds three more, and four copies of "set the state,
        write the transition, save" is four places for the withdrawal to be
        forgotten -- which is how `step_arrival` and `step_tick` came to be
        written, tested and never called at all.

        Total: a transition that cannot be written must not cost the caller
        its state change, because the state is what the next turn reads.
        """
        self.addressing = step.state
        if step.transition is not None:
            self._count_window(step.transition)
            self._addressing_row(step.transition)
            if step.transition.reason == _social_rows().ADDRESSING_BY_DISMISSAL:
                self._addressing_withdraw(step.transition.who)
        self._addressing_save()

    def conversation_open(self) -> bool | None:
        """TASK 356: the one bit the body's eyes read, off the addressing state.

        True for OPEN or OPENING, False for CLOSED, and None -- "cannot say",
        which the body reads as UNKNOWN and fails open on -- whenever the
        gate is not ENFORCING (off or shadow: closed speech is not overheard
        there, it is answered) or the state is anything else. Never raises.
        """
        try:
            if self.config.addressing_mode != MODE_ENFORCE:
                return None
            state = getattr(self.addressing, "state", None)
            rows = _social_rows()
            if state in (rows.ADDRESSING_OPEN, rows.ADDRESSING_OPENING):
                return True
            if state == rows.ADDRESSING_CLOSED:
                return False
        except Exception:  # noqa: BLE001 - fail toward UNKNOWN
            log.debug("addressing: the conversation bit was not read", exc_info=True)
        return None

    def arrival_in_conversation(self) -> str | None:
        """BRIEF 357: the clause that makes an arrival greeting NOT owed.

        The mind loop asks this before it submits `presence.turn_for` for an
        arrival wake: a conversation OPEN or OPENING with anyone, or a voice
        turn this gate admitted within `presence_greet_grace_s`. None means
        the greeting is owed (a quiet room), exactly as before 357.

        Reads only what the stack holds -- the state and its own stamp -- on
        its own clock, so the grace and `since` cannot disagree. Off when the
        addressing gate is off, like every producer here. Never raises: an
        arrival that cannot be judged is greeted as it was.
        """
        if self.config.addressing_mode == MODE_OFF:
            return None
        try:
            return _addressing_mod().arrival_in_conversation(
                self.addressing,
                voice_admitted_at=self._voice_admitted_at,
                now=self.clock.now(),
                grace_s=self.config.presence_greet_grace_s,
            )
        except Exception as exc:  # noqa: BLE001 - fail toward today's greeting
            log.debug("addressing: the arrival was not judged", exc_info=True)
            if self._swallowed is not None:
                self._swallowed(SWALLOWED_SITE_GATE_ADDRESSING, exc)
            return None

    def note_arrival(self, who: str | None) -> str | None:
        """OPENER 2: somebody arrived and the robot is greeting them.

        228 step 1b. `step_arrival` shipped with no production caller, so in
        gx10-1's measured window 132 `person.enter` rows gave this its chance
        and it fired 0 times. The caller is the mind loop, at the point it
        submits perception's arrival wake as a turn -- named in results 228
        -- because that is where the WAKE is, and the wake is the only thing
        that carries the person: the arrival turn itself reaches the engine
        with `via=None` and a NULL `turns.source` (brief 163), so a state
        machine taking its `who` from the turn would open with nobody.

        Returns the transition's `why`, or None when the gate is off, so the
        caller can record what its event did without reaching into the state.
        Never raises: an arrival that cannot be noted must still be greeted.
        """
        if self.config.addressing_mode == MODE_OFF:
            return None
        try:
            step = _addressing_mod().step_arrival(
                self.addressing, who=who, now=self.clock.now())
            self._addressing_apply(step)
            return str(step.why)
        except Exception as exc:  # noqa: BLE001 - fail-open, like every gate here
            log.debug("addressing: the arrival was not noted", exc_info=True)
            if self._swallowed is not None:
                self._swallowed(SWALLOWED_SITE_GATE_ADDRESSING, exc)
            return None

    def addressing_counts(self) -> dict[str, int]:
        """359: `bid_no_window` and `reply_refused_no_who`, for `/health`."""
        return dict(self._addressing_counts)

    def _count_window(self, transition: Any) -> None:
        """BRIEF 385: one more window opened by `transition.reason`. Never raises."""
        try:
            rows = _social_rows()
            if (transition.frm == rows.ADDRESSING_CLOSED
                    and transition.to in (rows.ADDRESSING_OPENING,
                                          rows.ADDRESSING_OPEN)):
                reason = str(transition.reason)
                self._windows_opened[reason] = self._windows_opened.get(reason, 0) + 1
        except Exception:  # noqa: BLE001 - a counter never costs a transition
            log.debug("addressing: the window was not counted", exc_info=True)

    def windows_health(self) -> dict[str, dict[str, int]]:
        """BRIEF 385: `/health.social.windows` -- `opened` by opener, `none` by why.

        Every opener in `rows.WINDOW_OPENERS` and every reason in
        `rows.WINDOW_NONE_REASONS` is present, zeros included, so "none
        happened" and "not published" read differently; a reason outside the
        opener list (a future one) is still counted under its own word.

        BRIEF 394: `who` counts every `remark` window (from CLOSED, or a new
        remark re-opening an OPENING) by `rows.WHO_SOURCES`, zeros included.
        So `who` sums to at least `opened.remark`; it is larger by the remarks
        that re-opened a window already waiting.
        """
        rows = _social_rows()
        opened = dict.fromkeys(rows.WINDOW_OPENERS, 0) | self._windows_opened
        none = dict.fromkeys(rows.WINDOW_NONE_REASONS, 0) | self._windows_none
        who = dict.fromkeys(rows.WHO_SOURCES, 0) | self._windows_who
        return {"opened": opened, "none": none, "who": who}

    def note_robot_spoke(self, who: str | None, *, bid: bool = False,
                         none: str | None = None,
                         who_source: str | None = None) -> str | None:
        """The robot finished saying something of its own -- the window's base.

        228 step 1b. This is the producer step 4's reply window CONSUMES, and
        it had no caller either: from CLOSED a remark is the robot opening a
        conversation (OPENING, `spoke_at` stamped), and inside an OPEN one it
        re-stamps the base and changes no state, which is the brief's own
        line. Without it `spoke_at` was only ever set by the voice path, so
        the 20 s window existed for replies the robot made to being spoken
        to and not for the remarks it started.

        **THE STAMP IS THIS CLOCK'S.** `spoke_at` is compared against
        `window_left`'s `now`, and the two must come from one clock -- the
        fault 1b takes off the health surface, which must not be reintroduced
        at a producer.
        """
        if self.config.addressing_mode == MODE_OFF:
            return None
        if bid:
            #: **359 / DECISION 138: A WORDLESS BID OPENS NO WINDOW.** Ryan's
            #: rule: "if no new person is detected (no greeting fired) and
            #: speech doesn't include Reachy or Ryan, it shouldn't open the
            #: gate". `step_robot_spoke` is not stepped: CLOSED stays CLOSED
            #: with `overheard` untouched, an open conversation keeps its
            #: base. Twice on 2026-11-01 (18:10Z, 19:01Z) a glance's window
            #: took somebody's unaddressed line as its reply.
            self._addressing_counts["bid_no_window"] += 1
            none = _social_rows().WINDOW_NONE_BID
        if none is not None:
            #: **BRIEF 385: AN ACT THAT SAID NOTHING OPENS NOTHING.** A refused
            #: decision, a spoken rung that delivered no words, a rung that is
            #: not speech, an empty room: `step_robot_spoke` is not stepped and
            #: the flag is not raised. 26 of 33 flag windows of 11-06/07 were
            #: these, opened as `remark` with chars 0.
            self._windows_none[none] = self._windows_none.get(none, 0) + 1
            return str(self.addressing.state)
        try:
            rows = _social_rows()
            #: BRIEF 394: a caller that named no source is read honestly --
            #: nobody is `none`, a person it did not explain is the item's.
            source = who_source or (rows.WHO_SOURCE_NONE if who is None
                                    else rows.WHO_SOURCE_ITEM)
            step = _addressing_mod().step_robot_spoke(
                self.addressing, who=who, now=self.clock.now(),
                who_source=source)
            self._addressing_apply(step)
            if (step.transition is not None
                    and step.transition.reason == rows.ADDRESSING_BY_REMARK):
                self._windows_who[source] = self._windows_who.get(source, 0) + 1
            return str(step.why)
        except Exception as exc:  # noqa: BLE001
            log.debug("addressing: the robot's utterance was not noted",
                      exc_info=True)
            if self._swallowed is not None:
                self._swallowed(SWALLOWED_SITE_GATE_ADDRESSING, exc)
            return None

    def note_speech_started(self, reason: str | None = None,
                            run_id: str | None = None) -> str | None:
        """296 STEP 2: the robot's audio STARTED -- the window is not running.

        The producer for `step_speech_started`, wired to the RISING edge of
        `speaking_state.SpeakingWriter.note` (`app._bind_speech_edges`), the
        twin of `note_speech_ended` below.

        **WHY A SECOND EDGE AT ALL.** The window is measured from the end of
        the robot's speech, and until 296 nothing told this state machine a
        sentence had begun -- so during a long reply the only base in force
        was the end of the PREVIOUS one and `step_tick` closed the
        conversation `unanswered` while the robot was still talking: 4 of 4
        such closes in the measured day fired 11.2 to 35.3 s before the next
        drain (results 296 section 3.1).

        **THE STAMP IS THIS CLOCK'S**, for the reason every producer here
        gives: it is compared against `window_left`'s `now`.

        Returns the step's `why`, or None when the gate is off. Never
        raises: a missed rising edge leaves the pre-296 behaviour, which is
        a window that may close early, and not a dropped reply.
        """
        if self.config.addressing_mode == MODE_OFF:
            return None
        try:
            if run_id:
                #: 904 (b): this run's audio began.
                self._audio_runs.pop(str(run_id), None)
                self._audio_runs[str(run_id)] = None
                while len(self._audio_runs) > AUDIO_RUNS_MAX:
                    self._audio_runs.pop(next(iter(self._audio_runs)))
            step = _addressing_mod().step_speech_started(
                self.addressing, now=self.clock.now(), run_id=run_id)
            self._addressing_apply(step)
            return str(step.why)
        except Exception as exc:  # noqa: BLE001
            log.debug("addressing: the start of the robot's speech (%s) was "
                      "not noted", reason, exc_info=True)
            if self._swallowed is not None:
                self._swallowed(SWALLOWED_SITE_GATE_ADDRESSING, exc)
            return None

    def _canned_or_silent_on_terminal(self, run: Run, state: RunState) -> None:
        """BRIEF 843 (a): a voice turn of his whose run said no reply to him.

        Three ends, read from the run and nothing else: a FINAL whose line
        is one of the engine's canned lines (`addressing.not_a_reply_line`:
        534's lost line, 842's engine-down notice), a SILENT run (withheld:
        nothing was said, 842's offline acknowledgement among them), and an
        ERROR (nothing was said and no line stood in). Each is noted by
        `note_not_a_reply`. A FINAL reply, an ABORTED run (merged into the
        next or barged) and the robot's own runs (not `voice`) are not this.
        Never raises.
        """
        try:
            if getattr(run.turn, "trigger", None) != "voice":
                return
            if state is RunState.ABORTED:
                self._aborted_over_talk(run)
                return
            if (state is RunState.FINAL
                    and _addressing_mod().not_a_reply_line(getattr(run, "text", None))):
                why = "canned"
            elif state in (RunState.SILENT, RunState.ERROR):
                why = state.value
            else:
                return
            self.note_not_a_reply(run.run_id, why)
        except Exception as exc:  # noqa: BLE001
            log.debug("addressing: a run's end was not read for a reply",
                      exc_info=True)
            if self._swallowed is not None:
                self._swallowed(SWALLOWED_SITE_GATE_ADDRESSING, exc)

    def _aborted_over_talk(self, run: Run) -> None:
        """BRIEF 904 (b): his turn's run ABORTED before any of its audio
        (no rising edge held for it) because talk went on over it
        (`ABORTED_OVER_TALK_WHYS`): evidence against, by weight, on the
        open conversation's doubt (`addressing.step_aborted_over_talk`).
        The level is the one the gate last read (`_doubt_level_last`);
        None (doubt off, or never read) moves nothing."""
        if self.config.addressing_mode == MODE_OFF or self._doubt_level_last is None:
            return
        if str(run.run_id) in self._audio_runs:
            return
        from .why import abort_why

        cause = abort_why(getattr(run, "reason", None),
                          origin=getattr(run, "abort_origin", "engine"))
        if cause not in ABORTED_OVER_TALK_WHYS:
            return
        self._addressing_apply(_addressing_mod().step_aborted_over_talk(
            self.addressing, now=self.clock.now(), doubt_lines=self._doubt_level_last))

    def note_not_for_me(self, run_id: str | None, *, who: str | None = None) -> str:
        """BRIEF 904 (a): the reply's `not_for_me` read the line it was handed
        as not addressed to it. The conversation closes `doubt`
        (`addressing.step_not_for_me`, taken by `_addressing_apply`, which
        writes the transition), and his turn's row is marked overheard
        (`Store.mark_overheard`), so nothing is built on it. Returns
        `NOT_FOR_ME_CLOSED` (done, or already done on this run) or
        `NOT_FOR_ME_NO_RUN`. Never raises."""
        try:
            key = str(run_id or "")
            if not key:
                return NOT_FOR_ME_NO_RUN
            if key in self._not_for_me_runs:
                return NOT_FOR_ME_CLOSED
            self._not_for_me_runs[key] = None
            while len(self._not_for_me_runs) > NOT_A_REPLY_MAX:
                self._not_for_me_runs.pop(next(iter(self._not_for_me_runs)))
            who = (who or "").strip() or None
            if self.config.addressing_mode != MODE_OFF:
                self._addressing_apply(_addressing_mod().step_not_for_me(
                    self.addressing, now=self.clock.now(), who=who, run_id=key,
                    doubt_lines=self._doubt_level_last))
            if self.store is not None:
                self.store.mark_overheard(run_id=key, writer=self.writer)
            log.info("not for me: run %s's line was not addressed to it (the reply's "
                     "own reading); closed and overheard", key)
            return NOT_FOR_ME_CLOSED
        except Exception as exc:  # noqa: BLE001 - a reading never costs a turn
            log.warning("not for me: the reply's reading did not take", exc_info=True)
            if self._swallowed is not None:
                self._swallowed(SWALLOWED_SITE_GATE_ADDRESSING, exc)
            return NOT_FOR_ME_NO_RUN

    def note_not_a_reply(self, run_id: str | None, why: str) -> str | None:
        """BRIEF 843 (a): this run's line, if it has one, is NOT a reply to
        him -- a canned fault line, 842's engine-down notice, a withheld or
        silent run. It is no evidence a conversation is under way: it opens
        and renews nothing (`addressing.ended_without_reply`), and its audio's
        falling edge, when it comes, re-stamps nothing (`note_speech_ended`).

        `why` is held under the run id, bounded by `NOT_A_REPLY_MAX` and
        never by a clock. Returns the step's `why`, or None when the gate is
        off. Never raises.
        """
        if self.config.addressing_mode == MODE_OFF:
            return None
        try:
            if run_id:
                self._hold_not_a_reply(str(run_id), str(why))
            step = _addressing_mod().ended_without_reply(
                self.addressing, now=self.clock.now())
            self._addressing_apply(step)
            return str(step.why)
        except Exception as exc:  # noqa: BLE001
            log.debug("addressing: a line that was not a reply was not noted",
                      exc_info=True)
            if self._swallowed is not None:
                self._swallowed(SWALLOWED_SITE_GATE_ADDRESSING, exc)
            return None

    def _hold_not_a_reply(self, key: str, why: str) -> None:
        """843: hold `key` in `_not_replies`, newest last, bounded by count."""
        self._not_replies.pop(key, None)
        self._not_replies[key] = why
        while len(self._not_replies) > NOT_A_REPLY_MAX:
            self._not_replies.pop(next(iter(self._not_replies)))

    def _line_of(self, reason: str | None, run_id: str | None) -> str:
        """843 (a): what the robot's line was, for its audio's falling edge:
        not a reply (held in `_not_replies`), cut (the gateway's
        `reply_cancelled`), or a reply that ran to its end."""
        rows = _social_rows()
        if run_id and str(run_id) in self._not_replies:
            return rows.ADDRESSING_LINE_NOT_A_REPLY
        if reason == SPEAKING_REASON_CANCELLED:
            return rows.ADDRESSING_LINE_CUT
        return rows.ADDRESSING_LINE_REPLY

    def note_speech_ended(self, reason: str | None = None,
                          run_id: str | None = None) -> str | None:
        """260 STEP 2: the robot's audio stopped -- the window's REAL base.

        The producer for `step_speech_ended`, wired to the falling edge of
        `speaking_state.SpeakingWriter.note` (`app._bind_speech_edges`).
        `note_robot_spoke` above is the OCCASION and stays where it is; this
        is the end of the sentence that occasion started, and until 260 the
        20 s window was measured from the wrong end of it.

        **ONE EDGE, BOTH PATHS.** The robot's self-initiated remark and its
        reply to Ryan both reach the speech pipeline as a `Turn` through the
        same engine (`remark_turn` builds one with `session_id="reachy"`), so
        both end at `VoiceSession._note_speaking(False, ...)` and there is no
        second site here to drift from the first. `reason` is the gateway's
        word for the edge -- drained, cancelled, or the socket closing -- and
        all three are the robot's audio stopping; it is taken for the log and
        not branched on, because a barge-in ends the sentence as surely as
        running out of clauses does.

        **THE STAMP IS THIS CLOCK'S**, for the reason `note_robot_spoke`
        gives: `spoke_at` is compared against `window_left`'s `now`.

        **AND IT IS STILL PROVISIONAL SINCE THE 2026-10-24 AMENDMENT.** The
        gateway's drain is 1.929 s before the room's (results 267), so this
        stamp now also records WHICH RUN it belongs to and
        `note_speaker_drained` below supersedes it when the Pi's report for
        that run lands. `run_id` is the one the falling edge already carried
        (`speaking_state.SpeakingWriter.note`); None leaves the base
        unmatchable and therefore un-re-stampable, which is the gateway
        fallback reached by absence rather than by a branch.

        Returns the step's `why`, or None when the gate is off. Never raises:
        a base that cannot be re-stamped leaves the provisional one standing,
        which is the pre-260 behaviour and not a new failure.
        """
        if self.config.addressing_mode == MODE_OFF:
            return None
        try:
            #: 843 (a): a line that was not a reply, or a reply cut off,
            #: renews nothing.
            step = _addressing_mod().step_speech_ended(
                self.addressing, now=self.clock.now(), run_id=run_id,
                line=self._line_of(reason, run_id))
            self._addressing_apply(step)
            return str(step.why)
        except Exception as exc:  # noqa: BLE001
            log.debug("addressing: the end of the robot's speech (%s) was "
                      "not noted", reason, exc_info=True)
            if self._swallowed is not None:
                self._swallowed(SWALLOWED_SITE_GATE_ADDRESSING, exc)
            return None

    def _note_mute_request(self, turn: Turn, wall: float) -> None:
        """BRIEF 501: his admitted turn said "mute yourself"; hold the mute.

        The turn is given one line asking for a short acknowledgement, and the
        cause waits under the turn's run id for that run's speaker report
        (`note_speaker_drained`), so the mute goes on when the acknowledgement
        has been heard and never before. "Be quiet" is not touched: the two
        lists are separate. Never raises: a request that cannot be read is a
        sentence answered as any other.
        """
        try:
            mod = _addressing_mod()
            index = mod.mute_request_in(turn.text or "")
            if index is None or not turn.run_id:
                return
            line = mod.MUTE_REQUEST_ACK_LINE
            turn.system_context = (f"{turn.system_context}\n{line}"
                                   if turn.system_context else line)
            self._mute_pending[str(turn.run_id)] = {
                "event": "turn",
                #: BRIEF 882: which route asked -- this list, or the reply's
                #: `mute_microphone` tool (`note_mute_tool`).
                "route": MUTE_ROUTE_PHRASE,
                "run_id": str(turn.run_id),
                "who": (turn.speaker or "").strip() or None,
                "phrase_index": int(index),
                "chars": len(turn.text or ""),
                "at": _addressing_stamp(wall),
            }
            while len(self._mute_pending) > MUTE_PENDING_MAX:
                self._mute_pending.pop(next(iter(self._mute_pending)))
            log.info("mute: %s asked for the mute on run %s; set after its "
                     "acknowledgement plays", turn.speaker, turn.run_id)
        except Exception as exc:  # noqa: BLE001 - a request never costs a turn
            log.warning("mute: the request was not read", exc_info=True)
            if self._swallowed is not None:
                self._swallowed(SWALLOWED_SITE_GATE_MUTE, exc)

    def note_mute_tool(self, run_id: str | None, *, who: str | None = None,
                       his_words: str = "", chars: int = 0) -> str:
        """BRIEF 882: the reply's `mute_microphone` tool asked for the mute.

        The SAME path as 501's phrase: the cause waits under the run's id for
        that run's speaker report (`note_speaker_drained`), so the mute goes on
        when the acknowledgement this reply speaks has drained, and every end
        511 and 502/503 handle (a barge cut and his words over it, an unspoken
        run, a fold) handles it unchanged. No timer is added.

        Returns `MUTE_TOOL_OWED` (held, or already held by the tool on this
        run), `MUTE_TOOL_PHRASE` (501's phrase path already fired on this
        run, so the tool is not offered and adds nothing) or
        `MUTE_TOOL_NO_RUN`. Never raises."""
        try:
            key = str(run_id or "")
            if not key:
                return MUTE_TOOL_NO_RUN
            held = self._mute_pending.get(key)
            if held is None and key in self._mute_cut:
                held = self._mute_cut[key].get("cause")
            if held is not None:
                return (MUTE_TOOL_OWED if held.get("route") == MUTE_ROUTE_TOOL
                        else MUTE_TOOL_PHRASE)
            self._mute_pending[key] = {
                "event": "tool",
                "route": MUTE_ROUTE_TOOL,
                "run_id": key,
                "who": (who or "").strip() or None,
                "his_words": str(his_words or "")[:MUTE_TOOL_WORDS_MAX],
                "chars": int(chars),
                "at": _addressing_stamp(self.wall_clock()),
            }
            while len(self._mute_pending) > MUTE_PENDING_MAX:
                self._mute_pending.pop(next(iter(self._mute_pending)))
            log.info("mute: %s asked for the mute on run %s (the tool); set after "
                     "its acknowledgement plays", who, key)
            return MUTE_TOOL_OWED
        except Exception as exc:  # noqa: BLE001 - a request never costs a turn
            log.warning("mute: the tool's request was not held", exc_info=True)
            if self._swallowed is not None:
                self._swallowed(SWALLOWED_SITE_GATE_MUTE, exc)
            return MUTE_TOOL_NO_RUN

    def _mute_after_speech(self, run_id: str | None, *, ack: str = "heard",
                           ack_end: str = "drained") -> Any:
        """BRIEF 501: the acknowledgement's audio ended; set the mute. Once.

        BRIEF 511: `ack` and `ack_end` ride the row's cause -- `heard` and
        `drained` on the ordinary path, `unspoken` on a refused or dropped
        run -- so the row says how the acknowledgement ended."""
        if not run_id:
            return None
        cause = self._mute_pending.pop(str(run_id), None)
        if cause is None:
            return None
        return self._mute_set(cause, ack=ack, ack_end=ack_end)

    def _mute_set(self, cause: Mapping[str, Any], *, ack: str, ack_end: str | None,
                  **extra: Any) -> Any:
        """Set the mute for one request, its cause carrying how the
        acknowledgement ended. Never raises."""
        if self.mute_by_voice is None:
            return None
        try:
            return self.mute_by_voice({**cause, "ack": ack, "ack_end": ack_end, **extra})
        except Exception as exc:  # noqa: BLE001 - a telemetry frame is never lost
            log.warning("mute: the voice mute for run %s was not set",
                        cause.get("run_id"), exc_info=True)
            if self._swallowed is not None:
                self._swallowed(SWALLOWED_SITE_GATE_MUTE, exc)
            return None

    def _mute_hold_cut(self, run_id: str | None, end: str) -> bool:
        """BRIEF 511: his barge cut this run's acknowledgement. The request is
        held for his barging words (`_note_mute_words`) instead of being set
        over them. A run already held keeps its first end. Never raises."""
        try:
            if not run_id:
                return False
            key = str(run_id)
            cause = self._mute_pending.pop(key, None)
            if cause is None:
                return False
            self._mute_cut.setdefault(key, {"cause": cause, "end": str(end)})
            while len(self._mute_cut) > MUTE_PENDING_MAX:
                self._mute_cut.pop(next(iter(self._mute_cut)))
            log.info("mute: the acknowledgement on run %s was cut (%s); his "
                     "barging words decide", run_id, end)
            return True
        except Exception as exc:  # noqa: BLE001 - a cut never costs a frame
            log.warning("mute: the cut request was not held", exc_info=True)
            if self._swallowed is not None:
                self._swallowed(SWALLOWED_SITE_GATE_MUTE, exc)
            return False

    def _mute_now(self, run_id: str | None, *, ack: str, ack_end: str) -> Any:
        """BRIEF 511: the acknowledgement ended unheard and no barge cut it --
        set the mute now, whether the request was still owed or held."""
        if not run_id:
            return None
        key = str(run_id)
        cause = self._mute_pending.pop(key, None)
        if cause is None:
            held = self._mute_cut.pop(key, None)
            cause = None if held is None else held["cause"]
        if cause is None:
            return None
        return self._mute_set(cause, ack=ack, ack_end=ack_end)

    def _note_mute_words(self, turn: Turn, wall: float) -> None:
        """BRIEF 511: his admitted voice turn while a request of his is owed
        (its acknowledgement not yet ended) or held (cut by his barge).

        * words that are themselves a mute request: that turn's request
          stands for the earlier one, which is dropped with no row;
        * words that take it back (`addressing.mute_take_back_in`): nothing
          mutes, and one `body.mute_taken_back` row names both turns;
        * anything else: a held request mutes now (`ack: cut`, `barged_by`
          this turn); an owed one keeps waiting for its acknowledgement.

        Never raises."""
        try:
            if not self._mute_pending and not self._mute_cut:
                return
            mine = str(turn.run_id or "")
            held = [k for k in self._mute_cut if k != mine]
            owed = [k for k in self._mute_pending if k != mine]
            if not held and not owed:
                return
            mod = _addressing_mod()
            text = turn.text or ""
            if mod.mute_request_in(text) is not None:
                for k in held:
                    self._mute_cut.pop(k, None)
                for k in owed:
                    self._mute_pending.pop(k, None)
                return
            index = mod.mute_take_back_in(text)
            if index is None:
                for k in held:
                    entry = self._mute_cut.pop(k)
                    self._mute_set(entry["cause"], ack="cut", ack_end=entry["end"],
                                   barged_by=mine or None)
                return
            by = {"run_id": mine or None, "phrase_index": int(index),
                  "chars": len(text), "at": _addressing_stamp(wall)}
            taken: list[dict[str, Any]] = []
            for k in held:
                entry = self._mute_cut.pop(k)
                taken.append({**entry["cause"], "ack": "cut", "ack_end": entry["end"],
                              "barged_by": mine or None, "taken_back_by": by})
            for k in owed:
                taken.append({**self._mute_pending.pop(k), "ack": "owed",
                              "ack_end": None, "barged_by": mine or None,
                              "taken_back_by": by})
            for cause in taken:
                log.info("mute: %s took back the mute asked on run %s", turn.speaker,
                         cause.get("run_id"))
                if self.mute_taken_back is not None:
                    self.mute_taken_back(cause)
        except Exception as exc:  # noqa: BLE001 - his words never cost a turn
            log.warning("mute: his words over the request were not read", exc_info=True)
            if self._swallowed is not None:
                self._swallowed(SWALLOWED_SITE_GATE_MUTE, exc)

    def note_speaker_cut(self, run_id: str | None) -> bool:
        """BRIEF 511: the Pi's speaker report for this run says `cancelled`:
        the speaker was cleared mid-line, which a barge does
        (`body/shell/audio.py:_on_barge_in` -> `_cancel_run` reports BEFORE it
        sends `chat.abort barge_in`, and his words follow as `chat.send`). The
        request is held for those words. Wired from
        `BodyTelemetry.speaker_report` (`set_speech_cut`, bound in
        `Brain._bind_speaker_base`) and called BEFORE the window-base hook, so
        `note_speaker_drained` no longer sets the mute over him."""
        return self._mute_hold_cut(run_id, "cancelled")

    def note_reply_unspoken(self, run_id: str | None, why: str | None = None) -> Any:
        """BRIEF 511: the gateway could not speak this run's reply at all (the
        TTS engine unreachable, `VoiceSession._open_tts` -> the speaking
        writer's `note_unspoken`, bound in `Brain._bind_speech_edges`). The
        mute is set now, `ack: failed`. Never raises."""
        try:
            return self._mute_now(run_id, ack="failed", ack_end=str(why or "unspoken"))
        except Exception as exc:  # noqa: BLE001
            log.warning("mute: the unspoken reply was not noted", exc_info=True)
            if self._swallowed is not None:
                self._swallowed(SWALLOWED_SITE_GATE_MUTE, exc)
            return None

    def _mute_on_terminal(self, run: Run, state: RunState) -> None:
        """BRIEF 511: the acknowledgement's RUN ended. FINAL leaves the request
        for the speaker report (501). A barge abort (`why.is_body_barge`)
        holds it for his words; any other end that will not be heard -- an
        abort for another cause, an error, a silent run -- sets it now. A
        merge abort has already moved it (`note_run_folded`)."""
        if state is RunState.FINAL:
            return
        key = str(run.run_id or "")
        if key not in self._mute_pending and key not in self._mute_cut:
            return
        reason = str(run.reason or state.wire)
        if state is RunState.ABORTED:
            from .why import is_body_barge

            if is_body_barge(run.reason or None):
                self._mute_hold_cut(key, reason)
                return
            if reason == "superseded-merge":
                return
            self._mute_now(key, ack="cut", ack_end=reason)
            return
        ack = "failed" if state is RunState.ERROR else "unspoken"
        self._mute_now(key, ack=ack, ack_end=reason)

    def note_run_folded(self, from_run_id: str | None,
                        into_run_id: str | None) -> bool:
        """BRIEF 502 (4): a turn was folded into another run; its mute follows.

        501's gap: the request waits under its turn's run id, and a turn the
        engine COALESCED into the one already queued (the queued run id
        survives, the incoming one never runs) or MERGED into a new run (the
        in-flight one is aborted) never gets a speaker report under that id,
        so nothing muted. The engine calls this at the fold
        (`RunEngine._gate_fold`); the cause moves to the run that will speak
        the joined turn -- whose text and directives now carry the
        acknowledgement line -- and is set when THAT run's report lands. A run
        already waiting on its own request keeps it. Never raises.
        """
        try:
            if not from_run_id or not into_run_id or str(from_run_id) == str(into_run_id):
                return False
            cause = self._mute_pending.pop(str(from_run_id), None)
            if cause is None:
                return False
            self._mute_pending.setdefault(
                str(into_run_id), {**cause, "folded_into": str(into_run_id)})
            log.info("mute: the request on run %s was folded into run %s; set "
                     "when that run's report lands", from_run_id, into_run_id)
            return True
        except Exception as exc:  # noqa: BLE001 - a fold never costs a turn
            log.warning("mute: the folded request was not carried", exc_info=True)
            if self._swallowed is not None:
                self._swallowed(SWALLOWED_SITE_GATE_MUTE, exc)
            return False

    def note_speaker_refused(self, run_id: str | None) -> Any:
        """BRIEF 502 (4): the Pi refused this run's audio (`end_reason:
        refused`, a reply held and never spoken). No reply window moves --
        nothing was heard (388) -- but a "mute yourself" his turn asked for
        on this run is still set, with no acknowledgement, since none could be
        spoken. Wired from `BodyTelemetry.speaker_report` through
        `app._bind_speaker_base`. Never raises."""
        return self._mute_after_speech(run_id, ack="unspoken", ack_end="refused")

    def note_run_dropped(self, run_id: str | None, *, barged: bool = False) -> Any:
        """BRIEF 503 (5): 502's gap. A turn that waited in the queue slot past
        the 30 s age cap is dropped (`RunEngine._drop_queued`, `queue-age-cap`)
        and never has a run, so no speaker report ever lands under its id and
        a "mute yourself" it carried was lost. The mute is set at the drop,
        with no acknowledgement: none was spoken. Never raises.

        BRIEF 511: `barged` is the barge's own drop (`barge-drop-queued`,
        the case 503 left open): held for his barging words instead."""
        if barged:
            return self._mute_hold_cut(run_id, "barge-drop-queued")
        return self._mute_after_speech(run_id, ack="unspoken", ack_end="queue-age-cap")

    def note_speaker_drained(self, run_id: str | None) -> str | None:
        """260 AMENDMENT: the Pi's speaker report landed. Re-stamp the base.

        The producer for `step_speaker_drained`, wired to
        `brain/body/telemetry.py:speaker_report` through the callback
        `app._bind_speaker_base` installs, and called BEFORE that row is
        written so its answer can ride it.

        **IT RETURNS THE BASE AND NOT THE `why`**, which every other producer
        here returns, because the caller writes the answer onto a ledger row
        rather than logging it: `gateway` or `speaker`, the one word that
        says whether the re-stamp took. A `None` return means the gate is OFF
        or the step raised -- the two cases where the brain has no opinion --
        and the row then carries no base at all rather than a guess.

        **IT CROSSES NO IMPORT.** `brain/body/` must not import `social/`
        (personality.md 3.2), which is why this is a callback bound in
        `app.py` and not a call: the body's telemetry names the KEY, which
        lives in `row_keys`, and never a value.

        Never raises, for the reason every gate here does not: a window base
        is not worth a dropped telemetry frame.

        BRIEF 501: this is also the instant a "mute yourself" his turn asked
        for is set -- the room's end of the acknowledgement, keyed by run.
        """
        self._mute_after_speech(run_id)
        if self.config.addressing_mode == MODE_OFF:
            return None
        try:
            step = _addressing_mod().step_speaker_drained(
                self.addressing, now=self.clock.now(), run_id=run_id)
            self._addressing_apply(step)
            return None if step.base is None else str(step.base)
        except Exception as exc:  # noqa: BLE001
            log.debug("addressing: the speaker report for %s was not noted",
                      run_id, exc_info=True)
            if self._swallowed is not None:
                self._swallowed(SWALLOWED_SITE_GATE_ADDRESSING, exc)
            return None

    def note_tick(self, *, present: bool = True, muted: bool = False,
                  best_f: float | None = None,
                  follow_f: float | None = None) -> str | None:
        """THE CLOSES NOTHING SAYS OUT LOUD: mute, departure, silence, decay.

        228 step 1b, and this is the one whose absence was MEASURED rather
        than inferred: gx10-1 held an OPEN state through a 2 h 45 m 48 s hard
        mute, and 89 `person.leave` rows in the same window closed nothing,
        because `step_tick` had no caller. Once OPEN the state returned to
        CLOSED on a dismissal phrase or a restart and on nothing else.

        The caller is the social moment's tick, which is where `present`,
        `muted` and the gaze figure already are. `best_f` and `follow_f` are
        PASSED IN and not imported, so this module holds no second spelling
        of rules 5's ladder -- `step_tick`'s own docstring sets that rule and
        this honours it rather than re-deriving them here.

        A tick on a CLOSED state is a no-op with no row, which is what makes
        it safe at the tick rate.
        """
        if self.config.addressing_mode == MODE_OFF:
            return None
        try:
            now = self.clock.now()
            step = _addressing_mod().step_tick(
                self.addressing, now=now, best_f=best_f,
                follow_f=follow_f, present=present, muted=muted)
            self._addressing_apply(step)
            self._note_room_left(present=present, now=now, step=step)
            return str(step.why)
        except Exception as exc:  # noqa: BLE001
            log.debug("addressing: the tick did not close anything", exc_info=True)
            if self._swallowed is not None:
                self._swallowed(SWALLOWED_SITE_GATE_ADDRESSING, exc)
            return None

    def _note_room_left(self, *, present: bool, now: float, step: Any) -> None:
        """643 (3): THE ROOM HAS EMPTIED -- an event, not a timer.

        The addressing state's own absence clock (`absent_for`, kept in every
        state since 643) past `ABSENCE_HYSTERESIS_S`, or the departure close
        itself, with the room read fresh and empty (`_room_word`: a blind or
        held room is no departure). Once per absence: the robot's question
        still waiting for him stops holding the floor and goes back among the
        questions kept for him (`question_floor.left`), on a worker thread
        because `curiosity.add` reads every open row (618's loop hold).
        """
        if present:
            self._left_noted = False
            return
        if self._left_noted or self.store is None:
            return
        mod = _addressing_mod()
        departed = (step.transition is not None
                    and step.transition.reason == _social_rows().ADDRESSING_BY_DEPARTURE)
        absent = self.addressing.absent_for(now)
        if not departed and (absent is None or absent < mod.ABSENCE_HYSTERESIS_S):
            return
        wall = self.wall_clock()
        if self._room_word(read_room(self.store), wall) != ROOM_NOBODY:
            return
        self._left_noted = True
        session = self.session_id or self._session_seen
        if not session:
            return
        from ..social import question_floor

        def job() -> Any:
            return question_floor.left(self.store, session_id=session, wall=wall)

        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            job()
            return
        self._question_left_job = loop.run_in_executor(None, job)

    async def settle_question_left(self) -> Any:
        """643: await the room-emptied job, if one is running; its result."""
        job, self._question_left_job = self._question_left_job, None
        return None if job is None else await job

    def note_wake(self, who: str | None, *, speaks_first: bool = False) -> str | None:
        """OPENER 3: a console action. The touch half does not exist.

        228 step 1b asked whether `step_wake` has a producer outside the
        voice path. It has exactly ONE of its two, and the answer is written
        here rather than left as a wiring that looks complete:

        * **THE CONSOLE IS REACHABLE AND IS WIRED.** A console action arrives
          as the `web` trigger, which `states.WAKE_TRIGGERS` already declares
          to be "a person is reaching for the robot" alongside his voice and
          a person appearing in the room. It reaches `_decide`, which returns
          at the voice-only guard, so the addressing state never saw it: Ryan
          typing to the robot and then speaking was two strangers.

        * **THE TOUCH IS UNREACHABLE AND NOT BY OVERSIGHT.** A `touch` frame
          is telemetry (`body/telemetry.py`, contract 3.6): it becomes a row
          and never a `Turn`, so there is no trigger, no gate call and no
          occasion on which this could fire. It is recorded here instead of
          wired because an empty branch written for it would be a producer
          that reads as present and fires zero times -- which is the exact
          shape of the four this step is repairing.

        `speaks_first` is the brief's fork and stays a parameter: a console
        action that makes the robot talk is the robot going first, which is a
        reply window rather than an open. Nothing passes True today; the
        console's own acts are not yet distinguished, and that is the touch
        finding's smaller sibling rather than a second hole.
        """
        if self.config.addressing_mode == MODE_OFF:
            return None
        try:
            step = _addressing_mod().step_wake(
                self.addressing, who=who, now=self.clock.now(),
                speaks_first=speaks_first)
            self._addressing_apply(step)
            return str(step.why)
        except Exception as exc:  # noqa: BLE001
            log.debug("addressing: the wake was not noted", exc_info=True)
            if self._swallowed is not None:
                self._swallowed(SWALLOWED_SITE_GATE_ADDRESSING, exc)
            return None

    async def _addressed_shadow(self, turn: Turn) -> tuple[Any, int] | None:
        """TASK 255 step 1: put the turn to D1 (`addressed`). CONSUMES NOTHING.

        Returns `(answer, elapsed_ms)` where `answer` is a `Decision`, the
        STRING naming why there is none, or None for "the client was there and
        gave no answer" -- the three states `_dismissal_confirmed` already
        separates, kept apart here for the same reason. Returns None (the
        bare one, not a tuple) when the question was NOT PUT at all, which is
        the one case that must write no row: a question nobody asked is not a
        sample, and a row for it would make the distribution step 3 reads off
        these rows unreadable (158's rule, `decide.py`'s own words).

        **NOTHING HERE CAN CHANGE A TURN.** There is no `consume`, no floor
        test and no return value the caller branches on; the row is the whole
        output. That is what RYAN-DECISIONS 61 gated the question on -- "we
        can start without 'is he talking to me' until we do some baseline
        measurements" -- and this step is the measurement, not the arming.

        **NEVER RAISES AND NEVER BLOCKS THE LOOP**, like its sibling: an
        exception, a timeout or an unreachable service all become a row and
        the turn goes on exactly as it would have.
        """
        if not self.config.addressed_shadow:
            return None
        if self.ask_addressed is None:
            #: ASKED AND UNANSWERABLE IS STILL A READING, so unlike the knob
            #: being off this one writes its row. gx10-2 has no decision
            #: service at all, and a reader must be able to tell "this box
            #: could not answer" from "this box was never asked".
            return (_decision_client().REASON_NOT_CONFIGURED, 0)
        started = self.wall_clock()
        try:
            answer = await asyncio.to_thread(self.ask_addressed, turn.text or "")
        except Exception as exc:  # noqa: BLE001 - an opinion is never an outage
            log.debug("addressed question raised (nothing consumed)", exc_info=True)
            if self._swallowed is not None:
                self._swallowed(SWALLOWED_SITE_GATE_ADDRESSED, exc)
            answer = type(exc).__name__
        return (answer, int(round((self.wall_clock() - started) * 1000.0)))

    def _start_addressed_shadow(self, turn: Turn, *, wall: float,
                                ruling: Ruling) -> asyncio.Task[None] | None:
        """TASK 335: put the shadow ask on the loop and get out of the way.

        ONE TASK PER TURN BY CONSTRUCTION: this has exactly one call site and
        that site runs once per voice turn below the three gates' returns, so
        the per-turn bound is structural rather than a check. It returns the
        task for the one caller that needs it -- a test proving the
        cancellation -- and None when the knob is off, which is also when it
        counts nothing: a question nobody asked is not a sample (158's rule).

        **NOTHING HERE AWAITS.** `create_task` schedules; the coroutine's
        first line does not run until the caller next yields, which is after
        `decide` has returned. That is the whole of the fix.

        **THERE IS NO OFF-LOOP GUARD, AND THAT IS ON PURPOSE.** The first
        version wrapped `create_task` in `except RuntimeError` for "called
        off the loop" -- which cannot happen: the one call site is inside the
        `_decide` COROUTINE, so a running loop is a precondition of reaching
        this line at all. An unreachable handler is redundant code with a
        plausible docstring, which is worse than none; 335's mutation sweep
        found it by having no arm that could red it.
        """
        if not self.config.addressed_shadow:
            return None
        task = asyncio.get_running_loop().create_task(
            self._addressed_late(turn, wall=wall, ruling=ruling),
            name=ADDRESSED_SHADOW_TASK,
        )
        #: THE REFERENCE FIRST, THE CALLBACK SECOND, and both before any
        #: await: `add_done_callback` on an already-finished task fires
        #: through `call_soon`, so the discard cannot race the add.
        self.addressed_asks.add(task)
        task.add_done_callback(self.addressed_asks.discard)
        self._addressed_counts["asked"] += 1
        return task

    async def _addressed_late(self, turn: Turn, *, wall: float,
                              ruling: Ruling) -> None:
        """TASK 335: ask, then write the same row with the handed ruling.

        **`live_answer` COMES FROM THE RULING THIS WAS HANDED AT CREATION**
        and never from a fresh read: by the time the ask returns the state
        machine may have taken another turn, and a row pairing this turn's
        engine answer with a later turn's live answer would be a labelled
        population whose labels are off by one turn -- worse than no label,
        because it reads as a sound join.

        **EXACTLY ONE OF `written` OR `failed` PER TASK, AND THAT IS THE
        INSTRUMENT.** A background task nobody awaits is the classic place
        for a swallowed exception, so the counter is the surface rather than
        the log line: `asked - written - failed` is what is still in flight,
        and it should equal `len(self.addressed_asks)`. A cancellation counts
        as NEITHER -- it is re-raised here, and a task cancelled before its
        first step never reaches this handler at all -- so only a torn-down
        process can leave `asked` above the other three, and a live one that
        does has leaked.

        A turn whose ask fails WRITES NOTHING AND COUNTS ONCE. An ask that
        RAISES is not that case: `_addressed_shadow` turns the exception into
        the row's `fallback_reason` and that row is a reading 255 wants kept,
        so it counts `written` -- the two are told apart on the row, which is
        the only place that can tell them apart.
        """
        wrote = False
        try:
            asked = await self._addressed_shadow(turn)
            if asked is not None:
                wrote = self._addressed_row(asked, turn=turn, wall=wall,
                                            ruling=ruling)
        except asyncio.CancelledError:
            #: RE-RAISED AND NOT COUNTED: the task was cancelled by `aclose`,
            #: which is not a failure of the question. Swallowing it here
            #: would leave `aclose` awaiting a task that reports success.
            raise
        except Exception:  # noqa: BLE001 - an opinion is never an outage
            log.debug("the late addressed shadow row raised", exc_info=True)
            wrote = False
        self._addressed_counts["written" if wrote else "failed"] += 1

    async def aclose(self) -> None:
        """TASK 335: cancel every shadow ask in flight. Idempotent.

        Called from the brain's teardown ABOVE the store's close, because the
        task's last act is a `store.append` and a write into a closed store is
        the one way this background task could cost something at exit.

        A cancel lands in one of THREE places, and the third was found by
        335's mutation sweep rather than reasoned: `asyncio.to_thread`'s
        await, the row write, or -- for a task created in the turn that is
        being torn down and never given a step -- before the coroutine's
        first line, in which case its `try` is never entered at all. All
        three write no row, which is what this method is for.

        **The THREAD is not cancelled** -- nothing can cancel a thread -- so
        a decision call in flight runs to its own end and its answer is
        dropped, which is the same bargain `camera_heal.stop()` takes and the
        reason a teardown must not wait on it.

        It always returns, like every other step in that teardown.
        """
        #: A SNAPSHOT, AND NOTHING IS CLEARED AFTERWARDS. Each task's done
        #: callback discards it, and those callbacks have run by the time the
        #: `await` below returns (they are `call_soon`ed before our
        #: resumption), so the set empties itself. A `clear()` here would also
        #: drop the reference of a task some concurrent turn started during
        #: these awaits, which is the leak this set exists to prevent.
        #: `cancel()` on a task that has already finished is a no-op, so it
        #: needs no `done()` guard either.
        for task in tuple(self.addressed_asks):
            task.cancel()
        for task in tuple(self.addressed_asks):
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task

    def addressed_shadow_health(self) -> dict[str, Any]:
        """TASK 335: `/health.social.addressed_shadow`'s four counters.

        `enabled` is the knob, and it is here because four zeros mean two
        different things without it: the ask switched off, or switched on and
        no voice turn yet. `inflight` is `len` of the live set and not a flag,
        so `asked - written - failed - inflight` is an identity a reader can
        check and a leaked task is a number that does not come back down.

        Process-local, like every other `/health` counter; a restart zeroes
        all four and the durable count is the `social.decision` rows.
        """
        return {"enabled": bool(self.config.addressed_shadow),
                "asked": self._addressed_counts["asked"],
                "written": self._addressed_counts["written"],
                "failed": self._addressed_counts["failed"],
                "inflight": len(self.addressed_asks)}

    def _addressed_row(self, asked: tuple[Any, int], *, turn: Turn,
                       wall: float, ruling: Ruling) -> bool:
        """One `social.decision` row per asked turn, `consumed` always false.

        **TASK 335: THE CALLER IS NOW A BACKGROUND TASK AND THE ROW IS LATE.**
        Nothing in here changed with the move: `ruling` is the one the gate
        computed for this turn, `wall` is the read from the top of `_decide`,
        and the row is therefore byte-identical to the one this wrote when the
        turn awaited the ask. Returns True iff a row reached the store, which
        is the `written` counter's one source.

        **158's ROW AND NOT A FOURTH ONE.** `kind` is `addressed`, which
        `row_keys.DECISION_KINDS` has carried since 158, and the builder
        refuses every text-bearing key by name -- so the probability map step
        3 needs travels with the option vocabulary it was computed over, and
        Ryan's sentence travels only as `state_chars`.

        **THE LIVE ANSWER IS TWO-VALUED AND THE ENGINE'S IS FOUR-VALUED.**
        `ADDRESSED_LIVE_NOT_ROBOT` is the live path's own word, deliberately
        outside `ADDRESSED.options`; the comment at its declaration says why.
        It is None whenever the gate did not JUDGE, and there are THREE such
        cases, not the two that are obvious: mode off, the gate's own
        fail-open, and -- the one found by writing the test -- the state
        machine's `cannot_tell`, which admits because the roster row is
        stale, missing or undated. All three admit the turn, so all three
        would write `robot` if the field were read off `ruling.drop` alone,
        and a reader could not tell them from a gate that judged and agreed.
        That is a reading with no subject, results 253 section 7.6's shape
        (a), and the whole of 255 exists because one of those got written
        into a floor. Surfacing the absence is shape (b)'s cure and it is
        what this does.
        """
        if self.store is None:
            return False
        answer, ms = asked
        questions = _questions_mod()
        decision = answer if not isinstance(answer, str) else None
        #: The state machine ran iff it built a detail -- `off` and
        #: `fail-open` both return a bare `Ruling`. Then it must also have
        #: TOLD: `cannot_tell` is its own declared word for admitting because
        #: the roster was stale, missing or undated, and that admission is
        #: not the live path saying it was spoken to.
        #:
        #: Read off `why` and not off the ROSTER word, which was this field's
        #: first version and was wrong in the other direction: an OPEN
        #: conversation never consults the roster, so a continuation on a box
        #: with no camera carries `roster: no-row` while the live path has
        #: genuinely answered `robot`. The clause that matters is the one
        #: that ADMITTED, which is what `why` names.
        why = str(ruling.detail.get("why") or "")
        judged = bool(ruling.detail.get("to")) and (
            why.split(":", 1)[0] != _social_rows().ADDRESSING_WHY_CANNOT_TELL
        )
        live = None
        if judged:
            live = (questions.ADDRESSED_LIVE_NOT_ROBOT if ruling.drop
                    else questions.ADDRESSED_ROBOT)
        #: **255 STEP 4, THE SECOND SOURCE AND THE ONLY ONE FOR THIS
        #: QUESTION.** `addressed` never reaches `questions.consume` -- it has
        #: no consumer by ruling 61 -- so the watch would publish it as
        #: `never_asked` forever once the shadow knob goes on, which is the
        #: absent-versus-zero fault one level up. `cleared=False` is a literal
        #: and not `chosen is not None` for the same reason the row's
        #: `consumed` is: there is nothing to clear into.
        #:
        #: **BEFORE THE ROW, AND THAT IS THE SECOND VERSION.** The first put
        #: it after the append and returned early when the append raised,
        #: which tied a process-local counter to a store write. A store
        #: hiccup would then have UNDERCOUNTED asks -- and an undercount of
        #: asks is precisely what keeps a floor looking un-judged, the fault
        #: this whole module exists to surface. The fact being counted is that
        #: the question was asked and answered, which is true here whatever
        #: the ledger then does.
        if decision is not None:
            _inert_mod().WATCH.observe(
                questions.ADDRESSED.kind,
                top_p=decision.top_p, cleared=False,
                floor=self.config.addressed_min_p)
        try:
            row = _decision_rows().decision_row(
                kind=questions.ADDRESSED.kind,
                options=questions.ADDRESSED.options,
                probs=None if decision is None else decision.probs,
                chosen=None if decision is None else decision.chosen,
                live_answer=live,
                #: ALWAYS FALSE AND NOT A VARIABLE. Step 1 has no consumer;
                #: the day one lands this line is what has to change, which
                #: is the point of writing it as a literal.
                consumed=False,
                min_p=self.config.addressed_min_p,
                ts=float(wall),
                fallback=decision is None,
                fallback_reason=(
                    None if decision is not None
                    else (answer if isinstance(answer, str) else "no_answer")
                ),
                latency_ms=(None if decision is None else ms),
                state_chars=len(turn.text or ""),
                #: **336: THE KEY THE BUILDER HAS TAKEN SINCE 158 AND NOBODY
                #: PASSED.** `run_id` was json-null on 1,276 of 1,276 of
                #: these rows (results 334 finding 3, 5d), so the shadow
                #: verdict for a turn could not be joined to that turn at
                #: all -- not to its timing, not to the addressing
                #: transition it caused, not to its `turn_dropped` row.
                #:
                #: `turn_id` STAYS UNPASSED AND IT IS NOT THE SAME ABSENCE:
                #: this gate runs BEFORE admission, so the `turns` row does
                #: not exist yet, and a dropped turn never gets one. That
                #: null is a fact about when the row is written; the one
                #: above was a field nobody filled.
                run_id=turn.run_id,
            )
        except Exception:  # noqa: BLE001 - a row never costs the turn
            log.debug("the addressed shadow row could not be built", exc_info=True)
            return False
        try:
            self.store.append(
                "ledger",
                {"source": DECISION_SOURCE, "json": row},
                writer=self.writer,
            )
        except Exception:
            log.debug("the addressed shadow row failed", exc_info=True)
            return False
        #: TASK 335: THE RETURN IS THE `written` COUNTER'S ONLY SOURCE, and it
        #: is True here and nowhere else -- a build failure and an append
        #: failure both return False above, so `written` counts rows that are
        #: IN the store rather than attempts at one. The inert watch's
        #: `observe` above is deliberately NOT conditional on it (255 step 4:
        #: the fact being counted there is that the question was asked and
        #: answered, which a ledger hiccup does not undo).
        return True

    def _addressing_withdraw(self, who: str | None) -> None:
        """RYAN-DECISIONS 94, amended under 98: a CONFIRMED hard dismissal
        withdraws its bids for THIRTY minutes.

        **THE FIRST PRODUCTION CALLER OF `Moment.withdraw`.** It is per person
        and takes an explicit window, which is why the told-silent damper
        cannot be the owner: that one is a GLOBAL scalar with a half-life and
        "no person and no act in it" in its own words (`decide.py:622`), so it
        can dim the robot everywhere and cannot withdraw it from one person.

        Swallowed and never raised: a dismissal must close the conversation
        whether or not the social layer is up, and on a box with
        `BRAIN_SOCIAL_MOMENT=0` there is no moment to withdraw from.
        """
        if self.withdraw is None or not who:
            return
        try:
            self.withdraw(who, _addressing_mod().WITHDRAW_S)
        except Exception:
            log.debug("the dismissal's withdrawal did not take", exc_info=True)

    def _addressing_row(self, transition: Any) -> None:
        """One `ledger` row per TRANSITION, and none per turn.

        `source='social'` with an `event`, like every other row this layer
        writes (`rows.SOURCE`, `OPENNESS_ROW`). The row carries the utterance's
        LENGTH and never its text (CLAUDE.md's privacy rule), which is why
        `Transition.chars` is an int and there is no text field to forget.
        """
        if self.store is None:
            return
        rows_mod = _social_rows()
        try:
            self.store.append(
                "ledger",
                {
                    "source": rows_mod.SOURCE,
                    "json": {
                        "event": rows_mod.ADDRESSING_EVENT,
                        "ts": _addressing_stamp(self.wall_clock()),
                        **transition.as_row(),
                    },
                },
                writer=self.writer,
            )
        except Exception:
            log.debug("social.addressing transition row failed", exc_info=True)

    def _addressing_save(self) -> None:
        """Sole writer of `state.social.addressing`. Never raises.

        Written on every gated voice turn rather than only on a transition,
        because the overheard COUNT moves without a transition and the console
        badge reads it from here.
        """
        if self.store is None:
            return
        rows_mod = _social_rows()
        try:
            self.store.set(
                "state",
                rows_mod.ADDRESSING_KEY,
                {"json": self.addressing.as_row()},
                writer=self.writer,
            )
        except Exception:
            log.debug("state.social.addressing write failed", exc_info=True)

    def _record(
        self,
        turn: Turn,
        decision: GateDecision,
        trace: list[str],
        ms: float,
        details: Mapping[str, Any] | None = None,
    ) -> None:
        """One `ledger` row per gated turn (`source='gateway'`).

        A dropped turn has no `runs` row to carry `gate` -- "no run, nothing
        persisted" (`engine.py:239`) -- so this is where a drop is recorded.
        An admitted turn is recorded here too, so one query answers "what did
        the gates see" without joining `runs`.
        """
        if self.store is None or turn.trigger != "voice":
            return
        try:
            self.store.append(
                "ledger",
                {
                    "source": LEDGER_SOURCE,
                    "json": {
                        "kind": "gate",
                        "session_id": turn.session_id,
                        "speaker": turn.speaker,
                        "trigger": turn.trigger,
                        "admit": decision.admit,
                        "gate": decision.which,
                        "reason": decision.reason,
                        "trace": trace,
                        "modes": {
                            "rest": self.config.rest_mode,
                            "floor": self.config.floor_mode,
                            "addressing": self.config.addressing_mode,
                        },
                        #: Always present, `{}` when no gate computed one, so
                        #: a reader can tell "this gate did not run" from "the
                        #: key was never written" (the conditional-key fault:
                        #: `gaze_policy.py:307-322` dropped `who` when it was
                        #: None and two causes read as one blank).
                        "detail": dict(details or {}),
                        "rest": {"w": round(self.rest.w, 3), "resting": self.rest.resting},
                        "ms": round(ms, 1),
                    },
                },
                writer=self.writer,
            )
        except Exception:
            log.debug("gate ledger write failed", exc_info=True)

    def _room_seen(self, room: Mapping[str, Any] | None, wall: float) -> RoomSeen:
        """`n_present` and how fresh the snapshot behind it was. Never raises."""
        fresh_s = self.config.floor_n_present_fresh_s
        try:
            n_present = n_present_from(room, wall, fresh_s=fresh_s)
            ts = _epoch(room.get("ts")) if isinstance(room, Mapping) else None
            age = None if ts is None else wall - ts
            # The same comparison `n_present_from` makes: past the window and
            # the count is the blind fallback of 1, not a reading of the room.
            fresh = age is not None and age <= fresh_s
            return RoomSeen(n_present=n_present, fresh_s=fresh_s, fresh=fresh, age_s=age)
        except Exception:  # noqa: BLE001 - the record never costs a turn
            log.debug("room snapshot could not be summarised for the record", exc_info=True)
            return RoomSeen(fresh_s=fresh_s)

    async def _record_null_run(
        self,
        turn: Turn,
        decision: GateDecision,
        trace: list[str],
        seen: list[RoomSeen],
        ms: float,
    ) -> None:
        """Task 30 Part B.1: one `turn_null_run` row per turn that got no run.

        The gate's own name and the gate's own reason string, `n_present` with
        the freshness the gate read it at, the transcript's characters and
        words, and the `turn_marks` row this turn belongs to. A drop is "no
        run, nothing persisted" (`engine.py:239`), so this row and the
        `turn_marks` row are the whole of what is ever known about the
        utterance -- which is why they have to join.

        `turn.records_null_run` hands the write to the submitter instead, for
        the one submitter that already owns the turn's end (`why.py`, "THE
        JOIN"). The turn is stamped either way, so that submitter has the
        gate's decision without asking the store for it.

        BRIEF 494: the stamp is on the loop (it is the turn's own field); the
        lookup and the write are one `asyncio.to_thread` (`_write_null_run`),
        the lookup first, as before.
        """
        outcome = GateOutcome(
            gate=decision.which,
            reason=decision.reason,
            room=seen[0] if seen else RoomSeen(fresh_s=self.config.floor_n_present_fresh_s),
            trace=tuple(trace),
            ms=ms,
        )
        with contextlib.suppress(Exception):
            turn.gate_outcome = outcome
        if self.store is None or getattr(turn, "records_null_run", False):
            return
        await asyncio.to_thread(self._write_null_run, self.store, turn, outcome)

    def _write_null_run(self, store: Any, turn: Turn, outcome: GateOutcome) -> None:
        """BRIEF 494: the `turn_marks` lookup, then the row. On a worker thread."""
        row = build_null_run_row(
            outcome,
            session_id=turn.session_id,
            speaker=turn.speaker,
            trigger=turn.trigger,
            via=turn.via,
            client_msg_id=turn.client_msg_id,
            transcript=turn.text,
            turn_marks_id=find_turn_marks_id(
                store, session_id=turn.session_id, transcript=turn.text
            ),
        )
        write_row(store, row, writer=self.writer)



async def precheck_hold(hold: Any) -> str:
    """**BRIEF 715 (i): A HOLD'S BLOCKING CHECK RUNS OFF THE LOOP.** At a
    remark's terminal, before the hold's (synchronous) flush: its `precheck`
    on the held text, on a worker thread (`asyncio.to_thread`), so a search
    of the store never holds the loop (decision 216; the loop watch's 200 ms).
    Returns the verdict ("" for none). Never raises."""
    import asyncio

    pre = getattr(hold, "precheck", None)
    held = str(getattr(hold, "held", "") or "")
    if pre is None or not held.strip() or getattr(hold, "_flushed", False):
        return ""
    try:
        return str(await asyncio.to_thread(pre, getattr(hold, "run_id", ""), held) or "")
    except Exception:  # noqa: BLE001 - an unrun precheck withholds nothing
        log.warning("remark hold: the precheck failed", exc_info=True)
        return ""

__all__ = [
    "precheck_hold",
    "CONTAINS_SENTINEL_RE",
    "DOZE_INTENT_TTL_S",
    "FLOOR_CLASSIFY_DEADLINE_S",
    "FLOOR_CLASSIFY_SCHEMA",
    "FLOOR_CLASSIFY_SYS",
    "FLOOR_MARGIN_HI",
    "HEAD_HOLD_MAX_CHARS",
    "HYST_BAND",
    "MODES",
    "MODE_ENFORCE",
    "MODE_OFF",
    "MODE_SHADOW",
    "SILENT_SENTINEL",
    "FloorScore",
    "FloorTracker",
    "GateConfig",
    "GateStack",
    "RemarkHold",
    "RestScalar",
    "RoomAge",
    "Ruling",
    "SilenceHold",
    "classify_head",
    "contains_sentinel",
    "strip_say",
    "strip_first",
    "first_cued",
    "note_first",
    "chose_say",
    "choice_of",
    "note_choice",
    "floor_score",
    "gaze_on_robot",
    "is_quiet",
    "n_present_from",
    "name_in",
    "parse_verdict",
    "presence_decision",
    "read_room",
    "rest_gate_decision",
    "room_age",
    "strip_lead",
]
