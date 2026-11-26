"""What the brain does with `pose`, `touch` and `imu_event` (contract 3.5-3.7).

Task 38 Part B.2. `status` was already accepted before this part -- an unknown
`type` falls through with no effect and no reply (contract 2.2), which is what
"the brain accepts it" meant in results 37 C.3 -- and it stays exactly as it
was. These three do something.

TASK 145 adds a FOURTH, and it writes no row: `status` is now also held here
for `/health`. See `note_status` and `motion_detail` at the bottom of the
class, and the `status` entry in the map below.

WHERE EACH FRAME GOES, AND WHO READS IT

  `pose`        -> `state.body_pose`, replaced on every frame, AND one
                   `ledger` row per **change of `moving`**.

                   The state row is how perception gets it. The store socket
                   is a request/reply store API with perception as the only
                   client (`docs/contracts/store.md`, Scope;
                   `brain/store/server.py`), so the brain cannot push down it
                   -- the only direction that exists is perception asking.
                   The brain therefore writes the pose where perception can
                   `get` it, under the key both sides spell from one constant
                   (`brain/row_keys.py:BODY_POSE_STATE_KEY`, mirrored in
                   `perception/row_keys.py`).

                   ITS READER DOES NOT EXIST YET, AND THAT IS RECORDED HERE
                   RATHER THAN ONLY IN A REPORT (CLAUDE.md: "A rule that
                   cannot be exercised yet is recorded as untested, not as
                   implemented"). The reader is task 38 Part E.2, perception's
                   camera-motion compensation. Until it lands, `state.body_pose`
                   is written, is proved readable over a real store socket by
                   `tests/rules/test_body_telemetry.py`, and is read by
                   nothing in the running system.

  the `moving`  -> ONE ROW PER TRANSITION, never one per frame. At 10 Hz a
  ledger row       row per frame is 36,000 ledger rows an hour for a head
                   that did not move, which would bury every other row in the
                   table and make `ledger_fts` useless. What is worth keeping
                   is the edge: when a commanded move started, when it ended,
                   and how long the previous state lasted (`held_s`). Contract
                   3.5 says the completion "matters more than the rate", and
                   the completion is exactly a `moving` false edge.

  `touch`       -> one `ledger` row per frame, because the frame IS an edge
                   (contract 3.6: "Edge-triggered: one frame per transition,
                   not a poll").

  `imu_event`   -> one `ledger` row per frame, same reason (3.7).

  `status`      -> NO ROW AT ALL, and that is deliberate. It is held in
                   memory and rendered on `/health.body.motion_detail`
                   (`brain/app.py`'s body block), because the one thing on it
                   that had no reader is the head-speed budget's counters --
                   `motion_detail.head_speed`, contract 3.10 CHANGE-LOG
                   2026-10-06. The body sends `status` every 5 s
                   (`body/frames.py:STATUS_PERIOD_S`); a ledger row per frame
                   would be 720 rows an hour saying nothing changed, which is
                   the same argument the `moving` edge rule below makes.

                   THIS ONE HAS A READER, which is why it exists: the body's
                   head-speed cap (`body/motion/integrator.py:200`) lets two
                   one-shot gestures through uncapped under a counted
                   `speed_cap_lease`, and the whole justification for that
                   hole is that `leased_ticks` is counted. Before this the
                   count reached `v2.parse` and stopped -- the shape of
                   `request_success_total{finished_reason="abort"}`,
                   registered and exported and never incremented.

                   BRIEF 655 (body 0.8.30) ADDS ONE STATE ROW AND THREE
                   EVENTS: `state.body_status`, replaced by every frame that
                   carries any of what only the Pi's `/status` showed (the
                   motors' error flags, the frozen-head watch, the send
                   limiter, body-follow, touch, emotion, eyes, tone), and a
                   ledger row only for an EVENT -- a motor's flags appearing,
                   changing or clearing (`body.motor_fault`), a frozen-head
                   episode starting (`body.head_follow`), a tone played
                   (`body.tone`). Still never a row per frame in the ledger.

  `speaker_report` -> one `ledger` row per REPLY (3.11, added 2026-09-24,
                   body 0.8.3). The body sends exactly one, at the instant the
                   device finished playing that reply, with every count
                   already differenced over it; this writes it down keyed by
                   `run_id` so it joins `runs` and `tts_trace`. Nothing here
                   aggregates or edge-detects -- see the method for the three
                   ledger traps it is written around.

WHO READS THE LEDGER ROWS. `GET /api/ledger` (`brain/console/api.py`, which
filters on `source` and serves any row in the table) and the results file for
task 38 Part F, which reads the pose edges out of the rows to show `pose` at
10 Hz and on completion. They are evidence rows, not a feed: nothing in the
brain decides anything on them in this slice, and the touch gate on
`base_state.moving` that contract 3.6 hands the brain is slice 3's.

WHY `source: gateway` AND NOT A NEW `body` SOURCE. `ledger.source` is
CHECK-constrained (`brain/store/schema.sql`) and adding a value is a rebuild
of the table and its FTS index (migration 0005's header says what that costs).
`gateway` is already the source that means "this process talking about
itself" -- `brain_started`, `stripped_cues`, `decode_pacing`, `recall` -- and
`brain/context/recall.py:LEDGER_SOURCES` deliberately excludes it, so none of
this is ever put in front of the model as a memory. Body telemetry is that
kind of row. The `body.` event prefix is what a later migration would relabel
on. The deferral is a decision; it is written down here so the next reader
does not have to infer it.

ONE SPELLING THAT DIFFERS BETWEEN THE WIRE AND THE ROW, SAID OUT LOUD.
`imu_event`'s wire field for which event it was is called `event`
(contract 3.7), and `event` is already the ledger row's own discriminator
(`brain/row_keys.py:EVENT`). One name cannot be both, so the row calls it
`kind` (`IMU_KIND`). This is exactly the shape of the fault CLAUDE.md names
twice (`pcm_sec` against `pcm_seconds`), which is why it is a constant with a
comment and not a string typed twice.
"""

from __future__ import annotations

import itertools
import logging
import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from typing import Any

from ..gateway_voice.floor import SPEECH_COUNTS
from ..gateway_voice.playback import device_ms
from ..row_keys import (
    BODY_DOA_EVENT,
    BODY_HEAD_FOLLOW_EVENT,
    BODY_IMU_EVENT,
    BODY_MOTOR_FAULT_EVENT,
    BODY_POSE_EVENT,
    BODY_POSE_STATE_KEY,
    BODY_SPEAKER_EVENT,
    BODY_SPEAKER_PLAYED_S,
    BODY_SPEAKER_SAMPLES_OUT,
    BODY_SPEAKER_WINDOW_BASE,
    BODY_STATUS_STATE_KEY,
    BODY_TONE_EVENT,
    BODY_TOUCH_EVENT,
    EVENT,
    POSE_MEASURED_AGE_MS,
    POSE_MEASURED_PITCH_DEG,
    POSE_MEASURED_TS,
    POSE_MEASURED_YAW_DEG,
    POSE_MOVING,
    POSE_PITCH_DEG,
    POSE_POLICY,
    POSE_RECEIVED_AT,
    POSE_SEQ,
    POSE_TS,
    POSE_WHO,
    POSE_WHO_AT,
    POSE_YAW_DEG,
)
from ..store.read_ahead import off_the_loop, on_the_loop, submit_off_the_loop
from ..turn.played import PLAYED
from .v2 import _count_or_none

log = logging.getLogger(__name__)

#: BRIEF 573: the name of the telemetry's own worker thread
#: (`read_ahead.own_thread`), on which every store write made from the loop
#: is made, in order.
WRITER_THREAD = "body-telemetry"

#: BRIEF 331: `device_ms` above is IMPORTED, never re-implemented. It is the
#: gateway's one definition of "samples on the device's axis, in
#: milliseconds" (`gateway_voice/playback.py`), called by
#: `FirstSound._device_ms` for the reply's `eos_to_first_heard_ms` marks and
#: by `playback_detail` below for `/health.body.playback`. The import makes
#: it `brain.body.telemetry.device_ms`, and
#: `tests/rules/test_body_keys_reach_health.py` asserts the two names are the
#: SAME function object rather than two copies of one division -- which is
#: the defect clause 1 of the brief exists to prevent and the shape of this
#: repo's label-is-not-the-arithmetic fault family.
#:
#: The import direction is body -> gateway_voice and not back:
#: `gateway_voice/playback.py` imports nothing from `brain.body`, so there is
#: no cycle, and `app.py` already imports both.

#: `ledger.source` these rows wear. See the module docstring for why it is not
#: a new value.
LEDGER_SOURCE = "gateway"

#: `ledger.writer`, so `select writer from ledger` separates these rows from
#: the rest of `gateway` without parsing the json.
WRITER = "brain.body"

#: The `imu_event` frame's `event` field, under the one name it can have on a
#: ledger row whose own discriminator is already `event`.
IMU_KIND = "kind"


#: TASK 145'S READER. The body version in which `status.motion_detail.head_speed`
#: began to exist (`body/pyproject.toml`, `body/src/body/__init__.py:51`,
#: `tests/test_import_smoke.py:40`). It is the DISCRIMINATOR between the two
#: meanings of an absent budget, and the only reason the absent case can be
#: judged at all: below this version the key is honestly absent (the Pi is
#: running an older body and has no budget to report), at or above it an
#: absent key is a FAULT -- the body shipped the budget and stopped reporting
#: it, which is exactly the state `budget.py:305` dropping `leased_ticks`
#: would leave behind.
HEAD_SPEED_SINCE = "0.8.8"

#: Brief 536: the first body that takes contract 4.16's `sfx_levels` frame and
#: reports `status.sfx_levels`. Used only to WORD the console's "not applied":
#: an older body predates the frame; a newer one without the field has no
#: audio service. Pinned against `body.__version__` by the brief 536 test.
SFX_LEVELS_SINCE = "0.8.20"
#: BRIEF 656: the `status.motion_detail` keys whose words a `motion` beat's
#: reason is made of (`mind.vitals.motion_reason`). Never health: the flag is.
MOTION_WORDS: tuple[str, ...] = ("dead", "stalled", "last_fault")
#: BRIEF 655: the `state.body_status` row's readings and where each is on
#: the parsed frame: `(row key, top-level field, inside motion_detail)`.
BODY_STATUS_READINGS: tuple[tuple[str, str | None, str | None], ...] = (
    ("motors", "motor_detail", None),
    ("head_follow", None, "head_follow"),
    ("send_limiter", None, "send_limiter"),
    ("body_follow", None, "body_follow"),
    ("touch", "touch_detail", None),
    ("emotion", "emotion_detail", None),
    ("eyes", "eyes_detail", None),
    ("tone", "tone_detail", None),
)

#: The budget's counters, SELECTED BY NAME off the wire and in the body's own
#: spelling (`body/src/body/motion/budget.py:detail`). Selected and not copied
#: wholesale for the privacy rule the budget's own docstring states -- a
#: person's bearing is their position, so a future producer key that is a
#: place cannot reach this surface by arriving on it. Magnitudes and reasons
#: only. `tests/contract/test_body_protocol_v2.py` asserts the schema's own
#: property list carries no bearing; this tuple is the second gate.
HEAD_SPEED_KEYS = (
    "cap_deg_per_s",
    "headroom",
    "moving_ticks",
    "clamped_ticks",
    "clamped_moves",
    "leased_ticks",
    "peak_refused_deg_per_s",
    "last_reason",
    #: BRIEF 321, and the fact it is the fix for: task 319 added this to the
    #: body's writer (`body/motion/budget.py:detail`), the v2 schema's
    #: `head_speed` is `additionalProperties: true` so the frame VALIDATED,
    #: `v2._motion_detail` passed it through whole -- and this tuple did not
    #: name it, so `/health` never showed it and NOTHING SAID NO. The ruling
    #: (planning session, 2026-10-30): `/health` carries it.
    #:
    #: A single `clamped_ticks` over three capped channels cannot answer the
    #: question Ryan's 2026-10-30 report asks ("its antennas move very fast
    #: and don't seem to adhere to the speed limit we put in", decision 126),
    #: and an aggregate that cannot be split reads as an answer about
    #: whichever channel the reader had in mind. The flat counters above stay
    #: and are the SUM, so no existing reader changes meaning.
    "per_channel",
)

#: ONE CAPPED CHANNEL'S ROW, selected by name for the same reason the tuple
#: above is: `per_channel` is an object and copying it wholesale would move
#: the privacy gate up one level and leave this one open, which is "moving
#: the single point of failure rather than removing it". A future producer
#: key that is a PLACE cannot reach `/health` by arriving inside a row.
#:
#: The body's own spelling (`body/motion/budget.py:detail`'s comprehension).
#: `headroom` and `last_reason` are deliberately NOT here: the headroom is
#: one number for all three channels by construction and is already on the
#: flat object, and the reason's words name their own channel.
#:
#: Selecting by name means a key added inside a row is DROPPED, and that drop
#: must never be silent -- which is what
#: `tests/rules/test_body_keys_reach_health.py` is for: it walks the writer's
#: real output against this surface's real output and reds on any key neither
#: shown nor given a written reason.
HEAD_SPEED_CHANNEL_KEYS = (
    "cap_deg_per_s",
    "moving_ticks",
    "clamped_ticks",
    "clamped_moves",
    "leased_ticks",
    "peak_refused_deg_per_s",
)

#: BRIEF 331. THE FIVE KEYS OF `/health.body.playback` THAT ARE THE DEVICE'S
#: OWN FIGURES: the three task 40 put on the wire on 2026-09-18, as the body
#: sent them, and the two milliseconds `device_ms` derives from them.
#:
#: Ordered sent-then-derived on purpose, because that is how they are read: a
#: `filler_ahead_ms` with no `first_speech_sample` beside it is a figure
#: nobody can check, and a `device_rate` is what says which axis the other
#: four are on (16 kHz on this robot; the gateway's `sample_rate` is 24 kHz
#: and reading one against the other is wrong by 1.5x, silently).
#:
#: A tuple and not a hand-written list in the console, for
#: `HEAD_SPEED_CHANNEL_KEYS`' reason: the console is a consumer like any
#: other, and one reading `filler_ms` where the brain publishes
#: `filler_ahead_ms` would render a dash for ever and pass every other test.
#: `tests/rules/test_body_keys_reach_health.py` reads THIS tuple and asserts
#: the bundle names each member.
PLAYBACK_DEVICE_KEYS = (
    "first_speech_sample",
    "buffered_samples_at_start",
    "device_rate",
    "filler_ahead_ms",
    "buffered_at_start_ms",
)

#: `last_reason` is a free string built by the body and this is a surface a
#: human reads. Bounded so a producer fault cannot make `/health` unreadable;
#: the real reason is about 45 characters
#: ("head.yaw 106.7 deg/s over the 61.25 deg/s cap").
REASON_MAX = 200


def _version_tuple(value: Any) -> tuple[int, ...] | None:
    """`"0.8.8"` -> `(0, 8, 8)`. `None` for anything that will not parse.

    `None` is NOT `False`: "this body's version could not be read" and "this
    body is older than the budget" are different statements, and collapsing
    them would let an unparseable `app_version` read as a body that is
    honestly budget-less. Contract 3.10's own rule one field up --
    `unknown` is the default, never `ok`.
    """
    if not isinstance(value, str) or not value:
        return None
    head = value.split("+", 1)[0].split("-", 1)[0]
    parts = head.split(".")
    if not all(part.isdigit() for part in parts):
        return None
    return tuple(int(part) for part in parts)


def _count(value: Any) -> int | None:
    """A non-negative int off the wire, or None."""
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return None
    return value


def _age(at: float, then: float | None) -> float | None:
    """`gaze_relay.snapshot()`'s `last_push_age_s`, same spelling.

    `None` for never. Clamped at zero because `BodyTelemetry.clock` is
    `time.time` and a wall clock can step backwards -- a negative age would
    read as a frame from the future.
    """
    return None if then is None else round(max(0.0, at - then), 3)


def head_speed_counters(value: Any) -> dict[str, Any] | None:
    """The budget object as `/health` will carry it, or `None`.

    `None` -- the key ABSENT from `/health`, never present with zeros -- for
    an object with no `moving_ticks`. **That key is the denominator**: a
    `clamped_ticks` of 311 is a fault with no `moving_ticks` beside it and a
    rounding error with 20,418. `docs/rules/body-motion.md` 19.6 item 2 is
    the same family one field over -- `_sends_in_window` incremented BEFORE
    the send reads healthy while every send fails, because there is no
    second number to check it against -- and a clamp count with no
    denominator is that shape again. So an object that cannot be read as a
    rate is not published as one.

    Every other key is optional and passed through in the body's spelling,
    so `/health.body.motion_detail.head_speed` can be diffed field for field
    against the frame the robot put on the wire.

    `per_channel` (brief 321, from task 319) is the one key whose value is an
    OBJECT, and it is rebuilt row by row rather than passed through: each
    channel's row is selected by `HEAD_SPEED_CHANNEL_KEYS` for the reason the
    key list exists at all, and a row that is not a dict is skipped rather
    than published -- a hostile or half-written frame must not be able to put
    a string where a reader expects counters. A channel whose row survives to
    nothing is still PRESENT with an empty row: the key set IS the population
    of capped channels (the body's own rule), and dropping a channel would
    read as a channel that is not capped.
    """
    if not isinstance(value, dict):
        return None
    ticks = value.get("moving_ticks")
    if not isinstance(ticks, int) or isinstance(ticks, bool) or ticks < 0:
        return None
    out: dict[str, Any] = {}
    for key in HEAD_SPEED_KEYS:
        if key not in value:
            continue
        got = value[key]
        if key == "last_reason":
            out[key] = None if got is None else str(got)[:REASON_MAX]
        elif key == "per_channel":
            rows = _per_channel(got)
            if rows is not None:
                out[key] = rows
        else:
            out[key] = got
    return out


def _per_channel(value: Any) -> dict[str, dict[str, Any]] | None:
    """`head_speed.per_channel` as `/health` will carry it, or `None`.

    `None` -- the key ABSENT -- for anything that is not an object, which is
    `head_speed_counters`' own rule one level down: a body that reported no
    per-channel split and a body that reported an unreadable one must not
    both read as "no split", but neither may be published as counters. The
    FLAT counters are still there in both cases and are still the sum, so the
    surface never loses the reading it had before task 319.

    The channel NAME is the body's (`head.yaw`, `ant_left`, `ant_right`:
    `body/motion/channels.py:CHANNEL_NAMES`, the spelling `last_reason`
    already uses) and is taken as given rather than checked against a list
    here -- a list of channel names in the brain would be the third copy of a
    fact the body owns, which is this brief's own lesson. It is coerced to
    `str` and bounded like `last_reason`, because it reaches a human surface.
    """
    if not isinstance(value, dict):
        return None
    rows: dict[str, dict[str, Any]] = {}
    for name, row in value.items():
        if not isinstance(row, dict):
            continue
        rows[str(name)[:REASON_MAX]] = {
            key: row[key] for key in HEAD_SPEED_CHANNEL_KEYS if key in row
        }
    return rows


#: NOT `None`, WHICH IS A VALUE THIS FIELD TAKES. `_pose_who` starts here so
#: the first pose of a process is an edge whatever the relay says, including
#: the very case a `None` start would hide: no target, then a target.
_NO_WHO = "\x00<unset>"


def body_pose_row(
    *,
    yaw_deg: float,
    pitch_deg: float,
    moving: bool,
    ts: str | None,
    received_at: float,
    seq: int,
    who: str | None = None,
    policy: str | None = None,
    who_at: float | None = None,
    measured_yaw_deg: float | None = None,
    measured_pitch_deg: float | None = None,
    measured_ts: str | None = None,
    measured_age_ms: float | None = None,
) -> dict[str, Any]:
    """The `state.body_pose` payload. THE writer of that surface.

    Named in `brain/row_keys.py:SURFACES["body_pose"]` and built by
    `tests/rules/test_row_keys.py` so `set(row) == BODY_POSE_WRITES` is
    asserted against the real thing on every run, in both directions.

    **TASK 210 RULING 2.** `who`, `policy` and `who_at` are the gaze command in
    force when this pose came back -- see `row_keys.py` for why the stamp is a
    key and not an assumption. All three DEFAULT TO None and the three travel
    together: a caller with no relay to ask writes the keys as None rather
    than omitting them, because an absent key and a null key are different
    answers to a reader and only one of them is "nothing was being commanded".
    """
    return {
        POSE_TS: ts,
        POSE_YAW_DEG: float(yaw_deg),
        POSE_PITCH_DEG: float(pitch_deg),
        POSE_MOVING: bool(moving),
        POSE_RECEIVED_AT: float(received_at),
        POSE_SEQ: int(seq),
        POSE_WHO: who if isinstance(who, str) and who else None,
        POSE_POLICY: policy if isinstance(policy, str) and policy else None,
        POSE_WHO_AT: float(who_at) if who_at is not None else None,
        # BRIEF 639: the measured head, all four or none (`row_keys.py`).
        **_measured_keys(measured_yaw_deg, measured_pitch_deg, measured_ts,
                         measured_age_ms),
    }


def _measured_keys(yaw: float | None, pitch: float | None, ts: str | None,
                   age_ms: float | None) -> dict[str, Any]:
    if yaw is None or pitch is None or age_ms is None:
        return {POSE_MEASURED_YAW_DEG: None, POSE_MEASURED_PITCH_DEG: None,
                POSE_MEASURED_TS: None, POSE_MEASURED_AGE_MS: None}
    return {POSE_MEASURED_YAW_DEG: float(yaw), POSE_MEASURED_PITCH_DEG: float(pitch),
            POSE_MEASURED_TS: ts if isinstance(ts, str) else None,
            POSE_MEASURED_AGE_MS: float(age_ms)}


#: BRIEF 640: the settled looks on a face, read back for the gaze policy's face
#: map (`gaze_policy.FaceMap`). This module writes the rows, so it reads them.
#: The id bound comes off `ledger_source_ts` and the scan is
#: `ledger_source_event_id`'s range (measured on gx10-1 2026-11-26: 45,042 rows
#: over four days in 0.16 s).
SETTLED_FACE_SQL = (
    "SELECT ts, json_extract(json, '$.yaw_deg'), json_extract(json, '$.pitch_deg') "
    "FROM ledger WHERE source = ? AND json_extract(json, '$.event') = ? AND id >= ? "
    "AND json_extract(json, '$.moving') = 0 AND json_extract(json, '$.edge') = 'moving' "
    "AND json_extract(json, '$.policy') = 'follow' "
    "AND json_extract(json, '$.who') IS NOT NULL ORDER BY id DESC")
SETTLED_FACE_FROM_SQL = "SELECT min(id) FROM ledger WHERE source = ? AND ts >= ?"


def settled_face_poses(store: Any, since: float) -> list[tuple[float, float, float]]:
    """BRIEF 640: `(epoch_s, yaw_deg, pitch_deg)` of every `body.pose` edge row
    at or after `since` (epoch seconds) on which the head came to rest
    following a named face. Empty when there are none or the ledger cannot be
    read: an empty map is the upward centre alone, never a fault. Not on the
    loop (`Store.read_sql`)."""
    import datetime as _dt

    cut = _dt.datetime.fromtimestamp(float(since), tz=_dt.UTC).strftime("%Y-%m-%dT%H:%M:%S")
    try:
        first = store.read_sql(SETTLED_FACE_FROM_SQL, (LEDGER_SOURCE, cut))
        lo = first[0][0] if first else None
        if lo is None:
            return []
        rows = store.read_sql(SETTLED_FACE_SQL, (LEDGER_SOURCE, BODY_POSE_EVENT, lo))
    except Exception:  # noqa: BLE001 - the map is a weighting, a failed read is none
        log.warning("body telemetry: the settled face poses could not be read",
                    exc_info=True)
        return []
    out: list[tuple[float, float, float]] = []
    for ts, yaw, pitch in rows:
        try:
            when = _dt.datetime.fromisoformat(str(ts).replace("Z", "+00:00")).timestamp()
            out.append((when, float(yaw), float(pitch)))
        except (TypeError, ValueError):
            continue
    return out


class BodyTelemetry:
    """One per brain process, shared by every connection of every session.

    Shared on purpose: `_moving` is the edge detector for the `moving` ledger
    row, and a per-connection detector would emit a spurious edge on every
    reconnect -- the body reconnects with a 250 ms to 5 s backoff (contract
    2.4), so a flapping link would write edges nothing moved for.

    Every store call is wrapped: **the instrument never takes the robot
    down**, the same rule `brain/app.py:_record_start` states ("a store that
    refuses the insert is logged and stepped over"). A failed write is counted
    on `self.errors` so a run that wrote nothing cannot be read as a run in
    which nothing happened.
    """

    def __init__(
        self,
        store: Any,
        *,
        writer: str = WRITER,
        source: str = LEDGER_SOURCE,
        clock: Callable[[], float] = time.time,
        on_doa: Callable[..., Any] | None = None,
        gaze_target: Callable[[], tuple[str | None, str | None, float | None]] | None = None,
    ) -> None:
        self.store = store
        self.writer = writer
        #: SOCIAL AUTONOMY A2: called with `(doa_deg, confidence, head_yaw_deg,
        #: at)` for every DoA reading, after its row is written. The orient
        #: reflex (`brain/body/orient.py`). A consumer that raises is counted
        #: and stepped over; the instrument never stops the robot.
        self.on_doa = on_doa
        #: BRIEF 469: called with `(yaw_deg, pitch_deg, moving, at)` for every
        #: pose, after its row is written: the gaze relay's settle edge (MOVE,
        #: THEN LOOK). None -- every caller but `app.py` -- calls nothing. A
        #: consumer that raises is counted and stepped over, as `on_doa`.
        self.on_pose: Callable[..., Any] | None = None
        #: TASK 210 RULING 2. Called with no arguments for `(who, policy,
        #: who_at)` -- the gaze command in force -- and supplied by `app.py`
        #: from the relay, which is the one place that knows it.
        #:
        #: **CHECKED AT CONSTRUCTION AND REFUSED WITH ONE LINE**, never read
        #: through a `getattr` with a safe default: `app.py:2575` handed
        #: `Moment` an object with no `depth` and `getattr(self._rest,
        #: "depth", 0.0)` read 0 at every depth for weeks, because the reading
        #: that means BROKEN was identical to the reading that means AWAKE
        #: (decision 67). A wrong object here would mean every pose row says
        #: "nothing was being commanded", which is a sentence this row is
        #: being added to make trustworthy. `None` -- no relay on this process
        #: -- is the explicit case and is allowed.
        self.gaze_target: Callable[..., Any] | None = None
        self.set_gaze_target(gaze_target)
        #: A relay that RAISED, counted. Zero with a live relay means the
        #: stamps are readings; a climbing number means the pose rows' `who`
        #: is blank for a reason that is not "nothing was commanded".
        self.gaze_target_errors = 0
        #: **260 AMENDMENT (2026-10-24).** Asked `(run_id)` on every
        #: `speaker_report` and answers which instant the reply window is
        #: measured from for that run -- `gateway` or `speaker`, the
        #: addressing layer's two words, which this module never spells. Set
        #: by `app._bind_speaker_base`; `None` on a process with no gate
        #: stack, and the row then carries no base rather than a guess.
        self.window_base: Callable[..., Any] | None = None
        self.set_window_base(None)
        #: A re-stamp hook that RAISED, counted beside the gaze relay's for
        #: its reason: a row with no base because nobody is bound and a row
        #: with no base because the hook is broken are the same row, and this
        #: is what tells them apart.
        self.window_base_errors = 0
        #: BRIEF 502 (4): asked `(run_id)` on a `speaker_report` whose
        #: `end_reason` is `refused` -- a reply the body held and never spoke,
        #: which moves no window and so never reaches `window_base`. Set by
        #: `app._bind_speaker_base` (`GateStack.note_speaker_refused`, so a
        #: "mute yourself" on that run still mutes); None calls nothing.
        self.never_spoken: Callable[..., Any] | None = None
        #: BRIEF 511: asked `(run_id)` on a `speaker_report` whose
        #: `end_reason` is `cancelled` -- the speaker cleared mid-line, which a
        #: barge does -- BEFORE `window_base`. Set by `app._bind_speaker_base`
        #: (`GateStack.note_speaker_cut`, so a "mute yourself" on that run is
        #: held for his barging words); None calls nothing.
        self.speech_cut: Callable[..., Any] | None = None
        self.source = source
        self.clock = clock
        #: BRIEF 573: the writes handed off the loop and not yet made, in
        #: order. A `set` of a key already waiting replaces its value in its
        #: place (the pose row is overwritten on every frame, so only the last
        #: one queued is ever worth making); an append is never replaced.
        self._pending: OrderedDict[Any, tuple[Callable[[], Any], str]] = OrderedDict()
        self._pending_lock = threading.Lock()
        self._draining = False
        self._appends = itertools.count()
        #: Writes handed off the loop, and `set`s a later one replaced.
        self.writes_off_loop = 0
        self.writes_coalesced = 0
        #: None until the first pose of this process. The first pose is a
        #: transition from "unknown" and IS recorded, so the ledger always has
        #: a starting state to read an edge against; after that only real
        #: changes are.
        self._moving: bool | None = None
        self._moving_since: float | None = None
        #: TASK 210 RULING 2. The `who` the LAST pose row carried, so a target
        #: change is an edge of its own. Starts as a sentinel rather than
        #: `None`, because `None` is a legitimate `who` ("nothing is being
        #: commanded") and starting there would swallow the first edge from
        #: no-target to a target -- the zero-that-means-absent family in an
        #: initialiser.
        self._pose_who: str | None = _NO_WHO
        self.poses = 0
        #: BRIEF 639: pose frames that carried a measured head, and frames
        #: whose `measured` `v2.parse` refused as malformed.
        self.measured_poses = 0
        self.measured_refused = 0
        self.pose_edges = 0
        #: Edges written because the TARGET changed while the head kept
        #: moving, counted apart from `pose_edges` so the two causes can never
        #: be read as one number (`edge` on the row says which).
        self.pose_who_edges = 0
        self.touches = 0
        self.imu_events = 0
        #: Contract 3.11, added 2026-09-24. Stays 0 against a body older than
        #: 0.8.3, which is the rollback and sends no such frame.
        self.speaker_reports = 0
        #: SOCIAL AUTONOMY A2. `sensors` frames seen, and those that carried a
        #: bearing. Contract 3.9: "`doa_deg` is null until the array is
        #: measured to expose one", so `doas` 0 with `sensors` climbing is the
        #: honest reading of a body that has not measured it.
        self.sensors_seen = 0
        self.doas = 0
        self._head_yaw: float | None = None
        self._head_yaw_source: str | None = None
        self.errors = 0
        #: TASK 145. The `status` frame's head-speed budget, held for
        #: `/health` and for nothing else -- no row is written and no
        #: decision is taken on it. Held HERE, on the one object that
        #: outlives every reconnect, for the same reason `_moving` is: the
        #: body reconnects with a 250 ms to 5 s backoff and a reading that
        #: reset with the socket would read as a budget that had just
        #: started.
        self.statuses = 0
        #: The `app_version` of the LAST status frame, which is the only
        #: discriminator the wire gives for the absent case. `None` until a
        #: status frame arrives; `""` is what `v2.parse` makes of a frame
        #: that carried no version at all.
        self.status_app_version: str | None = None
        self.status_at: float | None = None
        #: Brief 536: `status.sfx_levels` of the LAST status frame -- the
        #: filler-sound scales the body holds -- REPLACED by every frame, so a
        #: body rolled back to one that sends none reads as none.
        self.status_sfx_levels: dict[str, float] | None = None
        #: BRIEF 656: the frame's `motion` flag and the words of its
        #: `motion_detail`, held for soma's `motion` vital (`motion_health`).
        #: Parsed and dropped before 656, so the body's own verdict on its
        #: motion reached nothing.
        self.status_motion: str | None = None
        self.status_motion_words: dict[str, Any] | None = None
        #: BRIEF 655: the readings only the Pi's `/status` showed, REPLACED
        #: by every frame (an older body reads as none); `state.body_status`
        #: is written from them, and the three event baselines below decide
        #: the ledger rows. A baseline of None is "no frame has said yet":
        #: the first reading sets it and writes no event, because nothing
        #: says when what it counts happened.
        self.status_readings: dict[str, Any] = {}
        self._motor_flags: dict[str, list[str]] | None = None
        self._head_follow_episodes: int | None = None
        self._tone_plays: int | None = None
        self.status_rows = 0
        self.status_events = 0
        #: The counters themselves, REPLACED BY EVERY STATUS FRAME including
        #: one that carries no budget. A reading that outlived the frames
        #: that produced it would survive a Pi rolled back to 0.8.7 and show
        #: a live-looking budget for a body that has none -- `gaze_relay`'s
        #: `last_push_age_s` exists for the same reason one field over.
        self._head_speed: dict[str, Any] | None = None
        self.head_speed_at: float | None = None
        #: Status frames that carried a readable budget, and those that
        #: carried one this reader REFUSED (no `moving_ticks`). The second
        #: climbing off zero is a producer fault and not a quiet absence.
        self.head_speed_frames = 0
        self.head_speed_refused = 0
        self.last_head_speed_refusal: str | None = None
        #: BRIEF 331. The `playback` frame's DEVICE-SIDE figures, held for
        #: `/health` and for nothing else: no row is written (contract 2.6
        #: invariant 18 -- `playback` is lossy by declaration and arrives
        #: several times a second) and no decision is taken on them. The
        #: live gate that reads this frame is the gateway's
        #: `PlaybackRegistry`, which is untouched.
        #:
        #: Held on this object, which outlives every reconnect, for the
        #: reason `_head_speed` is: the body reconnects with a 250 ms to 5 s
        #: backoff and a figure that reset with the socket would read as a
        #: speaker that had just started.
        self.playbacks = 0
        #: `None` UNTIL A FRAME CARRIES ONE, and `None` for ever against a
        #: body older than task 40 (2026-09-18), which sends none of the
        #: three. Never 0: a zero is an answer to each of the three
        #: questions these fields ask, and that confusion is this repo's
        #: `played_s` fault (results 118 8.5) one frame over.
        self._playback_first_speech: int | None = None
        self._playback_buffered: int | None = None
        self._playback_device_rate: int | None = None
        #: The last frame's run and state, so a figure can be read against
        #: the reply it belongs to rather than floating. `run_id` is the
        #: join every other playback consumer uses.
        self._playback_run_id: str | None = None
        self._playback_state: str | None = None
        self.playback_at: float | None = None

    # -- the three frames ---------------------------------------------------

    def set_gaze_target(
        self,
        fn: Callable[[], tuple[str | None, str | None, float | None]] | None,
    ) -> None:
        """Point the pose row's stamp at the relay. The ONE way in.

        **A SETTER AND NOT A BARE ATTRIBUTE, SO THE CHECK CANNOT BE WALKED
        PAST.** The telemetry is built before the relay exists (`app.py:2431`
        against `:2499`), so this arrives by assignment, and a plain
        `telemetry.gaze_target = x` would skip the constructor's guard --
        which is the whole protection against the `getattr`-with-a-safe-
        default fault this field was written to avoid (decision 67: a wrong
        object read 0 at every depth for weeks because broken and awake
        printed the same number). `None` is the explicit no-relay case.
        """
        if fn is not None and not callable(fn):
            raise TypeError(
                "gaze_target must be callable or None; got "
                f"{type(fn).__name__}. It is asked for (who, policy, who_at) "
                "on every pose frame.")
        self.gaze_target = fn

    def set_window_base(self, fn: Callable[..., Any] | None) -> None:
        """Point the speaker row's base at the addressing layer. The ONE way in.

        A SETTER AND NOT A BARE ATTRIBUTE, for `set_gaze_target`'s reason one
        field up: the check must not be walkable past by an assignment, and a
        wrong object here would make every `speaker_report` row say the
        window was never re-stamped -- a reading indistinguishable from the
        true one on a robot whose Pi is silent.
        """
        if fn is not None and not callable(fn):
            raise TypeError(
                "window_base must be callable or None; got "
                f"{type(fn).__name__}. It is asked for the reply window's "
                "base on every speaker_report.")
        self.window_base = fn

    def set_never_spoken(self, fn: Callable[..., Any] | None) -> None:
        """BRIEF 502 (4): the refused report's hook. Checked as
        `set_window_base` checks its own."""
        if fn is not None and not callable(fn):
            raise TypeError(
                "never_spoken must be callable or None; got "
                f"{type(fn).__name__}. It is asked (run_id) on every refused "
                "speaker_report.")
        self.never_spoken = fn

    def set_speech_cut(self, fn: Callable[..., Any] | None) -> None:
        """BRIEF 511: the cancelled report's hook. Checked as
        `set_window_base` checks its own."""
        if fn is not None and not callable(fn):
            raise TypeError(
                "speech_cut must be callable or None; got "
                f"{type(fn).__name__}. It is asked (run_id) on every cancelled "
                "speaker_report.")
        self.speech_cut = fn

    def _speech_cut(self, run_id: Any) -> None:
        """BRIEF 511: tell the gate a run's speech was cut. NEVER RAISES."""
        if self.speech_cut is None:
            return
        try:
            self.speech_cut(run_id)
        except Exception:  # noqa: BLE001 - a hook never costs a speaker row
            log.warning("body telemetry: the speech-cut hook raised for run %s",
                        run_id, exc_info=True)

    def _never_spoken(self, run_id: Any) -> None:
        """BRIEF 502 (4): tell the gate a run was never spoken. NEVER RAISES."""
        if self.never_spoken is None:
            return
        try:
            self.never_spoken(run_id)
        except Exception:  # noqa: BLE001 - a hook never costs a speaker row
            log.warning("body telemetry: the never-spoken hook raised for run %s",
                        run_id, exc_info=True)

    def _window_base(self, run_id: Any) -> str | None:
        """Which base this run's reply window is on, or None. NEVER RAISES.

        Called BEFORE the row is written and not after, so the answer can
        ride it: the re-stamp and the record of the re-stamp are then one
        event, and a store write that refuses cannot leave the window moved
        with nothing saying so.
        """
        if self.window_base is None:
            return None
        try:
            base = self.window_base(run_id)
        except Exception:  # noqa: BLE001 - a base never costs a speaker row
            self.window_base_errors += 1
            log.warning("body telemetry: the reply window's base could not "
                        "be re-stamped", exc_info=True)
            return None
        return None if base is None else str(base)

    def _gaze_target(self) -> tuple[str | None, str | None, float | None]:
        """The gaze command in force, or three `None`s. NEVER RAISES.

        The instrument never takes the robot down (this class's own rule), and
        a relay that raised is COUNTED rather than swallowed: three blanks
        from no relay and three blanks from a broken one are the same row, and
        `gaze_target_errors` beside them on `/health` is what tells them
        apart.
        """
        if self.gaze_target is None:
            return None, None, None
        try:
            who, policy, who_at = self.gaze_target()
        except Exception:  # noqa: BLE001 - a stamp never costs a pose row
            self.gaze_target_errors += 1
            log.warning("body telemetry: the gaze target could not be read",
                        exc_info=True)
            return None, None, None
        return who, policy, who_at

    def pose(self, data: dict[str, Any], *, session_id: str = "") -> None:
        """Contract 3.5. The state row every time, a ledger row on the edge."""
        now = self.clock()
        self.poses += 1
        who, policy, who_at = self._gaze_target()
        measured = data.get("measured") if isinstance(data.get("measured"), dict) else {}
        if measured:
            self.measured_poses += 1
        if data.get("measured_refused"):
            self.measured_refused += 1
            if self.measured_refused == 1:
                # Once per process (10 Hz would flood); the count is on snapshot.
                log.warning("body telemetry: a pose frame's measured head was "
                            "refused as malformed; the sent pose is kept and "
                            "later refusals are counted (`measured_refused`)")
        row = body_pose_row(
            yaw_deg=data.get("yaw_deg") or 0.0,
            pitch_deg=data.get("pitch_deg") or 0.0,
            moving=bool(data.get("moving")),
            ts=data.get("ts"),
            received_at=now,
            seq=self.poses,
            who=who,
            policy=policy,
            who_at=who_at,
            measured_yaw_deg=measured.get("yaw_deg"),
            measured_pitch_deg=measured.get("pitch_deg"),
            measured_ts=measured.get("ts"),
            measured_age_ms=measured.get("age_ms"),
        )
        self._set("state", BODY_POSE_STATE_KEY, row)
        # BRIEF 639c: the DoA's head yaw is where the head IS (a DoA in the head
        # frame is a bearing only with the head it was heard through), the
        # sent pose only when the frame carried no measurement -- marked.
        measured_yaw = row[POSE_MEASURED_YAW_DEG]
        self._head_yaw = row[POSE_YAW_DEG] if measured_yaw is None else measured_yaw
        self._head_yaw_source = "sent" if measured_yaw is None else "measured"
        if self.on_pose is not None:
            try:
                self.on_pose(row[POSE_YAW_DEG], data.get("pitch_deg") or 0.0,
                             bool(data.get("moving")), now)
            except Exception:  # noqa: BLE001 - the instrument never stops the robot
                self.errors += 1
                log.warning("body telemetry: the pose consumer raised", exc_info=True)

        moving = bool(row[POSE_MOVING])
        who = row[POSE_WHO]
        #: **TASK 210 RULING 2: THE EDGE IS MOVING *OR* THE TARGET.** The state
        #: row above is overwritten every frame, so it cannot answer a LATENCY
        #: question at all -- "arrival to first look" is a join over these
        #: append-only edge rows, and that is what ruling 2's one join means.
        #:
        #: A moving-only edge would miss the case the question is about: a head
        #: ALREADY IN MOTION when the relay retargets it writes no edge, so the
        #: first pose row carrying his `who` would be whenever the head next
        #: happened to stop -- a latency measuring the end of an unrelated
        #: movement. The two causes are told apart on the row by `edge`, not
        #: left to a reader comparing `moving` against `was_moving`, because
        #: an implicit discriminator is one a query writer has to rediscover.
        who_changed = who != self._pose_who
        if moving == self._moving and not who_changed:
            self._pose_who = who
            return
        was = self._moving
        was_who = self._pose_who
        held_s = None if self._moving_since is None else round(now - self._moving_since, 3)
        self._pose_who = who
        if moving != self._moving:
            self._moving = moving
            self._moving_since = now
            self.pose_edges += 1
        else:
            self.pose_who_edges += 1
        self._append({
            EVENT: BODY_POSE_EVENT,
            "session_id": session_id,
            POSE_TS: row[POSE_TS],
            POSE_MOVING: moving,
            "was_moving": was,
            "held_s": held_s,
            POSE_YAW_DEG: row[POSE_YAW_DEG],
            POSE_PITCH_DEG: row[POSE_PITCH_DEG],
            POSE_SEQ: row[POSE_SEQ],
            POSE_WHO: who,
            POSE_POLICY: row[POSE_POLICY],
            POSE_WHO_AT: row[POSE_WHO_AT],
            "was_who": was_who,
            "edge": "moving" if moving != was else "who",
        })

    def touch(self, data: dict[str, Any], *, session_id: str = "") -> None:
        """Contract 3.6. The raw edge, recorded; the brain judges nothing here.

        The touch shadow thresholds and the gate on `base_state.moving` are
        the brain's by 6.6 and by contract 3.6 -- and they are **slice 3's**,
        not this one's. Nothing reads these rows to make a decision yet, which
        is recorded rather than implied.
        """
        self.touches += 1
        self._append({
            EVENT: BODY_TOUCH_EVENT,
            "session_id": session_id,
            POSE_TS: data.get("ts"),
            "sensor": data.get("sensor"),
            "touched": bool(data.get("touched")),
            "held_ms": data.get("held_ms"),
        })

    def imu_event(self, data: dict[str, Any], *, session_id: str = "") -> None:
        """Contract 3.7. `event` on the wire becomes `kind` on the row."""
        self.imu_events += 1
        self._append({
            EVENT: BODY_IMU_EVENT,
            "session_id": session_id,
            POSE_TS: data.get("ts"),
            IMU_KIND: data.get("event"),
            "magnitude": data.get("magnitude"),
        })

    def speaker_report(self, data: dict[str, Any], *, session_id: str = "") -> None:
        """Contract 3.11. ONE ledger row per reply, keyed by `run_id`.

        Task 80, 2026-09-24. `touch` and `imu_event` are one row per frame
        because the frame IS the edge; this is one row per frame for a
        stronger reason -- the body sends exactly one per reply, at the
        instant the device finished playing it. Nothing here aggregates,
        de-duplicates or edge-detects: the body already did the differencing,
        and a second opinion on this side would be a second place for the
        arithmetic to be wrong.

        THREE LEDGER TRAPS, AND WHERE EACH IS AVOIDED (all three found
        2026-09-23, all three live in this table):

          1. **`ledger.ts` is a COLUMN, not a key.** The body's own stamp is
             written as `frame_ts`, the spelling `body/sfx.py:_write_row`
             already uses, so `json_extract(json,'$.frame_ts')` answers and the
             row's `ts` column stays the brain's receive time. Putting a `ts`
             key in the JSON as well makes `json_extract(json,'$.ts')` read
             one of two different instants depending on who wrote the row.
             (`POSE_TS` is `"ts"` and the three older rows above do exactly
             that; this one does not, and the difference is deliberate.)
          2. **No double encoding.** `_append` hands the store a dict and the
             store encodes it once. `model_gateway` rows are a JSON-encoded
             *string* and every `json_extract` over them is silently NULL;
             nothing here builds a string.

             **THE COUNT IS NOT A CONSTANT (2026-09-24).** It read 28,041 when
             this was written; a read on 2026-09-24 returned **29,514**, and
             it rises for as long as that source keeps writing. Quote it with
             its date or do not quote it.

             **AND `json_type(json_extract(json,'$'))` IS NOT THE CONTROL FOR
             THIS SHAPE.** `json_extract(json,'$')` unwraps the encoded string
             first, so it returns `object` for the broken rows and for the
             healthy ones alike and can never tell them apart. The control is
             **`json_type(json)`** directly: `text` on a double-encoded row,
             `object` on a sound one. On 2026-09-24 that query over
             `source='model_gateway'` returned exactly one group --
             `('text', 'object', 29514)` -- the two columns disagreeing being
             the whole finding.
          3. **No cross-box arithmetic.** The two boxes' clocks are skewed by
             up to ~3 s and the Pi runs BST while this box runs UTC, so
             `frame_ts` (the Pi's) and the row's `ts` column (this box's) are
             an hour and a few seconds apart and MUST NOT be subtracted. They
             are both stored, unaltered and labelled, and `behind_ms` -- the
             one duration on the row -- was measured wholly on the body's own
             monotonic clock, which is why it is a number the body computed
             and not two timestamps this side differences.

        `end_reason` may be `None`: the parser refuses anything outside the
        closed two rather than guessing, and `None` on the row means "the body
        said something this brain does not understand", which is the reading
        that stops `behind_ms` being taken for a measurement when it is a
        bound.
        """
        self.speaker_reports += 1
        # TASK 135 PART B, AND IT IS BEFORE THE ROW DELIBERATELY. The registry
        # is what `run_aborted` and `turn_marks` read, and a store write that
        # raises must not cost the figure: `_append` is wrapped by the caller,
        # not here, so an ordering that wrote the row first would lose the
        # number on exactly the box whose store is unhappy. `PLAYED.note`
        # cannot raise on a bad frame -- it drops what it cannot read.
        PLAYED.note(data.get("run_id"), data.get("played_s"))
        #: 260 AMENDMENT, AND IT IS BEFORE THE ROW FOR `PLAYED.note`'S REASON
        #: ONE LINE UP, PLUS ONE OF ITS OWN: this call MOVES the reply
        #: window's base, and its answer is the only record that it did. A
        #: row written first and a re-stamp taken after would separate the
        #: act from the evidence by a store write that is allowed to fail.
        refused = data.get("end_reason") == "refused"
        if refused:
            # BRIEF 388: a reply the body held and never spoke. Counted on
            # `/health.voice.barges.never_spoken`, and it moves NO reply
            # window: nothing was heard, so there is no window to measure.
            SPEECH_COUNTS.note_refused(data.get("run_id"), data.get("refused_why"))
            self._never_spoken(data.get("run_id"))
        elif data.get("end_reason") == "cancelled":
            # BRIEF 511: cut mid-line; told BEFORE the window base, so the
            # gate holds a mute asked on this run instead of setting it.
            self._speech_cut(data.get("run_id"))
        window_base = None if refused else self._window_base(data.get("run_id"))
        self._append({
            EVENT: BODY_SPEAKER_EVENT,
            "session_id": session_id,
            "run_id": data.get("run_id"),
            "frame_ts": data.get("ts"),
            "buffered_max": data.get("buffered_max"),
            "buffered_end": data.get("buffered_end"),
            "underruns": data.get("underruns"),
            "underruns_speech": data.get("underruns_speech"),
            "underruns_filler": data.get("underruns_filler"),
            "filler_dropped_samples": data.get("filler_dropped_samples"),
            "cleared_samples": data.get("cleared_samples"),
            "clears": data.get("clears"),
            "behind_ms": data.get("behind_ms"),
            "device_rate": data.get("device_rate"),
            "end_reason": data.get("end_reason"),
            #: BRIEF 388: `replaced`, `aborted`, `barge`, `session_reset` or
            #: `brain_reconnected` on a `refused` row; None on every other.
            "refused_why": data.get("refused_why"),
            # TASK 135 PART B. **THE WHITELIST IS THE FAULT THIS CLOSES.**
            # This row was read through fifteen names on 2026-10-02 and
            # `samples_out` -- the one field on the frame that measures
            # PLAYBACK -- was not among them, so "did the robot finish saying
            # it" was answered from `cleared_samples`, a DISCARD counter,
            # subtracted from the synthesis length (results 118 8.1a/8.5,
            # retracted). The two fields body 0.8.7 sends are carried here
            # under the body's own spellings. `None` on an older body, which
            # `brain/body/v2.py:_number_or_none` keeps `None` rather than
            # coercing to 0: a row that said 0 here would say the reply was
            # inaudible.
            #: THROUGH THE CONSTANTS SINCE 2026-10-03, because the row now
            #: has a reader in another module: the console's speech page
            #: takes `played_s` off this row and joins it to a turn by
            #: `run_id` (`console/mind_views.py:_played_by_run`), this being
            #: the only row where the figure is reliably present -- it is
            #: written after the device drained, where `turn_marks` is written
            #: 1.5-2.0 s before the report arrives. A reader and a writer
            #: across a module boundary share the key as one constant.
            BODY_SPEAKER_SAMPLES_OUT: data.get("samples_out"),
            BODY_SPEAKER_PLAYED_S: data.get("played_s"),
            #: 260 AMENDMENT: `gateway`, `speaker`, or None when no gate
            #: stack answered. The row's existence says a report arrived;
            #: this says whether the re-stamp TOOK, which is the half a
            #: census of the rows alone could never recover.
            BODY_SPEAKER_WINDOW_BASE: window_base,
        })

    def sensors(self, data: dict[str, Any], *, session_id: str = "") -> None:
        """Contract 3.9. A bearing becomes a `body.doa` row; a null is counted.

        Social autonomy A2. Battery fields are not recorded here (nothing reads
        them yet). The row carries the head's yaw from the last pose at
        receipt, because a DoA in the head frame is a bearing only together
        with where the head pointed.
        """
        self.sensors_seen += 1
        doa = data.get("doa_deg")
        if not isinstance(doa, (int, float)) or isinstance(doa, bool):
            return
        self.doas += 1
        confidence = data.get("doa_confidence")
        confidence = (float(confidence) if isinstance(confidence, (int, float))
                      and not isinstance(confidence, bool) else None)
        self._append({
            EVENT: BODY_DOA_EVENT,
            "session_id": session_id,
            POSE_TS: data.get("ts"),
            "doa_deg": float(doa),
            "doa_confidence": confidence,
            "head_yaw_deg": self._head_yaw,
            # BRIEF 639c: `measured`, `sent` (the fallback) or None (no pose).
            "head_yaw_source": self._head_yaw_source,
        })
        if self.on_doa is not None:
            try:
                self.on_doa(float(doa), confidence, self._head_yaw, self.clock())
            except Exception:  # noqa: BLE001 - the instrument never stops the robot
                self.errors += 1
                log.warning("body telemetry: the DoA consumer raised", exc_info=True)

    @property
    def head_yaw_deg(self) -> float | None:
        """652: where the head points now -- the last pose's measured yaw, the
        sent one when the frame carried no measurement (639c); None before
        the first pose. The look-back's reading (`GateStack.head_yaw`)."""
        return self._head_yaw

    def snapshot(self) -> dict[str, Any]:
        """The counters, for `/health`, a log line and a test."""
        return {
            "poses": self.poses,
            "measured_poses": self.measured_poses,
            "measured_refused": self.measured_refused,
            "pose_edges": self.pose_edges,
            "pose_who_edges": self.pose_who_edges,
            #: A reading and not a flag: a relay that never answered and a
            #: robot nobody looked at print the same zero above, and this
            #: tells them apart.
            "gaze_target_errors": self.gaze_target_errors,
            "moving": self._moving,
            "touches": self.touches,
            "imu_events": self.imu_events,
            # TASK 80. ZERO IS A REAL READING and it is what a robot on body
            # 0.8.2 -- the rollback -- produces for ever, which is why it is a
            # counter beside the others and not a health flag.
            "speaker_reports": self.speaker_reports,
            #: A re-stamp hook that raised. Zero with a live hook means the
            #: bases on the rows are answers; a climbing number means they
            #: are blank for a reason that is not "no gate stack".
            "window_base_errors": self.window_base_errors,
            "sensors": self.sensors_seen,
            "doas": self.doas,
            "errors": self.errors,
        }

    # -- the status frame, for `/health` and nothing else --------------------

    def note_status(
        self,
        data: dict[str, Any],
        *,
        session_id: str = "",
        now: float | None = None,
    ) -> None:
        """Contract 3.10's `status`, kept for `/health`; brief 655's readings
        are the one state row and the event rows (`_note_readings`).

        `data` is `v2.parse`'s OUTPUT and not the raw frame, deliberately:
        `_motion_detail` returns `None` for an object missing a required key,
        and `tests/contract/test_body_protocol_v2.py` asserts that a
        malformed `motion_detail` takes `head_speed` with it. Reading the raw
        frame here would keep one half of a message the brain had decided not
        to trust.

        Nothing here can raise on a hostile frame and nothing here decides
        anything: `motion` is still the health flag, and a budget that is
        refusing is a budget that is working.
        """
        at = self.clock() if now is None else float(now)
        self.statuses += 1
        version = data.get("app_version")
        self.status_app_version = version if isinstance(version, str) else None
        self.status_at = at
        levels = data.get("sfx_levels")
        self.status_sfx_levels = dict(levels) if isinstance(levels, dict) else None
        detail = data.get("motion_detail")
        flag = data.get("motion")
        self.status_motion = flag if isinstance(flag, str) else None
        self.status_motion_words = (
            {k: detail.get(k) for k in MOTION_WORDS if k in detail}
            if isinstance(detail, dict) else None)
        self._note_readings(data, detail if isinstance(detail, dict) else {}, at,
                            session_id=session_id)
        raw = detail.get("head_speed") if isinstance(detail, dict) else None
        reading = head_speed_counters(raw)
        if reading is None:
            self._head_speed = None
            self.head_speed_at = None
            if raw is not None:
                self.head_speed_refused += 1
                self.last_head_speed_refusal = (
                    "head_speed carried no readable moving_ticks: "
                    f"{sorted(raw)[:12] if isinstance(raw, dict) else type(raw).__name__}"
                )
            return
        self._head_speed = reading
        self.head_speed_at = at
        self.head_speed_frames += 1

    def _note_readings(self, data: dict[str, Any], motion: dict[str, Any], at: float,
                       *, session_id: str) -> None:
        """BRIEF 655: one state row of current values; a ledger row per EVENT.

        The row is written only when the frame carries at least one reading,
        so an older body writes none and leaves the console's "no source".
        """
        readings: dict[str, Any] = {}
        for key, top, inner in BODY_STATUS_READINGS:
            value = data.get(top) if top is not None else motion.get(inner or "")
            readings[key] = dict(value) if isinstance(value, dict) else None
        self.status_readings = readings
        if not any(v is not None for v in readings.values()):
            return
        self._set("state", BODY_STATUS_STATE_KEY, {
            "at": at, "ts": data.get("ts"), "app_version": self.status_app_version,
            **readings})
        self.status_rows += 1
        self._motor_events(readings["motors"], session_id)
        self._head_follow_events(readings["head_follow"], session_id)
        self._tone_events(readings["tone"], session_id)

    def _event(self, payload: dict[str, Any]) -> None:
        self.status_events += 1
        self._append(payload)

    def _motor_events(self, motors: dict[str, Any] | None, session_id: str) -> None:
        """A motor's flags appearing, changing or clearing. Unread flags (the
        daemon's stream not connected) move no baseline: unknown is no edge."""
        if motors is None or motors.get("connected") is not True:
            return
        now = {str(m): list(f) for m, f in (motors.get("errors") or {}).items() if f}
        before = self._motor_flags or {}
        for motor in sorted(set(now) | set(before)):
            flags, was = now.get(motor), before.get(motor)
            if flags == was:
                continue
            kind = "appeared" if was is None else "cleared" if flags is None else "changed"
            self._event({EVENT: BODY_MOTOR_FAULT_EVENT, "session_id": session_id,
                         "motor": motor, "kind": kind, "flags": flags or [],
                         "previous": was or []})
        self._motor_flags = now

    def _head_follow_events(self, watch: dict[str, Any] | None, session_id: str) -> None:
        """A frozen-head episode STARTING: the watch's episode count rising."""
        episodes = _count(watch.get("episodes")) if watch else None
        if episodes is None:
            return
        before, self._head_follow_episodes = self._head_follow_episodes, episodes
        if before is None:
            return
        new = episodes - before if episodes >= before else episodes  # a body restart
        if new > 0:
            self._event({EVENT: BODY_HEAD_FOLLOW_EVENT, "session_id": session_id,
                         "episodes": episodes, "new": new, "active": watch.get("active"),
                         "last_gap_deg": watch.get("last_gap_deg"),
                         "worst_gap_deg": watch.get("worst_gap_deg")})

    def _tone_events(self, tone: dict[str, Any] | None, session_id: str) -> None:
        """A tone played since the last frame: the body's play count rising."""
        plays = _count(tone.get("plays")) if tone else None
        if plays is None:
            return
        before, self._tone_plays = self._tone_plays, plays
        if before is None:
            return
        new = plays - before if plays >= before else plays
        if new > 0:
            last = tone.get("last") if isinstance(tone.get("last"), dict) else {}
            self._event({EVENT: BODY_TONE_EVENT, "session_id": session_id,
                         "bank": last.get("bank"), "variant": last.get("variant"),
                         "of": last.get("of"), "plays": plays, "new": new})

    def body_status(self) -> dict[str, Any] | None:
        """BRIEF 655: the readings the last frame carried, for a reader on
        this process; None before any frame or when it carried none."""
        if self.statuses == 0 or not any(
                v is not None for v in self.status_readings.values()):
            return None
        return {"at": self.status_at, "app_version": self.status_app_version,
                **self.status_readings}

    def motion_health(self) -> dict[str, Any] | None:
        """BRIEF 656: soma's `motion` vital's source (`mind.vitals.read_motion`).

        `None` before any status frame. `motion` is the body's three-valued
        flag (the health); `detail` carries only `MOTION_WORDS`, the words a
        reason is made of; `at` is when the frame arrived, so a body that
        stopped talking reads stale and not healthy.
        """
        if self.statuses == 0 or self.status_at is None:
            return None
        return {"motion": self.status_motion,
                "detail": dict(self.status_motion_words or {}),
                "at": self.status_at,
                #: BRIEF 655: soma's heat, motor-fault and head-follow vitals'
                #: sources (`mind.vitals.read_heat` and its two neighbours).
                "motors": self.status_readings.get("motors"),
                "head_follow": self.status_readings.get("head_follow")}

    def sfx_levels(self, *, now: float | None = None) -> dict[str, Any]:
        """Brief 536: what the body says it holds, for the console's knobs.

        `levels` is the last status frame's `sfx_levels` or None, and `why`
        names the None: `no_status` (no body has reported in this process),
        `predates` (the body's version is older than `SFX_LEVELS_SINCE`),
        `not_reported` (a body new enough that sent none -- its audio is off).
        """
        at = self.clock() if now is None else float(now)
        out: dict[str, Any] = {
            "levels": None if self.status_sfx_levels is None else dict(self.status_sfx_levels),
            "app_version": self.status_app_version,
            "last_status_age_s": _age(at, self.status_at),
            "since": SFX_LEVELS_SINCE,
            "why": None,
        }
        if self.statuses == 0:
            out["why"] = "no_status"
        elif self.status_sfx_levels is None:
            got = _version_tuple(self.status_app_version)
            since = _version_tuple(SFX_LEVELS_SINCE)
            out["why"] = ("predates" if got is None or since is None or got < since
                          else "not_reported")
        return out

    def motion_detail(self, *, now: float | None = None) -> dict[str, Any] | None:
        """`/health.body.motion_detail`. THE READER of the head-speed budget.

        `None` means NO STATUS FRAME HAS ARRIVED in this process -- the brain
        has never heard a body say how it is -- which reads differently from
        a body that is talking and reporting no budget. That is
        `camera_detail`'s rule (`brain/body/v2.py:_camera_detail`) applied one
        level up: "I have never been told" and "I was told there is none" are
        different statements.

        THE THREE READINGS THIS SURFACE EXISTS TO TELL APART, which is the
        whole of task 145's hole:

          `head_speed` present, `clamped_moves` 0, `moving_ticks` large
              the cap is live and has never had to bind. `moving_ticks` is
              the denominator and is why this is not the same reading as the
              next one.

          `head_speed` ABSENT, `head_speed_expected` false
              an older Pi. Honest; nothing to fix.

          `head_speed` ABSENT, `head_speed_expected` TRUE
              `head_speed_missing`, and it is a FAULT: this body shipped the
              budget and is not reporting it. Before this field existed the
              two absences were one silence, and
              `request_success_total{finished_reason="abort"}` is what that
              costs -- a counter registered, exported and never incremented,
              read as a clean zero for as long as nobody looked.

        STALENESS. `last_status_age_s` is the age of the last status frame of
        any kind and `head_speed_age_s` the age of the held counters, both in
        `gaze_relay.snapshot()`'s spelling (`last_push_age_s`: seconds,
        `None` for never, clamped at zero because the clock is `time.time`
        and can step backwards). TWO ages and not one on purpose: the body
        sends `status` every 5 s (`body/frames.py:STATUS_PERIOD_S`), so a
        `last_status_age_s` of 300 says NO FRAME ARRIVED and says nothing
        about the cap, while a small `last_status_age_s` with `head_speed`
        absent says the body is talking and the budget is not in what it
        says. One age could not separate those, and separating them is the
        distinction this whole surface was built for.
        """
        if self.statuses == 0:
            return None
        at = self.clock() if now is None else float(now)
        expected = self._head_speed_expected()
        out: dict[str, Any] = {
            "app_version": self.status_app_version,
            "head_speed_since": HEAD_SPEED_SINCE,
            "statuses": self.statuses,
            "last_status_age_s": _age(at, self.status_at),
            #: `None`, not `False`, when `app_version` would not parse: see
            #: `_version_tuple`.
            "head_speed_expected": expected,
            "head_speed_missing": (None if expected is None
                                   else bool(expected and self._head_speed is None)),
            "head_speed_frames": self.head_speed_frames,
            "head_speed_refused": self.head_speed_refused,
            "last_refusal": self.last_head_speed_refusal,
        }
        if self._head_speed is not None:
            out["head_speed_age_s"] = _age(at, self.head_speed_at)
            #: ABSENT, never present with zeros. A `head_speed` of all zeros
            #: on a body with no budget is indistinguishable from a budget
            #: that never bound, and the second is the healthy robot.
            out["head_speed"] = dict(self._head_speed)
        return out

    # -- the `playback` frame's device figures, for `/health` ---------------

    def note_playback(
        self,
        data: dict[str, Any],
        *,
        session_id: str = "",
        now: float | None = None,
    ) -> None:
        """BRIEF 331. Contract 3.8's device figures, kept for `/health`.

        `data` is `v2.parse`'s OUTPUT and not the raw frame, for
        `note_status`' reason and one more: the parse is where
        `_count_or_none` turns an absent field into `None` instead of a zero,
        and reading the raw frame here would put that judgement in a second
        place. **WRITES NO ROW**, and takes no decision: the live gates that
        read this frame are the gateway's (`gateway_voice/playback.py`), and
        they are untouched by this method.

        Every field is REPLACED by every frame, including one that carries
        none of the three -- a figure that outlived the frames that produced
        it would survive a Pi rolled back below task 40 and show a live
        looking filler figure for a body that reports none, which is
        `gaze_relay`'s `last_push_age_s` argument one surface over.
        """
        at = self.clock() if now is None else float(now)
        self.playbacks += 1
        self.playback_at = at
        run_id = data.get("run_id")
        self._playback_run_id = None if run_id is None else str(run_id)
        state = data.get("state")
        self._playback_state = state if isinstance(state, str) else None
        #: READ WITH NO DEFAULT, through `v2`'S OWN VALIDATOR and not a
        #: second copy of it. `v2.parse` has already made each of these an
        #: `int` or `None`; `_count_or_none` is idempotent over that and is
        #: the one place in the tree that decides what a sample count is, so
        #: a caller that ever hands this method a raw frame gets the same
        #: judgement rather than a different one. A `data.get(k, 0)` here
        #: would reintroduce the zero the parse was careful to avoid, and a
        #: `get` default cannot report ABSENT at all.
        self._playback_first_speech = _count_or_none(
            data.get("first_speech_sample")
        )
        self._playback_buffered = _count_or_none(
            data.get("buffered_samples_at_start")
        )
        self._playback_device_rate = _count_or_none(data.get("device_rate"))

    def playback_detail(self, *, now: float | None = None) -> dict[str, Any] | None:
        """`/health.body.playback`. THE READER of task 40's three fields.

        THREE READINGS THIS SURFACE TELLS APART, and they were one silence
        before it:

          `None`
              no `playback` frame has reached this process at all. The
              deployed app sends none while nothing is speaking, so this is
              the ordinary state of a quiet robot -- and it is not a zero.

          the five keys all `null`
              frames are arriving and carry none of the three fields. That
              is a body older than task 40 (2026-09-18) and is HONEST;
              nothing to fix.

          `first_speech_sample` 0 with a `device_rate`
              the filler flush is working: the device played no audio of any
              kind before the first speech sample. **This is the healthy
              robot**, and it is the reading a zero default would have made
              indistinguishable from the one above.

        The two milliseconds are `device_ms`'s, which is the SAME function
        `FirstSound._device_ms` uses for the reply's `eos_to_first_heard_ms`
        marks. Called and not re-derived: a second definition here is how the
        gateway's 24 kHz gets into a figure about a 16 kHz device, and the
        brief that added this surface says so as its own first clause.
        """
        if self.playbacks == 0:
            return None
        at = self.clock() if now is None else float(now)
        return {
            "playbacks": self.playbacks,
            "run_id": self._playback_run_id,
            "state": self._playback_state,
            "last_playback_age_s": _age(at, self.playback_at),
            #: AS THE BODY SENT THEM, in `PLAYBACK_DEVICE_KEYS`' order, and
            #: the two derived milliseconds beside them rather than instead
            #: of them: a `filler_ahead_ms` with no sample count and no rate
            #: beside it is a figure no reader can check.
            "first_speech_sample": self._playback_first_speech,
            "buffered_samples_at_start": self._playback_buffered,
            "device_rate": self._playback_device_rate,
            "filler_ahead_ms": device_ms(
                self._playback_first_speech, self._playback_device_rate
            ),
            "buffered_at_start_ms": device_ms(
                self._playback_buffered, self._playback_device_rate
            ),
        }

    def _head_speed_expected(self) -> bool | None:
        got = _version_tuple(self.status_app_version)
        if got is None:
            return None
        return got >= _version_tuple(HEAD_SPEED_SINCE)

    # -- the store, wrapped -------------------------------------------------

    #: BRIEF 573: every frame `server.dispatch` hands this sink arrives ON
    #: THE LOOP, and the store's `set` waits on the store's lock: live
    #: 2026-11-21 the loop watch held the loop 200-300 ms in `Store.set` under
    #: `pose -> _set`. From the loop a write is handed to the telemetry's own
    #: worker thread and the frame returns; off the loop (a test, a script) it
    #: is made where it stands, as before. Either way it is made through 557's
    #: guard (`off_the_loop`), which refuses a store call made on the loop.

    def _set(self, table: str, key: str, payload: dict[str, Any]) -> None:
        def write() -> None:
            self.store.set(table, key, {"json": payload}, writer=self.writer)

        self._write(("set", table, key), write, f"{table}.{key} could not be written")

    def _append(self, payload: dict[str, Any]) -> None:
        def write() -> None:
            self.store.append(
                "ledger", {"source": self.source, "json": payload}, writer=self.writer
            )

        self._write(("append", next(self._appends)), write,
                    f"the {payload.get(EVENT)} ledger row could not be written")

    def _write(self, slot: Any, write: Callable[[], Any], failed: str) -> None:
        if not on_the_loop():
            self._write_now(write, failed)
            return
        with self._pending_lock:
            if slot in self._pending:
                self.writes_coalesced += 1
            self._pending[slot] = (write, failed)
            self.writes_off_loop += 1
            if self._draining:
                return
            self._draining = True
        try:
            submit_off_the_loop(WRITER_THREAD, self._drain)
        except Exception:  # noqa: BLE001 - a pool that will not take it (shutdown)
            with self._pending_lock:
                self._draining = False
            log.warning("body telemetry: the off-loop writer refused; %d write(s) "
                        "left unwritten", len(self._pending), exc_info=True)

    def _drain(self) -> None:
        """On the worker: make the waiting writes, oldest first, until none."""
        while True:
            with self._pending_lock:
                if not self._pending:
                    self._draining = False
                    return
                _, (write, failed) = self._pending.popitem(last=False)
            self._write_now(write, failed)

    def _write_now(self, write: Callable[[], Any], failed: str) -> None:
        try:
            off_the_loop(write)
        except Exception:  # noqa: BLE001 - the instrument never stops the robot
            self.errors += 1
            log.warning("body telemetry: %s", failed, exc_info=True)

    def flush(self, timeout_s: float = 5.0) -> bool:
        """BRIEF 573: wait (off the loop) until every write handed off has been
        made. For a test or a teardown; True when nothing is left."""
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            with self._pending_lock:
                if not self._pending and not self._draining:
                    return True
            time.sleep(0.001)
        return False


__all__ = [
    "HEAD_SPEED_CHANNEL_KEYS",
    "HEAD_SPEED_KEYS",
    "HEAD_SPEED_SINCE",
    "IMU_KIND",
    "LEDGER_SOURCE",
    "REASON_MAX",
    "WRITER",
    "BodyTelemetry",
    "body_pose_row",
    "head_speed_counters",
    "settled_face_poses",
]
