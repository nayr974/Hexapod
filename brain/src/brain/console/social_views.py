"""The agenda, speaking up, addressing in full, and the questions kept for him.

BRIEF 649 SLICE 4, the plan's gaps 7.3, 7.4 and 7.10
(`docs/tasks/drafts/console-organism-refinement.md`). Four things the robot
does that the console showed as raw text in Settings > Health or not at all:
what it means to bring up, what it did unprompted and what it held or declined,
whether a line was for it, and the questions it keeps to put to him. One view
function per card, each reading a few `state` rows by exact key and the
`social` ledger through `ledger_views`' bounded reads (the existing event
index; no index and no migration here).

**EVERY NAME BELOW IS ITS WRITER'S, READ AT THE WRITER.** The plan's names
were leads, and four of them were wrong in ways a card built on them would
have shown for ever:

* `social.addressing`'s `since` and `spoke_at` are stamps on the GATE'S
  MONOTONIC CLOCK (`social/addressing.py:Addressing`), so "since when" cannot
  be read off the state row with a wall clock. The wall time a state was
  entered is the `ts` of the newest `social.addressing` TRANSITION row
  (`turn/gates.py`, which stamps it from its wall clock), and the seconds left
  in the reply window are the running process's alone
  (`/api/health`'s `brain.social.addressing.window_left_s`). The window's
  LENGTH is a constant and is served (`REPLY_WINDOW_S`).
* `social.question_left` is NOT the question holding the floor. It is the
  question the room last EMPTIED on (`social/question_floor.py:left`:
  `{turn_id, ts}`), which went back among the questions kept for him. Whether
  a question holds the floor is computed for each voice turn from the
  conversation's turns and stored in no row; the gate row of that turn
  carries the floor's word (`detail.addressing.question`).
* a curiosity's `held` (`mind/curiosity.py:HELD_FIELD`) is NOT "kept to ask
  him". It is brief 625's hold: at the last decay pass he could not be asked
  (nobody known in view, the mute on, or the robot resting), so the row's
  want and its age stood still. What makes a curiosity a question for him is
  its ROUTE (`mind/pursuit.py:route_of`, read from `resolve_via`).
* a `curiosity.answered` ledger row is NOT one answer. It is one JUDGEMENT of
  an exchange (`brain/mind_loop/curiosity_answers.py`, brief 638, on the
  `memory` source): whether his words answered any of the curiosities close
  to what was said, naming the ones they answered, the siblings that closed
  with them and the realizations they settled. A question he answered is the
  curiosity row itself, `status: resolved` with his turn as its
  `resolved_source` (`mind/curiosity.py:answered_by_him`). Both are served.

**THE CURIOSITY READ IS BRIEF 648'S.** `questions` reads the live rows and the
resolved rows through `mind.residents.curiosity_where` (the `curiosity_status`
expression column on migration 0028's index), each under a row cap it
reports, and never the whole `curiosity.` prefix.

**READ-ONLY, AND `mind.agenda.load` IS NOT CALLED.** `load` supersedes raw
items and SAVES on first touch; this module reads the row with `store.query`
and prices it with the agenda's pure functions (`by_want`, `due_refusal`,
`cooling_factor`), so the order and every "held by" are the decider's own
arithmetic and not a copy of it.

A SUMMARY CARD draws counts, labels and ages from these answers. The pages
may show the words (an agenda item's subject, a want, a question), as the
curiosity and domain pages have since 262; a `sentence` here is built from a
row's closed words and numbers only, never from a field that carries prose.
"""

from __future__ import annotations

import datetime as _dt
import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from . import ledger_views
from .domain_views import _arm_stamp, _epoch, _payload, _text_shape, scan_cap
from .errors import ConsoleError

log = logging.getLogger(__name__)

# ---- the names, each held equal to its writer's by test ---------------------
#: `tests/contract/test_console_social.py` holds every string below equal to
#: the constant of the module that writes it, so a renamed key or event fails
#: there and not as a card that went quietly empty.

#: `brain/social/rows.py:SOURCE`, which `mind/agenda.py:LEDGER_SOURCE`,
#: `mind/cooling.py:LEDGER_SOURCE` and `brain/mind_loop/say.py` all write to.
SOURCE = "social"
#: `brain/turn/gates.py:LEDGER_SOURCE` and the `kind` its `_record` writes.
GATE_SOURCE = "gateway"
GATE_KIND = "gate"

#: `mind/agenda.py:STATE`.
AGENDA_STATE = "mind.agenda"
#: What became of a raise: `agenda.raised` (`social/perform.py`),
#: `agenda.declined` (`social/decide.py`), the family's `agenda.taken_up` and
#: `agenda.family_cooled` (`agenda.apply_settled`, `agenda.take_up`), and the
#: response watcher's `agenda.answered` and `agenda.cooled`
#: (`mind/cooling.py:settle`).
AGENDA_RAISE_EVENTS = ("agenda.raised", "agenda.declined", "agenda.taken_up",
                       "agenda.family_cooled", "agenda.answered", "agenda.cooled")
#: An item's own life (`agenda.log_lifecycle`, `agenda._log_family`).
AGENDA_LIFE_EVENTS = ("agenda.created", "agenda.expired", "agenda.superseded",
                      "agenda.reopened", "agenda.moment_any")
#: `mind/say.py:EVENT`: one row per time it was asked what it wants to say.
SAY_EVENT = "mind.say"
AGENDA_COUNTED = ("agenda.created", "agenda.raised", "agenda.taken_up",
                  "agenda.declined", "agenda.expired", SAY_EVENT)

#: `brain/social/rows.py:MOMENT_STATE`, `moment.py:DECLINES_STATE`,
#: `last_bid.py:STATE_KEY`, `own_line.py:STATE_KEY`.
MOMENT_STATE = "social.moment"
DECLINES_STATE = "social.declines"
LAST_BID_STATE = "social.last_bid"
OWN_LINE_STATE = "social.own_line"
#: `rows.ACT`, `rows.OUTCOME`, `rows.SUBMIT`, `rows.INITIATE`: the four rows
#: the path from an occasion to a spoken line writes.
ACT_EVENT = "social.act"
OUTCOME_EVENT = "social.outcome"
SUBMIT_EVENT = "social.submit"
INITIATE_EVENT = "social.initiate"
DECISION_EVENTS = (ACT_EVENT, OUTCOME_EVENT, SUBMIT_EVENT, INITIATE_EVENT)
#: `brain/row_keys.py:DECISION_EVENT`: the small decision model's row.
SNAP_EVENT = "social.decision"
#: `rows.OPENNESS_ROW`.
OPENNESS_EVENT = "social.openness"
#: BRIEF 632: `mind/engagement.py:STATE` and `EVENT`: the level of a lively
#: exchange, and one row per thing that moved it.
ENGAGEMENT_STATE = "mind.engagement"
ENGAGEMENT_EVENT = "social.engagement"
#: BRIEF 695: `body/mute.py:MUTE_STATE_KEY`, the mute's one row; its
#: `updated_at`, when it reads unmuted, is the unmute the damper fades from.
MUTE_STATE = "mute"

#: `rows.ADDRESSING_KEY` (the state key and the transition row's event are one
#: literal on purpose), `question_floor.LEFT_STATE_KEY` (and its event),
#: `rows.DISMISSAL_EVENT`.
ADDRESSING_STATE = "social.addressing"
ADDRESSING_EVENT = "social.addressing"
QUESTION_LEFT_STATE = "social.question_left"
QUESTION_LEFT_EVENT = "social.question_left"
DISMISSAL_EVENT = "social.dismissal"
ADDRESSING_COUNTED = (ADDRESSING_EVENT, DISMISSAL_EVENT, QUESTION_LEFT_EVENT)

#: `brain/mind_loop/curiosity_answers.py:LEDGER_EVENT`, on
#: `mind/curiosity.py:LEDGER_SOURCE`: one row per judgement of an exchange.
ANSWERED_SOURCE = "memory"
ANSWERED_EVENT = "curiosity.answered"

# ---- the bounds --------------------------------------------------------------

#: Rows of one list on one page, and the most a caller may ask for.
ROWS_DEFAULT = 40
ROWS_MAX = 200
#: The count window in UTC days, as `/api/ledger`'s `days`.
DAYS_DEFAULT = 7
DAYS_MAX = ledger_views.DAYS_MAX
#: The newest gate rows the day's taken and dropped are counted among. One
#: row a gated voice turn; past this many in a day the counts are floors.
GATE_COUNT_ROWS = 1000
#: Families and cooled topics listed, newest first. `agenda.FAMILIES_CAP`
#: keeps 256 in the row; a page reads the newest of them.
FAMILIES_SHOWN = 60
#: Live and resolved curiosity rows read, each through 648's index. 351 were
#: live and about 280 resolved on gx10-1 2026-11-26.
CURIOSITY_SCAN = 2000


@dataclass(frozen=True)
class Ask:
    """One validated request: rows a list, and days a count."""

    limit: int = ROWS_DEFAULT
    days: int = DAYS_DEFAULT


def _whole(params: Mapping[str, Any], name: str, default: int, most: int) -> int:
    text = "" if params.get(name) is None else str(params.get(name)).strip()
    if not text:
        return default
    try:
        value = int(text)
    except ValueError:
        raise ConsoleError(400, f"{name} must be a whole number",
                           {name: text[:32], "min": 1, "max": most}) from None
    if not 1 <= value <= most:
        #: Echoed as it was typed and cut: Python reads an integer thousands
        #: of digits long, and a refusal is no place to print one back.
        raise ConsoleError(400, f"{name} is out of range",
                           {name: text[:32], "min": 1, "max": most})
    return value


def parse(params: Mapping[str, Any]) -> Ask:
    """`limit` and `days`, validated. Raises `ConsoleError(400)`; reads nothing."""
    return Ask(limit=_whole(params, "limit", ROWS_DEFAULT, ROWS_MAX),
               days=_whole(params, "days", DAYS_DEFAULT, DAYS_MAX))


# ---- small readers -----------------------------------------------------------


def _now(now: float | None) -> float:
    return float(now if now is not None else _dt.datetime.now(_dt.UTC).timestamp())


def _stamp(now: float) -> str:
    return (_dt.datetime.fromtimestamp(now, _dt.UTC)
            .isoformat(timespec="milliseconds").replace("+00:00", "Z"))


def _num(value: Any) -> float | None:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    return None


def _age(at: Any, now: float) -> float | None:
    """Seconds since `at`, an epoch number or an ISO stamp. None: no stamp."""
    when = _num(at)
    if when is None:
        when = _epoch(at)
    return None if when is None else round(max(0.0, now - when), 1)


def _label(value: Any, limit: int = 48) -> str | None:
    """A closed word of the code's (a kind, a reason, a roster key), or None:
    a string with no whitespace in it and no longer than a word is."""
    if isinstance(value, str) and 0 < len(value) <= limit and not any(c.isspace() for c in value):
        return value
    return None


def _states(store: Any, keys: Sequence[str],
            absent: dict[str, str]) -> dict[str, dict[str, Any]]:
    """`{key: the state row}` for the keys that have one, in ONE query."""
    try:
        rows = store.query("state", where={"key": list(keys)})
    except Exception:  # noqa: BLE001 - a view shows what it can and says the rest
        log.warning("console: the state rows %s could not be read", keys, exc_info=True)
        absent["_table.state"] = "the `state` table could not be read"
        return {}
    return {str(row.get("key")): row for row in rows}


def _events(store: Any, events: Sequence[str], limit: int, absent: dict[str, str],
            name: str, source: str = SOURCE) -> list[dict[str, Any]] | None:
    """The newest `limit` rows of `source` (the `social` ledger unless named)
    across `events`, or None with its reason."""
    try:
        return ledger_views.event_rows(store, source, events, limit)
    except Exception:  # noqa: BLE001 - one list failing leaves the others
        log.warning("console: the %s rows could not be read", name, exc_info=True)
        absent[name] = "the ledger could not be read for these rows"
        return None


def _counts(store: Any, events: Sequence[str], days: int, now: float, *,
            robot_day: bool = False) -> dict[str, Any]:
    return ledger_views.counts(store, SOURCE, events, days, now=now, robot_day=robot_day)


def _today(counts: Mapping[str, Any], event: str) -> int | None:
    got = (counts.get("events") or {}).get(event)
    return got.get("today") if isinstance(got, Mapping) else None


def _newest_age(counts: Mapping[str, Any], event: str) -> float | None:
    got = (counts.get("events") or {}).get(event)
    return got.get("newest_age_s") if isinstance(got, Mapping) else None


def _listed(pairs: Mapping[str, Any] | None) -> str:
    """`{reason: n}` as `reason x2, other x1`: closed words, and counts above
    zero (an occasion row spells out the reasons that did not occur)."""
    if not isinstance(pairs, Mapping):
        return ""
    return ", ".join(f"{key} ×{n}" for key, n in sorted(pairs.items())
                     if _label(key) and isinstance(n, int) and not isinstance(n, bool) and n > 0)


# ---- Think: the agenda -------------------------------------------------------


def _agenda_item(agenda_mod: Any, ref_for: Any, state: Mapping[str, Any],
                 row: Mapping[str, Any], now: float,
                 worth_state: Mapping[str, Any] | None = None,
                 yield_state: Mapping[str, Any] | None = None) -> dict[str, Any] | None:
    item = agenda_mod.from_row(row)
    if item is None:
        return None
    ident = str(row.get("id") or item.ident())
    factor = agenda_mod.cooling_factor(state, row, now=now)
    created = _num(row.get("created_ts"))
    #: THE DECIDER'S OWN TEST, asked at the item's own moment with its own
    #: person present, so what comes back is what holds the ITEM down (its
    #: age, a raise's pressure, its family) and never "the moment has not come"
    #: or "he is not here", which every waiting item shares.
    held_by = agenda_mod.due_refusal(
        state, row, now=now, moment=item.best_moment,
        present=(item.target,) if isinstance(item.target, str) else ())
    standing = ("superseded" if held_by == agenda_mod.DUE_SUPERSEDED
                else "expired" if held_by == agenda_mod.DUE_EXPIRED
                else "held" if held_by else "waiting")
    family = str(row.get(agenda_mod.FAMILY_FIELD) or "")
    superseded = row.get(agenda_mod.SUPERSEDED_FIELD)
    shelf_left = None
    if created is not None and not item.until_told:
        shelf_left = round(max(0.0, item.shelf - (now - created)), 1)
    return {
        "id": ident,
        #: `candidates.ref_for(ident)`: what a `social` ledger row carries as
        #: `agenda_ref`, so a page can say which item a raise was of.
        "ref": ref_for(ident),
        "subject": item.subject,
        "origin": item.origin,
        "target": item.target,
        "best_moment": item.best_moment,
        "value": round(float(item.value), 4),
        "cooling": round(float(factor), 4),
        #: `by_want`'s own key: the value times its cooling now.
        "want": round(float(item.value) * float(factor), 4),
        #: The want over its origin's own value (`agenda.item_want`), which is
        #: what a raise's pressure is compared with.
        "want_ratio": round(float(agenda_mod.item_want(state, row, now=now)), 4),
        "raise_pressure": round(float(agenda_mod.raise_pressure(state, row, now=now)), 4),
        "obligation": bool(item.obligation),
        "must_by_in_s": (None if item.must_by is None
                         else round(float(item.must_by) - now, 1)),
        "why": item.why,
        "store_key": item.store_key,
        "family": family,
        "created_age_s": _age(created, now),
        "shelf_life_s": round(float(item.shelf), 1),
        "shelf_left_s": shelf_left,
        "until_told": bool(item.until_told),
        "raised_age_s": _age(agenda_mod.raised_at(state, ident), now),
        "raised_day": agenda_mod.raised_day(state, ident) or None,
        "immediate": item.immediate or None,
        "superseded": (str(superseded) if superseded else None),
        "standing": standing,
        "held_by": held_by or None,
        #: BRIEF 668: what the item stands on (scene line, close look, his
        #: words, reading, its own thought) and what its close look found.
        **_ground(state, row, now),
        #: BRIEF 711: its kind, a passing moment's shelf, the joins score
        #: with its why, and the kind's standing: what scales its value
        #: before the affect does. None for an item with no curiosity.
        "worth": _worth(row, worth_state, now),
        #: BRIEF 712: its record's recent yield (passes in the ring, those
        #: since the last new one, that one's newness) and the factor it puts
        #: on the value, beside the worth. None for an item on no worked record.
        "yield": _yield(row, yield_state),
    }


def _yield(row: Mapping[str, Any], yield_state: Mapping[str, Any] | None) -> dict[str, Any] | None:
    from mind import recent_yield

    return recent_yield.of_item(row, yield_state)


def _worth(row: Mapping[str, Any], worth_state: Mapping[str, Any] | None,
           now: float) -> dict[str, Any] | None:
    from mind import worth

    got = worth.factor(row, worth_state, now=now)
    if got is None:
        return None
    left = None
    if got["kind"] == worth.PASSING and got["age_s"] is not None:
        left = round(max(0.0, worth.let_go_s(row) - got["age_s"]), 1)
    return {**got, "let_go_in_s": left,
            "half_life_s": worth.half_life_s(row) if got["kind"] == worth.PASSING else None}


#: BRIEF 711: how many brush-offs the page's damping line is stated for.
DAMPING_BRUSH_OFFS = 2


def _damping() -> dict[str, Any]:
    """BRIEF 711: the standing a kind reaches after `DAMPING_BRUSH_OFFS`
    brush-offs and nothing else, computed by `worth.standing` over the
    welcome prior (`receptivity.PRIOR_ALPHA`/`PRIOR_BETA`), never typed."""
    from mind import receptivity, worth

    kind = worth.KINDS[0]
    got = worth.standing({worth.KINDS_KEY: {kind: {"losses": float(DAMPING_BRUSH_OFFS)}}}, kind)
    return {"brush_offs": DAMPING_BRUSH_OFFS, "factor": got["factor"], "mean": got["mean"],
            "prior_alpha": receptivity.PRIOR_ALPHA, "prior_beta": receptivity.PRIOR_BETA}


def _kinds(worth_state: Mapping[str, Any] | None) -> list[dict[str, Any]]:
    """BRIEF 711 (c): each kind's learned standing for him, with its evidence."""
    from mind import worth

    return [worth.standing(worth_state, kind) for kind in worth.KINDS]


def _ground(state: Mapping[str, Any], row: Mapping[str, Any], now: float) -> dict[str, Any]:
    from mind import sighting

    look = sighting.look_of(state, row) if sighting.is_scene(row) else None
    return {
        "ground": sighting.ground_label(state, row) or None,
        "thing": (str(row.get(sighting.THING_FIELD) or "") or None),
        "look": None if not look else {
            "outcome": look.get("outcome"), "seen": look.get("seen") or None,
            "age_s": _age(_num(look.get("at")), now)},
    }


def _looks(state: Mapping[str, Any], now: float, limit: int) -> list[dict[str, Any]]:
    """BRIEF 668: every close look taken for an item, newest first -- kept
    after its item has left (a misreading closes the item, never the look)."""
    from mind import sighting

    out = [{"key": str(key), "thing": look.get("thing") or None,
            "outcome": look.get("outcome"), "seen": look.get("seen") or None,
            "age_s": _age(_num(look.get("at")), now), "at": _num(look.get("at"))}
           for key, look in sighting.looks(state).items() if isinstance(look, Mapping)]
    out.sort(key=lambda r: -(r["at"] or 0.0))
    return out[:limit]


def _families(agenda_mod: Any, state: Mapping[str, Any], now: float) -> dict[str, Any]:
    table = state.get(agenda_mod.FAMILIES_KEY)
    table = table if isinstance(table, Mapping) else {}
    rows = []
    for family, fam in table.items():
        if not isinstance(fam, Mapping):
            continue
        until = _num(fam.get("until"))
        rows.append({
            "family": str(family),
            "state": _label(fam.get("state")),
            "step": fam.get("step") if isinstance(fam.get("step"), int) else None,
            "days": fam.get("days") if isinstance(fam.get("days"), int) else None,
            "raises": fam.get("raises") if isinstance(fam.get("raises"), int) else None,
            "raised_age_s": _age(fam.get("raised_ts"), now),
            "taken_up_age_s": _age(fam.get("taken_up_ts"), now),
            "until_in_s": (None if until is None or until <= now else round(until - now, 1)),
            "pressure": round(float(agenda_mod.family_pressure(state, str(family), now=now)), 4),
            #: Does it hold an item of plain want down NOW (`family_blocked`)?
            "holds": bool(agenda_mod.family_blocked(
                state, {agenda_mod.FAMILY_FIELD: str(family)}, now=now)),
        })
    rows.sort(key=lambda r: (r["raised_age_s"] is None, r["raised_age_s"] or 0.0))
    return {"total": len(rows), "holding": sum(1 for r in rows if r["holds"]),
            "rows": rows[:FAMILIES_SHOWN],
            "cap": scan_cap("FAMILIES_SHOWN", FAMILIES_SHOWN, len(rows))}


def _cooling(cooling_mod: Any, state: Mapping[str, Any], now: float) -> dict[str, Any]:
    table = state.get(cooling_mod.STATE_KEY)
    table = table if isinstance(table, Mapping) else {}
    rows = []
    for key, row in table.items():
        if not isinstance(row, Mapping):
            continue
        factor = cooling_mod.factor(state, str(key), now=now)
        unanswered = row.get("unanswered") if isinstance(row.get("unanswered"), int) else 0
        if factor >= 1.0 and not unanswered:
            continue
        rows.append({"topic_key": str(key), "factor": round(float(factor), 4),
                     "unanswered": unanswered,
                     "cooled_age_s": _age(row.get("cooled_ts"), now)})
    rows.sort(key=lambda r: r["factor"])
    pending = state.get(cooling_mod.PENDING_KEY)
    return {"cooled": len(rows), "rows": rows[:FAMILIES_SHOWN],
            #: Raises whose reply window has not been judged yet.
            "pending": len(pending) if isinstance(pending, list) else 0}


def agenda(store: Any, *, limit: int = ROWS_DEFAULT, days: int = DAYS_DEFAULT,
           now: float | None = None) -> dict[str, Any]:
    """What it means to bring up: every item in the decider's order, what was
    raised and how he answered, and what is cooling. The plan's 7.3."""
    from mind.candidates import ref_for

    from mind import agenda as agenda_mod
    from mind import cooling as cooling_mod
    from mind import worth as worth_mod

    now = _now(now)
    absent: dict[str, str] = {}
    from mind import recent_yield as yield_mod

    read = _states(store, (AGENDA_STATE, worth_mod.STATE, yield_mod.STATE), absent)
    row = read.get(AGENDA_STATE)
    state = _payload(row) if row else {}
    worth_row = read.get(worth_mod.STATE)
    worth_state = _payload(worth_row) if worth_row else {}
    yield_row = read.get(yield_mod.STATE)
    yield_state = _payload(yield_row) if yield_row else {}
    items: list[dict[str, Any]] = []
    if "_table.state" in absent:
        absent["items"] = absent["_table.state"]
    elif not row:
        absent["items"] = (
            "state mind.agenda has no row yet: nothing has collected an agenda "
            "item in this store (the collection is the `mind_agenda` job, which "
            "is registered only where the robot may speak up)")
    elif not isinstance(state.get("items"), list):
        absent["items"] = "state mind.agenda carries no `items` list"
    else:
        listed = [r for r in state["items"] if isinstance(r, Mapping)]
        try:
            #: `agenda.by_want`: `due`'s own order, for every reader of the list.
            for item_row in agenda_mod.by_want(state, listed, now=now):
                shaped = _agenda_item(agenda_mod, ref_for, state, item_row, now,
                                      worth_state, yield_state)
                if shaped is not None:
                    items.append(shaped)
        except Exception:  # noqa: BLE001 - an item the mind cannot price is said, not hidden
            log.warning("console: the agenda could not be priced", exc_info=True)
            items = []
            absent["items"] = "the agenda's items could not be priced by `mind.agenda`"
    by_standing = {name: sum(1 for i in items if i["standing"] == name)
                   for name in ("waiting", "held", "superseded", "expired")}
    waiting = [i for i in items if i["standing"] == "waiting"]
    families = {"total": 0, "holding": 0, "rows": [],
                "cap": scan_cap("FAMILIES_SHOWN", FAMILIES_SHOWN, 0)}
    cooling = {"cooled": 0, "rows": [], "pending": 0}
    if row and "items" not in absent:
        try:
            families = _families(agenda_mod, state, now)
            cooling = _cooling(cooling_mod, state, now)
        except Exception:  # noqa: BLE001
            log.warning("console: the agenda's families could not be read", exc_info=True)
            absent["families"] = "the family and cooling tables could not be read"
    counts = _counts(store, AGENDA_COUNTED, days, now)
    return {
        "ts": _stamp(now),
        "row_age_s": _age((row or {}).get("updated_at") or (row or {}).get("ts"), now),
        "summary": {
            "n": None if "items" in absent else len(items),
            **{name: (None if "items" in absent else n) for name, n in by_standing.items()},
            #: The top of the decider's order among what could be raised.
            "strongest_want": waiting[0]["want"] if waiting else None,
            "strongest_origin": _label(waiting[0]["origin"]) if waiting else None,
            "oldest_age_s": max((i["created_age_s"] or 0.0 for i in waiting), default=None),
            "last_raised_age_s": _newest_age(counts, "agenda.raised"),
            "raised_today": _today(counts, "agenda.raised"),
            "taken_up_today": _today(counts, "agenda.taken_up"),
            "created_today": _today(counts, "agenda.created"),
            "asked_today": _today(counts, SAY_EVENT),
        },
        "items": items,
        "families": families,
        "cooling": cooling,
        "looks": _looks(state, now, limit) if isinstance(state, Mapping) else [],
        #: BRIEF 711 (c): each kind's standing for him.
        "kinds": _kinds(worth_state),
        #: BRIEF 711: what two brush-offs do to a kind, from the code's own prior.
        "kinds_damping": _damping(),
        "raised": _events(store, AGENDA_RAISE_EVENTS, limit, absent, "raised"),
        "lifecycle": _events(store, AGENDA_LIFE_EVENTS, limit, absent, "lifecycle"),
        "say": _events(store, (SAY_EVENT,), limit, absent, "say"),
        #: BRIEF 716 (d): each record his words closed, with his words.
        "closed_by_him": _events(store, (agenda_mod.EVENT_CLOSED_BY_HIM,), limit, absent,
                                 "closed_by_him"),
        "counts": counts,
        "limit": limit,
        "order": "the decider's: `mind.agenda.by_want`, value times cooling now, "
                 "an obligation first at equal value",
        "absent": absent,
    }


# ---- Think: speaking up ------------------------------------------------------

#: BRIEF 649 SLICE 7 (the plan's section 5, "is it pestering or welcome?"):
#: how many of the newest `social.outcome` rows the score reads. An act has
#: at most one outcome, and the window is `days`, so this is weeks of them;
#: a window that runs past it is a floor and says so.
SCORE_ROWS = 400

#: An act's kind (`rows.ACT_KINDS`) as a person says it.
ACT_WORDS = {"glance": "a glance", "emotion": "an emotion", "composed": "a composed gesture",
             "remark": "a spoken line", "open": "an opening line", "mull": "a mull"}
#: BRIEF 690 (1): a spoken act's words outcome (`l4.OUTCOMES`), as a person
#: says it.
WORDS_OUTCOME_WORDS = {
    "spoken": "it was said", "silent": "it chose to stay silent",
    "instead": "it chose a smaller act instead", "aborted": "it was cut off before a word",
    "error": "the words call failed", "echo": "it restated an instruction, so nothing was said",
    "dropped_unspeakable": "the line was dropped unspoken",
    "refused": "no words were asked for",
    "barged": "he spoke over it before it was said"}
#: `rows.OUTCOME_VERDICTS`.
VERDICT_WORDS = {"positive": "he took it well", "neutral": "it drew nothing",
                 "negative": "he did not welcome it"}
#: The standings a decision row is given: the brief's three, an outcome (a
#: verdict on an act, which is none of them) and an occasion nothing was
#: offered at.
STANDINGS = ("acted", "held", "declined", "outcome", "idle")


#: BRIEF 707: how much of a taste's record key or opinion is shown.
TASTE_OF_CHARS = 60


def _whence(source: str, of: str) -> str:
    """BRIEF 707: the taste says where it came from: its record (by key), the
    opinion it was matched to, `none`, `unmeasured`, or the fault `no source`."""
    source, of = source[:16], of[:TASTE_OF_CHARS]
    if of and source == "opinion":
        of = f"\u201c{of}\u201d"
    return f" ({source} {of})" if source and of else f" ({source})" if source else ""


def _arithmetic(choice: Any) -> str:
    """BRIEF 698b: one choice of an occasion row (`moment.choice_of`) as the
    gate weighed it: the value before and after the affect product, want and
    floor, the product's mood, need and taste terms with the need's and the
    taste's sources, and why it applied (or which exemption held). A row from
    698 to 698b carries `gain_terms` and shows them as the gain they were; a
    row from before 698 has no terms and shows none. "" with no numbers."""
    if not isinstance(choice, Mapping):
        return ""
    value, want, floor = (_num(choice.get(k)) for k in ("value", "want", "floor"))
    if value is None or floor is None:
        return ""
    affect = choice.get("affect") if isinstance(choice.get("affect"), Mapping) else None
    old = choice.get("gain_terms") if isinstance(choice.get("gain_terms"), Mapping) else {}
    terms = affect if affect is not None else old
    nums = [_num(terms.get(k)) for k in ("mood", "need", "taste", "product")]
    felt = _num(affect.get("value")) if affect is not None else None
    text = f"value {value:g}" + (f" -> {felt:g}" if felt is not None else "") \
        + (f", want {want:g}" if want is not None else "") + f", floor {floor:g}"
    gain = _num(choice.get("gain"))
    if not all(n is not None for n in nums):
        return text
    mood, need, taste, product = nums
    whence = _whence(str(terms.get("taste_source") or ""), str(terms.get("taste_of") or ""))
    if affect is None:
        from brain.social import moment as moment_mod

        return text + (f", gain {gain:.3g}" if gain is not None else "") + (
            f" ({moment_mod.GAIN_PRESENT:g} x mood {mood:.2f} x need {need:.2f}"
            f" x taste {taste:.2f}{whence} = {product:.2f}, at a present person)")
    need_from = str(affect.get("need_source") or "")[:24]
    why = str(affect.get("why") or "")[:32]
    applied = bool(affect.get("applied"))
    return text + (f", gain {gain:.3g}" if gain is not None else "") + (
        f", felt x{product:.2f} (mood {mood:.2f} x need {need:.2f}"
        + (f" ({need_from})" if need_from else "")
        + f" x taste {taste:.2f}{whence}"
        + (f"; {why}" if applied else f"; not applied: {why}") + ")")


def decision_sentence(event: str, body: Mapping[str, Any]) -> tuple[str, str]:
    """`(standing, sentence)` for one row of `DECISION_EVENTS`, from the row's
    own closed words and numbers. Never a `want`, a cause's words or a line."""
    opening = _label(body.get("opening"))
    if event == ACT_EVENT:
        kind = _label(body.get("kind")) or "act"
        cause = body.get("cause") if isinstance(body.get("cause"), Mapping) else {}
        from_ = _label(body.get("origin")) or _label(cause.get("kind"))
        parts = [("Answered his look with " if cause.get("kind") == "answer" else "Acted: ")
                 + ACT_WORDS.get(kind, kind)]
        if isinstance(body.get("rung"), int):
            parts.append(f"(rung {body['rung']})")
        if _label(body.get("who")):
            parts.append(f"toward {body['who']}")
        if opening:
            parts.append(f"at {opening}")
        if from_ and cause.get("kind") != "answer":
            parts.append(f"from {from_}")
        if _label(body.get("why")):
            parts.append(f"because {body['why']}")
        outcome = _label(body.get("outcome"))
        if outcome:
            #: BRIEF 690 (1): a spoken act says what became of its words.
            said = WORDS_OUTCOME_WORDS.get(outcome, outcome)
            why = _label(body.get("unspeakable"))
            parts.append(f"; {said}" + (f" ({why})" if why else ""))
        elif body.get("delivered") is not True:
            parts.append(f"; it reached no body ({body.get('clients') or 0} connected)")
        return "acted", " ".join(parts).replace(" ;", ";")
    if event == OUTCOME_EVENT:
        kind = _label(body.get("kind")) or "act"
        verdict = _label(body.get("verdict")) or "?"
        what = ACT_WORDS.get(kind, kind).split(" ", 1)[-1]
        text = f"Its {what}: {VERDICT_WORDS.get(verdict, verdict)}"
        by = _label(body.get("verdict_by"))
        window = _num(body.get("window_s"))
        if by:
            over = f" over {window:g} s" if window is not None else ""
            text += f" (judged by {by}{over})"
        return "outcome", text
    if event == SUBMIT_EVENT:
        if body.get("delivered") is True:
            admitted = _label(body.get("admission"))
            return "acted", "Put its line forward to be spoken" + (
                f" ({admitted})" if admitted else "")
        shut = [s for s in (body.get("shut") or ()) if _label(s)]
        reason = _label(body.get("reason")) or "no reason recorded"
        return "declined", f"Did not speak its line: {reason}" + (
            f" (shut: {', '.join(shut)})" if shut else "")
    if event == INITIATE_EVENT:
        if body.get("kind") == "declined":
            run = _listed(body.get("declined_since_last"))
            why = _label(body.get("why")) or "no reason recorded"
            return "declined", f"Declined before the gate was asked: {why}" + (
                f" (the run before it: {run})" if run else "")
        at = f"at {opening}" if opening else "with no opening"
        decided = body.get("decided") if isinstance(body.get("decided"), int) else 0
        refused, held = _listed(body.get("refused")), _listed(body.get("held_by"))
        tail = "".join(f"; {name} {text}" for name, text in
                       (("refused", refused), ("held by", held)) if text)
        #: BRIEF 698: the gate's arithmetic for what it did or passed over,
        #: the gain's three affect terms beside the value and the floor.
        tail += "".join(f"; {name}: {text}" for name, text in
                        (("chosen", _arithmetic(body.get("chosen"))),
                         ("best passed over", _arithmetic(body.get("passed_over"))))
                        if text)
        if decided:
            return "acted", f"An occasion {at}: {decided} decided{tail}"
        if held:
            return "held", f"Held back {at}: {held}" + (f"; refused {refused}" if refused else "")
        if refused:
            return "declined", f"The gate refused {at}: {refused}"
        return "idle", f"An occasion {at} with nothing offered"
    return "idle", f"a {event} row"


def snap_sentence(body: Mapping[str, Any]) -> str:
    """One `social.decision` row: what was asked, what came back, how sure."""
    kind = _label(body.get("kind")) or "?"
    chosen = _label(body.get("chosen"))
    probs = body.get("probs") if isinstance(body.get("probs"), Mapping) else {}
    p = _num(probs.get(chosen)) if chosen else None
    text = f"Asked “{kind}”: " + (f"chose {chosen}" if chosen else "no answer")
    if p is not None:
        text += f" (p {p:.2f})"
    if body.get("fallback"):
        text += f"; fell back: {_label(body.get('fallback_reason')) or 'no reason recorded'}"
    elif body.get("consumed") is True:
        text += "; acted on"
    else:
        text += "; not used"
    return text


def _remaining(table: Any, age: float | None) -> list[dict[str, Any]]:
    """`{who: seconds left as of the row}` as a list, aged to now."""
    out = []
    for who, left in (table.items() if isinstance(table, Mapping) else ()):
        seconds = _num(left)
        if seconds is None:
            continue
        now_left = max(0.0, seconds - (age or 0.0))
        if now_left > 0:
            out.append({"who": str(who), "left_s": round(now_left, 1)})
    return out


def _moment(row: Mapping[str, Any] | None, now: float) -> dict[str, Any] | None:
    """`state.social.moment` (`moment.moment_row`), with its durations aged
    from the row's own `ts` to now."""
    if not row:
        return None
    body = _payload(row)
    age = _age(body.get("ts") or row.get("updated_at"), now)
    since = _num(body.get("openness_since_s"))
    bored = _num(body.get("boredom_s"))
    pressure = body.get("pressure") if isinstance(body.get("pressure"), Mapping) else {}
    held = body.get("held") if isinstance(body.get("held"), list) else []
    focus = [f for f in (body.get("focus") or ()) if isinstance(f, Mapping)]
    return {
        "age_s": age,
        "openness": _label(body.get("openness")),
        "openness_for_s": None if since is None else round(since + (age or 0.0), 1),
        "policy": _label(body.get("policy")),
        "withdrawn": _remaining(body.get("withdrawn"), age),
        "cooldowns": _remaining(body.get("cooldowns"), age),
        "boredom_s": None if bored is None else round(bored + (age or 0.0), 1),
        #: The wants the gate set aside for a better moment: how many.
        "held_n": len(held),
        "focus": [{"who": _label(f.get("who")), "f": _num(f.get("f")),
                   "band": _label(f.get("band")), "raised_by": _label(f.get("raised_by"))}
                  for f in focus],
        #: As of the row's own `ts`: each decays on between writes.
        "pressure": dict(sorted(((str(k), _num(v)) for k, v in pressure.items()),
                                key=lambda kv: -(kv[1] or 0.0))[:20]),
    }


def _engagement(row: Mapping[str, Any] | None, now: float) -> dict[str, Any] | None:
    """BRIEF 632: `state.mind.engagement`, aged to now by its own half-lives
    (`mind.engagement.describe`, the decider's arithmetic, not a copy)."""
    if not row:
        return None
    from mind import engagement as engagement_mod

    return engagement_mod.describe(_payload(row), now)


def _declines(row: Mapping[str, Any] | None, now: float) -> dict[str, Any] | None:
    """`state.social.declines` (`MomentTask._save_declines`): the robot-day's
    declines before the gate was asked, by reason."""
    if not row:
        return None
    from mind.common import DEFAULT_TZ
    from mind.reach_out import robot_day

    body = _payload(row)
    counts = {str(k): int(v) for k, v in (body.get("counts") or {}).items()
              if isinstance(v, int) and not isinstance(v, bool)} \
        if isinstance(body.get("counts"), Mapping) else {}
    day = body.get("day") if isinstance(body.get("day"), str) else None
    return {"day": day, "counts": counts, "total": sum(counts.values()),
            #: The row is the day's only while its day is the robot's day now.
            "current": day is not None and day == robot_day(now, DEFAULT_TZ),
            "last_age_s": _age(body.get("last"), now)}


def _unmute_damper(row: Mapping[str, Any] | None, now: float,
                   store: Any = None) -> dict[str, Any]:
    """BRIEF 695: the mute's dampers, with the gate's own two numbers and
    arithmetic (`moment.post_unmute_damper`, not a copy): flat
    `POST_UNMUTE_DAMPER` while muted; after an unmute, that halving every
    `POST_UNMUTE_HL_S` from `state.mute.updated_at`. No row: no damper.

    BRIEF 695b: 0 once he has talked to it since the unmute
    (`cleared_by_his_turn`), by the gate's own reader of a turn of his
    (`inner_life.since_his_turn_s`, the live session only)."""
    from brain.body.mute import muted_from_row
    from brain.social import moment as moment_mod

    out: dict[str, Any] = {"weight": moment_mod.POST_UNMUTE_DAMPER,
                           "half_life_s": moment_mod.POST_UNMUTE_HL_S,
                           "muted": None, "since_unmute_s": None, "now": 0.0,
                           "cleared_by_his_turn": False}
    if not row:
        return out
    muted = muted_from_row(row) is True
    out["muted"] = muted
    if muted:
        out["now"] = moment_mod.POST_UNMUTE_DAMPER
        return out
    since = _age(row.get("updated_at"), now)
    if since is not None:
        out["since_unmute_s"] = since
        his = None
        if store is not None:
            from mind.interests import live_session

            from brain.mind_loop.inner_life import since_his_turn_s

            his = since_his_turn_s(store, now=now, session=live_session())
        if his is not None and his < since:
            out["cleared_by_his_turn"] = True
            out["now"] = 0.0
        else:
            out["now"] = round(moment_mod.post_unmute_damper(since), 4)
    return out


def _last_bid(row: Mapping[str, Any] | None, now: float) -> dict[str, Any] | None:
    """`state.social.last_bid` (`last_bid.record`): the last delivered act and
    whether his turn took it up."""
    if not row:
        return None
    body = _payload(row)
    return {
        "age_s": _age(body.get("at"), now),
        "rung": body.get("rung") if isinstance(body.get("rung"), int) else None,
        "kind": _label(body.get("kind")), "who": _label(body.get("who")),
        "origin": _label(body.get("origin")), "state": _label(body.get("state")),
        "act_why": _label(body.get("act_why")),
        "parts": [p for p in (body.get("parts") or ()) if _label(p)],
        "taken_up": body.get("taken_up") is True,
        "taken_up_age_s": _age(body.get("taken_up_at"), now),
        #: The words, for the page: what it was for, what it said, its reason.
        "want": str(body.get("want") or ""), "said": str(body.get("said") or ""),
        "words": str(body.get("words") or ""),
    }


def _own_line(row: Mapping[str, Any] | None, now: float) -> dict[str, Any] | None:
    """`state.social.own_line` (`own_line.record`): the last line it spoke
    unprompted, kept for the turns that answer it."""
    if not row:
        return None
    body = _payload(row)
    return {"age_s": _age(body.get("at"), now), "origin": _label(body.get("origin")),
            "turn_id": body.get("turn_id"),
            "taken_up_age_s": _age(body.get("taken_up_at"), now),
            "said": str(body.get("said") or ""), "want": str(body.get("want") or "")}


def _score(store: Any, counts: Mapping[str, Any], absent: dict[str, str],
           ) -> dict[str, Any] | None:
    """Of the acts of its own over the count's window, how many were judged
    and how each landed: `social.outcome`'s own `verdict`, tallied.

    The window is `counts`' (`from`, the first day of `days`, on the day
    `counts.day` names: the robot's for speaking up), and each outcome row is
    put on that same day, so the score and the per-day counts beside it are
    about the same days. `acts` is
    the count's total of `social.act` rows; an act not yet judged, or one that
    reached no body, has no outcome row, which is why `judged` can be fewer.
    Counts only: no row's `want` or cause is read.
    """
    rows = _events(store, (OUTCOME_EVENT,), SCORE_ROWS, absent, "score")
    if rows is None:
        return None
    first = str(counts.get("from") or "")
    day_of = (ledger_views.robot_day_of if counts.get("day") == "robot"
              else lambda stamp: stamp[:10])
    tally = dict.fromkeys(VERDICT_WORDS, 0)
    judged = 0
    reached = False
    for row in rows:  # newest first
        if day_of(str(row.get("ts") or "")) < first:
            reached = True
            break
        body = row.get("json") if isinstance(row.get("json"), Mapping) else {}
        judged += 1
        verdict = _label(body.get("verdict"))
        if verdict in tally:
            tally[verdict] += 1
    acts = (counts.get("events") or {}).get(ACT_EVENT)
    return {
        "days": counts.get("days"),
        "day": counts.get("day"),
        "from": first or None,
        "acts": acts.get("total") if isinstance(acts, Mapping) else None,
        "judged": judged,
        **tally,
        #: The read stopped at its cap with the window's start still behind
        #: it: the tallies are floors.
        "capped": len(rows) >= SCORE_ROWS and not reached,
        "cap": {"name": "SCORE_ROWS", "value": SCORE_ROWS},
    }


def speaking_up(store: Any, *, limit: int = ROWS_DEFAULT, days: int = DAYS_DEFAULT,
                now: float | None = None) -> dict[str, Any]:
    """What it did unprompted, and what it held or declined and why: the one
    decider's state and its rows. The plan's 7.3."""
    now = _now(now)
    absent: dict[str, str] = {}
    states = _states(store, (MOMENT_STATE, DECLINES_STATE, LAST_BID_STATE, OWN_LINE_STATE,
                             ENGAGEMENT_STATE, MUTE_STATE), absent)
    for key, why in (
            (MOMENT_STATE, "the one decider of its own acts has written no state "
                           "in this store (it runs only where BRAIN_SOCIAL_MOMENT is on)"),
            (DECLINES_STATE, "nothing has been declined before the gate in this store"),
            (LAST_BID_STATE, "no act of its own has been delivered in this store"),
            (OWN_LINE_STATE, "it has spoken no unprompted line in this store")):
        if key not in states:
            absent[key] = absent.get("_table.state", f"state {key} has no row yet: {why}")
    rows = _events(store, DECISION_EVENTS, limit, absent, "decisions")
    decisions = None
    if rows is not None:
        decisions = []
        for found in rows:
            body = found.get("json") if isinstance(found.get("json"), Mapping) else {}
            standing, sentence = decision_sentence(str(body.get("event") or ""), body)
            decisions.append({"id": found.get("id"), "ts": found.get("ts"),
                              "event": body.get("event"), "standing": standing,
                              "sentence": sentence, "json": body})
    snaps = _events(store, (SNAP_EVENT,), limit, absent, "snaps")
    if snaps is not None:
        snaps = [{"id": r.get("id"), "ts": r.get("ts"),
                  "sentence": snap_sentence(r["json"] if isinstance(r.get("json"), Mapping)
                                            else {}),
                  "json": r.get("json")} for r in snaps]
    #: ONE CARD, ONE DAY: the declines are the moment's own robot-day count
    #: (`MomentTask._robot_day`, 04:00 to 04:00 local), and no ledger row can
    #: recount them per UTC day, so the card's acts, outcomes and occasions
    #: are counted on the robot's day too, and the answer says so (`day`).
    counts = _counts(store, DECISION_EVENTS, days, now, robot_day=True)
    declines = _declines(states.get(DECLINES_STATE), now)
    newest = (decisions or [None])[0]
    return {
        "ts": _stamp(now),
        "summary": {
            #: Every `social.act` row of the day, an answer to his look among
            #: them: the row's `cause.kind` says which, and the page splits
            #: the rows it lists.
            "acts_today": _today(counts, ACT_EVENT),
            "outcomes_today": _today(counts, OUTCOME_EVENT),
            "occasions_today": _today(counts, INITIATE_EVENT),
            "declines_today": (declines["total"] if declines and declines["current"]
                               else 0 if declines else None),
            "last_standing": newest["standing"] if newest else None,
            "last_event": _label(newest["event"]) if newest else None,
            "last_age_s": _age(newest["ts"], now) if newest else None,
            "last_act_age_s": _newest_age(counts, ACT_EVENT),
        },
        "moment": _moment(states.get(MOMENT_STATE), now),
        "declines": declines,
        "last_bid": _last_bid(states.get(LAST_BID_STATE), now),
        "own_line": _own_line(states.get(OWN_LINE_STATE), now),
        #: BRIEF 632: the level, its trace, the factor on the bar, the last
        #: thing that moved it, and each move.
        "engagement": _engagement(states.get(ENGAGEMENT_STATE), now),
        #: BRIEF 695: the mute's damper on the gate, its two numbers and now.
        "unmute_damper": _unmute_damper(states.get(MUTE_STATE), now, store),
        "engagement_moves": _events(store, (ENGAGEMENT_EVENT,), limit, absent,
                                    "engagement_moves"),
        "decisions": decisions,
        "snaps": snaps,
        "openness": _events(store, (OPENNESS_EVENT,), limit, absent, "openness"),
        "counts": counts,
        #: SLICE 7: how its acts of the window landed, tallied.
        "score": _score(store, counts, absent),
        "limit": limit,
        "absent": absent,
    }


# ---- Perceive: was that for me? ----------------------------------------------

#: Why the addressing gate took or left a line (`rows.ADDRESSING_WHYS`, the
#: openers of `rows.ADDRESSING_REASONS`, and the gate's own `off` and
#: `fail-open`), as a person says it. A word not here is printed as it is.
ADDRESSING_WORDS = {
    "name": "it heard its name",
    "open": "the conversation was open",
    "in_flight": "it continued a line already being answered",
    "reply": "it was his reply to what the robot had just said",
    "question": "it answered a question the robot had asked",
    "spoke": "the robot had just spoken to him",
    "unmute": "he had just unmuted it from the console",
    "addressed": "it was judged to be addressed to the robot",
    "remark": "it followed a remark of the robot's own",
    "arrival": "he had just arrived",
    "wake": "it woke the robot",
    "cannot_tell": "the room could not be read, so it was let through",
    "overheard": "it was not addressed to the robot, and was kept as overheard",
    "closed": "the conversation was closed and nothing in the line opened it",
    "no_who": "it read as a reply and there was nobody it could be from",
    "nobody-visible": "nobody was in view and the line did not carry its name",
    "name-mentioned": "nobody was in view and its name was mentioned, not called",
    #: BRIEF 843: an open conversation renewed by his side, or not.
    "renewed": "the conversation was open and the line carried its own sign it was to the robot",
    "unrenewed": ("the conversation was open, but the robot's last reply had answered a "
                  "line that was not to it, and this line carried no sign it was"),
    "names-another": "it called somebody else it knows by name",
    #: BRIEF 843b: a second voice in an open conversation.
    "second-voice": "the conversation was open with one voice and this line was another's",
    #: BRIEF 843c: several lines in a row that did not fit, nothing direct.
    "doubt": ("several of his lines in a row did not fit the conversation and nothing "
              "said they were to the robot, so it closed"),
    "dismissal": "he had told it to be quiet",
    "fail-open": "the gate faulted and let it through",
    "off": "the addressing gate is off",
}
#: `turn/gates.py:ROOM_NOBODY`: the nobody-in-view rule's own word.
NOBODY_IN_VIEW = "nobody-visible"
GATE_NAMES = {"addressing": "the addressing gate", "rest": "the rest gate",
              "floor": "the floor gate", "gateway": "the gateway"}


def _verdict(body: Mapping[str, Any]) -> str:
    """The verdict that decided a gate row. A drop's `gate` IS the verdict
    (`GateDecision(False, ruling.verdict, ...)`); an admit's `gate` is the
    whole trace joined, and the addressing gate's word in it is the one a
    person means by "why was it taken"."""
    if body.get("admit") is not True:
        return str(body.get("gate") or "")
    trace = [str(t) for t in (body.get("trace") or ()) if isinstance(t, str)]
    mine = [t for t in trace if t.startswith("addressing:") and ":shadow" not in t]
    return mine[-1] if mine else (trace[-1] if trace else str(body.get("gate") or ""))


def gate_sentence(body: Mapping[str, Any]) -> dict[str, Any]:
    """One gate row as a sentence, from its own fields (`gates._record`:
    `admit`, `gate`, `reason`, `trace`, `modes`, `detail`). The row carries
    no word of the line."""
    admit = body.get("admit") is True
    verdict = _verdict(body)
    gate, _, why = verdict.partition(":")
    detail = (body.get("detail") or {}).get("addressing") \
        if isinstance(body.get("detail"), Mapping) else None
    detail = detail if isinstance(detail, Mapping) else {}
    if gate == "addressing":
        said = ADDRESSING_WORDS.get(why, why or "no reason recorded")
        if why == "name" and _label(detail.get("token")):
            said += f" (“{detail['token']}”)"
    else:
        #: A drop's `reason` is the code's own sentence about the gate.
        said = str(body.get("reason") or "").strip() or (why or verdict or "no reason recorded")
    shadow = [str(t) for t in (body.get("trace") or ()) if ":shadow" in str(t)]
    text = ("Took the line: " if admit else "Left the line: ") + said
    if not admit and gate in GATE_NAMES:
        text += f" ({GATE_NAMES[gate]})"
    if shadow:
        text += "; a gate in shadow would have dropped it (" + ", ".join(shadow) + ")"
    return {
        "admit": admit, "verdict": verdict or None, "gate": gate or None, "why": why or None,
        #: The nobody-in-view rule (643): an empty room answers only to its name.
        "nobody_in_view": why == NOBODY_IN_VIEW or detail.get("room") == NOBODY_IN_VIEW,
        "sentence": text,
        "who": _label(detail.get("who")),
        #: The question floor's word for this turn, when it was read.
        "question": _label(detail.get("question")),
        "ms": _num(body.get("ms")),
    }


def dismissal_sentence(body: Mapping[str, Any]) -> str:
    """One `social.dismissal` row (`gates.py`): a be-quiet phrase was heard."""
    branch = _label(body.get("branch"))
    if body.get("withdrew") is True:
        seconds = _num(body.get("for_s"))
        return "Told to be quiet: it withdrew" + (
            f" for {seconds:g} s" if seconds is not None else "") + (
            f" ({branch})" if branch else "")
    verdict = _label(body.get("verdict")) or "no verdict"
    p = _num(body.get("p"))
    return f"Heard a be-quiet phrase and stayed: {verdict}" + (
        f" (p {p:.2f})" if p is not None else "")


def transition_sentence(body: Mapping[str, Any]) -> str:
    """One `social.addressing` transition (`addressing.Transition.as_row`)."""
    reason = _label(body.get("reason")) or "?"
    text = f"{_label(body.get('from')) or '?'} → {_label(body.get('to')) or '?'}: {reason}"
    if _label(body.get("who")):
        text += f", with {body['who']}"
    return text


def addressing(store: Any, *, limit: int = ROWS_DEFAULT, days: int = DAYS_DEFAULT,
               now: float | None = None) -> dict[str, Any]:
    """Was that for me, in full: the state, each admit and drop in a sentence,
    the day's taken and dropped, the dismissals. The plan's 7.4."""
    now = _now(now)
    today = _dt.datetime.fromtimestamp(now, _dt.UTC).date().isoformat()
    absent: dict[str, str] = {}
    states = _states(store, (ADDRESSING_STATE, QUESTION_LEFT_STATE, MOMENT_STATE), absent)

    transitions = _events(store, (ADDRESSING_EVENT,), limit, absent, "transitions")
    row = states.get(ADDRESSING_STATE)
    state: dict[str, Any] | None = None
    if row:
        body = _payload(row)
        entered = next((t for t in (transitions or ())
                        if (t.get("json") or {}).get("to") == body.get("state")), None)
        state = {
            "state": _label(body.get("state")), "who": _label(body.get("who")),
            "opened_by": _label(body.get("opened_by")), "token": _label(body.get("token")),
            "overheard": (body.get("overheard")
                          if isinstance(body.get("overheard"), int) else None),
            #: The state row is rewritten on every gated voice turn.
            "row_age_s": _age(row.get("updated_at") or row.get("ts"), now),
            #: WALL TIME, from the newest transition INTO this state.
            "since_ts": entered.get("ts") if entered else None,
            "since_age_s": _age(entered.get("ts"), now) if entered else None,
        }
        if entered is None:
            absent["state.since_ts"] = (
                "no `social.addressing` transition into this state among the newest "
                f"{limit} read; the state row's own `since` is on the gate's monotonic "
                "clock and is not a wall time")
    else:
        absent["state"] = absent.get("_table.state", (
            "state social.addressing has no row yet: this brain has not gated a "
            "voice turn since the store was made, which is not the same as `closed`"))
    absent["state.window_left_s"] = (
        "the seconds left in the reply window are the running process's "
        "(`spoke_at` is on the gate's monotonic clock): read "
        "`brain.social.addressing.window_left_s` on /api/health")
    reply_window_s: float | None
    try:
        from ..social.addressing import REPLY_WINDOW_S

        reply_window_s = float(REPLY_WINDOW_S)
    except Exception:  # noqa: BLE001 - the page says the length is not served
        reply_window_s = None
        absent["reply_window_s"] = "the reply window's length could not be read"

    # The gate's rows: the newest of them as sentences, and today's among
    # those read as counts.
    decisions: list[dict[str, Any]] | None = None
    day: dict[str, Any] | None = None
    scan: dict[str, object] | None = None
    try:
        gate_rows, scan = ledger_views.kind_rows(store, GATE_SOURCE, GATE_KIND, GATE_COUNT_ROWS)
    except Exception:  # noqa: BLE001
        log.warning("console: the gate rows could not be read", exc_info=True)
        absent["decisions"] = "the gate's rows could not be read"
    else:
        shaped = [(r, gate_sentence(r["json"] if isinstance(r.get("json"), Mapping) else {}))
                  for r in gate_rows]
        decisions = [{"id": r.get("id"), "ts": r.get("ts"), **s} for r, s in shaped[:limit]]
        mine = [s for r, s in shaped if str(r.get("ts") or "")[:10] == today]
        left: dict[str, int] = {}
        for s in mine:
            if not s["admit"]:
                key = s["verdict"] or "?"
                left[key] = left.get(key, 0) + 1
        day = {
            "day": today, "taken": sum(1 for s in mine if s["admit"]),
            "left": sum(1 for s in mine if not s["admit"]),
            "left_by_verdict": dict(sorted(left.items())),
            "nobody_in_view": sum(1 for s in mine if s["nobody_in_view"] and not s["admit"]),
            #: Every row read was today's and the read was full: a floor.
            "capped": len(gate_rows) >= GATE_COUNT_ROWS and len(mine) == len(gate_rows),
            "cap": {"name": "GATE_COUNT_ROWS", "value": GATE_COUNT_ROWS},
        }

    dismissals = _events(store, (DISMISSAL_EVENT,), limit, absent, "dismissals")
    left_rows = _events(store, (QUESTION_LEFT_EVENT,), 1, absent, "question_left")
    left_row = states.get(QUESTION_LEFT_STATE)
    question_left = None
    if left_row:
        body = _payload(left_row)
        kept = ((left_rows or [{}])[0].get("json") or {}) if left_rows else {}
        question_left = {
            "turn_id": body.get("turn_id"), "age_s": _age(body.get("ts"), now),
            #: Where its words went (`question_floor.left`'s ledger row), when
            #: that row is the one for this turn.
            "curiosity": (kept.get("curiosity")
                          if kept.get("question_turn") == body.get("turn_id") else None),
            "action": (_label(kept.get("action"))
                       if kept.get("question_turn") == body.get("turn_id") else None),
        }
    else:
        absent["question_left"] = absent.get("_table.state", (
            "state social.question_left has no row yet: the room has not emptied "
            "on a question of the robot's in this store"))
    absent["question_waiting"] = (
        "no source: whether a question of the robot's holds the floor is computed "
        "for each voice turn from the conversation's turns "
        "(`social/question_floor.py:read`) and stored in no row; a gate row carries "
        "that turn's word as `question`")
    moment = _moment(states.get(MOMENT_STATE), now)
    return {
        "ts": _stamp(now),
        "state": state,
        "reply_window_s": reply_window_s,
        "today": day,
        "decisions": decisions,
        "scan": scan,
        "transitions": None if transitions is None else [
            {"id": t.get("id"), "ts": t.get("ts"),
             "sentence": transition_sentence(t["json"] if isinstance(t.get("json"), Mapping)
                                             else {}),
             "json": t.get("json")} for t in transitions],
        "dismissals": None if dismissals is None else [
            {"id": d.get("id"), "ts": d.get("ts"),
             "sentence": dismissal_sentence(d["json"] if isinstance(d.get("json"), Mapping)
                                            else {}),
             "json": d.get("json")} for d in dismissals],
        #: Who it has turned away from and for how long yet, from the one
        #: decider's state (None where that decider has written none).
        "withdrawn": moment["withdrawn"] if moment else None,
        "question_left": question_left,
        "counts": _counts(store, ADDRESSING_COUNTED, days, now),
        "limit": limit,
        "absent": absent,
    }


# ---- Think: the questions kept for him ---------------------------------------


def _curiosities(store: Any, statuses: Sequence[str], absent: dict[str, str],
                 name: str) -> tuple[list[dict[str, Any]], dict[str, object]]:
    """The `curiosity.` rows of these statuses, through BRIEF 648's read
    (`residents.curiosity_where`: the `curiosity_status` expression column on
    migration 0028's index), under `CURIOSITY_SCAN`."""
    from mind.residents import curiosity_where

    try:
        rows = list(store.query("state", where=curiosity_where(status=tuple(statuses)),
                                order="key", limit=CURIOSITY_SCAN + 1))
    except Exception:  # noqa: BLE001 - a list shows what it can
        log.warning("console: the %s curiosity rows could not be read", name, exc_info=True)
        absent[name] = "the curiosity rows could not be read"
        return [], scan_cap("CURIOSITY_SCAN", CURIOSITY_SCAN, 0)
    scan = scan_cap("CURIOSITY_SCAN", CURIOSITY_SCAN, min(len(rows), CURIOSITY_SCAN))
    if len(rows) > CURIOSITY_SCAN:
        rows = rows[:CURIOSITY_SCAN]
        scan["capped"] = True
        absent[f"{name}.scan"] = (
            f"more than {CURIOSITY_SCAN} rows are {' or '.join(statuses)}: every count "
            "here is the scan's, in key order, and not the population's")
    else:
        scan["capped"] = False
    return rows, scan


def _curiosity_item(row: Mapping[str, Any], body: Mapping[str, Any], now: float,
                    prefix: str) -> dict[str, Any]:
    key = str(row.get("key") or "")
    stamp, stamp_from = _arm_stamp(body, row)
    item = _text_shape(body, now, row)
    item.pop("fields", None)
    item.update({"key": key, "slug": key[len(prefix):],
                 "arm_age_s": None if stamp is None else round(max(0.0, now - stamp), 1),
                 "arm_stamp_from": stamp_from})
    return item


def judgement_sentence(body: Mapping[str, Any]) -> str:
    """One `curiosity.answered` row (`curiosity_answers.AnswerJudge.apply`):
    what a judgement of his words closed. Counts and the turn's id only."""
    turn = body.get("turn")
    head = f"His turn {turn}" if isinstance(turn, int) else "An exchange"
    if body.get("outcome") != "judged":
        return f"{head}: the judgement failed ({_label(body.get('error')) or 'no answer'})"

    def n(name: str) -> int:
        return len(body.get(name)) if isinstance(body.get(name), list) else 0

    if not (n("answered") or n("settled")):
        return f"{head}: answered none of the {body.get('candidates') or 0} close to it"
    parts = []
    if n("answered"):
        parts.append(f"answered {n('answered')} question(s), {n('closed')} row(s) closed with them")
    if n("settled"):
        parts.append(f"settled {n('settled')} realization(s)")
    return f"{head}: " + "; ".join(parts)


def questions(store: Any, *, limit: int = ROWS_DEFAULT, days: int = DAYS_DEFAULT,
              now: float | None = None) -> dict[str, Any]:
    """The questions it keeps for him, every open curiosity by how it will be
    settled, what it has worked out for itself, and what he answered. The
    plan's 7.10."""
    from mind.seen_activity import is_null_mint

    from mind import agenda as agenda_mod
    from mind import curiosity as curiosity_mod
    from mind import pursuit, residents

    now = _now(now)
    absent: dict[str, str] = {}
    prefix = residents.CURIOSITY_PREFIX
    live, live_scan = _curiosities(store, residents.LIVE_STATUSES, absent, "live")
    #: The agenda's family table says when a question was put to him: an
    #: asked-route item's family is the curiosity's own key
    #: (`pursuit.agenda_items`: `family=key`).
    agenda_row = _states(store, (AGENDA_STATE,), absent).get(AGENDA_STATE)
    families = (_payload(agenda_row).get(agenda_mod.FAMILIES_KEY) if agenda_row else None)
    families = families if isinstance(families, Mapping) else {}

    by_route = dict.fromkeys((pursuit.ROUTE_ASKED, pursuit.ROUTE_SEARCH,
                              pursuit.ROUTE_LOOK, pursuit.ROUTE_OBSERVE), 0)
    by_kind: dict[str, int] = {}
    for_him: list[tuple[float, dict[str, Any]]] = []
    realized: list[tuple[float | None, dict[str, Any]]] = []
    arms = 0
    for row in live:
        key = str(row.get("key") or "")
        body = _payload(row)
        #: `curiosity.open_rows`' own two tests: open, and not a null mint.
        if not key.startswith(prefix) or not curiosity_mod.is_open(body) or is_null_mint(body):
            continue
        kind, _source = residents.curiosity_kind(body)
        if curiosity_mod.is_realization(key, body):
            item = _curiosity_item(row, body, now, prefix)
            name = kind or ("reverie" if item["slug"].startswith("reverie-") else "loom")
            item["kind"] = name
            by_kind[name] = by_kind.get(name, 0) + 1
            stamp = _arm_stamp(body, row)[0]
            realized.append((stamp, item))
            continue
        if residents.is_arm(key, body):
            #: A glance or a preoccupation's arm: a look, never a question.
            arms += 1
            continue
        route = pursuit.route_of(key, body)
        by_route[route] = by_route.get(route, 0) + 1
        #: `pursuit.asked_rows`' filter: asked of him, about him or the room.
        if route != pursuit.ROUTE_ASKED or not pursuit.about_him_or_the_room(body):
            continue
        item = _curiosity_item(row, body, now, prefix)
        fam = families.get(key) if isinstance(families.get(key), Mapping) else {}
        salience = float(curiosity_mod.effective_salience(body, now))
        item.update({
            "salience": round(salience, 4),
            "resolve_via": _label(str(body.get("resolve_via") or "").replace(" ", "_"), 60),
            "origin": _label(body.get("origin")),
            "about": _label(body.get("about"), 80),
            "touched_age_s": _age(curiosity_mod.touched_at(body), now),
            #: BRIEF 625's hold: at the last decay pass he could not be asked
            #: (nobody known in view, the mute on, or the robot resting), so
            #: its want and its age stood still.
            "held": body.get(curiosity_mod.HELD_FIELD) is True,
            "held_s": round(float(curiosity_mod.held_s(body)), 1),
            #: When it was last put to him, and what became of that raise.
            "asked_age_s": _age(fam.get("raised_ts"), now),
            "asked_n": fam.get("raises") if isinstance(fam.get("raises"), int) else 0,
            "asked_state": _label(fam.get("state")),
        })
        for_him.append((salience, item))
    #: `asked_rows`' order: the loudest first, which is the one it puts first.
    for_him.sort(key=lambda pair: -pair[0])
    realized.sort(key=lambda pair: -(pair[0] if pair[0] is not None else float("-inf")))

    resolved, resolved_scan = _curiosities(store, residents.RESOLVED_STATUSES, absent,
                                           "resolved")
    answered: list[tuple[float, dict[str, Any]]] = []
    for row in resolved:
        body = _payload(row)
        if not curiosity_mod.answered_by_him(body):
            continue
        item = _curiosity_item(row, body, now, prefix)
        at = _epoch(body.get("resolved_at"))
        item.update({
            "answered_age_s": _age(at, now),
            #: His turn (`resolve(via="asked", source="turn:<id>")`), and the
            #: LENGTH of what he said: his words are on the row and are not
            #: copied here.
            "source": _label(body.get("resolved_source"), 60),
            "answer_chars": len(str(body.get("answer") or "")),
        })
        answered.append((at or 0.0, item))
    answered.sort(key=lambda pair: -pair[0])
    #: Each judgement of whether his words answered something, newest first.
    judged = _events(store, (ANSWERED_EVENT,), limit, absent, "judgements",
                     source=ANSWERED_SOURCE)
    counts = ledger_views.counts(store, ANSWERED_SOURCE, (ANSWERED_EVENT,), days, now=now)
    unread = "live" in absent
    asked = [item for _s, item in for_him]
    return {
        "ts": _stamp(now),
        "summary": {
            "for_him": None if unread else len(asked),
            #: How many of them are held while he cannot be asked.
            "held": None if unread else sum(1 for i in asked if i["held"]),
            "oldest_age_s": max((i["arm_age_s"] or 0.0 for i in asked), default=None),
            "asked": None if unread else sum(1 for i in asked if i["asked_n"]),
            "realizations": None if unread else len(realized),
            "answered": None if "resolved" in absent else len(answered),
        },
        #: Every open question by how it will be settled (`pursuit.route_of`).
        "by_route": None if unread else by_route,
        "arms": None if unread else arms,
        "questions": asked[:limit],
        "realizations": {"n": len(realized), "by_kind": dict(sorted(by_kind.items())),
                         "items": [item for _s, item in realized[:limit]]},
        "answered": [item for _s, item in answered[:limit]],
        "judgements": None if judged is None else [
            {"id": j.get("id"), "ts": j.get("ts"),
             "sentence": judgement_sentence(j["json"] if isinstance(j.get("json"), Mapping)
                                            else {}),
             "json": j.get("json")} for j in judged],
        "counts": counts,
        "scan": {"live": live_scan, "resolved": resolved_scan},
        "limit": limit,
        "order": "questions: loudest first (`curiosity.effective_salience`, the order "
                 "`pursuit.asked_rows` puts them to him in); realizations and answered: "
                 "newest first",
        "absent": absent,
    }


__all__ = [
    "ACT_WORDS", "ADDRESSING_COUNTED", "ADDRESSING_EVENT", "ADDRESSING_STATE",
    "ANSWERED_EVENT", "ANSWERED_SOURCE",
    "ADDRESSING_WORDS", "AGENDA_COUNTED", "AGENDA_LIFE_EVENTS", "AGENDA_RAISE_EVENTS",
    "AGENDA_STATE", "CURIOSITY_SCAN", "DAYS_DEFAULT", "DAYS_MAX", "DECISION_EVENTS",
    "DECLINES_STATE", "DISMISSAL_EVENT", "FAMILIES_SHOWN", "GATE_COUNT_ROWS", "GATE_KIND",
    "GATE_SOURCE", "LAST_BID_STATE", "MOMENT_STATE", "NOBODY_IN_VIEW", "OPENNESS_EVENT",
    "OWN_LINE_STATE", "QUESTION_LEFT_EVENT", "QUESTION_LEFT_STATE", "ROWS_DEFAULT",
    "ROWS_MAX", "SAY_EVENT", "SNAP_EVENT", "SOURCE", "STANDINGS", "Ask", "addressing",
    "agenda", "decision_sentence", "dismissal_sentence", "gate_sentence",
    "judgement_sentence", "parse",
    "questions", "snap_sentence", "speaking_up", "transition_sentence",
]
