"""The person half of the room model, and the two tick stages that drive it.
Task 31 Part B.2, against `docs/rules/perception.md` sections 1, 5, 6 and 7.

WHAT THIS IS AND IS NOT. This is the in-memory model: which people the room
holds, when one entered, when one left, who is lingering, and which wakes are
due. **It writes nothing.** `state.room_now`, the `entities` rows, the render
and the wake transport are Part B.3 and B.4; this module hands them a snapshot
and a list of decisions, which is the split section 9 asks for ("`render(...)`
is pure ... disk I/O only in the publisher").

THREE RULES FROM THREE SECTIONS MEET HERE AND THE ORDER MATTERS.

  1. `persistence` (section 1, and **caveat 4** -- see `persistence.py`'s
     docstring for the brief-versus-rules conflict and its resolution): a
     person is SET to 1.0 on every sighting, decays over `PERSON_TTL_S`, and
     leaves at `age > TTL and persistence < 0.05` with **no viewpoint
     condition**.
  2. `track` (section 2) decides what a face IS -- identifying, unknown-stable
     or known -- and never lets the room model see a half-formed identity.
  3. `persons` (section 5) decides WHO it is across track churn, and the room
     model keys entities on its answer: "`id:<name>` else `anon:<pid>` else
     `tr:<track_id>`; token churn on one live track migrates the entity", the
     2026-07-11 phantom-flap fix for "the 7-rows-for-1-human / 8-enter flood".

THE CLOCK DOES NOT FREEZE, AND THAT IS DELIBERATE. rules 13, "Freshness
stamps": "`snapshot()["now"]` is the **frame** clock and **freezes when the
camera dies**". That is caveat 8's fault wearing a third hat -- a frozen clock
ages nobody out. Here the clock is injected and defaults to `time.monotonic`,
so a dark camera, a frozen camera and an empty room all age people out at the
same rate. Part B.3 stamps the row with a wall-clock ISO `ts`, which is what
the store contract and `brain.turn.gates` measure freshness from.
"""

from __future__ import annotations

import contextlib
import datetime as _dt
import logging
import math
import os
import time
from collections import deque
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any

from .persistence import (
    IN_VIEW_GRACE_S,
    PERSON_TTL_S,
    decay,
    person_should_leave,
    sight_person,
)
from .persons import (
    MINT_FRAMES,
    MINT_WINDOW_S,
    AnonLedger,
    Observation,
    Wake,
)
from .row_keys import (
    ATTENTIVE_FLIP_ATTENTIVE,
    ATTENTIVE_FLIP_PRIOR_S,
    ATTENTIVE_FLIP_PRIOR_YAW_MEDIAN,
    ATTENTIVE_FLIP_PRIOR_YAW_N,
    ATTENTIVE_FLIP_SCHEMA,
    ATTENTIVE_FLIP_VERSION,
    ATTENTIVE_FLIP_YAW_MEDIAN,
    BANK_APPEND_MERGED_RESOLVER,
    BANK_APPEND_MERGED_RUNG,
    BANK_APPEND_RUNG,
    BANK_APPEND_TRACK_STATUS,
    BANK_RESOLVER_GALLERY,
    IDENTITY_EDGE_DIRECTION,
    IDENTITY_EDGE_LOST_TO_NAMED,
    IDENTITY_EDGE_NAMED_TO_LOST,
    IDENTITY_EDGE_STATUS,
    IDENTITY_EDGE_TRACK_ID,
    IDENTITY_EDGE_WAS_STATUS,
    MATCH_BELOW_GAP,
    MATCH_BEST_BELOW,
    MATCH_SCORE,
    MIGRATION_DOWN,
    MIGRATION_LATERAL,
    MIGRATION_UNKNOWN,
    MIGRATION_UP,
    PERSON_ATTENTIVE_FLIP,
    PERSON_BANK_APPEND,
    PERSON_IDENTITY_EDGE,
    PERSON_MIGRATION_DIRECTION,
    PERSON_MIGRATION_TO_KEY,
    YAW_DIST_BUCKET_KEYS,
    YAW_DIST_N,
)
from .track import (
    ATTENTION_MIN_SAMPLES,
    IDENTITY_LINGER_S,
    STATUS_KNOWN,
    STATUS_UNCERTAIN,
    STATUS_UNKNOWN_STABLE,
    YAW_BUCKET_NAMES,
    NoCameraMotion,
    Track,
    TrackManager,
    YawTally,
    iou,
)

log = logging.getLogger(__name__)

# ======================================================================
# section 5's enter/leave hysteresis, section 6's linger, section 7's events
# ======================================================================

# TASK 35 PART B.1 DELETED A NUMBER HERE AND PUT A CITATION IN ITS PLACE, AND
# THAT IS THE WHOLE OF THE PART. What stood here was
#
#     PERSON_ENTER_STABLE_S = 3.0
#
# from rules 5, "Enter/leave hysteresis" (`room_model.py:109-117`, `628-633`,
# `648-669`, `1360-1367`, `1380-1385`): an unknown enter held `3.0 s`, for a
# real incident -- "a 2s face-lock wobble emitted a full
# `person.leave`+`person.enter` pair into ROOM.md and the inner-voice brief"
# (`7215701`, 2026-06-09).
#
# THREE FLOORS EXISTED AND DISAGREED (results 34, the 07:17Z-07:37Z phantoms:
# eleven anonymous persons minted in a room Ryan had left, eight of them alive
# 42.1-42.3 s, all at image bearings 21-46 degrees):
#
#     the anon ledger mints a pid   8 consistent hits within 5.0 s
#     the tracker admits to entities  3.0 s of ANY track, embedded or not
#     a pid is banked                 nothing beyond the mint
#
# The 3.0 s hold is what let a face seen in one glance take
# `PERSON_TTL_S` + `PERSON_LEAVE_HOLD_S` = 42 s to die with a full
# `person.enter`/`person.leave` pair around it, and it admitted tracks the
# ledger had never once been able to embed.
#
# SO THE ADMISSION FLOOR IS THE MINT FLOOR, BY REFERENCE:
# `persons.MINT_FRAMES` consistent observations within `persons.MINT_WINDOW_S`,
# named ONCE, in `persons.py`, where the embedding half of that evidence is
# gathered. Nothing in this module owns a second number that has to be kept
# equal to it -- not even an alias, because an alias is a second name to keep
# true. `_maybe_enter` has no separate hold left to run: the evidence IS the
# hold. A `known` track is admitted as before -- section 2's strict entry
# (2.0 s of 70 %-agreeing votes at mean cosine >= 0.40) is a longer and
# stricter hold than either of these.
#
# TASK 35 PART C CORRECTED WHICH EVIDENCE THAT FLOOR IS COUNTED OVER, AND THE
# CORRECTION IS THE PART OF THIS COMMENT THAT MATTERS MOST. Part B.1 counted
# the LEDGER's evidence for both questions -- it admitted a track only once
# `track.pid_minted` said the ledger had minted a pid from eight EMBEDDINGS --
# and a pid needs an embedding, so a person whose face never cleared rules 4's
# `MAX_YAW_RATIO` 0.7 (a person in profile, turned towards a screen, talking to
# somebody else) was never admitted and never counted for as long as they stood
# there. `gates.py:476-478` turns an uncounted room into silence, while its own
# `n_present_from` returns 1 when perception is blind -- the gate already
# chooses to answer rather than go quiet, and Part B.1 had put the floor on the
# other side of that choice. So:
#
#     PRESENCE  is counted over DETECTIONS  -- `Track.seen_at`, eight of them
#               inside five seconds on one track, counted in `admitted`
#     IDENTITY  is counted over EMBEDDINGS  -- `AnonLedger._assign_one`, eight
#               of them clustering above `ANON_THETA_PRE` inside five seconds,
#               which mints the pid
#
# One constant, two counters, two questions. `track.pid_minted` is still set in
# `PersonsStage` and still attests to the identity side; it no longer gates
# presence, and nothing else reads it as a gate. See `PeopleModel.admitted` for
# what this buys, what it costs, and why the cost is taken on this side.
#
# `MINT_FRAMES` and `MINT_WINDOW_S` are imported above for `admitted`, for the
# citations in this module's docstrings and for `describe()`; the constants
# themselves are never re-defined here.

#: rules 5, same row: a leave is held `12.0 s` and **cancelled by a re-enter**.
#: CARRY. This is the hold that makes `PERSON_TTL_S`'s re-derivation safe: the
#: 30 s TTL declares the departure at the moment the tracker's 30 s graveyard
#: stops covering the absence, and these 12 s are the grace on top, revoked the
#: instant the person is seen again.
PERSON_LEAVE_HOLD_S = 12.0

#: rules 5, same row: a same-pid re-enter within `600 s` becomes
#: `person.reappear` rather than a second `person.enter`. CARRY. Caveat 14
#: notes the value "Reuses the ~600s identity-linger horizon", which is
#: `IDENTITY_LINGER_S` below -- so it is written as that, not as a literal.
PERSON_ENTER_REFRACTORY_S = 600.0

#: rules 6, "`IDENTITY_LINGER_S`" (`presence.py:328`): `600.0` s, because
#: "absence-of-evidence is not evidence-of-absence (the 'miss Ryan while
#: looking at him' fix)". CARRY.
#:
#: TASK 36 PART H.1 MOVED THE DEFINITION TO `track.py` AND RE-EXPORTS IT HERE,
#: SO THERE IS STILL EXACTLY ONE. `track.Track.in_identity_linger` is now its
#: first reader and `track.py` cannot import this module (this module imports
#: that one), so the choice was one constant in the lower file or two `600.0`s
#: in two files -- and CLAUDE.md's rule is that a reader and a writer share the
#: key as one constant, never as two strings. `people.IDENTITY_LINGER_S` is the
#: same object it always was: `room.py` and four test files import it from here
#: and did not change. It stays in `__all__` for the same reason.

#: rules 7, "`arrival:<name>`" (`presence.py:101`, `2073-2084`): a known name's
#: absent->present transition wakes the robot **only if last seen `>= 300 s`
#: ago** -- "Greet a known person who reappears after this much absence".
#: CARRY.
REGREET_AFTER_SECONDS = 300.0

#: TASK 358: THE IDENTITY GRACE ON AN UNNAMED ARRIVAL. On 2026-10-31 at
#: 22:53Z and 2026-11-01 at 01:15Z the live store held `arrival:anon:450ed9`
#: and then `arrival:Ryan` for the SAME pid, 3.9 s and 1.9 s apart: the pid is
#: minted about a second before the gallery's strict entry names him, so one
#: entry was two wakes and the first was refused by the brain as an unknown
#: kind. An arrival whose subject is not yet a name is therefore HELD for this
#: long rather than written (`PeopleModel._resolve_held_arrivals`):
#:
#:   * NAMED inside the grace -> the held row is dropped and the named rule
#:     (`arrival:<name>`, its 300 s clause and the reappear branch) decides,
#:     with the ENTRY's own instant on the row (`at`, `away_s`, `observed_s`
#:     taken then; `held_s` says how long it waited, and `room.py` stamps
#:     `at_ts` back to the entry by it);
#:   * LAPSED unnamed and still in view -> ONE `arrival:anon:<pid>`, written
#:     when the grace ends, carrying the entry's instant the same way;
#:   * GONE (the row left, merged away, or out of view past rules 1's 4 s
#:     in-view grace before the lapse) -> NO wake: nobody is there to wake for.
#:
#: 5 s is the observed 3.9 s gap with room. `PERCEPTION_ARRIVAL_ID_GRACE_S`
#: overrides it; a value that is not a finite number >= 0 falls back to the
#: default with ONE warning. 0 is legal and reproduces the pre-358 timing
#: (the hold resolves on the tick it was taken).
ARRIVAL_ID_GRACE_ENV = "PERCEPTION_ARRIVAL_ID_GRACE_S"
ARRIVAL_ID_GRACE_S_DEFAULT = 5.0


def arrival_id_grace_s(env: Any = None) -> float:
    """The identity grace, from the environment (task 358)."""
    env = os.environ if env is None else env
    raw = env.get(ARRIVAL_ID_GRACE_ENV)
    if raw is None or str(raw).strip() == "":
        return ARRIVAL_ID_GRACE_S_DEFAULT
    try:
        value = float(str(raw).strip())
    except ValueError:
        value = float("nan")
    if not math.isfinite(value) or value < 0:
        log.warning("perception.people: %s=%r is not a number of seconds >= 0; "
                    "using the default %.1f s", ARRIVAL_ID_GRACE_ENV, raw,
                    ARRIVAL_ID_GRACE_S_DEFAULT)
        return ARRIVAL_ID_GRACE_S_DEFAULT
    return value


#: rules 7, "Event queue cap" (`room_model.py:1387-1391`): 500, drop oldest,
#: "a stalled consumer can't grow this unbounded". CARRY.
EVENT_QUEUE_CAP = 500

#: rules 7, "The four event types in ROOM.md" (`room_renderer.py:47`,
#: `52-55`): at most 5, within a 60 s window. CARRY the set; the rendering is
#: Part B.4's. `scene.lighting_change`'s producer is Part B.3's `room.Lighting`,
#: which appends into this same queue so the four types share one cap and one
#: window.
ROOM_EVENT_TYPES = (
    "person.enter", "person.leave", "person.identity_resolved",
    "scene.lighting_change",
)
ROOM_EVENT_WINDOW_S = 60.0
ROOM_EVENT_MAX = 5

#: TASK 35 PART B.3. The number of decimal places a published age is quoted to,
#: and therefore the precision the in-view decision is made at. See
#: `PersonEntity.age_s` -- this is not a formatting choice, it is the fix.
AGE_PRECISION = 3

#: rules 6, "Tri-state" (`presence.py:1688-1706`): `present` = a live known
#: track; `uncertain` = confirmed within 600 s **and** some unresolved track is
#: in frame; absent is omitted. "Consumers ... must treat `uncertain` as
#: not-absent". CARRY -- into `entities.confidence`, per the port note.
STATE_PRESENT = "present"
#: TASK 36 PART H.1: ONE STRING, TWO VOCABULARIES, AND NOW ONE CONSTANT. This
#: is the published tri-state's word for a person (rules 6, over NAMES, from
#: `identity_last_seen`); `track.STATUS_UNCERTAIN` is the tracker's word for a
#: TRACK that was known and lost its match (rules 2's status machine). They are
#: different facts about different objects and they are deliberately the same
#: word, so a reader who sees `uncertain` in a roster row's `status` and
#: `uncertain` in `identity_states` is reading one idea. Written as one name so
#: the two can never drift apart in spelling -- the `pcm_sec`/`pcm_seconds`
#: family of fault (task 34), which is the one CLAUDE.md says a reader and a
#: writer must share a constant to avoid.
STATE_UNCERTAIN = STATUS_UNCERTAIN


@dataclass
class Event:
    """One room event. rules 7's names, verbatim."""

    type: str
    at: float
    key: str
    identity: str | None = None
    pid: str | None = None
    detail: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {"type": self.type, "at": self.at, "key": self.key,
                "identity": self.identity, "pid": self.pid, **self.detail}


@dataclass
class PersonEntity:
    """One human in the room model. rules 13, "Person entity", trimmed to the
    fields this slice can actually fill (no pose worker, no depth, no bearing
    -- those are Part D's and the spatial slice's)."""

    key: str
    track_id: str
    first_seen: float
    last_seen: float
    identity: str | None = None
    pid: str | None = None
    status: str = "identifying"
    confidence: float = 0.0
    attentive: bool = False
    persistence: float = 1.0
    sightings: int = 1
    entered: bool = False
    #: Task 35 Part B.1 removed the only reader of this field: the 3.0 s
    #: unknown-enter hold it timed is now the mint floor counted over
    #: detections (`PeopleModel.admitted`), served before the row exists.
    #: Kept as a field because `room.py` and the
    #: console read `PersonEntity` by attribute and a removed name is a
    #: crash there, not a rule change; it stays None for ever.
    enter_pending_since: float | None = None
    leave_pending_since: float | None = None
    #: The last bbox this person was SEEN at, in decoded-frame pixels. Part
    #: B.3 turns its centre into a bearing in the camera frame (`room.py`,
    #: `IDENTITY_TF`) -- the only frame a bearing can honestly be named in
    #: while body protocol v1 carries no head pose. Carried on the entity
    #: rather than looked up on the track because the track dies and the
    #: entity outlives it by `PERSON_LEAVE_HOLD_S`.
    bbox: tuple[float, float, float, float] | None = None
    #: TASK 36 PART H.1: who this row was, when its track can no longer be
    #: matched. Copied off the track in `sight` beside `status`, so a row whose
    #: `status` is `uncertain` says in the same breath what it is uncertain
    #: about. `identity` stays None -- an uncertain track is not evidence that
    #: the person is in the room -- and this is the field that keeps that from
    #: meaning "we have never seen this face before".
    was_known_as: str | None = None
    #: SOCIAL-AUTONOMY A4: the attention state `person.attentive_flip` is
    #: measured against, and when it began (the tick clock). Deliberately NOT
    #: `attentive` above, which is the published roster flag and copies the
    #: track's on every sighting -- including a FRESH track's dataclass
    #: default `False`, which is no reading at all (`Track._update_attention`
    #: holds the flag below `ATTENTION_MIN_SAMPLES`). `None` until this person's
    #: first real reading: a first reading has no previous state, so it sets
    #: these and emits nothing. Neither is published (`as_dict` is unchanged).
    attention_state: bool | None = None
    attention_since: float | None = None
    #: TASK 227 STEP 3 ACT ONE: the decision-window yaw medians observed since
    #: `attention_since`, tallied so the flip row can carry the PER-EPISODE
    #: median of the exact quantity `track.py`'s bar acts on. Created on this
    #: person's first reading and reset at every flip, so it always covers the
    #: same interval `ATTENTIVE_FLIP_PRIOR_S` measures and the two fields on
    #: the row cannot describe different spans.
    #:
    #: `None` until the first reading, like the two above, and not published by
    #: `as_dict` -- the ROW carries the derived median and the count, never the
    #: tally. A `YawTally` is bounded whatever the interval's length (see its
    #: own note), which is what makes it safe on an entity that can sit
    #: not-attentive for hours.
    attention_yaw: YawTally | None = None
    #: TASK 237: THE LAST GALLERY READ'S NUMBERS, BOTH SIDES OF THE BAR.
    #:
    #: Copied off the track in `sight` beside `confidence` and `attentive`,
    #: for the same reason those two are: the track dies and the entity
    #: outlives it by `PERSON_LEAVE_HOLD_S`, and `room.RoomStage._person`
    #: reads the ENTITY, never the track. Before this task no roster row
    #: carried a match score of any kind -- `match_score` and `match_gap`
    #: exist only in `_resolution_evidence`, the detail of
    #: `person.identity_resolved`, which by definition fires only when an
    #: identity RESOLVED. So on the night of results 231 the surface a reader
    #: actually watches said nothing about the vote at all, in either
    #: direction.
    #:
    #: `match_score` is the winning top-K mean (null on a losing vote) and
    #: `match_best_below` is the best mean that did NOT clear
    #: `gallery.MATCH_THRESHOLD` (null on a win); `match_below_gap` is that
    #: loser's distance to the next LABEL, null for a one-label gallery and
    #: never 0.0. No label and no key for the loser: brief 237's privacy
    #: requirement.
    match_score: float | None = None
    match_best_below: float | None = None
    match_below_gap: float | None = None

    def age_s(self, now: float) -> float:
        """Seconds since the last sighting, **as published**.

        TASK 35 PART B.3 PUT THE ROUNDING HERE, IN FRONT OF THE DECISION,
        INSTEAD OF BEHIND IT. `room.RoomStage` publishes this number as
        `roster[].last_seen_age_s` rounded to the millisecond, and a consumer
        that asks "who is in view" from the row it was given re-derives the
        answer from the rounded number. The room model used to decide from the
        raw float, so for a half-millisecond band on either side of the 4.0 s
        grace the published count and the published roster disagreed -- and
        that is not a hypothetical: on `34-c3-enter-dwell-leave`, tick 157,
        t 19.626 s, `n_present` published 1 while the roster held two rows the
        published ages put in view (`bench/35/gx10-1/35a-replay-baseline.json`,
        the R3 failure). One entity's true age was 4.0000-and-change seconds;
        `round(..., 3)` is 4.0.

        Measuring once, at the precision the answer is published at, makes
        every derivation of "in view" -- this module's counts, the roster row's
        own flag, and anything downstream doing the arithmetic itself -- agree
        by construction rather than by luck.
        """
        return round(max(0.0, now - self.last_seen), AGE_PRECISION)

    def in_view(self, now: float) -> bool:
        """rules 1, "In-view grace": 4.0 s since the last sighting still counts
        as currently in view. Measured on `age_s`, the published age."""
        return self.age_s(now) <= IN_VIEW_GRACE_S

    def sight(self, track: Track, now: float) -> None:
        # rules 1 + caveat 4: **set** to 1.0, never ramped.
        self.persistence = sight_person(self.persistence)
        self.last_seen = now
        self.sightings += 1
        self.track_id = track.track_id
        self.identity = track.label
        self.pid = track.pid
        self.status = track.status
        self.was_known_as = track.was_known_as     # task 36 Part H.1
        self.confidence = track.confidence
        self.attentive = track.attentive
        #: TASK 237: the matcher's own two numbers, copied TOGETHER from the
        #: one track in the one statement group, so a row can never pair a
        #: winning score from one tick with a losing margin from another --
        #: the same rule `_resolution_evidence` keeps for its four window
        #: fields and for the same reason.
        self.match_score = track.last_match_score
        self.match_best_below = track.last_match_below
        self.match_below_gap = track.last_match_below_gap
        self.bbox = tuple(track.bbox)        # B.3's bearing, in the frame itself
        self.leave_pending_since = None      # rules 5: a re-enter cancels the hold

    def as_dict(self, now: float) -> dict[str, Any]:
        return {
            "key": self.key,
            "track_id": self.track_id,
            "identity": self.identity,
            "pid": self.pid,
            "status": self.status,
            "was_known_as": self.was_known_as,      # task 36 Part H.1
            "confidence": round(self.confidence, 4),
            "attentive": self.attentive,
            "persistence": round(self.persistence, 4),
            "sightings": self.sightings,
            "first_seen": self.first_seen,
            "last_seen": self.last_seen,
            "last_seen_age_s": self.age_s(now),
            "present_duration_s": round(now - self.first_seen, AGE_PRECISION),
            "in_view": self.in_view(now),
            "entered": self.entered,
            "bbox": None if self.bbox is None else [round(v, 2) for v in self.bbox],
        }


@dataclass(frozen=True)
class Occupancy:
    """Who is in view, and how many, decided in ONE pass. Task 35 Part B.3.

    Everything the room publishes about occupancy comes from one of these:
    `names`, `unknowns`, `n_present`, the tri-state, and the `in_view` flag on
    every roster row. Before this part each of those walked `entities` for
    itself and asked `in_view(now)` again, which is three chances to disagree
    and, in `room.payload`, a fourth -- the roster published a rounded age a
    consumer could re-derive membership from. `gates.py:481` reads
    `room_now.n_present` to decide whether the robot is alone, so the two
    halves of that row disagreeing is not a cosmetic fault.
    """

    now: float
    #: The entity KEYS in view. The roster's flag is stamped from this set, so
    #: the row and the count cannot come apart.
    in_view: frozenset[str]
    names: tuple[str, ...]
    unknowns: int

    @property
    def people(self) -> int:
        """`room_now.people`: distinct NAMES, not entities (one human with two
        rows mid-migration is one person)."""
        return len(self.names)

    @property
    def n_present(self) -> int:
        return len(self.names) + self.unknowns


#: TASK 210: the BOTTOM rung of `entity_key`'s ladder, named because the
#: arrival wake refuses it. An entity sits here from the moment `_bind` admits
#: it until the ledger mints a pid, and `Track.pid_minted`'s own field comment
#: is the principle: "a track becomes a person on the same evidence the ledger
#: needs to mint it". The rung is read off the KEY rather than off
#: `entity.pid`, which can hold a PROVISIONAL cluster id before the mint (the
#: same field comment says the string cannot say which side of the mint it is
#: on); the key can, because the model only spells `anon:` once it has decided.
TRACK_RUNG = "tr:"


#: BRIEF 414 (1): two detections whose boxes overlap at least this much on one
#: tick are one person's face detected twice, not two people. rules 4's own
#: resurrect bar is `RESURRECT_IOU` 0.2 and its association weighs IoU first;
#: 0.3 is a deliberate step above it, so two people side by side (boxes that
#: touch, IoU near 0) are never collapsed. A seed, recorded as one.
SAME_BOX_IOU = 0.3


def entity_key(track: Track, now: float) -> str:
    """rules 5, "Room-model keying" (`room_model.py:492-508`, `537-554`):
    `id:<name>` else `anon:<pid>` else `tr:<track_id>`, where the name is the
    one the track can still CARRY and not the one it is voting this tick.

    WHY THE LADDER EXISTS, UNCHANGED: a name is a stronger handle than a pid and
    a pid is stronger than a track id, so one human gets ONE row and a change of
    handle moves that row instead of opening a second one. That is the
    2026-07-11 phantom-flap fix ("7 rows for 1 human / 8 enters").

    **THE INVARIANT THIS DOCSTRING USED TO CLAIM IS FALSE, AND IT WAS FALSE FOR
    MORE THAN HALF OF EVERY MIGRATION THIS STORE HAS HELD.** It said "an entity
    only ever migrates *up* the list as evidence improves". Counted on gx10-1 at
    2026-10-13T06:20:05Z over every `person.key_migrated` row (1,314; the writer
    landed 2026-09-28T04:41:29.995Z with task 113, so "all-time" is 15 days and
    not the project), binned by the PREFIX of
    `COALESCE(json_extract(json,'$.retired_from'), json_extract(json,'$.key'))`
    against `json_extract(json,'$.was_key')`:

        tr: -> anon:    468   UP
        anon: -> tr:    430   DOWN
        id: -> anon:    252   DOWN
        anon: -> anon:  164   lateral
                      -----
        682 of 1,314 go DOWN the ladder (51.9%).

    That table is the PRE-FIX RECORD, not a live expectation: with the top rung
    reading `carried_identity` and `track.pid` sticky, neither DOWN column has
    a producer left on a live track, so `key_migrated_down` is an ALARM whose
    healthy value is 0 and `key_migrated_up` is the arm that must keep moving.

    THE RECONSTRUCTION IS HOW ROWS WRITTEN BEFORE TASK 174 ARE READ, and it is
    not needed for rows written after it. `_ledger_event` canonicalises `key`
    and stamps the old spelling into `retired_from`, so a row from before this
    landing reads a demotion as a promotion: the same rows binned on the RAW
    `key` give `tr: -> id:` 336 and `id: -> id:` 252 -- 588 rows in which a
    down-migration is recorded as reaching or keeping the top rung.

    **FIXED AT THE WRITER, TASK 174**: a `person.key_migrated` row now carries
    `to_key` (the new spelling BEFORE any redirect) and `direction` (one of
    `row_keys.MIGRATION_DIRECTIONS`), computed by `migration_direction` from
    the same `key_rung` values the counters above compare. The redirect of
    `key` and the `retired_from` stamp are unchanged for every event, because
    they are right for `person.enter` against a retired row (task 36 D.1).

    So there are two eras in one table and a reader needs to know which it is
    in. Rows WITH `direction` are read from their own fields. Rows WITHOUT it
    predate the landing and are read by the reconstruction, which stays here
    for exactly that reason:

        COALESCE(json_extract(json,'$.retired_from'), json_extract(json,'$.key'))
        against json_extract(json,'$.was_key')

    Historical rows are never rewritten (task 174, out of scope), so the
    presence of `direction` IS the era discriminator -- not a date, which a
    reader would have to look up and a replayed row would carry wrongly.

    The false sentence is how a reader concludes this function cannot be the
    bug, so it is replaced rather than softened. `PeopleModel.key_migrated_up`,
    `key_migrated_down`, `key_migrated_lateral` and `key_demoted_from_id` count
    the directions live, beside `track.TrackManager.identity_let_go`, which
    counts the OPPORTUNITY the fix now declines to take -- because until
    2026-10-13 NOTHING anywhere counted a demotion (`retired_write_summary`
    counts REDIRECTS, which rises when the fault is active and so reads like a
    healthy resolver). Read the pair as `identity_let_go`'s own note says:
    N opportunities with 0 demotions is FIXED, N with M>0 is RED, and 0 with 0
    is UNTESTED and not a pass.

    **THE `id: -> anon:` COLUMN WAS THE FAULT AND THIS WAS THE READER THAT
    WROTE IT.** Ryan, 2026-10-09: the robot stopped tracking his face. Twelve
    gaze samples taken with a live face (`last_face_delivery_age_s` <= 2.0 s),
    nine of them reading `policy explore`, every one 0.1-2.7 s after an
    `id:Ryan` down-migration and none anywhere else; against
    `person.enter`/`leave`/`reappear` the same twelve scatter -47 s to +690 s.
    The mechanism is the first rung below: when the gallery vote lets go,
    `track.py`'s identity-linger clause (`:886-893`) sets `status, label =
    STATUS_UNCERTAIN, None` while `was_known_as` stays "Ryan", so this function
    publishes `anon:<pid>` for a man it can still NAME --
    `track.carried_identity(now)` (`track.py:662`) returns "Ryan" at the exact
    instant this returns `anon:`, driven and confirmed through the real stage
    (`tests/rules/test_perception_entity_key_rung.py`). Nothing is lost or
    re-minted: the pid is stable and `entities['anon:<pid>'].merged_into` is
    `'id:Ryan'`. Note the demotion predates task 36 Part H.1 -- before H.1 the
    status fell to `identifying` and this rung failed the same way; H.1 is what
    added the field (`was_known_as`) that makes a fix POSSIBLE.

    **THE TOP RUNG NOW ASKS THE HONEST QUESTION.**
    `track.carried_identity(now)` (`track.py:662`) is the name this track is
    evidence of: voting the label this tick, or having voted it and gone on
    being followed while the gallery let go (`in_identity_linger`, `:614`). The
    status word was the wrong reader -- it is a statement about THIS window of
    votes, and the key is a statement about WHO THIS ROW IS. The module already
    preferred `carried_identity` in two other places (`PeopleModel.tick`'s
    re-greet stamp, `PersonsStage.update_stage`'s `identity_pid`); this rung was
    the one reader that did not ask.

    `now` IS THE CALLER'S CLOCK AND IS NOT OPTIONAL. `PeopleModel.tick` holds
    the tick's one monotonic reading and passes it; this function must never
    read a clock of its own. Two faults on this stack are that mistake: a damper
    aged a wall stamp against a monotonic clock and read it as decades old, and
    a component asked the thing it was measuring what time it was. The parameter
    is required rather than defaulted so no caller can keep the old semantics by
    omission.

    ======================================================================
    THE ACCEPTED RISK, AND WHAT IS STILL OPEN. THEY ARE DIFFERENT HAZARDS.
    ======================================================================

    **ACCEPTED, 2026-10-13, RYAN-DECISIONS 62, his words on exactly this
    trade: "this is an edge case that seems unlikely to be a practical
    concern."** A stranger absorbed onto his LIVE, continuously detected track
    inherits the carried name, so this function returns `id:Ryan` for somebody
    else. Measured that day with a synthetic vector at cosine 0.0 from the
    enrolled one: rules 4's Phase 1 scores `ASSIGN_ALPHA_IOU * iou +
    ASSIGN_BETA_EMBEDDING * cos >= ASSIGN_COMBINED_THRESHOLD`
    (`track.py:1010-1016`; 0.4, 0.6, 0.3), so an overlap of 1.0 contributes 0.4
    and clears the bar against a `0.6 * 0.5 = 0.30` embedding term -- **on
    geometry alone, whatever the face says.** The stranger joins the same
    `track_id`, keeps Ryan's pid, reads `misses == 0`, and
    `carried_identity` answers "Ryan".

    NO THRESHOLD CLOSES IT, which is why it was put to him as a trade rather
    than fixed: results 36 Part F measured his own bank's internal spread down
    to 0.4215 while fifteen of 68 phantom prototypes clear 0.40, so every bar
    is wrong in one direction or the other. And `misses == 0` in that case
    rules out a detection-continuity guard, which was the obvious alternative
    and was measured before it was proposed. The hazard is also not new: the
    same `carried_identity` already governs the pid the ledger keeps and the
    `identity_last_seen` clock the re-greet rule reads, so a stranger on his
    live track already inherited both before this rung changed.

    `test_a_stranger_on_his_live_track_inherits_his_key_which_ryan_accepted`
    DOCUMENTS this, by name, with the ruling. A future tightening goes red
    there on purpose and finds the decision instead of a mystery.

    **STILL OPEN -- brief 159, NOT accepted and NOT a gate on this fix.** A
    stranger RESURRECTING his DEAD `uncertain` track. rules 4's Phase 2 has a
    cosine refusal written for exactly this ("a DIFFERENT person standing where
    a known track died must NOT inherit its identity history") and it is gated
    `if dead.status == STATUS_KNOWN` (`track.py:1125`), while a track that dies
    inside its linger is `uncertain` -- the state task 36 Part H.1 added to
    CARRY an identity. So the refusal does not run and a stranger arriving
    within `RESURRECT_WINDOW_S` 30 s at `RESURRECT_IOU` 0.2 inherits the track,
    `was_known_as`, the pid and the carried name on overlap alone. Measured
    both arms: the known-at-death control is correctly refused and gets a fresh
    `tr:` track. That is wrong under either answer to 62 -- it is reachable in
    the house (chin on hand, he leaves, somebody sits down within half a
    minute) and it is a DISCONTINUOUS track, not the continuous one he
    accepted. Pinned by an `xfail` naming brief 159.

    AND THE BOUND IS NOT `IDENTITY_LINGER_S`: `in_identity_linger` has no clock
    at all while the track is ALIVE (`:656-660`), which is deliberate (twenty
    minutes of hand over the face must not expire), and this function is called
    only for live tracks detected this tick (`PeopleModel.tick`'s `misses != 0`
    skip). So the `id:` key is held for the LIFE OF THE TRACK, unbounded, not
    600 s -- and a real departure is unaffected, because a coasting or dead
    track never reaches this function and the row leaves on the ordinary
    `person.leave` path.

    WHAT THIS FIX DOES NOT FIX, said here because the symptom is half shared:
    `occupancy` buckets on `PersonEntity.identity`, which `sight` copies from
    `track.label` and the demotion still blanks, so `room_now.people` reads 0
    with a recognised man in frame even now. That field stays `None` by task 36
    Part H.1's deliberate decision (see `PersonEntity.was_known_as`) and
    `identity_states` reads it to reach rules 6's `uncertain`, so it is a
    separate decision and not a loose end of this one.
    """
    if (name := track.carried_identity(now)) is not None:
        return f"id:{name}"
    if track.pid is not None:
        return f"anon:{track.pid}"
    return f"tr:{track.track_id}"


#: rules 5's ladder AS A NUMBER, so a direction can be counted rather than
#: described. Higher is a stronger handle: a name outlives a pid outlives a
#: track id. Derived from the prefixes `entity_key` above writes and from
#: nothing else, so a fourth rung cannot be added there and forgotten here.
_RUNGS = {"id:": 2, "anon:": 1, "tr:": 0}


def key_rung(key: str) -> int:
    """Which rung of rules 5's ladder `key` sits on. Task 149, 2026-10-13.

    A key with no rung prefix is -1 rather than an exception: this feeds a
    COUNTER, and an instrument that raises on an unexpected input stops the
    tick it was added to observe.
    """
    for prefix, rung in _RUNGS.items():
        if key.startswith(prefix):
            return rung
    return -1


def key_prefix(key: str) -> str | None:
    """The RUNG PREFIX of a roster key, and never the key. Task 237.

    `id:`, `anon:` or `tr:`, or `None` for a key this ladder does not
    recognise. It exists so a row can say which rung a bank sits on without
    publishing whose bank it is: brief 237 allows "the rung prefix only, never
    the full key or the name", and a row built by slicing a key at the caller
    would be that rule re-implemented at every site.

    `None` and not a raise, for `key_rung`'s reason: this feeds a published
    row, and an instrument that raises on an unexpected input stops the tick
    it was added to observe.
    """
    for prefix in _RUNGS:
        if key.startswith(prefix):
            return prefix
    return None


def migration_direction(was_key: str, to_key: str) -> str:
    """Which way along rules 5's ladder a `person.key_migrated` row went.

    TASK 174. `_ledger_event` redirects the row's `key` to the survivor and
    stamps the original into `retired_from`, so the row as written reads a
    demotion as a promotion and every reader had to reconstruct the truth with
    `COALESCE(retired_from, key)` against `was_key`. The writer states it
    instead.

    `MIGRATION_UNKNOWN` when EITHER key has no rung prefix. `key_rung` returns
    -1 there rather than raising (it feeds a counter, and an instrument that
    raises stops the tick it was added to observe), and -1 compared against a
    real rung would read as a direction: `?` -> `tr:` as "up". A pair the
    ladder cannot order says so.

    **This is ONE instrument with two spellings**, not two witnesses: the
    counter branch in `_entity_for` compares the same `key_rung` values, so the
    row and `key_migrated_up`/`_down`/`_lateral` cannot disagree on any pair
    the ladder orders. `test_the_row_direction_and_the_counters_cannot_disagree`
    pins that, and the one pair where they DO differ -- a key with no rung,
    which the counters still bin as up or lateral -- is named there rather than
    left for a reader to find.
    """
    was_rung, to_rung = key_rung(was_key), key_rung(to_key)
    if was_rung < 0 or to_rung < 0:
        return MIGRATION_UNKNOWN
    if to_rung > was_rung:
        return MIGRATION_UP
    if to_rung < was_rung:
        return MIGRATION_DOWN
    return MIGRATION_LATERAL


def may_mint_for(status: str) -> bool:
    """TASK 113 B.3 (Ryan, 2026-09-28: "Yes."): may a track at `status` mint a pid?

    `unknown_stable` means the bbox has been seen to MOVE -- the motion guard
    gates that status and nothing else (`track.py:835`) -- and `known` means the
    face is recognised. `identifying` is where a picture on the wall stays for
    ever, and it is the one this refuses. `uncertain` (a known track inside its
    linger) is refused here and handled earlier: `_assign_one` gives a lingering
    track with no live pid no answer at all, which is not a mint either.

    **ONE EXPRESSION, NOT TWO.** This exists so a test cannot write `may_mint=True`
    as a literal: a fixture that says "this face came from a track that had moved"
    must say it the way the product says it, or the two drift and the fixture
    stops describing the robot. It is the reader-and-writer-share-the-constant
    rule applied to a predicate (task 112 C.13's eight `Match` stubs are what it
    looks like when they do not).
    """
    return status in (STATUS_UNKNOWN_STABLE, STATUS_KNOWN)


def attention_read(track: Track) -> bool:
    """Did `Track._update_attention` compute the flag on this tick?

    It returns early, leaving `attentive` as it was, below
    `ATTENTION_MIN_SAMPLES` yaws in the window, and `TrackManager.update` runs
    it after the prune, so the window's length after the update stage IS the
    answer. On a fresh track the held value is the dataclass default, not a
    reading (social-autonomy A4).
    """
    return len(track.yaws) >= ATTENTION_MIN_SAMPLES


def _yaw_dist_counters(tracker: TrackManager) -> dict[str, int]:
    """TASK 227 ACT ONE: the yaw-ratio distribution as flat scalar counters.

    The ONE place the two spellings of a band meet: `track.YAW_BUCKET_NAMES`
    (where the medians are tallied) and `row_keys.YAW_DIST_BUCKET_KEYS` (where
    the row is declared). They are zipped positionally, in `YAW_DIST_EDGES`'
    order, and the lengths are asserted equal rather than trusted -- a band
    added to one and not the other would otherwise shift every count by one
    band and publish a convincing wrong distribution.
    """
    assert len(YAW_BUCKET_NAMES) == len(YAW_DIST_BUCKET_KEYS), (
        "track.YAW_BUCKET_NAMES and row_keys.YAW_DIST_BUCKET_KEYS disagree: "
        f"{YAW_BUCKET_NAMES} against {YAW_DIST_BUCKET_KEYS}")
    buckets = tracker.yaw_dist.buckets()
    out: dict[str, int] = {YAW_DIST_N: tracker.yaw_dist.n}
    for name, key in zip(YAW_BUCKET_NAMES, YAW_DIST_BUCKET_KEYS, strict=True):
        out[key] = buckets[name]
    return out


def _resolution_evidence(track: Track, old_key: str) -> dict[str, Any]:
    """`person.identity_resolved`'s detail: the claim, and what backs it.

    TASK 112 C.13. Every value is a COUNT or a SCORE and every one comes from the
    track's own last window, written together in `Track._update_status` so a mean
    from one tick can never sit beside a share from another.

    The two halves answer different questions and a reader needs both. The
    WINDOW's (`confidence`, `vote_n`, `vote_total`, `agreement`) says how
    consistently this face was named over `WINDOW_SECONDS`: three votes out of
    eleven at a high mean is a different claim from eleven out of eleven at the
    same mean. The MATCHER's (`match_score`, `match_gap`) says how clear the last
    naming frame was of the next identity, which is the one `MATCH_THRESHOLD`
    needs -- a picture on the wall at 0.45 against Ryan and 0.44 against somebody
    else is not the event that 0.45 against 0.10 is.

    `match_gap` is None when the gallery holds one label, and `match_score` is
    None until a frame with an embedding has voted; neither is written as 0,
    because a gap of zero is a dead heat and would be a reading.
    """
    return {
        "was_key": old_key,
        "confidence": round(track.confidence, 4),
        "vote_n": track.vote_n,
        "vote_total": track.vote_total,
        "agreement": round(track.agreement, 4),
        "match_score": (None if track.last_match_score is None
                        else round(track.last_match_score, 4)),
        "match_gap": (None if track.last_match_gap is None
                      else round(track.last_match_gap, 4)),
    }


class PeopleModel:
    """Entities, the enter/leave hysteresis, the linger and the events."""

    def __init__(self) -> None:
        self.entities: dict[str, PersonEntity] = {}
        self.events: deque[Event] = deque(maxlen=EVENT_QUEUE_CAP)
        self.identity_last_seen: dict[str, float] = {}
        #: TASK 210: the same clock for a person who has NO NAME, keyed by the
        #: roster key. A SEPARATE MAP ON PURPOSE: `identity_last_seen` is
        #: iterated as names by `identity_states`, by `room.py`'s lingering
        #: rows and by `seed_identity_last_seen`, so an `anon:<pid>` entry in
        #: it would be published as a person called "anon:450ed9". The two key
        #: spaces are disjoint (a roster key carries a colon and a name does
        #: not), which is why one `prior_seen` can carry both.
        self.key_last_seen: dict[str, float] = {}
        self._departed: dict[str, float] = {}          # key -> when it left
        self._last_tick: float | None = None
        #: TASK 219 STEP 4(c): WHEN THIS PROCESS STARTED WATCHING, on the
        #: tick's own monotonic clock -- the first `tick()` this model ran, not
        #: the moment it was constructed, because the seed and the gallery load
        #: happen between the two and watching begins at the first pass over
        #: real tracks.
        #:
        #: It exists because `away_s` on the arrival wake CANNOT say whether
        #: anybody was looking. `away_s` is `now - identity_last_seen[name]`,
        #: and `seed_identity_last_seen` re-seeds that map from
        #: `entities.last_seen` on every start -- so a restart produces an
        #: `away_s` that spans the outage and reads exactly like a person who
        #: walked out and came back. On 2026-10-17 perception ticked into a
        #: log-only sink from 19:26:41.681Z until a human restarted it at
        #: 19:39:09Z; the next process seeded from the last row it had managed
        #: to write, minted `arrival:Ryan` with `away_s` about 780 s, and the
        #: robot told a man who had not moved that it had been thirteen minutes
        #: since it last saw him.
        #:
        #: `now - watching_since` is the only quantity in this process that can
        #: contradict that, and it is published on the wake as `observed_s`.
        self.watching_since: float | None = None
        self.wakes: list[dict[str, Any]] = []
        #: TASK 358: unnamed arrivals waiting out the identity grace, keyed by
        #: the ENTITY object's id (a rekey keeps the object, so a pid that
        #: moves `anon:A -> anon:B` or climbs to `id:` inside the grace is the
        #: same hold). Value: (entity, the wake as decided at entry, entry
        #: instant). See `ARRIVAL_ID_GRACE_S_DEFAULT` for the three outcomes.
        self.arrival_id_grace_s = arrival_id_grace_s()
        self._held_arrivals: dict[int, tuple[PersonEntity, dict[str, Any], float]] = {}
        #: the three outcomes, counted (process-life).
        self.arrival_holds_named = 0
        self.arrival_holds_lapsed = 0
        self.arrival_holds_gone = 0
        #: Task 35 Part B.1: sightings dropped because the track had not
        #: cleared the mint floor -- since Part C's correction, eight
        #: DETECTIONS within five seconds. The number the results quote to
        #: say how much the aligned floor actually stopped.
        self.not_admitted = 0
        #: TASK 149, 2026-10-13: THE THREE DIRECTIONS OF A REKEY, COUNTED.
        #:
        #: Nothing in this stack counted a demotion before today. The nearest
        #: thing, `retired_write_summary`, counts writes REDIRECTED off a
        #: retired row, which goes UP when the `id: -> anon:` fault is active
        #: and so reads like a healthy resolver -- the "instrument arriving in
        #: disguise" shape, with the wrong sign. These are named for the
        #: DIRECTION and cannot be confused with that counter.
        #:
        #: Closed with a denominator on purpose: up + down + lateral is every
        #: rekey `_bind` performs, so a reader can price a direction against
        #: the whole rather than watch for a shape. `entity_key`'s docstring
        #: carries the all-time split these count live.
        self.key_migrated_up = 0
        self.key_migrated_down = 0
        self.key_migrated_lateral = 0
        #: TASK 149: THE OUTCOME HALF OF THE PAIR, split out of
        #: `key_migrated_down` because the DOWN column has two causes with two
        #: different fixes and one number cannot be read for either.
        #:
        #: This is the `id: -> anon:` (or `id: -> tr:`) column alone -- the 252
        #: rows Ryan felt as a head that looks away. It is the M in "N
        #: opportunities, M demotions", read against
        #: `track.TrackManager.identity_let_go`, which counts the N at the
        #: occasion: the vote letting go while the track can still name him.
        #: Expected to track N until `entity_key`'s top rung is fixed, and
        #: expected 0 after; and because the N keeps rising either way, a zero
        #: here can be told from a window in which nothing happened.
        #:
        #: `key_migrated_down` still counts BOTH columns, so down == from_id
        #: plus the `anon: -> tr:` remainder and nothing has to be inferred.
        self.key_demoted_from_id = 0

    # ---- the tick ------------------------------------------------------


    def seed_identity_last_seen(self, wall_seen: dict[str, str], *,
                                now: float, wall_now: float) -> dict[str, float]:
        """TASK 36 PART G.1: what this process already knew before it started.

        `identity_last_seen` is in memory, so a fresh process reads an empty
        map -- and `_maybe_arrival_wake` cannot tell "I have never seen this
        person" from "I saw them a second ago". It takes the absent entry as an
        absence of unbounded length and fires `arrival:<name>`. **Both arrival
        rows in this store's life are that**, minutes after a restart, with
        `away_s: null`; and since the wake transport went live at 2026-09-13
        21:35Z they would be SPOKEN -- the robot greeting a man it has simply
        never met before, once per restart.

        The seed is `entities.last_seen` on the `id:<name>` row, carried out of
        the join `gallery.load_gallery` already runs. It is the only
        per-identity last-seen this system persists: the anonymous ledger's is
        per pid and never learns a name (rules 5, "perception proposes the face
        and never names it").

        **The conversion is the whole of the difficulty.** `identity_last_seen`
        is monotonic seconds (`time.monotonic`, which restarts at an arbitrary
        origin every process) and the column is an ISO wall stamp. So a wall
        age is measured and subtracted from the tick's own clock:
        `now - (wall_now - last_wall)`. Both clocks are read by the caller in
        the same breath, so the pair is consistent even though neither value
        means anything to the other.

        A stamp in the FUTURE is ignored rather than trusted -- a wall clock
        that stepped backwards (this box had an NTP jump of 5 h 21 m on
        2026-09-13) would otherwise seed a negative age and make a real return
        look like a sighting that has not happened yet. An unparseable stamp is
        skipped, and both are counted so a seed that silently does nothing is
        visible rather than assumed.
        """
        seeded: dict[str, float] = {}
        self.seed_skipped = {"unparseable": 0, "in_the_future": 0}
        for name, stamp in (wall_seen or {}).items():
            try:
                when = _dt.datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
            except (TypeError, ValueError):
                self.seed_skipped["unparseable"] += 1
                continue
            age = wall_now - when.timestamp()
            if age < 0:
                self.seed_skipped["in_the_future"] += 1
                continue
            seeded[name] = now - age
        self.identity_last_seen.update(seeded)
        self.seeded_identities = dict(seeded)
        return seeded
    def tick(self, tracks: Sequence[Track], now: float) -> list[Event]:
        """One room-model pass. An empty `tracks` is a legal, expected call."""
        emitted: list[Event] = []
        #: TASK 219 STEP 4(c): the first pass is when this process began to
        #: watch. Stamped once, on the tick's clock, never re-read.
        if self.watching_since is None:
            self.watching_since = now
        dt = 0.0 if self._last_tick is None else max(0.0, now - self._last_tick)
        self._last_tick = now

        # 1. sightings. Only tracks with a detection THIS tick (`misses == 0`)
        #    count: a track coasting on its TTL is not a sighting, or a frozen
        #    camera would hold everyone at persistence 1.0 forever (caveat 8).
        #
        #    `prior_seen` IS THE FIX FOR TASK 35 PART A AND IT IS AN ORDERING,
        #    NOT A THRESHOLD. `identity_last_seen[label]` is stamped here, and
        #    `_maybe_arrival_wake` -- called from the enter pass a few lines
        #    below, in this same `tick()` -- used to read the stamped map: on
        #    the very tick a person becomes known it measured `now - now == 0`
        #    against `REGREET_AFTER_SECONDS` 300 and suppressed itself, so no
        #    absence of any length could satisfy it (results 34: Ryan back
        #    after twenty-four minutes, `person.identity_resolved` and
        #    `person.enter` in the same millisecond, no wake).
        #
        #    The re-greet clause is about the absence BEFORE this sighting, so
        #    the pre-tick value is carried forward for the labels this tick
        #    stamps and handed to the arrival check. The map itself is still
        #    stamped HERE, in the sighting loop -- see `_maybe_arrival_wake`
        #    for why that matters to everything else that reads it.
        seen: set[str] = set()
        prior_seen: dict[str, float | None] = {}
        #: A4: one attention reading per ENTITY per tick, the last sighting's
        #: (the same last-wins `sight` gives the published flag), keyed by the
        #: object because a rekey inside `_bind` can change `entity.key`.
        #: TASK 227 ACT ONE adds the third term: the decision-window median
        #: this tick's comparison acted on. `attention_read` is True exactly
        #: when `_update_attention` computed one, so a reading in this map
        #: always carries a float and never a defaulted 0.0 -- asserted at the
        #: site rather than papered over with a `getattr` default.
        readings: dict[int, tuple[PersonEntity, bool, float, bool]] = {}
        for track in tracks:
            if track.misses != 0:
                continue
            # `now` is THE TICK'S OWN READING, the same one `_bind` and
            # `carried_identity` are handed a line below and the one
            # `PersonsStage.assign_stage` took once for the whole tick -- so
            # the key, the row and the identity-linger decision cannot come
            # from three different instants. `entity_key` never reads a clock.
            key = entity_key(track, now)
            entity = self._bind(key, track, now, emitted, prior_seen)
            if entity is None:
                # Task 35 Part B.1: no row, no sighting, no presence. The
                # ledger has not minted this face, so as far as the room model
                # is concerned nobody is standing there yet.
                self.not_admitted += 1
                continue
            entity.sight(track, now)
            seen.add(entity.key)
            # TASK 210: the unnamed person's own re-greet clock, pre-tick value
            # first, exactly as the name's is taken below. Without it
            # `_maybe_arrival_wake` asks a name-keyed map for `""` on every
            # unnamed arrival, finds nothing, and the 300 s clause passes
            # VACUOUSLY -- a guard that stops guarding without saying so.
            prior_seen.setdefault(entity.key, self.key_last_seen.get(entity.key))
            self.key_last_seen[entity.key] = now
            if attention_read(track):
                median = track.yaw_median
                #: NOT a `getattr` and NOT an `or 0.0`: `attention_read` is
                #: the writer's own predicate for "a median was computed this
                #: tick", so a None here is the two disagreeing, which is a
                #: defect to see and not a value to invent (CLAUDE.md, a
                #: getattr default cannot report ABSENT).
                assert median is not None, (
                    "attention_read says a median was computed and "
                    "Track.yaw_median is None")
                #: The fourth term: whether this median is a reading OF the
                #: published state, or one act two's hold is ignoring. See
                #: `Track.attention_reading_counts` for why the per-episode
                #: median must not count the second kind.
                readings[id(entity)] = (entity, bool(track.attentive), median,
                                        track.attention_reading_counts())
            # TASK 36 PART H.5: THE RE-GREET RULE MEASURES ABSENCE, AND A MAN
            # WITH HIS HAND ON HIS FACE IS NOT ABSENT.
            #
            # This used to read `track.status == STATUS_KNOWN and track.label`,
            # so the stamp stopped the moment the vote let go -- and the clock
            # `arrival:<name>` is measured against ran on while he sat there.
            # Measured on the rig before the fix: one minute of hand over the
            # face and recovery is silent; TWENTY minutes and recovery fires
            # `arrival:Ryan`, a greeting for a man who never left, because
            # 20 min > `REGREET_AFTER_SECONDS` 300. H.1 fixed the question the
            # robot asks a lingering face ("who are you"); this is the other
            # half of the same sentence.
            #
            # `Track.carried_identity` IS THE FACT AND NOT THE STATUS WORD: the
            # name this track is evidence of, whether it is voting the label
            # right now or has lost the match while going on being followed.
            # For a `known` track it returns exactly what the old condition
            # produced, so nothing about a recognised person changed.
            #
            # AND THE STAMP STILL STOPS WHEN THE SIGHTINGS DO, which is what
            # keeps a real departure greetable: this loop runs only for tracks
            # with a detection THIS tick (`misses == 0`, above), so a track
            # coasting on its TTL stamps nothing and a dead track has no
            # sighting to stamp from at all. A departure kills the track, the
            # clock stops with it, and the absence is measured from his last
            # real sighting, exactly as before.
            name = track.carried_identity(now)
            if name:
                # `setdefault`: the FIRST reading wins, so two tracks carrying
                # one label on one tick cannot overwrite the pre-tick value
                # with this tick's own stamp.
                prior_seen.setdefault(name, self.identity_last_seen.get(name))
                self.identity_last_seen[name] = now

        # 1b. SOCIAL-AUTONOMY A4: `person.attentive_flip`, once per transition.
        self._attention_flips(readings.values(), now, emitted)

        # 2. decay everyone who was not seen (rules 1, "Linear decay, people").
        for entity in self.entities.values():
            if entity.key not in seen and dt > 0:
                entity.persistence = decay(entity.persistence, dt, PERSON_TTL_S)

        # 3. the enter hold, then the leave hold.
        for entity in list(self.entities.values()):
            self._maybe_enter(entity, now, emitted, prior_seen)
        for entity in list(self.entities.values()):
            self._maybe_leave(entity, now, emitted)

        # 4. TASK 358: the held unnamed arrivals -- named, lapsed or gone.
        self._resolve_held_arrivals(now)

        self.events.extend(emitted)
        return emitted

    # ---- attention -------------------------------------------------------

    @staticmethod
    def _attention_flips(
            readings: Iterable[tuple[PersonEntity, bool, float, bool]],
            now: float, emitted: list[Event]) -> None:
        """SOCIAL-AUTONOMY A4: one `person.attentive_flip` per TRANSITION of a
        person's head-pose attention, never per tick.

        The row carries the new value and `prior_s`, how long the previous
        value was held -- the design's "a look" opening is "to true after
        >= 10 s not attentive", so the consumer needs the prior state's length
        and cannot rebuild it from flips it may not have seen.

        THREE NON-EVENTS, DECIDED HERE:
          * a person's FIRST reading sets the state and emits nothing. There is
            no previous state, and the tracker's own `attentive_flip`
            (`TrackManager.update`) cannot be used for this reason: it compares
            against the dataclass default `False`, so every track whose first
            median says attentive reports a flip out of nothing.
          * a sighting from a track whose attention was not computed this tick
            (fewer than `ATTENTION_MIN_SAMPLES` yaws in its window; a new track
            taking over a live row) is not a reading and changes nothing.
          * a person who is not sighted gives no reading, and a leave deletes
            the row, so a departure never emits a flip.

        `prior_s` for the first flip is measured from the first reading, which
        comes after the admission floor, so it is a LOWER bound on the time the
        state really held -- conservative for a ">= N s" rule.

        TASK 227 ACT ONE PUTS THE YAW RATIO ON THE ROW, and the clock is
        unchanged: `now` is the tick's own reading, handed down from
        `PeopleModel.update`, and every stamp and duration below is in that
        domain. The three new fields are
          * `yaw_median` -- the decision-window median THIS flip's comparison
            acted on (pinned near the bar by construction; it says what the
            comparison saw);
          * `prior_yaw_median` -- the median over the state interval that just
            ENDED, which is the per-episode figure Ryan's threshold table at
            0.30 / 0.25 / 0.20 is to be cut on. It covers exactly the interval
            `prior_s` measures, because the tally is reset on the same line the
            stamp is;
          * `prior_yaw_n` -- its denominator.
        Each is written UNCONDITIONALLY, with `None` for ABSENT, so no reader
        has to default a missing field and read a legitimate 0.0 (a perfectly
        frontal head) and "nothing measured" as the same number.

        TASK 227 ACT TWO MOVES THE EPISODE BOUNDARIES, which is why the row
        carries `ATTENTIVE_FLIP_SCHEMA`: the tracker now holds the flag through
        an away period shorter than `ATTENTION_AWAY_MIN_S`, so a drop and a
        return inside it produce NO rows here at all where they used to produce
        two, and `prior_s` on a flip away includes however much of the debounce
        elapsed. The counter-meaning rule in CLAUDE.md asks for a rename or the
        version at which the meaning turned; renaming this event would retire
        the series' whole history and every reader of the name, so it carries
        the version, in the integer-schema form `ONSET_SCHEMA`,
        `SPEAKING_SCHEMA` and `persons_store.STATE_VERSION` already use.
        """
        for entity, attentive, median, counts in readings:
            if (entity.attention_state is None or entity.attention_since is None
                    or entity.attention_yaw is None):
                entity.attention_state = attentive
                entity.attention_since = now
                entity.attention_yaw = YawTally()
                if counts:
                    entity.attention_yaw.add(median)
                continue
            if attentive == entity.attention_state:
                #: `counts` is False exactly while act two holds the flag
                #: through an away period; those medians are readings of the
                #: away, not of the episode, and are not tallied into it.
                if counts:
                    entity.attention_yaw.add(median)
                continue
            #: The median of the interval that just ended, taken BEFORE the
            #: reset, and this tick's own median is NOT in it: it is the first
            #: reading of the new state, which is what `yaw_median` carries.
            prior_median = entity.attention_yaw.median()
            prior_n = entity.attention_yaw.n
            emitted.append(Event(
                PERSON_ATTENTIVE_FLIP, now, entity.key,
                identity=entity.identity, pid=entity.pid,
                detail={ATTENTIVE_FLIP_ATTENTIVE: attentive,
                        ATTENTIVE_FLIP_PRIOR_S: round(now - entity.attention_since, 3),
                        ATTENTIVE_FLIP_YAW_MEDIAN: round(median, 4),
                        ATTENTIVE_FLIP_PRIOR_YAW_MEDIAN: prior_median,
                        ATTENTIVE_FLIP_PRIOR_YAW_N: prior_n,
                        ATTENTIVE_FLIP_VERSION: ATTENTIVE_FLIP_SCHEMA}))
            entity.attention_state = attentive
            entity.attention_since = now
            entity.attention_yaw.reset()
            if counts:
                entity.attention_yaw.add(median)

    # ---- keying and migration -------------------------------------------

    @staticmethod
    def admitted(track: Track, now: float) -> bool:
        """May this track open an `entities` row? PRESENCE, and only presence.

        TASK 35 PART C CORRECTS PART B HERE, AND THE CORRECTION IS THE WHOLE
        OF WHY THIS DOCSTRING IS LONG. Part B.1 wrote this function as

            if track.status == STATUS_KNOWN and track.label: return True
            return bool(track.pid) and bool(track.pid_minted)

        and defended it with the sentence "Nothing about a face the embedder
        has never once been able to look at is evidence that a human is in the
        room." **That sentence is wrong**, and it is wrong about a person who
        is really standing there.

        WHO IT WAS WRONG ABOUT, EXACTLY. Not someone facing away: SCRFD would
        not detect them at all, so there is no track and nothing to admit. It
        is a face that IS detected and is past rules 4's `MAX_YAW_RATIO` 0.7 --
        a person **in profile**. `faces_stage.identify_stage` skips the
        embedder for a detection whose `identifiable` is False, so that track
        never gets an embedding, never reaches `AnonLedger`, never gets a pid,
        and under Part B's rule was never admitted and never counted -- for as
        long as the person stood there. A person turned towards a screen,
        talking to somebody else in the room, is exactly that track.

        AND THE ASYMMETRY DECIDES IT. `brain/turn/gates.py:476-478` admits a
        voice turn when `people > 0 or unknowns > 0` and otherwise returns
        `(False, "nobody-visible")` -- the robot says nothing. The same file's
        `n_present_from` returns **1 when perception is blind**, because
        "fail-open means SOLO means respond -- the floor gate must never mute a
        one-on-one chat over a dead perception file". So the gate has already
        chosen its side:

            a phantom counted present -> the robot answers an empty room
            a real person uncounted   -> the robot goes silent on someone
                                         standing in front of it

        The first is visible and cheap. The second is the failure the gate
        exists to prevent, and Part B put the fix on the wrong side of it.

        SO: PRESENCE FROM TRACKED-AND-STABLE **DETECTIONS**, IDENTITY FROM
        **EMBEDDINGS**. Two questions, two counters, and one number shared
        between them -- `persons.MINT_FRAMES` consistent observations within
        `persons.MINT_WINDOW_S`, still named once, in `persons.py`:

            presence   `Track.detections_in(now, MINT_WINDOW_S) >=
                        MINT_FRAMES` -- eight detections that rules 4's
                        association put on ONE track inside five seconds.
                        Counted here.
            identity   `AnonLedger._assign_one` -- eight EMBEDDINGS that
                        cluster above `ANON_THETA_PRE` inside five seconds,
                        which mints the pid `track.pid_minted` attests to.
                        Counted there, unchanged.

        "One number" therefore means the same threshold asked of two kinds of
        evidence, not one counter answering both questions. The detection
        floor is the weaker of the two by construction -- every embedded
        observation is a detection, so a minted pid has always cleared it --
        which is why it can be the presence floor without ever taking presence
        away from someone the ledger has already recognised.

        A `known` track is admitted outright, as before: section 2's strict
        entry (2.0 s of 70 %-agreeing votes at mean cosine >= 0.40) is a
        longer and stricter hold than either counter.

        WHAT THIS BUYS AND WHAT IT COSTS, BOTH STATED.

          * A person in profile is **counted present and never recognised**.
            That is not a compromise between the two answers; it is the truth
            of the room, and the two counters are what let the model say it.
          * The phantom residual comes back with it: a picture on a wall
            caught in one head glance is eight detections in one second, so it
            is counted present for up to `PERSON_TTL_S` + `PERSON_LEAVE_HOLD_S`
            = 42 s. **Accepted**, on the side the gate already chose. What the
            eleven phantoms of results 34 actually cost was a durable
            gallery-matchable BANK, and Part B.2's dwell gate -- which is
            untouched by this correction -- is what stops that.
          * The first-second gap goes with it: eight detections at 8 Hz is
            0.875 s, so `n_present` reads 0 for the first seven eighths of a
            second of a new face and `gates.py`'s `solo` stays true across it.
            Accepted for the same reason, and it is still shorter than the
            3.0 s hold this floor replaced.
        """
        if track.status == STATUS_KNOWN and track.label:
            return True
        return track.detections_in(now, MINT_WINDOW_S) >= MINT_FRAMES

    def _bind(self, key: str, track: Track, now: float,
              emitted: list[Event],
              prior_seen: dict[str, float | None] | None = None) -> PersonEntity | None:
        """Find, migrate or create the entity this track belongs to.

        Returns None when the track has no row and has not earned one
        (`admitted`). The floor gates the BIRTH of a row only: a track that
        already has one keeps being sighted through it whatever its pid is
        doing, which is rules 5's "token churn on one live track migrates the
        entity" and must not regress into a person flickering out of the room
        because their embedding drifted into a fresh provisional cluster.
        """
        existing = self.entities.get(key)
        # The same live track under a different (weaker) key: migrate the row
        # rather than open a second one. rules 5: "token churn on one live
        # track migrates the entity".
        old_key = next((k for k, e in self.entities.items()
                        if e.track_id == track.track_id and k != key), None)
        if old_key is not None:
            moving = self.entities.pop(old_key)
            if existing is None:
                #: TASK 149: counted HERE, where the row's key really changes,
                #: and not in the merge branch below -- that branch keeps
                #: `existing.key` and folds a second row into it, which is a
                #: different event and would inflate a direction that is being
                #: read as "this entity moved".
                was_rung, new_rung = key_rung(old_key), key_rung(key)
                if new_rung > was_rung:
                    self.key_migrated_up += 1
                elif new_rung < was_rung:
                    self.key_migrated_down += 1
                    if was_rung == _RUNGS["id:"]:
                        self.key_demoted_from_id += 1
                else:
                    self.key_migrated_lateral += 1
                moving.key = key
                self.entities[key] = moving
                if track.status == STATUS_KNOWN and track.label:
                    #: TASK 112 C.13: THE EVIDENCE, BESIDE THE CLAIM.
                    #:
                    #: This event carried `identity`, `pid` and `was_key` and
                    #: nothing else, so a resolution was an assertion with no
                    #: score attached and the 426 rows on gx10-1 cannot be sorted
                    #: into the confident ones and the coin tosses. Ryan's reading
                    #: of them is that most were false -- "either my face in
                    #: different lighting or a hallucination of background detail
                    #: or a picture on the wall. Only a few were genuinely another
                    #: person" -- and nobody can move `MATCH_THRESHOLD` off 0.4
                    #: on that sentence alone.
                    #:
                    #: Counts and scores only. No new name and no new text: the
                    #: identity was already on the row, and `label` is the only
                    #: word here.
                    emitted.append(Event("person.identity_resolved", now, key,
                                         identity=track.label, pid=track.pid,
                                         detail=_resolution_evidence(track,
                                                                     old_key)))
                    moving.identity = track.label
                else:
                    # TASK 111: the OTHER rung of rules 5's ladder.
                    #
                    # `anon:<pid>` -> `id:<name>` has left a trace since task
                    # 35 -- the `was_key` above, 426 rows on gx10-1. The rung
                    # below it, `tr:<track_id>` -> `anon:<pid>`, left NONE, so
                    # 86 `tr:` episodes could not be joined to the `anon:` rows
                    # they became and 136 `tr:` rows sit with a NULL pid that
                    # did in fact resolve. The console's person story joins on
                    # `was_key` (`perception_views.py:729`) and simply could not
                    # see across this one.
                    #
                    # One field, `was_key`, in the same spelling, at the moment
                    # the key changes -- which is the only moment both keys
                    # exist. Its own event rather than the one above, because
                    # no identity was resolved here and because
                    # `person.identity_resolved` is one of `ROOM_EVENT_TYPES`:
                    # reusing it would put "identity resolved" lines in ROOM.md
                    # about strangers, changing what the robot is told about
                    # its own room as a side effect of an audit field.
                    #: TASK 174: `to_key` and `direction` are written HERE,
                    #: before `_ledger_event` redirects the row's `key` to the
                    #: survivor -- which is the whole fault: `key` is the new
                    #: spelling for THIS event, so the redirect turned a
                    #: demotion into a row that reads as a promotion. The
                    #: redirect and its `retired_from` stamp are unchanged;
                    #: these two fields make the row readable without the
                    #: `COALESCE(retired_from, key)` reconstruction, which an
                    #: alarm whose healthy value is 0 has to be.
                    emitted.append(Event(
                        "person.key_migrated", now, key,
                        identity=track.label, pid=track.pid,
                        detail={"was_key": old_key,
                                PERSON_MIGRATION_TO_KEY: key,
                                PERSON_MIGRATION_DIRECTION:
                                    migration_direction(old_key, key)}))
                self._rekeyed(moving, now, emitted, prior_seen)
                return moving
            # Both keys exist: one human, two rows. Keep the older row's
            # history -- `first_seen` is what `present_duration_s` and the
            # arrival wake are measured from.
            existing.first_seen = min(existing.first_seen, moving.first_seen)
            existing.sightings += moving.sightings
            existing.entered = existing.entered or moving.entered
            return existing
        if existing is not None:
            return existing
        if not self.admitted(track, now):
            return None
        entity = PersonEntity(key=key, track_id=track.track_id,
                              first_seen=track.first_seen, last_seen=now,
                              identity=track.label, pid=track.pid,
                              status=track.status)
        self.entities[key] = entity
        return entity

    def _rekeyed(self, entity: PersonEntity, now: float, emitted: list[Event],
                 prior_seen: dict[str, float | None] | None = None) -> None:
        """A row that is already in the room has just moved UP rules 5's
        ladder. Task 35 Part C.

        WHY THIS FUNCTION HAD TO EXIST, AND IT IS THE SAME REASON TWICE. The
        enter pass answers two questions at once -- is this row in the room,
        and is this person somebody we have a name or a pid for -- and it
        answers them at the moment the ROW IS BORN. That was safe while the
        row could not be born before the answer: the 3.0 s unknown-enter hold
        this part deleted was longer than section 2's 2.0 s strict entry, so a
        person who was going to be recognised was recognised first and entered
        as `id:<name>`. Part C's presence floor is 8 detections, about 0.9 s,
        so the row is now born BEFORE the name and before the pid, migrates
        afterwards, and `_maybe_enter` will never run for it again
        (`entity.entered`). Both of the enter pass's identity-shaped
        consequences would have been lost in that gap:

          * `arrival:<name>` -- task 32 D.2's greeting by name on return, and
            the whole of Part A. Note what the live rows already said before
            this part: of **the 372 `person.enter` rows from the store's
            first (2026-09-12T01:34:40.868Z) through 2026-09-13T10:37:17.983Z**
            on gx10-1, **329 are keyed `anon:<pid>`, 34 `tr:<id>` and 9
            `id:<name>`**
            (`SELECT ... FROM ledger WHERE json_extract(json,'$.event') =
            'person.enter'`).

            **THE WINDOW WAS WRITTEN AS "today" AND IS NOT** (gx10-1's rebuild,
            2026-09-28). It is all-time as of the read: about 33 hours spanning
            TWO days, ending 34 minutes before the commit that carried it. Four
            plausible readings of "today" give 267, 325, 376 and 376 rows, and
            the published 372 is none of them -- so the figure reproduces to the
            row only at a cutoff nobody wrote down, and anyone re-deriving it as
            written gets 267 and concludes it is broken. A window named by a
            deictic word expires when its writer walks away; this one now carries
            its stamps.

            **AND 4 OF THE 9 `id:` ARE RESTART REHYDRATIONS**, not recognitions:
            a restart re-enters a person already in `entities` under their
            existing durable key, at the TOP of the ladder, because the tracker
            never met them. 44 % of that cell, against 1.5 % of `anon:` and
            **0 of 34 `tr:`** -- and that zero is the control, since a rehydrated
            enter structurally cannot be on the bottom rung.

            Which of the two numbers is right depends on the question, and both
            are: the wake is REACHED by a rehydrated enter (`identity` is set, so
            `_maybe_arrival_wake` runs), so **all 9 count for reachability** and
            "one entry in forty" below stands. For "how often does a person climb
            to `id:` on sight" the figure is **5 of 372**, and a reader who takes
            the 9 as a recognition rate overstates it by 80 %.

            The distribution is what it is because the deployed pipeline has a
            ledger and
            mints a pid a second before the vote names anybody. So the wake
            was already firing on one entry in forty, and Part A's arithmetic
            fix could not reach the other thirty-nine. This is not a
            regression Part C introduced; it is one Part C made visible in a
            unit test that had no ledger in it.
          * `person.reappear` -- rules 5's "a same-key re-enter within 600 s".
            The key it is same-as is the NEW key, so the check has to run
            where the key changes or a person who steps out and back in enters
            twice as a stranger and never reappears at all.

        The `person.enter` itself is NOT re-emitted: the room said somebody
        came in when they came in, and `person.identity_resolved` (emitted by
        the caller) is what says who it turned out to be.
        """
        if not entity.entered:
            # It has not entered the room yet, so the enter pass a few lines
            # later in `tick()` will ask both questions itself, under the new
            # key, and asking them twice would pop `_departed` here and turn
            # that row's `person.reappear` into a second `person.enter`.
            return
        left_at = self._departed.pop(entity.key, None)
        if left_at is not None and (now - left_at) <= PERSON_ENTER_REFRACTORY_S:
            emitted.append(Event("person.reappear", now, entity.key,
                                 identity=entity.identity, pid=entity.pid,
                                 detail={"away_s": round(now - left_at, 3)}))
            return
        # Not a re-enter, so this is the first time this HANDLE has been
        # present in this visit: the same question `_maybe_enter` asks for a
        # row that is born already named, asked at the moment the handle
        # arrives instead.
        #
        # TASK 210 DROPPED THE `if entity.identity:` HERE TOO, and this is the
        # other half of the `tr:` refusal above. The ladder is
        # `id:<name>` / `anon:<pid>` / `tr:<track id>`, so a stranger's handle
        # improves `tr: -> anon:` the moment the ledger mints them -- 468 such
        # migrations in fifteen days on gx10-1 -- and THAT is the instant an
        # unnamed person becomes someone to wake for. Without this call the
        # mint-gated wake above could never fire for a person who arrived as a
        # bare track, which is every stranger: `_maybe_enter` runs once per
        # entity and by the time the pid exists the entity has already entered.
        self._maybe_arrival_wake(entity, now, prior_seen)

    # ---- enter / leave ---------------------------------------------------

    def _maybe_enter(self, entity: PersonEntity, now: float,
                     emitted: list[Event],
                     prior_seen: dict[str, float | None] | None = None) -> None:
        """rules 5: a same-key re-enter within `600 s` is a `person.reappear`.

        TASK 35 PART B.1 TOOK THE 3.0 s HOLD OUT OF THIS FUNCTION, and did not
        replace it with a shorter one. The hold existed to keep a 2 s
        face-lock wobble from emitting an enter/leave pair; the floor that
        decides whether this row exists at all is `persons.MINT_FRAMES`
        consistent observations within `persons.MINT_WINDOW_S` -- counted over
        DETECTIONS by `admitted` since Part C's correction -- which a wobble
        cannot produce and which is served before the row is opened. Holding an
        admitted row for a further three seconds would be a second floor again,
        and the part is that there is one.

        A **known** identity enters at once, as before: section 2's strict
        entry (2.0 s of 70 %-agreeing votes at mean cosine >= 0.40) is a
        longer and stricter hold than either.
        """
        if entity.entered or not entity.in_view(now):
            return
        entity.entered = True
        left_at = self._departed.get(entity.key)
        if left_at is not None and (now - left_at) <= PERSON_ENTER_REFRACTORY_S:
            emitted.append(Event("person.reappear", now, entity.key,
                                 identity=entity.identity, pid=entity.pid,
                                 detail={"away_s": round(now - left_at, 3)}))
        else:
            emitted.append(Event("person.enter", now, entity.key,
                                 identity=entity.identity, pid=entity.pid))
            # TASK 210: THE ENTER BRANCH LOSES ITS IDENTITY GUARD, AND THE
            # REAPPEAR BRANCH ABOVE DELIBERATELY DOES NOT GAIN THE CALL.
            #
            # The guard was `if entity.identity:`, and gx10-1's census
            # (results 210 section 1) measured what it cost: `person.enter`
            # carried a non-NULL `$.identity` on 0 of 98 rows in a day --
            # 71 of them redirected onto the `id:` rung from `anon:` by
            # rewrite, so unnamed when they were emitted -- which made the
            # guard False every time and the wake fire zero times. Design 67
            # says "a new person is detected"; a robot that wakes only for a
            # face it has already named is asleep for every stranger and for
            # Ryan on the anon rung.
            #
            # **THE REAPPEAR BRANCH IS A SECOND GATE IN FRONT OF THE RE-GREET
            # CLAUSE, NOT AN OVERSIGHT.** That is the one thing the census
            # could not see -- it counted rows, and this is a rule about which
            # branch a row is in -- and a docstring written before any of 210
            # says it outright (`tests/rules/test_perception_identity_linger
            # .py::test_a_return_inside_the_enter_refractory_is_a_reappear_
            # not_a_greeting`: "301 s away -- past `REGREET_AFTER_SECONDS`
            # 300, inside `PERSON_ENTER_REFRACTORY_S` 600 -- produces
            # `person.reappear` and NO greeting, today and before task 36 ...
            # this is a second gate in front of it").
            #
            # 210's first cut put this call below the if/else so both branches
            # reached it, on the census's reading that the branch carrying the
            # identity was the branch that never asked. It minted a wake for a
            # 301 s return: a person the room knows came back, which is what
            # `person.reappear` MEANS. The window is 300 to 600 s exactly --
            # inside 300 the re-greet clause catches it, past 600 it is an
            # enter -- so the fault was invisible to every fixture that did
            # not sit in it. A reappear is never an arrival, so the wake
            # belongs to the enter branch alone.
            self._maybe_arrival_wake(entity, now, prior_seen)
        self._departed.pop(entity.key, None)

    def _maybe_leave(self, entity: PersonEntity, now: float,
                     emitted: list[Event]) -> None:
        """rules 1's forget rule, then rules 5's 12 s hold.

        `person_should_leave` is `age > PERSON_TTL_S and persistence < 0.05`
        and **nothing else** -- no viewpoint clause (caveat 4; section 1's
        "Not found": "a viewpoint condition on `person.leave`").
        """
        age = now - entity.last_seen
        if not person_should_leave(age, entity.persistence):
            return
        if entity.leave_pending_since is None:
            entity.leave_pending_since = now
            return
        if (now - entity.leave_pending_since) < PERSON_LEAVE_HOLD_S:
            return
        del self.entities[entity.key]
        self._departed[entity.key] = now
        if entity.entered:
            emitted.append(Event("person.leave", now, entity.key,
                                 identity=entity.identity, pid=entity.pid,
                                 detail={"present_s": round(now - entity.first_seen, 3)}))

    # ---- wakes -----------------------------------------------------------

    def _maybe_arrival_wake(self, entity: PersonEntity, now: float,
                            prior_seen: dict[str, float | None] | None = None) -> None:
        """rules 7, "`arrival:<name>`": only if last seen `>= 300 s` ago.

        THE 300 s IS MEASURED FROM THE LAST SIGHTING **BEFORE THIS TICK**, and
        that clause is task 35 Part A. The docstring that stood here said this
        could "never fire on this slice -- the gallery is empty (B.1.7:
        `gallery.NO_ENROLMENT`)", and that is exactly why the defect below
        lived through four slices unseen: it was written knowing it could not
        be exercised, and 2026-09-13 is the first night this box's gallery has
        held anybody. On the first live run with a name in it, Ryan walked back
        in after twenty-four minutes out of view -- four times
        `IDENTITY_LINGER_S` -- and no wake was minted (results 34, "The
        arrival wake -- IT CAN NEVER FIRE"):

            people.py, sighting loop:  identity_last_seen[label] = now
            people.py, same tick:      _maybe_enter -> _maybe_arrival_wake
                                       last = identity_last_seen[label]
                                       now - last == 0.0 < 300 -> return

        The sighting that MAKES the person known is the same sighting the
        re-greet clause was asking about, so the answer was always "seen zero
        seconds ago" and no absence of any length -- twenty-four minutes,
        twenty-four hours -- could ever satisfy it.

        WHY THE PRE-TICK VALUE IS PASSED IN RATHER THAN THE STAMP BEING MOVED.
        Three orderings fix the arithmetic; only one leaves every other reader
        of `identity_last_seen` seeing exactly what it saw before, and that map
        has readers outside this function INSIDE THE SAME TICK:

          * `identity_states` (below) -- rules 6's tri-state. `uncertain` is
            "confirmed within `IDENTITY_LINGER_S` **and** some unresolved track
            is in frame", read straight off this map. It is called from
            `snapshot()`, which `room.RoomStage` calls in the tick's **publish**
            stage, after `update` (rules 10's phase order) -- the same tick,
            one stage later.
          * `room.py:791`, the lingering-identity rows: `identity_last_seen`
            again, for the `id:<name>` row written for somebody the tri-state
            calls `uncertain`, including its `last_seen` wall stamp.
          * both of those land in `state.room_now.identity_states` and in
            `entities`, which is what `brain/turn/gates.py` and the render read.

        So "stamp after the enter pass" would leave the map one tick stale for
        a window that spans the publish stage if the two loops were ever
        reordered again, and "copy the map at the top of the tick" pays for a
        copy of every name on every tick to answer a question about one. The
        stamp stays where it is, in the sighting loop, so the published
        tri-state and the lingering rows are byte-for-byte what they were; what
        moves is one value, for the labels this tick actually sighted, handed
        to the one function whose rule is about the past. Nothing outside
        `people.py` changes, and nothing outside this function reads
        `prior_seen`.

        `prior_seen` is optional: called without it (a direct unit call), the
        map is read as before. A label absent from it was not sighted this
        tick, so the map is already the pre-tick value for that name.

        TASK 210: THE SUBJECT IS NOT ALWAYS A NAME, and before 2026-10-16 this
        function could only be reached for someone who had one. Three subjects,
        in this order, and the order is the whole of the design:

          * `entity.identity` -- a named person. Unchanged in every respect:
            same map, same clause, same `arrival:<name>` kind, same sentence.
          * `entity.was_known_as` -- WHO THIS ROW WAS, when the gallery vote has
            let go but the track is still being followed (Part H.1's field).
            This is the demotion case and it is why the churn does not reach
            here: `track.py`'s identity-linger clause sets `status, label =
            UNCERTAIN, None` the instant the vote lapses, so a re-minted Ryan
            arrives with `identity` None on the `anon:` rung -- 0.30 demotions
            per `person.enter` measured (CLAUDE.md, decision 60's reading). Were
            the subject the KEY there, every demotion would be a fresh arrival
            and the robot would wake over and over while he sat still. Asking
            `was_known_as` first means the clause looks his real last sighting
            up under his real name and refuses, which is the same answer it
            gave before 210 and the reason this widening is not a churn.
          * `entity.key` -- a genuine stranger, `anon:<pid>` or `tr:<id>`,
            against `key_last_seen`. A SEPARATE MAP from `identity_last_seen`
            for the reason given where it is declared.

        A SUBJECT THAT IS A NAME SPEAKS AND ONE THAT IS A KEY DOES NOT, and
        that is decided downstream, in `brain/mind_loop/presence.py`'s
        vocabulary, not here: perception says a person arrived and the brain
        decides whether there is anything to say about it. The two key spaces
        are disjoint (a roster key carries a colon, `NAME_RE` forbids one), so
        one `prior_seen` carries both without ambiguity.
        """
        name = entity.identity or entity.was_known_as or ""
        #: **A BARE TRACK IS A CANDIDATE, NOT YET A PERSON** (gx10-1's replay
        #: gate, 2026-10-16, and it refuted the first version of this method).
        #:
        #: `entity_key`'s bottom rung is `tr:<track id>`, and an entity sits
        #: there from the moment `_bind` admits it until the ledger mints a
        #: pid. The first cut of 210 keyed the unnamed wake on `entity.key`
        #: and so fired on that rung: the replays show `arrival:tr:df0a8a` at
        #: 1.126 s against a person whose pid (`7c32c7`) does not exist yet.
        #: The claim this replaces -- "floored by the mint rule, one wake per
        #: newly minted anonymous person" -- WAS FALSE, because the mint floor
        #: guards the PID and the `tr:` rung is one below it. A track lost and
        #: re-acquired takes a new `tr:` key, so that shape was one wake per
        #: TRACK: the churn the `was_known_as` arm above exists to prevent,
        #: arriving through the key arm instead of through a demotion.
        #:
        #: So an unnamed subject needs a MINTED pid. `person.enter` on the
        #: `tr:` rung still happens and still says somebody is there; what it
        #: does not do is wake a sleeping robot for a face the room has not
        #: yet decided is a person. That is Ryan's own caveat in the words he
        #: used -- "even if we are being conservative with reacting to camera
        #: tracks because of the ghosts" -- and the promotion to `anon:<pid>`
        #: asks this question again through `_rekeyed`, one rung later.
        if not name and entity.key.startswith(TRACK_RUNG):
            return
        #: TASK 358: one wake per entry. An unnamed subject already held is
        #: not held twice (a lateral `anon:A -> anon:B` rekey inside the grace
        #: is the same person); a NAMED subject takes over its own hold, and
        #: the wake it decides carries the ENTRY's instant, not the naming's.
        held = None
        if name:
            held = self._held_arrivals.pop(id(entity), None)
            if held is not None:
                self.arrival_holds_named += 1
        elif id(entity) in self._held_arrivals:
            return
        at = now if held is None else held[2]
        subject = name or entity.key
        if prior_seen is not None and subject in prior_seen:
            last = prior_seen[subject]        # as it stood BEFORE this tick
        elif name:
            last = self.identity_last_seen.get(subject)
        else:
            last = self.key_last_seen.get(subject)
        if last is not None and (at - last) < REGREET_AFTER_SECONDS:
            return
        wake = {
            # The kind NAMES THE SUBJECT: a name for someone we can greet, the
            # roster key for someone we cannot. `presence.vocabulary` reads the
            # difference and refuses to speak for the second -- deliberately,
            # and recorded as wake-only rather than as an unknown kind.
            "kind": f"arrival:{subject}",
            "at": at, "identity": entity.identity, "key": entity.key,
            #: TASK 210: the LATCH'S subject. `PeopleModel` does not hold the
            #: ledger -- `PersonsStage` holds both -- so the per-person latch
            #: is applied where the wake is drained and this is the field it
            #: is applied by. `None` for a person with no pid, which only a
            #: NAMED entity can be here (the bare-track refusal above is what
            #: keeps an unnamed one from reaching this line).
            "pid": entity.pid,
            "named": bool(name),
            "away_s": None if last is None else round(at - last, 3),
            #: TASK 219 STEP 4(c): HOW LONG THIS PROCESS HAS BEEN WATCHING, in
            #: the same clock and at the same instant as `away_s` above, so the
            #: two are comparable without anybody crossing a clock boundary.
            #:
            #: THE CONSUMER'S RULE, in one comparison: the away interval was
            #: watched end to end only if `away_s <= observed_s`. Anything more
            #: than that reaches back past this process's first tick, into time
            #: nobody here can speak for -- a restart, or the 12.5 minutes of
            #: 2026-10-17 that ended in one. `brain/mind_loop/presence._arrival`
            #: makes exactly that comparison and drops its "since you last saw
            #: them" clause when it fails: a gap is an arrival with no return
            #: clause, neither a long absence nor a first meeting.
            #:
            #: It is the seconds and not a flag on purpose. The flag is one
            #: comparison away, and the number is what a reader of the row needs
            #: to price a greeting afterwards -- a gap flag would say a wake was
            #: unobservable and not by how much.
            "observed_s": (None if self.watching_since is None
                           else round(at - self.watching_since, 3)),
        }
        if held is not None:
            wake["held_s"] = round(now - at, 3)
        if not name:
            # TASK 358: not written yet. `_resolve_held_arrivals` writes it at
            # the end of the grace, or drops it if he is named or gone first.
            self._held_arrivals[id(entity)] = (entity, wake, now)
            return
        self.wakes.append(wake)

    def _resolve_held_arrivals(self, now: float) -> None:
        """TASK 358: settle each held unnamed arrival, once.

        Run at the END of `tick()`, after the enter and leave passes, so a
        naming in this tick's sighting loop has already reached
        `_maybe_arrival_wake` through `_rekeyed` and popped its own hold. What
        is left here is one of:

          * NAMED by a path that did not ask the arrival question (the reappear
            branch of `_rekeyed`): dropped -- the named rule answered "no wake".
          * GONE: the row is no longer in the room model (left, or folded into
            another row) or is out of view: dropped, no wake.
          * LAPSED: the grace has run out on an unnamed row still in view: the
            ONE `arrival:<key>` wake, keyed and pidded as the row is NOW (a
            lateral re-mint inside the grace moved it), with the entry's
            instant and `held_s`.
        """
        for hid, (entity, wake, entry_at) in list(self._held_arrivals.items()):
            if (entity.identity or entity.was_known_as
                    or key_rung(entity.key) == _RUNGS["id:"]):
                del self._held_arrivals[hid]
                self.arrival_holds_named += 1
                continue
            if self.entities.get(entity.key) is not entity or not entity.in_view(now):
                del self._held_arrivals[hid]
                self.arrival_holds_gone += 1
                continue
            if (now - entry_at) < self.arrival_id_grace_s:
                continue
            del self._held_arrivals[hid]
            self.arrival_holds_lapsed += 1
            self.wakes.append({**wake, "kind": f"arrival:{entity.key}",
                               "key": entity.key, "pid": entity.pid,
                               "held_s": round(now - entry_at, 3)})

    # ---- views -----------------------------------------------------------

    def occupancy(self, now: float) -> Occupancy:
        """TASK 35 PART B.3: the ONE pass. Everything the room publishes about
        who is present is derived from the object this returns, so the count,
        the names, the tri-state and each roster row's `in_view` flag are one
        reading of `entities` at one instant and cannot contradict each other.
        """
        in_view: set[str] = set()
        names: set[str] = set()
        unknowns = 0
        for entity in self.entities.values():
            if not entity.in_view(now):
                continue
            in_view.add(entity.key)
            if entity.identity:
                names.add(entity.identity)
            else:
                unknowns += 1
        return Occupancy(now=now, in_view=frozenset(in_view),
                         names=tuple(sorted(names)), unknowns=unknowns)

    def identity_states(self, now: float, *, unresolved_in_frame: bool,
                        occupancy: Occupancy | None = None) -> dict[str, str]:
        """rules 6, "Tri-state": present / uncertain / (absent omitted).

        `occupancy` is the tick's single pass when there is one; called without
        it (a direct unit call) it takes its own.
        """
        occ = self.occupancy(now) if occupancy is None else occupancy
        out: dict[str, str] = {}
        for name in occ.names:
            out[name] = STATE_PRESENT
        if unresolved_in_frame:
            for name, ts in self.identity_last_seen.items():
                if name in out:
                    continue
                if (now - ts) <= IDENTITY_LINGER_S:
                    out[name] = STATE_UNCERTAIN
        return out

    def names(self, now: float) -> list[str]:
        """The known names currently in view. `room_now.people` (rules 13).

        Task 35 Part B.3: derived from `occupancy`, never from its own walk."""
        return list(self.occupancy(now).names)

    def unknowns(self, now: float, live_tokens: Iterable[str] = ()) -> int:  # noqa: ARG002
        """`room_now.unknown_count`: the unnamed people **in view**.

        THIS IS A DELIBERATE DIFFERENCE FROM THE CARRIED RULE AND THE REASON IS
        CAVEAT 8. rules 5, "Occupancy" reads `unknown_count = len(live_tokens)`
        and `AnonLedger.unknown_count` carries that **verbatim**; what is
        counted here is entities in view instead, for two reasons that only
        exist on this stack:

          * **The token set is instantaneous and our tick is not.** A live
            token exists only for a face embedded on THAT tick. RRRobot could
            read it directly because its unchanged branch returned early and
            never ticked the room model (caveat 8) -- so it only ever sampled
            ticks with a fresh frame. We tick the room model on every tick, by
            design, and at 8 Hz roughly a quarter of them are stale
            (`bench/31/gx10-1/tick-smoke-b2-persons.log`: 45 stale of 160). A
            token count would flap 1, 0, 1, 0 several times a second, and
            `n_present` is read by `brain/src/brain/turn/gates.py:481` where
            `solo = n_present <= 1` decides whether the robot answers.
          * **A face turned past the yaw gate is not embedded**, so a person
            looking away holds no token at all while their track is perfectly
            alive.

        The smoothing is not invented either: it is rules 1's **in-view grace**,
        "4.0 s since last sighting = currently in view", which is the row that
        exists for exactly this question. And the fragment problem the token
        count solved is already solved upstream, by the entity keying
        (rules 5): once a pid exists every fragment of one person is one row.

        `AnonLedger.unknown_count` keeps the carried rule for anything that
        wants the instantaneous figure; `live_tokens` is accepted and ignored
        here so the two can be compared at a call site without a signature
        change.

        Task 35 Part B.3: derived from `occupancy`, never from its own walk.
        """
        return self.occupancy(now).unknowns

    def room_events(self, now: float) -> list[Event]:
        """rules 7: the four ROOM.md types, at most 5, within 60 s."""
        recent = [e for e in self.events
                  if e.type in ROOM_EVENT_TYPES and (now - e.at) <= ROOM_EVENT_WINDOW_S]
        return recent[-ROOM_EVENT_MAX:]

    def snapshot(self, now: float, *, live_tokens: Iterable[str] = ()) -> dict[str, Any]:
        """TASK 35 PART B.3: ONE `occupancy()` call feeds every occupancy key
        in this dict, and `in_view` carries the pass's own membership so
        `room.RoomStage.payload` stamps each roster row from it instead of
        asking a fourth time. Before this part `names`, `unknowns`,
        `n_present` (which called both again), `identity_states` and the
        roster were five independent walks of `entities`."""
        occ = self.occupancy(now)
        unresolved = any(e.identity is None for e in self.entities.values()
                         if e.key in occ.in_view)
        return {
            "now": now,
            "people": [e.as_dict(now) for e in self.entities.values()],
            "names": list(occ.names),
            "unknowns": occ.unknowns,
            "n_present": occ.n_present,
            "in_view": sorted(occ.in_view),
            "identity_states": self.identity_states(
                now, unresolved_in_frame=unresolved, occupancy=occ),
            "events": [e.as_dict() for e in self.room_events(now)],
        }


# ======================================================================
# the two tick stages
# ======================================================================


def face_brightness(frame: Any, bbox: Sequence[float]) -> float | None:
    """Mean luma of the face box, 0..1, for `persons.prototype_bucket`.

    None when there is no frame -- a stale tick, or a `FaceStage` that never
    saw one. `persons.prototype_bucket` gives None its own band rather than
    guessing a value.
    """
    if frame is None:
        return None
    try:
        h, w = frame.shape[:2]
        x1, y1 = max(0, int(bbox[0])), max(0, int(bbox[1]))
        x2, y2 = min(w, int(bbox[2])), min(h, int(bbox[3]))
        if x2 <= x1 or y2 <= y1:
            return None
        return float(frame[y1:y2, x1:x2].mean()) / 255.0
    except Exception:  # noqa: BLE001 -- brightness is a bucket key, never a gate
        return None


class PersonsStage:
    """`assign` and `update`, the two names rules 10's phase table uses.

    rules 10, "Tick phases": "fetch, decode, motion, detect, identify,
    **assign**, **update**, publish". `tick.py` times whatever it is handed, by
    name, with no change to itself, and B.1 attached `detect` and `identify`
    the same way. So the ring's stage table after this part reads exactly like
    the rules file's phase list, minus `motion` -- which is the one stage this
    slice cannot build (`track.NoCameraMotion`).

    CAVEAT 8, AT THIS SEAM TOO. Both stages are called on every tick. On a
    stale tick `FaceStage.last.fresh` is False and its face list is empty, so
    `assign([])` ages every track, `assign_tick([])` clears the ledger's live
    tokens (section 5's FATAL-1) and the room model decays. A frozen camera
    empties the room at exactly the rate a dark one does.
    """

    def __init__(self, faces: Any, *,
                 tracker: TrackManager | None = None,
                 ledger: AnonLedger | None = None,
                 people: PeopleModel | None = None,
                 crops: Any = None,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.faces = faces
        #: TASK 35 PART D: the mint's crop writer (`mint_crops.MintCrops`), or
        #: None. This object is where it belongs because this is the only one
        #: that holds the frame, the track's box and the ledger's answer in the
        #: same tick. `build_stages` supplies it on the deployed path; a test,
        #: a replay and every existing caller pass nothing and write no files.
        self.crops = crops
        self.tracker = tracker or TrackManager(motion=NoCameraMotion())
        # `now=clock()` SEEDS THE CONSOLIDATE TIMER. `AnonLedger` defaults it to
        # 0.0 and `now` is `time.monotonic()` -- the box's uptime -- so an
        # unseeded ledger runs its 60 s pass on the FIRST tick of every run.
        # Task 32 Part A.2 hangs the durable save off that pass, and a save on
        # tick 1 writes the bank back before the run has seen a face.
        self.ledger = ledger or AnonLedger(now=clock())
        self.people = people or PeopleModel()
        self._clock = clock
        self._now = clock()
        self.last_assign: Any = None
        self.last_events: list[Event] = []
        self.pending_wakes: list[dict[str, Any]] = []
        #: TASK 210: arrival wakes MINTED, process-life -- the denominator
        #: without which `arrival_wakes_latched` cannot be read (see the
        #: pair's note in `describe`).
        self.arrival_wakes_minted = 0
        #: TASK 210: arrival wakes the per-person latch refused, process-life.
        #: A fail-open path writes a row or moves a counter a census can read;
        #: this is that counter, and it is what tells "the latch is working"
        #: from "no stranger has arrived" -- two readings that are otherwise
        #: the same absence.
        self.arrival_wakes_latched = 0
        self.ticks = 0
        self.stale_ticks = 0
        #: Task 35 Part C.1: the merges this process has performed, in order.
        #: `persons_store` publishes them; the console and the results read
        #: them; nothing gates on them.
        self.merges: list[dict[str, Any]] = []

    def _one_face_one_key(self, now: float) -> dict[str, str]:
        """BRIEF 414 (1): which unidentified detected tracks are faces the room
        has ALREADY identified, as `{track_id: identified key}`.

        THE CASE (2026-11-08 07:31-08:00Z, read-only on gx10-1's store). One
        person in frame, identified as Ryan; the detector saw ONE face per tick
        (`faces.embed_divergence.faces_seen_tick` 1 throughout), but the tracker
        held a SECOND live track on that face -- the detection hopping between
        two tracks while the other coasted on its 4 s TTL. The second track had
        never been `known`, so it carried no identity and no linger, its face
        drifted below theta against his bank (best cos 0.29 to 0.43, all
        against `450ed9` or the phantom minted before it), and the ledger minted
        6db657, 4ab6b6, c3ab35 and 52a12b (and three more that later merged)
        while the brain's census read "1 in frame, 1 identified".

        THE RULE, the brain's `presence.frame_census` read on this side: a new
        anon id is not minted while the persons in frame are no more than the
        persons identified. Both numbers are this object's own:

          * PERSONS IN FRAME: the tracks detected on this tick, as distinct
            boxes -- an unidentified detection whose box overlaps an identified
            detected track (`SAME_BOX_IOU`) is that person's second detection,
            not a second person;
          * IDENTIFIED: the names the room holds -- carried by a live track
            this tick (`known`, or `uncertain` inside the hold), in view on the
            room model, or seen within `IDENTITY_LINGER_S` -- the same 600 s
            the brain's census inherits from `identity_states`.

        When the frame holds MORE persons than identified (two faces, one
        named), nothing is returned and the stranger mints as before. The
        COST, the same accepted miss as brief 413's: a real stranger who
        arrives inside the 600 s after Ryan's last sighting, alone in frame,
        is clustered but not minted until the count says there is somebody
        unaccounted for.
        """
        live = self.tracker.live()
        carried = {t.track_id: name for t in live
                   if (name := t.carried_identity(now)) is not None}
        detected = self.tracker.detected()
        unidentified = [t for t in detected if t.track_id not in carried]
        if not unidentified:
            return {}
        names = set(carried.values())
        names.update(self.people.occupancy(now).names)
        names.update(n for n, ts in self.people.identity_last_seen.items()
                     if (now - ts) <= IDENTITY_LINGER_S)
        if not names:
            return {}
        identified_boxes = [t for t in live if t.track_id in carried]
        same_box: dict[str, str] = {}
        for t in unidentified:
            for other in identified_boxes:
                if other.misses == 0 and iou(t.bbox, other.bbox) >= SAME_BOX_IOU:
                    same_box[t.track_id] = f"id:{carried[other.track_id]}"
                    break
        in_frame = len(detected) - len(same_box)
        if in_frame > len(names):
            return {}
        # The key it coincided with: the box it overlaps, else a live track's
        # carried name (the coasting one of the 11-08 shape), else the room's.
        fallback = (f"id:{sorted(set(carried.values()))[0]}" if carried
                    else f"id:{sorted(names)[0]}")
        return {t.track_id: same_box.get(t.track_id, fallback) for t in unidentified}

    def _minted_rows(self, now: float) -> list[Event]:
        """One `person.minted` event per mint this tick, drained from the
        ledger and joined to the track that caused it.

        The join is by pid: `assign_tick` has just written each track's `pid`,
        so the track holding the new pid is the one that minted it. A mint with
        no track -- which nothing produces today -- carries nulls rather than a
        guess, because a status this object did not read is not a status.
        """
        out: list[Event] = []
        by_pid = {t.pid: t for t in self.tracker.live() if t.pid}
        for row in self.ledger.mints:
            track = by_pid.get(row["pid"])
            out.append(Event(
                "person.minted", now, f"anon:{row['pid']}",
                pid=row["pid"],
                detail={
                    **{k: v for k, v in row.items() if k != "pid"},
                    "status": None if track is None else str(track.status),
                    "motion_validated": None if track is None
                                        else bool(track.motion_validated),
                },
            ))
        self.ledger.mints.clear()
        return out

    def _identity_edge_rows(self, transitions: list[dict[str, Any]],
                            now: float) -> list[Event]:
        """One row per IDENTITY EDGE per track, and never one per frame.

        TASK 237 STEP 2. The two edges brief 237 names -- named to lost and
        lost to named -- read off `TrackManager.update`'s transition list,
        which is built from `was_label` and `label` either side of the one
        call to `recompute` that changes them. A relabel (one name to a
        DIFFERENT name) is neither of the two and gets no row here; it is
        already `person.identity_resolved`'s event.

        **WHY THIS IS A TRANSITION ROW AND NOT A STATE ROW.** `update` appends
        a transition only when `(status, label)` actually moved or the
        attention flag flipped, so a track voting `None` on every one of forty
        frames produces ONE entry on the frame its label went away and none on
        the other thirty-nine. A row per frame at the tick rate would be about
        eight rows a second per person -- the `camera_motion.shifts` mistake
        (180,310 rows read as a day's worth) all over again, and useless for
        the question "when did the vote let go".
        `tests/rules/test_perception_losing_vote.py` asserts the COUNT over
        forty frames with one transition, not merely that a row exists.

        THE SCORE AT THE EDGE, FROM BOTH SIDES OF THE BAR. `match_score` is
        the winner's top-K mean and is null on a named-to-lost edge;
        `match_best_below` is the best mean that did not clear
        `gallery.MATCH_THRESHOLD` and is null on a lost-to-named edge. A row
        with both null is a track whose edge was driven by something other
        than a scored frame (an embed failure window, a merge), and that is a
        reading rather than a gap.

        NO LOSING LABEL AND NO LOSING KEY -- SAID PRECISELY, BECAUSE THE
        IMPRECISE VERSION OF THIS SENTENCE IS FALSE. `was_label` is in the
        transition dict this method is handed and is published as NO FIELD of
        this row. What the row's `key` carries is the ENTITY's own key, chosen
        by `entity_key` from what the track can still CARRY -- and during the
        identity linger (`IDENTITY_LINGER_S`, 600 s) that is still
        `id:<name>`, so a named-to-lost row for a track that was Ryan is keyed
        `id:Ryan` with `identity` null. That is not the loser's identity
        leaking: it is the room model's own key for a row the robot has
        already published under that name on the roster, in `entities` and in
        every sibling person event, and a row keyed any other way could not be
        joined to that person's story.
        THE CASE THE PRIVACY RULE IS ABOUT IS THE OTHER ONE: a STRANGER whose
        face nearly matches a named person. Such a track was never named, so
        it produces no named-to-lost edge at all, and the score it nearly won
        with reaches only `match_best_below` on its own `tr:`/`anon:` row with
        no name anywhere near it -- which is what
        `test_the_losing_row_carries_no_label_no_key_and_no_pid_of_the_bank`
        asserts on the real row.
        """
        out: list[Event] = []
        for t in transitions:
            was, label = t.get("was_label"), t.get("label")
            if was is None and label is None:
                continue
            if was is not None and label is not None:
                continue
            track = self.tracker.tracks.get(str(t.get("track_id") or ""))
            if track is None:
                #: The track died inside this tick's merges. No row rather
                #: than a row of nulls: an edge nothing can be read off is not
                #: evidence about the vote.
                continue
            out.append(Event(
                PERSON_IDENTITY_EDGE, now, entity_key(track, now),
                identity=label, pid=track.pid,
                detail={
                    IDENTITY_EDGE_DIRECTION: (
                        IDENTITY_EDGE_LOST_TO_NAMED if label is not None
                        else IDENTITY_EDGE_NAMED_TO_LOST),
                    IDENTITY_EDGE_TRACK_ID: track.track_id,
                    IDENTITY_EDGE_STATUS: str(track.status),
                    IDENTITY_EDGE_WAS_STATUS: (
                        None if t.get("was_status") is None
                        else str(t.get("was_status"))),
                    MATCH_SCORE: (None if track.last_match_score is None
                                  else round(track.last_match_score, 4)),
                    MATCH_BEST_BELOW: (None if track.last_match_below is None
                                       else round(track.last_match_below, 4)),
                    MATCH_BELOW_GAP: (
                        None if track.last_match_below_gap is None
                        else round(track.last_match_below_gap, 4)),
                }))
        return out

    def _banked_rows(self, now: float) -> list[Event]:
        """One row per BANKING DECISION, drained from the ledger.

        TASK 237 STEP 2, and the row results 231 section 4 was reconstructed
        for want of. The ledger recorded the pid and the cosine where the
        decision is made (`AnonLedger.banked`); this joins each entry to the
        track holding that pid, which is where entity keys and rungs live, and
        asks the gallery whether that key has been retired into another.

        THE RUNG AND NOTHING MORE. `rung` is `id:`, `anon:` or `tr:` -- the
        PREFIX of the key, never the key, never the name and never the pid's
        owner. The pid itself rides on the event's own `pid` field, as it does
        on every sibling person event (`person.minted` publishes a pid and so
        does `person.enter`), but no human-readable name reaches this row.

        `merged_into_rung` IS THE ANSWER TO RESULTS 231 SECTION 4'S QUESTION,
        REDUCED TO WHAT MAY BE PUBLISHED. That note's measurement was a bank
        whose entity row is `merged_into` another NAMED person -- the name is
        the part that cannot go on a row beside a face, so what is published
        is whether the key resolves to a DIFFERENT key at all, and which rung
        that survivor sits on. `anon:` appending into a bank that resolves to
        an `id:` key is exactly the shape of that night, and it reads off this
        one field.

        THE RESOLVER IS THE GALLERY'S AND IT IS 60 s OLD. `Gallery.retired` is
        loaded from `entities.merged_into` on `FaceStage.reload_gallery`'s 60 s
        refresh, so a merge performed inside the last minute reads as
        unmerged here. That is a known staleness and it is named on the row by
        `merged_resolver`, rather than left for a reader to discover: a null
        there means no gallery was reachable at all, which is a different
        reading from `merged_into_rung` being null because the key is live.
        """
        out: list[Event] = []
        gallery = getattr(self.faces, "gallery", None)
        by_pid = {t.pid: t for t in self.tracker.live() if t.pid}
        for row in self.ledger.banked:
            track = by_pid.get(row["pid"])
            key = None if track is None else entity_key(track, now)
            survivor = None
            if key is not None and gallery is not None:
                resolved = gallery.canonical_key(key)
                survivor = None if resolved == key else resolved
            out.append(Event(
                PERSON_BANK_APPEND, now,
                key if key is not None else f"anon:{row['pid']}",
                identity=None if track is None else track.label,
                pid=row["pid"],
                detail={
                    **{k: v for k, v in row.items() if k != "pid"},
                    BANK_APPEND_RUNG: None if key is None else key_prefix(key),
                    BANK_APPEND_MERGED_RUNG: (
                        None if survivor is None else key_prefix(survivor)),
                    BANK_APPEND_MERGED_RESOLVER: (
                        None if gallery is None else BANK_RESOLVER_GALLERY),
                    BANK_APPEND_TRACK_STATUS: (
                        None if track is None else str(track.status)),
                }))
        self.ledger.banked.clear()
        return out

    # ---- stage: assign ---------------------------------------------------

    def assign_stage(self, slot: Any) -> None:  # noqa: ARG002 -- the slot is the tick's, the faces are the stage's
        # ONE clock reading per tick, taken here and reused by `update_stage`.
        # Not a tidiness point: `update_stage` matches `track.last_embedded`
        # against it to find the faces embedded THIS tick, and a second
        # `self._clock()` a few hundred microseconds later never equals the
        # first -- which silently fed the anonymous ledger an empty
        # observation list on every tick of the first live run
        # (`bench/31/gx10-1/tick-smoke-b2-persons.log`, superseded).
        now = self._now = self._clock()
        result = self.faces.last
        if not result.fresh:
            self.stale_ticks += 1
        self.last_assign = self.tracker.assign(result.faces if result.fresh else [], now)

    assign_stage.name = "assign"  # type: ignore[attr-defined]

    # ---- stage: update ---------------------------------------------------

    def update_stage(self, slot: Any) -> None:  # noqa: ARG002
        now = self._now
        self.ticks += 1

        # 1. votes, attention, the motion guard, then the two merges (rules 2, 4).
        #
        # TASK 237: THE RETURN VALUE IS NOW READ. `TrackManager.update`'s own
        # docstring has said since task 35 that it "returns the per-track
        # transitions the room model turns into events", and this call
        # DISCARDED them: the named-to-lost edge was computed on the tick it
        # happened, by the one object holding both the old and the new label,
        # and dropped. That is why results 231 could say Ryan was followed as
        # `anon:` for 26 min 52 s but not when the vote let go, or at what
        # score. `_identity_edge_rows` below is that edge, written down.
        transitions = self.tracker.update(now, self.last_assign)

        # 2. the anonymous ledger (rules 5). Every tick, including empty ones.
        frame = getattr(self.faces, "frame", None)
        observations: list[Observation] = []
        # BRIEF 414 (1): ONE FACE, ONE KEY -- read once, before the ledger.
        coincides = self._one_face_one_key(now)
        for track in self.tracker.detected():
            if track.embedding is None or track.last_embedded != now:
                continue
            # task 36 Part H.2: one reading per track per tick, used twice below
            linger = track.in_identity_linger(now)
            observations.append(Observation(
                key=track.track_id, embedding=track.embedding,
                yaw_ratio=track.yaw_ratio, eye_roll_deg=track.eye_roll_deg,
                # TASK 113 B.3 (Ryan, 2026-09-28: "Yes."): may this face mint?
                # `unknown_stable` means the bbox has been seen to MOVE -- the
                # motion guard gates that status and nothing else -- and `known`
                # means it is recognised. `identifying` is where a picture on the
                # wall stays for ever, and it is the one this refuses. Read from
                # the status recomputed at step 1 of THIS tick, so it cannot be
                # stale inside it, like the two facts below.
                may_mint=may_mint_for(track.status),
                # TASK 36 PART H.2: THE IDENTITY THE TRACK CARRIES CROSSES
                # THE BOUNDARY HERE, on the observation, because this is the
                # one object that holds both the track and the ledger -- the
                # same reason `pid_minted` is set in this method and nowhere
                # else, and the same reason G.2's `labelled_pids` is built
                # below rather than looked up inside the ledger. The track was
                # recomputed at step 1 of this tick, so both of these are this
                # tick's answer and cannot be stale inside it.
                #
                # TWO FACTS, NOT ONE, AND THE SECOND IS WHY. A track carries an
                # identity when it is `known` on this tick OR `uncertain`
                # inside its linger, and in both cases its pid must survive a
                # face the ledger cannot match -- that is `identity_pid`. The
                # linger alone is the narrower fact and decides the one case
                # the two differ on: a track with NO pid. Uncertain and
                # pid-less, the ledger says nothing (minting is exactly what it
                # must not do for a face it cannot read); known and pid-less,
                # it mints as it always did, which is how a named person gets a
                # first pid at all.
                identity_linger=linger,
                identity_pid=(track.pid if track.carried_identity(now)
                              else None),
                # Task 35 Part B.2: rules 3's attention flag, as the track
                # computed it (median over the window, with hysteresis). The
                # ledger reads it in the bank gate and nowhere else -- since
                # task 113 B.0.3 that is `persons.bank_gate_arms`, which
                # `bank_is_open` also calls and which is what
                # `AnonLedger._assign_one` asks, because the counters need to
                # know WHICH arm of the conjunction shut.
                attentive=track.attentive,
                brightness=face_brightness(frame, track.bbox),
                # Task 32 Part A.2: the crop's sharpness, measured once in
                # `faces_stage.identify_stage` on the aligned tile the
                # embedding came from and carried on the track beside it.
                quality=track.quality,
                # BRIEF 414 (1): the identified key this face coincides with,
                # or None when the frame holds a person nobody has identified.
                coincides_with=coincides.get(track.track_id),
            ))
        # TASK 35 PART D: WHAT A MINT IS, FROM OUT HERE. `_mint` is the only
        # thing inside `assign_tick` that adds a key to `ledger.persons` (a
        # merge retires one, the 14-day sweep removes one), so the keys that
        # appear across this one call ARE this tick's mints. The ledger is not
        # asked to announce them: rules 5's principle is that "the only thing
        # that crosses this module's boundary is a 512-d vector and a little
        # crop metadata", and a pixel buffer is neither.
        before_mint = set(self.ledger.persons) if self.crops is not None else ()
        tokens = self.ledger.assign_tick(observations, now)
        if self.crops is not None:
            self._write_mint_crops(before_mint, tokens, frame)
            self._drop_expired_crops()
        for track_id, token in tokens.items():
            track = self.tracker.tracks.get(track_id)
            if track is not None:
                #: TASK 113 B.3: A PROVISIONAL TOKEN IS NOT A PID, and before the
                #: mint guard nothing had to say so. `assign_tick` answers with
                #: the pid when it minted and with the CLUSTER's provisional id
                #: when it did not, and the comment below has always said the
                #: string alone cannot tell them apart. The old invariant was
                #: that by the time a track was admitted the ledger had minted,
                #: so `track.pid` held a real pid whenever anything read it.
                #:
                #: THE GUARD BREAKS THAT INVARIANT: a photograph now clusters to
                #: eight frames, is admitted on detections, and is refused its
                #: mint -- so this line used to hand it a provisional id and
                #: `entity_key` published `anon:<prov_id>`, a phantom wearing an
                #: anonymous person's key with no ledger row behind it. The test
                #: `test_a_few_frames_short_of_the_mint_are_still_not_a_person`
                #: caught it on the first run of the guard.
                #:
                #: rules 5's ladder is `id:<name>` else `anon:<pid>` else
                #: `tr:<track_id>`, and a track with no pid is the third rung by
                #: construction. So the pid is set only when the ledger HAS one,
                #: which also keeps every event's `pid` field honest -- Part A
                #: found `tr:` rows with a null pid "that did in fact resolve",
                #: and this is the other direction of the same confusion.
                minted = token in self.ledger.persons
                #: TASK 149 (2026-10-13): THE STICKY COMMENT BELOW WAS TRUE OF
                #: `pid_minted` AND FALSE OF `pid`, AND THAT IS CAUSE B OF
                #: RYAN'S 2026-10-09 REPORT.
                #:
                #: This line was `track.pid = token if minted else None`, which
                #: overwrites unconditionally on every tick, so an UNMINTED
                #: provisional cluster id took away a pid the track already
                #: held and `entity_key` fell to the `tr:` rung. That is the
                #: 429 all-time `anon: -> tr:` down-migrations, and the
                #: `anon:450ed9 <-> tr:fc6421` flap measured eight times in
                #: eight seconds on one live track. Driven on the real stage
                #: (`test_perception_entity_key_rung.py`): a moving anonymous
                #: track minted a pid, the next embedding drifted into a fresh
                #: provisional cluster, and the SAME `track_id` went pid ->
                #: None and key `anon:` -> `tr:` for seven consecutive ticks
                #: until a second pid minted.
                #:
                #: TASK 113 B.3's REASON IS FULLY KEPT, because it was about a
                #: track with NO pid: a photograph that clusters to eight
                #: frames, is admitted on detections and is REFUSED its mint
                #: must not publish `anon:<prov_id>`, a phantom wearing an
                #: anonymous person's key with no ledger row behind it. The
                #: default is `None` and only a mint writes it, so that case is
                #: unchanged -- `test_a_few_frames_short_of_the_mint_are_still_
                #: not_a_person` is the check and it is the third rung by
                #: construction, exactly as before.
                #:
                #: AND NOTHING NEEDS THE CLEAR. The only other writer of
                #: `track.pid` is `_merge_resolved_pids`, which RE-POINTS a
                #: track to the canonical pid when an enrolment resolves one
                #: (`:1589`, "the track is re-pointed too"); it never wants a
                #: None. A pid is not in the "0 is a real value" class here
                #: either way -- the ledger's token is 6 hex characters and
                #: never empty -- so `is not None` in `entity_key` and this
                #: assignment say the same thing about the same values, and say
                #: it the way the rule asks.
                if minted:
                    track.pid = token
                # `token` is the ledger's answer, and rules 5 makes the
                # provisional id BECOME the pid, so the string alone cannot
                # say whether the mint has happened. This object holds both
                # the tracker and the ledger, so this is the only place that
                # can say it. Sticky by design: once minted, always minted,
                # even on a tick where the ledger hands this track a fresh
                # provisional id after an embedding drift -- which is now true
                # of `track.pid` above as well as of `pid_minted` below.
                #
                # TASK 35 PART C: THIS IS THE IDENTITY SIDE AND NOTHING ELSE.
                # Part B.1 had `PeopleModel.admitted` read it as the presence
                # floor too; presence is now counted over detections, so this
                # flag attests to the mint and gates nothing. It is published
                # on `Track.as_dict` and read by the console and the replay
                # report, which is why it is kept rather than deleted.
                track.pid_minted = track.pid_minted or minted

        # 2b. TASK 35 PART C.1: one bank per person, kept.
        self._merge_resolved_pids(now)

        #: TASK 113 B.0.2: THE MINT'S OWN ROW, assembled here because this is
        #: the only object that holds both halves of it. The ledger knows the
        #: cosine it refused and how many pids were live; the TRACKER knows the
        #: status and whether the bbox ever moved. A guard proposal of the form
        #: "mint only at `unknown_stable` or `known`" is priced by exactly
        #: these two fields together, and neither object can write the row
        #: alone.
        #:
        #: Counts and flags. No embedding, no vector, no bbox.
        minted = self._minted_rows(now)
        #: TASK 237: the two rows brief 237 step 2 asks for, built here for
        #: the same reason `minted` is -- this is the only object that holds
        #: the tracker (the edge, the score, the status), the ledger (the
        #: banking decision and its cosine) and the gallery (the retirement
        #: pointer) in one tick. Neither row can be written by any one of
        #: them alone, which is why neither existed.
        edges = self._identity_edge_rows(transitions, now)
        banked = self._banked_rows(now)
        self.last_events = self.people.tick(self.tracker.live(), now)
        self.last_events = list(self.last_events) + minted + edges + banked

        # 4. the wakes: one per anon person at 20 s dwell (rules 5), plus any
        #    `arrival:<name>` the room model decided (rules 7). Delivery is
        #    Part B.3's; this is the decision and the mark, which must happen
        #    together or the "once" in "one wake per person" is not once.
        #    TASK 35 PART G.2: THE BINDING IS READ HERE, AND HERE IS WHY IT IS
        #    HERE. `unknown:<pid>:dwell` fired for `450ed9` -- Ryan's canonical
        #    bank, on the row keyed `id:Ryan` -- eighteen seconds after he was
        #    named (results 35, W.4), and it would fire again on every re-mint,
        #    not only after a restart: three pids resolved to Ryan in the four
        #    hours before that window. This object ran `tracker.update` at
        #    step 1 and `_merge_resolved_pids` at step 2b, both above, and
        #    nothing writes a track's `pid`, `label` or `status` between there
        #    and here -- so this set is THIS tick's binding and cannot go
        #    stale inside it. The gallery's `pid_for` (60 s old, canonical pids
        #    only) and the `entities` row (written a stage later) both can; see
        #    `AnonLedger.due_wakes` for the three-way comparison.
        #
        #    `live()` rather than `detected()`, and the same set
        #    `_merge_resolved_pids` walks, so the two identity-side rules in
        #    this tick read one roster: a labelled person coasting on their
        #    TTL for a frame is still a labelled person.
        labelled_pids = {
            track.pid for track in self.tracker.live()
            if track.pid and track.label and track.status == STATUS_KNOWN
        }
        # TASK 36 PART H.3, BESIDE G.2 AND BUILT THE SAME WAY, FOR THE SAME
        # REASON. G.2 asks whether the pid is bound to a labelled person; a
        # re-mint under a hand over the face is `status: identifying, label:
        # None`, so G.2 correctly does not apply to the case that fired
        # `unknown:968b92:dwell` at 21:21:43.200Z eight minutes after G landed.
        # This asks the other question -- was the track carrying this pid
        # somebody a moment ago -- and the caller is the only place that can
        # answer it without going stale inside the tick.
        #
        # The graveyard is included (`TrackManager.lingering_pids`), and that
        # is the one place `IDENTITY_LINGER_S` is doing arithmetic rather than
        # being quoted: a pid outlives the track that carried it, so a wake due
        # for a pid whose track died thirty seconds ago is still this rule's.
        lingering_pids = self.tracker.lingering_pids(now)
        for wake in self.ledger.due_wakes(now, labelled_pids=labelled_pids,
                                          lingering_pids=lingering_pids):
            self.pending_wakes.append(self._wake_row(wake))
            self.ledger.mark_wake_fired(wake.pid, now)
        if self.people.wakes:
            # TASK 210: THE ARRIVAL LATCH, APPLIED HERE BECAUSE THIS IS THE
            # ONE OBJECT THAT HOLDS BOTH THE MODEL AND THE LEDGER.
            #
            # Rules 5's "one wake per person" is enforced per PID and not per
            # roster key, which is the whole of the second stop on this task:
            # a person who re-mints, is re-identified, or is reloaded after a
            # restart arrives under a key the room has never seen while being
            # somebody it already knows, so a key-shaped latch cannot see
            # them. `arrival_wake_due` fails closed on a pid the ledger does
            # not hold.
            #
            # The latch is the arrival's OWN (`arrival_wake_fired`), never the
            # dwell speaker's: an arrival that consumed `wake_fired` would
            # mean no stranger is ever asked their name again, and the symptom
            # would be an absence (the planning session's ruling (b)).
            for wake in self.people.wakes:
                # THE LATCH IS THE SILENT WAKE'S, NOT EVERY ARRIVAL'S, and
                # this line is ruling (b) applied where it bites. A NAMED
                # arrival (`arrival:Ryan`) is a SPEECH act -- the greeting --
                # and it has its own gates: the re-greet clause's 300 s and
                # the 600 s refractory. A silent arrival sharing one latch
                # with it would let the anonymous wake minted at ~3 s consume
                # the greeting that belongs at ~5 s, so Ryan would be woken
                # for and never greeted on his return. Measured exactly that
                # way before this line existed: `test_a_real_departure_still_
                # greets_exactly_once_on_his_return` read `['arrival:anon:
                # 06ed28']` where it wants `['arrival:Ryan']`, same pid, the
                # named one latched out by the silent one.
                if wake.get("named"):
                    self.arrival_wakes_minted += 1
                    self.pending_wakes.append(wake)
                    continue
                pid = str(wake.get("pid") or "")
                if not pid:
                    # An UNNAMED arrival the ledger has no pid for. The
                    # bare-track refusal in `_maybe_arrival_wake` should make
                    # this unreachable; it is kept rather than asserted
                    # because a wake is the cheap side and a crash in the
                    # drain would cost the tick.
                    self.pending_wakes.append(wake)
                    continue
                if not self.ledger.arrival_wake_due(pid):
                    self.arrival_wakes_latched += 1
                    continue
                self.ledger.mark_arrival_wake_fired(pid, now)
                self.arrival_wakes_minted += 1
                self.pending_wakes.append(wake)
            self.people.wakes = []

    def _write_mint_crops(self, before: Any, tokens: dict[str, str],
                          frame: Any) -> None:
        """TASK 35 PART D: on every mint, the crop and the frame.

        THE FAULT, IN ONE SENTENCE FROM THE BRIEF: "perception keeps no frames,
        so the eleven phantoms are bearings in a table and the cause -- art on
        the wall, a detector habit, a reflection -- is a reading, not a fact."
        Ryan was asked and answered twice, differently, within a minute, and
        neither answer could be checked against anything. This writes the thing
        that could have been checked.

        The box is the TRACK's, not the ledger's: the ledger has no idea where
        in the frame the face was (it holds a 512-d vector and nothing else,
        rules 5), and this object is holding both. One crop per pid per mint,
        even when two tracks were handed the same fresh pid in the same tick --
        which is one face the tracker had forked, and one picture of it.
        """
        new_pids = [pid for pid in self.ledger.persons if pid not in before]
        if not new_pids:
            return
        # The DECODED frame's width, which is the space `Detection.bbox` and
        # `room.bearing_rad` are both in (`faces_feed.py`). Read off the row
        # the detector wrote rather than assumed, so a camera that is not
        # 1920x1080 gets its own bearing and not this box's.
        wh = getattr(getattr(self.faces, "last", None), "frame_wh", None)
        frame_w = float(wh[0]) if wh else None
        fresh = set(new_pids)
        done: set[str] = set()
        for track_id, token in tokens.items():
            if token not in fresh or token in done:
                continue
            track = self.tracker.tracks.get(track_id)
            if track is None:  # pragma: no cover - the token came from a track
                continue
            done.add(token)
            self.crops.capture(token, frame, track.bbox,
                               meta=self._mint_meta(track, frame_w))
        # A pid minted with no track to point at it cannot happen through
        # `assign_tick` (every observation carries a track's key), so there is
        # nothing to count here; `MintCrops` counts every refusal it makes.

    @staticmethod
    def _mint_meta(track: Track, frame_w: float | None = None) -> dict[str, Any]:
        """What `mint.json` says beside the two images.

        Everything here is what someone comparing a picture to a table would
        otherwise have to join by hand, plus the three numbers a HUMAN reading
        several of these side by side would look at first: the detector's
        confidence, the yaw ratio (rules 3 -- a face on a wall never turns its
        head, so its yaw ratio never moves across mints) and the tile
        sharpness. Perception itself cannot tell a picture from a person
        standing still and does not pretend to; that is Phase 5's gaze frame,
        and task 35's "Out of scope" says so. `track_id` is here and nowhere
        near `entities`: Part C removed `tr:<track_id>` rows because "nothing
        may be keyed on a track id", and this is a sidecar for a human lining
        the crop up against `faces.json` and the replay report, not a key.
        """
        from .room import bearing_rad

        x1, _y1, x2, _y2 = track.bbox
        bearing = None
        with contextlib.suppress(Exception):
            centre = (x1 + x2) / 2.0
            bearing = round(math.degrees(
                bearing_rad(centre) if frame_w is None
                else bearing_rad(centre, frame_w)), 2)
        yaw = track.yaw_ratio
        return {
            "track_id": track.track_id,
            "bearing_deg": bearing,
            "score": round(float(track.score), 4),
            "yaw_ratio": None if yaw != yaw or yaw == float("inf") else round(yaw, 4),
            "eye_roll_deg": round(float(track.eye_roll_deg), 2),
            "quality": None if track.quality is None else round(float(track.quality), 2),
            "attentive": bool(track.attentive),
            "status": track.status,
            "label": track.label,
            "sightings": int(track.sightings),
            "detections_in_window": len(track.seen_at),
        }

    def _drop_expired_crops(self) -> None:
        """The 14-day sweep took the row; take the pictures with it.

        `AnonLedger.consolidate` runs inside `assign_tick` on its 60 s pass and
        drops a person unseen `TTL_DAYS` (rules 5). `take_expired` is how it
        says which, and this is the only caller. **Not** the room model's 42 s
        presence expiry -- see `mint_crops.MintCrops.drop`.
        """
        for pid in self.ledger.take_expired():
            self.crops.drop(pid, "expired")

    def _merge_resolved_pids(self, now: float) -> None:
        """TASK 35 PART C.1: when a pid resolves to a labelled person, its
        prototypes are absorbed into that person's bank and the pid is retired.

        THE DEFECT, IN ONE LINE: Ryan's `face_id` drifted `450ed9` -> `7e02e9`
        while he sat continuously in frame, perception banked twelve fresh
        prototypes under `anon:7e02e9`, and `id:Ryan.face_person_id` still
        points at `450ed9` -- so the bank the gallery reads and the bank
        perception is filling are two different rows for one face. Task 34
        Part C merged the two rows that existed; nothing kept the merge
        merged, because nothing ran again.

        THIS IS WHERE IT RUNS AGAIN: every tick, in the one object that holds
        the tracker, the ledger and the gallery. The track's `label` is the
        vote's answer to WHO (section 2, strict entry); `Gallery.pid_for` is
        the store's answer to which pid that name's bank is keyed by
        (`entities.face_person_id`, written by the enrolment tool and never by
        perception). When the two disagree, the tracker's pid is the re-mint
        and the gallery's is canonical -- because the gallery's is the one
        `load_gallery` will read next time, and a bank nothing reads is not a
        bank.

        THE TRACK IS RE-POINTED TOO, not only the ledger, so `entity_key` and
        the `face_person_id` column both say the canonical pid from this tick
        on. The room key is `id:<name>` either way (rules 5's ladder), so
        nothing about the room render moves.

        A gallery this box cannot read -- no store socket, a replay -- returns
        no pid for any label and this is a no-op, which is the right answer:
        without the store there is nothing to be canonical.
        """
        gallery = getattr(self.faces, "gallery", None)
        if gallery is None or not hasattr(gallery, "pid_for"):
            return
        for track in self.tracker.live():
            if track.status != STATUS_KNOWN or not track.label or not track.pid:
                continue
            canonical = gallery.pid_for(track.label)
            if not canonical:
                continue
            if canonical == track.pid:
                # TASK 35 PART D: THIS IS THE RESOLVE, AND IT IS THE ONLY ONE.
                # The store's `face_person_id` on a row that carries a NAME
                # says this pid is that person's bank, and perception cannot
                # write that pair (it writes `face_person_id` only on
                # `anon:<pid>`, `persons_store.py:497`, and a label only on
                # `id:<name>`, `room.py:833`). So an enrolment -- a person's
                # decision -- has resolved this pid to a person, and the crop
                # has nothing left to show: we know who it was, and a face
                # photograph of a named member of the household does not sit in
                # an archive for no reason. The MERGE below is a different
                # event and deliberately drops nothing; see `MintCrops.drop`.
                if self.crops is not None:
                    self.crops.drop(track.pid, "resolved")
                continue
            record = self.ledger.merge_into(canonical, track.pid, now,
                                            by="identity_resolved")
            if self.crops is not None:
                # The retired pid keeps its pictures. A merge runs on the
                # gallery's vote (`MATCH_THRESHOLD` 0.4 on a top-3 mean), and
                # Part C found two pids that had "resolved to Ryan" clearing
                # nothing at the absorb bar -- best 0.499 and 0.468, named in
                # that commit as borderline ghost-matches. If this dropped the
                # crops, a ghost-match would delete the only picture of the
                # thing it was wrong about, which is the one case Part D exists
                # for. `AnonLedger.merged[pid]` still names the pid, and the
                # pid still names the directory.
                self.crops.note_merge_kept()
            track.pid = canonical
            if record is not None:
                self.merges.append(record)

    update_stage.name = "update"  # type: ignore[attr-defined]

    @staticmethod
    def _wake_row(wake: Wake) -> dict[str, Any]:
        """rules 7, "`unknown:<pid>:dwell`": "text asks the model to
        `[LOOK:<pid>]` and ask the name". The text is the mind's to phrase;
        what perception owes is the kind, the pid and the dwell."""
        return {"kind": wake.kind, "at": wake.at, "pid": wake.pid,
                "dwell_s": round(wake.dwell_s, 3), "source": "perception"}

    # ---- what the tick and Part B.3 read ---------------------------------

    @property
    def now(self) -> float:
        """The ONE monotonic reading this tick took, in `assign_stage`.

        Part B.3's writer stamps `state.room_now.ts` with the WALL clock and
        has to convert this stage's monotonic timestamps into it. That
        conversion is only exact against the same reading the stages used --
        the same trap `assign_stage`'s own comment records, one seam further
        out -- so the reading is published rather than re-taken.
        """
        return self._now

    def n_present(self, now: float | None = None) -> int:
        """TASK 47. `room_now.n_present`, for a stage that runs BEFORE `room`.

        THE ONE PRESENCE NUMBER, REACHED BY A SHORTER PATH AND NOT BY A SECOND
        ONE. `PeopleModel.occupancy` (`people.py:859`) is task 35 Part B.3's
        single pass; `Occupancy.n_present` (`:356-358`) is the value
        `PeopleModel.snapshot` publishes under that key (`:963`), which
        `room.RoomStage.payload` writes to `state.room_now.n_present`, which
        `brain/turn/gates.py:512-524` re-derives as `people + unknowns` and
        `brain/mind_loop/residents.py:139-143` reads to stop the mind loop's
        appraise spin in an empty room. One object, four readers.

        WHY THIS EXISTS RATHER THAN `snapshot(...)["n_present"]`, which is what
        `gist._room_active` (`gist.py:786-791`) and `sev._actor`
        (`sev.py:1857`) already call: `PersonsStage.snapshot` also builds the
        tracker's and the anon ledger's snapshots. Those two callers pay it
        once a minute and once a clip; the SEV presence stamp is read on every
        tick at 8 Hz, and the extra dicts are the whole cost. The VALUE is the
        same object either way -- `snapshot` returns `occupancy(at).n_present`.

        `now` defaults to `self.now`, THE ONE MONOTONIC READING THIS TICK TOOK,
        which is the reading `room.RoomStage` uses one stage later
        (`room.py:577`, `:593`) -- so a stage before `room` gets byte-for-byte
        the number `room` is about to publish, not a fresh clock's answer to a
        slightly different question.
        """
        return self.people.occupancy(self._now if now is None else now).n_present

    def stages(self) -> list[Any]:
        return [self.assign_stage, self.update_stage]

    def take_wakes(self) -> list[dict[str, Any]]:
        """Hand over the wakes decided so far, once. Part B.3 delivers them."""
        out, self.pending_wakes = self.pending_wakes, []
        return out

    def snapshot(self, now: float | None = None) -> dict[str, Any]:
        at = self._clock() if now is None else now
        return {
            **self.people.snapshot(at, live_tokens=self.ledger.live_tokens),
            "tracks": self.tracker.snapshot(at),
            "persons": self.ledger.snapshot(at),
            # BRIEF 414 (2): carried onto `state.room_now.anon_suppressed`.
            "anon_suppressed": self.ledger.anon_suppressed_record(),
        }

    def describe(self) -> dict[str, Any]:
        from . import persistence
        from . import track as track_mod

        return {
            # `self._now` is the tick's own clock reading (see `now`): task 36
            # Part I's linger gauges are read at the instant the tick ran at,
            # never at a fresh `time.monotonic()` belonging to no tick.
            "tracker": self.tracker.describe(self._now),
            "ledger": self.ledger.describe(),
            "ticks": self.ticks,
            "stale_ticks": self.stale_ticks,
            #: TASK 149: SCALARS UNDER A DICT NAMED `counters`, which is the
            #: whole contract `tick.PerceptionTick.stage_counters` asks of a
            #: stage -- so these reach `tick_summary.stage_counters['persons']`
            #: once a minute with no change in `tick.py`. Put here rather than
            #: under `tracker` because `test_perception_identity_linger.py`
            #: asserts the TRACKER's counters as an exact dict, and a counter
            #: added there would red a file this change has no business in.
            "counters": {
                "key_migrated_up": self.people.key_migrated_up,
                "key_migrated_down": self.people.key_migrated_down,
                "key_migrated_lateral": self.people.key_migrated_lateral,
                #: Read against `persons.tracker.identity_let_go` on the same
                #: row: that is the opportunity, this is the outcome.
                "key_demoted_from_id": self.people.key_demoted_from_id,
                #: TASK 210, ADDED 2026-10-16 AFTER gx10-1 FOUND THE GAP AT
                #: 210's OWN PUBLISH. `arrival_wakes_latched` was written
                #: under the rule that a fail-open path moves a counter a
                #: census can read, and then reached no surface at all: four
                #: references in the tree, two of them its own init and
                #: increment and two of them prose in results 210. It is an
                #: attribute of a `PersonsStage` in the PERCEPTION process and
                #: `/health` is served by the BRAIN, so the step line results
                #: 210 specified could not be carried out from any surface
                #: either box has. That is the `Gate.decide`-has-no-caller
                #: shape inside the counter written to prevent it.
                #:
                #: THE PAIR IS THE INSTRUMENT, NOT EITHER HALF. `latched` 0
                #: with `minted` 0 is a house with no strangers in it;
                #: `latched` 0 with `minted` 5 is a latch that never fired;
                #: `latched` 3 is the latch working. One number alone cannot
                #: tell the first two apart, which is the absence this
                #: counter exists to resolve.
                #:
                #: READ THEM WITH `json_each`, NEVER `json_extract`: the key
                #: is literally `persons.tracker`-shaped -- `stage_counters`
                #: holds `persons` as a key containing no dot here, but the
                #: sibling `persons.ledger` and `persons.tracker` keys on the
                #: same row DO, and a reader that guesses a path gets NULL
                #: for ever (CLAUDE.md, the key-looks-like-a-path entry).
                "arrival_wakes_minted": self.arrival_wakes_minted,
                "arrival_wakes_latched": self.arrival_wakes_latched,
                #: TASK 227 STEP 3 ACT ONE: THE YAW-RATIO DISTRIBUTION, flat
                #: integer counters so `tick.stage_counters`' scalars-only walk
                #: collects them at `tick_summary.stage_counters['persons']`
                #: with no change in `tick.py` -- the contract that docstring
                #: states, and the task-149 precedent for putting a new counter
                #: HERE rather than under `tracker`, whose counters
                #: `test_perception_identity_linger.py` asserts as an exact
                #: dict.
                #:
                #: A DISTRIBUTION AND NOT A COORDINATE: counts per
                #: dimensionless-ratio band, over every track together, with no
                #: key, no identity, no bearing, no box and no angle on the row.
                #: The bands are `track.YAW_DIST_EDGES`, which are Ryan's own
                #: threshold-table values (0.30 / 0.25 / 0.20) plus today's two
                #: bars, so a day of these counts IS the table.
                #:
                #: The tally lives on the TRACKER because that is where the
                #: medians are computed; it is published here because this is
                #: the object the stage walk can see.
                **_yaw_dist_counters(self.tracker),
            },
            # Task 35 Part B.1: the admission floor, quoted from the one place
            # it is defined, with the count of sightings it turned away.
            "admission": {
                "floor": f"{MINT_FRAMES} consistent hits within {MINT_WINDOW_S} s",
                "is": "persons.MINT_FRAMES / persons.MINT_WINDOW_S, the ledger's "
                      "own mint floor -- no second constant lives in people.py",
                # Task 35 Part C's correction, said where a reader of the tick
                # report will see it: ONE constant, TWO counters.
                "counted_over": "DETECTIONS on one track (track.seen_at). The "
                                "same floor over EMBEDDINGS is what mints a pid "
                                "(persons.AnonLedger) -- presence and identity "
                                "are two facts with two sources and one number",
                "presence_from": "detections",
                "identity_from": "embeddings",
                "sightings_not_admitted": self.people.not_admitted,
            },
            # Task 35 Part D: where the mint's crop went, what the bound is and
            # what happens at it. On the tick report so a reader who wants the
            # picture of a phantom is told the path and the ring before they go
            # looking for a directory the ring has already evicted.
            "mint_crops": (self.crops.describe() if self.crops is not None
                           else {"enabled": False,
                                 "why": "no MintCrops was passed to this stage"}),
            "re_derived": {
                "persistence": persistence.derivation_record(),
                "tracker": track_mod.derivation_record(),
            },
        }


__all__ = [
    "AGE_PRECISION", "EVENT_QUEUE_CAP", "IDENTITY_LINGER_S",
    "PERSON_ENTER_REFRACTORY_S", "PERSON_LEAVE_HOLD_S", "REGREET_AFTER_SECONDS",
    "ROOM_EVENT_MAX", "ROOM_EVENT_TYPES", "ROOM_EVENT_WINDOW_S",
    "STATE_PRESENT", "STATE_UNCERTAIN", "Event", "Occupancy", "PeopleModel",
    "PersonEntity", "PersonsStage", "entity_key", "face_brightness",
    "key_rung",
]
