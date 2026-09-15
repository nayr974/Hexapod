"""Every key a reader of perception's rows may name, declared once.

Task 36 Part J. CLAUDE.md: "a reader and a writer share the key as one
constant, never as two strings." Five times in one week a reader named a key
the writer does not write and passed silently for days, and nothing in the
tree enforced the rule. This module is the writer's half of the enforcement
for the rows **perception publishes**; `brain/src/brain/row_keys.py` is the
mirror the brain reads them through, and `tests/rules/test_row_keys.py` holds
the two equal.

WHY THERE ARE TWO MODULES AND NOT ONE. `brain` must not import `perception`
(`brain/console/api.py:247`, `brain/console/perception_views.py:1068`: "the
brain does not import `perception` anywhere"), and `perception` has no runtime
dependencies on purpose (`perception/pyproject.toml`: a dependency added there
is installed into the LIVE brain's venv at its next start). There is no
package both may import, so the declaration is **duplicated by contract** --
the same choice `perception_views.py` already made for `ROOM_STATE_KEY` and
`FAULT_STATES` -- and the duplication is pinned by a test that fails the
moment the two disagree. `mind` is a third reader of `state.room_now` and of
the speech-outcome columns and imports nothing at all by its own contract
(`mind/pyproject.toml`, `dependencies = []`); its keys are declared in the
`READS` sets below and in `brain.row_keys`, and its files are outside the
lint. That is the honest cost of the layering, written down rather than
worked around.

THE TWO HALVES OF EACH SURFACE, AND WHY BOTH EXIST.

  `*_WRITES`  every key the writer actually produces. `tests/rules/
              test_row_keys.py` builds a real row from the real writer and
              asserts **equality** with this set, so a key renamed, added or
              dropped in the writer fails on the next run, in both directions.

  `*_READS`   the subset some reader names. Asserted to be a subset of
              `*_WRITES`, which is the whole of task 34's `pcm_sec`, task 35
              B.4's `present_duration_s` and task 36 E.3's `HEALTH_KEYS`:
              each was a reader naming a key no writer ever wrote.

`LINTED` is the third set and it is smaller than either, deliberately. See
`tools/row_keys_lint.py` for where that line is drawn and what it costs.
"""

from __future__ import annotations

from typing import NamedTuple

__all__ = [
    "APP_RESTART_REQUESTED",
    "BODY_POSE_READS",
    "BODY_POSE_STATE_KEY",
    "BODY_POSE_WRITES",
    "POSE_MOVING",
    "POSE_PITCH_DEG",
    "POSE_RECEIVED_AT",
    "POSE_SEQ",
    "POSE_TS",
    "POSE_YAW_DEG",

    "APP_RESTART_SUPPRESSED",
    "CAMERA_FAULT",
    "CAMERA_RECOVERED",
    "EVENT",
    "GENERIC_KEYS",
    "LINTED",
    "LINTED_EVENTS",
    "OBJECTS_REHYDRATED",
    "OBJECT_BEARING_DEG",
    "OBJECT_BEARING_RAD",
    "OBJECT_CONFIDENCE",
    "OBJECT_KEY",
    "OBJECT_LABEL",
    "ROOM_OBJECTS_READS",
    "ROOM_OBJECTS_WRITES",
    "OBJECT_ENTER",
    "OBJECT_LEAVE",
    "PERCEPTION_EVENTS",
    "PERSON_ENTER",
    "PERSON_IDENTITY_RESOLVED",
    "PERSON_LEAVE",
    "PERSON_REAPPEAR",
    "RETIRED_WRITE_SUMMARY",
    "ROOM_CAMERA_DARK_S",
    "ROOM_CAMERA_FROZEN_S",
    "ROOM_CAMERA_OK",
    "ROOM_FRAME_AGE_S",
    "ROOM_IDENTITY_STATES",
    "ROOM_LAST_FRAME_TS",
    "ROOM_LAST_PRESENT_TS",
    "ROOM_NOW_READS",
    "ROOM_NOW_WRITES",
    "ROOM_N_PRESENT",
    "ROOM_ROSTER",
    "ROOM_ROSTER_FRAME",
    "ROOM_STATE_KEY",
    "ROOM_UNKNOWNS",
    "ROSTER_ATTENTIVE",
    "ROSTER_BEARING_DEG",
    "ROSTER_BEARING_RAD",
    "ROSTER_ENTERED",
    "ROSTER_IN_VIEW",
    "ROSTER_LAST_SEEN_AGE_S",
    "ROSTER_PERSISTENCE",
    "ROSTER_HEAD_YAW_DEG",
    "ROSTER_POSE_AGE_S",
    "ROSTER_PRESENT_S",
    "ROSTER_YAW_DEG",
    "ROSTER_YAW_FRAME",
    "ROSTER_READS",
    "ROSTER_WRITES",
    "SCENE_LIGHTING_CHANGE",
    "SNAPSHOT_PRESENT_DURATION_S",
    "SURFACES",
    "TICK_CONNECTION",
    "TICK_DECODER",
    "TICK_DECODER_DEVICE",
    "TICK_FAULTS",
    "TICK_FAULT_WRITES",
    "TICK_FRAMES_FRESH",
    "TICK_FRAMES_IN",
    "TICK_FRAMES_UNCHANGED",
    "TICK_FRESH_HZ",
    "TICK_IN_HZ",
    "TICK_LAST_ETAG",
    "TICK_LAST_FRESH_TS",
    "TICK_LAST_SEQ",
    "TICK_PULL_HZ",
    "TICK_STAGES",
    "TICK_STAGE_COUNTERS",
    "TICK_STARTED",
    "TICK_STOPPED",
    "TICK_SUMMARY",
    "TICK_SUMMARY_READS",
    "TICK_SUMMARY_WRITES",
    "TICK_TICKS",
    "TICK_WINDOW_S",
    "WAKE",
    "Surface",
]


class Surface(NamedTuple):
    """One row kind: what its writer produces and what its readers name."""

    name: str
    #: Where the row is produced, as `file:symbol`, for the failure message.
    writer: str
    writes: frozenset[str]
    reads: frozenset[str]


# =====================================================================
# the ledger's own discriminator, and perception's event names
# =====================================================================

#: Every ledger row is selected on this key -- `row.get("event")` in the brain
#: and `json_extract(json,'$.event')` in every query in `docs/results/`.
EVENT = "event"

#: `tick.py`. `tick_started` at unit start, `tick_summary` every 60 s and on
#: stop, `tick_stopped` last.
TICK_STARTED = "tick_started"
TICK_SUMMARY = "tick_summary"
TICK_STOPPED = "tick_stopped"

#: `tick.py:_publish`, the camera fault line. `perception_views.FAULT_STATES`
#: is the brain's reader and `RECOVERY_EVENT`/`SELF_HEAL_EVENTS` its mirror of
#: the three below.
CAMERA_FAULT = "camera_fault"
CAMERA_RECOVERED = "camera_recovered"
APP_RESTART_REQUESTED = "app_restart_requested"
APP_RESTART_SUPPRESSED = "app_restart_suppressed"

#: `room.py`. The wake row (delivered or withheld) and task 36 Part D's
#: redirected-write summary.
WAKE = "wake"
RETIRED_WRITE_SUMMARY = "retired_write_summary"

#: `room.py:_ledger_event` and `objects.py`. rules 7's names, verbatim; the
#: brain's copy is `perception_views.ROOM_EVENTS`.
PERSON_ENTER = "person.enter"
PERSON_LEAVE = "person.leave"
PERSON_REAPPEAR = "person.reappear"
PERSON_IDENTITY_RESOLVED = "person.identity_resolved"
OBJECT_ENTER = "object.enter"
OBJECT_LEAVE = "object.leave"
OBJECTS_REHYDRATED = "objects.rehydrated"
SCENE_LIGHTING_CHANGE = "scene.lighting_change"

#: Every event name above. The lint forbids any of these as a bare string in a
#: registered file: an event name is the one key both sides key on, it is
#: unique in the tree, and a typo in one is a query that returns nothing.
PERCEPTION_EVENTS: frozenset[str] = frozenset({
    TICK_STARTED, TICK_SUMMARY, TICK_STOPPED,
    CAMERA_FAULT, CAMERA_RECOVERED,
    APP_RESTART_REQUESTED, APP_RESTART_SUPPRESSED,
    WAKE, RETIRED_WRITE_SUMMARY,
    PERSON_ENTER, PERSON_LEAVE, PERSON_REAPPEAR, PERSON_IDENTITY_RESOLVED,
    OBJECT_ENTER, OBJECT_LEAVE, OBJECTS_REHYDRATED, SCENE_LIGHTING_CHANGE,
})


# =====================================================================
# `state.room_now` -- `room.RoomStage.payload`
# =====================================================================

#: The store key. `perception_views.ROOM_STATE_KEY` and `gates.ROOM_STATE_KEY`
#: are the two copies this replaces on the brain's side.
ROOM_STATE_KEY = "room_now"

ROOM_TS = "ts"
ROOM_CAMERA_OK = "camera_ok"
ROOM_PEOPLE = "people"
ROOM_UNKNOWNS = "unknowns"
ROOM_LAST_PRESENT_TS = "last_present_ts"
ROOM_GAZE = "gaze"
ROOM_NAMES = "names"
ROOM_CAMERA_DARK_S = "camera_dark_s"
ROOM_CAMERA = "camera"
ROOM_CAMERA_FROZEN_S = "camera_frozen_s"
ROOM_FRAME_AGE_S = "frame_age_s"
ROOM_LAST_FRAME_TS = "last_frame_ts"
ROOM_N_PRESENT = "n_present"
ROOM_IDENTITY_STATES = "identity_states"
ROOM_ROSTER = "roster"
ROOM_ROSTER_FRAME = "roster_frame"
ROOM_EVENTS = "events"
ROOM_LIGHTING = "lighting"
ROOM_GIST = "gist"
ROOM_OBJECTS = "objects"
ROOM_WRITER = "writer"

ROOM_NOW_WRITES: frozenset[str] = frozenset({
    ROOM_TS, ROOM_CAMERA_OK, ROOM_PEOPLE, ROOM_UNKNOWNS, ROOM_LAST_PRESENT_TS,
    ROOM_GAZE, ROOM_NAMES, ROOM_CAMERA_DARK_S, ROOM_CAMERA, ROOM_CAMERA_FROZEN_S,
    ROOM_FRAME_AGE_S, ROOM_LAST_FRAME_TS, ROOM_N_PRESENT, ROOM_IDENTITY_STATES,
    ROOM_ROSTER, ROOM_ROSTER_FRAME, ROOM_EVENTS, ROOM_LIGHTING, ROOM_GIST,
    ROOM_OBJECTS, ROOM_WRITER,
})

#: Who names what, so the list can be audited rather than trusted:
#:   `brain/turn/gates.py`            ts, camera_ok, people, unknowns, gaze
#:   `brain/context/blocks.py`        ts, camera_ok, people, unknowns, names
#:   `brain/context/views.py`         ts, camera_ok, people, unknowns
#:   `brain/console/perception_views.py`  all but `writer` and `gaze`
#:   `brain/mind_loop/brief.py`       ts, camera_ok, people, unknowns, names
#:   `brain/mind_loop/residents.py`   ts, camera_ok, people, unknowns
#:   `mind/vitals.py`                 ts, camera_ok, camera_dark_s
#:   `mind/mood.py`                   ts, camera_ok, names, unknowns, objects
#:   `mind/predict.py`                ts, camera_ok, people, names, events
#:   `mind/rhythm.py`                 ts, camera_ok
#:   `perception/replay.py`           ts, n_present, people, unknowns, names,
#:                                    roster, identity_states
ROOM_NOW_READS: frozenset[str] = frozenset({
    ROOM_TS, ROOM_CAMERA_OK, ROOM_PEOPLE, ROOM_UNKNOWNS, ROOM_NAMES, ROOM_GAZE,
    ROOM_CAMERA, ROOM_CAMERA_DARK_S, ROOM_CAMERA_FROZEN_S, ROOM_FRAME_AGE_S,
    ROOM_LAST_FRAME_TS, ROOM_LAST_PRESENT_TS, ROOM_N_PRESENT,
    ROOM_IDENTITY_STATES, ROOM_ROSTER, ROOM_ROSTER_FRAME, ROOM_EVENTS,
    ROOM_LIGHTING, ROOM_GIST, ROOM_OBJECTS,
})


# ---- `room_now.roster[]` -- `room.RoomStage._person` -----------------

ROSTER_KEY = "key"
ROSTER_IDENTITY = "identity"
ROSTER_PID = "pid"
ROSTER_STATUS = "status"
ROSTER_ATTENTIVE = "attentive"
ROSTER_LAST_SEEN = "last_seen"
ROSTER_LAST_SEEN_AGE_S = "last_seen_age_s"
#: TASK 35 PART B.4, AND ONE OF THIS PART'S THREE REGRESSION TESTS. The replay's
#: rules R2 and R4 read `present_duration_s` here for two tasks. Every row came
#: back None, R2's delay list was empty, and it printed "delay from first
#: sighting [] s, all >= 3.0 s" and was reported as a pass twice
#: (`replay.py:509-522`). The key the writer writes is this one.
ROSTER_PRESENT_S = "present_s"
ROSTER_IN_VIEW = "in_view"
ROSTER_ENTERED = "entered"
ROSTER_CONFIDENCE = "confidence"
ROSTER_PERSISTENCE = "persistence"
ROSTER_BEARING_RAD = "bearing_rad"
ROSTER_BEARING_DEG = "bearing_deg"
ROSTER_FRAME = "frame"

#: TASK 38 PART E.2 -- the bearing THROUGH the head pose (contract 3.5),
#: rules 4's camera-motion compensation with the fixed identity TF replaced.
#: Four keys and each one is load-bearing:
#:
#:   `yaw_deg`       the angle the head must be driven to, measured from the
#:                   BODY -- the same space contract 4.10.1 calls the head
#:                   frame, so this number and `gaze.target.yaw_deg` are one
#:                   quantity. None whenever there was no fresh pose.
#:   `yaw_frame`     which frame `yaw_deg` is in. It is NOT decoration: with no
#:                   pose the compensated angle does not exist, and a consumer
#:                   must be able to tell "the head was at zero" from "nobody
#:                   told me where the head was". `frame` beside it stays
#:                   `head_camera` for ever and describes `bearing_rad`.
#:   `head_yaw_deg`  the pose the compensation used, so the arithmetic is
#:                   checkable from the row rather than only from a log.
#:   `pose_age_s`    how old that pose was, on gx10-1's clock. Every derived
#:                   value on this row is only as good as this number, and a
#:                   row that carried the bearing without it would be a
#:                   confident angle with no way to judge it.
#:
#: `yaw_deg` is in `GENERIC_KEYS` (it is a field of `object_bearing`'s answer,
#: of the v2 `gaze` and `look_at` frames and of `state.body_pose`), so the lint
#: does not fire on it and the round-trip test still catches a writer that
#: drops it.
ROSTER_YAW_DEG = "yaw_deg"
ROSTER_YAW_FRAME = "yaw_frame"
ROSTER_HEAD_YAW_DEG = "head_yaw_deg"
ROSTER_POSE_AGE_S = "pose_age_s"

ROSTER_WRITES: frozenset[str] = frozenset({
    ROSTER_KEY, ROSTER_IDENTITY, ROSTER_PID, ROSTER_STATUS, ROSTER_ATTENTIVE,
    ROSTER_LAST_SEEN, ROSTER_LAST_SEEN_AGE_S, ROSTER_PRESENT_S, ROSTER_IN_VIEW,
    ROSTER_ENTERED, ROSTER_CONFIDENCE, ROSTER_PERSISTENCE, ROSTER_BEARING_RAD,
    ROSTER_BEARING_DEG, ROSTER_FRAME,
    ROSTER_YAW_DEG, ROSTER_YAW_FRAME, ROSTER_HEAD_YAW_DEG, ROSTER_POSE_AGE_S,
})

ROSTER_READS: frozenset[str] = frozenset({
    ROSTER_KEY, ROSTER_IDENTITY, ROSTER_PID, ROSTER_STATUS, ROSTER_ATTENTIVE,
    ROSTER_LAST_SEEN, ROSTER_LAST_SEEN_AGE_S, ROSTER_PRESENT_S, ROSTER_IN_VIEW,
    ROSTER_ENTERED, ROSTER_CONFIDENCE, ROSTER_PERSISTENCE, ROSTER_BEARING_RAD,
    ROSTER_FRAME,
    # TASK 38 E.2. `perception/gaze.py` reads the compensated angle and its
    # age; `body_pose.HeadPoseMotion` reads the pose itself. Declared as read
    # because they ARE read -- the rule the two modules exist to keep is that a
    # reader and a writer share one constant, so a read set that lagged the
    # readers would be the same fault one level up.
    ROSTER_YAW_DEG, ROSTER_YAW_FRAME, ROSTER_HEAD_YAW_DEG, ROSTER_POSE_AGE_S,
})

#: THE SAME QUANTITY, ONE HOP EARLIER, UNDER A DIFFERENT NAME -- and this is
#: where the `present_duration_s` reader got the spelling it used.
#: `people.PersonEntity.as_dict` publishes the seconds-since-first-seen as
#: `present_duration_s` on `PeopleModel.snapshot()["people"][]`, which is
#: perception-internal and feeds `RoomStage.payload`; the row that leaves the
#: process calls it `present_s`. Neither is renamed here -- renaming either
#: changes a live row shape for a spelling -- but both are declared, in one
#: place, so the next reader has to choose rather than guess.
#: `tests/rules/test_row_keys.py` pins both.
SNAPSHOT_PRESENT_DURATION_S = "present_duration_s"


# ---- `room_now.objects[]` -- `room.RoomStage._objects` ---------------

#: `bearing_rad` and `bearing_deg` are spelled the same here as on
#: `roster[]`, and that is intentional rather than an accident to be tidied:
#: both are a bearing in `IDENTITY_TF` and `console/perception_views.py:
#: _bearing_of` serves a person entry and an object entry with one function.
#: Two constants for one spelling, so a reader says which row it is reading.
OBJECT_KEY = "key"
OBJECT_LABEL = "label"
OBJECT_CONFIDENCE = "confidence"
OBJECT_BEARING_RAD = "bearing_rad"
OBJECT_BEARING_DEG = "bearing_deg"

ROOM_OBJECTS_WRITES: frozenset[str] = frozenset({
    OBJECT_KEY, OBJECT_LABEL, OBJECT_CONFIDENCE, OBJECT_BEARING_RAD,
    OBJECT_BEARING_DEG,
})

#: `console/perception_views.py:room` marks each durable `entities` object row
#: with what the live snapshot still admits; `mind/mood.py` reads the classes.
ROOM_OBJECTS_READS: frozenset[str] = frozenset({
    OBJECT_KEY, OBJECT_LABEL, OBJECT_CONFIDENCE, OBJECT_BEARING_RAD,
})


# =====================================================================
# the `tick_summary` ledger row -- `tick.PerceptionTick.summary_row`
# =====================================================================

TICK_WINDOW_S = "window_s"
TICK_FROM = "from"
TICK_TO = "to"
TICK_TICKS = "ticks"
TICK_FRAMES_IN = "frames_in"
TICK_FRAMES_FRESH = "frames_fresh"
TICK_FRAMES_UNCHANGED = "frames_unchanged"
TICK_IN_HZ = "in_hz"
TICK_FRESH_HZ = "fresh_hz"
TICK_PULL_HZ = "pull_hz"
TICK_STAGES = "stages"
#: Task 36 Part I. The sibling of `stages`: every stage's `counters`, on the
#: row a reader already has.
TICK_STAGE_COUNTERS = "stage_counters"
TICK_FAULTS = "faults"
TICK_CAMERA = "camera"
TICK_CAMERA_OK = "camera_ok"
TICK_CAMERA_DARK_S = "camera_dark_s"
TICK_CAMERA_FROZEN_S = "camera_frozen_s"
TICK_LAST_FRESH_TS = "last_fresh_ts"
TICK_LAST_ETAG = "last_etag"
TICK_LAST_SEQ = "last_seq"
TICK_DECODER = "decoder"
TICK_DECODER_DEVICE = "decoder_device"
TICK_CONNECTION = "connection"
#: TASK 39 PART F.3. The tick's own store client's health, on the row a reader
#: already has -- `calls`, `failures`, `consecutive_failures`, `ok`,
#: `last_ok_ts`, `last_failure` (`tick.StoreSocketLedger.snapshot`). It is here
#: because on 2026-09-14/15 perception dropped 153,876 `state[room_now]` writes
#: and reported nothing but a per-tick WARNING: the row said `camera_ok` and the
#: camera was fine, while the row the brain reads to know whether it can see had
#: been frozen for seventeen hours. A write failure is a fault that counts, not
#: a warning that carries on.
TICK_STORE = "store"

TICK_SUMMARY_WRITES: frozenset[str] = frozenset({
    EVENT, TICK_WINDOW_S, TICK_FROM, TICK_TO, TICK_TICKS, TICK_FRAMES_IN,
    TICK_FRAMES_FRESH, TICK_FRAMES_UNCHANGED, TICK_IN_HZ, TICK_FRESH_HZ,
    TICK_PULL_HZ, TICK_STAGES, TICK_STAGE_COUNTERS, TICK_FAULTS, TICK_CAMERA,
    TICK_CAMERA_OK, TICK_CAMERA_DARK_S, TICK_CAMERA_FROZEN_S,
    TICK_LAST_FRESH_TS, TICK_LAST_ETAG, TICK_LAST_SEQ, TICK_DECODER,
    TICK_DECODER_DEVICE, TICK_CONNECTION, TICK_STORE,
})

#: `bench/31/gx10-1/partD/run_partd.py`, `bench/36/gx10-1/partB/remeasurement.md`
#: and `tests/rules/test_perception_ingest.py` are the readers today; the
#: console's camera-health line is the next one.
TICK_SUMMARY_READS: frozenset[str] = frozenset({
    EVENT, TICK_WINDOW_S, TICK_TICKS, TICK_FRAMES_IN, TICK_FRAMES_FRESH,
    TICK_IN_HZ, TICK_FRESH_HZ, TICK_STAGES, TICK_STAGE_COUNTERS, TICK_FAULTS,
    TICK_CAMERA, TICK_CAMERA_OK, TICK_LAST_SEQ, TICK_DECODER,
    TICK_DECODER_DEVICE, TICK_CONNECTION, TICK_STORE,
})

#: `tick_summary.faults` -- `WindowCounters`, one level down.
TICK_FAULT_WRITES: frozenset[str] = frozenset({
    "dark", "errors", "reports", "restart_requests", "restart_suppressions",
    "overruns",
    # Task 39 Part F.3: store writes that failed after their retry, in this
    # window's terms -- a scalar beside the other five so a reader already
    # counting faults counts this one without learning a new shape. The full
    # reading (consecutive, last_ok_ts, last_failure) is under `store`.
    "store_writes",
})


# =====================================================================
# `state.body_pose` -- the head pose the brain relays from the body
# =====================================================================

#: TASK 38 PART B.2, AND THE DIRECTION IS THE NEW THING. Every surface above
#: this one is written by perception and read by the brain. This one runs the
#: other way: the BRAIN writes it, from the `pose` frame of body protocol v2
#: (`docs/contracts/body-protocol-v2.md` 3.5), and PERCEPTION reads it over
#: the store socket -- which is the only direction that socket has, since it
#: is a request/reply store API with perception as the client and the brain
#: cannot push down it (`brain/store/server.py`, `docs/contracts/store.md`).
#:
#: WHY IT IS DECLARED HERE BEFORE ITS READER EXISTS. The reader is task 38
#: Part E.2 -- "perception consumes `pose`: the bearing of every entity
#: through the head pose (rules 4's camera-motion compensation)". Part B is
#: the writer's half and lands first. CLAUDE.md's rule is that a reader and a
#: writer share the key as ONE constant, never as two strings; the only way
#: to keep that promise across a slice boundary is to write the constant down
#: with the writer and let the reader import it. Until Part E lands, the read
#: side of this surface is **declared and unexercised**, and that is recorded
#: here, in `brain/body/telemetry.py` and in the results, not only in a
#: report.
BODY_POSE_STATE_KEY = "body_pose"

POSE_TS = "ts"
POSE_YAW_DEG = "yaw_deg"
POSE_PITCH_DEG = "pitch_deg"
POSE_MOVING = "moving"
#: When the brain received the frame, `time.time()` seconds. The reader needs
#: a staleness answer and cannot get one from `ts` alone: `ts` is the BODY's
#: clock and the two boxes are not proved to agree (results 37 C.8 records the
#: shell's `wall_clock_synced` flag precisely because that is a question).
POSE_RECEIVED_AT = "received_at"
#: Monotonic within a brain process, so a reader can tell a new pose from a
#: repeated one without comparing floats. Spelled `pose_seq` and not `seq`
#: because `seq` is already `assistant_delta`'s field.
POSE_SEQ = "pose_seq"

BODY_POSE_WRITES: frozenset[str] = frozenset({
    POSE_TS, POSE_YAW_DEG, POSE_PITCH_DEG, POSE_MOVING, POSE_RECEIVED_AT,
    POSE_SEQ,
})

#: What rules 4's camera-motion compensation needs, and nothing else: where
#: the head was, when, and whether it was moving at the time. `pose_seq` and
#: `received_at` are the writer's bookkeeping and are deliberately not in the
#: read set until a reader names them.
BODY_POSE_READS: frozenset[str] = frozenset({
    POSE_TS, POSE_YAW_DEG, POSE_PITCH_DEG, POSE_MOVING,
})

# =====================================================================
# what the lint fires on, and what it does not
# =====================================================================

#: DECLARED FOR THE ROUND-TRIP TEST, NOT LINTED. Each of these is a bare
#: common word that means a dozen unrelated things in the same files: `ts` and
#: `key` are columns on `entities`, `turns` and `ledger`; `people` is a count
#: here and a list in RRRobot's row (`gates.py:421`); `identity`, `status`,
#: `pid`, `frame`, `confidence`, `last_seen` are `entities` columns read
#: beside the roster in the same function. A lint that banned them would fire
#: on roughly a hundred sites that have nothing to do with these rows, and
#: CLAUDE.md's own warning is that a lint firing on everything is a lint
#: switched off. They are still in `*_WRITES` and `*_READS`, so the round-trip
#: test still catches a writer that drops one.
GENERIC_KEYS: frozenset[str] = frozenset({
    "ts", "at", "key", "event", "identity", "pid", "status", "frame",
    "confidence", "last_seen", "people", "names", "gaze", "objects", "events",
    "lighting", "gist", "writer", "from", "to", "camera", "label",
    # TASK 38 PART B.2. `yaw_deg`, `pitch_deg` and `moving` are declared on
    # `state.body_pose` and are bare common words everywhere else: `yaw_deg`
    # is a field of `object_bearing`'s answer, of `refresh_target`'s, of the
    # v2 `gaze` and `look_at` frames and of this row, and
    # `console/perception_views.py:1687` assigns `answer["yaw_deg"]` -- a
    # subscript the lint's shape rule flags whether it is a read or a write.
    # `moving` is on `base_state` as well as on `pose`. Linting them would be
    # the "fires on everything" failure the module's header warns about; they
    # stay in `*_WRITES`/`*_READS`, so the round-trip test still catches a
    # writer that drops one.
    "yaw_deg", "pitch_deg", "moving",
})

#: The surfaces, for the lint and the round-trip test.
SURFACES: dict[str, Surface] = {
    "room_now": Surface("room_now", "perception/room.py:RoomStage.payload",
                        ROOM_NOW_WRITES, ROOM_NOW_READS),
    "room_roster": Surface("room_now.roster[]", "perception/room.py:RoomStage._person",
                           ROSTER_WRITES, ROSTER_READS),
    "room_objects": Surface("room_now.objects[]", "perception/room.py:RoomStage._objects",
                            ROOM_OBJECTS_WRITES, ROOM_OBJECTS_READS),
    "tick_summary": Surface("tick_summary",
                            "perception/tick.py:PerceptionTick.summary_row",
                            TICK_SUMMARY_WRITES, TICK_SUMMARY_READS),
    "body_pose": Surface("state.body_pose",
                         "brain/body/telemetry.py:body_pose_row",
                         BODY_POSE_WRITES, BODY_POSE_READS),
}

#: WHICH EVENT NAMES THE LINT FIRES ON, AND THE ONE IT MUST NOT. Every event
#: name above except `wake`: `wake` is an ordinary English word and
#: `brain/turn/gates.py` uses it three times for the rest gate's own action
#: (`("wake", reason)`, `return "wake", "name-heard"`, `action == "wake"`),
#: none of which is a ledger row. Flagging those would be the "fires on
#: everything" failure in miniature, on the very first run. It stays declared
#: and stays out of the lint.
LINTED_EVENTS: frozenset[str] = PERCEPTION_EVENTS - {WAKE}

#: What the lint actually fires on: every declared key of every surface above,
#: minus `GENERIC_KEYS`, plus the event names. Held to exactly this by
#: `tests/rules/test_row_keys.py`.
LINTED: frozenset[str] = frozenset(
    {k for s in SURFACES.values() for k in (s.writes | s.reads)} - GENERIC_KEYS
) | LINTED_EVENTS
