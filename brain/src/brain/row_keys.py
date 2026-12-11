"""Every key a reader of the brain's rows may name, and the mirror of
perception's, declared once.

Task 36 Part J, and the same argument `brain/__init__.py` already makes for
`SERVICE_RESTART_CLOSE_CODE`: "the two servers and the test that asserts on
them must share ONE constant; `docs/results/34` and `docs/results/35` are both
about a reader and a writer that each spelled a key for themselves." Five
times in one week a reader named a key the writer does not write and passed
silently for days. CLAUDE.md's rule -- "a reader and a writer share the key as
one constant, never as two strings" -- is right, and until this part nothing
enforced it.

WHAT IS OWNED HERE AND WHAT IS MIRRORED.

  Owned (the brain writes the row):
    `/health`            `brain/app.py:Brain.health`
    `turn_marks`         `brain/gateway_voice/marks.py:build_turn_marks_row`
    the speech outcome   `brain/store/store.py:set_speech_outcome`, the three
                         columns migration 0009 put on `turns`

  Mirrored (perception writes the row, the brain reads it):
    `state.room_now`, its `roster[]`, `tick_summary`, and perception's ledger
    event names.

THE MIRROR IS DUPLICATION BY CONTRACT, ON PURPOSE. `brain` must not import
`perception` (`console/api.py:247`, `console/perception_views.py:1143`) and
`perception` may take no dependency at all (`perception/pyproject.toml`: the
workspace .venv is the live brain's, so a dependency added there is installed
into a running process's environment at its next start). There is no package
both may import. So the declaration is written twice and
`tests/rules/test_row_keys.py` asserts the two halves are equal, key for key,
in both directions; the moment they disagree the test fails rather than a
console panel going blank.

`mind` is a third reader -- of `state.room_now` (`vitals.py`, `mood.py`,
`predict.py`, `rhythm.py`) and of the speech-outcome column (`becoming.py`,
`residents.py`) -- and by its own contract imports nothing (`mind/
pyproject.toml`, `dependencies = []`; `mind/__init__.py`, "this package
depends on nothing"). Its keys are declared in the `READS` sets here so the
round-trip test covers them; its files are outside the lint. That is the cost
of the layering and it is written down rather than worked around.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from typing import Any, NamedTuple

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
    "RECALL_UNSCOPED_REFUSED_EVENT",
    "RECALL_UNSCOPED_REFUSED_SOURCE",
    "RECALL_UNSCOPED_REFUSED_WRITES",
    # -- brief 616, a loop hold inside a reply
    "LOOP_REPLY_HOLD_SOURCE",
    "LOOP_REPLY_HOLD_EVENT",
    "LOOP_REPLY_HOLD_WRITES",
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
    "SEV_ABORTED",
    "SEV_HELD",
    "ADMITTED_TS",
    "BARGE_RUN_ID",
    "CANCEL_NOTIFIED",
    "CANCEL_QUEUE_DEPTH",
    "CANCEL_UNSPOKEN_CHARS",
    "CANCEL_WAS_SPEAKING",
    "COALESCE_ACTIVE_RUN_ID",
    "COALESCE_CAPPED",
    "COALESCE_INCOMING_CHARS",
    "COALESCE_QUEUED_AGE_S",
    "COALESCE_QUEUED_RUN_ID",
    "COMMIT_SOURCE",
    "COMMIT_TO_ADMIT_MS",
    "COMMIT_TS",
    "DROPPED_RUN_ID",
    "DROPPED_TEXT_CHARS",
    "DROPPED_TEXT_WORDS",
    "MERGED_FRAGMENTS",
    "MERGE_AUDIBLE",
    "MERGE_BOUND_NAME",
    "MERGE_FRAGMENT_CHARS",
    "MERGE_FRAGMENT_SEQ",
    "MERGE_INFLIGHT_AGE_S",
    "MERGE_JOINED_CHARS",
    "MERGE_JOINED_WORDS",
    "MERGE_MAX_CHARS_KEY",
    "MERGE_SUPERSEDES_RUN_ID",
    "MERGE_VETO",
    "MERGE_WINDOW_S_KEY",
    "DROPPED_EMPTY_REASON",
    "DROPPED_PHASE_IDLE",
    "N_PRESENT",
    "N_PRESENT_FRESH",
    "QUEUED_DROPPED_EVENT",
    "QUEUED_DROPPED_READS",
    "QUEUED_DROPPED_WRITES",
    "ROOM_AGE_S",
    "SPEECH_CANCELLED_EVENT",
    "SPEECH_CANCELLED_READS",
    "SPEECH_CANCELLED_WRITES",
    "TURN_ADMITTED_EVENT",
    "TURN_ADMITTED_READS",
    "TURN_ADMITTED_WRITES",
    "TURN_COALESCED_EVENT",
    "TURN_COALESCED_READS",
    "TURN_COALESCED_WRITES",
    "TURN_DROPPED_EVENT",
    "TURN_DROPPED_READS",
    "TURN_DROPPED_WRITES",
    "TURN_ID",
    "TURN_KEY_RUN_ID",
    "TURN_MERGED_EVENT",
    "TURN_MERGED_READS",
    "TURN_MERGED_WRITES",
    "TURN_SEQ",
    "APP_RESTART_REQUESTED",
    "BODY_EVENTS",
    "BODY_DOA_EVENT",
    "BODY_HEAD_FOLLOW_EVENT",
    "BODY_MOTOR_FAULT_EVENT",
    "BODY_STATUS_STATE_KEY",
    "BODY_TONE_EVENT",
    "BODY_IMU_EVENT",
    "BODY_POSE_EVENT",
    "BODY_POSE_READS",
    "BODY_POSE_STATE_KEY",
    "BODY_POSE_WRITES",
    "BODY_TOUCH_EVENT",
    "BODY_GESTURE_EVENT",
    "BODY_MUTE_RELEASED_EVENT",
    "BODY_MUTE_BY_VOICE_EVENT",
    "BODY_MUTE_TAKEN_BACK_EVENT",
    "BODY_EMOTION_EVENT",
    "BODY_REST_EVENT",
    "CAMERA_HEAL_DECIDED_EVENT",
    "CAMERA_HEAL_OUTCOME_EVENT",
    "DAEMON_STOPPED_APP_EVENT",
    "BODY_SFX_EVENT",
    "BODY_SFX_SUPPRESSED_EVENT",
    "BODY_SPEAKER_EVENT",
    "BODY_SPEAKER_PLAYED_S",
    "BODY_SPEAKER_SAMPLES_OUT",
    "BODY_SPEAKER_WINDOW_BASE",
    "BODY_GAZE_ASIDES_EVENT",
    "BODY_GAZE_HOLD_EVENT",
    "GAZE_ASIDES_BAND_ERROR",
    "GAZE_ASIDES_DEFERRED",
    "GAZE_ASIDES_FIELDS",
    "GAZE_ASIDES_FOR_S",
    "GAZE_ASIDES_NO_BAND",
    "GAZE_ASIDES_TAKEN",
    "GAZE_ASIDES_TOTAL",
    "GAZE_ASIDES_UNWIRED",
    "GAZE_ASIDES_WINDOW_S",
    "GAZE_ASIDES_WINDOWS",
    "GAZE_ASIDES_WRITES",
    "GAZE_HOLD_ARM",
    "GAZE_HOLD_EDGE",
    "GAZE_HOLD_EPISODE",
    "GAZE_HOLD_EXPIRED",
    "GAZE_HOLD_FLAG",
    "GAZE_HOLD_GLANCES",
    "GAZE_HOLD_ENDED",
    "GAZE_HOLD_LEFT_S",
    "GAZE_HOLD_REASON",
    "GAZE_HOLD_REASON_CONVERSATION",
    "GAZE_HOLD_REASON_LOOK",
    "GAZE_HOLD_RELEASE",
    "GAZE_HOLD_WRITES",
    "BODY_GAZE_DROP_EVENT",
    "GAZE_DROP_BLIND_POLLS",
    "GAZE_DROP_DROPPING",
    "GAZE_DROP_FOR_S",
    "GAZE_DROP_FRAME_WHO",
    "GAZE_DROP_OFFERED",
    "GAZE_DROP_PASSED",
    "GAZE_DROP_POLICY",
    "GAZE_DROP_POLICY_WHO",
    "GAZE_DROP_POLLS",
    "GAZE_DROP_REFUSED",
    "GAZE_DROP_TRANSITIONS",
    "GAZE_DROP_WRITES",
    "SFX_SUPPRESSED",
    "SFX_SUPPRESSED_CLOBBERED",
    "SFX_SUPPRESSED_SPEAKING",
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
    "FETCH_FAIL_CLASSES",
    "FETCH_FAIL_REFUSED",
    "FETCH_FAIL_UNREACHABLE",
    "HEAD_FETCH_ATTEMPTS",
    "HEAD_FETCH_CLASS",
    "HEAD_FETCH_RECOVERED",
    "HEAD_FETCH_RECOVERED_WRITES",
    "HEAD_FETCH_SECONDS",
    "HEAD_FETCH_SINCE",
    "HEAD_FETCH_SKIPPED",
    "CAMERA_RECOVERED",
    "CAMERA_RECOVERY",
    "CAMERA_WAYBACK",
    "EVENT",
    "GENERIC_KEYS",
    "HEALTH_DECODE_PACING",
    "HEALTH_GATES",
    "HEALTH_INTEGRATIONS",
    "HEALTH_MIND",
    "HEALTH_TOOLS",
    "HEALTH_REWARM",
    "HEALTH_RECALL",
    "HEALTH_REALIGN",
    "HEALTH_PRELUDE",
    "HEALTH_PREFIX_WARM",
    "HEALTH_PREFIX_WARM_PERIODIC",
    "HEALTH_PREFIX_TOOLS",
    "HEALTH_PREFIX_TOKENS",
    "HEALTH_PREFIX_BLOCK",
    "HEALTH_READS",
    "HEALTH_SESSION_ID",
    "HEALTH_STATUS",
    "HEALTH_VERSION",
    "HEALTH_VOICE",
    "HEALTH_WRITES",
    "HEALTH_ENGINE_VERIFICATION_ADDS",
    "HEALTH_MIND_INNER_LIFE_ADDS",
    "HEALTH_MIND_GOALS_KEYS",
    "HEALTH_MIND_INTERESTS_KEYS",
    "HEALTH_CONTEXT_SEAL_KEYS",
    "HEALTH_GATEWAY_CLIP_RING_KEYS",
    "HEALTH_ENGINE_KEYS",
    "HEALTH_GATEWAY_POOL_KEYS",
    "LINTED",
    "DIARIZATION_EVENT",
    "MIC_INGEST_EVENT",
    "MARKS_MIC",
    "LINTED_EVENTS",
    "MARKS_ANCHOR",
    "MARKS_ANCHOR_TS",
    "MARKS_CHAIN",
    "MARKS_MS",
    "MARKS_PCM_BYTES",
    "MARKS_PCM_SECONDS",
    "MARKS_SAMPLE_RATE",
    "MARKS_TRANSCRIPT_CHARS",
    "MARKS_TRANSCRIPT_WORDS",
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
    "KEY_RUNG_PREFIXES",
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
    "MIND_INNER_LIFE_STATE_KEY",
    "MIND_LAST_THOUGHT",
    "MOOD_STATE_KEY",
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
    "SPEECH_CHUNKS",
    "SPEECH_OUTCOMES",
    "SPEECH_OUTCOME",
    "SPEECH_OUTCOME_READS",
    "SPEECH_OUTCOME_WRITES",
    "SPEECH_SPOKEN_MS",
    "STORE_UPGRADED",
    "SURFACES",
    "SYSTEM_SHA",
    "WARM_CACHE_HITS",
    "WARM_CACHE_QUERIES",
    "WARM_PERIODIC",
    "WARM_SEALED_TAIL",
    "WARM_TAIL_FALLBACK",
    "WARM_TRIGGER",
    "UNCACHED_DERIVED",
    "UNCACHED_DERIVED_FROM",
    "UNCACHED_DERIVED_TTFT",
    "ABORTED_IN",
    "ABORTED_IN_WAITING",
    "ABORTED_IN_IN_FLIGHT",
    "ABORTED_BY",
    "ABORTED_BY_PREEMPT",
    "STRUCTURED",
    "STRUCTURED_SCHEMA",
    "STRUCTURED_CONSUMER",
    "STRUCTURED_CUT_OFF",
    "FINISH_LENGTH",
    "WARM_UNCACHED",
    "WARM_UNCACHED_CLEAN",
    "SYSTEM_SHA_CHARS",
    "system_sha",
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
    "TICK_STORE",
    "TICK_SUMMARY_READS",
    "TICK_SUMMARY_WRITES",
    "TICK_TICKS",
    "TICK_WINDOW_S",
    "TICK_HEAD_ATTEMPTS",
    "TICK_HEAD_BACKOFF_S",
    "TICK_HEAD_FAILURES",
    "TICK_HEAD_FAIL_CLASS",
    "TICK_HEAD_FETCH",
    "TICK_HEAD_FETCH_WRITES",
    "TICK_HEAD_OUTAGE_S",
    "TICK_HEAD_OUTAGE_SINCE",
    "TICK_HEAD_SKIPPED",
    "YAW_DIST_BUCKET_KEYS",
    "YAW_DIST_KEYS",
    "YAW_DIST_N",
    "TURN_MARKS_EVENT",
    "TURN_MARKS_READS",
    "MARKS_CLIP_PATH",
    "MARKS_TURN_STARTED_UTC",
    "MARKS_SECOND_PASS_BOUND",
    "MARKS_SECOND_PASS_FIRST_PARTIAL_S",
    "MARKS_SECOND_PASS_PRE_ROLL_S",
    "MARKS_SECOND_PASS_RULE",
    "MARKS_FIRST_TEXT",
    "MARKS_FROM_PARTIAL",
    "MARKS_BECAME",
    "MARKS_BECAME_WHY",
    "BECAME_ADMITTED",
    "BECAME_MERGED",
    "BECAME_OVERHEARD",
    "BECAME_DROPPED",
    "BECAME_EMPTY",
    "BECAME_VALUES",
    "BECAME_WHY_NO_WORDS",
    "MARKS_SECOND_TEXT",
    "MARKS_FIRST_PASS_LOST",
    "MARKS_SECOND_PASS_CHARS",
    "MARKS_SECOND_PASS_CLIP_S",
    "MARKS_SECOND_PASS_LEAD_S",
    "MARKS_SECOND_PASS_MODEL",
    "MARKS_SECOND_PASS_REASON",
    "MARKS_SECOND_PASS_VAD_PEAK",
    "MARKS_SECOND_PASS_MS",
    "MARKS_SECOND_PASS_STATUS",
    "MARKS_SECOND_PASS_TRUNCATED",
    "MARKS_FIRST_HEARD_ANCHOR",
    "MARKS_SPEECH_END_KEY",
    "MARKS_SPEECH_END_TO_FIRST_HEARD",
    "MARKS_STREAMING_CHARS",
    "MARKS_STT_SOURCE",
    "MARKS_TEXTS_DIFFER",
    "PLAYED_MS_PI",
    "TURN_MARKS_WRITES",
    "TURN_CUT_EVENT",
    "TURN_CUT_READS",
    "TURN_CUT_WRITES",
    "CUT_COMMIT_INDEX",
    "CUT_COMPLETE",
    "CUT_FIRST_AT_S",
    "CUT_FRAMES",
    "CUT_FRAME_S",
    "CUT_PARTIAL",
    "CUT_PARTIAL_CHARS",
    "CUT_PARTIAL_WORDS",
    "CUT_POST_S",
    "CUT_POST_HAVE_S",
    "CUT_PRE_S",
    "CUT_PRE_HAVE_S",
    "CUT_PROB",
    "CUT_RECOMMITS",
    "CUT_RMS",
    "CUT_RMS_SCALE",
    "CUT_SAMPLE_RATE",
    "CUT_SHORT",
    "CUT_TURN_MARKS_ID",
    "CUT_VAD",
    "CUT_VAD_THRESHOLD",
    "CUT_WORD_END_S",
    "CUT_WORD_START_S",
    "CUT_RUN_ID",
    "CUT_SESSION_ID",
    "CUT_SOCKET_ID",
    "CUT_CLIENT_MSG_ID",
    "CUT_REASON",
    "WAKE",
    "TOOL_LOOP_SOURCE",
    "TOOL_LOOP_EVENT",
    "TOOL_LOOP_EVENT_KEY",
    "TOOL_LOOP_RUN_ID",
    "TOOL_LOOP_CALLS",
    "TOOL_LOOP_OPENS_WITH_PROMISE",
    "TOOL_LOOP_REFUSED_READ_ONLY",
    "TURN_ROLE_HIS",
    "HIS_TURN_SOURCES",
    "TURN_SUPERSEDED_BY",
    "is_superseded",
    "is_his_words",
    "TOOL_LOOP_WRITES",
    "TOOL_LOOP_READS",
    "SWALLOWED_SOURCE",
    "SWALLOWED_WRITER",
    "DECISION_EVENT",
    "DECISION_EVENT_KEY",
    "DECISION_SOURCE",
    "FLOOR_INERT_EVENT",
    "FLOOR_INERT_ROW_KEYS",
    "DECISION_CONSUMED",
    "DECISION_KIND",
    "DECISION_REGEX_HIT",
    "DECISION_KIND_WORTH",
    "DECISION_KIND_RESPONSE",
    "DECISION_KIND_ADDRESSED",
    "DECISION_KIND_DISMISSAL",
    "DECISION_KIND_VERDICT",
    "DECISION_KINDS",
    "DECISION_WRITES",
    "SWALLOWED_EXCEPTION_EVENT",
    "SWALLOWED_SITE",
    "SWALLOWED_SITE_PREFIX_WARM",
    "SWALLOWED_SITE_MIND_ATTACH",
    "SWALLOWED_SITE_NIGHTLY_ATTACH",
    "SWALLOWED_SITE_SCROBBLER_SOURCE",
    "SWALLOWED_SITE_BRIEFING_FAMILY_BOOT",
    "SWALLOWED_SITE_WARM_OUTER",
    "SWALLOWED_SITE_HISTORY_RESEAL",
    "SWALLOWED_SITE_HISTORY_ROW",
    "SWALLOWED_SITE_GATE_ADDRESSING",
    "SWALLOWED_SITE_GATE_DISMISSAL",
    "SWALLOWED_SITE_GATE_MUTE",
    "SWALLOWED_SITE_GATE_ADDRESSED",
    "SWALLOWED_SITES",
    "SWALLOWED_EXC_TYPE",
    "SWALLOWED_EXC_SHA8",
    "SWALLOWED_SINCE_START_S",
    "SWALLOWED_SESSION_ID",
    "SWALLOWED_WRITES",
    "SWALLOWED_READS",
    "Surface",
    "BRIEFING_PER_SOURCE",
    "BRIEFING_PER_SOURCE_KEYS",
    "BRIEFING_KIND_RSS",
    "BRIEFING_KIND_WEATHER",
    "BRIEFING_KIND_ICAL",
    "BRIEFING_SOURCE_HOST",
    "BRIEFING_SOURCE_KIND",
    "BRIEFING_SOURCE_OK",
    "BRIEFING_SOURCE_STATUS",
    "BRIEFING_SOURCE_ITEMS",
    "BRIEFING_SOURCE_WAITED_S",
    "BRIEFING_SOURCE_RETRIED",
    "BRIEFING_SOURCE_ELAPSED_S",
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
# MIRRORED FROM `perception/row_keys.py`. Held equal by
# `tests/rules/test_row_keys.py`; change one and change the other.
# =====================================================================

EVENT = "event"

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
CAMERA_FAULT = "camera_fault"
CAMERA_RECOVERED = "camera_recovered"

# ----------------------------------------------------------------- task 229
# MIRRORED from `perception/row_keys.py`, where the writer and the full
# reasoning live, and held equal to it by
# `tests/rules/test_row_keys.py::test_the_two_keys_modules_agree`.
#
# THE HEAD FETCH'S RECOVERY ROW. `HeadFetcher.fetch` wrote one
# `swallowed_exception` row per FAILED ATTEMPT with no backoff: measured on the
# live store, 785 rows a minute while the Pi's OS was up with its app down
# (the failure is instant) and 24 a minute once it was powered off (the 3.0 s
# timeout paced it), 38,969 rows all-time at that one site, every row carrying
# the same class and the same site. Task 229 gives the fetch a bounded backoff
# and writes the episode on two rows: the OPENING edge stays the existing
# `swallowed_exception` row, now once per outage instead of once per attempt,
# and the CLOSING edge is this one.
#
# WHY A NEW EVENT RATHER THAN A WIDER SWALLOW ROW: `SWALLOWED_WRITES` is
# exactly seven keys and is one design shared with THIS module's half of it --
# same event name, same keys, `source` telling them apart -- so widening it
# would change a row the gateway also writes; and the closing edge is a
# SUCCESS, with no exception to swallow.
#
# WHY IT IS NOT `CAMERA_RECOVERED`, the same edge one layer up: that row fires
# only after `dark_after_s` 15 s, so a shorter outage produces fetch failures
# and no camera row at all, and it describes the CAMERA's state where this
# describes the FETCH's exception class and attempt count. Measured for the
# 2026-10-19 episode: 679 swallow rows beside 15 `camera_fault` and 0
# `camera_recovered`, all one event.
HEAD_FETCH_RECOVERED = "head_fetch_recovered"

#: Which failure the backoff was holding, one of `FETCH_FAIL_CLASSES`. Spelled
#: `fail_class` and not a bare `class`, which is one generic word in a store
#: read by hand with `json_extract` all night.
HEAD_FETCH_CLASS = "fail_class"
#: The first failed attempt of the outage, ISO.
HEAD_FETCH_SINCE = "since"
#: Its length in seconds at recovery, so no reader subtracts.
HEAD_FETCH_SECONDS = "seconds"
#: Attempts MADE during the outage. On 2026-10-19 the live code made 678 in
#: 183 s where this rule makes about 20.
HEAD_FETCH_ATTEMPTS = "attempts"
#: Ticks the backoff DECLINED. The denominator of the saving.
HEAD_FETCH_SKIPPED = "skipped"

HEAD_FETCH_RECOVERED_WRITES: frozenset[str] = frozenset({
    EVENT, HEAD_FETCH_CLASS, HEAD_FETCH_SINCE, HEAD_FETCH_SECONDS,
    HEAD_FETCH_ATTEMPTS, HEAD_FETCH_SKIPPED,
})

#: THE TWO FAILURE CLASSES, and the classifier that produces them is TOTAL.
#: Brief 229 calls them "absent against refused"; the second word here is
#: `unreachable` because FOUR exception types have reached this site all-time
#: (37,072 `ConnectionRefusedError`, 1,516 `TimeoutError`, 372 `OSError`, 9
#: `ConnectionResetError`) and every one is an `OSError` subclass, so "absent"
#: would be a claim the class cannot support: a reset is the app dying
#: mid-connection with the Pi still on. `ConnectionRefusedError` is the one
#: separable case -- something answered and said no, so the host is up and the
#: attempt cost no timeout -- and everything else, seen or not yet seen, is
#: `unreachable`. One named type and a default, so there is no NULL bucket for
#: a fifth type to fall into.
FETCH_FAIL_REFUSED = "refused"
FETCH_FAIL_UNREACHABLE = "unreachable"
FETCH_FAIL_CLASSES: tuple[str, ...] = (FETCH_FAIL_REFUSED, FETCH_FAIL_UNREACHABLE)
APP_RESTART_REQUESTED = "app_restart_requested"
APP_RESTART_SUPPRESSED = "app_restart_suppressed"

# ----------------------------------------------------------------- brief 275
# MIRRORED from `perception/row_keys.py`, where the writer and the full
# reasoning live, and held equal to it by
# `tests/rules/test_row_keys.py::test_the_two_keys_modules_agree`.
#
#: BRIEF 275 STEP 2's ROW, one per rung ATTEMPTED of perception's camera
#: recovery ladder. ONE SUFFIX FROM `CAMERA_RECOVERED` AND A DIFFERENT ROW:
#: that one is the camera's own return, this one is what the box DID about it,
#: and only this one carries `rung`.
CAMERA_RECOVERY = "camera_recovery"

#: `tools/camera_wayback.sh`'s own row -- its `EVENT=` assignment, "the one
#: spelling of the row's event name" (`tools/camera_wayback.sh:93`, blob
#: 92bea8a903a675149498fb80d4db5e8075957906). Written by the hand tool since
#: task 272 and declared in neither key module until brief 275's 2026-10-25
#: 11:02Z amendment said to declare it in both.
CAMERA_WAYBACK = "camera_wayback"

WAKE = "wake"
RETIRED_WRITE_SUMMARY = "retired_write_summary"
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

#: TASK 242: THE LADDER'S PREFIXES, HIGHEST RUNG FIRST, AS DATA.
#:
#: **WHY A THIRD SPELLING EXISTS AND IS DECLARED RATHER THAN TYPED.**
#: `people.key_rung` is the ladder's owner and the brain must not import
#: `perception`, so the brain's decider cannot call it. Before 242 the brain
#: spelled two of the three prefixes a third time in `tools/enrolment.py`
#: (`ANON_KEY_PREFIX`, `ID_KEY_PREFIX`, with no `tr:`) and the social layer
#: compared no rung at all -- which is how `anon:450ed9` came to outrank
#: `id:Ryan` in `best_focus` for a house with one man in it.
#:
#: **DECLARED HERE AND NOT MIRRORED INTO `perception/row_keys.py`**, which is
#: a deliberate deviation from the two-modules rule: perception already HOLDS
#: the ladder, in `people._RUNGS` behind `key_rung`, so a copy on that side
#: would be a fourth spelling with no reader there -- the no-reader fault from
#: the declaration end. The pin is therefore against the OWNER rather than a
#: mirror: `test_the_rung_prefixes_are_the_ladders_own_order` drives
#: `people.key_rung` and `rows.key_rung` over these prefixes and requires the
#: same ORDER from both, the `ROSTER_STATUS_UNKNOWN_STABLE` arrangement (one
#: fact, several spellings, one test that cannot let them drift) aimed one
#: step closer to the thing that would be a fault.
#:
#: **ORDER IS THE DECLARATION.** Index 0 is the strongest handle, so a reader
#: ranks by position and never by a number it has to keep in step with
#: perception's. A key matching none of them is weaker than all of them (the
#: `-1` of `key_rung`, for the same reason: this feeds a comparison, not an
#: exception).
KEY_RUNG_PREFIXES: tuple[str, ...] = ("id:", "anon:", "tr:")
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
# MIRRORED from `perception/row_keys.py`, where the writer and the full
# reasoning live, and held equal to it by
# `tests/rules/test_row_keys.py::test_the_two_keys_modules_agree`. `brain` must
# not import `perception` and `perception` may take no dependency, so the
# declaration is written twice by contract -- which is why a new row key lands
# in both modules in ONE COMMIT (CLAUDE.md).
#
# WHAT THEY ARE. The median yaw ratio that `track.ATTENTION_YAW_MAX` is a
# threshold on was published on NO surface until 2026-10-19: not on this row
# (the flag only), not in any perception ledger row, not on `room_now`, not on
# the scene, not on `/health`, not in `faces.json`. It lived as a local in
# `Track._update_attention`, so the 31 attentive episodes measured on
# 2026-10-18 could not be re-cut at a tighter cone and a live sample had
# nothing to sample. RYAN-DECISIONS 93 narrows the cone from a DAY of his real
# desk posture on a threshold table at 0.30 / 0.25 / 0.20; these fields are
# what make that table buildable.
#
# IT IS A RATIO, NOT A COORDINATE: dimensionless, on rules 3's scale
# ("~0.3 at 30 deg, ~0.5 at 45 deg, ~0.8 at 60 deg"). No bearing, bbox,
# landmark, raw yaw angle or pose is published anywhere by this change.
#
# ABSENT IS `None` WITH `prior_yaw_n` 0, written unconditionally. A reader that
# defaults a missing field cannot tell "nothing measured" from a perfectly
# frontal head's legitimate 0.0 -- the getattr-default fault -- so the key is
# always present and the count is the independent second witness.

#: The decision-window median THIS flip's comparison acted on (over
#: `ATTENTION_WINDOW_S` 1.5 s). NOT the figure to cut a threshold table on: at
#: a flip the median is pinned NEAR THE BAR by construction, so a table cut on
#: this column would measure the bar and not his posture. It is on the row
#: because it says what the comparison saw.
ATTENTIVE_FLIP_YAW_MEDIAN = "yaw_median"

#: THE PER-EPISODE MEDIAN, and the one figure the threshold table reads: the
#: median of the per-tick decision-window medians over the state interval that
#: just ENDED, mirroring `ATTENTIVE_FLIP_PRIOR_S`'s interval exactly. It
#: EXCLUDES the readings act two's away-hold ignored, or it would be a figure
#: about the debounce (measured before it shipped: a 6 s look followed by a
#: sustained look-away read 0.8, the away value, instead of 0.1).
ATTENTIVE_FLIP_PRIOR_YAW_MEDIAN = "prior_yaw_median"

#: The denominator of the field above, on the row: a median over 7 samples (a
#: 0.89 s episode at the 8 Hz tick) and one over 2,250 are different claims. 0
#: exactly when the median is `None`, which is what makes ABSENT
#: distinguishable from a measured 0.0 by a second, independent field.
ATTENTIVE_FLIP_PRIOR_YAW_N = "prior_yaw_n"

#: THE ROW'S SHAPE VERSION, and the reason it exists is the COUNTER-MEANING
#: RULE: task 227 act two gives the flag a minimum away-time
#: (`track.ATTENTION_AWAY_MIN_S` 10.0 s), so this series' EPISODE BOUNDARIES
#: move -- a drop and a return inside the debounce is now one episode where it
#: used to be two, and `prior_s` on a flip away includes the held debounce. A
#: series whose meaning changes under its own name is renamed or carries the
#: version at which the meaning turned (CLAUDE.md); renaming this event would
#: retire the series' whole history and every reader of the name.
#:
#: The form is the one `ONSET_VERSION`/`ONSET_SCHEMA` and
#: `SPEAKING_VERSION`/`SPEAKING_SCHEMA` already use in this module, with
#: `perception/persons_store.py`'s rule for when it moves: "bumped when a field
#: changes meaning, never when one is added". A row with NO `version` key is a
#: pre-227 row; version 1 is never written, because the pre-227 writer wrote no
#: version at all and claiming 1 for those rows would be a claim about rows
#: this code never touched.
ATTENTIVE_FLIP_VERSION = "version"
ATTENTIVE_FLIP_SCHEMA = 2

#: Every key `perception/people.py:PeopleModel._attention_flips` puts in the
#: row's `detail`. `key`, `identity` and `pid` are the `Event`'s own columns,
#: not detail keys, and are not here.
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

ROOM_STATE_KEY = "room_now"

#: `state.mind.mood`, the row `mind/mood.py` writes on every mood tick
#: (`STATE = "mind.mood"`, `mind/src/mind/mood.py:56`). TASK 43 PART B.4: the
#: converge push read `state.mood` and the mood loop has only ever written
#: `state.mind.mood`, so `ConvergeState._mood_frame` returned None on every
#: connect since the mind landed -- the reader-with-no-writer fault this repo
#: has now hit three times (task 34's `pcm_sec`, task 35's
#: `present_duration_s`). The rule it breaks is CLAUDE.md's: "a reader and a
#: writer share the key as one constant, never as two strings". This is that
#: constant on the reading side; `tests/rules/test_body_mood_converge.py`
#: pins it EQUAL to `mind.mood.STATE`, so the two can never drift again
#: without a red test. `brain/context/self_block.py` reads the same row and
#: now takes the key from here.
MOOD_STATE_KEY = "mind.mood"

#: **BRIEF 330: `state.mind.inner_life`, read by the PROMPT.** The row
#: `brain/mind_loop/inner_life.py` writes (`STATE = "mind.inner_life"`), and
#: `MIND_LAST_THOUGHT` is the key on it that the pass's closing line lands
#: under (`inner_life.LAST_THOUGHT`).
#:
#: They are here, on the reading side, for `MOOD_STATE_KEY`'s recorded reason
#: and by its precedent: `brain/context/` renders from the store and **never
#: imports the mind** (`blocks.py`'s rule, and `mind/pyproject.toml` declares
#: no dependencies either way), so reader and writer share a declared constant
#: rather than two string literals -- the fault family this module exists
#: against (task 34's `pcm_sec`, task 35's `present_duration_s`, task 43's
#: `state.mood`: three readers with no writer).
#: `tests/rules/test_330_the_last_thought_in_the_next_prompt.py` drives the
#: reader over a row the WRITER wrote, which is the other half of the rule.
MIND_INNER_LIFE_STATE_KEY = "mind.inner_life"
MIND_LAST_THOUGHT = "last_thought"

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

# ---- `room_now.gist` -- perception's `gist.GistStage.fold` -----------
#
# MIRRORED FROM `perception/row_keys.py`, like every other name here: the brain
# must not import perception, so the declaration is written twice and
# `tests/rules/test_row_keys.py::test_the_two_keys_modules_agree` is what keeps
# the two halves one declaration. Task 132 added the last two and learned the
# rule the hard way -- eight reds on a gate, from adding them to one side.
#
# The brain READS these (`context/blocks._gist_line` renders `text`); nothing
# here writes them.

#: The SENTENCE and nothing but it: perception parses task 132's two structured
#: lines off before publishing, because this is the key that reaches the model.
GIST_TEXT = "text"
GIST_TS = "ts"
GIST_AGE_S = "age_s"
GIST_TIER = "tier"
GIST_ETAG = "etag"
#: TASK 132 B2. The CONFIRMED activity (two consecutive gists agreeing), one of
#: perception's closed `gist.ACTIVITIES`, and the last good gist's
#: interruptibility in [0, 1] or `None`. Siblings of `text`, never inside it.
#: NOTHING IN THE BRAIN READS THEM YET: B1's scene carries `activity` and
#: `interruptible` slots at `unknown`, and wiring them to this fold is its own
#: step, not this task's.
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

ROOM_NOW_READS: frozenset[str] = frozenset({
    ROOM_TS, ROOM_CAMERA_OK, ROOM_PEOPLE, ROOM_UNKNOWNS, ROOM_NAMES, ROOM_GAZE,
    ROOM_CAMERA, ROOM_CAMERA_DARK_S, ROOM_CAMERA_FROZEN_S, ROOM_FRAME_AGE_S,
    ROOM_LAST_FRAME_TS, ROOM_LAST_PRESENT_TS, ROOM_N_PRESENT,
    ROOM_IDENTITY_STATES, ROOM_ROSTER, ROOM_ROSTER_FRAME, ROOM_EVENTS,
    ROOM_LIGHTING, ROOM_GIST, ROOM_OBJECTS, ROOM_DOING, ROOM_ANON_SUPPRESSED,
    ROOM_OBJECT_ALIASES, ROOM_OBJECT_RELATIONS,
})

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
#: Task 35 B.4, and one of Part J's three regression tests: the replay read
#: `present_duration_s` here for two tasks and printed a pass over an empty
#: list. See `perception/row_keys.py` for the whole of it.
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
#: TASK 39 PART F.3, mirrored from `perception/row_keys.py`. The tick's own
#: store client's health on the row a reader already has: `calls`, `failures`,
#: `consecutive_failures`, `ok`, `last_ok_ts`, `last_failure`. It exists
#: because on 2026-09-14/15 perception dropped 153,876 `state[room_now]` writes
#: and reported nothing but a per-tick WARNING, so `state.room_now` froze for
#: seventeen hours at `camera_ok: false` while the camera was fine.
TICK_STORE = "store"

# ----------------------------------------------------------------- task 229
# THE HEAD FETCH'S COUNTER, MIRRORED. A TOP-LEVEL `tick_summary` key and not a
# stage counter, and the reason is structural: the ingest is NOT in
# `PerceptionTick.stages` (`perception/src/perception/tick.py`'s
# `PerceptionTick.tick()` calls `self.ingest.poll()` directly,
# before the stage loop), so the `stage_counters` walk cannot see it however
# its counters are shaped. The tick holds the ingest by name, which is why
# `camera`, `camera_ok`, `decoder`, `connection` and `store` are already
# top-level keys lifted off it. Being outside `counters` it may also carry a
# non-scalar, which is what the outage's START needs: an instant is not a
# counter, and `TICK_LAST_FRESH_TS` is already an ISO instant at this level.
#
# TOTALS AND GAUGES ON ONE OBJECT, LABELLED: `attempts`, `skipped` and
# `failures` are THIS WINDOW's and reset when the row is written; `backoff_s`,
# `fail_class`, `outage_since` and `outage_s` are gauges read at write time and
# are never differenced across rows.
TICK_HEAD_FETCH = "head_fetch"

#: Attempts MADE this window (about 840 in a healthy 60 s at `pull_hz` 14.0).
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
#: Attempts this window that raised.
TICK_HEAD_FAILURES = "failures"
#: The delay now in force, seconds; 0.0 when nothing is held back.
TICK_HEAD_BACKOFF_S = "backoff_s"
#: The class being held, or `None` outside an outage -- `None` and never `""`,
#: which sqlite3's shell renders identically.
TICK_HEAD_FAIL_CLASS = "fail_class"
#: The current outage's first failed attempt, ISO, or `None`. STAMPED ONCE
#: WHEN THE OUTAGE OPENS AND STORED, never derived at read time: `summary_row()`
#: is read more than once and a published instant that differs between two
#: reads of one row is a lying row. `TICK_HEAD_OUTAGE_S` beside it IS derived,
#: because an age is supposed to grow. `since + outage_s` is not an instant a
#: reader should compute -- the stamp is wall, the age monotonic, and the row's
#: own `ts` says when it was written.
TICK_HEAD_OUTAGE_SINCE = "outage_since"
#: Its length at this row, seconds, or `None`.
TICK_HEAD_OUTAGE_S = "outage_s"

#: The sub-object's keys, so a round trip can assert the writer's dict EQUALS
#: them -- the `*_WRITES` discipline one level down, which `faults` and `store`
#: do not have.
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
# THE YAW-RATIO DISTRIBUTION, AND WHERE ON THE ROW IT LIVES. MIRRORED from
# `perception/row_keys.py`.
#
# These are NOT top-level `tick_summary` keys and are deliberately absent from
# `TICK_SUMMARY_WRITES`, which the round trip asserts EQUALS the top-level keys
# the writer produces. They live one level down, at
# `tick_summary.stage_counters.persons.<key>`, which is where
# `perception/tick.py:PerceptionTick.stage_counters` puts any stage's
# `counters` dict -- scalars only, by that method's documented contract, which
# is why the bands are flat integers and not a nested object.
#
# READ THEM WITH `json_each`, NEVER `json_extract` (CLAUDE.md, the
# key-looks-like-a-path entry): `stage_counters` holds `persons` as a key with
# no dot, but its siblings `persons.tracker` and `persons.ledger` carry literal
# dots on the same row, and a reader that guesses a path there gets NULL for
# ever.
#
# WHAT A READER DOES WITH THEM. The bands are Ryan's own threshold-table values
# (0.30 / 0.25 / 0.20) plus today's enter bar 0.35 and hysteresis bar 0.47, so
# "how many of his readings would a 0.25 cone have called attentive" is
# `yaw_le_020 + yaw_le_025` over `yaw_n`, with no interpolation and no second
# definition of the bar. The counts are CUMULATIVE FOR THE LIFE OF THE PROCESS,
# like every other stage counter on this row, so a window is the newest row's
# counts minus an earlier row's OF THE SAME PROCESS (`tick_started` /
# `tick_stopped` on the row stream say which child wrote a row).
#
# `yaw_n` 0 with every band 0 is ABSENT -- a process that computed no median,
# nobody in frame or every track under `ATTENTION_MIN_SAMPLES` -- and is
# distinguishable from a frontal-head reading, which puts `yaw_n` at 1 or more
# with the count in `yaw_le_020`.

#: How many decision-window medians have been tallied, over every track. The
#: DENOMINATOR, without which a band count is not a distribution.
YAW_DIST_N = "yaw_n"

#: The bands, in `track.YAW_DIST_EDGES` order. Held equal to
#: `track.YAW_BUCKET_NAMES` (where the medians are tallied) by
#: `tests/rules/test_person_attentive_flip.py`.
YAW_DIST_BUCKET_KEYS: tuple[str, ...] = (
    "yaw_le_020", "yaw_le_025", "yaw_le_030",
    "yaw_le_035", "yaw_le_047", "yaw_gt_047")

#: Every key the yaw distribution contributes to
#: `tick_summary.stage_counters.persons`.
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

TICK_SUMMARY_READS: frozenset[str] = frozenset({
    EVENT, TICK_WINDOW_S, TICK_TICKS, TICK_FRAMES_IN, TICK_FRAMES_FRESH,
    TICK_IN_HZ, TICK_FRESH_HZ, TICK_STAGES, TICK_STAGE_COUNTERS, TICK_FAULTS,
    TICK_CAMERA, TICK_CAMERA_OK, TICK_LAST_SEQ, TICK_DECODER,
    TICK_DECODER_DEVICE, TICK_CONNECTION, TICK_STORE,
    #: TASK 229 step 4's publish read is the first reader.
    TICK_HEAD_FETCH,
})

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
    # window's terms -- a scalar beside the other five, so a reader already
    # counting faults counts this one without learning a new shape.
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
#: BRIEF 655. `state.body_status`, replaced by every v2 `status` frame that
#: carries any of brief 655's readings (contract 3.10): the motors' error
#: flags, the frozen-head watch, the send limiter's episodes, body-follow's
#: counters, the touch switch and its counters, the last emotion, the eyes'
#: state and colour, the last tone. Written by `brain/body/telemetry.py:
#: BodyTelemetry.note_status`; one row of current values, never a history.
BODY_STATUS_STATE_KEY = "body_status"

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
# `GET /health` -- `brain/app.py:Brain.health`
# =====================================================================

HEALTH_STATUS = "status"
HEALTH_VERSION = "version"
HEALTH_SESSION_ID = "session_id"
HEALTH_VOICE = "voice"
HEALTH_MIND = "mind"
HEALTH_DECODE_PACING = "decode_pacing"
#: Task 40, 2026-09-17: `{"enabled": bool, "budget": int}` -- reasoning on the
#: interactive turn and vLLM's `thinking_token_budget`, read off the ENGINE so
#: it is what the process sends. NOT in `HEALTH_READS`: tonight's reader is a
#: person running `curl .../health` after the restart to see whether the flag
#: is live, and declaring a read nobody makes is what this module exists to
#: stop.
HEALTH_THINKING = "thinking"
HEALTH_INTEGRATIONS = "integrations"
HEALTH_TOOLS = "tools"
HEALTH_GATES = "gates"
HEALTH_RECALL = "recall"
HEALTH_REALIGN = "realign"
HEALTH_PRELUDE = "prelude"
HEALTH_REWARM = "rewarm"
HEALTH_PREFIX_TOKENS = "prefix_tokens"
HEALTH_PREFIX_BLOCK = "prefix_block"
HEALTH_PREFIX_TOOLS = "prefix_tools"
HEALTH_PREFIX_WARM = "prefix_warm"
#: TASK 46 ITEM 3: the periodic warm's own loop counters.
HEALTH_PREFIX_WARM_PERIODIC = "prefix_warm_periodic"
#: THE SOCIAL LAYER'S CENSUS, `MomentTask.describe()` under one key. Declared
#: here the same turn it was written, because `/health` is a SURFACE in this
#: module and an undeclared key fails
#: `test_the_writer_writes_exactly_what_is_declared[health]` -- which is exactly
#: what it did on the first receipt of this change, and is the whole point of
#: the surface being declared in a module rather than read off the row.
HEALTH_SOCIAL = "social"

#: Every key `Brain.health()` returns, asserted equal to the real thing by
#: `tests/rules/test_row_keys.py`.
#: BRIEF 426: the two keys `/health.engine_verification` carries ON TOP of the
#: verdict `compare_boot` returned -- the boot it describes and the number of
#: re-verifications since the brain's boot. Declared here, beside the
#: top-level set, because `HEALTH_WRITES` is an equality over TOP-LEVEL keys
#: and cannot see inside `engine_verification`; `tests/test_engine_reverify.py`
#: holds the block equal to it.
HEALTH_ENGINE_VERIFICATION_ADDS: frozenset[str] = frozenset({
    "engine_started_at", "reverified",
})

#: BRIEF 427 (a): the keys `/health.engine` carries -- 417's two traceback keys
#: and `container_source` (`env` | `lock`, where the engine's container name
#: came from). Nested, so declared beside `HEALTH_WRITES` the way 426 declared
#: `HEALTH_ENGINE_VERIFICATION_ADDS`;
#: `tests/rules/test_427_the_env_example_repinned.py` holds the block equal to it.
HEALTH_ENGINE_KEYS: frozenset[str] = frozenset({
    "boot_tracebacks", "boot_tracebacks_read", "container_source",
})

#: The 2026-12-03 pool fault: `/health.gateway.pool`, the Tier A pool's slots
#: held and its size (`ModelGateway.pool_health`). Nested, so declared beside
#: `HEALTH_WRITES` the way `HEALTH_ENGINE_KEYS` is;
#: `tests/contract/test_pool_his_turn_is_never_starved.py` holds it equal.
#: BRIEF 891: and httpx's own counts beside the slots (`pool.Pool.health`):
#: connections in use and idle, requests waiting, connections reaped; the
#: same keys on `/health.gateway.pool_b`, Tier B's pool.
HEALTH_GATEWAY_POOL_KEYS: frozenset[str] = frozenset({
    "in_use", "max", "conn_in_use", "conn_idle", "waiting", "reaped"})

#: BRIEF 429 (5): the key `/health.mind.inner_life` gains -- rows written with
#: `turns.source='inner_life'` since boot. Nested, so declared beside
#: `HEALTH_WRITES` the way 426 declared `HEALTH_ENGINE_VERIFICATION_ADDS`;
#: `tests/rules/test_429_an_inner_life_row_has_its_own_source.py` holds the
#: block equal to it.
#: BRIEF 465 (4) adds `spoke_instead`, the robot-day's passes that wrote no
#: grammar line.
HEALTH_MIND_INNER_LIFE_ADDS: frozenset[str] = frozenset({"rows_sourced", "spoke_instead"})

#: BRIEF 436: the keys `/health.context.seal` carries -- the tokens the
#: stable prefix's elastic span gave up at the installed seal (0 when none)
#: and the prompt file that owns the span (None without one). Nested, so
#: declared beside `HEALTH_WRITES` the way 426 declared
#: `HEALTH_ENGINE_VERIFICATION_ADDS`;
#: `tests/rules/test_436_the_seal_never_skips_a_block.py` holds it equal.
HEALTH_CONTEXT_SEAL_KEYS: frozenset[str] = frozenset({"elastic_trimmed", "elastic_span"})

#: BRIEF 437 (2): the keys `/health.gateway.clip_ring` carries (428's block,
#: plus `kept_no_speech` beside `writes`). Nested, so declared beside
#: `HEALTH_WRITES` the way 426 declared `HEALTH_ENGINE_VERIFICATION_ADDS`;
#: `tests/rules/test_437_a_clip_carries_its_turns_start.py` holds the block
#: equal to it.
HEALTH_GATEWAY_CLIP_RING_KEYS: frozenset[str] = frozenset({
    "enabled", "dir", "max_n", "max_mb", "count", "bytes", "last_write",
    "writes", "kept_no_speech", "failures", "removed",
})

#: BRIEF 454: the keys `/health.mind.goals` carries -- 324's knob and the
#: reach-out budget with its Self hint (`mind.reach_out.health`). Nested, so
#: declared beside `HEALTH_WRITES` the way 426 declared
#: `HEALTH_ENGINE_VERIFICATION_ADDS`;
#: `tests/rules/test_454_the_prompt_lets_the_robot_bring_up_a_want.py` holds it equal.
HEALTH_MIND_GOALS_KEYS: frozenset[str] = frozenset({"enabled", "reach_out"})

#: BRIEF 450 (6): the keys `/health.mind.interests` carries -- the active,
#: faded and self-referential counts, the top three and the last pass's date
#: (`mind.interests.health`). Nested, so declared beside `HEALTH_WRITES` the
#: way 426 declared `HEALTH_ENGINE_VERIFICATION_ADDS`;
#: `tests/rules/test_450_the_robot_has_interests.py` holds it equal.
HEALTH_MIND_INTERESTS_KEYS: frozenset[str] = frozenset({
    "active", "faded", "meta", "top", "last_pass",
})

HEALTH_WRITES: frozenset[str] = frozenset({
    #: TASK 252: the boot probes' re-attempt loop. Declared because
    #: `/health` is a SURFACE in this file and an undeclared top-level key
    #: fails `test_the_writer_writes_exactly_what_is_declared` -- which is
    #: exactly what it did on this change's first whole-tree run, the rule
    #: catching its author rather than a stranger.
    "boot_probes",
    #: BRIEF 862: Tier A at boot, the spell holding now, the work it owes.
    "boot_engine",
    "ambient", "console", "decode_pacing", "gates", "history", "history_reseed",
    "history_summary", "integrations", "mind", "nightly", "prefix_block",
    #: BRIEF 405: the filler measured once per tokenizer and the alignment
    #: search's counters (`align.alignment_health`).
    "prefix_alignment",
    #: TASK 360: `turn.echo_guard`, the post-tool re-say guard's record.
    "turn",
    "prefix_tokens", "prefix_tools", "prefix_warm", "prefix_warm_deferrals",
    #: BRIEF 383 (3): the tool count a turn sends, and whether the prefix's
    #: differs from it -- the 15-against-23 of 2026-11-07, on the surface.
    "turn_tools", "prefix_tools_differ",
    #: BRIEF 423: `gateway.offline_lines`, the fixed line when Tier A is down.
    "gateway",
    #: BRIEF 407: the one boot seal -- its tool count, families, the boot
    #: probes, and every family that moved the specs after it.
    "boot_seal",
    #: Task 96 B, and declared here rather than only written, because
    #: `/health` is a SURFACE in this file and an undeclared key on it
    #: fails `test_the_writer_writes_exactly_what_is_declared` -- which
    #: is what caught task 95 B.5's `speech_end_key`.
    "history_seal_deferrals",
    #: TASK 257: WHICH COPY OF EACH IDENTITY FILE THIS BRAIN IS RUNNING.
    #: `prompts/<NAME>.md` from the tree, or Ryan's override under the state
    #: directory, with the sha of what was LOADED. Declared because a reader
    #: asking "is the robot running his edit" must be able to answer it from
    #: the surface rather than by comparing files, and because an edit is
    #: inert until a gated restart -- so the running sha is the only thing
    #: that says whether the restart has happened.
    "bootstrap_files",
    #: BRIEF 330: the prompt's own knobs, `last_thought` being the first.
    #: Declared because `/health` is a SURFACE in `brain/app.py` and an
    #: undeclared TOP-LEVEL key fails
    #: `test_the_writer_writes_exactly_what_is_declared`.
    "context",
    "prelude", "realign", "recall", "rewarm", "schema_version", "session_id",
    # Task 46 item 3: the periodic warm's loop -- `ticks`, `warms`, `held` by
    # reason, and the last row's measured `uncached`. NOT in `HEALTH_READS`:
    # tonight's reader is a person running `curl .../health`, and declaring a
    # read nobody makes is the mistake this module exists to stop.
    HEALTH_PREFIX_WARM_PERIODIC,
    "status", "store", "store_socket", "thinking", "tools", "version",
    "views_dir", "voice",
    #: The social layer's counters. NOT in `HEALTH_READS`: tonight's reader is a
    #: person arming task 141 or 142 with `curl .../health`, and declaring a read
    #: nobody makes is the mistake this module exists to stop.
    HEALTH_SOCIAL,
    # Task 57: operator-only verification/admission diagnostics, no consumer yet.
    "engine_verification", "voice_admission",
    #: BRIEF 417: `engine.boot_tracebacks`, the jinja2 tracebacks the engine
    #: logged in the brain's first minute. NOT in `HEALTH_READS`: its reader
    #: is the morning read's `curl .../health`.
    "engine",
    # Task 39 Part F.1: the store socket's counters -- `refused`, `oversize`,
    # `clients`, `max_line`. NOT in `HEALTH_READS` yet: tonight's reader is a
    # person running `curl .../health` after the 2026-09-14 fault, and
    # declaring a read nobody makes is the mistake this module exists to stop.
    "store_server",
    # Task 38 Part B: the body socket's v2 half -- `brain_id`, `instance_id`,
    # how the identity was arrived at, and the telemetry and look_at counters.
    # NOT in `HEALTH_READS`: no instrument in the tree asks for it yet, and
    # declaring a read nobody makes is the same mistake as the reads this
    # module exists to stop, pointed the other way. Its reader today is a
    # person running `curl .../health` to get the value that goes into the
    # robot's `.env` as `REACHYD_BRAIN_ID`.
    "body",
    #: BRIEF 414 (2): `perception.anon_suppressed` and `perception.room_ts`,
    #: read off `state.room_now` (`Brain._perception_health`).
    "perception",
    #: BRIEF 457 (7): the subconscious's block (`subconscious.health`).
    "subconscious",
})

#: THE THIRD REGRESSION TEST, AND THE ONE THAT RAN LONGEST. Since task 19
#: `bench/19/partB/speak_trace.py` has trimmed `/health` to
#: `("status", "version", "engines", "voice", "tts", "stt", "tier_a",
#: "tier_b", "mind")` and **five of those nine have never existed on this
#: brain** (results 36 E.3): `/health` carries no engine block and never has.
#: `trim_health` keeps `key for key in HEALTH_KEYS if key in health`, so the
#: five simply vanished and every `run.json` since task 19 is missing the
#: thing the tuple was written to record -- which arm answered.
#:
#: These seventeen exist, and every one of them is named by a reader in the
#: tree: `brain/console/health.py:health()` lifts twelve of them into
#: `GET /api/health` and `bench/19/partB/speak_trace.py` keeps six in its
#: `run.json`. `voice.stt_url` is the only key on `/health` that names the
#: speech arm at all, which is what the five phantoms were reaching for. The
#: round-trip test asserts this set against the real `Brain.health()` and
#: fails on any key the brain does not write.
HEALTH_READS: frozenset[str] = frozenset({
    HEALTH_STATUS, HEALTH_VERSION, HEALTH_SESSION_ID, HEALTH_VOICE,
    HEALTH_MIND, HEALTH_DECODE_PACING, HEALTH_INTEGRATIONS, HEALTH_TOOLS,
    HEALTH_GATES, HEALTH_RECALL, HEALTH_REALIGN, HEALTH_PRELUDE,
    HEALTH_REWARM, HEALTH_PREFIX_TOKENS, HEALTH_PREFIX_BLOCK,
    HEALTH_PREFIX_TOOLS, HEALTH_PREFIX_WARM,
})


# =====================================================================
# the rendered system message's fingerprint -- the warm and the turn
# =====================================================================

#: TASK 46 INSTRUMENT B. The key, on `/health.prefix_warm` (`app.py:
#: warm_prefix`) and on every gateway `ledger` row (`gateway/ledger.py:
#: LedgerRow`), and the ONE recipe both of them hash with.
#:
#: WHY THE RECIPE LIVES HERE AND NOT AT EITHER CALL SITE. The question this
#: answers is "did the warm send the same bytes the turn sends", and it is
#: answered by comparing two hashes. Two call sites that each spelled their own
#: `hashlib` line -- a different truncation, a different encoding, `str()`
#: around a list instead of the system message's own text -- would produce two
#: numbers that never match and never say why, which is the `pcm_sec`/
#: `pcm_seconds` fault with an extra step. CLAUDE.md's rule is "a reader and a
#: writer share the key as one constant"; a digest is a key whose value is
#: computed, so the computation is shared too.
#:
#: It answered six readings' worth of question at once: before this, byte
#: equality between the warm's prompt and the turn's could only be INFERRED
#: from `cached_tokens` on the next turn.
SYSTEM_SHA = "system_sha"

#: Hex characters kept off the front of the SHA-256. 16 hex characters is 64
#: bits: at the handful of distinct prompts this brain renders in a day, a
#: collision is not a thing that happens, and a short digest is a thing a
#: person can compare by eye in two log lines.
SYSTEM_SHA_CHARS = 16


def system_sha(messages: Any, tools: Any = None) -> str | None:
    """The fingerprint of the RENDERED system message in `messages`.

    `messages` is the list `ContextAssembler.build` returns (`built.messages`),
    on either path. The leading `system` message is the whole of what this
    hashes -- the aligned prefix, the history region and the per-turn
    directive, exactly as they go on the wire -- because that is the text whose
    byte equality decides whether the turn hits the block the warm cached. The
    `user` turn after it differs by construction and is not part of the
    question.

    `None` when there is no system message at all, which is not the same as a
    hash of the empty string: a request that carries no system message did not
    render one, and a reader must be able to tell that from one that rendered
    nothing.

    `tools` is the request's `tools` field and is part of the SAME digest,
    because on this engine it is part of the same rendered text: Qwen3's chat
    template puts the tool definitions at the HEAD of the system message,
    before the merged system content (task 12 Part E -- the warm that omitted
    `tools` shared three tokens with the turn's prompt and cost it
    `prompt 15946, cached 0, TTFT 7366 ms`). A digest over the system message
    alone would call that warm equal to its turn, which is the exact mistake
    this instrument exists to make visible. `None`/empty tools contribute
    nothing, so a request that sends no `tools` field hashes as it did.

    Content parts (a message whose `content` is a list, the image shape) are
    hashed through `json.dumps(sort_keys=True)`, so an image turn is stable
    rather than unhashable.
    """
    content: Any = None
    found = False
    for message in messages or ():
        role = (message.get("role") if isinstance(message, Mapping)
                else getattr(message, "role", None))
        if role == "system":
            content = (message.get("content") if isinstance(message, Mapping)
                       else getattr(message, "content", None))
            found = True
            break
    if not found:
        return None
    if not isinstance(content, str):
        content = json.dumps(content, sort_keys=True, ensure_ascii=False, default=str)
    digest = hashlib.sha256()
    if tools:
        digest.update(json.dumps(list(tools), sort_keys=True, ensure_ascii=False,
                                 default=str).encode("utf-8"))
        digest.update(b"\x00")
    digest.update(content.encode("utf-8"))
    return digest.hexdigest()[:SYSTEM_SHA_CHARS]


# =====================================================================
# the periodic prefix warm -- `context/warm_loop.py`, task 46 item 3
# =====================================================================

#: TASK 46 ITEM 3. The five keys the warm's probe adds to the warm's own row,
#: on top of the `prompt_tokens`/`cached_tokens`/`system_sha` every warm
#: already writes.
#:
#: THE WRITER IS `context/warm_loop.py:row_provider`, ONE FUNCTION, AND IT
#: WRITES TWO PLACES AT ONCE: the gateway's `ledger` row for the warm's call
#: (`gateway/ledger.py:LedgerRow.extra`, merged at the top level, so
#: `json_extract(json,'$.uncached')`) and, from the same resolved dict,
#: `/health.prefix_warm` and `/health.prefix_warm_periodic.last`.
#:
#: THE LEDGER IS THE POINT AND IT WAS MISSING UNTIL 2026-09-19. These keys
#: were declared when the loop shipped and written only to `/health`, which
#: keeps a single `last`: thirty-five warms in a night left ONE readable
#: number, so "what did `uncached` do over the night" -- the question that
#: sets the 120 s interval -- stayed a reconstruction, which is the whole
#: thing the probe existed to end. The ledger keeps one row per call for ever;
#: that is the durable series.
#:
#: The readers are that series, `/health`, and a person running
#: `curl .../health | jq .prefix_warm`.

#: `true` on a warm the periodic loop issued, `false` on every other warm
#: (startup, the fold's re-warm, a tools realign). One field separates "this
#: prefix was kept resident on a timer" from "something else warmed it".
#:
#: A BOOLEAN ON EVERY WARM ROW, NOT A KEY THAT IS SOMETIMES ABSENT. On
#: `/health` the distinction could be carried by presence, because there is
#: one snapshot per kind of warm. On the ledger it cannot: a row with no
#: `periodic` key is indistinguishable from a row written by a build that did
#: not write the key at all, and that ambiguity is exactly the fault this
#: module exists to prevent. `false` is a reading; absent is not.
WARM_PERIODIC = "periodic"

#: `vllm:prefix_cache_queries_total` across the call, and the hits with it.
#: Both deltas, not totals: the totals are process-wide and meaningless on a
#: row about one request.
WARM_CACHE_QUERIES = "prefix_cache_queries"
WARM_CACHE_HITS = "prefix_cache_hits"

#: `queries_delta - hits_delta`: the tokens this request had to prefill,
#: READ from the engine rather than inferred from `cached_tokens`. On a
#: periodic warm of an idle session this is the eviction that happened in the
#: last interval, which is the measurement task 46 has been short of.
WARM_UNCACHED = "uncached"

#: Was the window clean? `bench/46/gx10-1/sweep.py`'s own guard: the counters
#: are process-wide, so `queries_delta == prompt_tokens` is what says no other
#: consumer's request landed between the two scrapes. `false` keeps the row
#: and flags it; `null` means there was no terminal `prompt_tokens` to test
#: against.
WARM_UNCACHED_CLEAN = "uncached_clean"

#: TASK 46, THE TAIL ITEM. `true` when this warm's prompt ENDED AT THE SEALED
#: BOUNDARY -- stable prefix plus sealed history, an empty user message, and
#: no `now`/`room`/`self`/recall tail. `false` when it carried the full turn
#: tail, which after this part means one thing only: the engine REFUSED the
#: sealed shape and the brain latched back (`Brain.warm_prefix`).
#:
#: A BOOLEAN ON EVERY WARM ROW, for `WARM_PERIODIC`'s reason -- and here it
#: carries a second load. `WARM_UNCACHED` is only readable as an eviction
#: signal on a row where this is `true`: with the tail on, `uncached` is
#: `~310 + the eviction` and a resident prefix cannot be told from an evicted
#: one; with it off, `uncached` is `SEALED_TAIL_TOKENS` when resident and
#: `SEALED_TAIL_TOKENS + 800k` when not. A reader who cannot see which shape
#: a row was measured in cannot use the number, so the two travel together.
WARM_SEALED_TAIL = "sealed_tail"

#: Why the sealed shape was not used, on the row that fell back: the engine's
#: own refusal string, so a silent fallback is impossible. Absent on every row
#: where `WARM_SEALED_TAIL` is `true` -- there is no reason to give.
#:
#: THIS KEY EXISTS BECAUSE OF THE 2,096-TOKEN CALIBRATION DEFECT. The same
#: `400 "No user query found in messages."` fell back silently there and every
#: token count on the box ran low for a day. A fallback that writes nothing to
#: the durable series is how that happens twice.
WARM_TAIL_FALLBACK = "sealed_tail_refused"

#: BRIEF 665: why the loop sent this warm -- `periodic` (the interval),
#: `burst_end` (the other sessions' passes have just ended) or `bid` (the
#: decider chose to bid and the bid waits for it). On every loop-issued warm.
WARM_TRIGGER = "warm_trigger"

#: BRIEF 665 (c): on a model-gateway row whose call ended early (cut at its
#: first clause, aborted) and so carries `cached_tokens: null`, the uncached
#: count read back from `ttft_ms` on results 69's fit, clamped to
#: `prompt_tokens` -- and the marker naming it DERIVED and from what. An upper
#: bound when the engine was shared. `cached_tokens` stays the engine's own.
UNCACHED_DERIVED = "uncached_derived"
UNCACHED_DERIVED_FROM = "uncached_derived_from"
UNCACHED_DERIVED_TTFT = "ttft_fit_results_69"

#: BRIEF 817 (personality.md section 9, decision 216): on the model-gateway
#: row of an ambient call aborted for his voice turn, WHERE the abort found
#: it. `waiting`: still waiting on a full pool, so nothing was posted (815's
#: check after the acquire, on `_post_now` and `stream_turn` alike).
#: `in_flight`: the request had been posted and the engine had it. Absent on
#: every row that was not aborted.
ABORTED_IN = "aborted_in"
ABORTED_IN_WAITING = "waiting"
ABORTED_IN_IN_FLIGHT = "in_flight"
#: BRIEF 822 (decision 216): beside `aborted_in` on the same row, WHAT stopped
#: the call: the abort's own reason (`_Ambient.aborted_by`: `voice`,
#: `speech onset`, `a reply is coming`, ...) or `preempt` -- his turn's pool
#: preemption took this ambient call's slot (`pool.Lease.stop`). Before 822
#: the reason was only in `error_message`, and a preempted ambient call wrote
#: `PoolPreempted` with no `aborted_in` at all. Absent when `aborted_in` is.
ABORTED_BY = "aborted_by"
ABORTED_BY_PREEMPT = "preempt"

#: BRIEF 943 (e): on the model-gateway row of a STRUCTURED call (a
#: `JsonRequest`, `complete_json` and `stream_json` alike: the streamed one's
#: method is `stream_turn`), the gateway's own marks, after the caller's
#: extra: `structured` true, its `schema_name`, the `consumer` (the request's
#: `tags.consumer`, top level so a count groups by it without a path), and
#: `cut_off` true when the engine's `finish_reason` was `length` -- the reply
#: its token ceiling cut, which `BadJson` or a short object follows. One row
#: per call, so "how many structured calls were cut off in 7 days" is a count
#: of these rows. Absent on every other row.
STRUCTURED = "structured"
STRUCTURED_SCHEMA = "schema_name"
STRUCTURED_CONSUMER = "consumer"
STRUCTURED_CUT_OFF = "cut_off"
FINISH_LENGTH = "length"


# =====================================================================
# the `turn_marks` ledger row -- `gateway_voice/marks.py`
# =====================================================================

#: The two `json.event` discriminators the voice gateway writes, declared here
#: and imported by `gateway_voice/marks.py` so there is ONE definition:
#: `brain/turn/why.py:find_turn_marks_id` spelled `"turn_marks"` as a literal
#: while `marks.py` had the constant, which is the shape of the fault this
#: part closes, inside the module that writes the row.
TURN_MARKS_EVENT = "turn_marks"
DIARIZATION_EVENT = "stt_diarization"
#: TASK 39 PART E's third event on the same `gateway` source: one row per voice
#: socket saying how many bytes of microphone audio ARRIVED on it, and over how
#: long. It is a separate event from `turn_marks` for the reason
#: `stt_diarization` is: its subject is the SOCKET, not the turn -- a socket
#: that carried no turn at all still writes one, and that row is the measured
#: zero the mute claim is made of (`gateway_voice/ingest.py`).
MIC_INGEST_EVENT = "mic_ingest"

MARKS_RUN_ID = "run_id"
MARKS_SESSION_ID = "session_id"
MARKS_SOCKET_ID = "socket_id"
MARKS_CLIENT_MSG_ID = "client_msg_id"
MARKS_REASON = "reason"
MARKS_DRIVE = "drive"
MARKS_DRIVEN = "driven"
MARKS_ANCHOR = "anchor"
MARKS_ANCHOR_TS = "anchor_ts"
MARKS_TRANSCRIPT_CHARS = "transcript_chars"
MARKS_TRANSCRIPT_WORDS = "transcript_words"
MARKS_PCM_BYTES = "pcm_bytes"
#: TASK 34, THE FIRST OF THE FIVE AND THE ONE CLAUDE.md NAMES TWICE. A checker
#: asked the row for `pcm_sec`; the writer writes `pcm_seconds`
#: (`marks.py:186`). Asking for a key that does not exist returns nothing,
#: which is not the same as a field being empty, and "`pcm_bytes` is never
#: filled" was reported on that nothing.
MARKS_PCM_SECONDS = "pcm_seconds"
MARKS_SAMPLE_RATE = "sample_rate"
MARKS_MS = "marks_ms"
MARKS_CHAIN = "chain"
MARKS_SPEAKER = "speaker"
#: TASK 39 PART E. The microphone ingest counter for the SOCKET that carried
#: this turn, as it stood when the row was written. It is a sibling of
#: `pcm_bytes` and the opposite direction, which is exactly why it is a nested
#: object with its own key names rather than four more `MARKS_*` fields: the
#: two nearly-identical flat sets would be the `pcm_sec`/`pcm_seconds` fault
#: waiting to happen. `pcm_bytes` is what the gateway SENT at 24 kHz;
#: `mic.bytes` is what ARRIVED at 16 kHz, and no reader can confuse a nested
#: `mic` for either. `None` on a socket with no counter (every test double).
MARKS_MIC = "mic"

#: TASK 95 B.5: the identity of the `speech_end` mark THIS row answers, as the
#: wall-clock stamp the microphone socket's own row carries in `anchor_ts`.
#:
#: WHY THE ROW NAMES ITS ANCHOR INSTEAD OF BEING PAIRED TO IT. Two sockets
#: write the two halves -- the microphone's row has the true `speech_end` and
#: no run, the speaking socket's row has the run -- and one socket writes many
#: rows (24 over 20 minutes, gx10-1's read on the live store). A reader pairing
#: them on `socket_id` plus time is wrong whenever an utterance goes unanswered
#: or a reply is overtaken by the next utterance, and it is wrong SILENTLY and
#: cumulatively: every later pairing on that socket is shifted and nothing in
#: the output says so. `marks.join_speech_end` labels each pairing `key` or
#: `time` for the same reason.
#:
#: `None` when the gateway had no mark to hand over, which is not the same as
#: a pairing that failed -- absent, never wrong.
MARKS_SPEECH_END_KEY = "speech_end_key"

#: TASK 95 B.6: the TRUE end-of-utterance to first-sound leg, and which mark
#: it was measured from.
#:
#: WHY IT IS NOT `chain.eos_to_first_heard_ms`. `eos` in the chain is an ALIAS
#: for whichever anchor won, and a reply row's winner is `attach`
#: (`_ANCHOR_ORDER`), so that field is attach-anchored on exactly the rows
#: that carry `first_heard`. gx10-1 measured the understatement at ~1.4 s:
#: 1,381 / 1,460 ms against the true 2,813 / 2,858 on turns 7582 / 7584. The
#: old name keeps its old meaning -- every row already written and every
#: existing reader means the attach-anchored span by it -- and the true leg is
#: carried beside it under a name that says what it is measured from.
#:
#: `None` when the row has no `speech_end` to measure from, which is not the
#: same as a leg of zero. `first_heard_anchor` then says which mark it DID
#: have, so a reader knows why.
MARKS_SPEECH_END_TO_FIRST_HEARD = "speech_end_to_first_heard_ms"
MARKS_FIRST_HEARD_ANCHOR = "first_heard_anchor"

#: TASK 108: which transcriber produced the text the brain acted on, and what
#: the other one said about it -- never either text. The hazard is explicit:
#: "No text of Ryan's in any row or log (chars and a differ flag only)."
#:
#: `stt_source` is one of `streaming`, `second_pass`, `second_pass_timeout`,
#: `second_pass_error`, `second_pass_no_speech` (task 303) and
#: `second_pass_not_latin` (brief 710: the answer had letters outside the
#: Latin script and the first listen's text stood), so the distribution is a
#: GROUP BY and not a parse.
#: With the flag off the block is absent entirely, which is how a reader tells
#: "the flag was off" from "the second pass declined" -- absent, never zero.
MARKS_STT_SOURCE = "stt_source"
MARKS_SECOND_PASS_MS = "second_pass_ms"
MARKS_STREAMING_CHARS = "streaming_chars"
MARKS_SECOND_PASS_CHARS = "second_pass_chars"
MARKS_TEXTS_DIFFER = "texts_differ"
#: The buffer's cap dropped audio, so the second pass saw less than the
#: streaming model did and a difference between them is not evidence about
#: the models.
MARKS_SECOND_PASS_TRUNCATED = "second_pass_truncated"
#: TASK 297: THE CLIP'S OWN LENGTH IN SECONDS, and the leading audio the
#: onset trim dropped in front of it. Results 297 section 5.2 asked for both
#: by name, because step 1 could only get the clip's length by differencing
#: `mic.seconds` between a row and the previous row that took the buffer --
#: a derivation that needed the `socket_id` and `mic.armed_ts` to match, took
#: gx10-1 two passes to reconcile, and is unavailable to anyone reading one
#: row.
#:
#: `second_pass_clip_s` is what the engine was SENT, after the trim and after
#: the cap; `second_pass_lead_s` is what the trim dropped, which is the
#: distance from the previous final to this turn's speech onset less
#: `ONSET_PRE_ROLL_S`. Their sum is the span the clip used to be, so a census
#: spanning this landing can compare the two shapes on one row.
#:
#: **`second_pass_lead_s` READS 0.0, NOT NULL, WHEN NOTHING WAS DROPPED**, and
#: that is a measurement: it says the onset was marked and found nothing in
#: front of it. `None` on both is "no clip" -- the flag off, or `_emit_final`
#: with an empty buffer -- which is the same absent-not-zero rule
#: `MARKS_MIC` states.
MARKS_SECOND_PASS_CLIP_S = "second_pass_clip_s"
MARKS_SECOND_PASS_LEAD_S = "second_pass_lead_s"
#: The engine's HTTP status when it answered with one, else `None`. A 401 is
#: a wrong key and has to be diagnosable from the row without anyone reading a
#: log: an auth failure that reads only as "error" sends an operator to tune a
#: deadline that was never the problem. The status is not a secret.
MARKS_SECOND_PASS_STATUS = "second_pass_status"
#: TASK 285: THE ENGINE THE REQUEST NAMED, so a `stt_source` census can be
#: split by engine. Ryan ruled (decision 112, 2026-10-25) that Granite Speech
#: takes this path live; the swap is three `brain.env` lines and a restart,
#: so the day after it there will be rows from both engines inside one window
#: and nothing on the row would say which. The model name is what the gateway
#: SENT, read from `BRAIN_VOICE_SECOND_PASS_MODEL`, not what the engine's
#: catalogue calls itself. `None` when no request was made; present on a
#: timeout and on an error, because "Granite missed the deadline" and
#: "Parakeet missed the deadline" are the two facts the swap's reader most
#: needs to tell apart.
MARKS_SECOND_PASS_MODEL = "second_pass_model"
#: TASK 303: WHY THE SECOND PASS COMMITTED NOTHING, present on
#: `second_pass_no_speech`; BRIEF 710 adds the second reason,
#: `second_pass_text_not_latin_script` on `second_pass_not_latin`.
#: `stt_source` gains `second_pass_no_speech`
#: -- the streaming pass returned no text AND the VAD's peak over the clip was
#: under its threshold, so there was nothing to transcribe and the engine's
#: answer would have been an invention. Results 301: that is the
#: 18:40:25.984Z turn the robot answered, `streaming_chars` 0 against a VAD
#: peak of 0.0018.
#:
#: `None` on every other source, because every other source committed
#: something. A reason STRING and not a boolean: the next refusal this path
#: grows has to be countable apart from this one, and the row is read for
#: "why did the robot not answer".
MARKS_SECOND_PASS_REASON = "second_pass_reason"
#: TASK 303: THE HIGHEST VAD PROBABILITY SCORED OVER THIS CLIP, and the
#: instrument the refusal above is taken with. Results 302 section 4 read
#: `UtteranceBuffer.__slots__` and found no measure of speech on the clip at
#: all, so a second of digital silence read exactly as a second of his voice.
#:
#: **`None` IS NOT `0.0` AND THE DIFFERENCE IS THE POINT.** `None` means the
#: VAD scored NO frame over this clip -- no model, no onnxruntime, or a
#: socket that fed none -- so whether there was speech is not a fact this
#: process holds; `0.0` means the VAD ran and heard nothing. A census that
#: reads the second as the first would be reading an absent zero as a clean
#: one, which is the fault CLAUDE.md names. The refusal fires only on the
#: measured case.
MARKS_SECOND_PASS_VAD_PEAK = "second_pass_vad_peak"
#: TASK 303: WHICH LEFT BOUND THE CLIP GOT -- `onset`, `no_onset` or
#: `unclassified` (`gateway_voice/second_pass.py`'s `BOUND_*`). Until this
#: landing `second_pass_lead_s` 0.0 meant two different things that a reader
#: could not tell apart: the onset was marked and found nothing in front of
#: it, or no onset was ever marked and the whole buffer went to the engine.
#: Results 301 had to infer the second from `truncated` 1. This field is the
#: discriminator, present on every row that carries a clip.
MARKS_SECOND_PASS_BOUND = "second_pass_bound"
#: BRIEF 428: THE WAV OF THE CLIP THE SECOND PASS WAS SENT, kept by
#: `gateway_voice/clip_ring.py` in `BRAIN_VOICE_CLIP_DIR`, so a clip joins its
#: streaming text, its second-pass text and his turn without guessing. PRESENT
#: AND `None` when no file was written: the knob off, a bench session, a write
#: that failed open, or one not finished when the row was built (the write is
#: off the turn's path, after the request).
MARKS_CLIP_PATH = "clip_path"
#: BRIEF 437: WHEN HIS TURN BEGAN, as the gateway saw it -- the arrival of the
#: clip's first frame on the box's clock (`UtteranceBuffer.started_wall`), ISO
#: UTC with milliseconds, the same instant the clip's file is named for.
#: `None` when the second pass is off or the clip was empty.
MARKS_TURN_STARTED_UTC = "turn_started_utc"
#: BRIEF 746 (3): WHICH RULE MADE THE TEXT the turn carries from the two
#: listens -- `second_listen`, `head_kept`, `first_pass_short` or
#: `first_pass_clip_late` (`gateway_voice/second_pass.py`'s `RULE_*`); `None`
#: on every `stt_source` but `second_pass`. His next 200 turns are counted by
#: it.
MARKS_SECOND_PASS_RULE = "second_pass_rule"
#: BRIEF 746 (2): SECONDS FROM THE CLIP'S START TO THE STREAMING PASS'S FIRST
#: PARTIAL'S ARRIVAL; negative when the clip began after it, `None` when no
#: partial arrived. Until this landing it was derived from `anchor_ts`,
#: `marks_ms.first_partial` and `turn_started_utc`.
MARKS_SECOND_PASS_FIRST_PARTIAL_S = "second_pass_first_partial_s"
#: BRIEF 746 (1): THE PRE-ROLL THE ONSET TRIM USED, read from the console's
#: `hearing.pre_roll_s` at the onset; `None` when no onset was marked.
MARKS_SECOND_PASS_PRE_ROLL_S = "second_pass_pre_roll_s"
#: BOTH LISTENS' TEXTS, on Ryan's word (decision 107: rows may carry his
#: words; planning 2026-12-03). `first_text` is the first (streaming) listen's
#: final text; `second_text` is the second listen's own returned text, kept
#: when a rule (`head_kept`, `first_pass_short`) or an empty return left the
#: first listen's words standing, `None` when it returned nothing (no clip, a
#: timeout, an error). Both `None` when the second pass is off.
MARKS_FIRST_TEXT = "first_text"
MARKS_SECOND_TEXT = "second_text"
#: BRIEF 800: THE FIRST LISTEN WAS LOST -- the streaming socket ended, or its
#: commit failed, after speech was heard -- and how the turn settled:
#: `second_listen` (the second listen's words stand), or why it closed from
#: the partial instead: `second_empty`, `second_error`, `second_timeout`,
#: `second_refused`, `no_speech`, `no_audio` (`second_pass.LOST_*`). `None`
#: on every turn whose first listen answered its commit, and with the second
#: pass off (the block is absent then).
MARKS_FIRST_PASS_LOST = "first_pass_lost"
#: BRIEF 803: THE COMMIT WATCHDOG CLOSED THIS TURN FROM THE STREAMING PASS'S
#: LATEST PARTIAL (rules 2, `turn_end.TurnEndpointer._on_watchdog`): no engine
#: final came back, so the words are a partial's. Always present, `False` on
#: every other turn and on a reply's row. Contract ambiguity 4 had no field
#: for it; `mind.fragment` reads it as one way his turn ends cut.
MARKS_FROM_PARTIAL = "from_partial"
#: BRIEF 884: WHAT THIS CAPTURE BECAME, so a kept clip (`clip_path`) joins
#: its turn by `run_id` and not by time and text (results 880: `run_id` null
#: on 971 of 992 rows, 52 clips lost). The deployed microphone (`drive=0`)
#: writes the row before the Pi's `chat.send` is admitted, so the engine's
#: answer is written onto the row afterwards by `Store.set_turn_marks_became`
#: (`turn/capture_fate.py` pairs the two), never as a new row kind:
#: `admitted` (its own run), `merged` (`run_id` is the one joined run that
#: answered), `overheard` and `dropped` (no run; `became_why` names the
#: gate), `empty` (closed with no words; written with the row). `None`: not
#: yet known, a reply's row, or a capture no submission matched.
MARKS_BECAME = "became"
#: BRIEF 884: why, for `dropped` (the deciding gate) and `empty`
#: (`no_words`, or the second listen's refusal reason); else `None`.
MARKS_BECAME_WHY = "became_why"
BECAME_ADMITTED = "admitted"
BECAME_MERGED = "merged"
BECAME_OVERHEARD = "overheard"
BECAME_DROPPED = "dropped"
BECAME_EMPTY = "empty"
BECAME_VALUES: frozenset[str] = frozenset({
    BECAME_ADMITTED, BECAME_MERGED, BECAME_OVERHEARD, BECAME_DROPPED, BECAME_EMPTY})
#: BRIEF 884: an `empty` capture's why when the final simply had no words.
BECAME_WHY_NO_WORDS = "no_words"

# =====================================================================
# `played_ms_pi` -- TASK 135 PART B: WHAT REACHED THE ROOM
# =====================================================================

#: HOW LONG THE PI'S SPEAKER ACTUALLY PLAYED, in milliseconds, from the body's
#: own `played_s` on `speaker_report` (body 0.8.7, task 134 item 3,
#: `body/src/body/frames.py:543`).
#:
#: **ON ONE ROW: `run_aborted`.** Task 135 Part B put it on two -- the
#: `turn_marks` per-reply summary as well -- and the `turn_marks` half was
#: REMOVED on 2026-10-03 because it could never be filled. `turn_marks` is
#: written when the gateway stops sending; the Pi's `speaker_report` lands
#: **1.5 to 2.0 s later**, once the device has drained. Measured on the live
#: store: non-null on 0 of 12 `turn_marks` rows since the 04:42:22Z restart,
#: with `r97fd202e8351`'s row at 11:10:07.288Z against its frame at
#: 11:10:08.821Z and `r844afa20cea4`'s at 11:13:58.256Z against 11:14:00.211Z.
#: `PLAYED.peek(run_id)` at that instant answered `None` on EVERY reply, so
#: the nullity the writer's comment explained as protection against handing
#: over the previous reply's figure described every reply and not an exception.
#:
#: **THE `run_aborted` HALF IS KEPT AND IS UNMEASURED.** `_record_aborted`
#: runs inside `_finalize`, and the untidy case the field exists for -- an
#: abort AFTER the audio finished -- has its `speaker_report` already in hand
#: there, which is a genuinely different ordering from `turn_marks`'s. It is
#: UNVERIFIED: **0 `run_aborted` rows carry the key, all-time** (read
#: 2026-10-03), because no run has aborted since it landed. The ordering is
#: argued from the writers and has not been seen; the first abort is the
#: measurement, and until then nothing here claims the path works.
#:
#: **WHERE A READER GOES INSTEAD.** `body.speaker` is written by
#: `brain/body/telemetry.py` from the same frame, AFTER the drain, keyed by
#: `run_id`, and carries the figure as `played_s` in seconds
#: (`BODY_SPEAKER_PLAYED_S`): 12 rows, 12 with `played_s`, 12 with `run_id`
#: over the window above. The console joins it to a turn by `run_id`
#: (`brain/console/mind_views.py:_played_by_run`).
#:
#: **WHY IT IS NAMED FOR ITS SOURCE.** `pcm_seconds` on `turn_marks` is what
#: the GATEWAY sent at 24 kHz ("what the Pi could have played", ruling 4) and
#: `speaking_audio_ms` on `run_aborted` is the same quantity at the abort's
#: instant. Both are true and neither is audible. This one is the DEVICE's,
#: measured on the Pi against its own `device_rate`, and a reader who cannot
#: tell the three apart will pick whichever is nearest -- which is exactly
#: what happened: results 118 8.5 published `speaking_audio_ms: 0` while
#: **0.32 s was audible**, the figure having been built from `cleared_samples`
#: (a DISCARD counter) subtracted from the synthesis length. A discard counter
#: is not a playback counter and `buffered_max` is a high-water mark, not a
#: total. The suffix is the correction.
#:
#: **`None`, NEVER `0`.** A run with no `speaker_report` has not been
#: measured; `0` would say nothing reached the room. The distinction is the
#: point of the field and `brain/turn/played.py` names the four cases that
#: legitimately read `None` (an older body, a run that never spoke, a run
#: whose report has not landed yet, and the 0.8.2 rollback). It is PRESENT
#: and null rather than absent on the row that carries it, so no reader has to
#: branch on the row's vintage -- `MARKS_MIC`'s rule.
#:
#: NOT `MARKS_PLAYED_MS_PI`: one quantity, one name, on whichever row carries
#: it. `N_PRESENT` is the precedent. `run_aborted` is not a declared surface
#: in this module, so the name is no longer a member of `LINTED`; it is
#: nevertheless spelled through this constant at both of its `peek` sites
#: (`brain/turn/engine.py`) and at its reader.
PLAYED_MS_PI = "played_ms_pi"

TURN_MARKS_WRITES: frozenset[str] = frozenset({
    EVENT, MARKS_RUN_ID, MARKS_SESSION_ID, MARKS_SOCKET_ID, MARKS_CLIENT_MSG_ID,
    MARKS_REASON, MARKS_DRIVE, MARKS_DRIVEN, MARKS_ANCHOR, MARKS_ANCHOR_TS,
    MARKS_TRANSCRIPT_CHARS, MARKS_TRANSCRIPT_WORDS, MARKS_PCM_BYTES,
    MARKS_PCM_SECONDS, MARKS_SAMPLE_RATE, MARKS_MS, MARKS_CHAIN, MARKS_SPEAKER,
    MARKS_MIC, MARKS_SPEECH_END_KEY,
    MARKS_SPEECH_END_TO_FIRST_HEARD, MARKS_FIRST_HEARD_ANCHOR,
    MARKS_STT_SOURCE, MARKS_SECOND_PASS_MS, MARKS_STREAMING_CHARS,
    MARKS_SECOND_PASS_CHARS, MARKS_TEXTS_DIFFER,
    MARKS_SECOND_PASS_TRUNCATED, MARKS_SECOND_PASS_STATUS,
    MARKS_SECOND_PASS_MODEL,
    #: Task 297: the clip the engine was sent, and the head the onset trim
    #: dropped in front of it.
    MARKS_SECOND_PASS_CLIP_S, MARKS_SECOND_PASS_LEAD_S,
    #: Task 303: why nothing was committed, the clip's VAD peak, and which
    #: left bound applied.
    MARKS_SECOND_PASS_REASON, MARKS_SECOND_PASS_VAD_PEAK,
    MARKS_SECOND_PASS_BOUND,
    #: Brief 428: the kept clip's file.
    MARKS_CLIP_PATH,
    #: Brief 437: the clip's first frame, the turn's start.
    MARKS_TURN_STARTED_UTC,
    #: Brief 746: the rule, the first partial's offset, the pre-roll used.
    MARKS_SECOND_PASS_RULE, MARKS_SECOND_PASS_FIRST_PARTIAL_S,
    MARKS_SECOND_PASS_PRE_ROLL_S,
    #: Planning 2026-12-03: both listens' texts.
    MARKS_FIRST_TEXT, MARKS_SECOND_TEXT,
    #: Brief 800: a lost first listen, and how its turn settled.
    MARKS_FIRST_PASS_LOST,
    #: Brief 803: the watchdog closed the turn from a partial.
    MARKS_FROM_PARTIAL,
    #: Brief 884: what the capture became, and why.
    MARKS_BECAME, MARKS_BECAME_WHY,
    #: TASK 135 PART B's `played_ms_pi` WAS DECLARED HERE AND IS GONE
    #: (2026-10-03). The row is written 1.5-2.0 s before the Pi's
    #: `speaker_report` lands, so the key was non-null on 0 of 12 rows and
    #: structurally could not be otherwise. See the constant's own comment.
})

#: `brain/turn/why.py:find_turn_marks_id` joins a dropped turn to its row on
#: `session_id`, `run_id`, `transcript_chars` and `transcript_words`;
#: `bench/10/turn_chain.py`, `bench/19/partC/abab/extras.py` and
#: `bench/21/partB/89-rows.py` read the PCM keys.
TURN_MARKS_READS: frozenset[str] = frozenset({
    EVENT, MARKS_RUN_ID, MARKS_SESSION_ID, MARKS_ANCHOR, MARKS_ANCHOR_TS,
    MARKS_TRANSCRIPT_CHARS, MARKS_TRANSCRIPT_WORDS, MARKS_PCM_BYTES,
    MARKS_PCM_SECONDS, MARKS_SAMPLE_RATE, MARKS_MS, MARKS_CHAIN, MARKS_SPEAKER,
    #: gx10-1's live first-sound reader joins on it (task 95 B.5).
    MARKS_SPEECH_END_KEY,
    #: Task 95 B.6: results 95's day read wants the TRUE leg.
    MARKS_SPEECH_END_TO_FIRST_HEARD, MARKS_FIRST_HEARD_ANCHOR,
    #: Task 108 Part C reads the distribution and the differ rate.
    MARKS_STT_SOURCE, MARKS_SECOND_PASS_MS, MARKS_TEXTS_DIFFER,
    #: Task 285's day-after read splits all three by engine.
    MARKS_SECOND_PASS_MODEL,
    #: Task 297 step 3's day-after read is the phantom-head count against the
    #: clip's own length, which until this landing was a `mic.seconds` delta.
    MARKS_SECOND_PASS_CLIP_S, MARKS_SECOND_PASS_LEAD_S,
    #: Task 303 step 4's first rows: the refusal count, the peak the refusal
    #: was taken on, and the clips at the cap among turns with no onset.
    MARKS_SECOND_PASS_REASON, MARKS_SECOND_PASS_VAD_PEAK,
    MARKS_SECOND_PASS_BOUND,
    #: Brief 746's DONE: over his next 200 turns, how often each rule fired.
    MARKS_SECOND_PASS_RULE, MARKS_SECOND_PASS_FIRST_PARTIAL_S,
    MARKS_SECOND_PASS_PRE_ROLL_S,
    #: Brief 884: the clip-to-turn join (results 880) reads both.
    MARKS_CLIP_PATH, MARKS_RUN_ID, MARKS_BECAME, MARKS_BECAME_WHY,
    #: and `played_ms_pi` is not read off this row either (2026-10-03). The
    #: console's turn panel still shows the figure beside `speech_outcome`;
    #: it takes it from the `body.speaker` row, joined on `run_id`
    #: (`brain/console/mind_views.py:_played_by_run`).
})


# =====================================================================
# the `turn_cut` ledger row -- `gateway_voice/cut.py`
# =====================================================================

#: TASK 47's instrument, and the gateway's FOURTH event on `source='gateway'`.
#:
#: WHY IT IS A SIBLING ROW AND NOT FOUR MORE `MARKS_*` FIELDS. Results 47
#: established that the gateway commits while speech is still present -- 91 %
#: of Ryan's turns end on the `silence:0.35` path, `eos -> commit` is 352.0 ms
#: (the window itself), and across 356 turns not one shows a second of
#: trailing silence. **(2026-09-24: the window is no longer 0.35 s. Ryan
#: raised `BRAIN_VOICE_MIN_SILENCE_S` to 0.5 that day on this instrument's own
#: reading -- still speaking at the commit on at least 9.8 % of turns, 31 of
#: 316, 26 of them still voiced at the window's last frame, so a floor,
#: `bench/83/gx10-1/in-flight.md:296-318`. The live path label is
#: `silence:0.50` and the live window measured 511.977 ms on the `turn_marks`
#: row stamped 2026-09-24T05:57:48.708Z, n = 1 -- the VAD's 512-sample window
#: rounds 0.5 s up to 8,192 samples. The 352.0 ms above is the window this row
#: was designed against and is kept for that reason.)**
#: But **the cut has never been measured**: partials are
#: retained nowhere (`turn_end.py:313-330` keeps `latest_text` and a word
#: count and `:527-541` clears both per turn), so nothing on disk says how
#: many words the commit cut off. And two causes remain indistinguishable --
#: Silero calling silence early, versus the SHELL stopping voiced audio early.
#: Both give trail ~= 0. **Only voiced energy after the commit separates
#: them**, which is why `CUT_RMS` exists and why the window runs 0.5 s PAST a
#: commit that has already gone out.
#:
#: It is a sibling for the reason `stt_diarization` and `mic_ingest` are: the
#: payload is a pair of ~47-element series plus the partial's text, about a
#: kilobyte a turn, and `turn_marks` is read by `bench/10/turn_chain.py`,
#: `bench/19/partC`, `bench/21/partB` and `turn/why.py`, none of which wants
#: it. `CUT_TURN_MARKS_ID` is the join, the same one
#: `why.build_null_run_row` already uses, so nothing has to be matched on
#: four columns.
#:
#: It wears `gateway` for `BODY_POSE_EVENT`'s reason (`ledger.source` is
#: CHECK-constrained), and `context/recall.py:LEDGER_SOURCES` excludes
#: `gateway`, so a partial recorded here is never put in front of the model.
TURN_CUT_EVENT = "turn_cut"

#: **THE JOIN TO `turns`**, and the same spelling `MARKS_RUN_ID` uses on the
#: sibling row: `turn_cut.run_id = turns.run_id` is what puts this row's
#: partial beside the final the commit cut it down to.
#:
#: On the DEPLOYED microphone (`drive=0`) the run does not exist when the turn
#: ends -- `_emit_final` closes the turn as the `final` frame goes out and it
#: is the Pi that submits it over `/robot` -- so this was null on **every row
#: carrying a partial** (live 2026-09-19, 20 of 21 rows, 05:03:47Z-05:13:56Z),
#: and a reader joining by it read all 20 finals as empty. It is now resolved
#: at WRITE time, after the row's wait, from the session's newly acked run:
#: `session._run_acked_since`, which takes only a CHANGE in
#: `RunObserver.run_id` and leaves the field null when no run came of the
#: final. So null still means "no run", never "the run is elsewhere".
CUT_RUN_ID = "run_id"
CUT_SESSION_ID = "session_id"
CUT_SOCKET_ID = "socket_id"
CUT_CLIENT_MSG_ID = "client_msg_id"
CUT_REASON = "reason"
#: `ledger.id` of this turn's `turn_marks` row, or None when that row could
#: not be written. The only join a reader needs.
CUT_TURN_MARKS_ID = "turn_marks_id"

#: **THE LAST PARTIAL, AS IT STOOD WHEN THE COMMIT WENT OUT.** Not the final:
#: the final is `MARKS_TRANSCRIPT_WORDS` on the sibling row, and the whole
#: measurement is the difference between the two. Captured in
#: `session._request_commit`, which is the endpointer's `send_commit` and
#: therefore the one place `TurnEndpointer.latest_text` is still intact.
CUT_PARTIAL = "partial"
CUT_PARTIAL_WORDS = "partial_words"
CUT_PARTIAL_CHARS = "partial_chars"

#: The frame period the two series are sampled at, in seconds: 512 samples at
#: 16 kHz = 0.032 s, "fixed by the model" (`vad.py:21`). Stated on the row
#: because the series carry no per-frame timestamps -- two parallel arrays and
#: one period is what makes them aligned by construction.
CUT_FRAME_S = "frame_s"
CUT_SAMPLE_RATE = "sample_rate"
#: The window asked for, either side of the commit. 1.0 s before, 0.5 s after.
CUT_PRE_S = "pre_s"
CUT_POST_S = "post_s"
#: The window actually covered, in the same seconds. Less than the ask when
#: the turn ended before the window filled, or when the socket had not been
#: open a second. `CUT_COMPLETE` is the one-bit read of the pair and
#: `CUT_SHORT` names which end fell short -- **a window that is short says so
#: rather than padding with zeros, which would read as silence and is the
#: exact wrong answer to the question this row is asked.**
CUT_PRE_HAVE_S = "pre_have_s"
CUT_POST_HAVE_S = "post_have_s"
CUT_COMPLETE = "complete"
CUT_SHORT = "short"

#: Silero's per-frame speech probability across the window, oldest first.
CUT_PROB = "prob"
#: The PCM RMS of the SAME frames, index for index -- the column that settles
#: the shell question. Silero's probability can only say what Silero thought;
#: RMS says whether there was energy at the microphone at all. Full scale is
#: 1.0 (`CUT_RMS_SCALE`), i.e. the PCM16 sample divided by 32768.
CUT_RMS = "rms"
CUT_RMS_SCALE = "rms_scale"
#: How many frames are in each series, and which index is the commit's own
#: frame -- `prob[commit_index]` is the last frame the VAD saw before the
#: commit went out, and everything after it is the post-commit span.
CUT_FRAMES = "frames"
CUT_COMMIT_INDEX = "commit_index"
#: The VAD's audio clock at the first frame of the series, in seconds of PCM
#: consumed on this socket. Carried so two turns on one socket can be placed
#: relative to each other without a wall clock.
CUT_FIRST_AT_S = "first_at_s"
#: Was a VAD feeding the tap at all? False degrades the two series to empty
#: (`vad.py:load_vad` returns None when the model or onnxruntime is missing)
#: and is recorded rather than inferred from an empty list.
CUT_VAD = "vad"
#: The threshold the frames were judged against, so "prob stayed above the
#: threshold after the commit" is a comparison a reader can make on the row.
CUT_VAD_THRESHOLD = "vad_threshold"
#: More than one commit landed in this window before the turn was recorded --
#: a barge-in during a reply is how. 0 on every ordinary turn.
CUT_RECOMMITS = "recommits"

#: **THE STT's OWN WORD-END STAMP, BESIDE THE COMMIT.** `speaker.turn[1]` on
#: the `turn_marks` row is the source and it is already there; it is repeated
#: here so the reader comparing it with `CUT_COMMIT_INDEX` finds both on one
#: row and needs no join at all. In the STT engine's own utterance timebase,
#: which is not the VAD's audio clock -- the two are compared as spans, not as
#: instants. None when the engine tagged no words with timings.
CUT_WORD_START_S = "word_start_s"
CUT_WORD_END_S = "word_end_s"

TURN_CUT_WRITES: frozenset[str] = frozenset({
    EVENT, CUT_RUN_ID, CUT_SESSION_ID, CUT_SOCKET_ID, CUT_CLIENT_MSG_ID,
    CUT_REASON, CUT_TURN_MARKS_ID,
    CUT_PARTIAL, CUT_PARTIAL_WORDS, CUT_PARTIAL_CHARS,
    CUT_FRAME_S, CUT_SAMPLE_RATE, CUT_PRE_S, CUT_POST_S,
    CUT_PRE_HAVE_S, CUT_POST_HAVE_S, CUT_COMPLETE, CUT_SHORT,
    CUT_PROB, CUT_RMS, CUT_RMS_SCALE, CUT_FRAMES, CUT_COMMIT_INDEX,
    CUT_FIRST_AT_S, CUT_VAD, CUT_VAD_THRESHOLD, CUT_RECOMMITS,
    CUT_WORD_START_S, CUT_WORD_END_S,
})

#: What task 47's analysis reads. Every one of them is written above -- the
#: rule this module exists for, and the one five keys broke in a week.
TURN_CUT_READS: frozenset[str] = frozenset({
    EVENT, CUT_RUN_ID, CUT_SESSION_ID, CUT_TURN_MARKS_ID,
    CUT_PARTIAL, CUT_PARTIAL_WORDS,
    CUT_FRAME_S, CUT_PRE_HAVE_S, CUT_POST_HAVE_S, CUT_COMPLETE, CUT_SHORT,
    CUT_PROB, CUT_RMS, CUT_FRAMES, CUT_COMMIT_INDEX, CUT_VAD_THRESHOLD,
    CUT_WORD_END_S,
})



# =====================================================================
# the speech outcome -- migration 0009's three columns on `turns`
# =====================================================================

SPEECH_OUTCOME = "speech_outcome"
SPEECH_SPOKEN_MS = "spoken_ms"
SPEECH_CHUNKS = "chunks"

#: The four of migration 0009, and the vocabulary `mind/becoming.py`,
#: `mind/residents.py` and `brain/console/mind_views.py` each compare against
#: by hand. `classify()` in `mind_loop/speech_outcome.py` is the writer.
SPEECH_OUTCOMES: tuple[str, ...] = ("spoken", "cut", "cancelled", "silent")

SPEECH_OUTCOME_WRITES: frozenset[str] = frozenset({
    SPEECH_OUTCOME, SPEECH_SPOKEN_MS, SPEECH_CHUNKS,
})

SPEECH_OUTCOME_READS: frozenset[str] = frozenset({
    SPEECH_OUTCOME, SPEECH_SPOKEN_MS, SPEECH_CHUNKS,
})


# =====================================================================
# the body-telemetry ledger rows -- `brain/body/telemetry.py`
# =====================================================================

#: TASK 38 PART B.2. Three `json.event` discriminators the brain writes when
#: a v2 body reports something the store should keep. They live here, beside
#: `TURN_MARKS_EVENT`, for the same reason that one does: `why.py` spelled
#: `"turn_marks"` as a literal while `marks.py` had the constant, which is
#: the shape of the fault Part J closes.
#:
#: WHICH `ledger.source` THESE ROWS WEAR, AND WHY IT IS NOT A NEW ONE.
#: `ledger.source` is CHECK-constrained (schema.sql; migration 0005's header
#: is the argument for widening it) and a new value is a rebuild of the table
#: and its FTS index. `gateway` is already "this side of the process talking
#: about itself" -- `brain_started` (`app.py:START_LEDGER_SOURCE`),
#: `stripped_cues`, `decode_pacing` and `recall` all wear it, and
#: `context/recall.py:LEDGER_SOURCES` deliberately EXCLUDES it so none of it
#: is ever put in front of the model as a memory. Body telemetry is exactly
#: that kind of row, so it wears `gateway` too and carries a `body.` event
#: prefix, which is the key a later migration would relabel on if a `body`
#: source is ever wanted. That deferral is a decision, not an oversight.
BODY_POSE_EVENT = "body.pose"
BODY_TOUCH_EVENT = "body.touch"
BODY_IMU_EVENT = "body.imu_event"
#: SOCIAL AUTONOMY A2. One row per `sensors` frame that carries a DoA bearing
#: (contract 3.9: on change, at most 1 Hz). Keys: `event`, `session_id`, `ts`,
#: `doa_deg`, `doa_confidence`, `head_yaw_deg` (the last pose at receipt).
BODY_DOA_EVENT = "body.doa"
#: BRIEF 655. EVENTS off the `status` frame, never one row per frame: a
#: motor's error flags appearing, changing or clearing (`motor`, `flags`,
#: `kind`); a frozen-head episode starting (`episodes`, `new`, the gaps);
#: a tone played since the last frame (`bank`, `variant`, `plays`, `new`).
BODY_MOTOR_FAULT_EVENT = "body.motor_fault"
BODY_HEAD_FOLLOW_EVENT = "body.head_follow"
BODY_TONE_EVENT = "body.tone"
#: TASK 39 PART E. One row per DETECTED double tap, fired or suppressed.
#: Separate from `body.touch`, which is the raw edge: a reader asking "did the
#: gesture work" must not have to re-run the detector over the edges to find
#: out, and a tap the warm-up suppressed leaves no other trace at all.
BODY_GESTURE_EVENT = "body.gesture"
#: BRIEF 489. One row per console mute RELEASED BECAUSE HE LEFT: written by
#: `body/mute.py:MuteSwitch.release_on_leave`, through the same `set` the
#: console's own unmute takes, and naming the `person.leave` row that caused
#: it (`cause`: `event`, `row_id`, `at`, `key`, `identity`). A leave with the
#: mute off writes nothing, so a count of these is a count of releases.
BODY_MUTE_RELEASED_EVENT = "body.mute_released"
#: BRIEF 501. One row per console mute SET BECAUSE HE SAID "MUTE YOURSELF":
#: written by `body/mute.py:MuteSwitch.mute_by_voice`, through the same `set`
#: the console's own mute takes, once the Pi's speaker report for the
#: acknowledgement's run has landed. Keys: `action` (`mute`), `muted`,
#: `clients`, `source` (`voice`) and `cause` (`event` `turn`, `run_id`,
#: `who`, `phrase_index`, `chars`, `at`) naming the turn that asked.
BODY_MUTE_BY_VOICE_EVENT = "body.mute_by_voice"
#: BRIEF 511: and its `cause` says how the acknowledgement ended -- `ack`
#: (`heard`, `cut`, `failed`, `unspoken`) and `ack_end` (the word that ended
#: it: `drained`, `cancelled`, `barge_in`, `barge-drop-queued`,
#: `tts_unavailable`, `refused`, `queue-age-cap`, ...), plus `barged_by` (the
#: run of his words over it) on a cut. One row per "mute yourself" his
#: BARGING WORDS TOOK BACK ("no, don't"): written by
#: `body/mute.py:MuteSwitch.mute_taken_back`, nothing set, nothing broadcast.
#: Keys: `action` (`taken_back`), `muted` (the state, unchanged), `source`
#: (`voice`), `cause` (the request's, with `ack` `cut` or `owed`,
#: `barged_by`, and `taken_back_by`: `run_id`, `phrase_index`, `chars`, `at`).
BODY_MUTE_TAKEN_BACK_EVENT = "body.mute_taken_back"
#: TASK 40 PART F. One row per RUN that carried an `[EMOTION:x]` tag: how many
#: frames went out, which tags, how many the prompt's near-miss table had to
#: map, and how many were dropped for being outside the eleven. It carries
#: `run_id`, so "what did this reply express" joins to `runs` on that column
#: in one query -- which is where the count per run lives, `runs` having no
#: column for it and `_append_run_row` being the engine's rather than the
#: tap's (`brain/body/emotion.py:EmotionTap._write_row` has the argument).
BODY_EMOTION_EVENT = "body.emotion"
#: TASK 43 PART A. The rest watcher's row (`brain/body/rest_watch.py`): one per
#: change of `resting`, one per emitted frame whose depth moved by
#: `FRAME_DEPTH_STEP` (0.05) or more, and one every `W_ROW_PERIOD_S` (5 min)
#: REGARDLESS of either, carrying `w` and `depth`. The fixed cadence is the
#: point and not a duplicate: `depth` is 0 until `W` falls below
#: `rest_drowsy_at` (0.35), which at tau 60 min is about the first 63 minutes
#: of a decay -- so a depth-triggered row writes NOTHING across the whole
#: stretch that tests whether tau and the night multiplier are right. `reason`
#: says which of the three fired, so the cadence rows are separable from the
#: event rows in one query. It wears `gateway` and the `body.` prefix for the
#: reason written above `BODY_POSE_EVENT`.
BODY_REST_EVENT = "body.rest"
#: TASK 140, 2026-10-12. THE CAMERA FREEZE SELF-HEAL'S TWO ROWS, and they are
#: two on purpose. `brain/body/camera_heal.py` writes
#: `body.camera_heal_decided` when a heal is CHOSEN or REFUSED -- carrying the
#: reason (`frozen`, `refused_min_interval`, `refused_ceiling`,
#: `refused_wedged`, `disarmed`), the frame age, the sequence, the sha16 and
#: the consecutive count -- and `body.camera_heal_outcome` for what the heal
#: ACHIEVED: `age_before_ms`, `age_after_ms`, `sha16_before`, `sha16_after`,
#: `sha_changed`, `seq_before`, `seq_after`, `elapsed_s`, `restart_ok` and
#: `healed`.
#:
#: WHY TWO EVENT NAMES AND NOT ONE WITH A `phase` FIELD. This project's most
#: frequent instrument fault is the instrument reporting the ATTEMPT and not
#: the RESULT -- six instances in one night, 2026-10-01 -- and the retired
#: `AppRestarter` is its monument: its whole operational history is one
#: `app_restart_requested` row with `status: None, error: TimeoutError`, from
#: which whether the camera healed cannot be derived
#: (`perception/src/perception/ingest_head.py`'s `CameraHealth`). Two names mean the question "did a
#: heal ever WORK" is one `event =` predicate with a denominator, rather than
#: one predicate plus a filter on a field that a writer can forget to set.
#: A `decided` row with `healing: true` and no matching `outcome` row is then
#: itself a reading: the process died mid-heal.
CAMERA_HEAL_DECIDED_EVENT = "body.camera_heal_decided"
CAMERA_HEAL_OUTCOME_EVENT = "body.camera_heal_outcome"
#: BRIEF 322, 2026-10-30. THE THIRD ROW OF THE SAME WATCHER, and it is about
#: an actor that is NOT this brain. At 06:52:25Z the Pi daemon's app manager
#: stopped the body app with **no HTTP POST of ours logged against it** --
#: body 0.8.11 had run 193 s from 06:49:14Z with motion clean -- and the
#: outage that followed was nearly attributed to whichever landing was in the
#: air, which is the attribution error this row exists to make impossible.
#:
#: THE DISCRIMINATOR IS A JOIN, NOT A WORD ON THE SUBJECT'S OWN ROW. Every
#: stop this brain issues is one of its own POSTs, and every one of those is
#: already on the record (`camera_heal`'s own `outcome` row, the console
#: route's, `app_restart_requested`). So a `Stopping app <name>` line in
#: `journalctl -u reachy-mini-daemon` with NO POST of ours inside
#: `camera_heal.POST_MATCH_S` of it is the daemon's own stop, by elimination,
#: and this row says so once per stop: `app`, `at` (the journal's own parsed
#: stamp), `line`, `our_posts_in_window`, `match_window_s` and `unit`.
#: `our_posts_in_window` is on the row because the claim rests on a ZERO and a
#: zero that is never printed cannot be told from an instrument that looked
#: nowhere.
#:
#: BRAIN-ONLY, AND DELIBERATELY NOT MIRRORED into `perception/row_keys.py`:
#: the writer is `brain/body/camera_heal.py` and perception has no reader, so
#: a copy there would be a second spelling with nothing behind it (the
#: `KEY_RUNG_PREFIXES` arrangement).
DAEMON_STOPPED_APP_EVENT = "body.daemon_stopped_app"
#: TASK 73, 2026-09-23. One row per `sfx` frame the brain SENDS
#: (`brain/body/sfx.py:SfxTap._write_row`): `bank`, `variant`, `stop`,
#: `run_id`, `session_id` and the frame's own wire stamp. Written because the
#: sfx tap had no sink at all -- the only record of a cue was an in-memory
#: counter a restart wipes, so "did the robot chirp for that tool call, and
#: when" was an hour of reading on the night the tool cue was found inaudible.
#: It carries `run_id` and joins to `runs` on that column, exactly as
#: `BODY_EMOTION_EVENT` does and for the reason written there.
BODY_SFX_EVENT = "body.sfx"
#: TASK 111 D.4, 2026-09-26. One row per ack chirp the tap SUPPRESSED -- which
#: `BODY_SFX_EVENT` structurally cannot carry, because that row is written from
#: `_send` and a suppression sends no frame. Until this event the only record of
#: a suppressed acknowledgement was `ack_suppressed_speaking` /
#: `ack_suppressed_clobbered` on `/health`: in-memory counters a restart zeroes,
#: which read "untested" for a week while their triggers fired dozens of times.
#:
#: A SECOND NAME RATHER THAN A FIELD ON `body.sfx`. That row's contract is "one
#: per frame the brain SENT" and every reader of the rows written since
#: 2026-09-23 counts them as cues the robot made; a row with no frame behind it
#: under the same name would change what every past count means. It carries
#: `bank` so the two names join, and `run_id` so both join to `runs` on that
#: column, exactly as `BODY_SFX_EVENT` does.
BODY_SFX_SUPPRESSED_EVENT = "body.sfx_suppressed"
#: The row's own field, and the two values it takes. They are the words the
#: in-memory counters are named for (`ack_suppressed_speaking`,
#: `ack_suppressed_clobbered`), so `/health` and the ledger are one fact under
#: one pair of names and not two spellings of it -- the `pcm_sec` /
#: `pcm_seconds` rule applied before the second reader exists.
SFX_SUPPRESSED = "suppressed"
SFX_SUPPRESSED_SPEAKING = "speaking"
SFX_SUPPRESSED_CLOBBERED = "clobbered"
#: TASK 80, 2026-09-24. One row per REPLY, from the body's `speaker_report`
#: frame (contract 3.11): the receive buffer's depth, the underruns, the
#: samples dropped and how far behind the stream the speaker was, all as
#: DELTAS over that reply. It carries `run_id` and joins to `runs` and
#: `tts_trace` on that column, exactly as `BODY_SFX_EVENT` and
#: `BODY_EMOTION_EVENT` do and for the reason written there.
#:
#: WHAT IT REPLACES AS THE INSTRUMENT. Until it existed the only speaker
#: evidence was `status.audio_detail`'s cumulative counters -- 650 underruns
#: over ~119.6 h with no run id and no timestamp on any of them -- so "did the
#: Pi underrun during his replies" could not be answered for a single past
#: reply (2026-09-23). It wears `gateway` and the `body.` prefix for the
#: reason written above `BODY_POSE_EVENT`.
BODY_SPEAKER_EVENT = "body.speaker"

#: THE PLAYBACK FIGURE ON THAT ROW, in SECONDS, under the body's own spelling
#: (`body/src/body/frames.py:543` derives it as `samples_out / device_rate`;
#: `brain/body/telemetry.py` carries it onto the row unaltered).
#:
#: IT IS A CONSTANT BECAUSE IT NOW HAS A READER IN ANOTHER MODULE. Until
#: 2026-10-03 nothing outside `brain/body/telemetry.py` named it, and the row
#: is written as a dict literal, which the lint does not flag. The console's
#: speech page now reads it (`console/mind_views.py:_played_by_run`) because
#: this row -- written after the device drained -- is the only place the
#: figure is reliably present: 12 rows, 12 with `played_s`, 12 with `run_id`
#: since the 04:42:22Z restart, against 0 of 12 on `turn_marks`. A reader and
#: a writer across a module boundary share the key as one constant, never as
#: two strings; `pcm_sec` against `pcm_seconds` (task 34) is the rule's own
#: case.
#:
#: SECONDS HERE, MILLISECONDS ON `PLAYED_MS_PI`. The conversion lives in
#: `brain/turn/played.py:played_ms` and nowhere else, so the two cannot round
#: differently, and the names say which axis each is on.
BODY_SPEAKER_PLAYED_S = "played_s"
#: The sample count the figure above is derived FROM, beside it on the row for
#: the reason results 118 8.5 exists: the published figure was built from
#: `cleared_samples`, a discard counter, and the count that measures playback
#: was not on the row at all. Declared, not read by anything today.
BODY_SPEAKER_SAMPLES_OUT = "samples_out"
#: **260 AMENDMENT (2026-10-24): WHICH INSTANT THE REPLY WINDOW IS MEASURED
#: FROM FOR THIS RUN**, written on the row whose arrival decides it.
#:
#: 260 shipped with the window's base at the GATEWAY's drain -- the instant
#: this process stopped handing the socket PCM -- and results 267 measured the
#: room draining 1.929 s later, so the first turn after a reply missed a 30 s
#: window by 0.754 s that the room's own end would have admitted. The base is
#: now RE-STAMPED when this row's frame lands, which is the brain's first
#: knowledge that the device finished playing.
#:
#: **IT RECORDS THE OUTCOME, NOT THE OCCASION, which is why the key is worth
#: a row at all.** The row's existence already says a report arrived; what it
#: cannot say is whether the re-stamp TOOK -- it is refused for a run the
#: addressing state is not holding a base for, for a CLOSED state, and for a
#: report later than `addressing.SPEAKER_REPORT_BOUND_S` past the gateway's
#: drain. So `speaker` and `gateway` here are two different histories for one
#: row shape, and a census that found only the row could not tell them apart.
#: A turn with NO row of this kind is on the gateway base by that absence,
#: which is the one case this key cannot carry and the reason the absence is
#: written down here instead.
#:
#: THE VALUES ARE THE ADDRESSING LAYER'S (`social/rows.py:ADDRESSING_BASES`),
#: which aliases this constant rather than spelling the key a second time.
#: `brain/body/` must not import `social/` (personality.md 3.2), so the value
#: arrives through the callback `brain/app.py` binds and this module never
#: names one.
BODY_SPEAKER_WINDOW_BASE = "window_base"
#: TASK 168 ITEM 2, 2026-10-14. ONE ROW PER CHANGE OF THE GAZE RELAY'S DROP
#: STATE: frames being offered to the policy and every one refused, then not.
#:
#: **WHY IT EXISTS: THE PAIR REACHED NO ROW AT ALL.** `gaze_relay.ReachWindow`
#: has carried `passed` / `policy_dropped` since task 149 item 3 and published
#: them to `/health` ONLY. The all-time ledger census for any event matching
#: `%gaze%` or `%relay%` returns exactly one event, `social.gaze_policy`, and
#: nothing carrying `passed` or `policy_dropped` (gx10-1, 2026-10-14). So for
#: the 27.449 s freeze of 2026-10-13T23:40Z the pair was unrecoverable 70
#: minutes later and the whole chain had to be reconstructed by inference --
#: from an instrument whose own docstring cites the 2026-10-09 reading
#: (`passed` 22 against `dropped` 8,429) as the reason it was built.
#:
#: **ON CHANGE, NEVER PER TICK.** The relay polls at about 8 Hz; a row a poll
#: is 691,200 rows a day and the camera watcher's change-of-reason rule already
#: settles this. On change, a 36-second drop is TWO rows and a census can find
#: the next one in one query.
#:
#: **A POLL THAT OFFERED THE POLICY NOTHING IS NOT A STATE.** `offered` is
#: `passed + policy_dropped` over the span, and a span with `offered == 0` is an
#: idle feed, which says nothing about whether frames would have been refused;
#: those polls are COUNTED (`blind_polls`) and change no state, because a zero
#: refusal count against zero offers is the free zero this repo keeps paying
#: for.
BODY_GAZE_DROP_EVENT = "body.gaze_drop"
#: The row's own fields. **BOTH WHOS, ALWAYS PRESENT, NULL WHEN THERE IS NONE.**
#: `social.gaze_policy`'s `who` is added only when non-None
#: (`gaze_policy.py:307-322`) and so is present on 1,372 of 12,861 rows on
#: this box on 2026-10-14, 10.7 percent -- brief 168's 1,332 of 12,749 is the
#: same rate a few hours earlier, so the RATE is the figure and the count
#: carries its date. An absent key reads to a `.get()` as "no target" rather
#: than "Explore", which is the conditional-key fault this project has recorded
#: twice. `policy_who` is the key the policy HOLDS and `frame_who` the key the
#: last face frame CARRIED, both in roster-key space (`gaze_policy.frame_who`),
#: because the whole fault is that those two were different strings for one man.
#: NO BEARING AND NO POSE goes on the row, `describe()`'s rule: `room_now`
#: already carries where people are.
GAZE_DROP_DROPPING = "dropping"
GAZE_DROP_POLICY = "policy"
GAZE_DROP_POLICY_WHO = "policy_who"
GAZE_DROP_FRAME_WHO = "frame_who"
GAZE_DROP_OFFERED = "offered"
GAZE_DROP_PASSED = "passed"
GAZE_DROP_REFUSED = "policy_dropped"
GAZE_DROP_FOR_S = "for_s"
GAZE_DROP_POLLS = "polls"
GAZE_DROP_BLIND_POLLS = "blind_polls"
GAZE_DROP_TRANSITIONS = "transitions"
#: The keys a `BODY_GAZE_DROP_EVENT` row may carry, for the round-trip test.
#: EQUALITY, not containment, so a writer that drops one fails here too.
GAZE_DROP_WRITES: frozenset[str] = frozenset({
    EVENT, GAZE_DROP_DROPPING, GAZE_DROP_POLICY, GAZE_DROP_POLICY_WHO,
    GAZE_DROP_FRAME_WHO, GAZE_DROP_OFFERED, GAZE_DROP_PASSED,
    GAZE_DROP_REFUSED, GAZE_DROP_FOR_S, GAZE_DROP_POLLS,
    GAZE_DROP_BLIND_POLLS, GAZE_DROP_TRANSITIONS,
})

#: TASK 242: ONE ROW PER WINDOW FOR THE FIVE LOOK-ASIDE COUNTERS.
#:
#: **WHY A NEW ROW RATHER THAN A FIELD ON AN EXISTING ONE.** Task 226 built the
#: five counters to make an absent behaviour name its cause -- `asides` beside
#: `asides_unwired`, `asides_no_band`, `asides_band_error` and
#: `asides_deferred`, five mutually exclusive readings where `asides 0` alone
#: says nothing. All five are BOOT-WIDE on `DriverCounts` and reach
#: `/health` and NO ROW (`GazePolicyDriver.snapshot`'s
#: `dict(self.counts.__dict__)`), so a question about a PAST window -- "the
#: head never looked away during that exchange; which of the five zeros was
#: it" -- has no delta to read, which is the `ReachWindow` fault task 168
#: closed for the drop pair and left open for these. `asides` itself is
#: countable from the per-event aside rows `social.gaze_policy` already
#: carries; the four refusals have nothing.
#:
#: `body.gaze_drop` cannot carry them: it writes on CHANGE of the drop state
#: and returns None otherwise, so a healthy feed that never drops writes no
#: row for hours and the window a reader asks about has none. Checked rather
#: than assumed -- that is what makes this a new row and not a field.
#:
#: **PERIODIC AND UNCONDITIONAL, which is the opposite of `body.gaze_drop` and
#: for the opposite reason.** At ~8 Hz a per-poll row is 691,200 a day and the
#: drop watch rightly writes on change; here the unit IS the window, one row
#: per `ASIDE_WINDOW_S`, written whether the counters moved or not. A row of
#: five zeros is a quiet window and an ABSENT row is a dead writer, and those
#: two must not read alike -- an on-change rule here would make "nothing
#: happened" and "the instrument stopped" the same silence, which is the free
#: zero this repo keeps paying for.
#:
#: Deltas, with the window's own length beside them (`ReachWindow`'s rule: a
#: reader never divides by a window length they had to guess) and the
#: boot-wide total of the one counter that has a cadence, so a reader can tell
#: a missed row from a quiet one without a join.
BODY_GAZE_ASIDES_EVENT = "body.gaze_asides"
#: The five counters as DELTAS over the closed window. The names are
#: `DriverCounts`' own field names, because a row key that renamed them would
#: be the two-spellings fault between the counter and its row.
GAZE_ASIDES_TAKEN = "asides"
GAZE_ASIDES_UNWIRED = "asides_unwired"
GAZE_ASIDES_NO_BAND = "asides_no_band"
GAZE_ASIDES_BAND_ERROR = "asides_band_error"
GAZE_ASIDES_DEFERRED = "asides_deferred"
#: The window this row is the delta over, and how long it really was: the
#: nominal length and the measured one, because a relay whose poll loop
#: stalled closes a long window and a reader who assumed the nominal would
#: divide by the wrong number.
GAZE_ASIDES_WINDOW_S = "window_s"
GAZE_ASIDES_FOR_S = "for_s"
#: The boot-wide total of `asides` at the window's close, so two consecutive
#: rows that disagree with their own deltas say a row was lost.
GAZE_ASIDES_TOTAL = "asides_total"
#: Which window this is since the process started, counting from 1. An
#: instrument's own sequence, for the same reason `GAZE_DROP_TRANSITIONS` is
#: on the drop row: a reader can see a gap without a timestamp join.
GAZE_ASIDES_WINDOWS = "windows"
#: The keys a `BODY_GAZE_ASIDES_EVENT` row may carry, for the round-trip test.
#: EQUALITY, not containment, so a writer that drops one fails here too --
#: which is the arm `GAZE_POLICY_KEYS` could not be, and `bearing_deg` sat
#: undeclared on every task 226 aside row because of it.
GAZE_ASIDES_WRITES: frozenset[str] = frozenset({
    EVENT, GAZE_ASIDES_TAKEN, GAZE_ASIDES_UNWIRED, GAZE_ASIDES_NO_BAND,
    GAZE_ASIDES_BAND_ERROR, GAZE_ASIDES_DEFERRED, GAZE_ASIDES_WINDOW_S,
    GAZE_ASIDES_FOR_S, GAZE_ASIDES_TOTAL, GAZE_ASIDES_WINDOWS,
})
#: The five counter FIELDS, in one list, so the window's delta, the row and
#: the test walk one declaration (`ReachWindow.FIELDS`' own convention).
GAZE_ASIDES_FIELDS: tuple[str, ...] = (
    GAZE_ASIDES_TAKEN, GAZE_ASIDES_UNWIRED, GAZE_ASIDES_NO_BAND,
    GAZE_ASIDES_BAND_ERROR, GAZE_ASIDES_DEFERRED,
)

#: BRIEF 378: THE CONVERSATION HOLD'S ARM AND RELEASE, one row per EDGE.
#: Before 378 the hold had counters on `/health` and no row, so a read of six
#: open conversations could say "hold ticks 262 of 8037" and not WHEN the head
#: was held. Written by `GazeRelay.hold_head` on a new episode and by
#: `release_head` when an armed hold is let go; no person key (the hold's rule).
BODY_GAZE_HOLD_EVENT = "body.gaze_hold"
#: `arm` or `release`.
GAZE_HOLD_EDGE = "edge"
GAZE_HOLD_ARM = "arm"
GAZE_HOLD_RELEASE = "release"
#: The relay's episode count at the edge.
GAZE_HOLD_EPISODE = "episode"
#: Seconds left on the hold's window at the edge (null with no window).
GAZE_HOLD_LEFT_S = "left_s"
#: On a release: had the window already run out (true) or was it let go early
#: (false). Null on an arm.
GAZE_HOLD_EXPIRED = "expired"
#: The addressing gate's conversation flag at the edge, as the relay reads it.
GAZE_HOLD_FLAG = "conversation"
#: Glances spent in this episode at the edge.
GAZE_HOLD_GLANCES = "glances"
#: BRIEF 651: WHICH HOLD. `conversation` is 378's hold on the person he is
#: talking with; `look` is the camera's closer look, held on a thing from the
#: turn to the frame (`GazeRelay.hold_look`).
GAZE_HOLD_REASON = "reason"
GAZE_HOLD_REASON_CONVERSATION = "conversation"
GAZE_HOLD_REASON_LOOK = "look"
#: BRIEF 651: on a look's release, the event that ended it (`frame`, `failed`,
#: `voice`, `cancelled`); null on every arm and on a conversation release.
GAZE_HOLD_ENDED = "ended"
GAZE_HOLD_WRITES: frozenset[str] = frozenset({
    EVENT, GAZE_HOLD_EDGE, GAZE_HOLD_EPISODE, GAZE_HOLD_LEFT_S,
    GAZE_HOLD_EXPIRED, GAZE_HOLD_FLAG, GAZE_HOLD_GLANCES,
    GAZE_HOLD_REASON, GAZE_HOLD_ENDED,
})

BODY_EVENTS: frozenset[str] = frozenset({
    BODY_POSE_EVENT, BODY_TOUCH_EVENT, BODY_IMU_EVENT, BODY_GESTURE_EVENT,
    BODY_MUTE_RELEASED_EVENT, BODY_MUTE_BY_VOICE_EVENT, BODY_MUTE_TAKEN_BACK_EVENT,
    BODY_EMOTION_EVENT, BODY_REST_EVENT, BODY_SFX_EVENT,
    BODY_SPEAKER_EVENT,
    BODY_SFX_SUPPRESSED_EVENT, BODY_DOA_EVENT,
    CAMERA_HEAL_DECIDED_EVENT, CAMERA_HEAL_OUTCOME_EVENT,
    DAEMON_STOPPED_APP_EVENT,
    BODY_GAZE_DROP_EVENT, BODY_GAZE_ASIDES_EVENT, BODY_GAZE_HOLD_EVENT,
    BODY_MOTOR_FAULT_EVENT, BODY_HEAD_FOLLOW_EVENT, BODY_TONE_EVENT,
})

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
RECALL_UNSCOPED_REFUSED_SOURCE = "gateway"

#: The `$.event` name. Keyed on `EVENT` above, like every other ledger event
#: here -- a census that groups by `$.job` will not see this row, and is not
#: meant to.
#: BRAIN-ONLY, DELIBERATELY, on 177's precedent (the `TOOL_LOOP_REFUSED_READ_ONLY`
#: note below). 185's brief asked for both `row_keys` modules; the row is written
#: only by `brain.context.recall` and perception carries no `RECALL_*` name, so
#: declaring it there would declare a key that module's writers never write.
#: `test_the_two_keys_modules_agree` builds `MIRRORED` from `vars(pk)`, so
#: mirroring applies to names perception HAS.
RECALL_UNSCOPED_REFUSED_EVENT = "recall.unscoped_refused"

#: Every key the refusal row carries, so a reader names one of these or it
#: names nothing. Asserted equal to the real row in
#: `tests/rules/test_recall.py::test_the_refusal_row_is_the_declared_shape`.
RECALL_UNSCOPED_REFUSED_WRITES: frozenset[str] = frozenset({
    EVENT, "reason", "caller",
})


# =====================================================================
# BRIEF 616: a hold of the event loop inside a reply, one row per hold
# =====================================================================
#
# `loop_watch.LoopLagWatch` writes it (through `Brain._record_loop_reply_hold`,
# on the watch's own thread) for every hold of one audio block or more while
# `SpeechHold.reply_coming` is up, up to that reply's last audio. Outside a
# reply a hold is still the 200 ms WARNING line and writes no row.
#
# BRAIN-ONLY, on 177's precedent (the `TOOL_LOOP_REFUSED_READ_ONLY` note
# below): perception writes no such row. NOT in `LINTED_EVENTS`.

#: `ledger.source`. The reply hold is the scheduler's (`scheduler.hold`).
LOOP_REPLY_HOLD_SOURCE = "scheduler"

#: The `$.event` name, keyed on `EVENT` like every other ledger event here.
LOOP_REPLY_HOLD_EVENT = "loop.reply_hold"

#: Every key the row carries: the hold (`ms`, at least `floor_ms`), the frame
#: the sampler named inside it (`frame`, the innermost frame of this
#: repository's code, None when unsampled), the task the loop was stepping,
#: the sampled stack innermost last, a garbage collection's share when one ran
#: (`gc_ms`), and the runs whose reply was coming (`run_ids`, for the join to
#: `turn_marks`). BRIEF 793 (3): and the store read made on the loop inside
#: the hold that took longest (`read`, e.g. `query turns`), the first frame
#: outside the store that made it (`read_site`) and its own wall (`read_ms`);
#: all three None when no store read was made inside it.
LOOP_REPLY_HOLD_WRITES: frozenset[str] = frozenset({
    EVENT, "ms", "floor_ms", "frame", "task", "stack", "gc_ms", "run_ids",
    "read", "read_site", "read_ms",
})


# =====================================================================
# TASK 73 D.1: the `tool_loop` row, named once for its READER
# =====================================================================
#
# The turn engine has written this row since task 12 Part B
# (`brain/turn/engine.py:_record_tool_loop`) and until D.1 nothing outside
# that process read it. D.1 gives it a reader INSIDE the brain -- the history
# fold (`brain/context/history.py:HistorySource.tool_calls_by_run`), which
# asks one question of it: did this run make a tool call at all.
#
# WHY THE KEYS LIVE HERE AND NOT IN `brain/turn/rows.py`, WHICH IS WHERE THE
# ROW'S OTHER KEYS LIVE (`TOOL_DELTAS_SEEN` and friends, task 73 A.1).
# `brain.turn` imports `brain.context` (`turn/engine.py:93`); the reverse is
# a cycle, so `context/history.py` cannot import `turn/rows.py`. `row_keys`
# is the module both may import and is exactly what it exists for: "a reader
# and a writer share the key as one constant, never as two strings".
#
# NOT in `LINTED_EVENTS`, deliberately. The lint fires on every occurrence of
# a declared name in the tree, and `"tool_loop"` appears as a literal in the
# bench scripts and result documents of tasks 71 and 73, which are a record
# and are not edited to suit a lint.

#: `ledger.source` the row is written under. The turn engine's own writer
#: label, shared with every other row `RunEngine` writes.
TOOL_LOOP_SOURCE = "gateway"

#: The `json` key that carries the event name, and the name itself. One row
#: per turn that was OFFERED tools.
TOOL_LOOP_EVENT_KEY = "event"
TOOL_LOOP_EVENT = "tool_loop"

#: `json.run_id`. The join to `turns.run_id`, which is how the fold finds the
#: row for an assistant turn it is about to carry.
TOOL_LOOP_RUN_ID = "run_id"

#: `json.calls`. `run.tool_calls_made`: the number of individual tool calls
#: the model asked for across every iteration of the loop, counted at the
#: moment the ask arrived and not at the moment the tool returned. This is
#: the field `bench/73/gx10-1/partB/b1_promise.py` defines `kept` by
#: (`sum(r["calls"] for r in rows) > 0`), and D.1 reuses it rather than
#: `tool_calls` rows: over the 173 promise turns in the store the two
#: disagree on 4, every one of them a turn that DID keep its call and has no
#: `tool_calls` row, and a disagreement in that direction cuts a real turn
#: out of the robot's memory.
TOOL_LOOP_CALLS = "calls"

#: `json.opens_with_promise`. TASK 104 ITEM 4, AND IT IS A CONTRACT CHANGE TO
#: A LIVE ROW: one boolean, `context.history.opens_with_promise(run.text)`
#: evaluated by the turn engine at the instant the row is written.
#:
#: WHY IT IS ON THE ROW AT ALL. The promise-without-a-call is measured today
#: by re-running a text predicate offline over `turns.text`, which is Ryan's
#: conversation, every time anyone wants the rate (results 104 §4.1 did
#: exactly that, twice, with two predicates). The predicate already exists as
#: LIVE PRODUCTION CODE -- task 73 D.1 calls it on the fold path for every
#: assistant turn -- so its verdict is free at row time, and with it beside
#: `calls` the conditional rate is `opens_with_promise AND calls = 0` in one
#: query over the ledger alone.
#:
#: WHAT IT CAN AND CANNOT REVEAL. It is the answer to one yes/no question
#: about the SHAPE of the robot's own opening clause -- did it match
#: `_PROMISE_TIME` or `_PROMISE_INTENT`. It carries no character of the
#: reply, none of Ryan's words, and nothing about the scene. It is not
#: reversible: a `true` says the reply opened with one of a dozen fixed
#: English openers and says nothing about the rest of the sentence.
#:
#: IT IS THE PREDICATE ON `run.text`, WHICH IS `turns.text` BYTE FOR BYTE
#: (`engine._persist_assistant_turn` writes `"text": run.text`), so the field
#: and an offline re-run agree by construction rather than by luck. Two
#: honest caveats: on a run that ERRORED mid-reply the row sees the partial
#: text the turn row will also carry; and the dead-air placeholder
#: (`engine._speak_placeholder`) appends to `run.text`, so a turn whose model
#: said nothing before its first tool call can open with the BRAIN's line --
#: which is true of `turns.text` too, and is therefore the same population.
TOOL_LOOP_OPENS_WITH_PROMISE = "opens_with_promise"

#: TASK 177. Calls this turn asked for and did not get, because the turn was
#: one the robot started itself and the tool changes the world. The wall is
#: `ToolRegistry.execute` against `ToolContext.read_only`; this is the number
#: that makes it readable, since a refusal that only logs is a degradation
#: whose single symptom is an absence.
#:
#: **ARRIVING, NOT MOVED.** Every row written from the landing restart carries
#: this key and no row before it does, so a window spanning that restart
#: branches on KEY PRESENCE and never on 0 -- the `tts_trace` rule, and the
#: same note `TOOL_LOOP_OPENS_WITH_PROMISE` carries above.
#:
#: BRAIN-ONLY, DELIBERATELY. The brief asked for it in BOTH `row_keys`
#: modules; `tool_loop` is a row only the brain writes and perception's module
#: carries no `TOOL_LOOP_*` name at all. `test_the_two_keys_modules_agree`
#: builds `MIRRORED` from `vars(pk)`, so mirroring applies to names
#: perception HAS -- declaring this one there would be declaring a key that
#: module's writers never write, which is the invented-spelling fault from the
#: declaration side (results 177).
TOOL_LOOP_REFUSED_READ_ONLY = "refused_read_only"

#: **WHOSE TURN IS HIS** (task 181). `turns.role='user'` is NOT "Ryan said
#: this": migration 0020 gave the social layer `role='user'` rows with
#: `source='social'` -- the robot's own impulses, written where a person's
#: turn goes -- and two readers have already reset his quiet timer on the
#: robot talking to itself. `overheard` is speech not addressed to it and
#: `NULL` is every unlabelled internal path (presence, the proposer), so his
#: two channels are these and are named ONCE.
#:
#: `tools/quiet_gate.py:599` slices the same pair out of the schema's own
#: CHECK as `RYAN_SOURCES`, and that is the authority; this is the brain-side
#: spelling because `brain/` does not import `tools/`. The two are held equal
#: by `tests/rules/test_inner_life.py::test_his_sources_agree_with_the_quiet_gate`,
#: which is the `row_keys` mirror rule pointed at a tool.
TURN_ROLE_HIS = "user"
HIS_TURN_SOURCES: tuple[str, ...] = ("voice", "web")

#: **BRIEF 687: A LINE HE TALKED PAST IS NOT HIS WORDS TWICE.** Migration
#: 0029's column: the `turns.id` of the row that replaced this one, written by
#: `Store.mark_superseded` when the merge's joined row is appended. NULL on
#: every other row.
TURN_SUPERSEDED_BY = "superseded_by"


def is_superseded(row: Mapping[str, Any]) -> bool:
    """BRIEF 687: has this `turns` row been replaced by a later one (the merge
    folded its words into the next run's row)? A row that does not carry the
    column (a double, a projection) is not."""
    return row.get(TURN_SUPERSEDED_BY) is not None


def is_his_words(row: Mapping[str, Any]) -> bool:
    """BRIEF 687: THE ONE DEFINITION OF "A ROW THAT IS HIS WORDS": his role,
    one of his two channels, and not a line he talked past. Every reader of
    his words asks this, and `mind.common.is_his_words` is its deliberate
    duplicate (`mind` imports nothing), held equal by
    `tests/rules/test_687_a_line_he_talked_past_is_not_in_the_record_twice.py`."""
    return (row.get("role") == TURN_ROLE_HIS
            and str(row.get("source") or "") in HIS_TURN_SOURCES
            and not is_superseded(row))

#: Every key `RunEngine._record_tool_loop` writes, so a reader names one of
#: these or it names nothing -- the `pcm_sec`/`pcm_seconds` shape.
TOOL_LOOP_WRITES: frozenset[str] = frozenset({
    "event", "run_id", "session_id", "tools_offered", "iterations", "calls",
    "ms", "cap_hit", "final_no_tools", "truncated", "max_iterations",
    "tool_deltas_seen", "tool_deltas_dropped", "request1_finish_reason",
    # TASK 104 ITEM 4, added 2026-09-25. A contract change to a live row:
    # every row written from that restart carries this key and no row before
    # it does, so a window spanning it branches on KEY PRESENCE and never on
    # false (task 84's rule for the `tts_trace` change, in the other
    # direction). `docs/contracts/store.md`'s `tool_loop` paragraph has the
    # dated note.
    #
    # Spelled through the constant, unlike the fourteen above it: those
    # predate the constant and their drift is caught by the round-trip test,
    # but a key with a name has no excuse to be a second string here.
    TOOL_LOOP_OPENS_WITH_PROMISE,
    TOOL_LOOP_REFUSED_READ_ONLY,
})

# =====================================================================
# TASK 221: THE PER-CALL ROW. One `ledger` row per TOOL CALL, written at the
# registry's one run site, because the `tool_loop` row above is per RUN and
# cannot answer "which tool, and did it work".
#
# **IT EXISTS BECAUSE A QUESTION COULD NOT BE ANSWERED FROM THE STORE.** Six
# Roon tools were offered to Ryan on 2026-10-17 and two of them -- `roon_search`
# and `roon_play` -- could never have worked (`search_media` is not on the
# installed `roonapi`, and `play_media` was handed `[kind, query]` where it
# wants a browse path). Every call returned a polite `{"ok": false, "error":
# ...}` refusal, which is the designed behaviour, so nothing raised, nothing
# logged above INFO, and the store held no row naming the tool: the fail-open
# family (CLAUDE.md, five instances by 2026-10-08) wearing a correct refusal's
# clothes. A degradation whose only symptom is an absence needs a row a census
# can read.
#
# **ARGUMENT KEYS, NEVER VALUES.** A tool's arguments carry Ryan's words -- a
# search query is what he asked for -- and this row is a service record, not
# his conversation. The keys say which shape was called; the words stay in the
# brain's own store where his turns live. Same rule as the TTS timing lines
# and the clip ledger carrying chars and not content.
TOOL_CALL_EVENT = "tool_call"
TOOL_CALL_SOURCE = "gateway"
#: The family (`roon`, `memory`, ...) so a census can ask about an integration
#: without matching on tool-name prefixes, which is two strings for one fact.
TOOL_CALL_FAMILY = "family"
TOOL_CALL_NAME = "tool"
TOOL_CALL_OK = "ok"
#: The exception's CLASS, never its message: a message can carry a path, a
#: host or an argument the row is not allowed to hold, and the class is what a
#: census groups by. `AttributeError` here is exactly the row that would have
#: named the Roon defect on its first call.
TOOL_CALL_ERROR_CLASS = "error_class"
#: **OUR OWN REFUSAL REASON, AS A SLUG AND NEVER A SENTENCE** (221 step 3).
#: `error_class` says what went wrong in the library; this says what WE refused
#: and why, which is the difference between "the core is unhappy" and "the model
#: called it wrong". A slug because a sentence carries whatever the sentence
#: carries -- a zone name, a path, a query that is his words -- and because a
#: census groups by it. The writer records it only when it matches the slug
#: shape, so a tool that returns prose under this key contributes nothing
#: rather than smuggling a sentence in.
TOOL_CALL_REASON = "reason"
#: `[a-z][a-z0-9_]{0,39}`: lowercase, no spaces, bounded. A refusal message
#: cannot satisfy it by accident.
TOOL_CALL_REASON_RE = r"\A[a-z][a-z0-9_]{0,39}\Z"
TOOL_CALL_MS = "ms"
TOOL_CALL_ARG_KEYS = "arg_keys"
TOOL_CALL_RUN_ID = "run_id"
#: **TASK 287: DID THE EXECUTOR HAVE TO READ ITS SERVICE TWICE?** `ms` says
#: how long the call took and `ok` says whether it worked; neither can tell a
#: call that answered first time from one that answered only because the
#: executor re-issued it after its library abandoned a poll. Those are two
#: different healths of the same service, and the second is the one that tells
#: a census the ceiling is being approached before it is reached.
#:
#: BOOLEAN, AND READ AS `is True` RATHER THAN FOR TRUTH: the writer takes it
#: from the executor's own answer body, and a truthy string or a count arriving
#: under this name would be recorded as a retry that may not have happened.
#: `False` on a tool that re-issues nothing is the honest reading and not a
#: missing value -- every call in this population either re-read its service or
#: did not.
#:
#: The name is Roon's word (`roon_search` and `roon_browse` are the only
#: executors that re-read anything today, `brain/integrations/roon.py`
#: `BrowseMarks`), and it is declared HERE so the reader and the writer share
#: ONE constant rather than agreeing by spelling.
TOOL_CALL_BROWSE_RETRIED = "browse_retried"
#: **BRIEF 741b (1): WHAT A READ RETURNED, BY ID AND STANDING.** A
#: `recall_memory` call (and its page read) lists the rows it handed the model:
#: `{"table": turns|ledger|state, "id": <int>, "standing": <how it is known>}`,
#: ids only and never a word of them, so a pass's question can cite each row
#: it rests on in its own standing (`memory.pass_cites`). `[]` on every call
#: that returned no row of the store. The executor hands them to the registry
#: under `registry.RETURNED_RESULT_KEY`, which the model never sees.
TOOL_CALL_RETURNED = "returned"
#: The tables and standings a returned ref may name; anything else is dropped.
TOOL_CALL_RETURNED_TABLES: frozenset[str] = frozenset({"turns", "ledger", "state"})
TOOL_CALL_RETURNED_STANDINGS: frozenset[str] = frozenset(
    {"told", "found", "seen", "heard", "overheard", "thought", "said"})
#: At most this many refs on one row (the tool's own lines are fewer).
TOOL_CALL_RETURNED_MAX = 40

#: Every key the registry's run site writes, so a reader names one of these or
#: it names nothing.
TOOL_CALL_WRITES: frozenset[str] = frozenset({
    "event", TOOL_CALL_FAMILY, TOOL_CALL_NAME, TOOL_CALL_OK,
    TOOL_CALL_ERROR_CLASS, TOOL_CALL_REASON, TOOL_CALL_MS, TOOL_CALL_ARG_KEYS,
    TOOL_CALL_RUN_ID, "session_id", TOOL_CALL_BROWSE_RETRIED, TOOL_CALL_RETURNED,
})

#: BRAIN-ONLY, for the reason `TOOL_LOOP_REFUSED_READ_ONLY` gives above:
#: perception writes no tool-call row, and declaring the name in its module
#: would declare a key that module's writers never write.


#: What the history fold reads off the row. A strict subset of the writes,
#: asserted as one in `tests/rules/test_promise_history_cut.py`.
TOOL_LOOP_READS: frozenset[str] = frozenset({
    TOOL_LOOP_EVENT_KEY, TOOL_LOOP_RUN_ID, TOOL_LOOP_CALLS,
})


# =====================================================================
# the swallowed exception -- `brain/app.py`'s background handlers
# =====================================================================

# WHY THIS ROW EXISTS. On 2026-09-25 a one-line type error in
# `context/assembly.py` made `refresh_history` raise on every turn, and the
# robot answered nothing for six runs. The exception was NOT silent:
# `brain.log` carried it as a WARNING from 46 ms after the boot that landed
# it, 48 lines of it, caught by two `except Exception` handlers --
# `Brain._seal_before_warm` (the prefix warm's pre-seal) and
# `Brain.reseal_history`, whose docstring says "Never raises". Nobody read
# them for two days.
#
# THE HANDLERS ARE CORRECT and this does not change them: they exist so a
# background failure never costs Ryan a turn. The defect is that a swallowed
# exception left no COUNTABLE trace -- only log lines, which no routine read
# passes over. This is the row, so "did anything swallow an exception since
# the last boot" is a `select count(*)` and not a grep over a transcript.
#
# NEVER THE EXCEPTION MESSAGE. The class name and a hash of `repr(exc)`, and
# nothing else. `str(exc)` is a field we do not control, and `reseal_history`
# sits on the HISTORY path, whose whole content is Ryan's conversation: a
# `KeyError` or `ValueError` raised from a text-handling line can carry a
# fragment of it. The message stays in `brain.log`, which is already governed
# as a transcript-bearing file; the row carries what can be counted. This is
# that rule applied to the instrument built to replace reading `brain.log`.

#: `ledger.source` and `ledger.writer`. `gateway` for the reason
#: `BRAIN_STARTED_EVENT`, `TURN_CUT_EVENT` and the `body.*` rows all wear it:
#: `ledger.source` is CHECK-constrained (widening it is a full rebuild of the
#: table and its external-content FTS5 index) and `gateway` is already "this
#: side of the process talking about itself". `context/recall.py:
#: LEDGER_SOURCES` excludes `gateway`, so nothing here is ever put in front of
#: the model as a memory. VERIFIED against `app.py:START_LEDGER_SOURCE` and
#: `Brain._record_history_row`, which are the two writers already on this path.
SWALLOWED_SOURCE = "gateway"
SWALLOWED_WRITER = "brain.app"

#: The event name. ONE constant, imported by the writer (`app.py:
#: Brain._record_swallow`) and by every reader -- CLAUDE.md, "a reader and a
#: writer share the key as one constant, never as two strings", the
#: `pcm_sec`/`pcm_seconds` shape that has cost five findings. Read it back
#: with `select count(*) from ledger where
#: json_extract(json,'$.event')='swallowed_exception'`.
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

#: **255 STEP 4: `json.event` FOR THE ROW A FLOOR WRITES ABOUT ITSELF.** One
#: row per crossing into inert, not one per decision -- so a count on this
#: event is a count of SPELLS, and a second row for the same question means
#: the floor cleared in between and went quiet again. Read it back with
#: `select count(*) from ledger where
#: json_extract(json,'$.event')='social.floor_inert'`. It lands on
#: `DECISION_SOURCE` like every other row this layer writes.
FLOOR_INERT_EVENT = "social.floor_inert"

#: Every key the inert row carries, for the same reason `DECISION_ROW_KEYS`
#: exists: the writer is `decision.inert.FloorWatch.row` plus the two the
#: writer adds, and a reader that greps a literal is the fault this file is
#: for.
FLOOR_INERT_ROW_KEYS: frozenset[str] = frozenset({
    DECISION_EVENT_KEY, "ts", "kind", "floor", "max_top_p", "asked",
    "since_cleared", "inert_after",
})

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
#: raising line moves with every edit; the handler is the thing that decided
#: to swallow, and it is what a reader groups by.
SWALLOWED_SITE = "site"

#: The four handlers instrumented today. A fifth of the same shape is a fifth
#: constant here and a fifth call, never a literal at the call site.
#:
#: `context.prefix_warm` and `context.warm_outer` ARE TWO SITES AND NOT ONE,
#: and the distinction is the whole reason the slug exists. Both sit on the
#: prefix warm and **both fired on the same exception on 2026-09-25**: the
#: pre-seal caught it inside `_seal_before_warm`, and then the warm's own
#: build path raised the same `TypeError` again into `warm_prefix`'s outer
#: handler. A census that collapsed them would read one failure where there
#: were two handlers, and would lose the fact that the OUTER one is the one
#: whose `finally` sets `Brain.ready`.
SWALLOWED_SITE_PREFIX_WARM = "context.prefix_warm"

#: `warm_prefix`'s outer `except Exception` ("a tier that is down must not
#: block readiness"). **THIS HANDLER ALSO SET READINESS**: its `finally` sets
#: `self.ready = True` whatever was swallowed here, so a row at this site
#: means the brain reported itself ready and went on serving turns in that
#: state. That is a fact about what the robot DID, not merely about what
#: failed, and it is why this site is worth its own row rather than a log line
#: a reader would have to know the code to interpret.
SWALLOWED_SITE_WARM_OUTER = "context.warm_outer"

SWALLOWED_SITE_HISTORY_RESEAL = "history.reseal"

#: `Brain._record_history_row`'s handler: the `history_reseed` / summary row
#: that could not be written. **LOAD-BEARING BEYOND ITSELF.** The step-line
#: clause landed 2026-09-28 is "a `history_reseed` row present within 5 s of
#: `brain_started`". If the reseal HAPPENS and its row fails to write, that
#: handler hides it at DEBUG -- which the deployed brain does not emit -- and
#: the clause reads ABSENT, indistinguishable from a reseal that never ran.
#: The two want opposite repairs. This row is what separates them.
#:
#: THIS SITE'S FAILURE IS ITSELF A FAILED LEDGER WRITE, so the row reporting
#: it goes to the store that has just refused one. The depth is bounded at two
#: by construction: `Brain._record_swallow`'s own handler calls `log.error`
#: and nothing else -- never itself, never another row recorder -- so a store
#: that refuses every insert costs two attempts and one ERROR line, not a
#: stack. `tests/rules/test_swallowed_exception.py` drives exactly that store
#: and counts the attempts.
SWALLOWED_SITE_HISTORY_ROW = "history.reseed_row"

#: TASK 123 (2026-09-30): THE BRAIN'S FIRST CENSUS. perception's AST census
#: (`bench/113/gx10-2/swallow_census.py`) run over `brain/`: 336 `except
#: Exception` handlers, 324 swallow, 131 invisible at the deployed INFO level
#: (71 silent, 60 debug). Every one was read (results 123 and
#: `bench/123/cloud/`), and these seven were instrumented by perception's
#: criterion: each swallows, protects a turn or a loop, is invisible, and
#: DECIDES -- all seven in the direction that keeps work happening, the one
#: nobody notices.
#:
#: `VoiceAdmission.busy`'s two reads. Either raising reads NOT BUSY, so a warm
#: or an ambient call is admitted over a person speaking. Polled every 50 ms,
#: so these two write at most one row per site per minute (the rest counted).
SWALLOWED_SITE_ADMISSION_ONSET = "voice_admission.onset"
SWALLOWED_SITE_ADMISSION_ENGINE = "voice_admission.engine"
#: `ModelGateway._check_ambient_hold`: a valve that raises is NOT HELD, so an
#: ambient call runs while the robot speaks. The one place the yield rule is
#: enforced for every request.
SWALLOWED_SITE_AMBIENT_HOLD = "gateway.ambient_hold"
#: `HistorySource.boundary_seq`: an unreadable `state.day_boundary`. It used to
#: read 0, which `refresh` took for a new day and RESET the history region --
#: the day's conversation left the prompt until a restart. It now keeps the
#: boundary the history already has, and writes this row.
SWALLOWED_SITE_HISTORY_BOUNDARY = "history.boundary"
#: `GateStack`'s three fail-open gates. Each ADMITS the turn and records the
#: ruling `<gate>:fail-open`; the exception itself went to DEBUG, which the
#: deployed brain does not emit. The ruling says a gate failed, the row says
#: which exception.
#: 643: the presence gate is gone; this site is its room reading
#: (`GateStack._room_word`), now the addressing decision's input. The value
#: is kept so the swallow census reads one site across the change.
SWALLOWED_SITE_GATE_PRESENCE = "turn.gate.presence"
SWALLOWED_SITE_GATE_REST = "turn.gate.rest"
SWALLOWED_SITE_GATE_FLOOR = "turn.gate.floor"
#: TASK 228: the addressing gate's own fail-open site. Declared beside its
#: three siblings so a swallowed exception in the one gate that ships in
#: ENFORCE is countable by name -- an admitted turn and an admitted turn
#: that admitted because the state machine RAISED are the same outcome and
#: different facts.
SWALLOWED_SITE_GATE_ADDRESSING = "turn.gate.addressing"

#: TASK 253: the dismissal QUESTION's own site, separate from the gate's.
#: An exception while asking the engine whether a sentence silences the robot
#: is not a failure of the addressing gate -- the gate goes on and admits the
#: turn; what is lost is a withdrawal that may have been owed. Counting them
#: under one slug would make "the state machine raised" and "the decision
#: service raised" the same number, and only the second is a reason to look
#: at the engine.
SWALLOWED_SITE_GATE_DISMISSAL = "turn.gate.dismissal"

#: TASK 255 step 1: the `addressed` SHADOW ASK's own site, separate again from
#: both of the above for the reason 253 gave for separating the second from
#: the first. This ask consumes nothing, so an exception here costs no
#: withdrawal and changes no turn -- what it costs is a SAMPLE, and the floors
#: 255 step 3 sets are read off the samples. A slug shared with the dismissal
#: would hide an ask that raises on every turn behind a count that looks like
#: a phrase-rate trickle, and the two failures have different sizes by
#: construction: this one fires at the turn rate.
SWALLOWED_SITE_GATE_ADDRESSED = "turn.gate.addressed"

#: BRIEF 501: "mute yourself" -- the request's read at the gate and the mute
#: set at the acknowledgement's end. Its own slug: what an exception here
#: costs is a mute he asked for, which is neither a withdrawal nor a sample.
SWALLOWED_SITE_GATE_MUTE = "turn.gate.mute"

#: Every slug declared, so a reader can assert it knows all of them.
#: 211 step 2c: the two attaches in `_lifespan`. A mind or a nightly whose
#: jobs fail to register starts a brain that looks healthy and simply never
#: does that work -- an absence indistinguishable from a quiet night, which
#: is why the row exists and why a log line alone was not enough.
SWALLOWED_SITE_MIND_ATTACH = "mind.attach"
SWALLOWED_SITE_NIGHTLY_ATTACH = "nightly.attach"
#: TASK 218 STEP 1: the scrobbler's now-playing source, wired in
#: `_build_mind` and until now inside a `with contextlib.suppress(Exception)`.
#: `briefing_music.py:129` reads `getattr(mind, "roon_now_playing", None)`, so
#: a failed wiring leaves the attribute ABSENT and the scrobbler falls back to
#: `roon.stub_now_playing`, which returns `None` and whose caller records
#: `skipped, no transport` -- the same record a box with no Roon core at all
#: produces. The fallback is correct and does not change; what was missing is
#: the ability to tell "no core here" from "the wiring raised", which no
#: amount of reading `skipped, no transport` can do.
#:
#: The slug is `mind.<thing>` because the slugs in this file name the OWNER of
#: the handler first (`context.`, `history.`, `turn.gate.`, `voice_admission.`,
#: `gateway.`, `mind.`, `nightly.`) and this handler is the mind's build; the
#: tail is the constant's own tail, which is how `mind.attach` and
#: `SWALLOWED_SITE_MIND_ATTACH` already agree.
SWALLOWED_SITE_SCROBBLER_SOURCE = "mind.scrobbler_source"
#: TASK 218 STEP 1b: `briefing.apply_family` on the brain's lifespan, which is
#: what makes the `briefing` tool survive a restart. Named for the CALL SITE
#: (`_boot`) and not just the family, because `apply_family` has three callers
#: -- `briefing_fetch`'s `finally`, `briefing_summarize`'s `finally`, and this
#: one -- and the two jobs re-evaluate within one `FETCH_CRON` period while a
#: boot failure is silent until the next fetch. `apply_family` guards its own
#: registry mutation; what it does NOT guard is `summary_state`'s
#: `from mind.briefing import FRESH_S`, and an unimportable `mind` on the
#: startup path would be a brain that does not start.
SWALLOWED_SITE_BRIEFING_FAMILY_BOOT = "briefing.family_boot"

SWALLOWED_SITES: frozenset[str] = frozenset({
    SWALLOWED_SITE_MIND_ATTACH, SWALLOWED_SITE_NIGHTLY_ATTACH,
    SWALLOWED_SITE_SCROBBLER_SOURCE, SWALLOWED_SITE_BRIEFING_FAMILY_BOOT,
    SWALLOWED_SITE_PREFIX_WARM, SWALLOWED_SITE_WARM_OUTER,
    SWALLOWED_SITE_HISTORY_RESEAL, SWALLOWED_SITE_HISTORY_ROW,
    SWALLOWED_SITE_ADMISSION_ONSET, SWALLOWED_SITE_ADMISSION_ENGINE,
    SWALLOWED_SITE_AMBIENT_HOLD, SWALLOWED_SITE_HISTORY_BOUNDARY,
    SWALLOWED_SITE_GATE_PRESENCE, SWALLOWED_SITE_GATE_REST, SWALLOWED_SITE_GATE_FLOOR,
    SWALLOWED_SITE_GATE_ADDRESSING, SWALLOWED_SITE_GATE_DISMISSAL,
    SWALLOWED_SITE_GATE_ADDRESSED, SWALLOWED_SITE_GATE_MUTE,
})

#: `json.exc_type`: the exception CLASS NAME, `type(exc).__name__`, and
#: nothing more. `TypeError` is what the 2026-09-25 rows would have said.
SWALLOWED_EXC_TYPE = "exc_type"

#: `json.exc_sha8`: the first 8 hex of sha256 over `repr(exc)`. The point is
#: COLLAPSE -- 48 identical swallows share one recognisable value, and a
#: different failure in the same handler is visibly a different one -- without
#: the row ever carrying the text that distinguishes them. Not reversible.
SWALLOWED_EXC_SHA8 = "exc_sha8"

#: `json.since_start_s`: seconds between this process's `brain_started` row
#: and the swallow. "The new child's first minute" is then a WHERE clause on
#: one row (`since_start_s < 60`) and not arithmetic joining two tables by
#: timestamp, which is what the 2026-09-25 reconstruction had to do.
SWALLOWED_SINCE_START_S = "since_start_s"

#: `json.session_id`: the session the handler was working on, or null where
#: the site knows none. `reseal_history` always knows one.
SWALLOWED_SESSION_ID = "session_id"

#: `"ts"` is spelled as a literal here for the reason `GENERIC_KEYS` names:
#: it is a column on `entities`, `turns`, `runs` and `ledger` as well, and is
#: declared-but-not-linted by design.
SWALLOWED_WRITES: frozenset[str] = frozenset({
    EVENT, "ts", SWALLOWED_SITE, SWALLOWED_EXC_TYPE, SWALLOWED_EXC_SHA8,
    SWALLOWED_SINCE_START_S, SWALLOWED_SESSION_ID,
})

#: What a reader names. Everything: the row has seven keys and each is one of
#: the questions it was built for.
SWALLOWED_READS: frozenset[str] = SWALLOWED_WRITES


# =====================================================================
# what the lint fires on, and what it does not
# =====================================================================

#: DECLARED FOR THE ROUND-TRIP TEST, NOT LINTED. Mirrored from
#: `perception/row_keys.py`, plus the brain's own generics. Each is a bare
#: common word that means a dozen unrelated things in the same files:
#: `session_id` and `run_id` are columns on `turns`, `runs` and `ledger`;
#: `status` and `version` are on half the dicts in `console/health.py`;
#: `reason`, `speaker`, `chain`, `store`, `mind`, `voice`, `tools` likewise.
#: A lint that banned them would fire on hundreds of sites that have nothing
#: to do with these rows, and a lint that fires on everything is a lint
#: switched off within a week. They stay in `*_WRITES`/`*_READS`, so the
#: round-trip test still catches a writer that drops one.
GENERIC_KEYS: frozenset[str] = frozenset({
    "ts", "at", "key", "event", "identity", "pid", "status", "frame",
    "confidence", "last_seen", "people", "names", "gaze", "objects", "events",
    "lighting", "gist", "writer", "from", "to", "camera", "label",
    "run_id", "session_id", "socket_id", "client_msg_id", "reason", "drive",
    "driven", "speaker", "chain", "version", "store", "mind", "voice",
    "decode_pacing",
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
    # TASK 48 PART B. `via`, `speaker_epoch`, `turn_id`, `turn_seq`, `audible`,
    # `capped` and `notified` are bare common words or columns elsewhere in the
    # tree: `turn_id` and `turn_seq` are columns on `turns` and are read by
    # name in four views, `via` is a column on `runs`, `speaker_epoch` rides
    # every diarization row and every `chat.send` frame, and `reason` is
    # already generic above. Linting them would be the "fires on everything"
    # failure this module's header warns about. They stay in the `*_WRITES`
    # sets, so the round trip still catches a writer that drops one.
    "via", "speaker_epoch", "turn_id", "turn_seq",
    # `schema_version` is on `/health` AND on `console/health.py`'s own
    # store-health dict, three lines apart in the same function
    # (`_versions` reads it off `store`, not off `brain_health`). One
    # spelling, two rows: the lint would name the wrong one.
    "schema_version",
})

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


# ---- the stage's counters -- `perception/sev.py:SevStage.describe()` ----
#
# TASK 47, MIRRORED HERE BECAUSE `test_the_two_keys_modules_agree` HOLDS THE
# TWO MODULES EQUAL and because the reader of these two is on this side: the
# saving the SEV presence gate buys is `skipped_lowmotion_absent` x one VLM
# call, read off `tick_summary.stage_counters.sev` and off the stage's own
# `health` block. `perception/row_keys.py` carries the argument in full.
SEV_SKIPPED_LOWMOTION_ABSENT = "skipped_lowmotion_absent"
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

#: EXERCISED SINCE BRIEF 380 (decision 148). Until then this was DECLARED AND
#: UNEXERCISED -- task 42 Part C's reader never landed and nothing outside
#: `perception/sev.py` named these. The readers now: `brain/context/blocks.py`
#: `happening` (the room block's HAPPENING lines, every turn and every pass)
#: and, through it, `brain/mind_loop/inner_life.py` `newest_scene_event` (the
#: scene_change trigger and the bind), both off `assembly.scan_scene_events`.
#: `ROOM_DOING` is read by `blocks._doing_line`. CLAUDE.md's rule is that a
#: reader and a writer share the key as one constant.
SEV_EVENT_READS: frozenset[str] = frozenset({
    EVENT, SEV_ID, SEV_TS, SEV_TEXT, SEV_DOING, SEV_ACTOR, SEV_INTERVAL,
    SEV_SALIENCE, SEV_NOVELTY, SEV_EMITTED, SEV_CONFIRMED, SEV_KEYFRAME,
    SEV_TRIGGER,
})


# =====================================================================
# TASK 48 PART B -- the four instruments results 48 Part A worked around
# =====================================================================
#
# `brain/turn/rows.py` is the writer of all five rows below. They are `ledger`
# rows, `source='gateway'`, and they are declared here for the same reason
# every other surface is: **a reader whose key has no writer is a test
# failure, not a null.** Five keys were declared and unwritten earlier tonight
# and the round trip in `tests/rules/test_row_keys.py` is what catches that --
# `set(row) == WRITES`, equality and not containment, in both directions.

#: `audio.cancelled`, which was a WIRE FRAME ONLY (`gateway_voice/session.py`,
#: `_cancel_tts`) and sent only when audio had already started. Part A's barge
#: census had to be built from `run_aborted` (n=12) plus `speech_dropped`
#: (n=25) because of it.
SPEECH_CANCELLED_EVENT = "speech_cancelled"
#: The field that is the whole point: did the FRAME go out, on a row that is
#: written whether it did or not.
CANCEL_NOTIFIED = "notified"
CANCEL_WAS_SPEAKING = "was_speaking"
CANCEL_QUEUE_DEPTH = "queue_depth"
CANCEL_UNSPOKEN_CHARS = "unspoken_chars"

SPEECH_CANCELLED_WRITES: frozenset[str] = frozenset({
    EVENT, "session_id", "run_id", "socket_id", "reason", "driven",
    CANCEL_WAS_SPEAKING, CANCEL_NOTIFIED, CANCEL_QUEUE_DEPTH,
    CANCEL_UNSPOKEN_CHARS,
})
SPEECH_CANCELLED_READS: frozenset[str] = frozenset({
    EVENT, "run_id", "reason", CANCEL_WAS_SPEAKING, CANCEL_NOTIFIED,
})

#: A continuation folded into the turn already in flight. Before this task a
#: merge had no row because there were no merges, and its nearest ancestor --
#: a coalesce -- left `" / "` in the turn text as its only trace.
TURN_MERGED_EVENT = "turn_merged"
MERGE_SUPERSEDES_RUN_ID = "supersedes_run_id"
MERGE_FRAGMENT_SEQ = "fragment_seq"
MERGE_INFLIGHT_AGE_S = "inflight_age_s"
MERGE_WINDOW_S_KEY = "window_s"
MERGE_MAX_CHARS_KEY = "max_chars"
MERGE_JOINED_CHARS = "joined_chars"
MERGE_JOINED_WORDS = "joined_words"
MERGE_FRAGMENT_CHARS = "fragment_chars"
MERGE_AUDIBLE = "audible"
MERGE_BOUND_NAME = "bound_name"
MERGE_VETO = "veto"
#: THE VETO'S SECOND WITNESS, and it is on three of these rows because Part
#: A.2 found it recorded nowhere after 01:57Z -- 16 rows in the whole store --
#: which made the veto unauditable.
N_PRESENT = "n_present"

TURN_MERGED_WRITES: frozenset[str] = frozenset({
    EVENT, "session_id", "run_id", "speaker", MERGE_SUPERSEDES_RUN_ID,
    MERGE_FRAGMENT_SEQ, MERGE_INFLIGHT_AGE_S, MERGE_WINDOW_S_KEY,
    MERGE_MAX_CHARS_KEY, MERGE_JOINED_CHARS, MERGE_JOINED_WORDS,
    MERGE_FRAGMENT_CHARS, MERGE_AUDIBLE, "speaker_epoch", MERGE_BOUND_NAME,
    N_PRESENT, MERGE_VETO,
})
TURN_MERGED_READS: frozenset[str] = frozenset({
    EVENT, MERGE_SUPERSEDES_RUN_ID, MERGE_FRAGMENT_SEQ, MERGE_JOINED_CHARS,
    MERGE_AUDIBLE, N_PRESENT, MERGE_VETO,
})

#: The coalesce, which still exists and which still absorbed only 3.4 % of
#: finals (5 of 145, sixteen hours) because by construction it never sees the
#: first-to-second boundary at all.
TURN_COALESCED_EVENT = "turn_coalesced"
COALESCE_QUEUED_RUN_ID = "queued_run_id"
COALESCE_ACTIVE_RUN_ID = "active_run_id"
COALESCE_QUEUED_AGE_S = "queued_age_s"
COALESCE_INCOMING_CHARS = "incoming_chars"
#: The one thing the `" / "` could never say: the cap dropped the HEAD of the
#: join, and what it dropped is not in the text it left behind.
COALESCE_CAPPED = "capped"

TURN_COALESCED_WRITES: frozenset[str] = frozenset({
    EVENT, "session_id", COALESCE_QUEUED_RUN_ID, COALESCE_ACTIVE_RUN_ID,
    COALESCE_QUEUED_AGE_S, MERGE_JOINED_CHARS, MERGE_JOINED_WORDS,
    COALESCE_INCOMING_CHARS, COALESCE_CAPPED, "speaker", "speaker_epoch",
})
TURN_COALESCED_READS: frozenset[str] = frozenset({
    EVENT, COALESCE_QUEUED_RUN_ID, MERGE_JOINED_CHARS, COALESCE_CAPPED,
})

#: A queued reply to an EARLIER turn, killed by the newest utterance. Part A
#: section 4: 6 of 12 barge aborts PROMOTED the queued turn instead.
QUEUED_DROPPED_EVENT = "queued_run_dropped"
DROPPED_RUN_ID = "dropped_run_id"
#: The run the person interrupted, which the dropped run's own `run_aborted`
#: row cannot carry.
BARGE_RUN_ID = "barge_run_id"
DROPPED_TEXT_CHARS = "text_chars"
DROPPED_TEXT_WORDS = "text_words"

QUEUED_DROPPED_WRITES: frozenset[str] = frozenset({
    EVENT, "session_id", DROPPED_RUN_ID, BARGE_RUN_ID, "reason",
    COALESCE_QUEUED_AGE_S, DROPPED_TEXT_CHARS, DROPPED_TEXT_WORDS,
    "trigger", "via", "client_msg_id",
})
QUEUED_DROPPED_READS: frozenset[str] = frozenset({
    EVENT, DROPPED_RUN_ID, BARGE_RUN_ID, "reason",
})

#: RESULTS 111 NEXT-SLICE 26. A turn refused admission, and why. A DROP THAT
#: LEAVES NO ROW CANNOT BE COUNTED: both drop paths emitted only the null-run
#: ack, which goes to the one client and is written nowhere, so "how often is a
#: turn dropped, and why" had no query. The gate drops were silent since they
#: were written; the empty-final drop was silent from the moment it existed.
TURN_DROPPED_EVENT = "turn_dropped"
#: `empty` -- the one reason that is not a gate's own name.
DROPPED_EMPTY_REASON = "empty"
#: Which of the two empty-final paths this was. The distinction that made
#: next-slice 26 invisible: the in-flight path refused an empty final from the
#: start and the idle path started a run for one.
DROPPED_PHASE_IDLE = "phase_idle"

#: **336: THE KEY A ROW A TURN CAUSED CARRIES, NAMED ONCE.**
#:
#: Results 334 finding 3: every row the gate chain writes BECAUSE of a voice
#: turn -- the `social.addressing` transition, the shadow `social.decision`
#: row and `turn_dropped` -- carried no key at all (`turn_id`/`run_id`
#: json-null on 1,276 of 1,276 decision rows), so "what became of his turn"
#: was answered by a two-second time window, and 333 measured a time join
#: picking a different population than a key join (21 outside against 6).
#: Only 91 of 1,276 asks even had a transition row inside that window.
#:
#: **IT IS THE SPELLING THE BODY'S ROWS ALREADY USE** (`BODY_SPEAKER_EVENT`,
#: `TOOL_LOOP_RUN_ID`, `CUT_RUN_ID`), so the console's existing join --
#: "the body's rows to a turn by `run_id`" -- reaches these rows with no
#: second vocabulary. `brain/social/rows.py` ALIASES this name rather than
#: spelling it again, the arrangement `ADDRESSING_BASE_KEY` already uses
#: across the same boundary.
#:
#: **THE VALUE IS THE TURN'S, NOT WHATEVER RUN IS IN SCOPE AT THE WRITER.**
#: `RunEngine.submit` mints the id before the gate chain runs and the turn
#: carries it (`turn/turns.py:Turn.run_id`), so an admitted turn's rows join
#: to `runs` and `turns` on it and a DROPPED turn's rows join to each other.
#: NULL means "no turn caused this row" -- a departure, a tick, the robot
#: opening its own conversation -- and never "the key was not passed".
TURN_KEY_RUN_ID = "run_id"

TURN_DROPPED_WRITES: frozenset[str] = frozenset({
    EVENT, "session_id", "reason", DROPPED_PHASE_IDLE,
    DROPPED_TEXT_CHARS, DROPPED_TEXT_WORDS, "trigger", "via", "client_msg_id",
    #: 336. A dropped turn never becomes a run, so this id is in no `runs`
    #: row -- it is the key its sibling rows (the shadow decision row, the
    #: addressing transition) carry for the same turn, which is the join
    #: results 334 had to make by timestamp.
    TURN_KEY_RUN_ID,
})
TURN_DROPPED_READS: frozenset[str] = frozenset({
    EVENT, "reason", DROPPED_PHASE_IDLE,
})

#: The user turn row's missing two halves. A turn row's `ts` is its ADMISSION
#: time -- 31 of 147 user rows sit >150 ms from any final -- and it carries no
#: presence count at all.
TURN_ADMITTED_EVENT = "turn_admitted"
TURN_ID = "turn_id"
TURN_SEQ = "turn_seq"
ADMITTED_TS = "admitted_ts"
COMMIT_TS = "commit_ts"
#: `gateway`, `body` or `none`. `none` is the deployed path today: the Pi's
#: `chat.send` carries no commit time. A null that says why it is null.
COMMIT_SOURCE = "commit_source"
COMMIT_TO_ADMIT_MS = "commit_to_admit_ms"
N_PRESENT_FRESH = "n_present_fresh"
ROOM_AGE_S = "room_age_s"
MERGED_FRAGMENTS = "merged_fragments"

TURN_ADMITTED_WRITES: frozenset[str] = frozenset({
    EVENT, "session_id", "run_id", TURN_ID, TURN_SEQ, ADMITTED_TS, COMMIT_TS,
    COMMIT_SOURCE, COMMIT_TO_ADMIT_MS, N_PRESENT, N_PRESENT_FRESH,
    ROOM_AGE_S, "trigger", "via", "speaker", "speaker_epoch",
    MERGED_FRAGMENTS,
})
TURN_ADMITTED_READS: frozenset[str] = frozenset({
    EVENT, TURN_ID, COMMIT_TS, COMMIT_SOURCE, COMMIT_TO_ADMIT_MS, N_PRESENT,
    N_PRESENT_FRESH, MERGED_FRAGMENTS,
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

#: The two conditions behind `FILTER_NON_EVENT`, named once so a reader and a
#: writer spell them alike -- `pcm_sec` against `pcm_seconds` (task 34) is
#: what the rule is made of.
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
    "health": Surface("/health", "brain/app.py:Brain.health",
                      HEALTH_WRITES, HEALTH_READS),
    "turn_marks": Surface("turn_marks",
                          "brain/gateway_voice/marks.py:build_turn_marks_row",
                          TURN_MARKS_WRITES, TURN_MARKS_READS),
    "turn_cut": Surface("turn_cut",
                        "brain/gateway_voice/cut.py:build_turn_cut_row",
                        TURN_CUT_WRITES, TURN_CUT_READS),
    "speech_outcome": Surface("turns.speech_outcome",
                              "brain/store/store.py:set_speech_outcome",
                              SPEECH_OUTCOME_WRITES, SPEECH_OUTCOME_READS),
    "body_pose": Surface("state.body_pose",
                         "brain/body/telemetry.py:body_pose_row",
                         BODY_POSE_WRITES, BODY_POSE_READS),
    "sev_event": Surface("sev_event",
                         "perception/sev.py:SevStage._event_row",
                         SEV_EVENT_WRITES, SEV_EVENT_READS),
    "sev_call": Surface("sev_call",
                        "perception/sev.py:SevStage._call_row",
                        SEV_CALL_WRITES, SEV_CALL_READS),
    "speech_cancelled": Surface("speech_cancelled",
                                "brain/turn/rows.py:build_speech_cancelled_row",
                                SPEECH_CANCELLED_WRITES, SPEECH_CANCELLED_READS),
    "turn_merged": Surface("turn_merged",
                           "brain/turn/rows.py:build_turn_merged_row",
                           TURN_MERGED_WRITES, TURN_MERGED_READS),
    "turn_coalesced": Surface("turn_coalesced",
                              "brain/turn/rows.py:build_turn_coalesced_row",
                              TURN_COALESCED_WRITES, TURN_COALESCED_READS),
    "queued_run_dropped": Surface("queued_run_dropped",
                                  "brain/turn/rows.py:build_queued_dropped_row",
                                  QUEUED_DROPPED_WRITES, QUEUED_DROPPED_READS),
    "turn_admitted": Surface("turn_admitted",
                             "brain/turn/rows.py:build_turn_admitted_row",
                             TURN_ADMITTED_WRITES, TURN_ADMITTED_READS),
    "turn_dropped": Surface("turn_dropped",
                            "brain/turn/rows.py:build_turn_dropped_row",
                            TURN_DROPPED_WRITES, TURN_DROPPED_READS),
    "swallowed_exception": Surface(
        "swallowed_exception", "brain/app.py:build_swallowed_exception_row",
        SWALLOWED_WRITES, SWALLOWED_READS),
}

#: WHICH EVENT NAMES THE LINT FIRES ON, AND THE ONE IT MUST NOT. Every event
#: name above except `wake`: `wake` is an ordinary English word and
#: `brain/turn/gates.py` uses it three times for the rest gate's own action
#: (`("wake", reason)`, `return "wake", "name-heard"`, `action == "wake"`),
#: none of which is a ledger row. Flagging those would be the "fires on
#: everything" failure in miniature, on the very first run. It stays declared
#: and stays out of the lint.
LINTED_EVENTS: frozenset[str] = (PERCEPTION_EVENTS - {WAKE}) | {
    TURN_MARKS_EVENT, DIARIZATION_EVENT, MIC_INGEST_EVENT, TURN_CUT_EVENT,
    # TASK 48 PART B's five. Each is unique in the tree and each is the key a
    # reader selects on.
    SPEECH_CANCELLED_EVENT, TURN_MERGED_EVENT, TURN_COALESCED_EVENT,
    QUEUED_DROPPED_EVENT, TURN_ADMITTED_EVENT,
    # RESULTS 111 NEXT-SLICE 26's sixth.
    TURN_DROPPED_EVENT,
    # The swallowed-exception row. Unique in the tree and the key a reader
    # selects on.
    SWALLOWED_EXCEPTION_EVENT,
} | BODY_EVENTS

#: What the lint actually fires on: every declared key of every surface above,
#: minus `GENERIC_KEYS`, plus the event names. Held to exactly this by
#: `tests/rules/test_row_keys.py`.
LINTED: frozenset[str] = frozenset(
    {k for s in SURFACES.values() for k in (s.writes | s.reads)} - GENERIC_KEYS
) | LINTED_EVENTS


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
BRIEFING_PER_SOURCE = "per_source"
BRIEFING_SOURCE_HOST = "host"
BRIEFING_SOURCE_KIND = "kind"
BRIEFING_SOURCE_OK = "ok"
BRIEFING_SOURCE_STATUS = "status"
BRIEFING_SOURCE_ITEMS = "items"
BRIEFING_SOURCE_WAITED_S = "waited_s"
BRIEFING_SOURCE_RETRIED = "retried"
BRIEFING_SOURCE_ELAPSED_S = "elapsed_s"

#: THE TWO VALUES OF `kind`, closed. `rss` covers Atom as well: the parser
#: reads `<item>` and `<entry>` with one regex pair and the briefing has no
#: third shape (`integrations/briefing.py`, `_ENTRY_RE`).
BRIEFING_KIND_RSS = "rss"
BRIEFING_KIND_WEATHER = "weather"
#: BRIEF 514: an iCal calendar; its `host` is its label `ical:<name>`, never
#: a hostname (the URL is a secret).
BRIEFING_KIND_ICAL = "ical"

#: THE CLOSED SET, in the order the reader prints it. The writer builds an
#: entry key by key from these and never by copying its internal per-source
#: dict, so a field added to that dict later -- a title, a body, another
#: header -- cannot reach a never-pruned row by accident.
BRIEFING_PER_SOURCE_KEYS: tuple[str, ...] = (
    BRIEFING_SOURCE_HOST, BRIEFING_SOURCE_KIND, BRIEFING_SOURCE_OK,
    BRIEFING_SOURCE_STATUS, BRIEFING_SOURCE_ITEMS, BRIEFING_SOURCE_WAITED_S,
    BRIEFING_SOURCE_RETRIED, BRIEFING_SOURCE_ELAPSED_S,
)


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

# ------------------------------------------- brief 745 (planning's addition 2)
#: Soma's one row per tick (`mind/src/mind/soma.py:TICK_EVENT`, source `soma`;
#: `mind` imports no `brain`, so the names are held equal by test): every
#: vital's reading, status, bad and good counts and parked beat, so a beat that
#: should have been felt and was not can be read back from the rows.
SOMA_TICK_EVENT = "soma.tick"
SOMA_TICK_VITALS = "vitals"
SOMA_TICK_READING = "reading"
SOMA_TICK_BAD = "bad"
SOMA_TICK_GOOD = "good"
