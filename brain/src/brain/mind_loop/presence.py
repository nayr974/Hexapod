"""The wake consumer: perception's `ledger` wakes become `presence` turns.

Task 31 Part B.6, the second half. The finding it closes is
`docs/results/31-head-perception-slice-1.md` Part B.3.9: perception mints wakes
and **delivers them nowhere**. There was no HTTP wake route, the store socket
carries `get/set/append/query` and no fifth call, every wake the brain runs is
an in-process `engine.submit` a second process cannot reach -- and so no `Turn`
in the repo was ever built with `trigger="presence"` though the admission
priority has been declared and unused since task 11 (`brain/turn/states.py:72`,
`"presence": 30`) and the gate stack already understands `presence:*` verdicts.

**The transport is the ledger, read by a scheduler job.** Perception already
writes its wakes and its room events there as `source = "perception"` rows,
which `docs/contracts/store.md` calls "what the robot saw or heard about the
room". A row is a record with a store-stamped `ts` and an id that only goes up,
which is all a consumer needs; nothing new crosses the socket, no method is
added, and perception does not have to learn a second protocol. `mind_presence`
reads the rows past its cursor each tick and marks what it did with each one.

**NEVER `chat.send`.** B.3.9 found that path and rejected it on purpose: the
body websocket's `chat.send` submits at `trigger="voice"`, priority 100, which
is *turn injection as a person speaking* -- the text lands in `turns` as a user
utterance and is broadcast to the body as `user_message`. A robot that greets a
stranger because perception pretended to be the stranger is a worse fault than a
wake that never fires. A wake is the robot noticing something, so it is a turn
of its own trigger at its own priority, below every human utterance.

**The four event types** (`docs/rules/perception.md` section 7, "The four event
types in ROOM.md"): `person.enter`, `person.leave`, `person.identity_resolved`,
`scene.lighting_change`. Every perception row of one of those types is consumed
here, and `WAKES` is the table of which of them may reach the model:

  * `person.enter` -- wakes only when the row carries a section 7 wake kind.
    An entry is not a greeting; the room model decides whether it earned one
    (`arrival:` after 300 s away, `unknown:<pid>:dwell` after 20 s of dwell).
  * `person.identity_resolved` -- the same rule one moment later: a face that
    resolved to a known name is the `arrival:<name>` case.
  * `person.leave` -- **never** wakes. Rules 7, `ENRICHMENT_ROUTES`: "a
    stranger's exit fires nobody's trigger". A robot that says goodbye to the
    door is the fault, not the feature.
  * `scene.lighting_change` -- **never** wakes. The room model's own hysteresis
    already throttles it to one per 45 s; it is context for the next turn, not
    a reason for one.

A consumed row that does not wake is still marked delivered, so the cursor never
stalls behind rows nothing will ever speak.

**The vocabulary is section 7's, and the words are the brain's.** `arrival:<name>`
and `unknown:<pid>:dwell`, each rendered here into the text the model reads and
the `directive` beside it. RRRobot's daemon posted the prompt and the directive
over the wire (`presence.py:1930-1953`); this one does not, and that is
deliberate. A perception client may append `ledger` rows (`brain/store/acl.py`),
so a row that could supply its own `text` would be the ritual hole again with a
different key: arbitrary text, spoken. The row supplies a **kind**; the brain
supplies the sentence, and only the name or the pid inside the kind reaches it,
bounded by `NAME_RE` and `PID_RE`. Anything else in the `kind` position is
refused -- an unknown wake kind is recorded and never spoken.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from mind.common import append_ledger, epoch, iso, read_state, write_state

log = logging.getLogger("brain.mind_loop.presence")

#: `ledger.source` for everything perception writes (`docs/contracts/store.md`).
SOURCE = "perception"

#: `json.event` on the row perception's `LedgerWakeSink` writes
#: (`perception/room.py:370`).
WAKE_EVENT = "wake"

#: `docs/rules/perception.md` section 7, and `perception/people.py`'s
#: `ROOM_EVENT_TYPES`, in the same order.
EVENT_TYPES = (
    "person.enter",
    "person.leave",
    "person.identity_resolved",
    "scene.lighting_change",
)

#: Which event types may carry a wake to the model at all. The other two are
#: consumed, recorded and never spoken -- see the table in the module docstring.
WAKES = frozenset({"person.enter", "person.identity_resolved"})

#: `brain/turn/states.py`, `PRIORITY["presence"] = 30`. Named here so the turn
#: this module builds and the priority the admission rules declare cannot drift;
#: `Turn.priority` derives it from the trigger, and a test asserts the 30.
TRIGGER = "presence"

#: The mind's own bookkeeping row: the cursor, the counts, and whether delivery
#: was armed at the last tick. `state.mind.presence_wakes`, writer
#: `brain.mind_loop`. Under `mind.` and therefore **outside** what a perception
#: client may write (`brain/store/acl.py`), so nothing on the socket can rewind
#: the cursor and have a wake delivered twice.
CURSOR_STATE = "mind.presence_wakes"

#: How many rows one tick will consume. A backlog drains over several ticks
#: rather than submitting a burst of turns at once.
BATCH = 50

#: A wake older than this is consumed and **not** spoken. Two reasons, and both
#: are load-bearing. A greeting is only a greeting while the person is still in
#: the doorway -- the room model's own person decay is 60 s. And this is what
#: makes it safe to run the consumer disabled (`MindConfig.presence_wakes` off)
#: while perception is proved: the rows minted during that window age out
#: instead of being spoken in a rush the moment delivery is armed.
MAX_AGE_S = 120.0

WRITER = "brain.mind_loop"

#: What a name and a pid may look like inside a wake kind. The kind string comes
#: off a `ledger` row, and a perception client is allowed to append those
#: (`brain/store/acl.py`), so the one piece of it that reaches the model is
#: bounded here: at most three name-shaped words, and the pid is the room
#: model's short handle. Without this, `arrival:<anything at all>` would be a
#: sentence of the caller's choosing dressed as a greeting -- the same fault the
#: ACL closes one layer up. It bounds the **shape** and is not a sanitiser: what
#: keeps this path safe is that the row picks a kind and the brain writes the
#: sentence, with the ACL deciding who may write a row at all.
NAME_RE = re.compile(r"[^\W\d_][\w'\-]{0,23}(?: [^\W\d_][\w'\-]{0,23}){0,2}")
PID_RE = re.compile(r"[A-Za-z0-9_\-]{1,24}")


# ======================================================================
# section 7's vocabulary
# ======================================================================


def _arrival(name: str, away_s: float | None) -> tuple[str, str]:
    when = ""
    if away_s and away_s >= 60:
        when = f" It has been about {round(away_s / 60)} minutes since you last saw them."
    return (
        f"[camera-presence] {name} just arrived.{when}",
        f"Greet {name} the way you would greet someone you know walking back in: "
        "one short line, in your own voice. If you have nothing warm to say, say nothing.",
    )


def _unknown_dwell(pid: str, dwell_s: float | None) -> tuple[str, str]:
    """The dwell wake. Task 32 D.2, 2026-09-12: it used to say "someone you do
    not recognise", and that framing is what broke.

    The old sentence made the event about a STRANGER, so when the person turned
    out to be the one the model was already mid-conversation with, the whole
    wake stopped applying and the name that arrived was heard as a familiar
    voice saying a name rather than a face being introduced. Both halves are
    true at once -- the face is unregistered, the partner is familiar -- and
    the wake now says which one it is about, and what to do.

    **No conditional on knowing the person.** Ryan, 2026-09-12: "'if you know
    who you are talking to' is also confusing it ... it is acting as if that
    means I should already be registered." A clause the model can evaluate is
    a clause it can answer "yes, and therefore this is already done" to, which
    is the week-old-Ryan reasoning in another costume. The only condition left
    is whether it HAS a name, and a name it already knows them by counts.
    """
    held = f" for about {round(dwell_s)} seconds" if dwell_s else ""
    return (
        f"[camera-presence] Someone whose face you have not registered has been in "
        f"the room{held}. [LOOK:{pid}]",
        "Call `enrol_face` with the name you have for this person -- the one they "
        "just gave you, or the one you have been calling them in this conversation, "
        "even if they have not said it to you tonight -- and say you have done it. "
        "Your camera has not learned their face; knowing who you are "
        "talking to does not mean their face is registered, and faces are registered "
        "only by `enrol_face`, which you have right now. The name is provisional "
        "until they confirm it, so being unsure is not a reason to hold it back. "
        "Only if you have no name for them at all, ask for their name, once, "
        "briefly, and call `enrol_face` when they give it. If they would rather not "
        "say, let it go and do not ask again.",
    )


def vocabulary(kind: str, payload: Mapping[str, Any]) -> tuple[str, str] | None:
    """Section 7's two wake kinds as (text, directive), or None if it is neither.

    None is a refusal, not an omission: an unrecognised `kind` is recorded and
    never spoken. The kind string is parsed, never interpolated into the text --
    only the name or the pid it names reaches the model, so a `kind` carrying a
    sentence cannot become a sentence the robot says.
    """
    if kind.startswith("arrival:"):
        name = kind.split(":", 1)[1].strip()
        if not name or name.lower() == "none" or not NAME_RE.fullmatch(name):
            return None
        return _arrival(name, _as_float(payload.get("away_s")))
    parts = kind.split(":")
    if len(parts) == 3 and parts[0] == "unknown" and parts[2] == "dwell":
        if not PID_RE.fullmatch(parts[1]):
            return None
        return _unknown_dwell(parts[1], _as_float(payload.get("dwell_s")))
    return None


def _as_float(value: Any) -> float | None:
    try:
        return None if value is None or isinstance(value, bool) else float(value)
    except (TypeError, ValueError):
        return None


# ======================================================================
# the rows
# ======================================================================


@dataclass
class Wake:
    """One perception row the consumer has decided about."""

    row_id: int
    event: str
    at: float
    kind: str = ""
    text: str = ""
    directive: str = ""
    payload: Mapping[str, Any] = field(default_factory=dict)

    @property
    def speaks(self) -> bool:
        return bool(self.text)

    def identity(self) -> str | None:
        value = self.payload.get("identity")
        return str(value) if value else None


def parse(row: Mapping[str, Any], *, row_id: int, ts: float) -> Wake | None:
    """One `ledger` row as a `Wake`, or None if this consumer does not own it.

    Two shapes are accepted, because perception writes one today and may fold
    them together later: the wake row (`event == "wake"`, the vocabulary in
    `kind`, `perception/room.py:370`) and a room-event row of one of the four
    types (`perception/room.py:788`), which carries a wake when it carries a
    `kind`. A wake row already marked `delivered` is not ours.
    """
    event = str(row.get("event") or "")
    if event == WAKE_EVENT:
        if row.get("delivered"):
            return None
        kind = str(row.get("kind") or "")
        event_type = str(row.get("event_type") or "") or _event_of(kind)
        if event_type not in EVENT_TYPES:  # a row naming a type section 7 does not
            event_type = _event_of(kind)
    elif event in EVENT_TYPES:
        kind = str(row.get("kind") or "")
        event_type = event
    else:
        return None
    wake = Wake(row_id=row_id, event=event_type, at=ts, kind=kind, payload=dict(row))
    if kind and event_type in WAKES:
        spoken = vocabulary(kind, row)
        if spoken is None:
            log.warning(
                "presence: ledger row %s carries an unknown wake kind %r; not delivered",
                row_id, kind,
            )
        else:
            wake.text, wake.directive = spoken
    return wake


def _event_of(kind: str) -> str:
    """The event type a bare wake kind belongs to (section 7).

    Both of section 7's kinds are about a person who is now in the room, which
    is `person.enter`; the dwell wake is the same entry twenty seconds on, and
    the arrival wake is the same entry with a name. A row that says its own
    `event_type` is believed over this.
    """
    return "person.enter"


def read_undelivered(store: Any, *, after_id: int, limit: int = BATCH) -> list[Wake]:
    """The perception rows past the cursor, oldest first, as wakes.

    `ledger` ids only go up and the store stamps `ts` at the insert, so the
    cursor is the whole of "which rows have been delivered" -- there is no
    second write to the ledger row itself, which is append-only by contract.
    """
    try:
        rows = store.query(
            "ledger",
            where={"source": SOURCE, "id": {">": int(after_id)}},
            order="id",
            limit=int(limit),
        )
    except Exception:  # noqa: BLE001 - a read must never kill a tick
        log.warning("presence: the ledger could not be read", exc_info=True)
        return []
    out: list[Wake] = []
    for row in rows:
        payload = row.get("json")
        if not isinstance(payload, dict):
            continue
        wake = parse(payload, row_id=int(row["id"]), ts=epoch(row.get("ts")) or 0.0)
        if wake is not None:
            out.append(wake)
    return out


def newest_id(store: Any) -> int:
    """The newest perception row id, for a consumer that has never run.

    A brain that starts with a cursor of zero would walk every perception row
    ever written -- Part B.3's bench runs included -- and record a stale drop
    for each. The first tick adopts the present instead: nothing before the
    consumer existed was ever going to be delivered.
    """
    try:
        rows = store.query("ledger", where={"source": SOURCE}, order="id desc", limit=1)
    except Exception:  # noqa: BLE001
        log.warning("presence: the ledger could not be read", exc_info=True)
        return 0
    return int(rows[0]["id"]) if rows else 0


def turn_for(wake: Wake, *, session_id: str) -> Any:
    """The `presence` turn. Priority 30 comes from the trigger, not from here."""
    from ..turn.turns import Turn

    return Turn(
        text=wake.text,
        session_id=session_id,
        trigger=TRIGGER,
        via=None,
        system_context=wake.directive or None,
        # The wake's own ledger id, so a turn can be traced back to the row that
        # asked for it and a re-submission of the same row is recognisable.
        client_msg_id=f"presence:{wake.row_id}",
    )


def record(
    store: Any,
    wake: Wake,
    *,
    now: float,
    spoke: bool,
    why: str,
    run_id: str | None = None,
    admission: str | None = None,
) -> int | None:
    """The delivery record: one `ledger` row per consumed wake.

    `source` stays `perception` -- the row is about what the robot saw, and it
    reads as one story beside the wake it answers -- and `writer` is
    `brain.mind_loop`, which is who decided. This is the "marked delivered" half
    that the append-only ledger cannot express by editing the wake row.
    """
    return append_ledger(
        store,
        SOURCE,
        {
            "event": "wake_delivered",
            "at": iso(now),
            "wake_id": wake.row_id,
            "wake_event": wake.event,
            "kind": wake.kind,
            "spoke": spoke,
            "why": why,
            "run_id": run_id,
            "admission": admission,
        },
        writer=WRITER,
    )


def cursor(store: Any) -> dict[str, Any]:
    return read_state(store, CURSOR_STATE) or {}


def last_id(store: Any) -> int:
    row = cursor(store)
    try:
        return int(row.get("last_id") or 0)
    except (TypeError, ValueError):
        return 0


def save_cursor(store: Any, *, now: float, last: int, enabled: bool, **counts: Any) -> None:
    row = cursor(store)
    row.update({"ts": now, "at": iso(now), "last_id": int(last), "enabled": bool(enabled)})
    for name, value in counts.items():
        row[name] = row.get(name, 0) + value if isinstance(value, int) else value
    write_state(store, CURSOR_STATE, row, writer=WRITER)


__all__ = [
    "BATCH",
    "CURSOR_STATE",
    "EVENT_TYPES",
    "MAX_AGE_S",
    "SOURCE",
    "TRIGGER",
    "WAKES",
    "WAKE_EVENT",
    "Wake",
    "cursor",
    "last_id",
    "newest_id",
    "parse",
    "read_undelivered",
    "record",
    "save_cursor",
    "turn_for",
    "vocabulary",
]
