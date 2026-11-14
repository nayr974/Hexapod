"""BRIEF 456: the night leaves a note.

**WHAT THIS IS FOR.** `personality.md` section 4 (the inner life: what runs
between turns) and section 7 (becoming). When he leaves, the robot reads and
researches for about two hours and then sleeps; what the night produced reached
him only as scattered agenda items, an inner-life IDEA was gone six hours after
it was thought, and `faculties.ORDER["correspond"]` (70, 03:40, "the nightly
note") was a slot with no module. This module fills the slot.

**A GATHER, NOT A COMPOSITION.** `gather` reads the robot's own rows since his
last `person.leave` -- curiosities resolved with a source, goal steps taken,
interests that changed, facts remembered, IDEA and WONDER lines, the briefing's
story count -- and keeps each with its ledger row id. `render` turns the counts
into at most `SENTENCES_MAX` sentences BY TEMPLATE. No model is called anywhere
in this module, so the note cannot say a thing the rows do not.

**ONE ITEM, AND ITS SHELF ENDS ON HIS STATE, NOT A CLOCK.** The note is one
agenda item of origin `night` (`agenda.VALUE_BY_ORIGIN`: 9, a ritual's value,
so it clears the gate at his first look). THE RULING (2026-11-12): its shelf
ends `VISIT_SHELF_S` (six hours) after HIS FIRST VISIT following the night --
a clock's noon would have expired a note as he walked in after noon. While he
is away the end is `now + VISIT_SHELF_S`, re-derived by `agenda_items` (the
collect writer) on every collect, so it is never spent before he is back; his
first `person.enter` fixes it. An empty gather writes the state row and mints
nothing.

**WHAT IS NOT HERE: the brief's step (3)** (an IDEA minted in an absence
outliving six hours) was DROPPED by the same ruling: since brief 369 an IDEA
mints no agenda item, so there is no shelf to extend; the night's ideas reach
him through this note's gather instead.

**QUIET (459).** Nothing here speaks or moves. The note is an agenda item, and
its only way out is the moment's drain and the gate, both of which read
`RestScalar.quiet` already; the Self line is the prompt's, read only when he
is talking to it.

**THE WORDS LIVE IN THIS MODULE'S STATE ROW.** The item's `store_key` is
`STORE_KEY`; `residents.note_for_key` resolves it through `note_text` here, the
same join 219 built for a curiosity's question, so the agenda row carries no
sentence of its own.

**THE SOURCES.** A resolution with a source is 449's `inner_life.resolved`
row (the one ledger row `curiosity.resolve` gets on the search and look routes,
and on the turn route the inner life cites); a step is `goals.EVENT_STEP` and
451's daily `goals.step`; an interest change is 450's `interests.pass` row
(its `added`, `reinforced`, `revived` and `faded` counts), stamped by the
store's own `ts` column because its `at` is the target date's noon. Every
field is read with `.get`, and a name with no writer simply gathers nothing.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Mapping
from typing import Any

from . import agenda, goals
from .common import (
    DEFAULT_TZ,
    append_ledger,
    as_float,
    as_int,
    epoch,
    iso,
    local_date,
    read_state,
    slug,
    state_key,
    write_state,
)

log = logging.getLogger("mind.correspond")

#: The note as last gathered: `{date, since, since_row, until, created_ts,
#: returned_ts, things, counts, rows, gather, text, item}`.
STATE = "mind.correspond"
#: The item's `store_key`, VERBATIM the state key (`agenda.Item.store_key`).
STORE_KEY = state_key(STATE)
WRITER = "mind.correspond"
#: The agenda's own ledger source, as `topics.LEDGER_SOURCE` is: the note's one
#: row a night is about a want.
LEDGER_SOURCE = agenda.LEDGER_SOURCE
EVENT = "night.note"

ORIGIN = "night"
#: One subject for every night, so the id is stable and a second night of one
#: absence UPSERTS the note rather than listing two (`agenda.add`).
SUBJECT = "overnight note"
#: THE RULING: the shelf ends this long after his first visit following the
#: night (and, while he is still away, this long after the latest collect).
VISIT_SHELF_S = 6 * 3600.0
#: The brief's bound on the rendered text.
SENTENCES_MAX = 3
#: The raise reads the words through `residents.note_for_key`, which bounds
#: them at its own `NOTE_CHARS` (320); the render keeps to that. Held equal
#: by a test.
NOTE_CHARS = 320

#: Whose leaving and returning the note is measured by. `intentions.MINT_PERSON`,
#: repeated because that module's `_is_him` is private; held equal by a test.
PERSON = "ryan"
#: **DELIBERATE DUPLICATES**, as `becoming.PERSON_SIGHTING_EVENTS` and
#: `intentions.EV_ENTER`/`EV_LEAVE` are: `mind` imports neither `brain` nor
#: `perception`. Held equal to `intentions`' pair by a test.
PERCEPTION_SOURCE = "perception"
EV_ENTER = "person.enter"
EV_LEAVE = "person.leave"

#: `(source, event)` of each row the gather reads. The inner life's pass row
#: and its resolution row are `brain.mind_loop.inner_life`'s (`LEDGER_SOURCE`
#: `route`, `LEDGER_EVENT`); goals' step row is `goals.EVENT_STEP` on
#: `goals.LEDGER_SOURCE`; the briefing's is `briefing_summary` on
#: `briefing.LEDGER_SOURCE`. Spelled here because `brain` cannot be imported
#: and to keep this module's imports to the agenda; a test holds the `mind`
#: ones equal.
PASS_EVENT = ("route", "mind.inner_life")
#: BRIEF 449: the inner life's RESOLVE writes this row beside
#: `curiosity.resolve`, with the cited `source`; it is the night's only
#: resolution writer (the asked route needs his turn).
RESOLVED_EVENTS = (("route", "inner_life.resolved"),)
#: `goals.EVENT_STEP` (an enrichment plan's step) and BRIEF 451's
#: `goals.EVENT_DAILY_STEP` (a step a day on an active goal), by goals' own
#: names: `goals` is `mind`, so it is imported rather than respelled.
STEP_EVENTS = ((goals.LEDGER_SOURCE, goals.EVENT_STEP),
               (goals.LEDGER_SOURCE, goals.EVENT_DAILY_STEP))
#: BRIEF 450: `interests.PASS_EVENT` on `interests.LEDGER_SOURCE`, one row per
#: nightly pass (ORDER 44, before this one); the counts in `INTEREST_COUNTS`
#: (`interests.ADDED`, `REINFORCED`, `REVIVED`, `FADED`) are what changed in
#: it. Spelled here for the module's import reason; held equal by a test.
INTEREST_EVENTS = (("becoming", "interests.pass"),)
INTEREST_COUNTS = ("added", "reinforced", "revived", "faded")
BRIEFING_EVENT = ("integration", "briefing_summary")
#: The pass row's `effects` counts that are the note's (`deliver.INNER_LIFE_KINDS`).
KIND_REMEMBER = "REMEMBER"
KIND_IDEA = "IDEA"
KIND_WONDER = "WONDER"

#: The gather's kinds, in the order the text names them.
KINDS = ("resolved", "steps", "goals", "interests", "remembered", "ideas", "wonders",
         "stories")
#: BRIEF 471 (4): `goals.PASS_EVENT` on `goals.LEDGER_SOURCE`; a pass that
#: minted is the row the named goal cites. The titles are read off
#: `state.mind.goals` by their `goals.MINTED_AT_FIELD` (the run's clock).
GOAL_PASS_EVENT = (goals.LEDGER_SOURCE, goals.PASS_EVENT)
#: BRIEF 478 (3): the state row's, the outcome's and `night.note`'s flag for a
#: night with nothing of its own to say (no text, no item).
EMPTY_FIELD = "empty"
#: How many new goals or interests the note names by title.
NAMED_MAX = 2
#: BRIEF 471 (4): the note runs AFTER the two passes whose work it reports.
AFTER: tuple[str, ...] = ("interests", "goals")

#: One page of a ledger read and the most rows one event's read will walk,
#: newest first. A night is tens of rows of each; the cap bounds a fault.
PAGE = 200
SCAN_MAX = 2000
#: With no `person.leave` of his on the ledger the gather reads one day back.
FALLBACK_SINCE_S = agenda.DAY_S


# ------------------------------------------------------------- the ledger


def _is_him(payload: Mapping[str, Any]) -> bool:
    """`intentions._is_him`'s test: the roster key's name or the identity."""
    key = str(payload.get("key") or "")
    named = key.split(":", 1)[1] if key.startswith("id:") else ""
    return PERSON in (slug(named), slug(payload.get("identity")))


def _at(row: Mapping[str, Any], *, written: bool = False) -> float | None:
    """The row's instant: its payload's `at`, else the store's `ts` column.
    `written` reads the column alone (a row whose `at` is not its writing)."""
    payload = row.get("json")
    if not isinstance(payload, Mapping):
        return None
    if written:
        return epoch(row.get("ts"))
    return epoch(payload.get("at") or payload.get("ts") or row.get("ts"))


def _rows(store: Any, source: str, event: str, *, start: float,
          end: float, written: bool = False) -> list[dict[str, Any]]:
    """One event's rows with their stamp in `(start, end]`, oldest first.

    Walked newest first by row id, a page at a time, until a whole page is
    older than `start` or `SCAN_MAX` rows were read -- `becoming._object_rows`'
    walk. Each entry is the payload plus `_id` and `_at`. Never raises: a read
    that fails gathers nothing for that event.
    """
    found: list[dict[str, Any]] = []
    scanned, cursor = 0, None
    while scanned < SCAN_MAX:
        where: dict[str, Any] = {"source": source, "event": event}
        if cursor is not None:
            where["id"] = {"<": cursor}
        try:
            page = store.query("ledger", where=where, order="id desc", limit=PAGE)
        except Exception:  # noqa: BLE001 - a nightly read never kills the night
            log.warning("correspond: %s rows could not be read", event, exc_info=True)
            break
        if not page:
            break
        older = 0
        for row in page:
            at = _at(row, written=written)
            if at is None:
                continue
            if at <= start:
                older += 1
                continue
            if at <= end:
                found.append({**dict(row.get("json") or {}), "_id": row.get("id"),
                              "_at": at})
        scanned += len(page)
        cursor = page[-1].get("id")
        if older == len(page) or len(page) < PAGE or cursor is None:
            break
    found.sort(key=lambda r: (r["_at"], as_int(r.get("_id"))))
    return found


def last_leave(store: Any, *, now: float) -> tuple[float, int] | None:
    """His most recent `person.leave` at or before `now`: `(epoch, row id)`."""
    rows = [r for r in _rows(store, PERCEPTION_SOURCE, EV_LEAVE,
                             start=now - 30 * agenda.DAY_S, end=now) if _is_him(r)]
    if not rows:
        return None
    return float(rows[-1]["_at"]), as_int(rows[-1].get("_id"))


def first_enter_after(store: Any, since: float, *, now: float) -> float | None:
    """His first `person.enter` after `since` and at or before `now`, or None."""
    for row in _rows(store, PERCEPTION_SOURCE, EV_ENTER, start=since, end=now):
        if _is_him(row):
            return float(row["_at"])
    return None


# ---------------------------------------------------------------- the shelf


def shelf_end(*, created: float, back: float | None, now: float) -> float:
    """THE RULING: `VISIT_SHELF_S` after his first visit following the night.

    `back` is his first `person.enter` after the leave the note counts from,
    or None while he is away. A visit already under way when the note was made
    counts from the note (`created`), not from before it existed. Away, the end
    is `VISIT_SHELF_S` past `now`, so a collect always re-offers it unspent.
    """
    if back is None:
        return now + VISIT_SHELF_S
    return max(back, created) + VISIT_SHELF_S


# --------------------------------------------------------------- the gather


def gather(store: Any, *, since: float, until: float) -> dict[str, list[dict[str, Any]]]:
    """The night's own doings in `(since, until]`, each with its row id.

    `{kind: [{"id": ledger row id, "n": how many, ...}]}` for `KINDS`. A
    resolution counts only WITH A SOURCE; a pass row contributes one entry per
    kind it counted; the briefing contributes its newest row's headline count.
    """
    out: dict[str, list[dict[str, Any]]] = {kind: [] for kind in KINDS}
    for source, event in RESOLVED_EVENTS:
        for row in _rows(store, source, event, start=since, end=until):
            cited = str(row.get("source") or row.get("resolved_source") or "").strip()
            if not cited:
                continue
            out["resolved"].append({"id": row["_id"], "n": 1,
                                    "key": str(row.get("key") or "")})
    for source, event in STEP_EVENTS:
        for row in _rows(store, source, event, start=since, end=until):
            out["steps"].append({"id": row["_id"], "n": 1,
                                 "goal": str(row.get("goal") or "")})
    minted = [r for r in _rows(store, *GOAL_PASS_EVENT, start=since, end=until,
                               written=True) if as_int(r.get("minted")) > 0]
    if minted:
        titles = _new_goal_titles(store, since=since, until=until)
        out["goals"].append({"id": minted[-1]["_id"],
                             "n": len(titles) or sum(as_int(r.get("minted")) for r in minted),
                             "titles": titles})
    for source, event in INTEREST_EVENTS:
        for row in _rows(store, source, event, start=since, end=until, written=True):
            n = sum(as_int(row.get(name)) for name in INTEREST_COUNTS)
            if n > 0:
                entry: dict[str, Any] = {"id": row["_id"], "n": n}
                if as_int(row.get("added")) > 0:
                    entry["topics"] = _new_interest_topics(store, since=since, until=until)
                out["interests"].append(entry)
    for row in _rows(store, *PASS_EVENT, start=since, end=until):
        effects = row.get("effects")
        if not isinstance(effects, Mapping):
            continue
        for kind, name in (("remembered", KIND_REMEMBER), ("ideas", KIND_IDEA),
                           ("wonders", KIND_WONDER)):
            n = as_int(effects.get(name))
            if n > 0:
                out[kind].append({"id": row["_id"], "n": n})
    briefed = _rows(store, *BRIEFING_EVENT, start=since, end=until)
    if briefed:
        newest = briefed[-1]
        n = as_int(newest.get("headlines")) or as_int(newest.get("items"))
        if n > 0:
            out["stories"].append({"id": newest["_id"], "n": n})
    return out


def _new_goal_titles(store: Any, *, since: float, until: float) -> list[str]:
    """BRIEF 471 (4): the titles of goals a pass minted in `(since, until]`."""
    try:
        state = goals.load(store)
    except Exception:  # noqa: BLE001 - a read never costs the note
        log.warning("correspond: the goals row could not be read", exc_info=True)
        return []
    out = []
    for goal in (state.get(goals.ITEMS_MEMBER) or []):
        at = epoch(goal.get(goals.MINTED_AT_FIELD)) if isinstance(goal, Mapping) else None
        title = str(goal.get("title") or "").strip() if isinstance(goal, Mapping) else ""
        if at is not None and since < at <= until and title:
            out.append(title)
    return out


def _new_interest_topics(store: Any, *, since: float, until: float) -> list[str]:
    """BRIEF 471 (4): the topics of interests ADDED in `(since, until]`."""
    from . import interests

    try:
        state = interests.load(store)
    except Exception:  # noqa: BLE001 - a read never costs the note
        log.warning("correspond: the interests row could not be read", exc_info=True)
        return []
    out = []
    for entry in interests.entries(state):
        at = epoch(entry.get("created"))
        topic = str(entry.get("topic") or "").strip()
        if at is not None and since < at <= until and topic:
            out.append(topic)
    return out


def named(gathered: Mapping[str, Any], kind: str, member: str) -> list[str]:
    """The titles (goals) or topics (interests) the gather names, in order."""
    return [str(t) for e in (gathered.get(kind) or ()) for t in (e.get(member) or ())]


def counts_of(gathered: Mapping[str, Any]) -> dict[str, int]:
    return {kind: sum(as_int(e.get("n")) for e in (gathered.get(kind) or ()))
            for kind in KINDS}


def rows_of(gathered: Mapping[str, Any]) -> list[int]:
    """Every row id the gather cites, once each, ascending."""
    ids = {as_int(e.get("id")) for kind in KINDS for e in (gathered.get(kind) or ())
           if e.get("id") is not None}
    return sorted(ids)


def things_of(gathered: Mapping[str, Any]) -> int:
    """The Self line's `<n>`: the night's doings. The briefing's stories are
    the world's and not the robot's, so they are told and not counted."""
    counts = counts_of(gathered)
    return sum(n for kind, n in counts.items() if kind != "stories")


# --------------------------------------------------------------- the render


def _n(count: int, one: str, many: str) -> str:
    return f"{count} {one if count == 1 else many}"


def _join(parts: list[str]) -> str:
    if len(parts) <= 1:
        return "".join(parts)
    return ", ".join(parts[:-1]) + " and " + parts[-1]


def render(gathered: Mapping[str, Any]) -> str:
    """The note, at most `SENTENCES_MAX` sentences, by template. "" when empty.

    Sentence one is what the robot did, sentence two what it thought of and
    what the briefing holds. No row id is in the text (brief 472): the rows
    are cited on the state row's `rows`. Every number is a count of rows the
    gather holds.
    """
    counts = counts_of(gathered)
    rows = rows_of(gathered)
    if not rows:
        return ""
    did: list[str] = []
    if counts["resolved"]:
        did.append("settled " + _n(counts["resolved"], "question", "questions")
                   + " with a source")
    if counts["steps"]:
        did.append("took " + _n(counts["steps"], "step", "steps") + " on a goal")
    goal_titles = named(gathered, "goals", "titles")[:NAMED_MAX]
    if goal_titles:
        did.append("set myself " + ("a new goal, " if len(goal_titles) == 1 else "new goals, ")
                   + _join([f'"{t}"' for t in goal_titles]))
    elif counts["goals"]:
        did.append("set myself " + _n(counts["goals"], "new goal", "new goals"))
    topics = named(gathered, "interests", "topics")[:NAMED_MAX]
    if topics:
        did.append("took up " + _join([f'"{t}"' for t in topics]))
    elif counts["interests"]:
        did.append("changed " + _n(counts["interests"], "interest", "interests"))
    if counts["remembered"]:
        did.append("remembered " + _n(counts["remembered"], "fact", "facts"))
    thought: list[str] = []
    if counts["ideas"]:
        thought.append("had " + _n(counts["ideas"], "idea", "ideas"))
    if counts["wonders"]:
        thought.append("found " + _n(counts["wonders"], "new question", "new questions"))
    sentences: list[str] = []
    if did:
        sentences.append("While you were out I " + _join(did) + ".")
    second = ""
    if thought:
        second = ("I also " if did else "While you were out I ") + _join(thought)
    if counts["stories"]:
        told = "the briefing has " + _n(counts["stories"], "story", "stories")
        second = f"{second}, and {told}" if second else told[0].upper() + told[1:]
    if second:
        sentences.append(second + ".")
    #: BRIEF 472: THE TEXT NAMES THE THINGS, NEVER A ROW ID. It is what the
    #: robot means to SAY (`residents.note_for_key` -> `perform._want_of`), and
    #: "Rows 6057179." was spoken material; the citation is the state row's
    #: `rows` field, which `compose` writes beside this text.
    return " ".join(sentences[:SENTENCES_MAX])[:NOTE_CHARS].strip()


# ----------------------------------------------------------------- the item


def note(store: Any) -> dict[str, Any]:
    """The state row as it stands, or `{}`."""
    row = read_state(store, STATE)
    return dict(row) if isinstance(row, Mapping) else {}


def note_text(store: Any) -> str:
    """The note's words, for `residents.note_for_key`. "" for every miss."""
    text = note(store).get("text")
    return text.strip() if isinstance(text, str) else ""


def item_for(*, shelf_s: float) -> agenda.Item:
    """The one agenda item, with its shelf stated."""
    return agenda.Item(subject=SUBJECT, origin=ORIGIN, target=None,
                       best_moment=agenda.MOMENT_ANY, shelf_life_s=float(shelf_s),
                       why=ORIGIN, store_key=STORE_KEY)


IDENT = item_for(shelf_s=VISIT_SHELF_S).ident()


def _shelf_end(store: Any, row: dict[str, Any], *, now: float) -> float:
    """When the note's shelf ends (`shelf_end`), his return read off the ledger.

    His return is read once and kept on the state row (`returned_ts`), so the
    end stops rolling at the visit that fixed it.
    """
    created = as_float(row.get("created_ts"))
    back = as_float(row.get("returned_ts")) or None
    if back is None:
        back = first_enter_after(store, as_float(row.get("since")) or created, now=now)
        if back is not None:
            row["returned_ts"] = round(back, 3)
            write_state(store, STATE, row, writer=WRITER)
    return shelf_end(created=created, back=back, now=now)


def agenda_items(store: Any, *, now: float, tz: str = DEFAULT_TZ) -> list[agenda.Item]:
    """The collect writer: the note, re-offered with its shelf re-derived.

    `agenda.add` keeps the first `created_ts` and takes the new row's shelf,
    so offering `end - created_ts` is what moves the shelf's END to six hours
    after his return. Nothing is offered once that has passed, so the sweep's
    drop is not followed by a re-add (results 309's churn). `tz` is the
    collect's signature and unused: the shelf is his state's, not the clock's.
    """
    del tz
    row = note(store)
    created = as_float(row.get("created_ts"))
    if not created or as_int(row.get("things")) <= 0 or not row.get("text"):
        return []
    end = _shelf_end(store, row, now=now)
    if end <= now:
        return []
    return [item_for(shelf_s=end - created)]


# -------------------------------------------------------------- the nightly


def compose(store: Any, *, now: float, tz: str = DEFAULT_TZ, gap: str = "") -> dict[str, Any]:
    """Gather since his last leave, write the state row, mint the one item.

    A second night of ONE absence keeps the first night's `created_ts`: the
    item is the same want, upserted, and its age is measured from the row
    that first carried it. An empty gather writes the row with `things` 0 and
    mints nothing; so does a gather of the briefing alone (BRIEF 478: the row
    says `empty`, its text is "").
    """
    left = last_leave(store, now=now)
    since, since_row = (left if left is not None else (now - FALLBACK_SINCE_S, 0))
    prior = note(store)
    same_leave = as_float(prior.get("since")) == round(since, 3)
    carried = (as_float(prior.get("created_ts"))
               if as_int(prior.get("things")) > 0 and not prior.get("returned_ts")
               and same_leave else 0.0)
    #: HE CAME BACK TO THE LAST NOTE AND HAS NOT LEFT SINCE: that note's rows
    #: were its own, so this night reads only what came after it. Still away,
    #: the read stays whole and the one item is upserted with both nights.
    read_from = since
    if same_leave and prior.get("returned_ts"):
        read_from = max(since, as_float(prior.get("until")))
    gathered = gather(store, since=read_from, until=now)
    #: BRIEF 478 (3): A COUNT OF BRIEFING STORIES IS NOT A NOTE. 11-13's note
    #: (`night.note` 6189525) was "The briefing has 3 stories." and was offered
    #: as an agenda item. With nothing of the robot's own to say (`things_of`:
    #: no finding, step, new goal or interest, fact, idea or question) the
    #: night writes no text and mints no item, and its row says `empty`.
    empty = things_of(gathered) <= 0
    rows = [] if empty else rows_of(gathered)
    text = "" if empty else render(gathered)
    created = carried or now
    row: dict[str, Any] = {
        "date": local_date(now, tz), "since": round(since, 3),
        "since_row": since_row, "since_from": EV_LEAVE if left is not None else "day",
        "until": round(now, 3), "created_ts": round(created, 3), "returned_ts": None,
        "things": things_of(gathered) if rows else 0, "counts": counts_of(gathered),
        "rows": rows, "gather": {k: list(v) for k, v in gathered.items()},
        "text": text, "item": IDENT if rows else "", EMPTY_FIELD: empty,
        #: BRIEF 471 (3): what the night could not do, so an empty note after
        #: a failed night never reads as a quiet one.
        "gap": gap,
    }
    ok = write_state(store, STATE, row, writer=WRITER)
    out = {"ok": bool(ok), "things": row["things"], "rows": len(rows),
           "item": False, "at": iso(now), "gap": gap, EMPTY_FIELD: empty}
    if rows and text and ok:
        ref, created_item = agenda.offer(
            store, item_for(shelf_s=shelf_end(
                created=created, back=first_enter_after(store, since, now=now),
                now=now) - created), now=now)
        out["item"] = ref is not None
        out["created"] = bool(created_item)
    append_ledger(store, LEDGER_SOURCE, {
        "event": EVENT, "at": round(now, 3), "things": row["things"],
        "rows": len(rows), "item": bool(out["item"]), "gap": gap, EMPTY_FIELD: empty,
        **row["counts"]},
        writer=WRITER)
    return out


def gap_of(digest: Any) -> str:
    """BRIEF 471 (3): the night's gaps the note inherits, "" on a whole night.

    The pool's own dependency gaps (`Digest.gaps`: `interests` or `goals`
    failed, timed out, never ran) and the `gap` each of those passes put on
    its outcome (`Digest.upstream`), e.g. the goals call's deadline.
    """
    parts = [f"{k}: {v}" for k, v in sorted(dict(getattr(digest, "gaps", None) or {}).items())]
    upstream = getattr(digest, "upstream", None) or {}
    for name in AFTER:
        got = upstream.get(name) if isinstance(upstream, Mapping) else None
        why = str(got.get("gap") or "").strip() if isinstance(got, Mapping) else ""
        if why:
            parts.append(f"{name}: {why}")
    return "; ".join(parts)


def nightly(store: Any, digest: Any, target_date: Any) -> dict[str, Any]:
    """ORDER 70, the nightly note. Model-free: rows in, one row and one item out."""
    del target_date
    return compose(store, now=time.time(), gap=gap_of(digest))


def register_faculties() -> None:
    """The note, at `faculties.ORDER["correspond"]`. The name is plural
    (`motive_gains.register_faculties`' note).

    BRIEF 471 (4): `deps=AFTER`. It had none, on the reading that every row it
    gathers was the day's -- but the night's own `interests.pass` and goal
    mints are rows it gathers, and 462 B's note gathered at 08:45:00.4Z, 79 s
    before `interests` and 170 s before `goals` ended. Now it gathers after
    both, so the note can name the night's new interest or goal."""
    from .faculties import ORDER
    from .nightly import Faculty, register

    register(Faculty(name="correspond", run=nightly, timeout_s=60.0, deps=AFTER,
                     tier="a", priority=2, order=ORDER["correspond"]))


__all__ = [
    "AFTER",
    "EMPTY_FIELD",
    "EVENT",
    "GOAL_PASS_EVENT",
    "NAMED_MAX",
    "gap_of",
    "named",
    "EV_ENTER",
    "EV_LEAVE",
    "IDENT",
    "KINDS",
    "ORIGIN",
    "PERSON",
    "SENTENCES_MAX",
    "STATE",
    "STORE_KEY",
    "SUBJECT",
    "VISIT_SHELF_S",
    "WRITER",
    "agenda_items",
    "compose",
    "counts_of",
    "first_enter_after",
    "gather",
    "item_for",
    "last_leave",
    "nightly",
    "note",
    "note_text",
    "register_faculties",
    "render",
    "rows_of",
    "shelf_end",
    "things_of",
]
