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

`speaker_bindings` (`brain/store/schema.sql`) is keyed by the speaker id and
carries `name`, `face_id`, `confidence`, `bound_by`. Before this slice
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

#: Said once per session, in the ledger and the log, when the two-person case
#: is met. Written out rather than summarised because the next person to read
#: it will be deciding whether to add the DoA field to the Pi.
CROWD_REASON = (
    "two or more attentive faces are in frame and the microphone sends no "
    "direction of arrival, so nothing here can say which of them spoke. "
    "Rules 12 binds DoA-to-face; body-protocol-v1 carries no bearing on "
    "chat.send. Left unbound: this one is the Pi-side list's."
)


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
    "BOUND",
    "BOUND_BY",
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
