"""`GET /api/overview`: one composite poll for the Organism View's badges.

TASK 112 B.1. The console's map wants one number per domain at a glance, and
today that costs a page seven or eight separate calls. This is the one call.

**THE RULES THIS ROUTE IS BUILT UNDER, and each of them is load-bearing:**

* **Every field comes from a table or state key that EXISTS TODAY.** Nothing
  here asks a writer to start writing. A field whose writer does not exist is
  `null` and says why in `absent` -- never a zero, never an empty string, never
  a plausible-looking stand-in. A badge showing 0 because nobody writes the
  number is worse than a badge showing nothing, because 0 is a reading.
* **One query per table at most.** The `state` table's many keys arrive in a
  single `IN` read, not one read per key; `entities`, `runs` and `ledger` are
  one each. Four queries answered seven domains; BRIEF 649 SLICE 2 (the plan's
  7.1) added three tables, `turns`, `jobs` and `tool_calls`, one query each, so
  seven queries answer them now and no table is read twice.
* **Read-only, and it never blocks the turn path.** No write, not even a
  `source: console` row on the way out, and the caller holds a `Semaphore` that
  sheds with 503 rather than queueing behind the robot's own work.
* **No text of Ryan's, in any field.** Counts, stamps, labels, lengths and
  enumerated states only. `objects_n` is a count; the objects' names are not
  here. That is the task's hazard and it is why several obvious-looking fields
  below carry a length instead of a value.

**Ages, not timestamps, for the things a badge shows.** `room_age_s` rather
than `room_ts`: the page wants "how stale is this" and computing it client-side
would put the browser's clock in the answer. The raw stamp is on the domain's
own route for anyone who needs it.
"""

from __future__ import annotations

import datetime as _dt
import logging
from collections.abc import Mapping
from typing import Any

log = logging.getLogger(__name__)

#: The `state` keys this route reads, in ONE query. Adding a key here costs
#: nothing; adding a query does.
STATE_KEYS = (
    "room_now", "mute", "rest", "body_pose",
    #: TASK 228: THE ADDRESSING STATE, AND THIS LINE IS WHY IT IS READABLE AT
    #: ALL. This read is a key WHITELIST, so a row the brain writes is
    #: invisible to the whole console until its key is named here -- the fault
    #: this repo has recorded twice from the other side (a reader's whitelist
    #: dropping the field that answers the question). The state machine
    #: persists `social.addressing` on every gated voice turn; without this
    #: line the badge below would publish `null` with a reason that was false.
    "social.addressing",
    "mind.mood", "mind.drives", "mind.route", "mind.intent",
    #: BRIEF 705: the appraisal and the need lane, each read for its AGE as
    #: well as its value: a row older than its writer's period is STALE here.
    "mind.appraisal", "mind.need_lane",
    #: BRIEF 706: the rhythm's baseline, read for what it knows and how old.
    "mind.rhythm_baseline",
    "mind.preoccupation", "mind.rhythm_now", "mind.becoming",
    "mind.episodic", "mind.people", "mind.rest_beats",
    #: `mind.engagement` was here and is gone: nothing writes it, so it only
    #: ever widened this query's `where` for a row that cannot exist.
    #:
    #: BRIEF 649 SLICE 2, the plan's 7.1: the map's new figures, each from a
    #: row its writer was read for. Spelled here because this tuple is the
    #: query; `tests/contract/test_console_overview.py` holds every one equal
    #: to its writer's own constant, so a renamed key fails there and not as a
    #: figure that went quietly null. In the order they are spelled below:
    #: `brain/social/rows.py:SCENE_STATE`; `mind/agenda.py:STATE`;
    #: `brain/mind_loop/inner_life.py:STATE` (its `last_thought`);
    #: `brain/mind_loop/subconscious.py:STATE` (its `today` counts);
    #: `mind/music.py:MUSIC_STATE` (the scrobbler's `last_check`); and the four
    #: row-served kinds of thought of `domain_views.MIND_DOMAINS`, whose
    #: populations were figures a card fetched every two minutes.
    "social.scene", "mind.agenda", "mind.inner_life", "mind.subconscious",
    "mind.music",
    "mind.opinions", "mind.goals", "mind.belief", "mind.intentions",
    #: BRIEF 649 SLICE 6, the plan's 7.9: the rows behind the nine figures the
    #: new cards name, each its writer's own key (held equal by the same
    #: test). In the order they are spelled: `mind/soma.py:STATE`,
    #: `mind/taste.py:STATE`, `mind/interests.py:STATE`,
    #: `mind/rituals.py:STATE`, `brain/mind_loop/activities.py:STATE`,
    #: `mind/correspond.py:STATE` (`mind/predict.py:STATE` was here until
    #: brief 739 retired predict), and
    #: `mind/seen_activity.py`'s two (`LEDGER_STATE`, the nightly's, and
    #: `DAY_STATE`, the tick's: what it knows today is counted over both).
    #: `mind.loom` is not here: its realizations are one `state` row each
    #: under a key prefix, a second query, so its card feeds its figure.
    "mind.soma", "mind.taste", "mind.interests", "mind.rituals", "mind.activity",
    "mind.correspond", "mind.seen_activity", "mind.seen_activity_day",
)

#: BRIEF 649 SLICE 2: the row-served kinds of thought whose population is a map
#: figure, by the stage that draws it, as `(domain, field)`. `curiosity` and
#: `reverie` are NOT here and cannot be: their items are one `state` row each
#: under a key prefix (`domain_views.CURIOSITY_PREFIX`), and a prefix scan is a
#: second query on `state`, which this route does not make.
DOMAIN_COUNTS: dict[str, tuple[tuple[str, str], ...]] = {
    #: SLICE 6 adds `taste`, `interests` and `rituals`, row-served since the
    #: plan's 7.9 (`faculty_views.DOMAINS`).
    "feel": (("opinions", "opinions_n"), ("taste", "tastes_n"),
             ("interests", "interests_n")),
    "think": (("goals", "goals_n"), ("belief", "beliefs_n"),
              ("intentions", "intentions_n"), ("rituals", "rituals_n")),
}

#: The ledger SOURCE whose rows carry these events. `ledger`'s columns are
#: `id, ts, writer, source, json` -- there is NO `event` column, the event name
#: lives inside the json payload (`store.md:103`). So the one read filters on
#: `source`, which is a real column and therefore indexed, and the events are
#: picked out of the payload in Python. Filtering on a column that does not
#: exist raises `ColumnError`, which is how this was caught rather than
#: silently returning nothing.
LEDGER_SOURCE = "perception"
#: The event names inside that source's payloads that a badge reads.
#: TASK 112 B.5: `"describe"` IS NOT AN EVENT NAME. The only `describe` in the
#: perception tree is a METHOD on its stages -- 32 of them, in 21 files
#: (`grep -c '^    def describe(self)' perception/src/perception/*.py`,
#: measured 2026-10-26); `perception/src/perception/room.py`'s `RoomStage` and
#: `perception/src/perception/gaze.py`'s stages are three of them -- and
#: nothing writes a ledger row under that event -- so `describes_per_min` counted
#: a name that cannot occur and published 0.0 as a rate. SEV's describe writes
#: `sev_call` (results 106's per-describe row), which is already in this list, so
#: the rate reads THAT.
#: BRIEF 649 SLICE 2: `person.enter` and `person.leave` are perception's own
#: rows for an arrival and a departure (`perception/people.py`, the two
#: `Event(...)` it emits; `brain/row_keys.py:PERSON_ENTER`), under the same
#: source, so "when did somebody last come or go" costs no query.
LEDGER_EVENTS = ("gist_call", "sev_call", "sev_event", "camera_fault",
                 "person.enter", "person.leave")

#: How far back the rate fields look. A minute is too short to be stable and a
#: day is not "now"; five minutes is what the map's badge means by "lately".
RATE_WINDOW_S = 300.0

#: The ledger read's row cap. The window above at a generous 10 rows/s would be
#: 3,000; 4,000 leaves headroom and still bounds the read.
LEDGER_CAP = 4000
#: THE ORDER OF THE TWO READS THAT WERE SORTED ON THE LIVE STORE (brief 649,
#: measured on gx10-1's store 2026-11-26, sqlite 3.45.1, best of five). By `id`
#: the perception read could not use an index for its order: the
#: `(source, event, id)` index sorts by event first, so SQLite gathered every
#: perception row (2,680,517) into a temporary B-tree to take the newest 4,000,
#: 262 ms of a poll that runs every 5 s against the route's 50 ms. The store
#: stamps `ts` itself on every append (`Store.append`), so `ts` then `id` is
#: the same newest-first order, and `ledger_source_ts` serves it: 5 ms. The
#: conversation's turns are the same case on `turns_session_seq`: by `id`,
#: 43 ms sorting its 38,150 turns; by `turn_seq` (the engine's own order for a
#: session, `TurnEngine._max_turn_seq`) the index serves it, 0.1 ms, and the
#: newest 600 were the same rows in the same order. Held by
#: `test_no_overview_read_sorts_in_a_temporary_b_tree`.
LEDGER_ORDER = "ts desc, id desc"
TURN_ORDER = "turn_seq desc, id desc"
#: `entities` and `runs` caps. Both are counted, not listed.
ENTITY_CAP = 5000
RUN_CAP = 2000
#: BRIEF 649 SLICE 2, the three new reads' caps. `turns`: the newest rows of
#: the conversation's session, for when it last heard and last spoke and for
#: today's replies; a day past this many turns is a floor and says so
#: (`act.replies_capped`). `jobs`: the newest nightly stamps, about five nights
#: at the 22 faculties a night that `api.py`'s note on `STAMP_PREFIXES` counts;
#: only the newest night is read out of them. `tool_calls`: today's rows, which carry each
#: call's arguments and result, so the cap is small and the count past it is a
#: floor that says so (`act.tool_calls_capped`).
TURN_CAP = 600
#: BRIEF 649 SLICE 6: the most `mind.seen_activity` activities the poll's
#: `world.seen_phrases_n` counts (`overview`'s note at the read).
SEEN_PHRASES_CAP = 5000
JOB_CAP = 120
TOOL_CAP = 200

#: `turns.source` values that are a line the robot HEARD: one it took as a turn
#: and one it heard and left (`schema.sql`'s CHECK on `turns.source`;
#: `turn/engine.py:_turn_source`, `context/history.py:OVERHEARD_SOURCE`). `web`
#: is typed, not heard, and the robot's own paths are not a person at all.
HEARD_SOURCES = ("voice", "overheard")


def _rows(store: Any, table: str, failed: set[str], **kw: Any) -> list[dict[str, Any]]:
    """Rows, and `table` added to `failed` when the read did not happen.

    **THE FAILURE HAS TO BE DISTINGUISHABLE FROM AN EMPTY TABLE**, and the
    first version of this file got that wrong: it returned `[]` either way, so
    a count over an unreadable table published `0` -- a reading -- for
    "unknown". That is the exact failure `absent` exists to prevent, committed
    by the module that defines it. A store missing the table entirely (an old
    migration, a partial fixture) is not a robot with no objects in the room.
    """
    try:
        return list(store.query(table, **kw))
    except Exception:  # noqa: BLE001 - a badge shows what it can and says the rest
        failed.add(table)
        log.warning("console: %s could not be read for the overview", table,
                    exc_info=True)
        return []


def _epoch(value: Any) -> float | None:
    if isinstance(value, int | float):
        return float(value)
    if not isinstance(value, str) or not value:
        return None
    try:
        return _dt.datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def _age(ts: Any, now: float) -> float | None:
    """Seconds since `ts`, or None. Never negative: a stamp from the future is
    a clock fault, and 0 would hide it."""
    at = _epoch(ts)
    if at is None:
        return None
    return round(max(0.0, now - at), 1)


def _payload(row: Any) -> dict[str, Any]:
    """The row's json when it is a MAPPING, else `{}`.

    **AND `{}` IS A LIE FOR A SCALAR-VALUED KEY, WHICH IS HOW B.5's LIVE DEFECT
    WORKED.** `state.mute`'s json is the bare boolean (`body/mute.py`), so this
    returned `{}`, the reader asked it for `muted`, got None, and published
    `False` -- unmuted, while the microphone was muted -- with no `absent` reason
    either, because False is not None.

    So the coercion stays -- every other consumer here wants a mapping, and of
    the fifteen `STATE_KEYS` only `mute` is scalar (checked against the writers:
    `beeps`, `volume` and `session_id` are the store's other scalar keys and none
    is read here). A scalar key is read through its OWN writer's reader instead;
    `_muted_of` is that, and the next such key gets the same treatment rather
    than a `.get` on this `{}`.
    """
    body = (row or {}).get("json")
    return body if isinstance(body, dict) else {}



def _num(value: Any) -> float | None:
    return float(value) if isinstance(value, int | float) else None


def _preoccupation_badge(row: Any, now: float) -> dict[str, Any]:
    """How many concerns and how recently one moved. Never a length, never text.

    TASK 112 B.5 / D6. `mind/preoccupation.py` writes `concerns[]` of
    `{id, concern, beat_ids, strength, born, last}`; `concern` is Ryan's words.
    `last` is the newest touch on each, so the badge's age is the freshest of
    them -- which is the question "is there something on its mind right now".
    """
    concerns = row.get("concerns") if isinstance(row, dict) else None
    if not isinstance(concerns, list) or not concerns:
        return {"present": False, "n": 0, "age_s": None}
    stamps = [_epoch_of(c.get("last")) for c in concerns if isinstance(c, dict)]
    freshest = max((t for t in stamps if t is not None), default=None)
    return {
        "present": True,
        "n": len(concerns),
        "age_s": None if freshest is None else round(max(0.0, now - freshest), 3),
    }


def _epoch_of(value: Any) -> float | None:
    """A `last` stamp as an epoch. The writer stores a float; an ISO string is
    accepted because `_age` has always taken both and a badge is not the place
    to be strict about which the writer chose."""
    if isinstance(value, int | float) and not isinstance(value, bool):
        return float(value)
    if isinstance(value, str):
        try:
            return _dt.datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
        except ValueError:
            return None
    return None


def _muted_of(state_rows: Any) -> bool | None:
    """The mute, through `body/mute.py`'s own reader. See `act.muted`."""
    from ..body.mute import MUTE_STATE_KEY, muted_from_row

    for row in state_rows or ():
        if row.get("key") == MUTE_STATE_KEY:
            return muted_from_row(row)
    return None


# ==========================================================================
# BRIEF 649 SLICE 2 (the plan's 7.1): the map's new figures
# ==========================================================================
#
# Each helper below reads a row THIS ROUTE HAS ALREADY READ and answers through
# the writer's own reader or constant wherever one exists, imported where it is
# used as `_muted_of` does. None of them touches the store: the reads are the
# seven in `overview`, and a helper that fetched for itself would be the second
# query on a table this module exists not to make.


def _count(value: Any) -> int | None:
    """A whole count a writer stored, or None. A bool is not a count."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return int(value)


def _word(value: Any, limit: int = 64) -> str | None:
    """A short string a writer chose (a state, a cause, a roster key), or None.

    Bounded so that a field which is a label by its writer's own declaration
    cannot carry a sentence through this route if that writer ever changes.
    """
    return value if isinstance(value, str) and 0 < len(value) <= limit else None


class _Held:
    """The `state` rows this route read, as the store a mind reader asks.

    The mind's readers take a store and call `store.get("state", key)`
    (`mind.common.read_state`). Handing them this lets the WRITER'S OWN READER
    answer from the one `IN` read (`mind.music.playing` is the first) instead
    of this module holding a copy of its rule or paying a second query.
    """

    def __init__(self, state_rows: Any) -> None:
        self._rows = {row.get("key"): row for row in state_rows or ()}

    def get(self, table: str, key: str) -> Any:
        return self._rows.get(key) if table == "state" else None


def body_status(brain: Any) -> dict[str, Any]:
    """The body's last `status` frame as the brain holds it, for `overview`.

    IN MEMORY AND IN NO STORE ROW: `BodyTelemetry.note_status` "writes no row"
    (`body/telemetry.py`), which is why `act.robot_app` has been `null` since
    B.1 with "nothing in the store records" as its reason. The plan's 7.1 asks
    for the app's version and the age of its last status frame, so the route
    copies them here and hands them to the read. `motion_detail()` is the same
    reader `/api/health` uses for `body.motion_detail`.

    Always a dict: the reading, or `{"why": ...}` naming which of the three
    absences it is -- no telemetry on this brain, a read that raised, or no
    status frame since the brain started -- because they are different facts
    and the map's dash must say which.
    """
    telemetry = getattr(brain, "body_telemetry", None)
    if telemetry is None:
        return {"why": "this brain holds no body telemetry, so no status frame is kept"}
    try:
        detail = telemetry.motion_detail()
    except Exception:  # noqa: BLE001 - a badge shows what it can and says the rest
        log.warning("console: the body's status could not be read for the overview",
                    exc_info=True)
        return {"why": "the body's status frames could not be read"}
    if not isinstance(detail, Mapping):
        return {"why": "no status frame has reached this brain since it started"}
    speed = detail.get("head_speed")
    return {
        "app_version": detail.get("app_version"),
        "last_status_age_s": detail.get("last_status_age_s"),
        "head_speed": dict(speed) if isinstance(speed, Mapping) else None,
    }


def _music_playing(state_rows: Any) -> bool | None:
    """Is music playing, by the scrobbler's own reader. None: no row to ask.

    `mind.music.playing` is the one spelling of the rule (the newest check read
    `playing` and names a track); it is as fresh as the scrobbler's tick and no
    fresher, which its own docstring says. The track's title is not served.
    """
    from mind import music as _music

    held = _Held(state_rows)
    if held.get("state", _music.MUSIC_STATE) is None:
        return None
    return _music.playing(held) is not None


def _rest_deep(rest: Mapping[str, Any]) -> bool | None:
    """The rest gate's own `deep` (`RestScalar.deep`) on the row it stored.

    `sleep` is the gate's `sleep_depth` as `snapshot()` wrote it, already 0
    when it is not resting, and `deep` is that at or past `REST_DEEP_AT`: "the
    night's sleep", against a doze. None when the row carries no `sleep` (one
    written before brief 637), never False: False is a reading.
    """
    from ..turn.gates import REST_DEEP_AT

    sleep = rest.get("sleep")
    if isinstance(sleep, bool) or not isinstance(sleep, int | float):
        return None
    return float(sleep) >= REST_DEEP_AT


def _trend(mood: Mapping[str, Any], now: float) -> str | None:
    """Which way the mood is going, in the mind's own words (`mood.trend`).

    Through `mood.summary`, the console's own mood view and the one
    `/api/mind/affect` serves, so the map and the Affect page cannot disagree:
    it decays the fast layer to `now` on a copy and writes nothing. `""` is the
    mind's reading for "no trend" and is served as such; None is no mood row.
    """
    if not mood:
        return None
    from mind import mood as _mood

    try:
        return str(_mood.summary(mood, now)["trend"])
    except Exception:  # noqa: BLE001 - a badge shows what it can and says the rest
        log.warning("console: the mood's trend could not be read", exc_info=True)
        return None


def _population(name: str, state: Mapping[str, Any]) -> tuple[int | None, str]:
    """`(how many, why null)` for one row-served kind of thought.

    `domain_views.domain_population` is the count `/api/mind/domain/{name}`
    serves as `total`, on the row this route already read, so the map's figure
    and the domain's own page are one expression.
    """
    from . import domain_views

    spec = domain_views.MIND_DOMAINS[name]
    row = state.get(spec["key"]) or {}
    if not row:
        return None, f"state {spec['key']} has no row yet"
    holds = f"`{spec['items']}`" if spec["items"] else "its items"
    return (domain_views.domain_population(name, row),
            f"state {spec['key']} carries no {holds} list or dict")


def _agenda_badge(row: Mapping[str, Any], now: float) -> dict[str, Any] | None:
    """How many things it means to bring up, and how much it wants the first.

    `n` is `mind.agenda.count`, the number `/health.mind.agenda.items` reports;
    `superseded` is that reading's own second count (raw items kept and never
    raised). `want` is the top of `agenda.by_want`'s order -- an item's value
    times its cooling now -- over the items not superseded, or None when there
    is none. Counts and one number: an item's subject is a slug and its words
    are its faculty's, and neither is a badge. None: the row holds no `items`.
    """
    from mind import agenda as _agenda

    items = row.get("items")
    if not isinstance(items, list):
        return None
    want: float | None = None
    superseded = 0
    for item_row in items:
        if not isinstance(item_row, Mapping):
            continue
        if item_row.get(_agenda.SUPERSEDED_FIELD):
            superseded += 1
            continue
        try:
            item = _agenda.from_row(item_row)
            if item is None:
                continue
            got = float(item.value) * _agenda.cooling_factor(row, item_row, now=now)
        except Exception:  # noqa: BLE001 - an item the mind cannot price is skipped
            log.warning("console: an agenda item could not be priced", exc_info=True)
            continue
        want = got if want is None else max(want, got)
    return {"n": _agenda.count(row), "superseded": superseded,
            "want": None if want is None else round(want, 3)}


def _noticed(row: Mapping[str, Any]) -> tuple[int | None, str | None]:
    """`(how many it noticed, on which of its days)` from the faculty's row.

    `Subconscious.apply` keeps `today: {day, counts: {kind: n}}` on
    `state.mind.subconscious` and starts it afresh when its local day turns.
    The count leaves out the passes that noticed nothing (`KIND_NOTHING`), as
    the Noticed card does. THE DAY TRAVELS WITH THE COUNT because this route
    does not know the mind's time zone: a count from yesterday's row is then
    visibly yesterday's rather than served as today's.
    """
    from ..mind_loop.subconscious import KIND_NOTHING

    today = row.get("today")
    counts = today.get("counts") if isinstance(today, Mapping) else None
    if not isinstance(counts, Mapping):
        return None, None
    n = sum(int(v) for k, v in counts.items()
            if k != KIND_NOTHING and _count(v) is not None)
    return n, _word(today.get("day"), 10)


def _night_badge(jobs: list[dict[str, Any]], prefix: str) -> dict[str, Any] | None:
    """The newest night's steps: its date, how many, how many done or failed.

    A nightly step's completion is one `jobs` row keyed `nightly:<step>@<date>`
    (`mind.nightly.stamp_name`) whose `last_status` is one of `STATUS`'s six
    words. "Done" is the one word the resume guard accepts; "failed" is a step
    that ran and did not do its job, timed out, or was given up on. A deferred
    or skipped step is neither, and is the remainder of `steps`. None: no
    stamp among the rows read.
    """
    from mind import nightly as _nightly

    done = _nightly.STATUS[_nightly.DONE]
    failed = {_nightly.STATUS[name] for name in
              (_nightly.FAILED, _nightly.TIMEOUT, _nightly.ABANDONED)}
    nights: dict[str, list[Any]] = {}
    for row in jobs:
        key = str(row.get("key") or "")
        if not key.startswith(prefix) or "@" not in key:
            continue
        day = key.rsplit("@", 1)[-1]
        try:
            _dt.date.fromisoformat(day)
        except ValueError:
            continue
        nights.setdefault(day, []).append(row.get("last_status"))
    if not nights:
        return None
    day = max(nights)                                # ISO dates order as text
    states = nights[day]
    return {"date": day, "steps": len(states),
            "ok": sum(1 for s in states if s == done),
            "failed": sum(1 for s in states if s in failed)}


def overview(store: Any, *, now: float | None = None,
             conversation: str | None = None, inner: str | None = None,
             body: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """One key per domain, every field sourced or `null` with its reason.

    BRIEF 649 SLICE 2. `conversation` and `inner` are the two session names
    the console was mounted with (`ConsoleAPI.session_id` and
    `.proposer_session`, the mind's own config), handed in by the route and
    spelled nowhere in this module. With `conversation` named, every
    session-scoped field reads that session alone. A caller that names none
    (a test, a script) reads every session's rows, less the inner life's when
    that one is named; the route always names both. `body` is `body_status()`'s
    answer, the one reading here that is in no store row.
    """
    from mind import predict

    from . import faculty_views
    from .mind_views import NIGHTLY_PREFIX, reply_counts

    now = float(now if now is not None else _dt.datetime.now(_dt.UTC).timestamp())
    today = _dt.datetime.fromtimestamp(now, _dt.UTC).date().isoformat()
    absent: dict[str, str] = {}
    #: Tables whose read did not happen, so a count over them is `null` and
    #: never 0.
    failed: set[str] = set()

    # ---- the seven reads ------------------------------------------------
    state_rows = _rows(store, "state", failed, where={"key": list(STATE_KEYS)})
    state = {r.get("key"): _payload(r) for r in state_rows}
    entities = _rows(store, "entities", failed, limit=ENTITY_CAP)
    runs = _rows(store, "runs", failed, order="id desc", limit=RUN_CAP)
    ledger = _rows(store, "ledger", failed, where={"source": LEDGER_SOURCE},
                   order=LEDGER_ORDER, limit=LEDGER_CAP)
    #: BRIEF 649 SLICE 2, the three new ones. `turns` is scoped AT THE QUERY
    #: when the conversation is named, so the cap is that many of ITS turns and
    #: not that many of any session's (`mind_views.speech`'s own reason).
    #: `jobs` takes the nightly stamps by their key prefix, newest first.
    #: `tool_calls` takes today's rows by their stamp's date, the day
    #: `runs_today` below has always meant: UTC's.
    turns = _rows(store, "turns", failed,
                  where={"session_id": conversation} if conversation else None,
                  order=TURN_ORDER if conversation else "id desc", limit=TURN_CAP)
    jobs = _rows(store, "jobs", failed, where={"key": {"like": NIGHTLY_PREFIX + "%"}},
                 order="id desc", limit=JOB_CAP)
    tool_calls = _rows(store, "tool_calls", failed, where={"ts": {"like": today + "%"}},
                       order="id desc", limit=TOOL_CAP)
    for table in sorted(failed):
        absent[f"_table.{table}"] = (
            f"the `{table}` table could not be read, so every field derived "
            f"from it is null rather than zero")

    def _event(row: Mapping[str, Any]) -> str:
        body = row.get("json")
        return str(body.get("event") or "") if isinstance(body, Mapping) else ""

    def newest(event: str) -> dict[str, Any] | None:
        for row in ledger:                       # already newest-first
            if _event(row) == event:
                return row
        return None

    def rate_per_min(event: str) -> float | None:
        cutoff = now - RATE_WINDOW_S
        n = 0
        for row in ledger:
            at = _epoch(row.get("ts"))
            if at is None or at < cutoff:
                continue
            if _event(row) == event:
                n += 1
        return round(n / (RATE_WINDOW_S / 60.0), 2)

    def kind_n(kind: str) -> int | None:
        """How many entities of `kind` -- **a LOWER BOUND when the scan capped**.

        TASK 112 B.5. `entities` is read with `limit=ENTITY_CAP` and no `where`
        and no `order`, so on a table past that cap this counts an arbitrary
        5,000 rows and serves the answer as a count. `entities_capped` below
        says when that happened; without it the number is indistinguishable
        from a true one, and the live table has passed 5,000 before (results 36:
        64 `shelf` rows alone).

        `None`, not 0, when the table did not read. See `_rows`.
        """
        if "entities" in failed:
            return None
        #: BRIEF 826: a retired row (migration 0015: `merged_into` or
        #: `retired_reason` set) is not one of them -- a merged half is the
        #: survivor, an expired stranger is nobody -- so it is not counted.
        return sum(1 for e in entities if (e.get("kind") or "") == kind
                   and not str(e.get("merged_into") or "").strip()
                   and not str(e.get("retired_reason") or "").strip())

    #: True when the entity scan hit its cap, so every `kind_n` is a floor.
    entities_capped = "entities" not in failed and len(entities) >= ENTITY_CAP

    def put(domain: dict[str, Any], prefix: str, name: str, value: Any, why: str) -> None:
        """BRIEF 649 SLICE 2: one new field, or `null` WITH ITS REASON. The
        rule every field above obeys by hand, as one call, so a field added
        here cannot be null and unexplained."""
        domain[name] = value
        if value is None:
            absent[f"{prefix}.{name}"] = why

    def unread(table: str, otherwise: str) -> str:
        """Why a field over `table` is null: the table did not read, or `otherwise`."""
        return absent.get(f"_table.{table}", otherwise)

    def summed(summarise: Any, row: Any) -> dict[str, Any]:
        """BRIEF 649 SLICE 6: one of `faculty_views`' summaries of a row this
        read already holds, the one its domain page serves; `{}` where there
        is no row, or where the row would not summarise (a figure is null
        with its reason before the poll is an error)."""
        if not row:
            return {}
        try:
            return dict(summarise(store, row, now))
        except Exception:  # noqa: BLE001 - a badge shows what it can
            log.warning("console: a faculty's row could not be summarised", exc_info=True)
            return {}

    def ours(row: Mapping[str, Any]) -> bool:
        """Is this row on the conversation's session? (`overview`'s docstring.)"""
        session = row.get("session_id")
        if conversation:
            return session == conversation
        return not inner or session != inner

    # ---- world ----------------------------------------------------------
    room = state.get("room_now") or {}
    fault = newest("camera_fault")
    #: TASK 112 B.5: `camera_ok` IS WRITTEN, and the comment below said it was
    #: not. `perception/room.py:670` puts `"camera_ok": bool(slot.camera_ok)`
    #: into `room_now` on every tick, about every five seconds. So the
    #: derivation was a proxy for a value already on the row, and it could
    #: disagree with it: with no ledger rows at all it said "unknown", and a
    #: camera that failed without a `camera_fault` row read as well.
    #:
    #: The written field wins; the derivation stays ONLY as the answer when
    #: `room_now` has no row yet, and says which of the two it used.
    camera_ok = None
    camera_ok_from = None
    written = room.get("camera_ok")
    if isinstance(written, bool):
        camera_ok, camera_ok_from = written, "room_now"
    elif fault is not None:
        camera_ok = (_age(fault.get("ts"), now) or 0.0) > RATE_WINDOW_S
        camera_ok_from = "camera_fault age"
    elif ledger:
        camera_ok, camera_ok_from = True, "no camera_fault among the ledger rows"
    else:
        absent["world.camera_ok"] = (
            "state.room_now has no camera_ok and there are no ledger rows at "
            "all, so the absence of a camera_fault is not evidence the camera "
            "is well")

    gist = newest("gist_call")
    if gist is None:
        absent["world.gist_age_s"] = "no gist_call row in the ledger window"

    world = {
        "camera_ok": camera_ok,
        #: WHICH of the two answered, because they can disagree and a reader of
        #: the card needs to know it is looking at a written flag rather than an
        #: inference from the ledger's silence.
        "camera_ok_from": camera_ok_from,
        "room_age_s": _age(room.get("ts"), now),
        #: TASK 112 B.5, two faults in one expression. The `or` NULLED A
        #: LEGITIMATE ZERO -- an empty room is the commonest state there is, and
        #: `0 or None` is None, so "nobody is here" was served as "no writer
        #: tells me" with a reason that was false. And the fallback key was dead:
        #: `room.py:671` writes `people`, never `people_n`. Read the field, and
        #: let 0 be 0.
        "n_present": _num(room.get("n_present")),
        "objects_n": kind_n("object"),
        #: True when the entity scan hit `ENTITY_CAP`, in which case EVERY
        #: entity-derived count on this page is a floor and not a count --
        #: `world.objects_n` here and `remember.people_n` below. One flag in
        #: one place, because two copies of it could disagree.
        "entities_capped": None if "entities" in failed else entities_capped,
        "gist_age_s": _age((gist or {}).get("ts"), now),
    }
    if world["room_age_s"] is None:
        absent["world.room_age_s"] = "state.room_now has no ts (or no row yet)"
    if world["n_present"] is None:
        absent["world.n_present"] = "state.room_now carries no n_present"
    if world["entities_capped"] is None:
        absent["world.entities_capped"] = absent["_table.entities"]
    if world["camera_ok_from"] is None:
        absent["world.camera_ok_from"] = absent.get(
            "world.camera_ok", "no source answered")
    if world["objects_n"] is None:
        absent["world.objects_n"] = absent["_table.entities"]

    #: BRIEF 649 SLICE 2. `people` and `unknowns` are the two counts the room
    #: writes beside `n_present` (`perception/room.py`: `people = len(names)`,
    #: `"unknowns": unknowns`), so "who is here" can say how many it can name.
    no_room = "state.room_now carries no such count (or has no row yet)"
    put(world, "world", "named_n", _count(room.get("people")), no_room)
    put(world, "world", "unnamed_n", _count(room.get("unknowns")), no_room)
    #: The newest arrival and departure AMONG THE ROWS THIS READ REACHED. A
    #: null is "none in the newest LEDGER_CAP perception rows", which is a
    #: window of rows and not of time, and is not "nobody ever came"; the
    #: reason says so.
    for field, event in (("arrived_age_s", "person.enter"), ("left_age_s", "person.leave")):
        put(world, "world", field, _age((newest(event) or {}).get("ts"), now),
            unread("ledger", f"no {event} row among the newest {LEDGER_CAP} "
                             "perception rows this read takes"))
    put(world, "world", "music_playing", _music_playing(state_rows),
        "state mind.music has no row yet: the scrobbler has not read the music "
        "service in this store")
    #: THE SOCIAL SCENE, as `brain/social/scene.py:scene_row` writes it ON
    #: CHANGE: who is attentive (a count of `people[].attentive`), what he is
    #: seen doing (perception's closed `gist.ACTIVITIES`, or `unknown`) and
    #: whether he can be interrupted, both passed through as the scene carries
    #: them. `scene_age_s` is when the scene last MOVED, which is the row's
    #: `ts` by the writer's own rule and is not how long ago it was looked at.
    scene = state.get("social.scene") or {}
    no_scene = ("state social.scene has no row yet: the social scene writes it "
                "on change, and nothing has since this store began (or the "
                "scene is switched off)")
    people = scene.get("people")
    put(world, "world", "attentive_n",
        sum(1 for p in people if isinstance(p, Mapping) and p.get("attentive") is True)
        if isinstance(people, list) else None,
        "state social.scene carries no `people` list" if scene else no_scene)
    put(world, "world", "scene_activity", _word(scene.get("activity")),
        "state social.scene carries no `activity` word" if scene else no_scene)
    can = scene.get("interruptible")
    put(world, "world", "interruptible",
        float(can) if isinstance(can, int | float) and not isinstance(can, bool) else _word(can),
        "state social.scene carries no `interruptible`" if scene else no_scene)
    put(world, "world", "scene_age_s", _age(scene.get("ts"), now),
        "state social.scene carries no `ts`" if scene else no_scene)
    #: BRIEF 649 SLICE 6: WHAT IT HAS SEEN HIM DOING, as how many phrases it
    #: knows him by today: the faculty's own table (`seen_activity.known`)
    #: over the nightly's ledger and the buckets of the tick's day row it has
    #: not folded, both read above by exact key.
    seen_rows = {"ledger": state.get("mind.seen_activity"),
                 "day": state.get("mind.seen_activity_day")}
    #: BOUNDED: the count walks the whole phrase table (0.30 ms over the live
    #: table's 344 activities, 2026-11-26), which only grows, on a poll that
    #: runs every 5 s. Past `SEEN_PHRASES_CAP` it is not counted here; the
    #: kind-of-thought page counts it on its own read.
    table = (seen_rows["ledger"] or {}).get("activities")
    too_many = isinstance(table, Mapping) and len(table) > SEEN_PHRASES_CAP
    put(world, "world", "seen_phrases_n",
        None if too_many else
        summed(lambda _s, rows, _n: {"n": faculty_views.phrases_known(**rows)},
               seen_rows if any(seen_rows.values()) else {}).get("n"),
        f"the phrase table holds more than {SEEN_PHRASES_CAP} activities, more "
        "than this 5 s poll counts; its page counts them" if too_many else
        "state mind.seen_activity and mind.seen_activity_day have no row yet: "
        "it has confirmed no sighting of what anyone is doing in this store")

    # ---- perceive -------------------------------------------------------
    sev = newest("sev_event") or newest("sev_call")
    if sev is None:
        absent["perceive.sev_last_s"] = "no sev_event or sev_call row in the window"
    perceive = {
        "faults": None if "ledger" in failed
        else sum(1 for r in ledger if _event(r) == "camera_fault"),
        "sev_last_s": _age((sev or {}).get("ts"), now),
        #: `sev_call` and not `describe`: see `LEDGER_EVENTS`. Named
        #: `describes_per_min` still, because that is what a describe IS to a
        #: reader of the card, and the event name is an implementation detail
        #: this comment pins.
        "describes_per_min": None if "ledger" in failed else rate_per_min("sev_call"),
    }

    # ---- the conversation's turns (BRIEF 649 SLICE 2) --------------------
    #: One read, four figures: when it last HEARD something (here), and under
    #: `act` when it last spoke, the newest turn of any kind, and today's
    #: replies heard out of attempted. `said` is newest first, as read.
    said = [t for t in turns if ours(t)]
    no_turn = unread("turns", f"no such turn among the newest {TURN_CAP} `turns` "
                              "rows of the conversation's session")
    heard = next((t for t in said if t.get("role") == "user"
                  and t.get("source") in HEARD_SOURCES), None)
    #: A line it took as a turn (`voice`) or heard and left (`overheard`): the
    #: map's "last heard". A typed message is not heard and is not counted.
    put(perceive, "perceive", "heard_age_s", _age((heard or {}).get("ts"), now), no_turn)
    #: BRIEF 649 SLICE 3: TODAY'S LINES, from the same read (no query added).
    #: `taken_today` is the lines it took as a turn (`source = voice`) and
    #: `overheard_today` the lines it heard and kept without answering
    #: (`overheard`, `RunEngine.overheard`); `heard_today` is the two together,
    #: the population `heard_age_s` is the newest of. Today is UTC's, as
    #: `runs_today`. A line it DROPPED and did not keep is a `turn_dropped`
    #: ledger row on the `gateway` source and has no `turns` row at all, so it
    #: is not here: `GET /api/ledger?source=gateway&event=turn_dropped&days=1`
    #: counts those. `heard_capped` says when today runs past the rows read,
    #: and the three counts are then floors (`act.replies_capped`'s rule).
    lines = dict.fromkeys(HEARD_SOURCES, 0)
    for turn in said:
        if (turn.get("role") == "user" and turn.get("source") in lines
                and str(turn.get("ts") or "")[:10] == today):
            lines[turn.get("source")] += 1
    lines_read = "turns" not in failed
    put(perceive, "perceive", "taken_today", lines["voice"] if lines_read else None, no_turn)
    put(perceive, "perceive", "overheard_today",
        lines["overheard"] if lines_read else None, no_turn)
    put(perceive, "perceive", "heard_today",
        sum(lines.values()) if lines_read else None, no_turn)
    put(perceive, "perceive", "heard_capped",
        (len(turns) >= TURN_CAP and str(turns[-1].get("ts") or "")[:10] == today)
        if lines_read else None, no_turn)

    # ---- feel -----------------------------------------------------------
    mood = state.get("mind.mood") or {}
    drives = state.get("mind.drives") or {}
    rest = state.get("rest") or {}
    feel = {
        "valence": _num(mood.get("valence")),
        "arousal": _num(mood.get("arousal")),
        #: A label, not prose. TASK 112 B.5: `mood.get("emotion")` is a key no
        #: writer emits -- `mind/mood.py:587,1227` writes `suggested_emotion`
        #: (rule 35), so this was null for ever.
        "emotion": (mood.get("suggested_emotion")
                    if isinstance(mood.get("suggested_emotion"), str) and
                    mood.get("suggested_emotion") else None),
        #: The drive NAMES and their levels; no free text.
        #: TASK 112 B.5. **THIS PUBLISHED `{"ts": <epoch>}`** and nothing else.
        #: The row is `{"ts": now, "levels": {...}, "chronic": {...}}`
        #: (`mind_loop/residents.py:583`), so a comprehension over the TOP level
        #: keeps the only scalar there -- the timestamp -- and served it as the
        #: robot's drives. `residents.need_lane` reads `.get("levels")` at :555,
        #: which is the writer's own sibling reader and was the check.
        "drives": {k: _num(v) for k, v in (drives.get("levels") or {}).items()
                   if isinstance(v, int | float)}
        or None,
        #: TASK 112 B.5: `rest.get("state")` is a key no writer emits. The rest
        #: gate is "the sole writer of state.rest" and its snapshot is
        #: `{"resting": bool, "depth": float, ...}` (`turn/gates.py:811-812`), so
        #: this asked a bool-and-float row for a string.
        "resting": rest.get("resting") if isinstance(rest.get("resting"), bool) else None,
        "rest_depth": _num(rest.get("depth")),
    }
    for name in ("valence", "arousal", "emotion", "resting", "rest_depth"):
        if feel[name] is None:
            absent[f"feel.{name}"] = (
                "state rest has no row yet" if name.startswith("rest")
                else "state mind.mood has no such field yet")
    if feel["drives"] is None:
        absent["feel.drives"] = "state mind.drives carries no `levels`"

    #: BRIEF 649 SLICE 2: the rest of the row the rest gate writes
    #: (`turn/gates.py:RestScalar.snapshot`), which this route has read since
    #: B.5 and served two fields of. `need` is the sleep need (brief 637),
    #: `sleep` how far under the resting line it is (0 when it is not resting),
    #: `cause` what caused the last flip of `resting` (the gate's own words:
    #: `decay`, `rested`, a wake's reason, `self-doze:<variant>`; null before
    #: the first flip the row has seen). `rest_deep` is the gate's `deep`, so
    #: a page can tell a doze from the night's sleep without a threshold of
    #: its own.
    no_rest = "state rest has no row yet"
    put(feel, "feel", "rest_need", _num(rest.get("need")),
        "state rest carries no `need` (a row from before brief 637)" if rest else no_rest)
    put(feel, "feel", "rest_sleep", _num(rest.get("sleep")),
        "state rest carries no `sleep` (a row from before brief 637)" if rest else no_rest)
    put(feel, "feel", "rest_deep", _rest_deep(rest),
        "state rest carries no `sleep` (a row from before brief 637)" if rest else no_rest)
    put(feel, "feel", "rest_cause", _word(rest.get("cause")),
        "the row has seen no flip of `resting` yet, so it names no cause"
        if rest else no_rest)
    put(feel, "feel", "trend", _trend(mood, now),
        "the mood's trend could not be read off its row" if mood
        else "state mind.mood has no row yet")
    for domain_name, field in DOMAIN_COUNTS["feel"]:
        put(feel, "feel", field, *_population(domain_name, state))
    #: SLICE 6: HOW ITS BODY FEELS TO IT, as how many of its vitals are
    #: degraded out of how many it keeps (`faculty_views.soma_summary`, the
    #: count `/api/mind/domain/soma` serves on its card, off the same row).
    soma_row = state.get("mind.soma") or {}
    vitals = summed(faculty_views.soma_summary, soma_row)
    no_soma = ("state mind.soma has no row yet: the mind's soma tick has not "
               "run in this store")
    put(feel, "feel", "vitals_n", vitals.get("n") or None,
        "state mind.soma carries no `vitals`" if soma_row else no_soma)
    put(feel, "feel", "vitals_degraded_n",
        len(vitals.get("degraded") or ()) if vitals.get("n") else None,
        "state mind.soma carries no `vitals`" if soma_row else no_soma)

    #: BRIEF 705: THE SILENCE MADE LOUD. `state.mind.appraisal` was last
    #: written 2026-10-10 and read as the appraiser's word for seven weeks; the
    #: connection need read 0.0 for eleven weeks with nothing to say it had no
    #: input. Each row's age beside its writer's period (`freshness`), STALE
    #: past it; the need's level; and how many presence samples the drives row
    #: walked (`social_sources`, 0 is an empty read).
    from ..mind_loop import freshness

    appraisal = state.get("mind.appraisal") or {}
    need_row = state.get("mind.need_lane") or {}
    marked = freshness.staleness(appraisal.get("ts"), now=now,
                                 period_s=freshness.APPRAISAL_PERIOD_S)
    no_appraisal = ("state mind.appraisal has no row: the appraiser (`mind_appraise`) "
                    "has never written in this store")
    put(feel, "feel", "appraisal_age_s", marked["age_s"], no_appraisal)
    put(feel, "feel", "appraisal_stale", marked["stale"], no_appraisal)
    marked = freshness.staleness(need_row.get("ts"), now=now,
                                 period_s=freshness.NEED_LANE_PERIOD_S)
    no_need = ("state mind.need_lane has no row: the residents' tick has not "
               "elected a lane in this store")
    put(feel, "feel", "need_age_s", marked["age_s"], no_need)
    put(feel, "feel", "need_stale", marked["stale"], no_need)
    put(feel, "feel", "connection", _num((need_row.get("levels") or {}).get("connection")),
        "state mind.need_lane carries no `levels.connection`" if need_row else no_need)
    social = drives.get("social_sources")
    put(feel, "feel", "presence_samples_n",
        _count(social.get("samples")) if isinstance(social, Mapping) else None,
        "state mind.drives carries no `social_sources` (a row from before brief 705)"
        if drives else "state mind.drives has no row yet")

    #: BRIEF 706: THE RHYTHM'S AGE AND ITS SAMPLES. The baseline was written
    #: last on 2026-10-12 and read as his days for seven weeks. Its age is
    #: since the end of the newest day it folded, STALE past
    #: `freshness.RHYTHM_PERIOD_S`; how many days; and how many samples the
    #: newest day was folded from.
    rhythm_row = state.get("mind.rhythm_baseline")
    marks = freshness.rhythm_marks(rhythm_row, now=now)
    no_rhythm = ("state mind.rhythm_baseline has no row: the nightly `rhythm_fold` "
                 "has not written in this store") if not rhythm_row else (
                 "state mind.rhythm_baseline has folded no day yet (retired and "
                 "relearning, or no presence sample folded)")
    put(feel, "feel", "rhythm_days_n", marks["days_folded"] if rhythm_row else None, no_rhythm)
    put(feel, "feel", "rhythm_age_s", marks["age_s"], no_rhythm)
    put(feel, "feel", "rhythm_stale", marks["stale"], no_rhythm)
    put(feel, "feel", "rhythm_samples_n", _count(marks["samples"]),
        no_rhythm if not marks["days_folded"] else
        f"state mind.rhythm_baseline carries no `samples_by_day` for {marks['newest_day']} "
        "(folded before brief 706)")

    # ---- think ----------------------------------------------------------
    #: TASK 112 B.5. `mind.route` HAS a row and NOT a `route` field: its keys are
    #: `last_act_at`, `acts`, `last_feel_at`, `feels`, `notes`, `pressure`,
    #: `last_tick_at` and `intents` (`mind/route.py:582-591,685`). And
    #: `state.mind.intent` HAS NO WRITER AT ALL -- the only `mind.intent` in the
    #: tree is a gateway TAG (`mind_loop/residents.py:432`), which is a consumer
    #: label on a model call and not a row. Both fields are dropped; the route's
    #: last decision is served by `/api/mind/route` off the `route` LEDGER, which
    #: is where route 4 put `lane`, `tier` and `suggest`.
    preocc_route_note = (
        "no writer: state mind.route carries pressure and counters, not a "
        "`route` label, and state mind.intent is a gateway tag and not a row; "
        "the route's last decision is /api/mind/route's `lane`")
    preocc = state.get("mind.preoccupation") or {}
    rhythm = state.get("mind.rhythm_now") or {}
    think = {
        #: TASK 112 B.5 / D6. **THE SECOND READER OF ONE ROW, AND I FIXED ONLY
        #: THE FIRST.** Route 11 re-pointed the domain page at the writer's
        #: `concerns[]` and this call site went on reading `preocc["text"]` and
        #: `preocc.get("ts")`, neither of which `mind/preoccupation.py` writes --
        #: the row is `concerns[]` of `{id, concern, beat_ids, strength, born,
        #: last}`. So a live preoccupation read `present: False` here while the
        #: domain page listed it. One row, two readers, one fixed; found by
        #: gx10-1's tally and not by my own grep, which is the lesson.
        #:
        #: NO LENGTH AT ALL, and that is a tightening on the old comment. The
        #: badge used to carry the text blob's `chars`; a per-concern character
        #: count is CLOSER to content than that was, because `concern` is Ryan's
        #: words and a count of one of them is a fingerprint of a single
        #: sentence. The badge carries HOW MANY and HOW OLD, which is all it
        #: needs to say there is something to look at.
        "preoccupation": _preoccupation_badge(preocc, now),
        "rhythm_cell": rhythm.get("cell") if isinstance(rhythm.get("cell"), str) else None,
    }
    #: TASK 112 B.5: `route_last` and `intent_last` are GONE -- see the note
    #: above -- and the reason is served once rather than as two fields that can
    #: never fill.
    absent["think.route_last"] = preocc_route_note
    if think["rhythm_cell"] is None:
        absent["think.rhythm_cell"] = "state mind.rhythm_now has no `cell` yet"

    #: BRIEF 649 SLICE 2: the agenda (`_agenda_badge`).
    agenda_row = state.get("mind.agenda") or {}
    agenda = _agenda_badge(agenda_row, now) or {}
    no_agenda = ("state mind.agenda carries no `items` list" if agenda_row else
                 "state mind.agenda has no row yet: nothing has collected an "
                 "agenda item in this store (the collection may be switched off)")
    put(think, "think", "agenda_n", agenda.get("n"), no_agenda)
    put(think, "think", "agenda_superseded_n", agenda.get("superseded"), no_agenda)
    put(think, "think", "agenda_want", agenda.get("want"),
        "the agenda holds no item it could raise, so there is no strongest want"
        if agenda else no_agenda)
    #: ITS OWN THINKING, from two rows. The STATE row is the plan's:
    #: `mind.inner_life` keeps `last_thought` (`{text, at, trigger}`,
    #: `inner_life.note_thought`), written only by a pass that closed WITH a
    #: line -- so `thought_age_s` is its last thought, not its last pass, and
    #: the text is the robot's own words and is not a badge. The RUNS rows
    #: (below, with Act's) carry the newest pass itself and how it ended.
    from ..row_keys import MIND_INNER_LIFE_STATE_KEY, MIND_LAST_THOUGHT

    thought = (state.get(MIND_INNER_LIFE_STATE_KEY) or {}).get(MIND_LAST_THOUGHT)
    thought = thought if isinstance(thought, Mapping) else {}
    no_thought = ("state mind.inner_life carries no `last_thought`: no pass has "
                  "closed with a line (or the inner life is switched off)")
    put(think, "think", "thought_age_s", _age(thought.get("at"), now), no_thought)
    put(think, "think", "thought_trigger", _word(thought.get("trigger")), no_thought)
    noticed_n, noticed_day = _noticed(state.get("mind.subconscious") or {})
    no_noticed = ("state mind.subconscious carries no `today` counts: the "
                  "subconscious has made no pass in this store (or is switched off)")
    put(think, "think", "noticed_n", noticed_n, no_noticed)
    put(think, "think", "noticed_day", noticed_day, no_noticed)
    for domain_name, field in DOMAIN_COUNTS["think"]:
        put(think, "think", field, *_population(domain_name, state))
    #: SLICE 6, three more of the mind's own rows, each summarised by the
    #: function its domain page is (`faculty_views`): when a ritual was last
    #: GIVEN (a spoken line); what it is doing for itself and since when
    #: (`activity` is "" when the row says nothing is in force, which is a
    #: reading, and null only where no row has been written); and the
    #: forecasts it has open with the age of its newest surprise.
    ritual_row = state.get("mind.rituals") or {}
    put(think, "think", "ritual_given_age_s",
        summed(faculty_views.rituals_summary, ritual_row).get("last_honored_age_s"),
        "no ritual has been given yet: none carries a `last_honored`" if ritual_row
        else "state mind.rituals has no row yet")
    doing_row = state.get("mind.activity") or {}
    doing = summed(faculty_views.activity_summary, doing_row)
    no_doing = ("state mind.activity has no row yet: it has begun nothing of "
                "its own in this store (or its activities are switched off)")
    put(think, "think", "activity", (doing.get("activity") or "") if doing_row else None,
        no_doing)
    put(think, "think", "activity_age_s", doing.get("since_age_s"),
        "state mind.activity carries no `since_ts`" if doing_row else no_doing)
    #: BRIEF 739: predict is RETIRED. Its row stays, but forecasts left open
    #: on it are never scored now, so a count of them would read as live: the
    #: figure is null, with the retirement as its reason.
    retired = (f"predict was retired on {predict.RETIRED_ON} (brief 739): it makes "
               "no forecast; its row is read as it was left on its own page")
    put(think, "think", "forecasts_open_n", None, retired)
    put(think, "think", "surprise_age_s", None, retired)
    #: NO SOURCE THIS ROUTE CAN READ, and so `null` here for good. The
    #: questions it keeps for him are curiosity records whose way of being
    #: settled is to ask him: one `state` row each under `curiosity.<slug>`
    #: (`domain_views.CURIOSITY_PREFIX`), and counting them is a second query
    #: on `state`, which this route reads once by exact key. No single row
    #: holds the count. SLICE 4 (the plan's 7.10): `GET /api/mind/questions`
    #: counts them (`social_views.questions`, through brief 648's status
    #: index), and the map's figure is fed by that route's card.
    put(think, "think", "questions_n", None,
        "no row holds it: the questions kept for him are `curiosity.<slug>` "
        "state rows, one each, and this route reads `state` once by exact key; "
        "`GET /api/mind/questions` counts them (the plan's 7.10) and its card "
        "feeds the map's figure")
    #: THE NEWEST PASS, and how it ended: the newest `runs` row on the inner
    #: life's session. Served HERE and not under `act`, which is the fault this
    #: slice fixes (see `act.last_run_state`).
    a_pass = next((r for r in runs if inner and r.get("session_id") == inner), None)
    no_pass = unread("runs", (
        f"no run on the inner life's session among the newest {RUN_CAP} `runs` rows"
        if inner else
        "this read was named no inner-life session (a brain with no mind has "
        "none), so no run can be called a pass"))
    put(think, "think", "last_pass_state", _word((a_pass or {}).get("state")), no_pass)
    put(think, "think", "last_pass_age_s", _age((a_pass or {}).get("ts"), now), no_pass)

    # ---- act ------------------------------------------------------------
    #: BRIEF 649 SLICE 2, THE FAULT: `last_run_state` was `runs[0]`, the newest
    #: row of ANY session, so an errored pass of the robot's own thinking (a
    #: run on the inner life's session) turned the Act stage red, and so did a
    #: bench session's. It is the newest run OF THE CONVERSATION now; the
    #: newest pass is `think.last_pass_state` above.
    our_run = next((r for r in runs if ours(r)), None)
    act = {
        "runs_today": None if "runs" in failed
        else sum(1 for r in runs if str(r.get("ts") or "")[:10] == today),
        "last_run_state": (our_run.get("state") if our_run else None),
        #: TASK 112 B.5, AND THIS ONE WAS LIVE: it read
        #: `bool((state.get("mute") or {}).get("muted"))`, a key no writer has
        #: ever written, on a `_payload` that had already turned the bare
        #: boolean into `{}` -- so it published False while the microphone was
        #: muted, and published it confidently, since False is not None and no
        #: `absent` reason was recorded. `muted_from_row` is now the ONE
        #: spelling of this read, shared with `MuteSwitch.read`, which always
        #: had it right.
        "muted": _muted_of(state_rows),
        #: No writer: nothing in the store records whether the robot app is
        #: attached. `/api/health` knows the engines, not the app.
        "robot_app": None,
    }
    for name in ("faults", "describes_per_min"):
        if perceive[name] is None and "ledger" in failed:
            absent[f"perceive.{name}"] = absent["_table.ledger"]
    if act["runs_today"] is None:
        absent["act.runs_today"] = absent["_table.runs"]
    if act["last_run_state"] is None:
        absent["act.last_run_state"] = unread("runs", (
            f"no run of the conversation's session among the newest {RUN_CAP} "
            "`runs` rows: every one of them belongs to another session"
            if runs else "no runs rows yet"))
    if act["muted"] is None:
        #: Only ever "no row". A written `False` is now a value and not an
        #: absence, which is the distinction the old reader could not make.
        absent["act.muted"] = "state mute has no row yet"
    absent["act.robot_app"] = (
        "no writer: nothing in the store records the robot app's attachment; "
        "/api/health covers the engines, not the app")

    #: BRIEF 649 SLICE 2: THE HEAD, from the pose row this route has read and
    #: served nothing of (`body/telemetry.py:body_pose_row`). `who` is
    #: the roster key the head was last SENT to and `policy` the gaze policy's
    #: kind, both null when nothing is commanding it. The gap is where the
    #: daemon MEASURED the head against where it was sent, in degrees of yaw,
    #: left positive -- `measured_yaw_deg - yaw_deg`, the page's own
    #: subtraction -- and null on a frame with no measurement (a body older
    #: than 0.8.27). `pose_age_s` is how long ago the brain last received a
    #: pose at all, from `received_at`, which is this box's own clock.
    pose = state.get("body_pose") or {}
    no_pose = "state body_pose has no row yet: no pose frame has reached the brain"
    put(act, "act", "gaze_who", _word(pose.get("who")),
        "nothing is commanding the head: the pose row's `who` is null" if pose else no_pose)
    put(act, "act", "gaze_policy", _word(pose.get("policy")),
        "nothing is commanding the head: the pose row's `policy` is null"
        if pose else no_pose)
    sent, measured = _num(pose.get("yaw_deg")), _num(pose.get("measured_yaw_deg"))
    put(act, "act", "head_gap_deg",
        None if sent is None or measured is None else round(measured - sent, 1),
        "the pose row carries no measured head (a body older than 0.8.27, or a "
        "head it could not read)" if pose else no_pose)
    put(act, "act", "pose_age_s", _age(pose.get("received_at"), now),
        "the pose row carries no `received_at`" if pose else no_pose)

    #: THE BODY'S APP, from its status frames IN MEMORY (`body_status`): the
    #: one reading here that is in no store row, which is why `robot_app` above
    #: stays null with its reason and these two are new fields beside it.
    #: `head_*_ticks` are the head-speed budget's own two counters from the
    #: same frame, the denominator and what the limit held back, unprocessed.
    no_body = ("this read was handed no body status: it is held in memory from "
               "the body's status frames and is in no store row"
               if body is None else _word(body.get("why"), 200))
    frame = body if body is not None and no_body is None else {}
    put(act, "act", "body_app", _word(frame.get("app_version")),
        no_body or "the last status frame carried no app_version")
    put(act, "act", "body_status_age_s", _num(frame.get("last_status_age_s")),
        no_body or "the last status frame carries no age")
    speed = frame.get("head_speed") if isinstance(frame.get("head_speed"), Mapping) else {}
    no_speed = no_body or ("the body's status carries no head-speed budget, or not "
                           "this counter of it (`motion_detail.head_speed`)")
    put(act, "act", "head_moving_ticks", _count(speed.get("moving_ticks")), no_speed)
    put(act, "act", "head_clamped_ticks", _count(speed.get("clamped_ticks")), no_speed)

    #: SPEAKING, AND WHEN IT LAST DID. `speaking` is the scene's own reading
    #: (`social/scene.py:conversation_block`), as of the scene's last change.
    #: `spoke_age_s` is the newest reply of the conversation whose audio was
    #: heard at all, by the Speech page's own rule (`mind_views.reply_counts`);
    #: `last_turn_age_s` the newest turn of any kind. `replies_*` are today's
    #: (UTC, as `runs_today`) and are `/api/mind/speech`'s `attempted` and
    #: `heard` for the conversation, over the turns this read reached:
    #: `replies_capped` says when the day runs past that reach.
    talk = scene.get("conversation")
    put(act, "act", "speaking",
        talk.get("speaking") if isinstance(talk, Mapping)
        and isinstance(talk.get("speaking"), bool) else None,
        "state social.scene carries no `conversation.speaking`" if scene else no_scene)
    spoke = next((t for t in said if t.get("role") == "assistant"
                  and reply_counts(t.get("speech_outcome"))[1]), None)
    put(act, "act", "spoke_age_s", _age((spoke or {}).get("ts"), now), no_turn)
    put(act, "act", "last_turn_age_s", _age((said[0] if said else {}).get("ts"), now), no_turn)
    attempted = heard_n = 0
    for turn in said:
        if turn.get("role") == "assistant" and str(turn.get("ts") or "")[:10] == today:
            was_attempted, was_heard = reply_counts(turn.get("speech_outcome"))
            attempted += was_attempted
            heard_n += was_heard
    turns_read = "turns" not in failed
    put(act, "act", "replies_attempted", attempted if turns_read else None, no_turn)
    put(act, "act", "replies_heard", heard_n if turns_read else None, no_turn)
    put(act, "act", "replies_capped",
        (len(turns) >= TURN_CAP and str(turns[-1].get("ts") or "")[:10] == today)
        if turns_read else None, no_turn)

    #: TOOL CALLS TODAY (UTC), every session's: `tool_calls` has no session
    #: column, only a `run_id`. `tool_errors_today` counts the rows whose
    #: `error` is set. Past `TOOL_CAP` rows both are floors and
    #: `tool_calls_capped` says so.
    tools_read = "tool_calls" not in failed
    no_tools = unread("tool_calls", "the tool_calls table did not read")
    put(act, "act", "tool_calls_today", len(tool_calls) if tools_read else None, no_tools)
    put(act, "act", "tool_errors_today",
        sum(1 for c in tool_calls if c.get("error")) if tools_read else None, no_tools)
    put(act, "act", "tool_calls_capped",
        len(tool_calls) >= TOOL_CAP if tools_read else None, no_tools)

    # ---- remember -------------------------------------------------------
    becoming = state.get("mind.becoming") or {}
    episodic = state.get("mind.episodic") or {}
    people = state.get("mind.people") or {}
    remember = {
        "becoming_date": becoming.get("date")
        if isinstance(becoming.get("date"), str) else None,
        "episodes_n": _num(episodic.get("n"))
        or (len(episodic["episodes"]) if isinstance(episodic.get("episodes"), list) else None),
        #: `or kind_n("person")` is kept deliberately: `mind.people`'s own `n`
        #: is the gallery's count and the entity scan is the fallback, which is
        #: a different measurement of the same thing rather than a dead key.
        #: A legitimate 0 falling through to the scan's 0 is still 0.
        "people_n": _num(people.get("n")) or kind_n("person"),
        #: TASK 112 B.5: `things_n` IS GONE. It read
        #: `kind_n("thing") or kind_n("object")` and **there is no `thing`
        #: kind** -- the entities writer uses `object` and `person` -- so it
        #: published the object count under a second name, already served as
        #: `world.objects_n`. Two names for one number on one page is worse
        #: than one, because a reader who sees them differ learns nothing and a
        #: reader who sees them agree learns nothing either.
    }
    if remember["becoming_date"] is None:
        absent["remember.becoming_date"] = "state mind.becoming has no date yet"
    if remember["episodes_n"] is None:
        absent["remember.episodes_n"] = "state mind.episodic carries no count"
    for name in ("people_n",):
        if remember[name] is None:
            absent[f"remember.{name}"] = absent["_table.entities"]

    #: BRIEF 649 SLICE 2: LAST NIGHT'S STEPS, from the stamps that decide
    #: whether a step runs again (`_night_badge`). `night_date` is the night's
    #: TARGET date, the day it worked on, as the stamp's key carries it.
    night = _night_badge(jobs, NIGHTLY_PREFIX) or {}
    no_night = unread("jobs", f"no `{NIGHTLY_PREFIX}<step>@<date>` row in `jobs`: "
                              "no nightly step has been stamped in this store")
    for field, key in (("night_date", "date"), ("night_steps", "steps"),
                       ("night_ok", "ok"), ("night_failed", "failed")):
        put(remember, "remember", field, night.get(key), no_night)
    #: SLICE 6: THE NOTE THE NIGHT LEFT, and whether it still waits for him:
    #: `correspond`'s own shelf (`faculty_views.note_waits`), from the return
    #: its row already carries. `note_things` is how many things it reports.
    note = state.get("mind.correspond") or {}
    no_note = ("state mind.correspond has no row yet: no night has composed a "
               "note in this store")
    put(remember, "remember", "note_waiting", faculty_views.note_waits(note, now), no_note)
    put(remember, "remember", "note_things",
        note.get("things") if isinstance(note.get("things"), int) else None,
        "state mind.correspond carries no `things` count" if note else no_note)

    # ---- quiet ----------------------------------------------------------
    #: TASK 112 B.5. Both fields here were wrong, in the two different ways this
    #: surface gets things wrong, and only one of them was fixable.
    #:
    #: `engagement` HAS NO WRITER AT ALL -- checked against the writer's source
    #: and not a row census, since a young field reads 0 the same way. What
    #: exists is `FloorGate.engagement(ident, now)` (`turn/gates.py:943`), a live
    #: FLOAT per identity computed inside the floor gate and never persisted. So
    #: there is no row to re-point at and no `state` string anywhere: the field
    #: was wrong in key AND in shape. Kept as a permanent `None` with the reason
    #: naming what exists instead, which is `act.robot_app`'s precedent below --
    #: a card slot that says why it is empty beats a slot that quietly is.
    #:
    #: `rest_beats` HAS a writer and this read had the wrong key:
    #: `mind/residents.py:514` writes `{"resting", "ts", "at"}` under
    #: `mind.rest_beats` and no `beats` count exists. The honest field is
    #: whether he is resting, which is what the row is about.
    beats = state.get("mind.rest_beats") or {}
    resting = beats.get("resting")
    #: TASK 228: IS THE ROBOT BEING SPOKEN TO, AND WHAT DID IT MISS. The
    #: badge brief 228 step 1 asks for: the state, its person, and the
    #: overheard count since the last open. `addressing` is `null` only when
    #: the row has no writer yet (a brain that has not gated a voice turn
    #: since it started), which is a different silence from `closed` and gets
    #: its own `absent` reason below rather than reading as a state.
    addressing_row = state.get("social.addressing") or {}
    quiet = {
        "engagement": None,
        "resting": bool(resting) if isinstance(resting, bool) else None,
        #: BRIEF 649 SLICE 5, RENAMED FROM `resting_at`, which it never was:
        #: `mind/residents.py:rest_beats` rewrites its row on every run of its
        #: ten-second job, so `at` is when the job last LOOKED. The old name
        #: keeps an `absent` entry saying so. Since when is `now.since_ts` on
        #: `GET /api/body/rest` (`rest_views.rest`), the stamp of the
        #: `body.rest` row that first shows the state.
        "rest_looked_at": beats.get("at") if isinstance(beats.get("at"), str) else None,
        "muted": act["muted"],
        "addressing": (addressing_row.get("state")
                       if isinstance(addressing_row.get("state"), str) else None),
        "addressed_by": (addressing_row.get("who")
                         if isinstance(addressing_row.get("who"), str) else None),
        #: `_num` and not `or`, because 0 overheard is the commonest reading
        #: there is and `0 or None` is None -- the fault B.5 found in
        #: `world.n_present`, which published "no writer tells me" over an
        #: empty room.
        "overheard_since_open": _num(addressing_row.get("overheard")),
    }
    absent["quiet.engagement"] = (
        "no writer: engagement is a live float inside the floor gate's "
        "`FloorTracker.engagement` and is never written to a state row"
    )
    if quiet["addressing"] is None:
        #: ONE CAUSE, NAMED ON ALL THREE FIELDS, because the page's rule is
        #: that every null carries its reason and these three go null
        #: together: no row means no state, no person and no count, and a 0
        #: count here would be a reading nobody wrote.
        no_row = (
            "state social.addressing has no row yet: this brain has not gated "
            "a voice turn since it started, which is not the same as `closed`"
        )
        for field in ("addressing", "addressed_by", "overheard_since_open"):
            absent[f"quiet.{field}"] = no_row
    else:
        if quiet["addressed_by"] is None:
            absent["quiet.addressed_by"] = (
                "the conversation is closed, so there is no person it is with"
                if quiet["addressing"] == "closed"
                else "the state carries no person, which an open conversation should"
            )
        if quiet["overheard_since_open"] is None:
            absent["quiet.overheard_since_open"] = (
                "the row carries no readable `overheard` count"
            )
    if quiet["resting"] is None:
        absent["quiet.resting"] = "state mind.rest_beats has no row yet"
    absent["quiet.resting_at"] = (
        "renamed `quiet.rest_looked_at` (brief 649 slice 5): it is when the "
        "rest-beat job last looked, rewritten every ten seconds, and was never "
        "since when; since when is `now.since_ts` on GET /api/body/rest")
    if quiet["rest_looked_at"] is None:
        absent["quiet.rest_looked_at"] = (
            "state mind.rest_beats has no row yet"
            if quiet["resting"] is None
            else "state mind.rest_beats carries no `at` stamp"
        )
    if quiet["muted"] is None:
        #: The same value as `act.muted` and the same cause, named under BOTH
        #: keys: the rule is that every null says why where it appears, and a
        #: reader looking at `quiet` must not have to know it is a mirror.
        absent["quiet.muted"] = absent.get(
            "act.muted", "state mute has no row yet")

    return {
        "ts": _dt.datetime.fromtimestamp(now, _dt.UTC)
        .isoformat(timespec="milliseconds").replace("+00:00", "Z"),
        "world": world,
        "perceive": perceive,
        "feel": feel,
        "think": think,
        "act": act,
        "remember": remember,
        "quiet": quiet,
        #: Every `null` above appears here with the reason it is null. A reader
        #: never has to guess whether a field is 0, unwritten, or broken.
        "absent": absent,
        "window_s": RATE_WINDOW_S,
    }
