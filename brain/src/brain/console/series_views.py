"""`GET /api/series/{name}`: a bounded, whitelisted time series.

TASK 112 B.2. The Organism View's charts want a number over time. This is the
one route that serves them, and the whitelist is the point: an arbitrary
`?table=&column=` would be a query builder pointed at the robot's own store.

**THE UNIT IS IN EVERY POINT, never inferred from the name.** A reader must not
have to know that `first_sound` means milliseconds. Each point is
`{ts, v, unit}`, so a row copied out of its response still says what it is.
That costs bytes and the byte cap accounts for it; the alternative — a unit
named once at the top and lost the moment a point is passed to a chart
helper — is how a ratio ends up plotted as a percentage.

**THE FIRST-SOUND SERIES ARE SERVED BY ANCHOR AND NEVER POOLED.** Results 95:
the same field means different things on different rows — attach-anchored on a
reply row, speech_end-anchored where the key resolved — and the two differ by
~1.4 s. Pooling them would produce a chart whose line is a mixture of two
quantities, which is worse than either alone because it looks like one.
`first_sound.speech_end` and `first_sound.attach` are separate series and each
point carries its `anchor`.

**A TRUNCATED RESPONSE SAYS SO.** `truncated` is a field, not an absence. A
chart that silently ends at a cap is read as "nothing happened after this",
which is a fact the response never had.

**No text of Ryan's**, here as everywhere: numbers, stamps, units, labels.

BRIEF 649 SLICE 6 (the plan's 7.7) adds seven series: the three need levels,
the rest gate's depth and sleep need, and the replies attempted and heard a
day. Each is declared exactly as the eleven before it; two things are new and
both are spec keys rather than a second code path. A series over `turns` is
`scoped` to the conversation's session, which the route hands in (the Speech
page's own scope), and a series whose point is a DAY has a `fold` that turns
the scanned rows into one row a day, AFTER the scan has been measured, so
`scanned_rows`, `cap` and `truncated` still say what was read.

**THE HEAD GAP IS NOT A SERIES, BECAUSE NO ROW KEEPS IT.** The plan asked for
"sent against measured" over time. The measured head is on `state.body_pose`
alone, a row overwritten by every pose frame; the `body.pose` ledger row
(`body/telemetry.py`) is an EDGE row (moving or the target changed) and
carries the yaw the head was SENT to and no measurement. So there is one
value, the current one, and the Head and gaze card draws it.

**`since` IS VALIDATED** (slice 6). It was parsed and, when it would not
parse, dropped: a chart asked for "since last Tuesday" was served the whole
window and said nothing. `window_floor` refuses it as 400.
"""

from __future__ import annotations

import datetime as _dt
import json as _json
import logging
from collections.abc import Mapping
from typing import Any

from mind.drives import DRIVES

from ..row_keys import BODY_REST_EVENT, TURN_MARKS_EVENT
from ..turn.rows import COMMIT_TO_SUBMIT_EVENT
from .domain_views import scan_cap
from .errors import ConsoleError

log = logging.getLogger(__name__)

#: Rows returned, unless `?limit=` asks for fewer. A chart at 1,200 px cannot
#: show more points than it has pixels; 2,000 leaves room to downsample
#: client-side and bounds the read.
DEFAULT_LIMIT = 500
MAX_LIMIT = 2000

#: The response's own ceiling, checked as points are appended. A row is ~90 B
#: with its unit, so 2,000 rows is ~180 KB; 512 KB is generous for the biggest
#: series and still bounds what one poll can pull out of the store.
MAX_BYTES = 512 * 1024

#: How many source rows a series may scan to fill its window. A series whose
#: source is one row per turn needs far fewer than one per tick, so the scan is
#: capped per series below rather than globally.
DEFAULT_SCAN = 8000


def _iso(epoch_s: float) -> str:
    return (_dt.datetime.fromtimestamp(epoch_s, _dt.UTC)
            .isoformat(timespec="milliseconds").replace("+00:00", "Z"))


def _epoch(value: Any) -> float | None:
    if isinstance(value, int | float):
        return float(value)
    if not isinstance(value, str) or not value:
        return None
    try:
        return _dt.datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def _payload(row: Mapping[str, Any]) -> dict[str, Any]:
    body = row.get("json")
    return body if isinstance(body, dict) else {}


def _num(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    return float(value) if isinstance(value, int | float) else None


def window_floor(since: Any) -> float | None:
    """`?since=` as an epoch, `None` when it was not given. **400 when it is
    given and is not a time**: an unreadable window used to be no window, and
    the response then read as "everything since then"."""
    if since in (None, ""):
        return None
    floor = _epoch(since) if isinstance(since, str) else None
    if floor is None:
        raise ConsoleError(400, "since is not an ISO time",
                           {"since": str(since)[:64], "like": "2026-01-31T00:00:00Z"})
    return floor


# --------------------------------------------------------------- the series
#
# Each entry says where its rows come from, how to get one point out of a row,
# what the number IS, and how fast the rows arrive. The rate is not decoration:
# it is what tells a reader how far back `since` can reach before the cap
# truncates, and it is published in the contract beside the caps.


#: TASK 112 B.6. The `where` key that filters on the payload's event. It is a
#: store EXPRESSION column (`store._EXPR_COLUMNS`), not a real one -- `ledger` has
#: no `event` column and is not getting one -- and the store holds the literal
#: `json_extract(json, '$.event')` that migration 0016 indexes. Named here so a
#: reader of this file can see that the filter reaches SQL rather than Python.
EVENT_KEY = "event"


def _event_rows(store: Any, source: str, event: str, scan: int) -> list[dict[str, Any]]:
    """`scan` rows of ONE event on one source, newest first.

    **THE FILTER IS BEFORE THE CAP, WHICH IS THE WHOLE OF B.6.** A series used to
    take `scan` rows of a SOURCE and keep the ones whose event it wanted, and
    gx10-1 measured what that means: the `gateway` source holds 416,077
    `body.pose` rows against 10,237 `turn_marks`, so 94 percent of every scan was
    rows no series uses and the same cap returned 2 points or 65 depending on what
    the robot had been doing.

    Falls back to the source-only read when the store cannot take a raw
    predicate, so a store built before migration 0016 -- or any other
    implementation of `query` -- still answers. `scanned_span_h` on the response
    then says what window it managed, which is how a caller can tell.
    """
    try:
        return list(store.query(
            "ledger", where={"source": source, EVENT_KEY: event},
            order="id desc", limit=scan))
    except Exception:  # noqa: BLE001 - a chart shows what it can and says the rest
        log.debug("console: the event predicate was refused; falling back to "
                  "the source-only scan", exc_info=True)
        return list(store.query("ledger", where={"source": source},
                                order="id desc", limit=scan))


def _marks_rows(store: Any, scan: int) -> list[dict[str, Any]]:
    return _event_rows(store, "gateway", TURN_MARKS_EVENT, scan)


def _submit_rows(store: Any, scan: int) -> list[dict[str, Any]]:
    return _event_rows(store, "gateway", COMMIT_TO_SUBMIT_EVENT, scan)


def _submit_ms(row: Mapping[str, Any]) -> tuple[float, float] | None:
    """BRIEF 667: a point per run, the commit to its first request leaving."""
    body = _payload(row)
    if body.get("event") != COMMIT_TO_SUBMIT_EVENT:
        return None
    ts = _epoch(row.get("ts"))
    v = _num(body.get("ms"))
    return (ts, v) if ts is not None and v is not None else None


def _is_marks(row: Mapping[str, Any]) -> bool:
    return _payload(row).get("event") == "turn_marks"


def _first_sound(anchor: str):
    """A point per reply whose first sound was measured FROM `anchor`."""

    def extract(row: Mapping[str, Any]) -> tuple[float, float] | None:
        if not _is_marks(row):
            return None
        body = _payload(row)
        if body.get("first_heard_anchor") != anchor:
            return None
        #: Task 95 B.6: the speech_end-anchored value has its own field; the
        #: attach-anchored one is the chain's, under its old name.
        value = (body.get("speech_end_to_first_heard_ms") if anchor == "speech_end"
                 else (body.get("chain") or {}).get("eos_to_first_heard_ms"))
        ts = _epoch(body.get("anchor_ts") or row.get("ts"))
        v = _num(value)
        return (ts, v) if ts is not None and v is not None else None

    return extract


def _chain_field(field: str):
    """A point per reply from one span of the row's `chain`."""

    def extract(row: Mapping[str, Any]) -> tuple[float, float] | None:
        if not _is_marks(row):
            return None
        body = _payload(row)
        ts = _epoch(body.get("anchor_ts") or row.get("ts"))
        v = _num((body.get("chain") or {}).get(field))
        return (ts, v) if ts is not None and v is not None else None

    return extract


def _marks_field(field: str):
    def extract(row: Mapping[str, Any]) -> tuple[float, float] | None:
        if not _is_marks(row):
            return None
        body = _payload(row)
        ts = _epoch(body.get("anchor_ts") or row.get("ts"))
        v = _num(body.get(field))
        return (ts, v) if ts is not None and v is not None else None

    return extract


def _ledger_field(source: str, field: str):
    def rows(store: Any, scan: int) -> list[dict[str, Any]]:
        return list(store.query("ledger", where={"source": source},
                                order="id desc", limit=scan))

    def extract(row: Mapping[str, Any]) -> tuple[float, float] | None:
        body = _payload(row)
        ts = _epoch(body.get("ts") or row.get("ts"))
        v = _num(body.get(field))
        return (ts, v) if ts is not None and v is not None else None

    return rows, extract


def _runs_column(column: str):
    """A point per RUN, not per run ROW.

    **TASK 112 B.5: THIS PLOTTED EVERY RUN TWICE.** `runs` holds one row per
    state TRANSITION (`docs/contracts/store.md`), and `ttft_ms` is a field on the
    `Run` object -- set once at the first token (`turn/engine.py:3273`) and then
    carried onto the STREAMING row and the FINAL row alike. So each run
    contributed two identical points, the line had twice the density it looked
    like. The catalogue's rate constant went with it -- see `SERIES`.

    Deduped by `run_id`, keeping the FIRST row seen. The rows arrive
    `order="id desc"`, so that is the NEWEST row for the run -- its terminal
    state where it has one, and its latest state where the run never finished,
    which is the same "latest state per run_id" rule the quiet gate is required
    to use for the same reason.
    """

    def rows(store: Any, scan: int) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        seen: set[Any] = set()
        for row in store.query("runs", order="id desc", limit=scan):
            run_id = row.get("run_id")
            #: A row with no `run_id` cannot be deduped and is kept: dropping it
            #: would be a silent filter, and it is a fault worth seeing.
            if run_id is not None:
                if run_id in seen:
                    continue
                seen.add(run_id)
            out.append(row)
        return out

    def extract(row: Mapping[str, Any]) -> tuple[float, float] | None:
        ts = _epoch(row.get("ts"))
        v = _num(row.get(column))
        return (ts, v) if ts is not None and v is not None else None

    return rows, extract


#: THE MOOD ROW'S KEYS ARE `v` AND `a`, NOT `valence` AND `arousal`.
#: `mind/mood.py:history_row` (:1257-1270) writes
#: `{event, ts, v, a, label, bored, r, drives}` -- the long names are the
#: INTERNAL state's, and the row abbreviates them. gx10-1's live read: `$.v`
#: and `$.a` resolve on 91 of 91 rows in 24 h, `$.valence` and `$.arousal` on
#: 0 of 91.
#:
#: As first written this series read `valence`/`arousal` and would have
#: returned an empty chart FOREVER without ever erroring -- the quietest
#: possible failure, and the reason `test_the_mood_keys_match_the_writer`
#: builds a row from `mood.history_row` itself rather than trusting these two
#: strings. If the writer renames them, that test fails; this comment would
#: not have.
MOOD_VALENCE_KEY = "v"
MOOD_AROUSAL_KEY = "a"
#: BRIEF 627: `v`/`a` are the FELT mood (slow plus fast, clamped), and the row
#: carries its two layers beside it under these keys, so the console draws
#: slow, fast and felt from one row.
MOOD_LAYER_KEYS = {"valence_slow": "v_slow", "valence_fast": "v_fast",
                   "arousal_slow": "a_slow", "arousal_fast": "a_fast"}
_mood_valence = _ledger_field("mood", MOOD_VALENCE_KEY)
_mood_arousal = _ledger_field("mood", MOOD_AROUSAL_KEY)
_mood_layers = {name: _ledger_field("mood", key) for name, key in MOOD_LAYER_KEYS.items()}
_run_ttft = _runs_column("ttft_ms")
_run_total = _runs_column("total_ms")


# ---- brief 649 slice 6 (the plan's 7.7) --------------------------------------

#: `mind/mood.py:history_row`'s event and the key its three need levels ride
#: under: the append-only row a level can be charted from, since
#: `state.mind.drives` is overwritten every ten minutes and by morning holds
#: one value (that function's own note). `mind/mood.py:LEDGER_SOURCE`.
#: `test_the_new_series_read_what_their_writers_write` builds the row with the
#: writer and holds both strings to it.
MOOD_SOURCE = "mood"
MOOD_HISTORY_EVENT = "mood_history"
MOOD_DRIVES_KEY = "drives"
#: `body/rest_watch.py:LEDGER_SOURCE`: where the rest watcher's `body.rest`
#: rows are (one every five minutes, one a change, one per step of depth), and
#: the two fields of them a chart reads (`RestWatcher._write_row`).
REST_SOURCE = "gateway"
REST_FIELDS = {"rest.depth": "depth", "rest.need": "need"}
#: The newest assistant turns of the conversation a replies series may read.
#: A turn row carries its text, so the cap is smaller than a ledger series'
#: and a window past it says `truncated: "scan"`.
REPLY_SCAN = 3000
#: `turns.role` of a reply (`schema.sql`'s CHECK on `turns.role`).
REPLY_ROLE = "assistant"


def _drive(name: str):
    """A point per mood tick: one need's level, off the mood history row."""

    def rows(store: Any, scan: int) -> list[dict[str, Any]]:
        return _event_rows(store, MOOD_SOURCE, MOOD_HISTORY_EVENT, scan)

    def extract(row: Mapping[str, Any]) -> tuple[float, float] | None:
        body = _payload(row)
        if body.get("event") != MOOD_HISTORY_EVENT:
            return None
        levels = body.get(MOOD_DRIVES_KEY)
        ts = _epoch(body.get("ts") or row.get("ts"))
        v = _num(levels.get(name)) if isinstance(levels, Mapping) else None
        return (ts, v) if ts is not None and v is not None else None

    return rows, extract


def _rest_field(field: str):
    """A point per `body.rest` row: the rest gate's depth, or its sleep need."""

    def rows(store: Any, scan: int) -> list[dict[str, Any]]:
        return _event_rows(store, REST_SOURCE, BODY_REST_EVENT, scan)

    def extract(row: Mapping[str, Any]) -> tuple[float, float] | None:
        body = _payload(row)
        if body.get("event") != BODY_REST_EVENT:
            return None
        ts = _epoch(row.get("ts"))
        v = _num(body.get(field))
        return (ts, v) if ts is not None and v is not None else None

    return rows, extract


def _reply_rows(store: Any, scan: int, session: str | None = None) -> list[dict[str, Any]]:
    """The newest replies, the conversation's when the route names it.

    The session is IN THE CALL (task 188's rule for every read of a table
    with a `session_id`: `test_no_new_console_read_of_a_session_scoped_table_
    is_unscoped` reads the call's own text). Unnamed, by a script or a test,
    it is every session's.
    """
    return list(store.query(
        "turns", where={"role": REPLY_ROLE, **({"session_id": session} if session else {})},
        order="id desc", limit=scan))


def _reply_days(rows: list[dict[str, Any]], capped: bool) -> list[dict[str, Any]]:
    """One row a UTC day, newest first: the replies attempted and heard on it.

    `mind_views.reply_counts` is the one rule for both words (the Speech page's
    and `/api/overview`'s), so three surfaces cannot disagree about "heard".
    A day inside the scan with no reply is a ZERO and is filled in: the scan
    covers it and found none. The OLDEST day of a capped scan is dropped: the
    scan stopped inside it, so its count is a floor and a floor drawn as a
    point reads as a quiet day.
    """
    from .mind_views import reply_counts

    by_day: dict[str, list[int]] = {}
    for row in rows:
        day = str(row.get("ts") or "")[:10]
        if _epoch(day + "T00:00:00+00:00") is None:
            continue
        tried, heard = reply_counts(row.get("speech_outcome"))
        slot = by_day.setdefault(day, [0, 0])
        slot[0] += int(tried)
        slot[1] += int(heard)
    days = sorted(by_day)
    if capped and days:
        days = days[1:]
    if not days:
        return []
    out: list[dict[str, Any]] = []
    day = _dt.date.fromisoformat(days[-1])
    first = _dt.date.fromisoformat(days[0])
    while day >= first:
        tried, heard = by_day.get(day.isoformat(), (0, 0))
        out.append({"ts": day.isoformat() + "T00:00:00.000Z",
                    "attempted": tried, "heard": heard})
        day -= _dt.timedelta(days=1)
    return out


def _day_field(field: str):
    def extract(row: Mapping[str, Any]) -> tuple[float, float] | None:
        ts = _epoch(row.get("ts"))
        v = _num(row.get(field))
        return (ts, v) if ts is not None and v is not None else None

    return extract


_drives = {name: _drive(name) for name in DRIVES}
_rest = {name: _rest_field(field) for name, field in REST_FIELDS.items()}

#: name -> its source, its extractor, its unit and its scan cap.
#:
#: **THERE IS NO `per_day` HERE ANY MORE, AND THAT IS THE POINT** (task 112 B.5,
#: 2026-09-26). A rate constant in this file was wrong three times in three
#: different ways, and the third was mine:
#:
#:   1. per-HOUR guesses from each source's cadence, 15 to 65x high;
#:   2. replaced by gx10-1's measured 24 h to 2026-09-25 18:39Z -- honest for
#:      that day, then used as the denominator of a reach it is not the
#:      denominator of (~88 days, about 100x out; see `scanned_span_h`);
#:   3. my own halving of the run series to 23, on the reasoning that 46 counted
#:      run ROWS. It did not: gx10-1 measured runs a day ranging **42 to 163
#:      this week, 19-day median 128** (139308dd, 2026-09-26), so 23 understates
#:      by 2x to 7x and NO SINGLE NUMBER FITS. The day is bimodal -- about twenty
#:      minutes of Ryan speaking in twenty-four hours -- so a mean over it is a
#:      number that is never observed.
#:
#: So the rate is not published as a constant at all. Every response reports
#: `scanned_from` and `scanned_span_h`, measured from the rows its own scan
#: returned, and a caller wanting a rate divides what it got by the window it
#: got it over. A measurement cannot go stale; a constant about a bimodal
#: quantity is stale the day after it is written.
SERIES: dict[str, dict[str, Any]] = {
    "first_sound.speech_end": {
        "rows": _marks_rows, "extract": _first_sound("speech_end"), "unit": "ms",
        "scan": DEFAULT_SCAN,
        "what": "end of his speech to the robot's first sound, anchored on the "
                "VAD's speech_end (the true leg, task 95 B.6)",
        "fields": {"anchor": "speech_end"},
    },
    "first_sound.attach": {
        "rows": _marks_rows, "extract": _first_sound("attach"), "unit": "ms",
        "scan": DEFAULT_SCAN,
        "what": "the same span anchored on `attach`, which UNDERSTATES the true "
                "leg by ~1.4 s (results 95). Never pooled with the above.",
        "fields": {"anchor": "attach"},
    },
    #: BRIEF 662: the latency view's text-to-voice. `first_delta` is the
    #: engine's first delta (the run's STREAMING instant) and `first_audible`
    #: is `first_heard` plus clip 0's onset offset as sent, so this is the
    #: model's first text to the first sound in the room. Rows from before 662
    #: carry no `first_audible` and give no point, rather than the attach-
    #: stamped `first_delta` under the new name.
    "text_to_voice": {
        "rows": _marks_rows, "extract": _chain_field("first_delta_to_first_audible_ms"),
        "unit": "ms", "scan": DEFAULT_SCAN,
        "what": "the model's first text (first_delta, the STREAMING instant) to the "
                "first audible sample (first_heard + clip 0's onset as sent), brief 662",
        "fields": {},
    },
    #: BRIEF 667: commit to submit, its own leg: the run's start (its PENDING
    #: row) to its first request leaving, one row per run
    #: (`RunEngine._record_submit`). Recall's wait is inside it.
    "commit_to_submit": {
        "rows": _submit_rows, "extract": _submit_ms, "unit": "ms",
        "scan": DEFAULT_SCAN,
        "what": "the commit (the run's PENDING row) to its first request leaving, "
                "recall's wait inside it, brief 667",
        "fields": {},
    },
    "second_pass.ms": {
        "rows": _marks_rows, "extract": _marks_field("second_pass_ms"), "unit": "ms",
        "scan": DEFAULT_SCAN,
        "what": "the second-pass transcriber's own latency per turn (task 108)",
        "fields": {},
    },
    "mood.valence": {
        "rows": _mood_valence[0], "extract": _mood_valence[1], "unit": "ratio_-1_1",
        "scan": DEFAULT_SCAN,
        "what": "felt mood valence (slow plus fast), -1 to 1", "fields": {},
    },
    "mood.arousal": {
        "rows": _mood_arousal[0], "extract": _mood_arousal[1], "unit": "ratio_0_1",
        "scan": DEFAULT_SCAN,
        "what": "felt mood arousal (slow plus fast), 0 to 1", "fields": {},
    },
    "mood.valence_slow": {
        "rows": _mood_layers["valence_slow"][0], "extract": _mood_layers["valence_slow"][1],
        "unit": "ratio_-1_1", "scan": DEFAULT_SCAN,
        "what": "the slow layer's valence: the day's baseline and its nudges (627)",
        "fields": {},
    },
    "mood.valence_fast": {
        "rows": _mood_layers["valence_fast"][0], "extract": _mood_layers["valence_fast"][1],
        "unit": "offset", "scan": DEFAULT_SCAN,
        "what": "the fast layer's valence offset over the slow one (627)", "fields": {},
    },
    "mood.arousal_slow": {
        "rows": _mood_layers["arousal_slow"][0], "extract": _mood_layers["arousal_slow"][1],
        "unit": "ratio_0_1", "scan": DEFAULT_SCAN,
        "what": "the slow layer's arousal: the circadian cosine and its nudges (627)",
        "fields": {},
    },
    "mood.arousal_fast": {
        "rows": _mood_layers["arousal_fast"][0], "extract": _mood_layers["arousal_fast"][1],
        "unit": "offset", "scan": DEFAULT_SCAN,
        "what": "the fast layer's arousal offset over the slow one (627)", "fields": {},
    },
    "run.ttft_ms": {
        "rows": _run_ttft[0], "extract": _run_ttft[1], "unit": "ms",
        "scan": DEFAULT_SCAN,
        #: WAS 46, which counted run ROWS. One run writes several and both of
        #: these columns ride every one of them, so the point count is about
        #: half the row count. 23 is 46 HALVED on that reasoning and NOT a fresh
        #: measurement -- gx10-1 re-measures it against the live table, and it is
        #: stated as derived rather than observed.
        "what": "time to first token per run", "fields": {},
    },
    "run.total_ms": {
        "rows": _run_total[0], "extract": _run_total[1], "unit": "ms",
        "scan": DEFAULT_SCAN,
        #: WAS 46, which counted run ROWS. One run writes several and both of
        #: these columns ride every one of them, so the point count is about
        #: half the row count. 23 is 46 HALVED on that reasoning and NOT a fresh
        #: measurement -- gx10-1 re-measures it against the live table, and it is
        #: stated as derived rather than observed.
        "what": "total run time", "fields": {},
    },
    #: BRIEF 649 SLICE 6 (the plan's 7.7). The three needs are the writer's
    #: own tuple (`mind.drives.DRIVES`), so a fourth need is a fourth series
    #: with no edit here.
    **{f"drive.{name}": {
        "rows": _drives[name][0], "extract": _drives[name][1], "unit": "ratio_0_1",
        "scan": DEFAULT_SCAN,
        "what": f"the {name} need's level at each mood tick, 0 to 1 "
                "(the mood history row's own copy of the levels)",
        "fields": {},
    } for name in DRIVES},
    "rest.depth": {
        "rows": _rest["rest.depth"][0], "extract": _rest["rest.depth"][1],
        "unit": "ratio_0_1", "scan": DEFAULT_SCAN,
        "what": "how deep it is resting, 0 awake to 1, at each row the rest "
                "watcher wrote",
        "fields": {},
    },
    "rest.need": {
        "rows": _rest["rest.need"][0], "extract": _rest["rest.need"][1],
        "unit": "ratio_0_1", "scan": DEFAULT_SCAN,
        "what": "the sleep need: it builds while awake and is spent while it rests (637)",
        "fields": {},
    },
    "replies.heard": {
        "rows": _reply_rows, "extract": _day_field("heard"), "fold": _reply_days,
        "scoped": True, "unit": "count_per_day", "scan": REPLY_SCAN,
        "what": "the conversation's replies whose audio reached the room, per UTC "
                "day (the Speech page's `heard`); the newest day is the day so far",
        "fields": {"day": "utc"},
    },
    "replies.attempted": {
        "rows": _reply_rows, "extract": _day_field("attempted"), "fold": _reply_days,
        "scoped": True, "unit": "count_per_day", "scan": REPLY_SCAN,
        "what": "the conversation's replies it tried to speak, per UTC day (every "
                "reply but a silent one); the newest day is the day so far",
        "fields": {"day": "utc"},
    },
}

NAMES = tuple(sorted(SERIES))


def catalogue() -> dict[str, Any]:
    """Every series, its unit, what it measures and its scan cap.

    Served so a page does not hard-code the list, and so the caps the contract
    publishes have exactly one source. It publishes no RATE: see `SERIES`.
    """
    return {
        "series": [
            {"name": name, "unit": spec["unit"], "what": spec["what"],
             #: NO RATE: see the note above `SERIES`. Every response carries the
             #: window it actually scanned instead.
             "scan_cap": spec["scan"]}
            for name, spec in sorted(SERIES.items())
        ],
        "default_limit": DEFAULT_LIMIT,
        "max_limit": MAX_LIMIT,
        "max_bytes": MAX_BYTES,
    }


def series(store: Any, name: str, *, since: str | None = None,
           limit: int | None = None, session: str | None = None) -> dict[str, Any]:
    """One series, newest last, bounded by rows AND bytes.

    `truncated` says which bound stopped it, so a chart never reads a cap as
    "nothing happened after this".

    `session` (slice 6) is the conversation's, handed in by the route: a
    `scoped` series reads that session's turns and no other's, and a series
    that is not scoped never sees it. `since` is refused when it is not a time
    (`window_floor`, 400), before the store is touched.
    """
    spec = SERIES.get(name)
    if spec is None:
        raise KeyError(name)

    want = DEFAULT_LIMIT if limit is None else max(1, min(int(limit), MAX_LIMIT))
    floor = window_floor(since)
    scope = {"session": session} if spec.get("scoped") else {}

    try:
        #: `cap + 1`: the extra row is the PROOF that an older one exists, and
        #: it is the only thing that can tell a complete response from a
        #: truncated one. See the `truncated = "scan"` guard below. It is never
        #: served -- the loop stops at `want` long before it, and the point list
        #: is capped by `limit` and `bytes` independently.
        rows = spec["rows"](store, spec["scan"] + 1, **scope)
    except Exception:  # noqa: BLE001 - a chart shows what it can and says the rest
        log.warning("console: series %s could not be read", name, exc_info=True)
        rows = []
    scanned = len(rows)
    #: The scanned window's own bounds, from the rows themselves. `rows` is
    #: newest-first, so the last one is the oldest thing this read looked at.
    oldest = _epoch(rows[-1].get("ts")) if rows else None
    newest = _epoch(rows[0].get("ts")) if rows else None
    if oldest is None or newest is None:
        oldest = newest = None
    #: SLICE 6: a series whose point is a day folds the rows it scanned into
    #: one row a day, AFTER the scan was measured above, so every bound below
    #: still describes the read. The row past the cap is proof and not data:
    #: it is not folded, and the fold is told the scan was cut.
    if spec.get("fold"):
        rows = spec["fold"](rows[:spec["scan"]], scanned > spec["scan"])

    points: list[dict[str, Any]] = []
    approx_bytes = 0
    truncated: str | None = None
    for row in rows:                                  # newest first
        got = spec["extract"](row)
        if got is None:
            continue
        ts, value = got
        if floor is not None and ts < floor:
            break                                     # rows are ordered, so stop
        point = {"ts": _iso(ts), "v": value, "unit": spec["unit"], **spec["fields"]}
        size = len(_json.dumps(point)) + 1
        if approx_bytes + size > MAX_BYTES:
            truncated = "bytes"
            break
        if len(points) >= want:
            truncated = "limit"
            break
        points.append(point)
        approx_bytes += size
    if truncated is None and scanned > spec["scan"]:
        #: The scan itself hit its cap, so older rows exist that were never
        #: looked at. Distinct from `limit`: the response is short because the
        #: READ stopped, not because the caller asked for few.
        #:
        #: TASK 112 B.5: `>` AND A ROW ASKED FOR BEYOND THE CAP, not `>=`. The
        #: old test was `scanned >= cap`, which is true when the source holds
        #: EXACTLY the cap and the response is therefore complete -- a true
        #: answer reported as truncated. Each `rows` reader now asks for
        #: `cap + 1`; getting that extra row is the only proof that an older one
        #: exists, and it is discarded rather than served.
        truncated = "scan"

    points.reverse()                                  # oldest first, for a chart
    return {
        "name": name,
        "unit": spec["unit"],
        "what": spec["what"],
        "points": points,
        #: 269 STEP 5: `n` HERE WAS THE PAGE, and it survived step 4's sweep
        #: only because the sweep could not reach this route -- its `{name}`
        #: resolved to a knob name and the fixture collected the 404 as "not
        #: a list route". It is a list route: `points` is a page of objects
        #: and `n` counted it, which is the one reading the ruling removes.
        #: So `returned` is the page and `n` is gone rather than redefined.
        "returned": len(points),
        #: THE POPULATION IS KNOWABLE ONLY WHEN NOTHING TRUNCATED THIS READ.
        #: With `truncated` set, older or further rows exist that were never
        #: served, so the window's population is strictly more than the page
        #: and this route does not know by how much: `null` with the reason,
        #: never the page passed off as the whole.
        "total": len(points) if truncated is None else None,
        "total_unknown": None if truncated is None else (
            f"truncated by {truncated}: rows in this window were not served, "
            "and the store has no COUNT over a series, so the population "
            "behind this page is unknown"),
        #: The cap that bounds the scan, by name and value, from the one
        #: owner of that shape.
        "cap": scan_cap("scan", spec["scan"], scanned),
        #: None when the whole window fits. Otherwise `limit`, `bytes` or
        #: `scan` -- WHICH bound stopped it, because the fix differs.
        "truncated": truncated,
        "since": since,
        "limit": want,
        #: SLICE 6: the session a `scoped` series read, so a count of replies
        #: says whose. Absent on every series that reads no session.
        **({"session": session} if spec.get("scoped") else {}),
        "scanned_rows": scanned,
        #: TASK 112 B.5 group 3. **THE WINDOW THIS RESPONSE ACTUALLY COVERED,
        #: MEASURED FROM THE ROWS IT READ** -- not computed from a rate.
        #:
        #: The contract stated the reach as `scan / per_day` and got ~88 days
        #: for the 91/day series, about 100x too long, because the two numbers
        #: are about different populations: `scan` caps the rows READ, which are
        #: every row on this series' SOURCE, while `per_day` counts only the
        #: rows this series gets a point from. `body.pose` shares source
        #: `gateway` (`body/telemetry.py:108`) and outnumbers `turn_marks` by
        #: about twelve to one, so 8,000 gateway rows is under a day of them.
        #:
        #: A measured span cannot go stale the way that arithmetic did: it is
        #: whatever these rows say, every time, and it needs no census to keep
        #: true. `None` when nothing was scanned.
        "scanned_from": _iso(oldest) if oldest is not None else None,
        "scanned_span_h": (None if oldest is None
                           else round((newest - oldest) / 3600.0, 2)),
        #: A caller wanting a rate divides `n` by `scanned_span_h`. There is no
        #: published constant for it to disagree with.
    }
