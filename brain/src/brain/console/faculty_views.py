"""Ten more kinds of thought for `GET /api/mind/domain/{name}`, and loom's summary.

BRIEF 649 SLICE 6, the plan's gap 7.9
(`docs/tasks/drafts/console-organism-refinement.md`): "more kinds of thought on
the existing route (`/api/mind/domain/{name}` knows eight)". The route knew
eight because `domain_views.MIND_DOMAINS` named eight; this module is the
specs of ten more, each with the three things the existing eight give a card
and a page: a population (`total`), the members (`items`), and, new with this
slice, a `summary` the card draws (counts, labels, ages and numbers; never a
sentence of his). `loom` is the eleventh and is declared in `domain_views`
beside `reverie`, its twin: both are served by the curiosity prefix scan.

**EVERY ROW BELOW WAS READ AT ITS WRITER, AND THE PLAN'S LIST WAS A LEAD.**
What the leads missed, each of which a card built on the lead would have
shown for ever:

* `mind.eras` IS NOT SERVED. Its only write is inside `mind/eras.py:weekly`,
  which returns "no open era" unless the row already holds one, and nothing in
  the tree opens the first (the transition mint and the tick of s17 were never
  ported); its knob (`eras_enabled`) is in no catalogue. A whitelisted name
  that can never fill is worse than a 404 (`domain_views`' own rule, the one
  that kept `goals` and `interests` out until each had a writer).
* `mind.loom` and `mind.motive_gains` carry NO LIST. Loom's row is last
  night's count (`loom.nightly_for`) and its realizations are
  `curiosity.loom-<id>` rows; the gains row IS the mapping, an origin a key,
  with no container around it.
* `mind.activity` is ONE row: what it is doing now, and when each of the four
  was last begun or ended (`last`). Each start and stop is a `social` ledger
  row, which `GET /api/ledger?source=social&event=activity.start` serves.
* `mind.seen_activity` is the NIGHTLY's row (the ledger of what he is seen
  doing); today's sightings are on `mind.seen_activity_day`, the tick's. The
  summary asks the faculty's own `health()`, which reads both, so "how many
  phrases does it know" has one spelling.
* `mind.predict` (RETIRED 2026-12-02, brief 739: read as it was left)
  holds open forecasts, a ring of scored ones and the last
  five surprises; the members served are the SCORED ones, newest first (what
  it expected against what happened), and the open ones and the surprises
  ride the summary, which is small by the writer's own caps.
* how receptive a person is to its acts lives INSIDE that person's record on
  `mind.people` (`mind/receptivity.py`, a tenant of the row), as counts; the
  mean served here adds the shared prior exactly as `receptivity.posterior`
  does, and says whether the person's own counts are being used yet.
* `mind.correspond` is one note (the night's), not a list of notes; the day
  notes are files with no record in the store and are not served.

**READ-ONLY.** Every spec is one `state` row read by exact key in
`domain_views.mind_domain`; two summaries read one more row each by exact key
through their faculty's own reader (`seen_activity.health`, which reads the
day row; nothing here scans). No `load()` that seeds or saves is called:
`rituals.load` would hand back the two seed rituals for a store that has
none, and the page would list rituals nothing has written.

A SUMMARY carries counts, labels, ages and numbers. The members may carry the
words (a ritual's title, a taste's label, an interest's topic, a person's
summary and facts, the note), as the domain pages have since 262. A `sentence`
here is built from a row's closed words and numbers only.
"""

from __future__ import annotations

import datetime as _dt
import logging
from collections.abc import Callable, Mapping
from typing import Any

from mind.common import read_state
from mind.vitals import VITALS

from mind import (
    correspond,
    goals,
    interests,
    motive_gains,
    people,
    predict,
    projects,
    receptivity,
    rituals,
    seen_activity,
    soma,
    taste,
)

log = logging.getLogger(__name__)

# ---- the names, each held equal to its writer's by test ---------------------
#: `tests/contract/test_console_faculties.py` builds each row through its
#: writer and holds every field name below to what the writer wrote, so a
#: renamed key fails there and not as a column that went quietly empty.

#: `brain/mind_loop/activities.py:STATE`. Spelled, because that module imports
#: the gaze policy and the music transport and this one is imported with the
#: console; the test holds the two equal.
ACTIVITY_STATE = "mind.activity"

#: A domain whose items are named by their KEY and carry no sentence of their
#: own: a vital is its name, a gain is its origin, an activity is its word.
#: Declared, never defaulted (`domain_views._text_shape` reports this same
#: string as the `says_field` of an item whose text is its key), so
#: `test_262c_E`'s rule holds: every served domain says where its words are.
KEY_IS_THE_NAME: tuple[str, ...] = ("<the item's key>",)

#: The sentence field of each list. No writer names these as a constant; the
#: line each is written at is beside it and the test builds the row.
RITUAL_SAYS = ("title",)            # `rituals.new_ritual`: "title"
TASTE_SAYS = ("label",)             # `taste.note`: row["label"]
INTEREST_SAYS = ("topic",)          # `interests.touch`: {"topic": topic, ...}
SEEN_SAYS = ("phrase",)             # `seen_activity._record`: {"phrase": ...}
NOTE_SAYS = ("text",)               # `correspond.compose`: row["text"]
PERSON_SAYS = ("summary",)          # `people.new_record`: "summary"
FORECAST_SAYS = ("id",)             # `predict.score_due`: entry["id"]

# ---- the bounds --------------------------------------------------------------

#: A person's facts served on the list, strongest first. The writer keeps at
#: most `people.FACTS_CAP` (50) a person; the row itself is one click away
#: (`/api/state/state/mind.people`) for the rest.
FACTS_SHOWN = 12
#: Open forecasts and surprises on the summary. The writer keeps a handful of
#: the first (a 900 s horizon at a 300 s cadence) and five of the second.
OPEN_SHOWN = 6


def _epoch(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int | float):
        return float(value)
    if not isinstance(value, str) or not value:
        return None
    try:
        return _dt.datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def _age(value: Any, now: float) -> float | None:
    at = _epoch(value)
    return None if at is None else round(max(0.0, now - at), 1)


def _num(value: Any, places: int = 4) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return round(float(value), places)


def _count(value: Any) -> int:
    return len(value) if isinstance(value, list | tuple | dict) else 0


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _rows(value: Any) -> list[Mapping[str, Any]]:
    return [r for r in value if isinstance(r, Mapping)] if isinstance(value, list) else []


def _newest(ages: Any) -> float | None:
    known = [a for a in ages if a is not None]
    return min(known) if known else None


def _tally(words: Any) -> dict[str, int]:
    out: dict[str, int] = {}
    for word in words:
        out[str(word)] = out.get(str(word), 0) + 1
    return dict(sorted(out.items()))


Pairs = tuple[list[tuple[str | None, Any]], bool]


def _keyed(container: str, order: Callable[[str, Mapping[str, Any]], Any]) -> Callable[..., Pairs]:
    """A dict container's members in `order`, and whether the row carries it."""
    def members(body: Mapping[str, Any]) -> Pairs:
        raw = body.get(container)
        if not isinstance(raw, Mapping):
            return [], False
        pairs = [(str(k), v) for k, v in raw.items() if isinstance(v, Mapping)]
        pairs.sort(key=lambda pair: order(pair[0], pair[1]))
        return list(pairs), True
    return members


# ---- Think: rituals ----------------------------------------------------------

def _ritual(key: str | None, item: Mapping[str, Any], now: float) -> dict[str, Any]:
    trigger = _mapping(item.get("trigger"))
    return {
        "trigger": trigger.get("kind") if isinstance(trigger.get("kind"), str) else None,
        "person": trigger.get("person") if isinstance(trigger.get("person"), str) else None,
        "origin": item.get("origin") if isinstance(item.get("origin"), str) else None,
        "live": rituals.live(item),
        #: Days it was GIVEN (a spoken line: `rituals.honor`), and days its
        #: occasion came round whether or not it fired (`rituals.accrue`).
        "honored_days": _count(item.get("honor_days")),
        "occasion_days": _count(item.get("occasions")),
        "last_honored_age_s": _age(item.get("last_honored"), now),
        "last_fired_age_s": _age(item.get("last_fired"), now),
        "skipped": item.get("skip_recent") if isinstance(item.get("skip_recent"), int) else None,
        "pending": isinstance(item.get("pending"), Mapping),
    }


def rituals_summary(store: Any, body: Mapping[str, Any], now: float) -> dict[str, Any]:
    rows = _rows(body.get("rituals"))
    raises = _mapping(body.get(rituals.RAISES_KEY))
    return {
        "n": len(rows),
        "live": sum(1 for r in rows if rituals.live(r)),
        "by_status": _tally(r.get("status") or "?" for r in rows),
        "last_honored_age_s": _newest(_age(r.get("last_honored"), now) for r in rows),
        "last_fired_age_s": _newest(_age(r.get("last_fired"), now) for r in rows),
        "pending": sum(1 for r in rows if isinstance(r.get("pending"), Mapping)),
        "raised": raises.get(rituals.RAISED) if raises else None,
        "refused_condition": raises.get(rituals.REFUSED_CONDITION) if raises else None,
    }


# ---- Feel: tastes ------------------------------------------------------------

def _is_concept(key: str | None) -> bool:
    return str(key or "").startswith(taste.CONCEPT_PREFIX)


#: BRIEF 973: the robot's lines of the page's occasions are read by id, this
#: many ids to a query (one query for a page of median-one-occasion tastes).
LINE_IDS_PER_READ = 400


def _taste_context(store: Any, body: Mapping[str, Any],
                   shown: Any, now: float) -> dict[str, Any]:
    """BRIEF 973: what a taste's row opens to that the row itself does not
    hold: the rows JOINED INTO it (947a's pointer names the survivor, so the
    whole row is read for them, not only the page), and the ROBOT'S LINE of
    each occasion on the page (an occasion keeps its turn ids, never the
    line). Reads `turns` by id; writes nothing."""
    del now
    targets = {str(k): v for k, v in _mapping(body.get("targets")).items()
               if isinstance(v, Mapping)}
    joined_in: dict[str, list[dict[str, Any]]] = {}
    for key, row in targets.items():
        into = row.get(taste.JOINED)
        if isinstance(into, str) and into:
            joined_in.setdefault(into, []).append(
                {"key": key, "label": row.get("label") if isinstance(row.get("label"), str)
                 else key})
    ids: set[int] = set()
    for _key, item in shown:
        for occ in _rows(_mapping(item).get(taste.OCCASIONS)):
            ids.update(t for t in (occ.get("turns") or ()) if isinstance(t, int)
                       and not isinstance(t, bool))
    lines: dict[int, str] = {}
    wanted = sorted(ids)
    for at in range(0, len(wanted), LINE_IDS_PER_READ):
        chunk = wanted[at:at + LINE_IDS_PER_READ]
        for turn in store.query("turns", where={"id": chunk}, limit=len(chunk)) or ():
            if turn.get("role") == "assistant" and isinstance(turn.get("text"), str):
                lines[int(turn["id"])] = turn["text"]
    return {"joined_in": joined_in, "lines": lines}


def _taste(key: str | None, item: Mapping[str, Any], now: float,
           context: Mapping[str, Any] | None = None) -> dict[str, Any]:
    depth = taste.depth_view(item, now)
    lines = _mapping(_mapping(context).get("lines"))
    #: `depth_view`'s occasions are the row's own, in the row's order and by
    #: the same filter, so each is paired with the row's turns by position.
    raw = [o for o in item.get(taste.OCCASIONS) or () if isinstance(o, Mapping)]
    for shown, occ in zip(depth["occasions"], raw, strict=False):
        shown["lines"] = [lines[t] for t in occ.get("turns") or () if t in lines]
    stamps = [a for a in (_epoch(o.get("at")) for o in raw) if a is not None]
    return {
        "charge": _num(item.get("charge")),
        "conf": _num(item.get("conf")),
        #: THE CHARGE A CONSUMER IS ALLOWED TO FEEL, by the faculty's own gate
        #: (`taste.gated`, rule 112): 0.0 until the confidence earns it.
        "felt": _num(taste.gated(item)),
        "seen": item.get("n") if isinstance(item.get("n"), int) else None,
        "src": item.get("src") if isinstance(item.get("src"), str) else None,
        "concept": _is_concept(key),
        "last_age_s": _age(item.get("last"), now),
        #: BRIEF 947b (design 3.4): sign, L, K, R, F, its occasions, said_as,
        #: joined_into (numbers None before the depth apply). BRIEF 973: each
        #: occasion with the robot's line(s) of it (`lines`).
        "depth": depth,
        #: BRIEF 973: the newest occasion's own time (the exchange's).
        "last_occasion_age_s": round(max(0.0, now - max(stamps)), 1) if stamps else None,
        #: BRIEF 973: the rows whose `joined_into` names this one.
        "joined_in": list(_mapping(_mapping(context).get("joined_in")).get(str(key), ())),
    }


def _taste_summary(store: Any, body: Mapping[str, Any], now: float) -> dict[str, Any]:
    targets = {str(k): v for k, v in _mapping(body.get("targets")).items()
               if isinstance(v, Mapping)}
    felt = {k: taste.gated(v) for k, v in targets.items()}
    plain = [k for k in targets if not _is_concept(k)]
    return {
        "n": len(targets),
        "likes": sum(1 for k in plain if felt[k] > 0),
        "dislikes": sum(1 for k in plain if felt[k] < 0),
        #: Held but not yet felt: the gate has not opened on its confidence.
        "unfelt": sum(1 for k in plain if felt[k] == 0),
        "concepts": len(targets) - len(plain),
        "newest_age_s": _newest(_age(v.get("last"), now) for v in targets.values()),
        #: BRIEF 973: whether 947b's apply has run on the row: before it the
        #: page shows what the readers read today (felt, charge, confidence,
        #: times), after it the depths.
        "depth_on": taste.depth_on(body),
    }


# ---- Feel: interests ---------------------------------------------------------

def _interest_status(item: Mapping[str, Any]) -> str:
    return str(item.get("status") or interests.ACTIVE)


def _interest(key: str | None, item: Mapping[str, Any], now: float) -> dict[str, Any]:
    stored = _num(item.get("charge"))
    return {
        "charge": stored,
        #: What the charge has decayed to by now, by the faculty's own curve
        #: (`interests.decayed_charge`); the stored one is as of `last`.
        "charge_now": _num(interests.decayed_charge(item, now)),
        "core": stored is not None and abs(stored) >= interests.CORE_AT,
        "meta": bool(item.get("meta")),
        "source": item.get("source") if isinstance(item.get("source"), str) else None,
        "evidence_n": _count(item.get("evidence")),
        "last_age_s": _age(item.get("last"), now),
    }


def _interest_members(body: Mapping[str, Any]) -> Pairs:
    raw = body.get(interests.ITEMS_MEMBER)
    if not isinstance(raw, list):
        return [], False
    rows = [r for r in raw if isinstance(r, Mapping)]
    #: The ones it holds first, strongest first; the faded after them.
    rows.sort(key=lambda r: (_interest_status(r) != interests.ACTIVE,
                             -abs(_num(r.get("charge")) or 0.0)))
    return [(None, r) for r in rows], True


def _interests_summary(store: Any, body: Mapping[str, Any], now: float) -> dict[str, Any]:
    rows = _rows(body.get(interests.ITEMS_MEMBER))
    live = [r for r in rows if _interest_status(r) == interests.ACTIVE]
    last = _mapping(body.get("last_pass"))
    return {
        "n": len(rows),
        "active": len(live),
        "faded": sum(1 for r in rows if _interest_status(r) == interests.FADED),
        "core": sum(1 for r in live
                    if abs(_num(r.get("charge")) or 0.0) >= interests.CORE_AT),
        "meta": sum(1 for r in live if r.get("meta")),
        "last_pass": {
            "date": last.get("date") if isinstance(last.get("date"), str) else None,
            "age_s": _age(last.get("at"), now),
            **{k: last.get(k) for k in (interests.ADDED, interests.REINFORCED,
                                        interests.REVIVED, interests.FADED)
               if isinstance(last.get(k), int)},
        } if last else None,
    }


# ---- Feel: body feel ---------------------------------------------------------

def _vital_members(body: Mapping[str, Any]) -> Pairs:
    raw = body.get("vitals")
    if not isinstance(raw, Mapping):
        return [], False
    #: The faculty's own order (rule 72), then anything the row carries that
    #: `VITALS` does not name, so a sixth vital is listed and not dropped.
    names = [n for n in VITALS if isinstance(raw.get(n), Mapping)]
    names += sorted(str(k) for k, v in raw.items()
                    if isinstance(v, Mapping) and k not in VITALS)
    return [(name, raw[name]) for name in names], True


def _vital(key: str | None, item: Mapping[str, Any], now: float) -> dict[str, Any]:
    return {
        "since_age_s": _age(item.get("since_ts"), now),
        "reason": item.get("reason") if isinstance(item.get("reason"), str) else None,
        "value": item.get("value") if isinstance(item.get("value"), int | float | str)
        and not isinstance(item.get("value"), bool) else None,
        #: Rule 94: the line the Self block prints, there iff it is degraded.
        "line": item.get("line") if isinstance(item.get("line"), str) else None,
        "streak_bad": item.get("streak_bad"),
        "streak_good": item.get("streak_good"),
        #: A degrade refused inside the refractory and still owed (rule 82),
        #: and a beat parked for quiet hours (rule 89).
        "owed": item.get("owed_degrade_ts") is not None,
        "parked": item.get("pending") is not None,
    }


def soma_summary(store: Any, body: Mapping[str, Any], now: float) -> dict[str, Any]:
    pairs, _present = _vital_members(body)
    status = {name: str(row.get("status") or "unknown") for name, row in pairs}
    ticked = _age(body.get("last_tick_ts"), now)
    return {
        "n": len(pairs),
        "by_status": _tally(status.values()),
        "degraded": [name for name, word in status.items() if word == "degraded"],
        "ok": sum(1 for word in status.values() if word == "ok"),
        "tick_age_s": ticked,
        #: The consumer's own freshness gate (rule 83): past it the Self block
        #: prints no Body line at all, whatever the vitals say.
        "stale": None if ticked is None else ticked > soma.SOMA_STALE_S,
        "stale_after_s": soma.SOMA_STALE_S,
        "intended": _mapping(body.get("intent_seen")).get("intended"),
    }


# ---- Think: expectation ------------------------------------------------------

#: What each event it forecasts is called once it has happened. The keys are
#: the faculty's closed vocabulary (`predict.EVENTS`), held equal by test.
EVENT_WORDS = {
    "music_start": "music started",
    "leaves_room": "someone left the room",
    "arrives": "someone arrived",
    "exchange": "words were exchanged",
    "desk_activity": "there was activity at the desk",
    "quiet": "it stayed quiet",
    "drinks": "someone took a drink",
}


def forecast_sentence(item: Mapping[str, Any]) -> str:
    """One scored forecast, from its closed words and its two scores."""
    occurred = [EVENT_WORDS[e] for e in item.get("occurred") or () if e in EVENT_WORDS]
    mine, usual = _num(item.get("llm")), _num(item.get("null"))
    what = ", ".join(occurred) if occurred else "none of the events it forecasts happened"
    if mine is None or usual is None:
        return f"In the fifteen minutes that followed, {what}."
    verdict = ("the same as" if mine == usual
               else "better than" if mine < usual else "worse than")
    return (f"In the fifteen minutes that followed, {what}. Its forecast scored "
            f"{mine:.3f}, {verdict} the usual day's {usual:.3f} (lower is closer).")


def surprise_sentence(item: Mapping[str, Any]) -> str:
    event = EVENT_WORDS.get(str(item.get("event")), "something it does not forecast happened")
    given = _num(item.get("p"))
    return (f"{event}, which it had given {given:.2f}" if given is not None
            else f"{event}, which it had not forecast while expecting quiet")


def _forecast(key: str | None, item: Mapping[str, Any], now: float) -> dict[str, Any]:
    return {
        "scored_age_s": _age(item.get("ts"), now),
        "cell": item.get("cell") if isinstance(item.get("cell"), str) else None,
        "llm": _num(item.get("llm")),
        "null": _num(item.get("null")),
        "occurred": [str(e) for e in item.get("occurred") or () if isinstance(e, str)],
        "disagree": bool(item.get("disagree")),
        "sentence": forecast_sentence(item),
    }


def _forecast_members(body: Mapping[str, Any]) -> Pairs:
    raw = body.get("history")
    if not isinstance(raw, list):
        return [], False
    #: The writer appends, so the newest is last; the page wants it first.
    return [(None, r) for r in reversed(raw) if isinstance(r, Mapping)], True


def _probabilities(value: Any) -> dict[str, float]:
    return {str(k): round(float(v), 3) for k, v in _mapping(value).items()
            if k in predict.EVENTS and isinstance(v, int | float) and not isinstance(v, bool)}


def predict_summary(store: Any, body: Mapping[str, Any], now: float) -> dict[str, Any]:
    opened = _rows(body.get("open"))
    surprises = _rows(body.get("surprises"))
    skill = _mapping(body.get("skill"))
    use = _mapping(body.get("consumable"))
    mine, usual = _num(skill.get("llm_brier")), _num(skill.get("null_brier"))
    return {
        #: BRIEF 739: the faculty is retired. Its row stays and is read as it
        #: was left: the open forecasts below are never scored now.
        "retired": {"on": predict.RETIRED_ON, "why": predict.RETIRED_WHY,
                    "last_score": predict.last_score(body),
                    "last_night": _mapping(body.get("last_nightly")).get("date")},
        "open_n": len(opened),
        "last_forecast_age_s": _newest(_age(r.get("t0"), now) for r in opened),
        "scored_n": skill.get("n_scored") if isinstance(skill.get("n_scored"), int) else None,
        "llm_brier": mine,
        "null_brier": usual,
        #: Lower is closer. None until both are scored.
        "better": None if mine is None or usual is None else mine < usual,
        "disagree": dict(_mapping(skill.get("disagree"))) or None,
        "surprises_n": len(surprises),
        "last_surprise_age_s": _newest(_age(r.get("ts"), now) for r in surprises),
        #: The consume gate as the faculty last wrote it (`predict.consumable`,
        #: every run): whether the knob is on, whether the skill test passed,
        #: and the advisory it keeps when the knob is on and the test failed.
        "consume": use.get("consume") if isinstance(use.get("consume"), bool) else None,
        "eligible": use.get("eligible") if isinstance(use.get("eligible"), bool) else None,
        "below_skill_gate": bool(use.get("below_skill_gate")) if use else None,
        "published_age_s": _age(use.get("ts"), now),
        "horizon_s": predict.HORIZON_S,
        "open": [{
            "id": r.get("id"), "made_age_s": _age(r.get("t0"), now),
            "due_in_s": (None if _epoch(r.get("t1")) is None
                         else round(_epoch(r.get("t1")) - now, 1)),
            "cell": r.get("cell") if isinstance(r.get("cell"), str) else None,
            "p": _probabilities(r.get("p")), "null": _probabilities(r.get("null")),
        } for r in opened[-OPEN_SHOWN:][::-1]],
        "surprises": [{
            "event": r.get("event") if r.get("event") in predict.EVENTS else None,
            "age_s": _age(r.get("ts"), now), "p": _num(r.get("p"), 3),
            "sentence": surprise_sentence(r),
        } for r in surprises[-OPEN_SHOWN:][::-1]],
    }


# ---- Think: which of its motives he answers ----------------------------------

def _gain_members(body: Mapping[str, Any]) -> Pairs:
    #: THE ROW IS THE MAPPING (`motive_gains.publish`): an origin a key, no
    #: container around it and no stamp inside it.
    pairs = [(str(k), v) for k, v in body.items()
             if isinstance(v, Mapping) and "gain" in v]
    pairs.sort(key=lambda pair: (bool(pair[1].get("held")), pair[0]))
    return list(pairs), bool(body)


def _gain(key: str | None, item: Mapping[str, Any], now: float) -> dict[str, Any]:
    return {
        "gain": _num(item.get("gain")),
        "mean": _num(item.get("mean")),
        "rows": _num(item.get("rows"), 2),
        "held": bool(item.get("held")),
        "since_age_s": _age(item.get("since"), now),
    }


def _gains_summary(store: Any, body: Mapping[str, Any], now: float) -> dict[str, Any]:
    pairs, _present = _gain_members(body)
    learned = [(k, _num(v.get("gain"))) for k, v in pairs if not v.get("held")]
    return {
        "n": len(pairs),
        "learned": len(learned),
        "held": len(pairs) - len(learned),
        "raised": sum(1 for _k, g in learned if g is not None and g > 1.0),
        "lowered": sum(1 for _k, g in learned if g is not None and g < 1.0),
        "rows_to_learn": motive_gains.PER_ORIGIN_ROWS,
        #: `BRAIN_MIND_MOTIVE_GAINS`, read by the faculty's own reader in this
        #: process: off, the night still folds and the agenda spends 1.0.
        "enabled": motive_gains.enabled(),
    }


# ---- Think: its own activities -----------------------------------------------

def _activity_members(body: Mapping[str, Any]) -> Pairs:
    last = body.get("last")
    if not isinstance(last, Mapping):
        return [], False
    doing = body.get("activity")
    pairs = [(str(name), {"at": at, "in_force": name == doing})
             for name, at in last.items()
             if isinstance(at, int | float) and not isinstance(at, bool)]
    pairs.sort(key=lambda pair: -float(pair[1]["at"]))
    return list(pairs), True


def _activity(key: str | None, item: Mapping[str, Any], now: float) -> dict[str, Any]:
    return {"last_age_s": _age(item.get("at"), now), "in_force": bool(item.get("in_force"))}


def activity_summary(store: Any, body: Mapping[str, Any], now: float) -> dict[str, Any]:
    music = _mapping(body.get("music"))
    until = _epoch(body.get("music_held_until"))
    word = body.get("activity")
    return {
        "activity": word if isinstance(word, str) and word else None,
        "since_age_s": _age(body.get("since_ts"), now),
        #: One of the writer's six reasons (`activities.REASONS`).
        "reason": body.get("reason") if isinstance(body.get("reason"), str) else None,
        "was": body.get("was") if isinstance(body.get("was"), str) else None,
        #: The gaze policy it put in force with the activity, by its kind
        #: (`gaze_policy.describe`: `{"policy": kind, ...}`), or None.
        "signature": (_mapping(body.get("signature")).get("policy")
                      if isinstance(_mapping(body.get("signature")).get("policy"), str)
                      else None),
        "pressure": _num(body.get("pressure")),
        "music": {"zone": music.get("zone"), "volume": music.get("volume")} if music else None,
        #: 343: he stopped the music by hand, and it will not start it again
        #: until this lapses. None when no hold is in force.
        "music_held_for_s": (round(until - now, 1)
                             if until is not None and until > now else None),
        "done": _count(body.get("last")),
    }


# ---- World: what it has seen him doing ---------------------------------------

def _seen(key: str | None, item: Mapping[str, Any], now: float) -> dict[str, Any]:
    return {
        "cell": item.get("cell") if isinstance(item.get("cell"), str) else None,
        "count": item.get("count") if isinstance(item.get("count"), int) else None,
        "first_seen_age_s": _age(item.get("first_seen"), now),
        "last_seen_age_s": _age(item.get("last_seen"), now),
        "who_n": _count(item.get("who")),
    }


def phrases_known(ledger: Mapping[str, Any] | None,
                  day: Mapping[str, Any] | None) -> int | None:
    """How many phrases it knows him by: the faculty's own table over the
    nightly's row AND the buckets of the tick's row it has not folded
    (`seen_activity.known`, PURE). None when neither row has been written."""
    if not ledger and not day:
        return None
    return len(seen_activity.known(ledger or {}, day or {}))


def _seen_summary(store: Any, body: Mapping[str, Any],
                  now: float) -> dict[str, Any] | None:
    #: Neither row written is "not written yet", never a count of 0: the
    #: faculty's own `health()` answers zeros for a store it has never
    #: ticked in, and a zero is a reading.
    if not body and read_state(store, seen_activity.DAY_STATE) is None:
        return None
    try:
        #: The faculty's own count over the ledger AND the day row's unfolded
        #: buckets (`seen_activity.health`, `/health.mind.activity`'s reader).
        got = seen_activity.health(store, now)
    except Exception:  # noqa: BLE001 - a summary shows what it can
        log.warning("console: the seen-activity counts could not be read", exc_info=True)
        return {"folded": _count(body.get("activities")), "unread": True}
    today = _mapping(got.get("today"))
    return {
        "folded": _count(body.get("activities")),
        "phrases": got.get("phrases"),
        "keys": got.get("keys"),
        "sightings": got.get("sightings"),
        "pending": got.get("pending"),
        "unfolded_days": _count(got.get("unfolded_days")),
        "last_fold": got.get("last_fold"),
        "today": {k: today.get(k) for k in ("date", "observed", "confirmed",
                                            seen_activity.NOVEL, seen_activity.RETURNING,
                                            seen_activity.ROUTINE, "minted")},
        "confirm_count": got.get("confirm_count"),
        "returning_gap_days": got.get("returning_gap_days"),
    }


# ---- Remember: the note the night left ---------------------------------------

def note_waits(body: Mapping[str, Any], now: float) -> bool | None:
    """Is the night's note still on its shelf? None when there is no row.

    `correspond.agenda_items`' own three tests and its own `shelf_end`, with
    the return it has already read (`returned_ts`): while he is away the
    shelf has not started to run, so the note waits. This does NOT look for
    his return itself, which `agenda_items` does on the collect and saves on
    the row; between his coming back and that collect it reads "waiting",
    which is what the agenda holds too.
    """
    if not body:
        return None
    created = _num(body.get("created_ts"), 3)
    things = body.get("things")
    if not created or not isinstance(things, int) or things <= 0 or not body.get("text"):
        return False
    back = _num(body.get("returned_ts"), 3)
    return correspond.shelf_end(created=created, back=back or None, now=now) > now


def _note_members(body: Mapping[str, Any]) -> Pairs:
    text = body.get("text")
    return ([(None, body)] if isinstance(text, str) and text else []), bool(body)


def _note(key: str | None, item: Mapping[str, Any], now: float) -> dict[str, Any]:
    return {"date": item.get("date") if isinstance(item.get("date"), str) else None,
            "written_age_s": _age(item.get("until"), now),
            "things": item.get("things") if isinstance(item.get("things"), int) else None}


def _note_summary(store: Any, body: Mapping[str, Any], now: float) -> dict[str, Any]:
    counts = _mapping(body.get("counts"))
    back = _num(body.get("returned_ts"), 3)
    return {
        "date": body.get("date") if isinstance(body.get("date"), str) else None,
        "written_age_s": _age(body.get("until"), now),
        "things": body.get("things") if isinstance(body.get("things"), int) else None,
        "empty": bool(body.get(correspond.EMPTY_FIELD)) if body else None,
        "waiting": note_waits(body, now),
        "counts": {k: counts.get(k) for k in correspond.KINDS
                   if isinstance(counts.get(k), int)},
        "rows_n": _count(body.get("rows")),
        #: Whether he has been back since (as the agenda's collect last read
        #: it), and what the night could not do (471: an empty note after a
        #: failed night never reads as a quiet one).
        "returned_age_s": None if not back else _age(back, now),
        "gap": bool(body.get("gap")),
        "shelf_s": correspond.VISIT_SHELF_S,
    }


# ---- Remember: the people it knows -------------------------------------------

def receptivity_of(record: Mapping[str, Any]) -> dict[str, Any]:
    """How his acts have landed with one person, a kind at a time.

    `receptivity.posterior`'s arithmetic over the counts already on the
    record: the shared prior ADDED to the person's own wins and losses once
    there are `PER_PERSON_ROWS` of them, the prior alone before that (`own`
    says which). The per-context cells are not served.
    """
    held = _mapping(record.get("receptivity"))
    out: dict[str, Any] = {}
    for kind in receptivity.KINDS:
        counts = _mapping(held.get(kind))
        rows = _num(counts.get("rows"), 2) or 0.0
        own = rows >= receptivity.PER_PERSON_ROWS
        wins = (_num(counts.get("wins"), 2) or 0.0) if own else 0.0
        losses = (_num(counts.get("losses"), 2) or 0.0) if own else 0.0
        alpha, beta = receptivity.PRIOR_ALPHA + wins, receptivity.PRIOR_BETA + losses
        out[kind] = {"rows": rows, "wins": _num(counts.get("wins"), 2),
                     "losses": _num(counts.get("losses"), 2), "own": own,
                     "mean": round(alpha / (alpha + beta), 4)}
    return out


def _person(key: str | None, item: Mapping[str, Any], now: float) -> dict[str, Any]:
    facts = _rows(item.get("facts"))
    facts.sort(key=lambda f: -(_num(f.get("salience")) or 0.0))
    return {
        "name": str(item.get("display") or item.get("name") or key or ""),
        "familiarity": _num(item.get("familiarity")),
        "warmth": _num(item.get("warmth")),
        "first_met": item.get("first_met") if isinstance(item.get("first_met"), str) else None,
        "last_seen": item.get("last_seen") if isinstance(item.get("last_seen"), str) else None,
        "last_seen_age_s": _age(item.get("last_seen_ts"), now),
        "faceless": people.is_faceless(item),
        "relation": (item.get(people.RELATION_FIELD)
                     if isinstance(item.get(people.RELATION_FIELD), str) else None),
        "aliases_n": _count(item.get(people.ALIASES_FIELD)),
        "facts_n": len(facts),
        "facts": [{"text": str(f.get("text") or ""), "kind": f.get("kind"),
                   "provenance": f.get("provenance"), "salience": _num(f.get("salience")),
                   "learned_at": f.get("learned_at")} for f in facts[:FACTS_SHOWN]],
        "receptivity": receptivity_of(item),
    }


def _person_order(key: str, item: Mapping[str, Any]) -> tuple[bool, float, str]:
    return (key != people.PRIMARY, -(_num(item.get("familiarity")) or 0.0), key)


def _people_summary(store: Any, body: Mapping[str, Any], now: float) -> dict[str, Any]:
    records = [v for v in _mapping(body.get("people")).values() if isinstance(v, Mapping)]
    facts = [f for r in records for f in _rows(r.get("facts"))]
    learned = sorted(str(f.get("learned_at")) for f in facts
                     if isinstance(f.get("learned_at"), str))
    return {
        "n": len(records),
        "by_status": _tally(r.get("status") or "?" for r in records),
        "faceless": sum(1 for r in records if people.is_faceless(r)),
        "facts_n": len(facts),
        "newest_fact_on": learned[-1] if learned else None,
        "last_seen_age_s": _newest(_age(r.get("last_seen_ts"), now) for r in records),
        "forgotten": _count(body.get("forgotten")),
        "own_after_rows": receptivity.PER_PERSON_ROWS,
    }


# ---- Think: loom (declared in `domain_views`, beside reverie) -----------------

def reflective_summary(store: Any, body: Mapping[str, Any], now: float) -> dict[str, Any]:
    """Last night's count of a reflective faculty's arms (`loom.nightly_for`)."""
    night = _mapping(body.get("last_nightly"))
    return {
        "night": night.get("date") if isinstance(night.get("date"), str) else None,
        "live_arms": night.get("live_arms") if isinstance(night.get("live_arms"), int) else None,
        "expired_arms": (night.get("expired_arms")
                         if isinstance(night.get("expired_arms"), int) else None),
        "arm_ttl_s": _num(night.get("arm_ttl_s"), 1),
    }


# ---- Think: projects (BRIEF 973; declared in `domain_views`, beside goals) ----

def project_members(body: Mapping[str, Any]) -> Pairs:
    """BRIEF 973: every project on `mind.goals`, active or archived (a goal of
    kind `project` with a plan, `projects.is_project`), keyed by its id: the
    active first, then the most recently worked."""
    held = [body.get(c) for c in (goals.ITEMS_MEMBER, goals.ARCHIVE_MEMBER)]
    if not any(isinstance(c, list) for c in held):
        return [], False
    rows = [g for c in held if isinstance(c, list) for g in c
            if isinstance(g, Mapping) and projects.is_project(g)]
    rows.sort(key=lambda g: (str(g.get("status") or goals.ACTIVE) != goals.ACTIVE,
                             -(_epoch(g.get(goals.STEP_AT_FIELD)) or 0.0)))
    return [(str(g.get("id")), g) for g in rows], True


def project_context(store: Any, body: Mapping[str, Any], shown: Any,
                    now: float) -> dict[str, dict[str, Any]]:
    """BRIEF 973: each shown project's page (id and name), where the work is:
    `projects.work_page`, which reads and never writes."""
    del body, now
    out: dict[str, dict[str, Any]] = {}
    for key, goal in shown:
        page = projects.work_page(store, goal) if isinstance(goal, Mapping) else None
        if page is not None and page.get("id"):
            out[str(key)] = {"id": str(page["id"]),
                             "name": str(page.get("name") or page["id"])}
    return out


def project_detail(key: str | None, item: Mapping[str, Any], now: float,
                   context: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """BRIEF 973: one project's row: its state, stages done of total, when it
    was last worked (`goals.STEP_AT_FIELD`, every step and plan stamps it),
    its page, and each stage with its state."""
    view = projects.goal_view(item).get("project") or {}
    raw = projects.stages_of(item)
    page = _mapping(_mapping(context).get(str(key)))
    return {
        "state": str(item.get("status") or goals.ACTIVE),
        "done": view.get("done"), "of": view.get("of"),
        "last_worked_age_s": _age(item.get(goals.STEP_AT_FIELD), now),
        "subject": view.get("page") or None,
        "page_id": page.get("id"), "page_name": page.get("name"),
        "handed": projects.handed(item),
        "finished": view.get("finished") is not None,
        "replans": view.get("replans"),
        "stages": [{**s, "done_age_s": _age(r.get("done_at"), now)}
                   for s, r in zip(view.get("stages") or (), raw, strict=False)],
    }


def projects_summary(store: Any, body: Mapping[str, Any], now: float) -> dict[str, Any]:
    rows = [g for _k, g in project_members(body)[0]]
    return {
        "n": len(rows),
        "by_state": _tally(str(g.get("status") or goals.ACTIVE) for g in rows),
        "stages_done": sum(projects.progress(g) for g in rows),
        "stages": sum(len(projects.stages_of(g)) for g in rows),
        "last_worked_age_s": _newest(_age(g.get(goals.STEP_AT_FIELD), now) for g in rows),
    }


# ---- the specs ---------------------------------------------------------------

#: name -> spec, merged into `domain_views.MIND_DOMAINS`. Beside the keys the
#: eight have (`key`, `items`, `says`, `what`), a spec here may carry:
#:   `members`  the row's items as `(key, item)` pairs and whether the row
#:              carries them, where they are not one plain container;
#:   `detail`   what one item shows beside its text, typed and aged;
#:   `summary`  the card's counts, from the row already read.
#: `stamp: "row"` says the payload carries no stamp of its own to age the
#: domain by, so the row's own `updated_at` is used; `rowless` that the
#: summary is built whether or not this row has been written.
DOMAINS: dict[str, dict[str, Any]] = {
    "rituals": {
        "key": rituals.STATE, "items": "rituals", "says": RITUAL_SAYS, "stamp": "row",
        "detail": _ritual, "summary": rituals_summary,
        "what": "the small standing occasions it keeps, and when each was last given"},
    "taste": {
        "key": taste.STATE, "items": "targets", "says": TASTE_SAYS, "stamp": "row",
        "members": _keyed("targets", lambda k, v: (-abs(taste.gated(v)),
                                                    -abs(_num(v.get("charge")) or 0.0), k)),
        "detail": _taste, "context": _taste_context, "summary": _taste_summary,
        "what": "what it likes and dislikes, each with the confidence that lets it be felt"},
    "interests": {
        "key": interests.STATE, "items": interests.ITEMS_MEMBER, "says": INTEREST_SAYS,
        "stamp": "row", "members": _interest_members,
        "detail": _interest, "summary": _interests_summary,
        "what": "what it keeps coming back to, and what has faded"},
    "soma": {
        "key": soma.STATE, "items": "vitals", "says": KEY_IS_THE_NAME, "stamp": "row",
        "members": _vital_members, "detail": _vital, "summary": soma_summary,
        "what": "how its body feels to it: five vitals, each ok, degraded, unknown or off"},
    "predict": {
        "key": predict.STATE, "items": "history", "says": FORECAST_SAYS, "stamp": "row",
        "members": _forecast_members, "detail": _forecast, "summary": predict_summary,
        "what": ("retired 2026-12-02 (brief 739): what it expected of the next fifteen "
                 "minutes, scored against what happened, as its row was left")},
    "motive_gains": {
        "key": motive_gains.STATE, "items": "", "says": KEY_IS_THE_NAME, "stamp": "row",
        "members": _gain_members, "detail": _gain, "summary": _gains_summary,
        "what": "which of its reasons for speaking up he answers, as a gain on each"},
    "activity": {
        "key": ACTIVITY_STATE, "items": "last", "says": KEY_IS_THE_NAME, "stamp": "row",
        "members": _activity_members, "detail": _activity, "summary": activity_summary,
        "what": "what it does for itself when alone: watching, reading, dozing, music"},
    "seen_activity": {
        "key": seen_activity.LEDGER_STATE, "items": "activities", "says": SEEN_SAYS,
        #: `rowless`: the nightly writes this row only once it has a closed
        #: day to fold, and today's sightings are on the tick's own row, so
        #: the summary (the faculty's own count over both) stands without it.
        "stamp": "row", "rowless": True,
        "members": _keyed("activities", lambda k, v: (-(_num(v.get("last_seen")) or 0.0), k)),
        "detail": _seen, "summary": _seen_summary,
        "what": "what it has seen him doing, by phrase and hour, as the nightly folded it"},
    "correspond": {
        "key": correspond.STATE, "items": "text", "says": NOTE_SAYS, "stamp": "row",
        "members": _note_members, "detail": _note, "summary": _note_summary,
        "what": "the note the night left for him: what it did while he was out"},
    "people": {
        "key": people.STATE, "items": "people", "says": PERSON_SAYS, "stamp": "row",
        "members": _keyed("people", _person_order),
        "detail": _person, "summary": _people_summary,
        "what": "the people it knows: warmth, familiarity, facts, and how its acts land"},
}

__all__ = [
    "ACTIVITY_STATE",
    "DOMAINS",
    "EVENT_WORDS",
    "FACTS_SHOWN",
    "KEY_IS_THE_NAME",
    "OPEN_SHOWN",
    "activity_summary",
    "forecast_sentence",
    "note_waits",
    "phrases_known",
    "predict_summary",
    "project_context",
    "project_detail",
    "project_members",
    "projects_summary",
    "receptivity_of",
    "reflective_summary",
    "rituals_summary",
    "soma_summary",
    "surprise_sentence",
]
