"""Every key a reader of perception's rows may name, declared once.

Task 36 Part J. CLAUDE.md: "a reader and a writer share the key as one
constant, never as two strings." Five times in one week a reader named a key
the writer does not write and passed silently for days, and nothing in the
tree enforced the rule. This module is the writer's half of the enforcement
for the rows **perception publishes**; `brain/src/brain/row_keys.py` is the
mirror the brain reads them through, and `tests/rules/test_row_keys.py` holds
the two equal.

WHY THERE ARE TWO MODULES AND NOT ONE. `brain` must not import `perception`
(`brain/console/api.py:247`, `brain/console/perception_views.py:1143`: "the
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
    # -- task 237, the losing vote's number
    "MATCH_SCORE",
    "MATCH_BEST_BELOW",
    "MATCH_BELOW_GAP",
    "PERSON_IDENTITY_EDGE",
    "IDENTITY_EDGE_DIRECTION",
    "IDENTITY_EDGE_NAMED_TO_LOST",
    "IDENTITY_EDGE_LOST_TO_NAMED",
    "IDENTITY_EDGE_TRACK_ID",
    "IDENTITY_EDGE_STATUS",
    "IDENTITY_EDGE_WAS_STATUS",
    "IDENTITY_EDGE_DIRECTIONS",
    "PERSON_BANK_APPEND",
    "BANK_APPEND_RUNG",
    "BANK_APPEND_MERGED_RUNG",
    "BANK_APPEND_MERGED_RESOLVER",
    "BANK_RESOLVER_GALLERY",
    "BANK_APPEND_TRACK_STATUS",
    "VOTE_CENSUS_VOTES",
    "VOTE_CENSUS_CLEARED",
    "VOTE_CENSUS_LOST",
    "VOTE_CENSUS_LOST_NO_CANDIDATE",
    "VOTE_CENSUS_BAND_KEYS",
    "VOTE_CENSUS_KEYS",
    "ONSET_BUSY",
    "ONSET_DEADLINE_WALL",
    "ONSET_FILENAME",
    "ONSET_FIRST_VOICED_WALL",
    "ONSET_KEYS",
    "ONSET_OPEN_WALL",
    "ONSET_OVERHEARD",
    "ONSET_PID",
    "ONSET_REASON",
    "ONSET_REASON_CEILING",
    "ONSET_REASON_FIRST_DELTA",
    "ONSET_REASON_RUN_TERMINAL",
    "ONSET_REASON_SPEECH",
    "ONSET_REASON_START",
    "ONSET_REPLY_COMING",
    "ONSET_REPLY_DEADLINE_WALL",
    "ONSET_RUN_ID",
    "ONSET_SCHEMA",
    "ONSET_SEQ",
    "ONSET_SESSION_ID",
    "ONSET_VERSION",
    "ONSET_WRITTEN_WALL",
    "SPEAKING_BUSY",
    "SPEAKING_DEADLINE_WALL",
    "SPEAKING_KEYS",
    "SPEAKING_PID",
    "SPEAKING_REASON",
    "SPEAKING_REASON_CANCELLED",
    "SPEAKING_REASON_CLOSED",
    "SPEAKING_REASON_DRAINED",
    "SPEAKING_REASON_ENQUEUE",
    "SPEAKING_RUN_ID",
    "SPEAKING_SCHEMA",
    "SPEAKING_SEQ",
    "SPEAKING_SESSION_ID",
    "SPEAKING_STATE_KEY",
    "SPEAKING_VERSION",
    "SPEAKING_WRITTEN_WALL",
    "PLAYED_MS_PI",
    "SEV_ABORTED",
    "SEV_HELD",
    "APP_RESTART_REQUESTED",
    "BODY_POSE_READS",
    "BODY_POSE_STATE_KEY",
    "BODY_POSE_WRITES",
    "POSE_MEASURED_AGE_MS",
    "POSE_MEASURED_PITCH_DEG",
    "POSE_MEASURED_TS",
    "POSE_MEASURED_YAW_DEG",
    "POSE_MOVING",
    "POSE_PITCH_DEG",
    "POSE_POLICY",
    "POSE_RECEIVED_AT",
    "POSE_SEQ",
    "POSE_TS",
    "POSE_WHO",
    "POSE_WHO_AT",
    "POSE_YAW_DEG",

    "APP_RESTART_SUPPRESSED",
    "CAMERA_FAULT",
    "CAMERA_HEAL_DECIDED_EVENT",
    "CAMERA_HEAL_OUTCOME_EVENT",
    "CAMERA_RECOVERED",
    "CAMERA_RECOVERY",
    "CAMERA_WAYBACK",
    "EVENT",
    "GENERIC_KEYS",
    "LINTED",
    "LINTED_EVENTS",
    "OBJECTS_REHYDRATED",
    "STAGE_BLIND",
    "OBJECT_BEARING_DEG",
    "OBJECT_BEARING_RAD",
    "OBJECT_CONFIDENCE",
    "OBJECT_KEY",
    "OBJECT_LABEL",
    "ROOM_OBJECTS_READS",
    "ROOM_OBJECTS_WRITES",
    "ROOM_OBJECT_FRAME_AT",
    "ROOM_OBJECT_FRAME_AT_SOURCE",
    "OBJECT_ENTER",
    "OBJECT_LEAVE",
    "OBJECT_RE_MINT",
    "OBJECT_RE_MINTS",
    "OBJECT_RE_MINTS_REHYDRATED",
    "PERCEPTION_EVENTS",
    "ATTENTIVE_FLIP_ATTENTIVE",
    "ATTENTIVE_FLIP_DETAIL_KEYS",
    "ATTENTIVE_FLIP_PRIOR_S",
    "ATTENTIVE_FLIP_PRIOR_YAW_MEDIAN",
    "ATTENTIVE_FLIP_PRIOR_YAW_N",
    "ATTENTIVE_FLIP_SCHEMA",
    "ATTENTIVE_FLIP_VERSION",
    "ATTENTIVE_FLIP_YAW_MEDIAN",
    "PERSON_ATTENTIVE_FLIP",
    "PERSON_ENTER",
    "PERSON_IDENTITY_RESOLVED",
    "PERSON_KEY_MIGRATED",
    "MIGRATION_DIRECTIONS",
    "MIGRATION_DOWN",
    "MIGRATION_LATERAL",
    "MIGRATION_UNKNOWN",
    "MIGRATION_UP",
    "PERSON_MIGRATION_DIRECTION",
    "PERSON_MIGRATION_TO_KEY",
    "PERSON_MINTED",
    "PERSON_LEAVE",
    "PERSON_REAPPEAR",
    "RETIRED_WRITE_SUMMARY",
    "ROOM_CAMERA_DARK_S",
    "ROOM_DOING", "ROOM_ANON_SUPPRESSED",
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
    "ROSTER_POSE_SOURCE",
    "ROSTER_PRESENT_S",
    "ROSTER_YAW_DEG",
    "ROSTER_YAW_FRAME",
    "ROSTER_READS",
    "ROSTER_WRITES",
    "SCENE_LIGHTING_CHANGE",
    "SEV_ACTOR",
    "SEV_PAUSED",
    "SEV_RESUMED",
    "SEV_CALL",
    "SEV_CALL_MS",
    "SEV_CALL_CLIP_BYTES",
    "SEV_CALL_CLIP_FRAMES",
    "SEV_CALL_DESCRIBE_N",
    "SEV_CALL_DOING_CLASS",
    "SEV_CALL_EVENT_CHARS",
    "SEV_CALL_FINISH_REASON",
    "SEV_CALL_FIRE_AT",
    "SEV_CALL_GATE_MOTION",
    "SEV_CALL_NON_EVENT_REASON",
    "SEV_CALL_RAW_CHARS",
    "SEV_CALL_READS",
    "SEV_CALL_RESULT_CLASS",
    "SEV_CALL_WRITES",
    "SEV_NON_EVENT_NO_LINE",
    "SEV_NON_EVENT_REASONS",
    "SEV_NON_EVENT_SAID_NONE",
    "SEV_RESULT_EVENT",
    "SEV_RESULT_FILTERED_ABSENT",
    "SEV_CLIP",
    "SEV_COMPLETION_TOKENS",
    "SEV_COMPOSE",
    "SEV_CONFIRMED",
    "SEV_CONFIRM_VIA",
    "SEV_DOING",
    "SEV_DROPPED",
    "SEV_EGOMOTION",
    "SEV_EMITTED",
    "SEV_EVENT",
    "SEV_EVENT_READS",
    "SEV_EVENT_WRITES",
    "SEV_FORM",
    "SEV_ID",
    "SEV_INTERVAL",
    "SEV_KEYFRAME",
    "SEV_KIND",
    "SEV_LOWFIRE_FAILOPEN",
    "SEV_MOTIONFIRE_FAILOPEN",
    "SEV_MOTION",
    "SEV_MOTION_METRIC",
    "SEV_MOTION_NORM",
    "SEV_NOVELTY",
    "SEV_NOVELTY_MODE",
    "SEV_NOVELTY_PRIOR",
    "SEV_NOVELTY_SIM",
    "SEV_PASSED_FLOOR",
    "SEV_PRESENCE_COUNTERS",
    "SEV_PRIORITY",
    "SEV_PROMPT_TOKENS",
    "SEV_RECOVERED",
    "SEV_SALIENCE",
    "SEV_SILENT",
    "SEV_SKIPPED_LOWMOTION_ABSENT",
    "SEV_SKIPPED_MOTION_ABSENT",
    "SEV_STARTED_AT",
    "SEV_TEXT",
    "SEV_TIER",
    "SEV_TRIGGER",
    "SEV_TS",
    "SEV_VL_SCORE",
    "SNAPSHOT_PRESENT_DURATION_S",
    "STORE_UPGRADED",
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
    "TICK_STAGE_OBJECTS",
    "TICK_STARTED",
    "TICK_STOPPED",
    "TICK_SUMMARY",
    "TICK_SUMMARY_READS",
    "TICK_SUMMARY_WRITES",
    "TICK_TICKS",
    "TICK_WINDOW_S",
    "WAKE",
    "YAW_DIST_BUCKET_KEYS",
    "YAW_DIST_KEYS",
    "YAW_DIST_N",
    "Surface",
    # TASK 225: the `tick_summary.read_legs` reading and its nine sub-keys.
    # Appended rather than merged into the alphabetical runs above, so this
    # change moves no existing line (no lint rule orders `__all__` here).
    "TICK_READ_LEGS",
    "TICK_READ_LEGS_WRITES",
    "READ_LEGS_STORE_BOUND",
    "READ_LEGS_SINK",
    "READ_LEGS_N",
    "READ_LEGS_BOUND",
    "READ_LEGS_UNBOUND",
    "READ_LEGS_ONCE",
    "READ_LEGS_REFUSED",
    "READ_LEGS_SERVED",
    "READ_LEGS_WHY",
    # -- task 241, the faces stage's two instruments
    "FACES_WRITER",
    "FACES_ZERO_FACE",
    "FACES_EMBED_DIVERGENCE",
    "FACES_EDGE",
    "FACES_EDGE_OPEN",
    "FACES_EDGE_CLOSE",
    "FACES_EDGES",
    "FACES_EPISODE_S",
    "FACES_ETAG",
    "FACES_SEQ",
    "FACES_ZERO_FRAMES",
    "FACES_ZERO_THRESHOLD",
    "FACES_ZERO_FRAME_AGE_MS",
    "FACES_ZERO_AGE_S",
    "FACES_ZERO_SHA16",
    "FACES_ZERO_BYTES",
    "FACES_ZERO_STALE_TICKS",
    "FACES_ZERO_DETECT_ERRORS",
    "FACES_ZERO_WRITES",
    "FACES_DIV_TICKS",
    "FACES_DIV_SEEN_TICK",
    "FACES_DIV_EMBEDDED_TICK",
    "FACES_DIV_UNEMBEDDED",
    "FACES_DIV_WHY",
    "FACES_DIV_WHY_NOT_IDENTIFIABLE",
    "FACES_DIV_WHY_NO_FRAME",
    "FACES_DIV_WHY_EMBED_ERROR",
    "FACES_DIV_WHY_NO_EMBEDDER",
    "FACES_DIV_WHYS",
    "FACES_DIV_SEEN_TOTAL",
    "FACES_DIV_EMBEDDED_TOTAL",
    "FACES_DIV_WRITES",
    "FACES_COUNTER_KEYS",
    "FACES_STAGE_PATH",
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

#: TASK 219 STEP 4(a), REGISTERED BY STEP 4(b/c). `tick.py`'s log-only sink
#: retries the store socket on `STORE_RETRY_EVERY_S` and writes this row the
#: first time a row LANDS in the store, so a human restart is never the
#: recovery. It is here and not only in `tick.py` because the frozenset below
#: is mirrored name for name into `brain/row_keys.py`
#: (`tests/rules/test_row_keys.py`'s `MIRRORED`) and 4(a) was built under an
#: instruction not to touch `brain/`; its own note said so and asked for this.
#: The row's keys are numbers and flags only -- `attempts`, `degraded_s`,
#: `retry_every_s`, `logged_rows`, `logged_sets`, `replayed` -- and are NOT a
#: declared `Surface`: nothing outside `tick.py` builds or reads one, which is
#: the same line `mic_ingest` is registered on (event name alone).
STORE_UPGRADED = "store_upgraded"

#: `tick.py:_publish`, the camera fault line. `perception_views.FAULT_STATES`
#: is the brain's reader and `RECOVERY_EVENT`/`SELF_HEAL_EVENTS` its mirror of
#: the three below.
CAMERA_FAULT = "camera_fault"
CAMERA_RECOVERED = "camera_recovered"
APP_RESTART_REQUESTED = "app_restart_requested"
APP_RESTART_SUPPRESSED = "app_restart_suppressed"

# ----------------------------------------------------------------- brief 275
# THE RECOVERY LADDER'S ROW, AND THE HAND TOOL'S ROW BESIDE IT.
#
#: BRIEF 275 STEP 2's ROW: one per rung ATTEMPTED, written by
#: `perception/camera_recovery.py:CameraRecoveryLadder` through
#: `tick.py:PerceptionTick._publish`.
#:
#: **IT IS NOT `CAMERA_RECOVERED` AND THE TWO ARE ONE SUFFIX APART.**
#: `camera_recovered` is the CAMERA's own return, written on the first fresh
#: frame (brief 274 step 1); `camera_recovery` is OUR ATTEMPT to bring it
#: back, written whether an attempt fired, was refused or was unavailable. A
#: census that wants outages reads `camera_recovered`; one that wants what the
#: box DID reads this; and `rung` is on every row of this one and on no row of
#: that one, which is the discriminator a query can use when the names are
#: read too fast.
CAMERA_RECOVERY = "camera_recovery"

#: `tools/camera_wayback.sh`'s own row -- "the one spelling of the row's event
#: name", its `EVENT=` assignment (`tools/camera_wayback.sh:93`, blob
#: 92bea8a903a675149498fb80d4db5e8075957906). Declared in BOTH key modules by
#: brief 275's 2026-10-25 11:02Z amendment: the script has written this event
#: since task 272 and it was declared in NEITHER module (grep count 0 in each,
#: planning session 2026-10-25, re-counted here over every `.py` in the tree
#: before this line was written). The script stays the hand tool and step 4's
#: dry-run proof -- rung 1 is a python leg, not a wrap of it (the 11:04Z
#: amendment) -- so the two rows are DIFFERENT rows from different actors over
#: the same four Pi routes, and declaring this one is what makes "which actor
#: walked the way back" one query instead of two spellings.
CAMERA_WAYBACK = "camera_wayback"

#: THE BRAIN'S OWN CAMERA ACTUATOR, MIRRORED HERE BECAUSE THIS PACKAGE IS NOW
#: A READER OF IT. `brain/src/brain/body/camera_heal.py` writes these two
#: (`brain/row_keys.py`'s `CAMERA_HEAL_DECIDED_EVENT` /
#: `CAMERA_HEAL_OUTCOME_EVENT`, values re-read at the writer 2026-10-25), and
#: brief 275's 11:02Z amendment makes the exclusion of the second actuator
#: MECHANICAL: rung 1 refuses on store evidence of a recent brain-side heal.
#: `perception` must not import `brain`, so the names are mirrored and held
#: equal by `tests/rules/test_row_keys.py::test_the_two_keys_modules_agree` --
#: the arrangement `SWALLOWED_*` already uses. They are NOT in
#: `PERCEPTION_EVENTS`: they are the brain's events, perception only selects
#: on them.
CAMERA_HEAL_DECIDED_EVENT = "body.camera_heal_decided"
CAMERA_HEAL_OUTCOME_EVENT = "body.camera_heal_outcome"

# ----------------------------------------------------------------- task 229
# THE HEAD FETCH'S OWN RECOVERY ROW, and why it is a new event rather than a
# wider `swallowed_exception`.
#
# Brief 229 step 2 asks the swallow row at `ingest_head.fetch` to carry, on the
# first success after failures, "the outage's length and attempt count".
# IT CANNOT. `SWALLOWED_WRITES` is exactly seven keys and is ONE DESIGN SHARED
# WITH THE GATEWAY'S HALF in `brain/row_keys.py` -- same event name, same seven
# keys, `source` telling them apart, so one query finds every swallowed
# exception in the robot (`swallow.py`'s own header). Widening it here would
# change a row another process also writes. And the closing edge is a SUCCESS:
# there is no exception to swallow, so a `swallowed_exception` row for it would
# be a row about an exception that did not happen.
#
# So the episode is written on two rows of two kinds, each honest about what it
# is, and the brief's intent is met without bending either:
#   * the OPENING edge is the existing `swallowed_exception` row, now written
#     ONCE per outage (and again if the failure class changes) instead of once
#     per attempt. Its `exc_type` already carries the class. No shape change.
#   * the CLOSING edge is this row, written once on the first success, carrying
#     the outage's length, its attempt count and the attempts the backoff
#     declined to make.
#
# THE NAME AND SHAPE FOLLOW `CAMERA_RECOVERED`, which is the same edge one layer
# up and is written by the same `_publish` ("the recovery, once, on the
# transition back"). Two reasons not to reuse that row instead: it fires only
# after `dark_after_s` 15 s has elapsed, so a shorter outage produces no camera
# row at all while still producing fetch failures; and it is about the CAMERA's
# state (dark, frozen, error) where this is about the FETCH's exception class.
# A census that wants outages counts this one; a census that wants the camera's
# health counts that one. Measured 2026-10-19 on the live store for the episode
# this task exists for: 679 `swallowed_exception` rows beside 15 `camera_fault`
# rows and 0 `camera_recovered`, all describing one event.
HEAD_FETCH_RECOVERED = "head_fetch_recovered"

#: Which failure the backoff was holding when the head came back, one of
#: `FETCH_FAIL_CLASSES`. Spelled `fail_class` and not a bare `class`: the row
#: goes in a store whose `ledger.json` is read with `json_extract` by hand all
#: night, and one generic word is how `pcm_sec` against `pcm_seconds` happened.
HEAD_FETCH_CLASS = "fail_class"
#: The first failed attempt of the outage, ISO, converted from the fetcher's
#: monotonic stamp the way `CameraHealth._recompute` already converts
#: `_fault_since` -- `_iso(time.time() - (now - since))` -- so the row carries
#: an instant a reader can join on rather than an uptime.
HEAD_FETCH_SINCE = "since"
#: Its length in seconds at the moment of recovery, so no reader subtracts.
HEAD_FETCH_SECONDS = "seconds"
#: Attempts actually MADE during the outage, failures included. Against
#: `HEAD_FETCH_SKIPPED` this is what says the backoff worked: on 2026-10-19 the
#: live code made 678 attempts in 183 s and this rule makes 20.
HEAD_FETCH_ATTEMPTS = "attempts"
#: Ticks on which the backoff DECLINED to attempt. The denominator of the
#: saving, and the number that distinguishes "the backoff held" from "the head
#: came back at once".
HEAD_FETCH_SKIPPED = "skipped"

HEAD_FETCH_RECOVERED_WRITES: frozenset[str] = frozenset({
    EVENT, HEAD_FETCH_CLASS, HEAD_FETCH_SINCE, HEAD_FETCH_SECONDS,
    HEAD_FETCH_ATTEMPTS, HEAD_FETCH_SKIPPED,
})

#: THE TWO FAILURE CLASSES, AND THE CLASSIFIER IS TOTAL.
#:
#: Brief 229 calls them "absent against refused". The vocabulary here is
#: `refused` and `unreachable`, and the second word is deliberate: measured on
#: the live store 2026-10-19, FOUR exception types have reached this site
#: all-time (37,072 `ConnectionRefusedError`, 1,516 `TimeoutError`, 372
#: `OSError`, 9 `ConnectionResetError`), and every one of them is an `OSError`
#: subclass -- read from the interpreter, not from memory:
#: `ConnectionRefusedError` and `ConnectionResetError` through `ConnectionError`,
#: `TimeoutError` directly. So "absent" would be a claim this class cannot
#: support: a reset is the app dying mid-connection with the Pi still on, and
#: tonight's single reset at 00:52:59.550Z was exactly that -- the transition
#: itself, not an absence. A row that said `absent` there would be read as "the
#: Pi was off" about a moment when it was not.
#:
#: `ConnectionRefusedError` IS THE ONE SEPARABLE CASE, and the separation is
#: what earns the two ceilings: something answered and said no, so the host is
#: UP, the attempt cost nothing (no timeout), and the app can return in
#: seconds. Everything else either costs a full `timeout_s` or means the host
#: is not reachable at all. Hence a TOTAL classifier with no NULL bucket --
#: one named type and a default -- rather than a map over four types that a
#: fifth would fall out of (the census-whose-largest-bucket-is-NULL fault, in
#: a classifier instead of a query).
FETCH_FAIL_REFUSED = "refused"
FETCH_FAIL_UNREACHABLE = "unreachable"
FETCH_FAIL_CLASSES: tuple[str, ...] = (FETCH_FAIL_REFUSED, FETCH_FAIL_UNREACHABLE)

#: `room.py`. The wake row (delivered or withheld) and task 36 Part D's
#: redirected-write summary.
WAKE = "wake"
RETIRED_WRITE_SUMMARY = "retired_write_summary"

#: `room.py:_ledger_event` and `objects.py`. rules 7's names, verbatim; the
#: brain's copy is `perception_views.ROOM_EVENTS`.
PERSON_ENTER = "person.enter"
PERSON_LEAVE = "person.leave"
PERSON_REAPPEAR = "person.reappear"
#: TASK 112 C.13: THE EVIDENCE, BESIDE THE CLAIM. This carried `identity`, `pid`
#: and `was_key` and nothing else, so a resolution was an assertion with no score
#: attached and the 426 rows on gx10-1 cannot be sorted into the confident ones
#: and the coin tosses. Ryan's reading of them: "either my face in different
#: lighting or a hallucination of background detail or a picture on the wall.
#: Only a few were genuinely another person" -- and nobody moves
#: `gallery.MATCH_THRESHOLD` off 0.4 on that sentence alone.
#:
#: Six fields, COUNTS AND SCORES ONLY, no new name and no new text. The WINDOW's
#: four say how consistently the face was named over `track.WINDOW_SECONDS`:
#: `confidence` (the mean cosine of the winning label's votes, which is
#: `Track.confidence`), `vote_n` and `vote_total` (that label's votes and the
#: window's size) and `agreement` (`vote_n / vote_total`, the `best_share` the
#: status machine used and then discarded). Three votes out of eleven at a high
#: mean is a different claim from eleven out of eleven at the same mean, and the
#: row could not tell them apart.
#:
#: The MATCHER's two say how clear the last naming frame was: `match_score` is
#: the `Match`'s top-K mean and `match_gap` is its distance to the best score of
#: a DIFFERENT LABEL -- taken before the threshold filter, because a runner-up
#: below 0.4 is exactly the close call the field exists to show. A picture on the
#: wall at 0.45 against Ryan and 0.44 against somebody else is not the event that
#: 0.45 against 0.10 is. `match_gap` is null for a one-label gallery and
#: `match_score` is null until a frame with an embedding has voted; neither is
#: written as 0, because a gap of zero is a dead heat and would be a reading.
#:
#: All four window fields are written in ONE statement group in
#: `Track._update_status` from ONE window, so a row can never pair a mean from
#: one tick with a share from another.
PERSON_IDENTITY_RESOLVED = "person.identity_resolved"
#: TASK 111: the `tr:` -> `anon:` edge, which the store recorded NOWHERE.
#: A person is keyed `tr:<track_id>` until a face mints a pid and `anon:<pid>`
#: after it (rules 5's ladder), and the row MIGRATES rather than being reborn
#: -- but only the second rung, `anon:` -> `id:`, left a trace: `was_key` on
#: `person.identity_resolved`, 426 rows. The first rung left none, so 86 `tr:`
#: episodes on gx10-1 could not be joined to the `anon:` rows they became and
#: 136 `tr:` rows sit with a NULL pid that in fact resolved.
#:
#: It is NOT `person.identity_resolved`: no identity was resolved, and that
#: event is one of `ROOM_EVENT_TYPES`, so reusing it would put "identity
#: resolved" lines in ROOM.md for strangers -- a change to what the robot is
#: told about its own room, made as a side effect of an audit field.
PERSON_KEY_MIGRATED = "person.key_migrated"

#: TASK 174: THE MIGRATION ROW READS A DEMOTION AS A PROMOTION, and these two
#: fields are the repair. `_ledger_event` (`room.py`) passes every emitted
#: event's `key` through the redirect map and stamps the original spelling into
#: `retired_from` -- right for a `person.enter` against a retired row (task 36
#: D.1, the eight rows) and WRONG for this event, whose `key` IS the new
#: spelling. A demotion `id:Ryan` -> `anon:450ed9` was written
#: `key=id:Ryan retired_from=anon:450ed9 was_key=id:Ryan`, which reads as a
#: promotion, and 588 of 1,314 rows on gx10-1 record a down-migration as
#: reaching or keeping the top rung when binned on the raw `key`.
#:
#: So the WRITER states the direction instead of leaving every reader to
#: reconstruct it: `to_key` is the new spelling BEFORE any redirect, and
#: `direction` is the rung comparison. The redirect of `key` and the
#: `retired_from` stamp are unchanged for every event -- this row is simply
#: readable from its own fields, which an alarm whose healthy value is 0
#: (`key_migrated_down`) has to be.
PERSON_MIGRATION_TO_KEY = "to_key"
PERSON_MIGRATION_DIRECTION = "direction"

#: The rung ladder is `tr:` < `anon:` < `id:` (`people.key_rung`).
MIGRATION_UP = "up"
MIGRATION_DOWN = "down"
MIGRATION_LATERAL = "lateral"
#: THE FOURTH VALUE, and it is not decoration: `key_rung` returns -1 for a key
#: with no rung prefix rather than raising, because it feeds a counter and an
#: instrument that raises stops the tick it was added to observe. A -1 compared
#: against a real rung would read as a DIRECTION -- `?` -> `tr:` as "up" -- so a
#: pair this ladder cannot order says so instead of producing a reading nothing
#: in the system means. Unreachable today (`entity_key` mints only the three
#: prefixes), which is exactly where a wrong value waits through a green gate.
MIGRATION_UNKNOWN = "unknown"

#: The closed vocabulary, declared so a reader can check a value it did not
#: expect and a producer cannot add a fifth word in silence.
MIGRATION_DIRECTIONS: frozenset[str] = frozenset({
    MIGRATION_UP, MIGRATION_DOWN, MIGRATION_LATERAL, MIGRATION_UNKNOWN,
})
#: TASK 113 B.0.2: one row per MINT, and the number it exists for is the one
#: history never wrote. `_assign_one` `continue`s past every pid under its bar,
#: so the cosine a refused match scored was retained nowhere -- and of 164
#: churn pairs where the ledger held a face LIVE while minting another pid,
#: the store cannot say whether the match failed narrowly or not at all.
#:
#: Counts and flags only: `best_cos`, `best_pid`, `best_was_live`, `live_pids`,
#: `theta`, `reason`, and the TRACK's `status` and `motion_validated` at that
#: moment, which together price the mint guard Part B would propose. No
#: embedding and no vector.
#:
#: `reason` has two values and not three. The mint path cannot refuse for
#: concurrency -- `_live_tokens` is consulted only in the merge and consolidate
#: paths -- so `concurrent` is not emitted, and `best_was_live` carries that
#: fact without the row claiming a refusal that never happened.
#:
#: NOT in `ROOM_EVENT_TYPES`: this is an instrument, and ROOM.md does not need
#: a line saying a stranger was minted.
PERSON_MINTED = "person.minted"
#: SOCIAL-AUTONOMY A4: one row per TRANSITION of a person's head-pose
#: `attentive` flag (section 3's median yaw ratio with hysteresis), written by
#: `people.PeopleModel._attention_flips`. Keys: `key`, `identity`, `pid` (the
#: sibling person events' three), `attentive` (the NEW value) and
#: `ATTENTIVE_FLIP_PRIOR_S` (how long the previous value was held, seconds).
#: No row for a person's first reading (there is no previous state to flip
#: from) and none on a leave. NOT in `ROOM_EVENT_TYPES`: rules 3 records the
#: flag flipping "multiple times per minute on a static person", which is why
#: ROOM.md omits it (`docs/rules/perception.md` section 3).
PERSON_ATTENTIVE_FLIP = "person.attentive_flip"
ATTENTIVE_FLIP_ATTENTIVE = "attentive"
ATTENTIVE_FLIP_PRIOR_S = "prior_s"

# ------------------------------------------------------- task 227 act one
# THE YAW RATIO ON THE FLIP ROW. Until 2026-10-19 the median yaw ratio that
# `ATTENTION_YAW_MAX` is a threshold on was published on NO surface: not on
# this row (which carried the flag only), not in any perception ledger row,
# not on `room_now`, not on the scene, not on `/health`, not in `faces.json`.
# It lived as a local in `track.Track._update_attention`. So the 31 attentive
# episodes gx10-1 measured on 2026-10-18 could not be re-cut at a tighter cone
# and a live sample had nothing to sample, which is why brief 227 step 3 is
# two acts with a PUBLICATION first (RYAN-DECISIONS 93 rules the cone narrower
# from a DAY of his real desk posture, on a threshold table at 0.30 / 0.25 /
# 0.20; this is what makes that table buildable).
#
# IT IS A RATIO AND NOT A COORDINATE. The yaw ratio is
# `abs(nose_x - eye_centre_x) / (mouth_y - eye_y)`, dimensionless, on rules 3's
# scale "~0.3 at 30 deg, ~0.5 at 45 deg, ~0.8 at 60 deg"
# (`docs/rules/perception.md` section 3, "Yaw ratio"). Nothing here publishes a
# bearing, a bbox, a landmark, a raw yaw angle or a pose; those are coordinates
# about his home and stay off every surface.

#: The decision-window median THIS FLIP'S COMPARISON ACTED ON -- the value
#: `track.py`'s `median <= bar` tested on the tick the flag turned, over
#: `ATTENTION_WINDOW_S` 1.5 s, which is the quantity the threshold acts on and
#: NOT an average over the episode.
#:
#: WHY IT IS NOT THE FIGURE TO BUILD THE THRESHOLD TABLE FROM, said here
#: because a reader will reach for it first: at a flip the median is pinned
#: NEAR THE BAR BY CONSTRUCTION (at or just under 0.35 on a flip to attentive,
#: just over 0.47 on a flip away), so a table cut on this column would measure
#: the bar and not his posture. It is on the row because it is the one value
#: that says what the comparison saw, which is what makes a disputed flip
#: readable. `ATTENTIVE_FLIP_PRIOR_YAW_MEDIAN` is the figure for the table.
#:
#: ABSENT IS `None`, NEVER A MISSING KEY AND NEVER 0.0. 0.0 is a perfectly
#: frontal head and a legitimate reading; `None` is "no median was computed",
#: which `attention_read` makes impossible for a row this writer emits and
#: which is written anyway rather than defaulted, because a reader that
#: `.get(key, 0.0)`s cannot tell the two apart (CLAUDE.md, the getattr-default
#: entry). A row with no such KEY AT ALL is a pre-227 row, which
#: `ATTENTIVE_FLIP_VERSION` is how a reader tells.
ATTENTIVE_FLIP_YAW_MEDIAN = "yaw_median"

#: THE PER-EPISODE MEDIAN, and the one figure the threshold table reads. The
#: median of the per-tick decision-window medians over the state interval that
#: just ENDED -- so on a flip to not-attentive it is the median over the
#: attentive EPISODE, and on a flip to attentive it is the median over the away
#: gap. It mirrors `ATTENTIVE_FLIP_PRIOR_S` exactly, which is already "how long
#: the previous value held": same interval, same edge, one a duration and one a
#: ratio.
#:
#: EVERY VALUE IN IT IS THE SAME QUANTITY `:818`'s BAR ACTS ON. It is a median
#: of medians over the 1.5 s window, not a median of raw per-frame ratios, so
#: "how many of his episodes would a 0.25 cone have refused" is read straight
#: off this column against the bar with no interpolation and no second
#: definition of attentive. Exact to `track.YAW_TALLY_STEP` 0.001.
#:
#: IT EXCLUDES THE READINGS ACT TWO'S HOLD IGNORED, and that is load-bearing.
#: While the away-time debounce holds the flag attentive, the medians arriving
#: are above the bar; counting them into the episode's own median makes this
#: field a figure about the debounce. Measured on the fixture that caught it
#: before this shipped: a 6 s look followed by a sustained look-away published
#: 0.8 -- the away value -- instead of 0.1, because the 10 s hold contributed
#: twice as many ticks as the look. `Track.attention_reading_counts` is the
#: predicate; the shortfall is visible in `ATTENTIVE_FLIP_PRIOR_YAW_N`, which
#: on a flip away is `prior_s / tick` minus the held ticks.
#:
#: `None` is ABSENT (no reading landed in the interval), 0.0 is frontal, and
#: `ATTENTIVE_FLIP_PRIOR_YAW_N` is the denominator: it is 0 exactly when this
#: is `None`.
ATTENTIVE_FLIP_PRIOR_YAW_MEDIAN = "prior_yaw_median"

#: How many per-tick decision-window medians went into
#: `ATTENTIVE_FLIP_PRIOR_YAW_MEDIAN`. THE DENOMINATOR, on the row, because a
#: median over 7 samples (a 0.89 s episode at the 8 Hz tick) and one over 2,250
#: (a 281.8 s episode) are different claims and the figure alone cannot say
#: which it is. 0 exactly when the median is `None`, which is what makes ABSENT
#: distinguishable from a measured 0.0 by a second, independent field.
ATTENTIVE_FLIP_PRIOR_YAW_N = "prior_yaw_n"

#: THE ROW'S SHAPE VERSION, and the reason it exists is the COUNTER-MEANING
#: RULE: task 227 act two gives the flag a minimum away-time
#: (`track.ATTENTION_AWAY_MIN_S`), so the EPISODE BOUNDARIES this series
#: records move -- a drop and a return inside the debounce is now one episode
#: where it used to be two, and `prior_s` on a flip away is inflated by
#: however much of the debounce elapsed. A series whose meaning changes under
#: its own name is renamed or carries the version at which the meaning turned
#: (CLAUDE.md). Renaming `person.attentive_flip` would retire 9,658 rows of
#: history and every reader of the name, so it carries the version.
#:
#: THE PRECEDENT FOLLOWED, rather than a second convention invented: an
#: integer schema under a `version` key, the shape `ONSET_VERSION`/
#: `ONSET_SCHEMA` (`row_keys.py`, read by `speech_onset.py:270`),
#: `SPEAKING_VERSION`/`SPEAKING_SCHEMA` (read by `gist.py:742`) and
#: `persons_store.STATE_VERSION` all use, with that module's own rule for when
#: it moves: "bumped when a field changes meaning, never when one is added"
#: (`persons_store.py:113-115`).
#:
#: HOW A READER TELLS THE THREE STATES APART. No `version` key -> a row
#: written before 2026-10-19, per-flag-edge episodes, no yaw ratio published.
#: `version` 2 -> debounced episodes, the three yaw fields present (possibly
#: `None`). A reader that wants one meaning filters on it; a reader that pools
#: the two is pooling two quantities, which is what this key exists to say out
#: loud. Version 1 is NEVER WRITTEN: the pre-227 writer wrote no version at
#: all, so claiming 1 for those rows retroactively would be a claim about rows
#: this code never touched.
ATTENTIVE_FLIP_VERSION = "version"
ATTENTIVE_FLIP_SCHEMA = 2

#: Every key `people.PeopleModel._attention_flips` puts in the row's `detail`,
#: declared as a set so a round-trip test can assert the writer's own dict
#: EQUALS it (`tests/rules/test_person_attentive_flip.py`). `key`, `identity`
#: and `pid` are the `Event`'s own columns, not detail keys, and are not here.
ATTENTIVE_FLIP_DETAIL_KEYS: frozenset[str] = frozenset({
    ATTENTIVE_FLIP_ATTENTIVE, ATTENTIVE_FLIP_PRIOR_S,
    ATTENTIVE_FLIP_YAW_MEDIAN, ATTENTIVE_FLIP_PRIOR_YAW_MEDIAN,
    ATTENTIVE_FLIP_PRIOR_YAW_N, ATTENTIVE_FLIP_VERSION,
})
OBJECT_ENTER = "object.enter"
OBJECT_LEAVE = "object.leave"
OBJECTS_REHYDRATED = "objects.rehydrated"
#: BRIEF 414 (4): ONE ROW PER INTERVAL IN WHICH A STAGE SAW NOTHING, written by
#: `objects.ObjectsStage` when its next sighting closes a gap of at least
#: `objects.STAGE_BLIND_MIN_S` (a sighting is an ADMITTED object seen).
#: Keys: `stage` ("objects"), `start` and `end`
#: (ISO, the last sighting before and the first after), `s`, `reason` (the
#: cause that held the most seconds: `restart`, `camera` -- no fresh frame --,
#: `nothing_seen` -- the detector ran and held no admitted object --,
#: `gated`, `error`) and `reasons_s` (seconds per cause).
#: Read by the daynote (brief 420) to bridge a span across perception's
#: absence, and by the morning read.
STAGE_BLIND = "stage.blind"
#: TASK 151 STEP 4. ONE ROW PER RE-MINT: a key minted for a label this model
#: ALREADY holds -- or has held -- a key for, which is the FAULT and not a
#: first sighting. `objects.ObjectModel._mint` records it;
#: `objects.ObjectsStage._drain_events` writes it beside `object.enter`.
#:
#: WHY THE DISTINCTION IS THE WHOLE INSTRUMENT. Results 151 section 1.3: the
#: tracker forgets an object after ~22.8 s of non-sighting while the same
#: object is next detected after a median 57.59 s, so a FRESH key is minted on
#: more than half of all re-detections -- 78,967 durable `obj:` rows for 30
#: labels on gx10-1. A counter over EVERY mint would measure the DETECTOR; this
#: one measures the forgetting, which is why a first sighting of a label must
#: not move it.
#:
#: Keys: `key` (the key just minted), `label`, `prior_keys` (how many keys this
#: model has already held for that label), `held` (true when a live entity for
#: the label is STILL in the model -- the matcher refused a row it has, section
#: M's arm -- false when the label had been forgotten first, section 1.3's
#: arm), `since_last_seen_s` (seconds since the most recent prior key for this
#: label was last seen, None when nothing in this process recorded it),
#: `refusal` and `nearest_deg` (BRIEF 768: why the matcher refused --
#: `claimed`, `far`, `size`, `renamed_refused` or `none` -- and the nearest
#: thing of the name's bearing delta) and `at`.
#:
#: NOT in `ROOM_EVENT_TYPES`: this is an instrument, and ROOM.md does not need
#: a line saying the robot forgot a lamp and minted it again.
OBJECT_RE_MINT = "object.re_mint"
#: BRIEF 702b (a): a thing's label changed and no key was minted --
#: `{key, from, to, names, why, weights}` (`why`: `alias`, `specific`, `look` or
#: `weight`; BRIEF 702f), source
#: `perception`, written by `objects.ObjectModel._vote`.
OBJECT_RENAME = "object.rename"

#: The COUNTER's name -- a field of `objects.ObjectCounters`, so it rides
#: `tick_summary.stage_counters.objects` (`tick.stage_counters` collects every
#: dict called `counters`), and the brain lifts it onto `/api/health`'s
#: `perception` block. DECLARED IN BOTH MODULES BECAUSE THE BRAIN READS A KEY
#: PERCEPTION WRITES and never imports perception;
#: `tests/rules/test_row_keys.py` pins this spelling against the writer's own
#: field name, which is the only thing that can.
OBJECT_RE_MINTS = "re_mints"

#: The SUBSET of `OBJECT_RE_MINTS` whose prior keys for that label were all
#: REHYDRATED and never sighted by the running process -- another field of
#: `objects.ObjectCounters`, beside the total and never instead of it.
#:
#: IT EXISTS FOR THE FIRST MINUTE AFTER A RESTART, which is the reading a
#: restart is judged on. `_rehydrate_once` adopts the whole table on the first
#: tick, so the first `tick_summary` can carry re-mints over rows this process
#: has never seen -- the 78,967-row arm -- mixed into one total with re-mints
#: over objects it watched itself. `held` on the row does NOT separate those
#: two: it says whether a live entity for the label was in the model at mint
#: time, and a freshly adopted row IS live, so `held` is true on both. The
#: axis that separates them is `prior_sighted` on the row and this counter
#: beside it.
OBJECT_RE_MINTS_REHYDRATED = "re_mints_rehydrated"

#: The `stage_counters` path the counter above lives at -- `ObjectsStage.name`,
#: and the reason the counter was put on the `objects` stage and not a
#: sub-stage of it. A stage path containing a literal dot is NOT reachable by
#: `json_extract('$.stage_counters.persons.tracker.x')`: the dot parses as
#: nested objects and the extract returns NULL for ever. This path has no dot.
TICK_STAGE_OBJECTS = "objects"
SCENE_LIGHTING_CHANGE = "scene.lighting_change"

#: TASK 42 PART B. The SEV detector's four ledger events (`perception/sev.py`).
#: `sev_event` is one row per surviving EVENT -- **emitted or not**, because
#: section 6's `emitted` is a field and not a filter and "a producer that
#: writes only what it surfaces cannot be re-tuned afterwards". `sev_dropped`
#: is a clip that never reached the engine and WHY, because the 25 px ego
#: guard is one of the two silent deaths `sev-detector.md` 15.9 records: it
#: dropped every head-tracking clip, nothing alerted, and it was found by a
#: person noticing an empty block. `sev_silent`/`sev_recovered` are that rule's
#: alarm -- a DESCRIBE rate of zero for three trigger intervals, never the emit
#: rate, "since a producer that emits nothing is indistinguishable from a quiet
#: room".
SEV_EVENT = "sev_event"
SEV_DROPPED = "sev_dropped"
SEV_SILENT = "sev_silent"
SEV_RECOVERED = "sev_recovered"

#: TASK 54 PART B. Two more SEV ledger events, and both are DROPS rather than
#: failures. `sev_held` is a clip that was never sent because Ryan had already
#: begun to speak; `sev_aborted` is a describe that WAS in flight and had its
#: socket shut down for the same reason. Results 54 A.3 is why they are named
#: apart from `sev_dropped`: an aborted `complete()` raises into the same
#: `except` as a real engine failure, so without a branch there every abort
#: would count `calls_failed` and reach the `tick_summary` fault surface as a
#: broken engine. An abort never counts `calls_failed` and never sets
#: `last_error`. Neither row is ever re-sent: Ryan's rule is that event loss
#: is acceptable, and a stale clip described a minute later is a worse row
#: than no row at all.
SEV_HELD = "sev_held"
SEV_ABORTED = "sev_aborted"

#: TASK 106 PART D.1. ONE ROW PER DESCRIBE, NOT ONE PER EVENT -- and the
#: distinction is the whole of results 106 B.2. `sev_event` is written only
#: when a describe survives the four filters, so 76 % of SEV's engine calls
#: left no row at all: the gateway ledger under-reported SEV's Tier A calls
#: **4.14x** and the engine's total Tier A call count **7.50x** over the
#: 21.7 h epoch of 2026-09-24/25 (results 106 A.1.1, B.2). `sev_call` is the
#: call's own record: what it cost, what class of answer came back, and --
#: the field the part exists for -- WHICH of the two conditions behind
#: `FILTER_NON_EVENT` fired.
#:
#: IT CARRIES CHARS AND NEVER THE SCENE TEXT, modelled key for key on
#: `perception/gist.py:GistStage._call_row`, whose docstring is the argument:
#: `ledger` is never pruned (`docs/contracts/store.md` rule 2), a perception
#: row is recall's corpus and `ledger_fts` indexes the whole `json`, and the
#: live descriptions are of Ryan in his own house. `raw_chars` and
#: `event_chars` are lengths; the sentence stays in `perception.log` and on
#: `state.room_now`.
SEV_CALL = "sev_call"

#: TASK 106 PART D.4. The RUNTIME pause's two ledger events, one per EDGE and
#: never per tick. `PERCEPTION_SEV` exists and is a START-TIME switch, so
#: using it costs a perception restart -- which resets every SEV counter, the
#: instrument a bench window is measured with, rebuilds the gallery and the
#: persons bookkeeping, and blinds the robot. These rows are the record that
#: a window was quiet DELIBERATELY: without them a reader differencing
#: `described` across a bench window cannot tell a pause from a dead
#: detector, which is `sev-detector.md` 15.9's silent death wearing a new
#: hat. `sev_paused` carries the CALLER's `why` and `for_s` and the deadline
#: they landed on (`pause.until_wall`); this module's own rationale for the
#: channel rides under `channel_why` and never under `why`, because a
#: constant standing in for a caller's intent is a field that looks like it
#: carries intent and does not (task 106 D.4, the 08:23:10.810Z drive).
#: `sev_resumed` carries how long the pause lasted and how many ticks it
#: swallowed.
SEV_PAUSED = "sev_paused"
SEV_RESUMED = "sev_resumed"


# =====================================================================
# TASK 237 -- A VOTE THAT LOSES SAYS BY HOW MUCH
# =====================================================================
#
# THE FAULT THESE KEYS CLOSE, with both citations as they read before the fix.
#
# `gallery.Gallery.match` built the best score per LABEL for EVERY candidate
# BEFORE the threshold filter -- its own comment said so, because `Match.gap`
# needs a runner-up that may itself be under the bar -- and then, when nothing
# cleared `MATCH_THRESHOLD` 0.4, ran `return None` and let the map go out of
# scope. `track.Track.vote` kept `last_match_score` only WHEN A LABEL WAS
# RETURNED. And the docstring immediately above that line is the sharpest part
# of it: "a `None` here means 'embedded, and the gallery did not name it',
# which is a real vote and the one unknown-stable counts". THE VOTE SURVIVED
# AND ONLY THE NUMBER WAS THROWN AWAY.
#
# So on 2026-10-19 the robot followed Ryan as an unrecognised person for
# 26 min 52 s with his bank intact, the gallery loaded and the room lit; every
# tick voted, every vote counted, and not one recorded how close the gallery
# came. Results 231's mechanism is open for want of exactly that number, and
# "how far below 0.4 was his face" has no answer in the record.
#
# ONE PREMISE OF BRIEF 237 DID NOT REPRODUCE AND IS CORRECTED HERE, because a
# reader of these keys will otherwise go looking for a surface that does not
# exist. The brief says "the only published trace of a vote is the ROSTER
# ROW's `match_score` and `match_gap` (`people.py:707-723`, `track.py:997`)".
# `track.py:997` is right. The roster row is NOT: `people.py:707-723` is
# `_resolution_evidence`, the DETAIL OF `person.identity_resolved`, and
# `match_score`/`match_gap` appear nowhere else in `perception/`, `brain/` or
# `mind/` -- they were bare string literals in that one function and were
# declared in neither `row_keys` module. `room.RoomStage._person` published no
# match score of any kind. That makes the fault WORSE than the brief states:
# the only surface carrying a vote's score was the event that fires when an
# identity RESOLVES, so a night in which the vote never resolved could not
# have carried a number even if `match` had published one.
#
# WHAT IS PUBLISHED, AND WHAT IS DELIBERATELY NOT.
#
# **NO LABEL AND NO KEY FOR THE LOSER. THIS IS A PRIVACY REQUIREMENT AND NOT
# A STYLE NOTE** (brief 237 step 1). A near miss against a named person is
# that person's name beside a stranger's face, on a row that goes to the
# ledger, the roster, the console and the prompt. The losing vote is published
# as a SCORE AND A MARGIN and nothing else: not the label, not the person key,
# not the pid, not a counter named after anybody, and not a log line. The
# WINNER's name and `id:` key ride on `identity` and `key` exactly as they
# always have.
#
# Where a person key is unavoidable it is published as the RUNG PREFIX only
# (`id:`, `anon:`, `tr:`) -- never the key, never the name.

#: The three match numbers, as ONE declaration used by every writer of them.
#:
#: Declared once and not per surface on purpose: `room.RoomStage._person` (the
#: roster row) and `people.PersonsStage._identity_edge_rows` (the ledger row)
#: write the same three quantities, and two constants with one value is the
#: fault this module exists to prevent one level up. `ROSTER_WRITES` below
#: therefore names these, rather than `ROSTER_MATCH_*` aliases of them.
#:
#: `match_score`   the WINNING top-K mean. Null on a losing vote, and null
#:                 until a frame with an embedding has voted. Spelled exactly
#:                 as `people._resolution_evidence` has spelled it since task
#:                 112 C.13, so one predicate finds both rows.
#: `match_best_below`
#:                 the best top-K mean that did NOT clear
#:                 `gallery.MATCH_THRESHOLD`. Null on a winning vote, and null
#:                 when the gallery held no bank it could score at all --
#:                 which is ABSENT and is not a zero. THIS IS THE NUMBER THE
#:                 NIGHT OF RESULTS 231 DID NOT HAVE.
#: `match_below_gap`
#:                 that loser's distance to the best score of a DIFFERENT
#:                 LABEL, mirroring `Match.gap` one rung down. **Null for a
#:                 one-label gallery, and null is not 0.0**: 0.0 is a dead
#:                 heat between two refused banks and null is a gallery that
#:                 holds one person. Neither is ever written for the other.
#:
#: AT MOST ONE OF THE FIRST TWO IS NON-NULL ON ANY ROW, which is what makes
#: them readable side by side. Both null means the track has not voted, or the
#: gallery had nothing to score.
MATCH_SCORE = "match_score"
MATCH_BEST_BELOW = "match_best_below"
MATCH_BELOW_GAP = "match_below_gap"

#: `person.identity_edge` -- ONE ROW PER IDENTITY EDGE PER TRACK, and never
#: one per frame. Written by `people.PersonsStage._identity_edge_rows` from
#: the transition list `TrackManager.update` has returned since task 35 and
#: which `people.py` DISCARDED until this task: the named-to-lost edge was
#: computed on the tick it happened, by the one object holding both labels,
#: and dropped. That is why results 231 could say Ryan was followed as `anon:`
#: for 26 min 52 s but not when the vote let go, or at what score.
#:
#: The two edges are `named_to_lost` and `lost_to_named`. A relabel (one name
#: to a DIFFERENT name) is neither and gets no row; it is already
#: `person.identity_resolved`'s event.
#:
#: NOT in `ROOM_EVENT_TYPES`: this is an instrument, and ROOM.md does not need
#: a line saying the matcher changed its mind about a stranger.
#:
#: NO LOSING LABEL AS A FIELD -- AND THE PRECISE VERSION OF THAT SENTENCE,
#: because the loose one is false. `was_label` is published as no field of
#: this row. The row's `key` is the ENTITY's own key, chosen by `entity_key`
#: from what the track can still CARRY, and during the identity linger
#: (`track.IDENTITY_LINGER_S`, 600 s) that is still `id:<name>` -- so a
#: named-to-lost row for a track that was Ryan is keyed `id:Ryan` with
#: `identity` null. That is the room model's own key for a row already
#: published under that name on the roster, in `entities` and on every sibling
#: person event; a row keyed any other way could not be joined to that
#: person's story.
#:
#: THE CASE THE PRIVACY RULE IS ABOUT IS THE OTHER ONE: a STRANGER whose face
#: nearly matches a named person. That track was never named, so it produces
#: no named-to-lost edge at all, and the score it nearly won with reaches only
#: `match_best_below` on its own `tr:`/`anon:` row, with no name near it.
PERSON_IDENTITY_EDGE = "person.identity_edge"
IDENTITY_EDGE_DIRECTION = "direction"
IDENTITY_EDGE_NAMED_TO_LOST = "named_to_lost"
IDENTITY_EDGE_LOST_TO_NAMED = "lost_to_named"
IDENTITY_EDGE_TRACK_ID = "track_id"
IDENTITY_EDGE_STATUS = "status"
IDENTITY_EDGE_WAS_STATUS = "was_status"

#: The closed vocabulary, declared so a reader can check a value it did not
#: expect and a producer cannot add a third word in silence -- the same reason
#: `MIGRATION_DIRECTIONS` is declared beside `MIGRATION_UP`.
IDENTITY_EDGE_DIRECTIONS: frozenset[str] = frozenset({
    IDENTITY_EDGE_NAMED_TO_LOST, IDENTITY_EDGE_LOST_TO_NAMED,
})

#: `person.bank_append` -- ONE ROW PER BANKING DECISION. THE ROW RESULTS 231
#: SECTION 4 NEEDED AND DID NOT HAVE.
#:
#: That note's measurement was a 12-vector bank whose `first_seen`
#: 2026-10-19T03:25:37Z and `last_seen` 03:48:56Z bracket the span Ryan sat in
#: front of the robot, under a `person_key` whose entity row is `merged_into`
#: ANOTHER NAMED PERSON -- and it could only be stated as a correlation,
#: because "gx10-1 has NOT read the path that chooses which bank a prototype
#: is appended to". That path is `persons.AnonLedger._assign_one`'s absorb
#: branch; it is the only one that appends to a durable bank; and it wrote
#: nothing at all. `absorbs` counted gate OPENINGS with no pid, no cosine and
#: no rung.
#:
#: Written by `people.PersonsStage._banked_rows`, which drains
#: `AnonLedger.banked` and joins each entry to the track holding that pid --
#: the same arrangement, for the same reason, as `_minted_rows`: the ledger
#: knows the cosine and must not know entity keys (rules 5: "the only thing
#: that crosses this module's boundary is a 512-d vector and a little crop
#: metadata"), and the stage is the one object holding the ledger, the tracker
#: and the gallery in one tick.
#:
#: NOT in `ROOM_EVENT_TYPES`: an instrument.
#:
#: `cos` is the LEDGER's own `best_cos` against this pid's bank -- the number
#: `ABSORB_MIN_COS` was compared with -- and NOT the gallery's vote score.
#: They are different matchers against different sets and publishing either
#: under the other's name would be the label-not-the-arithmetic fault.
#:
#: ONE ROW PER APPEND, NOT PER OPEN GATE, AND THE RATE IS WHY. `absorbs`
#: counts gate OPENINGS, which while a dwelling person is in frame is every
#: tick -- a fixture run of 140 ticks over 35 s measured 60, about 1.7 a
#: second, on the order of 28,800 ledger rows an hour of presence. The writer
#: is gated on `Person.absorb`'s own return instead, so a row exists only when
#: the bank really changed; the bank's shape rules (one prototype per bucket,
#: K = 12, replace the most redundant) refuse vectors the gate admitted, and
#: the DIFFERENCE between `absorbs` and the count of these rows is exactly the
#: number of shape refusals, so nothing is lost by not rowing them.
PERSON_BANK_APPEND = "person.bank_append"

#: THE RUNG AND NOTHING MORE (`people.key_prefix`): `id:`, `anon:` or `tr:`,
#: never the key and never the name. Null for a pid with no live track this
#: tick -- a bank appended for a track that died inside the tick's merges.
BANK_APPEND_RUNG = "rung"

#: WHETHER THE BANK IS MERGED INTO ANOTHER, REDUCED TO WHAT MAY BE PUBLISHED.
#: Results 231 section 4's finding is a bank under an `anon:` key that
#: `merged_into` a NAMED person; the NAME is the part that cannot go on a row
#: beside a face, so what is published is the RUNG of the survivor the key
#: resolves to, and null when the key resolves to itself (not merged).
#: `anon:` appending into a bank that resolves to an `id:` key is exactly the
#: shape of that night and reads off this one field.
BANK_APPEND_MERGED_RUNG = "merged_into_rung"

#: WHICH RESOLVER ANSWERED, AND IT IS NOT DECORATION. The pointer comes from
#: `Gallery.retired`, loaded from `entities.merged_into` on
#: `FaceStage.reload_gallery`'s 60 s refresh -- so a merge performed inside
#: the last minute reads as unmerged. Null here means NO gallery was reachable
#: at all, which is a different reading from `merged_into_rung` being null
#: because the key is live. Without this field those two absences are one.
BANK_APPEND_MERGED_RESOLVER = "merged_resolver"
BANK_RESOLVER_GALLERY = "gallery.retired@60s"

#: The track's status at the moment of the append, so a reader can tell a bank
#: grown while the person was RECOGNISED from one grown while the vote was
#: losing -- which is results 231 section 6b's discriminating question
#: ("whether a NEW bank is being opened under a merged `anon:` key while he is
#: recognised, or only while he is not") answered from the writer instead of
#: inferred from a census. Null for a pid with no live track.
BANK_APPEND_TRACK_STATUS = "track_status"

# ---------------------------------------------------------------------
# THE VOTE CENSUS ON `tick_summary`
# ---------------------------------------------------------------------
#
# These are NOT in `TICK_SUMMARY_WRITES`, for the same reason `YAW_DIST_KEYS`
# is not: they live one level down, at
# `tick_summary.stage_counters["persons.tracker"].<key>`, which is where
# `tick.PerceptionTick.stage_counters` puts any stage's `counters` dict. Flat
# integer counters take the designed route with NO edit in `tick.py` at all,
# and `stage_counters` collects SCALARS ONLY -- a nested `{"bands": {...}}`
# would be dropped, loudly but dropped.
#
# READ THEM WITH `json_each`, NEVER `json_extract`: the parent key is
# `persons.tracker`, with a LITERAL DOT, and `json_extract` parses that dot as
# nested objects and returns NULL for ever. The form that works is
#
#     SELECT j2.key, j2.value FROM ledger,
#            json_each(json_extract(json,'$.stage_counters')) AS j1,
#            json_each(j1.value) AS j2
#      WHERE j1.key = 'persons.tracker'
#
# THE BANDS, WITH THEIR EDGES STATED. `gallery.BELOW_BAND_EDGES` is
# `(0.2, 0.3, MATCH_THRESHOLD)` and the top edge is READ from the threshold
# rather than re-typed, so the census cannot drift off the refusal it
# describes. The lowest band is OPEN AT THE BOTTOM: a cosine between unit
# vectors runs to -1, so `lt_020` means `(-inf, 0.2)` and a face scoring -0.3
# against every bank lands in it. Nothing can land above the top edge, because
# a score at or over the threshold cleared the bar and is not a losing vote.
#
# THE PARTITION IS CLOSED AND BOTH HALVES ARE ASSERTED, not assumed:
#     votes == votes_cleared + votes_lost
#     votes_lost == votes_lost_no_candidate + sum of the three bands
# `tests/rules/test_perception_losing_vote.py` asserts both over a driven run.
# That is what makes a band of 0 mean "nothing landed there" rather than
# "something landed somewhere this table cannot name".
#
# CUMULATIVE FOR THE LIFE OF THE PROCESS, like every other stage counter on
# that row and unlike `window_s`/`ticks`/`faults` beside them. A RATE IS THE
# DELTA BETWEEN TWO SCRAPES OF ONE PROCESS. Brief 237 calls them "per-tick
# counts"; they are not, and this says so rather than leaving a reader to
# divide by the wrong denominator.
#
# ZERO IS NOT ABSENT AND THE DENOMINATOR TELLS THEM APART. `votes` 0 is a
# process that has embedded no face -- nobody in frame, or no camera -- and
# every band 0 under it says nothing whatever about the gallery. `votes` large
# with `votes_lost` 0 is a process that recognised everyone it saw.
#
# NO IDENTITY ON ANY OF THEM: counts over all tracks together, no label, no
# key, no pid, no per-person cosine.
VOTE_CENSUS_VOTES = "votes"
VOTE_CENSUS_CLEARED = "votes_cleared"
VOTE_CENSUS_LOST = "votes_lost"

#: A losing vote the gallery could not put a number on: it held no bank, or
#: every bank was unscorable. ABSENT, and deliberately NOT folded into
#: `lt_020` -- a box with `gallery.NO_ENROLMENT` would otherwise publish a
#: confident distribution of near misses it never measured.
VOTE_CENSUS_LOST_NO_CANDIDATE = "votes_lost_no_candidate"

#: `gallery.BELOW_BAND_NAMES`, each under the `votes_lost_` prefix the
#: siblings use. MIRRORED FROM `gallery.py` ON PURPOSE and held equal to it by
#: `tests/rules/test_perception_losing_vote.py`: the bands are defined where
#: the scores are born and declared here where the row is declared, which is
#: the reader-and-writer-share-the-constant rule across a module boundary that
#: has no third module to put it in -- the same arrangement as
#: `YAW_DIST_BUCKET_KEYS` against `track.YAW_BUCKET_NAMES`.
VOTE_CENSUS_BAND_KEYS: tuple[str, ...] = (
    "votes_lost_lt_020", "votes_lost_020_030", "votes_lost_030_040")

#: Every key the vote census contributes to
#: `tick_summary.stage_counters["persons.tracker"]`. Asserted against the real
#: `TrackManager.describe()["counters"]` by the same test, so a key renamed in
#: the writer fails here in both directions.
VOTE_CENSUS_KEYS: frozenset[str] = frozenset({
    VOTE_CENSUS_VOTES, VOTE_CENSUS_CLEARED, VOTE_CENSUS_LOST,
    VOTE_CENSUS_LOST_NO_CANDIDATE, *VOTE_CENSUS_BAND_KEYS,
})

# =====================================================================
# TASK 241 STEP 3 -- the faces stage's two instruments
# =====================================================================
#
# THE ABSENCE THESE TWO ROWS CLOSE, MEASURED (results 241 sections 3.1, 4.1).
# `FaceStage.counters()` has computed six numbers every tick since task 35 and
# `FaceStage.describe()` published no dict named `counters`, which is the one
# thing `tick.stage_counters()`' walk collects. So `frames_detected`,
# `detect_errors`, `faces_seen`, `faces_embedded`, `stale_ticks` and
# `gallery_reloads` reached **0 of 857,606** perception rows all-time, each
# zero against a 49,453-row positive control of the same query shape. For a
# zero-face tick on a fresh frame the stage wrote nothing that distinguished
# it from any other tick, and the only per-frame camera instrument in the tree
# (task 140's `camera_heal`) writes a row only on a decided heal and has
# written none, ever.
#
# WHAT THE TWO ROWS ARE. `faces.zero_face` is an EPISODE pair -- one row at the
# N-th consecutive zero-face fresh frame and one when faces return -- and
# `faces.embed_divergence` is one row per transition of "faces counted"
# against "faces embedded". Both are LATCHED: unlatched, the first would write
# ~14,500 rows a day in an empty room (9.41 fresh frames/s / 56) and the
# second would flap at the frame rate.
#
# BOTH ARE INSTRUMENTS AND NEITHER IS IN `ROOM_EVENT_TYPES`: ROOM.md does not
# need a line saying the detector saw nobody for six seconds.
#
# NO COORDINATES, which is brief 241's own constraint and section 14's rule.
# No bbox, no landmark, no bearing, no yaw, no frame bytes and no name. The
# published quantities are a COUNT, a DURATION, the frame's AGE, the frame's
# IDENTITY (`etag`/`seq`, already the basis of `FrameSlot.fresh`) and a
# `sha16` -- a sha256 prefix that identifies the bytes without carrying them.
#
# WRITTEN BY `perception/faces_instruments.py`, called from
# `perception/faces_stage.py`'s two stages. Declared in BOTH key modules in
# the landing commit, so `test_the_two_keys_modules_agree` is what notices if
# one half ever drifts.

#: `ledger.writer` for both rows. `ledger.source` is `perception`, as for
#: every other writer whose name starts that way.
FACES_WRITER = "perception.faces"

#: The episode event, BOTH EDGES UNDER ONE NAME, so "every zero-face episode
#: this week" is one `$.event` predicate and one index scan rather than two --
#: the same choice `PERSON_IDENTITY_EDGE` made over two event names.
FACES_ZERO_FACE = "faces.zero_face"

#: One row per transition of the counted-against-embedded pair.
FACES_EMBED_DIVERGENCE = "faces.embed_divergence"

#: WHICH EDGE THIS ROW IS, shared by both events. A closed vocabulary,
#: declared for the reason `IDENTITY_EDGE_DIRECTIONS` is: a reader can check a
#: value it did not expect, and a producer cannot add a third word in silence.
FACES_EDGE = "edge"
FACES_EDGE_OPEN = "open"
FACES_EDGE_CLOSE = "close"
FACES_EDGES: frozenset[str] = frozenset({FACES_EDGE_OPEN, FACES_EDGE_CLOSE})

#: How long the episode had been running when this row was written, in
#: seconds off the tick's own monotonic clock. **This is the field brief 241's
#: amendment asks for**: the 60 s `tick_summary` grid bounds the 2026-10-20
#: instance only between 8.1 s and 60 s, and the closing row resolves it to
#: milliseconds. The episode's START is `ledger.ts` minus this; there is
#: deliberately no second timestamp on the row.
FACES_EPISODE_S = "episode_s"

#: THE FRAME'S IDENTITY, shared by both rows so one can be joined to the
#: other. Not a new quantity: `FrameSlot.fresh` is "a new ETag arrived and was
#: decoded THIS tick" (`perception/src/perception/ingest_head.py`'s
#: `HeadIngest.last_etag`), so the ETag is already what the
#: pipeline means by a distinct frame.
FACES_ETAG = "etag"
FACES_SEQ = "seq"

# ---- `faces.zero_face` -------------------------------------------------

#: Consecutive zero-face FRESH frames at the moment of the row: exactly
#: `threshold` on the opening row, the episode's final count on the closing
#: one.
FACES_ZERO_FRAMES = "frames"

#: `N` AS THE ROW SAW IT, published beside the count so a reader of a row from
#: a past deploy is not comparing it against today's constant. The constant
#: and its whole derivation are `faces_instruments.N_ZERO_FACE_FRAMES`.
FACES_ZERO_THRESHOLD = "threshold"

#: The Pi's own `X-Frame-Age-Ms` for this frame -- a duration with both ends on
#: the Pi's clock, so reading it crosses no clock domain. **NULL, NEVER 0,
#: against an app that serves no such header** (results 31 C.5.2: six headers,
#: none a clock): 0 ms would read as a frame captured this instant, which is
#: the opposite of the fault this row is for.
FACES_ZERO_FRAME_AGE_MS = "frame_age_ms"

#: `FrameSlot.age_s` -- seconds since the last FRESH frame, which on a fresh
#: tick is about one tick. Its being near zero is the row's own evidence that
#: the feed was healthy while the faces were absent, which is the whole
#: sentence results 241 had to assemble from a different instrument.
FACES_ZERO_AGE_S = "age_s"

#: sha256 of the JPEG, first 16 hex characters -- the same spelling and width
#: `brain/body/camera_heal.py` uses, so a row from here and a
#: `/health.body.camera_heal` reading of the same frame compare directly.
#: Computed AT THE ROW SITE from `Frame.payload`, once per row and never per
#: tick; `Frame.as_dict()` still omits the payload. NULL means the bytes were
#: not available to hash, which is a different reading from a sha that repeats.
FACES_ZERO_SHA16 = "sha16"

#: `Frame.bytes_len`, so "an empty face list from a real 235 KB JPEG" is one
#: row and not an inference.
FACES_ZERO_BYTES = "bytes"

#: Ticks inside this episode that brought NO new frame, and detects that threw
#: or produced no image. Neither advances the frame counter and neither resets
#: it -- neither is an observation of zero faces on a live frame -- so they are
#: counted instead, and a reader can tell a stall under a 9.4 Hz feed from one
#: where the feed went away in the middle.
FACES_ZERO_STALE_TICKS = "stale_ticks"
FACES_ZERO_DETECT_ERRORS = "detect_errors"

#: Every key the episode row carries. Asserted EQUAL to a row built by calling
#: the real writer, in `tests/rules/test_perception_faces_instruments.py`.
FACES_ZERO_WRITES: frozenset[str] = frozenset({
    EVENT, FACES_EDGE, FACES_ZERO_FRAMES, FACES_ZERO_THRESHOLD,
    FACES_EPISODE_S, FACES_ZERO_STALE_TICKS, FACES_ZERO_DETECT_ERRORS,
    FACES_ZERO_FRAME_AGE_MS, FACES_ZERO_AGE_S, FACES_ETAG, FACES_SEQ,
    FACES_ZERO_SHA16, FACES_ZERO_BYTES,
})

# ---- `faces.embed_divergence` ------------------------------------------

#: Ticks in this divergence episode, including the one that closed it.
FACES_DIV_TICKS = "ticks"

#: THIS TICK's detections against THIS TICK's embeddings, and their
#: difference. The per-tick pair and not the cumulative one, because the
#: cumulative pair cannot say that a divergence is happening NOW.
FACES_DIV_SEEN_TICK = "faces_seen_tick"
FACES_DIV_EMBEDDED_TICK = "faces_embedded_tick"
FACES_DIV_UNEMBEDDED = "unembedded"

#: WHY, from a closed set of four, and the set is the whole of why this row
#: exists. The vote census (`votes_seen`, `votes_cleared`, `votes_lost`, the
#: three bands, `votes_lost_no_candidate`) sits inside
#: `if det.embedding is not None:` at `track.py:1676-1714`, and the `else` for
#: the other case is a COMMENT with no statement under it (`track.py:1715`,
#: 'rules 2, "Inline embed failure" -- no vote at all, not a None.'). So a
#: detection that reaches the tracker with no embedding increments nothing,
#: anywhere; these four words are the first record of which way it failed.
#: NULL on a closing row, where nothing diverged.
FACES_DIV_WHY = "why"

#: roll or yaw past `MAX_EYE_ROLL_DEG` / `MAX_YAW_RATIO`, so the face keeps its
#: track and casts no vote (`faces_stage.identify_stage`'s `continue`). The
#: brief's "milder form" and the shape of the 01:26Z instance: two pid-less
#: `tr:` tracks on the roster with `votes` up 1 in 60 s.
FACES_DIV_WHY_NOT_IDENTIFIABLE = "not_identifiable"
#: no host BGR frame to warp a tile out of, so nothing could be embedded.
FACES_DIV_WHY_NO_FRAME = "no_frame"
#: the embed or the match raised, and the stage swallowed it per tick.
FACES_DIV_WHY_EMBED_ERROR = "embed_error"
#: the stage was built with no embedder at all (`embed=False`), which is a
#: build and not a fault -- and is published rather than hidden, because a run
#: that cannot embed must not look like a run that chose not to.
FACES_DIV_WHY_NO_EMBEDDER = "no_embedder"

FACES_DIV_WHYS: frozenset[str] = frozenset({
    FACES_DIV_WHY_NOT_IDENTIFIABLE, FACES_DIV_WHY_NO_FRAME,
    FACES_DIV_WHY_EMBED_ERROR, FACES_DIV_WHY_NO_EMBEDDER,
})

#: The cumulative pair, process-lifetime, and **the same spelling as the two
#: counters on `stage_counters.faces`** -- one name for one number, so a
#: reader joining this row to the minute sampler is comparing the same
#: quantity and not two near relatives. `faces_seen` against `faces_embedded`
#: diverging IS brief 241's second instrument, and these are its two halves.
FACES_DIV_SEEN_TOTAL = "faces_seen"
FACES_DIV_EMBEDDED_TOTAL = "faces_embedded"

#: Every key the divergence row carries. Asserted EQUAL to a row built by
#: calling the real writer, in the same test file as `FACES_ZERO_WRITES`.
FACES_DIV_WRITES: frozenset[str] = frozenset({
    EVENT, FACES_EDGE, FACES_DIV_TICKS, FACES_DIV_SEEN_TICK,
    FACES_DIV_EMBEDDED_TICK, FACES_DIV_UNEMBEDDED, FACES_DIV_WHY,
    FACES_DIV_SEEN_TOTAL, FACES_DIV_EMBEDDED_TOTAL, FACES_EPISODE_S,
    FACES_ETAG, FACES_SEQ,
})

#: THE SIX COUNTERS THE WALK COULD NOT SEE, now that `FaceStage.describe()`
#: publishes a dict named `counters`, plus the seven the instruments add.
#: Declared here because the brain's `/api/health` lifts stage counters off
#: this row by name (`brain/console/health.py` does it for
#: `stage_counters.objects.re_mints`) and a counter name is a spelling two
#: modules share. Asserted against the real `FaceStage.counters()` in
#: `tests/rules/test_perception_faces_instruments.py`.
FACES_COUNTER_KEYS: frozenset[str] = frozenset({
    "frames_detected", "detect_errors", "faces_seen", "faces_embedded",
    "stale_ticks", "gallery_reloads",
    "zero_face_streak", "zero_face_episodes", "zero_face_frames",
    "embed_divergences", "faces_unembedded",
    "instrument_rows", "instrument_rows_lost",
})

#: The stage path those counters land at on `tick_summary`. `_stage_path`
#: turns `FaceStage` into `faces`, and it has NO DOT in it on purpose: a stage
#: path containing a literal dot is unreachable by
#: `json_extract('$.stage_counters.faces.x')` for ever, which is the trap
#: `persons.tracker` already pays and task 151 recorded.
FACES_STAGE_PATH = "faces"


#: Every event name above. The lint forbids any of these as a bare string in a
#: registered file: an event name is the one key both sides key on, it is
#: unique in the tree, and a typo in one is a query that returns nothing.
PERCEPTION_EVENTS: frozenset[str] = frozenset({
    TICK_STARTED, TICK_SUMMARY, TICK_STOPPED, STORE_UPGRADED,
    CAMERA_FAULT, CAMERA_RECOVERED, HEAD_FETCH_RECOVERED,
    APP_RESTART_REQUESTED, APP_RESTART_SUPPRESSED,
    # BRIEF 275. The ladder's row and the hand tool's row. Being here puts
    # them in `LINTED_EVENTS`, which is what forbids the bare string in a
    # registered file -- and with `camera_recovered` one suffix away from
    # `camera_recovery`, a bare string is exactly how the wrong one gets
    # typed.
    CAMERA_RECOVERY, CAMERA_WAYBACK,
    WAKE, RETIRED_WRITE_SUMMARY,
    PERSON_ENTER, PERSON_LEAVE, PERSON_REAPPEAR, PERSON_IDENTITY_RESOLVED,
    PERSON_ATTENTIVE_FLIP,
    # TASK 237. Both are instruments and neither is in
    # `ROOM_EVENT_TYPES`; being here puts them in `LINTED_EVENTS`,
    # which is what forbids the bare string in a registered file.
    PERSON_IDENTITY_EDGE, PERSON_BANK_APPEND,
    # TASK 241. Both are instruments and neither is in
    # `ROOM_EVENT_TYPES`; being here puts them in `LINTED_EVENTS`, which
    # is what forbids the bare string in a registered file.
    FACES_ZERO_FACE, FACES_EMBED_DIVERGENCE,
    OBJECT_ENTER, OBJECT_LEAVE, OBJECTS_REHYDRATED, OBJECT_RE_MINT,
    OBJECT_RENAME,
    STAGE_BLIND,
    SCENE_LIGHTING_CHANGE,
    SEV_EVENT, SEV_DROPPED, SEV_SILENT, SEV_RECOVERED,
    SEV_HELD, SEV_ABORTED, SEV_CALL, SEV_PAUSED, SEV_RESUMED,
})


# =====================================================================
# TASK 54 PART B.1 -- the speech-onset channel
# =====================================================================

#: THE CHANNEL. The brain's voice gateway writes this one file; perception's
#: SEV stage reads it. A small JSON object on tmpfs under
#: `$XDG_RUNTIME_DIR/hexapod/`, rewritten whole by `write temp + os.replace`,
#: so a reader never sees a half-written object, never blocks on a writer,
#: and never needs the writer to be alive.
#:
#: WHY IT EXISTS AT ALL. Results 54 A.1: no onset stamp of any kind exists
#: anywhere on this box. Every `speech_start` landmark in the gateway is on
#: the VAD's AUDIO clock (`vad.py:262`), which means nothing off-process, and
#: `marks.MARK_NAMES` begins at `speech_end`, so the turn chain was never
#: given an onset. This file is the first wall-clock onset the system has
#: had, and both of its stamps are taken at the moment rather than
#: reconstructed.
#:
#: WHY A FILE AND NOT THE STORE SOCKET. The read has to be zero round trip:
#: it happens on SEV's worker thread immediately before a POST, where a
#: request/reply to `store.sock` would put a second consumer on a socket
#: `sev._queue_row` already documents as "one socket with no lock and a
#: strict request/reply pairing". An `open`/`read`/`close` of ~400 bytes of
#: tmpfs takes no lock the brain holds and cannot be queued behind another
#: client. The measured cost is in results 54 Part B.
#:
#: WHY THE KEYS ARE HERE. The writer is `brain` and the reader is
#: `perception`, which may not import each other, so this block is written
#: twice and `tests/rules/test_row_keys.py` holds the two copies equal --
#: CLAUDE.md's rule that a reader and a writer share the key as one constant,
#: never as two strings. Task 54's rules name it again in its own words.
ONSET_FILENAME = "speech-onset.json"

#: The object's schema. A reader that does not recognise the number reads NOT
#: BUSY, for the reason under `ONSET_BUSY`.
ONSET_VERSION = "version"
ONSET_SCHEMA = 1

#: True from the first voiced frame that opened the VAD until the run that
#: turn produced reaches a terminal state (`RunState.FINAL`, `states.py:26`,
#: in `TERMINAL` at `states.py:47`), or until `ONSET_DEADLINE_WALL` passes,
#: whichever comes first.
#:
#: THE ASYMMETRY, AND IT IS THE WHOLE SAFETY ARGUMENT. Busy is a claim; not
#: busy is the absence of one. A missing file, an unreadable one, an
#: unparseable one, an unknown schema, a deadline already past, or a stale
#: file whose writer PID is gone ALL READ NOT BUSY. Nothing anywhere
#: manufactures busy out of ignorance. The two failures are not the same
#: size: failing open costs one describe landing inside one of Ryan's
#: sentences -- the symptom this task exists to make rarer, and one the
#: existing `gist.SpeechProbe` gate still catches for any turn older than
#: ~2.6 s (results 52 Part D stage 1) -- while failing closed would park SEV
#: silent for ever, which is `sev-detector.md` 15.9's silent death, the one
#: that "was found by a person noticing an empty block".
#:
#: This is the OPPOSITE direction to `gist.SpeechProbe`'s "unknown is not
#: quiet" (`gist.py:273-279`) and the difference is deliberate: that probe's
#: unknown is a store socket that will not answer, which usually means the
#: brain is not running at all; this one's unknown is a file that is simply
#: not there, which is the NORMAL state of a box where the behaviour is
#: switched off or the gateway has not yet heard a first turn.
ONSET_BUSY = "busy"

#: The wall clock at the FIRST VOICED FRAME of the run that opened the VAD --
#: the stamp `vad.py:274` discards today. There is a 96 ms floor between this
#: and `ONSET_OPEN_WALL`, and results 54 A.1 is explicit that the floor is
#: ARITHMETIC and not a measurement: `min_speech_samples` is 1,600
#: (`vad.py:208`) and `_speech_run` advances 512 at a time (`vad.py:276-277`),
#: so only the fourth consecutive voiced window can open the VAD. Part D
#: measures the wall gap for the first time, which is the reason both stamps
#: are real wall clock taken at the moment.
#:
#: WHAT IT STOPS ON. The instant the VAD SCORED that window, not the instant
#: the frame arrived off the socket: results 54 A.1 records that PCM reaches
#: the gateway at `session.py:1244` and the VAD is not fed until
#: `session.py:1291`, with `await self.stt.push(data)` in between. Both stamps
#: are taken at the same point of the same loop, so the GAP is consistent and
#: the ingest latency cancels out of it; the socket-to-VAD span itself is not
#: in either stamp and has never been measured.
ONSET_FIRST_VOICED_WALL = "first_voiced_wall"

#: The wall clock at `vad.py:278`, where `_triggered` is set. Results 54 A.1
#: establishes that line as the onset's true birthplace: the same synchronous
#: call stack as `turn_end.py:381` with no await between them, microseconds
#: earlier, so the later tap buys nothing and loses the distinction.
ONSET_OPEN_WALL = "open_wall"

#: When this object was written, and by which process. Together they are the
#: staleness test, and it is asymmetric like everything else here: a file
#: older than the reader's stale window whose PID is gone reads NOT BUSY,
#: never busy.
ONSET_WRITTEN_WALL = "written_wall"
ONSET_PID = "pid"

#: THE MANDATORY CEILING, as a wall-clock instant rather than a duration, so
#: that it is enforced entirely on the READ side and needs no timer and no
#: live writer. Past this instant the state reads not busy whatever `busy`
#: says.
#:
#: It is mandatory because the mic session never learns its turn's `run_id`
#: (results 54 A.2: `run_id` is NULL on all 2,897 mic-socket `turn_marks`
#: rows) and because a turn can end with NO RUN AT ALL -- `turn_null_run`,
#: `marks.py:318-321`. Without the ceiling that case parks the state busy for
#: ever and silences SEV for ever, which is the fail-closed direction this
#: whole module refuses.
ONSET_DEADLINE_WALL = "deadline_wall"

#: One per onset, monotonic within a writer process, so a `sev_held` or
#: `sev_aborted` row can be joined to the onset that caused it and two rows
#: from one onset can be told from two onsets.
ONSET_SEQ = "seq"

#: The voice session that heard the onset, and the run bound to it. The run
#: is null until that turn's first `runs` row lands, and null for ever on a
#: turn that ends with no run -- which is the ceiling's case.
ONSET_SESSION_ID = "session_id"
ONSET_RUN_ID = "run_id"

#: Why the state last changed. Exactly one of the four below.
ONSET_REASON = "reason"
#: The VAD opened: `busy` went true.
ONSET_REASON_SPEECH = "speech"
#: The bound run reached a terminal state: `busy` went false.
ONSET_REASON_RUN_TERMINAL = "run_terminal"
#: The ceiling passed with no terminal run: `busy` went false.
ONSET_REASON_CEILING = "ceiling"

#: The turn's first token: the run's STREAMING row, which `engine.py` appends
#: the moment `ttft_ms` is set. It is `first_delta` by another name, and it is
#: the END POINT B.6 makes configurable -- see `ONSET_REASON_RUN_TERMINAL`.
ONSET_REASON_FIRST_DELTA = "first_delta"
#: The writer wrote its opening not-busy object. A fresh gateway process with
#: no turn yet reads not busy through this row rather than through a missing
#: file, so "the writer is up and quiet" and "there is no writer" are two
#: readings and not one.
ONSET_REASON_START = "writer_start"

#: BRIEF 600: THE REPLY HOLD, published beside the onset for the scene gist
#: in perception's process. The run ids whose reply is certain
#: (`SpeechHold.reply_coming`, raised by `RunEngine._reply_coming` from the
#: run's start to its reply's last audio), sorted; `[]` when none is. It is
#: NOT `ONSET_BUSY` and moves nothing a reader of `busy` acts on: SEV still
#: reads his onset alone.
ONSET_REPLY_COMING = "reply_coming"
#: The hold's own leak bound, as an instant: the oldest coming reply's rise
#: plus `scheduler.hold.HOLD_MAX_S`, `None` when nothing is coming. Past it a
#: reader takes the reply hold as leaked (the brain's `reply_held` drops it at
#: the same comparison), the onset's `ONSET_DEADLINE_WALL` rule.
ONSET_REPLY_DEADLINE_WALL = "reply_deadline_wall"
#: BRIEF 897 (b): THE ADDRESSING GATE'S RULING ON THE ONSET UNDER WAY, published
#: beside it (`OnsetWriter.note_overheard`): true once the utterance this onset
#: began was stored as overheard. `ONSET_BUSY` is unchanged by it (SEV still
#: reads any voice); the gist reads a ruled onset as nobody's turn, so a call
#: aborted at that onset is made again at once. A new onset is a new ruling.
ONSET_OVERHEARD = "overheard"

#: Every key of the object, for the round-trip test and for a reader that
#: wants to check it has them all.
ONSET_KEYS: frozenset[str] = frozenset({
    ONSET_VERSION, ONSET_BUSY, ONSET_FIRST_VOICED_WALL, ONSET_OPEN_WALL,
    ONSET_WRITTEN_WALL, ONSET_PID, ONSET_DEADLINE_WALL, ONSET_SEQ,
    ONSET_SESSION_ID, ONSET_RUN_ID, ONSET_REASON, ONSET_REPLY_COMING,
    ONSET_REPLY_DEADLINE_WALL, ONSET_OVERHEARD,
})


# =====================================================================
# `state.voice.speaking` -- TASK 75 PART B.2: THE ROBOT'S OWN SPEECH,
# PUBLISHED SO A SECOND PROCESS CAN SEE IT
# =====================================================================

#: WHY THIS EXISTS. `gist.SpeechProbe`'s third leg asked "has this reply's
#: audio ended?" of `turns.speech_outcome`, and that column is not the speech
#: pipeline's state -- it is an ANNOTATION ON A TURN, written by
#: `mind_loop/speech_outcome.py`. On the live driven path the first PCM chunk
#: of a reply arrives 0.41 to 0.59 s AFTER the run's terminal (measured on the
#: eight calls of task 75 Part A), so `driven.RunObserver.on_frame`'s terminal
#: branch finds `audio_open` False, calls `RECORDER.note_run_end`, and writes
#: `speech_outcome = 'silent'` on a reply that has not made a sound yet. The
#: column is non-NULL for the whole of the audio that follows -- until
#: `audio.end` overwrites it with `spoken` -- and the probe read that as
#: "already spoken" and let a 3.9 s Tier B call start inside the reply. Eight
#: times between 2026-09-14 and 2026-09-21; `bench/75/gx10-1/` has the queries.
#:
#: So the signal is the SPEECH PIPELINE'S OWN, and never `turns`: the voice
#: session publishes `VoiceSession._speech_pending()` -- "is any of this
#: reply's speech still anywhere in the pipeline", `session.py:1209`, the one
#: predicate `_maybe_finish_turn` itself turns on -- as one `state` row.
#:
#: WHY THE KEYS ARE HERE. The writer is `brain` and the reader is
#: `perception`, which may not import each other, so this block is written
#: twice and `tests/rules/test_row_keys.py` holds the two copies equal.
SPEAKING_STATE_KEY = "voice.speaking"

#: The row's schema. A reader that does not recognise the number reads NOT
#: BUSY -- see `SPEAKING_BUSY`.
SPEAKING_VERSION = "version"
SPEAKING_SCHEMA = 1

#: True from the first clause handed to the TTS worker (`session.py:_enqueue`)
#: until the reply has drained out of the pipeline -- no clause task in
#: flight, no queued text, no held PCM (`_speech_pending`) -- or the reply is
#: cancelled, or the socket closes, or `SPEAKING_DEADLINE_WALL` passes.
#:
#: THE ASYMMETRY, AND IT IS THE OPPOSITE OF `ONSET_BUSY`'S. Here BUSY is the
#: claim that costs nothing to honour (one 60 s gist slot, which is skipped
#: and never retried) and NOT BUSY is the claim that costs the robot's mouth.
#: But the row is still only ever a claim about a LIVE gateway: a missing row,
#: an unknown schema, a row whose deadline has passed or whose writer PID is
#: gone all read NOT BUSY, because a box with no brain on it has nothing for
#: the gist to take the mouth from, and a row that could park the gist for
#: ever is the one failure this channel must not have. A store read that
#: RAISES is unchanged and still reads busy (`gist.REASON_UNREADABLE`): that
#: is a socket that will not answer, not an absent claim.
SPEAKING_BUSY = "busy"

#: Which edge wrote this row. One of the four `SPEAKING_REASON_*` below, so a
#: reader of one row can tell a drained reply from a cancelled one.
SPEAKING_REASON = "reason"
SPEAKING_REASON_ENQUEUE = "clause_enqueued"
SPEAKING_REASON_DRAINED = "reply_drained"
SPEAKING_REASON_CANCELLED = "reply_cancelled"
SPEAKING_REASON_CLOSED = "socket_closed"

#: Monotonically increasing per writer, so two reads can be told apart even
#: when they carry the same `busy`.
SPEAKING_SEQ = "seq"

#: The writing process, and when it wrote. Together they are the staleness
#: test, asymmetric like everything else here: it can only ever turn busy
#: into not busy.
SPEAKING_PID = "pid"
SPEAKING_WRITTEN_WALL = "written_wall"

#: THE MANDATORY CEILING, as a wall-clock instant, so it is enforced entirely
#: on the READ side and needs no timer and no live writer. Past this instant
#: the row reads not busy whatever `busy` says. It exists because a gateway
#: killed mid-reply never writes its falling edge, and a row that stays busy
#: for ever would silence the scene gist for ever -- `gist.py`'s own words,
#: "there is deliberately no starvation floor".
SPEAKING_DEADLINE_WALL = "deadline_wall"

#: The session and the run whose speech this is, for the `gist_skipped` row.
#: NO SESSION IS EXEMPT -- `gist.SpeechProbe`'s header says why -- so these
#: are recorded and never filtered on.
SPEAKING_SESSION_ID = "session_id"
SPEAKING_RUN_ID = "run_id"

SPEAKING_KEYS: frozenset[str] = frozenset({
    SPEAKING_VERSION, SPEAKING_BUSY, SPEAKING_REASON, SPEAKING_SEQ,
    SPEAKING_PID, SPEAKING_WRITTEN_WALL, SPEAKING_DEADLINE_WALL,
    SPEAKING_SESSION_ID, SPEAKING_RUN_ID,
})


# =====================================================================
# `played_ms_pi` -- TASK 135 PART B: WHAT REACHED THE ROOM
# =====================================================================

#: HOW LONG THE PI'S SPEAKER ACTUALLY PLAYED, in milliseconds, from the body's
#: own `played_s` on `speaker_report` (body 0.8.7, task 134 item 3,
#: `body/src/body/frames.py:543`). It is on the brain's `run_aborted` row.
#:
#: IT WAS ON `turn_marks` TOO UNTIL 2026-10-03. That row is written when the
#: gateway stops sending and the `speaker_report` lands 1.5 to 2.0 s later,
#: once the device has drained, so the key was non-null on 0 of 12 rows since
#: the 04:42:22Z restart and structurally could not be otherwise. The
#: `run_aborted` half is kept because its ordering genuinely differs, and is
#: UNMEASURED: 0 such rows carry the key, all-time. `brain/row_keys.py`'s copy
#: of this comment carries the stamps.
#:
#: WHY IT IS DECLARED IN THIS MODULE, WHICH HAS NO READER FOR IT TODAY.
#: `brain/row_keys.py` and this file are deliberate duplicates held equal by
#: `tests/rules/test_row_keys.py::test_the_two_keys_modules_agree`, and task
#: 132 is why the pair is written in one commit: a key added to one module
#: alone was **8 anchored FAILED** in a file the change never touched, with
#: lint and the change's own tests green throughout, visible only to the whole
#: tree. So the declaration lands on both sides at once, and the one that has
#: no consumer yet says so rather than leaving its absence to be discovered by
#: the next key.
#:
#: **`None`, NEVER `0`.** A run with no `speaker_report` has not been
#: measured; `0` would say nothing reached the room. Results 118 8.5 published
#: a 0 against 0.32 s of speech Ryan had heard, the figure having been built
#: from `cleared_samples` -- a DISCARD counter -- subtracted from the
#: synthesis length. `brain/turn/played.py` names the cases that legitimately
#: read `None`.
PLAYED_MS_PI = "played_ms_pi"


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

# ---- `room_now.gist` -- `gist.GistStage.fold` ------------------------
#
# The fold's OWN keys, which had no census until task 132 added two to it. They
# were five literals in `gist.py` and one prose list in
# `brain/context/blocks.py:401` ("{text, ts, age_s, tier, etag}"), which is the
# shape a reader checks a comment against and not a constant -- and the comment
# was about to be wrong.

#: The SENTENCE, and nothing but it: task 132's two structured lines are parsed
#: off before this is set (`gist.parse_structured`), because
#: `brain/context/blocks._gist_line` renders this key straight to the model.
GIST_TEXT = "text"
GIST_TS = "ts"
GIST_AGE_S = "age_s"
GIST_TIER = "tier"
GIST_ETAG = "etag"
#: TASK 132 B2. The CONFIRMED activity (two consecutive gists agreeing), always
#: one of `gist.ACTIVITIES`, and the last good gist's interruptibility in
#: [0, 1] or `None`. Siblings of `text` and never inside it.
GIST_ACTIVITY = "activity"
GIST_INTERRUPTIBLE = "interruptible"
#: TASK 133 PART B. The closed person count from the SAME frame `ts` dates, a
#: sibling of `text` and never inside it. `None` -- or absent, on every row
#: written before this task -- is NO READING, and a reader must treat it as
#: such: not as zero, not as one. It is what
#: `brain/mind_loop/presence.name_ask_allowed` compares against the room
#: model's identified people before the dwell wake may ask anybody their name,
#: and the whole rule fails closed on it.
GIST_PEOPLE_IN_FRAME = "people_in_frame"

GIST_FOLD_KEYS: frozenset[str] = frozenset({
    GIST_TEXT, GIST_TS, GIST_AGE_S, GIST_TIER, GIST_ETAG,
    GIST_ACTIVITY, GIST_INTERRUPTIBLE, GIST_PEOPLE_IN_FRAME,
})
#: TASK 42 PART B, AND IT IS THE GIST'S SIBLING, NOT ITS RIVAL. The scene
#: gist is what the room LOOKS like once a minute; this is what is HAPPENING in
#: it, folded from `sev.SevStage.fold()` the same way and withheld the same way
#: when it is older than the detector's own liveness bound. `None` whenever the
#: stage is not attached or has not described, exactly as `gist` is.
ROOM_DOING = "doing"
ROOM_OBJECTS = "objects"
ROOM_WRITER = "writer"
#: BRIEF 414 (2): the phantom candidates -- anon ids NOT minted because every
#: person in frame was already identified (`persons.AnonLedger.
#: anon_suppressed_record`: n, ticks, by_key, last). Read by the brain's
#: `/health.perception.anon_suppressed`.
ROOM_ANON_SUPPRESSED = "anon_suppressed"
#: BRIEF 702b (d): the one alias table, label spelling (every alias -> its
#: confirmed name: the fixed entries and the detector list's joins), for the
#: room line (`brain/context/blocks.py`) and the look-at route
#: (`brain/console/perception_views.py:object_bearing`).
ROOM_OBJECT_ALIASES = "object_aliases"
#: BRIEF 702f revision (B)(i): the detector list's kind relations, label
#: spelling, `[specific, general]` pairs (a relation, never an alias): a thing
#: whose name is a kind of, or the general of, a name already held is not new
#: (`mind/labels.former_names`, 702c's held-before read).
ROOM_OBJECT_RELATIONS = "object_relations"

ROOM_NOW_WRITES: frozenset[str] = frozenset({
    ROOM_TS, ROOM_CAMERA_OK, ROOM_PEOPLE, ROOM_UNKNOWNS, ROOM_LAST_PRESENT_TS,
    ROOM_GAZE, ROOM_NAMES, ROOM_CAMERA_DARK_S, ROOM_CAMERA, ROOM_CAMERA_FROZEN_S,
    ROOM_FRAME_AGE_S, ROOM_LAST_FRAME_TS, ROOM_N_PRESENT, ROOM_IDENTITY_STATES,
    ROOM_ROSTER, ROOM_ROSTER_FRAME, ROOM_EVENTS, ROOM_LIGHTING, ROOM_GIST,
    ROOM_OBJECTS, ROOM_WRITER, ROOM_DOING, ROOM_ANON_SUPPRESSED,
    ROOM_OBJECT_ALIASES, ROOM_OBJECT_RELATIONS,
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
    ROOM_LIGHTING, ROOM_GIST, ROOM_OBJECTS, ROOM_DOING, ROOM_ANON_SUPPRESSED,
    ROOM_OBJECT_ALIASES, ROOM_OBJECT_RELATIONS,
})


# ---- `room_now.roster[]` -- `room.RoomStage._person` -----------------

ROSTER_KEY = "key"
ROSTER_IDENTITY = "identity"
ROSTER_PID = "pid"
ROSTER_STATUS = "status"

#: TASK 133 PART B: a roster `status` VALUE, mirrored here because the brain now
#: decides something on it. `perception.track.STATUS_UNKNOWN_STABLE` is the
#: writer; `tests/rules/test_row_keys.py` pins the three spellings equal, and
#: `brain/mind_loop/presence.CONFIRM_ASKABLE_STATUS` is the one reader. It means
#: the embedder has looked at this face and cannot match it to the bank -- a
#: SETTLED stranger, as opposed to `identifying` (the bank is still being
#: consulted, so a migration may be pending) or `known`/`uncertain` (a face that
#: has or had a name). Read as an allowlist of one, never as a denylist.
ROSTER_STATUS_UNKNOWN_STABLE = "unknown_stable"
ROSTER_ATTENTIVE = "attentive"
ROSTER_LAST_SEEN = "last_seen"
ROSTER_LAST_SEEN_AGE_S = "last_seen_age_s"
#: TASK 35 PART B.4, AND ONE OF THIS PART'S THREE REGRESSION TESTS. The replay's
#: rules R2 and R4 read `present_duration_s` here for two tasks. Every row came
#: back None, R2's delay list was empty, and it printed "delay from first
#: sighting [] s, all >= 3.0 s" and was reported as a pass twice
#: (`replay.RunObserver.__call__`'s roster projection -- `replay.py:576-595`,
#: which now carries the whole fault record in its own comment). The key the
#: writer writes is this one.
#:
#: **RIGHT WHEN WRITTEN AND MOVED BY A LATER COMMIT** (274 step 6), which is the
#: OTHER variety from `tools/job_grid.py`'s citation of `four_gates.sh` -- that
#: one was five lines short of its subject the day it was typed. This cited
#: `replay.py:509-522`, and at eb1a8f50 on 2026-09-14 that was precisely this
#: roster projection: `:509` was `"quality": quality,` and `:522` was the first
#: line of the `present_duration_s` note. `replay.py` has gained 152 lines above
#: it since and the note itself has grown from one line to thirteen, so the old
#: range now lands on a `connection_reused=False`, a `close()` and a class header
#: -- a citation that resolves and is about nothing. THAT is the variety a rebase
#: creates, and the reason the SYMBOL leads: `RunObserver.__call__` is true at
#: every line number that block will ever have.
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
#: BRIEF 639b: what `head_yaw_deg` (and so `yaw_deg`) was taken from:
#: `measured` (the head's measured pose, `body_pose.PoseReader.frame_pose`),
#: `sent` (no fresh measurement: the pose the body was SENT, the fallback,
#: marked), or None with no pose at all. Not in `ROSTER_READS`: nothing reads
#: it off the roster yet.
ROSTER_POSE_SOURCE = "pose_source"

ROSTER_WRITES: frozenset[str] = frozenset({
    ROSTER_KEY, ROSTER_IDENTITY, ROSTER_PID, ROSTER_STATUS, ROSTER_ATTENTIVE,
    ROSTER_LAST_SEEN, ROSTER_LAST_SEEN_AGE_S, ROSTER_PRESENT_S, ROSTER_IN_VIEW,
    ROSTER_ENTERED, ROSTER_CONFIDENCE, ROSTER_PERSISTENCE, ROSTER_BEARING_RAD,
    ROSTER_BEARING_DEG, ROSTER_FRAME,
    ROSTER_YAW_DEG, ROSTER_YAW_FRAME, ROSTER_HEAD_YAW_DEG, ROSTER_POSE_AGE_S,
    ROSTER_POSE_SOURCE,
    # TASK 237: the vote, on the surface a reader actually watches.
    # Declared under their own names and not `ROSTER_MATCH_*` aliases,
    # because `people._resolution_evidence`'s ledger row and
    # `people._identity_edge_rows` spell the same three quantities and
    # two constants with one value is this module's own fault one level
    # up. Not in `ROSTER_READS`: nothing reads them off the roster yet,
    # and a READS set that leads its readers asserts nothing.
    MATCH_SCORE, MATCH_BEST_BELOW, MATCH_BELOW_GAP,
})

ROSTER_READS: frozenset[str] = frozenset({
    ROSTER_KEY, ROSTER_IDENTITY, ROSTER_PID, ROSTER_STATUS, ROSTER_ATTENTIVE,
    ROSTER_LAST_SEEN, ROSTER_LAST_SEEN_AGE_S, ROSTER_PRESENT_S, ROSTER_IN_VIEW,
    ROSTER_ENTERED, ROSTER_CONFIDENCE, ROSTER_PERSISTENCE, ROSTER_BEARING_RAD,
    ROSTER_FRAME,
    # TASK 38 E.2. `perception/gaze.py` reads the compensated angle and its
    # age; `body_pose.HeadPoseMotion` reads the pose itself (the MEASURED head,
    # brief 639d, as `sev._pose_px` does). Declared as read because they ARE
    # read -- the rule the two modules exist to keep is that a reader and a
    # writer share one constant, so a read set that lagged the readers would
    # be the same fault one level up.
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

#: TASK 111 D.1. The pose half, spelled exactly as `roster[]` spells it, for
#: the reason above: `_bearing_of` serves a person entry and an object entry
#: with one function, and the compensated angle has to survive that the same
#: way the camera one does. `ROSTER_FRAME` is the frame `bearing_rad` is in --
#: always `head_camera` -- and is written out now rather than assumed, because
#: a row carrying TWO angles has to say which is which.
#: BRIEF 702b (a): the thing's names, most sighted first (the label leads).
ROOM_OBJECT_NAMES = "names"
#: BRIEF 702b (c): whether it is a NEW THING -- minted where no admitted thing
#: was known, never renamed, its name not a trial name. The curiosity a new
#: object raises reads it (`brain/social/moment.py:interesting_view`).
ROOM_OBJECT_THING_NEW = "thing_new"
#: BRIEF 837: the instant the frame the thing was last seen on was captured,
#: UTC ISO 8601 ms on gx10-1's clock (`gaze.frame_instant`: the arrival less
#: the Pi's `X-Frame-Age-Ms`), and how it was known: `header`, or `arrival`
#: when the Pi stated no age. The head pose on the row (`head_yaw_deg`) is
#: the head's AT this instant and `pose_age_s` is measured against it. None
#: for a thing not sighted by this process. Not in `ROOM_OBJECTS_READS`:
#: nothing reads them off the snapshot yet.
ROOM_OBJECT_FRAME_AT = "frame_at"
ROOM_OBJECT_FRAME_AT_SOURCE = "frame_at_source"
ROOM_OBJECTS_WRITES: frozenset[str] = frozenset({
    OBJECT_KEY, OBJECT_LABEL, OBJECT_CONFIDENCE, OBJECT_BEARING_RAD,
    OBJECT_BEARING_DEG, ROSTER_FRAME,
    ROSTER_YAW_DEG, ROSTER_YAW_FRAME, ROSTER_HEAD_YAW_DEG, ROSTER_POSE_AGE_S,
    # BRIEF 639c: which pose the compensation used, as on `roster[]`.
    ROSTER_POSE_SOURCE,
    # BRIEF 702b PART B.
    ROOM_OBJECT_NAMES, ROOM_OBJECT_THING_NEW,
    # BRIEF 837.
    ROOM_OBJECT_FRAME_AT, ROOM_OBJECT_FRAME_AT_SOURCE,
})

#: `console/perception_views.py:room` marks each durable `entities` object row
#: with what the live snapshot still admits; `mind/mood.py` reads the classes.
ROOM_OBJECTS_READS: frozenset[str] = frozenset({
    OBJECT_KEY, OBJECT_LABEL, OBJECT_CONFIDENCE, OBJECT_BEARING_RAD,
    ROOM_OBJECT_THING_NEW,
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

# ----------------------------------------------------------------- task 229
# THE HEAD FETCH'S COUNTER, AND WHY IT IS A TOP-LEVEL KEY AND NOT A STAGE
# COUNTER.
#
# Task 227 put a distribution at `tick_summary.stage_counters.persons` because
# `stage_counters` walks `describe()` on everything in `PerceptionTick.stages`
# and collects SCALARS ONLY. **That route is not available here and the reason
# is structural, not a preference:** the ingest is NOT a stage.
# `perception/src/perception/tick.py`'s `PerceptionTick.tick()`
# calls `self.ingest.poll()` directly, BEFORE the `for stage in self.stages`
# loop, so the walk cannot see it however its counters are shaped. The tick
# holds the ingest BY NAME, which is why `camera`, `camera_ok`, `decoder`,
# `connection` and `store` are already top-level keys lifted off it -- this
# joins them.
#
# AND BECAUSE IT IS NOT UNDER `counters`, IT MAY CARRY A NON-SCALAR, which is
# what the brief's "the outage's start" needs: an INSTANT is not a counter.
# `TICK_LAST_FRESH_TS` is already an ISO instant at this level, so the row's own
# convention carries it and nothing is bent to fit.
#
# THE ROW MIXES TOTALS AND GAUGES AND SAYS SO, because `stage_counters`' own
# note warns a reader that it does not: `attempts`, `skipped` and `failures` are
# THIS WINDOW's (reset when the row is written, like `ticks` and `frames_*`);
# `backoff_s`, `fail_class`, `outage_since` and `outage_s` are GAUGES read off
# the fetcher at write time. A rate comes from the three counters over
# `window_s` on the same row; the four gauges answer "what is it doing right
# now" and are never differenced across rows.
TICK_HEAD_FETCH = "head_fetch"

#: Attempts MADE this window. At the live `pull_hz` 14.0 a healthy 60 s window
#: is about 840; through an outage the backoff's ceiling sets it (6 at the
#: refused ceiling, 2 at the unreachable one).
TICK_HEAD_ATTEMPTS = "attempts"
#: Ticks this window on which the backoff DECLINED to attempt.
#:
#: `attempts + skipped` IS THE WINDOW'S TICKS WITHIN ONE, NOT EXACTLY, and the
#: off-by-one is structural rather than slack. `tick()` polls the head FIRST
#: and calls `_count` LAST, and the summary row is written from `_publish` in
#: between -- so the tick whose publish wrote the row has had its fetch counted
#: and its own tick not. Measured on a 559-tick replay: rows of 480 attempts
#: against 479 ticks and 79 against 80.
#:
#: THE EXACT IDENTITY IS ACROSS THE PROCESS, and it is the one a census should
#: use: the sum of `attempts + skipped` over every row equals the sum of
#: `ticks` (480 + 79 = 479 + 80 = 559 on that replay). The per-row figure is
#: within one, and the error CANCELS at the next boundary -- which is why the
#: first wording of this field claimed an exact per-row identity and no unit
#: arm caught it: every one of them drove the fetcher directly or called
#: `write_summary()` by hand after the ticks, where nothing is in flight.
TICK_HEAD_SKIPPED = "skipped"
#: Attempts this window that raised. Equal to `attempts` through an outage and
#: 0 through a healthy window, so the pair tells an outage from a quiet camera
#: without a second row.
TICK_HEAD_FAILURES = "failures"
#: The delay now in force, seconds; 0.0 when nothing is held back. That zero is
#: unambiguous because a backoff of zero is not a state the schedule can be in:
#: its smallest value is `HEAD_BACKOFF_FLOOR_S`.
TICK_HEAD_BACKOFF_S = "backoff_s"
#: The class the backoff is holding, or `None` when there is no outage. `None`
#: and never `""`: sqlite3's shell renders the two identically and a reader
#: filtering `IS NULL` would match nothing for ever (CLAUDE.md).
TICK_HEAD_FAIL_CLASS = "fail_class"
#: The first failed attempt of the CURRENT outage, ISO, or `None`. The instant
#: brief 229 step 2 asks for.
#:
#: STAMPED ONCE WHEN THE OUTAGE OPENS AND STORED, never derived at read time,
#: and that is part of the field's meaning rather than an implementation note:
#: `summary_row()` is read more than once (`write_summary()` and the replay
#: report's assembly), and a published instant that differs between two reads
#: of one row is a lying row. The first cut derived it from the monotonic delta
#: on every read and differed by ONE MILLISECOND between two reads -- caught by
#: `make test-clock` at +400 days, where the epoch's larger float magnitude
#: stops the rounding landing the same way twice; +30 and +180 were green, so
#: an unshifted run proves nothing about this field.
#:
#: `TICK_HEAD_OUTAGE_S` BESIDE IT IS DERIVED, deliberately: it is an AGE and is
#: supposed to grow between reads. The pair is one instant and one age, which is
#: the same shape `CameraHealth` keeps as `_fault_since` (a float) and
#: `_fault_since_ts` (an ISO instant stamped at the transition and stored).
#:
#: `since + outage_s` IS NOT AN INSTANT A READER SHOULD COMPUTE. The stamp is
#: wall and the age is monotonic; they describe one span and agree in
#: production, where both clocks advance together. The row's own `ts` is what
#: says when it was written.
TICK_HEAD_OUTAGE_SINCE = "outage_since"
#: Its length at this row, seconds, or `None`. On the row so a reader of ONE
#: row knows how long the head has been gone without differencing two.
TICK_HEAD_OUTAGE_S = "outage_s"

#: The sub-object's own keys, declared as a set so a round trip can assert the
#: writer's real dict EQUALS it -- the `*_WRITES` discipline one level down,
#: which `faults` and `store` do not have and which is why a key dropped from
#: either of those would pass every test it has today.
TICK_HEAD_FETCH_WRITES: frozenset[str] = frozenset({
    TICK_HEAD_ATTEMPTS, TICK_HEAD_SKIPPED, TICK_HEAD_FAILURES,
    TICK_HEAD_BACKOFF_S, TICK_HEAD_FAIL_CLASS, TICK_HEAD_OUTAGE_SINCE,
    TICK_HEAD_OUTAGE_S,
})

# ------------------------------------------------------------- task 225
# `tick_summary.read_legs` AND `tick_started.stages.read_legs`: WHETHER EVERY
# READ LEG OFF THE SINK IS ON THE STORE.
#
# TOP-LEVEL ON THE ROW, LIKE `head_fetch` AND `store` BESIDE IT, AND THE REASON
# IS THE ROW'S OWN CONTRACT RATHER THAN EITHER PRECEDENT. `stage_counters`'
# docstring states it: "The one thing a stage must do to be visible here is put
# its counters in a dict called `counters`", and that walk collects SCALARS
# ONLY, counting every nested dict it drops into `stage_counters.dropped`. This
# reading is neither -- it is a per-leg object, with two name LISTS and a
# three-state flag in it, so under `counters` the lists and the flag would be
# dropped and counted as faults of their own author. It is also not a stage:
# the legs are wired in `tick.build_stages` and the sink is held by
# `PerceptionTick.ledger`, so there is no `describe()` for the walk to reach,
# which is the same argument `head_fetch` makes for the ingest. `store` is the
# closest sibling: the sink's own reading, lifted by name.
#
# WHAT IT IS NOT. It carries NO instant and NO age. `store_upgraded.degraded_s`
# is stamped once, by the sink, at the upgrade, and `store.last_ok_ts` is the
# client's own; a third derivation of the same span on a sibling key is how a
# reader comes to assert "this instant plus this age is now", which is the
# shape that cost task 229 its own field (`TICK_HEAD_OUTAGE_SINCE`'s note).
TICK_READ_LEGS = "read_legs"

#: True when this sink's reads and writes reach the store, False when it says
#: they do not, and **None when the sink does not declare the property at all**
#: -- a replay's injected ledger, a test fake. The third state is the field's
#: whole point: `getattr(sink, "store_bound", False)` would report an
#: undeclared sink as degraded, which is the "a getattr default cannot report
#: ABSENT" fault inside the instrument built for it.
READ_LEGS_STORE_BOUND = "store_bound"
#: The sink's class name, so the row says WHICH of the three it was:
#: `StoreSocketLedger`, `RetryingLogLedger` (the socket wanted and retried) or
#: `LogLedger` (the socket deliberately disabled). The startup log line already
#: names it; this is the same fact on a row.
READ_LEGS_SINK = "sink"
#: The DECLARED number of read legs (`tick.READ_LEGS`). The denominator,
#: without which `bound` is a count and not a reading.
READ_LEGS_N = "legs"
#: How many of them resolve their method on a store-bound sink RIGHT NOW.
#: `bound == legs` is the healthy row; `0` with `store_bound` False is the
#: 2026-10-18 boot race, legible on the FIRST summary row instead of 34
#: minutes later through `targets_built`.
READ_LEGS_BOUND = "bound"
#: The legs whose method does not resolve on this sink at all, BY NAME. On a
#: plain `LogLedger` that is every one, which is the documented degradation for
#: a box with no brain and not a fault.
READ_LEGS_UNBOUND = "unbound"
#: The declared legs that read ONCE, at start, by name. An upgrade does not
#: repair these -- they need a re-read, not a rebind -- so a reader must not
#: take `bound == legs` as "every leg holds the store's answer". It means
#: "every leg's method reaches the store now".
READ_LEGS_ONCE = "once_at_start"
#: Reads the sink turned away while degraded, lifetime, or None when the sink
#: keeps no such counter. Never 0 for a sink that cannot count: an absent
#: counter and a counter at zero are different claims.
READ_LEGS_REFUSED = "reads_refused"
#: Reads the sink passed to the socket, lifetime, or None. The pair is how
#: "every reader upgraded with the sink" becomes a number: a sink that upgraded
#: and has served nothing has a reader that stopped asking, which reads
#: differently from one that never asked.
READ_LEGS_SERVED = "reads_served"
#: Why this sink is not the socket, verbatim from `open_ledger`, or None when
#: it is. Numbers and a socket path; never scene content.
READ_LEGS_WHY = "why"

#: The sub-object's own keys, asserted EQUAL to what `tick.read_leg_binding`
#: returns, the same `*_WRITES` discipline `TICK_HEAD_FETCH_WRITES` keeps.
TICK_READ_LEGS_WRITES: frozenset[str] = frozenset({
    READ_LEGS_STORE_BOUND, READ_LEGS_SINK, READ_LEGS_N, READ_LEGS_BOUND,
    READ_LEGS_UNBOUND, READ_LEGS_ONCE, READ_LEGS_REFUSED, READ_LEGS_SERVED,
    READ_LEGS_WHY,
})


# ------------------------------------------------------- task 227 act one
# THE YAW-RATIO DISTRIBUTION ON `tick_summary`, AND WHERE ON THE ROW IT LIVES.
#
# These are NOT top-level `tick_summary` keys and are deliberately absent from
# `TICK_SUMMARY_WRITES`, which `tests/rules/test_row_keys.py` asserts EQUALS
# the top-level keys `PerceptionTick.summary_row` writes. They live one level
# down, at `tick_summary.stage_counters.persons.<key>`, which is the path
# `tick.PerceptionTick.stage_counters` puts any stage's `counters` dict at.
#
# WHY THAT ROUTE AND NOT A NEW TOP-LEVEL KEY. `stage_counters`' own docstring
# states the contract: "The one thing a stage must do to be visible here is put
# its counters in a dict called `counters`. That is the whole contract." It
# walks `describe()` and collects SCALARS ONLY, counting and logging any nested
# dict it drops -- so a `{"buckets": {...}}` sub-object under `counters` would
# be dropped, and a top-level key would need `tick.py` to reach a stage it does
# not hold by name (`build_stages` puts bound methods in a list; the walk
# resolves `__self__`). Flat integer counters take the designed path with no
# change in `tick.py` at all, which is also the task-149 precedent for adding a
# counter without reding `test_perception_identity_linger.py`'s exact-dict
# assertion on the TRACKER's own counters.
#
# READ THEM WITH `json_each`, NEVER `json_extract` (CLAUDE.md, the
# key-looks-like-a-path entry): `stage_counters` holds `persons` as a key with
# no dot, but its siblings `persons.tracker` and `persons.ledger` contain
# literal dots on the same row, and a reader who guesses a path there gets NULL
# for ever.
#
# WHAT A READER DOES WITH THEM. The bands are the threshold table's own values
# (`track.YAW_DIST_EDGES`), so "how many of his readings would a 0.25 cone have
# called attentive" is `le_020 + le_025` over `n`. The counts are CUMULATIVE
# FOR THE LIFE OF THE PROCESS, like every other stage counter on this row, so a
# window is the newest row's counts minus an earlier row's OF THE SAME PROCESS
# (`tick_started` / `tick_stopped` on the row stream say which child wrote a
# row). `n` 0 with the bands 0 is a process that has computed no median --
# nobody in frame, or every track under `ATTENTION_MIN_SAMPLES` -- which is
# ABSENT, and is distinguishable from a frontal-head reading because a frontal
# head puts `n` at 1 or more with the count in `le_020`.

#: How many decision-window medians have been tallied, over every track. The
#: DENOMINATOR, without which a band count is not a distribution.
YAW_DIST_N = "yaw_n"

#: `track.YAW_BUCKET_NAMES`, each under the `yaw_` prefix the siblings use.
#: MIRRORED FROM `track.py` ON PURPOSE and held equal to it by
#: `tests/rules/test_person_attentive_flip.py`: the bands are defined where the
#: medians are born and declared here where the row is declared, which is the
#: reader-and-writer-share-the-constant rule across a module boundary that has
#: no third module to put it in.
YAW_DIST_BUCKET_KEYS: tuple[str, ...] = (
    "yaw_le_020", "yaw_le_025", "yaw_le_030",
    "yaw_le_035", "yaw_le_047", "yaw_gt_047")

#: Every key the yaw distribution contributes to
#: `tick_summary.stage_counters.persons`. Asserted against the real
#: `PersonsStage.describe()["counters"]` by the same test, so a key renamed in
#: the writer fails here in both directions.
YAW_DIST_KEYS: frozenset[str] = frozenset({YAW_DIST_N, *YAW_DIST_BUCKET_KEYS})

TICK_SUMMARY_WRITES: frozenset[str] = frozenset({
    EVENT, TICK_WINDOW_S, TICK_FROM, TICK_TO, TICK_TICKS, TICK_FRAMES_IN,
    TICK_FRAMES_FRESH, TICK_FRAMES_UNCHANGED, TICK_IN_HZ, TICK_FRESH_HZ,
    TICK_PULL_HZ, TICK_STAGES, TICK_STAGE_COUNTERS, TICK_FAULTS, TICK_CAMERA,
    TICK_CAMERA_OK, TICK_CAMERA_DARK_S, TICK_CAMERA_FROZEN_S,
    TICK_LAST_FRESH_TS, TICK_LAST_ETAG, TICK_LAST_SEQ, TICK_DECODER,
    TICK_DECODER_DEVICE, TICK_CONNECTION, TICK_STORE, TICK_HEAD_FETCH,
    # TASK 225: top-level for the reason `TICK_READ_LEGS`' own note gives
    # (`stage_counters` takes scalars only, and the legs are not a stage).
    TICK_READ_LEGS,
})

#: `bench/31/gx10-1/partD/run_partd.py`, `bench/36/gx10-1/partB/remeasurement.md`
#: and `tests/rules/test_perception_ingest.py` are the readers today; the
#: console's camera-health line is the next one.
TICK_SUMMARY_READS: frozenset[str] = frozenset({
    EVENT, TICK_WINDOW_S, TICK_TICKS, TICK_FRAMES_IN, TICK_FRAMES_FRESH,
    TICK_IN_HZ, TICK_FRESH_HZ, TICK_STAGES, TICK_STAGE_COUNTERS, TICK_FAULTS,
    TICK_CAMERA, TICK_CAMERA_OK, TICK_LAST_SEQ, TICK_DECODER,
    TICK_DECODER_DEVICE, TICK_CONNECTION, TICK_STORE,
    #: TASK 229 step 4's publish read is the first reader: the swallow rows per
    #: hour at `ingest_head.fetch` before and after the restart WITH THE
    #: COUNTER'S SHAPE BESIDE THEM, which is this key. Declared as a read at
    #: the landing rather than left to be added later, because a `*_READS` set
    #: that lags its own reader is the half of this module that catches nothing.
    TICK_HEAD_FETCH,
})

#: `tick_summary.faults` -- `WindowCounters`, one level down.
TICK_FAULT_WRITES: frozenset[str] = frozenset({
    "dark", "errors", "reports", "restart_requests", "restart_suppressions",
    "overruns",
    #: BRIEF 275. `camera_recovery` rows written in this window, the counter
    #: `tick.py`'s `WindowCounters.recovery_rows` holds. DECLARED HERE AND NOT
    #: LEFT UNDECLARED: the landing that added the key read a survey saying
    #: these sub-keys were not a declared surface, and they are -- this set
    #: enumerated exactly the seven that existed, so it was 7 of 8 and nothing
    #: redded, because its only consumer tested NON-MEMBERSHIP. The arm that
    #: holds the equality is
    #: `tests/rules/test_perception_camera_recovery.py::
    #: test_the_faults_sub_keys_are_a_declared_surface_and_the_set_is_equal`.
    "recovery_rows",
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

#: **TASK 210 RULING 2: WHAT THE HEAD WAS BEING TOLD TO LOOK AT WHEN THIS POSE
#: ARRIVED.** `who` is the roster key (`id:Ryan`, `anon:<pid>`) or a `track:`
#: handle, `policy` is the gaze policy's kind, and both are stamped from the
#: relay's LAST COMMAND at the instant the body's pose frame came back -- the
#: command cadence ruling 2 asks for, carried on the pose row rather than in a
#: per-command row of its own (the larger form, "not built unless the pose row
#: cannot carry it").
#:
#: WHY THERE IS A THIRD KEY WHERE THE BRIEF SAYS TWO. `who` alone is a fossil
#: the moment the relay stops commanding: a pose row written an hour after the
#: last gaze command would carry a target the head is no longer being sent to,
#: and a reader joining on `who` would read a look that is not happening --
#: exactly the surface task 217 has just removed from `/health`. `who_at` is
#: the COMMAND's own instant, so every reader can age the pair against the
#: row's `received_at` and choose its own bound; and it tells `None` because
#: no command has ever been sent from `None` because the command is old, which
#: one key collapses into a single blank. A published pair carries its stamp.
POSE_WHO = "who"
POSE_POLICY = "policy"
POSE_WHO_AT = "who_at"

#: BRIEF 639: WHERE THE HEAD IS, beside where it was sent. `yaw_deg` and
#: `pitch_deg` above are the pose the body SENT; these four are the pose the
#: daemon MEASURED (its forward kinematics of the joints), in the same head
#: frame. `measured_age_ms` is how old the reading was when the body built
#: the frame -- a duration, so `received_at - measured_age_ms / 1000` places
#: the measurement on gx10-1's clock without differencing the Pi's.
#: `measured_ts` is the Pi's stamp, carried to be shown, never subtracted.
#: All four are None together: no measurement on this frame (a body older
#: than 0.8.27, a head it could not read, or one refused at `v2.parse`).
POSE_MEASURED_YAW_DEG = "measured_yaw_deg"
POSE_MEASURED_PITCH_DEG = "measured_pitch_deg"
POSE_MEASURED_TS = "measured_ts"
POSE_MEASURED_AGE_MS = "measured_age_ms"

BODY_POSE_WRITES: frozenset[str] = frozenset({
    POSE_TS, POSE_YAW_DEG, POSE_PITCH_DEG, POSE_MOVING, POSE_RECEIVED_AT,
    POSE_SEQ, POSE_WHO, POSE_POLICY, POSE_WHO_AT,
    POSE_MEASURED_YAW_DEG, POSE_MEASURED_PITCH_DEG, POSE_MEASURED_TS,
    POSE_MEASURED_AGE_MS,
})

#: What rules 4's camera-motion compensation needs, and nothing else: where
#: the head was, when, and whether it was moving at the time. `pose_seq` and
#: `received_at` are the writer's bookkeeping and are deliberately not in the
#: read set until a reader names them.
BODY_POSE_READS: frozenset[str] = frozenset({
    POSE_TS, POSE_YAW_DEG, POSE_PITCH_DEG, POSE_MOVING,
    # BRIEF 639: perception's gaze builds direction from the measured head.
    POSE_MEASURED_YAW_DEG, POSE_MEASURED_PITCH_DEG, POSE_MEASURED_TS,
    POSE_MEASURED_AGE_MS,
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
    # `console/perception_views.py:1762` assigns `answer["yaw_deg"]` -- a
    # subscript the lint's shape rule flags whether it is a read or a write.
    # `moving` is on `base_state` as well as on `pose`. Linting them would be
    # the "fires on everything" failure the module's header warns about; they
    # stay in `*_WRITES`/`*_READS`, so the round-trip test still catches a
    # writer that drops one.
    "yaw_deg", "pitch_deg", "moving",
    # TASK 42 PART B. `sev_event` declares eighteen keys that are bare
    # common words somewhere else in the tree: `id`, `kind`, `text`, `doing`,
    # `actor`, `interval`, `form`, `clip`, `tier`, `priority`, `motion`,
    # `salience`, `compose`, `novelty`, `emitted`, `confirmed`, `call_ms`,
    # `started_at`, `prompt_tokens`, `completion_tokens` and `trigger`.
    # `tier`, `priority`, `prompt_tokens`, `completion_tokens`, `started_at`
    # and `call_ms` are every engine call's fields and `gist.py:769-786`
    # already writes four of them on a different row; `text` is
    # `room_now.gist.text`; `id` and `kind` are columns on four tables. Linting
    # them would be the "fires on everything" failure this module's header
    # warns about. They stay in `SEV_EVENT_WRITES`, so the round trip still
    # catches a writer that drops one.
    "id", "kind", "text", "doing", "actor", "interval", "form", "clip",
    "tier", "priority", "motion", "salience", "compose", "novelty",
    "emitted", "confirmed", "call_ms", "started_at", "prompt_tokens",
    "completion_tokens", "trigger",
})

#: The surfaces, for the lint and the round-trip test.
# =====================================================================
# the `sev_event` ledger row -- `perception/sev.py:SevStage._event_row`
# =====================================================================

#: TASK 42 PART B, AND THREE OF THESE KEYS ARE THE POINT OF DECLARING IT.
#: `docs/rules/sev-detector.md` section 6 is the old app's record and section
#: 15.7 is what it was missing: an `id` (the old row had none, so "SEV events
#: are keyed by `ts` everywhere downstream" and the keyframe's absolute path
#: rode the row as the workaround), an `actor` with a confidence (the old app
#: had no actor column and substituted a name INTO the text, destroying the
#: difference between "the model saw a person" and "perception believes it is
#: Ryan"), and an `interval` (the record of a TEMPORAL event carried one
#: timestamp -- the moment the reply was parsed, not the onset that is already
#: in the clip). All three were worked around downstream and the workarounds
#: cost more than the fields.
SEV_ID = "id"
SEV_TS = "ts"
SEV_KIND = "kind"
SEV_TEXT = "text"
#: The sustained state from the same call. Section 5: the reply is bimodal by
#: construction -- `DOING` is a state and `EVENT` is a change, they are
#: consumed by different machinery and confirmed differently, and carrying the
#: distinction is "the single structural idea in the design".
SEV_DOING = "doing"
SEV_ACTOR = "actor"
SEV_INTERVAL = "interval"
SEV_TRIGGER = "trigger"
#: Section 10, carried emphatically: EVERY term of the composition rides the
#: row, and so does the mode, because that is what made the one production
#: ablation this design has (2026-07-02, dropping `vl_score` flips 16% of
#: emits) possible at all. `passed_floor` is telemetry and NOT a gate.
SEV_SALIENCE = "salience"
SEV_COMPOSE = "compose"
SEV_NOVELTY = "novelty"
SEV_NOVELTY_SIM = "novelty_sim"
SEV_NOVELTY_PRIOR = "novelty_prior"
SEV_NOVELTY_MODE = "novelty_mode"
SEV_MOTION = "motion"
SEV_MOTION_NORM = "motion_norm"
SEV_MOTION_METRIC = "motion_metric"
SEV_VL_SCORE = "vl_score"
SEV_PASSED_FLOOR = "passed_floor"
SEV_EMITTED = "emitted"
SEV_CONFIRMED = "confirmed"
SEV_CONFIRM_VIA = "confirm_via"
SEV_KEYFRAME = "keyframe"
SEV_TIER = "tier"
SEV_PRIORITY = "priority"
SEV_PROMPT_TOKENS = "prompt_tokens"
SEV_COMPLETION_TOKENS = "completion_tokens"
SEV_CALL_MS = "call_ms"
SEV_STARTED_AT = "started_at"
SEV_CLIP = "clip"
SEV_EGOMOTION = "egomotion"
#: WHICH PARSE RUNG ANSWERED -- `lines`, `loose` or `prose`. It is on the row
#: because the thinking trap's three occurrences all looked like a dead feed
#: rather than a parse error: "the model stopped answering in the requested
#: shape" has to be visible BEFORE the describes stop.
SEV_FORM = "form"


# ---- the stage's counters -- `sev.py:SevStage.describe()["counters"]` ----
#
# TASK 47. THESE TWO ARE HERE, AND THE OTHER NINETEEN COUNTERS ARE NOT, FOR
# ONE REASON: they are the only ones a reader outside `sev.py` is meant to
# query, and CLAUDE.md's rule is that "a reader and a writer share the key as
# one constant, never as two strings" -- `pcm_sec` against `pcm_seconds`
# (task 34) and `present_duration_s` against `present_s` (task 35) are what
# the rule is made of. The saving the presence gate buys is exactly
# `SEV_SKIPPED_LOWMOTION_ABSENT` x one VLM call, so a reader whose key has no
# writer would report a null and be read as "it never skipped".
#
# COUNTED PER SKIPPED FIRE, NOT PER TICK. `skipped_cooldown` is the
# cautionary sibling: results 42 Part D found it at 17,605 and unusable,
# because it counts TICKS the cooldown swallowed and returns before scoring,
# so it cannot say how many FIRES were suppressed. This one advances its own
# interval clock on a skip, so one count is one low-fire that would have
# happened -- directly comparable to the 144/hour the night read measured.
SEV_SKIPPED_LOWMOTION_ABSENT = "skipped_lowmotion_absent"
#: Every low-fire taken because the presence signal could not be read. It is a
#: counter and not a log line because fail-open is silent by construction: the
#: stage behaves exactly as it did before the gate, so the ONLY evidence that
#: the gate is inert is this number rising.
SEV_LOWFIRE_FAILOPEN = "lowfire_failopen"

#: TASK 111 E.9, THE MOTION TRIGGER'S TWO. Same rule, same reason, and kept
#: SEPARATE from the low-motion pair above because the two gates measure the
#: same absence against different intervals: pooling them would make either
#: number a function of how the other's interval was set.
#:
#: `skipped_motion_absent` is the saving: one count per motion fire the
#: presence gate declined, an UPPER bound on the fires avoided (the decline's
#: refractory is `postroll_s + cooldown_s`, and a real fire's also contains the
#: describe's own ~3.6 s of wall time, which a decline cannot know). What it is
#: weighed against is measured -- results 106 D.6.2: 1,286 describes over
#: 7.47 h after the 2026-09-25T18:23:33.256Z leave, 1,264 finding nothing,
#: 59.5 minutes of Tier A on an empty room.
SEV_SKIPPED_MOTION_ABSENT = "skipped_motion_absent"
#: Motion fires taken because presence could not be read, `SEV_LOWFIRE_FAILOPEN`'s
#: sibling and for its exact reason: fail-open is silent, so with the gate ON
#: and the signal broken `skipped_motion_absent` reads 0 exactly as it does in
#: an occupied room, and this is the only number that tells them apart.
SEV_MOTIONFIRE_FAILOPEN = "motionfire_failopen"

#: The presence gate's two counters, named once. `describe()["counters"]`
#: (which `tick.stage_counters` puts on every `tick_summary`) and
#: `describe()["health"]` (`SevStage.rates()`) both write exactly these.
SEV_PRESENCE_COUNTERS: frozenset[str] = frozenset({
    SEV_SKIPPED_LOWMOTION_ABSENT, SEV_LOWFIRE_FAILOPEN,
    SEV_SKIPPED_MOTION_ABSENT, SEV_MOTIONFIRE_FAILOPEN,
})

SEV_EVENT_WRITES: frozenset[str] = frozenset({
    EVENT, "at", SEV_ID, SEV_TS, SEV_KIND, SEV_TEXT, SEV_DOING, SEV_ACTOR,
    SEV_INTERVAL, SEV_TRIGGER, SEV_SALIENCE, SEV_COMPOSE, SEV_NOVELTY,
    SEV_NOVELTY_SIM, SEV_NOVELTY_PRIOR, SEV_NOVELTY_MODE, SEV_MOTION,
    SEV_MOTION_NORM, SEV_MOTION_METRIC, SEV_VL_SCORE, SEV_PASSED_FLOOR,
    SEV_EMITTED, SEV_CONFIRMED, SEV_CONFIRM_VIA, SEV_KEYFRAME, SEV_TIER,
    SEV_PRIORITY, SEV_PROMPT_TOKENS, SEV_COMPLETION_TOKENS, SEV_CALL_MS,
    SEV_STARTED_AT, SEV_CLIP, SEV_EGOMOTION, SEV_FORM,
})

#: DECLARED AND UNEXERCISED, and recorded as such rather than left to be
#: inferred -- the same state `BODY_POSE_READS` was in between task 38 Part B
#: and Part E. Task 42 Part C is the reader (the room block's "Happening"
#: section and `mind-faculties.md` section 23's ledger); until it lands
#: nothing outside `perception/sev.py` names these. CLAUDE.md's rule is that a
#: reader and a writer share the key as one constant, and the only way to keep
#: that across a slice boundary is to write the constant down with the writer.
SEV_EVENT_READS: frozenset[str] = frozenset({
    EVENT, SEV_ID, SEV_TS, SEV_TEXT, SEV_DOING, SEV_ACTOR, SEV_INTERVAL,
    SEV_SALIENCE, SEV_NOVELTY, SEV_EMITTED, SEV_CONFIRMED, SEV_KEYFRAME,
    SEV_TRIGGER,
})


# =====================================================================
# the `sev_call` ledger row -- `perception/sev.py:SevStage._call_row`
# =====================================================================

#: TASK 106 PART D.1, AND `SEV_CALL_NON_EVENT_REASON` IS THE FIELD THE WHOLE
#: ROW WAS ADDED FOR.
#:
#: `sev.filter_event` returns `FILTER_NON_EVENT` from TWO different
#: conditions, `sev.py`'s `if not event or not event.strip()` (the reply
#: carried no EVENT line at all) and `_NON_EVENT.match(text)` (the model
#: answered "none"/"nothing"/"no change"). They were labelled identically, so
#: the 3,925 non-events of the measured epoch -- 71.8 % of every describe and
#: 3.49 h of engine inference a day -- were one number holding two findings
#: (results 106 B.1). **The two say opposite things about what to fix:**
#:
#:   `no_event_line`  the model did not answer in the asked-for shape at all.
#:                    `form` says which rung of `parse_reply` answered and
#:                    `finish_reason='length'` says the 256-token ceiling cut
#:                    the reply before the EVENT line. THE FIX IS THE PROMPT
#:                    (or the ceiling), and no trigger change touches it.
#:   `model_none`     the model looked and said nothing had changed. The call
#:                    was well-formed and the room was simply quiet. THE FIX
#:                    IS THE TRIGGER -- fire less, or fire on a better
#:                    predicate -- and no prompt change touches it.
#:
#: A reader decides between B.1's levers by one query: the ratio of these two
#: over a window. Results 106 B.1 could not run it, which is why its verdict
#: on every trigger lever is "unknowable today".
SEV_CALL_RESULT_CLASS = "result_class"
SEV_CALL_NON_EVENT_REASON = "non_event_reason"
#: BRIEF 397: the DOING line's class at the boundary (`perception/sev.py`
#: `DOING_CLASSES`), never its text.
SEV_CALL_DOING_CLASS = "doing_class"
#: The LENGTHS, never the text. `raw_chars` is `Reply.raw_chars` (the whole
#: reply, already computed and dropped on every filtered describe today);
#: `event_chars` is the EVENT line that was filtered, so "the model said
#: NONE" and "the model wrote a sentence the camera filter caught" are
#: different rows without either sentence being recorded.
SEV_CALL_RAW_CHARS = "raw_chars"
SEV_CALL_EVENT_CHARS = "event_chars"
#: THE ENGINE'S OWN WORD FOR WHY IT STOPPED. `length` means `MAX_TOKENS` cut
#: the reply, which is a leading candidate for `no_event_line`: the model
#: emits DOING, then EVENT, then SIGNIFICANCE, so a truncation loses the last
#: two. Carried rather than inferred from `completion_tokens`, task 88's rule.
SEV_CALL_FINISH_REASON = "finish_reason"
#: THE NUMBER THE GATE ACTUALLY COMPARED against `MOTION_THRESH`, which is
#: written nowhere today. Results 106 B.1 could not replay a frame-diff
#: threshold for exactly this reason, and used `sev_event.motion` -- the CLIP
#: score over ~8 grays spanning 4.0 s -- as the only motion column that
#: exists; 58 % of the day's real events read below the gate's own threshold
#: of 8.0 in that column, because averaging a 0.2 s movement over 4 s divides
#: it down. The two are different quantities on different windows and must
#: never be used for each other, so both are on the row.
SEV_CALL_GATE_MOTION = "gate_motion"
#: THE RECONCILIATION, AS ONE INTEGER. `described` is incremented once per
#: describe (`sev.py`, after the reply and before any filter) and this is its
#: value for this call, so a reader holds the identity directly:
#: `count(sev_call rows in an epoch) == max(describe_n) - min(describe_n) + 1`
#: and the per-class counts sum to it. It is also what makes `rows_lost`
#: visible from the rows themselves -- a gap in the sequence.
SEV_CALL_DESCRIBE_N = "describe_n"
#: The clip, as two numbers rather than `sev_event`'s whole `clip` block: a
#: call row is the SMALL row (results 106 B.2 prices it at 439 bytes mean on
#: `gist_call`'s shape against 1,352 for a full `sev_event`), and the frame
#: count and the mp4's size are what the cost model needs -- prompt tokens
#: take exactly three values, one per clip frame count, at ~259 tokens a
#: frame (results 106 A.1.2).
SEV_CALL_CLIP_FRAMES = "clip_frames"
SEV_CALL_CLIP_BYTES = "clip_bytes"
#: When the gate fired, so the row joins to the trigger that caused it and to
#: the `sev_held`/`sev_aborted` rows, which carry the same key.
SEV_CALL_FIRE_AT = "fire_at"

#: What `result_class` can be: `event` for a describe that survived the four
#: filters, else the filter that dropped it -- exactly `by_filter`'s keys, so
#: a count of rows per class reconciles against the `tick_summary` counters
#: without a translation table. Results 106 B.2 proposed folding the
#: non-event split into this enum; it is a separate field instead, so this one
#: stays 1:1 with the counters and the split is queryable on its own.
SEV_RESULT_EVENT = "event"

#: TASK 111 E.9. `result_class` for a motion fire the presence gate DECLINED --
#: no clip, no engine call, no reply -- so the decline is on the row and in the
#: enum every other outcome is in, rather than in a counter a `result_class`
#: query cannot see. It is NOT a member of `by_filter`'s keys: the four filters
#: run on a reply, and `described == events + filtered_all` would stop holding
#: if a non-describe joined them. The row's writer is
#: `perception/sev.py:SevStage._call_row`, reached from the TICK rather than the
#: worker, with `describe_n`, `call_ms`, `started_at`, `form`, `raw_chars`,
#: `event_chars`, the two token counts, `finish_reason`, `motion`,
#: `clip_frames` and `clip_bytes` all `None`, and `gate_motion` set, because
#: the gate's own number is why the row exists. A reader of D.3's
#: reconciliation therefore restricts to `describe_n IS NOT NULL`.
#: ONE EXISTING READER CHANGES MEANING WHEN THE KNOB IS ON, and it is named
#: here rather than found later: `brain/console/overview_views.py:201` takes
#: `perceive.sev_last_s` from `newest("sev_event") or newest("sev_call")`, so a
#: decline row keeps that age fresh. It is the right answer for LIVENESS (the
#: detector is running and deciding) and a different quantity from "when SEV
#: last called the engine", which is now `sev_call` with `describe_n IS NOT
#: NULL`. With the knob at its 0.0 default no such row is ever written.
SEV_RESULT_FILTERED_ABSENT = "filtered_absent"

#: The two conditions behind `FILTER_NON_EVENT`, named twice (`sev.py:1505-1506`
#: and here), held equal by
#: `test_the_two_non_event_reasons_are_one_spelling_and_not_two`; the row-keys
#: lint compares against these constants and cannot see one move.
SEV_NON_EVENT_NO_LINE = "no_event_line"
SEV_NON_EVENT_SAID_NONE = "model_none"
SEV_NON_EVENT_REASONS: tuple[str, ...] = (SEV_NON_EVENT_NO_LINE,
                                          SEV_NON_EVENT_SAID_NONE)

SEV_CALL_WRITES: frozenset[str] = frozenset({
    EVENT, "at", SEV_ID, SEV_TS, SEV_STARTED_AT, SEV_CALL_MS,
    SEV_CALL_DESCRIBE_N, SEV_CALL_RESULT_CLASS, SEV_CALL_NON_EVENT_REASON,
    SEV_CALL_DOING_CLASS,
    SEV_FORM, SEV_CALL_RAW_CHARS, SEV_CALL_EVENT_CHARS,
    SEV_PROMPT_TOKENS, SEV_COMPLETION_TOKENS, SEV_CALL_FINISH_REASON,
    SEV_TRIGGER, SEV_CALL_FIRE_AT, SEV_CALL_GATE_MOTION, SEV_MOTION,
    SEV_CALL_CLIP_FRAMES, SEV_CALL_CLIP_BYTES, SEV_EMITTED,
    SEV_TIER, SEV_PRIORITY,
})

#: DECLARED AND UNEXERCISED, the same state `SEV_EVENT_READS` was in between
#: task 42 Part B and Part C, and recorded as such rather than left to be
#: inferred. The reader is the Part B.1 query this row was built to make
#: possible (`result_class` x `non_event_reason` over a window) and the cost
#: model of results 106 A.1.2; until one lands in the tree nothing outside
#: `perception/sev.py` names these.
SEV_CALL_READS: frozenset[str] = frozenset({
    EVENT, SEV_ID, SEV_TS, SEV_STARTED_AT, SEV_CALL_MS,
    SEV_CALL_DESCRIBE_N, SEV_CALL_RESULT_CLASS, SEV_CALL_NON_EVENT_REASON,
    SEV_FORM, SEV_CALL_RAW_CHARS, SEV_CALL_FINISH_REASON,
    SEV_TRIGGER, SEV_CALL_GATE_MOTION, SEV_PROMPT_TOKENS,
    SEV_COMPLETION_TOKENS, SEV_EMITTED,
})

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
    "sev_event": Surface("sev_event",
                         "perception/sev.py:SevStage._event_row",
                         SEV_EVENT_WRITES, SEV_EVENT_READS),
    "sev_call": Surface("sev_call",
                        "perception/sev.py:SevStage._call_row",
                        SEV_CALL_WRITES, SEV_CALL_READS),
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

# ---------------------------------------------------------------- task 113
# `swallowed_exception`, perception's half. The gateway's half is
# `brain/src/brain/row_keys.py`'s SWALLOWED_* block.
#
# **THE EVENT NAME IS ONE NAME IN TWO FILES, BY CONTRACT.** `brain` must not
# import `perception` and `perception` has no runtime dependency on `brain`, so
# the constant cannot be shared the way CLAUDE.md's reader-and-writer rule
# prefers. It is written twice and `tests/rules/test_row_keys.py` holds the two
# copies equal -- the same arrangement as the speech-onset keys above, and the
# only form of that rule an import boundary permits. A census then finds both
# halves with one predicate on the event and tells them apart by `source`.

#: `ledger.source` and `ledger.writer` for perception's half. The gateway writes
#: `source='gateway'`, `writer='brain.app'`; these two are what say the row came
#: from the tick rather than from a turn.
SWALLOWED_SOURCE = "perception"
SWALLOWED_WRITER = "perception.swallow"

#: The event name. **Identical to the gateway's on purpose** -- one predicate
#: finds every swallowed exception in the robot.
SWALLOWED_EXCEPTION_EVENT = "swallowed_exception"

# ---------------------------------------------------------------- task 158
# THE DECISION ENGINE'S ROW. **MIRRORED IN THE OTHER `row_keys` MODULE** and
# held equal by `tests/rules/test_row_keys.py`'s MIRRORED parametrize: the row
# is written by the brain and read by whatever asks the store what the engine
# decided, and a reader re-deriving the key from a literal is the
# `pcm_sec`/`pcm_seconds` shape this file exists to stop.

#: `json.event`. Read it back with
#: `select count(*) from ledger where json_extract(json,'$.event')='social.decision'`.
DECISION_EVENT = "social.decision"

#: The key the event name is written UNDER. `social.l4` and `social.outcome`
#: both use the bare string "event" at their call sites; this names it once so
#: the decision row's writer and its reader cannot drift apart the way two
#: string literals can.
DECISION_EVENT_KEY = "event"

#: The ledger `source` the row lands on -- the social layer's own, so one query
#: over `source='social'` still finds every row this layer writes.
DECISION_SOURCE = "social"

#: `json.consumed`: did the ENGINE'S answer decide, or did today's path?
#: The single field H4 reads. False on every call below its question's floor
#: and on every fallback, which is what makes an unconsumed row a free
#: labelled sample rather than a wasted call.
DECISION_CONSUMED = "consumed"

#: `json.kind`: which question. A CLOSED set, below.
DECISION_KIND = "kind"

#: TASK 158 D2: the sibling flag, on a `response` row only.
DECISION_REGEX_HIT = "regex_hit"

#: The three questions, in the order the brief arms them -- by the cost of a
#: wrong answer, cheapest first. `addressed` is built and stays OFF in
#: gx10-1's env until a labelled session gives it an accuracy number
#: (RYAN-DECISIONS 61): a wrong `worth` costs one unspoken remark, a wrong
#: `response` costs one posterior update, and a wrong `addressed` means Ryan
#: speaks to the robot and is ignored.
DECISION_KIND_WORTH = "worth"
DECISION_KIND_RESPONSE = "response"
DECISION_KIND_ADDRESSED = "addressed"
#: TASK 253, RYAN-DECISIONS 98: the fourth, and the costliest wrong answer of
#: the four. A wrong `addressed` means Ryan speaks to the robot and is ignored
#: for ONE TURN; a wrong `dismissal` means the same for THIRTY MINUTES. It is
#: the only one of the four whose answer can take an action the person has to
#: wait out rather than repeat.
DECISION_KIND_DISMISSAL = "dismissal"
#: TASK 300: the fifth, and the CHEAPEST wrong answer of the five. A wrong
#: `verdict` mints one taste charge and one opinion about a thing in the room;
#: the charge decays on a 21-day half-life and needs confidence 0.35 before any
#: consumer feels it, so nobody waits it out and nobody is ignored for it.
DECISION_KIND_VERDICT = "verdict"
DECISION_KINDS: tuple[str, ...] = (
    DECISION_KIND_WORTH, DECISION_KIND_RESPONSE, DECISION_KIND_ADDRESSED,
    DECISION_KIND_DISMISSAL, DECISION_KIND_VERDICT,
)

#: Every key a `social.decision` row carries. Asserted EQUAL to
#: `brain.decision.rows.DECISION_ROW_KEYS` by test, so the declaration here
#: and the builder there cannot drift.
DECISION_WRITES: frozenset[str] = frozenset({
    DECISION_EVENT_KEY, "ts", DECISION_KIND, "options", "probs", "chosen",
    "live_answer", DECISION_CONSUMED, "min_p", "fallback", "fallback_reason",
    "latency_ms", "state_chars", "turn_id", "run_id",
    #: TASK 158 D2: the PHRASE LIST's verdict on the same utterance, beside the
    #: engine's, "either way" (brief 158 step 6). `None` on every other kind and
    #: on a response row whose utterance could not be read -- which is a third
    #: state and not a miss, so a reader groups by it rather than reading False
    #: as "the phrase list looked and found nothing".
    DECISION_REGEX_HIT,
})


#: `json.site`: a stable slug naming the HANDLER, not the raising line. The
#: raising line moves with every edit; the handler is the thing that decided to
#: swallow, and it is what a reader groups by.
SWALLOWED_SITE = "site"

#: `json.stage`: which perception stage owned the handler, or null. The gateway
#: row carries `session_id` in this position -- the two rows have the same SHAPE
#: and the same arity, and this is the one field whose meaning is per-process,
#: because a tick has stages where a turn has sessions.
SWALLOWED_STAGE = "stage"

#: `json.exc_type`: the exception CLASS NAME, `type(exc).__name__`, and nothing
#: more.
SWALLOWED_EXC_TYPE = "exc_type"

#: `json.exc_sha8`: first 8 hex of sha256 over `repr(exc)`. Collapse without the
#: text: identical swallows share one value, a different failure in the same
#: handler is visibly different, and the message -- which can carry a stored
#: row's contents -- never reaches the ledger. Not reversible.
SWALLOWED_EXC_SHA8 = "exc_sha8"

#: `json.since_start_s`: seconds between this process's `tick_started` row and
#: the swallow, so "the new child's first minute" is a WHERE clause on one row
#: rather than a join across two tables by timestamp. Measured from the instant
#: `tick_started` is APPENDED, not from `__init__`, for the reason the gateway's
#: copy gives: the number and that row's `ts` must name the same instant.
SWALLOWED_SINCE_START_S = "since_start_s"

#: THE HANDLERS INSTRUMENTED (seven in B.6, three in B.7, one in task 122), by the criterion
#: stated in results 113: the
#: handler swallows, it protects a tick or a stage rather than a tool or a probe,
#: and it is INVISIBLE in the deployed log (silent, or debug which the unit does
#: not emit). Each of these DECIDES something rather than returning a value a
#: caller can see -- `gist.busy` returning BUSY is a stage that quietly stops and
#: looks like a quiet room, where `faces_stage.tile_sharpness` returning None is
#: a missing number the caller notices.
#:
#: A ninth of the same shape is a ninth constant here and a ninth call, never a
#: literal at the call site.
SWALLOWED_SITE_GIST_RUNS_BUSY = "gist.busy.runs"
SWALLOWED_SITE_GIST_STATE_BUSY = "gist.busy.state"
SWALLOWED_SITE_GIST_SPEECH_BUSY = "gist.speech_busy"
SWALLOWED_SITE_GIST_ROOM_ACTIVE = "gist.room_active"
SWALLOWED_SITE_HEAD_IDLE_RUNS = "ingest_head.idle.runs"
SWALLOWED_SITE_HEAD_IDLE_TURNS = "ingest_head.idle.turns"
SWALLOWED_SITE_HEAD_FETCH = "ingest_head.fetch"

#: TASK 113 B.7. The three the B.6 pass left out and the re-read put back.
#:
#: `sev.speech_busy` was NAMED in B.6's ranked list as above the cut and excluded
#: by that change's size rather than by the criterion -- the exact twin of
#: `gist.speech_busy`, which was instrumented.
#:
#: The other two were excluded on a reason that did not survive checking.
#: B.6 said they "return a named verdict the caller propagates"; what they really
#: do is feed a PUBLISHED COUNTER (`PAUSE_UNPARSEABLE` -> `read_errors`
#: `sev.py:867` and `c.pause_errors` `:2721`; `NOT_BUSY_UNPARSEABLE` ->
#: `read_errors`, published by `describe()` `speech_onset.py:304`). **That is not
#: a reason to exclude them, because the instrumented sites have counters too**
#: -- `gist.busy` increments `read_errors` and `gist.speech_busy` increments
#: `c.yield_errors`. A counter says A READ FAILED; the row says WHICH exception,
#: with what identity, how long after start. A counter cannot tell a store socket
#: that vanished from a schema that changed.
#:
#: Both of these decide in the direction that KEEPS WORK HAPPENING -- not paused,
#: not busy -- which is the direction nobody notices.
SWALLOWED_SITE_SEV_SPEECH_BUSY = "sev.speech_busy"
SWALLOWED_SITE_SEV_PAUSE_VERDICT = "sev.pause_verdict"
SWALLOWED_SITE_ONSET_VERDICT = "speech_onset.verdict"

#: TASK 122 (2026-09-30). The one handler results 113's ranked list left in
#: neither list. B.6 put `gist.speaking_verdict` in its "named verdict" group
#: beside `sev._verdict` and `speech_onset._verdict`; B.7 re-read that group,
#: instrumented those two, and re-excluded `sev._presence`, `sev._actor` and
#: `sev._pose_px` by name -- and never named this one either way. It meets the
#: criterion as B.7 applied it to its twins: it swallows a `json.loads` failure
#: on the gateway's `state.voice.speaking` row, SILENTLY, and DECIDES in the
#: direction nobody notices -- a torn row reads NOT SPEAKING, so the gist stage
#: starts a call inside a reply, the fault task 75 fixed.
#: BRIEF 639d: `sev._pose_px` still hands its caller a value and is still not a
#: site -- it now reads the MEASURED head (`PoseReader.frame_pose`,
#: `sent_fallback=False`) and its None also means "no measured pose fresh
#: enough for the frame", which `score_sequence` sees (`poses_used` unmoved).
SWALLOWED_SITE_GIST_SPEAKING_VERDICT = "gist.speaking_verdict"

#: **`room.frame_luma` WAS THE EIGHTH AND IS NOT INSTRUMENTED.** It met two of
#: the three tests -- it swallows, and it logs at debug which the deployed unit
#: does not emit -- and failed the one that matters: it does not DECIDE. Its own
#: docstring says so ("lighting is a class, never a gate"), and it returns None,
#: which is a value the caller can see. Dropped when the criterion was applied
#: strictly rather than kept to make the set a round eight. It is in results
#: 113's ranked list of the not-chosen, with that reason, so a later pass does
#: not have to re-derive it.

#: Every slug declared, so a reader can assert it knows all of them.
SWALLOWED_SITES: frozenset[str] = frozenset({
    SWALLOWED_SITE_GIST_RUNS_BUSY, SWALLOWED_SITE_GIST_STATE_BUSY,
    SWALLOWED_SITE_GIST_SPEECH_BUSY, SWALLOWED_SITE_GIST_ROOM_ACTIVE,
    SWALLOWED_SITE_HEAD_IDLE_RUNS, SWALLOWED_SITE_HEAD_IDLE_TURNS,
    SWALLOWED_SITE_HEAD_FETCH,
    SWALLOWED_SITE_SEV_SPEECH_BUSY, SWALLOWED_SITE_SEV_PAUSE_VERDICT,
    SWALLOWED_SITE_ONSET_VERDICT, SWALLOWED_SITE_GIST_SPEAKING_VERDICT,
})

#: `"ts"` is spelled as a literal for the reason `GENERIC_KEYS` names: it is a
#: column on several tables as well, and is declared-but-not-linted by design.
SWALLOWED_WRITES: frozenset[str] = frozenset({
    "event", "ts", SWALLOWED_SITE, SWALLOWED_EXC_TYPE, SWALLOWED_EXC_SHA8,
    SWALLOWED_SINCE_START_S, SWALLOWED_STAGE,
})

#: What a reader names. Everything: seven keys, each one of the questions the
#: row was built for.
SWALLOWED_READS: frozenset[str] = SWALLOWED_WRITES


# =====================================================================
# THE BRIEFING FETCH'S PER-SOURCE LIST [task 182 step 2]
# =====================================================================

#: TASK 182. A `ledger` row written by `brain/integrations/briefing.py` and
#: read by `tools/briefing_fill.py`, which is STDLIB-ONLY and so cannot import
#: this module -- the same constraint `tools/job_grid.py` states for itself
#: ("the alternative -- importing `brain` from here -- is unavailable"). So the
#: tool MIRRORS these names in a declared tuple and
#: `tests/rules/test_integrations_briefing_music.py` asserts the two are equal,
#: which is the pin pattern `job_grid.py`'s runtime table already uses. That is
#: the reason the keys live here and not only in the writer.
#:
#: WHY THEY EXIST AT ALL. Measured on the live store 2026-10-14: 263
#: `briefing_fetch` rows, every one carrying aggregates only (`ok 18,
#: sources 18, items 86`), and `$.sources` is a COUNT -- zero rows have it as
#: a JSON array. "Which three feeds 429'd at 16:17Z" was not a question the
#: record could answer; the live cache that could answer it is overwritten by
#: the next fetch three hours later.

#: THE TWO VALUES OF `kind`, closed. `rss` covers Atom as well: the parser
#: reads `<item>` and `<entry>` with one regex pair and the briefing has no
#: third shape (`integrations/briefing.py`, `_ENTRY_RE`).

#: THE CLOSED SET, in the order the reader prints it. The writer builds an
#: entry key by key from these and never by copying its internal per-source
#: dict, so a field added to that dict later -- a title, a body, another
#: header -- cannot reach a never-pruned row by accident.


# =====================================================================
# TASK 185 STEP 1: the `recall.unscoped_refused` row
# =====================================================================
#
# `brain/context/recall.py:recall` used to treat `session_id=None` as "search
# the whole store", so a caller that merely FORGOT the argument got a
# corpus-wide pool and the inner life's hidden `reachy-iv` session could
# surface inside his conversation. A privacy firewall an absent argument
# switches off is a denylist. The call is now refused and returns nothing --
# and because the refusal is SILENT by construction (an empty block renders
# as no block at all), this row is the only thing that can be counted.
#
# One row per refused call, under the SAME `ledger.source` and the same
# `$.event` key as the `recall` row `RunEngine._record_recall` already writes,
# so "recall on this turn" and "recall refused on this turn" are one index
# scan of `ledger_source_event_id` and not two.
#
# NOT in `LINTED_EVENTS`: that set is perception's.

#: `ledger.source`. `gateway` is what `_record_recall` writes recall's own
#: cost row under (`brain/turn/engine.py:_record_recall`), and `mind` is not
#: one of the 26 values the `ledger.source` CHECK allows (`store/schema.sql`).

#: The `$.event` name. Keyed on `EVENT` above, like every other ledger event
#: here -- a census that groups by `$.job` will not see this row, and is not
#: meant to.

#: Every key the refusal row carries, so a reader names one of these or it
#: names nothing. Asserted equal to the real row in
#: `tests/rules/test_recall.py::test_the_refusal_row_is_the_declared_shape`.


#: TASK 178: the count of this faculty's arms that EXPIRED UNSPOKEN, on the
#: reflective pass row (`mind/loom.py`, loom and reverie) and in the nightly
#: digest. Before the shelf life existed it was structurally absent: an arm
#: carried no `expires_at`, `live_arms` sat at the cap for 30 days, and a
#: faculty thinking four thoughts a month was indistinguishable from one
#: thinking none. Declared in BOTH modules in the landing commit, so the
#: two-modules-agree test is what notices if one half ever drifts.
REFLECTIVE_EXPIRED = "expired"
REFLECTIVE_EXPIRED_ARMS = "expired_arms"


# ----------------------------------------------------------------- brief 476
# DECLARED IN BOTH MODULES IN ONE COMMIT and held equal by
# `tests/rules/test_row_keys.py::test_the_two_keys_modules_agree`.
#
# BRIEF 476 (decision 186): outside a conversation the large model looks.
# The subconscious's look (`brain/mind_loop/look.py`) and the minute gist
# (`perception/gist.py`) take ONE switch: the scene's conversation state idle
# (`social.scene.in_conversation`), no onset busy, and the warm guard not
# tripped. Perception cannot import the brain, so the scene row's key and the
# active states are spelled here; `test_476_...::test_the_switch_keys_are_
# the_scenes_own` pins them to `brain.social.rows`.
#: `state.social.scene`, the scene writer's row (`rows.SCENE_STATE`).
SCENE_STATE_KEY = "social.scene"
#: `rows.CONVERSATION_ACTIVE_STATES`, as a tuple: every state but `idle`.
CONVERSATION_ACTIVE: tuple[str, ...] = ("speaking", "to_robot", "to_room")
#: The look's row keys: which eye a pass had, which tier a look went to,
#: why it was cancelled (None when it was not), and how many ms it ran.
LOOK_EYE = "eye"
LOOK_TIER = "tier"
LOOK_CANCELLED = "cancelled"
LOOK_MS = "ms"
#: `eye`: the large model's account (a), the small model's own image (b), no
#: frame (none).
EYE_A = "a"
EYE_B = "b"
EYE_NONE = "none"
#: `cancelled`: his voice onset.
CANCELLED_ONSET = "onset"
#: The subconscious's one row per Tier A look (`ledger`, source `appraiser`).
LOOK_EVENT = "subconscious.look"
#: The warm guard's row: `tripped` (None, or `{at, before, after}`) sends every
#: look back to Tier B until the brain restarts; `kept` counts the warms that
#: came back whole after a look.
LOOK_GUARD_STATE = "mind.subconscious.look_guard"
LOOK_GUARD_TRIPPED = "tripped"
LOOK_GUARD_KEPT = "kept"

# ----------------------------------------------------------------- brief 702b
# DECLARED IN BOTH MODULES IN ONE COMMIT (`test_the_two_keys_modules_agree`).
#: The look's list of the objects in view worth knowing, in the same call as
#: its account (`brain/mind_loop/look.py`), validated there; perception's
#: `vocabulary.VocabularyWorker` reads it as the trial tier's proposals.
LOOK_OBJECTS = "objects"
#: The names the look's boundary refused, with nothing more (counts on view).
LOOK_OBJECTS_REFUSED = "objects_refused"
#: Perception's row: each tier's names with each name's evidence and source,
#: the list's size and its changes in the last hour, the day's evidence.
VOCAB_STATE_KEY = "perception.objects.vocabulary"
VOCAB_TIERS = "tiers"
VOCAB_SIZE = "size"
VOCAB_CHANGES_LAST_HOUR = "changes_last_hour"
VOCAB_DAY = "day"
#: The nightly's row (`mind/standing_objects.py`): the standing set it rebuilt.
STANDING_STATE_KEY = "mind.objects.standing"
#: BRIEF 702b PART B (a): the history of names of the things with more than
#: one, carried across a restart: `{at, things: {key: {label, names,
#: renames}}}`.
OBJECT_NAMES_STATE_KEY = "perception.objects.names"

# ----------------------------------------------------------------- brief 745
# DECLARED IN BOTH MODULES IN ONE COMMIT (`test_the_two_keys_modules_agree`).
#: Perception's stage set as THIS process holds it, written at every build
#: attempt: `mode` is `full` or `ingest`; `error` is the failed build's last
#: traceback line (None once built); `attempts` counts builds tried;
#: `started_at` is the process's start and `pid` its own, so a reader can
#: tell this child's row from the last one's. `/health.perception.mode` and
#: `tools/restart_ordered.py`'s step line read it; room-sense names it.
STAGES_STATE_KEY = "perception.stages"
STAGES_MODE = "mode"
STAGES_MODE_FULL = "full"
STAGES_MODE_INGEST = "ingest"
STAGES_ERROR = "error"
STAGES_ATTEMPTS = "attempts"
STAGES_STARTED_AT = "started_at"
STAGES_NAMES = "stages"
#: The ERROR row a failed build writes (`ledger`, writer `perception.tick`),
#: and the row the build that finally succeeds writes after a failure.
STAGES_FAILED_EVENT = "stages.failed"
STAGES_BUILT_EVENT = "stages.built"
