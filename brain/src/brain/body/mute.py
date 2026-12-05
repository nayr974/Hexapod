"""**One mute, and the brain owns it.** Task 39 Part E.

Ryan's decision, 2026-09-15 05:57Z, in his words:

    "I would like the robot's 'double tap' action to persist, but the mute
    action can trigger the console's mute it does not need a separate mute
    mechanism."

There are two ways to ask for the microphone to stop -- the console's button
and the robot's double tap -- and **one state**. This module is that state's
only writer. The console's `POST /api/robot/{mute,unmute}` calls it and the
gesture (`body/gesture.py`) calls it, and neither of them writes the store row
or builds the frame itself.

WHY A MODULE RATHER THAN A SECOND CALL SITE. Before this part, the whole of the
mute lived inside `console/api.py:_robot_action` -- four statements that had to
happen together (the `state.mute` row, the `knobs.robot.mute` mirror, the
broadcast, the ledger line). A second caller would have had to repeat all four,
and a repetition of four statements is three chances to write one of them and
not the others. The failure would be silent in the worst way: the robot goes
quiet, the console's button still reads "unmuted", and the two disagree with
nobody to notice.

`tests/rules/test_one_mute.py` walks every file under `brain/src/brain` with
`ast` and asserts that `("state", "mute")` is written in exactly ONE place --
here -- and that `frames.mute` / `v2.build_mute` are called in exactly two: here
(the push) and `body/server.py`'s converge (the connect-time re-push, which
READS the row this module writes and never sets it).

WHAT THE BODY DOES WITH IT, AND WHAT IT DOES NOT DECIDE. Contract 2.1: the
body treats `mute`, `beeps` and `rest` as absolute state on every connect, and
`ConvergeState` re-pushes this row's value on every reconnect. The body honours
it by sending no audio at all (task 39 Part D's `MuteGate`, one send path) and
by the beep and the pose agreeing with the wire. The body holds no mute opinion
of its own and says so in its own docstring; this is the other end of that
sentence.
"""

from __future__ import annotations

import contextlib
import logging
from collections.abc import Mapping
from typing import Any

log = logging.getLogger(__name__)

__all__ = [
    "MUTE_KNOB",
    "MUTE_LEAVE_COOLDOWN_S",
    "MUTE_STATE_KEY",
    "MUTE_STATE_TABLE",
    "MUTE_SOURCES",
    "SOURCE_LEAVE",
    "SOURCE_VOICE",
    "HIS_UNMUTE_SCAN",
    "MuteSwitch",
    "his_unmute",
    "muted_from_row",
]

def _epoch(value: Any) -> float | None:
    """A store `updated_at` (UTC ISO 8601, `Z`) as epoch seconds, or None."""
    if not isinstance(value, str) or not value:
        return None
    import datetime as _dt

    try:
        return _dt.datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def muted_from_row(row: Any) -> bool | None:
    """**THE ONE SPELLING** of "what does this `state` row say about the mute".

    TASK 112 B.5. The mute's json is a BARE SCALAR -- `set(MUTE_STATE_TABLE,
    MUTE_STATE_KEY, {"json": muted})` below writes the boolean itself, and
    `brain/store/__init__.py:11` uses exactly that as the package's worked
    example of a `state` row. `MuteSwitch.read` read it correctly and the
    console re-implemented the read as `.get("muted")` on a dict, which is a key
    no writer has ever written. The console's own `_payload` then turned the
    scalar into `{}`, so the answer was `bool(None)` -- **False while the
    microphone was muted**, with no `absent` reason either, because `False` is
    not `None`. A reader and a writer share the read as one function, never as
    two expressions; this is that function.

    `None` means NO ROW HAS EVER BEEN WRITTEN, which a caller must be able to
    tell from a written `False`: the console says "no row yet" where the robot
    must say "hearing". `bool()` of the payload is deliberate -- the writer
    coerces with `bool(muted)` before storing, so anything else in there is a
    foreign writer and truthiness is the honest reading of it.
    """
    if not isinstance(row, Mapping) or "json" not in row:
        return None
    return bool(row["json"])


#: The store row that IS the mute. `brain/store/__init__.py:11` uses it as the
#: package's worked example of a `state` row, which is a fair measure of how
#: load-bearing it is.
MUTE_STATE_TABLE = "state"
MUTE_STATE_KEY = "mute"

#: The console-facing mirror (`console/knobs.py:162`, "Microphone mute. Pushed
#: as the body `mute` frame"). Best-effort: the knobs table is the console's
#: view of the state and not the state, so a failure to mirror must not stop
#: the robot being muted.
MUTE_KNOB = "robot.mute"

#: Who asked. A closed set, on the ledger row, because "the mute changed" and
#: "somebody tapped the robot's head" are different facts and a window reading
#: the day back needs both.
SOURCE_CONSOLE = "console"
SOURCE_GESTURE = "gesture"
#: BRIEF 489 (decision 188): the third asker, and the only one that only ever
#: UNMUTES -- his leaving, as perception's `person.leave` says it.
SOURCE_LEAVE = "leave"
#: BRIEF 501 (decision 190): the fourth asker, and the only one that only ever
#: MUTES -- his "mute yourself", after the robot's acknowledgement has played.
SOURCE_VOICE = "voice"
MUTE_SOURCES: tuple[str, ...] = (SOURCE_CONSOLE, SOURCE_GESTURE, SOURCE_LEAVE,
                                 SOURCE_VOICE)

#: BRIEF 644 (decision 244, amends 188/489): how long he has been gone, without
#: a break, before his leave takes the console mute off. His figure: "There
#: should be a good 10 minute cooldown before it unmutes". Measured from his
#: last `person.leave` row's store stamp; a `person.enter` of his since cancels
#: it, and his next leave starts a fresh one. Derived from rows on the mind's
#: ordinary tick (`presence.due_leave`), never held in memory. No switch.
MUTE_LEAVE_COOLDOWN_S = 600.0


#: BRIEF 801: how many of the console's newest ledger rows `his_unmute` looks
#: through for its newest mute or unmute. A bound on rows, not on time: an
#: unmute further back than this many console writes is long past mattering
#: to the gate it is read for.
HIS_UNMUTE_SCAN = 20


def his_unmute(store: Any, *, scan: int = HIS_UNMUTE_SCAN) -> dict[str, Any] | None:
    """**BRIEF 801: HIS LAST UNMUTE, AND ONLY HIS.** `{"row_id", "ts"}` (`ts`
    epoch seconds) of the newest console mute row when that row is an UNMUTE
    he made, else None.

    His unmute is the console route's own row, the one `set` writes through
    the console's request-aware ledger (`console/api.py:_robot_action`):
    `source='console'`, `event='robot_action'`, `action='unmute'`, and
    `"source": "console"` -- the log's "unmute by console". Nothing else
    counts: a release on his leaving is a `gateway` row
    (`body.mute_released`, source `leave`), a double tap writes no row, the
    microphone reopening after the robot's own speech is not this state at
    all, and a restart writes nothing. A console MUTE newer than the unmute
    ends it: the newest of the two is the one read. Never raises: a fault is
    no unmute."""
    try:
        got = store.query("ledger", where={"source": "console"}, order="id desc",
                          limit=int(scan))
    except Exception:  # noqa: BLE001 - an unread ledger is no unmute
        log.debug("mute: the console's rows could not be read", exc_info=True)
        return None
    for row in got or ():
        body = row.get("json") if isinstance(row, Mapping) else None
        if not isinstance(body, Mapping) or body.get("event") != "robot_action":
            continue
        action = body.get("action")
        if action not in ("mute", "unmute"):
            continue
        if action != "unmute" or body.get("source") != SOURCE_CONSOLE:
            return None
        ts = _epoch(row.get("ts"))
        if ts is None:
            return None
        return {"row_id": row.get("id"), "ts": ts}
    return None


class MuteSwitch:
    """The mute, read and written in one place.

    `broadcast` is **`(frame, session) -> int`**: the console API's own
    (`console/api.py:728`), which returns how many clients took the frame.
    `ledger` is `(action, payload) -> None` and is optional -- the console
    supplies its request-aware one; the gesture has no request and passes
    none, so the switch writes the row and the frame and says so in the log.

    **DO NOT PASS `Hub.broadcast` HERE. Use `MuteSwitch.for_hub`.** There are
    two callables in this tree spelled `broadcast` and their arguments are in
    OPPOSITE ORDERS:

        ConsoleAPI.broadcast(frame, session_id=None) -> int
        Hub.broadcast(session_id, frame) -> None

    Task 39 Part E's pre-flight caught exactly that: `app.py` handed
    `self.hub.broadcast` straight to this constructor, every test used a double
    with the console's shape, and the first real double tap raised
    `'str' object has no attribute 'get'` INSIDE the toggle -- after the
    `state.mute` row and the knob mirror had been written. The robot would have
    been left muted in the store, unmuted on the wire, with the console's
    button reading "muted" and the microphone still streaming: the two-sources
    -of-truth failure this module exists to prevent, produced by the wiring
    rather than by a second state. It is why the adapter below exists and why
    it is a named constructor rather than a lambda at the call site.
    """

    def __init__(
        self,
        store: Any,
        *,
        broadcast: Any,
        writer: str,
        ledger: Any = None,
    ) -> None:
        self.store = store
        self.broadcast = broadcast
        self.writer = writer
        self.ledger = ledger

    @classmethod
    def for_hub(
        cls,
        store: Any,
        hub: Any,
        *,
        session_id: str,
        writer: str,
        ledger: Any = None,
    ) -> MuteSwitch:
        """Build a switch that pushes through `body.hub.Hub`.

        The one place the two argument orders are reconciled, with the count
        taken the way `ConsoleAPI.broadcast` takes it -- `len(hub.clients(...))`
        -- so "the robot heard it" means the same thing whichever asker moved
        the mute. Both calls are suppressed for the same reason the console's
        are: a hub that raises must not leave the state half-written.
        """

        def push(frame: dict[str, Any], session: str | None = None) -> int:
            target = session or session_id
            clients = 0
            with contextlib.suppress(Exception):
                clients = len(hub.clients(target))
            with contextlib.suppress(Exception):
                hub.broadcast(target, frame)
            return clients

        return cls(store, broadcast=push, writer=writer, ledger=ledger)

    # -- the read -----------------------------------------------------------

    def read(self) -> bool:
        """The current mute, or False when the row has never been written.

        False on an unreadable store, and loudly: contract 2.1 makes `mute`
        one of the four frames that is ALWAYS pushed on connect and must have a
        definite value, and a robot that cannot read its mute must default to
        hearing rather than to being deaf -- the same fail-open rule every gate
        in `turn/gates.py` states ("going mute on a camera or a file is worse
        than the gate being wrong").
        """
        try:
            row = self.store.get(MUTE_STATE_TABLE, MUTE_STATE_KEY)
        except Exception:  # noqa: BLE001
            log.exception("mute: state.mute could not be read; reporting unmuted")
            return False
        #: `None` (no row) becomes False here, which IS the fail-open above.
        #: The distinction is kept in `muted_from_row` for the console, which
        #: has to say "no row yet" rather than "hearing".
        return muted_from_row(row) or False

    # -- the write ----------------------------------------------------------

    def set(
        self,
        muted: bool,
        *,
        source: str,
        session: str | None = None,
        cause: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        """**The one write.** Row, knob mirror, frame, ledger -- in that order.

        The order is the decision: the STATE is written before the frame goes
        out, so a body that reconnects a millisecond later converges to the new
        value rather than the old one. The knob mirror sits between them and is
        suppressed, because it is the console's view and not the state.

        `cause` (brief 489) rides on the ledger line and the result when an
        asker has one to name -- the `person.leave` row behind a release.
        """
        from . import frames  # local: `console/api.py` does the same, and the
        # body package must not be imported at brain import time.

        if source not in MUTE_SOURCES:
            raise ValueError(f"mute source must be one of {MUTE_SOURCES}: {source!r}")
        muted = bool(muted)
        self.store.set(
            MUTE_STATE_TABLE, MUTE_STATE_KEY, {"json": muted}, writer=self.writer
        )
        try:
            self.store.set(
                "knobs", MUTE_KNOB, {"value": 1 if muted else 0}, writer=self.writer
            )
        except Exception:  # noqa: BLE001 - the console's view, not the state
            log.debug("mute: the knobs mirror could not be written", exc_info=True)
        frame = frames.mute(muted)
        clients = self.broadcast(frame, session)
        action = "mute" if muted else "unmute"
        line: dict[str, Any] = {"action": action, "muted": muted,
                                "clients": clients, "source": source}
        if cause is not None:
            line["cause"] = dict(cause)
        if self.ledger is not None:
            self.ledger(action, dict(line))
        log.info("mute: %s by %s (%d client%s took the frame)",
                 action, source, clients, "" if clients == 1 else "s")
        return {**line, "frame": frame}

    def release_on_leave(
        self,
        leave: Mapping[str, Any],
        *,
        row_id: int,
        ts: float | None,
        session: str | None = None,
        gone_s: float | None = None,
    ) -> dict[str, Any] | None:
        """**BRIEF 489: HE LEFT, SO THE CONSOLE MUTE COMES OFF.** Decision 188.

        **BRIEF 644 (decision 244): ONLY ONCE HE HAS BEEN GONE TEN MINUTES.**
        The caller is no longer the presence consumer at the leave's row but
        the mind's ordinary tick, once `presence.due_leave` finds his last
        leave `MUTE_LEAVE_COOLDOWN_S` old with no enter of his since; `gone_s`
        (how long he was gone) rides on the cause.

        `leave` is perception's `person.leave` row (`perception/room.py:
        _ledger_event`) as the brain's presence consumer read it, `row_id` its
        ledger id and `ts` its store-stamped instant. The caller has already
        decided the row names him; this decides only about the mute.

          * The mute OFF: nothing is written -- no row, no frame, no line.
          * The mute ON, set BEFORE the leave was written: released by `set`,
            the very call the console's own unmute makes (`console/api.py:
            _robot_action`), so `state.mute`, the knob mirror, the body frame
            and the console's badge all move together. Exactly ONE ledger row,
            `body.mute_released`, naming the leave (`cause`).
          * The mute ON but set AFTER the leave's row (`state.mute.updated_at`
            later than `ts`): he was already gone when it was set, so it waits
            for the NEXT leave. A store with no `updated_at` (a double) skips
            the comparison.

        Perception's dwell comes first: `person.leave` is only written
        once `perception/people.py:_maybe_leave` has held the departure for
        `PERSON_LEAVE_HOLD_S`, and a re-sighting inside it cancels the hold, so
        a retracted leave is a row that never exists. Nothing here re-mutes on
        his return, and this is the CONSOLE's mute only: the robot's own hold
        on its microphone while it speaks is not this state and is not touched.

        Returns `set`'s result, or None when nothing was released. Raises
        nothing a caller must handle beyond the store's own errors.
        """
        try:
            row = self.store.get(MUTE_STATE_TABLE, MUTE_STATE_KEY)
        except Exception:  # noqa: BLE001 - unknown is not muted: release nothing
            log.warning("mute: state.mute could not be read; the leave releases nothing",
                        exc_info=True)
            return None
        if not muted_from_row(row):
            return None
        set_at = _epoch(row.get("updated_at")) if isinstance(row, Mapping) else None
        if set_at is not None and ts is not None and set_at > float(ts):
            log.info("mute: set after the leave on ledger row %s; held for the next leave",
                     row_id)
            return None
        from ..row_keys import BODY_MUTE_RELEASED_EVENT, EVENT
        from .telemetry import LEDGER_SOURCE

        def ledger(_action: str, line: dict[str, Any]) -> None:
            self.store.append(
                "ledger",
                {"source": LEDGER_SOURCE, "json": {EVENT: BODY_MUTE_RELEASED_EVENT, **line}},
                writer=self.writer,
            )

        cause = {"event": leave.get("event"), "row_id": int(row_id),
                 "at": leave.get("at"), "key": leave.get("key"),
                 "identity": leave.get("identity")}
        if gone_s is not None:
            cause["gone_s"] = round(float(gone_s), 3)
        return MuteSwitch(self.store, broadcast=self.broadcast, writer=self.writer,
                          ledger=ledger).set(False, source=SOURCE_LEAVE,
                                             session=session, cause=cause)

    def mute_by_voice(
        self,
        cause: Mapping[str, Any],
        *,
        session: str | None = None,
    ) -> dict[str, Any]:
        """**BRIEF 501: HE SAID "MUTE YOURSELF", SO THE CONSOLE MUTE GOES ON.**

        Decision 190. `cause` names the turn that asked (`run_id`, `who`,
        `phrase_index`, `chars`, `at`), and the gate calls this only once the
        Pi's speaker report for that turn's run has landed, so the
        acknowledgement has been heard first. It is `set(True)` -- the very
        call the console's own mute makes -- so `state.mute`, the knob mirror,
        the body frame and the console's badge move together, and exactly ONE
        ledger row, `body.mute_by_voice`, carries the cause. Nothing here can
        hear "unmute": the console or his leaving (489) takes it off.
        """
        from ..row_keys import BODY_MUTE_BY_VOICE_EVENT, EVENT
        from .telemetry import LEDGER_SOURCE

        def ledger(_action: str, line: dict[str, Any]) -> None:
            self.store.append(
                "ledger",
                {"source": LEDGER_SOURCE, "json": {EVENT: BODY_MUTE_BY_VOICE_EVENT, **line}},
                writer=self.writer,
            )

        return MuteSwitch(self.store, broadcast=self.broadcast, writer=self.writer,
                          ledger=ledger).set(True, source=SOURCE_VOICE,
                                             session=session, cause=dict(cause))

    def mute_taken_back(self, cause: Mapping[str, Any]) -> dict[str, Any]:
        """**BRIEF 511: HIS BARGING WORDS TOOK THE "MUTE YOURSELF" BACK.**

        Nothing is set and nothing is broadcast: the mute stays as it was.
        One ledger row, `body.mute_taken_back`, carries the request's cause
        (the turn that asked, `ack` -- `cut` or `owed` -- `ack_end`,
        `barged_by`) and `taken_back_by` (the turn whose words took it back,
        its `phrase_index` into `addressing.MUTE_TAKE_BACK_PHRASES`)."""
        from ..row_keys import BODY_MUTE_TAKEN_BACK_EVENT, EVENT
        from .telemetry import LEDGER_SOURCE

        line = {"action": "taken_back", "muted": self.read(),
                "source": SOURCE_VOICE, "cause": dict(cause)}
        self.store.append(
            "ledger",
            {"source": LEDGER_SOURCE, "json": {EVENT: BODY_MUTE_TAKEN_BACK_EVENT, **line}},
            writer=self.writer,
        )
        return line

    def toggle(self, *, source: str, session: str | None = None) -> dict[str, Any]:
        """Read, invert, write. What the double tap does.

        Read-then-write and not an atomic store operation on purpose: the two
        askers are a person's finger and a person's mouse, seconds apart at the
        closest, and the store has no compare-and-set. A lost update here would
        cost one press of a button that is idempotent on the next press.
        """
        return self.set(not self.read(), source=source, session=session)
