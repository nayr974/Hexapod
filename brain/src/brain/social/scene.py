"""TASK 131, plan B1: the social scene, and the feed that wakes it.

The brain's answer to "what is happening in the room" as a STATE rather than a
reading taken per turn: who is here and how long, whether anyone is attending,
whether the conversation is over, and the moments at which the robot *could*
speak. **Nothing here makes it speak or move** (brief, Not in scope); the
openings are written as rows so the detector can be measured before anything
acts on it.

Behind `BRAIN_SOCIAL_SCENE`, default off in code, the dataclass default being
the way back.

THE FEED, AND FOUR THINGS THE DESIGN GOT WRONG ABOUT IT (verified against the
code 2026-10-02; brief 131 and plan B1 carry the dated correction):

  1. `register_view_hook(name, hook, *, tables=None)` takes the hook's NAME
     first, not a table. `tables=None` means EVERY write, so a hook registered
     as `register_view_hook("room_now", …)` would fire on every ledger append
     in the process. The filter is `tables=("state",)`.
  2. There is no `room_now` table: it is `state` with key `room_now`
     (`row_keys.ROOM_STATE_KEY`), so the key is compared in the hook.
  3. The hook is called `hook(table, key)` (`store.py:410-417`) and NEVER
     receives the row, so it cannot "put the row on the queue". It enqueues a
     notification; the scene task reads `state.room_now` when it drains. That
     is the better shape anyway -- reading in the hook would be computing in
     the hook.
  4. **THE HOOK CAN FIRE OFF THE EVENT LOOP.** Perception's socket writes
     dispatch into the same `Store` from inside the asyncio client handler
     (`server.py:363`), which is on the loop -- but `tools/memory.py:407`
     writes `state` through `asyncio.to_thread`, so a hook filtered to `state`
     fires in a WORKER THREAD the first time the robot remembers a fact while
     the scene runs. `asyncio.Queue.put_nowait` is not threadsafe, so the loop
     is captured at build and the enqueue goes through
     `loop.call_soon_threadsafe`, which is correct from either thread.

AND THE HOOK RUNS SYNCHRONOUSLY INSIDE THE WRITE PATH. `_fire_view_hooks` is
called from `Store.set` before it returns, so for perception's writes it runs on
the loop between the commit and the socket reply. Work there delays every other
brain task AND perception's next write. So the hook does three things -- compare
the key, schedule, return -- and the queue is UNBOUNDED so the enqueue cannot
raise into a write path whose exceptions are logged and swallowed (a full queue
would otherwise turn a slow consumer into a silent dropped notification).
"""

from __future__ import annotations

import asyncio
import datetime as _dt
import logging
import time
from collections.abc import Callable, Mapping
from typing import Any

from ..row_keys import HIS_TURN_SOURCES, ROOM_STATE_KEY, TURN_ROLE_HIS
from ..store.read_ahead import written_off_the_loop
from . import rows

log = logging.getLogger("brain.social.scene")

#: The table the hook watches. One constant, used by the registration and by
#: the test that asserts the registration.
HOOK_TABLES: tuple[str, ...] = ("state",)

#: The hook's name in the store's registry.
HOOK_NAME = "social.scene"

#: The `writer` on every row this module appends or sets.
WRITER = "brain.social.scene"

#: The knob, named beside the code that obeys it, as `LOOK_AT_PERSONS_ENV` is
#: (`brain/body/look.py:153`) and read in `app.py`'s `Config.from_env`.
#:
#: READ WITH AN ALLOWLIST (`app._on`): only 1, true, yes and on turn it on, so a
#: typo leaves the scene off. Every older `BRAIN_*` flag is a denylist and a typo
#: turns THOSE on; the polarity is read from the parser, never from memory
#: (CLAUDE.md, 2026-10-02, after one box carried both forms).
#:
#: OFF IN CODE, and the dataclass default is the way back rather than a
#: preference: with it unset the brain registers no hook, drains nothing and
#: writes no `social` row, which is exactly today's behaviour. The scene's own
#: tests set it on explicitly; every other helper that builds a config takes the
#: LIVE value, which is off -- a default that selects a pipeline is a fixture,
#: not a default (task 84 B).
SOCIAL_SCENE_ENV = "BRAIN_SOCIAL_SCENE"


class SceneFeed:
    """`state.room_now` changes, delivered to the scene task without computing.

    The queue carries `(table, key)` notifications, not rows: see this module's
    header, point 3. Coalescing is the DRAINER's job, not the hook's -- the hook
    must not decide anything.
    """

    def __init__(self, *, loop: asyncio.AbstractEventLoop | None = None) -> None:
        #: Unbounded on purpose (header). A bounded queue would make a slow
        #: consumer into a dropped notification inside a write whose exception
        #: is swallowed, which is the quietest possible failure.
        self.queue: asyncio.Queue[tuple[str, str | None]] = asyncio.Queue()
        self._loop = loop
        #: Counted so the hook's own behaviour is measurable: `notified` is
        #: every fire that matched, `skipped` every fire that did not. A census
        #: of the two says whether the table filter is doing its job.
        self.notified = 0
        self.skipped = 0
        #: `Store` has NO unregister, so the registration outlives the task it
        #: feeds and the teardown has to make it inert from this side.
        self._detached = False
        self.after_detach = 0

    def bind_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        """Capture the loop the drainer runs on. Called from `_lifespan`."""
        self._loop = loop

    def detach(self) -> None:
        """Stop enqueueing, for the teardown. Idempotent.

        `Store` exposes `register_view_hook` and no inverse, so the hook stays
        registered for the life of the store: after `_teardown` cancels the
        drainer, every `state` write would keep growing an unbounded queue that
        nothing reads. The flag is the only way to make the registration inert,
        and the fires after it are COUNTED rather than dropped silently, so a
        teardown that detaches too early is visible in `describe()`.
        """
        self._detached = True

    def hook(self, table: str, key: str | None) -> None:
        """The view hook. Three steps and no decisions. **Never raises.**

        It is called inside `Store.set` on the loop for perception's writes and
        in a worker thread for the memory tool's, so the enqueue is scheduled
        rather than performed (header, point 4).
        """
        if self._detached:
            self.after_detach += 1
            return
        if key != ROOM_STATE_KEY:
            self.skipped += 1
            return
        self.notified += 1
        loop = self._loop
        if loop is None:                       # not attached yet; nothing drains
            return
        try:
            loop.call_soon_threadsafe(self.queue.put_nowait, (table, key))
        except RuntimeError:
            # The loop is closed (teardown raced a write). The scene is gone;
            # a lost notification costs nothing and a raise here would reach a
            # handler that swallows it anyway.
            log.debug("scene feed: loop closed, notification dropped")

    def describe(self) -> dict[str, Any]:
        return {"queued": self.queue.qsize(), "notified": self.notified,
                "skipped": self.skipped, "detached": self._detached,
                "after_detach": self.after_detach}


def register(store: Any, feed: SceneFeed) -> None:
    """Attach `feed.hook` to `state` writes. One place, so the test that asserts
    the registration asserts what production does."""
    store.register_view_hook(HOOK_NAME, feed.hook, tables=HOOK_TABLES)


__all__ = ["HOOK_NAME", "HOOK_TABLES", "SceneFeed", "register"]  # extended below


# ---------------------------------------------------------------- the clauses
#
# Each detector is a PURE function of readings already taken, so every clause
# can be driven true and false without a store, a loop or a clock. The scene
# task's job is to take the readings; deciding is here.


def conversation_ended(
    *, runs_in_flight: int, speaking: bool, onset_busy: bool,
    since_last_turn_end_s: float | None,
) -> bool:
    """**A CONJUNCTION OF FOUR, and the brief names each.** No non-terminal run
    on `reachy`, not speaking, onset not busy, and `ENDED_QUIET_S` since the
    last turn ended.

    **A CONVERSATION IS AN EXCHANGE WITH A PERSON** (task 220). The robot's own
    utterances -- a presence greeting, a social remark, a voiced impulse --
    neither begin one nor end one, so `since_last_turn_end_s` is measured from
    HIS last turn and from nothing else (`SceneTask._since_last_turn_end`,
    `row_keys.HIS_TURN_SOURCES`). Without that, each autonomous utterance
    started a conversation of nobody's and ended it 25 s later, and the
    inner life spent a reflection on it.

    `since_last_turn_end_s is None` means **no turn has ended that we know of**,
    which is not the same as a long quiet: a fresh process with no `turns` row
    has no evidence the conversation ended, so it answers False. The absence of
    a reading is not a reading -- the `pcm_seconds` rule in a new place.

    `runs_in_flight` is the count of runs whose LATEST state is non-terminal
    (`console/api.py:_runs_in_flight`), never a row count: every finished run
    leaves PENDING and STREAMING rows behind for ever.
    """
    if runs_in_flight > 0 or speaking or onset_busy:
        return False
    if since_last_turn_end_s is None:
        return False
    return since_last_turn_end_s >= rows.ENDED_QUIET_S


def speech_paused(conversation: Mapping[str, Any] | None, *, aged_s: float = 0.0) -> bool:
    """**THE GAP IN SPEECH**, the reading `pause_after_speech` (`turn_end_quiet`)
    fires on: nobody speaking (no onset, his or overheard), the robot not
    speaking and no run in flight, and `PAUSE_AFTER_SPEECH_S` since his last
    turn ended. `aged_s` is how old the scene row is, so a reader holding a row
    written a moment ago ages its `since_last_turn_end_s` by the row's own
    stamp; no turn ended that we know of is no speech going on.

    BRIEF 538: the room raise of a due task waits for this; `pause_openings`
    is the same reading with its once-per-turn arming. PURE. A row that is not
    a conversation block is no pause.
    """
    if not isinstance(conversation, Mapping):
        return False
    if (conversation.get("speaking") or conversation.get("onset_busy")
            or int(conversation.get("runs_in_flight") or 0) > 0):
        return False
    since = conversation.get("since_last_turn_end_s")
    if not isinstance(since, (int, float)) or isinstance(since, bool):
        return True
    return float(since) + max(0.0, float(aged_s)) >= rows.PAUSE_AFTER_SPEECH_S


def attentive_opening(
    *, away_before_s: float | None, held_s: float,
) -> bool:
    """The "looked at the robot" opening, with the hold task 130 s1 earned.

    `away_before_s` is how long the person was NOT attentive before this
    episode; `held_s` is how long they have been attentive since it began. Both
    thresholds must be met, and `held_s` is measured at the moment of asking --
    so a caller asking too early gets False and may ask again, rather than the
    detector promising to tell it later.

    **CORRECTED 2026-10-03 (133 A.2, results 130 s5.7): the ~100 is the RE-ADMISSION
    LOOP'S figure, not attention's.** Three samples, gx10-1's: a1a2 101 enters / 211
    flips in 2 h (2.09 per enter), a quiet present hour 6 / 15 (2.50), a second present
    hour 62 / 117 (1.89). Per HOUR spans 15 to 117 and tracks the enter rate (6 to 62 an
    hour); per ENTER spans only 1.89 to 2.50, so per-enter is the quantity that survives
    and an hourly rate is not a design constant. **The reasoning below holds whatever
    the rate is**: the rule is to read the opening ROW and never the raw flip, which is
    true at 117 an hour and at 15.
    The raw flip fires ~100 times a present hour at p25 dwell 6.6 s (results 130
    s1), so WITHOUT the 5 s hold this fires on jitter about as often as on a
    look. `away_before_s is None` means the person has only just appeared and
    there is no "before" -- an arrival, which is a DIFFERENT opening kind, so
    this one declines rather than claiming it.
    """
    if away_before_s is None:
        return False
    return (away_before_s >= rows.ATTENTIVE_AWAY_S
            and held_s >= rows.ATTENTIVE_HELD_S)


def activity_change_opening(*, before: Any, after: Any) -> bool:
    """Design 3.2's "a finished activity": the CONFIRMED enum moved.

    TASK 131 B1.1, and the three refusals are the whole detector:

    * **`unknown` on either side is not a change.** The scene reads `unknown`
      when the knob is off, the fold is absent, the fold is stale, or the row
      predates task 132 -- so treating it as a value would make every restart,
      every camera fault and every gist outage an "opening", which is the
      instrument-arriving fault wearing a detector's clothes.
    * **The first reading of a session is not a change**, which is the same
      refusal: `before` is `unknown` until a fold has been read once.
    * **A change TO the same word is not a change**, which only matters because
      perception's confirm can re-publish the value it already held.

    NO HOLD IS ADDED HERE. `gist.ActivityConfirm` has already required two
    consecutive gists to agree, so the change this sees is 60 to 120 s old by
    construction; design 3.2 states that lag is fine for a state, and a second
    hold on this side would delay an opening past the activity that caused it.
    """
    if before == rows.UNKNOWN or after == rows.UNKNOWN:
        return False
    if before is None or after is None:
        return False
    return before != after


class AmbientGateWindow:
    """The ambient-gate opening's suppression, which needs memory of the last.

    BRIEF 487 (3): the last opening's PRESSURE (`rows.AMBIENT_W`, halving
    every `rows.AMBIENT_QUIET_S`) against the row's want; alone, room talk
    waits the old five minutes and a roster key speaking about two. While it
    holds, the next `AMBIENT_SUPPRESS_N` are counted. Kept as an object
    rather than a pure function because this is the one clause with state, and
    the state is one stamp and one count -- held here so the scene task does not
    carry it and a test can drive it without a scene.
    """

    def __init__(self) -> None:
        self._last_opening_at: float | None = None
        self._suppressed_since: int = 0

    def pressure(self, now: float) -> float:
        """The last opening's pressure at `now` (monotonic), 0.0 with none."""
        from mind.common import pressure

        return pressure(self._last_opening_at, now=float(now), weight=rows.AMBIENT_W,
                        half_life=rows.AMBIENT_QUIET_S)

    def admit(self, now: float, *, want: float = rows.AMBIENT_WANT) -> bool:
        """True when this gate row is an opening. `now` is monotonic seconds."""
        if self.pressure(now) > float(want):
            if self._suppressed_since < rows.AMBIENT_SUPPRESS_N:
                self._suppressed_since += 1
            return False
        self._last_opening_at = now
        self._suppressed_since = 0
        return True

    def describe(self) -> dict[str, Any]:
        return {"last_opening_at": self._last_opening_at,
                "suppressed_since": self._suppressed_since}


# ------------------------------------------------------------- the rows
#
# Pure builders, so `tests/rules/test_row_keys.py`'s round trip asserts the key
# sets against the real writer rather than against a hand-written dict.


def scene_person(
    *, who: str, identity: str, since_s: float | None,
    bearing_deg: float | None, attentive: bool,
    attentive_since_s: float | None, absence_before_s: float | None,
) -> dict[str, Any]:
    """One person in the scene. `identity` is the CLASS, never the name.

    `who` is the roster key as `room_now` already carries it, so for a named
    person it is `id:<name>` -- the one place a name appears, and it is not new
    information: the roster has it and the console renders it. The design's rule
    is that `social` rows carry no WORDS, which a roster key is not.
    """
    if identity not in rows.IDENTITY_CLASSES:
        raise ValueError(f"identity {identity!r} not in {rows.IDENTITY_CLASSES}")
    return {
        "who": who,
        "identity": identity,
        "since": None if since_s is None else round(since_s, 3),
        "bearing_deg": None if bearing_deg is None else round(bearing_deg, 1),
        "attentive": bool(attentive),
        "attentive_since": (None if attentive_since_s is None
                            else round(attentive_since_s, 3)),
        #: `None` means "we have no before", not "zero seconds away". A person
        #: whose absence is unknown reads `null`, never 0 -- the brief's own
        #: rule for `away_s` on the wake row, applied here.
        "absence_before_s": (None if absence_before_s is None
                             else round(absence_before_s, 3)),
    }


def scene_row(
    *, people: list[dict[str, Any]], conversation: dict[str, Any],
    ts: str, activity: Any = rows.UNKNOWN, interruptible: Any = rows.UNKNOWN,
) -> dict[str, Any]:
    """The `state.social.scene` payload.

    `activity` and `interruptible` were PRESENT AND UNKNOWN from B1 until task
    132 put them on the gist's fold; B1.1 fills them from it. They stayed present
    in the meantime because a field that appears later is a parser surprise and a
    reader cannot tell "not computed yet" from "not carried" -- the `kind`-field
    rule from task 35 Part H.

    BOTH DEFAULT TO `unknown` AND BOTH ARE PASSED THROUGH UNTYPED. The scene is
    not the place that decides what either value MEANS: perception owns the
    enum's vocabulary and the confirm, and if brief 132's open question turns
    `interruptible` from a number into a three-level word, this row carries the
    word and nothing here changes. A reader that needs the vocabulary reads
    perception's constants, which both boxes now share.
    """
    return {
        "event": rows.SCENE_STATE,
        "ts": ts,
        "people": people,
        "conversation": conversation,
        rows.SCENE_ACTIVITY: activity,
        rows.SCENE_INTERRUPTIBLE: interruptible,
    }


def conversation_block(
    *, runs_in_flight: int, speaking: bool, onset_busy: bool,
    since_last_turn_end_s: float | None, muted: bool | None,
    onset_overheard: bool = False,
) -> dict[str, Any]:
    """The conversation half, with the READINGS beside the verdict.

    BRIEF 387: `onset_overheard` is the onset's own ruling
    (`speech_onset.OnsetWriter.note_overheard`): the speech under way was
    classified overheard. It changes nothing here -- `state`, `ended` and
    `onset_busy` read the room as before -- and is carried so the readers of
    "his turn" (`moment.his_turn_live`, `moment.his_speech_live`) can refuse an
    onset that is not his.

    `ended` is the conjunction; the four readings it is built from stay on the
    row so a reader can see WHY it is what it is without re-deriving it from
    four sources, one of which is a different process. That is the
    "a row that reports a mode is not evidence the mode took effect" rule used
    forwards: the row carries the quantities, not only the label.

    `muted` is `muted_from_row`'s answer and may be `None` -- the mute row's
    json is a bare scalar and an unreadable row is not "unmuted" (task 112 B.5).
    """
    ended = conversation_ended(
        runs_in_flight=runs_in_flight, speaking=speaking, onset_busy=onset_busy,
        since_last_turn_end_s=since_last_turn_end_s)
    if speaking:
        state = rows.CONVERSATION_SPEAKING
    elif runs_in_flight > 0 or onset_busy:
        state = rows.CONVERSATION_TO_ROBOT
    else:
        state = rows.CONVERSATION_IDLE
    return {
        "state": state,
        "ended": ended,
        "runs_in_flight": runs_in_flight,
        "speaking": bool(speaking),
        "onset_busy": bool(onset_busy),
        "onset_overheard": bool(onset_busy and onset_overheard),
        "since_last_turn_end_s": (None if since_last_turn_end_s is None
                                  else round(since_last_turn_end_s, 3)),
        "muted": muted,
    }


def in_conversation(store: Any) -> bool:
    """Is a conversation in progress, from the scene row the writer wrote.

    **TASK 167, AND IT IS THE READER FOR CALLERS WITH NO ROW IN HAND.**
    `MomentTask.tick` has asked this question since 156(b) and the emotion tap
    needs the same answer at the ONE `emotion_tap(` call in `app.py`, where it
    arrives as that call's `in_conversation=` argument --
    `tests/rules/test_emotion_tap_facing.py` pins that call and its argument
    by AST, so grep the call and not a line number. The tap is built once at
    boot and holds no scene row, which is what this helper is for.

    **THE EXPRESSION HAS TWO SPELLINGS ON PURPOSE; THE SET HAS ONE.**
    `MomentTask.tick` keeps its own inline `conversation.state in
    CONVERSATION_ACTIVE_STATES` because it already holds this tick's row:
    this helper's read would be a SECOND read of one row inside one tick
    and the two could disagree. The argument is the comment above `tick`'s
    own `in_conversation = (` read in `moment.py` -- that is where it lives
    and what to grep. What is spelled exactly once is the SET,
    `CONVERSATION_ACTIVE_STATES` in `rows.py`, and neither site re-types its
    members. An earlier version of this docstring claimed one reader for two
    consumers and argued against a second call site; the tree has always had
    two, for the reason above.

    **AN UNREADABLE OR ABSENT ROW IS NOT A CONVERSATION**, which is the
    permissive direction by Ryan's rule: a missing reading leaves an
    animation unbounded rather than flattening it, because he asked for the
    full ranges back. Never raises -- every caller is on a path the robot is
    already walking.
    """
    try:
        stored = store.get("state", rows.SCENE_STATE)
    except Exception:  # noqa: BLE001 - a reading never costs a frame or a tick
        log.warning("scene: the conversation reading failed", exc_info=True)
        return False
    payload = (stored or {}).get("json")
    if not isinstance(payload, dict):
        return False
    conversation = payload.get("conversation")
    if not isinstance(conversation, dict):
        return False
    return str(conversation.get("state") or "") in rows.CONVERSATION_ACTIVE_STATES


def opening_row(
    *, kind: str, strength: float, detector: str, window_s: float,
    who: str | None, ts: str,
) -> dict[str, Any]:
    """A `social.opening` ledger row: a moment the robot COULD have spoken.

    B1 writes these and nothing reads them -- the row is the measurement that
    decides whether the detector is worth acting on, and acting is C1's. **No
    words and no bearing**: `OPENING_KEYS` is asserted by the row-keys test,
    which is what stops a text field arriving later.
    """
    if kind not in rows.OPENING_KINDS:
        raise ValueError(f"kind {kind!r} not in {rows.OPENING_KINDS}")
    return {
        "event": rows.OPENING,
        "ts": ts,
        "kind": kind,
        #: 0..1, and it is the detector's own confidence, not a priority: C1
        #: decides what to do with it and B1 must not pre-empt that.
        "strength": round(max(0.0, min(1.0, float(strength))), 3),
        "detector": detector,
        "window_s": round(float(window_s), 3),
        "who": who,
    }


__all__ = [
    "SOCIAL_SCENE_ENV",
    "AmbientGateWindow",
    "conversation_block",
    "opening_row",
    "scene_person",
    "scene_row",
    "HOOK_NAME",
    "HOOK_TABLES",
    "SceneFeed",
    "attentive_opening",
    "conversation_ended",
    "speech_paused",
    "register",
]


# ------------------------------------------------------------- the scene task


#: BRIEF 490 (3): "not read yet" for `_since_last_turn_end`, apart from the
#: None a failed read answers.
_UNREAD: Any = object()


class SceneTask:
    """Drains the feed, computes the scene, writes it ON CHANGE.

    **Coalescing is here and not in the hook.** Perception writes `room_now`
    every tick; the scene changes far less often, so the drainer takes
    everything queued, keeps the last, and computes once. That is why the hook
    must not decide anything: it cannot know how many notifications are behind it.

    The readings are taken from the one implementation of each, never a second
    spelling:
      * runs in flight: `console/api._runs_in_flight`, the LATEST state per
        `run_id` -- `runs` holds one row per transition, so a row count reads
        every finished run as live (task 71). It is private to that module and
        imported anyway, because re-deriving the SQL here would be the second
        spelling the repo keeps paying for.
      * speaking: `speaking_state.writer().describe()["busy"]`.
      * onset: `speech_onset.writer().snapshot()["busy_effective"]` -- the
        EFFECTIVE flag, not `busy`, which is what the file says rather than what
        is true after the deadline (`speech_onset.py:398`).
      * the mute: `muted_from_row`, never `.get("muted")` -- the row's json is a
        bare scalar and `.get` read a muted mic as open for eight hours (112 B.5).
    """

    #: The window `_runs_in_flight` looks back over. Wide enough that a long
    #: turn is still in it, narrow enough that yesterday's rows are not.
    RUNS_WINDOW_S = 900

    def __init__(
        self, store: Any, feed: SceneFeed, *,
        clock: Callable[[], float] = time.monotonic,
        wall: Callable[[], float] = time.time,
        session_id: str = rows.SCENE_SESSION,
    ) -> None:
        self._store = store
        self._feed = feed
        self._clock = clock
        self._wall = wall
        #: THE CONVERSATION THIS SCENE IS ABOUT (task 220). A parameter and not
        #: a literal at the two call sites, so a test can drive the "another
        #: session is busy" case and the two clauses cannot drift apart.
        self._session_id = session_id
        self._last_row: dict[str, Any] | None = None
        self._ambient = AmbientGateWindow()
        #: Per-person attentive history, for the hold task 130 s1 earned: when
        #: the current attentive episode began, and when the person was last NOT
        #: attentive. Keyed by roster key.
        self._attentive_since: dict[str, float] = {}
        self._not_attentive_since: dict[str, float] = {}
        self._openings_written = 0
        self._scene_writes = 0
        self._coalesced = 0
        #: TASK 131 B1.1: the activity the last published scene carried, so a
        #: CHANGE can be seen. `unknown` until a fold has been read once, which
        #: is what makes the first reading not an opening.
        self._activity = rows.UNKNOWN
        #: BRIEF 452 (2): the room's events as the last `room_now` carried them
        #: (`ROOM_EVENTS`, perception's 60 s window), the newest `person.enter`
        #: stamp taken up per key, and the stamp of the last arrival opening
        #: written per key (`ARRIVAL_REGREET_S`). An enter stamped before this
        #: process began is the previous process's, so `_started_wall` bounds
        #: them: a restart writes no arrival the room did not cause.
        self._room_events: list[Any] = []
        self._enter_seen: dict[str, float] = {}
        self._arrived: dict[str, float] = {}
        self._started_wall = float(self._wall())
        #: BRIEF 455: the two ledger cursors, by ROW ID (`_answer_new_openings`'
        #: reason), each adopted at construction so a restart answers no row the
        #: last process saw: the gateway's gate rows (the ambient gate) and the
        #: moment's `social.focus` rows (the quiet edge). None until a read has
        #: succeeded once; the first successful read adopts and emits nothing.
        self._gate_seen: int | None = self._newest_id(self._gateway_source())
        self._focus_seen: int | None = self._newest_id(rows.SOURCE)
        #: BRIEF 455 (4): the people whose crossing into `silent` was taken,
        #: until a focus row says the band left it.
        self._quiet: set[str] = set()
        #: BRIEF 455 (2): armed when his turn is seen ending under
        #: `PAUSE_AFTER_SPEECH_S` ago, spent by the pause it makes. A turn this
        #: process never saw end (a restart hours after it) is never armed.
        self._pause_armed = False
        #: A RESTART IS A PUBLISH, and this task is restarted by one. Without
        #: the reload a fresh process reads a person who has been attentive for
        #: minutes as a new episode and writes an opening the room did not
        #: cause -- one per restart, and the unit is `Restart=on-failure`.
        self.loaded = self._load()

    def _load(self) -> bool:
        """Take up the scene the previous process left. Never raises.

        Two things come back: `_last_row`, so an unchanged scene is not
        rewritten by the restart alone, and each person's attentive episode,
        so a look in progress stays in progress.

        The ARMING stamp (`_not_attentive_since`) deliberately does NOT come
        back, so an episode that was already running cannot fire its opening
        again in the new process. The cost is a real opening lost when the
        restart lands inside the 5 s hold; a lost opening is silence, and a
        duplicate is the robot opening its mouth twice for one look.

        A row it cannot read leaves the task exactly as a cold start, because
        the reload is a convenience and never a dependency: the scene must
        still be computable after a shape change.
        """
        try:
            row = self._store.get("state", rows.SCENE_STATE)
        except Exception:  # noqa: BLE001 - a cold start is always available
            log.warning("scene: reload read failed", exc_info=True)
            return False
        payload = (row or {}).get("json")
        #: The whole key set, not a subset: a row from an older shape is
        #: refused rather than half-read, the `.get("muted")` lesson (112 B.5).
        if not isinstance(payload, dict) or set(payload) != rows.SCENE_KEYS:
            return False
        now = self._clock()
        #: THE GAP BETWEEN THE ROW AND NOW comes from the row's own wall stamp,
        #: because `_clock` is monotonic and a monotonic reading from a dead
        #: process means nothing here. Without it the episode's age is frozen at
        #: whatever it was when the row was last written, so a task that reloaded
        #: after a two-minute outage would report a look as two minutes younger
        #: than it is -- and "they just looked up" against "they have been
        #: watching a while" is the distinction the field exists for.
        stale = _age_s(payload.get("ts"), self._wall()) or 0.0
        for person in payload.get("people") or []:
            if not isinstance(person, dict):
                continue
            who = str(person.get("who") or "")
            held = person.get("attentive_since")
            if who and isinstance(held, (int, float)):
                self._attentive_since[who] = now - (float(held) + stale)
        #: B1.1: and the activity, or the first scene after a restart would read
        #: as a change from `unknown` and write an opening the room did not
        #: cause -- the same fault the attentive episode's reload fixed, in the
        #: field task 132 added.
        before = payload.get(rows.SCENE_ACTIVITY, rows.UNKNOWN)
        self._activity = rows.UNKNOWN if before is None else before
        self._last_row = payload
        return True

    # ---- the readings ---------------------------------------------------

    def _runs_in_flight(self) -> int:
        """Runs in flight IN THIS SCENE'S OWN SESSION.

        **TASK 220: THE SECOND SELF-FEED, through the other clause.** The
        count was over every session, so the inner life's own pass on
        `reachy-iv` made this clause non-zero, `ended` false while it ran and
        true again when it finished -- the false-to-true edge the faculty arms
        its next pass on. Filtering `_since_last_turn_end` alone would have
        left that running, with the quiet clause permanently satisfied (his
        last turn hours old) so the run count became the whole edge. Found by
        reading the clause the fix had NOT touched, after gx10-1's reading
        named the self-feed and said which clause produced the false half was
        unmeasured.
        """
        from ..console.api import _runs_in_flight
        try:
            return len(_runs_in_flight(self._store, self.RUNS_WINDOW_S,
                                       self._session_id))
        except Exception:  # noqa: BLE001 - a reading never costs the task
            log.warning("scene: runs-in-flight read failed", exc_info=True)
            return 0

    def _muted(self) -> bool | None:
        from ..body.mute import MUTE_STATE_KEY, MUTE_STATE_TABLE, muted_from_row
        try:
            return muted_from_row(self._store.get(MUTE_STATE_TABLE, MUTE_STATE_KEY))
        except Exception:  # noqa: BLE001
            log.warning("scene: mute read failed", exc_info=True)
            return None

    # ---- the scene ------------------------------------------------------

    def read(self) -> dict[str, Any]:
        """BRIEF 490 (3): every store read one tick makes, and nothing else.

        `run` takes this on a worker thread and hands the answer to `tick`, so
        the scans (`_rows_after`'s two ledger reads, the runs and last-turn
        reads) never hold the loop; everything that moves the task's own state
        stays in `tick`, on the loop. The reads are the ones `tick` would make
        inline and in its order, and the cursors are the ones it would use:
        only `tick` moves them, and it is not running while this is. Room-less
        is the room row alone, as `compute` reads nothing more before it
        returns None. The writes stay in `tick`; none of the reads below is of
        a row `tick` writes before it would have read it (the scene row and
        the openings are written after, and no `state` hook appends a ledger
        row).
        """
        from ..row_keys import ROOM_STATE_KEY

        got: dict[str, Any] = {"room": self._store.get("state", ROOM_STATE_KEY)}
        if not isinstance((got["room"] or {}).get("json"), dict):
            return got
        got["runs"] = self._runs_in_flight()
        got["last_turn"] = self._last_turn_rows()
        got["muted"] = self._muted()
        got["gate"] = self._rows_after(self._gateway_source(), self._gate_seen)
        got["focus"] = self._rows_after(rows.SOURCE, self._focus_seen)
        return got

    def compute(self, reads: dict[str, Any] | None = None) -> dict[str, Any] | None:
        """The scene as it is now, or None when there is no `room_now` to read.

        None is "we have never seen the room", which is NOT an empty room: an
        empty room renders a scene with no people, and the two are different
        facts (the brief's empty-store rule).

        `reads` is `read()`'s answer, taken off the loop; without one the reads
        are taken here, as before 490 (3).
        """
        from .. import speaking_state
        from ..row_keys import (
            ROOM_ROSTER,
            ROOM_STATE_KEY,
            ROSTER_ATTENTIVE,
            ROSTER_BEARING_DEG,
            ROSTER_IDENTITY,
            ROSTER_KEY,
            ROSTER_PID,
            ROSTER_PRESENT_S,
        )

        row = reads["room"] if reads is not None else self._store.get("state", ROOM_STATE_KEY)
        payload = (row or {}).get("json")
        if not isinstance(payload, dict):
            return None

        now = self._clock()
        people: list[dict[str, Any]] = []
        for entry in payload.get(ROOM_ROSTER) or []:
            if not isinstance(entry, dict):
                continue
            who = str(entry.get(ROSTER_KEY) or "")
            attentive = bool(entry.get(ROSTER_ATTENTIVE))
            if attentive:
                self._attentive_since.setdefault(who, now)
            else:
                self._not_attentive_since[who] = now
                self._attentive_since.pop(who, None)
            if entry.get(ROSTER_IDENTITY):
                identity = rows.IDENTITY_NAMED
            elif entry.get(ROSTER_PID):
                identity = rows.IDENTITY_ANON
            else:
                identity = rows.IDENTITY_STRANGER
            since = entry.get(ROSTER_PRESENT_S)
            began = self._attentive_since.get(who)
            people.append(scene_person(
                who=who, identity=identity,
                since_s=float(since) if isinstance(since, (int, float)) else None,
                bearing_deg=(entry.get(ROSTER_BEARING_DEG)
                             if isinstance(entry.get(ROSTER_BEARING_DEG), (int, float))
                             else None),
                attentive=attentive,
                attentive_since_s=None if began is None else now - began,
                #: `None` rather than 0: an absence we have not seen is unknown.
                absence_before_s=None,
            ))

        onset, overheard = self._onset_reading()
        conversation = conversation_block(
            runs_in_flight=(reads["runs"] if reads is not None
                            else self._runs_in_flight()),
            speaking=bool(speaking_state.writer().describe().get("busy")),
            onset_busy=onset,
            since_last_turn_end_s=self._since_last_turn_end(
                reads["last_turn"] if reads is not None else _UNREAD),
            muted=reads["muted"] if reads is not None else self._muted(),
            onset_overheard=overheard,
        )
        from ..row_keys import ROOM_EVENTS
        events = payload.get(ROOM_EVENTS)
        self._room_events = list(events) if isinstance(events, list) else []
        now_wall = self._wall()
        activity, interruptible = self._gist_reading(payload, now_wall)
        return scene_row(people=people, conversation=conversation,
                         ts=_iso(now_wall), activity=activity,
                         interruptible=interruptible)

    def _gist_reading(self, room: dict[str, Any], now_wall: float) -> tuple[Any, Any]:
        """`(activity, interruptible)` from `room_now.gist`, or `unknown` twice.

        TASK 131 B1.1. The fold's `activity` is perception's CONFIRMED enum (two
        consecutive gists agreeing, `gist.ActivityConfirm`), so nothing is held
        again here -- the hold the attentive opening needed exists because the
        raw flip had none, and this reading already has one.

        WITHHELD, as `unknown`, in four states a reader must not be able to
        confuse with a reading: no fold at all (perception withheld it, or the
        stage is not attached), a fold with no such key (a row written before
        task 132 -- every row in the store today), a fold whose `ts` cannot be
        read, and a fold older than `GIST_MAX_AGE_S`.

        THE AGE IS RE-DERIVED FROM THE FOLD'S OWN `ts` against this clock, not
        taken from its `age_s`, for `blocks.GIST_MAX_AGE_S`'s stated reason: the
        fold's `age_s` is perception's age at PUBLISH, and the row it sits on can
        be minutes older by the time this reads it. Same bound and same
        fail-closed direction as the Scene line, so the two cannot disagree about
        whether the gist is current.
        """
        from ..context.blocks import GIST_MAX_AGE_S, as_epoch
        from ..row_keys import GIST_ACTIVITY, GIST_INTERRUPTIBLE, ROOM_GIST
        fold = room.get(ROOM_GIST)
        if not isinstance(fold, dict):
            return rows.UNKNOWN, rows.UNKNOWN
        seen = as_epoch(fold.get("ts"))
        if seen is None or (now_wall - seen) > GIST_MAX_AGE_S:
            return rows.UNKNOWN, rows.UNKNOWN
        #: ONE GUARD, NOT TWO, and the audit is why. This read was
        #: `.get(key, UNKNOWN)` AND a `None` coalesce, which cover the same
        #: ground: `.get(key)` already returns `None` for an absent key, so the
        #: coalesce alone turns BOTH "no such key" (every row in the store
        #: before task 132) and an explicit null into `unknown`. With both in
        #: place neither could be shown to matter -- B1.1's mutation audit scored
        #: the default's removal as a HOLE, because the coalesce was quietly
        #: doing its work. Redundant guards do not make a property safer; they
        #: make it unmeasurable, so one guard stands and the audit can see it.
        #:
        #: `unknown` and never `None`, because two spellings for one state is the
        #: `.get("muted")` fault (112 B.5) in the shape it takes when a field is
        #: merely absent rather than a different type.
        activity = fold.get(GIST_ACTIVITY)
        interruptible = fold.get(GIST_INTERRUPTIBLE)
        return (rows.UNKNOWN if activity is None else activity,
                rows.UNKNOWN if interruptible is None else interruptible)

    def _onset_reading(self) -> tuple[bool, bool]:
        """`(busy, overheard)` off ONE snapshot of the onset writer."""
        from .. import speech_onset
        snap = speech_onset.writer().snapshot()
        #: `busy_effective`, not `busy`: the latter is what the FILE says and
        #: stays true past its deadline (`speech_onset.py:398`).
        busy = bool(snap.get("busy_effective"))
        #: BRIEF 387: the classifier's ruling on the onset under way.
        return busy, busy and bool(snap.get("overheard"))

    def _last_turn_rows(self) -> list[Any] | None:
        """`_since_last_turn_end`'s one read: his newest turn row, or None when
        the read failed (BRIEF 490 (3) split it out so `read` can take it)."""
        try:
            return self._store.query(
                "turns",
                where={"session_id": self._session_id,
                       "role": TURN_ROLE_HIS,
                       "source": list(HIS_TURN_SOURCES)},
                order="id desc", limit=1)
        except Exception:  # noqa: BLE001
            log.warning("scene: last-turn read failed", exc_info=True)
            return None

    def _since_last_turn_end(self, found: Any = _UNREAD) -> float | None:
        """Seconds since HIS last turn ended, or None when none is known.

        The mic path emits no end-of-turn event the brain can subscribe to, so
        the end of a turn is the `turns` row with `role="user"` (brief 131).
        `None` is "no turn has ended that we know of" and must not read as a long
        quiet -- see `conversation_ended`.

        **A CONVERSATION IS AN EXCHANGE WITH A PERSON, SO THE ROW IS HIS** (task
        220). `role='user'` is NOT "Ryan said this": migration 0020 gave the
        social layer `role='user'` rows with `source='social'` and task 163
        labelled the presence path and the proposer the same way, so until this
        filter landed EVERY autonomous utterance the robot made was, to this
        reader, a turn that had just ended -- `ended` went false at the robot's
        own row and true again `ENDED_QUIET_S` later, which is the false-to-true
        edge `mind_loop/inner_life.arm` fires on. Ryan got three "the
        conversation ended" reflections in a row on 2026-10-17 with nobody
        having spoken to the robot.

        `row_keys.HIS_TURN_SOURCES` is the owner this tree already names, and
        this was the THIRD reader of it never corrected: the inner life's own
        reading uses it (`inner_life.since_his_turn_s`) and 185 step 2 moved
        the residents' tail onto it. This one defines what a conversation IS
        for the whole social layer, which is why it mattered most and was
        missed longest.

        **AND THE SESSION, NOT ONLY THE SOURCE** (the amendment of 2026-10-17
        21:10Z, on gx10-1's live read of six passes in four hours). Three of
        the six were the inner life arming ITSELF: its own wake turn is a
        `role='user'` row in `reachy-iv` with `source IS NULL`, and NULL is
        every unlabelled internal path AND a person on a channel we do not
        recognise, so no source filter can refuse it. The session can: the
        scene models ONE conversation and it is `rows.SCENE_SESSION`.

        **ONE READ, NOT TWO.** `Store.query`'s `where` takes a list as `IN`
        (`store.py:361-363`), so the pair reaches SQL as `source IN (?,?)`
        beside the role and the newest matching row comes back in the same
        statement. The alternative -- a read per source and a max in Python --
        would be two statements answering one question, and the `IN` form is
        what `tools/quiet_gate.py` already uses for the same population.

        `found` is `_last_turn_rows()`' answer when it was read off the loop
        (BRIEF 490 (3)); `_UNREAD`, the default, reads it here.
        """
        if found is _UNREAD:
            found = self._last_turn_rows()
        if not found:
            return None
        #: BRIEF 632: his last turn's run, whose reply's end the pause reads.
        self._his_run = str((found[0] or {}).get("run_id") or "") or None
        ts = (found[0] or {}).get("ts")
        age = _age_s(ts, self._wall())
        return age

    # ---- the openings ---------------------------------------------------

    def _emit(self, row: dict[str, Any]) -> None:
        """Append one `social.opening`. Never raises into the task."""
        try:
            self._store.append("ledger", {"source": rows.SOURCE, "json": row},
                               writer=WRITER)
            self._openings_written += 1
        except Exception:  # noqa: BLE001 - an opening never costs the scene
            log.warning("scene: opening row failed", exc_info=True)

    def openings_for(self, scene: dict[str, Any],
                     reads: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        """The openings this scene implies, as rows, without writing them.

        Separate from `_emit` so a test can read the decision without a store,
        and so the ONE place that decides is not also the place that writes.
        """
        out: list[dict[str, Any]] = []
        now = self._clock()
        ts = scene["ts"]
        for person in scene["people"]:
            who = person["who"]
            held = person["attentive_since"]
            if held is None:
                continue
            away = self._not_attentive_since.get(who)
            away_before = None if away is None else now - away
            #: **CORRECTED 2026-10-03 (133 A.2, results 130 s5.7): the ~100 is the
            #: RE-ADMISSION LOOP'S figure, not attention's.** Three samples, gx10-1's:
            #: a1a2 101 enters / 211 flips in 2 h (2.09 per enter), a quiet present hour
            #: 6 / 15 (2.50), a second present hour 62 / 117 (1.89). Per HOUR spans 15
            #: to 117 and tracks the enter rate (6 to 62 an hour); per ENTER spans only
            #: 1.89 to 2.50, so per-enter is the quantity that survives and an hourly
            #: rate is not a design constant. **The reasoning below holds whatever the
            #: rate is**: the rule is to read the opening ROW and never the raw flip,
            #: which is true at 117 an hour and at 15.
            #: The hold task 130 s1 earned: ~100 raw flips an hour at p25 dwell
            #: 6.6 s, so the pair of thresholds is what makes this rare.
            if attentive_opening(away_before_s=away_before, held_s=held):
                out.append(opening_row(
                    kind=rows.OPENING_ATTENTIVE,
                    strength=min(1.0, held / rows.ATTENTIVE_HELD_S / 2.0),
                    detector="attentive_hold", window_s=rows.ATTENTIVE_HELD_S,
                    who=who, ts=ts))
                #: Armed once per episode: the stamp moves forward so the next
                #: tick does not re-fire the same look. Without this a held look
                #: writes an opening every tick for as long as it is held.
                self._not_attentive_since.pop(who, None)

        # ---- B1.1: the activity change ----------------------------------
        # LAST, and after the attentive loop, so one tick can carry both: a
        # person looking up AND their activity finishing are two openings, not a
        # choice between them. The comparison is against the activity the last
        # PUBLISHED scene carried, which is what a restart takes up.
        after = scene[rows.SCENE_ACTIVITY]
        if activity_change_opening(before=self._activity, after=after):
            out.append(opening_row(
                kind=rows.OPENING_ACTIVITY_CHANGE,
                #: A confirmed change is the detector's only evidence and it has
                #: no magnitude, so the strength is flat rather than invented:
                #: perception already refused the unconfirmed ones.
                strength=1.0,
                detector="activity_confirmed_change",
                window_s=rows.ACTIVITY_CADENCE_S,
                #: NOBODY, because the enum is a property of the ROOM as the gist
                #: sees it, not of a person -- UNLESS the room holds exactly one
                #: person and that person is named (BRIEF 452): the SEV actor's
                #: own fail-closed rule (`perception/sev.py` `_actor`), so a name
                #: is never put on a crowd's change.
                who=_sole_named(scene["people"]), ts=ts))
        #: Moved whether or not it fired, so `unknown` -> a word is remembered
        #: too: otherwise the first real reading after a stale patch would fire
        #: again on the next tick.
        self._activity = after
        out.extend(self.arrival_openings(ts))
        out.extend(self.pause_openings(scene))
        out.extend(self.row_openings(scene, reads))
        return out

    # ---- BRIEF 455: the pause, the ambient gate and the quiet edge -------

    @staticmethod
    def _gateway_source() -> str:
        from ..turn.gates import LEDGER_SOURCE
        return LEDGER_SOURCE

    def _newest_id(self, source: str) -> int | None:
        try:
            got = self._store.query("ledger", where={"source": source},
                                    order="id desc", limit=1)
        except Exception:  # noqa: BLE001 - adopted on the first good read
            log.warning("scene: %s cursor read failed", source, exc_info=True)
            return None
        return int(got[0].get("id") or 0) if got else 0

    def _rows_after(self, source: str, seen: int | None,
                    ) -> tuple[int | None, list[dict[str, Any]]]:
        """`(cursor, payloads)` of the `source` rows after `seen`, oldest first."""
        if seen is None:
            return self._newest_id(source), []
        try:
            got = self._store.query("ledger", where={"source": source,
                                                     "id": {">": seen}},
                                    order="id", limit=100)
        except Exception:  # noqa: BLE001 - a reading never costs the scene
            log.warning("scene: %s read failed", source, exc_info=True)
            return seen, []
        out = []
        for stored in got:
            row_id = stored.get("id")
            if isinstance(row_id, int):
                seen = max(seen, row_id)
            payload = stored.get("json")
            if isinstance(payload, dict):
                out.append(payload)
        return seen, out

    def pause_openings(self, scene: dict[str, Any]) -> list[dict[str, Any]]:
        """BRIEF 455 (2): `pause_after_speech`, one edge per turn of his.

        The edge is the first reading at or past `PAUSE_AFTER_SPEECH_S` since his
        turn ended with the robot not speaking, no onset and no run in flight --
        so the robot's own reply to the turn is not the pause, the quiet after it
        is. Armed by seeing the turn end under the window, spent by the pause.
        """
        conv = scene.get("conversation") or {}
        since = conv.get("since_last_turn_end_s")
        if not isinstance(since, (int, float)):
            return []
        #: BRIEF 632 (rider 2): THE PAUSE AFTER THE ROBOT'S OWN REPLY. Counted
        #: from the reply's speech end when that is later than his turn's end,
        #: so a reply longer than the window is not itself the pause: the quiet
        #: after it is. Only the reply to his last turn (its run), never a
        #: line of its own.
        reply_end = self._since_reply_end()
        if reply_end is not None and reply_end < since:
            since = reply_end
        if since < rows.PAUSE_AFTER_SPEECH_S:
            self._pause_armed = True
            return []
        if not self._pause_armed or not speech_paused(conv):
            return []
        self._pause_armed = False
        return [opening_row(
            kind=rows.OPENING_PAUSE_AFTER_SPEECH, strength=1.0,
            detector="turn_end_quiet", window_s=rows.PAUSE_AFTER_SPEECH_S,
            who=_sole_named(scene.get("people") or []), ts=scene["ts"])]

    def _since_reply_end(self) -> float | None:
        """BRIEF 632: seconds since the robot's reply to his last turn stopped
        being spoken (`speaking_state`'s falling edge for that run), or None."""
        try:
            from .. import speaking_state
            from ..row_keys import SPEAKING_BUSY, SPEAKING_RUN_ID, SPEAKING_WRITTEN_WALL

            last = speaking_state.writer().describe().get("last") or {}
            run = getattr(self, "_his_run", None)
            if not run or last.get(SPEAKING_BUSY) or str(last.get(SPEAKING_RUN_ID) or "") != run:
                return None
            at = last.get(SPEAKING_WRITTEN_WALL)
            if not isinstance(at, (int, float)):
                return None
            return max(0.0, self._wall() - float(at))
        except Exception:  # noqa: BLE001 - a reading never costs an opening
            log.debug("scene: the reply's end could not be read", exc_info=True)
            return None

    def row_openings(self, scene: dict[str, Any],
                     reads: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        """BRIEF 455 (1) and (4): the openings read off other writers' rows.

        Read on every tick, changed scene or not, as the arrival is: a gate row
        or a focus edge can land while the scene stands still. `reads` carries
        the two scans when `read()` took them off the loop (BRIEF 490 (3)).
        """
        ts = scene["ts"]
        out: list[dict[str, Any]] = []
        self._gate_seen, gates = (reads["gate"] if reads is not None else
                                  self._rows_after(self._gateway_source(),
                                                   self._gate_seen))
        for gate in gates:
            detector = _room_gate_detector(gate)
            if detector is None:
                continue
            who = _gate_who(gate)
            want = rows.AMBIENT_ID_WANT if who else rows.AMBIENT_WANT
            if not self._ambient.admit(self._clock(), want=want):
                continue
            out.append(opening_row(
                kind=rows.OPENING_AMBIENT_GATE, strength=1.0, detector=detector,
                window_s=rows.AMBIENT_QUIET_S, who=who, ts=ts))
        self._focus_seen, social = (reads["focus"] if reads is not None else
                                    self._rows_after(rows.SOURCE, self._focus_seen))
        conv = scene.get("conversation") or {}
        present = {p.get("who") for p in scene.get("people") or []
                   if isinstance(p, dict)}
        for focus in social:
            who = focus.get("who")
            if focus.get("event") != rows.FOCUS_ROW or not isinstance(who, str):
                continue
            if focus.get("band") != rows.FOCUS_BAND_SILENT:
                self._quiet.discard(who)
                continue
            if who in self._quiet or focus.get("from_band") == rows.FOCUS_BAND_SILENT:
                continue
            #: The crossing is taken whether or not it is an opening: the edge is
            #: the band's, and "not again until it leaves silent" holds either way.
            if len(self._quiet) > 256:
                self._quiet.clear()
            self._quiet.add(who)
            if who not in present or int(conv.get("runs_in_flight") or 0) > 0:
                continue
            out.append(opening_row(
                kind=rows.OPENING_QUIET_SETTLED, strength=1.0,
                detector="focus_band_silent", window_s=rows.FOCUS_FOLLOW_CROSS_S,
                who=who, ts=ts))
        return out

    def arrival_openings(self, ts: str) -> list[dict[str, Any]]:
        """BRIEF 452 (2): an `arrival` opening per `person.enter` the room carries.

        The enter is perception's CONFIRMED one (`people._enter`: stable, in view,
        and outside its own departure refractory), so no hold is added here; the
        re-greet window is perception's (`ARRIVAL_REGREET_S`), per key, against the
        last arrival opening this process wrote. Taken once per event: the room
        keeps an event in its window for 60 s and every tick re-reads it.
        """
        from ..context.blocks import as_epoch
        from ..row_keys import PERSON_ENTER

        out: list[dict[str, Any]] = []
        for event in self._room_events:
            if not isinstance(event, dict) or event.get("type") != PERSON_ENTER:
                continue
            key = event.get("key")
            at = as_epoch(event.get("at"))
            if not isinstance(key, str) or not key or at is None:
                continue
            if at < self._started_wall or at <= self._enter_seen.get(key, float("-inf")):
                continue
            self._enter_seen[key] = at
            last = self._arrived.get(key)
            if last is not None and at - last < rows.ARRIVAL_REGREET_S:
                continue
            self._arrived[key] = at
            out.append(opening_row(
                kind=rows.OPENING_ARRIVAL, strength=1.0, detector="person_enter",
                window_s=rows.ARRIVAL_REGREET_S, who=key, ts=ts))
        #: Bounded: a key whose last arrival is past the window needs no memory.
        horizon = float(self._wall()) - 2.0 * rows.ARRIVAL_REGREET_S
        for book in (self._enter_seen, self._arrived):
            for key in [k for k, v in book.items() if v < horizon]:
                book.pop(key, None)
        return out

    # ---- the loop -------------------------------------------------------

    async def run(self) -> None:
        """Drain, coalesce, compute, write on change. Cancelled at teardown."""
        while True:
            await self._feed.queue.get()
            #: COALESCE: perception writes every tick and the scene moves far
            #: less often, so take everything already queued and compute once.
            while True:
                try:
                    self._feed.queue.get_nowait()
                except asyncio.QueueEmpty:
                    break
                self._coalesced += 1
            try:
                #: BRIEF 490 (3): the tick's reads on a worker thread (the
                #: live loop watch caught `_rows_after` at 210-217 ms once a
                #: minute); the computation and the writes on the loop.
                reads = await asyncio.to_thread(self.read)
                #: BRIEF 798b (3): and the tick itself, its `state.scene` write
                #: and its openings, on the store's writer in their order
                #: (`tick`'s write held his turn 44 times). This task is the
                #: tick's one caller, so its state moves on one thread a tick.
                await written_off_the_loop(self.tick, reads)
            except Exception:  # noqa: BLE001 - the task outlives one bad tick
                log.warning("scene: tick failed", exc_info=True)

    def tick(self, reads: dict[str, Any] | None = None) -> dict[str, Any] | None:
        """One computation. Returns the row when it CHANGED, else None.

        The comparison ignores `ts`, because every `room_now` write moves it and
        a scene that wrote on every tick would be a row per tick -- which is the
        thing `state` rows exist not to be. `reads` is `read()`'s answer.
        """
        row = self.compute(reads)
        if row is None:
            return None
        if self._last_row is not None and _same_scene(self._last_row, row):
            #: BRIEF 452 (2): an enter can ride a `room_now` whose scene did not
            #: change (the roster carried the person before they `entered`), so
            #: the arrival is read on every tick, not only on a changed one.
            for opening in (self.arrival_openings(row["ts"])
                            + self.row_openings(row, reads)):
                self._emit(opening)
            return None
        self._last_row = row
        try:
            self._store.set("state", rows.SCENE_STATE, {"json": row}, writer=WRITER)
            self._scene_writes += 1
        except Exception:  # noqa: BLE001
            log.warning("scene: state write failed", exc_info=True)
            return None
        for opening in self.openings_for(row, reads):
            self._emit(opening)
        return row

    def describe(self) -> dict[str, Any]:
        return {"scene_writes": self._scene_writes,
                "openings": self._openings_written,
                "coalesced": self._coalesced,
                "ambient": self._ambient.describe(),
                "feed": self._feed.describe()}


#: **BRIEF 461: THE OVERHEARD CLASS.** Since 387 room talk not meant for the
#: robot is dropped by the ADDRESSING gate, not the floor: `addressing.
#: step_voice` returns `overhear=True` with exactly these two whys (closed and
#: unnamed; an opening aimed at nobody, 359), the gateway's verdict is
#: `addressing:<why>`, and the turn is stored as `turns.source='overheard'`.
#: The last `:ambient` row was written 2026-10-19, so 455's opening read only
#: the floor's drop and almost never fired.
OVERHEARD_GATES: frozenset[str] = frozenset(
    f"addressing:{why}" for why in (rows.ADDRESSING_WHY_OVERHEARD,
                                    rows.ADDRESSING_WHY_NO_WHO))
#: The opening row's `detector`, so a census can tell the two classes apart
#: under the one kind `ambient_gate`.
DETECTOR_GATE_AMBIENT = "gate_ambient"
DETECTOR_GATE_OVERHEARD = "gate_overheard"


def _room_gate_detector(gate: dict[str, Any]) -> str | None:
    """BRIEF 455 (1) and 461 (1): which room class a gateway row is, or None.

    The floor's AMBIENT drop (`...:ambient`: said to the room) and the
    addressing gate's overheard drop (`OVERHEARD_GATES`). Only a DROP is the
    room's: an admitted turn was the robot's to answer."""
    if gate.get("kind") != "gate":
        return None
    verdict = str(gate.get("gate") or "")
    if verdict.endswith(":ambient"):
        return DETECTOR_GATE_AMBIENT
    if gate.get("admit") is False and verdict.rpartition(" ")[2] in OVERHEARD_GATES:
        return DETECTOR_GATE_OVERHEARD
    return None


def _gate_who(gate: dict[str, Any]) -> str | None:
    """BRIEF 455 (1) and 461 (2): who spoke, when it is a roster key, else None
    -- the diarizer's `speaker_N` tag is not a person the head can find.

    The row's `speaker` is the one who spoke; `detail.addressing.who` is the
    conversation's person, None on an overheard drop (the state is CLOSED or
    aimed at nobody), so it is the fallback and not the source."""
    from ..row_keys import KEY_RUNG_PREFIXES

    detail = gate.get("detail")
    addressing = detail.get("addressing") if isinstance(detail, dict) else None
    for who in (gate.get("speaker"),
                addressing.get("who") if isinstance(addressing, dict) else None):
        if isinstance(who, str) and who.startswith(KEY_RUNG_PREFIXES):
            return who
    return None


def _sole_named(people: list[dict[str, Any]]) -> str | None:
    """BRIEF 452: the roster key of the room's ONE person when that person is
    named, else None -- the SEV actor's fail-closed rule, on the scene."""
    if len(people) != 1:
        return None
    person = people[0]
    if person.get("identity") != rows.IDENTITY_NAMED:
        return None
    who = person.get("who")
    return who if isinstance(who, str) and who else None


def _iso(epoch: float) -> str:
    return (_dt.datetime.fromtimestamp(epoch, _dt.UTC)
            .isoformat(timespec="milliseconds").replace("+00:00", "Z"))


def _age_s(ts: Any, now: float) -> float | None:
    """Seconds between an ISO stamp and `now`, or None when it cannot be read.

    Written to the precision the column carries and WITHOUT appending a `Z` to
    a cutoff: CLAUDE.md's three comparison traps are about the other direction,
    but the same lesson applies -- an unparseable stamp is None, never 0.
    """
    if not isinstance(ts, str) or not ts:
        return None
    try:
        when = _dt.datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        return None
    return max(0.0, now - when.timestamp())

def _same_scene(a: dict[str, Any], b: dict[str, Any]) -> bool:
    """Two scenes equal apart from their stamp.

    `attentive_since` and `since` move every tick by construction, so they are
    rounded to whole seconds for this comparison only -- otherwise the scene
    "changes" 8 times a second and the row becomes a log. The ROW keeps its
    precision; only the change test is coarse.
    """
    def shape(row: dict[str, Any]) -> Any:
        people = [
            {**p,
             "since": None if p["since"] is None else int(p["since"]),
             "attentive_since": (None if p["attentive_since"] is None
                                 else int(p["attentive_since"]))}
            for p in row["people"]
        ]
        conv = {**row["conversation"]}
        secs = conv.get("since_last_turn_end_s")
        conv["since_last_turn_end_s"] = None if secs is None else int(secs)
        return (people, conv, row["activity"], row["interruptible"])
    return shape(a) == shape(b)
