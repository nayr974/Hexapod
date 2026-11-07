"""The speaker binder: the voice on this turn is the face in front of me.

Task 32 Part C.1. Ryan, 2026-09-12 02:37, said "I'm Ryan" and the robot asked
again on the next turn. Part B gave the name somewhere to go. This is the other
half: it makes "I'm Ryan" evidence about **the person in front of the camera**
rather than evidence about the room. Without it the turn carries a diarizer tag
(`speaker_0`) and the room carries a pid, and nothing in the store says the two
are the same human.

--------------------------------------------------------------------------
WHAT IT BINDS, AND TO WHICH COLUMN
--------------------------------------------------------------------------

`speaker_bindings` (`brain/store/schema.sql`) is keyed by
`<speaker_epoch>:<turn_seq>:<speaker_N>` (see `binding_key`) and carries
`name`, `face_id`, `confidence`, `bound_by`, `seq_floor`. **A row is evidence
about one turn, not a standing map**: the turn is in the key, so no later turn
can read an earlier turn's binding, and the thing that actually carries a name
forward is the face. Before this slice
**`face_id` was written by nobody** -- the column has existed since the schema
was laid down and both writers (`chat.bind` from the Pi's ASD binder, and the
console) only ever wrote `name`. It is the pid's column and this is its writer.

So, for the one attentive person in frame:

  * `face_id` is **always** the pid. That is the binding the brief asks for:
    "when not [enrolled], it carries the pid, so that 'I'm Ryan' from that
    speaker is the evidence Part B's tool uses".
  * `name` is written **only when the tracker has already resolved that face to
    a name** (`faces.json`'s per-face `label`, which is set from the gallery).
    Then `RunEngine.label_for` reads it and the turn's `user_message` frame
    carries the name instead of the tag -- "the turn's `speaker` field reads
    it". `turns.speaker` itself keeps the raw diarizer tag; the contract is
    explicit that the name is resolved at render time (`schema.sql`), so
    nothing here touches the turn row.
  * When there is no name, `name` is **not written at all** -- not written as
    the pid, and not written as NULL. Writing the pid would put `p4f1a2` in
    front of a reader as a person's name, through `label_for` and the
    `speaker_relabel` frame. Writing NULL would erase a standing binding,
    which is Part B's defect 1 in a different table: `Store.set` writes every
    column it is given, so a column you have nothing to say about is a column
    you must leave out.

--------------------------------------------------------------------------
TWO PEOPLE IN FRAME: NOTHING IS BOUND, AND THAT IS THE ANSWER
--------------------------------------------------------------------------

Rules 12's binding is "DoA-to-face" -- the utterance's direction of arrival
intersected with the face at that bearing. **The Pi does not send a direction
of arrival.** `docs/contracts/body-protocol-v1.md` sections 3 and 4 list every
inbound frame and every field of `chat.send`, and there is no bearing, no
angle and no DoA among them; `brain/body/server.py` reads `text`, `speaker`,
`speaker_epoch`, `client_msg_id`, `system_context`, `supersedes_run_id` and
nothing else.

With two faces and no DoA there is no fact here to bind on, only a guess, and a
wrong guess writes one person's name onto another person's voice in a table the
mind reads to decide whether the speaker is Ryan
(`mind/intentions.speaker_is_ryan`). So the two-person case is left unbound,
recorded as owed to the Pi, and a ledger row says so the first time it happens
in a session, so Part D.2's live run can read it off the rows.

--------------------------------------------------------------------------
CONFIDENCE
--------------------------------------------------------------------------

The brief asks for "the confidence rules 12's staleness rule gives (the face
snapshot no older than 1.5 s)". **Rules 12 gives a threshold and no number**
(`docs/rules/perception.md` section 12: "snapshot stale after 1.5 s", and the
`Other consumers` row, "DoA-to-face speaker naming (stale 1.5 s)"), so the
mapping from age to confidence is a convention chosen here and recorded as one
rather than passed off as a measurement: the fraction of the freshness window
still unspent, `1 - age / 1.5`. A snapshot taken this instant is 1.0; one at
the edge of the window is ~0. It is monotone in the only quantity the rule
actually supplies, and nothing gates on the value today -- it is read by the
console and by a person, not by a branch.

The 1.5 s window itself is enforced by `enrolment.read_feed`, which is Part B's
reader and is reused here unchanged: one implementation of "can I see anybody
right now", shared by the tool that names a face and the binder that attributes
a voice to one.
"""

from __future__ import annotations

import dataclasses
import logging
import pathlib
import re
import time
from collections.abc import Mapping
from typing import Any

from ..tools.enrolment import FACES_STALE_S, FeedError, attentive_people, read_feed

log = logging.getLogger(__name__)

#: `speaker_bindings.bound_by`. The column has **no CHECK** in `schema.sql`, so
#: this value needs no migration; the three that exist in the wild are `robot`
#: (the engine's default, written by `chat.bind`), `console`, and now this.
BOUND_BY = "face"

#: `Turn.via` for an utterance that arrived as speech -- the voice session and
#: the Pi's `chat.send`/`chat.overheard` both set it, and every turn the brain
#: makes for itself (presence wakes, the mind's deliveries) sets `None`. A turn
#: nobody spoke has no speaker to bind.
VIA_VOICE = "voice"

#: The outcomes. `BOUND` is the only one that writes.
BOUND = "bound"
NOBODY = "nobody"
CROWD = "crowd"
UNREADABLE = "unreadable"
OFF = "off"

#: The separator in `speaker_bindings.key`. Task 34 Part C built the pair;
#: Part C.2 narrowed it to the triple below.
SPEAKER_KEY_SEP = ":"

#: `<speaker_epoch>:<turn_seq>:<speaker_N>`. Pinned as a pattern because the
#: key is the only thing standing between a stranger and somebody else's name,
#: and a key that is one field short must be refused rather than parsed.
SPEAKER_KEY_RE = re.compile(r"^(?P<epoch>[^:]+):(?P<seq>[0-9]+):(?P<tag>[^:]+)$")


def binding_key(speaker: Any, speaker_epoch: Any, turn_seq: Any) -> str | None:
    """`speaker_bindings.key`: `"<speaker_epoch>:<turn_seq>:<speaker_N>"`, or None.

    --------------------------------------------------------------------
    WHY THE KEY CARRIES THE TURN, AND WHY THAT ASSUMES NOTHING
    --------------------------------------------------------------------

    Part C keyed the row on `<epoch>:<speaker_N>` on the strength of a claim
    that the diarizer's ids are **session**-positional -- `speaker_1` is "the
    first voice on this socket" -- so a row keyed on the pair was safe for the
    life of one socket. **That claim is not supported by the evidence, in
    either direction, and the honest statement is narrower: the id cannot be
    relied on across an utterance boundary.**

    Both directions are on the record and they disagree:

    * gx10-2's cross-commit probe put **two different voices in two separate
      commits of one session, same epoch, and both came back `speaker_1`** --
      three times, including with the order reversed. The speaker cache does
      not survive a commit there, and the service's docs say nothing about it.
    * this robot's own rows say the opposite at least once. Turns 38389-38391
      of 2026-09-13: `speaker_1` alone, then a split `speaker_2`x6 /
      `speaker_1`x2, then **`speaker_2` alone 3.2 s later** -- the numbering
      carried straight across two commit boundaries.
    * and a lone voice is not always number 1: of 318 single-voice turns that
      night, **305 were `speaker_1`, 13 `speaker_2`, one `speaker_3`**.

    A short-gap hypothesis fits both sets and is gx10-2's to test. It is not a
    fact and nothing here is built on it. **The per-turn key assumes NEITHER
    behaviour**: it is correct if the cache resets at every commit, correct if
    it never resets, and correct if it resets sometimes -- because a row keyed
    on a turn is read by that turn and by no other turn that will ever exist.

    What that buys, concretely. `dfa06817:speaker_1 -> Ryan` was a **standing
    map**: written when Ryan was the one face in view, then inherited by the
    next lone speaker on that socket, who would have been addressed as Ryan.
    With the turn in the key nothing can inherit a binding, because no later
    turn carries an earlier turn's `turn_seq`. **`speaker_bindings` rows stop
    being a standing map and become per-turn evidence**, which is what they
    always were in truth.

    **The face is the durable anchor and that rule is unchanged.** A turn's
    speaker is the one face in view at that turn (`decide`, below), and it is
    the face -- through the tracker's gallery label -- that carries a name from
    one turn to the next. The voice id does exactly one job: attributing the
    parts of a multi-voice utterance to different speakers **within** that
    utterance, which `adfcd90`'s A-B-A clip licenses (one commit, ids `1, 2,
    1` -- within a commit the id is a stable identity handle, not a switch
    counter). With two faces in view a single-voice turn still binds nobody,
    until the Pi sends a direction of arrival.

    --------------------------------------------------------------------
    FAIL CLOSED, THREE WAYS
    --------------------------------------------------------------------

    None means "do not write and do not read", and there are three ways to
    get it: **no tag**, **no epoch**, and **no `turn_seq`**. The third is new
    and is the point of the change -- a key without a turn is an inheritable
    key, and no site may build one. A caller that cannot supply a turn gets
    None and writes nothing, which is how `chat.bind` behaves when the brain's
    own `turns` rows cannot say which turn a vote was about.

    A `speaker` that already carries the separator is passed through **only
    when it is a whole key** -- three fields, the middle one digits. The
    console hands whole keys back and a key must survive a round trip; a
    two-field Part C key handed back is exactly the standing map this change
    removes, so it is refused rather than reused.
    """
    tag = str(speaker or "").strip()
    if not tag:
        return None
    if SPEAKER_KEY_SEP in tag:
        # A whole key round-tripping, or nothing.
        return tag if SPEAKER_KEY_RE.match(tag) else None
    epoch = str(speaker_epoch or "").strip()
    if not epoch or SPEAKER_KEY_SEP in epoch:
        return None
    seq = _turn_seq(turn_seq)
    if seq is None:
        return None
    return f"{epoch}{SPEAKER_KEY_SEP}{seq}{SPEAKER_KEY_SEP}{tag}"


#: TASK 303: WHAT A USER ROW RENDERS WITH WHEN NOTHING IS BOUND AND NOTHING
#: IS TAGGED. Not "you": results 301 found the console painting an empty tag
#: as him, so the phantom nobody spoke wore his label while his own words
#: wore `speaker_1`. `you` is now reserved for what he typed.
UNTAGGED = "untagged"


def label_for(store: Any, speaker: Any, speaker_epoch: Any,
              turn_seq: Any) -> str | None:
    """The bound NAME for a turn's diarizer tag, else the tag, else None.

    TASK 303. **This is the one resolution, and it lives here because three
    consumers now share it**: `RunEngine.label_for` (the model's user line and
    contract 4.2's `label`), the console's `/api/turns`, and the console's
    live `turn` event. The rule CLAUDE.md states is the reason it moved:
    a set two modules agree on has ONE owner both import. Until this landing
    the resolution existed only on `RunEngine`, so the chat panel rendered
    `turns.speaker` raw and a speaker the robot had NAMED still showed as
    `speaker_N` -- results 301, where `speaker_bindings` held `Ryan` at 0.982
    for the very turn the console labelled `speaker_1`.

    `None` only when there is no tag at all; the caller renders `UNTAGGED`
    for it. A tag with no epoch or no `turn_seq` has no key to look up
    (`binding_key` returns None) and falls through to the tag, which is what
    the contract says the column holds when nothing is bound.

    **Never raises.** A store that is missing, wedged or refusing returns the
    raw tag: a label is not worth a 500 on the transcript route, and the tag
    is the honest fallback rather than a guess at a name.
    """
    if not speaker:
        return None
    key = binding_key(speaker, speaker_epoch, turn_seq)
    if key is None:
        return str(speaker)
    try:
        row = store.get("speaker_bindings", key)
    except Exception:  # noqa: BLE001 - rules 1, degraded path
        return str(speaker)
    if row and row.get("name"):
        return str(row["name"])
    return str(speaker)


def _turn_seq(raw: Any) -> int | None:
    """`turns.turn_seq` as the key spells it, or None.

    A bool is not a sequence (`True` is 1 in Python and would key a binding to
    turn 1), a float that is not whole is not a sequence, and a negative one
    names no turn. Everything refused here ends as a key that is not built.
    """
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, int):
        value = raw
    elif isinstance(raw, float):
        if not raw.is_integer():
            return None
        value = int(raw)
    elif isinstance(raw, str):
        text = raw.strip()
        if not text.isdigit():
            return None
        value = int(text)
    else:
        return None
    return value if value >= 0 else None


def speaker_of_key(key: Any) -> str:
    """The bare diarizer tag inside a binding key. The wire's half.

    `speaker_relabel` carries "the raw tag that was bound"
    (`docs/contracts/body-protocol-v1.md` 4.10) and `user_message.speaker`
    carries the raw tag too, so neither the epoch nor the turn reaches a
    frame: the client sees `speaker_1`, the store sees
    `f3484d44:3633:speaker_1`.
    """
    text = str(key or "").strip()
    return text.rsplit(SPEAKER_KEY_SEP, 1)[-1] if SPEAKER_KEY_SEP in text else text


def epoch_of_key(key: Any) -> str:
    """The epoch half of a whole key, or "". The console reports it."""
    match = SPEAKER_KEY_RE.match(str(key or "").strip())
    return match.group("epoch") if match else ""


def turn_seq_of_key(key: Any) -> int | None:
    """The turn half of a whole key, or None. The one row-per-turn proof."""
    match = SPEAKER_KEY_RE.match(str(key or "").strip())
    return int(match.group("seq")) if match else None


#: Said once per session, in the ledger and the log, when the two-person case
#: is met. Written out rather than summarised because the next person to read
#: it will be deciding whether to add the DoA field to the Pi.
CROWD_REASON = (
    "two or more attentive faces are in frame and the microphone sends no "
    "direction of arrival, so nothing here can say which of them spoke. "
    "Rules 12 binds DoA-to-face; body-protocol-v1 carries no bearing on "
    "chat.send. Left unbound: this one is the Pi-side list's."
)


# --------------------------------------------------------------------------
# BRIEF 383 / DECISION 151: THE BINDING IS KEPT WHILE THE ROOM HOLDS HIM
# --------------------------------------------------------------------------
#
# Ryan, 2026-11-07 04:41Z: "why is it never kept?? it should be kept until
# 'Ryan' expires (I can't remember the exact time, but something like 15
# minutes after the person is last dectected?)". Until 383 a tag was bound for
# ONE turn by the face in view, so the turn after he looked away was
# `speaker_1` again, and the history carried both.
#
# The rows above stay per-turn evidence -- the KEY still carries the turn and
# nothing is inherited through the table. What is kept is a STANDING binding
# in the engine, per `(session, tag)`, written when a known face binds the tag
# and applied to a later turn only while THE ROOM MODEL still holds that
# person. No new timer: the expiry is the room model's own --
# `perception.track.IDENTITY_LINGER_S`, 600 s from the room's last sighting of
# him ("how long the room model will go on believing a person it can no longer
# see is still about"), read off the room's own record of that sighting (the
# `entities` row `id:<name>`'s `last_seen`, which perception stamps on every
# sighting and keeps at the last real one on his departure) or off the room
# row's tri-state `identity_states` naming him. When neither does, the
# standing binding lapses.
#
# THE RULES, one name per turn, written to that turn's row as `bound_by` (and
# to the `speaker_bound` ledger row) so the 2026-09 stranger-named-Ryan case
# can be read off the rows if it recurs:

#: One attentive face in view, bound by itself. Task 32's rule, unchanged, and
#: `BOUND_BY`'s value -- so every row written before 383 reads as this rule.
RULE_FACE = BOUND_BY
#: One known face in view that is NOT the person the tag stood bound to: that
#: face binds this turn, and the tag now stands bound to it.
RULE_FACE_REBIND = "face_rebind"
#: One UNNAMED face in view whose pid is not the standing person's. A face that
#: is not his contradicts the standing binding, so this turn carries the pid
#: and no name -- the stranger alone in front of the camera is not called Ryan.
#: The standing binding is not dropped: the room still holds him.
RULE_FACE_UNNAMED = "face_unnamed"
#: The standing binding applied: nobody attentive in view ...
RULE_STANDING_NOBODY = "standing_nobody"
#: ... two or more in view (no DoA, so no face can be chosen; the room holds
#: him and the tag is his) ...
RULE_STANDING_CROWD = "standing_crowd"
#: ... the snapshot could not be read or is stale ...
RULE_STANDING_UNREADABLE = "standing_unreadable"
#: ... or the one face in view is HIS pid, not yet named on this frame.
RULE_STANDING_SAME_FACE = "standing_same_face"

STANDING_RULES = frozenset({RULE_STANDING_NOBODY, RULE_STANDING_CROWD,
                            RULE_STANDING_UNREADABLE, RULE_STANDING_SAME_FACE})
BINDER_RULES = frozenset({RULE_FACE, RULE_FACE_REBIND, RULE_FACE_UNNAMED,
                          *STANDING_RULES})

#: `perception.track.IDENTITY_LINGER_S`, mirrored because the brain does not
#: import perception (the `enrolment.PROVISIONAL_TTL_S` and
#: `presence.PENDING_TTL_S` precedent). NOT A NEW TIMER: it is the room
#: model's own expiry for a person it can no longer see, held equal to the
#: producer's constant by `tests/rules/test_383_transcript_as_model_sees_it.py`.
ROOM_IDENTITY_LINGER_S = 600.0
#: `entities.key` for a named person (`perception/room.py`, `id:<name>`).
KNOWN_ENTITY_PREFIX = "id:"


@dataclasses.dataclass(frozen=True)
class Standing:
    """A tag bound to a known person by his face, kept while the room holds him."""

    name: str
    pid: str
    confidence: float
    bound_at: float


def _iso_epoch(value: Any) -> float | None:
    import datetime as _dt

    text = str(value or "").strip()
    if not text:
        return None
    try:
        stamp = _dt.datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=_dt.UTC)
    return stamp.timestamp()


def room_holds(store: Any, name: str, now: float, *,
               linger_s: float = ROOM_IDENTITY_LINGER_S) -> bool:
    """Does the room model still hold `name` present? Never raises.

    Yes when the room row's tri-state `identity_states` names him (perception
    rules 6: `present`, or `uncertain` within the linger; absent is omitted),
    or when the room's own record of his last sighting -- `entities`
    `id:<name>`.`last_seen` -- is within `IDENTITY_LINGER_S` of `now`. No
    store, no row, an unreadable row: no.
    """
    if store is None or not name:
        return False
    try:
        from .gates import read_room, room_age

        room = read_room(store)
        if isinstance(room, Mapping) and room_age(room, now).fresh:
            states = room.get("identity_states")
            if isinstance(states, Mapping) and name in states:
                return True
    except Exception:  # noqa: BLE001 - presence unknown is not presence
        log.debug("speaker binder: room row unreadable", exc_info=True)
    try:
        row = store.get("entities", f"{KNOWN_ENTITY_PREFIX}{name}")
    except Exception:  # noqa: BLE001
        log.debug("speaker binder: entities unreadable", exc_info=True)
        return False
    if not row or row.get("merged_into"):
        return False
    seen = _iso_epoch(row.get("last_seen"))
    return seen is not None and (now - seen) <= linger_s


#: BRIEF 386: how many of the newest `person.leave` rows `left_since` reads.
#: Newest first and stopped at the first row older than `since`, so this only
#: bounds a burst of departures inside one hold, never the answer for him.
LEAVE_SCAN_ROWS = 16


def left_since(store: Any, name: str, since: float) -> bool | None:
    """Has a `person.leave` naming `name` been written at or after `since`?

    BRIEF 386: the release of the gaze hold that comes before the room's own
    expiry. Perception's row (`perception/room.py:_ledger_event`, source
    `perception`) carries the entity's `key` and `identity`; it names him by
    either. Its `at` is the event's own wall instant (the column `ts` when it
    has none). Read through the ledger's event index, newest first. None when
    the ledger cannot be read.
    """
    if store is None or not name:
        return None
    from .. import row_keys
    from ..social.rows import PERCEPTION_SOURCE

    try:
        rows = store.query("ledger", {"source": PERCEPTION_SOURCE,
                                      "event": row_keys.PERSON_LEAVE},
                           "id desc", LEAVE_SCAN_ROWS)
    except Exception:  # noqa: BLE001 - unknown is not a departure
        log.debug("gaze hold: the ledger could not be read", exc_info=True)
        return None
    key = f"{KNOWN_ENTITY_PREFIX}{name}"
    for row in rows or ():
        payload = row.get("json") if isinstance(row, Mapping) else None
        payload = payload if isinstance(payload, Mapping) else {}
        at = _iso_epoch(payload.get("at")) or _iso_epoch(row.get("ts"))
        if at is None or at < since:
            continue
        if payload.get("identity") == name or payload.get("key") == key:
            return True
    return False


def key_bound_to(store: Any, key: str, who: str) -> bool | None:
    """Is the face key `key` bound to the person `who` (`id:<name>`) in the room?

    BRIEF 386: his face re-keyed to a new track. Perception's own pointer is
    `entities[key].merged_into` (`perception/room.py`, task 36 Part D.1): a
    retired row names the survivor it was merged into, so `anon:<pid>` merged
    into `id:Ryan` IS him. None when the row cannot be read.
    """
    if store is None or not key or not who or key == who:
        return None
    try:
        row = store.get("entities", key)
    except Exception:  # noqa: BLE001
        log.debug("gaze hold: entities unreadable", exc_info=True)
        return None
    return bool(row) and row.get("merged_into") == who


def apply_standing(decision: Decision, standing: Standing | None, *, now: float
                   ) -> tuple[Decision, str, Standing | None]:
    """The rule for one turn: `(decision to write, rule, standing after)`.

    Pure. `standing` is the tag's standing binding, already checked against
    the room (a lapsed one is passed as None). A face in view decides when it
    is one face; otherwise the standing binding, if any, binds the turn.
    """
    if decision.bound:
        if decision.name:
            fresh = Standing(decision.name, decision.pid, decision.confidence, now)
            if standing is not None and decision.name != standing.name:
                return decision, RULE_FACE_REBIND, fresh
            return decision, RULE_FACE, fresh
        if standing is None:
            return decision, RULE_FACE, None
        if decision.pid and decision.pid == standing.pid:
            return (dataclasses.replace(decision, name=standing.name),
                    RULE_STANDING_SAME_FACE, standing)
        return decision, RULE_FACE_UNNAMED, standing
    if standing is None:
        return decision, "", None
    rule = {CROWD: RULE_STANDING_CROWD, NOBODY: RULE_STANDING_NOBODY}.get(
        decision.outcome, RULE_STANDING_UNREADABLE)
    kept = Decision(BOUND, pid=standing.pid, name=standing.name,
                    confidence=standing.confidence, faces=decision.faces,
                    age_s=decision.age_s,
                    reason=f"standing binding ({decision.outcome}: {decision.reason})")
    return kept, rule, standing


@dataclasses.dataclass(frozen=True)
class Decision:
    """What the binder decided, and enough to say why in one line."""

    outcome: str
    pid: str = ""
    name: str = ""
    confidence: float = 0.0
    faces: int = 0
    age_s: float | None = None
    reason: str = ""

    @property
    def bound(self) -> bool:
        return self.outcome == BOUND


def confidence_for(age_s: float, *, stale_s: float = FACES_STALE_S) -> float:
    """The unspent fraction of rules 12's 1.5 s window. See the header."""
    if stale_s <= 0:
        return 0.0
    return round(max(0.0, min(1.0, 1.0 - (max(0.0, age_s) / stale_s))), 3)


def decide(document: Mapping[str, Any], age_s: float, *,
           stale_s: float = FACES_STALE_S) -> Decision:
    """The rule, as a pure function of one `faces.json` document.

    Exactly one attentive person with a pid binds. Zero binds nothing (nobody
    is looking at the robot; the voice may be behind it, or on the radio). Two
    or more bind nothing, for the reason in the header.
    """
    people = attentive_people(document)
    if not people:
        return Decision(NOBODY, faces=0, age_s=age_s,
                        reason="nobody attentive is in frame")
    if len(people) > 1:
        return Decision(CROWD, faces=len(people), age_s=age_s, reason=CROWD_REASON)
    person = people[0]
    return Decision(
        BOUND,
        pid=person["pid"],
        name=person["label"],
        confidence=confidence_for(age_s, stale_s=stale_s),
        faces=1,
        age_s=age_s,
    )


class FaceSpeakerBinder:
    """Reads `faces.json` and decides. Holds no store and writes nothing.

    The engine owns the write, because the engine owns `seq_floor` and the
    `speaker_relabel` broadcast; this owns the rule and the file. Split that
    way so the rule is testable without a run.
    """

    def __init__(self, path: pathlib.Path | str, *,
                 stale_s: float = FACES_STALE_S,
                 clock: Any = time.time) -> None:
        self.path = pathlib.Path(path).expanduser()
        self.stale_s = float(stale_s)
        self.clock = clock

    def look(self, now: float | None = None) -> Decision:
        """One decision. Never raises: a binder that throws costs a turn."""
        at = self.clock() if now is None else now
        try:
            document, age = read_feed(self.path, stale_s=self.stale_s, now=at)
        except FeedError as exc:
            return Decision(UNREADABLE, reason=str(exc))
        except Exception as exc:  # noqa: BLE001 -- never at the cost of a turn
            log.warning("speaker binder: %s unreadable", self.path, exc_info=True)
            return Decision(UNREADABLE, reason=f"{type(exc).__name__}: {exc}")
        return decide(document, age, stale_s=self.stale_s)


__all__ = [
    "SPEAKER_KEY_RE",
    "SPEAKER_KEY_SEP",
    "UNTAGGED",
    "binding_key",
    "epoch_of_key",
    "label_for",
    "speaker_of_key",
    "turn_seq_of_key",
    "BINDER_RULES",
    "BOUND",
    "BOUND_BY",
    "KNOWN_ENTITY_PREFIX",
    "ROOM_IDENTITY_LINGER_S",
    "RULE_FACE",
    "RULE_FACE_REBIND",
    "RULE_FACE_UNNAMED",
    "RULE_STANDING_CROWD",
    "RULE_STANDING_NOBODY",
    "RULE_STANDING_SAME_FACE",
    "RULE_STANDING_UNREADABLE",
    "STANDING_RULES",
    "Standing",
    "apply_standing",
    "room_holds",
    "left_since",
    "key_bound_to",
    "LEAVE_SCAN_ROWS",
    "CROWD",
    "CROWD_REASON",
    "NOBODY",
    "OFF",
    "UNREADABLE",
    "VIA_VOICE",
    "Decision",
    "FaceSpeakerBinder",
    "confidence_for",
    "decide",
]
