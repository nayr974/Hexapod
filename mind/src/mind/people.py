"""People: four tiers of what is known about a person, and one nightly curator.

`docs/rules/mind-faculties.md` s7 (`people.py`). L0 is the one-line `summary`,
L1 the `show` card, L2 the `facts`, L3 the archive that is never auto-surfaced
(`people.py:2-9,376-397`). The engine's whole job is that the tiers stay
honest: a fact decays by its kind, a person's familiarity grows on a day they
were actually here and decays when they were not, and nothing is recorded for
someone perception never identified.

Extraction bug 1, fixed here
----------------------------

D3, and it is this module's bug: "`people.py run --from-digest` computes
`seen_today` against `iso(now)` (`people.py:547`), so at 03:15 every visitor
from the digested day is 'not seen today' and their familiarity decays instead
of growing". Every date in this module is the **target date** the scheduler
passed, and `familiarity_step` is written against it. `familiarity_at` on the
record is what makes the decay compose exactly across runs rather than
double-applying on a resumed night.

Enrollment, and why it is a gate rather than a filter
-----------------------------------------------------

"records only for keys of `identity_last_seen.json`, and not tombstoned in
`forgotten`" (`people.py:76-85`), reason recorded as "privacy: relationships,
not dossiers". The port's identity signal is the `entities` table's `person`
rows; `enroll`, `note` and `fact` lift a tombstone, which is the same three
explicit acts the rules name.

State: `mind.people` (`{version, people{}, forgotten[]}`) and
`mind.people_archive` (`{archive{name: [facts]}}`). Ledger source `people`,
added by migration 0008.
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import logging
import re
import statistics
from collections.abc import Mapping, Sequence
from datetime import date as _date
from typing import Any

from .becoming import (
    FACULTY_TIMEOUT_S,
    call_json,
    record_gap,
    ref_epoch,
    sized_deadline_s,
    stamp_integrated,
)
from .common import (
    DEFAULT_TZ,
    StoreLike,
    append_ledger,
    as_float,
    as_int,
    cas_update,
    clamp,
    epoch,
    half_life_scale,
    local_date,
    local_dt,
    read_state,
    row_writer,
    save_guarded,
    slug,
    truncate,
    write_state,
)
from .daynotes import in_note_day, note_day_bounds
from .digest import Digest

log = logging.getLogger("mind.people")

WRITER = "mind.people"
STATE = "mind.people"
ARCHIVE_STATE = "mind.people_archive"
LEDGER_SOURCE = "people"
STATE_VERSION = 2

# --------------------------------------------------------------- constants

#: s7, `people.py:60,140-141`: "`ryan` starts `primary`, familiarity 0.3".
PRIMARY = "ryan"
PRIMARY_FAMILIARITY = 0.3

#: s7, `people.py:56-58,270-276`: the status ladder, in the order it is tested.
DORMANT_ABSENT_DAYS = 30.0
REGULAR_FAMILIARITY = 0.5
OCCASIONAL_FAMILIARITY = 0.2

#: s7, `people.py:53-55,417-418,447-448,548-551`.
FAMILIARITY_SEEN_STEP = 0.04
FAMILIARITY_NOTE_STEP = 0.02
FAMILIARITY_HL_D = 60.0

#: s7, `people.py:50-52,279-290,419-421,552-554`. The opinion blend's guard is
#: recorded: "never fold a C1-seeded opinion back into warmth (loop guard)".
WARMTH_BASELINE = 0.1
WARMTH_NOTE_CLAMP = 0.2
WARMTH_HALFLIFE_D = 45.0
WARMTH_OPINION_KEEP = 0.8
WARMTH_OPINION_BLEND = 0.2

#: s7, `people.py:65`.
#:
#: **BRIEF 540 (2): `inferred` IS A WORD THIS RECORD KNOWS, BELOW `observed`.**
#: `remember_fact` has always offered `inferred` (`brain/tools/memory.py`'s
#: `provenance` description) and this table lacked it, so `add_fact` filed every
#: inferred fact as `observed` -- a step UP in standing by a missing name. It
#: ranks between `observed` and `speculated` (a working value: a conclusion
#: drawn, short of one seen). The curator's own enum (`PROVENANCES`) is still
#: the section's three, so its schema is unchanged.
PROVENANCE_SALIENCE = {"stated": 0.9, "observed": 0.6, "inferred": 0.45,
                       "speculated": 0.3}
PROVENANCES = ("stated", "observed", "speculated")
#: BRIEF 540 (2): a provenance this table does not know files at the LOWEST
#: standing, never `observed`: no path raises a fact by a name it lacks.
UNKNOWN_PROVENANCE = "speculated"

#: s7, `people.py:66-67,456-469,556-566`: the kind half-lives in days. "shared-
#: interest facts resist culling (M5)" is the taste-overlap exemption below.
FACT_HALFLIFE_D = {
    "life": 3650.0,
    "trait": 365.0,
    "pref": 180.0,
    "relation": 180.0,
    "state": 21.0,
    "event": 90.0,
}
FACT_KINDS = tuple(FACT_HALFLIFE_D)
FACT_ARCHIVE_FLOOR = 0.15
#: s7, `people.py:68`.
FACTS_CAP = 50
#: s7, `people.py:69,224-250`.
ARCHIVE_CAP = 2000
ARCHIVE_SLICE = 12

#: s7, `people.py:312-353,584-603`: the curator's own gate and its budgets.
MODEL_TIMEOUT_S = 60.0
MODEL_MAX_TOKENS = 500
SEEN_RECENT_DAYS = 2
SUMMARY_WORDS = 24
SUMMARY_CHARS = 200
NOTES_RING = 20
NOTES_KEEP = 3

#: s3, `reachy_common.py:439-465`: "the ONE per-person presence model: B3
#: derives greeting windows, C1/C2 derive cadence". `people.py:535,546` reads
#: 90 days of it every run.
CADENCE_WINDOW_DAYS = 90
CADENCE_MIN_VISITS = 2

#: s7, `people.py:70,472-527,605-606`: the two seams.
SEAM_SEEN_DAYS = 3
SEAM_MIN_FACTS = 3
SEAM_CURIOSITY_SALIENCE = 0.5
SEAM_WARMTH_FLOOR = 0.4

#: `brain/tools/memory.py`: `remember_fact` writes `fact.<who>.<kind>.<slug>`
#: and `note_curiosity` writes `curiosity.<slug>`. The curator adopts the
#: first and seeds the second, so the model's memory and the mind's are one
#: set -- the store contract says so in the same words for curiosities.
FACT_KEY_PREFIX = "fact."
CURIOSITY_KEY_PREFIX = "curiosity."

#: **BRIEF 447: A `fact.*` ROW THE ROBOT FORGOT OR CORRECTED IS KEPT AND
#: MARKED, NEVER DELETED.** `forget_fact` sets `status: retracted`;
#: `remember_fact` with `replaces` sets the old row's `status: superseded`.
#: Every reader of `fact.*` rows skips both, and a `valid_until` before the
#: day it reads on (`tool_fact_in_force`); `brain/tools/memory.py` imports
#: these so the grammar has one spelling.
FACT_RETRACTED = "retracted"
FACT_SUPERSEDED = "superseded"
FACT_WITHDRAWN = (FACT_RETRACTED, FACT_SUPERSEDED)


def tool_fact_in_force(payload: Mapping[str, Any], *, date: str) -> bool:
    """BRIEF 447: a `fact.*` row's payload is still true on `date` (YYYY-MM-DD).

    False for a retracted or superseded row and for a `valid_until` before
    `date` -- a fact valid until a day is true through that day.
    """
    if str(payload.get("status") or "") in FACT_WITHDRAWN:
        return False
    valid_until = str(payload.get("valid_until") or "")
    return not (valid_until and valid_until < date)


#: **BRIEF 540: THE `fact.<who>.<kind>.<slug>` GRAMMAR HAS ONE SPELLING, HERE.**
#: It was `brain/tools/memory.py`'s, and `mind` imports no `brain`; the told
#: fact below is written from `mind.curiosity.resolve`, so the grammar moved to
#: the package both can import and `memory.py` imports it back (`slug`,
#: `fact_key`), byte-for-byte what it computed before.
FACT_SLUG_MAX = 48
_NOT_KEY_SLUG = re.compile(r"[^a-z0-9]+")


def key_slug(text: str, *, limit: int = FACT_SLUG_MAX) -> str:
    """Lowercase, hyphenated, bounded, and stable for the same input."""
    flat = _NOT_KEY_SLUG.sub("-", (text or "").strip().lower()).strip("-")
    if not flat:
        return "x"
    if len(flat) <= limit:
        return flat
    digest = hashlib.sha256(flat.encode("utf-8")).hexdigest()[:8]
    head = flat[: limit - 9].rstrip("-")
    return f"{head}-{digest}"


def fact_key(who: str, kind: str, fact: str) -> str:
    """`fact.<who>.<kind>.<slug>`. The grammar 6.4 will read."""
    return f"{FACT_KEY_PREFIX}{key_slug(who, limit=24)}.{kind}.{key_slug(fact)}"


#: **BRIEF 540 (1): WHAT HE ANSWERS WHEN THE ROBOT ASKS IS KEPT AS WHAT HE TOLD
#: IT.** `stated` is the existing word for "he said so" (`remember_fact`'s
#: default and its description); the kind is `remember_fact`'s default too.
TOLD_PROVENANCE = "stated"
TOLD_KIND = "state"
TOLD_WRITER = "mind.people"
#: The memory family's ledger (`brain/tools/config.py`'s
#: `DEFAULT_MEMORY_LEDGER_SOURCE`), where `remember_fact`'s row goes and where
#: the automatic recall block looks for a fact's words (`context/recall.py`
#: `_facts_in_force` reads `told_fact` beside `remember_fact`).
TOLD_LEDGER_SOURCE = "memory"
TOLD_EVENT = "told_fact"
PERSON_TOPIC_PREFIX = "person:"


def told_about(row: Mapping[str, Any]) -> str:
    """Whom a question's answer is filed under: the person or subject it names
    (`about`/`topic`, a `person:<name>` stripped), else him (`PRIMARY`)."""
    for name in ("about", "topic"):
        value = str(row.get(name) or "").strip()
        if value.startswith(PERSON_TOPIC_PREFIX):
            value = value[len(PERSON_TOPIC_PREFIX):].strip()
        if value:
            return value
    return PRIMARY


def told_fact(store: StoreLike, row: Mapping[str, Any], answer: str, *, curiosity: str,
              source: str, now: float) -> str | None:
    """His answer to a question put to him, written as a `fact.*` row he told it.

    The row `remember_fact` writes (`who, fact, kind, provenance, pin,
    valid_until, run_id, session_id, last_seen, first_seen, times`), so
    `recall_memory`, the automatic recall block and `adopt_tool_facts` read it
    as they read the tool's; plus the turn (`told_in`) and the question
    (`question`, `curiosity`) it answers. The fact's words are his, with the
    question, so it is found by what was asked as well as by what he said. A
    person with no record still gets it under their key (decision 201). The
    CALLER has judged the turn his (`agenda.resolve_asked`'s `his_sources`,
    `inner_life.resolve_source`'s `is_his_turn`); this writes, it does not judge.
    Returns the key, or None when there is nothing to write or it did not land.
    """
    words = truncate(" ".join(str(answer or "").split()), 400)
    if not words or not str(source or "").startswith("turn:"):
        return None
    question = truncate(" ".join(str(row.get("question") or "").split()), 200)
    who = told_about(row)
    text = f'Asked "{question}", he said: "{words}"' if question else words
    key = fact_key(who, TOLD_KIND, text)
    try:
        existing = store.get("state", key)
    except Exception:  # noqa: BLE001 - a read that fails must not lose the write
        existing = None
    was = existing.get("json") if isinstance(existing, Mapping) else None
    was = was if isinstance(was, Mapping) else {}
    payload = {
        "who": who, "fact": text, "kind": TOLD_KIND, "provenance": TOLD_PROVENANCE,
        "pin": False, "valid_until": None, "run_id": None, "session_id": None,
        "last_seen": now, "told_in": truncate(str(source), 500),
        "question": question, "curiosity": str(curiosity or ""),
        "first_seen": was.get("first_seen") or now,
        "times": as_int(was.get("times")) + 1,
    }
    try:
        store.set("state", key, {"json": payload}, writer=TOLD_WRITER)
    except Exception:  # noqa: BLE001 - one answer never costs its resolver
        log.warning("people: the told fact %s was not written", key, exc_info=True)
        return None
    append_ledger(store, TOLD_LEDGER_SOURCE, {
        "event": TOLD_EVENT, "family": TOLD_LEDGER_SOURCE, "key": key, "who": who,
        "fact": text, "kind": TOLD_KIND, "provenance": TOLD_PROVENANCE,
        "told_in": payload["told_in"], "curiosity": payload["curiosity"]},
        writer=TOLD_WRITER)
    return key

CURATE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "add": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "text": {"type": "string"},
                    "kind": {"type": "string", "enum": list(FACT_KINDS)},
                    "provenance": {"type": "string", "enum": list(PROVENANCES)},
                },
                "required": ["text", "kind", "provenance"],
            },
        },
        "drop": {"type": "array", "items": {"type": "string"}},
        "summary": {"type": "string"},
    },
    "required": ["add", "drop", "summary"],
}


# ------------------------------------------------------------------- rows


def empty_state() -> dict[str, Any]:
    return {"version": STATE_VERSION, "people": {}, "forgotten": []}


def new_record(name: str, *, date: str) -> dict[str, Any]:
    """s7, `people.py:137-144`: the record, with `ryan`'s two starting values."""
    key = slug(name)
    primary = key == PRIMARY
    return {
        "name": key,
        "display": str(name),
        "status": "primary" if primary else "new",
        "familiarity": PRIMARY_FAMILIARITY if primary else 0.0,
        "familiarity_at": date,
        "warmth": WARMTH_BASELINE,
        "warmth_at": date,
        "first_met": date,
        "last_seen": date,
        "last_noted": None,
        "cadence_days": None,
        "summary": "",
        "last_exchange": None,
        "facts": [],
        "notes": [],
        "_seq": 0,
    }


def load(store: StoreLike) -> dict[str, Any]:
    return load_row(read_state(store, STATE))


def load_row(row: object) -> dict[str, Any]:
    """`load`'s shape, from a payload already read. Pure."""
    return dict(row) if isinstance(row, Mapping) and row.get("people") is not None \
        else empty_state()


def save(store: StoreLike, state: Mapping[str, Any]) -> bool:
    """BRIEF 552: a compare-and-set inside a guarded writer (`row_writer`):
    the row moved by another process since the writer read it is raised
    (`RowMoved`), and the writer runs again from its read."""
    return save_guarded(store, STATE, state, writer=WRITER)


def load_archive(store: StoreLike) -> dict[str, Any]:
    row = read_state(store, ARCHIVE_STATE)
    return dict(row) if isinstance(row, Mapping) and row.get("archive") is not None \
        else {"archive": {}}


def save_archive(store: StoreLike, archive: Mapping[str, Any]) -> bool:
    """The archive row whole, unguarded: a seed's write. BRIEF 552: every
    production writer of the row goes through `archive_onto`."""
    return write_state(store, ARCHIVE_STATE, archive, writer=WRITER)


def archive_onto(store: StoreLike, rows: Mapping[str, Sequence[Mapping[str, Any]]], *,
                 purge: Sequence[str] = ()) -> bool:
    """BRIEF 552: the archive's change put on the row AS IT IS NOW
    (`common.cas_update`), never a copy read earlier: the nightly (a spawned
    child) and the brain's `withdraw_fact` both add to it. Each person's
    rows are added unless already there (so a writer run again from its read
    adds them once); `purge` takes a person's archive away (`forget`)."""
    def op(archive: dict[str, Any]) -> None:
        held = dict(archive.get("archive") or {})
        for key in purge:
            held.pop(key, None)
        archive["archive"] = held
        for key, adds in rows.items():
            have = list(held.get(key) or [])
            archive_facts(archive, key, [r for r in adds if dict(r) not in have])
            held = archive["archive"]

    def shape(row: dict[str, Any] | None) -> dict[str, Any]:
        return dict(row) if isinstance(row, Mapping) and row.get("archive") is not None \
            else {**(row or {}), "archive": {}}

    if not purge and not any(rows.values()):
        return True
    return cas_update(store, ARCHIVE_STATE, [op], writer=WRITER, shape=shape) is not None


# ------------------------------------------------------- live sightings (392)

#: BRIEF 392 (2): THE RECORD EXISTS. `last_seen` was a DATE written only by the
#: nightly pass, from `entities.last_seen` falling on the target day -- a column
#: perception overwrites on every sighting, so a person seen after local
#: midnight and before the 00:45 pass was "not seen" on the day before (11-06:
#: `seen: []`, Ryan seen every day). It is now written from `person.enter` and
#: `person.leave` AS THEY HAPPEN, in the robot's zone, and the nightly only ever
#: moves it forward.
#:
#: `last_seen` stays the local `YYYY-MM-DD` it always was (every reader of the
#: record compares dates); beside it:
#:   * `last_seen_at` -- the local ISO minute, `2026-11-07T08:08-08:00`;
#:   * `last_seen_ts` -- the same instant as epoch seconds;
#:   * `visit_since_ts` -- when the current visit began (a sighting after a gap
#:     of at least `VISIT_BREAK_S`);
#:   * `before_visit_ts` -- the last sighting BEFORE that visit, which is what
#:     "when did you last see me" means while the person is in the room;
#:   * `absence_h` -- the gap between the two, in hours: the welcome-back
#:     ritual's condition, measured from `person.enter`;
#:   * `seen_days` -- the last `SEEN_DAYS_KEPT` local days a sighting fell on,
#:     which the nightly's "who was around" reads.
SEEN_FIELDS = ("last_seen_at", "last_seen_ts", "visit_since_ts", "before_visit_ts",
               "absence_h", "seen_days")
#: A gap shorter than this is the same visit (a re-key, a turn of the head,
#: the kitchen). Perception's own re-greet rule is 300 s; a visit is longer.
VISIT_BREAK_S = 1800.0
SEEN_DAYS_KEPT = 14


def _local_minute(ts: float, tz: str) -> str:
    return local_dt(ts, tz).isoformat(timespec="minutes")


@row_writer
def note_seen(store: StoreLike, name: Any, *, at: float, tz: str = DEFAULT_TZ,
              state: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """Stamp one sighting of `name` at `at` on its record. Returns the record.

    Only an EXISTING record is stamped: enrollment is the nightly's gate
    ("records only for keys perception knows", s7) and a sighting does not
    bypass it. A sighting OLDER than the one already recorded changes nothing,
    so a backlog replayed after a restart cannot move the record backwards.
    Never raises.
    """
    key = slug(name)
    if not key:
        return None
    try:
        own = state is None
        state = load(store) if own else state
        people = dict(state.get("people") or {})
        raw = people.get(key)
        if not isinstance(raw, Mapping):
            return None
        record = dict(raw)
        at = float(at)
        prev = as_float(record.get("last_seen_ts"))
        if prev and at <= prev:
            return record
        day = local_date(at, tz)
        if not prev or at - prev >= VISIT_BREAK_S:
            record["visit_since_ts"] = round(at, 3)
            record["before_visit_ts"] = round(prev, 3) if prev else None
            record["absence_h"] = round((at - prev) / 3600.0, 2) if prev else None
        record["last_seen_ts"] = round(at, 3)
        record["last_seen_at"] = _local_minute(at, tz)
        if str(record.get("last_seen") or "") < day:
            record["last_seen"] = day
        days = [d for d in (record.get("seen_days") or ()) if isinstance(d, str)]
        if day not in days:
            days.append(day)
        record["seen_days"] = sorted(days)[-SEEN_DAYS_KEPT:]
        people[key] = record
        state["people"] = people
        if own:
            save(store, state)
        return record
    except Exception:  # noqa: BLE001 - a sighting never costs the consumer
        log.warning("people: a sighting of %s could not be recorded", key, exc_info=True)
        return None


def absence_hours(record: Mapping[str, Any] | None) -> float | None:
    """The gap before the person's current visit, in hours; None if unknown.

    None is NOT zero and NOT "long": a record with no live sighting yet (the
    first enter after this landed, or a person never seen live) cannot show
    that an absence condition holds, and a caller refuses on it.
    """
    if not isinstance(record, Mapping):
        return None
    value = record.get("absence_h")
    if value is None:
        return None
    return as_float(value)


def display_name(store: StoreLike, key: Any, *,
                 record: Mapping[str, Any] | None = None) -> str:
    """The person's name as perception's roster WRITES it (`Ryan`), for a sentence.

    The record's own `display` is often the slug it was minted from (`ryan`);
    the `entities` label is the spelling the household gave. Falls back to the
    record's display, then the key. Never raises.
    """
    wanted = slug(key)
    try:
        for row in store.query("entities", where={"kind": "person"}, limit=500):
            label = str(row.get("label") or "").strip()
            if label and slug(label) == wanted:
                return label
    except Exception:  # noqa: BLE001 - a reading never costs a sentence
        pass
    return str((record or {}).get("display") or key or "")


def seen_live_on(state: Mapping[str, Any], target_date: _date, *,
                 tz: str = DEFAULT_TZ) -> set[str]:
    """The records with a live sighting on the target date (392).

    BRIEF 431: the robot's day (`daynotes.note_day_bounds`, 04:00 to 04:00
    local), as episodic and the corpus that call this. `seen_days` holds
    calendar dates by contract and so is not read here: a record is on the
    day when its current visit (`visit_since_ts` to `last_seen_ts`) overlaps
    the bounds, or the sighting before that visit (`before_visit_ts`) is in
    them.
    """
    start, end = note_day_bounds(target_date, tz)
    out: set[str] = set()
    for key, record in (state.get("people") or {}).items():
        if not isinstance(record, Mapping):
            continue
        last = epoch(record.get("last_seen_ts"))
        if last is not None:
            since = epoch(record.get("visit_since_ts"))
            since = last if since is None else min(since, last)
            if since < end and last >= start:
                out.add(str(key))
                continue
        if in_note_day(record.get("before_visit_ts"), target_date, tz):
            out.add(str(key))
    return out


def _merge_live_seen(store: StoreLike, people: dict[str, Any]) -> None:
    """Carry the live sightings written while the nightly ran onto its copy.

    The nightly loads the state, spends minutes in model calls, and writes the
    whole row back; a `note_seen` that landed in between would be lost and the
    record moved backwards. So the fresh row is read just before the save and,
    per person, the newer sighting wins.
    """
    fresh = (load(store).get("people") or {})
    for key, record in people.items():
        live = fresh.get(key)
        if not isinstance(live, Mapping) or not isinstance(record, dict):
            continue
        if as_float(live.get("last_seen_ts")) >= as_float(record.get("last_seen_ts")) \
                and live.get("last_seen_ts") is not None:
            for name in SEEN_FIELDS:
                if name in live:
                    record[name] = live[name]
        if str(live.get("last_seen") or "") > str(record.get("last_seen") or ""):
            record["last_seen"] = live["last_seen"]


# --------------------------------------------------------------- presence


def arrival_events(
    store: StoreLike, *, days: int = CADENCE_WINDOW_DAYS, now: float,
    tz: str = DEFAULT_TZ, limit: int = 5000,
) -> dict[str, list[float]]:
    """s3, `reachy_common.py:439-442`: `{name: [epoch, ...]}`, one per arrival.

    "a name present in presence_log snapshot N but not N-1" -- the definition
    is the whole rule, and it is why a person who never leaves generates one
    arrival and not a thousand. The port's snapshots are `ledger` rows with
    `source = "perception"` carrying a `names` list, newest first from the
    store and walked oldest first here.
    """
    del tz
    window = now - days * 86400.0
    try:
        rows = store.query("ledger", where={"source": "perception"},
                           order="id desc", limit=limit)
    except Exception:  # noqa: BLE001 - no presence is an empty answer
        return {}
    snapshots: list[tuple[float, set[str]]] = []
    for row in rows:
        payload = row.get("json")
        if not isinstance(payload, Mapping) or "names" not in payload:
            continue
        at = epoch(payload.get("ts")) or epoch(row.get("ts"))
        if at is None or at < window or at > now:
            continue
        names = payload.get("names")
        if not isinstance(names, Sequence) or isinstance(names, str | bytes):
            continue
        snapshots.append((at, {slug(n) for n in names if slug(n)}))
    snapshots.sort(key=lambda s: s[0])
    out: dict[str, list[float]] = {}
    previous: set[str] = set()
    for index, (at, present) in enumerate(snapshots):
        arrivals = present if index == 0 else present - previous
        for name in sorted(arrivals):
            out.setdefault(name, []).append(at)
        previous = present
    return out


def cadence_days(events: Sequence[float]) -> float | None:
    """s3, `reachy_common.py:459-465`: the median inter-visit gap, None below 2."""
    days = sorted({round(at / 86400.0) for at in events})
    if len(days) < CADENCE_MIN_VISITS:
        return None
    gaps = [b - a for a, b in zip(days, days[1:], strict=False)]
    return float(statistics.median(gaps)) if gaps else None


def seen_on(store: StoreLike, target_date: _date, *, tz: str = DEFAULT_TZ) -> set[str]:
    """Who was identified on the target date. The `seen_today` D3 got wrong.

    BRIEF 431: the robot's day (`daynotes.in_note_day`, 04:00 to 04:00 local),
    so a person seen only at 00:30 is in the episode and the corpus of the day
    that saw them."""
    names: set[str] = set()
    try:
        for row in store.query("entities", where={"kind": "person"}, limit=200):
            if in_note_day(row.get("last_seen"), target_date, tz):
                label = slug(row.get("label") or row.get("key"))
                if label:
                    names.add(label)
    except Exception:  # noqa: BLE001
        pass
    try:
        rows = store.query("ledger", where={"source": "perception"},
                           order="id desc", limit=2000)
    except Exception:  # noqa: BLE001
        rows = []
    for row in rows:
        payload = row.get("json")
        if not isinstance(payload, Mapping):
            continue
        when = payload.get("ts") or row.get("ts")
        if not in_note_day(when, target_date, tz):
            continue
        for name in payload.get("names") or ():
            if slug(name):
                names.add(slug(name))
    return names


#: TASK 137 E1.1: THE TWO PERSON VOCABULARIES, AND THE ONE PLACE THEY MEET.
#:
#: This package's vocabulary is `slug(name)` -- `rituals.claim` does `person =
#: slug(name)` over the names it is handed and its seeds say `"person": "ryan"`.
#: The social layer's (`brain/social/`, 136's gate, every `social` row) is the
#: ROSTER KEY, which perception's own writer defines as `id:<name>` else
#: `anon:<pid>` else `tr:<track_id>` (`perception/people.py:378`, `entity_key`,
#: and the `entities` schema comment says the same: "the key is `id:<name>` once
#: the person is named and `anon:<pid>` only while they are a stranger").
#:
#: **THE MAPPING IS THE `entities` TABLE AND NOTHING ELSE.** `"id:" + slug` is
#: NOT the mapping and never was: the key carries the label as WRITTEN
#: (`id:Ryan`), the slug is lowercased with its punctuation stripped, and a name
#: can have two keys or none. Building the key by hand would be the invented join
#: this repo has paid for twice -- eleven invented keys, and a suffix join that
#: read 0 of 521 rows. `enrolled` above already reads this table for the same
#: identity signal, which is why the lookup lives here beside it.
#:
#: Three forms are refused as a NAME match, each for a reason:
#:   * a row with no `label` has no name, so a name lookup must not reach it --
#:     matching it through `slug(key)` would be matching a key against a name,
#:     the invented join in miniature;
#:   * a `tr:` key is a track and not a person (`room.py` refuses to persist one
#:     as an entity, "a tombstone the minute it is written"), so it is excluded
#:     here too rather than relied upon to be absent;
#:   * a TOMBSTONED name is refused, because `forgotten` is the one list this
#:     package treats as "do not build a relationship with this person" and a
#:     ritual targeting them would be exactly that.
TRACK_KEY_PREFIX = "tr:"


def roster_keys_for(store: StoreLike, name: Any, *,
                    state: Mapping[str, Any] | None = None) -> list[str]:
    """Every roster key whose person row carries `name`. Sorted, so it is stable.

    Returns a LIST because the honest answer is sometimes two: `entities.key` is
    unique, so `id:Ryan` and `id:ryan` are two rows with one slugged name, which is
    what a rekey leaves behind. A function that returned the first would be the
    "picking the first roster key is the invented join" fault with a tidier
    signature.
    """
    wanted = slug(name)
    if not wanted:
        return []
    found: set[str] = set()
    try:
        rows = store.query("entities", where={"kind": "person"}, limit=500)
    except Exception:  # noqa: BLE001 - a reading never costs a decision
        log.warning("people: the entities roster could not be read", exc_info=True)
        return []
    for row in rows:
        key = str(row.get("key") or "")
        label = str(row.get("label") or "")
        if not key or key.startswith(TRACK_KEY_PREFIX):
            continue
        if not label:
            #: A nameless row (an `anon:` stranger) has no name to match. Its key's
            #: own slug is NOT a name.
            continue
        if slug(label) == wanted:
            found.add(key)
    tombstones = {slug(n) for n in ((state or {}).get("forgotten") or ())}
    if wanted in tombstones:
        return []
    return sorted(found)


def record_key_for(store: StoreLike, roster_key: Any) -> str | None:
    """THE OTHER DIRECTION: one roster key (`id:Ryan`) -> this package's record key.

    TASK 141 commit 2. `roster_keys_for` goes from a name to the social layer's keys;
    the receptivity posteriors arrive the other way round, holding the roster key an
    outcome row carries and needing the record it belongs to. **THE MAPPING IS STILL
    THE `entities` TABLE AND NOTHING ELSE**: `key.split(":", 1)[1]` is not it, because
    the key carries the label as WRITTEN and a slug is lowercased with its punctuation
    stripped, and stripping the prefix by hand is the invented join this repo has paid
    for twice (eleven invented keys; a suffix join that read 0 of 521 rows).

    None for every key that is not one named person's: an `anon:` or `tr:` key, a key
    with no row, a row with no label. A caller that keeps a history under such a key
    would be keeping one person's record under another person's name tomorrow.
    """
    read = record_key_read(roster_key)
    if read is None:
        return None
    key = str(roster_key)
    try:
        rows = store.query(*read[0], **read[1])
    except Exception:  # noqa: BLE001 - a reading never costs a decision
        log.warning("people: the entities row for %s could not be read", key,
                    exc_info=True)
        return None
    if not rows:
        return None
    label = str(rows[0].get("label") or "")
    #: A nameless row has no name, so it has no record: the key's own slug is NOT
    #: a name (`roster_keys_for`'s first refusal, from the other side).
    return slug(label) or None


#: BRIEF 557c: the rows `record_key_read` picks one of, by key: every
#: `person` entity. The social moment's read-ahead holds a scan of exactly
#: these (`brain.store.read_ahead.ReadAhead.hold_scan`), so a priced person's
#: row is answered from it whoever the person is.
RECORD_TABLE = "entities"
RECORD_WHERE: dict[str, Any] = {"kind": "person"}


def record_key_read(roster_key: Any) -> tuple[tuple[Any, ...], dict[str, Any]] | None:
    """BRIEF 557: `record_key_for`'s one `query`, as `(args, kwargs)`, or None
    for a key it answers without reading. Spelled once: one member of
    `RECORD_WHERE`'s rows, by key (BRIEF 557c: served from the moment's held
    scan of them, `brain.social.moment.hold_tick_reads`)."""
    key = str(roster_key or "")
    if not key or key.startswith((TRACK_KEY_PREFIX, "anon:")):
        return None
    return (RECORD_TABLE,), {"where": {"key": key, **RECORD_WHERE}, "limit": 1}


def roster_key_for(store: StoreLike, name: Any, *,
                   state: Mapping[str, Any] | None = None) -> tuple[str | None, str]:
    """`(key, why)`: the ONE roster key for `name`, or None and the reason.

    TASK 137 E1.1. `why` is a SLUG and is empty when the key resolved, so a caller
    can put it on a row and a census can count the three outcomes:

      * `""` -- exactly one key, which is the ordinary case;
      * `"no_roster_key"` -- nobody present or enrolled under that name. A ritual
        about a person the roster has never seen is not a ritual about nobody; it
        is a ritual whose person cannot be addressed yet;
      * `"ambiguous_roster_key"` -- two or more. **Picking one would be the
        invented join**, and the two cases it covers are a rekey in flight and a
        name the household genuinely shares. Both are "the robot does not know
        which of these two people you mean", and the honest act is the untargeted
        one.
    """
    keys = roster_keys_for(store, name, state=state)
    if len(keys) == 1:
        return keys[0], ""
    return None, "no_roster_key" if not keys else "ambiguous_roster_key"


#: BRIEF 402: THE GATE IS AN IDENTITY. Ryan, 2026-11-08 (decision 154): "I don't
#: think we should include 'anon cda8c2' and similar unregistered users as people
#: it knows". `enrolled` admitted EVERY person row by `slug(label or key)`, so a
#: stranger's nameless `anon:cda8c2` row passed as the name `anon cda8c2`, and the
#: nightly minted ten such records on gx10-1 (2026-09-12 and 09-14). A person the
#: robot knows is one it was given a name for: an `id:<name>` row, the face
#: enrolment. Its name is the row's `label` -- the spelling the household gave;
#: the key's suffix is not the mapping (task 137 E1.1, above).
IDENTITY_KEY_PREFIX = "id:"
ANON_KEY_PREFIX = "anon:"
#: The slugged forms a stranger's key takes once it has been through `slug`
#: (`anon:cda8c2` -> `anon cda8c2`; `anon-cda8c2` likewise). Perception mints a
#: pid as `secrets.token_hex(3)` (`perception/persons.py`), six hex digits.
_STRANGER_SLUG = re.compile(r"(?:anon|tr) [0-9a-f]{4,}")
#: The live roster held 1,312 person rows, 1,220 of them `anon:`, against a read
#: of 500 in rowid order: `id:Siddhang` (created 2026-10-19) was past the cut. The
#: gate reads the identity rows by key, so the strangers cannot crowd them out.
ENROLLED_READ_LIMIT = 500


def is_stranger_key(value: Any) -> bool:
    """True for an `anon:` or `tr:` roster key, or the slug one leaves behind.

    The ONE predicate for "this is a handle, not a name": the gate, `note`, the
    nightly's tombstone pass and the prelude's renderer all ask it.
    """
    text = str(value or "").strip()
    if not text:
        return False
    if text.lower().startswith((ANON_KEY_PREFIX, TRACK_KEY_PREFIX)):
        return True
    return bool(_STRANGER_SLUG.fullmatch(slug(text)))


def enrolled(store: StoreLike, state: Mapping[str, Any]) -> set[str]:
    """s7's enrollment gate: the NAMED identities' slugs, minus the tombstones.

    Only an `id:<name>` row with a label enrols (brief 402); an `anon:` or `tr:`
    row never does, whatever it is labelled.
    """
    known: set[str] = set()
    try:
        rows = store.query("entities",
                           where={"kind": "person",
                                  "key": {"like": IDENTITY_KEY_PREFIX + "%"}},
                           limit=ENROLLED_READ_LIMIT)
    except Exception:  # noqa: BLE001
        rows = []
    for row in rows:
        key = str(row.get("key") or "")
        if not key.startswith(IDENTITY_KEY_PREFIX):
            continue
        name = slug(row.get("label"))
        if name and not is_stranger_key(name):
            known.add(name)
    return known - {slug(n) for n in (state.get("forgotten") or ())}


def tombstone_strangers(store: StoreLike, state: dict[str, Any], *,
                        logged: set[str] | None = None) -> list[str]:
    """BRIEF 402 (2): retire every record minted for a stranger's key.

    NOT A DELETE: the record leaves `people` for the `forgotten` list (the
    tombstone this module already has) and its whole body rides on one `people`
    ledger row, `event: tombstone`, so nothing it held is lost. Idempotent: a
    second pass finds nothing and writes nothing. Mutates `state`; returns the
    keys retired, sorted.
    """
    people = dict(state.get("people") or {})
    retired: list[str] = []
    for key in sorted(people):
        record = people[key]
        display = record.get("display") if isinstance(record, Mapping) else None
        if not (is_stranger_key(key) or is_stranger_key(display)):
            continue
        people.pop(key)
        retired.append(key)
        #: BRIEF 552: a pass run again on a moved row writes each body once.
        if logged is not None:
            if key in logged:
                continue
            logged.add(key)
        append_ledger(store, LEDGER_SOURCE, {
            "event": "tombstone", "person": key, "why": "not_an_identity",
            "record": dict(record) if isinstance(record, Mapping) else record,
        }, writer=WRITER)
    if retired:
        state["people"] = people
        state["forgotten"] = sorted({*(state.get("forgotten") or ()), *retired})
    return retired


# ------------------------------------------------------------ familiarity


def _days_between(a: str | None, b: str) -> float:
    try:
        return max(0.0, (_dt.date.fromisoformat(b) - _dt.date.fromisoformat(str(a))).days)
    except (TypeError, ValueError):
        return 0.0


def familiarity_step(record: dict[str, Any], *, date: str, seen: bool) -> float:
    """s7: `+0.04·(1−f)` on a day seen, else decay to 0 at a 60-day half-life.

    Decay is measured from `familiarity_at` and the stamp advances, so two
    runs for the same target date compose exactly once -- the curiosity
    engine's "repeated commits compose EXACTLY, no double-counting" applied to
    the value D3 was corrupting.
    """
    value = as_float(record.get("familiarity"))
    elapsed = _days_between(record.get("familiarity_at") or date, date)
    if seen:
        value = value + FAMILIARITY_SEEN_STEP * (1.0 - value)
    elif elapsed > 0:
        value = value * half_life_scale(FAMILIARITY_HL_D, elapsed)
    record["familiarity"] = round(clamp(value, 0.0, 1.0), 4)
    record["familiarity_at"] = date
    return record["familiarity"]


def note_bump(record: dict[str, Any]) -> float:
    """s7: `+0.02·(1−f)` per note or fact."""
    value = as_float(record.get("familiarity"))
    record["familiarity"] = round(clamp(value + FAMILIARITY_NOTE_STEP * (1.0 - value),
                                        0.0, 1.0), 4)
    return record["familiarity"]


def warmth_step(record: dict[str, Any], *, date: str, delta: float = 0.0,
                opinions: Sequence[float] = ()) -> float:
    """s7: decay toward baseline, apply the clamped note delta, blend opinions.

    The blend is `0.8·warmth + 0.2·mean(stances)` over "active A3 opinion
    stances with subject == person, source ≠ c1" -- the loop guard. There is no
    opinions engine in this slice, so `opinions` is empty and the blend is
    skipped; the caller records that as a gap rather than pretending warmth is
    complete.
    """
    value = as_float(record.get("warmth"), WARMTH_BASELINE)
    elapsed = _days_between(record.get("warmth_at") or date, date)
    if elapsed > 0:
        value = WARMTH_BASELINE + (value - WARMTH_BASELINE) * half_life_scale(
            WARMTH_HALFLIFE_D, elapsed)
    if delta:
        value += clamp(delta, -WARMTH_NOTE_CLAMP, WARMTH_NOTE_CLAMP)
    if opinions:
        value = WARMTH_OPINION_KEEP * value + WARMTH_OPINION_BLEND * (
            sum(opinions) / len(opinions))
    record["warmth"] = round(clamp(value, -1.0, 1.0), 4)
    record["warmth_at"] = date
    return record["warmth"]


def status_for(record: Mapping[str, Any], *, date: str) -> str:
    """s7, `people.py:56-58,270-276`, in the order the rule tests them."""
    if record.get("name") == PRIMARY or record.get("status") == "primary":
        return "primary"
    absent = _days_between(record.get("last_seen") or date, date)
    if absent > DORMANT_ABSENT_DAYS:
        return "dormant"
    familiarity = as_float(record.get("familiarity"))
    if familiarity >= REGULAR_FAMILIARITY:
        return "regular"
    if familiarity >= OCCASIONAL_FAMILIARITY:
        return "occasional"
    return "new"


# ------------------------------------------------------------------ facts


def fact_salience(fact: Mapping[str, Any], *, date: str) -> float:
    """The provenance salience, decayed by the kind's half-life. Never below 0."""
    base = as_float(fact.get("salience"),
                    PROVENANCE_SALIENCE.get(str(fact.get("provenance")), 0.3))
    half_life = FACT_HALFLIFE_D.get(str(fact.get("kind")), FACT_HALFLIFE_D["event"])
    elapsed = _days_between(fact.get("last_confirmed") or fact.get("learned_at") or date, date)
    return round(base * half_life_scale(half_life, elapsed), 4)


def decay_facts(
    record: dict[str, Any], *, date: str, taste_words: Sequence[str] = (),
) -> list[dict[str, Any]]:
    """s7's fact decay, expiry, cap and their three exemptions.

    In order, because the rules put them in one: `valid_until` in the past is
    archived `expired` and "beats exemption"; a `stated` or `pinned` fact is
    exempt from decay; a fact below 0.15 is archived `decayed` "unless a word
    overlaps a taste target's key/label/keywords" ("shared-interest facts
    resist culling (M5)"); then the 50-fact cap archives the weakest
    non-stated, non-pinned as `capped`.
    """
    keep: list[dict[str, Any]] = []
    archived: list[dict[str, Any]] = []
    words = {slug(w) for w in taste_words if slug(w)}
    for fact in record.get("facts") or []:
        row = dict(fact)
        #: BRIEF 447: a copy of a fact the robot forgot or corrected goes to
        #: the archive under that word, ahead of everything else.
        if row.get("withdrawn") in FACT_WITHDRAWN:
            archived.append({**row, "archived_as": row["withdrawn"], "archived_on": date})
            continue
        valid_until = str(row.get("valid_until") or "")
        if valid_until and valid_until < date:
            archived.append({**row, "archived_as": "expired", "archived_on": date})
            continue
        exempt = row.get("pinned") or row.get("provenance") == "stated"
        salience = as_float(row.get("salience")) if exempt else fact_salience(row, date=date)
        row["salience"] = round(salience, 4)
        if not exempt and salience < FACT_ARCHIVE_FLOOR:
            text_words = {w for w in slug(row.get("text")).split() if len(w) > 2}
            if not (text_words & words):
                archived.append({**row, "archived_as": "decayed", "archived_on": date})
                continue
        keep.append(row)
    if len(keep) > FACTS_CAP:
        droppable = [f for f in keep
                     if not (f.get("pinned") or f.get("provenance") == "stated")]
        droppable.sort(key=lambda f: as_float(f.get("salience")))
        for fact in droppable[:len(keep) - FACTS_CAP]:
            keep.remove(fact)
            archived.append({**fact, "archived_as": "capped", "archived_on": date})
    record["facts"] = keep
    return archived


def add_fact(record: dict[str, Any], text: str, *, kind: str, provenance: str,
             date: str, source: str = "", pinned: bool = False,
             valid_until: str | None = None) -> dict[str, Any] | None:
    """s7: "adds deduped by text". Returns the row, or None when it is a dup."""
    body = truncate(str(text or "").strip(), 400)
    if not body:
        return None
    for existing in record.get("facts") or ():
        if slug(existing.get("text")) == slug(body):
            existing["last_confirmed"] = date
            return None
    record["_seq"] = as_int(record.get("_seq")) + 1
    kind = kind if kind in FACT_HALFLIFE_D else "event"
    provenance = provenance if provenance in PROVENANCE_SALIENCE else UNKNOWN_PROVENANCE
    row = {
        "id": f"{record.get('name')}-{record['_seq']}",
        "text": body,
        "kind": kind,
        "provenance": provenance,
        "salience": PROVENANCE_SALIENCE[provenance],
        "learned_at": date,
        "last_confirmed": date,
        "valid_until": valid_until,
        "source": source,
        "pinned": bool(pinned),
    }
    record.setdefault("facts", []).append(row)
    return row


def archive_facts(archive: dict[str, Any], name: str, rows: Sequence[Mapping[str, Any]]) -> None:
    """s7: the per-person archive, capped at 2000, oldest dropped."""
    if not rows:
        return
    store = dict(archive.get("archive") or {})
    kept = list(store.get(name) or []) + [dict(r) for r in rows]
    store[name] = kept[-ARCHIVE_CAP:]
    archive["archive"] = store


def archive_slice(archive: Mapping[str, Any], name: str, terms: Sequence[str]) -> list[dict]:
    """s7: "curator sees a keyword-relevance slice of 12"."""
    #: BRIEF 447: a fact he took back is not shown to the curator, which
    #: would otherwise read it as an archived fact worth restoring.
    rows = [r for r in (archive.get("archive") or {}).get(name) or []
            if r.get("archived_as") not in FACT_WITHDRAWN]
    keys = {w for term in terms for w in slug(term).split() if len(w) > 2}
    scored = []
    for row in rows:
        words = {w for w in slug(row.get("text")).split() if len(w) > 2}
        scored.append((len(words & keys), row))
    scored.sort(key=lambda item: -item[0])
    return [row for _, row in scored[:ARCHIVE_SLICE]]


def adopt_tool_facts(store: StoreLike, record: dict[str, Any], *, date: str) -> int:
    """`remember_fact`'s `state` rows, adopted into the person's L2 facts.

    `brain/tools/memory.py` writes `fact.<who>.<kind>.<slug>` with `{who,
    fact, kind, provenance, pin, valid_until}` -- "the grammar 6.4 will read",
    in its own words. This is 6.4 reading it: the model's own memory and the
    curator's are one tier, not two.

    BRIEF 447: a row not in force on `date` (`tool_fact_in_force`) is not
    adopted, and a copy already adopted of a retracted or superseded row is
    marked `withdrawn` so `decay_facts` archives it under that word.
    """
    name = str(record.get("name") or "")
    try:
        rows = store.query("state", where={"key": {"like": f"{FACT_KEY_PREFIX}{name}.%"}},
                           limit=200)
    except Exception:  # noqa: BLE001
        return 0
    added = 0
    for row in rows:
        payload = row.get("json")
        if not isinstance(payload, Mapping):
            continue
        if not tool_fact_in_force(payload, date=date):
            status = str(payload.get("status") or "")
            if status in FACT_WITHDRAWN:
                gone = slug(payload.get("fact"))
                for fact in record.get("facts") or ():
                    if slug(fact.get("text")) == gone:
                        fact["withdrawn"] = status
            continue
        made = add_fact(
            record, payload.get("fact"), kind=str(payload.get("kind") or "state"),
            provenance=str(payload.get("provenance") or "stated"), date=date,
            source="remember_fact", pinned=bool(payload.get("pin")),
            valid_until=payload.get("valid_until"),
        )
        added += 1 if made else 0
    return added


# ------------------------------------------------------------ live writes


@row_writer
def withdraw_fact(store: StoreLike, who: str, text: str, *, date: str,
                  status: str) -> int:
    """BRIEF 447: the adopted copy of a fact the robot forgot or corrected,
    moved to the person's archive under `status` at once.

    Without this the copy `adopt_tool_facts` made would stay in the record --
    and in the briefing's "He has told me:" lines -- until the next nightly.
    Moved, never deleted (`archived_as` is `retracted` or `superseded`).
    Returns how many copies moved.
    """
    if status not in FACT_WITHDRAWN:
        raise ValueError(f"status must be one of {FACT_WITHDRAWN}")
    key, gone = slug(who), slug(text)
    if not key or not gone:
        return 0
    state = load(store)
    people = dict(state.get("people") or {})
    record = people.get(key)
    if not isinstance(record, Mapping):
        return 0
    record = dict(record)
    facts = list(record.get("facts") or ())
    moved = [f for f in facts if isinstance(f, Mapping) and slug(f.get("text")) == gone]
    if not moved:
        return 0
    record["facts"] = [f for f in facts if f not in moved]
    people[key] = record
    state["people"] = people
    archive_onto(store, {key: [{**f, "archived_as": status, "archived_on": date}
                               for f in moved]})
    save(store, state)
    return len(moved)



@row_writer
def note(store: StoreLike, name: str, text: str, *, date: str, warmth: float = 0.0) -> bool:
    """A live note: the ring of 20, the familiarity bump, the warmth delta.

    Lifts a tombstone, as the rules' three explicit acts do
    (`people.py:188-205,639-653`).
    """
    key = slug(name)
    if not key:
        return False
    if is_stranger_key(name) or is_stranger_key(key):
        #: BRIEF 402: a note about a stranger's handle mints nothing and lifts no
        #: tombstone; the row says so, so the refusal is countable.
        append_ledger(store, LEDGER_SOURCE,
                      {"event": "note", "person": key, "date": date,
                       "minted": False, "why": "not_an_identity"}, writer=WRITER)
        return False
    state = load(store)
    state["forgotten"] = [n for n in (state.get("forgotten") or ()) if slug(n) != key]
    people = dict(state.get("people") or {})
    record = dict(people.get(key) or new_record(name, date=date))
    notes = list(record.get("notes") or [])
    notes.append({"at": date, "text": truncate(text, 400)})
    record["notes"] = notes[-NOTES_RING:]
    record["last_noted"] = date
    note_bump(record)
    warmth_step(record, date=date, delta=warmth)
    record["status"] = status_for(record, date=date)
    people[key] = record
    state["people"] = people
    save(store, state)
    append_ledger(store, LEDGER_SOURCE,
                  {"event": "note", "person": key, "date": date, "warmth": warmth},
                  writer=WRITER)
    return True


def forget(store: StoreLike, name: str, *, purge: bool = False, now: float | None = None,
           report: dict[str, Any] | None = None) -> bool:
    """s7: the whole person -- record and archive -- and a tombstone; and
    (TOPIC PAGES 3.5) their page, whether or not there was ever a record
    (someone only heard about has a page and no record), at once.

    The record half is its own guarded writer (`_forget_record`) and the page
    half another (`pages.forget_page`), run after it: BRIEF 550, the draft ran
    the page half inside the record's run, where a moved interests row re-ran
    the whole forget (a second `forget` ledger row). `now` is the caller's
    clock (the page's stamps); `report`, when given, is filled with what the
    page half did. Returns whether there was a record."""
    import time as _time

    existed = _forget_record(store, name, purge=purge)
    try:
        from . import pages

        done = pages.forget_page(store, slug(name),
                                 now=_time.time() if now is None else float(now))
    except Exception:  # noqa: BLE001 - the forgotten list stands; the nightly clears it
        log.warning("people: the forgotten person's page was not cleared", exc_info=True)
        done = {"page": False, "questions": [], "unlinked": [], "vector": False,
                "error": True}
    if report is not None:
        report.update(done)
    return existed


@row_writer
def _forget_record(store: StoreLike, name: str, *, purge: bool = False) -> bool:
    """`forget`'s record half: the record leaves `people`, the name goes on
    `forgotten`, the archive goes too when `purge`; one `forget` ledger row."""
    key = slug(name)
    state = load(store)
    people = dict(state.get("people") or {})
    existed = people.pop(key, None) is not None
    state["people"] = people
    state["forgotten"] = sorted({*(state.get("forgotten") or ()), key})
    save(store, state)
    if purge:
        archive_onto(store, {}, purge=[key])
    append_ledger(store, LEDGER_SOURCE, {"event": "forget", "person": key, "purged": purge},
                  writer=WRITER)
    return existed


# ------------------------------------------------------------------ seams


def seam_curiosity(store: StoreLike, record: Mapping[str, Any], *, date: str) -> str | None:
    """s7's C1→B2: a thin, recent, non-primary person seeds one question.

    "a non-primary person seen in the last 3 days with <3 facts and no
    `person:<name>` curiosity seeds one (salience 0.5, observe)". The row is
    `curiosity.<slug>` -- `note_curiosity`'s own key, because the store
    contract is explicit that "the model's questions and the mind's must be one
    set or `HOOKS:` shows half of them".
    """
    name = str(record.get("name") or "")
    if not name or name == PRIMARY:
        return None
    if _days_between(record.get("last_seen") or date, date) > SEAM_SEEN_DAYS:
        return None
    if len(record.get("facts") or ()) >= SEAM_MIN_FACTS:
        return None
    question = f"who is {record.get('display') or name}, really?"
    key = f"{CURIOSITY_KEY_PREFIX}{slug(question)}"
    try:
        if store.get("state", key):
            return None
        store.set("state", key, {"json": {
            "question": question,
            "topic": f"person:{name}",
            "why": "they have been around and I know almost nothing about them",
            "status": "open",
            "salience": SEAM_CURIOSITY_SALIENCE,
            "resolve_via": "observe",
            "origin": "people",
            "last_seen": date,
        }}, writer=WRITER)
    except Exception:  # noqa: BLE001 - a seam never costs the curator
        return None
    return key


# --------------------------------------------------------------- curation


def curate_messages(record: Mapping[str, Any], *, digest: Digest, note: str,
                    archive_rows: Sequence[Mapping[str, Any]]) -> list[dict[str, str]]:
    """s7's per-person prompt, and the `--from-digest` day context.

    "with `--from-digest` the day context is `Day:`+`Events:` from
    becoming.json plus that person's digest note", and the reason the day is
    given at all is recorded: "the SHARED day is general context, NOT
    necessarily about this person".
    """
    body = [
        f"Day: {digest.day_summary}",
        "Events: " + "; ".join(digest.events[:12]),
        f"About {record.get('display') or record.get('name')}: {note}",
        "",
        "What is known already:",
        *(f"- [{f.get('id')}] ({f.get('kind')}/{f.get('provenance')}) {f.get('text')}"
          for f in (record.get("facts") or ())),
    ]
    if archive_rows:
        body += ["", "Archived, for context only (do not re-add):",
                 *(f"- {f.get('text')}" for f in archive_rows)]
    body += ["", "Recent notes:",
             *(f"- {n.get('text')}" for n in (record.get("notes") or ())[-NOTES_KEEP:])]
    system = (
        "You keep one honest page per person. Add only what today actually"
        " shows, drop what is no longer true by id, and write a summary of at"
        f" most {SUMMARY_WORDS} words. The day is shared context and is not"
        " necessarily about this person."
    )
    return [{"role": "system", "content": system},
            {"role": "user", "content": "\n".join(body)}]


def apply_curation(record: dict[str, Any], payload: Mapping[str, Any], *,
                   date: str) -> tuple[int, list[dict[str, Any]]]:
    """s7: "adds deduped by text; dropped facts archived as `curated`;
    summary[:200]; notes trimmed to the last 3"."""
    added = 0
    for row in payload.get("add") or ():
        if not isinstance(row, Mapping):
            continue
        made = add_fact(record, row.get("text"), kind=str(row.get("kind") or "event"),
                        provenance=str(row.get("provenance") or "observed"), date=date,
                        source="curator")
        added += 1 if made else 0
    dropped_ids = {str(i) for i in (payload.get("drop") or ())}
    dropped: list[dict[str, Any]] = []
    if dropped_ids:
        keep = []
        for fact in record.get("facts") or ():
            if str(fact.get("id")) in dropped_ids:
                dropped.append({**fact, "archived_as": "curated", "archived_on": date})
            else:
                keep.append(fact)
        record["facts"] = keep
    summary = str(payload.get("summary") or "").strip()
    if summary:
        record["summary"] = truncate(summary, SUMMARY_CHARS)
    record["notes"] = list(record.get("notes") or ())[-NOTES_KEEP:]
    return added, dropped


def wants_model(record: Mapping[str, Any], *, date: str) -> bool:
    """s7: "only if they have notes, were seen in the last 2 days, or have no summary"."""
    if record.get("notes"):
        return True
    if not record.get("summary"):
        return True
    return _days_between(record.get("last_seen") or date, date) <= SEEN_RECENT_DAYS


# ------------------------------------------------------------- the faculty


def _nightly_pass(store: StoreLike, digest: Any, d: Digest, state: dict[str, Any],
                  memo: dict[str, Any], *, archive: Mapping[str, Any], day: str,
                  target_date: _date, tz: str, events: Mapping[str, Any],
                  taste_words: Sequence[str]) -> dict[str, Any]:
    """BRIEF 552: the nightly's change to the row it is handed (mutated in
    place). Runs again on a row that moved; every effect outside the row (a
    model call, a ledger row, a curiosity row) is done once and held in `memo`."""
    tombstone_strangers(store, state, logged=memo["tombstoned"])
    people = dict(state.get("people") or {})
    known = enrolled(store, state)
    seen = seen_on(store, target_date, tz=tz) | seen_live_on(state, target_date, tz=tz)
    tombstoned = {slug(n) for n in (state.get("forgotten") or ())}

    # Enrollment: a digest name is only admitted if perception knows it. "never
    # infer a visitor" is the digest prompt's rule; this is the store's.
    for name in d.names:
        key = slug(name)
        if key and key in known and key not in people:
            people[key] = new_record(name, date=day)
    for key in seen & known - tombstoned:
        if key not in people:
            people[key] = new_record(key, date=day)

    healthy = True
    curated: list[str] = []
    archived_of: dict[str, list[dict[str, Any]]] = {}
    for key, raw in list(people.items()):
        record = dict(raw)
        record.setdefault("name", key)
        if key in seen and str(record.get("last_seen") or "") < day:
            #: 392: only ever FORWARD -- the live writer may already have
            #: stamped today, and the target date is yesterday.
            record["last_seen"] = day
        familiarity_step(record, date=day, seen=key in seen)
        warmth_step(record, date=day)
        record["cadence_days"] = cadence_days(events.get(key, ()))
        adopt_tool_facts(store, record, date=day)
        archived = decay_facts(record, date=day, taste_words=taste_words)
        note_text = d.note_for(record.get("display") or key)
        if wants_model(record, date=day) and (note_text or d.day_summary or record.get("notes")):
            if key not in memo["curation"]:
                curate = curate_messages(
                    record, digest=d, note=note_text,
                    archive_rows=archive_slice(archive, key, [note_text]))
                payload, _why = call_json(
                    digest,
                    curate,
                    CURATE_SCHEMA, schema_name="person",
                    deadline_s=sized_deadline_s(curate, MODEL_MAX_TOKENS,
                                                floor=MODEL_TIMEOUT_S),
                    max_tokens=MODEL_MAX_TOKENS,
                    consumer="people.curate",
                    #: BRIEF 561: one call a person; a held call waits for the
                    #: hold to lift rather than losing that person's night.
                    wait_held=True,
                )
                memo["curation"][key] = payload
            payload = memo["curation"][key]
            if payload is None:
                healthy = False
            else:
                added, dropped = apply_curation(record, payload, date=day)
                archived += dropped
                curated.append(key)
                if added:
                    note_bump(record)
        archived_of[key] = list(archived)
        record["status"] = status_for(record, date=day)
        if key not in memo["seeds"]:
            memo["seeds"][key] = seam_curiosity(store, record, date=day)
        people[key] = record

    state["people"] = people
    state["version"] = STATE_VERSION
    return {"people": people, "seen": seen, "curated": curated, "healthy": healthy,
            "archived": archived_of,
            "seeds": [k for k in (memo["seeds"].get(p) for p in people) if k]}


def nightly(store: StoreLike, digest: Any, target_date: _date, *,
            tz: str = DEFAULT_TZ) -> dict[str, Any]:
    """s4.5's `relationships`: `people.py run --from-digest`, on the target date.

    The mechanical half always runs -- cadence, familiarity, warmth, fact
    decay, status -- and the model half is per person and optional: "people_run
    false if any person's model call failed; run continues mechanically",
    reason recorded as "degrades to decay-only".
    """
    day = target_date.isoformat()
    now = ref_epoch(target_date)
    d = Digest.of(store, digest, target_date)
    archive = load_archive(store)
    events = arrival_events(store, now=now)
    taste_words = _taste_words(store)
    #: BRIEF 552: THE PASS IS PUT ON THE ROW AS IT IS AT THE SAVE. The brain
    #: writes `mind.people` while this child spends minutes in model calls (a
    #: sighting, a note, a withdrawn fact), so the pass is one op on the row
    #: (`common.cas_update`): when the row moved, the mechanical half runs
    #: again on the row as it now is and the model half is NOT re-asked --
    #: each person's curation answer, the tombstone rows and the curiosity
    #: seeds are recorded the first time (`memo`) and only re-applied.
    memo: dict[str, Any] = {"curation": {}, "tombstoned": set(), "seeds": {}}
    out: dict[str, Any] = {}

    def op(state: dict[str, Any]) -> None:
        out.clear()
        out.update(_nightly_pass(store, digest, d, state, memo, archive=archive, day=day,
                                 target_date=target_date, tz=tz, events=events,
                                 taste_words=taste_words))

    written = cas_update(store, STATE, [op], writer=WRITER, shape=load_row)
    if written is None or not out:
        #: The give-up (an ERROR naming the row, in `cas_update`): nothing of
        #: the pass is written and the leg fails, to be retried for the date.
        return {"ok": False, "date": day,
                "error": f"state {STATE} could not be written (moved on every attempt)"}
    archive_onto(store, out["archived"])
    people, seen, curated, seeds = (out["people"], out["seen"], out["curated"],
                                    out["seeds"])
    healthy, tombstoned_now = out["healthy"], sorted(memo["tombstoned"])
    gap = "no opinions engine in this slice: the A3 warmth blend and the C1→A3 seam are skipped"
    record_gap(store, "relationships", gap)
    stamp_integrated(store, "relationships", now)
    append_ledger(store, LEDGER_SOURCE, {
        "event": "nightly", "date": day, "people": len(people),
        "seen": sorted(seen), "curated": curated, "seeds": seeds,
        "people_run": healthy, "tombstoned": tombstoned_now,
    }, writer=WRITER)
    return {"ok": True, "date": day, "people": len(people), "seen": sorted(seen),
            "curated": curated, "seeds": seeds, "people_run": healthy, "gap": gap,
            "tombstoned": tombstoned_now}


def _taste_words(store: StoreLike) -> list[str]:
    """The taste keys, labels and keywords the fact-decay exemption reads."""
    from . import taste as taste_engine

    words: list[str] = []
    state = taste_engine.load(store)
    for key, row in (state.get("targets") or {}).items():
        words.append(str(key))
        if isinstance(row, Mapping):
            words.append(str(row.get("label") or ""))
            words.extend(str(w) for w in (row.get("keywords") or ()))
    return words


def show(store: StoreLike, name: str) -> dict[str, Any]:
    """L1: the card. L3 is never in it -- "never auto-surfaced" (s7)."""
    record = (load(store).get("people") or {}).get(slug(name))
    if not isinstance(record, Mapping):
        return {}
    return {
        "name": record.get("name"),
        "display": record.get("display"),
        "status": record.get("status"),
        "familiarity": record.get("familiarity"),
        "warmth": record.get("warmth"),
        "summary": record.get("summary"),
        "cadence_days": record.get("cadence_days"),
        "last_seen": record.get("last_seen"),
        "facts": [f.get("text") for f in (record.get("facts") or ())],
    }


def register_faculties() -> None:
    from .nightly import Faculty, register

    #: Rule s4.4, becoming.py:307-322: the 900 s per-child wall cap. s7's 60 s
    #: (people.py:46-47) is the curator call deadline, MODEL_TIMEOUT_S here.
    register(Faculty(name="people", run=nightly, timeout_s=FACULTY_TIMEOUT_S,
                     deps=("becoming",), tier="a", priority=2, order=50))


__all__ = [
    "ARCHIVE_STATE",
    "CADENCE_WINDOW_DAYS",
    "FACTS_CAP",
    "FACT_HALFLIFE_D",
    "FACT_RETRACTED",
    "FACT_SUPERSEDED",
    "FACT_WITHDRAWN",
    "PRIMARY",
    "PROVENANCE_SALIENCE",
    "STATE",
    "TOLD_PROVENANCE",
    "add_fact",
    "adopt_tool_facts",
    "apply_curation",
    "archive_slice",
    "arrival_events",
    "cadence_days",
    "curate_messages",
    "decay_facts",
    "empty_state",
    "enrolled",
    "fact_key",
    "familiarity_step",
    "forget",
    "is_stranger_key",
    "key_slug",
    "load",
    "new_record",
    "nightly",
    "note",
    "record_key_for",
    "register_faculties",
    "save",
    "seam_curiosity",
    "seen_on",
    "show",
    "status_for",
    "tombstone_strangers",
    "told_about",
    "told_fact",
    "tool_fact_in_force",
    "warmth_step",
    "withdraw_fact",
]
