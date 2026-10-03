"""What the brain does with `pose`, `touch` and `imu_event` (contract 3.5-3.7).

Task 38 Part B.2. `status` was already accepted before this part -- an unknown
`type` falls through with no effect and no reply (contract 2.2), which is what
"the brain accepts it" meant in results 37 C.3 -- and it stays exactly as it
was. These three do something.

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

import logging
import time
from collections.abc import Callable
from typing import Any

from ..row_keys import (
    BODY_DOA_EVENT,
    BODY_IMU_EVENT,
    BODY_POSE_EVENT,
    BODY_POSE_STATE_KEY,
    BODY_SPEAKER_EVENT,
    BODY_SPEAKER_PLAYED_S,
    BODY_SPEAKER_SAMPLES_OUT,
    BODY_TOUCH_EVENT,
    EVENT,
    POSE_MOVING,
    POSE_PITCH_DEG,
    POSE_RECEIVED_AT,
    POSE_SEQ,
    POSE_TS,
    POSE_YAW_DEG,
)
from ..turn.played import PLAYED

log = logging.getLogger(__name__)

#: `ledger.source` these rows wear. See the module docstring for why it is not
#: a new value.
LEDGER_SOURCE = "gateway"

#: `ledger.writer`, so `select writer from ledger` separates these rows from
#: the rest of `gateway` without parsing the json.
WRITER = "brain.body"

#: The `imu_event` frame's `event` field, under the one name it can have on a
#: ledger row whose own discriminator is already `event`.
IMU_KIND = "kind"


def body_pose_row(
    *,
    yaw_deg: float,
    pitch_deg: float,
    moving: bool,
    ts: str | None,
    received_at: float,
    seq: int,
) -> dict[str, Any]:
    """The `state.body_pose` payload. THE writer of that surface.

    Named in `brain/row_keys.py:SURFACES["body_pose"]` and built by
    `tests/rules/test_row_keys.py` so `set(row) == BODY_POSE_WRITES` is
    asserted against the real thing on every run, in both directions.
    """
    return {
        POSE_TS: ts,
        POSE_YAW_DEG: float(yaw_deg),
        POSE_PITCH_DEG: float(pitch_deg),
        POSE_MOVING: bool(moving),
        POSE_RECEIVED_AT: float(received_at),
        POSE_SEQ: int(seq),
    }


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
    ) -> None:
        self.store = store
        self.writer = writer
        #: SOCIAL AUTONOMY A2: called with `(doa_deg, confidence, head_yaw_deg,
        #: at)` for every DoA reading, after its row is written. The orient
        #: reflex (`brain/body/orient.py`). A consumer that raises is counted
        #: and stepped over; the instrument never stops the robot.
        self.on_doa = on_doa
        self.source = source
        self.clock = clock
        #: None until the first pose of this process. The first pose is a
        #: transition from "unknown" and IS recorded, so the ledger always has
        #: a starting state to read an edge against; after that only real
        #: changes are.
        self._moving: bool | None = None
        self._moving_since: float | None = None
        self.poses = 0
        self.pose_edges = 0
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
        self.errors = 0

    # -- the three frames ---------------------------------------------------

    def pose(self, data: dict[str, Any], *, session_id: str = "") -> None:
        """Contract 3.5. The state row every time, a ledger row on the edge."""
        now = self.clock()
        self.poses += 1
        row = body_pose_row(
            yaw_deg=data.get("yaw_deg") or 0.0,
            pitch_deg=data.get("pitch_deg") or 0.0,
            moving=bool(data.get("moving")),
            ts=data.get("ts"),
            received_at=now,
            seq=self.poses,
        )
        self._set("state", BODY_POSE_STATE_KEY, row)
        self._head_yaw = row[POSE_YAW_DEG]

        moving = bool(row[POSE_MOVING])
        if moving == self._moving:
            return
        was = self._moving
        held_s = None if self._moving_since is None else round(now - self._moving_since, 3)
        self._moving = moving
        self._moving_since = now
        self.pose_edges += 1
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
        })
        if self.on_doa is not None:
            try:
                self.on_doa(float(doa), confidence, self._head_yaw, self.clock())
            except Exception:  # noqa: BLE001 - the instrument never stops the robot
                self.errors += 1
                log.warning("body telemetry: the DoA consumer raised", exc_info=True)

    def snapshot(self) -> dict[str, Any]:
        """The counters, for `/health`, a log line and a test."""
        return {
            "poses": self.poses,
            "pose_edges": self.pose_edges,
            "moving": self._moving,
            "touches": self.touches,
            "imu_events": self.imu_events,
            # TASK 80. ZERO IS A REAL READING and it is what a robot on body
            # 0.8.2 -- the rollback -- produces for ever, which is why it is a
            # counter beside the others and not a health flag.
            "speaker_reports": self.speaker_reports,
            "sensors": self.sensors_seen,
            "doas": self.doas,
            "errors": self.errors,
        }

    # -- the store, wrapped -------------------------------------------------

    def _set(self, table: str, key: str, payload: dict[str, Any]) -> None:
        try:
            self.store.set(table, key, {"json": payload}, writer=self.writer)
        except Exception:  # noqa: BLE001 - the instrument never stops the robot
            self.errors += 1
            log.warning("body telemetry: %s.%s could not be written", table, key,
                        exc_info=True)

    def _append(self, payload: dict[str, Any]) -> None:
        try:
            self.store.append(
                "ledger", {"source": self.source, "json": payload}, writer=self.writer
            )
        except Exception:  # noqa: BLE001
            self.errors += 1
            log.warning("body telemetry: the %s ledger row could not be written",
                        payload.get(EVENT), exc_info=True)


__all__ = [
    "IMU_KIND",
    "LEDGER_SOURCE",
    "WRITER",
    "BodyTelemetry",
    "body_pose_row",
]
