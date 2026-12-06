"""The room model's writes: `state.room_now`, the `entities` rows, the wakes.
Task 31 Part B.3, against `docs/rules/perception.md` sections 1, 5, 6, 7 and 13,
caveats 8 and 15, and `docs/contracts/store.md`.

WHAT THIS MODULE IS. B.2 built the model and deliberately wrote nothing
(`people.py`: "**It writes nothing.** `state.room_now`, the `entities` rows,
the render and the wake transport are Part B.3 and B.4"). This is the writer.
It is one more `Stage` on Part A's tick -- a name and a call that takes the
`FrameSlot` -- so the ring times it by name with no change to `tick.py`, and it
consumes `PersonsStage.snapshot()` and `PersonsStage.take_wakes()` rather than
recomputing anything: `names`, `unknowns`, `n_present`, `identity_states` and
the five-in-sixty-seconds event list are already B.2's and are not re-derived
here.

--------------------------------------------------------------------------
WHICH CLOCK STAMPS `ts`, AND WHY. THIS IS THE DECISION OF THIS MODULE.
--------------------------------------------------------------------------

Rules 13, "Freshness stamps", is a trap with two jaws: "`snapshot()["now"]` is
the **frame** clock and freezes when the camera dies; folds use wall clock",
and `store.md` says freshness is measured from `ts` and never from
`updated_at`. A `ts` that freezes with the camera and a `ts` that keeps ticking
through blindness fail in opposite directions, so the choice is made here and
written down.

**`room_now.ts` is the WALL CLOCK at the tick that produced the snapshot.**
Never the frame's receive time, and never the row's write time.

Three reasons, in the order that decided it:

  1. **The brain reads `ts` as perception's heartbeat, not the camera's.**
     `mind/src/mind/vitals.py:165-179` (`read_room_sense`) takes
     `room_now["ts"]`, and past `ROOM_UNKNOWN_AFTER_S` (BRIEF 745: twelve of
     this stage's `HEARTBEAT_S`) it reports **"my room stage has written
     nothing"** -- the stage, not the camera. The camera has its own
     two fields on the same row, `camera_ok` and `camera_dark_s`. Stamping
     `ts` with the frame clock would make a dark camera indistinguishable from
     a dead perception process, which is precisely the fourteen-hour hole of
     2026-09-11 restated one layer up.
  2. **The snapshot really is an observation made now.** Part A's tick calls
     every stage on every tick (caveat 8), so on a dark or frozen camera the
     tracker still ages, the ledger's live tokens still clear and the room
     model still decays -- `n_present` falling to zero over `PERSON_TTL_S` is
     a fresh conclusion drawn at this instant, not a stale one. Marking it
     stale would be a lie about a live inference.
  3. **The failure modes point the right way.** With a wall-clock `ts` the
     gates see a fresh row with `camera_ok: false` and fail open on
     `"camera-dark"` (`brain/src/brain/turn/gates.py:474`), and the Room block
     withholds the roster and says why (`brain/src/brain/context/blocks.py:229`).
     With a frozen `ts` the floor gate would instead fall back to
     `n_present = 1` (`gates.py:490-492`) -- the **solo bypass**, which is
     "respond to everything" -- while three people stood in a room the camera
     could no longer see. Freshness and blindness are two facts and they get
     two fields.

The frame clock is not thrown away: `camera_dark_s`, `frozen_s`, `frame_age_s`
and `last_frame_ts` ride on the row, so a reader that wants the camera's own
clock has it explicitly instead of by inference.

--------------------------------------------------------------------------
CAVEAT 8, AT THE LAST SEAM
--------------------------------------------------------------------------

`camera_ok` is `ingest_head.CameraHealth.camera_ok`, which is false for a
**frozen** camera as well as a dark one (`perception/src/perception/ingest_head.py`'s
`CameraHealth.camera_ok`, re-derived
from RRRobot's fetch-failure-only `dark_s < 15`). `room_now.camera` says which
of `ok | frozen | dark | error` it is, so a reader is never left to infer a
freeze from a healthy-looking `camera_ok`. A room model that reports a full
room off a frozen frame is the fault this slice exists to end.

--------------------------------------------------------------------------
THE WAKES ARE RECORDED HERE AND DELIVERED NOWHERE. THAT IS BLOCKED.
--------------------------------------------------------------------------

Rules 7's port note re-derives RRRobot's `POST {REACHYD_URL}/v1/wake` to "the
store or socket". There is no such path in this brain **today**:

  * no HTTP wake route exists -- the console router is the only router
    (`brain/src/brain/console/api.py:354-800`) and it has no wake;
  * the store socket carries the four `Store` calls and nothing else
    (`brain/src/brain/store/server.py:43`: `METHODS = ("get", "set", "append",
    "query")`);
  * every wake the brain runs today is an **in-process** `engine.submit(Turn(
    ...))` from the mind loop (`brain/src/brain/mind_loop/loop.py:533`, `591`),
    which perception, a separate process on a separate venv, cannot call. The
    nearest store-mediated hand-off is `state.mind.pending_wake`
    (`loop.py:99`, `522-525`), and that is the mind's own row, read by the
    mind's own `mind_propose` job.

Two near-misses exist and are rejected on purpose, because a wake that arrives
by the wrong door is worse than one that does not arrive:

  * **`/robot`'s `chat.send`** (`brain/src/brain/body/server.py:263-277`) does
    submit a turn from any client -- but at `trigger="voice"`, `via="voice"`,
    priority 100. It is turn injection *as a person speaking*: the text would
    land in `turns` as a user utterance and be broadcast to the body as a
    `user_message`. A robot greeting a stranger because perception impersonated
    the stranger is not the feature.
  * **`state.mind.proposal.ritual`** would make the brain speak arbitrary text
    within about ten seconds (`mind_loop/residents.py:528-529`, then
    `loop.py:346`, `591`), because `Store.set` has no writer ACL. That is the
    mind's row borrowed for a meaning it does not have. It is recorded in the
    results file as a finding, and used by nothing.

So a wake is written to the `ledger` as `source: perception` -- which is that
column's own meaning, "what the robot saw or heard about the room" -- and
`WakeSink` is left as the one-line seam the transport attaches to when it
exists. What is missing is named exactly in the results file: a consumer in the
brain that turns a perception wake into a `Turn` at trigger `presence`
(priority 30 is already declared and has no producer,
`brain/src/brain/turn/states.py:72`), and the row or call it reads. Inventing
either here would be inventing a transport, which the brief forbids.
"""

from __future__ import annotations

import datetime as dt
import logging
import math
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, Protocol

from .body_pose import SOURCE_SENT, FramePose
from .ingest_head import FrameSlot
from .people import (
    IDENTITY_LINGER_S,
    STATE_UNCERTAIN,
    Event,
    PersonsStage,
)
from .pixel_scale import DECODED_W, HFOV_DEG, focal_px
from .row_keys import (
    PERSON_LEAVE,
    RETIRED_WRITE_SUMMARY,
    ROOM_OBJECT_ALIASES,
    ROOM_OBJECT_FRAME_AT,
    ROOM_OBJECT_FRAME_AT_SOURCE,
    ROOM_OBJECT_NAMES,
    ROOM_OBJECT_RELATIONS,
    ROOM_OBJECT_THING_NEW,
    ROOM_STATE_KEY,
    SCENE_LIGHTING_CHANGE,
)

log = logging.getLogger(__name__)

# ======================================================================
# constants, each with the row it comes from
# ======================================================================

#: `docs/contracts/store.md`, "`state` rows the gates read and write": the
#: writer name on `state.room_now` is `perception.room`. `tick.py` keeps
#: `perception.tick` for its own rows and says so.
WRITER = "perception.room"

#: The row the gates read (`brain/src/brain/turn/gates.py`). TASK 36 PART J:
#: `ROOM_STATE_KEY` is declared in `row_keys.py` and imported above, so this
#: module, `turn/gates.py` and `console/perception_views.py` -- which each
#: spelled it for themselves -- are one string. Still re-exported from here by
#: `__all__`, because `bench/31` and `tests/rules/test_perception_room.py`
#: import it from this module.

#: `docs/tasks/31-head-perception-slice-1.md` B.3: "written every tick that
#: changes it and at least every 5 s regardless". RRRobot's own cadence was
#: 20 s with a heartbeat (rules 13, `state/room_now.json`); 5 s is the brief's
#: re-derivation and is four times tighter.
HEARTBEAT_S = 5.0

#: `entities` (store.md): `kind` is one of person/object/place and `source` one
#: of head/body/fused. Every row this module writes is a person seen by the
#: head camera.
ENTITY_KIND = "person"
ENTITY_SOURCE = "head"

#: **The identity TF is the frame itself, and that is a statement about the
#: hardware, not a shortcut.** A bearing is only in a robot-relative frame if
#: something knows where the head was pointing when the frame was taken. Body
#: protocol v1 carries no gaze or head-pose frame (rules 12: "There is no gaze
#: frame in `docs/contracts/body-protocol-v1.md`"), the Pi's Coral tracker
#: moves the head closed-loop and does not report where it put it, and
#: `docs/contracts/proposals/gaze-frame-v2.md` is a proposal. So the only frame
#: this slice can honestly name a bearing in is the camera's own optical frame
#: at the instant of the frame -- which is what this string says, and it is
#: deliberately NOT `map`: `brain/src/brain/context/blocks.py:282-305`
#: (`_pose_phrase`) reads `x`/`y` as METRES IN THE MAP FRAME, so this module
#: writes **no `x`, `y` or `z` at all** and the block correctly renders no
#: position. `yaw` carries the bearing and `frame` says which frame it is in.
IDENTITY_TF = "head_camera"

#: TASK 38 PART E.2, AND IT IS THE OTHER HALF OF THE PARAGRAPH ABOVE. With a
#: head pose (contract 3.5, read back by `perception/body_pose.py`) a bearing
#: can be named in a frame that OUTLIVES the head's current position: camera
#: bearing plus head yaw is the angle the head must be driven to, measured from
#: the body, and that is the same space contract 4.10.1 calls the head frame.
#: It is still not `map` -- nothing here knows where the BODY is -- so `x`, `y`
#: and `z` stay unwritten exactly as above.
BODY_FRAME = "body"

#: WHY `entities.yaw` AND `entities.frame` ARE **NOT** MOVED INTO THAT FRAME BY
#: THIS PART, WHICH IS A DECISION AND NOT AN OVERSIGHT.
#:
#: `brain/console/perception_views.py:1190` spells `IDENTITY_TF = "head_camera"`
#: as its own literal and stamps it onto every `object_bearing` answer
#: (`:1512`, `:1518`, `:1549`, `:1691`) WITHOUT reading the row's `frame`
#: column. That route is the brain's half of `[LOOK:<ref>]` and it is live. So
#: moving the durable column into the body frame is a two-sided change: the
#: numbers would improve (a stored body-frame bearing is still true after the
#: head turns, which is the whole point of replacing the identity TF) and the
#: LABEL on the brain's answer would be wrong until the brain is restarted with
#: a reader that takes `frame` off the row. A restart is a publish (CLAUDE.md),
#: and the mirror hazard it names -- "a route committed but not restarted is
#: not live" -- is exactly the window this would open.
#:
#: So: the ROSTER carries the compensated bearing under its own keys, where a
#: consumer can find it and where nothing yet depends on the old one; the
#: durable `entities` row is untouched; and the remaining half is named here so
#: the next slice does not have to rediscover why it stopped at this line.
BODY_FRAME_BLOCKED_ON = (
    "brain/console/perception_views.py:1190 stamps head_camera onto every "
    "object_bearing answer without reading the row's frame column"
)

#: rules 1, "Lighting hysteresis" (`room_model.py:102`, `421`, `1207-1236`;
#: `presence.py:3050-3061`): "classes dim `< 0.30`, normal `< 0.65`, bright";
#: "class changes after 2 consecutive ticks"; "`scene.lighting_change` emitted
#: at most every 45 s" -- "kills the dim<->normal flicker spam". CARRY, all
#: four numbers.
LIGHT_DIM_MAX = 0.30
LIGHT_NORMAL_MAX = 0.65
LIGHT_STABLE_TICKS = 2
LIGHTING_EVENT_EVERY_S = 45.0
LIGHT_DIM, LIGHT_NORMAL, LIGHT_BRIGHT = "dim", "normal", "bright"

#: The stride the mean luma is taken on. Full-frame `.mean()` over 1920x1080x3
#: is 6.2 M elements and costs about 2 ms; every 8th pixel is 97 k elements,
#: costs under 0.1 ms (measured, `bench/31/gx10-1/tick-smoke-b3-room.log`) and
#: cannot move a class boundary that three sixteenths of the range wide. The
#: brief's condition -- "if it falls out cheaply from the decoded frame" -- is
#: met at this stride and would not be at stride 1.
LUMA_STRIDE = 8

#: rules 6, "Tri-state" -> `entities.confidence` (the port note is literally
#: "carry into `entities.confidence`"). `present` keeps the entity's own
#: persistence, which is 1.0 at every sighting (rules 1 + caveat 4) and so is
#: >= 0.867 for anything inside the 4 s in-view grace at `PERSON_TTL_S = 30`.
#: `uncertain` -- "confirmed within 600 s AND some unresolved track in frame"
#: -- gets this fixed value, chosen to sit BELOW the one threshold a consumer
#: in this repo actually applies to the column
#: (`brain/src/brain/context/blocks.py:277`: under 0.6 renders "unsure") and
#: WELL ABOVE zero, because section 6's whole sentence is "Consumers ... must
#: treat `uncertain` as not-absent".
UNCERTAIN_CONFIDENCE = 0.5

#: TASK 36 PART D.1: the ledger event that carries the redirect count, and how
#: often it may be written.
#:
#: WHY THE ROOM PUBLISHES THIS ITSELF. The brief asks for the count "on the
#: tick summary". `tick.PerceptionTick.summary_row`'s `stages` block is
#: `StageRing.summary()` -- p50/p95/max/mean/n per stage, nothing else -- and
#: no stage counter reaches a live row anywhere: `RoomStage.describe()` and
#: `PersonsStage.describe()` are read by `tick.py`'s
#: `PerceptionTick.stage_counters()`, which is inside
#: `_replay`. That is exactly how task 35 Part G's `wakes_withheld_labelled`
#: became a counter nobody can see (results 35 G.6: `SELECT COUNT(*) FROM
#: ledger WHERE source='perception' AND json LIKE '%wakes_withheld_labelled%'`
#: -> 0), and putting this counter in the same place would repeat it. Adding a
#: stage-counter seam to `summary_row` is the right long-term answer and is a
#: change to `tick.py`; until somebody makes it, the room writes its own row
#: through the ledger leg it already holds, on the tick summary's own 60 s
#: cadence, so the fix is readable from the rows.
#:
#: THE CADENCE IS A BOUND, NOT A STYLE. A person sitting in front of a retired
#: row redirects an `entities` write every heartbeat (5 s) plus one per room
#: event; one row per redirect would be the same unbounded traffic the
#: tombstone exists to stop. So: the FIRST redirect is reported at once -- a
#: restart that fixes this must show it in the first minute -- and after that
#: at most one row per window, carrying the window's count and the running
#: total.
#: A BARE NAME, NOT A `person.*` ONE, AND THAT IS DELIBERATE. `person.enter`,
#: `person.leave`, `person.reappear` and `person.identity_resolved` are rules
#: 7's room-event vocabulary and are read by exact name by
#: `brain/console/perception_views.py:118` and
#: `brain/mind_loop/presence.py:101,320`. A counter row is not a room event and
#: must not look like one; it sits beside `tick_summary` and `camera_fault`,
#: which are named the same way and for the same reason.
RETIRED_WRITE_EVENT = RETIRED_WRITE_SUMMARY
RETIRED_REPORT_EVERY_S = 60.0

#: How many distinct `retired key -> survivor` pairs one row names. The map is
#: the useful half of the row and it is bounded by the number of retired rows
#: this process has actually written to, which is small; the cap is here so a
#: table somebody repaired badly cannot put a thousand keys in a ledger row.
RETIRED_KEYS_IN_ROW = 20

#: A departure writes the row one last time at zero. `entities` is a keyed
#: table and the contract has no delete (`store.md`, "API": four calls), so
#: "absent" has to be said in the columns that exist: confidence 0.0 with the
#: `last_seen` of the last real sighting. A reader sorting by `last_seen`
#: (`brain/src/brain/context/assembly.py:195`) then ages it out on its own.
ABSENT_CONFIDENCE = 0.0


def _epoch_of(value: Any) -> float | None:
    """Seconds since the epoch from a row's ISO 8601 UTC stamp, or None."""
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = dt.datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.UTC)
    return parsed.timestamp()


def _iso(epoch_s: float) -> str:
    """UTC ISO 8601 with milliseconds -- `store.md`: "All timestamps are UTC
    ISO 8601 with milliseconds"."""
    return (
        dt.datetime.fromtimestamp(epoch_s, dt.UTC)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


# ======================================================================
# the bearing: the frame is the frame
# ======================================================================


def bearing_rad(centre_x: float, frame_w: float = DECODED_W) -> float:
    """Horizontal bearing of a pixel column, radians, +right, 0 = optical axis.

    The pinhole intrinsic `pixel_scale` already derived from the documented
    98 degree HFOV -- the same model the robot's own `look_at_image` uses
    (rules 12, "Head command": "K from 98 deg HFOV"):

        theta = atan((cx - W/2) / f_x),  f_x = (W/2) / tan(HFOV/2)

    It is a bearing **in the camera frame** (`IDENTITY_TF`), not a robot or map
    bearing, because nothing on this slice knows where the head was pointing.
    """
    if not frame_w or frame_w <= 0:
        frame_w = DECODED_W
    return math.atan((float(centre_x) - frame_w / 2.0) / focal_px(int(frame_w)))


# ======================================================================
# lighting (rules 1, last row)
# ======================================================================


def luma_class(mean_luma: float) -> str:
    """rules 1: dim `< 0.30`, normal `< 0.65`, bright. CARRY."""
    if mean_luma < LIGHT_DIM_MAX:
        return LIGHT_DIM
    if mean_luma < LIGHT_NORMAL_MAX:
        return LIGHT_NORMAL
    return LIGHT_BRIGHT


class Lighting:
    """The class, its two-tick hysteresis and the 45 s event floor.

    Only FRESH frames are observed: a frozen camera must not re-assert its one
    frame's brightness as new evidence (caveat 8), and a dark one has no frame
    to measure. A stale tick therefore neither confirms nor changes the class.
    """

    def __init__(self) -> None:
        self.mean: float | None = None
        self.klass: str | None = None
        self._candidate: str | None = None
        self._streak = 0
        self._last_event_at: float | None = None
        self.changes = 0
        self.events = 0

    def observe(self, mean_luma: float | None, now: float) -> tuple[str, str] | None:
        """(was, now) when the class changed AND the 45 s floor allows an event."""
        if mean_luma is None:
            return None
        self.mean = mean_luma
        seen = luma_class(mean_luma)
        if self.klass is None:               # first measurement: adopt, no event
            self.klass = self._candidate = seen
            self._streak = 0
            return None
        if seen == self.klass:
            self._candidate, self._streak = seen, 0
            return None
        if seen != self._candidate:
            self._candidate, self._streak = seen, 1
        else:
            self._streak += 1
        if self._streak < LIGHT_STABLE_TICKS:
            return None
        was, self.klass = self.klass, seen
        self._candidate, self._streak = seen, 0
        self.changes += 1
        if (self._last_event_at is not None
                and (now - self._last_event_at) < LIGHTING_EVENT_EVERY_S):
            return None                      # the class moved; the event is throttled
        self._last_event_at = now
        self.events += 1
        return was, seen

    def as_dict(self) -> dict[str, Any]:
        return {"class": self.klass,
                "mean": None if self.mean is None else round(self.mean, 4)}


def frame_luma(image: Any, stride: int = LUMA_STRIDE) -> float | None:
    """Mean luma of a decoded frame, 0..1, or None when there is no frame."""
    if image is None:
        return None
    try:
        return float(image[::stride, ::stride].mean()) / 255.0
    except Exception:  # noqa: BLE001 -- lighting is a class, never a gate
        log.debug("perception.room: luma failed", exc_info=True)
        return None


# ======================================================================
# the sinks
# ======================================================================


class StoreWriter(Protocol):
    """What this module needs of a store: `set` and `append`, as `store.md`
    names them. `tick.StoreSocketLedger` speaks both over the unix socket;
    `tick.LogLedger` is the fallback that keeps the loop running with no
    socket."""

    def set(self, table: str, key: str, value: dict, *, writer: str) -> None: ...
    def append(self, value: dict[str, Any], *, writer: str = ...) -> None: ...


class WakeSink(Protocol):
    """The seam the wake transport attaches to when the brain grows one."""

    def deliver(self, wake: dict[str, Any]) -> bool: ...


class LedgerWakeSink:
    """Records a wake as a `ledger` row and says, once, that nobody reads it.

    This is not delivery and does not pretend to be: `delivered` is False on
    every call, the tick's counters carry it, and the results file names the
    missing consumer. The row itself is legitimate and useful on its own --
    `ledger.source = "perception"` is "what the robot saw or heard about the
    room" (store.md), and `mind/vitals.py:170-182` reads the newest such row as
    perception's sampling clock.
    """

    def __init__(self, store: Any) -> None:
        self.store = store
        self.recorded = 0
        self._warned = False

    def deliver(self, wake: dict[str, Any]) -> bool:
        if not self._warned:
            self._warned = True
            log.warning(
                "perception.room: wake %r recorded to the ledger only -- this brain has "
                "no wake transport for another process (no HTTP wake route; the store "
                "socket carries get/set/append/query only; the mind's wakes are "
                "in-process engine.submit). See docs/results/31-*.md, Part B.3.",
                wake.get("kind"),
            )
        self.recorded += 1
        try:
            self.store.append({"event": "wake", "delivered": False,
                               "why_not": "no wake transport for a second process",
                               **wake}, writer=WRITER)
        except Exception:  # noqa: BLE001 -- a wake that cannot be recorded is not a crash
            log.exception("perception.room: wake row failed")
        return False


# ======================================================================
# the stage
# ======================================================================


@dataclass
class RoomCounters:
    ticks: int = 0
    state_writes: int = 0
    state_skipped: int = 0
    entity_writes: int = 0
    heartbeats: int = 0
    wakes: int = 0
    wakes_delivered: int = 0
    events: int = 0
    write_failures: int = 0
    #: TASK 36 PART D.1: writes that would have landed on a retired row and
    #: were sent to the survivor instead. Split because they are two different
    #: symptoms of one defect: results 35 W.8 counted eight `person.enter`
    #: ledger rows (`retired_events`) against an `entities` row whose
    #: `last_seen` kept advancing (`retired_entity_writes`).
    retired_entity_writes: int = 0
    retired_events: int = 0
    #: Departures on a retired key whose survivor was live this tick. See
    #: `_write_entities`: redirecting one would publish `ABSENT_CONFIDENCE`
    #: over a person who is in the room.
    retired_departures_dropped: int = 0
    #: TASK 113: departures of a track that lived and died on the `tr:<track_id>`
    #: rung, with no durable row to close. `entity_rows` refuses to persist such
    #: a row (:1012-1017, "a track id is not a who") and `_departed_rows` used to
    #: mint one anyway from its fallback, at the moment the person was gone for
    #: good -- 90 of them in the live table by 2026-09-28, none ever named, given
    #: a pid, merged or retired. Counted, not silent: B.3's mint guard makes a
    #: still face die on the rung, so this is the number that says how often.
    rung_departures_dropped: int = 0

    @property
    def retired_writes(self) -> int:
        return self.retired_entity_writes + self.retired_events


class RoomStage:
    """`state.room_now`, the `entities` rows and the wakes, once per tick.

    One `Stage`, named `room`, so the ring's stage table reads
    `fetch, decode, detect, identify, assign, update, room, publish` -- rules
    10's phase list with this slice's two seams in it.
    """

    name = "room"

    def __init__(
        self,
        persons: PersonsStage,
        *,
        faces: Any = None,
        store: Any = None,
        wakes: WakeSink | None = None,
        wall: Callable[[], float] = time.time,
        heartbeat_s: float = HEARTBEAT_S,
        writer: str = WRITER,
        entities: bool = True,
        gist: Any = None,
        objects: Any = None,
        pose: Any = None,
        sev: Any = None,
    ) -> None:
        self.persons = persons
        self.faces = faces
        self.store = store
        #: TASK 38 PART E.2. `body_pose.PoseReader`, or None. With one, every
        #: roster row carries the bearing THROUGH the head pose as well as the
        #: camera-frame one; without one, the compensated keys are all None and
        #: `frame` is `head_camera`, which is byte for byte what this stage
        #: published before this part. Optional, because a perception run
        #: against a body with no motion is the ordinary case and must not
        #: change shape.
        self.pose = pose
        #: BRIEF 639b: what the bearings this stage published were composed
        #: with, counted per `_head_pose` call (once per roster entry and once
        #: per entity-row pass).
        self.roster_poses_measured = 0
        self.roster_poses_sent = 0
        #: Task 31 Part D. Rules 9's first row: the render is a pure function
        #: and `load_scene_gist` is the PUBLISHER's disk I/O -- so the fold
        #: happens here, at publish, and never inside the gist worker. Both are
        #: optional: a tick with no Tier B and no object plan writes exactly the
        #: rows B.3 wrote, with these two keys absent.
        self.gist = gist
        self.objects = objects
        #: TASK 42 PART B. `sev.SevStage`, or None. The SEV detector's
        #: sustained state -- section 6's `sev_current_doing`, "rewritten every
        #: cycle that produced a DOING line" -- folded at publish for the same
        #: reason the gist is: rules 9's first row is that the render is a pure
        #: function and the I/O belongs to the publisher. The gist says what the
        #: room looks like; this says what is happening in it.
        self.sev = sev
        self.wakes = wakes if wakes is not None else (
            LedgerWakeSink(store) if store is not None else None
        )
        self._wall = wall
        self.heartbeat_s = heartbeat_s
        self.writer = writer
        self.write_entities = entities
        self.lighting = Lighting()
        self.counters = RoomCounters()
        self.last_payload: dict[str, Any] | None = None
        self.last_written_at: float | None = None      # monotonic
        self._signature: tuple | None = None
        self._frame_w: float = float(DECODED_W)
        self._last_present_ts: str | None = None
        self._entity_rows: dict[str, dict[str, Any]] = {}
        self._entity_written: dict[str, tuple] = {}
        #: (type, key, monotonic at) -> the ISO it was first stamped with. The
        #: room event queue is capped at `EVENT_QUEUE_CAP` and the row's window
        #: is 60 s, so this is bounded by the queue and is pruned with it.
        self._event_ts: dict[tuple[str, str, float], str] = {}
        #: TASK 36 PART D.1. `retired key -> survivor key` for the pairs this
        #: window redirected, the window's two counts, and when the last row
        #: was written (monotonic; None means "never", which is what makes the
        #: first redirect report at once rather than in a minute).
        self._redirected: dict[str, str] = {}
        self._redirected_entity_writes = 0
        self._redirected_events = 0
        self._redirect_reported_at: float | None = None

    # ---- 652d: a restart does not forget that he was just here ------

    def seed_last_present(self) -> dict[str, Any]:
        """BRIEF 652d: `last_present_ts` survives a restart.

        `_last_present_ts` starts None in every process, and
        `tools/restart_ordered.py` restarts perception with the brain, so a
        restart used to publish "nobody since I started" two minutes after he
        was in the picture, and the brain's grace (652a) counted that as an
        empty room. ONE read at start, before the first tick, off the frame
        loop: the store's `state.room_now` row (the last process's
        `last_present_ts`) and the newest person `entities` row's `last_seen`;
        the later of the two is the seed. A newer present frame replaces it
        as before. Never raises; returns what it did (`tick_started.room_seed`).
        """
        record: dict[str, Any] = {"seeded": None, "from": None, "error": None}
        store = self.store
        if store is None or self._last_present_ts is not None:
            return record
        if not (callable(getattr(store, "get", None))
                and callable(getattr(store, "query", None))):
            record["error"] = "the sink reads nothing (log only)"
            return record
        found: list[tuple[float, str, str]] = []
        try:
            row = store.get("state", ROOM_STATE_KEY)
            payload = row.get("json") if isinstance(row, Mapping) else None
            stamp = payload.get("last_present_ts") if isinstance(payload, Mapping) else None
            at = _epoch_of(stamp)
            if at is not None:
                found.append((at, "room_now", _iso(at)))
            rows = store.query("entities", where={"kind": ENTITY_KIND},
                               order="last_seen desc", limit=1)
            for entity in rows or ():
                at = _epoch_of(entity.get("last_seen") if isinstance(entity, Mapping)
                               else None)
                if at is not None:
                    found.append((at, "entities", _iso(at)))
        except Exception as exc:  # noqa: BLE001 -- an unread seed is no presence
            record["error"] = f"{type(exc).__name__}: {exc}"
            log.warning("perception.room: the last-present seed was not read: %s",
                        record["error"])
        now = self._wall()
        found = [f for f in found if f[0] <= now]
        if found:
            at, source, iso = max(found)
            self._last_present_ts = iso
            record.update(seeded=iso, **{"from": source})
        return record

    # ---- the stage ---------------------------------------------------

    def __call__(self, slot: FrameSlot) -> None:
        mono = self.persons.now
        wall = self._wall()
        self.counters.ticks += 1

        # The decoded frame's width, kept across stale ticks: the bearing is a
        # function of where the pixel is in the frame, and the last frame's
        # width is the right one for the last frame's bbox.
        wh = getattr(getattr(self.faces, "last", None), "frame_wh", None)
        if wh:
            self._frame_w = float(wh[0])

        # 1. lighting, from the frame already decoded and already copied to the
        #    host by `FaceStage.detect_stage`. Fresh ticks only (caveat 8).
        self._observe_lighting(mono)

        # 2. the payload, entirely from B.2's snapshot.
        snapshot = self.persons.snapshot(mono)
        payload = self.payload(slot, snapshot, mono=mono, wall=wall)

        # 3. write, when it changed or when the heartbeat is due.
        self._maybe_write(payload, mono=mono, wall=wall, snapshot=snapshot)

        # 4. the wakes B.2 decided. Drained every tick so `take_wakes()` is
        #    called once per decision, which is what makes "one wake per
        #    person" once.
        self._drain_wakes(wall)

        # 5. Task 36 Part D.1: the redirect count, into a row, on the tick
        #    summary's cadence. Last, because it reports what steps 3 and 4 did.
        self._maybe_report_redirects(mono)

    # ---- lighting ----------------------------------------------------

    def _observe_lighting(self, mono: float) -> None:
        frame = getattr(self.faces, "frame", None) if self.faces is not None else None
        changed = self.lighting.observe(frame_luma(frame), mono)
        if changed is None:
            return
        was, now_class = changed
        # rules 7: `scene.lighting_change` is one of the FOUR types ROOM.md
        # carries, so it goes into the same bounded queue the other three use
        # and inherits its cap and window (`people.PeopleModel.room_events`:
        # at most 5, within 60 s).
        event = Event(SCENE_LIGHTING_CHANGE, mono, key="scene",
                      detail={"was": was, "now": now_class,
                              "mean": self.lighting.as_dict()["mean"]})
        self.persons.people.events.append(event)
        self._ledger_event(event)

    # ---- the payload -------------------------------------------------

    def payload(self, slot: FrameSlot, snapshot: Mapping[str, Any], *,
                mono: float, wall: float) -> dict[str, Any]:
        """`state.room_now`, exactly the contract's keys plus this slice's.

        The contract's seven (`store.md`, `state.room_now`): `ts`, `camera_ok`,
        `people` (an **integer** -- `brain/src/brain/context/blocks.py:254-255`
        returns 0 for a list, so a roster in this key would read as an empty
        room), `unknowns`, `last_present_ts`, `gaze`, `names`. The rest are
        this module's additions; every reader in the brain and the mind takes
        the keys it knows and ignores the others.
        """
        # TASK 35 PART B.3: THE COUNT AND THE ROSTER COME FROM ONE PASS.
        # `people.PeopleModel.occupancy` walked `entities` once, inside
        # `snapshot()`, and put its answer here: the counts AND the set of
        # entity keys it counted. This function does not re-derive membership
        # -- it stamps each roster row's `in_view` from that set. Before this
        # part `names`, `unknowns`, `n_present` and every roster row asked
        # `entity.in_view(mono)` for themselves, and the published
        # `last_seen_age_s` was rounded to the millisecond while the count was
        # not, so a row whose true age was 4.0000-and-change seconds published
        # an age of 4.0 (in view) and was counted as gone. That is R3's
        # failure on `34-c3-enter-dwell-leave` tick 157, t 19.626 s:
        # `n_present` 1, roster 2. `gates.py:481` reads this number to decide
        # whether the robot is alone.
        names = list(snapshot.get("names") or [])
        unknowns = int(snapshot.get("unknowns") or 0)
        people = len(names)
        n_present = int(snapshot.get("n_present", people + unknowns))
        in_view_keys = snapshot.get("in_view")
        ts = _iso(wall)
        if n_present > 0:
            self._last_present_ts = ts

        roster = [self._person(entity, mono=mono, wall=wall,
                               in_view=(None if in_view_keys is None
                                        else entity.key in in_view_keys))
                  for entity in self.persons.people.entities.values()]
        roster.sort(key=lambda r: r["last_seen_age_s"])

        return {
            # -- the contract's own keys -------------------------------
            "ts": ts,
            "camera_ok": bool(slot.camera_ok),
            "people": people,
            "unknowns": unknowns,
            "last_present_ts": self._last_present_ts,
            "gaze": self._gaze(),
            "names": names,
            # -- rules 13's fourth field, and what the camera actually is
            "camera_dark_s": round(slot.dark_s, 3),
            "camera": slot.camera,
            "camera_frozen_s": round(slot.frozen_s, 3),
            "frame_age_s": (None if slot.age_s == float("inf")
                            else round(slot.age_s, 3)),
            "last_frame_ts": slot.frame.recv_ts if slot.frame is not None else None,
            # -- the room ---------------------------------------------
            "n_present": n_present,
            "identity_states": dict(snapshot.get("identity_states") or {}),
            "roster": roster,
            "roster_frame": IDENTITY_TF,
            "events": self._events(snapshot, mono=mono, wall=wall),
            "lighting": self.lighting.as_dict(),
            # -- Part D: folded at publish, both absent when their stage is not
            #    attached. `gist` is None past SCENE_GIST_MAX_AGE_S (rules 9).
            "gist": self._gist_fold(),
            "objects": self._objects(),
            ROOM_OBJECT_ALIASES: self._object_aliases(),
            ROOM_OBJECT_RELATIONS: self._object_relations(),
            "doing": self._sev_fold(),
            "writer": self.writer,
            # BRIEF 414 (2): the phantom candidates, `PersonsStage.snapshot`'s.
            "anon_suppressed": snapshot.get("anon_suppressed"),
        }

    def _gist_fold(self) -> dict[str, Any] | None:
        """rules 9, "Gist fold": the last GOOD gist, withheld past 180 s."""
        if self.gist is None:
            return None
        try:
            return self.gist.fold()
        except Exception:  # noqa: BLE001 -- a gist never costs the room row
            log.warning("perception.room: gist fold failed", exc_info=True)
            return None

    def _sev_fold(self) -> dict[str, Any] | None:
        """Task 42 Part B: the SEV detector's sustained state, or None.

        None both when the stage is not attached and when its last `DOING` is
        older than the detector's own liveness bound -- the same 75 s the
        silence fault uses, because a "currently doing" older than the number
        that says the producer is alive is not a current anything. A fold never
        costs the room row: `sev.SevStage.fold()` is a pure read, and a raise
        here would take out `state.room_now`, which is the row the brain reads
        to know whether it can see.
        """
        if self.sev is None:
            return None
        try:
            return self.sev.fold()
        except Exception:  # noqa: BLE001 -- a detector never costs the room row
            log.warning("perception.room: sev fold failed", exc_info=True)
            return None

    def _objects(self) -> list[dict[str, Any]]:
        """The admitted objects, for rules 9's Objects line. Bearings only --
        `IDENTITY_TF` again: there is no position to put here.

        TASK 111 D.1: the pose half moves with the entity row, or this fold and
        that row would be two readings of one object in two frames, and
        `_bearing_of` would be picking between them. The four keys are the
        roster entry's and the `entities` row's, spelled once.

        **TASK 151 STEP 3, AND IT IS THE SENTENCE ABOVE BEING KEPT.** The pose
        half moved with the entity row, so when `objects.py:entity_rows`
        stopped pairing the CURRENT pose with the LAST-SEEN bearing this fold
        had to stop too -- leaving it would have made exactly the two readings
        in two frames that paragraph forbids, with `_bearing_of` picking
        between them. All three pose values now come off the ENTITY, recorded
        at the sighting its bearing was taken at (`ObjectEntity.head_yaw_deg`,
        `head_pose_age_s`); `objects.py:entity_rows`' docstring carries the
        measurement and the rehydration argument.
        """
        if self.objects is None:
            return []
        try:
            out = []
            for e in sorted(self.objects.model.admitted(), key=lambda e: -e.persistence):
                body_yaw = (None if e.head_yaw_deg is None
                            else round(e.head_yaw_deg - math.degrees(e.bearing_rad), 2))
                out.append({
                    "key": e.key, "label": e.label,
                    "confidence": round(max(0.0, min(1.0, e.persistence)), 4),
                    "bearing_rad": round(e.bearing_rad, 4),
                    "bearing_deg": round(math.degrees(e.bearing_rad), 2),
                    "frame": IDENTITY_TF,
                    "yaw_deg": body_yaw,
                    "yaw_frame": IDENTITY_TF if body_yaw is None else BODY_FRAME,
                    "head_yaw_deg": (None if e.head_yaw_deg is None
                                     else round(e.head_yaw_deg, 2)),
                    "pose_age_s": e.head_pose_age_s,
                    # BRIEF 639c: `measured`, `sent` (marked) or None.
                    "pose_source": getattr(e, "head_pose_source", None),
                    # BRIEF 702b (a)(c): the thing's names, most sighted
                    # first, and whether it is a NEW THING.
                    ROOM_OBJECT_NAMES: [n for n, _ in sorted(
                        (getattr(e, "names", None) or {e.label: 0}).items(),
                        key=lambda kv: (-kv[1], kv[0]))],
                    ROOM_OBJECT_THING_NEW: self._thing_new(e),
                    # BRIEF 837: the frame's capture instant, which the pose
                    # above was read at and `pose_age_s` is against.
                    ROOM_OBJECT_FRAME_AT: (
                        None if getattr(e, "frame_at", None) is None
                        else _iso(e.frame_at)),
                    ROOM_OBJECT_FRAME_AT_SOURCE: getattr(e, "frame_at_source", None),
                })
            return out
        except Exception:  # noqa: BLE001
            log.warning("perception.room: object fold failed", exc_info=True)
            return []

    def _thing_new(self, entity: Any) -> bool:
        """BRIEF 702b (c): the objects stage's word, or the entity's own."""
        judge = getattr(self.objects, "thing_new", None)
        if callable(judge):
            return bool(judge(entity))
        return bool(getattr(entity, "thing_new", True))

    def _object_aliases(self) -> dict[str, str]:
        """BRIEF 702b (d): the one alias table, or {} with no objects stage."""
        table = getattr(self.objects, "label_aliases", None)
        if not callable(table):
            return {}
        try:
            return dict(table())
        except Exception:  # noqa: BLE001 -- a table never costs the room row
            log.warning("perception.room: object alias fold failed", exc_info=True)
            return {}

    def _object_relations(self) -> list[list[str]]:
        """BRIEF 702f revision (B)(i): the kind relations, or [] with no
        objects stage."""
        table = getattr(self.objects, "label_relations", None)
        if not callable(table):
            return []
        try:
            return [list(r) for r in table()]
        except Exception:  # noqa: BLE001 -- a relation never costs the room row
            log.warning("perception.room: object relation fold failed", exc_info=True)
            return []

    def _events(self, snapshot: Mapping[str, Any], *, mono: float,
                wall: float) -> list[dict[str, Any]]:
        """rules 7's list, straight from B.2 -- the four types, at most 5,
        within 60 s -- with each `at` in wall-clock ISO. The stamp cache is
        rebuilt to what is still in the window, so it cannot outgrow it."""
        seen: dict[tuple[str, str, float], str] = {}
        out = [self._event(e, mono=mono, wall=wall, seen=seen)
               for e in (snapshot.get("events") or [])]
        self._event_ts = seen
        return out

    def _event(self, event: Mapping[str, Any], *, mono: float, seen: dict,
               wall: float) -> dict[str, Any]:
        """One room event, with its `at` in the row's own clock.

        B.2 stamps events on the monotonic clock it ages on, which is the right
        clock for a model and a meaningless number in a store row. `at` becomes
        the same wall-clock ISO the row's `ts` uses, so a reader can compare
        the two; the raw reading is dropped rather than carried under a second
        name nobody would know which of to trust.

        **Stamped once and remembered.** The two clocks drift by microseconds
        between ticks, so re-deriving the ISO every tick would flip its last
        millisecond at random -- and the event list is part of the write
        signature, so that flicker would write `room_now` at the full 8 Hz for
        the whole sixty seconds an event stays in the window. An event happened
        at one instant and gets one timestamp.
        """
        out = dict(event)
        at = out.get("at")
        if isinstance(at, (int, float)):
            key = (str(out.get("type")), str(out.get("key")), float(at))
            stamped = self._event_ts.get(key) or _iso(wall - (mono - float(at)))
            seen[key] = stamped
            out["at"] = stamped
        return out

    def _gaze(self) -> dict[str, str]:
        """The floor gate's `identity -> ISO` map, and why it is empty here.

        `store.md` gives `gaze` as "`identity -> UTC ISO 8601` of that person's
        last gaze at the robot", and `brain/src/brain/turn/gates.py:496-521`
        reads it inside a 4 s window and weights it at `FLOOR_W_GAZE = 0.6`.
        **Caveat 15 says there are two incompatible definitions of "attentive"
        and this is the one we do not have**: `present_set.json.gaze` -- the
        map the floor gate was built against -- comes from the pose worker's
        `at_robot` (+-10 degrees, exit debounce 1.2 s), and the pose worker is
        off by default and is not on this slice at all. What we have is rules
        3's yaw-ratio flag, which caveat 5 records as flipping "multiple times
        per minute on a static person" and which ROOM.md omits on purpose.

        Promoting that flag into this key would change what the live floor gate
        decides, off a signal the rules file says is too noisy for the prompt
        -- and task 31 puts "any change to the brain's gates" out of scope. So
        the map stays empty, the yaw-ratio flag rides in `roster[].attentive`
        where a consumer can find it and decide, and the gate behaves exactly
        as it does today until a gaze frame exists.
        """
        return {}

    def _person(self, entity: Any, *, mono: float, wall: float,
                in_view: bool | None = None) -> dict[str, Any]:
        """One roster entry: the brief's four fields and what they cost.

        "the people (id or anonymous key, attention, last seen, bearing in the
        identity TF)".

        `in_view` is the tick's one occupancy pass speaking (task 35 Part B.3).
        None means no pass was handed down -- a direct call, or a snapshot from
        before this part -- and the entity is asked itself, which is what the
        whole roster used to do.
        """
        last_seen_wall = wall - (mono - entity.last_seen)
        bearing = None
        if getattr(entity, "bbox", None) is not None:
            x1, _, x2, _ = entity.bbox
            bearing = bearing_rad((x1 + x2) / 2.0, self._frame_w)
        head, head_age = self._head_pose(wall)
        head_source = None if head is None else getattr(head, "source", SOURCE_SENT)
        # TASK 38 PART E.2: the bearing THROUGH the head pose. `bearing_rad` is
        # positive RIGHT and contract 3.5's `yaw_deg` is positive LEFT, so the
        # body-frame angle is `head_yaw - bearing` -- the same subtraction, for
        # the same reason, as `gaze.head_frame_target`, and the two are
        # asserted equal on one input by
        # `tests/rules/test_perception_gaze.py::
        # test_the_roster_bearing_and_the_gaze_target_are_one_angle`. Two
        # spellings of one geometry is how an axis ends up mirrored in one
        # place and not the other.
        body_bearing = (
            None if (bearing is None or head is None)
            else head.yaw_deg - math.degrees(bearing)
        )
        return {
            "key": entity.key,                  # `id:<name>` | `anon:<pid>` | `tr:<id>`
            "identity": entity.identity,
            "pid": entity.pid,
            "status": entity.status,
            "attentive": bool(entity.attentive),
            "last_seen": _iso(last_seen_wall),
            # `age_s` IS the rounding, and the in-view rule is made on it --
            # see `people.PersonEntity.age_s`. Rounding here a second time
            # would be the fault all over again.
            "last_seen_age_s": entity.age_s(mono),
            "present_s": round(max(0.0, mono - entity.first_seen), 3),
            #: Task 35 Part B.3: THE ROW AND THE COUNT AGREE BECAUSE THEY ARE
            #: THE SAME PASS. A consumer may read this flag or re-derive it
            #: from `last_seen_age_s` against rules 1's 4.0 s grace; both give
            #: the same answer at every tick, which is what R3 asserts.
            "in_view": entity.in_view(mono) if in_view is None else bool(in_view),
            "entered": entity.entered,
            "confidence": round(entity.confidence, 4),
            "persistence": round(entity.persistence, 4),
            "bearing_rad": None if bearing is None else round(bearing, 4),
            "bearing_deg": None if bearing is None else round(math.degrees(bearing), 2),
            # `frame` is the frame `bearing_rad`/`bearing_deg` are in, and they
            # are the CAMERA's whether or not a pose was read. It stays
            # `head_camera` for ever; the compensated angle has its own keys
            # below and its own frame name, so no consumer's reading of an
            # existing key changes on the day a pose first arrives.
            "frame": IDENTITY_TF,
            # -- the pose half. All four are None with no pose, which is every
            #    run against a body that is not reporting.
            "yaw_deg": None if body_bearing is None else round(body_bearing, 2),
            "yaw_frame": IDENTITY_TF if body_bearing is None else BODY_FRAME,
            "head_yaw_deg": None if head is None else round(head.yaw_deg, 2),
            "pose_age_s": head_age,
            # BRIEF 639b: `measured`, `sent` (the fallback, marked) or None.
            "pose_source": head_source,
            # -- TASK 237: THE VOTE, ON THE SURFACE A READER ACTUALLY WATCHES.
            #
            # Three fields and at most ONE of the first two is ever non-null
            # on a given row, which is what makes them readable together:
            # `match_score` is the winning top-K mean, `match_best_below` is
            # the best mean that did NOT clear `gallery.MATCH_THRESHOLD`, and
            # a row with both null is a person whose track has not voted yet
            # (no embedding this visit) or whose gallery held nothing to
            # score. `match_below_gap` belongs to `match_best_below` and is
            # null for a one-label gallery -- null and 0.0 are different
            # readings and neither is written for the other.
            #
            # WHY THE ROSTER AND NOT ONLY A LEDGER ROW. Brief 237 states that
            # `match_score`/`match_gap` are published here today; they are
            # NOT. They exist only in `people._resolution_evidence`, the
            # detail of `person.identity_resolved`, an event that fires when
            # an identity RESOLVES -- so a night in which the vote never
            # resolved produced no row carrying a score anywhere, which is
            # precisely the night of results 231 (26 min 52 s as `anon:`).
            # A quantity published only by the event that means "it worked"
            # cannot describe the case where it did not.
            #
            # NO LOSING LABEL, NO LOSING KEY, NO LOSING PID. A near miss
            # against a named person is that person's name beside a
            # stranger's face; the loser is published as a score and a margin
            # and nothing else (brief 237 step 1, a privacy requirement). The
            # WINNER's `id:` key and name ride on `key`/`identity` as they
            # always have, and `confidence` beside them has been a per-person
            # cosine mean on this row since task 35, so `match_score` adds no
            # new category of data to it.
            "match_score": (None if entity.match_score is None
                            else round(entity.match_score, 4)),
            "match_best_below": (None if entity.match_best_below is None
                                 else round(entity.match_best_below, 4)),
            "match_below_gap": (None if entity.match_below_gap is None
                                else round(entity.match_below_gap, 4)),
        }

    def _head_pose(self, wall: float) -> tuple[Any, float | None]:
        """The pose to compensate with and how old it is. TASK 38 E.2; BRIEF
        639b. The pose is a `body_pose.FramePose`, whose `source` says what
        it came from.

        THE MEASURED HEAD, NOT THE SENT ONE (639b, after 639 fixed gaze). The
        camera sees from where the head IS, so a bearing composed with the pose
        the body was SENT is wrong by every degree the head failed to follow --
        with the head frozen on 11-25 the sent pose walked to 91.7 deg while the
        head stayed put, and every roster `yaw_deg` would have walked with it.
        `PoseReader.frame_pose` is the one place the measured pose is chosen
        (interpolated to `wall`, within `MEASURED_STALE_S`) and the one place
        the fallback to the SENT pose is made, so the roster and the gaze target
        cannot disagree about which pose there was; the fallback is MARKED with
        `pose_source` `sent` on the roster row and counted
        (`roster_poses_sent`).

        Returns `(None, None)` with no reader and with no pose fresh
        enough to be one (`PoseReader.latest`'s `POSE_STALE_S` judgement, made
        inside `frame_pose` for the fallback).

        `wall` is this tick's `time.time()` on gx10-1 and is the ONLY clock
        that may be differenced against the row's `received_at`; see
        `body_pose.py`'s module docstring for why, and window 2's p50 of
        -65.6 ms for what happens when a subtraction crosses hosts.
        """
        if self.pose is None:
            return None, None
        reader = getattr(self.pose, "frame_pose", None)
        if callable(reader):
            head = reader(wall)
        else:
            sent = self.pose.latest(now=wall)
            head = (None if sent is None else FramePose(
                yaw_deg=sent.yaw_deg, pitch_deg=sent.pitch_deg, source=SOURCE_SENT,
                age_s=sent.age_s(now=wall)))
        if head is None:
            return None, None
        if head.source == SOURCE_SENT:
            self.roster_poses_sent += 1
        else:
            self.roster_poses_measured += 1
        return head, round(head.age_s, 4)

    # ---- writing -----------------------------------------------------

    def _signature_of(self, payload: Mapping[str, Any]) -> tuple:
        """What counts as "changed".

        The brief is "every tick that changes it and at least every 5 s
        regardless", and the whole force of that sentence is in what "changes"
        means. A bearing and an age move on EVERY tick, so a signature over the
        whole payload would write at the full pull rate forever -- 8 store
        writes a second into the live brain, each one firing the markdown view
        hook (`brain/src/brain/context/views.py:508`, debounced at 0.5 s) for a
        room that nobody's decision depends on. So the signature is over what a
        consumer DECIDES on: blindness, occupancy, who, the tri-state, the
        events, the lighting class. Continuous quantities ride along on
        whatever write happens and are never the reason for one.
        """
        return (
            payload["camera_ok"], payload["camera"], payload["people"],
            payload["unknowns"], tuple(payload["names"]),
            tuple(sorted(payload["identity_states"].items())),
            tuple(sorted((p["key"], p["identity"], p["attentive"], p["entered"],
                          p["in_view"], p["status"]) for p in payload["roster"])),
            tuple((e.get("type"), e.get("at"), e.get("key"))
                  for e in payload["events"]),
            payload["lighting"]["class"],
            # Part D, and the same rule as the bearing above: the gist's own
            # `age_s` moves every tick and must never be a reason to write, so
            # the signature takes its `ts` -- which moves once per gist. The
            # object list takes keys and labels and NOT confidences, which
            # decay continuously; a new admitted object is a decision, a
            # persistence of 0.61 instead of 0.62 is not.
            ((payload["gist"] or {}).get("ts")),
            tuple((o["key"], o["label"], o.get(ROOM_OBJECT_THING_NEW))
                  for o in payload["objects"]),
            tuple(sorted((payload.get(ROOM_OBJECT_ALIASES) or {}).items())),
            tuple(tuple(r) for r in payload.get(ROOM_OBJECT_RELATIONS) or ()),
        )

    def _maybe_write(self, payload: dict[str, Any], *, mono: float, wall: float,
                     snapshot: Mapping[str, Any]) -> None:
        signature = self._signature_of(payload)
        due = (self.last_written_at is None
               or (mono - self.last_written_at) >= self.heartbeat_s)
        # TASK 237: THE EVENT DRAIN IS UNCONDITIONAL, AND IT WAS NOT.
        #
        # THE DEFECT, MEASURED. This loop sat BELOW the `return` four lines
        # down, so a tick's events reached the ledger only when the room
        # stage had also decided to write `state.room_now` -- a signature
        # change or the 5 s heartbeat. `PersonsStage.update_stage` REPLACES
        # `last_events` on every tick, so an event emitted on a skipped tick
        # was not deferred, it was DESTROYED.
        #
        # `_signature_of` is deliberately narrow -- "the signature is over
        # what a consumer DECIDES on: blindness, occupancy, who, the
        # tri-state, the events, the lighting class" -- and `payload["events"]`
        # is `_events()`, which filters to `ROOM_EVENT_TYPES`. Every event
        # that is an INSTRUMENT rather than a room event is therefore invisible
        # to the signature that decides whether its own row is written.
        #
        # A 140-tick fixture run with one dwelling person measured
        # `person.bank_append` EMITTED 2, LEDGERED 0 -- against `state_writes`
        # 9 and `state_skipped` 131. The three room-shaped events of the same
        # run (`person.enter`, `person.key_migrated`, `person.minted`) each
        # got through 1 of 1, because each happens on a tick that moves
        # occupancy or `who` and so writes anyway. That is exactly the trap
        # brief 237 warns about: a key nothing writes reads identically to a
        # key with a writer that never fires, and this one had a writer that
        # fired and a delivery path that threw it away.
        #
        # THE EVENTS ARE EDGES, so draining them always writes exactly the
        # edges and changes no rate: nothing here is emitted per tick.
        # `person.attentive_flip` is the busiest and is about 100 an hour of
        # presence. The five existing event types do get MORE rows after this
        # -- the ones that were being dropped -- which is the defect being
        # repaired and not a new cost.
        for event in self.persons.last_events:
            self._ledger_event(event)
        if signature == self._signature and not due:
            self.counters.state_skipped += 1
            self.last_payload = payload
            return
        if signature == self._signature:
            self.counters.heartbeats += 1
        self.last_payload = payload
        self._signature = signature
        self.last_written_at = mono
        self._write_state(payload)
        if self.write_entities:
            self._write_entities(snapshot, mono=mono, wall=wall)

    def _write_state(self, payload: dict[str, Any]) -> None:
        if self.store is None:
            return
        try:
            self.store.set("state", ROOM_STATE_KEY, {"json": payload}, writer=self.writer)
            self.counters.state_writes += 1
        except Exception:  # noqa: BLE001 -- a store hiccup costs a row, never the tick
            self.counters.write_failures += 1
            log.warning("perception.room: state.room_now write failed", exc_info=True)

    # ---- the entities rows -------------------------------------------

    def entity_rows(self, snapshot: Mapping[str, Any], *, mono: float,
                    wall: float) -> dict[str, dict[str, Any]]:
        """The `entities` rows for people, with section 6's tri-state in
        `confidence`.

        One row per person the model holds, keyed exactly as the room model
        keys them (rules 5: `id:<name>` else `anon:<pid>` else `tr:<track_id>`
        -- the 2026-07-11 phantom-flap fix, so one human is one row across
        track churn). Plus one row per identity the tri-state calls
        `uncertain` and that has no live entity: "confirmed within 600 s AND
        some unresolved track is in frame", which is a person the robot should
        not treat as gone. `x`/`y`/`z` are never written (see `IDENTITY_TF`).
        """
        states = dict(snapshot.get("identity_states") or {})
        rows: dict[str, dict[str, Any]] = {}
        #: TASK 113 B.2. The pose half, once per tick, for the same reason
        #: `objects.py:entity_rows` takes it once: `PoseReader.latest` is where
        #: the staleness judgement is made, and asking it per person would let
        #: two people in one frame disagree about whether there was a pose.
        head, head_age = self._head_pose(wall)
        for entity in self.persons.people.entities.values():
            # TASK 35 PART C: A ROW KEYED ON A TRACK ID IS NOT WRITTEN HERE,
            # AND PART C'S PRESENCE CORRECTION IS WHY THE QUESTION CAME UP.
            # Presence is now served on detections, so a person the embedder
            # has never been able to look at -- a face in profile, a picture
            # on a wall -- is admitted to the room model with no pid and is
            # therefore keyed `tr:<track_id>`, the bottom of rules 5's ladder.
            # That key is the one thing section 5 says outright must never be
            # persisted: "the face tracker churns hard (589 track births/day,
            # 77 % die `identifying`), so anything keyed on a track id starves
            # the moment a still person's bbox shifts". Such a row can never
            # be matched, merged, named or retired -- it is a tombstone the
            # minute it is written, and `entities` cannot delete one. On this
            # box the 3.0 s floor Part B.1 replaced had already left 64 of
            # them (`SELECT count(*) FROM entities WHERE key LIKE 'tr:%'`),
            # and a lower floor would make more.
            #
            # NOTHING IS LOST THAT THE CORRECTION EXISTS FOR. The person is
            # in `state.room_now` -- the roster row, `unknowns` and
            # `n_present` -- which is what `brain/turn/gates.py` reads to
            # decide whether the robot answers, and that is the whole of what
            # being counted present buys. `entities` is the durable WHO
            # table; a track id is not a who.
            if entity.identity is None and not entity.pid:
                continue
            last_seen_wall = wall - (mono - entity.last_seen)
            state = (states.get(entity.identity) if entity.identity else None)
            confidence = round(max(0.0, min(1.0, entity.persistence)), 4)
            if state == STATE_UNCERTAIN:
                confidence = UNCERTAIN_CONFIDENCE
            row = {
                "kind": ENTITY_KIND,
                "last_seen": _iso(last_seen_wall),
                "confidence": confidence,
                "source": ENTITY_SOURCE,
                "frame": IDENTITY_TF,
            }
            # THE `label` COLUMN IS WRITTEN ONLY WHEN THERE IS A NAME, AND THAT
            # IS TASK 32 PART B, NOT TIDINESS. It used to be unconditional
            # (`"label": entity.identity`, NULL for a stranger, "the brain falls
            # back to the key itself", `blocks.py`), and `Store.set` writes every
            # column it is given -- so this line wrote NULL over `anon:<pid>.label`
            # on every heartbeat. The enrolment tool's whole job is to put a name
            # on exactly that row (it is the row that owns the prototype bank, so
            # it is the row `gallery.load_gallery` joins), and the name survived
            # about five seconds. Perception proposes the face and never names it
            # -- it must not un-name it either.
            #
            # Nothing is lost: a row is keyed `anon:<pid>` PRECISELY BECAUSE it
            # has no identity (rules 5: `id:<name>` else `anon:<pid>`), so on an
            # anon key `entity.identity` is always None and this column was only
            # ever writing NULL over NULL -- except in the one case that matters.
            # A row that has a name is keyed `id:<name>` and takes the branch.
            if entity.identity:
                row["label"] = entity.identity
            if getattr(entity, "bbox", None) is not None:
                x1, _, x2, _ = entity.bbox
                bearing = bearing_rad((x1 + x2) / 2.0, self._frame_w)
                row["yaw"] = round(bearing, 4)
                # TASK 113 B.2: THE FOUR POSE COLUMNS ON A PERSON ROW, exactly
                # as task 111 D.1 put them on an object row and as the ROSTER
                # entry has carried them since task 38 E.2. A person row and an
                # object row are read by one function (`_bearing_of`), so one
                # of them carrying the compensated angle and the other not is
                # how a reader ends up compensating one and not the other.
                #
                # WHY THIS MATTERS BEYOND TIDINESS (task 113): the guard's
                # fallback signal is an angle that is stable in the WORLD, and
                # a camera pan cannot fake one. The image-frame bearing can be
                # moved by the robot's own head; `body_yaw_deg` cannot.
                #
                # They are written WITH `yaw` and never without it. `Store.set`
                # writes only the columns it is given, so a column not named is
                # a column not cleared -- and a `body_yaw_deg` left behind from
                # a tick that had a bbox, beside a `yaw` from the same tick, is
                # at least internally consistent. Splitting them would leave two
                # angles from two different moments on one row.
                body_yaw = (None if head is None
                            else round(head.yaw_deg - math.degrees(bearing), 2))
                row["body_yaw_deg"] = body_yaw
                row["yaw_frame"] = IDENTITY_TF if body_yaw is None else BODY_FRAME
                row["head_yaw_deg"] = None if head is None else round(head.yaw_deg, 2)
                row["pose_age_s"] = None if head is None else head_age
            rows[entity.key] = row
        # the lingering identities: present in nobody's frame, not absent
        live = {e.identity for e in self.persons.people.entities.values() if e.identity}
        for name, state in states.items():
            if state != STATE_UNCERTAIN or name in live:
                continue
            last = self.persons.people.identity_last_seen.get(name)
            if last is None or (mono - last) > IDENTITY_LINGER_S:
                continue
            rows[f"id:{name}"] = {
                "kind": ENTITY_KIND, "label": name,
                "last_seen": _iso(wall - (mono - last)),
                "confidence": UNCERTAIN_CONFIDENCE,
                "source": ENTITY_SOURCE, "frame": IDENTITY_TF,
            }
        return rows

    def _write_entities(self, snapshot: Mapping[str, Any], *, mono: float,
                        wall: float) -> None:
        rows = self.entity_rows(snapshot, mono=mono, wall=wall)
        departed = self._departed_rows()
        # TASK 36 PART D.1, THE ONE PLACE THE REDIRECT COULD MAKE THINGS WORSE.
        # A departure writes `ABSENT_CONFIDENCE` one last time (see the
        # constant). Redirected, a departure on a RETIRED key would write that
        # zero over the SURVIVOR's row -- and if the survivor is in the frame
        # right now, perception would publish "Ryan left" while Ryan is
        # sitting there. That can happen with two live tracks, which is
        # precisely the state a retired row exists in. So a departure whose
        # survivor is among this tick's live rows is dropped: the retired
        # row's own closure is already meaningless (nothing reads it), and the
        # survivor's live row is the truth.
        live_targets = {self._canonical(key) for key in rows}
        for key, row in {**rows, **departed}.items():
            if key in departed and key not in rows:
                target = self._canonical(key)
                if target != key and target in live_targets:
                    self.counters.retired_departures_dropped += 1
                    continue
            mark = (row.get("label"), row.get("confidence"), row.get("last_seen"))
            if self._entity_written.get(key) == mark and key not in departed:
                continue
            self._entity_written[key] = mark
            self._set_entity(key, row)
        self._entity_rows = rows
        for key in departed:
            self._entity_rows.pop(key, None)
            self._entity_written.pop(key, None)

    def _departed_rows(self) -> dict[str, dict[str, Any]]:
        """`person.leave` -> one last row at `ABSENT_CONFIDENCE`."""
        out: dict[str, dict[str, Any]] = {}
        for event in self.persons.last_events:
            if event.type != PERSON_LEAVE:
                continue
            existing = self._entity_rows.get(event.key)
            # TASK 113: THE LIVE GUARD, APPLIED TO THE DEPARTURE TOO.
            # `entity_rows` skips a row with no identity and no pid (:1012-1017)
            # because it would be keyed `tr:<track_id>` and "a track id is not a
            # who" -- unmatchable, unmergeable, unnameable, unretirable, and
            # undeletable once written. This path built one from `fallback`
            # anyway, so the guard held for every live tick of a visit and gave
            # way on the last one. A row that does not exist needs no closing;
            # presence was already served from `state.room_now`, which is what
            # `brain/turn/gates.py` reads.
            #
            # A rung row that ALREADY exists is still closed below -- nothing
            # here can unwrite the 90 already in the table, and leaving them at
            # their last live confidence would say "present" for ever.
            if existing is None and not event.identity and not event.pid:
                self.counters.rung_departures_dropped += 1
                continue
            fallback = {"kind": ENTITY_KIND, "source": ENTITY_SOURCE,
                        "frame": IDENTITY_TF}
            if event.identity:
                fallback["label"] = event.identity   # same rule as `entity_rows`
            row = dict(existing or fallback)
            row["confidence"] = ABSENT_CONFIDENCE
            out[event.key] = row
        return out

    # ---- the tombstone, on the write path --------------------------------

    def _canonical(self, key: str) -> str:
        """TASK 36 PART D.1: the row this write belongs on.

        `entities.merged_into` is the retirement pointer (migration 0015, task
        35 Part C). `gallery.Gallery.canonical_key` follows it, out of the
        `entities` query `load_gallery` already runs -- so this costs the tick
        a dict lookup and no store call, and it is refreshed on the same 60 s
        `FaceStage.reload_gallery` pass as the names. A box with no gallery (a
        replay, no store socket) resolves every key to itself, which is the
        pre-D.1 behaviour and the only honest answer without the table.

        FRESHNESS, STATED RATHER THAN ASSUMED: a retirement written by the
        enrolment tool is invisible here for up to `CONSOLIDATE_EVERY_S` (60 s)
        after it is written. That is the same staleness `Gallery.pid_for`
        already has and the same window the merge in `people.PersonsStage`
        runs on; W.8's eight rows spanned twenty-eight minutes.
        """
        gallery = getattr(self.faces, "gallery", None)
        resolve = getattr(gallery, "canonical_key", None)
        if not callable(resolve):
            return key
        try:
            return str(resolve(key) or key)
        except Exception:  # noqa: BLE001 -- a broken gallery costs the redirect, not the row
            log.warning("perception.room: canonical_key(%s) raised", key, exc_info=True)
            return key

    def _redirect(self, key: str) -> str:
        target = self._canonical(key)
        if target != key:
            self._redirected[key] = target
        return target

    def _maybe_report_redirects(self, mono: float) -> None:
        """One ledger row per window in which something was redirected.

        See `RETIRED_WRITE_EVENT`: this exists because no stage counter in this
        process reaches a live row, and a counter nobody can see is the defect
        results 35 G.6 recorded rather than a fix.
        """
        if not (self._redirected_entity_writes or self._redirected_events):
            return
        if (self._redirect_reported_at is not None
                and (mono - self._redirect_reported_at) < RETIRED_REPORT_EVERY_S):
            return
        window_s = (None if self._redirect_reported_at is None
                    else round(mono - self._redirect_reported_at, 3))
        row = {
            "event": RETIRED_WRITE_EVENT,
            "at": _iso(self._wall()),
            "window_s": window_s,
            "entity_writes": self._redirected_entity_writes,
            "events": self._redirected_events,
            "total": self.counters.retired_writes,
            "keys": dict(sorted(self._redirected.items())[:RETIRED_KEYS_IN_ROW]),
            "keys_total": len(self._redirected),
            "writer": self.writer,
        }
        self._redirect_reported_at = mono
        self._redirected_entity_writes = 0
        self._redirected_events = 0
        self._redirected = {}
        if self.store is None:
            return
        try:
            self.store.append(row, writer=self.writer)
        except Exception:  # noqa: BLE001 -- a counter row never costs a tick
            log.warning("perception.room: %s row failed", RETIRED_WRITE_EVENT,
                        exc_info=True)

    def _set_entity(self, key: str, row: dict[str, Any]) -> None:
        if self.store is None:
            return
        # TASK 36 PART D.1: RESOLVE THE TOMBSTONE FIRST. Results 35 W.8:
        # `entities.anon:450ed9.last_seen` went on advancing for twenty-eight
        # minutes after the repair set its `merged_into` to `id:Ryan`, because
        # a track is born at the anonymous key and migrates, and nothing here
        # asked. This is the one place every `entities` write in this module
        # passes through, which is why it is the place that asks.
        target = self._redirect(key)
        if target != key:
            self.counters.retired_entity_writes += 1
            self._redirected_entity_writes += 1
            key = target
        try:
            self.store.set("entities", key, row, writer=self.writer)
            self.counters.entity_writes += 1
        except Exception:  # noqa: BLE001
            self.counters.write_failures += 1
            log.warning("perception.room: entities[%s] write failed", key, exc_info=True)

    # ---- the events and the wakes ------------------------------------

    def _ledger_event(self, event: Event) -> None:
        """rules 7's port note: "carry the names as the ledger `perception`
        vocabulary". One row per emitted event, source `perception`."""
        self.counters.events += 1
        if self.store is None:
            return
        row = {"event": event.type, "at": _iso(self._wall()),
               **{k: v for k, v in event.as_dict().items()
                  if k not in ("type", "at")}}
        # TASK 36 PART D.1, the eight rows themselves. `SELECT ts FROM ledger
        # WHERE source='perception' AND json_extract(json,'$.event')=
        # 'person.enter' AND json_extract(json,'$.key')='anon:450ed9'` gave
        # eight rows between 20:52:21.067Z and 21:20:18.185Z against a retired
        # row. The row now names the survivor, and keeps `retired_from` so the
        # redirect is auditable from the row rather than only from a counter.
        key = row.get("key")
        if isinstance(key, str) and key:
            target = self._redirect(key)
            if target != key:
                self.counters.retired_events += 1
                self._redirected_events += 1
                row["key"] = target
                row["retired_from"] = key
        try:
            self.store.append(row, writer=self.writer)
        except Exception:  # noqa: BLE001
            log.warning("perception.room: event row failed", exc_info=True)

    def _drain_wakes(self, wall: float) -> None:
        for wake in self.persons.take_wakes():
            self.counters.wakes += 1
            # TASK 358: a wake held for the identity grace carries `held_s`,
            # and its `at_ts` is the ENTRY's wall instant, not the write's.
            held_s = wake.get("held_s")
            at_wall = wall - float(held_s) if isinstance(held_s, (int, float)) else wall
            row = {**wake, "at_ts": _iso(at_wall)}
            if self.wakes is None:
                log.warning("perception.room: wake %r dropped, no sink", row.get("kind"))
                continue
            if self.wakes.deliver(row):
                self.counters.wakes_delivered += 1

    # ---- what a run records ------------------------------------------

    def describe(self) -> dict[str, Any]:
        return {
            "writer": self.writer,
            "state_key": ROOM_STATE_KEY,
            "heartbeat_s": self.heartbeat_s,
            "identity_tf": IDENTITY_TF,
            "hfov_deg": HFOV_DEG,
            "ts_clock": "wall (the tick's), never the frame clock -- see the "
                        "module docstring",
            "wake_transport": type(self.wakes).__name__ if self.wakes else None,
            "lighting": {"dim_max": LIGHT_DIM_MAX, "normal_max": LIGHT_NORMAL_MAX,
                         "stable_ticks": LIGHT_STABLE_TICKS,
                         "event_every_s": LIGHTING_EVENT_EVERY_S,
                         "luma_stride": LUMA_STRIDE},
            "counters": {**self.counters.__dict__,
                         "retired_writes": self.counters.retired_writes,
                         # BRIEF 639b: the pose the bearings were composed with.
                         "roster_poses_measured": self.roster_poses_measured,
                         "roster_poses_sent": self.roster_poses_sent},
            "retired_write_event": RETIRED_WRITE_EVENT,
        }

    def stages(self) -> list[Any]:
        return [self]


__all__ = [
    "ABSENT_CONFIDENCE", "ENTITY_KIND", "ENTITY_SOURCE", "HEARTBEAT_S",
    "IDENTITY_TF", "LIGHTING_EVENT_EVERY_S", "LIGHT_BRIGHT",
    "RETIRED_KEYS_IN_ROW", "RETIRED_REPORT_EVERY_S", "RETIRED_WRITE_EVENT",
    "LIGHT_DIM", "LIGHT_DIM_MAX", "LIGHT_NORMAL", "LIGHT_NORMAL_MAX",
    "LIGHT_STABLE_TICKS", "LUMA_STRIDE", "ROOM_STATE_KEY",
    "UNCERTAIN_CONFIDENCE", "WRITER", "LedgerWakeSink", "Lighting",
    "RoomCounters", "RoomStage", "StoreWriter", "WakeSink", "bearing_rad",
    "frame_luma", "luma_class",
]
